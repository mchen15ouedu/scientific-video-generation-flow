"""Takes: where the creator read each line of the Timed Script, and which reading to keep.

A take is one reading of one line: a run of transcribed words in one recording
whose words match the line's closely (difflib ratio of at least `TAKE_RATIO`
over lower-cased words without punctuation). Each stretch of the recording
belongs to at most one take, the closest match claiming it first, so a false
start or another line's words never count twice.

- A take is clean when at most one word in ten (at least one per sentence) was
  left out or added, at most one in ten was placed by the aligner with a score
  below `CLEAN_SCORE`, and at most one in four was written differently. Whisper
  writes names, numbers and spellings its own way however well they are read
  ("Bens", "90", "meters"), and short words often align with low scores; a
  stumble, a skip or a repeat changes the number of words.
- A take takes in words Whisper misheard at the start or end of its sentence, so
  cutting it never clips them.
- A line read more than once keeps its last clean take: recordings are heard in
  order, so a later recording's take beats an earlier one.
- A line with takes but none clean keeps its closest take, for the creator to check.
- A line with no take is reported, never guessed, with the heard words that
  sound most like it (`closest`), so the creator can tell a slip from a mishearing.

Whisper mishears some voices often ("tunnels" as "Eternals", "underground" as
"on the ground", "floodgates" for "flood gates"), and a better Whisper model
mishears the same words (tested 2026-12-11 on the first real recording). So:

- A line with no take by its words is looked for by how it sounds: the run of
  words no take claimed whose letters match the line's (`SOUND_RATIO`), with
  "$5 billion", "7%", "mm" and "m3" spelled the way they are spoken. Words Whisper split
  or joined ("out her" for "outer") count as one misheard word, not as words left
  out or added: so does a number's unit written without its scale word ("110 m3"
  for "110 million cubic meters", spec 55).
- A take whose only faults are words Whisper wrote its own way (or placed with
  low scores) is checked against the recording itself when `choose` is given a
  `verify`: the line's own text is aligned to the take's audio, and if the aligner
  places the line's words as confidently as it places a clean take's
  (`ALIGNED_SCORE`, `ALIGNED_UNSURE`) the take is clean. Words left out or added
  are never forgiven this way: the aligner cannot tell a skipped word from a
  squeezed one.

Whisper squeezes the words after a number ("1.6 mm a year", "44,000 swimming
pools") into a fraction of a second, so its word times end a take before the
creator stops speaking (spec 51). So, with a `verify`, a take whose line or
words hold a number, or that has a word no take claimed right next to it, is
re-timed: the line, its numbers spelled out (`spoken_text`), is aligned over the
take and the audio around it up to the next take's words (or `WIDEN_GAP`), and
the take's edges move out to where the aligner surely places its first and last
words (`Take.since`, `Take.until`), taking in any unclaimed heard words on the
way. An edge the next take's words stop is `cut_short`: not clean, for the
creator to hear. Re-timing comes before the check of misheard takes, and the
check aligns over the re-timed edges (`edges`), so a take whose number Whisper
squeezed is checked against where the voice ends, not where Whisper's words do.
"""

from __future__ import annotations

import math
import re
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass, replace
from difflib import SequenceMatcher

TAKE_RATIO = 0.75
SLIP_SHARE = 0.1  # a clean take may have one word in ten (at least one) left out, added, or unsure
MISHEARD_SHARE = 0.25  # ... and one in four (at least one) that Whisper wrote its own way
CLEAN_SCORE = 0.5  # an aligned word below this score is unsure
WINDOW = (0.8, 1.25)  # a take may hold this many times the line's words
RUN_ON_GAP = 0.6  # seconds: a misheard word this close to a take belongs to its sentence
WIDEN_GAP = 3.0  # seconds: words before or after a take, across a pause up to this long, ...
WIDEN_ALIKE = 0.7  # ... join it when their letters sound like the line's words the take is missing this closely

