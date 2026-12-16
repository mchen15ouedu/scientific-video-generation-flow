# 35: Charts break the line at data gaps, and the source line has one date

**What to build:** A line chart doesn't draw a straight line across years with no data, and a graphic's source line shows one retrieval date, the real one.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] A line chart breaks its line wherever one or more periods (years for annual, months for monthly) are missing between two values, whether the provider had no data or the 80% rule left them out
- [x] A gap longer than a set span (for example 5 years) gets a faint "no data" label, in both layouts
- [x] The source line never shows two retrieval dates:
  - `graphics build` refuses (or strips, with a note) a citation that carries its own "retrieved" date
  - the research skill tells the agent not to put a retrieval date in an `agency-dataset` citation, because Graphics adds the real one
- [x] Tests cover a series with a gap and a citation carrying a date

## Comments

- Found 2026-12-09 in the first real-Idea test, on P001's chart of The Battery (NOAA 8518750, annual mean, 1856–2025). NOAA's record has a gap around 1879–1893, and the line runs straight across it as if sea level had risen smoothly over those years. Stills: `C:\media_pipeline_data\productions\P001\graphics\seg3.shot2.16x9.png` and `.9x16.png`.
- The same stills print "…(data retrieved 2026-12-02). Data retrieved 2026-12-09." The first date came from the citation the agent wrote into the Research Brief, and the second is the build's real fetch.
- Otherwise the chart was right: the rise of about 0.5 m matches the script's "about 50 centimeters", both layouts fit, nothing overlaps, and the build took 20 s with a 1.1 GB peak.
- 2026-12-10: in P001's rewritten Brief I left the retrieval date out of the Battery dataset's citation, and `research write` accepted it. So the research skill only needs to tell the agent to leave the date out, and Graphics keeps adding the real one.
- 2026-12-11: rebuilt P001's chart as `seg5.shot1`. The source line now shows one date, "Data retrieved 2026-12-11.", because the Brief's citation no longer carries its own. The line still runs straight across three gaps:
  - 1861 (no data)
  - 1879 to 1892 (no data)
  - 1920 (only 7 months, so the 80% rule left it out)

  The plot draws 154 points for 155 years with data. Stills: `C:\media_pipeline_data\productions\P001\graphics\seg5.shot1.16x9.png` and `.9x16.png`. Spec 42 covers the script line that this gap contradicts.
- 2026-12-16, built.
  - **How it works:**
    - `charts.gaps` lists each stretch of missing periods between two values (year, month or day, by the series), whether the provider had no value or the 80% rule left it out. Spec 42 can build its coverage report on it.
    - `charts.lay_out` cuts the line into runs at every gap and thins each run on its own. The asset keeps `line` as the points and adds `breaks`, the index of each point after a gap. Assets built before this have no `breaks` and still draw as one line.
    - **The set span is 5 years** (`charts.NO_DATA_YEARS`): a gap longer than 5 years gets a faint band and a "no data" label, in both layouts and for bar charts too. P001's 1879 to 1892 gap (14 years) gets one. Its one-year gaps (1861, and 1920 left out by the 80% rule) only break the line. I chose a fixed span over a share of the chart because it's easy to state and check against a script line. The label sits over the gap, inside the plot, on the side away from the values at the gap's edges.
    - Each bar now takes the width of its own period, so a bar next to a gap stays in its year instead of spilling over.
    - `remotion/src/Graphic.tsx` draws each run as its own path, traced left to right at one pace, so the pen lifts across each gap. A lone value between two gaps shows as a dot. The band and the label fade in with the other labels.
    - **The source line:** `graphics build` strips the citation's own date rather than refusing it. `graphics._citation` takes out phrases like "(data retrieved 2026-12-02)", "Accessed 2 December 2026" and ", retrieved 2026-12-02", and the line keeps only the day the data was fetched. It doesn't refuse because the Research Brief can't change once a Production has Script Approval (`research._doc_ready`). A refusal would block the build until spec 37's reopen.
    - The research skill's field rules (step 6) say an `agency-dataset` citation carries no retrieval or access date. The graphics skill (step 4) says to pass the build's notes on to the creator.
  - **The record:** graphics.json gets `notes[]`, one per Source whose citation carried its own date. The same list is in the build's output and under "Notes from the build" in the doc's `## Graphics`. A chart asset gets `breaks` and `no_data[]` (`from`, `to`, `x`, `w`, `label`). README "Graphics" describes them.
  - **Tests** (`tests/test_graphics.py`; `tests/fake_data.py` lets a tide station miss months or whole years):
    - a line breaks wherever years have no data or were left out by the 80% rule, in both layouts (runs of 5, 4, 4 and 7 years)
    - only the gap of more than 5 years gets a "no data" label, for a line and for bars. In both layouts the band covers exactly the missing years, nothing is drawn inside it, the label stays inside the plot and off the data, and each bar sits in its own year.
    - the source line shows one date for three dated citation forms, and the note names the Source and the date taken out. An undated citation gives no notes.
    - Remotion typecheck passes (dev-notes recipe). Nothing was rendered.
    - the fast suite: 509 passed
