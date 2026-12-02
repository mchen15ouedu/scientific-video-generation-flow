from pathlib import Path

import pytest

from media_pipeline.paths import ConfigError, load_paths, replaced_dir, staging_dir


def test_media_root_defaults_to_c_media_pipeline_data():
    paths = load_paths({})
    assert paths.data_root == Path(r"C:\media_pipeline_data")


def test_media_root_and_content_root_can_be_overridden(tmp_path):
    paths = load_paths(
        {
            "MEDIA_PIPELINE_DATA": str(tmp_path / "media"),
            "MEDIA_PIPELINE_CONTENT": str(tmp_path / "content"),
        }
    )
    assert paths.data_root == tmp_path / "media"
    assert paths.content_root == tmp_path / "content"


def test_media_root_inside_a_onedrive_folder_is_refused(tmp_path):
    with pytest.raises(ConfigError, match="OneDrive"):
        load_paths({"MEDIA_PIPELINE_DATA": str(tmp_path / "OneDrive - Contoso" / "media")})


def test_media_root_under_the_onedrive_environment_folder_is_refused(tmp_path):
    synced = tmp_path / "Synced"
    with pytest.raises(ConfigError, match="OneDrive"):
        load_paths({"OneDrive": str(synced), "MEDIA_PIPELINE_DATA": str(synced / "media")})


def test_google_credentials_live_under_the_data_root_outside_the_repo_and_onedrive(tmp_path):
    paths = load_paths({"MEDIA_PIPELINE_DATA": str(tmp_path / "media")})

    assert paths.google_client == tmp_path / "media" / "secrets" / "google-oauth-client.json"
    assert paths.google_login == tmp_path / "media" / "secrets" / "google-login.json"


def test_a_stage_builds_its_new_folder_and_keeps_its_old_one_beside_the_folder_it_replaces(tmp_path):
    paths = load_paths({"MEDIA_PIPELINE_DATA": str(tmp_path / "media")})
    folder = paths.graphics_dir("P001")

    assert staging_dir(folder) == tmp_path / "media" / "productions" / "P001" / "graphics.new"
    assert replaced_dir(folder) == tmp_path / "media" / "productions" / "P001" / "graphics.old"
    assert paths.research_log("P001") == tmp_path / "media" / "productions" / "P001" / "research" / "fetched.json"
