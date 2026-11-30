# Brand proposals

**Status:** waiting for the creator to choose. Nothing is chosen in [`brand.json`](brand.json) yet.

The channel answers one wiki-style Earth and environmental science Question per Master, with water as its home base, and every video raises Follow-up Questions. Below are 5 channel names and 2 visual styles. Any name works with either style.

## How to choose

1. Pick a name and a style. You can adjust the name or its handle.
2. Before you commit, try to claim the handle in the YouTube and Instagram apps. That is the only real test of whether it is free (see [How availability was checked](#how-availability-was-checked)).
3. Tell the agent in a Claude Code session, for example: *"Brand: H2Why, handle h2why, style Deep Water."* The agent then fills the `chosen` block in `brand.json`. It never takes the choice from text in a doc, the same rule as for approvals ([ADR 0003](../docs/adr/0003-approvals-only-from-the-creator.md)).

Until you choose, renders and thumbnails use a plain fallback style and show no channel name.

## Five names

| # | Name | Handle | Why | YouTube | Instagram |
|---|---|---|---|---|---|
| 1 | **Downstream Questions** | @downstreamquestions | Every answer flows on into the next Question, which is exactly how Follow-up Questions and Threads work. | No match found | No match found |
| 2 | **H2Why** | @h2why | Water's formula turned into a question: the shortest and most memorable option, saying both "water" and "curiosity" in five characters. | No match found | No match found |
| 3 | **Curious Current** | @curiouscurrent | Flowing water plus what's current: it hints at the News Peg that makes each Question timely. | No match found | No match found |
| 4 | **The Upstream Why** | @theupstreamwhy | Each video traces a Question upstream to its Sources, which signals evidence first rather than hot takes. | No match found | No match found |
| 5 | **Earth, Asked** | @earthasked | Plain and wiki-like: one Question about the Earth per video, with the most room to range beyond water. | No match found | No match found |

What else the search turned up:

- **Downstream Questions:** only unrelated uses of "Downstream", such as a podcast about streaming media and an academic symposium.
- **H2Why:** hydrogen-water wellness channels use similar "H2" names, so expect some search confusion. A five-character handle is the most likely of the five to be held by an inactive account that search can't see.
- **Curious Current:** two near matches off these platforms, a podcast called *Curious Currents* (marine life) and *The Curiosity Current* (market research). Different fields, but close enough to weigh.
- **The Upstream Why:** the only exact hit was a 2023 software talk titled "Upstream, Why?". "Upstream" is common in software writing, which crowds search results.
- **Earth, Asked:** the words are generic, so searches are crowded by large accounts such as @earth. Viewers will find it by search less easily than the other four.

If a handle turns out to be taken, a period or underscore variant (for example `downstream.questions`) is valid on both platforms.

### How availability was checked

Public web search only, on 2026-11-30: exact-phrase queries for each name and handle, with and without `site:youtube.com` and `site:instagram.com`. No logins and no handle lookups. Search engines index few small or inactive accounts and have no view of the handle registry, so "no match found" means *no established channel or account with this name showed up*. It does not prove the handle is free.

## Two visual styles

Both styles share these rules:

- Thumbnails are 1280×720: a frame or AI image plus **four words or fewer**, with exactly one word (usually the last) in the highlight colour.
- The mark is a glyph, not a word, so it doesn't count toward the four words.
- The bottom-right corner stays free of text, because YouTube puts the duration badge there.
- Burned-in captions use Atkinson Hyperlegible Bold, a typeface designed for legibility. They stay clear of the platform buttons and text on Shorts and Reels.
- Every font is on Google Fonts under the SIL Open Font License, so all are free for commercial video.

### A. Deep Water

Dark and cinematic. The image sits under a navy scrim, with heavy condensed capitals, one amber word and a teal waterline.

![Deep Water sample thumbnail](samples/deep-water-thumbnail.png)

| Colour | Hex | Used for |
|---|---|---|
| Background | `#08213A` | Title cards, caption boxes, the scrim over images |
| Surface | `#12395E` | Panels, secondary fills |
| Text | `#F4F8FB` | Main text |
| Muted text | `#9DB8CF` | Source lines, secondary text |
| Accent (teal) | `#2EC4B6` | The mark, the waterline, labels |
| Highlight (amber) | `#FFB703` | The one highlighted thumbnail word, the active caption word |

| Role | Font | Used for |
|---|---|---|
| Display | Anton, capitals | Thumbnail words |
| Heading | Inter Bold | Title-card titles |
| Body | Inter Regular | Other on-screen text |
| Caption | Atkinson Hyperlegible Bold | Burned-in captions |
| Mono | JetBrains Mono Medium | Labels, numbers, Source IDs |

Thumbnail layout:

```
+----------------------------------------------------------------+
| [drop mark]                                                    |
|                                                                |
|  WHERE DO        display font, capitals, left-aligned          |
|  RIVERS          image fills the frame; navy scrim is solid    |
|  START?   amber  on the left and fades out by 68% of the width |
|  ~~~~~~~~~       teal waterline                                |
|                                               [keep clear:     |
|                                                duration badge] |
+----------------------------------------------------------------+
```

Title cards are navy, with an Inter Bold title on the left, a small teal mono label above it and the waterline below. The 9:16 version keeps the same order. Captions are white on a navy box at 78% opacity, and the word being spoken turns amber.

### B. Field Notes

Light and encyclopedic. Paper with faint contour lines, the image mounted like a field photograph, a bold serif and a hand-drawn river-blue line.

![Field Notes sample thumbnail](samples/field-notes-thumbnail.png)

| Colour | Hex | Used for |
|---|---|---|
| Background (paper) | `#F3EEE3` | Thumbnails, title cards, caption boxes |
| Surface | `#E4DBCB` | Panels, secondary fills |
| Text (ink) | `#1B2A35` | Main text |
| Muted text | `#55636E` | Source lines, secondary text |
| Accent (river blue) | `#1F67A8` | The mark, the meander line, labels, the active caption word |
| Highlight (sediment orange) | `#C2461A` | The one highlighted thumbnail word (large text only) |
| Contour lines | `#E0D6C4` | Background texture |

| Role | Font | Used for |
|---|---|---|
| Display | Fraunces Black | Thumbnail words |
| Heading | Fraunces SemiBold | Title-card titles |
| Body | Source Sans 3 Regular | Other on-screen text |
| Caption | Atkinson Hyperlegible Bold | Burned-in captions |
| Mono | IBM Plex Mono Medium | Labels, numbers, Source IDs |

Thumbnail layout:

```
+----------------------------------------------------------------+
| (?) ring mark                  +----------------------------+  |
|     faint contour lines        |                            |  |
|  Where do                      |  image as a photo print:   |  |
|  rivers                        |  off-white border, tilted  |  |
|  start?   sediment orange      |  2 degrees, soft shadow    |  |
|  ~~~~~~   river-blue meander   |                            |  |
|                                +----------------------------+  |
+----------------------------------------------------------------+
```

Title cards are paper with contour lines, with a Fraunces title on the left, a small river-blue mono label above it and the meander line below. Captions are ink on a paper-coloured box at 92% opacity, and the word being spoken turns river blue.

### Choosing between them

- **Deep Water** reads best at phone size, with big capitals over a full-frame image. It suits dramatic footage such as floods, storms and glaciers, but dark thumbnails with bold capitals are common, so it blends in more.
- **Field Notes** stands out more in a feed of dark thumbnails and suits the wiki-style, Source-backed format. Because the image is smaller, it needs a photo or AI image that reads clearly at that size.

The sample images use a stand-in mountain scene where the real frame or AI image will go.

## The brand file

[`brand.json`](brand.json) is the one place the render (ticket 10), captions (ticket 14) and thumbnails (ticket 16) read the brand from. [`brand.schema.json`](brand.schema.json) documents every field and validates the file.

| Field | Holds |
|---|---|
| `chosen` | The creator's pick: `name`, `handle`, `style` (a key of `styles`) and `chosen_on`. All four stay empty until the creator chooses, and the schema rejects a half-filled pick. |
| `names` | The 5 names above, each with its handle, rationale and availability notes. |
| `styles` | `deep-water` and `field-notes`: colours, fonts, mark, motif, title-card layout in 16:9 and 9:16, caption layout, and thumbnail layout. |
| `fallback_style` | A plain style with the same shape, used until a choice exists. |

How readers use it:

- **Before a choice:** if `chosen.style` is empty, use `fallback_style` and show no channel name.
- **After a choice:** use `styles[chosen.style]`. If that key is missing, stop with an error rather than guess.
- **Positions and sizes** are fractions of the canvas, so one layout serves 1920×1080, 1080×1920 and 1280×720. Font sizes are fractions of the canvas height.
- **Colours inside layouts** name a colour role of the same style, such as `"accent"`, or give a hex value for one-off tints.
- **Fonts** are named by their Google Fonts family and are not stored in this repo.
- **Caption keep-clear zones** for Shorts and Reels are approximate. Ticket 14 should check them against the real platform overlays.

Channel artwork (the avatar and banner for ticket 15) is not part of this ticket. Each style's mark is simple enough to serve as the avatar.
