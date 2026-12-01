"""Inputs to the Timed Script's length and cost estimates.

- The speaking pace: the creator's measured pace from <content root>/speaking-pace.json
  (`{"words_per_minute": 152.4, ...}`, written by the Narration stage), or the
  default pace from the config until one has been measured.
- The cost rates: config/estimates.toml, the one place they live.
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass

from media_pipeline.errors import ConfigError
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


def _pace(paths: Paths, default_wpm: float) -> Pace:
    if not paths.speaking_pace.exists():
        return Pace(float(default_wpm), measured=False)
    try:
        wpm = json.loads(paths.speaking_pace.read_text(encoding="utf-8")).get("words_per_minute")
    except (OSError, json.JSONDecodeError, AttributeError) as error:
        raise ConfigError(f"Cannot read the measured speaking pace {paths.speaking_pace}: {error}") from error
    low, high = PLAUSIBLE_PACE
    if isinstance(wpm, bool) or not isinstance(wpm, (int, float)) or not low <= wpm <= high:
        raise ConfigError(
            f"{paths.speaking_pace} must hold words_per_minute, a number from {low} to {high}; found {wpm!r}."
        )
    return Pace(float(wpm), measured=True)
