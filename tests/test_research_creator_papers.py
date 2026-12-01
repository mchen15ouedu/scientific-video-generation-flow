"""The creator's own papers come from a DOI list the creator fills in.

They are looked up by DOI only, so no search ever carries the creator's name.
"""

import shutil
from pathlib import Path

from research_samples import openalex_work

REPO_TEMPLATE = Path(__file__).resolve().parent.parent / "content" / "creator-papers.md"


def write_creator_papers(workspace, text):
    path = workspace.content / "creator-papers.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_the_shipped_template_lists_no_papers_and_nothing_is_looked_up(workspace, web):
    workspace.content.mkdir(parents=True)
    shutil.copy(REPO_TEMPLATE, workspace.content / "creator-papers.md")

    result = workspace.run("research", "own-papers")

    assert result.json() == {"papers": [], "not_found": [], "not_dois": []}
    assert web.sent == []


def test_listed_dois_are_looked_up_by_doi_in_one_request(workspace, web, openalex):
    openalex.add(
        openalex_work("10.1029/2021WR030001", "Reservoir storage in a warming climate", oa_status="green",
                      repository_pdf_url="https://shareok.org/bitstream/1/paper.pdf"),
        openalex_work("10.5194/hess-25-1-2021", "Drought and groundwater", oa_status="gold"),
    )
    write_creator_papers(
        workspace,
        "# My papers\n\n"
        "<!-- one DOI per line -->\n\n"
        "10.1029/2021WR030001\n"
        "https://doi.org/10.5194/hess-25-1-2021\n"
        "doi:10.1000/missing-paper\n",
    )

    result = workspace.run("research", "own-papers").json()

    assert [paper["title"] for paper in result["papers"]] == [
        "Reservoir storage in a warming climate",
        "Drought and groundwater",
    ]
    assert result["papers"][0]["open_access"]["url"] == "https://shareok.org/bitstream/1/paper.pdf"
    assert result["not_found"] == ["10.1000/missing-paper"]
    (request,) = web.sent
    assert request.params["filter"] == "doi:10.1029/2021wr030001|10.5194/hess-25-1-2021|10.1000/missing-paper"


def test_a_line_that_is_not_a_doi_is_reported_not_searched(workspace, web, openalex):
    write_creator_papers(workspace, "My big river paper from 2019\n")

    result = workspace.run("research", "own-papers").json()

    assert result == {"papers": [], "not_found": [], "not_dois": ["My big river paper from 2019"]}
    assert web.sent == []
