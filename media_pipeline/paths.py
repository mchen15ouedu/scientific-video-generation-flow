"""Where everything lives.

Two roots, each overridable by an environment variable:

- content root (MEDIA_PIPELINE_CONTENT): text the creator reviews and the
  pipeline's records. Lives in the repo: Idea Inbox, Production registry,
  Production Docs, the creator's papers list.
- data root (MEDIA_PIPELINE_DATA): media files. Lives outside OneDrive.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from media_pipeline.errors import ConfigError

__all__ = ["ConfigError", "Paths", "load_paths"]

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONTENT_ROOT = REPO_ROOT / "content"
DEFAULT_DATA_ROOT = Path(r"C:\media_pipeline_data")

CONTENT_ENV = "MEDIA_PIPELINE_CONTENT"
DATA_ENV = "MEDIA_PIPELINE_DATA"


@dataclass(frozen=True)
class Paths:
    content_root: Path
    data_root: Path

    @property
    def idea_inbox(self) -> Path:
        return self.content_root / "idea-inbox.md"

    @property
    def registry(self) -> Path:
        return self.content_root / "registry.json"

    @property
    def creator_papers(self) -> Path:
        return self.content_root / "creator-papers.md"

    def production_doc(self, code: str) -> Path:
        return self.content_root / "productions" / code / "production-doc.md"

    def research_brief(self, code: str) -> Path:
        """The checked Research Brief as JSON, which later stages read (never the doc)."""
        return self.content_root / "productions" / code / "research-brief.json"

    def media_dir(self, code: str) -> Path:
        return self.data_root / "productions" / code

    def research_dir(self, code: str) -> Path:
        """Full text read for the Research Brief, and the log of copies read."""
        return self.media_dir(code) / "research"


def load_paths(env: Mapping[str, str] | None = None) -> Paths:
    env = os.environ if env is None else env
    content_root = Path(env.get(CONTENT_ENV) or DEFAULT_CONTENT_ROOT)
    data_root = Path(env.get(DATA_ENV) or DEFAULT_DATA_ROOT)
    if _inside_onedrive(data_root, env):
        raise ConfigError(
            f"The media root {data_root} is inside OneDrive. Media must live outside "
            f"OneDrive; set {DATA_ENV} to a folder such as {DEFAULT_DATA_ROOT}."
        )
    return Paths(content_root=content_root, data_root=data_root)


ONEDRIVE_ENV_VARS = ("OneDrive", "OneDriveCommercial", "OneDriveConsumer")


def _inside_onedrive(path: Path, env: Mapping[str, str]) -> bool:
    resolved = path.resolve()
    if any(part.lower().startswith("onedrive") for part in resolved.parts):
        return True
    for var in ONEDRIVE_ENV_VARS:
        root = env.get(var)
        if root and resolved.is_relative_to(Path(root).resolve()):
            return True
    return False
