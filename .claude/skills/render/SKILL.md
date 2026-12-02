---
name: render
description: Render stage. Renders a Production's Master and its 3 Shorts with Remotion from its approved Timed Script and clean Narration (a title card per Segment in the brand style, the creator's music under the voice, dipping while they speak; each Short natively in 9:16, opening with its Hook, with burned-in captions), proposes whole sentences to cut when the Master runs past 7 minutes or a Short past 60 seconds, and records them in the Production Doc. Use when asked to render a Master or Shorts or add a Production's music track, and as the step after Narration once the creator has chosen music.
argument-hint: "[P###] [music file]"
allowed-tools: Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline render *), Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline status*), Read
---

# Render

The CLI lays out the Master's timeline from the Timed Script and the Narration, levels the music, renders with Remotion and records the result. Your part is the music handoff, choosing sentences to cut when the Master runs long, and the report. Vocabulary is in `GLOSSARY.md`. Run every command from the repo root.

## 1. Music

The creator chooses the music; you never pick or download a track. Each Production's track lives in the Music Drop, `C:\media_pipeline_data\music-drop\`, named after the Production (`P001-calm-river.mp3`; any common audio type). The newest file named after the Production is the one used.

- If the creator named a file (a path), put it in the Music Drop:

  ```bash
  C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline render music P### "<path to the track>"
  ```

- If they named a track only by its title, ask them to download it and drop it in the Music Drop, or give you its path.

Done when the track is in the Music Drop, or you have asked the creator for it and stopped.

## 2. Plan

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline render plan P###
```

Exit code 1 means the Production is not ready (no Narration yet, or lines missing from it): report the error and stop. Otherwise it prints the Master's length in `seconds`, its `music` (`null`: no track yet, so go back to step 1), the brand `style` its title cards use, `over_by`, the seconds past 7:00, `flags` (a Master under 4:00, or a short answer ending after 30 s on the real Narration: each rendered anyway and flagged for Release Approval), and `graphics`: the chart and map Shots whose graphics replace their Segments' title cards (`shots`) and those that will show a title card (`title_cards`). If `graphics.built` is `false` while `title_cards` lists Shots, build the graphics first with the /graphics skill, then plan again.

## 3. Cuts, only when `over_by` is above 0

A Master runs at most 7 minutes. Propose whole sentences to cut from `cut_candidates` (each a `line` ID, its `text` and `seconds`; the Question, the short answer and every Segment's first sentence are never candidates). Choose the fewest sentences whose `seconds` add up to at least `over_by`, and cut what the viewer misses least: a repeated detail, a second example of the same point, an aside. Keep each Segment's analogy, the closing takeaway, and any sentence the Segment's point rests on. The CLI refuses a cut the Master does not need, so stop adding once there is enough. Done when you have a list of line IDs.

## 4. Render

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline render master P### --cut seg3.l12 --cut seg4.l5
```

(no `--cut` when nothing needs cutting). It takes minutes, about as long as the Master runs; the first run also installs Remotion and its headless Chrome under `C:\media_pipeline_data\remotion`. Run it in the background and wait for it rather than letting a 10-minute tool timeout cut it off.

Exit code 1 means nothing was recorded: report the error. If the render passed its memory limit, run it again with `--concurrency 2`. If the cuts were refused, the message says why: fix the list and run it again.

Exit code 0 prints JSON: the Master's `file`, its length in `seconds`, the `music`, the `cuts`, `flags`, `peak_memory_gb`, and the Production `doc`.

## 5. Report

Tell the creator, per Production, briefly: where the Master is and how long it runs, the title-card style and the music used, which chart and map Shots show a title card instead of a graphic, every cut sentence, quoted, saying it is flagged for Release Approval (the creator decides there; to keep one, the Master is rendered again with other sentences cut), and every flag (a Master under 4:00, a short answer ending after 30 s), also waiting for Release Approval. The full record is in the doc's `## Master` section.

## 6. Shorts

After the Master, render the Production's 3 Shorts. Each is built natively in 9:16 from its Segments (never cropped from the Master): its recorded Hook over a card asking the Short's question, then its Segments' Narration under their Shots, with burned-in captions and the same music. A Shot without a 9:16 layout shows a 9:16 title card.

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline render shorts-plan P###
```

Exit code 1 means the Production is not ready (no Narration yet, or a line or Hook missing from it): report the error and stop. Otherwise it prints each Short's `segments`, `question`, `hook` and length in `seconds`, and `over_by`, the seconds past 60.

For each Short whose `over_by` is above 0, propose whole sentences to cut from its `cut_candidates`, as in step 3: the fewest whose `seconds` add up to at least its `over_by`, cutting what the viewer misses least, and keeping what answers the Short's `question`. A cut is only taken out of its Short; the Master keeps it. A Short past 60 s with no candidates (the Question and the short answer are never cut) is rendered as it is and flagged.

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline render shorts P### --cut seg4.l5 --cut seg4.l6
```

(no `--cut` when no Short runs past 60 s). It takes a few minutes; run it in the background and wait for it. Exit code 1 means nothing was recorded: report the error, fix the cuts if they were refused, or retry with `--concurrency 2` if memory ran short. Exit code 0 prints JSON: each Short's `file`, `seconds`, `cuts` and `flags`, `peak_memory_gb`, and the Production `doc`.

Tell the creator where the 3 Shorts are and how long each runs, every cut sentence, quoted, and every flag (a Short under 30 s or past 60 s), each waiting for Release Approval. The full record is in the doc's `## Shorts` section.

Never edit the Timed Script, the Narration, the brand file or the doc yourself. A 9:16 layout check (`--layout 9:16`) is only for when the creator asks for one; it records nothing.
