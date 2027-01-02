"""Unit tests for Mine-imator .midata + .zip asset catalog."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from ai_powered_minecraft_animation_agent.mineimator.assets import AssetCatalog


def _build_sample_catalog(tmp_path: Path) -> AssetCatalog:
    sample_midata = {
        "version": "1.20.2",
        "characters": [
            {
                "name": "human",
                "version": 1,
                "default_state": "type=wide,variant=steve",
                "states": {
                    "type": [
                        {"value": "wide", "file": "steve.mimodel"},
                        {"value": "slim", "file": "alex.mimodel"},
                    ]
                },
            },
            {"name": "creeper", "file": "creeper.mimodel", "default_state": ""},
        ],
        "blocks": [
            {"name": "grass_block", "default_state": "snowy=false"},
            {"name": "oak_log", "default_state": "axis=y"},
            {"name": "stone"},
        ],
        "special_blocks": [
            {"name": "chest"},
            {"name": "bed"},
        ],
        "item_textures": ["diamond_sword", "iron_pickaxe"],
        "biomes": [
            {"name": "plains", "variant": [{"name": "sunflower_plains"}]},
        ],
        "particles": [{"name": "explosion"}],
    }
    midata_file = tmp_path / "1.20.2.midata"
    midata_file.write_text(json.dumps(sample_midata), encoding="utf-8")

    creeper_model = {
        "name": "creeper",
        "parts": [
            {
                "name": "body",
                "parts": [
                    {"name": "head"},
                ],
            },
            {"name": "front_left_leg"},
            {"name": "front_right_leg"},
            {"name": "back_left_leg"},
            {"name": "back_right_leg"},
        ],
    }
    zip_file = tmp_path / "1.20.2.zip"
    with zipfile.ZipFile(zip_file, "w") as zf:
        zf.writestr("assets/minecraft/models/character/creeper.mimodel", json.dumps(creeper_model))

    return AssetCatalog.from_file(midata_file)


def test_asset_catalog_queries(tmp_path: Path) -> None:
    catalog = _build_sample_catalog(tmp_path)
    assert catalog.minecraft_version == "1.20.2"
    assert [c["name"] for c in catalog.list_characters("creeper")] == ["creeper"]
    assert catalog.get_character("human")["default_state"] == "type=wide,variant=steve"
    assert catalog.list_blocks("oak") == ["oak_log"]
    assert catalog.list_special_blocks("chest") == ["chest"]
    assert catalog.list_items("sword") == ["diamond_sword"]
    assert catalog.list_biomes() == ["plains", "sunflower_plains"]
    assert catalog.list_particle_templates() == ["explosion"]
    assert catalog.block_state_with_defaults("oak_log") == {"axis": "y"}
    assert catalog.block_state_with_defaults("oak_log", {"axis": "x"}) == {"axis": "x"}
    try:
        catalog.require_block("not_a_real_block")
        raise AssertionError("expected ValueError for unknown block")
    except ValueError as exc:
        assert "unknown block" in str(exc)


def test_resolve_model_file_and_extract_mimodel_parts(tmp_path: Path) -> None:
    catalog = _build_sample_catalog(tmp_path)
    assert catalog.resolve_model_file("human") == "steve.mimodel"
    assert catalog.resolve_model_file("human", {"type": "slim"}) == "alex.mimodel"
    assert catalog.resolve_model_file("creeper") == "creeper.mimodel"

    parts = catalog.get_model_parts("creeper")
    assert parts == (
        ("body", None, 0),
        ("head", "body", 0),
        ("front_left_leg", None, 1),
        ("front_right_leg", None, 2),
        ("back_left_leg", None, 3),
        ("back_right_leg", None, 4),
    )
