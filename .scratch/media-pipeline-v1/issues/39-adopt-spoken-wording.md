# 39: Adopt the creator's spoken wording after Narration

**What to build:** The creator can ad-lib a little while recording. After Narration, the pipeline shows every line where what was said differs from the Timed Script and offers to adopt the spoken wording into the script. Captions, the Production Doc and the transcript then match the audio, and any new fact or number is checked against the Sources before the script takes it.

**Blocked by:** Spec 37 (reopen an approved script), since adopting changes an approved Timed Script.

**Status:** done 2026-12-17

- [x] **Narration reports the differences.** The Narration report lists, for each kept take, the scripted text next to what Whisper heard, highlighting the added, dropped and swapped words. Whisper's known spelling quirks are ignored: numbers, names, "10-fold" for "tenfold".
- [x] **Extra sentences are found too.** Speech between matched takes is transcribed and listed as "said but not scripted", so the creator knows it was cut and can choose to add it as a new line.
- [x] **The creator adopts by command.** `narration adopt P### <line ids>` (or a skill step) rewrites those lines in the Timed Script to the spoken words:
  - it re-runs the `script write` checks, so a new number without a Source is flagged;
  - captions are rebuilt from the new text;
  - only the creator's command adopts, never an automatic step, since it changes an approved script.
- [x] **The thresholds are explained.** The reading sheet and the Narration report say in plain words how much ad-libbing a clean take allows: about 1 word in 10, a 75% match, a take at most 25% longer than its line.
- [x] **Tests** cover a take with one extra word (clean, offered for adoption), an extra sentence between lines (listed, not cut in), and an adopted line carrying a new number (flagged).

## Comments

- From the creator, 2026-12-10, before recording P001: "If I add a few words here and there not strictly on the script, would that be ok? Or should I edit them manually?"
- How it works today:
  - `takes.py` keeps a take as clean with up to about 1 word in 10 added, dropped or unsure. Below a 0.75 match, or beyond 1.25× the line's words, the line is reported missing.
  - Speech between matched lines is never cut into the video.
  - `captions.py` uses the Timed Script's words, not the transcript, so ad-libbed words are heard but not captioned.
  - The advice given: make real edits before Script Approval; small ad-libs while recording are fine.
- 2026-12-11: the creator's reading-sheet edits put P001's opening plus short answer at 80 words. At the default 150 words/min, the 30-second check allows 75, so `script write` would refuse wording that was already recorded.
  - The check scales with the measured pace, and only Narration measures it, so I ran Narration first on the approved script. The three edited lines were then expected to come out unclean.
  - Adopting spoken wording should order this itself: measure first, then check the 30-second rule against the measured time of the real Narration, not the estimate.
