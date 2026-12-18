"""Adopting the creator's spoken wording into an approved Timed Script (spec 39, ADR 0007).

The creator may ad-lib a little while recording. Narration lists each kept take's line as they
said it, where both transcriptions heard the same words (`narration.json`'s `spoken_wording`,
made by `stumbles.spoken`). The creator, and only the creator, adopts it: their
`/adopt-wording P### <line IDs>`, or their own chat message asking for it (ADR 0003,
`gates.ADOPT_WORDING`). `adopt` then:

1. rewrites those lines of the Timed Script to the words said and checks the script again as
   `script write` does, except its length rules: the words are already recorded, so their length
   is the real Narration's (`narration.lengths`), reported and never refused. Only a rule the
   words said break is refused; one the approved script already broke is left as approved. A
   number new to a line is flagged unless a claim of the line's Sources in the Research Brief
   states it (a line with no Source is flagged by the Timed Script's own rule). Every other flag
   the approved script had stays: the Reveal's, `script import`'s, earlier adoptions';
2. clears Script Approval the way a reopen does (`reopen.clear_approval`; the creator,
   2026-12-18): the approved Timed Script and Research Brief are saved, and the Narration, Master
   and Shorts made from them are marked stale, as is the Reading Sheet. The adoption is kept in the
   registry's history (`adopted`) and in the Production Doc's `## Adopted wording`, and the reopen
   in `## Reopened`;
3. once the creator approves the script again, the Narration is made again from the same
   recordings (`reopen.lines_to_record` counts the words said as recorded), so each adopted line's
   take matches its words and takes in any words that ran on from it. The Master or Shorts that
   use no adopted line are cleared at approval (`reopen.settle`); the Shorts' captions, built from
   the Timed Script's words, show the words said once they are rendered again. Renders refuse
   until then (`reopen.check_current`).

Nothing is recorded again, the Research Brief and every other line stay as approved, and Graphics
and Scenes are untouched.

Like any write of the doc's `## Timed Script`, it first checks that the doc holds no changes the
creator made that writing it again would lose (`script_edits.keep`), and refuses, writing nothing,
if it does.

Reading and writing go through the registry and `files`: no seam of its own.
"""

from __future__ import annotations

import json

from media_pipeline import copies, estimates, narration, reopen, research_brief, script_edits, timed_script
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.estimates import Estimates, Pace
from media_pipeline.files import read_record, read_text_exact, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.production_doc import has_section, refresh_header, replace_section, write_section
from media_pipeline.registry import RELEASE_APPROVAL, Production, Registry
from media_pipeline.script import SECTION as TIMED_SCRIPT
from media_pipeline.script import add_flags
from media_pipeline.timed_script import line_label, line_texts

SECTION = "Adopted wording"
MARKED = ("narration", "master", "shorts")  # the stages an adoption marks stale: made from the words it changes


