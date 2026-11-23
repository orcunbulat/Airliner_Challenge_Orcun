import json
_vis = []
for _s in notebook.list_sections():
    for _b in notebook.list_blocks(_s["id"]):
        try:
            if notebook.get_block_visibility(_b["id"]) and "implicit" in str(_b.get("funcId", "")):
                _vis.append(_b["id"])
        except Exception:
            pass
print(json.dumps(_vis))
