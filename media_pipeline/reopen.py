"""Reopening an approved Timed Script (ADR 0006).

Making a video takes many changes, so Script Approval is not a one-way lock. The creator,
and only the creator, reopens a Production's Research Brief and Timed Script at any stage
before Release Approval: their `/reopen-script P### "<why>"`, or their own chat message
asking for it (ADR 0003, `gates.REOPEN_SCRIPT`). `reopen` then:

1. clears Script Approval and keeps the reopen in the registry's history (`reopened`), with
   the approval it cleared, so the Production Doc can say "approved 12-09, reopened 12-10
   because ...";
2. saves a copy of the approved Timed Script and Research Brief (`paths.reopened_dir`): what
   the later stages were built from;
3. marks each later stage stale instead of deleting it: its registry record gets `stale` (the
   reopen whose saved copy it was built from), and its doc section a note at the top. The
   stage's next run replaces both, which clears the mark.

An adoption of the creator's spoken wording clears Script Approval the same way
(`clear_approval`, ADR 0007), marking only the Narration, Master and Shorts made from the words it
changes.

`research write` and `script write` then work as before approval. Once the new Timed Script is
approved again, each later stage compares it with the saved copy and redoes only what changed
(`changes`): Graphics reuses each chart and map whose Source dataset, lines and direction are
unchanged; Narration keeps the takes of unchanged lines and the Reading Sheet lists the lines to
record; renders say which Shorts use a changed Segment or Hook.

Reading and writing go through the registry and `files`: no seam of its own.
"""

from __future__ import annotations

import json
from pathlib import Path

from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_record, read_text_exact, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.production_doc import count, has_section, replace_section, section_body, write_section
from media_pipeline.registry import RELEASE_APPROVAL, STALE, Production, Registry
from media_pipeline.takes import words_of
from media_pipeline.timed_script import DATA_KINDS, line_texts

SECTION = "Reopened"
AFTER = "Timed Script"
STAGES = {"graphics": "Graphics", "narration": "Narration", "scenes": "Scenes", "master": "Master",
          "shorts": "Shorts"}  # the stages after Script Approval, in build-spec order, and their doc sections
RECORDED = ("graphics", "narration", "master", "shorts")  # the stages whose record is in the registry
STALE_NOTE = "> **Stale"  # how a stale stage's doc section starts until the stage runs again
STALE_BANNER = "> **Stale:"  # how an old Reading Sheet starts after a reopen, until a new one is made


def reopen(paths: Paths, production: Production, given: dict, reason: str) -> dict:
    """Clear the Production's Script Approval, keeping the reopen in its history, save the
    Timed Script and Research Brief the later stages were built from, and mark those stages
    stale. `given` is how the creator asked (`gates.approval_given(gates.REOPEN_SCRIPT, ...)`)."""
    code = production.code
    if production.released:
        raise PipelineError(
            f"{code} is past {RELEASE_APPROVAL}, so its Timed Script can no longer be reopened: what was released "
            "stays as released. A Correction Note fixes an error in a Publication. Nothing recorded."
        )
    if not production.script_approved:
        raise PipelineError(
            f"{code} has no Script Approval to clear: `research write` and `script write` already work for it. "
            "Nothing recorded."
        )
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip().splitlines()) != 1:
        raise PipelineError(
            "The reason must be one non-empty line saying why the creator reopens the script; it is kept in the "
            "history and shown in the Production Doc. Nothing recorded."
        )
    reason = reason.strip()
    doc = paths.production_doc(code)
    if not doc.exists():
        raise PipelineError(f"No Production Doc at {doc}; run `pickup apply` to recreate it, then reopen. "
                            "Nothing recorded.")
    missing = [str(path) for path in (paths.timed_script(code), paths.research_brief(code)) if not path.exists()]
    if missing:
        raise PipelineError(f"{code} has Script Approval, but {' and '.join(missing)} is gone, so there is no copy "
                            "of what the later stages were built from to keep. Nothing recorded.")
    at = now()
    already = stale(paths, production)
    registry = Registry.load(paths.registry)
    number = clear_approval(paths, production, registry, {"at": at, **given, "reason": reason})
    registry.save(checked=[production])
    scenes = paths.scenes_record(code)
    if scenes.exists() and "scenes" not in already:
        write_text_atomic(scenes, json.dumps({**read_record(scenes, f"{code}'s Scenes record"), STALE: number},
                                             indent=2, ensure_ascii=False) + "\n")
    mark_sheet_stale(paths, code, at)
    reopened = registry.get(code)
    write_doc(paths, reopened)
    return {"code": code, "reopened": at, "reason": reason, "stale": list(stale(paths, reopened)),
            "doc": str(doc)}


