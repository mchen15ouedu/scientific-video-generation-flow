# 10: First Master render

**What to build:** A watchable 16:9 Master is rendered from a Production's Timed Script and Narration, with a simple title card for each Segment and the creator's chosen music under the voice.

**Blocked by:** 09 (Narration cleanup)

**Status:** ready-for-agent

- [ ] Remotion renders a 1080p 16:9 Master whose cuts follow the Narration's real Segment timings
- [ ] Each Segment shows a title card in the chosen brand style, or a plain default style if no brand has been chosen yet
- [ ] The creator names or drops a music track for the Production. It is mixed under the Narration and dips while the creator speaks
- [ ] If the Master runs past 7 minutes, whole sentences are proposed for cutting and every cut is flagged for Release Approval. Individual words are never spliced
- [ ] The same timeline can also produce a 9:16 layout, which ticket 14 uses (ADR 0002)
- [ ] Node.js is installed, with the creator's OK
- [ ] Peak memory during the render is measured and stays under about 8 GB
