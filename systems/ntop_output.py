# Run in nTop's console:
#  1. remove the superseded first-iteration sections 21-24 (old 10-route harness and its live Run Command loop)
#  2. re-import the system meshes (fixed cabin mesh)
#  3. build "Airliner final geometry" = structure (holed beams and bulkhead) + every system mesh as an implicit,
#     and make it the notebook output
import json, os
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
_D = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems"
out = {"deleted": [], "errors": []}
# ---- 1. old sections
for _s in list(notebook.list_sections()):
    if _s["name"][:3] in ("21 ", "22 ", "23 ", "24 "):
        for _b in reversed(notebook.list_blocks(_s["id"])):
            try:
                if str(_b.get("funcId", "")).startswith("core.var"):
                    notebook.delete_variable(_b["id"])
                else:
                    notebook.delete_block(_b["id"])
                out["deleted"].append(_b["id"])
            except Exception as _e:
                out["errors"].append(f"{_b['id']}: {str(_e)[:120]}")
        if not notebook.list_blocks(_s["id"]):
            notebook.delete_section(_s["id"])
out["sections_after"] = [s["name"] for s in notebook.list_sections()][-6:]
# ---- 2. meshes
exec(compile(open(os.path.join(_D, "ntop_reimport.py"), encoding="utf-8").read(), "ntop_reimport.py", "exec"))
# ---- 3. final geometry
S = [s["id"] for s in notebook.list_sections() if s["name"].startswith("25 - Systems Routing")][0]
names = [e["name"] for e in json.load(open(os.path.join(_D, "ntop_import", "import_recipe.json")))["body"]]
if not exists("Airliner final geometry"):
    with notebook.paused_updates():
        u = notebook.add_block(resolve("boolean_union<blend_enum,real_field,list<implicit>>"), S)["id"]
        for b in ("Frames (display)", "Stringers (display)", "Floor beams with systems holes", "Bulkheads with grommet holes",
                  "Ribs R (display)", "Ribs L (display)", "Spars and center box (display)"):
            notebook.append_to_list(b, u, "Bodies")
        for n in names:
            im = notebook.add_block(resolve("implicit_from_mesh<mesh>"), S)["id"]
            ins = [i["name"] for i in notebook.list_block_inputs(im) if not i.get("isReturnValue")]
            conn(n, "", im, ins[0])
            notebook.append_to_list(im, u, "Bodies")
        notebook.add_variable("Airliner final geometry", u)
        notebook.set_block_comment("Airliner final geometry",
            "Notebook output: primary structure (with the systems holes) + every routed harness, duct and line, clamps, systems equipment "
            "and cabin, as one implicit body. The outer skin is left out (a solid OML would fill the inside); it stays in '14 - Visualization'.")
try:
    notebook.set_block_as_output("Airliner final geometry")
    out["output"] = "set"
except Exception as _e:
    out["output"] = str(_e)[:200]
notebook.set_block_visibility("Airliner final geometry", False)
out["state"] = notebook.block_state("Airliner final geometry")
json.dump(out, open(os.path.join(_D, "out", "ntop_output.json"), "w"), indent=1, default=str)
print(json.dumps({k: out[k] for k in ("errors", "sections_after", "output", "state")}, default=str)[:2000], len(out["deleted"]))
