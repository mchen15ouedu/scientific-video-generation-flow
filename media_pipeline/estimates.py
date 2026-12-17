"""Inputs to the Timed Script's length and cost estimates.

- The speaking pace: the creator's measured pace from <content root>/speaking-pace.json
  (`{"words_per_minute": 152.4, ...}`, written by the Narration stage through
  `record_measured_pace`, or before any Narration through `record_sample_pace` from the
  Pace Sample), or the default pace from the config until one has been measured. `Pace.basis`
  says which.
- The cost rates: config/estimates.toml, the one place they live.
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass

from media_pipeline.errors import ConfigError
from media_pipeline.files import write_text_atomic
from media_pipeline.paths import Paths

# The config's keys: section -> {key: JSON-ish type}.
CONFIG_KEYS = {
    "pace": {"default_words_per_minute": (int, float)},
    "costs": {
        "ai_usd_per_second": (int, float),
        "ai_rate_checked": bool,
        "ai_versions_per_shot": int,
        "max_regenerations": int,
        "stock_usd_per_shot": (int, float),
        "graphic_usd_per_shot": (int, float),
    },
}
PLAUSIBLE_PACE = (60, 300)  # words per minute


@dataclass(frozen=True)
class Pace:
    words_per_minute: float
    measured: bool
    basis: str = ""  # where it comes from, such as "your Narration of P001"

    def seconds(self, words: int) -> float:
        return words * 60 / self.words_per_minute

    def words(self, seconds: float) -> int:
        """The most words that fit in `seconds` at this pace."""
        return int(seconds * self.words_per_minute / 60 + 1e-9)

    def describe(self) -> str:
        wpm = f"{self.words_per_minute:g}"
        return f"{wpm} words/min, your measured pace" if self.measured else f"{wpm} words/min, a default pace until yours is measured"


@dataclass(frozen=True)
class Rates:
    ai_usd_per_second: float
    ai_rate_checked: bool
    ai_versions_per_shot: int
    max_regenerations: int
    stock_usd_per_shot: float
    graphic_usd_per_shot: float


@dataclass(frozen=True)
class Estimates:
    pace: Pace
    rates: Rates


def load(paths: Paths) -> Estimates:
    config = _read_config(paths)
    return Estimates(pace=_pace(paths, config["pace"]["default_words_per_minute"]), rates=Rates(**config["costs"]))


def _read_config(paths: Paths) -> dict:
    try:
        with open(paths.estimates, "rb") as f:
            config = tomllib.load(f)
    except OSError as error:
        raise ConfigError(f"Cannot read the estimates config {paths.estimates}: {error}") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"The estimates config {paths.estimates} is not valid TOML: {error}") from error
    problems = []
    for section, keys in CONFIG_KEYS.items():
        values = config.get(section)
        if not isinstance(values, dict):
            problems.append(f"[{section}] is missing")
            continue
        for key, kind in keys.items():
            value = values.get(key)
            if not _has_type(value, kind):
                problems.append(f"[{section}] {key} is missing or not a {'true/false' if kind is bool else 'number'}")
            elif kind is not bool and value < 0:
                problems.append(f"[{section}] {key} cannot be negative")
        problems += [f"[{section}] unknown key {key}" for key in sorted(set(values) - set(keys))]
    if problems:
        raise ConfigError(f"The estimates config {paths.estimates} is wrong: " + "; ".join(problems) + ".")
    return config


def _has_type(value, kind) -> bool:
    """`kind` is bool, int, or (int, float); true and false are never numbers."""
    if kind is bool:
        return isinstance(value, bool)
    return isinstance(value, kind) and not isinstance(value, bool)


def words_per_minute(words: int, seconds: float) -> float:
    """A measured pace, to 0.1 words/min (0 for no time)."""
    return round(words * 60 / seconds, 1) if seconds > 0 else 0.0


def plausible(wpm: float) -> bool:
    low, high = PLAUSIBLE_PACE
    return low <= wpm <= high


def record_sample_pace(paths: Paths, recording: dict, words: int, seconds: float, at: str) -> float:
    """Write the Pace Sample's measurement (`recording` is its fingerprint) into speaking-pace.json,
    replacing any earlier sample, and return the pace future Timed Scripts use. The sample is that
    pace until a Narration has been measured; from then on the Narrations' pooled pace is, since a
    whole script read in a recording session predicts the next one better than a minute of reading."""
    wpm = words_per_minute(words, seconds)
    current = _read_measured(paths)
    sample = {"recording": recording, "words": words, "seconds": round(seconds, 3), "words_per_minute": wpm,
              "measured": at}
    if current.get("productions"):
        record = {**current, "sample": sample}
    else:
        record = {"words_per_minute": wpm, "measured": at, "words": words, "seconds": round(seconds, 3),
                  "productions": {}, "sample": sample}
    write_text_atomic(paths.speaking_pace, json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    return record["words_per_minute"]


def measured_sample(paths: Paths) -> dict | None:
    """The Pace Sample's last measurement in speaking-pace.json, if any."""
    sample = _read_measured(paths).get("sample")
    return sample if isinstance(sample, dict) else None


