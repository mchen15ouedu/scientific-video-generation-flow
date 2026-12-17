# 41: The creator edits the script's wording directly

**What to build:** Before Script Approval, the creator can edit the script's words in a plain, readable sheet, and the pipeline takes the edits back into the Timed Script. Sources stay on lines whose facts didn't change, new facts get found or flagged, Shots follow the lines, and every check runs again. Today the only way in is the JSON the agent writes. The Production Doc says edits there do nothing, which is right, but leaves the creator no direct way to change a line.

**Blocked by:** None (can start immediately). After Script Approval, editing needs spec 37 (reopen).

**Status:** done 2026-12-17

- [x] **`script sheet P###` writes an edit sheet.** Every Segment heading, then its lines, numbered, each with its Source tags (`[S2, S3]`); then the Hooks; then a Source key. It includes short editing rules: one sentence per line, keep the headings, keep a tag if the fact stays, and the word limits. (Reinterpreted by the creator's decision: no separate sheet. The Production Doc's `## Timed Script` is the one editable copy, and its header gives the rules. See the 2026-12-17 comment.)
- [x] **`script import P### <sheet>` reads the edited sheet back.** (`script import P###` reads the doc's `## Timed Script`.)
  - It lines up each Segment's old and new lines (difflib on words).
  - An unchanged or lightly edited line keeps its ID, Sources and Shot.
  - A new line, or one whose numbers changed, keeps the tag the creator left. An untagged line that states a fact is flagged, and the agent then finds its Source in the Brief or asks.
  - Shots' `lines` lists are remapped. A Shot left with no lines is dropped, and an orphaned line joins the Shot before it.
  - Then the full `script write` checks run, and the doc and reading sheet are regenerated. (The Reading Sheet only exists for an approved Timed Script, so `narration sheet` writes it again after the next Script Approval.)
- [x] **Renamed headings carry over.** They become the Segment titles, and the reordering or deletion of whole Segments is refused with a clear message.
- [x] **It reports what changed:** lines edited, added and removed; any new flags; the new length and cost.
- [x] **The skills use it.** The script skill tells the creator the sheet exists and how to hand edits back, and the approve-script skill reminds them that approving locks the wording.
- [x] **Tests** cover a one-word edit (keeps its Sources and Shot), an added untagged sentence with a number (flagged), a removed line (Shot remapped), and an edit that breaks the 75-word opening limit (refused with the count).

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
- 2026-12-17, built.
  - **The creator's decision:** asked which copy is the one to edit, the creator answered "Production Doc" (2026-12-16). So there is no `script sheet` and no edit sheet. The doc's `## Timed Script` section is the one editable copy, and `script import P###` reads it back. The Reading Sheet stays a generated, read-only print view. The first box is ticked as reinterpreted:
    - The doc already holds what the box asked the sheet to hold: the Segment headings, the numbered lines with their Source tags, the Hooks, and the Source key (the Research Brief's Sources list).
    - The editing rules are in the doc's header: one sentence per line, keep each Segment's heading in its place, keep a tag while the fact stays.
    - The word limits are not written in the header, since they depend on the pace at the time of writing. `script import` refuses an edit past a limit and gives the count.
  - **New ADR 0008**, "The creator edits the script's words in the Production Doc, and the pipeline reads them back". It quotes the creator's answer. ADR 0006 links it. The pipeline still never reads state or approvals from the doc (ADR 0003), only the creator's words, and only on `script import`.
  - **How it works:**
    - New module `script_edits`.
    - `script_edits.read(doc_text)` parses the words the creator edits: Segment titles (`####` headings), numbered lines with Source tags and `_(conjecture)_` marks, Hooks, the questions of Shorts 2 and 3, and Follow-up candidates (with their `_(from ...)_`). It strips the doc's `**[Flagged: ...]**` marks, skips the generated role, intro and Visual lines, and refuses a sentence outside a numbered line. Spec 47 can call it directly.
    - `script_edits.import_edits` checks the Segments: heading numbers must run as in the Timed Script. A missing, extra or reordered Segment is refused, and so is a Segment whose lines are another Segment's (a renumbered swap). A Short without its Hook is refused too.
    - Lines are aligned per Segment by `script_edits._align`: difflib's ratio on normalized words, and the order-keeping pairing with the most alike pairs in all. A pair at least `KEPT` (0.5) alike is the same line.
    - A kept line keeps its fields (Sources, `factual`, `conjecture`, and spec 38's `reveal` once it lands, since fields are copied through `timed_script.FIELDS`). With the same numbers and no tag written, it keeps its Sources. When its numbers changed, it has only the tags written.
    - A new line is a fact when tagged and a conjecture when marked. It joins the Shot before it (the first line, the Shot after it). A Shot left with no lines is dropped.
    - Hooks are kept the same way, or replaced when rewritten. Follow-ups are aligned like lines and keep `drawn_from` unless the creator wrote another.
    - **Line IDs stay places in a Segment.** That is how the Reading Sheet and the Narration report name lines, and Narration, the changed-lines sheet and Graphics reuse match lines by their words. So a kept line keeps its ID unless lines are added or removed before it in its Segment. An edited line's report then gives its old ID as `was`.
    - The new script goes through `script.write`, so every check runs again. A refusal writes nothing and leaves the edits in the doc. `script.write` gained an optional `flag` hook for the extra flags; it marks each flagged line as the record's own flags do.
    - Extra flags: a new line with no tag, unless it ends in `?` (`script_edits.UNTAGGED`), and a kept line with a Source whose new number no claim of its Sources states. The second reuses `adopt.unstated_numbers`, split out of `adopt._number_flags`.
    - A doc with no edits writes nothing.
    - `timed_script.as_script` (moved from `adopt._as_script`) turns a record back into the script JSON. Rebuilding from it keeps every ID. This is the only `timed_script.py` change, kept small for spec 38's merge.
  - **Approved scripts: refused.** `script import` on an approved Timed Script refuses and points to `/reopen-script P###`. It never reopens on its own. ADR 0006 makes reopening a creator-only Gate that Claude never gives on its own judgment, so an import can't imply one. The edits wait in the doc, since a reopen doesn't touch `## Timed Script`. Adopting spoken wording (ADR 0007) stays the only way to change an approved script's words.
  - **The doc header:** `production_doc.header` says approvals are given only in Claude Code, says which part the creator edits, and says everything else, the rest of `## Timed Script` included, is regenerated. It names `script import P###` and `/reopen-script P###`. New docs get it at pickup. `script write` refreshes an older doc's header (`production_doc.refresh_header`), so P001's and P002's docs get it on their next script write.
  - **The record:** no new fields. The output of `script import` has `changed`, `titles`, `lines` (`edited` with `was` when moved, `added`, `removed`), `shots_dropped`, `short_questions`, `follow_ups` (`edited`, `added`, `removed`), `new_flags`, and `before` (`estimated_seconds`, `expected_usd`), beside `script write`'s own output (`estimated_seconds`, `cost`, `flagged`, `pace`, ...).
  - **Skills:** the script skill has a new sub-section, "When the creator edits the words in the doc", under step 5: tell the creator, run `script import`, check every edited and added line against the Brief, never accept or rewrite silently, and never run `script write` over edits not yet imported. The approve-script skill has a step 4: approving locks the wording (reopen or adopt). The reopen-script skill now names `script import`. The adopt refusal before approval now names `script import`.
  - **README:** the module list; "Production Doc format" (the header, and the one thing read back); "Timed Script" gets a new "The creator's edits" bullet. GLOSSARY: the Production Doc entry says its Timed Script section is where the creator edits the words. No new term.
  - **Tests** (`tests/test_script_import.py`, new):
    - a one-word edit keeps the line's ID, Sources and Shot
    - an added untagged sentence with a number is flagged, inline in the doc too, and joins the Shot before it
    - an added sentence with no tag is flagged, but a question isn't
    - a removed line moves its Shot's lines up
    - a Shot left with no lines is dropped, and the new length and cost are reported
    - an edit past the 75-word opening limit is refused with the count, and nothing is written
    - a renamed heading becomes the title
    - moved Segments are refused, renumbered or not, and so is a deleted Segment
    - a changed number keeps only the tag left, and is flagged unless a claim states it
    - Hooks, Short questions and Follow-ups are read back
    - an approved script refuses until the creator reopens it
    - a doc with no edits writes nothing
    - a sentence outside a numbered line is refused, and so are two sentences on one line
    - a new line marked as a conjecture is one
    - the header says what the creator edits, and `script write` brings an older doc's header up to date
  - The fast suite, after merging the integration tip (spec 45): 825 passed, 19 deselected.
  - **For spec 47:** stopping a regeneration (`script write`, an adoption) from overwriting edits not yet imported is left to its stored hash, and so is checking the Reading Sheet against the Timed Script. `script_edits.read` is the function to call. The creator's hand-made sheets in `.scratch/media-pipeline-v1/reading/` are untouched.
