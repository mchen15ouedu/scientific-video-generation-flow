"""Graphics in the Master: `render master P###` lays each chart and map Shot's graphic over its
Segment for as long as the Shot's lines are spoken, timed to the Narration, in place of the
title card. And the lookup Shorts use to find a graphic Shot's 16:9 and 9:16 assets.

Remotion, ffmpeg and the data services are faked at their doors.
"""

import json
from pathlib import Path

import pytest
from fake_narration import Speech
from graphics_samples import asset, build, graphics_ready_p001, graphics_record
from master_samples import drop_music, master_record, master_section
from narration_samples import drop, read_everything

from media_pipeline import graphics, shorts
from media_pipeline.paths import load_paths


def narrated(workspace, openalex, narration_tools, speech: Speech | None = None) -> dict:
    """The graphics P001 with clean Narration from one reading of every line, and music."""
    graphics_ready_p001(workspace, openalex)
    drop(workspace, narration_tools, "P001-narration.m4a", read_everything(workspace, speech))
    result = workspace.run("narration", "process", "P001")
    assert result.exit_code == 0, result.err
    drop_music(workspace)
    return json.loads((workspace.content / "productions" / "P001" / "narration.json").read_text(encoding="utf-8"))


@pytest.fixture
def ready(workspace, openalex, narration_tools, render_tools, data_services, still_tools):
    narrated(workspace, openalex, narration_tools)
    build(workspace).json()


def shots_of(timeline: dict) -> dict[str, dict]:
    return {shot["id"]: {**shot, "segment": segment} for segment in timeline["segments"] for shot in segment["shots"]}


def line_start(segment: dict, line_id: str) -> float:
    return next(line["start"] for line in segment["lines"] if line["id"] == line_id)


def test_each_graphic_replaces_its_segments_title_card_in_both_layouts(workspace, ready, render_tools):
    workspace.run("render", "master", "P001").json()

    shots = shots_of(render_tools.timeline)
    for shot_id in ("seg1.shot1", "seg3.shot1", "seg5.shot2"):
        graphic = shots[shot_id]["graphic"]
        assert graphic["landscape"] == asset(workspace, shot_id, "16:9")
        assert graphic["portrait"] == asset(workspace, shot_id, "9:16")
    for shot_id in ("seg2.shot1", "seg4.shot1", "seg5.shot1", "seg6.shot1"):  # no graphic: the title card shows
        assert shots[shot_id]["graphic"] is None
    assert render_tools.timeline["graphic_style"]["style"] == "Plain"


def test_a_graphic_covers_its_shots_lines_on_the_narrations_real_timings(
    workspace, openalex, narration_tools, render_tools, data_services, still_tools
):
    narrated(workspace, openalex, narration_tools, Speech(word=0.37, gap=0.13))  # a slower reading than planned
    build(workspace).json()

    workspace.run("render", "master", "P001").json()

    shots = shots_of(render_tools.timeline)
    whole = shots["seg3.shot1"]  # a Segment's only Shot: from its cut to the next
    assert (whole["start"], whole["end"]) == (whole["segment"]["start"], whole["segment"]["end"])
    first, second = shots["seg5.shot1"], shots["seg5.shot2"]  # the chart takes over at its first line
    seg5 = second["segment"]
    assert first["start"] == seg5["start"]
    assert first["end"] == second["start"] == line_start(seg5, "seg5.l5")
    assert second["end"] == seg5["end"]


def test_the_last_shot_holds_until_the_sources_card(workspace, ready, render_tools):
    workspace.run("render", "master", "P001").json()

    last = render_tools.timeline["segments"][-1]
    assert last["shots"][-1]["end"] == render_tools.timeline["sources_card"]["start"] == last["end"]


def test_without_graphics_every_segment_keeps_its_title_card(
    workspace, openalex, narration_tools, render_tools, data_services, still_tools
):
    narrated(workspace, openalex, narration_tools)

    plan = workspace.run("render", "plan", "P001").json()
    workspace.run("render", "master", "P001").json()

    assert all(shot["graphic"] is None for shot in shots_of(render_tools.timeline).values())
    assert plan["graphics"] == {"built": False, "shots": [],
                                "title_cards": ["seg1.shot1", "seg3.shot1", "seg5.shot2", "seg6.shot1"]}


