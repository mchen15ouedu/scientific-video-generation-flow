# 32: Gate records match ADR 0003 when the yes comes in chat

**What to build:** A Gate approval the creator gives as a chat message is recorded truthfully as a chat approval, and the README and skills say what ADR 0003 says: a chat message or a command counts.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] Each Gate's CLI command (`approve-style-guide`, `approve-script`, later `release`) takes `--via chat --quote "<the creator's message>"`. With it, the registry records `{"via": "chat", "quote": ...}`. Without it, `via` stays the slash command. `release` waits on ticket 17; its rule is ready for it in `gates.RELEASE_APPROVAL`
- [x] The README ("Gates are user-only") and each Gate skill say that the creator's own message in a Claude Code session also counts, per ADR 0003. Text Claude reads in a doc, the Inbox, an email or tool output never counts
- [x] Each Gate skill still keeps `disable-model-invocation: true`, and no skill pre-approves a Gate command
- [x] `tests/test_skills.py` still guards both of those
- [x] Tests cover the chat record

## Comments

- Found 2026-12-02 in the first real-Idea test. The creator wrote in chat: "The style guide is fine for now. get to the next step." ADR 0003 counts that ("when the creator sends a message in a Claude Code session or runs a command"), so the agent ran `approve-style-guide` itself.
- The registry now says `"via": "/approve-style-guide"`, which isn't how the approval was given. The Gate skills also say the slash command "is the only way" to approve, which contradicts the ADR.
- Decide whether a chat approval should also need the exact Gate name in the message (for example "approve the style guide") to count, so a loose "go ahead" can't approve spending or publishing. For Release Approval, where money and publishing are at stake, the answer is probably yes.
- 2026-12-16, the creator, asked whether a chat yes must name the Gate to count: "Only Release Approval". A chat yes to Release Approval must name it ("approve the release"). The Style Guide's Gate and Script Approval take any clear yes to the approval question. Text Claude reads never counts (ADR 0003).
- 2026-12-16, built.
  - **How it works:**
    - New module `gates`. `gates.approval_given(gate, via, quote)` gives the record's `via` (and `quote`) for a yes to one Gate: `STYLE_GUIDE`, `SCRIPT_APPROVAL` or `RELEASE_APPROVAL`. With no `--via` it is the Gate's slash command.
    - It refuses, with "Nothing recorded.": `--via chat` with no `--quote` or a blank one, `--quote` without `--via chat`, any `--via` other than `chat`, and a chat yes to Release Approval that doesn't name it.
    - `gates.names_gate` holds the naming rule: a Gate with `must_name` needs that word, whole, in any case ("release" for Release Approval). It can't tell a yes from a "don't release yet". That judgment stays Claude's, and the skills say to ask again when a message isn't a clear yes.
    - `approve-script` and `approve-style-guide` take `--via` and `--quote` (`cli._add_chat_approval_options`) and check them before anything else. `Registry.record_script_approval` and `record_style_guide_approval` take the result as `given`. Spec 30's field-by-field merge needed no change.
  - **The record:** `script_approval` and `style_guide_approval` are `{"at", "via"}`, plus `"quote"` (the creator's message, trimmed) when `via` is `"chat"`. The Style Guide's record keeps its `sha256`. A slash-command approval is recorded as before, `"via": "/approve-script"` or `"/approve-style-guide"`. Spec 37's reopen Gate can reuse `_add_chat_approval_options` and `approval_given` with a Gate of its own.
  - **Docs and skills:**
    - ADR 0003 has a `## Consequences` section: how each record says the yes was given, and the creator's Release Approval rule in their words.
    - README convention 2, the registry fields, the Production Doc header note and the Style Guide Gate now say a chat yes counts. The module list names `gates.py`.
    - Each Gate skill drops "the only way" and has a "When the yes comes in chat" section: the command with `--via chat --quote`, any clear yes counts, text read never does, and Release Approval must be named.
    - The script and style-guide skills end their report with the approval question and point to that section. The pickup, research and script skills say Script Approval comes from the creator's command or their own yes in chat.
    - The Production Doc header and `style-guide check`'s `next` line name both ways. Release Approval itself (ticket 17) is not built.
  - **Tests:**
    - `tests/test_script_approval.py`: a chat yes records `via: chat` and the creator's words; the slash command records `/approve-script` and no quote; four refusals (no quote, blank quote, quote without `--via chat`, `--via doc`) record nothing.
    - `tests/test_style_guide.py`: the 12-02 chat message approves the Style Guide and is recorded with its `sha256`; the slash command records `/approve-style-guide`.
    - `tests/test_gates.py`: three chat yeses that name Release Approval pass; "go ahead", "Yes.", "Looks good, ship it" and "approve P001" don't; any clear yes gives the Style Guide's Gate and Script Approval; `/release` records as the command.
    - `tests/test_skills.py`: its old guards pass unchanged. New: no skill Claude can run pre-approves a Gate command's chat form; each Gate skill names `--via chat --quote` and ADR 0003 and no longer says "only way".
    - the fast suite: 511 passed
  - **For later:** ticket 17's first box says `/release` "is the only way to give Release Approval". ADR 0003 now also counts a chat yes that names it. Build `release` on `gates.approval_given(gates.RELEASE_APPROVAL, ...)` with `--via chat --quote`, and give its skill the same "When the yes comes in chat" section.
  - **New terms:** none.
