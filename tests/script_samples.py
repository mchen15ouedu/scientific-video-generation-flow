"""Sample Style Guide and Timed Script, and helpers that bring P001 to the script stage."""

from __future__ import annotations

import json
from pathlib import Path

from research_samples import brief_works, valid_brief
from samples import handle_sample_inbox

STYLE_GUIDE = """\
# Style Guide

## Voice

A curious narrator talking to "you", never the creator's credentials or personal story: the facts carry the video.

## Reading level

About a 9th-grade reading level: short sentences, everyday words, technical terms explained once.

## Analogies

One analogy or local example per Segment, ideally an Oklahoma river or lake.

## Numbers

Round every number and always give its unit: "about 300 metres", never "297.6".

## No clickbait

No clickbait superlatives: no "shocking", "insane" or "the biggest ever".

## Uncertainty

Facts and hypotheses always sound different: a fact is said plainly with its Source, a hypothesis
gets a marker ("some researchers think"). A conjecture says so ("Our conjecture: ...") and names
the Sources it rests on. Say "we don't know yet" when we don't.

## Reveal

Every video flips one belief a viewer likely holds: "you'd think" it, never "most people think" it
without a survey. Set it up early, land the correction in a few short lines of its own, with a callback, as big
as the evidence says.

## Closing takeaway

Close on the Reveal: the one takeaway the viewer can repeat to a friend.

## Structure

The stakes, then the Question, and the short answer within 30 seconds. Then the evidence
Segments as a chain of questions: each title asks the question the last answer raised, and each
ends on a marked conjecture. Then what we don't know yet, and a tease of the Follow-up Questions.
"""


def researched_p001(workspace, openalex):
    """P001 'Why do rivers meander?' with the sample Research Brief written; no Style Guide yet."""
    handle_sample_inbox(workspace)
    openalex.add(*brief_works())
    result = workspace.run("research", "write", "P001", write_file(workspace, "brief.json", json.dumps(valid_brief())))
    assert result.exit_code == 0, result.err


def approve_style_guide(workspace):
    draft_style_guide(workspace)
    assert workspace.run("approve-style-guide").exit_code == 0


def line(text: str, *sources: str, factual: bool | None = None) -> dict:
    """A narration line; factual when it cites Sources, unless said otherwise."""
    return {"text": text, "factual": bool(sources) if factual is None else factual, "sources": list(sources)}


def conjecture(text: str, *sources: str) -> dict:
    """A conjecture line: marked as one, resting on the Sources of the evidence it follows from."""
    return {"text": text, "factual": False, "conjecture": True, "sources": list(sources)}


def reveal(text: str, *sources: str) -> dict:
    """A Reveal line: the evidence's correction of the belief a viewer likely holds, with its Sources."""
    return {"text": text, "factual": True, "reveal": True, "sources": list(sources)}


def filler(count: int, start: int = 1) -> list[dict]:
    """Sourced 12-word lines that pad an evidence Segment to a realistic length."""
    return [
        line(f"Mapped channel line {n} shows that bend shifting toward its outer bank.", "S5")
        for n in range(start, start + count)
    ]


