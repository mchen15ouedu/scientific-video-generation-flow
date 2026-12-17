"""The Timed Script: `script write P### <script.json>` checks Claude's script against
the channel format, the Research Brief and the Style Guide gate, estimates its
length and cost, and writes it as timed-script.json (which later stages read) and
into the Production Doc (which the creator reviews).
"""

import json

import pytest
from samples import doc_of, sections
from research_samples import valid_brief
from script_samples import approve_style_guide, filler, line, researched_p001, valid_script, write_file, write_script


@pytest.fixture
def ready(workspace, openalex):
    """P001 has its Research Brief, and the creator approved the Style Guide."""
    researched_p001(workspace, openalex)
    approve_style_guide(workspace)
    return workspace


def timed_script_json(workspace, code="P001") -> dict:
    return json.loads((workspace.content / "productions" / code / "timed-script.json").read_text(encoding="utf-8"))


def timed_script_section(workspace, code="P001") -> str:
    return sections(doc_of(workspace, code))["Timed Script"]


def test_a_valid_timed_script_is_recorded_and_replaces_only_its_placeholder(ready):
    before = sections(doc_of(ready, "P001"))

    result = write_script(ready, valid_script())

    assert result.exit_code == 0, result.err
    after = sections(doc_of(ready, "P001"))
    assert list(after) == ["Ideas", "Research Brief", "Timed Script"]
    assert after["Ideas"] == before["Ideas"]
    assert after["Research Brief"] == before["Research Brief"]
    assert not after["Timed Script"].startswith("_Placeholder:")
    assert timed_script_json(ready)["estimated_seconds"] == 293.6
    recorded = ready.run("status", "P001").json()["script"]
    assert (recorded["seconds"], recorded["flagged"]) == (293.6, 0)


def segment(script, sid):
    return next(s for s in script["segments"] if s["id"] == sid)


# Structure and order.


def no_short_answer(script):
    script["segments"].pop(1)


def evidence_before_the_short_answer(script):
    seg = script["segments"]
    seg[1]["role"], seg[2]["role"] = "evidence", "short-answer"


def only_one_evidence_segment(script):
    del script["segments"][3:5]
    for n, seg in enumerate(script["segments"], 1):
        seg["id"] = f"seg{n}"


def no_what_we_dont_know(script):
    segment(script, "seg6")["role"] = "evidence"


def tease_not_last(script):
    seg = script["segments"]
    seg[5]["role"], seg[6]["role"] = "follow-up-tease", "what-we-dont-know"


def unknown_role(script):
    segment(script, "seg3")["role"] = "conclusion"


def segment_ids_out_of_order(script):
    segment(script, "seg4")["id"] = "seg9"


def opening_question_asks_nothing(script):
    segment(script, "seg1")["lines"][0]["text"] = "Rivers wander back and forth across the land."


# Length, at 150 words/min.


def under_four_minutes(script):
    segment(script, "seg3")["lines"][5:17] = []  # 734 - 144 = 590 words: 3:56


def over_seven_minutes(script):
    segment(script, "seg3")["lines"] += filler(27, start=26)  # 734 + 324 = 1058 words: 7:03


def short_answer_ends_after_30_seconds(script):
    segment(script, "seg2")["lines"].insert(1, line("Sand is made of tiny grains of rock.", "S4"))  # 80 words: 0:32


# Sources.


def line_cites_an_unknown_source(script):
    segment(script, "seg3")["lines"][1]["sources"] = ["S4", "S9"]


def line_cites_a_news_peg(script):
    segment(script, "seg2")["lines"][0]["sources"] = ["N1"]


def hook_cites_an_unknown_source(script):
    script["shorts"][1]["hook"]["sources"] = ["S12"]


def two_sentences_on_one_line(script):
    segment(script, "seg4")["lines"][2]["text"] = "Roots hold the soil together. So the outer bank wears away slowly."


# Visual direction.


def segment_without_visual_direction(script):
    segment(script, "seg4")["shots"] = []


def unknown_shot_kind(script):
    segment(script, "seg7")["shots"][0]["kind"] = "b-roll"


def chart_without_its_source(script):
    del segment(script, "seg3")["shots"][0]["source"]


def map_from_a_source_not_in_the_brief(script):
    segment(script, "seg1")["shots"][0]["source"] = "S8"


