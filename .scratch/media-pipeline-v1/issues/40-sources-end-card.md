# 40: The Master ends on a held card listing every Source

**What to build:** The last frame of every Master holds on an end card listing every Source in its Research Brief: the literature and agency data the video rests on. It stays on screen long enough to read or pause on, and the description carries the full citations with links.

**Blocked by:** None (can start immediately). The description part needs the release stage.

**Status:** done 2026-12-16

- [x] **The card is built in Remotion.** A `SourcesCard` composition, drawn after the last Segment in `Master.tsx`, with its length added by the Python timeline (`timeline.py` / `master.py`).
  - It shows each Source in short form: authors (first author et al.), year, title, and journal or agency, in Source ID order.
  - It uses the brand's colors and fonts, or the fallback style.
- [x] **It holds long enough.** About 8–12 s, made configurable in the brand settings. The music fades under it. The narration has ended, so there's no voice over it.
- [x] **Every Source fits legibly.** Up to 15 Sources have to fit at 16:9 at a readable size: two columns, with a smallest font size that is checked.
  - If they don't fit, the card splits into pages, each held for a set time. The last page is the final frame, so a viewer who pauses at the end sees Sources.
  - A layout check refuses a card whose text would fall below the minimum size or overflow, like the graphics layout checks.
- [x] **It says what it is.** A title such as "Sources", and one line: "Full citations and links in the description."
- [x] **Shorts get a lighter version.** The 9:16 Shorts end on a short card with only the Sources their own lines cite, or a single line, "Sources: see the full video", if those don't fit. Decide which. The creator didn't choose, so the default holds until they say otherwise: the Short's own cited Sources, falling back to the single line when they don't fit one 9:16 page (or the Short cites none).
- [x] **The description gets full citations.** When the release stage exists, the video description lists every Source's full citation with its DOI or link. Built by spec 57 on 2026-12-18 (see the comments). Before that it waited on ticket 16 (release details), which writes the description. Everything it needs is already in `research-brief.json` (each Source's `citation`, `doi`, `link`), and the card's note already points viewers there.
- [x] **A still is rendered for checking.** The card renders in both layouts during the render stage, and is linked in the Production Doc so the creator sees it before Release Approval.
- [x] **Tests** cover 5 and 15 Sources (one page vs. split pages), a very long citation (wrapped and shortened, never overflowing), and the card being the last frame.

## Comments

