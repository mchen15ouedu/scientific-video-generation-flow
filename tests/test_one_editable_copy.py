"""One copy of the script's words for the creator to edit (spec 47).

The creator edits the words in one place, the Production Doc's `## Timed Script` (the creator,
2026-12-16: "Production Doc"; ADR 0008). Every other copy is generated and read-only: the rest of
that section and the Reading Sheet. Writing a copy again never loses what the creator changed
there: it stops and shows the changes. Before recording, `narration check P###` lists every
difference between the copies and the Timed Script.
"""

import json
from pathlib import Path

import pytest
from narration_samples import approved_p001, drop, text_of, timed_lines
from script_samples import approve_style_guide, researched_p001, valid_script, write_script


@pytest.fixture
def scripted(workspace, openalex):
    """P001 has the sample Timed Script written, waiting for Script Approval."""
    researched_p001(workspace, openalex)
    approve_style_guide(workspace)
    assert write_script(workspace, valid_script()).exit_code == 0
    return workspace


@pytest.fixture
def approved(workspace, openalex):
    approved_p001(workspace, openalex)
    return workspace


def doc_path(workspace) -> Path:
    return workspace.content / "productions" / "P001" / "production-doc.md"


def sheet_path(workspace) -> Path:
    return workspace.content / "productions" / "P001" / "reading-sheet.md"


def edit(path: Path, old: str, new: str) -> None:
    """The creator's edit: replace one exact passage of a file."""
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def record(workspace) -> dict:
    return json.loads((workspace.content / "productions" / "P001" / "timed-script.json").read_text(encoding="utf-8"))


LAND = "As two bends creep toward each other, the strip of land between them gets thinner and thinner."  # seg5.l2
GROUND = LAND.replace("strip of land", "strip of ground")


# The one editable copy: writing the doc again never loses the creator's edits there.


def test_writing_the_script_again_over_words_not_yet_imported_stops_and_shows_them(scripted):
    edit(doc_path(scripted), "the strip of land between them", "the strip of ground between them")
    edited = doc_path(scripted).read_text(encoding="utf-8")
    before = record(scripted)

    result = write_script(scripted, valid_script())

    assert result.exit_code == 1
    assert f'Segment 5, line 2: the doc says "{GROUND}"; the Timed Script says "{LAND}"' in result.err
    assert "script import P001" in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert doc_path(scripted).read_text(encoding="utf-8") == edited
    assert record(scripted) == before



def test_a_changed_source_tag_a_removed_line_and_a_removed_mark_are_shown_too(scripted):
    edit(doc_path(scripted), "1. Plants change everything about how a river bends. [S3]",
         "1. Plants change everything about how a river bends. [S1]")
    edit(doc_path(scripted), "1. Bends do not grow forever. [S2]\n", "")
    edit(doc_path(scripted), "every bend keeps making itself bigger. [S1, S4] _(the Reveal)_",
         "every bend keeps making itself bigger. [S1, S4]")

    result = write_script(scripted, valid_script())

    assert result.exit_code == 1
    assert "Segment 4, line 1: the doc has [S1]; the Timed Script has [S3]." in result.err
    assert 'Segment 5, line 1, "Bends do not grow forever.", is not in the doc.' in result.err
    assert "the doc no longer marks it the Reveal." in result.err


def test_an_edit_in_the_text_made_from_the_timed_script_stops_the_write_and_the_import(scripted):
    edit(doc_path(scripted), "Drone footage of an oxbow lake", "Drone footage at dawn of an oxbow lake")
    edited = doc_path(scripted).read_text(encoding="utf-8")

    for result in (write_script(scripted, valid_script()), scripted.run("script", "import", "P001")):
        assert result.exit_code == 1
        assert "Drone footage at dawn of an oxbow lake" in result.err and "typed in text made from the Timed Script" in result.err
        assert "tell Claude what to change" in result.err
        assert result.err.rstrip().endswith("Nothing written.")
        assert doc_path(scripted).read_text(encoding="utf-8") == edited


