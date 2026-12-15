# 25: Research keeps going when an index is down

**What to build:** When OpenAlex is unreachable or out of budget, the research stage can still search, draft and check a Research Brief. Only the OpenAlex-dependent checks wait, and the stage says which ones.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `research check P### <brief.json>` runs every check `research write` runs except the OpenAlex lookups, writes nothing, and lists the papers whose DOI and open-access status still need OpenAlex
- [ ] `research write`'s refusal names each unverified DOI separately from real problems
- [ ] The research skill has a short "when an index is down" section: carry on with Crossref, agency sites and `check`; save the draft; list what to look up later; never guess an open-access status
- [ ] Crossref search results show open-access status as unknown, never as missing
- [ ] Tests cover `check` with OpenAlex blocked

## Comments

- Found 2026-12-02 in the first real-Idea test. OpenAlex is a single point of failure. `lookup`, `fetch --doi`, `own-papers` (once DOIs are listed) and the DOI and open-access check inside `write` all need it, with no fallback. Running two Productions' research in parallel also split one small budget between them.
- Crossref worked (about 1 s a search) but returns no open-access status, null abstracts for Elsevier and Nature, and noisy results (book chapters, peer-review records, preprints).
- P002's research agent got by with a scratch script that ran `research_brief.check` with the OpenAlex lookup stubbed out. That is the command this ticket asks for. `write` already calls OpenAlex only after every other check passes, which made that possible.
