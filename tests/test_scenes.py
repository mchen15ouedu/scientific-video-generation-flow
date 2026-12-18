"""Scenes stage (spec 50): every Shot drawn and animated. `scenes plan P###` lists what to draw,
`scenes check P###` type-checks the scenes Claude wrote, renders stills of each on every canvas
its Shot needs and records them, and the Master and Shorts draw each checked scene over its
Shot, moving on the words spoken over it.

Remotion (its type check and still renderer), ffmpeg and the transcriber are faked at their doors.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from master_samples import drop_music, master_record, narrated_p001
from PIL import Image, ImageDraw

from media_pipeline import remotion, scenes
from media_pipeline.errors import PipelineError
from media_pipeline.paths import load_paths

SCENE = """import React from 'react';
import {Figure, Label, type SceneProps, Stage, useScene} from '../../kit';

const Drawn: React.FC<SceneProps> = (props) => {
	const s = useScene(props);
	return (
		<Stage scene={s}>
			<Figure x={s.W / 2} base={s.H * 0.5} jump={20 * s.bump(s.at('river', 1))} />
			<Label x={s.W / 2} y={s.H * 0.3}>here</Label>
		</Stage>
	);
};

export default Drawn;
"""


class FakeSceneTools:
    """Remotion for scenes: the working copy (a folder), its type check, and its still renderer,
    which draws a stand-in PNG with many colours, or one flat colour for a still named in `blank`."""

    def __init__(self):
        self.batches: list[list[dict]] = []
        self.typechecks = 0
        self.typecheck_error: str | None = None
        self.blank: set[str] = set()

    @property
    def stills(self) -> list[dict]:
        return [still for batch in self.batches for still in batch]

    def prepare(self, paths) -> Path:
        (paths.remotion_dir / "src" / "scenes").mkdir(parents=True, exist_ok=True)
        return paths.remotion_dir

    def typecheck(self, paths, *, log: Path) -> None:
        self.typechecks += 1
        if self.typecheck_error:
            raise PipelineError(self.typecheck_error)

    def render_stills(self, paths, *, jobs: Path) -> dict:
        batch = json.loads(Path(jobs).read_text(encoding="utf-8"))
        self.batches.append(batch)
        for still in batch:
            size = (192, 108) if still["composition"] == "Scene" else (108, 192)
            image = Image.new("RGB", size, "#D6ECF7")
            if Path(still["out"]).name not in self.blank:
                draw = ImageDraw.Draw(image)
                for n in range(12):
                    draw.rectangle([n * 8, n * 4, n * 8 + 20, n * 4 + 20], fill=(20 * n, 255 - 20 * n, 90),
                                   outline="#2E2A28")
            image.save(still["out"])
        return {"stills": len(batch), "peak_memory_gb": 1.3}


@pytest.fixture
def scene_tools(monkeypatch) -> FakeSceneTools:
    fake = FakeSceneTools()
    monkeypatch.setattr("media_pipeline.remotion.node_path", lambda: "node")
    for name in ("prepare", "typecheck", "render_stills"):
        monkeypatch.setattr(f"media_pipeline.remotion.{name}", getattr(fake, name))
    return fake


@pytest.fixture
def narrated(workspace, openalex, narration_tools, render_tools, scene_tools) -> dict:
    """P001 with clean Narration and music. Its Shorts: short1 (seg1, seg2), short2 (seg4), short3 (seg5)."""
    narration = narrated_p001(workspace, openalex, narration_tools)
    drop_music(workspace)
    return narration


def timed_script(workspace) -> dict:
    return json.loads((workspace.content / "productions" / "P001" / "timed-script.json").read_text(encoding="utf-8"))


def shot(workspace, shot_id: str) -> dict:
    return next(s for segment in timed_script(workspace)["segments"] for s in segment["shots"] if s["id"] == shot_id)


def scene_folder(workspace) -> Path:
    return workspace.content / "productions" / "P001" / "scenes"


def write_scene(workspace, shot_id: str, text: str = SCENE) -> Path:
    path = scene_folder(workspace) / f"{shot_id}.tsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def scenes_record(workspace) -> dict:
    return json.loads((workspace.content / "productions" / "P001" / "scenes.json").read_text(encoding="utf-8"))


def record_exists(workspace) -> bool:
    return (workspace.content / "productions" / "P001" / "scenes.json").exists()


def doc(workspace) -> str:
    return (workspace.content / "productions" / "P001" / "production-doc.md").read_text(encoding="utf-8")


def shots_of(timeline: dict) -> dict[str, dict]:
    return {s["id"]: {**s, "segment": segment} for segment in timeline["segments"] for s in segment["shots"]}


def words_of(text: str) -> list[str]:
    return text.split()


# Plan.


def test_plan_lists_every_shot_with_its_direction_words_and_canvases(workspace, narrated):
    out = workspace.run("scenes", "plan", "P001").json()

    by_id = {s["id"]: s for s in out["shots"]}
    assert set(by_id) == {s["id"] for segment in timed_script(workspace)["segments"] for s in segment["shots"]}
    seg2 = by_id["seg2.shot1"]
    assert seg2["direction"] == shot(workspace, "seg2.shot1")["direction"]
    assert seg2["layouts"] == ["16:9", "9:16"] and seg2["short"] == "short1"  # in a Short: both canvases
    assert by_id["seg3.shot1"]["layouts"] == ["16:9"] and by_id["seg3.shot1"]["short"] is None
    assert seg2["seconds"] > 0
    spoken = [word for line in seg2["lines"] for word in words_of(line["text"])]
    assert [word["text"] for word in seg2["words"]] == spoken  # the script's words, as written
    assert all(0 <= word["start"] < word["end"] <= seg2["seconds"] for word in seg2["words"])
    assert seg2["file"] == str(scene_folder(workspace) / "seg2.shot1.tsx") and not seg2["written"]
    assert Path(out["kit"]).is_file() and Path(out["example"]).is_file()


def test_plan_leaves_out_shots_drawn_by_a_chart_or_map_graphic(workspace, narrated, monkeypatch):
    monkeypatch.setattr("media_pipeline.graphics.shot_assets", lambda paths, code: {"seg3.shot1": {}})

    out = workspace.run("scenes", "plan", "P001").json()

    assert "seg3.shot1" not in {s["id"] for s in out["shots"]}
    assert out["graphics"] == ["seg3.shot1"]


def test_plan_refuses_a_production_without_narration(workspace, openalex, narration_tools, scene_tools):
    from narration_samples import approved_p001

    approved_p001(workspace, openalex)

    result = workspace.run("scenes", "plan", "P001")

    assert result.exit_code == 1
    assert "no Narration yet" in result.err


# Check.


def test_check_records_each_scene_with_stills_on_every_canvas_its_shot_needs(workspace, narrated, scene_tools):
    write_scene(workspace, "seg2.shot1")  # in short1
    write_scene(workspace, "seg3.shot1")  # in no Short

    out = workspace.run("scenes", "check", "P001").json()

    assert out["scenes"] == ["seg2.shot1", "seg3.shot1"]
    record = scenes_record(workspace)
    by_shot = {item["shot"]: item for item in record["scenes"]}
    assert set(by_shot["seg2.shot1"]["stills"]) == {"16:9", "9:16"}
    assert set(by_shot["seg3.shot1"]["stills"]) == {"16:9"}
    for item in record["scenes"]:
        for stills in item["stills"].values():
            assert len(stills) == len(scenes.STILL_POINTS)
            assert all(Path(still).is_file() for still in stills)
    assert {still["composition"] for still in scene_tools.stills} == {"Scene", "SceneVertical"}
    assert scene_tools.typechecks == 1
    assert "seg2.shot1" not in record["title_cards"] and "seg4.shot1" in record["title_cards"]
    assert "## Scenes" in doc(workspace)
    assert "seg4.shot1" in doc(workspace).split("## Scenes")[1]  # flagged: a title card


def test_each_still_is_given_the_scenes_words_and_length(workspace, narrated, scene_tools):
    write_scene(workspace, "seg2.shot1")
    planned = {s["id"]: s for s in workspace.run("scenes", "plan", "P001").json()["shots"]}["seg2.shot1"]

    workspace.run("scenes", "check", "P001").json()

    still = scene_tools.stills[0]
    assert still["props"] == {"scene": "seg2.shot1", "seconds": planned["seconds"], "words": planned["words"]}
    assert max(s["frame"] for s in scene_tools.stills) < planned["seconds"] * 30


def test_check_installs_the_scenes_in_the_working_copy(workspace, narrated, scene_tools):
    write_scene(workspace, "seg2.shot1")

    workspace.run("scenes", "check", "P001").json()

    work = load_paths().remotion_dir / "src" / "scenes"
    assert (work / "production" / "seg2_shot1.tsx").read_text(encoding="utf-8") == SCENE
    registry = (work / "registry.ts").read_text(encoding="utf-8")
    assert "import Scene0 from './production/seg2_shot1';" in registry
    assert "'seg2.shot1': Scene0," in registry and "sample: SampleScene," in registry


@pytest.mark.parametrize("name, text, problem", [
    ("seg9.shot9", SCENE, "names no Shot"),
    ("seg2.shot1", SCENE.replace("export default Drawn;", "export {Drawn};"), "no `export default`"),
    ("seg2.shot1", SCENE.replace("'../../kit'", "'../kit'"), "imports '../kit'"),
    ("seg2.shot1", SCENE + "import fs from 'node:fs';\n", "imports 'node:fs'"),
])
def test_a_scene_that_cant_be_used_is_refused_and_nothing_is_written(workspace, narrated, scene_tools, name,
                                                                       text, problem):
    write_scene(workspace, name, text)

    result = workspace.run("scenes", "check", "P001")

    assert result.exit_code == 1
    assert problem in result.err
    assert not record_exists(workspace) and not scene_tools.stills


def test_words_like_from_in_a_comment_or_label_are_not_imports(workspace, narrated, scene_tools):
    write_scene(workspace, "seg2.shot1", SCENE.replace(
        "const Drawn", "// then, from \"in other words\", the tide goes out\nconst label = 'from \"here\"';\nconst Drawn"))

    result = workspace.run("scenes", "check", "P001")

    assert result.exit_code == 0, result.err


def test_a_multiline_or_dynamic_import_of_anything_else_is_refused(workspace, narrated, scene_tools):
    write_scene(workspace, "seg2.shot1", SCENE + "import {\n\treadFileSync,\n} from 'node:fs';\nconst m = import('left-pad');\n")

    result = workspace.run("scenes", "check", "P001")

    assert result.exit_code == 1
    assert "imports 'node:fs'" in result.err and "imports 'left-pad'" in result.err


def test_a_scene_for_a_shot_with_a_graphic_is_refused(workspace, narrated, scene_tools, monkeypatch):
    monkeypatch.setattr("media_pipeline.graphics.shot_assets", lambda paths, code: {"seg3.shot1": {}})
    write_scene(workspace, "seg3.shot1")

    result = workspace.run("scenes", "check", "P001")

    assert result.exit_code == 1
    assert "seg3.shot1 is a chart or map Shot with a graphic" in result.err


def test_check_with_no_scenes_says_where_to_write_them(workspace, narrated, scene_tools):
    result = workspace.run("scenes", "check", "P001")

    assert result.exit_code == 1
    assert "No scenes yet" in result.err and str(scene_folder(workspace)) in result.err


def test_a_type_error_names_the_file_claude_wrote(workspace, narrated, scene_tools):
    write_scene(workspace, "seg2.shot1")
    scene_tools.typecheck_error = ("TypeScript found errors:\nsrc/scenes/production/seg2_shot1.tsx(7,4): error TS2322: "
                                   "Type 'string' is not assignable to type 'number'.")

    result = workspace.run("scenes", "check", "P001")

    assert result.exit_code == 1
    assert "seg2.shot1.tsx(7,4): error TS2322" in result.err
    assert not record_exists(workspace) and not scene_tools.stills


def test_a_still_showing_one_flat_colour_fails_the_check(workspace, narrated, scene_tools):
    write_scene(workspace, "seg2.shot1")
    scene_tools.blank = {"seg2.shot1.9x16.2.png"}

    result = workspace.run("scenes", "check", "P001")

    assert result.exit_code == 1
    assert "seg2.shot1.9x16.2.png" in result.err and "drew nothing" in result.err
    assert not record_exists(workspace)
    assert not (workspace.media / "productions" / "P001" / "scenes").exists()


def test_a_failed_render_writes_nothing(workspace, narrated, scene_tools, monkeypatch):
    write_scene(workspace, "seg2.shot1")

    def fail(paths, *, jobs):
        raise PipelineError("Remotion failed (stills.mjs):\nTypeError: x is undefined")

    monkeypatch.setattr("media_pipeline.remotion.render_stills", fail)

    result = workspace.run("scenes", "check", "P001")

    assert result.exit_code == 1
    assert "x is undefined" in result.err
    assert not record_exists(workspace)


# The Master and Shorts.


def test_the_master_draws_each_checked_scene_on_the_words_spoken_over_it(workspace, narrated, scene_tools,
                                                                         render_tools):
    write_scene(workspace, "seg2.shot1")
    workspace.run("scenes", "check", "P001").json()
    planned = {s["id"]: s for s in workspace.run("scenes", "plan", "P001").json()["shots"]}

    workspace.run("render", "master", "P001").json()

    shots = shots_of(render_tools.timeline)
    assert shots["seg2.shot1"]["scene"] == {"id": "seg2.shot1", "words": planned["seg2.shot1"]["words"]}
    assert shots["seg3.shot1"]["scene"] is None  # no scene: its title card shows
    record = master_record(workspace)
    assert record["scenes"] == ["seg2.shot1"]
    flag = next(flag for flag in record["flags"] if "show a title card" in flag)
    assert "seg3.shot1" in flag and "seg2.shot1" not in flag
    work = load_paths().remotion_dir / "src" / "scenes"
    assert "'seg2.shot1': Scene0," in (work / "registry.ts").read_text(encoding="utf-8")


def test_a_master_without_scenes_flags_every_shot_showing_a_title_card(workspace, narrated, render_tools):
    workspace.run("render", "master", "P001").json()

    record = master_record(workspace)
    assert record["scenes"] == []
    flag = next(flag for flag in record["flags"] if "show a title card" in flag)
    assert "seg1.shot1" in flag and "Release Approval" in flag


def test_a_scene_changed_since_its_check_is_refused_until_checked_again(workspace, narrated, scene_tools,
                                                                        render_tools):
    path = write_scene(workspace, "seg2.shot1")
    workspace.run("scenes", "check", "P001").json()
    path.write_text(SCENE.replace("here", "there"), encoding="utf-8")

    result = workspace.run("render", "master", "P001")

    assert result.exit_code == 1
    assert "seg2.shot1 (changed)" in result.err and "scenes check P001" in result.err
    assert not render_tools.renders


def test_scenes_checked_on_an_older_narration_are_refused_until_checked_again(workspace, narrated, scene_tools,
                                                                             render_tools):
    write_scene(workspace, "seg2.shot1")
    workspace.run("scenes", "check", "P001").json()
    record = workspace.content / "productions" / "P001" / "narration.json"
    narration = json.loads(record.read_text(encoding="utf-8"))
    narration["segments"][1]["lines"][0]["end"] += 0.5  # Narration processed again, with new timing
    record.write_text(json.dumps(narration, indent=1), encoding="utf-8")

    result = workspace.run("render", "master", "P001")

    assert result.exit_code == 1
    assert "Narration changed since `scenes check P001`" in result.err
    assert not render_tools.renders
    workspace.run("scenes", "check", "P001").json()
    assert workspace.run("render", "master", "P001").exit_code == 0


def test_a_scene_added_since_the_check_is_refused_until_checked(workspace, narrated, scene_tools, render_tools):
    write_scene(workspace, "seg2.shot1")
    workspace.run("scenes", "check", "P001").json()
    write_scene(workspace, "seg3.shot1")

    result = workspace.run("render", "master", "P001")

    assert result.exit_code == 1
    assert "seg3.shot1 (not checked yet)" in result.err


def test_each_short_draws_its_shots_scenes_natively_on_its_own_timing(workspace, narrated, scene_tools,
                                                                      render_tools):
    write_scene(workspace, "seg2.shot1")  # short1
    write_scene(workspace, "seg4.shot1")  # short2
    workspace.run("scenes", "check", "P001").json()

    workspace.run("render", "shorts", "P001").json()

    renders = {Path(render["out"]).stem: render["timeline"] for render in render_tools.renders}
    visual = next(v for v in renders["short1"]["visuals"] if "seg2.shot1" in v["shots"])
    assert visual["scene"]["id"] == "seg2.shot1"
    words = visual["scene"]["words"]
    assert words and all(0 <= w["start"] <= visual["end"] - visual["start"] for w in words)
    spoken = [w for line in shot(workspace, "seg2.shot1")["lines"]
              for w in words_of(next(l["text"] for seg in timed_script(workspace)["segments"]
                                     for l in seg["lines"] if l["id"] == line))]
    assert [w["text"] for w in words] == spoken
    record = json.loads((workspace.content / "productions" / "P001" / "shorts.json").read_text(encoding="utf-8"))
    layouts = {s["id"]: s["layout"] for short in record["shorts"] for s in short["shots"]}
    assert layouts["seg2.shot1"] == "scene" and layouts["seg4.shot1"] == "scene"
    assert layouts["seg1.shot1"] == "title card"
    short1 = next(short for short in record["shorts"] if short["id"] == "short1")
    assert any("seg1.shot1" in flag and "title card" in flag for flag in short1["flags"])


def test_a_scene_never_merges_with_the_title_cards_beside_it(workspace, narrated, scene_tools, render_tools):
    write_scene(workspace, "seg5.shot1")  # short3's first Shot; seg5.shot2 after it has no scene
    workspace.run("scenes", "check", "P001").json()

    workspace.run("render", "shorts", "P001").json()

    short3 = next(r["timeline"] for r in render_tools.renders if Path(r["out"]).stem == "short3")
    by_shot = {s: v for v in short3["visuals"] for s in v["shots"]}
    assert by_shot["seg5.shot1"]["shots"] == ["seg5.shot1"]
    assert by_shot["seg5.shot2"]["scene"] is None


def test_install_refuses_a_file_not_named_after_a_shot(tmp_path, workspace):
    paths = load_paths()
    stray = tmp_path / "intro.tsx"
    stray.write_text(SCENE, encoding="utf-8")

    with pytest.raises(PipelineError, match="not named after a Shot"):
        scenes.install(paths, {"intro": stray})


def test_typecheck_lists_every_typescript_error(tmp_path, monkeypatch):
    log = tmp_path / "typecheck.log"

    def fail(args, *, cwd, log):
        log.write_text("src/a.tsx(1,1): error TS1: one\nnoise\nsrc/b.tsx(2,2): error TS2: two\n", encoding="utf-8")
        raise PipelineError("Remotion failed")

    monkeypatch.setattr("media_pipeline.remotion._run", fail)
    monkeypatch.setattr("media_pipeline.remotion.node_path", lambda: "node")

    with pytest.raises(PipelineError) as raised:
        remotion.typecheck(load_paths(), log=log)

    assert "src/a.tsx(1,1): error TS1: one\nsrc/b.tsx(2,2): error TS2: two" in str(raised.value)
    assert "noise" not in str(raised.value)


# A Production approved before specs 36 and 38: no question chain, no Reveal, no conjecture marks.


def made_old(workspace) -> None:
    """P001's records as an approved Production from before specs 36 and 38 left them: the Brief has
    no question chain (so no Reveal), the Timed Script no conjecture or Reveal marks and no Segment
    marked evidence only."""
    folder = workspace.content / "productions" / "P001"
    brief_path, script_path = folder / "research-brief.json", folder / "timed-script.json"
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    brief.pop("chain")
    brief_path.write_text(json.dumps(brief, indent=2), encoding="utf-8")
    script = json.loads(script_path.read_text(encoding="utf-8"))
    for segment in script["segments"]:
        segment.pop("evidence", None)
        for line in segment["lines"]:
            line.pop("conjecture", None)
            line.pop("reveal", None)
    for short in script["shorts"]:
        short["hook"].pop("conjecture", None)
        short["hook"].pop("reveal", None)
    script_path.write_text(json.dumps(script, indent=2), encoding="utf-8")


def test_a_production_approved_before_the_question_chain_and_the_reveal_goes_through_every_later_stage(
        workspace, openalex, narration_tools, render_tools, data_services, still_tools, scene_tools, monkeypatch):
    from graphics_samples import build, graphics_ready_p001
    from narration_samples import drop, read_everything

    graphics_ready_p001(workspace, openalex)
    made_old(workspace)

    with monkeypatch.context() as graphics_stills:  # the graphics' own still renderer, then the scenes'
        graphics_stills.setattr("media_pipeline.remotion.render_stills", still_tools.render_stills)
        built = build(workspace)
    assert built.exit_code == 0, built.err
    assert workspace.run("narration", "sheet", "P001").exit_code == 0
    drop(workspace, narration_tools, "P001-narration.m4a", read_everything(workspace))
    made = workspace.run("narration", "process", "P001")
    assert made.exit_code == 0, made.err
    drop_music(workspace)
    planned = workspace.run("scenes", "plan", "P001")
    assert planned.exit_code == 0, planned.err
    for shot_id in [item["id"] for item in planned.json()["shots"]][:2]:
        write_scene(workspace, shot_id)
    checked = workspace.run("scenes", "check", "P001")
    assert checked.exit_code == 0, checked.err
    master = workspace.run("render", "master", "P001")
    assert master.exit_code == 0, master.err
    shorts = workspace.run("render", "shorts", "P001")
    assert shorts.exit_code == 0, shorts.err

    assert workspace.run("status", "P001").json()["script_approved"] is True  # never re-checked against newer rules
    assert len(master_record(workspace)["scenes"]) == 2