def shots_leave_a_line_uncovered(script):
    segment(script, "seg5")["shots"][1]["lines"] = [5, 6]


def two_shots_without_their_lines(script):
    del segment(script, "seg5")["shots"][0]["lines"]


def more_than_three_minutes_of_ai_shots(script):
    for sid in ("seg3", "seg4"):  # 148.4 s + 42.8 s, plus seg5's 20.4 s
        segment(script, sid)["shots"][0] = {"kind": "ai", "direction": "Stylised river animation, clearly illustrated."}


# Shorts and Hooks.


def two_shorts(script):
    script["shorts"].pop()


def short_1_skips_the_short_answer(script):
    script["shorts"][0]["segments"] = ["seg1"]


def short_built_from_the_tease(script):
    script["shorts"][2]["segments"] = ["seg7"]


def shorts_2_and_3_share_a_segment(script):
    script["shorts"][2]["segments"] = ["seg4"]


def short_built_from_a_missing_segment(script):
    script["shorts"][1]["segments"] = ["seg12"]


def short_without_its_small_question(script):
    del script["shorts"][2]["question"]


def short_question_not_a_question(script):
    script["shorts"][1]["question"] = "Plants slow rivers down."


def hook_on_two_sentences(script):
    script["shorts"][0]["hook"]["text"] = "Rivers bend. Here is why."


def short_under_30_seconds(script):
    segment(script, "seg5")["lines"][4:6] = []  # Short 3: 12 + 62 words, 29.6 s
    segment(script, "seg5")["shots"][1]["lines"] = [5]


def short_over_60_seconds(script):
    segment(script, "seg4")["lines"] += filler(4)  # Short 2: 8 + 155 words, 65.2 s


# Follow-up candidates.


def three_follow_ups(script):
    script["follow_ups"].pop()


def six_follow_ups(script):
    script["follow_ups"] += [{"question": f"Is it true for river {n}?", "drawn_from": "open_questions"} for n in (1, 2)]


def follow_ups_mostly_new(script):
    script["follow_ups"][0]["drawn_from"] = "new"  # 2 of 4 from the evidence gaps: half, not most


def follow_up_not_a_question(script):
    script["follow_ups"][0]["question"] = "Floods and bends."


def follow_up_from_an_unknown_place(script):
    script["follow_ups"][1]["drawn_from"] = "my notes"


# The Reveal.


def no_reveal_line(script):
    for item in (segment(script, "seg2")["lines"][2], segment(script, "seg7")["lines"][0]):
        del item["reveal"]


def reveal_line_without_a_source(script):
    segment(script, "seg7")["lines"][0].update(sources=[], factual=False)


def reveal_hook_without_a_source(script):
    script["shorts"][0]["hook"].update(sources=[], factual=False)


def reveal_line_marked_as_a_conjecture(script):
    segment(script, "seg2")["lines"][2].update(conjecture=True, factual=False)


def no_short_opens_on_the_reveal(script):
    del script["shorts"][0]["hook"]["reveal"]


def reveal_hook_on_a_short_that_never_lands_it(script):
    del script["shorts"][0]["hook"]["reveal"]
    script["shorts"][1]["hook"]["reveal"] = True  # Short 2 covers seg4, which holds no Reveal line


def assert_refused_and_nothing_written(workspace, result, *expected_in_error):
    assert result.exit_code == 1
    for text in expected_in_error:
        assert text in result.err
    assert timed_script_section(workspace).startswith("_Placeholder:")
    assert workspace.run("status", "P001").json()["script"] is None
    assert not (workspace.content / "productions" / "P001" / "timed-script.json").exists()


