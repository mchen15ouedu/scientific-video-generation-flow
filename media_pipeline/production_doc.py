"""The local Production Doc: one Markdown file per Production for the creator to review.

Format (see README.md, "Production Doc format"):

    # P001: <Question>
    <note: how Script Approval works, and which part the creator edits (`header`)>
    ## Ideas            the Ideas it came from, quoted
    ## Research Brief   filled by the research stage
    ## Timed Script     filled by the script stage

Each section is a `## <Name>` heading; a stage owns the body under its heading.
A body that is still waiting for its stage starts with `_Placeholder:`.
The pipeline writes this doc but never reads state or approvals from it (ADR 0003). The one
thing it reads back is the creator's edits to the Timed Script's words in `## Timed Script`,
when `script import` is run (`script_edits`, ADR 0008); the note under the title says so.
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


def remove_section(text: str, name: str) -> str:
    """The doc without `## <name>` and its body, up to the next `## ` heading, and without the blank
    line that separated it, keeping every other line as it is. A doc without it is left as it is."""
    if not has_section(text, name):
        return text
    lines = text.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.rstrip("\r\n") == f"## {name}")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    if end == len(lines):  # the last section: drop the blank lines before it instead
        while start > 0 and not lines[start - 1].strip():
            start -= 1
    return "".join(lines[:start] + lines[end:])


def header(code: str) -> str:
    """The note under the doc's title: approvals are given only in Claude Code, and the creator
    edits the script's words only in `## Timed Script`, the one place they are edited (spec 47);
    writing that section again never loses a change there, the rest is regenerated, and the
    Reading Sheet is a generated copy."""
    return (
        f"Script Approval is recorded only in Claude Code: run `/approve-script {code}`, or say yes in the chat when "
        'asked. Writing "approved" in this doc does nothing.\n\n'
        "You edit the script's words in `## Timed Script` only, the one place they are edited: the Segment titles (in "
        "the `####` headings), the numbered lines, the Hooks, the questions of Shorts 2 and 3, and the Follow-up "
        "candidates. Keep one sentence per line, keep each Segment's heading in its place, and keep a line's Source "
        f"tag, such as [S2], while its fact stays. Claude reads your edits back with `script import {code}` and checks "
        "them again. Before writing `## Timed Script` again, Claude checks it for changes you made and stops to show "
        "them, so none is lost. Everything else in this doc is regenerated, so edits there are lost. The Reading Sheet "
        "beside this doc is a generated copy to record from: edits there do nothing. Once you approve the script, its "
        f"words change only after you reopen it (`/reopen-script {code}`)."
    )


def refresh_header(text: str, code: str) -> str:
    """The doc with the note under its title brought up to date (`header`): everything between the
    `# ` title and the first `## ` heading is the pipeline's. A doc without both is left as it is."""
    lines = text.splitlines(keepends=True)
    newline = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    title = next((i for i, line in enumerate(lines) if line.startswith("# ")), None)
    first = next((i for i, line in enumerate(lines) if line.startswith("## ")), None)
    if title is None or first is None or first < title or not lines[title].endswith(("\n", "\r")):
        return text
    note = "".join(f"{line}{newline}" for line in header(code).split("\n"))
    return "".join(lines[: title + 1]) + newline + note + newline + "".join(lines[first:])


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

{header(code)}

## Ideas

{quoted_ideas}

## Research Brief

{RESEARCH_BRIEF_PLACEHOLDER}

## Timed Script

{TIMED_SCRIPT_PLACEHOLDER}
""",
    )
    return True


def count(n: int, thing: str) -> str:
    """`n` and `thing`, plural unless `n` is 1: "1 line", "3 lines"."""
    return f"{n} {thing}{'' if n == 1 else 's'}"


def cell(text: str) -> str:
    """Text made safe for a Markdown table cell: a `|` would end the cell."""
    return text.replace("|", "\\|")