# Calibrated 2026-12-11 on P001's real recording (14.7 minutes, 86 lines): the lines Whisper
# misheard matched their own reading by letters at 0.84 to 1.0, a skipped phrase at 0.77, and
# no line matched another line's words above 0.8 once takes had claimed their words. Aligning a
# line's own text, clean takes scored a mean of 0.72 to 0.88 with at most 29% of words unsure;
# a line's text over another line's audio scored 0.07 to 0.60 with 33% to 100% unsure.
SOUND_RATIO = 0.8  # letters of a sound-alike take match the line's at least this closely
SOUND_WINDOW = (0.6, 1.5)  # a sound-alike take may hold this many times the line's words ...
SOUND_EXTRA_WORDS = 2  # ... or, for a short line, this many words more ("everything on the ground" for "Everything underground.")
SOUND_LETTERS = 0.35  # ... and this share more or fewer letters than the line
SOUND_ALIKE = 0.5  # words Whisper split or joined still sound like the line's at this letter ratio
ALIGNED_SCORE = 0.7  # a take is heard as written when the aligner places the line's words at this mean score ...
ALIGNED_UNSURE = 0.3  # ... with at most this share of them below CLEAN_SCORE
CLOSEST = 0.5  # an unmatched line's closest heard words are reported when at least this alike
SCALES = {"thousand", "million", "billion", "trillion"}
UNITS = {"mm": "millimeters", "cm": "centimeters", "km": "kilometers", "ft": "feet", "kg": "kilograms",
         "m3": "cubicmeters", "m2": "squaremeters", "km2": "squarekilometers"}
POWERS = str.maketrans("²³", "23")  # "m³" and "m²" as Whisper may write them, read as "m3" and "m2"
RETIME_SCORE = 0.5  # the aligner must place a take's first or last word at least this surely to move its edge ...
RETIME_MIN = 0.15  # ... at least this many seconds outside the heard words
EDGE_SLACK = 0.05  # seconds: a heard word this close inside a new edge is taken in; an edge this close to the next take's words is stopped by them
NUMBER = re.compile(r"[\d$%]")
NUMBER_TOKEN = re.compile(
    r"^(?P<dollar>\$)?(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?:\.(?P<frac>\d+))?(?P<pct>%)?(?P<tail>[.,;:!?)\"']*)$"
)
ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
        "seventeen eighteen nineteen").split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()

Span = tuple[int, str, float, float]  # (recording, line text, start, end): a take's audio and its line
# Per span, the line's words as placed by the aligner: (text, score), or (text, score, start, end)
# with the times in seconds into the recording, which re-timing needs.
Verify = Callable[[list[Span]], list[list[tuple]]]


@dataclass(frozen=True)
class Heard:
    """One transcribed word, in the order the recordings are heard."""

    recording: int  # index into the recordings, in the order they are heard
    text: str
    start: float  # seconds into that recording
    end: float
    score: float | None


@dataclass(frozen=True)
class Take:
    line: str  # line or Hook ID, such as seg3.l2 or short1.hook
    first: int  # index of its first word in the heard words
    last: int  # index of its last word (inclusive)
    ratio: float  # how closely its words (or, found by sound, its letters) match the line's
    clean: bool
    found_by: str = "words"  # "words", or "sound" for a take found by its letters
    aligned: float | None = None  # mean aligner score of the line's own text over the take, when checked
    checkable: bool = False  # not clean only for words Whisper wrote its own way: worth aligning
    missing: tuple[int, int] = (0, 0)  # how many of the line's first and last words no heard word stands for
    since: float | None = None  # when the aligner places the line's start before its first heard word: there
    until: float | None = None  # ... and its end after its last heard word: there (seconds into the recording)
    cut_short: bool = False  # the next (or previous) take's words stopped an edge the aligner placed beyond them


@dataclass(frozen=True)
class Choice:
    take: Take
    takes: int  # how many times the line was read
    spans: tuple[tuple[int, int], ...] = ()  # every take of the line, kept or not: (first, last) heard word