@pytest.mark.parametrize(
    "change, expected_in_error",
    [
        (no_short_answer, ["Segments must run question, short-answer, two or more evidence", "found question, evidence"]),
        (evidence_before_the_short_answer, ["Segments must run", "found question, evidence, short-answer"]),
        (only_one_evidence_segment, ["two or more evidence"]),
        (no_what_we_dont_know, ["Segments must run", "evidence, follow-up-tease"]),
        (tease_not_last, ["Segments must run", "follow-up-tease, what-we-dont-know"]),
        (unknown_role, ["'conclusion'", "question, short-answer, evidence, what-we-dont-know, follow-up-tease"]),
        (segment_ids_out_of_order, ["Segment IDs must run seg1 to seg7 in order", "seg9"]),
        (opening_question_asks_nothing, ["seg1", "ask the Question"]),
        (under_four_minutes, ["3:56", "590 words", "4:00 to 7:00", "600 to 1050 words"]),
        (over_seven_minutes, ["7:03", "1058 words", "4:00 to 7:00"]),
        (short_answer_ends_after_30_seconds, ["short answer ends at about 0:32", "0:30", "75 words at most", "80"]),
        (line_cites_an_unknown_source, ["seg3 line 2", "S9", "not a Source in the Research Brief"]),
        (line_cites_a_news_peg, ["seg2 line 1", "N1", "News Peg"]),
        (hook_cites_an_unknown_source, ["Short 2 hook", "S12"]),
        (two_sentences_on_one_line, ["seg4 line 3", "more than one sentence"]),
        (segment_without_visual_direction, ["seg4", "no visual direction", "chart, map, diagram, stock, ai"]),
        (unknown_shot_kind, ["seg7 shot 1", "'b-roll'"]),
        (chart_without_its_source, ["seg3 shot 1", "dataset", "'source'"]),
        (map_from_a_source_not_in_the_brief, ["seg1 shot 1", "S8"]),
        (shots_leave_a_line_uncovered, ["seg5", "lines 1 to 7 once each"]),
        (two_shots_without_their_lines, ["seg5", "each needs 'lines'"]),
        (more_than_three_minutes_of_ai_shots, ["AI Shots cover about 212 s", "about 180 s at most"]),
        (two_shorts, ["2 Shorts", "exactly 3"]),
        (short_1_skips_the_short_answer, ["Short 1", "['seg1', 'seg2']"]),
        (short_built_from_the_tease, ["Short 3", "one evidence Segment"]),
        (shorts_2_and_3_share_a_segment, ["two different evidence Segments", "seg4"]),
        (short_built_from_a_missing_segment, ["Short 2", "seg12", "not a Segment"]),
        (short_without_its_small_question, ["Short 3", "small question"]),
        (short_question_not_a_question, ["Short 2", "small question"]),
        (hook_on_two_sentences, ["Short 1 hook", "more than one sentence"]),
        (short_under_30_seconds, ["Short 3", "29.6 s", "74 words", "30 to 60 s", "75 to 150 words"]),
        (short_over_60_seconds, ["Short 2", "65.2 s", "163 words", "30 to 60 s", "75 to 150 words"]),
        (three_follow_ups, ["3 Follow-up candidates", "4 to 5"]),
        (six_follow_ups, ["6 Follow-up candidates", "4 to 5"]),
        (follow_ups_mostly_new, ["Only 2 of 4", "What the evidence doesn't say"]),
        (follow_up_not_a_question, ["follow-up 1", "ending in '?'"]),
        (follow_up_from_an_unknown_place, ["follow-up 2", "'my notes'"]),
        (no_reveal_line, ["no Reveal line", "the Research Brief's Reveal", '"reveal": true']),
        (reveal_line_without_a_source, ["seg7 line 1", "the Reveal", "Source IDs"]),
        (reveal_hook_without_a_source, ["Short 1 hook", "the Reveal", "Source IDs"]),
        (reveal_line_marked_as_a_conjecture, ["seg2 line 3", "the Reveal", "not a conjecture"]),
        (no_short_opens_on_the_reveal, ["No Short is built on the Reveal", "Hook"]),
        (reveal_hook_on_a_short_that_never_lands_it, ["No Short is built on the Reveal", "Segment"]),
    ],
    ids=lambda value: getattr(value, "__name__", None),
)
def test_a_timed_script_that_breaks_a_rule_is_refused_and_nothing_is_written(ready, change, expected_in_error):
    script = valid_script()
    change(script)

    result = write_script(ready, script)

    assert_refused_and_nothing_written(ready, result, *expected_in_error)


