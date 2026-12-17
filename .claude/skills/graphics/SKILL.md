---
name: graphics
description: Graphics stage. Builds a Production's chart and map Shots from the datasets its Research Brief names, natively in 16:9 and 9:16, right after Script Approval (maps outline basins by their USGS watershed boundaries, never boxes), and records them in the Production Doc, then writes the Reading Sheet the creator records from. Use when asked to build a Production's graphics, charts or maps, and as the step after Script Approval in the morning run.
argument-hint: "[P###]"
allowed-tools: Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline graphics *), Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline narration sheet *), Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline narration check *), Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline status*), Read
---

# Graphics

The CLI fetches the data, lays out every graphic in 16:9 and 9:16, renders a still of each and records it. Your part is the spec: for each chart and map Shot, which data from its Source to fetch and how to show it, or why it can't be built; then checking the stills and the report. Vocabulary is in `GLOSSARY.md`. Run every command from the repo root.

Graphics cost nothing and are built before the Narration exists: each is timed to its Shot's real length only when the Master renders, where it replaces its Segment's title card while its lines are spoken.

## 1. Pick the Productions

If `$ARGUMENTS` is a code such as `P001`, build that one. Otherwise run `C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline status` and take every Production whose `script_approved` is `true` and whose `graphics` is `null`, or whose `stale` holds `graphics` (built before the creator reopened the script). Done when you have a list of codes; if it is empty, report that and stop.

Do steps 2 to 5 for one Production at a time.

## 2. Plan

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline graphics plan P###
```

Exit code 1 means the Production has no Script Approval yet: report it and stop. Otherwise it prints every chart and map Shot (`shots`: its `id`, `kind`, `direction`, the `lines` spoken over it, its `source` from the brief, `estimated_seconds`) and the data `providers`, each with the `fields` a request names, what it serves, `source_link_hosts`, and `source_names` (how the Source must name the dataset). Done when you know, for each Shot, what its Source is and whether a provider serves it.

## 3. Decide each Shot: build or skip

A graphic is built only from its Shot's own Source, and only when that Source is an `agency-dataset` that a provider serves: its `link` is on one of the provider's `source_link_hosts`, and the request fetches the very dataset the Source names (the same monitoring location, station, series or basin), never another one that happens to fit; the build refuses a request whose site, station, HUC or dataset name the Source's citation or link does not carry. Otherwise skip it with a one-line reason the creator can act on ("S1 is a paper; it names no dataset the pipeline can fetch."). A skipped Shot shows its Segment's title card and is flagged for Release Approval.

- **Charts** (`usgs-daily`, `noaa-coops`, `ncei-cag`, `nasa-power`). `type` is `line` for change over time, `bar` to compare one value per year or month (at most 80 bars). `aggregate` summarises: `monthly-mean`, `annual-mean`, `annual-max`, `annual-total` (a month or year missing over a fifth of its values is left out), or `none`. Ask for the span the lines talk about, and no more than the provider serves at once. `y_label` names what is measured ("River flow"); the unit is added from the data. `highlight` (`from`, `to` as YYYY, YYYY-MM or YYYY-MM-DD, and a short `label`) marks a span only when the lines talk about it.
- **Maps** outline basins as basins: by their hydrologic unit codes from the USGS Watershed Boundary Dataset, never a box. `basins` (1 to 6) are drawn bold, each with an optional `label`; `context` (up to 3) are larger units around them, drawn faint, usually the basin's 4-digit parent; `points` (up to 12) are USGS monitoring locations, each with a short `label`. The map is fitted to everything on it, so a context unit far bigger than the basin shrinks the basin: pick context one or two levels up. Find codes with

  ```bash
  C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline graphics basins --name "<words of its name>"
  C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline graphics basins --site <USGS site number>
  ```

  (`--site` gives the unit the site sits in, `huc`, and the larger units around it, `within`). A map's Source must be a USGS dataset.
- **Titles** say plainly what is shown, in at most 70 characters, with no number the data doesn't show and no claim the lines don't make. Every graphic prints its Source's citation and the date its data was retrieved; you never write that line.

Done when every Shot from `plan` is either a graphic or a skip.

### After a reopen

When the creator reopened the Timed Script (ADR 0006) after Graphics were built, `plan` marks each chart and map Shot whose graphic the old build already made with `reuse` (the old Shot's ID): its kind, direction, lines and Source dataset are unchanged, matched across renumbered Source IDs. Leave those Shots out of the spec: `build` keeps their graphics, data and stills without fetching or rendering again. Give an entry only for the Shots without `reuse`, which changed or are new. Give a `reuse` Shot an entry only to build it again on purpose.

## 4. Build

Pipe the spec as JSON to `graphics build`, one entry per chart and map Shot:

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline graphics build P### - <<'EOF'
{"graphics": [
  {"shot": "seg1.shot1", "title": "The lower Mississippi around Vicksburg",
   "map": {"basins": [{"huc": "08060100", "label": "Lower Mississippi-Natchez"}],
           "context": [{"huc": "0806"}],
           "points": [{"site": "07289000", "label": "Vicksburg gauge"}]}},
  {"shot": "seg3.shot1", "title": "The Mississippi's flow at Vicksburg",
   "chart": {"type": "line", "aggregate": "monthly-mean", "y_label": "Monthly mean flow",
             "data": {"provider": "usgs-daily", "site": "07289000", "parameter": "00060",
                      "start": "2015-01-01", "end": "2024-12-31"}}},
  {"shot": "seg5.shot2", "title": "The highest flow each year at Vicksburg",
   "chart": {"type": "bar", "aggregate": "annual-max", "y_label": "Highest daily flow",
             "data": {"provider": "usgs-daily", "site": "07289000", "start": "2010-01-01", "end": "2024-12-31"},
             "highlight": {"from": "2011", "to": "2011", "label": "2011 flood"}}},
  {"shot": "seg6.shot1", "skip": "S1 is a paper; it names no dataset the pipeline can fetch."}
]}
EOF
```

