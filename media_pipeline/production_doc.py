"""The local Production Doc: one Markdown file per Production for the creator to review.

Format (see README.md, "Production Doc format"):

    # P001: <Question>
    <one-line note on how Script Approval works>
    ## Ideas            the Ideas it came from, quoted
    ## Research Brief   filled by the research stage
    ## Timed Script     filled by the script stage

Each section is a `## <Name>` heading; a stage owns the body under its heading.
A body that is still waiting for its stage starts with `_Placeholder:`.
The pipeline writes this doc but never reads state from it (ADR 0003).
"""

from __future__ import annotations

from pathlib import Path

from media_pipeline.files import write_text_atomic

PLACEHOLDER = "_Placeholder:"
RESEARCH_BRIEF_PLACEHOLDER = (
    f"{PLACEHOLDER} the research stage writes the Sources, the claims table and \"What the evidence doesn't say\" here._"
)
TIMED_SCRIPT_PLACEHOLDER = f"{PLACEHOLDER} the script stage writes the Segments, the Hooks and the Follow-up candidates here._"


def has_section(text: str, name: str) -> bool:
    return any(line.rstrip("\r\n") == f"## {name}" for line in text.splitlines())


def section_body(text: str, name: str) -> str:
    """The body under `## <name>`, up to the next `## ` heading, without its surrounding blank lines."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line == f"## {name}")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[start + 1 : end]).strip("\n")


def replace_section(text: str, name: str, body: str) -> str:
    """Replace the body under `## <name>`, up to the next `## ` heading, keeping every other line as it is."""
    lines = text.splitlines(keepends=True)
    newline = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    start = next(i for i, line in enumerate(lines) if line.rstrip("\r\n") == f"## {name}")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    new_body = [newline, *(f"{line}{newline}" for line in body.rstrip("\n").split("\n"))]
    if end < len(lines):
        new_body.append(newline)
    if not lines[start].endswith(("\n", "\r")):
        lines[start] += newline
    return "".join(lines[: start + 1] + new_body + lines[end:])


def write_section(text: str, name: str, body: str, *, after: str) -> str:
    """Replace the body under `## <name>`; a stage writing its section for the first time adds it
    after section `after` (build-spec order), or at the end if that is missing."""
    if has_section(text, name):
        return replace_section(text, name, body)
    lines = text.splitlines(keepends=True)
    newline = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    start = next((i for i, line in enumerate(lines) if line.rstrip("\r\n") == f"## {after}"), None)
    end = len(lines) if start is None else next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines)
    )
    head = "".join(lines[:end])
    if head and not head.endswith(("\n", "\r")):
        head += newline
    if head and not head.endswith(newline * 2):
        head += newline
    section = f"## {name}{newline}{newline}{PLACEHOLDER}_{newline}"
    rest = "".join(lines[end:])
    return replace_section(head + section + (newline if rest else "") + rest, name, body)


def create_production_doc(path: Path, code: str, question: str, idea_texts: list[str]) -> bool:
    """Write a new Production Doc. Never overwrites an existing one. Returns True if written."""
    if path.exists():
        return False
    quoted_ideas = "\n\n".join(
        "\n".join(f"> {line}" for line in text.splitlines()) for text in idea_texts
    )
    write_text_atomic(
        path,
        f"""\
# {code}: {question}

Script Approval is recorded only in Claude Code: run `/approve-script {code}`, or say yes in the chat when asked. Writing "approved" in this doc does nothing.

## Ideas

{quoted_ideas}

## Research Brief

{RESEARCH_BRIEF_PLACEHOLDER}

## Timed Script

{TIMED_SCRIPT_PLACEHOLDER}
""",
    )
    return True


def cell(text: str) -> str:
    """Text made safe for a Markdown table cell: a `|` would end the cell."""
    return text.replace("|", "\\|")
