"""Small file helpers shared by the stages."""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path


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
