"""The Sources card (spec 40): the Master ends on a held card listing every Source in its Research
Brief, in short form; each Short ends on a lighter card with only the Sources its own lines cite.

The render stage is driven through the CLI with Remotion and ffmpeg faked at their doors
(tests/fake_render.py). The card's layout (two columns, a smallest size, pages) is checked at
its own seam, `sources_card`.
"""

import json
from pathlib import Path

import pytest
from master_samples import (
    REPO_BRAND,
    brand_file,
    drop_music,
    master_folder,
    master_record,
    master_section,
    narrated_p001,
    volume_at,
)
from samples import doc_of, sections

from media_pipeline import sources_card
from media_pipeline.sources_card import SEE_FULL_VIDEO

SAMPLE_SHORT_FORMS = [
    "Ruiz et al. (2020). Meander migration rates in alluvial rivers. Earth Surface Dynamics.",
    "Okafor (2019). Bank erosion and meander cutoff. Water Resources Research.",
    "Ielpi et al. (2020). A tenfold slowdown in river meander migration driven by plant life. Nature Geoscience.",
    "U.S. Geological Survey (2019). How rivers bend. Fact Sheet 2019-3001.",
    "U.S. Geological Survey (2021). Mississippi River channel positions, 1930-2020.",
]


@pytest.fixture
def narrated(workspace, openalex, narration_tools, render_tools):
    narration = narrated_p001(workspace, openalex, narration_tools)
    drop_music(workspace)
    return narration


def entry_texts(layout: dict) -> list[str]:
    """Each Source's short form as a card page shows it, its wrapped lines joined again."""
    return [" ".join(entry["text"]["lines"]) for page in layout["pages"] for entry in page["entries"]]


# The Master's card.


def test_the_master_ends_on_a_card_listing_every_source_in_short_form_in_source_id_order(
    workspace, narrated, render_tools
):
    workspace.run("render", "master", "P001").json()

    timeline = render_tools.timeline
    card = timeline["sources_card"]
    assert card["sources"] == ["S1", "S2", "S3", "S4", "S5"]
    assert entry_texts(card["landscape"]) == SAMPLE_SHORT_FORMS
    assert [" ".join(page["entries"][0]["label"]["lines"]) for page in card["landscape"]["pages"]] == ["1."]
    last_segment = timeline["segments"][-1]
    assert card["start"] == pytest.approx(last_segment["end"])  # after the last Segment
    assert card["end"] == pytest.approx(timeline["seconds"])  # and the last frame of the Master


def test_the_card_holds_the_brands_hold_seconds_with_the_music_fading_under_it_and_no_voice(
    workspace, narrated, render_tools
):
    workspace.run("render", "master", "P001").json()

    timeline = render_tools.timeline
    card = timeline["sources_card"]
    assert card["end"] - card["start"] == pytest.approx(10.0)  # brand/brand.json: hold_seconds 10
    voice_ends = [s["narration"]["start"] + s["narration"]["seconds"] for s in timeline["segments"]]
    assert max(voice_ends) == pytest.approx(card["start"])  # the Narration has ended
    music = timeline["music"]
    levels = [volume_at(music, card["start"] + n) for n in range(1, 11)]  # each second of the card
    assert -18.0 < levels[0] <= -9.0  # up from under the voice
    assert all(later < earlier for earlier, later in zip(levels, levels[1:]))  # and fading out under the card
    assert levels[-1] <= music["silent_db"] and volume_at(music, card["end"]) <= music["silent_db"]


def test_the_hold_is_set_in_the_brand_settings(workspace, narrated, render_tools, monkeypatch):
    brand = json.loads(REPO_BRAND.read_text(encoding="utf-8"))
    brand["sources_card"]["hold_seconds"] = 12
    path = workspace.root / "brand.json"
    path.write_text(json.dumps(brand), encoding="utf-8")
    monkeypatch.setenv("MEDIA_PIPELINE_BRAND", str(path))

    out = workspace.run("render", "master", "P001").json()

    card = render_tools.timeline["sources_card"]
    assert card["end"] - card["start"] == pytest.approx(12.0) and card["end"] == pytest.approx(out["seconds"])


@pytest.mark.parametrize("hold", [2, 45, "ten"])
def test_a_hold_outside_the_brands_range_is_refused(workspace, narrated, render_tools, monkeypatch, hold):
    brand = json.loads(REPO_BRAND.read_text(encoding="utf-8"))
    brand["sources_card"]["hold_seconds"] = hold
    path = workspace.root / "brand.json"
    path.write_text(json.dumps(brand), encoding="utf-8")
    monkeypatch.setenv("MEDIA_PIPELINE_BRAND", str(path))

    result = workspace.run("render", "master", "P001")

    assert result.exit_code == 1 and "sources_card.hold_seconds" in result.err and "5 to 20" in result.err
    assert render_tools.renders == []


