"""What was heard against the script (spec 54): a kept take's words as heard in the whole
recording and on its own, each compared with its line. Examples are P001's real lines and what
Whisper heard in them on 2026-12-15. Then the spoken wording the creator can adopt (spec 39)."""

import pytest

from media_pipeline.stumbles import compare, describe, spoken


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
    ("It runs on a whole city of tunnels underground.", "It runs on a whole city of Eternals underground.",
     "It runs on a whole city of tunnels underground."),  # a sound-alike in one only
], ids=["sound-alike-each-time", "sound-alike-in-one"])
def test_whispers_own_mishearings_are_not_reported(text, in_recording, alone):
    assert found(text, in_recording, alone) is None


def test_a_sound_alike_both_transcriptions_agree_on_is_reported_as_words_that_differ():
    assert found("Every building's lowest floors would need sealing.",
                 "Every building's lowest floor would need ceiling.") == (
        "words differ", [("words differ", '"floors" heard as "floor"'), ("words differ", '"sealing" heard as "ceiling"')])
    assert found("The sea rises every year.", "The sea rose every year.") == (
        "words differ", [("words differ", '"rises" heard as "rose"')])


@pytest.mark.parametrize("text, in_recording, note", [
    ("Venice doesn't float; it stands on wooden piles.", "Venice doesn't float. He stands on wooden piles.",
     '"it" heard as "He" (heard only in the whole recording)'),
    ("Plants change everything about how a river bends.", "Plants change everything about how a river bends. you",
     'adds "you" at the end (heard only in the whole recording)'),
], ids=["small-word-swapped-in-one", "small-word-added-in-one"])
def test_a_small_word_only_one_transcription_heard_may_be_a_slip(text, in_recording, note):
    assert found(text, in_recording, text) == ("may have a slip", [("may have a slip", note)])


@pytest.mark.parametrize("text, in_recording, note", [
    ("The sea rose forty percent.", "The sea rose fourteen percent.", '"forty" heard as "fourteen"'),
    ("The sea rose 40% in a century.", "The sea rose 14% in a century.", '"40%" heard as "14%"'),
    ("Prices rose from 1856 on.", "Prices rose from 1800 on.", '"1856" heard as "1800"'),
    ("If the seas rise more than 1.8 meters, streets flood.", "If the seas rise more than one point meters, streets flood.",
     'leaves out "1.8"'),
], ids=["number-word", "digits", "year", "number-word-left-out"])
def test_a_number_both_transcriptions_heard_differently_from_the_script_is_a_stumble(text, in_recording, note):
    assert found(text, in_recording) == ("stumble", [("stumble", note)])


def test_a_number_only_one_transcription_changed_may_be_a_slip_never_a_sound_alike():
    assert found("The sea rose forty percent.", "The sea rose fourteen percent.", "The sea rose forty percent.") == (
        "may have a slip", [("may have a slip", '"forty" heard as "fourteen" (heard only in the whole recording)')])


@pytest.mark.parametrize("text, in_recording", [
    ("It lost about 110 million cubic meters of sediment.", "It lost about 110 million m3 of sediment."),
    ("It lost about 110 million cubic meters of sediment.", "It lost about 110 m3 of sediment."),
    ("It's the land sinking, about 1.6 millimeters a year.", "It's the land sinking. about 1.6 mm a year."),
    ("That's about 44,000 Olympic swimming pools.", "That's about forty-four thousand Olympic swimming pools."),
    ("They close it with giant mobile flood gates.", "They close it with giant mobile floodgates."),
    ("It takes the ocean's storms head-on.", "It takes the ocean's storms head on."),
    ("Here is what we don't know yet.", "Here's what we do not know yet."),
], ids=["unit", "unit-without-its-scale-word", "abbreviation", "number-in-words", "joined", "split", "contractions"])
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


# The spoken wording the creator can adopt (spec 39).


def said(text: str, in_recording: str, alone: str | None = None, **run_on):
    """The spoken wording of a kept take of `text`, heard as `in_recording` (and on its own as
    `alone`), as the Narration record keeps its differences."""
    finding = compare(text, in_recording.split(), (in_recording if alone is None else alone).split())
    return spoken(text, [] if finding is None else [d.as_record() for d in finding.differences], **run_on)


def test_a_word_both_transcriptions_heard_added_is_the_spoken_wording():
    wording = said("Plants change everything about how a river bends.",
                   "Plants really change everything about how a river bends.")

    assert wording.text == "Plants really change everything about how a river bends."
    assert wording.marked == "Plants **really** change everything about how a river bends."


