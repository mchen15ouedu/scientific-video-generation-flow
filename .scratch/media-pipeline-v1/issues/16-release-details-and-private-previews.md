# 16: Release details and private previews

**What to build:** For a rendered Production, the agent drafts everything the release needs and uploads the videos to YouTube as private previews the creator can watch on their phone.

**Blocked by:** 06 (Idea Inbox, Production Docs and email alerts on Google), 10 (First Master render), 15 (YouTube channel)

**Status:** ready-for-agent

- [ ] The agent's Google login can manage the channel
- [ ] 3 title options, each built around the Question
- [ ] A description with chapters taken from the Segment timings, the full Source list, and the AI-visuals note whenever AI Shots are used
- [ ] Tags
- [ ] 2 thumbnail options in the brand template: a frame or AI image plus four words or fewer
- [ ] The Master and any Shorts are uploaded as private, with the privacy level always set explicitly
- [ ] All of the above appears in the Production Doc, and the creator gets an email when the previews are ready
- [ ] Re-running replaces the earlier previews rather than adding duplicates

## Comments

- 2026-12-18, spec 57 carved the descriptions and hashtags out of this ticket, at the creator's request that day, and built them: `package copy P###` writes a ready-to-paste description with hashtags for the Master (chapters, every Source with its DOI or link, the music credit, the AI visuals note when AI Shots are used) and for each Short into the doc's `## Release copy`, and into `release-copy.json`. The doc's copy is the one that counts. This ticket keeps the titles, tags, thumbnails and private previews, and uploads that copy as it stands in the doc. The third box's description is spec 57's; it stays open here until this ticket uploads it.
- 2026-12-18, spec 57 now also writes one title per video (its question unless the prose gives one, each under 100 characters) at the top of each video's file, above its description. This ticket's "3 title options" box stays: it can offer other options, each under 100 characters, and uploads each video's file as it stands (`release_copy.read_file`).
