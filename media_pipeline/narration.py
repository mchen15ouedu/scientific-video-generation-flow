"""Narration: the deterministic half of turning the creator's recording into clean Narration.

The creator reads the approved Timed Script, Segment lines and Hooks, into one or
more recordings named after the Production (`P001-....m4a`) and puts them in the
Narration Drop. `process` then:

1. transcribes each recording with word timings (WhisperX, `transcriber`), or reuses
   the words kept from an earlier run of the same recording and model (`transcripts`);
2. finds every line's takes and keeps the last clean one (`takes`);
3. cuts each Segment and Hook from its kept takes, shortening long silences inside
   a sentence (a stretch between two words that the recording shows is at least
   `QUIET_BELOW_SPEECH_DB` quieter than the creator's voice for longer than
   `MAX_PAUSE` keeps `KEEP_PAUSE`; anything louder stays, whatever the word timings
   say; sentences keep `LINE_PAD` of room tone on each side), so
   every line's time in the clean file is known exactly;
4. applies light noise reduction and levels the volume (ffmpeg, `audio`);
5. records it: registry, narration.json (what later stages read), the measured
   speaking pace, and the Production Doc's `## Narration` report.

Recordings are heard oldest first (by modification time, then name), so a take
in a newer recording beats one in an older recording. Only whole sentences are
ever cut (ADR 0005): a line that cannot be found is reported, not patched.
"""

from __future__ import annotations

import json
import math
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path

from media_pipeline import audio, drops, estimates, takes, transcriber
from media_pipeline.clock import mmss, now
from media_pipeline.errors import PipelineError
from media_pipeline.files import fingerprint, read_text_exact, remove_folder, swap_folder, write_text_atomic
from media_pipeline.paths import Paths, staging_dir
from media_pipeline.production_doc import cell, write_section
from media_pipeline.registry import Production, Registry
from media_pipeline.timed_script import line_label, line_texts
from media_pipeline.transcripts import Transcripts

SECTION = "Narration"
AFTER = "Timed Script"
SCHEMA_VERSION = 1
CUT_RATE = 48_000  # recordings are decoded to this rate before cutting

LINE_PAD = 0.25  # seconds of room tone kept before and after each sentence
MAX_PAUSE = 0.6  # a silence inside a sentence longer than this is shortened ...
KEEP_PAUSE = 0.35  # ... to this
QUIET_BELOW_SPEECH_DB = 20.0  # a stretch is silence while it stays this many dB below the creator's speaking level
SPEECH_SECONDS = 120  # enough of the creator's words to measure how loud they speak
QUIET_FRAME = 0.02  # seconds of audio per loudness measurement
ROOM_TONE_MARGIN = 0.1  # seconds kept clear of any word when measuring the room's noise floor
ROOM_TONE_SECONDS = 30  # enough room tone to measure
ALIGN_PAD = 0.15  # seconds of audio either side of a take when its own line is aligned to it


@dataclass(frozen=True)
class Piece:
    recording: int
    start: float
    end: float


# Finding recordings.


def recordings_by_production(paths: Paths) -> dict[str, list[Path]]:
    """Audio files in the Narration Drop whose names start with a Production code, oldest first."""
    return drops.by_production(paths.narration_drop)


def parts_by_id(record: dict) -> dict[str, dict]:
    """Each Segment's and Hook's clean Narration in a Narration record, by ID (`seg1`, `short1.hook`)."""
    return {part["id"]: part for part in record["segments"] + record["hooks"]}


def list_drop(paths: Paths, registry: Registry) -> dict:
    """What is in the Narration Drop: per Production, its recordings, whether they are new since
    its Narration was last made, and whether it is ready for Narration. Creates the Drop if it
    is missing, so the folder it names is there to put recordings in."""
    paths.narration_drop.mkdir(parents=True, exist_ok=True)
    productions, unknown = [], []
    for code, files in recordings_by_production(paths).items():
        production = registry.get(code)
        if production is None:
            unknown += [path.name for path in files]
            continue
        fingerprints = [fingerprint(path) for path in files]
        made = production.narration
        problem = _not_ready(paths, production)
        productions.append(
            {
                "code": code,
                "question": production.question,
                "recordings": [path.name for path in files],
                "new": made is None or made["recordings"] != fingerprints,
                "ready": problem is None,
                "not_ready": problem,
            }
        )
    return {"drop": str(paths.narration_drop), "productions": productions, "unknown": unknown}