@pytest.mark.parametrize(
    "script, expected_in_error",
    [
        ([], "JSON object"),
        ({**valid_script(), "summary": "Rivers bend."}, "unknown field 'summary'"),
        ({k: v for k, v in valid_script().items() if k != "shorts"}, "'shorts' is missing"),
        ({**valid_script(), "segments": "seg1, seg2"}, "'segments' must be a list"),
        ({**valid_script(), "follow_ups": ["How do floods change bends?"]}, "follow-up 1 must be a JSON object"),
    ],
    ids=["not-an-object", "unknown-field", "no-shorts", "segments-not-a-list", "follow-up-not-an-object"],
)
def test_a_timed_script_that_is_not_the_expected_shape_is_refused_with_a_clear_message(ready, script, expected_in_error):
    result = write_script(ready, script)

    assert_refused_and_nothing_written(ready, result, expected_in_error)


def test_a_factual_sentence_without_a_source_id_is_flagged_in_the_doc_not_refused(ready):
    script = valid_script()
    segment(script, "seg4")["lines"].insert(3, line("Willows are the best plants for holding a riverbank.", factual=True))

    result = write_script(ready, script)

    assert result.exit_code == 0, result.err
    text = timed_script_section(ready)
    assert "1 sentence flagged" in text
    assert (
        "- Segment 4, line 4: Willows are the best plants for holding a riverbank. "
        "_Factual, but cites no Source ID from the Research Brief._"
    ) in text
    assert "4. Willows are the best plants for holding a riverbank. **[Flagged: no Source]**" in text
    assert ready.run("status", "P001").json()["script"]["flagged"] == 1


def test_a_sentence_with_a_number_but_no_source_id_is_flagged_even_if_not_marked_factual(ready):
    script = valid_script()
    segment(script, "seg7")["shots"][0]["direction"] = "Floodwater over a riverbank."
    script["shorts"][1]["hook"] = line("About 90 percent of rivers bend, and here is why.")

    write_script(ready, script)

    assert timed_script_json(ready)["flags"] == [
        {
            "line": "short2.hook",
            "text": "About 90 percent of rivers bend, and here is why.",
            "reason": "Has a number but cites no Source ID; if it states a fact, cite the Source.",
        }
    ]


# Conjectures: a third kind of line, besides fact and plain narration.


def test_a_conjecture_is_recorded_as_its_own_kind_of_line_with_the_sources_it_rests_on(ready):
    result = write_script(ready, valid_script())

    assert result.exit_code == 0, result.err
    seg4 = timed_script_json(ready)["segments"][3]
    assert seg4["lines"][6] == {
        "id": "seg4.l7",
        "text": "Our conjecture: the tall trees along a riverbank are quietly holding that river's shape in place, "
                "year after year.",
        "factual": False, "conjecture": True, "sources": ["S1", "S3"], "words": 19,
    }
    assert "conjecture" not in seg4["lines"][0]
    assert (
        "7. Our conjecture: the tall trees along a riverbank are quietly holding that river's shape in place, "
        "year after year. [S1, S3] _(conjecture)_\n"
    ) in timed_script_section(ready)


def test_a_conjecture_line_with_no_source_is_flagged(ready):
    script = valid_script()
    segment(script, "seg5")["lines"][6]["sources"] = []

    result = write_script(ready, script)

    assert result.exit_code == 0, result.err
    assert timed_script_json(ready)["flags"] == [{
        "line": "seg5.l7",
        "text": "Our best guess: the new, straighter channel will soon bend again.",
        "reason": "A conjecture, but it cites no Source ID for the evidence it rests on.",
    }]
    assert ("7. Our best guess: the new, straighter channel will soon bend again. _(conjecture)_ "
            "**[Flagged: no Source]**") in timed_script_section(ready)


def test_a_conjecture_line_with_no_marker_is_flagged(ready):
    script = valid_script()
    segment(script, "seg3")["lines"][-1]["text"] = "The faster the outside water runs, the faster the bends all grow."

    write_script(ready, script)

    [flag] = timed_script_json(ready)["flags"]
    assert flag["line"] == "seg3.l30"
    assert flag["reason"] == (
        "A conjecture, but nothing marks it as one: say so, as in \"Our conjecture: ...\" or \"Our best guess: ...\"."
    )
    assert "**[Flagged: no marker]**" in timed_script_section(ready)


