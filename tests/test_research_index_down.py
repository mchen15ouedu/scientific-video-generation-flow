"""Research when an index is down: `research check P### <brief.json>` runs every check
`research write` runs except the OpenAlex lookups, and writes nothing; `research write`
refused while OpenAlex can't be asked names each paper still unverified apart from
real problems.

OpenAlex is faked at the HTTP boundary (`web` fixture) as refusing every request: its
daily budget is spent.
"""

import json

import pytest
from fake_web import json_response
from research_samples import brief_works, valid_brief
from samples import doc_of, handle_sample_inbox, sections
from script_samples import approve_style_guide, valid_script, write_script

from media_pipeline.errors import PipelineError

CREATOR_NOW = "2026-12-02T12:15:25-06:00"  # OpenAlex's daily budget resets at 18:00 on this clock


def budget_spent():
    """OpenAlex's reply once the network's free daily budget is used up (shape seen 2026-12-02)."""
    body = {"error": "Rate limit exceeded", "reason": "daily_budget", "message": "Daily budget used up."}
    return json_response(body, status=429, headers={"retry-after": "20675", "x-ratelimit-remaining-usd": "0"})


@pytest.fixture
def p001(workspace):
    """P001 'Why do rivers meander?' exists."""
    handle_sample_inbox(workspace)
    return workspace


@pytest.fixture
def openalex_down(web, monkeypatch):
    """Every OpenAlex request is refused: the free daily budget for this network is spent."""
    monkeypatch.setattr("media_pipeline.clock.now", lambda: CREATOR_NOW)
    web.route("api.openalex.org", "/", budget_spent())
    return web


def run_with_brief(workspace, step, brief, code="P001"):
    path = workspace.root / "brief.json"
    path.write_text(json.dumps(brief), encoding="utf-8")
    return workspace.run("research", step, code, str(path))


def assert_nothing_written(workspace):
    assert sections(doc_of(workspace, "P001"))["Research Brief"].startswith("_Placeholder:")
    assert workspace.run("status", "P001").json()["research"] is None
    assert not (workspace.content / "productions" / "P001" / "research-brief.json").exists()


def test_check_passes_a_good_draft_without_asking_openalex_and_lists_each_paper_still_to_verify(p001, openalex_down):
    result = run_with_brief(p001, "check", valid_brief())

    assert result.exit_code == 0, result.err
    assert result.json() == {
        "code": "P001",
        "sources": 5,
        "needs_openalex": [
            {"id": "S1", "doi": "10.5194/esurf-8-1-2020", "open_access": "gold"},
            {"id": "S2", "doi": "10.1029/2019wr026000", "open_access": "green"},
            {"id": "S3", "doi": "10.1038/s41561-019-0491-7", "open_access": "closed"},
        ],
    }
    assert openalex_down.sent == []
    assert_nothing_written(p001)


def test_check_lists_every_real_problem_and_apart_from_them_the_papers_still_to_verify(p001, openalex_down):
    brief = valid_brief()
    brief["claims"][1]["sources"] = ["S9"]
    brief["sources"][4]["link"] = "https://www.riverfacts.org/mississippi"

    result = run_with_brief(p001, "check", brief)

    assert result.exit_code == 1
    problems, _, waiting = result.err.partition("Still to verify with OpenAlex")
    assert "claim 2 cites S9, which is not a Source in this brief." in problems
    assert "S5: link is on www.riverfacts.org" in problems
    assert "S1" not in problems and "S2" not in problems
    for line in ("S1: 10.5194/esurf-8-1-2020 (open_access gold)", "S2: 10.1029/2019wr026000 (open_access green)",
                 "S3: 10.1038/s41561-019-0491-7 (open_access closed)"):
        assert line in waiting
    assert result.err.rstrip().endswith("Nothing written.")
    assert openalex_down.sent == []
    assert_nothing_written(p001)


def test_check_gives_a_brief_without_the_right_shape_only_its_shape_problems(p001, openalex_down):
    result = run_with_brief(p001, "check", {**valid_brief(), "summary": "Rivers bend."})

    assert result.exit_code == 1
    assert "unknown field 'summary'" in result.err
    assert "Still to verify" not in result.err
    assert openalex_down.sent == []


