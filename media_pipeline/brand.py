"""The channel brand (brand/brand.json, schema brand/brand.schema.json), as renders read it.

The style is resolved the way the schema says: while `chosen.style` is empty the plain
`fallback_style` is used and no channel name is shown; otherwise `styles[chosen.style]`,
and a missing key is an error, never a silent fallback. Colour roles ("accent") are
resolved to hex here, so the Remotion project gets plain values.
"""

from __future__ import annotations

import json
from pathlib import Path

from media_pipeline.errors import PipelineError

SCHEMA_VERSION = 1
CHOSEN_FIELDS = ("name", "handle", "style", "chosen_on")


def title_card(path: Path) -> dict:
    """The resolved title-card style for the chosen brand, or the plain fallback."""
    brand = _load(path)
    chosen = brand["chosen"]
    filled = [field for field in CHOSEN_FIELDS if str(chosen.get(field, "")).strip()]
    if filled and len(filled) != len(CHOSEN_FIELDS):
        missing = ", ".join(field for field in CHOSEN_FIELDS if field not in filled)
        raise PipelineError(f"{path}: 'chosen' is half filled in (missing {missing}); fill every field or none.")
    if not filled:
        style = brand["fallback_style"]
    else:
        key = chosen["style"]
        if key not in brand["styles"]:
            raise PipelineError(f"{path}: the chosen style {key!r} is not one of {', '.join(brand['styles'])}.")
        style = brand["styles"][key]
    card, motif, fonts = style["title_card"], style["motif"], style["fonts"]

    def colour(value: str) -> str:
        if value.startswith("#"):
            return value
        if value not in style["colours"]:
            raise PipelineError(f"{path}: style {style['label']!r} has no colour {value!r}.")
        return style["colours"][value]

    def font(role: str) -> dict:
        found = fonts[role]
        return {key: found[key] for key in ("family", "weight", "case", "line_height", "fallback")}

    return {
        "style": style["label"],
        "background": colour(card["background"]),
        "title_colour": colour(card["title_colour"]),
        "label_colour": colour(card["label_colour"]),
        "title_font": font(card["title_font"]),
        "label_font": font(card["label_font"]),
        "rule": motif["rule"] if card["show_rule"] else "none",
        "rule_colour": colour(motif["rule_colour"]),
        "texture": motif["texture"] if card["show_texture"] else "none",
        "texture_colour": colour(motif["texture_colour"]),
        "landscape": card["landscape"],
        "portrait": card["portrait"],
    }


def graphic_style(path: Path) -> dict:
    """The colours and fonts chart and map Shots are drawn in, resolved like `title_card`: the
    chosen style's palette, or the plain fallback's until the creator chooses."""
    card = title_card(path)
    colours = _chosen_style(path)["colours"]
    return {
        "style": card["style"],
        "background": colours["background"],
        "surface": colours["surface"],
        "text": colours["text"],
        "muted": colours["text_muted"],
        "accent": colours["accent"],
        "highlight": colours["highlight"],
        "title_font": card["title_font"],
        "label_font": card["label_font"],
    }


def captions(path: Path) -> dict:
    """The resolved burned-in caption style of the chosen brand, or the plain fallback, for Shorts
    (laid out on the 9:16 frame; sizes are fractions of its height, widths of its width)."""
    style = _chosen_style(path)
    found, colours = style["captions"], style["colours"]

    def colour(value: str) -> str:
        if value.startswith("#"):
            return value
        if value not in colours:
            raise PipelineError(f"{path}: style {style['label']!r} has no colour {value!r}.")
        return colours[value]

    font = style["fonts"][found["font"]]
    return {
        "font": {key: font[key] for key in ("family", "weight", "case", "line_height", "fallback")},
        "size": found["size"],
        "text_colour": colour(found["text_colour"]),
        "active_word_colour": colour(found["active_word_colour"]),
        "box_colour": colour(found["box_colour"]),
        "box_opacity": found["box_opacity"],
        "center_y": found["center_y"],
        "max_width": found["max_width"],
        "max_lines": found["max_lines"],
        "keep_clear": found["keep_clear"],
    }


def sources_card(path: Path) -> dict:
    """The Sources card a Master and each Short end on (spec 40): its colours and fonts, resolved
    like `title_card` (the chosen style's, or the plain fallback's), and how long it holds (the
    brand's `sources_card` settings, in seconds: each page of the Master's card, and a Short's)."""
    brand = _load(path)
    style = _chosen_style(path)
    colours, fonts = style["colours"], style["fonts"]
    settings = brand.get("sources_card")
    if not isinstance(settings, dict):
        raise PipelineError(f"{path} has no 'sources_card' settings (hold_seconds, short_hold_seconds). "
                            "Add them as brand/brand.json has them. Nothing written.")
    held = {}
    for key, (low, high) in SOURCES_CARD_HOLDS.items():
        value = settings.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise PipelineError(f"{path}: sources_card.{key} is {value!r}; give a number of seconds from {low:g} to "
                                f"{high:g}. Nothing written.")
        held[key] = float(value)

    def font(role: str) -> dict:
        return {key: fonts[role][key] for key in ("family", "weight", "case", "line_height", "fallback")}

    return {
        "style": {
            "style": style["label"],
            "background": colours["background"],
            "text": colours["text"],
            "muted": colours["text_muted"],
            "accent": colours["accent"],
            "title_font": font("heading"),
            "body_font": font("body"),
        },
        **held,
    }


SOURCES_CARD_HOLDS = {  # seconds: the brand's allowed range for each hold
    "hold_seconds": (5, 20),  # each page of the Master's card; about 8 to 12 reads well
    "short_hold_seconds": (1, 10),  # a Short's card
}


def _chosen_style(path: Path) -> dict:
    """The style the brand file resolves to: `styles[chosen.style]`, or the fallback while nothing is chosen."""
    brand = _load(path)
    chosen = brand["chosen"]
    filled = [field for field in CHOSEN_FIELDS if str(chosen.get(field, "")).strip()]
    if filled and len(filled) != len(CHOSEN_FIELDS):
        missing = ", ".join(field for field in CHOSEN_FIELDS if field not in filled)
        raise PipelineError(f"{path}: 'chosen' is half filled in (missing {missing}); fill every field or none.")
    if not filled:
        return brand["fallback_style"]
    if chosen["style"] not in brand["styles"]:
        raise PipelineError(f"{path}: the chosen style {chosen['style']!r} is not one of {', '.join(brand['styles'])}.")
    return brand["styles"][chosen["style"]]


def _load(path: Path) -> dict:
    try:
        brand = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineError(f"Cannot read the brand file {path}: {error}") from error
    if brand.get("schema_version") != SCHEMA_VERSION:
        raise PipelineError(f"{path} has schema_version {brand.get('schema_version')!r}; renders read version 1.")
    return brand
