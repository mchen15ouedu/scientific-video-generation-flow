# 14: Shorts

**What to build:** Each Production gets 3 Shorts rendered natively in 9:16 from its Segments. Each opens with its spoken Hook and has burned-in captions.

**Blocked by:** 10 (First Master render)

**Status:** resolved

- [x] Short 1 covers the Question and its 30-second answer. Shorts 2–3 each cover one of the two evidence Segments chosen in the Timed Script, framed as a small question
- [x] Each Short opens with its recorded Hook and runs 30–60 seconds
- [x] Captions are burned in, timed to the Narration's word timings
- [x] Shorts are built from the same Shots and Narration as the Master, never cropped from it (ADR 0002)
- [x] Any Shot that has no 9:16 layout falls back to a 9:16 title card, never a crop

## Comments

- Merged to integration/media-pipeline-v1 as 75e419d.
- Real render of 3 Shorts from a sample Production: 43.8 s, 57.5 s (after cutting 2 sentences) and 49.7 s; 5 min 40 s total, peak RAM about 2 GB.
- The 9:16 fallback is proven with a synthetic asset; ticket 11's lookup must be wired into `shorts.vertical_asset`.
- Caption keep-clear zones come from brand.json's approximate boxes, not real platform overlays.
- The mix was checked by measurement, not by listening.
- Ticket 11 wired its 9:16 graphics into Shorts through `shorts.vertical_asset` and the Short timeline.
