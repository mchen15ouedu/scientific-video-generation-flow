# 42: Claims about a dataset are checked against the data itself

**What to build:** When a line describes an agency dataset (how long it runs, whether it is unbroken, how much a value changed), the pipeline checks the line against the data it fetches. Today, Research writes those claims from the station's web page. The data is first fetched at Graphics, after Script Approval, when the wording is locked. Nothing compares the two.

**Blocked by:** None (can start immediately). Fixing a line it catches after approval needs spec 37 (reopen).

**Status:** done 2026-12-16

- [x] **`graphics build` reports coverage.** For each chart, the report lists the first and last period with data and every missing or dropped period. Dropped periods are those the 80% rule left out. The report goes in its JSON output and in the doc's Graphics table.
- [x] **The graphics skill checks coverage words.** It compares the Shot's lines and the Source's `finding` with the report: "every month", "every year", "continuously", "unbroken", and "since YYYY" when the data starts later. When a line overstates coverage, the skill tells the creator which line and what the data shows. It does not edit the script.
- [x] **The graphics skill checks the numbers the lines quote.** These are the change or level a line states (for example "about 50 centimeters higher"), computed from the same data the chart plots. The skill notes any difference beyond the line's rounding.
- [x] **Research can check before the script is written.** A `graphics probe P### <spec>` command fetches a dataset and prints its coverage and summary values without building stills. The research skill uses it for every `agency-dataset` Source a provider serves, so the `finding` matches the data before Script Approval.
- [x] **Tests** cover a series with a long gap against a line saying "every month since", and a quoted change that matches within rounding.

## Comments

- Found 2026-12-11 in the first real-Idea test, building P001's chart after Script Approval. The approved line reads "At The Battery, Manhattan's tip, a tide gauge has measured the water every month since 1856." The S1 finding and claim say the same.
  - NOAA's monthly means for station 8518750 have no data for 1861 or 1879 to 1892, and only 7 months for 1920.
  - The chart shows that gap, though spec 35 means its line still runs straight across it.
  - The other number in the lines was right. The 2020 to 2024 annual-mean average is 0.503 m above the 1856 to 1860 average, which matches "about 50 centimeters, or 20 inches, higher".