def adopt(paths: Paths, production: Production, given: dict, line_ids: list[str]) -> dict:
    """Rewrite the lines `line_ids` of the Production's approved Timed Script to the words the
    creator said, as its Narration record lists them, and record it. `given` is how the creator
    asked (`gates.approval_given(gates.ADOPT_WORDING, ...)`)."""
    code = production.code
    if production.released:
        raise PipelineError(
            f"{code} is past {RELEASE_APPROVAL}, so its Timed Script can no longer change: what was released stays "
            "as released. A Correction Note fixes an error in a Publication. Nothing written."
        )
    if not production.script_approved:
        raise PipelineError(
            f"{code}'s Timed Script has no Script Approval, so it can still change as a whole: put the words you said "
            f"(the Narration report lists them) in the `## Timed Script` section of the Production Doc, and "
            f"`script import {code}` reads them in. Nothing written."
        )
    if production.narration is None or not paths.narration_record(code).exists():
        raise PipelineError(
            f"{code} has no Narration yet, so there are no spoken words to adopt. /narration {code} makes it from "
            "the recording in the Narration Drop. Nothing written."
        )
    wanted = list(dict.fromkeys(line_id.strip() for line_id in line_ids if line_id.strip()))
    if not wanted:
        raise PipelineError("Name the lines to adopt by their IDs, such as seg4.l1 or short2.hook. Nothing written.")
    record = read_record(paths.timed_script(code), f"{code}'s Timed Script", schema=timed_script.SCHEMA_VERSION)
    made = read_record(paths.narration_record(code), f"{code}'s Narration record", schema=narration.SCHEMA_VERSION)
    texts = line_texts(record)
    unknown = [line_id for line_id in wanted if line_id not in texts]
    if unknown:
        raise PipelineError(
            f"{', '.join(unknown)} {'is not a line' if len(unknown) == 1 else 'are not lines'} of {code}'s Timed "
            "Script. Line IDs read like seg4.l1 (Segment 4, line 1) or short2.hook. Nothing written."
        )
    offers = {item["line"]: item for item in made.get("spoken_wording", [])}
    problems = [_problem(code, line_id, texts[line_id], offers.get(line_id), made) for line_id in wanted]
    problems = [problem for problem in problems if problem]
    if problems:
        raise PipelineError("Nothing adopted:\n  - " + "\n  - ".join(problems) + "\nNothing written.")
    spoken = {line_id: offers[line_id]["spoken"] for line_id in wanted}

    approved = timed_script.as_script(record)
    script = timed_script.as_script(record)
    for line_id, text in spoken.items():
        _line(script, line_id)["text"] = text
    brief = read_record(paths.research_brief(code), f"{code}'s Research Brief")
    sized = Pace(record["pace"]["words_per_minute"], record["pace"]["measured"])
    ids = {"source_ids": {source["id"] for source in brief["sources"]},
           "peg_ids": {peg["id"] for peg in brief.get("news_pegs", [])}}
    already = _rules_broken(approved, **ids, pace=sized)
    found = [problem for problem in _rules_broken(script, **ids, pace=sized) if problem not in already]
    if found:
        raise PipelineError(
            "The words said break the Timed Script's rules, so nothing was adopted:\n  - "
            + "\n  - ".join(found) + "\nNothing written."
        )
    doc = paths.production_doc(code)
    doc_text = read_text_exact(doc) if doc.exists() else ""
    if not has_section(doc_text, TIMED_SCRIPT):
        raise PipelineError(f"{doc} is missing or has no '## {TIMED_SCRIPT}' heading; put it back (`pickup apply` "
                            "recreates a missing doc), then adopt. Nothing written.")

    at = now()
    inputs = Estimates(sized, estimates.load(paths).rates)
    new = timed_script.build(script, code=code, question=record["question"], estimates=inputs, at=at,
                             style_guide={"at": record["style_guide"]["approved"],
                                          "sha256": record["style_guide"]["sha256"]})
    _keep_flags(record, new, spoken, _number_flags(new, texts, spoken, brief))
    entry = {"at": at, **given, "lines": [{"line": line_id, "from": texts[line_id], "to": text}
                                          for line_id, text in spoken.items()]}
    body = timed_script.render(new, inputs)
    script_edits.keep(paths, production, doc_text, body)  # the creator's changes in the doc, never lost
    registry = Registry.load(paths.registry)
    reason = f"the creator adopted the spoken wording of {', '.join(spoken)}"
    reopen.clear_approval(paths, production, registry, {"at": at, **given, "reason": reason}, MARKED)
    registry.adopt_wording(code, entry)
    registry.record_script(code, at, new["estimated_seconds"], len(new["flags"]))
    registry.save(checked=[production])
    adopted = registry.get(code)
    write_text_atomic(paths.timed_script(code), json.dumps(new, indent=2, ensure_ascii=False) + "\n")
    reopen.mark_sheet_stale(paths, code, at)
    _write_doc(paths, adopted, body)
    return {
        "code": code,
        "adopted": entry["lines"],
        "flagged": [flag for flag in new["flags"] if flag.get("line") in spoken],
        "lengths": narration.lengths(new, made),
        "script_approved": False,
        "redo": reopen.describe(paths, adopted)["redo"],
        "script": str(paths.timed_script(code)),
        "doc": str(doc),
    }


def _problem(code: str, line_id: str, text: str, offer: dict | None, made: dict) -> str | None:
    """Why a line's spoken wording can't be adopted, or None."""
    label = f"{line_label(line_id)} ({line_id})"
    if offer is None:
        return (f"{label}: the Narration made {made['processed'][:10]} lists no spoken wording for it. Its kept take "
                "says what the script says, or what was said differently is a restart or was heard by only one "
                "transcription (listen to it in the report's Lines to check), or no take of it was found.")
    if offer["text"] != text:
        return (f"{label}: its words changed after the Narration was made {made['processed'][:10]} (an adoption or a "
                f"reopen), so the spoken wording listed then no longer fits. Make the Narration again "
                f"(`narration process {code}`), then adopt.")
    return None


def _line(script: dict, line_id: str) -> dict:
    """A line of the script `timed_script.as_script` gives, by its ID in the record (`seg4.l1`, `short2.hook`)."""
    head, tail = line_id.split(".")
    if tail == "hook":
        return script["shorts"][int(head.removeprefix("short")) - 1]["hook"]
    return script["segments"][int(head.removeprefix("seg")) - 1]["lines"][int(tail.removeprefix("l")) - 1]


