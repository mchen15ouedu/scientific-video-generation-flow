"""Reopening an approved Timed Script: `reopen-script P### "<why>"`, run only for the creator's
/reopen-script or their own message in chat (ADR 0003, ADR 0006). It clears Script Approval,
keeps a history entry, and marks the later stages stale instead of deleting them; once the new
Timed Script is approved, each stage redoes only what changed."""

import json
from pathlib import Path

import pytest
from graphics_samples import (
    build,
    graphics_brief,
    graphics_folder,
    graphics_ready_p001,
    graphics_record,
    graphics_script,
    graphics_spec,
)
from media_pipeline.reopen import STALE_NOTE
from fake_narration import Speech
from narration_samples import approved_p001, drop, narrated_line, narration_record, read_everything, text_of, timed_lines
from samples import doc_of, sections
from research_samples import valid_brief
from script_samples import researched_p001, valid_script, write_file, write_script


@pytest.fixture
def approved(workspace, openalex):
    approved_p001(workspace, openalex)
    return workspace


def status(workspace, code="P001") -> dict:
    return workspace.run("status", code).json()


def registry(workspace) -> dict:
    return json.loads((workspace.content / "registry.json").read_text(encoding="utf-8"))


def test_reopening_clears_script_approval_and_keeps_a_history_entry(approved):
    first = status(approved)["script_approval"]

    result = approved.run("reopen-script", "P001", "One line overstates the data.")

    assert result.exit_code == 0, result.err
    production = status(approved)
    assert production["script_approved"] is False
    (entry,) = production["reopened"]
    assert entry["via"] == "/reopen-script"
    assert entry["reason"] == "One line overstates the data."
    assert entry["at"] >= first["at"]
    assert entry["approval"] == first


def test_a_reopen_that_cannot_save_its_copies_records_nothing(approved, monkeypatch):
    """The copies of what later stages were built from are written before the registry, so a
    failure never leaves the registry pointing at a `reopened/<n>` that isn't there."""
    from media_pipeline import reopen

    before = (approved.content / "registry.json").read_bytes()
    real = reopen.write_text_atomic

    def full_disk(path, text):
        if "reopened" in Path(path).parts:
            raise OSError("No space left on device")
        real(path, text)

    monkeypatch.setattr(reopen, "write_text_atomic", full_disk)
    with pytest.raises(OSError):
        approved.run("reopen-script", "P001", "Reword a line.")

    assert (approved.content / "registry.json").read_bytes() == before
    assert status(approved)["script_approved"] is True


def test_a_request_the_creator_made_in_chat_is_recorded_with_their_words(approved):
    result = approved.run("reopen-script", "P001", "Adopt my recorded wording.",
                          "--via", "chat", "--quote", "Yes, reopen")

    assert result.exit_code == 0, result.err
    (entry,) = status(approved)["reopened"]
    assert entry["via"] == "chat" and entry["quote"] == "Yes, reopen"


@pytest.mark.parametrize("options", [["--via", "chat"], ["--quote", "reopen it"], ["--via", "doc", "--quote", "REOPEN"]])
def test_a_reopen_without_the_creators_own_words_is_refused(approved, options):
    result = approved.run("reopen-script", "P001", "Fix a line.", *options)

    assert result.exit_code == 1
    assert "Nothing recorded." in result.err
    assert status(approved)["script_approved"] is True and status(approved)["reopened"] == []


@pytest.mark.parametrize("reason", ["", "   ", "Two lines\nof reason"])
def test_a_reopen_needs_a_one_line_reason(approved, reason):
    result = approved.run("reopen-script", "P001", reason)

    assert result.exit_code == 1
    assert "reason" in result.err and "Nothing recorded." in result.err
    assert status(approved)["script_approved"] is True


def test_a_production_without_script_approval_has_nothing_to_reopen(workspace, openalex):
    researched_p001(workspace, openalex)

    result = workspace.run("reopen-script", "P001", "Fix a line.")

    assert result.exit_code == 1
    assert "no Script Approval" in result.err and "script write" in result.err and "Nothing recorded." in result.err
    assert status(workspace)["reopened"] == []


