"""The creator's edits to the Timed Script's words, read back from the Production Doc (spec 41).

The one copy of the words the creator edits is the Production Doc's `## Timed Script` section
(the creator, 2026-12-16: "Production Doc"; ADR 0008). What they edit there: each Segment's
title (its `####` heading), its numbered lines with their Source tags (`[S2, S3]`) and
`_(conjecture)_` and `_(the Reveal)_` marks (spec 38), the Hooks, the questions of Shorts 2
and 3 (Short 1 asks the Production's own Question) and the Follow-up candidates. The rest
of the section (the summary, the flags, the question chain, the visuals, the timings and the
cost) and the Reading Sheet are generated from timed-script.json and rewritten each time.

`read` parses those words out of a doc. `import_edits` (`script import P###`) folds them into
the Timed Script:

1. Segments are matched by their heading numbers, which must run as they do in the Timed
   Script: a reordered, deleted or added Segment is refused, since roles, Shots and Shorts hang
   on the order. A renamed heading becomes the Segment's title.
2. Within each Segment the old and new lines are lined up in order by their words (difflib). A
   line whose words are at least `KEPT` alike is the same line: it keeps what it had (its
   Sources, its kind, its Shot). Its record ID is its place in the Segment, as everywhere (the
   Reading Sheet and the Narration report number lines by place), so a kept line moves to a new
   ID only when lines are added or removed before it; an edited line's report then gives its old
   ID as `was`.
3. A kept line with the same numbers keeps its Sources when the creator wrote no tag on it; a
   new line, or one whose numbers changed, keeps only the tags the creator left. A new line with
   no tag is flagged for Claude to find its Source in the Research Brief or ask the creator, and
   a changed number is flagged unless a claim of the line's Sources states it.
4. Each Shot covers its kept lines; a new line joins the Shot of the line before it (the first
   line, the Shot after it), and a Shot left with no line is dropped.
5. The result goes through `script.write`: every check runs again, and a refusal writes
   nothing. Otherwise the registry, timed-script.json and the doc are written as by any
   `script write`, and the report says what changed.

It works only before Script Approval. An approved script's words change only after the
creator reopens it (ADR 0006), which Claude never does on its own; the edits wait in the doc
until then. The Reading Sheet is made only for an approved Timed Script (spec 34), so
`narration sheet` writes it again after the next Script Approval.

Reading and writing go through `files` and `script.write`: no seam of its own.
"""

from __future__ import annotations

import difflib
import re

from media_pipeline import adopt, script, timed_script
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_record, read_text_exact
from media_pipeline.paths import Paths
from media_pipeline.production_doc import has_section, section_body
from media_pipeline.registry import Production
from media_pipeline.takes import normalize

KEPT = 0.5  # how alike (difflib ratio on words, 0 to 1) a new line must be to an old one to be the same line
UNTAGGED = ("New in your edit of the Production Doc, with no Source tag. If it states a fact, tag the Source from "
            "the Research Brief that supports it, such as [S2]; if it doesn't, it can stay as narration.")

TAGS = re.compile(r"\[\s*([A-Z]+\d+(?:\s*,\s*[A-Z]+\d+)*)\s*\]")  # Source tags: [S2] or [S2, S3]
FLAG = re.compile(r"\*\*\[Flagged:[^\]]*\]\*\*")  # the doc's mark on a flagged line
MARK = re.compile(r"_\(([^)]*)\)_")  # an italic mark after a line, such as _(conjecture)_
NUMBERED = re.compile(r"\s*\d+[.)]\s+(.*)")
HEADING = re.compile(r"####\s+(\d+)\s*[·.:)-]?\s*(.*)")
TIMES = re.compile(r"\s*·\s*\d+:\d{2}\s*[–-]\s*\d+:\d{2}\s*$")  # a heading's start and end times
SHORT = re.compile(r"\s*\d+[.)]\s+\*\*Short (\d+)\*\*(.*)")
QUESTION = re.compile(r'·\s*"(.*)"\s*·\s*about \d+:\d{2}\s*$')  # a Short's question, before its length
HOOK = re.compile(r"\s*Hook:\s*(.*)")
DRAWN_FROM = {label: key for key, label in timed_script.DRAWN_FROM.items()}  # _(from the limits)_ -> "limits"


