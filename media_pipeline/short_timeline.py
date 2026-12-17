"""The Shorts' timelines: what the Remotion project's `Short` composition renders
(remotion/src/shortTimeline.ts).

Built from the Timed Script record (each Short's Segments, question and Hook) and the
Narration record (each Hook's and Segment's clean Narration, with line and word
timings), never from the Master: a Short is laid out natively in 9:16 from its
Segments (ADR 0002). Times are seconds into the Short:

- The Short opens with its Hook, over a title card asking the Short's question, then
  each Segment's clean Narration plays as the one before it ends (each file keeps its
  room tone, so there is a breath between them).
- Each Shot shows from its first line until the next Shot's: its chart or map graphic if it
  has one, else its checked scene (spec 50) drawn natively in 9:16 and moving on the words
  spoken over it, else its 9:16 asset, else a 9:16 title card, never a crop.
- Captions (`captions`) and the music's volume follow the Narration's word timings.
- The Short ends on its Sources card (`sources_card.short_card`, spec 40): from the end of
  the last Narration, the Sources its own lines cite (or "Sources: see the full video"),
  with the music fading out under it. Built without a card, the last visual holds for
  `TAIL` seconds instead.

Nothing is cut from a Short (spec 53): a Short outside `MIN_SECONDS` to `MAX_SECONDS`
is rendered whole and flagged; one past `CEILING`, the longest Short the platforms accept,
can't be rendered.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from media_pipeline import captions, timeline
from media_pipeline.narration import parts_by_id as narration_parts
from media_pipeline.timed_script import SHORT_CEILING, SHORT_SECONDS, find_short, line_texts
from media_pipeline.timeline import FPS

TAIL = 1.0  # seconds after the last Narration while the music fades out, in a timeline with no Sources card
MIN_SECONDS, MAX_SECONDS = SHORT_SECONDS  # a Short aims for 30 to 60 s; outside it, it is flagged, never cut
CEILING = SHORT_CEILING  # the longest Short YouTube and Instagram accept
SCHEMA_VERSION = 1


def build(script: dict, narration: dict, short_id: str, *, title_card: dict, caption_style: dict,
          music_file: str, assets: Mapping[str, str] = MappingProxyType({}),
          graphics: Mapping[str, dict] = MappingProxyType({}), graphic_style: dict | None = None,
          scenes=(), sources_card: dict | None = None) -> dict:
    """The timeline of Short `short_id` of a Production whose every line and Hook has its Narration,
    with the brand's
    title cards and captions (`brand.captions` laid out by `captions.layout`) and the music
    (`music_file`, levelled to the Short's length) dipping under the voice as in the Master.
    `assets` holds the 9:16 asset of each Shot that has one (Shot ID -> its path in the public folder).
    `graphics` holds each chart and map Shot's graphic ({"portrait": its 9:16 asset},
    `graphics.shot_assets`), which Remotion draws in `graphic_style` (`brand.graphic_style`) and
    animates over the Shot's real length, in place of its still. `scenes` holds the IDs of the
    Shots with a checked scene, drawn in place of their asset or title card. `sources_card`
    (`sources_card.short_card`) is the card the Short ends on."""
    short = find_short(script, short_id)
    planned = {segment["id"]: segment for segment in script["segments"]}
    parts = narration_parts(narration)
    texts = line_texts(script)
    hook = parts[short["hook"]["id"]]
    played = [{"id": hook["id"], "file": f"narration/{hook['file']}", "start": 0.0, "seconds": hook["seconds"]}]
    visuals = [_card(hook["id"], [], short["question"], 0.0, hook["seconds"])]
    spoken = [(line, 0.0) for line in hook["lines"]]  # each line, and where its file starts playing
    t = hook["seconds"]
    for segment_id in short["segments"]:
        part = parts[segment_id]
        seconds = part["seconds"]
        played.append({"id": segment_id, "file": f"narration/{part['file']}", "start": _r(t), "seconds": seconds})
        visuals += _shots(planned[segment_id], part["lines"], t, _r(t + seconds), assets, graphics, scenes)
        spoken += [(line, t) for line in part["lines"]]
        t = _r(t + seconds)
    tail = sources_card["seconds"] if sources_card else TAIL
    seconds = _r(t + tail)
    visuals[-1]["end"] = _r(t) if sources_card else seconds  # the card, or the last visual, holds to the end
    sentences = [
        [{**word, "start": _r(at + word["start"]), "end": _r(at + word["end"])}
         for word in captions.line_words(texts[line["id"]], line)]
        for line, at in spoken
    ]
    speech = [(words[0]["start"], words[-1]["end"]) for words in sentences if words]
    spoken_words = [word for words in sentences for word in words]
    for visual in visuals:
        if visual["scene"]:
            visual["scene"] = {"id": visual["scene"],
                               "words": timeline.scene_words(spoken_words, visual["start"], visual["end"])}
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
        "music": {"file": music_file, "volume": timeline.music_volume(speech, seconds, tail=tail),
                  "silent_db": timeline.SILENT_DB},
    }
    if graphic_style is not None:
        laid_out["graphic_style"] = graphic_style
    if sources_card:
        laid_out["sources_card"] = {"start": _r(t), "end": seconds, **sources_card}
    return laid_out


def short_seconds(script: dict, narration: dict, short_id: str, card_seconds: float | None = None) -> float:
    """How long Short `short_id` runs (summed as `build` does), ending on a Sources card of `card_seconds`."""
    short = find_short(script, short_id)
    parts = narration_parts(narration)
    t = parts[short["hook"]["id"]]["seconds"]
    for segment_id in short["segments"]:
        t = _r(t + parts[segment_id]["seconds"])
    return _r(t + (TAIL if card_seconds is None else card_seconds))


def _shots(segment: dict, lines: list[dict], start: float, end: float,
           assets: Mapping[str, str], graphics: Mapping[str, dict], scenes=()) -> list[dict]:
    """A Segment's Shots, its Narration (with its `lines`) playing from `start` to `end` in the Short:
    each Shot from its first line until the next Shot's, the first from the Segment's start and the
    last to its end; a Shot with no lines is left out. A Shot with a 9:16
    graphic, scene or asset shows it (its scene as its Shot ID, given its words once every visual's
    end is known); one without is a 9:16 title card with the Segment's title, never a crop, one card
    holding through consecutive ones."""
    line_starts = {line["id"]: start + line["start"] for line in lines}
    visuals: list[dict] = []
    for shot in segment["shots"]:
        starts = [line_starts[line] for line in shot["lines"] if line in line_starts]
        if not starts:
            continue
        asset, graphic = assets.get(shot["id"]), graphics.get(shot["id"])
        scene = shot["id"] if shot["id"] in scenes and graphic is None else None
        at = start if not visuals else min(starts)
        if asset is None and graphic is None and scene is None and visuals and visuals[-1]["asset"] is None \
                and visuals[-1]["graphic"] is None and visuals[-1]["scene"] is None:
            visuals[-1]["shots"].append(shot["id"])
            continue
        if visuals:
            visuals[-1]["end"] = _r(at)
        visuals.append({**_card(shot["id"], [shot["id"]], segment["title"], at, end), "asset": asset,
                        "graphic": graphic, "scene": scene})
    return visuals


def _card(visual_id: str, shots: list[str], title: str, start: float, end: float) -> dict:
    return {"id": visual_id, "shots": shots, "start": _r(start), "end": _r(end), "label": "", "title": title,
            "asset": None, "graphic": None, "scene": None}


def _r(seconds: float) -> float:
    return round(seconds, 3)
