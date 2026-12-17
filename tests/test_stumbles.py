"""What was heard against the script (spec 54): a kept take's words as heard in the whole
recording and on its own, each compared with its line. Examples are P001's real lines and what
Whisper heard in them on 2026-12-15."""

import pytest

from media_pipeline.stumbles import compare, describe


def found(text: str, in_recording: str, alone: str | None = None) -> tuple[str, list[tuple[str, str]]] | None:
    """The line's group, and each difference's group and description."""
    finding = compare(text, in_recording.split(), (in_recording if alone is None else alone).split())
    return None if finding is None else (finding.group, [(d.group, describe(d)) for d in finding.differences])


def test_a_half_word_both_heard_is_a_stumble():
    assert found("So say Manhattan lets the sea in, and canals replace its avenues.",
                 "So say Manhattan lets the sea in, and canals replace its av avenues.") == (
        "stumble", [("stumble", 'adds "av" before "avenues"')])


def test_a_word_said_twice_is_a_stumble_even_a_small_one():
    assert found("It's like a tree root slowly splitting a sidewalk.",
                 "It's like a tree root slowly splitting a a sidewalk.") == (
        "stumble", [("stumble", 'adds "a" before "sidewalk"')])


def test_a_restart_both_heard_in_their_own_words_is_a_stumble():
    assert found("It's built from steel and concrete, not wood and brick.",
                 "It's built from steel and copper concrete, not wood and brick.",
                 "It's built from steel and co concrete, not wood and brick.") == (
        "stumble", [("stumble", 'adds "copper" in the recording and "co" on its own, before "concrete"')])


def test_a_number_said_twice_is_a_stumble_however_whisper_writes_it():
    assert found("That's about 44,000 Olympic swimming pools.",
                 "That's about four 44,000 Olympic swimming pools.",
                 "That's about 4, forty-four thousand Olympic swimming pools.") == (
        "stumble", [("stumble", 'adds "four" before "44,000"')])


@pytest.mark.parametrize("text, in_recording, note", [
    ("But wait, Venice, Italy, sits in a lagoon.", "But wait! Venice in Italy sits in a lagoon.",
     'adds "in" before "Italy"'),
    ("Venice isn't living with the water.", "Venice isn't living with water.", 'leaves out "the"'),
    ("Venice is the same: half its water rise is sinking ground.",
     "Venice is the same, half of this water rise is sinking ground.", '"its" heard as "of this"'),
], ids=["small-word-added", "word-left-out", "words-changed"])
def test_other_differences_both_heard_are_words_that_differ(text, in_recording, note):
    assert found(text, in_recording) == ("words differ", [("words differ", note)])


def test_a_difference_only_one_transcription_heard_may_be_a_slip():
    assert found("Its water has risen about 2.5 millimeters a year for 150 years.",
                 "Its water has risen above. about 2.5 millimeters a year for 150 years.",
                 "Its water has risen about 2.5 mm a year for 150 years.") == (
        "may have a slip", [("may have a slip", 'adds "above" before "about" (heard only in the whole recording)')])


def test_a_place_each_heard_differently_and_not_alike_may_be_a_slip():
    assert found("Plants change everything about how a river bends.",
                 "Plants change everything about how a stream bends.",
                 "Plants change everything about how a road bends.") == (
        "may have a slip",
        [("may have a slip", '"river" heard as "stream" in the recording and as "road" on its own')])


def test_of_a_run_of_changed_words_only_the_ones_that_dont_sound_alike_may_be_slips():
    assert found("Our best guess is it would cost Manhattan its steel.",
                 "Our best guess is it will cost Manhattan its steel.",
                 "Our best guess is it would cost Manhattan its steel.") == (
        "may have a slip", [("may have a slip", '"would" heard as "will" (heard only in the whole recording)')])


@pytest.mark.parametrize("text, in_recording, alone", [
    ("It runs on a whole city of tunnels underground.", "It runs on a whole city of Eternals underground.",
     "It runs on a whole city of Turnos underground."),  # a sound-alike, heard differently each time
    ("Every building's lowest floors would need sealing.", "Every building's lowest floor would need ceiling.",
     "Every building's lowest floor would need ceiling."),  # sound-alikes, heard the same way both times
    ("It runs on a whole city of tunnels underground.", "It runs on a whole city of Eternals underground.",
     "It runs on a whole city of tunnels underground."),  # a sound-alike in one only
    ("Venice doesn't float; it stands on wooden piles.", "Venice doesn't float. He stands on wooden piles.",
     "Venice doesn't float; it stands on wooden piles."),  # small words swapped in one
    ("Plants change everything about how a river bends.", "Plants change everything about how a river bends. you",
     "Plants change everything about how a river bends."),  # a small word Whisper added in one
], ids=["sound-alike-each-time", "sound-alike-both-times", "sound-alike-in-one", "small-word-swapped-in-one", "small-word-added-in-one"])
def test_whispers_own_mishearings_are_not_reported(text, in_recording, alone):
    assert found(text, in_recording, alone) is None


@pytest.mark.parametrize("text, in_recording", [
    ("It lost about 110 million cubic meters of sediment.", "It lost about 110 million m3 of sediment."),
    ("It's the land sinking, about 1.6 millimeters a year.", "It's the land sinking. about 1.6 mm a year."),
    ("That's about 44,000 Olympic swimming pools.", "That's about forty-four thousand Olympic swimming pools."),
    ("They close it with giant mobile flood gates.", "They close it with giant mobile floodgates."),
    ("It takes the ocean's storms head-on.", "It takes the ocean's storms head on."),
    ("Here is what we don't know yet.", "Here's what we do not know yet."),
], ids=["unit", "abbreviation", "number-in-words", "joined", "split", "contractions"])
def test_whispers_own_spellings_are_no_difference(text, in_recording):
    assert found(text, in_recording) is None


def test_a_line_takes_its_worst_difference_and_records_where_each_is():
    finding = compare(
        "But wait, Venice, Italy, sits in a lagoon, with canals for streets.",
        "But wait! Venice in Italy sits in a lagoon. with the canals for for streets.".split(),
        "But wait, Venice in Italy sits in a lagoon with the canals for for streets.".split(),
    )

    assert finding.group == "stumble"
    assert [d.as_record() for d in finding.differences] == [
        {"kind": "added", "script": "", "at": [3, 3], "heard": "in", "heard_alone": "in", "heard_in": "both",
         "group": "words differ"},
        {"kind": "added", "script": "", "at": [9, 9], "heard": "the", "heard_alone": "the", "heard_in": "both",
         "group": "words differ"},
        {"kind": "added", "script": "", "at": [11, 11], "heard": "for", "heard_alone": "for", "heard_in": "both",
         "group": "stumble"},  # the second "for", said before "streets"
    ]
