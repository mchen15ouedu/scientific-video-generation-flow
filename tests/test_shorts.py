"""The render stage, Shorts: `render shorts P###` lays out each of the Production's 3 Shorts
natively in 9:16 from its Segments (ADR 0002): its recorded Hook first, then the Segments'
Narration under their Shots, with burned-in captions timed to the Narration's words.

Remotion and ffmpeg are faked at their doors (tests/fake_render.py, tests/fake_narration.py).
"""

import json
from pathlib import Path

import pytest
from fake_narration import Speech, wav_seconds
from master_samples import REPO_BRAND, brand_file, drop_music, narrated_p001, narration_record, volume_at
from narration_samples import approved_p001, drop, read_everything, timed_lines
from samples import doc_of, sections

from media_pipeline.errors import PipelineError

SHORTS = {"short1": ["seg1", "seg2"], "short2": ["seg4"], "short3": ["seg5"]}


@pytest.fixture
def narrated(workspace, openalex, narration_tools, render_tools):
    narration = narrated_p001(workspace, openalex, narration_tools)
    drop_music(workspace)
    return narration


def rendered(render_tools) -> dict[str, dict]:
    """The renders of the last run, by Short ID (the name of the video each one wrote)."""
    return {Path(render["out"]).stem: render for render in render_tools.renders}


def part(narration: dict, part_id: str) -> dict:
    return next(p for p in narration["segments"] + narration["hooks"] if p["id"] == part_id)


def shorts_folder(workspace, code: str = "P001") -> Path:
    return workspace.media / "productions" / code / "shorts"


def timed_script(workspace, code: str = "P001") -> dict:
    return json.loads((workspace.content / "productions" / code / "timed-script.json").read_text(encoding="utf-8"))


def test_each_short_is_rendered_natively_in_9_16_and_opens_with_its_hook_before_its_segments(
    workspace, narrated, render_tools
):
    out = workspace.run("render", "shorts", "P001").json()

    renders = rendered(render_tools)
    assert sorted(renders) == ["short1", "short2", "short3"]
    for short_id, segments in SHORTS.items():
        render = renders[short_id]
        assert render["composition"] == "Short"
        played = render["timeline"]["narration"]
        files = [f"narration/{short_id}.hook.wav", *(f"narration/{s}.wav" for s in segments)]
        assert [p["file"] for p in played] == files
        t = 0.0
        for playing, part_id in zip(played, [f"{short_id}.hook", *segments]):
            assert playing["start"] == pytest.approx(t)  # the Hook at once, then each Segment as the last ends
            t += part(narrated, part_id)["seconds"]
        assert render["timeline"]["seconds"] == pytest.approx(t + 1.0)  # a second for the music to fade out
        assert {p["file"] for p in played} <= set(render["public"])
    files = {short["id"]: short["file"] for short in out["shorts"]}
    assert files["short2"].endswith(str(Path("P001") / "shorts" / "short2.mp4")) and Path(files["short2"]).is_file()
    assert not (workspace.media / "productions" / "P001" / "master").exists()  # no Master to crop from: none needed


def test_the_hook_plays_over_a_title_card_asking_the_shorts_question(workspace, narrated, render_tools):
    workspace.run("render", "shorts", "P001").json()

    opening = {short_id: render["timeline"]["visuals"][0] for short_id, render in rendered(render_tools).items()}
    assert opening["short1"]["title"] == "Why do rivers meander?"  # Short 1 asks the Production's own Question
    assert opening["short2"]["title"] == "How much do plants slow a river down?"  # Shorts 2-3, their small question
    assert opening["short3"]["title"] == "How does a river cut off its own loop?"
    assert opening["short2"]["start"] == 0.0
    assert opening["short2"]["end"] == pytest.approx(part(narrated, "short2.hook")["seconds"])
    assert opening["short2"]["asset"] is None


