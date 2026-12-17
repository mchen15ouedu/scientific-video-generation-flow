"""The Narration stage: `narration process P###` turns the creator's recording in the
Narration Drop into clean Narration for every Segment and Hook, matched to the
Timed Script by line ID, with a report in the Production Doc.

ffmpeg and WhisperX are faked at their doors (tests/fake_narration.py).
"""

import json
import os
from pathlib import Path

import pytest
from media_pipeline.clock import mmss
from media_pipeline.narration import LINE_PAD, LISTEN_PAUSE
from fake_narration import Speech, wav_seconds
from narration_samples import (
    approve_p002,
    approved_p001,
    drop,
    drop_folder,
    media_folder,
    narrated_line,
    narration_record,
    narration_section,
    part,
    read_everything,
    research_p002,
    text_of,
    timed_lines,
)
from samples import doc_of, sections
from script_samples import approve_style_guide, researched_p001, valid_script, write_script

SEGMENTS = [f"seg{n}" for n in range(1, 8)]
HOOKS = ["short1.hook", "short2.hook", "short3.hook"]


@pytest.fixture
def approved(workspace, openalex):
    approved_p001(workspace, openalex)
    return workspace


def test_a_dropped_recording_becomes_clean_narration_for_every_segment_and_hook(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))

    result = approved.run("narration", "process", "P001")

    out = result.json()
    folder = media_folder(approved)
    assert sorted(path.name for path in folder.glob("*.wav")) == sorted(
        [f"{sid}.wav" for sid in SEGMENTS] + [f"{hook}.wav" for hook in HOOKS]
    )
    assert sorted(narration_tools.cleaned) == sorted(path.name for path in folder.glob("*.wav"))
    assert out["unmatched"] == []
    record = narration_record(approved)
    assert [p["id"] for p in record["segments"]] == SEGMENTS
    assert [p["id"] for p in record["hooks"]] == HOOKS
    for p in record["segments"] + record["hooks"]:
        assert p["seconds"] == pytest.approx(wav_seconds(folder / p["file"]), abs=0.001)


# Takes: the last clean take of each line is kept.


