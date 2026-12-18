"""The Graphics stage: `graphics plan P###` lists the chart and map Shots to build, and
`graphics build P### <spec>` builds each from a dataset named in the Research Brief, in 16:9
and 9:16, right after Script Approval.

The data services are faked behind the fake web (tests/fake_data.py); Remotion's still
renderer is faked at its door (tests/graphics_samples.py).
"""

import json
import re
from datetime import date
from pathlib import Path

import pytest
from fake_data import COOPS, USGS
from graphics_samples import (
    FLOW,
    asset,
    build,
    graphics_brief,
    graphics_folder,
    graphics_ready_p001,
    graphics_record,
    graphics_script,
    graphics_section,
    graphics_spec,
)
from samples import handle_sample_inbox
from script_samples import approve_style_guide, researched_p001, valid_script, write_file, write_script

from media_pipeline import graphics

SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920)}
FLOW_DATA = {"provider": "usgs-daily", "site": "07289000", "parameter": "00060", "start": "2015-01-01",
             "end": "2024-12-31"}


def one_chart_script() -> dict:
    """The graphics script with seg3's chart (S6) as its only chart or map Shot."""
    script = graphics_script()
    for segment in script["segments"]:
        for shot in segment["shots"]:
            if shot["kind"] in ("chart", "map") and segment["id"] != "seg3":
                shot["kind"] = "diagram"
    return script


def flow_chart(**chart) -> dict:
    return {"shot": "seg3.shot1", "title": "Mississippi River flow at Vicksburg",
            "chart": {"type": "line", "data": dict(FLOW_DATA), "aggregate": "monthly-mean", "y_label": "River flow",
                      **chart}}


def inside(box: dict, x: float, y: float) -> bool:
    return box["x"] - 0.5 <= x <= box["x"] + box["w"] + 0.5 and box["y"] - 0.5 <= y <= box["y"] + box["h"] + 0.5


def text_of(text: dict) -> str:
    return " ".join(text["lines"])


def x_of_year(drawn: dict, year: int) -> float:
    """Where 1 January of `year` falls, read off the chart's labelled year ticks."""
    (a, xa), (b, xb) = [(int(tick["label"]), tick["x"]) for tick in drawn["x_ticks"][:2]]
    return xa + (year - a) * (xb - xa) / (b - a)


def test_plan_lists_every_chart_and_map_shot_with_its_source(workspace, openalex):
    graphics_ready_p001(workspace, openalex)

    plan = workspace.run("graphics", "plan", "P001").json()

    shots = {shot["id"]: shot for shot in plan["shots"]}
    assert list(shots) == ["seg1.shot1", "seg3.shot1", "seg5.shot2", "seg6.shot1"]
    assert shots["seg3.shot1"]["kind"] == "chart"
    assert shots["seg3.shot1"]["direction"] == "Animated chart of channel lines moving outward, 1930 to 2020."
    assert shots["seg3.shot1"]["source"]["id"] == "S6"
    assert shots["seg3.shot1"]["source"]["type"] == "agency-dataset"
    assert shots["seg3.shot1"]["source"]["link"] == "https://waterdata.usgs.gov/monitoring-location/USGS-07289000/"
    assert shots["seg3.shot1"]["estimated_seconds"] > 0
    assert shots["seg6.shot1"]["source"]["type"] == "paper"
    assert {"usgs-daily", "usgs-wbd", "usgs-site", "noaa-coops", "ncei-cag", "nasa-power"} <= set(plan["providers"])


def test_basins_are_found_by_name_or_by_a_monitoring_location_in_them(workspace, data_services):
    by_name = workspace.run("graphics", "basins", "--name", "natchez").json()
    by_site = workspace.run("graphics", "basins", "--site", "07289000").json()

    assert by_name["basins"] == [{"huc": "08060100", "name": "Lower Mississippi-Natchez", "digits": 8,
                                  "area_km2": 1793.03}]
    assert by_site["site"]["huc"] == "08060100"
    assert by_site["site"]["within"] == ["08", "0806", "080601"]  # the larger units around it, for context


def test_graphics_wait_for_script_approval(workspace, openalex):
    researched_p001(workspace, openalex)
    approve_style_guide(workspace)
    assert write_script(workspace, valid_script()).exit_code == 0

    for result in (workspace.run("graphics", "plan", "P001"), build(workspace)):
        assert result.exit_code == 1
        assert "Script Approval" in result.err


# Charts: built from the Source's dataset, in both layouts, showing the Source.


