"""Scholarly search: the research skill finds candidate Sources through the CLI.

Every index is faked at the HTTP boundary (`web` fixture); nothing reaches the network.
"""

from fake_web import json_response
from research_samples import openalex_work


def test_openalex_search_lists_candidates_with_a_readable_abstract_and_open_access_copy(workspace, openalex):
    openalex.search_results = [
        openalex_work(
            "10.5194/esurf-8-1-2020",
            "Meander migration rates in alluvial rivers",
            year=2020,
            venue="Earth Surface Dynamics",
            authors=("Ana Ruiz", "Ben Ito"),
            oa_status="gold",
            pdf_url="https://esurf.copernicus.org/articles/8/1/2020/esurf-8-1-2020.pdf",
            license="cc-by",
            abstract="Rivers migrate sideways, and faster where banks are bare.",
            cited_by=42,
        )
    ]

    result = workspace.run("research", "openalex", "river meander migration")

    assert result.json()["results"] == [
        {
            "doi": "10.5194/esurf-8-1-2020",
            "title": "Meander migration rates in alluvial rivers",
            "year": 2020,
            "venue": "Earth Surface Dynamics",
            "authors": ["Ana Ruiz", "Ben Ito"],
            "type": "article",
            "cited_by": 42,
            "abstract": "Rivers migrate sideways, and faster where banks are bare.",
            "open_access": {
                "status": "gold",
                "url": "https://esurf.copernicus.org/articles/8/1/2020/esurf-8-1-2020.pdf",
                "license": "cc-by",
            },
            "retracted": False,
        }
    ]


def test_optional_api_keys_from_the_environment_are_sent_and_nothing_else(workspace, web, openalex, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "oa-key-123")
    monkeypatch.setenv("S2_API_KEY", "s2-key-456")
    s2_search_route(web, json_response({"total": 0, "offset": 0, "data": []}))

    workspace.run("research", "openalex", "meanders")
    workspace.run("research", "lookup", "10.5194/esurf-8-1-2020")
    workspace.run("research", "semantic-scholar", "meanders")

    openalex_search, openalex_lookup, s2 = web.sent
    assert openalex_search.params["api_key"] == "oa-key-123"
    assert openalex_lookup.params["api_key"] == "oa-key-123"
    assert s2.headers["x-api-key"] == "s2-key-456"


def test_crossref_search_lists_candidates_but_leaves_open_access_status_unknown(workspace, web):
    web.route(
        "api.crossref.org",
        "/works",
        json_response(
            {
                "status": "ok",
                "message": {
                    "total-results": 1,
                    "items": [
                        {
                            "DOI": "10.1029/2019WR026000",
                            "title": ["Bank erosion and meander cutoff"],
                            "issued": {"date-parts": [[2019, 7, 25]]},
                            "container-title": ["Water Resources Research"],
                            "type": "journal-article",
                            "is-referenced-by-count": 17,
                            "author": [{"given": "Kai", "family": "Okafor"}, {"name": "USGS Team"}],
                            "abstract": "<jats:p>Cutoffs <jats:italic>shorten</jats:italic> rivers.</jats:p>",
                            "license": [
                                {"URL": "http://creativecommons.org/licenses/by/4.0/", "content-version": "vor"}
                            ],
                        }
                    ],
                },
            }
        ),
    )

    result = workspace.run("research", "crossref", "meander cutoff", "--since", "2010")

    assert result.json()["results"] == [
        {
            "doi": "10.1029/2019wr026000",
            "title": "Bank erosion and meander cutoff",
            "year": 2019,
            "venue": "Water Resources Research",
            "authors": ["Kai Okafor", "USGS Team"],
            "type": "journal-article",
            "cited_by": 17,
            "abstract": "Cutoffs shorten rivers.",
            "open_access": {"status": "unknown", "url": None, "license": "cc-by"},
        }
    ]
    (request,) = web.sent
    assert request.params["query"] == "meander cutoff"
    assert request.params["filter"] == "from-pub-date:2010"


