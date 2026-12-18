"""The Timed Script format: the JSON Claude writes, its checks, the record later
stages read, and its Markdown.

Channel format (docs/build-spec.md): a 4-7 min Master that opens on the stakes,
then the Question, gives the short answer within 30 s, then evidence Segments told
as a chain of questions, "what we don't know yet" and a tease of the Follow-up
Questions; 3 Shorts built from Segments, each opening with a Hook.

A line is a fact, plain narration, or a conjecture (`"conjecture": true`): a step
the evidence supports but doesn't prove, marked as one and resting on Source IDs.
Each evidence Segment's title is its question, and it ends on a conjecture unless
it is marked `"evidence": true`. What breaks these is flagged, not refused, like a
factual sentence with no Source; `question_chain` gives the chain the doc and the
Reading Sheet show.

The Reveal (`"reveal": true`) marks the lines that land the Research Brief's Reveal,
the evidence's correction of a belief a viewer likely holds, each with its Source IDs.
A script with none is refused, and so is one with no Short opening on it as its Hook;
a closing Segment that never comes back to it is flagged. When research found no
Reveal, the script marks none and is flagged, since going ahead is the creator's call.

Claude writes the script as JSON (fields in `FIELDS`; see README.md, "Timed
Script"). `check` lists every rule it breaks. `build` turns a script that passed
into the record saved as timed-script.json: stable IDs for every Segment, line,
Shot, Short and Hook, word counts, target times, flagged sentences and the cost
estimate. `render` turns that record into the Production Doc's `## Timed Script`.
"""

from __future__ import annotations

import re
from dataclasses import asdict

from media_pipeline.clock import mmss
from media_pipeline.estimates import Estimates, Pace
from media_pipeline.production_doc import cell

MASTER_SECONDS = (240, 420)  # 4-7 min
SHORT_ANSWER_BY_SECONDS = 30
AI_SECONDS_MAX = 180  # about 3 min of AI Shots per Production (build spec, stage 7)
SHORT_SECONDS = (30, 60)
SHORT_CEILING = 180  # seconds: the longest Short YouTube (since 2024-10) and Instagram Reels accept
SHORTS = 3
FOLLOW_UPS = (4, 5)
SCHEMA_VERSION = 1

ROLES = {
    "question": "The Question",
    "short-answer": "Short answer",
    "evidence": "Evidence",
    "what-we-dont-know": "What we don't know yet",
    "follow-up-tease": "Follow-up tease",
}
ORDER = "question, short-answer, two or more evidence, what-we-dont-know, follow-up-tease"
SHOT_KINDS = {"chart": "Chart", "map": "Map", "diagram": "Diagram", "stock": "Stock footage", "ai": "AI Shot"}
GRAPHIC_KINDS = ("chart", "map", "diagram")
DATA_KINDS = ("chart", "map")  # built from a dataset in the Research Brief, so each names its Source
GAPS = {"limits": "the limits", "disagreements": "the disagreements", "open_questions": "the open questions"}
DRAWN_FROM = {**GAPS, "new": "a new idea"}

# The script's JSON fields: name -> (required, JSON type).
FIELDS = {
    "script": {"segments": (True, list), "shorts": (True, list), "follow_ups": (True, list)},
    "segment": {"id": (True, str), "role": (True, str), "title": (True, str), "lines": (True, list),
                "shots": (True, list), "evidence": (False, bool)},
    "line": {"text": (True, str), "factual": (True, bool), "sources": (True, list), "conjecture": (False, bool),
             "reveal": (False, bool)},
    "shot": {"kind": (True, str), "direction": (True, str), "source": (False, str), "lines": (False, list)},
    "short": {"segments": (True, list), "question": (False, str), "hook": (True, dict)},
    "follow-up": {"question": (True, str), "drawn_from": (True, str)},
}
JSON_TYPE_WORDS = {str: "text", bool: "true or false", list: "a list", dict: "a JSON object"}

NO_SOURCE = "Factual, but cites no Source ID from the Research Brief."
NUMBER_NO_SOURCE = "Has a number but cites no Source ID; if it states a fact, cite the Source."
CONJECTURE_NO_MARKER = (
    "A conjecture, but nothing marks it as one: say so, as in \"Our conjecture: ...\" or \"Our best guess: ...\"."
)
CONJECTURE_NO_SOURCE = "A conjecture, but it cites no Source ID for the evidence it rests on."
TITLE_NOT_A_QUESTION = "An evidence Segment's title is the question it answers, but this one doesn't end in '?'."
NO_CONJECTURE = "An evidence Segment ends on a marked conjecture, but this one has none."
NO_CALLBACK = "The closing Segment never comes back to the Reveal: close on it, in a line marked \"reveal\": true."
NO_REVEAL_FOUND = ("The Research Brief found no Reveal, so the script has none. You decide whether to go ahead without "
                   "one: approve it as it is, or ask for more research.")