def choose(lines: list[tuple[str, str]], heard: list[Heard], verify: Verify | None = None) -> dict[str, Choice | None]:
    """For each (line ID, text), the take to keep, or None if the line was never read. With
    `verify`, takes whose only faults are Whisper's are checked against the recording."""
    spoken = [n for n, word in enumerate(heard) if normalize(word.text)]  # heard words that hold a letter or digit
    tokens = [normalize(heard[n].text) for n in spoken]
    letters = spoken_letters([heard[n].text for n in spoken])
    recording = [heard[n].recording for n in spoken]
    texts = dict(lines)
    targets = {line_id: _line_tokens(text) for line_id, text in lines}
    candidates = []
    for line_id, (target, _) in targets.items():
        candidates += _candidates(line_id, target, tokens, recording)
    # Best match first; between equal matches, the longer one, so a line that opens with another
    # line's words ("Venice doesn't float; it stands on ...") keeps them.
    candidates.sort(key=lambda c: (-c[0], c[1] - c[2]))
    claimed = [False] * len(tokens)
    accepted = []
    for ratio, i, j, line_id in candidates:
        if not any(claimed[i:j]):
            claimed[i:j] = [True] * (j - i)
            accepted.append((i, j, line_id))
    found: dict[str, list[Take]] = {line_id: [] for line_id in targets}
    words_spoken = [heard[n] for n in spoken]
    for i, j, line_id in accepted:
        target, target_letters = targets[line_id]
        i, j, missing = _whole_sentence(i, j, target, target_letters, tokens, letters, recording, words_spoken,
                                        claimed)
        ratio = SequenceMatcher(None, tokens[i:j], target, autojunk=False).ratio()
        found[line_id].append(_take(line_id, "words", ratio, i, j, spoken, tokens, letters, words_spoken,
                                    target, target_letters, missing))

    # Lines no take was found for by their words: look for them by how they sound, among the words no take claimed.
    sounds = []
    for line_id, (target, target_letters) in targets.items():
        if target and not found[line_id]:
            sounds += _sound_candidates(line_id, "".join(target_letters), len(target), letters, recording, claimed)
    sounds.sort(key=lambda c: (-c[0], c[2] - c[1]))
    for ratio, i, j, line_id in sounds:
        if not any(claimed[i:j]):
            claimed[i:j] = [True] * (j - i)
            target, target_letters = targets[line_id]
            found[line_id].append(_take(line_id, "sound", ratio, i, j, spoken, tokens, letters, words_spoken,
                                        target, target_letters))

    if verify is not None:
        found = _retime(found, verify, texts, heard, spoken, tokens, letters, words_spoken, targets)
        found = _verify(found, verify, texts, heard)
    return {line_id: _keep(found[line_id]) for line_id, _ in lines}


def closest(text: str, heard: list[Heard]) -> tuple[float, int, int] | None:
    """The run of heard words that sounds most like `text`, whichever take claimed them, as
    (letter ratio, first word, last word) into `heard`; None if nothing is at least `CLOSEST` alike."""
    spoken = [n for n, word in enumerate(heard) if normalize(word.text)]
    target, target_letters = _line_tokens(text)
    if not target:
        return None
    found = _sound_candidates("", "".join(target_letters), len(target),
                              spoken_letters([heard[n].text for n in spoken]), [heard[n].recording for n in spoken],
                              [False] * len(spoken), ratio=CLOSEST, window=(0.4, 1.6), letters_share=0.7)
    if not found:
        return None
    ratio, i, j, _ = max(found, key=lambda c: (c[0], -(c[2] - c[1])))
    return round(ratio, 3), spoken[i], spoken[j - 1]


def _line_tokens(text: str) -> tuple[list[str], list[str]]:
    """A line's words as matched (lower case, letters and digits) and as spoken (`spoken_letters`)."""
    words = [word for word in text.split() if normalize(word)]
    return [normalize(word) for word in words], spoken_letters(words)


def _take(line_id, found_by, ratio, i, j, spoken, tokens, letters, words, target, target_letters,
          missing: tuple[int, int] = (0, 0)) -> Take:
    added_or_dropped, substituted, unsure = _faults(tokens[i:j], letters[i:j], target, target_letters, words[i:j])
    n = len(target)
    allowed = max(1, round(n * SLIP_SHARE))
    clean = added_or_dropped <= allowed and substituted <= max(1, round(n * MISHEARD_SHARE)) and unsure <= allowed
    return Take(line_id, spoken[i], spoken[j - 1], round(ratio, 3), clean, found_by,
                checkable=not clean and added_or_dropped <= allowed, missing=missing)


