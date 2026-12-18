# 38: Every video flips one common belief (the Reveal)

**What to build:** Every Production carries a **Reveal**: a belief a general viewer likely holds about the topic, which the evidence overturns or seriously corrects. The video sets the belief up, lands the correction in its own beat, and closes on it, so viewers come away thinking "Oh, I didn't know that" or "I always thought it was the rising sea!". The correction must itself be true. A Reveal never swaps one misconception for another.

**Blocked by:** None (can start immediately). Works with spec 36: the Reveal is one link in the question chain. Changing the Style Guide sends it back through the Style Guide Gate.

**Status:** done 2026-12-17

- [x] **Research finds the Reveal.** The research skill looks for the belief the evidence corrects, as one of the chain's sub-questions ("what does everyone assume here, and is it right?").
  - The Brief stores `reveal: {"belief", "correction", "sources"}`.
  - `research write` refuses a Brief with no Reveal, unless it records why none was found. That case becomes a limit under "What the evidence doesn't say", and the creator decides whether to go ahead.
- [x] **The belief must be one a general viewer holds.** It is not the creator's private hypothesis (see spec 36). The script never claims "most people think X" as a fact unless a Source (a survey) backs it. It frames the belief as the viewer's natural assumption instead: "you'd think", "it's easy to blame".
- [x] **The correction states the evidence's own size.** "About half of it is the land sinking", not "it's the land, not the sea". The research skill checks that the correction doesn't overshoot its Sources.
- [x] **The Style Guide gets a Reveal rule.** For example:
  > Set the belief up early, often in the opening scene. Land the correction in its own short beat with a callback ("Remember how we started, with the rising sea? Here's the twist: ..."). Close the video on it as the takeaway a viewer would repeat to a friend.

  This replaces or extends the current short-answer "Most people think X. It's really Y." rule, which applies to the Question's answer and can stay.

  Not done: it waits for the creator's approval. `style_guide.RULES` (a new "Reveal" rule, and "Closing takeaway") and the style-guide skill have it, but `content/style-guide.md` changes only through the creator's `/approve-style-guide` (or their yes in chat), so it is not edited. The proposed text, together with spec 36's, is in the 2026-12-17 comment below.
- [x] **The Timed Script marks the Reveal.** Its lines carry `"reveal": true` and need Source IDs. `script write` refuses a script with no Reveal line, and flags one that never comes back in the closing Segment.
- [x] **One Short is built on the Reveal**, with the Reveal as its Hook ("Half of New York's sea level rise isn't the sea at all.").
- [ ] **Release copy leads with the Reveal.** The title, description and thumbnail line, when the release stage writes them, lead with it, within the No clickbait rule.

  Not done: no stage writes release copy yet. It needs the release stage (ticket 16), which can read the Reveal from `research_brief.reveal` and the Reveal Hook from the Timed Script. `docs/build-spec.md` "Channel format" records the rule for it.
- [x] **Tests** cover a Brief without a Reveal, a Reveal line without a Source, and a script that never calls back to it.

## Comments

- From the creator, 2026-12-10: "People in general think sea-level rise is the problem. But the truth is actually the land is losing sediments. In every video in the future, we need to have something like this to emphasize, which can change the general public's perceptions about something... So people watching the video would have the feeling of 'oh, I didn't know that', 'I always thought it was the rising sea causing it!?'"
- That theme has to be fitted to each place, as P001's own Sources show:
  - **New York:** about half the rise at The Battery is the land sinking, about 1.6 mm a year (NPCC 2019, Buzzanga 2023). That is mostly slow settling since the last ice age, not lost sediment.
  - **Venice:** half its rise is sinking ground (Zanchettin 2021), and its lagoon lost about 110 million m³ of sediment from 1927 to 2002 (Sarretta 2010). That is the sediment story.

  So research must find which land process applies to each place (ice-age settling, groundwater pumping, sediment starvation in deltas and lagoons, building weight) rather than assume sediment loss. The sea is still about half of the rise and is speeding up, so "sea level rise isn't the problem" would be a new misconception.
- Applied by hand to P001 on 2026-12-10:
  - The opening sets up the belief ("The sea is rising around Manhattan").
  - The Venice Segment holds back the "half is sinking ground" fact.
  - The New York Segment lands it: "Remember how we started, with the rising sea? Here's the twist: about half of that isn't the sea at all. It's the land sinking." Then: "So it's not just the sea coming up; it's the land going down."
  - The closing repeats that line.
  - Short 3 now uses it as the Hook, which moved the subway Short out of the three.
  - Result: 957 words, 0 flags. Scratch input: `scratchpad/p001v2/build_script_v4.py`.
