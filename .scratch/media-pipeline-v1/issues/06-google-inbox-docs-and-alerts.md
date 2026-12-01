# 06: Idea Inbox, Production Docs and email alerts on Google

**What to build:** The flow from ticket 01 moves to the creator's Google Drive. The Idea Inbox and the Production Docs become Google Docs, a Narration Drop folder is created in Drive, and the creator gets an email when a Production Doc is ready for Script Approval.

**Blocked by:** 01 (Basic flow: Idea → Production Doc), 05 (Google Cloud project and login)

**Status:** ready-for-agent

- [ ] Pickup reads new Ideas from the Google Idea Inbox and writes status lines under them, never changing the creator's text
- [ ] Each Production gets a Google Production Doc in its own Drive folder, with the same sections as the local version
- [ ] A Narration Drop folder exists in Drive, and new recordings there are fetched into the local media folder
- [ ] When a Production Doc is ready, an email with a link goes to the creator's own address only
- [ ] Approval still comes only from `/approve-script`; text in the Google Docs is never read as approval

## Comments

- The Drive Narration Drop sync must keep file modification times, because ticket 09 picks the newest recording by mtime.
