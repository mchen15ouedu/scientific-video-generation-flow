"""Fakes of Remotion and of ffmpeg's music levelling, swapped in at the pipeline's doors.

The fake renderer reads the timeline JSON it is handed (the contract between the Python
render stage and the Remotion project), keeps it for the test, notes the audio files in
the public folder, and writes a stand-in video. The fake still renderer keeps each batch of
stills (the Sources card's, spec 40) and writes a stand-in PNG for each. The fake
`level_music` writes a silent WAV as long as it was asked for. The fake `music_loop` says what
ffmpeg would measure of a track (spec 46): what the test set in `tracks`, else the track's own
length with no ending fade.
"""

from __future__ import annotations

import json
from pathlib import Path

from fake_narration import wav_seconds, write_silent_wav


class FakeRenderTools:
    def __init__(self):
        self.renders: list[dict] = []  # {"composition", "timeline", "public", "out", "concurrency"}
        self.levelled: list[dict] = []  # {"source", "seconds"}
        self.tracks: dict[str, dict] = {}  # music track name -> what `music_loop` measures: {"seconds", "loop_end"}
        self.still_batches: list[list[dict]] = []  # each {"composition", "props", "out", "frame"}
        self.peak_memory_gb = 2.5
        self.prepared = 0
        self.fail_with: Exception | None = None  # set to make the next render fail

    @property
    def timeline(self) -> dict:
        """The timeline of the last render."""
        return self.renders[-1]["timeline"]

    def node_path(self) -> str:
        return "node"

    def ffmpeg_path(self) -> str:
        return "ffmpeg"

    def prepare(self, paths) -> Path:
        self.prepared += 1
        return paths.remotion_dir

    def render(self, paths, *, composition: str, timeline: Path, public: Path, out: Path, concurrency: int) -> dict:
        self.renders.append(
            {
                "composition": composition,
                "timeline": json.loads(Path(timeline).read_text(encoding="utf-8")),
                "public": sorted(p.relative_to(public).as_posix() for p in Path(public).rglob("*") if p.is_file()),
                "out": Path(out),
                "concurrency": concurrency,
            }
        )
        if self.fail_with is not None:
            Path(out).write_bytes(b"half a video")
            raise self.fail_with
        Path(out).write_bytes(b"fake mp4")
        return {"peak_memory_gb": self.peak_memory_gb}

    @property
    def stills(self) -> list[dict]:
        """Every still asked for, in order."""
        return [still for batch in self.still_batches for still in batch]

    def render_stills(self, paths, *, jobs: Path) -> dict:
        batch = json.loads(Path(jobs).read_text(encoding="utf-8"))
        self.still_batches.append(batch)
        for still in batch:
            Path(still["out"]).write_bytes(b"\x89PNG fake still")
        return {"stills": len(batch), "peak_memory_gb": 1.0}

    def level_music(self, source: Path, out: Path, seconds: float) -> None:
        self.levelled.append({"source": Path(source).name, "seconds": seconds})
        write_silent_wav(Path(out), seconds)

    def music_loop(self, source: Path) -> dict:
        if Path(source).name in self.tracks:
            return self.tracks[Path(source).name]
        seconds = wav_seconds(Path(source))
        return {"seconds": seconds, "loop_end": seconds}
