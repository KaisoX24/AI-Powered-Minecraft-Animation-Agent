"""Discovery and lookup of Mine-imator Data/Minecraft/<version>.midata assets."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
import zipfile


def find_mineimator_dir(explicit_dir: str | Path | None = None) -> Path | None:
    """Locate the Mine-imator installation directory on Windows."""
    candidates: list[Path] = []
    if explicit_dir:
        candidates.append(Path(explicit_dir))
    if env_dir := os.environ.get("MINEIMATOR_DIR"):
        candidates.append(Path(env_dir))
    candidates.extend([
        Path.home() / "Mine-imator",
        Path(r"C:\Mine-imator"),
        Path(r"C:\Program Files\Mine-imator"),
        Path(r"C:\Program Files (x86)\Mine-imator"),
    ])
    for candidate in candidates:
        if (candidate / "Data" / "Minecraft").is_dir():
            return candidate
    return None

def flatten_parts(parts: list[dict], parent: str | None = None) -> list[tuple[str, str | None, int]]:
    out = []
    for index, part in enumerate(parts):
        out.append((part["name"], parent, index))
        out.extend(flatten_parts(part.get("parts", []), part["name"]))
    return out


class AssetCatalog:
    """Reads Mine-imator's Data/Minecraft/<version>.midata asset definitions."""

    def __init__(self, data: dict[str, Any], midata_path: Path | None = None):
        self.data = data
        self.midata_path = midata_path

    @classmethod
    def from_mineimator_dir(cls, mineimator_dir: str | Path | None = None) -> "AssetCatalog":
        """Load the newest .midata file from Data/Minecraft inside Mine-imator."""
        root = find_mineimator_dir(mineimator_dir)
        if root is None:
            raise FileNotFoundError(
                "Could not locate Mine-imator installation. Set MINEIMATOR_DIR or pass mineimator_dir."
            )
        mc_dir = root / "Data" / "Minecraft"
        midata_files = sorted(mc_dir.glob("*.midata"))
        if not midata_files:
            raise FileNotFoundError(f"No .midata files found in {mc_dir}")
        target = midata_files[-1]
        return cls.from_file(target)

    @staticmethod
    def parse_state(state:str|None)->dict[str,str]:
        if not state:
            return {}
        return dict(pair.split("=", 1) for pair in state.split(","))

    @classmethod
    def from_file(cls, midata_path: str | Path) -> "AssetCatalog":
        """Load asset definitions from a specific .midata JSON file."""
        p = Path(midata_path)
        data = json.loads(p.read_text(encoding="utf-8"))
        return cls(data=data, midata_path=p)

    @property
    def minecraft_version(self) -> str:
        """Return the Minecraft version string declared by the .midata file."""
        return str(self.data.get("version", "unknown"))

    def list_characters(self, query: str | None = None) -> list[dict[str, Any]]:
        """Return character definitions (optionally filtered by substring)."""
        chars = self.data.get("characters", [])
        if not query:
            return [{"name": c.get("name"), "default_state": c.get("default_state")} for c in chars]
        q = query.lower()
        return [
            {"name": c.get("name"), "default_state": c.get("default_state")}
            for c in chars
            if q in str(c.get("name", "")).lower()
        ]

    def load_model(self, file: str) -> dict[str, Any]:
        zip_path = self.midata_path.with_suffix(".zip")
        inner = f"assets/minecraft/models/character/{file}"
        with zipfile.ZipFile(zip_path) as z:
            return json.loads(z.read(inner).decode("utf-8-sig"))

    def model_file(self, name: str, state: dict[str, str] | None = None) -> str:
        char = self.require_character(name)
        full = {**self.parse_state(char.get("default_state")), **(state or {})}
        if "file" in char:
            return char["file"]
        for key, options in char.get("states", {}).items():
            for opt in options:
                if "file" in opt and opt["value"] == full.get(key):
                    return opt["file"]
        raise ValueError(f"no model file for '{name}' with state {full}")
        
    def get_parts(self, file: str) -> list[tuple[str, str | None, int]]:
        return flatten_parts(self.load_model(file)["parts"])
    
    def require_character(self, name: str) -> dict[str, Any]:
        char = self.get_character(name)
        if char is None:
            close = [c["name"] for c in self.list_characters(name[:3])]
            raise ValueError(f"unknown character '{name}'. Similar: {close or 'none'}")
        return char
    
    def get_character(self, name: str) -> dict[str, Any] | None:
        """Return the full character definition for the given character name."""
        for char in self.data.get("characters", []):
            if char.get("name") == name:
                return char
        return None

    def list_blocks(self, query: str | None = None, limit: int = 100) -> list[str]:
        """Return block names from the catalog (optionally filtered by substring)."""
        blocks = [str(b.get("name")) for b in self.data.get("blocks", []) if isinstance(b, dict) and b.get("name")]
        if query:
            q = query.lower()
            blocks = [b for b in blocks if q in b.lower()]
        return blocks[:limit]

    def list_special_blocks(self, query: str | None = None) -> list[str]:
        """Return special block names (chests, beds, banners, etc.)."""
        sp = [
            str(b.get("name"))
            for b in self.data.get("special_blocks", [])
            if isinstance(b, dict) and b.get("name")
        ]
        if query:
            q = query.lower()
            sp = [b for b in sp if q in b.lower()]
        return sp

    def list_items(self, query: str | None = None, limit: int = 100) -> list[str]:
        """Return item texture/asset names."""
        raw_items = self.data.get("items", [])
        items: list[str] = []
        for item in raw_items:
            if isinstance(item, str):
                items.append(item)
            elif isinstance(item, dict) and item.get("name"):
                items.append(str(item["name"]))
        if query:
            q = query.lower()
            items = [i for i in items if q in i.lower()]
        return items[:limit]
