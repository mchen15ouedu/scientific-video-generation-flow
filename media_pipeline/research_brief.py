"""The Research Brief format: the JSON Claude writes, its checks, and its Markdown.

Claude writes the brief as JSON (fields in `FIELDS`; see README.md, "Research
Brief"). `check` lists every rule it breaks; `render` turns a brief that passed
into the Production Doc's `## Research Brief` body.

The question chain (`chain`) is the ordered list of sub-questions research plans
before it searches: what it would take, the mechanism, a viewer's objections, the
consequences, and each hypothesis the creator wrote in the Idea. Each link names the
Source IDs that answer it, or says no Source was found, which the doc lists as a limit.
A hypothesis link also carries its verdict, shown near the top of the doc. A new kind
of link is one entry in `CHAIN_KINDS`.

The Reveal is one link of the chain (kind `reveal`): research asks "what does everyone
assume here, and is it right?". The link holds the `belief` a general viewer likely holds,
the evidence's `correction` and the Sources that show it, or `no_reveal`, why none was
found. `reveal` gives it to the script stage; the doc shows it near the top.

An `agency-dataset` Source that names a series a Graphics provider serves (a tide station,
a USGS monitoring location, Climate at a Glance, NASA POWER: `datasets.datasets_named`)
needs a logged `research dataset` fetch of that series, so its finding rests on the data.
That fetch also counts as reading the dataset in full.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from media_pipeline import datasets
from media_pipeline.creator_papers import DOI
from media_pipeline.full_text import is_agency_url, not_on_agency_list
from media_pipeline.production_doc import cell, count
from media_pipeline.scholarly import OPEN_ACCESS_UNKNOWN, normalize_doi
from media_pipeline.takes import spoken_text, words_of

# The brief's JSON fields: name -> (required, JSON type).
FIELDS = {
    "brief": {
        "sources": (True, list), "chain": (True, list), "claims": (True, list), "evidence_gaps": (True, dict),
        "news_pegs": (False, list), "creator_papers": (False, list),
    },
    "chain link": {
        "question": (True, str), "kind": (True, str), "sources": (True, list), "no_source_found": (False, bool),
        "verdict": (False, str), "belief": (False, str), "correction": (False, str), "no_reveal": (False, str),
    },
    "source": {
        "id": (True, str), "type": (True, str), "citation": (True, str), "doi": (False, str),
        "link": (False, str), "open_access": (True, str), "oa_url": (False, str),
        "full_text_read": (True, bool), "finding": (True, str),
    },
    "claim": {"claim": (True, str), "sources": (True, list)},
    "evidence_gaps": {"limits": (True, list), "disagreements": (True, list), "open_questions": (True, list)},
    "news peg": {"id": (True, str), "title": (True, str), "outlet": (True, str), "url": (True, str), "date": (True, str)},
    "creator paper": {"doi": (True, str), "source": (False, str), "not_relevant": (False, str)},
}
JSON_TYPE_WORDS = {str: "text", bool: "true or false", list: "a list", dict: "a JSON object"}

MIN_SOURCES, MAX_SOURCES = 5, 15
MIN_CHAIN = 2  # links: a chain of questions has at least two
TYPE_LABELS = {"paper": "Paper", "agency-report": "Agency report", "agency-dataset": "Agency dataset"}
PAPER_ACCESS = ("gold", "diamond", "green", "hybrid", "bronze", "closed")  # OpenAlex's oa_status words
AGENCY_ACCESS = (*PAPER_ACCESS, "public")
# OpenAlex work types that are not peer-reviewed papers.
NOT_PEER_REVIEWED = {
    "preprint", "posted-content", "dissertation", "paratext", "erratum", "retraction", "editorial",
    "peer-review", "supplementary-materials",
}
NEWS_TYPES = {"news", "social", "social-media", "blog", "press-release", "post", "tweet", "video", "podcast"}
# News and social sites: a link here is a News Peg, never a Source. Any host starting `news.` counts too.
NEWS_DOMAINS = (
    "x.com", "twitter.com", "facebook.com", "instagram.com", "tiktok.com", "youtube.com", "youtu.be",
    "reddit.com", "threads.net", "bsky.app", "linkedin.com", "medium.com", "substack.com",
    "nytimes.com", "washingtonpost.com", "theguardian.com", "bbc.com", "bbc.co.uk", "cnn.com", "foxnews.com",
    "reuters.com", "apnews.com", "npr.org", "nbcnews.com", "cbsnews.com", "abcnews.go.com", "usatoday.com",
    "wsj.com", "bloomberg.com", "forbes.com", "theatlantic.com", "vox.com", "axios.com", "msn.com",
    "yahoo.com", "sciencedaily.com", "phys.org", "eurekalert.org", "newsweek.com", "time.com",
)
NOT_READ = "Full text not read; finding from the abstract or summary."
# The kinds of link in the question chain -> how the doc labels one.
CHAIN_KINDS = {
    "condition": "what it would take",
    "mechanism": "the mechanism",
    "objection": "a viewer's objection",
    "consequence": "a consequence",
    "hypothesis": "your hypothesis",
    "reveal": "the Reveal",
}
REVEAL_FIELDS = ("belief", "correction", "no_reveal")  # only the Reveal link has these
# When research found no Reveal, the creator decides whether to go ahead: the doc says so, and so does the script.
EDGE_PUNCTUATION = ",.;:!?\"'()"  # stripped from a word before it is read as a number
NO_REVEAL_DECISION = ("You decide whether to go ahead without one: the Timed Script will say so, and your Script "
                      "Approval is your yes.")
# A hypothesis link's verdict -> how the doc shows it. Untested means no Source found.
VERDICTS = {"supported": "Supported", "contradicted": "Contradicted", "untested": "Untested"}


def check(brief, *, creator_dois: list[str], fetched: list[dict], look_up_papers) -> list[str]:
    """Every rule the brief breaks, so Claude can fix them all in one pass.

    `creator_dois` is the creator's papers list; `fetched` is the log of copies
    `research fetch` saved for this Production. `look_up_papers(dois)` returns
    OpenAlex records for the papers' DOIs; it is called only once the brief has
    the right shape. When it is None, or returns None because OpenAlex can't be
    asked, the OpenAlex checks wait: `needs_openalex` lists the papers they cover.
    """
    found = _shape_problems(brief)
    if found:
        return found
    works = look_up_papers(_paper_dois(brief)) if look_up_papers else None
    indexed = None if works is None else {work["doi"]: work for work in works}
    sources = brief["sources"]
    ids = [source["id"] for source in sources]
    if not MIN_SOURCES <= len(sources) <= MAX_SOURCES:
        found.append(
            f"The brief has {len(sources)} Sources; it needs {MIN_SOURCES} to {MAX_SOURCES}. If the evidence "
            "can't support the Question, Park it with `research park` instead of writing a thin Brief."
        )
    if ids != [f"S{n}" for n in range(1, len(sources) + 1)]:
        found.append(f"Source IDs must run S1 to S{len(sources)} in order; found {', '.join(ids)}.")
    for source in sources:
        found += _source_problems(source, fetched)
        if indexed is not None:
            found += _index_problems(source, indexed)
    pegs = brief.get("news_pegs", [])
    found += _chain_problems(brief["chain"], set(ids), {peg["id"] for peg in pegs})
    found += _claim_problems(brief["claims"], set(ids), {peg["id"] for peg in pegs})
    found += _gap_problems(brief["evidence_gaps"])
    found += _peg_problems(pegs)
    found += _creator_problems(brief.get("creator_papers", []), creator_dois, sources)
    return found


# Shape: the JSON has the fields and types `FIELDS` lists.


def _shape_problems(brief) -> list[str]:
    if not isinstance(brief, dict):
        return ["The brief must be a JSON object with sources, claims and evidence_gaps."]
    found = _field_problems(brief, "brief", "")
    if found:
        return found
    for key, kind in (("sources", "source"), ("chain", "chain link"), ("claims", "claim"), ("news_pegs", "news peg"),
                      ("creator_papers", "creator paper")):
        for n, item in enumerate(brief.get(key, []), 1):
            where = f"{kind} {n}"
            if not isinstance(item, dict):
                found.append(f"{where} must be a JSON object.")
                continue
            if kind == "source" and isinstance(item.get("id"), str):
                where = item["id"]
            found += _field_problems(item, kind, where)
            if kind in ("claim", "chain link") and isinstance(item.get("sources"), list):
                if not all(isinstance(cite, str) for cite in item["sources"]):
                    found.append(f'{where}: \'sources\' must list Source IDs as text, such as "S1".')
    gaps = brief["evidence_gaps"]
    found += _field_problems(gaps, "evidence_gaps", "evidence_gaps")
    for key in FIELDS["evidence_gaps"]:
        if isinstance(gaps.get(key), list) and not all(isinstance(item, str) for item in gaps[key]):
            found.append(f"evidence_gaps: '{key}' must be a list of one-line strings.")
    return found


def _field_problems(value: dict, kind: str, where: str) -> list[str]:
    """Missing required fields, fields of the wrong JSON type, and unknown fields."""
    fields = FIELDS[kind]
    prefix = f"{where}: " if where else ""
    found = []
    for key, (required, json_type) in fields.items():
        if key not in value:
            if required:
                found.append(f"{prefix}'{key}' is missing.")
        elif not isinstance(value[key], json_type):
            found.append(f"{prefix}'{key}' must be {JSON_TYPE_WORDS[json_type]}.")
    found += [
        f"{prefix}unknown field '{key}' (allowed: {', '.join(fields)})."
        for key in sorted(set(value) - set(fields))
    ]
    return found


# Sources: type, citation, finding, link, open-access status, and what was read.


def _source_problems(source: dict, fetched: list[dict]) -> list[str]:
    found = []
    where, kind = source["id"], source["type"]
    if kind in NEWS_TYPES:
        found.append(f"{where}: a {kind} item is not a Source. News and social posts go in news_pegs, never in sources.")
    elif kind not in TYPE_LABELS:
        found.append(f"{where}: type {kind!r} is not a Source type; use one of {', '.join(TYPE_LABELS)}.")
    for field in ("citation", "finding"):
        if not _one_line(source[field]):
            found.append(f"{where}: {field} must be one non-empty line of text.")

    doi = source.get("doi")
    if kind == "paper":
        if not _is_doi(doi):
            found.append(f"{where}: a paper needs its DOI, such as 10.1029/2019WR026000.")
        if "link" in source:
            found.append(f"{where}: a paper links through its DOI; leave out 'link'.")
    elif kind in TYPE_LABELS:
        link = source.get("link")
        if not _is_web_url(link):
            found.append(f"{where}: an agency Source needs a link (an http or https URL).")
        elif not is_agency_url(link) and not _news_host(link):
            found.append(
                f"{where}: link is on {urlsplit(link).hostname}, which is not an agency site. An agency report or "
                "dataset links to the government or intergovernmental agency that published it; anything else is "
                f"not an agency Source. {not_on_agency_list(urlsplit(link).hostname)}"
            )
        if doi is not None and not _is_doi(doi):
            found.append(f"{where}: {doi!r} is not a DOI.")

    status = source["open_access"]
    if kind == "paper":
        # Unknown only until OpenAlex can be asked: `check` passes it, `write` asks OpenAlex and refuses it.
        if status not in (*PAPER_ACCESS, OPEN_ACCESS_UNKNOWN):
            found.append(
                f"{where}: open_access {status!r} must be one of {', '.join(PAPER_ACCESS)} (OpenAlex's words), "
                f"or {OPEN_ACCESS_UNKNOWN} while OpenAlex can't be asked."
            )
    elif status not in AGENCY_ACCESS:
        found.append(
            f"{where}: open_access {status!r} must be one of {', '.join(PAPER_ACCESS)} (OpenAlex's words), "
            "or public for an agency publication."
        )
    if kind == "paper" and status in PAPER_ACCESS and status != "closed" and not _is_web_url(source.get("oa_url")):
        found.append(f"{where}: an open-access paper needs oa_url, the address of its open copy.")
    elif kind != "paper" and "oa_url" in source and not _is_web_url(source["oa_url"]):
        found.append(f"{where}: oa_url must be the http or https address of the copy you read.")

    if source["full_text_read"] and status == "closed":
        found.append(
            f"{where}: marked as read in full, but it is closed access. Full text is read only from open-access copies."
        )
    elif source["full_text_read"] and not _was_fetched(source, fetched):
        found.append(_not_fetched_problem(source))
    found += _dataset_problems(source, fetched)

    for field in ("link", "oa_url"):
        host = _news_host(source.get(field))
        if host:
            found.append(
                f"{where}: {field} is on {host}, a news or social site. That makes it a News Peg, "
                "which can never support a claim; cite the paper or agency report behind it instead."
            )
    return found


def _index_problems(source: dict, indexed: dict[str, dict]) -> list[str]:
    """A paper must exist in OpenAlex, be peer-reviewed and not retracted, and have the status OpenAlex gives it."""
    if source["type"] != "paper" or not _is_doi(source.get("doi")):
        return []
    where, doi = source["id"], normalize_doi(source["doi"])
    work = indexed.get(doi)
    if work is None:
        return [f"{where}: OpenAlex has no work with DOI {doi}. Check the DOI with `research lookup`."]
    found = []
    if work.get("retracted"):
        found.append(f"{where}: OpenAlex marks {doi} as retracted. A retracted paper cannot be a Source.")
    if work.get("type") in NOT_PEER_REVIEWED:
        found.append(f"{where}: OpenAlex lists {doi} as a {work['type']}, not a peer-reviewed paper.")
    actual = work["open_access"]["status"]
    if source["open_access"] == OPEN_ACCESS_UNKNOWN:
        found.append(_unknown_status_problem(where, doi, actual))
    elif source["open_access"] in PAPER_ACCESS and actual and source["open_access"] != actual:
        found.append(f"{where}: open_access is {source['open_access']}, but OpenAlex says {actual}.")
    return found


def _unknown_status_problem(where: str, doi: str, actual: str | None) -> str:
    """A paper drafted while OpenAlex was down, whose open-access status OpenAlex can now give."""
    if not actual:
        return f"{where}: open_access is unknown, and OpenAlex gives none for {doi} either. Check `research lookup`."
    copy = "" if actual == "closed" else ", and oa_url to the open copy `research lookup` lists"
    return f"{where}: open_access is unknown; OpenAlex says {actual}. Set open_access to {actual}{copy}."


def needs_openalex(brief) -> list[dict]:
    """The papers whose DOI and open-access status only OpenAlex can verify: `id`, `doi` and the `open_access` given.

    Empty for a brief without the right shape: its shape problems come first.
    """
    if _shape_problems(brief):
        return []
    return [
        {"id": source["id"], "doi": normalize_doi(source["doi"]), "open_access": source["open_access"]}
        for source in brief["sources"]
        if source["type"] == "paper" and _is_doi(source.get("doi"))
    ]


def _paper_dois(brief: dict) -> list[str]:
    dois = []
    for source in brief["sources"]:
        if source.get("type") == "paper" and _is_doi(source.get("doi")):
            doi = normalize_doi(source["doi"])
            if doi not in dois:
                dois.append(doi)
    return dois


def _was_fetched(source: dict, fetched: list[dict]) -> bool:
    doi = normalize_doi(source.get("doi"))
    if source["type"] == "paper":
        # Papers come only through `research fetch --doi`: only that fetch logs a DOI with its copy.
        # A copy logged before fetch checked for placeholders and landing pages lacks `full_text`.
        return any(doi and record.get("doi") == doi and record.get("full_text") for record in fetched)
    urls = {source.get("oa_url"), source.get("link")} - {None}
    if any((doi and record.get("doi") == doi) or record.get("url") in urls for record in fetched):
        return True
    return source["type"] == "agency-dataset" and _data_was_fetched(source, fetched)


def _data_was_fetched(source: dict, fetched: list[dict]) -> bool:
    """Whether `research dataset` logged a fetch of a series the Source names, from its agency."""
    return any(
        datasets.link_is_agencys(source.get("link"), record["dataset"]["provider"])
        and datasets.names_dataset(source, record["dataset"]["provider"], record["dataset"]["request"])
        for record in fetched if isinstance(record.get("dataset"), dict)
    )


def _dataset_problems(source: dict, fetched: list[dict]) -> list[str]:
    """An agency dataset a provider serves needs a logged fetch of its data behind its finding."""
    if source["type"] != "agency-dataset" or not _is_web_url(source.get("link")):
        return []
    named = datasets.datasets_named(source)
    if not named or _data_was_fetched(source, fetched):
        return []
    names = " and ".join(dict.fromkeys(datasets.dataset_name(request["provider"], request) for request in named))
    commands = " or ".join(f"`research dataset P### {_dataset_flags(request)}`" for request in named)
    return [
        f"{source['id']} names {names}, a dataset `research dataset` fetches, but no fetch of its data is logged. "
        f"Fetch it with {commands} (with any other fields it needs), and write the finding from the data it prints."
    ]


def _dataset_flags(request: dict) -> str:
    """"noaa-coops --station 8518750": a provider and the fields that name its dataset, as `research dataset` takes them."""
    return " ".join([request["provider"], *(f"--{key} {value}" for key, value in request.items() if key != "provider")])


def _not_fetched_problem(source: dict) -> str:
    where = source["id"]
    if source["type"] == "agency-dataset":
        return (f"{where}: marked as read in full, but no copy of it was saved with `research fetch`, and no fetch "
                "of its data with `research dataset`.")
    if source["type"] != "paper":
        return f"{where}: marked as read in full, but no copy of it was saved with `research fetch`."
    return (
        f"{where}: marked as read in full, but its full text was never saved with `research fetch P### --doi "
        f"{normalize_doi(source.get('doi'))}`. A paper counts as read only through a `--doi` fetch of its own DOI."
    )


# The question chain, claims, What the evidence doesn't say, News Pegs, the creator's papers.


def _chain_problems(chain: list[dict], source_ids: set[str], peg_ids: set[str]) -> list[str]:
    """Each sub-question is a question of a known kind, answered by Sources or marked as having none."""
    found = []
    if len(chain) < MIN_CHAIN:
        found.append(
            f"The question chain has {count(len(chain), 'link')}; plan at least {MIN_CHAIN} "
            "sub-questions before searching (the research skill, step 3)."
        )
    for number, link in enumerate(chain, 1):
        where = f"chain link {number}"
        question = link["question"]
        if not (_one_line(question) and question.strip().endswith("?")):
            found.append(f"{where}: question must be one line ending in '?'.")
        if link["kind"] not in CHAIN_KINDS:
            found.append(f"{where}: kind {link['kind']!r} is not a kind of link; use one of {', '.join(CHAIN_KINDS)}.")
        for cite in link["sources"]:
            if cite in peg_ids:
                found.append(f"{where} cites {cite}, a News Peg. A News Peg never answers a question.")
            elif _is_trend_id(cite):
                found.append(f"{where} cites {cite}, a trend source from the Trend check. A trend source shows what "
                             "audiences watch; it never answers a question.")
            elif cite not in source_ids:
                found.append(f"{where} cites {cite}, which is not a Source in this brief.")
        no_source = link.get("no_source_found", False)
        if not link["sources"] and not no_source:
            found.append(
                f"{where} ({question.strip()!r}) has no Source IDs. List the Sources that answer it, or set "
                "no_source_found to true when none was found: it becomes a limit."
            )
        elif link["sources"] and no_source:
            found.append(f"{where} lists Sources and sets no_source_found; give one or the other, not both.")
        found += _verdict_problems(link, where)
    found += _reveal_problems(chain)
    return found


def _reveal_problems(chain: list[dict]) -> list[str]:
    """The chain has one Reveal link, or says why research found none."""
    found = []
    reveals = 0
    for number, link in enumerate(chain, 1):
        where = f"chain link {number}"
        given = [field for field in REVEAL_FIELDS if field in link]
        if link["kind"] != "reveal":
            if given:
                found.append(f"{where}: only the Reveal link has {', '.join(given)}; leave it out.")
            continue
        reveals += 1
        if "no_reveal" in link and ("belief" in link or "correction" in link):
            found.append(f"{where} is the Reveal: give its belief and correction, or no_reveal, not both.")
        elif "no_reveal" not in link and not ("belief" in link and "correction" in link):
            found.append(f"{where} is the Reveal: give the belief and correction, both, or no_reveal saying why "
                         "none was found.")
        elif "no_reveal" not in link and not link["sources"]:
            found.append(f"{where} is the Reveal, so its correction needs the Sources that show it. With none, set "
                         "no_reveal to why none was found instead.")
        found += [f"{where}: {field} must be one non-empty line." for field in given if not _one_line(link[field])]
    if not reveals:
        found.append(
            "The question chain has no Reveal. Add a link of kind reveal asking what a viewer would assume here and "
            "whether it's right, with the belief, the evidence's correction and the Sources that show it, or "
            "no_reveal saying why none was found (the research skill, step 3)."
        )
    elif reveals > 1:
        found.append(f"The question chain has {reveals} Reveal links; a Production flips one belief, so keep one.")
    return found


def _verdict_problems(link: dict, where: str) -> list[str]:
    """A hypothesis link has a verdict: supported or contradicted by its Sources, or untested with none."""
    verdict = link.get("verdict")
    if link["kind"] != "hypothesis":
        return [] if verdict is None else [f"{where}: only a hypothesis link has a verdict; leave it out."]
    if verdict not in VERDICTS:
        given = "has no verdict" if verdict is None else f"has verdict {verdict!r}"
        return [f"{where} is a hypothesis and {given}; give one of {', '.join(VERDICTS)}."]
    if verdict == "untested" and link["sources"]:
        return [f"{where}: an untested hypothesis has no Source that tests it; list none and set no_source_found, "
                "or give the verdict its Sources support."]
    if verdict != "untested" and not link["sources"]:
        return [f"{where}: a {verdict} hypothesis needs the Source IDs that show it; with none, it is untested."]
    return []


def _claim_problems(claims: list[dict], source_ids: set[str], peg_ids: set[str]) -> list[str]:
    if not claims:
        return ["The claims table is empty; map each claim to the Source IDs that support it."]
    found = []
    cited: set[str] = set()
    for number, claim in enumerate(claims, 1):
        where = f"claim {number}"
        if not _one_line(claim["claim"]):
            found.append(f"{where}: the claim must be one non-empty line of text.")
        if not claim["sources"]:
            found.append(f"{where} cites no Source; every claim needs at least one Source ID.")
        for cite in claim["sources"]:
            if cite in peg_ids:
                found.append(f"{where} cites {cite}, a News Peg. A News Peg never supports a claim.")
            elif _is_trend_id(cite):
                found.append(f"{where} cites {cite}, a trend source from the Trend check. A trend source shows what "
                             "audiences watch; it never supports a claim.")
            elif cite not in source_ids:
                found.append(f"{where} cites {cite}, which is not a Source in this brief.")
            else:
                cited.add(cite)
    for source_id in sorted(source_ids - cited, key=lambda sid: (len(sid), sid)):
        found.append(f"{source_id} supports no claim. A Source must support at least one claim; otherwise leave it out.")
    return found


def _gap_problems(gaps: dict) -> list[str]:
    found = []
    for key in ("limits", "open_questions"):
        if not gaps[key]:
            found.append(f"evidence_gaps: '{key}' needs at least one item; every body of evidence has some.")
    for key in ("limits", "disagreements", "open_questions"):
        if not all(_one_line(item) for item in gaps[key]):
            found.append(f"evidence_gaps: every item in '{key}' must be one non-empty line.")
    return found


def _peg_problems(pegs: list[dict]) -> list[str]:
    found = []
    ids = [peg["id"] for peg in pegs]
    if ids != [f"N{n}" for n in range(1, len(pegs) + 1)]:
        found.append(f"News Peg IDs must run N1 to N{len(pegs)} in order; found {', '.join(ids)}.")
    for peg in pegs:
        where = peg["id"]
        for field in ("title", "outlet"):
            if not _one_line(peg[field]):
                found.append(f"{where}: {field} must be one non-empty line.")
        if not _is_web_url(peg["url"]):
            found.append(f"{where}: url must be the story's http or https address.")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", peg["date"]):
            found.append(f"{where}: date must be YYYY-MM-DD.")
    return found


def _creator_problems(entries: list[dict], creator_dois: list[str], sources: list[dict]) -> list[str]:
    """Each paper on the creator's list is accounted for once: cited by a Source, or set aside with a reason."""
    found = []
    source_dois = {source["id"]: normalize_doi(source.get("doi")) for source in sources}
    seen: list[str] = []
    for entry in entries:
        doi = normalize_doi(entry["doi"])
        if doi in seen:
            found.append(f"creator_papers: {doi} is listed more than once.")
        seen.append(doi)
        if doi not in creator_dois:
            found.append(f"creator_papers: {doi} is not in content/creator-papers.md.")
        cited_by, reason = entry.get("source"), entry.get("not_relevant")
        if (cited_by is None) == (reason is None):
            found.append(
                f"creator_papers: {doi} needs either 'source' (the Source ID citing it) or "
                "'not_relevant' (one line saying why), not both or neither."
            )
        elif cited_by is not None and cited_by not in source_dois:
            found.append(f"creator_papers: {doi} is cited as {cited_by}, which is not a Source in this brief.")
        elif cited_by is not None and source_dois[cited_by] != doi:
            found.append(f"creator_papers: {doi} is cited as {cited_by}, but {cited_by}'s DOI is {source_dois[cited_by]}.")
        elif reason is not None and not _one_line(reason):
            found.append(f"creator_papers: the reason {doi} is not relevant must be one non-empty line.")
    for doi in creator_dois:
        if doi not in seen:
            found.append(
                f"Your paper {doi} (in creator-papers.md) is not accounted for in creator_papers: give the "
                "Source ID that cites it, or why it is not relevant to this Question."
            )
    return found


