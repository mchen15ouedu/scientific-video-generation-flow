# 55: A retake is found even when Whisper writes its numbers and units its own way

**What to build:** When the creator records a line again, Narration uses the new reading if the line's own text aligns to it, even when Whisper wrote "million cubic meters" as "m3" and squeezed the number's time.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] **Find out exactly why the new take lost.**
  - The likely cause, not yet confirmed: Whisper squeezed "110 m3 of celsius" into 16.4–17.3 s, while the creator actually spoke until 19.3 s.
  - So the aligner check (`takes._verify`) would have aligned the line's text into a span about 2 s too short. The take failed the check, and the old clean take won.
  - Spec 51 widens a take's edges by aligning the spelled-out text, but only for a take that was already chosen.
- [ ] **Read Whisper's units as words.**
  - `takes.UNITS` maps mm, cm, km, ft and kg, but not "m3" or "m³" (cubic meters), "m2" or "m²" (square meters), or "km2".
  - A number followed by such a unit should match the script's words ("110 m3" for "110 million cubic meters" still leaves "million" out, so the matcher has to allow that).
- [ ] **Check against the voice's real end.** Before the aligner check, widen the take's span the same way spec 51 widens edges, up to where the voice ends or the next take begins, so a squeezed number doesn't fail a good take.
- [ ] **Tests:**
  - a newer take, heard as "…about 110 m3 of celsius." with its last words squeezed, that aligns well to "…about 110 million cubic meters of sediment." replaces an older clean take
  - "m3" and "m²" read as cubic and square meters

## Comments

- 2026-12-15, the creator recorded the 4 stumbled lines again (`P001-take5.webm`).
  - seg2.l2, seg3.l10 and seg6.l1 were taken from it.
  - seg3.l9 wasn't. Whisper heard it as "between 1927 and 2002. It lost about 110 m3 of celsius."
  - The line's own text aligns to that stretch (take5, 11.2–19.3 s) at a mean score of 0.71, with only "it" and "one" unsure. That is enough to pass `ALIGNED_SCORE` 0.7 and `ALIGNED_UNSURE` 0.3.
  - So the old take, with its "1927 and in 2002", is still in P001.
