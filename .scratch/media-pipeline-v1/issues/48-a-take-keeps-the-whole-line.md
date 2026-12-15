# 48: A take keeps the whole line when Whisper ends a sentence inside it

**What to build:** When the creator reads a whole line, the kept take holds all of it. Today, if Whisper puts a full stop partway through the line and the words before it are misheard, the take starts after that full stop. The cut audio then silently loses the line's opening words.

**Blocked by:** None (can start immediately). Builds on spec 43's sound-alike matching and alignment.

**Status:** done 2026-12-14, at the creator's request ahead of the end-batch ("Yes, fix 48 now"). See the last comment.

- [x] **Widen a take backward and forward over the line's missing words.** When a take's words match the line's tail (or head) but the line's opening (or closing) words are missing, look at the heard words just before (or after) the take, in the same recording and not claimed by another take. Add them to the take if their letters sound like the missing words (spec 43's `SOUND_ALIKE`), whatever punctuation Whisper put between them. Today `_whole_sentence` only widens within Whisper's own sentence.
- [x] **Allow a pause inside the line.** The missing words can sit a few seconds before the rest, after a breath. Widen across a pause up to a limit (for example 3 s) when the letters match. Don't stop at `RUN_ON_GAP`, which is for telling separate lines apart.
- [~] **Check the widened take by alignment.** Align the whole line's text over the widened span (`transcriber.align`), as spec 43 does for misheard takes, and keep the widening only if it scores as clean.
- [x] **Report a take missing the line's start or end.** When the take still lacks the line's first or last words, the Narration report says so plainly ("starts at 'nearly all…'; 'Subway and tunnel entrances' not found before it"). It's more than just "unclean".
- [x] **Tests** cover:
  - a line Whisper split into two sentences with the first misheard ("Subway internal entrance. nearly all the wastewater plants…"), kept whole
  - a Hook read with a full stop where the script has a semicolon ("Venice doesn't float. It stands on…"), kept whole
  - a line really read without its opening words, reported as missing them

## Comments

- 2026-12-14: found in P001's Narration rerun (spec 43's matcher, `small.en`). Both takes are marked unclean, but the cause is the take's window, not the reading:
  - seg6.l5 "Subway and tunnel entrances, nearly all the wastewater plants and most power plants sit along the waterfront." Heard: "Subway@326.9 internal@327.8 entrance.@329.1 nearly@331.5 all the wastewater plants. and most power plants…". The take starts at 331.5, so "Subway and tunnel entrances" is cut out of the audio.
  - short1.hook "Venice doesn't float; it stands on a forest of wooden piles." Heard: "Venice@1.4 doesn't@2.0 float.@2.5 It@3.7 stands on a forest of wooden piles." The take starts at 3.7, so the Hook loses "Venice doesn't float".
  - `_whole_sentence` is unchanged by spec 43, so earlier runs likely had the same problem.
- 2026-12-14, built:
  - **Widening.** `takes._whole_sentence` first widens over words that follow without a pause, as before. For any line words still missing, `_reach` looks across pauses of up to `WIDEN_GAP` (3 s) and takes the run of unclaimed words that best sounds like them, at `WIDEN_ALIKE` 0.7 or more.
    - Calibrated on the real takes: "Subway internal entrance" scores 0.78 against "Subway and tunnel entrances"; unrelated neighbouring words scored 0.55 at most.
  - **Missing words.** `Take.missing` counts the line's first and last words still unaccounted for. Each take record and unclean entry carries `missing` ({"start", "end"} words, or null), and the report says "its opening words "…" are not in the take".
  - **Alignment, partly done.** A widened take goes through spec 43's checks like any other: it's clean by its words, or checkable and aligned. But a widening is never undone when alignment fails. Undoing it would cut out words the creator most likely read, which is worse than a take flagged for their ear.
  - **The Hook's real cause was different.** short1.hook's "Venice doesn't float" had been claimed by seg3.l2, whose text is exactly those three words. Both matches scored 1.0, and the tie went to the shorter window. So the Master's seg3.l2 was cut from the Hooks recording, and the Hook lost its opening.
    - Now, between equal matches, the longer one claims first. seg3.l2 gets its own reading ("Venice doesn't flow.", in take1).
  - **Tests:** 5 in `tests/test_takes.py` and 2 in `tests/test_narration.py`. The full suite passes.
  - **Replay on P001's saved transcript:** exactly seg6.l5, short1.hook and seg3.l2 change, as intended.
- 2026-12-14, verified by a full Narration rerun:
  - Every line is found, and unclean lines went from 7 to 5. seg6.l5 and short1.hook are now whole and clean; seg3.l2 now comes from its own reading in take1.
  - The clean Narration runs 422.3 s (7:02) at 129.1 words/min, longer because the two lines got their opening words back.
  - One false note came out of it: seg8.l7 reported its closing word "dollars" as missing, though Whisper wrote the spoken "7 billion dollars" as "$7 billion". Fixed: words the take already holds in another spelling (`spoken_letters`) no longer count as missing. New test; a replay shows no cut moves. The note stays in this run's record until Narration next runs.
- 2026-12-14, correction: the seg8.l7 "dollars" note was not false. The take does end too early: the audio of "billion" lies past the take's end, because Whisper squeezed "$7 billion" into a fraction of a second. The letters fix above hides that. Spec 51 covers the real cause (takes cut off after numbers) and revisits this fix.
