"""Music licenses and credits (spec 45): `render music P### <track>` takes the track's license
record from options or a sidecar `.json` beside it, refuses a source not on the allowed list,
and stores the record in the Production's music record (`music.json`). The credit line the release
stage puts in the description is the credit of the track the Master used
(`music_license.description_credit`; ticket 16 places it below the Sources).

The render stage is driven through the CLI, with Remotion and ffmpeg faked at their doors
(tests/fake_render.py). Nothing here reaches the web or downloads a track.
"""

import json
from pathlib import Path

from fake_narration import write_silent_wav
from master_samples import drop_music, master_record, master_section, music_drop, narrated_p001
from samples import handle_sample_inbox

from media_pipeline import music_license
from media_pipeline.paths import load_paths

# The credit Incompetech asks for, as spec 45 writes it.
FLOATING_CITIES_CREDIT = (
    '"Floating Cities" Kevin MacLeod (incompetech.com) / Licensed under Creative Commons: '
    "By Attribution 4.0 / http://creativecommons.org/licenses/by/4.0/"
)

INCOMPETECH = {
    "source": "incompetech",
    "title": "Floating Cities",
    "artist": "Kevin MacLeod",
    "license": "CC BY 4.0",
    "license_url": "http://creativecommons.org/licenses/by/4.0/",
}


def candidate(workspace, name: str = "Floating Cities.mp3"):
    """A track fetched for audition into the music candidates folder."""
    path = workspace.media / "music-candidates" / name
    write_silent_wav(path, 2.0)
    return path


def options(fields: dict) -> list[str]:
    return [arg for key, value in fields.items() for arg in (f"--{key.replace('_', '-')}", value)]


def music_record(workspace, code: str = "P001") -> dict:
    return json.loads((workspace.content / "productions" / code / "music.json").read_text(encoding="utf-8"))


def test_music_sources_lists_the_candidates_folder_and_each_allowed_source_with_its_terms(workspace):
    listed = workspace.run("render", "music-sources").json()

    assert listed["candidates"] == str(workspace.media / "music-candidates")
    assert listed["music_drop"] == str(workspace.media / "music-drop")
    sources = {source["source"]: source for source in listed["sources"]}
    assert list(sources) == ["incompetech", "youtube-audio-library", "pixabay"]
    assert sources["incompetech"]["license"] == "CC BY 4.0" and sources["incompetech"]["credit_required"] is True
    assert "sign-in" in sources["youtube-audio-library"]["download"]
    assert "shield" in sources["pixabay"]["terms"] and "certificate" in sources["pixabay"]["terms"]
    assert "Suno" in listed["excluded"] and "non-commercial" in listed["excluded"]


def test_render_music_stores_the_tracks_license_record_given_as_options(workspace):
    handle_sample_inbox(workspace)
    track = candidate(workspace)

    added = workspace.run("render", "music", "P001", str(track),
                          *options({**INCOMPETECH, "credit": FLOATING_CITIES_CREDIT})).json()

    license = {**INCOMPETECH, "credit": FLOATING_CITIES_CREDIT}
    assert added["music"] == "P001-Floating Cities.mp3" and added["license"] == license
    [stored] = music_record(workspace)["tracks"]
    assert stored["name"] == "P001-Floating Cities.mp3" and len(stored["sha256"]) == 64
    assert stored["license"] == license
    assert (music_drop(workspace) / "P001-Floating Cities.mp3").read_bytes() == track.read_bytes()


def test_render_music_reads_the_license_record_from_a_sidecar_json_beside_the_track(workspace):
    handle_sample_inbox(workspace)
    track = candidate(workspace)
    sidecar = {**INCOMPETECH, "credit": FLOATING_CITIES_CREDIT}
    track.with_suffix(".json").write_text(json.dumps(sidecar), encoding="utf-8")

    added = workspace.run("render", "music", "P001", str(track)).json()

    assert added["license"] == sidecar
    assert music_record(workspace)["tracks"][0]["license"] == sidecar


def test_an_option_given_replaces_the_sidecars_field(workspace):
    handle_sample_inbox(workspace)
    track = candidate(workspace)
    track.with_suffix(".json").write_text(json.dumps({**INCOMPETECH, "title": "Floating City"}), encoding="utf-8")

    added = workspace.run("render", "music", "P001", str(track), "--title", "Floating Cities").json()

    assert added["license"]["title"] == "Floating Cities" and added["license"]["artist"] == "Kevin MacLeod"


