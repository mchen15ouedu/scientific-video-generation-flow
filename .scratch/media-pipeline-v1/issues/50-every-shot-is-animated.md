# 50: Every Shot is animated, in a flat cartoon style

**What to build:** Every Shot in a Master and its Shorts shows a moving picture that matches its visual direction, not its Segment's title card.

The look follows the creator's example channel, Zenn (@Zenn0009):
- flat 2-D cartoon drawings with thick dark outlines and soft pastel fills
- a simple stick figure standing in for "you"
- a few short hand-lettered labels
- motion timed to the spoken words: things pop in, arrows grow, the ground sinks, counters tick, the camera pushes in slowly

Today only chart and map Shots move. P001 has 32 Shots: 16 diagram, 12 stock, 3 ai and 1 chart. Every one except the chart showed its Segment's title card, so the creator saw a video of "only letters".

**Blocked by:** None for drawn scenes, which need Remotion only and are free. Stock clips need a free Pexels or Pixabay key from the creator's own account. AI clips need tickets 12 (Higgsfield account) and 13.

**Status:** done 2026-12-14. Stock and ai Shots are drawn too (Option 1, the default) until the creator says otherwise; see the third box.

- [x] **A Scenes stage after Narration writes one Remotion scene per Shot.**
  - Each scene is drawn from the Shot's visual direction and timed to the words of the lines it covers. `narration.json` already holds word times.
  - Claude writes each scene's code (a skill), from the shared kit below.
  - The stage renders stills at several moments of each scene. Claude checks them against the direction before the render.
  - A Shot that can't be drawn falls back to its title card, flagged for Release Approval.
- [x] **A shared drawing kit in the brand style**, so scenes look like one channel:
  - **Look:** a palette, one outline weight, and a hand-lettered font (Patrick Hand, OFL, already in `@remotion/google-fonts`).
  - **Parts:**
    - sky, clouds, sea with moving waves, and land cross-sections with soil layers
    - buildings
    - a stick figure with a few expressions
    - fat arrows that grow and add up
    - counters, labels and tags
    - puffs and starbursts
  - **Motions:** pop, grow, draw-on (`@remotion/paths` `evolvePath`), sink or rise on a spring, pulse and glow, and a slow camera push.
- [x] **Decide with the creator what stock and ai Shots become.** The creator didn't choose, so the default holds.
  - **Option 1 (default):** draw them as scenes too. This keeps the all-drawn look of the example channel, which uses no stock footage.
  - **Option 2:** keep Pexels/Pixabay clips and AI clips for Shots where real footage matters.
  - Either way, AI clips stay labelled, and nothing drawn may pass as real footage.
- [x] **Each scene is native in 16:9 and 9:16 (ADR 0002).** The kit lays itself out from the canvas size, so Shorts get a portrait layout, never a crop.
- [x] **Scenes stay honest.**
  - Numbers on screen match the Sources.
  - A diagram that exaggerates sizes says so in small type ("not to scale"), or keeps true proportions.
- [x] **Scenes vary from Production to Production.** YouTube's July 2026 "inauthentic content" rule targets mass-produced videos built on one template.
- [x] **The script stage writes visual directions the kit can draw.** One idea per Shot, concrete objects, and which spoken words trigger each change.
- [x] **Tests** cover:
  - the timeline carries a scene for every Shot
  - a missing or failing scene falls back to the title card and is flagged
  - the still check fails loudly when a still is blank or doesn't render

## Comments

- 2026-12-14, the creator, after watching P001's Master: "seems like the video only has letters. It needs some animations. I sent you some examples before… There are tools to do that, can you find them?" The example was the Zenn channel (sent 2026-12-02 for storytelling).
  - Frames from Zenn's "Why Don't We Build Castles Anymore?" show the look described above, with no stock footage.
