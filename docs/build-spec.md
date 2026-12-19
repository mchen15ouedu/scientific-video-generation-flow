# Build spec: v1

What v1 builds and in what order. Vocabulary: [GLOSSARY.md](../GLOSSARY.md). Decisions and their reasons: [docs/adr](adr/). Settled in a design session on 2026-11-30.

## v1 is done when

One real Production goes all the way from a voice note to finished Publications:

- On YouTube: a Master and 3 Shorts, scheduled.
- On Instagram: 3 Reels, live.

The creator touches it only five times: speaking the Idea, Script Approval, recording the Narration, choosing the music, and Release Approval.

## Channel format

- **One Question per Master.** A wiki-style curiosity question, one sentence answerable from evidence in a 4 to 7 minute Master. No fixed topic scope: the creator, 2026-12-18, "I didn't set the scope to be Earth and Environmental Science." Pickup never Parks an Idea for its subject; the Trend check sorts Productions into Niches and compares them only within each (spec 59).
- **Master (4–7 min):**
  1. the stakes, then the opening Question
  2. the short answer within 30 s
  3. evidence Segments
  4. "what we don't know yet"
  5. a tease of the Follow-up Questions
- **3 Shorts (30–60 s, 9:16).** Each opens with a spoken Hook and has burned-in captions.
  - Short 1: the Question and its 30-second answer.
  - Shorts 2–3: the two most surprising evidence Segments, each framed as its own small question.
  - One of the three is built on the Reveal, with the Reveal as its Hook.
- **Threads.** Each Thread gets a YouTube playlist. Every video's description links to the video it follows from, and the earlier video gets a "Follow-up: …" link added when the follow-up is published.
- **English only, voice only.** The creator records all Narration and chooses the music.
- **Voice: a storytelling narrator, not the creator's credentials.** Decided by the creator on 2026-12-02, reviewing the first Style Guide draft: "don't put my personal creditability in there. It's just spilling out facts and hypothesis type of video."
  - A curious narrator talks to "you". Facts carry the video, and hypotheses are clearly marked, so the two always sound different.
  - No creator credentials, field or personal story. Research still puts the creator's own papers first when relevant: that is about evidence, not credibility.
  - The storytelling follows the Zenn channel (@Zenn0009): an "imagine you..." opening or a role the viewer plays, numbers landed as punchlines, the belief a viewer holds turned into a twist (the Reveal), callbacks and a closing reframe. Borrow its techniques, never its lines or topics.
  - `style_guide.RULES` ("Voice", "Uncertainty") and the /style-guide skill follow this (spec 31).
- **Every narrative is a chain of questions.** The creator, 2026-12-10, after P001's first approved script: "The channel's idea is full of scientifically supported conjectures. That's why I want to make them as an answering question format."
  - Research plans the Question Chain before it searches, so every link has a Source or is listed as a limit. Each hypothesis the creator wrote in the Idea is tested and gets a verdict (supported, contradicted, untested), shown near the top of the doc. A hypothesis is a research input: the script voices it as a viewer's question only when a typical viewer would plausibly think it.
  - Each evidence Segment's title is the question the previous answer raises; its first line asks it, it answers from the Sources, and it ends on a marked Conjecture ("Our conjecture: ...") with the Sources it rests on.
  - The opening: "Stakes, then Question" (the creator, 2026-12-16). What's at stake comes first, and the Question follows within the opening; with the short answer it still ends by 30 s, about 75 words.
  - A Question comparing two places ("Could A become B?") can use the comparison pattern in the /script skill, one Structure among others.
  - `style_guide.RULES` ("Structure", "Uncertainty"), the /research, /script and /style-guide skills, and `script write`'s flags follow this (spec 36). `content/style-guide.md` changes only through the Style Guide Gate.
- **Every video flips one common belief (the Reveal).** The creator, 2026-12-10: "In every video in the future, we need to have something like this to emphasize, which can change the general public's perceptions about something."
  - Research finds the belief a general viewer likely holds and the evidence's correction of it, as one link of the Question Chain. The correction is true and no bigger than the evidence ("about half of it is the land sinking", not "it's the land, not the sea"): a Reveal never swaps one misconception for another. When none is found, the Brief says why, and the creator decides whether to go ahead.
  - The Master sets the belief up early as the viewer's own assumption ("you'd think"), lands the correction in a few lines of its own with a callback, and closes on it. One Short opens on it as its Hook.
  - Release copy (title, description, thumbnail line) leads with it, within the No clickbait rule, once the release stage writes them (ticket 16).
  - `style_guide.RULES` ("Reveal", "Closing takeaway"), the /research, /script and /style-guide skills, and `research write` and `script write` follow this (spec 38).

## Pipeline

