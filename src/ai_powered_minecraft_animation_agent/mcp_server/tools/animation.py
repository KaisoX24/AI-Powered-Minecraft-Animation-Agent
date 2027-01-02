"""Animation and posing tools: thin auto-saving wrappers around mcp_server.operations."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from .. import operations as ops
from ..context import get_workspace
from .project import ProjectRef
from .scene import ObjectRef, Rot3, Scale3, Vec3


def set_values(
    project: ProjectRef,
    target: ObjectRef,
    pos: Vec3 | None = None,
    rot: Rot3 | None = None,
    scale: Scale3 | None = None,
    values: Annotated[dict[str, Any] | None, Field(description="Optional raw Mine-imator values (POS_* are converted from blocks)")] = None,
) -> dict[str, Any]:
    """Set default pose/transform values on an object or body part (e.g. 'Steve/right_arm')."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.set_values(proj, ws, target=target, pos=pos, rot=rot, scale=scale, values=values)


def set_keyframes(
    project: ProjectRef,
    target: ObjectRef,
    keyframes: Annotated[
        list[dict[str, Any]],
        Field(description="List of {frame, pos?, rot?, scale?, values?, transition?}. Positions are in blocks."),
    ],
) -> dict[str, Any]:
    """Create or update multiple keyframes on an object or body part in one call."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.set_keyframes(proj, ws, target=target, keyframes=keyframes)


def delete_keyframe(project: ProjectRef, target: ObjectRef, frame: int) -> dict[str, Any]:
    """Delete a keyframe at the given frame number."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        return ops.delete_keyframe(proj, ws, target=target, frame=frame)


TOOLS = [set_values, set_keyframes, delete_keyframe]
