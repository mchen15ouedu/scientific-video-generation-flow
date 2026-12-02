"""The Master's timeline: what the Remotion project renders (remotion/src/timeline.ts).

Built from the Timed Script record (Segment roles, titles, line text) and the
Narration record (each Segment's clean Narration and its line and word timings),
never from the doc. Times are seconds into the Master:

- Each Segment opens with `LEAD` seconds of its title card, then its clean
  Narration plays; the cut to the next Segment comes when that Narration ends.
  So the cuts follow the Narration's real Segment lengths.
- The last title card holds for `TAIL` seconds while the music fades out.

A Master longer than `MAX_SECONDS` (7 min) is cut by whole sentences only: a cut
line leaves its Segment's Narration together with the room tone around it
(`kept_ranges`), so no word is ever spliced. Claude proposes the cuts from
`cut_candidates`; `cut_problems` refuses a line that may not go, a cut the
Master doesn't need, or too few cuts. A Master under `MIN_SECONDS` (4 min), or whose
short answer ends after `ANSWER_BY` (30 s, `short_answer_end`), is rendered and
flagged for Release Approval.

The music (levelled to the voice's -16 LUFS by `audio.level_music`) plays under
everything, its volume a curve of points in dB with straight lines between them:
`UNDER_VOICE_DB` from the first to the last word of every stretch of speech,
reached `DUCK_ATTACK` before it, back up to `ALONE_DB` over `DUCK_RELEASE` after
it; speech with too short a gap to come up in between counts as one stretch. It
fades in from silence over `FADE_IN` and out to silence over the `TAIL`.
"""

from __future__ import annotations

from media_pipeline.timed_script import MASTER_SECONDS, SHORT_ANSWER_BY_SECONDS

FPS = 30
LEAD = 1.0  # seconds of title card before a Segment's Narration starts
TAIL = 3.0  # seconds after the last Narration, while the music fades out
SCHEMA_VERSION = 1

UNDER_VOICE_DB = -18.0  # the music while the creator speaks, relative to the voice's loudness
ALONE_DB = -9.0  # the music between Segments
SILENT_DB = -60.0  # at or below this the music is off
DUCK_ATTACK = 0.3  # seconds: the music is down this long before the first word
DUCK_RELEASE = 0.6  # seconds: it comes back up over this long after the last word
FADE_IN = 1.0  # seconds, from silence at the Master's start

MIN_SECONDS, MAX_SECONDS = MASTER_SECONDS  # 4 to 7 min; longer, and whole sentences are proposed for cutting
ANSWER_BY = SHORT_ANSWER_BY_SECONDS  # the short answer ends within 30 s
KEEP_ROLES = ("question", "short-answer")  # Segments never cut: the opening Question and the 30-second answer
ROLE_NAMES = {"question": "the Question", "short-answer": "the short answer"}


def build(script: dict, narration: dict, *, title_card: dict, music_file: str, cuts=(), graphics=None,
          graphic_style: dict | None = None) -> dict:
    """The timeline for a Master whose every line has its Narration, leaving out the lines
    in `cuts` (whole sentences, checked with `cut_problems`). `graphics` holds the graphic
    Shots' assets by Shot ID ({"landscape", "portrait"}; `graphics.shot_assets`), drawn in
    `graphic_style` (`brand.graphic_style`) in place of the title card (`shot_windows`)."""
    narrated = {part["id"]: part for part in narration["segments"]}
    total = len(script["segments"])
    segments = []
    speech = []
    t = 0.0
    for number, planned in enumerate(script["segments"], 1):
        part = narrated[planned["id"]]
        kept = kept_lines(part, cuts)
        start = t
        voice = _r(start + LEAD)
        seconds = _r(part["seconds"] - cut_seconds(part, cuts))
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
                "lines": [{"id": line["id"], "start": _r(voice + line["start"] - shift),
                           "end": _r(voice + line["end"] - shift)} for line, shift in kept],
            }
        )
        speech += [(voice + line["words"][0]["start"] - shift, voice + line["words"][-1]["end"] - shift)
                   for line, shift in kept if line["words"]]
        t = end
    seconds = _r(t + TAIL)
    segments[-1]["end"] = seconds  # the last title card holds while the music fades out
    for planned, segment in zip(script["segments"], segments):
        segment["shots"] = shot_windows(planned, segment, graphics or {})
    laid_out = {
        "schema": SCHEMA_VERSION,
        "code": script["code"],
        "fps": FPS,
        "seconds": seconds,
        "title_card": title_card,
        "segments": segments,
        "music": {"file": music_file, "volume": music_volume(speech, seconds), "silent_db": SILENT_DB},
    }
    if graphic_style is not None:
        laid_out["graphic_style"] = graphic_style
    return laid_out


