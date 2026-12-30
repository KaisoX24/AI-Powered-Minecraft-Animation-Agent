import json
from pathlib import Path
from ai_powered_minecraft_animation_agent.mineimator.project import MineImatorProject
from ai_powered_minecraft_animation_agent.mineimator.constants import HUMAN_PARTS
from ai_powered_minecraft_animation_agent.mineimator.assets import AssetCatalog
proj = MineImatorProject.load(Path(r"C:\Users\achar\Mine-imator\Projects\test\test_copy.miproject"))
# print(json.dumps(proj.model.templates[0], indent=2))

# char = proj.by_type("char")[0]
# print(json.dumps(char.model_dump(mode="json"), indent=2))
# print(json.dumps(proj.get("QGNSEG89R82X2X44").model_dump(mode="json"), indent=2))
# proj.add_camera("Camera 2")
# for t in proj.timelines:
#     if t.parent == "root":
#         print(t.type, t.model_extra["parent_tree_index"])
# c = proj.add_character("Alex", state={"type": "wide", "variant": "zombie"}, pos=(20, 10, 0))
# # print(proj.validate() or "valid", len(proj.timelines))
# proj.save()
state = AssetCatalog.parse_state("variant=zombie_villager")
proj.add_character("Villager", model="zombie_villager", state=state, pos=(30, 10, 0))
proj.save()

# cat = AssetCatalog.from_mineimator_dir(r"C:\Users\achar\Mine-imator")
# print(cat.require_character("zombie")["name"])
# cat.require_character("zombi")