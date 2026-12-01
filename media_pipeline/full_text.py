"""Full text for the research stage, read only from open-access copies or agency sites.

- A paper is fetched by DOI. OpenAlex says whether it is open access and where
  the open copies are; a closed paper is refused, and its publisher is never
  asked for it. Claude works from the abstract instead.
- An agency report or dataset page is fetched by URL, only from a government or
  intergovernmental science agency's site (`AGENCY_DOMAINS`).

The text is saved under the Production's media folder (outside OneDrive), and
every copy read is logged there so the Research Brief can be checked against it.
"""

from __future__ import annotations

import io
import json
import logging
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from media_pipeline import scholarly, web
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import write_text_atomic
from media_pipeline.paths import Paths

# A host on one of these domains, or under it, is an agency site.
AGENCY_DOMAINS = (
    "gov", "gov.uk", "gov.au", "govt.nz", "gc.ca", "canada.ca", "gouv.fr", "go.jp", "gov.in",
    "int",  # intergovernmental bodies: WMO, ECMWF, ...
    "europa.eu", "copernicus.eu", "ipcc.ch", "un.org", "unep.org", "unesco.org", "fao.org",
    "ucar.edu", "bgs.ac.uk", "ceh.ac.uk",
)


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
    for copy in copies:
        text, problem = _read(copy["url"])
        if text:
            saved = _save(paths, code, copy["url"], text, doi=work["doi"])
            return {
                **saved,
                "doi": work["doi"],
                "open_access": {"status": status, "license": copy["license"], "version": copy["version"]},
            }
        failures.append(f"{copy['url']}: {problem}")
    raise PipelineError(f"No open-access copy of {work['doi']} could be read:\n  " + "\n  ".join(failures))


def fetch_agency_page(paths: Paths, code: str, url: str) -> dict:
    if not is_agency_url(url):
        raise PipelineError(
            f"{url} is not on an agency site. `--url` reads only government or intergovernmental "
            "agency pages; read a paper with `--doi` so only its open-access copies are used."
        )
    text, problem = _read(url)
    if not text:
        raise PipelineError(f"Could not read {url}: {problem}")
    return _save(paths, code, url, text, doi=None)


def is_agency_url(url: str) -> bool:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme in ("http", "https") and any(
        host == domain or host.endswith("." + domain) for domain in AGENCY_DOMAINS
    )


def fetched_copies(paths: Paths, code: str) -> list[dict]:
    log = _log_path(paths, code)
    return json.loads(log.read_text(encoding="utf-8"))["copies"] if log.exists() else []


def _read(url: str) -> tuple[str | None, str]:
    """(text, "") on success, else (None, what went wrong)."""
    try:
        response = web.get(url)
    except PipelineError as error:
        return None, str(error)
    if not response.ok:
        return None, f"HTTP {response.status}"
    if response.content_type == "application/pdf" or response.body.startswith(b"%PDF"):
        text = _pdf_text(response.body)
    elif response.content_type in ("text/html", "application/xhtml+xml"):
        text = _html_text(response.body.decode(_charset(response), "replace"))
    elif response.content_type.startswith("text/"):
        text = response.body.decode(_charset(response), "replace")
    else:
        return None, f"not text or PDF ({response.content_type or 'no content type'})"
    text = text.strip()
    if not text:
        return None, "no readable text"
    return text, ""


def _pdf_text(body: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    logging.getLogger("pypdf").setLevel(logging.ERROR)  # font warnings would flood stderr
    try:
        reader = PdfReader(io.BytesIO(body))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except (PdfReadError, ValueError, KeyError):
        return ""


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
    record = {"doi": doi, "url": url, "text_file": str(text_file), "characters": len(text), "at": now()}
    copies = [c for c in fetched_copies(paths, code) if c["text_file"] != record["text_file"]]
    write_text_atomic(_log_path(paths, code), json.dumps({"copies": [*copies, record]}, indent=2) + "\n")
    return {"production": code, "url": url, "text_file": str(text_file), "characters": len(text)}


def _log_path(paths: Paths, code: str) -> Path:
    return paths.research_dir(code) / "fetched.json"