# Small predicates.


def _one_line(text) -> bool:
    return isinstance(text, str) and bool(text.strip()) and len(text.strip().splitlines()) == 1


def _is_trend_id(cite) -> bool:
    """A trend source's ID (`T1`, ...), as the Trend check's report numbers them (spec 59)."""
    return isinstance(cite, str) and bool(re.fullmatch(r"T\d+", cite))


def _is_doi(text) -> bool:
    return isinstance(text, str) and bool(DOI.fullmatch(normalize_doi(text) or ""))


def _is_web_url(url) -> bool:
    return isinstance(url, str) and urlsplit(url).scheme in ("http", "https") and bool(urlsplit(url).hostname)


def _news_host(url) -> str | None:
    if not isinstance(url, str):
        return None
    host = (urlsplit(url).hostname or "").lower()
    if host.startswith("news.") or any(host == d or host.endswith("." + d) for d in NEWS_DOMAINS):
        return host
    return None


# Rendering.


def render(brief: dict, at: str) -> str:
    """The Production Doc's `## Research Brief` body for a brief that passed `check`."""
    sources = brief["sources"]
    creator_entries = brief.get("creator_papers", [])
    yours = {entry["source"] for entry in creator_entries if entry.get("source")}
    lines = [
        f"_Researched {at[:10]}: {len(sources)} Sources, {len(brief['claims'])} claims._",
        "",
        _creator_line(creator_entries),
        "",
        *_hypothesis_lines(brief["chain"]),
        *_reveal_lines(brief["chain"]),
        *_chain_lines(brief["chain"]),
        "### Sources",
        "",
    ]
    for source in sources:
        mine = " · Your paper" if source["id"] in yours else ""
        lines += [
            f"**{source['id']}** · {TYPE_LABELS[source['type']]}{mine} · {source['citation']}",
            f"- Finding: {source['finding']}",
            f"- Link: {source_link(source)}",
            f"- Open access: {_open_access_text(source)}",
            "",
        ]

    lines += ["### Claims", "", "| # | Claim | Sources |", "|---|---|---|"]
    for number, claim in enumerate(brief["claims"], 1):
        lines.append(f"| {number} | {cell(claim['claim'])} | {', '.join(claim['sources'])} |")
    lines.append("")

    gaps = dict(brief["evidence_gaps"])
    gaps["limits"] = gaps["limits"] + [
        f"No Source found: {link['question']}" for link in brief["chain"] if link.get("no_source_found")
    ]
    if "none_found" in reveal(brief):
        gaps["limits"].append(f"No Reveal found: {reveal(brief)['none_found']}")
    lines += ["### What the evidence doesn't say", ""]
    for key, label, empty in (
        ("limits", "Limits", None),
        ("disagreements", "Disagreements", "None found among these Sources."),
        ("open_questions", "Open questions", None),
    ):
        lines += [f"**{label}**", ""]
        lines += [f"- {item}" for item in gaps[key] or [empty]]
        lines.append("")

    lines += ["### News Pegs", "", "_A News Peg makes the video timely. It is never evidence for a claim._", ""]
    pegs = brief.get("news_pegs", [])
    lines += [
        f"- **{peg['id']}** · News Peg · {peg['title']}. {peg['outlet']}, {peg['date']}. {peg['url']}" for peg in pegs
    ] or ["_None._"]
    return "\n".join(lines).rstrip() + "\n"


