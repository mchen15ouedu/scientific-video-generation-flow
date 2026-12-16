# 31: Voice rule: a storytelling narrator, not the creator's credentials

**What to build:** The pipeline's own Style Guide rules and the style-guide skill match the creator's decision. Videos are told by a curious narrator who presents facts and clearly marked hypotheses, in the storytelling manner of the Zenn channel (@Zenn0009). They never lean on the creator's credentials or personal story.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-16

- [x] `style_guide.RULES["Voice"]` reads, in substance: "a curious narrator talking to 'you'; facts carry the video; no creator credentials or personal story"
- [x] `style_guide.RULES["Uncertainty"]` asks that facts and hypotheses always sound different (a plain statement with its Source, against a marked hypothesis)
- [x] The style-guide skill's step 2 ("Learn the creator's angle", with its `own-papers` call and fill-in Voice) becomes "learn the channel's storytelling model". Its example draft drops "First person. Open with my angle as ..."
- [x] `docs/build-spec.md`, section "Channel format", records the decision with its date
- [x] `tests/test_skills.py` and the style-guide tests still pass, and are updated where they quote the old wording

## Comments

- Decided by the creator on 2026-12-02, reviewing the first Style Guide draft: "don't put my personal creditability in there. It's just spilling out facts and hypothesis type of video. Other styles, follows this guy: https://www.youtube.com/@Zenn0009/videos".
- `content/style-guide.md` was rewritten to match that day. It passes `style_guide.check_draft` (428 words), so it was edited in place: `style-guide draft` never overwrites an existing guide.
- What the Zenn style means in practice (studied from "Why Don't We Build Castles Anymore?" and "Why Every Culture On Earth Invented Dragons"):
  - "imagine you..." openings and a role-play game the viewer is put into
  - short fragments, numbers landed as punchlines, everyday analogies
  - the common myth turned into a twist
  - callbacks, and a closing reframe of the opening image
  - hypotheses marked lightly ("plenty of serious researchers think it reaches way too far")
- Zenn holds the answer back ("by the end of this video, you'll know exactly why"). The pipeline still requires the short answer by 0:30, so the guide frames that answer as the twist on what most people assume.
- Zenn reads at about 195 words a minute (1,668 words in 8:31). The creator's own measured pace sets the timing, so nothing changes there.
- The style's role-play device clashes with the number flag. In P001, "You run New York, and the year is 1856." was flagged ("Has a number but cites no Source ID") although it states no fact. It was resolved by citing S13 (the gauge started in 1856). A scenario line with a number and no Source will keep getting flagged, so decide whether `factual: false` lines skip the number flag, or whether they keep it and the skill says to cite.
- Open question for the creator, separate from the Voice: the build spec puts the creator's own papers first in research "when relevant". That's about evidence, not credibility, so it was left alone. Confirm it still stands.
- 2026-12-16, the creator, asked whether `factual: false` lines skip the number flag: "Keep the flag". A `factual: false` line with a number still needs a Source, and the script skill says to cite one. On "the creator's own papers first when relevant": the creator didn't choose, so the default holds and it stays as it is.
- 2026-12-16, built.
  - **How it works:**
    - `style_guide.RULES["Voice"]` asks for "a curious narrator talking to 'you', in the storytelling manner of the Zenn channel; facts carry the video; no creator credentials or personal story". `RULES["Uncertainty"]` asks that "facts and hypotheses always sound different, a plain statement with its Source against a marked hypothesis". `style-guide check` prints both under `rules`, and `style-guide draft` names them when a section is missing. Each stays one entry of its own, so specs 36 and 38 can change the other rules without touching them.
    - The style-guide skill's step 2 is now "Learn the channel's storytelling model": the 12-02 decision, `docs/build-spec.md` "Channel format", and the Zenn techniques to borrow, never its lines or topics. It no longer calls `research own-papers`, and its `allowed-tools` no longer pre-approve it. Step 3 writes the guide as rules for the narrator. Its example opens "A curious narrator, not an expert." instead of "First person. Open with my angle as ...".
    - The script skill's `lines` rule says a sentence with a number and no Source ID is flagged even when `factual` is `false`, so a scenario line such as "You run New York, and the year is 1856." cites the Source its number comes from. `timed_script.py` is unchanged: its number flag (`_line_record`, `NUMBER_NO_SOURCE`) already does this.
    - `docs/build-spec.md`, "Channel format", has a "Voice" bullet: the date, the creator's words, the narrator and the Zenn model, and a note that the creator's own papers first in research is about evidence, not credibility.
  - **The record:** no new fields.
  - **The Style Guide:** `content/style-guide.md` is not edited. The guide the creator approved on 2026-12-02 (`/approve-style-guide`, its sha256 still matches) already says what the new rules ask. Its Voice and Uncertainty sections match, and its Numbers section says "Every number carries a Source ID", which is the "Keep the flag" rule. So nothing in it has to change, and its approval stands. If the creator wants the scenario case spelled out, this is the proposed wording, replacing the last sentence of `## Numbers`. It would go back through the Style Guide Gate:
    > Every number carries a Source ID, even inside a scenario the viewer plays: "You run New York, and the year is 1856." cites the Source for 1856.
  - **Tests:**
    - `tests/test_style_guide.py`: `style-guide check` lists a Voice rule asking for a curious narrator talking to 'you', facts carrying the video and no creator credentials or personal story, with no "first person"; and an Uncertainty rule asking that facts and hypotheses always sound different, a plain statement with its Source against a marked hypothesis.
    - `tests/test_skills.py`: the style-guide skill's step 2 is "Learn the channel's storytelling model", with no "creator's angle", "my angle", "First person" or `own-papers`, and it doesn't pre-approve `research own-papers`. The script skill says a scenario line with a number still cites its Source. The old guards pass unchanged.
    - `tests/script_samples.py`: the sample Style Guide's Voice and Uncertainty sections follow the new rules. Its Voice said "First person. Open with my own angle as a hydrologist".
    - `tests/test_timed_script.py`: the existing test that a sentence with a number and no Source ID is flagged even when not marked factual covers the kept flag.
    - the fast suite: 551 passed
  - **New terms:** none.