def test_the_plan_and_the_masters_record_say_which_shots_have_graphics(workspace, ready, render_tools):
    plan = workspace.run("render", "plan", "P001").json()
    workspace.run("render", "master", "P001").json()

    assert plan["graphics"] == {"built": True, "shots": ["seg1.shot1", "seg3.shot1", "seg5.shot2"],
                                "title_cards": ["seg6.shot1"]}
    assert master_record(workspace)["graphics"] == ["seg1.shot1", "seg3.shot1", "seg5.shot2"]
    assert "seg6.shot1" in master_section(workspace)


# Shorts (ticket 14): a graphic Shot shows its 9:16 graphic, never a crop of the Master's.


def test_a_short_shows_a_graphic_shots_9_16_graphic_in_place_of_a_title_card(workspace, ready, render_tools):
    workspace.run("render", "shorts", "P001").json()

    renders = {Path(render["out"]).stem: render for render in render_tools.renders}
    short3 = renders["short3"]["timeline"]  # seg5: an AI Shot (no 9:16 layout yet), then the chart seg5.shot2
    [_, ai, chart] = short3["visuals"]
    assert chart["shots"] == ["seg5.shot2"]
    assert chart["graphic"] == {"portrait": asset(workspace, "seg5.shot2", "9:16")}  # drawn natively, animated
    assert chart["asset"] == "shots/seg5.shot2.png"  # and its 9:16 still, shown whole if it can't be drawn
    assert "shots/seg5.shot2.png" in renders["short3"]["public"]
    assert short3["graphic_style"]["style"] == "Plain"
    assert (ai["shots"], ai["asset"], ai["graphic"]) == (["seg5.shot1"], None, None)  # a 9:16 title card
    short1 = renders["short1"]["timeline"]  # seg1's map, then seg2's diagram as a title card
    assert [(v["shots"], v["graphic"] is not None) for v in short1["visuals"][1:]] == [
        (["seg1.shot1"], True), (["seg2.shot1"], False)]
    shots = {shot["id"]: shot["layout"] for short in json.loads(
        (workspace.content / "productions" / "P001" / "shorts.json").read_text(encoding="utf-8"))["shorts"]
        for shot in short["shots"]}
    assert (shots["seg5.shot2"], shots["seg1.shot1"], shots["seg4.shot1"]) == ("9:16", "9:16", "title card")


def test_the_shorts_seam_hands_over_a_graphic_shots_9_16_still(workspace, ready):
    paths = load_paths()
    script = json.loads((workspace.content / "productions" / "P001" / "timed-script.json").read_text(encoding="utf-8"))
    shots = {shot["id"]: shot for segment in script["segments"] for shot in segment["shots"]}

    still = shorts.vertical_asset(paths, "P001", shots["seg3.shot1"])

    assert still == Path(graphics_record(workspace)["shots"][1]["layouts"]["9:16"]["still"]) and still.is_file()
    assert shorts.vertical_asset(paths, "P001", shots["seg6.shot1"]) is None  # skipped: a title card
    assert shorts.vertical_asset(paths, "P001", shots["seg4.shot1"]) is None  # stock footage: ticket 13


# The lookup Shorts use (ticket 14).


def test_a_graphic_shots_assets_are_found_by_shot_and_layout(workspace, ready):
    paths = load_paths()

    for layout in ("16:9", "9:16"):
        assert graphics.shot_asset(paths, "P001", "seg3.shot1", layout) == asset(workspace, "seg3.shot1", layout)
    assert graphics.shot_asset(paths, "P001", "seg6.shot1", "9:16") is None  # skipped: a title card instead
    assert graphics.shot_asset(paths, "P001", "seg4.shot1", "9:16") is None  # stock footage, not a graphic
    record = graphics_record(workspace)
    assert graphics.shot_assets(paths, "P001")["seg5.shot2"] == {
        "landscape": asset(workspace, "seg5.shot2", "16:9"), "portrait": asset(workspace, "seg5.shot2", "9:16")}
    assert len(record["shots"]) == 3


def test_the_lookup_finds_nothing_before_graphics_are_built(workspace, openalex):
    graphics_ready_p001(workspace, openalex)

    assert graphics.shot_asset(load_paths(), "P001", "seg3.shot1", "9:16") is None
    assert graphics.shot_assets(load_paths(), "P001") == {}
