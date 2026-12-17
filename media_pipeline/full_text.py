"""Full text for the research stage, read only from open-access copies or agency sites.

- A paper is fetched by DOI, the only route that lets a paper count as read in
  the Research Brief. OpenAlex says whether it is open access and where the open
  copies are; a closed paper is refused, and its publisher is never asked for it.
  Claude works from the abstract instead. The copies are tried in turn until one
  gives the paper's full text: a download placeholder, a landing page or text too
  short for a paper is refused (`_not_full_text`), and a PubMed Central PDF is
  followed by its article page.
- An agency report or dataset page is fetched by URL, only from a government or
  intergovernmental science agency's site (`AGENCY_DOMAINS`, the agency site
  list, whose additions the creator approves), and never from PubMed Central,
  which holds papers. A refusal names the host and where the list lives. A
  page's redirect is followed only to another site on the list, and a 403 from a site
  known to refuse automated reads (`BOT_BLOCKING_AGENCIES`) says what to read instead.
- In PDF text, characters a known symbol font garbles are repaired
  (`SYMBOL_FONTS`), and numbers that still look garbled are listed to check.

The text is saved under the Production's media folder (outside OneDrive), and
every copy read is logged there so the Research Brief can be checked against it.
Every request goes through `web.get`, which tests replace with a fake web.
"""

from __future__ import annotations

import io
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlsplit

from media_pipeline import scholarly, web
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import write_text_atomic
from media_pipeline.paths import Paths

# The agency site list: a host on one of these domains, or under it, is an agency site. The creator
# approves each addition. A suffix goes in only when only governments can register under it; an agency
# on a generic domain (.org, .de, .nl, ...) goes in as its exact host, with a comment naming the agency.
AGENCY_DOMAINS = (
    # Domains only governments can register under.
    "gov", "gov.uk", "gov.au", "govt.nz", "gc.ca", "gouv.fr", "go.jp", "gov.in",
    "gov.it", "gob.es", "gov.br", "admin.ch",  # Italy, Spain, Brazil, the Swiss federal administration
    "mil",  # the US military, and the US Army Corps of Engineers (usace.army.mil)
    "int",  # intergovernmental bodies: WMO, ECMWF, ...
    "europa.eu",  # the European Union's institutions
    # Agencies on generic domains, by exact host.
    "canada.ca",  # the Government of Canada
    "copernicus.eu",  # the EU's Copernicus Earth observation programme
    "ipcc.ch",  # the Intergovernmental Panel on Climate Change
    "un.org",  # the United Nations
    "unep.org",  # the UN Environment Programme
    "unesco.org",  # UNESCO
    "fao.org",  # the UN Food and Agriculture Organization
    "ucar.edu",  # the University Corporation for Atmospheric Research, which runs NCAR for the US
    "bgs.ac.uk",  # the British Geological Survey
    "ceh.ac.uk",  # the UK Centre for Ecology & Hydrology
    "historicengland.org.uk",  # Historic England, England's public body for historic places
    "rijkswaterstaat.nl",  # Rijkswaterstaat, the Dutch national water and infrastructure agency
    "knmi.nl",  # KNMI, the Royal Netherlands Meteorological Institute
    "dwd.de",  # DWD, Germany's national weather service
)

# Agency sites that refuse the pipeline's reads with HTTP 403, by domain, and where their publications can
# be read instead (`research fetch --url` on the copy). Found in the first real-Idea test, 2026-12-02.
BOT_BLOCKING_AGENCIES = {
    # Every address answered 403, even to curl with a browser's User-Agent.
    "fema.gov": (
        "a state agency's copy of the same publication on its .gov site, such as a state floodplain office's "
        "(P002 read FEMA's Technical Bulletin 2 from Montana's, prod-dnrc.mt.gov)"
    ),
    # The US Department of Transportation's library. No copy that works is known yet.
    "rosap.ntl.bts.gov": (
        "the issuing agency's own copy of the report, for example on fhwa.dot.gov for a Federal Highway "
        "Administration report. No copy known to work yet"
    ),
}

