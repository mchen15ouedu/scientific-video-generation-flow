"""The Trend check (spec 59): the deterministic half of picking the next Production to research.

`plan` shows Claude every candidate: each Production waiting for research (its `research` is null
and it has no Script Approval), and the niches already in use. Claude sorts them into niches, studies
what audiences watch now and scores each one within its niche inside the /trends skill, then `write`
checks and records the comparison:

    {"niches": [{"name": "AI and energy", "productions": ["P003", "P004"], "best": "P003"}, ...],
     "scores": {"P003": {"attention": {"score": 5, "why": "One line [T1]."}, "peg": ..., "hook": ...,
                         "evidence": ..., "risk": ...}, ...},
     "next": {"production": "P003", "reason": "One line."},
     "trend_sources": [{"id": "T1", "title": "...", "outlet": "...", "url": "https://...", "date": "2026-12-10"}, ...]}

Records: registry first (each candidate's `niche`, and `trend_check`: the run), then the report
`content/trend-report.md` (generated, the one copy of its words), then the pick's `## Trend check`,
which links to the report and leaves every other doc. Trend sources show what audiences watch; they
are never evidence for a claim (`research_brief` refuses a claim citing one).
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_text_exact, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.production_doc import cell, count, has_section, remove_section, write_section
from media_pipeline.registry import Production, Registry

SECTION = "Trend check"
AFTER = "Ideas"  # the Trend check comes between Pickup and Research (build-spec order)
REPORT_LINK = "../../trend-report.md"  # from content/productions/P###/production-doc.md
NONE_WAITING = "No Production is waiting for research, so there is nothing to compare."
# What each score, 1 to 5, says about a Production, compared only within its niche.
CRITERIA = {
    "attention": "what audiences watch now",
    "peg": "a news or research hook",
    "hook": "how counterintuitive",
    "evidence": "whether 5 to 15 Sources can carry it",
    "risk": "platform risk: age limits, limited ads, Reels or TikTok suppression (5 = safest)",
}
NICHE_FIELDS = ("name", "productions", "best")
SCORE_FIELDS = ("score", "why")
NEXT_FIELDS = ("production", "reason")
SOURCE_FIELDS = ("id", "title", "outlet", "url", "date")
NICHE_CHARS = 40  # a niche's name is short: "Cities and rising water"
MIN_TREND_SOURCES = 3  # trend sources at least, so the scores rest on more than one report
TREND_ID = re.compile(r"\bT\d+\b")  # a trend source's ID, as a why cites it
TABLE_HEAD = "| Production | Question | " + " | ".join(name.capitalize() for name in CRITERIA) + " | Total |"


def plan(paths: Paths) -> dict:
    registry = Registry.load(paths.registry)
    waiting = candidates(registry)
    return {
        "candidates": [
            {"code": production.code, "question": production.question,
             "ideas": [registry.idea_text(idea) for idea in production.ideas], "niche": production.niche}
            for production in waiting
        ],
        "niches": niches_in_use(registry),
        "last_check": registry.trend_check(),
        "line": f"{count(len(waiting), 'Production')} waiting for research." if waiting
        else f"{NONE_WAITING} Nothing to write.",
    }


def write(paths: Paths, comparison) -> dict:
    """Check Claude's comparison and record it: registry first (each Production's niche, and the
    run), then the report, then the pick's `## Trend check`, which leaves every other doc."""
    registry = Registry.load(paths.registry)
    questions = {production.code: production.question for production in candidates(registry)}
    if not questions:
        raise PipelineError(f"{NONE_WAITING} Nothing written.")
    found = problems(comparison, list(questions))
    if not found:
        pick_doc = paths.production_doc(comparison["next"]["production"])
        if not pick_doc.exists():
            found.append(f"next: {comparison['next']['production']} has no Production Doc at {pick_doc}.")
    if found:
        raise PipelineError("The Trend check was refused:\n  - " + "\n  - ".join(found) + "\nNothing written.")
    at = now()
    for niche in comparison["niches"]:
        for code in niche["productions"]:
            registry.record_niche(code, niche["name"].strip())
    bests = {niche["name"].strip(): niche["best"] for niche in comparison["niches"]}
    pick = comparison["next"]
    registry.record_trend_check(at, bests, pick["production"], pick["reason"].strip())
    registry.save()
    write_text_atomic(paths.trend_report, report(comparison, questions, at))
    doc = paths.production_doc(pick["production"])
    pick_niche = next(name for name, best in bests.items() if best == pick["production"])
    write_text_atomic(doc, write_section(read_text_exact(doc), SECTION, section(at, pick_niche), after=AFTER))
    # The section moves to the new pick: every other doc that has it loses it. Every doc is looked at,
    # not only the last pick's, so a run that crashed before this point is repaired too.
    for production in registry.productions():
        other = paths.production_doc(production.code)
        if production.code != pick["production"] and other.exists():
            text = read_text_exact(other)
            if has_section(text, SECTION):
                write_text_atomic(other, remove_section(text, SECTION))
    return {
        "at": at,
        "niches": [{"name": niche["name"].strip(), "productions": niche["productions"], "best": niche["best"]}
                   for niche in comparison["niches"]],
        "next": pick["production"],
        "reason": pick["reason"].strip(),
        "report": str(paths.trend_report),
        "doc": str(doc),
    }