PEOPLE_THINK_NO_SOURCE = ("Says what most people think, with no Source: frame it as the viewer's own assumption "
                          "(\"you'd think ...\"), or cite the survey that shows it.")
# A line claiming what people in general believe ("most people think", "everyone knows") states a fact
# about them, which only a survey can back; the Reveal's belief is framed as the viewer's assumption instead.
WHAT_PEOPLE_THINK = re.compile(
    r"\b(?:most|many|lots of) (?:people|of us|viewers)\b|\b(?:everyone|everybody|the public)\b", re.IGNORECASE
)
BELIEF_VERB = re.compile(r"\b(?:think|thinks|thought|believe[sd]?|assume[sd]?|knows?|blames?|blamed|expects?)\b",
                         re.IGNORECASE)
# Words that mark a line as a conjecture, as the Style Guide's "Our conjecture: ..." does.
CONJECTURE_MARKER = re.compile(r"\b(conjectur\w*|guess\w*|suspect\w*|think\w*|probably|likely|perhaps|maybe)\b",
                               re.IGNORECASE)


def check(script, *, source_ids: set[str], peg_ids: set[str], pace: Pace, reveal: dict | None = None) -> list[str]:
    """Every rule the script breaks, so Claude can fix them all in one pass.

    `reveal` is the Research Brief's Reveal (`research_brief.reveal`): the script must land it, unless
    research found none. None skips that rule, for words adopted into an approved script, which keep
    the lines marked when it was written."""
    found = _shape_problems(script)
    if found:
        return found
    segments = script["segments"]
    found += _segment_problems(segments, source_ids, peg_ids)
    if not found:
        found += _timing_problems(segments, pace)
    short_found = _short_problems(script["shorts"], segments, source_ids, peg_ids)
    found += short_found
    if not short_found:
        found += _short_length_problems(script["shorts"], segments, pace)
    found += _follow_up_problems(script["follow_ups"])
    if reveal is not None:
        found += _reveal_problems(script, reveal)
    return found


# Shape: the JSON has the fields and types `FIELDS` lists.


def _shape_problems(script) -> list[str]:
    if not isinstance(script, dict):
        return ["The Timed Script must be a JSON object with segments, shorts and follow_ups."]
    found = _field_problems(script, "script", "")
    if found:
        return found
    for n, segment in enumerate(script["segments"], 1):
        where = f"segment {n}"
        if not isinstance(segment, dict):
            found.append(f"{where} must be a JSON object.")
            continue
        if isinstance(segment.get("id"), str):
            where = segment["id"]
        found += _field_problems(segment, "segment", where)
        for m, item in enumerate(segment.get("lines", []) if isinstance(segment.get("lines"), list) else [], 1):
            found += _line_shape(item, f"{where} line {m}")
        for m, shot in enumerate(segment.get("shots", []) if isinstance(segment.get("shots"), list) else [], 1):
            found += _item_shape(shot, "shot", f"{where} shot {m}")
            if isinstance(shot, dict) and isinstance(shot.get("lines"), list):
                if not all(isinstance(number, int) and not isinstance(number, bool) for number in shot["lines"]):
                    found.append(f"{where} shot {m}: 'lines' must list line numbers, such as [1, 2].")
    for n, short in enumerate(script["shorts"], 1):
        where = f"Short {n}"
        found += _item_shape(short, "short", where)
        if isinstance(short, dict):
            if isinstance(short.get("segments"), list) and not all(isinstance(s, str) for s in short["segments"]):
                found.append(f'{where}: \'segments\' must list Segment IDs as text, such as "seg1".')
            if isinstance(short.get("hook"), dict):
                found += _line_shape(short["hook"], f"{where} hook")
    for n, follow_up in enumerate(script["follow_ups"], 1):
        found += _item_shape(follow_up, "follow-up", f"follow-up {n}")
    return found


def _line_shape(item, where: str) -> list[str]:
    found = _item_shape(item, "line", where)
    if isinstance(item, dict) and isinstance(item.get("sources"), list):
        if not all(isinstance(cite, str) for cite in item["sources"]):
            found.append(f'{where}: \'sources\' must list Source IDs as text, such as "S1".')
    return found


def _item_shape(item, kind: str, where: str) -> list[str]:
    if not isinstance(item, dict):
        return [f"{where} must be a JSON object."]
    return _field_problems(item, kind, where)


def _field_problems(value: dict, kind: str, where: str) -> list[str]:
    """Missing required fields, fields of the wrong JSON type, and unknown fields."""
    fields = FIELDS[kind]
    prefix = f"{where}: " if where else ""
    found = []
    for key, (required, json_type) in fields.items():
        if key not in value:
            if required:
                found.append(f"{prefix}'{key}' is missing.")
        elif not isinstance(value[key], json_type):
            found.append(f"{prefix}'{key}' must be {JSON_TYPE_WORDS[json_type]}.")
    found += [
        f"{prefix}unknown field '{key}' (allowed: {', '.join(fields)})." for key in sorted(set(value) - set(fields))
    ]
    return found