- The research agent took "every month since 1856" from the station page's description of the record, and nothing fetched the data until Graphics.
- 2026-12-16, built.
  - **How it works:**
    - `charts.coverage(series, how)` reports what a chart's data holds, as fetched: `first` and `last` period with a value, `values`, every stretch with none (`missing`, from spec 35's `charts.gaps`), and every period the 80% rule leaves out (`dropped`, from the new `charts.dropped`, with how many values it had of how many). `charts.aggregate` is unchanged for its callers; both share `charts._groups`.
    - `charts.summary(series, spans)` gives, from the series as the chart plots it: `low`, `high`, the mean of two spans (by default the first and last 5 years, `charts.SUMMARY_YEARS`), the `change` between them, and the least-squares `trend_per_decade`.
    - New module `data_claims`. `data_claims.check(texts, report)` reads each sentence:
      - Coverage words: "every day/month/year" (or "each"), "continuously", "unbroken", "uninterrupted", "without a break/gap". Each is flagged when the data has no value for a whole such period. After "since YYYY" only the periods from that year on count. "since YYYY" itself is flagged when the data starts later.
      - Numbers: each quantity in a unit of what the series measures (length, flow, temperature) is converted to the series' unit. It is compared, within half its last significant place (50 is ± 5, 0.5 is ± 0.05), with the trend (after "a decade" or "a year"), the change (a change word within 6 words), or else the nearest level.
    - `graphics.build` runs both for every chart, on the Shot's lines and its Source's `finding`. A reused graphic after a reopen keeps its coverage and summary, and its checks are run again, since the finding may have changed. Nothing changes the Timed Script or the Research Brief.
    - `graphics.probe(spec)` is the core spec 33 can call: it checks a probe spec whole (`graphics.probe_problems`), fetches one series, and returns `provider`, `dataset`, `url`, `retrieved`, `aggregate`, `coverage`, `summary` and `checks`. It builds no still and writes nothing. `graphics.chart_report(fetched, how, spans)` is the same report from a `Fetched` a caller already has, for 33's logged fetch.
    - CLI: `graphics probe P### <spec.json|->`. It refuses an unknown Production and needs no Script Approval. The spec is `{"data": <a chart's data request>, "aggregate", "compare": [two {"from", "to"} spans], "check": [sentences]}`.
  - **The record:** a chart in `graphics.json` gets `coverage`, `summary` and `checks` (`coverage[]`: `where`, `text`, `says`, `data`; `numbers[]`: `where`, `text`, `says`, `value`, `within`, `unit`, `kind`, `data`, `data_is`, `matches`). `build` prints the three per chart under `report`. The doc's `## Graphics` table has a Coverage column ("1990-01 to 2019-12; no data: 1995, 2000 to 2007, 2012-01 to 2012-05; left out (under 80%): 2012 (7 of 12 months)"). A "Checked against the data" list names each line or finding that overstates coverage or quotes a number off by more than its rounding.
  - **Skills:** the graphics skill's step 5 has a sub-section "Check what the lines say about the data": read `report`, check coverage claims in any wording and each quoted number (with `graphics probe` and `compare` when the check compared the wrong thing), never edit the script, and report each mismatch. Fixing a line needs `/reopen-script` (ADR 0006). Step 6 passes them on. **Box 4's research line is here:** the research skill's step 4 ends with "Check each agency dataset against its data", which runs `graphics probe` with the draft finding in `check` for every `agency-dataset` Source a provider serves. Its `allowed-tools` adds `graphics probe *`. Spec 33 can build its step around it.
  - **README:** "Graphics" names `graphics probe` and `graphics.probe`, adds a "Coverage and checks" bullet, and lists the new record fields. The module list adds `data_claims.py`.
  - **New GLOSSARY term:** **Coverage** (Productions).
  - **Tests** (`tests/test_graphics.py`, the `data_services` fake with The Battery missing 1995, 2000 to 2007 and five months of 2012):
    - `build` reports each chart's first and last month, the three missing stretches and 2012 left out (7 of 12 months), in its output, `graphics.json` and the doc's table
    - a line saying "every month since 1990" and a finding saying the same are flagged with "The data has no value for 1995, 2000 to 2007, 2012-01 to 2012-05."; in "continuously since 1985", "continuously" is flagged for the same gaps and "since 1985" with "The data starts in 1990-01."; the doc lists them; the Timed Script is untouched
    - "about 5 centimeters, or 2 inches, higher" matches the data's change (0.05 m) within its rounding and stays out of the doc; "about 9 centimeters higher" doesn't, and the doc says what the data gives. The summary's means, change and trend are checked against values worked out by hand from the fake.
    - `graphics probe` on a Production with no Research Brief prints coverage, the `compare` spans' means (2012 left out), the change and the checks of a draft finding, renders no still, and writes no file
    - `graphics.probe` called directly, with no paths, returns the same coverage and the first and last 5 years by default
    - a probe spec with problems is refused whole, listing each, before anything is fetched; an unknown Production is refused
  - **Checked on P001's real data, read-only:** the NOAA response kept at `C:\media_pipeline_data\productions\P001\graphics\raw\seg5.shot1.1.1.json`, run through `charts.coverage`, `charts.summary` and `data_claims.check`, flags the approved line's "every month" with "The data has no value for 1861, 1879 to 1892, 1920-01 to 1920-05.", and leaves 1920 out of the annual chart (7 of 12 months). The 2020 to 2024 mean is 0.503 m above 1856 to 1860, so "about 50 centimeters, or 20 inches" matches. Nothing was fetched or written.
  - the fast suite: 652 passed; 705 passed after merging the integration tip 320867f (specs 40, 54)
- 2026-12-17, code review fixed.
  - **Found:** `data_claims._numbers` compared sizes only, so "about 50 centimeters higher" matched a 0.5 m fall.
  - **Changed:** a change or a trend keeps its sign when a word near it says which way it went (`data_claims.UP`, `DOWN`, `_direction`, `_matches`). "Higher" or "rose" against a fall doesn't match, nor "lower" or "fell" against a rise. With no such word, or both, sizes are compared as before. The record's `value` is then signed. README says so.
  - **Tests:** `tests/test_graphics.py`: "higher", "lower" and "fell" against a rise, and a rising trend said to rise or to drop.
