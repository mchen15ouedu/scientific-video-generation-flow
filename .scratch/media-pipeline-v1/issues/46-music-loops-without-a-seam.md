# 46: Looped music has no audible seam

**What to build:** A music track shorter than the Master loops without an audible ending and restart. Today `audio.level_music` loops with `-stream_loop -1` and cuts at the Master's length, so a track that fades out at its end plays its ending, then restarts at full level.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-17

- [x] **Trim the fade before looping.** `level_music` finds where the track's ending fade begins (the last stretch more than about 6 dB below the track's median level) and loops only up to there.
- [x] **Crossfade each repeat** into the next over about 2 to 4 s.
- [x] **Say how often it loops.** `render plan` reports the track's length and how many times it repeats in the Master. It suggests a track at least as long as the Master when the track repeats more than twice.
- [x] **Tests** cover a track with a fade-out ending looped to three times its length: no gap and no drop of more than 3 dB at the seams.

## Comments

- 2026-12-11, measured on the P001 candidates by comparing the first 4 s with the last 6 s:
  - Deliberate Thought (177 s) goes from -23.1 to -40.0 dB, and Dreams Become Real (410 s) from -32.3 to -63.7 dB. Both have real fade-outs.
  - Floating Cities (184 s) goes from -23.9 to -27.3 dB, so it loops almost seamlessly as is.
  - P001's Master will run about 7½ minutes, so a 3-minute track repeats about 2½ times.
- 2026-12-17, built.
  - **How it works** (`audio.py`):
    - `audio.loudness` is the loudness-envelope helper, through `_run`: ffmpeg mixes the track to mono and prints its RMS level for every 0.5 s (`astats` per `asetnsamples` window, read from stderr).
    - `audio.music_loop` finds the ending fade: the stretch at the track's end more than 6 dB (`FADE_DB`) under its median level. The fade begins after the last reading still within 1.5 dB (`LEVEL_DB`) of the median, and only the part before it loops (`loop_end`). A track with no such stretch loops whole. I step back to where the level starts falling, not to where it is already 6 dB down, because a crossfade out of a half-faded tail dips: cutting at the 6-dB point left a 1.1 dB dip on the test track, cutting where the fade begins 0.1 dB.
    - `audio.level_music` keeps its signature, so `master.py` and `shorts.py` call it as before. A track at least as long as the Master plays once, cut at its end, as before. A shorter one plays its loop part again and again (`asplit`), each repeat crossfading into the next over 3 s (`CROSSFADE`, a third of the loop for a very short one) with equal-power curves (`acrossfade` `qsin`), so uncorrelated music keeps its power through the seam. The two-pass `loudnorm` measures the looped bed itself. A track that would play more than 60 times (`MAX_PLAYS`) is refused: the filter would get too long for the command line.
    - `audio.repeats` counts the plays: the loop's first play, then each repeat less the crossfade into it (2.5 is twice and half again; 1 when the track doesn't loop).
  - **The plan** (`master.music_loop`): `render plan` gives `music_loop` with the track's length (`seconds`), the part that loops (`loop_seconds`), `repeats`, and a `suggestion` when it plays more than twice (`MOST_REPEATS`): "<track> plays 2.7 times in the 7:30 Master. A track at least 7:30 long would play once." It is advice for the creator, not a flag for Release Approval, so `flags` doesn't change. `null` without music. The plan measures the track with ffmpeg (3.5 s for a 3-minute MP3).
  - **On the creator's track** (read only): P001-Floating-Cities.mp3 (184.0 s, median -20.7 dB) falls from about -21 dB to -82 dB over its last 4 s. `music_loop` loops it to 179.5 s, and under a 7½-minute Master it plays 2.5 times, so the plan would suggest a longer track.
  - **Docs:** README "Music" (the loop, the crossfade and `music_loop`), the `render plan` paragraph and the module list. The render skill step 2 gets a "Music that loops" sub-section: pass the suggestion on to the creator. No new GLOSSARY term.
  - **Tests:**
    - `tests/test_narration_ffmpeg.py` (slow, real ffmpeg on synthetic MP3s of steady noise, run): a track fading out from 14 to 20 s loops from 14 to 15.5 s; one with no fade loops whole; the fading track looped to three times its length (60 s) is 60 s of 48 kHz stereo at -16 LUFS with no quarter-second more than 3 dB under the median (the same track looped without the trim dipped 6.4 dB); a track longer than the Master plays once, cut, none of its fade.
    - `tests/test_master.py`: plan gives the track's length and 1 play for a track as long as the Master; a loop just over half the Master plays exactly twice with no suggestion; one a third of it plays 3 times, and the suggestion names the track and a length at least the Master's, with no new flag; no music gives `null`.
    - `tests/fake_render.py` fakes `music_loop` (what the test sets in `tracks`, else the WAV's length with no fade). `tests/conftest.py`'s `render_tools` patches it: one line, because every plan with music needs it.
    - the fast suite: 701 passed (19 slow deselected)
  - **For spec 45:** the music code in `master.py` is `music_loop` (after `plan`), and the plan key is `music_loop`. Nothing in master.json changed.
  - **Follow-up:** a track that starts quietly (a fade-in) still dips at each seam, since every repeat starts from its beginning. The P001 candidates start loud (-23 dB over their first 4 s), so I left it.
