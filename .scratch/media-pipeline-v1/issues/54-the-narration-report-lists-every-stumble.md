# 54: The Narration report lists every stumble it kept

**What to build:** `narration process` tells the creator about every kept take that holds a stumble, a restart or a changed word, not just the takes it calls unclean. For each one it gives the line, what was heard and where to listen, so the creator can decide whether to record it again.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] **Find the stumbles in kept takes.**
  - A take counts as clean when at most one word in ten is added, left out or unsure (`takes.SLIP_SHARE`). That slack is there for Whisper's mishearings, but it also lets a real half-word through ("actu…", "four… 44,000", "av… avenues").
  - Transcribe each kept take again on its own as a second opinion, and compare both transcriptions with the line. A word added or changed in both is reported. One heard in only one of them is reported as "may have a slip".
- [ ] **Report them.** In the JSON and the Production Doc's `## Narration` section, list every such line with the script text, what was heard, and its time in the Segment, grouped as "stumble" (an added half-word or repeat), "may have a slip" or "words differ, meaning the same".
- [ ] **A listening file.** Write one audio file of just those lines in order, with a pause between them, and the time each starts at, so the creator can check them in a few minutes without watching the whole Master.
- [ ] **The narration skill** tells the creator about them, as it does now for unclean lines.
- [ ] **Tests:**
  - a take with an added half-word, heard in both transcriptions, is reported as a stumble
  - a word only one transcription changed is reported as "may have a slip"
  - a line Whisper only misheard (a sound-alike word, heard differently each time) isn't reported

## Comments

- 2026-12-15, the creator, after spec 52 put the clipped numbers back: "show me which lines I need to re-record. Then I will record them again."
- 2026-12-15, what I found by hand.
  - The report listed 3 unclean lines (seg3.l11, seg7.l6, seg8.l3), and all three are only small wording differences.
  - It missed 4 lines with a stumble both transcriptions heard: seg2.l2 "Venice is actu… losing", seg3.l9 "1927 and in 2002", seg3.l10 "about four… 44,000", seg6.l1 "its av… avenues". The old pause trimming happened to hide some of them.
  - It also missed 7 lines that may have a slip and 6 more where words differ.
  - **How I checked:** I transcribed each Segment and Hook again, compared every line with the script, then transcribed each suspect line on its own as a second opinion. 54 of 78 lines differed on the first pass, mostly Whisper's mishearings. 20 survived the second opinion.
  - **Scripts:** `C:\Users\chenm\AppData\Local\Temp\claude\s\379995649526\scratchpad\s52\listen_all.py` (the whole-file pass) and `second.py` (one line on its own).
  - **The sheet and listening file** I made for the creator: `.scratch/P001-rerecord/`.
