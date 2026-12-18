"""Adopting the creator's spoken wording: `adopt-wording P### <line IDs>`, run only for the
creator's /adopt-wording or their own message in chat (ADR 0003, ADR 0007). It rewrites those
lines of the approved Timed Script to the words Narration heard, checks the script again as
`script write` does (the length rules on the real Narration), and clears Script Approval the way a
reopen does (the creator, 2026-12-18), keeping a history entry. Once the creator approves again, the
Narration is made again from the same recordings."""

import json

import pytest
from narration_samples import approved_p001, drop, narration_section, read_everything, text_of, timed_lines
from samples import doc_of, sections

AD_LIB = "Plants really change everything about how a river bends."  # seg4.l1, one word added


@pytest.fixture
def approved(workspace, openalex):
    approved_p001(workspace, openalex)
    return workspace


def read_with(workspace, said: dict[str, str]):
    """Every line read once, the lines in `said` (line ID -> words) as the creator said them."""
    from fake_narration import Speech

    speech = Speech()
    for item in timed_lines(workspace):
        speech.say(said.get(item["id"], item["text"]))
    return speech


def narrate(workspace, tools, said: dict[str, str]) -> dict:
    drop(workspace, tools, "P001-narration.m4a", read_with(workspace, said))
    result = workspace.run("narration", "process", "P001")
    assert result.exit_code == 0, result.err
    return result.json()


def timed_script(workspace) -> dict:
    return json.loads((workspace.content / "productions" / "P001" / "timed-script.json").read_text(encoding="utf-8"))


def registry(workspace) -> dict:
    return json.loads((workspace.content / "registry.json").read_text(encoding="utf-8"))


def test_the_creators_command_rewrites_a_line_to_the_words_they_said_and_clears_script_approval(approved, narration_tools):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    approval = approved.run("status", "P001").json()["script_approval"]
    scripted = text_of(approved, "seg4.l1")
    approved_script = (approved.content / "productions" / "P001" / "timed-script.json").read_bytes()

    result = approved.run("adopt-wording", "P001", "seg4.l1")

    assert result.exit_code == 0, result.err
    out = result.json()
    assert out["adopted"] == [{"line": "seg4.l1", "from": scripted, "to": AD_LIB}]
    assert text_of(approved, "seg4.l1") == AD_LIB
    unchanged = [line for line in timed_lines(approved) if line["id"] != "seg4.l1"]
    assert all(line["text"] == text_of(approved, line["id"]) for line in unchanged)
    production = approved.run("status", "P001").json()
    assert production["script_approved"] is False and production["script_approval"] is None
    (reopened,) = production["reopened"]  # Reopen's machinery: the approval cleared, and a saved copy
    assert (reopened["via"], reopened["approval"]) == ("/adopt-wording", approval)
    assert "seg4.l1" in reopened["reason"]
    saved = approved.content / "productions" / "P001" / "reopened" / "1" / "timed-script.json"
    assert saved.read_bytes().replace(b"\r\n", b"\n") == approved_script.replace(b"\r\n", b"\n")
    assert production["stale"]["narration"] == {"built_from": 1}
    (entry,) = production["adopted"]
    assert (entry["via"], entry["lines"]) == ("/adopt-wording", [{"line": "seg4.l1", "from": scripted, "to": AD_LIB}])
    doc = sections(doc_of(approved, "P001"))
    assert AD_LIB in doc["Timed Script"] and scripted not in doc["Timed Script"]
    assert f'Segment 4, line 1: "{scripted}" became "{AD_LIB}"' in doc["Adopted wording"]


def test_an_adopted_line_carrying_a_new_number_without_a_source_is_flagged(approved, narration_tools):
    said = "Picture a bend in the Canadian River 20 miles from Norman."  # seg3.l1 cites no Source
    narrate(approved, narration_tools, {"seg3.l1": said})

    out = approved.run("adopt-wording", "P001", "seg3.l1").json()

    assert text_of(approved, "seg3.l1") == said
    assert [(flag["line"], flag["reason"]) for flag in out["flagged"]] == [
        ("seg3.l1", "Has a number but cites no Source ID; if it states a fact, cite the Source.")]
    assert any(flag["line"] == "seg3.l1" for flag in timed_script(approved)["flags"])
    assert approved.run("status", "P001").json()["script"]["flagged"] == len(timed_script(approved)["flags"])
    assert f"- Segment 3, line 1: {said}" in sections(doc_of(approved, "P001"))["Timed Script"]


