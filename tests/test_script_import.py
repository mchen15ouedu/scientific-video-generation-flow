"""The creator edits the Timed Script's words in the Production Doc (spec 41).

The one editable copy of the words is the doc's `## Timed Script` section (the creator,
2026-12-16: "Production Doc"). `script import P###` reads the Segment titles, the numbered
lines with their Source tags, the Hooks, the Shorts' questions and the Follow-up candidates
back into the Timed Script, keeps what each kept line had (Sources, Shot), remaps the Shots,
flags new lines with no Source tag, and runs every `script write` check again.
"""

import json
from pathlib import Path

import pytest
from script_samples import approve_style_guide, researched_p001, valid_script, write_script


@pytest.fixture
def scripted(workspace, openalex):
    """P001 has the sample Timed Script written, waiting for Script Approval."""
    researched_p001(workspace, openalex)
    approve_style_guide(workspace)
    assert write_script(workspace, valid_script()).exit_code == 0
    return workspace


def doc_path(workspace) -> Path:
    return Path(workspace.run("status", "P001").json()["doc"])


def edit_doc(workspace, old: str, new: str) -> None:
    """The creator's edit: replace one exact passage of the Production Doc."""
    path = doc_path(workspace)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def record(workspace) -> dict:
    return json.loads((workspace.content / "productions" / "P001" / "timed-script.json").read_text(encoding="utf-8"))


def segment(workspace, sid: str) -> dict:
    return next(item for item in record(workspace)["segments"] if item["id"] == sid)


def test_a_one_word_edit_keeps_the_lines_id_sources_and_shot(scripted):
    edit_doc(scripted, "the strip of land between them", "the strip of ground between them")

    out = scripted.run("script", "import", "P001").json()

    seg5 = segment(scripted, "seg5")
    line = seg5["lines"][1]
    assert (line["id"], line["text"], line["sources"]) == (
        "seg5.l2", "As two bends creep toward each other, the strip of ground between them gets thinner and thinner.",
        ["S2"])
    assert seg5["shots"][0]["lines"] == ["seg5.l1", "seg5.l2", "seg5.l3", "seg5.l4"]
    assert out["lines"]["edited"] == [{
        "line": "seg5.l2",
        "from": "As two bends creep toward each other, the strip of land between them gets thinner and thinner.",
        "to": "As two bends creep toward each other, the strip of ground between them gets thinner and thinner.",
    }]
    assert out["lines"]["added"] == [] and out["lines"]["removed"] == []
    assert "the strip of ground between them gets thinner and thinner. [S2]" in doc_path(scripted).read_text(
        encoding="utf-8")


def test_an_added_untagged_sentence_with_a_number_is_flagged_and_joins_the_shot_before_it(scripted):
    edit_doc(scripted, "4. The old loop is left behind as a curved lake, called an oxbow lake. [S2]\n",
             "4. The old loop is left behind as a curved lake, called an oxbow lake. [S2]\n"
             "5. Some oxbow lakes stay wet for 500 years.\n")

    out = scripted.run("script", "import", "P001").json()

    added = "Some oxbow lakes stay wet for 500 years."
    assert out["lines"]["added"] == [{"line": "seg5.l5", "text": added}]
    assert [flag["line"] for flag in out["new_flags"]] == ["seg5.l5"]
    seg5 = segment(scripted, "seg5")
    assert seg5["lines"][4]["sources"] == [] and "flag" in seg5["lines"][4]
    assert seg5["shots"][0]["lines"] == ["seg5.l1", "seg5.l2", "seg5.l3", "seg5.l4", "seg5.l5"]
    assert seg5["shots"][1]["lines"] == ["seg5.l6", "seg5.l7", "seg5.l8"]
    assert out["lines"]["edited"] == []  # the lines after it moved to new IDs, but their words didn't change
    assert f"{added} **[Flagged: no Source]**" in doc_path(scripted).read_text(encoding="utf-8")


def test_an_added_sentence_with_no_tag_is_flagged_for_its_source_unless_it_is_a_question(scripted):
    edit_doc(scripted, "1. Plants change everything about how a river bends. [S3]\n",
             "1. Plants change everything about how a river bends. [S3]\n"
             "2. So what do the roots actually do?\n"
             "3. Willows are the strongest bank plants of all.\n")

    out = scripted.run("script", "import", "P001").json()

    (flag,) = out["new_flags"]
    assert (flag["line"], flag["text"]) == ("seg4.l3", "Willows are the strongest bank plants of all.")
    assert "Source tag" in flag["reason"] and "Research Brief" in flag["reason"]
    assert record(scripted)["flags"][-1]["line"] == "seg4.l3"
    assert scripted.run("status", "P001").json()["script"]["flagged"] == 1