def clear_approval(paths: Paths, production: Production, registry: Registry, entry: dict,
                   stages: tuple[str, ...] = RECORDED) -> int:
    """Save the approved Timed Script and Research Brief (`paths.reopened_dir`), then, in `registry`
    (the caller saves it), clear Script Approval, keeping `entry` (`{"at", "via", "reason"}`, and
    `quote`) in the reopen history with the approval it clears, and mark stale each of `stages` that
    was made and isn't stale yet. The copies are written first, so a stale mark never names a copy
    that isn't there. Returns the reopen's number."""
    code = production.code
    number = len(production.reopened) + 1
    already = stale(paths, production)
    saved_dir = paths.reopened_dir(code, number)
    saved_dir.mkdir(parents=True, exist_ok=True)
    for source in (paths.timed_script(code), paths.research_brief(code)):
        write_text_atomic(saved_dir / source.name, read_text_exact(source))
    registry.reopen_script(code, {**entry, "approval": production.script_approval})
    for stage in stages:
        if getattr(production, stage) is not None and stage not in already:
            registry.mark_stale(code, stage, number)
    return number


def mark_sheet_stale(paths: Paths, code: str, at: str) -> None:
    """Put the stale banner on the Reading Sheet, if there is one: it shows a Timed Script that has
    no Script Approval any more."""
    sheet = paths.reading_sheet(code)
    if sheet.exists():
        write_text_atomic(sheet, _stale_banner(code, at) + without_banner(read_text_exact(sheet)))


def _stale_banner(code: str, at: str) -> str:
    return (f"{STALE_BANNER} {code}'s Timed Script was reopened on {at[:10]}. Don't record from this sheet.** "
            f"`narration sheet {code}` writes a new one once the new Timed Script is approved.\n\n")


def without_banner(sheet: str) -> str:
    """A Reading Sheet's text without the stale banner a reopen put on top of it."""
    return sheet.split("\n\n", 1)[-1] if sheet.startswith(STALE_BANNER) else sheet


def stale(paths: Paths, production: Production) -> dict[str, int]:
    """Each later stage marked stale, in build-spec order, with the number of the reopen whose
    saved Timed Script it was built from."""
    found = {}
    for stage in STAGES:
        if stage == "scenes":
            path = paths.scenes_record(production.code)
            record = read_record(path, f"{production.code}'s Scenes record") if path.exists() else None
        else:
            record = getattr(production, stage)
        if record is not None and STALE in record:
            found[stage] = record[STALE]
    return found


def check_current(paths: Paths, production: Production) -> None:
    """Refuse to render from a reopened Timed Script before it is approved again, or from Narration
    or Graphics made before the reopen (their line and Shot IDs may now name other words)."""
    code = production.code
    if not production.script_approved:
        last = production.reopened[-1] if production.reopened else None
        raise PipelineError(
            f"{code}'s Timed Script has no Script Approval: it was reopened on {last['at'][:10]} "
            f"({last['reason'].rstrip('.')}) and can still change. Nothing is rendered from it until the creator "
            f"approves it again (/approve-script {code}). Nothing written." if last else
            f"{code}'s Timed Script has no Script Approval, so nothing is rendered from it. Nothing written."
        )
    found = stale(paths, production)
    to_record = lines_to_record(paths, production)
    if to_record is not None and not to_record[0]:
        raise PipelineError(
            f"{code}'s Narration was made before the reopen, from the Timed Script approved earlier. Every line of "
            f"the new one is in the same recordings: make the Narration again from them first (`narration process "
            f"{code}`). Nothing written."
        )
    if "narration" in found:
        raise PipelineError(
            f"{code}'s Narration was made before the reopen, from the Timed Script approved earlier. Record the "
            f"changed lines (`narration sheet {code}` lists them) and make the Narration again first. Nothing written."
        )
    if "graphics" in found:
        raise PipelineError(
            f"{code}'s Graphics were built before the reopen. Run `graphics build {code}` again first: it reuses "
            "every unchanged graphic. Nothing written."
        )


