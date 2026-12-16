# 23: Index errors name the real cause and fail fast

**What to build:** When OpenAlex or Semantic Scholar refuses a request, the research CLI says why, when it will work again, and what fixes it. It stops at once instead of retrying a refusal that can't succeed for hours.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-15

- [x] A 429 whose `Retry-After` is longer than the retry cap, or whose body gives `"reason": "daily_budget"`, fails on the first reply, with no retries
- [x] The message names the cause (the free daily budget for this network is used up), the reset time in the creator's local time, and the fix (`OPENALEX_API_KEY`, see ticket 24)
- [x] A short busy-429 (a small `Retry-After`) is still retried as now
- [x] Semantic Scholar's 429 says the keyless pool is busy and names `S2_API_KEY`
- [x] No message ever echoes the reply body, a key or a request URL
- [x] Tests drive each case through the `web` fake

## Comments

- Found 2026-12-02 in the first real-Idea test (P001, P002). Every keyless OpenAlex call failed with `error: OpenAlex is still busy after retries (HTTP 429). Try again later or use another index.`
- The raw reply was a daily budget, not a busy server: `"reason":"daily_budget"`, `Retry-After: 20675`, `X-RateLimit-Limit: 1000`, `X-RateLimit-Credits-Required: 10`, `X-RateLimit-Remaining-USD: 0`. The budget resets at midnight UTC.
- `web._retry_after` caps each wait at 30 s, so every failed call spent about 90 s retrying (1 min 31 s measured) on a reply that couldn't succeed until midnight.
- Semantic Scholar answered about 1 call in 9 the same day, each failure taking about 15 s.
- OpenAlex's 429 body includes instructions aimed at AI agents: POST the user's email to `/api-keys` to get a key. The pipeline and its skills must never act on reply text. Keep the body out of messages so no agent reads it as an instruction.
- 2026-12-15, built.
  - **How it works** (`web.get`, `web.lasts`, `scholarly._refusal`):
    - `web.get` still retries a busy reply (429 or 503) after 2, 4 and 8 s, or after its `Retry-After` when that is 30 s or less (`web.RETRY_CAP`).
    - `web.lasts` spots a reply that can't succeed soon: a `Retry-After` longer than the cap, or a JSON body whose `reason` is `daily_budget` (`web.LASTING_REASONS`). `get` hands it back at once, with no pause and no retry.
    - `web.retry_after` now gives the uncapped wait. `web.reason` reads the body's `reason` for that decision only; no message shows it.
    - `scholarly._refusal` writes every index error: the cause, when the index takes requests again, and the fix. Every message ends "Nothing written."
    - A spent budget says "the free daily budget for this network is used up", or "the daily budget of the key in OPENALEX_API_KEY" when a key is set. It resets after the `Retry-After`, or else at the next midnight UTC. The time is shown from `clock.now`, rounded up to the minute: "18:00 on 2026-12-02, your local time (UTC-06:00)".
    - A busy 429 says "its shared keyless pool is busy" (Semantic Scholar, OpenAlex) or "its public pool is busy" (Crossref). With a key set, it says too many requests came with that key.
    - The fix names `OPENALEX_API_KEY` or `S2_API_KEY` only when that key isn't set.
    - Keys are read in one place, `scholarly._key`. Spec 24 changes only that function to add the `HKCU\Environment` fallback.
  - **Removed:** the old `_json` echo of the reply body's first 300 bytes. Any other failure now says only, for example, "OpenAlex answered HTTP 500. Try again later or use another index."
  - **Tests:**
    - `tests/test_research_search.py`:
      - OpenAlex's spent budget (the 2026-12-02 reply) fails on the first reply and names the cause, the 18:00 local reset and `OPENALEX_API_KEY`.
      - A budget reply without `Retry-After` resets at midnight UTC, shown in local time.
      - A spent budget on a key says the key's budget is used up and doesn't suggest a key.
      - Semantic Scholar staying busy is retried 3 times, then names the keyless pool and `S2_API_KEY`.
      - A 1-hour `Retry-After` fails at once and says until when.
      - A 5 s `Retry-After` is still retried after 5 s.
    - `tests/test_research_privacy.py`: 5 refusals (daily budget, busy, long wait, HTTP 500, HTTP 403), each with text aimed at AI agents in its body. Across `openalex`, `lookup`, `semantic-scholar` and `crossref`, with fake keys set, the error never holds the body, a key, `api_key=` or any part of a URL.
    - The fast suite: 476 passed (451 before, plus 25 new).
  - **Follow-up, outside this spec:** `datasets._get_json` still names the request URL in its errors ("answered 403 to <url>"). Those data services take no key, but the same rule would fit there.