def _hypothesis_lines(chain: list[dict]) -> list[str]:
    """The creator's hypotheses with their verdicts, first in the brief so they see them before the script."""
    lines = ["### Your hypotheses", ""]
    tested = [link for link in chain if link["kind"] == "hypothesis"]
    if not tested:
        return [*lines, "_Your Idea states no hypothesis to test._", ""]
    lines += ["_Each hypothesis in your Idea, tested against the Sources before the script._", ""]
    for link in tested:
        evidence = f"Sources: {', '.join(link['sources'])}." if link["sources"] else "No Source found."
        lines.append(f"- **{VERDICTS[link['verdict']]}.** {link['question']} _{evidence}_")
    return [*lines, ""]


def unstated_numbers(text: str, before: str, sources: list[str], brief: dict) -> list[str]:
    """The numbers `text` says that `before` didn't, which no claim citing one of `sources` in the
    Research Brief states."""
    claims = [claim["claim"] for claim in brief["claims"] if set(claim["sources"]) & set(sources)]
    new = [number for number in _digit_words(text) if number not in _digit_words(before)]
    return [number for number in new if not any(_states(claim, number) for claim in claims)]


def _digit_words(text: str) -> list[str]:
    """The words of `text` that hold a digit, without the punctuation around them."""
    return [word.strip(EDGE_PUNCTUATION) for word in text.split() if any(char.isdigit() for char in word)]


