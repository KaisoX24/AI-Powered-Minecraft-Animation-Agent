"""Unit tests for MineImatorProject and schema validation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_powered_minecraft_animation_agent.mineimator import MineImatorProject
from ai_powered_minecraft_animation_agent.mineimator.constants import HUMAN_PARTS, empty_project_dict


def _write_sample_project(path: Path, name: str = "Sample") -> Path:
    path.write_text(json.dumps(empty_project_dict(name=name), indent=2), encoding="utf-8")
    return path


def test_load_add_character_and_camera_on_empty_project(tmp_path: Path) -> None:
    target = _write_sample_project(tmp_path / "scene.miproject", name="ThumbnailScene")
    proj = MineImatorProject.load(target)

    steve = proj.add_character("Steve", pos=(10.0, 20.0, 0.0))
    cam = proj.add_camera("MainCam", pos=(0.0, -64.0, 24.0))

    assert steve.type == "char"
    assert len(proj.parts_of(steve.id)) == len(HUMAN_PARTS)
    assert cam.type == "camera"
    assert proj.validate() == []

    proj.save()
    reloaded = MineImatorProject.load(target)
    assert reloaded.get(steve.id) is not None
    assert reloaded.get(cam.id) is not None
    assert reloaded.to_dict()["timelines"][0]["keyframes"] == {}


def test_save_creates_backup_and_undo_restores(tmp_path: Path) -> None:
    target = _write_sample_project(tmp_path / "anim.miproject", name="V1")
    proj = MineImatorProject.load(target)
    proj.add_camera("Cam1")
    backup_path = proj.save()

    assert backup_path is not None
    assert backup_path.exists()
    assert len(MineImatorProject.load(target).by_type("camera")) == 1

    proj.undo()
    assert len(MineImatorProject.load(target).by_type("camera")) == 0


def test_validate_catches_orphaned_parent_and_negative_keyframe(tmp_path: Path) -> None:
    target = _write_sample_project(tmp_path / "broken.miproject")
    proj = MineImatorProject.load(target)
    cam = proj.add_camera("Cam")
    cam.parent = "MISSING_PARENT"
    cam.keyframes[-5] = {"POS_X": 1.0}

    problems = proj.validate()
    assert any("orphaned parent" in p for p in problems)
    assert any("negative keyframe" in p for p in problems)

    with pytest.raises(ValueError, match="refusing to save invalid project"):
        proj.save()