def test_a_line_read_twice_keeps_the_last_take(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        speech.say(item["text"])
        if item["id"] == "seg2.l1":
            again = speech.t
            speech.say(item["text"])
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    approved.run("narration", "process", "P001").json()

    kept = narrated_line(narration_record(approved), "seg2.l1")["take"]
    assert (kept["start"], kept["takes"], kept["clean"]) == (round(again, 3), 2, True)


def test_a_mumbled_last_take_loses_to_the_clean_one_before_it(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        if item["id"] == "seg2.l1":
            first = speech.t
            speech.say(item["text"])
            speech.say(item["text"], score=0.2)  # the aligner could barely place these words
        else:
            speech.say(item["text"])
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    approved.run("narration", "process", "P001").json()

    kept = narrated_line(narration_record(approved), "seg2.l1")["take"]
    assert (kept["start"], kept["takes"], kept["clean"]) == (round(first, 3), 2, True)


def test_a_word_or_two_the_aligner_was_unsure_of_still_leaves_a_take_clean(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        speech.say(item["text"])
        if item["id"] == "seg2.l1":  # 22 words
            again = speech.t
            speech.say(item["text"])
            speech.words[-15]["score"] = 0.398  # short words such as "of" often align with low scores
            speech.words[-14]["score"] = 0.007
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    approved.run("narration", "process", "P001").json()

    kept = narrated_line(narration_record(approved), "seg2.l1")["take"]
    assert (kept["start"], kept["clean"]) == (round(again, 3), True)


def test_whisper_spelling_a_number_or_name_its_own_way_leaves_a_take_clean(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        text = item["text"]
        if item["id"] == "seg5.l6":
            # "Mapped channel lines show some Mississippi bends moving hundreds of metres in ninety years."
            text = text.replace("bends", "Bens").replace("metres", "meters").replace("ninety", "90")
        speech.say(text)
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    out = approved.run("narration", "process", "P001").json()

    assert out["unclean"] == []


def test_a_take_with_words_left_out_is_not_clean(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        if item["id"] == "seg2.l1":  # 22 words; the second reading skips 3 of them
            first = speech.t
            speech.say(item["text"])
            words = item["text"].split()
            speech.say(" ".join(words[:5] + words[8:]))
        else:
            speech.say(item["text"])
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    approved.run("narration", "process", "P001").json()

    kept = narrated_line(narration_record(approved), "seg2.l1")["take"]
    assert (kept["start"], kept["takes"], kept["clean"]) == (round(first, 3), 2, True)


def test_a_false_start_is_not_a_take(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        if item["id"] == "seg3.l2":
            speech.say(item["text"], words=4)  # "The water on the" ... then starts again
            full = speech.t
        speech.say(item["text"])
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    approved.run("narration", "process", "P001").json()

    kept = narrated_line(narration_record(approved), "seg3.l2")["take"]
    assert (kept["start"], kept["takes"]) == (round(full, 3), 1)


@pytest.mark.parametrize("position", [0, -1], ids=["first-word", "last-word"])
def test_a_misheard_word_at_either_end_of_a_sentence_is_still_cut_with_it(approved, narration_tools, position):
    speech = Speech()
    for item in timed_lines(approved):
        speech.say(item["text"])
        if item["id"] == "seg4.l1":  # "Plants change everything about how a river bends."
            misheard = len(speech.words) - 8 if position == 0 else len(speech.words) - 1
            speech.words[misheard]["word"] = "Pants" if position == 0 else "bands."
            heard = speech.words[misheard]
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    approved.run("narration", "process", "P001").json()

    line = narrated_line(narration_record(approved), "seg4.l1")
    edge = line["take"]["start"] if position == 0 else line["take"]["end"]
    assert edge == (heard["start"] if position == 0 else heard["end"])
    assert line["words"][position]["text"] == heard["word"]
    assert line["take"]["clean"] is True  # 7 of 8 words heard right


def test_a_line_with_no_clean_take_keeps_the_closest_and_is_reported(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        speech.say(item["text"], score=0.3 if item["id"] == "seg4.l2" else 0.95)
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    out = approved.run("narration", "process", "P001").json()

    assert [item["line"] for item in out["unclean"]] == ["seg4.l2"]
    assert narrated_line(narration_record(approved), "seg4.l2")["take"]["clean"] is False
    report = narration_section(approved)
    assert "No clean take" in report and "Segment 4, line 2" in report


def test_a_line_never_read_is_reported_and_the_rest_of_its_segment_is_kept(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, skip=("seg4.l3",)))

    out = approved.run("narration", "process", "P001").json()

    assert [(item["line"], item["text"]) for item in out["unmatched"]] == [("seg4.l3", text_of(approved, "seg4.l3"))]
    seg4 = part(narration_record(approved), "seg4")
    assert [line["id"] for line in seg4["lines"]] == ["seg4.l1", "seg4.l2", "seg4.l4", "seg4.l5", "seg4.l6", "seg4.l7"]
    report = narration_section(approved)
    assert "Lines not found" in report
    assert f"Segment 4, line 3: {text_of(approved, 'seg4.l3')}" in report
    assert "| 4 | Do plants hold the banks? |" in report and "| 6 of 7 |" in report


def test_hooks_are_matched_by_their_own_ids(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, skip=("short2.hook",)))

    out = approved.run("narration", "process", "P001").json()

    assert [item["line"] for item in out["unmatched"]] == ["short2.hook"]
    assert part(narration_record(approved), "short3.hook")["lines"][0]["id"] == "short3.hook"
    assert part(narration_record(approved), "short2.hook")["file"] is None


# Whisper mishearing: lines read well but written down wrong are still found (spec 43).


def read_with(workspace, heard_as: dict[str, str]) -> Speech:
    """Every line read, with WhisperX writing the lines in `heard_as` (line ID -> words) its own way."""
    speech = Speech()
    for item in timed_lines(workspace):
        speech.say(heard_as.get(item["id"], item["text"]))
    return speech


SPLIT = "Roots hold the soil to gather, so the out her bank wears a way much more slowly."  # seg4.l3
MISHEARD = "Pants chain every thing a bout how a liver bends."  # seg4.l1: "Plants change everything about how a river bends."


def test_a_line_whisper_split_into_other_words_is_found_by_how_it_sounds(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_with(approved, {"seg4.l3": SPLIT}))

    out = approved.run("narration", "process", "P001").json()

    assert out["unmatched"] == [] and out["unclean"] == []
    take = narrated_line(narration_record(approved), "seg4.l3")["take"]
    assert (take["found_by"], take["clean"]) == ("sound", True)
    # Clean on its words alone: nothing to check. (Lines with numbers are aligned to re-time them, spec 51.)
    assert text_of(approved, "seg4.l3") not in narration_tools.aligned


def test_misheard_words_the_aligner_places_as_written_leave_a_take_clean(approved, narration_tools):
    narration_tools.aligner_hears(text_of(approved, "seg4.l1"), 0.9)
    drop(approved, narration_tools, "P001-narration.m4a", read_with(approved, {"seg4.l1": MISHEARD}))

    out = approved.run("narration", "process", "P001").json()

    assert out["unmatched"] == [] and out["unclean"] == []
    take = narrated_line(narration_record(approved), "seg4.l1")["take"]
    assert (take["found_by"], take["clean"], take["aligned"]) == ("sound", True, 0.9)
    assert narration_tools.aligned.count(text_of(approved, "seg4.l1")) == 1


def test_misheard_words_the_aligner_cannot_place_are_kept_but_not_clean(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_with(approved, {"seg4.l1": MISHEARD}))

    out = approved.run("narration", "process", "P001").json()

    assert out["unmatched"] == []
    assert [item["line"] for item in out["unclean"]] == ["seg4.l1"]
    assert narrated_line(narration_record(approved), "seg4.l1")["take"]["clean"] is False


def test_words_left_out_are_never_forgiven_by_the_aligner(approved, narration_tools):
    text = text_of(approved, "seg2.l1")  # 22 words; the only reading skips 3 of them
    words = text.split()
    narration_tools.aligner_hears(text, 0.95)
    drop(approved, narration_tools, "P001-narration.m4a", read_with(approved, {"seg2.l1": " ".join(words[:5] + words[8:])}))

    out = approved.run("narration", "process", "P001").json()

    assert [item["line"] for item in out["unclean"]] == ["seg2.l1"]
    assert text not in narration_tools.aligned


def test_a_line_not_found_reports_the_words_heard_that_sound_most_like_it(approved, narration_tools):
    slip = "Roots hold soil, so banks wear slowly."  # seg4.l3, read too short to be a take
    drop(approved, narration_tools, "P001-narration.m4a", read_with(approved, {"seg4.l3": slip}))

    out = approved.run("narration", "process", "P001").json()

    [item] = out["unmatched"]
    assert item["line"] == "seg4.l3"
    assert slip in item["closest"]["heard"] and item["closest"]["match"] >= 0.5
    assert item["closest"]["recording"] == "P001-narration.m4a"
    assert f'in P001-narration.m4a at' in narration_section(approved) and slip in narration_section(approved)


def test_misheard_opening_words_after_a_pause_are_kept_in_the_cut(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        if item["id"] == "seg4.l3":  # "Roots hold the soil together, ...", heard as "Root sold", then a breath
            speech.say("Root sold the soil together, so the outer bank wears away much more slowly.",
                       pause_after=2, pause=1.5)
            opening = next(w for w in reversed(speech.words) if w["word"] == "Root")["start"]
        else:
            speech.say(item["text"])
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    out = approved.run("narration", "process", "P001").json()

    assert out["unmatched"] == [] and out["unclean"] == []
    take = narrated_line(narration_record(approved), "seg4.l3")["take"]
    assert (take["start"], take["missing"]) == (opening, None)


def test_a_take_without_the_lines_opening_words_says_so_in_the_report(approved, narration_tools):
    text = text_of(approved, "seg4.l3")  # "Roots hold the soil together, ..."
    drop(approved, narration_tools, "P001-narration.m4a",
         read_with(approved, {"seg4.l3": " ".join(text.split()[3:])}))

    out = approved.run("narration", "process", "P001").json()

    [item] = out["unclean"]
    assert (item["line"], item["missing"]) == ("seg4.l3", {"start": "Roots hold the", "end": None})
    assert 'its opening words "Roots hold the" are not in the take' in narration_section(approved)


def test_a_line_whose_last_words_whisper_squeezed_is_cut_where_the_voice_ends(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        before = len(speech.words)
        speech.say(item["text"])
        if item["id"] == "seg3.l6":  # "Mapped channel line 1 shows that bend shifting toward its outer bank."
            line = speech.words[before:]
    voice_starts, voice_ends = line[0]["start"], line[-1]["end"]
    placed = [(w["word"], w["start"], w["end"], 0.9) for w in line]
    placed[3] = ("one", *placed[3][1:])
    narration_tools.aligner_places(text_of(approved, "seg3.l6"), placed)
    squeezed_from = line[-4]["end"]
    for n, w in enumerate(line[-3:]):  # Whisper squeezes "its outer bank." into 0.3 s
        w["start"], w["end"] = round(squeezed_from + 0.1 * n, 3), round(squeezed_from + 0.1 * (n + 1), 3)
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    out = approved.run("narration", "process", "P001").json()

    assert out["unclean"] == []
    record = narrated_line(narration_record(approved), "seg3.l6")
    assert (record["take"]["end"], record["take"]["cut_short"]) == (voice_ends, False)
    # The clean file holds the whole reading, room tone either side.
    assert record["end"] - record["start"] == pytest.approx(voice_ends - voice_starts + 2 * LINE_PAD, abs=0.01)


# Cutting: long silences inside a sentence are shortened, found in the recording itself.


def test_a_long_pause_inside_a_sentence_is_shortened(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        # seg1 line 1 has 17 words; a 3-second pause after the fifth.
        speech.say(item["text"], pause_after=5 if item["id"] == "seg1.l1" else None, pause=3.0)
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    out = approved.run("narration", "process", "P001").json()

    # Read evenly, seg1 is 7.2 s + 5.6 s (each sentence: its words plus 0.25 s either side).
    # The 3.1 s gap inside line 1 keeps 0.35 s: 2.75 s shorter than as recorded.
    assert out["segments"]["seg1"] == pytest.approx(12.8 + 0.25, abs=0.001)
    assert wav_seconds(media_folder(approved) / "seg1.wav") == pytest.approx(13.05, abs=0.001)


def _paused_seg1(approved):
    """Everything read evenly, with a 3-second pause after the fifth word of seg1 line 1:
    that word ends at 2.9 s and the sixth starts at 6.0 s."""
    speech = Speech()
    for item in timed_lines(approved):
        speech.say(item["text"], pause_after=5 if item["id"] == "seg1.l1" else None, pause=3.0)
    assert (speech.words[4]["end"], speech.words[5]["start"]) == (2.9, 6.0)
    return speech


def _voiced(speech: Speech, *gaps: tuple[float, float]) -> list[tuple[float, float]]:
    """Loud sound under every word Whisper heard, and over each of `gaps` too."""
    return [(word["start"], word["end"]) for word in speech.words] + list(gaps)


def test_a_gap_whisper_timed_as_empty_but_holding_voice_is_kept_whole(approved, narration_tools):
    # Whisper gave a number far less time than it took to say: the "pause" after it is voice.
    speech = _paused_seg1(approved)
    drop(approved, narration_tools, "P001-narration.m4a", speech, voice=_voiced(speech, (2.9, 6.0)))

    out = approved.run("narration", "process", "P001").json()

    # Read evenly, seg1 is 12.8 s; the 3.1 s gap is kept whole instead of the usual 0.1 s.
    assert out["segments"]["seg1"] == pytest.approx(12.8 + 3.0, abs=0.001)
    assert narrated_line(narration_record(approved), "seg1.l1")["take"]["shortened"] == []


def test_a_silent_pause_is_shortened_and_recorded(approved, narration_tools):
    speech = _paused_seg1(approved)
    drop(approved, narration_tools, "P001-narration.m4a", speech, voice=_voiced(speech), hum=200)

    approved.run("narration", "process", "P001").json()

    assert narration_record(approved)["speech_level_db"] == pytest.approx(-12.2, abs=0.1)
    shortened = narrated_line(narration_record(approved), "seg1.l1")["take"]["shortened"]
    assert shortened == [{"at": 3.075, "seconds": 2.75}]


def test_a_gap_half_voice_half_silence_loses_only_part_of_its_silence(approved, narration_tools):
    speech = _paused_seg1(approved)
    drop(approved, narration_tools, "P001-narration.m4a", speech, voice=_voiced(speech, (2.9, 4.4)))

    out = approved.run("narration", "process", "P001").json()

    # The voice (2.9 to 4.4 s) stays; the 1.6 s of silence after it keeps 0.35 s.
    assert out["segments"]["seg1"] == pytest.approx(12.8 + 3.0 - 1.25, abs=0.001)
    shortened = narrated_line(narration_record(approved), "seg1.l1")["take"]["shortened"]
    assert shortened == [{"at": 4.575, "seconds": 1.25}]


def test_long_silences_between_sentences_are_trimmed_to_half_a_second(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        speech.say(item["text"])
        if item["id"] == "seg1.l1":
            speech.wait(4.0)
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    approved.run("narration", "process", "P001").json()

    seg1 = part(narration_record(approved), "seg1")
    assert seg1["seconds"] == pytest.approx(12.8, abs=0.001)
    assert [(line["start"], line["end"]) for line in seg1["lines"]] == [(0.0, 7.2), (7.2, 12.8)]
    first_words = seg1["lines"][1]["words"][:2]
    assert [(w["text"], w["start"]) for w in first_words] == [("I", 7.45), ("study", 7.85)]


def test_noise_reduction_is_told_the_rooms_noise_floor_measured_between_words(approved, narration_tools):
    # A steady hum of amplitude 328 is -40 dBFS (20 log10(328 / 32768)).
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved), hum=328)

    approved.run("narration", "process", "P001").json()

    assert len(narration_tools.noise_floors) == 10
    assert all(floor == pytest.approx(-40.0, abs=0.1) for floor in narration_tools.noise_floors)
    assert narration_record(approved)["noise_floor_db"] == pytest.approx(-40.0, abs=0.1)


# The measured speaking pace.


def test_the_measured_pace_is_written_for_future_timed_scripts(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))

    approved.run("narration", "process", "P001").json()

    # 734 words over 56 sentences; each sentence of n words takes 0.4 (n + 1) s: 316 s in all.
    pace = json.loads((approved.content / "speaking-pace.json").read_text(encoding="utf-8"))
    assert (pace["words_per_minute"], pace["words"], pace["seconds"]) == (139.4, 734, 316.0)
    assert "139.4 words/min" in narration_section(approved)


def test_the_next_timed_script_is_timed_at_the_measured_pace(approved, narration_tools, openalex):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))
    approved.run("narration", "process", "P001").json()
    research_p002(approved)

    plan = approved.run("script", "prepare", "P002").json()

    assert (plan["pace"]["words_per_minute"], plan["pace"]["measured"]) == (139.4, True)
    assert plan["pace"]["from"] == "your Narration of P001"


def test_the_pace_pools_every_production_and_a_rerun_replaces_its_own_measurement(approved, narration_tools):
    approve_p002(approved)
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))
    # P002 read slowly: 0.5 s words, 0.1 s gaps. Each sentence takes 0.6 n + 0.4 s: 462.8 s.
    drop(approved, narration_tools, "P002-narration.m4a", read_everything(approved, Speech(word=0.5), code="P002"))
    approved.run("narration", "process", "P001").json()

    p002 = approved.run("narration", "process", "P002").json()
    approved.run("narration", "process", "P001").json()

    assert p002["pace"]["words_per_minute"] == 95.2
    pace = json.loads((approved.content / "speaking-pace.json").read_text(encoding="utf-8"))
    assert (pace["words"], pace["seconds"]) == (1468, 778.8)
    assert pace["words_per_minute"] == 113.1  # 1468 words in 778.8 s
    assert sorted(pace["productions"]) == ["P001", "P002"]


# What the measured pace means for the approved Timed Script (spec 44).


def test_a_script_that_runs_long_at_the_creators_pace_is_reported_with_the_fixes(approved, narration_tools):
    # Sized at the default 150 words/min, read slowly: 95.2 words/min (0.5 s words).
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, Speech(word=0.5)))

    lengths = approved.run("narration", "process", "P001").json()["lengths"]

    assert lengths["sized_at"] == {"words_per_minute": 150, "measured": False}
    assert lengths["read_at"] == 95.2
    # 462.8 s of Segments, plus 1 s of title card before each of the 7 and 3 s at the end.
    assert lengths["master"] == {"seconds": 472.8, "not_found_seconds": 0.0, "limits": [240, 420], "within": False}
    # Segment 1 (30 words: 18.8 s), then Segment 2 (42 words) to its last word, after two title cards.
    assert lengths["short_answer_ends"]["seconds"] == pytest.approx(46.95, abs=0.05)
    assert (lengths["short_answer_ends"]["by"], lengths["short_answer_ends"]["within"]) == (30, False)
    assert [(short["id"], short["within"]) for short in lengths["shorts"]] == [
        ("short1", True), ("short2", False), ("short3", False)]
    # Short 1: its 13-word Hook (8.2 s), Segments 1 and 2 (18.8 + 26.4 s) and 1 s at the end.
    assert (lengths["shorts"][0]["seconds"], lengths["shorts"][0]["limits"]) == (54.4, [30, 60])
    section = narration_section(approved)
    report = section[section.index("### Length at your pace"):]
    assert "sized at 150 words/min, a default pace" in report and "95.2 words/min" in report
    assert "7:53 (472.8 s)" in report and "past 7:00" in report and "after 0:30" in report and "past 1:00" in report
    assert "Release Approval" in report and "Reopening the Timed Script (spec 37)" in report