def test_the_card_says_what_it_is(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    card = render_tools.timeline["sources_card"]
    for layout in (card["landscape"], card["portrait"]):
        assert layout["title"]["lines"] == ["Sources"]
        assert " ".join(layout["note"]["lines"]) == "Full citations and links in the description."


def test_before_a_brand_is_chosen_the_card_uses_the_plain_style_then_the_chosen_one(
    workspace, narrated, render_tools, monkeypatch
):
    workspace.run("render", "master", "P001").json()
    plain = render_tools.timeline["sources_card"]["style"]
    monkeypatch.setenv("MEDIA_PIPELINE_BRAND", str(brand_file(workspace, "field-notes")))
    workspace.run("render", "master", "P001").json()
    chosen = render_tools.timeline["sources_card"]["style"]

    assert (plain["style"], plain["background"], plain["text"]) == ("Plain", "#111111", "#FFFFFF")
    assert (chosen["style"], chosen["background"], chosen["accent"]) == ("Field Notes", "#F3EEE3", "#1F67A8")
    assert chosen["title_font"]["family"] == "Fraunces" and chosen["body_font"]["family"] == "Source Sans 3"


def test_a_still_of_the_card_in_both_layouts_is_linked_in_the_production_doc(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    stills = render_tools.stills
    assert {still["composition"] for still in stills} == {"SourcesCard", "SourcesCardVertical"}
    card = render_tools.timeline["sources_card"]
    for still in stills:
        assert still["props"]["card"]["sources"] == card["sources"]
        assert still["frame"] == round(card["seconds"] * 30) - 1  # one page: the card's last frame
    recorded = master_record(workspace)["sources_card"]
    assert recorded["sources"] == ["S1", "S2", "S3", "S4", "S5"] and recorded["seconds"] == pytest.approx(10.0)
    assert recorded["pages"] == {"16:9": 1, "9:16": 1}
    section = master_section(workspace)
    assert "**Sources card.**" in section and "all 5 Sources" in section
    for layout, files in recorded["stills"].items():
        for still in files:
            assert (master_folder(workspace) / "sources-card").samefile(Path(still).parent)
            assert Path(still).is_file() and Path(still).as_uri() in section


def test_plan_says_what_the_card_lists_and_counts_it_in_the_masters_length(workspace, narrated, render_tools):
    plan = workspace.run("render", "plan", "P001").json()
    out = workspace.run("render", "master", "P001").json()

    assert plan["sources_card"] == {"sources": ["S1", "S2", "S3", "S4", "S5"], "seconds": 10.0,
                                    "pages": {"16:9": 1, "9:16": 1}}
    assert plan["seconds"] == pytest.approx(out["seconds"])


def test_a_9_16_layout_check_ends_on_the_card_too_but_renders_no_stills(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001", "--layout", "9:16").json()

    timeline = render_tools.timeline
    assert timeline["sources_card"]["end"] == pytest.approx(timeline["seconds"])
    assert render_tools.stills == []


# The layout: two columns at 16:9, one at 9:16, a smallest size, pages (`sources_card`).

PLAIN = {"style": "Plain", "background": "#111111", "text": "#FFFFFF", "muted": "#B3B3B3", "accent": "#FFFFFF",
         "title_font": {}, "body_font": {}}


def brief_sources(count: int, *, title_words: int = 12) -> list[dict]:
    """`count` Sources whose citations run about as long as a real Brief's (P001's: 90 to 190 characters)."""
    words = "sediment budget and channel migration in large alluvial rivers under changing flood regimes".split()
    return [{"id": f"S{n}", "citation": f"Author{n}, A., Second, B. & Third, C. ({2000 + n}). "
                                        f"{' '.join((words * 3)[n % 5:n % 5 + title_words]).capitalize()}. "
                                        f"Journal of River Science, {n}(2), 101-120."}
            for n in range(1, count + 1)]


def all_entries(layout: dict) -> list[dict]:
    return [entry for page in layout["pages"] for entry in page["entries"]]


def test_5_sources_fit_one_page_in_both_layouts(workspace):
    card = sources_card.master_card(brief_sources(5), style=PLAIN, hold_seconds=10)

    assert [len(card[name]["pages"]) for name in ("landscape", "portrait")] == [1, 1]
    assert card["seconds"] == 10
    assert [entry["source"] for entry in all_entries(card["landscape"])] == ["S1", "S2", "S3", "S4", "S5"]
    assert sources_card.problems(card["landscape"]) == [] and sources_card.problems(card["portrait"]) == []


def test_15_sources_fit_one_16_9_page_in_two_columns_at_a_readable_size_and_split_into_9_16_pages(workspace):
    card = sources_card.master_card(brief_sources(15), style=PLAIN, hold_seconds=10)

    landscape = card["landscape"]
    [page] = landscape["pages"]
    assert [entry["source"] for entry in page["entries"]] == [f"S{n}" for n in range(1, 16)]
    assert len({entry["text"]["x"] for entry in page["entries"]}) == 2  # two columns
    assert min(entry["text"]["size"] for entry in page["entries"]) >= 21.6  # 2% of the 1080-px side
    assert sources_card.problems(landscape) == []
    portrait = card["portrait"]
    assert len(portrait["pages"]) > 1
    assert [entry["source"] for entry in all_entries(portrait)] == [f"S{n}" for n in range(1, 16)]
    assert portrait["pages"][-1]["end"] == pytest.approx(card["seconds"])  # the last page is the last frame
    assert sources_card.problems(portrait) == []


def test_sources_that_dont_fit_one_page_split_into_pages_each_held_and_the_last_ending_the_card(workspace):
    card = sources_card.master_card(brief_sources(24, title_words=16), style=PLAIN, hold_seconds=9)

    pages = card["landscape"]["pages"]
    assert len(pages) == 2 and card["seconds"] == pytest.approx(18.0)
    assert [(page["start"], page["end"]) for page in pages] == [(0.0, 9.0), (9.0, 18.0)]
    assert [entry["source"] for entry in all_entries(card["landscape"])] == [f"S{n}" for n in range(1, 25)]
    assert sources_card.problems(card["landscape"]) == []


def test_a_very_long_citation_is_wrapped_and_shortened_never_overflowing(workspace):
    sources = brief_sources(5)
    sources[2]["citation"] = ("Okafor, K., Lindqvist, M., Abernathy-Watanabe, R. et al. (2021). " + "A remarkably "
                              "long title about meander migration, bank erosion and cutoff " * 6
                              + "in alluvial rivers. Journal of Extremely Long Journal Names in Fluvial "
                              "Geomorphology and Sediment Transport Studies, 12, 1-99.")
    sources[3]["citation"] = "Unbroken: " + "x" * 400

    card = sources_card.master_card(sources, style=PLAIN, hold_seconds=10)

    for layout in (card["landscape"], card["portrait"]):
        long, unbroken = all_entries(layout)[2]["text"], all_entries(layout)[3]["text"]
        assert len(long["lines"]) <= sources_card.MAX_LINES and len(unbroken["lines"]) <= sources_card.MAX_LINES
        assert " ".join(long["lines"]).startswith("Okafor et al. (2021). A remarkably long title")
        assert "\u2026" in " ".join(long["lines"])  # shortened
        assert unbroken["lines"][-1].endswith("\u2026")
        assert sources_card.problems(layout) == []  # no line wider than its box, none below the smallest size


def test_the_layout_check_refuses_text_below_the_smallest_size_or_overflowing(workspace):
    card = sources_card.master_card(brief_sources(5), style=PLAIN, hold_seconds=10)
    layout = card["landscape"]
    first, second = all_entries(layout)[:2]
    first["text"]["size"] = 18.0
    second["text"]["lines"][0] = second["text"]["lines"][0] + " and many more words that run past the column"

    found = sources_card.problems(layout)

    assert any("S1" in problem and "below the smallest 21.6 px" in problem for problem in found)
    assert any("S2" in problem and "wide in a box" in problem for problem in found)


@pytest.mark.parametrize("citation, short", [
    ("Gornitz, V., Oppenheimer, M., Kopp, R. E. et al. (2019). New York City Panel on Climate Change 2019 Report "
     "Chapter 3: Sea Level Rise. Annals of the New York Academy of Sciences.",
     "Gornitz et al. (2019). New York City Panel on Climate Change 2019 Report Chapter 3: Sea Level Rise. Annals of "
     "the New York Academy of Sciences."),
    ("Falchi, L., Corradini, M., Balliana, E. & Zendri, E. (2023). Urban scale monitoring of rising damp in Venice. "
     "Sustainability, 15(7), 6274.",
     "Falchi et al. (2023). Urban scale monitoring of rising damp in Venice. Sustainability."),
    ("Okafor, K. (2019). Bank erosion and meander cutoff. Water Resources Research.",
     "Okafor (2019). Bank erosion and meander cutoff. Water Resources Research."),
    ("NOAA National Ocean Service (2022). 2022 Sea Level Rise Technical Report: resources and summary.",
     "NOAA National Ocean Service (2022). 2022 Sea Level Rise Technical Report: resources and summary."),
    ("NOAA Center for Operational Oceanographic Products and Services. Monthly mean sea level, The Battery, NY, "
     "station 8518750, 1856 to present.",
     "NOAA Center for Operational Oceanographic Products and Services. Monthly mean sea level, The Battery, NY, "
     "station 8518750, 1856 to present."),
    ("U.S. Geological Survey. Why do rivers bend? Fact Sheet 2019-3001.",
     "U.S. Geological Survey. Why do rivers bend? Fact Sheet 2019-3001."),
])
def test_each_source_shows_its_first_author_et_al_year_title_and_journal_or_agency(citation, short):
    assert sources_card.short_form({"id": "S1", "citation": citation}).text() == short


# The Shorts' lighter card.


def shorts_rendered(render_tools) -> dict[str, dict]:
    return {Path(render["out"]).stem: render["timeline"] for render in render_tools.renders}


def test_each_short_ends_on_a_9_16_card_with_only_the_sources_its_own_lines_cite(workspace, narrated, render_tools):
    workspace.run("render", "shorts", "P001").json()

    timelines = shorts_rendered(render_tools)
    # Short 1: the Hook cites S4, seg1 nothing, seg2 S4 and S1. Short 2: S3 and S1. Short 3: S2, S5 and S1.
    expected = {"short1": ["S1", "S4"], "short2": ["S1", "S3"], "short3": ["S1", "S2", "S5"]}
    for short_id, timeline in timelines.items():
        card = timeline["sources_card"]
        assert card["sources"] == expected[short_id] and card["fallback"] is False
        assert "landscape" not in card  # natively in 9:16 only
        assert [entry["source"] for entry in all_entries(card["portrait"])] == expected[short_id]
        assert card["portrait"]["title"]["lines"] == ["Sources"] and sources_card.problems(card["portrait"]) == []
        assert card["end"] - card["start"] == pytest.approx(3.0)  # brand/brand.json: short_hold_seconds 3
        assert card["start"] == pytest.approx(timeline["visuals"][-1]["end"])  # after the last Shot
        assert card["end"] == pytest.approx(timeline["seconds"])  # and the last frame of the Short
        voice_ends = [playing["start"] + playing["seconds"] for playing in timeline["narration"]]
        assert max(voice_ends) == pytest.approx(card["start"])
        assert volume_at(timeline["music"], card["end"]) <= timeline["music"]["silent_db"]


def test_a_shorts_sources_that_dont_fit_one_page_give_one_line_see_the_full_video(workspace):
    card = sources_card.short_card(brief_sources(15), [f"S{n}" for n in range(1, 16)], style=PLAIN, hold_seconds=3)

    assert card["fallback"] is True and card["sources"] == []
    [page] = card["portrait"]["pages"]
    assert page["entries"] == [] and " ".join(card["portrait"]["title"]["lines"]) == "Sources: see the full video"
    assert sources_card.problems(card["portrait"]) == []


def test_a_short_citing_no_source_gives_the_one_line_too(workspace):
    card = sources_card.short_card(brief_sources(5), ["N1"], style=PLAIN, hold_seconds=3)  # a News Peg only

    assert card["fallback"] is True and " ".join(card["portrait"]["title"]["lines"]) == SEE_FULL_VIDEO


def test_the_shorts_record_and_doc_say_what_each_card_lists(workspace, narrated, render_tools):
    workspace.run("render", "shorts", "P001").json()

    record = json.loads((workspace.content / "productions" / "P001" / "shorts.json").read_text(encoding="utf-8"))
    assert [short["sources_card"] for short in record["shorts"]] == [
        {"sources": ["S1", "S4"], "fallback": False, "seconds": 3.0},
        {"sources": ["S1", "S3"], "fallback": False, "seconds": 3.0},
        {"sources": ["S1", "S2", "S5"], "fallback": False, "seconds": 3.0},
    ]
    section = sections(doc_of(workspace, "P001"))["Shorts"]
    assert "**Sources cards.**" in section and "Short 3: S1, S2, S5" in section