def test_a_track_without_its_license_record_is_refused_naming_what_is_missing(workspace):
    handle_sample_inbox(workspace)
    track = candidate(workspace)

    result = workspace.run("render", "music", "P001", str(track), "--source", "incompetech",
                           "--title", "Floating Cities")

    assert result.exit_code == 1
    assert "--artist" in result.err and "--license" in result.err and "--license-url" in result.err
    assert "Floating Cities.json" in result.err and result.err.rstrip().endswith("Nothing written.")
    assert not music_drop(workspace).exists()
    assert not (workspace.content / "productions" / "P001" / "music.json").exists()


def test_a_source_not_on_the_allowed_list_is_refused(workspace):
    handle_sample_inbox(workspace)
    track = candidate(workspace, "Rain Song.mp3")

    result = workspace.run("render", "music", "P001", str(track),
                           *options({**INCOMPETECH, "source": "Suno", "title": "Rain Song", "artist": "Suno"}))

    assert result.exit_code == 1
    assert "Suno" in result.err and "incompetech" in result.err and "pixabay" in result.err
    assert "youtube-audio-library" in result.err and "non-commercial" in result.err
    assert result.err.rstrip().endswith("Nothing written.") and not music_drop(workspace).exists()


def test_an_allowed_source_may_be_named_as_written(workspace):
    handle_sample_inbox(workspace)
    track = candidate(workspace, "Hill Walk.mp3")

    added = workspace.run("render", "music", "P001", str(track), "--source", "YouTube Audio Library",
                          "--title", "Hill Walk", "--artist", "Some Band", "--license", "YouTube Audio Library license",
                          "--license-url", "https://www.youtube.com/audiolibrary").json()

    assert added["license"]["source"] == "youtube-audio-library"
    assert added["license"]["credit"] is None  # this track asks for no credit


def test_an_incompetech_track_given_no_credit_gets_the_credit_incompetech_asks_for(workspace):
    handle_sample_inbox(workspace)
    track = candidate(workspace)

    added = workspace.run("render", "music", "P001", str(track), *options(INCOMPETECH)).json()

    assert added["license"]["credit"] == FLOATING_CITIES_CREDIT
    assert music_record(workspace)["tracks"][0]["license"]["credit"] == FLOATING_CITIES_CREDIT


# The release stage reads the credit line of the track the Master used (`music.description_credit`)
# for the description, below the Sources (ticket 16 places it).


def test_the_credit_line_for_the_description_is_the_credit_of_the_track_the_master_used(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools)
    workspace.run("render", "music", "P001", str(candidate(workspace)), *options(INCOMPETECH)).json()

    plan = workspace.run("render", "plan", "P001").json()
    workspace.run("render", "master", "P001").json()

    assert plan["music_license"] == {**INCOMPETECH, "credit": FLOATING_CITIES_CREDIT}
    assert music_license.description_credit(load_paths(), "P001") == FLOATING_CITIES_CREDIT
    assert FLOATING_CITIES_CREDIT in master_section(workspace)
    assert master_record(workspace)["music"]["name"] == "P001-Floating Cities.mp3"


def test_a_track_dropped_without_a_license_record_has_no_credit_until_its_license_is_given(
    workspace, openalex, narration_tools, render_tools
):
    narrated_p001(workspace, openalex, narration_tools)
    track = drop_music(workspace, "P001-Floating Cities.mp3")

    plan = workspace.run("render", "plan", "P001").json()
    workspace.run("render", "master", "P001").json()

    assert plan["music_license"] is None
    assert music_license.description_credit(load_paths(), "P001") is None
    section = master_section(workspace)
    assert "no license record" in section and "render music" in section

    added = workspace.run("render", "music", "P001", str(track), *options(INCOMPETECH)).json()

    assert added["music"] == "P001-Floating Cities.mp3"  # already in the Music Drop: recorded, not copied
    assert music_license.description_credit(load_paths(), "P001") == FLOATING_CITIES_CREDIT


def test_the_render_skill_fetches_candidates_only_when_asked_and_never_chooses():
    skill = (Path(__file__).resolve().parent.parent / ".claude" / "skills" / "render" / "SKILL.md").read_text(
        encoding="utf-8")

    assert "fetch candidates only when asked, never choose" in skill.lower()
    assert "never pick or download a track" not in skill
    assert "music-candidates" in skill and "render music-sources" in skill