def problems(comparison, waiting: list[str]) -> list[str]:
    """Every rule the comparison breaks, so Claude can fix them all in one pass. `waiting`: the
    codes of the Productions waiting for research, each of which goes in exactly one niche."""
    found = _shape_problems(comparison)
    if found:
        return found
    sources = comparison["trend_sources"]
    source_ids = {source["id"] for source in sources}
    found += _niche_problems(comparison["niches"], waiting)
    found += _score_problems(comparison["scores"], waiting, source_ids)
    found += _next_problems(comparison["next"], [niche["best"] for niche in comparison["niches"]])
    found += _source_problems(sources)
    return found


def _shape_problems(comparison) -> list[str]:
    """The JSON has the fields, and the types, the comparison needs."""
    found = []

    def fields(value, wanted: tuple[str, ...], where: str) -> bool:
        if not isinstance(value, dict):
            found.append(f"{where} must be a JSON object with {', '.join(wanted)}.")
            return False
        found.extend(f"{where}: unknown field {key!r} (allowed: {', '.join(wanted)})."
                     for key in sorted(set(value) - set(wanted)))
        found.extend(f"{where}: {key!r} is missing." for key in wanted if key not in value)
        return not set(wanted) - set(value)

    if not fields(comparison, ("niches", "scores", "next", "trend_sources"), "The comparison"):
        return found
    if not isinstance(comparison["niches"], list) or not comparison["niches"]:
        found.append("niches must be a list of one or more niches.")
    else:
        for number, niche in enumerate(comparison["niches"], 1):
            where = f"niche {number}"
            if fields(niche, NICHE_FIELDS, where):
                if not isinstance(niche["name"], str):
                    found.append(f"{where}: name must be text.")
                if not isinstance(niche["productions"], list) or not all(isinstance(c, str) for c in niche["productions"]):
                    found.append(f"{where}: productions must be a list of Production codes.")
                if not isinstance(niche["best"], str):
                    found.append(f"{where}: best must be a Production code.")
    if not isinstance(comparison["scores"], dict):
        found.append("scores must be a JSON object: each Production's code, then its scores.")
    else:
        for code, given in comparison["scores"].items():
            if not isinstance(given, dict):
                found.append(f"{code}: scores must be a JSON object of {', '.join(CRITERIA)}.")
                continue
            for name, score in given.items():
                fields(score, SCORE_FIELDS, f"{code} {name}")
    fields(comparison["next"], NEXT_FIELDS, "next")
    if not isinstance(comparison["trend_sources"], list):
        found.append("trend_sources must be a list.")
    else:
        for number, source in enumerate(comparison["trend_sources"], 1):
            if fields(source, SOURCE_FIELDS, f"trend source {number}") and not all(
                    isinstance(source[key], str) for key in SOURCE_FIELDS):
                found.append(f"trend source {number}: {', '.join(SOURCE_FIELDS)} must each be text.")
    return found


