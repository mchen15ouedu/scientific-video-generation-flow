# 11: Chart and map Shots

**What to build:** Segments whose visual direction calls for data get real charts and maps, built from real datasets, in both 16:9 and 9:16.

**Blocked by:** 10 (First Master render)

**Status:** resolved

- [x] Charts and maps are built from datasets named in the Research Brief, and each graphic shows its Source
- [x] Every graphic exists in both 16:9 and 9:16 layouts (ADR 0002)
- [x] Graphics can be prepared right after Script Approval, and are fitted to the real Segment durations once the Narration arrives
- [x] In the Master, they replace the title cards for their Segments

## Comments

- Merged to integration/media-pipeline-v1 as 239dfce.
- Real renders on a hand-edited sample (two USGS datasets added) produced a 6:54 Master in 16:9 and 9:16 plus 3 Shorts, with peak RAM about 2.1 GB.
- Graphics were checked only in the plain fallback brand style.
- Diagram Shots still show title cards, because they are outside this ticket.
- A render needs network access for the data and for Google Fonts.
- The order of the doc's `## Graphics` and `## Narration` sections depends on which stage runs first.
