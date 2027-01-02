"""Project tools: list, create, inspect, validate, undo."""

from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import Field

from ...mineimator import MineImatorProject
from ..context import get_workspace
from ..units import units_to_blocks

ProjectRef = Annotated[str, Field(description="Project name or path relative to the Projects folder, as returned by list_projects")]


def list_projects() -> dict[str, Any]:
    """List all Mine-imator projects in the Projects folder."""
    ws = get_workspace()
    root = ws.projects_dir
    projects = [
        ws.rel(p) for p in sorted(root.rglob("*.miproject"))
        if ".backups" not in p.parts
    ] if root.exists() else []
    return {"projects_dir": str(root), "projects": projects}


def create_project(
    name: Annotated[str, Field(description="Project name; letters, digits, spaces, - and _")],
    width: int = 1280,
    height: int = 720,
    fps: int = 24,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Create a new empty project (with default sky and grass ground). Use 1920x1080 for thumbnails, 1080x1920 for Shorts."""
    if not re.fullmatch(r"[\w\- ]{1,64}", name):
        raise ValueError("name may only contain letters, digits, spaces, - and _")
    ws = get_workspace()
    path = ws.project_path(name)
    if path.exists() and not overwrite:
        raise ValueError(f"project '{name}' already exists; pass overwrite=true or pick another name")
    proj = MineImatorProject.create(path, name=name, width=width, height=height, tempo=fps)
    proj.save()
    return {"project": ws.rel(path), "resolution": [width, height], "fps": fps}


def _describe(proj: MineImatorProject, ref: str) -> dict[str, Any]:
    meta = proj.model.project
    refs: dict[str, str] = {}
    for t in proj.objects():
        refs[t.id] = proj.name_of(t)
    for t in proj.timelines:
        if t.part_of is not None:
            refs[t.id] = f"{refs.get(t.part_of, '?')}/{t.model_part_name}"

    objects: list[dict[str, Any]] = []
    last_frame = 0
    for t in proj.timelines:
        if t.keyframes:
            last_frame = max(last_frame, max(t.keyframes))
    for t in proj.objects():
        dv = (t.model_extra or {}).get("default_values") or {}
        entry: dict[str, Any] = {
            "name": proj.name_of(t),
            "type": t.type,
            "parent": refs.get(t.parent) if t.parent != "root" else None,
            "pos": [units_to_blocks(dv.get(k, 0)) for k in ("POS_X", "POS_Y", "POS_Z")],
        }
        rot = [dv.get(k, 0) for k in ("ROT_X", "ROT_Y", "ROT_Z")]
        if any(rot):
            entry["rot"] = rot
        if t.keyframes:
            entry["keyframes"] = sorted(t.keyframes)
        temp = proj.template_of(t) or {}
        if t.type == "char":
            entry["model"] = (temp.get("model") or {}).get("name")
            parts = proj.parts_of(t.id)
            entry["parts"] = [p.model_part_name for p in parts]
            animated = {p.model_part_name: sorted(p.keyframes) for p in parts if p.keyframes}
            if animated:
                entry["animated_parts"] = animated
        elif t.type == "block":
            block = temp.get("block") or {}
            entry["block"] = block.get("name")
            if block.get("repeat_enable"):
                entry["size"] = block.get("repeat")
        elif t.type == "item":
            entry["item"] = (temp.get("item") or {}).get("name")
        objects.append(entry)

    return {
        "project": ref,
        "name": meta.get("name"),
        "resolution": [meta.get("video_width"), meta.get("video_height")],
        "fps": meta.get("tempo"),
        "main_camera": refs.get(meta.get("view_main_camera")),
        "length_frames": last_frame,
        "objects": objects,
    }


def get_project_overview(project: ProjectRef) -> dict[str, Any]:
    """Show every object in the scene: name, type, parent, position (blocks), keyframe frames, character parts. Call this before editing."""
    ws = get_workspace()
    proj = ws.load(project)
    return _describe(proj, ws.rel(proj.path))


def validate_project(project: ProjectRef) -> dict[str, Any]:
    """Check the project for broken references (orphaned parents, missing templates, bad keyframes)."""
    proj = get_workspace().load(project)
    problems = proj.validate()
    return {"valid": not problems, "problems": problems}


def undo_last_change(project: ProjectRef) -> dict[str, Any]:
    """Restore the project to its state before the last change. Calling it again redoes that change."""
    ws = get_workspace()
    proj = ws.load(project)
    restored = proj.undo()
    return {"project": ws.rel(proj.path), "restored_from": restored.name}


TOOLS = [list_projects, create_project, get_project_overview, validate_project, undo_last_change]