def test_lines_not_found_yet_count_toward_the_length_at_the_measured_pace(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, skip=("seg3.l1",)))

    master = approved.run("narration", "process", "P001").json()["lengths"]["master"]

    # 725 words found in 312 s: 139.4 words/min. The 9 words of seg3.l1 add 3.9 s to the 322 s laid out.
    assert (master["seconds"], master["not_found_seconds"]) == (325.9, 3.9)
    assert "3.9 s of it for lines not found yet" in narration_section(approved)


# Picking up recordings from the Narration Drop.


def test_recordings_are_picked_up_by_the_production_code_their_names_start_with(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", Speech().say("Hello."))
    drop(approved, narration_tools, "p001 pickups.wav", Speech().say("Hello."))
    drop(approved, narration_tools, "P0010-other.m4a", Speech().say("Hello."))
    drop(approved, narration_tools, "P002-early.m4a", Speech().say("Hello."))
    (drop_folder(approved) / "P001-notes.txt").write_text("not audio", encoding="utf-8")
    (drop_folder(approved) / "narration.m4a").write_bytes(b"")
    older = drop_folder(approved) / "p001 pickups.wav"
    os.utime(older, (older.stat().st_atime, older.stat().st_mtime - 60))

    listing = approved.run("narration", "list").json()

    assert listing["drop"] == str(drop_folder(approved))
    p001, p002 = listing["productions"]
    assert (p001["code"], p001["recordings"], p001["new"], p001["ready"]) == (
        "P001", ["p001 pickups.wav", "P001-narration.m4a"], True, True)  # oldest first
    assert (p002["code"], p002["ready"]) == ("P002", False)
    assert "no Timed Script" in p002["not_ready"]
    assert listing["unknown"] == ["P0010-other.m4a"]


def test_a_production_whose_recordings_were_all_processed_is_no_longer_new(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))
    approved.run("narration", "process", "P001").json()

    assert approved.run("narration", "list").json()["productions"][0]["new"] is False
    drop(approved, narration_tools, "P001-pickups.m4a", Speech().say(text_of(approved, "seg4.l3")))
    assert approved.run("narration", "list").json()["productions"][0]["new"] is True


