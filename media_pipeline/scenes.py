"""Scenes stage: every Shot drawn and animated (spec 50).

Claude writes one scene per Shot: a small Remotion component drawn with the drawing kit
(remotion/src/kit, whose README.md is the guide), saved as
content/productions/P###/scenes/<shot>.tsx, from the Shot's visual direction and the words
spoken over it. `plan` lists what to draw: each Shot's direction, lines, length and words timed
from its start on the real Narration, and the canvases it needs (16:9 always, 9:16 too when the
Shot is in a Short). `check` puts the scenes in the Remotion working copy, renders stills of
each on every canvas it needs, fails loudly on a scene that doesn't render or draws nothing,
and records them: scenes.json (what the Master and Shorts read) and the doc's `## Scenes`.

The Master and Shorts draw each checked scene over its Shot's real length, moving on the
words, in place of its title card or stock asset (`checked`, `install`). A chart or map Shot
with a graphic keeps its graphic. A Shot with neither shows its title card, flagged for Release
Approval. A scene changed after its check is refused until it is checked again.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from media_pipeline import graphics, master, remotion, timeline
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import fingerprint, read_record, read_text_exact, remove_folder, swap_folder, write_text_atomic
from media_pipeline.layout import LANDSCAPE, LAYOUTS, PORTRAIT
from media_pipeline.paths import REPO_ROOT, Paths, staging_dir
from media_pipeline.production_doc import cell, write_section
from media_pipeline.registry import RELEASE_APPROVAL, Production
from media_pipeline.timed_script import line_texts

SECTION = "Scenes"
AFTER = "Narration"  # scenes move on the Narration's words, so they are written after it
SCHEMA_VERSION = 1
KIT = REPO_ROOT / "remotion" / "src" / "kit"
EXAMPLE = REPO_ROOT / "remotion" / "src" / "scenes" / "sample.tsx"
COMPOSITIONS = {LANDSCAPE.name: "Scene", PORTRAIT.name: "SceneVertical"}
STILL_POINTS = (0.25, 0.6, 0.97)  # where a scene's stills are taken, as fractions of its Shot
KIT_IMPORT = "../../kit"  # where a scene finds the kit once installed (src/scenes/production/)
FEWEST_COLOURS = 4  # a still with fewer distinct colours than this drew nothing
IMPORT = re.compile(  # what an import statement, a bare import or an import() call loads; not comments or text
    r"""^\s*(?:import|export)\s[^;'"]*?\bfrom\s*['"]([^'"]+)['"]|^\s*import\s*['"]([^'"]+)['"]|\bimport\(\s*['"]([^'"]+)['"]""",
    re.MULTILINE,
)
DEFAULT_EXPORT = re.compile(r"^export\s+default\s+", re.MULTILINE)
SHOT_FILE = re.compile(r"^seg\d+\.shot\d+$")
PACKAGES = ("react", "remotion")  # what a scene may import besides the kit; @remotion/* too


def scene_files(paths: Paths, code: str) -> dict[str, Path]:
    """The scenes Claude has written for a Production, by Shot ID (the file's name)."""
    folder = paths.scenes_source(code)
    return {path.stem: path for path in sorted(folder.glob("*.tsx"))} if folder.is_dir() else {}


