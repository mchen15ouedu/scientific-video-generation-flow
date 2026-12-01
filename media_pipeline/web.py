"""The pipeline's one door to the web: every outside request goes through `get`.

Privacy rule: no personal identifier is ever sent. A request carrying an email
address, a `mailto` or `email` parameter (the "polite pool" kind), or a `From`
header is refused before it leaves the machine. The User-Agent names the
software only, with no contact address.

Tests replace `_send`, the single function that touches the network.
"""

from __future__ import annotations

import json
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
    """GET `url`, pausing and retrying a few times when the service says it is busy."""
    if params:
        url = f"{url}?{urlencode(params)}"
    headers = {"User-Agent": USER_AGENT, **(headers or {})}
    refuse_personal_identifiers(url, headers)
    response = _send(url, headers)
    for wait in RETRY_WAITS:
        if response.status not in RETRY_STATUSES:
            break
        _sleep(_retry_after(response) or wait)
        response = _send(url, headers)
    return response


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


def _retry_after(response: Response) -> float | None:
    try:
        return min(float(response.headers.get("retry-after", "")), 30.0)
    except ValueError:
        return None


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