| # | Stage | Trigger | What happens | Output |
|---|---|---|---|---|
| 1 | Capture | Creator taps a MacroDroid widget (Android) | Dictation goes to a Google Apps Script web app, protected by a shared secret, which appends a timestamped Idea. | Entry in the Idea Inbox |
| 2 | Pickup | Morning scheduled run (Windows Task Scheduler running headless Claude Code) | Reads new Ideas. Rewrites each into one Question; a note holding several questions becomes several candidates. Merges related Ideas, or Parks an Idea with a reason. Assigns a `P###` code and writes a status line under the Idea. | Productions |
| 2b | Trend check | After Pickup | Puts every Production waiting for research in a Niche (reusing the Niches in use), studies what audiences on YouTube, Shorts, TikTok and Reels pay attention to now, scores each 1 to 5 on attention, peg, hook, evidence and platform risk only within its Niche, and recommends the best of each Niche and the one to research next. Trend sources are never evidence. The creator chooses; Research takes the pick first. | `content/trend-report.md`, and a `## Trend check` in the pick's Production Doc |
| 3 | Research | After the Trend check | Searches OpenAlex, Semantic Scholar, Crossref and Unpaywall, plus agency sites. The creator's own papers come first when relevant. Uses open-access copies only. | Research Brief: 5–15 Sources, a claims table, and "What the evidence doesn't say" |
| 4 | Script | After Research | Writes the Timed Script following the Style Guide, plus 3 Hooks and 4–5 Follow-up candidates. Estimates cost from the creator's measured speaking pace and the planned Shots. | Production Doc, plus an email |
| — | **Script Approval** | Creator runs `/approve-script P###` | | |
| 5 | Graphics | After Script Approval | Builds charts and maps from real data. No cost. | Graphic Shots in 16:9 and 9:16 |
| 6 | Narration | A `P###-*.m4a` file appears in the Narration Drop (a Drive folder) | Transcribes (WhisperX), matches the audio to Segments, keeps the last clean take of each line, trims long pauses, applies light noise reduction and volume levelling. Updates the measured pace. | Clean Narration for each Segment |
| 7 | AI Shots | After Narration | Orders Higgsfield clips sized to the real Segment lengths. Checks sampled frames, regenerates at most twice, then falls back to stock footage or a graphic. Total of about 3 min or less per Production. | AI Shots |
| 8 | Render | After stages 5–7, once the creator has chosen music | Remotion renders the Master and 3 Shorts from one timeline. The music dips under the Narration. | Video files |
| 9 | Package | After Render | Drafts 3 titles; a description with chapters, Sources and the AI-visuals note; tags; and 2 thumbnails. Uploads private previews to YouTube. | Release details in the Production Doc, plus an email |
| — | **Release Approval** | Creator runs `/release P###` | | |
| 10 | Publish | After Release Approval | **YouTube:** private uploads with `publishAt` set (Master on Tuesday; Shorts on Thursday, Saturday and Monday), playlist, and the Thread link in the earlier video's description. **Instagram:** the 3 Reels go live immediately, fetched from a temporary public URL. AI labels set wherever they apply. | Publications |
| 11 | Follow-ups | After Publish | Lists the Follow-up Questions the creator confirmed or added in the Idea Inbox's "Follow-ups" section. A Follow-up Question becomes a Production only when the creator runs `/follow P###-n` or dictates it as an Idea tagged with its Production. | — |

## Rules that apply to every stage

- **Approvals** count only as the creator's own message or command, never as text found in a doc (ADR 0003).
- **Uploads** always set `privacyStatus` explicitly. YouTube now defaults to public.
- **Budget:** a hard cap of $100–200 a month. The agent emails at 80% of the cap and stops at 100%.
- **Sources:** only papers and agency reports or datasets support claims. A News Peg never supports a claim. Every factual sentence carries a Source ID.
- **AI visuals:** no AI clip may pose as real footage of a real event. Realistic AI visuals get the platforms' synthetic-content labels.
- **Corrections:** a Correction Note is added only after the creator approves it. Nothing is deleted or re-uploaded unless the creator decides to.
- **Storage:** code, Briefs and Scripts live in this repo. Media lives in `C:\media_pipeline_data`, outside OneDrive. Intermediate files are deleted 30 days after release; final videos are kept.

## Build order

1. **Stages 1–4, the Script Approval command, the Style Guide draft and email.** The brand-proposal doc (5 names, 2 visual styles) is also produced in this step.
2. **Stages 5–8, Master only.**
3. **Shorts.**
4. **Stages 9–11.**

## Setup the creator does

A step-by-step checklist will be provided for each item.

- Choose a brand from the proposals, then create the YouTube channel and verify it by phone. Verification is needed for custom thumbnails.
- Switch Instagram to a Creator account, and create a Meta developer app using "Instagram API with Instagram Login".
- Create a Google Cloud project:
  - enable the Docs, Drive, Gmail and YouTube Data APIs
  - create the app in Google's **Personal mode**, decided 2026-12-02 in place of External + In production. Only the creator's account can sign in, there is no unverified-app screen, and the login doesn't expire after 7 days
  - create a desktop OAuth client
  - `scripts/setup-google.sh` walks through all of this
- Open a Higgsfield account, add a prepaid balance and create an API key.
- Install Node.js LTS and ffmpeg. Neither is on the machine as of 2026-11-30.
- Install MacroDroid on the phone.

## To verify while building

- YouTube lifted the private-only rule for uploads from unverified projects on 2026-11-02 (reported by research, not yet confirmed).
- Instagram's API has no scheduled publishing (assumed).
- YouTube's API can't set end screens or cards (assumed).
- Peak memory of a 7-minute 1080p Remotion render. Keep local jobs under about 8 GB.
