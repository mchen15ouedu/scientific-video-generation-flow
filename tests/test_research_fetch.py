"""Full text is read only from open-access copies, or from agency sites.

`research fetch` saves the text under the Production's media folder (outside
OneDrive) for Claude to read.
"""

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fake_web import body_response, redirect_response
from research_samples import FILLER, brief_works, openalex_work, paper_pdf, paper_text, tiny_pdf, valid_brief
from samples import handle_sample_inbox

from media_pipeline.errors import PipelineError

PDF_URL = "https://esurf.copernicus.org/articles/8/1/2020/esurf-8-1-2020.pdf"


def test_an_open_access_paper_is_read_from_its_open_copy(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(openalex_work("10.5194/esurf-8-1-2020", "Meanders", oa_status="gold", pdf_url=PDF_URL))
    web.route("esurf.copernicus.org", "/articles/", body_response(paper_pdf("Meanders migrate 2 m per year."), "application/pdf"))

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
    web.route("eprints.example.ac.uk", "/", body_response(paper_pdf("Banks erode at bends."), "application/pdf"))

    result = workspace.run("research", "fetch", "P001", "--doi", "10.1029/2019WR026000").json()

    assert result["url"] == "https://eprints.example.ac.uk/26000/accepted.pdf"
    assert result["open_access"]["version"] == "acceptedVersion"


PLACEHOLDER = b"""<html><body><p>Preparing to download ...</p>
<footer>HHS Vulnerability Disclosure</footer></body></html>"""


def bank_erosion_paper(**urls) -> dict:
    return openalex_work(
        "10.1029/2019WR026000",
        "Bank erosion",
        oa_status="hybrid",
        pdf_url=urls.get("pdf_url", "https://publisher.example.com/paper.pdf"),
        repository_pdf_url=urls.get("repository_pdf_url", "https://eprints.example.ac.uk/26000/accepted.pdf"),
    )


def test_a_download_placeholder_is_refused_and_the_next_copy_is_read(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(bank_erosion_paper())
    web.route("publisher.example.com", "/", body_response(PLACEHOLDER, "text/html"))
    web.route("eprints.example.ac.uk", "/", body_response(paper_pdf("Banks erode at bends."), "application/pdf"))

    result = workspace.run("research", "fetch", "P001", "--doi", "10.1029/2019WR026000").json()

    assert result["url"] == "https://eprints.example.ac.uk/26000/accepted.pdf"
    assert "Banks erode at bends." in Path(result["text_file"]).read_text(encoding="utf-8")
    [failed] = result["failed_copies"]
    assert failed["url"] == "https://publisher.example.com/paper.pdf"
    assert "placeholder" in failed["problem"]


def test_text_too_short_for_a_paper_is_refused_and_the_next_copy_is_read(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(bank_erosion_paper())
    web.route("publisher.example.com", "/", body_response(tiny_pdf("Bank erosion. Ana Ruiz. 2019."), "application/pdf"))
    web.route("eprints.example.ac.uk", "/", body_response(paper_pdf("Banks erode at bends."), "application/pdf"))

    result = workspace.run("research", "fetch", "P001", "--doi", "10.1029/2019WR026000").json()

    assert result["url"] == "https://eprints.example.ac.uk/26000/accepted.pdf"
    [failed] = result["failed_copies"]
    assert "too short" in failed["problem"]
    assert "29 characters" in failed["problem"]


def landing_page() -> bytes:
    """A repository's page for a paper: title, authors and a long abstract, but none of the paper's body."""
    abstract = " ".join([FILLER] * 60)
    return f"""<html><body><h1>Bank erosion and meander cutoff</h1><p>Ana Ruiz, Ben Ito</p>
    <h2>Abstract</h2><p>{abstract}</p><h2>Recommended Citation</h2><p>Ruiz, A. (2019). Water Resources Research.</p>
    <h2>Keywords</h2><p>rivers; erosion</p></body></html>""".encode()


def test_a_landing_page_with_no_body_sections_is_refused_and_the_next_copy_is_read(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(
        bank_erosion_paper(
            pdf_url="https://digitalcommons.example.edu/facpubs/1133",
            repository_pdf_url="https://eprints.example.ac.uk/26000/download",
        )
    )
    web.route("digitalcommons.example.edu", "/", body_response(landing_page(), "text/html; charset=utf-8"))
    web.route("eprints.example.ac.uk", "/", body_response(paper_pdf("Banks erode at bends."), "application/pdf"))

    result = workspace.run("research", "fetch", "P001", "--doi", "10.1029/2019WR026000").json()

    assert result["url"] == "https://eprints.example.ac.uk/26000/download"
    [failed] = result["failed_copies"]
    assert failed["url"] == "https://digitalcommons.example.edu/facpubs/1133"
    assert "landing page" in failed["problem"]


PMC_PDF = "https://pmc.ncbi.nlm.nih.gov/articles/PMC10530061/pdf/sciadv.adi8259.pdf"
PMC_ARTICLE = "https://pmc.ncbi.nlm.nih.gov/articles/PMC10530061/"


def pmc_article(finding: str) -> bytes:
    """PubMed Central's HTML page for a paper: the site's header and footer around the whole paper."""
    body = "\n".join(
        f"<h2>{line}</h2>" if line[:1].isdigit() or line == "References" else f"<p>{line}</p>"
        for line in paper_text(finding).split("\n")
    )
    return f"""<html><body><header>NCBI | PMC</header><article>{body}</article>
    <footer>HHS Vulnerability Disclosure</footer></body></html>""".encode()


def test_a_pmc_pdf_link_serving_its_placeholder_is_read_from_the_pmc_article_page(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(openalex_work("10.1126/sciadv.adi8259", "Subsidence", oa_status="gold", pdf_url=PMC_PDF))
    web.route("pmc.ncbi.nlm.nih.gov", "/articles/PMC10530061/pdf/", body_response(PLACEHOLDER, "text/html"))
    web.route("pmc.ncbi.nlm.nih.gov", "/articles/PMC10530061/", body_response(pmc_article("Land sinks."), "text/html"))

    result = workspace.run("research", "fetch", "P001", "--doi", "10.1126/sciadv.adi8259").json()

    assert result["url"] == PMC_ARTICLE
    assert "Land sinks." in Path(result["text_file"]).read_text(encoding="utf-8")
    assert result["failed_copies"] == [
        {"url": PMC_PDF, "problem": 'a download placeholder ("Preparing to download"), not the document'}
    ]
    assert result["open_access"] == {"status": "gold", "license": "cc-by", "version": "publishedVersion"}


def test_a_pmc_page_given_to_url_is_refused_and_not_requested_because_papers_come_through_doi(workspace, web):
    handle_sample_inbox(workspace)

    result = workspace.run("research", "fetch", "P001", "--url", PMC_ARTICLE)

    assert result.exit_code == 1
    assert "PubMed Central" in result.err
    assert "--doi" in result.err
    assert web.sent == []


GARBLED_FINDING = "Land sank at rates from {2}10 to 2 mm/yr, with natural subsidence of 0.9 {6} 0.7 mm/yr."


def test_a_minus_and_a_plus_minus_drawn_in_a_symbol_font_are_repaired(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(openalex_work("10.1038/srep02710", "Venice", oa_status="gold", pdf_url="https://www.nature.com/srep02710.pdf"))
    web.route("www.nature.com", "/", body_response(paper_pdf("Venice sinks.", GARBLED_FINDING), "application/pdf"))

    result = workspace.run("research", "fetch", "P001", "--doi", "10.1038/srep02710").json()

    text = Path(result["text_file"]).read_text(encoding="utf-8")
    assert "from \u221210 to 2 mm/yr" in text
    assert "0.9 \u00b1 0.7 mm/yr" in text
    assert result["symbols_repaired"] == 2
    assert result["check_numbers"] == []


def test_numbers_that_look_garbled_in_an_unknown_font_are_flagged_to_check_against_the_pdf(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(openalex_work("10.1038/srep02710", "Venice", oa_status="gold", pdf_url="https://www.nature.com/srep02710.pdf"))
    garbled_in_plain_text = GARBLED_FINDING.replace("{", "").replace("}", "")
    table_row = "1960-10-15 151 43 1 44 3 39 6 15 86 130"  # a table of counts, not a garbled "±"
    web.route(
        "www.nature.com", "/", body_response(paper_pdf("Venice sinks.", garbled_in_plain_text, table_row), "application/pdf")
    )

    result = workspace.run("research", "fetch", "P001", "--doi", "10.1038/srep02710").json()

    assert "from 210 to 2 mm/yr" in Path(result["text_file"]).read_text(encoding="utf-8")
    assert result["symbols_repaired"] == 0
    assert result["check_numbers"] == [
        '"from 210 to 2" may be "from \u221210 to 2"',
        '"0.9 6 0.7" may be "0.9 \u00b1 0.7"',
    ]


def write_brief(workspace, brief):
    path = workspace.root / "brief.json"
    path.write_text(json.dumps(brief), encoding="utf-8")
    return workspace.run("research", "write", "P001", str(path))


def test_when_every_copy_fails_each_is_listed_and_the_paper_cannot_count_as_read(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(*brief_works())  # S2 of the sample brief, 10.1029/2019WR026000, has one open copy
    web.route("eprints.example.ac.uk", "/", body_response(PLACEHOLDER, "text/html"))

    fetched = workspace.run("research", "fetch", "P001", "--doi", "10.1029/2019WR026000")

    assert fetched.exit_code == 1
    assert "https://eprints.example.ac.uk/26000/accepted.pdf: a download placeholder" in fetched.err
    assert "full_text_read" in fetched.err
    brief = valid_brief()
    brief["sources"][1]["full_text_read"] = True
    written = write_brief(workspace, brief)
    assert written.exit_code == 1
    assert "S2: marked as read in full" in written.err


def test_a_paper_counts_as_read_only_through_a_doi_fetch_of_its_doi(workspace, web, openalex):
    handle_sample_inbox(workspace)
    openalex.add(*brief_works())
    copy_on_an_agency_site = "https://pubs.usgs.gov/publication/meander-rates.pdf"
    web.route("pubs.usgs.gov", "/publication/", body_response(paper_pdf("Bare banks erode fast."), "application/pdf"))
    assert workspace.run("research", "fetch", "P001", "--url", copy_on_an_agency_site).exit_code == 0
    brief = valid_brief()
    brief["sources"][0].update(oa_url=copy_on_an_agency_site, full_text_read=True)

    written = write_brief(workspace, brief)

    assert written.exit_code == 1
    assert "S1: marked as read in full" in written.err
    assert "--doi 10.5194/esurf-8-1-2020" in written.err


def test_a_copy_logged_before_fetch_checked_for_full_text_does_not_count_as_read(workspace, openalex):
    handle_sample_inbox(workspace)
    openalex.add(*brief_works())
    research = workspace.media / "productions" / "P001" / "research"
    research.mkdir(parents=True)
    (research / "10-5194-esurf-8-1-2020.txt").write_text("Preparing to download ...\n", encoding="utf-8")
    old_record = {  # what fetch logged for a placeholder before it checked
        "doi": "10.5194/esurf-8-1-2020", "url": PDF_URL, "text_file": str(research / "10-5194-esurf-8-1-2020.txt"),
        "characters": 25, "at": "2026-12-02T09:00:00+00:00",
    }
    (research / "fetched.json").write_text(json.dumps({"copies": [old_record]}), encoding="utf-8")
    brief = valid_brief()
    brief["sources"][0]["full_text_read"] = True

    written = write_brief(workspace, brief)

    assert written.exit_code == 1
    assert "S1: marked as read in full" in written.err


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


def test_an_agency_page_serving_a_bot_check_placeholder_is_refused(workspace, web):
    handle_sample_inbox(workspace)
    check = b"<html><head><title>Just a moment...</title></head><body><p>Just a moment...</p></body></html>"
    web.route("www.usgs.gov", "/special-topics/rivers", body_response(check, "text/html", status=200))

    result = workspace.run("research", "fetch", "P001", "--url", "https://www.usgs.gov/special-topics/rivers")

    assert result.exit_code == 1
    assert 'a download placeholder ("Just a moment")' in result.err
    assert "Nothing written." in result.err


def fetch_agency_page(workspace, web, url):
    """`fetch --url` on `url`, whose host serves a short agency page."""
    web.route(urlsplit(url).hostname, "/", body_response(b"<html><body><p>Storm barrier study.</p></body></html>", "text/html"))
    return workspace.run("research", "fetch", "P001", "--url", url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.usace.army.mil/Missions/Civil-Works/Project-Planning/nynjhats/",  # US Army Corps of Engineers
        "https://www.isprambiente.gov.it/it/attivita/acqua/laguna-di-venezia",  # Italy's ISPRA
        "https://www.miteco.gob.es/es/agua/temas/default.aspx",  # Spain's environment ministry
        "https://www.gov.br/ana/pt-br/assuntos/monitoramento-e-eventos-criticos",  # Brazil's water agency
        "https://www.meteoswiss.admin.ch/climate/the-climate-of-switzerland.html",  # MeteoSwiss
    ],
)
def test_an_agency_on_a_government_only_domain_is_read(workspace, web, url):
    handle_sample_inbox(workspace)

    result = fetch_agency_page(workspace, web, url)

    assert result.exit_code == 0, result.err
    assert "Storm barrier study." in Path(result.json()["text_file"]).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "url",
    [
        "https://historicengland.org.uk/research/current/threats/flooding/",  # Historic England
        "https://www.rijkswaterstaat.nl/water/waterbeheer/bescherming-tegen-het-water",  # the Dutch water agency
        "https://opendata.dwd.de/climate_environment/CDC/",  # Germany's weather service
        "https://www.knmi.nl/kennis-en-datacentrum/achtergrond/zeespiegelstijging",  # the Dutch weather institute
    ],
)
def test_an_agency_on_a_generic_domain_is_read_by_its_exact_host(workspace, web, url):
    handle_sample_inbox(workspace)

    result = fetch_agency_page(workspace, web, url)

    assert result.exit_code == 0, result.err


@pytest.mark.parametrize(
    "url",
    [
        "https://www.riverfacts.org.uk/flooding",  # same generic domain as Historic England
        "https://www.weather-blog.de/dwd-forecasts",  # same country domain as the DWD
        "https://notdwd.de/climate",  # a name that ends like the DWD's
    ],
)
def test_a_site_on_the_same_generic_domain_as_a_listed_agency_is_refused(workspace, web, url):
    handle_sample_inbox(workspace)

    result = workspace.run("research", "fetch", "P001", "--url", url)

    assert result.exit_code == 1
    assert web.sent == []


def test_a_page_that_is_not_an_agency_site_is_refused_and_not_requested(workspace, web):
    handle_sample_inbox(workspace)

    result = workspace.run("research", "fetch", "P001", "--url", "https://www.nytimes.com/2026/11/rivers.html")

    assert result.exit_code == 1
    assert "agency" in result.err
    assert web.sent == []


def test_the_refusal_names_the_host_and_where_the_agency_site_list_lives(workspace, web):
    handle_sample_inbox(workspace)

    result = workspace.run("research", "fetch", "P001", "--url", "https://www.comune.venezia.it/it/maree")

    assert result.exit_code == 1
    assert "www.comune.venezia.it isn't on the agency site list (`AGENCY_DOMAINS` in media_pipeline/full_text.py)" in result.err
    assert "the creator can approve adding it" in result.err
    assert result.err.rstrip().endswith("Nothing written.")


def test_an_address_without_https_is_refused_with_how_to_write_it(workspace, web):
    handle_sample_inbox(workspace)

    result = workspace.run("research", "fetch", "P001", "--url", "www.usace.army.mil/Missions/Civil-Works/")

    assert result.exit_code == 1
    assert "not an http or https address" in result.err
    assert "agency site list" not in result.err
    assert "Nothing written." in result.err
    assert web.sent == []


# NOAA's sea-level trend page for The Battery, which answered 301 to plain http on 2026-12-02. Plain http
# timed out from the creator's network; the same address on https answered in 0.3 s.
TIDE_TRENDS = "https://tidesandcurrents.noaa.gov/sltrends/sltrends_station.shtml?id=8518750"
TIDE_TRENDS_MOVED = "tidesandcurrents.noaa.gov/trends-and-extremes/sea-level-trends/station/8518750"


def schemes(sent) -> set[str]:
    return {urlsplit(request.url).scheme for request in sent}


def test_an_agency_redirect_to_plain_http_is_followed_on_https_instead(workspace, web):
    handle_sample_inbox(workspace)
    web.route("tidesandcurrents.noaa.gov", "/sltrends/", redirect_response(f"http://{TIDE_TRENDS_MOVED}"))
    page = b"<html><body><h1>Relative Sea Level Trend</h1><p>2.88 mm/year at The Battery.</p></body></html>"
    web.route("tidesandcurrents.noaa.gov", "/trends-and-extremes/", body_response(page, "text/html"))

    result = workspace.run("research", "fetch", "P001", "--url", TIDE_TRENDS)

    assert result.exit_code == 0, result.err
    assert "2.88 mm/year at The Battery." in Path(result.json()["text_file"]).read_text(encoding="utf-8")
    assert [request.url for request in web.sent] == [TIDE_TRENDS, f"https://{TIDE_TRENDS_MOVED}"]
    assert schemes(web.sent) == {"https"}


def test_when_the_https_address_also_sends_it_to_plain_http_the_fetch_gives_up_without_plain_http(workspace, web):
    handle_sample_inbox(workspace)
    web.route("tidesandcurrents.noaa.gov", "/", redirect_response(f"http://{TIDE_TRENDS_MOVED}"))

    result = workspace.run("research", "fetch", "P001", "--url", TIDE_TRENDS)

    assert result.exit_code == 1
    assert "tidesandcurrents.noaa.gov keeps redirecting to plain http, even from https" in result.err
    assert "Nothing written." in result.err
    assert schemes(web.sent) == {"https"}
    assert len(web.sent) == 2


def test_when_the_https_address_cannot_be_reached_the_fetch_says_why_it_tried_https(workspace, web):
    handle_sample_inbox(workspace)
    web.route("tidesandcurrents.noaa.gov", "/sltrends/", redirect_response(f"http://{TIDE_TRENDS_MOVED}"))

    def timed_out(request):  # what `web._send` raises when a host doesn't answer
        raise PipelineError("Could not reach tidesandcurrents.noaa.gov: timed out")

    web.route("tidesandcurrents.noaa.gov", "/trends-and-extremes/", timed_out)

    result = workspace.run("research", "fetch", "P001", "--url", TIDE_TRENDS)

    assert result.exit_code == 1
    assert "Could not reach tidesandcurrents.noaa.gov: timed out" in result.err
    assert "redirected to plain http, so the same address was tried on https" in result.err
    assert "Nothing written." in result.err
    assert schemes(web.sent) == {"https"}


def test_a_redirect_off_the_agency_site_list_is_not_followed(workspace, web):
    handle_sample_inbox(workspace)
    web.route("www.fema.gov", "/flood-maps/", redirect_response("https://www.flood-maps-online.com/fema/"))
    web.route("www.flood-maps-online.com", "/", body_response(b"<html><body><p>Flood maps.</p></body></html>", "text/html"))

    result = workspace.run("research", "fetch", "P001", "--url", "https://www.fema.gov/flood-maps/")

    assert result.exit_code == 1
    assert "it redirects to www.flood-maps-online.com, which wasn't followed" in result.err
    assert "www.flood-maps-online.com isn't on the agency site list" in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert [request.host for request in web.sent] == ["www.fema.gov"]


# FEMA's Technical Bulletin 2. Every fema.gov address answered 403 on 2026-12-02, even to curl with a
# browser's User-Agent.
FEMA_BULLETIN = "https://www.fema.gov/sites/default/files/2020-07/fema_tb2_flood_damage-resistant_materials.pdf"


def test_a_403_from_fema_names_the_copies_that_work_instead(workspace, web):
    handle_sample_inbox(workspace)
    web.route("www.fema.gov", "/", body_response(b"<html><body>Access Denied</body></html>", "text/html", status=403))

    result = workspace.run("research", "fetch", "P001", "--url", FEMA_BULLETIN)

    assert result.exit_code == 1
    assert f"Could not read {FEMA_BULLETIN}: HTTP 403." in result.err
    assert "fema.gov refuses automated reads" in result.err
    assert "a state agency's copy" in result.err
    assert "prod-dnrc.mt.gov" in result.err
    assert "Access Denied" not in result.err
    assert result.err.rstrip().endswith("Nothing written.")


def test_a_403_from_an_agency_not_known_to_block_reads_says_only_the_status(workspace, web):
    handle_sample_inbox(workspace)
    web.route("www.usgs.gov", "/", body_response(b"Forbidden", "text/plain", status=403))

    result = workspace.run("research", "fetch", "P001", "--url", "https://www.usgs.gov/special-topics/rivers")

    assert result.exit_code == 1
    assert "HTTP 403. Nothing written." in result.err
    assert "refuses automated reads" not in result.err
