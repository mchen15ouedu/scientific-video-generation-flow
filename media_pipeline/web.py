"""The pipeline's one door to the web: every outside request goes through `get`.

Privacy rule: no personal identifier is ever sent. A request carrying an email
address, a `mailto` or `email` parameter (the "polite pool" kind), or a `From`
header is refused before it leaves the machine. The User-Agent names the
software only, with no contact address.

Busy replies (429, 503) are retried after a short pause, unless the reply says it
can't succeed soon: its `Retry-After` asks for longer than `RETRY_CAP`, or its JSON
body gives a reason that lasts hours, like OpenAlex's spent daily budget. Those
come back at once, so the caller can say why and when instead of waiting.

Tests replace `_send`, the single function that touches the network.
"""

from __future__ import annotations

import json
import math
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from media_pipeline.errors import PipelineError

USER_AGENT = "media-pipeline-research/0.1"
MAX_BYTES = 60 * 1024 * 1024
RETRY_STATUSES = (429, 503)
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


def get(url: str, params: dict | None = None, headers: dict | None = None) -> Response:
    """GET `url`, pausing and retrying a few times when the service says it is busy for a short while."""
    if params:
        url = f"{url}?{urlencode(params)}"
    headers = {"User-Agent": USER_AGENT, **(headers or {})}
    refuse_personal_identifiers(url, headers)
    response = _send(url, headers)
    for wait in RETRY_WAITS:
        if response.status not in RETRY_STATUSES or lasts(response):
            break
        _sleep(retry_after(response) or wait)
        response = _send(url, headers)
    return response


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


def _send(url: str, headers: dict) -> Response:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            return Response(reply.geturl(), reply.status, _lower(reply.headers), reply.read(MAX_BYTES))
    except urllib.error.HTTPError as error:
        return Response(url, error.code, _lower(error.headers), error.read(MAX_BYTES))
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise PipelineError(f"Could not reach {_host(url)}: {error}") from error


def _lower(headers) -> dict[str, str]:
    return {name.lower(): value for name, value in headers.items()}


_sleep = time.sleep
