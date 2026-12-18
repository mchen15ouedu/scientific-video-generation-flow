"""Takes: matching a line to the words WhisperX heard, by its words or by how it sounds (spec 43).

The Narration stage's tests cover takes through `narration process`; these pin the
spoken forms and the sound-alike rules on their own.
"""

from media_pipeline import takes
from media_pipeline.takes import Heard


def heard(text: str, recording: int = 0, start: float = 0.0, score: float = 0.95) -> list[Heard]:
    words, t = [], start
    for word in text.split():
        words.append(Heard(recording, word, round(t, 3), round(t + 0.3, 3), score))
        t += 0.4
    return words


TEN = "alpha bravo charlie delta echo foxtrot golf hotel india juliet"  # a 10-word line


def test_the_allowance_says_in_plain_words_what_the_matcher_checks():
    text = takes.allowance()

    assert "up to 1 word in 10 added or left out" in text
    assert "1 word in 10 the transcription is unsure of" in text and "1 word in 4 heard as another word" in text
    assert "a 10-word line said in 10 words needs 8 words in common" in text
    assert "80% to 125% of the line's words" in text


def test_the_allowance_example_holds_against_the_matcher():
    def take(said: str):
        choice = takes.choose([("l1", TEN)], heard(said))["l1"]
        return None if choice is None else choice.take

    assert take(TEN.replace("bravo charlie", "zulu yankee")) is not None  # 8 words in common: found
    assert take(TEN.replace("bravo charlie delta", "zulu yankee xray")) is None  # 7: not found
    assert take(TEN.replace("echo", "echo whiskey")).clean is True  # 1 word in 10 added
    assert take(TEN.replace("echo", "echo whiskey kilo")).clean is False  # 2


def test_money_percentages_and_units_are_spelled_the_way_they_are_spoken():
    assert takes.spoken_letters(["about", "$5", "billion."]) == ["about", "5", "billiondollars"]
    assert takes.spoken_letters(["$40,"]) == ["40dollars"]
    assert takes.spoken_letters(["7%", "of"]) == ["7percent", "of"]
    assert takes.spoken_letters(["1.6", "mm"]) == ["16", "millimeters"]


def test_a_joined_word_is_one_misheard_word_not_a_word_left_out():
    line = "With giant mobile flood gates."
    chosen = takes.choose([("l1", line)], heard("with giant mobile floodgates."))

    take = chosen["l1"].take
    assert (take.found_by, take.clean) == ("sound", True)


def test_a_short_line_whisper_wrote_as_twice_the_words_is_found_by_sound():
    lines = [("l1", "What goes first?"), ("l2", "Everything underground.")]
    chosen = takes.choose(lines, heard("What goes first? everything on the ground."))

    take = chosen["l2"].take
    assert (take.found_by, take.first, take.last) == ("sound", 3, 6)


def test_spoken_money_matches_the_written_amount():
    line = "It cost the transit system about 5 billion dollars."
    chosen = takes.choose([("l1", line)], heard("It cost the transit system about $5 billion."))

    assert chosen["l1"].take.clean is True


def test_words_another_line_claimed_are_never_taken_by_sound():
    lines = [("l1", "The tide gauge has measured the water since 1856."),
             ("l2", "The tide gauge has measured the water since 1857.")]
    chosen = takes.choose(lines, heard("The tide gauge has measured the water since 1856."))

    assert chosen["l1"] is not None and chosen["l2"] is None


def test_the_aligner_is_asked_only_about_takes_whose_faults_are_whispers():
    asked = []

    def verify(spans):
        asked.extend(text for _, text, _, _ in spans)
        return [[(word, 0.9) for word in text.split()] for _, text, _, _ in spans]

    lines = [("misheard", "Plants change everything about how a river bends."),
             ("skipped", "Water runs fastest on the outside of a bend, so it wears that bank away."),
             ("clean", "Slow water drops its sand.")]
    words = (heard("Pants chain every thing a bout how a liver bends.")
             + heard("Water runs fastest on the outside so it wears away.", start=20.0)
             + heard("Slow water drops its sand.", start=40.0))
    chosen = takes.choose(lines, words, verify=verify)

    assert asked == ["Plants change everything about how a river bends."]
    assert chosen["misheard"].take.clean is True and chosen["misheard"].take.aligned == 0.9
    assert chosen["skipped"].take.clean is False
    assert chosen["clean"].take.clean is True