def _faults(heard_tokens, heard_letters, target, target_letters, words: list[Heard]) -> tuple[int, int, int]:
    """What keeps a take of an n-word line from being clean: words left out or added (the creator
    may slip one in ten, at least one: a stumble, a skip, a repeat), words Whisper heard differently
    (one in four, at least one, beyond its own spellings of names and numbers), and words the
    aligner was unsure of (one in ten). A stretch Whisper wrote as more or fewer words that still
    sounds like the line's ("out her" for "outer") is misheard, not words left out or added."""
    added_or_dropped = substituted = 0
    for op, a1, a2, b1, b2 in SequenceMatcher(None, heard_tokens, target, autojunk=False).get_opcodes():
        if op == "replace":
            substituted += min(a2 - a1, b2 - b1)
            if not _sounds_alike("".join(heard_letters[a1:a2]), "".join(target_letters[b1:b2])):
                added_or_dropped += abs((a2 - a1) - (b2 - b1))
        elif op in ("insert", "delete"):
            added_or_dropped += (a2 - a1) + (b2 - b1)
    unsure = sum(1 for w in words if w.score is not None and w.score < CLEAN_SCORE)
    return added_or_dropped, substituted, unsure


def _sounds_alike(heard: str, line: str) -> bool:
    return SequenceMatcher(None, heard, line, autojunk=False).ratio() >= SOUND_ALIKE


def _verify(found: dict[str, list[Take]], verify: Verify, texts: dict[str, str], heard: list[Heard]):
    """Align each checkable take's own line to its audio; clean when the aligner places the line's
    words about as confidently as a clean take's."""
    pending = [(line_id, n) for line_id, takes in found.items() for n, take in enumerate(takes) if take.checkable]
    if not pending:
        return found
    spans = []
    for line_id, n in pending:
        take = found[line_id][n]
        start, end = edges(take, heard)
        spans.append((heard[take.first].recording, spoken_text(texts[line_id]), start, end))
    checked = {key: list(takes) for key, takes in found.items()}
    for (line_id, n), words in zip(pending, verify(spans)):
        mean, heard_as_written = aligned([(word[0], word[1]) for word in words])
        checked[line_id][n] = replace(found[line_id][n], clean=heard_as_written, checkable=False,
                                      aligned=None if mean is None else round(mean, 3))
    return checked


def edges(take: Take, heard: list[Heard]) -> tuple[float, float]:
    """Where a take's audio starts and ends, in seconds into its recording: its heard words, or
    the aligner's placing of the line beyond them."""
    start, end = heard[take.first].start, heard[take.last].end
    return (start if take.since is None else min(start, take.since)), (end if take.until is None else max(end, take.until))