# What a page says while it stands in for the document it should serve.
PLACEHOLDER_PHRASES = (
    "Preparing to download",  # PubMed Central's PDF interstitial
    "Just a moment", "Checking your browser", "Verify you are human", "Enable JavaScript",  # bot checks
)
PLACEHOLDER_MAX_CHARACTERS = 2000  # characters; a page this short showing one of the phrases is only a placeholder
# Characters; the shortest real papers read so far ran past 30,000, while the placeholders and landing
# pages saved as full text ran 80 to 3,401.
MIN_PAPER_CHARACTERS = 5000
# A paper's body: section headings at the start of a line, numbered or not. A landing page has none.
BODY_HEADING = re.compile(
    r"^[ \t]*(?:\d+(?:\.\d+)*\.?[ \t]*)?(introduction|background|materials and methods|methods|methodology|"
    r"study area|results|discussion|conclusions?|references|acknowledge?ments)\b",
    re.IGNORECASE | re.MULTILINE,
)
MIN_BODY_HEADINGS = 2  # different headings; a letter with only Methods and References still has two
# A PubMed Central PDF link, on the current host or the old one. It often serves a "Preparing to
# download" page to scripts, so its article page (the same paper as HTML) is tried next.
PMC_PDF = re.compile(r"https?://(?:pmc\.ncbi\.nlm\.nih\.gov|www\.ncbi\.nlm\.nih\.gov/pmc)/articles/(PMC\d+)/pdf\b", re.I)
# Any PubMed Central page. PMC is on nih.gov, an agency site, but it holds papers, read only through `--doi`.
PMC_PAGE = re.compile(r"https?://(?:pmc\.ncbi\.nlm\.nih\.gov|www\.ncbi\.nlm\.nih\.gov/pmc)(?:[/?#]|$)", re.I)
MINUS, PLUS_MINUS = "\u2212", "\u00b1"  # the true minus sign (not a hyphen) and the plus-minus sign
# Math fonts in publishers' PDFs whose character codes pypdf reads as plain digits, by font name (a
# subset's "ABCDEF+" prefix dropped): what each code really draws. Only codes seen garbled in real papers.
SYMBOL_FONTS = {
    "MathematicalPi-One": {"2": MINUS, "6": PLUS_MINUS},
}
# What such a font leaves in text when it is not in `SYMBOL_FONTS`, as in Tosi et al. 2013:
# "0.9 6 0.7" for "0.9 ± 0.7" (a decimal on one side, and not inside a row of numbers) ...
PLUS_MINUS_AS_6 = re.compile(r"(?<![\d.] )(?<![\d.])(\d+(?:\.\d+)?) 6 (\d+(?:\.\d+)?)(?![\d.])(?! \d)")
# ... and "from 210 to 2" for "from −10 to 2" (a range that starts with 2 and runs downward).
MINUS_AS_2 = re.compile(r"\bfrom 2(\d+(?:\.\d+)?) to (\d+(?:\.\d+)?)\b")


def fetch_open_access_paper(paths: Paths, code: str, doi: str) -> dict:
    work = scholarly.openalex_lookup(doi)
    if work is None:
        raise PipelineError(f"OpenAlex has no work with DOI {scholarly.normalize_doi(doi)}")
    status = work["open_access"]["status"]
    copies = sorted(work["open_access_copies"], key=lambda copy: not copy["url"].lower().endswith(".pdf"))
    if status in (None, "closed") or not copies:
        raise PipelineError(
            f"{work['doi']} has no open-access copy (status: {status}). Full text is read only from "
            "open-access copies; work from the abstract and record it as not read."
        )
    failures = []
    for url, copy in _addresses(copies):
        reading = _read(url)
        problem = reading.problem or _not_full_text(reading.text)
        if not problem:
            saved = _save(paths, code, url, reading.text, doi=work["doi"])
            return {
                **saved,
                "doi": work["doi"],
                "open_access": {"status": status, "license": copy["license"], "version": copy["version"]},
                "failed_copies": failures,
                **reading.symbol_report(),
            }
        failures.append({"url": url, "problem": problem})
    raise PipelineError(
        f"No open-access copy of {work['doi']} gave the paper's full text:\n  "
        + "\n  ".join(f"{failure['url']}: {failure['problem']}" for failure in failures)
        + "\nWork from the abstract and set full_text_read to false. Nothing written."
    )


def fetch_agency_page(paths: Paths, code: str, url: str) -> dict:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise PipelineError(
            f"{url} is not an http or https address. Give the page's full address, starting with https://. "
            "Nothing written."
        )
    if not is_agency_url(url):
        raise PipelineError(
            f"{url} is not on an agency site. `--url` reads only government or intergovernmental "
            f"agency pages. {not_on_agency_list(parts.hostname)} Read a paper with `--doi <DOI>`: it "
            "tries only the paper's open-access copies, and only a `--doi` fetch lets a paper count as read. "
            "Nothing written."
        )
    if PMC_PAGE.match(url):
        raise PipelineError(
            f"{url} is a paper's copy on PubMed Central. Papers are read only with `--doi <DOI>`, which tries "
            "the PMC copy among the paper's open-access copies; only a `--doi` fetch lets a paper count as read. "
            "Nothing written."
        )
    reading = _read(url, may_redirect_to=is_agency_url)
    problem = reading.problem or _placeholder_problem(reading.text)
    if problem:
        raise PipelineError(f"Could not read {url}: {problem}.{_what_to_do(url, reading)} Nothing written.")
    return {**_save(paths, code, url, reading.text, doi=None), **reading.symbol_report()}


