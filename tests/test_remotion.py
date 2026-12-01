"""The door to Node and Remotion: the Remotion project is installed and rendered from a
working copy under the data root, never in the repo (which sits in OneDrive).

Node is faked at `remotion._run`, the one function that starts it.
"""

import pytest

from media_pipeline import remotion
from media_pipeline.paths import load_paths


@pytest.fixture
def node(workspace, monkeypatch) -> list[list[str]]:
    started: list[list[str]] = []

    def run(args, **kwargs):
        started.append(list(args))
        return 0.0

    monkeypatch.setattr("media_pipeline.remotion._run", run)
    monkeypatch.setattr("media_pipeline.remotion.node_path", lambda: "node")
    return started


def installs(started: list[list[str]]) -> int:
    return sum(1 for args in started if "ci" in args)


def test_the_working_copy_holds_the_repos_remotion_source_under_the_data_root(workspace, node):
    work = remotion.prepare(load_paths())

    assert work == workspace.media / "remotion"
    for name in ("package.json", "package-lock.json", "render.mjs", "src/Root.tsx", "src/Master.tsx"):
        assert (work / name).read_bytes() == (remotion.SOURCE / name).read_bytes()
    assert ["node", "render.mjs", "browser"] in node  # the headless Chrome is fetched into the working copy


def test_packages_are_installed_once_and_again_only_when_they_change(workspace, node):
    paths = load_paths()
    remotion.prepare(paths)
    remotion.prepare(paths)
    assert installs(node) == 1

    (paths.remotion_dir / "node_modules" / remotion.INSTALLED_STAMP).write_text("older packages", encoding="utf-8")
    remotion.prepare(paths)
    assert installs(node) == 2