def test_lookup_gives_one_works_open_access_status_and_every_open_copy(workspace, openalex):
    openalex.add(
        openalex_work(
            "10.1029/2019WR026000",
            "Bank erosion and meander cutoff",
            oa_status="green",
            repository_pdf_url="https://eprints.example.ac.uk/26000/accepted.pdf",
        )
    )

    work = workspace.run("research", "lookup", "https://doi.org/10.1029/2019WR026000").json()

    assert work["doi"] == "10.1029/2019wr026000"
    assert work["open_access"]["status"] == "green"
    assert work["open_access_copies"] == [
        {
            "url": "https://eprints.example.ac.uk/26000/accepted.pdf",
            "host": "A Repository",
            "version": "acceptedVersion",
            "license": "cc-by",
        }
    ]


def test_lookup_of_an_unknown_doi_fails(workspace, openalex):
    result = workspace.run("research", "lookup", "10.1000/no-such-paper")

    assert result.exit_code == 1
    assert "10.1000/no-such-paper" in result.err


def test_openalex_search_can_keep_only_recent_open_access_works(workspace, web, openalex):
    workspace.run("research", "openalex", "meanders, bank erosion", "--since", "2015", "--open-access")

    (request,) = web.sent
    assert sorted(request.params["filter"].split(",")) == [
        "from_publication_date:2015-01-01",
        "open_access.is_oa:true",
        "title_and_abstract.search:meanders bank erosion",
    ]


S2_PAPER = {
    "paperId": "abc123",
    "externalIds": {"DOI": "10.1002/esp.5000", "CorpusId": 1},
    "title": "Vegetation slows meander migration",
    "year": 2021,
    "venue": "Earth Surface Processes and Landforms",
    "abstract": "Roots hold banks together.",
    "tldr": {"model": "tldr@v2.0.0", "text": "Plants make rivers move more slowly."},
    "citationCount": 5,
    "isOpenAccess": True,
    "openAccessPdf": {"url": "https://eprints.example.ac.uk/5000.pdf", "status": "GREEN", "license": "CCBY"},
    "publicationTypes": ["JournalArticle"],
    "authors": [{"authorId": "1", "name": "Lea Park"}],
}


def s2_search_route(web, *answers):
    """Semantic Scholar paper search, answering each request with the next of `answers` (the last repeats)."""
    queue = list(answers)
    web.route(
        "api.semanticscholar.org",
        "/graph/v1/paper/search",
        lambda sent: queue.pop(0) if len(queue) > 1 else queue[0],
    )


def test_semantic_scholar_search_lists_candidates_with_its_one_line_summary(workspace, web):
    s2_search_route(web, json_response({"total": 1, "offset": 0, "data": [S2_PAPER]}))

    result = workspace.run("research", "semantic-scholar", "vegetation meander", "--since", "2015", "--open-access")

    assert result.json()["results"] == [
        {
            "doi": "10.1002/esp.5000",
            "title": "Vegetation slows meander migration",
            "year": 2021,
            "venue": "Earth Surface Processes and Landforms",
            "authors": ["Lea Park"],
            "type": "JournalArticle",
            "cited_by": 5,
            "abstract": "Roots hold banks together.",
            "open_access": {"status": "green", "url": "https://eprints.example.ac.uk/5000.pdf", "license": "CCBY"},
            "tldr": "Plants make rivers move more slowly.",
        }
    ]
    (request,) = web.sent
    assert request.params["year"] == "2015-"
    assert "openAccessPdf" in request.params
    assert "x-api-key" not in {name.lower() for name in request.headers}


# The creator's clock when the first real-Idea test hit OpenAlex's budget: 18:15:25 UTC.
# OpenAlex's daily budget resets at midnight UTC, which is 18:00 on this clock.
CREATOR_NOW = "2026-12-02T12:15:25-06:00"


def openalex_budget_spent(retry_after: str | None = "20675"):
    """OpenAlex's reply once the network's free daily budget is used up (shape seen 2026-12-02)."""
    headers = {"x-ratelimit-limit": "1000", "x-ratelimit-credits-required": "10", "x-ratelimit-remaining-usd": "0"}
    if retry_after:
        headers["retry-after"] = retry_after
    body = {"error": "Rate limit exceeded", "reason": "daily_budget", "message": "Daily budget used up."}
    return json_response(body, status=429, headers=headers)


