# 28: Agency pages that redirect to http, refuse bots, or have moved

**What to build:** `research fetch --url` follows a government site's redirect from https to http by staying on https. The research skill lists known agency sites that refuse automated reads or have gone offline, each with the mirror to use instead.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] A redirect to `http://` on an agency host is retried as `https://` on the same host before giving up
- [x] A 403 from a known bot-blocking agency (fema.gov) gets a message naming the mirrors that work
- [x] The research skill has a short table of agency sites that are known to fail, and what to use for each
- [x] Tests fake the http redirect and the 403

## Comments

- Found 2026-12-02 in the first real-Idea test.
- **NOAA tide trends.** `https://tidesandcurrents.noaa.gov/sltrends/sltrends_station.shtml?id=8518750` (The Battery) answers 301 with `Location: http://tidesandcurrents.noaa.gov/trends-and-extremes/...`. Plain HTTP times out from the OU network: `WinError 10060`, 42 s. curl reaches the https host in 0.3 s.
  - NOAA's data API (`api.tidesandcurrents.noaa.gov`), which the Graphics stage's `noaa-coops` provider uses, answered 200 in 0.2 s through `web.get`. Graphics is unaffected.
- **FEMA.** Every fema.gov URL returned HTTP 403, even curl with a browser User-Agent. P002 read FEMA's Technical Bulletin 2 (2008 edition) from a Montana state .gov copy instead. The 2025 edition couldn't be read.
- **Other failures.** rosap.ntl.bts.gov: 403. fpl.fs.usda.gov: 502 (the same chapter worked from research.fs.usda.gov). cordis.europa.eu: 404.
- **National Climate Assessment.** `nca2023.globalchange.gov` no longer resolves (`getaddrinfo failed`), so the NCA5 Northeast chapter needs a new home (for example a NOAA library copy).
- 2026-12-16, built.
  - **How it works:**
    - `web._send` no longer follows redirects. Its redirect handler (`web._HandBackRedirects`) makes urllib hand each one back. The opener is built on each call, with urllib's usual certificate checks and whatever trust store is in place.
    - `web.get` follows redirects itself (`web._follow`), at most `web.MAX_REDIRECTS` (10, urllib's own number). A redirect from https to plain http is asked for on https at the same host (`web._on_https`). If that https address can't be reached, the error says it was tried because the site had redirected to plain http. If it redirects to plain http again, `get` gives up: "tidesandcurrents.noaa.gov keeps redirecting to plain http, even from https". After an https request, the pipeline never sends a plain-http one.
    - A redirect to an address that isn't http or https is handed back, as urllib did. A key header (Semantic Scholar's `x-api-key`) is never carried to another host. urllib used to carry it.
    - `web.get(..., may_redirect_to=)` lets a caller refuse a redirect's target. The redirect reply comes back, and `web.redirect_target` gives the address it pointed to. `full_text.fetch_agency_page` passes `is_agency_url`, so a redirect off the agency site list isn't followed. The error says "it redirects to <host>, which wasn't followed", then spec 27's `not_on_agency_list(host)` sentence. Before, urllib followed any redirect silently and saved the page under the agency's address.
    - `full_text.BOT_BLOCKING_AGENCIES` lists `fema.gov` and `rosap.ntl.bts.gov`, each with what to read instead. A 403 from either adds "<domain> refuses automated reads. Read a copy with `--url` instead: ..." (`full_text._what_to_do`). For FEMA it names a state agency's .gov copy, with P002's Montana copy (`prod-dnrc.mt.gov`) as the one that worked. The reply body is never shown. A 403 from any other agency still says only "HTTP 403".
    - `full_text._domain_of` is the one host-under-domain match, used by `is_agency_url` and the 403 table.
    - `--doi` copies follow redirects across hosts as before, but never down to plain http.
  - **Docs:**
    - Research skill: a new "Agency sites known to fail" sub-section after step 4. It gives the three cases `fetch --url` handles, and a table of six sites: fema.gov, tidesandcurrents.noaa.gov, rosap.ntl.bts.gov, fpl.fs.usda.gov, nca2023.globalchange.gov and cordis.europa.eu. The working copies it names come from P002's research log (`prod-dnrc.mt.gov`, `research.fs.usda.gov`).
    - README: a new "Redirects, and sites that refuse" bullet in the Research Brief section.
    - The `web.py` and `full_text.py` docstrings.
  - **Tests:**
    - `tests/test_research_fetch.py`:
      - NOAA's 301 to plain http is read from the https address, and no request goes out on http.
      - When the https address redirects to plain http again, or can't be reached, the fetch gives up and says why, still with no http request.
      - A redirect from fema.gov to a host off the list is never requested, and the error names the host and the list.
      - A fema.gov 403 names the state copy and `prod-dnrc.mt.gov`, and never shows the reply body.
      - A usgs.gov 403 says only the status.
    - `tests/test_web_redirects.py`:
      - The real `web._send`, against a server on the loopback address (nothing leaves the machine), hands a 301 back without asking for its target.
      - `web.get` doesn't carry `x-api-key` to another host.
      - A redirect to a `file:` address is handed back.
    - `tests/fake_web.py`: `redirect_response(location, status=301)`.
    - the fast suite: 602 passed
  - **Not checked live.** No live request was made. That NOAA's https address answers comes from the 2026-12-02 curl test, not from a run of this code.
  - **Open in the table:** no working copy is known yet for ROSA P or the NCA5 chapter.
