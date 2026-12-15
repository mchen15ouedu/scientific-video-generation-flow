# 35: Charts break the line at data gaps, and the source line has one date

**What to build:** A line chart doesn't draw a straight line across years with no data, and a graphic's source line shows one retrieval date, the real one.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] A line chart breaks its line wherever one or more periods (years for annual, months for monthly) are missing between two values, whether the provider had no data or the 80% rule left them out
- [ ] A gap longer than a set span (for example 5 years) gets a faint "no data" label, in both layouts
- [ ] The source line never shows two retrieval dates:
  - `graphics build` refuses (or strips, with a note) a citation that carries its own "retrieved" date
  - the research skill tells the agent not to put a retrieval date in an `agency-dataset` citation, because Graphics adds the real one
- [ ] Tests cover a series with a gap and a citation carrying a date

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
