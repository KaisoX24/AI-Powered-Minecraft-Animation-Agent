"""FastMCP stdio server exposing Mine-imator .miproject tools."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .tools import animation, assets, batch, desktop, project, scene

SERVER_INSTRUCTIONS = (
    "Controls official Mine-imator 2.0.2 by editing .miproject JSON files (auto-saved with backup per call).\n"
    "Conventions: Z is up; all positions/sizes/ranges passed to tools are in BLOCKS (converted internally to 16 units/block); "
    "characters face +Y; camera rot_z=0 looks along +Y and +90 along +X (prefer look_at=[x,y,z]).\n"
    "Always call list_assets before inventing character/block/item names, and call get_project_overview before editing existing scenes. "
    "Use apply_operations to build a full scene in one atomic backup/undo step."
)


def build_server() -> FastMCP:
    mcp = FastMCP("mineimator", instructions=SERVER_INSTRUCTIONS)
    for module in (project, assets, scene, animation, batch, desktop):
        for fn in module.TOOLS:
            mcp.add_tool(fn)
    return mcp


def main() -> None:
    build_server().run(transport="stdio")


if __name__ == "__main__":
    main()