def test_a_take_in_a_newer_recording_beats_one_in_an_older_recording(approved, narration_tools):
    first = drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, skip=("seg5.l6",)))
    os.utime(first, (first.stat().st_atime, first.stat().st_mtime - 60))
    drop(approved, narration_tools, "P001-pickups.m4a",
         Speech(start=2.0).say(text_of(approved, "seg5.l6")).say(text_of(approved, "seg3.l2")))

    out = approved.run("narration", "process", "P001").json()

    assert out["recordings"] == ["P001-narration.m4a", "P001-pickups.m4a"]
    assert out["unmatched"] == []
    record = narration_record(approved)
    assert narrated_line(record, "seg5.l6")["take"]["recording"] == "P001-pickups.m4a"
    re_read = narrated_line(record, "seg3.l2")["take"]
    assert (re_read["recording"], re_read["takes"]) == ("P001-pickups.m4a", 2)
    assert narrated_line(record, "seg3.l1")["take"]["recording"] == "P001-narration.m4a"


# Refusals: nothing is written.


def nothing_written(workspace, code="P001") -> bool:
    return (
        not (workspace.content / "productions" / code / "narration.json").exists()
        and not (workspace.content / "speaking-pace.json").exists()
        and not media_folder(workspace, code).exists()
        and not media_folder(workspace, code).with_name("narration.new").exists()
        and workspace.run("status", code).json()["narration"] is None
        and "## Narration" not in doc_of(workspace, code)
    )


