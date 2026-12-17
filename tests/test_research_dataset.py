"""Datasets for Graphics: `research dataset P### <provider> ...` fetches a dataset the Graphics stage can
chart, prints a short summary of it and logs the fetch, and `research write` needs that logged fetch
behind an `agency-dataset` Source a provider serves.

The data services are faked behind the fake web (tests/fake_data.py).
"""

import json
from pathlib import Path

import pytest

from fake_data import COOPS
from research_samples import brief_works, valid_brief
from samples import doc_of, handle_sample_inbox, sections

# The fake tide gauge's monthly means have no value for 1995, 2000 to 2007 and five months of 2012.
BATTERY_GAPS = {"1995", *map(str, range(2000, 2008)), *(f"2012-{month:02d}" for month in range(1, 6))}


def research_log(workspace, code="P001") -> dict:
    return json.loads((workspace.media / "productions" / code / "research" / "fetched.json").read_text(encoding="utf-8"))


def test_a_dataset_fetch_prints_its_span_first_and_last_5_year_means_and_trend_and_is_logged(workspace, data_services):
    data_services.coops_missing = set(BATTERY_GAPS)
    handle_sample_inbox(workspace)

    out = workspace.run("research", "dataset", "P001", "noaa-coops", "--station", "8518750", "--field", "MSL",
                        "--start", "1990", "--end", "2019", "--aggregate", "annual-mean").json()

    assert (out["production"], out["provider"], out["dataset"], out["aggregate"]) == (
        "P001", "noaa-coops", "station 8518750", "annual-mean")
    assert (out["coverage"]["first"], out["coverage"]["last"]) == ("1990-01", "2019-12")
    assert [(gap["from"], gap["to"]) for gap in out["coverage"]["missing"]] == [
        ("1995-01", "1995-12"), ("2000-01", "2007-12"), ("2012-01", "2012-05")]
    # Worked out from the fake: each year's mean is 0.002 * (year - 2000) + 0.065, and 2012 is left out.
    assert out["summary"]["spans"] == [{"from": "1990", "to": "1994", "mean": 0.049, "values": 5},
                                       {"from": "2015", "to": "2019", "mean": 0.099, "values": 5}]
    assert out["summary"]["change"] == 0.05
    assert out["summary"]["trend_per_decade"] == 0.02
    assert len(data_services.requests_to(COOPS)) == 1

    [record] = research_log(workspace)["copies"]
    assert record["url"] == out["url"] and record["at"] == out["retrieved"]
    assert record["dataset"]["provider"] == "noaa-coops"
    assert record["dataset"]["request"] == {"provider": "noaa-coops", "station": "8518750", "field": "MSL",
                                            "start": "1990", "end": "2019"}
    assert record["dataset"]["summary"] == out["summary"]
    saved = json.loads(Path(record["data_file"]).read_text(encoding="utf-8"))
    assert Path(record["data_file"]).is_relative_to(workspace.media / "productions" / "P001" / "research")
    assert saved["points"][0] == ["1990-01", -0.01] and len(saved["points"]) == 360 - 12 - 96 - 5


def test_a_draft_finding_is_checked_against_the_spans_it_compares_and_a_second_run_replaces_the_logged_fetch(
    workspace, data_services
):
    data_services.coops_missing = set(BATTERY_GAPS)
    handle_sample_inbox(workspace)
    finding = ("The Battery's tide gauge has measured sea level every month since 1990, and it now stands about "
               "4 centimeters higher than in the early 1990s.")
    workspace.run("research", "dataset", "P001", "noaa-coops", "--station", "8518750", "--start", "1990", "--end", "2019")

    out = workspace.run("research", "dataset", "P001", "noaa-coops", "--station", "8518750", "--start", "1990",
                        "--end", "2019", "--aggregate", "annual-mean", "--compare", "1990", "1994", "--compare", "2010",
                        "2014", "--check", finding).json()

    assert out["summary"]["spans"] == [{"from": "1990", "to": "1994", "mean": 0.049, "values": 5},
                                       {"from": "2010", "to": "2014", "mean": 0.089, "values": 4}]  # 2012 left out
    [flag] = out["checks"]["coverage"]
    assert (flag["where"], flag["says"]) == ("text 1", "every month")
    [number] = out["checks"]["numbers"]
    assert (number["says"], number["data"], number["matches"]) == ("4 centimeters", 0.04, True)
    [record] = research_log(workspace)["copies"]  # the same data, logged once, with this run's summary
    assert record["dataset"]["aggregate"] == "annual-mean" and record["dataset"]["summary"] == out["summary"]


