"""Redirects are followed by `web.get`, not by the network call under it.

`web._send` hands every redirect back, so `web.get` decides each step: it never steps
down from https to plain http. The first test runs the real `_send` against a server on
this machine's loopback address (nothing leaves the machine); the rest use the fake web.
"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fake_web import json_response, redirect_response

from media_pipeline import web as pipeline_web

REAL_SEND = pipeline_web._send  # taken at import, before the autouse `no_network` fixture swaps it out


class _MovedServer(BaseHTTPRequestHandler):
    """Answers /old with a redirect to /new, and /new with a page."""

    asked: list[str] = []

    def do_GET(self):
        self.asked.append(self.path)
        if self.path == "/old":
            self.send_response(301)
            self.send_header("Location", "/new")
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            body = b"moved here"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, *args):  # keep the test output quiet
        pass


def test_the_network_call_hands_a_redirect_back_instead_of_following_it():
    _MovedServer.asked = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _MovedServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        response = REAL_SEND(f"http://127.0.0.1:{server.server_port}/old", {"User-Agent": pipeline_web.USER_AGENT})
    finally:
        server.shutdown()
        server.server_close()

    assert response.status == 301
    assert pipeline_web.redirect_target(response) == f"http://127.0.0.1:{server.server_port}/new"
    assert _MovedServer.asked == ["/old"]


def test_a_key_sent_to_one_host_is_not_carried_to_another_by_a_redirect(web):
    web.route("api.semanticscholar.org", "/graph/", redirect_response("https://papers.example.org/graph/v1/paper/search"))
    web.route("papers.example.org", "/", json_response({"data": []}))

    pipeline_web.get("https://api.semanticscholar.org/graph/v1/paper/search", headers={"x-api-key": "fake-s2-key"})

    first, second = web.sent
    assert first.headers["x-api-key"] == "fake-s2-key"
    assert second.host == "papers.example.org"
    assert second.headers == {"User-Agent": pipeline_web.USER_AGENT}


def test_a_redirect_to_an_address_that_is_not_on_the_web_is_handed_back(web):
    web.route("www.usgs.gov", "/", redirect_response("file:///C:/Windows/win.ini"))

    response = pipeline_web.get("https://www.usgs.gov/special-topics/rivers")

    assert response.status == 301
    assert [request.url for request in web.sent] == ["https://www.usgs.gov/special-topics/rivers"]
