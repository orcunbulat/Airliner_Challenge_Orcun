# Run in nTop's console: rename section 25 (by moving its blocks into a correctly named one), then save the file
# and save a temporary copy so the real file can be colour-patched offline.
import json, os
_D = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun"
_S = json.load(open(os.path.join(_D, "systems", "out", "systems_L37500_p787.json")))["summary"]
_title = f"25 - Systems Routing ({_S['routes_ok']} routes, 13 systems)"
_old = [s for s in notebook.list_sections() if s["name"].startswith("25 - Systems Routing")]
_res = {}
if _old and _old[0]["name"] != _title:
    _old_id = _old[0]["id"]
    _blocks = [b["id"] for b in notebook.list_blocks(_old_id)]
    _new = notebook.add_section(_title)["id"]
    _a = notebook.add_block("core.var<text>", _new)["id"]
    _prev = _a
    for _b in _blocks:
        notebook.move_block(_b, targetBlockId=_prev); _prev = _b
    notebook.delete_block(_a)
    notebook.delete_section(_old_id)
_res["sections"] = [s["name"] for s in notebook.list_sections()][-3:]
_res["blocks"] = [b["id"] for b in notebook.list_blocks([s["id"] for s in notebook.list_sections() if s["name"] == _title][0])]
notebook.save_notebook()
notebook.save_notebook_as(os.path.join(_D, "Airliner - Systems (temp).ntop"))
_res["saved"] = True
print(json.dumps(_res)[:1500])
