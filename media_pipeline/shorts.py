"""Render stage, Shorts: the deterministic half of rendering a Production's 3 Shorts.

Each Short is rendered natively in 9:16 from its Segments, never cropped from the
Master (ADR 0002). `render` checks the Production is ready (Narration with every line and
Hook, music, a caption layout clear of the platforms' buttons, and every Short within the
3 minutes the platforms accept), lays out each Short's timeline (`short_timeline`), puts
what Remotion plays in a public folder per Short (the Hook and the Segments' clean
Narration, every sentence of it: nothing is cut after recording, spec 53; the music
levelled by ffmpeg, the
Shots' 9:16 assets; each checked scene, spec 50, drawn natively in 9:16 in place of its
asset or title card), renders composition `Short` with Remotion (`remotion`), and records
them: registry, shorts.json (what later stages read), the doc's `## Shorts`. Media goes in
`<data>/productions/P###/shorts/`, outside OneDrive, replacing the previous Shorts only
when all 3 render. A Short outside 30 to 60 seconds is flagged for Release Approval,
never cut. `plan` says how long each Short would run.
Each Short ends on a lighter Sources card (`sources_card.short_card`, spec 40): the Sources
its own lines cite, or "Sources: see the full video" when they don't fit one 9:16 page.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from media_pipeline import audio, brand, captions, graphics, master, remotion, scenes, short_timeline, sources_card, timeline
from media_pipeline.clock import mmss, now
from media_pipeline.errors import PipelineError
from media_pipeline.files import fingerprint, read_text_exact, remove_folder, swap_folder, write_text_atomic
from media_pipeline.layout import PORTRAIT
from media_pipeline.narration import parts_by_id as narration_parts
from media_pipeline.paths import Paths, staging_dir
from media_pipeline.production_doc import cell, write_section
from media_pipeline.registry import RELEASE_APPROVAL, Production, Registry
from media_pipeline.timed_script import DATA_KINDS

SECTION = "Shorts"
AFTER = "Master"
SCHEMA_VERSION = 1
COMPOSITION = "Short"  # see remotion/src/Root.tsx
DEFAULT_CONCURRENCY = master.DEFAULT_CONCURRENCY


def vertical_asset(paths: Paths, code: str, shot: dict) -> Path | None:
    """The 9:16 asset of a Shot (a Timed Script Shot record), if it has one: an image or a video
    laid out natively in 1080x1920. A chart or map Shot's is the 9:16 still of its graphic (the
    Graphics stage's lookup, `graphics.shot_still`); the Short also carries the graphic itself,
    which Remotion draws and animates over the Shot's real length, the still standing in only if
    it can't (`short_timeline.build`'s `graphics`). Other Shots have none yet, so a 9:16 title card."""
    if shot["kind"] not in DATA_KINDS:
        return None
    return graphics.shot_still(paths, code, shot["id"], PORTRAIT.name)


def plan(paths: Paths, production: Production) -> dict:
    """What `render` would make: each Short's Segments, question and length."""
    code = production.code
    script, narration = master.render_inputs(paths, production)
    music = master.music_track(paths, code)
    cards = short_cards(paths, code, script)
    shorts = []
    for short in script["shorts"]:
        card = cards[short["id"]]
        shorts.append({
            "id": short["id"],
            "segments": short["segments"],
            "question": short["question"],
            "hook": short["hook"]["text"],
            "seconds": short_timeline.short_seconds(script, narration, short["id"], card["seconds"]),
            "sources_card": card_summary(card),
        })
    return {
        "code": code,
        "limits": [short_timeline.MIN_SECONDS, short_timeline.MAX_SECONDS],
        "ceiling": short_timeline.CEILING,
        "music": music.name if music else None,
        "music_drop": str(paths.music_drop),
        "style": brand.title_card(paths.brand)["style"],
        "shorts": shorts,
    }


def short_cards(paths: Paths, code: str, script: dict) -> dict[str, dict]:
    """The Sources card each Short ends on, by Short ID, in the brand's style and hold."""
    settings = brand.sources_card(paths.brand)
    sources = sources_card.brief_sources(paths, code)
    return {short["id"]: sources_card.short_card(sources, sources_card.cited_by(script, short), style=settings["style"],
                                                 hold_seconds=settings["short_hold_seconds"])
            for short in script["shorts"]}


