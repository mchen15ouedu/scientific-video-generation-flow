"""Each recording's words, kept between Narration runs so a rerun takes seconds, not minutes.

WhisperX transcribes at about real time on the CPU: a quarter of an hour for a
quarter of an hour of recording. Narration is often made again with nothing in
its recordings changed, after a Timed Script change or a change to how takes are
matched. So the words `transcriber.transcribe` returns are kept, one file per
recording, under the key that decides them:

- the recording's sha256 (the fingerprint the registry stores);
- the Whisper model;
- the transcriber's settings (`transcriber.settings`: stretch length, batch size, aligner).

The aligner's checks of takes (`transcriber.align`) are kept in the same file,
keyed by the aligner, the span (its start and end, in seconds into the recording)
and the line text placed in it. A take whose line and words are unchanged is not
aligned again.

So is each kept take's second opinion (spec 54): the take cut out of its recording
and transcribed again on its own (`alone`), keyed by the model, the transcriber's
settings and the stretches of the recording it was cut from. A kept take whose
stretches are unchanged is not transcribed again.

A run transcribes only a recording with no words kept under its key, and aligns
only spans not kept. With `fresh`, it transcribes and aligns everything again
and keeps the new results in place of the old.

The files live in <data root>/productions/P###/transcripts/ (`paths.transcripts_dir`),
beside the narration folder and not in it: each run builds narration.new/ and
swaps it in whole. Results are kept as soon as they are made, so a run that
fails later still saves that work, as the model weights are. A file that can't
be read is heard again, never trusted.

Tests fake `transcriber._whisperx` and `transcriber._align`, as for the rest of the stage.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from media_pipeline import transcriber
from media_pipeline.clock import now
from media_pipeline.files import read_text_exact, write_text_atomic

SCHEMA_VERSION = 1
SPAN_DIGITS = 6  # a span's start and end are matched to the microsecond, past float noise


@dataclass(frozen=True)
class Transcript:
    """The words heard in one recording, and when."""

    words: list[transcriber.Word]
    transcribed: str  # local time with UTC offset, when WhisperX heard these words
    reused: bool  # True when kept from an earlier run


class Transcripts:
    """One Production's kept words and aligner checks."""

    def __init__(self, folder: Path, *, fresh: bool = False):
        self.folder = folder
        self.fresh = fresh
        self._files: dict[str, dict] = {}  # sha256 -> the recording's file, as read or since changed
        self._heard: dict[Path, str] = {}  # each decoded WAV `words` was given -> its recording's sha256

    def words(self, recording: dict, wav: Path, *, model: str, models_dir: Path) -> Transcript:
        """The words in a recording (`recording` is its fingerprint, {"name", "sha256"}; `wav` the
        recording decoded for `transcriber`): kept ones if its key matches, otherwise heard now."""
        kept = self._file(recording)
        self._heard[Path(wav)] = recording["sha256"]
        key = {"model": model, "settings": transcriber.settings()}
        found = next((item for item in kept["transcripts"] if _transcript_key(item) == key), None)
        if found is not None and not self.fresh:
            words = _words(found.get("words"))
            if words is not None:
                return Transcript(words, str(found.get("transcribed")), reused=True)
        words = transcriber.transcribe(wav, model=model, models_dir=models_dir)
        made = {**key, "transcribed": now(), "words": _plain(words)}
        kept["transcripts"] = [item for item in kept["transcripts"] if _transcript_key(item) != key] + [made]
        self._save(recording["sha256"])
        return Transcript(words, made["transcribed"], reused=False)

    def alone(self, recording: dict, pieces: list[tuple[float, float]], *, model: str, models_dir: Path,
              cut: Callable[[], Path]) -> Transcript:
        """The words in stretches of a recording (`pieces`, each start and end in seconds) heard on
        their own, as a second opinion on a take: kept ones if the same stretches were heard by the
        same model and settings, otherwise `cut` writes them to a WAV for `transcriber` and they are
        heard now. `recording` is the recording's fingerprint, {"name", "sha256"}."""
        kept = self._file(recording)
        key = {"model": model, "settings": transcriber.settings(),
               "pieces": [[round(start, SPAN_DIGITS), round(end, SPAN_DIGITS)] for start, end in pieces]}
        found = next((item for item in kept["alone"] if _alone_key(item) == key), None)
        if found is not None and not self.fresh:
            words = _words(found.get("words"))
            if words is not None:
                return Transcript(words, str(found.get("transcribed")), reused=True)
        words = transcriber.transcribe(cut(), model=model, models_dir=models_dir)
        made = {**key, "transcribed": now(), "words": _plain(words)}
        kept["alone"] = [item for item in kept["alone"] if _alone_key(item) != key] + [made]
        self._save(recording["sha256"])
        return Transcript(words, made["transcribed"], reused=False)

    def align(self, spans: list[tuple[Path, str, float, float]], *, models_dir: Path) -> list[list[transcriber.Word]]:
        """`transcriber.align` for spans of WAVs already given to `words`: a span kept (the same
        recording, stretch and text) is reused, and only the others are aligned. With `fresh`, only
        spans aligned in this run are kept."""
        keys = [(self._heard[Path(wav)], _span_key(text, start, end)) for wav, text, start, end in spans]
        kept = {sha256: {_span_key_of(item): item for item in self._files[sha256]["alignments"]}
                for sha256 in {sha256 for sha256, _ in keys}}
        out: list[list[transcriber.Word] | None] = []
        for sha256, key in keys:
            found = kept[sha256].get(key)
            out.append(None if found is None else _words(found.get("words")))
        pending = [n for n, words in enumerate(out) if words is None]
        if not pending:
            return out
        for n, words in zip(pending, transcriber.align([spans[n] for n in pending], models_dir=models_dir)):
            out[n] = words
            sha256, key = keys[n]
            kept_file = self._files[sha256]
            kept_file["alignments"] = [item for item in kept_file["alignments"] if _span_key_of(item) != key]
            kept_file["alignments"].append({**dict(zip(SPAN_FIELDS, key)), "words": _plain(words)})
        for sha256 in {keys[n][0] for n in pending}:
            self._save(sha256)
        return out

    def _file(self, recording: dict) -> dict:
        sha256 = recording["sha256"]
        if sha256 not in self._files:
            self._files[sha256] = _read(self._path(sha256), sha256) or {
                "schema": SCHEMA_VERSION, "sha256": sha256, "transcripts": [], "alignments": []
            }
            self._files[sha256].setdefault("alone", [])  # files kept before spec 54 have no second opinions
            if self.fresh:
                self._files[sha256]["alignments"] = []  # aligned again, as the words are heard again
                self._files[sha256]["alone"] = []
        self._files[sha256]["recording"] = recording["name"]
        return self._files[sha256]

    def _path(self, sha256: str) -> Path:
        return self.folder / f"{sha256}.json"

    def _save(self, sha256: str) -> None:
        write_text_atomic(self._path(sha256), json.dumps(self._files[sha256], indent=1, ensure_ascii=False) + "\n")


