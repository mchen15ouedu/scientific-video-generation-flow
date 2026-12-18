# 54: The Narration report lists every stumble it kept

**What to build:** `narration process` tells the creator about every kept take that holds a stumble, a restart or a changed word, not just the takes it calls unclean. For each one it gives the line, what was heard and where to listen, so the creator can decide whether to record it again.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] **Find the stumbles in kept takes.**
  - A take counts as clean when at most one word in ten is added, left out or unsure (`takes.SLIP_SHARE`). That slack is there for Whisper's mishearings, but it also lets a real half-word through ("actu…", "four… 44,000", "av… avenues").
  - Transcribe each kept take again on its own as a second opinion, and compare both transcriptions with the line. A word added or changed in both is reported. One heard in only one of them is reported as "may have a slip".
- [x] **Report them.** In the JSON and the Production Doc's `## Narration` section, list every such line with the script text, what was heard, and its time in the Segment, grouped as "stumble" (an added half-word or repeat), "may have a slip" or "words differ, meaning the same".
- [x] **A listening file.** Write one audio file of just those lines in order, with a pause between them, and the time each starts at, so the creator can check them in a few minutes without watching the whole Master.
- [x] **The narration skill** tells the creator about them, as it does now for unclean lines.
- [x] **Tests:**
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
- 2026-12-16, built.
  - **How it works:**
    - `narration._make` cuts each kept take out of its recording again, as the Narration cuts it (its pieces, long silences shortened), into a 16 kHz WAV (`audio.join`), and transcribes it on its own (`Transcripts.alone`). That is the second opinion. The first is the whole recording's words where the take was cut from (`narration._heard_in`).
    - A new module, `stumbles.py`. `stumbles.compare` compares both with the line, word by word. Numbers are spelled out as read (`takes.spoken_words`, split out of `takes.spoken_text`), and contractions ("It's") and hyphenated words ("forty-four") are read as their words. Whisper's own spellings are no difference (the same letters as more or fewer words: "floodgates", "m3", "head on").
    - Words heard as words that sound like them ("tunnels" as "Eternals") are Whisper's, whichever transcription heard them, and are never reported. My check on P001's real transcriptions showed why: the same model on the same audio often mishears a word the same way twice ("float" as "flow", "Manhattan" as "Mahatma"), and the hand-made sheet left those out too.
    - Any other difference both heard is a **stumble** when it adds a half-word or a repeat: a word beyond the small words Whisper often adds or drops (`stumbles.SMALL_WORDS`), a word of the line said twice, or the start of the next word. Otherwise it is **words differ**.
    - A difference only one heard, or the same place heard differently by each, is **may have a slip**, unless it is only small words.
    - A line's group is its worst difference. `narration._to_check` lists stumbles first, then possible slips, then words that differ, each in script order.
    - `narration._listening` joins those lines, as they sound in the clean Narration, into `lines-to-check.mp3` in the Narration folder, with 1.5 s (`narration.LISTEN_PAUSE`) between them (`audio.join`, MP3 at 96 kbit/s). No file is written when there is nothing to check.
    - Each second opinion is kept in the recording's transcripts file, keyed by the model, the transcriber's settings and the take's pieces (spec 49's cache). A rerun hears only new or changed takes. `--fresh` hears them all again.
  - **The record** (`narration.json`): each line's `take.alone` (what it sounded like on its own); `to_check[]` (`line`, `group`, `text`, `part`, `start`/`end` in its file, `clean`, `heard`, `heard_alone`, `listen_at`, and `differences[]`, each with `kind`, `script`, `at`, `heard`, `heard_alone`, `heard_in`, `group` and `note`); `listening` (`file`, `seconds`, `pause`, or `null`); `second_opinions` (`transcribed`, `reused`). The JSON output carries the same, plus the listening file's `path`.
    - **For spec 39:** `differences[].at` gives the script words as indexes into the line's words (`text.split()`), end exclusive, and equal for words added before `at[0]`. `heard` and `heard_alone` give what each transcription has there, `null` meaning the line's own words.
  - **The report:** a `### Lines to check` section before `### Recordings`. One table per group, each with Listen at, Line (marked "no clean take" when it is one), Starts at (in its Segment or Hook), Script and Heard (for example `adds "av" before "avenues"`). It names the listening file and its length, and says how to record a line again.
  - **The narration skill** step 2 explains the second opinion and its cost. Step 3 tells the creator about each line in `to_check` by group, with the listening file and each `listen_at`.
  - **README** Layout (`stumbles.py`, `audio.py`), Paths (the listening file), Narration (a "Lines to check" bullet, the kept second opinions, Records, and the record later stages read). **GLOSSARY:** a new term, **Stumble**, after Take.
  - **Tests:**
    - `tests/test_narration.py`:
      - a take with an added half-word heard in both transcriptions is a stumble, with its time in the Segment, in the JSON, the record and the report
      - a word only the take on its own changed may have a slip
      - a word Whisper misheard a different way each time isn't reported, and no listening file is written
      - the listening file holds the lines to check in order, stumbles first, with the pause, and each `listen_at`
      - second opinions are kept, heard again only for a changed take or with `--fresh`
    - `tests/test_stumbles.py`: half-words, repeats (a small word too), restarts written differently by each, numbers said twice, small words added, words left out or changed, slips heard by one or heard differently, a run of changed words judged word by word, sound-alikes (both ways) and Whisper's spellings (units, numbers in words, joined and split words, contractions) not reported, and where each difference is recorded.
    - `tests/test_narration_ffmpeg.py` (slow, real ffmpeg, run): `audio.join` writes stretches with a silent pause between them as 16 kHz WAV, and as MP3.
    - The fake (`tests/fake_narration.py`) gains `join` and `alone_hears`. By default a take on its own sounds like its words in the recording. `tests/conftest.py`'s `narration_tools` now patches `audio.join` too: one name added, because every test that runs `narration process` needs it.
  - **Not tried on real recordings:** no Whisper runs in this batch. The first real run transcribes every kept take on its own, P001's 78 included. `transcriber._run_whisperx` loads Whisper and the aligner for each take, so expect several extra minutes the first time. Reruns reuse them.
    - Follow-up: loading the models once per run would cut that. It needs a real WhisperX run to check, so I left it.
  - **Against the hand-made sheet** (`.scratch/P001-rerecord/`):
    - The rule puts "1927 and **in** 2002" under words differ, not stumble, because "in" is a small word and not a repeat. "Venice **in** Italy" lands there too, as on the sheet.
    - A pause with no added word ("storms once… spread") isn't caught. Whisper sometimes marks one with "..." ("about... 44,000" in P001's take5). That could become a hesitation signal later.
    - The lines on the sheet's stumble list now come from `P001-take5.webm`, which the creator recorded after the sheet. Its whole-recording words show no stumble in them.
  - the fast suite: 671 passed, after merging specs 28 and 37
