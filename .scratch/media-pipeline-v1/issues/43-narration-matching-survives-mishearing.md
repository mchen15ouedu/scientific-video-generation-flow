# 43: Narration matching survives Whisper mishearing

**What to build:** Narration finds every line the creator actually read, even when Whisper writes words its own way. Today a line counts as "found" only when Whisper's words for it overlap the script's words by a ratio of 0.75 or more. Mishearings and spelling choices drop well-read lines below that, so they are reported as unmatched and left out of the clean Narration.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-11, at the creator's request ahead of the end-batch ("Yes, fix spec 43 now"), because it blocked the first real test. See the last comment.

- [x] **Normalize before comparing,** on both sides. Done by matching sound-alike letters, not word lists:
  - compounds and contractions: letters compared with no spaces, so "floodgates" matches "flood gates" and "here is" matches "here's"
  - a stretch Whisper wrote as more or fewer words that still sounds like the line's counts as one misheard word, not as words left out
  - numbers and currency: `takes.spoken_letters` turns "$5 billion" into "5 billiondollars", "$40" into "40dollars", "7%" into "7percent"
  - unit abbreviations: "mm", "cm", "km", "ft" and "kg" are spelled out
- [ ] **Prompt Whisper with the script.** Not done. Aligning the known text made it unnecessary, and a prompt changes every transcription, so it would need its own calibration. Left for later if mishearing still bites.
- [x] **Align known text.** `transcriber.align` places a line's own text in a take's audio with the WhisperX wav2vec2 aligner. `takes.choose(..., verify=)` uses it for takes whose only faults are Whisper's: substitutions or unsure words, never words left out or added. Clean means a mean score of at least 0.7 with at most 30% of words unsure, over words that hold a letter, since digits can't be aligned.
  - Lines with no word-level take are found first by letters: a ratio of at least 0.8, among words no take claimed.
- [~] **Pick the model by config.** Kept as the `--model` flag. The narration skill now says medium.en misheard the same words and is rarely worth the slower run.
- [x] **Report what was heard.** Each unmatched line carries `closest` (heard words, recording, start, letter match), and the doc's report quotes it.
- [x] **Tests:** `tests/test_takes.py` (new) and new cases in `tests/test_narration.py` cover:
  - "floodgates", "$5 billion", split words ("out her" for "outer")
  - a misheard line the aligner confirms, and one it can't place
  - skipped words never forgiven
  - words another line claimed never taken by sound
  - the closest-heard report
  - digits left out of the aligner's score

  The "here is a twist" case is the real slip it should stay flagged as: aligned at 0.53 with 2 of 4 words unsure.

## Comments

- Found 2026-12-11 on P001's first real recording: four `.webm` takes (PCM, 48 kHz mono, about 14.7 minutes), run with `small.en`. The result was 10 lines unmatched, 18 unclean, and about 131 words (about 60 s) missing from the clean Narration. Closest heard words, from a scratch script:
  - seg4.l2 "With giant mobile flood gates." heard "with giant mobile floodgates": a compound, ratio 0.67.
  - seg4.l4 "But here's the twist." heard "But here is a twist.": a contraction.
  - seg5.l2 "…Manhattan's tip, a tide gauge has measured…" heard "my hat is tipped … mirrored".
  - seg5.l11 and seg6.l6 "tunnels" heard "Eternals". seg6.l6 "Hurricane Sandy" heard "can send the", and "5 billion dollars" heard "$5 billion".
  - seg6.l3, seg10.l2 "underground" heard "on the ground".
  - seg7.l10 "best guess … canal Manhattan … sealing, coating" heard "best guest … canal Mahatma … ceiling, cooling".
  - Real slips: seg6.l3 seems to have lost "Our conjecture:" in reading, and seg9.l5 has a repeated "what what".
- The unclean lines are mostly the same kind of mishearing: "110 millimeters" for "110 million cubic meters", "the ring of bathtub", "raise" for "rise". The creator's own small additions ("New York", "that's bad") were trimmed out correctly as extra words.
- 2026-12-11, later: a bigger model is not the fix. The creator approved a one-off download of `medium.en` (1.5 GB, now in `C:\media_pipeline_data\models\whisper`) and I reran Narration on the same four takes.
  - The result was 11 lines unmatched (10 with `small.en`) and 16 unclean (18). It found seg5.l5, seg7.l10 and seg10.l2 but lost seg1.l6, seg4.l5, seg6.l5 and seg9.l6.
  - Both models hear the same words the same way: "tunnels" as "internals" or "Eternals", "underground" as "on the ground", "Hurricane Sandy" as "can send the", "$5 billion". medium.en adds its own, such as "gandolas on brahway".
  - So re-recording may not help either. Matching against the script's own text (prompt plus forced alignment) and normalizing is what would find these lines. Most unmatched windows sit at ratios of 0.70 to 0.74, just under `TAKE_RATIO`.
  - The run also reset the pooled pace to 133.0 words/min, from the second run's 834 words over 376.3 s.
- 2026-12-11, fix verified on the creator's real takes: the same 4 `.webm` files, `small.en`, rerun with the new matcher.
  - **Unmatched went from 10 to 1.** The one left is seg6.l3 "Our conjecture: everything underground.", reported with closest heard "first? everything on the ground." (67% alike). The creator skipped "Our conjecture", a real slip to re-record.
  - **Unclean went from 18 to 11.**
  - **Found by sound:** 9 lines; 8 aligned as written and were marked clean. seg4.l4 "But here's the twist." aligned at 0.53 and stays flagged: it was read "But here is a twist."
  - **Aligned to upgrade:** 13 takes; 9 became clean. Three that failed sit at 0.64 to 0.69, all digit-heavy or with small changes: seg3.l6, seg7.l6, seg8.l7.
  - **Still unclean with real added or dropped words:** "Venice, Italy" (the creator's ad-lib), "one point. 1.3" (a restart), "Think of raising the ring of bathtub" (3 words dropped), and others. Those are for the creator's ear, as intended.
  - The clean Narration now runs 449.3 s (7:29) at a measured 130.5 words/min, matching spec 44's estimate.
- 2026-12-14, follow-up fix: after the creator's script change, "Everything underground." (seg6.l3, 2 words) was still unmatched. Whisper heard it as "everything on the ground", 4 words and 86% alike by letters, but the sound search allowed at most 1.5 times the line's words, which is 3 for a two-word line. Short lines may now take up to 2 extra words (`SOUND_EXTRA_WORDS`); lines of 4 or more words are unchanged. There's a new test, and replaying the real transcript finds the line with every other take unchanged.
  - Verified by a full rerun: every line of P001's v8 script is found; the clean Narration runs 418.9 s (6:59) at 130.2 words/min; 7 lines are unclean. Two of those are spec 48's cut-short takes.
