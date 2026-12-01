"""Burned-in captions: the words of the Timed Script as written, each timed by the
Narration's word timings, in pages a Short shows one at a time (remotion/src/Captions.tsx).

- Words. A line's caption words are its Timed Script text split at spaces, never
  Whisper's spelling of it. Each takes the time of the word heard for it, matched as
  `takes.py` matches lines (lower case, letters and digits). A word Whisper wrote its
  own way ("10-fold" for "tenfold") takes the time of what was heard in its place; a
  word not heard at all shares the gap between its neighbours.
- Pages. A page holds at most the brand's `max_lines` lines of at most `chars_per_line`
  characters (a longer word gets a line of its own), filled word by word, and never
  runs two sentences together. It shows from its first word until the next page
  starts, or `HOLD` after its last word if nothing follows that soon.
- Layout. `chars_per_line` estimates how many characters fit the caption box: the box
  is the brand's `max_width` wide, padding included, and a bold caption character is
  taken as `CHAR_WIDTH` of the font size wide, on the wide side, so a line fits.
"""

from __future__ import annotations

from difflib import SequenceMatcher

from media_pipeline.errors import PipelineError
from media_pipeline.takes import normalize

CHAR_WIDTH = 0.6  # a bold caption character's average width, in font sizes (an estimate on the wide side)
PADDING_X = 0.4  # the caption box's padding left and right, in font sizes
PADDING_Y = 0.15  # ... and above and below
HOLD = 0.5  # seconds a page stays after its last word when nothing follows sooner


def layout(style: dict, width: int, height: int) -> dict:
    """The brand's caption style as a Short of `width` x `height` reads it, with the box's padding
    and how many characters fit a line. A caption box that could reach into one of the brand's
    keep-clear zones, where the platforms draw over the video, is an error."""
    font = style["size"] * height
    text = style["max_width"] * width - 2 * PADDING_X * font
    tall = style["size"] * (style["max_lines"] * style["font"]["line_height"] + 2 * PADDING_Y)
    box = {"x": (1 - style["max_width"]) / 2, "y": style["center_y"] - tall / 2, "w": style["max_width"], "h": tall}
    for zone in style["keep_clear"]:
        if _overlap(box, zone["box"]):
            raise PipelineError(
                f"The brand's captions (centred at {style['center_y']:g} of the height, {style['max_width']:g} of the "
                f"width) would reach into a keep-clear zone: {zone['reason']}. Move them in the brand file. "
                "Nothing written."
            )
    return {**style, "padding_x": PADDING_X, "padding_y": PADDING_Y,
            "chars_per_line": max(1, int(text // (CHAR_WIDTH * font)))}


def _overlap(a: dict, b: dict) -> bool:
    return (a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"]
            and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"])


def pages(sentences: list[list[dict]], *, chars_per_line: int, max_lines: int) -> list[dict]:
    """The caption pages ({"start", "end", "lines": [[word, ...], ...]}) of timed sentences, each a
    list of words ({"text", "start", "end"}) in seconds into the Short."""
    found: list[list[list[dict]]] = []
    for words in sentences:
        lines: list[list[dict]] = []
        for word in words:
            if lines and len(" ".join(w["text"] for w in [*lines[-1], word])) <= chars_per_line:
                lines[-1].append(word)
                continue
            if len(lines) == max_lines:
                found.append(lines)
                lines = []
            lines.append([word])
        if lines:
            found.append(lines)
    timed = []
    for n, lines in enumerate(found):
        start, last = lines[0][0]["start"], lines[-1][-1]["end"]
        end = round(last + HOLD, 3)
        if n + 1 < len(found):
            end = min(end, max(last, found[n + 1][0][0]["start"]))
        timed.append({"start": start, "end": end, "lines": lines})
    return timed


def line_words(text: str, line: dict) -> list[dict]:
    """The words of a line's `text`, as written, each with its `start` and `end` in the clean
    Narration file, from the Narration's record of that line (`start`, `end`, `words`)."""
    written = _tokens(text)
    heard = line["words"]
    matcher = SequenceMatcher(None, [normalize(w) for w in written], [normalize(w["text"]) for w in heard],
                              autojunk=False)
    timed: list[dict] = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            timed += [{"text": written[i], "start": heard[j]["start"], "end": heard[j]["end"]}
                      for i, j in zip(range(i1, i2), range(j1, j2))]
        elif op in ("replace", "delete"):
            if j2 > j1:
                start, end = heard[j1]["start"], heard[j2 - 1]["end"]
            else:  # not heard: the gap between the words either side
                start = heard[j1 - 1]["end"] if j1 > 0 else line["start"]
                end = heard[j1]["start"] if j1 < len(heard) else line["end"]
            timed += _spread(written[i1:i2], start, max(start, end))
    return timed


def _tokens(text: str) -> list[str]:
    """The words of `text`, split at spaces; a mark with no letter or digit (a dash) goes with the word before it."""
    tokens: list[str] = []
    for token in text.split():
        if tokens and not normalize(token):
            tokens[-1] += " " + token
        else:
            tokens.append(token)
    return tokens


def _spread(words: list[str], start: float, end: float) -> list[dict]:
    """`words` one after another from `start` to `end`, each for a time in proportion to its letters."""
    weights = [max(1, len(normalize(word))) for word in words]
    total, t, timed = sum(weights), start, []
    for word, weight in zip(words, weights):
        step = (end - start) * weight / total
        timed.append({"text": word, "start": round(t, 3), "end": round(t + step, 3)})
        t += step
    return timed