def plan(paths: Paths, production: Production) -> dict:
    """What to draw: every Shot without a chart or map graphic, with its visual direction, lines,
    length in the Master, the words spoken over it (seconds from the Shot's start), the canvases
    it needs, and its scene file if written; and the kit's guide and worked example."""
    code = production.code
    script, narration = master.render_inputs(paths, production)
    drawn = graphics.shot_assets(paths, code)
    windows = _windows(script, narration, drawn, scenes=_shot_ids(script))
    files = scene_files(paths, code)
    texts = line_texts(script)
    in_short = _shorts_by_shot(script)
    shots, kept = [], []
    for segment in script["segments"]:
        for shot in segment["shots"]:
            if shot["id"] in drawn:
                kept.append(shot["id"])
                continue
            window = windows.get(shot["id"])
            shots.append({
                "id": shot["id"],
                "segment": segment["id"],
                "title": segment["title"],
                "kind": shot["kind"],
                "direction": shot["direction"],
                "lines": [{"id": line, "text": texts[line]} for line in shot["lines"]],
                "seconds": round(window["end"] - window["start"], 3) if window else 0.0,
                "words": window["scene"]["words"] if window else [],
                "layouts": [LANDSCAPE.name] + ([PORTRAIT.name] if shot["id"] in in_short else []),
                "short": in_short.get(shot["id"]),
                "file": str(paths.scenes_source(code) / f"{shot['id']}.tsx"),
                "written": shot["id"] in files,
            })
    return {
        "code": code,
        "kit": str(KIT / "README.md"),
        "example": str(EXAMPLE),
        "folder": str(paths.scenes_source(code)),
        "shots": shots,
        "graphics": kept,
        "unknown_files": sorted(set(files) - _shot_ids(script)),
    }