def test_a_conjecture_is_not_a_fact(ready):
    script = valid_script()
    segment(script, "seg4")["lines"][6]["factual"] = True

    result = write_script(ready, script)

    assert_refused_and_nothing_written(ready, result, "seg4 line 7", "a conjecture isn't a fact", "factual")


# The Reveal: the belief a viewer likely holds, corrected by the evidence, called back at the close.


def test_the_reveal_lines_are_recorded_with_their_sources_and_labelled_in_the_doc(ready):
    result = write_script(ready, valid_script())

    assert result.exit_code == 0, result.err
    record = timed_script_json(ready)
    assert record["segments"][1]["lines"][2] == {
        "id": "seg2.l3", "text": "So a river bends because every bend keeps making itself bigger.",
        "factual": True, "reveal": True, "sources": ["S1", "S4"], "words": 11,
    }
    assert "reveal" not in record["segments"][1]["lines"][0]
    assert record["shorts"][0]["hook"]["reveal"] is True
    text = timed_script_section(ready)
    assert "3. So a river bends because every bend keeps making itself bigger. [S1, S4] _(the Reveal)_\n" in text
    assert "   Hook: Rivers almost never run straight, and the reason is hiding in every bend. [S4] _(the Reveal)_\n" in (
        text
    )


def test_a_script_that_never_calls_back_to_the_reveal_in_its_closing_segment_is_flagged(ready):
    script = valid_script()
    del segment(script, "seg7")["lines"][0]["reveal"]

    result = write_script(ready, script)

    assert result.exit_code == 0, result.err
    assert timed_script_json(ready)["flags"] == [{
        "segment": "seg7",
        "text": "Coming up next",
        "reason": "The closing Segment never comes back to the Reveal: close on it, in a line marked \"reveal\": true.",
    }]
    text = timed_script_section(ready)
    assert "1 Segment flagged" in text
    assert "- Segment 7: Coming up next _The closing Segment never comes back to the Reveal" in text


def found_no_reveal(workspace):
    """Research found no Reveal for P001 and said why (written over the sample brief, before any script)."""
    brief = valid_brief()
    link = brief["chain"][4]
    del link["belief"], link["correction"]
    link["no_reveal"] = "The Sources agree with what a viewer would assume about bends."
    result = workspace.run("research", "write", "P001", write_file(workspace, "brief.json", json.dumps(brief)))
    assert result.exit_code == 0, result.err


def without_reveal_marks(script):
    for item in [*(item for s in script["segments"] for item in s["lines"]), *(s["hook"] for s in script["shorts"])]:
        item.pop("reveal", None)
    return script


def test_when_research_found_no_reveal_the_script_has_none_and_is_flagged_for_the_creator_to_decide(ready):
    found_no_reveal(ready)

    result = write_script(ready, without_reveal_marks(valid_script()))

    assert result.exit_code == 0, result.err
    assert timed_script_json(ready)["flags"] == [{
        "script": "P001",
        "text": "The Sources agree with what a viewer would assume about bends.",
        "reason": "The Research Brief found no Reveal, so the script has none. You decide whether to go ahead "
                  "without one: approve it as it is, or ask for more research.",
    }]
    text = timed_script_section(ready)
    assert "no Reveal (yours to decide), no sentences flagged" in text
    assert ("**No Reveal.** The Sources agree with what a viewer would assume about bends. _The Research Brief found "
            "no Reveal, so the script has none. You decide whether to go ahead without one") in text
    assert ready.run("status", "P001").json()["script"]["flagged"] == 1


def test_a_line_saying_what_most_people_think_with_no_source_is_flagged(ready):
    script = valid_script()
    segment(script, "seg1")["lines"][1] = line("Most people think rivers bend to dodge the rocks in their way.")

    result = write_script(ready, script)

    assert result.exit_code == 0, result.err
    assert timed_script_json(ready)["flags"] == [{
        "line": "seg1.l2",
        "text": "Most people think rivers bend to dodge the rocks in their way.",
        "reason": "Says what most people think, with no Source: frame it as the viewer's own assumption "
                  "(\"you'd think ...\"), or cite the survey that shows it.",
    }]


def test_when_research_found_no_reveal_no_line_is_marked_as_one(ready):
    found_no_reveal(ready)

    result = write_script(ready, valid_script())

    assert_refused_and_nothing_written(ready, result, "found no Reveal", "The Sources agree", '"reveal": true')


