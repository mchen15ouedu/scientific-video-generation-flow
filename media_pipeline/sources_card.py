"""The Sources card (spec 40): the held card every Master ends on, listing every Source in its
Research Brief, and the lighter card that ends each Short.

- Short form. Each Source shows as "First author et al. (year). Title. Journal or agency.",
  read from its citation (`short_form`), numbered and in Source ID order.
- Layout. The card is laid out here in pixels for each canvas, as `layout` does for graphics:
  text wrapped to its box by an average character width (`CHAR_WIDTH`, on the wide side), at the
  largest size from `ENTRY_SIZE` down to `MIN_SIZE` at which the Sources take the fewest pages.
  Two columns at 16:9, one at 9:16, kept clear of what a phone draws over a Short. A Source
  longer than `MAX_LINES` lines has its title shortened, never overflowing. Sizes are fractions
  of the canvas's short side, so a 16:9 and a 9:16 card read the same on a phone.
- Pages. Sources that don't fit one page at `MIN_SIZE` go on more pages, each held the brand's
  `hold_seconds`. The last page is the Master's last frame, so a viewer who pauses at the end
  sees Sources. The 9:16 layout check of the Master shares out the 16:9 card's time.
- Check. `problems` lists any text below `MIN_SIZE`, wider than its box, or below the card's
  area; a card with any is refused before anything is rendered.
- Shorts. A Short's card lists only the Sources its own lines cite (its Hook and Segments) when
  they fit one 9:16 page, else one line: `SEE_FULL_VIDEO`.

The Remotion component that draws it is remotion/src/SourcesCard.tsx.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from media_pipeline.errors import PipelineError
from media_pipeline.files import read_record
from media_pipeline.layout import LANDSCAPE, LAYOUTS, PORTRAIT, Box
from media_pipeline.paths import Paths

TITLE = "Sources"
NOTE = "Full citations and links in the description."
SEE_FULL_VIDEO = "Sources: see the full video"
ELLIPSIS = "…"

CHAR_WIDTH = 0.56  # a character's average width, in font sizes (on the wide side, so a line fits)
LINE_HEIGHT = 1.25  # lines of a Source, in font sizes
TITLE_SIZE = 0.06  # the card's title, as a fraction of the canvas's short side
NOTE_SIZE = 0.026  # the line under it
ENTRY_SIZE = 0.03  # a Source's text at its largest
MIN_SIZE = 0.02  # ... and at its smallest: 21.6 px on a 1080-px side, about a graphic's credit line
SHRINK = 0.95  # each step down from ENTRY_SIZE towards MIN_SIZE
MAX_LINES = 3  # lines a Source may take; past them its title is shortened
GAP = 0.6  # space between two Sources, in font sizes
LABEL = CHAR_WIDTH * 3.6  # the number's column ("15. "), in font sizes

CANVASES = {layout.orientation: layout for layout in (LANDSCAPE, PORTRAIT)}  # a card's canvases, by its keys
COMPOSITIONS = {LANDSCAPE.name: "SourcesCard", PORTRAIT.name: "SourcesCardVertical"}  # remotion/src/Root.tsx


@dataclass(frozen=True)
class Area:
    """Where a card's parts go on one canvas, as fractions of it."""

    title_y: float  # the title's top
    body: Box  # where the Sources go
    columns: int
    gutter: float  # between columns, as a fraction of the width


AREAS = {
    LANDSCAPE.name: Area(title_y=0.07, body=Box(0.06, 0.23, 0.88, 0.71), columns=2, gutter=0.04),
    # clear of the platform header (top 10%), the buttons (right 14%) and the bottom 20%
    PORTRAIT.name: Area(title_y=0.11, body=Box(0.08, 0.21, 0.76, 0.57), columns=1, gutter=0.0),
}


@dataclass(frozen=True)
class ShortForm:
    """A Source as the card shows it."""

    id: str
    authors: str
    year: str
    title: str
    venue: str

    def text(self) -> str:
        parts = []
        if self.authors:
            parts.append(f"{self.authors} ({self.year})." if self.year else _sentence(self.authors))
        elif self.year:
            parts.append(f"({self.year}).")
        if self.title:
            parts.append(_sentence(self.title))
        if self.venue:
            parts.append(_sentence(self.venue))
        return " ".join(parts)


# Reading a citation.

_YEAR = re.compile(r"^(?P<authors>.+?)\s*\((?P<year>\d{4}[a-z]?|n\.d\.)\)\.?\s*(?P<rest>.*)$")
_END = re.compile(r"(?<!\b[A-Z])(?<=[.?!])\s+")  # the end of a sentence, not after an initial ("U.S.", "R. E.")
_PERSON = re.compile(r"^(?P<surname>[^,&]+?),\s*(?:[A-Z][a-z]?\.[\s-]*)+")  # "Gornitz, V." or "Kopp, R. E."
_MORE = re.compile(r"(?:\bet al\.|&|\band\b|\.,\s*[^\s,]+,\s*[A-Z]\.)")  # a second author


