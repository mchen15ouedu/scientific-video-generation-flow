# 44: Measure the creator's pace before the first script

**What to build:** Timed Scripts are sized to the creator's real speaking pace from the start. Today every check uses the default 150 words/min until the first Narration is measured. Narration is processed after Script Approval, so the first approved script is sized to a pace the creator may not have.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] **A short pace sample before the first script.** When no pace has been measured, the script stage (or the creator's setup) asks for one: about 60 s reading a sample paragraph into the Narration Drop as `pace-sample.*`. The pipeline measures it and writes `speaking-pace.json` with the sample's padding counted the way Narration counts it.
- [ ] **The script stage says which pace it used,** and warns when it is the default.
- [ ] **When a measured pace arrives after approval, say what it changes.** For an approved Timed Script, Narration reports what the new pace means: the Master's real length against 4 to 7 minutes, when the short answer ends against 0:30, and each Short against 60 s. It names render's cut proposals as the way to fix the Master and Shorts, and reopening (spec 37) as the way to fix the opening.
- [ ] **Tests** cover a sample measurement and the post-Narration report for a script that turns out too long.

## Comments

- Found 2026-12-11 on P001's first Narration. The measured pace was 131.1 words/min: 850 words over 389.1 s, counting 0.25 s of room tone on each side of each line, as the clean files keep it.
  - The script was approved at 981 words, sized at 150 words/min (6:32).
  - On the real Narration, the 389 s found plus about 60 s of unmatched lines (spec 43) makes the Master about 7:29.
  - The short answer ends at about 38.1 s (Segment 1, 27.7 s, plus Segment 2, 10.4 s). The opening was read at about 117 words/min.
  - Short 2 (Hook plus Segment 3) runs about 66.6 s, and Short 3 about 65 s.
- Render already refuses a Master over 7 minutes unless the agent proposes cuts. It flags a late short answer for Release Approval.
  - But `script write` now checks at 131.1 words/min, so every reopen or edit of P001 (or P002) must first fit 917 words, a 65-word opening and 131-word Shorts.
  - That is why the creator's three reading-sheet edits weren't folded in: they push the opening from 74 to 80 words, and the script was already over every limit at the measured pace.
