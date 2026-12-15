"""Helpers that bring P001 to the Narration stage and drop recordings for it."""

from __future__ import annotations

import json
from pathlib import Path

from fake_narration import Speech, write_silent_wav
from research_samples import valid_brief
from samples import doc_of, sections
from script_samples import approve_style_guide, researched_p001, valid_script, write_file, write_script


def approved_p001(workspace, openalex):
    """P001 has its Research Brief, its Timed Script (valid_script) and Script Approval."""
    researched_p001(workspace, openalex)
    approve_style_guide(workspace)
    assert write_script(workspace, valid_script()).exit_code == 0
    assert workspace.run("approve-script", "P001").exit_code == 0


def drop_folder(workspace) -> Path:
    return workspace.media / "narration-drop"


def timed_lines(workspace, code: str = "P001") -> list[dict]:
    """Every line the creator records, in script order: the Segments' lines, then the Hooks."""
    record = json.loads((workspace.content / "productions" / code / "timed-script.json").read_text(encoding="utf-8"))
    lines = [line for segment in record["segments"] for line in segment["lines"]]
    return lines + [short["hook"] for short in record["shorts"]]


def text_of(workspace, line_id: str) -> str:
    return next(line["text"] for line in timed_lines(workspace) if line["id"] == line_id)


def research_p002(workspace):
    """P002 gets the same sample Research Brief (the sample works are already in the fake OpenAlex)."""
    result = workspace.run("research", "write", "P002", write_file(workspace, "brief.json", json.dumps(valid_brief())))
    assert result.exit_code == 0, result.err


def approve_p002(workspace):
    """P002 gets the sample Research Brief and Timed Script, and Script Approval."""
    research_p002(workspace)
    assert write_script(workspace, valid_script(), "P002").exit_code == 0
    assert workspace.run("approve-script", "P002").exit_code == 0


def read_everything(workspace, speech: Speech | None = None, skip: tuple[str, ...] = (), code: str = "P001") -> Speech:
    """The creator reads every line once, in order, leaving out `skip`."""
    speech = speech or Speech()
    for line in timed_lines(workspace, code):
        if line["id"] not in skip:
            speech.say(line["text"])
    return speech


def drop(workspace, tools, name: str, speech: Speech, hum: int = 0, voice: list[tuple[float, float]] = ()) -> Path:
    """Put a recording in the Narration Drop, and tell the fake WhisperX what it hears in it.
    The audio itself is a steady hum of amplitude `hum` (0: silence), loud over each `voice`
    stretch, as where the creator speaks but Whisper timed no word."""
    path = drop_folder(workspace) / name
    write_silent_wav(path, speech.seconds, hum=hum, voice=voice)
    tools.hears(name, speech.words)
    return path


def narration_record(workspace, code: str = "P001") -> dict:
    return json.loads((workspace.content / "productions" / code / "narration.json").read_text(encoding="utf-8"))


def narrated_line(record: dict, line_id: str) -> dict:
    parts = record["segments"] + record["hooks"]
    return next(line for part in parts for line in part["lines"] if line["id"] == line_id)


def part(record: dict, part_id: str) -> dict:
    return next(p for p in record["segments"] + record["hooks"] if p["id"] == part_id)


def media_folder(workspace, code: str = "P001") -> Path:
    return workspace.media / "productions" / code / "narration"


def narration_section(workspace, code: str = "P001") -> str:
    return sections(doc_of(workspace, code))["Narration"]
