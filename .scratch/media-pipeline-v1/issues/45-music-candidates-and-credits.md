# 45: The agent finds music candidates on request, and credits flow to the description

**What to build:** When the creator asks for help finding music, the agent fetches licensed candidates for them to audition. The creator still chooses, and the chosen track's required credit reaches the video description. Today the render skill says "you never pick or download a track", and nothing records a track's license or credit.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-17

- [x] **A music candidates folder.** `C:\media_pipeline_data\music-candidates\` holds tracks fetched for audition, separate from the Music Drop. Only the creator's choice moves a track into the Drop, via `render music P### <path>`.
- [x] **Allowed sources, written down.** Only sources whose terms allow monetized YouTube use, each with its terms:
  - Incompetech (CC BY 4.0, credit required)
  - YouTube Audio Library (the creator downloads it, since it needs their sign-in)
  - Pixabay (free, but some tracks carry Content ID claims; avoid tracks with the shield icon and keep the license certificate)
  - Free-tier AI generators are excluded: Suno's free plan, for example, is non-commercial only.
- [x] **A license record per track.** `render music` asks for, or reads from a sidecar `.json`: source, title, artist, license, its URL and the exact credit text. It stores them in the Production's music record.
- [x] **Credits in the description.** The release stage puts the credit line in the description, below the Sources. For Incompetech: `"<Title>" Kevin MacLeod (incompetech.com) / Licensed under Creative Commons: By Attribution 4.0 / http://creativecommons.org/licenses/by/4.0/`. Placed by spec 57 on 2026-12-18 (see the comments); before that it waited on ticket 16. The credit line itself is built and tested (`music_license.description_credit`, below).
- [x] **The render skill says so.** It drops "never download a track" in favour of "fetch candidates only when asked, never choose".
- [x] **Tests** cover the license record and the credit line in the description. The credit line is tested as the release stage will read it; its place in the description waits on ticket 16.

## Comments

- 2026-12-11: the creator asked me to "go find and get some musics" for P001. I fetched six Incompetech tracks into `C:\media_pipeline_data\music-candidates\` (about 60 MB) for the creator to audition:
  - Floating Cities
  - Deliberate Thought
  - Investigations
  - Thinking Music
  - Long Note Four
  - Dreams Become Real

  The license page was checked the same day: CC BY 4.0, with a credit block generated per title.
- 2026-12-17, built.
  - **How it works** (`music_license.py`, new):
    - `ALLOWED_SOURCES` writes down the only sources a track may come from, each with its license, terms, whether credit is required and who downloads: `incompetech` (CC BY 4.0, credit required), `youtube-audio-library` (the creator downloads it: it needs their sign-in; some tracks ask for attribution), `pixabay` (no credit; avoid the shield icon, keep the license certificate). `EXCLUDED` says free-tier AI generators are out (Suno's free plan is non-commercial only).
    - `license_record` builds a track's license record (`source`, `title`, `artist`, `license`, `license_url`, `credit`) from the options given, else the sidecar `.json` beside the track (`sidecar`: `Floating Cities.json` beside `Floating Cities.mp3`). It refuses a missing field, naming the options and the sidecar, and a source not on the list (`allowed_source`, which also reads "YouTube Audio Library" as `youtube-audio-library`). An Incompetech track given no credit gets the credit this spec gives.
    - `record_track` stores the record in the Production's music record, `music.json`, one entry per track by SHA-256. `track_license` and `license_of` read it back.
    - `description_credit(paths, code)` is the credit line for the description: the credit of the track the Master used, found by `master.json`'s `music.sha256`. So a license given after the render still counts. `None` before a Master, without a license record, or when the license asks for no credit.
    - `master.add_music` (`render music P### <file>`) takes the license record before it copies anything, then copies the track and writes `music.json`. A track already in the Music Drop gets its license recorded without a copy, and is touched so it is the newest. A track dropped by hand still renders.
    - `paths.music_candidates` is `<data>/music-candidates/`; `paths.music_record` is `content/productions/P###/music.json`.
  - **The CLI:** `render music` gets `--source`, `--title`, `--artist`, `--license`, `--license-url` and `--credit`. New `render music-sources` prints the candidates folder, the Music Drop, each allowed source with its terms, and the exclusion. `render plan` gives `music_license` (the record, or `null`). Nothing in the CLI reaches the web or downloads.
  - **The record:** new `music.json` (`schema` 1, `code`, `tracks[]`: `name`, `sha256`, `added`, `license`). `master.json` and the registry don't change. The doc's `## Master` gets a **Music license** line: the track, its source and license, and the credit for the description, or that it has no license record and how to give one.
  - **The render skill:** step 1 drops "you never pick or download a track". It now says "Fetch candidates only when asked, never choose", gives `render music` with the license options, and adds "Candidates, on request": run `render music-sources`, search only those sources, ask the creator's yes for each file naming it, its source and size, put approved files in the candidates folder with a sidecar, never in the Music Drop, and the creator chooses. Step 2 gets a "Music license" sub-section (a `null` license: ask, record it, plan again). Step 4 reports the credit line. No step downloads by itself.
  - **Docs:** README "Master render" gets a "Music license" bullet, plus the Paths table and list, the module list and the doc's contents. New GLOSSARY term **Music Candidates**, beside Music Drop.
  - **Tests** (`tests/test_music_license.py`, new; CLI through `workspace`, no web, no downloads):
    - `render music-sources` lists the candidates folder, the Music Drop, the three sources in order with their terms, and the exclusion.
    - `render music` stores the license record given as options in `music.json` and copies the track. It reads a sidecar, and an option replaces the sidecar's field.
    - A missing field is refused, naming `--artist`, `--license`, `--license-url` and the sidecar, with nothing written. A source not on the list (Suno) is refused, naming the allowed ones and why. "YouTube Audio Library" is read as `youtube-audio-library`, with no credit.
    - An Incompetech track given no credit gets the credit text this spec gives, word for word.
    - After `render master`, `description_credit` is that credit, `render plan` shows the license and the doc shows the credit.
    - A track dropped by hand has no credit and the doc says so. Its license given afterwards with `render music` on its Music Drop path is recorded without a copy, and the credit then counts.
    - The render skill says to fetch candidates only when asked and never choose, and no longer says "never pick or download a track".
    - `tests/test_master.py`: the "track the creator names" test now gives a license record.
    - the fast suite: 804 passed after merging integration 4f08066 (713 on the branch before it; 19 slow deselected)
  - **What stays with the creator:** they choose every track. YouTube Audio Library needs their sign-in. Any download needs their yes for that file. Placing the credit in the description waits on ticket 16.
  - **Follow-up:** P001's track in the Music Drop, `P001-Floating-Cities.mp3`, has no license record yet. I didn't write under `C:\media_pipeline_data`. The next render session can record it with `render music P001 "<its Music Drop path>" --source incompetech --title "Floating Cities" --artist "Kevin MacLeod" --license "CC BY 4.0" --license-url http://creativecommons.org/licenses/by/4.0/`.
  - **For the creator:** the default Incompetech credit is this spec's one line, with " / " between its parts. Incompetech's own block (as in `music-candidates\Floating-Cities.credit.txt`) breaks the line at each " / " instead. A sidecar's `credit` can keep those line breaks if you prefer them in the description.
- 2026-12-18, the credits box is closed by spec 57: `package copy P###` puts "Music: <credit>" below the Sources in the Master's description, and the same line in each Short's (CC BY needs it wherever the track plays). Each reads the license of the track its render used (`music_license.track_license` of master.json's and shorts.json's `music`); a track with no license record is refused, and a license that asks for no credit gets no line. Ticket 16 uploads it.
