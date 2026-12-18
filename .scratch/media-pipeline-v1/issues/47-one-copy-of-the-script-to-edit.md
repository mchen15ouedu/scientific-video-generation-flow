# 47: One copy of the script's words for the creator to edit

**What to build:** The creator always knows where to change a line. Today P001's lines live in five places the creator can open and edit, plus the record the pipeline actually reads. Nothing says which one counts, edits in some copies are silently ignored or overwritten, and a change the creator meant to make can go missing without anyone noticing until the recording doesn't match.

**Blocked by:** None (can start immediately). Builds on spec 41 (taking edits back into the Timed Script) and spec 37 (reopening an approved script). Spec 39 (adopting spoken wording) covers the case where the recording is the edit.

**Status:** done 2026-12-17

The copies of P001's lines on 2026-12-14:

| Copy | Made by | Edits there |
|---|---|---|
| `content/productions/P001/timed-script.json` | `script write` | the only copy the pipeline reads; not meant for the creator |
| `content/productions/P001/production-doc.md`, `## Timed Script` | `script write` | ignored; overwritten on the next write |
| `.scratch/media-pipeline-v1/reading/P001-reading-sheet.md` | the agent, by hand | ignored; overwritten when regenerated |
| `.scratch/media-pipeline-v1/reading/P001-edit-sheet.md` | the agent, by hand | ignored (spec 41's import was never built) |
| `.scratch/media-pipeline-v1/reading/backup/` (2 files) | the agent, to save the creator's edits | ignored |

- [x] **One editable copy, named everywhere.** The creator edits the script's words in one place. Every stage, skill and sheet says where it is. Spec 41's import reads it back into the Timed Script. (The creator's answer: the Production Doc's `## Timed Script`.)
- [x] **Every other copy is clearly read-only.** Generated copies say at the top that they're generated, that edits there do nothing, and where to edit instead. Or they're not made at all: the reading sheet can be a print view of the editable copy, not a second file.
- [x] **Nothing the creator typed is lost silently.** Before a generated copy is regenerated, the pipeline checks whether it changed since it was written (for example, a stored hash). If it did, the pipeline stops and shows the changes, never overwriting them.
- [x] **Recording starts from the script that counts.** Before recording, the reading sheet is checked against the Timed Script, and any difference is listed. After Narration, a line read differently from the script is shown next to the script's wording, so an edit that never landed is caught here, not at render (spec 39).
- [x] **Sheets live where the creator works.** Not under `.scratch/`, and with no stray backup files beside them. One folder per Production, with one sheet to edit and one to read from at most. Not done. The pipeline side is built (one folder, `content/productions/P###/`, with the doc to edit and `reading-sheet.md` to read from, and no backups), but the hand-made sheets and backups under `.scratch/media-pipeline-v1/reading/` are still there. They are the creator's untracked files and hold their edits, so moving or removing them waits for the creator's OK. See the 2026-12-17 comment for what would go where.
- [x] **Tests** cover:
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
- 2026-12-17, built.
  - **The creator's decision** (2026-12-16), asked which copy is the one to edit: "Production Doc". So the one editable copy is the doc's `## Timed Script`, which spec 41's `script import` reads back. The Reading Sheet is a generated, read-only print view. No edit sheet is made.
  - **Named everywhere:**
    - The doc's note (`production_doc.header`) calls `## Timed Script` "the one place they are edited", says writing it again stops rather than lose a change, and that the Reading Sheet is a generated copy where edits do nothing. `script write` and now an adoption bring an older doc's note up to date, so P001's doc gets it on its next adoption.
    - The Reading Sheet's header says it is generated, that edits there do nothing, that the words are edited in one place (the doc's `## Timed Script`), and to ask for `narration check P###` before recording.
    - Skills: script (`script write` refuses over edits; what to do with a line typed in generated text), approve-script, adopt-wording (its refusal), graphics (step 6 runs `narration check` after `narration sheet`, and passes on a refused sheet without deleting it), narration (new step 4, "Before the creator records"; spoken wording catches an edit read from the sheet). README, GLOSSARY (Reading Sheet), ADR 0008 (a dated line) and ADR 0006 (one sheet).
    - `timed-script.json` stays the pipeline's record, not a copy for the creator. It carries no note, since JSON has no place for one; README names it as the record.
  - **Read-only copies, and one sheet to read from.** The changed-lines sheet after a reopen is gone as a second file: while lines wait to be recorded again, `reading-sheet.md` itself holds only those lines, and the next `narration sheet` once they are recorded brings the whole script back. `paths.changed_lines_sheet` is removed. `narration sheet`'s `changed_lines.sheet` now names `reading-sheet.md`.
  - **How it works:**
    - New module `copies`: the stored hash of each generated copy, in `content/productions/P###/copies.json`. `copies.remember` stores the sha256 of the text and of each line as written. `copies.changes` compares a copy with it and returns the lines typed there that the new text lacks, and the lines removed there that the new text brings back. Lines are compared without the spaces around them, and blank lines are skipped, so a line ending changed by an editor or OneDrive is not an edit.
    - The doc: `script_edits.keep` runs before every write of `## Timed Script` (`script write`, `script import`, an adoption). It refuses, writing nothing, when the doc holds words the Timed Script doesn't (`script_edits.pending`, built on spec 41's `_Edit`: lines edited, added or removed, titles, Source tags, conjecture and Reveal marks (spec 38), Short questions, Follow-up candidates), or lines typed in or removed from the generated text around them (`copies.changes`, `script_edits.is_words`). Each change is listed as "Segment 5, line 2: the doc says ...; the Timed Script says ...". It says what to do: `script import` first, or before an approved script a reopen. `script import` reads the words, so only changes around them stop it; an import with no word edits still reports those instead of "no edits". A doc written before hashes were stored (P001, P002) is checked by its words. A section still holding its placeholder (a doc recreated by `pickup apply`) holds nothing typed.
    - `script.write` and `adopt.adopt` import `script_edits` inside the function, since it imports both (as narration.py does for short_timeline).
    - The sheet: `reading_sheet.prepare` does every check before anything is written and returns the function that writes. When the sheet changed since it was written, and the new sheet would lose a line typed there or bring back one removed, it refuses and shows each one beside the Timed Script's words, says edits there do nothing and where to edit, and that deleting the sheet drops the changes. A change already in the Timed Script doesn't stop it (the P001 case: a sheet edit adopted, or imported after a reopen). The stale banner a reopen puts on top is not a change (`reopen.without_banner`).
    - An adoption checks the doc and the sheet before it writes anything (the in-memory registry and the new record go to `reading_sheet.prepare`; `reopen.lines_to_record` takes an unwritten record).
    - Before recording: `narration check P###` (`script_edits.check`) lists every difference between the Timed Script and the sheet (`reading_sheet.differences`: a line in other words, left out, or added; a sheet from before a reopen) or the doc (`pending`), with `ready` and `next`.
    - After Narration, spec 39's report is reused, as planned: a line read differently is listed in "Spoken wording you can adopt" beside the script's words.
  - **The record:** new `copies.json` (`schema` 1, `copies` by name: `written`, `sha256`, `lines`). New command output: `narration check` gives `code`, `sheet`, `ready`, `differences` (`copy`, `line`, `says`, `script`, `note`) and `next`.
  - **Tests** (`tests/test_one_editable_copy.py`, new):
    - `script write` over words not yet imported stops, shows each edit beside the Timed Script's words, names `script import`, and writes nothing; so does a changed Source tag, a removed line or a removed Reveal mark
    - a line typed in the generated text (a Visual) stops both `script write` and `script import`
    - once imported, writing again goes ahead; a doc with no stored hash is still checked by its words; a doc recreated by `pickup apply` is filled again
    - the doc's note names the one place to edit, and the Reading Sheet as a generated copy; the sheet's header says it is generated, names the one place to edit and `narration check`
    - writing the sheet again over the creator's change stops, shows it beside the Timed Script's words, and leaves the sheet as it is; once the change is in the Timed Script (reopen, doc edit, import, approval) it is written again; a deleted sheet is written again
    - an adoption over doc edits stops with the reopen route and writes nothing; adopting words typed on the sheet and then said writes the sheet again; adopting while the sheet holds other changes writes nothing
    - an adoption brings an older doc's note up to date
    - before recording, a sheet that differs from the Timed Script (a changed line, a missing line), a doc edit the approved script lacks, a sheet from before a reopen, and no sheet yet are each reported
    - changed: `tests/test_reading_sheet.py` (a rerun over a hand-edited sheet now stops instead of rewriting it) and `tests/test_reopen.py` (the lines to record again are in `reading-sheet.md`, the only sheet)
  - The fast suite, after merging the integration tip (specs 33 and 38; spec 38's Reveal mark is now reported among the doc's edits too): 894 passed, 19 deselected.
  - **Left for the creator: the hand-made sheets.** `.scratch/media-pipeline-v1/reading/` is untouched. With the creator's OK:
    - `P001-reading-sheet.md` (their three Segment 1 edits) and `backup/P001-reading-sheet.creator-edited-2026-12-11.md`: once the creator confirms their edits are in P001's Timed Script, remove them, and `narration sheet P001` writes `content/productions/P001/reading-sheet.md`. A read-only look on 2026-12-17: "Manhattan, New York" and "Oh no, that's bad." are in P001's timed-script.json; "Venice in Italy" reads "Venice, Italy," there.
    - `P002-reading-sheet.md`: remove; `narration sheet P002` writes `content/productions/P002/reading-sheet.md`.
    - `P001-edit-sheet.md`: remove. It was never used, and no edit sheet is made now.
    - `backup/P001-production-doc.creator-edited-2026-12-11.md`: its edits were folded in by hand on 2026-12-11 (spec 41); remove.
    - Nothing moves into `content/`: the pipeline writes each Production's one sheet there.
  - **Not covered:** `research write` and `research park` after a reopen still clear the Timed Script and put the placeholder in `## Timed Script`, so doc edits not yet imported go with it. That is a removal of the script, not a rewrite of a copy, and is left as a follow-up.
  - No new GLOSSARY term. The Reading Sheet entry now says it holds only the lines to record again after a reopen, and that it is the one sheet to read from.
