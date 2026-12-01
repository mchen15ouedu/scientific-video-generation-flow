"""The Shorts' timelines: what the Remotion project's `Short` composition renders
(remotion/src/shortTimeline.ts).

Built from the Timed Script record (each Short's Segments, question and Hook) and the
Narration record (each Hook's and Segment's clean Narration, with line and word
timings), never from the Master: a Short is laid out natively in 9:16 from its
Segments (ADR 0002). Times are seconds into the Short:

- The Short opens with its Hook, over a title card asking the Short's question, then
  each Segment's clean Narration plays as the one before it ends (each file keeps its
  room tone, so there is a breath between them).
- Each Shot shows from its first line until the next Shot's: its 9:16 asset if it has
  one, else a 9:16 title card, never a crop.
- Captions (`captions`) and the music's volume follow the Narration's word timings.
- The last visual holds for `TAIL` seconds while the music fades out.

A Short longer than `MAX_SECONDS` is cut by whole sentences only, as the Master is
(`cut_candidates`, `cut_problems`): a cut leaves its Short only, never the Master.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from media_pipeline import captions, timeline
from media_pipeline.timed_script import SHORT_SECONDS
from media_pipeline.timeline import FPS

TAIL = 1.0  # seconds after the last Narration, while the music fades out
MIN_SECONDS, MAX_SECONDS = SHORT_SECONDS  # a Short runs 30 to 60 s; past 60, whole sentences are proposed for cutting
SIZE = (1080, 1920)  # width and height: natively 9:16 (ADR 0002)
SCHEMA_VERSION = 1


def build(script: dict, narration: dict, short_id: str, *, title_card: dict, caption_style: dict,
          music_file: str, cuts=(), assets: Mapping[str, str] = MappingProxyType({}),
          graphics: Mapping[str, dict] = MappingProxyType({}), graphic_style: dict | None = None) -> dict:
    """The timeline of Short `short_id` of a Production whose every line and Hook has its Narration,
    leaving out the lines in `cuts` (whole sentences, checked with `cut_problems`), with the brand's
    title cards and captions (`brand.captions` laid out by `captions.layout`) and the music
    (`music_file`, levelled to the Short's length) dipping under the voice as in the Master.
    `assets` holds the 9:16 asset of each Shot that has one (Shot ID -> its path in the public folder).
    `graphics` holds each chart and map Shot's graphic ({"portrait": its 9:16 asset},
    `graphics.shot_assets`), which Remotion draws in `graphic_style` (`brand.graphic_style`) and
    animates over the Shot's real length, in place of its still."""
    short = next(s for s in script["shorts"] if s["id"] == short_id)
    planned = {segment["id"]: segment for segment in script["segments"]}
    parts = {part["id"]: part for part in narration["segments"] + narration["hooks"]}
    texts = {line["id"]: line["text"] for segment in script["segments"] for line in segment["lines"]}
    texts[short["hook"]["id"]] = short["hook"]["text"]
    hook = parts[short["hook"]["id"]]
    played = [{"id": hook["id"], "file": f"narration/{hook['file']}", "start": 0.0, "seconds": hook["seconds"]}]
    visuals = [_card(hook["id"], [], short["question"], 0.0, hook["seconds"])]
    spoken = [(line, 0.0, 0.0) for line in hook["lines"]]  # each line kept, where its file plays, how far it moved up
    t = hook["seconds"]
    for segment_id in short["segments"]:
        part = parts[segment_id]
        kept = _kept_lines(part, cuts)
        seconds = _r(part["seconds"] - _cut_seconds(part, cuts))
        played.append({"id": segment_id, "file": f"narration/{part['file']}", "start": _r(t), "seconds": seconds})
        visuals += _shots(planned[segment_id], kept, t, _r(t + seconds), assets, graphics)
        spoken += [(line, t, shift) for line, shift in kept]
        t = _r(t + seconds)
    seconds = _r(t + TAIL)
    visuals[-1]["end"] = seconds  # the last visual holds while the music fades out
    sentences = [
        [{**word, "start": _r(at + word["start"] - shift), "end": _r(at + word["end"] - shift)}
         for word in captions.line_words(texts[line["id"]], line)]
        for line, at, shift in spoken
    ]
    speech = [(words[0]["start"], words[-1]["end"]) for words in sentences if words]
    laid_out = {
        "schema": SCHEMA_VERSION,
        "code": script["code"],
        "short": short_id,
        "fps": FPS,
        "seconds": seconds,
        "question": short["question"],
        "title_card": title_card,
        "visuals": visuals,
        "narration": played,
        "caption_style": caption_style,
        "captions": captions.pages(sentences, chars_per_line=caption_style["chars_per_line"],
                                   max_lines=caption_style["max_lines"]),
        "music": {"file": music_file, "volume": timeline.music_volume(speech, seconds, tail=TAIL),
                  "silent_db": timeline.SILENT_DB},
    }
    if graphic_style is not None:
        laid_out["graphic_style"] = graphic_style
    return laid_out


def short_seconds(script: dict, narration: dict, short_id: str, cuts=()) -> float:
    """How long Short `short_id` runs, leaving out the lines in `cuts` (summed as `build` does)."""
    short = next(s for s in script["shorts"] if s["id"] == short_id)
    parts = {part["id"]: part for part in narration["segments"] + narration["hooks"]}
    t = parts[short["hook"]["id"]]["seconds"]
    for segment_id in short["segments"]:
        t = _r(t + _r(parts[segment_id]["seconds"] - _cut_seconds(parts[segment_id], cuts)))
    return _r(t + TAIL)


