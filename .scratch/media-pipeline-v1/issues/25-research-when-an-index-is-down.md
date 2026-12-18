# 25: Research keeps going when an index is down

**What to build:** When OpenAlex is unreachable or out of budget, the research stage can still search, draft and check a Research Brief. Only the OpenAlex-dependent checks wait, and the stage says which ones.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] `research check P### <brief.json>` runs every check `research write` runs except the OpenAlex lookups, writes nothing, and lists the papers whose DOI and open-access status still need OpenAlex
- [x] `research write`'s refusal names each unverified DOI separately from real problems
- [x] The research skill has a short "when an index is down" section: carry on with Crossref, agency sites and `check`; save the draft; list what to look up later; never guess an open-access status
- [x] Crossref search results show open-access status as unknown, never as missing
- [x] Tests cover `check` with OpenAlex blocked

## Comments

- Found 2026-12-02 in the first real-Idea test. OpenAlex is a single point of failure. `lookup`, `fetch --doi`, `own-papers` (once DOIs are listed) and the DOI and open-access check inside `write` all need it, with no fallback. Running two Productions' research in parallel also split one small budget between them.
- Crossref worked (about 1 s a search) but returns no open-access status, null abstracts for Elsevier and Nature, and noisy results (book chapters, peer-review records, preprints).
- P002's research agent got by with a scratch script that ran `research_brief.check` with the OpenAlex lookup stubbed out. That is the command this ticket asks for. `write` already calls OpenAlex only after every other check passes, which made that possible.
- 2026-12-16, built.
  - **How it works:**
    - `research check P### <brief.json>` (`research.check_brief`) runs `write`'s checks with `look_up_papers=None`: the Production Doc is ready, there is no Script Approval yet, and every shape, Source, claim, gap, News Peg, creator-paper and fetched-copy check runs. It never asks OpenAlex and writes nothing. Exit 0 prints `code`, `sources` and `needs_openalex`. Exit 1 lists the problems, then, under "Still to verify with OpenAlex", each paper still waiting, and ends "Nothing written."
    - `research_brief.check` treats `look_up_papers` being None, or returning None, as "OpenAlex can't be asked", and skips only `_index_problems`. `research_brief.needs_openalex` lists every paper with a DOI (`id`, `doi`, `open_access`): the ones `_index_problems` would cover.
    - `research.write_brief` catches any error from the OpenAlex lookup: a refusal, such as a spent budget (spec 23's message), or "Could not reach api.openalex.org". It then refuses with `_refused_while_openalex_is_down`. That lists the real problems first, or "every other check passed". Next come each unverified paper, one line each, and OpenAlex's own error. It ends with "Run `research write` again once OpenAlex answers; until then `research check` runs every other check. Nothing written." When OpenAlex answers, nothing changes.
    - **Never guess an open-access status.** A paper's `open_access` may be `unknown` (`scholarly.OPEN_ACCESS_UNKNOWN`). `check` passes it and lists the paper in `needs_openalex`. `write` asks OpenAlex and refuses it with OpenAlex's status: "S2: open_access is unknown; OpenAlex says green. Set open_access to green, and oa_url to the open copy `research lookup` lists." Without this, a draft could pass `check` only by guessing. An agency Source still needs `public` or OpenAlex's word.
    - Crossref candidates (`scholarly._from_crossref`) give `open_access.status` as `unknown`, never null.
  - **The research skill**, step 3, has a new sub-section, "When an index is down". It says to keep going with Crossref, Semantic Scholar and agency sites, and never to guess an open-access status (`unknown` until `lookup` gives it). It says to save the draft as `content/productions/P###/research-brief-draft.json` and run `research check` on it. The report lists each Production waiting for OpenAlex, its draft, its `needs_openalex` and when OpenAlex works again. Once OpenAlex answers, Claude starts from the draft: `lookup` each paper, then `write`.
  - **README**, Research Brief: a new "When OpenAlex is down" bullet.
  - **For the creator:**
    - **Budget out at the start.** Spec 24's step 1 still stops when `research budget` says `enough` is `false`. This spec says research keeps going when OpenAlex is out of budget. Spec 24's box stays as built, so the new section covers OpenAlex failing mid-run, or `research budget` failing because OpenAlex can't be reached. If you want an empty budget at the start to go into the same draft-and-check mode, that is a one-line change to step 1.
    - **Saving the draft.** It uses Claude's file Write tool. The skill's `allowed-tools` doesn't pre-approve that, so it may ask permission. The pipeline never reads the draft unless it is passed to `check` or `write`.
    - No new GLOSSARY terms.
  - **Tests:**
    - `tests/test_research_index_down.py`, with OpenAlex refusing every request (the spent-budget reply of 2026-12-02):
      - `check` passes a good draft with no OpenAlex request, and lists S1 to S3 with their DOIs and statuses.
      - `check` lists real problems apart from the papers still to verify.
      - A malformed brief gets only its shape problems.
      - `check` refuses once Script Approval covers the brief.
      - `write` with OpenAlex down names each unverified paper, the cause and the reset time, with one "Nothing written.".
      - `write` lists real problems apart from unverified papers.
      - `write` with OpenAlex unreachable names the host.
      - A draft may leave a paper's status `unknown`. `write`, with OpenAlex up, refuses it with OpenAlex's status. An agency Source can't be `unknown`.
    - `tests/test_research_search.py`: the Crossref candidate's status is now `"unknown"`.
    - `tests/test_skills.py` checks that `research check`, named in the skill, exists.
    - the fast suite: 559 passed (11 new)
- 2026-12-17, code review fixed.
  - Step 1 of the research skill now goes into this draft-and-check mode when the budget is spent at the start, too (see spec 24, 2026-12-17).
  - The skill's `allowed-tools` lacked a way to save the draft this section asks for. It now has `Write(content/productions/P*/research-brief-draft.json)`, and only that path. `tests/test_skills.py` checks both.
