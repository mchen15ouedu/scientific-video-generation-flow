"""The local Idea Inbox: a Markdown file only the creator writes Ideas into.

Format (see README.md, "Idea Inbox format"):

- One Idea per paragraph; Ideas are separated by blank lines.
- Headings (`#`) and HTML comments (`<!-- -->`) are not Ideas.
- A line starting with `> pipeline:` is a status line, written by the pipeline
  directly under the Idea it belongs to. An Idea with a status line is handled.
- A `## Follow-ups` heading ends the Ideas; nothing below it is an Idea.

The pipeline never changes the creator's text. Its only edit is inserting
status lines.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

STATUS_PREFIX = "> pipeline:"
FOLLOW_UPS_HEADING = "follow-ups"


@dataclass(frozen=True)
class Idea:
    id: str
    text: str
    has_status: bool
    last_line: int  # index of the Idea's last line in the file


def idea_id(text: str) -> str:
    """Stable ID from the Idea's words, so re-reads find the same Idea."""
    normalized = " ".join(text.split())
    return "I-" + hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:8]


def read_ideas(inbox_text: str) -> list[Idea]:
    ideas: list[Idea] = []
    paragraph: list[tuple[int, str]] = []
    in_comment = False

    def flush(has_status: bool) -> None:
        if paragraph:
            text = "\n".join(line for _, line in paragraph)
            ideas.append(Idea(idea_id(text), text, has_status, paragraph[-1][0]))
            paragraph.clear()

    for index, raw in enumerate(inbox_text.splitlines()):
        line = raw.lstrip("﻿").strip()
        if in_comment:
            in_comment = "-->" not in line
            continue
        if line.startswith("<!--"):
            flush(False)
            in_comment = "-->" not in line
            continue
        if line.startswith("#"):
            flush(False)
            if line.lstrip("#").strip().lower() == FOLLOW_UPS_HEADING:
                break
            continue
        if line.startswith(STATUS_PREFIX):
            flush(True)
            continue
        if not line:
            flush(False)
            continue
        paragraph.append((index, line))
    flush(False)
    return ideas


def add_status_lines(inbox_text: str, statuses: dict[str, str]) -> str:
    """Insert `> pipeline: <status>` under each Idea that has none yet.

    `statuses` maps Idea ID to status text. Only lines are inserted; every
    existing character, line ending included, is kept.
    """
    lines = inbox_text.splitlines(keepends=True)
    newline = _newline_of(lines)
    inserts = [
        (idea.last_line, f"{STATUS_PREFIX} {statuses[idea.id]}{newline}")
        for idea in read_ideas(inbox_text)
        if not idea.has_status and idea.id in statuses
    ]
    for last_line, status_line in sorted(inserts, reverse=True):
        if lines[last_line] == lines[last_line].splitlines()[0]:  # last line of file, no line ending
            lines[last_line] += newline
        lines.insert(last_line + 1, status_line)
    return "".join(lines)


def _newline_of(lines: list[str]) -> str:
    for line in lines:
        if line.endswith("\r\n"):
            return "\r\n"
        if line.endswith("\n"):
            return "\n"
    return "\n"