- P002 already has a Reveal of this kind ("It's really the salt", and waterproof coatings can make salt damage worse), so it fits without changes.
- This may become a channel signature for coastal topics: "the land is half the story". Worth its own Follow-up ("Why is the land under New York still sinking?"), which P001 now lists.
- 2026-12-17, built.
  - **What it builds on.** Spec 36's question chain: the Reveal is one new kind of link (`research_brief.CHAIN_KINDS`). The creator wasn't asked how to go ahead without a Reveal, so it is a flag the creator sees, never a choice the pipeline makes: the Brief and the Timed Script both say no Reveal was found and why, the research skill asks the creator, and their Script Approval is their yes.
  - **How it works:**
    - Research: the chain gains a link of kind `reveal` ("what does everyone assume here, and is it right?"). It holds `belief` (one line, the belief a general viewer likely holds), `correction` (one line, at the evidence's own size) and the `sources` that show it, or `no_reveal`, one line saying why none was found. `research_brief._reveal_problems` refuses a chain with no Reveal link, two of them, a Reveal with only one of belief and correction, with both and `no_reveal`, or with a correction no Source shows, a field on two lines, and these fields on any other link. `research check` runs the same checks.
    - `research_brief.reveal(brief)` gives `{"belief", "correction", "sources"}`, or `{"none_found": why}`, or `{}` for a Brief written before the Reveal. `research write` prints it as `reveal`, and `script write` reads it from there.
    - The doc's `## Research Brief` shows "### The Reveal" after "Your hypotheses": "**You'd think:** <belief>" and "**The evidence:** <correction> _Sources: ..._". With none: "**No Reveal found.** <why> You decide whether to go ahead without one ...", and Limits gains "No Reveal found: <why>". The chain lists the link as "(the Reveal; S4, S1)".
    - Script: a line or Hook may carry `"reveal": true`. `timed_script._line_problems` refuses a Reveal line with no Source ID, or marked as a conjecture. `timed_script.check(..., reveal=)` (`_reveal_problems`) refuses a script with no Reveal line, and one where no Short opens on the Reveal as its Hook while covering a Segment with a Reveal line. When the Brief found no Reveal, it refuses any line marked as one.
    - `timed_script.build(..., reveal=)` flags a closing Segment with no Reveal line (a Segment flag, `timed_script.NO_CALLBACK`), and, when the Brief found no Reveal, the whole script (`{"script": "P###", "text": <why>, "reason": NO_REVEAL_FOUND}`). The doc shows "**No Reveal.** ..." under the summary, whose count reads "no Reveal (yours to decide), ...". Reveal lines are labelled `_(the Reveal)_`.
    - Box 2: a line saying what "most people think", "everyone knows" and the like, with no Source, is flagged (`timed_script.PEOPLE_THINK_NO_SOURCE`): frame it as the viewer's own assumption, or cite the survey. Box 3 is a research skill check: every number and every "most" or "half" in the correction is in its Sources' findings or claims.
    - `reveal` defaults to None, which skips the Reveal rules. Adopting spoken wording (spec 39) passes none: its lines keep the marks they were written with, and P001's approved script, written before the Reveal, still adopts.
  - **The record:** `research-brief.json`'s Reveal link has `belief`, `correction` or `no_reveal`. `timed-script.json` lines and Hooks gain `reveal: true`, only when set. `flags[]` entries may carry `script` (the no-Reveal flag) besides `line` and `segment`. The registry's `script.flagged` counts them all.
  - **Skills:**
    - research: step 3's chain list gains the Reveal, and a new "### Find the Reveal" sub-section (a general viewer's belief, not the creator's hypothesis; find which process applies to this place; a correction no bigger than the evidence; no Reveal is the creator's call). Step 6's JSON has a Reveal link and a **Reveal link** field rule (the evidence's own size, the overshoot check, `no_reveal` becomes a limit). Step 7 reports the Reveal and, when none was found, asks the creator whether to go ahead. No step renumbered.
    - script: step 4 flips the Reveal, the example marks a Reveal line and Hook, a **reveal** field rule, the Shorts rule (one Short opens on the Reveal), and a new "### The Reveal" sub-section (set it up as "you'd think", land it in its own beat with a callback, close on it, one Short on it, and the no-Reveal case).
    - style-guide: step 3 says what the Reveal section holds, that Closing takeaway closes on it, and that the short answer's twist reads "You'd think X. It's really Y.".
  - **The Style Guide:** `style_guide.RULES` gains "Reveal" ("every video flips one belief a viewer likely holds, framed as the viewer's own assumption ("you'd think"), never "most people think" unless a survey is its Source; set it up early, often in the opening scene; land the correction in its own short beat with a callback, at the evidence's own size; close on it as the takeaway a viewer would repeat to a friend"), and "Closing takeaway" becomes "one closing takeaway: the Reveal". `content/style-guide.md` is not edited. Proposed text for the creator, to approve with `/approve-style-guide` once it is in the guide. With spec 36's proposal the whole guide is 499 words, so it still fits on one page and passes `style_guide.check_draft`:
    - `## Uncertainty`: as spec 36 proposed (its 2026-12-16 comment).
    - `## Reveal`, new, after Uncertainty:
    > Every video flips one belief a viewer likely holds. Set it up early as their own assumption ("you'd think..."), never "most people think" without a survey. Land the correction in its own beat with a callback ("Here's the twist: ..."), no bigger than the evidence.
    - `## Closing takeaway`, whole section (it was "Close the answer with one short line that calls back to the opening scene, ..."):
    > Close on the Reveal: one line a viewer would repeat to a friend. No call to action, no list.
    - `## Structure`, whole section. It is spec 36's, cut to make room: item 1 drops the repeated "open on what's at stake, then ask the Question" and "a quick run of", item 2's example says "You'd think" (box 2: "most people think" needs a survey), item 3 drops the conjecture example the Uncertainty section already gives, and the last line is shorter. Items 4 and 5 are as approved.
    > 1. The stakes, then the Question, then an "imagine you..." scene or surprising facts that make it vivid. With the short answer, the opening ends by 30 seconds, about 75 words.
    > 2. The short answer within 30 seconds, framed as a twist: "You'd think X. It's really Y."
    > 3. Evidence Segments form a chain of questions. Each title is a question the previous answer raises; the first line asks it, Sources answer it, and it ends on a marked conjecture, unless it only lays out evidence. Keep the momentum: a running scenario the viewer plays, each beat one claim, one Source and one visual, with callbacks to the opening.
    > 4. "What we don't know yet": the open hypotheses, clearly marked as such.
    > 5. A tease of the Follow-up Questions, ending on the most intriguing one.
    >
    > A two-place comparison may use the script's comparison pattern.
  - **Docs:** README "Research Brief" (checks, a "The Reveal" bullet), "Style Guide" (the rule list), "Timed Script" (checks, flags, a "The Reveal" bullet, the record). `docs/build-spec.md` "Channel format": one Short on the Reveal, and an "Every video flips one common belief" bullet with the creator's words, including the release-copy rule for ticket 16.
  - **New GLOSSARY term:** **Reveal** (Ideas and research). The Question Chain entry names it.
  - **Tests:**
    - `tests/test_research_brief.py`: the Reveal as a chain link, shown near the top of the doc between the hypotheses and the chain, recorded and printed; a Brief that found no Reveal says why, as a limit, and leaves going ahead to the creator; refused, writing nothing: a Brief without a Reveal, a Reveal without its correction, with a reason too, with no Source for its correction, a belief on two lines, two Reveals, a belief on another link.
    - `tests/test_timed_script.py`: Reveal lines and the Hook recorded with `reveal: true` and labelled in the doc; refused: no Reveal line, a Reveal line or Hook without a Source, a Reveal marked as a conjecture, no Short opening on the Reveal, a Reveal Hook on a Short that never lands it; flagged: a closing Segment that never calls back to it, a "most people think" line with no Source; when research found no Reveal, the script has none and is flagged for the creator, and a line marked as one is refused.
    - `tests/test_style_guide.py`: the Reveal rule, and the rule list. `tests/test_skills.py`: the research skill finds the Reveal (step 3), writes it at the evidence's own size or says why not (step 6), and leaves going ahead to the creator (step 7); the script skill lands it, calls back and builds a Short on it; the style-guide skill drafts it.
    - Samples: `research_samples.valid_brief` has a Reveal link (fifth); `test_research_brief.py`'s helpers insert their links before it, so the hypotheses stay links 5 to 7. `script_samples.valid_script` marks the short answer's last line, the closing line (now citing S1 and S4) and Short 1's Hook `reveal: true`; no word count changes, so every length, time and cost stays as it was. `STYLE_GUIDE` gains a Reveal section. `test_timed_script.py`'s number-flag test uses Short 2's Hook, since Short 1's is the Reveal.
    - the fast suite: 818 passed (26 new): a full run of 813, then the 5 skill tests written after it
  - **Merged with spec 41** (the creator edits the script's words in the doc). `script import` goes through `script.write`, so every Reveal rule runs on the creator's edits. `script_edits._line` now reads the doc's `_(the Reveal)_` mark back as it reads `_(conjecture)_`: a line or Hook keeps `reveal` while it keeps the mark, so a rewritten Reveal Hook stays the Reveal, a new line can be marked as one, and taking the mark off every line is refused. Tests: `tests/test_script_import.py` (2 new). README "The creator's edits" and the script skill's import step name the mark.
    - the fast suite after the merge: 853 passed, 19 deselected
  - **For later:**
    - P001's and P002's Briefs predate the Reveal: `research_brief.reveal` gives `{}`, so a script written from them after a reopen still needs a Reveal line and a Reveal Hook (P001's hand-applied Reveal: the New York twist, the closing line and Short 3's Hook). Researched again, their Briefs need the Reveal link.
    - Adopting spoken wording rebuilds the record without `reveal`, so the Reveal flags recorded at writing (no callback, no Reveal) drop out after an adoption. And `adopt.adopt` reads `flag["line"]` for every flag, so an approved script with one of spec 36's Segment flags would fail on adoption with a KeyError (read from the code, not run): `flag.get("line")` fixes it.
- 2026-12-18, the creator approved the combined Style Guide text from specs 36 and 38 in chat ("Approve it"). It is in `content/style-guide.md` and recorded with `approve-style-guide --via chat`, so the Style Guide box is ticked.
