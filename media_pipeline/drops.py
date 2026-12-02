"""The Drops: folders where the creator leaves audio named after a Production.

The Narration Drop holds the creator's recordings and the Music Drop their music
tracks. A file there belongs to a Production when it is an audio file whose name
starts with the Production's code (`P001-take2.m4a`, `p001 calm.mp3`).
"""

from __future__ import annotations

import re
from pathlib import Path

AUDIO_TYPES = (".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".opus", ".mp4", ".3gp", ".amr", ".webm", ".wma")
NAMED_AFTER = re.compile(r"(P\d{3,})(?!\d)", re.IGNORECASE)


def production_code(path: Path) -> str | None:
    """The Production code a file's name starts with, upper-cased, or None."""
    match = NAMED_AFTER.match(path.name)
    return match.group(1).upper() if match else None


def by_production(drop: Path) -> dict[str, list[Path]]:
    """The audio files in a Drop by the Production each is named after, oldest first."""
    found: dict[str, list[Path]] = {}
    if drop.is_dir():
        for path in drop.iterdir():
            code = production_code(path)
            if code and path.is_file() and path.suffix.lower() in AUDIO_TYPES:
                found.setdefault(code, []).append(path)
    return {
        code: sorted(files, key=lambda path: (path.stat().st_mtime, path.name.lower()))
        for code, files in sorted(found.items())
    }
