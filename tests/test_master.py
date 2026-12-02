"""The render stage, Master: `render master P###` lays out the Master's timeline from the
Timed Script and the Narration, and hands it to Remotion with the music and the brand.

Remotion and ffmpeg are faked at their doors (tests/fake_render.py, tests/fake_narration.py).
"""

import os
from pathlib import Path

import pytest
from fake_narration import Speech, wav_seconds, write_silent_wav
from master_samples import (
    brand_file,
    drop_music,
    master_folder,
    master_record,
    master_section,
    music_drop,
    narrated_p001,
    volume_at,
)
from narration_samples import approved_p001, drop, read_everything
from samples import doc_of

from media_pipeline.errors import PipelineError

SEGMENTS = [f"seg{n}" for n in range(1, 8)]


@pytest.fixture
def narrated(workspace, openalex, narration_tools, render_tools):
    narration = narrated_p001(workspace, openalex, narration_tools)
    drop_music(workspace)
    return narration


def test_the_master_is_rendered_in_16_9_with_cuts_on_the_narrations_real_segment_timings(
    workspace, narrated, render_tools
):
    out = workspace.run("render", "master", "P001").json()

    render = render_tools.renders[-1]
    assert render["composition"] == "Master"
    timeline = render_tools.timeline
    assert [s["id"] for s in timeline["segments"]] == SEGMENTS
    cut = 0.0
    for segment, narration in zip(timeline["segments"], narrated["segments"]):
        assert segment["start"] == pytest.approx(cut)
        assert segment["narration"]["start"] == pytest.approx(segment["start"] + 1.0)  # a second of title card first
        cut = segment["narration"]["start"] + narration["seconds"]  # the next Segment starts as this Narration ends
    assert timeline["seconds"] == pytest.approx(cut + 3.0)  # the music fades out over 3 s at the end
    assert out["seconds"] == pytest.approx(timeline["seconds"])


