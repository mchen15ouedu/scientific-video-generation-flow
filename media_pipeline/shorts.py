"""Render stage, Shorts: the deterministic half of rendering a Production's 3 Shorts.

Each Short is rendered natively in 9:16 from its Segments, never cropped from the
Master (ADR 0002). `render` checks the Production is ready (Narration with every line and
Hook, music, a caption layout clear of the platforms' buttons, and every Short within 60
seconds once the proposed sentence cuts are taken out), lays out each Short's timeline
(`short_timeline`), puts what Remotion plays in a public folder per Short (the Hook and
the Segments' clean Narration less any cut sentences, the music levelled by ffmpeg, the
Shots' 9:16 assets), renders composition `Short` with Remotion (`remotion`), and records
them: registry, shorts.json (what later stages read), the doc's `## Shorts`. Media goes in
`<data>/productions/P###/shorts/`, outside OneDrive, replacing the previous Shorts only
when all 3 render. `plan` says how long each Short would run and what may be cut.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from media_pipeline import audio, brand, captions, graphics, master, remotion, short_timeline, timeline
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import fingerprint, read_text_exact, remove_folder, swap_folder, write_text_atomic
from media_pipeline.paths import Paths, staging_dir
from media_pipeline.production_doc import write_section
from media_pipeline.registry import Production, Registry
from media_pipeline.timed_script import DATA_KINDS

SECTION = "Shorts"
AFTER = "Master"
SCHEMA_VERSION = 1
COMPOSITION = "Short"  # see remotion/src/Root.tsx
DEFAULT_CONCURRENCY = master.DEFAULT_CONCURRENCY
RELEASE_APPROVAL = master.RELEASE_APPROVAL  # every cut, and a Short outside 30 to 60 s, waits for the creator there


def vertical_asset(paths: Paths, code: str, shot: dict) -> Path | None:
    """The 9:16 asset of a Shot (a Timed Script Shot record), if it has one: an image or a video
    laid out natively in 1080x1920. A chart or map Shot's is the 9:16 still of its graphic (the
    Graphics stage's lookup, `graphics.shot_still`); the Short also carries the graphic itself,
    which Remotion draws and animates over the Shot's real length, the still standing in only if
    it can't (`short_timeline.build`'s `graphics`). Other Shots have none yet, so a 9:16 title card."""
    if shot["kind"] not in DATA_KINDS:
        return None
    return graphics.shot_still(paths, code, shot["id"], "9:16")


def plan(paths: Paths, production: Production) -> dict:
    """What `render` would make: each Short's Segments, question and length, and for a Short past
    60 seconds, how far over it runs and the whole sentences that may be cut from it."""
    code = production.code
    script, narration = master.render_inputs(paths, production)
    music = master.music_track(paths, code)
    shorts = []
    for short in script["shorts"]:
        seconds = short_timeline.short_seconds(script, narration, short["id"])
        over = seconds > short_timeline.MAX_SECONDS
        shorts.append({
            "id": short["id"],
            "segments": short["segments"],
            "question": short["question"],
            "hook": short["hook"]["text"],
            "seconds": seconds,
            "over_by": round(seconds - short_timeline.MAX_SECONDS, 3) if over else 0.0,
            "cut_candidates": short_timeline.cut_candidates(script, narration, short["id"]) if over else [],
        })
    return {
        "code": code,
        "limits": [short_timeline.MIN_SECONDS, short_timeline.MAX_SECONDS],
        "music": music.name if music else None,
        "music_drop": str(paths.music_drop),
        "style": brand.title_card(paths.brand)["style"],
        "shorts": shorts,
    }


def render(paths: Paths, production: Production, *, cuts: list[str] = (),
           concurrency: int = DEFAULT_CONCURRENCY) -> dict:
    """Render the Production's 3 Shorts without the sentences in `cuts`, and record them."""
    code = production.code
    if concurrency < 1:
        raise PipelineError("--concurrency must be 1 or more. Nothing written.")
    script, narration = master.render_inputs(paths, production)
    parts = {part["id"]: part for part in narration["segments"] + narration["hooks"]}
    cuts = list(dict.fromkeys(cuts))
    problems = short_timeline.cut_problems(script, narration, cuts)
    if problems:
        hint = "" if cuts else (f" Run `render shorts-plan {code}` for the sentences that may be cut, and propose "
                                "whole sentences with --cut.")
        raise PipelineError("The Shorts can't be rendered as they are." + hint + " Nothing written.\n- "
                            + "\n- ".join(problems))
    music = master.music_track(paths, code)
    if music is None:
        raise PipelineError(
            f"{code} has no music yet. Put the track in the Music Drop ({paths.music_drop}) named after the "
            f"Production, such as {code}-calm-river.mp3. Nothing written."
        )
    card = brand.title_card(paths.brand)
    caption_style = captions.layout(brand.captions(paths.brand), *short_timeline.SIZE)
    drawn = {shot_id: {"portrait": pair["portrait"]} for shot_id, pair in graphics.shot_assets(paths, code).items()}
    graphic_style = brand.graphic_style(paths.brand)

    folder = paths.shorts_dir(code)
    staging = staging_dir(folder)
    remove_folder(staging)
    made, peak = [], 0.0
    try:
        remotion.prepare(paths)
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
                                            caption_style=caption_style, music_file="music.wav", cuts=set(cuts),
                                            assets=assets, graphics=drawn, graphic_style=graphic_style)
            for playing in laid_out["narration"]:
                part = parts[playing["id"]]
                audio.cut_wav(paths.narration_dir(code) / part["file"], public / "narration" / part["file"],
                                timeline.kept_ranges(part, set(cuts)))
            audio.level_music(music, public / "music.wav", laid_out["seconds"])
            props = work / "timeline.json"
            write_text_atomic(props, json.dumps(laid_out, indent=1, ensure_ascii=False) + "\n")
            out = staging / f"{short['id']}.mp4"
            report = remotion.render(paths, composition=COMPOSITION, timeline=props, public=public, out=out,
                                     concurrency=concurrency)
            if not out.is_file():
                raise PipelineError(f"Remotion reported success but wrote no {out.name}. Nothing recorded.")
            peak = max(peak, report["peak_memory_gb"])
            made.append(_short_record(script, narration, short, laid_out, folder / out.name, cuts))
    except BaseException:
        remove_folder(staging)
        raise
    swap_folder(staging, folder, "the render")

    at = now()
    width, height = short_timeline.SIZE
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
                           sum(len(short["cuts"]) for short in made),
                           sum(len(short["cuts"]) + len(short["flags"]) for short in made))
    registry.save()
    write_text_atomic(paths.shorts_record(code), json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    doc = paths.production_doc(code)
    write_text_atomic(doc, write_section(read_text_exact(doc), SECTION, render_section(record, script), after=AFTER))
    return {
        "code": code,
        "shorts": [{key: short[key] for key in ("id", "file", "seconds", "cuts", "flags")} for short in made],
        "peak_memory_gb": peak,
        "doc": str(doc),
    }


def _short_record(script: dict, narration: dict, short: dict, laid_out: dict, out: Path, cuts) -> dict:
    """What shorts.json says of one rendered Short."""
    kinds = {shot["id"]: shot["kind"] for segment in script["segments"] for shot in segment["shots"]}
    texts = {c["line"]: c for c in short_timeline.cut_candidates(script, narration, short["id"])}
    seconds, name = laid_out["seconds"], f"Short {short['id'].removeprefix('short')}"
    flags = []
    if seconds > short_timeline.MAX_SECONDS:  # nothing in it may be cut, or the cuts would have been refused
        flags.append(f"{name} runs {_clock(seconds)}, past {_clock(short_timeline.MAX_SECONDS)}, and none of its "
                     f"sentences may be cut: for {RELEASE_APPROVAL}.")
    if seconds < short_timeline.MIN_SECONDS:
        flags.append(f"{name} runs {_clock(seconds)}, under {_clock(short_timeline.MIN_SECONDS)}: "
                     f"for {RELEASE_APPROVAL}.")
    return {
        "id": short["id"],
        "file": str(out),
        "seconds": laid_out["seconds"],
        "segments": list(short["segments"]),
        "question": short["question"],
        "hook": {"id": short["hook"]["id"], "text": short["hook"]["text"]},
        "shots": [{"id": shot, "kind": kinds[shot], "layout": "9:16" if visual["asset"] else "title card"}
                  for visual in laid_out["visuals"] for shot in visual["shots"]],
        "cuts": [{**texts[line], "flag": RELEASE_APPROVAL} for line in cuts if line in texts],
        "flags": flags,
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
        f"| {short['id'].removeprefix('short')} | {_cell(short['question'])} | "
        f"{_cell(', '.join(titles[s] for s in short['segments']))} | {_clock(short['seconds'])} | {short['file']} |"
        for short in record["shorts"]
    ]
    cuts = [(short, cut) for short in record["shorts"] for cut in short["cuts"]]
    flags = [flag for short in record["shorts"] for flag in short["flags"]]
    if cuts or flags:
        out += ["", f"**For {RELEASE_APPROVAL}.** Check each of these there. A sentence cut here is left out of "
                    "its Short only, not the Master; to keep one, the Shorts are rendered again with other sentences "
                    "cut instead.", ""]
        out += [f"- Short {short['id'].removeprefix('short')}, cut {master._where(cut['line'])} "
                f"({cut['seconds']:.1f} s): {cut['text']}" for short, cut in cuts]
        out += [f"- {flag}" for flag in flags]
    return "\n".join(out) + "\n"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _clock(seconds: float) -> str:
    total = round(seconds)
    return f"{total // 60}:{total % 60:02d}"