def _retime(found, verify: Verify, texts, heard: list[Heard], spoken, tokens, letters, words_spoken, targets):
    """Move the edges of takes Whisper may have timed short (a number in the line or the take, or
    an unclaimed word right next to it) out to where the aligner places the line's first and last
    words, in the audio between the neighbouring takes' words."""
    owner = {k: (line_id, n) for line_id, line_takes in found.items() for n, take in enumerate(line_takes)
             for k in range(take.first, take.last + 1)}
    pending, bounds, spans = [], [], []
    for line_id, line_takes in found.items():
        for n, take in enumerate(line_takes):
            if not _worth_retiming(take, texts[line_id], heard, owner):
                continue
            low, low_held = _bound(take.first, -1, heard, owner, (line_id, n))
            high, high_held = _bound(take.last, 1, heard, owner, (line_id, n))
            pending.append((line_id, n))
            bounds.append((low, low_held, high, high_held))
            # One span per edge: the aligner places a line's end less surely when the audio before
            # the take is in its span too (tested 2026-12-14 on P001's seg6.l1), and its start
            # likewise.
            recording, text = heard[take.first].recording, spoken_text(texts[line_id])
            spans += [(recording, text, low, heard[take.last].end), (recording, text, heard[take.first].start, high)]
    if not pending:
        return found
    placings = verify(spans)
    retimed = {key: list(line_takes) for key, line_takes in found.items()}
    for k, ((line_id, n), (low, low_held, high, high_held)) in enumerate(zip(pending, bounds)):
        opening = [w for w in placings[2 * k] if len(w) >= 4 and w[2] is not None and w[3] is not None]
        closing = [w for w in placings[2 * k + 1] if len(w) >= 4 and w[2] is not None and w[3] is not None]
        if not (opening and closing):
            continue
        take = found[line_id][n]
        (_, first_score, first_start, _), (_, last_score, _, last_end) = opening[0][:4], closing[-1][:4]
        since = max(first_start, low) if (first_score or 0) >= RETIME_SCORE and first_start < heard[take.first].start - RETIME_MIN else None
        until = min(last_end, high) if (last_score or 0) >= RETIME_SCORE and last_end > heard[take.last].end + RETIME_MIN else None
        if since is None and until is None:
            continue
        cut_short = bool((until is not None and high_held and last_end >= high - EDGE_SLACK)
                         or (since is not None and low_held and first_start <= low + EDGE_SLACK))
        first, last, recording = take.first, take.last, heard[take.first].recording
        while (since is not None and first > 0 and heard[first - 1].recording == recording
               and first - 1 not in owner and heard[first - 1].start >= since - EDGE_SLACK):
            first -= 1
        while (until is not None and last + 1 < len(heard) and heard[last + 1].recording == recording
               and last + 1 not in owner and heard[last + 1].end <= until + EDGE_SLACK):
            last += 1
        missing = (0 if since is not None else take.missing[0], 0 if until is not None else take.missing[1])
        if (first, last) != (take.first, take.last):
            owner.update({k: (line_id, n) for k in range(first, last + 1)})
            i, j = bisect_left(spoken, first), bisect_right(spoken, last)
            target, target_letters = targets[line_id]
            ratio = SequenceMatcher(None, tokens[i:j], target, autojunk=False).ratio()
            take = _take(line_id, take.found_by, ratio, i, j, spoken, tokens, letters, words_spoken, target,
                         target_letters, missing)
        else:
            take = replace(take, missing=missing)
        retimed[line_id][n] = replace(
            take,
            since=since if since is not None and since < heard[first].start - EDGE_SLACK else None,
            until=until if until is not None and until > heard[last].end + EDGE_SLACK else None,
            cut_short=cut_short,
            clean=take.clean and not cut_short,
            checkable=take.checkable and not cut_short,
        )
    return retimed


def _worth_retiming(take: Take, text: str, heard: list[Heard], owner: dict) -> bool:
    """Whether Whisper may have timed a take short: its line or its words hold a number, or a word
    no take claimed follows or precedes it without a pause."""
    if NUMBER.search(text) or any(NUMBER.search(w.text) for w in heard[take.first : take.last + 1]):
        return True
    recording = heard[take.first].recording
    before, after = take.first - 1, take.last + 1
    if before >= 0 and heard[before].recording == recording and before not in owner:
        if heard[take.first].start - heard[before].end <= RUN_ON_GAP:
            return True
    if after < len(heard) and heard[after].recording == recording and after not in owner:
        if heard[after].start - heard[take.last].end <= RUN_ON_GAP:
            return True
    return False


def _bound(edge: int, step: int, heard: list[Heard], owner: dict, me: tuple) -> tuple[float, bool]:
    """How far the audio around a take may be searched, from its `edge` word going back (`step` -1)
    or forward (1): up to another take's nearest word (and True), or `WIDEN_GAP` (and False)."""
    recording = heard[edge].recording
    limit = heard[edge].end + WIDEN_GAP if step > 0 else heard[edge].start - WIDEN_GAP
    k = edge + step
    while 0 <= k < len(heard) and heard[k].recording == recording:
        if (step > 0 and heard[k].start >= limit) or (step < 0 and heard[k].end <= limit):
            break
        holder = owner.get(k)
        if holder is not None and holder != me:
            return (heard[k].start if step > 0 else heard[k].end), True
        k += step
    return (limit if step > 0 else max(0.0, limit)), False


