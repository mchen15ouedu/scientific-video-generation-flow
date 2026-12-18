"""Script: the deterministic half of writing a Production's Timed Script.

Claude writes the narration, visual direction, Shorts, Hooks and Follow-up
candidates inside the /script skill, following the approved Style Guide.
`prepare` checks the Production is ready and gives Claude its length budgets and the
speaking pace they use (on the default pace, a warning that asks for a Pace Sample);
`write` checks the Timed Script, estimates its length and cost, and records it.
"""

from __future__ import annotations

import json

from media_pipeline import copies, estimates, pace_sample, research_brief, style_guide, timed_script
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_text_exact, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.production_doc import has_section, refresh_header, replace_section
from media_pipeline.registry import Production, Registry

SECTION = "Timed Script"


def prepare(paths: Paths, production: Production) -> dict:
    """What Claude needs to write the Timed Script, once the Production is ready for one. With no
    measured pace, it also writes the Pace Sample sheet its warning names."""
    _check_ready(paths, production)
    pace = estimates.load(paths).pace
    if not pace.measured:
        pace_sample.sheet(paths)
    return {
        "code": production.code,
        "question": production.question,
        "brief": str(paths.research_brief(production.code)),
        "style_guide": str(paths.style_guide),
        "pace": _pace_used(paths, pace),
        "words": {
            "master_min": pace.words(timed_script.MASTER_SECONDS[0]),
            "master_max": pace.words(timed_script.MASTER_SECONDS[1]),
            "question_and_short_answer_max": pace.words(timed_script.SHORT_ANSWER_BY_SECONDS),
            "ai_shots_max": pace.words(timed_script.AI_SECONDS_MAX),
            "short_min": pace.words(timed_script.SHORT_SECONDS[0]),
            "short_max": pace.words(timed_script.SHORT_SECONDS[1]),
        },
    }


def write(paths: Paths, production: Production, script, flag=None, *, importing: bool = False) -> dict:
    """Check the whole Timed Script, then record it: registry first, then timed-script.json, then the doc.
    `flag`, given the record built, returns more flags for it (`script import` flags the lines new
    to the creator's edit); each flagged line is marked as the record's own flags mark it.
    Refused, writing nothing, when the doc's `## Timed Script` holds changes the creator made that
    writing it again would lose (`script_edits.keep`); `importing` says this write reads their
    words back (`script import`)."""
    from media_pipeline import script_edits  # imported here, not at the top: script_edits imports this module

    brief = _check_ready(paths, production)
    doc_text = _doc_text(paths, production)
    inputs = estimates.load(paths)
    reveal = research_brief.reveal(brief)
    found = timed_script.check(
        script,
        source_ids={source["id"] for source in brief["sources"]},
        peg_ids={peg["id"] for peg in brief.get("news_pegs", [])},
        pace=inputs.pace,
        reveal=reveal,
    )
    if found:
        raise PipelineError("Timed Script refused:\n  - " + "\n  - ".join(found) + "\nNothing written.")
    at = now()
    record = timed_script.build(
        script,
        code=production.code,
        question=production.question,
        estimates=inputs,
        at=at,
        style_guide=style_guide.gate(paths)["approval"],
        reveal=reveal,
    )
    if flag is not None:
        add_flags(record, flag(record))
    body = timed_script.render(record, inputs)
    script_edits.keep(paths, production, doc_text, body, importing=importing)
    registry = Registry.load(paths.registry)
    registry.record_script(production.code, at, record["estimated_seconds"], len(record["flags"]))
    registry.save()
    write_text_atomic(
        paths.timed_script(production.code), json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    )
    write_text_atomic(
        paths.production_doc(production.code),
        replace_section(refresh_header(doc_text, production.code), SECTION, body),
    )
    copies.remember(paths, production.code, copies.DOC, body)
    return {
        "code": production.code,
        "estimated_seconds": record["estimated_seconds"],
        "pace": _pace_used(paths, inputs.pace),
        "flagged": record["flags"],
        "evidence_only": [segment["id"] for segment in record["segments"] if segment.get("evidence")],
        "cost": {key: record["cost"][key] for key in ("ai_seconds", "expected_usd", "worst_case_usd")},
        "script": str(paths.timed_script(production.code)),
        "doc": str(paths.production_doc(production.code)),
    }


