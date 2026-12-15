# 42: Claims about a dataset are checked against the data itself

**What to build:** When a line describes an agency dataset (how long it runs, whether it is unbroken, how much a value changed), the pipeline checks the line against the data it fetches. Today, Research writes those claims from the station's web page. The data is first fetched at Graphics, after Script Approval, when the wording is locked. Nothing compares the two.

**Blocked by:** None (can start immediately). Fixing a line it catches after approval needs spec 37 (reopen).

**Status:** ready-for-agent

- [ ] **`graphics build` reports coverage.** For each chart, the report lists the first and last period with data and every missing or dropped period. Dropped periods are those the 80% rule left out. The report goes in its JSON output and in the doc's Graphics table.
- [ ] **The graphics skill checks coverage words.** It compares the Shot's lines and the Source's `finding` with the report: "every month", "every year", "continuously", "unbroken", and "since YYYY" when the data starts later. When a line overstates coverage, the skill tells the creator which line and what the data shows. It does not edit the script.
- [ ] **The graphics skill checks the numbers the lines quote.** These are the change or level a line states (for example "about 50 centimeters higher"), computed from the same data the chart plots. The skill notes any difference beyond the line's rounding.
- [ ] **Research can check before the script is written.** A `graphics probe P### <spec>` command fetches a dataset and prints its coverage and summary values without building stills. The research skill uses it for every `agency-dataset` Source a provider serves, so the `finding` matches the data before Script Approval.
- [ ] **Tests** cover a series with a long gap against a line saying "every month since", and a quoted change that matches within rounding.

## Comments

- Found 2026-12-11 in the first real-Idea test, building P001's chart after Script Approval. The approved line reads "At The Battery, Manhattan's tip, a tide gauge has measured the water every month since 1856." The S1 finding and claim say the same.
  - NOAA's monthly means for station 8518750 have no data for 1861 or 1879 to 1892, and only 7 months for 1920.
  - The chart shows that gap, though spec 35 means its line still runs straight across it.
  - The other number in the lines was right. The 2020 to 2024 annual-mean average is 0.503 m above the 1856 to 1860 average, which matches "about 50 centimeters, or 20 inches, higher".
- The research agent took "every month since 1856" from the station page's description of the record, and nothing fetched the data until Graphics.
