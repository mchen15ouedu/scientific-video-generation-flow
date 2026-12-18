# 57: Descriptions and hashtags for the Master and each Short

**What to build:** After Render, the pipeline writes a ready-to-paste description with hashtags for the Master and for each Short, into the Production Doc. The Master's description carries the full reference information. Each Short's description, and its links, have one goal: send the viewer to the Master.

**Blocked by:** None (can start immediately). It is the description and hashtag part of ticket 16, built now because the creator asked for it on 2026-12-18 and may post P001 by hand before tickets 15–17 exist. Ticket 16 keeps titles, tags, thumbnails and the private previews, and later uploads this copy as it stands in the doc.

**Status:** done 2026-12-18

The creator's words (2026-12-18): "generate the description and hashtags for the long and short videos. For the master video, the description must include the reference information. For the short videos, the description's and links goal is to drive viewers to go the Master video."

- [x] **One step, the same shape as the other stages.** A new skill and CLI step (name it by the build spec's stage table: row 9 "Package", for example `package copy P###`; GLOSSARY gets the terms it needs). Claude writes only the prose (each lead and the hashtags) as JSON. The CLI checks it, builds everything that can be built from records, and writes it. It follows README rules 1–7: one skill with a narrow `allowed-tools`, JSON on stdout, refusals end with "Nothing written.", the registry first, then `files.write_text_atomic`. It needs a rendered Master and Shorts and refuses before Render, naming `render master` / `render shorts`.
- [x] **The Master's description**, in this order:
  1. **The lead**, by Claude: 1–2 sentences, at most 200 characters so it shows above "...more". It leads with the Reveal (spec 38: read `research_brief.reveal` and the Reveal line) and asks or answers the Question, within the No clickbait rule. No personal credibility (the Style Guide's Voice). Words from GLOSSARY.
  2. **Chapters**, built from the rendered Master's timeline (the same times as the doc's `### Chapters`). YouTube's rules are checked: the first is 0:00, there are at least 3, and each lasts at least 10 s. A failure is a flag, never a silent drop.
  3. **Sources**, every Source in the Research Brief, numbered as on the Sources card (spec 40), each with its full `citation` and its DOI as `https://doi.org/...` or else its `link`. This closes spec 40's open box.
  4. **Music credit**, the line from `music_license.description_credit` for the Production's `music.json`, below the Sources. This closes spec 45's open box. Missing license record: refuse, as `render music` does.
  5. **AI visuals note**, only when AI Shots are used (ticket 13), in the build spec's words.
  6. **Hashtags**, by Claude, last (see below).
- [x] **Each Short's description**, in this order:
  1. **The lead**, by Claude: one line from the Short's own Hook and question, within the No clickbait rule.
  2. **The way to the Master**: "Full answer: <the Master's title> ▶ <Master URL>". Until ticket 16 gives titles, the Master's title is the Production's Question. The URL is filled with `--master-url <https://youtu.be/...>` once the creator (or ticket 16) has uploaded the Master; until then the line shows a marked placeholder, and the step reports that the URL is missing.
  3. **Its Sources**, one line: "Sources: S1, S5, ... with links in the full video's description" (the same IDs as the Short's own Sources card).
  4. **Music credit**, the same line as the Master's. CC BY needs it wherever the track plays, and the Shorts use it too.
  5. **Hashtags**, by Claude.
- [x] **Links in a Short can't be clicked, so the doc says what does work.** Since 2023 YouTube doesn't make links in a Short's description or comments clickable. What sends a viewer from a Short to a long video is the Short's **related video** link, set in YouTube Studio after upload ([YouTube Help: Add a related video to your YouTube Shorts](https://support.google.com/youtube/answer/14075157)). Third parties say the Data API can't set it. So each Short's block in the doc ends with a checklist line: "After upload: set this Short's related video to the Master in YouTube Studio." Ticket 17 re-checks whether the API can set it before publishing. The URL in the description stays, because it can be copied and works in Instagram's caption too.
- [x] **Hashtags** (YouTube Help: [Use hashtags for YouTube videos](https://support.google.com/youtube/answer/6390658)):
  - 3 to 5 per description, written at the end. YouTube shows up to 3 above the title, and ignores every hashtag on a video with more than 60.
  - Each is one word or CamelCase words, letters and digits only, about the video's own topic. No misleading or unrelated tags, no clickbait words.
  - A Short's set fits Instagram too: at most 5 (Instagram began capping posts and Reels at 5 in December 2025), and a caption of at most 2,200 characters. Ticket 19 can then reuse the Short's description as the Reel caption.
- [x] **YouTube's limits are checked before writing.** A description is at most 5,000 bytes and holds no `<` or `>` (the Data API refuses them). Over the limit, the step refuses and says which part is long. It never drops a Source to fit.
- [x] **One copy, in the Production Doc.** A `## Release copy` section with one fenced block per video (Master, Short 1–3) to copy from, each followed by its checklist line. The record goes in `content/productions/P###/release-copy.json` for ticket 16 to upload. The doc's text is the copy that counts (spec 47's rule): running the step again stops and shows the differences when the creator edited a block (`copies.py`), never overwriting them. No other files.
- [x] **Release Approval covers it.** The doc's section says the copy is checked at Release Approval (GLOSSARY: titles, descriptions, thumbnails and schedule).
- [x] **Tests:**
  - a Master description has the lead, chapters, every Source with a DOI or link, the music credit and 3–5 hashtags, in that order
  - each Short's description points to the Master, lists the Short's own Source IDs and carries the music credit
  - without `--master-url` the placeholder is marked and reported, and with it the URL is filled in
  - a lead over 200 characters, more than 5 or fewer than 3 hashtags, a hashtag with a space or symbol, `<` or `>`, a clickbait word, and a description over 5,000 bytes are each refused with a reason
  - a chapter shorter than 10 s is flagged
  - running again over the creator's edit in the doc stops and shows the change
  - the step refuses before Render
- [x] **Real run on P001.** Draft P001's copy and report it for the creator. Not done here: it is run on the real records after the merge (see the comment of 2026-12-18, built). A draft of the prose is ready, and the step was tried on a copy of P001's records. P001 has 15 Sources, Floating Cities, no AI Shots, and 3 Shorts.

## Comments

- 2026-12-18, logged from the creator's request. Checked that day:
  - **Related video:** YouTube Help documents the Shorts related video link, set after upload in Studio. Opus.pro and Post Bridge say the public API can't set it. That is not confirmed in Google's API reference, so ticket 17 checks again.
  - **Hashtags:** the 3 above the title and the 60 cap come from YouTube Help 6390658.
  - **Instagram:** the 5-hashtag cap is widely reported (Business Today, Later, Social Media Today, December 2025). Meta's developer docs still said 30, so 5 is the safe ceiling.
- 2026-12-18, built.
  - **How it works:** a new Package stage step, `release_copy.py`, with the /package skill (`.claude/skills/package/SKILL.md`; `allowed-tools`: `package *`, `status*`, Read).
    - `package plan P###` prints what the prose is written from: the Question (the Master's title until ticket 16), the Reveal (`research_brief.reveal`) and the Timed Script's lines marked `reveal`, each Short's Hook, question and Sources, the chapters and their flags, `bytes_left` for the lead and hashtags, and the limits.
    - `package copy P### <prose.json|-> [--master-url https://youtu.be/<id>]` checks the prose (`release_copy.prose_problems`), builds each description from master.json, shorts.json, research-brief.json and music.json, checks the limits, and writes. Without prose it reuses the prose in release-copy.json, so the Master's URL can be added alone. A URL given once is kept on later runs.
    - The Master's description: lead, `Chapters` (master.json's chapters at `mmss` times, as the doc's `### Chapters`), `Sources` (numbered as on the card, full citation, `https://doi.org/<doi>` else `link`), `Music: <credit>`, the AI visuals note, hashtags.
    - Each Short's: lead, `Full answer: <Question> ▶ <URL or [MASTER URL MISSING]>`, `Sources: S1, S4 with links in the full video's description` (the IDs on its own Sources card in shorts.json), `Music: <credit>` (of the track the Shorts used), hashtags. Each Short's block ends with "- [ ] After upload: set this Short's related video to the Master in YouTube Studio."; the Master's with "- [ ] After upload: run `package copy P### --master-url ...`" (ticked once the URL is in).
    - Refusals, before anything is written: before Render (naming `render master P###` and/or `render shorts P###`), a render stale since a reopen, a track with no license record (naming `render music`), a `--master-url` that isn't a YouTube video link, and any prose or limit problem. Each refusal ends "Nothing written.". Chapter rules are flags for Release Approval: the chapters stay.
    - Checks: a lead 200 characters at most, on one line, with no `#`; the Master's 1 or 2 sentences; 3 to 5 hashtags, letters and digits only, with at least one letter, none twice; `CLICKBAIT` words (the Style Guide's "shocking", "terrifying", "baffled", and hype of that kind) as whole words in a lead or a hashtag's CamelCase words; no `<` or `>` in any part; 5,000 bytes per description, the refusal naming the longest part with each part's bytes; 2,200 characters per Short (an Instagram caption).
    - The doc: `## Release copy` after `## Shorts`: a note (paste each block; the doc's copy counts and ticket 16 uploads it; a rerun stops rather than overwrite edits; checked at Release Approval with titles, thumbnails and schedule), `**Missing.**` while the URL is missing, `**For Release Approval.**` flags, then one fenced `text` block per video with its checklist line. The body's hash goes in copies.json as `copies.RELEASE`; `release_copy._keep` uses `copies.changes` and lists each line typed or removed under its video's heading. Deleting the whole section drops the changes.
    - The music credit is read per render with `music_license.track_license` rather than `description_credit`, which can't tell "no license record" (refused) from "no credit needed" (no line).
  - **The record:** `content/productions/P###/release-copy.json` (`paths.release_copy`; schema 1): `code`, `written`, `title`, `master_url`, `prose`, `videos[]` (`id`, `file`, `description`, `bytes`, `hashtags`, `sources`, a Short's `checklist`), `flags`, `missing`. Registry: `release_copy` `{"at", "videos", "master_url", "flagged"}` (`Registry.record_release_copy`; `Production.release_copy`; `status` shows it).
  - **Docs:** README (module list, paths, registry, doc format, the music license bullet, a new "Release copy" section), GLOSSARY (new term **Release copy**), docstrings of `copies` and `music_license`.
  - **Tests:** `tests/test_release_copy.py` (new; the real render pipeline with Remotion and ffmpeg faked):
    - the Master's description has the lead, chapters, every Source with its DOI link or link, the music credit and the hashtags, in that order
    - each Short's points to the Master, lists its own Sources card's IDs and carries the music credit
    - without `--master-url` the placeholder is marked and reported; with it the URL is filled in, the prose reused, the registry and `status` updated; a link that isn't YouTube's is refused
    - refused with a reason, nothing written: a lead over 200 characters (Master and Short), 6 and 2 hashtags, a hashtag with a space and one with a symbol, `<` and `>`, a clickbait word in a lead and in a hashtag; a Master past 5,000 bytes naming the Sources as its longest part; a Short past 2,200 characters
    - a chapter under 10 s is flagged and kept
    - a rerun over the creator's edit stops and shows it, the doc untouched; with the section deleted it writes again
    - refused before Render, naming the renders to run; a track with no license record refused
    - the AI visuals note only when master.json lists `ai_shots`; `package plan`; the skill's rules
    - `tests/test_skills.py`: `package` is a stage skill Claude may run (its `package *` pattern matches no Gate command)
    - the fast suite: 954 passed, 19 slow deselected (23 of them in `tests/test_release_copy.py`)
  - **Tried on a copy of P001's records** (registry and `content/productions/P001/` copied to the scratchpad; nothing written under `content/`): `package plan` and `package copy` exit 0. Chapters: 10, no flags (the shortest, "The short answer", 0:20 to 0:31, is 11 s). The Master's description is 4,085 bytes with all 15 Sources and the Floating Cities credit; each Short's is about 500 bytes. `--master-url` filled the 3 Shorts.
  - **For the creator:**
    - P001's Research Brief is from before the Reveal (spec 38), so `reveal` and `reveal_lines` are empty. The draft leads with Short 3's Hook instead ("about half of it is the land sinking").
    - The Shorts' Source line says "S1, S4" as the spec asks, while the Sources cards and the Master's description number them "1.", "4.".
    - "full video" in "with links in the full video's description" is viewer-facing, as spec 40's "Sources: see the full video" (GLOSSARY lists it under the Master's words to avoid).
  - **Not done:**
    - The real run on P001 (the last box): run `package copy P001` with the draft prose after the merge.
    - The AI visuals note reads master.json's `ai_shots`, which nothing writes yet: ticket 13 must record the AI Shots a Master shows there. A Short's description has no AI note (the spec's list has none); ticket 13 or 19 adds it when a Short shows an AI Shot.
    - Titles, tags, thumbnails, private previews and the upload stay with ticket 16, which uploads the doc's blocks as they stand.
- 2026-12-18, after the merge: a Short's Sources line now numbers its Sources as the Sources card and the Master's description do ("Sources 1, 4, with links in the full video's description"), not "S1, S4", so a viewer can match them. The record keeps the IDs.
- 2026-12-18, real run on P001: `package copy P001` wrote the `## Release copy` section and `release-copy.json`. The Master's description is 4,085 bytes with 10 chapters, all 15 Sources with links, the Floating Cities credit and 5 hashtags. The Shorts' descriptions run 487-497 characters with 3 hashtags each. Short 2's lead keeps the Hook's "44,000 swimming pools" (the draft had added "Olympic"). The Master's URL waits for the upload. P001's Research Brief predates the Reveal (spec 38), so the Master's lead was written from Short 3's Hook.
- 2026-12-18, the creator: "the video descriptions should be located at the different file, so that's easier for user to copy and paste to youtube and other media platform." Changed: each video's description, hashtags included, is now its own plain-text file beside the doc (`descriptions/master.txt`, `short1.txt`, `short2.txt`, `short3.txt`), holding exactly what to paste. The files are the one copy of the words (spec 47) and are hashed per file (`copies.description`); writing again over a file the creator edited stops and lists the changes by file, and a deleted file is written again. The doc's `## Release copy` no longer holds the text: it lists each file (linked), its length, its hashtags and its checklist line, and a box ticked there stays ticked. Ticket 16 uploads the files. P001 rewritten: content/productions/P001/descriptions/.