def saved(paths: Paths, code: str, number: int) -> tuple[dict, dict]:
    """The Timed Script and Research Brief as approved before reopen `number`."""
    folder = paths.reopened_dir(code, number)
    return (read_record(folder / "timed-script.json", f"{code}'s Timed Script saved at reopen {number}"),
            read_record(folder / "research-brief.json", f"{code}'s Research Brief saved at reopen {number}"))


# What changed, once the new Timed Script is approved.


def reusable_graphics(paths: Paths, production: Production, script: dict, brief: dict) -> dict[str, dict]:
    """While Graphics are stale: each chart and map Shot of the new Timed Script, by ID, whose graphic
    the stale build already made, as that build's record has it. None before a reopen."""
    number = stale(paths, production).get("graphics")
    record_path = paths.graphics_record(production.code)
    if number is None or not record_path.exists():
        return {}
    old_script, old_brief = saved(paths, production.code, number)
    old_record = read_record(record_path, f"{production.code}'s Graphics record")
    found = unchanged_graphics(old_script, old_brief, old_record, script, brief)
    return {shot_id: built for shot_id, built in found.items()
            if all(Path(part[key]).is_file() for part in built["layouts"].values() for key in ("asset", "still"))}


def unchanged_graphics(old_script: dict, old_brief: dict, old_record: dict, script: dict, brief: dict) -> dict[str, dict]:
    """Each chart and map Shot of `script` whose graphic `old_record` (built from `old_script` and
    `old_brief`) holds: same kind, same direction, the same lines spoken over it, and a Source naming
    the same dataset. Source IDs may be renumbered, so a Source is matched by its link, else its
    citation, never its ID. Wording is compared word by word, ignoring case and punctuation."""
    old_shots = {shot["id"]: shot for shot in _data_shots(old_script)}
    old_key = _shot_key(old_script, old_brief)
    built = {}
    for item in old_record.get("shots", []):
        shot = old_shots.get(item["id"])
        if shot is not None:
            built.setdefault(old_key(shot), item)
    new_key = _shot_key(script, brief)
    return {shot["id"]: built[new_key(shot)] for shot in _data_shots(script) if new_key(shot) in built}


def _data_shots(script: dict) -> list[dict]:
    return [shot for segment in script["segments"] for shot in segment["shots"] if shot["kind"] in DATA_KINDS]


def _shot_key(script: dict, brief: dict):
    texts = line_texts(script)
    sources = {source["id"]: source for source in brief["sources"]}

    def key(shot: dict) -> tuple:
        return (shot["kind"], _words(shot["direction"]), tuple(_words(texts[line]) for line in shot["lines"]),
                _dataset(sources.get(shot.get("source"))))

    return key


def _dataset(source: dict | None) -> str:
    """What names a Source's dataset across a renumbering: its link, else its citation."""
    if source is None:
        return ""
    link = (source.get("link") or "").strip().lower().rstrip("/")
    return link or _words(source.get("citation", ""))


def _words(text: str) -> str:
    """Text compared word by word: lower case, letters and digits only."""
    return " ".join(words_of(text))


