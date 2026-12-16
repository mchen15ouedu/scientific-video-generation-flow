"""The script stage: `script prepare P###` checks a Production is ready for its Timed
Script and gives Claude the length budgets; `script write` checks and records it.

A Timed Script needs a written Research Brief (not a Parked Question) and the
creator's approved Style Guide.
"""

import json

import pytest
from script_samples import (
    approve_style_guide,
    draft_style_guide,
    researched_p001,
    style_guide_path,
    valid_script,
    write_script,
)


@pytest.fixture
def ready(workspace, openalex):
    """P001 has its Research Brief, and the creator approved the Style Guide."""
    researched_p001(workspace, openalex)
    approve_style_guide(workspace)
    return workspace


def test_prepare_gives_the_word_budgets_at_the_default_pace_until_one_is_measured(ready):
    plan = ready.run("script", "prepare", "P001").json()

    assert plan["question"] == "Why do rivers meander?"
    assert (plan["pace"]["words_per_minute"], plan["pace"]["measured"]) == (150, False)
    assert plan["pace"]["from"] == f"the default pace in {ready.root / 'estimates.toml'}"
    assert plan["words"] == {
        "master_min": 600,  # 4 min at 150 words/min
        "master_max": 1050,  # 7 min
        "question_and_short_answer_max": 75,  # the short answer ends by 0:30
        "ai_shots_max": 450,  # about 3 min of AI Shots per Production
        "short_min": 75,  # each Short, Hook plus Segments, runs 30 to 60 s
        "short_max": 150,
    }
    assert plan["brief"].endswith("research-brief.json")
    assert plan["style_guide"] == str(style_guide_path(ready))


def test_once_the_creators_pace_is_measured_the_budgets_use_it(ready):
    (ready.content / "speaking-pace.json").write_text(
        json.dumps({"words_per_minute": 120, "measured": "2026-12-03T10:00:00-06:00", "production": "P001"}),
        encoding="utf-8",
    )

    plan = ready.run("script", "prepare", "P001").json()

    assert (plan["pace"]["words_per_minute"], plan["pace"]["measured"]) == (120, True)
    assert "warning" not in plan["pace"]
    assert plan["words"]["master_min"] == 480
    assert plan["words"]["master_max"] == 840
    assert plan["words"]["question_and_short_answer_max"] == 60
    assert not (ready.content / "pace-sample.md").exists()


# The pace: which one was used, and a warning on the default (spec 44).


def test_with_no_measured_pace_prepare_warns_and_asks_for_a_pace_sample(ready):
    plan = ready.run("script", "prepare", "P001").json()

    sheet = ready.content / "pace-sample.md"
    warning = plan["pace"]["warning"]
    assert "default" in warning and "150 words/min" in warning
    assert str(sheet) in warning and str(ready.media / "narration-drop") in warning and "pace-sample" in warning
    assert sheet.exists() and (ready.media / "narration-drop").is_dir()


def test_write_says_which_pace_timed_the_script_and_warns_on_the_default(ready):
    out = write_script(ready, valid_script()).json()

    assert (out["pace"]["words_per_minute"], out["pace"]["measured"]) == (150, False)
    assert out["pace"]["from"] == f"the default pace in {ready.root / 'estimates.toml'}"
    assert "default" in out["pace"]["warning"] and str(ready.content / "pace-sample.md") in out["pace"]["warning"]
    assert not (ready.media / "narration-drop").exists()  # only `prepare` writes the sheet, and creates the Drop


def test_write_names_the_measured_pace_and_does_not_warn(ready):
    (ready.content / "speaking-pace.json").write_text(
        json.dumps({"words_per_minute": 160, "productions": {"P001": {"words": 800, "seconds": 300.0}}}),
        encoding="utf-8",
    )

    out = write_script(ready, valid_script()).json()

    assert out["pace"] == {"words_per_minute": 160, "measured": True, "from": "your Narration of P001"}


def test_until_the_creator_approves_the_style_guide_no_timed_script_is_written(workspace, openalex):
    researched_p001(workspace, openalex)
    draft_style_guide(workspace)

    result = workspace.run("script", "prepare", "P001")

    assert result.exit_code == 1
    assert "/approve-style-guide" in result.err


def test_a_parked_question_gets_no_timed_script(ready):
    ready.run("research", "park", "P001", "Too few studies measure this.")

    result = ready.run("script", "prepare", "P001")

    assert result.exit_code == 1
    assert "Parked" in result.err and "Too few studies measure this." in result.err


def test_a_production_without_a_research_brief_gets_no_timed_script(ready):
    result = ready.run("script", "prepare", "P002")

    assert result.exit_code == 1
    assert "no Research Brief" in result.err and "/research" in result.err


def test_the_shipped_estimates_config_is_used_by_default(ready, monkeypatch):
    monkeypatch.delenv("MEDIA_PIPELINE_ESTIMATES")

    plan = ready.run("script", "prepare", "P001").json()

    assert plan["pace"]["measured"] is False
    assert plan["words"]["master_max"] > plan["words"]["master_min"] > 0


@pytest.mark.parametrize(
    "config, expected_in_error",
    [
        ("[pace]\ndefault_words_per_minute = 150\n", "[costs] is missing"),
        ("[pace]\ndefault_words_per_minute = 'fast'\n[costs]\n", "default_words_per_minute is missing or not a number"),
        ("not = valid = toml", "not valid TOML"),
    ],
    ids=["no-costs", "pace-not-a-number", "not-toml"],
)
def test_a_broken_estimates_config_is_reported_by_name(ready, monkeypatch, config, expected_in_error):
    path = ready.root / "broken.toml"
    path.write_text(config, encoding="utf-8")
    monkeypatch.setenv("MEDIA_PIPELINE_ESTIMATES", str(path))

    result = ready.run("script", "prepare", "P001")

    assert result.exit_code == 1
    assert expected_in_error in result.err and "broken.toml" in result.err


def test_an_implausible_measured_pace_is_refused_rather_than_used(ready):
    (ready.content / "speaking-pace.json").write_text(json.dumps({"words_per_minute": 900}), encoding="utf-8")

    result = ready.run("script", "prepare", "P001")

    assert result.exit_code == 1
    assert "speaking-pace.json" in result.err and "900" in result.err


def test_after_script_approval_the_timed_script_cannot_change(ready):
    assert write_script(ready, valid_script()).exit_code == 0
    assert ready.run("approve-script", "P001").exit_code == 0

    result = ready.run("script", "prepare", "P001")

    assert result.exit_code == 1
    assert "Script Approval" in result.err
