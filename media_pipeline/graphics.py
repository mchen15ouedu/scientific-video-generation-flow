"""Graphics stage: the deterministic half of building a Production's chart and map Shots.

Right after Script Approval, every chart and map Shot of the Timed Script is built from a
dataset its Source in the Research Brief names, or skipped with a reason (a Source with
no dataset to fetch) and flagged for Release Approval. Claude reads `plan` and writes the
spec (each Shot's title, and its chart's data request or its map's basins and points);
`build` checks the whole spec, fetches the data (`datasets`), lays each graphic out
natively in 16:9 and 9:16 (`charts`, `maps`), renders a still of each layout for the
creator (`remotion`), and records it: registry, graphics.json (what later stages read),
the doc's `## Graphics`. Assets go in `<data>/productions/P###/graphics/`.

Every graphic's source line prints its Source's citation and the day the data was fetched.
A citation that carries its own retrieval date has it left out of that line, with a note, so
the line never shows two dates.

A graphic is timeless: it is fitted to its Shot's real length only when a Master or Short
is laid out from the Narration (`timeline`), where it replaces the Segment's title card.

After the creator reopens an approved Timed Script (ADR 0006, `reopen`), the old Graphics are
kept, marked stale. Once the new Timed Script is approved, `plan` names each chart and map Shot
whose graphic the stale build already made (same kind, direction, lines, and Source dataset,
matched across renumbered Source IDs); `build` reuses those the spec leaves out, copying their
assets, stills and data under the Shot's new ID without fetching or rendering again, and builds
only the rest.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import date
from pathlib import Path

from media_pipeline import brand, charts, datasets, layout, maps, remotion, reopen
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_record, read_text_exact, remove_folder, swap_folder, write_text_atomic
from media_pipeline.paths import Paths, staging_dir
from media_pipeline.production_doc import cell, write_section
from media_pipeline.registry import RELEASE_APPROVAL, Production, Registry
from media_pipeline.timed_script import DATA_KINDS, line_texts

SECTION = "Graphics"
AFTER = "Timed Script"  # build-spec order: the Graphics stage comes right after Script Approval
SCHEMA_VERSION = 1
CHART_TYPES = ("line", "bar")
AGGREGATES = ("none", "monthly-mean", "annual-mean", "annual-max", "annual-total")
ALLOWED_AGGREGATES = {"day": AGGREGATES, "month": ("none", "annual-mean", "annual-max", "annual-total"),
                      "year": ("none",)}
ITEM_FIELDS = ("shot", "title", "chart", "map", "skip")
CHART_FIELDS = ("type", "data", "aggregate", "y_label", "highlight")
MAX_TITLE, MAX_LABEL, MAX_HIGHLIGHT = 70, 40, 30
MAX_BASINS, MAX_CONTEXT, MAX_POINTS, MAX_BARS = 6, 3, 12, 80
STILL_SECONDS, STILL_FPS = 6, 30  # each still is the last frame of a 6-second Shot: the graphic fully drawn
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DATE = rf"(?:\d{{4}}-\d{{1,2}}(?:-\d{{1,2}})?|\d{{1,2}}\s+{_MONTH},?\s+\d{{4}}|{_MONTH}\s+\d{{1,2}},?\s+\d{{4}}|{_MONTH}\s+\d{{4}})"
_RETRIEVED = rf"(?:data\s+)?(?:retrieved|accessed|downloaded)(?:\s+on)?:?\s+{_DATE}"
RETRIEVAL_DATE = re.compile(rf"\s*\(\s*({_RETRIEVED})\s*\)|[,;]?\s*\b({_RETRIEVED})\b", re.IGNORECASE)  # "(data retrieved 2026-12-02)"


def plan(paths: Paths, production: Production) -> dict:
    """The chart and map Shots to build, each with its direction, lines and Source, and the
    data providers a spec may ask."""
    code = production.code
    script, brief = _records(paths, production)
    reusable = reopen.reusable_graphics(paths, production, script, brief)
    return {
        "code": code,
        "built": paths.graphics_record(code).exists(),
        "shots": [{**shot, "reuse": reusable[shot["id"]]["id"]} if shot["id"] in reusable else shot
                  for shot in data_shots(script, brief)],
        "providers": datasets.describe(),
        "chart_types": list(CHART_TYPES),
        "aggregates": list(AGGREGATES),
    }


def data_shots(script: dict, brief: dict) -> list[dict]:
    """Every chart and map Shot of a Timed Script, in order, with its Source from the brief."""
    sources = {source["id"]: source for source in brief["sources"]}
    texts = line_texts(script)
    found = []
    for segment in script["segments"]:
        for shot in segment["shots"]:
            if shot["kind"] not in DATA_KINDS:
                continue
            source = sources[shot["source"]]
            found.append({
                "id": shot["id"],
                "kind": shot["kind"],
                "segment": segment["id"],
                "direction": shot["direction"],
                "source": {key: source[key] for key in ("id", "type", "citation", "link", "doi", "finding")
                           if key in source},
                "lines": [texts[line] for line in shot["lines"]],
                "estimated_seconds": shot["estimated_seconds"],
            })
    return found


def build(paths: Paths, production: Production, spec) -> dict:
    """Check the whole spec, fetch every graphic's data, lay each out in 16:9 and 9:16, render
    their stills, and record them. A spec with any problem, or any failed fetch, writes nothing.
    After a reopen, a Shot `plan` marks `reuse` and the spec leaves out keeps its earlier graphic."""
    code = production.code
    script, brief = _records(paths, production)
    shots = data_shots(script, brief)
    reusable = reopen.reusable_graphics(paths, production, script, brief)
    problems = spec_problems(spec, shots, reusable=set(reusable))
    if problems:
        raise PipelineError("The Graphics spec can't be built. Nothing fetched or written.\n- " + "\n- ".join(problems))
    items = {item["shot"]: item for item in spec["graphics"]}
    reused = {shot["id"]: reusable[shot["id"]] for shot in shots if shot["id"] not in items}
    fetched, failures = {}, []
    for shot in shots:
        item = items.get(shot["id"])
        if item is not None and "skip" not in item:
            try:
                fetched[shot["id"]] = _fetch(item)
            except PipelineError as error:
                failures.append(f"{shot['id']}: {error}")
    if failures:
        raise PipelineError("Could not fetch the data for every graphic. Nothing written.\n- " + "\n- ".join(failures))

    at = now()
    style = brand.graphic_style(paths.brand)
    drawn, failures = {}, []
    for shot in shots:
        if shot["id"] in fetched:
            try:
                drawn[shot["id"]] = _draw(shot, items[shot["id"]], fetched[shot["id"]], at)
            except PipelineError as error:
                failures.append(f"{shot['id']}: {error}")
    if failures:
        raise PipelineError("Some graphics can't be drawn from their data. Nothing written.\n- " + "\n- ".join(failures))
    notes = _citation_notes(shots, items)

    folder = paths.graphics_dir(code)
    staging = staging_dir(folder)
    remove_folder(staging)
    (staging / "raw").mkdir(parents=True)
    built, skipped, stills = [], [], []
    try:
        for shot in shots:
            item = items.get(shot["id"])
            if item is None:
                built.append(_reuse(shot, reused[shot["id"]], staging, folder))
                continue
            if "skip" in item:
                skipped.append({"id": shot["id"], "kind": shot["kind"], "source": shot["source"]["id"],
                                "reason": item["skip"].strip(), "flag": RELEASE_APPROVAL})
                continue
            credit, assets = drawn[shot["id"]]
            data = []
            for n, found in enumerate(fetched[shot["id"]], 1):
                raw = []
                for m, body in enumerate(found.raw, 1):
                    name = f"{shot['id']}.{n}.{m}.json"
                    (staging / "raw" / name).write_bytes(body)
                    raw.append(str(folder / "raw" / name))
                data.append({**found.record(), "raw": raw})
            layouts = {}
            for name, asset in assets.items():
                stem = f"{shot['id']}.{layout.LAYOUTS[name].slug}"
                write_text_atomic(staging / f"{stem}.json", json.dumps(asset, ensure_ascii=False) + "\n")
                stills.append({"composition": layout.LAYOUTS[name].still_composition, "out": str(staging / f"{stem}.png"),
                               "frame": STILL_SECONDS * STILL_FPS - 1,
                               "props": {"style": style, "graphic": asset, "seconds": STILL_SECONDS}})
                layouts[name] = {"asset": str(folder / f"{stem}.json"), "still": str(folder / f"{stem}.png")}
            spec_part = {key: item[key] for key in ("chart", "map") if key in item}
            built.append({"id": shot["id"], "kind": shot["kind"], "segment": shot["segment"],
                          "source": shot["source"]["id"], "title": item["title"].strip(), **spec_part,
                          "credit": credit, "data": data, "layouts": layouts})
        peak = None
        if stills:
            jobs = staging / "stills.json"
            write_text_atomic(jobs, json.dumps(stills, ensure_ascii=False) + "\n")
            remotion.prepare(paths)
            peak = remotion.render_stills(paths, jobs=jobs)["peak_memory_gb"]
            jobs.unlink()
            missing = [Path(still["out"]).name for still in stills if not Path(still["out"]).is_file()]
            if missing:
                raise PipelineError(f"Remotion reported success but wrote no {', '.join(missing)}. Nothing recorded.")
    except BaseException:
        remove_folder(staging)
        raise
    swap_folder(staging, folder, "the graphics", holder="viewer")

    record = {"schema": SCHEMA_VERSION, "code": code, "built": at, "shots": built, "skipped": skipped,
              "notes": notes, "peak_memory_gb": peak}
    registry = Registry.load(paths.registry)
    registry.record_graphics(code, at, len(built), len(skipped))
    registry.save()
    write_text_atomic(paths.graphics_record(code), json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    doc = paths.production_doc(code)
    write_text_atomic(doc, write_section(read_text_exact(doc), SECTION, render_section(record), after=AFTER))
    return {"code": code, "built": [shot["id"] for shot in built], "skipped": [shot["id"] for shot in skipped],
            "notes": notes, "folder": str(folder), "peak_memory_gb": peak, "doc": str(doc)}


def _reuse(shot: dict, old: dict, staging: Path, folder: Path) -> dict:
    """An earlier build's graphic for an unchanged Shot, copied into `staging` under the Shot's new
    ID: its assets, stills and raw data, and its record with the new Shot, Segment and Source IDs."""
    layouts = {}
    for name, part in old["layouts"].items():
        stem = f"{shot['id']}.{layout.LAYOUTS[name].slug}"
        shutil.copyfile(part["asset"], staging / f"{stem}.json")
        shutil.copyfile(part["still"], staging / f"{stem}.png")
        layouts[name] = {"asset": str(folder / f"{stem}.json"), "still": str(folder / f"{stem}.png")}
    data = []
    for n, found in enumerate(old["data"], 1):
        raw = []
        for m, path in enumerate((path for path in found["raw"] if Path(path).is_file()), 1):
            name = f"{shot['id']}.{n}.{m}.json"
            shutil.copyfile(path, staging / "raw" / name)
            raw.append(str(folder / "raw" / name))
        data.append({**found, "raw": raw})
    return {**old, "id": shot["id"], "segment": shot["segment"], "source": shot["source"]["id"],
            "data": data, "layouts": layouts, "reused": old["id"]}


# What later stages read: the Master's timeline, and Shorts (ticket 14).


def load(paths: Paths, code: str) -> dict | None:
    """The Graphics record (graphics.json), or None before graphics are built."""
    path = paths.graphics_record(code)
    return read_record(path, f"{code}'s Graphics record") if path.exists() else None


def shot_asset(paths: Paths, code: str, shot_id: str, layout_name: str) -> dict | None:
    """The asset a graphic Shot is drawn from in one layout (`16:9` or `9:16`), as the Remotion
    component `Graphic` takes it; None when the Shot has no graphic (not a chart or map, skipped,
    or graphics not built yet), so a title card shows instead."""
    shot = _built_shot(load(paths, code), shot_id)
    if shot is None:
        return None
    return read_record(Path(shot["layouts"][layout_name]["asset"]), f"{shot_id}'s {layout_name} graphic")


def shot_still(paths: Paths, code: str, shot_id: str, layout_name: str) -> Path | None:
    """The PNG still of a graphic Shot in one layout (the graphic fully drawn, on its own native
    canvas), or None when the Shot has no graphic or its still is gone."""
    shot = _built_shot(load(paths, code), shot_id)
    if shot is None:
        return None
    still = Path(shot["layouts"][layout_name]["still"])
    return still if still.is_file() else None


def shot_assets(paths: Paths, code: str) -> dict[str, dict]:
    """Every graphic Shot's assets by Shot ID, as a timeline carries them:
    {"seg3.shot1": {"landscape": <16:9 asset>, "portrait": <9:16 asset>}}. Empty before graphics are built."""
    record = load(paths, code)
    return {
        shot["id"]: {layout.LAYOUTS[name].orientation: read_record(Path(part["asset"]), f"{shot['id']}'s {name} graphic")
                     for name, part in shot["layouts"].items()}
        for shot in _built_shots(record)
    }


def _built_shots(record: dict | None) -> list[dict]:
    """The graphic Shots a Graphics record holds; none before graphics are built."""
    return (record or {}).get("shots", [])


def _built_shot(record: dict | None, shot_id: str) -> dict | None:
    return next((shot for shot in _built_shots(record) if shot["id"] == shot_id), None)


def coverage(paths: Paths, code: str, script: dict) -> dict:
    """Which chart and map Shots have a graphic, and which show their Segment's title card."""
    record = load(paths, code)
    built = [shot["id"] for shot in _built_shots(record)]
    wanted = [shot["id"] for segment in script["segments"] for shot in segment["shots"] if shot["kind"] in DATA_KINDS]
    return {"built": record is not None, "shots": [shot for shot in wanted if shot in built],
            "title_cards": [shot for shot in wanted if shot not in built]}


