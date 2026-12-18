"""The Style Guide: the creator-approved rules every Timed Script follows.

Claude drafts it once inside the /style-guide skill; `write_draft` checks the
draft and writes it to <content root>/style-guide.md for the creator to edit.
It is used only once the creator has approved that exact text, with their own
/approve-style-guide command or their own yes in chat (`gate`, ADR 0003), which
records its fingerprint in the registry. An edit after approval needs a new approval.
"""

from __future__ import annotations

import hashlib

from media_pipeline.errors import PipelineError
from media_pipeline.files import read_text_exact, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.registry import Registry

TITLE = "# Style Guide"
# Each rule the draft must cover: its `## ` heading -> what the section says.
RULES = {
    # The creator's decision of 2026-12-02 (docs/build-spec.md, "Channel format").
    "Voice": (
        "a curious narrator talking to 'you', in the storytelling manner of the Zenn channel; "
        "facts carry the video; no creator credentials or personal story"
    ),
    "Reading level": "about a 9th-grade reading level",
    "Analogies": "one analogy or local example per Segment",
    "Numbers": "numbers rounded, always with units",
    "No clickbait": "no clickbait superlatives",
    "Uncertainty": (
        "honest about uncertainty: facts and hypotheses always sound different, "
        "a plain statement with its Source against a marked hypothesis; "
        # Spec 36: the conjecture each evidence Segment ends on.
        "a conjecture is marked as one (\"Our conjecture: ...\") and names the Sources it rests on"
    ),
    # Spec 38: the belief the evidence overturns, which the video sets up, corrects and closes on.
    "Reveal": (
        "every video flips one belief a viewer likely holds, framed as the viewer's own assumption (\"you'd think\"), "
        "never \"most people think\" unless a survey is its Source; set it up early, often in the opening scene; "
        "land the correction in a few short lines of its own, with a callback, at the evidence's own size; close on "
        "it as the "
        "takeaway a viewer would repeat to a friend"
    ),
    "Closing takeaway": "one closing takeaway: the Reveal",
    "Structure": (
        # The creator's decision of 2026-12-16 ("Stakes, then Question") and spec 36's chain of questions.
        "an opening on the stakes, then the Question, and the short answer within 30 s (about 75 words in all); "
        "evidence Segments form a chain of questions: each title is a question that follows from the previous "
        "answer, its first line asks it, it answers it with Sources, and it ends on a marked conjecture "
        "(\"Our conjecture: ...\"); \"what we don't know yet\"; a tease of the Follow-up Questions"
    ),
}


MAX_WORDS = 500  # one page


def write_draft(paths: Paths, text: str) -> dict:
    """Write the first draft. Never overwrites a Style Guide, which may hold the creator's edits."""
    if paths.style_guide.exists():
        raise PipelineError(
            f"{paths.style_guide} already exists, and it may hold the creator's edits. Nothing written. "
            "To start again from a fresh draft, the creator deletes it first."
        )
    found = check_draft(text)
    if found:
        raise PipelineError("Style Guide draft refused:\n  - " + "\n  - ".join(found) + "\nNothing written.")
    write_text_atomic(paths.style_guide, text)
    return {"path": str(paths.style_guide), "words": _word_count(text)}


def check_draft(text: str) -> list[str]:
    """Every rule the draft breaks: its title, each rule's section, and its length."""
    found = []
    if not text.startswith(TITLE + "\n"):
        found.append(f"The draft must start with the title '{TITLE}'.")
    bodies = _sections(text)
    for heading, says in RULES.items():
        if not bodies.get(heading, "").strip():
            found.append(f"'## {heading}' is missing or empty; it must say: {says}.")
    words = _word_count(text)
    if words > MAX_WORDS:
        found.append(f"The draft has {words} words; a Style Guide fits on one page, {MAX_WORDS} words at most.")
    return found


def gate(paths: Paths) -> dict:
    """Whether the Style Guide may be used: it exists, and the creator approved this exact text.

    Approval is read only from the registry, never from the guide itself (ADR 0003).
    """
    approval = Registry.load(paths.registry).style_guide_approval()
    exists = paths.style_guide.exists()
    changed = bool(exists and approval and approval["sha256"] != fingerprint(read_text_exact(paths.style_guide)))
    ready = bool(exists and approval and not changed)
    if not exists:
        next_step = "Draft the Style Guide with the /style-guide skill."
    elif not approval:
        next_step = (f"The creator reviews and edits {paths.style_guide}, then approves it: "
                     "/approve-style-guide, or a yes in chat.")
    elif changed:
        next_step = (f"{paths.style_guide} changed after it was approved; the creator approves it again: "
                     "/approve-style-guide, or a yes in chat.")
    else:
        next_step = "Ready: Timed Scripts follow this Style Guide."
    return {
        "path": str(paths.style_guide),
        "exists": exists,
        "approved": approval is not None,
        "approval": approval,
        "changed_since_approval": changed,
        "ready": ready,
        "next": next_step,
        "rules": {f"## {heading}": says for heading, says in RULES.items()},
        "max_words": MAX_WORDS,
    }


def approve(paths: Paths, at: str, given: dict) -> str:
    """Record the creator's approval of the Style Guide as it is now, with how they gave it
    (`gates.approval_given`). Returns a line for the creator."""
    if not paths.style_guide.exists():
        raise PipelineError(f"No Style Guide at {paths.style_guide} to approve; draft it first with /style-guide.")
    sha256 = fingerprint(read_text_exact(paths.style_guide))
    registry = Registry.load(paths.registry)
    current = registry.style_guide_approval()
    if current and current["sha256"] == sha256:
        return f"The Style Guide already has your approval (recorded {current['at']}): {paths.style_guide}"
    registry.record_style_guide_approval(at, sha256, given)
    registry.save()
    return f"Style Guide approved: {paths.style_guide}. Timed Scripts now follow it."


def fingerprint(text: str) -> str:
    """SHA-256 of the guide's text, ignoring the line endings an editor may change."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _word_count(text: str) -> int:
    return sum(1 for token in text.split() if any(char.isalnum() for char in token))


def _sections(text: str) -> dict[str, str]:
    """`## Heading` -> its body."""
    bodies: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            bodies[current] = []
        elif current is not None:
            bodies[current].append(line)
    return {heading: "\n".join(lines) for heading, lines in bodies.items()}
