"""Where everything lives.

Two roots, each overridable by an environment variable:

- content root (MEDIA_PIPELINE_CONTENT): text the creator reviews and the
  pipeline's records. Lives in the repo: Idea Inbox, Production registry,
  Production Docs, the creator's papers list, the Style Guide, the measured
  speaking pace.
- data root (MEDIA_PIPELINE_DATA): media files, the Narration Drop, the Music
  Drop, model weights and the Remotion working copy. Lives outside OneDrive.

Plus two files in the repo, each also overridable: the inputs to the Timed
Script's length and cost estimates (MEDIA_PIPELINE_ESTIMATES, at
<repo>/config/estimates.toml), and the channel brand every render reads
(MEDIA_PIPELINE_BRAND, at <repo>/brand/brand.json).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from media_pipeline.errors import ConfigError
from media_pipeline.layout import LANDSCAPE, LAYOUTS

__all__ = ["ConfigError", "Paths", "load_paths", "replaced_dir", "staging_dir"]

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONTENT_ROOT = REPO_ROOT / "content"
DEFAULT_DATA_ROOT = Path(r"C:\media_pipeline_data")
DEFAULT_ESTIMATES = REPO_ROOT / "config" / "estimates.toml"
DEFAULT_BRAND = REPO_ROOT / "brand" / "brand.json"

CONTENT_ENV = "MEDIA_PIPELINE_CONTENT"
DATA_ENV = "MEDIA_PIPELINE_DATA"
ESTIMATES_ENV = "MEDIA_PIPELINE_ESTIMATES"
BRAND_ENV = "MEDIA_PIPELINE_BRAND"


@dataclass(frozen=True)
class Paths:
    content_root: Path
    data_root: Path
    estimates: Path = DEFAULT_ESTIMATES  # speaking pace default and cost rates for Timed Script estimates
    brand: Path = DEFAULT_BRAND  # the channel brand: title cards and captions in every render

    @property
    def idea_inbox(self) -> Path:
        return self.content_root / "idea-inbox.md"

    @property
    def registry(self) -> Path:
        return self.content_root / "registry.json"

    @property
    def creator_papers(self) -> Path:
        return self.content_root / "creator-papers.md"

    @property
    def style_guide(self) -> Path:
        """The creator-approved rules every Timed Script follows; the creator edits it."""
        return self.content_root / "style-guide.md"

    @property
    def speaking_pace(self) -> Path:
        """The creator's measured speaking pace, written by the Narration stage once it has measured one."""
        return self.content_root / "speaking-pace.json"

    @property
    def pace_sample_sheet(self) -> Path:
        """The paragraph the creator reads for a Pace Sample, and how. Generated, never edited;
        beside speaking-pace.json, which OneDrive syncs to the phone."""
        return self.content_root / "pace-sample.md"

    @property
    def trend_report(self) -> Path:
        """The last Trend check's report (spec 59): each niche's Productions and scores, its best, the
        pick and the trend sources. Generated, the one copy of its words; the next check replaces it."""
        return self.content_root / "trend-report.md"

    def production_doc(self, code: str) -> Path:
        return self.content_root / "productions" / code / "production-doc.md"

    def research_brief(self, code: str) -> Path:
        """The checked Research Brief as JSON, which later stages read (never the doc)."""
        return self.content_root / "productions" / code / "research-brief.json"

    def timed_script(self, code: str) -> Path:
        """The checked Timed Script as JSON, which later stages read (never the doc)."""
        return self.content_root / "productions" / code / "timed-script.json"

    def reading_sheet(self, code: str) -> Path:
        """The Reading Sheet: the approved Timed Script's words for the creator to read aloud (after
        a reopen, only the lines to record again). Generated beside the doc (synced to the phone),
        read-only: the one sheet to read from, as the doc is the one copy to edit."""
        return self.content_root / "productions" / code / "reading-sheet.md"

    def copies_record(self, code: str) -> Path:
        """The stored hash of each generated copy of the script's words as last written (the doc's
        `## Timed Script`, the Reading Sheet), so writing one again never loses the creator's changes."""
        return self.content_root / "productions" / code / "copies.json"

    def reopened_dir(self, code: str, number: int) -> Path:
        """The Timed Script and Research Brief as approved before reopen `number` (1, 2, ...):
        what the later stages built before it were built from, compared once the new one is approved."""
        return self.content_root / "productions" / code / "reopened" / str(number)

    def narration_record(self, code: str) -> Path:
        """The Narration stage's record: each Segment's and Hook's clean Narration, its line
        timings, and the lines not found. Later stages read it (never the doc)."""
        return self.content_root / "productions" / code / "narration.json"

    @property
    def narration_drop(self) -> Path:
        """Where the creator's recordings arrive, each named after its Production (P001-....m4a).
        Local for now; the Drive Narration Drop is synced into it later (ticket 06)."""
        return self.data_root / "narration-drop"

    @property
    def pace_sample_dir(self) -> Path:
        """The Pace Sample's working files: its kept words (`transcripts/`), as a Production's are."""
        return self.data_root / "pace-sample"

    @property
    def models_dir(self) -> Path:
        """Downloaded model weights (Whisper, the word aligner)."""
        return self.data_root / "models"

    def media_dir(self, code: str) -> Path:
        return self.data_root / "productions" / code

    def research_dir(self, code: str) -> Path:
        """Full text read for the Research Brief, and the log of copies read."""
        return self.media_dir(code) / "research"

    def research_log(self, code: str) -> Path:
        """The log of every full-text copy `research fetch` saved, which the Research Brief is checked against."""
        return self.research_dir(code) / "fetched.json"

    def narration_dir(self, code: str) -> Path:
        """Clean Narration: one WAV per Segment (seg1.wav, ...) and per Hook (short1.hook.wav, ...)."""
        return self.media_dir(code) / "narration"

    def transcripts_dir(self, code: str) -> Path:
        """The words heard in each of a Production's recordings, kept between Narration runs (one
        file per recording, by its sha256). Beside the narration folder, which each run replaces whole."""
        return self.media_dir(code) / "transcripts"

    def master_record(self, code: str) -> Path:
        """The render stage's record of the Master: its file, length, chapters, music and the
        sentences cut to fit 7 minutes. Later stages read it (never the doc)."""
        return self.content_root / "productions" / code / "master.json"

    def graphics_record(self, code: str) -> Path:
        """The Graphics stage's record: each chart and map Shot built (its data, its Source, its
        16:9 and 9:16 assets and stills) or skipped. Later stages read it (never the doc)."""
        return self.content_root / "productions" / code / "graphics.json"

    def graphics_dir(self, code: str) -> Path:
        """Each graphic Shot's assets (`seg3.shot1.16x9.json`, `seg3.shot1.9x16.json`), their still
        previews (`.png`), and the raw data responses they were built from (`raw/`)."""
        return self.media_dir(code) / "graphics"

    def scenes_source(self, code: str) -> Path:
        """The scenes Claude writes, one per Shot (`seg3.shot1.tsx`): Remotion components in the
        drawing kit's style (remotion/src/kit), kept with the text the creator reviews."""
        return self.content_root / "productions" / code / "scenes"

    def scenes_record(self, code: str) -> Path:
        """The Scenes stage's record: each scene checked (its file's fingerprint, its stills) and
        the Shots left showing a title card. The Master and Shorts read it (never the doc)."""
        return self.content_root / "productions" / code / "scenes.json"

    def scenes_dir(self, code: str) -> Path:
        """Each scene's still previews (`seg3.shot1.16x9.1.png`, ...)."""
        return self.media_dir(code) / "scenes"

    @property
    def music_drop(self) -> Path:
        """Where the creator puts each Production's music track, named after it (P001-....mp3)."""
        return self.data_root / "music-drop"

    @property
    def music_candidates(self) -> Path:
        """Tracks fetched for the creator to audition, apart from the Music Drop. Only the creator's
        choice moves one into the Drop (`render music`)."""
        return self.data_root / "music-candidates"

    def music_record(self, code: str) -> Path:
        """The Production's music record: each track `render music` put in the Music Drop, by name and
        SHA-256, with its license record (source, title, artist, license, its URL, credit)."""
        return self.content_root / "productions" / code / "music.json"

    @property
    def remotion_dir(self) -> Path:
        """The Remotion working copy: the repo's remotion/ source, installed (node_modules,
        headless Chrome) and rendered from here, outside OneDrive."""
        return self.data_root / "remotion"

    def master_dir(self, code: str, layout: str = LANDSCAPE.name) -> Path:
        """The rendered Master (master.mp4), the timeline it was rendered from, and the audio
        Remotion played. A 9:16 layout check goes in a folder of its own."""
        return self.media_dir(code) / ("master" if layout == LANDSCAPE.name else "master-" + LAYOUTS[layout].slug)

    def shorts_record(self, code: str) -> Path:
        """The render stage's record of the Shorts: each one's file, length, Hook, Shots, the sentences
        cut to fit 60 seconds and what waits for Release Approval. Later stages read it (never the doc)."""
        return self.content_root / "productions" / code / "shorts.json"

    def release_copy(self, code: str) -> Path:
        """The Package stage's Release copy: each video's description and hashtags as written into
        its text file, and the prose they came from. Ticket 16 uploads the files' copy."""
        return self.content_root / "productions" / code / "release-copy.json"

    def descriptions_dir(self, code: str) -> Path:
        """The Release copy's text files, one per video (its title and description), beside the doc."""
        return self.content_root / "productions" / code / "descriptions"

    def description(self, code: str, video: str) -> Path:
        """One video's text file (`video`: master, short1, ...): its title, then its description with
        its hashtags, as plain text to paste into YouTube (a Short's description into an Instagram
        caption too). The copy that counts, which the creator may edit."""
        return self.descriptions_dir(code) / f"{video}.txt"

    @property
    def secrets_dir(self) -> Path:
        """Credentials, outside the repo and OneDrive: the Google OAuth client file and the login."""
        return self.data_root / "secrets"

    @property
    def google_client(self) -> Path:
        """The Desktop OAuth client the creator downloaded from their Personal-mode Google Cloud project."""
        return self.secrets_dir / "google-oauth-client.json"

    @property
    def google_login(self) -> Path:
        """The pipeline's login to the creator's Google account: when it signed in, as whom, and the token."""
        return self.secrets_dir / "google-login.json"

    def shorts_dir(self, code: str) -> Path:
        """The rendered Shorts (short1.mp4, ...), each with the timeline it was rendered from and
        the audio Remotion played (short1/, ...)."""
        return self.media_dir(code) / "shorts"


def staging_dir(folder: Path) -> Path:
    """Where a stage builds a new copy of `folder` (`graphics.new`, ...) before swapping it in."""
    return folder.with_name(folder.name + ".new")


def replaced_dir(folder: Path) -> Path:
    """Where `folder`'s old copy (`graphics.old`, ...) waits while the new one is swapped in."""
    return folder.with_name(folder.name + ".old")


def load_paths(env: Mapping[str, str] | None = None) -> Paths:
    env = os.environ if env is None else env
    content_root = Path(env.get(CONTENT_ENV) or DEFAULT_CONTENT_ROOT)
    data_root = Path(env.get(DATA_ENV) or DEFAULT_DATA_ROOT)
    if _inside_onedrive(data_root, env):
        raise ConfigError(
            f"The media root {data_root} is inside OneDrive. Media must live outside "
            f"OneDrive; set {DATA_ENV} to a folder such as {DEFAULT_DATA_ROOT}."
        )
    estimates = Path(env.get(ESTIMATES_ENV) or DEFAULT_ESTIMATES)
    brand = Path(env.get(BRAND_ENV) or DEFAULT_BRAND)
    return Paths(content_root=content_root, data_root=data_root, estimates=estimates, brand=brand)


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