def test_without_script_approval_the_narration_is_not_made(workspace, openalex, narration_tools):
    researched_p001(workspace, openalex)
    approve_style_guide(workspace)
    write_script(workspace, valid_script())
    drop(workspace, narration_tools, "P001-narration.m4a", read_everything(workspace))

    result = workspace.run("narration", "process", "P001")

    assert result.exit_code == 1
    assert "/approve-script P001" in result.err
    assert nothing_written(workspace)


def test_a_production_with_no_recording_is_refused(approved, narration_tools):
    result = approved.run("narration", "process", "P001")

    assert result.exit_code == 1
    assert "No recording for P001" in result.err and "narration-drop" in result.err
    assert nothing_written(approved)


def test_a_recording_with_none_of_the_scripts_lines_is_refused(approved, narration_tools):
    drop(approved, narration_tools, "P001-wrong.m4a", Speech().say("Today we talk about volcanoes and lava."))

    result = approved.run("narration", "process", "P001")

    assert result.exit_code == 1
    assert "None of P001's Timed Script lines" in result.err
    assert nothing_written(approved)


def test_a_broken_speaking_pace_file_is_reported_before_any_work(approved, narration_tools):
    (approved.content / "speaking-pace.json").write_text("{not json", encoding="utf-8")
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))

    result = approved.run("narration", "process", "P001")

    assert result.exit_code == 1
    assert "speaking-pace.json" in result.err
    assert narration_tools.cleaned == [] and not media_folder(approved).exists()
    assert approved.run("status", "P001").json()["narration"] is None


def test_a_rerun_replaces_the_old_narration(approved, narration_tools):
    first = drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, skip=("short2.hook",)))
    approved.run("narration", "process", "P001").json()
    first.unlink()
    drop(approved, narration_tools, "P001-again.m4a", read_everything(approved, skip=("short3.hook",)))

    out = approved.run("narration", "process", "P001").json()

    assert [item["line"] for item in out["unmatched"]] == ["short3.hook"]
    assert (media_folder(approved) / "short2.hook.wav").exists()
    assert not (media_folder(approved) / "short3.hook.wav").exists()
    assert narration_section(approved).count("Lines not found") == 1


# Where things go.


def test_media_and_models_stay_under_the_data_root_and_records_in_the_content_root(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))

    out = approved.run("narration", "process", "P001").json()

    assert Path(out["folder"]) == approved.media / "productions" / "P001" / "narration"
    assert narration_tools.models_dirs == [approved.media / "models"]
    written = [path for path in approved.root.rglob("*") if path.is_file()]
    audio_files = [path for path in written if path.suffix in (".wav", ".m4a")]
    assert audio_files and all(path.is_relative_to(approved.media) for path in audio_files)
    assert (approved.content / "productions" / "P001" / "narration.json").exists()