SPAN_FIELDS = ("aligner", "start", "end", "text")


def _transcript_key(item: dict) -> dict:
    return {"model": item.get("model"), "settings": item.get("settings")}


def _alone_key(item: dict) -> dict:
    return {"model": item.get("model"), "settings": item.get("settings"), "pieces": item.get("pieces")}


def _span_key(text: str, start: float, end: float) -> tuple:
    return transcriber.ALIGN_MODEL, round(start, SPAN_DIGITS), round(end, SPAN_DIGITS), text


def _span_key_of(item: dict) -> tuple:
    return tuple(item.get(field) for field in SPAN_FIELDS)


def _read(path: Path, sha256: str) -> dict | None:
    """A recording's file, or None if it is missing or not one this module wrote for it."""
    try:
        kept = json.loads(read_text_exact(path))
    except (OSError, ValueError):
        return None
    if not (isinstance(kept, dict) and kept.get("schema") == SCHEMA_VERSION and kept.get("sha256") == sha256):
        return None
    lists = [kept.get("transcripts"), kept.get("alignments"), kept.get("alone", [])]
    if not all(isinstance(items, list) and all(isinstance(item, dict) for item in items) for items in lists):
        return None
    return kept


def _plain(words: list[transcriber.Word]) -> list[list]:
    return [[w.text, w.start, w.end, w.score] for w in words]


def _words(items) -> list[transcriber.Word] | None:
    """Kept words back as `transcriber.Word`s, or None if they aren't what `_plain` wrote."""
    try:
        return [transcriber.Word(str(text), float(start), float(end), None if score is None else float(score))
                for text, start, end, score in items]
    except (TypeError, ValueError):
        return None