@pytest.mark.parametrize("text, in_recording, text_said, marked", [
    ("Venice isn't living with the water.", "Venice isn't living with water.",
     "Venice isn't living with water.", "Venice isn't living with ~~the~~ water."),
    ("Venice is the same: half its water rise is sinking ground.",
     "Venice is the same, half of this water rise is sinking ground.",
     "Venice is the same: half of this water rise is sinking ground.",
     "Venice is the same: half ~~its~~ **of this** water rise is sinking ground."),
    ("Plants change everything about how a river bends.", "Plants change everything about how a river turns.",
     "Plants change everything about how a river turns.", "Plants change everything about how a river ~~bends~~ **turns**."),
    ("Here is what we don't know yet.", "Here is what we don't know.",
     "Here is what we don't know.", "Here is what we don't know ~~yet~~."),
    ("Plants change everything about how a river bends.", "Plants change everything about how a river bends today.",
     "Plants change everything about how a river bends today.",
     "Plants change everything about how a river bends **today**."),
    ("Plants change everything about how a river bends.", "Grasses change everything about how a river bends.",
     "Grasses change everything about how a river bends.",
     "~~Plants~~ **Grasses** change everything about how a river bends."),
    ("Venice isn't living with the water.", "isn't living with the water.",
     "Isn't living with the water.", "~~Venice~~ Isn't living with the water."),
], ids=["left-out", "changed-keeps-punctuation", "last-word-changed", "last-word-left-out", "added-at-the-end",
        "first-word-changed", "first-word-left-out"])
def test_the_spoken_wording_keeps_the_lines_punctuation_and_capital(text, in_recording, text_said, marked):
    wording = said(text, in_recording)

    assert (wording.text, wording.marked) == (text_said, marked)


@pytest.mark.parametrize("text, in_recording, alone", [
    ("So say Manhattan lets the sea in, and canals replace its avenues.",
     "So say Manhattan lets the sea in, and canals replace its av avenues.", None),  # a half-word
    ("It's like a tree root slowly splitting a sidewalk.", "It's like a tree root slowly splitting a a sidewalk.", None),
    ("That's about 44,000 Olympic swimming pools.", "That's about four 44,000 Olympic swimming pools.",
     "That's about 4, forty-four thousand Olympic swimming pools."),  # a number started twice
    ("It's built from steel and concrete, not wood and brick.",
     "It's built from steel and copper concrete, not wood and brick.",
     "It's built from steel and co concrete, not wood and brick."),  # each heard the restart its own way
    ("Plants change everything about how a river bends.", "Plants change everything about how a stream bends.",
     "Plants change everything about how a river bends."),  # heard only in the whole recording
    ("Plants change everything about how a river bends.", "Plants change everything about how a stream bends.",
     "Plants change everything about how a road bends."),  # heard differently by each
], ids=["half-word", "repeat", "number-restarted", "restart-heard-two-ways", "heard-by-one", "heard-differently"])
def test_restarts_and_what_only_one_transcription_heard_are_never_spoken_wording(text, in_recording, alone):
    assert said(text, in_recording, alone) is None


def test_of_a_take_with_a_restart_and_an_added_word_only_the_added_word_is_spoken_wording():
    wording = said("So say Manhattan lets the sea in, and canals replace its avenues.",
                   "So say Manhattan lets the sea right in, and canals replace its av avenues.")

    assert wording.text == "So say Manhattan lets the sea right in, and canals replace its avenues."
    assert wording.changes == [{"kind": "added", "script": "", "said": "right", "at": [6, 6]}]


def test_words_that_ran_on_from_the_take_join_the_spoken_wording_unless_they_restart_it():
    text = "Plants change everything about how a river bends."

    assert said(text, text, after="really.").text == "Plants change everything about how a river bends really."
    assert said(text, text, before="So,").marked == "**So** Plants change everything about how a river bends."
    assert said(text, text, after="bends,") is None  # the line's last word said again
    assert said(text, text, before="Pl") is None  # half of its first word
    assert said(text, text) is None


def test_a_sound_alike_both_heard_is_listed_but_never_spoken_wording():
    # Both transcriptions often mishear a word the same way ("Manhattan" as "Mahatma"): too unsure to adopt.
    assert said("Every building's lowest floors would need sealing.",
                "Every building's lowest floor would need ceiling.") is None


@pytest.mark.parametrize("text, in_recording, text_said", [
    ("Some bends moved hundreds of metres in ninety years.", "Some bends moved hundreds of metres in 95 years.",
     "Some bends moved hundreds of metres in 95 years."),
    ("The bank moved about 40 metres.", "The bank moved about 45 metres.", "The bank moved about 45 metres."),
    ("The bank moved about 45 metres.", "The bank moved about 46 metres.", "The bank moved about 46 metres."),
    ("The bank moved about 45 metres.", "The bank moved about 40 metres.", None),
], ids=["number-said-longer", "number-in-digits-longer", "number-changed", "number-said-shorter"])
def test_a_number_said_differently_is_replaced_whole_or_not_offered(text, in_recording, text_said):
    wording = said(text, in_recording)

    assert (wording.text if wording else None) == text_said
