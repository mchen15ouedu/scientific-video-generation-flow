# 03: Style Guide + Timed Script

**What to build:** The agent drafts a one-page Style Guide once, for the creator to edit and approve. From then on, every Production with a Research Brief gets a Timed Script that follows it, written into the Production Doc.

**Blocked by:** 02 (Research Brief)

**Status:** resolved

- [x] The Style Guide draft covers: first person with the creator's angle up front, about a 9th-grade reading level, one analogy or local example per Segment, numbers rounded with units, no clickbait superlatives, honest uncertainty, and one closing takeaway. It is used only after the creator approves it
- [x] Timed Script order: the Question as the opening hook → the short answer within 30 s → evidence Segments → "what we don't know yet" → a tease of the Follow-up Questions
- [x] Target length is 4–7 min, estimated from the creator's measured speaking pace (a default pace until one has been measured)
- [x] Every factual sentence carries a Source ID from the Research Brief; sentences without one are flagged in the Production Doc
- [x] Each Segment carries visual direction: a graphic, stock footage or an AI-generated Shot
- [x] Each of the 3 Shorts is mapped to its Segments: Short 1 to the Question and short answer, Shorts 2–3 to the two most surprising evidence Segments. Their 3 Hooks are listed at the end
- [x] 4–5 Follow-up candidates, drawn mainly from "What the evidence doesn't say", are listed for the creator to keep, rewrite or replace
- [x] A cost estimate based on the planned Shots appears next to the Timed Script

## Comments

- The script stage must check the registry `research` field to tell a Parked Question from a written brief, and must read `research-brief.json` (written by ticket 02).
- Merged as 3bfa365.
- Cost estimate uses a guessed Higgsfield rate ($0.20 per clip-second, both aspect ratios, worst case 2 regenerations), marked unverified in config/estimates.toml until ticket 12.
- Style Guide itself is not drafted yet: `/style-guide` must be run and the creator must approve it.
- Not machine-checked (left to the skill and the creator): reading level, one analogy per Segment, no clickbait, which Shorts are "most surprising", and whether an AI Shot could pass as real footage.
- Found for code review: (a) re-running `/research` after a script exists leaves a stale Timed Script; (b) `approve-script` (ticket 01) approves a Production that has no Timed Script.
- Ticket 09 must write `content/speaking-pace.json` (`{"words_per_minute": N}`) and read the stable line IDs in `timed-script.json`.