# The spec Claude writes.


def spec_problems(spec, shots: list[dict], *, reusable: set[str] = frozenset()) -> list[str]:
    """Every reason the spec can't be built: each chart and map Shot needs exactly one entry,
    built from its own Source's dataset or skipped with a reason. A Shot in `reusable` (an
    unchanged graphic after a reopen) may have none: then its earlier graphic is kept."""
    if not isinstance(spec, dict) or not isinstance(spec.get("graphics"), list):
        return ["The spec must be a JSON object with a 'graphics' list: one entry per chart and map Shot."]
    found = [f"unknown field '{key}' (allowed: graphics)." for key in sorted(set(spec) - {"graphics"})]
    by_id = {shot["id"]: shot for shot in shots}
    seen: list[str] = []
    for n, item in enumerate(spec["graphics"], 1):
        if not isinstance(item, dict):
            found.append(f"graphic {n} must be a JSON object.")
            continue
        shot_id = item.get("shot")
        if shot_id not in by_id:
            found.append(f"graphic {n}: shot {shot_id!r} is not a chart or map Shot of the Timed Script "
                         f"({', '.join(by_id) or 'it has none'}).")
            continue
        if shot_id in seen:
            found.append(f"{shot_id} has more than one entry; give it one.")
            continue
        seen.append(shot_id)
        found += _item_problems(item, by_id[shot_id])
    found += [f"{shot_id} ({by_id[shot_id]['kind']}) has no entry: build it, or skip it with a reason."
              for shot_id in by_id if shot_id not in seen and shot_id not in reusable]
    return found