SEG5_AI_LINES = """\
1. Bends do not grow forever. [S2]
2. As two bends creep toward each other, the strip of land between them gets thinner and thinner. [S2]
3. In a big flood, the river breaks through that narrow neck and takes the shortcut. [S2]
4. The old loop is left behind as a curved lake, called an oxbow lake. [S2]
"""


def test_a_removed_line_moves_the_shots_lines_up(scripted):
    edit_doc(scripted, "1. Bends do not grow forever. [S2]\n", "")

    out = scripted.run("script", "import", "P001").json()

    assert out["lines"]["removed"] == [{"line": "seg5.l1", "text": "Bends do not grow forever."}]
    seg5 = segment(scripted, "seg5")
    assert [shot["lines"] for shot in seg5["shots"]] == [
        ["seg5.l1", "seg5.l2", "seg5.l3"], ["seg5.l4", "seg5.l5", "seg5.l6"]]
    assert seg5["lines"][0]["text"].startswith("As two bends creep") and seg5["lines"][0]["sources"] == ["S2"]


def test_a_shot_left_with_no_lines_is_dropped_and_the_new_length_and_cost_are_reported(scripted):
    edit_doc(scripted, SEG5_AI_LINES, "")
    edit_doc(scripted, "7. Our best guess: the new, straighter channel will soon bend again. [S1, S2] _(conjecture)_\n",
             "7. Our best guess: the new, straighter channel will soon bend again. [S1, S2] _(conjecture)_\n"
             "8. A river loop can pinch off during a single big flood. [S2]\n"
             "9. The water takes the shortest path and leaves the old bend behind. [S2]\n"
             "10. The old bend fills with still water and becomes a curved lake. [S2]\n")

    out = scripted.run("script", "import", "P001").json()

    seg5 = segment(scripted, "seg5")
    assert [(shot["id"], shot["kind"]) for shot in seg5["shots"]] == [("seg5.shot1", "stock")]
    assert seg5["shots"][0]["lines"] == [f"seg5.l{n}" for n in range(1, 7)]
    assert [item["shot"] for item in out["shots_dropped"]] == ["seg5.shot1"]
    assert out["shots_dropped"][0]["kind"] == "ai"
    assert [item["line"] for item in out["lines"]["removed"]] == ["seg5.l1", "seg5.l2", "seg5.l3", "seg5.l4"]
    assert [item["line"] for item in out["lines"]["added"]] == ["seg5.l4", "seg5.l5", "seg5.l6"]
    assert out["new_flags"] == []
    assert out["before"] == {"estimated_seconds": 293.6, "expected_usd": 20.4}
    assert out["estimated_seconds"] == 287.2  # 718 words at 150 words/min
    assert out["cost"]["expected_usd"] == 0.0 and out["cost"]["ai_seconds"] == 0.0


def test_an_edit_that_breaks_the_opening_limit_is_refused_with_the_count_and_nothing_is_written(scripted):
    before = record(scripted)
    edit_doc(scripted, "2. Over the years, each bend grows and creeps sideways. [S1]",
             "2. Over many, many, many long years, each bend slowly grows and creeps sideways toward the hills. [S1]")
    edited = doc_path(scripted).read_text(encoding="utf-8")

    result = scripted.run("script", "import", "P001")

    assert result.exit_code == 1
    assert "short answer ends at about 0:32" in result.err and "75 words at most (they have 79)" in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert record(scripted) == before
    assert doc_path(scripted).read_text(encoding="utf-8") == edited  # the creator's edit stays for them to fix


def test_a_renamed_heading_becomes_the_segments_title(scripted):
    edit_doc(scripted, "#### 4 · Do plants hold the banks? · 2:57–3:40", "#### 4 · Do roots hold the banks? · 2:57–3:40")

    out = scripted.run("script", "import", "P001").json()

    assert segment(scripted, "seg4")["title"] == "Do roots hold the banks?"
    assert out["titles"] == [{"segment": "seg4", "from": "Do plants hold the banks?", "to": "Do roots hold the banks?"}]
    assert "Segment 4 (Do roots hold the banks?)" in doc_path(scripted).read_text(encoding="utf-8")


def segment_block(text: str, number: int) -> str:
    """Segment `number`'s heading and everything under it, up to the next Segment or subsection."""
    start = text.index(f"#### {number} · ")
    ends = [i for i in (text.find("\n#### ", start + 1), text.find("\n### ", start + 1)) if i != -1]
    return text[start : min(ends) + 1]


