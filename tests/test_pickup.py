"""Pickup: new Ideas in the Idea Inbox become Productions or are Parked.

Claude makes the judgment calls inside the /pickup skill; these tests drive the
deterministic CLI the skill calls: `pickup list` and `pickup apply`.
"""

import io
import json

import pytest
from samples import SAMPLE_INBOX, decide_sample_ideas, handle_sample_inbox


def test_pickup_list_shows_each_new_idea_in_inbox_order(workspace):
    workspace.write_inbox(SAMPLE_INBOX)

    texts = [idea["text"] for idea in workspace.new_ideas()]

    assert texts == [
        "Why do rivers meander instead of running straight?",
        "Saw a video of sinkholes opening near the Dead Sea.\nWhat's going on there?",
        "My cat knocked over a glass today.",
    ]


def test_apply_gives_productions_sequential_codes_and_parks_with_a_reason(workspace):
    workspace.write_inbox(SAMPLE_INBOX)
    rivers, sinkholes, cat = (idea["id"] for idea in workspace.new_ideas())

    result = workspace.apply(
        {
            "productions": [
                {"question": "Why do rivers meander?", "ideas": [rivers]},
                {"question": "Why are sinkholes opening around the Dead Sea?", "ideas": [sinkholes]},
            ],
            "parked": [{"idea": cat, "reason": "Not a science question."}],
        }
    )

    assert result.exit_code == 0, result.err
    assert workspace.read_inbox() == """\
# Idea Inbox

<!-- One Idea per paragraph, with a blank line between Ideas.
     Lines starting with "> pipeline:" are written by the pipeline. -->

Why do rivers meander instead of running straight?
> pipeline: P001: Why do rivers meander?

Saw a video of sinkholes opening near the Dead Sea.
What's going on there?
> pipeline: P002: Why are sinkholes opening around the Dead Sea?

My cat knocked over a glass today.
> pipeline: Parked: Not a science question.
"""


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["LF", "CRLF"])
def test_pickup_only_adds_status_lines_and_never_changes_the_creators_text(workspace, newline):
    workspace.write_inbox(SAMPLE_INBOX, newline=newline)
    original = workspace.read_inbox()

    decide_sample_ideas(workspace)

    lines = workspace.read_inbox().splitlines(keepends=True)
    status_lines = [line for line in lines if line.startswith("> pipeline:")]
    assert len(status_lines) == 3
    assert "".join(line for line in lines if line not in status_lines) == original


def add_idea(workspace, text):
    with open(workspace.inbox, "a", encoding="utf-8", newline="") as f:
        f.write(f"\n{text}\n")


def test_rerunning_pickup_offers_only_ideas_added_since(workspace):
    handle_sample_inbox(workspace)
    add_idea(workspace, "How much water does a thunderstorm hold?")

    assert [idea["text"] for idea in workspace.new_ideas()] == ["How much water does a thunderstorm hold?"]


def test_codes_continue_from_the_last_production(workspace):
    handle_sample_inbox(workspace)
    add_idea(workspace, "How much water does a thunderstorm hold?")
    (storm,) = (idea["id"] for idea in workspace.new_ideas())

    result = workspace.apply({"productions": [{"question": "How much water is in a thunderstorm?", "ideas": [storm]}]})

    assert [p["code"] for p in result.json()["productions"]] == ["P003"]


def test_a_batch_that_leaves_a_new_idea_undecided_is_refused_naming_each_one(workspace):
    workspace.write_inbox(SAMPLE_INBOX)
    rivers, sinkholes, cat = (idea["id"] for idea in workspace.new_ideas())

    result = workspace.apply({"productions": [{"question": "Why do rivers meander?", "ideas": [rivers]}]})

    assert result.exit_code == 1
    assert "undecided" in result.err and sinkholes in result.err and cat in result.err
    assert rivers not in result.err
    assert workspace.read_inbox() == SAMPLE_INBOX
    assert workspace.run("status").json() == []


def test_applying_a_decision_for_an_already_handled_idea_is_refused(workspace):
    workspace.write_inbox("Why do rivers meander instead of running straight?\n")
    (rivers,) = (idea["id"] for idea in workspace.new_ideas())
    decision = {"productions": [{"question": "Why do rivers meander?", "ideas": [rivers]}]}
    workspace.apply(decision)
    inbox_after_first_run = workspace.read_inbox()

    second = workspace.apply(decision)

    assert second.exit_code == 1
    assert rivers in second.err
    assert workspace.read_inbox() == inbox_after_first_run


