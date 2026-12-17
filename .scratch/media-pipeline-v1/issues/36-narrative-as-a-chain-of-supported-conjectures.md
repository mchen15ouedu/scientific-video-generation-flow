# 36: Every narrative is a chain of questions, answered with evidence and supported conjectures

**What to build:** The channel's identity, in the creator's words: its ideas are "full of scientifically supported conjectures", so every video is told as answers to questions. The Master is a logical chain. Each evidence Segment asks the question the previous answer raises, answers it from the Sources, and ends on a conjecture the evidence supports, marked as a conjecture. Research builds the chain before it searches, so every link has a Source. The creator's own hypotheses in the Idea are each tested and answered, including when the evidence says they are wrong.

**Blocked by:** None (can start immediately). Changing the Style Guide sends it back through the Style Guide Gate.

**Status:** done 2026-12-16

- [x] **Research plans the chain first.** Before searching, the research skill turns the Question into an ordered list of sub-questions and searches each one:
  - its necessary conditions ("what would it take?")
  - the mechanism behind any comparison ("why does Venice work, and does that carry over?")
  - the objections a viewer would raise ("isn't Venice rising?"), only ones a typical viewer would plausibly think (the creator's second review: their own hypotheses are research inputs, not on-screen objections)
  - the consequences ("then what happens to the subway, the buildings, the storms?")
  - every hypothesis the creator wrote in the Idea
- [x] **The chain is recorded.** The Research Brief stores the chain: each sub-question with the Source IDs that answer it, or "no Source found", which becomes a limit under "What the evidence doesn't say". `research write` refuses a sub-question with neither.
- [x] **The creator's hypotheses get a verdict.** The Brief lists each hypothesis from the Idea with a verdict (supported, contradicted, or untested) and its Sources. The Production Doc shows these near the top, so the creator sees where their intuition was right or wrong before the script.
- [ ] **The Style Guide says how to tell the chain.** The Structure section gets a rule like this:
  > Evidence Segments form a chain of questions. Each Segment's title is a question that follows from the previous answer, its first line asks it, it answers with Sources, and it ends on a marked conjecture ("Our conjecture: ...").

  Conjecture markers join the Uncertainty rule. The changed guide needs the creator's approval again.

  Not done: it waits for the creator's approval. `style_guide.RULES` (Structure, Uncertainty) and the style-guide skill have the rule, but `content/style-guide.md` changes only through the creator's `/approve-style-guide` (or their yes in chat), so it is not edited. The proposed text is in the 2026-12-16 comment below.
- [x] **Conjectures are a third kind of line.** The Timed Script gets one besides fact and plain narration: `"conjecture": true`, which must carry a marker and the Source IDs of the evidence it rests on. `script write` flags:
  - a conjecture with no marker or no Source
  - an evidence Segment whose title isn't a question
  - an evidence Segment with no conjecture, unless the creator allows it. The creator wasn't asked how, so the default holds: the Timed Script marks such a Segment `"evidence": true`, and `script write` and the doc report it.
- [x] **Docs and sheets show the chain.** The Production Doc's script view and the reading sheet show the chain at a glance: the Segment questions, in order, with each one's conjecture.
- [x] **Tests** cover a Brief missing a link, a conjecture line with no Source, and a Segment title without a question mark.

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
- 2026-12-16, built.
  - **The creator's decisions it builds on** (2026-12-16, in chat): on the opening, "Stakes, then Question": a video opens on what's at stake, and the Question follows within the opening, still inside the 75-word opening limit. Not asked, so the defaults hold: the 5-step comparison flow is a named pattern the script skill picks, not the only Structure; an evidence Segment without a conjecture is allowed when the Timed Script marks it `"evidence": true`, and the check reports it. Both go to the creator at the Style Guide Gate.
  - **How it works:**
    - Research: `research_brief.FIELDS` gains a required `chain`. Each link has `question` (one line ending in `?`), `kind` (`research_brief.CHAIN_KINDS`: `condition`, `mechanism`, `objection`, `consequence`, `hypothesis`), `sources`, and `no_source_found` when no Source answers it. `research_brief._chain_problems` refuses a chain under 2 links, a link with neither Source IDs nor `no_source_found` (or both), an unknown kind, and a cite that isn't a Source or is a News Peg. `research check` runs the same checks.
    - The creator's hypotheses are the chain's `hypothesis` links, so each one is also searched as a sub-question. Each carries a `verdict` (`research_brief.VERDICTS`): `supported` or `contradicted` with its Sources, `untested` with none. `_verdict_problems` refuses a hypothesis without one, a verdict its Sources don't fit, and a verdict on any other link.
    - `research_brief.render` opens the doc's `## Research Brief` with "### Your hypotheses" (each verdict and its Sources, or "Your Idea states no hypothesis to test."), then "### The question chain" (each link with its kind and Sources), then the Sources. A `no_source_found` link is added under Limits as "No Source found: <question>".
    - Script: a line may carry `"conjecture": true`. `timed_script._line_record` flags a conjecture with no marker (`timed_script.CONJECTURE_MARKER`: conjecture, guess, suspect, think, probably, likely, perhaps or maybe, as in "Our conjecture: ..." or "Our best guess: ...") or no Source ID; the doc labels it `_(conjecture)_` and `[Flagged: no marker]` or `[Flagged: no Source]`. A conjecture marked `factual` is refused.
    - `timed_script._segment_flags` flags an evidence Segment whose title doesn't end in `?`, and one with no conjecture unless it is marked `"evidence": true`. Those are flags, as the spec says, not refusals: written and listed for the creator, like a factual sentence with no Source. `evidence: true` on another role, or on a Segment that has a conjecture, is refused. The doc's summary counts flagged sentences and Segments ("1 sentence and 2 Segments flagged"), and a "Flagged Segments" list follows the flagged sentences.
    - `timed_script.question_chain(record)` gives the evidence Segments in order, each with its heading number, question (its title), conjecture lines and `evidence_only`. The doc's `## Timed Script` shows it as "### The question chain" before the Segments, with Source IDs and flags. The Reading Sheet shows it after "How to record" as "**The question chain**", to find your way and not to read aloud, with no Source IDs (`reading_sheet._chain`).
    - The opening needs no code change: `script write` already asks for a line ending in `?` in the question Segment, so stakes can come first, and the Question and short answer together already must end by 0:30 (75 words at 150 words a minute).
  - **The record:** `research-brief.json` gains `chain[]` (`question`, `kind`, `sources`, `no_source_found`, `verdict`). `timed-script.json` lines gain `conjecture: true` and evidence-only Segments `evidence: true`, each only when set, so older records read the same. `flags[]` entries carry `segment` instead of `line` for a Segment flag. The registry's `script.flagged` counts both. `script write` prints `evidence_only`, the Segments marked evidence only.
  - **Skills:**
    - research: step 3 opens with "Plan the question chain first", a new "### Plan the question chain" sub-section (the five kinds, objections only ones a typical viewer would plausibly think, every hypothesis in the Idea, hypotheses as research inputs), then "### Search each link" over the old search text. No step renumbered. Step 6's JSON has a `chain` and a **chain** field rule (kinds, `no_source_found` becomes a limit, `verdict`). Step 7 reports the verdicts.
    - script: step 4 tells the evidence as a chain, the `question` role opens on "the stakes, then the Question", an evidence Segment's title is its question, `"evidence": true` is for rare evidence-only Segments, and a new **conjecture** field rule. The example has an evidence Segment ending on a conjecture. New sub-sections "### The creator's hypotheses" (voiced only when a typical viewer would plausibly think it) and "### The comparison pattern" (the creator's 5 steps, mapped to roles).
    - style-guide: step 3 says the Structure section tells the chain and opens on the stakes, and the Uncertainty section adds the conjecture marker.
  - **The Style Guide:** `style_guide.RULES["Structure"]` now asks for "an opening on the stakes, then the Question, and the short answer within 30 s (about 75 words in all); evidence Segments form a chain of questions: each title is a question that follows from the previous answer, its first line asks it, it answers it with Sources, and it ends on a marked conjecture ("Our conjecture: ...")", then the last two parts. `RULES["Uncertainty"]` adds "a conjecture is marked as one ("Our conjecture: ...") and names the Sources it rests on". The Voice and other entries are unchanged. `content/style-guide.md` is not edited. Proposed text for the creator, to approve with `/approve-style-guide` once it is in the guide (497 words, so it still fits on one page and passes `style_guide.check_draft`):
    - `## Uncertainty`, whole section:
    > Facts and hypotheses always sound different. A fact is said plainly and carries its Source. A hypothesis gets a marker: "one idea is", "some researchers think", "nobody has tested this yet". A conjecture says so ("Our conjecture: ...") and names the Sources it rests on. When experts disagree, say so in one line. Give ranges when the Sources give ranges. Never round a hypothesis up into a fact.
    - `## Structure`, whole section (items 1 and 3 change, and a last line names the comparison pattern; 2, 4 and 5 are as approved):
    > 1. The stakes, then the Question: open on what's at stake, then ask the Question, then an "imagine you..." scene or a quick run of surprising facts that makes it vivid. With the short answer, the opening ends by 30 seconds, about 75 words.
    > 2. The short answer within 30 seconds, framed as the twist on what most people assume: "Most people think X. It's really Y."
    > 3. Evidence Segments form a chain of questions. Each Segment's title is a question that follows from the previous answer, its first line asks it, it answers with Sources, and it ends on a marked conjecture ("Our conjecture: ..."), unless it only lays out evidence. Keep the momentum: a running scenario the viewer plays, each beat one claim, one Source and one visual, with callbacks to the opening.
    > 4. "What we don't know yet": the open hypotheses, clearly marked as such.
    > 5. A tease of the Follow-up Questions, ending on the most intriguing one.
    >
    > A Question comparing two places ("Could A become B?") may use the script's comparison pattern.
  - **Docs:** README "Research Brief" (checks, a "The question chain" bullet), "Timed Script" (checks, flags, a "The chain of questions" bullet, the record), the registry's `flagged`, and the Reading Sheet bullet. `docs/build-spec.md` "Channel format": the Master opens on the stakes, and an "Every narrative is a chain of questions" bullet with the creator's words and dates.
  - **New GLOSSARY terms:** **Question Chain** (Ideas and research) and **Conjecture** (Scripting).
  - **Tests:**
    - `tests/test_research_brief.py`: the chain in order with each link's kind and Sources, before the Sources; a link no Source answers becomes a limit and is recorded; each hypothesis's verdict near the top of the doc, before the chain; an Idea with no hypothesis says so; refused, writing nothing: a link with neither Source IDs nor "no Source found" (the Brief missing a link), no `chain`, a chain of one link, a link that isn't a question, an unknown kind, an unknown Source, a News Peg, Sources plus `no_source_found`, a hypothesis without a verdict or with an unknown one, a supported hypothesis with no Source, an untested one with Sources, a verdict on a link that isn't a hypothesis, a non-text Source ID.
    - `tests/test_timed_script.py`: a conjecture recorded with `conjecture: true` and its Sources, labelled in the doc; a conjecture line with no Source flagged; one with no marker flagged; a conjecture marked factual refused; an evidence Segment title without a question mark flagged and counted; an evidence Segment with no conjecture flagged; one marked evidence only not flagged and reported in the record, the output and the doc; `evidence: true` on a Segment with a conjecture or on the short answer refused; the doc's chain view before the Segments.
    - `tests/test_reading_sheet.py`: the sheet's chain view before the lines, with no Source IDs.
    - `tests/test_style_guide.py`: the Structure rule (stakes, then the Question; about 75 words; the chain of questions with question titles, first line, Sources and the marked conjecture) and the Uncertainty rule (the conjecture marker and its Sources).
    - `tests/test_skills.py`: the research skill plans the chain before its search commands, with the five kinds and the typical-viewer rule (step 3), and writes `chain`, `no_source_found` and `verdict` (step 6); the script skill's step 4 has the conjecture rule, `"evidence": true`, the comparison pattern, the hypotheses rule and the stakes-first opening; the style-guide skill's step 3 drafts the chain rule.
    - Samples: `tests/research_samples.valid_brief` has a 4-link chain and no hypothesis (the sample Idea states none). `tests/script_samples.valid_script`'s evidence titles are questions and each evidence Segment ends on a marked, sourced conjecture of the same word count, so every length, time and cost stays as it was. `STYLE_GUIDE` follows the new Structure and Uncertainty rules. `tests/test_timed_script.py`, `test_narration.py`, `test_reopen.py` and `test_shorts.py` quote the new titles.
    - the fast suite: 679 passed (35 new)
  - **For spec 38:** a new kind of chain link (a viewer's belief) is one entry in `research_brief.CHAIN_KINDS`. `timed_script.question_chain` is the one place the doc and the Reading Sheet read the chain from, so a Reveal line can join each link there. A script-level flag can go in `flags[]` beside the `line` and `segment` ones.
  - **For later:** P001's approved script (the comparison-pattern version) has no `conjecture` marks, and three of its evidence Segments (seg5, seg6, seg8) end on no conjecture. It is not re-checked; written again after a reopen, those Segments would be flagged unless marked `"evidence": true`, and its conjecture lines would need their Source IDs.
