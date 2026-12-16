"""Charts: a fetched series, summarised as the spec asks, laid out on one canvas in pixels.

- `aggregate` turns daily or monthly values into monthly means or yearly means, maxima or
  totals. A month or year with less than `COVERAGE` of its values is left out rather
  than shown as a low bar.
- `gaps` finds the periods missing between two values: ones the provider had no value for,
  and ones `aggregate` left out.
- `lay_out` draws a line chart (the series as a line over time, lifted across every gap, so
  it never runs straight over years with no data) or a bar chart (one bar per value, in its
  own period) with "nice" y ticks (1, 2, 2.5 or 5 times a power of ten), time ticks on
  year or month boundaries, a unit label, an optional highlighted time span, the title and
  the credit. Values that are all zero or above are drawn from zero. A gap longer than
  `NO_DATA_YEARS` gets a faint "no data" band and label.

The result is the asset the Remotion project draws (remotion/src/Graphic.tsx): every
coordinate is a pixel of its canvas, every colour a brand role.
"""

from __future__ import annotations

import calendar
import math
from collections import defaultdict
from datetime import date, timedelta
from itertools import accumulate

from media_pipeline import layout
from media_pipeline.datasets import Series

COVERAGE = 0.8  # share of a month's or year's values needed to show it
MAX_POINTS_PER_PIXEL = 2  # a line with more points than this per pixel column keeps each column's low and high
YEAR_STEPS = (1, 2, 5, 10, 20, 25, 50, 100)
MONTH_STEPS = (1, 2, 3, 6)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MINUS = "−"
NO_DATA_YEARS = 5  # years: a gap longer than this gets a faint "no data" label
NO_DATA = "no data"


# Summarising.


def aggregate(series: Series, how: str) -> Series:
    """The series as monthly means (`monthly-mean`), yearly means, maxima or totals
    (`annual-mean`, `annual-max`, `annual-total`), or as it came (`none`)."""
    if how == "none":
        return series
    yearly = how.startswith("annual")
    groups: dict[str, list[float]] = defaultdict(list)
    for t, value in series.points:
        groups[t[:4] if yearly else t[:7]].append(value)
    reduce = {"monthly-mean": _mean, "annual-mean": _mean, "annual-max": max, "annual-total": sum}[how]
    points = [(key, round(reduce(values), 6)) for key, values in sorted(groups.items())
              if len(values) >= COVERAGE * _expected(key, series.step)]
    return Series(points, series.unit, "year" if yearly else "month", list(series.notes))


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def gaps(series: Series) -> list[tuple[str, str]]:
    """Every stretch of periods missing between two values, oldest first, as its first and last
    missing period (YYYY, YYYY-MM or YYYY-MM-DD): periods the provider had no value for, and
    periods `aggregate` left out."""
    points = series.points
    return [(_step(points[n - 1][0], 1), _step(points[n][0], -1)) for n in _breaks(points)]


def _breaks(points: list[tuple[str, float]]) -> list[int]:
    """The index of every value that comes after a gap."""
    return [n for n in range(1, len(points)) if _step(points[n - 1][0], 1) != points[n][0]]


def _step(t: str, by: int) -> str:
    """The period `by` periods after `t` (before it when negative), in `t`'s own form."""
    if len(t) == 4:
        return f"{int(t) + by:04d}"
    if len(t) == 7:
        months = int(t[:4]) * 12 + int(t[5:7]) - 1 + by
        return f"{months // 12:04d}-{months % 12 + 1:02d}"
    return (date.fromisoformat(t[:10]) + timedelta(days=by)).isoformat()


def _expected(key: str, step: str) -> int:
    """How many values of `step` a month (YYYY-MM) or year (YYYY) holds."""
    year = int(key[:4])
    if len(key) == 7:
        return calendar.monthrange(year, int(key[5:7]))[1]
    return 366 if step == "day" and calendar.isleap(year) else 365 if step == "day" else 12


# Laying out.


