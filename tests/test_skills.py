"""Guards on the stage skills in .claude/skills/ (ADR 0001, ADR 0003)."""

import fnmatch
import re
from pathlib import Path

import pytest

from media_pipeline.cli import main

SKILLS = Path(__file__).resolve().parent.parent / ".claude" / "skills"
CLI = "C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline "


def frontmatter(skill: str) -> dict[str, str]:
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert match, f"{skill}/SKILL.md has no frontmatter"
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def all_skills() -> list[str]:
    return sorted(path.parent.name for path in SKILLS.glob("*/SKILL.md"))


def creator_only(skill: str) -> bool:
    return frontmatter(skill).get("disable-model-invocation", "false") == "true"


def cli_patterns(skill: str) -> list[str]:
    """The CLI commands a skill's allowed-tools pre-approve, as Bash glob patterns after `-m media_pipeline `."""
    rules = re.findall(r"Bash\(([^)]*)\)", frontmatter(skill).get("allowed-tools", ""))
    return [rule.removeprefix(CLI) for rule in rules if rule.startswith(CLI)]


def approval_commands() -> list[str]:
    """What each Gate skill (creator-only) runs, made concrete: the commands that record an approval."""
    return [pattern.replace("*", "P001") for skill in all_skills() if creator_only(skill)
            for pattern in cli_patterns(skill)]


def test_approve_script_skill_can_only_be_run_by_the_creator():
    assert creator_only("approve-script")


def test_approve_style_guide_skill_can_only_be_run_by_the_creator():
    assert creator_only("approve-style-guide")


def test_reopen_script_skill_can_only_be_run_by_the_creator():
    assert creator_only("reopen-script")


def test_adopt_wording_skill_can_only_be_run_by_the_creator():
    assert creator_only("adopt-wording")


def test_the_approval_commands_are_the_gate_skills_own():
    assert sorted(command.split()[0] for command in approval_commands()) == [
        "adopt-wording", "approve-script", "approve-style-guide", "reopen-script"]


def test_the_reopen_skill_says_only_the_creator_reopens_and_what_happens_to_later_stages():
    text = (SKILLS / "reopen-script" / "SKILL.md").read_text(encoding="utf-8")

    assert "ADR 0006" in text and "stale" in text
    assert "media_pipeline reopen-script P### '<why>'" in text
    assert all("Done when" in step for step in re.findall(r"^\d\. .*?(?=^\d\. |^## |\Z)", text, re.M | re.S))


def test_the_adopt_skill_says_only_the_creator_adopts_and_the_narration_is_made_again():
    text = (SKILLS / "adopt-wording" / "SKILL.md").read_text(encoding="utf-8")

    assert "ADR 0007" in text and "clears Script Approval" in text and "Script Approval stays" not in text
    assert "media_pipeline adopt-wording P### <line IDs>" in text
    assert "narration process" not in cli_patterns("adopt-wording")


def test_the_narration_skill_offers_the_spoken_wording_but_never_adopts_it():
    text = (SKILLS / "narration" / "SKILL.md").read_text(encoding="utf-8")

    assert "`spoken_wording`" in text and "`unscripted`" in text and "/adopt-wording" in text
    assert "media_pipeline adopt-wording" not in text
    # The Gates' pattern (spec 32): the chat form only on the creator's own message naming the lines.
    assert "you never run it" not in text and "naming the lines" in text and "clears Script Approval" in text


@pytest.mark.parametrize("skill", ["pickup", "trends", "research", "style-guide", "script", "graphics", "narration",
                                   "scenes", "render", "package"])
def test_stage_skills_can_be_run_by_claude_for_the_morning_run(skill):
    assert not creator_only(skill)