ENTRANCES = "Subway and tunnel entrances, nearly all the wastewater plants and most power plants sit along the waterfront."


def test_a_misheard_opening_after_a_full_stop_and_a_pause_stays_in_the_take():
    words = heard("Subway internal entrance.") + heard(
        "nearly all the wastewater plants. and most power plants sit along the waterfront.", start=3.0)
    take = takes.choose([("l1", ENTRANCES)], words)["l1"].take

    assert (take.first, take.last, take.missing) == (0, len(words) - 1, (0, 0))


def test_a_hook_read_with_a_full_stop_for_its_semicolon_is_kept_whole():
    line = "Venice doesn't float; it stands on a forest of wooden piles."
    words = heard("Venice doesn't float.") + heard("It stands on a forest of wooden piles.", start=2.0)
    take = takes.choose([("hook", line)], words)["hook"].take

    assert (take.first, take.missing) == (0, (0, 0))


def test_a_hook_that_opens_with_a_segment_lines_words_keeps_them():
    lines = [("seg3.l2", "Venice doesn't float."),
             ("short1.hook", "Venice doesn't float; it stands on a forest of wooden piles.")]
    words = heard("Venice doesn't flow.") + heard("Venice doesn't float. It stands on a forest of wooden piles.",
                                                   recording=1, start=10.0)
    chosen = takes.choose(lines, words)

    hook, line = chosen["short1.hook"].take, chosen["seg3.l2"].take
    assert (hook.first, hook.last) == (3, len(words) - 1)
    assert (line.first, line.last) == (0, 2)  # its own reading, "Venice doesn't flow."


def test_a_misheard_ending_after_a_pause_stays_in_the_take():
    line = "Its peak beat the old record there by four feet."
    words = heard("Its peak beat the old record there") + heard("buy for feat.", start=3.5)
    take = takes.choose([("l1", line)], words)["l1"].take

    assert (take.last, take.missing) == (len(words) - 1, (0, 0))


def test_spoken_money_at_the_end_of_a_line_is_not_reported_missing():
    line = "The city plans to raise it, for about 7 billion dollars."
    take = takes.choose([("l1", line)], heard("The city plans to raise it, for about $7 billion."))["l1"].take

    assert take.missing == (0, 0)


def test_a_line_read_without_its_opening_words_says_which_are_missing():
    words = heard("below the waterline.") + heard(
        "nearly all the wastewater plants and most power plants sit along the waterfront.", start=3.0)
    take = takes.choose([("l1", ENTRANCES)], words)["l1"].take

    assert (take.first, take.missing, take.clean) == (3, (4, 0), False)


def test_digits_are_left_out_of_the_aligners_score():
    mean, as_written = takes.aligned([("about", 0.8), ("1.6", 0.0), ("millimeters", 0.75), ("2100", None)])

    assert round(mean, 3) == 0.775 and as_written is True


def test_closest_finds_the_heard_words_that_sound_most_like_a_line_whoever_claimed_them():
    words = heard("What goes first? Everything underground. The city is an iceberg.")
    found = takes.closest("Our conjecture: everything underground.", words)

    assert found is not None
    ratio, first, last = found
    assert "Everything" in " ".join(w.text for w in words[first : last + 1]) and ratio >= 0.5


# Spec 51: a take ends where the voice ends. Whisper squeezes the words after a number into a
# fraction of a second, so its word times end a take early; the aligner, given the line with its
# numbers spelled out, places them where they were said.


def test_numbers_are_spelled_out_for_the_aligner():
    assert takes.spoken_text("about 1.6 millimeters a year.") == "about one point six millimeters a year."
    assert takes.spoken_text("enough mud to fill 44,000 swimming pools.") == "enough mud to fill forty four thousand swimming pools."
    assert takes.spoken_text("for about $7 billion.") == "for about seven billion dollars."
    assert takes.spoken_text("since 1856, by 2100, in 2005") == "since eighteen fifty six, by twenty one hundred, in two thousand five"
    assert takes.spoken_text("7% of 248 days, 4.5 to 5.5 meters, for 150 years") == (
        "seven percent of two hundred forty eight days, four point five to five point five meters, for one hundred fifty years")
    assert takes.spoken_text("$40, 15 closures") == "forty dollars, fifteen closures"


