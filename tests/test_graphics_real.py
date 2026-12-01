"""The real data services and the real renderer for graphics. Slow: deselected by default; run
with `pytest -m slow`.

- Each data provider is asked a small real question, with no key, name or email.
- A chart and a map, laid out from small made-up data, render with Remotion as stills and
  inside a two-Segment timeline, natively in 16:9 and 9:16.

Remotion runs from the working copy under the data root named by MEDIA_PIPELINE_DATA (the
installed `C:\\media_pipeline_data\\remotion` when it is unset), prepared from this repo's
source; everything it writes goes to a temp folder. Skipped when Node or ffmpeg is missing.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import wave
from pathlib import Path

import pytest

from media_pipeline import audio, brand, charts, datasets, maps, remotion, timeline, web
from media_pipeline.datasets import Basin, Series, Site
from media_pipeline.errors import PipelineError
from media_pipeline.paths import DEFAULT_BRAND, DEFAULT_DATA_ROOT, Paths

pytestmark = pytest.mark.slow

REAL_SEND = web._send  # captured before the autouse `no_network` fixture blocks it
REAL_NODE = remotion._run
REAL_FFMPEG = audio._run


@pytest.fixture
def network(monkeypatch):
    monkeypatch.setattr("media_pipeline.web._send", REAL_SEND)
    monkeypatch.setattr("media_pipeline.web._sleep", time.sleep)


@pytest.mark.parametrize("request_, expect", [
    ({"provider": "usgs-daily", "site": "07289000", "start": "2024-01-01", "end": "2024-01-31"}, (31, "ft³/s")),
    ({"provider": "noaa-coops", "station": "8518750", "start": "2020", "end": "2021"}, (24, "m")),
    ({"provider": "ncei-cag", "start": "2000", "end": "2009"}, (10, "°C")),
    ({"provider": "nasa-power", "latitude": 35.2, "longitude": -97.4, "parameter": "PRECTOTCORR",
      "start": "2024-11-01", "end": "2024-11-10"}, (10, "mm/day")),
], ids=lambda value: value["provider"] if isinstance(value, dict) else None)
def test_each_series_provider_answers_a_real_keyless_request(network, request_, expect):
    assert datasets.request_problems(request_, "test") == []

    fetched = datasets.fetch_series(request_)

    assert (len(fetched.data.points), fetched.data.unit) == expect
    assert fetched.data.points == sorted(fetched.data.points)


def test_a_basin_outline_and_a_monitoring_location_come_from_the_usgs(network):
    basin = datasets.fetch_basin("08060100").data
    site = datasets.fetch_site("07289000").data

    assert basin.name == "Lower Mississippi-Natchez" and sum(len(ring) for ring in basin.rings) > 20
    assert site.name == "MISSISSIPPI RIVER AT VICKSBURG, MS"
    assert (round(site.lon, 1), round(site.lat, 1)) == (-90.9, 32.3)
    assert "08060100" in [found["huc"] for found in datasets.find_basins("natchez")]
    assert datasets.site_basin("07289000")["huc"] == "08060100"


# Rendering.


@pytest.fixture
def tools(monkeypatch, tmp_path) -> Paths:
    try:
        audio.ffmpeg_path()
        remotion.node_path()
    except PipelineError as error:
        pytest.skip(str(error))
    monkeypatch.setattr("media_pipeline.remotion._run", REAL_NODE)
    monkeypatch.setattr("media_pipeline.audio._run", REAL_FFMPEG)
    paths = Paths(content_root=tmp_path / "content", data_root=Path(os.environ.get("MEDIA_PIPELINE_DATA") or DEFAULT_DATA_ROOT))
    remotion.prepare(paths)
    return paths


def chart_assets() -> dict:
    series = Series([(f"{year}-{month:02d}", 100 + 50 * (month in (4, 5)) + year - 2015)
                     for year in range(2015, 2020) for month in range(1, 13)], "ft³/s", "month")
    return {name: charts.lay_out(series, chart="line", title="A made-up flow", y_label="Flow", layout_name=name,
                                 credit="Source: made up for a test. Data retrieved 2026-12-01.")
            for name in ("16:9", "9:16")}


def map_assets() -> dict:
    ring = [(-91.0, 32.0), (-90.6, 32.3), (-90.2, 32.1), (-90.4, 31.6), (-90.9, 31.5), (-91.0, 32.0)]
    basin = Basin("08060100", "A basin", [ring], 1000.0)
    site = Site("07289000", "A GAUGE", -90.6, 31.9)
    return {name: maps.lay_out(basins=[(basin, "A basin")], context=[], points=[(site, "A gauge")],
                               title="A made-up basin", credit="Source: made up for a test.", layout_name=name)
            for name in ("16:9", "9:16")}


def colour_at(image: Path, x: int, y: int) -> tuple[int, int, int]:
    done = subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-i", str(image), "-vf", f"crop=1:1:{x}:{y}",
                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)
    return tuple(done.stdout[:3])


def test_a_chart_and_a_map_render_as_stills_natively_in_16_9_and_9_16(tmp_path, tools):
    style = brand.graphic_style(DEFAULT_BRAND)
    jobs = []
    for kind, assets in (("chart", chart_assets()), ("map", map_assets())):
        for name, composition in (("16:9", "Graphic"), ("9:16", "GraphicVertical")):
            jobs.append({"composition": composition, "frame": 179, "out": str(tmp_path / f"{kind}.{name[0:2]}.png"),
                         "props": {"style": style, "graphic": assets[name], "seconds": 6}, "asset": assets[name]})
    path = tmp_path / "stills.json"
    path.write_text(json.dumps(jobs), encoding="utf-8")

    report = remotion.render_stills(tools, jobs=path)

    assert report["stills"] == 4 and 0 < report["peak_memory_gb"] < remotion.MEMORY_LIMIT_GB
    for job in jobs:
        asset = job["asset"]
        done = subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-i", job["out"]], capture_output=True, text=True)
        assert f"{asset['width']}x{asset['height']}" in done.stderr
        if asset["type"] == "chart":  # the line is drawn in the accent colour where the data runs
            x, y = asset["line"][len(asset["line"]) // 2]
        else:  # the gauge is drawn in the highlight colour
            x, y = asset["points"][0]["x"], asset["points"][0]["y"]
        found = colour_at(Path(job["out"]), round(x), round(y))
        background = tuple(int(style["background"][i:i + 2], 16) for i in (1, 3, 5))
        assert sum(abs(a - b) for a, b in zip(found, background)) > 200, (job["out"], found)


def test_a_graphic_shot_replaces_the_title_card_in_a_rendered_timeline_in_both_layouts(tmp_path, tools):
    script = {"code": "P900", "segments": [
        {"id": "seg1", "role": "question", "title": "A title card", "lines": [{"id": "seg1.l1", "text": "?"}],
         "shots": [{"id": "seg1.shot1", "kind": "diagram", "lines": ["seg1.l1"]}]},
        {"id": "seg2", "role": "short-answer", "title": "Another title card", "lines": [{"id": "seg2.l1", "text": "."}],
         "shots": [{"id": "seg2.shot1", "kind": "chart", "lines": ["seg2.l1"]}]},
    ]}
    narration = {"segments": [
        {"id": sid, "title": "", "file": f"{sid}.wav", "seconds": 3.0,
         "lines": [{"id": f"{sid}.l1", "start": 0.0, "end": 3.0, "words": [{"text": "w", "start": 0.3, "end": 2.7}]}]}
        for sid in ("seg1", "seg2")
    ]}
    assets = chart_assets()
    laid_out = timeline.build(script, narration, title_card=brand.title_card(DEFAULT_BRAND), music_file="",
                              graphics={"seg2.shot1": {"landscape": assets["16:9"], "portrait": assets["9:16"]}},
                              graphic_style=brand.graphic_style(DEFAULT_BRAND))
    props = tmp_path / "timeline.json"
    props.write_text(json.dumps(laid_out), encoding="utf-8")
    public = tmp_path / "public"
    for part in narration["segments"]:
        write_silence(public / "narration" / part["file"], part["seconds"])

    for layout, size in (("16:9", (1920, 1080)), ("9:16", (1080, 1920))):
        out = tmp_path / layout.replace(":", "x") / "master.mp4"
        out.parent.mkdir()
        remotion.render(tools, composition=remotion.COMPOSITIONS[layout], timeline=props, public=public, out=out,
                        concurrency=2)

        done = subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-i", str(out)], capture_output=True, text=True)
        assert "{}x{}".format(*size) in done.stderr
        x, y = assets[layout]["line"][3]  # near the chart's left edge, clear of the centred title
        title = frame_at(out, 2.0, tmp_path / f"title-{size[0]}.png")
        chart = frame_at(out, laid_out["seconds"] - 0.3, tmp_path / f"chart-{size[0]}.png")
        line_on_chart = colour_at(chart, round(x), round(y))
        assert sum(line_on_chart) > 600, line_on_chart  # the white line of the chart, drawn by the end
        assert sum(colour_at(title, round(x), round(y))) < 200  # before it, seg1's dark title card


def frame_at(video: Path, t: float, out: Path) -> Path:
    subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1",
                    str(out)], capture_output=True, check=True)
    return out


def write_silence(path: Path, seconds: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(48_000)
        f.writeframes(b"\0\0" * round(seconds * 48_000))