def _item_problems(item: dict, shot: dict) -> list[str]:
    where, kind, source = shot["id"], shot["kind"], shot["source"]
    found = [f"{where}: unknown field '{key}' (allowed: {', '.join(ITEM_FIELDS)})."
             for key in sorted(set(item) - set(ITEM_FIELDS))]
    if "skip" in item:
        if not _one_line(item["skip"]):
            found.append(f"{where}: 'skip' must be a one-line reason the creator can act on.")
        found += [f"{where}: a skipped Shot has only 'shot' and 'skip'; leave out '{key}'."
                  for key in ("title", "chart", "map") if key in item]
        return found
    if not _one_line(item.get("title")) or len(item["title"].strip()) > MAX_TITLE:
        found.append(f"{where}: 'title' must be one line of at most {MAX_TITLE} characters.")
    other = "map" if kind == "chart" else "chart"
    if other in item:
        found.append(f"{where} is a {kind} Shot; describe it under '{kind}', not '{other}'.")
    if not isinstance(item.get(kind), dict):
        return found + [f"{where}: '{kind}' must be a JSON object (or give 'skip' with a reason)."]
    if source["type"] != "agency-dataset":
        found.append(
            f"{where}: its Source {source['id']} is a {source['type']}, not an agency dataset. A graphic is built only "
            "from a dataset the Research Brief names; skip it with a reason."
        )
    if kind == "chart":
        found += _chart_problems(item["chart"], where, source)
    else:
        found += _map_problems(item["map"], where, source)
    return found


