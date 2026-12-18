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
5. transcribes each kept take again on its own, as a second opinion (kept like the
   recordings' words), compares both transcriptions with the line (`stumbles`), and
   joins the lines worth checking into one listening file, `LISTENING`, with a pause
   of `LISTEN_PAUSE` between them (spec 54);
6. records it: registry, narration.json (what later stages read), the measured
   speaking pace, and the Production Doc's `## Narration` report, which lists the
   lines to check and ends with what the real Narration means for the approved Timed
   Script's lengths (`lengths`).

Recordings are heard oldest first (by modification time, then name), so a take
in a newer recording beats one in an older recording. Only whole sentences are
ever cut (ADR 0005): a line that cannot be found is reported, not patched.

`measure_pace_sample` hears the Pace Sample (`pace_sample`) with the same steps 1 and 2,
and counts its length as step 3 would cut it, so its pace is measured as a Narration's is.
"""

from __future__ import annotations

import json
import math
import wave
from array import array
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from media_pipeline import (audio, drops, estimates, pace_sample, reopen, script_edits, stumbles, takes, timed_script,
                            timeline, transcriber)
from media_pipeline.clock import mmss, now
from media_pipeline.errors import PipelineError
from media_pipeline.files import fingerprint, read_text_exact, remove_folder, swap_folder, write_text_atomic
from media_pipeline.paths import Paths, staging_dir
from media_pipeline.production_doc import cell, write_section
from media_pipeline.registry import Production, Registry
from media_pipeline.timed_script import line_label, line_texts, word_count
from media_pipeline.transcripts import Transcript, Transcripts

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
LISTENING = "lines-to-check.mp3"  # the lines to check, one after another, in the Narration folder
LISTEN_PAUSE = 1.5  # seconds of silence between two lines in the listening file
UNSCRIPTED_WORDS = 3  # speech no take holds is listed from this many words, unless it runs on from a kept take
UNSCRIPTED_PAUSE = 1.5  # seconds: a pause this long between words no take holds separates two things said
FALSE_START_SHARE = 0.6  # words no take holds are a false start when this share of them are a line's, in order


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
    its Narration was last made (or it is stale since a reopen or an adoption of spoken wording and
    every line of the script approved again is in them, so it is made again from the same
    recordings), and whether it is ready for Narration; and the Pace Sample, if
    any, and whether it is new since it was last measured. Creates the Drop if it is missing, so
    the folder it names is there to put recordings in."""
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
        redo = reopen.lines_to_record(paths, production)
        productions.append(
            {
                "code": code,
                "question": production.question,
                "recordings": [path.name for path in files],
                "new": made is None or made["recordings"] != fingerprints or (redo is not None and not redo[0]),
                "ready": problem is None,
                "not_ready": problem,
            }
        )
    sample = pace_sample.recording(paths)
    measured = (estimates.measured_sample(paths) or {}).get("recording") or {}
    return {
        "drop": str(paths.narration_drop),
        "productions": productions,
        "unknown": unknown,
        "pace_sample": None if sample is None else {
            "recording": sample.name, "new": fingerprint(sample)["sha256"] != measured.get("sha256")},
    }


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
    differences = script_edits.check(paths, production)["differences"]  # as `narration check` lists them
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
    record = {"schema": SCHEMA_VERSION, "code": code, "processed": at, "model": model, "folder": str(folder), **record,
              "differences": differences}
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
        "to_check": record["to_check"],
        "listening": None if record["listening"] is None else {**record["listening"],
                                                               "path": str(folder / record["listening"]["file"])},
        "second_opinions": record["second_opinions"],
        "spoken_wording": record["spoken_wording"],
        "unscripted": record["unscripted"],
        "differences": differences,
        "pace": {**pace, "used_for_estimates": pooled},
        "lengths": lengths(script, record),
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


def _listen(paths, recordings, model, work: Path, kept: Transcripts, fingerprints: list[dict]):
    """Decode each recording for Whisper and for cutting, and get its words: transcribed, or kept
    from an earlier run (`kept`). Returns the words heard, the decoded files to cut from, each
    recording's Transcript, `verify`, the aligner check `takes.choose` calls, and `alone`, which
    transcribes a take again on its own."""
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

    def alone(n: int, pieces: list[Piece], name: str) -> Transcript:
        """A take's pieces of recording `n` cut out on their own and transcribed, as a second
        opinion on it; kept from an earlier run if the same pieces were heard by the same model."""
        clip = work / "alone" / f"{name}.wav"

        def cut() -> Path:
            clip.parent.mkdir(exist_ok=True)
            audio.join([(for_words[n], piece.start, piece.end) for piece in pieces], clip, rate=transcriber.SAMPLE_RATE)
            return clip

        return kept.alone(fingerprints[n], [(piece.start, piece.end) for piece in pieces], model=model,
                          models_dir=paths.models_dir, cut=cut)

    return words, sources, transcripts, verify, alone


def _make(paths, code, script, recordings, model, staging: Path, work: Path, kept: Transcripts,
          fingerprints: list[dict]) -> dict:
    """Transcribe (or reuse the words `kept` from an earlier run), match and cut into `staging`;
    return the record's body."""
    words, sources, transcripts, verify, alone = _listen(paths, recordings, model, work, kept, fingerprints)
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
    pieces_of = {line_id: _pieces(choice.take, heard) for line_id, choice in chosen.items() if choice is not None}
    second = {line_id: alone(heard.words[chosen[line_id].take.first].recording, pieces, line_id)
              for line_id, pieces in pieces_of.items()}
    made = {"segments": [], "hooks": []}
    for part in parts:
        made[part["kind"]].append(_cut_part(part, chosen, pieces_of, second, heard, staging, work))
    texts = dict(lines)
    to_check = _to_check(made, texts, {line_id: _heard_in(chosen[line_id].take, pieces, heard)
                                       for line_id, pieces in pieces_of.items()}, second)
    listening = _listening(to_check, made, staging)
    unscripted, run_on = _unclaimed(heard, chosen, texts)
    wording = _spoken_wording(made, texts, to_check, run_on)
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
        "to_check": to_check,
        "listening": listening,
        "spoken_wording": wording,
        "unscripted": unscripted,
        "second_opinions": {"transcribed": sum(not t.reused for t in second.values()),
                            "reused": sum(t.reused for t in second.values())},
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


def _cut_part(part, chosen, pieces_of: dict[str, list[Piece]], second: dict[str, Transcript], heard: Heard,
              staging: Path, work: Path) -> dict:
    """Cut one Segment or Hook from its kept takes (each from its `pieces_of`), then clean it. Line
    and word times are seconds into the clean file; each take records what it sounded like on its
    own (`second`)."""
    pieces: list[Piece] = []
    lines = []
    offset = 0.0
    rate = _wav_rate(heard.sources[0])
    for line in part["lines"]:
        choice = chosen[line["id"]]
        if choice is None:
            continue
        take = choice.take
        line_pieces = pieces_of[line["id"]]
        start = offset
        words = []
        for piece in line_pieces:
            for w in heard.words[take.first : take.last + 1]:
                if piece.start <= w.start < piece.end:
                    words.append({"text": w.text, "start": round(offset + w.start - piece.start, 3),
                                  "end": round(offset + min(w.end, piece.end) - piece.start, 3)})
            offset += _piece_seconds(piece, rate)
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
                    "alone": " ".join(w.text for w in second[line["id"]].words),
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


def _heard_in(take: takes.Take, pieces: list[Piece], heard: Heard) -> list[str]:
    """The words the whole recording's transcription has where a take was cut from: every word of
    its recording whose middle falls between the take's first and last piece."""
    n, start, end = heard.words[take.first].recording, pieces[0].start, pieces[-1].end
    return [w.text for w in heard.words if w.recording == n and start <= (w.start + w.end) / 2 < end]


def _to_check(made: dict, texts: dict[str, str], in_recording: dict[str, list[str]],
              second: dict[str, Transcript]) -> list[dict]:
    """Every kept take worth the creator's ear (`stumbles`): stumbles first, then lines that may have
    a slip, then lines whose words differ, each in script order, with where it starts in the
    listening file."""
    found = []
    for part in made["segments"] + made["hooks"]:
        for line in part["lines"]:
            alone = [w.text for w in second[line["id"]].words]
            finding = stumbles.compare(texts[line["id"]], in_recording[line["id"]], alone)
            if finding is not None:
                found.append((finding, part, line, alone))
    found.sort(key=lambda item: stumbles.GROUPS.index(item[0].group))
    out, at = [], 0.0
    for finding, part, line, alone in found:
        out.append({
            "line": line["id"], "group": finding.group, "text": texts[line["id"]], "part": part["id"],
            "start": line["start"], "end": line["end"], "clean": line["take"]["clean"],
            "heard": " ".join(in_recording[line["id"]]), "heard_alone": " ".join(alone),
            "differences": [{**d.as_record(), "note": stumbles.describe(d)} for d in finding.differences],
            "listen_at": round(at, 3),
        })
        at += line["end"] - line["start"] + LISTEN_PAUSE
    return out


def _spoken_wording(made: dict, texts: dict[str, str], to_check: list[dict],
                    run_on: dict[str, dict[str, str]]) -> list[dict]:
    """Each kept take's line as the creator said it, where that differs from the line and both
    transcriptions heard the same words, or words ran on from the take without a pause
    (`stumbles.spoken`), in script order: what they can adopt into the Timed Script (`adopt`)."""
    checked = {item["line"]: item for item in to_check}
    out = []
    for part in made["segments"] + made["hooks"]:
        for line in part["lines"]:
            item = checked.get(line["id"])
            wording = stumbles.spoken(texts[line["id"]], item["differences"] if item else [],
                                      **run_on.get(line["id"], {}))
            if wording is not None:
                out.append({"line": line["id"], "part": part["id"], "text": texts[line["id"]], "spoken": wording.text,
                            "marked": wording.marked, "changes": wording.changes, "clean": line["take"]["clean"]})
    return out


def _unclaimed(heard: Heard, chosen: dict[str, takes.Choice | None],
               texts: dict[str, str]) -> tuple[list[dict], dict[str, dict[str, str]]]:
    """What was said that no take of any line holds. Words that run on from a kept take without a
    pause (`takes.RUN_ON_GAP`), and from no other, belong to its line as said: `run_on`, by line ID,
    "before" or "after" it. The rest is listed as said but not scripted, each stretch with no pause
    of `UNSCRIPTED_PAUSE` in it, once it has `UNSCRIPTED_WORDS`: where it was said, and between
    which lines. A false start of a line (`FALSE_START_SHARE` of its words are the line's, in
    order) is neither. None of it is cut into the Narration."""
    words = heard.words
    owner = {k: line_id for line_id, choice in chosen.items() if choice is not None
             for first, last in choice.spans for k in range(first, last + 1)}
    runs: list[list[int]] = []
    for k, word in enumerate(words):
        if k in owner:
            runs.append([])
            continue
        if not takes.normalize(word.text):
            continue
        last = runs[-1][-1] if runs and runs[-1] else None
        if last is None or words[last].recording != word.recording or word.start - words[last].end > UNSCRIPTED_PAUSE:
            runs.append([])
        runs[-1].append(k)
    lines = [takes.words_of(text) for text in texts.values()]
    unscripted: list[dict] = []
    run_on: dict[str, dict[str, str]] = {}
    for run in (run for run in runs if run):
        said = [takes.normalize(words[k].text) for k in run]
        if len(said) > 1 and any(_in_order(said, line) >= FALSE_START_SHARE * len(said) for line in lines):
            continue
        previous, following = _neighbour(words, owner, run[0], -1), _neighbour(words, owner, run[-1], 1)
        after = previous is not None and _runs_on(words, chosen, owner, previous, run[0], last=True)
        before = following is not None and _runs_on(words, chosen, owner, following, run[-1], last=False)
        text = " ".join(words[k].text for k in run)
        if after != before:
            line_id = owner[previous] if after else owner[following]
            run_on.setdefault(line_id, {})["after" if after else "before"] = text
        elif len(run) >= UNSCRIPTED_WORDS:
            unscripted.append({"heard": text, "recording": heard.recordings[words[run[0]].recording].name,
                               "start": words[run[0]].start, "end": words[run[-1]].end,
                               "after": owner.get(previous), "before": owner.get(following)})
    return unscripted, run_on


def _in_order(said: list[str], line: list[str]) -> int:
    """How many of `said` are the line's words, in the line's order."""
    return sum(block.size for block in SequenceMatcher(None, said, line, autojunk=False).get_matching_blocks())


def _neighbour(words: list[takes.Heard], owner: dict[int, str], k: int, step: int) -> int | None:
    """The nearest word a take holds before (`step` -1) or after (1) word `k`, in its recording."""
    n = k + step
    while 0 <= n < len(words) and words[n].recording == words[k].recording:
        if n in owner:
            return n
        n += step
    return None


def _runs_on(words: list[takes.Heard], chosen: dict, owner: dict[int, str], edge: int, k: int, *, last: bool) -> bool:
    """Whether word `k` follows the kept take ending at word `edge` (`last`), or leads into the one
    starting there, without a pause."""
    choice = chosen[owner[edge]]
    if (choice.take.last if last else choice.take.first) != edge:
        return False
    gap = words[k].start - words[edge].end if last else words[edge].start - words[k].end
    return gap <= takes.RUN_ON_GAP


def _listening(to_check: list[dict], made: dict, staging: Path) -> dict | None:
    """Join the lines to check, as they sound in the clean Narration, into one file with a pause
    between them (`LISTENING`); None, and no file, when there is nothing to check."""
    if not to_check:
        return None
    files = {part["id"]: staging / part["file"] for part in made["segments"] + made["hooks"] if part["file"]}
    audio.join([(files[item["part"]], item["start"], item["end"]) for item in to_check], staging / LISTENING,
               pause=LISTEN_PAUSE, rate=audio.OUTPUT_RATE)
    last = to_check[-1]
    return {"file": LISTENING, "seconds": round(last["listen_at"] + last["end"] - last["start"], 3),
            "pause": LISTEN_PAUSE}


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


def _piece_seconds(piece: Piece, rate: int) -> float:
    """How long a piece runs once cut, sample-exact at `rate`."""
    return (round(piece.end * rate) - round(piece.start * rate)) / rate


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


# The Pace Sample.

SAMPLE_FOUND_SHARE = 0.5  # a Pace Sample is measured only once at least this share of its sentences is found


def measure_pace_sample(paths: Paths, *, model: str = transcriber.DEFAULT_MODEL, fresh: bool = False) -> dict:
    """Measure the newest Pace Sample in the Narration Drop as a Narration is measured (each
    sentence's last clean take, `LINE_PAD` of room tone either side, long silences inside a sentence
    shortened where the recording is quiet, nothing cleaned or written but the pace) and record it
    in speaking-pace.json. Its words are kept, as a Production's are, unless `fresh`. With no sample
    in the Drop yet, write the sheet the creator reads it from, and measure nothing."""
    recording = pace_sample.recording(paths)
    if recording is None:
        sheet = pace_sample.sheet(paths)
        return {
            "measured": False,
            "sheet": str(sheet),
            "drop": str(paths.narration_drop),
            "next": f"The creator reads the paragraph in {sheet} aloud (about a minute) and saves it in the "
                    f"Narration Drop as {pace_sample.NAME}.m4a; then run this again.",
        }
    audio.ffmpeg_path()
    transcriber.check()
    estimates.load(paths)  # a broken speaking-pace.json or estimates config fails now, not after listening
    folder = paths.pace_sample_dir
    work = folder / "work"
    remove_folder(work)
    work.mkdir(parents=True)
    lines = [(f"sample.l{n}", text) for n, text in enumerate(pace_sample.SENTENCES, 1)]
    try:
        kept = Transcripts(folder / "transcripts", fresh=fresh)
        words, sources, transcripts, verify, _ = _listen(paths, [recording], model, work, kept, [fingerprint(recording)])
        chosen = takes.choose(lines, words, verify=verify)
        heard = Heard([recording], sources, [_wav_seconds(sources[0])], words, audio.DEFAULT_NOISE_FLOOR,
                      _speech_level(sources, words))  # nothing is cleaned, so the noise floor is not measured
        rate = _wav_rate(sources[0])
        found = [(text, choice.take) for line_id, text in lines if (choice := chosen[line_id]) is not None]
        seconds = round(sum(_piece_seconds(piece, rate) for _, take in found for piece in _pieces(take, heard)), 3)
    finally:
        remove_folder(work)
    if len(found) < SAMPLE_FOUND_SHARE * len(lines):
        raise PipelineError(
            f"Only {len(found)} of the {len(lines)} sentences of the Pace Sample paragraph were found in "
            f"{recording.name}. Is it the paragraph in {paths.pace_sample_sheet}? Record it again and run this "
            "again. Nothing written."
        )
    spoken = sum(word_count(text) for text, _ in found)
    wpm = estimates.words_per_minute(spoken, seconds)
    if not estimates.plausible(wpm):
        low, high = estimates.PLAUSIBLE_PACE
        raise PipelineError(
            f"The Pace Sample {recording.name} measures {wpm:g} words/min ({spoken} words in {seconds:g} s), outside "
            f"the {low} to {high} words/min a speaking pace can be. Listen to it, record it again and run this again. "
            "Nothing written."
        )
    pooled = estimates.record_sample_pace(paths, fingerprint(recording), spoken, seconds, now())
    return {
        "measured": True,
        "recording": recording.name,
        "transcript": _transcript_note({"transcribed": transcripts[0].transcribed, "reused": transcripts[0].reused}),
        "words": spoken,
        "seconds": seconds,
        "words_per_minute": wpm,
        "used_for_estimates": pooled,
    }


# What the measured pace means for the approved Timed Script.


def lengths(script: dict, record: dict) -> dict:
    """What a Narration's real lengths mean for its approved Timed Script, which was sized before
    recording at the pace in `script["pace"]`: the Master against 4 to 7 minutes, when the short
    answer ends against 0:30, and each Short against 30 to 60 s, laid out as render lays them out
    (`timeline`, `short_timeline`). A line not found yet counts at this Narration's pace, as if read."""
    from media_pipeline import short_timeline  # imported here, not at the top: short_timeline imports this module

    wpm = record["pace"]["words_per_minute"] or script["pace"]["words_per_minute"]
    owners = {line["id"]: (segment["id"], line["words"]) for segment in script["segments"] for line in segment["lines"]}
    owners.update({short["hook"]["id"]: (short["hook"]["id"], short["hook"]["words"]) for short in script["shorts"]})
    missing: dict[str, float] = {}  # Segment or Hook ID -> seconds its lines not found would take
    for item in record["unmatched"]:
        part, words = owners[item["line"]]
        missing[part] = missing.get(part, 0.0) + words * 60 / wpm

    segment_ids = [segment["id"] for segment in script["segments"]]
    not_found = sum(missing.get(part, 0.0) for part in segment_ids)
    master = timeline.master_seconds(record) + not_found
    answer = timeline.short_answer_end(script, record)
    if answer is not None:
        roles = [segment["role"] for segment in script["segments"]]
        answer += sum(missing.get(part, 0.0) for part in segment_ids[: roles.index("short-answer") + 1])
    shorts = []
    for short in script["shorts"]:
        seconds = short_timeline.short_seconds(script, record, short["id"]) + sum(
            missing.get(part, 0.0) for part in [short["hook"]["id"], *short["segments"]])
        shorts.append({"id": short["id"], "seconds": round(seconds, 1), "limits": list(timed_script.SHORT_SECONDS),
                       "within": timed_script.SHORT_SECONDS[0] <= seconds <= timed_script.SHORT_SECONDS[1]})
    low, high = timeline.MIN_SECONDS, timeline.MAX_SECONDS
    return {
        "sized_at": script["pace"],
        "read_at": record["pace"]["words_per_minute"],
        "master": {"seconds": round(master, 1), "not_found_seconds": round(not_found, 1), "limits": [low, high],
                   "within": low <= master <= high},
        "short_answer_ends": {"seconds": None if answer is None else round(answer, 1), "by": timeline.ANSWER_BY,
                              "within": answer is None or answer <= timeline.ANSWER_BY},
        "shorts": shorts,
    }


def _beyond(seconds: float, low: float, high: float) -> str | None:
    """"past 7:00" or "under 4:00" when `seconds` is outside `low` to `high`, else None."""
    if seconds > high:
        return f"past {mmss(high)}"
    return f"under {mmss(low)}" if seconds < low else None


def _length_report(found: dict) -> list[str]:
    """The `### Length at your pace` part of the report: what `lengths` found, and the ways to fix it."""
    sized, master, answer = found["sized_at"], found["master"], found["short_answer_ends"]
    basis = "your measured pace" if sized["measured"] else "a default pace"
    out = [
        "### Length at your pace",
        "",
        f"The Timed Script was sized at {sized['words_per_minute']:g} words/min, {basis}; this Narration reads at "
        f"{found['read_at']:g} words/min. On the real Narration, laid out as render lays it out:",
        "",
        "| | Runs | Target | |",
        "|---|---|---|---|",
    ]
    not_found = f", {master['not_found_seconds']:g} s of it for lines not found yet" if master["not_found_seconds"] else ""
    long_master = _beyond(master["seconds"], *master["limits"])
    out.append(f"| The Master | {mmss(master['seconds'])} ({master['seconds']:g} s{not_found}) | "
               f"{mmss(master['limits'][0])} to {mmss(master['limits'][1])} | "
               f"{f'**{long_master}**' if long_master else 'within'} |")
    if answer["seconds"] is not None:
        late = f"after {mmss(answer['by'])}" if not answer["within"] else None
        out.append(f"| The short answer ends | {answer['seconds']:g} s | by {mmss(answer['by'])} | "
                   f"{f'**{late}**' if late else 'within'} |")
    long_shorts = []
    for short in found["shorts"]:
        beyond = _beyond(short["seconds"], *short["limits"])
        long_shorts += [beyond] if beyond else []
        out.append(f"| Short {short['id'].removeprefix('short')} | {short['seconds']:g} s | "
                   f"{mmss(short['limits'][0])} to {mmss(short['limits'][1])} | {f'**{beyond}**' if beyond else 'within'} |")
    out.append("")
    if long_master or long_shorts:
        out.append(
            "- **The Master and the Shorts.** Nothing is cut after recording (ADR 0005): render keeps every sentence "
            f"and flags a Master outside {mmss(master['limits'][0])} to {mmss(master['limits'][1])}, or a Short outside "
            f"{mmss(found['shorts'][0]['limits'][0])} to {mmss(found['shorts'][0]['limits'][1])}, for Release Approval, "
            "where you can accept the length. To shorten one instead, reopen the Timed Script (spec 37), shorten "
            "it there, and record the changed lines again."
        )
    if not answer["within"]:
        out.append(
            f"- **The opening.** The short answer ends after {mmss(answer['by'])}. Reopening the Timed Script (spec 37) "
            "is the way to fix it: shorten the Question and the short answer there, then record them again."
        )
    if not (long_master or long_shorts) and answer["within"]:
        out.append("Everything is within its target.")
    return out


# The report in the Production Doc.


def _transcript_note(recording: dict) -> str:
    """A recording's words in a Narration record: "transcribed" this run, or "reused from <date>"."""
    return f"reused from {recording['transcribed'][:10]}" if recording["reused"] else "transcribed"


def _heard_note(closest: dict | None) -> str:
    if not closest:
        return " (nothing in the recording sounds like it)"
    return (f" (closest heard, {closest['match']:.0%} alike, in {closest['recording']} at "
            f"{mmss(closest['start'])}: \"{closest['heard']}\")")


CHECK_GROUPS = (
    (stumbles.STUMBLE, "Stumble: record again.",
     "Both transcriptions heard an added half-word or a repeat, or a number said differently."),
    (stumbles.SLIP, "May have a slip: listen first.",
     "Only one transcription heard it, or each heard it differently. Record it again only if you hear the slip."),
    (stumbles.DIFFER, "Words differ, meaning the same: optional.",
     "Both transcriptions heard these small differences. A word both heard as one that sounds like it may be "
     "Whisper's mishearing."),
)


def _check_report(record: dict) -> list[str]:
    """The `### Lines to check` part of the report: every kept take with a stumble, a possible slip
    or words that differ, and the listening file to hear them in."""
    items, listening = record["to_check"], record["listening"]
    out = ["### Lines to check", ""]
    allowance = [f"_How much a take may differ:_ {takes.allowance()} Small differences are listed here.", ""]
    if not items:
        return out + ["Every kept take says what the script says, heard in the whole recording and again on its own.", "",
                      *allowance]
    out += [
        "Each kept take was transcribed again on its own, as a second opinion, and both transcriptions were "
        "compared with the script; what Whisper misheard a different way each time is left out. Listen along in "
        f"{listening['file']} ({mmss(listening['seconds'])}, in the Narration folder): it plays the lines below as "
        "they sound in the Narration now, in this order, with a pause between them. \"Listen at\" is where a line "
        "starts in it, and \"Starts at\" where it starts in its Segment or Hook. To replace a line, record it into a "
        f"new file whose name starts with {record['code']}, put it in the Narration Drop, and the Narration is made "
        "again; the newest clean take of each line wins.",
        "",
    ]
    for group, title, why in CHECK_GROUPS:
        rows = [item for item in items if item["group"] == group]
        if not rows:
            continue
        out += [f"**{title}** {why}", "", "| Listen at | Line | Starts at | Script | Heard |", "|---|---|---|---|---|"]
        out += [
            f"| {mmss(item['listen_at'])} | {line_label(item['line'])}{'' if item['clean'] else ' (no clean take)'} | "
            f"{mmss(item['start'])} | {cell(item['text'])} | {cell('; '.join(d['note'] for d in item['differences']))} |"
            for item in rows
        ]
        out.append("")
    return out + allowance


def _differences_report(record: dict) -> list[str]:
    """The `### Copies that differ from the Timed Script` part of the report: what `narration check`
    lists, checked again as the Narration is made, since it is matched to the Timed Script's words."""
    items = record.get("differences", [])
    if not items:
        return []
    return ["### Copies that differ from the Timed Script", "",
            "The Narration is matched to the Timed Script's words. These copies say something else, so a line read "
            f"from them may not be found. `narration check {record['code']}` lists them again.", "",
            *(f"- {item['copy']}: {item['note']}" for item in items), ""]


def _wording_report(record: dict) -> list[str]:
    """The `### Spoken wording you can adopt` part of the report, when a line was said differently."""
    items, code = record.get("spoken_wording", []), record["code"]
    if not items:
        return []
    out = [
        "### Spoken wording you can adopt",
        "",
        "Where you said a line differently and both transcriptions heard the same words, this is the line as you "
        "said it: words added or said instead in bold, words left out struck through. Numbers and names keep the "
        "script's spelling wherever you said them as written. To put your words into the Timed Script, so the "
        f"captions and the Production Doc match the audio, run `/adopt-wording {code}` with the line IDs you choose "
        "(the last column gives each one). Only you adopt, since it changes the approved Timed Script. A word you "
        "stumbled on can be listed here too: record that line again instead.",
        "",
        "| Line | Script | Said | Adopt with |",
        "|---|---|---|---|",
    ]
    out += [f"| {line_label(item['line'])} | {cell(item['text'])} | {cell(item['marked'])} | "
            f"`/adopt-wording {code} {item['line']}` |" for item in items]
    out.append("")
    return out


def _unscripted_report(record: dict) -> list[str]:
    """The `### Said but not scripted` part of the report: speech between the takes that no line holds."""
    items, code = record.get("unscripted", []), record["code"]
    if not items:
        return []
    out = [
        "### Said but not scripted",
        "",
        "You said these between the lines, and no line of the Timed Script holds them, so they are not in the "
        "Narration: only whole lines are cut in. To add one as a new line, reopen the Timed Script "
        f"(`/reopen-script {code}`), add it where it belongs and approve it again; the Narration is then made again "
        "and finds it in the same recording.",
        "",
        "| Said | Where | Heard in |",
        "|---|---|---|",
    ]
    for item in items:
        where = ", ".join(f"{side} {line_label(item[side])}" for side in ("after", "before") if item[side]) or "-"
        out.append(f"| {cell(item['heard'])} | {where} | {cell(item['recording'])} at {mmss(item['start'])} |")
    out.append("")
    return out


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
    out += _differences_report(record)
    out += _check_report(record)
    out += _wording_report(record)
    out += _unscripted_report(record)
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
    out += ["", *_length_report(lengths(script, record))]
    return "\n".join(out).rstrip() + "\n"