def test_a_new_number_no_claim_of_the_lines_sources_states_is_flagged_and_one_a_claim_states_is_not(
        approved, narration_tools):
    unstated = "Mapped channel lines show some Mississippi bends moving hundreds of metres in 95 years."  # seg5.l6, S5
    stated = "Mapped channel line 1 shows that bend shifting for 90 years toward its outer bank."  # seg3.l6, S5
    narrate(approved, narration_tools, {"seg5.l6": unstated, "seg3.l6": stated})

    out = approved.run("adopt-wording", "P001", "seg5.l6", "seg3.l6").json()

    assert [line["to"] for line in out["adopted"]] == [unstated, stated]
    [flag] = out["flagged"]  # S5's claim says "in 90 years"
    assert flag["line"] == "seg5.l6"
    assert flag["reason"].startswith("Says 95, said while recording and adopted; no claim citing S5 in the Research Brief")


def test_the_length_rules_are_answered_by_the_real_narration_so_a_longer_opening_is_not_refused(approved, narration_tools):
    said = "Over the years, each bend slowly grows and creeps sideways, little by little."  # seg2.l2, 4 words more
    narrated = narrate(approved, narration_tools, {"seg2.l2": said})

    result = approved.run("adopt-wording", "P001", "seg2.l2")

    assert result.exit_code == 0, result.err
    assert text_of(approved, "seg2.l2") == "Over the years, each bend slowly grows and creeps sideways little by little."
    opening = sum(segment["words"] for segment in timed_script(approved)["segments"][:2])
    assert opening * 60 / 150 > 30  # past the 30-second answer at the pace the script was sized at
    assert result.json()["lengths"] == narrated["lengths"]  # measured on the recording, which adopting doesn't change


def test_renders_refuse_until_the_creator_approves_again(approved, narration_tools):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    approved.run("adopt-wording", "P001", "seg4.l1")

    refused = approved.run("render", "plan", "P001")
    remade = approved.run("narration", "process", "P001")

    assert refused.exit_code == 1 and "has no Script Approval" in refused.err and "/approve-script P001" in refused.err
    assert remade.exit_code == 1 and "no Script Approval" in remade.err
    assert approved.run("status", "P001").json()["redo"] == [
        "Narration: kept, marked stale, until it runs again from the new Timed Script once the creator approves it "
        "(/approve-script P001)."]
    assert narration_section(approved).startswith("> **Stale since the reopen on ")


def test_once_approved_again_the_narration_is_made_from_the_same_recordings_and_keeps_every_take(approved, narration_tools):
    from media_pipeline.captions import line_words
    from narration_samples import narrated_line, narration_record

    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    approved.run("adopt-wording", "P001", "seg4.l1")
    assert approved.run("approve-script", "P001").exit_code == 0

    production = approved.run("status", "P001").json()
    assert production["stale"]["narration"]["record"] == []  # nothing to record: the words are in the recording
    assert production["redo"][0] == "Narration: make it again from the same recordings; every line keeps its take."
    assert approved.run("narration", "list").json()["productions"][0]["new"] is True
    refused = approved.run("render", "plan", "P001")
    assert refused.exit_code == 1 and "Narration was made before" in refused.err and "same recordings" in refused.err

    again = approved.run("narration", "process", "P001").json()

    assert narration_tools.transcribed == ["P001-narration.m4a"]  # its words were kept: nothing heard again
    assert again["unmatched"] == [] and again["to_check"] == [] and again["spoken_wording"] == []
    line = narrated_line(narration_record(approved), "seg4.l1")
    assert line["take"]["clean"] is True
    production = approved.run("status", "P001").json()
    assert "narration" not in production["stale"]
    assert not narration_section(approved).startswith("> **Stale")
    assert [word["text"] for word in line_words(text_of(approved, "seg4.l1"), line)] == AD_LIB.split()  # captions


