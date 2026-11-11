# Phase A: live routing loop (exports -> awaited command -> Run Command -> route imports). Tubes not rewired yet.
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
HDIR = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\harness"
LIVE = HDIR + r"\live"
PY = r"C:\Users\orcunbulat\AppData\Local\Programs\Python\Python310\python.exe"
ROUTES = [r["name"] for r in json.load(open(HDIR + r"\routes.json"))["routes"]]
S = section("24 - Harness Live Routing")
UNIT = "BP Length Unit"
res = {"error": None}

def text_var(name, value, sec=S):
    if not exists(name):
        b = notebook.add_block(resolve("core.var<text>"), sec)["id"]
        notebook.rename_variable(b, name)
    notebook.set_block_input(name, "Input", value)
    return name

def text_list(name, items, sec=S):
    """core.list<text> from block ids, seeded at slot 0 then appended."""
    if exists(name): return name
    lst = notebook.add_block(resolve("core.list<text>"), sec)["id"]
    notebook.connect_block_property(items[0][0], items[0][1], lst, "0")
    holder = notebook.add_variable(name, lst)["id"]
    for src, prop in items[1:]:
        if prop:   # append_to_list takes a block, not a property: wrap the property in a passthrough concatenate
            raise ValueError("use block outputs only")
        notebook.append_to_list(src, holder, "Input")
    return holder

try:
    with notebook.paused_updates():
        # ---- field exports
        bodies = {"fuselage": "FUSELAGE", "wing_inner_local": "Wing skin inner field", "keepout": "Router keep-out (starter systems)"}
        for f, body in bodies.items():
            if exists(f"Live export {f}"): continue
            text_var(f"Live grid path {f}", LIVE + rf"\grid_{f}.csv")
            text_var(f"Live export path {f}", LIVE + rf"\export_{f}.csv")
            g = blk("import_points<file_path,unit_length_enum>", S, {"Path": ("@", f"Live grid path {f}"), "Units": ("@", UNIT)},
                    name=f"Live grid {f}", comment="Fixed sample grid (written once by ntop_route_adapter.py --setup).")
            ev = blk("evaluate_field<real_field,list<point>>", S, {"Scalar Field": ("@", body), "Points": ("@", g)})
            pm = blk("point_map<list<point>,list<real>>", S, {"Points": ("@", g), "Values": ("@", ev)})
            blk("export_point_map<file_path,real_point_map,unit_length_enum>", S, {"Path": ("@", f"Live export path {f}"),
                "Point Map": ("@", pm), "Units": ("@", UNIT)}, name=f"Live export {f}",
                comment=f"{body} sampled for the router; values are written in metres.")
        # ---- parameters -> text (17 values, same order as ntop_route_adapter.NAMES)
        P_SRC = [("Fuselage length", "", "mm"), ("Wing dihedral", "", "deg")]
        for v in ("Wing root LE", "Front spar kink point", "Front spar direction", "Rear spar kink point", "Rear spar direction"):
            P_SRC += [(v, ax, "mm") for ax in ("x", "y", "z")]
        items = []
        if not exists("Harness command parts"):
            text_var("Harness command prefix", f'"{PY}" "{HDIR}\\ntop_route_adapter.py" --live "{LIVE}" --params')
            items.append(("Harness command prefix", ""))
            for i, (src, prop, unit) in enumerate(P_SRC):
                t = blk("text_from_scalar<real,real,integer>", S, {"Value": ("@", src, prop) if prop else ("@", src),
                        "Reference": (1.0, unit), "Precision": 15}, name=f"Harness param {i:02d}")
                items.append((t, ""))
            text_list("Harness command parts", items)
        blk("concatenate<list<text>,text>", S, {"Text": ("@", "Harness command parts"), "Delimiter": " "}, name="Harness command (raw)")
        a1 = blk("await<any,any>", S, {"Wait For": ("@", "Live export fuselage"), "Return": ("@", "Harness command (raw)")})
        a2 = blk("await<any,any>", S, {"Wait For": ("@", "Live export wing_inner_local"), "Return": ("@", a1)})
        blk("await<any,any>", S, {"Wait For": ("@", "Live export keepout"), "Return": ("@", a2)}, name="Harness command",
            comment="Waits for all three field exports, so the router always reads this build's geometry.")
        text_var("Harness working directory", HDIR)
        blk("run_command<text,bool,bool,real,file_path>", S, {"Command": ("@", "Harness command"), "Log Output": False,
            "Log Error": True, "Timeout": (1800.0, "s"), "Working Directory": ("@", "Harness working directory")},
            name="Route harnesses (router)",
            comment="3D router (harness/router3d.py, extends the cooling router). Rejected runs delete the route files, so imports fail visibly.")
        # ---- per-route imports
        for r in ROUTES:
            if exists(f"{r} live points"): continue
            text_var(f"{r} live path", LIVE + rf"\routes\{r}.csv")
            aw = blk("await<any,any>", S, {"Wait For": ("@", "Route harnesses (router)"), "Return": ("@", f"{r} live path")})
            blk("import_points<file_path,unit_length_enum>", S, {"Path": ("@", aw), "Units": ("@", UNIT)}, name=f"{r} live points")
        hide([b["id"] for b in _log] + [f"Live grid {f}" for f in bodies] + [f"{r} live points" for r in ROUTES])
except Exception:
    import traceback; res["error"] = traceback.format_exc()
flush_log(res)
print(json.dumps(res)[:3000])
