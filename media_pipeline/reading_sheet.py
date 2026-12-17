"""The Reading Sheet: an approved Timed Script's words, and nothing else, to read aloud.

The Production Doc's `## Timed Script` puts each Segment's lines among its Shots' visual
direction, Source IDs, timings and costs. The Reading Sheet keeps only what the creator
says while recording: the Question, the length, how to record, the chain of questions at a
glance (each evidence Segment's question and its conjecture, `timed_script.question_chain`), each
Segment's lines numbered as their line IDs (`seg3.l9` is line 9 under heading 3, which the
Narration report calls "Segment 3, line 9"), then the Hooks. Each line is one paragraph with
no hard wrap, so it reflows to a phone screen.

It is a generated, read-only copy of timed-script.json (spec 47, `copies`): its header says
edits there do nothing, and that the words are edited in one place, the Production Doc's
`## Timed Script`. It is written only once the Timed Script has Script Approval, so the creator
never records a script that can still change. It lives beside the Production Doc
(`paths.reading_sheet`), which OneDrive syncs to the phone, and is the one sheet made: no other
file to read from, and no backups.

After the creator reopens an approved Timed Script (ADR 0006) and approves the new one while
the Narration is stale, the sheet holds only the lines no kept take holds, under their Segment
headings and line numbers, so the creator records just those. The takes of every other line are
kept (`reopen.lines_to_record`). The next `narration sheet` once they are recorded brings the
whole script back.

Writing it never loses a change made in it. `prepare` checks the Production and, when the sheet
changed since it was written (its stored hash, `copies.changes`), refuses rather than lose a
change, showing each one beside the Timed Script's words; then it returns the function that
creates the Narration Drop and saves the sheet. Before recording, `differences` lists each line
the sheet gives otherwise than the Timed Script (`narration check`, `script_edits.check`).
`render` and `render_changed` are the Markdown alone, one small function per part of the sheet.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from media_pipeline import copies, reopen, takes, timed_script
from media_pipeline.clock import mmss
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_record, read_text_exact, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.registry import Production

HOOKS = "## Hooks for the Shorts"
SEGMENT_HEADING = re.compile(r"##\s+(\d+)\.\s+.*")  # `## 3. Why does the outer bank wear away?`
NUMBERED = re.compile(r"(\d+)\.\s+(.*)")  # a line under its Segment heading: `9. ...`
HOOK = re.compile(r"-\s+\*\*Short (\d+):\*\*\s*(.*)")  # `- **Short 2:** ...`


def write(paths: Paths, production: Production) -> dict:
    """Write (or rewrite) the Production's Reading Sheet from its approved Timed Script, and
    create the Narration Drop its recordings go to. Refused, writing nothing, before Script
    Approval, or when the sheet holds changes writing it again would lose."""
    return prepare(paths, production)()


def prepare(paths: Paths, production: Production, record: dict | None = None) -> Callable[[], dict]:
    """Everything `write` checks, before anything is written; it returns the function that writes
    the sheet. `record` is the Timed Script record, when it isn't written yet (an adoption)."""
    code = production.code
    if production.script is None or not paths.timed_script(code).exists():
        raise PipelineError(
            f"{code} has no Timed Script yet, so there are no lines to read. Run /script {code} first. Nothing written."
        )
    if not production.script_approved:
        raise PipelineError(
            f"{code}'s Timed Script has no Script Approval yet and can still change, so it gets no Reading Sheet. "
            f"Run /approve-script {code} once you have reviewed it. Nothing written."
        )
    if record is None:
        record = read_record(paths.timed_script(code), f"{code}'s Timed Script", schema=1)
    path, drop = paths.reading_sheet(code), paths.narration_drop
    approved, doc = production.script_approval["at"], paths.production_doc(code)
    done = {"code": code, "sheet": str(path), "drop": str(drop), "lines": _line_count(record),
            "hooks": len(record["shorts"])}
    to_record = reopen.lines_to_record(paths, production, record)
    if to_record and to_record[0]:
        lines, kept = to_record
        text = render_changed(record, lines, kept=kept, approved=approved, reopened=production.reopened[-1]["at"],
                              drop=drop, doc=doc)
        done["changed_lines"] = {"sheet": str(path), "lines": lines, "kept": kept}
    else:
        text = render(record, approved=approved, drop=drop, doc=doc)
    if path.exists():
        _keep(paths, code, record, reopen.without_banner(read_text_exact(path)), text)

    def save() -> dict:
        drop.mkdir(parents=True, exist_ok=True)
        write_text_atomic(path, text)
        copies.remember(paths, code, copies.SHEET, text)
        return done

    return save


def render(record: dict, *, approved: str, drop: Path, doc: Path) -> str:
    """The sheet's Markdown for a Timed Script record: `approved` is its Script Approval time,
    `drop` the Narration Drop, `doc` the Production Doc whose `## Timed Script` holds the words."""
    parts = [
        _header(record, doc),
        _opening(record, approved),
        _how_to_record(record["code"], drop),
        _chain(record),
        *(_segment(number, segment) for number, segment in enumerate(record["segments"], 1)),
        _hooks(record["shorts"]),
    ]
    return "\n\n".join(parts) + "\n"