def test_a_line_chart_is_drawn_from_its_sources_dataset_natively_in_16_9_and_9_16(
    workspace, openalex, data_services, still_tools
):
    graphics_ready_p001(workspace, openalex, one_chart_script())

    out = build(workspace, {"graphics": [flow_chart()]}).json()

    [asked] = data_services.requests_to(USGS)
    assert asked.params["monitoring_location_id"] == "USGS-07289000"
    assert (asked.params["parameter_code"], asked.params["time"]) == ("00060", "2015-01-01/2024-12-31")
    assert out["built"] == ["seg3.shot1"]
    [shot] = graphics_record(workspace)["shots"]
    assert (shot["id"], shot["kind"], shot["source"]) == ("seg3.shot1", "chart", "S6")
    for layout, size in SIZES.items():
        drawn = asset(workspace, "seg3.shot1", layout)
        assert (drawn["width"], drawn["height"]) == size
        assert drawn["chart"] == "line"
        assert len(drawn["line"]) == 120  # ten years of monthly means
        assert all(inside(drawn["plot"], x, y) for x, y in drawn["line"])
        top = min(drawn["line"], key=lambda point: point[1])
        assert x_of_year(drawn, 2019) <= top[0] < x_of_year(drawn, 2020)  # the 2019 flood peaks highest
        zero = next(tick for tick in drawn["y_ticks"] if tick["label"] == "0")
        assert zero["y"] == pytest.approx(drawn["plot"]["y"] + drawn["plot"]["h"])  # flows are drawn from zero
        assert text_of(drawn["title"]) == "Mississippi River flow at Vicksburg"
        assert text_of(drawn["unit"]) == "River flow (ft³/s)"


def test_every_graphic_shows_its_source_and_when_its_data_was_retrieved(workspace, openalex, data_services, still_tools):
    graphics_ready_p001(workspace, openalex, one_chart_script())

    out = build(workspace, {"graphics": [flow_chart()]}).json()

    assert out["notes"] == []
    for layout in SIZES:
        credit = text_of(asset(workspace, "seg3.shot1", layout)["credit"])
        assert credit.startswith(f"Source: {FLOW['citation']}")
        assert re.search(r"Data retrieved \d{4}-\d{2}-\d{2}\.", credit)
    [shot] = graphics_record(workspace)["shots"]
    [fetched] = shot["data"]
    assert fetched["provider"] == "usgs-daily" and fetched["url"].startswith("https://api.waterdata.usgs.gov/")
    assert (fetched["first"], fetched["last"], fetched["values"]) == ("2015-01-01", "2024-12-31", 3653)
    assert Path(fetched["raw"][0]).is_file()  # the response it was drawn from is kept beside it
    assert Path(fetched["raw"][0]).is_relative_to(graphics_folder(workspace))


@pytest.mark.parametrize("citation, dated", [
    (FLOW["citation"].removesuffix(".") + " (data retrieved 2026-12-02).", "data retrieved 2026-12-02"),
    (FLOW["citation"] + " Accessed 2 December 2026.", "Accessed 2 December 2026"),
    (FLOW["citation"].removesuffix(".") + ", retrieved 2026-12-02.", "retrieved 2026-12-02"),
])
def test_the_source_line_shows_one_retrieval_date_the_day_the_data_was_fetched(
    workspace, openalex, data_services, still_tools, citation, dated
):
    brief = graphics_brief()
    brief["sources"][5]["citation"] = citation  # S6 carries its own, older date
    graphics_ready_p001(workspace, openalex, one_chart_script(), brief)

    out = build(workspace, {"graphics": [flow_chart()]}).json()

    for layout in SIZES:
        credit = text_of(asset(workspace, "seg3.shot1", layout)["credit"])
        assert re.fullmatch(rf"Source: {re.escape(FLOW['citation'])} Data retrieved \d{{4}}-\d{{2}}-\d{{2}}\.", credit)
    [note] = out["notes"]
    assert "S6" in note and dated in note
    assert note in graphics_section(workspace)


def test_provisional_data_is_labelled_on_the_graphic(workspace, openalex, data_services, still_tools):
    data_services.provisional_from = date(2024, 10, 1)
    graphics_ready_p001(workspace, openalex, one_chart_script())

    build(workspace, {"graphics": [flow_chart()]}).json()

    assert "provisional" in text_of(asset(workspace, "seg3.shot1", "16:9")["credit"])


def test_a_long_record_is_fetched_page_by_page(workspace, openalex, data_services, still_tools):
    data_services.page_size = 1000
    graphics_ready_p001(workspace, openalex, one_chart_script())

    build(workspace, {"graphics": [flow_chart(aggregate="none")]}).json()

    assert len(data_services.requests_to(USGS)) == 4
    [fetched] = graphics_record(workspace)["shots"][0]["data"]
    assert fetched["values"] == 3653 and len(fetched["raw"]) == 4
    drawn = asset(workspace, "seg3.shot1", "9:16")
    assert len(drawn["line"]) <= 2 * (drawn["plot"]["w"] + 1)  # thinned to two points a pixel column


