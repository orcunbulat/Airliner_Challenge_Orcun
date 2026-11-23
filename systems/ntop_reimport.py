# Run in nTop's console: replace the system meshes in section 25 with the current export.
import json, os
_D = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems"
_sec = [s["id"] for s in notebook.list_sections() if s["name"].startswith("25 - Systems Routing")][0]
_keep = {"Systems routing note", "Check: outer mould line", "Systems holes: floor beams", "Systems holes: aft bulkhead",
         "Floor beams with systems holes", "Bulkheads with grommet holes", "Check: primary structure (holed)"}
_del = []
for _b in notebook.list_blocks(_sec):
    if _b["id"] not in _keep and ("route" in _b["id"] or _b["id"].startswith(("Clamps", "Systems equipment", "Cabin interior"))):
        notebook.delete_variable(_b["id"]); _del.append(_b["id"])
_rec_path = os.path.join(_D, "ntop_import", "import_recipe.json")
notebook.import_recipe(_rec_path)
_names = [e["name"] for e in json.load(open(_rec_path))["body"]]
_prev, _st = "Systems routing note", {}
for _n in _names:
    notebook.move_block(_n, targetBlockId=_prev); _prev = _n
    _st[_n] = notebook.block_state(_n).get("buildState")
_S = json.load(open(os.path.join(_D, "out", "systems_L37500_p787.json")))["summary"]
notebook.set_block_input("Systems routing note", "Input",
    f"{_S['routes_ok']} of {_S['routes_total']} routes in 13 systems, routed by systems/run.py (3D path-finder) on this airframe at L = 37,500 mm, "
    f"through the floor-beam systems holes and aft-bulkhead grommets in this section. One mesh per system colour, true bundle and tube diameters. "
    f"Checks: systems/out/check_L37500_p787.json (Python) and systems/out/ntop_check.json (against these nTop bodies).")
print(json.dumps({"deleted": len(_del), "state": _st})[:1500])
