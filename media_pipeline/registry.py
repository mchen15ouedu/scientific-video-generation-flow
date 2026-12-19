"""The Production registry: the pipeline's record of Productions and handled Ideas.

Stored as JSON at <content root>/registry.json (see README.md, "Production
registry"). It is the only place a Production's state lives. In particular,
Script Approval is read only from here, never from a doc (ADR 0003).

Several commands may write it at once: the morning run, or two research agents on
different Productions. Each command loads the registry, changes it and saves. `save`
takes the registry lock, reads the file again and writes only what this command
changed since it loaded: each field of each Production, each Idea and each other
top-level entry is one piece. If another command saved a different value for one of
those pieces in between, `save` refuses and writes nothing. A new field needs nothing
here, since the merge works on whatever fields a record has.

A Gate command (approve-script, reopen-script, adopt-wording) records only on what it
checked: it passes the Productions its checks read to `save(checked=...)`, which refuses,
under the lock, if another command changed any of them since, even a field the Gate
doesn't change. So a Script Approval is never recorded on a Timed Script research cleared
meanwhile, nor a reopen after a Release Approval.

The lock is an OS lock on one byte of <registry>.lock beside the file. The OS
releases it when its process ends, so a command that crashes never leaves it held.
Tests start real processes to hold it, and shorten LOCK_TIMEOUT_SECONDS.
"""

from __future__ import annotations

import copy
import json
import os
import time
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from media_pipeline.errors import PipelineError
from media_pipeline.files import write_text_atomic

try:
    import msvcrt
except ImportError:  # not Windows
    msvcrt = None
    import fcntl

RELEASE_APPROVAL = "Release Approval"  # the creator's second Gate: what a stage flags waits for it
STALE = "stale"  # in a later stage's record: the number of the reopen whose saved Timed Script it was built from

SCHEMA_VERSION = 1

LOCK_TIMEOUT_SECONDS = 10.0  # seconds a save waits for the registry lock before it gives up
LOCK_POLL_SECONDS = 0.02  # seconds between tries for the registry lock


@dataclass(frozen=True)
class Production:
    code: str
    question: str
    ideas: list[str]
    created: str
    script_approval: dict | None  # {"at", "via": "/approve-script"} or {"at", "via": "chat", "quote"} once recorded
    research: dict | None = None  # {"at", "sources"} once a Research Brief is written, or {"at", "parked"}
    script: dict | None = None  # {"at", "seconds", "flagged"} once a Timed Script is written
    narration: dict | None = None  # {"at", "recordings", "seconds", "unmatched", "words_per_minute"} once made
    master: dict | None = None  # {"at", "seconds", "music", "flagged"} once the Master is rendered
    shorts: dict | None = None  # {"at", "seconds", "music", "flagged"} once the Shorts are rendered
    graphics: dict | None = None  # {"at", "built", "skipped"} once the chart and map Shots are built
    reopened: list[dict] = field(default_factory=list)  # each reopen: {"at", "via", "reason", "approval"}, oldest first
    adopted: list[dict] = field(default_factory=list)  # each adoption of spoken wording: {"at", "via", "lines"}, oldest first
    release_copy: dict | None = None  # {"at", "videos", "master_url", "flagged"} once the Release copy is written
    release_approval: dict | None = None  # not written yet: ticket 17's `release` records it
    published: dict | None = None  # not written yet: ticket 17 records it once a Publication is live
    niche: str | None = None  # the niche the last Trend check put it in (spec 59), free text

    @property
    def script_approved(self) -> bool:
        return self.script_approval is not None

    @property
    def released(self) -> bool:
        """Whether Release Approval was given or anything was published: then the Timed Script
        can't be reopened."""
        return self.release_approval is not None or self.published is not None


