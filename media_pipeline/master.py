"""Render stage, Master: the deterministic half of rendering a Production's Master.

`render` checks the Production is ready (Narration made with every line in it, a
music track in the Music Drop, a readable brand, and a Master within 7 minutes once
the proposed sentence cuts are taken out), lays out the timeline (`timeline`), puts
the audio Remotion plays in a public folder (the clean Narration, less any cut
sentences; the music levelled by ffmpeg), renders with Remotion (`remotion`), and
records it: registry, master.json (what later stages read), the doc's `## Master`.
Media goes in `<data>/productions/P###/master/`, outside OneDrive. `plan` says what
`render` would make, and which sentences may be cut when it runs long.
"""

from __future__ import annotations

import json
import shutil
import wave
from pathlib import Path

from media_pipeline import audio, brand, graphics, remotion, timeline
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import fingerprint, read_text_exact, write_text_atomic
from media_pipeline.narration import AUDIO_TYPES, RECORDING_NAME
from media_pipeline.paths import Paths
from media_pipeline.production_doc import write_section
from media_pipeline.registry import Production, Registry

SECTION = "Master"
AFTER = "Narration"
SCHEMA_VERSION = 1
DEFAULT_CONCURRENCY = 4  # Chrome tabs rendering at once: the main lever on memory
LAYOUTS = tuple(remotion.COMPOSITIONS)
RELEASE_APPROVAL = "Release Approval"  # every cut waits for the creator there


def music_track(paths: Paths, code: str) -> Path | None:
    """The newest audio file in the Music Drop named after the Production, if any."""
    if not paths.music_drop.is_dir():
        return None
    found = [
        path for path in paths.music_drop.iterdir()
        if path.is_file() and path.suffix.lower() in AUDIO_TYPES
        and (match := RECORDING_NAME.match(path.name)) and match.group(1).upper() == code
    ]
    return max(found, key=lambda path: (path.stat().st_mtime, path.name.lower()), default=None)


def add_music(paths: Paths, production: Production, source: Path) -> dict:
    """Copy a track the creator named into the Music Drop, named after the Production, so it
    is the newest there and the next render uses it."""
    code = production.code
    if not source.is_file():
        raise PipelineError(f"No file at {source}. Nothing written.")
    if source.suffix.lower() not in AUDIO_TYPES:
        raise PipelineError(f"{source.name} is not an audio file ({', '.join(AUDIO_TYPES)}). Nothing written.")
    match = RECORDING_NAME.match(source.name)
    name = source.name if match and match.group(1).upper() == code else f"{code}-{source.name}"
    paths.music_drop.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, paths.music_drop / name)
    return {"code": code, "music": name, "drop": str(paths.music_drop)}


def plan(paths: Paths, production: Production) -> dict:
    """What `render` would make: the Master's length and Segments, its music and brand style,
    and, past 7 minutes, how far over it runs and the sentences that may be cut."""
    code = production.code
    script, narration = _records(paths, production)
    music = music_track(paths, code)
    card = brand.title_card(paths.brand)
    seconds = timeline.master_seconds(narration)
    over = seconds > timeline.MAX_SECONDS
    return {
        "code": code,
        "seconds": seconds,
        "limit": timeline.MAX_SECONDS,
        "over_by": round(seconds - timeline.MAX_SECONDS, 3) if over else 0.0,
        "music": music.name if music else None,
        "music_drop": str(paths.music_drop),
        "style": card["style"],
        "segments": [{"id": part["id"], "title": part["title"], "seconds": part["seconds"]}
                     for part in narration["segments"]],
        "cut_candidates": timeline.cut_candidates(script, narration) if over else [],
        "flags": length_flags(script, narration),
        "graphics": graphics.coverage(paths, code, script),
    }


def length_flags(script: dict, narration: dict, cuts=()) -> list[str]:
    """What waits for Release Approval about the Master's length on the real Narration: a Master
    under 4 minutes, and a short answer ending after 30 s."""
    found = []
    seconds = timeline.master_seconds(narration, cuts)
    if seconds < timeline.MIN_SECONDS:
        found.append(f"The Master runs {_clock(seconds)} ({seconds:.1f} s), under {_clock(timeline.MIN_SECONDS)}: "
                     f"for {RELEASE_APPROVAL}.")
    answer = timeline.short_answer_end(script, narration)
    if answer is not None and answer > timeline.ANSWER_BY:
        found.append(f"The short answer ends {answer:.1f} s into the Master, after {timeline.ANSWER_BY} s: "
                     f"for {RELEASE_APPROVAL}.")
    return found


