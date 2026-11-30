# 09: Narration cleanup

**What to build:** The creator drops a recording named after a Production into the drop folder, and gets clean Narration for every Segment and Hook, ready for rendering.

**Blocked by:** 03 (Style Guide + Timed Script)

**Status:** ready-for-agent

- [ ] A recording whose name starts with the Production code is picked up from the drop folder. This works with a local folder now, and with the Drive folder once ticket 06 is done
- [ ] The recording is transcribed with word timings and matched to the Timed Script's Segments and Hooks
- [ ] When a line was said more than once, the last clean take is kept
- [ ] Long pauses are trimmed, light noise reduction is applied, and the volume is levelled
- [ ] A matching report in the Production Doc lists each Segment's duration, any lines that couldn't be matched, and the measured speaking pace
- [ ] The measured pace feeds into future Timed Script length estimates
- [ ] ffmpeg is installed, with the creator's OK
- [ ] All media stays in the media folder outside OneDrive
