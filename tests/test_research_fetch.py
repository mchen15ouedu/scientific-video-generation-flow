"""Full text is read only from open-access copies, or from agency sites.

`research fetch` saves the text under the Production's media folder (outside
OneDrive) for Claude to read.
"""

from pathlib import Path

from fake_web import body_response
from research_samples import openalex_work, tiny_pdf
from samples import handle_sample_inbox

PDF_URL = "https://esurf.copernicus.org/articles/8/1/2020/esurf-8-1-2020.pdf"


def test_an_open_access_paper_is_read_from_its_open_copy(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(openalex_work("10.5194/esurf-8-1-2020", "Meanders", oa_status="gold", pdf_url=PDF_URL))
    web.route("esurf.copernicus.org", "/articles/", body_response(tiny_pdf("Meanders migrate 2 m per year."), "application/pdf"))

    result = workspace.run("research", "fetch", "P001", "--doi", "10.5194/esurf-8-1-2020").json()

    text_file = Path(result["text_file"])
    assert text_file.is_relative_to(workspace.media / "productions" / "P001")
    assert "Meanders migrate 2 m per year." in text_file.read_text(encoding="utf-8")
    assert result["url"] == PDF_URL
    assert result["open_access"] == {"status": "gold", "license": "cc-by", "version": "publishedVersion"}


def test_a_closed_access_paper_is_refused_and_no_copy_is_requested(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(openalex_work("10.1038/s41561-019-0491-7", "A tenfold slowdown", oa_status="closed"))

    result = workspace.run("research", "fetch", "P001", "--doi", "10.1038/s41561-019-0491-7")

    assert result.exit_code == 1
    assert "open-access" in result.err
    assert {request.host for request in web.sent} == {"api.openalex.org"}


def test_when_one_open_copy_fails_the_next_is_tried(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(
        openalex_work(
            "10.1029/2019WR026000",
            "Bank erosion",
            oa_status="hybrid",
            pdf_url="https://publisher.example.com/broken.pdf",
            repository_pdf_url="https://eprints.example.ac.uk/26000/accepted.pdf",
        )
    )
    web.route("eprints.example.ac.uk", "/", body_response(tiny_pdf("Banks erode at bends."), "application/pdf"))

    result = workspace.run("research", "fetch", "P001", "--doi", "10.1029/2019WR026000").json()

    assert result["url"] == "https://eprints.example.ac.uk/26000/accepted.pdf"
    assert result["open_access"]["version"] == "acceptedVersion"


def test_an_agency_page_is_read_as_plain_text(workspace, web):
    handle_sample_inbox(workspace)
    page = b"""<html><head><title>Rivers</title><script>var tracking = 1;</script></head>
    <body><nav>Home | About</nav><h1>How rivers bend</h1><p>Water is faster on the outside of a bend.</p></body></html>"""
    web.route("www.usgs.gov", "/special-topics/rivers", body_response(page, "text/html; charset=utf-8"))

    result = workspace.run("research", "fetch", "P001", "--url", "https://www.usgs.gov/special-topics/rivers").json()

    text = Path(result["text_file"]).read_text(encoding="utf-8")
    assert "How rivers bend" in text
    assert "Water is faster on the outside of a bend." in text
    assert "tracking" not in text


def test_a_page_that_is_not_an_agency_site_is_refused_and_not_requested(workspace, web):
    handle_sample_inbox(workspace)

    result = workspace.run("research", "fetch", "P001", "--url", "https://www.nytimes.com/2026/11/rivers.html")

    assert result.exit_code == 1
    assert "agency" in result.err
    assert web.sent == []