def _what_to_do(url: str, reading: _Reading) -> str:
    """What a failed agency read says next: the list a redirect's target is off, or what works instead of
    a site known to refuse automated reads. Empty when there is nothing to add."""
    target = urlsplit(reading.redirected_to)
    if target.scheme in ("http", "https") and target.hostname:
        return " " + not_on_agency_list(target.hostname)
    blocking = _domain_of(urlsplit(url).hostname or "", BOT_BLOCKING_AGENCIES)
    if reading.status == 403 and blocking:
        return f" {blocking} refuses automated reads. Read a copy with `--url` instead: {BOT_BLOCKING_AGENCIES[blocking]}."
    return ""


def is_agency_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and _domain_of(parts.hostname or "", AGENCY_DOMAINS) is not None


def _domain_of(host: str, domains) -> str | None:
    """The entry of `domains` that `host` is, or is under; None when there is none."""
    host = host.lower()
    return next((domain for domain in domains if host == domain or host.endswith("." + domain)), None)


def not_on_agency_list(host: str) -> str:
    """What a refusal says about a host off the agency site list: where the list lives, and who adds to it."""
    return (
        f"{host} isn't on the agency site list (`AGENCY_DOMAINS` in media_pipeline/full_text.py). If it is a "
        "government or intergovernmental agency's own site, the creator can approve adding it to that list."
    )


def fetched_copies(paths: Paths, code: str) -> list[dict]:
    log = paths.research_log(code)
    return json.loads(log.read_text(encoding="utf-8"))["copies"] if log.exists() else []


@dataclass
class _Reading:
    """What one address gave: its text, or the problem that stopped it."""

    text: str = ""
    problem: str = ""
    status: int = 0  # the HTTP status of a reply that couldn't be read; 0 when there was none
    redirected_to: str = ""  # where a redirect the read didn't follow pointed
    pdf: bool = False
    symbols_repaired: int = 0  # characters drawn in a symbol font, translated back (`SYMBOL_FONTS`)

    def symbol_report(self) -> dict:
        return {
            "symbols_repaired": self.symbols_repaired,
            "check_numbers": _numbers_to_check(self.text) if self.pdf else [],
        }


def _read(url: str, may_redirect_to: Callable[[str], bool] | None = None) -> _Reading:
    try:
        response = web.get(url, may_redirect_to=may_redirect_to)
    except PipelineError as error:
        return _Reading(problem=str(error))
    if target := web.redirect_target(response):  # `web.get` follows every redirect `may_redirect_to` allows
        where = urlsplit(target).hostname or "an address that isn't on the web"
        return _Reading(problem=f"it redirects to {where}, which wasn't followed", status=response.status, redirected_to=target)
    if not response.ok:
        return _Reading(problem=f"HTTP {response.status}", status=response.status)
    repaired = 0
    pdf = response.content_type == "application/pdf" or response.body.startswith(b"%PDF")
    if pdf:
        text, repaired = _pdf_text(response.body)
    elif response.content_type in ("text/html", "application/xhtml+xml"):
        text = _html_text(response.body.decode(_charset(response), "replace"))
    elif response.content_type.startswith("text/"):
        text = response.body.decode(_charset(response), "replace")
    else:
        return _Reading(problem=f"not text or PDF ({response.content_type or 'no content type'})")
    text = text.strip()
    if not text:
        return _Reading(problem="no readable text")
    return _Reading(text=text, pdf=pdf, symbols_repaired=repaired)


def _addresses(copies: list[dict]):
    """(address, copy) to try in turn. A PMC PDF is followed by its article page, which serves the same paper."""
    tried = set()
    for copy in copies:
        pmc = PMC_PDF.match(copy["url"])
        for url in (copy["url"], pmc and f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc.group(1)}/"):
            if url and url not in tried:
                tried.add(url)
                yield url, copy


def _not_full_text(text: str) -> str:
    """Why `text` is not a paper's full text, or "" when it is."""
    placeholder = _placeholder_problem(text)
    if placeholder:
        return placeholder
    if len(text) < MIN_PAPER_CHARACTERS:
        return f"too short for a paper's full text ({len(text):,} characters; a paper has at least {MIN_PAPER_CHARACTERS:,})"
    headings = {match.group(1).lower() for match in BODY_HEADING.finditer(text)}
    if len(headings) < MIN_BODY_HEADINGS:
        return (
            "a landing page, not the paper: a title and abstract but no body sections "
            "(Introduction, Methods, Results, Discussion, References)"
        )
    return ""


