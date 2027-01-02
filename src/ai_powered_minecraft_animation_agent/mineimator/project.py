"""Core .miproject JSON engine: create, load, validate, edit, atomic save, backup, and undo."""

from __future__ import annotations

import copy
import json
import math
import os
import random
import shutil
import string
import tempfile
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from .assets import AssetCatalog, PartTuple
from .constants import (
    BODYPART_DEFAULTS,
    HUMAN_PARTS,
    TRANSITIONS_SET,
    VALUE_NAMES_SET,
    empty_project_dict,
)
from .schema import Project, Timeline


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON via a temp file in the same folder, then atomically swap it in."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def new_id() -> str:
    alph = string.ascii_uppercase + string.digits
    return "".join(random.choices(alph, k=16))


def compute_look_at_rotation(
    cam_pos: tuple[float, float, float],
    target_pos: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Compute Mine-imator (rot_x, rot_y, rot_z) aiming cam_pos at target_pos (Z-up, 0=along +Y, +90=along +X)."""
    dx = target_pos[0] - cam_pos[0]
    dy = target_pos[1] - cam_pos[1]
    dz = target_pos[2] - cam_pos[2]
    horiz = math.hypot(dx, dy)
    if horiz < 1e-6 and abs(dz) < 1e-6:
        return (0.0, 0.0, 0.0)
    rot_z = math.degrees(math.atan2(dx, dy))
    rot_x = -math.degrees(math.atan2(dz, horiz))
    return (round(rot_x, 3), 0.0, round(rot_z, 3))


def _default_inherit() -> dict[str, bool]:
    return {
        "position": True, "rotation": True, "scale": True, "alpha": True,
        "color": True, "texture": True, "surface": False, "subsurface": True,
        "visibility": True, "bend": True, "rot_point": False,
        "glow_color": True, "select": False, "pose": False,
    }


def _default_appearance(with_wind: bool = False) -> dict[str, Any]:
    app: dict[str, Any] = {
        "backfaces": False,
        "texture_blur": False,
        "texture_filtering": True,
        "shadows": True,
        "ssao": True,
        "glow": False,
        "glow_texture": True,
        "only_render_glow": False,
        "glint_mode": 0,
        "glint_scale": 1,
        "glint_speed": 1,
        "glint_strength": 1,
        "glint_tex": "default",
        "fog": True,
    }
    if with_wind:
        app["wind"] = False
        app["wind_terrain"] = True
    app.update({"hq_hiding": False, "lq_hiding": False, "blend_mode": "normal", "alpha_mode": 2})
    return app


def _transform_values(
    pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> dict[str, Any]:
    vals: dict[str, Any] = {"POS_X": pos[0], "POS_Y": pos[1], "POS_Z": pos[2]}
    if rot != (0.0, 0.0, 0.0):
        vals["ROT_X"], vals["ROT_Y"], vals["ROT_Z"] = rot
    if scale != (1.0, 1.0, 1.0):
        vals["SCA_X"], vals["SCA_Y"], vals["SCA_Z"] = scale
    return vals


class MineImatorProject:
    BACKUP_DIR = ".backups"

    def __init__(self, path: Path, model: Project):
        self.path = Path(path)
        self.model = model

    @classmethod
    def create(
        cls,
        path: str | Path,
        name: str = "New project",
        width: int = 1280,
        height: int = 720,
        tempo: int = 24,
    ) -> "MineImatorProject":
        """Create a new in-memory Mine-imator 2.0.2 project (call save() to write)."""
        data = empty_project_dict(name=name, width=width, height=height, tempo=tempo)
        return cls(Path(path), Project.model_validate(data))

    @classmethod
    def load(cls, path: Path) -> "MineImatorProject":
        path = Path(path)
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return cls(path, Project.model_validate(data))

    @property
    def timelines(self) -> list[Timeline]:
        return self.model.timelines

    def get(self, timeline_id: str) -> Timeline | None:
        return next((t for t in self.timelines if t.id == timeline_id), None)

    def by_type(self, type_: str) -> list[Timeline]:
        return [t for t in self.timelines if t.type == type_]

    def parts_of(self, char_id: str) -> list[Timeline]:
        return [t for t in self.timelines if t.part_of == char_id]

    # ---- Name-based lookup (used by the MCP layer so LLMs never handle raw IDs) ----

    @staticmethod
    def name_of(t: Timeline) -> str:
        return str((t.model_extra or {}).get("name") or "")

    def objects(self) -> list[Timeline]:
        """All user-facing timelines (everything except body parts)."""
        return [t for t in self.timelines if t.part_of is None]

    def find_by_name(self, name: str) -> list[Timeline]:
        return [t for t in self.objects() if self.name_of(t) == name]

    def template_of(self, t: Timeline) -> dict[str, Any] | None:
        return next((tp for tp in self.model.templates if tp.get("id") == t.temp), None)

    def resolve(self, ref: str) -> Timeline:
        """Resolve 'Steve' -> object, 'Steve/right_arm' -> body part, or a raw id as fallback."""
        ref = ref.strip()
        if "/" in ref:
            owner_name, part_name = ref.split("/", 1)
            owner = self.resolve(owner_name)
            parts = self.parts_of(owner.id)
            for p in parts:
                if p.model_part_name == part_name:
                    return p
            available = sorted(p.model_part_name for p in parts if p.model_part_name)
            raise ValueError(f"'{owner_name}' has no part '{part_name}'. Parts: {available}")

        matches = self.find_by_name(ref)
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(f"name '{ref}' matches {len(matches)} objects; rename one first")
        by_id = self.get(ref)
        if by_id is not None:
            return by_id
        names = sorted({self.name_of(t) for t in self.objects() if self.name_of(t)})
        raise ValueError(f"no object named '{ref}'. Objects: {names}")

    def resolve_parent(self, ref: str | None) -> str:
        """Resolve a parent reference to a timeline id ('root' when empty)."""
        if ref in (None, "", "root"):
            return "root"
        return self.resolve(ref).id

    def _require_unique_name(self, name: str) -> None:
        if name and self.find_by_name(name):
            raise ValueError(f"an object named '{name}' already exists; choose another name")

    def validate(self) -> list[str]:
        """Return a list of problems (empty list means the project looks sane)."""
        problems: list[str] = []
        ids = [t.id for t in self.timelines]
        id_set = set(ids)
        template_ids = {t.get("id") for t in self.model.templates}

        if len(ids) != len(id_set):
            dupes = {i for i in ids if ids.count(i) > 1}
            problems.append(f"duplicate timeline ids: {sorted(dupes)}")

        for t in self.timelines:
            label = f"{t.type} {t.id}"
            if t.parent != "root" and t.parent not in id_set:
                problems.append(f"{label}: orphaned parent '{t.parent}'")
            if t.part_of and t.part_of not in id_set:
                problems.append(f"{label}: part_of '{t.part_of}' does not exist")
            if t.temp not in (None, "null") and t.temp not in template_ids:
                problems.append(f"{label}: missing template '{t.temp}'")
            for frame, kf in t.keyframes.items():
                if frame < 0:
                    problems.append(f"{label}: negative keyframe index {frame}")
                if isinstance(kf, dict) and "TRANSITION" in kf and kf["TRANSITION"] not in TRANSITIONS_SET:
                    problems.append(f"{label}: invalid transition '{kf['TRANSITION']}' at frame {frame}")
        return problems

    def to_dict(self) -> dict[str, Any]:
        return self.model.model_dump(mode="json", exclude_unset=True, exclude_none=True)

    def _backup_dir(self) -> Path:
        return self.path.parent / self.BACKUP_DIR

    def backup(self) -> Path | None:
        if not self.path.exists():
            return None
        self._backup_dir().mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        dest = self._backup_dir() / f"{self.path.stem}.{stamp}{self.path.suffix}"
        shutil.copy2(self.path, dest)
        return dest

    def latest_backup(self) -> Path | None:
        if not self._backup_dir().exists():
            return None
        matches = sorted(self._backup_dir().glob(f"{self.path.stem}.*{self.path.suffix}"))
        return matches[-1] if matches else None

    def next_tree_index(self, parent_id: str) -> int:
        used = [
            (t.model_extra or {}).get("parent_tree_index", -1)
            for t in self.timelines
            if t.parent == parent_id
        ]
        return max(used, default=-1) + 1

    def add_folder(self, name: str, parent: str = "root") -> Timeline:
        """Add a folder timeline for organizing scene hierarchies."""
        self._require_unique_name(name)
        raw = {
            "id": new_id(),
            "type": "folder",
            "name": name,
            "temp": "null",
            "hide": False,
            "lock": False,
            "ghost": False,
            "depth": 0,
            "default_values": {},
            "keyframes": {},
            "parent": parent,
            "parent_tree_index": self.next_tree_index(parent),
            "lock_bend": True,
            "tree_extend": True,
            "inherit": _default_inherit(),
            "scale_resize": True,
            "glint_tex": "default",
        }
        tl = Timeline.model_validate(raw)
        self.model.timelines.append(tl)
        return tl

    def add_camera(
        self,
        name: str = "Camera",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] | None = None,
        look_at: tuple[float, float, float] | None = None,
        fov: float = 45.0,
        parent: str = "root",
        set_main_camera: bool = False,
    ) -> Timeline:
        self._require_unique_name(name)
        existing = next(iter(self.by_type("camera")), None)
        if existing is not None:
            raw = existing.model_dump(mode="json")
        else:
            raw = {
                "type": "camera",
                "temp": "null",
                "hide": False,
                "lock": False,
                "ghost": False,
                "depth": 0,
                "parent": parent,
                "lock_bend": True,
                "tree_extend": False,
                "inherit": _default_inherit(),
                "scale_resize": True,
                "glint_tex": "default",
            }
        resolved_rot = rot if rot is not None else (
            compute_look_at_rotation(pos, look_at) if look_at is not None else (0.0, 0.0, 0.0)
        )
        defaults = _transform_values(pos, resolved_rot)
        if fov != 45.0:
            defaults["CAM_FOV"] = fov

        raw.update(
            id=new_id(),
            name=name,
            parent=parent,
            keyframes={},
            parent_tree_index=self.next_tree_index(parent),
            default_values=defaults,
        )
        tl = Timeline.model_validate(raw)
        self.model.timelines.append(tl)
        if set_main_camera:
            self.model.project["view_main_camera"] = tl.id
        return tl

    def add_character(
        self,
        name: str = "",
        model: str = "human",
        state: dict[str, str] | None = None,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        parent: str = "root",
        catalog: AssetCatalog | None = None,
        parts: Sequence[PartTuple] | None = None,
    ) -> Timeline:
        """Add a character template and timeline with dynamic .mimodel parts when catalog is provided."""
        self._require_unique_name(name)
        model_version = 1
        resolved_state = state
        if catalog is not None:
            entry = catalog.require_character(model)
            model_version = int(entry.get("version", 0))
            if resolved_state is None:
                resolved_state = catalog.parse_state(entry.get("default_state"))
            if parts is None:
                parts = catalog.get_model_parts(model, resolved_state)
        elif resolved_state is None and model == "human":
            resolved_state = {"type": "wide", "variant": "steve"}

        part_defs: Sequence[PartTuple] = parts if parts is not None else HUMAN_PARTS
        temp_id = self.add_template(model, resolved_state, name=name, model_version=model_version)
        char_id = new_id()

        char_raw = copy.deepcopy(BODYPART_DEFAULTS)
        char_raw.update(
            id=char_id,
            type="char",
            name=name,
            temp=temp_id,
            parent=parent,
            parent_tree_index=self.next_tree_index(parent),
            tree_extend=True,
            scale_resize=True,
            parts=[],
            default_values=_transform_values(pos, rot),
        )
        char_raw["inherit"].update(alpha=False, color=False, texture=False, rot_point=False)

        ids: dict[str | None, str] = {None: char_id}
        part_timelines: list[Timeline] = []
        for part, part_parent, index in part_defs:
            ids[part] = new_id()
            raw = copy.deepcopy(BODYPART_DEFAULTS)
            raw.update(
                id=ids[part],
                temp=temp_id,
                parent=ids.get(part_parent, char_id),
                part_of=char_id,
                model_part_name=part,
                parent_tree_index=index,
            )
            part_timelines.append(Timeline.model_validate(raw))
            char_raw["parts"].append(ids[part])

        char = Timeline.model_validate(char_raw)
        self.model.timelines.append(char)
        self.model.timelines.extend(part_timelines)
        return char

    def add_template(
        self,
        model: str = "human",
        state: dict[str, str] | None = None,
        name: str = "",
        model_version: int = 1,
    ) -> str:
        tid = new_id()
        self.model.templates.append({
            "id": tid,
            "type": "char",
            "name": name,
            "model_tex": "default",
            "model_tex_material": "default",
            "model_tex_normal": "default",
            "model_use_blend_color": False,
            "model_blend_color": "#FFFFFF",
            "model": {
                "name": model,
                "state": state if state is not None else {},
                "model_version": model_version,
            },
        })
        return tid

    def add_block(
        self,
        name: str,
        block_name: str = "grass_block",
        state: dict[str, str] | None = None,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        repeat: tuple[int, int, int] | None = None,
        parent: str = "root",
        catalog: AssetCatalog | None = None,
    ) -> Timeline:
        """Add a block template and timeline (optionally repeated for floors/walls)."""
        self._require_unique_name(name)
        merged_state = catalog.block_state_with_defaults(block_name, state) if catalog else (state or {})
        temp_id = new_id()
        self.model.templates.append({
            "id": temp_id,
            "type": "block",
            "name": name,
            "block": {
                "name": block_name,
                "state": merged_state,
                "tex": "default",
                "tex_material": "default",
                "tex_normal": "default",
                "randomize": True,
                "repeat_enable": repeat is not None,
                "repeat": list(repeat) if repeat is not None else [1, 1, 1],
            },
        })
        raw = {
            "id": new_id(),
            "type": "block",
            "name": name,
            "temp": temp_id,
            "hide": False,
            "lock": False,
            "ghost": False,
            "depth": 0,
            "default_values": _transform_values(pos, rot, scale),
            "keyframes": {},
            "parent": parent,
            "parent_tree_index": self.next_tree_index(parent),
            "lock_bend": True,
            "tree_extend": False,
            "inherit": _default_inherit(),
            "scale_resize": True,
            "rot_point_custom": False,
            "rot_point": [8, 0, 8],
            **_default_appearance(with_wind=True),
        }
        tl = Timeline.model_validate(raw)
        self.model.timelines.append(tl)
        return tl

    def add_item(
        self,
        name: str,
        item_name: str = "diamond_sword",
        *,
        is_3d: bool = True,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        parent: str = "root",
    ) -> Timeline:
        """Add an item template and timeline (can be parented to a character's arm/hand)."""
        self._require_unique_name(name)
        temp_id = new_id()
        self.model.templates.append({
            "id": temp_id,
            "type": "item",
            "name": name,
            "item": {
                "tex": "default",
                "tex_material": "default",
                "tex_normal": "default",
                "name": item_name,
                "3d": is_3d,
                "face_camera": False,
                "bounce": False,
                "spin": False,
            },
        })
        raw = {
            "id": new_id(),
            "type": "item",
            "name": name,
            "temp": temp_id,
            "hide": False,
            "lock": False,
            "ghost": False,
            "depth": 0,
            "default_values": _transform_values(pos, rot, scale),
            "keyframes": {},
            "parent": parent,
            "parent_tree_index": self.next_tree_index(parent),
            "lock_bend": True,
            "tree_extend": False,
            "inherit": _default_inherit(),
            "scale_resize": True,
            "rot_point_custom": False,
            "rot_point": [8, 0.5, 0],
            **_default_appearance(with_wind=False),
        }
        tl = Timeline.model_validate(raw)
        self.model.timelines.append(tl)
        return tl

    def add_light(
        self,
        name: str = "Light",
        *,
        light_type: str = "pointlight",
        pos: tuple[float, float, float] = (0.0, 0.0, 48.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        color: str = "#FFFFFF",
        strength: float = 1.0,
        light_range: float = 250.0,
        parent: str = "root",
    ) -> Timeline:
        """Add a pointlight or spotlight timeline."""
        if light_type not in ("pointlight", "spotlight"):
            raise ValueError(f"Unsupported light_type: {light_type}")
        self._require_unique_name(name)
        defaults = _transform_values(pos, rot)
        defaults["LIGHT_COLOR"] = color
        defaults["LIGHT_STRENGTH"] = strength
        defaults["LIGHT_RANGE"] = light_range
        raw = {
            "id": new_id(),
            "type": light_type,
            "name": name,
            "temp": "null",
            "hide": False,
            "lock": False,
            "ghost": False,
            "depth": 0,
            "default_values": defaults,
            "keyframes": {},
            "parent": parent,
            "parent_tree_index": self.next_tree_index(parent),
            "lock_bend": True,
            "tree_extend": False,
            "inherit": _default_inherit(),
            "scale_resize": True,
            "glint_tex": "default",
        }
        tl = Timeline.model_validate(raw)
        self.model.timelines.append(tl)
        return tl

    def set_values(self, timeline_id: str, values: dict[str, Any]) -> Timeline:
        """Update default_values on an existing timeline."""
        tl = self.get(timeline_id)
        if tl is None:
            raise ValueError(f"Timeline not found: {timeline_id}")
        for key in values:
            if key not in VALUE_NAMES_SET:
                raise ValueError(f"Unknown Mine-imator value key: {key}")
        extra = tl.model_extra if tl.model_extra is not None else {}
        defaults = extra.setdefault("default_values", {})
        defaults.update(values)
        return tl

    def set_keyframe(
        self,
        timeline_id: str,
        frame: int,
        values: dict[str, Any],
        *,
        transition: str = "linear",
    ) -> dict[str, Any]:
        """Create or update a keyframe at integer frame >= 0 on a timeline."""
        if frame < 0:
            raise ValueError(f"Frame must be >= 0, got {frame}")
        if transition not in TRANSITIONS_SET:
            raise ValueError(f"Invalid transition '{transition}'")
        tl = self.get(timeline_id)
        if tl is None:
            raise ValueError(f"Timeline not found: {timeline_id}")
        for key in values:
            if key not in VALUE_NAMES_SET:
                raise ValueError(f"Unknown Mine-imator value key: {key}")

        kf = dict(tl.keyframes.get(frame, {}))
        kf.update(values)
        if transition != "linear" or "TRANSITION" in kf:
            kf["TRANSITION"] = transition
        tl.keyframes[frame] = kf
        return kf

    def set_keyframes(self, timeline_id: str, keyframes: Sequence[dict[str, Any]]) -> int:
        """Set many keyframes at once: [{frame, values, transition?}, ...]. Returns count."""
        for kf in keyframes:
            self.set_keyframe(
                timeline_id,
                int(kf["frame"]),
                kf.get("values") or {},
                transition=kf.get("transition") or "linear",
            )
        return len(keyframes)

    def delete_keyframe(self, timeline_id: str, frame: int) -> bool:
        """Remove a keyframe at the given frame. Returns True if one was removed."""
        tl = self.get(timeline_id)
        if tl is None:
            raise ValueError(f"Timeline not found: {timeline_id}")
        return tl.keyframes.pop(frame, None) is not None

    def set_background(self, **kwargs: Any) -> None:
        """Update background settings (sky_time, biome, fog_show, etc.)."""
        self.model.background.update(kwargs)

    def set_render(self, **kwargs: Any) -> None:
        """Update render settings (render_samples, render_shadows, etc.)."""
        self.model.render.update(kwargs)

    def rename_timeline(self, timeline_id: str, new_name: str) -> Timeline:
        tl = self.get(timeline_id)
        if tl is None:
            raise ValueError(f"Timeline not found: {timeline_id}")
        if tl.part_of is not None:
            raise ValueError("body parts cannot be renamed")
        self._require_unique_name(new_name)
        tl.model_extra["name"] = new_name  # type: ignore[index]
        return tl

    def delete_timeline(self, timeline_id: str) -> list[str]:
        """Delete a timeline and all its descendants (children/body parts). Returns removed IDs."""
        if self.get(timeline_id) is None:
            raise ValueError(f"Timeline not found: {timeline_id}")
        to_remove = {timeline_id}
        changed = True
        while changed:
            changed = False
            for t in self.timelines:
                if t.id not in to_remove and (t.parent in to_remove or t.part_of in to_remove):
                    to_remove.add(t.id)
                    changed = True
        self.model.timelines = [t for t in self.timelines if t.id not in to_remove]
        return sorted(to_remove)

    def get_overview(self) -> dict[str, Any]:
        """Return a compact project summary suitable for MCP tool responses / LLMs."""
        proj = self.model.project
        return {
            "format": self.model.format,
            "created_in": self.model.created_in,
            "name": proj.get("name"),
            "resolution": [proj.get("video_width"), proj.get("video_height")],
            "tempo": proj.get("tempo"),
            "main_camera": proj.get("view_main_camera"),
            "template_count": len(self.model.templates),
            "timeline_count": len(self.timelines),
            "resource_count": len(self.model.resources),
            "timelines": [
                {
                    "id": t.id,
                    "name": (t.model_extra or {}).get("name", ""),
                    "type": t.type,
                    "parent": t.parent,
                    "part_of": t.part_of,
                    "model_part_name": t.model_part_name,
                    "keyframe_frames": sorted(t.keyframes.keys()),
                }
                for t in self.timelines
            ],
        }

    def save(self, allow_invalid: bool = False) -> Path | None:
        """Validate, back up the existing file, then write atomically."""
        if not allow_invalid:
            problems = self.validate()
            if problems:
                raise ValueError("refusing to save invalid project:\n" + "\n".join(problems))
        backup = self.backup()
        atomic_write_json(self.path, self.to_dict())
        return backup

    def undo(self) -> Path:
        """Restore the newest backup. The current file is backed up first,
        so calling undo() again toggles back (acts as redo)."""
        target = self.latest_backup()
        if target is None:
            raise FileNotFoundError("no backups to restore")
        self.backup()
        with open(target, encoding="utf-8-sig") as f:
            data = json.load(f)
        atomic_write_json(self.path, data)
        self.model = Project.model_validate(data)
        return target
