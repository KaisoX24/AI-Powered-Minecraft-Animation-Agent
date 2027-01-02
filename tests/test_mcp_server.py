"""Tests for the Phase 2 FastMCP server tools, block-unit conversion, sandbox, and atomicity."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from ai_powered_minecraft_animation_agent.mcp_server.context import Workspace, set_workspace
from ai_powered_minecraft_animation_agent.mcp_server.server import build_server
from ai_powered_minecraft_animation_agent.mcp_server.tools import animation, assets, batch, project, scene
from ai_powered_minecraft_animation_agent.mineimator.assets import AssetCatalog


def _setup_workspace(tmp_path: Path) -> Workspace:
    mi_dir = tmp_path / "Mine-imator"
    mc_dir = mi_dir / "Data" / "Minecraft"
    projects_dir = mi_dir / "Projects"
    mc_dir.mkdir(parents=True)
    projects_dir.mkdir(parents=True)

    midata = {
        "version": "1.20.2",
        "characters": [
            {
                "name": "human",
                "version": 1,
                "default_state": "type=wide,variant=steve",
                "states": {"type": [{"value": "wide", "file": "steve.mimodel"}]},
            },
            {"name": "creeper", "file": "creeper.mimodel", "default_state": ""},
        ],
        "blocks": [{"name": "grass_block", "default_state": "snowy=false"}],
        "special_blocks": [{"name": "chest"}],
        "item_textures": ["diamond_sword"],
        "biomes": [{"name": "plains"}],
        "particles": [{"name": "explosion"}],
    }
    midata_path = mc_dir / "1.20.2.midata"
    midata_path.write_text(json.dumps(midata), encoding="utf-8")

    steve_model = {
        "name": "steve",
        "parts": [{"name": "body", "parts": [{"name": "head"}, {"name": "right_arm"}]}],
    }
    creeper_model = {
        "name": "creeper",
        "parts": [{"name": "body", "parts": [{"name": "head"}]}, {"name": "leg_fl"}],
    }
    with zipfile.ZipFile(mc_dir / "1.20.2.zip", "w") as zf:
        zf.writestr("models/steve.mimodel", json.dumps(steve_model))
        zf.writestr("models/creeper.mimodel", json.dumps(creeper_model))

    ws = Workspace(
        mineimator_dir=mi_dir,
        projects_dir=projects_dir,
        _catalog=AssetCatalog.from_file(midata_path),
    )
    set_workspace(ws)
    return ws


def test_project_lifecycle_and_path_sandbox(tmp_path: Path) -> None:
    ws = _setup_workspace(tmp_path)
    try:
        created = project.create_project("HeroShot", width=1920, height=1080, fps=24)
        assert created["resolution"] == [1920, 1080]
        assert project.list_projects()["projects"] == ["HeroShot/HeroShot.miproject"]

        with pytest.raises(ValueError, match="must be inside"):
            ws.project_path(str(tmp_path / "outside.miproject"))
    finally:
        set_workspace(None)


def test_assets_tools(tmp_path: Path) -> None:
    _setup_workspace(tmp_path)
    try:
        assert assets.list_assets("characters", "creep")["names"] == ["creeper"]
        assert assets.list_assets("blocks")["names"] == ["grass_block"]
        assert assets.list_assets("items")["names"] == ["diamond_sword"]
        assert "easeinoutquad" in assets.list_assets("transitions", "quad")["names"]

        desc = assets.describe_character("creeper")
        assert desc["parts"] == ["body", "head", "leg_fl"]
    finally:
        set_workspace(None)


def test_scene_animation_block_units_and_undo(tmp_path: Path) -> None:
    ws = _setup_workspace(tmp_path)
    try:
        project.create_project("WalkScene")
        scene.add_block("WalkScene", "Floor", "grass_block", pos=[0, 0, -1], size=[8, 8, 1])
        scene.add_character("WalkScene", "Steve", pos=[1, 2, 0])
        scene.add_item("WalkScene", "Sword", "diamond_sword", parent="Steve/right_arm")
        scene.add_light("WalkScene", "KeyLight", pos=[2, -3, 4], type="spotlight", range=10)
        scene.add_camera("WalkScene", "MainCam", pos=[0, -5, 2], look_at=[1, 2, 1], fov=40)
        scene.set_background("WalkScene", {"sky_time": 50})
        scene.set_render("WalkScene", {"render_samples": 32})

        # Verify block -> unit conversion (1 block = 16 units)
        loaded = ws.load("WalkScene")
        steve_dv = loaded.resolve("Steve").model_extra["default_values"]
        assert (steve_dv["POS_X"], steve_dv["POS_Y"], steve_dv["POS_Z"]) == (16.0, 32.0, 0.0)

        animation.set_keyframes(
            "WalkScene",
            "Steve/right_arm",
            [
                {"frame": 0, "rot": [0, 0, 0]},
                {"frame": 24, "rot": [-90, 0, 0], "transition": "easeoutback"},
            ],
        )
        ov = project.get_project_overview("WalkScene")
        assert ov["main_camera"] == "MainCam"
        assert ov["length_frames"] == 24
        steve_entry = next(o for o in ov["objects"] if o["name"] == "Steve")
        assert steve_entry["pos"] == [1.0, 2.0, 0.0]
        assert steve_entry["animated_parts"] == {"right_arm": [0, 24]}
        assert project.validate_project("WalkScene")["valid"] is True

        # Undo restores state before set_keyframes
        project.undo_last_change("WalkScene")
        steve_after_undo = next(o for o in project.get_project_overview("WalkScene")["objects"] if o["name"] == "Steve")
        assert "animated_parts" not in steve_after_undo
    finally:
        set_workspace(None)


def test_apply_operations_is_atomic(tmp_path: Path) -> None:
    _setup_workspace(tmp_path)
    try:
        project.create_project("Atomic")
        with pytest.raises(ValueError, match="Nothing was saved"):
            batch.apply_operations(
                "Atomic",
                [
                    {"op": "add_character", "name": "Steve", "pos": [0, 0, 0]},
                    {"op": "add_block", "name": "Bad", "block": "does_not_exist"},
                ],
            )
        # First op must NOT have been persisted
        assert project.get_project_overview("Atomic")["objects"] == []

        res = batch.apply_operations(
            "Atomic",
            [
                {"op": "add_character", "name": "Steve", "pos": [0, 0, 0]},
                {"op": "add_character", "name": "Creeper", "model": "creeper", "pos": [2, 2, 0]},
                {"op": "set_keyframes", "target": "Steve", "keyframes": [{"frame": 0, "pos": [0, 0, 0]}, {"frame": 12, "pos": [0, 2, 0]}]},
            ],
        )
        assert res["applied"] == 3
        assert len(project.get_project_overview("Atomic")["objects"]) == 2
    finally:
        set_workspace(None)


def test_fastmcp_registers_all_tools() -> None:
    server = build_server()
    tool_names = {t.name for t in server._tool_manager.list_tools()}
    expected = {
        "list_projects", "create_project", "get_project_overview", "validate_project", "undo_last_change",
        "list_assets", "describe_character",
        "add_character", "add_block", "add_item", "add_camera", "add_light", "add_folder",
        "delete_object", "rename_object", "set_background", "set_render",
        "set_values", "set_keyframes", "delete_keyframe",
        "apply_operations",
        "open_in_mineimator", "capture_viewport",
    }
    assert expected.issubset(tool_names)
