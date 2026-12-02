"""Small file helpers shared by the stages."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from pathlib import Path

from media_pipeline.errors import PipelineError
from media_pipeline.paths import replaced_dir


def fingerprint(path: Path) -> dict:
    """A media file as the registry records it: {"name", "sha256"}."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return {"name": path.name, "sha256": digest.hexdigest()}


def read_text_exact(path: Path) -> str:
    """Read UTF-8 text without translating line endings."""
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def read_record(path: Path, what: str, *, schema: int | None = None) -> dict:
    """A JSON record a stage reads, refused by name if it can't be read or (given `schema`) is
    not that schema."""
    try:
        record = json.loads(read_text_exact(path))
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineError(f"Cannot read {what} {path}: {error}. Nothing written.") from error
    if schema is not None and record.get("schema") != schema:
        raise PipelineError(
            f"{path} has schema {record.get('schema')!r}; this stage reads schema {schema}. Nothing written."
        )
    return record


def write_text_atomic(path: Path, text: str) -> None:
    """Write UTF-8 text exactly as given, replacing the file in one step.

    Retries briefly because OneDrive sync can hold a file for a moment.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp")
    with open(temp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    for attempt in range(5):
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.2)


def swap_folder(staging: Path, folder: Path, what: str, *, holder: str = "player", nothing: str = "Nothing recorded.") -> None:
    """Put `staging` in place of `folder` in one step, or leave `folder` untouched and remove
    `staging`. A failure names `what` was being replaced and the program likely holding a file."""
    old = replaced_dir(folder)
    remove_folder(old)
    try:
        if folder.exists():
            folder.rename(old)
        staging.rename(folder)
    except OSError as error:
        if old.exists() and not folder.exists():
            old.rename(folder)
        remove_folder(staging)
        raise PipelineError(
            f"Could not replace {what} in {folder} ({error}). Close any {holder} holding one of its files, "
            f"then retry. {nothing}"
        ) from error
    remove_folder(old)


def remove_folder(path: Path) -> None:
    """Delete a folder and everything in it, if it is there."""
    if path.exists():
        shutil.rmtree(path)
