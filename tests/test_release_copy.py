"""The Package stage's Release copy (spec 57): `package copy P### <prose>` writes a ready-to-paste
title and description with hashtags for the Master and each Short, one text file per video to paste
from (descriptions/master.txt, short1.txt, ...: TITLE, then DESCRIPTION), lists them in the Production Doc's `## Release copy`,
and records them in release-copy.json. Claude writes only the prose (each lead and the hashtags); the CLI
builds the rest from the records (chapters, Sources, music credit, the way to the Master) and
checks YouTube's and Instagram's limits before writing.

The render stage is driven through the CLI, with Remotion and ffmpeg faked at their doors
(tests/fake_render.py), so the Master and Shorts records are the real ones.
"""

import json
from pathlib import Path

import pytest
from fake_narration import Speech, write_silent_wav
from master_samples import drop_music, narrated_p001
from research_samples import valid_brief
from samples import doc_of, sections

# The credit Incompetech asks for, as spec 45 writes it.
CREDIT = (
    '"Floating Cities" Kevin MacLeod (incompetech.com) / Licensed under Creative Commons: '
    "By Attribution 4.0 / http://creativecommons.org/licenses/by/4.0/"
)
LICENSE = ["--source", "incompetech", "--title", "Floating Cities", "--artist", "Kevin MacLeod",
           "--license", "CC BY 4.0", "--license-url", "http://creativecommons.org/licenses/by/4.0/"]


def prose() -> dict:
    """Claude's prose for the sample P001 (Why do rivers meander?): each lead and the hashtags."""
    return {
        "master": {
            "lead": "You'd think a river bends to get around rocks in its way. It doesn't: every bend grows on its own.",
            "hashtags": ["#Rivers", "#Meanders", "#EarthScience"],
        },
        "shorts": [
            {"id": "short1", "lead": "Rivers almost never run straight. The reason is hiding in every bend.",
             "hashtags": ["#Rivers", "#Meanders", "#Shorts"]},
            {"id": "short2", "lead": "Plants can slow a wandering river about tenfold. How?",
             "hashtags": ["#Rivers", "#Plants", "#Erosion", "#Shorts"]},
            {"id": "short3", "lead": "How does a river cut off its own loop and leave a lake behind?",
             "hashtags": ["#OxbowLake", "#Rivers", "#Shorts"]},
        ],
    }


@pytest.fixture
def rendered(workspace, openalex, narration_tools, render_tools):
    """P001 has its Master and 3 Shorts rendered, with the Incompetech track's license recorded."""
    return render_p001(workspace, openalex, narration_tools)


def render_p001(workspace, openalex, narration_tools, speech: Speech | None = None):
    """Render P001's Master and Shorts from a reading of every line (`speech` sets its pace)."""
    narrated_p001(workspace, openalex, narration_tools, speech)
    track = workspace.media / "music-candidates" / "Floating Cities.mp3"
    write_silent_wav(track, 2.0)
    for args in (("render", "music", "P001", str(track), *LICENSE), ("render", "master", "P001"),
                 ("render", "shorts", "P001")):
        result = workspace.run(*args)
        assert result.exit_code == 0, result.err
    return workspace


def write_prose(workspace, value: dict) -> str:
    path = workspace.root / "release-copy-prose.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def package(workspace, value: dict | None = None, *options: str):
    return workspace.run("package", "copy", "P001", write_prose(workspace, prose() if value is None else value), *options)


def record(workspace) -> dict:
    return json.loads((workspace.content / "productions" / "P001" / "release-copy.json").read_text(encoding="utf-8"))


def description(workspace, video: str) -> str:
    return next(v["description"] for v in record(workspace)["videos"] if v["id"] == video)


def video_file(workspace, video: str) -> Path:
    """The video's one text file: its title, then its description."""
    return workspace.content / "productions" / "P001" / "descriptions" / f"{video}.txt"


def title(workspace, video: str) -> str:
    return next(v["title"] for v in record(workspace)["videos"] if v["id"] == video)


def file_text(title: str, description: str) -> str:
    return f"TITLE\n{title}\n\nDESCRIPTION\n{description}"


