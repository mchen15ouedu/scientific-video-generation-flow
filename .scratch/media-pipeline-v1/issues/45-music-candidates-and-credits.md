# 45: The agent finds music candidates on request, and credits flow to the description

**What to build:** When the creator asks for help finding music, the agent fetches licensed candidates for them to audition. The creator still chooses, and the chosen track's required credit reaches the video description. Today the render skill says "you never pick or download a track", and nothing records a track's license or credit.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] **A music candidates folder.** `C:\media_pipeline_data\music-candidates\` holds tracks fetched for audition, separate from the Music Drop. Only the creator's choice moves a track into the Drop, via `render music P### <path>`.
- [ ] **Allowed sources, written down.** Only sources whose terms allow monetized YouTube use, each with its terms:
  - Incompetech (CC BY 4.0, credit required)
  - YouTube Audio Library (the creator downloads it, since it needs their sign-in)
  - Pixabay (free, but some tracks carry Content ID claims; avoid tracks with the shield icon and keep the license certificate)
  - Free-tier AI generators are excluded: Suno's free plan, for example, is non-commercial only.
- [ ] **A license record per track.** `render music` asks for, or reads from a sidecar `.json`: source, title, artist, license, its URL and the exact credit text. It stores them in the Production's music record.
- [ ] **Credits in the description.** The release stage puts the credit line in the description, below the Sources. For Incompetech: `"<Title>" Kevin MacLeod (incompetech.com) / Licensed under Creative Commons: By Attribution 4.0 / http://creativecommons.org/licenses/by/4.0/`.
- [ ] **The render skill says so.** It drops "never download a track" in favour of "fetch candidates only when asked, never choose".
- [ ] **Tests** cover the license record and the credit line in the description.

## Comments

- 2026-12-11: the creator asked me to "go find and get some musics" for P001. I fetched six Incompetech tracks into `C:\media_pipeline_data\music-candidates\` (about 60 MB) for the creator to audition:
  - Floating Cities
  - Deliberate Thought
  - Investigations
  - Thinking Music
  - Long Note Four
  - Dreams Become Real

  The license page was checked the same day: CC BY 4.0, with a credit block generated per title.
