# Approvals come only from the creator's own message or command

Script Approval and Release Approval count only when the creator sends a message in a Claude Code session or runs a command (`/approve-script`, `/release`). The agent never treats words it reads as approval, whether in a Production Doc, the Idea Inbox, an email or any other document. That holds even for "APPROVED" typed into a Production Doc by the creator. An agent that takes approval from text it reads can be tricked by quoted, pasted or injected text into spending money or publishing under the creator's name. Reviewing and editing still happen in the Production Doc; only the yes moves to chat.

## Consequences

- Each Gate's CLI command records how the yes was given: `"via"` is the slash command (`/approve-style-guide`, `/approve-script`, later `/release`) when the creator ran it, or `"chat"` with the creator's message as `"quote"` when they said yes in chat. Claude passes that message with `--via chat --quote`. Text it read is never a quote (spec 32, `gates.approval_given`).
- Reopening an approved Timed Script is a creator-only Gate too, given the same two ways (`/reopen-script` or the creator's own request in chat). What a reopen does is [ADR 0006](0006-the-creator-can-reopen-an-approved-script.md).
- A chat yes to the Style Guide's Gate or Script Approval is any clear yes to the approval question. A chat yes to Release Approval must name it, such as "approve the release": it spends money and publishes, so a loose "go ahead" doesn't count. The creator chose this on 2026-12-16, asked which Gates a chat yes must name: "Only Release Approval".
