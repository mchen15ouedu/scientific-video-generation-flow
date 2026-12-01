"""Guards on the stage skills in .claude/skills/ (ADR 0001, ADR 0003)."""

import re
from pathlib import Path

import pytest

from media_pipeline.cli import main

SKILLS = Path(__file__).resolve().parent.parent / ".claude" / "skills"


def frontmatter(skill: str) -> dict[str, str]:
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert match, f"{skill}/SKILL.md has no frontmatter"
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def test_approve_script_skill_can_only_be_run_by_the_creator():
    assert frontmatter("approve-script")["disable-model-invocation"] == "true"


def test_pickup_skill_can_be_run_by_claude_for_the_morning_run():
    assert frontmatter("pickup").get("disable-model-invocation", "false") == "false"


def test_research_skill_can_be_run_by_claude_for_the_morning_run():
    assert frontmatter("research").get("disable-model-invocation", "false") == "false"


def test_research_skill_cannot_record_script_approval():
    text = (SKILLS / "research" / "SKILL.md").read_text(encoding="utf-8")
    assert "media_pipeline approve-script" not in text
    assert "approve-script" not in frontmatter("research")["allowed-tools"]


def test_approve_style_guide_skill_can_only_be_run_by_the_creator():
    assert frontmatter("approve-style-guide")["disable-model-invocation"] == "true"


@pytest.mark.parametrize("skill", ["style-guide", "script"])
def test_script_stage_skills_can_be_run_by_claude_for_the_morning_run(skill):
    assert frontmatter(skill).get("disable-model-invocation", "false") == "false"


@pytest.mark.parametrize("skill", ["style-guide", "script"])
def test_script_stage_skills_cannot_record_any_approval_even_by_wildcard(skill):
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    allowed = frontmatter(skill)["allowed-tools"]
    assert "media_pipeline approve-" not in text
    assert "approve" not in allowed
    assert "-m media_pipeline *)" not in allowed  # every allowed command is named, so none can be an approval


@pytest.mark.parametrize("skill", ["graphics", "narration", "render"])
def test_narration_and_render_skills_can_be_run_by_claude_for_the_morning_run(skill):
    assert frontmatter(skill).get("disable-model-invocation", "false") == "false"


@pytest.mark.parametrize("skill", ["graphics", "narration", "render"])
def test_narration_and_render_skills_cannot_record_any_approval_even_by_wildcard(skill):
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    allowed = frontmatter(skill)["allowed-tools"]
    assert "media_pipeline approve-" not in text
    assert "approve" not in allowed
    assert "-m media_pipeline *)" not in allowed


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