def test_each_layout_gets_a_still_for_the_creator_listed_in_the_doc(workspace, openalex, data_services, still_tools):
    graphics_ready_p001(workspace, openalex, one_chart_script())

    build(workspace, {"graphics": [flow_chart()]}).json()

    assert [still["composition"] for still in still_tools.stills] == ["Graphic", "GraphicVertical"]
    assert still_tools.stills[0]["props"]["style"]["style"] == "Plain"  # no brand chosen yet
    assert still_tools.stills[1]["props"]["graphic"] == asset(workspace, "seg3.shot1", "9:16")
    [shot] = graphics_record(workspace)["shots"]
    for layout in SIZES:
        assert Path(shot["layouts"][layout]["still"]).is_file()
    section = graphics_section(workspace)
    assert "seg3.shot1" in section and "Mississippi River flow at Vicksburg" in section
    assert workspace.run("status", "P001").json()["graphics"]["built"] == 1


def test_a_bar_chart_summarises_the_data_and_highlights_a_span(workspace, openalex, data_services, still_tools):
    graphics_ready_p001(workspace, openalex)

    build(workspace).json()

    for layout in SIZES:
        drawn = asset(workspace, "seg5.shot2", layout)
        assert drawn["chart"] == "bar" and len(drawn["bars"]) == 10  # the highest flow of each year, 2015-2024
        tallest = min(drawn["bars"], key=lambda bar: bar["y"])
        assert [bar["highlight"] for bar in drawn["bars"]] == [bar is tallest for bar in drawn["bars"]]  # 2019
        assert text_of(drawn["highlight"]["label"]) == "2019 flood"
        assert all(inside(drawn["plot"], bar["x"], bar["y"]) for bar in drawn["bars"])
        middles = {round(bar["x"] + bar["w"] / 2): str(year) for bar, year in zip(drawn["bars"], range(2015, 2025))}
        assert drawn["x_ticks"][0]["label"] == "2015"
        assert all(middles[round(tick["x"])] == tick["label"] for tick in drawn["x_ticks"])  # labelled under the bar


@pytest.mark.parametrize("data, link, expected", [
    ({"provider": "noaa-coops", "station": "8518750", "start": "2000", "end": "2019"},
     "https://tidesandcurrents.noaa.gov/sltrends/sltrends_station.shtml?id=8518750",
     {"first": "2000-01", "last": "2019-12", "values": 240, "unit": "m"}),
    ({"provider": "ncei-cag", "start": "1900", "end": "2025"},
     "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/global/time-series",
     {"first": "1900", "last": "2025", "values": 126, "unit": "°C"}),
    ({"provider": "nasa-power", "latitude": 35.2, "longitude": -97.4, "parameter": "PRECTOTCORR",
      "start": "2020-01-01", "end": "2021-12-31"},
     "https://power.larc.nasa.gov/data-access-viewer/",
     {"first": "2020-01-01", "last": "2021-12-31", "values": 707, "unit": "mm/day"}),  # 24 missing days left out
])
def test_charts_can_be_drawn_from_noaa_and_nasa_datasets(workspace, openalex, data_services, still_tools, data,
                                                         link, expected):
    brief = graphics_brief()
    brief["sources"][5]["link"] = link  # S6 is now that agency's dataset
    graphics_ready_p001(workspace, openalex, one_chart_script(), brief)
    aggregate = "none" if data["provider"] == "ncei-cag" else "annual-mean"

    build(workspace, {"graphics": [flow_chart(data=data, aggregate=aggregate)]}).json()

    [fetched] = graphics_record(workspace)["shots"][0]["data"]
    assert {key: fetched[key] for key in expected} == expected
    assert asset(workspace, "seg3.shot1", "16:9")["line"]


# Gaps: a line never runs straight across years with no data.


BATTERY = {"provider": "noaa-coops", "station": "8518750", "start": "1990", "end": "2019"}
BATTERY_GAPS = {"1995", *map(str, range(2000, 2008)), *(f"2012-{month:02d}" for month in range(1, 6))}


def battery_with_gaps(workspace, openalex, data_services) -> None:
    """P001 whose S6 is The Battery's tide-gauge record, which has no 1995, no 2000 to 2007, and
    only 7 months of 2012 (too few for an annual mean)."""
    battery_says(workspace, openalex, data_services)


def runs(drawn: dict) -> list[list[list[float]]]:
    """The line's runs: it lifts at every index in `breaks`."""
    cuts = [0, *drawn["breaks"], len(drawn["line"])]
    return [drawn["line"][a:b] for a, b in zip(cuts, cuts[1:])]


def test_a_line_breaks_wherever_years_are_missing_or_left_out(workspace, openalex, data_services, still_tools):
    battery_with_gaps(workspace, openalex, data_services)

    build(workspace, {"graphics": [flow_chart(data=dict(BATTERY), aggregate="annual-mean")]}).json()

    for layout in SIZES:
        drawn = asset(workspace, "seg3.shot1", layout)
        # 1990-94, 1996-99, 2008-11, 2013-19: no data in 1995 or 2000-07, and too few months of 2012
        assert [len(run) for run in runs(drawn)] == [5, 4, 4, 7]
        for run, year in zip(runs(drawn), (1990, 1996, 2008, 2013)):
            assert x_of_year(drawn, year) <= run[0][0] < x_of_year(drawn, year + 1)


