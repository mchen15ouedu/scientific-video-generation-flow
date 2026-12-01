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
  scholarly.py             OpenAlex, Crossref and Semantic Scholar clients
  creator_papers.py        the creator's papers list format
  full_text.py             full text from open-access copies and agency sites
  research_brief.py        Research Brief format: checks and Markdown
  research.py              Research stage, deterministic half
  style_guide.py           Style Guide: draft checks and its Gate
  estimates.py             speaking pace and cost rates for the Timed Script's estimates
  timed_script.py          Timed Script format: checks, the record later stages read, Markdown
  script.py                Script stage, deterministic half
  transcriber.py           the one door to speech recognition (WhisperX, CPU)
  audio.py                 the one door to ffmpeg: decode, noise reduction, loudness
  takes.py                 finding each line's takes in a transcript; keeping the last clean one
  narration.py             Narration stage, deterministic half: cut, clean, record, report
tests/                     pytest, one file per seam
.claude/skills/<stage>/    one Claude Code skill per stage
config/estimates.toml      the one place the default speaking pace and the cost rates live
content/                   Idea Inbox, registry, Production Docs, creator's papers list, Style Guide (in the repo)
```

## Running

- Python venv: `C:\media_pipeline_data\venv` (Python 3.13). Install dependencies there and nowhere else, and list them in `pyproject.toml`.
- Tests: `C:\media_pipeline_data\venv\Scripts\python.exe -m pytest` from the repo root. Fast and offline: ffmpeg and WhisperX are faked. `-m slow` runs the tests that use the real ffmpeg on short synthetic clips.
- Narration stage tools: ffmpeg from winget (`winget install --id Gyan.FFmpeg -e --source winget`), and WhisperX with the CPU build of torch in the venv (the `narration` extra in `pyproject.toml` has the exact command). Model weights download on first use into `<data>/models`.
- CLI: `C:\media_pipeline_data\venv\Scripts\python.exe -m media_pipeline --help` from the repo root.

## Paths

| Root | Holds | Default | Override |
|---|---|---|---|
| content | Idea Inbox, registry, Production Docs, creator's papers list, Style Guide, measured speaking pace | `<repo>/content` | `MEDIA_PIPELINE_CONTENT` |
| data | media files, the Narration Drop, model weights | `C:\media_pipeline_data` | `MEDIA_PIPELINE_DATA` |
| estimates | default speaking pace and cost rates (one file) | `<repo>/config/estimates.toml` | `MEDIA_PIPELINE_ESTIMATES` |

The data root is refused if it is inside OneDrive. Per Production: the doc is at `content/productions/P###/production-doc.md`, the checked Research Brief at `content/productions/P###/research-brief.json`, the checked Timed Script at `content/productions/P###/timed-script.json`, the Narration record at `content/productions/P###/narration.json`, media in `<data>/productions/P###/`, full text read for research in `<data>/productions/P###/research/`, and clean Narration in `<data>/productions/P###/narration/`. Recordings arrive in the Narration Drop, `<data>/narration-drop/`. Get every path from `media_pipeline.paths.load_paths()`; never build one by hand.

## Conventions for every stage

1. **One skill per stage** at `.claude/skills/<stage>/SKILL.md` (ADR 0001). Claude makes the judgment calls inside the skill; every deterministic step is a `python -m media_pipeline` subcommand. Skills run the CLI with the venv's Python from the repo root and pre-approve it in `allowed-tools`.
2. **Gates are user-only.** A Gate skill (`/approve-script`, later `/release`) sets `disable-model-invocation: true` (ADR 0003). Its CLI command is the only writer of that approval, which lives only in the registry. Nothing reads approval from a doc, the Idea Inbox or an email. `tests/test_skills.py` guards this.
3. **CLI contract.** JSON on stdout for anything a skill parses. Errors go to stderr with exit code 1. Validate the whole input before writing, so a failed command writes nothing.
4. **Write order.** Save the registry first, then docs and the Inbox, so a re-run repairs a crash instead of duplicating work. Write files with `files.write_text_atomic`.
5. **Tests** drive the CLI through the `workspace` fixture (`tests/conftest.py`), which points both roots at a temp dir. No network in tests: every outside request goes through `media_pipeline.web.get`, whose one network call (`_send`) the autouse `no_network` fixture blocks and the `web` fixture fakes (`tests/fake_web.py`). Likewise no ffmpeg or Whisper models: `audio._run` and `transcriber._whisperx` are blocked by the autouse `no_media_tools` fixture and faked by `narration_tools` (`tests/fake_narration.py`).
6. **Words** come from GLOSSARY.md, in code, tests and docs alike.
7. **No personal identifiers leave the machine.** No name, no email, no "polite pool" `mailto`. `web.get` refuses any request carrying an email address, a `mailto` or `email` parameter, or a `From` header, and its User-Agent names only the software. Optional API keys come from the environment (`OPENALEX_API_KEY`, `S2_API_KEY`), never from the repo.

