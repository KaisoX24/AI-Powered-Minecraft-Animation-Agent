"""Core .miproject JSON engine: load, validate, modify, atomic save, backup, and undo."""

from __future__ import annotations

import copy
import json
import math
import os
import secrets
import shutil
import string
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .constants import (
    PROJECT_FORMAT,
    TRANSITIONS_SET,
    VALUE_NAMES_SET,
    empty_project_dict,
)

_ID_ALPHABET = string.ascii_uppercase + string.digits
_BACKUP_DIR_NAME = ".miproject_backups"
_MAX_BACKUPS_DEFAULT = 10


def generate_id(length: int = 16) -> str:
    """Generate a Mine-imator style alphanumeric save_id."""
    return "".join(secrets.choice(_ID_ALPHABET) for _ in range(length))


def compute_look_at_rotation(
    cam_pos: tuple[float, float, float],
    target_pos: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Compute Mine-imator camera (rot_x, rot_y, rot_z) to face target_pos.

    Mine-imator uses Z-up in .miproject coordinates:
    - rot_z = 0 looks along +Y; rot_z = 90 looks along +X (clockwise from +Y).
    - positive rot_x pitches down.
    """
    dx = target_pos[0] - cam_pos[0]
    dy = target_pos[1] - cam_pos[1]
    dz = target_pos[2] - cam_pos[2]
    horiz = math.hypot(dx, dy)
    if horiz < 1e-6 and abs(dz) < 1e-6:
        return (0.0, 0.0, 0.0)
    rot_z = math.degrees(math.atan2(dx, dy))
    rot_x = -math.degrees(math.atan2(dz, horiz))
    return (round(rot_x, 3), 0.0, round(rot_z, 3))


@dataclass(frozen=True)
class ValidationIssue:
    """A single validation finding on a .miproject structure."""

    severity: str  # "error" | "warning"
    path: str
    message: str


class ProjectError(Exception):
    """Raised when a .miproject operation fails safety or validation checks."""


def _default_inherit() -> dict[str, bool]:
    return {
        "position": True,
        "rotation": True,
        "scale": True,
        "alpha": True,
        "color": True,
        "texture": True,
        "surface": False,
        "subsurface": True,
        "visibility": True,
        "bend": True,
        "rot_point": False,
        "glow_color": True,
        "select": False,
        "pose": False,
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
    app.update({
        "hq_hiding": False,
        "lq_hiding": False,
        "blend_mode": "normal",
        "alpha_mode": 2,
    })
    return app


def _pos_rot_scale_values(
    position: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> dict[str, Any]:
    vals: dict[str, Any] = {}
    if position != (0.0, 0.0, 0.0):
        vals["POS_X"], vals["POS_Y"], vals["POS_Z"] = position
    if rotation != (0.0, 0.0, 0.0):
        vals["ROT_X"], vals["ROT_Y"], vals["ROT_Z"] = rotation
    if scale != (1.0, 1.0, 1.0):
        vals["SCA_X"], vals["SCA_Y"], vals["SCA_Z"] = scale
    return vals


class MineimatorProject:
    """In-memory representation of a Mine-imator .miproject JSON file."""

    def __init__(self, data: dict[str, Any], path: Path | None = None, loaded_mtime: float | None = None):
        self.data = data
        self.path = path
        self._loaded_mtime = loaded_mtime

    @classmethod
    def create(
        cls,
        name: str = "New project",
        width: int = 1280,
        height: int = 720,
        tempo: int = 24,
        path: str | Path | None = None,
    ) -> "MineimatorProject":
        """Create a new empty Mine-imator 2.0.2 project."""
        data = empty_project_dict(name=name, width=width, height=height, tempo=tempo)
        return cls(data=data, path=Path(path) if path else None)

    @classmethod
    def load(cls, path: str | Path) -> "MineimatorProject":
        """Load an existing .miproject JSON file, preserving all unknown fields."""
        p = Path(path)
        if not p.exists():
            raise ProjectError(f"Project file not found: {p}")
        try:
            raw = p.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectError(f"Failed to parse .miproject JSON at {p}: {exc}") from exc
        if not isinstance(data, dict):
            raise ProjectError(f"Invalid .miproject root type in {p}: expected object")
        return cls(data=data, path=p, loaded_mtime=p.stat().st_mtime)

    def save(
        self,
        path: str | Path | None = None,
        *,
        backup: bool = True,
        max_backups: int = _MAX_BACKUPS_DEFAULT,
        force: bool = False,
    ) -> Path:
        """Validate, back up existing file, and atomically write the .miproject JSON."""
        target = Path(path) if path is not None else self.path
        if target is None:
            raise ProjectError("No output path specified for save()")

        issues = [i for i in self.validate() if i.severity == "error"]
        if issues:
            summary = "; ".join(f"{i.path}: {i.message}" for i in issues[:5])
            raise ProjectError(f"Refusing to save invalid project: {summary}")

        if not force and self._loaded_mtime is not None and target.exists():
            current_mtime = target.stat().st_mtime
            if abs(current_mtime - self._loaded_mtime) > 1e-6:
                raise ProjectError(
                    f"External modification detected on {target}; reload before saving or pass force=True."
                )

        target.parent.mkdir(parents=True, exist_ok=True)
        if backup and target.exists():
            self._create_backup(target, max_backups=max_backups)

        payload = json.dumps(self.data, indent="\t", ensure_ascii=False)
        fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", suffix=".miproject", dir=str(target.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            os.replace(tmp_name, target)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

        self.path = target
        self._loaded_mtime = target.stat().st_mtime
        return target

    @staticmethod
    def _create_backup(target: Path, max_backups: int = _MAX_BACKUPS_DEFAULT) -> Path:
        backup_dir = target.parent / _BACKUP_DIR_NAME
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%f")
        backup_path = backup_dir / f"{target.stem}.{stamp}.miproject"
        shutil.copy2(target, backup_path)

        existing = sorted(backup_dir.glob(f"{target.stem}.*.miproject"), key=lambda p: p.stat().st_mtime)
        while len(existing) > max_backups:
            oldest = existing.pop(0)
            oldest.unlink(missing_ok=True)
        return backup_path

    @staticmethod
    def undo_last_change(path: str | Path) -> Path:
        """Restore the most recent timestamped backup for the given .miproject file."""
        target = Path(path)
        backup_dir = target.parent / _BACKUP_DIR_NAME
        if not backup_dir.exists():
            raise ProjectError(f"No backups found for {target}")
        backups = sorted(backup_dir.glob(f"{target.stem}.*.miproject"), key=lambda p: p.stat().st_mtime)
        if not backups:
            raise ProjectError(f"No backups found for {target}")
        latest = backups[-1]
        shutil.copy2(latest, target)
        latest.unlink(missing_ok=True)
        return target

    def _existing_ids(self) -> set[str]:
        ids: set[str] = set()
        for section in ("templates", "timelines", "resources"):
            for item in self.data.get(section, []):
                if isinstance(item, dict) and isinstance(item.get("id"), str):
                    ids.add(item["id"])
        return ids

    def _new_unique_id(self) -> str:
        used = self._existing_ids()
        for _ in range(100):
            candidate = generate_id()
            if candidate not in used:
                return candidate
        raise ProjectError("Unable to allocate unique save_id")

    def _next_tree_index(self, parent_id: str) -> int:
        return sum(
            1 for tl in self.data.get("timelines", [])
            if isinstance(tl, dict) and tl.get("parent") == parent_id
        )

    def get_timeline(self, timeline_id: str) -> dict[str, Any] | None:
        """Return timeline dict by id, or None if not found."""
        for tl in self.data.get("timelines", []):
            if isinstance(tl, dict) and tl.get("id") == timeline_id:
                return tl
        return None

    def find_timelines_by_name(self, name: str) -> list[dict[str, Any]]:
        """Return all timelines matching the given display name."""
        return [
            tl for tl in self.data.get("timelines", [])
            if isinstance(tl, dict) and tl.get("name") == name
        ]

    def add_folder(self, name: str, parent: str = "root") -> str:
        """Add a folder timeline and return its id."""
        tl_id = self._new_unique_id()
        self.data.setdefault("timelines", []).append({
            "id": tl_id,
            "type": "folder",
            "name": name,
            "temp": "null",
            "color_tag": "null",
            "hide": False,
            "lock": False,
            "ghost": False,
            "depth": 0,
            "default_values": {},
            "keyframes": {},
            "parent": parent,
            "parent_tree_index": self._next_tree_index(parent),
            "lock_bend": True,
            "tree_extend": True,
            "inherit": _default_inherit(),
            "scale_resize": True,
        })
        return tl_id

    def add_character(
        self,
        name: str,
        *,
        model_name: str = "human",
        model_state: dict[str, str] | None = None,
        model_version: int = 1,
        position: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        parent: str = "root",
        skin_resource_id: str = "default",
    ) -> str:
        """Add a character template and timeline, returning the timeline id."""
        temp_id = self._new_unique_id()
        tl_id = self._new_unique_id()
        state = model_state or ({"type": "wide", "variant": "steve"} if model_name == "human" else {})

        self.data.setdefault("templates", []).append({
            "id": temp_id,
            "type": "char",
            "name": name,
            "model_tex": skin_resource_id,
            "model_tex_material": "default",
            "model_tex_normal": "default",
            "model_use_blend_color": False,
            "model_blend_color": "#FFFFFF",
            "model": {
                "name": model_name,
                "state": state,
                "model_version": model_version,
            },
        })

        self.data.setdefault("timelines", []).append({
            "id": tl_id,
            "type": "char",
            "name": name,
            "temp": temp_id,
            "color_tag": "null",
            "hide": False,
            "lock": False,
            "ghost": False,
            "depth": 0,
            "parts": [],
            "default_values": _pos_rot_scale_values(position, rotation, scale),
            "keyframes": {},
            "parent": parent,
            "parent_tree_index": self._next_tree_index(parent),
            "lock_bend": True,
            "tree_extend": False,
            "inherit": _default_inherit(),
            "scale_resize": True,
            "rot_point_custom": False,
            "rot_point": [0, 0, 0],
            **_default_appearance(with_wind=False),
        })
        return tl_id

    def add_block(
        self,
        name: str,
        block_name: str = "grass_block",
        *,
        block_state: dict[str, str] | None = None,
        position: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        repeat: tuple[int, int, int] | None = None,
        parent: str = "root",
    ) -> str:
        """Add a block template and timeline, returning the timeline id."""
        temp_id = self._new_unique_id()
        tl_id = self._new_unique_id()
        self.data.setdefault("templates", []).append({
            "id": temp_id,
            "type": "block",
            "name": name,
            "block": {
                "name": block_name,
                "state": block_state or {},
                "tex": "default",
                "tex_material": "default",
                "tex_normal": "default",
                "randomize": True,
                "repeat_enable": repeat is not None,
                "repeat": list(repeat) if repeat is not None else [1, 1, 1],
            },
        })
        self.data.setdefault("timelines", []).append({
            "id": tl_id,
            "type": "block",
            "name": name,
            "temp": temp_id,
            "color_tag": "null",
            "hide": False,
            "lock": False,
            "ghost": False,
            "depth": 0,
            "default_values": _pos_rot_scale_values(position, rotation, scale),
            "keyframes": {},
            "parent": parent,
            "parent_tree_index": self._next_tree_index(parent),
            "lock_bend": True,
            "tree_extend": False,
            "inherit": _default_inherit(),
            "scale_resize": True,
            "rot_point_custom": False,
            "rot_point": [8, 0, 8],
            **_default_appearance(with_wind=True),
        })
        return tl_id

    def add_camera(
        self,
        name: str = "Camera",
        *,
        position: tuple[float, float, float] = (0.0, -64.0, 24.0),
        rotation: tuple[float, float, float] | None = None,
        look_at: tuple[float, float, float] | None = None,
        fov: float = 45.0,
        parent: str = "root",
        set_main_camera: bool = False,
    ) -> str:
        """Add a camera timeline (optionally aimed at look_at), returning its id."""
        tl_id = self._new_unique_id()
        rot = rotation if rotation is not None else (
            compute_look_at_rotation(position, look_at) if look_at is not None else (0.0, 0.0, 0.0)
        )
        defaults = _pos_rot_scale_values(position, rot)
        if fov != 45.0:
            defaults["CAM_FOV"] = fov

        self.data.setdefault("timelines", []).append({
            "id": tl_id,
            "type": "camera",
            "name": name,
            "temp": "null",
            "color_tag": "null",
            "hide": False,
            "lock": False,
            "ghost": False,
            "depth": 0,
            "default_values": defaults,
            "keyframes": {},
            "parent": parent,
            "parent_tree_index": self._next_tree_index(parent),
            "lock_bend": True,
            "tree_extend": False,
            "inherit": _default_inherit(),
            "scale_resize": True,
        })
        if set_main_camera:
            self.data.setdefault("project", {})["view_main_camera"] = tl_id
        return tl_id

    def add_light(
        self,
        name: str = "Light",
        *,
        light_type: str = "pointlight",
        position: tuple[float, float, float] = (0.0, 0.0, 48.0),
        rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
        color: str = "#FFFFFF",
        strength: float = 1.0,
        light_range: float = 250.0,
        parent: str = "root",
    ) -> str:
        """Add a pointlight or spotlight timeline, returning its id."""
        if light_type not in ("pointlight", "spotlight"):
            raise ProjectError(f"Unsupported light_type: {light_type}")
        tl_id = self._new_unique_id()
        defaults = _pos_rot_scale_values(position, rotation)
        defaults["LIGHT_COLOR"] = color
        defaults["LIGHT_STRENGTH"] = strength
        defaults["LIGHT_RANGE"] = light_range

        self.data.setdefault("timelines", []).append({
            "id": tl_id,
            "type": light_type,
            "name": name,
            "temp": "null",
            "color_tag": "null",
            "hide": False,
            "lock": False,
            "ghost": False,
            "depth": 0,
            "default_values": defaults,
            "keyframes": {},
            "parent": parent,
            "parent_tree_index": self._next_tree_index(parent),
            "lock_bend": True,
            "tree_extend": False,
            "inherit": _default_inherit(),
            "scale_resize": True,
        })
        return tl_id

    def set_keyframe(
        self,
        timeline_id: str,
        frame: int,
        values: dict[str, Any],
        *,
        transition: str = "linear",
    ) -> None:
        """Create or update a keyframe at integer frame on the given timeline."""
        if frame < 0:
            raise ProjectError(f"Frame must be >= 0, got {frame}")
        if transition not in TRANSITIONS_SET:
            raise ProjectError(f"Invalid transition '{transition}'")
        tl = self.get_timeline(timeline_id)
        if tl is None:
            raise ProjectError(f"Timeline not found: {timeline_id}")

        for key in values:
            if key not in VALUE_NAMES_SET:
                raise ProjectError(f"Unknown Mine-imator value key: {key}")

        keyframes = tl.setdefault("keyframes", {})
        frame_key = str(frame)
        kf = copy.deepcopy(keyframes.get(frame_key, {}))
        kf.update(values)
        if transition != "linear" or "TRANSITION" in kf:
            kf["TRANSITION"] = transition
        keyframes[frame_key] = kf

    def set_background(self, **kwargs: Any) -> None:
        """Update background settings (sky_time, biome, fog_show, etc.)."""
        bg = self.data.setdefault("background", {})
        for key, value in kwargs.items():
            bg[key] = value

    def set_render(self, **kwargs: Any) -> None:
        """Update render settings (render_samples, render_shadows, etc.)."""
        render = self.data.setdefault("render", {})
        for key, value in kwargs.items():
            render[key] = value

    def validate(self) -> list[ValidationIssue]:
        """Validate .miproject structure, IDs, parent links, and keyframe integrity."""
        issues: list[ValidationIssue] = []

        for required in ("format", "project", "render", "background", "templates", "timelines", "resources"):
            if required not in self.data:
                issues.append(ValidationIssue("error", required, f"Missing top-level key '{required}'"))

        fmt = self.data.get("format")
        if fmt != PROJECT_FORMAT:
            issues.append(ValidationIssue("warning", "format", f"Expected format {PROJECT_FORMAT}, found {fmt!r}"))

        template_ids: set[str] = set()
        for idx, tmpl in enumerate(self.data.get("templates", [])):
            tid = tmpl.get("id") if isinstance(tmpl, dict) else None
            if not tid:
                issues.append(ValidationIssue("error", f"templates[{idx}]", "Template missing 'id'"))
            elif tid in template_ids:
                issues.append(ValidationIssue("error", f"templates[{idx}]", f"Duplicate template id '{tid}'"))
            else:
                template_ids.add(tid)

        timeline_ids: set[str] = set()
        for idx, tl in enumerate(self.data.get("timelines", [])):
            if not isinstance(tl, dict):
                issues.append(ValidationIssue("error", f"timelines[{idx}]", "Timeline entry must be an object"))
                continue
            tl_id = tl.get("id")
            if not tl_id:
                issues.append(ValidationIssue("error", f"timelines[{idx}]", "Timeline missing 'id'"))
            elif tl_id in timeline_ids:
                issues.append(ValidationIssue("error", f"timelines[{idx}]", f"Duplicate timeline id '{tl_id}'"))
            else:
                timeline_ids.add(tl_id)

        for idx, tl in enumerate(self.data.get("timelines", [])):
            if not isinstance(tl, dict):
                continue
            temp_ref = tl.get("temp")
            if temp_ref not in (None, "null") and temp_ref not in template_ids:
                issues.append(ValidationIssue("error", f"timelines[{idx}].temp", f"Missing template '{temp_ref}'"))

            parent_ref = tl.get("parent")
            if parent_ref not in (None, "root", "null") and parent_ref not in timeline_ids:
                issues.append(ValidationIssue("error", f"timelines[{idx}].parent", f"Orphaned parent '{parent_ref}'"))

            keyframes = tl.get("keyframes", {})
            if isinstance(keyframes, dict):
                for frame_str, kf in keyframes.items():
                    try:
                        frame_num = int(frame_str)
                        if frame_num < 0:
                            issues.append(
                                ValidationIssue("error", f"timelines[{idx}].keyframes.{frame_str}", "Negative frame")
                            )
                    except ValueError:
                        issues.append(
                            ValidationIssue("error", f"timelines[{idx}].keyframes.{frame_str}", "Non-integer frame key")
                        )
                    if isinstance(kf, dict) and "TRANSITION" in kf and kf["TRANSITION"] not in TRANSITIONS_SET:
                        issues.append(
                            ValidationIssue(
                                "error",
                                f"timelines[{idx}].keyframes.{frame_str}.TRANSITION",
                                f"Invalid transition '{kf['TRANSITION']}'",
                            )
                        )

        return issues

    def get_overview(self) -> dict[str, Any]:
        """Return a concise summary of the project for agents and inspection."""
        proj = self.data.get("project", {})
        timelines = self.data.get("timelines", [])
        return {
            "format": self.data.get("format"),
            "created_in": self.data.get("created_in"),
            "name": proj.get("name"),
            "resolution": [proj.get("video_width"), proj.get("video_height")],
            "tempo": proj.get("tempo"),
            "main_camera": proj.get("view_main_camera"),
            "template_count": len(self.data.get("templates", [])),
            "timeline_count": len(timelines),
            "resource_count": len(self.data.get("resources", [])),
            "timelines": [
                {
                    "id": tl.get("id"),
                    "name": tl.get("name"),
                    "type": tl.get("type"),
                    "parent": tl.get("parent"),
                    "keyframe_frames": sorted(int(k) for k in tl.get("keyframes", {}).keys()),
                }
                for tl in timelines
                if isinstance(tl, dict)
            ],
        }