def test_importing_the_words_then_writing_again_keeps_nothing_back(scripted):
    edit(doc_path(scripted), "the strip of land between them", "the strip of ground between them")

    assert scripted.run("script", "import", "P001").exit_code == 0
    script = valid_script()
    script["segments"][4]["lines"][1]["text"] = GROUND
    assert write_script(scripted, script).exit_code == 0


def test_a_doc_written_before_hashes_were_stored_still_keeps_its_words(scripted):
    (scripted.content / "productions" / "P001" / "copies.json").unlink()
    edit(doc_path(scripted), "the strip of land between them", "the strip of ground between them")

    result = write_script(scripted, valid_script())

    assert result.exit_code == 1
    assert f'Segment 5, line 2: the doc says "{GROUND}"' in result.err



def test_a_doc_recreated_by_pickup_is_filled_again_without_complaint(scripted):
    doc_path(scripted).unlink()
    assert scripted.apply({}).exit_code == 0

    assert write_script(scripted, valid_script()).exit_code == 0


def header(workspace) -> str:
    text = doc_path(workspace).read_text(encoding="utf-8")
    return text[: text.index("## Ideas")]


def test_the_doc_header_names_the_one_place_to_edit_and_the_sheet_as_a_generated_copy(scripted):
    note = header(scripted)

    assert "`## Timed Script` only, the one place they are edited" in note
    assert "stops to show them, so none is lost" in note
    assert "The Reading Sheet beside this doc is a generated copy to record from: edits there do nothing." in note


# The Reading Sheet is a generated, read-only copy: writing it again never loses a change made there.


def test_the_sheet_says_it_is_generated_names_the_one_place_to_edit_and_the_check_before_recording(approved):
    assert approved.run("narration", "sheet", "P001").exit_code == 0

    top = sheet_path(approved).read_text(encoding="utf-8").split("\n\n", 1)[0]

    assert top.startswith("> **Generated from P001's approved Timed Script. Edits here do nothing.**")
    assert "edited in one place, the `## Timed Script` section of the Production Doc beside this sheet" in top
    assert "`narration check P001`" in top


def test_writing_the_reading_sheet_again_over_the_creators_changes_stops_and_shows_them(approved):
    assert approved.run("narration", "sheet", "P001").exit_code == 0
    edit(sheet_path(approved), "the strip of land between them", "the strip of ground between them")
    edited = sheet_path(approved).read_text(encoding="utf-8")

    result = approved.run("narration", "sheet", "P001")

    assert result.exit_code == 1
    assert "Reading Sheet was changed since it was written" in result.err
    assert f'Segment 5, line 2: the sheet says "{GROUND}"; the Timed Script says "{LAND}".' in result.err
    assert result.err.count("Segment 5, line 2") == 1  # the line edited, not also the line it replaced
    assert "Edits in the Reading Sheet do nothing" in result.err
    assert "`## Timed Script` section of the Production Doc (production-doc.md)" in result.err
    assert "/reopen-script P001" in result.err and "`script import P001`" in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert sheet_path(approved).read_text(encoding="utf-8") == edited


def test_once_the_sheets_change_is_in_the_timed_script_the_sheet_is_written_again(approved):
    assert approved.run("narration", "sheet", "P001").exit_code == 0
    edit(sheet_path(approved), "the strip of land between them", "the strip of ground between them")
    assert approved.run("reopen-script", "P001", "Take the wording I changed on the sheet").exit_code == 0
    edit(doc_path(approved), "the strip of land between them", "the strip of ground between them")
    assert approved.run("script", "import", "P001").exit_code == 0
    assert approved.run("approve-script", "P001").exit_code == 0

    result = approved.run("narration", "sheet", "P001")

    assert result.exit_code == 0, result.err
    sheet = sheet_path(approved).read_text(encoding="utf-8")
    assert f"2. {GROUND}" in sheet and LAND not in sheet
    assert not sheet.startswith("> **Stale:")