def short_form(source: dict) -> ShortForm:
    """A Source's short form, read from its citation ("Authors (Year). Title. Venue, volume, pages."):
    the first author's surname with "et al." when there are more, the year, the title, and the
    journal or agency without its volume and pages. A citation that doesn't read that way keeps
    its words as the title."""
    citation = " ".join(str(source.get("citation", "")).split())
    found = _YEAR.match(citation)
    if found:
        authors, year, rest = found["authors"].strip().rstrip(","), found["year"], found["rest"]
    else:  # no year: "Agency. Title, details."
        head = _END.split(citation, maxsplit=1)
        authors, year, rest = (head[0].rstrip("."), "", head[1]) if len(head) == 2 else ("", "", citation)
    title, venue = (_END.split(rest, maxsplit=1) + [""])[:2]
    venue = re.sub(r",\s*\d.*$", "", venue.strip()).rstrip(".")
    return ShortForm(id=source["id"], authors=_first_author(authors), year=year, title=title.strip().rstrip("."),
                     venue=venue)


def _first_author(authors: str) -> str:
    person = _PERSON.match(authors)
    if not person:
        return authors  # an agency or group: its name as written
    rest = authors[person.end():]
    return f"{person['surname'].strip()} et al." if _MORE.search(authors) or rest.strip(" ,") else person["surname"].strip()


def _sentence(text: str) -> str:
    return text if text.endswith((".", "?", "!", ELLIPSIS)) else text + "."


# The cards.


def brief_sources(paths: Paths, code: str) -> list[dict]:
    """The Sources of a Production's Research Brief, in Source ID order."""
    brief = read_record(paths.research_brief(code), f"{code}'s Research Brief")
    return sorted(brief["sources"], key=lambda source: _number(source["id"]))


def master_card(sources: list[dict], *, style: dict, hold_seconds: float) -> dict:
    """The Master's card: every Source, in 16:9 (the Master) and 9:16 (its layout check), each page
    held `hold_seconds`. Refused if any text would be too small or overflow."""
    forms = [short_form(source) for source in sources]
    landscape = _fit(forms, LANDSCAPE.name)
    seconds = round(hold_seconds * len(landscape), 3)
    portrait = _fit(forms, PORTRAIT.name)
    card = {
        "seconds": seconds,
        "sources": [form.id for form in forms],
        "style": style,
        "landscape": _canvas(landscape, LANDSCAPE.name, seconds, note=NOTE),
        "portrait": _canvas(portrait, PORTRAIT.name, seconds, note=NOTE),
    }
    _refuse_problems(card)
    return card


def short_card(sources: list[dict], cited: list[str], *, style: dict, hold_seconds: float) -> dict:
    """A Short's card, natively in 9:16: the Sources its lines cite, when they fit one page; else
    the single line `SEE_FULL_VIDEO`."""
    by_id = {source["id"]: source for source in sources}
    forms = [short_form(by_id[cited_id]) for cited_id in sorted(set(cited) & set(by_id), key=_number)]
    pages = _fit(forms, PORTRAIT.name) if forms else []
    seconds = round(hold_seconds, 3)
    if len(pages) == 1:
        card = {"seconds": seconds, "sources": [form.id for form in forms], "style": style, "fallback": False,
                "portrait": _canvas(pages, PORTRAIT.name, seconds, note=None)}
    else:
        card = {"seconds": seconds, "sources": [], "style": style, "fallback": True,
                "portrait": _one_line(PORTRAIT.name, seconds)}
    _refuse_problems(card)
    return card


def cited_by(script: dict, short: dict) -> list[str]:
    """The Source and News Peg IDs the lines of a Short cite: its Hook's and its Segments'."""
    lines = [short["hook"]] + [line for segment in script["segments"] if segment["id"] in short["segments"]
                               for line in segment["lines"]]
    return [cite for line in lines for cite in line.get("sources", [])]


def stills(card: dict, fps: int, out_dir) -> list[dict]:
    """The still jobs (`remotion.render_stills`) of a card: one per page in each layout, each the
    page's last frame."""
    jobs = []
    for key, canvas in CANVASES.items():
        if key not in card:
            continue
        for n, page in enumerate(card[key]["pages"], 1):
            jobs.append({"composition": COMPOSITIONS[canvas.name], "layout": canvas.name,
                         "out": str(out_dir / f"{canvas.slug}.{n}.png"),
                         "frame": max(0, round(page["end"] * fps) - 1),
                         "props": {"card": {**card, "start": 0.0, "end": card["seconds"]}, "seconds": card["seconds"]}})
    return jobs


# Layout.


