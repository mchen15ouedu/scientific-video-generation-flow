# 44: Measure the creator's pace before the first script

**What to build:** Timed Scripts are sized to the creator's real speaking pace from the start. Today every check uses the default 150 words/min until the first Narration is measured. Narration is processed after Script Approval, so the first approved script is sized to a pace the creator may not have.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] **A short pace sample before the first script.** When no pace has been measured, the script stage (or the creator's setup) asks for one: about 60 s reading a sample paragraph into the Narration Drop as `pace-sample.*`. The pipeline measures it and writes `speaking-pace.json` with the sample's padding counted the way Narration counts it.
- [x] **The script stage says which pace it used,** and warns when it is the default.
- [x] **When a measured pace arrives after approval, say what it changes.** For an approved Timed Script, Narration reports what the new pace means: the Master's real length against 4 to 7 minutes, when the short answer ends against 0:30, and each Short against 60 s. It names render's cut proposals as the way to fix the Master and Shorts, and reopening (spec 37) as the way to fix the opening.
  - Spec 53 removed render's cut proposals, so the report names Release Approval (accept the length) and reopening (shorten the script and record again) for the Master and Shorts. See the comment below.
- [x] **Tests** cover a sample measurement and the post-Narration report for a script that turns out too long.

## Comments

- Found 2026-12-11 on P001's first Narration. The measured pace was 131.1 words/min: 850 words over 389.1 s, counting 0.25 s of room tone on each side of each line, as the clean files keep it.
  - The script was approved at 981 words, sized at 150 words/min (6:32).
  - On the real Narration, the 389 s found plus about 60 s of unmatched lines (spec 43) makes the Master about 7:29.
  - The short answer ends at about 38.1 s (Segment 1, 27.7 s, plus Segment 2, 10.4 s). The opening was read at about 117 words/min.
  - Short 2 (Hook plus Segment 3) runs about 66.6 s, and Short 3 about 65 s.
- Render already refuses a Master over 7 minutes unless the agent proposes cuts. It flags a late short answer for Release Approval.
  - But `script write` now checks at 131.1 words/min, so every reopen or edit of P001 (or P002) must first fit 917 words, a 65-word opening and 131-word Shorts.
  - That is why the creator's three reading-sheet edits weren't folded in: they push the opening from 74 to 80 words, and the script was already over every limit at the measured pace.
