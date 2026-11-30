# 19: Instagram Reels at release

**What to build:** When the creator gives Release Approval, the Production's 3 Shorts go live on Instagram as Reels.

**Blocked by:** 14 (Shorts), 17 (Release and YouTube scheduling), 18 (Instagram Creator account and Meta app)

**Status:** ready-for-agent

- [ ] On `/release`, each Short is published as a Reel straight away. Confirm while building that Instagram's API really can't schedule posts
- [ ] Each video reaches Instagram through a temporary public link, which is removed after publishing
- [ ] Each Reel's Instagram caption carries the Question, a short Source note, and the AI-visuals note where needed
- [ ] The AI label is set wherever the API allows it; where it doesn't, the creator is told to set it by hand
- [ ] A failed Reel is reported to the creator and is never retried in a way that could post it twice
- [ ] Posting stays within Instagram's daily publishing limit