# Processing.


def process(paths: Paths, production: Production, *, model: str = transcriber.DEFAULT_MODEL,
            fresh: bool = False) -> dict:
    """Make the clean Narration for one Production from its recordings, and record it. Words kept
    from an earlier run of the same recording and model are reused, unless `fresh`."""
    code = production.code
    problem = _not_ready(paths, production)
    if problem:
        raise PipelineError(f"{problem} Nothing written.")
    script = _timed_script(paths, code)
    doc = paths.production_doc(code)
    if not doc.exists():
        raise PipelineError(f"No Production Doc at {doc}; run `pickup apply` to recreate it (with {{}}, or with decisions for any new Ideas waiting, since every run recreates missing docs). Nothing written.")
    recordings = recordings_by_production(paths).get(code)
    if not recordings:
        raise PipelineError(
            f"No recording for {code} in the Narration Drop ({paths.narration_drop}). Name it after the "
            f"Production, such as {code}-narration.m4a. Nothing written."
        )
    audio.ffmpeg_path()
    transcriber.check()
    estimates.load(paths)  # a broken speaking-pace.json or estimates config fails now, not after recording
    fingerprints = [fingerprint(path) for path in recordings]

    folder = paths.narration_dir(code)
    staging = staging_dir(folder)
    remove_folder(staging)
    work = staging / "work"
    work.mkdir(parents=True)
    kept = Transcripts(paths.transcripts_dir(code), fresh=fresh)
    try:
        record = _make(paths, code, script, recordings, model, staging, work, kept, fingerprints)
    except BaseException:
        remove_folder(staging)
        raise
    swap_folder(staging, folder, "the Narration", nothing="Nothing written.")

    at = now()
    record = {"schema": SCHEMA_VERSION, "code": code, "processed": at, "model": model, "folder": str(folder), **record}
    pace = record["pace"]
    registry = Registry.load(paths.registry)
    registry.record_narration(
        code, at, fingerprints, pace["seconds"], len(record["unmatched"]), pace["words_per_minute"]
    )
    registry.save()
    write_text_atomic(paths.narration_record(code), json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    pooled = estimates.record_measured_pace(paths, code, pace["words"], pace["seconds"], at)
    doc_text = read_text_exact(doc)
    write_text_atomic(doc, write_section(doc_text, SECTION, render(record, script, pooled), after=AFTER))
    return {
        "code": code,
        "recordings": [path.name for path in recordings],
        "transcripts": {item["name"]: _transcript_note(item) for item in record["recordings"]},
        "seconds": pace["seconds"],
        "segments": {part["id"]: part["seconds"] for part in record["segments"]},
        "hooks": {part["id"]: part["seconds"] for part in record["hooks"]},
        "unmatched": record["unmatched"],
        "unclean": record["unclean"],
        "pace": {**pace, "used_for_estimates": pooled},
        "folder": str(folder),
        "doc": str(doc),
    }


def _not_ready(paths: Paths, production: Production) -> str | None:
    code = production.code
    if production.script is None or not paths.timed_script(code).exists():
        return f"{code} has no Timed Script yet, so there is nothing to match its Narration to."
    if not production.script_approved:
        return (
            f"{code}'s Timed Script has no Script Approval yet and can still change, so its Narration is not "
            f"made. Run /approve-script {code} once you have reviewed it."
        )
    return None


def _timed_script(paths: Paths, code: str) -> dict:
    path = paths.timed_script(code)
    try:
        script = json.loads(read_text_exact(path))
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineError(f"Cannot read {code}'s Timed Script {path}: {error}. Nothing written.") from error
    if script.get("schema") != 1:
        raise PipelineError(f"{path} has schema {script.get('schema')!r}; this stage reads schema 1. Nothing written.")
    return script


@dataclass(frozen=True)
class Heard:
    """A Production's recordings, decoded and transcribed."""

    recordings: list[Path]  # the originals in the Narration Drop, in the order they are heard
    sources: list[Path]  # each decoded for cutting
    lengths: list[float]  # seconds
    words: list[takes.Heard]
    noise_floor: float  # dBFS, measured between words
    speech_level: float | None  # dBFS, measured inside words; None if it couldn't be


def _make(paths, code, script, recordings, model, staging: Path, work: Path, kept: Transcripts,
          fingerprints: list[dict]) -> dict:
    """Transcribe (or reuse the words `kept` from an earlier run), match and cut into `staging`;
    return the record's body."""
    words: list[takes.Heard] = []
    sources: list[Path] = []
    for_words: list[Path] = []
    transcripts = []
    for n, recording in enumerate(recordings):
        for_words.append(work / f"{n}.16k.wav")
        audio.decode(recording, for_words[n], transcriber.SAMPLE_RATE)
        transcripts.append(kept.words(fingerprints[n], for_words[n], model=model, models_dir=paths.models_dir))
        words += [takes.Heard(n, w.text, w.start, w.end, w.score) for w in transcripts[n].words]
        source = work / f"{n}.wav"
        audio.decode(recording, source, CUT_RATE)
        sources.append(source)

    def verify(spans: list[takes.Span]) -> list[list[tuple]]:
        """Align each take's own line to its stretch of the recording (`ALIGN_PAD` either side):
        per span, (word, score, start, end). A span aligned in an earlier run is reused."""
        placed = kept.align(
            [(for_words[n], text, max(0.0, start - ALIGN_PAD), end + ALIGN_PAD) for n, text, start, end in spans],
            models_dir=paths.models_dir,
        )
        return [[(w.text, w.score, w.start, w.end) for w in line] for line in placed]

    parts = _parts(script)
    lines = [(line["id"], line["text"]) for part in parts for line in part["lines"]]
    chosen = takes.choose(lines, words, verify=verify)
    if not any(chosen.values()):
        raise PipelineError(
            f"None of {code}'s Timed Script lines were found in {', '.join(path.name for path in recordings)}. "
            "Is it the right recording? Nothing written."
        )

    heard = Heard(recordings, sources, [_wav_seconds(s) for s in sources], words, _noise_floor(sources, words),
                  _speech_level(sources, words))
    made = {"segments": [], "hooks": []}
    for part in parts:
        made[part["kind"]].append(_cut_part(part, chosen, heard, staging, work))
    remove_folder(work)
    write_text_atomic(
        staging / "transcript.json",
        json.dumps(
            [
                {"recording": recording.name,
                 "words": [{"text": w.text, "start": w.start, "end": w.end, "score": w.score}
                           for w in words if w.recording == n]}
                for n, recording in enumerate(recordings)
            ],
            indent=1, ensure_ascii=False,
        ) + "\n",
    )

    words_of = {line["id"]: line for part in parts for line in part["lines"]}
    unmatched = [
        {"line": line_id, "text": words_of[line_id]["text"], "closest": _closest(words_of[line_id]["text"], heard)}
        for line_id, _ in lines
        if chosen[line_id] is None
    ]
    unclean = [
        {"line": line_id, "text": words_of[line_id]["text"], "match": choice.take.ratio,
         "missing": _missing(words_of[line_id]["text"], choice.take), "cut_short": choice.take.cut_short}
        for line_id, _ in lines
        if (choice := chosen[line_id]) is not None and not choice.take.clean
    ]
    spoken = sum(words_of[line["id"]]["words"] for part in made["segments"] for line in part["lines"])
    seconds = round(sum(part["seconds"] for part in made["segments"]), 3)
    return {
        "recordings": [
            {"name": path.name, "seconds": round(length, 3), "transcribed": transcript.transcribed,
             "reused": transcript.reused}
            for path, length, transcript in zip(recordings, heard.lengths, transcripts)
        ],
        "noise_floor_db": heard.noise_floor,
        "speech_level_db": heard.speech_level,
        **made,
        "unmatched": unmatched,
        "unclean": unclean,
        "pace": {
            "words": spoken,
            "seconds": seconds,
            "words_per_minute": round(spoken * 60 / seconds, 1) if seconds else 0.0,
        },
    }


def _parts(script: dict) -> list[dict]:
    """The Segments, then the Hooks: each becomes one clean Narration file."""
    parts = [
        {"kind": "segments", "id": segment["id"], "title": segment["title"], "lines": segment["lines"],
         "planned_seconds": round(segment["end"] - segment["start"], 1)}
        for segment in script["segments"]
    ]
    parts += [
        {"kind": "hooks", "id": short["hook"]["id"], "short": short["id"], "lines": [short["hook"]],
         "planned_seconds": None}
        for short in script["shorts"]
    ]
    return parts


def _cut_part(part, chosen, heard: Heard, staging: Path, work: Path) -> dict:
    """Cut one Segment or Hook from its kept takes, then clean it. Line and word times are
    seconds into the clean file."""
    pieces: list[Piece] = []
    lines = []
    offset = 0.0
    rate = _wav_rate(heard.sources[0])
    for line in part["lines"]:
        choice = chosen[line["id"]]
        if choice is None:
            continue
        take = choice.take
        line_pieces = _pieces(take, heard)
        start = offset
        words = []
        for piece in line_pieces:
            for w in heard.words[take.first : take.last + 1]:
                if piece.start <= w.start < piece.end:
                    words.append({"text": w.text, "start": round(offset + w.start - piece.start, 3),
                                  "end": round(offset + min(w.end, piece.end) - piece.start, 3)})
            offset += (round(piece.end * rate) - round(piece.start * rate)) / rate
        pieces += line_pieces
        first = heard.words[take.first]
        take_start, take_end = takes.edges(take, heard.words)
        lines.append(
            {
                "id": line["id"],
                "start": round(start, 3),
                "end": round(offset, 3),
                "take": {
                    "recording": heard.recordings[first.recording].name,
                    "start": take_start,
                    "end": take_end,
                    "match": take.ratio,
                    "clean": take.clean,
                    "takes": choice.takes,
                    "found_by": take.found_by,
                    "aligned": take.aligned,
                    "missing": _missing(line["text"], take),
                    "cut_short": take.cut_short,
                    "shortened": _shortened(line_pieces),
                },
                "words": words,
            }
        )
    record = {key: part[key] for key in ("id", "title", "short") if key in part}
    if not pieces:
        return {**record, "file": None, "seconds": 0.0, "planned_seconds": part["planned_seconds"], "lines": []}
    raw = work / f"{part['id']}.raw.wav"
    _cut(pieces, heard.sources, raw)
    name = f"{part['id']}.wav"
    audio.clean(raw, staging / name, heard.noise_floor)
    return {**record, "file": name, "seconds": round(_wav_seconds(staging / name), 3),
            "planned_seconds": part["planned_seconds"], "lines": lines}


def _noise_floor(sources: list[Path], words: list[takes.Heard]) -> float:
    """The room's noise floor in dBFS: the loudness of the recordings where nobody speaks (at
    least `ROOM_TONE_MARGIN` from any word), over up to `ROOM_TONE_SECONDS` of it."""
    total, count = 0, 0
    budget = ROOM_TONE_SECONDS
    for n, source in enumerate(sources):
        with wave.open(str(source), "rb") as f:
            if f.getsampwidth() != 2 or f.getnchannels() != 1:
                continue
            rate, frames = f.getframerate(), f.getnframes()
            edges = [0.0, *(t for w in words if w.recording == n for t in (w.start, w.end)), frames / rate]
            for quiet_start, quiet_end in zip(edges[::2], edges[1::2]):
                start, end = quiet_start + ROOM_TONE_MARGIN, min(quiet_end - ROOM_TONE_MARGIN, quiet_start + budget)
                if end - start < ROOM_TONE_MARGIN:
                    continue
                f.setpos(round(start * rate))
                samples = array("h", f.readframes(round((end - start) * rate)))
                total += sum(s * s for s in samples)
                count += len(samples)
                budget -= end - start
                if budget <= 0:
                    break
    if not count:
        return audio.DEFAULT_NOISE_FLOOR
    if not total:
        return audio.NOISE_FLOOR_RANGE[0]
    return round(10 * math.log10(total / count / 32768**2), 1)


def _speech_level(sources: list[Path], words: list[takes.Heard]) -> float | None:
    """How loud the creator speaks, in dBFS: the median loudness of `QUIET_FRAME` frames inside the
    words Whisper heard, over up to `SPEECH_SECONDS` of them. None if nothing could be measured, or
    the words are digital silence (then only digital silence counts as quiet)."""
    frames: list[float] = []  # mean square of each frame
    budget = SPEECH_SECONDS
    for n, source in enumerate(sources):
        with wave.open(str(source), "rb") as f:
            if f.getsampwidth() != 2 or f.getnchannels() != 1:
                continue
            rate = f.getframerate()
            step = max(1, round(QUIET_FRAME * rate))
            for word in (w for w in words if w.recording == n):
                f.setpos(round(word.start * rate))
                samples = array("h", f.readframes(round((word.end - word.start) * rate)))
                frames += [sum(x * x for x in samples[at : at + step]) / step
                           for at in range(0, len(samples) - step + 1, step)]
                budget -= word.end - word.start
                if budget <= 0:
                    break
        if budget <= 0:
            break
    middle = sorted(frames)[len(frames) // 2] if frames else 0
    return round(10 * math.log10(middle / 32768**2), 1) if middle else None


def _pieces(take: takes.Take, heard: Heard) -> list[Piece]:
    """The stretches of its recording a take is cut from: the words (or, past them, where the
    aligner placed the line's start and end), `LINE_PAD` either side (never reaching halfway to a
    neighbouring word), and long silences shortened.

    A silence is found in the recording itself, never from the word timings alone: Whisper often
    gives a spoken number ("2100", "1.8") far less time than it took to say, so the gap after it
    can be full of voice (spec 52)."""
    words = heard.words[take.first : take.last + 1]
    n = words[0].recording
    opening, closing = takes.edges(take, heard.words)
    before = heard.words[take.first - 1] if take.first > 0 and heard.words[take.first - 1].recording == n else None
    after = (heard.words[take.last + 1]
             if take.last + 1 < len(heard.words) and heard.words[take.last + 1].recording == n else None)
    low = min((before.end + opening) / 2, opening) if before else 0.0
    high = max((closing + after.start) / 2, closing) if after else heard.lengths[n]
    pieces = []
    start = max(opening - LINE_PAD, low, 0.0)
    for previous, word in zip(words, words[1:]):
        if word.start - previous.end <= MAX_PAUSE:
            continue
        for quiet_start, quiet_end in _quiet_runs(heard.sources[n], previous.end, word.start, heard.speech_level):
            if quiet_end - quiet_start > MAX_PAUSE:
                pieces.append(Piece(n, start, quiet_start + KEEP_PAUSE / 2))
                start = quiet_end - KEEP_PAUSE / 2
    pieces.append(Piece(n, start, min(closing + LINE_PAD, high, heard.lengths[n])))
    return pieces


def _quiet_runs(source: Path, start: float, end: float, speech_level: float | None) -> list[tuple[float, float]]:
    """The stretches of `source` between `start` and `end` (seconds) that stay at least
    `QUIET_BELOW_SPEECH_DB` below the creator's `speech_level` (dBFS; None: only digital silence is
    quiet), measured `QUIET_FRAME` at a time. Measured against the voice, not the room: a browser
    recorder's noise suppression can leave the room at digital silence, where any breath would
    count as sound. A recording that can't be measured has none, so nothing in it is shortened."""
    with wave.open(str(source), "rb") as f:
        if f.getsampwidth() != 2 or f.getnchannels() != 1:
            return []
        rate = f.getframerate()
        first, last = max(0, round(start * rate)), min(f.getnframes(), round(end * rate))
        if last <= first:
            return []
        f.setpos(first)
        samples = array("h", f.readframes(last - first))
    limit = 0.0 if speech_level is None else 32768**2 * 10 ** ((speech_level - QUIET_BELOW_SPEECH_DB) / 10)
    step = max(1, round(QUIET_FRAME * rate))
    runs, run_start = [], None
    for at in range(0, len(samples), step):
        frame = samples[at : at + step]
        quiet = sum(x * x for x in frame) / len(frame) <= limit
        if quiet and run_start is None:
            run_start = at
        elif not quiet and run_start is not None:
            runs.append((run_start, at))
            run_start = None
    if run_start is not None:
        runs.append((run_start, len(samples)))
    return [(start + a / rate if a else start, start + b / rate if b < len(samples) else end) for a, b in runs]


def _shortened(pieces: list[Piece]) -> list[dict]:
    """Where a take's pieces join, the silence taken out: seconds into its recording, and how long."""
    return [{"at": round(one.end, 3), "seconds": round(two.start - one.end, 3)} for one, two in zip(pieces, pieces[1:])]


def _cut(pieces: list[Piece], sources: list[Path], out: Path) -> None:
    """Join the pieces, sample-exact, into one WAV."""
    readers = {}
    try:
        for n in {piece.recording for piece in pieces}:
            readers[n] = wave.open(str(sources[n]), "rb")
        params = {reader.getparams()[:3] for reader in readers.values()}
        if len(params) != 1:
            raise PipelineError("The decoded recordings differ in channels, sample width or rate.")
        channels, width, rate = params.pop()
        with wave.open(str(out), "wb") as writer:
            writer.setnchannels(channels)
            writer.setsampwidth(width)
            writer.setframerate(rate)
            for piece in pieces:
                reader = readers[piece.recording]
                first = min(round(piece.start * rate), reader.getnframes())
                last = min(round(piece.end * rate), reader.getnframes())
                reader.setpos(first)
                writer.writeframes(reader.readframes(last - first))
    finally:
        for reader in readers.values():
            reader.close()


def _missing(text: str, take: takes.Take) -> dict | None:
    """The line's opening and closing words its take has no heard word for: {"start", "end"}, each
    the words as written or None; None when the take holds the whole line. Either the creator left
    them out, or Whisper heard nothing like them and the cut lost them: the creator listens to tell."""
    at_start, at_end = take.missing
    if not (at_start or at_end):
        return None
    words = [word for word in text.split() if takes.normalize(word)]

    def quoted(part: list[str]) -> str | None:
        return " ".join(part).rstrip(",.;:!?") if part else None

    return {"start": quoted(words[:at_start]), "end": quoted(words[len(words) - at_end:] if at_end else [])}


def _missing_note(missing: dict | None, cut_short: bool = False) -> str:
    notes = ["it runs into another take's words, so it may be cut short"] if cut_short else []
    if not missing:
        return " (" + "; ".join(notes) + ")" if notes else ""
    if missing.get("start"):
        notes.append(f"its opening words \"{missing['start']}\" are not in the take")
    if missing.get("end"):
        notes.append(f"its closing words \"{missing['end']}\" are not in the take")
    return " (" + "; ".join(notes) + ")"


def _closest(text: str, heard: Heard) -> dict | None:
    """The heard words that sound most like an unmatched line, so the creator can tell a mishearing
    from a slip: {"heard", "recording", "start", "match"}, or None if nothing sounds like it."""
    found = takes.closest(text, heard.words)
    if found is None:
        return None
    ratio, first, last = found
    words = heard.words[first : last + 1]
    return {"heard": " ".join(w.text for w in words), "recording": heard.recordings[words[0].recording].name,
            "start": words[0].start, "match": ratio}


def _wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as f:
        return f.getnframes() / f.getframerate()


def _wav_rate(path: Path) -> int:
    with wave.open(str(path), "rb") as f:
        return f.getframerate()


# The report in the Production Doc.


def _transcript_note(recording: dict) -> str:
    """A recording's words in a Narration record: "transcribed" this run, or "reused from <date>"."""
    return f"reused from {recording['transcribed'][:10]}" if recording["reused"] else "transcribed"


def _heard_note(closest: dict | None) -> str:
    if not closest:
        return " (nothing in the recording sounds like it)"
    return (f" (closest heard, {closest['match']:.0%} alike, in {closest['recording']} at "
            f"{mmss(closest['start'])}: \"{closest['heard']}\")")


def render(record: dict, script: dict, pooled: float | None) -> str:
    """The Production Doc's `## Narration` body."""
    segments, hooks = record["segments"], record["hooks"]
    pace = record["pace"]
    unmatched, unclean = record["unmatched"], record["unclean"]
    total = len([line for s in script["segments"] for line in s["lines"]]) + len(script["shorts"])
    names = ", ".join(r["name"] for r in record["recordings"])
    plural = "s" if len(record["recordings"]) > 1 else ""
    out = [
        f"_Made {record['processed'][:10]} from {len(record['recordings'])} recording{plural} ({names}). "
        f"Clean Narration runs {mmss(pace['seconds'])} over {len(segments)} Segments, plus "
        f"{len(hooks)} Hooks; {total - len(unmatched)} of {total} lines found. Files: {record['folder']}._",
        "",
    ]
    if unmatched:
        out += [
            "**Lines not found.** No take of these was found in the recording. Record them into a new file whose "
            f"name starts with {record['code']}, put it in the Narration Drop, and the Narration is made again; "
            "the newest clean take of each line wins.",
            "",
        ]
        out += [f"- {line_label(item['line'])}: {item['text']}{_heard_note(item.get('closest'))}" for item in unmatched]
        out.append("")
    if unclean:
        out += ["**No clean take.** The closest take was kept; listen to these before rendering.", ""]
        out += [
            f"- {line_label(item['line'])} ({item['match']:.0%} match): {item['text']}"
            f"{_missing_note(item.get('missing'), item.get('cut_short', False))}"
            for item in unclean
        ]
        out.append("")
    out += ["### Recordings", "", "| Recording | Length | Words |", "|---|---|---|"]
    out += [f"| {cell(item['name'])} | {mmss(item['seconds'])} | {_transcript_note(item)} |"
            for item in record["recordings"]]
    out += ["", "### Segments", "", "| Segment | Title | Planned | Narration | Lines |", "|---|---|---|---|---|"]
    planned_lines = {segment["id"]: len(segment["lines"]) for segment in script["segments"]}
    for number, part in enumerate(segments, 1):
        out.append(
            f"| {number} | {cell(part['title'])} | {mmss(part['planned_seconds'])} | "
            f"{mmss(part['seconds']) if part['file'] else 'missing'} | "
            f"{len(part['lines'])} of {planned_lines[part['id']]} |"
        )
    out += ["", "### Hooks", "", "| Short | Hook | Narration |", "|---|---|---|"]
    texts = line_texts(script)
    for part in hooks:
        number = part["short"].removeprefix("short")
        out.append(
            f"| {number} | {cell(texts[part['id']])} | {mmss(part['seconds']) if part['file'] else 'missing'} |"
        )
    out += ["", "### Speaking pace", ""]
    measured = (
        f"Measured: {pace['words_per_minute']:g} words/min ({pace['words']} words of Segment narration in "
        f"{mmss(pace['seconds'])}, pauses included)."
    )
    if pooled is None:
        out.append(f"{measured} This is outside what a speaking pace can be, so it is not used for estimates.")
    else:
        out.append(
            f"{measured} Future Timed Scripts are timed at {pooled:g} words/min, your pace "
            "over all Narration measured so far."
        )
    return "\n".join(out).rstrip() + "\n"