def _states(claim: str, number: str) -> bool:
    """Whether a claim says the number, however either writes it ("90" and "ninety" alike)."""
    said, words = words_of(spoken_text(number)), words_of(spoken_text(claim))
    return any(words[k : k + len(said)] == said for k in range(len(words) - len(said) + 1))


def reveal(brief: dict) -> dict:
    """The Brief's Reveal: `belief`, `correction` and `sources`, or `none_found` (why) when research
    found none. Empty for a Brief written before the Reveal, which records neither."""
    link = next((link for link in brief.get("chain", []) if link.get("kind") == "reveal"), None)
    if link is None:
        return {}
    if "no_reveal" in link:
        return {"none_found": link["no_reveal"].strip()}
    return {"belief": link["belief"].strip(), "correction": link["correction"].strip(),
            "sources": list(link["sources"])}


def _reveal_lines(chain: list[dict]) -> list[str]:
    """The Reveal near the top of the brief: the belief a viewer likely holds and the evidence's correction."""
    found = reveal({"chain": chain})
    if "none_found" in found:
        return ["### The Reveal", "", f"**No Reveal found.** {found['none_found']} {NO_REVEAL_DECISION}", ""]
    lines = [
        "### The Reveal",
        "",
        "_The belief a viewer likely holds that the evidence corrects. The script sets it up, lands the correction in "
        "a few lines of its own and closes on it._",
        "",
        f"- **You'd think:** {found['belief']}",
        f"- **The evidence:** {found['correction']} _Sources: {', '.join(found['sources'])}._",
    ]
    return [*lines, ""]


