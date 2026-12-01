# 10: First Master render

**What to build:** A watchable 16:9 Master is rendered from a Production's Timed Script and Narration, with a simple title card for each Segment and the creator's chosen music under the voice.

**Blocked by:** 09 (Narration cleanup)

**Status:** resolved

- [x] Remotion renders a 1080p 16:9 Master whose cuts follow the Narration's real Segment timings
- [x] Each Segment shows a title card in the chosen brand style, or a plain default style if no brand has been chosen yet
- [x] The creator names or drops a music track for the Production. It is mixed under the Narration and dips while the creator speaks
- [x] If the Master runs past 7 minutes, whole sentences are proposed for cutting and every cut is flagged for Release Approval. Individual words are never spliced
- [x] The same timeline can also produce a 9:16 layout, which ticket 14 uses (ADR 0002)
- [x] Node.js is installed, with the creator's OK
- [x] Peak memory during the render is measured and stays under about 8 GB

## Comments

- Merged into integration/media-pipeline-v1 as df7dad6.
- Real render of a sample Production: 6:54 Master, 7 min 44 s at concurrency 4, peak RAM about 1.8 GB.
- The Remotion source is in remotion/, but it is installed and run from C:\media_pipeline_data\remotion, so node_modules and Chrome stay out of OneDrive.
- Title-card fonts load from Google Fonts at render time, so a render needs network access.
- The brand styles were checked on stills only, since no brand has been chosen.
- The mix was checked by measurement, not by listening.