def render(paths: Paths, production: Production, *, cuts: list[str] = (), layout: str = "16:9",
           concurrency: int = DEFAULT_CONCURRENCY) -> dict:
    """Render the Master (or, for layout 9:16, the same timeline in 9:16) without the sentences
    in `cuts`, and record it."""
    code = production.code
    if concurrency < 1:
        raise PipelineError("--concurrency must be 1 or more. Nothing written.")
    script, narration = _records(paths, production)
    cuts = list(dict.fromkeys(cuts))
    if cuts:
        problems = timeline.cut_problems(script, narration, cuts)
        if problems:
            raise PipelineError("The proposed cuts can't stand. Nothing written.\n- " + "\n- ".join(problems))
    elif (seconds := timeline.master_seconds(narration)) > timeline.MAX_SECONDS:
        raise PipelineError(
            f"The Master would run {_clock(seconds)}, {seconds - timeline.MAX_SECONDS:.1f} s over "
            f"{_clock(timeline.MAX_SECONDS)}. Run `render plan {code}` for the sentences that may be cut, and "
            "propose whole sentences with --cut. Nothing written."
        )
    music = music_track(paths, code)
    if music is None:
        raise PipelineError(
            f"{code} has no music yet. Put the track in the Music Drop ({paths.music_drop}) named after the "
            f"Production, such as {code}-calm-river.mp3. Nothing written."
        )
    card = brand.title_card(paths.brand)
    drawn = graphics.shot_assets(paths, code)  # chart and map Shots replace their Segments' title cards
    laid_out = timeline.build(script, narration, title_card=card, music_file="music.wav", cuts=set(cuts),
                              graphics=drawn, graphic_style=brand.graphic_style(paths.brand))

    folder = paths.master_dir(code, layout)
    staging = folder.with_name(folder.name + ".new")
    _remove(staging)
    public = staging / "public"
    (public / "narration").mkdir(parents=True)
    try:
        for part in narration["segments"]:
            _cut_wav(paths.narration_dir(code) / part["file"], public / "narration" / part["file"],
                     timeline.kept_ranges(part, set(cuts)))
        audio.level_music(music, public / "music.wav", laid_out["seconds"])
        props = staging / "timeline.json"
        write_text_atomic(props, json.dumps(laid_out, indent=1, ensure_ascii=False) + "\n")
        out = staging / "master.mp4"
        remotion.prepare(paths)
        report = remotion.render(paths, composition=remotion.COMPOSITIONS[layout], timeline=props, public=public,
                                 out=out, concurrency=concurrency)
        if not out.is_file():
            raise PipelineError(f"Remotion reported success but wrote no {out.name}. Nothing recorded.")
    except BaseException:
        _remove(staging)
        raise
    _swap(staging, folder)
    out = folder / "master.mp4"
    result = {
        "code": code,
        "layout": layout,
        "file": str(out),
        "seconds": laid_out["seconds"],
        "music": music.name,
        "cuts": cuts,
        "peak_memory_gb": report["peak_memory_gb"],
    }
    if layout != "16:9":  # a layout check, not the Master
        return result

    at = now()
    width, height = remotion.SIZES[layout]
    texts = {c["line"]: c for c in timeline.cut_candidates(script, narration)}
    record = {
        "schema": SCHEMA_VERSION,
        "code": code,
        "rendered": at,
        "file": str(out),
        "seconds": laid_out["seconds"],
        "width": width,
        "height": height,
        "fps": laid_out["fps"],
        "style": card["style"],
        "music": fingerprint(music),
        "chapters": [{"id": s["id"], "title": s["title"], "start": s["start"]} for s in laid_out["segments"]],
        "cuts": [{**texts[line], "flag": RELEASE_APPROVAL} for line in cuts],
        "flags": length_flags(script, narration, set(cuts)),
        "concurrency": concurrency,
        "peak_memory_gb": report["peak_memory_gb"],
        "graphics": [shot["id"] for segment in laid_out["segments"] for shot in segment["shots"] if shot["graphic"]],
        "title_cards": graphics.coverage(paths, code, script)["title_cards"],
    }
    registry = Registry.load(paths.registry)
    registry.record_master(code, at, record["seconds"], record["music"], len(cuts), len(cuts) + len(record["flags"]))
    registry.save()
    write_text_atomic(paths.master_record(code), json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    doc = paths.production_doc(code)
    write_text_atomic(doc, write_section(read_text_exact(doc), SECTION, render_section(record), after=AFTER))
    return {**result, "flags": record["flags"], "doc": str(doc)}


def render_section(record: dict) -> str:
    """The Production Doc's `## Master` body."""
    width, height = record["width"], record["height"]
    out = [
        f"_Rendered {record['rendered'][:10]}: {_clock(record['seconds'])} at {width}x{height}, title cards in the "
        f"{record['style']} style, music {record['music']['name']}. File: {record['file']}._",
        "",
    ]
    if record.get("graphics") or record.get("title_cards"):
        shown = ", ".join(record.get("graphics", [])) or "none"
        line = f"**Graphics** in place of title cards: {shown}."
        if record.get("title_cards"):
            line += f" Chart and map Shots showing a title card instead: {', '.join(record['title_cards'])}."
        out += [line, ""]
    if record["cuts"]:
        out += [
            f"**Cut to fit {_clock(timeline.MAX_SECONDS)}, for Release Approval.** These whole sentences are not in "
            "the Master. Check each one at Release Approval; to keep one, the Master is rendered again with "
            "other sentences cut instead.",
            "",
        ]
        out += [f"- {_where(cut['line'])} ({cut['seconds']:.1f} s): {cut['text']}" for cut in record["cuts"]]
        out.append("")
    if record.get("flags"):
        out += [f"**For {RELEASE_APPROVAL}.** Check each of these there.", ""]
        out += [f"- {flag}" for flag in record["flags"]]
        out.append("")
    out += ["### Chapters", "", "| Time | Segment |", "|---|---|"]
    out += [f"| {_clock(c['start'])} | {_cell(c['title'])} |" for c in record["chapters"]]
    return "\n".join(out) + "\n"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _where(line_id: str) -> str:
    segment, line = line_id.split(".")
    return f"Segment {segment.removeprefix('seg')}, line {line.removeprefix('l')}"


def _swap(staging: Path, folder: Path) -> None:
    """Put the new render in place of the old in one step, or leave the old untouched."""
    old = folder.with_name(folder.name + ".old")
    _remove(old)
    try:
        if folder.exists():
            folder.rename(old)
        staging.rename(folder)
    except OSError as error:
        if old.exists() and not folder.exists():
            old.rename(folder)
        _remove(staging)
        raise PipelineError(
            f"Could not replace the render in {folder} ({error}). Close any player holding one of its files, "
            "then retry. Nothing recorded."
        ) from error
    _remove(old)


def _cut_wav(source: Path, out: Path, kept: list[tuple[float, float]]) -> None:
    """Copy the stretches `kept` (seconds) of a WAV into a new one, sample-exact."""
    with wave.open(str(source), "rb") as reader, wave.open(str(out), "wb") as writer:
        writer.setparams(reader.getparams())
        rate, frames = reader.getframerate(), reader.getnframes()
        for start, end in kept:
            first, last = min(round(start * rate), frames), min(round(end * rate), frames)
            reader.setpos(first)
            writer.writeframes(reader.readframes(last - first))


def _clock(seconds: float) -> str:
    total = round(seconds)
    return f"{total // 60}:{total % 60:02d}"


def _records(paths: Paths, production: Production) -> tuple[dict, dict]:
    """The Timed Script and Narration records of a Production ready to render: Narration made
    from its approved Timed Script, with every line in it."""
    code = production.code
    if production.narration is None or not paths.narration_record(code).exists():
        raise PipelineError(
            f"{code} has no Narration yet. Record the Timed Script and put the recording in the Narration Drop "
            f"({paths.narration_drop}); /narration makes the clean Narration. Nothing written."
        )
    script = _read(paths.timed_script(code), f"{code}'s Timed Script")
    narration = _read(paths.narration_record(code), f"{code}'s Narration record")
    if narration["unmatched"]:
        missing = ", ".join(item["line"] for item in narration["unmatched"])
        raise PipelineError(
            f"{code}'s Narration is missing lines {missing}. Record them into a new file named after the "
            f"Production, put it in the Narration Drop ({paths.narration_drop}) and make the Narration again. "
            "Nothing written."
        )
    return script, narration


def _read(path: Path, what: str) -> dict:
    try:
        record = json.loads(read_text_exact(path))
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineError(f"Cannot read {what} {path}: {error}. Nothing written.") from error
    if record.get("schema") != 1:
        raise PipelineError(f"{path} has schema {record.get('schema')!r}; this stage reads schema 1. Nothing written.")
    return record


def _remove(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