def read(doc_text: str) -> dict:
    """The words the creator edits, from a Production Doc's `## Timed Script` section:
    `segments` [{"number", "title", "lines"}], `shorts` [{"number", "question", "hook"}] and
    `follow_ups` [{"question", "drawn_from"}]. A line or Hook is {"text", "sources",
    "conjecture", "reveal"}; `question` and `drawn_from` are None where the doc gives none.
    Refused with every problem found when the section can't be read."""
    if not has_section(doc_text, script.SECTION):
        raise PipelineError(f"The Production Doc has no '## {script.SECTION}' heading; put it back. Nothing written.")
    parts = _parts(section_body(doc_text, script.SECTION))
    found = [f"The doc's `## {script.SECTION}` has no '### {name}' heading; put it back. Nothing written."
             for name in ("Segments", "Hooks for the Shorts", "Follow-up candidates") if name not in parts]
    if found:
        raise PipelineError("\n".join(found))
    words = {"segments": [], "shorts": [], "follow_ups": []}
    for raw in parts["Segments"]:
        text = raw.strip()
        heading = HEADING.fullmatch(text)
        if heading:
            words["segments"].append({"number": int(heading[1]), "title": TIMES.sub("", heading[2]).strip(),
                                      "lines": []})
        elif text and not _generated(text):
            numbered = NUMBERED.fullmatch(raw)
            if numbered and words["segments"]:
                words["segments"][-1]["lines"].append(_line(numbered[1]))
            else:
                found.append(f'"{text}" is not a numbered line under a Segment heading. Write each sentence as a '
                             "numbered line under its Segment's `####` heading, such as `3. ...`; any number will do.")
    for raw in parts["Hooks for the Shorts"]:
        text = raw.strip()
        short, hook = SHORT.fullmatch(raw), HOOK.fullmatch(raw)
        if short:
            question = QUESTION.search(short[2])
            words["shorts"].append({"number": int(short[1]), "question": question[1].strip() if question else None,
                                    "hook": None})
        elif hook and words["shorts"]:
            words["shorts"][-1]["hook"] = _line(hook[1])
        elif text:
            found.append(f'"{text}" is not a Short or a Hook. Under "### Hooks for the Shorts", keep each Short\'s '
                         "numbered line and write its Hook after `Hook:` on the line below it.")
    for raw in parts["Follow-up candidates"]:
        text = raw.strip()
        numbered = NUMBERED.fullmatch(raw)
        if numbered:
            drawn = [mark.removeprefix("from ").strip() for mark in MARK.findall(numbered[1])]
            words["follow_ups"].append({"question": _plain(MARK.sub("", numbered[1])),
                                        "drawn_from": next((DRAWN_FROM[d] for d in drawn if d in DRAWN_FROM), None)})
        elif text and not _generated(text):
            found.append(f'"{text}" is not a numbered Follow-up candidate. Write each one as a numbered line, such as '
                         "`5. ...?`.")
    if found:
        raise PipelineError("The doc's Timed Script can't be read, nothing written:\n  - " + "\n  - ".join(found))
    return words


def _parts(body: str) -> dict[str, list[str]]:
    """The section's lines under each `### ` heading, by heading."""
    parts: dict[str, list[str]] = {}
    current = None
    for raw in body.splitlines():
        if raw.startswith("### "):
            current = raw[4:].strip()
            parts[current] = []
        elif current is not None:
            parts[current].append(raw)
    return parts


def _generated(text: str) -> bool:
    """A line the doc generates around the words: a role or intro line in italics, or a Visual."""
    return (text.startswith("_") and text.endswith("_")) or text.startswith("- Visual:")


def _line(raw: str) -> dict:
    """A line or Hook as the doc shows it: its words, its Source tags and its marks."""
    without_flag = FLAG.sub("", raw)
    marks = [mark.strip().lower() for mark in MARK.findall(without_flag)]
    sources = list(dict.fromkeys(cite.strip() for tags in TAGS.findall(without_flag) for cite in tags.split(",")))
    return {"text": _plain(TAGS.sub("", MARK.sub("", without_flag))), "sources": sources,
            "conjecture": "conjecture" in marks, "reveal": "the reveal" in marks}


def _plain(text: str) -> str:
    return " ".join(text.split())


# Folding the edits into the Timed Script.