@pytest.mark.parametrize("field", ["release_approval", "published"])
def test_a_production_past_release_approval_or_published_cannot_be_reopened(approved, field):
    # Ticket 17 writes these fields; until then a hand-made registry stands in for a released Production.
    path = approved.content / "registry.json"
    data = registry(approved)
    data["productions"]["P001"][field] = {"at": "2026-12-20T09:00:00-06:00", "via": "/release"}
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    result = approved.run("reopen-script", "P001", "Fix a line.")

    assert result.exit_code == 1
    assert "Release Approval" in result.err and "Nothing recorded." in result.err
    assert status(approved)["script_approved"] is True and status(approved)["reopened"] == []
    assert not (approved.content / "productions" / "P001" / "reopened").exists()


def changed_script() -> dict:
    """The approved sample script with one line of seg4 reworded."""
    script = valid_script()
    script["segments"][3]["lines"][1]["text"] = (
        "Give a riverbank a thick coat of plants, and its bends creep along ten times slower."
    )
    return script


def test_before_a_reopen_the_brief_and_script_cannot_change_and_the_refusal_says_how_to_reopen(approved):
    for result in (write_script(approved, changed_script()),
                   approved.run("research", "write", "P001", write_file(approved, "brief.json", json.dumps(valid_brief())))):
        assert result.exit_code == 1
        assert "/reopen-script P001" in result.err and "Nothing written." in result.err


def test_after_a_reopen_a_script_only_edit_keeps_the_brief(approved):
    brief = (approved.content / "productions" / "P001" / "research-brief.json").read_text(encoding="utf-8")
    approved.run("reopen-script", "P001", "Reword a line.")

    result = write_script(approved, changed_script())

    assert result.exit_code == 0, result.err
    assert result.json()["cost"]["expected_usd"] > 0
    assert (approved.content / "productions" / "P001" / "research-brief.json").read_text(encoding="utf-8") == brief
    assert "a thick coat of plants" in sections(doc_of(approved, "P001"))["Timed Script"]
    assert approved.run("approve-script", "P001").exit_code == 0
    assert status(approved)["script_approved"] is True


def test_after_a_reopen_research_runs_again_and_clears_the_script(approved):
    approved.run("reopen-script", "P001", "A finding was overstated.")

    result = approved.run("research", "write", "P001", write_file(approved, "brief.json", json.dumps(valid_brief())))

    assert result.exit_code == 0, result.err
    assert "script" not in registry(approved)["productions"]["P001"]
    assert not (approved.content / "productions" / "P001" / "timed-script.json").exists()
    assert approved.run("approve-script", "P001").exit_code == 1


@pytest.mark.parametrize("step", ["write", "park"])
def test_after_a_reopen_research_does_not_clear_a_script_whose_doc_holds_edits_not_imported(approved, step):
    approved.run("reopen-script", "P001", "A finding was overstated.")
    folder = approved.content / "productions" / "P001"
    doc = folder / "production-doc.md"
    doc.write_bytes(doc.read_bytes().replace(b"the strip of land between them", b"the strip of ground between them"))
    before = {path.name: path.read_bytes() for path in (approved.content / "registry.json", folder / "timed-script.json", doc)}

    argument = write_file(approved, "brief.json", json.dumps(valid_brief())) if step == "write" else "Too thin after all."
    result = approved.run("research", step, "P001", argument)

    assert result.exit_code == 1
    assert 'Segment 5, line 2: the doc says "As two bends creep toward each other, the strip of ground' in result.err
    assert "clears the Timed Script" in result.err and "`script import P001`" in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert {path.name: path.read_bytes() for path in (approved.content / "registry.json", folder / "timed-script.json",
                                                      doc)} == before


@pytest.fixture
def with_graphics(workspace, openalex, data_services, still_tools):
    """P001 approved with chart and map Shots, its graphics built."""
    graphics_ready_p001(workspace, openalex)
    assert build(workspace).exit_code == 0
    return workspace


def test_a_reopen_before_graphics_marks_nothing_stale(approved):
    approved.run("reopen-script", "P001", "Reword a line.")

    production = status(approved)
    assert production["stale"] == {}
    assert "Reopened" in sections(doc_of(approved, "P001"))


def test_a_reopen_after_graphics_marks_them_stale_and_keeps_them(with_graphics):
    record = graphics_record(with_graphics)
    stills = sorted(path.name for path in graphics_folder(with_graphics).glob("*.png"))

    with_graphics.run("reopen-script", "P001", "One line overstates the data.")

    assert registry(with_graphics)["productions"]["P001"]["graphics"]["stale"] == 1
    assert list(status(with_graphics)["stale"]) == ["graphics"]
    assert graphics_record(with_graphics) == record
    assert sorted(path.name for path in graphics_folder(with_graphics).glob("*.png")) == stills
    doc = sections(doc_of(with_graphics, "P001"))
    assert doc["Graphics"].startswith("> **Stale")
    assert "One line overstates the data." in doc["Reopened"]
    saved = with_graphics.content / "productions" / "P001" / "reopened" / "1"
    assert json.loads((saved / "timed-script.json").read_text(encoding="utf-8"))["segments"]
    assert json.loads((saved / "research-brief.json").read_text(encoding="utf-8"))["sources"]


