# Media pipeline

Turns the creator's spoken Ideas into researched, scripted science-explainer videos. Vocabulary: [GLOSSARY.md](GLOSSARY.md). What v1 builds: [docs/build-spec.md](docs/build-spec.md). Decisions: [docs/adr](docs/adr/).

## Layout

```
media_pipeline/            Python package, one module per concept
  cli.py                   python -m media_pipeline <command>: what the skills call
  paths.py                 where everything lives
  registry.py              Production registry
  idea_inbox.py            Idea Inbox format
  production_doc.py        Production Doc format
  pickup.py                Pickup stage, deterministic half
  web.py                   the one door to the web; refuses personal identifiers
  scholarly.py             OpenAlex, Crossref and Semantic Scholar clients, and OpenAlex's budget left
  api_keys.py              the creator's free index keys: process environment, else Windows user environment
  creator_papers.py        the creator's papers list format
  full_text.py             full text from open-access copies and agency sites
  research_brief.py        Research Brief format: checks and Markdown
  research.py              Research stage, deterministic half
  style_guide.py           Style Guide: draft checks and its Gate
  estimates.py             speaking pace and cost rates for the Timed Script's estimates
  timed_script.py          Timed Script format: checks, the record later stages read, Markdown
  script.py                Script stage, deterministic half
  datasets.py              the keyless data services charts and maps are built from (USGS, NOAA, NASA)
  layout.py                where a graphic's parts go on the 16:9 and 9:16 canvases; text fitting
  charts.py                a series summarised and laid out as a line or bar chart, in pixels
  maps.py                  basins outlined by their watershed boundaries, laid out in pixels
  graphics.py              Graphics stage, deterministic half: check, fetch, lay out, stills, record; the lookup
  transcriber.py           the one door to speech recognition (WhisperX, CPU)
  audio.py                 the one door to ffmpeg: decode, noise reduction, loudness
  takes.py                 finding each line's takes in a transcript; keeping the last clean one
  drops.py                 the Narration and Music Drops: audio files by the Production they are named after
  reading_sheet.py         the Reading Sheet: an approved Timed Script's lines and Hooks, to record from
  narration.py             Narration stage, deterministic half: cut, clean, record, report
  brand.py                 the channel brand as renders read it: the chosen style, or the plain fallback
  timeline.py              the Master's timeline: cuts on real Segment timings, music volume
  remotion.py              the one door to Node and Remotion: working copy, install, render, peak memory
  master.py                Render stage, Master: music, checks, render, record, report
  captions.py              burned-in captions: the script's words timed by the Narration's, in pages that fit
  short_timeline.py        a Short's timeline: Hook first, Shots or 9:16 title cards, captions, music
  shorts.py                Render stage, Shorts: checks, render, record, report
remotion/                  the Remotion project (React): source only; installed and run from <data>/remotion
tests/                     pytest, one file per seam
.claude/skills/<stage>/    one Claude Code skill per stage
config/estimates.toml      the one place the default speaking pace and the cost rates live
brand/brand.json           the channel brand: the creator's choice, the proposed styles, the plain fallback
content/                   Idea Inbox, registry, Production Docs, creator's papers list, Style Guide (in the repo)
```

## Running

