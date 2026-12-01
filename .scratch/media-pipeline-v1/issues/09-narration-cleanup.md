# 09: Narration cleanup

**What to build:** The creator drops a recording named after a Production into the drop folder, and gets clean Narration for every Segment and Hook, ready for rendering.

**Blocked by:** 03 (Style Guide + Timed Script)

**Status:** resolved

- [x] A recording whose name starts with the Production code is picked up from the drop folder. This works with a local folder now, and with the Drive folder once ticket 06 is done
- [x] The recording is transcribed with word timings and matched to the Timed Script's Segments and Hooks
- [x] When a line was said more than once, the last clean take is kept
- [x] Long pauses are trimmed, light noise reduction is applied, and the volume is levelled
- [x] A matching report in the Production Doc lists each Segment's duration, any lines that couldn't be matched, and the measured speaking pace
- [x] The measured pace feeds into future Timed Script length estimates
- [x] ffmpeg is installed, with the creator's OK
- [x] All media stays in the media folder outside OneDrive

## Comments

- Merged into integration/media-pipeline-v1 as 8988885.
- Only tested end to end on a text-to-speech reading, not a real phone recording of the creator's voice.
- The clean-take rules were tuned on one run and may need adjusting on real speech.
- Narration is refused until Script Approval.
- The WhisperX stdout redirect is confirmed by the real run but has no unit test.
- The last five criteria (Pickup / Google items) belong to ticket 06 and were left unticked.
