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
  the voice, lower still while the creator speaks. A track shorter than the Master
  loops without an audible ending and restart (spec 46): `music_loop` reads its
  loudness envelope (`loudness`) to find where its ending fade begins, and only the
  part before it loops, each repeat crossfading into the next over 3 s at equal
  power. `repeats` says how many times it plays, for `render plan`.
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
import statistics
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
ENVELOPE_WINDOW = 0.5  # seconds of music per loudness reading
FADE_DB = 6.0  # dB under a track's median level: quieter than this at its end is its ending fade
LEVEL_DB = 1.5  # dB under the median that is still the track's own level, before its fade begins
CROSSFADE = 3.0  # seconds each repeat of a looped track crossfades into the next (a third of a short loop)
MAX_PLAYS = 60  # times a track may play in one bed: a shorter track is refused, not looped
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
    """The music track looped or cut to `seconds`, levelled to -16 LUFS, as 48 kHz stereo WAV. A track
    at least as long as `seconds` plays once, cut there. A shorter one loops up to where its ending fade begins
    (`music_loop`), each repeat crossfading into the next."""
    track = music_loop(source)
    plays = math.ceil(repeats(track, seconds) - 1e-6)
    if plays > MAX_PLAYS:
        raise PipelineError(f"{source.name} loops at {track['loop_end']:.1f} s, so it would play {plays} times. "
                            "Choose a longer track. Nothing written.")
    shape = f"atrim=end={seconds:.3f}"
    if plays > 1:
        fade = crossfade(track["loop_end"])
        names = [f"[p{n}]" for n in range(plays)]
        chain = f"atrim=end={track['loop_end']:.3f},asetpts=PTS-STARTPTS,asplit={plays}{''.join(names)}"
        joined = names[0]
        for n, name in enumerate(names[1:], 1):
            chain += f";{joined}{name}acrossfade=d={fade:.3f}:c1=qsin:c2=qsin[x{n}]"  # equal power: no dip
            joined = f"[x{n}]"
        shape = f"{chain};{joined}{shape}"
    level = _level(["-i", str(source), "-vn"], before=f"{shape},")
    _run(["-i", str(source), "-vn", "-af", f"{shape},{level}", "-ar", str(OUTPUT_RATE), "-ac", "2",
          "-c:a", "pcm_s16le", str(out)])


def music_loop(source: Path) -> dict:
    """Where the music track loops: {"seconds": its length, "loop_end": where its ending fade begins}.
    The fade is the stretch at its end more than `FADE_DB` under the track's median level. It begins
    after the last reading still within `LEVEL_DB` of the median. A track with no such stretch loops
    whole (`loop_end` is its length)."""
    readings = loudness(source)
    if not readings:
        raise PipelineError(f"ffmpeg found no audio in {source.name}. Choose another track. Nothing written.")
    seconds = readings[-1][0] + readings[-1][1]
    typical = statistics.median(level for _, _, level in readings)
    quiet = len(readings)
    while quiet and readings[quiet - 1][2] < typical - FADE_DB:
        quiet -= 1
    if quiet == len(readings):  # no ending fade
        return {"seconds": seconds, "loop_end": seconds}
    kept = quiet  # half the readings are at the median or above, so one comes before the fade
    while readings[kept - 1][2] < typical - LEVEL_DB:
        kept -= 1
    start, length, _ = readings[kept - 1]
    return {"seconds": seconds, "loop_end": start + length}


def repeats(track: dict, seconds: float) -> float:
    """How many times a track (`music_loop`) plays in `seconds`: 1 when it is at least as long, else
    its loop's first play plus each repeat after it, less the crossfade into it (2.5: twice, then
    half again)."""
    if seconds <= track["seconds"]:
        return 1.0
    loop = track["loop_end"]
    return 1 + (seconds - loop) / (loop - crossfade(loop))


def crossfade(loop: float) -> float:
    """Seconds each repeat of a loop of `loop` seconds crossfades into the next."""
    return min(CROSSFADE, loop / 3)


def loudness(source: Path, window: float = ENVELOPE_WINDOW) -> list[tuple[float, float, float]]:
    """The track's loudness envelope: (start, length, level) for each `window` seconds in order, the
    level as RMS dBFS of its mix to mono (-inf for silence). The last reading may be shorter."""
    size = round(window * OUTPUT_RATE)
    stderr = _run(["-i", str(source), "-vn", "-af",
                   f"aformat=sample_fmts=flt:sample_rates={OUTPUT_RATE}:channel_layouts=mono,"
                   f"asetnsamples=n={size}:p=0,astats=metadata=1:reset=1:measure_perchannel=none"
                   ":measure_overall=RMS_level+Number_of_samples,ametadata=mode=print",
                   "-f", "null", "-"])
    found, start = [], 0.0
    for level, count in re.findall(r"RMS_level=(\S+)\s.*?Number_of_samples=([\d.]+)", stderr, flags=re.S):
        length = float(count) / OUTPUT_RATE
        found.append((start, length, float(level)))
        start += length
    return found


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
