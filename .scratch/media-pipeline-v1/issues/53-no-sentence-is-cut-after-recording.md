# 53: No sentence is cut after recording; a long video runs long

**What to build:** Once the creator has recorded a script, every sentence of it plays. A Master past 7 minutes or a Short past 60 seconds is rendered whole and flagged for Release Approval with its length. The render stage no longer proposes or accepts sentence cuts.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-15

- [x] **No cuts.** Remove `--cut` from `render master` and `render shorts`, along with `cut_candidates` and `cut_problems` in `timeline.py` and `short_timeline.py`, and step 3 of the render skill.
- [x] **Length becomes a flag.**
  - A Master over 7:00 gets a flag: "The Master runs 7:28, past 7:00: for Release Approval."
  - A Short over 60 s gets the same kind of flag.
  - The existing flags stay: a Master under 4:00, and a short answer ending after 30 s.
- [x] **Length is still controlled before recording.** Script Approval keeps using the creator's measured pace to aim for 4 to 7 minutes and 30 to 60 s Shorts. The difference is that a recording running long is accepted, not trimmed.
- [x] **ADR 0005 is updated.** Its line "After recording, the agent may cut only whole sentences" becomes "After recording, nothing is cut", with the creator's reason.
- [x] **Decide the Short ceiling** with the creator. The creator didn't choose, so the default holds. YouTube has accepted Shorts up to 3 minutes since October 2024, and Instagram Reels go to 3 minutes too, so 60 s is now the channel's own target, not a platform limit. One catch: YouTube blocks a Short over 1 minute that gets a Content ID claim, so the music under a long Short must not carry one. Default: a Short may run past 60 s, flagged, up to 3 minutes.
- [x] **Rerun P001 with no cuts** (after spec 52). From the current Narration that is about 7:28 for the Master and 67.5 s and 61.8 s for Shorts 2 and 3, plus whatever spec 52 puts back.
- [x] **Tests:**
  - a Master over 7:00 renders whole with a length flag
  - a Short over 60 s renders whole with a length flag
  - `--cut` is gone from the CLI

## Comments

- 2026-12-15, the creator, after watching the animated P001: "If the video got longer, I think it should be ok. But cutting the complete sentences is not a good idea."
- 2026-12-15, context.
  - The current P001 render cut 4 sentences from the Master (29.2 s) and 3 from the Shorts. Each cut makes the voice jump from one sentence to a later one, and the scene loses the beats for that sentence.
  - The cuts came from the 7-minute Master and 60-second Short limits (`timed_script.MASTER_SECONDS`, `SHORT_SECONDS`), with whole sentences as the only cut allowed (ADR 0005).
- 2026-12-15, the creator: "Yes, fix both now" (this spec and spec 52).
- 2026-12-15, built.
  - **Removed:**
    - `--cut` on `render master` and `render shorts`
    - `cut_candidates`, `cut_problems`, `kept_ranges`, `kept_lines` and `cut_seconds` (`timeline.py`, `short_timeline.py`)
    - `audio.cut_wav`
    - the `cuts` fields of master.json, shorts.json and the registry
    - `over_by` and `cut_candidates` in `render plan` and `render shorts-plan`
    - the render skill's cut step
  - **Added:**
    - The Master flag, as P001 got it: "The Master runs 7:56 (475.9 s), past 7:00: for Release Approval." The Short flag: "Short 2 runs 1:17, past 1:00: for Release Approval."
    - `timed_script.SHORT_CEILING` (180 s). A Short past it is refused, telling the creator to give it fewer Segments or record it shorter. `render shorts-plan` prints the ceiling.
  - **ADR 0005** now says nothing is cut after recording, with the creator's words, and that inside a sentence only measured silence is shortened (spec 52).
  - **The render skill** has no cut step. It tells the creator a Short past 60 s is fine on YouTube and Instagram, and warns about Content ID on Shorts over a minute.
  - **Tests:**
    - in `tests/test_master.py`: a Master over 7:00 renders whole with a flag; `render plan` flags it and offers nothing to cut; the music dips under every word; `--cut` is gone
    - in `tests/test_shorts.py`: a Short over 60 s renders whole with a flag; one past 3:00 is refused; `--cut` is gone
    - the fast suite: 451 passed
- 2026-12-15, P001 rendered with no cuts, after spec 52's Narration rerun and a fresh `scenes check`.
  - **Master:** 7:56 (475.9 s), flagged past 7:00. The short-answer flag moves from 31.4 s to 32.4 s, since the voice before it is whole now.
  - **Shorts:** 37.5 s; 77.3 s (flagged past 1:00); 64.1 s (flagged past 1:00).
  - Audio and video streams match in each file, and no silence runs past 1.5 s.

