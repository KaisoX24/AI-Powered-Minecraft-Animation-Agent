"""Unit tests for MineImatorProject Phase 1 scene, keyframe, and validation APIs."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from ai_powered_minecraft_animation_agent.mineimator import (
    AssetCatalog,
    MineImatorProject,
    compute_look_at_rotation,
)
from ai_powered_minecraft_animation_agent.mineimator.constants import HUMAN_PARTS


def _build_mock_catalog(tmp_path: Path) -> AssetCatalog:
    midata = {
        "version": "1.20.2",
        "characters": [
            {"name": "creeper", "file": "creeper.mimodel", "default_state": ""},
        ],
        "blocks": [{"name": "oak_log", "default_state": "axis=y"}],
    }
    midata_path = tmp_path / "1.20.2.midata"
    midata_path.write_text(json.dumps(midata), encoding="utf-8")

    creeper_model = {
        "name": "creeper",
        "parts": [
            {"name": "body", "parts": [{"name": "head"}]},
            {"name": "leg_fl"},
            {"name": "leg_fr"},
        ],
    }
    with zipfile.ZipFile(tmp_path / "1.20.2.zip", "w") as zf:
        zf.writestr("models/creeper.mimodel", json.dumps(creeper_model))
    return AssetCatalog.from_file(midata_path)


def test_create_scene_with_all_primitives_and_overview(tmp_path: Path) -> None:
    catalog = _build_mock_catalog(tmp_path)
    target = tmp_path / "scene.miproject"
    proj = MineImatorProject.create(target, name="ThumbnailScene", width=1920, height=1080, tempo=24)

    folder = proj.add_folder("Characters")
    steve = proj.add_character("Steve", pos=(0.0, 0.0, 0.0), parent=folder.id)
    creeper = proj.add_character("Creeper", model="creeper", pos=(32.0, 16.0, 0.0), parent=folder.id, catalog=catalog)
    floor = proj.add_block("Floor", "oak_log", repeat=(4, 4, 1), pos=(-32.0, -32.0, -16.0), catalog=catalog)
    sword = proj.add_item("Sword", "diamond_sword", parent=steve.id)
    light = proj.add_light("KeyLight", light_type="spotlight", pos=(32.0, -48.0, 48.0), strength=1.5)
    cam = proj.add_camera(
        "MainCam",
        pos=(0.0, -80.0, 24.0),
        look_at=(0.0, 0.0, 16.0),
        fov=40.0,
        set_main_camera=True,
    )

    assert len(proj.parts_of(steve.id)) == len(HUMAN_PARTS)
    assert [p.model_part_name for p in proj.parts_of(creeper.id)] == ["body", "head", "leg_fl", "leg_fr"]
    assert proj.validate() == []

    proj.set_background(sky_time=45, biome="plains")
    proj.set_render(render_samples=32, render_shadows=True)
    proj.set_values(light.id, {"LIGHT_COLOR": "#FFE4B5"})
    proj.set_keyframe(steve.id, 0, {"POS_X": 0.0})
    proj.set_keyframe(steve.id, 24, {"POS_X": 16.0}, transition="easeinoutquad")

    proj.save()
    reloaded = MineImatorProject.load(target)
    overview = reloaded.get_overview()
    assert overview["name"] == "ThumbnailScene"
    assert overview["main_camera"] == cam.id
    assert overview["resolution"] == [1920, 1080]
    assert floor.id in [t["id"] for t in overview["timelines"]]
    assert sword.id in [t["id"] for t in overview["timelines"]]
    assert next(t for t in overview["timelines"] if t["id"] == steve.id)["keyframe_frames"] == [0, 24]


def test_keyframe_validation_and_delete_timeline(tmp_path: Path) -> None:
    proj = MineImatorProject.create(tmp_path / "kftest.miproject")
    steve = proj.add_character("Steve")

    with pytest.raises(ValueError, match="Frame must be >= 0"):
        proj.set_keyframe(steve.id, -1, {"POS_X": 0.0})
    with pytest.raises(ValueError, match="Invalid transition"):
        proj.set_keyframe(steve.id, 5, {"POS_X": 0.0}, transition="warp")
    with pytest.raises(ValueError, match="Unknown Mine-imator value key"):
        proj.set_keyframe(steve.id, 5, {"FAKE_KEY": 1.0})

    proj.set_keyframe(steve.id, 10, {"POS_Y": 5.0})
    assert proj.delete_keyframe(steve.id, 10) is True
    assert proj.delete_keyframe(steve.id, 10) is False

    removed = proj.delete_timeline(steve.id)
    assert steve.id in removed
    assert proj.timelines == []
    assert proj.validate() == []


def test_save_creates_backup_and_undo_restores(tmp_path: Path) -> None:
    target = tmp_path / "anim.miproject"
    proj = MineImatorProject.create(target, name="V1")
    proj.save()

    proj.add_camera("Cam1")
    backup_path = proj.save()
    assert backup_path is not None and backup_path.exists()
    assert len(MineImatorProject.load(target).by_type("camera")) == 1

    proj.undo()
    assert len(MineImatorProject.load(target).by_type("camera")) == 0


def test_validate_catches_orphaned_parent_and_bad_transition(tmp_path: Path) -> None:
    proj = MineImatorProject.create(tmp_path / "broken.miproject")
    cam = proj.add_camera("Cam")
    cam.parent = "MISSING_PARENT"
    cam.keyframes[-5] = {"POS_X": 1.0}
    cam.keyframes[10] = {"TRANSITION": "not_real"}

    problems = proj.validate()
    assert any("orphaned parent" in p for p in problems)
    assert any("negative keyframe" in p for p in problems)
    assert any("invalid transition" in p for p in problems)

    with pytest.raises(ValueError, match="refusing to save invalid project"):
        proj.save()


def test_look_at_rotation() -> None:
    assert compute_look_at_rotation((0.0, -64.0, 16.0), (0.0, 0.0, 16.0)) == (0.0, 0.0, 0.0)
    rx, _, rz = compute_look_at_rotation((-64.0, 0.0, 16.0), (0.0, 0.0, 16.0))
    assert rx == 0.0 and rz == 90.0
