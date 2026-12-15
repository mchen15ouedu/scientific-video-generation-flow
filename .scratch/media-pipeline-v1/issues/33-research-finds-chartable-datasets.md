# 33: Research looks for datasets the Graphics stage can chart

**What to build:** When a Question has a measured record behind it (a tide gauge, a stream gauge, a temperature series), the research stage adds that dataset as an `agency-dataset` Source the Graphics stage can fetch. It backs the dataset's finding with a logged summary of the data.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The research skill has a step "datasets for Graphics": check the providers in `datasets.PROVIDERS` (USGS daily values, NOAA tide gauges, NOAA Climate at a Glance, NASA POWER, USGS watershed boundaries), and add the ones that bear on the Question as `agency-dataset` Sources, named the way `datasets.names_dataset` needs (a station or site number in the citation or link)
- [ ] A command (for example `research dataset P### noaa-coops --station 8518750 --field MSL`) fetches through `datasets.py` and prints a short summary (record span; first and last 5-year means; trend). It logs the fetch the way `research fetch` does, so a dataset's finding is backed by a record
- [ ] `research write` checks that an `agency-dataset` Source's finding has a matching dataset fetch in the log, as it already does for full text
- [ ] Tests fake the provider's response

## Comments

- Found 2026-12-02 in the first real-Idea test (P001, Manhattan and Venice). The first Brief had 12 Sources and no `agency-dataset`, so every chart Shot in the script would have fallen back to a title card. Nothing in the research skill mentions datasets for Graphics.
- The agent added NOAA's The Battery tide gauge (station 8518750) by hand before scripting. Its finding (the 2020–24 mean is about 50 cm above 1856–60) came from two curl calls to the CO-OPS API, outside the pipeline's log: 1856–60 mean MSL −0.346 m, 2020–24 +0.157 m. The station's old trends page redirects to http and fails (ticket 28). The data API works.
- P002 (seawater damage to buildings) has no such dataset, which is fine. The step should end in "none fits" without forcing one.
