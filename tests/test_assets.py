"""Unit tests for Mine-imator .midata asset catalog."""

from __future__ import annotations

import json
from pathlib import Path

from ai_powered_minecraft_animation_agent.mineimator.assets import AssetCatalog


def test_asset_catalog_queries(tmp_path: Path) -> None:
    sample_midata = {
        "version": "1.20.2",
        "characters": [
            {"name": "human", "default_state": "type=wide,variant=steve"},
            {"name": "creeper", "default_state": ""},
        ],
        "blocks": [
            {"name": "grass_block"},
            {"name": "oak_log"},
            {"name": "stone"},
        ],
        "special_blocks": [
            {"name": "chest"},
            {"name": "bed"},
        ],
        "items": ["diamond_sword", "iron_pickaxe"],
    }
    midata_file = tmp_path / "1.20.2.midata"
    midata_file.write_text(json.dumps(sample_midata), encoding="utf-8")

    catalog = AssetCatalog.from_file(midata_file)
    assert catalog.minecraft_version == "1.20.2"
    assert [c["name"] for c in catalog.list_characters("creeper")] == ["creeper"]
    assert catalog.get_character("human")["default_state"] == "type=wide,variant=steve"
    assert catalog.list_blocks("oak") == ["oak_log"]
    assert catalog.list_special_blocks("chest") == ["chest"]
    assert catalog.list_items("sword") == ["diamond_sword"]
