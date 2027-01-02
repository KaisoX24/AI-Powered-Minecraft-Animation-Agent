"""Desktop tools for official Mine-imator on Windows (stage recent, launch, capture viewport)."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import Image

from ...mineimator.win32_ipc import (
    capture_mineimator_window,
    launch_mineimator,
    stage_recent_project,
)
from ..context import get_workspace
from .project import ProjectRef


def open_in_mineimator(project: ProjectRef, launch: bool = True) -> dict[str, Any]:
    """Pin the project to slot 0 in Data/recent.midata and optionally launch official Mine-imator."""
    ws = get_workspace()
    path = ws.project_path(project)
    if not path.exists():
        raise ValueError(f"project '{project}' not found")
    recent_path = stage_recent_project(path, ws.mineimator_dir)
    pid = launch_mineimator(path, ws.mineimator_dir) if launch else None
    return {"project": ws.rel(path), "staged_in": str(recent_path), "pid": pid}


def capture_viewport(output_name: str = "viewport.png") -> Image:
    """Capture the running Mine-imator window via Win32 PrintWindow and return it as a PNG image."""
    ws = get_workspace()
    out_path = ws.projects_dir / ".captures" / Path(output_name).name
    saved = capture_mineimator_window(out_path)
    return Image(data=saved.read_bytes(), format="png")


TOOLS = [open_in_mineimator, capture_viewport]