# The chain of questions: each evidence Segment asks one in its title and ends on a conjecture.


def test_an_evidence_segment_whose_title_is_not_a_question_is_flagged(ready):
    script = valid_script()
    segment(script, "seg4")["title"] = "Plants hold the banks"

    result = write_script(ready, script)

    assert result.exit_code == 0, result.err
    assert timed_script_json(ready)["flags"] == [{
        "segment": "seg4",
        "text": "Plants hold the banks",
        "reason": "An evidence Segment's title is the question it answers, but this one doesn't end in '?'.",
    }]
    text = timed_script_section(ready)
    assert "1 Segment flagged" in text
    assert ("- Segment 4: Plants hold the banks _An evidence Segment's title is the question it answers, "
            "but this one doesn't end in '?'._") in text
    assert ready.run("status", "P001").json()["script"]["flagged"] == 1


def test_an_evidence_segment_with_no_conjecture_is_flagged(ready):
    script = valid_script()
    segment(script, "seg5")["lines"][6] = line("Then the new, straighter channel starts to bend all over again.", "S1")

    write_script(ready, script)

    assert timed_script_json(ready)["flags"] == [{
        "segment": "seg5",
        "text": "Why do loops cut themselves off?",
        "reason": "An evidence Segment ends on a marked conjecture, but this one has none.",
    }]


def test_an_evidence_segment_marked_as_evidence_only_needs_no_conjecture_and_is_reported(ready):
    script = valid_script()
    segment(script, "seg5")["lines"][6] = line("Then the new, straighter channel starts to bend all over again.", "S1")
    segment(script, "seg5")["evidence"] = True

    result = write_script(ready, script)

    assert result.exit_code == 0, result.err
    record = timed_script_json(ready)
    assert record["flags"] == []
    assert record["segments"][4]["evidence"] is True and "evidence" not in record["segments"][3]
    assert result.json()["evidence_only"] == ["seg5"]
    assert "_Evidence · evidence only, no conjecture · 92 words_" in timed_script_section(ready)


@pytest.mark.parametrize(
    "change, expected_in_error",
    [
        (lambda script: segment(script, "seg4").update(evidence=True), ["seg4", "has a conjecture", "'evidence'"]),
        (lambda script: segment(script, "seg2").update(evidence=True), ["seg2", "only an evidence Segment"]),
    ],
    ids=["evidence-only-but-has-a-conjecture", "evidence-only-on-the-short-answer"],
)
def test_evidence_only_marks_an_evidence_segment_without_a_conjecture_and_nothing_else(ready, change, expected_in_error):
    script = valid_script()
    change(script)

    result = write_script(ready, script)

    assert_refused_and_nothing_written(ready, result, *expected_in_error)


def test_the_doc_shows_the_chain_of_questions_at_a_glance_before_the_segments(ready):
    script = valid_script()
    segment(script, "seg5")["lines"][6] = line("Then the new, straighter channel starts to bend all over again.", "S1")
    segment(script, "seg5")["evidence"] = True

    write_script(ready, script)

    text = timed_script_section(ready)
    assert (
        "### The question chain\n"
        "\n"
        "_Each evidence Segment asks the question the last answer raised and ends on a conjecture the evidence "
        "supports._\n"
        "\n"
        "- **3 · Why does the outer bank wear away?** Our guess: the faster the outside water runs, the faster bends "
        "grow. [S4]\n"
        "- **4 · Do plants hold the banks?** Our conjecture: the tall trees along a riverbank are quietly holding that "
        "river's shape in place, year after year. [S1, S3]\n"
        "- **5 · Why do loops cut themselves off?** _Evidence only, no conjecture._\n"
    ) in text
    assert text.index("### The question chain") < text.index("### Segments")