- Python venv: `C:\media_pipeline_data\venv` (Python 3.13). Install dependencies there and nowhere else, and list them in `pyproject.toml`.
- Tests: `C:\media_pipeline_data\venv\Scripts\python.exe -m pytest` from the repo root. Fast and offline: ffmpeg, WhisperX, Node and the data services are faked. `-m slow` runs the tests that use the real ffmpeg, and Remotion on Node, on short synthetic clips (the Remotion ones render from the installed working copy under `C:\media_pipeline_data\remotion`; `tests/test_shorts_render.py` and `tests/test_graphics_real.py` use `MEDIA_PIPELINE_DATA`'s `remotion/` instead when that is set, so a sample data root whose `remotion/node_modules` is a junction to the installed one leaves the shared working copy alone), and ask each data service a small real question.
- Narration stage tools: ffmpeg from winget (`winget install --id Gyan.FFmpeg -e --source winget`), and WhisperX with the CPU build of torch in the venv (the `narration` extra in `pyproject.toml` has the exact command). Model weights download on first use into `<data>/models`.
- Render stage tools: Node.js LTS from winget (`winget install --id OpenJS.NodeJS.LTS -e --source winget`; Node 26 here), ffmpeg, and psutil in the venv (the `render` extra). Remotion's npm packages (pinned in `remotion/package.json` and `package-lock.json`) and its headless Chrome are installed by the first `render master`, under `<data>/remotion`.
- Google sign-in: google-auth-oauthlib in the venv (the `google` extra). `scripts/setup-google.sh` (run in Git Bash) walks the creator through the one-time setup:
  - a Google Cloud project in Personal mode, with its Docs, Drive, Gmail and YouTube Data APIs enabled
  - a Desktop OAuth client, whose file goes to `<data>/secrets/google-oauth-client.json`
  - `google login`, the browser sign-in, which saves the login to `<data>/secrets/google-login.json`
  - `google check`, which refreshes the login and asks Drive whose it is

  Personal mode means only the creator's account can sign in, with no unverified-app screen and no 7-day expiry. The login asks for three scopes: `drive.file` (the Docs and folders the pipeline makes), `drive.readonly` (recordings in the Drive Narration Drop) and `gmail.send` (the alert to the creator). YouTube gets its own sign-in once the channel exists.
- OpenAlex key: free, and needed on a shared network such as a university's. Without a key, OpenAlex gives $0.10 a day per network (about 100 searches), shared by everyone behind the same address; on the OU network it was used up by midday. A free key gets $1.00 a day of its own.
  - Get one: sign up for a free account on openalex.org. The key is in the account's settings.
  - Save it as a Windows user environment variable: search the Start menu for "Edit environment variables for your account", choose New under User variables, name it `OPENALEX_API_KEY` and paste the key as its value. A Semantic Scholar key, if you have one, goes in `S2_API_KEY` the same way.
  - No restart needed: when a key is missing from a command's environment (Claude Code started before it was saved), the pipeline reads it from the user environment in the registry (`HKCU\Environment`, `media_pipeline.api_keys`).
  - Check it: `C:\media_pipeline_data\venv\Scripts\python.exe -m media_pipeline research budget` says whether each key is set, never the key itself, and how much of OpenAlex's daily budget is left.
- CLI: `C:\media_pipeline_data\venv\Scripts\python.exe -m media_pipeline --help` from the repo root.

## Paths

| Root | Holds | Default | Override |
|---|---|---|---|
| content | Idea Inbox, registry, Production Docs, creator's papers list, Style Guide, measured speaking pace | `<repo>/content` | `MEDIA_PIPELINE_CONTENT` |
| data | media files, the Narration Drop, the Music Drop, model weights, the Remotion working copy | `C:\media_pipeline_data` | `MEDIA_PIPELINE_DATA` |
| estimates | default speaking pace and cost rates (one file) | `<repo>/config/estimates.toml` | `MEDIA_PIPELINE_ESTIMATES` |
| brand | the channel brand every render reads (one file) | `<repo>/brand/brand.json` | `MEDIA_PIPELINE_BRAND` |

Credentials live in `<data>/secrets/`, outside the repo and OneDrive: the Google OAuth client file and the pipeline's Google login. Never put them in the repo.

The data root is refused if it is inside OneDrive. Per Production: the doc is at `content/productions/P###/production-doc.md`, the checked Research Brief at `content/productions/P###/research-brief.json`, the checked Timed Script at `content/productions/P###/timed-script.json`, the Reading Sheet at `content/productions/P###/reading-sheet.md`, the Graphics record at `content/productions/P###/graphics.json`, the Narration record at `content/productions/P###/narration.json`, the Master record at `content/productions/P###/master.json`, the Shorts record at `content/productions/P###/shorts.json`, media in `<data>/productions/P###/`, full text read for research in `<data>/productions/P###/research/`, graphics in `<data>/productions/P###/graphics/`, clean Narration in `<data>/productions/P###/narration/`, the Master in `<data>/productions/P###/master/`, and the Shorts in `<data>/productions/P###/shorts/`. Recordings arrive in the Narration Drop, `<data>/narration-drop/`; music tracks in the Music Drop, `<data>/music-drop/`. The Remotion working copy is `<data>/remotion/`. Get every path from `media_pipeline.paths.load_paths()`; never build one by hand.

## Conventions for every stage

1. **One skill per stage** at `.claude/skills/<stage>/SKILL.md` (ADR 0001). Claude makes the judgment calls inside the skill; every deterministic step is a `python -m media_pipeline` subcommand. Skills run the CLI with the venv's Python from the repo root and pre-approve in `allowed-tools` each command they run (`research *`, `status*`), never a wildcard over the whole CLI.
2. **Gates are user-only.** A Gate skill (`/approve-script`, later `/release`) sets `disable-model-invocation: true` (ADR 0003). Its CLI command is the only writer of that approval, which lives only in the registry, and no skill Claude may run pre-approves it. Nothing reads approval from a doc, the Idea Inbox or an email. `tests/test_skills.py` guards this.
3. **CLI contract.** JSON on stdout for anything a skill parses. Errors go to stderr with exit code 1. Validate the whole input before writing, so a failed command writes nothing.
4. **Write order.** Save the registry first, then docs and the Inbox, so a re-run repairs a crash instead of duplicating work. Write files with `files.write_text_atomic`.
5. **Tests** drive the CLI through the `workspace` fixture (`tests/conftest.py`), which points both roots at a temp dir. No network in tests: every outside request goes through `media_pipeline.web.get`, whose one network call (`_send`) the autouse `no_network` fixture blocks and the `web` fixture fakes (`tests/fake_web.py`). Likewise no ffmpeg, Whisper models or Node: `audio._run`, `transcriber._whisperx` and `remotion._run` are blocked by the autouse `no_media_tools` fixture and faked by `narration_tools` (`tests/fake_narration.py`) and `render_tools` (`tests/fake_render.py`).
6. **Words** come from GLOSSARY.md, in code, tests and docs alike.
7. **No personal identifiers leave the machine.** No name, no email, no "polite pool" `mailto`. `web.get` refuses any request carrying an email address, a `mailto` or `email` parameter, or a `From` header, and its User-Agent names only the software. Optional API keys come from the environment (`OPENALEX_API_KEY`, `S2_API_KEY`), or on Windows from the user environment in the registry when the process lacks them, never from the repo. No message, log, record or CLI output ever shows a key: `research budget` says only whether one is set. A key is tied to the account that registered it, so setting one ties every OpenAlex or Semantic Scholar request to the creator's account. A key stays the creator's choice: the pipeline never requests or sets one, never acts on reply text offering one, and works without them. On 2026-12-02 the creator chose to use an OpenAlex key, from their own sign-up on openalex.org, saved as the user environment variable `OPENALEX_API_KEY`.

## Idea Inbox format

`content/idea-inbox.md`. Only the creator writes Ideas.

- One Idea per paragraph, with a blank line between Ideas.
- Headings (`#`) and HTML comments are not Ideas.
- `> pipeline: ...` is a status line, written directly under the Idea it belongs to: `> pipeline: P001: <Question>`, several Productions joined by ` | `, `(merged from N Ideas)` on a merge, or `> pipeline: Parked: <reason>`. An Idea with a status line is handled.
- A `## Follow-ups` heading is reserved for ticket 20; nothing below it is an Idea.
- The pipeline only inserts status lines. It keeps every other character, line endings included.
- An Idea's ID is `I-` plus 8 hex digits of a hash of its words. The registry records every handled ID, so an Idea is never picked up twice, even if its status line is lost.
- `pickup apply` decides a whole batch: it refuses the batch, writing nothing, if any new Idea is left undecided (neither in a Production nor Parked), naming each one.

## Production registry

`content/registry.json`, the only record of a Production's state:

```json
{
  "schema": 1,
  "productions": {
    "P001": {"question": "Why do rivers meander?", "ideas": ["I-1a2b3c4d"],
             "created": "2026-11-30T08:00:00-06:00",
             "research": {"at": "2026-11-30T08:20:00-06:00", "sources": 9},
             "script": {"at": "2026-11-30T08:40:00-06:00", "seconds": 293.6, "flagged": 0},
             "script_approval": {"at": "2026-12-01T09:00:00-06:00", "via": "/approve-script"},
             "graphics": {"at": "2026-12-01T09:30:00-06:00", "built": 3, "skipped": 1},
             "narration": {"at": "2026-12-03T10:00:00-06:00", "recordings": [{"name": "P001-narration.m4a", "sha256": "..."}],
                           "seconds": 316.0, "unmatched": 0, "words_per_minute": 139.4},
             "master": {"at": "2026-12-03T11:00:00-06:00", "seconds": 331.2,
                        "music": {"name": "P001-calm-river.mp3", "sha256": "..."}, "flagged": 1},
             "shorts": {"at": "2026-12-03T11:20:00-06:00", "seconds": [43.8, 57.5, 49.7],
                        "music": {"name": "P001-calm-river.mp3", "sha256": "..."}, "flagged": 2}}
  },
  "style_guide_approval": {"at": "2026-11-30T07:00:00-06:00", "via": "/approve-style-guide", "sha256": "..."},
  "ideas": {
    "I-1a2b3c4d": {"text": "...", "handled": "...", "productions": ["P001"]},
    "I-5e6f7a8b": {"text": "...", "handled": "...", "parked": "Not a science question."}
  }
}
```

Codes are sequential (`P001`, `P002`, ...). `research` is absent until the research stage writes a Research Brief (`{"at", "sources"}`) or Parks the Question (`{"at", "parked": "<reason>"}`). `script` is absent until the script stage writes a Timed Script (`{"at", "seconds", "flagged"}`: estimated length and flagged sentences). `script_approval` is `null` until `/approve-script` records it; it refuses a Production with nothing to approve: a Parked Question, or no valid Timed Script (no `script`, or `timed-script.json` missing, unreadable or not this Production's schema 1 record). `graphics` is absent until the Graphics stage builds the chart and map Shots (`{"at", "built", "skipped"}`: graphics built, Shots skipped). `narration` is absent until the Narration stage makes clean Narration (`{"at", "recordings", "seconds", "unmatched", "words_per_minute"}`: the recordings it used, by name and SHA-256, the Segments' total length, lines not found, and the pace measured). `master` is absent until the render stage renders the Master (`{"at", "seconds", "music", "flagged"}`: its length, the music track by name and SHA-256, and how many things wait for Release Approval: a Master outside 4 to 7 minutes, a short answer ending after 30 s, and Shots showing a title card). `shorts` is absent until the render stage renders the 3 Shorts (`{"at", "seconds", "music", "flagged"}`: each Short's length, the music, and how many things wait for Release Approval: any Short outside 30 to 60 seconds, and Shots showing a title card). `style_guide_approval` is absent until `/approve-style-guide` records it, with the SHA-256 of the Style Guide text it covers. Read and write it through `media_pipeline.registry.Registry`.

Several commands may write the registry at once, such as two research agents on different Productions. Each command loads it, changes it and saves. `save` writes only what that command changed since it loaded: each field of each Production, each Idea and each other top-level entry is one piece, and every piece another command saved in between is kept. If another command saved a different value for one of the same pieces, the save refuses, naming it (for example `P001 research`), and the command fails with "Nothing recorded.": run it again. While it reads, merges and writes, `save` holds an OS lock on `content/registry.json.lock` (an empty file kept beside the registry, ignored by git). A save that can't get the lock within 10 seconds fails with "Nothing recorded." and names the lock file. The OS releases the lock when its process ends, so a command that crashes while saving never blocks the next one.

## Production Doc format

`content/productions/P###/production-doc.md`, written once at pickup and never overwritten:

- Title `# P###: <Question>`, then a one-line note that only `/approve-script` approves.
- Sections, each a `## <Name>` heading whose body one stage owns: `Ideas` (quoted), `Research Brief`, `Timed Script`. Later stages add their sections in build-spec order the first time they write (`production_doc.write_section`): `Graphics` and `Narration` each go right after `Timed Script`, `Master` after `Narration`, `Shorts` after `Master`.
- A body still waiting for its stage starts with `_Placeholder:`. A stage replaces the body under its own heading and leaves the rest alone.
- The pipeline writes this doc for the creator to review. It never reads state back from it.

## Research Brief

The /research skill searches, reads and judges; `python -m media_pipeline research ...` does the rest (`--help` lists the steps). Claude writes the brief as JSON, whose fields are listed in `.claude/skills/research/SKILL.md` and enforced by `research_brief.FIELDS`.

- **Checks.** `research write P### <brief.json>` refuses the whole brief, listing every problem, unless: it has 5 to 15 Sources with IDs `S1`...; each Source is a `paper`, `agency-report` or `agency-dataset` (never news or social media, by type or by link) with a one-line finding, a link and an open-access status; an agency Source's link is on a government or intergovernmental agency's site (`full_text.AGENCY_DOMAINS`, the same list `research fetch --url` reads from); each paper's DOI exists in OpenAlex, is not retracted or a preprint, and has the open-access status OpenAlex gives it; the claims table maps every claim to Source IDs, never to a News Peg, and every Source supports a claim; "What the evidence doesn't say" has limits and open questions; News Pegs have IDs `N1`...; and every DOI on the creator's papers list is accounted for once.
- **Records.** Registry first, then `research-brief.json` (what later stages read), then the doc's `## Research Brief` body. A Question the evidence can't support is Parked instead (`research park P### "<reason>"`). Before Script Approval a re-run replaces the brief; after it, the brief cannot change. A re-run or a Park after a Timed Script was written removes that script, which was written from the old research: the registry's `script` is cleared, `timed-script.json` deleted, and the doc's `## Timed Script` body goes back to its placeholder with a note saying why.
- **The creator's papers.** `content/creator-papers.md` holds one DOI per line (bare, `doi:` or a doi.org link); headings and HTML comments are ignored. `research own-papers` looks them up by DOI, so no search needs the creator's name.
- **Open access only.** `research fetch P### --doi <DOI>` asks OpenAlex for the paper's open-access copies and saves the first readable one as text; a closed paper is refused and its publisher never asked. `--url` reads only government or intergovernmental agency sites (`full_text.AGENCY_DOMAINS`). Every copy read is logged, and a Source marked `full_text_read` must appear in that log.
- **Indexes.** OpenAlex is the main index, and its open-access data is Unpaywall's. Unpaywall's own API is not called: it requires an email address on every request. Crossref is used keyless (public pool, about 1 search a second). Semantic Scholar is often busy without a key. `web.get` retries a busy reply (429 or 503) after 2, 4 and 8 seconds, or after its `Retry-After` when that is 30 seconds or less (`web.RETRY_CAP`). A reply that can't succeed soon fails on the first try: its `Retry-After` is longer than the cap, or its body gives `"reason": "daily_budget"` (keyless OpenAlex's daily budget per network, reset at midnight UTC). The error names the cause, the time it works again in local time, and the fix: the free key in `OPENALEX_API_KEY` or `S2_API_KEY`, when none is set. Index errors never echo the reply body, a key or the request URL (`scholarly._refusal`); OpenAlex's 429 body carries instructions aimed at AI agents, and no stage acts on reply text.
- **Budget.** `research budget`, the skill's first step, says whether `OPENALEX_API_KEY` and `S2_API_KEY` are set and where from (never the keys), and how much of OpenAlex's daily budget is left. One free request (a single work) carries it in the reply's `X-RateLimit-*` headers, in USD or else in credits ($0.0001 each); a reply refused for a spent budget means nothing is left. It resets after `X-RateLimit-Reset`, or else at midnight UTC. Less than $0.02 left (`scholarly.PRODUCTION_USD`: about 10 searches and 100 DOI lists or lookups) can't cover a Production's research, so `enough` is `false` and the skill stops with the command's `line`. Otherwise `productions` says how many Productions it covers.

## Style Guide

`content/style-guide.md`: the creator-approved rules every Timed Script follows. The /style-guide skill drafts it once; `style-guide draft` refuses a draft unless it starts with `# Style Guide`, has a non-empty `## ` section for each rule in `style_guide.RULES` (Voice, Reading level, Analogies, Numbers, No clickbait, Uncertainty, Closing takeaway, Structure) and fits on one page (500 words), and it never overwrites an existing guide.

- **Gate.** The guide is used only when the creator has approved its exact text with `/approve-style-guide` (user-invoked, ADR 0003), which records the text's SHA-256 in the registry. An edit after approval stops the script stage until the creator approves again. `style-guide check` prints the Gate's state and the rules.

## Timed Script

The /script skill writes the narration and plans the visuals; `python -m media_pipeline script ...` does the rest. `script prepare P###` refuses a Production without a written Research Brief (absent or Parked `research`), with Script Approval, or without a ready Style Guide, and prints the word budgets at the speaking pace (the Master, the Question and short answer, AI Shots, and each Short). Claude writes the script as JSON, whose fields are listed in `.claude/skills/script/SKILL.md` and enforced by `timed_script.FIELDS`.

- **Checks.** `script write P### <script.json>` refuses the whole script, listing every problem, unless: Segments `seg1`... run question, short-answer, two or more evidence, what-we-dont-know, follow-up-tease; the opening asks the Question; each line is one sentence and cites only Source IDs from `research-brief.json` (never a News Peg); each Segment has at least one Shot (`chart`, `map`, `diagram`, `stock`, `ai`), a chart or map names its Source, and several Shots split the lines between them; the Master runs 4 to 7 min and the short answer ends by 0:30 at the pace; AI Shots cover at most 180 s; there are exactly 3 Shorts (Short 1 = `seg1` + `seg2`, Shorts 2 and 3 one different evidence Segment each, with a small question) with one-sentence Hooks, each estimated at 30 to 60 s, Hook plus Segments, at the pace; and there are 4 or 5 Follow-up candidates, most drawn from "What the evidence doesn't say".
- **Flags, not refusals.** A factual sentence with no Source ID, or any sentence with a number and no Source ID, is written and listed as flagged in the doc and the record.
- **Pace.** `content/speaking-pace.json` (`{"words_per_minute": 152.4, ...}`, written by the Narration stage; see "Narration") once measured; until then `[pace] default_words_per_minute` from the estimates config. Times are words divided by pace.
- **Cost.** Every rate lives in `config/estimates.toml`: AI dollars per second, versions per AI Shot (16:9 and 9:16), regenerations, stock and graphics per Shot. Expected cost and the worst case (every AI Shot regenerated the maximum) sit at the end of the doc's Timed Script. The AI rate is a rough guess until checked against Higgsfield's prices (`ai_rate_checked`).
- **Records.** Registry first, then `timed-script.json`, then the doc's `## Timed Script` body. Before Script Approval a re-run replaces the script; after it, the script cannot change.
- **The record later stages read** (`timed-script.json`, `schema` 1): `segments[]` with `id`, `role`, `title`, target `start`/`end` seconds, `words`, `lines[]` (`id` like `seg3.l2`, `text`, `factual`, `sources`, `words`, `flag` when flagged) and `shots[]` (`id` like `seg5.shot1`, `kind`, `direction`, `source`, the `lines` it covers, `start`/`end`, `estimated_seconds`); `shorts[]` (`id` `short1`..., `segments`, `question`, `hook` as a line with `id` `short1.hook`, `estimated_seconds`); `follow_ups[]`; `flags[]`; `cost`; plus `pace`, `words`, `estimated_seconds` and the `style_guide` approval it followed. Narration is matched by line and Hook IDs, paid Shots are ordered by Shot ID, and the doc is never read back.

## Graphics

Right after Script Approval, the /graphics skill decides how each chart and map Shot shows its Source's data; `python -m media_pipeline graphics ...` does the rest. `graphics plan P###` refuses a Production without Script Approval and prints its chart and map Shots (direction, lines, Source) and the data providers. `graphics basins --name/--site` finds hydrologic unit codes for maps. `graphics build P### <spec.json>` builds and records. Claude writes the spec as JSON; its fields are in `.claude/skills/graphics/SKILL.md` and enforced by `graphics.spec_problems`.

- **Checks.** The whole spec is refused, listing every problem, before anything is fetched, unless every chart and map Shot has exactly one entry: a graphic or a one-line `skip` reason. A graphic is built only from its Shot's own Source, which must be an `agency-dataset` whose link is on the provider's agency's hosts (`datasets.PROVIDERS`: USGS `usgs.gov`, `nationalmap.gov`, `sciencebase.gov`; NOAA `noaa.gov`; NASA `nasa.gov`), and which names the very dataset the request fetches in its citation or link: a chart's monitoring location or tide station by its number, Climate at a Glance or NASA POWER by name (`datasets.names_dataset`). A map's Source must be the USGS's and name the Watershed Boundary Dataset, one of the map's HUCs, or one of the monitoring locations it marks. Each data request, aggregate, highlight, title and label is checked too.
- **Data** (`datasets.py`, all keyless, each request through `web.get`). Charts: `usgs-daily` (USGS Water Data daily values, paged), `noaa-coops` (tide-gauge monthly means), `ncei-cag` (global annual temperature departures), `nasa-power` (daily point estimates, labelled as model data). Maps: `usgs-wbd` (basin outlines from the Watershed Boundary Dataset by HUC, simplified by the server) and `usgs-site` (monitoring locations). Any failed fetch writes nothing. Each response is kept in `graphics/raw/`.
- **Charts** (`charts.py`): `line` or `bar`, summarised by `monthly-mean`, `annual-mean`, `annual-max` or `annual-total` (a month or year with under 80% of its values is left out); nice y ticks from zero when nothing is negative; time ticks on year or month boundaries, bars labelled under their middles; the unit comes from the data; an optional highlighted span.
- **Maps** (`maps.py`): basins outlined by their watershed boundaries, never a box, in Web Mercator, fitted with a margin to everything shown (basins, faint context units, labelled monitoring locations), so no outline is cut by the frame; each basin's name beside its outline; a scale bar in km.
- **Both layouts** (`layout.py`, ADR 0002). Every graphic is laid out natively in 1920x1080 and 1080x1920, in pixels of its canvas. The 9:16 layout keeps text and data clear of the Shorts' platform header, side buttons, bottom 20% and the captions' band. Every graphic prints `Source: <the Source's citation> Data retrieved <date>.` and any note the data needs (provisional values, a datum, model estimates). Colours are brand roles and fonts are the title card's, applied at render time (`brand.graphic_style`), so a later brand choice still applies.
- **Stills.** Each layout of each graphic is rendered as a PNG still (the last frame of a 6-second Shot) by `remotion/stills.mjs` through compositions `Graphic` and `GraphicVertical`, from one bundle, for the creator and Claude to check.
- **Records.** The graphics are built in `graphics.new/` and replace `<data>/productions/P###/graphics/` only when every still is rendered. Then: registry first, then `graphics.json`, then the doc's `## Graphics` section (after `## Timed Script`): each graphic with its Source, data and stills, and each skipped Shot flagged for Release Approval. A re-run replaces them all.
- **The record later stages read** (`graphics.json`, `schema` 1): `built`, `shots[]` (`id`, `kind`, `segment`, `source`, `title`, the `chart` or `map` spec, `credit`, `data[]` (each fetch's `provider`, `url`, `retrieved`, what it returned, `raw` files) and `layouts`: `{"16:9": {"asset", "still"}, "9:16": {"asset", "still"}}`), `skipped[]` (`id`, `kind`, `source`, `reason`, `flag`) and `peak_memory_gb`.
- **Timing.** A graphic has no length of its own. When a Master is laid out (`timeline.shot_windows`), each Shot is on screen from its first line (the Segment's first Shot from the Segment's cut) until the next Shot begins (the last until the Segment's end), on the Narration's real timings; a graphic Shot covers the title card for that window and paces its animation to it (`remotion/src/Graphic.tsx`: the frame fades in, the data draws on over about 45% of the window, up to 4.5 s, then the labels).
- **Measured** 2026-12-01 on the ticket 10 sample Production given two USGS datasets (a basin map, a 10-year line chart, a 15-year bar chart; one map skipped), this laptop: `graphics build` about 40 s with real fetches and 6 stills (peak 1.5 GB); the 6:54 Master with them, 11.8 min in 16:9 (with a test run beside it; peak 2.1 GB as the render measures it, 2.35 GB more memory in use system-wide) and 8.9 min in 9:16 (peak 1.9 GB); its 3 Shorts, two of them with a graphic Shot, peak 1.8 GB.
- **Lookup for Shorts and later stages.** `graphics.shot_asset(paths, code, shot_id, "16:9" | "9:16")` returns the asset of one graphic Shot in one layout, and `graphics.shot_still(...)` the path of its PNG still, or `None` when the Shot has no graphic (not a chart or map, skipped, or graphics not built: show a title card). `graphics.shot_assets(paths, code)` returns every asset as `{shot_id: {"landscape": <16:9 asset>, "portrait": <9:16 asset>}}`, the shape a timeline's Shot carries in `graphic`. In Remotion, `<GraphicShot graphic={...} style={graphic_style} seconds={...}/>` draws the asset for the canvas's orientation (`<Graphic asset style seconds/>` draws one asset); `brand.graphic_style(paths.brand)` gives the style. Shorts use all three (see "Shorts").

## Narration

The creator records the approved Timed Script (ADR 0005), Segment lines and Hooks, as one or more recordings named after the Production (`P001-....m4a`; any common audio type) and puts them in the Narration Drop, `<data>/narration-drop/` (a local folder for now; ticket 06 syncs the Drive Narration Drop into it). The /narration skill picks what to process and reports to the creator; `python -m media_pipeline narration ...` does the rest. `narration sheet P###` writes the Reading Sheet the creator records from. `narration list` prints the recordings by Production, which are new since the Narration was last made, and which Productions are ready (a Timed Script with Script Approval). `narration process P###` makes the Narration. `sheet` and `list` both create the Narration Drop if it is missing.

- **Reading Sheet.** `content/productions/P###/reading-sheet.md`, beside the doc, so OneDrive brings it to the creator's phone (`reading_sheet.py`). It holds only what is said: the Question, the estimated length and word count, how to record (file names, the Drop, "read the whole sentence again; the last clean take is kept"), each Segment's lines numbered as the Narration report names them, and the 3 Hooks. No visual direction, Source IDs, timings or costs. Each line is its own paragraph with no hard wrap, so it reflows on a phone. It is refused, writing nothing, until the Timed Script has Script Approval, so the creator never records a script that can still change. It is a generated, read-only copy: every run rewrites it whole, and its header says edits there do nothing and the script's words are edited in the doc's `## Timed Script`. The /graphics skill writes it right after Script Approval and tells the creator where it is. Make it again whenever the script changes.

- **Transcription.** WhisperX `small.en` on the CPU (`--model` to change it; about 2 GB of memory), with word timings from its wav2vec2 aligner. Whisper leaves out a sentence repeated within the stretch of audio it decodes at once, which would hide retakes, so it decodes 4-second stretches (`transcriber.CHUNK_SECONDS`). Words the aligner cannot place (digits) take their neighbours' times.
- **Takes.** Every line and Hook is found by its words (`takes.py`): each stretch of a recording belongs to at most one take, the closest match first. A line read more than once keeps its last clean take (no more than one word in ten, at least one, left out, added or placed with a low alignment score, and no more than one in four written differently, as Whisper does with names and numbers); recordings are heard oldest first (file modification time), so a newer recording's take wins. A take takes in words misheard at either end of its sentence, so they are not clipped. A line with no clean take keeps its closest take and is listed for the creator to check. A line not found is listed, never guessed: the creator records it into a new file and the Narration is made again. Inside a sentence only silence is ever taken out (see "Cutting").
- **Cutting.** Each Segment and each Hook is cut sample-exact from its kept takes, by the word timings: a sentence keeps 0.25 s of room tone either side (never reaching halfway to a neighbouring word), and a pause inside a sentence is shortened only where the recording is measured silent (`narration._quiet_runs`). In a gap of more than 0.6 s between two words, the recording is measured in 20 ms frames; a frame is silent when it is at least 20 dB (`QUIET_BELOW_SPEECH_DB`) below the creator's speaking level (`speech_level_db`: the median loudness inside the words heard, over up to 120 s of them), and each silent run longer than 0.6 s is shortened to 0.35 s. Anything louder stays, whatever the word timings say, so a number Whisper timed too short is never clipped. Each line's `take.shortened` lists what came out (where in the recording, and how long). So every line's and word's time in the clean file is known without transcribing again.
- **Cleaning.** ffmpeg (`audio.py`): a 70 Hz high-pass, `afftdn` noise reduction of at most 12 dB told the room's noise floor (measured where nobody speaks), and two-pass `loudnorm` to -16 LUFS (-1.5 dBTP), as 48 kHz 16-bit mono WAV: `seg1.wav` ..., `short1.hook.wav` ... in `<data>/productions/P###/narration/`, with `transcript.json`. A re-run replaces the whole folder.
- **Pace.** Script words of the Segments' found lines over the clean Segments' total length, pauses included, so it predicts real Segment lengths. `content/speaking-pace.json` pools every Production measured (`{"words_per_minute", "measured", "words", "seconds", "productions": {"P001": {...}}}`), a re-run replacing its own entry, and the script stage times the next Timed Script with it. A pace outside 60 to 300 words a minute is reported but not used.
- **Records.** After the media is in place: registry first, then `narration.json`, then `speaking-pace.json`, then the doc's `## Narration` report (each Segment's planned and real length, lines found, lines not found, takes that were not clean, the pace). A failed run writes nothing and leaves the old Narration as it was.
- **The record later stages read** (`narration.json`, `schema` 1): `recordings[]`, `noise_floor_db`, `speech_level_db`, `segments[]` and `hooks[]` (each `id`, `title` or `short`, `file`, `seconds`, `planned_seconds`, and the found `lines[]`: `id`, `start`/`end` in the file, the kept `take` (`recording`, `start`/`end` in it, `match`, `clean`, `takes`, `shortened`) and `words[]` with times in the file), `unmatched[]`, `unclean[]` and `pace`.

## Master render

The /render skill handles the music handoff and reports; `python -m media_pipeline render ...` does the rest. `render plan P###` refuses a Production with no Narration or with lines missing from it, and prints the Master's length, its music, the brand style and its `flags` (see "Past 7 minutes" and "Under 4 minutes"). `render master P###` renders and records; it refuses scenes checked against an older Narration (`scenes.checked`) until `scenes check P###` runs again.

- **Music.** The creator chooses a track per Production and drops it in the Music Drop, `<data>/music-drop/`, named after the Production (`P001-calm-river.mp3`; any common audio type), or names a file and `render music P### <file>` copies it there under such a name. The newest track named after the Production is used; without one the render is refused. ffmpeg (`audio.level_music`) loops or cuts it to the Master's length and levels it to -16 LUFS, the voice's loudness.
- **Timeline** (`timeline.py`; what Remotion reads, `remotion/src/timeline.ts`). Each Segment opens with 1 s of its title card, then its clean Narration plays, and the cut to the next Segment comes when that Narration ends, so the cuts follow the real Segment lengths. The last card holds 3 s while the music fades out. The music sits 18 dB below the voice from the first to the last word of each stretch of speech (down 0.3 s before it, back up over 0.6 s after), 9 dB below between Segments, and fades in over the first second; gaps too short to come up in count as speech.
- **Title cards.** One per Segment, its title under a label (`Part 3 of 7`), in the style `brand/brand.json` resolves to: `styles[chosen.style]` once the creator has chosen (a missing style is an error), the plain `fallback_style` until then. Fonts come from Google Fonts at render time. A chart or map Shot's graphic replaces the title card while its lines are spoken (see "Graphics"); the timeline gives every Segment its `shots[]` (`id`, `kind`, `start`, `end`, `graphic` or `null`) and carries the brand's `graphic_style`.
- **Past 7 minutes.** Nothing is cut after recording (ADR 0005): a Master past 7:00 is rendered whole, every recorded sentence in it, and flagged for Release Approval with its length (`The Master runs 7:56 (475.9 s), past 7:00: for Release Approval.`).
- **Under 4 minutes, or a late answer.** The Master's length is checked again on the real Narration: a Master under 4:00, or one whose short answer's last word comes more than 30 s in (`timeline.short_answer_end`, title cards included), is rendered and flagged for Release Approval.
- **Remotion** (`remotion.py`, ADR 0004). The source in `remotion/` is copied into `<data>/remotion/` and installed there (`npm ci` when the package files change; Remotion's headless Chrome on first use), so `node_modules` and Chrome never enter OneDrive. `render.mjs` bundles the project and renders composition `Master` (1920x1080, 30 fps, H.264 CRF 18, AAC) or `MasterVertical` (the same timeline laid out natively in 1080x1920, ADR 0002; `--layout 9:16`, a check that goes in `master-9x16/` and records nothing). 4 frames render at once (`--concurrency`); Remotion's media caches are capped at 512 MB each.
- **Memory.** The render watches Node and every process under it (Chrome, ffmpeg) twice a second and records the peak (working sets summed, an overestimate); past 8 GB it stops the render. Measured 2026-12-01 on a 6:54 sample Master (12,426 frames, concurrency 4, this laptop): 7 min 44 s for the whole command, peak 1.7 GB (an independent sampler saw 1.8 GB across all Node, Chrome and ffmpeg processes).
- **Records.** The render is built in `master.new/` and replaces `<data>/productions/P###/master/` (`master.mp4`, `timeline.json`, the `public/` audio Remotion played) only when it succeeds. Then: registry first, then `master.json`, then the doc's `## Master` section (length, size, style, music, the flags for Release Approval, chapters).
- **The record later stages read** (`master.json`, `schema` 1): `file`, `seconds`, `width`, `height`, `fps`, `style`, `music` (`name`, `sha256`), `chapters[]` (`id`, `title`, `start`), `flags[]` (what waits for Release Approval), `concurrency`, `peak_memory_gb`, `graphics` (the Shots drawn as graphics) and `title_cards` (chart and map Shots that showed a title card instead).

## Shorts

`render shorts-plan P###` refuses a Production with no Narration or with a line or Hook missing from it, and prints each Short's Segments, question, Hook and length, its target `limits` (30 to 60 s) and the `ceiling` (180 s). `render shorts P###` renders the 3 Shorts and records them; like `render master`, it refuses scenes checked against an older Narration. The /render skill runs both after the Master.

- **Built from Segments** (ADR 0002). Each Short is laid out natively in 1080x1920 from the Timed Script and the Narration, never from the Master: Short 1 is the Question and the short answer, Shorts 2 and 3 one evidence Segment each. It opens with its recorded Hook at once, over a 9:16 title card asking the Short's question (the Production's Question for Short 1, its own small question for Shorts 2 and 3); then each Segment's clean Narration plays as the one before it ends, and the last visual holds 1 s while the music fades out (`short_timeline.py`; what Remotion's `Short` composition reads, `remotion/src/shortTimeline.ts`).
- **Shots.** Each of a Segment's Shots shows from its first line until the next Shot's first line. A Shot with a 9:16 asset shows it whole (scaled to fit, never cropped); one without shows a 9:16 title card with its Segment's title, one card holding through consecutive ones. `shorts.vertical_asset(paths, code, shot)` is the one lookup for a Shot's 9:16 asset (an image or a video): for a chart or map Shot, the 9:16 still of its graphic (`graphics.shot_still`). A chart or map Shot also carries its 9:16 graphic itself (`graphic`, with the timeline's `graphic_style`), which the `Short` composition draws and animates over the Shot's real length, as the Master does, the still standing in only if there is none. Other Shots fall back to a title card until ticket 13 gives them 9:16 assets.
- **Captions** (`captions.py`). The Timed Script's words as written, never Whisper's spelling, each timed by the Narration's word timings: a word Whisper wrote its own way takes the time of what was heard in its place, and a word not heard shares the gap between its neighbours. Pages of at most the brand's `max_lines` lines that fit the caption box (about 14 characters a line in the shipped styles), never running two sentences together, each shown from its first word until the next page, or 0.5 s after its last word. The word being spoken takes the brand's active colour. The caption style comes from `brand/brand.json` (`brand.captions`), and a caption box that could reach into one of its keep-clear zones (the platforms' buttons and text, approximate) is refused.
- **Music.** The Production's track, levelled to each Short's length, under the voice as in the Master: 18 dB down while the creator speaks, fading in over the first second and out over the last.
- **Past 60 seconds.** Nothing is cut after recording (as in the Master): a Short past 60 s, or under 30 s, is rendered whole and flagged for Release Approval with its length (`Short 2 runs 1:17, past 1:00: for Release Approval.`). A Short past `SHORT_CEILING` (180 s, the longest Short YouTube and Instagram accept) is refused, and with it the whole render: give it fewer Segments or record it shorter.
- **Records.** The 3 Shorts are built in `shorts.new/` and replace `<data>/productions/P###/shorts/` (`short1.mp4` ..., each beside its folder with `timeline.json` and the `public/` audio and Shots Remotion played) only when all three render. Then: registry first, then `shorts.json`, then the doc's `## Shorts` section (each Short's question, Segments, length and file; the flags for Release Approval).
- **The record later stages read** (`shorts.json`, `schema` 1): `width`, `height`, `fps`, `style`, `music` (`name`, `sha256`), `shorts[]` (`id`, `file`, `seconds`, `segments`, `question`, `hook` (`id`, `text`), `shots[]` (`id`, `kind`, `layout`: `9:16` or `title card`), `flags[]`), `concurrency` and `peak_memory_gb`.
- **Measured** 2026-12-01 on the ticket 10 sample Production (Shorts of 0:44, 0:57 after two cut sentences, and 0:50; 4,530 frames in all, concurrency 4, this laptop): 5 min 40 s for the whole command (about 1.5 to 2 min a Short, bundling included), peak 2.0 GB (Node, Chrome and ffmpeg 1.97 GB as the render measures it; 2.0 GB with the Python process). Shorts 1 and 2 measured -16.6 and -16.5 LUFS.
