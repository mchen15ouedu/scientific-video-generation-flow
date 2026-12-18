"""Music licenses and credits (spec 45): what lets a track play under a monetized video, and the
credit its license asks for.

Every track the creator chooses carries a license record: its `source` (one of `ALLOWED_SOURCES`),
`title`, `artist`, `license`, the license's URL (`license_url`) and the exact `credit` text.
`render music` takes it from options or from a sidecar `.json` beside the track, and stores it in
the Production's music record (`music.json`), one entry per track by its SHA-256. The Package stage's
Release copy (`release_copy`, spec 57) puts the credit in each description, below the Sources: the
license of the track each render used (`track_license` of master.json's and shorts.json's `music`),
so a license given after the render still counts, and a track with none is refused there.
`description_credit` gives the Master's credit alone.

Candidates fetched for the creator to audition go in their own folder (`paths.music_candidates`);
only the creator's choice moves one into the Music Drop. Nothing here reaches the web or downloads
a track.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import fingerprint, read_record, read_text_exact, write_text_atomic
from media_pipeline.paths import Paths

SCHEMA_VERSION = 1
FIELDS = ("source", "title", "artist", "license", "license_url", "credit")  # a license record, in order
REQUIRED = FIELDS[:-1]  # every track names these; the credit only when its source asks for one

# The only sources a track may come from: their terms allow music under a monetized YouTube video.
# By key (what `source` holds), each with its terms. Add one only after reading its terms.
ALLOWED_SOURCES = {
    "incompetech": {
        "name": "Incompetech",
        "site": "https://incompetech.com/music/royalty-free/",
        "license": "CC BY 4.0",
        "terms": "Kevin MacLeod's tracks, free for monetized use under Creative Commons Attribution 4.0. Credit is "
                 "required: the description carries the credit line.",
        "credit_required": True,
        "credit": '"{title}" Kevin MacLeod (incompetech.com) / Licensed under Creative Commons: By Attribution 4.0 / '
                  "http://creativecommons.org/licenses/by/4.0/",  # the credit Incompetech asks for, when none is given
        "download": "Claude may fetch candidates when the creator asks, each file only with the creator's yes.",
    },
    "youtube-audio-library": {
        "name": "YouTube Audio Library",
        "site": "https://studio.youtube.com",
        "license": "YouTube Audio Library license",
        "terms": "Free for videos on the creator's channel, monetized ones included. Some tracks require "
                 "attribution: give the credit text the library shows as the credit.",
        "credit_required": False,
        "download": "The creator downloads it: the library needs their sign-in.",
    },
    "pixabay": {
        "name": "Pixabay",
        "site": "https://pixabay.com/music/",
        "license": "Pixabay Content License",
        "terms": "Free for monetized use, no credit required. Some tracks carry Content ID claims: avoid tracks "
                 "marked with the shield icon, and keep the license certificate Pixabay offers for the download.",
        "credit_required": False,
        "download": "Claude may fetch candidates when the creator asks, each file only with the creator's yes.",
    },
}
EXCLUDED = "Free-tier AI generators are excluded: Suno's free plan, for example, is non-commercial only."


def license_record(track: Path, given: dict) -> dict:
    """The license record of `track`: the fields `given` (options), else those of its sidecar `.json`."""
    fields = {**sidecar(track), **given}
    record = {key: _text(fields.get(key)) for key in FIELDS}
    if record["source"]:
        record["source"] = allowed_source(record["source"])
    missing = [key for key in REQUIRED if not record[key]]
    if missing:
        raise PipelineError(
            f"{track.name} needs its license record before it goes in the Music Drop: give "
            f"{', '.join(_option(key) for key in missing)}, or put them in a sidecar {track.with_suffix('.json').name} "
            "beside it. Nothing written."
        )
    template = ALLOWED_SOURCES[record["source"]].get("credit")
    if not record["credit"] and template:
        record["credit"] = template.format(title=record["title"])
    return record


def sidecar(track: Path) -> dict:
    """The license fields in the sidecar `.json` beside `track` (`Floating Cities.json` beside
    `Floating Cities.mp3`), if there is one."""
    path = track.with_suffix(".json")
    if not path.is_file():
        return {}
    try:
        fields = json.loads(read_text_exact(path).lstrip("\ufeff"))
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineError(
            f"Cannot read the license sidecar {path}: {error}. Fix it or remove it. Nothing written."
        ) from error
    if not isinstance(fields, dict):
        raise PipelineError(
            f"The license sidecar {path} must be a JSON object with {', '.join(FIELDS)}. Nothing written."
        )
    return {key: fields[key] for key in FIELDS if key in fields}


def sources(paths: Paths) -> dict:
    """Where candidates go and where a chosen track goes, and each allowed source with its terms."""
    listed = [{"source": key, **{field: value for field, value in source.items() if field != "credit"}}
              for key, source in ALLOWED_SOURCES.items()]
    return {"candidates": str(paths.music_candidates), "music_drop": str(paths.music_drop), "sources": listed,
            "excluded": EXCLUDED}


def allowed_source(name: str) -> str:
    """The key of the allowed source `name` (`YouTube Audio Library`: `youtube-audio-library`); any
    other source is refused."""
    key = re.sub(r"[\s_]+", "-", name.strip().lower())
    if key not in ALLOWED_SOURCES:
        allowed = ", ".join(f"{key} ({source['name']})" for key, source in ALLOWED_SOURCES.items())
        raise PipelineError(
            f"{name} is not an allowed music source. Only sources whose terms allow music under a monetized "
            f"YouTube video are: {allowed}. {EXCLUDED} Nothing written."
        )
    return key


def _text(value) -> str | None:
    """A field's text, trimmed (blank: None)."""
    return str(value).strip() or None if value is not None else None


def _option(key: str) -> str:
    """The `render music` option that gives a field."""
    return "--" + key.replace("_", "-")


def tracks(paths: Paths, code: str) -> list[dict]:
    """The tracks in the Production's music record, oldest first, each with its license (none yet: [])."""
    path = paths.music_record(code)
    if not path.exists():
        return []
    return read_record(path, f"{code}'s music record", schema=SCHEMA_VERSION)["tracks"]


def record_track(paths: Paths, code: str, known: list[dict], track: dict, license: dict) -> None:
    """Store a track ({"name", "sha256"}) and its license in the Production's music record after the
    `known` tracks, replacing an earlier entry for the same track."""
    kept = [entry for entry in known if entry["sha256"] != track["sha256"]]
    record = {"schema": SCHEMA_VERSION, "code": code, "tracks": [*kept, {**track, "added": now(), "license": license}]}
    write_text_atomic(paths.music_record(code), json.dumps(record, indent=2, ensure_ascii=False) + "\n")


def track_license(paths: Paths, code: str, track: dict) -> dict | None:
    """The license record of a track ({"name", "sha256"}) in the Production's music record, if it has one."""
    found = [entry["license"] for entry in tracks(paths, code) if entry["sha256"] == track["sha256"]]
    return found[-1] if found else None


def license_of(paths: Paths, code: str, music: Path) -> dict | None:
    """The license record of the track file `music`, if it has one."""
    return track_license(paths, code, fingerprint(music))


def description_credit(paths: Paths, code: str) -> str | None:
    """The credit line the release stage puts in the Master's description, below the Sources: the exact
    credit of the track the Master used. None before a Master, when the track has no license record,
    or when its license asks for no credit."""
    path = paths.master_record(code)
    if not path.exists():
        return None
    used = read_record(path, f"{code}'s Master record", schema=1)["music"]
    license = track_license(paths, code, used)
    return license["credit"] if license else None
