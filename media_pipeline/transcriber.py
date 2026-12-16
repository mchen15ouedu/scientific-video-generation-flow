"""The pipeline's one door to speech recognition: WhisperX, on the CPU.

`transcribe` turns a 16 kHz mono WAV into words with start and end times (in
seconds) and an alignment score. WhisperX transcribes with a Whisper model
(`small.en` by default, about 1 GB of memory) and then aligns every word with a
wav2vec2 model, which gives tighter word timings than Whisper alone.

`align` places a known text (a Timed Script line) in a stretch of audio with the
same wav2vec2 aligner, without Whisper: its scores say whether the recording
carries those words as written, however Whisper heard them.

Model weights download once into <data root>/models, outside OneDrive.
Tests replace `_whisperx` and `_align`, the two functions that run the models.
"""

from __future__ import annotations

import contextlib
import importlib.util
import math
import os
import sys
import warnings
from dataclasses import dataclass
from pathlib import Path

from media_pipeline.errors import PipelineError

DEFAULT_MODEL = "small.en"
SAMPLE_RATE = 16_000  # what Whisper listens at
BATCH_SIZE = 4  # small batches keep peak memory low on the CPU (about 2.2 GB peak with small.en)
# Whisper leaves out a sentence repeated within one stretch of audio it decodes, which
# would hide every retake. With the default 30 s stretches a repeated sentence vanished;
# 8 s ones still dropped words; 4 s ones kept every take (tested 2026-12-01, small.en),
# at about real time on this laptop's CPU.
CHUNK_SECONDS = 4
ALIGN_MODEL = "WAV2VEC2_ASR_BASE_960H"  # the wav2vec2 word aligner (WhisperX's default for English)
INSTALL = (
    "C:/media_pipeline_data/venv/Scripts/python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu "
    "--extra-index-url https://pypi.org/simple torch==2.8.0 torchaudio==2.8.0 torchvision==0.23.0 whisperx==3.8.6 "
    "truststore"
)


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # seconds from the start of the recording
    end: float
    score: float | None  # alignment confidence 0-1; None when the aligner could not place the word


def settings() -> dict:
    """Everything besides the Whisper model that changes the words `transcribe` returns. Words kept
    from an earlier run (`transcripts`) are reused only while these are the same."""
    return {"chunk_seconds": CHUNK_SECONDS, "batch_size": BATCH_SIZE, "aligner": ALIGN_MODEL}


def check() -> None:
    """Fail before any work is done if WhisperX is not installed."""
    if importlib.util.find_spec("whisperx") is None:
        raise PipelineError(f"WhisperX is not installed in the pipeline's venv. Install it with:\n  {INSTALL}")


def transcribe(wav: Path, *, model: str, models_dir: Path) -> list[Word]:
    """The words spoken in `wav`, in order, each with a start and end time."""
    return _words(_whisperx(wav, model, models_dir))


def align(spans: list[tuple[Path, str, float, float]], *, models_dir: Path) -> list[list[Word]]:
    """For each (16 kHz mono WAV, text, start, end), the text's own words placed in that stretch of
    the audio by the wav2vec2 aligner, each with its score: how confidently the recording carries
    those words as written. Words the aligner cannot spell (digits) come back with no score."""
    if not spans:
        return []
    return [_words(raw) for raw in _align(spans, models_dir)]


def _words(raw: list[dict]) -> list[Word]:
    """Clean WhisperX's word list. The aligner gives no time to tokens it cannot spell out
    (digits, symbols such as "£13.60"), so those take the times of the words around them."""
    items = [item for item in raw if str(item.get("word", "")).strip()]
    starts = [_number(item.get("start")) for item in items]
    ends = [_number(item.get("end")) for item in items]
    words = []
    for n, item in enumerate(items):
        start, end = starts[n], ends[n]
        if start is None:
            start = next((e for e in reversed(ends[:n]) if e is not None), None)
            if start is None:
                start = next((s for s in starts[n + 1 :] if s is not None), 0.0)
        if end is None:
            end = next((s for s in starts[n + 1 :] if s is not None), start)
        end = max(end, start)
        words.append(Word(str(item["word"]).strip(), round(start, 3), round(end, 3), _number(item.get("score"))))
    return words