def lay_out(series: Series, *, chart: str, title: str, y_label: str, credit: str, layout_name: str,
            highlight: dict | None = None) -> dict:
    """The chart asset for one canvas (`layout_name` 16:9 or 9:16)."""
    canvas = layout.LAYOUTS[layout_name]
    width, height = canvas.size
    frame = canvas.frame
    plot = frame.body.px(width, height)
    tick_size = round(frame.tick_size * height, 1)
    values = [value for _, value in series.points]
    y_ticks, (low, high) = _value_ticks(min(values), max(values))

    def y_of(value: float) -> float:
        return round(plot["y"] + plot["h"] * (high - value) / (high - low), 1)

    spans = [_span(t, series.step) for t, _ in series.points]
    start, end = spans[0][0], spans[-1][1]
    breaks = _breaks(series.points)

    def x_of(t: float) -> float:
        return round(plot["x"] + plot["w"] * (t - start) / (end - start), 1)

    asset = {
        "type": "chart",
        "chart": chart,
        "width": width,
        "height": height,
        "title": layout.heading(frame, title, width, height),
        "unit": layout.text(f"{y_label} ({series.unit})" if series.unit else y_label, x=plot["x"] - tick_size * 4,
                            y=frame.unit_y * height, w=plot["w"] + tick_size * 4, size=tick_size * 1.05,
                            font="label", role="muted"),
        "credit": layout.credit(frame, credit, width, height),
        "plot": plot,
        "tick_size": tick_size,
        "y_ticks": [{"y": y_of(value), "label": label} for value, label in y_ticks],
        "x_ticks": [{"x": x_of(t), "label": label}
                    for t, label in _time_ticks(start, end, series.step, canvas.max_x_ticks)],
        "baseline": y_of(0.0) if low <= 0 <= high else None,
        "line": [],
        "breaks": [],
        "bars": [],
        "no_data": [],
        "highlight": None,
    }
    for n, missing in zip(breaks, gaps(series)):
        first, last = spans[n - 1][1], spans[n][0]  # in fractional years
        if last - first > NO_DATA_YEARS + 1e-9:
            edges = (y_of(series.points[n - 1][1]), y_of(series.points[n][1]))
            asset["no_data"].append({"from": missing[0], "to": missing[1],
                                     **_no_data(x_of(first), x_of(last), edges, plot, tick_size)})
    lit = _highlit(spans, highlight)
    if chart == "line":
        points = [[x_of((a + b) / 2), y_of(value)] for (a, b), (_, value) in zip(spans, series.points)]
        cuts = [0, *breaks, len(points)]
        runs = _thin([points[a:b] for a, b in zip(cuts, cuts[1:])], plot["w"])
        asset["line"] = [point for run in runs for point in run]
        asset["breaks"] = list(accumulate(len(run) for run in runs[:-1]))  # where the line lifts and starts again
    else:
        base = y_of(max(low, min(0.0, high)))
        for (a, b), (_, value), on in zip(spans, series.points, lit):
            slot = plot["w"] * (b - a) / (end - start)  # its own period, so a bar never spills into a gap
            top = y_of(value)
            asset["bars"].append({"x": round(x_of(a) + slot * 0.15, 1), "w": round(slot * 0.7, 1),
                                  "y": min(top, base), "h": round(abs(base - top), 1), "highlight": on})
        every = math.ceil(len(spans) / canvas.max_x_ticks)  # bars are labelled under their middles
        asset["x_ticks"] = [{"x": x_of((a + b) / 2), "label": _period(t)}
                            for n, ((a, b), (t, _)) in enumerate(zip(spans, series.points)) if n % every == 0]
    if highlight:
        asset["highlight"] = _highlight_band(highlight, x_of, start, end, plot, frame, height)
    return asset


def _span(t: str, step: str) -> tuple[float, float]:
    """A value's time span in fractional years."""
    year = int(t[:4])
    if step == "year" or len(t) == 4:
        return year, year + 1
    if step == "month" or len(t) == 7:
        month = int(t[5:7])
        return year + (month - 1) / 12, year + month / 12
    day = date.fromisoformat(t[:10])
    days = 366 if calendar.isleap(year) else 365
    first = (day.timetuple().tm_yday - 1) / days
    return year + first, year + first + 1 / days


def _fraction(text: str, *, end: bool) -> float:
    """A highlight bound (YYYY, YYYY-MM or YYYY-MM-DD) in fractional years; `end` takes the end of that period."""
    step = {4: "year", 7: "month"}.get(len(text), "day")
    return _span(text, step)[1 if end else 0]


def _highlit(spans: list[tuple[float, float]], highlight: dict | None) -> list[bool]:
    if not highlight:
        return [False] * len(spans)
    first, last = _fraction(highlight["from"], end=False), _fraction(highlight["to"], end=True)
    return [a < last and b > first for a, b in spans]


def _highlight_band(highlight: dict, x_of, start: float, end: float, plot: dict, frame, height: int) -> dict:
    first = max(start, _fraction(highlight["from"], end=False))
    last = min(end, _fraction(highlight["to"], end=True))
    x, right = x_of(first), x_of(last)
    size = frame.label_size * height
    label = highlight.get("label", "")
    w = layout.text_width(label, size, "title")
    centre = min(max((x + right) / 2, plot["x"] + w / 2), plot["x"] + plot["w"] - w / 2)
    return {"x": x, "w": round(max(right - x, 2.0), 1),
            "label": layout.text(label, x=centre, y=plot["y"] + size * 0.4, w=w + size, size=size, font="title",
                                 role="highlight", align="center")}