def test_each_segment_shows_its_target_times_visual_direction_and_the_source_ids_of_each_sentence(ready):
    write_script(ready, valid_script())

    text = timed_script_section(ready)

    assert (
        "#### 1 · Why do rivers bend? · 0:00–0:12\n"
        "\n"
        "_The Question · 30 words_\n"
        "\n"
        "- Visual: Map from S5: Satellite view of the lower Mississippi's loops, slowly zooming out.\n"
        "\n"
        "1. Why do rivers wander back and forth across the land instead of running straight to the sea?\n"
        "2. I study rivers for a living, and this question still makes me curious.\n"
    ) in text
    assert (
        "#### 2 · The short answer · 0:12–0:29\n"
        "\n"
        "_Short answer · 42 words_\n"
        "\n"
        "- Visual: Diagram: Animated cross-section of a bend: fast water outside, sand settling inside.\n"
        "\n"
        "1. Water runs fastest on the outside of a bend, so it wears that bank away while sand piles up on the inside. [S4]\n"
        "2. Over the years, each bend grows and creeps sideways. [S1]\n"
        "3. So a river bends because every bend keeps making itself bigger. [S1, S4] _(the Reveal)_\n"
    ) in text
    assert (
        "- Visual: lines 1–4 · AI Shot: Stylised animation of a river loop pinching off into an oxbow lake; "
        "clearly illustrated, not real footage.\n"
        "- Visual: lines 5–7 · Stock footage: Drone footage of an oxbow lake beside a winding river.\n"
    ) in text
    assert "_What we don't know yet · 48 words_" in text
    assert "_Follow-up tease · 44 words_" in text


def test_the_summary_line_gives_the_length_and_the_default_pace_until_one_is_measured(ready):
    write_script(ready, valid_script())

    assert "Estimated length 4:54 (734 words at 150 words/min, a default pace until yours is measured)." in (
        timed_script_section(ready)
    )


def test_a_measured_pace_sets_the_length_estimate(ready):
    (ready.content / "speaking-pace.json").write_text(json.dumps({"words_per_minute": 160}), encoding="utf-8")

    write_script(ready, valid_script())

    assert "Estimated length 4:35 (734 words at 160 words/min, your measured pace)." in timed_script_section(ready)
    assert timed_script_json(ready)["pace"] == {"words_per_minute": 160, "measured": True}


def test_the_hooks_for_the_three_shorts_come_after_the_segments_with_the_segments_each_short_uses(ready):
    write_script(ready, valid_script())

    text = timed_script_section(ready)

    hooks = text[text.index("### Hooks for the Shorts"):]
    assert text.index("### Hooks for the Shorts") > text.index("#### 7 · Coming up next")
    assert (
        "1. **Short 1** · Segments 1 (Why do rivers bend?), 2 (The short answer) · \"Why do rivers meander?\" "
        "· about 0:34\n"
        "   Hook: Rivers almost never run straight, and the reason is hiding in every bend. [S4] _(the Reveal)_\n"
        "2. **Short 2** · Segment 4 (Do plants hold the banks?) · \"How much do plants slow a river down?\" "
        "· about 0:46\n"
        "   Hook: Plants can slow a wandering river about tenfold. [S3]\n"
        "3. **Short 3** · Segment 5 (Why do loops cut themselves off?) · \"How does a river cut off its own loop?\" "
        "· about 0:42\n"
        "   Hook: Sometimes a river takes a shortcut and leaves a whole lake behind. [S2]\n"
    ) in hooks


def test_follow_up_candidates_are_listed_for_the_creator_to_keep_rewrite_or_replace(ready):
    write_script(ready, valid_script())

    text = timed_script_section(ready)

    follow_ups = text[text.index("### Follow-up candidates"):text.index("### Cost estimate")]
    assert "Keep, rewrite or replace each one." in follow_ups
    assert "only when you confirm it" in follow_ups
    assert "1. How will bigger floods change how fast river bends move? _(from the open questions)_" in follow_ups
    assert "4. Do rivers on Mars meander the same way? _(from a new idea)_" in follow_ups


def test_the_cost_estimate_prices_each_planned_shot_next_to_the_timed_script(ready):
    write_script(ready, valid_script())

    text = timed_script_section(ready)

    cost = text[text.index("### Cost estimate"):]
    assert "| seg5.shot1 | 5 · Why do loops cut themselves off? | AI Shot | 20.4 | $20.40 |" in cost
    assert "| seg5.shot2 | 5 · Why do loops cut themselves off? | Stock footage | 16.4 | $0.00 |" in cost
    assert "| seg3.shot1 | 3 · Why does the outer bank wear away? | Chart | 148.4 | $0.00 |" in cost
    assert "**Expected: $20.40.** Up to $61.20 if every AI Shot is regenerated 2 times." in cost
    assert "AI Shots: 20.4 s of the 180 s allowed" in cost
    assert "not yet checked against Higgsfield's prices" in cost