def reworded_bar_chart_lines() -> dict:
    """The graphics script with one line under seg5.shot2 (the bar chart, lines 5 to 7) reworded."""
    script = graphics_script()
    script["segments"][4]["lines"][5]["text"] = (
        "Mapped channel lines show some Mississippi bends moving hundreds of metres in a century."
    )
    return script


def spec_for(*shots: str) -> dict:
    return {"graphics": [item for item in graphics_spec()["graphics"] if item["shot"] in shots]}


def test_once_approved_again_graphics_rebuild_only_the_shots_whose_lines_changed(with_graphics, data_services,
                                                                                 still_tools):
    before = {shot["id"]: shot for shot in graphics_record(with_graphics)["shots"]}
    with_graphics.run("reopen-script", "P001", "Reword the bar chart's lines.")
    assert write_script(with_graphics, reworded_bar_chart_lines()).exit_code == 0
    assert with_graphics.run("approve-script", "P001").exit_code == 0

    plan = with_graphics.run("graphics", "plan", "P001").json()
    assert {shot["id"]: shot.get("reuse") for shot in plan["shots"]} == {
        "seg1.shot1": "seg1.shot1", "seg3.shot1": "seg3.shot1", "seg5.shot2": None, "seg6.shot1": None}
    sent, batches = len(data_services.web.sent), len(still_tools.batches)

    result = build(with_graphics, spec_for("seg5.shot2", "seg6.shot1"))

    assert result.exit_code == 0, result.err
    new_requests = data_services.web.sent[sent:]
    assert new_requests and all(request.path.endswith("/collections/daily/items") for request in new_requests)
    assert [Path(still["out"]).name for still in still_tools.batches[batches]] == [
        "seg5.shot2.16x9.png", "seg5.shot2.9x16.png"]
    record = {shot["id"]: shot for shot in graphics_record(with_graphics)["shots"]}
    assert list(record) == ["seg1.shot1", "seg3.shot1", "seg5.shot2"]
    for shot_id in ("seg1.shot1", "seg3.shot1"):
        assert record[shot_id]["reused"] == shot_id
        assert record[shot_id]["title"] == before[shot_id]["title"]
        assert [part["retrieved"] for part in record[shot_id]["data"]] == [
            part["retrieved"] for part in before[shot_id]["data"]]
        for part in record[shot_id]["layouts"].values():
            assert Path(part["asset"]).is_file() and Path(part["still"]).is_file()
    assert "reused" not in record["seg5.shot2"]
    assert "stale" not in registry(with_graphics)["productions"]["P001"]["graphics"]
    assert status(with_graphics)["stale"] == {}
    graphics_doc = sections(doc_of(with_graphics, "P001"))["Graphics"]
    assert STALE_NOTE not in graphics_doc
    assert "**Reused unchanged:** seg1.shot1, seg3.shot1" in graphics_doc


def test_graphics_are_matched_by_their_sources_dataset_when_research_renumbers_the_sources(with_graphics):
    # Research runs again and swaps the two datasets' Source IDs: S6 is now the basin dataset, S7 the river flow.
    swap = {"S6": "S7", "S7": "S6"}
    brief = graphics_brief()
    for source in brief["sources"]:
        source["id"] = swap.get(source["id"], source["id"])
    brief["sources"].sort(key=lambda source: int(source["id"][1:]))
    for claim in brief["claims"]:
        claim["sources"] = [swap.get(source, source) for source in claim["sources"]]
    script = graphics_script()
    for segment in script["segments"]:
        for shot in segment["shots"]:
            if "source" in shot:
                shot["source"] = swap.get(shot["source"], shot["source"])
    script["segments"][2]["shots"][0]["direction"] = "Line chart of monthly flow at Vicksburg, wet springs marked."
    script["segments"][2]["shots"][0]["source"] = "S7"

    with_graphics.run("reopen-script", "P001", "A finding was overstated.")
    assert with_graphics.run("research", "write", "P001", write_file(with_graphics, "brief.json", json.dumps(brief))).exit_code == 0
    assert write_script(with_graphics, script).exit_code == 0
    assert with_graphics.run("approve-script", "P001").exit_code == 0

    plan = with_graphics.run("graphics", "plan", "P001").json()
    assert {shot["id"]: shot.get("reuse") for shot in plan["shots"]} == {
        "seg1.shot1": "seg1.shot1", "seg3.shot1": None, "seg5.shot2": "seg5.shot2", "seg6.shot1": None}
    spec = spec_for("seg3.shot1", "seg6.shot1")
    assert build(with_graphics, spec).exit_code == 0
    record = {shot["id"]: shot for shot in graphics_record(with_graphics)["shots"]}
    assert record["seg1.shot1"]["source"] == "S6" and record["seg1.shot1"]["reused"] == "seg1.shot1"
    assert record["seg5.shot2"]["source"] == "S7" and record["seg5.shot2"]["reused"] == "seg5.shot2"
    assert "reused" not in record["seg3.shot1"]


