"""The ffmpeg door with the real ffmpeg, on short synthetic clips. Slow: deselected by
default; run with `pytest -m slow`. Skipped when ffmpeg is not installed."""

from __future__ import annotations

import math
import random
import re
import subprocess
import wave
from array import array
from pathlib import Path

import pytest

from media_pipeline import audio
from media_pipeline.errors import PipelineError

pytestmark = pytest.mark.slow

REAL_RUN = audio._run  # captured before the autouse `no_media_tools` fixture blocks it


@pytest.fixture
def ffmpeg(monkeypatch) -> str:
    try:
        path = audio.ffmpeg_path()
    except PipelineError:
        pytest.skip("ffmpeg is not installed")
    monkeypatch.setattr("media_pipeline.audio._run", REAL_RUN)
    return path


def synthetic_clip(path: Path, ffmpeg: str, *, seconds: float, tone: tuple[float, float], rate: int = 44_100):
    """Light hiss throughout, with a 440 Hz tone from tone[0] to tone[1] seconds, encoded as AAC in m4a."""
    noise = random.Random(9)
    samples = array("h")
    for n in range(round(seconds * rate)):
        t = n / rate
        value = noise.uniform(-0.01, 0.01)
        if tone[0] <= t < tone[1]:
            value += 0.2 * math.sin(2 * math.pi * 440 * t)
        samples.append(round(value * 32767))
    raw = path.with_suffix(".source.wav")
    with wave.open(str(raw), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(samples.tobytes())
    subprocess.run([ffmpeg, "-hide_banner", "-y", "-i", str(raw), "-c:a", "aac", "-b:a", "128k", str(path)],
                   check=True, capture_output=True)


def params(path: Path) -> tuple[int, int, int, float]:
    with wave.open(str(path), "rb") as f:
        return f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes() / f.getframerate()


def rms_db(path: Path, start: float, end: float) -> float:
    with wave.open(str(path), "rb") as f:
        rate = f.getframerate()
        f.setpos(round(start * rate))
        samples = array("h", f.readframes(round((end - start) * rate)))
    return 10 * math.log10(sum(s * s for s in samples) / len(samples) / 32768**2)


def integrated_loudness(path: Path, ffmpeg: str) -> float:
    done = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True)
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", done.stderr)[-1])


def test_a_phone_style_m4a_decodes_to_mono_wav_at_the_rate_asked(tmp_path, ffmpeg):
    clip = tmp_path / "P001-narration.m4a"
    synthetic_clip(clip, ffmpeg, seconds=4.0, tone=(1.0, 3.0))

    audio.decode(clip, tmp_path / "for-words.wav", 16_000)
    audio.decode(clip, tmp_path / "for-cutting.wav", 48_000)

    channels, width, rate, seconds = params(tmp_path / "for-words.wav")
    assert (channels, width, rate) == (1, 2, 16_000) and seconds == pytest.approx(4.0, abs=0.05)
    channels, width, rate, seconds = params(tmp_path / "for-cutting.wav")
    assert (channels, width, rate) == (1, 2, 48_000) and seconds == pytest.approx(4.0, abs=0.05)


def test_clean_levels_to_minus_16_lufs_reduces_hiss_and_keeps_the_length(tmp_path, ffmpeg):
    clip = tmp_path / "P001-narration.m4a"
    synthetic_clip(clip, ffmpeg, seconds=8.0, tone=(2.0, 6.0))
    raw = tmp_path / "seg1.raw.wav"
    audio.decode(clip, raw, 48_000)

    audio.clean(raw, tmp_path / "seg1.wav", noise_floor=rms_db(raw, 0.5, 1.5))  # the hiss, between "words"

    channels, width, rate, seconds = params(tmp_path / "seg1.wav")
    assert (channels, width, rate) == (1, 2, 48_000)
    assert seconds == pytest.approx(params(raw)[3], abs=0.01)
    assert integrated_loudness(tmp_path / "seg1.wav", ffmpeg) == pytest.approx(-16.0, abs=1.0)
    hiss_below_tone_before = rms_db(raw, 3.0, 5.0) - rms_db(raw, 0.5, 1.5)
    hiss_below_tone_after = rms_db(tmp_path / "seg1.wav", 3.0, 5.0) - rms_db(tmp_path / "seg1.wav", 0.5, 1.5)
    assert hiss_below_tone_after >= hiss_below_tone_before + 3.0


def test_a_clip_too_short_to_measure_is_still_levelled_and_kept_whole(tmp_path, ffmpeg):
    clip = tmp_path / "P001-hook.m4a"
    synthetic_clip(clip, ffmpeg, seconds=1.2, tone=(0.2, 1.0))
    raw = tmp_path / "short1.hook.raw.wav"
    audio.decode(clip, raw, 48_000)

    audio.clean(raw, tmp_path / "short1.hook.wav", noise_floor=-50.0)

    channels, width, rate, seconds = params(tmp_path / "short1.hook.wav")
    assert (channels, width, rate) == (1, 2, 48_000)
    assert seconds == pytest.approx(params(raw)[3], abs=0.01)
