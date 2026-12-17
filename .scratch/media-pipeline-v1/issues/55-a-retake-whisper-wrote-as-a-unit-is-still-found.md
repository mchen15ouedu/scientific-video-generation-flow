# 55: A retake is found even when Whisper writes its numbers and units its own way

**What to build:** When the creator records a line again, Narration uses the new reading if the line's own text aligns to it, even when Whisper wrote "million cubic meters" as "m3" and squeezed the number's time.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] **Find out exactly why the new take lost.** Found by reading the code path with P001's saved transcript. The likely cause below was not it: see the last comment.
  - The likely cause, not yet confirmed: Whisper squeezed "110 m3 of celsius" into 16.4–17.3 s, while the creator actually spoke until 19.3 s.
  - So the aligner check (`takes._verify`) would have aligned the line's text into a span about 2 s too short. The take failed the check, and the old clean take won.
  - Spec 51 widens a take's edges by aligning the spelled-out text, but only for a take that was already chosen.
- [x] **Read Whisper's units as words.**
  - `takes.UNITS` maps mm, cm, km, ft and kg, but not "m3" or "m³" (cubic meters), "m2" or "m²" (square meters), or "km2".
  - A number followed by such a unit should match the script's words ("110 m3" for "110 million cubic meters" still leaves "million" out, so the matcher has to allow that).
- [x] **Check against the voice's real end.** Before the aligner check, widen the take's span the same way spec 51 widens edges, up to where the voice ends or the next take begins, so a squeezed number doesn't fail a good take.
  - Already so since spec 51: `takes._retime` runs before `takes._verify`, and the check aligns over the re-timed edges (`takes.edges`). It is now pinned by a test.
- [x] **Tests:**
  - a newer take, heard as "…about 110 m3 of celsius." with its last words squeezed, that aligns well to "…about 110 million cubic meters of sediment." replaces an older clean take
  - "m3" and "m²" read as cubic and square meters

## Comments

- 2026-12-15, the creator recorded the 4 stumbled lines again (`P001-take5.webm`).
  - seg2.l2, seg3.l10 and seg6.l1 were taken from it.
  - seg3.l9 wasn't. Whisper heard it as "between 1927 and 2002. It lost about 110 m3 of celsius."
  - The line's own text aligns to that stretch (take5, 11.2–19.3 s) at a mean score of 0.71, with only "it" and "one" unsure. That is enough to pass `ALIGNED_SCORE` 0.7 and `ALIGNED_UNSURE` 0.3.
  - So the old take, with its "1927 and in 2002", is still in P001.
- 2026-12-16, built.
  - **Why take5 lost.** It never reached the aligner check. Replaying P001's saved transcript through `takes.choose` with a fake aligner shows it:
    - Whisper's "110 m3" stood for the line's "110 million cubic meters". "m3" wasn't in `takes.UNITS`, so its letters didn't sound like "millioncubicmeters".
    - So `takes._faults` counted 2 words left out. A 13-word line may slip only 1 (`SLIP_SHARE`).
    - A take with words left out is never `checkable`, because the aligner can't tell a skipped word from a squeezed one. So `takes._verify` never aligned take5's reading, and `takes._keep` kept take2's clean take.
    - The span was not the cause. Spec 51's re-timing had already moved take5's end out past Whisper's 17.3 s, and the check aligns over `takes.edges`. With the take checkable, the check aligns the line over 11.2 s to the re-timed end, the stretch the 12-15 comment scored at 0.71.
  - **Added.**
    - `takes.UNITS` reads "m3" as cubic meters, "m2" as square meters and "km2" as square kilometers.
    - `takes.POWERS` turns "m³" and "m²" into "m3" and "m2" before `takes.spoken_letters` looks them up.
    - "110 m3" for "110 million cubic meters" now sounds like the line's words (spec 43's `SOUND_ALIKE`). It counts as one misheard word, not as "million" left out.
    - The module docstring says the check aligns over the re-timed edges.
  - **The record:** no new fields.
  - **Tests**, in `tests/test_takes.py`:
    - P001's real seg3.l9 words from take2 and take5. A fake aligner scores the line well only when its span holds the whole reading. The newer take replaces the older clean take, re-timed to end at 19.3 s and aligned at 0.718. With the check's span cut back to Whisper's words, the test fails.
    - "m3", "m³", "m2", "m²", "km2" and "km²" spelled as spoken.
    - "It lost about 110 m3 of sediment." is a clean take of "…110 million cubic meters of sediment.", with nothing missing.
  - **Replay on P001's saved transcript:** only seg3.l9 changes. It is now kept from take5.
  - **To confirm on the real recording:** the fake aligner stands in for WhisperX, which implementers don't run. The main thread will confirm the fix by rerunning Narration on P001.
  - The fast suite: 551 passed.
- 2026-12-16, confirmed on the real recording. `narration process P001` with the real WhisperX aligner now keeps seg3.l9 from `P001-take5.webm` (11.208–19.427 s, aligned 0.722, clean). No other line changed. The unclean lines are the same three as before (seg3.l11, seg7.l6, seg8.l3).
