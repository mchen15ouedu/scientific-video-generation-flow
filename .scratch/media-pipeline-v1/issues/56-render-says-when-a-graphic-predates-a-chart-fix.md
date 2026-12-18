# 56: Render says when a graphic was laid out before a chart fix

**What to build:** When a chart or map graphic was laid out by an older version of the chart code, `render plan`, `render master` and `render shorts` say so and name the command that builds it again. Then a fix like spec 35's gap breaks reaches the video without anyone having to remember it.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] **Each graphic records its layout version.** `charts` (and the map layout) carry a version number, raised whenever what a graphic looks like changes. Each `seg#.shot#.<canvas>.json` asset and the `graphics.json` record store the version they were laid out with. An asset with no version counts as version 0.
- [ ] **Render flags an old graphic.** `render plan`, `render master` and `render shorts` list each graphic laid out by an older version, with its Shot, the date it was built and what changed since, as a flag, not a refusal. The Production Doc's render report shows the same line.
- [ ] **Building again needs no new spec.** `graphics build P### --again` (or a `graphics rebuild P###`) builds every chart and map Shot again from the spec recorded in `graphics.json`, fetching fresh data. It refuses if the Timed Script changed since the build, pointing to `graphics plan`.
- [ ] **Tests:**
  - a version-0 asset (no `breaks`) is flagged by `render plan`, and a current one is not
  - building again from the record gives the same spec as the first build, and the new asset carries the current version

## Comments

- 2026-12-18, seen on P001.
  - P001's Battery chart (seg5.shot1) was built on 12-14. Spec 35 (charts lift the line over gaps in the data and shade them "no data") landed later.
  - The asset had no `breaks` and no `no_data`, so the 12-18 Master drew a straight line from 1878 to 1893, across 14 years with no NOAA data. Nothing in `render plan` or `render master` said so.
  - Rebuilt by hand with the spec taken from `graphics.json`: the new still lifts the line at 1861 and 1920 and shades 1879–1892. Then the Master and Shorts were rendered again.
