"""A P001 whose Research Brief names fetchable datasets and whose Timed Script plans charts and
maps from them, a Graphics spec for it, and a fake of Remotion's still renderer."""

from __future__ import annotations

import json
from pathlib import Path

from research_samples import brief_works, valid_brief
from samples import doc_of, handle_sample_inbox, sections
from script_samples import approve_style_guide, valid_script, write_file, write_script

from media_pipeline import datasets, full_text
from media_pipeline.paths import load_paths

FLOW = {
    "id": "S6",
    "type": "agency-dataset",
    "citation": "U.S. Geological Survey (2026). USGS Water Data for the Nation: daily discharge, Mississippi River "
                "at Vicksburg, MS (site 07289000).",
    "link": "https://waterdata.usgs.gov/monitoring-location/USGS-07289000/",
    "open_access": "public",
    "full_text_read": False,
    "finding": "The Mississippi at Vicksburg carries about 600,000 cubic feet of water a second in a wet spring.",
}
BASINS = {
    "id": "S7",
    "type": "agency-dataset",
    "citation": "U.S. Geological Survey (2025). Watershed Boundary Dataset (WBD).",
    "link": "https://www.usgs.gov/national-hydrography/watershed-boundary-dataset",
    "open_access": "public",
    "full_text_read": False,
    "finding": "The lower Mississippi near Vicksburg drains a basin of about 1,800 square kilometres of its own.",
}


def graphics_brief() -> dict:
    """The sample brief plus two agency datasets the graphics stage can fetch: S6 (USGS daily
    discharge at Vicksburg) and S7 (the USGS Watershed Boundary Dataset)."""
    brief = valid_brief()
    brief["sources"] += [dict(FLOW), dict(BASINS)]
    brief["claims"] += [
        {"claim": "The Mississippi at Vicksburg carries the most water in spring.", "sources": ["S6"]},
        {"claim": "The lower Mississippi drains its own basin of about 1,800 square kilometres.", "sources": ["S7"]},
    ]
    return brief


def graphics_script() -> dict:
    """The sample Timed Script with chart and map Shots on S6 and S7: seg1.shot1 a map (S7),
    seg3.shot1 a chart (S6), seg5.shot2 a chart (S6) as the second of two Shots, and seg6.shot1 a
    map on S1, a paper with no dataset to fetch."""
    script = valid_script()
    segments = {segment["id"]: segment for segment in script["segments"]}
    segments["seg1"]["shots"][0]["source"] = "S7"
    segments["seg3"]["shots"][0]["source"] = "S6"
    segments["seg5"]["shots"][1] = {"kind": "chart", "source": "S6", "lines": [5, 6, 7],
                                    "direction": "Bar chart of the highest flow each year at Vicksburg."}
    return script


def graphics_spec() -> dict:
    """Claude's Graphics spec for P001: every chart and map Shot, built or skipped."""
    flow = {"provider": "usgs-daily", "site": "07289000", "parameter": "00060",
            "start": "2015-01-01", "end": "2024-12-31"}
    return {"graphics": [
        {"shot": "seg1.shot1", "title": "The lower Mississippi near Vicksburg",
         "map": {"basins": [{"huc": "08060100", "label": "Lower Mississippi-Natchez"}],
                 "context": [{"huc": "0806"}],
                 "points": [{"site": "07289000", "label": "Vicksburg gauge"}]}},
        {"shot": "seg3.shot1", "title": "Mississippi River flow at Vicksburg",
         "chart": {"type": "line", "data": dict(flow), "aggregate": "monthly-mean", "y_label": "River flow"}},
        {"shot": "seg5.shot2", "title": "The highest flow each year at Vicksburg",
         "chart": {"type": "bar", "data": dict(flow), "aggregate": "annual-max", "y_label": "Peak daily flow",
                   "highlight": {"from": "2019-01-01", "to": "2019-12-31", "label": "2019 flood"}}},
        {"shot": "seg6.shot1", "skip": "S1 is a paper; it names no dataset the pipeline can fetch."},
    ]}


def graphics_ready_p001(workspace, openalex, script: dict | None = None, brief: dict | None = None) -> None:
    """P001 with the graphics brief and script written, and Script Approval."""
    handle_sample_inbox(workspace)
    openalex.add(*brief_works())
    brief = brief or graphics_brief()
    log_dataset_fetches(brief)
    result = workspace.run("research", "write", "P001", write_file(workspace, "brief.json", json.dumps(brief)))
    assert result.exit_code == 0, result.err
    approve_style_guide(workspace)
    result = write_script(workspace, script or graphics_script())
    assert result.exit_code == 0, result.err
    assert workspace.run("approve-script", "P001").exit_code == 0


def log_dataset_fetches(brief: dict, code: str = "P001") -> None:
    """Log a fetch of each series the brief's agency datasets name, as `research dataset` logs one, so
    `research write` takes them without asking the fake web (tests/test_research_dataset.py fetches for real)."""
    paths = load_paths()
    for source in brief["sources"]:
        for request in datasets.datasets_named(source) if source["type"] == "agency-dataset" else []:
            name = "-".join(str(value) for value in request.values())
            full_text.log_copy(paths, code, {
                "url": f"https://example.gov/{name}", "data_file": str(paths.research_dir(code) / f"dataset-{name}.json"),
                "values": 0, "at": "2026-12-01T09:00:00-06:00", "dataset": {"provider": request["provider"], "request": request},
            })


def build(workspace, spec: dict | None = None, code: str = "P001"):
    return workspace.run("graphics", "build", code, write_file(workspace, "graphics.json", json.dumps(spec or graphics_spec())))


def graphics_record(workspace, code: str = "P001") -> dict:
    return json.loads((workspace.content / "productions" / code / "graphics.json").read_text(encoding="utf-8"))


def graphics_folder(workspace, code: str = "P001") -> Path:
    return workspace.media / "productions" / code / "graphics"


def graphics_section(workspace, code: str = "P001") -> str:
    return sections(doc_of(workspace, code))["Graphics"]


def asset(workspace, shot: str, layout: str) -> dict:
    record = graphics_record(workspace)
    found = next(item for item in record["shots"] if item["id"] == shot)
    return json.loads(Path(found["layouts"][layout]["asset"]).read_text(encoding="utf-8"))


class FakeStills:
    """Remotion's still renderer: keeps each batch of stills it is asked for and writes a stand-in
    PNG for every one."""

    def __init__(self):
        self.batches: list[list[dict]] = []
        self.fail_with: Exception | None = None

    @property
    def stills(self) -> list[dict]:
        return [still for batch in self.batches for still in batch]

    def render_stills(self, paths, *, jobs: Path) -> dict:
        batch = json.loads(Path(jobs).read_text(encoding="utf-8"))
        self.batches.append(batch)
        if self.fail_with is not None:
            raise self.fail_with
        for still in batch:
            Path(still["out"]).write_bytes(b"\x89PNG fake still")
        return {"stills": len(batch), "peak_memory_gb": 1.1}
