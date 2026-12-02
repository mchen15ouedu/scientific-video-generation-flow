"""The real renderer and ffmpeg on an 11-second, two-Segment timeline. Slow: deselected by
default; run with `pytest -m slow`. Skipped when Node or ffmpeg is missing.

Remotion runs from the installed working copy under the data root: `MEDIA_PIPELINE_DATA`'s
`remotion/` when that is set, else `C:\\media_pipeline_data\\remotion` (set up by `render master`
or `remotion.prepare`); everything it writes goes to a temp folder.
"""

from __future__ import annotations

import math
import os
import re
import subprocess
import wave
from array import array
from pathlib import Path

import pytest

from media_pipeline import audio, brand, remotion, timeline
from media_pipeline.errors import PipelineError
from media_pipeline.layout import LAYOUTS
from media_pipeline.paths import CONTENT_ENV, DEFAULT_BRAND, Paths, load_paths

pytestmark = pytest.mark.slow

REAL_FFMPEG = audio._run  # captured before the autouse `no_media_tools` fixture blocks them
REAL_NODE = remotion._run
RATE = 48_000


@pytest.fixture
def tools(monkeypatch, tmp_path) -> Paths:
    try:
        audio.ffmpeg_path()
        remotion.node_path()
    except PipelineError as error:
        pytest.skip(str(error))
    monkeypatch.setattr("media_pipeline.audio._run", REAL_FFMPEG)
    monkeypatch.setattr("media_pipeline.remotion._run", REAL_NODE)
    paths = load_paths({**os.environ, CONTENT_ENV: str(tmp_path / "content")})
    remotion.prepare(paths)
    return paths


def write_wav(path: Path, seconds: float, *, tone: float = 0.0, channels: int = 1) -> None:
    """A 16-bit WAV at 48 kHz: silence, or a steady sine at `tone` Hz."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = round(seconds * RATE)
    samples = array("h", (round(0.3 * 32767 * math.sin(2 * math.pi * tone * n / RATE)) if tone else 0
                          for n in range(frames) for _ in range(channels)))
    with wave.open(str(path), "wb") as f:
        f.setnchannels(channels)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(samples.tobytes())


def two_segments() -> tuple[dict, dict]:
    """A Timed Script and Narration record of two 3-second Segments, each one sentence whose
    words run from 0.25 s to 2.75 s. The Narration itself is silent, so the Master's audio is
    the music alone."""
    script = {"code": "P900", "segments": [
        {"id": "seg1", "role": "question", "title": "Why do rivers bend?", "lines": [{"id": "seg1.l1", "text": "?"}]},
        {"id": "seg2", "role": "short-answer", "title": "Fast water outside, slow water inside",
         "lines": [{"id": "seg2.l1", "text": "."}]},
    ]}
    narration = {"segments": [
        {"id": sid, "title": "", "file": f"{sid}.wav", "seconds": 3.0,
         "lines": [{"id": f"{sid}.l1", "start": 0.0, "end": 3.0,
                    "words": [{"text": "w", "start": 0.25, "end": 1.5}, {"text": "w", "start": 1.6, "end": 2.75}]}]}
        for sid in ("seg1", "seg2")
    ]}
    return script, narration


def probe(path: Path) -> dict:
    done = subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    video = re.search(r"Video: (\w+).*?, (yuv\w+)\(.*?(\d+)x(\d+)", done.stderr)
    hours, minutes, seconds = re.search(r"Duration: (\d+):(\d+):([\d.]+)", done.stderr).groups()
    return {"codec": video.group(1), "pixels": video.group(2), "bt709": "bt709" in video.group(0),
            "size": (int(video.group(3)), int(video.group(4))),
            "seconds": int(hours) * 3600 + int(minutes) * 60 + float(seconds), "audio": "Audio: aac" in done.stderr}


def brightest(video: Path, t: float) -> int:
    """The brightest luma value in the frame at `t` seconds: high where white title text shows."""
    done = subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-ss", str(t), "-i", str(video), "-frames:v", "1",
                           "-vf", "signalstats,metadata=print", "-f", "null", "-"], capture_output=True, text=True)
    return int(float(re.findall(r"lavfi\.signalstats\.YMAX=([\d.]+)", done.stderr)[-1]))


def rms_db(wav: Path, start: float, end: float) -> float:
    with wave.open(str(wav), "rb") as f:
        rate, channels = f.getframerate(), f.getnchannels()
        f.setpos(round(start * rate))
        samples = array("h", f.readframes(round((end - start) * rate)))[::channels]
    return 10 * math.log10(sum(s * s for s in samples) / len(samples) / 32768**2)


def integrated_loudness(path: Path) -> float:
    done = subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True)
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", done.stderr)[-1])


def test_music_is_looped_to_the_masters_length_and_levelled_to_minus_16_lufs(tmp_path, tools):
    track = tmp_path / "P900-calm.wav"
    write_wav(track, 4.0, tone=220.0, channels=2)

    audio.level_music(track, tmp_path / "music.wav", 11.0)

    with wave.open(str(tmp_path / "music.wav"), "rb") as f:
        assert (f.getnchannels(), f.getframerate()) == (2, 48_000)
        assert f.getnframes() / f.getframerate() == pytest.approx(11.0, abs=0.01)
    assert integrated_loudness(tmp_path / "music.wav") == pytest.approx(-16.0, abs=1.0)


def test_the_timeline_renders_as_a_1080p_master_and_natively_in_9_16_with_the_music_dipping_under_speech(
    tmp_path, tools
):
    script, narration = two_segments()
    laid_out = timeline.build(script, narration, title_card=brand.title_card(DEFAULT_BRAND), music_file="music.wav")
    public = tmp_path / "public"
    for part in narration["segments"]:
        write_wav(public / "narration" / part["file"], part["seconds"])
    track = tmp_path / "P900-calm.wav"
    write_wav(track, 4.0, tone=220.0, channels=2)
    audio.level_music(track, public / "music.wav", laid_out["seconds"])
    props = tmp_path / "timeline.json"
    props.write_text(__import__("json").dumps(laid_out), encoding="utf-8")

    for layout, size in (("16:9", (1920, 1080)), ("9:16", (1080, 1920))):
        out = tmp_path / LAYOUTS[layout].slug / "master.mp4"
        out.parent.mkdir()
        report = remotion.render(tools, composition=LAYOUTS[layout].composition, timeline=props, public=public,
                                 out=out, concurrency=2)

        found = probe(out)
        assert (found["codec"], found["size"], found["audio"]) == ("h264", size, True)
        assert (found["pixels"], found["bt709"]) == ("yuv420p", True)
        assert found["seconds"] == pytest.approx(laid_out["seconds"], abs=0.1)
        assert 0 < report["peak_memory_gb"] < remotion.MEMORY_LIMIT_GB
        for t in (2.0, laid_out["seconds"] - 0.5):  # a title card shows, to the very end
            assert brightest(out, t) > 200, (layout, t)

    heard = tmp_path / "heard.wav"
    subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-y", "-i", str(tmp_path / "16x9" / "master.mp4"), "-vn",
                    "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(heard)], check=True, capture_output=True)
    # Speech 1.25-3.75 s and 5.25-7.75 s; the music comes up to -9 dB between 4.35 and 4.95 s.
    under_speech = rms_db(heard, 2.0, 3.5)
    between = rms_db(heard, 4.45, 4.85)
    assert between - under_speech == pytest.approx(9.0, abs=1.5)