# Segments: IDs, order, narration lines and visual direction.


def _segment_problems(segments: list[dict], source_ids: set[str], peg_ids: set[str]) -> list[str]:
    found = []
    ids = [segment["id"] for segment in segments]
    if ids != [f"seg{n}" for n in range(1, len(segments) + 1)]:
        found.append(f"Segment IDs must run seg1 to seg{len(segments)} in order; found {', '.join(ids)}.")
    found += _order_problems([segment["role"] for segment in segments])
    for segment in segments:
        where = segment["id"]
        if not _one_line(segment["title"]):
            found.append(f"{where}: title must be one non-empty line.")
        if not segment["lines"]:
            found.append(f"{where} has no narration lines.")
        for number, item in enumerate(segment["lines"], 1):
            found += _line_problems(item, f"{where} line {number}", source_ids, peg_ids)
        if segment["role"] == "question" and not any(item["text"].strip().endswith("?") for item in segment["lines"]):
            found.append(f"{where} opens the Master and must ask the Question; no line ends with '?'.")
        if segment.get("evidence") and segment["role"] != "evidence":
            found.append(f"{where}: 'evidence' marks an evidence Segment with no conjecture; only an evidence Segment "
                         "takes it.")
        elif segment.get("evidence") and _conjectures(segment):
            found.append(f"{where} has a conjecture, so leave out 'evidence': it marks an evidence Segment with none.")
        found += _shot_problems(segment, source_ids)
    return found


def _order_problems(roles: list[str]) -> list[str]:
    unknown = [role for role in roles if role not in ROLES]
    if unknown:
        return [f"Unknown Segment role {', '.join(map(repr, unknown))}; use one of {', '.join(ROLES)}."]
    evidence = len(roles) - 4
    expected = ["question", "short-answer", *["evidence"] * evidence, "what-we-dont-know", "follow-up-tease"]
    if evidence < 2 or roles != expected:
        return [f"Segments must run {ORDER}; found {', '.join(roles) or 'none'}."]
    return []


def _line_problems(item: dict, where: str, source_ids: set[str], peg_ids: set[str]) -> list[str]:
    found = []
    if not _one_line(item["text"]):
        found.append(f"{where}: text must be one non-empty line.")
    elif _sentence_count(item["text"]) > 1:
        found.append(
            f"{where} holds more than one sentence; give each sentence its own line, with its own Source IDs."
        )
    for cite in item["sources"]:
        if cite in peg_ids:
            found.append(f"{where} cites {cite}, a News Peg. A News Peg never supports a claim.")
        elif cite not in source_ids:
            found.append(f"{where} cites {cite}, which is not a Source in the Research Brief.")
    if item.get("conjecture") and item["factual"]:
        found.append(f"{where}: a conjecture isn't a fact; set factual to false.")
    if item.get("reveal") and not item["sources"]:
        found.append(f"{where} is the Reveal, so it needs the Source IDs that show the correction.")
    if item.get("reveal") and item.get("conjecture"):
        found.append(f"{where}: the Reveal is the evidence's correction, not a conjecture; mark it one or the other.")
    return found


def _shot_problems(segment: dict, source_ids: set[str]) -> list[str]:
    where, shots = segment["id"], segment["shots"]
    if not shots:
        return [f"{where} has no visual direction: give it at least one Shot ({', '.join(SHOT_KINDS)})."]
    found = []
    for number, shot in enumerate(shots, 1):
        label = f"{where} shot {number}"
        if shot["kind"] not in SHOT_KINDS:
            found.append(f"{label}: kind {shot['kind']!r} is not a Shot kind; use one of {', '.join(SHOT_KINDS)}.")
        if not _one_line(shot["direction"]):
            found.append(f"{label}: direction must be one non-empty line describing what is on screen.")
        source = shot.get("source")
        if shot["kind"] in DATA_KINDS and source is None:
            found.append(f"{label}: a {shot['kind']} is built from a dataset in the Research Brief; name its 'source'.")
        if source is not None and source not in source_ids:
            found.append(f"{label}: source {source} is not a Source in the Research Brief.")
    covered = _shot_lines(segment)
    if covered is None:
        found.append(f"{where} has {len(shots)} Shots, so each needs 'lines': the line numbers it covers.")
    elif [n for numbers in covered for n in numbers] != list(range(1, len(segment["lines"]) + 1)):
        found.append(
            f"{where}: the Shots' 'lines' must cover lines 1 to {len(segment['lines'])} once each, in order; "
            f"found {covered}."
        )
    return found


def _shot_lines(segment: dict) -> list[list[int]] | None:
    """The line numbers each Shot covers; a Segment's only Shot covers all of it. None if not given."""
    shots = segment["shots"]
    if len(shots) == 1 and "lines" not in shots[0]:
        return [list(range(1, len(segment["lines"]) + 1))]
    if any("lines" not in shot for shot in shots):
        return None
    return [shot["lines"] for shot in shots]


# Timing: length, the 30-second answer, and the AI Shot allowance, at the speaking pace.