- 2026-12-17, code review fixed.
  - **Found:** "Before recording, the reading sheet is checked against the Timed Script" was only a skill step. `narration process` never ran the check, and `approve-script` approved while the doc held edits not yet imported.
  - **Changed:**
    - `approve-script` refuses while the doc's `## Timed Script` holds edits the Timed Script doesn't have, naming each, pointing to `script import`, and writing nothing (`script_edits.check_imported`).
    - `narration process` runs `script_edits.check`, as `narration check` does. Its output and `narration.json` carry `differences`, and the report lists them under "### Copies that differ from the Timed Script".
    - An adoption no longer writes the Reading Sheet again (spec 39, 2026-12-18): it puts the stale banner over it, so it no longer refuses over the sheet's edits, and loses none.
  - README, the narration and approve-script skills say so.
  - **Tests:** `tests/test_one_editable_copy.py`: approval refused over doc edits, then given after `script import`; process lists what check lists; an adoption keeps the sheet's edits under the banner; the sheet typed and said shows the adopted words once approved.
- 2026-12-17, later: the "Not covered" note is closed. `research write` and `research park` now refuse to clear a script whose doc holds edits not yet imported (spec 37, 2026-12-17).
- 2026-12-18, the creator said "Delete the old reading sheets". The 5 hand-made files under `.scratch/media-pipeline-v1/reading/` (the P001 and P002 reading sheets, the P001 edit sheet, and the 2 backups) were moved to the Recycle Bin. First `narration sheet P002` wrote P002's generated sheet to `content/productions/P002/reading-sheet.md`; it holds every script line the old P002 sheet had, and only the recording tips differ. Each Production's sheets now live only in `content/productions/P###/`, so the box is ticked.
