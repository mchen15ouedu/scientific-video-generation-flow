"""The registry when two commands write it at once (spec 30).

Each command loads the registry, changes its own Production and saves. Saving keeps
every change another command saved in between, and refuses when both changed the same
thing. Tests drive `Registry` itself; the ones about commands running at once start real
Python processes, since each pipeline command is its own process.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from media_pipeline.errors import PipelineError
from media_pipeline.registry import Registry

AT = "2026-12-15T08:00:00-06:00"
REPO = Path(__file__).resolve().parents[1]

# A command that waits for the `go` file, then records research for each of its
# Productions, one load and save each, pausing between them as `research write` does.
WRITER = """
import sys, time
from pathlib import Path
from media_pipeline.registry import Registry

path, go, codes = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3].split(",")
print("ready", flush=True)
while not go.exists():
    time.sleep(0.005)
for number, code in enumerate(codes, start=1):
    registry = Registry.load(path)
    registry.record_research(code, "2026-12-15T08:00:00-06:00", sources=number)
    time.sleep(0.01)
    registry.save()
"""

# A command whose save hangs while writing, so it holds the registry's lock until it is killed.
STUCK = """
import sys, time
from pathlib import Path
import media_pipeline.registry as registry_module

def hang(path, text):
    print("saving", flush=True)
    time.sleep(120)

