"""No personal identifier ever leaves the machine: no name, no email, no "polite pool" mailto.

The creator's own papers come from the DOI list they fill in, so searches never
need their name. These tests check every request the research CLI makes.
"""

import json
import re

import pytest
from fake_web import body_response, json_response
from research_samples import brief_works, openalex_work, paper_pdf, valid_brief
from samples import handle_sample_inbox

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


def assert_nothing_personal_was_sent(sent):
    assert sent, "expected at least one request"
    for request in sent:
        assert not EMAIL.search(request.url), request.url
        assert not {"mailto", "email"} & {key.lower() for key in request.params}, request.url
        assert "from" not in {name.lower() for name in request.headers}, request.headers
        assert not any(EMAIL.search(value) for value in request.headers.values()), request.headers


def test_an_openalex_search_sends_no_email_mailto_or_from_header(workspace, web, openalex):
    openalex.search_results = [openalex_work("10.5194/esurf-8-1-2020", "Meanders")]

    workspace.run("research", "openalex", "river meander migration")

    assert_nothing_personal_was_sent(web.sent)
    assert web.sent[0].headers["User-Agent"] == "media-pipeline-research/0.1"


def test_a_whole_research_session_sends_nothing_personal_even_with_an_email_in_the_environment(
    workspace, web, openalex, monkeypatch
):
    for name in ("UNPAYWALL_EMAIL", "OPENALEX_MAILTO", "CROSSREF_MAILTO", "EMAIL"):
        monkeypatch.setenv(name, "creator@example.org")
    handle_sample_inbox(workspace)
    openalex.add(*brief_works())
    openalex.search_results = brief_works()[:2]
    (workspace.content / "creator-papers.md").write_text("10.1029/2019WR026000\n", encoding="utf-8")
    web.route("api.crossref.org", "/works", json_response({"message": {"items": []}}))
    web.route("api.semanticscholar.org", "/graph/v1/paper/search", json_response({"data": []}))
    web.route("esurf.copernicus.org", "/articles/", body_response(paper_pdf("Banks erode."), "application/pdf"))
    brief = valid_brief()
    brief["creator_papers"] = [{"doi": "10.1029/2019WR026000", "source": "S2"}]
    (workspace.root / "brief.json").write_text(json.dumps(brief), encoding="utf-8")

    for command in (
        ["research", "own-papers"],
        ["research", "openalex", "river meanders"],
        ["research", "crossref", "river meanders"],
        ["research", "semantic-scholar", "river meanders"],
        ["research", "lookup", "10.5194/esurf-8-1-2020"],
        ["research", "fetch", "P001", "--doi", "10.5194/esurf-8-1-2020"],
        ["research", "write", "P001", str(workspace.root / "brief.json")],
    ):
        result = workspace.run(*command)
        assert result.exit_code == 0, (command, result.err)

    assert_nothing_personal_was_sent(web.sent)
    assert {request.host for request in web.sent} == {
        "api.openalex.org", "api.crossref.org", "api.semanticscholar.org", "esurf.copernicus.org"
    }


@pytest.mark.parametrize(
    "query",
    ["river meanders someone@example.org", "mailto:someone@example.org"],
    ids=["email-in-query", "mailto-in-query"],
)
def test_a_query_holding_an_email_address_is_refused_before_anything_is_sent(workspace, web, openalex, query):
    result = workspace.run("research", "openalex", query)

    assert result.exit_code == 1
    assert "personal" in result.err
    assert web.sent == []