def import_edits(paths: Paths, production: Production) -> dict:
    """Read the creator's edits in the Production Doc's `## Timed Script` back into the Timed
    Script, check it all again and write it (`script.write`), and say what changed."""
    code = production.code
    if production.script_approved:
        raise PipelineError(
            f"{code} has Script Approval, so its words can't change now. Your edits stay in the Production Doc: once "
            f"you reopen the Timed Script (/reopen-script {code} \"<why>\", or ask in chat; ADR 0006), "
            f"`script import {code}` reads them. Nothing written."
        )
    if production.script is None or not paths.timed_script(code).exists():
        raise PipelineError(f"{code} has no Timed Script yet, so there are no words to edit. /script {code} writes it. "
                            "Nothing written.")
    doc = paths.production_doc(code)
    if not doc.exists():
        raise PipelineError(f"No Production Doc at {doc}; run `pickup apply` to recreate it. Nothing written.")
    record = read_record(paths.timed_script(code), f"{code}'s Timed Script", schema=timed_script.SCHEMA_VERSION)
    words = read(read_text_exact(doc))
    found = _segment_problems(record, words) + _short_problems(record, words)
    if found:
        raise PipelineError("\n".join(found))
    old = timed_script.as_script(record)
    edit = _Edit(record)
    new = edit.apply(old, words)
    if new == old:
        return {"code": code, "changed": False, "doc": str(doc),
                "note": "The doc's Timed Script holds the same words as timed-script.json. Nothing written."}
    brief = read_record(paths.research_brief(code), f"{code}'s Research Brief")
    written = script.write(paths, production, new, flag=lambda built: edit.flags(built, brief))
    flagged_before = {(item["text"], item["reason"]) for item in record["flags"]}
    new_flags = [item for item in written["flagged"] if (item["text"], item["reason"]) not in flagged_before]
    before = {"estimated_seconds": record["estimated_seconds"], "expected_usd": record["cost"]["expected_usd"]}
    return {"code": code, "changed": True, **edit.changes, "new_flags": new_flags, "before": before, **written}


def _segment_problems(record: dict, words: dict) -> list[str]:
    """Why the doc's Segments can't be read into the Timed Script's: one deleted, added or moved.
    Each Segment's role, Shots and Shorts hang on its place, so only Claude changes them, with a
    new Timed Script."""
    segments = record["segments"]
    numbers = [item["number"] for item in words["segments"]]
    expected = list(range(1, len(segments) + 1))
    ask = "or ask Claude for a new Timed Script. Nothing written."
    missing = [n for n in expected if n not in numbers]
    if missing:
        return [f"Segment {n} ({segments[n - 1]['title']}) is missing from the doc. A Segment can't be deleted in the "
                f"doc, since its role, Shots and Shorts hang on it: put its `####` heading back (its lines can "
                f"change), {ask}" for n in missing]
    extra = sorted({n for n in numbers if n not in expected or numbers.count(n) > 1})
    if extra:
        return [f"The doc has more than one Segment {n}, or a Segment {n} the Timed Script doesn't. A new Segment needs "
                f"a role and Shots: remove it, {ask}" for n in extra]
    if numbers != expected:
        return [f"The doc's Segments are in a different order from the Timed Script's (the doc has "
                f"{', '.join(map(str, numbers))}). Each Segment's role, Shots and Shorts hang on its place, so the "
                f"order can't change in the doc: put them back, {ask}"]
    for edited, segment in zip(words["segments"], segments):
        texts = [item["text"] for item in edited["lines"]]
        if not texts or _kept(segment, texts):
            continue
        other = next((item for item in segments if item is not segment and _kept(item, texts) * 2 >= len(texts)), None)
        if other is not None:
            return [f"Segment {edited['number']} in the doc holds the lines of Segment {other['id'].removeprefix('seg')} "
                    f"({other['title']}), so the Segments are in a different order from the Timed Script's. Each "
                    f"Segment's role, Shots and Shorts hang on its place, so the order can't change in the doc: put "
                    f"them back, {ask}"]
    return []


def _kept(segment: dict, texts: list[str]) -> int:
    """How many of `texts` are kept lines of a Segment's record."""
    return sum(1 for old_n, new_n in _align([line["text"] for line in segment["lines"]], texts)
               if old_n is not None and new_n is not None)


def _short_problems(record: dict, words: dict) -> list[str]:
    """Why the doc's Shorts can't be read: each of the Timed Script's Shorts, in order, with a Hook."""
    numbers = [item["number"] for item in words["shorts"]]
    expected = list(range(1, len(record["shorts"]) + 1))
    if numbers != expected:
        return [f"The doc's \"Hooks for the Shorts\" must list Shorts {', '.join(map(str, expected))} in order; it has "
                f"{', '.join(map(str, numbers)) or 'none'}. Each Short's Segments are chosen with the Timed Script: put "
                "them back, or ask Claude for a new Timed Script. Nothing written."]
    return [f"Short {item['number']} has no `Hook:` line in the doc; put its Hook back on the line below it. Nothing "
            "written." for item in words["shorts"] if item["hook"] is None]


