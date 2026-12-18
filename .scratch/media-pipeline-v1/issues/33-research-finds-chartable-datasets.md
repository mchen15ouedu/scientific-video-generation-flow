# 33: Research looks for datasets the Graphics stage can chart

**What to build:** When a Question has a measured record behind it (a tide gauge, a stream gauge, a temperature series), the research stage adds that dataset as an `agency-dataset` Source the Graphics stage can fetch. It backs the dataset's finding with a logged summary of the data.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-17

- [x] The research skill has a step "datasets for Graphics": check the providers in `datasets.PROVIDERS` (USGS daily values, NOAA tide gauges, NOAA Climate at a Glance, NASA POWER, USGS watershed boundaries), and add the ones that bear on the Question as `agency-dataset` Sources, named the way `datasets.names_dataset` needs (a station or site number in the citation or link)
- [x] A command (for example `research dataset P### noaa-coops --station 8518750 --field MSL`) fetches through `datasets.py` and prints a short summary (record span; first and last 5-year means; trend). It logs the fetch the way `research fetch` does, so a dataset's finding is backed by a record
- [x] `research write` checks that an `agency-dataset` Source's finding has a matching dataset fetch in the log, as it already does for full text
- [x] Tests fake the provider's response

## Comments

- Found 2026-12-02 in the first real-Idea test (P001, Manhattan and Venice). The first Brief had 12 Sources and no `agency-dataset`, so every chart Shot in the script would have fallen back to a title card. Nothing in the research skill mentions datasets for Graphics.
- The agent added NOAA's The Battery tide gauge (station 8518750) by hand before scripting. Its finding (the 2020–24 mean is about 50 cm above 1856–60) came from two curl calls to the CO-OPS API, outside the pipeline's log: 1856–60 mean MSL −0.346 m, 2020–24 +0.157 m. The station's old trends page redirects to http and fails (ticket 28). The data API works.
- P002 (seawater damage to buildings) has no such dataset, which is fine. The step should end in "none fits" without forcing one.
- 2026-12-17, built.
  - **How it works:**
    - `research dataset P### <provider> --<field> <value> ...` (`research.fetch_dataset`) fetches one series through `datasets.fetch_series`. It has one flag per request field of the four series providers (`--station`, `--field`, `--datum`, `--site`, `--parameter`, `--statistic`, `--latitude`, `--longitude`, `--start`, `--end`), plus `--aggregate`, `--compare FROM TO` (twice) and `--check SENTENCE`. The spec's example, `research dataset P### noaa-coops --station 8518750 --field MSL`, runs as written.
    - It reuses spec 42's core and adds no second summary. The request is checked whole by `graphics.probe_problems` before anything is fetched. The report is `graphics.probe_report`, split out of `graphics.probe` so a caller holding the fetch gets the same report: the record's span and every gap (`coverage`), the first and last 5-year means, the change and the trend per decade (`summary`), and `checks` of each `--check` sentence.
    - Without `--start` and `--end` it asks for the whole record the provider serves in one request, up to today (`research._whole_record`): 200 years of tide-gauge months, 60 years of USGS daily values, NASA POWER for 20 years from 1981, and Climate at a Glance from 1850 to the last whole year. Not tried live (no live calls in this batch): if a provider refuses a start before its record begins, its error says so, and `--start` fixes it.
    - The fetch is logged the way `research fetch` logs a copy. The series is saved beside the full text as `dataset-<provider>-<fields>.json`, and the log gets its record through the new `full_text.log_copy`, which `_save` now uses too. A second run on the same data replaces its record. No `paths` property was added.
    - `research write` and `research check` refuse an `agency-dataset` Source that names a series a provider serves until a logged fetch names it (`research_brief._dataset_problems`). The refusal names the dataset and the command, such as "S6 names station 8518750, ... Fetch it with `research dataset P### noaa-coops --station 8518750`".
      - "Serves" is decided by the new `datasets.datasets_named`, on a Source linked to the provider's own agency. It looks for a 7-digit tide station or a USGS site number after "station", "site", "gauge", "gage", "monitoring location" or "id=", or for Climate at a Glance or NASA POWER by name.
      - A logged fetch backs the Source when `datasets.names_dataset` matches, the same test Graphics uses.
      - An NCEI accession number, a USGS data release, and another agency's station need no fetch, and "none fits" needs nothing.
      - The logged fetch also counts as reading the dataset in full (`full_text_read: true`).
  - **The record:** a dataset record in the research log (`<data>/productions/P###/research/fetched.json`, `copies[]`) has `url`, `data_file`, `values`, `at` and `dataset` (`provider`, `request`, `name`, `aggregate`, `coverage`, `summary`). The saved data file holds `provider`, `request`, `url`, `retrieved`, `unit`, `step`, `notes` and `points`. The Research Brief format is unchanged.
  - **Skills:** the research skill's step 3 has a new sub-section, "Datasets for Graphics". Steps are not renumbered, because spec 38 edits the same skill in this wave.
    - It has a table of the five providers in `datasets.PROVIDERS`, with what each serves and how a Source names it.
    - It gives the `research dataset` command, its flags and what it prints.
    - It says how to add the dataset as an `agency-dataset` Source: the agency's page as `link`, the station or site number in the citation, `full_text_read` set to true, and the finding taken from the data.
    - It says `write` refuses the Source until the data is fetched, a basin outline needs no fetch, and "None fits" is a valid end (P002).
    - Step 4's "Check each agency dataset against its data" (spec 42's box 4) is kept, not duplicated. It now runs the same `research dataset` with `--check` in place of `graphics probe`, so checking the finding logs the fetch `write` needs. The agency-site table's NOAA row and the `full_text_read` field rule point at `research dataset`.
  - **README:** the "Research Brief" checks name the new rule, and a new bullet, "Datasets for Graphics", describes it. "Graphics" says research logs the probe's report with `research dataset`, and it names `graphics.probe_report`.
  - **New GLOSSARY terms:** none.
  - **Tests** (`tests/test_research_dataset.py`, all on the `data_services` fake):
    - `research dataset` on The Battery with gaps prints the span, the three missing stretches, the first and last 5-year means (0.049 and 0.099 m, 2012 left out), the change (0.05 m) and the trend (0.02 m a decade), all worked out by hand from the fake. It fetches once and logs the request, the summary and a saved data file of 247 months.
    - `--compare` and `--check` check a draft finding ("every month" is flagged; "about 4 centimeters" matches 0.04 m). A second run on the same data leaves one record in the log.
    - Without `--start` and `--end`, each of the four providers asks for its whole record up to a fixed today.
    - A request with problems (a field the provider lacks, a bad station, a wrong aggregate, one `--compare`, an unknown provider) is refused whole, before anything is fetched or written. An unknown Production is refused.
    - `research write` and `research check` refuse The Battery as S6 until its data is fetched, then write it, shown as read. A fetch of another station doesn't back it. Each provider spots the dataset a Source names (a USGS site in the citation or in the link, Climate at a Glance, NASA POWER). An NCEI accession, a USGS data release and another agency's station need no fetch.
    - `tests/graphics_samples.py`: `graphics_ready_p001` logs a fetch, through `full_text.log_copy`, for each series its brief's agency datasets name, so the graphics, reopen and graphics-Master tests keep writing their briefs without extra requests to the fake web.
  - **Seams tested:** the `research dataset`, `research write` and `research check` commands, through `workspace.run`.
  - the fast suite: 823 passed after merging the integration tip 02dbe11 (spec 45); 844 passed after merging 511cf80 (spec 41)
- 2026-12-17, code review: `datasets._get_json` put the request URL in its errors ("NOAA CO-OPS answered 500 to https://..."), against README convention 7. Its errors now name the service and the status only. `tests/test_graphics.py` checks a 500 and a 404 for no URL or station.