def test_the_masters_description_has_the_lead_chapters_every_source_the_music_credit_and_hashtags_in_order(rendered):
    out = package(rendered).json()

    text = description(rendered, "master")
    lead = prose()["master"]["lead"]
    chapters = json.loads((rendered.content / "productions" / "P001" / "master.json").read_text(encoding="utf-8"))
    sources = valid_brief()["sources"]
    assert text.startswith(lead + "\n")
    assert "\n0:00 Why do rivers bend?\n" in text
    for chapter in chapters["chapters"][1:]:
        assert f" {chapter['title']}\n" in text
    assert "1. Ruiz, A. & Ito, B. (2020). Meander migration rates in alluvial rivers. Earth Surface Dynamics. " \
           "https://doi.org/10.5194/esurf-8-1-2020" in text
    assert "4. U.S. Geological Survey (2019). How rivers bend. Fact Sheet 2019-3001. https://pubs.usgs.gov/fs/2019/3001/" in text
    assert all(source["citation"] in text for source in sources)
    assert text.rstrip().endswith("#Rivers #Meanders #EarthScience")
    places = [text.index(part) for part in (lead, "0:00 Why do rivers bend?", "1. Ruiz", "5. U.S. Geological Survey",
                                             CREDIT, "#Rivers #Meanders")]
    assert places == sorted(places)
    assert out["code"] == "P001" and [v["id"] for v in out["videos"]] == ["master", "short1", "short2", "short3"]


def test_each_shorts_description_points_to_the_master_lists_its_own_sources_and_carries_the_music_credit(rendered):
    package(rendered).json()

    cited = {"short1": "1, 4", "short2": "1, 3", "short3": "1, 2, 5"}  # each Short's own Sources card, numbered as on it
    for short in prose()["shorts"]:
        text = description(rendered, short["id"])
        assert text.startswith(short["lead"] + "\n")
        assert "\nFull answer: Why do rivers meander? ▶ " in text  # the Question, until ticket 16 gives titles
        assert f"\nSources {cited[short['id']]}, with links in the full video's description\n" in text
        assert f"\nMusic: {CREDIT}\n" in text
        assert text.rstrip().endswith(" ".join(short["hashtags"]))
        places = [text.index(part) for part in (short["lead"], "Full answer:", "\nSources", CREDIT, short["hashtags"][0])]
        assert places == sorted(places)


def release_section(workspace) -> str:
    return sections(doc_of(workspace, "P001"))["Release copy"]


def test_without_the_master_url_the_placeholder_is_marked_and_reported_and_with_it_the_url_is_filled_in(rendered):
    out = package(rendered).json()

    assert out["master_url"] is None
    assert any("--master-url" in line for line in out["missing"])
    for short in ("short1", "short2", "short3"):
        assert "▶ [MASTER URL MISSING]\n" in description(rendered, short)
    assert "**Missing.**" in release_section(rendered)

    out = rendered.run("package", "copy", "P001", "--master-url", "https://youtu.be/dQw4w9WgXcQ").json()

    assert out["master_url"] == "https://youtu.be/dQw4w9WgXcQ" and out["missing"] == []
    for short in ("short1", "short2", "short3"):
        text = description(rendered, short)
        assert "Full answer: Why do rivers meander? ▶ https://youtu.be/dQw4w9WgXcQ\n" in text
        assert "MASTER URL MISSING" not in text
    assert "**Missing.**" not in release_section(rendered)
    assert record(rendered)["prose"]["master"]["lead"] == prose()["master"]["lead"]  # the prose written last time
    registry = json.loads((rendered.content / "registry.json").read_text(encoding="utf-8"))
    assert registry["productions"]["P001"]["release_copy"]["master_url"] == "https://youtu.be/dQw4w9WgXcQ"
    assert rendered.run("status", "P001").json()["release_copy"]["videos"] == 4


def test_a_master_url_that_is_not_a_youtube_link_is_refused(rendered):
    result = package(rendered, None, "--master-url", "https://example.com/watch?v=dQw4w9WgXcQ")

    assert result.exit_code == 1 and "not a YouTube video link" in result.err and "Nothing written." in result.err
    assert not (rendered.content / "productions" / "P001" / "release-copy.json").exists()


def changed(path: list, value) -> dict:
    """The sample prose with one field replaced: `path` leads to it ("master", "lead"; "shorts", 1, "hashtags")."""
    given = prose()
    target = given
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return given


