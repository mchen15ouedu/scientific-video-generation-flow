"""Scholarly indexes the research stage searches, each turned into one candidate shape.

A candidate is what Claude reads to judge relevance:

    {"doi", "title", "year", "venue", "authors", "type", "cited_by", "abstract",
     "open_access": {"status", "url", "license"}, ...}

`open_access.status` uses OpenAlex's words (gold, diamond, green, hybrid, bronze,
closed). Crossref never says, so its status is `unknown` (`OPEN_ACCESS_UNKNOWN`);
Semantic Scholar's is null when it gives none. Requests go through
`media_pipeline.web`, which refuses to send personal identifiers.

When an index refuses, the error says why, when it takes requests again (in the
creator's local time, from `clock.now`) and what fixes it (`_refusal`). It never
echoes the reply body, a key or the request URL. Tests fake the replies through
`web._send` and the time through `clock.now`.

`openalex_budget` says whether each index key is set (never the key) and how much
of OpenAlex's daily budget is left, from the `X-RateLimit-*` headers of one free
request. Keys come from `api_keys`, which tests fake through `_user_environment`.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from media_pipeline import api_keys, clock, web
from media_pipeline.errors import PipelineError

OPENALEX = "https://api.openalex.org/works"
OPENALEX_FIELDS = (
    "doi,title,publication_year,type,cited_by_count,is_retracted,authorships,"
    "primary_location,best_oa_location,locations,open_access,abstract_inverted_index"
)
CROSSREF = "https://api.crossref.org/works"
CROSSREF_FIELDS = "DOI,title,issued,container-title,type,is-referenced-by-count,author,abstract,license"
SEMANTIC_SCHOLAR = "https://api.semanticscholar.org/graph/v1/paper/search"
S2_FIELDS = "title,year,venue,externalIds,abstract,tldr,citationCount,openAccessPdf,publicationTypes,authors"
MAX_AUTHORS = 5
DOI_BATCH = 50
# The open-access status no index has given yet: Crossref's, or a draft brief's while OpenAlex is down.
OPEN_ACCESS_UNKNOWN = "unknown"
# The environment variable holding each index's free key, named in its refusals (None: the index has no key).
INDEX_KEYS = {"OpenAlex": "OPENALEX_API_KEY", "Semantic Scholar": "S2_API_KEY", "Crossref": None}
# One work, asked for by the budget check: a single work costs nothing, and every reply carries the budget headers.
BUDGET_CHECK = f"{OPENALEX}/W2741809807"
CREDIT_USD = Decimal("0.0001")  # USD: one OpenAlex credit, the unit of X-RateLimit-Limit and X-RateLimit-Remaining
# USD: the most one Production's research spends on OpenAlex, about 10 searches ($0.001 each)
# and 100 DOI lists or lookups ($0.0001 each). Less than this left stops the research stage.
PRODUCTION_USD = Decimal("0.02")


def openalex_search(query: str, *, since: int | None = None, open_access: bool = False, limit: int = 25) -> dict:
    filters = [f"title_and_abstract.search:{_filter_text(query)}"]
    if since:
        filters.append(f"from_publication_date:{since}-01-01")
    if open_access:
        filters.append("open_access.is_oa:true")
    params = {"filter": ",".join(filters), "per_page": _page(limit), "select": OPENALEX_FIELDS}
    data = _json(_openalex_get(OPENALEX, params), "OpenAlex")
    return {
        "index": "openalex",
        "query": query,
        "total": data.get("meta", {}).get("count"),
        "results": [_from_openalex(work) for work in data.get("results", [])],
    }


def openalex_lookup(doi: str) -> dict | None:
    """One work by DOI, with every open-access copy OpenAlex knows of; None if unknown.

    OpenAlex's open-access data is Unpaywall's, so this is also the Unpaywall check
    without Unpaywall's required email.
    """
    url = f"{OPENALEX}/doi:{quote(normalize_doi(doi), safe='/')}"
    response = _openalex_get(url, {"select": OPENALEX_FIELDS})
    if response.status == 404:
        return None
    work = _json(response, "OpenAlex")
    candidate = _from_openalex(work)
    candidate["open_access_copies"] = [
        {
            "url": location.get("pdf_url") or location.get("landing_page_url"),
            "host": (location.get("source") or {}).get("display_name"),
            "version": location.get("version"),
            "license": location.get("license"),
        }
        for location in work.get("locations") or []
        if location.get("is_oa") and (location.get("pdf_url") or location.get("landing_page_url"))
    ]
    return candidate


def openalex_works_by_doi(dois: list[str]) -> list[dict]:
    """Candidates for these DOIs, in the given order; DOIs OpenAlex does not know are left out."""
    found: dict[str, dict] = {}
    for start in range(0, len(dois), DOI_BATCH):
        batch = dois[start:start + DOI_BATCH]
        params = {"filter": "doi:" + "|".join(batch), "per_page": DOI_BATCH, "select": OPENALEX_FIELDS}
        for work in _json(_openalex_get(OPENALEX, params), "OpenAlex").get("results", []):
            candidate = _from_openalex(work)
            found[candidate["doi"]] = candidate
    return [found[doi] for doi in dois if doi in found]


def openalex_budget() -> dict:
    """Whether each index key is set (never the key), and how much of OpenAlex's daily budget is left.

    One free request (a single work), whose reply's `X-RateLimit-*` headers give the budget.
    A reply refused because the budget is spent still answers: nothing is left.
    """
    response = _openalex_get(BUDGET_CHECK, {"select": "id"})
    limit = _usd(response, "x-ratelimit-limit-usd", "x-ratelimit-limit")
    left = _usd(response, "x-ratelimit-remaining-usd", "x-ratelimit-remaining")
    if left is None and response.status == 429 and web.reason(response) == "daily_budget":
        left = Decimal(0)
    if left is None and not response.ok:
        raise PipelineError(_refusal(response, "OpenAlex"))
    resets = _budget_resets(response)
    productions = int(left // PRODUCTION_USD) if left is not None else None
    sources = {name: api_keys.source(name) for name in INDEX_KEYS.values() if name}
    return {
        "keys": {name: {"set": where is not None, "from": where} for name, where in sources.items()},
        "budget_usd": float(limit) if limit is not None else None,
        "remaining_usd": float(left) if left is not None else None,
        "resets_at": resets.isoformat(timespec="seconds"),
        "production_usd": float(PRODUCTION_USD),
        "productions": productions,
        "enough": productions > 0 if productions is not None else None,
        "line": _budget_line(left, limit, productions, resets, keyed=bool(sources["OPENALEX_API_KEY"])),
    }


def crossref_search(query: str, *, since: int | None = None, limit: int = 25) -> dict:
    """Crossref is keyless; without a mailto it uses the public pool (1 search a second)."""
    params = {"query": query, "rows": _page(limit), "select": CROSSREF_FIELDS}
    if since:
        params["filter"] = f"from-pub-date:{since}"
    message = _json(web.get(CROSSREF, params), "Crossref").get("message", {})
    return {
        "index": "crossref",
        "query": query,
        "total": message.get("total-results"),
        "results": [_from_crossref(item) for item in message.get("items", [])],
    }


def semantic_scholar_search(
    query: str, *, since: int | None = None, open_access: bool = False, limit: int = 25
) -> dict:
    """Keyless requests share one busy pool; a free key in S2_API_KEY (sent as x-api-key) helps."""
    params = {"query": query, "limit": _page(limit), "fields": S2_FIELDS}
    if since:
        params["year"] = f"{since}-"
    if open_access:
        params["openAccessPdf"] = ""
    headers = {"x-api-key": key} if (key := _key("S2_API_KEY")) else {}
    data = _json(web.get(SEMANTIC_SCHOLAR, params, headers), "Semantic Scholar")
    return {
        "index": "semantic-scholar",
        "query": query,
        "total": data.get("total"),
        "results": [_from_semantic_scholar(paper) for paper in data.get("data") or []],
    }


def _from_semantic_scholar(paper: dict) -> dict:
    pdf = paper.get("openAccessPdf") or {}
    return {
        "doi": normalize_doi((paper.get("externalIds") or {}).get("DOI")),
        "title": paper.get("title"),
        "year": paper.get("year"),
        "venue": paper.get("venue") or None,
        "authors": [a["name"] for a in (paper.get("authors") or [])[:MAX_AUTHORS] if a.get("name")],
        "type": _first(paper.get("publicationTypes")),
        "cited_by": paper.get("citationCount"),
        "abstract": paper.get("abstract"),
        "open_access": {
            "status": (pdf.get("status") or "").lower() or None,
            "url": pdf.get("url") or None,
            "license": pdf.get("license"),
        },
        "tldr": (paper.get("tldr") or {}).get("text"),
    }


def _from_crossref(item: dict) -> dict:
    issued = (item.get("issued") or {}).get("date-parts") or [[None]]
    return {
        "doi": normalize_doi(item.get("DOI")),
        "title": _first(item.get("title")),
        "year": issued[0][0] if issued[0] else None,
        "venue": _first(item.get("container-title")),
        "authors": [_crossref_author(a) for a in (item.get("author") or [])[:MAX_AUTHORS]],
        "type": item.get("type"),
        "cited_by": item.get("is-referenced-by-count"),
        "abstract": _strip_tags(item.get("abstract")),
        # Crossref does not say whether a free copy exists, so the status is unknown, never missing;
        # `research lookup` asks OpenAlex.
        "open_access": {
            "status": OPEN_ACCESS_UNKNOWN, "url": None, "license": _crossref_license(item.get("license") or []),
        },
    }


def _crossref_author(author: dict) -> str:
    if author.get("name"):
        return author["name"]
    return " ".join(part for part in (author.get("given"), author.get("family")) if part)


def _crossref_license(licenses: list[dict]) -> str | None:
    for entry in licenses:
        match = re.search(r"creativecommons\.org/(licenses/([a-z-]+)|publicdomain/zero)", entry.get("URL", ""))
        if match:
            return f"cc-{match.group(2)}" if match.group(2) else "cc0"
    return None


def _first(values) -> str | None:
    return values[0] if values else None


def _strip_tags(text: str | None) -> str | None:
    if not text:
        return None
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def _from_openalex(work: dict) -> dict:
    best = work.get("best_oa_location") or {}
    primary = work.get("primary_location") or {}
    open_access = work.get("open_access") or {}
    return {
        "doi": normalize_doi(work.get("doi")),
        "title": work.get("title"),
        "year": work.get("publication_year"),
        "venue": (primary.get("source") or {}).get("display_name"),
        "authors": [
            a["author"]["display_name"] for a in (work.get("authorships") or [])[:MAX_AUTHORS] if a.get("author")
        ],
        "type": work.get("type"),
        "cited_by": work.get("cited_by_count"),
        "abstract": _rebuild_abstract(work.get("abstract_inverted_index")),
        "open_access": {
            "status": open_access.get("oa_status"),
            "url": best.get("pdf_url") or best.get("landing_page_url") or open_access.get("oa_url"),
            "license": best.get("license"),
        },
        "retracted": bool(work.get("is_retracted")),
    }


def _rebuild_abstract(index: dict | None) -> str | None:
    """OpenAlex stores abstracts as word -> positions; put the words back in order."""
    if not index:
        return None
    placed = sorted((position, word) for word, positions in index.items() for position in positions)
    return " ".join(word for _, word in placed)


def normalize_doi(text: str | None) -> str | None:
    if not text:
        return None
    doi = text.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/", "doi:"):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix):]
    return doi.lower()


def _page(limit: int) -> int:
    """Results per request: at least 1, at most 100 (the largest page OpenAlex and Semantic Scholar serve)."""
    return max(1, min(limit, 100))


def _openalex_get(url: str, params: dict) -> web.Response:
    """Keyless OpenAlex shares a small daily budget per network; a free key in OPENALEX_API_KEY raises it."""
    if key := _key("OPENALEX_API_KEY"):
        params = {**params, "api_key": key}
    return web.get(url, params)


def _key(name: str) -> str | None:
    """An index's free key from the environment variable `name`, or None. Never shown in any message.

    A key saved after this process started is read from the Windows user environment (`api_keys`).
    """
    return api_keys.get(name)


def _filter_text(query: str) -> str:
    """OpenAlex filters are comma-separated, so a comma inside search text would split it."""
    return " ".join(query.replace(",", " ").split())


def _json(response: web.Response, service: str):
    if not response.ok:
        raise PipelineError(_refusal(response, service))
    return response.json()


def _refusal(response: web.Response, service: str) -> str:
    """Why `service` refused, when it takes requests again, and what fixes it.

    Never the reply body (OpenAlex's carries instructions aimed at AI agents), a key or the request URL.
    """
    key = INDEX_KEYS[service]
    keyed = bool(key and _key(key))
    until = _until(response)
    budget = response.status == 429 and web.reason(response) == "daily_budget"

    if budget:
        whose = f"the daily budget of the key in {key}" if keyed else "the free daily budget for this network"
        said, fix = f"{service} refused the request (HTTP 429): {whose} is used up.", "gives a larger budget"
    elif response.status == 429:
        if keyed:
            cause = f"too many requests came with the key in {key}"
        else:
            cause = "its shared keyless pool is busy" if key else "its public pool is busy"
        retried = "" if until else ", even after retries"
        said, fix = f"{service} refused the request (HTTP 429){retried}: {cause}.", "gets its own limit"
    else:
        said, fix = f"{service} answered HTTP {response.status}.", None

    if budget:
        when = f"It resets at {_local(until)}. Until then, use another index."
    elif until:
        when = f"It asks to wait until {_local(until)}. Until then, use another index."
    elif response.status == 429:
        when = "Try again in a few minutes or use another index."
    else:
        when = "Try again later or use another index."

    advice = f" A free {service} key in the {key} environment variable {fix}." if fix and key and not keyed else ""
    return f"{said} {when}{advice} Nothing written."


def _until(response: web.Response) -> datetime | None:
    """When an index that refused for hours takes requests again, or None when it will soon or doesn't say.

    After the reply's Retry-After, or else at the next midnight UTC, when OpenAlex's daily budget resets.
    """
    if not web.lasts(response):
        return None
    now = datetime.fromisoformat(clock.now())
    wait = web.retry_after(response)
    if wait is not None:
        return now + timedelta(seconds=wait)
    return _next_midnight_utc(now)


def _next_midnight_utc(now: datetime) -> datetime:
    """When OpenAlex's daily budget resets after `now`, in `now`'s time zone."""
    tomorrow = now.astimezone(timezone.utc).date() + timedelta(days=1)
    return datetime.combine(tomorrow, time(0, tzinfo=timezone.utc)).astimezone(now.tzinfo)


def _budget_resets(response: web.Response) -> datetime:
    """After the reply's X-RateLimit-Reset (seconds), or else at the next midnight UTC."""
    now = datetime.fromisoformat(clock.now())
    seconds = _amount(response.headers.get("x-ratelimit-reset"))
    return now + timedelta(seconds=float(seconds)) if seconds is not None else _next_midnight_utc(now)


def _usd(response: web.Response, usd_header: str, credits_header: str) -> Decimal | None:
    """A budget header in USD, else its count in credits turned into USD, else None."""
    usd = _amount(response.headers.get(usd_header))
    if usd is not None:
        return usd
    credits = _amount(response.headers.get(credits_header))
    return credits * CREDIT_USD if credits is not None else None


def _amount(text: str | None) -> Decimal | None:
    """A header's number, or None when it's missing, negative or not a number."""
    try:
        value = Decimal((text or "").strip())
    except InvalidOperation:
        return None
    return value if value.is_finite() and value >= 0 else None


def _budget_line(
    left: Decimal | None, limit: Decimal | None, productions: int | None, resets: datetime, *, keyed: bool
) -> str:
    """One line for the creator: what's left, whether it covers a Production's research, and when it resets."""
    whose = "the daily budget of the key in OPENALEX_API_KEY" if keyed else "the free daily budget for this network"
    if left is None:
        return (
            f"OpenAlex didn't say how much of {whose} is left. Research goes ahead; "
            "if the budget runs out, the first refused search says when it resets."
        )
    per_day = f" ({_dollars(limit)} a day)" if limit is not None else ""
    said = f"OpenAlex has {_dollars(left)} left of {whose}{per_day}"
    when = f"It resets at {_local(resets)}."
    if productions:
        covers = "1 Production's research" if productions == 1 else f"{productions} Productions' research"
        return f"{said}, enough for {covers}. {when}"
    if keyed:
        wait = "Research waits until then."
    else:
        wait = (
            "Research waits until then, or until a free OpenAlex key is saved in the OPENALEX_API_KEY "
            "environment variable ($1.00 a day of its own; see the README's Running section)."
        )
    return f"{said}, less than one Production's research needs ({_dollars(PRODUCTION_USD)}). {when} {wait}"


def _dollars(amount: Decimal) -> str:
    """$1.00, $0.10, $0.874: always the cents, and smaller amounts to a hundredth of a cent."""
    whole, _, cents = f"{amount:.4f}".rstrip("0").partition(".")
    return f"${whole}.{cents.ljust(2, '0')}"


def _local(moment: datetime) -> str:
    """A moment in the creator's local time, rounded up to the minute.

    "18:00 on 2026-12-02, your local time (UTC-06:00)". The offset is `clock.now()`'s.
    """
    if moment.second or moment.microsecond:
        moment = moment.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return f"{moment:%H:%M} on {moment:%Y-%m-%d}, your local time ({moment.tzname()})"