# Cutting to fit 60 seconds.


def cut_candidates(script: dict, narration: dict, short_id: str) -> list[dict]:
    """The sentences that may be cut from Short `short_id`: any line of its Segments except a
    Segment's first, and except the Question's and the short answer's, which are never cut (as in
    the Master). The Hook is never cut. Each with its Segment, text and length in the Narration."""
    short = next(s for s in script["shorts"] if s["id"] == short_id)
    return [c for c in timeline.cut_candidates(script, narration) if c["segment"] in short["segments"]]


def cut_problems(script: dict, narration: dict, cuts) -> list[str]:
    """Every reason the proposed cuts can't stand: a line that may not be cut, a Short within 60 s
    given cuts, cuts a Short doesn't need, too few to bring it within 60 s, or a Short over 60 s with
    sentences that could be cut but none proposed."""
    found = []
    allowed = {c["line"]: short["id"] for short in script["shorts"]
               for c in cut_candidates(script, narration, short["id"])}
    in_short = {segment: short["id"] for short in script["shorts"] for segment in short["segments"]}
    lines = {line["id"] for part in narration["segments"] for line in part["lines"]}
    hooks = {short["hook"]["id"] for short in script["shorts"]}
    roles = {segment["id"]: segment["role"] for segment in script["segments"]}
    for line in cuts:
        segment = line.split(".")[0]
        if line in allowed:
            continue
        if line in hooks:
            found.append(f"{line} is a Hook, which is never cut.")
        elif line not in lines:
            found.append(f"{line} is not a line of the Narration.")
        elif segment not in in_short:
            found.append(f"{line} is in no Short.")
        elif roles[segment] in timeline.KEEP_ROLES:
            found.append(f"{line} is in {timeline.ROLE_NAMES[roles[segment]]}, which is never cut.")
        else:
            found.append(f"{line} is its Segment's first sentence, which is never cut.")
    if found:
        return found
    for number, short in enumerate(script["shorts"], 1):
        mine = [line for line in cuts if allowed[line] == short["id"]]
        full = short_seconds(script, narration, short["id"])
        if not mine:
            if full > MAX_SECONDS and cut_candidates(script, narration, short["id"]):
                found.append(f"Short {number} would run {_clock(full)}, {full - MAX_SECONDS:.1f} s over "
                             f"{_clock(MAX_SECONDS)}; propose whole sentences to cut from it.")
            continue
        if full <= MAX_SECONDS:
            found.append(f"Short {number} runs {_clock(full)} without cuts, within {_clock(MAX_SECONDS)}; "
                         "nothing needs cutting.")
            continue
        cut = short_seconds(script, narration, short["id"], mine)
        if cut > MAX_SECONDS:
            found.append(f"With these cuts Short {number} runs {_clock(cut)}, still {cut - MAX_SECONDS:.1f} s over "
                         f"{_clock(MAX_SECONDS)}; propose more.")
            continue
        found += [f"Short {number} fits {_clock(MAX_SECONDS)} without cutting {line}; keep it." for line in mine
                  if short_seconds(script, narration, short["id"], set(mine) - {line}) <= MAX_SECONDS]
    return found


def _clock(seconds: float) -> str:
    total = round(seconds)
    return f"{total // 60}:{total % 60:02d}"


_cut_seconds = timeline._cut_seconds  # a Short is cut by whole sentences exactly as the Master is
_kept_lines = timeline._kept_lines


def _shots(segment: dict, kept: list[tuple[dict, float]], start: float, end: float,
           assets: Mapping[str, str], graphics: Mapping[str, dict]) -> list[dict]:
    """A Segment's Shots, its Narration playing from `start` to `end` in the Short with the lines
    `kept`: each Shot from its first kept line until the next Shot's, the first from the Segment's
    start and the last to its end; a Shot whose lines were all cut is left out. A Shot with a 9:16
    graphic or asset shows it; one without is a 9:16 title card with the Segment's title, never a
    crop, one card holding through consecutive ones."""
    line_starts = {line["id"]: start + line["start"] - shift for line, shift in kept}
    visuals: list[dict] = []
    for shot in segment["shots"]:
        starts = [line_starts[line] for line in shot["lines"] if line in line_starts]
        if not starts:
            continue
        asset, graphic = assets.get(shot["id"]), graphics.get(shot["id"])
        at = start if not visuals else min(starts)
        if asset is None and graphic is None and visuals and visuals[-1]["asset"] is None \
                and visuals[-1]["graphic"] is None:
            visuals[-1]["shots"].append(shot["id"])
            continue
        if visuals:
            visuals[-1]["end"] = _r(at)
        visuals.append({**_card(shot["id"], [shot["id"]], segment["title"], at, end), "asset": asset,
                        "graphic": graphic})
    return visuals


def _card(visual_id: str, shots: list[str], title: str, start: float, end: float) -> dict:
    return {"id": visual_id, "shots": shots, "start": _r(start), "end": _r(end), "label": "", "title": title,
            "asset": None, "graphic": None}


def _r(seconds: float) -> float:
    return round(seconds, 3)