def test_the_cost_estimate_is_recorded_for_later_stages(ready):
    result = write_script(ready, valid_script())

    cost = timed_script_json(ready)["cost"]
    assert (cost["ai_seconds"], cost["expected_usd"], cost["worst_case_usd"]) == (20.4, 20.40, 61.20)
    assert result.json()["cost"] == {"ai_seconds": 20.4, "expected_usd": 20.40, "worst_case_usd": 61.20}


def test_later_stages_get_stable_ids_and_target_times_for_every_segment_line_shot_short_and_hook(ready):
    write_script(ready, valid_script())

    record = timed_script_json(ready)

    seg5 = record["segments"][4]
    assert (record["schema"], record["code"], record["question"]) == (1, "P001", "Why do rivers meander?")
    assert [s["id"] for s in record["segments"]] == [f"seg{n}" for n in range(1, 8)]
    assert (seg5["role"], seg5["title"], seg5["words"]) == ("evidence", "Why do loops cut themselves off?", 92)
    assert seg5["lines"][0] == {"id": "seg5.l1", "text": "Bends do not grow forever.", "factual": True,
                                "sources": ["S2"], "words": 5}
    assert seg5["shots"][0]["id"] == "seg5.shot1"
    assert seg5["shots"][0]["lines"] == ["seg5.l1", "seg5.l2", "seg5.l3", "seg5.l4"]
    assert (seg5["shots"][0]["kind"], seg5["shots"][0]["estimated_seconds"]) == ("ai", 20.4)
    assert record["segments"][2]["shots"][0]["source"] == "S5"
    assert [(s["start"], s["end"]) for s in record["segments"][:2]] == [(0.0, 12.0), (12.0, 28.8)]
    assert record["shorts"][1]["id"] == "short2"
    assert record["shorts"][1]["segments"] == ["seg4"]
    assert record["shorts"][1]["question"] == "How much do plants slow a river down?"
    assert record["shorts"][1]["hook"]["id"] == "short2.hook"
    assert record["shorts"][0]["estimated_seconds"] == 34.0
    assert record["follow_ups"][2] == {"question": "Why do studies disagree on how much plants slow rivers?",
                                       "drawn_from": "disagreements"}


def test_the_record_names_the_style_guide_text_it_followed(ready):
    approval = json.loads((ready.content / "registry.json").read_text(encoding="utf-8"))["style_guide_approval"]

    write_script(ready, valid_script())

    assert timed_script_json(ready)["style_guide"] == {"approved": approval["at"], "sha256": approval["sha256"]}


def test_rewriting_the_timed_script_before_script_approval_replaces_it(ready):
    write_script(ready, valid_script())
    revised = valid_script()
    segment(revised, "seg1")["title"] = "Why don't rivers run straight?"

    result = write_script(ready, revised)

    assert result.exit_code == 0, result.err
    text = timed_script_section(ready)
    assert "#### 1 · Why don't rivers run straight?" in text
    assert "Why do rivers bend?" not in text
    assert text.count("### Segments") == 1


def test_after_script_approval_the_timed_script_cannot_be_rewritten(ready):
    write_script(ready, valid_script())
    ready.run("approve-script", "P001")
    approved = doc_of(ready, "P001")

    result = write_script(ready, valid_script())

    assert result.exit_code == 1
    assert "Script Approval" in result.err
    assert doc_of(ready, "P001") == approved


def test_a_style_guide_edited_after_approval_stops_the_timed_script(ready):
    guide = ready.content / "style-guide.md"
    guide.write_text(guide.read_text(encoding="utf-8") + "\nAlways mention Lake Thunderbird.\n", encoding="utf-8")

    result = write_script(ready, valid_script())

    assert_refused_and_nothing_written(ready, result, "changed after it was approved", "/approve-style-guide")


def test_a_line_must_say_whether_it_is_factual(ready):
    script = valid_script()
    del segment(script, "seg3")["lines"][0]["factual"]

    result = write_script(ready, script)

    assert_refused_and_nothing_written(ready, result, "seg3 line 1: 'factual' is missing")
