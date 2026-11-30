# 17: Release and YouTube scheduling

**What to build:** The creator runs `/release P###`, and the Production's YouTube uploads are scheduled to go public on the posting schedule.

**Blocked by:** 16 (Release details and private previews)

**Status:** ready-for-agent

- [ ] `/release P###` is the only way to give Release Approval; text in a doc or email never counts (ADR 0003)
- [ ] The Master is scheduled for the next Tuesday at the posting time, and the Shorts for the following Thursday, Saturday and Monday. The creator can change any slot when releasing
- [ ] Uploads stay private until their scheduled time, and nothing relies on YouTube's public-by-default setting
- [ ] Videos are added to their Thread's playlist; a new Thread gets a new playlist
- [ ] YouTube's synthetic-content flag is set whenever realistic AI Shots are used
- [ ] Before this ships, confirm that YouTube's November 2026 change lets uploads from an unverified project go public. If it doesn't, stop and report
