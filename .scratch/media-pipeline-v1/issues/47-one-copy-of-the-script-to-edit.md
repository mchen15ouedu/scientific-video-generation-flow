# 47: One copy of the script's words for the creator to edit

**What to build:** The creator always knows where to change a line. Today P001's lines live in five places the creator can open and edit, plus the record the pipeline actually reads. Nothing says which one counts, edits in some copies are silently ignored or overwritten, and a change the creator meant to make can go missing without anyone noticing until the recording doesn't match.

**Blocked by:** None (can start immediately). Builds on spec 41 (taking edits back into the Timed Script) and spec 37 (reopening an approved script). Spec 39 (adopting spoken wording) covers the case where the recording is the edit.

**Status:** ready-for-agent

The copies of P001's lines on 2026-12-14:

| Copy | Made by | Edits there |
|---|---|---|
| `content/productions/P001/timed-script.json` | `script write` | the only copy the pipeline reads; not meant for the creator |
| `content/productions/P001/production-doc.md`, `## Timed Script` | `script write` | ignored; overwritten on the next write |
| `.scratch/media-pipeline-v1/reading/P001-reading-sheet.md` | the agent, by hand | ignored; overwritten when regenerated |
| `.scratch/media-pipeline-v1/reading/P001-edit-sheet.md` | the agent, by hand | ignored (spec 41's import was never built) |
| `.scratch/media-pipeline-v1/reading/backup/` (2 files) | the agent, to save the creator's edits | ignored |

- [ ] **One editable copy, named everywhere.** The creator edits the script's words in one place. Every stage, skill and sheet says where it is. Spec 41's import reads it back into the Timed Script.
- [ ] **Every other copy is clearly read-only.** Generated copies say at the top that they're generated, that edits there do nothing, and where to edit instead. Or they're not made at all: the reading sheet can be a print view of the editable copy, not a second file.
- [ ] **Nothing the creator typed is lost silently.** Before a generated copy is regenerated, the pipeline checks whether it changed since it was written (for example, a stored hash). If it did, the pipeline stops and shows the changes, never overwriting them.
- [ ] **Recording starts from the script that counts.** Before recording, the reading sheet is checked against the Timed Script, and any difference is listed. After Narration, a line read differently from the script is shown next to the script's wording, so an edit that never landed is caught here, not at render (spec 39).
- [ ] **Sheets live where the creator works.** Not under `.scratch/`, and with no stray backup files beside them. One folder per Production, with one sheet to edit and one to read from at most.
- [ ] **Tests** cover:
  - an edit in a generated copy is refused with directions to the editable copy, never lost
  - regenerating a sheet the creator changed stops and shows the changes
  - a reading sheet that differs from the Timed Script is reported before recording

## Comments

- 2026-12-14, from the creator: "I think the issue is that you made too many copies of the narration lines in different files and I don't know which one to work on."
- What happened on P001 (2026-12-11):
  - Morning, before Script Approval: the creator edited the Production Doc's Timed Script section (12 lines). That works only because the agent copied the edits into the script by hand.
  - Afternoon, after approval: the creator edited the reading sheet and recorded from it. Three Segment 1 edits saved ("Manhattan, New York", "Oh no, that's bad.", "Venice in Italy"). None reached the Timed Script.
  - The creator also meant to change Segment 6, line 3 "Our conjecture: everything underground." to drop "Our conjecture". That edit isn't in any copy, so it likely never saved. They read their own version, Narration reported the line as never read, and render is blocked on it.
  - Adopting their wording now needs a reopen (spec 37). At the measured pace, `script write` also refuses the script as too long (spec 44), so even a two-word change forces cuts.