def _no_data(x: float, right: float, edges: tuple[float, float], plot: dict, size: float) -> dict:
    """A faint band over a gap (from `x` to `right`, in pixels) and its "no data" label, centred
    over it and kept inside the plot, on the side of the plot away from the values at either edge
    of the gap (their heights, `edges`)."""
    w = layout.text_width(NO_DATA, size, "label")
    centre = min(max((x + right) / 2, plot["x"] + w / 2), plot["x"] + plot["w"] - w / 2)
    values_high = sum(edges) / 2 < plot["y"] + plot["h"] / 2
    y = plot["y"] + plot["h"] - size * (layout.LINE_HEIGHT + 0.4) if values_high else plot["y"] + size * 0.4
    return {"x": x, "w": round(max(right - x, 2.0), 1),
            "label": layout.text(NO_DATA, x=centre, y=y, w=w + size, size=size, font="label", role="muted",
                                 align="center")}


def _thin(runs: list[list[list[float]]], width: float) -> list[list[list[float]]]:
    """At most `MAX_POINTS_PER_PIXEL` points per pixel column: each run's lowest and highest in a
    column, in time order."""
    if sum(len(run) for run in runs) <= width * MAX_POINTS_PER_PIXEL:
        return runs
    return [_thin_run(run) for run in runs]


def _thin_run(points: list[list[float]]) -> list[list[float]]:
    columns: dict[int, list[list[float]]] = defaultdict(list)
    for point in points:
        columns[int(point[0])].append(point)
    kept = []
    for column in sorted(columns):
        found = columns[column]
        low, high = min(found, key=lambda p: p[1]), max(found, key=lambda p: p[1])
        kept += sorted({id(low): low, id(high): high}.values(), key=lambda p: p[0])
    return kept


# Ticks.


def _value_ticks(low: float, high: float, count: int = 5) -> tuple[list[tuple[float, str]], tuple[float, float]]:
    """Nice ticks covering the values (from zero when none is negative), and the axis range they span."""
    if low >= 0:
        low = 0.0
    if high <= 0 and low < 0:
        high = 0.0
    if high == low:
        high = low + 1
    raw = (high - low) / count
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)
    first, last = math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9)
    values = [round(n * step, 10) for n in range(first, last + 1)]
    return [(value, number(value, step, values[-1])) for value in values], (values[0], values[-1])


def number(value: float, step: float, largest: float) -> str:
    """A tick label: once the axis passes 10,000, thousands as k and millions as M; trailing
    zeros dropped; a true minus sign."""
    if abs(value) < step / 1000:
        return "0"
    sign = MINUS if value < 0 else ""
    value = abs(value)
    if abs(largest) >= 10_000 and step >= 1_000:
        text = _trim(value / 1_000_000) + "M" if value >= 1_000_000 else _trim(value / 1_000) + "k"
    else:
        text = _trim(value, commas=True)
    return sign + text


def _trim(value: float, commas: bool = False) -> str:
    text = f"{value:,.4f}" if commas else f"{value:.4f}"
    return text.rstrip("0").rstrip(".")


def _period(t: str) -> str:
    """A bar's label: its year, its month (`Mar '19`), or its day (`3 Mar '19`)."""
    if len(t) == 4:
        return t
    month = f"{MONTHS[int(t[5:7]) - 1]} '{t[2:4]}"
    return month if len(t) == 7 else f"{int(t[8:10])} {month}"


def _time_ticks(start: float, end: float, step: str, most: int) -> list[tuple[float, str]]:
    """Ticks on year boundaries, or month boundaries for a span under three years."""
    years = end - start
    if years >= 3 or step == "year":
        every = next((n for n in YEAR_STEPS if years / n <= most), YEAR_STEPS[-1])
        first = math.ceil(start / every - 1e-9) * every
        return [(float(year), str(year)) for year in range(int(first), int(end) + 1, every) if start <= year <= end]
    months = round(years * 12)
    every = next((n for n in MONTH_STEPS if months / n <= most), MONTH_STEPS[-1])
    ticks = []
    month = math.ceil(start * 12 - 1e-9)
    while month <= end * 12 + 1e-9:
        if month % every == 0:
            year, index = divmod(month, 12)
            ticks.append((month / 12, f"{MONTHS[index]} '{year % 100:02d}"))
        month += 1
    return ticks
