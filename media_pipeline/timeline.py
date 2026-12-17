"""The Master's timeline: what the Remotion project renders (remotion/src/timeline.ts).

Built from the Timed Script record (Segment roles, titles, line text) and the
Narration record (each Segment's clean Narration and its line and word timings),
never from the doc. Times are seconds into the Master:

- Each Segment opens with `LEAD` seconds of its title card, then its clean
  Narration plays; the cut to the next Segment comes when that Narration ends.
  So the cuts follow the Narration's real Segment lengths.
- The Master ends on the Sources card (`sources_card`, spec 40): from the end of
  the last Narration it holds every page of the card, with no voice over it, while
  the music fades out under it. Its last page is the Master's last frame. Built
  without a card (the Scenes stage's Shot windows), the last title card holds for
  `TAIL` seconds instead.

Nothing is cut from a Master: every sentence the creator recorded plays (spec 53,
ADR 0005). A Master over `MAX_SECONDS` (7 min) or under `MIN_SECONDS` (4 min), or
whose short answer ends after `ANSWER_BY` (30 s, `short_answer_end`), is rendered
whole and flagged for Release Approval.

The music (levelled to the voice's -16 LUFS by `audio.level_music`) plays under
everything, its volume a curve of points in dB with straight lines between them:
`UNDER_VOICE_DB` from the first to the last word of every stretch of speech,
reached `DUCK_ATTACK` before it, back up to `ALONE_DB` over `DUCK_RELEASE` after
it; speech with too short a gap to come up in between counts as one stretch. It
fades in from silence over `FADE_IN` and out to silence over the Sources card.

A Shot with a checked scene (the Scenes stage, spec 50) carries it: its Shot ID and the
words spoken while it is on screen, timed from the Shot's start (`scene_words`), so the
scene moves on the creator's real words. A chart or map graphic, when there is one, wins.
"""

from __future__ import annotations

from media_pipeline import captions
from media_pipeline.timed_script import MASTER_SECONDS, SHORT_ANSWER_BY_SECONDS

FPS = 30
LEAD = 1.0  # seconds of title card before a Segment's Narration starts
TAIL = 3.0  # seconds after the last Narration while the music fades out, in a timeline with no Sources card
SCHEMA_VERSION = 1

UNDER_VOICE_DB = -18.0  # the music while the creator speaks, relative to the voice's loudness
ALONE_DB = -9.0  # the music between Segments
SILENT_DB = -60.0  # at or below this the music is off
DUCK_ATTACK = 0.3  # seconds: the music is down this long before the first word
DUCK_RELEASE = 0.6  # seconds: it comes back up over this long after the last word
FADE_IN = 1.0  # seconds, from silence at the Master's start

MIN_SECONDS, MAX_SECONDS = MASTER_SECONDS  # 4 to 7 min; outside it the Master is flagged, never cut
ANSWER_BY = SHORT_ANSWER_BY_SECONDS  # the short answer ends within 30 s


def build(script: dict, narration: dict, *, title_card: dict, music_file: str, graphics=None,
          graphic_style: dict | None = None, scenes=(), sources_card: dict | None = None) -> dict:
    """The timeline for a Master whose every line has its Narration. `graphics` holds the graphic
    Shots' assets by Shot ID ({"landscape", "portrait"}; `graphics.shot_assets`), drawn in
    `graphic_style` (`brand.graphic_style`) in place of the title card (`shot_windows`).
    `scenes` holds the IDs of the Shots with a checked scene, drawn in place of the title card.
    `sources_card` (`sources_card.master_card`) is the card the Master ends on."""
    narrated = {part["id"]: part for part in narration["segments"]}
    texts = {line["id"]: line["text"] for planned in script["segments"] for line in planned["lines"]}
    words = []  # every word kept, as written, in seconds into the Master
    total = len(script["segments"])
    segments = []
    speech = []
    t = 0.0
    for number, planned in enumerate(script["segments"], 1):
        part = narrated[planned["id"]]
        start = t
        voice = _r(start + LEAD)
        seconds = part["seconds"]
        end = _r(voice + seconds)
        segments.append(
            {
                "id": planned["id"],
                "role": planned["role"],
                "title": planned["title"],
                "label": f"Part {number} of {total}",
                "start": start,
                "end": end,
                "narration": {"file": f"narration/{part['file']}", "start": voice, "seconds": seconds},
                "lines": [{"id": line["id"], "start": _r(voice + line["start"]), "end": _r(voice + line["end"])}
                          for line in part["lines"]],
            }
        )
        speech += [(voice + line["words"][0]["start"], voice + line["words"][-1]["end"])
                   for line in part["lines"] if line["words"]]
        words += [{"text": word["text"], "start": _r(voice + word["start"]), "end": _r(voice + word["end"])}
                  for line in part["lines"] for word in captions.line_words(texts[line["id"]], line)]
        t = end
    tail = sources_card["seconds"] if sources_card else TAIL
    seconds = _r(t + tail)
    segments[-1]["end"] = t if sources_card else seconds  # the card, or the last title card, holds to the end
    for planned, segment in zip(script["segments"], segments):
        segment["shots"] = shot_windows(planned, segment, graphics or {})
        for shot in segment["shots"]:
            drawn = shot["id"] in scenes and shot["graphic"] is None
            shot["scene"] = {"id": shot["id"], "words": scene_words(words, shot["start"], shot["end"])} if drawn else None
    laid_out = {
        "schema": SCHEMA_VERSION,
        "code": script["code"],
        "fps": FPS,
        "seconds": seconds,
        "title_card": title_card,
        "segments": segments,
        "music": {"file": music_file, "volume": music_volume(speech, seconds, tail=tail), "silent_db": SILENT_DB},
    }
    if graphic_style is not None:
        laid_out["graphic_style"] = graphic_style
    if sources_card:
        laid_out["sources_card"] = {"start": t, "end": seconds, **sources_card}
    return laid_out