@pytest.fixture
def narrated(approved, narration_tools):
    """P001 approved, recorded in one file and its Narration made. The creator reads at about 160
    words a minute, so the sample script still fits its length rules at the measured pace."""
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, Speech(word=0.25, gap=0.08)))
    assert approved.run("narration", "process", "P001").json()["unmatched"] == []
    return approved


def test_a_reopen_after_narration_keeps_unchanged_takes_and_asks_only_for_the_changed_lines(narrated, narration_tools):
    lines = len(timed_lines(narrated))
    narrated.run("reopen-script", "P001", "Adopt clearer wording for one line.")
    assert status(narrated)["stale"] == {"narration": {"built_from": 1}}
    assert write_script(narrated, changed_script()).exit_code == 0
    assert narrated.run("approve-script", "P001").exit_code == 0

    production = status(narrated)
    assert production["stale"]["narration"]["record"] == ["seg4.l2"]
    assert production["stale"]["narration"]["kept"] == lines - 1
    assert any("record 1 changed line" in item for item in production["redo"])
    assert "record 1 changed line" in sections(doc_of(narrated, "P001"))["Narration"].split("\n\n")[0]

    sheet = narrated.run("narration", "sheet", "P001").json()
    assert sheet["changed_lines"]["lines"] == ["seg4.l2"]
    assert sheet["changed_lines"]["sheet"] == sheet["sheet"]  # one sheet to read from (spec 47)
    assert [path.name for path in Path(sheet["sheet"]).parent.glob("*sheet*")] == ["reading-sheet.md"]
    changed = Path(sheet["changed_lines"]["sheet"]).read_text(encoding="utf-8")
    assert "## 4. Do plants hold the banks?" in changed
    assert "2. Give a riverbank a thick coat of plants" in changed
    assert text_of(narrated, "seg4.l1") not in changed and text_of(narrated, "seg1.l1") not in changed

    again = narrated.run("narration", "process", "P001").json()
    assert [item["line"] for item in again["unmatched"]] == ["seg4.l2"]
    record = narration_record(narrated)
    assert narrated_line(record, "seg4.l1")["take"]["recording"] == "P001-narration.m4a"
    assert narrated_line(record, "short3.hook")["take"]["recording"] == "P001-narration.m4a"

    drop(narrated, narration_tools, "P001-changed-lines.m4a", Speech().say(text_of(narrated, "seg4.l2")))
    done = narrated.run("narration", "process", "P001").json()
    assert done["unmatched"] == []
    record = narration_record(narrated)
    assert narrated_line(record, "seg4.l2")["take"]["recording"] == "P001-changed-lines.m4a"
    assert narrated_line(record, "seg1.l1")["take"]["recording"] == "P001-narration.m4a"
    assert status(narrated)["stale"] == {}


def test_the_doc_keeps_the_approval_history_across_reopens(approved):
    first = status(approved)["script_approval"]["at"][:10]
    approved.run("reopen-script", "P001", "One line overstates the data.")

    history = sections(doc_of(approved, "P001"))["Reopened"]
    assert f"Approved {first} (/approve-script); reopened" in history
    assert "because: One line overstates the data." in history
    assert "Waiting for Script Approval" in history

    approved.run("approve-script", "P001", "--via", "chat", "--quote", "Approved, thanks")
    approved.run("reopen-script", "P001", "Adopt my recorded wording.", "--via", "chat", "--quote", "Yes, reopen")
    approved.run("approve-script", "P001")

    history = sections(doc_of(approved, "P001"))["Reopened"]
    assert "reopened" in history and "(chat) because: Adopt my recorded wording." in history
    assert history.count("Approved") == 3 and "Approved again" in history
    assert [entry["reason"] for entry in status(approved)["reopened"]] == [
        "One line overstates the data.", "Adopt my recorded wording."]