@pytest.mark.parametrize("chart", ["line", "bar"])
def test_a_gap_of_more_than_5_years_gets_a_faint_no_data_label_in_both_layouts(
    workspace, openalex, data_services, still_tools, chart
):
    battery_with_gaps(workspace, openalex, data_services)

    build(workspace, {"graphics": [flow_chart(type=chart, data=dict(BATTERY), aggregate="annual-mean")]}).json()

    years = [year for year in range(1990, 2020) if year not in (1995, *range(2000, 2008), 2012)]
    for layout in SIZES:
        drawn = asset(workspace, "seg3.shot1", layout)
        plot = drawn["plot"]
        [gap] = drawn["no_data"]  # 1995 and 2012 are one year each and need none
        assert (gap["from"], gap["to"]) == ("2000", "2007")
        assert gap["x"] == pytest.approx(plot["x"] + plot["w"] * 10 / 30, abs=1)  # the axis runs 1990 to 2020
        assert gap["x"] + gap["w"] == pytest.approx(plot["x"] + plot["w"] * 18 / 30, abs=1)
        assert not [x for x, _ in drawn["line"] if gap["x"] < x < gap["x"] + gap["w"]]
        assert all(bar["x"] + bar["w"] <= gap["x"] or bar["x"] >= gap["x"] + gap["w"] for bar in drawn["bars"])
        for bar, year in zip(drawn["bars"], years, strict=chart == "bar"):  # each bar in its own year
            assert bar["x"] + bar["w"] / 2 == pytest.approx(plot["x"] + plot["w"] * (year - 1990 + 0.5) / 30, abs=1)
        label = gap["label"]
        assert (text_of(label), label["role"]) == ("no data", "muted")
        box = text_box(label)
        assert box["x"] + box["w"] / 2 == pytest.approx(gap["x"] + gap["w"] / 2, abs=1)
        assert inside(plot, box["x"], box["y"]) and inside(plot, box["x"] + box["w"], box["y"] + box["h"])
        assert not [(x, y) for x, y in drawn["line"] if inside(box, x, y)]
        assert not [bar for bar in drawn["bars"] if overlaps(bar, box)]


# Coverage: what each chart's data holds, so claims about the dataset can be checked against it.


BATTERY_COVERAGE = {
    "step": "month", "first": "1990-01", "last": "2019-12", "values": 247,  # 360 months, 113 with no value
    "missing": [{"from": "1995-01", "to": "1995-12", "periods": 12}, {"from": "2000-01", "to": "2007-12", "periods": 96},
                {"from": "2012-01", "to": "2012-05", "periods": 5}],
    "dropped": [{"period": "2012", "values": 7, "of": 12}],  # under 80% of its months, so the annual mean leaves it out
}


def test_build_reports_each_charts_first_and_last_period_and_every_missing_or_dropped_one(
    workspace, openalex, data_services, still_tools
):
    battery_with_gaps(workspace, openalex, data_services)

    out = build(workspace, {"graphics": [flow_chart(data=dict(BATTERY), aggregate="annual-mean")]}).json()

    assert out["report"]["seg3.shot1"]["coverage"] == BATTERY_COVERAGE
    [shot] = graphics_record(workspace)["shots"]
    assert shot["coverage"] == BATTERY_COVERAGE
    row = next(line for line in graphics_section(workspace).splitlines() if line.startswith("| seg3.shot1 "))
    assert "1990-01 to 2019-12" in row
    assert "no data: 1995, 2000 to 2007, 2012-01 to 2012-05" in row
    assert "left out (under 80%): 2012 (7 of 12 months)" in row


def battery_says(workspace, openalex, data_services, *lines: str, finding: str | None = None) -> None:
    """`battery_with_gaps`, with seg3's chart (S6, The Battery) spoken over `lines` in place of its first ones."""
    data_services.coops_missing = set(BATTERY_GAPS)
    brief = graphics_brief()
    brief["sources"][5].update(
        citation="NOAA Tides and Currents (2026). Sea level trends at The Battery, NY (station 8518750).",
        link="https://tidesandcurrents.noaa.gov/sltrends/sltrends_station.shtml?id=8518750",
        finding=finding or brief["sources"][5]["finding"],
    )
    script = one_chart_script()
    seg3 = next(segment for segment in script["segments"] if segment["id"] == "seg3")
    for n, text in enumerate(lines):
        seg3["lines"][n] = {"text": text, "factual": True, "sources": ["S6"]}
    graphics_ready_p001(workspace, openalex, script, brief)


