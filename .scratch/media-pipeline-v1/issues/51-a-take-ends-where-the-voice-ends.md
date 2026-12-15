# 51: A take ends where the voice ends

**What to build:** A kept take holds the line's last words.

Today, when a line ends on or after a number, Whisper squeezes the times of the number and the words after it into a fraction of a second. The take then ends a second or two before the creator stops speaking, and the clean Narration cuts off the line's last word or words.

In P001, six lines are cut short in the rendered Master and Shorts (see the comment).

**Blocked by:** None (can start immediately). Builds on spec 43 (alignment) and spec 48 (widening).

**Status:** done (2026-12-14)

- [x] **End each take at the end of the voice, not at Whisper's last word time.** Done through the second approach: re-timing by alignment.
  - After the take's last word, keep going while speech continues: loudness above the recording's noise floor, until a pause of about 0.3 s.
  - Stop before the next take or the next heard word that belongs to another line.
  - Do the same at the take's start.
- [x] **Or re-time the take's edges by alignment.**
  - Align the line's own text over a padded window with `transcriber.align` (spec 43), writing numbers in spoken form (`spoken_letters`).
  - At the edges, trust that timing over Whisper's word times.
  - Pick whichever of the two approaches is simpler and passes the tests, or use both.
- [x] **The alignment check covers numbers.** Spec 43's check leaves digits out of its score, which is how six cut-off takes passed as clean. Score numbers in their spoken form instead.
- [x] **Revisit spec 48's "dollars" fix.**
  - Spec 48 stopped reporting seg8.l7's closing words as missing, because the take's "$7 billion" spells "billion dollars".
  - But the audio of "billion" lies after the take's end: the letters were in the transcript, not in the cut.
  - Whether words are missing must be judged on the audio time span, not on the letters alone.
- [x] **Report takes that end while speech continues** as unclean, naming the words cut off ("its closing words "millimeters a year" run past the take").
- [x] **Tests** cover:
  - a line ending "about 1.6 millimeters a year", where Whisper squeezes the last four words into 0.6 s, keeps the full audio
  - a Hook ending "44,000 swimming pools" keeps "swimming pools"
  - a take followed at once by the next line's words is not extended into them
- [x] **After the fix,** rerun P001's Narration and render again. The current Master and Shorts can't pass Release Approval with these cuts.

## Comments

- 2026-12-14: found while timing an animation to seg5.l5 (spec 50).
  - The Master's audio says "It's the land sinking, about one point…" and stops.
  - Whisper's word times for take2 were: "about@233.45 1.6@233.71–233.77 mm@233.96 a@234.08 year.@234.18–234.34", that is, "1.6 mm a year" squeezed into 0.63 s. The take ends at 234.34.
  - Hearing the same audio again with 2 s more after it: "1@233.66 .6@234.12 millimeters@234.80 a@235.40 year.@235.78–236.12", and the voice is loud until 236.4. So the take ends 1.8 s early.
- 2026-12-14, a scan of every P001 take for speech continuing past its end, with each suspect heard again over a longer span. Cut off in the rendered videos:

  | Line | Ending in the script | Cut off |
  |---|---|---|
  | seg3.l6 | "…for 150 years." | "years" |
  | seg5.l5 | "…about 1.6 millimeters a year." | "millimeters a year" |
  | seg6.l1 | "…and canals replace its avenues." | "avenues" (heard as "Avant") |
  | seg6.l10 | "…under 39 percent of the streets." | "the streets" |
  | seg8.l7 | "…for about 7 billion dollars." | "billion" (and "dollars", if spoken) |
  | short2.hook | "…to fill 44,000 swimming pools." | "swimming pools" |

  - Five of the six follow a number. seg6.l1 is a misheard last word that matched too weakly to be taken.
  - Three more takes had sound past their end (seg4.l5, seg4.l6, seg5.l2), but heard again nothing was cut; it was breath or room noise.
  - The scan script is `C:\Users\chenm\AppData\Local\Temp\claude\s\379995649526\scratchpad\anim\tailscan.py`, plus `tailhear.py`.
- 2026-12-14, fixed (`takes._retime`, `takes.spoken_text`).
  - **How it works.** A take worth re-timing is one whose line or heard words hold a number, or that has a stray heard word next to it.
    - Its line is aligned twice, with numbers spelled out ("1.6" becomes "one point six", "1856" becomes "eighteen fifty six", "$7 billion" becomes "seven billion dollars"):
      - once over a span reaching back to the nearest other take or a widening gap, for the opening;
      - once over a span reaching forward the same way, for the closing.
    - An edge the aligner places surely (score 0.5 or more) and more than 0.15 s past Whisper's word becomes the take's edge.
    - An edge that runs into another take's words is held there, and the take is reported unclean with `cut_short`.
    - Two spans, not one: a single wide span starting 3 s early made the aligner unsure of seg6.l1's last word.
  - **Number check.** The verify step now aligns the spelled-out text too, so numbers are scored.
  - **Spec 48's "dollars".** seg8.l7's take now reaches past "billion" by its audio, so the note is no longer needed: it reports nothing missing because the audio is there, not because the letters are.
  - **P001 rerun.** All six lines are whole:
    - seg3.l6 +1.3 s, seg5.l5 +1.8 s, seg6.l1 +1.4 s, seg6.l10 +0.9 s, seg8.l7 +1.1 s, short2.hook +1.6 s.
    - Partly clipped number lines grew too: seg4.l5 +0.7 s, seg4.l6 +0.7 s, seg5.l2 +0.9 s, seg6.l6 +0.5 s.
    - Re-hearing 1 to 2 s past each new end (`tailhear.py`) finds nothing cut off.
    - seg6.l1's take now includes the creator's stumble, "…replace its av- avenues".
    - The Narration grew from 422.3 s to 434.8 s.
    - The unclean lines are the three restarts that were unclean before (seg3.l11, seg7.l6, seg8.l3). seg3.l6 and seg8.l7 are now clean.
  - **Tests** are in `tests/test_takes.py` and `tests/test_narration.py`.
