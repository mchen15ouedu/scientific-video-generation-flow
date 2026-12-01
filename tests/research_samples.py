"""Sample scholarly-index records, shaped like the real APIs' JSON, and a fake OpenAlex."""

from __future__ import annotations

from fake_web import FakeWeb, json_response


def openalex_work(
    doi: str,
    title: str,
    *,
    year: int = 2020,
    venue: str = "Earth Surface Dynamics",
    authors: tuple[str, ...] = ("Ana Ruiz",),
    oa_status: str = "gold",
    pdf_url: str | None = None,
    landing_page_url: str | None = None,
    license: str | None = "cc-by",
    abstract: str = "Rivers migrate sideways.",
    type: str = "article",
    cited_by: int = 10,
    is_retracted: bool = False,
    repository_pdf_url: str | None = None,
) -> dict:
    """One OpenAlex work as the API returns it (fields trimmed to what `select` asks for)."""
    is_oa = oa_status != "closed"
    landing = landing_page_url or f"https://doi.org/{doi}"
    source = {"display_name": venue, "type": "journal"}
    primary = {
        "is_oa": is_oa and oa_status not in ("green",),
        "landing_page_url": landing,
        "pdf_url": pdf_url if oa_status not in ("green", "closed") else None,
        "source": source,
        "license": license if is_oa else None,
        "version": "publishedVersion",
    }
    locations = [primary]
    if repository_pdf_url:
        locations.append(
            {
                "is_oa": True,
                "landing_page_url": repository_pdf_url.rsplit("/", 1)[0],
                "pdf_url": repository_pdf_url,
                "source": {"display_name": "A Repository", "type": "repository"},
                "license": license,
                "version": "acceptedVersion",
            }
        )
    oa_locations = [location for location in locations if location["is_oa"]]
    best = oa_locations[0] if oa_locations else None
    index: dict[str, list[int]] = {}
    for position, word in enumerate(abstract.split()):
        index.setdefault(word, []).append(position)
    return {
        "id": f"https://openalex.org/W{abs(hash(doi)) % 10**10}",
        "doi": f"https://doi.org/{doi}",
        "title": title,
        "publication_year": year,
        "type": type,
        "cited_by_count": cited_by,
        "is_retracted": is_retracted,
        "authorships": [{"author": {"display_name": name}} for name in authors],
        "primary_location": primary,
        "locations": locations,
        "open_access": {
            "is_oa": is_oa,
            "oa_status": oa_status,
            "oa_url": (best["pdf_url"] or best["landing_page_url"]) if best else None,
        },
        "best_oa_location": best,
        "abstract_inverted_index": index or None,
    }


def brief_works() -> list[dict]:
    """The OpenAlex records behind the papers in `valid_brief`."""
    return [
        openalex_work(
            "10.5194/esurf-8-1-2020",
            "Meander migration rates in alluvial rivers",
            oa_status="gold",
            pdf_url="https://esurf.copernicus.org/articles/8/1/2020/esurf-8-1-2020.pdf",
        ),
        openalex_work(
            "10.1029/2019WR026000",
            "Bank erosion and meander cutoff",
            oa_status="green",
            repository_pdf_url="https://eprints.example.ac.uk/26000/accepted.pdf",
        ),
        openalex_work(
            "10.1038/s41561-019-0491-7",
            "A tenfold slowdown in river meander migration driven by plant life",
            oa_status="closed",
        ),
        # Known to OpenAlex but not usable as Sources:
        openalex_work(
            "10.1000/retracted-meanders",
            "Meanders explained (retracted)",
            oa_status="green",
            repository_pdf_url="https://eprints.example.ac.uk/1/retracted.pdf",
            is_retracted=True,
        ),
        openalex_work(
            "10.31223/x5meander",
            "A preprint about meanders",
            oa_status="green",
            repository_pdf_url="https://eartharxiv.org/1/preprint.pdf",
            type="preprint",
        ),
    ]