def check_approvable(paths: Paths, production: Production) -> None:
    """Refuse Script Approval for a Production with nothing to approve: a Parked Question, or no
    valid Timed Script (none written, or its timed-script.json gone or unreadable)."""
    code = production.code
    research = production.research
    if research is not None and "parked" in research:
        raise PipelineError(
            f"{code}'s Question was Parked by the research stage ({research['parked']}), so it has no Timed Script "
            "to approve. Nothing recorded."
        )
    if production.script is None:
        raise PipelineError(
            f"{code} has no Timed Script yet, so there is nothing to approve; /script {code} writes it. Nothing recorded."
        )
    path = paths.timed_script(code)
    try:
        record = json.loads(read_text_exact(path))
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineError(
            f"The registry says {code} has a Timed Script, but {path} cannot be read ({error}); run /script {code} "
            "again, then approve. Nothing recorded."
        ) from error
    if not isinstance(record, dict) or record.get("schema") != timed_script.SCHEMA_VERSION or record.get("code") != code:
        raise PipelineError(
            f"{path} is not {code}'s Timed Script (schema {timed_script.SCHEMA_VERSION}); run /script {code} again, "
            "then approve. Nothing recorded."
        )


def add_flags(record: dict, flags: list[dict]) -> None:
    """Add flags to a record, marking each flagged line that has no flag yet."""
    lines = {line["id"]: line for segment in record["segments"] for line in segment["lines"]}
    lines |= {short["hook"]["id"]: short["hook"] for short in record["shorts"]}
    for item in flags:
        if "line" in item:
            lines[item["line"]].setdefault("flag", item["reason"])
    record["flags"] += flags


def _pace_used(paths: Paths, pace: estimates.Pace) -> dict:
    """The speaking pace a budget or estimate uses, and where it comes from. On the default pace, a
    warning that asks for a Pace Sample and names the sheet it is read from (`prepare` writes it)."""
    used = {"words_per_minute": pace.words_per_minute, "measured": pace.measured, "from": pace.basis}
    if not pace.measured:
        used["warning"] = (
            f"No speaking pace has been measured yet, so this uses the default {pace.words_per_minute:g} words/min, "
            f"which may not be the creator's. Ask the creator for a Pace Sample: they read the paragraph in "
            f"{paths.pace_sample_sheet} "
            f"aloud (about a minute) and save it in the Narration Drop ({paths.narration_drop}) as "
            f"{pace_sample.NAME}.m4a; `narration pace-sample` measures it and sets their pace."
        )
    return used


def _doc_text(paths: Paths, production: Production) -> str:
    doc = paths.production_doc(production.code)
    if not doc.exists():
        raise PipelineError(f"No Production Doc at {doc}; run `pickup apply` to recreate it (with {{}}, or with decisions for any new Ideas waiting, since every run recreates missing docs). Nothing written.")
    text = read_text_exact(doc)
    if not has_section(text, SECTION):
        raise PipelineError(f"{doc} has no '## {SECTION}' heading; put it back, then retry. Nothing written.")
    return text


def _check_ready(paths: Paths, production: Production) -> dict:
    """The Research Brief to script from, once the Production may get a Timed Script."""
    code = production.code
    if production.script_approved:
        raise PipelineError(
            f"{code} already has Script Approval, which covers its Timed Script, so the Timed Script can't change "
            f"now. Only the creator can reopen it, with /reopen-script {code} or their own request in chat "
            "(ADR 0006). Nothing written."
        )
    research = production.research
    if research is None:
        raise PipelineError(f"{code} has no Research Brief yet; run /research {code} first. Nothing written.")
    if "parked" in research:
        raise PipelineError(f"{code}'s Question was Parked by the research stage ({research['parked']}), so it gets no Timed Script.")
    gate = style_guide.gate(paths)
    if not gate["ready"]:
        raise PipelineError(f"The Style Guide is not ready, so no Timed Script can be written. {gate['next']}")
    brief_path = paths.research_brief(code)
    try:
        return json.loads(read_text_exact(brief_path))
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineError(
            f"The registry says {code} has a Research Brief, but {brief_path} cannot be read ({error}); "
            f"run /research {code} again. Nothing written."
        ) from error
