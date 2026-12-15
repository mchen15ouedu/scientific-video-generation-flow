# 26: Full-text fetch saves real full text, by one route for papers

**What to build:** `research fetch --doi` saves the paper's text or tries the next open copy. A placeholder or landing page never counts as full text. PubMed Central copies are read by the `--doi` route, and numbers garbled by PDF extraction are caught.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Text that is too short, or looks like a download placeholder or a repository landing page (title, authors and an abstract, but no body sections), is refused. The next copy is tried, and each copy that failed is listed with the reason
- [ ] When every copy fails, nothing is logged as read, so `full_text_read: true` can't pass for that paper
- [ ] A PubMed Central PDF link that serves the "Preparing to download" page is read from the PMC article's HTML page instead
- [ ] Decide which route papers take, then write it down in the research skill, the README and the error text, which today says "read a paper with `--doi`":
  - **Recommended:** papers come only through `--doi`, and `write` accepts `full_text_read: true` on a paper only from a `--doi` fetch of that DOI
  - **Alternative:** document PMC through `--url` as allowed
- [ ] Characters that PDF symbol fonts garble are repaired or flagged: a minus sign extracted as "2", "±" as "6"
- [ ] Tests use fake copies: a placeholder, a landing page, a PMC page, and a PDF text with garbled symbols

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
