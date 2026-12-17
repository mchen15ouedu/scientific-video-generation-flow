"""Adopting the creator's spoken wording into an approved Timed Script (spec 39, ADR 0007).

The creator may ad-lib a little while recording. Narration lists each kept take's line as they
said it, where both transcriptions heard the same words (`narration.json`'s `spoken_wording`,
made by `stumbles.spoken`). The creator, and only the creator, adopts it: their
`/adopt-wording P### <line IDs>`, or their own chat message asking for it (ADR 0003,
`gates.ADOPT_WORDING`). `adopt` then:

1. rewrites those lines of the Timed Script to the words said and checks the whole script again as
   `script write` does, except its length rules: the words are already recorded, so their length
   is the real Narration's (`narration.lengths`), reported and never refused. A number new to a
   line is flagged unless a claim of the line's Sources in the Research Brief states it (a line
   with no Source is flagged by the Timed Script's own rule);
2. keeps Script Approval, since the creator's command is their yes to the words they said, and
   keeps the adoption in the registry's history (`adopted`), like a reopen, and in the Production
   Doc's `## Adopted wording`;
3. marks the Narration, Master and Shorts made before it (`registry.ADOPTED`). The Narration is
   made again from the same recordings, so each adopted line's take matches its words and takes
   in any words that ran on from it; the Shorts' captions, built from the Timed Script's words,
   show the words said once they are rendered again. Renders refuse until the Narration is made
   again (`check_current`).

Adopting is not a reopen (ADR 0006): nothing is re-recorded, the Research Brief and every other
line stay as approved, and Graphics are untouched.

Like any write of the doc's `## Timed Script` or the Reading Sheet, it first checks that neither
holds changes the creator made that writing it again would lose (`script_edits.keep`,
`reading_sheet.prepare`), and refuses, writing nothing, if one does.

Reading and writing go through the registry and `files`: no seam of its own.
"""

from __future__ import annotations

import json

from media_pipeline import copies, estimates, narration, reading_sheet, reopen, timed_script
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.estimates import Estimates, Pace
from media_pipeline.files import read_record, read_text_exact, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.production_doc import has_section, refresh_header, replace_section, section_body, write_section
from media_pipeline.registry import ADOPTED, ADOPTION_MARKED, RELEASE_APPROVAL, Production, Registry
from media_pipeline.script import SECTION as TIMED_SCRIPT
from media_pipeline.takes import normalize, spoken_text
from media_pipeline.timed_script import line_label, line_texts

SECTION = "Adopted wording"
STAGES = {"narration": "Narration", "master": "Master", "shorts": "Shorts"}  # the marked stages and their doc sections
EDGE_PUNCTUATION = ",.;:!?\"'()"


