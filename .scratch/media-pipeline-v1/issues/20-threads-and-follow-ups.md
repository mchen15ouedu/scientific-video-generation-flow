# 20: Threads and Follow-ups

**What to build:** The Follow-up Questions the creator confirmed become visible and easy to pick up, and each new Production in a Thread is linked to the one it follows from.

**Blocked by:** 17 (Release and YouTube scheduling)

**Status:** ready-for-agent

- [ ] At Script Approval, the Follow-up Questions the creator confirmed or added (and only those) are recorded for the Production
- [ ] After release, they appear in a "Follow-ups" section at the bottom of the Idea Inbox, kept apart from the creator's Ideas
- [ ] `/follow P###-n`, or a dictated "follow-up to P###: …" Idea, starts a Production in the same Thread
- [ ] The new video's description links to the video it follows from
- [ ] When the follow-up is published, the earlier video's description gets a "Follow-up: …" link. That edit is covered by the new video's Release Approval
- [ ] Both videos are in the Thread's playlist
- [ ] Nothing in this flow starts a Production on its own

## Comments

- The Idea Inbox parser treats everything after a `## Follow-ups` heading as non-Ideas. So ticket 07's "append at end of Inbox" and ticket 20's "Follow-ups section at the bottom" must agree. Either capture inserts above that heading, or the Follow-ups section moves.
