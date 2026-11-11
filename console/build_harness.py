# Build routed harnesses, systems equipment and aft-bulkhead penetrations from harness/routes.json.
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
ROUTES = json.load(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\harness\routes.json"))
RS = section("22 - Harness Routes")
EQ = section("23 - Systems Equipment")
P = section("16 - Airframe Parameters")
res = {"error": None, "routes": {}, "equipment": {}}

def text_var(name, value, sec):
    if not exists(name):
        b = notebook.add_block(resolve("core.var<text>"), sec)["id"]
        notebook.rename_variable(b, name)
    notebook.set_block_input(name, "Input", value)
    return name

def coord_list(textvar, sec):
    s = blk("split_text<text,text,bool>", sec, {"Text": ("@", textvar), "Delimiter": ",", "Split by Each": False})
    n = blk("scalar_from_text<text>", sec, {"Text": ("@", s)})
    return blk("multiply<real,real>", sec, {"Operand A": ("@", n), "Operand B": (1.0, "mm")})

def fixed_box(lo, hi, sec):
    p1 = blk("point<real,real,real>", sec, {"X": (lo[0], "mm"), "Y": (lo[1], "mm"), "Z": (lo[2], "mm")})
    p2 = blk("point<real,real,real>", sec, {"X": (hi[0], "mm"), "Y": (hi[1], "mm"), "Z": (hi[2], "mm")})
    return blk("create_bounding_box<point,point>", sec, {"Point 1": ("@", p1), "Point 2": ("@", p2)})

def box_body(name, center, size, sec, comment=""):
    c = blk("point<real,real,real>", sec, {"X": (center[0], "mm"), "Y": (center[1], "mm"), "Z": (center[2], "mm")})
    return blk("box<point,real,real,real>", sec, {"Center Point": ("@", c), "Length": (size[0], "mm"), "Width": (size[1], "mm"),
               "Height": (size[2], "mm")}, name=name, comment=comment)

try:
    with notebook.paused_updates():
        # ---------------- routes
        for r in ROUTES["routes"]:
            nm = r["name"]
            body = f"{nm} ({'tube' if nm.startswith('HYD') else 'harness'})"
            if exists(body):
                continue
            pts = r["points"]
            for i, ax in enumerate("XYZ"):
                text_var(f"{nm} route {ax} (mm)", ",".join("%.2f" % p[i] for p in pts), RS)
            if not exists(f"{nm} centerline"):
                xs, ys, zs = (coord_list(f"{nm} route {ax} (mm)", RS) for ax in "XYZ")
                pl = blk("point<real,real,real>", RS, {"X": ("@", xs), "Y": ("@", ys), "Z": ("@", zs)})
            cl = blk("polyline<list<point>>", RS, {"Points": ("@", pl) if not exists(f"{nm} centerline") else None}, name=f"{nm} centerline",
                     comment=f"{r['system']}. From harness/route_harness.py: {r['length_mm']/1000:.2f} m, "
                             f"min clearance to structure {r['min_clearance_to_structure_mm']} mm, bend radius >= {r['bend_radius_mm']} mm.")
            rad = param(f"{nm} radius", r["diameter_mm"] / 2, "mm", P)
            f = blk("subtract<real_field,real_field>", RS, {"Operand A": ("@", cl, "scalar field"), "Operand B": ("@", rad)})
            m = r["diameter_mm"] / 2 + 30
            lo = [min(p[i] for p in pts) - m for i in range(3)]; hi = [max(p[i] for p in pts) + m for i in range(3)]
            bb = fixed_box(lo, hi, RS)
            blk("set_bounding_box<real_field,bounding_box>", RS, {"Scalar Field": ("@", f), "Bounding Box": ("@", bb)}, name=body,
                comment=f"{r['system']}, {r['diameter_mm']:.0f} mm, colour {r['color']}")
            res["routes"][nm] = body
        # ---------------- equipment
        for nm, e in ROUTES["equipment"].items():
            lo, hi = e["lo"], e["hi"]
            c = [(lo[i] + hi[i]) / 2 for i in range(3)]; s = [hi[i] - lo[i] for i in range(3)]
            res["equipment"][nm] = box_body(nm, c, s, EQ, "Sourced placeholder envelope; connectors on its faces are the route ends.")
        for nm, e in ROUTES["wing_equipment_local"].items():
            loc = box_body(nm + " (local)", e["center"], [2 * h for h in e["half"]], EQ)
            rgt = blk("rotate<spatial3d,point,vector,real>", EQ, {"Object": ("@", loc), "Rotation Center": ("@", "Wing root LE"),
                      "Axis": [1.0, 0.0, 0.0], "Angle": ("@", "Wing dihedral")}, name=nm + " R")
            blk("mirror_body<implicit,plane>", EQ, {"Body": ("@", rgt), "Plane": ("@", "Symmetry plane")}, name=nm + " L")
            res["equipment"][nm] = [nm + " R", nm + " L"]
        # ---------------- aft pressure bulkhead penetrations
        if not exists("Aft bulkhead penetrations"):
            u = blk("boolean_union<blend_enum,real_field,list<implicit>>", EQ, {})
            xa = blk("subtract<real,real>", P, {"Operand A": ("@", "Aft bulkhead station"), "Operand B": (120.0, "mm")}, name="Penetration x fwd")
            xb = blk("add<real,real>", P, {"Operand A": ("@", "Aft bulkhead station"), "Operand B": (120.0, "mm")}, name="Penetration x aft")
            for wn, w in ROUTES["bulkhead_windows"].items():
                p1 = blk("point<real,real,real>", EQ, {"X": ("@", "Penetration x fwd"), "Y": (w["y"], "mm"), "Z": (w["z"], "mm")})
                p2 = blk("point<real,real,real>", EQ, {"X": ("@", "Penetration x aft"), "Y": (w["y"], "mm"), "Z": (w["z"], "mm")})
                cyl = blk("cylinder<point,point,real>", EQ, {"Point 1": ("@", p1), "Point 2": ("@", p2), "Radius": (w["r"], "mm")},
                          name=f"Penetration {wn}", comment="Grommeted hole: route radius + 9.5 mm clearance + 6 mm grommet.")
                notebook.append_to_list(cyl, u, "Bodies")
            notebook.add_variable("Aft bulkhead penetrations", u)
            plate = notebook.get_block_input_meta("BHD-AFT", "Scalar Field")["blockId"]
            notebook.add_variable("Aft bulkhead plate field", plate)
            nf = blk("max<real_field,real_field>", section("17 - Fuselage Structure"), {"Operand A": ("@", "Aft bulkhead plate field"),
                     "Operand B": ("@", "Aft bulkhead penetrations", "inverted")})
            notebook.connect_block_property(nf, "", "BHD-AFT", "Scalar Field")
except Exception:
    import traceback; res["error"] = traceback.format_exc()

if not res["error"]:
    for nm, body in res["routes"].items():
        ts = time.time()
        try: notebook.get_block_output_meta(body)
        except Exception: pass
        res["routes"][nm] = [body, state(body), round(time.time() - ts, 2)]
    for nm in list(res["equipment"]):
        ids = res["equipment"][nm] if isinstance(res["equipment"][nm], list) else [res["equipment"][nm]]
        res["equipment"][nm] = [(i, state(i)) for i in ids]
    res["BHD-AFT"] = state("BHD-AFT")
    res["Bulkheads (display)"] = state("Bulkheads (display)")
    # visibility: routes + equipment shown, construction hidden
    hide([b["id"] for b in _log])
    for r in ROUTES["routes"]:
        hide([f"{r['name']} route {ax} (mm)" for ax in "XYZ"] + [f"{r['name']} centerline", f"{r['name']} radius"])
    for nm, v in res["equipment"].items():
        for i, _ in v:
            if not i.endswith("(local)"):
                notebook.set_block_visibility(i, True)
    for nm, v in res["routes"].items():
        notebook.set_block_visibility(v[0], True)
    hide(["Aft bulkhead penetrations", "Aft bulkhead plate field", "Router keep-out (starter systems)"] +
         [f"Penetration {w}" for w in ROUTES["bulkhead_windows"]] + [n + " (local)" for n in ROUTES["wing_equipment_local"]])
    notebook.save_notebook()
flush_log(res)
print(json.dumps(res, default=str)[:3500])
