"""Helpers that bring P001 to the render stage: Script Approval, clean Narration, music."""

from __future__ import annotations

import json
from pathlib import Path

from fake_narration import Speech, write_silent_wav
from narration_samples import approved_p001, drop, read_everything
from samples import doc_of, sections

REPO_BRAND = Path(__file__).resolve().parent.parent / "brand" / "brand.json"


def narrated_p001(workspace, openalex, narration_tools, speech: Speech | None = None) -> dict:
    """P001 has Script Approval and clean Narration made from one reading of every line
    (`speech` sets the reading's pace). Returns narration.json."""
    approved_p001(workspace, openalex)
    drop(workspace, narration_tools, "P001-narration.m4a", read_everything(workspace, speech))
    result = workspace.run("narration", "process", "P001")
    assert result.exit_code == 0, result.err
    return narration_record(workspace)


def narration_record(workspace, code: str = "P001") -> dict:
    return json.loads((workspace.content / "productions" / code / "narration.json").read_text(encoding="utf-8"))


def length_flags(flags: list[str]) -> list[str]:
    """A render's flags about length, without the flag for Shots showing a title card (no scene yet)."""
    return [flag for flag in flags if "show a title card" not in flag]


def music_drop(workspace) -> Path:
    return workspace.media / "music-drop"


def drop_music(workspace, name: str = "P001-calm-river.mp3", seconds: float = 2.0) -> Path:
    """The creator puts a track named after the Production in the Music Drop."""
    path = music_drop(workspace) / name
    write_silent_wav(path, seconds)
    return path


def brand_file(workspace, style: str) -> Path:
    """A copy of the repo's brand.json in which the creator chose `style`."""
    brand = json.loads(REPO_BRAND.read_text(encoding="utf-8"))
    brand["chosen"] = {"name": "H2Why", "handle": "h2why", "style": style, "chosen_on": "2026-12-01"}
    path = workspace.root / "brand.json"
    path.write_text(json.dumps(brand), encoding="utf-8")
    return path


def master_record(workspace, code: str = "P001") -> dict:
    return json.loads((workspace.content / "productions" / code / "master.json").read_text(encoding="utf-8"))


def master_section(workspace, code: str = "P001") -> str:
    return sections(doc_of(workspace, code))["Master"]


def master_folder(workspace, code: str = "P001") -> Path:
    return workspace.media / "productions" / code / "master"


def volume_at(music: dict, t: float) -> float:
    """The music's level in dB at `t` seconds, read from the timeline's volume points the way
    the Remotion project reads them: straight lines between points."""
    points = music["volume"]
    if t <= points[0]["t"]:
        return points[0]["db"]
    for a, b in zip(points, points[1:]):
        if t <= b["t"]:
            return b["db"] if b["t"] == a["t"] else a["db"] + (b["db"] - a["db"]) * (t - a["t"]) / (b["t"] - a["t"])
    return points[-1]["db"]
