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

Script Approval is recorded only when you run `/approve-script {code}` in Claude Code. Writing "approved" in this doc does nothing.

## Ideas

{quoted_ideas}

## Research Brief

{PLACEHOLDER} the research stage writes the Sources, the claims table and "What the evidence doesn't say" here._

## Timed Script

{PLACEHOLDER} the script stage writes the Segments, the Hooks and the Follow-up candidates here._
""",
    )
    return True