def test_an_adoption_keeps_every_flag_the_approved_script_had(approved, narration_tools):
    unstated = "Mapped channel lines show some Mississippi bends moving hundreds of metres in 95 years."  # seg5.l6, S5
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB, "seg5.l6": unstated})
    approved.run("adopt-wording", "P001", "seg5.l6")  # an earlier adoption's flag
    approved.run("approve-script", "P001")
    approved.run("narration", "process", "P001")
    path = approved.content / "productions" / "P001" / "timed-script.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    others = [  # the Reveal's, a Segment's (spec 38) and script import's (spec 41), as those stages write them
        {"script": "P001", "text": "No common belief found.", "reason": "No Reveal: research found no common belief."},
        {"segment": "seg6", "text": "What remains unknown", "reason": "The closing Segment doesn't come back to the Reveal."},
        {"line": "seg6.l1", "text": text_of(approved, "seg6.l1"), "reason": "New in your edit of the Production Doc."},
    ]
    record["flags"] += others
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    before = timed_script(approved)["flags"]

    result = approved.run("adopt-wording", "P001", "seg4.l1")

    assert result.exit_code == 0, result.err
    flags = timed_script(approved)["flags"]
    assert all(flag in flags for flag in before)
    assert any(flag["line"] == "seg5.l6" and flag["reason"].startswith("Says 95") for flag in flags if "line" in flag)
    assert approved.run("status", "P001").json()["script"]["flagged"] == len(flags)
    assert result.json()["flagged"] == []


def test_a_reading_sheet_already_made_is_marked_stale_and_the_next_one_shows_the_words_adopted(approved, narration_tools):
    from pathlib import Path

    sheet = Path(approved.run("narration", "sheet", "P001").json()["sheet"])
    scripted = text_of(approved, "seg4.l1")
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})

    approved.run("adopt-wording", "P001", "seg4.l1")

    assert sheet.read_text(encoding="utf-8").startswith("> **Stale:")
    approved.run("approve-script", "P001")
    approved.run("narration", "sheet", "P001")
    text = sheet.read_text(encoding="utf-8")
    assert AD_LIB in text and scripted not in text


# Only the creator adopts, and a refusal writes nothing.


def written(workspace) -> dict:
    """The files an adoption writes, as they are now."""
    folder = workspace.content / "productions" / "P001"
    return {path.name: path.read_bytes() for path in [workspace.content / "registry.json", folder / "timed-script.json",
                                                      folder / "production-doc.md", folder / "narration.json"]}


def test_a_request_the_creator_made_in_chat_is_recorded_with_their_words(approved, narration_tools):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})

    result = approved.run("adopt-wording", "P001", "seg4.l1", "--via", "chat", "--quote", "Yes, use what I said there")

    assert result.exit_code == 0, result.err
    (entry,) = approved.run("status", "P001").json()["adopted"]
    assert (entry["via"], entry["quote"]) == ("chat", "Yes, use what I said there")


@pytest.mark.parametrize("args, message", [
    (("--via", "chat"), "--via chat needs --quote"),
    (("--quote", "yes"), "--quote goes only with --via chat"),
], ids=["chat-without-words", "words-without-chat"])
def test_a_chat_form_without_the_creators_words_is_refused(approved, narration_tools, args, message):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    before = written(approved)

    result = approved.run("adopt-wording", "P001", "seg4.l1", *args)

    assert result.exit_code == 1 and message in result.err
    assert written(approved) == before