def _chart_problems(chart: dict, where: str, source: dict) -> list[str]:
    found = [f"{where}: chart has no field '{key}' (fields: {', '.join(CHART_FIELDS)})."
             for key in sorted(set(chart) - set(CHART_FIELDS))]
    if chart.get("type") not in CHART_TYPES:
        found.append(f"{where}: chart type {chart.get('type')!r} must be one of {', '.join(CHART_TYPES)}.")
    if not _one_line(chart.get("y_label")) or len(chart["y_label"].strip()) > MAX_LABEL:
        found.append(f"{where}: 'y_label' must name what is measured in one line of at most {MAX_LABEL} characters; "
                     "the unit is added from the data.")
    data_problems = datasets.request_problems(chart.get("data"), where)
    found += data_problems
    if not data_problems:
        provider = chart["data"]["provider"]
        if not datasets.link_is_agencys(source.get("link"), provider):
            agency = datasets.PROVIDERS[provider].agency
            found.append(
                f"{where}: {provider} serves {agency} data, but its Source {source['id']} links to "
                f"{source.get('link')!r}, not {agency}'s sites ({', '.join(datasets.agency_hosts(provider))}). "
                "Fetch the dataset the Source names."
            )
        elif not datasets.names_dataset(source, provider, chart["data"]):
            named = datasets.dataset_name(provider, chart["data"])
            found.append(
                f"{where}: the chart fetches {provider} data for {named}, but its Source {source['id']} names no "
                f"{named} in its citation or link. Fetch the dataset the Source names, or skip it with a reason."
            )
        step = datasets.PROVIDERS[provider].step
        how = chart.get("aggregate", "none")
        if how not in AGGREGATES:
            found.append(f"{where}: aggregate {how!r} must be one of {', '.join(AGGREGATES)}.")
        elif how not in ALLOWED_AGGREGATES[step]:
            found.append(f"{where}: {provider} gives one value a {step}, so aggregate must be one of "
                         f"{', '.join(ALLOWED_AGGREGATES[step])}.")
    if "highlight" in chart:
        found += _highlight_problems(chart["highlight"], where)
    return found