def lines_to_record(paths: Paths, production: Production, script: dict | None = None) -> tuple[list[str], int] | None:
    """Once the new Timed Script is approved while Narration is stale: the IDs of its lines
    (Segment lines, then Hooks) whose words no take in the stale Narration holds, and how many
    lines keep a take. A line is matched by its words, not its ID, as Narration finds takes. The
    creator's own words count as recorded too: a line as they said it (`spoken_wording`) and a
    sentence they said between lines (`unscripted`), which the Narration finds in the same
    recording once a line holds them (spec 39). None when Narration isn't stale or the Timed
    Script waits for approval. `script` is the Timed Script record, when it isn't written yet."""
    number = stale(paths, production).get("narration")
    if number is None or not production.script_approved:
        return None
    code = production.code
    old_texts = line_texts(saved(paths, code, number)[0])
    made = read_record(paths.narration_record(code), f"{code}'s Narration record")
    heard = {_words(old_texts[line["id"]]) for part in made["segments"] + made["hooks"] for line in part["lines"]
             if line["id"] in old_texts}
    heard |= {_words(item["spoken"]) for item in made.get("spoken_wording", [])}
    heard |= {_words(item["heard"]) for item in made.get("unscripted", [])}
    texts = line_texts(script or _script(paths, code))
    record = [line_id for line_id, text in texts.items() if _words(text) not in heard]
    return record, len(texts) - len(record)


def settle(paths: Paths, production: Production, registry: Registry) -> None:
    """At Script Approval after a reopen: clear the stale mark of the Master or the Shorts when
    nothing they use changed (no Segment, or none of a Short's Segments and Hook)."""
    found = stale(paths, production)
    for stage in ("master", "shorts"):
        if stage in found and not _changed(paths, production.code, found[stage])[stage]:
            registry.clear_stale(production.code, stage)


def describe(paths: Paths, production: Production) -> dict:
    """What `status` shows of a reopen: the history, each stale stage with what changed for it
    (once the new Timed Script is approved), and what to redo, in stage order."""
    details = _details(paths, production)
    return {"reopened": production.reopened, "stale": details,
            "redo": [_redo(production, stage, detail) for stage, detail in details.items()]}


def _details(paths: Paths, production: Production) -> dict[str, dict]:
    code = production.code
    details = {}
    for stage, number in stale(paths, production).items():
        detail = {"built_from": number}
        if production.script_approved:
            if stage == "graphics":
                script, brief = _script(paths, code), read_record(paths.research_brief(code), f"{code}'s Research Brief")
                reusable = reusable_graphics(paths, production, script, brief)
                shots = [shot["id"] for shot in _data_shots(script)]
                detail |= {"reuse": [shot for shot in shots if shot in reusable],
                           "rebuild": [shot for shot in shots if shot not in reusable]}
            elif stage == "narration":
                record, kept = lines_to_record(paths, production)
                detail |= {"record": record, "kept": kept, "sheet": str(paths.reading_sheet(code))}
            else:
                detail |= {key: value for key, value in _changed(paths, code, number).items() if key == stage}
        details[stage] = detail
    return details


def _changed(paths: Paths, code: str, number: int) -> dict[str, list[str]]:
    """Against the Timed Script saved at reopen `number`: the Shots to draw again for scenes (new,
    or a changed kind, direction or lines), the Segments the Master uses that changed, and the
    Shorts that use a changed Segment or Hook."""
    old_script, old_brief = saved(paths, code, number)
    script = _script(paths, code)
    brief = read_record(paths.research_brief(code), f"{code}'s Research Brief")
    old_key, new_key = _shot_key(old_script, old_brief), _shot_key(script, brief)
    old_texts, texts = line_texts(old_script), line_texts(script)
    old_segments = {segment["id"]: segment for segment in old_script["segments"]}
    old_shots = {shot["id"]: shot for segment in old_script["segments"] for shot in segment["shots"]}

    def same_segment(segment: dict) -> bool:
        old = old_segments.get(segment["id"])
        return old is not None and (
            _words(old["title"]), [_words(old_texts[line["id"]]) for line in old["lines"]],
            [old_key(shot) for shot in old["shots"]],
        ) == (
            _words(segment["title"]), [_words(texts[line["id"]]) for line in segment["lines"]],
            [new_key(shot) for shot in segment["shots"]],
        )

    changed = [segment["id"] for segment in script["segments"] if not same_segment(segment)]
    changed += [sid for sid in old_segments if sid not in {segment["id"] for segment in script["segments"]}]
    old_shorts = {short["id"]: short for short in old_script["shorts"]}
    shorts = []
    for short in script["shorts"]:
        old = old_shorts.get(short["id"])
        if (old is None or old["segments"] != short["segments"] or _words(old["question"]) != _words(short["question"])
                or _words(old["hook"]["text"]) != _words(short["hook"]["text"])
                or any(sid in changed for sid in short["segments"])):
            shorts.append(short["id"])
    scenes = [shot["id"] for segment in script["segments"] for shot in segment["shots"]
              if shot["kind"] not in DATA_KINDS
              and (shot["id"] not in old_shots or old_key(old_shots[shot["id"]]) != new_key(shot))]
    return {"scenes": scenes, "master": changed, "shorts": shorts}