def _read_measured(paths: Paths) -> dict:
    if not paths.speaking_pace.exists():
        return {}
    try:
        current = json.loads(paths.speaking_pace.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(f"Cannot read the measured speaking pace {paths.speaking_pace}: {error}") from error
    if not isinstance(current, dict):
        raise ConfigError(f"{paths.speaking_pace} must hold a JSON object; found {type(current).__name__}.")
    return current


def record_measured_pace(paths: Paths, code: str, words: int, seconds: float, at: str) -> float | None:
    """Add one Production's measured Narration to speaking-pace.json and return the pace future
    Timed Scripts use: all measured Narration pooled (total words over total seconds), so one
    recording session does not swing the estimates. A re-measured Production replaces its
    earlier entry. An implausible measurement is left out, and None returned. A Pace Sample's
    measurement is kept beside them, no longer used."""
    wpm = words_per_minute(words, seconds)
    if not plausible(wpm):
        return None
    current = _read_measured(paths)
    productions = dict(current.get("productions") or {})
    productions[code] = {"words": words, "seconds": round(seconds, 3), "words_per_minute": wpm, "measured": at}
    total_words = sum(entry["words"] for entry in productions.values())
    total_seconds = sum(entry["seconds"] for entry in productions.values())
    pooled = round(total_words * 60 / total_seconds, 1)
    record = {
        "words_per_minute": pooled,
        "measured": at,
        "words": total_words,
        "seconds": round(total_seconds, 3),
        "productions": dict(sorted(productions.items())),
        **({"sample": current["sample"]} if "sample" in current else {}),
    }
    write_text_atomic(paths.speaking_pace, json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    return pooled


def _pace(paths: Paths, default_wpm: float) -> Pace:
    if not paths.speaking_pace.exists():
        return Pace(float(default_wpm), measured=False, basis=f"the default pace in {paths.estimates}")
    try:
        measured = json.loads(paths.speaking_pace.read_text(encoding="utf-8"))
        wpm = measured.get("words_per_minute")
    except (OSError, json.JSONDecodeError, AttributeError) as error:
        raise ConfigError(f"Cannot read the measured speaking pace {paths.speaking_pace}: {error}") from error
    low, high = PLAUSIBLE_PACE
    if isinstance(wpm, bool) or not isinstance(wpm, (int, float)) or not low <= wpm <= high:
        raise ConfigError(
            f"{paths.speaking_pace} must hold words_per_minute, a number from {low} to {high}; found {wpm!r}."
        )
    return Pace(float(wpm), measured=True, basis=_basis(paths, measured))


def _basis(paths: Paths, measured: dict) -> str:
    """Where a measured pace comes from: the Narrations pooled in it, else the Pace Sample."""
    productions, sample = measured.get("productions"), measured.get("sample")
    if isinstance(productions, dict) and productions:
        codes = sorted(productions)
        return "your Narration of " + (codes[0] if len(codes) == 1 else f"{', '.join(codes[:-1])} and {codes[-1]}")
    if isinstance(sample, dict):
        return f"your Pace Sample of {str(sample.get('measured'))[:10]}"
    return f"your measured pace in {paths.speaking_pace}"