@pytest.mark.parametrize("provider, fields, asked", [
    # As far back as each provider serves in one request (200 years of monthly means, 60 years of USGS daily
    # values, Climate at a Glance from 1850, NASA POWER for 20 years from 1981), up to today; Climate at a
    # Glance only to the last whole year.
    ("noaa-coops", ["--station", "8518750"], {"begin_date": "18270101", "end_date": "20261231"}),
    ("usgs-daily", ["--site", "07289000"], {"time": "1967-01-01/2026-12-17"}),
    ("ncei-cag", [], {"path": "1850-2025"}),
    ("nasa-power", ["--latitude", "35.2", "--longitude", "-97.4", "--parameter", "PRECTOTCORR"],
     {"start": "20070101", "end": "20261217"}),
])
def test_without_start_and_end_the_fetch_asks_for_the_whole_record_the_provider_serves(
    workspace, data_services, monkeypatch, provider, fields, asked
):
    monkeypatch.setattr("media_pipeline.research.now", lambda: "2026-12-17T09:00:00-06:00")
    handle_sample_inbox(workspace)

    out = workspace.run("research", "dataset", "P001", provider, *fields).json()

    [sent] = [sent for sent in data_services.web.sent if sent.params.get("cursor") is None]
    for key, value in asked.items():
        assert (value in sent.path.split("/")) if key == "path" else sent.params[key] == value
    assert out["coverage"]["first"] and out["summary"]["trend_per_decade"] is not None


def test_a_dataset_request_with_problems_is_refused_whole_before_anything_is_fetched_or_written(
    workspace, data_services
):
    handle_sample_inbox(workspace)

    result = workspace.run("research", "dataset", "P001", "noaa-coops", "--station", "851875", "--site", "07289000",
                           "--start", "1990", "--end", "2019", "--aggregate", "monthly-mean", "--compare", "1990", "1994")

    assert result.exit_code == 1
    assert "Nothing fetched or written." in result.err
    for expected in ("noaa-coops has no field 'site'",):
        assert expected in result.err
    result = workspace.run("research", "dataset", "P001", "noaa-coops", "--station", "851875", "--start", "1990",
                           "--end", "2019", "--aggregate", "monthly-mean", "--compare", "1990", "1994")
    for expected in ("station '851875'", "aggregate must be one of", "'compare' must be two spans"):
        assert expected in result.err
    assert "is not one of" in workspace.run("research", "dataset", "P001", "noaa-tides", "--station", "8518750").err
    assert data_services.web.sent == []
    assert not (workspace.media / "productions" / "P001" / "research").exists()
    assert workspace.run("research", "dataset", "P009", "ncei-cag").exit_code == 1


# `research write` and `research check`: an agency dataset a provider serves is backed by a logged fetch.


BATTERY = {
    "id": "S6",
    "type": "agency-dataset",
    "citation": "NOAA Tides and Currents. Monthly mean sea level at The Battery, NY (station 8518750).",
    "link": "https://tidesandcurrents.noaa.gov/stationhome.html?id=8518750",
    "open_access": "public",
    "full_text_read": False,
    "finding": "The Battery's yearly mean sea level rose about 5 centimeters from the early 1990s to the late 2010s.",
}


def with_source(source: dict) -> dict:
    """The sample brief with `source` as S6, backing one more claim."""
    brief = valid_brief()
    brief["sources"].append(dict(source))
    brief["claims"].append({"claim": "Sea level at the gauge rose over the record.", "sources": ["S6"]})
    return brief


def write(workspace, brief: dict, step: str = "write"):
    path = workspace.root / "brief.json"
    path.write_text(json.dumps(brief), encoding="utf-8")
    return workspace.run("research", step, "P001", str(path))