def _timing_problems(segments: list[dict], pace: Pace) -> list[str]:
    found = []
    words = [_segment_words(segment) for segment in segments]
    total = pace.seconds(sum(words))
    low, high = MASTER_SECONDS
    if not low <= total <= high:
        found.append(
            f"The Master runs about {mmss(total)} ({sum(words)} words at {pace.words_per_minute:g} words/min); "
            f"it must run {mmss(low)} to {mmss(high)}, which is {pace.words(low)} to {pace.words(high)} words."
        )
    answer_end = pace.seconds(words[0] + words[1])
    if answer_end > SHORT_ANSWER_BY_SECONDS:
        found.append(
            f"The short answer ends at about {mmss(answer_end)}; it must end by {mmss(SHORT_ANSWER_BY_SECONDS)}, "
            f"so the Question and short answer together get {pace.words(SHORT_ANSWER_BY_SECONDS)} words at most "
            f"(they have {words[0] + words[1]})."
        )
    ai = sum(
        seconds
        for segment in segments
        for shot, seconds in zip(segment["shots"], _shot_seconds(segment, pace))
        if shot["kind"] == "ai"
    )
    if ai > AI_SECONDS_MAX:
        found.append(
            f"AI Shots cover about {ai:.0f} s of narration; a Production gets about {AI_SECONDS_MAX} s at most. "
            "Use graphics or stock footage for some of them."
        )
    return found


def _segment_words(segment: dict) -> int:
    return sum(word_count(item["text"]) for item in segment["lines"])


def _shot_seconds(segment: dict, pace: Pace) -> list[float]:
    counts = [word_count(item["text"]) for item in segment["lines"]]
    return [pace.seconds(sum(counts[n - 1] for n in numbers)) for numbers in _shot_lines(segment)]


# Shorts and their Hooks.


def _short_problems(shorts: list[dict], segments: list[dict], source_ids: set[str], peg_ids: set[str]) -> list[str]:
    if len(shorts) != SHORTS:
        return [f"There are {len(shorts)} Shorts; a Production has exactly {SHORTS}."]
    found = []
    roles = {segment.get("id"): segment.get("role") for segment in segments if isinstance(segment, dict)}
    by_role = {role: sid for sid, role in reversed(roles.items())}
    opening = [by_role.get("question"), by_role.get("short-answer")]
    for number, short in enumerate(shorts, 1):
        where = f"Short {number}"
        unknown = [sid for sid in short["segments"] if sid not in roles]
        if unknown:
            found.append(f"{where} uses {', '.join(unknown)}, which is not a Segment of this script.")
        elif number == 1 and short["segments"] != opening:
            found.append(f"Short 1 covers the Question and the short answer: its segments must be {opening}.")
        elif number > 1 and (len(short["segments"]) != 1 or roles[short["segments"][0]] != "evidence"):
            found.append(f"{where} covers one evidence Segment, framed as its own small question.")
        if number == 1 and "question" in short:
            found.append("Short 1 asks the Production's own Question; leave out its 'question'.")
        if number > 1 and not (_one_line(short.get("question")) and short["question"].strip().endswith("?")):
            found.append(f"{where}: 'question' must be the small question it answers: one line ending in '?'.")
        found += _line_problems(short["hook"], f"{where} hook", source_ids, peg_ids)
    picked = [short["segments"][0] for short in shorts[1:] if short["segments"]]
    if len(picked) == 2 and picked[0] == picked[1]:
        found.append(f"Shorts 2 and 3 must cover two different evidence Segments; both use {picked[0]}.")
    return found


def _short_length_problems(shorts: list[dict], segments: list[dict], pace: Pace) -> list[str]:
    """A Short, its Hook plus its Segments, must be estimated at 30 to 60 s at the pace."""
    words_of = {segment["id"]: _segment_words(segment) for segment in segments}
    low, high = SHORT_SECONDS
    found = []
    for number, short in enumerate(shorts, 1):
        words = word_count(short["hook"]["text"]) + sum(words_of[sid] for sid in short["segments"])
        seconds = pace.seconds(words)
        if not low <= seconds <= high:
            found.append(
                f"Short {number} is estimated at about {seconds:.1f} s ({words} words with its Hook at "
                f"{pace.words_per_minute:g} words/min); a Short runs {low} to {high} s, which is {pace.words(low)} to "
                f"{pace.words(high)} words."
            )
    return found


# Follow-up candidates.


def _follow_up_problems(follow_ups: list[dict]) -> list[str]:
    low, high = FOLLOW_UPS
    found = []
    if not low <= len(follow_ups) <= high:
        found.append(f"There are {len(follow_ups)} Follow-up candidates; list {low} to {high}.")
    for number, item in enumerate(follow_ups, 1):
        where = f"follow-up {number}"
        if not (_one_line(item["question"]) and item["question"].strip().endswith("?")):
            found.append(f"{where}: question must be one line ending in '?'.")
        if item["drawn_from"] not in DRAWN_FROM:
            found.append(f"{where}: drawn_from {item['drawn_from']!r} must be one of {', '.join(DRAWN_FROM)}.")
    from_gaps = sum(item["drawn_from"] in GAPS for item in follow_ups)
    if follow_ups and from_gaps * 2 <= len(follow_ups):
        found.append(
            f"Only {from_gaps} of {len(follow_ups)} Follow-up candidates come from \"What the evidence doesn't say\"; "
            "most must (drawn_from limits, disagreements or open_questions)."
        )
    return found


