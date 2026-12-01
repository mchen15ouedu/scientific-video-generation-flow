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
tests/                     pytest, one file per seam
.claude/skills/<stage>/    one Claude Code skill per stage
content/                   Idea Inbox, registry, Production Docs, creator's papers list (in the repo)
```

## Running

- Python venv: `C:\media_pipeline_data\venv` (Python 3.13). Install dependencies there and nowhere else, and list them in `pyproject.toml`.
- Tests: `C:\media_pipeline_data\venv\Scripts\python.exe -m pytest` from the repo root.
- CLI: `C:\media_pipeline_data\venv\Scripts\python.exe -m media_pipeline --help` from the repo root.

## Paths

| Root | Holds | Default | Override |
|---|---|---|---|
| content | Idea Inbox, registry, Production Docs, creator's papers list | `<repo>/content` | `MEDIA_PIPELINE_CONTENT` |
| data | media files | `C:\media_pipeline_data` | `MEDIA_PIPELINE_DATA` |

The data root is refused if it is inside OneDrive. Per Production: the doc is at `content/productions/P###/production-doc.md`, the checked Research Brief at `content/productions/P###/research-brief.json`, media in `<data>/productions/P###/`, and full text read for research in `<data>/productions/P###/research/`. Get every path from `media_pipeline.paths.load_paths()`; never build one by hand.

## Conventions for every stage

1. **One skill per stage** at `.claude/skills/<stage>/SKILL.md` (ADR 0001). Claude makes the judgment calls inside the skill; every deterministic step is a `python -m media_pipeline` subcommand. Skills run the CLI with the venv's Python from the repo root and pre-approve it in `allowed-tools`.
2. **Gates are user-only.** A Gate skill (`/approve-script`, later `/release`) sets `disable-model-invocation: true` (ADR 0003). Its CLI command is the only writer of that approval, which lives only in the registry. Nothing reads approval from a doc, the Idea Inbox or an email. `tests/test_skills.py` guards this.
3. **CLI contract.** JSON on stdout for anything a skill parses. Errors go to stderr with exit code 1. Validate the whole input before writing, so a failed command writes nothing.
4. **Write order.** Save the registry first, then docs and the Inbox, so a re-run repairs a crash instead of duplicating work. Write files with `files.write_text_atomic`.
5. **Tests** drive the CLI through the `workspace` fixture (`tests/conftest.py`), which points both roots at a temp dir. No network in tests: every outside request goes through `media_pipeline.web.get`, whose one network call (`_send`) the autouse `no_network` fixture blocks and the `web` fixture fakes (`tests/fake_web.py`).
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
             "script_approval": {"at": "2026-12-01T09:00:00-06:00", "via": "/approve-script"}}
  },
  "ideas": {
    "I-1a2b3c4d": {"text": "...", "handled": "...", "productions": ["P001"]},
    "I-5e6f7a8b": {"text": "...", "handled": "...", "parked": "Not a science question."}
  }
}
```

Codes are sequential (`P001`, `P002`, ...). `research` is absent until the research stage writes a Research Brief (`{"at", "sources"}`) or Parks the Question (`{"at", "parked": "<reason>"}`). `script_approval` is `null` until `/approve-script` records it. Read and write it through `media_pipeline.registry.Registry`.

## Production Doc format

`content/productions/P###/production-doc.md`, written once at pickup and never overwritten:

- Title `# P###: <Question>`, then a one-line note that only `/approve-script` approves.
- Sections, each a `## <Name>` heading whose body one stage owns: `Ideas` (quoted), `Research Brief`, `Timed Script`. Later stages add their sections in build-spec order.
- A body still waiting for its stage starts with `_Placeholder:`. A stage replaces the body under its own heading and leaves the rest alone.
- The pipeline writes this doc for the creator to review. It never reads state back from it.

## Research Brief

The /research skill searches, reads and judges; `python -m media_pipeline research ...` does the rest (`--help` lists the steps). Claude writes the brief as JSON, whose fields are listed in `.claude/skills/research/SKILL.md` and enforced by `research_brief.FIELDS`.

- **Checks.** `research write P### <brief.json>` refuses the whole brief, listing every problem, unless: it has 5 to 15 Sources with IDs `S1`...; each Source is a `paper`, `agency-report` or `agency-dataset` (never news or social media, by type or by link) with a one-line finding, a link and an open-access status; each paper's DOI exists in OpenAlex, is not retracted or a preprint, and has the open-access status OpenAlex gives it; the claims table maps every claim to Source IDs, never to a News Peg, and every Source supports a claim; "What the evidence doesn't say" has limits and open questions; News Pegs have IDs `N1`...; and every DOI on the creator's papers list is accounted for once.
- **Records.** Registry first, then `research-brief.json` (what later stages read), then the doc's `## Research Brief` body. A Question the evidence can't support is Parked instead (`research park P### "<reason>"`). Before Script Approval a re-run replaces the brief; after it, the brief cannot change.
- **The creator's papers.** `content/creator-papers.md` holds one DOI per line (bare, `doi:` or a doi.org link); headings and HTML comments are ignored. `research own-papers` looks them up by DOI, so no search needs the creator's name.
- **Open access only.** `research fetch P### --doi <DOI>` asks OpenAlex for the paper's open-access copies and saves the first readable one as text; a closed paper is refused and its publisher never asked. `--url` reads only government or intergovernmental agency sites (`full_text.AGENCY_DOMAINS`). Every copy read is logged, and a Source marked `full_text_read` must appear in that log.
- **Indexes.** OpenAlex is the main index, and its open-access data is Unpaywall's. Unpaywall's own API is not called: it requires an email address on every request. Crossref is used keyless (public pool, about 1 search a second). Semantic Scholar is often busy without a key; the client retries 429s after 2, 4 and 8 seconds, then reports the failure.