def test_a_busy_index_is_retried_after_a_pause(workspace, web):
    busy = json_response({"message": "Too Many Requests"}, status=429)
    s2_search_route(web, busy, busy, json_response({"total": 1, "offset": 0, "data": [S2_PAPER]}))

    result = workspace.run("research", "semantic-scholar", "vegetation meander")

    assert [paper["doi"] for paper in result.json()["results"]] == ["10.1002/esp.5000"]
    assert web.sleeps == [2, 4]


def test_semantic_scholar_staying_busy_says_its_keyless_pool_is_busy_and_names_its_key(workspace, web):
    s2_search_route(web, json_response({"message": "Too Many Requests"}, status=429))

    result = workspace.run("research", "semantic-scholar", "vegetation meander")

    assert result.exit_code == 1
    assert web.sleeps == [2, 4, 8]
    assert "Semantic Scholar" in result.err and "429" in result.err
    assert "keyless pool is busy" in result.err
    assert "S2_API_KEY" in result.err


def test_a_429_asking_for_a_longer_wait_than_the_retry_cap_fails_at_once_and_says_when(workspace, web, monkeypatch):
    monkeypatch.setattr("media_pipeline.clock.now", lambda: CREATOR_NOW)
    s2_search_route(web, json_response({"message": "Too Many Requests"}, status=429, headers={"retry-after": "3600"}))

    result = workspace.run("research", "semantic-scholar", "vegetation meander")

    assert result.exit_code == 1
    assert len(web.sent) == 1 and web.sleeps == []
    assert "keyless pool is busy" in result.err and "S2_API_KEY" in result.err
    assert "13:16 on 2026-12-02" in result.err  # 12:15:25 plus an hour, rounded up to the minute
    assert "after retries" not in result.err


def test_a_short_busy_429_is_still_retried_after_the_wait_it_asks_for(workspace, web):
    busy = json_response({"message": "Too Many Requests"}, status=429, headers={"retry-after": "5"})
    s2_search_route(web, busy, busy, json_response({"total": 1, "offset": 0, "data": [S2_PAPER]}))

    result = workspace.run("research", "semantic-scholar", "vegetation meander")

    assert [paper["doi"] for paper in result.json()["results"]] == ["10.1002/esp.5000"]
    assert web.sleeps == [5, 5]


def test_a_spent_openalex_daily_budget_fails_at_once_and_names_the_cause_reset_time_and_fix(
    workspace, web, monkeypatch
):
    monkeypatch.setattr("media_pipeline.clock.now", lambda: CREATOR_NOW)
    web.route("api.openalex.org", "/works", openalex_budget_spent())

    result = workspace.run("research", "openalex", "river meanders")

    assert result.exit_code == 1
    assert len(web.sent) == 1 and web.sleeps == []
    assert "the free daily budget for this network is used up" in result.err
    assert "18:00 on 2026-12-02" in result.err
    assert "OPENALEX_API_KEY" in result.err


def test_a_spent_daily_budget_without_retry_after_resets_at_midnight_utc_shown_in_local_time(
    workspace, web, monkeypatch
):
    monkeypatch.setattr("media_pipeline.clock.now", lambda: "2026-12-02T20:40:00-06:00")  # 02:40 UTC on the 3rd
    web.route("api.openalex.org", "/works", openalex_budget_spent(retry_after=None))

    result = workspace.run("research", "lookup", "10.5194/esurf-8-1-2020")

    assert result.exit_code == 1
    assert len(web.sent) == 1 and web.sleeps == []
    assert "18:00 on 2026-12-03" in result.err


def test_a_spent_budget_on_a_key_says_the_keys_budget_is_used_up(workspace, web, monkeypatch):
    monkeypatch.setattr("media_pipeline.clock.now", lambda: CREATOR_NOW)
    monkeypatch.setenv("OPENALEX_API_KEY", "oa-key-123")
    web.route("api.openalex.org", "/works", openalex_budget_spent())

    result = workspace.run("research", "openalex", "river meanders")

    assert result.exit_code == 1
    assert "the daily budget of the key in OPENALEX_API_KEY is used up" in result.err
    assert "free daily budget" not in result.err and "gives a larger budget" not in result.err
    assert "18:00 on 2026-12-02" in result.err