@pytest.mark.parametrize("renumber", [False, True], ids=["moved", "moved-and-renumbered"])
def test_reordered_segments_are_refused(scripted, renumber):
    before = record(scripted)
    path = doc_path(scripted)
    text = path.read_text(encoding="utf-8")
    four, five = segment_block(text, 4), segment_block(text, 5)
    if renumber:
        four, five = four.replace("#### 4 · ", "#### 5 · "), five.replace("#### 5 · ", "#### 4 · ")
    path.write_text(text.replace(segment_block(text, 4) + segment_block(text, 5), five + four), encoding="utf-8")

    result = scripted.run("script", "import", "P001")

    assert result.exit_code == 1
    assert "order" in result.err and "Nothing written." in result.err
    assert record(scripted) == before


def test_a_deleted_segment_is_refused(scripted):
    text = doc_path(scripted).read_text(encoding="utf-8")
    edit_doc(scripted, segment_block(text, 6), "")

    result = scripted.run("script", "import", "P001")

    assert result.exit_code == 1
    assert "Segment 6 (What we don't know yet) is missing" in result.err and "Nothing written." in result.err


def test_a_changed_number_keeps_only_the_tag_left_and_is_flagged_unless_a_claim_states_it(scripted):
    edit_doc(scripted, "moving hundreds of metres in ninety years. [S5]", "moving hundreds of metres in 120 years. [S5]")
    edit_doc(scripted, "8. Mapped channel line 3 shows that bend shifting toward its outer bank. [S5]",
             "8. Mapped channel line 30 shows that bend shifting toward its outer bank.")
    edit_doc(scripted, "5. Bare banks let bends move about twice as fast as banks held by roots. [S1]",
             "5. Bare banks let bends move about twice as fast as banks held by roots and grass.")

    out = scripted.run("script", "import", "P001").json()

    seg5_l6 = segment(scripted, "seg5")["lines"][5]
    assert seg5_l6["sources"] == ["S5"]
    seg3_l8 = segment(scripted, "seg3")["lines"][7]
    assert seg3_l8["sources"] == []  # its number changed, so its old tag isn't put back
    assert segment(scripted, "seg4")["lines"][4]["sources"] == ["S1"]  # reworded, same numbers: its Source stays
    flags = {flag["line"]: flag["reason"] for flag in out["new_flags"]}
    assert set(flags) == {"seg5.l6", "seg3.l8"}
    assert "120" in flags["seg5.l6"] and "S5" in flags["seg5.l6"]
    assert flags["seg3.l8"] == "Factual, but cites no Source ID from the Research Brief."


def test_a_number_a_claim_of_the_lines_sources_states_is_not_flagged(scripted):
    edit_doc(scripted, "moving hundreds of metres in ninety years. [S5]", "moving hundreds of metres in 90 years. [S5]")

    out = scripted.run("script", "import", "P001").json()

    assert out["new_flags"] == []


def test_hooks_short_questions_and_follow_ups_are_read_back(scripted):
    edit_doc(scripted, "Hook: Plants can slow a wandering river about tenfold. [S3]",
             "Hook: Plants can slow a wandering river down about tenfold. [S3]")
    edit_doc(scripted, '"How does a river cut off its own loop?"', '"How does a river cut off a loop?"')
    edit_doc(scripted, "4. Do rivers on Mars meander the same way? _(from a new idea)_",
             "4. Do rivers on Mars bend the same way? _(from a new idea)_\n"
             "5. Could we slow a river by planting its banks? _(from the disagreements)_")

    out = scripted.run("script", "import", "P001").json()

    made = record(scripted)
    hook = made["shorts"][1]["hook"]
    assert (hook["id"], hook["text"], hook["sources"]) == (
        "short2.hook", "Plants can slow a wandering river down about tenfold.", ["S3"])
    assert made["shorts"][2]["question"] == "How does a river cut off a loop?"
    assert made["follow_ups"][3:] == [
        {"question": "Do rivers on Mars bend the same way?", "drawn_from": "new"},
        {"question": "Could we slow a river by planting its banks?", "drawn_from": "disagreements"},
    ]
    assert out["lines"]["edited"] == [{"line": "short2.hook", "from": "Plants can slow a wandering river about tenfold.",
                                       "to": "Plants can slow a wandering river down about tenfold."}]
    assert out["short_questions"] == [{"short": "short3", "from": "How does a river cut off its own loop?",
                                       "to": "How does a river cut off a loop?"}]
    assert out["follow_ups"] == {
        "edited": [{"from": "Do rivers on Mars meander the same way?", "to": "Do rivers on Mars bend the same way?"}],
        "added": ["Could we slow a river by planting its banks?"],
        "removed": [],
    }


def test_an_approved_scripts_words_change_only_after_the_creator_reopens_it(scripted):
    assert scripted.run("approve-script", "P001").exit_code == 0
    edit_doc(scripted, "the strip of land between them", "the strip of ground between them")
    before = record(scripted)

    refused = scripted.run("script", "import", "P001")

    assert refused.exit_code == 1
    assert "Script Approval" in refused.err and "/reopen-script P001" in refused.err
    assert "Nothing written." in refused.err and record(scripted) == before

    assert scripted.run("reopen-script", "P001", "My wording edits").exit_code == 0
    out = scripted.run("script", "import", "P001").json()

    assert [item["line"] for item in out["lines"]["edited"]] == ["seg5.l2"]
    assert "strip of ground" in segment(scripted, "seg5")["lines"][1]["text"]