def test_a_line_saying_every_month_since_is_flagged_when_the_data_has_a_long_gap(
    workspace, openalex, data_services, still_tools
):
    every_month = "At The Battery, a tide gauge has measured the water every month since 1990."
    battery_says(workspace, openalex, data_services, every_month, "The gauge has run continuously since 1985.",
                 finding="The Battery's tide gauge has measured sea level every month since 1990.")
    script_before = (workspace.content / "productions" / "P001" / "timed-script.json").read_bytes()

    out = build(workspace, {"graphics": [flow_chart(data=dict(BATTERY), aggregate="annual-mean")]}).json()

    flags = out["report"]["seg3.shot1"]["checks"]["coverage"]
    assert [(flag["where"], flag["says"]) for flag in flags] == [
        ("Segment 3, line 1", "every month"),
        ("Segment 3, line 2", "continuously"),
        ("Segment 3, line 2", "since 1985"),
        ("S6's finding", "every month"),
    ]
    assert flags[0]["text"] == every_month
    assert flags[0]["data"] == "The data has no value for 1995, 2000 to 2007, 2012-01 to 2012-05."
    assert flags[2]["data"] == "The data starts in 1990-01."
    assert graphics_record(workspace)["shots"][0]["checks"]["coverage"] == flags
    section = graphics_section(workspace)
    assert ('seg3.shot1, Segment 3, line 1, says "every month", but the data has no value for 1995, 2000 to 2007, '
            "2012-01 to 2012-05.") in section
    assert (workspace.content / "productions" / "P001" / "timed-script.json").read_bytes() == script_before


def test_a_quoted_change_is_checked_against_the_same_data_the_chart_plots_within_its_rounding(
    workspace, openalex, data_services, still_tools
):
    # The fake's annual means rise 2 mm a year: 0.049 m on average over 1990-94, 0.099 m over 2015-19.
    battery_says(workspace, openalex, data_services,
                 "The water at The Battery now stands about 5 centimeters, or 2 inches, higher than in the early 1990s.",
                 "That is about 9 centimeters higher than in 1990.")

    out = build(workspace, {"graphics": [flow_chart(data=dict(BATTERY), aggregate="annual-mean")]}).json()

    report = out["report"]["seg3.shot1"]
    assert report["summary"] == {
        "unit": "m", "step": "year", "values": 20,
        "low": {"at": "1990", "value": 0.045}, "high": {"at": "2019", "value": 0.103},
        "spans": [{"from": "1990", "to": "1994", "mean": 0.049, "values": 5},
                  {"from": "2015", "to": "2019", "mean": 0.099, "values": 5}],
        "change": 0.05, "trend_per_decade": 0.02,
    }
    numbers = [(n["where"], n["says"], n["kind"], n["data"], n["matches"]) for n in report["checks"]["numbers"]]
    assert numbers == [
        ("Segment 3, line 1", "5 centimeters", "change", 0.05, True),  # 5 ± 0.5 cm
        ("Segment 3, line 1", "2 inches", "change", 0.05, True),  # 5.1 ± 1.3 cm
        ("Segment 3, line 2", "9 centimeters", "change", 0.05, False),
    ]
    assert report["checks"]["numbers"][1]["value"] == pytest.approx(0.0508)
    section = graphics_section(workspace)
    assert ("seg3.shot1, Segment 3, line 2, quotes 9 centimeters (0.09 m), but the data gives 0.05 m, the change "
            "from the 1990 to 1994 mean to the 2015 to 2019 mean: more than its rounding (± 0.005 m).") in section
    assert "5 centimeters" not in section


# Probe: research checks a dataset's finding against its data before the script is written.