def test_check_refuses_like_write_once_script_approval_covers_the_brief(p001, openalex):
    openalex.add(*brief_works())
    assert run_with_brief(p001, "write", valid_brief()).exit_code == 0
    approve_style_guide(p001)
    assert write_script(p001, valid_script()).exit_code == 0
    assert p001.run("approve-script", "P001").exit_code == 0

    result = run_with_brief(p001, "check", valid_brief())

    assert result.exit_code == 1
    assert "Script Approval" in result.err


def test_write_refused_while_openalex_is_down_names_each_unverified_paper_and_why(p001, openalex_down):
    result = run_with_brief(p001, "write", valid_brief())

    assert result.exit_code == 1
    assert "every other check passed" in result.err
    for line in ("S1: 10.5194/esurf-8-1-2020 (open_access gold)", "S2: 10.1029/2019wr026000 (open_access green)",
                 "S3: 10.1038/s41561-019-0491-7 (open_access closed)"):
        assert line in result.err
    assert "the free daily budget for this network is used up" in result.err
    assert "18:00 on 2026-12-02" in result.err
    assert "research check" in result.err
    assert result.err.count("Nothing written.") == 1 and result.err.rstrip().endswith("Nothing written.")
    assert_nothing_written(p001)


def test_write_refused_while_openalex_is_down_lists_real_problems_apart_from_unverified_papers(p001, openalex_down):
    brief = valid_brief()
    brief["evidence_gaps"]["limits"] = []

    result = run_with_brief(p001, "write", brief)

    assert result.exit_code == 1
    problems, _, waiting = result.err.partition("Still to verify with OpenAlex")
    assert "evidence_gaps: 'limits' needs at least one item" in problems
    assert "every other check passed" not in problems
    assert "10.5194/esurf-8-1-2020" not in problems and "S1: 10.5194/esurf-8-1-2020 (open_access gold)" in waiting
    assert_nothing_written(p001)


def status_left_unknown(brief):
    """S2's open-access status as a draft gives it while OpenAlex is down: unknown, never guessed."""
    brief["sources"][1]["open_access"] = "unknown"
    del brief["sources"][1]["oa_url"]


def test_a_draft_may_leave_a_papers_open_access_status_unknown_so_it_is_never_guessed(p001, openalex_down):
    brief = valid_brief()
    status_left_unknown(brief)

    result = run_with_brief(p001, "check", brief)

    assert {"id": "S2", "doi": "10.1029/2019wr026000", "open_access": "unknown"} in result.json()["needs_openalex"]


def test_write_refuses_an_unknown_open_access_status_and_gives_the_one_openalex_has(p001, openalex):
    openalex.add(*brief_works())
    brief = valid_brief()
    status_left_unknown(brief)

    result = run_with_brief(p001, "write", brief)

    assert result.exit_code == 1
    assert "S2: open_access is unknown; OpenAlex says green" in result.err
    assert_nothing_written(p001)


def test_an_agency_source_still_needs_its_own_status_not_unknown(p001, openalex_down):
    brief = valid_brief()
    brief["sources"][3]["open_access"] = "unknown"

    result = run_with_brief(p001, "check", brief)

    assert result.exit_code == 1
    assert "S4: open_access 'unknown'" in result.err


def test_write_when_openalex_cant_be_reached_names_the_host_and_each_unverified_paper(p001, monkeypatch):
    def unreachable(url, headers):  # what `web._send` raises when the network or the host is down
        raise PipelineError("Could not reach api.openalex.org: <urlopen error [Errno 11001] getaddrinfo failed>")

    monkeypatch.setattr("media_pipeline.web._send", unreachable)

    result = run_with_brief(p001, "write", valid_brief())

    assert result.exit_code == 1
    assert "Could not reach api.openalex.org" in result.err
    assert "S3: 10.1038/s41561-019-0491-7 (open_access closed)" in result.err
    assert_nothing_written(p001)