def _rules_broken(script: dict, *, source_ids: set[str], peg_ids: set[str], pace: Pace) -> list[str]:
    """The rules `script write` checks (`timed_script.check`) that the script breaks, except the
    rules on length, which the real Narration answers. Only the length rules depend on the
    speaking pace, and each says the pace or the seconds it gives, so a rule broken in the same
    words at two different paces is not one of them."""
    doubled = Pace(pace.words_per_minute * 2, pace.measured)
    at_doubled = set(timed_script.check(script, source_ids=source_ids, peg_ids=peg_ids, pace=doubled))
    return [found for found in timed_script.check(script, source_ids=source_ids, peg_ids=peg_ids, pace=pace)
            if found in at_doubled]


def _keep_flags(approved: dict, new: dict, spoken: dict[str, str], numbers: list[dict]) -> None:
    """Give `new` every flag the `approved` record had, checking only the adopted lines (`spoken`)
    again: their own rule (`timed_script.line_flag`) for their new words, and the `numbers` they
    say that no claim states. A flag the approved script had for another reason (the Reveal's,
    `script import`'s, an earlier adoption's) stays, on an adopted line too. Each line keeps the
    mark it had; an adopted line is marked by its first flag."""
    lines = {line["id"]: line for line in _lines(new)}
    approved_lines = {line["id"]: line for line in _lines(approved)}
    flags = []
    for flag in approved["flags"]:
        line_id = flag.get("line")
        if line_id in spoken:
            if flag["reason"] == timed_script.line_flag(approved_lines[line_id]):
                continue  # the line's own rule, checked again below
            flag = {**flag, "text": spoken[line_id]}
        flags.append(flag)
    for line_id in spoken:
        reason = timed_script.line_flag(lines[line_id])
        if reason:
            flags.append({"line": line_id, "text": spoken[line_id], "reason": reason})
    for line_id, line in lines.items():
        line.pop("flag", None)
        if line_id not in spoken and "flag" in approved_lines[line_id]:
            line["flag"] = approved_lines[line_id]["flag"]
    new["flags"] = []
    add_flags(new, flags + numbers)


def _lines(record: dict) -> list[dict]:
    """Every line of a Timed Script record, its Hooks last."""
    return [line for segment in record["segments"] for line in segment["lines"]] + [
        short["hook"] for short in record["shorts"]]


def _number_flags(record: dict, before: dict[str, str], spoken: dict[str, str], brief: dict) -> list[dict]:
    """A flag for each adopted line with a Source that says a number it didn't before, which no
    claim citing one of its Sources states. A line with no Source already carries the Timed
    Script's own flag."""
    lines = {line["id"]: line for line in _lines(record)}
    flags = []
    for line_id, text in spoken.items():
        line = lines[line_id]
        if not line["sources"]:
            continue
        unstated = research_brief.unstated_numbers(text, before[line_id], line["sources"], brief)
        if unstated:
            cited = ", ".join(line["sources"])
            flags.append({"line": line_id, "text": text, "reason": (
                f"Says {', '.join(unstated)}, said while recording and adopted; no claim citing {cited} in the "
                "Research Brief states it. Check it against the Source, or record the line as written.")})
    return flags


# The Production Doc.


def _write_doc(paths: Paths, production: Production, script_body: str) -> None:
    """The doc's `## Timed Script` with the words adopted (`script_body`), the note under its title up
    to date, the `## Adopted wording` history, and the reopen's `## Reopened` history with a note at
    the top of each stale stage's section saying what to redo (`reopen.write_doc`)."""
    code = production.code
    doc = paths.production_doc(code)
    text = replace_section(refresh_header(read_text_exact(doc), code), TIMED_SCRIPT, script_body)
    after = reopen.SECTION if has_section(text, reopen.SECTION) else TIMED_SCRIPT
    write_text_atomic(doc, write_section(text, SECTION, _history(production), after=after))
    copies.remember(paths, code, copies.DOC, script_body)
    reopen.write_doc(paths, production)


def _history(production: Production) -> str:
    out = [
        "_Only the creator adopts the words they said into the approved Timed Script, with /adopt-wording or their "
        "own request in chat (ADR 0007). Adopting clears Script Approval, as a reopen does: the creator approves the "
        "script again, then the Narration is made again from the same recordings._",
        "",
    ]
    for entry in production.adopted:
        for item in entry["lines"]:
            out.append(f"- {entry['at'][:10]} ({entry['via']}), {line_label(item['line'])}: \"{item['from']}\" became "
                       f"\"{item['to']}\"")
    return "\n".join(out)