def valid_script() -> dict:
    """A Timed Script for P001 (Why do rivers meander?) that passes every check.

    734 words: 4:53.6 at 150 words/min. The Question and short answer are 72 words
    (0:28.8). The AI Shot covers 51 words (20.4 s). The evidence Segments form a chain of
    questions: each title asks one, and each ends on a marked conjecture with its Sources.
    The short answer lands the Reveal (bends grow on their own; nothing is in the river's way),
    the closing Segment calls back to it, and Short 1 opens on it as its Hook.
    """
    return {
        "segments": [
            {
                "id": "seg1", "role": "question", "title": "Why do rivers bend?",
                "lines": [  # 30 words
                    line("Why do rivers wander back and forth across the land instead of running straight to the sea?"),
                    line("I study rivers for a living, and this question still makes me curious."),
                ],
                "shots": [{"kind": "map", "source": "S5",
                           "direction": "Satellite view of the lower Mississippi's loops, slowly zooming out."}],
            },
            {
                "id": "seg2", "role": "short-answer", "title": "The short answer",
                "lines": [  # 42 words
                    line("Water runs fastest on the outside of a bend, so it wears that bank away "
                         "while sand piles up on the inside.", "S4"),
                    line("Over the years, each bend grows and creeps sideways.", "S1"),
                    reveal("So a river bends because every bend keeps making itself bigger.", "S1", "S4"),
                ],
                "shots": [{"kind": "diagram",
                           "direction": "Animated cross-section of a bend: fast water outside, sand settling inside."}],
            },
            {
                "id": "seg3", "role": "evidence", "title": "Why does the outer bank wear away?",
                "lines": [  # 71 + 300 = 371 words
                    line("Picture a bend in the Canadian River near Norman."),
                    line("The water on the outside of the curve moves faster than the water on the inside.", "S4"),
                    line("Fast water picks up sand and soil, so the outer bank slowly wears away.", "S4"),
                    line("Slow water drops its sand, so the inner bank builds out into a sandy beach.", "S4"),
                    line("It works like a car taking a corner: whatever is on the outside gets flung the hardest."),
                    *filler(24),
                    conjecture("Our guess: the faster the outside water runs, the faster bends grow.", "S4"),
                ],
                "shots": [{"kind": "chart", "source": "S5",
                           "direction": "Animated chart of channel lines moving outward, 1930 to 2020."}],
            },
            {
                "id": "seg4", "role": "evidence", "title": "Do plants hold the banks?",
                "lines": [  # 107 words
                    line("Plants change everything about how a river bends.", "S3"),
                    line("Rivers with plants on their banks move sideways about ten times more slowly "
                         "than rivers without them.", "S3"),
                    line("Roots hold the soil together, so the outer bank wears away much more slowly.", "S1"),
                    line("Think of a lawn after a storm: the grassy patches stay put while bare dirt "
                         "washes into the street."),
                    line("Bare banks let bends move about twice as fast as banks held by roots.", "S1"),
                    line("Before land plants evolved, rivers spread out in wide, braided sheets instead "
                         "of single winding channels.", "S3"),
                    conjecture("Our conjecture: the tall trees along a riverbank are quietly holding that river's "
                               "shape in place, year after year.", "S1", "S3"),
                ],
                "shots": [{"kind": "stock", "direction": "Close-up of tree roots holding a riverbank together."}],
            },
            {
                "id": "seg5", "role": "evidence", "title": "Why do loops cut themselves off?",
                "lines": [  # 92 words; lines 1-4 (51 words) under the AI Shot
                    line("Bends do not grow forever.", "S2"),
                    line("As two bends creep toward each other, the strip of land between them gets "
                         "thinner and thinner.", "S2"),
                    line("In a big flood, the river breaks through that narrow neck and takes the shortcut.", "S2"),
                    line("The old loop is left behind as a curved lake, called an oxbow lake.", "S2"),
                    line("It is like a shortcut worn across a park lawn when the path curves too much."),
                    line("Mapped channel lines show some Mississippi bends moving hundreds of metres "
                         "in ninety years.", "S5"),
                    conjecture("Our best guess: the new, straighter channel will soon bend again.", "S1", "S2"),
                ],
                "shots": [
                    {"kind": "ai", "lines": [1, 2, 3, 4],
                     "direction": "Stylised animation of a river loop pinching off into an oxbow lake; "
                                  "clearly illustrated, not real footage."},
                    {"kind": "stock", "lines": [5, 6, 7],
                     "direction": "Drone footage of an oxbow lake beside a winding river."},
                ],
            },
            {
                "id": "seg6", "role": "what-we-dont-know", "title": "What we don't know yet",
                "lines": [  # 48 words
                    line("Here is what we don't know yet."),
                    line("Most of these measurements come from a few dozen well-studied rivers.", "S1"),
                    line("Studies also disagree on how much plants slow a river, by about a factor of two.", "S1", "S3"),
                    line("And nobody can say yet how bigger floods will change how fast bends move."),
                ],
                "shots": [{"kind": "map", "source": "S1",
                           "direction": "World map of rivers with the few dozen well-studied ones lit up."}],
            },
            {
                "id": "seg7", "role": "follow-up-tease", "title": "Coming up next",
                "lines": [  # 44 words
                    reveal("So here is the one thing to remember: every bend in a river keeps feeding itself.",
                           "S1", "S4"),
                    line("Next, I want to find out how bigger floods will reshape these bends."),
                    line("And I want to know why the best-studied rivers may not tell the whole story."),
                ],
                "shots": [{"kind": "stock", "direction": "Floodwater spreading over a river's banks."}],
            },
        ],
        "shorts": [
            {"segments": ["seg1", "seg2"],  # 13 + 72 words: 34 s
             "hook": reveal("Rivers almost never run straight, and the reason is hiding in every bend.", "S4")},
            {"segments": ["seg4"], "question": "How much do plants slow a river down?",  # 8 + 107 words: 46 s
             "hook": line("Plants can slow a wandering river about tenfold.", "S3")},
            {"segments": ["seg5"], "question": "How does a river cut off its own loop?",  # 12 + 92 words: 41.6 s
             "hook": line("Sometimes a river takes a shortcut and leaves a whole lake behind.", "S2")},
        ],
        "follow_ups": [
            {"question": "How will bigger floods change how fast river bends move?", "drawn_from": "open_questions"},
            {"question": "Do a few dozen well-studied rivers tell us how all rivers bend?", "drawn_from": "limits"},
            {"question": "Why do studies disagree on how much plants slow rivers?", "drawn_from": "disagreements"},
            {"question": "Do rivers on Mars meander the same way?", "drawn_from": "new"},
        ],
    }


def write_script(workspace, script: dict, code: str = "P001"):
    return workspace.run("script", "write", code, write_file(workspace, "timed-script.json", json.dumps(script)))


def write_file(workspace, name: str, text: str) -> str:
    path = workspace.root / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def draft_style_guide(workspace, text: str = STYLE_GUIDE):
    return workspace.run("style-guide", "draft", write_file(workspace, "style-guide-draft.md", text))


def style_guide_path(workspace) -> Path:
    return workspace.content / "style-guide.md"