def valid_brief() -> dict:
    """A Research Brief for P001 (Why do rivers meander?) that passes every check."""
    return {
        "sources": [
            {
                "id": "S1",
                "type": "paper",
                "citation": "Ruiz, A. & Ito, B. (2020). Meander migration rates in alluvial rivers. Earth Surface Dynamics.",
                "doi": "10.5194/esurf-8-1-2020",
                "open_access": "gold",
                "oa_url": "https://esurf.copernicus.org/articles/8/1/2020/esurf-8-1-2020.pdf",
                "full_text_read": False,
                "finding": "Bends on rivers with bare banks move sideways about twice as fast as bends held by roots.",
            },
            {
                "id": "S2",
                "type": "paper",
                "citation": "Okafor, K. (2019). Bank erosion and meander cutoff. Water Resources Research.",
                "doi": "10.1029/2019WR026000",
                "open_access": "green",
                "oa_url": "https://eprints.example.ac.uk/26000/accepted.pdf",
                "full_text_read": False,
                "finding": "A loop is cut off when the river breaks through the narrow neck between two bends.",
            },
            {
                "id": "S3",
                "type": "paper",
                "citation": "Ielpi, A. & Lapôtre, M. (2020). A tenfold slowdown in river meander migration driven by plant life. Nature Geoscience.",
                "doi": "10.1038/s41561-019-0491-7",
                "open_access": "closed",
                "full_text_read": False,
                "finding": "Rivers with plants on their banks migrate about ten times more slowly than rivers without.",
            },
            {
                "id": "S4",
                "type": "agency-report",
                "citation": "U.S. Geological Survey (2019). How rivers bend. Fact Sheet 2019-3001.",
                "link": "https://pubs.usgs.gov/fs/2019/3001/",
                "open_access": "public",
                "full_text_read": False,
                "finding": "Water runs fastest on the outside of a bend, eroding that bank while sand builds up inside.",
            },
            {
                "id": "S5",
                "type": "agency-dataset",
                "citation": "U.S. Geological Survey (2021). Mississippi River channel positions, 1930-2020.",
                "link": "https://www.sciencebase.gov/catalog/item/mississippi-channels",
                "open_access": "public",
                "full_text_read": False,
                "finding": "Mapped channel lines show some Mississippi bends moving hundreds of metres in 90 years.",
            },
        ],
        "claims": [
            {"claim": "River bends migrate as the outer bank erodes and the inner bank builds up.", "sources": ["S1", "S4"]},
            {"claim": "Bare banks let bends migrate faster than banks held by plant roots.", "sources": ["S1", "S3"]},
            {"claim": "A meander loop is cut off when the river breaks through its narrow neck.", "sources": ["S2"]},
            {"claim": "Some Mississippi bends moved hundreds of metres in 90 years.", "sources": ["S5"]},
        ],
        "evidence_gaps": {
            "limits": ["Most migration rates come from a few dozen well-studied rivers."],
            "disagreements": ["How much plants slowed rivers differs by a factor of two between S1 and S3."],
            "open_questions": ["How will bigger floods change migration rates?"],
        },
        "news_pegs": [
            {
                "id": "N1",
                "title": "Mississippi bend threatens highway",
                "outlet": "Example News",
                "url": "https://news.example.com/mississippi-bend",
                "date": "2026-11-20",
            }
        ],
        "creator_papers": [],
    }


def tiny_pdf(text: str) -> bytes:
    """A valid one-page PDF whose only content is `text`."""
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


class FakeOpenAlex:
    """api.openalex.org/works: search, filter by DOI, and single-work lookup."""

    def __init__(self, web: FakeWeb):
        self.works: dict[str, dict] = {}
        self.search_results: list[dict] = []
        web.route("api.openalex.org", "/works", self._answer)

    def add(self, *works: dict) -> None:
        for work in works:
            self.works[work["doi"].removeprefix("https://doi.org/").lower()] = work

    def _answer(self, sent):
        if sent.path.startswith("/works/doi:"):
            work = self.works.get(sent.path.removeprefix("/works/doi:").lower())
            return json_response(work) if work else json_response({"error": "not found"}, status=404)
        filters = sent.params.get("filter", "")
        doi_filter = next((f for f in filters.split(",") if f.startswith("doi:")), None)
        if doi_filter:
            wanted = [doi.lower() for doi in doi_filter.removeprefix("doi:").split("|")]
            results = [self.works[doi] for doi in wanted if doi in self.works]
        else:
            results = self.search_results
        return json_response({"meta": {"count": len(results), "page": 1}, "results": results})
