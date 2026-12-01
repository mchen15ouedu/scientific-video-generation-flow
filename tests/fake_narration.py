"""Fakes of ffmpeg and WhisperX, swapped in at the pipeline's doors to them.

Test recordings are already 16-bit WAVs (silent, at 8 kHz to stay small), so the
fake `decode` copies them and the fake `clean` passes the cut audio through: the
lengths the pipeline cuts are the lengths that land in the media folder. Tests
say which words WhisperX hears in each recording, with their times.
"""

from __future__ import annotations

import shutil
import wave
from array import array
from pathlib import Path

TEST_RATE = 8_000


class Speech:
    """The words a fake WhisperX hears in one recording, built line by line.

    By default each word lasts 0.3 s with 0.1 s before the next; a line ends 1 s
    before the next one starts. Text keeps its punctuation, as Whisper writes it.
    """

    BETWEEN_LINES = 1.0

    def __init__(self, start: float = 1.0, word: float = 0.3, gap: float = 0.1):
        self.words: list[dict] = []
        self.t = start
        self.WORD, self.GAP = word, gap

    def say(self, text: str, *, score: float = 0.95, pause_after: int | None = None, pause: float = 0.0,
            words: int | None = None) -> Speech:
        """Read `text` (only its first `words` words, for a false start), pausing `pause`
        seconds after word number `pause_after`."""
        tokens = text.split()[:words]
        for n, token in enumerate(tokens, 1):
            self.words.append({"word": token, "start": round(self.t, 3), "end": round(self.t + self.WORD, 3),
                               "score": score})
            self.t += self.WORD + (self.GAP if n < len(tokens) else 0)
            if n == pause_after:
                self.t += pause
        self.t += self.BETWEEN_LINES
        return self

    def wait(self, seconds: float) -> Speech:
        self.t += seconds
        return self

    @property
    def seconds(self) -> float:
        return round(self.t + 1.0, 3)


def write_silent_wav(path: Path, seconds: float, rate: int = TEST_RATE, hum: int = 0) -> None:
    """A 16-bit mono WAV holding nothing but a steady hum of amplitude `hum` (0: silence)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(array("h", [hum, -hum]).tobytes() * (round(seconds * rate) // 2))


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as f:
        return f.getnframes() / f.getframerate()


class FakeNarrationTools:
    def __init__(self):
        self.heard: dict[str, list[dict]] = {}  # recording file name -> raw WhisperX words
        self.decoded_from: dict[Path, str] = {}  # decoded WAV -> recording file name
        self.cleaned: list[str] = []  # names of the files `clean` wrote
        self.noise_floors: list[float] = []  # the room's noise floor `clean` was told, per file
        self.models: list[str] = []
        self.models_dirs: list[Path] = []

    def hears(self, recording_name: str, words: list[dict]) -> None:
        self.heard[recording_name] = words

    def ffmpeg_path(self) -> str:
        return "ffmpeg"

    def check(self) -> None:
        pass

    def decode(self, recording: Path, out: Path, rate: int) -> None:
        shutil.copyfile(recording, out)
        self.decoded_from[Path(out)] = recording.name

    def clean(self, raw: Path, out: Path, noise_floor: float) -> None:
        shutil.copyfile(raw, out)
        self.cleaned.append(Path(out).name)
        self.noise_floors.append(noise_floor)

    def whisperx(self, wav: Path, model: str, models_dir: Path) -> list[dict]:
        self.models.append(model)
        self.models_dirs.append(Path(models_dir))
        return [dict(word) for word in self.heard[self.decoded_from[Path(wav)]]]