class _Edit:
    """One import: the script with the creator's words in it (`apply`), what changed (`changes`),
    and what to flag in the record built from it (`flags`)."""

    def __init__(self, record: dict):
        self.record = record
        self.changes = {"titles": [], "lines": {"edited": [], "added": [], "removed": []}, "shots_dropped": [],
                        "short_questions": [], "follow_ups": {"edited": [], "added": [], "removed": []}}
        self.fresh: set[str] = set()  # IDs of lines new to the edit, a rewritten Hook included
        self.renumbered: dict[str, str] = {}  # ID -> old text, for kept lines whose numbers changed

    def apply(self, old: dict, words: dict) -> dict:
        segments = []
        for segment, made, edited in zip(old["segments"], self.record["segments"], words["segments"]):
            if edited["title"] != segment["title"]:
                self.changes["titles"].append({"segment": segment["id"], "from": segment["title"],
                                               "to": edited["title"]})
            lines, shots = self._lines(segment, made, edited["lines"])
            segments.append({**segment, "title": edited["title"], "lines": lines, "shots": shots})
        shorts = [self._short(n, short, edited) for n, (short, edited) in enumerate(zip(old["shorts"], words["shorts"]), 1)]
        return {**old, "segments": segments, "shorts": shorts,
                "follow_ups": self._follow_ups(old["follow_ups"], words["follow_ups"])}

    def _lines(self, segment: dict, made: dict, edited: list[dict]) -> tuple[list[dict], list[dict]]:
        """A Segment's new lines and Shots, from its old lines (`segment`, `made` its record) and
        the creator's (`edited`)."""
        sid = segment["id"]
        shot_of = {n: k for k, shot in enumerate(segment["shots"]) for n in shot["lines"]}
        lines, shot_index = [], []
        for old_n, new_n in _align([item["text"] for item in segment["lines"]], [item["text"] for item in edited]):
            if new_n is None:
                gone = made["lines"][old_n]
                self.changes["lines"]["removed"].append({"line": gone["id"], "text": gone["text"]})
                continue
            line_id = f"{sid}.l{len(lines) + 1}"
            if old_n is None:
                lines.append(self._new(line_id, edited[new_n]))
                shot_index.append(None)
                self.changes["lines"]["added"].append({"line": line_id, "text": edited[new_n]["text"]})
                continue
            lines.append(self._kept(line_id, segment["lines"][old_n], edited[new_n], was=made["lines"][old_n]["id"]))
            shot_index.append(shot_of[old_n + 1])
        for n, k in enumerate(shot_index):  # a new line joins the Shot before it; the first, the Shot after it
            if k is None:
                shot_index[n] = shot_index[n - 1] if n else next((j for j in shot_index if j is not None), 0)
        shots = []
        for k, shot in enumerate(segment["shots"]):
            covered = [n for n, j in enumerate(shot_index, 1) if j == k]
            if covered:
                shots.append({**shot, "lines": covered})
            else:
                gone = made["shots"][k]
                self.changes["shots_dropped"].append({"shot": gone["id"], "kind": gone["kind"],
                                                      "direction": gone["direction"]})
        return lines, shots

    def _short(self, number: int, short: dict, edited: dict) -> dict:
        """A Short with the creator's Hook, and their question for Shorts 2 and 3 (Short 1 asks
        the Production's own Question)."""
        line_id = f"short{number}.hook"
        hook, mine = short["hook"], edited["hook"]
        if _alike(hook["text"], mine["text"]) >= KEPT:
            new = {**short, "hook": self._kept(line_id, hook, mine, was=line_id)}
        else:
            new = {**short, "hook": self._new(line_id, mine)}
            self.changes["lines"]["edited"].append({"line": line_id, "from": hook["text"], "to": mine["text"]})
        if number > 1 and edited["question"] is not None and edited["question"] != short["question"]:
            self.changes["short_questions"].append({"short": f"short{number}", "from": short["question"],
                                                    "to": edited["question"]})
            new["question"] = edited["question"]
        return new

    def _follow_ups(self, old: list[dict], edited: list[dict]) -> list[dict]:
        """The creator's Follow-up candidates: a kept one keeps where it was drawn from, unless they
        wrote another; a new one says where, or is a new idea."""
        report, follow_ups = self.changes["follow_ups"], []
        for old_n, new_n in _align([item["question"] for item in old], [item["question"] for item in edited]):
            if new_n is None:
                report["removed"].append(old[old_n]["question"])
                continue
            mine = edited[new_n]
            if old_n is None:
                follow_ups.append({"question": mine["question"], "drawn_from": mine["drawn_from"] or "new"})
                report["added"].append(mine["question"])
                continue
            follow_ups.append({"question": mine["question"], "drawn_from": mine["drawn_from"] or old[old_n]["drawn_from"]})
            if mine["question"] != old[old_n]["question"]:
                report["edited"].append({"from": old[old_n]["question"], "to": mine["question"]})
        return follow_ups

    def _kept(self, line_id: str, before: dict, mine: dict, *, was: str) -> dict:
        """A line the creator kept, perhaps reworded: what it had, with their words and the tags
        they wrote. With the same numbers and no tag written, it keeps its Sources."""
        line = {**before, "text": mine["text"]}
        if _numbers(mine["text"]) != _numbers(before["text"]):
            line["sources"] = mine["sources"]
            self.renumbered[line_id] = before["text"]
        elif mine["sources"]:
            line["sources"] = mine["sources"]
        if mine["conjecture"]:
            line |= {"conjecture": True, "factual": False}
        else:
            line.pop("conjecture", None)
        if mine["reveal"]:
            line["reveal"] = True
        else:
            line.pop("reveal", None)
        if mine["text"] != before["text"]:
            entry = {"line": line_id, "from": before["text"], "to": mine["text"]}
            self.changes["lines"]["edited"].append(entry if was == line_id else {**entry, "was": was})
        return line

    def _new(self, line_id: str, mine: dict) -> dict:
        """A line the creator added: a fact when they tagged its Source, a conjecture or the Reveal when marked."""
        self.fresh.add(line_id)
        line = {"text": mine["text"], "factual": bool(mine["sources"]) and not mine["conjecture"],
                "sources": mine["sources"]}
        marks = {"conjecture": mine["conjecture"], "reveal": mine["reveal"]}
        return line | {mark: True for mark, given in marks.items() if given}

    def flags(self, built: dict, brief: dict) -> list[dict]:
        """For the record built from the edit, beyond its own flags: each new line with no Source
        tag, unless it asks a question, and each kept line with a number new to it that no claim of
        its Sources states. A line the record flags already isn't flagged twice."""
        lines = [line for segment in built["segments"] for line in segment["lines"]]
        lines += [short["hook"] for short in built["shorts"]]
        found = []
        for line in lines:
            if "flag" in line:
                continue
            if line["id"] in self.fresh and not line["sources"] and not line["text"].endswith("?"):
                found.append({"line": line["id"], "text": line["text"], "reason": UNTAGGED})
            elif line["id"] in self.renumbered and line["sources"]:
                unstated = adopt.unstated_numbers(line["text"], self.renumbered[line["id"]], line["sources"], brief)
                if unstated:
                    found.append({"line": line["id"], "text": line["text"], "reason": (
                        f"Says {', '.join(unstated)}, new to this line in your edit; no claim citing "
                        f"{', '.join(line['sources'])} in the Research Brief states it. Check it against the Source.")})
        return found


