# 41: The creator edits the script's wording directly

**What to build:** Before Script Approval, the creator can edit the script's words in a plain, readable sheet, and the pipeline takes the edits back into the Timed Script. Sources stay on lines whose facts didn't change, new facts get found or flagged, Shots follow the lines, and every check runs again. Today the only way in is the JSON the agent writes. The Production Doc says edits there do nothing, which is right, but leaves the creator no direct way to change a line.

**Blocked by:** None (can start immediately). After Script Approval, editing needs spec 37 (reopen).

**Status:** ready-for-agent

- [ ] **`script sheet P###` writes an edit sheet.** Every Segment heading, then its lines, numbered, each with its Source tags (`[S2, S3]`); then the Hooks; then a Source key. It includes short editing rules: one sentence per line, keep the headings, keep a tag if the fact stays, and the word limits.
- [ ] **`script import P### <sheet>` reads the edited sheet back.**
  - It lines up each Segment's old and new lines (difflib on words).
  - An unchanged or lightly edited line keeps its ID, Sources and Shot.
  - A new line, or one whose numbers changed, keeps the tag the creator left. An untagged line that states a fact is flagged, and the agent then finds its Source in the Brief or asks.
  - Shots' `lines` lists are remapped. A Shot left with no lines is dropped, and an orphaned line joins the Shot before it.
  - Then the full `script write` checks run, and the doc and reading sheet are regenerated.
- [ ] **Renamed headings carry over.** They become the Segment titles, and the reordering or deletion of whole Segments is refused with a clear message.
- [ ] **It reports what changed:** lines edited, added and removed; any new flags; the new length and cost.
- [ ] **The skills use it.** The script skill tells the creator the sheet exists and how to hand edits back, and the approve-script skill reminds them that approving locks the wording.
- [ ] **Tests** cover a one-word edit (keeps its Sources and Shot), an added untagged sentence with a number (flagged), a removed line (Shot remapped), and an edit that breaks the 75-word opening limit (refused with the count).

## Comments

- From the creator, 2026-12-10, before approving P001: they'll edit lines themselves "so the subtitle will align on the video". Captions use the script's words (`captions.py`), so the script has to say exactly what is recorded. See spec 39 for ad-libs after recording.
- Worked around for P001 with a hand-made edit sheet: `.scratch/media-pipeline-v1/reading/P001-edit-sheet.md`. Claude folds the creator's changes back by hand and re-runs `script write`.
- 2026-12-11: the creator didn't use the edit sheet. They edited the Production Doc's `## Timed Script` section directly: 12 lines (wording, two Hooks and Follow-ups, and two sentences on one line). So **the doc is where creators naturally edit.**
  - `script import` should read the doc's Timed Script section as well as the edit sheet.
  - Until it can, the doc's header must say plainly that hand edits are overwritten by the next `script write`. It now only says that writing "approved" there does nothing.
  - Recovered by hand: I backed up the edited doc, rebuilt the as-written doc with `research_brief.render` and `timed_script.render`, diffed the two, reviewed each edit, and folded them into the script input. Backup: `.scratch/media-pipeline-v1/reading/backup/P001-production-doc.creator-edited-2026-12-11.md`.
  - The review step matters. Of 12 edits, 7 went in as written and 5 needed a fix:
    - a superlative with no Source ("one of the largest underground urban system")
    - a material our Sources don't support (Venice "stone"; it's wood and brick)
    - a conjecture that read as a false fact about today ("In a city of tunnels, that water would never leave")
    - two sentences on one line
    - an ambiguous Hook
  - Grammar was also fixed in two lines. `script import` should surface these same kinds of problems for the creator, not silently accept or silently rewrite them.
- 2026-12-11, later: after Script Approval, the creator edited the **reading sheet** and then recorded from it. That makes three places they've edited: the Production Doc, the reading sheet, and (offered but unused) the edit sheet. The pipeline should take edits back from whichever sheet the creator touched.
  - This round was three lines in Segment 1, two words each: "Manhattan, New York", "Oh no, that's bad", "Venice in Italy". All were fine as written.
  - Regenerating the sheets would have overwritten the edits, so I backed the sheet up first (`reading/backup/P001-reading-sheet.creator-edited-2026-12-11.md`).
  - Edits after approval also need spec 37 (reopen).
