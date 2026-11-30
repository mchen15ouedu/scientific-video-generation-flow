from pathlib import Path

import pytest

from media_pipeline.paths import ConfigError, load_paths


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
