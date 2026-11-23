# Run in nTop's console: give the nTop structure the systems penetrations the router designs with:
# floor-beam web holes (r 45 at z -675) and the aft pressure bulkhead grommet holes. Builds holed display bodies
# and a new check union from them.
import json, os
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
_D = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems"
H = json.load(open(os.path.join(_D, "ntop_import", "holes.json")))
S = [s["id"] for s in notebook.list_sections() if s["name"].startswith("25 - Systems Routing")][0]
out = {}
for _o in ("Implicit Body_81", "Point_129", "Point_130"):
    try: notebook.delete_block(_o)
    except Exception: pass

def pt(x, y, z):
    return blk("point<real,real,real>", S, {"X": (x, "mm"), "Y": (y, "mm"), "Z": (z, "mm")})

def cyl(a, b, r):
    return blk("cylinder<point,point,real>", S, {"Point 1": ("@", pt(*a)), "Point 2": ("@", pt(*b)), "Radius": (r, "mm")})

with notebook.paused_updates():
    if not exists("Systems holes: floor beams"):
        u = blk("boolean_union<blend_enum,real_field,list<implicit>>", S, {})
        for h in H["beam_holes"]:
            notebook.append_to_list(cyl((H["beam_x"][0], h["y"], h["z"]), (H["beam_x"][1], h["y"], h["z"]), h["r"]), u, "Bodies")
        notebook.add_variable("Systems holes: floor beams", u)
        notebook.set_block_comment("Systems holes: floor beams", "Lightening / systems holes in every floor-beam web, r 45 mm at z -675 mm, y = +-375, +-825, +-1275 mm. Same values as the router (systems/aircraft.py BEAM_HOLES).")
    if not exists("Systems holes: aft bulkhead"):
        u = blk("boolean_union<blend_enum,real_field,list<implicit>>", S, {})
        for h in H["bhd"]:
            notebook.append_to_list(cyl((h["x"] - 120, h["y"], h["z"]), (h["x"] + 120, h["y"], h["z"]), h["r"]), u, "Bodies")
        notebook.add_variable("Systems holes: aft bulkhead", u)
        notebook.set_block_comment("Systems holes: aft bulkhead", "Grommeted penetrations of the aft pressure bulkhead: wiring high, fluids low. Positions from systems/catalog.py.")
    for nm, src, holes in (("Floor beams with systems holes", "Floor beams (display)", "Systems holes: floor beams"),
                           ("Bulkheads with grommet holes", "Bulkheads (display)", "Systems holes: aft bulkhead")):
        if not exists(nm):
            sb = notebook.add_block(resolve("boolean_subtract<blend_enum,real_field,implicit,list<implicit>>"), S)["id"]
            out[nm + " inputs"] = notebook.list_block_inputs(sb)
            ins = [i["name"] for i in out[nm + " inputs"] if not i.get("isReturnValue")]
            conn(src, "", sb, [i for i in ins if "ody" in i and "odies" not in i][0])
            notebook.append_to_list(holes, sb, [i for i in ins if "odies" in i][0])
            notebook.add_variable(nm, sb)
    if not exists("Check: primary structure (holed)"):
        u = blk("boolean_union<blend_enum,real_field,list<implicit>>", S, {})
        for b in ("Frames (display)", "Stringers (display)", "Floor beams with systems holes", "Bulkheads with grommet holes",
                  "Ribs R (display)", "Ribs L (display)", "Spars and center box (display)"):
            notebook.append_to_list(b, u, "Bodies")
        notebook.add_variable("Check: primary structure (holed)", u)
for b in ("Systems holes: floor beams", "Systems holes: aft bulkhead", "Check: primary structure (holed)"):
    notebook.set_block_visibility(b, False)
for b in ("Floor beams (display)", "Bulkheads (display)"):
    notebook.set_block_visibility(b, False)
for b in ("Floor beams with systems holes", "Bulkheads with grommet holes"):
    notebook.set_block_visibility(b, True)
out["state"] = {b: notebook.block_state(b) for b in ("Systems holes: floor beams", "Systems holes: aft bulkhead", "Floor beams with systems holes",
                                                    "Bulkheads with grommet holes", "Check: primary structure (holed)")}
json.dump(out, open(os.path.join(_D, "out", "ntop_holes.json"), "w"), indent=1, default=str)
print(json.dumps(out["state"], default=str))
