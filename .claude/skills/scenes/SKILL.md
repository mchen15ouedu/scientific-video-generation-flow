---
name: scenes
description: Scenes stage. Draws and animates every Shot of a Production as a flat cartoon scene in Remotion (one look for the channel, natively in 16:9 and, for Shots in a Short, 9:16), each moving on the words spoken over it, checks every scene's stills, and records them in the Production Doc. Use when asked to draw, animate or write a Production's scenes or Shots, and as the step after Narration and before render in the morning run.
argument-hint: "[P###]"
allowed-tools: Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline scenes *), Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline status*), Read
---

# Scenes

Every Shot is drawn and animated (spec 50): you write each scene as a small Remotion component with the drawing kit, and the CLI type-checks it, renders its stills and records it. The Master and Shorts then draw each checked scene over its Shot, moving on the creator's words. Vocabulary is in `GLOSSARY.md`. Run every command from the repo root.

Scenes come after the Narration, because they move on its words, and before render. A chart or map Shot with a graphic (the /graphics skill) keeps its graphic and needs no scene. A Shot with neither shows its Segment's title card and is flagged for Release Approval.

## 1. Pick the Productions

If `$ARGUMENTS` is a code such as `P001`, draw that one. Otherwise run `C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline status` and take every Production with Narration (`narration` is not `null`) and no Master yet. Done when you have a list of codes; if it is empty, report that and stop.

Do steps 2 to 5 for one Production at a time.

## 2. Plan

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline scenes plan P###
```

Exit code 1 means the Production has no Narration yet, or lines are missing from it: report it and stop. Otherwise it prints the `kit` (the guide to writing a scene), the worked `example`, the `folder` scenes go in, the chart and map Shots drawn by `graphics` instead, any `unknown_files` (scene files named after no Shot, to remove), and each Shot to draw (`shots`):

- `id`, `segment`, `title`, `kind`, its visual `direction` and its `lines`,
- `seconds` on screen in the Master, and `words`: each word spoken over it, as written, with its `start` and `end` in seconds from the Shot's start,
- `layouts`: `16:9`, and `9:16` too when the Shot is in a Short (`short`),
- the `file` to write and whether it is `written`.

Read the kit's guide (`kit`) and the example in full before writing the first scene. Done when you know every Shot to draw.

## 3. Write the scenes

Write one scene per Shot to its `file`, following the kit's guide:

- Show what the direction asks for, as a simple cartoon in the kit's look. A Shot whose kind is `stock` or `ai` is drawn too: draw the place or thing the direction names, never a photo.
- Time every change to a word in the Shot's `words` with `s.at('word', fallback)`, the fallback being that word's `start` from the plan.
- Lay out both canvases when `layouts` has `9:16`: in a Short, labels and key shapes stay between `s.safe.top` and `s.safe.bottom`, clear of the captions and the phone's buttons.
- Draw only what the lines and their Sources say: no invented numbers or places; mark stretched sizes `NotToScale`.
- Make neighbouring Shots differ in what they show and how they move.

When there are many Shots, write them in batches by Segment (agents may write a Segment each, given the kit's guide, the example, and their Shots from the plan). Done when every Shot in `shots` has its file.

## 4. Check

```bash
C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline scenes check P###
```

It takes a few minutes: it installs the scenes in the Remotion working copy, type-checks them, then bundles once and renders 3 stills of each scene on every canvas its Shot needs. Exit code 1 means nothing was recorded. The error says why:

- a scene file can't be used (named after no Shot, no default export, an import other than the kit, React and Remotion, or a Shot with a graphic);
- a TypeScript error, with its file and line;
- Remotion failed (the log's last lines name the error; the still being rendered when it failed is the line after the last one the log lists);
- a still shows one flat colour, so the scene drew nothing at that moment.

Fix every problem and check again. Exit code 0 prints the `scenes` checked, the Shots left showing `title_cards`, the `stills` folder and the Production `doc`.

## 5. Look at the stills

Read every still the doc's `## Scenes` table links (`<shot>.16x9.1.png` to `.3.png`, and `.9x16.` for Shots in a Short). Check each against its Shot's direction and lines:

- it shows what the line says at that moment;
- nothing runs off the canvas or overlaps;
- in 9:16, no text sits in the caption band (around 58 to 75% down) or under the phone's buttons;
- it stays in the one look.

If one is wrong, fix its scene and check again: a scene changed after its check is refused at render until it is checked again, and so is every scene once the Narration is processed again (its stills showed the old timing). Done when every still is right.

## 6. Report

Tell the creator, per Production, briefly: how many Shots are drawn, any Shot still showing a title card (flagged for Release Approval) and why, and that the stills are linked in the doc's `## Scenes` section. The Master and Shorts show the scenes the next time they render (the /render skill).

Never edit the Timed Script, the Narration or the doc yourself.