def test_a_doc_with_no_edits_writes_nothing(scripted):
    before = record(scripted)

    out = scripted.run("script", "import", "P001").json()

    assert out["changed"] is False and "Nothing written." in out["note"]
    assert record(scripted) == before


def test_a_sentence_written_outside_a_numbered_line_is_refused(scripted):
    edit_doc(scripted, "1. Plants change everything about how a river bends. [S3]\n",
             "1. Plants change everything about how a river bends. [S3]\nRoots matter most.\n")

    result = scripted.run("script", "import", "P001")

    assert result.exit_code == 1
    assert '"Roots matter most." is not a numbered line' in result.err
    assert result.err.rstrip().endswith("Nothing written.") and result.err.count("Nothing written.") == 1


def test_two_sentences_on_one_line_are_refused_by_the_script_checks(scripted):
    edit_doc(scripted, "1. Bends do not grow forever. [S2]", "1. Bends do not grow forever. They stop. [S2]")

    result = scripted.run("script", "import", "P001")

    assert result.exit_code == 1
    assert "seg5 line 1 holds more than one sentence" in result.err


def test_a_new_line_marked_as_a_conjecture_is_one(scripted):
    edit_doc(scripted, "6. Before land plants evolved,", "6. Our guess: grasses help too. [S1] _(conjecture)_\n7. Before land plants evolved,")

    scripted.run("script", "import", "P001").json()

    line = segment(scripted, "seg4")["lines"][5]
    assert (line["text"], line["sources"], line["factual"], line.get("conjecture")) == (
        "Our guess: grasses help too.", ["S1"], False, True)



def test_the_reveal_mark_is_read_back_so_a_rewritten_reveal_hook_stays_the_reveal(scripted):
    """Spec 38: `_(the Reveal)_` marks a Reveal line or Hook, as `_(conjecture)_` marks a conjecture."""
    edit_doc(scripted, "Hook: Rivers almost never run straight, and the reason is hiding in every bend. [S4] _(the Reveal)_",
             "Hook: Every bend in a river digs itself deeper. [S4] _(the Reveal)_")
    edit_doc(scripted, "6. Before land plants evolved,",
             "6. So bends feed themselves. [S1] _(the Reveal)_\n7. Before land plants evolved,")

    scripted.run("script", "import", "P001").json()

    hook = record(scripted)["shorts"][0]["hook"]
    assert (hook["text"], hook["sources"], hook.get("reveal")) == ("Every bend in a river digs itself deeper.", ["S4"], True)
    line = segment(scripted, "seg4")["lines"][5]
    assert (line["text"], line["factual"], line.get("reveal")) == ("So bends feed themselves.", True, True)


def test_a_reveal_mark_taken_off_every_line_is_refused(scripted):
    text = doc_path(scripted).read_text(encoding="utf-8")
    edit_doc(scripted, text[text.index("## Timed Script"):], text[text.index("## Timed Script"):].replace(" _(the Reveal)_", ""))

    result = scripted.run("script", "import", "P001")

    assert result.exit_code == 1
    assert "The script has no Reveal line." in result.err

OLD_HEADER = ("Script Approval is recorded only in Claude Code: run `/approve-script P001`, or say yes in the chat when "
              'asked. Writing "approved" in this doc does nothing.\n')


def header(workspace) -> str:
    text = doc_path(workspace).read_text(encoding="utf-8")
    return text[: text.index("## Ideas")]


def test_the_doc_header_says_which_part_the_creator_edits_and_that_the_rest_is_regenerated(scripted):
    note = header(scripted)

    assert note.startswith("# P001: Why do rivers meander?\n\nScript Approval is recorded only in Claude Code")
    assert "edit the script's words in `## Timed Script` only" in note
    assert "`script import P001`" in note and "regenerated, so edits there are lost" in note
    assert "/reopen-script P001" in note


def test_writing_the_script_brings_an_older_docs_header_up_to_date(scripted):
    path = doc_path(scripted)
    text = path.read_text(encoding="utf-8")
    old = text.replace(header(scripted), f"# P001: Why do rivers meander?\n\n{OLD_HEADER}\n")
    path.write_text(old, encoding="utf-8")

    assert write_script(scripted, valid_script()).exit_code == 0

    assert "`script import P001`" in header(scripted)
    assert path.read_text(encoding="utf-8").count("Script Approval is recorded only in Claude Code") == 1
