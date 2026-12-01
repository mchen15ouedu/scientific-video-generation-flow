# 02: Research Brief

**What to build:** For a picked-up Production, the agent researches its Question and fills the Research Brief section of the Production Doc.

**Blocked by:** 01 (Basic flow: Idea → Production Doc)

**Status:** resolved

- [x] 5–15 Sources, each a peer-reviewed paper or an agency report or dataset, with a Source ID, a plain-language finding, a link and its open-access status
- [x] Full text is read only from open-access copies
- [x] The creator's own papers come from a list the creator supplies, so no personal identifiers are sent in searches. They are checked first and included when relevant
- [x] A claims table maps each claim to Source IDs
- [x] A "What the evidence doesn't say" section lists limits, disagreements and open questions
- [x] News and social posts appear only as labelled News Pegs, never as support for a claim
- [x] A Question the evidence can't support is Parked with a reason, instead of getting a thin Brief

## Comments

- Merged to integration/media-pipeline-v1 as 2cf3cb5.
- There is no direct Unpaywall client, because Unpaywall requires an email on every call; OpenAlex supplies the open-access data instead.
- Optional `OPENALEX_API_KEY` and `S2_API_KEY` environment variables are supported; without keys, Semantic Scholar rate-limits and OpenAlex allows about $0.10/day per IP.