# The Reveal: the lines that land the Research Brief's Reveal.


def _reveal_problems(script: dict, reveal: dict) -> list[str]:
    """The script lands the Brief's Reveal in lines marked `reveal`, and one Short opens on it. When
    research found none, no line is marked: `build` flags the script for the creator to decide."""
    landing = {segment["id"] for segment in script["segments"]
               if any(item.get("reveal") for item in segment["lines"])}
    if "none_found" in reveal:
        if landing or any(short["hook"].get("reveal") for short in script["shorts"]):
            return [
                f"The Research Brief found no Reveal ({reveal['none_found']}), so no line is marked \"reveal\": true. "
                "Leave the marks out, or research the Reveal again first."
            ]
        return []
    if not landing:
        return [
            "The script has no Reveal line. Mark the lines that land the Research Brief's Reveal (the evidence's "
            "correction of the belief a viewer likely holds) \"reveal\": true, with their Source IDs."
        ]
    if not any(short["hook"].get("reveal") and landing & set(short["segments"]) for short in script["shorts"]):
        return [
            "No Short is built on the Reveal: one Short covers a Segment with a Reveal line and opens on the Reveal "
            "as its Hook, marked \"reveal\": true."
        ]
    return []


# Small predicates.


def word_count(text: str) -> int:
    """Spoken words: whitespace-separated tokens holding a letter or digit."""
    return sum(1 for token in text.split() if any(char.isalnum() for char in token))


ABBREVIATIONS = {"e.g.", "i.e.", "etc.", "vs.", "dr.", "mr.", "mrs.", "ms.", "st.", "mt.", "no.", "approx.", "ca.",
                 "fig.", "jr.", "sr.", "inc.", "co.", "km.", "ft."}
INITIALISM = re.compile(r"(?:[A-Za-z]\.)+")


def _sentence_count(text: str) -> int:
    """Sentences in `text`: an end mark followed by a capitalised word starts a new one,
    except after an abbreviation or initialism such as "e.g." or "U.S."."""
    tokens = text.split()
    count = 1
    for token, following in zip(tokens, tokens[1:]):
        word = token.rstrip("\"'”’)")
        if not word.endswith((".", "!", "?")):
            continue
        if word.lower() in ABBREVIATIONS or INITIALISM.fullmatch(word):
            continue
        start = following.lstrip("\"'“‘(")
        if start[:1].isupper() or start[:1].isdigit():
            count += 1
    return count


def _one_line(text) -> bool:
    return isinstance(text, str) and bool(text.strip()) and len(text.strip().splitlines()) == 1


# The record: what later stages read.


def build(script: dict, *, code: str, question: str, estimates: Estimates, at: str, style_guide: dict,
          reveal: dict | None = None) -> dict:
    """The timed-script.json record for a script that passed `check`, given the same `reveal`."""
    pace = estimates.pace
    flags: list[dict] = []
    if reveal is not None and "none_found" in reveal:
        flags.append({"script": code, "text": reveal["none_found"], "reason": NO_REVEAL_FOUND})
    segments = []
    spoken = 0  # words before the current Segment
    for segment in script["segments"]:
        sid = segment["id"]
        flags += _segment_flags(segment)
        if reveal is not None and "none_found" not in reveal and segment is script["segments"][-1]:
            flags += _callback_flags(segment)
        lines = []
        for number, item in enumerate(segment["lines"], 1):
            lines.append(_line_record(item, f"{sid}.l{number}", flags))
        words = sum(item["words"] for item in lines)
        shots = []
        offset = spoken
        for number, (shot, numbers) in enumerate(zip(segment["shots"], _shot_lines(segment)), 1):
            shot_words = sum(lines[n - 1]["words"] for n in numbers)
            shots.append(
                {
                    "id": f"{sid}.shot{number}",
                    "kind": shot["kind"],
                    "direction": shot["direction"].strip(),
                    **({"source": shot["source"]} if "source" in shot else {}),
                    "lines": [lines[n - 1]["id"] for n in numbers],
                    "start": _seconds(pace, offset),
                    "end": _seconds(pace, offset + shot_words),
                    "estimated_seconds": _seconds(pace, shot_words),
                }
            )
            offset += shot_words
        segments.append(
            {
                "id": sid,
                "role": segment["role"],
                "title": segment["title"].strip(),
                **({"evidence": True} if segment.get("evidence") else {}),
                "start": _seconds(pace, spoken),
                "end": _seconds(pace, spoken + words),
                "words": words,
                "lines": lines,
                "shots": shots,
            }
        )
        spoken += words

    words_of = {segment["id"]: segment["words"] for segment in segments}
    shorts = []
    for number, short in enumerate(script["shorts"], 1):
        hook = _line_record(short["hook"], f"short{number}.hook", flags)
        shorts.append(
            {
                "id": f"short{number}",
                "segments": list(short["segments"]),
                "question": question if number == 1 else short["question"].strip(),
                "hook": hook,
                "estimated_seconds": _seconds(pace, hook["words"] + sum(words_of[sid] for sid in short["segments"])),
            }
        )
    return {
        "schema": SCHEMA_VERSION,
        "code": code,
        "question": question,
        "written": at,
        "style_guide": {"approved": style_guide["at"], "sha256": style_guide["sha256"]},
        "pace": {"words_per_minute": pace.words_per_minute, "measured": pace.measured},
        "words": spoken,
        "estimated_seconds": _seconds(pace, spoken),
        "segments": segments,
        "shorts": shorts,
        "follow_ups": [{"question": f["question"].strip(), "drawn_from": f["drawn_from"]} for f in script["follow_ups"]],
        "flags": flags,
        "cost": _cost(segments, estimates),
    }


