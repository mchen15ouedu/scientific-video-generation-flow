# 37: The creator can reopen an approved script at any later stage

**What to build:** Script Approval stops being a one-way lock. Making a video takes many changes, so the creator can reopen an approved Production's Research Brief and Timed Script at any stage before Release Approval, whenever they decide it's needed. The pipeline then works out what the change made stale and rebuilds only that.

**Blocked by:** None (can start immediately). It touches ADR 0003: amend it or write a new ADR.

**Status:** ready-for-agent

- [ ] **A creator-only command reopens.** `/reopen-script P###` (with a CLI `reopen-script` behind it) is a Gate like `/approve-script`: it counts only from the creator, per ADR 0003, never from doc text or tool output.
  - It clears Script Approval and keeps a history entry in the registry (`{"at", "via", "reason"}`), so the Production Doc can say "approved 12-09, reopened 12-10 because ...".
  - It refuses after Release Approval, and once the video is published.
- [ ] **Research and script open again.** After a reopen, `research write` and `script write` work as they do before approval. Re-running research still replaces the Brief and clears the script; a script-only edit keeps the Brief.
- [ ] **Downstream outputs are marked stale, not deleted.** When the new script is approved again, each later stage compares the old and new script and redoes only what changed:
  - **Graphics:** rebuild only chart and map Shots whose Source, lines or direction changed. Source IDs may be renumbered, so match by dataset, not ID.
  - **Narration:** keep the recorded takes of sentences whose text is unchanged. Hand the creator a reading sheet of only the new or changed lines (spec 34).
  - **Renders and Shorts:** re-render whatever uses a changed Segment, Graphic or take.
  - **Cost:** the estimate is recomputed. Already-generated AI Shots whose direction and lines are unchanged are reused, not paid for twice.
- [ ] **Status and the doc show it.** `status` and the Production Doc show a reopened Production clearly: which stages are stale and what the creator needs to redo (for example, "record 23 changed lines").
- [ ] **Tests** cover reopening before graphics, after graphics, and after narration (unchanged takes kept), and the refusal after release.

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