def card_summary(card: dict) -> dict:
    """What plan, shorts.json and the doc say of a Short's Sources card."""
    return {"sources": card["sources"], "fallback": card["fallback"], "seconds": card["seconds"]}


def render(paths: Paths, production: Production, *, concurrency: int = DEFAULT_CONCURRENCY) -> dict:
    """Render the Production's 3 Shorts, every recorded sentence in each, and record them."""
    code = production.code
    if concurrency < 1:
        raise PipelineError("--concurrency must be 1 or more. Nothing written.")
    script, narration = master.render_inputs(paths, production)
    parts = narration_parts(narration)
    cards = short_cards(paths, code, script)
    too_long = [f"Short {number} would run {mmss(seconds)}, past {mmss(short_timeline.CEILING)}, the longest "
                "Short YouTube and Instagram accept"
                for number, short in enumerate(script["shorts"], 1)
                if (seconds := short_timeline.short_seconds(script, narration, short["id"], cards[short["id"]]["seconds"]))
                > short_timeline.CEILING]
    if too_long:
        raise PipelineError("The Shorts can't be rendered: nothing is cut after recording, so give the Short fewer "
                            "Segments or record it shorter. Nothing written.\n- " + "\n- ".join(too_long))
    music = master.music_track(paths, code)
    if music is None:
        raise PipelineError(
            f"{code} has no music yet. Put the track in the Music Drop ({paths.music_drop}) named after the "
            f"Production, such as {code}-calm-river.mp3. Nothing written."
        )
    card = brand.title_card(paths.brand)
    caption_style = captions.layout(brand.captions(paths.brand), *PORTRAIT.size)
    drawn = {shot_id: {PORTRAIT.orientation: pair[PORTRAIT.orientation]}
             for shot_id, pair in graphics.shot_assets(paths, code).items()}
    graphic_style = brand.graphic_style(paths.brand)
    shown = scenes.checked(paths, code)

    folder = paths.shorts_dir(code)
    staging = staging_dir(folder)
    remove_folder(staging)
    made, peak = [], 0.0
    try:
        remotion.prepare(paths)
        scenes.install(paths, shown)
        for short in script["shorts"]:
            work = staging / short["id"]
            public = work / "public"
            (public / "narration").mkdir(parents=True)
            assets = {}
            for shot in (shot for s in script["segments"] if s["id"] in short["segments"] for shot in s["shots"]):
                source = vertical_asset(paths, code, shot)
                if source is not None:
                    assets[shot["id"]] = f"shots/{shot['id']}{Path(source).suffix.lower()}"
                    (public / "shots").mkdir(exist_ok=True)
                    shutil.copyfile(source, public / assets[shot["id"]])
            laid_out = short_timeline.build(script, narration, short["id"], title_card=card,
                                            caption_style=caption_style, music_file="music.wav",
                                            assets=assets, graphics=drawn, graphic_style=graphic_style,
                                            scenes=set(shown), sources_card=cards[short["id"]])
            for playing in laid_out["narration"]:
                part = parts[playing["id"]]
                shutil.copyfile(paths.narration_dir(code) / part["file"], public / "narration" / part["file"])
            audio.level_music(music, public / "music.wav", laid_out["seconds"])
            props = work / "timeline.json"
            write_text_atomic(props, json.dumps(laid_out, indent=1, ensure_ascii=False) + "\n")
            out = staging / f"{short['id']}.mp4"
            report = remotion.render(paths, composition=COMPOSITION, timeline=props, public=public, out=out,
                                     concurrency=concurrency)
            if not out.is_file():
                raise PipelineError(f"Remotion reported success but wrote no {out.name}. Nothing recorded.")
            peak = max(peak, report["peak_memory_gb"])
            made.append(_short_record(script, short, laid_out, folder / out.name))
    except BaseException:
        remove_folder(staging)
        raise
    swap_folder(staging, folder, "the render")

    at = now()
    width, height = PORTRAIT.size
    record = {
        "schema": SCHEMA_VERSION,
        "code": code,
        "rendered": at,
        "width": width,
        "height": height,
        "fps": short_timeline.FPS,
        "style": card["style"],
        "music": fingerprint(music),
        "shorts": made,
        "concurrency": concurrency,
        "peak_memory_gb": peak,
    }
    registry = Registry.load(paths.registry)
    registry.record_shorts(code, at, [short["seconds"] for short in made], record["music"],
                           sum(len(short["flags"]) for short in made))
    registry.save()
    write_text_atomic(paths.shorts_record(code), json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    doc = paths.production_doc(code)
    write_text_atomic(doc, write_section(read_text_exact(doc), SECTION, render_section(record, script), after=AFTER))
    return {
        "code": code,
        "shorts": [{key: short[key] for key in ("id", "file", "seconds", "flags")} for short in made],
        "peak_memory_gb": peak,
        "doc": str(doc),
    }


def _short_record(script: dict, short: dict, laid_out: dict, out: Path) -> dict:
    """What shorts.json says of one rendered Short."""
    kinds = {shot["id"]: shot["kind"] for segment in script["segments"] for shot in segment["shots"]}
    seconds, name = laid_out["seconds"], f"Short {short['id'].removeprefix('short')}"
    flags = []
    if seconds > short_timeline.MAX_SECONDS:
        flags.append(f"{name} runs {mmss(seconds)}, past {mmss(short_timeline.MAX_SECONDS)}: for {RELEASE_APPROVAL}.")
    if seconds < short_timeline.MIN_SECONDS:
        flags.append(f"{name} runs {mmss(seconds)}, under {mmss(short_timeline.MIN_SECONDS)}: "
                     f"for {RELEASE_APPROVAL}.")
    shots = [{"id": shot, "kind": kinds[shot],
              "layout": "scene" if visual.get("scene") else PORTRAIT.name if visual["asset"] else "title card"}
             for visual in laid_out["visuals"] for shot in visual["shots"]]
    plain = [shot["id"] for shot in shots if shot["layout"] == "title card"]
    if plain:
        flags.append(f"{name}: {scenes.title_card_flag(plain)}")
    return {
        "id": short["id"],
        "file": str(out),
        "seconds": laid_out["seconds"],
        "segments": list(short["segments"]),
        "question": short["question"],
        "hook": {"id": short["hook"]["id"], "text": short["hook"]["text"]},
        "shots": shots,
        "flags": flags,
        "sources_card": card_summary(laid_out["sources_card"]),
    }


def render_section(record: dict, script: dict) -> str:
    """The Production Doc's `## Shorts` body."""
    titles = {segment["id"]: segment["title"] for segment in script["segments"]}
    out = [
        f"_Rendered {record['rendered'][:10]}: {len(record['shorts'])} Shorts at {record['width']}x{record['height']}, "
        f"each opening with its Hook, with captions; title cards and captions in the {record['style']} style, music "
        f"{record['music']['name']}._",
        "",
        "| Short | Question | Segments | Length | File |",
        "|---|---|---|---|---|",
    ]
    out += [
        f"| {short['id'].removeprefix('short')} | {cell(short['question'])} | "
        f"{cell(', '.join(titles[s] for s in short['segments']))} | {mmss(short['seconds'])} | {short['file']} |"
        for short in record["shorts"]
    ]
    cards = [(short["id"].removeprefix("short"), short["sources_card"]) for short in record["shorts"]
             if short.get("sources_card")]
    if cards:
        listed = [f"Short {number}: {', '.join(card['sources'])}" if not card["fallback"]
                  else f"Short {number}: \"{sources_card.SEE_FULL_VIDEO}\"" for number, card in cards]
        out += ["", f"**Sources cards.** Each Short ends on a card with the Sources its own lines cite. "
                    f"{'. '.join(listed)}."]
    flags = [flag for short in record["shorts"] for flag in short["flags"]]
    if flags:
        out += ["", f"**For {RELEASE_APPROVAL}.** Check each of these there.", ""]
        out += [f"- {flag}" for flag in flags]
    return "\n".join(out) + "\n"
