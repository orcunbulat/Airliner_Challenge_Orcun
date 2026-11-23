# Run in nTop's console: put the imported system meshes into section 25 behind a note variable.
import json, os
_D = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems"
_sec = [s["id"] for s in notebook.list_sections() if s["name"].startswith("25 - Systems Routing")][0]
_note = "Systems routing note"
try:
    notebook.block_state(_note)
except Exception:
    _b = notebook.add_block("core.var<text>", _sec)["id"]
    notebook.set_block_input(_b, "Input", "213 routes in 13 systems, routed by systems/run.py (3D path-finder) on this airframe at L = 37,500 mm. "
                                          "One mesh per system colour, true bundle and tube diameters. Checks: systems/out/check_L37500_p787.json.")
    notebook.rename_variable(_b, _note)
_rec = json.load(open(os.path.join(_D, "ntop_import", "import_recipe.json")))
_prev, _res = _note, {}
for _n in [e["name"] for e in _rec["body"]]:
    try:
        notebook.move_block(_n, targetBlockId=_prev)
        _prev = _n; _res[_n] = "ok"
    except Exception as _e:
        _res[_n] = str(_e)[:150]
_res["_section_blocks"] = [b["id"] for b in notebook.list_blocks(_sec)]
print(json.dumps(_res)[:1800])
