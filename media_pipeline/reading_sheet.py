"""The Reading Sheet: an approved Timed Script's words, and nothing else, to read aloud.

The Production Doc's `## Timed Script` puts each Segment's lines among its Shots' visual
direction, Source IDs, timings and costs. The Reading Sheet keeps only what the creator
says while recording: the Question, the length, how to record, the chain of questions at a
glance (each evidence Segment's question and its conjecture, `timed_script.question_chain`), each
Segment's lines numbered as their line IDs (`seg3.l9` is line 9 under heading 3, which the
Narration report calls "Segment 3, line 9"), then the Hooks. Each line is one paragraph with
no hard wrap, so it reflows to a phone screen.

It is generated from timed-script.json and never edited: `write` rewrites it whole on
every run, and its header says the words are edited in the Production Doc's
`## Timed Script`. It is written only once the Timed Script has Script Approval, so the
creator never records a script that can still change. It lives beside the Production Doc
(`paths.reading_sheet`), which OneDrive syncs to the phone.

After the creator reopens an approved Timed Script (ADR 0006) and approves the new one while
the Narration is stale, `write` also writes a changed-lines sheet (`paths.changed_lines_sheet`):
only the lines no kept take holds, under their Segment headings and line numbers, so the creator
records just those. The takes of every other line are kept (`reopen.lines_to_record`).

`write` checks the Production, creates the Narration Drop and saves the sheets; `render` and
`render_changed` are the Markdown alone, one small function per part of the sheet.
"""

from __future__ import annotations

from pathlib import Path

from media_pipeline import reopen, takes, timed_script
from media_pipeline.clock import mmss
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_record, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.registry import Production


def write(paths: Paths, production: Production) -> dict:
    """Write (or rewrite) the Production's Reading Sheet from its approved Timed Script, and
    create the Narration Drop its recordings go to. Refused, writing nothing, before Script Approval."""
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
    record = read_record(paths.timed_script(code), f"{code}'s Timed Script", schema=1)
    path, drop = paths.reading_sheet(code), paths.narration_drop
    approved, doc = production.script_approval["at"], paths.production_doc(code)
    text = render(record, approved=approved, drop=drop, doc=doc)
    to_record = reopen.lines_to_record(paths, production)
    drop.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, text)
    done = {"code": code, "sheet": str(path), "drop": str(drop), "lines": _line_count(record),
            "hooks": len(record["shorts"])}
    changed = paths.changed_lines_sheet(code)
    if to_record and to_record[0]:
        lines, kept = to_record
        write_text_atomic(changed, render_changed(record, lines, kept=kept, approved=approved,
                                                  reopened=production.reopened[-1]["at"], drop=drop, doc=doc))
        done["changed_lines"] = {"sheet": str(changed), "lines": lines, "kept": kept}
    else:
        changed.unlink(missing_ok=True)  # an old one would ask for lines whose takes are now kept
    return done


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
    """The changed-lines sheet's Markdown: only `lines` (line IDs) of the Timed Script record,
    each under its Segment's heading with its own line number, then any changed Hooks."""
    wanted = set(lines)
    parts = [
        _header(record, doc, only="the lines to record again after the reopen; the whole script is in the Reading "
                                  "Sheet beside it"),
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
        f"> **Generated from {record['code']}'s approved Timed Script. Edits here do nothing.**{holds} It is "
        f"rewritten whole each time it is made. The script's words are edited in the `## Timed Script` section of "
        f"the Production Doc beside this sheet (`{doc.name}`)."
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


def _line_count(record: dict) -> int:
    return sum(len(segment["lines"]) for segment in record["segments"])
