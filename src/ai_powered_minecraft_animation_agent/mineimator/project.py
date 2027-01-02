import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
import random
import string
import copy

from ai_powered_minecraft_animation_agent.mineimator.schema import Project, Timeline
from ai_powered_minecraft_animation_agent.mineimator.constants import BODYPART_DEFAULTS,HUMAN_PARTS


def atomic_write_json(path: Path, data: dict) -> None:
    """Write JSON via a temp file in the same folder, then atomically swap it in."""
    path = Path(path)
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

def new_id()->str:
    alph=string.ascii_uppercase+string.digits
    return "".join(random.choices(alph,k=16))


class MineImatorProject:
    BACKUP_DIR = ".backups"

    def __init__(self, path: Path, model: Project):
        self.path = Path(path)
        self.model = model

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
            if any(frame < 0 for frame in t.keyframes):
                problems.append(f"{label}: negative keyframe index")
        return problems

    def to_dict(self) -> dict:
        return self.model.model_dump(mode="json", exclude_unset=True)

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
        matches = sorted(
            self._backup_dir().glob(f"{self.path.stem}.*{self.path.suffix}")
        )
        return matches[-1] if matches else None

    def next_tree_index(self, parent_id: str) -> int:
        used = [
            t.model_extra.get("parent_tree_index", -1)
            for t in self.timelines
            if t.parent == parent_id
        ]
        return max(used, default=-1) + 1

    def add_camera(self, name: str = "Camera", pos=(0.0, 0.0, 0.0)) -> Timeline:
        existing = next(iter(self.by_type("camera")), None)
        if existing is not None:
            raw = existing.model_dump(mode="json")
        else:
            raw = {
                "type": "camera",
                "temp": "null",
                "color_tag": "null",
                "hide": False,
                "lock": False,
                "ghost": False,
                "depth": 0,
                "parent": "root",
                "lock_bend": True,
                "tree_extend": False,
                "inherit": {
                    "position": True, "rotation": True, "scale": True, "alpha": True,
                    "color": True, "texture": True, "surface": False, "subsurface": True,
                    "visibility": True, "bend": True, "rot_point": False,
                    "glow_color": True, "select": False, "pose": False,
                },
                "scale_resize": True,
            }
        raw.update(
            id=new_id(),
            name=name,
            keyframes={},
            parent_tree_index=self.next_tree_index("root"),
            default_values={"POS_X": pos[0], "POS_Y": pos[1], "POS_Z": pos[2]},
        )
        tl = Timeline.model_validate(raw)
        self.model.timelines.append(tl)
        return tl

    def add_character(self,name:str="",model:str="human",state=None,pos=(0.0, 0.0, 0.0),catalog=None)->Timeline:
        parts_table=HUMAN_PARTS
        if catalog is not None:
            char_def=catalog.require_character(model)
            if state is None:
                state = catalog.parse_state(char_def.get("default_state"))
            parts_table = catalog.get_parts(catalog.model_file(model, state))
        temp_id=self.add_template(model,state)
        char_id=new_id()

        char_raw=copy.deepcopy(BODYPART_DEFAULTS)
        char_raw.update(
            id=char_id, type="char", name=name, temp=temp_id,
            parent="root", part_of=None, model_part_name=None,
            parent_tree_index=self.next_tree_index("root"),
            tree_extend=True, scale_resize=True, parts=[],
            default_values={"POS_X": pos[0], "POS_Y": pos[1], "POS_Z": pos[2]},
        )
        char_raw["inherit"].update(alpha=False, color=False, texture=False, rot_point=False)

        ids={None:char_id}
        for part,parent,index in parts_table:
            ids[part]=new_id()
            raw=copy.deepcopy(BODYPART_DEFAULTS)
            raw.update(
                id=ids[part], temp=temp_id, parent=ids[parent], part_of=char_id,
                model_part_name=part, parent_tree_index=index,
            )
            self.model.timelines.append(Timeline.model_validate(raw))
            char_raw['parts'].append(ids[part])

        char=Timeline.model_validate(char_raw)
        self.model.timelines.append(char)
        return char

    def add_template(self, model: str = "human", state: dict | None = None) -> str:
        tid = new_id()
        self.model.templates.append({
            "id": tid,
            "type": "char",
            "name": "",
            "model_tex": "default",
            "model_tex_material": "default",
            "model_tex_normal": "default",
            "model_use_blend_color": False,
            "model_blend_color": "#FFFFFF",
            "model": {
                "name": model,
                "state": state or {"type": "wide", "variant": "steve"},
                "model_version": 1,
            },
        })
        return tid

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


if __name__ == "__main__":
    import sys

    proj = MineImatorProject.load(Path(sys.argv[1]))
    print("timelines:", len(proj.timelines))
    print("problems:", proj.validate() or "none")