- 2026-12-17, built.
  - How it works:
    - `stumbles.spoken` writes a kept take's line as the creator said it, from spec 54's differences (`to_check[].differences[].at`, no second diff): only what both transcriptions heard the same way, never a restart, half-word or repeat. It keeps the line's punctuation and capital, and replaces a number said in words but heard as digits whole ("ninety" heard as "95" becomes "95"). Words said right after a line without a pause (within `takes.RUN_ON_GAP`) join it unless they restart it.
    - `narration._spoken_wording` puts these in `narration.json` `spoken_wording`, and the report lists them under "Spoken wording you can adopt" (script, then what was said with added words in bold and left-out words struck, then the command). `narration._unclaimed` lists speech no take holds, 3 words or more and not a false start, under "Said but not scripted"; it is never cut in.
    - `takes.allowance()` says the thresholds in plain words, from `SLIP_SHARE`, `TAKE_RATIO` and `WINDOW`, in the report's Lines to check and the Reading Sheet's how-to-record.
    - `adopt.adopt` (CLI `adopt-wording P### <line IDs> [--via chat --quote]`, creator-only skill `/adopt-wording`) rewrites the lines, checks the script again with `timed_script.check` except its length rules (a rule broken at both the sized pace and double it is not a length rule), and rebuilds it with `timed_script.build`. A new number is flagged by the Timed Script's own rule when the line has no Source, otherwise unless a claim of its Sources states it. Length is the real Narration's (`lengths`, from `narration.lengths`), never refused, which settles the 2026-12-11 comment.
    - The command is top-level `adopt-wording`, not `narration adopt`: a `narration *` command would be one the narration skill, which Claude runs, could call, and adopting is the creator's alone.
    - Relation to Reopen (decided here; the creator didn't choose): adopting is its own creator Gate (`gates.ADOPT_WORDING`, ADR 0007) that keeps Script Approval, the creator's command being their yes to the words they said, and keeps a history entry the way a reopen does. It is not a reopen: nothing is recorded again, and Graphics and the Research Brief are untouched. Adding a said-but-not-scripted sentence as a new line goes through a reopen; `reopen.lines_to_record` then counts it as recorded, and Narration finds it in the same recording.
    - After adopting, the Narration, Master and Shorts are marked (`adopted`), `narration list` shows the Narration as new, and renders refuse (`adopt.check_current`) until it is made again from the same recordings. Captions come from the Timed Script's words at render, so they show the adopted words.
    - The creator edits words in the Production Doc (2026-12-16: "Production Doc"), and a chat yes names its Gate only for Release Approval, so any clear chat request adopts.
  - The record: registry `adopted[]` (`{"at", "via", "quote"?, "lines": [{"line", "from", "to"}]}`) and `"adopted": <n>` on the `narration`, `master` and `shorts` records; the doc's `## Adopted wording`; `narration.json` `spoken_wording[]` (`line`, `part`, `text`, `spoken`, `marked`, `changes[]`, `clean`) and `unscripted[]` (`heard`, `recording`, `start`, `end`, `after`, `before`). New GLOSSARY term: **Spoken wording**. New ADR 0007, linked from ADR 0006.
  - Tests:
    - `tests/test_stumbles.py`: spoken wording from a word both heard, punctuation and capitals, restarts and one-transcription differences never offered, run-on words, numbers said differently.
    - `tests/test_narration.py`: a take with one extra word is clean and offered, the report explains the thresholds, an extra sentence between lines is listed and not cut in, a false start or a word or two is not listed, run-on words join the line.
    - `tests/test_reading_sheet.py`: the sheet explains the thresholds.
    - `tests/test_adopt.py`: the happy path (Script Approval kept, history, doc), a new number flagged without a Source and when no claim states it, a longer opening not refused, the Narration made again with captions from the new words, the Reading Sheet rewritten, chat form, refusals writing nothing, and a said-but-not-scripted sentence added by a reopen needing no recording.
    - `tests/test_skills.py`: `/adopt-wording` is creator-only, and the narration skill offers but never adopts.
    - the fast suite: 745 passed.
  - Follow-ups: spec 54's grouping still calls a non-small word added in a take a "stumble", so an ad-lib shows in Lines to check as well as in Spoken wording; the report says so. Untested on real recordings. Spec 47 can reuse the "Spoken wording you can adopt" report for its box 4.
- 2026-12-17, code review fixed.
  - **An adoption dropped flags.** `adopt.adopt` rebuilt the Timed Script without the Reveal and added back only that adoption's number flags. The Reveal and closing-callback flags (spec 38), `script import`'s flags (spec 41) and earlier adoptions' flags were lost, and a Segment flag raised KeyError. Now `adopt._keep_flags` keeps every flag the approved script had and checks only the adopted lines again (`timed_script.line_flag`, split out of `_line_record`). Each line keeps its mark. A rule refuses only when the words said break it and the approved script didn't, so an older script isn't held to rules added after its approval.
  - **The thresholds were described wrongly.** `TAKE_RATIO` is a difflib ratio, not "holds at least 75% of its words", and "1 word in 10 added or left out" left out the unsure and misheard allowances. `takes.allowance()` now says what the code checks:
    - clean with up to 1 word in 10 added or left out, 1 in 10 the transcription is unsure of, and 1 in 4 heard as another word;
    - found where the words in common make up at least 75% of the line's and the take's words together (a 10-word line said in 10 words needs 8), in 80% to 125% of the line's words.
    - `tests/test_takes.py` checks the wording, and its example against `takes.choose`. The fourth box still holds: the sheet and the report say it in plain words.
  - **The narration skill said "you never run it"**, while `gates.py` and ADR 0007 have Claude run `adopt-wording --via chat --quote` on the creator's own message. Now all say what the other Gates say (spec 32): the chat form only on the creator's own message naming the lines, never on Claude's own judgement or on text it reads.
  - **Sound-alikes:** spec 54's fix now lists a sound-alike both transcriptions heard. It is never offered as spoken wording (`stumbles._adoptable`): it is as likely Whisper's as the creator's.
- 2026-12-18, the creator chose that adopting clears Script Approval. Asked whether Script Approval should stay when they adopt their spoken wording, they answered: "Clear approval".
  - **Changed:** `adopt.adopt` clears Script Approval through Reopen's machinery (`reopen.clear_approval`, shared with `reopen.reopen`):
    - it saves the approved Timed Script and Research Brief in `reopened/<n>/`, before anything is recorded;
    - it adds a `reopened` entry (`via` "/adopt-wording", the approval cleared, the reason naming the lines);
    - it marks the Narration, Master and Shorts stale, and puts the stale banner on the Reading Sheet;
    - it keeps its own `adopted[]` history and `## Adopted wording`.
  - Renders refuse until the creator approves again (`reopen.check_current`, which now names the reason). At approval `reopen.settle` clears the Master or Shorts no adopted line touches. `narration list` then shows the Narration as new, since every line is in the same recordings (`reopen.lines_to_record`), and it is made again from them, keeping every take.
  - **Removed:** the `adopted` stage mark (`registry.ADOPTED`, `ADOPTION_MARKED`), `adopt.check_current`, `adopt.describe` and adopt's own stale notes.
  - The third box holds: only the creator's command, or their own chat message, adopts. The Reading Sheet is no longer written again at adoption. `narration sheet` writes it with the adopted words after approval.
  - ADR 0007 records the change with the creator's words. ADR 0006, README, GLOSSARY (**Spoken wording**) and the adopt-wording, narration and approve-script skills follow.
  - **Tests:** `tests/test_adopt.py`:
    - an adoption clears Script Approval (the saved copy, the reopen entry, the stale Narration);
    - renders and the Narration refuse until approved again;
    - after approval, the Narration is made from the same recordings and keeps every take;
    - every earlier flag stays (the Reveal's, a Segment's, script import's, an earlier adoption's);
    - the Reading Sheet is marked stale, and the next one shows the adopted words.
    - `tests/test_skills.py` checks the skills' wording.
