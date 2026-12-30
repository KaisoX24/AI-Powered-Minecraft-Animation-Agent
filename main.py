import json
import sys

def show(value,name:str='root',depth:int=0,max_depth:int=6):
    size = f" ({len(value)})" if isinstance(value, (list, dict)) else ""
    print("  " * depth + f"{name}: {type(value).__name__}{size}")
    if depth >= max_depth:
        return
    if isinstance(value, dict):
        for key, child in value.items():
            show(child, key, depth + 1, max_depth)
    elif isinstance(value, list) and value:
        if all(isinstance(item, dict) for item in value):
            merged = {k: v for item in value for k, v in item.items()}
            show(merged, f"[{len(value)} items]", depth + 1, max_depth)
        else:
            show(value[0], f"[{len(value)} items]", depth + 1, max_depth)

with open(sys.argv[1],encoding='utf-8-sig')as f:
    show(json.load(f))

    