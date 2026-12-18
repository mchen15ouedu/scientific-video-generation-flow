"""Pickup: the deterministic half of turning new Ideas into Productions.

`list_new_ideas` shows Claude what is new. Claude decides Questions, merges and
Parking inside the /pickup skill, then `apply_decisions` records them:

    {"productions": [{"question": "Why ...?", "ideas": ["I-1a2b3c4d", ...]}, ...],
     "parked":      [{"idea": "I-5e6f7a8b", "reason": "One line."}, ...]}
"""

from __future__ import annotations

from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_text_exact, write_text_atomic
from media_pipeline.idea_inbox import Idea, add_status_lines, read_ideas
from media_pipeline.paths import Paths
from media_pipeline.production_doc import create_production_doc
from media_pipeline.registry import Registry


def list_new_ideas(paths: Paths) -> dict:
    registry = Registry.load(paths.registry)
    new = _new_ideas(_read_inbox(paths), registry)
    return {"ideas": [{"id": idea.id, "text": idea.text} for idea in new.values()]}


def apply_decisions(paths: Paths, decisions: dict) -> dict:
    inbox_text = _read_inbox(paths)
    registry = Registry.load(paths.registry)
    new = _new_ideas(inbox_text, registry)
    _validate(decisions, new)
    texts = {idea_id: idea.text for idea_id, idea in new.items()}
    at = now()

    created = []
    for entry in decisions.get("productions", []):
        question = entry["question"].strip()
        code = registry.add_production(question, entry["ideas"], texts, at)
        created.append({"code": code, "question": question, "ideas": entry["ideas"]})
    parked = []
    for entry in decisions.get("parked", []):
        reason = entry["reason"].strip()
        registry.park(entry["idea"], texts[entry["idea"]], reason, at)
        parked.append({"idea": entry["idea"], "reason": reason})
    registry.save()

    # The registry is saved first, so a crash below is repaired by the next run
    # instead of creating the same Productions twice.
    for production in registry.productions():
        idea_texts = [registry.idea_text(idea_id) for idea_id in production.ideas]
        create_production_doc(paths.production_doc(production.code), production.code, production.question, idea_texts)
        paths.media_dir(production.code).mkdir(parents=True, exist_ok=True)
    _write_status_lines(paths, registry)

    for entry in created:
        entry["doc"] = str(paths.production_doc(entry["code"]))
    return {"productions": created, "parked": parked}


def _validate(decisions: dict, new: dict[str, Idea]) -> None:
    """Refuse the whole batch, listing every problem, before anything is written."""
    problems = []

    def check_keys(value, allowed: set[str], where: str) -> bool:
        if not isinstance(value, dict):
            problems.append(f"{where}: must be a JSON object")
            return False
        for key in sorted(set(value) - allowed):
            problems.append(f"{where}: unknown field {key!r} (allowed: {', '.join(sorted(allowed))})")
        return True

    def check_idea(idea_id, where):
        if not isinstance(idea_id, str) or idea_id not in new:
            problems.append(f"{where}: {idea_id} is not a new Idea (already handled, or not in the Idea Inbox)")

    if check_keys(decisions, {"productions", "parked"}, "decisions"):
        for key in ("productions", "parked"):
            if not isinstance(decisions.get(key, []), list):
                problems.append(f"decisions: {key!r} must be a list")
    if problems:
        raise PipelineError("decisions refused:\n  " + "\n  ".join(problems) + "\nNothing written.")

    in_productions: set[str] = set()
    for n, entry in enumerate(decisions.get("productions", []), 1):
        where = f"productions[{n}]"
        if not check_keys(entry, {"question", "ideas"}, where):
            continue
        if not _is_one_sentence_question(entry.get("question")):
            problems.append(f"{where}: question must be one sentence on one line, ending in '?'")
        ideas = entry.get("ideas")
        if not isinstance(ideas, list) or not ideas or len(ideas) != len(set(map(str, ideas))):
            problems.append(f"{where}: 'ideas' must list one or more distinct Idea IDs")
            continue
        for idea_id in ideas:
            check_idea(idea_id, where)
        in_productions.update(i for i in ideas if isinstance(i, str))

    parked: set[str] = set()
    for n, entry in enumerate(decisions.get("parked", []), 1):
        where = f"parked[{n}]"
        if not check_keys(entry, {"idea", "reason"}, where):
            continue
        idea_id = entry.get("idea")
        check_idea(idea_id, where)
        if idea_id in in_productions or idea_id in parked:
            problems.append(f"{where}: {idea_id} is decided more than once; Park it or use it, not both")
        parked.add(idea_id)
        reason = entry.get("reason")
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip().splitlines()) != 1:
            problems.append(f"{where}: reason must be one non-empty line")

    undecided = [idea_id for idea_id in new if idea_id not in in_productions and idea_id not in parked]
    if undecided:
        problems.append(
            f"undecided: {', '.join(undecided)}. Every new Idea becomes part of a Production or is Parked "
            "with a reason; decide each of these too"
        )

    if problems:
        raise PipelineError("decisions refused:\n  " + "\n  ".join(problems) + "\nNothing written.")


def _is_one_sentence_question(question) -> bool:
    if not isinstance(question, str):
        return False
    question = question.strip()
    return (
        question.endswith("?")
        and question.count("?") == 1
        and len(question.splitlines()) == 1
        and len(question) > 1
    )


def _new_ideas(inbox_text: str, registry: Registry) -> dict[str, Idea]:
    """Ideas with no status line that the registry has not handled, by ID."""
    new: dict[str, Idea] = {}
    for idea in read_ideas(inbox_text):
        if not idea.has_status and not registry.is_handled(idea.id):
            new.setdefault(idea.id, idea)
    return new


def _write_status_lines(paths: Paths, registry: Registry) -> None:
    # Re-read so an Idea the creator typed during this run is kept, not overwritten.
    inbox_text = _read_inbox(paths)
    statuses = {
        idea.id: _status_text(registry, idea.id)
        for idea in read_ideas(inbox_text)
        if not idea.has_status and registry.is_handled(idea.id)
    }
    updated = add_status_lines(inbox_text, statuses)
    if updated != inbox_text:
        write_text_atomic(paths.idea_inbox, updated)


def _status_text(registry: Registry, idea_id: str) -> str:
    outcome = registry.idea_outcome(idea_id)
    if "parked" in outcome:
        return f"Parked: {outcome['parked']}"
    parts = []
    for code in outcome["productions"]:
        production = registry.get(code)
        merged = f" (merged from {len(production.ideas)} Ideas)" if len(production.ideas) > 1 else ""
        parts.append(f"{code}: {production.question}{merged}")
    return " | ".join(parts)


def _read_inbox(paths: Paths) -> str:
    if not paths.idea_inbox.exists():
        raise PipelineError(f"No Idea Inbox at {paths.idea_inbox}")
    return read_text_exact(paths.idea_inbox)

