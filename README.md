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
tests/                     pytest, one file per seam
.claude/skills/<stage>/    one Claude Code skill per stage
content/                   Idea Inbox, registry and Production Docs (in the repo)
```

## Running

- Python venv: `C:\media_pipeline_data\venv` (Python 3.13). Install dependencies there and nowhere else, and list them in `pyproject.toml`.
- Tests: `C:\media_pipeline_data\venv\Scripts\python.exe -m pytest` from the repo root.
- CLI: `C:\media_pipeline_data\venv\Scripts\python.exe -m media_pipeline --help` from the repo root.

## Paths

| Root | Holds | Default | Override |
|---|---|---|---|
| content | Idea Inbox, registry, Production Docs | `<repo>/content` | `MEDIA_PIPELINE_CONTENT` |
| data | media files | `C:\media_pipeline_data` | `MEDIA_PIPELINE_DATA` |

The data root is refused if it is inside OneDrive. Per Production: the doc is at `content/productions/P###/production-doc.md` and media goes in `<data>/productions/P###/`. Get every path from `media_pipeline.paths.load_paths()`; never build one by hand.

## Conventions for every stage

1. **One skill per stage** at `.claude/skills/<stage>/SKILL.md` (ADR 0001). Claude makes the judgment calls inside the skill; every deterministic step is a `python -m media_pipeline` subcommand. Skills run the CLI with the venv's Python from the repo root and pre-approve it in `allowed-tools`.
2. **Gates are user-only.** A Gate skill (`/approve-script`, later `/release`) sets `disable-model-invocation: true` (ADR 0003). Its CLI command is the only writer of that approval, which lives only in the registry. Nothing reads approval from a doc, the Idea Inbox or an email. `tests/test_skills.py` guards this.
3. **CLI contract.** JSON on stdout for anything a skill parses. Errors go to stderr with exit code 1. Validate the whole input before writing, so a failed command writes nothing.
4. **Write order.** Save the registry first, then docs and the Inbox, so a re-run repairs a crash instead of duplicating work. Write files with `files.write_text_atomic`.
5. **Tests** drive the CLI through the `workspace` fixture (`tests/conftest.py`), which points both roots at a temp dir. No network in tests: put each external service behind a small adapter and fake it there.
6. **Words** come from GLOSSARY.md, in code, tests and docs alike.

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
             "script_approval": {"at": "2026-12-01T09:00:00-06:00", "via": "/approve-script"}}
  },
  "ideas": {
    "I-1a2b3c4d": {"text": "...", "handled": "...", "productions": ["P001"]},
    "I-5e6f7a8b": {"text": "...", "handled": "...", "parked": "Not a science question."}
  }
}
```

Codes are sequential (`P001`, `P002`, ...). `script_approval` is `null` until `/approve-script` records it. Read and write it through `media_pipeline.registry.Registry`.

## Production Doc format

`content/productions/P###/production-doc.md`, written once at pickup and never overwritten:

- Title `# P###: <Question>`, then a one-line note that only `/approve-script` approves.
- Sections, each a `## <Name>` heading whose body one stage owns: `Ideas` (quoted), `Research Brief`, `Timed Script`. Later stages add their sections in build-spec order.
- A body still waiting for its stage starts with `_Placeholder:`. A stage replaces the body under its own heading and leaves the rest alone.
- The pipeline writes this doc for the creator to review. It never reads state back from it.
