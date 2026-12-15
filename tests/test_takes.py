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
