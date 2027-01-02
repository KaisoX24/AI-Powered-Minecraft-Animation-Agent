"""Phase 1 manual test runner: generates real .miproject files to inspect in Mine-imator 2.0.2.

Usage:
    uv run python main.py          # runs all 3 cases
    uv run python main.py 1        # dynamic mob rigs + blocks
    uv run python main.py 2        # keyframed walk/wave animation + moving camera
    uv run python main.py 3        # 1920x1080 thumbnail hero shot
"""

from __future__ import annotations

import sys
from pathlib import Path

from ai_powered_minecraft_animation_agent.mineimator import (
    AssetCatalog,
    MineImatorProject,
)
from ai_powered_minecraft_animation_agent.mineimator.win32_ipc import (
    stage_recent_project,
)

MINEIMATOR_DIR = Path(r"C:\Users\achar\Mine-imator")
OUT_DIR = MINEIMATOR_DIR / "Projects" / "phase1_tests"


def _find_part_id(proj: MineImatorProject, char_id: str, part_name: str) -> str:
    for part in proj.parts_of(char_id):
        if part.model_part_name == part_name:
            return part.id
    raise ValueError(f"Part '{part_name}' not found on {char_id}")


def _finalize(proj: MineImatorProject, label: str) -> Path:
    problems = proj.validate()
    if problems:
        raise RuntimeError(f"[{label}] validation failed: {problems}")
    proj.save()
    ov = proj.get_overview()
    print(f"[{label}] saved -> {proj.path}")
    print(f"  timelines={ov['timeline_count']} templates={ov['template_count']} main_cam={ov['main_camera']}")
    return proj.path


def case_1_dynamic_mobs(catalog: AssetCatalog) -> Path:
    """Steve + Creeper + Slime (real .mimodel parts from 1.20.2.zip) on a block floor."""
    proj = MineImatorProject.create(
        OUT_DIR / "01_dynamic_mobs.miproject",
        name="Phase1 - Dynamic Mobs",
    )
    folder = proj.add_folder("Mobs")
    steve = proj.add_character("Steve", model="human", pos=(-32, 0, 0), parent=folder.id, catalog=catalog)
    creeper = proj.add_character("Creeper", model="creeper", pos=(0, 0, 0), parent=folder.id, catalog=catalog)
    slime = proj.add_character("Slime", model="slime", pos=(32, 0, 0), parent=folder.id, catalog=catalog)

    proj.add_block("Floor", "grass_block", pos=(-64, -64, -16), repeat=(8, 8, 1), catalog=catalog)
    log_block = catalog.list_blocks("log")[0]
    proj.add_block("LogPillar", log_block, pos=(-48, 32, 0), repeat=(1, 1, 3), catalog=catalog)

    proj.add_camera(
        "MainCam",
        pos=(0, -110, 32),
        look_at=(0, 0, 16),
        fov=42.0,
        set_main_camera=True,
    )

    print("  Steve parts  :", [p.model_part_name for p in proj.parts_of(steve.id)])
    print("  Creeper parts:", [p.model_part_name for p in proj.parts_of(creeper.id)])
    print("  Slime parts  :", [p.model_part_name for p in proj.parts_of(slime.id)])
    return _finalize(proj, "case_1_dynamic_mobs")