## Idea Inbox format

`content/idea-inbox.md`. Only the creator writes Ideas.

- One Idea per paragraph, with a blank line between Ideas.
- Headings (`#`) and HTML comments are not Ideas.
- `> pipeline: ...` is a status line, written directly under the Idea it belongs to: `> pipeline: P001: <Question>`, several Productions joined by ` | `, `(merged from N Ideas)` on a merge, or `> pipeline: Parked: <reason>`. An Idea with a status line is handled.
- A `## Follow-ups` heading is reserved for ticket 20; nothing below it is an Idea.
- The pipeline only inserts status lines. It keeps every other character, line endings included.
- An Idea's ID is `I-` plus 8 hex digits of a hash of its words. The registry records every handled ID, so an Idea is never picked up twice, even if its status line is lost.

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
             "narration": {"at": "2026-12-03T10:00:00-06:00", "recordings": [{"name": "P001-narration.m4a", "sha256": "..."}],
                           "seconds": 316.0, "unmatched": 0, "words_per_minute": 139.4}}
  },
  "style_guide_approval": {"at": "2026-11-30T07:00:00-06:00", "via": "/approve-style-guide", "sha256": "..."},
  "ideas": {
    "I-1a2b3c4d": {"text": "...", "handled": "...", "productions": ["P001"]},
    "I-5e6f7a8b": {"text": "...", "handled": "...", "parked": "Not a science question."}
  }
}
```

Codes are sequential (`P001`, `P002`, ...). `research` is absent until the research stage writes a Research Brief (`{"at", "sources"}`) or Parks the Question (`{"at", "parked": "<reason>"}`). `script` is absent until the script stage writes a Timed Script (`{"at", "seconds", "flagged"}`: estimated length and flagged sentences). `script_approval` is `null` until `/approve-script` records it. `narration` is absent until the Narration stage makes clean Narration (`{"at", "recordings", "seconds", "unmatched", "words_per_minute"}`: the recordings it used, by name and SHA-256, the Segments' total length, lines not found, and the pace measured). `style_guide_approval` is absent until `/approve-style-guide` records it, with the SHA-256 of the Style Guide text it covers. Read and write it through `media_pipeline.registry.Registry`.

## Production Doc format

`content/productions/P###/production-doc.md`, written once at pickup and never overwritten:

- Title `# P###: <Question>`, then a one-line note that only `/approve-script` approves.
- Sections, each a `## <Name>` heading whose body one stage owns: `Ideas` (quoted), `Research Brief`, `Timed Script`. Later stages add their sections in build-spec order the first time they write (`production_doc.write_section`): `Narration` goes after `Timed Script`.
- A body still waiting for its stage starts with `_Placeholder:`. A stage replaces the body under its own heading and leaves the rest alone.
- The pipeline writes this doc for the creator to review. It never reads state back from it.

## Research Brief

The /research skill searches, reads and judges; `python -m media_pipeline research ...` does the rest (`--help` lists the steps). Claude writes the brief as JSON, whose fields are listed in `.claude/skills/research/SKILL.md` and enforced by `research_brief.FIELDS`.