SINKING = "It's the land sinking, about 1.6 millimeters a year."


def squeezed_sinking(start: float = 0.0) -> list[Heard]:
    """Whisper's words for SINKING: "1.6 mm a year." squeezed into 0.6 s, though they took 2.7 s."""
    times = [("It's", 0.0, 0.2), ("the", 0.4, 0.5), ("land", 0.6, 1.1), ("sinking,", 1.2, 1.7),
             ("about", 2.4, 2.6), ("1.6", 2.65, 2.7), ("mm", 2.9, 3.0), ("a", 3.02, 3.04), ("year.", 3.1, 3.3)]
    return [Heard(0, text, start + s, start + e, 0.9) for text, s, e in times]


def placing(at: dict[str, tuple[float, float, float]]):
    """An aligner that places a line's spelled-out words at `at` (word -> start, end, score), and
    any other word just after the one before it."""
    asked = []

    def verify(spans):
        asked.extend(spans)
        out = []
        for _, text, start, end in spans:
            words, t = [], start
            for word in text.split():
                s, e, score = at.get(word.strip(".,;:"), (t, t + 0.05, 0.9))
                words.append((word, score, s, e))
                t = e
            out.append(words)
        return out

    return verify, asked


def test_a_take_ends_where_the_aligner_places_its_last_word_not_where_whisper_squeezed_it():
    verify, asked = placing({"It's": (0.0, 0.2, 0.9), "six": (3.7, 4.0, 0.85),
                             "millimeters": (4.1, 4.7, 0.7), "a": (4.9, 5.0, 0.7), "year": (5.1, 5.6, 0.85)})
    take = takes.choose([("l1", SINKING)], squeezed_sinking(), verify=verify)["l1"].take

    assert asked[0][1] == "It's the land sinking, about one point six millimeters a year."
    assert asked[1][3] > 5.6  # the span for its end reaches past Whisper's last word
    assert (take.until, take.since, take.missing, take.clean) == (5.6, None, (0, 0), True)


def test_an_unsure_last_word_never_moves_the_take():
    verify, _ = placing({"year": (5.1, 5.6, 0.3)})
    take = takes.choose([("l1", SINKING)], squeezed_sinking(), verify=verify)["l1"].take

    assert take.until is None


def test_a_line_without_numbers_or_neighbours_is_not_retimed():
    verify, asked = placing({})
    takes.choose([("l1", "Slow water drops its sand.")], heard("Slow water drops its sand."), verify=verify)

    assert asked == []


def test_a_take_never_reaches_into_the_next_lines_words():
    lines = [("l1", SINKING), ("l2", "So it's not just the sea coming up.")]
    words = squeezed_sinking() + heard("So it's not just the sea coming up.", start=3.5)
    verify, _ = placing({"year": (5.1, 5.6, 0.85)})  # a confused aligner: the next line starts at 3.5
    chosen = takes.choose(lines, words, verify=verify)

    first = chosen["l1"].take
    assert first.until == 3.5 and first.cut_short is True and first.clean is False
    assert chosen["l2"].take.first == len(squeezed_sinking())


AVENUES = "So say Manhattan lets the sea in, and canals replace its avenues."


def test_the_lines_last_word_heard_just_after_the_take_joins_it():
    words = heard("So say Manhattan lets the sea in. and the canal replaced is") + heard("Avant Avenues.", start=4.85)
    verify, _ = placing({"So": (0.0, 0.3, 0.9), "avenues": (5.25, 5.55, 0.9)})
    take = takes.choose([("l1", AVENUES)], words, verify=verify)["l1"].take

    assert take.last == len(words) - 1  # "Avant Avenues." are in the take now, stumble and all
    assert take.until is None  # the heard word "Avenues." already ends where the aligner put it


# Spec 55: a retake is found even when Whisper writes its numbers and units its own way. P001's
# seg3.l9, as Whisper heard it in two recordings (word, start, end, score), 2026-12-15.

