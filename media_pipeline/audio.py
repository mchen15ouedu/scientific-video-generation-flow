"""The pipeline's one door to ffmpeg.

- `decode` turns a recording (m4a, mp3, wav, ...) into a 16-bit mono WAV at a
  given sample rate: 16 kHz to transcribe, 48 kHz to cut.
- `clean` applies light noise reduction and levels the volume of a cut WAV:
  a 70 Hz high-pass and ffmpeg's FFT denoiser (`afftdn`, at most 12 dB, told
  the room's noise floor measured between words), then two-pass `loudnorm` to
  -16 LUFS integrated with a -1.5 dBTP ceiling, written as 48 kHz 16-bit mono
  WAV. Neither step changes the length. (afftdn left to track the noise itself,
  `tn=1`, took only about 2 dB off a steady hiss; told the floor, about 10 dB.)
- `level_music` turns the creator's music track into the bed for a Master: looped
  or cut to the Master's length and levelled, two-pass, to the same -16 LUFS as
  the voice, as 48 kHz 16-bit stereo WAV. The timeline then sets it well below
  the voice, lower still while the creator speaks.
- `join` puts stretches of WAVs one after another, with a pause of silence
  between them, as one mono file: a take cut out of its recording to be
  transcribed again on its own (16 kHz WAV), or the Narration's lines to check
  in one listening file (MP3).

ffmpeg comes from winget (`Gyan.FFmpeg`). Tests replace `_run`, the single
function that starts it.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import wave
from pathlib import Path

from media_pipeline.errors import PipelineError

OUTPUT_RATE = 48_000
LOUDNESS = {"I": -16.0, "TP": -1.5, "LRA": 11.0}  # integrated LUFS, true peak dBTP, loudness range LU
NOISE_REDUCTION_DB = 12  # "light": afftdn allows up to 97
NOISE_FLOOR_RANGE = (-80.0, -20.0)  # dBFS; what afftdn accepts
DEFAULT_NOISE_FLOOR = -50.0  # afftdn's own default, for a recording with no pause to measure
LISTENING_BITRATE = "96k"  # MP3 bitrate of a listening file: speech, small enough for a phone
INSTALL = "winget install --id Gyan.FFmpeg -e --source winget"


def ffmpeg_path() -> str:
    """The ffmpeg executable: on PATH, or where winget put it (a terminal opened before the
    install does not see the new PATH yet)."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    for candidate in sorted(packages.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"), reverse=True):
        return str(candidate)
    raise PipelineError(f"ffmpeg is not installed. Install it with `{INSTALL}`, then open a new terminal.")


def decode(recording: Path, out: Path, rate: int) -> None:
    """`recording` as a 16-bit mono WAV at `rate` Hz."""
    _run(["-i", str(recording), "-vn", "-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le", str(out)])


def clean(raw: Path, out: Path, noise_floor: float) -> None:
    """Light noise reduction for a room whose noise floor is `noise_floor` dBFS, then the volume
    levelled to -16 LUFS, as 48 kHz 16-bit mono WAV."""
    low, high = NOISE_FLOOR_RANGE
    denoise = f"highpass=f=70,afftdn=nr={NOISE_REDUCTION_DB}:nf={min(max(noise_floor, low), high):.1f}"
    level = _level(["-i", str(raw)], before=f"{denoise},")
    _run(["-i", str(raw), "-af", f"{denoise},{level}", "-ar", str(OUTPUT_RATE), "-ac", "1", "-c:a", "pcm_s16le",
          str(out)])


def level_music(source: Path, out: Path, seconds: float) -> None:
    """The music track looped or cut to `seconds`, levelled to -16 LUFS, as 48 kHz stereo WAV."""
    level = _level(["-i", str(source), "-vn"])
    _run(["-stream_loop", "-1", "-i", str(source), "-vn", "-t", f"{seconds:.3f}", "-af", level,
          "-ar", str(OUTPUT_RATE), "-ac", "2", "-c:a", "pcm_s16le", str(out)])


def join(parts: list[tuple[Path, float, float]], out: Path, *, pause: float = 0.0, rate: int) -> None:
    """Stretches of WAVs, each (file, start, end) in seconds, one after another with `pause` seconds
    of silence between them, as one mono file at `rate` Hz: MP3 when `out` ends in .mp3, otherwise
    16-bit WAV."""
    if not parts:
        raise PipelineError(f"Nothing to join into {out.name}.")
    inputs, chains = [], []
    for n, (source, start, end) in enumerate(parts):
        inputs += ["-i", str(source)]
        pad = f",apad=pad_dur={pause:.3f}" if pause and n < len(parts) - 1 else ""
        chains.append(f"[{n}:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS,"
                      f"aformat=sample_fmts=s16:sample_rates={rate}:channel_layouts=mono{pad}[a{n}]")
    graph = ";".join(chains) + ";" + "".join(f"[a{n}]" for n in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]"
    codec = ["-c:a", "libmp3lame", "-b:a", LISTENING_BITRATE] if out.suffix.lower() == ".mp3" else ["-c:a", "pcm_s16le"]
    _run([*inputs, "-filter_complex", graph, "-map", "[out]", "-ar", str(rate), "-ac", "1", *codec, str(out)])


def _level(source: list[str], before: str = "") -> str:
    """The second-pass `loudnorm` filter for `source` (input arguments), measured by a first pass
    through `before` (filters ending in a comma), or a one-pass filter if it can't be measured."""
    target = ":".join(f"{key}={value:g}" for key, value in LOUDNESS.items())
    measured = _loudnorm_json(_run([*source, "-af", f"{before}loudnorm={target}:print_format=json", "-f", "null", "-"]))
    if measured is None:  # too short or too quiet to measure: level it in one pass
        return f"loudnorm={target}"
    return (
        f"loudnorm={target}:measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
        f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
        f":offset={measured['target_offset']}:linear=true"
    )


def _loudnorm_json(stderr: str) -> dict | None:
    """The measurement loudnorm prints as the last JSON block on stderr, if every value is a finite number."""
    blocks = re.findall(r"\{[^{}]*\}", stderr)
    if not blocks:
        return None
    try:
        values = json.loads(blocks[-1])
        keys = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
        if all(math.isfinite(float(values[key])) for key in keys):
            return {key: values[key] for key in keys}
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        pass
    return None


def _run(args: list[str]) -> str:
    """Run ffmpeg with `args`, overwriting outputs; return its stderr (where it reports)."""
    command = [ffmpeg_path(), "-hide_banner", "-nostdin", "-y", *args]
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as error:
        raise PipelineError(f"Could not start ffmpeg: {error}") from error
    if done.returncode != 0:
        tail = "\n".join(done.stderr.strip().splitlines()[-5:])
        raise PipelineError(f"ffmpeg failed on {_input_name(args)}:\n{tail}")
    return done.stderr


def _input_name(args: list[str]) -> str:
    return Path(args[args.index("-i") + 1]).name if "-i" in args else "its input"