def _segment_flags(segment: dict) -> list[dict]:
    """An evidence Segment asks a question in its title and ends on a conjecture, unless marked evidence only."""
    if segment["role"] != "evidence":
        return []
    title = segment["title"].strip()
    reasons = [TITLE_NOT_A_QUESTION] if not title.endswith("?") else []
    reasons += [NO_CONJECTURE] if not (_conjectures(segment) or segment.get("evidence")) else []
    return [{"segment": segment["id"], "text": title, "reason": reason} for reason in reasons]


def _callback_flags(segment: dict) -> list[dict]:
    """The closing Segment comes back to the Reveal, the takeaway a viewer would repeat to a friend."""
    if any(item.get("reveal") for item in segment["lines"]):
        return []
    return [{"segment": segment["id"], "text": segment["title"].strip(), "reason": NO_CALLBACK}]


def _conjectures(segment: dict) -> list[dict]:
    """A Segment's conjecture lines, in a script or in its record."""
    return [item for item in segment["lines"] if item.get("conjecture")]


def _line_record(item: dict, line_id: str, flags: list[dict]) -> dict:
    text = item["text"].strip()
    record = {"id": line_id, "text": text, "factual": item["factual"],
              **({"conjecture": True} if item.get("conjecture") else {}),
              **({"reveal": True} if item.get("reveal") else {}), "sources": list(item["sources"]),
              "words": word_count(text)}
    reason = line_flag(item)
    if reason:
        record["flag"] = reason
        flags.append({"line": line_id, "text": text, "reason": reason})
    return record


def line_flag(item: dict) -> str | None:
    """Why `build` flags a line (or Hook) of the script or its record, or None: a fact or a number
    with no Source, a conjecture without its marker or its Source."""
    text = item["text"].strip()
    if item.get("conjecture"):
        reasons = [CONJECTURE_NO_MARKER] if not CONJECTURE_MARKER.search(text) else []
        reasons += [CONJECTURE_NO_SOURCE] if not item["sources"] else []
        return " ".join(reasons) or None
    if not item["sources"] and item["factual"]:
        return NO_SOURCE
    if not item["sources"] and any(char.isdigit() for char in text):
        return NUMBER_NO_SOURCE
    if not item["sources"] and WHAT_PEOPLE_THINK.search(text) and BELIEF_VERB.search(text):
        return PEOPLE_THINK_NO_SOURCE
    return None


def _cost(segments: list[dict], estimates: Estimates) -> dict:
    rates = estimates.rates
    shots, ai_seconds, ai_usd, other_usd = [], 0.0, 0.0, 0.0
    for segment in segments:
        for shot in segment["shots"]:
            if shot["kind"] == "ai":
                usd = shot["estimated_seconds"] * rates.ai_usd_per_second * rates.ai_versions_per_shot
                ai_seconds += shot["estimated_seconds"]
                ai_usd += usd
            else:
                usd = rates.graphic_usd_per_shot if shot["kind"] in GRAPHIC_KINDS else rates.stock_usd_per_shot
                other_usd += usd
            shots.append({"shot": shot["id"], "kind": shot["kind"], "seconds": shot["estimated_seconds"],
                          "usd": round(usd, 2)})
    return {
        "currency": "USD",
        "rates": asdict(rates),
        "shots": shots,
        "ai_seconds": round(ai_seconds, 1),
        "expected_usd": round(ai_usd + other_usd, 2),
        "worst_case_usd": round(ai_usd * (1 + rates.max_regenerations) + other_usd, 2),
    }


def _seconds(pace: Pace, words: int) -> float:
    return round(pace.seconds(words), 1)


# Rendering.


