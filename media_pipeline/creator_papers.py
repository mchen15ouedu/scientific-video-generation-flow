"""The creator's papers list: `content/creator-papers.md`, filled in by the creator.

Format: one DOI per line, bare (`10.1029/...`), as a doi.org link, or with `doi:`.
Headings, HTML comments and blank lines are ignored; a `- ` list marker is allowed.
Any other line is reported back rather than guessed at.

The research stage looks these papers up by DOI, so no request ever needs the
creator's name.
"""

from __future__ import annotations

import re
from pathlib import Path

from media_pipeline.files import read_text_exact
from media_pipeline.scholarly import normalize_doi

DOI = re.compile(r"10\.\d{4,9}/\S+")


def read_creator_papers(path: Path) -> tuple[list[str], list[str]]:
    """(DOIs in list order, lines that are not DOIs). A missing file is an empty list."""
    if not path.exists():
        return [], []
    dois: list[str] = []
    not_dois: list[str] = []
    in_comment = False
    for raw in read_text_exact(path).splitlines():
        line = raw.lstrip("﻿").strip()
        if in_comment:
            in_comment = "-->" not in line
            continue
        if line.startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if not line or line.startswith("#"):
            continue
        doi = normalize_doi(line.removeprefix("- ").removeprefix("* ").strip())
        if doi and DOI.fullmatch(doi):
            if doi not in dois:
                dois.append(doi)
        else:
            not_dois.append(line)
    return dois, not_dois