def _niche_problems(niches: list[dict], waiting: list[str]) -> list[str]:
    """Every Production waiting for research is in exactly one niche, each niche named, holding one or
    more of them and its best among them."""
    found = []
    homes: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    for niche in niches:
        name = niche["name"].strip()
        if not _one_line(name) or len(name) > NICHE_CHARS:
            found.append(f"niche {niche['name']!r}: its name must be one short line of at most {NICHE_CHARS} characters.")
        if name.casefold() in names:
            found.append(f"niche {name!r} is named twice; put its Productions in one niche.")
        names[name.casefold()] = name
        if not niche["productions"]:
            found.append(f"{name}: a niche holds one or more Productions.")
        found += [f"{name}: {code} is listed more than once." for code in dict.fromkeys(niche["productions"])
                  if niche["productions"].count(code) > 1]
        for code in dict.fromkeys(niche["productions"]):
            if code not in waiting:
                found.append(f"{name}: {code} is not waiting for research (only {', '.join(waiting)} are).")
            homes.setdefault(code, []).append(name)
        if niche["best"] not in niche["productions"]:
            found.append(f"{name}: best {niche['best']} is not one of its Productions; a best is compared only "
                         "within its own niche.")
    for code in waiting:
        if code not in homes:
            found.append(f"{code} is in no niche. Every Production waiting for research goes in exactly one niche, "
                         "which may hold it alone.")
        elif len(homes[code]) > 1:
            found.append(f"{code} is in more than one niche ({', '.join(homes[code])}); put it in one.")
    return found


def _score_problems(scores: dict, waiting: list[str], source_ids: set[str]) -> list[str]:
    """Each Production waiting for research has a score from 1 to 5 on every criterion, each with a
    one-line why citing the trend sources it rests on."""
    found = []
    for code in scores:
        if code not in waiting:
            found.append(f"scores: {code} is not waiting for research.")
    for code in waiting:
        given = scores.get(code)
        if given is None:
            found.append(f"{code} has no scores; give {', '.join(CRITERIA)}.")
            continue
        found += [f"{code}: unknown score {name!r} (the scores are {', '.join(CRITERIA)})."
                  for name in given if name not in CRITERIA]
        for name in CRITERIA:
            where = f"{code} {name}"
            if name not in given:
                found.append(f"{where} is missing.")
                continue
            score, why = given[name]["score"], given[name]["why"]
            if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
                found.append(f"{where}: score must be a whole number from 1 to 5; found {json.dumps(score)}.")
            if not _one_line(why):
                found.append(f"{where}: why must be one non-empty line.")
                continue
            cites = TREND_ID.findall(why)
            if not cites:
                found.append(f"{where}: why must cite the trend sources it rests on, such as [T1].")
            found += [f"{where}: why cites {cite}, which is not a trend source." for cite in dict.fromkeys(cites)
                      if cite not in source_ids]
    return found


def _next_problems(pick: dict, bests: list[str]) -> list[str]:
    found = []
    if pick["production"] not in bests:
        found.append(f"next: {pick['production']} is not the best of a niche; pick one of {', '.join(bests)}.")
    if not _one_line(pick["reason"]):
        found.append("next: reason must be one non-empty line.")
    return found


def _source_problems(sources: list[dict]) -> list[str]:
    """At least `MIN_TREND_SOURCES` trend sources, `T1`, `T2`, ... in order, each with its title,
    outlet, link and date."""
    found = []
    if len(sources) < MIN_TREND_SOURCES:
        found.append(f"trend_sources: {len(sources)} given; at least {MIN_TREND_SOURCES} are needed, so the "
                     "scores rest on more than one report.")
    ids = [source["id"] for source in sources]
    if ids != [f"T{n}" for n in range(1, len(sources) + 1)]:
        found.append(f"Trend source IDs must run T1 to T{len(sources)} in order; found {', '.join(ids)}.")
    for source in sources:
        where = source["id"]
        for key in ("title", "outlet"):
            if not _one_line(source[key]):
                found.append(f"{where}: {key} must be one non-empty line.")
        url = urlsplit(source["url"].strip())
        if url.scheme not in ("http", "https") or not url.hostname:
            found.append(f"{where}: url must be its http or https address.")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", source["date"]):
            found.append(f"{where}: date must be YYYY-MM-DD.")
    return found