def aligned(words: list[tuple[str, float | None]]) -> tuple[float | None, bool]:
    """The aligner's mean score over a line's own words, and whether that says the recording carries
    the line as written. Words with no letter ("1.6", "2100") are left out: the aligner cannot spell digits."""
    scores = [score for text, score in words if score is not None and re.search(r"[a-z]", text.lower())]
    if not scores:
        return None, False
    mean = sum(scores) / len(scores)
    unsure = sum(1 for score in scores if score < CLEAN_SCORE) / len(scores)
    return mean, mean >= ALIGNED_SCORE and unsure <= ALIGNED_UNSURE


def _whole_sentence(i, j, target, target_letters, tokens, letters, recording, words, claimed):
    """Widen a take over words Whisper misheard at either end of the line, so the cut doesn't clip
    them. When the line's first (or last) words matched nothing, take in the unclaimed words right
    before (or after) it that follow without a pause; then, for any still missing, the unclaimed
    words across a longer pause (a breath, or a full stop Whisper put inside the line) whose letters
    sound like the missing words. Returns the widened take and how many of the line's first and
    last words still have no heard word standing for them."""
    blocks = _blocks(tokens[i:j], target)
    first, last = blocks[0], blocks[-1]
    missing_before = first.b - first.a
    missing_after = (len(target) - (last.b + last.size)) - ((j - i) - (last.a + last.size))
    # Words the take already says, only spelled another way: "$7 billion" holds "... billion dollars".
    heard_letters = "".join(letters[i:j])
    if missing_before > 0 and heard_letters.startswith("".join(target_letters[:missing_before])):
        missing_before = 0
    if missing_after > 0 and heard_letters.endswith("".join(target_letters[-missing_after:])):
        missing_after = 0
    while missing_before > 0 and i > 0 and _runs_on(i - 1, i, recording, words, claimed):
        i -= 1
        claimed[i] = True
        missing_before -= 1
    while missing_after > 0 and j < len(tokens) and _runs_on(j, j - 1, recording, words, claimed):
        claimed[j] = True
        j += 1
        missing_after -= 1
    if missing_before > 0:
        reached = _reach(i, -1, "".join(target_letters[:missing_before]), missing_before, letters, recording,
                         words, claimed)
        if reached is not None:
            claimed[reached:i] = [True] * (i - reached)
            i, missing_before = reached, 0
    if missing_after > 0:
        reached = _reach(j - 1, 1, "".join(target_letters[-missing_after:]), missing_after, letters, recording,
                         words, claimed)
        if reached is not None:
            claimed[j : reached + 1] = [True] * (reached + 1 - j)
            j, missing_after = reached + 1, 0
    return i, j, (max(0, missing_before), max(0, missing_after))


def _reach(edge: int, step: int, missing: str, n: int, letters, recording, words, claimed) -> int | None:
    """The farthest word, from the take's `edge` word going back (`step` -1) or forward (1), of the
    run of unclaimed words that sounds most like the `n` missing words' letters (`missing`), at
    least `WIDEN_ALIKE`; None if no run does. The run stays in one recording, with no pause in it
    or before it longer than `WIDEN_GAP`, and holds at most `SOUND_EXTRA_WORDS` more words than are missing."""
    best: tuple[float, int] | None = None
    heard: list[str] = []
    at = edge
    for _ in range(n + SOUND_EXTRA_WORDS):
        nxt = at + step
        if not 0 <= nxt < len(letters) or claimed[nxt] or recording[nxt] != recording[edge]:
            break
        earlier, later = sorted((nxt, at))
        if words[later].start - words[earlier].end > WIDEN_GAP:
            break
        heard = [letters[nxt], *heard] if step < 0 else [*heard, letters[nxt]]
        at = nxt
        alike = SequenceMatcher(None, "".join(heard), missing, autojunk=False).ratio()
        if alike >= WIDEN_ALIKE and (best is None or alike > best[0]):
            best = (alike, at)
    return None if best is None else best[1]


def _blocks(heard_tokens: list[str], target: list[str]):
    """Runs of words heard as written: (a: index heard, b: index in the line, size)."""
    return SequenceMatcher(None, heard_tokens, target, autojunk=False).get_matching_blocks()[:-1]


