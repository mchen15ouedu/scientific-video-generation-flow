"""Research: the deterministic half of filling a Production's Research Brief.

Claude does the judgment inside the /research skill: which Sources are relevant,
their plain-language findings, the claims, "What the evidence doesn't say", and
when to Park. This module looks things up, checks the brief and records it.

Research run again before Script Approval removes a Timed Script written from the
old research, so a stale script is never approved or recorded against the new brief.
"""

from __future__ import annotations

import json

from media_pipeline import full_text, research_brief, scholarly
from media_pipeline.clock import now
from media_pipeline.creator_papers import read_creator_papers
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_text_exact, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.production_doc import TIMED_SCRIPT_PLACEHOLDER, has_section, replace_section, write_section
from media_pipeline.registry import Production, Registry

SECTION = "Research Brief"
SCRIPT_SECTION = "Timed Script"


def own_papers(paths: Paths) -> dict:
    """The creator's listed papers, looked up by DOI only."""
    dois, not_dois = read_creator_papers(paths.creator_papers)
    papers = scholarly.openalex_works_by_doi(dois) if dois else []
    found = {paper["doi"] for paper in papers}
    return {"papers": papers, "not_found": [doi for doi in dois if doi not in found], "not_dois": not_dois}


def write_brief(paths: Paths, production: Production, brief) -> dict:
    """Check the whole brief, then record it: registry first, then the brief JSON, then the doc."""
    doc_text = _doc_ready(paths, production)
    creator_dois, _ = read_creator_papers(paths.creator_papers)
    found = research_brief.check(
        brief,
        creator_dois=creator_dois,
        fetched=full_text.fetched_copies(paths, production.code),
        look_up_papers=lambda dois: scholarly.openalex_works_by_doi(dois) if dois else [],
    )
    if found:
        raise PipelineError("Research Brief refused, nothing written:\n  - " + "\n  - ".join(found))
    at = now()
    registry = Registry.load(paths.registry)
    registry.record_research(production.code, at, len(brief["sources"]))
    stale = _clear_stale_script(paths, production, registry)
    registry.save()
    _remove_stale_script(paths, production, stale)
    write_text_atomic(paths.research_brief(production.code), json.dumps(brief, indent=2, ensure_ascii=False) + "\n")
    doc_text = replace_section(doc_text, SECTION, research_brief.render(brief, at))
    if stale:
        doc_text = _reset_timed_script(doc_text, production, at, "the Research Brief changed",
                                       f"/script {production.code} writes a new one from the new brief")
    write_text_atomic(paths.production_doc(production.code), doc_text)
    return {"code": production.code, "sources": len(brief["sources"]), "doc": str(paths.production_doc(production.code))}


def park(paths: Paths, production: Production, reason: str) -> dict:
    """Park a Question the evidence can't support, with a one-line reason, instead of writing a thin Brief."""
    doc_text = _doc_ready(paths, production)
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip().splitlines()) != 1:
        raise PipelineError("The park reason must be one non-empty line. Nothing written.")
    reason = reason.strip()
    at = now()
    registry = Registry.load(paths.registry)
    registry.park_research(production.code, at, reason)
    stale = _clear_stale_script(paths, production, registry)
    registry.save()
    _remove_stale_script(paths, production, stale)
    body = (
        f"**Parked:** {reason}\n\n"
        f"_Parked by the research stage on {at[:10]}: the evidence can't support this Question as asked, "
        "so no Research Brief was written._\n"
    )
    doc_text = replace_section(doc_text, SECTION, body)
    if stale:
        doc_text = _reset_timed_script(doc_text, production, at, "the research stage Parked the Question",
                                       "a Parked Question gets no Timed Script")
    write_text_atomic(paths.production_doc(production.code), doc_text)
    return {"code": production.code, "parked": reason, "doc": str(paths.production_doc(production.code))}


def _clear_stale_script(paths: Paths, production: Production, registry: Registry) -> bool:
    """Whether a Timed Script written from the old research exists; if so, clear it from the registry."""
    stale = production.script is not None or paths.timed_script(production.code).exists()
    if stale:
        registry.clear_script(production.code)
    return stale


def _remove_stale_script(paths: Paths, production: Production, stale: bool) -> None:
    if stale:
        paths.timed_script(production.code).unlink(missing_ok=True)


def _reset_timed_script(doc_text: str, production: Production, at: str, because: str, next_step: str) -> str:
    """The doc with its `## Timed Script` body back to its placeholder, saying why the old one went."""
    written = f" written {production.script['at'][:10]}" if production.script else ""
    note = f"_The Timed Script{written} was removed on {at[:10]} because {because}; {next_step}._"
    return write_section(doc_text, SCRIPT_SECTION, f"{TIMED_SCRIPT_PLACEHOLDER}\n\n{note}", after=SECTION)


def _doc_ready(paths: Paths, production: Production) -> str:
    """The Production Doc's text, once it is known the Research Brief may be written into it."""
    if production.script_approved:
        raise PipelineError(
            f"{production.code} already has Script Approval, which covers its Research Brief, so the Brief can't "
            f"change now. Only the creator can reopen it, with /reopen-script {production.code} or their own "
            "request in chat (ADR 0006). Nothing written."
        )
    doc = paths.production_doc(production.code)
    if not doc.exists():
        raise PipelineError(f"No Production Doc at {doc}; run `pickup apply` to recreate it (with {{}}, or with decisions for any new Ideas waiting, since every run recreates missing docs). Nothing written.")
    text = read_text_exact(doc)
    if not has_section(text, SECTION):
        raise PipelineError(f"{doc} has no '## {SECTION}' heading; put it back, then retry. Nothing written.")
    return text
