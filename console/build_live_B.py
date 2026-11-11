# Phase B: tubes follow the live route imports; tube boxes follow their centerlines; tail actuator follows L.
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
HDIR = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\harness"
ROUTES = [r["name"] for r in json.load(open(HDIR + r"\routes.json"))["routes"]]
RS = section("22 - Harness Routes"); P = section("16 - Airframe Parameters")
res = {"error": None, "deleted": []}
try:
    with notebook.paused_updates():
        param("Harness box margin", 60.0, "mm", P, "Tube bounding boxes = centerline box + this margin.")
        for r in ROUTES:
            cl = f"{r} centerline"; body = f"{r} ({'tube' if r.startswith('HYD') else 'harness'})"
            old_pts = notebook.get_block_input_meta(cl, "Points")["blockId"]
            if old_pts != f"{r} live points":
                notebook.connect_block_property(f"{r} live points", "", cl, "Points")
                notebook.delete_block(old_pts); res["deleted"].append(old_pts)
                for ax in "XYZ":
                    notebook.delete_variable(f"{r} route {ax} (mm)"); res["deleted"].append(f"{r} route {ax} (mm)")
            old_bb = notebook.get_block_input_meta(body, "Bounding Box")["blockId"]
            if not old_bb.startswith(f"{r} box"):
                lo = [blk("subtract<real,real>", RS, {"Operand A": ("@", cl, f"bounding box.min point.{a}"), "Operand B": ("@", "Harness box margin")}) for a in "xyz"]
                hi = [blk("add<real,real>", RS, {"Operand A": ("@", cl, f"bounding box.max point.{a}"), "Operand B": ("@", "Harness box margin")}) for a in "xyz"]
                p1 = blk("point<real,real,real>", RS, {"X": ("@", lo[0]), "Y": ("@", lo[1]), "Z": ("@", lo[2])})
                p2 = blk("point<real,real,real>", RS, {"X": ("@", hi[0]), "Y": ("@", hi[1]), "Z": ("@", hi[2])})
                bb = blk("create_bounding_box<point,point>", RS, {"Point 1": ("@", p1), "Point 2": ("@", p2)}, name=f"{r} box")
                notebook.connect_block_property(bb, "", body, "Bounding Box")
                notebook.delete_block(old_bb); res["deleted"].append(old_bb)
        tail = "Elevator-THS actuator (tail)"
        old_c = notebook.get_block_input_meta(tail, "Center Point")["blockId"]
        if not old_c.startswith("Tail actuator center"):
            x = blk("subtract<real,real>", P, {"Operand A": ("@", "Fuselage length"), "Operand B": (3300.0, "mm")})
            c = blk("point<real,real,real>", P, {"X": ("@", x), "Y": (0.0, "mm"), "Z": (750.0, "mm")}, name="Tail actuator center",
                    comment="Follows the fuselage length (the router uses L - 3,700 .. L - 2,900).")
            notebook.connect_block_property(c, "", tail, "Center Point")
            notebook.delete_block(old_c); res["deleted"].append(old_c)
        hide([b["id"] for b in _log])
except Exception:
    import traceback; res["error"] = traceback.format_exc()
if not res["error"]:
    res["states"] = {}
    for r in ROUTES:
        body = f"{r} ({'tube' if r.startswith('HYD') else 'harness'})"
        t = time.time()
        try: notebook.get_block_output_meta(body)
        except Exception: pass
        res["states"][r] = [state(body), round(time.time() - t, 1)]
    res["tail"] = state("Elevator-THS actuator (tail)")
    notebook.save_notebook()
flush_log(res)
print(json.dumps(res)[:3000])