def shot_windows(planned: dict, segment: dict, graphics: dict) -> list[dict]:
    """When each of a Segment's Shots is on screen, on the Narration's real timings: the first
    from the Segment's cut, each later one from the start of its first line, each until the
    next begins, the last until the Segment's end. A Shot with no lines is left out. Each carries its graphic from `graphics`, or None (title card)."""
    starts = {line["id"]: line["start"] for line in segment["lines"]}
    windows: list[dict] = []
    for shot in planned.get("shots", []):
        kept = [starts[line] for line in shot.get("lines", []) if line in starts]
        if not kept:
            continue
        windows.append({"id": shot["id"], "kind": shot["kind"], "start": segment["start"] if not windows else kept[0],
                        "graphic": graphics.get(shot["id"])})
    for shot, following in zip(windows, windows[1:]):
        shot["end"] = following["start"]
    if windows:
        windows[-1]["end"] = segment["end"]
    return windows


def scene_words(words: list[dict], start: float, end: float) -> list[dict]:
    """The words (each {"text", "start", "end"}) that begin while a Shot is on screen, from `start`
    to `end`, timed in seconds from `start`: what its scene moves on."""
    return [{"text": word["text"], "start": _r(word["start"] - start), "end": _r(word["end"] - start)}
            for word in words if start <= word["start"] < end]


def master_seconds(narration: dict, card_seconds: float | None = None) -> float:
    """How long the Master runs (summed as `build` does), ending on a Sources card of `card_seconds`."""
    t = 0.0
    for part in narration["segments"]:
        t = _r(_r(t + LEAD) + part["seconds"])
    return _r(t + (TAIL if card_seconds is None else card_seconds))


def short_answer_end(script: dict, narration: dict) -> float | None:
    """When the short answer's last word ends, in seconds into the Master, on the Narration's real
    timings (laid out as `build` does). None without one."""
    roles = {segment["id"]: segment["role"] for segment in script["segments"]}
    t = 0.0
    for part in narration["segments"]:
        voice = _r(t + LEAD)
        if roles[part["id"]] == "short-answer":
            spoken = [line for line in part["lines"] if line["words"]]
            return _r(voice + (spoken[-1]["words"][-1]["end"] if spoken else part["seconds"]))
        t = _r(voice + part["seconds"])
    return None


# The music.


def music_volume(speech: list[tuple[float, float]], seconds: float, tail: float = TAIL) -> list[dict]:
    """The music's volume points ({"t", "db"}) for a video of `seconds` with these stretches of speech,
    fading out over its last `tail` seconds (a Master's `TAIL`; a Short's is shorter)."""
    stretches: list[list[float]] = []
    for start, end in sorted(speech):
        if stretches and start - stretches[-1][1] < DUCK_ATTACK + DUCK_RELEASE:
            stretches[-1][1] = max(stretches[-1][1], end)
        else:
            stretches.append([start, end])
    ducking = [(0.0, ALONE_DB)]
    for start, end in stretches:
        for t, db in ((start - DUCK_ATTACK, ALONE_DB), (start, UNDER_VOICE_DB), (end, UNDER_VOICE_DB),
                      (end + DUCK_RELEASE, ALONE_DB)):
            if t > ducking[-1][0]:
                ducking.append((t, db))
    ducking.append((max(seconds, ducking[-1][0]), ALONE_DB))
    fading = [(0.0, SILENT_DB), (FADE_IN, ALONE_DB), (seconds - tail, ALONE_DB), (seconds, SILENT_DB)]

    times = sorted({t for t, _ in ducking + fading if 0 <= t <= seconds})
    for t0, t1 in zip(times, times[1:]):  # where the two curves cross, the quieter one changes
        a0, a1 = _at(ducking, t0) - _at(fading, t0), _at(ducking, t1) - _at(fading, t1)
        if a0 * a1 < 0:
            times.append(t0 + (t1 - t0) * a0 / (a0 - a1))
    points = [(t, min(_at(ducking, t), _at(fading, t))) for t in sorted(times)]
    kept = [p for n, p in enumerate(points) if n in (0, len(points) - 1) or not points[n - 1][1] == p[1] == points[n + 1][1]]
    return [{"t": _r(t), "db": round(db, 2)} for t, db in kept]


def _at(curve: list[tuple[float, float]], t: float) -> float:
    """A curve of (seconds, dB) points at `t`, with straight lines between points."""
    if t <= curve[0][0]:
        return curve[0][1]
    for (t0, v0), (t1, v1) in zip(curve, curve[1:]):
        if t <= t1:
            return v1 if t1 == t0 else v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return curve[-1][1]


def _r(seconds: float) -> float:
    return round(seconds, 3)