def test_an_idea_whose_status_line_was_lost_is_not_reprocessed_and_gets_it_back(workspace):
    handle_sample_inbox(workspace)
    inbox_with_status_lines = workspace.read_inbox()
    workspace.write_inbox(SAMPLE_INBOX)  # status lines gone, e.g. a crash before the Inbox was saved

    assert workspace.new_ideas() == []
    workspace.apply({})
    assert workspace.read_inbox() == inbox_with_status_lines
    assert [p["code"] for p in workspace.run("status").json()] == ["P001", "P002"]


def test_text_under_the_follow_ups_heading_is_not_an_idea(workspace):
    workspace.write_inbox(
        "# Idea Inbox\n"
        "\n"
        "Why do rivers meander?\n"
        "\n"
        "## Follow-ups\n"
        "\n"
        "P001-1: Do meanders move over time?\n"
    )

    assert [idea["text"] for idea in workspace.new_ideas()] == ["Why do rivers meander?"]


def test_decisions_can_be_piped_on_stdin(workspace, monkeypatch):
    workspace.write_inbox("Why do rivers meander instead of running straight?\n")
    (rivers,) = (idea["id"] for idea in workspace.new_ideas())
    decisions = json.dumps({"productions": [{"question": "Why do rivers meander?", "ideas": [rivers]}]})
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(decisions.encode("utf-8"))))

    result = workspace.run("pickup", "apply", "-")

    assert [p["code"] for p in result.json()["productions"]] == ["P001"]


@pytest.mark.parametrize(
    "question",
    [
        "",
        "Rivers and why they meander",
        "Why do rivers meander? And why do they flood?",
        "Why do rivers\nmeander?",
    ],
    ids=["empty", "not-a-question", "two-questions", "two-lines"],
)
def test_a_question_must_be_one_sentence_ending_in_a_question_mark(workspace, question):
    workspace.write_inbox(SAMPLE_INBOX)
    rivers = workspace.new_ideas()[0]["id"]

    result = workspace.apply({"productions": [{"question": question, "ideas": [rivers]}]})

    assert result.exit_code == 1
    assert "question" in result.err
    assert workspace.read_inbox() == SAMPLE_INBOX


@pytest.mark.parametrize("reason", ["", "Not answerable from evidence.\nAlso vague."], ids=["empty", "two-lines"])
def test_a_parked_reason_must_be_one_line(workspace, reason):
    workspace.write_inbox(SAMPLE_INBOX)
    cat = workspace.new_ideas()[2]["id"]

    result = workspace.apply({"parked": [{"idea": cat, "reason": reason}]})

    assert result.exit_code == 1
    assert "reason" in result.err
    assert workspace.read_inbox() == SAMPLE_INBOX


def test_an_idea_cannot_be_both_parked_and_a_production(workspace):
    workspace.write_inbox(SAMPLE_INBOX)
    rivers = workspace.new_ideas()[0]["id"]

    result = workspace.apply(
        {
            "productions": [{"question": "Why do rivers meander?", "ideas": [rivers]}],
            "parked": [{"idea": rivers, "reason": "Too broad."}],
        }
    )

    assert result.exit_code == 1
    assert rivers in result.err
    assert workspace.read_inbox() == SAMPLE_INBOX


def test_a_note_holding_several_questions_becomes_several_productions_on_one_status_line(workspace):
    workspace.write_inbox("Why is the ocean salty? And why isn't rain?\n")
    (note,) = (idea["id"] for idea in workspace.new_ideas())

    workspace.apply(
        {
            "productions": [
                {"question": "Why is the ocean salty?", "ideas": [note]},
                {"question": "Why is rain fresh water?", "ideas": [note]},
            ]
        }
    )

    assert workspace.read_inbox() == (
        "Why is the ocean salty? And why isn't rain?\n"
        "> pipeline: P001: Why is the ocean salty? | P002: Why is rain fresh water?\n"
    )


def test_related_ideas_merge_into_one_production(workspace):
    workspace.write_inbox(
        "Where does the Colorado River actually end?\n"
        "\n"
        "Read that the Colorado doesn't reach the sea anymore\n"
    )
    first, second = (idea["id"] for idea in workspace.new_ideas())

    result = workspace.apply(
        {"productions": [{"question": "Why doesn't the Colorado River reach the sea?", "ideas": [first, second]}]}
    )

    assert [p["code"] for p in result.json()["productions"]] == ["P001"]
    assert workspace.read_inbox() == (
        "Where does the Colorado River actually end?\n"
        "> pipeline: P001: Why doesn't the Colorado River reach the sea? (merged from 2 Ideas)\n"
        "\n"
        "Read that the Colorado doesn't reach the sea anymore\n"
        "> pipeline: P001: Why doesn't the Colorado River reach the sea? (merged from 2 Ideas)\n"
    )
