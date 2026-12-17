"""Charts: a fetched series, summarised as the spec asks, laid out on one canvas in pixels.

- `aggregate` turns daily or monthly values into monthly means or yearly means, maxima or
  totals. A month or year with less than `COVERAGE` of its values is left out rather
  than shown as a low bar.
- `gaps` finds the periods missing between two values: ones the provider had no value for,
  and ones `aggregate` left out.
- `coverage` reports what a chart's data holds: its first and last period, every stretch with
  no value, and every period `aggregate` leaves out (`dropped`). `summary` gives the values a
  line may quote: the low and high, two spans' means and the change between them, the trend.
  `data_claims` checks what the lines say against both.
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
SUMMARY_YEARS = 5  # years: by default a summary compares the first and last this many years of the record
SIGNIFICANT = 6  # significant figures a summary keeps


# Summarising.


def aggregate(series: Series, how: str) -> Series:
    """The series as monthly means (`monthly-mean`), yearly means, maxima or totals
    (`annual-mean`, `annual-max`, `annual-total`), or as it came (`none`)."""
    if how == "none":
        return series
    reduce = {"monthly-mean": _mean, "annual-mean": _mean, "annual-max": max, "annual-total": sum}[how]
    points = [(key, round(reduce(values), 6)) for key, values in _groups(series, how).items()
              if len(values) >= COVERAGE * _expected(key, series.step)]
    return Series(points, series.unit, "year" if how.startswith("annual") else "month", list(series.notes))


def dropped(series: Series, how: str) -> list[dict]:
    """Every month or year `aggregate` leaves out for having under `COVERAGE` of its values,
    oldest first: its `period`, how many `values` it had, and how many it holds (`of`)."""
    if how == "none":
        return []
    return [{"period": key, "values": len(values), "of": _expected(key, series.step)}
            for key, values in _groups(series, how).items() if len(values) < COVERAGE * _expected(key, series.step)]


def coverage(series: Series, how: str) -> dict:
    """What a chart's data holds, as fetched: its `step`, the `first` and `last` period with a
    value, how many periods have one (`values`), every stretch with none between them
    (`missing`: `from`, `to`, `periods`), and every period the chart leaves out (`dropped`)."""
    points = series.points
    return {"step": series.step, "first": points[0][0], "last": points[-1][0], "values": len(points),
            "missing": [{"from": first, "to": last, "periods": periods_between(first, last)}
                        for first, last in gaps(series)],
            "dropped": dropped(series, how)}


def summary(series: Series, spans: list[tuple[str, str]] | None = None) -> dict | None:
    """Values a line may quote, from the series as the chart plots it: how many `values`, the
    `low` and `high` (each with its period), the mean over two `spans` (by default the first and
    last `SUMMARY_YEARS` years; each `from` and `to` is YYYY, YYYY-MM or YYYY-MM-DD), the `change`
    from the first span's mean to the second's, and the least-squares `trend_per_decade`.
    None when the series has no values."""
    points = series.points
    if not points:
        return None
    if spans is None:
        first, last = int(points[0][0][:4]), int(points[-1][0][:4])
        spans = [(f"{first:04d}", f"{first + SUMMARY_YEARS - 1:04d}"), (f"{last - SUMMARY_YEARS + 1:04d}", f"{last:04d}")]
    means = [_span_mean(series, first, last) for first, last in spans]
    low, high = min(points, key=lambda point: point[1]), max(points, key=lambda point: point[1])
    both = [part["mean"] for part in means]
    return {"unit": series.unit, "step": series.step, "values": len(points),
            "low": {"at": low[0], "value": _significant(low[1])}, "high": {"at": high[0], "value": _significant(high[1])},
            "spans": means, "change": _significant(both[1] - both[0]) if None not in both else None,
            "trend_per_decade": _trend(series)}


def _span_mean(series: Series, first: str, last: str) -> dict:
    start, end = _fraction(first, end=False), _fraction(last, end=True)
    values = [value for t, value in series.points
              if _span(t, series.step)[0] >= start - 1e-9 and _span(t, series.step)[1] <= end + 1e-9]
    return {"from": first, "to": last, "mean": _significant(_mean(values)) if values else None, "values": len(values)}


def _trend(series: Series) -> float | None:
    """The least-squares slope of the values over time, per ten years; None for fewer than two values."""
    if len(series.points) < 2:
        return None
    xs = [sum(_span(t, series.step)) / 2 for t, _ in series.points]
    ys = [value for _, value in series.points]
    x_mean, y_mean = sum(xs) / len(xs), sum(ys) / len(ys)
    spread = sum((x - x_mean) ** 2 for x in xs)
    return _significant(10 * sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / spread) if spread else None


def _significant(value: float) -> float:
    return float(f"{value:.{SIGNIFICANT}g}")


def periods_between(first: str, last: str) -> int:
    """How many periods run from `first` to `last`, both counted (YYYY, YYYY-MM or YYYY-MM-DD)."""
    if len(first) == 4:
        return int(last) - int(first) + 1
    if len(first) == 7:
        return (int(last[:4]) - int(first[:4])) * 12 + int(last[5:7]) - int(first[5:7]) + 1
    return (date.fromisoformat(last) - date.fromisoformat(first)).days + 1


def stretch(first: str, last: str) -> str:
    """A stretch of periods as a person reads it: whole years as years ("1995", "2000 to 2007"),
    whole months as months, otherwise from its first period to its last ("2012-01 to 2012-05")."""
    if first[5:] in ("01", "01-01") and last[5:] in ("12", "12-31"):
        first, last = first[:4], last[:4]
    elif len(first) == 10 and first[8:] == "01" and int(last[8:]) == calendar.monthrange(int(last[:4]), int(last[5:7]))[1]:
        first, last = first[:7], last[:7]
    return first if first == last else f"{first} to {last}"


def _groups(series: Series, how: str) -> dict[str, list[float]]:
    """The series' values by the month (YYYY-MM) or year (YYYY) `how` summarises them into, oldest first."""
    yearly = how.startswith("annual")
    groups: dict[str, list[float]] = defaultdict(list)
    for t, value in series.points:
        groups[t[:4] if yearly else t[:7]].append(value)
    return dict(sorted(groups.items()))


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
