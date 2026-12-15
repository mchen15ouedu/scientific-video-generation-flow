# 52: A pause is shortened only where the recording is silent

**What to build:** Narration shortens a long pause inside a sentence only where the recording is actually quiet. It never removes a stretch where the creator's voice can be heard, however Whisper timed the words around it.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-15

- [x] **Shorten only silence.**
  - Today `narration._pieces` shortens any gap over `MAX_PAUSE` (0.6 s) between two of Whisper's words to `KEEP_PAUSE` (0.35 s), trusting Whisper's word times.
  - Instead, measure the gap in the recording: find the runs of frames quieter than a silence level. Shorten only those runs, keeping `KEEP_PAUSE` of each.
  - A gap with no quiet run long enough is kept whole.
- [x] **The record says what was shortened.** Each line in `narration.json` lists its shortened pauses (where, and how many seconds came out), so a later check can hear them again.
- [x] **Scenes follow the new timing.** `scenes.json` records which Narration its stills were checked against. A render refuses scenes checked against an older Narration until `scenes check` runs again. A scene's beats follow the new word times anyway, but its stills should show what will actually play.
- [x] **Rerun P001.** Run Narration again, then scenes check, Master and Shorts. Done when the scan below finds no removed stretch with speech in it.
- [x] **Tests:**
  - a gap with a tone in it, between two words timed far apart, is kept whole
  - a silent gap is still shortened to `KEEP_PAUSE`
  - a gap that is half voice and half silence loses only part of the silent half

## Comments

- 2026-12-15, the creator, after watching the animated P001: "seems my voice got cut off quite often especially on the numbers, years. Since we don't use that much words, we should let the animation match the recorded sound as much as we can, right?"
- 2026-12-15, diagnosis.
  - **What was cut.** Narration shortened 67 pauses inside P001's sentences. 15 of them held the creator's voice: 0.14 to 0.92 s of sound at least 20 dB above the room.
  - **What the lost bits say,** transcribed again on their own:
    - "2000 to 2020" (seg3.l7), "1927" and "…2002 it lost about" (seg3.l9)
    - "15" (seg4.l5), "248" (seg4.l6), "2012" (seg6.l6), "percent" after "7" (seg6.l10)
    - "5 to 5.5 meters" (seg8.l7), "2100" (seg9.l2 and seg9.l3), "1 8" (seg9.l3)
    - word endings too: "risen" (seg3.l6), "with" (seg3.l5), "canals" (seg6.l8), and part of "44,000" (seg3.l10)
  - **Why numbers.** Whisper writes a spoken number as one token ("2100.") and often gives it much less time than it took to say, so the rest of the number looks like a pause. Spec 51 fixed the same problem at a take's two ends, using the aligner on spelled-out numbers. It didn't touch the pauses inside a take, which still trust Whisper.
  - **The other 52 shortened pauses** were silent (their loudest frame was below the room plus 20 dB), so shortening silence still works. It just has to check that it is silence.
  - **Scan script:** `C:\Users\chenm\AppData\Local\Temp\claude\s\379995649526\scratchpad\s52\gaps.py` (the removed stretches and how loud each is), plus `lost.py` (transcribes the ones with speech).
- 2026-12-15, the creator: "Yes, fix both now" (this spec and spec 53).
- 2026-12-15, fixed.
  - **How it works** (`narration._pieces`, `_quiet_runs`, `_speech_level`):
    - Only a gap of more than `MAX_PAUSE` (0.6 s) between two of Whisper's words is looked at, as before.
    - Inside it, the recording is measured in 20 ms frames. A frame is silent when it is at least `QUIET_BELOW_SPEECH_DB` (20 dB) below the creator's speaking level.
    - The speaking level is the median loudness of the frames inside Whisper's words, over up to 120 s of them. P001: -25.7 dBFS, so silence is below -45.7 dBFS.
    - Each silent run longer than 0.6 s is shortened to 0.35 s. Anything louder stays, whatever Whisper's times say.
  - **The record:** each line's `take.shortened` lists what came out (where in the recording, how long). `narration.json` also records `speech_level_db`.
  - **Scenes:** `scenes.json` records the Narration fingerprint it was checked against. `render master` and `render shorts` refuse scenes checked against an older Narration. The scenes skill says so.
  - **Why not the room's noise floor:** I tried the floor first, as a median so hidden voice couldn't lift it. P001's median came out at -80 dBFS, because the browser recorder's noise suppression leaves the room near digital silence. Against that, every breath counted as sound, and it would also have told noise reduction the room is silent. The noise floor is back to its old average (-46.6 dBFS for P001, so noise reduction is unchanged), and silence is measured against the voice instead.
  - **Choosing 20 dB,** from P001's recording:
    - The creator's voice in the 15 clipped gaps sat within a few dB of their speaking level.
    - The loudest frame of any truly silent gap was 13 dB below it, and most were 20 to 27 dB below.
    - 0.175 s of each shortened silence is still kept next to each word, so a soft word ending survives.
  - **P001 rerun:**
    - 32 silences shortened (19.5 s taken out). Measured again on their own, none holds sound 20 dB over the room.
    - The 3 unclean lines are the same restarts as before (seg3.l11, seg7.l6, seg8.l3).
    - The Segments' Narration grew from 434.8 s to 462.9 s:
      - about 7 s of voice put back;
      - 9.5 s from 42 pauses now kept 0.2 to 0.5 s longer, because the silent core of each, between the soft ends of the words around it, is under 0.6 s;
      - the rest from the silent parts of the gaps that hold voice.
  - **Tests:** in `tests/test_narration.py`: voice hidden in a gap is kept whole; a silent pause is shortened and recorded; half voice, half silence loses only part of the silence. In `tests/test_scenes.py`: scenes checked on an older Narration are refused.
- 2026-12-15, heard again (`scratchpad\s52\hear.py` transcribes each once-clipped line from the new Narration).
  - All 13 lines now have their numbers: "2000 to 2020", "1927 and 2002", "110", "44,000", "15", "248", "2012", "7 percent", "4.5 to 5.5 meters", "2100" and "1.8". Whisper still mishears "1.8" as "one point", but nothing was shortened near it, so the full recording plays there.
  - seg3.l10 now includes the creator's stumble, "That's about four— 44,000", which the old trimming happened to cut.

