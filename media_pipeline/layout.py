"""Where a graphic's parts go on each canvas, in pixels: the 16:9 Master and the 9:16 layout
Shorts use (ADR 0002), each laid out natively, never cropped.

The 9:16 frames keep clear of what a phone puts over a Short (the brand's caption
`keep_clear` boxes: the platform header, the right-hand buttons, the bottom 20%) and of
the burned-in captions' band around 66% down, so text and data never sit under them.

Text is fitted by an average character width per font (as the title cards do), wrapping
on spaces and shrinking to fit its box. A graphic's text says which brand font (`title`
or `label`) and colour role (`text`, `muted`, `accent`, `highlight`) it uses; the brand's
values are applied at render time, so a later brand choice still applies.
"""

from __future__ import annotations

from dataclasses import dataclass

CHAR_WIDTH = {"title": 0.56, "label": 0.62}  # average glyph width, as a fraction of the font size
LINE_HEIGHT = 1.2
MIN_SHRINK = 0.6  # text shrinks to at most this fraction of its size before it may take more lines


@dataclass(frozen=True)
class Box:
    """A box as fractions of the canvas."""

    x: float
    y: float
    w: float
    h: float

    def px(self, width: int, height: int) -> dict:
        return {"x": round(self.x * width, 1), "y": round(self.y * height, 1),
                "w": round(self.w * width, 1), "h": round(self.h * height, 1)}


@dataclass(frozen=True)
class Frame:
    """One layout of a graphic: boxes as fractions of the canvas, text sizes as fractions of its height."""

    title: Box
    title_size: float
    title_lines: int
    unit_y: float  # the unit label's top, just above the plot
    body: Box  # the plot area of a chart, or the map's frame
    tick_size: float
    label_size: float  # map labels, highlight labels
    credit: Box
    credit_size: float
    credit_lines: int


@dataclass(frozen=True)
class Layout:
    """One of the two native layouts (ADR 0002). `name` ("16:9", "9:16") is how records, assets
    and the CLI name it; everything else that differs by layout is here."""

    name: str
    width: int
    height: int
    orientation: str  # how a Remotion timeline names the layout (remotion/src/timeline.ts)
    composition: str  # the Remotion composition a Master renders in (remotion/src/Root.tsx)
    still_composition: str  # the Remotion composition a graphic's still renders in
    max_x_ticks: int  # labelled ticks a chart's time axis has room for
    frame: Frame  # where a graphic's parts go
    map_body: Box  # a map's frame, in place of the chart's plot area

    @property
    def size(self) -> tuple[int, int]:
        return self.width, self.height

    @property
    def slug(self) -> str:
        """The name as it goes in file and folder names: "16x9"."""
        return self.name.replace(":", "x")


LANDSCAPE = Layout(
    "16:9", 1920, 1080, orientation="landscape", composition="Master", still_composition="Graphic", max_x_ticks=11,
    frame=Frame(
        title=Box(0.07, 0.075, 0.86, 0.11), title_size=0.052, title_lines=2, unit_y=0.205,
        body=Box(0.13, 0.26, 0.80, 0.54), tick_size=0.024, label_size=0.026,
        credit=Box(0.07, 0.885, 0.86, 0.085), credit_size=0.019, credit_lines=3,
    ),
    map_body=Box(0.07, 0.21, 0.86, 0.64),
)
PORTRAIT = Layout(
    "9:16", 1080, 1920, orientation="portrait", composition="MasterVertical", still_composition="GraphicVertical",
    max_x_ticks=6,
    frame=Frame(  # clear of the platform header (top 10%), buttons (right 14%), captions (60-72%), bottom 20%
        title=Box(0.08, 0.11, 0.78, 0.09), title_size=0.030, title_lines=3, unit_y=0.215,
        body=Box(0.19, 0.25, 0.62, 0.30), tick_size=0.0135, label_size=0.0145,  # a tick label at the right edge stays clear
        credit=Box(0.08, 0.735, 0.76, 0.06), credit_size=0.0115, credit_lines=4,
    ),
    map_body=Box(0.08, 0.215, 0.76, 0.365),
)
LAYOUTS = {layout.name: layout for layout in (LANDSCAPE, PORTRAIT)}  # by name, 16:9 first


def text(words: str, *, x: float, y: float, w: float, size: float, font: str, role: str, align: str = "left",
         max_lines: int = 1) -> dict:
    """A block of text at (x, y) (its top; x is its left, centre or right edge by `align`),
    wrapped to `w` pixels and shrunk until it takes at most `max_lines` lines. Text that still
    needs more lines at the smallest size keeps every word and takes them: a Source is never cut."""
    fitted = size
    lines = wrap(words, w, fitted, font)
    while len(lines) > max_lines and fitted > size * MIN_SHRINK:
        fitted *= 0.95
        lines = wrap(words, w, fitted, font)
    return {"lines": lines, "x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "size": round(fitted, 1),
            "line_height": LINE_HEIGHT, "font": font, "role": role, "align": align}


def wrap(words: str, width: float, size: float, font: str) -> list[str]:
    per_line = max(1, int(width // (size * CHAR_WIDTH[font])))
    lines: list[str] = []
    for word in words.split():
        if lines and len(lines[-1]) + 1 + len(word) <= per_line:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines or [""]


def text_width(words: str, size: float, font: str) -> float:
    return len(words) * size * CHAR_WIDTH[font]


def heading(frame: Frame, title: str, width: int, height: int) -> dict:
    box = frame.title.px(width, height)
    return text(title, x=box["x"], y=box["y"], w=box["w"], size=frame.title_size * height, font="title", role="text",
                max_lines=frame.title_lines)


def credit(frame: Frame, words: str, width: int, height: int) -> dict:
    box = frame.credit.px(width, height)
    return text(words, x=box["x"], y=box["y"], w=box["w"], size=frame.credit_size * height, font="label",
                role="muted", max_lines=frame.credit_lines)
