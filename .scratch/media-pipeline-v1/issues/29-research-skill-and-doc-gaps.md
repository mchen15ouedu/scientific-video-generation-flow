# 29: Research skill and Production Doc gaps

**What to build:** The research skill covers the cases the first real run hit, and the Production Doc shows where an agency Source was actually read.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The skill says a paper with no open copy and no abstract can't be a Source: a web summary of it is not enough
- [ ] The skill says how to cite an agency publication read from another .gov mirror: set `oa_url` to the mirror and keep `link` on the agency's own page
- [ ] The doc's Sources list shows `oa_url` for `public` agency Sources (today it shows it only for open papers), so the creator sees which copy was read
- [ ] The skill says to check any number that looks odd in extracted PDF text against the abstract (see ticket 26)
- [ ] The skill's step 1 says what to do when two Productions are researched at once: run `research write` one at a time (see ticket 30)

## Comments

- Found 2026-12-02 in the first real-Idea test (P002).
  - The research agent first listed a Venice wood-pile paper (10.1016/j.conbuildmat.2016.02.144). OpenAlex says it's closed with no abstract, so the agent's finding came from a web summary. I dropped it before writing.
  - FEMA's bulletin was read from a Montana state copy, put in `oa_url`, and noted in the citation by hand, because the doc doesn't display `oa_url` for agency Sources.