registry_module.write_text_atomic = hang
registry = registry_module.Registry.load(Path(sys.argv[1]))
registry.record_research("P002", "2026-12-15T08:00:00-06:00", sources=3)
registry.save()
"""


def registry_with(tmp_path: Path, *questions: str) -> Path:
    """A saved registry with one Production per Question, P001 upward."""
    path = tmp_path / "content" / "registry.json"
    registry = Registry.load(path)
    for number, question in enumerate(questions, start=1):
        idea = f"I-{number:08x}"
        registry.add_production(question, [idea], {idea: question}, AT)
    registry.save()
    return path


def start(script: str, *args: str) -> subprocess.Popen:
    """A Python process running `script` with this repo's package, once it prints its first line."""
    env = {key: value for key, value in os.environ.items() if key not in ("OPENALEX_API_KEY", "S2_API_KEY")}
    env["PYTHONPATH"] = str(REPO)
    process = subprocess.Popen(
        [sys.executable, "-c", script, *args],
        cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    assert process.stdout.readline().strip(), process.communicate(timeout=30)[1]
    return process


def finish(process: subprocess.Popen) -> None:
    _, err = process.communicate(timeout=60)
    assert process.returncode == 0, err


def test_two_commands_saving_different_productions_both_keep_their_changes(tmp_path):
    path = registry_with(tmp_path, "Why do rivers bend?", "Why do lakes freeze?")
    first = Registry.load(path)
    second = Registry.load(path)

    first.record_research("P001", AT, sources=9)
    second.record_research("P002", AT, sources=7)
    first.save()
    second.save()

    saved = Registry.load(path)
    assert saved.get("P001").research == {"at": AT, "sources": 9}
    assert saved.get("P002").research == {"at": AT, "sources": 7}


def test_a_record_one_command_removes_stays_removed_beside_another_commands_change(tmp_path):
    path = registry_with(tmp_path, "Why do rivers bend?", "Why do lakes freeze?")
    setup = Registry.load(path)
    setup.record_script("P001", AT, seconds=290.0, flagged=0)
    setup.save()
    research = Registry.load(path)
    graphics = Registry.load(path)

    research.record_research("P001", AT, sources=9)
    research.clear_script("P001")
    graphics.record_graphics("P002", AT, built=3, skipped=0)
    graphics.save()
    research.save()

    saved = Registry.load(path)
    assert saved.get("P001").script is None
    assert saved.get("P001").research == {"at": AT, "sources": 9}
    assert saved.get("P002").graphics == {"at": AT, "built": 3, "skipped": 0}


def test_two_pickups_at_once_cannot_both_create_the_next_production(tmp_path):
    path = registry_with(tmp_path, "Why do rivers bend?")
    first = Registry.load(path)
    second = Registry.load(path)
    assert first.add_production("Why do lakes freeze?", ["I-0000000a"], {"I-0000000a": "lakes"}, AT) == "P002"
    assert second.add_production("Why is the sea salty?", ["I-0000000b"], {"I-0000000b": "sea"}, AT) == "P002"
    first.save()

    with pytest.raises(PipelineError, match="P002 question"):
        second.save()

    saved = Registry.load(path)
    assert saved.get("P002").question == "Why do lakes freeze?"
    assert not saved.is_handled("I-0000000b")

def test_a_save_refuses_when_another_command_changed_the_same_thing_and_writes_nothing(tmp_path):
    path = registry_with(tmp_path, "Why do rivers bend?")
    first = Registry.load(path)
    second = Registry.load(path)
    first.record_research("P001", AT, sources=9)
    second.park_research("P001", AT, "Too thin.")
    first.save()
    before = path.read_bytes()

    with pytest.raises(PipelineError) as refused:
        second.save()

    message = str(refused.value)
    assert "P001 research" in message
    assert "Run the command again" in message
    assert message.endswith("Nothing recorded.")
    assert path.read_bytes() == before


def test_a_gate_records_nothing_when_another_command_changed_the_production_it_checked(tmp_path):
    path = registry_with(tmp_path, "Why do rivers bend?", "Why is the sea salty?")
    gate = Registry.load(path)
    checked = gate.get("P001")  # what the Gate's checks read
    other = Registry.load(path)
    other.record_research("P001", AT, sources=9)  # a field the Gate doesn't change, so no clash to merge
    other.save()
    before = path.read_bytes()
    gate.record_script_approval("P001", AT, {"via": "/approve-script"})

    with pytest.raises(PipelineError) as refused:
        gate.save(checked=[checked])

    message = str(refused.value)
    assert "P001" in message and "Run the command again" in message and message.endswith("Nothing recorded.")
    assert path.read_bytes() == before


def test_a_gate_still_saves_beside_a_change_to_another_production(tmp_path):
    path = registry_with(tmp_path, "Why do rivers bend?", "Why is the sea salty?")
    gate = Registry.load(path)
    checked = gate.get("P001")
    other = Registry.load(path)
    other.record_research("P002", AT, sources=9)
    other.save()
    gate.record_script_approval("P001", AT, {"via": "/approve-script"})

    gate.save(checked=[checked])

    saved = Registry.load(path)
    assert saved.get("P001").script_approved and saved.get("P002").research["sources"] == 9


def test_two_commands_writing_different_productions_at_once_keep_every_change(tmp_path):
    path = registry_with(tmp_path, *(f"Question {number}?" for number in range(1, 21)))
    go = tmp_path / "go"
    first = start(WRITER, str(path), str(go), ",".join(f"P{number:03d}" for number in range(1, 11)))
    second = start(WRITER, str(path), str(go), ",".join(f"P{number:03d}" for number in range(11, 21)))

    go.touch()
    finish(first)
    finish(second)

    saved = Registry.load(path)
    assert [production.research for production in saved.productions()] == [
        {"at": AT, "sources": number} for number in [*range(1, 11), *range(1, 11)]
    ]


def test_a_save_that_cannot_get_the_lock_in_time_fails_clearly_and_writes_nothing(tmp_path, monkeypatch):
    path = registry_with(tmp_path, "Why do rivers bend?", "Why do lakes freeze?")
    before = path.read_bytes()
    monkeypatch.setattr("media_pipeline.registry.LOCK_TIMEOUT_SECONDS", 0.5)
    stuck = start(STUCK, str(path))
    try:
        registry = Registry.load(path)
        registry.record_research("P001", AT, sources=9)
        with pytest.raises(PipelineError) as refused:
            registry.save()
    finally:
        stuck.kill()
        stuck.communicate(timeout=30)

    message = str(refused.value)
    assert "another command" in message
    assert "0.5 s" in message
    assert str(path.with_name("registry.json.lock")) in message
    assert message.endswith("Nothing recorded.")
    assert path.read_bytes() == before


def test_a_command_that_crashes_while_saving_does_not_block_the_next_save(tmp_path, monkeypatch):
    path = registry_with(tmp_path, "Why do rivers bend?", "Why do lakes freeze?")
    monkeypatch.setattr("media_pipeline.registry.LOCK_TIMEOUT_SECONDS", 5)
    stuck = start(STUCK, str(path))
    stuck.kill()
    stuck.communicate(timeout=30)

    registry = Registry.load(path)
    registry.record_research("P001", AT, sources=9)
    registry.save()

    saved = Registry.load(path)
    assert saved.get("P001").research == {"at": AT, "sources": 9}
    assert saved.get("P002").research is None
