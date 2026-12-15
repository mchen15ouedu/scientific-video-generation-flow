# 40: The Master ends on a held card listing every Source

**What to build:** The last frame of every Master holds on an end card listing every Source in its Research Brief: the literature and agency data the video rests on. It stays on screen long enough to read or pause on, and the description carries the full citations with links.

**Blocked by:** None (can start immediately). The description part needs the release stage.

**Status:** ready-for-agent

- [ ] **The card is built in Remotion.** A `SourcesCard` composition, drawn after the last Segment in `Master.tsx`, with its length added by the Python timeline (`timeline.py` / `master.py`).
  - It shows each Source in short form: authors (first author et al.), year, title, and journal or agency, in Source ID order.
  - It uses the brand's colors and fonts, or the fallback style.
- [ ] **It holds long enough.** About 8–12 s, made configurable in the brand settings. The music fades under it. The narration has ended, so there's no voice over it.
- [ ] **Every Source fits legibly.** Up to 15 Sources have to fit at 16:9 at a readable size: two columns, with a smallest font size that is checked.
  - If they don't fit, the card splits into pages, each held for a set time. The last page is the final frame, so a viewer who pauses at the end sees Sources.
  - A layout check refuses a card whose text would fall below the minimum size or overflow, like the graphics layout checks.
- [ ] **It says what it is.** A title such as "Sources", and one line: "Full citations and links in the description."
- [ ] **Shorts get a lighter version.** The 9:16 Shorts end on a short card with only the Sources their own lines cite, or a single line, "Sources: see the full video", if those don't fit. Decide which.
- [ ] **The description gets full citations.** When the release stage exists, the video description lists every Source's full citation with its DOI or link.
- [ ] **A still is rendered for checking.** The card renders in both layouts during the render stage, and is linked in the Production Doc so the creator sees it before Release Approval.
- [ ] **Tests** cover 5 and 15 Sources (one page vs. split pages), a very long citation (wrapped and shortened, never overflowing), and the card being the last frame.

## Comments

- From the creator, 2026-12-10: "The last frame of the video should pause on all the literatures that we collected to support this video."
- Today `remotion/src/Master.tsx` ends with the last Segment's title card and Shots: there's no end card. Graphics print their own Source line, but the video as a whole never lists its Sources, and there's no release stage yet to write a description.
- P001 has 15 Sources, the most a Brief allows, so the 15-Source layout is the real case to design for.
