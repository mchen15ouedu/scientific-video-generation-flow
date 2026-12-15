# 39: Adopt the creator's spoken wording after Narration

**What to build:** The creator can ad-lib a little while recording. After Narration, the pipeline shows every line where what was said differs from the Timed Script and offers to adopt the spoken wording into the script. Captions, the Production Doc and the transcript then match the audio, and any new fact or number is checked against the Sources before the script takes it.

**Blocked by:** Spec 37 (reopen an approved script), since adopting changes an approved Timed Script.

**Status:** ready-for-agent

- [ ] **Narration reports the differences.** The Narration report lists, for each kept take, the scripted text next to what Whisper heard, highlighting the added, dropped and swapped words. Whisper's known spelling quirks are ignored: numbers, names, "10-fold" for "tenfold".
- [ ] **Extra sentences are found too.** Speech between matched takes is transcribed and listed as "said but not scripted", so the creator knows it was cut and can choose to add it as a new line.
- [ ] **The creator adopts by command.** `narration adopt P### <line ids>` (or a skill step) rewrites those lines in the Timed Script to the spoken words:
  - it re-runs the `script write` checks, so a new number without a Source is flagged;
  - captions are rebuilt from the new text;
  - only the creator's command adopts, never an automatic step, since it changes an approved script.
- [ ] **The thresholds are explained.** The reading sheet and the Narration report say in plain words how much ad-libbing a clean take allows: about 1 word in 10, a 75% match, a take at most 25% longer than its line.
- [ ] **Tests** cover a take with one extra word (clean, offered for adoption), an extra sentence between lines (listed, not cut in), and an adopted line carrying a new number (flagged).

## Comments

- From the creator, 2026-12-10, before recording P001: "If I add a few words here and there not strictly on the script, would that be ok? Or should I edit them manually?"
- How it works today:
  - `takes.py` keeps a take as clean with up to about 1 word in 10 added, dropped or unsure. Below a 0.75 match, or beyond 1.25× the line's words, the line is reported missing.
  - Speech between matched lines is never cut into the video.
  - `captions.py` uses the Timed Script's words, not the transcript, so ad-libbed words are heard but not captioned.
  - The advice given: make real edits before Script Approval; small ad-libs while recording are fine.
- 2026-12-11: the creator's reading-sheet edits put P001's opening plus short answer at 80 words. At the default 150 words/min, the 30-second check allows 75, so `script write` would refuse wording that was already recorded.
  - The check scales with the measured pace, and only Narration measures it, so I ran Narration first on the approved script. The three edited lines were then expected to come out unclean.
  - Adopting spoken wording should order this itself: measure first, then check the 30-second rule against the measured time of the real Narration, not the estimate.