def _one_line(text) -> bool:
    return isinstance(text, str) and bool(text.strip()) and len(text.strip().splitlines()) == 1


def section(at: str, niche: str) -> str:
    """The pick's `## Trend check`: a pointer to the report, which holds the words."""
    return (f"Picked to research next by the Trend check of {at[:10]}, the best of its niche, {niche}. Its scores, why "
            f"it was picked and the trend sources are in [the trend report]({REPORT_LINK}), the one copy.")


def report(comparison: dict, questions: dict[str, str], at: str) -> str:
    """The Trend check's report: per niche its table of scores, its best and why each score; then the
    pick and why; then the trend sources as links. The one copy of these words."""
    pick = comparison["next"]["production"]
    pick_niche = next(niche["name"].strip() for niche in comparison["niches"] if pick in niche["productions"])
    lines = [
        "# Trend check",
        "",
        f"_Written by `trends write` on {at[:10]}. Generated: the next Trend check replaces this report, so edits "
        "here are lost._",
        "",
        "Each Production is compared only with the others in its niche. Scores run 1 to 5: "
        + "; ".join(f"**{name}**, {meaning}" for name, meaning in CRITERIA.items()) + ".",
    ]
    for niche in comparison["niches"]:
        lines += ["", f"## Niche: {niche['name'].strip()}", "", TABLE_HEAD, "|---" * (len(CRITERIA) + 3) + "|"]
        for code in niche["productions"]:
            values = [comparison["scores"][code][name]["score"] for name in CRITERIA]
            shown = f"**{code}**" if code == niche["best"] else code
            lines.append(f"| {shown} | {cell(questions[code])} | " + " | ".join(map(str, values)) + f" | {sum(values)} |")
        lines += ["", f"Best of this niche: **{niche['best']}**, compared only with the Productions above.", "",
                  "Why each score:", ""]
        lines += [f"- **{code}** {name} {comparison['scores'][code][name]['score']}: "
                  f"{comparison['scores'][code][name]['why'].strip()}"
                  for code in niche["productions"] for name in CRITERIA]
    lines += [
        "", f"## Next: {pick}", "",
        f"**{pick}** (best of {pick_niche}): {questions[pick]}", "",
        f"Why: {comparison['next']['reason'].strip()}", "",
        f"You choose: `/research` with no code takes {pick} first; `/research P###` researches another.",
        "", "## Trend sources", "",
        "_What audiences watch now, as the scores cite it. A trend source is never evidence for a claim: research "
        "finds the Sources for those._",
        "",
    ]
    lines += [f"- **{source['id']}** · [{_link_text(source['title'])}]({source['url'].strip()}). "
              f"{source['outlet'].strip()}, {source['date']}." for source in comparison["trend_sources"]]
    return "\n".join(lines) + "\n"


def _link_text(text: str) -> str:
    """Text made safe inside a Markdown link's brackets."""
    return text.strip().replace("[", "\\[").replace("]", "\\]")


def candidates(registry: Registry) -> list[Production]:
    """The Productions waiting for research: no Research Brief, not Parked, no Script Approval."""
    return [production for production in registry.productions()
            if production.research is None and not production.script_approved]


def niches_in_use(registry: Registry) -> list[dict]:
    """Every niche a Production is in, with its members, in the order of their codes."""
    members: dict[str, list[str]] = {}
    for production in registry.productions():
        if production.niche:
            members.setdefault(production.niche, []).append(production.code)
    return [{"name": name, "productions": codes} for name, codes in members.items()]
