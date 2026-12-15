"""The pipeline's one door to Node and Remotion.

The Remotion project's source lives in the repo (`remotion/`). It is installed and
rendered from a working copy under the data root (`paths.remotion_dir`), so
`node_modules` and Remotion's headless Chrome never land in OneDrive.

- `prepare` copies the source into the working copy, runs `npm ci` when the
  package files changed, and makes sure the headless Chrome is downloaded.
- `render` renders one composition with a timeline JSON as its props
  (`remotion/render.mjs`), watching the memory of Node and every process it
  starts (Chrome, ffmpeg): it reports the peak, and stops the render if it passes
  `MEMORY_LIMIT_GB`.

Node.js comes from winget (`OpenJS.NodeJS.LTS`). Tests replace `_run`, the single
function that starts Node.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from media_pipeline.errors import PipelineError
from media_pipeline.files import write_text_atomic
from media_pipeline.paths import REPO_ROOT, Paths

SOURCE = REPO_ROOT / "remotion"
PACKAGE_FILES = ("package.json", "package-lock.json")
SOURCE_FILES = (*PACKAGE_FILES, "tsconfig.json", "render.mjs", "stills.mjs")
MEMORY_LIMIT_GB = 8.0  # keep local jobs under about 8 GB (build spec)
SAMPLE_SECONDS = 0.5  # how often the render's memory is measured
INSTALLED_STAMP = ".media-pipeline-installed"  # in node_modules: the package files it was installed from
INSTALL = "winget install --id OpenJS.NodeJS.LTS -e --source winget"
NODE_DIRS = (Path(r"C:\Program Files\nodejs"),)


def node_path() -> str:
    """The node executable: on PATH, or where the Node.js installer put it (a terminal opened
    before the install does not see the new PATH yet)."""
    found = shutil.which("node")
    if found:
        return found
    for folder in NODE_DIRS:
        if (folder / "node.exe").is_file():
            return str(folder / "node.exe")
    raise PipelineError(f"Node.js is not installed. Install it with `{INSTALL}`, then open a new terminal.")


def prepare(paths: Paths) -> Path:
    """The working copy, with the repo's current source, its packages installed and the
    headless Chrome downloaded. Returns its folder."""
    node = node_path()
    work = paths.remotion_dir
    work.mkdir(parents=True, exist_ok=True)
    for name in SOURCE_FILES:
        shutil.copyfile(SOURCE / name, work / name)
    shutil.copytree(SOURCE / "src", work / "src", dirs_exist_ok=True)
    for stale in (work / "src").rglob("*"):
        if stale.is_file() and not (SOURCE / "src" / stale.relative_to(work / "src")).exists():
            stale.unlink()

    installed = _package_digest(work)
    stamp = work / "node_modules" / INSTALLED_STAMP
    if not stamp.is_file() or stamp.read_text(encoding="utf-8") != installed:
        npm = Path(node).parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
        _run([node, str(npm), "ci", "--no-fund", "--no-audit"], cwd=work, log=work / "install.log")
        write_text_atomic(stamp, installed)
    _run([node, "render.mjs", "browser"], cwd=work, log=work / "browser.log")
    return work


def render(paths: Paths, *, composition: str, timeline: Path, public: Path, out: Path, concurrency: int) -> dict:
    """Render `composition` with `timeline` as its props and `public` as its public folder, to
    the MP4 `out`. Returns Remotion's report plus `peak_memory_gb`; the log is beside `out`."""
    node = node_path()
    report = out.with_name(out.stem + ".report.json")
    peak = _run(
        [node, "render.mjs", "render", "--composition", composition, "--props", str(timeline),
         "--public", str(public), "--out", str(out), "--concurrency", str(concurrency), "--report", str(report)],
        cwd=paths.remotion_dir,
        log=out.with_name(out.stem + ".log"),
        memory_limit_gb=MEMORY_LIMIT_GB,
    )
    result = json.loads(report.read_text(encoding="utf-8"))
    report.unlink()
    return {**result, "peak_memory_gb": peak}


