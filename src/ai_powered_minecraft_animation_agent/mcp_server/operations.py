"""Scene/animation operations on an already-loaded project.

Each op is `fn(proj, ws, **args) -> dict`. Single-call MCP tools and the `apply_operations`
batch tool both dispatch here, so behaviour is identical in both paths.
All positions/distances are in blocks; rotations in degrees.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..mineimator import MineImatorProject
from ..mineimator.constants import DEFAULT_PROJECT_SKELETON
from .context import Workspace
from .units import UNITS_PER_BLOCK, blocks_to_units, build_values, vec3

Op = Callable[..., dict[str, Any]]


class KeyframeSpec(BaseModel):
    """One keyframe in block units."""

    model_config = ConfigDict(extra="forbid")

    frame: int = Field(ge=0, description="Frame number (fps = project tempo, default 24)")
    pos: list[float] | None = Field(default=None, description="[x, y, z] in blocks")
    rot: list[float] | None = Field(default=None, description="[x, y, z] degrees")
    scale: list[float] | None = Field(default=None, description="[x, y, z] multiplier")
    values: dict[str, Any] | None = Field(default=None, description="Raw Mine-imator values, e.g. CAM_FOV, BEND_ANGLE_X, ALPHA")
    transition: str = Field(default="linear", description="Easing INTO the next keyframe, e.g. linear, easeinoutquad")


# ---------------- Scene ----------------

def add_character(
    proj: MineImatorProject, ws: Workspace, *, name: str, model: str = "human",
    state: dict[str, str] | None = None, pos: list[float] | None = None,
    rot: list[float] | None = None, parent: str | None = None,
) -> dict[str, Any]:
    tl = proj.add_character(
        name, model=model, state=state,
        pos=blocks_to_units(vec3(pos, (0, 0, 0), "pos")),
        rot=vec3(rot, (0, 0, 0), "rot"),
        parent=proj.resolve_parent(parent),
        catalog=ws.catalog,
    )
    return {"added": name, "type": "char", "model": model,
            "parts": [p.model_part_name for p in proj.parts_of(tl.id)]}


def add_block(
    proj: MineImatorProject, ws: Workspace, *, name: str, block: str,
    pos: list[float] | None = None, size: list[int] | None = None,
    state: dict[str, str] | None = None, rot: list[float] | None = None,
    parent: str | None = None,
) -> dict[str, Any]:
    repeat = None
    if size is not None:
        sx, sy, sz = (int(v) for v in vec3(size, (1, 1, 1), "size"))
        if min(sx, sy, sz) < 1:
            raise ValueError("size values must be >= 1")
        repeat = (sx, sy, sz) if (sx, sy, sz) != (1, 1, 1) else None
    proj.add_block(
        name, block, state=state,
        pos=blocks_to_units(vec3(pos, (0, 0, 0), "pos")),
        rot=vec3(rot, (0, 0, 0), "rot"),
        repeat=repeat, parent=proj.resolve_parent(parent), catalog=ws.catalog,
    )
    return {"added": name, "type": "block", "block": block, "size": list(repeat or (1, 1, 1))}


def add_item(
    proj: MineImatorProject, ws: Workspace, *, name: str, item: str,
    parent: str | None = None, pos: list[float] | None = None,
    rot: list[float] | None = None, scale: list[float] | None = None, is_3d: bool = True,
) -> dict[str, Any]:
    ws.catalog.require_item(item)
    proj.add_item(
        name, item, is_3d=is_3d,
        pos=blocks_to_units(vec3(pos, (0, 0, 0), "pos")),
        rot=vec3(rot, (0, 0, 0), "rot"),
        scale=vec3(scale, (1, 1, 1), "scale"),
        parent=proj.resolve_parent(parent),
    )
    return {"added": name, "type": "item", "item": item, "parent": parent or "root"}


def add_camera(
    proj: MineImatorProject, ws: Workspace, *, name: str, pos: list[float],
    look_at: list[float] | None = None, rot: list[float] | None = None,
    fov: float = 45.0, main: bool = True, parent: str | None = None,
) -> dict[str, Any]:
    p = blocks_to_units(vec3(pos, (0, 0, 0), "pos"))
    target = blocks_to_units(vec3(look_at, (0, 0, 0), "look_at")) if look_at is not None else None
    tl = proj.add_camera(
        name, pos=p, rot=vec3(rot, (0, 0, 0), "rot") if rot is not None else None,
        look_at=target, fov=fov, parent=proj.resolve_parent(parent), set_main_camera=main,
    )
    dv = (tl.model_extra or {}).get("default_values", {})
    return {"added": name, "type": "camera", "main": main,
            "rot": [dv.get("ROT_X", 0), dv.get("ROT_Y", 0), dv.get("ROT_Z", 0)]}


def add_light(
    proj: MineImatorProject, ws: Workspace, *, name: str, pos: list[float],
    type: str = "pointlight", color: str = "#FFFFFF", strength: float = 1.0,
    range: float = 16.0, rot: list[float] | None = None, parent: str | None = None,
) -> dict[str, Any]:
    proj.add_light(
        name, light_type=type,
        pos=blocks_to_units(vec3(pos, (0, 0, 0), "pos")),
        rot=vec3(rot, (0, 0, 0), "rot"),
        color=color, strength=strength, light_range=range * UNITS_PER_BLOCK,
        parent=proj.resolve_parent(parent),
    )
    return {"added": name, "type": type}


def add_folder(proj: MineImatorProject, ws: Workspace, *, name: str, parent: str | None = None) -> dict[str, Any]:
    proj.add_folder(name, parent=proj.resolve_parent(parent))
    return {"added": name, "type": "folder"}


def delete_object(proj: MineImatorProject, ws: Workspace, *, target: str) -> dict[str, Any]:
    tl = proj.resolve(target)
    if tl.part_of is not None:
        raise ValueError("body parts cannot be deleted; delete the whole character")
    removed = proj.delete_timeline(tl.id)
    if proj.model.project.get("view_main_camera") in removed:
        proj.model.project["view_main_camera"] = -4
    return {"deleted": target, "removed_timelines": len(removed)}


def rename_object(proj: MineImatorProject, ws: Workspace, *, target: str, new_name: str) -> dict[str, Any]:
    proj.rename_timeline(proj.resolve(target).id, new_name)
    return {"renamed": target, "to": new_name}


# ---------------- Values / animation ----------------

def set_values(
    proj: MineImatorProject, ws: Workspace, *, target: str,
    pos: list[float] | None = None, rot: list[float] | None = None,
    scale: list[float] | None = None, values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    vals = build_values(pos, rot, scale, values)
    if not vals:
        raise ValueError("nothing to set: give pos, rot, scale or values")
    proj.set_values(proj.resolve(target).id, vals)
    return {"updated": target, "keys": sorted(vals)}


def set_keyframes(
    proj: MineImatorProject, ws: Workspace, *, target: str, keyframes: list[dict[str, Any]],
) -> dict[str, Any]:
    if not keyframes:
        raise ValueError("keyframes list is empty")
    tl = proj.resolve(target)
    engine_kfs = []
    for raw in keyframes:
        try:
            kf = raw if isinstance(raw, KeyframeSpec) else KeyframeSpec.model_validate(raw)
        except ValidationError as exc:
            raise ValueError(f"invalid keyframe {raw}: {exc.errors()[0]['msg']}") from exc
        vals = build_values(kf.pos, kf.rot, kf.scale, kf.values)
        if not vals:
            raise ValueError(f"keyframe at frame {kf.frame} sets nothing")
        engine_kfs.append({"frame": kf.frame, "values": vals, "transition": kf.transition})
    proj.set_keyframes(tl.id, engine_kfs)
    return {"target": target, "frames": sorted(tl.keyframes.keys())}


def delete_keyframe(proj: MineImatorProject, ws: Workspace, *, target: str, frame: int) -> dict[str, Any]:
    removed = proj.delete_keyframe(proj.resolve(target).id, int(frame))
    if not removed:
        raise ValueError(f"'{target}' has no keyframe at frame {frame}")
    return {"target": target, "deleted_frame": frame}


# ---------------- Project settings ----------------

def _update_section(section: dict[str, Any], allowed: dict[str, Any], settings: dict[str, Any], label: str) -> list[str]:
    unknown = sorted(set(settings) - set(allowed))
    if unknown:
        raise ValueError(f"unknown {label} keys {unknown}. Valid: {sorted(allowed)}")
    section.update(settings)
    return sorted(settings)


def set_background(proj: MineImatorProject, ws: Workspace, *, settings: dict[str, Any]) -> dict[str, Any]:
    keys = _update_section(proj.model.background, DEFAULT_PROJECT_SKELETON["background"], settings, "background")
    return {"background_updated": keys}


def set_render(proj: MineImatorProject, ws: Workspace, *, settings: dict[str, Any]) -> dict[str, Any]:
    keys = _update_section(proj.model.render, DEFAULT_PROJECT_SKELETON["render"], settings, "render")
    return {"render_updated": keys}


OPS: dict[str, Op] = {
    "add_character": add_character,
    "add_block": add_block,
    "add_item": add_item,
    "add_camera": add_camera,
    "add_light": add_light,
    "add_folder": add_folder,
    "delete_object": delete_object,
    "rename_object": rename_object,
    "set_values": set_values,
    "set_keyframes": set_keyframes,
    "delete_keyframe": delete_keyframe,
    "set_background": set_background,
    "set_render": set_render,
}


def run_batch(proj: MineImatorProject, ws: Workspace, operations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run ops in order on one loaded project. Raises on the first failure (caller then skips saving)."""
    results: list[dict[str, Any]] = []
    for i, raw in enumerate(operations):
        args = dict(raw)
        name = args.pop("op", None)
        fn = OPS.get(str(name))
        if fn is None:
            raise ValueError(f"operation {i}: unknown op '{name}'. Valid ops: {sorted(OPS)}")
        try:
            results.append(fn(proj, ws, **args))
        except TypeError as exc:
            raise ValueError(f"operation {i} ({name}): bad arguments: {exc}") from exc
        except ValueError as exc:
            raise ValueError(f"operation {i} ({name}) failed: {exc}. Nothing was saved.") from exc
    return results
