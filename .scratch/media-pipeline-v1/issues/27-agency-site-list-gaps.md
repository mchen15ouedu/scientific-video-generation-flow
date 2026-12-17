# 27: Agency site list covers the agencies the stories need

**What to build:** `full_text.AGENCY_DOMAINS` accepts the government and intergovernmental agencies that the research stage keeps needing. A refusal tells the creator how to get a missing agency added.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] `mil` is accepted, for the US Army Corps of Engineers (`usace.army.mil`)
- [x] National government suffixes in common use are added, at least `gov.it`, `gob.es`, `gov.br`, `admin.ch`, with a test each
- [x] Agencies on generic domains are accepted as exact hosts (for example `historicengland.org.uk`, `rijkswaterstaat.nl`, `dwd.de`, `knmi.nl`), each with a one-line comment saying which agency it is
- [x] The refusal says the host isn't on the list and where the list lives, so the creator can approve an addition
- [x] The graphics providers' own host lists (`datasets.PROVIDERS`) are unchanged

## Comments

- Found 2026-12-02 in the first real-Idea test. `fetch --url` on usace.army.mil was refused: `error: https://www.usace.army.mil/... is not on an agency site.` The Corps runs the New York Harbor storm-barrier study, which P001 needed. Italy's ISPRA, which keeps Venice's tide records, is on `isprambiente.gov.it`, and Historic England, a public body, is on `.org.uk`. Both would be refused the same way.
- Keep the list deliberate: a suffix covers only domains that only governments can register. Anything else goes in as an exact host.
- 2026-12-16, built.
  - **How it works.**
    - `full_text.AGENCY_DOMAINS` is now two groups: domains only governments can register under, then agencies on generic domains by exact host, each with a one-line comment naming the agency. Matching is unchanged (`full_text.is_agency_url`): a host equal to an entry, or under it. So `www.knmi.nl` and `opendata.dwd.de` count, and `notdwd.de` doesn't.
    - **Added suffixes:** `mil` (usace.army.mil), `gov.it`, `gob.es`, `gov.br`, `admin.ch`.
    - **Added exact hosts:** `historicengland.org.uk`, `rijkswaterstaat.nl`, `knmi.nl`, `dwd.de`. The exact hosts already listed (`canada.ca`, `copernicus.eu`, `ipcc.ch`, the UN bodies, `ucar.edu`, `bgs.ac.uk`, `ceh.ac.uk`) got their comments too. `canada.ca` moved to the exact-host group.
    - Only the additions this spec names went in. Any other agency waits for the creator's approval.
    - `full_text.not_on_agency_list(host)` is the refusal's sentence: the host "isn't on the agency site list (`AGENCY_DOMAINS` in media_pipeline/full_text.py)", and the creator can approve adding it. `full_text.fetch_agency_page` and `research_brief._source_problems` both use it, so `fetch --url` and `write` say the same thing. The `research_brief.py` edit is that one sentence and its import.
    - `fetch --url` on an address without `http://` or `https://` (such as `www.usace.army.mil/...`) now says to give the full address, rather than a refusal that names no host.
    - `datasets.PROVIDERS` is unchanged: `datasets.py` is not in the diff.
  - **Docs.** README: a new "The agency site list" bullet in the research section. Research skill step 4: one bullet. On a refusal for an agency's own site, tell the creator the host and the agency, and don't read it another way.
  - **Tests:**
    - `tests/test_research_fetch.py`:
      - `fetch --url` reads a page on `usace.army.mil`, `isprambiente.gov.it`, `miteco.gob.es`, `gov.br` and `meteoswiss.admin.ch`, one test each, and on each of the four new exact hosts.
      - A site on the same generic domain as a listed agency (`riverfacts.org.uk`, `weather-blog.de`, `notdwd.de`) is refused, with no request sent.
      - The refusal names the host and where the list lives, and ends "Nothing written.".
      - An address without https is refused with how to write it.
    - `tests/test_research_brief.py`: `write` accepts an agency Source on `usace.army.mil`, and refuses one off the list, saying where the list lives.
    - the fast suite: 570 passed