- 2026-12-17, code review fixed.
  - **Found:** `stumbles._edits` dropped every changed word that sounded like the line's, even when both transcriptions agreed, so "forty" heard as "fourteen" was never listed. The box says "A word added or changed in both is reported." `stumbles._judge` also dropped small words only one transcription heard, which the box calls "may have a slip".
  - **Changed:**
    - A number, or a number word, is never a sound-alike (`stumbles.NUMBER_WORDS`, `_sound_alike`). A number both transcriptions heard differently from the script (changed, left out or added) is a **stumble**, the top group. Heard by only one, it may have a slip.
    - A word both heard as the same sound-alike is reported as **words differ** (`_Edit.alike`). A sound-alike only one heard, or a different one each time, is still Whisper's and not reported, as the third test asks.
    - A small word only one transcription heard is **may have a slip**.
    - Whisper's spellings also forgive a unit without its scale word ("110 m3" for "110 million cubic meters", as `takes` has matched it since spec 55, `_spelling`). The number rule would otherwise list it as a stumble.
    - The report's group notes (`narration.CHECK_GROUPS`), README, GLOSSARY (**Stumble**) and the narration skill say so.
  - **P001, read-only** (`narration.json`, `timed-script.json`, and the cached transcripts under `C:\media_pipeline_data\productions\P001\transcripts\`): lines per group, before and after.
    - Before: stumble 0, may have a slip 18, words differ 16 (34 of 78 lines).
    - After: stumble 0, may have a slip 24, words differ 26 (50 of 78 lines).
    - How: the first opinion is the cached whole-recording words at each kept take's time. No second opinion is cached yet (no Whisper run since spec 54), so the second is the 2026-12-15 transcription of the clean Segment files (`s52/listen_all.json`, behind the hand-made sheet) where the kept take is the same recording, 74 lines, else the first opinion again.
    - The stumble group stays empty. The 4 stumbles on the hand-made sheet now come from take5, whose words show none (see 2026-12-16).
    - What was added: mostly sound-alikes both heard ("Manhattan" as "Mahatma", "floors" as "floor", "seas" as "sea") under words differ, and small words one transcription heard under may have a slip. Stumbles still come first, and words differ stays optional.
  - **Tests:** `tests/test_stumbles.py`: a number changed, in digits, as a year, or with a number word left out, heard by both, is a stumble; heard by one, a slip; a sound-alike both agree on is words differ; a small word one heard is a slip; a unit without its scale word is no difference; a sound-alike both heard is never spoken wording.
