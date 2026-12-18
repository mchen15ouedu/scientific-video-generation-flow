# 37: The creator can reopen an approved script at any later stage

**What to build:** Script Approval stops being a one-way lock. Making a video takes many changes, so the creator can reopen an approved Production's Research Brief and Timed Script at any stage before Release Approval, whenever they decide it's needed. The pipeline then works out what the change made stale and rebuilds only that.

**Blocked by:** None (can start immediately). It touches ADR 0003: amend it or write a new ADR.

**Status:** done 2026-12-16

- [x] **A creator-only command reopens.** `/reopen-script P###` (with a CLI `reopen-script` behind it) is a Gate like `/approve-script`: it counts only from the creator, per ADR 0003, never from doc text or tool output.
  - It clears Script Approval and keeps a history entry in the registry (`{"at", "via", "reason"}`), so the Production Doc can say "approved 12-09, reopened 12-10 because ...".
  - It refuses after Release Approval, and once the video is published. Ticket 17 writes that record; until then the refusal guards `release_approval` and `published` and is tested with a hand-made registry.
- [x] **Research and script open again.** After a reopen, `research write` and `script write` work as they do before approval. Re-running research still replaces the Brief and clears the script; a script-only edit keeps the Brief.
- [ ] **Downstream outputs are marked stale, not deleted.** Built except the last half of Cost: reusing already-generated AI Shots waits on ticket 13, which makes AI Shots. Not done. When the new script is approved again, each later stage compares the old and new script and redoes only what changed:
  - **Graphics:** rebuild only chart and map Shots whose Source, lines or direction changed. Source IDs may be renumbered, so match by dataset, not ID.
  - **Narration:** keep the recorded takes of sentences whose text is unchanged. Hand the creator a reading sheet of only the new or changed lines (spec 34).
  - **Renders and Shorts:** re-render whatever uses a changed Segment, Graphic or take.
  - **Cost:** the estimate is recomputed. Already-generated AI Shots whose direction and lines are unchanged are reused, not paid for twice. (The estimate is recomputed by every `script write`. AI Shot reuse: not done, ticket 13.)
- [x] **Status and the doc show it.** `status` and the Production Doc show a reopened Production clearly: which stages are stale and what the creator needs to redo (for example, "record 23 changed lines").
- [x] **Tests** cover reopening before graphics, after graphics, and after narration (unchanged takes kept), and the refusal after release.

## Comments

- From the creator, 2026-12-10, after asking for P001's approved script to be revised: "We might need to fix that part too in the workflow, since making video requires a lot of changes, so even the proven narratives need to be freed up for changes in the later steps, if I think it's needed."
- Today Script Approval lives only in `content/registry.json` (`script_approval`), and `research write` and `script write` refuse once it is set.
- Worked around for P001 on 2026-12-10, at the creator's request: I set P001's `script_approval` and `graphics` to `null` by hand, after backing up the registry to `scratchpad/registry.before-reopen-P001.json`. That left no history of the first approval. The old Graphics section in P001's doc stays until graphics rebuild, and the Battery chart's Source moved from S13 to S1.
- 2026-12-11: reopened P001 by hand a second time, right after the creator approved it, because Graphics showed that one line overstated the data (spec 42). It took five manual steps:
  1. Back up the registry.
  2. Set `script_approval` and `graphics` to null.
  3. Rerun `research write` with the corrected finding. This deleted the Timed Script.
  4. Rerun `script write`.
  5. Ask the creator to approve again.

  Two snags:
  - The doc kept its `## Graphics` section and `graphics.json` from the earlier build, while the registry said there were no graphics. Reopen should mark them stale or remove them.
  - Rewriting the registry from Python on Windows switched it to CRLF line endings, which I had to undo. A real `reopen` command would avoid both.
