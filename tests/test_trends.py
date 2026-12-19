"""The Trend check (spec 59): every Production waiting for research is put in a niche, compared only
within it against what audiences watch now, and one is picked to research next.

Claude studies the trends and makes the comparison inside the /trends skill; these tests drive the
deterministic CLI the skill calls: `trends plan` and `trends write`.
"""

import json
import re

import pytest

from samples import doc_of, handle_sample_inbox, sections
from script_samples import researched_p001

WAITING_IDEAS = [
    "Can data centers use the wastewater from fracking sites to cool off?",
    "Could AI training be scheduled for when the wind blows?",
    "Why does caffeine keep us awake?",
]


def add_ideas(workspace, texts):
    with open(workspace.inbox, "a", encoding="utf-8", newline="") as f:
        for text in texts:
            f.write(f"\n{text}\n")


def pick_up(workspace, questions: list[str]) -> list[str]:
    """Each new Idea becomes a Production asking the matching question; returns their codes."""
    ideas = [idea["id"] for idea in workspace.new_ideas()]
    result = workspace.apply({"productions": [{"question": q, "ideas": [i]} for q, i in zip(questions, ideas)]})
    return [p["code"] for p in result.json()["productions"]]


CRITERIA = ("attention", "peg", "hook", "evidence", "risk")


def five_waiting(workspace) -> None:
    """P001 rivers, P002 sinkholes, P003 data centers, P004 AI and the wind, P005 caffeine: all waiting."""
    handle_sample_inbox(workspace)
    add_ideas(workspace, WAITING_IDEAS)
    pick_up(workspace, ["Can data centers cool off with fracking wastewater?", "Could AI training follow the wind?",
                        "Why does caffeine keep us awake?"])


def scores(*values: int) -> dict:
    return {name: {"score": value, "why": f"Seen in what audiences watch now [T{n % 3 + 1}]."}
            for n, (name, value) in enumerate(zip(CRITERIA, values))}


def comparison() -> dict:
    """A valid comparison of the five waiting Productions in three niches; P003 is picked."""
    return {
        "niches": [
            {"name": "Rivers and land", "productions": ["P001", "P002"], "best": "P002"},
            {"name": "AI and energy", "productions": ["P003", "P004"], "best": "P003"},
            {"name": "Mind and chemistry", "productions": ["P005"], "best": "P005"},
        ],
        "scores": {
            "P001": scores(2, 1, 3, 5, 5),
            "P002": scores(3, 4, 4, 4, 5),
            "P003": scores(5, 5, 4, 3, 4),
            "P004": scores(4, 3, 3, 3, 5),
            "P005": scores(3, 2, 3, 5, 5),
        },
        "next": {"production": "P003", "reason": "AI's thirst for power and water leads the news this month [T1]."},
        "trend_sources": [
            {"id": "T1", "title": "Data centers and water use", "outlet": "Example News", "url": "https://example.org/dc",
             "date": "2026-12-10"},
            {"id": "T2", "title": "What Shorts viewers watched in 2026", "outlet": "Example Trends",
             "url": "https://example.org/shorts", "date": "2026-12-01"},
            {"id": "T3", "title": "Sinkholes go viral again", "outlet": "Example Daily",
             "url": "https://example.org/sinkholes", "date": "2026-11-28"},
        ],
    }


def write(workspace, value) -> "Result":
    path = workspace.root / "comparison.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return workspace.run("trends", "write", str(path))


def test_trends_plan_lists_only_the_productions_waiting_for_research(workspace, openalex):
    researched_p001(workspace, openalex)  # P001 researched; P002 (the sinkholes) waits
    add_ideas(workspace, WAITING_IDEAS[:2])
    pick_up(workspace, ["Can data centers cool off with fracking wastewater?", "Could AI training follow the wind?"])
    assert workspace.run("research", "park", "P003", "No study has measured it.").exit_code == 0

    plan = workspace.run("trends", "plan").json()

    assert plan["candidates"] == [
        {"code": "P002", "question": "Why are sinkholes opening around the Dead Sea?",
         "ideas": ["Saw a video of sinkholes opening near the Dead Sea.\nWhat's going on there?"], "niche": None},
        {"code": "P004", "question": "Could AI training follow the wind?",
         "ideas": ["Could AI training be scheduled for when the wind blows?"], "niche": None},
    ]