def shot_windows(planned: dict, segment: dict, graphics: dict) -> list[dict]:
    """When each of a Segment's Shots is on screen, on the Narration's real timings: the first
    from the Segment's cut, each later one from the start of its first line still in the
    Master, each until the next begins, the last until the Segment's end. A Shot whose lines
    were all cut is left out. Each carries its graphic from `graphics`, or None (title card)."""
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


def master_seconds(narration: dict, cuts=()) -> float:
    """How long the Master runs, leaving out the lines in `cuts` (summed as `build` does)."""
    t = 0.0
    for part in narration["segments"]:
        t = _r(_r(t + LEAD) + _r(part["seconds"] - cut_seconds(part, cuts)))
    return _r(t + TAIL)


def short_answer_end(script: dict, narration: dict) -> float | None:
    """When the short answer's last word ends, in seconds into the Master, on the Narration's real
    timings (laid out as `build` does; the Segments before it are never cut). None without one."""
    roles = {segment["id"]: segment["role"] for segment in script["segments"]}
    t = 0.0
    for part in narration["segments"]:
        voice = _r(t + LEAD)
        if roles[part["id"]] == "short-answer":
            spoken = [line for line in part["lines"] if line["words"]]
            return _r(voice + (spoken[-1]["words"][-1]["end"] if spoken else part["seconds"]))
        t = _r(voice + part["seconds"])
    return None


def kept_ranges(part: dict, cuts) -> list[tuple[float, float]]:
    """The stretches of a Segment's clean Narration file (seconds) that stay once the lines in
    `cuts` are taken out: each cut line goes whole, with the room tone around its sentence."""
    ranges, start = [], 0.0
    for line in part["lines"]:
        if line["id"] in cuts:
            if line["start"] > start:
                ranges.append((start, line["start"]))
            start = line["end"]
    if part["seconds"] > start:
        ranges.append((start, part["seconds"]))
    return ranges


# Cutting to fit 7 minutes.


def cut_candidates(script: dict, narration: dict) -> list[dict]:
    """The sentences that may be cut: any line except a Segment's first, and except the Question's
    and the short answer's. Each with its Segment, text and length in the Narration."""
    texts = {line["id"]: line["text"] for segment in script["segments"] for line in segment["lines"]}
    roles = {segment["id"]: segment["role"] for segment in script["segments"]}
    found = []
    for part in narration["segments"]:
        if roles[part["id"]] in KEEP_ROLES:
            continue
        for line in part["lines"]:
            if line["id"] != f"{part['id']}.l1":
                found.append({"line": line["id"], "segment": part["id"], "text": texts[line["id"]],
                              "seconds": _r(line["end"] - line["start"])})
    return found


def cut_problems(script: dict, narration: dict, cuts) -> list[str]:
    """Every reason the proposed cuts can't stand: a line that may not be cut, cuts the Master
    doesn't need, or too few to bring it within `MAX_SECONDS`."""
    allowed = {candidate["line"] for candidate in cut_candidates(script, narration)}
    lines = {line["id"] for part in narration["segments"] for line in part["lines"]}
    roles = {segment["id"]: segment["role"] for segment in script["segments"]}
    found = []
    for line in cuts:
        if line in allowed:
            continue
        segment = line.split(".")[0]
        if line not in lines:
            found.append(f"{line} is not a line of the Narration.")
        elif roles[segment] in KEEP_ROLES:
            found.append(f"{line} is in {ROLE_NAMES[roles[segment]]}, which is never cut.")
        else:
            found.append(f"{line} is its Segment's first sentence, which is never cut.")
    if found:
        return found
    full = master_seconds(narration)
    if full <= MAX_SECONDS:
        return [f"The Master runs {_clock(full)} without cuts, within {_clock(MAX_SECONDS)}; nothing needs cutting."]
    cut = master_seconds(narration, cuts)
    if cut > MAX_SECONDS:
        return [f"With these cuts the Master runs {_clock(cut)}, still {cut - MAX_SECONDS:.1f} s over "
                f"{_clock(MAX_SECONDS)}; propose more."]
    return [f"The Master fits {_clock(MAX_SECONDS)} without cutting {line}; keep it."
            for line in cuts if master_seconds(narration, set(cuts) - {line}) <= MAX_SECONDS]


def kept_lines(part: dict, cuts) -> list[tuple[dict, float]]:
    """The lines left after `cuts`, each with how far earlier it now starts in the file."""
    kept, shift = [], 0.0
    for line in part["lines"]:
        if line["id"] in cuts:
            shift += line["end"] - line["start"]
        else:
            kept.append((line, shift))
    return kept


def cut_seconds(part: dict, cuts) -> float:
    """How many seconds of a Segment's (or Hook's) Narration the `cuts` take out."""
    return sum(line["end"] - line["start"] for line in part["lines"] if line["id"] in cuts)


def _clock(seconds: float) -> str:
    total = round(seconds)
    return f"{total // 60}:{total % 60:02d}"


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
