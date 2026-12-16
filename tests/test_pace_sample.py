"""The Pace Sample: before the first Timed Script, the creator reads a short paragraph into
the Narration Drop as `pace-sample.*`, and `narration pace-sample` measures it the way
Narration measures a recording, so the first script is sized to the creator's own pace.

ffmpeg and WhisperX are faked at their doors (tests/fake_narration.py).
"""

import json

from media_pipeline.pace_sample import SENTENCES
from fake_narration import Speech
from narration_samples import approved_p001, drop, read_everything, research_p002


def read_sample(speech: Speech | None = None) -> Speech:
    """The creator reads every sentence of the sample paragraph once, in order."""
    speech = speech or Speech()
    for sentence in SENTENCES:
        speech.say(sentence)
    return speech


def speaking_pace(workspace) -> dict:
    return json.loads((workspace.content / "speaking-pace.json").read_text(encoding="utf-8"))


def test_a_pace_sample_in_the_narration_drop_sets_the_speaking_pace(workspace, narration_tools):
    drop(workspace, narration_tools, "pace-sample.m4a", read_sample())

    out = workspace.run("narration", "pace-sample").json()

    # 135 words in 10 sentences. Each sentence of n words takes 0.4 (n + 1) s with its room tone: 58 s.
    pace = speaking_pace(workspace)
    assert (pace["words_per_minute"], pace["words"], pace["seconds"]) == (139.7, 135, 58.0)
    assert (out["words_per_minute"], out["used_for_estimates"]) == (139.7, 139.7)
    assert (out["measured"], out["recording"], out["transcript"]) == (True, "pace-sample.m4a", "transcribed")


def test_the_sample_counts_pauses_the_way_narration_does(workspace, narration_tools):
    speech = Speech()
    speech.say(SENTENCES[0], pause_after=3, pause=2.0)  # a 2.1 s silence inside a sentence keeps 0.35 s
    for sentence in SENTENCES[1:5]:
        speech.say(sentence)
    speech.wait(5.0)  # a long silence between sentences is not counted at all
    for sentence in SENTENCES[5:]:
        speech.say(sentence)
    drop(workspace, narration_tools, "pace-sample.wav", speech)

    out = workspace.run("narration", "pace-sample").json()

    # 58 s as above, plus the 0.25 s the shortened pause keeps beyond a normal 0.1 s gap.
    assert (out["seconds"], out["words_per_minute"]) == (58.25, 139.1)


def test_the_sample_times_timed_scripts_until_a_narration_is_measured(workspace, openalex, narration_tools):
    approved_p001(workspace, openalex)
    research_p002(workspace)
    drop(workspace, narration_tools, "pace-sample.m4a", read_sample())
    workspace.run("narration", "pace-sample").json()

    plan = workspace.run("script", "prepare", "P002").json()

    assert (plan["pace"]["words_per_minute"], plan["pace"]["measured"]) == (139.7, True)
    assert "Pace Sample" in plan["pace"]["from"] and "warning" not in plan["pace"]

    # P001 read slowly: 95.2 words/min (see test_narration). From now on the Narration's pace is used.
    drop(workspace, narration_tools, "P001-narration.m4a", read_everything(workspace, Speech(word=0.5)))
    assert workspace.run("narration", "process", "P001").json()["pace"]["used_for_estimates"] == 95.2
    plan = workspace.run("script", "prepare", "P002").json()
    assert plan["pace"]["words_per_minute"] == 95.2 and "Narration of P001" in plan["pace"]["from"]
    assert speaking_pace(workspace)["sample"]["words_per_minute"] == 139.7  # kept, no longer used
    again = workspace.run("narration", "pace-sample").json()
    assert again["used_for_estimates"] == 95.2 and again["transcript"].startswith("reused from ")


def test_a_recording_with_too_little_of_the_paragraph_is_refused(workspace, narration_tools):
    speech = Speech()
    for sentence in SENTENCES[:4]:
        speech.say(sentence)
    speech.say("This is something else entirely, read by mistake into the sample.")
    drop(workspace, narration_tools, "pace-sample.m4a", speech)

    result = workspace.run("narration", "pace-sample")

    assert result.exit_code == 1
    assert "4 of the 10 sentences" in result.err and "pace-sample.md" in result.err
    assert "Nothing written." in result.err
    assert not (workspace.content / "speaking-pace.json").exists()


def test_a_sample_read_at_an_implausible_pace_is_refused(workspace, narration_tools):
    drop(workspace, narration_tools, "pace-sample.m4a", read_sample(Speech(word=1.5, gap=0.3)))

    result = workspace.run("narration", "pace-sample")

    assert result.exit_code == 1
    assert "33.1 words/min" in result.err and "60 to 300" in result.err and "Nothing written." in result.err
    assert not (workspace.content / "speaking-pace.json").exists()


def test_narration_list_shows_a_pace_sample_until_it_is_measured(workspace, narration_tools):
    assert workspace.run("narration", "list").json()["pace_sample"] is None
    drop(workspace, narration_tools, "pace-sample.m4a", read_sample())

    before = workspace.run("narration", "list").json()["pace_sample"]
    workspace.run("narration", "pace-sample").json()
    after = workspace.run("narration", "list").json()["pace_sample"]

    assert before == {"recording": "pace-sample.m4a", "new": True}
    assert after == {"recording": "pace-sample.m4a", "new": False}


def test_without_a_sample_it_writes_the_paragraph_to_read_and_measures_nothing(workspace, narration_tools):
    out = workspace.run("narration", "pace-sample").json()

    sheet = workspace.content / "pace-sample.md"
    drop_folder = workspace.media / "narration-drop"
    assert (out["measured"], out["sheet"], out["drop"]) == (False, str(sheet), str(drop_folder))
    text = sheet.read_text(encoding="utf-8")
    assert all(sentence in text for sentence in SENTENCES)
    assert str(drop_folder) in text and "`pace-sample.m4a`" in text
    assert drop_folder.is_dir()
    assert not (workspace.content / "speaking-pace.json").exists()
    assert narration_tools.transcribed == []