def _highlight_problems(highlight, where: str) -> list[str]:
    if not isinstance(highlight, dict) or set(highlight) - {"from", "to", "label"}:
        return [f"{where}: 'highlight' must be an object with 'from', 'to' and 'label'."]
    found = []
    bounds = [highlight.get("from"), highlight.get("to")]
    if not all(isinstance(bound, str) and _is_time(bound) for bound in bounds):
        found.append(f"{where}: highlight 'from' and 'to' must be YYYY, YYYY-MM or YYYY-MM-DD.")
    elif bounds[1] < bounds[0]:
        found.append(f"{where}: highlight 'to' comes before 'from'.")
    if not _one_line(highlight.get("label")) or len(highlight["label"].strip()) > MAX_HIGHLIGHT:
        found.append(f"{where}: highlight 'label' must be one line of at most {MAX_HIGHLIGHT} characters.")
    return found


def _map_problems(spec_map: dict, where: str, source: dict) -> list[str]:
    found = [f"{where}: map has no field '{key}' (fields: basins, context, points)."
             for key in sorted(set(spec_map) - {"basins", "context", "points"})]
    usgs = datasets.link_is_agencys(source.get("link"), "usgs-wbd")
    if not usgs:
        found.append(
            f"{where}: maps are drawn from USGS basins and monitoring locations, but its Source {source['id']} links "
            f"to {source.get('link')!r}, not the USGS's sites ({', '.join(datasets.USGS_HOSTS)}). Skip it with a reason."
        )
    layers_from = len(found)
    for key, least, most, fields in (("basins", 1, MAX_BASINS, ("huc", "label")), ("context", 0, MAX_CONTEXT, ("huc",)),
                                     ("points", 0, MAX_POINTS, ("site", "label"))):
        layer = spec_map.get(key, [])
        if not isinstance(layer, list) or not least <= len(layer) <= most:
            found.append(f"{where}: '{key}' must be a list of {least} to {most} items.")
            continue
        for n, part in enumerate(layer, 1):
            label = f"{where} {key[:-1] if key != 'context' else key} {n}"
            if not isinstance(part, dict) or set(part) - set(fields):
                found.append(f"{label} must be an object with {' and optional '.join(fields)}.")
                continue
            if key == "points":
                found += datasets.site_problems(part.get("site"), label)
            else:
                found += datasets.huc_problems(part.get("huc"), label)
            if "label" in part and (not _one_line(part["label"]) or len(part["label"].strip()) > MAX_LABEL):
                found.append(f"{label}: 'label' must be one line of at most {MAX_LABEL} characters.")
    if usgs and len(found) == layers_from:
        found += _map_naming_problems(spec_map, where, source)
    return found