- **Checks.** `research write P### <brief.json>` refuses the whole brief, listing every problem, unless: it has 5 to 15 Sources with IDs `S1`...; each Source is a `paper`, `agency-report` or `agency-dataset` (never news or social media, by type or by link) with a one-line finding, a link and an open-access status; each paper's DOI exists in OpenAlex, is not retracted or a preprint, and has the open-access status OpenAlex gives it; the claims table maps every claim to Source IDs, never to a News Peg, and every Source supports a claim; "What the evidence doesn't say" has limits and open questions; News Pegs have IDs `N1`...; and every DOI on the creator's papers list is accounted for once.
- **Records.** Registry first, then `research-brief.json` (what later stages read), then the doc's `## Research Brief` body. A Question the evidence can't support is Parked instead (`research park P### "<reason>"`). Before Script Approval a re-run replaces the brief; after it, the brief cannot change.
- **The creator's papers.** `content/creator-papers.md` holds one DOI per line (bare, `doi:` or a doi.org link); headings and HTML comments are ignored. `research own-papers` looks them up by DOI, so no search needs the creator's name.
- **Open access only.** `research fetch P### --doi <DOI>` asks OpenAlex for the paper's open-access copies and saves the first readable one as text; a closed paper is refused and its publisher never asked. `--url` reads only government or intergovernmental agency sites (`full_text.AGENCY_DOMAINS`). Every copy read is logged, and a Source marked `full_text_read` must appear in that log.
- **Indexes.** OpenAlex is the main index, and its open-access data is Unpaywall's. Unpaywall's own API is not called: it requires an email address on every request. Crossref is used keyless (public pool, about 1 search a second). Semantic Scholar is often busy without a key; the client retries 429s after 2, 4 and 8 seconds, then reports the failure.

## Style Guide

`content/style-guide.md`: the creator-approved rules every Timed Script follows. The /style-guide skill drafts it once; `style-guide draft` refuses a draft unless it starts with `# Style Guide`, has a non-empty `## ` section for each rule in `style_guide.RULES` (Voice, Reading level, Analogies, Numbers, No clickbait, Uncertainty, Closing takeaway, Structure) and fits on one page (500 words), and it never overwrites an existing guide.

- **Gate.** The guide is used only when the creator has approved its exact text with `/approve-style-guide` (user-invoked, ADR 0003), which records the text's SHA-256 in the registry. An edit after approval stops the script stage until the creator approves again. `style-guide check` prints the Gate's state and the rules.

## Timed Script

The /script skill writes the narration and plans the visuals; `python -m media_pipeline script ...` does the rest. `script prepare P###` refuses a Production without a written Research Brief (absent or Parked `research`), with Script Approval, or without a ready Style Guide, and prints the word budgets at the speaking pace. Claude writes the script as JSON, whose fields are listed in `.claude/skills/script/SKILL.md` and enforced by `timed_script.FIELDS`.

- **Checks.** `script write P### <script.json>` refuses the whole script, listing every problem, unless: Segments `seg1`... run question, short-answer, two or more evidence, what-we-dont-know, follow-up-tease; the opening asks the Question; each line is one sentence and cites only Source IDs from `research-brief.json` (never a News Peg); each Segment has at least one Shot (`chart`, `map`, `diagram`, `stock`, `ai`), a chart or map names its Source, and several Shots split the lines between them; the Master runs 4 to 7 min and the short answer ends by 0:30 at the pace; AI Shots cover at most 180 s; there are exactly 3 Shorts (Short 1 = `seg1` + `seg2`, Shorts 2 and 3 one different evidence Segment each, with a small question) with one-sentence Hooks; and there are 4 or 5 Follow-up candidates, most drawn from "What the evidence doesn't say".
- **Flags, not refusals.** A factual sentence with no Source ID, or any sentence with a number and no Source ID, is written and listed as flagged in the doc and the record. A Short estimated outside 30 to 60 s is marked in the doc.
- **Pace.** `content/speaking-pace.json` (`{"words_per_minute": 152.4, ...}`, written by the Narration stage; see "Narration") once measured; until then `[pace] default_words_per_minute` from the estimates config. Times are words divided by pace.
- **Cost.** Every rate lives in `config/estimates.toml`: AI dollars per second, versions per AI Shot (16:9 and 9:16), regenerations, stock and graphics per Shot. Expected cost and the worst case (every AI Shot regenerated the maximum) sit at the end of the doc's Timed Script. The AI rate is a rough guess until checked against Higgsfield's prices (`ai_rate_checked`).
- **Records.** Registry first, then `timed-script.json`, then the doc's `## Timed Script` body. Before Script Approval a re-run replaces the script; after it, the script cannot change.
- **The record later stages read** (`timed-script.json`, `schema` 1): `segments[]` with `id`, `role`, `title`, target `start`/`end` seconds, `words`, `lines[]` (`id` like `seg3.l2`, `text`, `factual`, `sources`, `words`, `flag` when flagged) and `shots[]` (`id` like `seg5.shot1`, `kind`, `direction`, `source`, the `lines` it covers, `start`/`end`, `estimated_seconds`); `shorts[]` (`id` `short1`..., `segments`, `question`, `hook` as a line with `id` `short1.hook`, `estimated_seconds`); `follow_ups[]`; `flags[]`; `cost`; plus `pace`, `words`, `estimated_seconds` and the `style_guide` approval it followed. Narration is matched by line and Hook IDs, paid Shots are ordered by Shot ID, and the doc is never read back.