def files_under(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def probe_spec(**extra) -> dict:
    return {"data": dict(BATTERY), "aggregate": "annual-mean", **extra}


def test_probe_prints_a_datasets_coverage_and_summary_values_without_stills_or_writing_anything(
    workspace, data_services, still_tools
):
    data_services.coops_missing = set(BATTERY_GAPS)
    handle_sample_inbox(workspace)  # P001 has no Research Brief yet
    finding = ("The Battery's tide gauge has measured sea level every month since 1990, and it now stands about "
               "4 centimeters higher than in the early 1990s.")
    spec = write_file(workspace, "probe.json", json.dumps(probe_spec(
        compare=[{"from": "1990", "to": "1994"}, {"from": "2010", "to": "2014"}], check=[finding])))
    before = files_under(workspace.root)

    out = workspace.run("graphics", "probe", "P001", spec).json()

    assert (out["code"], out["provider"], out["dataset"], out["aggregate"]) == ("P001", "noaa-coops", "station 8518750",
                                                                                "annual-mean")
    assert out["url"].startswith("https://api.tidesandcurrents.noaa.gov/") and out["retrieved"]
    assert out["coverage"] == BATTERY_COVERAGE
    assert out["summary"]["spans"] == [{"from": "1990", "to": "1994", "mean": 0.049, "values": 5},
                                       {"from": "2010", "to": "2014", "mean": 0.089, "values": 4}]  # 2012 left out
    assert out["summary"]["change"] == 0.04
    [flag] = out["checks"]["coverage"]
    assert (flag["where"], flag["says"]) == ("text 1", "every month")
    [number] = out["checks"]["numbers"]
    assert (number["says"], number["kind"], number["data"], number["matches"]) == ("4 centimeters", "change", 0.04, True)
    assert len(data_services.requests_to(COOPS)) == 1
    assert still_tools.stills == []
    assert files_under(workspace.root) == before


def test_research_code_can_call_probe_directly(data_services):
    data_services.coops_missing = set(BATTERY_GAPS)

    found = graphics.probe(probe_spec())

    assert found["coverage"] == BATTERY_COVERAGE
    assert found["summary"]["spans"][0] == {"from": "1990", "to": "1994", "mean": 0.049, "values": 5}  # first 5 years
    assert found["checks"] == {"coverage": [], "numbers": []}


@pytest.mark.parametrize("sentence, matches", [
    ("The water now stands about 5 centimeters higher than in the early 1990s.", True),
    ("The water now stands about 5 centimeters lower than in the early 1990s.", False),
    ("Since the early 1990s the water fell about 5 centimeters.", False),
    ("The water rises about 2 millimeters a year.", True),
    ("The water drops about 2 millimeters a year.", False),
], ids=["rose-says-higher", "rose-says-lower", "rose-says-fell", "rising-trend-says-rises", "rising-trend-says-drops"])
def test_a_quoted_change_in_the_wrong_direction_does_not_match(data_services, sentence, matches):
    data_services.coops_missing = set(BATTERY_GAPS)  # the fake's annual means rise 2 mm a year

    [number] = graphics.probe(probe_spec(check=[sentence]))["checks"]["numbers"]

    assert number["matches"] is matches


@pytest.mark.parametrize("status", [500, 404], ids=["service-down", "nothing-there"])
def test_a_failed_fetch_says_which_service_failed_without_echoing_the_request_url(data_services, web, status):
    from fake_web import json_response

    from media_pipeline import datasets
    from media_pipeline.errors import PipelineError

    web.route(COOPS, "/api/prod/datagetter", lambda sent: json_response({"error": "no"}, status=status))

    with pytest.raises(PipelineError) as refused:
        datasets.fetch_series(dict(BATTERY))

    message = str(refused.value)
    assert "NOAA CO-OPS" in message and str(status) in message
    assert "http" not in message and "8518750" not in message  # neither the URL nor its query


def test_a_probe_spec_with_problems_is_refused_whole_before_anything_is_fetched(workspace, data_services):
    handle_sample_inbox(workspace)
    spec = probe_spec(aggregate="monthly-mean", compare=[{"from": "1990", "to": "1994"}], check="every month",
                      title="The Battery")
    spec["data"]["station"] = "851875"

    result = workspace.run("graphics", "probe", "P001", write_file(workspace, "probe.json", json.dumps(spec)))

    assert result.exit_code == 1
    assert result.err.rstrip().endswith("Nothing fetched.")
    for expected in ("unknown field 'title'", "station '851875'", "aggregate must be one of", "'compare'", "'check'"):
        assert expected in result.err
    assert data_services.requests_to(COOPS) == []
    assert workspace.run("graphics", "probe", "P009", write_file(workspace, "ok.json", json.dumps(probe_spec()))).exit_code == 1


KEEP_CLEAR_9X16 = [  # what a phone puts over a Short (brand captions' keep_clear), and the captions' band
    {"x": 0.0, "y": 0.0, "w": 1.0, "h": 0.10}, {"x": 0.86, "y": 0.40, "w": 0.14, "h": 0.45},
    {"x": 0.0, "y": 0.80, "w": 1.0, "h": 0.20}, {"x": 0.0, "y": 0.60, "w": 1.0, "h": 0.12},
]


def text_box(text: dict) -> dict:
    width = max(len(line) for line in text["lines"]) * text["size"] * (0.62 if text["font"] == "label" else 0.56)
    left = {"left": text["x"], "center": text["x"] - width / 2, "right": text["x"] - width}[text["align"]]
    return {"x": left, "y": text["y"], "w": width, "h": text["size"] * text["line_height"] * len(text["lines"])}


def overlaps(a: dict, b: dict) -> bool:
    return a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]