- From the creator, 2026-12-10: "The last frame of the video should pause on all the literatures that we collected to support this video."
- Today `remotion/src/Master.tsx` ends with the last Segment's title card and Shots: there's no end card. Graphics print their own Source line, but the video as a whole never lists its Sources, and there's no release stage yet to write a description.
- P001 has 15 Sources, the most a Brief allows, so the 15-Source layout is the real case to design for.
- 2026-12-16, built.
  - **How it works** (`sources_card.py`, new):
    - `short_form` reads each Source's citation: the first author's surname with "et al." when there are more (an agency's name as written), the year, the title, and the journal or agency without volume and pages. A citation that doesn't read that way keeps its words.
    - `master_card` lays the card out in pixels for 16:9 and 9:16, the way `layout` fits graphic text: numbered Sources in Source ID order, two columns at 16:9, one at 9:16 (clear of the phone's header, buttons and bottom band), a title "Sources" and the line "Full citations and links in the description."
    - Sizes are fractions of the canvas's short side. Sources start at 3% and shrink to the largest size that gives the fewest pages, never below `MIN_SIZE` (2%: 21.6 px on 1080, about a graphic's credit line). A Source past 3 lines has its title shortened with "…", so up to 15 Sources always fit one 16:9 page. P001's real 15 fit one 16:9 page at 22.6 px (one title shortened) and take 2 pages at 9:16.
    - Sources that don't fit one page go on more, each held `hold_seconds`; the last page ends on the last frame. The 9:16 layout check shares the 16:9 card's time among its pages.
    - `problems` is the layout check: text below 2%, a line wider than its box, or a block past the card's area. `master_card` and `short_card` refuse a card with any ("The Sources card can't be laid out legibly. Nothing written.").
    - `short_card`: the Sources a Short's own lines cite (Hook and Segments; News Pegs left out), if they fit one 9:16 page, else "Sources: see the full video".
  - **Timeline** (`timeline.build`, `short_timeline.build`): with a card, the last Segment (or a Short's last visual) ends when the last Narration ends, the card holds to the last frame, and the music fades out under the card instead of over `TAIL`. No voice plays over it. `master_seconds`, `short_seconds` and the length flags count the card, so a Master now reaches 7:00 ten seconds sooner. Built without a card (the Scenes stage's Shot windows), the old `TAIL` stays.
  - **Brand settings:** `brand/brand.json` gets `sources_card` (`hold_seconds` 10, allowed 5 to 20; `short_hold_seconds` 3, allowed 1 to 10), in the schema too. `brand.sources_card` resolves the style's colours (background, text, muted, accent), heading font for the title and body font for the Sources. A value outside its range is refused.
  - **Remotion:** new `remotion/src/SourcesCard.tsx` draws the laid-out canvas for the frame it's on (title and note fade in, then each page). `Master.tsx` and `Short.tsx` draw it after the last Segment (over the captions in a Short). `Root.tsx` adds the still compositions `SourcesCard` and `SourcesCardVertical`; `sample.ts` has a two-Source `SAMPLE_CARD`; the types are in `timeline.ts` and `shortTimeline.ts`. `fonts.ts` now loads Source Sans 3 (field-notes' body font). `tsc --noEmit` passes. No real render was run.
  - **Stills:** `render master` (16:9) renders a still of each card page in both layouts through `remotion.render_stills` into `<data>/productions/P###/master/sources-card/` (`16x9.1.png`, `9x16.1.png`, ...) and links them in the doc's `## Master` section ("**Sources card.** The last 10 s hold on a card listing all 15 Sources ..."). A `--layout 9:16` check renders none.
  - **The record:** `master.json` gets `sources_card` (`sources`, `seconds`, `pages` per layout, `stills` per layout). `shorts.json` gets each Short's `sources_card` (`sources`, `fallback`, `seconds`). `render plan` and `render shorts-plan` print them too. The doc's `## Shorts` lists what each Short's card shows.
  - **Docs:** README "Master render" and "Shorts" (and the module list), the render skill (steps 2 to 5, no renumbering), and a new GLOSSARY term, **Sources card**.
  - **Tests:**
    - `tests/test_sources_card.py` (new): the Master's last frame is the card, listing every Source in short form in ID order; it holds the brand's 10 s, with the music fading under it and no voice; the hold is a brand setting, and one out of range is refused; the title and note; the plain style, then the chosen one; stills in both layouts linked in the doc and the record; plan counts the card; the 9:16 check ends on it with no stills; 5 Sources on one page; 15 on one 16:9 page in two columns at 21.6 px or more, split into 9:16 pages ending on the last frame; 24 split into 16:9 pages each held its time; a very long citation and an unbroken 400-character one wrapped and shortened, never overflowing; the layout check catching small and overflowing text; short forms of six real-style citations; each Short's card with its own cited Sources; the one-line card when they don't fit or none are cited; shorts.json and the doc.
    - Updated for the card being the last frame: `tests/test_master.py` (length and last Segment), `tests/test_shorts.py` (length, last visual, plan), `tests/test_graphics_master.py` (the last Shot holds until the card). `tests/fake_render.py` fakes `render_stills`, which `conftest.py`'s `render_tools` now swaps in.
    - the fast suite: 632 passed after merging integration dd46e70 (603 on the branch before it)
  - **Follow-ups:**
    - The Scenes stage still plans the last Shot's window with the old 3-s `TAIL` (`scenes._windows`), so that Shot's scene is checked 3 s longer than the Master shows it. Harmless, but worth aligning when spec 50's code is next touched.
    - The first real `render master` is the first look at the card and its stills. Check the 22.6-px P001 card on a phone.
    - On-screen text "Sources: see the full video" comes from this spec. GLOSSARY lists "full video" under Master's words to avoid, but this line is for viewers, not the pipeline's vocabulary.
- 2026-12-18, the description box is closed by spec 57: `package copy P###` lists every Source of the Research Brief in the Master's description, numbered as on this card, each with its full `citation` and `https://doi.org/<doi>`, else its `link` (`release_copy._master_parts`). Each Short's description names its own card's Source IDs and points to the Master's description for the links. Ticket 16 uploads it.
