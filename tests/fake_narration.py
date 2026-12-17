"""Fakes of ffmpeg and WhisperX, swapped in at the pipeline's doors to them.

Test recordings are already 16-bit WAVs (silent, at 8 kHz to stay small), so the
fake `decode` copies them and the fake `clean` passes the cut audio through: the
lengths the pipeline cuts are the lengths that land in the media folder. Tests
say which words WhisperX hears in each recording, with their times.

The fake `join` remembers which stretches of which files it joined, and writes a
silent WAV as long as they are with their pauses. So a take cut out on its own and
transcribed again (spec 54) is heard as the words the recording has in those
stretches, unless a test says otherwise (`alone_hears`).
"""

from __future__ import annotations

import shutil
import wave
from array import array
from pathlib import Path

from media_pipeline.takes import spoken_text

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


VOICE = 8_000  # amplitude of the loud sound standing in for a voice: -12 dBFS


def write_silent_wav(path: Path, seconds: float, rate: int = TEST_RATE, hum: int = 0,
                     voice: list[tuple[float, float]] = ()) -> None:
    """A 16-bit mono WAV holding a steady hum of amplitude `hum` (0: silence), and a loud sound
    (amplitude `VOICE`) over each `voice` stretch (start, end seconds)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    samples = array("h", [hum, -hum]) * (round(seconds * rate) // 2)
    for start, end in voice:
        for at in range(round(start * rate), min(round(end * rate), len(samples))):
            samples[at] = VOICE if at % 2 == 0 else -VOICE
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(samples.tobytes())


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
        self.transcribed: list[str] = []  # the recording file names WhisperX transcribed, one per run of it
        self.aligned: list[str] = []  # the line texts the aligner was asked to place, in order
        self.aligner_scores: dict[str, float] = {}  # spelled-out line text -> the score the aligner places its words at
        self.aligner_placings: dict[str, list[tuple]] = {}  # spelled-out line text -> where it places each word
        self.joined: dict[Path, tuple[list[tuple[Path, float, float]], float]] = {}  # file `join` wrote -> (parts, pause)
        self.joins: list[Path] = []  # the files `join` wrote, in order
        self.alone_heard: dict[str, str] = {}  # a take's words in its recording -> what WhisperX hears in it on its own
        self.transcribed_alone: list[str] = []  # each take transcribed on its own: its words in the recording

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

    def join(self, parts: list[tuple[Path, float, float]], out: Path, *, pause: float = 0.0, rate: int) -> None:
        parts = [(Path(source), start, end) for source, start, end in parts]
        self.joined[Path(out)] = (parts, pause)
        self.joins.append(Path(out))
        write_silent_wav(Path(out), sum(end - start for _, start, end in parts) + pause * max(0, len(parts) - 1))

    def alone_hears(self, in_recording: str, alone: str) -> None:
        """A take whose words in its recording read `in_recording` is heard as `alone` when it is
        transcribed again on its own."""
        self.alone_heard[in_recording] = alone

    def whisperx(self, wav: Path, model: str, models_dir: Path) -> list[dict]:
        if Path(wav) in self.joined:
            return self._alone(Path(wav))
        self.models.append(model)
        self.models_dirs.append(Path(models_dir))
        self.transcribed.append(self.decoded_from[Path(wav)])
        return [dict(word) for word in self.heard[self.decoded_from[Path(wav)]]]

    # The aligner, placing a line's own text (its numbers spelled out) in a stretch of a recording.
    # By default it puts each of the line's words where WhisperX heard the same word (a heard "1856"
    # counts as "eighteen fifty six"), as sure of it as WhisperX was; a word WhisperX heard
    # differently or not at all it squeezes in just after the word before, barely sure (UNHEARD).
    # `aligner_hears(text, score)` makes it place every word of `text` at `score`: the recording
    # carries the line as written, however WhisperX wrote it. `aligner_places(text, words)` makes
    # it place the line's spelled-out words at the given (word, start, end, score).

    UNHEARD = 0.1

    def aligner_hears(self, text: str, score: float) -> None:
        self.aligner_scores[spoken_text(text)] = score

    def aligner_places(self, text: str, words: list[tuple[str, float, float, float]]) -> None:
        self.aligner_placings[spoken_text(text)] = words

    def align(self, spans: list[tuple[Path, str, float, float]], models_dir: Path) -> list[list[dict]]:
        out = []
        for wav, text, start, end in spans:
            self.aligned.append(text)
            if text in self.aligner_placings:
                out.append([{"word": w, "start": s, "end": e, "score": score}
                            for w, s, e, score in self.aligner_placings[text]])
                continue
            heard = [w for w in self.heard[self.decoded_from[Path(wav)]]
                     if "start" in w and start <= w["start"] and w["end"] <= end]
            spoken = [(_plain(part), w) for w in heard for part in spoken_text(w["word"]).split()]
            scores: dict[str, float | None] = {}
            for plain, w in spoken:
                scores.setdefault(plain, w.get("score"))
            words, at, t = [], 0, heard[0]["start"] if heard else start
            for token in text.split():
                score = self.aligner_scores.get(text, scores.get(_plain(token), self.UNHEARD))
                match = next((k for k in range(at, len(spoken)) if spoken[k][0] == _plain(token)), None)
                if match is None:
                    words.append({"word": token, "start": round(t, 3), "end": round(t + 0.01, 3), "score": score})
                    t += 0.01
                else:
                    w = spoken[match][1]
                    words.append({"word": token, "start": w["start"], "end": w["end"], "score": score})
                    at, t = match + 1, w["end"]
            out.append(words)
        return out


    def _alone(self, clip: Path) -> list[dict]:
        """The words in a take cut out on its own: those the recording has in its stretches, at
        their times in the clip, or what `alone_hears` says it sounds like."""
        parts, _ = self.joined[clip]
        words, offset = [], 0.0
        for source, start, end in parts:
            for w in self.heard[self.decoded_from[source]]:
                if "start" in w and start <= (w["start"] + w["end"]) / 2 < end:
                    words.append({**w, "start": round(offset + w["start"] - start, 3),
                                  "end": round(offset + w["end"] - start, 3)})
            offset += end - start
        said = " ".join(w["word"] for w in words)
        self.transcribed_alone.append(said)
        if said not in self.alone_heard:
            return words
        tokens = self.alone_heard[said].split()
        step = offset / max(1, len(tokens))
        return [{"word": token, "start": round(n * step, 3), "end": round((n + 0.8) * step, 3), "score": 0.95}
                for n, token in enumerate(tokens)]


def _plain(word: str) -> str:
    return "".join(ch for ch in word.lower() if ch.isalnum())
