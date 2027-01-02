"""Batch tool: apply many scene/animation operations as a single backup & atomic save."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from .. import operations as ops
from ..context import get_workspace
from .project import ProjectRef


def apply_operations(
    project: ProjectRef,
    operations: Annotated[
        list[dict[str, Any]],
        Field(
            description=(
                "Ordered list of operations, each with 'op' and its arguments. "
                f"Valid ops: {sorted(ops.OPS)}. Positions are in blocks. "
                "If any operation fails, nothing is saved."
            )
        ),
    ],
) -> dict[str, Any]:
    """Run multiple scene/animation edits atomically in one backup and one undo step."""
    ws = get_workspace()
    with ws.edit(project) as proj:
        results = ops.run_batch(proj, ws, operations)
    return {"applied": len(results), "results": results}


TOOLS = [apply_operations]