@pytest.fixture
def p001(workspace, openalex, data_services):
    """P001 exists, OpenAlex knows the brief's papers, and the data services are faked."""
    handle_sample_inbox(workspace)
    openalex.add(*brief_works())
    return workspace


@pytest.mark.parametrize("step", ["write", "check"])
def test_a_dataset_source_a_provider_serves_is_refused_until_its_data_is_fetched(p001, step):
    result = write(p001, with_source(BATTERY), step)

    assert result.exit_code == 1
    assert "S6 names station 8518750" in result.err
    assert "`research dataset P### noaa-coops --station 8518750`" in result.err
    assert "nothing written" in result.err.lower()
    assert "_Placeholder:" in sections(doc_of(p001, "P001"))["Research Brief"]


def test_once_its_fetch_is_logged_the_dataset_source_is_written_and_shown_as_read(p001):
    fetched = p001.run("research", "dataset", "P001", "noaa-coops", "--station", "8518750", "--start", "1990",
                       "--end", "2019", "--aggregate", "annual-mean")
    assert fetched.exit_code == 0, fetched.err

    result = write(p001, with_source({**BATTERY, "full_text_read": True}))

    assert result.exit_code == 0, result.err
    brief = sections(doc_of(p001, "P001"))["Research Brief"]
    assert "**S6** · Agency dataset · NOAA Tides and Currents." in brief
    assert "- Open access: public agency publication. Full text read." in brief


def test_a_fetch_of_another_station_does_not_back_the_source(p001):
    p001.run("research", "dataset", "P001", "noaa-coops", "--station", "8443970", "--start", "1990", "--end", "2019")

    result = write(p001, with_source(BATTERY))

    assert result.exit_code == 1
    assert "S6 names station 8518750" in result.err


@pytest.mark.parametrize("citation, link, names, command", [
    ("U.S. Geological Survey. Daily discharge, Mississippi River at Vicksburg, MS (site 07289000).",
     "https://www.usgs.gov/centers/lower-mississippi-gulf-water-science-center", "site 07289000",
     "usgs-daily --site 07289000"),
    ("U.S. Geological Survey. USGS Water Data for the Nation: Mississippi River at Vicksburg, MS.",
     "https://waterdata.usgs.gov/monitoring-location/USGS-07289000/", "site 07289000", "usgs-daily --site 07289000"),
    ("NOAA National Centers for Environmental Information. Climate at a Glance: Global Time Series.",
     "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/global/time-series", "Climate at a Glance",
     "ncei-cag"),
    ("NASA Langley Research Center. POWER Project daily data.", "https://power.larc.nasa.gov/data-access-viewer/",
     "NASA POWER", "nasa-power"),
], ids=["usgs-site-in-citation", "usgs-site-in-link", "climate-at-a-glance", "nasa-power"])
def test_each_provider_spots_the_dataset_a_source_names(p001, citation, link, names, command):
    result = write(p001, with_source({**BATTERY, "citation": citation, "link": link}))

    assert result.exit_code == 1
    assert f"S6 names {names}" in result.err
    assert f"`research dataset P### {command}`" in result.err


@pytest.mark.parametrize("citation, link", [
    # No provider serves these, though each agency has one: an NCEI accession number is not a tide station,
    # and a USGS data release is not a monitoring location.
    ("NOAA NCEI (2023). World Ocean Atlas 2023, accession 0270533.",
     "https://www.ncei.noaa.gov/archive/accession/0270533"),
    ("U.S. Geological Survey (2021). Mississippi River channel positions, 1930-2020.",
     "https://www.sciencebase.gov/catalog/item/5f8e3b2c82ce41d1a9f0c4b3"),
    # A station number on a site that isn't the provider's agency's.
    ("Rijkswaterstaat. Water levels at Hoek van Holland, station 1234567.", "https://www.rijkswaterstaat.nl/water"),
], ids=["ncei-accession", "usgs-data-release", "another-agency"])
def test_a_dataset_no_provider_serves_needs_no_fetch(p001, citation, link):
    result = write(p001, with_source({**BATTERY, "citation": citation, "link": link}))

    assert result.exit_code == 0, result.err
