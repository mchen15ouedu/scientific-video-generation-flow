# 57: Descriptions and hashtags for the Master and each Short

**What to build:** After Render, the pipeline writes a ready-to-paste description with hashtags for the Master and for each Short, into the Production Doc. The Master's description carries the full reference information. Each Short's description, and its links, have one goal: send the viewer to the Master.

**Blocked by:** None (can start immediately). It is the description and hashtag part of ticket 16, built now because the creator asked for it on 2026-12-18 and may post P001 by hand before tickets 15–17 exist. Ticket 16 keeps titles, tags, thumbnails and the private previews, and later uploads this copy as it stands in the doc.

**Status:** ready-for-agent

The creator's words (2026-12-18): "generate the description and hashtags for the long and short videos. For the master video, the description must include the reference information. For the short videos, the description's and links goal is to drive viewers to go the Master video."

- [ ] **One step, the same shape as the other stages.** A new skill and CLI step (name it by the build spec's stage table: row 9 "Package", for example `package copy P###`; GLOSSARY gets the terms it needs). Claude writes only the prose (each lead and the hashtags) as JSON. The CLI checks it, builds everything that can be built from records, and writes it. It follows README rules 1–7: one skill with a narrow `allowed-tools`, JSON on stdout, refusals end with "Nothing written.", the registry first, then `files.write_text_atomic`. It needs a rendered Master and Shorts and refuses before Render, naming `render master` / `render shorts`.
- [ ] **The Master's description**, in this order:
  1. **The lead**, by Claude: 1–2 sentences, at most 200 characters so it shows above "...more". It leads with the Reveal (spec 38: read `research_brief.reveal` and the Reveal line) and asks or answers the Question, within the No clickbait rule. No personal credibility (the Style Guide's Voice). Words from GLOSSARY.
  2. **Chapters**, built from the rendered Master's timeline (the same times as the doc's `### Chapters`). YouTube's rules are checked: the first is 0:00, there are at least 3, and each lasts at least 10 s. A failure is a flag, never a silent drop.
  3. **Sources**, every Source in the Research Brief, numbered as on the Sources card (spec 40), each with its full `citation` and its DOI as `https://doi.org/...` or else its `link`. This closes spec 40's open box.
  4. **Music credit**, the line from `music_license.description_credit` for the Production's `music.json`, below the Sources. This closes spec 45's open box. Missing license record: refuse, as `render music` does.
  5. **AI visuals note**, only when AI Shots are used (ticket 13), in the build spec's words.
  6. **Hashtags**, by Claude, last (see below).
- [ ] **Each Short's description**, in this order:
  1. **The lead**, by Claude: one line from the Short's own Hook and question, within the No clickbait rule.
  2. **The way to the Master**: "Full answer: <the Master's title> ▶ <Master URL>". Until ticket 16 gives titles, the Master's title is the Production's Question. The URL is filled with `--master-url <https://youtu.be/...>` once the creator (or ticket 16) has uploaded the Master; until then the line shows a marked placeholder, and the step reports that the URL is missing.
  3. **Its Sources**, one line: "Sources: S1, S5, ... with links in the full video's description" (the same IDs as the Short's own Sources card).
  4. **Music credit**, the same line as the Master's. CC BY needs it wherever the track plays, and the Shorts use it too.
  5. **Hashtags**, by Claude.
- [ ] **Links in a Short can't be clicked, so the doc says what does work.** Since 2023 YouTube doesn't make links in a Short's description or comments clickable. What sends a viewer from a Short to a long video is the Short's **related video** link, set in YouTube Studio after upload ([YouTube Help: Add a related video to your YouTube Shorts](https://support.google.com/youtube/answer/14075157)). Third parties say the Data API can't set it. So each Short's block in the doc ends with a checklist line: "After upload: set this Short's related video to the Master in YouTube Studio." Ticket 17 re-checks whether the API can set it before publishing. The URL in the description stays, because it can be copied and works in Instagram's caption too.
- [ ] **Hashtags** (YouTube Help: [Use hashtags for YouTube videos](https://support.google.com/youtube/answer/6390658)):
  - 3 to 5 per description, written at the end. YouTube shows up to 3 above the title, and ignores every hashtag on a video with more than 60.
  - Each is one word or CamelCase words, letters and digits only, about the video's own topic. No misleading or unrelated tags, no clickbait words.
  - A Short's set fits Instagram too: at most 5 (Instagram began capping posts and Reels at 5 in December 2025), and a caption of at most 2,200 characters. Ticket 19 can then reuse the Short's description as the Reel caption.
- [ ] **YouTube's limits are checked before writing.** A description is at most 5,000 bytes and holds no `<` or `>` (the Data API refuses them). Over the limit, the step refuses and says which part is long. It never drops a Source to fit.
- [ ] **One copy, in the Production Doc.** A `## Release copy` section with one fenced block per video (Master, Short 1–3) to copy from, each followed by its checklist line. The record goes in `content/productions/P###/release-copy.json` for ticket 16 to upload. The doc's text is the copy that counts (spec 47's rule): running the step again stops and shows the differences when the creator edited a block (`copies.py`), never overwriting them. No other files.
- [ ] **Release Approval covers it.** The doc's section says the copy is checked at Release Approval (GLOSSARY: titles, descriptions, thumbnails and schedule).
- [ ] **Tests:**
  - a Master description has the lead, chapters, every Source with a DOI or link, the music credit and 3–5 hashtags, in that order
  - each Short's description points to the Master, lists the Short's own Source IDs and carries the music credit
  - without `--master-url` the placeholder is marked and reported, and with it the URL is filled in
  - a lead over 200 characters, more than 5 or fewer than 3 hashtags, a hashtag with a space or symbol, `<` or `>`, a clickbait word, and a description over 5,000 bytes are each refused with a reason
  - a chapter shorter than 10 s is flagged
  - running again over the creator's edit in the doc stops and shows the change
  - the step refuses before Render
- [ ] **Real run on P001.** Draft P001's copy and report it for the creator. P001 has 15 Sources, Floating Cities, no AI Shots, and 3 Shorts.

## Comments

- 2026-12-18, logged from the creator's request. Checked that day:
  - **Related video:** YouTube Help documents the Shorts related video link, set after upload in Studio. Opus.pro and Post Bridge say the public API can't set it. That is not confirmed in Google's API reference, so ticket 17 checks again.
  - **Hashtags:** the 3 above the title and the 60 cap come from YouTube Help 6390658.
  - **Instagram:** the 5-hashtag cap is widely reported (Business Today, Later, Social Media Today, December 2025). Meta's developer docs still said 30, so 5 is the safe ceiling.