class Registry:
    def __init__(self, path: Path, data: dict):
        self._path = path
        self._data = data
        self._loaded = copy.deepcopy(data)  # the registry as this command read it

    @classmethod
    def load(cls, path: Path) -> Registry:
        return cls(path, _read(path))

    def save(self, *, checked: Iterable[Production] = ()) -> None:
        """Write this command's changes into the registry as it is now, keeping every change
        another command saved since this one loaded it. `checked`: the Productions a Gate's
        checks read, as read; if another command changed any of them since, nothing is written."""
        with _locked(self._path):
            current = _read(self._path)
            moved = [production.code for production in checked
                     if Registry(self._path, current).get(production.code) != production]
            if moved:
                raise PipelineError(
                    f"Another command changed {', '.join(moved)} while this one checked it. Run the command again: "
                    "it checks the registry as it is now. Nothing recorded."
                )
            merged = _merge(self._loaded, self._data, current)
            write_text_atomic(self._path, json.dumps(merged, indent=2, ensure_ascii=False) + "\n")
        self._data = merged
        self._loaded = copy.deepcopy(merged)

    # Productions

    def productions(self) -> list[Production]:
        return [self._production(code) for code in sorted(self._data["productions"], key=_code_number)]

    def get(self, code: str) -> Production | None:
        return self._production(code) if code in self._data["productions"] else None

    def add_production(self, question: str, idea_ids: list[str], idea_texts: dict[str, str], at: str) -> str:
        code = self._next_code()
        self._data["productions"][code] = {
            "question": question,
            "ideas": list(idea_ids),
            "created": at,
            "script_approval": None,
        }
        for idea in idea_ids:
            record = self._data["ideas"].setdefault(idea, {"text": idea_texts[idea], "handled": at})
            record.setdefault("productions", []).append(code)
        return code

    def record_script_approval(self, code: str, at: str, given: dict) -> None:
        """Record Script Approval, with how the creator gave it (`gates.approval_given`). The
        `approve-script` CLI command is the only caller, run for the creator's /approve-script or
        their own yes in chat (ADR 0003)."""
        self._data["productions"][code]["script_approval"] = {"at": at, **given}

    def reopen_script(self, code: str, entry: dict) -> None:
        """Clear Script Approval and keep the reopen in the Production's history: `entry` is
        {"at", "via" (and "quote"), "reason", "approval": the approval cleared}. The `reopen-script`
        and `adopt-wording` CLI commands are the only callers, run for the creator's /reopen-script or
        /adopt-wording or their own message in chat (ADR 0003, ADR 0006, ADR 0007)."""
        record = self._data["productions"][code]
        record["script_approval"] = None
        record["reopened"] = [*record.get("reopened", []), entry]

    def adopt_wording(self, code: str, entry: dict) -> None:
        """Keep an adoption of the creator's spoken wording in the Production's history (`entry` is
        {"at", "via" (and "quote"), "lines": [{"line", "from", "to"}]}). The adoption clears Script
        Approval as a reopen does (`reopen_script`, called with it). The `adopt-wording` CLI command
        is the only caller, run for the creator's /adopt-wording or their own message in chat
        (ADR 0003, ADR 0007)."""
        record = self._data["productions"][code]
        record["adopted"] = [*record.get("adopted", []), entry]

    def mark_stale(self, code: str, stage: str, reopen: int) -> None:
        """Mark a later stage's record (`graphics`, `narration`, `master`, `shorts`) stale: built
        from the Timed Script saved at reopen number `reopen`. The stage's next run replaces its
        record, which clears the mark."""
        self._data["productions"][code][stage][STALE] = reopen

    def clear_stale(self, code: str, stage: str) -> None:
        """Nothing the stage's output uses changed in the Timed Script approved again."""
        self._data["productions"][code][stage].pop(STALE, None)

    def record_research(self, code: str, at: str, sources: int) -> None:
        self._data["productions"][code]["research"] = {"at": at, "sources": sources}

    def park_research(self, code: str, at: str, reason: str) -> None:
        """The research stage Parked this Production's Question: the evidence can't support it."""
        self._data["productions"][code]["research"] = {"at": at, "parked": reason}

    def record_script(self, code: str, at: str, seconds: float, flagged: int) -> None:
        """A Timed Script was written: its estimated length and how many sentences it flags."""
        self._data["productions"][code]["script"] = {"at": at, "seconds": seconds, "flagged": flagged}

    def clear_script(self, code: str) -> None:
        """The Timed Script no longer stands: its research changed before Script Approval."""
        self._data["productions"][code].pop("script", None)

    def record_narration(
        self, code: str, at: str, recordings: list[dict], seconds: float, unmatched: int, words_per_minute: float
    ) -> None:
        """Clean Narration was made from these recordings ({"name", "sha256"} each): its length
        over all Segments, how many lines were not found, and the speaking pace measured."""
        self._data["productions"][code]["narration"] = {
            "at": at,
            "recordings": recordings,
            "seconds": seconds,
            "unmatched": unmatched,
            "words_per_minute": words_per_minute,
        }

    def record_master(self, code: str, at: str, seconds: float, music: dict, flagged: int) -> None:
        """The Master was rendered: its length, the music track it used ({"name", "sha256"}), and how many
        things wait for Release Approval (a Master outside 4 to 7 minutes, a short answer ending after
        30 s, Shots showing a title card)."""
        self._data["productions"][code]["master"] = {"at": at, "seconds": seconds, "music": music,
                                                     "flagged": flagged}

    def record_graphics(self, code: str, at: str, built: int, skipped: int) -> None:
        """The chart and map Shots were built: how many graphics, and how many Shots were skipped
        (each flagged for Release Approval)."""
        self._data["productions"][code]["graphics"] = {"at": at, "built": built, "skipped": skipped}

    def record_shorts(self, code: str, at: str, seconds: list[float], music: dict, flagged: int) -> None:
        """The 3 Shorts were rendered: their lengths, the music track they used ({"name", "sha256"}), and
        how many things wait for Release Approval (a Short outside 30 to 60 seconds, Shots showing a
        title card)."""
        self._data["productions"][code]["shorts"] = {"at": at, "seconds": seconds, "music": music,
                                                     "flagged": flagged}

    def record_release_copy(self, code: str, at: str, videos: int, master_url: str | None, flagged: int) -> None:
        """The Release copy was written (spec 57): how many videos it describes, the Master's URL the
        Shorts link to (None: not uploaded yet), and how many chapter rules it flags for Release Approval."""
        self._data["productions"][code]["release_copy"] = {"at": at, "videos": videos, "master_url": master_url,
                                                           "flagged": flagged}

    def record_niche(self, code: str, niche: str) -> None:
        """The Trend check put this Production in `niche` (spec 59): free text, reused by later checks."""
        self._data["productions"][code]["niche"] = niche

    # The Trend check

    def trend_check(self) -> dict | None:
        """The last Trend check: {"at", "bests": {niche: code}, "next", "reason"}, or None."""
        return copy.deepcopy(self._data.get("trend_check"))

    def record_trend_check(self, at: str, bests: dict[str, str], next_code: str, reason: str) -> None:
        """A Trend check compared the Productions waiting for research within each niche: the best of
        each, and the one to research next with why. Replaces the last one."""
        self._data["trend_check"] = {"at": at, "bests": dict(bests), "next": next_code, "reason": reason}

    # The Style Guide

    def style_guide_approval(self) -> dict | None:
        """{"at", "via", "sha256"} of the approved text, `via` being "/approve-style-guide" or
        "chat" (then with the creator's "quote"), or None."""
        return self._data.get("style_guide_approval")

    def record_style_guide_approval(self, at: str, sha256: str, given: dict) -> None:
        """Record the creator's approval of the Style Guide text with this fingerprint, with how
        they gave it (`gates.approval_given`). The `approve-style-guide` CLI command is the only
        caller, run for the creator's /approve-style-guide or their own yes in chat (ADR 0003)."""
        self._data["style_guide_approval"] = {"at": at, **given, "sha256": sha256}

    # Ideas

    def is_handled(self, idea_id: str) -> bool:
        return idea_id in self._data["ideas"]

    def idea_text(self, idea_id: str) -> str:
        return self._data["ideas"][idea_id]["text"]

    def park(self, idea_id: str, text: str, reason: str, at: str) -> None:
        self._data["ideas"][idea_id] = {"text": text, "handled": at, "parked": reason}

    def idea_outcome(self, idea_id: str) -> dict:
        """{"parked": reason} or {"productions": [codes]} for a handled Idea."""
        record = self._data["ideas"][idea_id]
        if "parked" in record:
            return {"parked": record["parked"]}
        return {"productions": list(record["productions"])}

    # Internals

    def _production(self, code: str) -> Production:
        """The Production as the registry holds it now: a copy, so a later change to the registry
        never shows in it, and a Gate can tell what it checked (`save(checked=...)`)."""
        record = copy.deepcopy(self._data["productions"][code])
        return Production(
            code,
            record["question"],
            list(record["ideas"]),
            record["created"],
            record["script_approval"],
            record.get("research"),
            record.get("script"),
            record.get("narration"),
            record.get("master"),
            record.get("shorts"),
            record.get("graphics"),
            reopened=list(record.get("reopened", [])),
            adopted=list(record.get("adopted", [])),
            release_copy=record.get("release_copy"),
            release_approval=record.get("release_approval"),
            published=record.get("published"),
            niche=record.get("niche"),
        )

    def _next_code(self) -> str:
        numbers = [_code_number(code) for code in self._data["productions"]]
        return f"P{max(numbers, default=0) + 1:03d}"