def _chain_lines(chain: list[dict]) -> list[str]:
    """The question chain, each link with its kind and the Sources that answer it."""
    lines = [
        "### The question chain",
        "",
        "_Planned before searching: each sub-question, in order, with the Sources that answer it._",
        "",
    ]
    for number, link in enumerate(chain, 1):
        answered = ", ".join(link["sources"]) or "no Source found"
        lines.append(f"{number}. {link['question']} _({CHAIN_KINDS[link['kind']]}; {answered})_")
    return [*lines, ""]


def source_link(source: dict) -> str:
    return f"https://doi.org/{source['doi']}" if source["type"] == "paper" else source["link"]


def _creator_line(entries: list[dict]) -> str:
    if not entries:
        return "_Your papers checked first: none listed in content/creator-papers.md._"
    cited = ", ".join(entry["source"] for entry in entries if entry.get("source")) or "none"
    line = f"_Your papers checked first: {len(entries)} listed. Cited: {cited}."
    set_aside = [entry for entry in entries if entry.get("not_relevant")]
    if set_aside:
        reasons = "; ".join(f"{normalize_doi(e['doi'])} ({e['not_relevant'].strip()})" for e in set_aside)
        line += f" Not relevant: {reasons}"
    return line + "_"


def _open_access_text(source: dict) -> str:
    read = "Full text read." if source["full_text_read"] else NOT_READ
    status = source["open_access"]
    if status == "closed":
        return f"closed. {read}"
    if status == "public":
        # An agency publication read from another government site's copy: `link` stays on the agency's own page.
        copy = f", copy at {source['oa_url']}" if source.get("oa_url") else ""
        return f"public agency publication{copy}. {read}"
    return f"{status}, open copy at {source['oa_url']}. {read}"
