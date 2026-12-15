# 46: Looped music has no audible seam

**What to build:** A music track shorter than the Master loops without an audible ending and restart. Today `audio.level_music` loops with `-stream_loop -1` and cuts at the Master's length, so a track that fades out at its end plays its ending, then restarts at full level.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] **Trim the fade before looping.** `level_music` finds where the track's ending fade begins (the last stretch more than about 6 dB below the track's median level) and loops only up to there.
- [ ] **Crossfade each repeat** into the next over about 2 to 4 s.
- [ ] **Say how often it loops.** `render plan` reports the track's length and how many times it repeats in the Master. It suggests a track at least as long as the Master when the track repeats more than twice.
- [ ] **Tests** cover a track with a fade-out ending looped to three times its length: no gap and no drop of more than 3 dB at the seams.

## Comments

- 2026-12-11, measured on the P001 candidates by comparing the first 4 s with the last 6 s:
  - Deliberate Thought (177 s) goes from -23.1 to -40.0 dB, and Dreams Become Real (410 s) from -32.3 to -63.7 dB. Both have real fade-outs.
  - Floating Cities (184 s) goes from -23.9 to -27.3 dB, so it loops almost seamlessly as is.
  - P001's Master will run about 7½ minutes, so a 3-minute track repeats about 2½ times.