@pytest.mark.parametrize("path, value, reason", [
    (["master", "lead"], "You'd think a river bends around rocks. " + "Every bend grows on its own. " * 6,
     "characters, past 200"),
    (["shorts", 0, "lead"], "x" * 201, "Short 1's lead has 201 characters, past 200"),
    (["master", "hashtags"], ["#Rivers", "#Meanders", "#EarthScience", "#Erosion", "#Geology", "#Water"],
     "The Master has 6 hashtags; give 3 to 5"),
    (["shorts", 1, "hashtags"], ["#Rivers", "#Plants"], "Short 2 has 2 hashtags; give 3 to 5"),
    (["master", "hashtags"], ["#Rivers", "#River Bends", "#EarthScience"], "'#River Bends' must be one word"),
    (["shorts", 2, "hashtags"], ["#Rivers", "#Oxbow-Lake", "#Shorts"], "'#Oxbow-Lake' must be one word"),
    (["master", "lead"], "Rivers bend <on their own>.", "has < and >: the YouTube Data API refuses them"),
    (["shorts", 0, "lead"], "The shocking reason rivers never run straight.",
     "Short 1's lead says \"shocking\": the Style Guide's No clickbait rule"),
    (["master", "hashtags"], ["#Rivers", "#MindBlowing", "#EarthScience"], "says \"mind blowing\""),
    (["shorts", 1, "title"], "How much do plants slow a river down? " + "x" * 62,
     "Short 2's title has 100 characters; a title must be under 100"),
    (["master", "title"], "Why do rivers meander? #Rivers", "The Master's title has a #"),
    (["shorts", 2, "title"], "How does a river\ncut off its own loop?", "Short 3's title must be one line"),
    (["shorts", 0, "title"], "The shocking reason rivers bend", "Short 1's title says \"shocking\""),
])
def test_prose_that_breaks_a_limit_is_refused_with_a_reason_and_nothing_is_written(rendered, path, value, reason):
    result = package(rendered, changed(path, value))

    assert result.exit_code == 1
    assert reason in result.err and result.err.rstrip().endswith("Nothing written.")
    assert not (rendered.content / "productions" / "P001" / "release-copy.json").exists()
    assert not (rendered.content / "productions" / "P001" / "descriptions").exists()
    assert "Release copy" not in sections(doc_of(rendered, "P001"))
    assert "release_copy" not in json.loads((rendered.content / "registry.json").read_text(encoding="utf-8"))[
        "productions"]["P001"]


def test_a_description_past_5000_bytes_is_refused_naming_the_long_part_and_no_source_is_dropped(rendered):
    brief_path = rendered.content / "productions" / "P001" / "research-brief.json"
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    for source in brief["sources"]:  # citations far longer than any real one: 5 x 1,100 bytes
        source["citation"] = source["citation"] + " Long title words." * 60
    brief_path.write_text(json.dumps(brief), encoding="utf-8")

    result = package(rendered)

    assert result.exit_code == 1
    assert "The Master's description is" in result.err and "past YouTube's 5,000" in result.err
    assert "The longest part is the Sources" in result.err and "A Source is never dropped" in result.err
    assert not (rendered.content / "productions" / "P001" / "release-copy.json").exists()


def test_a_chapter_shorter_than_10_seconds_is_flagged_for_release_approval_and_kept(
    workspace, openalex, narration_tools, render_tools
):
    render_p001(workspace, openalex, narration_tools, Speech(word=0.12, gap=0.04))  # a fast reading
    master = json.loads((workspace.content / "productions" / "P001" / "master.json").read_text(encoding="utf-8"))
    first, second = master["chapters"][:2]
    assert round(second["start"]) - round(first["start"]) < 10  # "Why do rivers bend?" is under 10 s

    out = package(workspace).json()

    flag = next(flag for flag in out["flags"] if "Why do rivers bend?" in flag)
    assert "under YouTube's 10 s" in flag and "Release Approval" in flag
    assert "0:00 Why do rivers bend?" in description(workspace, "master")  # flagged, never dropped
    assert flag in release_section(workspace) and "**For Release Approval.**" in release_section(workspace)


def test_each_video_has_one_text_file_with_its_title_then_its_description_and_the_doc_lists_them(rendered):
    out = package(rendered).json()

    for video in ("master", "short1", "short2", "short3"):
        assert video_file(rendered, video).read_text(encoding="utf-8") == file_text(
            title(rendered, video), description(rendered, video))
    assert [v["file"] for v in out["videos"]] == [str(video_file(rendered, v)) for v in
                                                  ("master", "short1", "short2", "short3")]
    assert not list((rendered.content / "productions" / "P001" / "descriptions").glob("*-title.txt"))
    section = release_section(rendered)
    for video in ("master", "short1", "short2", "short3"):
        assert f"`descriptions/{video}.txt`" in section
    assert prose()["master"]["lead"] not in section and prose()["shorts"][1]["lead"] not in section  # one copy
    assert "How much do plants slow a river down?" not in section
    assert "```" not in section
    assert "related video to the Master in YouTube Studio" in section