def adopt(paths: Paths, production: Production, given: dict, line_ids: list[str]) -> dict:
    """Rewrite the lines `line_ids` of the Production's approved Timed Script to the words the
    creator said, as its Narration record lists them, and record it. `given` is how the creator
    asked (`gates.approval_given(gates.ADOPT_WORDING, ...)`)."""
    from media_pipeline import script_edits  # imported here, not at the top: script_edits imports this module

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
        raise PipelineError("Nothing adopted, nothing written:\n  - " + "\n  - ".join(problems))
    spoken = {line_id: offers[line_id]["spoken"] for line_id in wanted}

    script = timed_script.as_script(record)
    for line_id, text in spoken.items():
        _line(script, line_id)["text"] = text
    brief = read_record(paths.research_brief(code), f"{code}'s Research Brief")
    sized = Pace(record["pace"]["words_per_minute"], record["pace"]["measured"])
    found = _rules_broken(script, source_ids={source["id"] for source in brief["sources"]},
                          peg_ids={peg["id"] for peg in brief.get("news_pegs", [])}, pace=sized)
    if found:
        raise PipelineError(
            "The words said break the Timed Script's rules, so nothing was adopted and nothing written:\n  - "
            + "\n  - ".join(found)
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
    new["flags"] += _number_flags(new, texts, spoken, brief)
    entry = {"at": at, **given, "lines": [{"line": line_id, "from": texts[line_id], "to": text}
                                          for line_id, text in spoken.items()]}
    registry = Registry.load(paths.registry)
    registry.adopt_wording(code, entry)
    registry.record_script(code, at, new["estimated_seconds"], len(new["flags"]))
    adopted = registry.get(code)
    body = timed_script.render(new, inputs)
    script_edits.keep(paths, production, doc_text, body)  # the creator's changes in the doc, never lost
    sheet = reading_sheet.prepare(paths, adopted, new) if paths.reading_sheet(code).exists() else None
    registry.save()
    write_text_atomic(paths.timed_script(code), json.dumps(new, indent=2, ensure_ascii=False) + "\n")
    _write_doc(paths, adopted, body)
    if sheet is not None:
        sheet()  # a generated copy of the approved Timed Script, written again with the words adopted
    return {
        "code": code,
        "adopted": entry["lines"],
        "flagged": [flag for flag in new["flags"] if flag["line"] in spoken],
        "lengths": narration.lengths(new, made),
        "redo": describe(adopted)["redo"],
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


def _number_flags(record: dict, before: dict[str, str], spoken: dict[str, str], brief: dict) -> list[dict]:
    """A flag for each adopted line with a Source that says a number it didn't before, which no
    claim citing one of its Sources states. A line with no Source already carries the Timed
    Script's own flag."""
    lines = {line["id"]: line for segment in record["segments"] for line in segment["lines"]}
    lines |= {short["hook"]["id"]: short["hook"] for short in record["shorts"]}
    flags = []
    for line_id, text in spoken.items():
        line = lines[line_id]
        if not line["sources"]:
            continue
        unstated = unstated_numbers(text, before[line_id], line["sources"], brief)
        if unstated:
            cited = ", ".join(line["sources"])
            flags.append({"line": line_id, "text": text, "reason": (
                f"Says {', '.join(unstated)}, said while recording and adopted; no claim citing {cited} in the "
                "Research Brief states it. Check it against the Source, or record the line as written.")})
    return flags


def unstated_numbers(text: str, before: str, sources: list[str], brief: dict) -> list[str]:
    """The numbers `text` says that `before` didn't, which no claim citing one of `sources` in the
    Research Brief states."""
    claims = [claim["claim"] for claim in brief["claims"] if set(claim["sources"]) & set(sources)]
    new = [number for number in _numbers(text) if number not in _numbers(before)]
    return [number for number in new if not any(_states(claim, number) for claim in claims)]


def _numbers(text: str) -> list[str]:
    """The words of `text` that hold a digit, without the punctuation around them."""
    return [word.strip(EDGE_PUNCTUATION) for word in text.split() if any(char.isdigit() for char in word)]


def _states(claim: str, number: str) -> bool:
    """Whether a claim says the number, however either writes it ("90" and "ninety" alike)."""
    said = [normalize(part) for part in spoken_text(number).split() if normalize(part)]
    words = [normalize(part) for part in spoken_text(claim).split() if normalize(part)]
    return any(words[k : k + len(said)] == said for k in range(len(words) - len(said) + 1))


# What an adoption leaves to redo, and the Production Doc.


def describe(production: Production) -> dict:
    """What `status` shows of the adoptions: the history, and what to redo for each stage made
    before the last one, in stage order."""
    redo = []
    for stage in ADOPTION_MARKED:
        record = getattr(production, stage)
        if record is not None and ADOPTED in record:
            redo.append(_redo(production.code, stage))
    return {"adopted": production.adopted, "redo": redo}


def _redo(code: str, stage: str) -> str:
    if stage == "narration":
        return (f"Narration: make it again from the same recordings (`narration process {code}`), so each adopted "
                "line's take matches its words; nothing needs recording again.")
    if stage == "master":
        return "Master: render it again once the Narration is made again."
    return "Shorts: render them again once the Narration is made again; their captions show the adopted words."


def check_current(production: Production) -> None:
    """Refuse to render from a Narration made before the creator adopted spoken wording: its takes
    were matched to the words the script had then."""
    made = production.narration
    if made is None or ADOPTED not in made:
        return
    entry = production.adopted[made[ADOPTED] - 1]
    lines = ", ".join(item["line"] for item in entry["lines"])
    raise PipelineError(
        f"{production.code}'s Narration was made before the spoken wording of {lines} was adopted on "
        f"{entry['at'][:10]}. Make it again from the same recordings first (`narration process "
        f"{production.code}`). Nothing written."
    )


def _write_doc(paths: Paths, production: Production, script_body: str) -> None:
    """The doc's `## Timed Script` with the words adopted (`script_body`), the note under its title up to
    date, the `## Adopted wording` history, and a note at the top of each marked stage's section
    saying what to redo."""
    code = production.code
    doc = paths.production_doc(code)
    text = replace_section(refresh_header(read_text_exact(doc), code), TIMED_SCRIPT, script_body)
    after = reopen.SECTION if has_section(text, reopen.SECTION) else TIMED_SCRIPT
    text = write_section(text, SECTION, _history(production), after=after)
    last = production.adopted[-1]["at"][:10]
    for stage in ADOPTION_MARKED:
        made = getattr(production, stage)
        name = STAGES[stage]
        if made is None or ADOPTED not in made or not has_section(text, name):
            continue
        body = section_body(text, name)
        if body.startswith(reopen.STALE_NOTE):
            body = body.split("\n\n", 1)[1] if "\n\n" in body else ""
        note = f"{reopen.STALE_NOTE} since the spoken wording was adopted on {last}.** {_redo(production.code, stage)}"
        text = replace_section(text, name, f"{note}\n\n{body}" if body else note)
    write_text_atomic(doc, text)
    copies.remember(paths, code, copies.DOC, script_body)


def _history(production: Production) -> str:
    out = [
        "_Only the creator adopts the words they said into the approved Timed Script, with /adopt-wording or their "
        "own request in chat (ADR 0007). Script Approval stays: adopting is their yes to those words._",
        "",
    ]
    for entry in production.adopted:
        for item in entry["lines"]:
            out.append(f"- {entry['at'][:10]} ({entry['via']}), {line_label(item['line'])}: \"{item['from']}\" became "
                       f"\"{item['to']}\"")
    return "\n".join(out)