def render_stills(paths: Paths, *, jobs: Path) -> dict:
    """Render the PNG stills listed in `jobs`, a JSON list of {"composition", "props", "out",
    "frame"}, from one bundle (`remotion/stills.mjs`). Returns {"stills"} plus `peak_memory_gb`;
    the log is beside `jobs`."""
    node = node_path()
    report = jobs.with_name(jobs.stem + ".report.json")
    peak = _run(
        [node, "stills.mjs", "--jobs", str(jobs), "--report", str(report)],
        cwd=paths.remotion_dir,
        log=jobs.with_name(jobs.stem + ".log"),
        memory_limit_gb=MEMORY_LIMIT_GB,
    )
    result = json.loads(report.read_text(encoding="utf-8"))
    report.unlink()
    return {**result, "peak_memory_gb": peak}


def typecheck(paths: Paths, *, log: Path) -> None:
    """Type-check the working copy's source with TypeScript (`tsc --noEmit`). A failure lists every
    error, each with its file and line; the full output is in `log`."""
    node = node_path()
    tsc = paths.remotion_dir / "node_modules" / "typescript" / "bin" / "tsc"
    try:
        _run([node, str(tsc), "--noEmit", "-p", "tsconfig.json"], cwd=paths.remotion_dir, log=log)
    except PipelineError:
        errors = [line for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if "error TS" in line]
        if not errors:
            raise
        raise PipelineError("TypeScript found errors:\n" + "\n".join(errors[:40]) + f"\nLog: {log}") from None


def _package_digest(folder: Path) -> str:
    digest = hashlib.sha256()
    for name in PACKAGE_FILES:
        digest.update((folder / name).read_bytes())
    return digest.hexdigest()


def _run(args: list[str], *, cwd: Path, log: Path, memory_limit_gb: float | None = None) -> float:
    """Run Node with `args` in `cwd`, its output going to `log`. Returns the peak memory, in GB,
    of Node and every process under it (working sets summed, so shared pages count more than
    once: an overestimate). Past `memory_limit_gb` the whole tree is stopped."""
    try:
        import psutil
    except ImportError as error:
        raise PipelineError(
            "psutil is not installed in the venv; install the render extra (see pyproject.toml)."
        ) from error
    peak = 0
    # Package scripts (esbuild's install step) call `node` by name: put this one first on PATH.
    env = {**os.environ, "PATH": str(Path(args[0]).parent) + os.pathsep + os.environ.get("PATH", "")}
    with open(log, "w", encoding="utf-8", errors="replace") as out:
        try:
            process = subprocess.Popen(args, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT,
                                       stdin=subprocess.DEVNULL)
        except OSError as error:
            raise PipelineError(f"Could not start Node: {error}") from error
        root = psutil.Process(process.pid)
        while process.poll() is None:
            used = _tree_bytes(root, psutil)
            peak = max(peak, used)
            if memory_limit_gb is not None and used > memory_limit_gb * 1024**3:
                _stop(root, psutil)
                process.wait()
                raise PipelineError(
                    f"The render passed {memory_limit_gb:g} GB of memory and was stopped. Run it again with a "
                    f"lower --concurrency. Log: {log}"
                )
            time.sleep(SAMPLE_SECONDS)
    if process.returncode != 0:
        tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-8:])
        raise PipelineError(f"Remotion failed ({' '.join(Path(a).name for a in args[1:3])}):\n{tail}\nLog: {log}")
    return round(peak / 1024**3, 2)


def _tree_bytes(root, psutil) -> int:
    try:
        processes = [root, *root.children(recursive=True)]
    except psutil.Error:
        return 0
    total = 0
    for process in processes:
        try:
            total += process.memory_info().rss
        except psutil.Error:
            pass
    return total


def _stop(root, psutil) -> None:
    try:
        processes = [*root.children(recursive=True), root]
    except psutil.Error:
        processes = [root]
    for process in processes:
        try:
            process.kill()
        except psutil.Error:
            pass
