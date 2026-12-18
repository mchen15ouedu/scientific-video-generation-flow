"""What was heard against the script: the kept takes that hold a stumble, may hold a slip, or say
a few words differently (spec 54).

A take counts as clean when at most one word in ten is added, left out or unsure
(`takes.SLIP_SHARE`). That slack is there for Whisper's mishearings, but it also lets a real
half-word through ("actu... losing", "four... 44,000", "av... avenues"). So Narration hears each
kept take twice: its words in the whole recording, and the take cut out and transcribed again on
its own, as a second opinion. `compare` compares each with the line, word by word, with numbers
spelled out as they are read (`takes.spoken_words`) and Whisper's own spellings forgiven (the same
letters written as more or fewer words: "floodgates", "head-on", "m3"; a unit without its scale
word: "110 m3" for "110 million cubic meters"). Then:

- A word heard as a word that sounds like it ("tunnels" as "Eternals") by only one transcription,
  or heard as a different sound-alike by each, is Whisper's. It is not reported. A number is never
  a sound-alike: "forty" heard as "fourteen" is a different number.
- Any difference both transcriptions heard is reported. A word both heard as the same sound-alike
  ("floors" as "floor", "rises" as "rose") is "words differ": the same model on the same audio
  often mishears a word the same way twice ("Manhattan" as "Mahatma"), so the creator listens and
  decides. Any other difference both heard is the creator's reading. It is a stumble when it adds
  a half-word or a repeat (a word beyond the small words Whisper often adds or drops,
  `SMALL_WORDS`, the line's word beside it said twice, or the start of the next word), or when a
  number is said differently (a number word changed, left out or added). Anything else both heard
  (a small word added, a word left out or changed) is "words differ", meaning the same.
- Any other difference only one heard, or the same place heard differently by each, "may have a
  slip", for the creator to listen to. Small words count too.

A line's group is its worst difference: stumble, then may have a slip, then words differ.

`spoken` gives the line as the creator said it (spec 39), for them to adopt into the Timed Script
(`adopt`): the line's words with each difference both transcriptions heard the same way put in,
and any words that ran on from the take without a pause (`before`, `after`), which the take left
out. A half-word or a repeat is a restart, never wording, and what only one transcription heard
is not sure enough to adopt: there the line keeps its own words. Nor is a sound-alike both heard,
which is as likely Whisper's as the creator's.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from media_pipeline.takes import ONES, POWERS, SCALES, SOUND_ALIKE, TENS, UNITS, normalize, spoken_words

STUMBLE, SLIP, DIFFER = "stumble", "may have a slip", "words differ"
GROUPS = (STUMBLE, SLIP, DIFFER)  # worst first
BOTH, RECORDING, ALONE = "both", "recording", "alone"  # which transcription heard a difference
SMALL_WORDS = frozenset(
    "a an the and or but so of in on at to for from with by as is it its this that these those there theres "
    "they their we our you your i he she him his her be are was".split()
)  # words Whisper often adds, drops or swaps for one another
HALF_WORD_LETTERS = 2  # an added word that begins the next word of the line, at least this long, is half of it
EDGE_PUNCTUATION = ",.;:!?\"'()"
HYPHENS = re.compile("[-\u2010-\u2015]")  # "forty-four" is heard as "forty four"
CONTRACTED = {"n't": "not", "'re": "are", "'m": "am", "'ve": "have", "'ll": "will"}  # endings read as words
IRREGULAR = {"can't": "can not", "won't": "will not", "shan't": "shall not"}
IS_BEFORE = frozenset("it that there here what who where how he she".split())  # words whose "'s" is "is"
NUMBER_WORDS = frozenset([*ONES, *TENS[2:], "hundred", *SCALES, "point"])  # a number as it is read aloud


@dataclass(frozen=True)
class Difference:
    """One place where a take's words differ from its line's."""

    kind: str  # "added", "left out" or "changed"
    script: str  # the line's words there, as written ("" when words were added)
    at: tuple[int, int]  # those words as indexes into the line's words, end exclusive (equal when added before at[0])
    heard: str | None  # what the transcription in the whole recording has there; None: the line's words
    heard_alone: str | None  # ... and the transcription of the take on its own
    heard_in: str  # BOTH, RECORDING or ALONE
    group: str  # STUMBLE, SLIP or DIFFER
    before: str  # the line's word right after the place, as written ("" at the end of the line)

    def as_record(self) -> dict:
        return {"kind": self.kind, "script": self.script, "at": list(self.at), "heard": self.heard,
                "heard_alone": self.heard_alone, "heard_in": self.heard_in, "group": self.group}


@dataclass(frozen=True)
class Finding:
    group: str  # the worst of its differences
    differences: list[Difference]


@dataclass(frozen=True)
class _Edit:
    side: int  # 0: heard in the whole recording, 1: heard on its own
    kind: str  # "added", "left out" or "changed"
    b1: int  # the line's tokens [b1, b2) it stands in for; b1 == b2 when words were added before token b1
    b2: int
    heard: tuple[str, ...]  # the heard tokens
    words: tuple[int, ...]  # the heard words they came from, as indexes
    alike: bool = False  # changed words that sound like the line's, and hold no number


def compare(text: str, in_recording: list[str], alone: list[str]) -> Finding | None:
    """How a kept take of the line `text` differs from it, judged from its words as heard in the
    whole recording and as heard on its own (each a list of Whisper's words); None if nothing is
    worth reporting."""
    words = text.split()
    heard = [_plain_words(in_recording), _plain_words(alone)]
    line = _tokens(words)
    edits = [_edits(side, line, _tokens(heard[side])) for side in (0, 1)]
    differences = [
        _difference(group, items, words, line, heard)
        for group, items in _judge(edits[0], edits[1], [token for token, _ in line])
        if group is not None
    ]
    if not differences:
        return None
    differences.sort(key=lambda d: d.at)
    return Finding(min((d.group for d in differences), key=GROUPS.index), differences)


def describe(difference: Difference) -> str:
    """A difference in a few words, for the report: 'adds "av" before "avenues"'."""
    where = f'before "{difference.before}"' if difference.before else "at the end"
    if difference.heard_in == BOTH and not _same_words(difference.heard, difference.heard_alone):
        if difference.kind == "added":
            return (f'adds "{difference.heard}" in the recording and "{difference.heard_alone}" on its own, {where}')
        return (f'"{difference.script}" heard {_as(difference.heard)} in the recording and '
                f'{_as(difference.heard_alone)} on its own')
    said = difference.heard if difference.heard is not None else difference.heard_alone
    if difference.kind == "added":
        note = f'adds "{said}" {where}'
    elif difference.kind == "left out":
        note = f'leaves out "{difference.script}"'
    else:
        note = f'"{difference.script}" heard as "{said}"'
    if difference.heard_in == RECORDING:
        note += " (heard only in the whole recording)"
    elif difference.heard_in == ALONE:
        note += " (heard only on its own)"
    return note


def _same_words(one: str | None, two: str | None) -> bool:
    return [t for t, _ in _tokens((one or "").split())] == [t for t, _ in _tokens((two or "").split())]


def _as(text: str | None) -> str:
    return f'as "{text}"' if text else "as nothing"


def _plain_words(words: list[str]) -> list[str]:
    return " ".join(words).split()


def _tokens(words: list[str]) -> list[tuple[str, int]]:
    """Each word as matched (lower case, letters and digits, hyphenated parts apart, numbers spelled
    out, contractions and units as words), with the index of the written word it came from."""
    parts = [(part, n) for n, word in enumerate(words) for part in HYPHENS.sub(" ", word).split()]
    out = []
    for (_, n), spoken in zip(parts, spoken_words(" ".join(part for part, _ in parts))):
        for part in " ".join(_expanded(part) for part in spoken.split()).split():
            token = normalize(part.lower().translate(POWERS))
            token = UNITS.get(token, token)
            if token:
                out.append((token, n))
    return out


def _expanded(word: str) -> str:
    """A contraction as its full words, so "It's" for "It is" is no difference: "don't" -> "do not",
    "we're" -> "we are", "it's" -> "it is" (a noun's "'s" is left alone)."""
    lower = word.lower().replace("\u2019", "'")
    core = lower.strip(EDGE_PUNCTUATION)
    if core in IRREGULAR:
        return IRREGULAR[core]
    for ending, full in CONTRACTED.items():
        if core.endswith(ending) and len(core) > len(ending):
            return f"{core[: -len(ending)]} {full}"
    if core.endswith("'s") and core[:-2] in IS_BEFORE:
        return f"{core[:-2]} is"
    return word


def _edits(side: int, line: list[tuple[str, int]], heard: list[tuple[str, int]]) -> list[_Edit]:
    """Where the heard tokens differ from the line's, leaving out Whisper's own spellings (the same
    letters written as more or fewer words). Words changed to words that sound like the line's,
    with no number in them, are marked `alike`."""
    target, said = [token for token, _ in line], [token for token, _ in heard]
    out = []
    for op, b1, b2, a1, a2 in SequenceMatcher(None, target, said, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if op == "replace" and _spelling(said[a1:a2], target[b1:b2]):
            continue
        # A run replaced by as many words that doesn't sound alike as a whole is judged word by word:
        # "would cost" heard as "will cause" holds one word changed and one misheard.
        split = (op == "replace" and b2 - b1 == a2 - a1 > 1
                 and not _sound_alike(said[a1:a2], target[b1:b2]))
        runs = list(zip(range(b1, b2), range(a1, a2))) if split else [(None, None)]
        for b, a in runs:
            lo, hi, start, end = (b1, b2, a1, a2) if b is None else (b, b + 1, a, a + 1)
            tokens = tuple(said[start:end])
            if op == "insert":
                kind = "added"
            elif op == "delete":
                kind = "left out"
            elif _spelling(tokens, target[lo:hi]):
                continue
            else:
                kind = "changed"
            alike = kind == "changed" and _sound_alike(tokens, target[lo:hi])
            out.append(_Edit(side, kind, lo, hi, tokens, tuple(sorted({heard[k][1] for k in range(start, end)})), alike))
    return out


def _spelling(heard: list[str] | tuple[str, ...], line: list[str] | tuple[str, ...]) -> bool:
    """Whether heard tokens are the line's written Whisper's way: the same letters as more or fewer
    words ("floodgates"), or a unit without its scale word ("m3" for "million cubic meters")."""
    return "".join(heard) in ("".join(line), "".join(token for token in line if token not in SCALES))


def _sound_alike(heard: list[str] | tuple[str, ...], line: list[str] | tuple[str, ...]) -> bool:
    """Whether heard tokens sound like the line's and hold no number: a number heard as another
    ("forty" as "fourteen") is never Whisper's mishearing."""
    return not any(map(_number, (*heard, *line))) and _alike("".join(heard), "".join(line))


def _number(token: str) -> bool:
    return token in NUMBER_WORDS or any(char.isdigit() for char in token)


def _alike(heard: str, line: str) -> bool:
    """Whether heard letters sound like the line's, whichever way round they are compared."""
    return max(SequenceMatcher(None, heard, line, autojunk=False).ratio(),
               SequenceMatcher(None, line, heard, autojunk=False).ratio()) >= SOUND_ALIKE


def _judge(first: list[_Edit], second: list[_Edit], line: list[str]) -> list[tuple[str | None, list[_Edit]]]:
    """Each difference (one or more edits) and its group, or None when it is Whisper's."""
    found: list[tuple[str | None, list[_Edit]]] = []
    left = list(second)
    unmatched = []
    for edit in first:
        same = next((other for other in left if (other.kind, other.b1, other.b2, other.heard)
                     == (edit.kind, edit.b1, edit.b2, edit.heard)), None)
        if same is None and edit.kind == "added":  # both heard words added in the same place, if not the same words
            same = next((other for other in left if other.kind == "added" and other.b1 == edit.b1), None)
        if same is None:
            unmatched.append(edit)
            continue
        left.remove(same)
        found.append((_heard_by_both(edit, same, line), [edit, same]))
    # What is left was heard by one transcription only, or differently by each.
    for items in _overlapping(unmatched + left):
        found.append((None if all(edit.alike for edit in items) else SLIP, items))
    return found


def _heard_by_both(edit: _Edit, other: _Edit, line: list[str]) -> str:
    if edit.kind != "added":
        return STUMBLE if any(map(_number, (*edit.heard, *line[edit.b1 : edit.b2]))) else DIFFER
    at = edit.b1
    neighbours = [line[k] for k in (at - 1, at) if 0 <= k < len(line)]
    following = line[at] if at < len(line) else ""
    for token in edit.heard + other.heard:
        if token not in SMALL_WORDS or token in neighbours:
            return STUMBLE
        if len(token) >= HALF_WORD_LETTERS and following.startswith(token) and token != following:
            return STUMBLE
    return DIFFER


def _overlapping(edits: list[_Edit]) -> list[list[_Edit]]:
    """The edits in groups that stand for the same place in the line."""
    groups: list[list[_Edit]] = []
    for edit in sorted(edits, key=lambda e: (e.b1, e.b2, e.side)):
        touching = [group for group in groups if any(_overlap(edit, other) for other in group)]
        merged = [edit, *(other for group in touching for other in group)]
        groups = [group for group in groups if group not in touching] + [merged]
    return [sorted(group, key=lambda e: (e.side, e.b1)) for group in groups]


def _overlap(one: _Edit, two: _Edit) -> bool:
    if one.side == two.side:
        return False  # one transcription's edits are separate places by construction
    if one.b1 == one.b2 and two.b1 == two.b2:
        return one.b1 == two.b1
    if one.b1 == one.b2:
        return two.b1 <= one.b1 <= two.b2
    if two.b1 == two.b2:
        return one.b1 <= two.b1 <= one.b2
    return one.b1 < two.b2 and two.b1 < one.b2


def _difference(group: str, items: list[_Edit], words: list[str], line: list[tuple[str, int]],
                heard: list[list[str]]) -> Difference:
    b1, b2 = min(edit.b1 for edit in items), max(edit.b2 for edit in items)
    if b1 < b2:
        indexes = [line[k][1] for k in range(b1, b2)]
        at = (min(indexes), max(indexes) + 1)
    else:
        at = (line[b1][1],) * 2 if b1 < len(line) else (len(words),) * 2
    kinds = {edit.kind for edit in items}
    kind = "added" if kinds == {"added"} else "left out" if kinds == {"left out"} else "changed"
    sides = {edit.side for edit in items}

    def said(side: int) -> str | None:
        if side not in sides:
            return None
        indexes = sorted({n for edit in items if edit.side == side for n in edit.words})
        return _quoted(heard[side][n] for n in indexes)

    return Difference(
        kind=kind,
        script=_quoted(words[at[0] : at[1]]),
        at=at,
        heard=said(0),
        heard_alone=said(1),
        heard_in=BOTH if sides == {0, 1} else RECORDING if sides == {0} else ALONE,
        group=group,
        before=_quoted(words[at[1] : at[1] + 1]),
    )


def _quoted(words) -> str:
    return " ".join(word.strip(EDGE_PUNCTUATION) for word in words).strip()


# The spoken wording (spec 39).


@dataclass(frozen=True)
class Wording:
    """A kept take's line as the creator said it, where both transcriptions agree."""

    text: str  # the line with what they said in place of its words
    marked: str  # the same for the report: words added or said instead in **bold**, words left out ~~struck~~
    changes: list[dict]  # each change put in: "kind", "script" (the line's words), "said", "at" (as in `Difference`)


def spoken(text: str, differences: list[dict], *, before: str = "", after: str = "") -> Wording | None:
    """The line `text` as the creator said it, from a kept take's `differences` (as the Narration
    record keeps them, `Difference.as_record`) and the words that ran on from the take without a
    pause, `before` and `after` it; None when there is nothing to adopt. The line keeps its own
    punctuation and spellings (numbers, names) wherever it was said as written."""
    words = text.split()
    edits = [edit for edit in (_adoptable(d, words) for d in differences) if edit is not None]
    if before and not _restarts(_plain(before), words, opening=True):
        edits.append(("added", (0, 0), _plain(before)))
    if after and not _restarts(_plain(after), words, opening=False):
        edits.append(("added", (len(words), len(words)), _plain(after)))
    if not edits:
        return None
    edits.sort(key=lambda edit: edit[1])
    plain, marked = _rewritten(words, edits)
    changes = [{"kind": kind, "script": _quoted(words[a:b]), "said": " ".join(said), "at": [a, b]}
               for kind, (a, b), said in edits]
    return Wording(" ".join(plain), " ".join(marked), changes)


def _plain(text: str) -> list[str]:
    return [word.strip(EDGE_PUNCTUATION) for word in text.split() if word.strip(EDGE_PUNCTUATION)]


def _adoptable(difference: dict, words: list[str]) -> tuple[str, tuple[int, int], list[str]] | None:
    """A difference as an edit of the line's words (kind, where, the words said), when both
    transcriptions heard it the same way, it is neither a restart nor a sound-alike, and it can be
    put in whole words."""
    if difference["heard_in"] != BOTH or not _same_words(difference["heard"], difference["heard_alone"]):
        return None
    if difference["kind"] == "changed" and _sound_alike([t for t, _ in _tokens((difference["heard"] or "").split())],
                                                        [t for t, _ in _tokens(difference["script"].split())]):
        return None
    at = _whole_words(difference, words)
    if at is None:
        return None
    kind = difference["kind"] if at == tuple(difference["at"]) else "changed"
    said = _plain(difference["heard"] or "")
    if kind == "added":
        near = [token for k in (at[0] - 1, at[0]) if 0 <= k < len(words) for token, _ in _tokens([words[k]])]
        following = [token for token, _ in _tokens(words[at[0] : at[0] + 1])]
        if _restart([token for token, _ in _tokens(said)], near, following):
            return None
    return kind, at, said


def _whole_words(difference: dict, words: list[str]) -> tuple[int, int] | None:
    """The line's words a difference stands for, widened to the word beside it when the heard words
    also say that word: a number Whisper wrote in digits is one word read as several ("95" is
    "ninety five", so "ninety" heard as "95" adds only "five"). None when words were left out of a
    word read as several, which can't be put in as whole words."""
    a, b = difference["at"]
    if difference["kind"] == "left out":
        return None if any(len(_tokens([word])) > 1 for word in words[a:b]) else (a, b)
    heard = [token for token, _ in _tokens((difference["heard"] or "").split())]
    before = [token for token, _ in _tokens(words[a - 1 : a])] if a > 0 else []
    if before and len(heard) > len(before) and heard[: len(before)] == before:
        a -= 1
    after = [token for token, _ in _tokens(words[b : b + 1])]
    if after and len(heard) > len(after) and heard[-len(after) :] == after:
        b += 1
    return a, b


def _restarts(said: list[str], words: list[str], *, opening: bool) -> bool:
    """Whether words that ran on into the line (`opening`) or out of it repeat or start its edge word."""
    tokens = [token for token, _ in _tokens(words)]
    if not tokens:
        return False
    heard = [token for token, _ in _tokens(said)]
    edge = tokens[0] if opening else tokens[-1]
    return _restart(heard[-1:] if opening else heard[:1], [edge], [edge] if opening else [])


def _restart(heard: list[str], near: list[str], following: list[str]) -> bool:
    """Heard tokens that repeat a token beside them, or begin the token after them: a half-word."""
    return any(token in near or any(len(token) >= HALF_WORD_LETTERS and other.startswith(token) and other != token
                                    for other in following)
               for token in heard)


def _rewritten(words: list[str], edits: list[tuple[str, tuple[int, int], list[str]]]) -> tuple[list[str], list[str]]:
    """The line's words with the edits put in, plain and marked. Each edit keeps the punctuation
    around the words it replaces; words added at the end go before its closing punctuation."""
    plain: list[str] = []
    marked: list[str] = []
    k = 0
    for kind, (a, b), said in edits:
        plain += words[k:a]
        marked += words[k:a]
        old = words[a:b]
        lead = old[0][: len(old[0]) - len(old[0].lstrip(EDGE_PUNCTUATION))] if old else ""
        trail = old[-1][len(old[-1].rstrip(EDGE_PUNCTUATION)) :] if old else ""
        if not old and a == len(words) and plain:  # added at the end: before the line's closing punctuation
            core = plain[-1].rstrip(EDGE_PUNCTUATION)
            trail = plain[-1][len(core) :]
            plain[-1] = core
            marked[-1] = marked[-1][: len(marked[-1]) - len(trail)] if trail else marked[-1]
        struck = f"~~{_quoted(old)}~~" if old else ""
        if said:
            plain += [lead + said[0], *said[1:]]
            plain[-1] += trail
            marked += [part for part in (lead + struck, f"**{' '.join(said)}**{trail}") if part]
        else:  # left out: its closing punctuation stays on the word before
            if trail and plain and plain[-1] == plain[-1].rstrip(EDGE_PUNCTUATION):
                plain[-1] += trail
            marked.append(f"{lead}{struck}{trail}")
        k = b
    plain += words[k:]
    marked += words[k:]
    if words and words[0][:1].isupper() and plain:
        plain[0] = _capitalized(plain[0])
        first = next(n for n, word in enumerate(marked) if not word.lstrip(EDGE_PUNCTUATION).startswith("~~"))
        marked[first] = _capitalized(marked[first])
    return plain, marked


def _capitalized(word: str) -> str:
    """The first letter in upper case, past any punctuation or marks before it."""
    for n, char in enumerate(word):
        if char.isalpha():
            return word[:n] + char.upper() + word[n + 1 :]
    return word
