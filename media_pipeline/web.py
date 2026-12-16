"""The pipeline's one door to the web: every outside request goes through `get`.

Privacy rule: no personal identifier is ever sent. A request carrying an email
address, a `mailto` or `email` parameter (the "polite pool" kind), or a `From`
header is refused before it leaves the machine. The User-Agent names the
software only, with no contact address.

Busy replies (429, 503) are retried after a short pause, unless the reply says it
can't succeed soon: its `Retry-After` asks for longer than `RETRY_CAP`, or its JSON
body gives a reason that lasts hours, like OpenAlex's spent daily budget. Those
come back at once, so the caller can say why and when instead of waiting.

Redirects are followed here, one step at a time, not inside urllib (`_send` hands
every redirect back). A redirect from https down to plain http is taken on https
instead, on the same host: some agency sites send https pages to plain http,
which may not answer at all, while their https address does. The pipeline never
steps down to plain http, and gives up when the https address fails too. A key
header goes only to the host it was meant for. A caller can refuse a redirect's
target (`may_redirect_to`) and gets the redirect reply back to explain it.

Tests replace `_send`, the single function that touches the network.
"""

from __future__ import annotations

import json
import math
import re
import string
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

from media_pipeline.errors import PipelineError

USER_AGENT = "media-pipeline-research/0.1"
MAX_BYTES = 60 * 1024 * 1024
RETRY_STATUSES = (429, 503)
REDIRECT_STATUSES = (301, 302, 303, 307, 308)
MAX_REDIRECTS = 10  # redirects followed for one request, as many as urllib follows
RETRY_WAITS = (2, 4, 8)  # seconds
RETRY_CAP = 30.0  # seconds: the longest single pause; a reply asking for longer is not retried
LASTING_REASONS = {"daily_budget"}  # a JSON body's "reason" for a refusal that lasts hours

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PERSONAL_PARAMS = {"mailto", "email"}
_PERSONAL_HEADERS = {"from"}


@dataclass(frozen=True)
class Response:
    url: str
    status: int
    headers: dict[str, str]  # lower-case names
    body: bytes

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "").split(";")[0].strip().lower()

    def json(self):
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise PipelineError(f"{_host(self.url)} sent a reply that is not JSON") from error


def get(
    url: str,
    params: dict | None = None,
    headers: dict | None = None,
    *,
    may_redirect_to: Callable[[str], bool] | None = None,
) -> Response:
    """GET `url`, pausing and retrying a few times when the service says it is busy for a short while.

    Redirects are followed, never down to plain http. A redirect to an address `may_redirect_to`
    refuses is not followed: its reply comes back, for the caller to say where it pointed
    (`redirect_target`).
    """
    if params:
        url = f"{url}?{urlencode(params)}"
    headers = {"User-Agent": USER_AGENT, **(headers or {})}
    refuse_personal_identifiers(url, headers)
    response = _follow(url, headers, may_redirect_to)
    for wait in RETRY_WAITS:
        if response.status not in RETRY_STATUSES or lasts(response):
            break
        _sleep(retry_after(response) or wait)
        response = _follow(url, headers, may_redirect_to)
    return response


def redirect_target(response: Response) -> str | None:
    """The full address a redirect reply points to, or None when the reply is not a redirect."""
    location = response.headers.get("location")
    if response.status not in REDIRECT_STATUSES or not location:
        return None
    return urljoin(response.url, quote(location, encoding="iso-8859-1", safe=string.punctuation))


