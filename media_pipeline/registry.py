"""The Production registry: the pipeline's record of Productions and handled Ideas.

Stored as JSON at <content root>/registry.json (see README.md, "Production
registry"). It is the only place a Production's state lives. In particular,
Script Approval is read only from here, never from a doc (ADR 0003).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from media_pipeline.files import write_text_atomic

RELEASE_APPROVAL = "Release Approval"  # the creator's second Gate: what a stage flags waits for it

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class Production:
    code: str
    question: str
    ideas: list[str]
    created: str
    script_approval: dict | None  # {"at": timestamp, "via": "/approve-script"} once recorded
    research: dict | None = None  # {"at", "sources"} once a Research Brief is written, or {"at", "parked"}
    script: dict | None = None  # {"at", "seconds", "flagged"} once a Timed Script is written
    narration: dict | None = None  # {"at", "recordings", "seconds", "unmatched", "words_per_minute"} once made
    master: dict | None = None  # {"at", "seconds", "music", "cuts"} once the Master is rendered
    shorts: dict | None = None  # {"at", "seconds", "music", "cuts", "flagged"} once the Shorts are rendered
    graphics: dict | None = None  # {"at", "built", "skipped"} once the chart and map Shots are built

    @property
    def script_approved(self) -> bool:
        return self.script_approval is not None


class Registry:
    def __init__(self, path: Path, data: dict):
        self._path = path
        self._data = data

    @classmethod
    def load(cls, path: Path) -> Registry:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = {"schema": SCHEMA_VERSION, "productions": {}, "ideas": {}}
        return cls(path, data)

    def save(self) -> None:
        write_text_atomic(self._path, json.dumps(self._data, indent=2, ensure_ascii=False) + "\n")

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

    def record_script_approval(self, code: str, at: str) -> None:
        """Record Script Approval. The `approve-script` CLI command is the only caller,
        and only the creator's /approve-script skill runs that (ADR 0003)."""
        self._data["productions"][code]["script_approval"] = {"at": at, "via": "/approve-script"}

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

    def record_master(self, code: str, at: str, seconds: float, music: dict, cuts: int, flagged: int) -> None:
        """The Master was rendered: its length, the music track it used ({"name", "sha256"}), how many
        sentences were cut to fit 7 minutes, and how many things wait for Release Approval (the cuts,
        a Master under 4 minutes, and a short answer ending after 30 s)."""
        self._data["productions"][code]["master"] = {"at": at, "seconds": seconds, "music": music, "cuts": cuts,
                                                     "flagged": flagged}

    def record_graphics(self, code: str, at: str, built: int, skipped: int) -> None:
        """The chart and map Shots were built: how many graphics, and how many Shots were skipped
        (each flagged for Release Approval)."""
        self._data["productions"][code]["graphics"] = {"at": at, "built": built, "skipped": skipped}

    def record_shorts(self, code: str, at: str, seconds: list[float], music: dict, cuts: int, flagged: int) -> None:
        """The 3 Shorts were rendered: their lengths, the music track they used ({"name", "sha256"}), how
        many sentences were cut to fit 60 seconds, and how many things wait for Release Approval (the
        cuts, and a Short outside 30 to 60 seconds)."""
        self._data["productions"][code]["shorts"] = {"at": at, "seconds": seconds, "music": music, "cuts": cuts,
                                                     "flagged": flagged}

    # The Style Guide

    def style_guide_approval(self) -> dict | None:
        """{"at", "via": "/approve-style-guide", "sha256"} of the approved text, or None."""
        return self._data.get("style_guide_approval")

    def record_style_guide_approval(self, at: str, sha256: str) -> None:
        """Record the creator's approval of the Style Guide text with this fingerprint. The
        `approve-style-guide` CLI command is the only caller, run only by the creator's
        /approve-style-guide skill (ADR 0003)."""
        self._data["style_guide_approval"] = {"at": at, "via": "/approve-style-guide", "sha256": sha256}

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
        record = self._data["productions"][code]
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
        )

    def _next_code(self) -> str:
        numbers = [_code_number(code) for code in self._data["productions"]]
        return f"P{max(numbers, default=0) + 1:03d}"


def _code_number(code: str) -> int:
    return int(code[1:])
