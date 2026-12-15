# 31: Voice rule: a storytelling narrator, not the creator's credentials

**What to build:** The pipeline's own Style Guide rules and the style-guide skill match the creator's decision. Videos are told by a curious narrator who presents facts and clearly marked hypotheses, in the storytelling manner of the Zenn channel (@Zenn0009). They never lean on the creator's credentials or personal story.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `style_guide.RULES["Voice"]` reads, in substance: "a curious narrator talking to 'you'; facts carry the video; no creator credentials or personal story"
- [ ] `style_guide.RULES["Uncertainty"]` asks that facts and hypotheses always sound different (a plain statement with its Source, against a marked hypothesis)
- [ ] The style-guide skill's step 2 ("Learn the creator's angle", with its `own-papers` call and fill-in Voice) becomes "learn the channel's storytelling model". Its example draft drops "First person. Open with my angle as ..."
- [ ] `docs/build-spec.md`, section "Channel format", records the decision with its date
- [ ] `tests/test_skills.py` and the style-guide tests still pass, and are updated where they quote the old wording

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