def test_9_16_graphics_keep_clear_of_what_a_phone_and_the_captions_put_over_a_short(
    workspace, openalex, data_services, still_tools
):
    graphics_ready_p001(workspace, openalex)

    build(workspace).json()

    for shot in ("seg1.shot1", "seg3.shot1", "seg5.shot2"):
        drawn = asset(workspace, shot, "9:16")
        zones = [{key: value * (1080 if key in "xw" else 1920) for key, value in zone.items()}
                 for zone in KEEP_CLEAR_9X16]
        boxes = [text_box(drawn[key]) for key in ("title", "credit", "unit") if key in drawn]
        boxes += [drawn.get("plot") or drawn["frame"]]
        boxes += [text_box({"lines": [tick["label"]], "x": tick["x"], "y": drawn["plot"]["y"] + drawn["plot"]["h"],
                            "size": drawn["tick_size"], "line_height": 1.75, "font": "label", "align": "center"})
                  for tick in drawn.get("x_ticks", [])]
        boxes += [text_box(part["label"]) for part in drawn.get("basins", []) + drawn.get("points", [])]
        assert not [(box, zone) for box in boxes for zone in zones if overlaps(box, zone)], shot


# Maps: basins outlined by their watershed boundaries, fitted to them, never a box.


def test_a_map_outlines_its_basin_by_its_watershed_boundary_fitted_to_the_basin(
    workspace, openalex, data_services, still_tools
):
    graphics_ready_p001(workspace, openalex)

    build(workspace).json()

    asked = [sent.params["where"] for sent in data_services.requests_to("hydro.nationalmap.gov")]
    assert asked == ["huc8='08060100'", "huc4='0806'"]
    for layout in SIZES:
        drawn = asset(workspace, "seg1.shot1", layout)
        assert (drawn["type"], drawn["width"], drawn["height"]) == ("map", *SIZES[layout])
        [basin] = drawn["basins"]
        corners = vertices(basin["d"])
        assert len(corners) >= 8  # the basin's own outline, not a rectangle
        [context] = drawn["context"]
        around = vertices(context["d"])
        assert len(around) >= 6
        assert all(inside(drawn["frame"], x, y) for x, y in corners + around)  # whole, never cut off by the frame
        xs, ys = [x for x, _ in corners + around], [y for _, y in corners + around]
        fill = max((max(xs) - min(xs)) / drawn["frame"]["w"], (max(ys) - min(ys)) / drawn["frame"]["h"])
        assert fill == pytest.approx(0.84, abs=0.02)  # fitted to what it shows, with a margin
        label = basin["label"]
        assert text_of(label) == "Lower Mississippi-Natchez"
        top, bottom = label["y"], label["y"] + label["size"] * label["line_height"] * len(label["lines"])
        clear = {"left": label["x"] >= max(x for x, _ in corners), "right": label["x"] <= min(x for x, _ in corners),
                 "center": bottom <= min(y for _, y in corners) or top >= max(y for _, y in corners)}
        assert clear[label["align"]]  # its name sits beside the outline, not on it
        [gauge] = drawn["points"]
        assert inside(drawn["frame"], gauge["x"], gauge["y"]) and text_of(gauge["label"]) == "Vicksburg gauge"
        assert text_of(drawn["scale"]["label"]).endswith("km")
        assert text_of(drawn["credit"]).startswith("Source: U.S. Geological Survey (2025). Watershed Boundary Dataset")


def test_a_shot_whose_source_has_no_dataset_is_skipped_and_flagged_for_release_approval(
    workspace, openalex, data_services, still_tools
):
    graphics_ready_p001(workspace, openalex)

    out = build(workspace).json()

    assert out["built"] == ["seg1.shot1", "seg3.shot1", "seg5.shot2"]
    assert out["skipped"] == ["seg6.shot1"]
    [skipped] = graphics_record(workspace)["skipped"]
    assert skipped == {"id": "seg6.shot1", "kind": "map", "source": "S1", "flag": "Release Approval",
                       "reason": "S1 is a paper; it names no dataset the pipeline can fetch."}
    section = graphics_section(workspace)
    assert "Release Approval" in section and "seg6.shot1" in section


# A spec is checked whole; nothing is fetched or written until it passes.


def test_a_spec_with_problems_is_refused_whole_before_anything_is_fetched(workspace, openalex, data_services, still_tools):
    graphics_ready_p001(workspace, openalex)
    spec = graphics_spec_without("seg5.shot2")
    items = {item["shot"]: item for item in spec["graphics"]}
    items["seg6.shot1"].update(title="A world map", map={"basins": [{"huc": "08"}]})
    del items["seg6.shot1"]["skip"]
    items["seg3.shot1"]["chart"]["data"] = {"provider": "noaa-coops", "station": "8518750", "start": "2000",
                                            "end": "2019"}
    items["seg1.shot1"]["map"]["basins"][0]["huc"] = "0806010"
    spec["graphics"].append({"shot": "seg4.shot1", "skip": "Stock footage."})

    result = build(workspace, spec)

    assert result.exit_code == 1
    for problem in ("seg5.shot2 (chart) has no entry", "seg6.shot1: its Source S1 is a paper",
                    "seg3.shot1: noaa-coops serves NOAA data", "huc '0806010'", "shot 'seg4.shot1' is not a chart or map"):
        assert problem in result.err
    assert [sent for sent in data_services.web.sent if sent.host != "api.openalex.org"] == []
    assert not (workspace.content / "productions" / "P001" / "graphics.json").exists()
    assert not graphics_folder(workspace).exists() and still_tools.stills == []


