# 27: Agency site list covers the agencies the stories need

**What to build:** `full_text.AGENCY_DOMAINS` accepts the government and intergovernmental agencies that the research stage keeps needing. A refusal tells the creator how to get a missing agency added.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `mil` is accepted, for the US Army Corps of Engineers (`usace.army.mil`)
- [ ] National government suffixes in common use are added, at least `gov.it`, `gob.es`, `gov.br`, `admin.ch`, with a test each
- [ ] Agencies on generic domains are accepted as exact hosts (for example `historicengland.org.uk`, `rijkswaterstaat.nl`, `dwd.de`, `knmi.nl`), each with a one-line comment saying which agency it is
- [ ] The refusal says the host isn't on the list and where the list lives, so the creator can approve an addition
- [ ] The graphics providers' own host lists (`datasets.PROVIDERS`) are unchanged

## Comments

- Found 2026-12-02 in the first real-Idea test. `fetch --url` on usace.army.mil was refused: `error: https://www.usace.army.mil/... is not on an agency site.` The Corps runs the New York Harbor storm-barrier study, which P001 needed. Italy's ISPRA, which keeps Venice's tide records, is on `isprambiente.gov.it`, and Historic England, a public body, is on `.org.uk`. Both would be refused the same way.
- Keep the list deliberate: a suffix covers only domains that only governments can register. Anything else goes in as an exact host.
