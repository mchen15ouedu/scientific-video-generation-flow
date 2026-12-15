# 49: Narration keeps its transcript between runs

**What to build:** Rerunning Narration on recordings it has already heard takes seconds, not 15 minutes. Today every `narration process` run transcribes every recording again with WhisperX, even when the recordings haven't changed and only the Timed Script or the matcher did.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] **Cache each recording's words** under the Production's narration folder, keyed by the recording's sha256 (the registry already stores it), the Whisper model, and the transcriber's settings (`CHUNK_SECONDS`, batch size, aligner).
  - A run reuses the cached words when the key matches, and transcribes only new or changed recordings.
  - Decoding to 48 kHz for cutting still runs; it's fast.
- [ ] **Say which recordings were reused.** The JSON output and the Narration report list, per recording, "transcribed" or "reused from <date>".
- [ ] **A flag forces a fresh transcription**, for example `--fresh`, for a new model or a suspect cache.
- [ ] **Alignment checks are cached too** (spec 43's `transcriber.align`), keyed by recording, span and line text, so an unchanged line isn't aligned again.
- [ ] **Tests** cover:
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
