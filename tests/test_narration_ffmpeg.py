"""The ffmpeg door with the real ffmpeg, on short synthetic clips. Slow: deselected by
default; run with `pytest -m slow`. Skipped when ffmpeg is not installed."""

from __future__ import annotations

import math
import random
import re
import statistics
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


def tone_wav(path: Path, *, seconds: float, tone: tuple[float, float], rate: int = 48_000) -> None:
    """A 16-bit mono WAV, silent but for a 440 Hz tone from tone[0] to tone[1] seconds."""
    samples = array("h", (round(0.2 * 32767 * math.sin(2 * math.pi * 440 * n / rate))
                          if tone[0] <= n / rate < tone[1] else 0 for n in range(round(seconds * rate))))
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(samples.tobytes())


def test_join_puts_stretches_one_after_another_with_a_silent_pause_between(tmp_path, ffmpeg):
    tone_wav(tmp_path / "seg1.wav", seconds=4.0, tone=(1.0, 3.0))
    out = tmp_path / "alone.wav"

    audio.join([(tmp_path / "seg1.wav", 1.0, 2.0), (tmp_path / "seg1.wav", 2.5, 3.0)], out, pause=1.5, rate=16_000)

    channels, width, rate, seconds = params(out)
    assert (channels, width, rate) == (1, 2, 16_000)
    assert seconds == pytest.approx(3.0, abs=0.01)  # 1 s, 1.5 s of pause, 0.5 s
    assert rms_db(out, 0.1, 0.9) > -20 and rms_db(out, 2.6, 2.9) > -20
    with wave.open(str(out), "rb") as f:
        f.setpos(round(1.1 * rate))
        assert not any(array("h", f.readframes(round(1.3 * rate))))  # the pause is silence


def test_join_writes_a_listening_file_as_mp3_when_asked(tmp_path, ffmpeg):
    tone_wav(tmp_path / "seg1.wav", seconds=4.0, tone=(1.0, 3.0))
    tone_wav(tmp_path / "seg2.wav", seconds=2.0, tone=(0.0, 2.0))
    out = tmp_path / "lines-to-check.mp3"

    audio.join([(tmp_path / "seg1.wav", 1.0, 3.0), (tmp_path / "seg2.wav", 0.5, 1.5)], out, pause=1.5, rate=48_000)

    assert out.read_bytes()[:3] == b"ID3" or out.read_bytes()[0] == 0xFF  # an MP3 stream
    audio.decode(out, tmp_path / "back.wav", 48_000)
    assert params(tmp_path / "back.wav")[3] == pytest.approx(4.5, abs=0.1)  # MP3 frames pad the end a little


# Music (spec 46): a track shorter than the Master loops without an audible ending and restart.


def music_track(path: Path, ffmpeg: str, *, seconds: float, fade_from: float | None = None, rate: int = 44_100):
    """Steady noise standing in for music, fading out evenly from `fade_from` seconds to silence at its
    end (or not at all), encoded as MP3 like the creator's tracks."""
    noise = random.Random(46)
    samples = array("h")
    for n in range(round(seconds * rate)):
        t = n / rate
        gain = 1.0 if fade_from is None or t < fade_from else (seconds - t) / (seconds - fade_from)
        samples.append(round(gain * noise.uniform(-0.3, 0.3) * 32767))
    raw = path.with_suffix(".source.wav")
    with wave.open(str(raw), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(samples.tobytes())
    subprocess.run([ffmpeg, "-hide_banner", "-y", "-i", str(raw), "-c:a", "libmp3lame", "-b:a", "192k", str(path)],
                   check=True, capture_output=True)


def levels(path: Path, step: float = 0.25) -> list[float]:
    """The level in dB of each `step` seconds of a WAV, silence reading -120."""
    with wave.open(str(path), "rb") as f:
        rate, frames = f.getframerate(), f.getnframes()
        out = []
        for _ in range(int(frames / rate / step)):
            samples = array("h", f.readframes(round(step * rate)))
            power = sum(s * s for s in samples) / len(samples) / 32768**2
            out.append(10 * math.log10(power) if power > 0 else -120.0)
    return out


def test_a_track_that_fades_out_loops_from_where_its_fade_begins(tmp_path, ffmpeg):
    track = tmp_path / "P001-calm-river.mp3"
    music_track(track, ffmpeg, seconds=20.0, fade_from=14.0)

    found = audio.music_loop(track)

    assert found["seconds"] == pytest.approx(20.0, abs=0.1)
    assert 14.0 <= found["loop_end"] <= 15.5  # the fade begins at 14 s; by 15.5 s it is 2 dB down


def test_a_track_that_does_not_fade_out_loops_whole(tmp_path, ffmpeg):
    track = tmp_path / "P001-floating-cities.mp3"
    music_track(track, ffmpeg, seconds=12.0)

    found = audio.music_loop(track)

    assert found["seconds"] == pytest.approx(12.0, abs=0.1)
    assert found["loop_end"] == pytest.approx(found["seconds"])


def test_a_track_that_fades_out_looped_to_three_times_its_length_has_no_gap_or_dip_at_the_seams(tmp_path, ffmpeg):
    track = tmp_path / "P001-calm-river.mp3"
    music_track(track, ffmpeg, seconds=20.0, fade_from=14.0)
    out = tmp_path / "music.wav"

    audio.level_music(track, out, 60.0)

    channels, width, rate, seconds = params(out)
    assert (channels, width, rate) == (2, 2, 48_000) and seconds == pytest.approx(60.0, abs=0.01)
    heard = levels(out)
    typical = statistics.median(heard)
    quietest = min(range(len(heard)), key=heard.__getitem__)
    assert heard[quietest] >= typical - 3.0, f"{typical - heard[quietest]:.1f} dB down at {quietest * 0.25:.2f} s"
    assert integrated_loudness(out, ffmpeg) == pytest.approx(-16.0, abs=1.0)


def test_a_track_as_long_as_the_master_plays_once_cut_at_its_length(tmp_path, ffmpeg):
    track = tmp_path / "P001-calm-river.mp3"
    music_track(track, ffmpeg, seconds=20.0, fade_from=14.0)
    out = tmp_path / "music.wav"

    audio.level_music(track, out, 10.0)

    channels, width, rate, seconds = params(out)
    assert (channels, width, rate) == (2, 2, 48_000) and seconds == pytest.approx(10.0, abs=0.01)
    heard = levels(out)
    assert min(heard) >= statistics.median(heard) - 1.0  # its steady start, none of its fade
