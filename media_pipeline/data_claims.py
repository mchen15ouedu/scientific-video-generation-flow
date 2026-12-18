"""Claims about a dataset, checked against the data itself.

A Shot's lines and its Source's finding may say how long an agency's record runs, whether it is
unbroken, or how much a value changed. Research writes them from the agency's web page, before
anything fetches the data, so `check` compares each sentence with what the fetched series holds
(`charts.coverage`) and the values it gives (`charts.summary`).

Coverage:

- "every day", "every month", "every year" (or "each"), "continuously", "unbroken",
  "uninterrupted" and "without a break" or "gap" are flagged when the data has no value for a
  whole such period (any period of its own step for the last four). After "since YYYY" only
  the periods from that year on count.
- "since YYYY" is flagged when the data starts in a later year.

Numbers: every quantity a sentence gives in a unit of what the series measures (a length, a
flow or a temperature: "about 50 centimeters, or 20 inches") is converted to the series' unit
and compared, within the number's own rounding (half its last significant place: 50 is ± 5,
0.5 is ± 0.05), with what the data gives:

- after "a decade" or "a year", the trend;
- with a word that says something changed ("higher", "rose", "warmer", ...) within
  `NEAR` words of it, the change between the summary's two spans;
- otherwise the nearest level: the lowest or highest value, or a span's mean.

A change or a trend keeps its sign when a word near it says which way it went (`UP`, `DOWN`):
"higher" or "rose" against a fall does not match, nor "lower" or "fell" against a rise.

Each result names where the sentence is, the words, and what the data shows. Nothing here
changes the Timed Script or the Research Brief: the graphics skill tells the creator.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from media_pipeline import charts

EVERY = re.compile(r"\b(?:every|each)\s+(?:single\s+)?(day|month|year)\b", re.IGNORECASE)
UNBROKEN = re.compile(r"\b(?:continuous(?:ly)?|unbroken|uninterrupted|"
                      r"without\s+(?:a\s+|any\s+)?(?:break|gap|interruption)s?)\b", re.IGNORECASE)
SINCE = re.compile(r"\bsince\s+(\d{4})\b", re.IGNORECASE)
FINER = {"day": 0, "month": 1, "year": 2}  # a period word is checked only against data at least that fine

SERIES_UNITS = {  # a series' unit -> what it measures, and its size in that measure's base unit (m, m³/s, °C)
    "m": ("length", 1.0), "ft": ("length", 0.3048),
    "m³/s": ("flow", 1.0), "ft³/s": ("flow", 0.028316846592), "°C": ("temperature", 1.0),
}
UNIT_WORDS = {  # how a sentence names a unit of each measure -> its size in the base unit
    "length": ((r"millimet(?:er|re)s?|mm", 0.001), (r"centimet(?:er|re)s?|cm", 0.01), (r"met(?:er|re)s?|m", 1.0),
               (r"inch(?:es)?", 0.0254), (r"feet|foot|ft", 0.3048)),
    "flow": ((r"cubic\s+f(?:ee|oo)t(?:\s+of\s+water)?\s+(?:a|per)\s+second|cfs|ft³/s|ft3/s", 0.028316846592),
             (r"cubic\s+met(?:er|re)s?(?:\s+of\s+water)?\s+(?:a|per)\s+second|m³/s|m3/s", 1.0)),
    "temperature": ((r"°\s?C|degrees?\s+(?:Celsius|C)", 1.0),
                    (r"°\s?F|degrees?\s+(?:Fahrenheit|F)", 5 / 9)),  # Fahrenheit read as a difference
}
NUMBER = r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?:\s+(million|thousand))?\s*"
MULTIPLIERS = {None: 1, "thousand": 1_000, "million": 1_000_000}
NEAR = 6  # words: how close to a quantity a word saying it changed must be
RATE = re.compile(r"\s+(?:a|per|each|every)\s+(decade|year)\b", re.IGNORECASE)
UP = r"higher|r[io]se[ns]?|rising|increase[sd]?|warmer|gr[eo]wn?|grows|gained"  # words saying a value went up
DOWN = r"lower|f[ae]ll(?:s|en|ing)?|drop(?:s|ped)?|decrease[sd]?|cooler|shrank|lost"  # ... and went down
CHANGE = re.compile(rf"\b(?:{UP}|{DOWN})\b", re.IGNORECASE)


def check(texts: list[tuple[str, str]], report: dict) -> dict:
    """`texts` ((where, sentence) pairs, such as ("Segment 3, line 1", "...")) against a chart's
    data (`report`: its `coverage` and `summary`): every coverage claim the data doesn't bear out
    (`coverage`: `where`, `text`, `says`, `data`), and every quantity quoted, matched or not
    (`numbers`: `where`, `text`, `says`, `value` and `within`, its rounding, in the series' `unit`,
    `kind` (change, rate or level), `data`, what it is (`data_is`), and whether it `matches`)."""
    return {"coverage": [flag for where, text in texts for flag in _coverage_flags(where, text, report["coverage"])],
            "numbers": [number for where, text in texts for number in _numbers(where, text, report.get("summary"))]}


def _coverage_flags(where: str, text: str, coverage: dict) -> list[dict]:
    since = SINCE.search(text)
    found = []
    for match in sorted([*EVERY.finditer(text), *UNBROKEN.finditer(text), *SINCE.finditer(text)],
                        key=lambda match: match.start()):
        says = " ".join(match.group(0).lower().split())
        if match.re is SINCE:
            if int(match.group(1)) < int(coverage["first"][:4]):
                found.append(_flag(where, text, says, f"The data starts in {coverage['first']}."))
            continue
        period = match.group(1).lower() if match.re is EVERY else coverage["step"]
        if FINER[period] < FINER[coverage["step"]]:
            continue  # "every day" of monthly data: it can't tell
        missing = _missing(coverage, period, since.group(1) if since else None)
        if missing:
            listed = ", ".join(charts.stretch(first, last) for first, last in missing)
            found.append(_flag(where, text, says, f"The data has no value for {listed}."))
    return found


def _flag(where: str, text: str, says: str, data: str) -> dict:
    return {"where": where, "text": text, "says": says, "data": data}


def _missing(coverage: dict, period: str, since: str | None) -> list[tuple[str, str]]:
    """The stretches of whole `period`s with no value, from `since` (a year) on when given."""
    found = []
    for gap in coverage["missing"]:
        first, last = _days(gap["from"], start=True), _days(gap["to"], start=False)
        if since:
            first = max(first, date(int(since), 1, 1))
        stretch = _whole(first, last, period)
        if stretch:
            found.append(stretch)
    return found


def _days(t: str, *, start: bool) -> date:
    """The first (or last) day of a period (YYYY, YYYY-MM or YYYY-MM-DD)."""
    year = int(t[:4])
    if len(t) == 4:
        return date(year, 1, 1) if start else date(year, 12, 31)
    month = int(t[5:7])
    if len(t) == 7:
        return date(year, month, 1) if start else date(year, month, calendar.monthrange(year, month)[1])
    return date.fromisoformat(t)


def _whole(first: date, last: date, period: str) -> tuple[str, str] | None:
    """The whole periods (day, month or year) from `first` to `last`, as their first and last; None if none."""
    if period == "day":
        return (first.isoformat(), last.isoformat()) if first <= last else None
    if period == "month":
        if first.day != 1:
            first = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
        if (last + timedelta(days=1)).day != 1:
            last = last.replace(day=1) - timedelta(days=1)
        return (f"{first:%Y-%m}", f"{last:%Y-%m}") if first <= last else None
    years = (first.year if (first.month, first.day) == (1, 1) else first.year + 1,
             last.year if (last.month, last.day) == (12, 31) else last.year - 1)
    return (f"{years[0]:04d}", f"{years[1]:04d}") if years[0] <= years[1] else None


def _numbers(where: str, text: str, summary: dict | None) -> list[dict]:
    if summary is None or summary["unit"] not in SERIES_UNITS:
        return []
    measure, size = SERIES_UNITS[summary["unit"]]
    found = []
    for pattern, scale in UNIT_WORDS[measure]:
        for match in re.finditer(NUMBER + rf"(?:{pattern})(?![A-Za-z])", text, re.IGNORECASE):
            number, multiplier = match.group(1), MULTIPLIERS[(match.group(2) or "").lower() or None]
            factor = multiplier * scale / size
            value, within = float(number.replace(",", "")) * factor, _place(number) / 2 * factor
            rate = RATE.match(text, match.end())
            near = text[:match.start()].split()[-NEAR:] + text[match.end():].split()[:NEAR]
            kind = "rate" if rate else "change" if CHANGE.search(" ".join(near)) else "level"
            direction = _direction(" ".join(near)) if kind != "level" else None
            value *= direction or 1
            data, data_is = _compared_with(kind, value, summary, rate.group(1).lower() if rate else None)
            if data is None:
                continue
            found.append((match.start(), {
                "where": where, "text": text, "says": " ".join(match.group(0).split()), "value": _significant(value),
                "within": _significant(within), "unit": summary["unit"], "kind": kind, "data": data, "data_is": data_is,
                "matches": _matches(value, data, within, signed=direction is not None)}))
    return [number for _, number in sorted(found, key=lambda pair: pair[0])]


def _direction(near: str) -> int | None:
    """1 when the words near a quoted change or trend say it went up, -1 down; None when none say,
    or both."""
    up = re.search(rf"\b(?:{UP})\b", near, re.IGNORECASE) is not None
    down = re.search(rf"\b(?:{DOWN})\b", near, re.IGNORECASE) is not None
    return None if up == down else 1 if up else -1


def _matches(value: float, data: float, within: float, *, signed: bool) -> bool:
    """Whether a quoted value is the data's, within its rounding: with its sign when the sentence
    says which way it went ("higher" against a fall is wrong), else as a size."""
    gap = abs(value - data) if signed else abs(abs(value) - abs(data))
    return gap <= within * (1 + 1e-9)


def _compared_with(kind: str, value: float, summary: dict, per: str | None) -> tuple[float | None, str]:
    """The value the data gives for a quoted number of `kind`, and what it is."""
    first, last = summary["spans"]
    if kind == "rate":
        trend = summary["trend_per_decade"]
        return (trend if per == "decade" else _significant(trend / 10) if trend is not None else None), f"the trend per {per}"
    if kind == "change":
        return summary["change"], f"the change from the {first['from']} to {first['to']} mean to the {last['from']} to {last['to']} mean"
    levels = [(summary["low"]["value"], f"the lowest value ({summary['low']['at']})"),
              (summary["high"]["value"], f"the highest value ({summary['high']['at']})")]
    levels += [(span["mean"], f"the {span['from']} to {span['to']} mean") for span in (first, last) if span["mean"] is not None]
    return min(levels, key=lambda level: abs(abs(level[0]) - abs(value)))


def _place(number: str) -> float:
    """The place of a number's last significant digit as written: 50 -> 10, 5 -> 1, 0.50 -> 0.01."""
    digits = number.replace(",", "")
    if "." in digits:
        return 10.0 ** -len(digits.split(".")[1])
    kept = digits.rstrip("0")
    return 10.0 ** (len(digits) - len(kept)) if kept else 1.0


def _significant(value: float) -> float:
    return float(f"{value:.{charts.SIGNIFICANT}g}")