@pytest.mark.parametrize("skill", [skill for skill in all_skills() if not creator_only(skill)])
def test_a_skill_claude_can_run_names_each_cli_command_and_none_records_an_approval(skill):
    patterns = cli_patterns(skill)
    assert patterns, f"{skill} pre-approves no CLI command"
    for pattern in patterns:
        command = pattern.split(" ")[0]
        assert "*" not in command.rstrip("*") and command.rstrip("*"), (
            f"{skill}: {pattern!r} is a wildcard over the CLI; name each command it may run"
        )
        allowed = [approval for approval in approval_commands() if fnmatch.fnmatchcase(approval, pattern)]
        assert not allowed, f"{skill}: {pattern!r} would let Claude run {allowed}"
    assert "media_pipeline approve-" not in (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("skill", [skill for skill in all_skills() if not creator_only(skill)])
def test_no_skill_claude_can_run_pre_approves_a_gate_command_given_in_chat(skill):
    chat_forms = [f"{command} --via chat --quote yes" for command in approval_commands()]
    for pattern in cli_patterns(skill):
        allowed = [form for form in chat_forms if fnmatch.fnmatchcase(form, pattern)]
        assert not allowed, f"{skill}: {pattern!r} would let Claude run {allowed}"


@pytest.mark.parametrize("skill", [skill for skill in all_skills() if creator_only(skill)])
def test_each_gate_skill_says_the_creators_own_chat_message_also_counts(skill):
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")

    assert "--via chat --quote" in text and "ADR 0003" in text
    assert "only way" not in text


def test_the_style_guide_skill_learns_the_channels_storytelling_model_not_the_creators_angle():
    text = (SKILLS / "style-guide" / "SKILL.md").read_text(encoding="utf-8")

    assert "## 2. Learn the channel's storytelling model" in text
    assert "creator's angle" not in text and "my angle" not in text and "First person" not in text
    assert "own-papers" not in text
    assert "research own-papers" not in cli_patterns("style-guide")


def test_the_script_skill_says_a_scenario_line_with_a_number_still_cites_its_source():
    text = (SKILLS / "script" / "SKILL.md").read_text(encoding="utf-8")

    assert "even when `factual` is `false`" in text
    assert "You run New York, and the year is 1856." in text


def research_step(number: int) -> str:
    """One numbered step of the research skill, up to the next step."""
    text = (SKILLS / "research" / "SKILL.md").read_text(encoding="utf-8")
    match = re.search(rf"^## {number}\. .*?(?=^## \d+\. |\Z)", text, re.MULTILINE | re.DOTALL)
    assert match, f"research/SKILL.md has no step {number}"
    return match.group(0)


def test_the_research_skill_goes_on_without_openalex_when_its_budget_is_spent_at_the_start():
    step = research_step(1)

    assert "If `enough` is `false`" in step and "stop here" not in step
    assert "When an index is down" in step and "`research check`" in step


def test_the_research_skill_may_write_only_its_draft_brief():
    allowed = frontmatter("research")["allowed-tools"]

    assert re.findall(r"Write\(([^)]*)\)", allowed) == ["content/productions/P*/research-brief-draft.json"]
    assert "Edit(" not in allowed


def test_the_research_skill_says_two_productions_researched_at_once_write_one_at_a_time():
    assert "`research write` for one Production at a time" in research_step(1)


def test_the_research_skill_says_a_paper_with_no_open_copy_and_no_abstract_is_no_source():
    step = research_step(4)

    assert "no open copy and no abstract can't be a Source" in step
    assert "A web summary of it is not enough" in step


def test_the_research_skill_says_a_copy_read_from_another_government_site_goes_in_oa_url():
    for number in (4, 6):
        assert "set `oa_url` to the copy you read and keep `link` on the agency's own page" in research_step(number)


def test_the_research_skill_says_to_check_an_odd_number_in_pdf_text_against_the_abstract():
    assert "Check any other number that looks odd against the paper's abstract" in research_step(4)


def test_the_research_skill_plans_the_question_chain_before_it_searches():
    step = research_step(3)

    assert step.index("### Plan the question chain") < step.index("research openalex")
    for kind in ("necessary conditions", "mechanism", "objections a viewer would raise", "consequences",
                 "every hypothesis the creator wrote in the Idea"):
        assert kind in step
    assert "only when a typical viewer would plausibly think it" in step  # the creator's hypotheses are inputs


def test_the_research_skill_writes_the_chain_with_its_sources_and_the_hypotheses_verdicts():
    step = research_step(6)

    assert '"chain": [' in step and "**chain**" in step
    assert "`no_source_found`" in step and "becomes a limit" in step
    assert "`verdict`" in step and "`supported`, `contradicted` or `untested`" in step


def skill_step(skill: str, number: int) -> str:
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    match = re.search(rf"^## {number}\. .*?(?=^## \d+\. |\Z)", text, re.MULTILINE | re.DOTALL)
    assert match, f"{skill}/SKILL.md has no step {number}"
    return match.group(0)


def test_the_script_skill_tells_evidence_as_a_chain_of_questions_ending_on_marked_conjectures():
    step = skill_step("script", 4)

    assert '"conjecture": true' in step and "Our conjecture: ..." in step
    assert "**conjecture**" in step and "flagged" in step
    assert '"evidence": true' in step
    assert "### The comparison pattern" in step and "Could we invent our way there?" in step
    assert "a typical viewer would plausibly think it" in step
    assert "the stakes, then the Question" in step


def test_the_style_guide_skill_drafts_the_chain_rule():
    step = skill_step("style-guide", 3)

    assert "chain of questions" in step and "Our conjecture: ..." in step
    assert "stakes" in step


def test_the_research_skill_looks_for_the_reveal_as_a_link_of_the_chain():
    step = research_step(3)

    assert "what does everyone assume here, and is it right?" in step and "(`reveal`)" in step
    assert "a belief a general viewer likely holds" in step and "not the creator's own hypothesis" in step
    assert "which process applies to this place" in step


def test_the_research_skill_writes_the_reveal_at_the_evidences_own_size_or_says_why_none_was_found():
    step = research_step(6)

    assert '"kind": "reveal"' in step and "**Reveal link**" in step
    assert "`belief`" in step and "`correction`" in step and "`no_reveal`" in step
    assert "doesn't overshoot its Sources" in step and '"about half of it is the land sinking"' in step


def test_the_research_skill_leaves_going_ahead_without_a_reveal_to_the_creator():
    step = research_step(7)

    assert "the Reveal" in step and "whether to go ahead without one" in step


def test_the_script_skill_lands_the_reveal_calls_back_to_it_and_builds_a_short_on_it():
    step = skill_step("script", 4)

    assert '"reveal": true' in step and "**reveal**" in step
    assert "\"you'd think\"" in step and "\"most people think\"" in step
    assert "closing Segment" in step and "Hook" in step and "refused" in step


def test_the_style_guide_skill_drafts_the_reveal_rule():
    step = skill_step("style-guide", 3)

    assert "Reveal" in step and "you'd think" in step and "callback" in step


def test_the_pickup_skill_never_parks_an_idea_for_its_topic():
    # Spec 59, the creator on 2026-12-18: "I didn't set the scope to be Earth and Environmental Science."
    step = skill_step("pickup", 2)

    assert "Earth and environmental science" not in step and "home base" not in step
    assert "scope" not in step
    assert "The channel has no fixed topic" in step


def test_the_style_guide_skill_reads_no_topic_scope_from_the_build_spec():
    text = (SKILLS / "style-guide" / "SKILL.md").read_text(encoding="utf-8")

    assert "Earth and environmental science" not in text and "scope" not in text


def test_the_trends_skill_compares_only_within_each_niche_and_leaves_the_choice_to_the_creator():
    text = (SKILLS / "trends" / "SKILL.md").read_text(encoding="utf-8")

    assert sorted(cli_patterns("trends")) == ["status*", "trends plan", "trends write *"]
    assert "only within its niche" in text and "never evidence for a claim" in text
    assert "one line per niche" in text and "The creator chooses" in text


def test_the_morning_run_goes_pickup_then_trends_then_research():
    assert "first step of the morning run" in frontmatter("pickup")["description"]
    assert "step after pickup in the morning run" in frontmatter("trends")["description"]
    assert "step after the Trend check in the morning run" in frontmatter("research")["description"]


def test_the_research_skill_takes_the_latest_trend_pick_first_when_no_code_is_given():
    step = research_step(1)

    assert "trends plan" in cli_patterns("research")
    assert "`last_check`" in step and "its `next` first" in step


def cli_commands_used_by_skills():
    for skill_md in sorted(SKILLS.glob("*/SKILL.md")):
        text = skill_md.read_text(encoding="utf-8")
        commands = dict.fromkeys(re.findall(r"-m media_pipeline ([a-z][a-z-]*(?: [a-z][a-z-]*)?)", text))
        for command in commands:
            yield pytest.param(command.split(), id=f"{skill_md.parent.name}: {command}")


@pytest.mark.parametrize("command", list(cli_commands_used_by_skills()))
def test_every_cli_command_a_skill_calls_exists(command, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main([*command, "--help"])
    assert exit_info.value.code == 0
