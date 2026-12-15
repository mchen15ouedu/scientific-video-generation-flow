# 24: OpenAlex key: documented, checked, and used without a restart

**What to build:** The pipeline treats a free OpenAlex key as part of setup. The README explains why and how to get one. Research reports whether a key is set and how much budget is left, and a key the creator saved after Claude Code started is still used.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The README's "Running" section says a free key is needed on shared networks such as a university's, how to get one on openalex.org, and how to save it as a Windows user environment variable
- [ ] README convention 7 records the decision: a key stays the creator's choice, and on 2026-12-02 the creator chose to use one, from their own sign-up
- [ ] On Windows, when `OPENALEX_API_KEY` is missing from the process environment, the key is read from the user environment in the registry (`HKCU\Environment`), so no restart is needed. The same goes for `S2_API_KEY`
- [ ] A command (for example `research budget`) prints whether a key is set, never the key itself, and the remaining budget from OpenAlex's `X-RateLimit-*` headers
- [ ] The research skill runs that command first, and stops with a clear line when the budget can't cover a Production
- [ ] Tests fake the environment, the registry read and the headers

## Comments

- Found 2026-12-02 in the first real-Idea test. Keyless use gets $0.10 a day (about 100 searches), shared by everyone behind the network's IP. On the OU network it was used up by midday. A free key gets $1 a day of its own (OpenAlex help, "Authentication").
- The creator signed up on the website and saved the key as the user environment variable `OPENALEX_API_KEY` (the creator's choice over letting the agent request one with their email). Claude Code had started earlier, so its processes didn't see the variable. The run worked around it with a scratch wrapper that read the variable from the user environment for each command.
- The key travels as the `api_key` query parameter (`scholarly._openalex_get`). `web` errors print only the host, so it never reaches output. Keep it that way.
