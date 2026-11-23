# Run in nTop's console (after export_ntop.py + export_implicit.py): put the routed systems into section 25 as
# native implicits. Every system colour is an imported thick-lattice graph (.ltcx, true radius per node) turned into
# an implicit body; clamps likewise. Equipment and cabin boxes stay imported meshes (they are boxes, not implicits).
# Then "Airliner final geometry" = structure (holed) + all system implicits + equipment/cabin, set as the notebook output.
import json, os
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
_D = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems"
_I = os.path.join(_D, "ntop_implicit")
_G = json.load(open(os.path.join(_I, "groups.json")))
_sec = [s["id"] for s in notebook.list_sections() if s["name"].startswith("25 - Systems Routing")][0]
_keep = {"Systems routing note", "Check: outer mould line", "Systems holes: floor beams", "Systems holes: aft bulkhead",
         "Floor beams with systems holes", "Bulkheads with grommet holes", "Check: primary structure (holed)"}
_log = {"deleted": [], "errors": []}
# 1. clear the previous systems geometry (meshes, graphs, implicits, final geometry)
for _b in list(notebook.list_blocks(_sec)):
    if _b["id"] in _keep: continue
    try:
        notebook.delete_variable(_b["id"]); _log["deleted"].append(_b["id"])
    except Exception as _e:
        _log["errors"].append(f"{_b['id']}: {str(_e)[:100]}")
# 1b. display budget: structure shown as two unions (nTop renders ~10 implicit bodies at once)
_FUS = ("Frames (display)", "Stringers (display)", "Floor beams with systems holes", "Bulkheads with grommet holes")
_WNG = ("Ribs R (display)", "Ribs L (display)", "Spars and center box (display)")
for _b in _FUS + _WNG + ("Systems holes: floor beams",):
    notebook.set_block_visibility(_b, False)
# 2. import graphs and box meshes
notebook.import_recipe(os.path.join(_I, "import_recipe.json"))
notebook.import_recipe(os.path.join(_I, "boxes_recipe.json"))
_names = []
with notebook.paused_updates():
    for _k, _e in _G.items():
        _im = notebook.add_block(resolve("implicit_from_thick_lattice<thick_lattice>"), _sec)["id"]
        _ins = [i["name"] for i in notebook.list_block_inputs(_im) if not i.get("isReturnValue")]
        conn(_e["name"] + " graph", "", _im, _ins[0])
        notebook.add_variable(_e["name"], _im)
        _names.append(_e["name"])
    for _nm, _parts in (("Fuselage structure (display)", _FUS), ("Wing structure (display)", _WNG)):
        _u2 = notebook.add_block(resolve("boolean_union<blend_enum,real_field,list<implicit>>"), _sec)["id"]
        for _b in _parts:
            notebook.append_to_list(_b, _u2, "Bodies")
        notebook.add_variable(_nm, _u2)
        notebook.set_block_comment(_nm, "Display union (keeps the viewport within nTop's implicit-body budget); the parts stay as their own variables.")
    # order: note, structure display, graphs (hidden), implicits, boxes, checks
    _prev = "Systems routing note"
    for _n in ["Fuselage structure (display)", "Wing structure (display)"] + [n + " graph" for n in _names] + _names + ["Systems equipment, PSUs and seat boxes", "Cabin interior (seats, bins, galleys, lavatories)"]:
        notebook.move_block(_n, targetBlockId=_prev); _prev = _n
    for _n in _names:
        notebook.set_block_visibility(_n + " graph", False)
        if _n.startswith("Clamps"):
            notebook.set_block_visibility(_n, False)
        notebook.set_block_comment(_n, "Native implicit: thick-lattice graph of the routed centrelines with the bundle radius at every node "
                                       "(systems/export_implicit.py -> ntop_implicit/*.ltcx).")
    # 3. final geometry
    _u = notebook.add_block(resolve("boolean_union<blend_enum,real_field,list<implicit>>"), _sec)["id"]
    for _b in ("Frames (display)", "Stringers (display)", "Floor beams with systems holes", "Bulkheads with grommet holes",
               "Ribs R (display)", "Ribs L (display)", "Spars and center box (display)"):
        notebook.append_to_list(_b, _u, "Bodies")
    for _n in _names:
        notebook.append_to_list(_n, _u, "Bodies")
    for _n in ("Systems equipment, PSUs and seat boxes", "Cabin interior (seats, bins, galleys, lavatories)"):
        _im = notebook.add_block(resolve("implicit_from_mesh<mesh>"), _sec)["id"]
        _ins = [i["name"] for i in notebook.list_block_inputs(_im) if not i.get("isReturnValue")]
        conn(_n, "", _im, _ins[0]); notebook.append_to_list(_im, _u, "Bodies")
    notebook.add_variable("Airliner final geometry", _u)
    notebook.set_block_comment("Airliner final geometry",
        "Notebook output: primary structure (with the systems holes) + every routed harness, duct and line and the clamps as native "
        "implicits, + systems equipment and cabin boxes, as one implicit body. The solid skin stays in '14 - Visualization'.")
_S = json.load(open(os.path.join(_D, "out", "systems_L37500_p787.json")))["summary"]
notebook.set_block_input("Systems routing note", "Input",
    f"{_S['routes_ok']} of {_S['routes_total']} routes in 13 systems, routed by systems/run.py (3D path-finder) on this airframe at L = 37,500 mm, "
    f"through the floor-beam systems holes and aft-bulkhead grommets in this section. Each system is a native implicit built from its "
    f"centrelines (thick-lattice graph, true bundle and tube radius at every node). Checks: systems/out/check_L37500_p787.json (Python) "
    f"and systems/out/ntop_check.json (against these nTop bodies).")
try:
    notebook.set_block_as_output("Airliner final geometry"); _log["output"] = "set"
except Exception as _e:
    _log["output"] = str(_e)[:200]
notebook.set_block_visibility("Airliner final geometry", False)
json.dump(_log, open(os.path.join(_D, "out", "ntop_implicit_build.json"), "w"), indent=1)
print(json.dumps({"deleted": len(_log["deleted"]), "errors": _log["errors"][:5], "output": _log["output"], "systems": len(_names)}))