def render(record: dict, estimates: Estimates) -> str:
    """The Production Doc's `## Timed Script` body for a record from `build`."""
    pace = estimates.pace
    flags = record["flags"]
    lines = [
        f"_Written {record['written'][:10]}, following the Style Guide you approved on "
        f"{record['style_guide']['approved'][:10]}. Estimated length {mmss(record['estimated_seconds'])} "
        f"({record['words']} words at {pace.describe()}). {len(record['segments'])} Segments, "
        f"{len(record['shorts'])} Shorts, {_flagged(flags)}._",
        "",
    ]
    for flag in flags:
        if "script" in flag:  # research found no Reveal: going ahead without one is the creator's call
            lines += [f"**No Reveal.** {flag['text']} _{flag['reason']}_", ""]
    flagged_lines = [flag for flag in flags if "line" in flag]
    flagged_segments = [flag for flag in flags if "segment" in flag]
    if flagged_lines:
        lines += ["**Flagged sentences.** Each needs a Source ID from the Research Brief, a rewrite, or a cut.", ""]
        lines += [f"- {line_label(flag['line'])}: {flag['text']} _{flag['reason']}_" for flag in flagged_lines]
        lines.append("")
    if flagged_segments:
        lines += ["**Flagged Segments.** Each evidence Segment asks a question in its title and ends on a marked "
                  "conjecture (the Style Guide's chain of questions), and the closing Segment comes back to the "
                  "Reveal. Each needs a rewrite, unless you accept it as it is.", ""]
        lines += [f"- Segment {flag['segment'].removeprefix('seg')}: {flag['text']} _{flag['reason']}_"
                  for flag in flagged_segments]
        lines.append("")

    lines += _render_chain(record)
    lines += ["### Segments", ""]
    for number, segment in enumerate(record["segments"], 1):
        lines += [
            f"#### {number} · {segment['title']} · {mmss(segment['start'])}–{mmss(segment['end'])}",
            "",
            f"_{ROLES[segment['role']]}{' · evidence only, no conjecture' if segment.get('evidence') else ''} · "
            f"{segment['words']} words_",
            "",
        ]
        many = len(segment["shots"]) > 1
        for shot in segment["shots"]:
            covers = f"lines {_line_span(shot['lines'])} · " if many else ""
            lines.append(f"- Visual: {covers}{_shot_label(shot)}: {shot['direction']}")
        lines.append("")
        lines += [f"{n}. {_spoken(item)}" for n, item in enumerate(segment["lines"], 1)]
        lines.append("")

    lines += ["### Hooks for the Shorts", ""]
    titles = {segment["id"]: (n, segment["title"]) for n, segment in enumerate(record["segments"], 1)}
    for number, short in enumerate(record["shorts"], 1):
        covered = ", ".join(f"{titles[sid][0]} ({titles[sid][1]})" for sid in short["segments"])
        plural = "s" if len(short["segments"]) > 1 else ""
        length = f"about {mmss(short['estimated_seconds'])}"
        lines += [
            f"{number}. **Short {number}** · Segment{plural} {covered} · \"{short['question']}\" · {length}",
            f"   Hook: {_spoken(short['hook'])}",
        ]
    lines.append("")

    lines += [
        "### Follow-up candidates",
        "",
        "_Keep, rewrite or replace each one. A candidate becomes a Follow-up Question only when you confirm it._",
        "",
    ]
    lines += [
        f"{n}. {item['question']} _(from {DRAWN_FROM[item['drawn_from']]})_"
        for n, item in enumerate(record["follow_ups"], 1)
    ]
    lines.append("")
    lines += _render_cost(record, estimates)
    return "\n".join(lines).rstrip() + "\n"


def _render_chain(record: dict) -> list[str]:
    """The chain of questions at a glance: each evidence Segment's question and the conjecture it ends on."""
    lines = [
        "### The question chain",
        "",
        "_Each evidence Segment asks the question the last answer raised and ends on a conjecture the evidence "
        "supports._",
        "",
    ]
    for link in question_chain(record):
        ends_on = " ".join(_spoken(item, kind=False) for item in link["conjectures"])
        if not ends_on:
            ends_on = "_Evidence only, no conjecture._" if link["evidence_only"] else "_No conjecture._"
        lines.append(f"- **{link['number']} · {link['question']}** {ends_on}")
    return [*lines, ""]


def _flagged(flags: list[dict]) -> str:
    """How many sentences and Segments are flagged, for the doc's summary line."""
    counts = [(sum(kind in flag for flag in flags), noun)
              for kind, noun in (("line", "sentence"), ("segment", "Segment"))]
    parts = [f"{n} {noun}{'s' if n != 1 else ''}" for n, noun in counts if n]
    flagged = f"{' and '.join(parts)} flagged" if parts else "no sentences flagged"
    return f"no Reveal (yours to decide), {flagged}" if any("script" in flag for flag in flags) else flagged