def test_shots_without_a_9_16_layout_fall_back_to_9_16_title_cards_with_their_segments_titles(
    workspace, narrated, render_tools
):
    workspace.run("render", "shorts", "P001").json()

    renders = rendered(render_tools)
    short1 = renders["short1"]["timeline"]
    assert [(v["title"], v["shots"], v["asset"]) for v in short1["visuals"][1:]] == [
        ("Why do rivers bend?", ["seg1.shot1"], None),
        ("The short answer", ["seg2.shot1"], None),
    ]
    seg2 = short1["narration"][2]
    assert (short1["visuals"][2]["start"], short1["visuals"][2]["end"]) == (seg2["start"], short1["seconds"])
    short3 = renders["short3"]["timeline"]
    # seg5's two Shots (an AI clip, then stock) have no 9:16 layout yet: one card holds through both
    assert [(v["title"], v["shots"]) for v in short3["visuals"][1:]] == [
        ("Loops that cut themselves off", ["seg5.shot1", "seg5.shot2"])
    ]
    assert short1["title_card"]["style"] == "Plain" and short1["title_card"]["portrait"]["title_box"]["w"] == 0.78


def test_a_shot_with_a_9_16_layout_shows_it_from_its_first_line_and_the_others_still_fall_back(
    workspace, narrated, render_tools, monkeypatch
):
    graphic = workspace.root / "graphics" / "seg5-loop-9x16.png"  # what ticket 11's lookup would hand over
    graphic.parent.mkdir()
    graphic.write_bytes(b"a 1080x1920 png")
    monkeypatch.setattr("media_pipeline.shorts.vertical_asset",
                        lambda paths, code, shot: graphic if shot["id"] == "seg5.shot1" else None)

    workspace.run("render", "shorts", "P001").json()

    render = rendered(render_tools)["short3"]
    timeline = render["timeline"]
    visuals = timeline["visuals"]
    assert [(v["shots"], v["asset"]) for v in visuals[1:]] == [
        (["seg5.shot1"], "shots/seg5.shot1.png"),
        (["seg5.shot2"], None),  # still a title card
    ]
    seg5 = timeline["narration"][1]
    line5 = next(line for line in part(narrated, "seg5")["lines"] if line["id"] == "seg5.l5")
    assert visuals[1]["start"] == seg5["start"]
    assert visuals[1]["end"] == pytest.approx(seg5["start"] + line5["start"])  # the stock Shot covers lines 5-7
    assert visuals[2]["start"] == visuals[1]["end"] and visuals[2]["end"] == timeline["seconds"]
    assert "shots/seg5.shot1.png" in render["public"]


# Records: registry first, then shorts.json, then the doc's ## Shorts section.


def shorts_record(workspace, code: str = "P001") -> dict:
    return json.loads((workspace.content / "productions" / code / "shorts.json").read_text(encoding="utf-8"))


def shorts_section(workspace, code: str = "P001") -> str:
    return sections(doc_of(workspace, code))["Shorts"]


def test_the_shorts_are_recorded_with_their_files_lengths_hooks_and_shots(workspace, narrated, render_tools):
    out = workspace.run("render", "shorts", "P001").json()

    record = shorts_record(workspace)
    assert (record["width"], record["height"], record["fps"]) == (1080, 1920, 30)
    assert record["style"] == "Plain" and record["music"]["name"] == "P001-calm-river.mp3"
    assert record["peak_memory_gb"] == pytest.approx(2.5)
    assert [short["id"] for short in record["shorts"]] == ["short1", "short2", "short3"]
    short2 = record["shorts"][1]
    assert short2["file"] == out["shorts"][1]["file"] and Path(short2["file"]).read_bytes() == b"fake mp4"
    assert short2["seconds"] == pytest.approx(out["shorts"][1]["seconds"]) and 30 <= short2["seconds"] <= 60
    assert (short2["segments"], short2["question"]) == (["seg4"], "How much do plants slow a river down?")
    assert short2["hook"] == {"id": "short2.hook", "text": "Plants can slow a wandering river about tenfold."}
    assert short2["shots"] == [{"id": "seg4.shot1", "kind": "stock", "layout": "title card"}]
    assert short2["cuts"] == [] and short2["flags"] == []
    status = workspace.run("status", "P001").json()["shorts"]
    assert status["seconds"] == [short["seconds"] for short in record["shorts"]] and status["cuts"] == 0
    section = shorts_section(workspace)
    assert short2["file"] in section and "How much do plants slow a river down?" in section and "1080x1920" in section
    headings = [line for line in doc_of(workspace, "P001").splitlines() if line.startswith("## ")]
    assert headings[-1] == "## Shorts"


