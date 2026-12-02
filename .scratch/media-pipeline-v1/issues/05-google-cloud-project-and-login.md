# 05: Google Cloud project and login

**What to build:** The creator sets up a Google Cloud project so the agent can sign in to the creator's personal Google account. The agent provides a step-by-step checklist; the creator does the clicking.

**Blocked by:** None (can start immediately)

**Status:** ready-for-human

- [ ] The Docs, Drive, Gmail and YouTube Data APIs are enabled
- [ ] The app is created in Personal mode, so only the creator's account can sign in and the login doesn't expire after 7 days. This replaces "External, switched to In production" (decided 2026-12-02)
- [ ] A desktop OAuth client is created, and its credentials are stored outside the repo where the agent can read them
- [ ] The agent completes one sign-in, and the login still works more than 7 days later

## Comments

- The setup is walked through by `scripts/setup-google.sh`. The agent's side is `google login` and `google check`, with the login saved under `<data>/secrets/`.
- The sign-in asks for `drive.file`, `drive.readonly` and `gmail.send`. YouTube gets its own sign-in at ticket 15/16, once the channel exists. Google doesn't document whether a Personal-mode app can sign in to a YouTube Brand Account channel. If it can't, put the channel on the creator's own account, or give YouTube a separate project.
