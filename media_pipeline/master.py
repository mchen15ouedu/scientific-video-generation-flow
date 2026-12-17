"""Render stage, Master: the deterministic half of rendering a Production's Master.

`render` checks the Production is ready (Narration made with every line in it, a
music track in the Music Drop, a readable brand), lays out the timeline (`timeline`),
puts the audio Remotion plays in a public folder (the clean Narration, every sentence
of it: nothing is cut after recording, spec 53; the music levelled by ffmpeg), renders
with Remotion (`remotion`), and records it: registry, master.json (what later stages
read), the doc's `## Master`. A Master outside 4 to 7 minutes is flagged for Release
Approval, never cut.
Each Shot shows its chart or map graphic, else its checked scene (`scenes`, spec 50), else
its Segment's title card, flagged for Release Approval.
Media goes in `<data>/productions/P###/master/`, outside OneDrive. `plan` says what
`render` would make, with the same flags.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from media_pipeline import audio, brand, drops, graphics, remotion, reopen, scenes, timeline
from media_pipeline.clock import mmss, now
from media_pipeline.errors import PipelineError
from media_pipeline.files import fingerprint, read_record, read_text_exact, remove_folder, swap_folder, write_text_atomic
from media_pipeline.layout import LANDSCAPE, LAYOUTS
from media_pipeline.paths import Paths, staging_dir
from media_pipeline.production_doc import cell, write_section
from media_pipeline.registry import RELEASE_APPROVAL, Production, Registry

SECTION = "Master"
AFTER = "Narration"
SCHEMA_VERSION = 1
DEFAULT_CONCURRENCY = 4  # Chrome tabs rendering at once: the main lever on memory


def music_track(paths: Paths, code: str) -> Path | None:
    """The newest audio file in the Music Drop named after the Production, if any."""
    tracks = drops.by_production(paths.music_drop).get(code)
    return tracks[-1] if tracks else None


def add_music(paths: Paths, production: Production, source: Path) -> dict:
    """Copy a track the creator named into the Music Drop, named after the Production, so it
    is the newest there and the next render uses it."""
    code = production.code
    if not source.is_file():
        raise PipelineError(f"No file at {source}. Nothing written.")
    if source.suffix.lower() not in drops.AUDIO_TYPES:
        raise PipelineError(f"{source.name} is not an audio file ({', '.join(drops.AUDIO_TYPES)}). Nothing written.")
    name = source.name if drops.production_code(source) == code else f"{code}-{source.name}"
    paths.music_drop.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, paths.music_drop / name)
    return {"code": code, "music": name, "drop": str(paths.music_drop)}


def plan(paths: Paths, production: Production) -> dict:
    """What `render` would make: the Master's length and Segments, its music and brand style, and
    what about its length will wait for Release Approval."""
    code = production.code
    script, narration = render_inputs(paths, production)
    music = music_track(paths, code)
    card = brand.title_card(paths.brand)
    return {
        "code": code,
        "seconds": timeline.master_seconds(narration),
        "limits": [timeline.MIN_SECONDS, timeline.MAX_SECONDS],
        "music": music.name if music else None,
        "music_drop": str(paths.music_drop),
        "style": card["style"],
        "segments": [{"id": part["id"], "title": part["title"], "seconds": part["seconds"]}
                     for part in narration["segments"]],
        "flags": length_flags(script, narration),
        "graphics": graphics.coverage(paths, code, script),
    }


def length_flags(script: dict, narration: dict) -> list[str]:
    """What waits for Release Approval about the Master's length on the real Narration: a Master
    over 7 minutes or under 4 (rendered whole all the same), and a short answer ending after 30 s."""
    found = []
    seconds = timeline.master_seconds(narration)
    if seconds > timeline.MAX_SECONDS:
        found.append(f"The Master runs {mmss(seconds)} ({seconds:.1f} s), past {mmss(timeline.MAX_SECONDS)}: "
                     f"for {RELEASE_APPROVAL}.")
    if seconds < timeline.MIN_SECONDS:
        found.append(f"The Master runs {mmss(seconds)} ({seconds:.1f} s), under {mmss(timeline.MIN_SECONDS)}: "
                     f"for {RELEASE_APPROVAL}.")
    answer = timeline.short_answer_end(script, narration)
    if answer is not None and answer > timeline.ANSWER_BY:
        found.append(f"The short answer ends {answer:.1f} s into the Master, after {timeline.ANSWER_BY} s: "
                     f"for {RELEASE_APPROVAL}.")
    return found


def render(paths: Paths, production: Production, *, layout: str = LANDSCAPE.name,
           concurrency: int = DEFAULT_CONCURRENCY) -> dict:
    """Render the Master (or, for layout 9:16, the same timeline in 9:16), every recorded sentence
    in it, and record it."""
    code = production.code
    if concurrency < 1:
        raise PipelineError("--concurrency must be 1 or more. Nothing written.")
    script, narration = render_inputs(paths, production)
    music = music_track(paths, code)
    if music is None:
        raise PipelineError(
            f"{code} has no music yet. Put the track in the Music Drop ({paths.music_drop}) named after the "
            f"Production, such as {code}-calm-river.mp3. Nothing written."
        )
    card = brand.title_card(paths.brand)
    drawn = graphics.shot_assets(paths, code)  # chart and map Shots replace their Segments' title cards
    shown = scenes.checked(paths, code)  # and every other Shot with a checked scene
    laid_out = timeline.build(script, narration, title_card=card, music_file="music.wav", graphics=drawn,
                              graphic_style=brand.graphic_style(paths.brand), scenes=set(shown))

    folder = paths.master_dir(code, layout)
    staging = staging_dir(folder)
    remove_folder(staging)
    public = staging / "public"
    (public / "narration").mkdir(parents=True)
    try:
        for part in narration["segments"]:
            shutil.copyfile(paths.narration_dir(code) / part["file"], public / "narration" / part["file"])
        audio.level_music(music, public / "music.wav", laid_out["seconds"])
        props = staging / "timeline.json"
        write_text_atomic(props, json.dumps(laid_out, indent=1, ensure_ascii=False) + "\n")
        out = staging / "master.mp4"
        remotion.prepare(paths)
        scenes.install(paths, shown)
        report = remotion.render(paths, composition=LAYOUTS[layout].composition, timeline=props, public=public,
                                 out=out, concurrency=concurrency)
        if not out.is_file():
            raise PipelineError(f"Remotion reported success but wrote no {out.name}. Nothing recorded.")
    except BaseException:
        remove_folder(staging)
        raise
    swap_folder(staging, folder, "the render")
    out = folder / "master.mp4"
    result = {
        "code": code,
        "layout": layout,
        "file": str(out),
        "seconds": laid_out["seconds"],
        "music": music.name,
        "peak_memory_gb": report["peak_memory_gb"],
    }
    if layout != LANDSCAPE.name:  # a layout check, not the Master
        return result

    at = now()
    width, height = LAYOUTS[layout].size
    windows = [shot for segment in laid_out["segments"] for shot in segment["shots"]]
    plain = [shot["id"] for shot in windows if not shot["graphic"] and not shot["scene"]]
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
        "flags": length_flags(script, narration) + ([scenes.title_card_flag(plain)] if plain else []),
        "concurrency": concurrency,
        "peak_memory_gb": report["peak_memory_gb"],
        "graphics": [shot["id"] for shot in windows if shot["graphic"]],
        "scenes": [shot["id"] for shot in windows if shot["scene"]],
        "title_cards": graphics.coverage(paths, code, script)["title_cards"],
    }
    registry = Registry.load(paths.registry)
    registry.record_master(code, at, record["seconds"], record["music"], len(record["flags"]))
    registry.save()
    write_text_atomic(paths.master_record(code), json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    doc = paths.production_doc(code)
    write_text_atomic(doc, write_section(read_text_exact(doc), SECTION, render_section(record), after=AFTER))
    return {**result, "flags": record["flags"], "doc": str(doc)}


def render_section(record: dict) -> str:
    """The Production Doc's `## Master` body."""
    width, height = record["width"], record["height"]
    out = [
        f"_Rendered {record['rendered'][:10]}: {mmss(record['seconds'])} at {width}x{height}, title cards in the "
        f"{record['style']} style, music {record['music']['name']}. File: {record['file']}._",
        "",
    ]
    if record.get("graphics") or record.get("title_cards"):
        shown = ", ".join(record.get("graphics", [])) or "none"
        line = f"**Graphics** in place of title cards: {shown}."
        if record.get("title_cards"):
            line += f" Chart and map Shots showing a title card instead: {', '.join(record['title_cards'])}."
        out += [line, ""]
    if record.get("scenes"):
        out += [f"**Scenes** drawn and animated in place of title cards: {len(record['scenes'])} Shots "
                f"({', '.join(record['scenes'])}).", ""]
    if record.get("flags"):
        out += [f"**For {RELEASE_APPROVAL}.** Check each of these there.", ""]
        out += [f"- {flag}" for flag in record["flags"]]
        out.append("")
    out += ["### Chapters", "", "| Time | Segment |", "|---|---|"]
    out += [f"| {mmss(c['start'])} | {cell(c['title'])} |" for c in record["chapters"]]
    return "\n".join(out) + "\n"


def render_inputs(paths: Paths, production: Production) -> tuple[dict, dict]:
    """The Timed Script and Narration records of a Production ready to render: Narration made
    from its approved Timed Script, with every line in it, and nothing stale since a reopen."""
    code = production.code
    reopen.check_current(paths, production)
    if production.narration is None or not paths.narration_record(code).exists():
        raise PipelineError(
            f"{code} has no Narration yet. Record the Timed Script and put the recording in the Narration Drop "
            f"({paths.narration_drop}); /narration makes the clean Narration. Nothing written."
        )
    script = read_record(paths.timed_script(code), f"{code}'s Timed Script", schema=1)
    narration = read_record(paths.narration_record(code), f"{code}'s Narration record", schema=1)
    if narration["unmatched"]:
        missing = ", ".join(item["line"] for item in narration["unmatched"])
        raise PipelineError(
            f"{code}'s Narration is missing lines {missing}. Record them into a new file named after the "
            f"Production, put it in the Narration Drop ({paths.narration_drop}) and make the Narration again. "
            "Nothing written."
        )
    return script, narration