def check(paths: Paths, production: Production) -> dict:
    """Check every scene written for a Production: each names a Shot without a graphic, exports its
    scene, imports only the kit, React and Remotion, renders on each canvas its Shot needs, and draws
    something. Record them all, or nothing when any fails."""
    code = production.code
    script, narration = master.render_inputs(paths, production)
    timed_by = fingerprint(paths.narration_record(code))  # the stills show this Narration's timing
    files = scene_files(paths, code)
    drawn = graphics.shot_assets(paths, code)
    problems = file_problems(files, _shot_ids(script), set(drawn))
    if not files:
        problems.append(f"No scenes yet: write them in {paths.scenes_source(code)}, one per Shot "
                        f"(`scenes plan {code}` lists them).")
    if problems:
        raise PipelineError("The scenes can't be checked. Nothing written.\n- " + "\n- ".join(problems))

    windows = _windows(script, narration, drawn, scenes=set(files))
    in_short = _shorts_by_shot(script)
    folder = paths.scenes_dir(code)
    staging = staging_dir(folder)
    remove_folder(staging)
    staging.mkdir(parents=True)
    checked, stills = [], []
    try:
        for shot_id in (shot for shot in _shot_ids_in_order(script) if shot in files):  # in script order
            path, window = files[shot_id], windows.get(shot_id)
            if window is None:  # every line of the Shot is gone from the Narration: nothing to check against
                continue
            seconds = round(window["end"] - window["start"], 3)
            layouts = {}
            for name in [LANDSCAPE.name] + ([PORTRAIT.name] if shot_id in in_short else []):
                outs = []
                for n, point in enumerate(STILL_POINTS, 1):
                    out = staging / f"{shot_id}.{LAYOUTS[name].slug}.{n}.png"
                    stills.append({"composition": COMPOSITIONS[name], "out": str(out),
                                   "frame": max(0, round(point * seconds * timeline.FPS) - 1),
                                   "props": {"scene": shot_id, "seconds": seconds, "words": window["scene"]["words"]}})
                    outs.append(str(folder / out.name))
                layouts[name] = outs
            checked.append({"shot": shot_id, "file": fingerprint(path), "seconds": seconds, "stills": layouts})
        jobs = staging / "stills.json"
        write_text_atomic(jobs, json.dumps(stills, ensure_ascii=False) + "\n")
        remotion.prepare(paths)
        install(paths, files)
        try:
            remotion.typecheck(paths, log=staging / "typecheck.log")
        except PipelineError as error:
            raise PipelineError(_source_names(str(error)) + "\nNothing recorded.") from None
        peak = remotion.render_stills(paths, jobs=jobs)["peak_memory_gb"]
        jobs.unlink()
        missing = [Path(still["out"]).name for still in stills if not Path(still["out"]).is_file()]
        if missing:
            raise PipelineError(f"Remotion reported success but wrote no {', '.join(missing)}. Nothing recorded.")
        blank = sorted({Path(still["out"]).name for still in stills if is_blank(Path(still["out"]))})
        if blank:
            raise PipelineError("These stills show nothing but one colour: the scene drew nothing there. "
                                "Nothing recorded.\n- " + "\n- ".join(blank))
    except BaseException:
        remove_folder(staging)
        raise
    swap_folder(staging, folder, "the scene stills", holder="viewer")

    at = now()
    shown = {item["shot"] for item in checked}
    record = {"schema": SCHEMA_VERSION, "code": code, "checked": at, "narration": timed_by, "scenes": checked,
              "title_cards": [shot for shot in _shot_ids_in_order(script) if shot not in shown and shot not in drawn],
              "peak_memory_gb": peak}
    write_text_atomic(paths.scenes_record(code), json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    doc = paths.production_doc(code)
    write_text_atomic(doc, write_section(read_text_exact(doc), SECTION, render_section(record), after=AFTER))
    return {"code": code, "scenes": [item["shot"] for item in checked], "title_cards": record["title_cards"],
            "stills": str(folder), "peak_memory_gb": peak, "doc": str(doc)}


def file_problems(files: dict[str, Path], shots: set[str], drawn: set[str]) -> list[str]:
    """Every reason a scene file can't be used: it names no Shot, its Shot has a graphic, it has no
    default export, or it imports something other than the kit, React and Remotion."""
    found = []
    for shot_id, path in files.items():
        if shot_id not in shots:
            found.append(f"{path.name} names no Shot of the Timed Script; name it after its Shot (seg3.shot1.tsx).")
            continue
        if shot_id in drawn:
            found.append(f"{shot_id} is a chart or map Shot with a graphic, which the Master shows instead; "
                         f"remove {path.name}.")
            continue
        text = read_text_exact(path)
        if not DEFAULT_EXPORT.search(text):
            found.append(f"{path.name} has no `export default`: export the scene component as the default.")
        for name in (next(group for group in found if group) for found in IMPORT.findall(text)):
            if name != KIT_IMPORT and name not in PACKAGES and not name.startswith("@remotion/"):
                found.append(f"{path.name} imports '{name}': a scene imports only '{KIT_IMPORT}', React and Remotion.")
    return found


def is_blank(still: Path) -> bool:
    """Whether a still shows (almost) nothing but one colour."""
    from PIL import Image

    with Image.open(still) as image:
        colours = image.convert("RGB").getcolors(FEWEST_COLOURS)
    return colours is not None


# What the Master and Shorts read.


def checked(paths: Paths, code: str) -> dict[str, Path]:
    """The scenes the Master and Shorts draw, by Shot ID: every scene in the Scenes record, each
    unchanged since its check. Empty before scenes are checked. A scene changed, removed or added
    since the check is refused, and so is every scene once the Narration changed (its stills were
    checked on the old timing): check them again first."""
    path = paths.scenes_record(code)
    if not path.exists():
        return {}
    record = read_record(path, f"{code}'s Scenes record", schema=SCHEMA_VERSION)
    timed_by = record.get("narration", {}).get("sha256")
    if timed_by != fingerprint(paths.narration_record(code))["sha256"]:
        raise PipelineError(f"{code}'s Narration changed since `scenes check {code}`, so the scene stills show "
                            "old timing. Run it again so every scene drawn has been seen on the words it plays "
                            "over. Nothing written.")
    files = scene_files(paths, code)
    found, changed = {}, []
    for item in record["scenes"]:
        source = files.get(item["shot"])
        if source is None:
            changed.append(f"{item['shot']} (its scene is gone)")
        elif fingerprint(source)["sha256"] != item["file"]["sha256"]:
            changed.append(f"{item['shot']} (changed)")
        else:
            found[item["shot"]] = source
    recorded = {item["shot"] for item in record["scenes"]}
    changed += [f"{shot_id} (not checked yet)" for shot_id in files if shot_id not in recorded]
    if changed:
        raise PipelineError(f"Some scenes changed since `scenes check {code}`: {', '.join(changed)}. Run it again "
                            "so every scene drawn has been seen. Nothing written.")
    return found


def install(paths: Paths, files: dict[str, Path]) -> None:
    """Put a Production's scenes in the Remotion working copy (after `remotion.prepare`, which resets
    it to the repo's source): each in src/scenes/production/, and a registry importing them."""
    work = paths.remotion_dir / "src" / "scenes"
    own = work / "production"
    remove_folder(own)
    own.mkdir(parents=True)
    imports, entries = [], []
    for n, (shot_id, source) in enumerate(sorted(files.items())):
        if not SHOT_FILE.match(shot_id):
            raise PipelineError(f"{source.name} is not named after a Shot (seg3.shot1.tsx). Nothing written.")
        module = shot_id.replace(".", "_")
        shutil.copyfile(source, own / f"{module}.tsx")
        imports.append(f"import Scene{n} from './production/{module}';")
        entries.append(f"\t'{shot_id}': Scene{n},")
    registry = [
        "// Written by the Scenes stage (media_pipeline/scenes.py) for one Production; the repo's copy holds",
        "// only the sample.",
        "import type {SceneComponent} from '../kit';",
        "import {SampleScene} from './sample';",
        *imports,
        "",
        "export const SCENES: Record<string, SceneComponent> = {",
        "\tsample: SampleScene,",
        *entries,
        "};",
        "",
    ]
    write_text_atomic(work / "registry.ts", "\n".join(registry))


def title_card_flag(shots: list[str]) -> str:
    """The Release Approval flag for Shots showing a title card: no scene and no graphic."""
    return (f"{len(shots)} Shot{'s' if len(shots) != 1 else ''} show a title card, with no scene or graphic: "
            f"{', '.join(shots)}. For {RELEASE_APPROVAL}.")


def render_section(record: dict) -> str:
    """The Production Doc's `## Scenes` body."""
    out = [f"_Checked {record['checked'][:10]}: {len(record['scenes'])} scenes, drawn and animated in the "
           f"channel's cartoon style, each moving on the words spoken over it._", ""]
    if record["title_cards"]:
        out += [f"**For {RELEASE_APPROVAL}.** {title_card_flag(record['title_cards'])}", ""]
    out += ["| Shot | Seconds | Stills |", "|---|---|---|"]
    for item in record["scenes"]:
        stills = " · ".join(f"[{name} {n}]({Path(still).as_uri()})" for name, outs in item["stills"].items()
                            for n, still in enumerate(outs, 1))
        out.append(f"| {cell(item['shot'])} | {item['seconds']:.1f} | {stills} |")
    return "\n".join(out) + "\n"


def _source_names(text: str) -> str:
    """`text` with each installed scene's path (src/scenes/production/seg3_shot1.tsx) given as the
    file Claude wrote (seg3.shot1.tsx)."""
    return re.sub(r"src[\\/]scenes[\\/]production[\\/](seg\d+)_(shot\d+)\.tsx", r"\1.\2.tsx", text)


def _windows(script: dict, narration: dict, drawn: dict, *, scenes) -> dict[str, dict]:
    """Each Shot's window in the Master (no cuts), with its scene's words when it is in `scenes`."""
    laid_out = timeline.build(script, narration, title_card={}, music_file="", graphics=drawn, scenes=scenes)
    return {shot["id"]: shot for segment in laid_out["segments"] for shot in segment["shots"]}


def _shot_ids(script: dict) -> set[str]:
    return set(_shot_ids_in_order(script))


def _shot_ids_in_order(script: dict) -> list[str]:
    return [shot["id"] for segment in script["segments"] for shot in segment["shots"]]


def _shorts_by_shot(script: dict) -> dict[str, str]:
    """The Short each Shot is in, by Shot ID; a Shot in no Short is left out."""
    short_of = {segment: short["id"] for short in script["shorts"] for segment in short["segments"]}
    return {shot["id"]: short_of[segment["id"]] for segment in script["segments"] if segment["id"] in short_of
            for shot in segment["shots"]}