def render_changed(record: dict, lines: list[str], *, kept: int, approved: str, reopened: str, drop: Path,
                   doc: Path) -> str:
    """The sheet's Markdown after a reopen, while lines wait to be recorded again: only `lines`
    (line IDs) of the Timed Script record, each under its Segment's heading with its own line
    number, then any changed Hooks."""
    wanted = set(lines)
    parts = [
        _header(record, doc, only="the lines to record again after the reopen. The whole script is in the "
                                  f"Production Doc, and `narration sheet {record['code']}` brings it back here once "
                                  "these are recorded"),
        "\n\n".join([
            f"# {record['code']} lines to record again",
            f"**Reopened {reopened[:10]}, Script Approval again on {approved[:10]}. Ready to record.**",
            f"_{record['question']}_",
            f"{len(lines)} new or changed line{'s' if len(lines) != 1 else ''}. The takes of the other {kept} lines "
            "are kept, so don't record them again.",
        ]),
        _how_to_record(record["code"], drop),
    ]
    for number, segment in enumerate(record["segments"], 1):
        mine = [(n, item) for n, item in enumerate(segment["lines"], 1) if item["id"] in wanted]
        if mine:
            parts.append("\n\n".join([f"## {number}. {segment['title']}", *(f"{n}. {item['text']}" for n, item in mine)]))
    hooks = [(number, short) for number, short in enumerate(record["shorts"], 1) if short["hook"]["id"] in wanted]
    if hooks:
        parts.append("\n\n".join(["## Hooks for the Shorts",
                                   *(f"- **Short {number}:** {short['hook']['text']}" for number, short in hooks)]))
    return "\n\n".join(parts) + "\n"


def _header(record: dict, doc: Path, only: str | None = None) -> str:
    holds = f" It holds only {only}." if only else ""
    return (
        f"> **Generated from {record['code']}'s approved Timed Script. Edits here do nothing.**{holds} The script's "
        f"words are edited in one place, the `## Timed Script` section of the Production Doc beside this sheet "
        f"(`{doc.name}`). Changed something here anyway? Tell Claude before you record: `narration check "
        f"{record['code']}` lists every line that differs from the Timed Script."
    )


def _opening(record: dict, approved: str) -> str:
    wpm = f"{record['pace']['words_per_minute']:g}"
    return "\n\n".join([
        f"# {record['code']} Reading Sheet",
        f"**Script Approval on {approved[:10]}. Ready to record.**",
        f"_{record['question']}_",
        f"About {mmss(record['estimated_seconds'])} at {wpm} words a minute: {record['words']} words in "
        f"{_line_count(record)} lines, plus {len(record['shorts'])} Hooks.",
    ])


def _how_to_record(code: str, drop: Path) -> str:
    return "\n".join([
        "**How to record**",
        "",
        "- Read each line as written, in order, in your natural voice. Pause briefly between lines.",
        "- Stumbled? Just read the whole sentence again. The last clean take of each line is the one kept.",
        f"- A few words of your own are fine. {takes.allowance()} The Narration report shows what you said "
        "differently, and `/adopt-wording` puts your words into the script.",
        '- Lines are numbered as the Narration report names them: "Segment 3, line 9" is line 9 under heading 3.',
        f"- Record in one file or several, in any common audio type, each named starting with `{code}-`, "
        f"such as `{code}-take1.m4a`.",
        f"- Put the files in `{drop}`, then tell Claude to run Narration.",
        "- A quiet room helps most. Narration removes light noise and levels the volume.",
    ])


def _chain(record: dict) -> str:
    """The chain of questions at a glance, to find your way while reading: each evidence Segment's
    question under its heading number, then its conjecture. No Source IDs, as everywhere on the sheet."""
    lines = [
        "**The question chain**",
        "To find your way, not to read aloud: each evidence Segment's question under its heading number, then the "
        "conjecture it ends on.",
    ]
    links = []
    for link in timed_script.question_chain(record):
        ends_on = " ".join(item["text"] for item in link["conjectures"])
        if not ends_on and link["evidence_only"]:
            ends_on = "Evidence only, no conjecture."
        links.append(f"- **{link['number']}. {link['question']}** {ends_on}".rstrip())
    return "\n\n".join(lines) + "\n\n" + "\n".join(links)


def _segment(number: int, segment: dict) -> str:
    lines = [f"## {number}. {segment['title']}"]
    lines += [f"{n}. {item['text']}" for n, item in enumerate(segment["lines"], 1)]
    return "\n\n".join(lines)


def _hooks(shorts: list[dict]) -> str:
    lines = ["## Hooks for the Shorts", "Read each Hook as its own line, the same way."]
    lines += [f"- **Short {number}:** {short['hook']['text']}" for number, short in enumerate(shorts, 1)]
    return "\n\n".join(lines)


