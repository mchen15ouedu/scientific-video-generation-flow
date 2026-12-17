"""The Reading Sheet: `narration sheet P###` writes an approved Timed Script's words, and
nothing else, beside the Production Doc, for the creator to read aloud while recording.

Expected lines come from the script sample Claude wrote (script_samples.valid_script),
not from the record the sheet is made from.
"""

import json
import re

import pytest
from narration_samples import approved_p001
from script_samples import approve_style_guide, researched_p001, valid_script, write_script


@pytest.fixture
def approved(workspace, openalex):
    approved_p001(workspace, openalex)
    return workspace


def sheet_path(workspace, code: str = "P001"):
    return workspace.content / "productions" / code / "reading-sheet.md"


def read_sheet(workspace, code: str = "P001") -> str:
    return sheet_path(workspace, code).read_text(encoding="utf-8")


def segments_on(sheet: str) -> list[tuple[str, list[str]]]:
    """Each `## N. Title` heading's title and its numbered lines, in the order the sheet shows them."""
    found = []
    for heading, body in re.findall(r"^## \d+\. ([^\n]+)\n(.*?)(?=^## |\Z)", sheet, re.MULTILINE | re.DOTALL):
        found.append((heading, re.findall(r"^\d+\. (.+)$", body, re.MULTILINE)))
    return found


def hooks_on(sheet: str) -> list[str]:
    hooks = sheet.split("## Hooks for the Shorts", 1)[1]
    return re.findall(r"^- \*\*Short \d:\*\* (.+)$", hooks, re.MULTILINE)


def test_the_sheet_lists_every_segments_lines_in_order_then_the_three_hooks(approved):
    script = valid_script()

    result = approved.run("narration", "sheet", "P001")

    assert result.exit_code == 0, result.err
    sheet = read_sheet(approved)
    assert segments_on(sheet) == [
        (segment["title"], [line["text"] for line in segment["lines"]]) for segment in script["segments"]
    ]
    assert hooks_on(sheet) == [short["hook"]["text"] for short in script["shorts"]]


def test_each_line_and_hook_is_its_own_unwrapped_paragraph_so_it_reflows_on_a_phone(approved):
    script = valid_script()

    approved.run("narration", "sheet", "P001")

    sheet = read_sheet(approved) + "\n"
    for segment in script["segments"]:
        for n, line in enumerate(segment["lines"], 1):
            assert f"\n{n}. {line['text']}\n\n" in sheet
    for n, short in enumerate(script["shorts"], 1):
        assert f"\n- **Short {n}:** {short['hook']['text']}\n\n" in sheet


def test_the_sheet_has_no_visual_direction_source_ids_timings_or_costs(approved):
    approved.run("narration", "sheet", "P001")

    sheet = read_sheet(approved)
    assert "Visual" not in sheet and "Satellite view" not in sheet
    assert not re.search(r"\[S\d", sheet)
    assert "–" not in sheet  # the doc's Segment times, 0:00–0:12
    assert "$" not in sheet and "Follow-up" not in sheet


def test_the_sheet_opens_with_the_question_the_length_and_how_to_record(approved):
    lines = sum(len(segment["lines"]) for segment in valid_script()["segments"])

    approved.run("narration", "sheet", "P001")

    opening = read_sheet(approved).split("\n## 1. ", 1)[0]
    assert "_Why do rivers meander?_" in opening
    assert f"About 4:54 at 150 words a minute: 734 words in {lines} lines, plus 3 Hooks." in opening  # see valid_script
    assert "named starting with `P001-`" in opening
    assert f"`{approved.media / 'narration-drop'}`" in opening
    assert "read the whole sentence again" in opening
    assert "last clean take" in opening
    assert '"Segment 3, line 9" is line 9 under heading 3' in opening  # as the Narration report names lines


