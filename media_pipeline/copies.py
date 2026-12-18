"""The copies of the script's words: one the creator edits, the rest generated, each with a stored hash.

The creator edits the script's words in one place: the Production Doc's `## Timed Script` (the
creator, 2026-12-16: "Production Doc"; ADR 0008). `script import` reads them back into
timed-script.json, the record every stage reads. Every other copy of the words is generated
from that record, read-only, and says so at its top: the rest of `## Timed Script`, and the
Reading Sheet (`reading_sheet`). No other copy is made.

Nothing the creator types is lost silently. Each time the pipeline writes a generated copy it
stores the copy's hash in copies.json beside the doc (`paths.copies_record`): the sha256 of the
whole text and of each line, as written (`remember`). Before it writes the copy again,
`changes` compares the copy with its hash. A copy changed since it was written holds lines the
creator typed (lines not in it as written) or removed. Writing the new text over it would lose
each typed line the new text lacks, and bring back each removed line the new text has. The
writer then stops and shows them, writing nothing: `script_edits.keep` for the doc,
`reading_sheet.prepare` for the sheet.

Lines are compared without the spaces around them, and blank lines are skipped, so a line
ending or a blank line an editor or OneDrive changed is not an edit. A copy written before
hashes were stored has none: `changes` returns None, and the doc's words are then compared with
the Timed Script instead (`script_edits.pending`).

The Release copy's text files (spec 57) are kept the same way: the Package stage writes one per
video, its title and description, the creator may edit them (the files' copy is what ticket 16 uploads), and
`release_copy` stops rather than write over their changes (`description`).

No seam of its own: the record is read and written through `files`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

from media_pipeline.clock import now
from media_pipeline.files import read_record, write_text_atomic
from media_pipeline.paths import Paths

SCHEMA_VERSION = 1
DOC = "production-doc.md ## Timed Script"  # the doc's `## Timed Script` body, the one copy the creator edits
SHEET = "reading-sheet.md"  # the Reading Sheet, without the stale banner a reopen puts on top
LINE_HASH = 16  # hex digits of a line's sha256 kept: plenty to tell one copy's lines apart


def description(video: str) -> str:
    """The name of one video's text file, its title and description (spec 57), which the creator may
    edit too."""
    return f"descriptions/{video}.txt"


def remember(paths: Paths, code: str, name: str, text: str) -> None:
    """Store the hash of a copy the pipeline just wrote: `name` is DOC, SHEET or a `description`."""
    path = paths.copies_record(code)
    record = read_record(path, f"{code}'s copies record", schema=SCHEMA_VERSION) if path.exists() else {
        "schema": SCHEMA_VERSION, "copies": {}}
    record["copies"][name] = {"written": now(), "sha256": _sha(text),
                              "lines": sorted({_line_hash(line) for line in _lines(text)})}
    write_text_atomic(path, json.dumps(record, indent=2, ensure_ascii=False) + "\n")


def changes(paths: Paths, code: str, name: str, current: str, new: str,
            ignore: Callable[[str], bool] | None = None) -> dict | None:
    """What writing `new` over a copy now holding `current` would undo of the changes made to it
    since it was written: {"changed": whether it changed at all, "typed": the lines typed there
    that `new` lacks, "removed": the lines removed there that `new` brings back}. Lines `ignore`
    picks are left out. None when no hash is stored for the copy."""
    path = paths.copies_record(code)
    entry = read_record(path, f"{code}'s copies record", schema=SCHEMA_VERSION)["copies"].get(name) if (
        path.exists()) else None
    if entry is None:
        return None
    if _sha(current) == entry["sha256"]:
        return {"changed": False, "typed": [], "removed": []}
    written, mine, theirs = set(entry["lines"]), _lines(current), _lines(new)
    kept = {_line_hash(line) for line in mine}
    typed = [line for line in mine if _line_hash(line) not in written and line not in theirs]
    removed = [line for line in theirs if _line_hash(line) in written and _line_hash(line) not in kept]
    picked = ignore or (lambda line: False)
    return {"changed": True, "typed": [line for line in dict.fromkeys(typed) if not picked(line)],
            "removed": [line for line in dict.fromkeys(removed) if not picked(line)]}


def difference(copy: str, line: str | None, says: str | None, script_says: str | None, note: str) -> dict:
    """One difference between a copy of the words (`copy`: "Reading Sheet" or "Production Doc") and
    the Timed Script, as `narration check` lists it: the `line` ID, what the copy `says`, what the
    Timed Script says (`script`) and a `note` for the creator."""
    return {"copy": copy, "line": line, "says": says, "script": script_says, "note": note}


def plain(text: str) -> str:
    """Text with every run of spaces and line breaks as one space, to compare a copy's words."""
    return " ".join(text.split())


def _lines(text: str) -> list[str]:
    """A copy's lines as compared: without the spaces around them, blank lines skipped."""
    return [line.strip() for line in text.splitlines() if line.strip()]


def _sha(text: str) -> str:
    return hashlib.sha256("\n".join(_lines(text)).encode("utf-8")).hexdigest()


def _line_hash(line: str) -> str:
    return hashlib.sha256(line.encode("utf-8")).hexdigest()[:LINE_HASH]
