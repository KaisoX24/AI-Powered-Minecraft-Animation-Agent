"""Scene tools: thin auto-saving wrappers around mcp_server.operations."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from .. import operations as ops
from ..context import get_workspace
from .project import ProjectRef

ObjectRef = Annotated[str, Field(description="Object name (e.g. 'Steve') or body part ('Steve/right_arm')")]
Vec3 = Annotated[list[float], Field(description="[x, y, z] in blocks (Z is up; 1 block = 16 Mine-imator units)")]
Rot3 = Annotated[list[float], Field(description="[rot_x, rot_y, rot_z] in degrees")]
Scale3 = Annotated[list[float], Field(description="[scale_x, scale_y, scale_z] multiplier")]


def add_character(
    project: ProjectRef,
    name: Annotated[str, Field(description="Unique name for this character, e.g. 'Steve'")],
    model: Annotated[str, Field(description="Model name from list_assets('characters'), e.g. 'human', 'creeper'")] = "human",
    state: Annotated[dict[str, str] | None, Field(description="Optional state dict from describe_character, e.g. {'type': 'slim', 'variant': 'alex'}")] = None,
    pos: Vec3 | None = None,
    rot: Rot3 | None = None,
    parent: str | None = None,
) -> dict[str, Any]:
    """Add a character with its full .mimodel body-part tree. Characters face +Y; Z is up."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.add_character(proj, ws, name=name, model=model, state=state, pos=pos, rot=rot, parent=parent)


def add_block(
    project: ProjectRef,
    name: Annotated[str, Field(description="Unique name for this block group")],
    block: Annotated[str, Field(description="Block name from list_assets('blocks'), e.g. 'grass_block'")],
    pos: Vec3 | None = None,
    size: Annotated[list[int] | None, Field(description="Repeat count [x, y, z] in blocks for floors/walls")] = None,
    state: dict[str, str] | None = None,
    rot: Rot3 | None = None,
    parent: str | None = None,
) -> dict[str, Any]:
    """Add a block or repeated block slab/wall. Asset name is validated against the catalog."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.add_block(proj, ws, name=name, block=block, pos=pos, size=size, state=state, rot=rot, parent=parent)


def add_item(
    project: ProjectRef,
    name: Annotated[str, Field(description="Unique name for this item")],
    item: Annotated[str, Field(description="Item name from list_assets('items'), e.g. 'diamond_sword'")],
    parent: Annotated[str | None, Field(description="Optional parent (e.g. 'Steve/right_arm')")] = None,
    pos: Vec3 | None = None,
    rot: Rot3 | None = None,
    scale: Scale3 | None = None,
    is_3d: bool = True,
) -> dict[str, Any]:
    """Add a 2D or 3D item (often parented to a character's arm/hand)."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.add_item(proj, ws, name=name, item=item, parent=parent, pos=pos, rot=rot, scale=scale, is_3d=is_3d)


def add_camera(
    project: ProjectRef,
    name: Annotated[str, Field(description="Unique camera name")],
    pos: Vec3,
    look_at: Annotated[list[float] | None, Field(description="Target [x, y, z] in blocks to aim the camera at")] = None,
    rot: Rot3 | None = None,
    fov: float = 45.0,
    main: bool = True,
    parent: str | None = None,
) -> dict[str, Any]:
    """Add a camera. Pass look_at=[x, y, z] in blocks to auto-aim (Z up, 0 deg rot_z looks along +Y)."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.add_camera(proj, ws, name=name, pos=pos, look_at=look_at, rot=rot, fov=fov, main=main, parent=parent)


def add_light(
    project: ProjectRef,
    name: Annotated[str, Field(description="Unique light name")],
    pos: Vec3,
    type: Literal["pointlight", "spotlight"] = "pointlight",
    color: str = "#FFFFFF",
    strength: float = 1.0,
    range: Annotated[float, Field(description="Light range in blocks")] = 16.0,
    rot: Rot3 | None = None,
    parent: str | None = None,
) -> dict[str, Any]:
    """Add a pointlight or spotlight."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.add_light(
            proj, ws, name=name, pos=pos, type=type, color=color, strength=strength,
            range=range, rot=rot, parent=parent,
        )


def add_folder(
    project: ProjectRef,
    name: Annotated[str, Field(description="Unique folder name")],
    parent: str | None = None,
) -> dict[str, Any]:
    """Add a folder to organize objects in the timeline tree."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.add_folder(proj, ws, name=name, parent=parent)


def delete_object(project: ProjectRef, target: ObjectRef) -> dict[str, Any]:
    """Delete an object (and its children/body parts)."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.delete_object(proj, ws, target=target)


def rename_object(project: ProjectRef, target: ObjectRef, new_name: str) -> dict[str, Any]:
    """Rename an existing object."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.rename_object(proj, ws, target=target, new_name=new_name)


def set_background(project: ProjectRef, settings: dict[str, Any]) -> dict[str, Any]:
    """Update background settings (e.g. {'sky_time': 55, 'biome': 'plains', 'fog_show': true})."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.set_background(proj, ws, settings=settings)


def set_render(project: ProjectRef, settings: dict[str, Any]) -> dict[str, Any]:
    """Update render settings (e.g. {'render_samples': 32, 'render_shadows': true})."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.set_render(proj, ws, settings=settings)


TOOLS = [
    add_character,
    add_block,
    add_item,
    add_camera,
    add_light,
    add_folder,
    delete_object,
    rename_object,
    set_background,
    set_render,
]