def _map_naming_problems(spec_map: dict, where: str, source: dict) -> list[str]:
    """A map draws from the dataset its Source names: the Watershed Boundary Dataset (by name, or
    by one of the map's HUCs) or one of the monitoring locations it marks."""
    hucs = [part["huc"] for key in ("basins", "context") for part in spec_map.get(key, [])]
    sites = [part["site"] for part in spec_map.get("points", [])]
    if (any(datasets.names_dataset(source, "usgs-wbd", {"huc": huc}) for huc in hucs)
            or any(datasets.names_dataset(source, "usgs-site", {"site": site}) for site in sites)):
        return []
    marks = f", nor one of the monitoring locations it marks ({', '.join(sites)})" if sites else ""
    return [
        f"{where}: its Source {source['id']} names none of the data the map draws: not the Watershed Boundary "
        f"Dataset or one of the map's HUCs ({', '.join(hucs)}){marks}. Draw the dataset the Source names, or "
        "skip it with a reason."
    ]


# Fetching and drawing.


def _fetch(item: dict) -> list[datasets.Fetched]:
    if "chart" in item:
        return [datasets.fetch_series(item["chart"]["data"])]
    spec_map = item["map"]
    return ([datasets.fetch_basin(part["huc"]) for part in spec_map["basins"]]
            + [datasets.fetch_basin(part["huc"]) for part in spec_map.get("context", [])]
            + [datasets.fetch_site(part["site"]) for part in spec_map.get("points", [])])


def _draw(shot: dict, item: dict, found: list[datasets.Fetched], at: str) -> tuple[str, dict]:
    """The credit line and each layout's asset for one graphic."""
    notes = [note for fetch in found if isinstance(fetch.data, datasets.Series) for note in fetch.data.notes]
    if "map" in item and "watershed boundary" not in shot["source"]["citation"].lower():
        notes.append("Basin outlines: USGS Watershed Boundary Dataset.")
    citation, _ = _citation(shot["source"]["citation"])
    credit = " ".join([f"Source: {_sentence(citation)}", f"Data retrieved {at[:10]}.", *notes])
    title = item["title"].strip()
    assets = {}
    if "chart" in item:
        chart = item["chart"]
        series = charts.aggregate(found[0].data, chart.get("aggregate", "none"))
        if not series.points:
            raise PipelineError("no month or year has enough values to show; ask for a longer span.")
        if chart["type"] == "bar" and len(series.points) > MAX_BARS:
            raise PipelineError(f"a bar chart of {len(series.points)} bars is too many to read; aggregate it "
                                f"(at most {MAX_BARS} bars) or draw a line.")
        for name in layout.LAYOUTS:
            assets[name] = charts.lay_out(series, chart=chart["type"], title=title, y_label=chart["y_label"].strip(),
                                          credit=credit, layout_name=name, highlight=chart.get("highlight"))
    else:
        spec_map = item["map"]
        basins = len(spec_map["basins"])
        context = len(spec_map.get("context", []))
        for name in layout.LAYOUTS:
            assets[name] = maps.lay_out(
                basins=[(fetch.data, part.get("label") or fetch.data.name)
                        for fetch, part in zip(found[:basins], spec_map["basins"])],
                context=[fetch.data for fetch in found[basins:basins + context]],
                points=[(fetch.data, part.get("label") or fetch.data.name.title())
                        for fetch, part in zip(found[basins + context:], spec_map.get("points", []))],
                title=title, credit=credit, layout_name=name,
            )
    return credit, assets


