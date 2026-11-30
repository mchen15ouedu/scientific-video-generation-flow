# 07: One-tap voice capture

**What to build:** The creator taps a widget on their Android phone, speaks, and a timestamped Idea appears at the end of the Idea Inbox.

**Blocked by:** 06 (Idea Inbox, Production Docs and email alerts on Google)

**Status:** ready-for-agent

- [ ] A Google Apps Script web app appends a timestamped Idea to the Idea Inbox, and rejects any request without the shared secret
- [ ] A MacroDroid setup, with step-by-step instructions for the creator, captures dictation from a home-screen widget and sends it
- [ ] A dictated "follow-up to P###: …" keeps its tag intact, so ticket 20 can file it
- [ ] Dictating into the doc from the Docs app with the keyboard mic still works as a fallback, and pickup handles both formats
- [ ] The creator confirms from their phone that a dictated Idea lands correctly

## Comments

- The Idea Inbox parser treats everything after a `## Follow-ups` heading as non-Ideas. So ticket 07's "append at end of Inbox" and ticket 20's "Follow-ups section at the bottom" must agree. Either capture inserts above that heading, or the Follow-ups section moves.