def other_gauge_than_the_source_names(brief, spec):
    """S6 names the Vicksburg gauge (07289000); the chart asks for Baton Rouge's (07374000)."""
    for item in spec["graphics"]:
        if "chart" in item:
            item["chart"]["data"]["site"] = "07374000"


def other_tide_station_than_the_source_names(brief, spec):
    """S6 is The Battery's tide-gauge record (8518750); the chart asks for Boston's (8443970)."""
    brief["sources"][5].update(
        citation="NOAA Tides and Currents (2026). Sea level trends at The Battery, NY (station 8518750).",
        link="https://tidesandcurrents.noaa.gov/sltrends/sltrends_station.shtml?id=8518750",
    )
    for item in spec["graphics"]:
        if "chart" in item:
            item["chart"]["data"] = {"provider": "noaa-coops", "station": "8443970", "start": "2000", "end": "2019"}


def other_noaa_dataset_than_the_source_names(brief, spec):
    """S6 is NOAA's tide-gauge record at The Battery; the chart asks for global temperatures."""
    brief["sources"][5].update(
        citation="NOAA Tides and Currents (2026). Sea level trends at The Battery, NY (station 8518750).",
        link="https://tidesandcurrents.noaa.gov/sltrends/sltrends_station.shtml?id=8518750",
    )
    for item in spec["graphics"]:
        if "chart" in item:
            item["chart"].update(data={"provider": "ncei-cag", "start": "1900", "end": "2025"}, aggregate="none")


def map_source_names_no_basin_or_gauge_it_draws(brief, spec):
    """S7 is a USGS dataset, but not the Watershed Boundary Dataset or any gauge on the map."""
    brief["sources"][6].update(
        citation="U.S. Geological Survey (2024). Estimated use of water in the United States.",
        link="https://www.usgs.gov/mission-areas/water-resources/science/water-use-united-states",
    )


@pytest.mark.parametrize("change, expected", [
    (other_gauge_than_the_source_names, ["seg3.shot1", "S6", "site 07374000"]),
    (other_tide_station_than_the_source_names, ["seg3.shot1", "S6", "station 8443970"]),
    (other_noaa_dataset_than_the_source_names, ["seg3.shot1", "S6", "Climate at a Glance"]),
    (map_source_names_no_basin_or_gauge_it_draws, ["seg1.shot1", "S7", "Watershed Boundary Dataset"]),
], ids=lambda value: getattr(value, "__name__", None))
def test_a_graphic_is_built_only_from_the_dataset_its_source_names_not_just_the_same_agency(
    workspace, openalex, data_services, still_tools, change, expected
):
    brief, spec = graphics_brief(), graphics_spec()
    change(brief, spec)
    graphics_ready_p001(workspace, openalex, brief=brief)

    result = build(workspace, spec)

    assert result.exit_code == 1
    for text in [*expected, "names"]:
        assert text in result.err
    assert [sent for sent in data_services.web.sent if sent.host != "api.openalex.org"] == []
    assert not (workspace.content / "productions" / "P001" / "graphics.json").exists()


def test_a_failed_fetch_writes_nothing_and_keeps_the_graphics_already_built(
    workspace, openalex, data_services, still_tools
):
    graphics_ready_p001(workspace, openalex)
    build(workspace).json()
    before = graphics_record(workspace)
    data_services.down = {"hydro.nationalmap.gov"}

    result = build(workspace)

    assert result.exit_code == 1
    assert "seg1.shot1" in result.err and "Nothing written" in result.err
    assert graphics_record(workspace) == before
    assert all(Path(part["asset"]).is_file() for shot in before["shots"] for part in shot["layouts"].values())


def test_graphics_can_be_built_again_and_replace_the_old_ones(workspace, openalex, data_services, still_tools):
    graphics_ready_p001(workspace, openalex)
    build(workspace).json()
    spec = graphics_spec()
    spec["graphics"][1]["title"] = "Ten years of the Mississippi at Vicksburg"

    build(workspace, spec).json()

    assert text_of(asset(workspace, "seg3.shot1", "16:9")["title"]) == "Ten years of the Mississippi at Vicksburg"
    assert sorted(p.name for p in graphics_folder(workspace).glob("*.json")) == sorted(
        f"{shot}.{tag}.json" for shot in ("seg1.shot1", "seg3.shot1", "seg5.shot2") for tag in ("16x9", "9x16")
    )


def vertices(d: str) -> list[tuple[float, float]]:
    numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", d)]
    return list(zip(numbers[::2], numbers[1::2]))


def graphics_spec_without(shot: str) -> dict:
    spec = graphics_spec()
    spec["graphics"] = [item for item in spec["graphics"] if item["shot"] != shot]
    return spec