def test_the_report_is_added_after_the_timed_script_and_leaves_other_sections_alone(approved, narration_tools):
    before = sections(doc_of(approved, "P001"))
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))

    approved.run("narration", "process", "P001").json()

    after = sections(doc_of(approved, "P001"))
    assert list(after) == ["Ideas", "Research Brief", "Timed Script", "Narration"]
    assert {name: after[name] for name in before} == before
    report = after["Narration"]
    assert "| 1 | Why do rivers bend? | 0:12 | 0:13 | 2 of 2 |" in report
    assert "59 of 59 lines found" in report


def test_the_default_model_is_small_english_and_another_can_be_chosen(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))

    approved.run("narration", "process", "P001").json()
    approved.run("narration", "process", "P001", "--model", "base.en").json()

    assert narration_tools.models == ["small.en", "base.en"]


# What WhisperX gives back.


def test_words_the_aligner_could_not_place_take_their_neighbours_times(approved, narration_tools):
    speech = read_everything(approved)
    target = next(n for n, word in enumerate(speech.words) if word["word"] == "ninety")  # seg5.l6
    previous_end, next_start = speech.words[target - 1]["end"], speech.words[target + 1]["start"]
    speech.words[target] = {"word": "90"}  # Whisper wrote digits; the aligner gave them no time or score
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    out = approved.run("narration", "process", "P001").json()

    assert out["unmatched"] == [] and out["unclean"] == []
    line = narrated_line(narration_record(approved), "seg5.l6")
    word = next(w for w in line["words"] if w["text"] == "90")
    gap = next_start - previous_end
    assert word["end"] - word["start"] == pytest.approx(gap, abs=0.001)


# Every stumble in a kept take is reported (spec 54).

HALF_WORD = "Plants change everything about how a ri river bends."  # seg4.l1, with half of "river" first


def test_an_added_half_word_both_transcriptions_heard_is_reported_as_a_stumble(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_with(approved, {"seg4.l1": HALF_WORD}))

    out = approved.run("narration", "process", "P001").json()

    [item] = out["to_check"]
    line = narrated_line(narration_record(approved), "seg4.l1")
    assert (item["line"], item["group"], item["text"]) == ("seg4.l1", "stumble", text_of(approved, "seg4.l1"))
    assert (item["part"], item["start"]) == ("seg4", line["start"])  # its time in the Segment
    assert [(d["kind"], d["heard"], d["heard_alone"], d["heard_in"]) for d in item["differences"]] == [
        ("added", "ri", "ri", "both")]
    assert line["take"]["clean"] is True  # one added word in eight still counts as clean
    assert HALF_WORD in narration_tools.transcribed_alone  # the kept take, transcribed again on its own
    assert narration_record(approved)["to_check"] == out["to_check"]
    report = narration_section(approved)
    assert "### Lines to check" in report and "**Stumble" in report
    assert f"| 0:00 | Segment 4, line 1 | {mmss(line['start'])} | {text_of(approved, 'seg4.l1')} | adds \"ri\" before \"river\" |" in report


def test_a_word_only_one_transcription_changed_is_reported_as_may_have_a_slip(approved, narration_tools):
    text = text_of(approved, "seg4.l1")  # "Plants change everything about how a river bends."
    narration_tools.alone_hears(text, "Plants change everything about how a stream bends.")
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))

    out = approved.run("narration", "process", "P001").json()

    [item] = out["to_check"]
    assert (item["line"], item["group"]) == ("seg4.l1", "may have a slip")
    assert [(d["kind"], d["script"], d["heard"], d["heard_alone"], d["heard_in"]) for d in item["differences"]] == [
        ("changed", "river", None, "stream", "alone")]
    assert narrated_line(narration_record(approved), "seg4.l1")["take"]["alone"] == (
        "Plants change everything about how a stream bends.")
    report = narration_section(approved)
    assert "**May have a slip" in report and '"river" heard as "stream" (heard only on its own)' in report


def test_a_word_whisper_only_misheard_a_different_way_each_time_is_not_reported(approved, narration_tools):
    narration_tools.alone_hears("Plants change everything about how a liver bends.",
                                "Plants change everything about how a giver bends.")
    drop(approved, narration_tools, "P001-narration.m4a",
         read_with(approved, {"seg4.l1": "Plants change everything about how a liver bends."}))

    out = approved.run("narration", "process", "P001").json()

    assert out["to_check"] == [] and out["listening"] is None
    assert narrated_line(narration_record(approved), "seg4.l1")["take"]["alone"] == (
        "Plants change everything about how a giver bends.")
    assert not (media_folder(approved) / "lines-to-check.mp3").exists()
    assert "Every kept take says what the script says" in narration_section(approved)


def test_the_lines_to_check_are_joined_into_one_listening_file_stumbles_first(approved, narration_tools):
    narration_tools.alone_hears(text_of(approved, "seg2.l2"), "Over the years, each bend grows and moves sideways.")
    drop(approved, narration_tools, "P001-narration.m4a", read_with(approved, {"seg4.l1": HALF_WORD}))

    out = approved.run("narration", "process", "P001").json()

    stumble, slip = out["to_check"]
    assert [(stumble["line"], stumble["group"]), (slip["line"], slip["group"])] == [
        ("seg4.l1", "stumble"), ("seg2.l2", "may have a slip")]  # stumbles first, though later in the script
    record = narration_record(approved)
    first, second = narrated_line(record, "seg4.l1"), narrated_line(record, "seg2.l2")
    listening = narration_tools.joins[-1]
    parts, pause = narration_tools.joined[listening]
    assert listening.name == "lines-to-check.mp3" and pause == LISTEN_PAUSE
    assert [(path.name, start, end) for path, start, end in parts] == [
        ("seg4.wav", first["start"], first["end"]), ("seg2.wav", second["start"], second["end"])]
    gap = round(first["end"] - first["start"] + LISTEN_PAUSE, 3)
    assert (stumble["listen_at"], slip["listen_at"]) == (0.0, gap)
    path = media_folder(approved) / "lines-to-check.mp3"
    assert path.exists()
    assert out["listening"] == {"file": "lines-to-check.mp3", "path": str(path), "pause": LISTEN_PAUSE,
                                "seconds": round(gap + second["end"] - second["start"], 3)}
    assert record["listening"] == {key: value for key, value in out["listening"].items() if key != "path"}
    report = narration_section(approved)
    assert f"lines-to-check.mp3 ({mmss(out['listening']['seconds'])}, in the Narration folder)" in report
    assert report.index("| Segment 4, line 1 |") < report.index("| Segment 2, line 2 |")
    assert f"| {mmss(gap)} | Segment 2, line 2 | {mmss(second['start'])} |" in report