- 2026-12-14, a prototype (not pipeline code), at `C:\media_pipeline_data\remotion\proto\`:
  - **The scene:** P001's Reveal, seg5.shot2–3, 13 s, 1920×1080, with the Master's own audio. The output is `out\P001-reveal-animation-test.mp4`.
  - **What it shows:**
    - a city on layered ground, a seawall with a tide gauge, the sea, and a stick figure
    - the figure jumps with a "!" on "twist"
    - on "about half of that" the sea rises, a blue arrow grows and the gauge fills blue
    - on "isn't the sea at all" a "?" pops up in the ground and a dashed gap appears on the gauge
    - on "the land sinking" the city, ground and gauge drop on a spring, the gauge fills orange, and a glowing orange arrow grows
    - on "1.6" a "1.6 mm a year" tag appears
    - on "So" a card appears, and it fills with "sea ↑" and "+ land ↓" as those words are spoken
  - **Effort:** about 300 lines of TSX, which rendered in under a minute on the laptop CPU. A shared kit would cut a scene to its own layout and timing.
- 2026-12-14, tool research (official pages, checked 2026-12-14):
  - **Remotion:**
    - It's free for individuals and companies of up to 3 people.
    - Packages: `transitions`, `paths`, `shapes`, `noise` (waves), `lottie`, `three`, `animated-emoji` (the emoji are CC BY 4.0), `effects`, `rough-notation`.
    - Remotion publishes official Agent Skills: `npx remotion skills add`. There is also a Claude Code plugin: `remotion-dev/claude-code-plugin`. They cover animation, layout, maps and captions. Not installed; installing needs the creator's OK.
  - **Alternatives:**
    - Motion Canvas looks stale.
    - Revideo and HeyGen HyperFrames would replace Remotion, not add to it.
    - Manim CE could add maths clips as MP4s.
    - Verdict: stay on Remotion.
  - **Free assets:**
    - Lucide, Phosphor and Tabler icons (ISC/MIT).
    - Open Peeps and Humaaans figures (CC0).
    - Natural Earth maps (public domain).
    - LottieFiles' free licence allows commercial use.
    - unDraw bans automated downloading.
    - OpenMoji needs a credit and is share-alike.
  - **Stock:** Pexels (200 requests/hour) and Pixabay are free with a key; video needs no credit.
  - **AI:**
    - Higgsfield has a public API with a prepaid balance: video from $0.025/s, images from $0.003.
    - fal.ai and Runway are alternatives.
    - Google shut Veo down in the Gemini API on 2026-10-22; the replacement is Gemini Omni Flash, at about $0.07/s.
    - YouTube doesn't require disclosure for non-realistic animated AI content, but the channel labels it anyway.
- 2026-12-14, the creator: "Yes, fix both now" (this spec and spec 51), before the usual end-of-test batch. They didn't answer the stock/ai question, so the default (draw everything) was built.
- 2026-12-14, built.
  - **The Scenes stage** (`media_pipeline/scenes.py`, the `scenes` skill):
    - `scenes plan P###` lists each Shot that needs a scene: its direction, the lines it covers, its length, the spoken words with times from the Shot's start, which canvases it needs (16:9 for the Master, 9:16 if a Short uses it), and whether its file is written.
    - Claude writes each scene at `content/productions/P###/scenes/<shot>.tsx`, importing only `'../../kit'`, React and Remotion.
    - `scenes check P###` refuses a scene that imports anything else, that is named after no Shot, or that is for a Shot already drawn by a chart or map. It then installs the scenes in the Remotion working copy, type-checks them (errors name Claude's file), and renders stills at 25%, 60% and 97% of each scene on every canvas it needs. A still in 4 colours or fewer fails as blank. It writes `scenes.json` (a fingerprint of each file, its stills) and a `## Scenes` section in the Production Doc.
    - `render master` and `render shorts` use only checked scenes. A scene that changed, vanished or was added since the check is refused until checked again.
    - Drawing priority per Shot: chart or map graphic, then scene, then the Segment's title card. A Shot left on a title card is flagged for Release Approval.
  - **The kit** (`remotion/src/kit/`, guide in its `README.md`):
    - **Look:** palette, one outline weight, Patrick Hand.
    - **Parts:** sky, clouds, sun, sea, ground with soil layers, buildings, a seeded city, a stick figure with moods and arm poses, arrows, labels, cards, tags, counters, pops, bangs, "?", bursts, puffs, and a "not to scale" note.
    - **Motions:** pop, grow, settle, bump, a camera push about a focus point, and `drawOn`. `@remotion/paths` isn't installed, so draw-on uses the SVG `pathLength` dash trick instead.
  - **Timing on words.** Each Shot's scene gets the spoken words over it. `s.at("word")` finds a word's time; a word not spoken (its line was cut) gives "never", so its beat simply doesn't happen. Scenes are written so the base drawing never depends on a cut line.
  - **Native layouts.** The kit gives the canvas size and a 9:16 safe area (top 11% to 56% of the height, clear of the captions and the brand's keep-clear boxes), and each scene lays itself out for both.
  - **The script skill** now asks for one idea per Shot, concrete objects, and the trigger words for each change.
  - **Tests:** `tests/test_scenes.py` (25), plus title-card flag counts in `tests/test_master.py` and `tests/test_shorts.py`.
- 2026-12-14, P001's 29 scenes (all Shots but the 3 drawn by graphics), written by five parallel Claude agents from the kit and previewed as contact sheets.
  - `scenes check P001` passed: 29 scenes, peak memory 1.1 GB.
  - The 4 Master Shots and 2 Short Shots that lose a sentence to the new cuts were also previewed with only their remaining words; each still reads.
  - The check first refused seg7.shot2 because a comment said `from "in other words"`. The import rule now matches only real import statements; tests added.
  - **Parts the agents wished the kit had** (for later): boats and gondolas, cars, grey storm clouds, a hurricane symbol, icons (train, steel beam, lock, shield, papers, ruler, price tag), a brick wall, cracks and rust, rebar and a column slice, sandbags, a whirlpool, an iceberg, a palazzo with piles, a magnifier, a lagoon outline, a flood gate, a marsh, a calendar day, isometric boxes, a perspective helper, a split-panel helper, and a reliable seeded random helper.
- 2026-12-14, P001 rendered with its scenes.
  - **Commands:** `render master P001 --cut seg3.l5 --cut seg4.l5 --cut seg6.l7 --cut seg8.l3` and `render shorts P001 --cut seg3.l2 --cut seg3.l5 --cut seg5.l6`. All cuts are for Release Approval.
  - **Master:** 418.6 s. 29 Shots show their scene and 1 shows its chart; no Shot shows a title card, so the title-card flag is gone. Peak memory 2.7 GB.
  - **Shorts:** 36.5 s, 59.0 s and 54.9 s. Each opens on its question card for the Hook, then every Shot is a scene (Short 3 also has the chart). Peak memory 2.2 GB.
  - **Checked:** a frame from every Shot of all four videos, contact sheets at `C:\Users\chenm\AppData\Local\Temp\claude\s\379995649526\scratchpad\s50\master_sheet.png` and `shorts_sheet.png`. Audio and video streams match in length, and no silence runs past 1.5 s.
- 2026-12-17, code review: README had no Scenes section. It now has one ("Scenes": plan, scene files, the check, `scenes.json`, what renders read), the Layout lists `scenes.py`, Paths lists the scene files, record and stills, and the records name the fields this spec added: `scenes` in `master.json`, `layout: "scene"` in `shorts.json`'s Shots, and the take's `found_by`, `aligned`, `missing` and `cut_short` in `narration.json`.
  - **Older Productions:** `tests/test_scenes.py` takes an approved Production from before specs 36 and 38 (no question chain, no Reveal, no conjecture marks) through Graphics, `narration sheet`, `narration process`, `scenes plan`, `scenes check`, `render master` and `render shorts`, with fakes. Every stage worked as built; nothing needed fixing. Its Script Approval stays: an approved Timed Script isn't checked again against newer rules.
