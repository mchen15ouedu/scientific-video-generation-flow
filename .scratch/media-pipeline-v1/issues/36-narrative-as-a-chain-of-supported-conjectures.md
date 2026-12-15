# 36: Every narrative is a chain of questions, answered with evidence and supported conjectures

**What to build:** The channel's identity, in the creator's words: its ideas are "full of scientifically supported conjectures", so every video is told as answers to questions. The Master is a logical chain. Each evidence Segment asks the question the previous answer raises, answers it from the Sources, and ends on a conjecture the evidence supports, marked as a conjecture. Research builds the chain before it searches, so every link has a Source. The creator's own hypotheses in the Idea are each tested and answered, including when the evidence says they are wrong.

**Blocked by:** None (can start immediately). Changing the Style Guide sends it back through the Style Guide Gate.

**Status:** ready-for-agent

- [ ] **Research plans the chain first.** Before searching, the research skill turns the Question into an ordered list of sub-questions and searches each one:
  - its necessary conditions ("what would it take?")
  - the mechanism behind any comparison ("why does Venice work, and does that carry over?")
  - the objections a viewer would raise ("isn't Venice rising?")
  - the consequences ("then what happens to the subway, the buildings, the storms?")
  - every hypothesis the creator wrote in the Idea
- [ ] **The chain is recorded.** The Research Brief stores the chain: each sub-question with the Source IDs that answer it, or "no Source found", which becomes a limit under "What the evidence doesn't say". `research write` refuses a sub-question with neither.
- [ ] **The creator's hypotheses get a verdict.** The Brief lists each hypothesis from the Idea with a verdict (supported, contradicted, or untested) and its Sources. The Production Doc shows these near the top, so the creator sees where their intuition was right or wrong before the script.
- [ ] **The Style Guide says how to tell the chain.** The Structure section gets a rule like this:
  > Evidence Segments form a chain of questions. Each Segment's title is a question that follows from the previous answer, its first line asks it, it answers with Sources, and it ends on a marked conjecture ("Our conjecture: ...").

  Conjecture markers join the Uncertainty rule. The changed guide needs the creator's approval again.
- [ ] **Conjectures are a third kind of line.** The Timed Script gets one besides fact and plain narration: `"conjecture": true`, which must carry a marker and the Source IDs of the evidence it rests on. `script write` flags:
  - a conjecture with no marker or no Source
  - an evidence Segment whose title isn't a question
  - an evidence Segment with no conjecture, unless the creator allows it
- [ ] **Docs and sheets show the chain.** The Production Doc's script view and the reading sheet show the chain at a glance: the Segment questions, in order, with each one's conjecture.
- [ ] **Tests** cover a Brief missing a link, a conjecture line with no Source, and a Segment title without a question mark.

## Comments

- From the creator, 2026-12-10, after reading P001's first approved script (Manhattan as Venice). Their points:
  - The script never says why Manhattan can't be Venice. It mentions the city's plans but skips the logic.
  - Their hypotheses went unanswered: is Venice rising because its closed lagoon gathers sediment? Must the subway and tunnels go if water stands meters above the street? Venice stands on stone pillars, so what happens to New York's steel and concrete in seawater?
  - "We need to put more logical hypothesis in the narrative to make the video interesting and logically sound."
  - Then: "The channel's idea is full of scientifically supported conjectures. That's why I want to make them as an answering question format."
- What the evidence said about those hypotheses. These are the examples the hypothesis verdicts should produce:
  - "Venice is rising with lagoon sediment": contradicted. The lagoon lost about 110 million m³ of sediment from 1927 to 2002, its marshes more than halved (Sarretta 2010), and the city sank (Zanchettin 2021). The gates also keep storm mud off the marshes (Tognin 2022).
  - "The subway must go": supported conjecture, with no direct study. Sandy flooded eight tunnels at about $5 billion in transit damage (NHC 2013), and the groundwater is rising (NYC LMCR study).
  - "Venice stands on stone pillars": contradicted. It stands on wooden piles in soft clay (Ceccato 2013).
  - "Steel and concrete can't take seawater": supported. Chloride rusts the bars and cracks the concrete, worst in wet-dry zones (Ali 2024).
- Done by hand for P001 on 2026-12-10, as the reference example:
  - Script Approval was withdrawn (see spec 37).
  - The Brief was rewritten: 15 Sources, 24 claims.
  - The script was rewritten as 8 question-titled evidence Segments, each ending on a marked conjecture. It has 1,039 words and 0 flags.
  - Scratch inputs: `scratchpad/p001v2/brief.json`, `build_script.py`.
- The first research pass searched the topic broadly ("Manhattan + Venice + sea level"), and none of these links came up. That is why the chain has to be planned before searching.
- 2026-12-10, creator's second review of P001 (the question-chain version). Two lessons:
  - **The creator's hypotheses are research inputs, not on-screen objections.** I had voiced their own guess ("isn't Venice's lagoon filling up with mud, lifting the city?") as if a viewer would ask it. The creator said it was their own thought with no study behind it, and regular viewers wouldn't hold it. Research still tests every hypothesis in the Idea, and the facts it turns up can still be used. But a hypothesis becomes a line the viewer "asks" only when a typical viewer would plausibly think it. The "objections a viewer would raise" checkbox above should say so, and the hypothesis verdicts stay in the Brief and doc for the creator.
  - **The creator's flow for a comparison Question (A could become B?).** This should become the Style Guide's Structure, or a named pattern the script skill picks when the Question compares two places:
    1. Stakes, then the comparison: the threat ("Manhattan will be under water, the city abandoned. Oh no!"), then "But wait, B already lives with it", then the Question and the vivid scene (gondolas on Broadway).
    2. What B is going through now.
    3. How A differs from B: first the similarities, then the key differences, named up front.
    4. One Segment per difference (subway, buildings, storms), then what we don't know.
    5. What's next, ending on "could we invent our way there?": the opportunities (coatings, sealed subways, buildings that live with water), as Follow-up teases.
  - Conflict to resolve: the Style Guide says "the opening Question in the first sentence", but this flow opens on the stakes. The CLI only needs a line ending in "?" in the question Segment. The 75-word, 30-second cap on Question plus short answer still applies; P001's opener first came out at 76 words.
  - P001 was rewritten this way on 2026-12-10: 10 Segments, 926 words, 0 flags. Scratch input: `scratchpad/p001v2/build_script_v3.py`.