def _render_cost(record: dict, estimates: Estimates) -> list[str]:
    rates, cost = estimates.rates, record["cost"]
    segment_of = {shot["id"]: (n, segment["title"]) for n, segment in enumerate(record["segments"], 1)
                  for shot in segment["shots"]}
    lines = ["### Cost estimate", "", "| Shot | Segment | Kind | Seconds | Cost |", "|---|---|---|---|---|"]
    for item in cost["shots"]:
        number, title = segment_of[item["shot"]]
        lines.append(
            f"| {item['shot']} | {number} · {cell(title)} | {SHOT_KINDS[item['kind']]} | {item['seconds']:.1f} | "
            f"${item['usd']:.2f} |"
        )
    lines += [
        "",
        f"**Expected: ${cost['expected_usd']:.2f}.** Up to ${cost['worst_case_usd']:.2f} if every AI Shot is "
        f"regenerated {rates.max_regenerations} times. AI Shots: {cost['ai_seconds']:.1f} s of the {AI_SECONDS_MAX} s "
        f"allowed, each ordered in {rates.ai_versions_per_shot} versions (16:9 and 9:16) at "
        f"${rates.ai_usd_per_second:.2f} a second. "
        "Seconds are estimates from the speaking pace; paid Shots are sized to the real Narration later.",
    ]
    if not rates.ai_rate_checked:
        lines += ["", "_The AI rate is a rough guess, not yet checked against Higgsfield's prices (config/estimates.toml)._"]
    return lines


def question_chain(record: dict) -> list[dict]:
    """The chain of questions in a Timed Script record: its evidence Segments in order, each with
    `number` (its heading number in the doc and the Reading Sheet), `id`, `question` (its title),
    `conjectures` (its conjecture line records) and `evidence_only` (marked as ending on none)."""
    return [
        {"number": number, "id": segment["id"], "question": segment["title"], "conjectures": _conjectures(segment),
         "evidence_only": bool(segment.get("evidence"))}
        for number, segment in enumerate(record["segments"], 1)
        if segment["role"] == "evidence"
    ]


def line_texts(record: dict) -> dict[str, str]:
    """Every line's text in a Timed Script record by line ID: Segment lines and Hooks alike."""
    texts = {line["id"]: line["text"] for segment in record["segments"] for line in segment["lines"]}
    return texts | {short["hook"]["id"]: short["hook"]["text"] for short in record["shorts"]}


def as_script(record: dict) -> dict:
    """The Timed Script as Claude writes it (`FIELDS`), from its record: what `build` was given,
    with each Shot's `lines` as line numbers. Building it again keeps every ID."""

    def item(value: dict, kind: str) -> dict:
        return {key: value[key] for key in FIELDS[kind] if key in value}

    segments = []
    for segment in record["segments"]:
        numbers = {line["id"]: n for n, line in enumerate(segment["lines"], 1)}
        segments.append({
            **item(segment, "segment"),
            "lines": [item(line, "line") for line in segment["lines"]],
            "shots": [{**item(shot, "shot"), "lines": [numbers[line_id] for line_id in shot["lines"]]}
                      for shot in segment["shots"]],
        })
    shorts = [{**item(short, "short"), "hook": item(short["hook"], "line")} for short in record["shorts"]]
    shorts[0].pop("question", None)  # Short 1 asks the Production's own Question
    return {"segments": segments, "shorts": shorts,
            "follow_ups": [item(follow_up, "follow-up") for follow_up in record["follow_ups"]]}


def find_short(record: dict, short_id: str) -> dict:
    """One Short of a Timed Script record, by its ID (`short1`)."""
    return next(short for short in record["shorts"] if short["id"] == short_id)


def line_label(line_id: str) -> str:
    """How a line ID reads in the doc: "seg4.l2" -> "Segment 4, line 2"; "short1.hook" -> "Short 1, Hook"."""
    head, tail = line_id.split(".")
    if head.startswith("short"):
        return f"Short {head.removeprefix('short')}, Hook"
    return f"Segment {head.removeprefix('seg')}, line {tail.removeprefix('l')}"


def _spoken(item: dict, kind: bool = True) -> str:
    """A line as the doc shows it: its text, Source IDs, `(conjecture)` unless `kind` is false, and any flag."""
    text = item["text"]
    if item["sources"]:
        text += f" [{', '.join(item['sources'])}]"
    if kind and item.get("conjecture"):
        text += " _(conjecture)_"
    if kind and item.get("reveal"):
        text += " _(the Reveal)_"
    if item.get("flag"):
        missing = ["no marker"] if item.get("conjecture") and not CONJECTURE_MARKER.search(item["text"]) else []
        missing += ["no Source"] if not item["sources"] else []
        text += f" **[Flagged: {', '.join(missing)}]**"
    return text


def _shot_label(shot: dict) -> str:
    label = SHOT_KINDS[shot["kind"]]
    return f"{label} from {shot['source']}" if shot.get("source") else label


def _line_span(line_ids: list[str]) -> str:
    first, last = (line_id.rsplit(".l", 1)[1] for line_id in (line_ids[0], line_ids[-1]))
    return first if first == last else f"{first}–{last}"
