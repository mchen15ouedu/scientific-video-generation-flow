"""A fake of the outside web, swapped in at `media_pipeline.web`'s one network call.

Tests say what each host answers. Every request the pipeline makes is recorded in
`FakeWeb.sent`, so tests can check exactly what left the machine.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from media_pipeline.web import Response


@dataclass
class Sent:
    url: str
    headers: dict[str, str]

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or ""

    @property
    def path(self) -> str:
        return urlsplit(self.url).path

    @property
    def params(self) -> dict[str, str]:
        query = urlsplit(self.url).query
        return {key: values[0] for key, values in parse_qs(query, keep_blank_values=True).items()}


def json_response(value, status: int = 200, headers: dict | None = None) -> Response:
    return Response(
        url="",
        status=status,
        headers={"content-type": "application/json", **(headers or {})},
        body=json.dumps(value).encode("utf-8"),
    )


def body_response(body: bytes, content_type: str, status: int = 200) -> Response:
    return Response(url="", status=status, headers={"content-type": content_type}, body=body)


def redirect_response(location: str, status: int = 301) -> Response:
    """A redirect to `location`, as a server sends it. The fake web, like `web._send`, never follows it."""
    return Response(url="", status=status, headers={"location": location, "content-type": "text/html"}, body=b"")


class FakeWeb:
    def __init__(self):
        self.sent: list[Sent] = []
        self.sleeps: list[float] = []
        self._routes: dict[tuple[str, str], object] = {}

    def route(self, host: str, path: str, answer) -> None:
        """Answer requests to `host` whose path starts with `path`.

        `answer` is a Response, or a callable taking the Sent request and returning one.
        """
        self._routes[(host, path)] = answer

    def send(self, url: str, headers: dict[str, str]) -> Response:
        sent = Sent(url, dict(headers))
        self.sent.append(sent)
        matches = [
            (path, answer) for (host, path), answer in self._routes.items()
            if host == sent.host and sent.path.startswith(path)
        ]
        if not matches:
            return body_response(b"not found", "text/plain", status=404)
        _, answer = max(matches, key=lambda match: len(match[0]))
        response = answer(sent) if callable(answer) else answer
        return Response(url=response.url or url, status=response.status, headers=response.headers, body=response.body)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