def _number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _whisperx(wav: Path, model: str, models_dir: Path) -> list[dict]:
    """Run WhisperX on a 16 kHz mono WAV: [{"word", "start", "end", "score"}, ...].
    WhisperX logs to stdout, where the CLI prints its JSON, so its output goes to stderr."""
    check()
    with contextlib.redirect_stdout(sys.stderr):
        return _run_whisperx(wav, model, models_dir)


def _run_whisperx(wav: Path, model: str, models_dir: Path) -> list[dict]:
    whisperx = _import_whisperx()
    models_dir.mkdir(parents=True, exist_ok=True)
    audio = _read_wav(wav)
    asr = whisperx.load_model(
        model, "cpu", compute_type="int8", language="en", download_root=str(models_dir / "whisper")
    )
    result = asr.transcribe(audio, batch_size=BATCH_SIZE, language="en", chunk_size=CHUNK_SECONDS)
    del asr
    aligner, metadata = whisperx.load_align_model(
        language_code="en", device="cpu", model_name=ALIGN_MODEL, model_dir=str(models_dir / "align")
    )
    aligned = whisperx.align(result["segments"], aligner, metadata, audio, "cpu", return_char_alignments=False)
    return _plain(aligned["word_segments"])


def _align(spans: list[tuple[Path, str, float, float]], models_dir: Path) -> list[list[dict]]:
    """Run the WhisperX aligner on each span's own text: per span, [{"word", "start", "end", "score"}, ...].
    Its logging goes to stderr, like `_whisperx`'s."""
    check()
    with contextlib.redirect_stdout(sys.stderr):
        return _run_align(spans, models_dir)


def _run_align(spans: list[tuple[Path, str, float, float]], models_dir: Path) -> list[list[dict]]:
    whisperx = _import_whisperx()
    models_dir.mkdir(parents=True, exist_ok=True)
    aligner, metadata = whisperx.load_align_model(
        language_code="en", device="cpu", model_name=ALIGN_MODEL, model_dir=str(models_dir / "align")
    )
    audio: dict[Path, object] = {}
    out = []
    for wav, text, start, end in spans:
        if wav not in audio:
            audio[wav] = _read_wav(wav)
        # One segment per span: aligning several at once lets WhisperX split them into sentences
        # of its own, and a line's words could no longer be told from its neighbours'.
        result = whisperx.align([{"text": text, "start": start, "end": end}], aligner, metadata, audio[wav], "cpu",
                                return_char_alignments=False)
        out.append(_plain(result["word_segments"]))
    return out


def _import_whisperx():
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    try:
        import truststore  # the OU network needs the Windows certificate store for model downloads

        truststore.inject_into_ssl()
    except ImportError:
        pass
    with warnings.catch_warnings():
        # torchcodec warns at length that it cannot find FFmpeg's shared libraries; only
        # speaker diarization uses it, and this stage does not.
        warnings.simplefilter("ignore")
        import whisperx
    return whisperx


def _plain(words: list[dict]) -> list[dict]:
    """WhisperX's words with numpy floats turned into plain floats."""
    return [
        {key: value if key == "word" else float(value) for key, value in word.items()
         if key in ("word", "start", "end", "score")}
        for word in words
    ]


def _read_wav(wav: Path):
    """A 16-bit mono 16 kHz WAV as the float32 array WhisperX takes."""
    import wave

    import numpy as np

    with wave.open(str(wav), "rb") as f:
        if (f.getnchannels(), f.getsampwidth(), f.getframerate()) != (1, 2, SAMPLE_RATE):
            raise PipelineError(f"{wav} must be 16-bit mono at {SAMPLE_RATE} Hz for transcription.")
        frames = f.readframes(f.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
