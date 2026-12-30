import json
import sys

with open(sys.argv[1], encoding="utf-8-sig") as f:
    data = json.load(f)

for t in data["timelines"]:
    print(
        t["type"],
        t["id"],
        "| temp:", t.get("temp"),
        "| part:", t.get("model_part_name"),
        "| part_of:", t.get("part_of"),
        "| parent:", t.get("parent"),
        "| frames:", list(t.get("keyframes", {})),
    )