SEDIMENT = "Between 1927 and 2002 it lost about 110 million cubic meters of sediment."
OLDER = [("Between", 71.162, 71.623, 0.899), ("1927", 71.643, 71.784, 0.996), ("and", 73.75, 73.831, 0.962),
         ("2002,", 73.851, 73.952, 0.938), ("it", 73.972, 74.013, 0.5), ("lost", 74.033, 74.174, 0.392),
         ("about", 74.214, 74.396, 0.52), ("110", 76.693, 77.074, 0.702), ("millimeters", 77.615, 78.757, 0.835),
         ("of", 78.837, 78.937, 0.77), ("sediment.", 79.017, 79.478, 0.967)]
# The retake: "110 million cubic meters of sediment" heard as "110 m3 of celsius", squeezed to end
# at 17.3 s, though the voice runs until about 19.3 s.
NEWER = [("between", 11.208, 11.65, 0.936), ("1927", 11.671, 11.751, 0.706), ("and", 11.791, 11.892, 0.556),
         ("2002.", 11.912, 12.012, 0.906), ("It", 15.55, 15.61, 0.304), ("lost", 15.65, 15.932, 0.901),
         ("about", 15.992, 16.354, 0.807), ("110", 16.434, 16.756, 0.663), ("m3", 16.796, 16.836, 0.398),
         ("of", 16.856, 16.896, 0.0), ("celsius.", 16.997, 17.318, 0.389)]


def test_cubic_and_square_units_are_spelled_the_way_they_are_spoken():
    assert takes.spoken_letters(["110", "m3"]) == ["110", "cubicmeters"]
    assert takes.spoken_letters(["110", "m³."]) == ["110", "cubicmeters"]
    assert takes.spoken_letters(["40", "m2,"]) == ["40", "squaremeters"]
    assert takes.spoken_letters(["40", "m²"]) == ["40", "squaremeters"]
    assert takes.spoken_letters(["5", "km2"]) == ["5", "squarekilometers"]
    assert takes.spoken_letters(["5", "km²"]) == ["5", "squarekilometers"]


def test_a_number_and_unit_without_its_scale_word_is_misheard_not_words_left_out():
    line = "It lost about 110 million cubic meters of sediment."
    take = takes.choose([("l1", line)], heard("It lost about 110 m3 of sediment."))["l1"].take

    assert (take.clean, take.missing) == (True, (0, 0))


def reading(voices: dict[int, tuple[float, float]], unsure: set[str]):
    """An aligner for recordings whose voice runs from `voices[recording]` = (start, end). It
    spreads a line's words evenly over the voice inside the span: surely (0.75, the `unsure` words
    0.45) when the span holds the whole reading, unsurely (0.3) when the span cuts it off."""
    asked = []

    def verify(spans):
        asked.extend(spans)
        out = []
        for recording, text, start, end in spans:
            voice_start, voice_end = voices[recording]
            whole = start <= voice_start + 0.1 and end >= voice_end - 0.1
            first, last = max(start, voice_start), min(end, voice_end)
            words = text.split()
            step = (last - first) / len(words)
            out.append([(word, (0.45 if word.strip(".,").lower() in unsure else 0.75) if whole else 0.3,
                         round(first + k * step, 3), round(first + (k + 1) * step, 3))
                        for k, word in enumerate(words)])
        return out

    return verify, asked


def test_a_newer_take_heard_as_m3_with_its_end_squeezed_replaces_an_older_clean_take():
    words = [Heard(0, *word) for word in OLDER] + [Heard(1, *word) for word in NEWER]
    verify, _ = reading({0: (71.162, 79.478), 1: (11.208, 19.3)}, unsure={"it", "one"})
    choice = takes.choose([("seg3.l9", SEDIMENT)], words, verify=verify)["seg3.l9"]

    take = choice.take
    assert choice.takes == 2
    assert words[take.first].recording == 1 and (take.first, take.last) == (len(OLDER), len(words) - 1)
    # Checked over 11.2 to 19.3 s: 17 of the 19 spelled-out words at 0.75, "it" and "one" at 0.45.
    assert (take.clean, take.until, take.aligned) == (True, 19.3, 0.718)


def test_the_words_compared_are_lower_case_letters_and_digits_with_punctuation_and_dashes_left_out():
    assert takes.words_of("Don't stop - 40%, OK?") == ["dont", "stop", "40", "ok"]