- 2026-12-14: third hand reopen of P001, at the creator's request ("Yes, reopen"), to adopt their recorded wording (spec 47).
  - Steps: back up to `C:\media_pipeline_data\backups\P001-reopen-2026-12-14\` (the scratchpad backups from the earlier reopens were lost when the scratchpad was cleared), null `script_approval` and `graphics`, then `script write` v8. No research change, so the Brief was kept.
  - The doc again keeps stale `## Narration` and `## Graphics` sections until those stages rerun.
  - At the measured pace, `script write` refused the old script's length, so a four-line wording change also needed 8 sentence cuts (spec 44). A real reopen should say up front when the length rules will force cuts.
- 2026-12-16, built.
  - **The ADR:** a new ADR 0006, "The creator can reopen an approved script until Release Approval", linked from ADR 0003's Consequences. The creator didn't choose between amending 0003 and a new ADR, so the default holds. It quotes the creator's 12-10 request and their 12-16 answer on the copy to edit ("Production Doc"): after a reopen the words are edited in the doc's `## Timed Script`.
  - **How it works:**
    - New module `reopen`. `reopen.reopen` refuses, recording nothing: no Script Approval, a reason that isn't one line, a missing doc or record, and `Production.released` (`release_approval` or `published` set). Otherwise it clears Script Approval (`Registry.reopen_script`), marks each later stage's record stale (`Registry.mark_stale`), copies `timed-script.json` and `research-brief.json` to `content/productions/P###/reopened/<n>/`, marks `scenes.json`, puts a "Don't record from this sheet" banner on the old Reading Sheet, and writes the doc.
    - The Gate is `gates.REOPEN_SCRIPT` ("/reopen-script"), so `reopen-script P### "<why>"` takes `--via chat --quote` through `gates.approval_given`, like an approval. Any clear request from the creator counts. The command is top-level, so no stage skill's pattern matches it.
    - `research write` and `script write` needed no change beyond the refusal text: they check `script_approved`, which the reopen clears. Their refusal before a reopen now names `/reopen-script P###` and ADR 0006.
    - A stale mark is `"stale": <n>` in the stage's record, the reopen whose saved copy it was built from. The stage's next run replaces its record, so the mark clears itself, with no stage change and no clock comparison. A second reopen keeps an older mark.
    - Once approved again, each stage compares the new Timed Script with the saved copy, word by word, ignoring case and punctuation:
      - Graphics: `reopen.unchanged_graphics` matches a chart or map Shot by kind, direction, lines and Source dataset (its link, else its citation), so renumbered Source IDs still match. `graphics plan` marks those `reuse`. `graphics build` lets the spec leave them out and copies their assets, stills and raw data under the new Shot ID (`graphics._reuse`), without fetching or rendering.
      - Narration: takes are found by their words, so `narration process` on the same recordings already keeps the takes of unchanged lines. `reopen.lines_to_record` lists the lines no take in the stale Narration holds. `narration sheet` writes them to `reading-sheet-changed-lines.md` (`reading_sheet.render_changed`), under their Segment headings and line numbers.
      - Scenes, Master and Shorts: `reopen._changed` names the Shots to draw again, the changed Segments, and the Shorts that use a changed Segment or Hook. At approval `reopen.settle` clears the Master's or the Shorts' mark when nothing they use changed.
    - `master.render_inputs` calls `reopen.check_current`: renders and scenes refuse a reopened Timed Script until it is approved again, and stale Narration or Graphics, whose line and Shot IDs may now name other words.
  - **The record:** registry `reopened[]` (`{"at", "via", "quote"?, "reason", "approval"}`), `"stale": <n>` in `graphics`, `narration`, `master`, `shorts` and `scenes.json`, and the future `release_approval` and `published`. `graphics.json` shots gain `"reused": <old Shot ID>`. `status` gains `reopened`, `stale` (per stage: `built_from`, then `reuse`/`rebuild`, `record`/`kept`/`sheet`, `scenes`, `master` or `shorts`) and `redo`.
  - **The doc:** a `## Reopened` section after `## Timed Script` with the history ("Approved 2026-12-09 (/approve-script); reopened 2026-12-10 (/reopen-script) because: ...", then "Approved again ..." or "Waiting for Script Approval"). Each stale stage's section starts with a `> **Stale since the reopen on ...**` note. `approve-script` rewrites it with what to redo, such as "Narration: record 1 changed line (reading-sheet-changed-lines.md, ...)", and prints the same lines. The `## Graphics` section lists "Reused unchanged" graphics.
  - **Skills:** a new creator-only `reopen-script` skill (`disable-model-invocation: true`) with a "When the request comes in chat" section; Claude never reopens on its own judgment. The graphics skill has an "After a reopen" sub-section (leave `reuse` Shots out of the spec) and step 6 passes on `changed_lines`; the narration skill's report says changed lines are expected among the unmatched ones.
  - **README:** a new "Reopen" section; the module list, convention 2, the registry fields, the doc format, and the Research Brief and Timed Script "Records" bullets.
  - **New GLOSSARY term:** **Reopen** (Approval).
  - **Tests** (`tests/test_reopen.py`, new; `tests/test_skills.py`):
    - reopening clears Script Approval and keeps `{"at", "via", "reason", "approval"}`; a chat request keeps the creator's words; chat forms without them, a blank or two-line reason, and no Script Approval are refused, recording nothing
    - refused after Release Approval and once published, on a hand-made registry (ticket 17), with no copy saved
    - before a reopen the brief and script refuse and name `/reopen-script P001`; after it a script-only edit keeps the Brief and recomputes the cost; research run again clears the script
    - reopening before graphics marks nothing stale, and graphics then build every Shot as usual
    - after graphics: they are kept and marked stale in the registry and doc; once approved again only the Shot whose lines changed is fetched and rendered, the two unchanged keep their data, stills and retrieval dates, and the mark and note are gone
    - Sources renumbered by a research rerun still match by dataset; a changed direction is rebuilt
    - after narration: unchanged takes are kept, only the changed line is unmatched, the changed-lines sheet lists only it, and a new recording of it completes the Narration and clears the mark
    - renders refuse until the new Timed Script is approved, then while Narration is stale
    - status names the scenes to redraw, the changed Segments and the Shorts to render; a render nothing changed in is cleared at approval (Master and Shorts records hand-made: rendering isn't what these test)
    - the doc keeps the history across two reopens; the old Reading Sheet gets the stale banner
    - `tests/test_skills.py`: `reopen-script` is creator-only and joins the Gate commands; its skill names ADR 0006 and the command
    - the fast suite: 635 passed, after merging the integration tip dd46e70 (specs 25, 27, 29, 44)
  - **Not built:**
    - AI Shot reuse (box 3, Cost): ticket 13.
    - `render shorts` still renders all three Shorts. `status` names the ones that use a changed Segment or Hook. Skipping the rest would need the old takes kept, and each Narration run rewrites `narration.json`.
    - From the 12-14 comment: a reopen doesn't warn up front when the length rules at the measured pace will force changes. `script write` still says so when it refuses (spec 44's pace messages).
  - **For later:** P001's three hand reopens left no `reopened` history. Its registry is untouched by this work. Spec 39 can build its adopt command on `reopen` (the saved copy and `lines_to_record`).
- 2026-12-17, code review fixed.
  - **Write order:** a reopen saved the registry, then copied the approved Timed Script and Research Brief with `shutil.copyfile`, so a crash in between left `stale: n` pointing at a missing `reopened/<n>`. The copies are now written first, with `files.write_text_atomic` (`reopen.clear_approval`, shared with adopt-wording since 2026-12-18), then the registry. `tests/test_reopen.py` checks that a reopen whose copies can't be written records nothing.
  - **Research after a reopen:** `research write` and `research park` cleared `## Timed Script` even when the doc held the creator's edits not yet imported. They now refuse through spec 47's guard (`script_edits.keep`, `clearing=`): the refusal names each edit, says the research step would clear the Timed Script, points to `script import` and a script-only edit, and writes nothing. This closes spec 47's "Not covered" note. `tests/test_reopen.py` checks both commands.
  - **Messages:** `reopen.check_current` now says why the script is unapproved (the reopen's date and reason), and when every line is in the same recordings it says to make the Narration again first.
  - The reopen-script skill's steps end "Done when ...", like the other Gate skills.
