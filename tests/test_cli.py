"""The CLI as the skills run it: `python -m media_pipeline ...` in a subprocess."""

import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_module_runs_from_the_repo_root_and_prints_non_ascii_ideas_as_utf8(tmp_path):
    content = tmp_path / "content"
    content.mkdir()
    (content / "idea-inbox.md").write_text("Why is Lake Pátzcuaro shrinking? 🌊\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    env.update(MEDIA_PIPELINE_CONTENT=str(content), MEDIA_PIPELINE_DATA=str(tmp_path / "media"))

    result = subprocess.run(
        [sys.executable, "-m", "media_pipeline", "pickup", "list"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    ideas = json.loads(result.stdout.decode("utf-8"))["ideas"]
    assert [idea["text"] for idea in ideas] == ["Why is Lake Pátzcuaro shrinking? 🌊"]