def test_the_sheet_shows_the_chain_of_questions_at_a_glance_before_the_lines(approved):
    approved.run("narration", "sheet", "P001")

    opening = read_sheet(approved).split("\n## 1. ", 1)[0]
    assert (
        "**The question chain**\n"
        "\n"
        "To find your way, not to read aloud: each evidence Segment's question under its heading number, then the "
        "conjecture it ends on.\n"
        "\n"
        "- **3. Why does the outer bank wear away?** Our guess: the faster the outside water runs, the faster bends "
        "grow.\n"
        "- **4. Do plants hold the banks?** Our conjecture: the tall trees along a riverbank are quietly holding that "
        "river's shape in place, year after year.\n"
        "- **5. Why do loops cut themselves off?** Our best guess: the new, straighter channel will soon bend again."
    ) in opening


def test_the_sheet_says_in_plain_words_how_much_ad_libbing_a_take_allows(approved):
    approved.run("narration", "sheet", "P001")

    opening = read_sheet(approved).split("\n## 1. ", 1)[0]
    assert "about 1 word in 10 added or left out" in opening
    assert "at least 75% of its words" in opening and "at most 25% more words than the line" in opening
    assert "/adopt-wording" in opening


def test_the_hooks_are_read_like_the_lines(approved):
    approved.run("narration", "sheet", "P001")

    hooks = read_sheet(approved).split("## Hooks for the Shorts", 1)[1]
    assert hooks.lstrip().startswith("Read each Hook as its own line, the same way.")


def test_the_sheet_says_it_is_generated_and_that_the_words_are_edited_in_the_production_doc(approved):
    registry = json.loads((approved.content / "registry.json").read_text(encoding="utf-8"))
    approved_on = registry["productions"]["P001"]["script_approval"]["at"][:10]

    approved.run("narration", "sheet", "P001")

    header, title, _ = read_sheet(approved).split("\n\n", 2)
    assert header.startswith("> **Generated from P001's approved Timed Script. Edits here do nothing.**")
    assert "`## Timed Script` section of the Production Doc beside this sheet (`production-doc.md`)" in header
    assert title == "# P001 Reading Sheet"
    assert f"Script Approval on {approved_on}. Ready to record." in read_sheet(approved)


def test_running_again_rewrites_the_whole_sheet(approved):
    first = approved.run("narration", "sheet", "P001").json()
    made = read_sheet(approved)

    again = approved.run("narration", "sheet", "P001").json()

    assert again == first
    assert read_sheet(approved) == made


def test_running_again_over_a_hand_edited_sheet_stops_rather_than_lose_the_edits(approved):
    approved.run("narration", "sheet", "P001")
    edited = read_sheet(approved).replace("Why do rivers bend?", "My own title") + "\nA note.\n"
    sheet_path(approved).write_text(edited, encoding="utf-8")

    result = approved.run("narration", "sheet", "P001")

    assert result.exit_code == 1
    assert '"## 1. My own title" was typed in the sheet.' in result.err
    assert '"A note." was typed in the sheet.' in result.err
    assert read_sheet(approved) == edited


def test_the_sheet_creates_the_narration_drop_its_recordings_go_to(approved):
    drop = approved.media / "narration-drop"
    assert not drop.exists()

    out = approved.run("narration", "sheet", "P001").json()

    assert drop.is_dir()
    assert out == {"code": "P001", "sheet": str(sheet_path(approved)), "drop": str(drop), "lines": 56, "hooks": 3}


def test_listing_the_narration_drop_creates_it(workspace):
    drop = workspace.media / "narration-drop"

    listing = workspace.run("narration", "list").json()

    assert listing == {"drop": str(drop), "productions": [], "unknown": [], "pace_sample": None}
    assert drop.is_dir()


# Refused until the script can no longer change.


def test_a_timed_script_without_script_approval_gets_no_sheet(workspace, openalex):
    researched_p001(workspace, openalex)
    approve_style_guide(workspace)
    assert write_script(workspace, valid_script()).exit_code == 0

    result = workspace.run("narration", "sheet", "P001")

    assert result.exit_code == 1
    assert "no Script Approval" in result.err
    assert "/approve-script P001" in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert not sheet_path(workspace).exists()
    assert not (workspace.media / "narration-drop").exists()


def test_a_production_without_a_timed_script_gets_no_sheet(approved):
    result = approved.run("narration", "sheet", "P002")

    assert result.exit_code == 1
    assert "P002 has no Timed Script yet" in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert not sheet_path(approved, "P002").exists()