def test_each_take_heard_on_its_own_is_kept_and_heard_again_only_when_fresh_or_changed(approved, narration_tools):
    lines = len(timed_lines(approved))
    first = drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, skip=("seg5.l6",)))
    os.utime(first, (first.stat().st_atime, first.stat().st_mtime - 60))
    drop(approved, narration_tools, "P001-pickups.m4a", Speech(start=2.0).say(text_of(approved, "seg5.l6")))
    made = approved.run("narration", "process", "P001").json()
    again = approved.run("narration", "process", "P001").json()
    heard = len(narration_tools.transcribed_alone)
    line = text_of(approved, "seg5.l6")
    drop(approved, narration_tools, "P001-pickups.m4a", Speech(start=2.0).say(line).say(line))  # recorded again
    changed = approved.run("narration", "process", "P001").json()
    after_change = len(narration_tools.transcribed_alone)
    fresh = approved.run("narration", "process", "P001", "--fresh").json()

    assert made["second_opinions"] == {"transcribed": lines, "reused": 0}
    assert again["second_opinions"] == {"transcribed": 0, "reused": lines} and heard == lines
    assert changed["second_opinions"] == {"transcribed": 1, "reused": lines - 1} and after_change == lines + 1
    assert fresh["second_opinions"] == {"transcribed": lines, "reused": 0}
    assert narration_record(approved)["second_opinions"] == fresh["second_opinions"]


# The spoken wording the creator can adopt, and speech no line holds (spec 39).

AD_LIB = "Plants really change everything about how a river bends."  # seg4.l1, one word added


def test_a_take_with_one_word_added_is_clean_and_its_spoken_wording_is_offered(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_with(approved, {"seg4.l1": AD_LIB}))

    out = approved.run("narration", "process", "P001").json()

    record = narration_record(approved)
    assert narrated_line(record, "seg4.l1")["take"]["clean"] is True
    [offer] = out["spoken_wording"]
    assert (offer["line"], offer["text"], offer["spoken"]) == ("seg4.l1", text_of(approved, "seg4.l1"), AD_LIB)
    assert offer["changes"] == [{"kind": "added", "script": "", "said": "really", "at": [1, 1]}]
    assert record["spoken_wording"] == out["spoken_wording"]
    report = narration_section(approved)
    assert "### Spoken wording you can adopt" in report
    assert ("| Segment 4, line 1 | Plants change everything about how a river bends. | "
            "Plants **really** change everything about how a river bends. |") in report
    assert "/adopt-wording P001 seg4.l1" in report


def test_the_report_says_in_plain_words_how_much_ad_libbing_a_take_allows(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))

    approved.run("narration", "process", "P001")

    report = narration_section(approved)
    assert "about 1 word in 10 added or left out" in report
    assert "at least 75% of its words" in report and "at most 25% more words than the line" in report


EXTRA = "That still surprises me every time I see it."  # said after seg4.l1, in no line of the script


def read_adding(workspace, after: str, extra: str, *, pause: float = Speech.BETWEEN_LINES) -> tuple[Speech, list[dict]]:
    """Every line read once, with `extra` said `pause` seconds after the line `after`; and its words."""
    speech = Speech()
    for item in timed_lines(workspace):
        speech.say(item["text"])
        if item["id"] == after:
            speech.t += pause - Speech.BETWEEN_LINES
            first = len(speech.words)
            speech.say(extra)
            said = speech.words[first:]
    return speech, said


def test_an_extra_sentence_between_lines_is_listed_as_said_but_not_scripted_and_not_cut_in(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))
    without = approved.run("narration", "process", "P001").json()
    speech, said = read_adding(approved, "seg4.l1", EXTRA)
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    out = approved.run("narration", "process", "P001").json()

    assert out["unscripted"] == [{"heard": EXTRA, "recording": "P001-narration.m4a", "start": said[0]["start"],
                                  "end": said[-1]["end"], "after": "seg4.l1", "before": "seg4.l2"}]
    assert narration_record(approved)["unscripted"] == out["unscripted"]
    assert out["segments"]["seg4"] == without["segments"]["seg4"]  # cut as if it was never said
    assert out["spoken_wording"] == [] and out["to_check"] == []
    report = narration_section(approved)
    assert "### Said but not scripted" in report
    assert f"| {EXTRA} | after Segment 4, line 1, before Segment 4, line 2 | P001-narration.m4a at {mmss(said[0]['start'])} |" in report
    assert "/reopen-script P001" in report


def test_a_false_start_or_a_word_or_two_between_lines_is_not_listed(approved, narration_tools):
    speech = Speech()
    for item in timed_lines(approved):
        if item["id"] == "seg3.l2":
            speech.say(item["text"], words=5)  # "The water on the outside" ... then starts again
        if item["id"] == "seg5.l1":
            speech.say("Okay, next.")
        speech.say(item["text"])
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    out = approved.run("narration", "process", "P001").json()

    assert out["unscripted"] == []
    assert "### Said but not scripted" not in narration_section(approved)