def case_2_animation(catalog: AssetCatalog) -> Path:
    """48-frame animation: Steve walks forward holding a diamond sword and waves; camera pans."""
    proj = MineImatorProject.create(
        OUT_DIR / "02_keyframed_animation.miproject",
        name="Phase1 - Keyframed Animation",
        tempo=24,
    )
    proj.add_block("Ground", "grass_block", pos=(-64, -64, -16), repeat=(8, 8, 1), catalog=catalog)

    steve = proj.add_character("Steve", model="human", pos=(0, -24, 0), catalog=catalog)
    right_arm = _find_part_id(proj, steve.id, "right_arm")
    left_arm = _find_part_id(proj, steve.id, "left_arm")
    right_leg = _find_part_id(proj, steve.id, "right_leg")
    left_leg = _find_part_id(proj, steve.id, "left_leg")
    proj.add_item("DiamondSword", "diamond_sword", is_3d=True, pos=(0, 0, -10), parent=right_arm)

    creeper = proj.add_character("Creeper", model="creeper", pos=(0, 48, 0), rot=(0, 0, 180), catalog=catalog)
    creeper_head = _find_part_id(proj, creeper.id, "head")

    # Walk cycle keyframes on Steve (frames 0 -> 12 -> 24 -> 36 -> 48)
    proj.set_keyframe(steve.id, 0, {"POS_Y": -24.0})
    proj.set_keyframe(steve.id, 48, {"POS_Y": 16.0}, transition="easeinoutquad")
    for frame, swing in ((0, 0.0), (12, 30.0), (24, -30.0), (36, 30.0), (48, 0.0)):
        proj.set_keyframe(right_leg, frame, {"ROT_X": swing}, transition="easeinoutsine")
        proj.set_keyframe(left_leg, frame, {"ROT_X": -swing}, transition="easeinoutsine")
        proj.set_keyframe(left_arm, frame, {"ROT_X": swing}, transition="easeinoutsine")
    # Raise sword arm at the end
    proj.set_keyframe(right_arm, 0, {"ROT_X": 0.0})
    proj.set_keyframe(right_arm, 24, {"ROT_X": -35.0}, transition="easeinoutquad")
    proj.set_keyframe(right_arm, 48, {"ROT_X": -110.0}, transition="easeoutback")

    # Creeper head looks toward Steve
    proj.set_keyframe(creeper_head, 0, {"ROT_Z": 0.0})
    proj.set_keyframe(creeper_head, 24, {"ROT_Z": 25.0}, transition="easeinoutsine")
    proj.set_keyframe(creeper_head, 48, {"ROT_Z": -20.0}, transition="easeinoutsine")

    # Panning camera
    cam = proj.add_camera(
        "ActionCam",
        pos=(-72, -64, 28),
        look_at=(0, 8, 16),
        fov=40.0,
        set_main_camera=True,
    )
    proj.set_keyframe(cam.id, 0, {"POS_X": -72.0, "POS_Y": -64.0})
    proj.set_keyframe(cam.id, 48, {"POS_X": 64.0, "POS_Y": -56.0}, transition="easeinoutquad")

    return _finalize(proj, "case_2_animation")


def case_3_thumbnail(catalog: AssetCatalog) -> Path:
    """1920x1080 hero thumbnail: sunset lighting, key/rim lights, tight low-angle camera."""
    proj = MineImatorProject.create(
        OUT_DIR / "03_thumbnail_hero.miproject",
        name="Phase1 - Thumbnail Hero",
        width=1920,
        height=1080,
    )
    proj.set_background(sky_time=55, biome="plains", fog_show=True)
    proj.set_render(render_samples=32, render_shadows=True, render_glow=True, render_aa=True)

    proj.add_block("Floor", "grass_block", pos=(-80, -80, -16), repeat=(10, 10, 1), catalog=catalog)

    steve = proj.add_character("Steve", model="human", pos=(-16, 0, 0), rot=(0, 0, 20), catalog=catalog)
    right_arm = _find_part_id(proj, steve.id, "right_arm")
    steve_head = _find_part_id(proj, steve.id, "head")
    proj.set_values(right_arm, {"ROT_X": -85.0, "ROT_Z": -15.0})
    proj.set_values(steve_head, {"ROT_Z": 15.0, "ROT_X": -5.0})
    proj.add_item("HeroSword", "diamond_sword", is_3d=True, pos=(0, 0, -10), parent=right_arm)

    creeper = proj.add_character("Creeper", model="creeper", pos=(20, 24, 0), rot=(0, 0, -150), catalog=catalog)
    proj.set_values(creeper.id, {"SCA_X": 1.1, "SCA_Y": 1.1, "SCA_Z": 1.1})

    proj.add_light("KeyLight", light_type="spotlight", pos=(-40, -48, 56), color="#FFE2B0", strength=2.0)
    proj.add_light("RimLight", light_type="pointlight", pos=(36, 48, 36), color="#66C2FF", strength=1.5)

    proj.add_camera(
        "ThumbCam",
        pos=(-10, -56, 16),
        look_at=(2, 12, 18),
        fov=36.0,
        set_main_camera=True,
    )
    return _finalize(proj, "case_3_thumbnail")


def main() -> None:
    catalog = AssetCatalog.from_mineimator_dir(MINEIMATOR_DIR)
    print(f"Loaded Mine-imator assets v{catalog.minecraft_version} from {catalog.midata_path}")

    cases = {
        "1": case_1_dynamic_mobs,
        "2": case_2_animation,
        "3": case_3_thumbnail,
    }
    selected = sys.argv[1:] or list(cases.keys())
    last_path: Path | None = None
    for key in selected:
        if key not in cases:
            raise SystemExit(f"Unknown case '{key}'. Choose from: {', '.join(cases)}")
        last_path = cases[key](catalog)

    if last_path is not None:
        stage_recent_project(last_path, MINEIMATOR_DIR)
        print(f"Staged '{last_path.name}' as slot 0 in recent.midata")


if __name__ == "__main__":
    main()