It takes a minute or so: it fetches every dataset, then bundles Remotion once and renders a still of each layout. Exit code 1 means nothing was written: the spec's problems are all listed (fix every one and build again), or a fetch failed (check the request; if the service is down, try again later or skip the Shot saying so). Exit code 0 prints the Shots `built` and `skipped`, a `report` for each chart (step 5), `notes`, the `folder` and the Production `doc`. A note says what the build changed on its own, such as a Source citation's own retrieval date left out of the source line (the line shows the day the data was fetched); pass each note on in your report. Building again replaces every graphic.

## 5. Check the stills

Read every still the doc's `## Graphics` table links (`<shot>.16x9.png` and `<shot>.9x16.png` in the folder). Check each against its Shot's direction and lines: the data says what the lines say, the highlight sits where the lines put it, the basin is the one the lines name, and no text overlaps or runs off the canvas. If one is wrong, fix its entry and build again. Done when every still is right.

### Check what the lines say about the data

The words were approved before anything fetched the data, so check them against it. For each chart, `build`'s `report` (also in `graphics.json` and the doc's `## Graphics`) holds:

- `coverage`: the `first` and `last` period with a value, every stretch with none (`missing`), and every period the 80% rule left out of the chart (`dropped`, with how many values it had).
- `summary`: from the data as the chart plots it, the `low` and `high`, the mean of two `spans` (the first and last 5 years), the `change` between them, and the `trend_per_decade`.
- `checks`: the Shot's lines and its Source's `finding`, already compared with both. `coverage` lists each "every month", "every year", "continuously", "unbroken" or "since YYYY" the data doesn't bear out, with what the data shows. `numbers` lists each quantity quoted, what it was compared with (`data_is`) and whether it `matches` within the number's rounding.

Then check them yourself, because the checks only catch these words:

1. **Coverage words.** Read each line and the `finding` for any claim about how long or how fully the record runs, in any wording. Compare it with `coverage`. A line overstates coverage when it says "every month" and a month is missing, or "since 1856" and the data starts later.
2. **Numbers.** For each change or level a line quotes ("about 50 centimeters higher"), find what the data gives. When a `numbers` entry compares it with the wrong thing (another span than the line means, a level read as a change), work it out from the data the chart plots:

   ```bash
   C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline graphics probe P### - <<'EOF'
   {"data": <the chart's data request>, "aggregate": "<the chart's aggregate>",
    "compare": [{"from": "1856", "to": "1860"}, {"from": "2020", "to": "2024"}],
    "check": ["<the line, word for word>"]}
   EOF
   ```

   It fetches the data again, builds no still and writes nothing. Note any difference beyond the line's rounding (50 is ± 5; 0.5 is ± 0.05).

Never edit the script or the brief. Each line that overstates the data or quotes a number it doesn't give goes in your report (step 6): which line, what it says, and what the data shows. Fixing it needs the creator to reopen the Timed Script (`/reopen-script P###`, ADR 0006). Done when every chart's lines and finding are checked.

## 6. Report

First write each Production's Reading Sheet, the approved script's lines and Hooks with nothing else, for the creator to record from:

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline narration sheet P###
```

It prints the `sheet` path (beside the Production Doc) and the Narration Drop (`drop`), which it creates. Running it again writes the sheet again. After a reopen, while the Narration is stale, it also prints `changed_lines`: the sheet then holds only the lines no kept take holds (`lines`), and `kept` says how many lines keep their takes. Tell the creator to record only those lines, into a new file in the Drop.

Exit code 1 with "Reading Sheet was changed since it was written" means the creator changed the sheet, and writing it again would lose the change. It lists each one beside the Timed Script's words. Pass them on: edits in the sheet do nothing, and a change they want goes in the doc's `## Timed Script` after a reopen. Never delete the sheet yourself to get past it; only the creator decides to drop their changes.

Then check every copy the creator reads from or edits against the Timed Script:

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline narration check P###
```

It prints `ready`, each difference (`differences`: its `copy`, `line`, what the copy `says`, what the Timed Script says as `script`, and a `note`), and `next`. A difference in the `Production Doc` is an edit not yet in the approved Timed Script. Tell the creator each `note` before they record, since the Narration is matched to the Timed Script's words.

Tell the creator, per Production, briefly: each graphic built (Shot, what it shows, its Source), and each Shot skipped with its reason, saying it shows a title card instead and is flagged for Release Approval. Then each line or finding that says more than its data shows (step 5): the line, its words, and what the data shows. The stills are linked in the doc's `## Graphics` section. Then say where the Reading Sheet is (`sheet`), that the Narration waits for their recording in the Drop (`drop`), and that the sheet is a generated copy: the script's words are edited in one place, the doc's `## Timed Script`, not in the sheet. Give any differences `narration check` listed. Done when the creator has the report and the sheet's path.

Never edit the Research Brief, the Timed Script or the doc yourself.
