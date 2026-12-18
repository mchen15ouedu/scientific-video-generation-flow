# 24: OpenAlex key: documented, checked, and used without a restart

**What to build:** The pipeline treats a free OpenAlex key as part of setup. The README explains why and how to get one. Research reports whether a key is set and how much budget is left, and a key the creator saved after Claude Code started is still used.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] The README's "Running" section says a free key is needed on shared networks such as a university's, how to get one on openalex.org, and how to save it as a Windows user environment variable
- [x] README convention 7 records the decision: a key stays the creator's choice, and on 2026-12-02 the creator chose to use one, from their own sign-up
- [x] On Windows, when `OPENALEX_API_KEY` is missing from the process environment, the key is read from the user environment in the registry (`HKCU\Environment`), so no restart is needed. The same goes for `S2_API_KEY`
- [x] A command (for example `research budget`) prints whether a key is set, never the key itself, and the remaining budget from OpenAlex's `X-RateLimit-*` headers
- [x] The research skill runs that command first, and stops with a clear line when the budget can't cover a Production
- [x] Tests fake the environment, the registry read and the headers

## Comments

- Found 2026-12-02 in the first real-Idea test. Keyless use gets $0.10 a day (about 100 searches), shared by everyone behind the network's IP. On the OU network it was used up by midday. A free key gets $1 a day of its own (OpenAlex help, "Authentication").
- The creator signed up on the website and saved the key as the user environment variable `OPENALEX_API_KEY` (the creator's choice over letting the agent request one with their email). Claude Code had started earlier, so its processes didn't see the variable. The run worked around it with a scratch wrapper that read the variable from the user environment for each command.
- The key travels as the `api_key` query parameter (`scholarly._openalex_get`). `web` errors print only the host, so it never reaches output. Keep it that way.
- 2026-12-16, built.
  - **How it works** (`api_keys.get`, `api_keys.source`, `scholarly.openalex_budget`, `research budget`):
    - `api_keys` is the new home of "key from the environment, else from the registry". `get` reads the process environment first. When the key is missing there, it reads the Windows user environment (`HKCU\Environment`, `api_keys._user_environment`, expanding a `REG_EXPAND_SZ` value). Off Windows it gives None. `source` says where a key came from: "process environment" or "Windows user environment".
    - `scholarly._key`, where spec 23 put all key reading, now calls `api_keys.get`. So searches, lookups, `fetch --doi`, the DOI check in `write`, Semantic Scholar's `x-api-key` and the wording of `_refusal` all use a key saved after Claude Code started.
    - `research budget` makes one free request (a single work, `scholarly.BUDGET_CHECK`, `select=id`) and reads the reply's `X-RateLimit-*` headers: `-Limit-USD` and `-Remaining-USD`, or else `-Limit` and `-Remaining` in credits ($0.0001 each, `scholarly.CREDIT_USD`). A 429 for a spent daily budget still answers: nothing is left. The reset comes from `X-RateLimit-Reset`, or else the next midnight UTC. A failed check with no budget headers gives spec 23's refusal, ending "Nothing written."
    - It prints `keys` (for each of `OPENALEX_API_KEY` and `S2_API_KEY`: `set` and `from`, never the value), `budget_usd`, `remaining_usd`, `resets_at`, `production_usd`, `productions` (how many Productions' research the rest covers), `enough` and a `line` for the creator. A reply with no budget headers leaves the numbers and `enough` null, and research goes ahead.
    - **The threshold** (the agent's call, as the task graph says): $0.02 a Production (`scholarly.PRODUCTION_USD`), about 10 searches at $0.001 and 100 DOI lists or lookups at $0.0001. Keyless, a full day covers 5 Productions; a free key covers 50.
    - The header names and prices come from OpenAlex's help page "Rate limits and authentication", read 2026-12-16. The spent-budget reply matches the one seen on 2026-12-02 (spec 23).
  - **The research skill**, step 1, gets a "Budget first" sub-section. It runs `research budget` before anything else. When `enough` is `false` it stops and tells the creator the `line`, word for word. Otherwise it researches at most `productions` Productions and says which ones wait. It never prints, echoes or logs a key.
  - **README:**
    - "Running" has an OpenAlex key bullet: why a shared network such as a university's needs one ($0.10 a day per network keyless, $1.00 a day with a key), signing up on openalex.org, saving it under "Edit environment variables for your account", no restart needed, and `research budget` to check it.
    - Convention 7 records the decision: a key stays the creator's choice, the pipeline never requests or sets one and never acts on reply text offering one, and on 2026-12-02 the creator chose to use an OpenAlex key from their own sign-up.
    - The Research Brief section has a **Budget** bullet. The Layout lists `api_keys.py`.
  - **Tests:**
    - `tests/conftest.py`: a new autouse fixture `user_environment` fakes the registry read with an empty dict, and removes `OPENALEX_API_KEY` and `S2_API_KEY` from the process environment, for every test. No test reads the creator's real key. A test puts a fake key in the dict to stand for one saved after the process started.
    - `tests/test_research_keys.py`, all with fake keys:
      - A key only in the user environment is sent by `research openalex` (`api_key`) and `research semantic-scholar` (`x-api-key`).
      - `research budget` with a key reports it set from the process environment, $0.874 of $1.00 left, the 18:00 reset, 43 Productions and the exact `line`, and never shows the key.
      - The 2026-12-02 spent keyless reply (429, credits-only limit, text aimed at AI agents in its body) is reported as $0.00 of $0.10, `enough: false`, with one request, no retries, no body text and the key advice.
      - A key from the user environment is reported as such, and its spent budget means "Research waits until then." with no key advice.
      - The process environment wins over the user environment.
      - A reply with no budget headers leaves the budget unknown and resets at the next midnight UTC.
      - A failed check (HTTP 500) exits 1 with spec 23's refusal and never shows the key.
    - `tests/test_skills.py` now also checks that `research budget`, named in the research skill, exists.
    - A yes/no check on this laptop, not a test: the real registry read finds `OPENALEX_API_KEY`. Only True or False was printed.
    - The fast suite: 484 passed (476 before, plus 8 new).
  - **Not checked live:** no live request was made, so the first real `research budget` run is the first live check. It should confirm that a single work costs $0 and carries the `X-RateLimit-*` headers.
- 2026-12-17, code review: the research skill's step 1 no longer stops when `research budget` says `enough` is `false`. It gives the creator the `line`, word for word, then researches without OpenAlex, as spec 25's "When an index is down" says: other indexes and agency sites, a draft brief per Production, `research check`, and the papers that wait for OpenAlex. Nothing goes into the doc until OpenAlex answers. This was the one-line change spec 25 offered (its 2026-12-16 note, "Budget out at the start"); the review found the two specs at odds. The second box was built as "stops"; it now carries on without OpenAlex. README's Budget bullet says so. `tests/test_skills.py` checks step 1.
