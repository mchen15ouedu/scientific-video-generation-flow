"""The render stage, Master: `render master P###` lays out the Master's timeline from the
Timed Script and the Narration, and hands it to Remotion with the music and the brand.

Remotion and ffmpeg are faked at their doors (tests/fake_render.py, tests/fake_narration.py).
"""

import math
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
    length_flags,
)
from narration_samples import approved_p001, drop, read_everything
from samples import doc_of

from media_pipeline.clock import mmss
from media_pipeline.errors import PipelineError

SEGMENTS = [f"seg{n}" for n in range(1, 8)]


@pytest.fixture
def narrated(workspace, openalex, narration_tools, render_tools):
    narration = narrated_p001(workspace, openalex, narration_tools)
    drop_music(workspace)
    return narration


def test_the_master_is_rendered_in_16_9_with_segments_on_the_narrations_real_timings(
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
    assert timeline["seconds"] == pytest.approx(cut + 10.0)  # then the Sources card holds 10 s (spec 40)
    assert out["seconds"] == pytest.approx(timeline["seconds"])


def test_each_segment_runs_to_the_next_and_the_last_to_the_sources_card(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    timeline = render_tools.timeline
    segments = timeline["segments"]
    for segment, following in zip(segments, segments[1:]):
        assert segment["end"] == pytest.approx(following["start"])
    assert segments[-1]["end"] == pytest.approx(timeline["sources_card"]["start"])
    assert timeline["sources_card"]["end"] == pytest.approx(timeline["seconds"])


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

    added = workspace.run("render", "music", "P001", str(named), "--source", "pixabay", "--title", "Quiet Stream",
                          "--artist", "A. Composer", "--license", "Pixabay Content License",
                          "--license-url", "https://pixabay.com/service/license-summary/").json()  # spec 45
    out = workspace.run("render", "master", "P001").json()

    assert added["music"] == "P001-Quiet Stream.mp3"
    assert (music_drop(workspace) / "P001-Quiet Stream.mp3").read_bytes() == named.read_bytes()
    assert out["music"] == "P001-Quiet Stream.mp3"


def test_the_music_is_levelled_to_the_masters_length(workspace, narrated, render_tools):
    out = workspace.run("render", "master", "P001").json()

    assert render_tools.levelled[-1]["seconds"] == pytest.approx(out["seconds"])
    assert "music.wav" in render_tools.renders[-1]["public"]
    assert render_tools.timeline["music"]["file"] == "music.wav"


# A track shorter than the Master loops up to its ending fade, each repeat crossfading 3 s into the
# next (spec 46; the seams are checked with real ffmpeg in test_narration_ffmpeg.py).


def test_plan_says_how_long_the_track_is_and_that_one_as_long_as_the_master_plays_once(
    workspace, narrated, render_tools
):
    seconds = workspace.run("render", "plan", "P001").json()["seconds"]
    render_tools.tracks["P001-calm-river.mp3"] = {"seconds": 600.0, "loop_end": 590.5}

    plan = workspace.run("render", "plan", "P001").json()

    assert seconds < 600
    assert plan["music_loop"] == {"seconds": 600.0, "loop_seconds": 590.5, "repeats": 1.0, "suggestion": None}


def test_plan_says_a_shorter_track_loops_up_to_its_fade_and_how_many_times_it_plays(
    workspace, narrated, render_tools
):
    seconds = workspace.run("render", "plan", "P001").json()["seconds"]
    loop = (seconds + 3.0) / 2  # the first play runs to the fade; the repeat adds the loop less the crossfade
    render_tools.tracks["P001-calm-river.mp3"] = {"seconds": loop + 8.0, "loop_end": loop}

    plan = workspace.run("render", "plan", "P001").json()

    assert plan["music_loop"]["seconds"] == pytest.approx(loop + 8.0, abs=0.05)
    assert plan["music_loop"]["loop_seconds"] == pytest.approx(loop, abs=0.05)
    assert plan["music_loop"]["repeats"] == 2.0
    assert plan["music_loop"]["suggestion"] is None  # twice is fine


def test_plan_suggests_a_track_as_long_as_the_master_when_it_would_repeat_more_than_twice(
    workspace, narrated, render_tools
):
    seconds = workspace.run("render", "plan", "P001").json()["seconds"]
    loop = (seconds + 6.0) / 3  # three plays, each repeat less the 3-s crossfade
    render_tools.tracks["P001-calm-river.mp3"] = {"seconds": loop + 8.0, "loop_end": loop}

    plan = workspace.run("render", "plan", "P001").json()

    assert plan["music_loop"]["repeats"] == 3.0
    suggestion = plan["music_loop"]["suggestion"]
    assert "P001-calm-river.mp3" in suggestion and "3.0 times" in suggestion
    assert f"at least {mmss(math.ceil(seconds))} long" in suggestion
    assert plan["flags"] == length_flags(plan["flags"])  # advice, not something for Release Approval


def test_plan_without_music_says_nothing_of_a_loop(workspace, openalex, narration_tools, render_tools):
    narrated_p001(workspace, openalex, narration_tools)

    plan = workspace.run("render", "plan", "P001").json()

    assert plan["music"] is None and plan["music_loop"] is None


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
    assert music["silent_db"] < volume_at(music, seconds - 1.5) < -9.0  # fading out under the Sources card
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


# Over 7 minutes: nothing is cut after recording (spec 53); the Master is rendered whole and flagged.


@pytest.fixture
def long_narrated(workspace, openalex, narration_tools, render_tools):
    """The creator read slowly: the Master runs past 7 minutes."""
    narration = narrated_p001(workspace, openalex, narration_tools, Speech(word=0.5, gap=0.1))
    drop_music(workspace)
    return narration


def test_a_master_over_7_minutes_is_rendered_whole_and_flagged_for_release_approval(
    workspace, long_narrated, render_tools
):
    out = workspace.run("render", "master", "P001").json()

    assert out["seconds"] > 420
    timeline = render_tools.timeline
    played = [line["id"] for segment in timeline["segments"] for line in segment["lines"]]
    assert played == [line["id"] for part in long_narrated["segments"] for line in part["lines"]]
    for part in long_narrated["segments"]:
        assert wav_seconds(master_folder(workspace) / "public" / "narration" / part["file"]) == pytest.approx(
            part["seconds"], abs=0.002)
    flag = next(flag for flag in out["flags"] if "past 7:00" in flag)
    assert "Release Approval" in flag and flag in master_record(workspace)["flags"] and flag in master_section(workspace)
    assert "cuts" not in master_record(workspace)
    assert workspace.run("status", "P001").json()["master"]["flagged"] == len(out["flags"])


def test_plan_flags_a_master_over_7_minutes_and_offers_nothing_to_cut(workspace, long_narrated):
    plan = workspace.run("render", "plan", "P001").json()

    assert plan["seconds"] > 420 and plan["limits"] == [240, 420]
    assert any("past 7:00" in flag for flag in plan["flags"])
    assert "cut_candidates" not in plan and "over_by" not in plan


def test_the_music_dips_under_every_word_of_a_long_master(workspace, long_narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    timeline = render_tools.timeline
    words = {line["id"]: line["words"] for part in long_narrated["segments"] for line in part["lines"]}
    narrated_starts = {line["id"]: line["start"] for part in long_narrated["segments"] for line in part["lines"]}
    for segment in timeline["segments"]:
        for line in segment["lines"]:
            for word in words[line["id"]]:
                t = line["start"] + word["start"] - narrated_starts[line["id"]]
                assert volume_at(timeline["music"], t) == pytest.approx(-18.0), (line["id"], word)


def test_sentences_can_no_longer_be_cut(workspace, narrated, render_tools, capsys):
    with pytest.raises(SystemExit) as exit_info:
        workspace.run("render", "master", "P001", "--cut", "seg3.l2")

    assert exit_info.value.code == 2 and "--cut" in capsys.readouterr().err
    assert render_tools.renders == []


# Records: registry first, then master.json, then the doc's ## Master section.


def test_the_master_is_recorded_with_its_file_length_chapters_music_and_style(workspace, narrated, render_tools):
    out = workspace.run("render", "master", "P001").json()

    record = master_record(workspace)
    assert record["file"] == out["file"] and (master_folder(workspace) / "master.mp4").is_file()
    assert (record["width"], record["height"], record["fps"]) == (1920, 1080, 30)
    assert record["seconds"] == pytest.approx(out["seconds"])
    assert [c["title"] for c in record["chapters"]][:2] == ["Why do rivers bend?", "The short answer"]
    assert record["chapters"][0]["start"] == 0.0
    assert record["music"]["name"] == "P001-calm-river.mp3" and len(record["music"]["sha256"]) == 64
    assert record["style"] == "Plain" and "cuts" not in record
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
    assert out["seconds"] < 240 and "cuts" not in record
    [flag] = length_flags(record["flags"])
    assert out["flags"] == record["flags"]  # with the flag for Shots showing a title card
    assert "under 4:00" in flag and "Release Approval" in flag
    assert flag in master_section(workspace)
    assert workspace.run("status", "P001").json()["master"]["flagged"] == 2  # and the Shots showing a title card


def test_a_short_answer_ending_after_30_s_on_the_real_narration_is_flagged_for_release_approval(
    workspace, narrated, render_tools
):
    plan = workspace.run("render", "plan", "P001").json()
    workspace.run("render", "master", "P001").json()

    # The default reading: the Question's Narration runs 12.8 s and the short answer's last word ends
    # 17.75 s into its own, each after a second of title card: 32.55 s into the Master.
    record = master_record(workspace)
    [flag] = length_flags(record["flags"])
    assert "short answer ends 32.5 s into the Master" in flag and "after 30 s" in flag
    assert "Release Approval" in flag and flag in master_section(workspace)
    assert plan["flags"] == [flag]
    assert workspace.run("status", "P001").json()["master"]["flagged"] == 2  # and the Shots showing a title card


def test_a_master_of_4_to_7_minutes_with_its_short_answer_by_30_s_has_no_flags(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools, Speech(word=0.25, gap=0.08))
    drop_music(workspace)

    out = workspace.run("render", "master", "P001").json()

    assert 240 <= out["seconds"] <= 420
    assert length_flags(master_record(workspace)["flags"]) == []
    flagged = [line for line in master_section(workspace).splitlines() if line.startswith("- ")]
    assert all("show a title card" in line for line in flagged)  # no scenes in this test, nothing else
    assert workspace.run("status", "P001").json()["master"]["flagged"] == 1  # the Shots showing a title card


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
