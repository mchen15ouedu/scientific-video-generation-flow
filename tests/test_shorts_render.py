"""The real renderer and ffmpeg on an 8-second Short. Slow: deselected by default; run with
`pytest -m slow`. Skipped when Node or ffmpeg is missing.

Remotion runs from the installed working copy under the data root: `MEDIA_PIPELINE_DATA`'s
`remotion/` when that is set (a sample data root whose `remotion/node_modules` is a junction to
an installed one), else `C:\\media_pipeline_data\\remotion`. Everything it writes goes to a temp folder.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from test_master_render import probe, write_wav

from media_pipeline import audio, brand, captions, remotion, short_timeline
from media_pipeline.errors import PipelineError
from media_pipeline.paths import DEFAULT_BRAND, DEFAULT_DATA_ROOT, Paths

pytestmark = pytest.mark.slow

REAL_FFMPEG = audio._run  # captured before the autouse `no_media_tools` fixture blocks them
REAL_NODE = remotion._run
WIDTH, HEIGHT = short_timeline.SIZE


@pytest.fixture
def tools(monkeypatch, tmp_path) -> Paths:
    try:
        audio.ffmpeg_path()
        remotion.node_path()
    except PipelineError as error:
        pytest.skip(str(error))
    monkeypatch.setattr("media_pipeline.audio._run", REAL_FFMPEG)
    monkeypatch.setattr("media_pipeline.remotion._run", REAL_NODE)
    data_root = Path(os.environ.get("MEDIA_PIPELINE_DATA") or DEFAULT_DATA_ROOT)
    paths = Paths(content_root=tmp_path / "content", data_root=data_root)
    remotion.prepare(paths)
    return paths


def words(text: str, start: float, end: float) -> list[dict]:
    """The words of `text` spread evenly from `start` to `end` seconds, as the Narration records them."""
    tokens = text.split()
    step = (end - start) / len(tokens)
    return [{"text": t, "start": round(start + n * step, 3), "end": round(start + (n + 0.8) * step, 3)}
            for n, t in enumerate(tokens)]


def one_short() -> tuple[dict, dict]:
    """A Timed Script and Narration record whose one Short is a 2-second Hook and a 5-second
    evidence Segment of two sentences, each under a Shot of its own."""
    lines = [("seg1.l1", "Roots hold the soil together.", 0.0, 2.5), ("seg1.l2", "Bare banks wear away.", 2.5, 5.0)]
    hook = "Roots slow rivers down."
    script = {
        "code": "P900",
        "segments": [{
            "id": "seg1", "role": "evidence", "title": "Plants hold the banks",
            "lines": [{"id": i, "text": text} for i, text, _, _ in lines],
            "shots": [{"id": "seg1.shot1", "kind": "chart", "lines": ["seg1.l1"]},
                      {"id": "seg1.shot2", "kind": "stock", "lines": ["seg1.l2"]}],
        }],
        "shorts": [{"id": "short1", "segments": ["seg1"], "question": "Why do roots matter?",
                    "hook": {"id": "short1.hook", "text": hook}}],
    }
    narration = {
        "segments": [{"id": "seg1", "file": "seg1.wav", "seconds": 5.0,
                      "lines": [{"id": i, "start": s, "end": e, "words": words(text, s + 0.25, e - 0.25)}
                                for i, text, s, e in lines]}],
        "hooks": [{"id": "short1.hook", "short": "short1", "file": "short1.hook.wav", "seconds": 2.0,
                   "lines": [{"id": "short1.hook", "start": 0.0, "end": 2.0, "words": words(hook, 0.25, 1.75)}]}],
    }
    return script, narration


def frame_rgb(video: Path, t: float, box: tuple[float, float, float, float]) -> bytes:
    """The RGB pixels of the frame at `t` seconds inside `box` (x, y, w, h as fractions of the frame)."""
    x, y, w, h = (round(v * size) for v, size in zip(box, (WIDTH, HEIGHT, WIDTH, HEIGHT)))
    done = subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-ss", str(t), "-i", str(video), "-frames:v", "1",
                           "-vf", f"crop={w}:{h}:{x}:{y}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          capture_output=True, check=True)
    return done.stdout


def mean_rgb(pixels: bytes) -> tuple[float, float, float]:
    n = len(pixels) // 3
    return tuple(sum(pixels[c::3]) / n for c in range(3))


def count(pixels: bytes, test) -> int:
    return sum(1 for n in range(0, len(pixels), 3) if test(pixels[n], pixels[n + 1], pixels[n + 2]))


def test_a_short_renders_natively_in_9_16_with_its_hook_card_a_9_16_shot_shown_whole_and_word_timed_captions(
    tmp_path, tools
):
    script, narration = one_short()
    public = tmp_path / "public"
    for part in narration["segments"] + narration["hooks"]:
        write_wav(public / "narration" / part["file"], part["seconds"])
    chart = public / "shots" / "seg1.shot1.png"  # a 9:16 graphic: solid red
    chart.parent.mkdir(parents=True)
    subprocess.run([audio.ffmpeg_path(), "-hide_banner", "-y", "-f", "lavfi", "-i", f"color=c=red:s={WIDTH}x{HEIGHT}",
                    "-frames:v", "1", str(chart)], check=True, capture_output=True)
    style = captions.layout(brand.captions(DEFAULT_BRAND), WIDTH, HEIGHT)
    laid_out = short_timeline.build(script, narration, "short1", title_card=brand.title_card(DEFAULT_BRAND),
                                    caption_style=style, music_file="music.wav",
                                    assets={"seg1.shot1": "shots/seg1.shot1.png"})
    track = tmp_path / "P900-calm.wav"
    write_wav(track, 4.0, tone=220.0, channels=2)
    audio.level_music(track, public / "music.wav", laid_out["seconds"])
    props = tmp_path / "timeline.json"
    props.write_text(json.dumps(laid_out), encoding="utf-8")
    out = tmp_path / "short1.mp4"

    report = remotion.render(tools, composition="Short", timeline=props, public=public, out=out, concurrency=2)

    found = probe(out)
    assert (found["codec"], found["size"], found["audio"], found["pixels"]) == ("h264", (1080, 1920), True, "yuv420p")
    assert found["seconds"] == pytest.approx(laid_out["seconds"], abs=0.1)
    assert 0 < report["peak_memory_gb"] < remotion.MEMORY_LIMIT_GB
    white = lambda r, g, b: r > 220 and g > 220 and b > 220  # noqa: E731
    assert count(frame_rgb(out, 1.0, (0.08, 0.34, 0.78, 0.2)), white) > 500  # the Hook's card asks the question
    for corner in ((0, 0, 0.1, 0.1), (0.9, 0.9, 0.1, 0.1), (0, 0.9, 0.1, 0.1)):  # the chart, edge to edge
        r, g, b = mean_rgb(frame_rgb(out, 3.0, corner))
        assert r > 200 and g < 60 and b < 60, corner
    caption_box = (0.15, 0.62, 0.7, 0.09)
    speaking = frame_rgb(out, 0.6, caption_box)  # the Hook's first word: white words, the spoken one yellow
    assert count(speaking, white) > 200
    assert count(speaking, lambda r, g, b: r > 200 and g > 170 and b < 90) > 100
    tail = frame_rgb(out, laid_out["seconds"] - 0.3, caption_box)  # after the last word: no caption
    assert count(tail, lambda r, g, b: r > 150 or g > 150 or b > 150) == 0