def test_trends_plan_says_so_when_no_production_waits_for_research(workspace):
    plan = workspace.run("trends", "plan").json()

    assert plan["candidates"] == []
    assert plan["line"] == "No Production is waiting for research, so there is nothing to compare. Nothing to write."


def test_trends_write_records_each_niche_and_the_pick_in_the_registry(workspace):
    five_waiting(workspace)

    result = write(workspace, comparison())

    assert result.exit_code == 0, result.err
    assert {p["code"]: p["niche"] for p in workspace.run("status").json()} == {
        "P001": "Rivers and land", "P002": "Rivers and land", "P003": "AI and energy", "P004": "AI and energy",
        "P005": "Mind and chemistry"}
    plan = workspace.run("trends", "plan").json()
    assert plan["niches"] == [
        {"name": "Rivers and land", "productions": ["P001", "P002"]},
        {"name": "AI and energy", "productions": ["P003", "P004"]},
        {"name": "Mind and chemistry", "productions": ["P005"]},
    ]
    last = plan["last_check"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T.*", last.pop("at"))
    assert last == {"bests": {"Rivers and land": "P002", "AI and energy": "P003", "Mind and chemistry": "P005"},
                    "next": "P003", "reason": "AI's thirst for power and water leads the news this month [T1]."}
    assert [c["niche"] for c in plan["candidates"]] == [
        "Rivers and land", "Rivers and land", "AI and energy", "AI and energy", "Mind and chemistry"]


def test_trends_write_writes_the_report_niche_by_niche_then_the_pick_and_its_trend_sources(workspace):
    five_waiting(workspace)
    assert write(workspace, comparison()).exit_code == 0

    report = sections((workspace.content / "trend-report.md").read_text(encoding="utf-8"))

    assert list(report) == ["Niche: Rivers and land", "Niche: AI and energy", "Niche: Mind and chemistry", "Next: P003",
                            "Trend sources"]
    assert report["Niche: AI and energy"] == """\
| Production | Question | Attention | Peg | Hook | Evidence | Risk | Total |
|---|---|---|---|---|---|---|---|
| **P003** | Can data centers cool off with fracking wastewater? | 5 | 5 | 4 | 3 | 4 | 21 |
| P004 | Could AI training follow the wind? | 4 | 3 | 3 | 3 | 5 | 18 |

Best of this niche: **P003**, compared only with the Productions above.

Why each score:

- **P003** attention 5: Seen in what audiences watch now [T1].
- **P003** peg 5: Seen in what audiences watch now [T2].
- **P003** hook 4: Seen in what audiences watch now [T3].
- **P003** evidence 3: Seen in what audiences watch now [T1].
- **P003** risk 4: Seen in what audiences watch now [T2].
- **P004** attention 4: Seen in what audiences watch now [T1].
- **P004** peg 3: Seen in what audiences watch now [T2].
- **P004** hook 3: Seen in what audiences watch now [T3].
- **P004** evidence 3: Seen in what audiences watch now [T1].
- **P004** risk 5: Seen in what audiences watch now [T2]."""
    assert report["Next: P003"] == """\
**P003** (best of AI and energy): Can data centers cool off with fracking wastewater?

Why: AI's thirst for power and water leads the news this month [T1].

You choose: `/research` with no code takes P003 first; `/research P###` researches another."""
    assert report["Trend sources"] == """\
_What audiences watch now, as the scores cite it. A trend source is never evidence for a claim: research finds the \
Sources for those._

- **T1** · [Data centers and water use](https://example.org/dc). Example News, 2026-12-10.
- **T2** · [What Shorts viewers watched in 2026](https://example.org/shorts). Example Trends, 2026-12-01.
- **T3** · [Sinkholes go viral again](https://example.org/sinkholes). Example Daily, 2026-11-28."""


def test_trends_write_puts_a_trend_check_section_in_the_picks_doc_linking_to_the_report(workspace, monkeypatch):
    monkeypatch.setattr("media_pipeline.trends.now", lambda: "2026-12-18T08:00:00-06:00")
    five_waiting(workspace)

    result = write(workspace, comparison()).json()

    assert (result["next"], result["report"], result["doc"]) == (
        "P003", str(workspace.content / "trend-report.md"), workspace.run("status", "P003").json()["doc"])
    doc = sections(doc_of(workspace, "P003"))
    assert list(doc) == ["Ideas", "Trend check", "Research Brief", "Timed Script"]
    assert doc["Trend check"] == (
        "Picked to research next by the Trend check of 2026-12-18, the best of its niche, AI and energy. Its scores, "
        "why it was picked and the trend sources are in [the trend report](../../trend-report.md), the one copy.")
    for code in ("P001", "P002", "P004", "P005"):
        assert "Trend check" not in sections(doc_of(workspace, code))


def test_writing_again_replaces_the_report_and_moves_the_trend_check_section_to_the_new_pick(workspace):
    five_waiting(workspace)
    assert write(workspace, comparison()).exit_code == 0
    p003_before = doc_of(workspace, "P003")
    again = comparison()
    again["next"] = {"production": "P002", "reason": "Sinkholes are going viral again [T3]."}

    assert write(workspace, again).exit_code == 0

    assert "Trend check" in sections(doc_of(workspace, "P002"))
    assert doc_of(workspace, "P003") == p003_before.replace(
        "## Trend check\n\n" + sections(p003_before)["Trend check"] + "\n\n", "")
    report = sections((workspace.content / "trend-report.md").read_text(encoding="utf-8"))
    assert "Next: P002" in report and "Next: P003" not in report
    assert workspace.run("trends", "plan").json()["last_check"]["next"] == "P002"


def leave_out_p004(value):
    value["niches"][1]["productions"].remove("P004")
    del value["scores"]["P004"]


def best_from_another_niche(value):
    value["niches"][1]["best"] = "P002"


def next_not_a_best(value):
    value["next"]["production"] = "P004"


def score_of_six(value):
    value["scores"]["P001"]["attention"]["score"] = 6


def two_trend_sources(value):
    del value["trend_sources"][2]


@pytest.mark.parametrize(("break_it", "problem"), [
    (leave_out_p004, "P004 is in no niche"),
    (best_from_another_niche, "AI and energy: best P002 is not one of its Productions"),
    (next_not_a_best, "next: P004 is not the best of a niche"),
    (score_of_six, "P001 attention: score must be a whole number from 1 to 5; found 6"),
    (two_trend_sources, "trend_sources: 2 given; at least 3 are needed"),
], ids=["left-out", "best-elsewhere", "next-not-best", "score-6", "two-sources"])
def test_a_broken_comparison_is_refused_and_nothing_is_written(workspace, break_it, problem):
    five_waiting(workspace)
    registry_before = (workspace.content / "registry.json").read_bytes()
    docs_before = {code: doc_of(workspace, code) for code in ("P001", "P002", "P003", "P004", "P005")}
    value = comparison()
    break_it(value)

    result = write(workspace, value)

    assert result.exit_code == 1
    assert problem in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert (workspace.content / "registry.json").read_bytes() == registry_before
    assert not (workspace.content / "trend-report.md").exists()
    assert {code: doc_of(workspace, code) for code in docs_before} == docs_before


def test_a_refusal_lists_every_problem_at_once(workspace):
    five_waiting(workspace)
    value = comparison()
    score_of_six(value)
    next_not_a_best(value)
    value["scores"]["P002"]["hook"]["why"] = "Everyone is talking about it."

    result = write(workspace, value)

    assert result.exit_code == 1
    assert "P001 attention: score must be a whole number from 1 to 5; found 6" in result.err
    assert "next: P004 is not the best of a niche; pick one of P002, P003, P005" in result.err
    assert "P002 hook: why must cite the trend sources it rests on, such as [T1]" in result.err


def test_trends_write_refuses_when_no_production_waits_for_research(workspace):
    result = write(workspace, comparison())

    assert result.exit_code == 1
    assert "No Production is waiting for research" in result.err and "Nothing written." in result.err
    assert not (workspace.content / "trend-report.md").exists()
