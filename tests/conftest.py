"""Shared fixtures.

Every test runs against a throwaway content root and media root, pointed at by
the same environment variables the real CLI reads. Nothing touches the real
repo content, C:\\media_pipeline_data, the network, ffmpeg, Whisper models or Node
(except the real-tool tests marked `slow`, deselected by default).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest
from fake_data import FakeDataServices
from fake_narration import FakeNarrationTools
from fake_render import FakeRenderTools
from fake_web import FakeWeb
from graphics_samples import FakeStills
from research_samples import FakeOpenAlex

from media_pipeline.cli import main


@dataclass
class Result:
    exit_code: int
    out: str
    err: str

    def json(self):
        assert self.exit_code == 0, self.err
        return json.loads(self.out)


class Workspace:
    def __init__(self, root: Path, capsys):
        self.root = root
        self.content = root / "content"
        self.media = root / "media"
        self._capsys = capsys

    @property
    def inbox(self) -> Path:
        return self.content / "idea-inbox.md"

    def write_inbox(self, text: str, newline: str = "\n") -> None:
        self.inbox.parent.mkdir(parents=True, exist_ok=True)
        self.inbox.write_bytes(text.replace("\n", newline).encode("utf-8"))

    def read_inbox(self) -> str:
        return self.inbox.read_bytes().decode("utf-8")

    def run(self, *args: str) -> Result:
        self._capsys.readouterr()
        exit_code = main(list(args))
        captured = self._capsys.readouterr()
        return Result(exit_code, captured.out, captured.err)

    def apply(self, decisions: dict) -> Result:
        path = self.root / "decisions.json"
        path.write_text(json.dumps(decisions), encoding="utf-8")
        return self.run("pickup", "apply", str(path))

    def new_ideas(self) -> list[dict]:
        return self.run("pickup", "list").json()["ideas"]


# Estimate inputs for tests, so they don't move when the shipped config/estimates.toml changes.
TEST_ESTIMATES = """\
[pace]
default_words_per_minute = 150

[costs]
ai_usd_per_second = 0.50
ai_rate_checked = false
ai_versions_per_shot = 2
max_regenerations = 2
stock_usd_per_shot = 0.0
graphic_usd_per_shot = 0.0
"""


@pytest.fixture
def workspace(tmp_path, monkeypatch, capsys) -> Workspace:
    ws = Workspace(tmp_path, capsys)
    monkeypatch.setenv("MEDIA_PIPELINE_CONTENT", str(ws.content))
    monkeypatch.setenv("MEDIA_PIPELINE_DATA", str(ws.media))
    estimates = tmp_path / "estimates.toml"
    estimates.write_text(TEST_ESTIMATES, encoding="utf-8")
    monkeypatch.setenv("MEDIA_PIPELINE_ESTIMATES", str(estimates))
    for key in ("OPENALEX_API_KEY", "S2_API_KEY", "MEDIA_PIPELINE_BRAND"):
        monkeypatch.delenv(key, raising=False)
    return ws


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any request a test did not arrange through the `web` fixture fails loudly."""

    def refuse(url, headers):
        raise AssertionError(f"Test tried to reach the network: {url}")

    monkeypatch.setattr("media_pipeline.web._send", refuse)
    monkeypatch.setattr("media_pipeline.web._sleep", lambda seconds: None)


@pytest.fixture(autouse=True)
def user_environment(monkeypatch) -> dict[str, str]:
    """The Windows user environment (`HKCU\\Environment`), faked and empty, and no index key in the
    process environment: no test reads the creator's real keys.

    A test puts a fake key here to stand for one the creator saved after the process started.
    """
    saved: dict[str, str] = {}
    for key in ("OPENALEX_API_KEY", "S2_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr("media_pipeline.api_keys._user_environment", saved.get)
    return saved


@pytest.fixture(autouse=True)
def no_media_tools(monkeypatch):
    """Any test that did not arrange fakes through the `narration_tools` or `render_tools`
    fixture fails loudly instead of starting ffmpeg, Node or loading Whisper models."""

    def refuse_ffmpeg(args):
        raise AssertionError(f"Test tried to run ffmpeg: {args}")

    def refuse_whisperx(wav, model, models_dir):
        raise AssertionError(f"Test tried to run WhisperX on {wav}")

    def refuse_node(args, **kwargs):
        raise AssertionError(f"Test tried to run Node: {args}")

    def refuse_align(spans, models_dir):
        raise AssertionError(f"Test tried to run the WhisperX aligner on {len(spans)} spans")

    monkeypatch.setattr("media_pipeline.audio._run", refuse_ffmpeg)
    monkeypatch.setattr("media_pipeline.transcriber._whisperx", refuse_whisperx)
    monkeypatch.setattr("media_pipeline.transcriber._align", refuse_align)
    monkeypatch.setattr("media_pipeline.remotion._run", refuse_node)


@pytest.fixture
def narration_tools(monkeypatch) -> FakeNarrationTools:
    fake = FakeNarrationTools()
    for name in ("ffmpeg_path", "decode", "clean", "join"):
        monkeypatch.setattr(f"media_pipeline.audio.{name}", getattr(fake, name))
    monkeypatch.setattr("media_pipeline.transcriber.check", fake.check)
    monkeypatch.setattr("media_pipeline.transcriber._whisperx", fake.whisperx)
    monkeypatch.setattr("media_pipeline.transcriber._align", fake.align)
    return fake


@pytest.fixture
def render_tools(monkeypatch) -> FakeRenderTools:
    fake = FakeRenderTools()
    for name in ("node_path", "prepare", "render", "render_stills"):
        monkeypatch.setattr(f"media_pipeline.remotion.{name}", getattr(fake, name))
    monkeypatch.setattr("media_pipeline.audio.ffmpeg_path", fake.ffmpeg_path)
    monkeypatch.setattr("media_pipeline.audio.level_music", fake.level_music)
    monkeypatch.setattr("media_pipeline.audio.music_loop", fake.music_loop)
    return fake


@pytest.fixture
def data_services(web) -> FakeDataServices:
    """The keyless data services graphics are fetched from, faked behind the fake web."""
    return FakeDataServices(web)


@pytest.fixture
def still_tools(monkeypatch) -> FakeStills:
    """Remotion's still renderer, faked: the graphics stage's previews of each graphic."""
    fake = FakeStills()
    monkeypatch.setattr("media_pipeline.remotion.node_path", lambda: "node")
    monkeypatch.setattr("media_pipeline.remotion.prepare", lambda paths: paths.remotion_dir)
    monkeypatch.setattr("media_pipeline.remotion.render_stills", fake.render_stills)
    return fake


@pytest.fixture
def web(monkeypatch) -> FakeWeb:
    fake = FakeWeb()
    monkeypatch.setattr("media_pipeline.web._send", fake.send)
    monkeypatch.setattr("media_pipeline.web._sleep", fake.sleep)
    return fake


@pytest.fixture
def openalex(web) -> FakeOpenAlex:
    return FakeOpenAlex(web)
