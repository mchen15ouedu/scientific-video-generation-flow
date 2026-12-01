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
- A line with no take is reported, never guessed.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

TAKE_RATIO = 0.75
SLIP_SHARE = 0.1  # a clean take may have one word in ten (at least one) left out, added, or unsure
MISHEARD_SHARE = 0.25  # ... and one in four (at least one) that Whisper wrote its own way
CLEAN_SCORE = 0.5  # an aligned word below this score is unsure
WINDOW = (0.8, 1.25)  # a take may hold this many times the line's words
RUN_ON_GAP = 0.6  # seconds: a misheard word this close to a take belongs to its sentence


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
    ratio: float
    clean: bool


@dataclass(frozen=True)
class Choice:
    take: Take
    takes: int  # how many times the line was read


def choose(lines: list[tuple[str, str]], heard: list[Heard]) -> dict[str, Choice | None]:
    """For each (line ID, text), the take to keep, or None if the line was never read."""
    spoken = [n for n, word in enumerate(heard) if normalize(word.text)]  # heard words that hold a letter or digit
    tokens = [normalize(heard[n].text) for n in spoken]
    recording = [heard[n].recording for n in spoken]
    targets = {line_id: [t for t in map(normalize, text.split()) if t] for line_id, text in lines}
    candidates = []
    for line_id, target in targets.items():
        candidates += _candidates(line_id, target, tokens, recording)
    candidates.sort(key=lambda c: (-c[0], c[2] - c[1]))
    claimed = [False] * len(tokens)
    accepted = []
    for ratio, i, j, line_id in candidates:
        if not any(claimed[i:j]):
            claimed[i:j] = [True] * (j - i)
            accepted.append((i, j, line_id))
    found: dict[str, list[Take]] = {line_id: [] for line_id in targets}
    words_spoken = [heard[n] for n in spoken]
    for i, j, line_id in accepted:
        target = targets[line_id]
        i, j = _whole_sentence(i, j, target, tokens, recording, words_spoken, claimed)
        matcher = SequenceMatcher(None, tokens[i:j], target, autojunk=False)
        found[line_id].append(
            Take(line_id, spoken[i], spoken[j - 1], round(matcher.ratio(), 3),
                 _clean(matcher, len(target), words_spoken[i:j]))
        )
    return {line_id: _keep(found[line_id]) for line_id, _ in lines}


def _clean(matcher: SequenceMatcher, n: int, words: list[Heard]) -> bool:
    """A take of an n-word line is clean unless the creator left words out or added some
    (more than one in ten, at least one, allowed: a stumble, a skip, a repeat), Whisper heard
    more than one in four words differently (more than its own spellings of names and
    numbers), or the aligner was unsure of more than one word in ten."""
    allowed = max(1, round(n * SLIP_SHARE))
    added_or_dropped = substituted = 0
    for op, a1, a2, b1, b2 in matcher.get_opcodes():
        if op == "replace":
            substituted += min(a2 - a1, b2 - b1)
            added_or_dropped += abs((a2 - a1) - (b2 - b1))
        elif op in ("insert", "delete"):
            added_or_dropped += (a2 - a1) + (b2 - b1)
    unsure = sum(1 for w in words if w.score is not None and w.score < CLEAN_SCORE)
    return added_or_dropped <= allowed and substituted <= max(1, round(n * MISHEARD_SHARE)) and unsure <= allowed


def _whole_sentence(i, j, target, tokens, recording, words, claimed) -> tuple[int, int]:
    """Widen a take over words Whisper misheard at either end of the sentence: when the line's
    first (or last) words matched nothing, take in as many unclaimed words right before (or
    after) it, if they follow without a pause. Otherwise the cut would clip those words."""
    blocks = _blocks(tokens[i:j], target)
    first, last = blocks[0], blocks[-1]
    missing_before = first.b - first.a
    missing_after = (len(target) - (last.b + last.size)) - ((j - i) - (last.a + last.size))
    while missing_before > 0 and i > 0 and _runs_on(i - 1, i, recording, words, claimed):
        i -= 1
        claimed[i] = True
        missing_before -= 1
    while missing_after > 0 and j < len(tokens) and _runs_on(j, j - 1, recording, words, claimed):
        claimed[j] = True
        j += 1
        missing_after -= 1
    return i, j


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


def _keep(takes: list[Take]) -> Choice | None:
    if not takes:
        return None
    takes = sorted(takes, key=lambda take: take.first)
    clean = [take for take in takes if take.clean]
    kept = clean[-1] if clean else max(takes, key=lambda take: (take.ratio, take.first))
    return Choice(kept, len(takes))


def normalize(word: str) -> str:
    """Lower case, letters and digits only: "Don't," -> "dont"."""
    return re.sub(r"[^a-z0-9]+", "", word.lower())