def _follow(url: str, headers: dict, may_redirect_to: Callable[[str], bool] | None) -> Response:
    """Send `url` and follow its redirects. A step down from https to plain http is taken on https instead."""
    asked, stepped_down = {url}, False
    while True:
        try:
            response = _send(url, headers)
        except PipelineError as error:
            if not stepped_down:
                raise
            raise PipelineError(
                f"{error}. {_host(url)} had redirected to plain http, so the same address was tried on https "
                "instead: the pipeline never steps down to plain http"
            ) from error
        target = redirect_target(response)
        if target is None:
            return response
        stepped_down = _steps_down(url, target)
        if stepped_down:
            target = _on_https(target)
        if urlsplit(target).scheme not in ("http", "https") or (may_redirect_to and not may_redirect_to(target)):
            return response
        if target in asked or len(asked) > MAX_REDIRECTS:
            raise PipelineError(
                f"{_host(url)} keeps redirecting to plain http, even from https. The pipeline never steps down "
                "to plain http, so this page can't be read here"
                if stepped_down
                else f"{_host(url)} keeps redirecting (in a loop, or more than {MAX_REDIRECTS} times)"
            )
        if _host(target) != _host(url):  # a key sent to one service is never carried to another
            headers = {name: value for name, value in headers.items() if name.lower() == "user-agent"}
        asked.add(target)
        url = target


def _steps_down(url: str, target: str) -> bool:
    return urlsplit(url).scheme == "https" and urlsplit(target).scheme == "http"


def _on_https(url: str) -> str:
    """The same address on https (dropping an explicit port 80, which is plain http's)."""
    parts = urlsplit(url)
    return urlunsplit(parts._replace(scheme="https", netloc=parts.netloc.removesuffix(":80")))


def lasts(response: Response) -> bool:
    """True when a busy reply can't succeed within `RETRY_CAP`, so retrying it only wastes time."""
    wait = retry_after(response)
    return (wait is not None and wait > RETRY_CAP) or reason(response) in LASTING_REASONS


def retry_after(response: Response) -> float | None:
    """The seconds the reply's `Retry-After` header asks to wait, or None when it gives none (or nonsense)."""
    try:
        seconds = float(response.headers.get("retry-after", ""))
    except ValueError:
        return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


def reason(response: Response) -> str | None:
    """The `reason` a JSON error body gives, or None. For decisions only: never show reply text."""
    try:
        value = json.loads(response.body.decode("utf-8")).get("reason")
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
        return None
    return value if isinstance(value, str) else None


def refuse_personal_identifiers(url: str, headers: dict) -> None:
    problems = []
    parts = urlsplit(url)
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key.lower() in _PERSONAL_PARAMS:
            problems.append(f"a {key!r} parameter")
        elif _EMAIL.search(value):
            problems.append(f"an email address in {key!r}")
    if _EMAIL.search(unquote(parts.path)):
        problems.append("an email address in the URL")
    for name, value in headers.items():
        if name.lower() in _PERSONAL_HEADERS:
            problems.append(f"a {name!r} header")
        elif _EMAIL.search(str(value)):
            problems.append(f"an email address in the {name!r} header")
    if problems:
        raise PipelineError(
            f"Refused to contact {parts.hostname}: the request carried {', '.join(problems)}. "
            "The pipeline never sends personal identifiers (no name, no email, no mailto)."
        )


def _host(url: str) -> str:
    return urlsplit(url).hostname or url


class _HandBackRedirects(urllib.request.HTTPRedirectHandler):
    """Follows no redirect: urllib hands the redirect reply back, and `get` decides where to go next."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _send(url: str, headers: dict) -> Response:
    request = urllib.request.Request(url, headers=headers)
    # Built on each call, like `urlopen`'s default opener but for the redirect handler: certificates are
    # checked as they always are, with whatever trust store is in place at the time.
    opener = urllib.request.build_opener(_HandBackRedirects)
    try:
        with opener.open(request, timeout=60) as reply:
            return Response(reply.geturl(), reply.status, _lower(reply.headers), reply.read(MAX_BYTES))
    except urllib.error.HTTPError as error:
        return Response(url, error.code, _lower(error.headers), error.read(MAX_BYTES))
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise PipelineError(f"Could not reach {_host(url)}: {error}") from error


def _lower(headers) -> dict[str, str]:
    return {name.lower(): value for name, value in headers.items()}


_sleep = time.sleep