- 2026-12-16, built.
  - **How it works:**
    - **The Pace Sample.** `pace_sample.py` holds the paragraph (`SENTENCES`: 10 plain sentences, 135 words, about a minute at 130 to 150 words a minute, with no numbers or names Whisper might write its own way). `pace_sample.sheet` writes it, with how to record, to `content/pace-sample.md` (`paths.pace_sample_sheet`) and creates the Narration Drop. `pace_sample.recording` finds the newest `pace-sample*` audio file in the Drop.
    - `narration pace-sample` (`narration.measure_pace_sample`) measures it by Narration's own code. `_listen` is split out of `_make` (decode, transcribe or reuse kept words, `verify`), then `takes.choose` finds each sentence's last clean take. Its length is what `_pieces` would cut, sample-exact (`_piece_seconds`, now shared with `_cut_part`): 0.25 s of room tone either side, long silences inside a sentence shortened where the recording is quiet, silence between sentences left out. Nothing is cut or cleaned. Its words are kept in `<data>/pace-sample/transcripts/` (`paths.pace_sample_dir`), so a rerun skips Whisper.
    - It is refused, writing nothing, when fewer than half the sentences are found (`SAMPLE_FOUND_SHARE`) or the pace is outside 60 to 300 words a minute. With no sample in the Drop, it writes the sheet and measures nothing (`measured: false`).
    - **The sample stands in until a Narration is measured** (`estimates.record_sample_pace`). This is my call; the spec didn't say. A whole script read in one session predicts the next Narration better than a minute of a fixed paragraph, so once a Production's Narration is measured, the Narrations' pooled pace is used and the sample is kept but no longer counted. `record_measured_pace` carries the `sample` entry forward.
    - `narration list` shows `pace_sample` (`recording`, and `new` when its sha256 differs from the one measured), so the narration skill picks it up.
    - **The script stage says which pace it used.** `estimates.Pace.basis` says where a pace comes from: "your Narration of P001", "your Pace Sample of 2026-12-16", or "the default pace in <estimates config>". `script prepare` and `script write` print `pace.from` (`script._pace_used`). On the default they add `pace.warning`, which asks for a Pace Sample and names the sheet and the Drop. `prepare` writes the sheet (creating the Drop); `write` writes nothing beyond its records. The script skill has a new sub-section under step 3, "When no pace has been measured": ask the creator for a Pace Sample and stop scripting that Production until it is measured, unless the creator says to go on at the default. Step 5 reports the pace the estimate used.
    - **What a measured pace changes.** `narration.lengths` lays out the real Narration as render does. It uses `timeline.master_seconds` and `timeline.short_answer_end` (what `master.length_flags` uses) and `short_timeline.short_seconds`, none of them edited. It returns the Master against 4:00 to 7:00, when the short answer ends against 0:30, and each Short against 0:30 to 1:00. A line not found yet counts at this Narration's pace, as if read (`not_found_seconds`, as in the 2026-12-11 comment's "plus about 60 s of unmatched lines"). `narration process` prints it as `lengths`. The doc's `## Narration` report ends with `### Length at your pace`: the pace the Timed Script was sized at against the pace it was read at, a table of the checks, and the fixes for anything outside its target.
    - **The fixes named differ from the box's wording.** Spec 53 (2026-12-15, after this spec was written) removed render's cut proposals: nothing is cut after recording (ADR 0005). So for the Master and Shorts the report says render keeps every sentence and flags the length for Release Approval, where the creator can accept it, and that to shorten one the creator reopens the Timed Script (spec 37) and records the changed lines again. For a late short answer it names reopening (spec 37), as the box asks. Spec 37 isn't built yet, so the text names the spec. When it lands, the report can name `/reopen-script`.
    - `short_timeline` imports `narration`, so `narration.lengths` imports it inside the function.
    - **Checked on P001's real records** (read-only, nothing written): `narration.lengths` on the current `narration.json` and `timed-script.json` gives a Master of 473.9 s, a short answer ending at 30.5 s, and Shorts of 35.6, 77.4 and 64.1 s. That matches the 2026-12-15 17:45 Master and Shorts exactly.
  - **The record:**
    - `speaking-pace.json`: a `sample` entry (`recording` {`name`, `sha256`}, `words`, `seconds`, `words_per_minute`, `measured`). With no Narration measured, the top level holds the sample's pace and `productions` is `{}`.
    - `narration.json` is unchanged. `narration process` prints `lengths` (`sized_at`, `read_at`, `master` {`seconds`, `not_found_seconds`, `limits`, `within`}, `short_answer_ends` {`seconds`, `by`, `within`}, `shorts[]` {`id`, `seconds`, `limits`, `within`}).
    - `script prepare` and `script write` print `pace` as {`words_per_minute`, `measured`, `from`, `warning` on the default}. `timed-script.json`'s `pace` is unchanged.
    - `narration list` prints `pace_sample`.
  - **Tests:**
    - `tests/test_pace_sample.py` (new): a sample sets the speaking pace (135 words in 58 s: 139.7 words/min); pauses count as Narration counts them (a 2.1 s silence inside a sentence keeps 0.35 s, 5 s between sentences counts nothing); the sample times Timed Scripts until a Narration is measured, then the Narration's pace takes over and a rerun reuses the kept words; a recording with too little of the paragraph is refused; an implausible pace is refused; `narration list` shows a sample until it is measured; with no sample, the sheet is written and nothing measured.
    - `tests/test_script_stage.py`: `prepare` warns on the default pace, names the sheet and the Drop, and writes the sheet; `write` says which pace timed the script, warns on the default and creates no Drop; `write` names a measured pace (from Narration) with no warning. The two pace tests now check `from`, and that a measured pace writes no sheet.
    - `tests/test_reading_sheet.py`: the `narration list` assertion includes `"pace_sample": None`.
    - `tests/test_narration.py`: a script sized at 150 words/min and read at 95.2 is reported too long (Master 7:53, short answer after 0:30, Shorts 2 and 3 past 1:00) with both fixes; a line not found adds its words at the measured pace to the Master (3.9 s). The test that the next script uses the measured pace also checks `from`.
    - the fast suite: 564 passed
  - **New terms:** Pace Sample, in GLOSSARY's Scripting section.
  - **Left for the creator:** recording a real Pace Sample. It isn't needed now. `content/speaking-pace.json` already holds P001's Narration (118.3 words/min since spec 52's rerun), and a measured Narration takes precedence over a sample. The sample is there for a fresh setup, or if the creator wants to check their pace again: `narration pace-sample` writes the sheet.