def test_a_sheet_the_creator_deleted_is_written_again(approved):
    assert approved.run("narration", "sheet", "P001").exit_code == 0
    edit(sheet_path(approved), "the strip of land between them", "the strip of ground between them")
    sheet_path(approved).unlink()

    assert approved.run("narration", "sheet", "P001").exit_code == 0

    assert f"2. {LAND}" in sheet_path(approved).read_text(encoding="utf-8")


# Adopting spoken wording writes the doc and the sheet again, so it keeps their changes too.

AD_LIB = "Plants really change everything about how a river bends."  # seg4.l1, one word added


def narrate(workspace, tools, said: dict[str, str]) -> None:
    """Every line read once, the lines in `said` (line ID -> words) as the creator said them."""
    from fake_narration import Speech

    speech = Speech()
    for item in timed_lines(workspace):
        speech.say(said.get(item["id"], item["text"]))
    drop(workspace, tools, "P001-narration.m4a", speech)
    result = workspace.run("narration", "process", "P001")
    assert result.exit_code == 0, result.err


def written(workspace) -> dict:
    folder = workspace.content / "productions" / "P001"
    return {path.name: path.read_bytes() for path in [workspace.content / "registry.json", folder / "timed-script.json",
                                                      folder / "production-doc.md", folder / "reading-sheet.md"]
            if path.exists()}


def test_adopting_over_doc_edits_the_approved_script_lacks_stops_and_shows_them(approved, narration_tools):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    edit(doc_path(approved), "the strip of land between them", "the strip of ground between them")
    before = written(approved)

    result = approved.run("adopt-wording", "P001", "seg4.l1")

    assert result.exit_code == 1
    assert f'Segment 5, line 2: the doc says "{GROUND}"; the Timed Script says "{LAND}".' in result.err
    assert "aren't in the approved Timed Script" in result.err
    assert "/reopen-script P001" in result.err and "`script import P001`" in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert written(approved) == before


def test_adopting_the_words_typed_on_the_sheet_and_said_writes_the_sheet_again_once_approved(approved, narration_tools):
    approved.run("narration", "sheet", "P001")
    edit(sheet_path(approved), text_of(approved, "seg4.l1"), AD_LIB)
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})

    result = approved.run("adopt-wording", "P001", "seg4.l1")
    approved.run("approve-script", "P001")
    again = approved.run("narration", "sheet", "P001")

    assert result.exit_code == 0, result.err
    assert again.exit_code == 0, again.err
    assert f"1. {AD_LIB}" in sheet_path(approved).read_text(encoding="utf-8")


def test_adopting_keeps_the_sheets_other_changes_under_its_stale_banner(approved, narration_tools):
    approved.run("narration", "sheet", "P001")
    edit(sheet_path(approved), "the strip of land between them", "the strip of ground between them")
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    sheet = sheet_path(approved).read_text(encoding="utf-8")

    result = approved.run("adopt-wording", "P001", "seg4.l1")

    assert result.exit_code == 0, result.err
    text = sheet_path(approved).read_text(encoding="utf-8")
    assert text.startswith("> **Stale:") and text.endswith(sheet)  # nothing the creator typed is lost


# Before recording: every copy is checked against the Timed Script the Narration is matched to.


def test_before_recording_a_reading_sheet_that_differs_from_the_timed_script_is_listed(approved):
    assert approved.run("narration", "sheet", "P001").exit_code == 0
    assert approved.run("narration", "check", "P001").json()["ready"] is True
    edit(sheet_path(approved), "the strip of land between them", "the strip of ground between them")
    edit(sheet_path(approved), "1. Bends do not grow forever.\n", "")

    out = approved.run("narration", "check", "P001").json()

    assert out["ready"] is False and out["sheet"] == str(sheet_path(approved))
    assert out["differences"] == [
        {"copy": "Reading Sheet", "line": "seg5.l1", "says": None, "script": "Bends do not grow forever.",
         "note": 'Segment 5, line 1 is missing from the sheet; the Timed Script says "Bends do not grow forever.".'},
        {"copy": "Reading Sheet", "line": "seg5.l2", "says": GROUND, "script": LAND,
         "note": f'Segment 5, line 2: the sheet says "{GROUND}"; the Timed Script says "{LAND}".'},
    ]
    assert "Narration is matched to the Timed Script" in out["next"]