def test_a_reopen_before_graphics_lets_graphics_build_every_shot_as_usual(workspace, openalex, data_services,
                                                                          still_tools):
    graphics_ready_p001(workspace, openalex)
    workspace.run("reopen-script", "P001", "Reword the bar chart's lines.")
    assert write_script(workspace, reworded_bar_chart_lines()).exit_code == 0
    assert workspace.run("approve-script", "P001").exit_code == 0

    plan = workspace.run("graphics", "plan", "P001").json()
    assert not any("reuse" in shot for shot in plan["shots"])
    assert build(workspace, spec_for("seg5.shot2")).exit_code == 1  # nothing to reuse: every Shot needs an entry
    assert build(workspace).exit_code == 0
    assert not any("reused" in shot for shot in graphics_record(workspace)["shots"])


def test_nothing_renders_from_a_reopened_script_until_it_is_approved_and_narration_is_made_again(narrated):
    narrated.run("reopen-script", "P001", "Adopt clearer wording for one line.")

    waiting = narrated.run("render", "plan", "P001")
    assert waiting.exit_code == 1
    assert "no Script Approval" in waiting.err and "/approve-script P001" in waiting.err

    write_script(narrated, changed_script())
    narrated.run("approve-script", "P001")
    stale = narrated.run("render", "plan", "P001")
    assert stale.exit_code == 1
    assert "Narration" in stale.err and "reopen" in stale.err and "narration sheet P001" in stale.err


def hand_made_renders(workspace):
    """A rendered Master and Shorts, and checked scenes, as their records say (rendering is not what
    these tests are about)."""
    path = workspace.content / "registry.json"
    data = registry(workspace)
    music = {"name": "P001-calm-river.mp3", "sha256": "0" * 64}
    data["productions"]["P001"]["master"] = {"at": "2026-12-14T11:00:00-06:00", "seconds": 300.0, "music": music,
                                             "flagged": 0}
    data["productions"]["P001"]["shorts"] = {"at": "2026-12-14T11:20:00-06:00", "seconds": [40.0, 50.0, 45.0],
                                             "music": music, "flagged": 0}
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    scenes = workspace.content / "productions" / "P001" / "scenes.json"
    scenes.write_text(json.dumps({"schema": 1, "code": "P001", "checked": "2026-12-14T10:00:00-06:00",
                                  "scenes": [], "title_cards": []}), encoding="utf-8")


def test_once_approved_again_status_names_the_scenes_to_redraw_and_the_shorts_to_render(approved):
    hand_made_renders(approved)
    approved.run("reopen-script", "P001", "Adopt clearer wording for one line.")
    assert list(status(approved)["stale"]) == ["scenes", "master", "shorts"]
    assert json.loads((approved.content / "productions" / "P001" / "scenes.json").read_text(encoding="utf-8"))["stale"] == 1

    write_script(approved, changed_script())  # a line of seg4, which Short 2 is built on
    approved.run("approve-script", "P001")

    stale = status(approved)["stale"]
    assert stale["scenes"]["scenes"] == ["seg4.shot1"]
    assert stale["master"]["master"] == ["seg4"]
    assert stale["shorts"]["shorts"] == ["short2"]
    redo = "\n".join(status(approved)["redo"])
    assert "redraw seg4.shot1" in redo and "seg4 changed" in redo and "short2 uses a changed Segment or Hook" in redo


def test_renders_nothing_they_use_changed_in_are_no_longer_stale_once_approved_again(approved):
    hand_made_renders(approved)
    approved.run("reopen-script", "P001", "Check the script again.")

    approved.run("approve-script", "P001")  # the same Timed Script, approved again

    assert list(status(approved)["stale"]) == ["scenes"]
    assert status(approved)["stale"]["scenes"]["scenes"] == []


def test_a_reopen_marks_the_reading_sheet_stale_so_the_creator_does_not_record_from_it(approved):
    sheet = approved.run("narration", "sheet", "P001").json()["sheet"]

    approved.run("reopen-script", "P001", "Reword a line.")

    text = Path(sheet).read_text(encoding="utf-8")
    assert text.startswith("> **Stale:")
    assert "Don't record from this sheet" in text
