"""Discovery and lookup of Mine-imator Data/Minecraft/<version>.midata + .zip assets."""
from __future__ import annotations

import json
import os
import posixpath
import zipfile
from pathlib import Path
from typing import Any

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

PartTuple = tuple[str, str | None, int]

class AssetCatalog:
    """Reads Mine-imator's Data/Minecraft/<version>.midata and paired .zip models."""

    def __init__(
        self,
        data: dict[str, Any],
        midata_path: Path | None = None,
        zip_path: Path | None = None,
    ):
        self.data = data
        self.midata_path = midata_path
        self.zip_path = zip_path
        self._model_index: dict[str, str] | None = None

    @classmethod
    def from_mineimator_dir(cls, mineimator_dir: str | Path | None = None) -> "AssetCatalog":
        """Load the newest .midata (and paired .zip) from Data/Minecraft inside Mine-imator."""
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
    def parse_state(state: str | None) -> dict[str, str]:
        if not state:
            return {}
        out: dict[str, str] = {}
        for pair in str(state).split(","):
            if "=" in pair:
                k, v = pair.split("=", 1)
                out[k.strip()] = v.strip()
        return out

    @classmethod
    def from_file(cls, midata_path: str | Path, zip_path: str | Path | None = None) -> "AssetCatalog":
        """Load asset definitions from a specific .midata JSON file (auto-detecting paired .zip)."""
        p = Path(midata_path)
        data = json.loads(p.read_text(encoding="utf-8"))
        zp = Path(zip_path) if zip_path is not None else p.with_suffix(".zip")
        return cls(data=data, midata_path=p, zip_path=zp if zp.exists() else None)

    @property
    def minecraft_version(self) -> str:
        """Return the Minecraft version string declared by the .midata file."""
        return str(self.data.get("version", "unknown"))

    def _get_model_index(self) -> dict[str, str]:
        """Lazily index *.mimodel entries inside the assets zip by basename."""
        if self._model_index is not None:
            return self._model_index
        index: dict[str, str] = {}
        if self.zip_path is not None and self.zip_path.exists():
            with zipfile.ZipFile(self.zip_path, "r") as zf:
                for entry_name in zf.namelist():
                    if entry_name.endswith(".mimodel"):
                        index[posixpath.basename(entry_name)] = entry_name
        self._model_index = index
        return index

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

    def find_model_entry(self, name: str) -> dict[str, Any] | None:
        """Find a character or special_block entry by name."""
        for char in self.data.get("characters", []):
            if char.get("name") == name:
                return char
        for sp in self.data.get("special_blocks", []):
            if sp.get("name") == name:
                return sp
        return None

    def resolve_model_file(self, name: str, state: dict[str, str] | None = None) -> str | None:
        """Resolve the .mimodel filename for a character/special block and state."""
        entry = self.find_model_entry(name)
        if entry is None:
            return None
        merged = {**self.parse_state(entry.get("default_state")), **(state or {})}
        model_file: str | None = entry.get("file")
        for state_name, options in (entry.get("states") or {}).items():
            if not isinstance(options, list) or not options:
                continue
            current = merged.get(state_name)
            match = next(
                (opt for opt in options if isinstance(opt, dict) and opt.get("value") == current),
                None,
            )
            if match is None and isinstance(options[0], dict):
                match = options[0]
            if match and match.get("file"):
                model_file = str(match["file"])
        return model_file

    def get_model_parts(self, name: str, state: dict[str, str] | None = None) -> tuple[PartTuple, ...]:
        """Extract ordered (part_name, parent_part_name | None, sibling_index) tuples from the .mimodel zip."""
        model_file = self.resolve_model_file(name, state)
        if not model_file:
            raise ValueError(f"Could not resolve .mimodel file for model '{name}'")
        if self.zip_path is None or not self.zip_path.exists():
            raise FileNotFoundError(f"Assets zip not found for model '{name}' ({model_file})")

        entry_name = self._get_model_index().get(posixpath.basename(model_file))
        if entry_name is None:
            raise FileNotFoundError(f"Model file '{model_file}' not found inside {self.zip_path}")

        with zipfile.ZipFile(self.zip_path, "r") as zf:
            model_json = json.loads(zf.read(entry_name).decode("utf-8"))

        result: list[PartTuple] = []

        def _walk(parts: list[dict[str, Any]], parent: str | None) -> None:
            for idx, part in enumerate(parts):
                if not isinstance(part, dict) or not part.get("name"):
                    continue
                part_name = str(part["name"])
                result.append((part_name, parent, idx))
                children = part.get("parts") or []
                if children:
                    _walk(children, part_name)

        _walk(model_json.get("parts") or [], None)
        return tuple(result)

    def get_block(self, name: str) -> dict[str, Any] | None:
        """Return the full block definition for the given block name."""
        for block in self.data.get("blocks", []):
            if isinstance(block, dict) and block.get("name") == name:
                return block
        return None

    def require_block(self, name: str) -> dict[str, Any]:
        """Return the block definition or raise ValueError with similar block names."""
        block = self.get_block(name)
        if block is None:
            close = self.list_blocks(name.split("_")[-1], limit=8)
            raise ValueError(f"unknown block '{name}'. Similar: {close or 'none'}")
        return block

    def block_state_with_defaults(self, name: str, state: dict[str, str] | None = None) -> dict[str, str]:
        """Validate block exists and merge its default_state from .midata with caller overrides."""
        entry = self.require_block(name)
        defaults = self.parse_state(entry.get("default_state"))
        return {**defaults, **(state or {})}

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
        raw_items = self.data.get("item_textures") or self.data.get("items") or []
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

    def require_item(self, name: str) -> str:
        """Return the item name or raise ValueError with similar items (skipped if catalog has no items)."""
        items = self.list_items(limit=1_000_000)
        if items and name not in items:
            close = self.list_items(name.split("_")[-1], limit=8)
            raise ValueError(f"unknown item '{name}'. Similar: {close or 'none'}")
        return name

    def describe_character(self, name: str) -> dict[str, Any]:
        """Return a character's selectable states, default state, and body-part names."""
        entry = self.require_character(name)
        states: dict[str, list[str]] = {}
        for state_name, options in (entry.get("states") or {}).items():
            if isinstance(options, list):
                states[state_name] = [
                    str(o.get("value")) if isinstance(o, dict) else str(o) for o in options
                ]
        default_state = self.parse_state(entry.get("default_state"))
        try:
            parts = [p[0] for p in self.get_model_parts(name, default_state)]
        except (ValueError, FileNotFoundError):
            parts = []
        return {"name": name, "states": states, "default_state": default_state, "parts": parts}

    def list_biomes(self) -> list[str]:
        """Return biome and variant names."""
        out: list[str] = []
        for biome in self.data.get("biomes", []):
            if not isinstance(biome, dict):
                continue
            if biome.get("name"):
                out.append(str(biome["name"]))
            for variant in biome.get("variant", []):
                if isinstance(variant, dict) and variant.get("name"):
                    out.append(str(variant["name"]))
        return out

    def list_particle_templates(self) -> list[str]:
        """Return built-in particle template names."""
        return [
            str(p["name"])
            for p in self.data.get("particles", [])
            if isinstance(p, dict) and p.get("name")
        ]
