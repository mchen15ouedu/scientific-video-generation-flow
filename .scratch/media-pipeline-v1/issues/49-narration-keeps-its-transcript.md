# 49: Narration keeps its transcript between runs

**What to build:** Rerunning Narration on recordings it has already heard takes seconds, not 15 minutes. Today every `narration process` run transcribes every recording again with WhisperX, even when the recordings haven't changed and only the Timed Script or the matcher did.

**Blocked by:** None (can start immediately).

**Status:** done 2026-12-16

- [x] **Cache each recording's words** under the Production's narration folder, keyed by the recording's sha256 (the registry already stores it), the Whisper model, and the transcriber's settings (`CHUNK_SECONDS`, batch size, aligner).
  - A run reuses the cached words when the key matches, and transcribes only new or changed recordings.
  - Decoding to 48 kHz for cutting still runs; it's fast.
- [x] **Say which recordings were reused.** The JSON output and the Narration report list, per recording, "transcribed" or "reused from <date>".
- [x] **A flag forces a fresh transcription**, for example `--fresh`, for a new model or a suspect cache.
- [x] **Alignment checks are cached too** (spec 43's `transcriber.align`), keyed by recording, span and line text, so an unchanged line isn't aligned again.
- [x] **Tests** cover:
  - a second run with the same recordings never calls `_whisperx`
  - a changed recording is transcribed again and the others reused
  - a different `--model` misses the cache
  - `--fresh` transcribes everything

## Comments

- 2026-12-14: P001's four takes (14.7 minutes of audio) were transcribed three times today with nothing changed in them:
  - after spec 43's matcher
  - after the creator's script change
  - after spec 43's short-line follow-up

  That's about 15 minutes each with `small.en` on this laptop's CPU, and about 25 with `medium.en`. Only matching and cutting needed to rerun.
- 2026-12-16, built.
  - **Where the words live:** `<data>/productions/P###/transcripts/<sha256>.json`, one file per recording (`paths.transcripts_dir`). That is in the Production's media folder, beside `narration/` and not in it, because each `narration process` run builds `narration.new/` and swaps it in whole.
  - **How it works:** a new module, `transcripts.py`.
    - `Transcripts.words` returns a recording's words: the kept ones while the key matches, otherwise `transcriber.transcribe` runs and the words are kept. The key is the recording's sha256 (from `files.fingerprint`, as the registry stores it), the Whisper model and `transcriber.settings()`: `CHUNK_SECONDS`, `BATCH_SIZE` and the aligner.
    - The aligner is now named, `transcriber.ALIGN_MODEL` (`WAV2VEC2_ASR_BASE_960H`), and passed to WhisperX. That is the model WhisperX already picked for English, so nothing heard changes.
    - `Transcripts.align` stands in for `transcriber.align` in `narration._make`'s `verify`. A span kept under the same recording, aligner, start, end and line text is reused. Only the others go to the aligner, in one call.
    - Each model keeps its own words, so going back to `small.en` after a `base.en` run reuses the `small.en` words.
    - `--fresh` on `narration process` transcribes and aligns everything again and keeps the new results in place of the old. Other models' words stay.
    - Results are saved as soon as they are made, so a run that fails later still keeps them, as it keeps model weights. A file that can't be read is transcribed again, never trusted.
    - Decoding to 16 kHz and to 48 kHz still runs on every recording.
  - **The record:** each `narration.json` `recordings[]` entry gains `transcribed` (when WhisperX heard its words) and `reused` (true when kept from an earlier run).
  - **The JSON output** gains `transcripts`: per recording name, "transcribed" or "reused from <date>". **The report** gains a `### Recordings` table (Recording, Length, Words) before `### Segments`.
  - **README** "Layout" (`transcripts.py`) and "Narration" (a "Kept words" bullet, the record and the report). **The narration skill** step 2 says a rerun on unchanged recordings skips Whisper, when to use `--fresh`, and what `transcripts` holds.
  - **Tests** (`tests/test_narration.py`; the fake WhisperX now lists the recordings it `transcribed`):
    - a second run on the same recordings never calls `_whisperx`, gives the same Segments and Hooks, and says "reused from <date>" in the JSON, the record and the report
    - a changed recording is transcribed again and the other reused
    - another `--model` misses the kept words, and each model keeps its own
    - `--fresh` transcribes every recording again, and its words replace the old ones
    - a take the aligner already checked isn't aligned again, keeps its score, and is aligned again with `--fresh`
    - a kept file that can't be read is transcribed again
  - No new GLOSSARY term.
  - Rerunning Narration still rewrites `narration.json`, so scenes still need `scenes check` afterwards. That is expected.
  - the fast suite: 509 passed, after merging spec 24