def _align(old: list[str], new: list[str]) -> list[tuple[int | None, int | None]]:
    """Old and new lines lined up in order: (old index, new index) for a kept line, with None on
    the side a line was added to or removed from. A pair is at least `KEPT` alike, and the pairs
    chosen are the most alike in all."""
    alike = [[_alike(a, b) for b in new] for a in old]
    best = [[0.0] * (len(new) + 1) for _ in range(len(old) + 1)]
    for i in range(len(old) - 1, -1, -1):
        for j in range(len(new) - 1, -1, -1):
            pair = best[i + 1][j + 1] + alike[i][j] if alike[i][j] >= KEPT else -1.0
            best[i][j] = max(pair, best[i + 1][j], best[i][j + 1])
    pairs, i, j = [], 0, 0
    while i < len(old) and j < len(new):
        if alike[i][j] >= KEPT and best[i][j] == best[i + 1][j + 1] + alike[i][j]:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i + 1][j]:
            pairs.append((i, None))
            i += 1
        else:
            pairs.append((None, j))
            j += 1
    pairs += [(n, None) for n in range(i, len(old))] + [(None, n) for n in range(j, len(new))]
    return pairs


def _alike(old: str, new: str) -> float:
    """How alike two lines' words are, 0 to 1 (difflib's ratio)."""
    return difflib.SequenceMatcher(None, _words(old), _words(new), autojunk=False).ratio()


def _words(text: str) -> list[str]:
    return [word for word in (normalize(part) for part in text.split()) if word]


def _numbers(text: str) -> list[str]:
    return sorted(word for word in _words(text) if any(char.isdigit() for char in word))
