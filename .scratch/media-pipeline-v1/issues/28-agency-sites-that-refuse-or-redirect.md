# 28: Agency pages that redirect to http, refuse bots, or have moved

**What to build:** `research fetch --url` follows a government site's redirect from https to http by staying on https. The research skill lists known agency sites that refuse automated reads or have gone offline, each with the mirror to use instead.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] A redirect to `http://` on an agency host is retried as `https://` on the same host before giving up
- [ ] A 403 from a known bot-blocking agency (fema.gov) gets a message naming the mirrors that work
- [ ] The research skill has a short table of agency sites that are known to fail, and what to use for each
- [ ] Tests fake the http redirect and the 403

## Comments

- Found 2026-12-02 in the first real-Idea test.
- **NOAA tide trends.** `https://tidesandcurrents.noaa.gov/sltrends/sltrends_station.shtml?id=8518750` (The Battery) answers 301 with `Location: http://tidesandcurrents.noaa.gov/trends-and-extremes/...`. Plain HTTP times out from the OU network: `WinError 10060`, 42 s. curl reaches the https host in 0.3 s.
  - NOAA's data API (`api.tidesandcurrents.noaa.gov`), which the Graphics stage's `noaa-coops` provider uses, answered 200 in 0.2 s through `web.get`. Graphics is unaffected.
- **FEMA.** Every fema.gov URL returned HTTP 403, even curl with a browser User-Agent. P002 read FEMA's Technical Bulletin 2 (2008 edition) from a Montana state .gov copy instead. The 2025 edition couldn't be read.
- **Other failures.** rosap.ntl.bts.gov: 403. fpl.fs.usda.gov: 502 (the same chapter worked from research.fs.usda.gov). cordis.europa.eu: 404.
- **National Climate Assessment.** `nca2023.globalchange.gov` no longer resolves (`getaddrinfo failed`), so the NCA5 Northeast chapter needs a new home (for example a NOAA library copy).