def test_words_said_right_after_a_line_without_a_pause_join_its_spoken_wording(approved, narration_tools):
    speech, said = read_adding(approved, "seg4.l1", "today.", pause=0.1)
    drop(approved, narration_tools, "P001-narration.m4a", speech)

    out = approved.run("narration", "process", "P001").json()

    [offer] = out["spoken_wording"]
    assert (offer["line"], offer["spoken"]) == ("seg4.l1", "Plants change everything about how a river bends today.")
    assert offer["changes"] == [{"kind": "added", "script": "", "said": "today", "at": [8, 8]}]
    assert out["unscripted"] == []


# Keeping each recording's words between runs (spec 49).


def test_a_second_run_on_the_same_recordings_reuses_their_words_without_whisperx(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))
    first = approved.run("narration", "process", "P001").json()
    transcribed = narration_record(approved)["recordings"][0]["transcribed"]

    second = approved.run("narration", "process", "P001").json()

    assert narration_tools.transcribed == ["P001-narration.m4a"]
    assert first["transcripts"] == {"P001-narration.m4a": "transcribed"}
    assert second["transcripts"] == {"P001-narration.m4a": f"reused from {transcribed[:10]}"}
    assert (second["segments"], second["hooks"], second["unclean"]) == (first["segments"], first["hooks"], [])
    recording = narration_record(approved)["recordings"][0]
    assert (recording["transcribed"], recording["reused"]) == (transcribed, True)
    assert f"| P001-narration.m4a | {mmss(recording['seconds'])} | reused from {transcribed[:10]} |" in (
        narration_section(approved))


def test_a_changed_recording_is_transcribed_again_and_the_others_are_reused(approved, narration_tools):
    first = drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, skip=("seg5.l6",)))
    os.utime(first, (first.stat().st_atime, first.stat().st_mtime - 60))
    drop(approved, narration_tools, "P001-pickups.m4a", Speech(start=2.0).say(text_of(approved, "seg5.l6")))
    approved.run("narration", "process", "P001").json()
    line = text_of(approved, "seg5.l6")
    drop(approved, narration_tools, "P001-pickups.m4a", Speech(start=2.0).say(line).say(line))  # recorded again

    out = approved.run("narration", "process", "P001").json()

    assert narration_tools.transcribed == ["P001-narration.m4a", "P001-pickups.m4a", "P001-pickups.m4a"]
    assert out["transcripts"]["P001-narration.m4a"].startswith("reused from ")
    assert out["transcripts"]["P001-pickups.m4a"] == "transcribed"
    assert narrated_line(narration_record(approved), "seg5.l6")["take"]["takes"] == 2


def test_another_model_misses_the_kept_words_and_each_model_keeps_its_own(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))
    approved.run("narration", "process", "P001").json()

    other = approved.run("narration", "process", "P001", "--model", "base.en").json()
    again = approved.run("narration", "process", "P001").json()

    assert narration_tools.models == ["small.en", "base.en"]
    assert other["transcripts"] == {"P001-narration.m4a": "transcribed"}
    assert again["transcripts"]["P001-narration.m4a"].startswith("reused from ")


def test_fresh_transcribes_every_recording_again_and_keeps_the_new_words(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved, skip=("seg5.l6",)))
    drop(approved, narration_tools, "P001-pickups.m4a", Speech(start=2.0).say(text_of(approved, "seg5.l6")))
    approved.run("narration", "process", "P001").json()
    narration_tools.hears("P001-pickups.m4a", Speech(start=2.0).say("Something else entirely.").words)

    fresh = approved.run("narration", "process", "P001", "--fresh").json()
    after = approved.run("narration", "process", "P001").json()

    assert sorted(narration_tools.transcribed) == sorted(["P001-narration.m4a", "P001-pickups.m4a"] * 2)
    assert fresh["transcripts"] == {"P001-narration.m4a": "transcribed", "P001-pickups.m4a": "transcribed"}
    assert [item["line"] for item in fresh["unmatched"]] == ["seg5.l6"]
    assert after["unmatched"] == fresh["unmatched"]  # the fresh words replaced the old ones


def test_a_take_already_checked_by_the_aligner_is_not_aligned_again_unless_fresh(approved, narration_tools):
    narration_tools.aligner_hears(text_of(approved, "seg4.l1"), 0.9)
    drop(approved, narration_tools, "P001-narration.m4a", read_with(approved, {"seg4.l1": MISHEARD}))
    approved.run("narration", "process", "P001").json()
    checked = list(narration_tools.aligned)

    approved.run("narration", "process", "P001").json()
    reused = list(narration_tools.aligned)
    approved.run("narration", "process", "P001", "--fresh").json()

    assert text_of(approved, "seg4.l1") in checked
    assert reused == checked
    take = narrated_line(narration_record(approved), "seg4.l1")["take"]
    assert (take["clean"], take["aligned"]) == (True, 0.9)
    assert narration_tools.aligned == checked + checked


def test_kept_words_that_cannot_be_read_are_transcribed_again(approved, narration_tools):
    drop(approved, narration_tools, "P001-narration.m4a", read_everything(approved))
    approved.run("narration", "process", "P001").json()
    kept = list((approved.media / "productions" / "P001" / "transcripts").glob("*.json"))
    for path in kept:
        path.write_text('{"schema": 1, "transcripts": [', encoding="utf-8")

    out = approved.run("narration", "process", "P001").json()

    assert len(kept) == 1
    assert narration_tools.transcribed == ["P001-narration.m4a", "P001-narration.m4a"]
    assert out["transcripts"] == {"P001-narration.m4a": "transcribed"} and out["unmatched"] == []
