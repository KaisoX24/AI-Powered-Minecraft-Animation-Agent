"""Shared server state: Mine-imator paths, asset catalog, project path sandbox, load/edit helpers."""

from __future__ import annotations

import os
from collections.abc import Iterator,Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from ..mineimator import AssetCatalog, MineImatorProject, find_mineimator_dir


@dataclass
class Workspace:
    """Everything a tool needs: where Mine-imator lives, where projects may be written, and the assets."""

    mineimator_dir: Path
    projects_dir: Path
    _catalog: AssetCatalog | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls) -> "Workspace":
        root = find_mineimator_dir()
        if root is None:
            raise RuntimeError("Mine-imator not found. Set MINEIMATOR_DIR to the install folder.")
        projects = Path(os.environ.get("MINEIMATOR_PROJECTS_DIR") or root / "Projects")
        return cls(mineimator_dir=root, projects_dir=projects)

    @property
    def catalog(self) -> AssetCatalog:
        """Asset catalog, loaded once on first use."""
        if self._catalog is None:
            self._catalog = AssetCatalog.from_mineimator_dir(self.mineimator_dir)
        return self._catalog

    # ---- Path sandbox ----

    def project_path(self, ref: str) -> Path:
        """Map a project reference to a .miproject path inside projects_dir.

        Accepts: 'my_scene' (-> my_scene/my_scene.miproject), 'folder/file.miproject',
        or an absolute path. Anything outside projects_dir is rejected.
        """
        root = self.projects_dir.resolve()
        p = Path(ref)
        if not p.is_absolute():
            if p.suffix.lower() == ".miproject":
                p = root / p
            else:
                nested = root / p / f"{p.name}.miproject"
                flat = root / f"{ref}.miproject"
                p = flat if (not nested.exists() and flat.exists()) else nested
        p = p.resolve()
        if not p.is_relative_to(root):
            raise ValueError(f"project path must be inside {root}")
        return p

    def rel(self, path: Path) -> str:
        """Project path as the LLM should refer to it (relative to projects_dir)."""
        return path.resolve().relative_to(self.projects_dir.resolve()).as_posix()

    def load(self, ref: str) -> MineImatorProject:
        path = self.project_path(ref)
        if not path.exists():
            raise ValueError(f"project '{ref}' not found. Use list_projects or create_project.")
        return MineImatorProject.load(path)

    @contextmanager
    def edit(self, ref: str) -> Generator[MineImatorProject]:
        """Load -> yield for changes -> validate + backup + atomic save. Nothing is saved on error."""
        proj = self.load(ref)
        yield proj
        proj.save()


_workspace: Workspace | None = None


def get_workspace() -> Workspace:
    global _workspace
    if _workspace is None:
        _workspace = Workspace.from_env()
    return _workspace


def set_workspace(ws: Workspace | None) -> None:
    """Override the workspace (used by tests)."""
    global _workspace
    _workspace = ws