def _script(paths: Paths, code: str) -> dict:
    return read_record(paths.timed_script(code), f"{code}'s Timed Script")


def _redo(production: Production, stage: str, detail: dict) -> str:
    """What the creator or Claude does about one stale stage, as one sentence."""
    code = production.code
    if not production.script_approved:
        return (f"{STAGES[stage]}: kept, marked stale, until it runs again from the new Timed Script once the "
                f"creator approves it (/approve-script {code}).")
    if stage == "graphics":
        reuse, rebuild = detail["reuse"], detail["rebuild"]
        kept = f"the {count(len(reuse), 'unchanged graphic')} ({', '.join(reuse)}) are reused" if reuse else (
            "no graphic is reused")
        if rebuild:
            return (f"Graphics: build or skip {', '.join(rebuild)} with `graphics build {code}`, which leaves the "
                    f"rest as they are; {kept}.")
        return f"Graphics: run `graphics build {code}` with no entries; {kept}."
    if stage == "narration":
        if detail["record"]:
            return (f"Narration: record {count(len(detail['record']), 'changed line')} "
                    f"({Path(detail['sheet']).name}, written by `narration sheet {code}`), then make the Narration "
                    f"again; the takes of the {count(detail['kept'], 'unchanged line')} are kept.")
        return "Narration: make it again from the same recordings; every line keeps its take."
    if stage == "scenes":
        redraw = f"redraw {', '.join(detail['scenes'])}, then " if detail["scenes"] else ""
        return f"Scenes: {redraw}check every scene again with `scenes check {code}` once the Narration is made."
    if stage == "master":
        return f"Master: render it again; {_and(detail['master'])} changed." if detail["master"] else (
            "Master: render it again.")
    if detail["shorts"]:
        uses = "uses" if len(detail["shorts"]) == 1 else "use"
        return f"Shorts: render them again; {_and(detail['shorts'])} {uses} a changed Segment or Hook."
    return "Shorts: render them again."


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# The Production Doc.


def write_doc(paths: Paths, production: Production) -> None:
    """The doc's `## Reopened` history, and a note at the top of each stale stage's section saying
    what to redo. A stage's next run replaces its section, which removes the note."""
    if not production.reopened:
        return
    doc = paths.production_doc(production.code)
    text = write_section(read_text_exact(doc), SECTION, _history(production), after=AFTER)
    last = production.reopened[-1]["at"][:10]
    for stage, detail in _details(paths, production).items():
        name = STAGES[stage]
        if has_section(text, name):
            body = section_body(text, name)
            if body.startswith(STALE_NOTE):
                body = body.split("\n\n", 1)[1] if "\n\n" in body else ""
            note = f"{STALE_NOTE} since the reopen on {last}.** {_redo(production, stage, detail)}"
            text = replace_section(text, name, f"{note}\n\n{body}" if body else note)
    write_text_atomic(doc, text)


def _history(production: Production) -> str:
    out = [
        "_Only the creator reopens an approved Timed Script, with /reopen-script or their own request in chat "
        "(ADR 0006). The later stages built before a reopen are kept, marked stale, until they run again._",
        "",
    ]
    for entry in production.reopened:
        approval = entry.get("approval") or {}
        approved = f"Approved {approval['at'][:10]} ({approval['via']}); r" if approval.get("at") else "R"
        out.append(f"- {approved}eopened {entry['at'][:10]} ({entry['via']}) because: {entry['reason']}")
    if production.script_approved:
        out.append(f"- Approved again {production.script_approval['at'][:10]} ({production.script_approval['via']}).")
    else:
        out.append("- Waiting for Script Approval of the new Timed Script.")
    return "\n".join(out)
