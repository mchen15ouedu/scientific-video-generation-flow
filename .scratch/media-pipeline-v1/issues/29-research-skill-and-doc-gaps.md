# 29: Research skill and Production Doc gaps

**What to build:** The research skill covers the cases the first real run hit, and the Production Doc shows where an agency Source was actually read.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] The skill says a paper with no open copy and no abstract can't be a Source: a web summary of it is not enough
- [x] The skill says how to cite an agency publication read from another .gov mirror: set `oa_url` to the mirror and keep `link` on the agency's own page
- [x] The doc's Sources list shows `oa_url` for `public` agency Sources (today it shows it only for open papers), so the creator sees which copy was read
- [x] The skill says to check any number that looks odd in extracted PDF text against the abstract (see ticket 26)
- [x] The skill's step 1 says what to do when two Productions are researched at once: run `research write` one at a time (see ticket 30)

## Comments

- Found 2026-12-02 in the first real-Idea test (P002).
  - The research agent first listed a Venice wood-pile paper (10.1016/j.conbuildmat.2016.02.144). OpenAlex says it's closed with no abstract, so the agent's finding came from a web summary. I dropped it before writing.
  - FEMA's bulletin was read from a Montana state copy, put in `oa_url`, and noted in the citation by hand, because the doc doesn't display `oa_url` for agency Sources.
- 2026-12-16, built.
  - **How it works:**
    - `research_brief._open_access_text`: a `public` agency Source with `oa_url` now reads "public agency publication, copy at <oa_url>. Full text read." Its `- Link:` line stays on the agency's own page. Without `oa_url` the line is unchanged.
    - `research_brief._source_problems`: an agency Source's `oa_url`, when given, must be an http or https address ("S4: oa_url must be the http or https address of the copy you read."). The doc now shows it, so a name such as "Montana state copy" is refused. An open paper's rule is unchanged.
    - `write` already counted an agency Source as read when its `oa_url` or its `link` was fetched with `--url`, so a copy read on another government site passed before. Only the doc and the check changed.
  - **The research skill** (no step renumbered):
    - The "Open access" rule at the top: a paper with no abstract either can't be a Source.
    - Step 1, a new sub-section "Two Productions at once": agree who takes which Production and count both against one `productions` number from `research budget`; search, read and draft side by side; run `research write` for one Production at a time; on a registry refusal ("Run the command again"), run the same `write` again. Spec 30 made two saves on different Productions merge, so the reason given is OpenAlex: each `write` checks its papers for several seconds, and two at once compete for its rate limit.
    - Step 4: a paper with no open copy and no abstract can't be a Source, and a web summary (news story, blog post, search snippet) is not enough. A bullet after spec 26's `check_numbers` bullet: check any other odd-looking number against the paper's abstract, which the PDF's fonts can't garble, and leave it out of the finding when the abstract doesn't give it. A bullet for an agency publication read from another government site's copy (a state agency's copy of a FEMA bulletin): `fetch --url` the copy, set `oa_url` to it, keep `link` on the agency's own page, and keep the copy out of the citation. The "Done when" says no Source rests on a web summary alone.
    - Step 6, a new field-rule bullet, **oa_url** of an agency Source. It is a separate bullet, so the `sources` bullet that specs 36 and 38 edit is unchanged.
  - **README**, Research Brief: a new bullet, "A copy on another government site".
  - No new GLOSSARY terms.
  - **Tests:**
    - `tests/test_research_brief.py`: an agency report fetched from a dnrc.mt.gov copy, with that copy in `oa_url`, is written, and the doc shows its own link and "public agency publication, copy at <copy>. Full text read."; an agency Source whose `oa_url` is a name, not an address, is refused and nothing is written.
    - `tests/test_skills.py`: the research skill says, in the right step, to run `research write` one Production at a time (step 1), that a paper with no open copy and no abstract can't be a Source (step 4), to put another government site's copy in `oa_url` and keep `link` on the agency's page (steps 4 and 6), and to check odd numbers against the abstract (step 4).
    - the fast suite: 577 passed (6 new)