def _placeholder_problem(text: str) -> str:
    """Why `text` is a page standing in for its document, or "" when it is not."""
    if len(text) > PLACEHOLDER_MAX_CHARACTERS:
        return ""
    lowered = text.lower()
    phrase = next((phrase for phrase in PLACEHOLDER_PHRASES if phrase.lower() in lowered), "")
    return f'a download placeholder ("{phrase}"), not the document' if phrase else ""


def _pdf_text(body: bytes) -> tuple[str, int]:
    """The PDF's text, and how many symbol-font characters were repaired in it."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    logging.getLogger("pypdf").setLevel(logging.ERROR)  # font warnings would flood stderr
    try:
        pages = [_page_text(page) for page in PdfReader(io.BytesIO(body)).pages]
    except (PdfReadError, ValueError, KeyError):
        return "", 0
    return "\n\n".join(text for text, _ in pages), sum(repaired for _, repaired in pages)


def _page_text(page) -> tuple[str, int]:
    """One page's text with symbol-font characters translated, and how many were.

    pypdf reads each run of text in its own font. A run in a font `SYMBOL_FONTS` knows is translated
    character by character. A page whose runs don't add up to pypdf's own text is left as pypdf read it.
    """
    runs: list[tuple[str, dict[str, str]]] = []
    text = page.extract_text(visitor_text=lambda run, cm, tm, font, size: runs.append((run, _symbol_table(font))))
    text = text or ""
    if not any(table for _, table in runs) or "".join(run for run, _ in runs) != text:
        return text, 0
    repaired = sum(character in table for run, table in runs for character in run)
    return "".join("".join(table.get(character, character) for character in run) for run, table in runs), repaired


def _numbers_to_check(text: str) -> list[str]:
    """Numbers in PDF text that look like a symbol font a repair missed, each with its likely reading."""
    found = [
        (match.start(), f'"{match.group(0)}" may be "{match.group(1)} {PLUS_MINUS} {match.group(2)}"')
        for match in PLUS_MINUS_AS_6.finditer(text)
        if "." in match.group(1) + match.group(2)
    ]
    found += [
        (match.start(), f'"{match.group(0)}" may be "from {MINUS}{match.group(1)} to {match.group(2)}"')
        for match in MINUS_AS_2.finditer(text)
        if float("2" + match.group(1)) > float(match.group(2))
    ]
    return [note for _, note in sorted(found)]


def _symbol_table(font) -> dict[str, str]:
    """What each character pypdf read in `font` really draws, for a font `SYMBOL_FONTS` knows."""
    name = str(font.get("/BaseFont", "")) if isinstance(font, dict) else ""
    return SYMBOL_FONTS.get(re.sub(r"^/?([A-Z]{6}\+)?", "", name), {})


class _TextOnly(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form", "template"}
    BLOCKS = {"p", "div", "section", "article", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skipping += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skipping:
            self._skipping -= 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skipping:
            self.parts.append(data)


def _html_text(markup: str) -> str:
    parser = _TextOnly()
    parser.feed(markup)
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def _charset(response: web.Response) -> str:
    match = re.search(r"charset=([\w-]+)", response.headers.get("content-type", ""))
    return match.group(1) if match else "utf-8"


def _save(paths: Paths, code: str, url: str, text: str, *, doi: str | None) -> dict:
    name = re.sub(r"[^a-z0-9]+", "-", (doi or urlsplit(url).netloc + urlsplit(url).path).lower()).strip("-")
    text_file = paths.research_dir(code) / f"{name[:100]}.txt"
    write_text_atomic(text_file, text + "\n")
    # full_text: the text passed the checks above; copies logged before fetch checked them lack it.
    log_copy(paths, code, {"doi": doi, "url": url, "text_file": str(text_file), "characters": len(text), "at": now(),
                           "full_text": True})
    return {"production": code, "url": url, "text_file": str(text_file), "characters": len(text)}


def log_copy(paths: Paths, code: str, record: dict) -> None:
    """Log one copy research saved: a text copy (`text_file`) or a dataset's data (`data_file`, with
    `dataset`, from `research.fetch_dataset`). It replaces any earlier record of the same file."""
    copies = [copy for copy in fetched_copies(paths, code) if _saved_file(copy) != _saved_file(record)]
    write_text_atomic(paths.research_log(code), json.dumps({"copies": [*copies, record]}, indent=2) + "\n")


def _saved_file(record: dict) -> str | None:
    return record.get("text_file") or record.get("data_file")