def _runs_on(new: int, taken: int, recording, words, claimed) -> bool:
    """Whether the unclaimed word `new` follows on from the take's word `taken` without a pause."""
    earlier, later = sorted((new, taken))
    return (
        not claimed[new]
        and recording[new] == recording[taken]
        and words[later].start - words[earlier].end <= RUN_ON_GAP
    )


def _candidates(line_id: str, target: list[str], tokens: list[str], recording: list[int]) -> list[tuple]:
    """Every window of heard words, within one recording, that matches the line closely enough."""
    n = len(target)
    if not n:
        return []
    wanted = set(target)
    hits = [0]
    for token in tokens:
        hits.append(hits[-1] + (token in wanted))
    low, high = max(1, math.floor(n * WINDOW[0])), math.ceil(n * WINDOW[1])
    matcher = SequenceMatcher(None, autojunk=False)
    matcher.set_seq2(target)
    found = []
    for size in range(low, high + 1):
        for i in range(len(tokens) - size + 1):
            j = i + size
            # The ratio is 2 * matched / (n + size), and no more words can match than the window
            # shares with the line: skip windows that cannot reach TAKE_RATIO. A window that starts
            # or ends with a word not in the line is beaten by the same window without it.
            if (
                tokens[i] not in wanted
                or tokens[j - 1] not in wanted
                or 2 * (hits[j] - hits[i]) < TAKE_RATIO * (n + size)
                or recording[i] != recording[j - 1]
            ):
                continue
            matcher.set_seq1(tokens[i:j])
            ratio = matcher.ratio()
            if ratio >= TAKE_RATIO:
                found.append((ratio, i, j, line_id))
    return found


def _sound_candidates(line_id: str, target: str, n: int, letters: list[str], recording: list[int],
                      claimed: list[bool], *, ratio: float = SOUND_RATIO, window: tuple[float, float] = SOUND_WINDOW,
                      letters_share: float = SOUND_LETTERS) -> list[tuple]:
    """Every run of unclaimed heard words, within one recording, whose letters match the line's
    letters (`target`) at `ratio` or more."""
    if not target:
        return []
    fewest_words = max(1, math.floor(n * window[0]))
    most_words = max(math.ceil(n * window[1]), n + SOUND_EXTRA_WORDS)
    fewest_letters, most_letters = len(target) * (1 - letters_share), len(target) * (1 + letters_share)
    matcher = SequenceMatcher(None, autojunk=False)
    matcher.set_seq2(target)
    found = []
    for i in range(len(letters)):
        if claimed[i]:
            continue
        heard = ""
        for j in range(i + 1, min(len(letters), i + most_words) + 1):
            if claimed[j - 1] or recording[j - 1] != recording[i]:
                break
            heard += letters[j - 1]
            if len(heard) > most_letters:
                break
            if j - i < fewest_words or len(heard) < fewest_letters:
                continue
            matcher.set_seq1(heard)
            if matcher.real_quick_ratio() < ratio or matcher.quick_ratio() < ratio:
                continue
            alike = matcher.ratio()
            if alike >= ratio:
                found.append((alike, i, j, line_id))
    return found


def _keep(takes: list[Take]) -> Choice | None:
    if not takes:
        return None
    takes = sorted(takes, key=lambda take: take.first)
    clean = [take for take in takes if take.clean]
    kept = clean[-1] if clean else max(takes, key=lambda take: (take.ratio, take.first))
    return Choice(kept, len(takes), tuple((take.first, take.last) for take in takes))


def allowance() -> str:
    """How much a take may differ from its line and still count, in plain words, for the Reading
    Sheet and the Narration report (spec 39): what `_take` counts as clean (`SLIP_SHARE`,
    `MISHEARD_SHARE`) and what `_candidates` finds (`TAKE_RATIO`, a difflib ratio: twice the words in
    common over the line's and the take's words together, and `WINDOW`)."""
    slip, misheard = round(1 / SLIP_SHARE), round(1 / MISHEARD_SHARE)
    return (
        f"A take counts as clean with up to 1 word in {slip} added or left out, 1 word in {slip} the transcription is "
        f"unsure of, and 1 word in {misheard} heard as another word (each at least one per line). A line is found "
        f"where the words in common make up at least {TAKE_RATIO:.0%} of the line's and your words together: a "
        f"10-word line said in 10 words needs {math.ceil(TAKE_RATIO * 10)} words in common. What you said may hold "
        f"{WINDOW[0]:.0%} to {WINDOW[1]:.0%} of the line's words; past that the line is reported as not found."
    )


