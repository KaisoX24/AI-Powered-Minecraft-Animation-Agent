"""Unit tests for the Mine-imator .miproject engine."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_powered_minecraft_animation_agent.mineimator import (
    MineimatorProject,
    ProjectError,
    compute_look_at_rotation,
)


def test_create_save_load_preserves_unknown_fields(tmp_path: Path) -> None:
    proj = MineimatorProject.create(name="ThumbnailTest", width=1920, height=1080, tempo=24)
    proj.data["custom_extra_field"] = {"keep": True}
    target = tmp_path / "scene.miproject"
    proj.save(target)

    loaded = MineimatorProject.load(target)
    assert loaded.data["format"] == 34
    assert loaded.data["project"]["name"] == "ThumbnailTest"
    assert loaded.data["project"]["video_width"] == 1920
    assert loaded.data["custom_extra_field"] == {"keep": True}


def test_atomic_backup_and_undo(tmp_path: Path) -> None:
    target = tmp_path / "anim.miproject"
    p1 = MineimatorProject.create(name="V1")
    p1.save(target)

    p2 = MineimatorProject.load(target)
    p2.data["project"]["name"] = "V2"
    p2.save()

    assert MineimatorProject.load(target).data["project"]["name"] == "V2"
    MineimatorProject.undo_last_change(target)
    assert MineimatorProject.load(target).data["project"]["name"] == "V1"


def test_build_scene_and_keyframes(tmp_path: Path) -> None:
    proj = MineimatorProject.create(name="SteveVsCreeper")
    folder_id = proj.add_folder("Characters")
    steve_id = proj.add_character("Steve", position=(0.0, 0.0, 0.0), parent=folder_id)
    grass_id = proj.add_block("Floor", "grass_block", repeat=(8, 8, 1), position=(-64.0, -64.0, -16.0))
    cam_id = proj.add_camera(
        "MainCam",
        position=(0.0, -80.0, 24.0),
        look_at=(0.0, 0.0, 16.0),
        fov=40.0,
        set_main_camera=True,
    )
    light_id = proj.add_light("KeyLight", light_type="spotlight", position=(32.0, -48.0, 48.0), strength=1.5)

    proj.set_keyframe(steve_id, 0, {"POS_X": 0.0, "POS_Y": 0.0})
    proj.set_keyframe(steve_id, 24, {"POS_X": 32.0, "POS_Y": 16.0}, transition="easeinoutquad")

    issues = proj.validate()
    assert [i for i in issues if i.severity == "error"] == []

    overview = proj.get_overview()
    assert overview["timeline_count"] == 5
    assert overview["main_camera"] == cam_id
    assert grass_id in [t["id"] for t in overview["timelines"]]
    assert light_id in [t["id"] for t in overview["timelines"]]

    out = tmp_path / "steve_vs_creeper.miproject"
    proj.save(out)
    raw = json.loads(out.read_text(encoding="utf-8"))
    assert raw["project"]["view_main_camera"] == cam_id


def test_validation_rejects_broken_parent_and_bad_keyframe(tmp_path: Path) -> None:
    proj = MineimatorProject.create()
    steve_id = proj.add_character("Steve")

    with pytest.raises(ProjectError):
        proj.set_keyframe(steve_id, -1, {"POS_X": 1.0})

    with pytest.raises(ProjectError):
        proj.set_keyframe(steve_id, 10, {"NOT_A_REAL_KEY": 1.0})

    with pytest.raises(ProjectError):
        proj.set_keyframe(steve_id, 10, {"POS_X": 1.0}, transition="bad_ease")

    tl = proj.get_timeline(steve_id)
    assert tl is not None
    tl["parent"] = "NONEXISTENT_ID"
    with pytest.raises(ProjectError, match="Refusing to save invalid project"):
        proj.save(tmp_path / "broken.miproject")


def test_look_at_rotation() -> None:
    rx, ry, rz = compute_look_at_rotation((0.0, -64.0, 16.0), (0.0, 0.0, 16.0))
    assert (rx, ry, rz) == (0.0, 0.0, 0.0)

    rx2, _, rz2 = compute_look_at_rotation((-64.0, 0.0, 16.0), (0.0, 0.0, 16.0))
    assert rx2 == 0.0
    assert rz2 == 90.0