@pytest.mark.parametrize("lines, message", [
    (("seg4.l2",), "Segment 4, line 2 (seg4.l2): the Narration made"),  # read as written: nothing to adopt
    (("seg4.l1", "seg4.l2"), "lists no spoken wording for it"),  # one line that can't stops them all
    (("seg9.l1",), "seg9.l1 is not a line of P001's Timed Script"),
], ids=["nothing-to-adopt", "one-of-two", "unknown-line"])
def test_a_line_with_no_spoken_wording_to_adopt_is_refused_and_nothing_is_written(approved, narration_tools, lines, message):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    before = written(approved)

    result = approved.run("adopt-wording", "P001", *lines)

    assert result.exit_code == 1 and message in result.err and result.err.rstrip().endswith("Nothing written.")
    assert written(approved) == before


def test_a_line_already_adopted_waits_for_the_narration_to_be_made_again(approved, narration_tools):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    approved.run("adopt-wording", "P001", "seg4.l1")
    approved.run("approve-script", "P001")

    result = approved.run("adopt-wording", "P001", "seg4.l1")

    assert result.exit_code == 1
    assert "its words changed after the Narration was made" in result.err and "narration process P001" in result.err


def test_without_narration_or_once_reopened_nothing_is_adopted(approved, narration_tools):
    no_narration = approved.run("adopt-wording", "P001", "seg4.l1")
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    approved.run("reopen-script", "P001", "Rework the opening.")

    reopened = approved.run("adopt-wording", "P001", "seg4.l1")

    assert no_narration.exit_code == 1 and "has no Narration yet" in no_narration.err
    assert reopened.exit_code == 1 and "has no Script Approval" in reopened.err and "## Timed Script" in reopened.err


def test_nothing_is_adopted_after_release_approval(approved, narration_tools):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    data = registry(approved)
    data["productions"]["P001"]["release_approval"] = {"at": "2026-12-20T09:00:00+00:00", "via": "/release"}
    (approved.content / "registry.json").write_text(json.dumps(data, indent=2), encoding="utf-8")  # ticket 17 writes it
    before = written(approved)

    result = approved.run("adopt-wording", "P001", "seg4.l1")

    assert result.exit_code == 1 and "past Release Approval" in result.err
    assert written(approved) == before


def test_words_said_that_break_a_script_rule_are_refused_and_nothing_is_written(approved, narration_tools):
    narrate(approved, narration_tools, {"seg4.l1": AD_LIB})
    path = approved.content / "productions" / "P001" / "narration.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["spoken_wording"][0]["spoken"] = "Plants really change everything. That is how a river bends."
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    before = written(approved)

    result = approved.run("adopt-wording", "P001", "seg4.l1")

    assert result.exit_code == 1
    assert "seg4 line 1 holds more than one sentence" in result.err and result.err.rstrip().endswith("Nothing written.")
    assert written(approved) == before


# A sentence said but not scripted joins the script by a reopen (ADR 0006), and is found where it was said.


def test_a_sentence_said_but_not_scripted_and_added_after_a_reopen_needs_no_recording(approved, narration_tools):
    from fake_narration import Speech
    from narration_samples import narrated_line, narration_record
    from script_samples import line, valid_script, write_script

    extra = "That still surprises me every time I see it."
    speech = Speech(word=0.25, gap=0.08)  # about 160 words a minute, so the script fits at the measured pace
    for item in timed_lines(approved):
        speech.say(item["text"])
        if item["id"] == "seg4.l1":
            speech.say(extra)
    drop(approved, narration_tools, "P001-narration.m4a", speech)
    assert [item["heard"] for item in approved.run("narration", "process", "P001").json()["unscripted"]] == [extra]
    approved.run("reopen-script", "P001", "Add what I said after Segment 4, line 1.")
    script = valid_script()
    script["segments"][3]["lines"].insert(1, line(extra))
    assert write_script(approved, script).exit_code == 0
    assert approved.run("approve-script", "P001").exit_code == 0

    production = approved.run("status", "P001").json()

    assert production["stale"]["narration"]["record"] == []  # nothing to record: it is in the recording
    assert production["stale"]["narration"]["kept"] == len(timed_lines(approved))
    again = approved.run("narration", "process", "P001").json()
    assert again["unmatched"] == [] and again["unscripted"] == []
    assert narrated_line(narration_record(approved), "seg4.l2")["take"]["recording"] == "P001-narration.m4a"