def normalize(word: str) -> str:
    """Lower case, letters and digits only: "Don't," -> "dont"."""
    return re.sub(r"[^a-z0-9]+", "", word.lower())


def words_of(text: str) -> list[str]:
    """The words of `text` as they are compared: each `normalize`d, with those left empty (a dash,
    a lone mark) left out."""
    return [word for word in (normalize(part) for part in text.split()) if word]


def spoken_letters(words: list[str]) -> list[str]:
    """Each word as its letters sound when read aloud, for matching by sound: "$5 billion" ->
    "5", "billiondollars"; "$40" -> "40dollars"; "7%" -> "7percent"; "mm" -> "millimeters"; "m3" or
    "m³" -> "cubicmeters"."""
    out = []
    for n, word in enumerate(words):
        lower = word.lower().translate(POWERS)
        letters = normalize(lower)
        following = normalize(words[n + 1]) if n + 1 < len(words) else ""
        if lower.startswith("$") and following not in SCALES:
            letters += "dollars"
        if letters in SCALES and n and words[n - 1].startswith("$"):
            letters += "dollars"
        if lower.rstrip(".,;:!?").endswith("%"):
            letters += "percent"
        out.append(UNITS.get(letters, letters))
    return out


def spoken_text(text: str) -> str:
    """A line with its numbers written as they are read aloud, for the aligner, which cannot place
    digits: "1.6" -> "one point six", "44,000" -> "forty four thousand", "$7 billion" -> "seven
    billion dollars", "7%" -> "seven percent", and four-digit numbers as years ("1856" -> "eighteen
    fifty six", "2100" -> "twenty one hundred")."""
    return " ".join(spoken_words(text))


def spoken_words(text: str) -> list[str]:
    """`spoken_text` word by word: for each word of `text` (split on spaces), how it is read aloud,
    which may be several words ("44,000" -> "forty four thousand")."""
    out, dollars = [], False
    tokens = text.split()
    for n, token in enumerate(tokens):
        found = NUMBER_TOKEN.match(token)
        if found is None:
            core = token.rstrip(".,;:!?)\"'")
            if dollars and core.lower() in SCALES:
                token = f"{core} dollars{token[len(core):]}"
            dollars = False
            out.append(token)
            continue
        digits = found["int"].replace(",", "")
        as_year = "," not in found["int"] and not (found["frac"] or found["dollar"] or found["pct"])
        words = _year(int(digits)) if as_year and len(digits) == 4 and 1100 <= int(digits) <= 2199 else _integer(int(digits))
        if found["frac"]:
            words += ["point", *(ONES[int(d)] for d in found["frac"])]
        if found["pct"]:
            words.append("percent")
        following = tokens[n + 1].rstrip(".,;:!?)\"'").lower() if n + 1 < len(tokens) else ""
        dollars = bool(found["dollar"]) and following in SCALES and not found["tail"]
        if found["dollar"] and not dollars:
            words.append("dollars")
        out.append(" ".join(words) + found["tail"])
    return out


def _below_thousand(n: int) -> list[str]:
    words = []
    if n >= 100:
        words += [ONES[n // 100], "hundred"]
        n %= 100
    if n >= 20:
        words.append(TENS[n // 10])
        if n % 10:
            words.append(ONES[n % 10])
    elif n or not words:
        words.append(ONES[n])
    return words


def _integer(n: int) -> list[str]:
    words = []
    for value, name in ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        if n >= value:
            words += [*_below_thousand(n // value), name]
            n %= value
    return words + _below_thousand(n) if n or not words else words


def _year(n: int) -> list[str]:
    high, low = divmod(n, 100)
    if 2000 <= n <= 2009:
        return _integer(n)
    if low == 0:
        return [*_below_thousand(high), "hundred"]
    return [*_below_thousand(high), *(["oh", ONES[low]] if low < 10 else _below_thousand(low))]