def _code_number(code: str) -> int:
    return int(code[1:])


# Reading and saving the file


def _read(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"schema": SCHEMA_VERSION, "productions": {}, "ideas": {}}


@contextmanager
def _locked(path: Path):
    """Hold the registry's lock: an OS lock on one byte of <registry>.lock, which the OS
    releases when its process ends, so a command that crashes never leaves it held."""
    lock = path.with_name(path.name + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    handle = os.open(lock, os.O_RDWR | os.O_CREAT)
    try:
        deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
        while not _try_lock(handle):
            if time.monotonic() >= deadline:
                raise PipelineError(
                    f"Could not save the registry: another command held its lock ({lock}) for "
                    f"{LOCK_TIMEOUT_SECONDS:g} s. Let that command finish, or stop it if it hangs, then run "
                    "this one again. Nothing recorded."
                )
            time.sleep(LOCK_POLL_SECONDS)
        try:
            yield
        finally:
            _unlock(handle)
    finally:
        os.close(handle)


def _try_lock(handle: int) -> bool:
    try:
        if msvcrt:
            os.lseek(handle, 0, os.SEEK_SET)
            msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(handle: int) -> None:
    if msvcrt:
        os.lseek(handle, 0, os.SEEK_SET)
        msvcrt.locking(handle, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(handle, fcntl.LOCK_UN)


_ABSENT = object()  # a merge unit that is not in the registry


def _merge(loaded: dict, mine: dict, current: dict) -> dict:
    """`current` with every merge unit this command changed since `loaded` set to its value in
    `mine`, refused if another command changed one of those units in between."""
    before, after, now_units = _units(loaded), _units(mine), _units(current)
    merged = copy.deepcopy(current)
    clashes = []
    for unit in [*after, *(unit for unit in before if unit not in after)]:
        value, was = after.get(unit, _ABSENT), before.get(unit, _ABSENT)
        if value == was or value == now_units.get(unit, _ABSENT):
            continue
        if now_units.get(unit, _ABSENT) != was:
            clashes.append(_name(unit))
            continue
        _set(merged, unit, value)
    if clashes:
        raise PipelineError(
            "Another command changed the registry while this one ran, and both changed "
            + ", ".join(clashes)
            + ". Run the command again: it starts from the registry as it is now. Nothing recorded."
        )
    return merged


def _name(unit: tuple) -> str:
    if unit[0] == "productions":
        return f"{unit[1]} {unit[2]}"
    if unit[0] == "ideas":
        return f"Idea {unit[1]}"
    return unit[0]


def _units(data: dict) -> dict[tuple, object]:
    """The registry split into the pieces a merge keeps or takes whole: each field of each
    Production, each Idea record, and each other top-level entry."""
    units: dict[tuple, object] = {}
    for key, value in data.items():
        if key == "productions":
            for code, record in value.items():
                for field, field_value in record.items():
                    units[("productions", code, field)] = field_value
        elif key == "ideas":
            for idea, record in value.items():
                units[("ideas", idea)] = record
        else:
            units[(key,)] = value
    return units


def _set(data: dict, unit: tuple, value) -> None:
    *parents, last = unit
    for key in parents:
        data = data.setdefault(key, {})
    if value is _ABSENT:
        data.pop(last, None)
    else:
        data[last] = copy.deepcopy(value)