def test_the_last_title_card_holds_while_the_music_fades_out(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    timeline = render_tools.timeline
    segments = timeline["segments"]
    for segment, following in zip(segments, segments[1:]):
        assert segment["end"] == pytest.approx(following["start"])
    assert segments[-1]["end"] == pytest.approx(timeline["seconds"])


# Ready to render: the Narration made, every line in it, music chosen.


def test_a_production_without_narration_is_refused(workspace, openalex, render_tools):
    approved_p001(workspace, openalex)
    drop_music(workspace)

    for command in ("plan", "master"):
        result = workspace.run("render", command, "P001")
        assert result.exit_code == 1 and "no Narration yet" in result.err
    assert render_tools.renders == []


def test_a_narration_with_lines_not_found_is_refused_until_they_are_recorded(
    workspace, openalex, narration_tools, render_tools
):
    approved_p001(workspace, openalex)
    speech = read_everything(workspace, skip=("seg4.l2",))
    drop(workspace, narration_tools, "P001-narration.m4a", speech)
    assert workspace.run("narration", "process", "P001").exit_code == 0
    drop_music(workspace)

    result = workspace.run("render", "master", "P001")

    assert result.exit_code == 1 and "seg4.l2" in result.err and "Narration Drop" in result.err
    assert render_tools.renders == []


# Music: the creator names or drops a track for each Production.


def test_without_music_the_master_is_refused_and_nothing_is_written(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools)

    result = workspace.run("render", "master", "P001")

    assert result.exit_code == 1
    assert "Music Drop" in result.err and "P001-" in result.err
    assert render_tools.renders == []
    assert not (workspace.media / "productions" / "P001" / "master").exists()


def test_the_newest_track_named_after_the_production_is_the_music(workspace, narrated, render_tools):
    older = drop_music(workspace, "P001-first-pick.mp3")
    newer = drop_music(workspace, "P001-second-pick.wav")
    drop_music(workspace, "P002-other-production.mp3")
    os.utime(older, (2_000_000_000, 2_000_000_000))
    os.utime(newer, (2_000_000_100, 2_000_000_100))

    out = workspace.run("render", "master", "P001").json()

    assert render_tools.levelled[-1]["source"] == "P001-second-pick.wav"
    assert out["music"] == "P001-second-pick.wav"


def test_a_track_the_creator_names_is_copied_into_the_music_drop_and_used(workspace, narrated, render_tools):
    named = workspace.root / "Downloads" / "Quiet Stream.mp3"
    write_silent_wav(named, 3.0)

    added = workspace.run("render", "music", "P001", str(named)).json()
    out = workspace.run("render", "master", "P001").json()

    assert added["music"] == "P001-Quiet Stream.mp3"
    assert (music_drop(workspace) / "P001-Quiet Stream.mp3").read_bytes() == named.read_bytes()
    assert out["music"] == "P001-Quiet Stream.mp3"


def test_the_music_is_levelled_to_the_masters_length(workspace, narrated, render_tools):
    out = workspace.run("render", "master", "P001").json()

    assert render_tools.levelled[-1]["seconds"] == pytest.approx(out["seconds"])
    assert "music.wav" in render_tools.renders[-1]["public"]
    assert render_tools.timeline["music"]["file"] == "music.wav"


def test_the_music_sits_18_db_down_on_every_word_the_creator_speaks(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    timeline = render_tools.timeline
    for segment, narration in zip(timeline["segments"], narrated["segments"]):
        voice = segment["narration"]["start"]
        for line in narration["lines"]:
            for word in line["words"]:
                for t in (word["start"], (word["start"] + word["end"]) / 2, word["end"]):
                    assert volume_at(timeline["music"], voice + t) == pytest.approx(-18.0), (line["id"], word)


def test_the_music_comes_up_to_9_db_down_between_segments(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    timeline = render_tools.timeline
    first, second = timeline["segments"][:2]
    last_word = first["narration"]["start"] + narrated["segments"][0]["lines"][-1]["words"][-1]["end"]
    next_word = second["narration"]["start"] + narrated["segments"][1]["lines"][0]["words"][0]["start"]
    between = [volume_at(timeline["music"], last_word + n * 0.05) for n in range(round((next_word - last_word) / 0.05))]
    assert max(between) == pytest.approx(-9.0)


def test_the_music_fades_in_from_silence_and_out_to_silence(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    music = render_tools.timeline["music"]
    seconds = render_tools.timeline["seconds"]
    assert volume_at(music, 0.0) <= music["silent_db"]
    assert music["silent_db"] < volume_at(music, 0.5) < -9.0  # fading in over the first second
    assert music["silent_db"] < volume_at(music, seconds - 1.5) < -9.0  # fading out over the last 3 s
    assert volume_at(music, seconds) <= music["silent_db"]


# Title cards: one per Segment, in the brand style.


def test_each_segment_gets_a_title_card_with_its_title_and_place_in_the_master(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    cards = [(s["title"], s["label"]) for s in render_tools.timeline["segments"]]
    assert cards[0] == ("Why do rivers bend?", "Part 1 of 7")
    assert cards[5] == ("What we don't know yet", "Part 6 of 7")


def test_before_a_brand_is_chosen_title_cards_use_the_plain_style(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()  # the repo's brand.json: nothing chosen yet

    card = render_tools.timeline["title_card"]
    assert (card["style"], card["background"], card["title_colour"]) == ("Plain", "#111111", "#FFFFFF")
    assert (card["rule"], card["texture"]) == ("none", "none")
    assert card["landscape"]["align"] == "center" and card["portrait"]["title_box"]["w"] == 0.78


def test_once_the_creator_chose_a_style_title_cards_use_it(workspace, narrated, render_tools, monkeypatch):
    monkeypatch.setenv("MEDIA_PIPELINE_BRAND", str(brand_file(workspace, "deep-water")))

    workspace.run("render", "master", "P001").json()

    card = render_tools.timeline["title_card"]
    assert (card["style"], card["background"], card["label_colour"]) == ("Deep Water", "#08213A", "#2EC4B6")
    assert (card["rule"], card["rule_colour"]) == ("waterline", "#2EC4B6")
    assert card["title_font"]["family"] == "Inter" and card["title_font"]["weight"] == 700


def test_a_chosen_style_the_brand_file_does_not_have_is_refused(workspace, narrated, render_tools, monkeypatch):
    monkeypatch.setenv("MEDIA_PIPELINE_BRAND", str(brand_file(workspace, "neon-glow")))

    result = workspace.run("render", "master", "P001")

    assert result.exit_code == 1 and "neon-glow" in result.err
    assert render_tools.renders == []


# Over 7 minutes: whole sentences are proposed for cutting, and every cut is flagged.


@pytest.fixture
def long_narrated(workspace, openalex, narration_tools, render_tools):
    """The creator read slowly: the Master runs past 7 minutes."""
    narration = narrated_p001(workspace, openalex, narration_tools, Speech(word=0.5, gap=0.1))
    drop_music(workspace)
    return narration


def enough_cuts(plan: dict) -> list[str]:
    """What Claude might propose: the longest candidates until the Master fits, as few as possible."""
    cuts, saved = [], 0.0
    for candidate in sorted(plan["cut_candidates"], key=lambda c: -c["seconds"]):
        if saved >= plan["over_by"]:
            break
        cuts.append(candidate["line"])
        saved += candidate["seconds"]
    return cuts


def cut_args(cuts: list[str]) -> list[str]:
    return [arg for line in cuts for arg in ("--cut", line)]


def test_a_master_over_7_minutes_is_not_rendered_until_sentences_are_proposed_for_cutting(
    workspace, long_narrated, render_tools
):
    result = workspace.run("render", "master", "P001")

    assert result.exit_code == 1
    assert "7:00" in result.err and "render plan" in result.err
    assert render_tools.renders == []


def test_plan_says_how_far_over_7_minutes_and_which_whole_sentences_may_be_cut(workspace, long_narrated):
    plan = workspace.run("render", "plan", "P001").json()

    assert plan["seconds"] > 420 and plan["over_by"] == pytest.approx(plan["seconds"] - 420)
    candidates = {c["line"]: c for c in plan["cut_candidates"]}
    narrated_lines = {line["id"]: line for part in long_narrated["segments"] for line in part["lines"]}
    assert not any(line.startswith(("seg1.", "seg2.")) for line in candidates)  # the Question and short answer stay
    assert not any(line.endswith(".l1") for line in candidates)  # every Segment keeps its first sentence
    assert "seg3.l2" in candidates and "seg7.l3" in candidates
    line = narrated_lines["seg3.l2"]
    assert candidates["seg3.l2"]["seconds"] == pytest.approx(line["end"] - line["start"], abs=0.001)
    assert candidates["seg3.l2"]["text"].startswith("The water on the outside of the curve")


def test_proposed_cuts_take_whole_sentences_out_of_the_master_and_bring_it_under_7_minutes(
    workspace, long_narrated, render_tools
):
    cuts = enough_cuts(workspace.run("render", "plan", "P001").json())
    seg3 = next(p for p in long_narrated["segments"] if p["id"] == "seg3")
    cut_from_seg3 = sum(line["end"] - line["start"] for line in seg3["lines"] if line["id"] in cuts)
    assert cut_from_seg3 > 0

    out = workspace.run("render", "master", "P001", *cut_args(cuts)).json()

    assert out["seconds"] <= 420
    timeline = render_tools.timeline
    kept = [line["id"] for segment in timeline["segments"] for line in segment["lines"]]
    assert not set(cuts) & set(kept)
    timeline_seg3 = next(s for s in timeline["segments"] if s["id"] == "seg3")
    assert timeline_seg3["narration"]["seconds"] == pytest.approx(seg3["seconds"] - cut_from_seg3, abs=0.002)
    assert wav_seconds(master_folder(workspace) / "public" / "narration" / "seg3.wav") == pytest.approx(
        seg3["seconds"] - cut_from_seg3, abs=0.002
    )


def test_after_a_cut_the_music_still_dips_under_every_word_left(workspace, long_narrated, render_tools):
    cuts = enough_cuts(workspace.run("render", "plan", "P001").json())

    workspace.run("render", "master", "P001", *cut_args(cuts)).json()

    timeline = render_tools.timeline
    words = {line["id"]: line["words"] for part in long_narrated["segments"] for line in part["lines"]}
    narrated_starts = {line["id"]: line["start"] for part in long_narrated["segments"] for line in part["lines"]}
    for segment in timeline["segments"]:
        for line in segment["lines"]:
            for word in words[line["id"]]:
                t = line["start"] + word["start"] - narrated_starts[line["id"]]
                assert volume_at(timeline["music"], t) == pytest.approx(-18.0), (line["id"], word)


@pytest.mark.parametrize(
    ("cut", "reason"),
    [("seg1.l2", "the Question"), ("seg2.l3", "the short answer"), ("seg4.l1", "first sentence"),
     ("seg4.l99", "not a line")],
)
def test_a_sentence_that_may_not_be_cut_is_refused(workspace, long_narrated, render_tools, cut, reason):
    cuts = enough_cuts(workspace.run("render", "plan", "P001").json())

    result = workspace.run("render", "master", "P001", *cut_args([*cuts, cut]))

    assert result.exit_code == 1 and cut in result.err and reason in result.err
    assert render_tools.renders == []


def test_too_few_cuts_are_refused_with_how_far_over_it_still_runs(workspace, long_narrated, render_tools):
    cuts = enough_cuts(workspace.run("render", "plan", "P001").json())

    result = workspace.run("render", "master", "P001", *cut_args(cuts[:-1]))

    assert result.exit_code == 1 and "still" in result.err and "over 7:00" in result.err
    assert render_tools.renders == []


def test_a_cut_the_master_does_not_need_is_refused(workspace, long_narrated, render_tools):
    plan = workspace.run("render", "plan", "P001").json()
    cuts = enough_cuts(plan)
    spare = next(c["line"] for c in plan["cut_candidates"] if c["line"] not in cuts)

    result = workspace.run("render", "master", "P001", *cut_args([*cuts, spare]))

    assert result.exit_code == 1 and f"without cutting {spare}" in result.err
    assert render_tools.renders == []


def test_a_master_within_7_minutes_is_never_cut(workspace, narrated, render_tools):
    result = workspace.run("render", "master", "P001", "--cut", "seg3.l2")

    assert result.exit_code == 1 and "nothing needs cutting" in result.err
    assert render_tools.renders == []


# Records: registry first, then master.json, then the doc's ## Master section.


def test_every_cut_is_flagged_for_release_approval_in_the_record_and_the_doc(
    workspace, long_narrated, render_tools
):
    cuts = enough_cuts(workspace.run("render", "plan", "P001").json())

    workspace.run("render", "master", "P001", *cut_args(cuts)).json()

    record = master_record(workspace)
    assert [cut["line"] for cut in record["cuts"]] == cuts
    assert all(cut["flag"] == "Release Approval" for cut in record["cuts"])
    assert record["cuts"][0]["text"] and record["cuts"][0]["seconds"] > 0
    section = master_section(workspace)
    assert "Release Approval" in section
    for cut in record["cuts"]:
        assert cut["text"] in section
    assert workspace.run("status", "P001").json()["master"]["cuts"] == len(cuts)


def test_the_master_is_recorded_with_its_file_length_chapters_music_and_style(workspace, narrated, render_tools):
    out = workspace.run("render", "master", "P001").json()

    record = master_record(workspace)
    assert record["file"] == out["file"] and (master_folder(workspace) / "master.mp4").is_file()
    assert (record["width"], record["height"], record["fps"]) == (1920, 1080, 30)
    assert record["seconds"] == pytest.approx(out["seconds"])
    assert [c["title"] for c in record["chapters"]][:2] == ["Why do rivers bend?", "The short answer"]
    assert record["chapters"][0]["start"] == 0.0
    assert record["music"]["name"] == "P001-calm-river.mp3" and len(record["music"]["sha256"]) == 64
    assert record["style"] == "Plain" and record["cuts"] == []
    assert record["peak_memory_gb"] == pytest.approx(2.5)
    status = workspace.run("status", "P001").json()["master"]
    assert status["seconds"] == pytest.approx(out["seconds"]) and status["music"]["name"] == "P001-calm-river.mp3"
    section = master_section(workspace)
    assert out["file"] in section and "0:00" in section and "Why do rivers bend?" in section


# The Master's length on the real Narration: 4 to 7 minutes, the short answer within 30 s.


def test_a_master_under_4_minutes_is_rendered_and_flagged_for_release_approval(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools, Speech(word=0.12, gap=0.04))  # the creator read fast
    drop_music(workspace)

    out = workspace.run("render", "master", "P001").json()

    record = master_record(workspace)
    assert out["seconds"] < 240 and record["cuts"] == []
    [flag] = record["flags"]
    assert out["flags"] == [flag]
    assert "under 4:00" in flag and "Release Approval" in flag
    assert flag in master_section(workspace)
    assert workspace.run("status", "P001").json()["master"]["flagged"] == 1


def test_a_short_answer_ending_after_30_s_on_the_real_narration_is_flagged_for_release_approval(
    workspace, narrated, render_tools
):
    plan = workspace.run("render", "plan", "P001").json()
    workspace.run("render", "master", "P001").json()

    # The default reading: the Question's Narration runs 12.8 s and the short answer's last word ends
    # 17.75 s into its own, each after a second of title card: 32.55 s into the Master.
    record = master_record(workspace)
    [flag] = record["flags"]
    assert "short answer ends 32.5 s into the Master" in flag and "after 30 s" in flag
    assert "Release Approval" in flag and flag in master_section(workspace)
    assert plan["flags"] == [flag]
    assert workspace.run("status", "P001").json()["master"]["flagged"] == 1


def test_a_master_of_4_to_7_minutes_with_its_short_answer_by_30_s_has_no_flags(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools, Speech(word=0.25, gap=0.08))
    drop_music(workspace)

    out = workspace.run("render", "master", "P001").json()

    assert 240 <= out["seconds"] <= 420
    assert master_record(workspace)["flags"] == []
    assert "Release Approval" not in master_section(workspace)
    assert workspace.run("status", "P001").json()["master"]["flagged"] == 0


def test_the_master_section_goes_after_the_narration_section(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    headings = [line for line in doc_of(workspace, "P001").splitlines() if line.startswith("## ")]
    assert headings[-2:] == ["## Narration", "## Master"]


def test_a_failed_render_keeps_the_previous_master_and_records_nothing(workspace, narrated, render_tools):
    first = workspace.run("render", "master", "P001").json()
    before = master_record(workspace)
    render_tools.fail_with = PipelineError("Remotion failed: out of memory")

    result = workspace.run("render", "master", "P001")

    assert result.exit_code == 1 and "out of memory" in result.err
    assert (master_folder(workspace) / "master.mp4").read_bytes() == b"fake mp4"
    assert not master_folder(workspace).with_name("master.new").exists()
    assert master_record(workspace) == before and first["file"] == before["file"]


def test_a_9_16_layout_check_renders_the_same_timeline_into_its_own_folder_and_records_nothing(
    workspace, narrated, render_tools
):
    out = workspace.run("render", "master", "P001", "--layout", "9:16").json()

    assert render_tools.renders[-1]["composition"] == "MasterVertical"
    assert out["file"].endswith(str(Path("master-9x16") / "master.mp4"))
    assert not (workspace.content / "productions" / "P001" / "master.json").exists()
    assert workspace.run("status", "P001").json()["master"] is None