def problems(layout: dict) -> list[str]:
    """What is wrong with one canvas of a card: text below the smallest size, wider than its box,
    or reaching past the card's area or the canvas."""
    width, height = layout["width"], layout["height"]
    smallest = MIN_SIZE * min(width, height)
    body = layout["area"]
    found = []
    blocks = [("the title", layout["title"], False)]
    if layout.get("note"):
        blocks.append(("the note", layout["note"], False))
    for n, page in enumerate(layout["pages"], 1):
        for entry in page["entries"]:
            blocks += [(f"page {n}, {entry['source']}", entry["text"], True),
                       (f"page {n}, {entry['source']}'s number", entry["label"], True)]
    for where, block, in_body in blocks:
        if in_body and block["size"] < smallest - 0.05:
            found.append(f"{where}: text {block['size']:.1f} px, below the smallest {smallest:.1f} px.")
        widest = max((_width(line, block["size"]) for line in block["lines"]), default=0.0)
        if widest > block["w"] + 0.5:
            found.append(f"{where}: a line {widest:.0f} px wide in a box {block['w']:.0f} px wide.")
        bottom = block["y"] + len(block["lines"]) * block["size"] * block["line_height"]
        left = block["x"] - (block["w"] / 2 if block["align"] == "center" else 0)
        if in_body and bottom > body["y"] + body["h"] + 0.5:
            found.append(f"{where}: reaches {bottom:.0f} px down, past the card's area ({body['y'] + body['h']:.0f} px).")
        if left < -0.5 or left + block["w"] > width + 0.5 or bottom > height + 0.5:
            found.append(f"{where}: reaches past the {width}x{height} canvas.")
    return found


def _refuse_problems(card: dict) -> None:
    found = [f"{canvas.name}: {problem}" for key, canvas in CANVASES.items() if key in card
             for problem in problems(card[key])]
    if found:
        raise PipelineError("The Sources card can't be laid out legibly. Nothing written.\n- " + "\n- ".join(found))


def _fit(forms: list[ShortForm], layout_name: str) -> list[list[tuple[ShortForm, list[str], float]]]:
    """The Sources on as few pages as they take at `MIN_SIZE`, at the largest size that keeps
    that many pages: each page a list of (Source, its lines, the size in px)."""
    canvas = LAYOUTS[layout_name]
    unit = min(canvas.width, canvas.height)
    sizes = []
    size = ENTRY_SIZE
    while size > MIN_SIZE:
        sizes.append(round(size * unit, 1))
        size *= SHRINK
    sizes.append(round(MIN_SIZE * unit, 1))
    laid = {px: _paginate(forms, layout_name, px) for px in sizes}
    fewest = min(len(pages) for pages in laid.values())
    chosen = next(px for px in sizes if len(laid[px]) == fewest)
    return [[(form, lines, chosen) for form, lines in page] for page in laid[chosen]]


def _paginate(forms: list[ShortForm], layout_name: str, size: float) -> list[list[tuple[ShortForm, list[str]]]]:
    """The Sources at `size` px, page by page, filling each page's columns in turn."""
    area, canvas = AREAS[layout_name], LAYOUTS[layout_name]
    column = _column_width(area, canvas.width)
    chars = _chars(column - LABEL * size, size)
    capacity = area.body.h * canvas.height
    entries = [(form, _entry_lines(form, chars)) for form in forms]
    pages: list[list] = []
    page: list = []
    for entry in entries:
        if _fits(page + [entry], area.columns, capacity, size):
            page.append(entry)
        else:
            if page:
                pages.append(page)
            page = [entry]
    if page or not pages:
        pages.append(page)
    return pages


def _fits(entries: list, columns: int, capacity: float, size: float) -> bool:
    return _columns(entries, columns, capacity, size) is not None


def _columns(entries: list, columns: int, capacity: float, size: float) -> list[list] | None:
    """The entries split into at most `columns` columns in order, as evenly tall as they go, each
    no taller than `capacity`; None if they don't fit."""
    if columns == 1:
        return [entries] if _height(entries, size) <= capacity else None
    best = None
    for k in range(len(entries) + 1):
        left, right = entries[:k], entries[k:]
        tallest = max(_height(left, size), _height(right, size))
        if tallest <= capacity and (best is None or tallest < best[0]):
            best = (tallest, [left, right] if right else [left])
    return best[1] if best else None


def _height(entries: list, size: float) -> float:
    if not entries:
        return 0.0
    lines = sum(len(lines) for _, lines in entries)
    return lines * size * LINE_HEIGHT + (len(entries) - 1) * GAP * size