def _citation(text: str) -> tuple[str, str | None]:
    """A Source's citation as the source line prints it, without a retrieval date of its own (the
    line adds the day the data was fetched), and the date phrases left out, if any."""
    found = [match.group(1) or match.group(2) for match in RETRIEVAL_DATE.finditer(text)]
    if not found:
        return text.strip(), None
    cut = RETRIEVAL_DATE.sub("", text)
    for pattern, tidy in ((r"\(\s*[,;]\s*", "("), (r"\s*[,;]\s*\)", ")"), (r"\(\s*\)", ""), (r"\s+([.,;)])", r"\1"),
                          (r"\.(\s*\.)+", "."), (r"\s{2,}", " ")):
        cut = re.sub(pattern, tidy, cut)
    return cut.strip().rstrip(",;").strip(), "; ".join(phrase.strip() for phrase in found)


def _citation_notes(shots: list[dict], items: dict) -> list[str]:
    """A note for each built graphic's Source whose citation carries its own retrieval date."""
    notes: dict[str, str] = {}
    for shot in shots:
        source = shot["source"]
        _, dated = _citation(source["citation"])
        if dated and "skip" not in items.get(shot["id"], {"skip": "reused"}) and source["id"] not in notes:
            notes[source["id"]] = (
                f"{source['id']}'s citation carries its own retrieval date ({dated}). The source line leaves it out "
                "and shows the day the data was fetched. Leave retrieval dates out of dataset citations."
            )
    return list(notes.values())


# The record and the doc.


def render_section(record: dict) -> str:
    """The Production Doc's `## Graphics` body."""
    shots = record["shots"]
    out = [
        f"_Built {record['built'][:10]}: {len(shots)} graphic{'s' if len(shots) != 1 else ''} from datasets in the "
        "Research Brief, each laid out in 16:9 and 9:16. In the Master each replaces its Segment's title card for "
        "as long as its lines are spoken, timed to the Narration when the Master renders._",
        "",
    ]
    if shots:
        out += ["| Shot | Kind | Title | Source | Data | Stills |", "|---|---|---|---|---|---|"]
        for shot in shots:
            stills = " · ".join(f"[{name}]({Path(part['still']).as_uri()})" for name, part in shot["layouts"].items())
            out.append(f"| {shot['id']} | {shot['kind'].title()} | {cell(shot['title'])} | {shot['source']} | "
                       f"{cell(_describe_data(shot['data']))} | {stills} |")
        out.append("")
    reused = [shot["id"] for shot in shots if "reused" in shot]
    if reused:
        out += [f"**Reused unchanged:** {', '.join(reused)}. Their Source dataset, lines and direction did not change "
                "when the Timed Script was reopened, so their data and stills were kept from the earlier build.", ""]
    if record["skipped"]:
        out += [
            "**Skipped, for Release Approval.** These chart and map Shots show their Segment's title card instead:",
            "",
        ]
        out += [f"- {skip['id']} ({skip['kind']}, {skip['source']}): {skip['reason']}" for skip in record["skipped"]]
        out.append("")
    if record.get("notes"):
        out += ["**Notes from the build:**", ""] + [f"- {note}" for note in record["notes"]]
    return "\n".join(out).rstrip("\n") + "\n"


def _describe_data(data: list[dict]) -> str:
    parts = []
    for found in data:
        if "values" in found:
            parts.append(f"{found['provider']}: {found['values']:,} values, {found['first']} to {found['last']}")
        elif "huc" in found:
            parts.append(f"{found['provider']}: HUC {found['huc']} ({found['name']})")
        else:
            parts.append(f"{found['provider']}: site {found['site']}")
    return "; ".join(parts)


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


def _one_line(text) -> bool:
    return isinstance(text, str) and bool(text.strip()) and len(text.strip().splitlines()) == 1


def _is_time(text: str) -> bool:
    try:
        if len(text) == 4:
            return text.isdigit()
        if len(text) == 7:
            date.fromisoformat(text + "-01")
            return True
        return len(text) == 10 and bool(date.fromisoformat(text))
    except ValueError:
        return False


def check_ready(paths: Paths, production: Production) -> None:
    """Refuse a Production without Script Approval (before a spec is even read)."""
    _records(paths, production)


def _records(paths: Paths, production: Production) -> tuple[dict, dict]:
    """The Timed Script and Research Brief of a Production with Script Approval."""
    code = production.code
    if not production.script_approved:
        raise PipelineError(
            f"{code} has no Script Approval yet. Graphics are built once the creator approves the Timed Script "
            f"with /approve-script {code}. Nothing written."
        )
    return read_record(paths.timed_script(code), f"{code}'s Timed Script"), read_record(paths.research_brief(code), f"{code}'s Research Brief")