def test_a_video_file_reads_back_as_its_title_and_description():
    from media_pipeline import release_copy

    text = file_text("Why do rivers meander?", "Rivers almost never run straight.\n\n#Rivers #Meanders #Shorts")
    assert release_copy.read_file(text) == ("Why do rivers meander?",
                                            "Rivers almost never run straight.\n\n#Rivers #Meanders #Shorts")
    assert release_copy.read_file(text.replace("\n", "\r\n")) == release_copy.read_file(text)  # an editor's line ends


def test_a_box_ticked_in_the_doc_stays_ticked_when_the_copy_is_written_again(rendered):
    package(rendered).json()
    doc = rendered.content / "productions" / "P001" / "production-doc.md"
    box = "- [ ] After upload: set this Short's related video to the Master in YouTube Studio."
    text = doc.read_text(encoding="utf-8")
    doc.write_text(text.replace(box, box.replace("- [ ]", "- [x]"), 1), encoding="utf-8")

    assert rendered.run("package", "copy", "P001", "--master-url", "https://youtu.be/dQw4w9WgXcQ").exit_code == 0

    section = release_section(rendered)
    assert section.count(box.replace("- [ ]", "- [x]")) == 1 and section.count(box) == 2


def test_each_videos_title_is_its_question_under_100_characters(rendered):
    package(rendered).json()

    titles = {"master": "Why do rivers meander?", "short1": "Why do rivers meander?",
              "short2": "How much do plants slow a river down?", "short3": "How does a river cut off its own loop?"}
    for video, expected in titles.items():
        assert title(rendered, video) == expected
        assert video_file(rendered, video).read_text(encoding="utf-8").startswith(f"TITLE\n{expected}\n\n")


def test_a_title_in_the_prose_replaces_the_question_and_the_shorts_point_to_the_masters_title(rendered):
    value = prose()
    value["master"]["title"] = "Why rivers never run straight"
    value["shorts"][1]["title"] = "Plants slow rivers tenfold. How?"
    longest = "x" * 99  # just under the limit
    value["shorts"][2]["title"] = longest

    assert package(rendered, value).exit_code == 0

    assert title(rendered, "master") == "Why rivers never run straight"
    assert title(rendered, "short2") == "Plants slow rivers tenfold. How?"
    assert video_file(rendered, "short3").read_text(encoding="utf-8").startswith(f"TITLE\n{longest}\n")
    assert "\nFull answer: Why rivers never run straight ▶ " in description(rendered, "short1")
    assert record(rendered)["prose"]["shorts"][1]["title"] == "Plants slow rivers tenfold. How?"


def test_running_again_over_the_creators_edit_in_a_title_stops_and_shows_the_change(rendered):
    package(rendered).json()
    path = video_file(rendered, "short3")
    path.write_text(path.read_text(encoding="utf-8").replace("How does a river cut off its own loop?",
                                                             "How a river cuts off its own loop"), encoding="utf-8")

    result = rendered.run("package", "copy", "P001", "--master-url", "https://youtu.be/dQw4w9WgXcQ")

    assert result.exit_code == 1
    assert 'descriptions/short3.txt: "How a river cuts off its own loop" was typed in the file.' in result.err
    assert "How a river cuts off its own loop" in path.read_text(encoding="utf-8")


def test_running_again_over_the_creators_edit_in_a_description_stops_and_shows_the_change(rendered):
    package(rendered).json()
    path = video_file(rendered, "short2")
    lead = prose()["shorts"][1]["lead"]
    mine = "Plants slow a wandering river about tenfold. Here is how."
    path.write_bytes(path.read_bytes().replace(lead.encode("utf-8"), mine.encode("utf-8")))
    before = path.read_bytes()

    result = rendered.run("package", "copy", "P001", "--master-url", "https://youtu.be/dQw4w9WgXcQ")

    assert result.exit_code == 1
    assert f'descriptions/short2.txt: "{mine}" was typed in the file.' in result.err
    assert f'descriptions/short2.txt: "{lead}" was removed from the file.' in result.err
    assert result.err.rstrip().endswith("Nothing written.")
    assert path.read_bytes() == before  # the creator's copy stands
    assert record(rendered)["master_url"] is None
    assert "delete descriptions/short2.txt" in result.err


def test_with_a_video_file_deleted_it_is_written_again(rendered):
    package(rendered).json()
    video_file(rendered, "short2").unlink()

    assert package(rendered).exit_code == 0
    assert video_file(rendered, "short2").read_text(encoding="utf-8") == file_text(
        title(rendered, "short2"), description(rendered, "short2"))


