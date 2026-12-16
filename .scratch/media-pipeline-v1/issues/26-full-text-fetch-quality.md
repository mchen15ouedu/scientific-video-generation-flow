# 26: Full-text fetch saves real full text, by one route for papers

**What to build:** `research fetch --doi` saves the paper's text or tries the next open copy. A placeholder or landing page never counts as full text. PubMed Central copies are read by the `--doi` route, and numbers garbled by PDF extraction are caught.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-15

- [x] Text that is too short, or looks like a download placeholder or a repository landing page (title, authors and an abstract, but no body sections), is refused. The next copy is tried, and each copy that failed is listed with the reason
- [x] When every copy fails, nothing is logged as read, so `full_text_read: true` can't pass for that paper
- [x] A PubMed Central PDF link that serves the "Preparing to download" page is read from the PMC article's HTML page instead
- [x] Decide which route papers take, then write it down in the research skill, the README and the error text, which today says "read a paper with `--doi`". The creator didn't choose, so the recommended route holds until the creator says otherwise:
  - **Recommended:** papers come only through `--doi`, and `write` accepts `full_text_read: true` on a paper only from a `--doi` fetch of that DOI
  - **Alternative:** document PMC through `--url` as allowed
- [x] Characters that PDF symbol fonts garble are repaired or flagged: a minus sign extracted as "2", "±" as "6"
- [x] Tests use fake copies: a placeholder, a landing page, a PMC page, and a PDF text with garbled symbols

## Comments

- Found 2026-12-02 in the first real-Idea test (P001).
  - `fetch --doi 10.1126/sciadv.adi8259` reported success with 80 characters: "Preparing to download ... HHS Vulnerability Disclosure", PMC's interstitial.
  - `fetch --doi 10.1029/2022ef003465` saved a digitalcommons.uri.edu landing page (3,401 characters, abstract only).
  - Both would have passed as full text. The Brief marks them "not read".
- P002's agent read 6 papers with `fetch --url` on pmc.ncbi.nlm.nih.gov. That passes because nih.gov is a .gov site, and `write` accepted it once `oa_url` was set to the PMC address. All 6 were genuine gold open-access copies, so the open-access rule held, but the route contradicts the CLI's own advice.
- In Tosi et al. 2013 (10.1038/srep02710), "−10 to 2 mm/yr" was extracted as "210 to 2 mm/yr", and "0.9 ± 0.7" as "0.9 6 0.7". A finding copied from such text without checking would be wrong by a factor of 20.
- 2026-12-10, P001 re-research: the same failures again.
  - Science Advances 10.1126/sciadv.abm8446 via the PMC PDF saved PMC's 80-character placeholder.
  - RSC Advances 10.1039/d4ra05506c via the PMC PDF also gave 80 characters, though P002's fetch of the same DOI on 12-03 got the full PMC article as HTML, so the route depends on which copy is tried first.
  - Sarretta 2010 (10.1016/j.csr.2009.07.002) via Zenodo saved the record's landing page (2,289 characters), not the PDF.
  - ScienceDirect's hybrid PDF for 10.1016/j.trd.2025.104974 returned HTTP 403.
  - Fetches should also be shared across Productions: the full text already read for P002 had to be fetched again for P001.
- 2026-12-15, built.
  - **The route.** The creator didn't choose, so the recommended route holds until the creator says otherwise: papers come only through `--doi`.
    - `research_brief._was_fetched`: a paper counts as read only through a `--doi` fetch of its own DOI. A copy saved with `--url` never counts for a paper, even with `oa_url` set to it (the P002 case).
    - `full_text.fetch_agency_page` refuses any PubMed Central page before asking for it, and says to use `--doi`.
    - The route is written in the research skill (step 4), the README ("One route for papers") and the error text: the agency refusal, the PMC refusal, `write`'s "marked as read in full" message, and `fetch --help`.
  - **How it works** (`full_text.fetch_open_access_paper`):
    - Each open copy is tried in turn. `_not_full_text` refuses a download placeholder (`PLACEHOLDER_PHRASES`, such as PMC's "Preparing to download", in a page under 2,000 characters), text under 5,000 characters (`MIN_PAPER_CHARACTERS`), and a landing page with fewer than 2 different body headings (`BODY_HEADING`: Introduction, Methods, Results, Discussion, Conclusions, References, Acknowledgements, ...).
    - `_addresses` follows a PMC PDF link (either host) with its article page, `https://pmc.ncbi.nlm.nih.gov/articles/PMC.../`.
    - When every copy fails, the error lists each address with its reason and nothing is logged.
    - `--url` also refuses a placeholder, such as a bot check.
    - `_page_text` reads each PDF run with its font (pypdf's `visitor_text`). A run in a font `SYMBOL_FONTS` knows is translated: in MathematicalPi-One, "2" is a minus sign and "6" is "±". A page whose runs don't add up to pypdf's own text is left as pypdf read it.
    - `_numbers_to_check` flags what a repair missed: "0.9 6 0.7" (a decimal on one side, not inside a row of numbers), and "from 210 to 2" (a range starting with 2 that runs downward). Each comes with its likely reading.
  - **Calibrated on the saved texts of P001 and P002** (read-only): every genuine paper passes, with 2 to 8 body headings and at least 34,000 characters; all five bad copies P001 saved are refused (three PMC placeholders, the digitalcommons and Zenodo landing pages); and the flags catch all five garbled numbers in Tosi et al. 2013 and nothing in the other 30 texts.
  - **The record.**
    - `fetch` prints `failed_copies` (`url`, `problem`), `symbols_repaired` and `check_numbers`.
    - Each research log entry now carries `full_text: true`. A paper's copy logged before these checks (such as P001's placeholders) lacks it, so it no longer counts as read: fetch it again with `--doi`.
  - **Tests:**
    - `tests/test_research_fetch.py`: a placeholder, too-short text and a landing page are each refused and the next copy read; a PMC PDF serving its placeholder is read from the article page; when every copy fails, each is listed and `write` refuses the paper as read; a paper copy fetched with `--url` doesn't count; a copy logged before the checks doesn't count; `--url` refuses PMC without a request, and refuses an agency bot-check page; symbol-font minus and "±" are repaired; garbled numbers in an unknown font are flagged, and a table row is not.
    - `tests/research_samples.py`: `paper_text`, `paper_pdf` and `text_pdf` (multi-page, with `{...}` drawn in a MathematicalPi-One font). The fetch tests in `test_research_brief.py` and `test_research_privacy.py` now save a whole paper.
    - the fast suite: 462 passed
  - **Not built:** sharing fetched text across Productions (last comment above). It is not a box here.
