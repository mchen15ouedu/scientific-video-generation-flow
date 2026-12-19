# 58: Ideas come from the creator's Google Sheet

**What to build:** The creator keeps adding Ideas to a Google Sheet, "Short video ideas" (column A the Question, column B its logic flow). Pickup reads new rows from it, puts each Idea, or a bundle of related ones, into its own niche category, studies what is catching attention on YouTube, Shorts, TikTok and Reels now, compares the Ideas within each niche, and recommends which to make next. It marks each row's niche and status in the sheet and never deletes a row. The channel has no fixed topic scope.

**Blocked by:** Spec 59 (niches and the trend check). Writing to the sheet needs the Google Sheets connector, or the Sheets API through ticket 05's login.

**Status:** ready-for-agent

- [ ] **The sheet is an Idea source.** `pickup list` (or the pickup skill) reads the sheet's rows besides `content/idea-inbox.md`. Each row is an Idea with a stable ID (the sheet's row, written into a status column so a moved row keeps its ID). A row already marked done or picked is not new.
- [ ] **Marking the sheet.** Status values written into a status column, never by deleting or reordering rows: `done (P###)` for a released or rendered Production, `picked (P###)` for the next one, blank for the rest. The creator's own text in columns A and B is never changed.
- [ ] **Tests:** a sheet row fake (no network) turns into an Idea with its row ID; a row marked done is skipped; the sheet's Niche column matches the registry's niche after `trends write` (spec 59).

## Comments

- 2026-12-18, the creator: "analyze what's going on on those media platforms and find the best idea to work with. And mark the selection and P001 off the list (no deletion)... I will keep adding ideas to that google sheet." Then: "each idea or a bundle of them should belong to its own niche category. So you compare within each sub category."
- First run done by hand on 2026-12-18 (7 rows): Manhattan as Venice is P001 (done). Picked: "Can data centers use the wastewater from fracking sites to cool off?" The Google Drive connector can read the sheet but not edit it; once the creator connected the Google Sheets connector, columns C "Niche" and D "Status" were added: P001's row "done (P001)", the pick "picked (next video)", the niches Cities and rising water, AI and energy, Power and society, Mind and chemistry. Columns A and B untouched, no row deleted.
- 2026-12-18: the niche, trend-comparison and no-fixed-scope parts moved to spec 59, built first at the creator's request. This spec keeps only reading Ideas from the sheet and marking it.