def test_the_step_refuses_before_render_naming_the_renders_to_run(workspace, openalex, narration_tools, render_tools):
    narrated_p001(workspace, openalex, narration_tools)
    drop_music(workspace)

    before = package(workspace)

    assert before.exit_code == 1
    assert "`render master P001` and `render shorts P001`" in before.err and "Nothing written." in before.err
    assert workspace.run("package", "plan", "P001").exit_code == 1

    workspace.run("render", "master", "P001").json()
    between = package(workspace)

    assert between.exit_code == 1 and "`render shorts P001`" in between.err and "render master" not in between.err
    assert not (workspace.content / "productions" / "P001" / "release-copy.json").exists()


def test_a_track_without_its_license_record_is_refused_as_render_music_refuses_it(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools)
    drop_music(workspace)  # put in the Music Drop by hand: no license record
    workspace.run("render", "master", "P001").json()
    workspace.run("render", "shorts", "P001").json()

    result = package(workspace)

    assert result.exit_code == 1
    assert "P001-calm-river.mp3" in result.err and "no license record" in result.err
    assert "render music P001" in result.err and "Nothing written." in result.err


def test_the_ai_visuals_note_comes_only_when_the_master_shows_ai_shots(rendered):
    package(rendered).json()
    assert "AI visuals" not in description(rendered, "master")  # the sample's ai Shot is drawn as a title card

    path = rendered.content / "productions" / "P001" / "master.json"
    master = json.loads(path.read_text(encoding="utf-8"))
    master["ai_shots"] = ["seg5.shot1"]  # what ticket 13 records once an AI clip plays in the Master
    path.write_text(json.dumps(master), encoding="utf-8")
    package(rendered).json()

    text = description(rendered, "master")
    note = "AI visuals: some Shots in this video are AI-generated illustrations. None is real footage of a real event."
    assert text.index(CREDIT) < text.index(note) < text.index("#Rivers #Meanders")
    assert all("AI visuals" not in description(rendered, short) for short in ("short1", "short2", "short3"))


def test_package_plan_prints_what_the_prose_is_written_from(rendered):
    plan = rendered.run("package", "plan", "P001").json()

    assert plan["question"] == "Why do rivers meander?"
    assert plan["reveal"]["belief"] == "A river bends to go around rocks and hills in its way."
    assert plan["reveal_lines"][0] == "So a river bends because every bend keeps making itself bigger."
    assert [(s["id"], s["question"], s["hook"]) for s in plan["shorts"]][1] == (
        "short2", "How much do plants slow a river down?", "Plants can slow a wandering river about tenfold.")
    assert plan["shorts"][2]["sources"] == ["S1", "S2", "S5"]
    assert plan["master"]["chapters"][0] == "0:00 Why do rivers bend?" and plan["master"]["sources"] == 5
    assert 0 < plan["master"]["bytes_left"] < 5000
    assert plan["limits"]["lead_characters"] == 200 and plan["limits"]["hashtags"] == [3, 5]
    assert plan["limits"]["title_characters_under"] == 100
    assert plan["master"]["title"] == "Why do rivers meander?" and plan["shorts"][1]["title"] == (
        "How much do plants slow a river down?")
    assert not (rendered.content / "productions" / "P001" / "release-copy.json").exists()  # a plan writes nothing


def test_the_package_skill_writes_only_the_prose_and_never_overwrites_the_creators_copy():
    skill = (Path(__file__).resolve().parent.parent / ".claude" / "skills" / "package" / "SKILL.md").read_text(
        encoding="utf-8")

    assert "You write only the prose" in skill and "Voice and No clickbait rules" in skill
    assert "never delete their changes" in skill and "related video to the Master in YouTube Studio" in skill
    assert "Release Approval" in skill


def test_a_shorts_description_past_an_instagram_captions_2200_characters_is_refused(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools)
    track = workspace.media / "music-candidates" / "Floating Cities.mp3"
    write_silent_wav(track, 2.0)
    workspace.run("render", "music", "P001", str(track), *LICENSE, "--credit", "Music credit words. " * 125).json()
    workspace.run("render", "master", "P001").json()
    workspace.run("render", "shorts", "P001").json()

    result = package(workspace)

    assert result.exit_code == 1
    assert "Short 1's description has" in result.err and "past the 2,200 of an Instagram caption" in result.err
    assert "The Master's description" not in result.err  # 5,000 bytes still holds it