def test_the_shorts_section_goes_after_the_master_section(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()
    workspace.run("render", "shorts", "P001").json()
    workspace.run("render", "master", "P001").json()

    headings = [line for line in doc_of(workspace, "P001").splitlines() if line.startswith("## ")]
    assert headings[-3:] == ["## Narration", "## Master", "## Shorts"]


def test_a_failed_render_keeps_the_previous_shorts_and_records_nothing(workspace, narrated, render_tools):
    workspace.run("render", "shorts", "P001").json()
    before = shorts_record(workspace)
    render_tools.fail_with = PipelineError("Remotion failed: out of memory")

    result = workspace.run("render", "shorts", "P001")

    assert result.exit_code == 1 and "out of memory" in result.err
    assert (shorts_folder(workspace) / "short1.mp4").read_bytes() == b"fake mp4"
    assert not shorts_folder(workspace).with_name("shorts.new").exists()
    assert shorts_record(workspace) == before


# Length: a Short runs 30 to 60 s; past 60, whole sentences are proposed for cutting.


@pytest.fixture
def slow_narrated(workspace, openalex, narration_tools, render_tools):
    """The creator read slowly: Shorts 2 and 3 run past 60 s."""
    narration = narrated_p001(workspace, openalex, narration_tools, Speech(word=0.5, gap=0.1))
    drop_music(workspace)
    return narration


def test_shorts_plan_says_how_long_each_short_runs_and_which_whole_sentences_may_be_cut_past_60_s(
    workspace, slow_narrated
):
    plan = workspace.run("render", "shorts-plan", "P001").json()

    shorts = {short["id"]: short for short in plan["shorts"]}
    assert plan["limits"] == [30, 60] and shorts["short2"]["segments"] == ["seg4"]
    assert shorts["short2"]["question"] == "How much do plants slow a river down?"
    hook, seg4 = part(slow_narrated, "short2.hook"), part(slow_narrated, "seg4")
    assert shorts["short2"]["seconds"] == pytest.approx(hook["seconds"] + seg4["seconds"] + 1.0)
    assert shorts["short2"]["seconds"] > 60 and shorts["short2"]["over_by"] == pytest.approx(
        shorts["short2"]["seconds"] - 60
    )
    candidates = {c["line"]: c for c in shorts["short2"]["cut_candidates"]}
    assert sorted(candidates) == [f"seg4.l{n}" for n in range(2, 8)]  # never the Hook or the Segment's first sentence
    line = next(line for line in seg4["lines"] if line["id"] == "seg4.l2")
    assert candidates["seg4.l2"]["seconds"] == pytest.approx(line["end"] - line["start"], abs=0.001)
    assert candidates["seg4.l2"]["text"].startswith("Rivers with plants on their banks")
    assert shorts["short1"]["over_by"] == 0.0 and shorts["short1"]["cut_candidates"] == []


def enough_cuts(workspace) -> list[str]:
    """What Claude might propose: for each Short past 60 s, its longest candidates until it fits."""
    cuts = []
    for short in workspace.run("render", "shorts-plan", "P001").json()["shorts"]:
        saved = 0.0
        for candidate in sorted(short["cut_candidates"], key=lambda c: -c["seconds"]):
            if saved >= short["over_by"]:
                break
            cuts.append(candidate["line"])
            saved += candidate["seconds"]
    return cuts


def cut_args(cuts: list[str]) -> list[str]:
    return [arg for line in cuts for arg in ("--cut", line)]


def test_a_short_over_60_s_is_not_rendered_until_sentences_are_proposed_for_cutting(
    workspace, slow_narrated, render_tools
):
    result = workspace.run("render", "shorts", "P001")

    assert result.exit_code == 1
    assert "Short 2" in result.err and "1:00" in result.err and "shorts-plan" in result.err
    assert render_tools.renders == [] and not (workspace.media / "productions" / "P001" / "shorts").exists()


def test_proposed_cuts_take_whole_sentences_out_of_their_short_and_bring_it_within_60_s(
    workspace, slow_narrated, render_tools
):
    cuts = enough_cuts(workspace)
    assert any(c.startswith("seg4.") for c in cuts) and any(c.startswith("seg5.") for c in cuts)

    out = workspace.run("render", "shorts", "P001", *cut_args(cuts)).json()

    assert all(short["seconds"] <= 60 for short in out["shorts"])
    timeline = rendered(render_tools)["short2"]["timeline"]
    seg4 = part(slow_narrated, "seg4")
    cut = [line for line in seg4["lines"] if line["id"] in cuts]
    cut_seconds = sum(line["end"] - line["start"] for line in cut)
    assert timeline["narration"][1]["seconds"] == pytest.approx(seg4["seconds"] - cut_seconds, abs=0.002)
    assert wav_seconds(shorts_folder(workspace) / "short2" / "public" / "narration" / "seg4.wav") == pytest.approx(
        timeline["narration"][1]["seconds"], abs=0.002
    )
    script = timed_script(workspace)
    kept = [line["text"] for line in next(s for s in script["segments"] if s["id"] == "seg4")["lines"]
            if line["id"] not in cuts]
    hook = script["shorts"][1]["hook"]["text"]
    assert [w["text"] for w in caption_words(timeline)] == " ".join([hook, *kept]).split()
    kept_lines = [line for line in seg4["lines"] if line["id"] not in cuts]
    last = kept_lines[-1]  # the last sentence kept starts sooner by the length of the cuts before it
    shift = sum(line["end"] - line["start"] for line in cut if line["start"] < last["start"])
    assert shift > 0
    last_words = caption_words(timeline)[-len(last["words"]):]
    assert last_words[0]["start"] == pytest.approx(timeline["narration"][1]["start"] + last["words"][0]["start"]
                                                   - shift, abs=0.002)
    assert volume_at(timeline["music"], last_words[0]["start"]) == pytest.approx(-18.0)


@pytest.mark.parametrize(
    ("cut", "reason"),
    [("seg1.l2", "the Question"), ("seg2.l3", "the short answer"), ("seg4.l1", "first sentence"),
     ("short2.hook", "Hook"), ("seg3.l2", "in no Short"), ("seg4.l99", "not a line")],
)
def test_a_sentence_that_may_not_be_cut_from_a_short_is_refused(workspace, slow_narrated, render_tools, cut, reason):
    result = workspace.run("render", "shorts", "P001", *cut_args([*enough_cuts(workspace), cut]))

    assert result.exit_code == 1 and cut in result.err and reason in result.err
    assert render_tools.renders == []


def test_too_few_cuts_or_a_cut_a_short_does_not_need_are_refused(workspace, slow_narrated, render_tools):
    plan = {short["id"]: short for short in workspace.run("render", "shorts-plan", "P001").json()["shorts"]}
    cuts = enough_cuts(workspace)
    spare = next(c["line"] for c in plan["short2"]["cut_candidates"] if c["line"] not in cuts)
    short2_cuts = [c for c in cuts if c.startswith("seg4.")]

    too_few = workspace.run("render", "shorts", "P001", *cut_args([c for c in cuts if c != short2_cuts[-1]]))
    too_many = workspace.run("render", "shorts", "P001", *cut_args([*cuts, spare]))

    assert too_few.exit_code == 1 and "Short 2" in too_few.err and "still" in too_few.err
    assert too_many.exit_code == 1 and f"without cutting {spare}" in too_many.err
    assert render_tools.renders == []


def test_every_cut_is_flagged_for_release_approval_in_the_record_and_the_doc(workspace, slow_narrated, render_tools):
    cuts = enough_cuts(workspace)

    workspace.run("render", "shorts", "P001", *cut_args(cuts)).json()

    record = {short["id"]: short for short in shorts_record(workspace)["shorts"]}
    assert [cut["line"] for cut in record["short2"]["cuts"]] == [c for c in cuts if c.startswith("seg4.")]
    assert [cut["line"] for cut in record["short3"]["cuts"]] == [c for c in cuts if c.startswith("seg5.")]
    assert all(cut["flag"] == "Release Approval" and cut["text"] and cut["seconds"] > 0
               for short in record.values() for cut in short["cuts"])
    section = shorts_section(workspace)
    assert "Release Approval" in section
    for cut in record["short2"]["cuts"] + record["short3"]["cuts"]:
        assert cut["text"] in section
    status = workspace.run("status", "P001").json()["shorts"]
    assert status["cuts"] == len(cuts) and status["flagged"] == len(cuts)


def test_a_short_past_60_s_with_nothing_it_may_cut_is_rendered_and_flagged_for_release_approval(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools, Speech(word=0.65, gap=0.1))  # Short 1 is the Question and
    drop_music(workspace)  # its short answer, which are never cut

    out = workspace.run("render", "shorts", "P001", *cut_args(enough_cuts(workspace))).json()

    short1 = shorts_record(workspace)["shorts"][0]
    assert short1["seconds"] > 60 and out["shorts"][0]["seconds"] == short1["seconds"]
    assert short1["cuts"] == [] and len(short1["flags"]) == 1
    assert "past 1:00" in short1["flags"][0] and "Release Approval" in short1["flags"][0]
    assert short1["flags"][0] in shorts_section(workspace)


def test_a_short_under_30_s_is_rendered_and_flagged_for_release_approval(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools, Speech(word=0.12, gap=0.04))  # the creator read fast
    drop_music(workspace)

    workspace.run("render", "shorts", "P001").json()

    record = shorts_record(workspace)["shorts"]
    short1 = record[0]
    assert short1["seconds"] < 30 and len(short1["flags"]) == 1
    assert "under 0:30" in short1["flags"][0] and "Release Approval" in short1["flags"][0]
    assert short1["flags"][0] in shorts_section(workspace)
    assert workspace.run("status", "P001").json()["shorts"]["flagged"] == sum(len(s["flags"]) for s in record)


def test_a_short_within_60_s_is_never_cut(workspace, narrated, render_tools):
    result = workspace.run("render", "shorts", "P001", "--cut", "seg4.l2")

    assert result.exit_code == 1 and "nothing needs cutting" in result.err
    assert render_tools.renders == []


# Ready to render: the Narration made, every line and Hook in it, music chosen.


def test_shorts_are_not_rendered_until_every_hook_is_recorded(workspace, openalex, narration_tools, render_tools):
    approved_p001(workspace, openalex)
    drop(workspace, narration_tools, "P001-narration.m4a", read_everything(workspace, skip=("short3.hook",)))
    assert workspace.run("narration", "process", "P001").exit_code == 0
    drop_music(workspace)

    for command in ("shorts-plan", "shorts"):
        result = workspace.run("render", command, "P001")
        assert result.exit_code == 1 and "short3.hook" in result.err and "Narration Drop" in result.err
    assert render_tools.renders == []


def test_shorts_are_not_rendered_without_narration(workspace, openalex, render_tools):
    approved_p001(workspace, openalex)
    drop_music(workspace)

    result = workspace.run("render", "shorts", "P001")

    assert result.exit_code == 1 and "no Narration yet" in result.err
    assert render_tools.renders == []


# Music: the Production's track under each Short, dipping while the creator speaks.


def test_the_productions_music_plays_under_each_short_levelled_to_its_length(workspace, narrated, render_tools):
    workspace.run("render", "shorts", "P001").json()

    renders = rendered(render_tools)
    assert sorted(level["seconds"] for level in render_tools.levelled) == pytest.approx(
        sorted(render["timeline"]["seconds"] for render in renders.values())
    )
    assert {level["source"] for level in render_tools.levelled} == {"P001-calm-river.mp3"}
    for render in renders.values():
        assert render["timeline"]["music"]["file"] == "music.wav" and "music.wav" in render["public"]


def test_the_music_sits_18_db_down_on_every_word_of_a_short_and_fades_out_at_its_end(
    workspace, narrated, render_tools
):
    workspace.run("render", "shorts", "P001").json()

    timeline = rendered(render_tools)["short1"]["timeline"]
    music = timeline["music"]
    spoken = spoken_words(narrated, timeline)
    for start, end in zip(spoken[::2], spoken[1::2]):
        for t in (start, (start + end) / 2, end):
            if t < 1.0:  # the Hook starts at once, while the music fades in from silence
                assert volume_at(music, t) <= -18.0, t
            else:
                assert volume_at(music, t) == pytest.approx(-18.0), t
    assert volume_at(music, 0.0) <= music["silent_db"]
    assert volume_at(music, timeline["seconds"]) <= music["silent_db"]


def test_without_music_the_shorts_are_refused_and_nothing_is_written(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools)

    result = workspace.run("render", "shorts", "P001")

    assert result.exit_code == 1 and "Music Drop" in result.err
    assert render_tools.renders == [] and not (workspace.media / "productions" / "P001" / "shorts").exists()


# Captions: burned in, word by word, timed to the Narration's word timings.


def caption_words(timeline: dict) -> list[dict]:
    return [word for page in timeline["captions"] for line in page["lines"] for word in line]


def spoken_words(narration: dict, timeline: dict) -> list[float]:
    """When each word the Narration holds is spoken in the Short (start, end, start, ...): its time
    in its clean file, plus where that file starts playing."""
    return [playing["start"] + word[edge]
            for playing in timeline["narration"]
            for line in part(narration, playing["id"])["lines"] for word in line["words"] for edge in ("start", "end")]


def test_captions_show_every_word_as_written_at_the_moment_the_creator_says_it(workspace, narrated, render_tools):
    workspace.run("render", "shorts", "P001").json()

    timeline = rendered(render_tools)["short2"]["timeline"]
    words = caption_words(timeline)
    script = timed_script(workspace)
    seg4 = next(s for s in script["segments"] if s["id"] == "seg4")
    written = [script["shorts"][1]["hook"]["text"], *(line["text"] for line in seg4["lines"])]
    assert [w["text"] for w in words] == " ".join(written).split()
    assert [w[edge] for w in words for edge in ("start", "end")] == pytest.approx(
        spoken_words(narrated, timeline), abs=0.002
    )


def test_a_word_whisper_wrote_its_own_way_or_never_heard_is_still_captioned_as_written(
    workspace, openalex, narration_tools, render_tools
):
    approved_p001(workspace, openalex)
    speech = Speech()
    for line in timed_lines(workspace):  # the creator skips "a", and Whisper writes "tenfold" as "10-fold."
        speech.say("Plants can slow wandering river about 10-fold." if line["id"] == "short2.hook" else line["text"])
    drop(workspace, narration_tools, "P001-narration.m4a", speech)
    assert workspace.run("narration", "process", "P001").exit_code == 0
    drop_music(workspace)

    workspace.run("render", "shorts", "P001").json()

    hook = caption_words(rendered(render_tools)["short2"]["timeline"])[:8]
    heard = part(narration_record(workspace), "short2.hook")["lines"][0]["words"]
    assert [w["text"] for w in hook] == ["Plants", "can", "slow", "a", "wandering", "river", "about", "tenfold."]
    assert (hook[7]["start"], hook[7]["end"]) == (heard[6]["start"], heard[6]["end"])  # when "10-fold." was heard
    assert heard[2]["end"] <= hook[3]["start"] < hook[3]["end"] <= heard[3]["start"]  # "a", between its neighbours


def test_captions_come_a_few_words_at_a_time_and_never_run_two_sentences_together(
    workspace, narrated, render_tools
):
    workspace.run("render", "shorts", "P001").json()

    timeline = rendered(render_tools)["short2"]["timeline"]
    style, pages = timeline["caption_style"], timeline["captions"]
    # The plain style's caption box is 0.70 of 1080 px wide and its words 0.042 of 1920 px tall:
    # about 14 characters a line, 2 lines a page.
    assert 12 <= style["chars_per_line"] <= 16 and style["max_lines"] == 2
    for page in pages:
        assert 1 <= len(page["lines"]) <= 2
        for line in page["lines"]:
            assert len(" ".join(w["text"] for w in line)) <= style["chars_per_line"] or len(line) == 1
        words = [word for line in page["lines"] for word in line]
        assert not any(word["text"].endswith((".", "?", "!")) for word in words[:-1])
    assert len(pages) > 2 * len(timeline["narration"][1:]) + 8  # many more pages than sentences


def test_a_caption_page_shows_from_its_first_word_and_stays_through_short_pauses_only(
    workspace, narrated, render_tools
):
    workspace.run("render", "shorts", "P001").json()

    pages = rendered(render_tools)["short1"]["timeline"]["captions"]
    for page, following in zip(pages, pages[1:]):
        first, last = page["lines"][0][0], page["lines"][-1][-1]
        assert page["start"] == first["start"]
        assert last["end"] <= page["end"] <= following["start"]
        if following["start"] - last["end"] <= 0.5:  # the next words come soon: no flicker in between
            assert page["end"] == following["start"]
        else:  # a longer silence, as between sentences: the page goes half a second after its last word
            assert page["end"] == pytest.approx(last["end"] + 0.5)


def test_captions_are_in_the_plain_style_until_the_creator_chooses_one_then_in_its_caption_style(
    workspace, narrated, render_tools, monkeypatch
):
    workspace.run("render", "shorts", "P001").json()
    plain = rendered(render_tools)["short1"]["timeline"]["caption_style"]
    monkeypatch.setenv("MEDIA_PIPELINE_BRAND", str(brand_file(workspace, "deep-water")))
    workspace.run("render", "shorts", "P001").json()
    chosen = rendered(render_tools)["short1"]["timeline"]["caption_style"]

    assert (plain["font"]["family"], plain["text_colour"]) == ("Inter", "#FFFFFF")
    assert plain["active_word_colour"] == "#FFD60A"
    assert (plain["box_colour"], plain["box_opacity"]) == ("#111111", 0.7)
    assert chosen["font"]["family"] == "Atkinson Hyperlegible" and chosen["font"]["weight"] == 700
    assert (chosen["text_colour"], chosen["active_word_colour"]) == ("#F4F8FB", "#FFB703")  # the spoken word in amber
    assert (chosen["box_colour"], chosen["box_opacity"], chosen["center_y"]) == ("#08213A", 0.78, 0.66)


def test_captions_placed_where_the_platforms_draw_their_buttons_are_refused(
    workspace, narrated, render_tools, monkeypatch
):
    brand = json.loads(REPO_BRAND.read_text(encoding="utf-8"))
    brand["fallback_style"]["captions"]["center_y"] = 0.84
    moved = workspace.root / "brand.json"
    moved.write_text(json.dumps(brand), encoding="utf-8")
    monkeypatch.setenv("MEDIA_PIPELINE_BRAND", str(moved))

    result = workspace.run("render", "shorts", "P001")

    assert result.exit_code == 1 and "Channel name, description and audio line" in result.err
    assert render_tools.renders == [] and not (workspace.media / "productions" / "P001" / "shorts").exists()