## Narration

The creator records the approved Timed Script (ADR 0005), Segment lines and Hooks, as one or more recordings named after the Production (`P001-....m4a`; any common audio type) and puts them in the Narration Drop, `<data>/narration-drop/` (a local folder for now; ticket 06 syncs the Drive Narration Drop into it). The /narration skill picks what to process and reports to the creator; `python -m media_pipeline narration ...` does the rest. `narration list` prints the recordings by Production, which are new since the Narration was last made, and which Productions are ready (a Timed Script with Script Approval). `narration process P###` makes the Narration.

- **Transcription.** WhisperX `small.en` on the CPU (`--model` to change it; about 2 GB of memory), with word timings from its wav2vec2 aligner. Whisper leaves out a sentence repeated within the stretch of audio it decodes at once, which would hide retakes, so it decodes 4-second stretches (`transcriber.CHUNK_SECONDS`). Words the aligner cannot place (digits) take their neighbours' times.
- **Takes.** Every line and Hook is found by its words (`takes.py`): each stretch of a recording belongs to at most one take, the closest match first. A line read more than once keeps its last clean take (no more than one word in ten, at least one, left out, added or placed with a low alignment score, and no more than one in four written differently, as Whisper does with names and numbers); recordings are heard oldest first (file modification time), so a newer recording's take wins. A take takes in words misheard at either end of its sentence, so they are not clipped. A line with no clean take keeps its closest take and is listed for the creator to check. A line not found is listed, never guessed: the creator records it into a new file and the Narration is made again. Only whole sentences are ever cut.
- **Cutting.** Each Segment and each Hook is cut sample-exact from its kept takes, by the word timings: a sentence keeps 0.25 s of room tone either side (never reaching halfway to a neighbouring word), and a pause inside a sentence longer than 0.6 s is cut to 0.35 s. So every line's and word's time in the clean file is known without transcribing again.
- **Cleaning.** ffmpeg (`audio.py`): a 70 Hz high-pass, `afftdn` noise reduction of at most 12 dB told the room's noise floor (measured where nobody speaks), and two-pass `loudnorm` to -16 LUFS (-1.5 dBTP), as 48 kHz 16-bit mono WAV: `seg1.wav` ..., `short1.hook.wav` ... in `<data>/productions/P###/narration/`, with `transcript.json`. A re-run replaces the whole folder.
- **Pace.** Script words of the Segments' found lines over the clean Segments' total length, pauses included, so it predicts real Segment lengths. `content/speaking-pace.json` pools every Production measured (`{"words_per_minute", "measured", "words", "seconds", "productions": {"P001": {...}}}`), a re-run replacing its own entry, and the script stage times the next Timed Script with it. A pace outside 60 to 300 words a minute is reported but not used.
- **Records.** After the media is in place: registry first, then `narration.json`, then `speaking-pace.json`, then the doc's `## Narration` report (each Segment's planned and real length, lines found, lines not found, takes that were not clean, the pace). A failed run writes nothing and leaves the old Narration as it was.
- **The record later stages read** (`narration.json`, `schema` 1): `recordings[]`, `noise_floor_db`, `segments[]` and `hooks[]` (each `id`, `title` or `short`, `file`, `seconds`, `planned_seconds`, and the found `lines[]`: `id`, `start`/`end` in the file, the kept `take` (`recording`, `start`/`end` in it, `match`, `clean`, `takes`) and `words[]` with times in the file), `unmatched[]`, `unclean[]` and `pace`.