def _entry_lines(form: ShortForm, chars: int) -> list[str]:
    """A Source's lines, `chars` characters wide at most: its title shortened word by word if the
    whole takes more than `MAX_LINES`, and the whole cut short as a last resort."""
    lines = _wrap(form.text(), chars)
    if len(lines) <= MAX_LINES:
        return lines
    words = form.title.split()
    while len(words) > 1:
        words.pop()
        lines = _wrap(replace(form, title=" ".join(words).rstrip(",;:") + ELLIPSIS).text(), chars)
        if len(lines) <= MAX_LINES:
            return lines
    lines = _wrap(form.text(), chars)[:MAX_LINES]
    lines[-1] = lines[-1][: max(1, chars - 1)].rstrip() + ELLIPSIS
    return lines


def _wrap(text: str, chars: int) -> list[str]:
    """`text` in lines of at most `chars` characters, broken at spaces; a word longer than a line
    is broken inside."""
    lines: list[str] = []
    for word in text.split():
        while len(word) > chars:
            room = chars - len(lines[-1]) - 1 if lines and len(lines[-1]) + 1 < chars else 0
            if room > 0:
                lines[-1] += " " + word[:room]
                word = word[room:]
            else:
                lines.append(word[:chars])
                word = word[chars:]
        if not word:
            continue
        if lines and len(lines[-1]) + 1 + len(word) <= chars:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines or [""]


def _canvas(pages: list, layout_name: str, seconds: float, *, note: str | None) -> dict:
    """One canvas of a card: its title, the note under it, and its pages sharing `seconds`."""
    area, canvas = AREAS[layout_name], LAYOUTS[layout_name]
    width, height = canvas.size
    unit = min(width, height)
    body = area.body.px(width, height)
    left = body["x"]
    title_size = TITLE_SIZE * unit
    title = _text([TITLE], x=left, y=area.title_y * height, w=body["w"], size=title_size, font="title", role="text")
    note_text = None
    if note:
        note_size = NOTE_SIZE * unit
        note_text = _text(_wrap(note, _chars(body["w"], note_size)), x=left,
                          y=title["y"] + title_size * 1.2 + 0.3 * note_size, w=body["w"], size=note_size,
                          font="body", role="muted")
    column = _column_width(area, width)
    each = seconds / max(1, len(pages))
    laid_pages = []
    for n, page in enumerate(pages):
        entries = []
        if page:
            size = page[0][2]
            split = _columns([(form, lines) for form, lines, _ in page], area.columns, body["h"], size) or [
                [(form, lines) for form, lines, _ in page]]
            for c, in_column in enumerate(split):
                x = left + c * (column + area.gutter * width)
                y = body["y"]
                for form, lines in in_column:
                    label = _text([f"{_number(form.id)}."], x=x, y=y, w=LABEL * size, size=size, font="body",
                                  role="accent")
                    text = _text(lines, x=x + LABEL * size, y=y, w=column - LABEL * size, size=size, font="body",
                                 role="text")
                    entries.append({"source": form.id, "label": label, "text": text})
                    y += len(lines) * size * LINE_HEIGHT + GAP * size
            entries.sort(key=lambda entry: _number(entry["source"]))
        laid_pages.append({"start": round(n * each, 3), "end": round(seconds if n == len(pages) - 1 else (n + 1) * each, 3),
                           "entries": entries})
    return {"width": width, "height": height, "area": body, "title": title, "note": note_text, "pages": laid_pages}


def _one_line(layout_name: str, seconds: float) -> dict:
    """A card of one line, centred: `SEE_FULL_VIDEO`."""
    area, canvas = AREAS[layout_name], LAYOUTS[layout_name]
    width, height = canvas.size
    body = area.body.px(width, height)
    size = TITLE_SIZE * 0.8 * min(width, height)
    lines = _wrap(SEE_FULL_VIDEO, _chars(body["w"], size))
    tall = len(lines) * size * LINE_HEIGHT
    title = _text(lines, x=body["x"] + body["w"] / 2, y=body["y"] + (body["h"] - tall) / 2, w=body["w"], size=size,
                  font="title", role="text", align="center")
    return {"width": width, "height": height, "area": body, "title": title, "note": None,
            "pages": [{"start": 0.0, "end": seconds, "entries": []}]}


def _text(lines: list[str], *, x: float, y: float, w: float, size: float, font: str, role: str,
          align: str = "left") -> dict:
    return {"lines": lines, "x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "size": round(size, 1),
            "line_height": LINE_HEIGHT, "font": font, "role": role, "align": align}


def _column_width(area: Area, width: int) -> float:
    return (area.body.w * width - (area.columns - 1) * area.gutter * width) / area.columns


def _chars(width: float, size: float) -> int:
    return max(1, int(width // (size * CHAR_WIDTH)))


def _width(line: str, size: float) -> float:
    return len(line) * size * CHAR_WIDTH


def _number(source_id: str) -> int:
    digits = re.sub(r"\D", "", source_id)
    return int(digits) if digits else 0