def test_before_recording_an_edit_in_the_doc_the_approved_script_lacks_is_listed(approved):
    assert approved.run("narration", "sheet", "P001").exit_code == 0
    edit(doc_path(approved), "the strip of land between them", "the strip of ground between them")

    out = approved.run("narration", "check", "P001").json()

    assert out["ready"] is False
    assert out["differences"] == [
        {"copy": "Production Doc", "line": "seg5.l2", "says": GROUND, "script": LAND,
         "note": f'Segment 5, line 2: the doc says "{GROUND}"; the Timed Script says "{LAND}".'}]
    assert "/reopen-script P001" in out["next"]


def test_before_recording_a_sheet_from_before_a_reopen_is_listed(approved):
    assert approved.run("narration", "sheet", "P001").exit_code == 0
    assert approved.run("reopen-script", "P001", "Reword a line.").exit_code == 0

    out = approved.run("narration", "check", "P001").json()

    assert out["ready"] is False
    (stale,) = out["differences"]
    assert stale["copy"] == "Reading Sheet" and "reopened" in stale["note"] and "Don't record from it" in stale["note"]


def test_approving_while_the_doc_holds_edits_not_imported_is_refused_and_names_them(scripted):
    edit(doc_path(scripted), "the strip of land between them", "the strip of ground between them")
    registry = (scripted.content / "registry.json").read_bytes()

    refused = scripted.run("approve-script", "P001")

    assert refused.exit_code == 1
    assert f'Segment 5, line 2: the doc says "{GROUND}"; the Timed Script says "{LAND}".' in refused.err
    assert "`script import P001`" in refused.err and refused.err.rstrip().endswith("Nothing recorded.")
    assert (scripted.content / "registry.json").read_bytes() == registry
    assert scripted.run("script", "import", "P001").exit_code == 0
    assert scripted.run("approve-script", "P001").exit_code == 0


def test_making_the_narration_checks_the_copies_against_the_timed_script_as_the_check_before_recording_does(
        approved, narration_tools):
    from narration_samples import narration_section

    approved.run("narration", "sheet", "P001")
    narrate(approved, narration_tools, {})
    assert "Copies that differ" not in narration_section(approved)
    edit(sheet_path(approved), "the strip of land between them", "the strip of ground between them")
    checked = approved.run("narration", "check", "P001").json()

    out = approved.run("narration", "process", "P001").json()

    assert out["differences"] == checked["differences"] != []
    report = narration_section(approved)
    assert "### Copies that differ from the Timed Script" in report
    assert f'Segment 5, line 2: the sheet says "{GROUND}"; the Timed Script says "{LAND}".' in report


def test_before_recording_without_a_sheet_says_how_to_make_one(approved):
    out = approved.run("narration", "check", "P001").json()

    assert (out["ready"], out["sheet"], out["differences"]) == (False, None, [])
    assert "`narration sheet P001`" in out["next"]


def test_adopting_brings_an_older_docs_header_up_to_date(approved, narration_tools):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    path = doc_path(approved)
    old = ("Script Approval is recorded only in Claude Code: run `/approve-script P001`, or say yes in the chat when "
           'asked. Writing "approved" in this doc does nothing.\n')
    path.write_text(path.read_text(encoding="utf-8").replace(header(approved), f"# P001: Why do rivers meander?\n\n{old}\n"),
                    encoding="utf-8")

    assert approved.run("adopt-wording", "P001", "seg4.l1").exit_code == 0

    assert "the one place they are edited" in header(approved)
