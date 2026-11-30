"""Production Docs: one local Markdown doc per Production, for the creator to review."""

from pathlib import Path

from samples import handle_sample_inbox


def sections(doc_text: str) -> dict[str, str]:
    """`## Heading` -> body text under it."""
    found: dict[str, list[str]] = {}
    current = None
    for line in doc_text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            found[current] = []
        elif current is not None:
            found[current].append(line)
    return {name: "\n".join(body).strip() for name, body in found.items()}


def doc_of(workspace, code) -> str:
    return Path(workspace.run("status", code).json()["doc"]).read_text(encoding="utf-8")


def test_each_production_gets_a_doc_titled_with_its_code_and_question(workspace):
    handle_sample_inbox(workspace)

    assert doc_of(workspace, "P001").startswith("# P001: Why do rivers meander?\n")
    assert doc_of(workspace, "P002").startswith("# P002: Why are sinkholes opening around the Dead Sea?\n")


def test_production_doc_has_placeholder_research_brief_and_timed_script(workspace):
    handle_sample_inbox(workspace)

    doc = sections(doc_of(workspace, "P001"))

    assert list(doc) == ["Ideas", "Research Brief", "Timed Script"]
    assert doc["Research Brief"].startswith("_Placeholder:")
    assert doc["Timed Script"].startswith("_Placeholder:")


def test_doc_lives_under_the_content_root_and_media_folder_under_the_media_root(workspace):
    handle_sample_inbox(workspace)

    status = workspace.run("status", "P001").json()

    assert Path(status["doc"]).is_relative_to(workspace.content)
    assert Path(status["media"]) == workspace.media / "productions" / "P001"
    assert Path(status["media"]).is_dir()


def test_production_doc_quotes_the_ideas_it_came_from(workspace):
    handle_sample_inbox(workspace)

    doc = sections(doc_of(workspace, "P002"))

    assert doc["Ideas"] == "> Saw a video of sinkholes opening near the Dead Sea.\n> What's going on there?"
