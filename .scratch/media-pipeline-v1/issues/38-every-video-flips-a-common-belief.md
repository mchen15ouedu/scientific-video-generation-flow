# 38: Every video flips one common belief (the Reveal)

**What to build:** Every Production carries a **Reveal**: a belief a general viewer likely holds about the topic, which the evidence overturns or seriously corrects. The video sets the belief up, lands the correction in its own beat, and closes on it, so viewers come away thinking "Oh, I didn't know that" or "I always thought it was the rising sea!". The correction must itself be true. A Reveal never swaps one misconception for another.

**Blocked by:** None (can start immediately). Works with spec 36: the Reveal is one link in the question chain. Changing the Style Guide sends it back through the Style Guide Gate.

**Status:** ready-for-agent

- [ ] **Research finds the Reveal.** The research skill looks for the belief the evidence corrects, as one of the chain's sub-questions ("what does everyone assume here, and is it right?").
  - The Brief stores `reveal: {"belief", "correction", "sources"}`.
  - `research write` refuses a Brief with no Reveal, unless it records why none was found. That case becomes a limit under "What the evidence doesn't say", and the creator decides whether to go ahead.
- [ ] **The belief must be one a general viewer holds.** It is not the creator's private hypothesis (see spec 36). The script never claims "most people think X" as a fact unless a Source (a survey) backs it. It frames the belief as the viewer's natural assumption instead: "you'd think", "it's easy to blame".
- [ ] **The correction states the evidence's own size.** "About half of it is the land sinking", not "it's the land, not the sea". The research skill checks that the correction doesn't overshoot its Sources.
- [ ] **The Style Guide gets a Reveal rule.** For example:
  > Set the belief up early, often in the opening scene. Land the correction in its own short beat with a callback ("Remember how we started, with the rising sea? Here's the twist: ..."). Close the video on it as the takeaway a viewer would repeat to a friend.

  This replaces or extends the current short-answer "Most people think X. It's really Y." rule, which applies to the Question's answer and can stay.
- [ ] **The Timed Script marks the Reveal.** Its lines carry `"reveal": true` and need Source IDs. `script write` refuses a script with no Reveal line, and flags one that never comes back in the closing Segment.
- [ ] **One Short is built on the Reveal**, with the Reveal as its Hook ("Half of New York's sea level rise isn't the sea at all.").
- [ ] **Release copy leads with the Reveal.** The title, description and thumbnail line, when the release stage writes them, lead with it, within the No clickbait rule.
- [ ] **Tests** cover a Brief without a Reveal, a Reveal line without a Source, and a script that never calls back to it.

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