# Reading a sheet back, to keep the creator's changes and to check it before recording.


def _keep(paths: Paths, code: str, record: dict, current: str, new: str) -> None:
    """Refuse to write `new` over a sheet the creator changed since it was written, when that
    would lose the changes (`copies.changes`): each is shown beside the Timed Script's words."""
    found = copies.changes(paths, code, copies.SHEET, current, new)
    if not found or not (found["typed"] or found["removed"]):
        return
    texts = timed_script.line_texts(record)
    typed = {line: (line_id, words) for line, line_id, words in _lines_on(current, record)}
    notes = []
    for line in found["typed"]:
        line_id, words = typed.get(line, (None, None))
        if line_id in texts:
            notes.append(f'{timed_script.line_label(line_id)}: the sheet says "{words}"; the Timed Script says '
                         f'"{texts[line_id]}".')
        else:
            notes.append(f'"{line}" was typed in the sheet.')
    shown = {line_id for line_id, _ in typed.values()}
    removed = {line: line_id for line, line_id, _ in _lines_on(new, record)}
    for line in found["removed"]:
        if line not in removed:
            notes.append(f'"{line}" was removed from the sheet.')
        elif removed[line] not in shown:  # an edited line is shown once, by what was typed
            notes.append(f'{timed_script.line_label(removed[line])} was removed from the sheet: "{line}".')
    raise PipelineError(
        f"{code}'s Reading Sheet was changed since it was written, and writing it again would lose the changes:\n  - "
        + "\n  - ".join(notes) + "\n" + _edit_instead(code, paths.production_doc(code))
        + " To drop the changes instead, delete the sheet and write it again. Nothing written."
    )


def differences(paths: Paths, production: Production, record: dict) -> list[dict]:
    """The Reading Sheet against the Timed Script record, before recording: each line or Hook the
    sheet gives in other words, leaves out (only the whole sheet; after a reopen it holds just the
    lines to record) or adds, as {"copy": "Reading Sheet", "line", "says" (the sheet's words),
    "script" (the Timed Script's), "note" (a sentence saying it)}. A sheet from before a reopen is
    one difference. Empty when there is no sheet."""
    code, path = production.code, paths.reading_sheet(production.code)
    if not path.exists():
        return []
    text = read_text_exact(path)
    if text.startswith(reopen.STALE_BANNER):
        return [_difference(None, None, None, f"The Reading Sheet was made before the Timed Script was reopened. "
                                              f"Don't record from it: `narration sheet {code}` writes a new one.")]
    texts, shown = timed_script.line_texts(record), {}
    for _, line_id, words in _lines_on(text, record):
        shown.setdefault(line_id, words)
    whole = f"# {code} lines to record again" not in text.splitlines()
    out = []
    for line_id, script_says in texts.items():
        label = timed_script.line_label(line_id)
        if line_id not in shown:
            if whole:
                out.append(_difference(line_id, None, script_says,
                                       f'{label} is missing from the sheet; the Timed Script says "{script_says}".'))
        elif _plain(shown[line_id]) != _plain(script_says):
            out.append(_difference(line_id, shown[line_id], script_says, f'{label}: the sheet says "{shown[line_id]}"; '
                                                                         f'the Timed Script says "{script_says}".'))
    out += [_difference(line_id, words, None, f"The sheet has a {timed_script.line_label(line_id)} the Timed Script "
                                              f'doesn\'t: "{words}".')
            for line_id, words in shown.items() if line_id not in texts]
    return out


def _difference(line: str | None, says: str | None, script_says: str | None, note: str) -> dict:
    return {"copy": "Reading Sheet", "line": line, "says": says, "script": script_says, "note": note}


def _plain(text: str) -> str:
    return " ".join(text.split())


def _edit_instead(code: str, doc: Path) -> str:
    return (f"Edits in the Reading Sheet do nothing: it is made from the Timed Script. The script's words are edited "
            f"in one place, the `## Timed Script` section of the Production Doc ({doc.name}): an approved script is "
            f"reopened first (/reopen-script {code}), then `script import {code}` reads them.")


def _lines_on(text: str, record: dict) -> list[tuple[str, str, str]]:
    """Each line and Hook a sheet shows: (the sheet's line, without the spaces around it; the
    line ID its heading and number give in `record`; its words)."""
    found, segment, hooks = [], None, False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            heading = SEGMENT_HEADING.fullmatch(line)
            number = int(heading[1]) if heading else 0
            segment = record["segments"][number - 1]["id"] if 0 < number <= len(record["segments"]) else (
                f"seg{number}" if heading else None)
            hooks = line == HOOKS
        elif segment is not None and (numbered := NUMBERED.fullmatch(line)):
            found.append((line, f"{segment}.l{numbered[1]}", numbered[2].strip()))
        elif hooks and (hook := HOOK.fullmatch(line)):
            found.append((line, f"short{hook[1]}.hook", hook[2].strip()))
    return found


def _line_count(record: dict) -> int:
    return sum(len(segment["lines"]) for segment in record["segments"])
