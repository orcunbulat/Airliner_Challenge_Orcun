exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\probe_points.py", encoding="utf-8").read(), "probe_points.py", "exec"))
import math
_t0 = time.time(); _err = None
try:
    with notebook.paused_updates():
        build_wing()
        display_union("RIBS-R", "Ribs R (display)")
        display_union("RIBS-L", "Ribs L (display)")
        _u = blk("boolean_union<blend_enum,real_field,list<implicit>>", section("19 - Airframe Display"), {})
        for _b in ("FS-R", "RS-R", "FS-L", "RS-L", "CWB-R", "CWB-L"):
            notebook.append_to_list(_b, _u, "Bodies")
        notebook.add_variable("Spars and center box (display)", _u)
except Exception:
    import traceback; _err = traceback.format_exc()
_res = {"wire_s": round(time.time() - _t0, 2), "error": _err}
if not _err:
    for _v in ["Wing box field", "Rib count per wing (real)", "Rib stations", "Ribs (local)", "RIBS-R", "RIBS-L", "FS-R", "RS-R",
               "FS-L", "CWB-R", "Ribs R (display)", "Ribs L (display)", "Spars and center box (display)"]:
        _ts = time.time()
        try: notebook.get_block_output_meta(_v)
        except Exception: pass
        _res[_v] = {"state": state(_v), "s": round(time.time() - _ts, 2)}
    _res["rib_count_real"] = notebook.get_block_input("Rib count per wing (real)", "Input")
    hide([b["id"] for b in _log if "(display)" not in b["id"]])
    # probe geometry, computed from the starter's own spar definitions
    C = notebook.get_block_input("Wing root LE", "Input")
    K1 = notebook.get_block_input("Front spar kink point", "Input"); d1 = notebook.get_block_input("Front spar direction", "Input")
    K2 = notebook.get_block_input("Rear spar kink point", "Input"); d2 = notebook.get_block_input("Rear spar direction", "Input")
    zr = notebook.get_block_input("Wing root Z", "Input"); phi = math.radians(notebook.get_block_input("Wing dihedral", "Input"))
    _res["inputs"] = {"C": C, "K1": K1, "d1": d1, "K2": K2, "d2": d2, "zr": zr, "phi_deg": math.degrees(phi)}
    def on(K, d, y): t = (y - K[1]) / d[1]; return K[0] + t * d[0]
    def place(x, y, z, side=1):
        dy, dz = y - C[1], z - C[2]
        yy = C[1] + dy * math.cos(phi) - dz * math.sin(phi); zz = C[2] + dy * math.sin(phi) + dz * math.cos(phi)
        return (x, side * yy, zz)
    y10 = 1975 + 9 * 600.0
    xf, xr = on(K1, d1, y10), on(K2, d2, y10)
    zm = zr + 40
    pr = {}
    pr["rib10_R"] = probe("Ribs R (display)", [place((xf + xr) / 2, y10, zm)])[0]
    pr["rib10_L"] = probe("Ribs L (display)", [place((xf + xr) / 2, y10, zm, -1)])[0]
    pr["between_ribs"] = probe("Ribs R (display)", [place((xf + xr) / 2, y10 + 300, zm)])[0]
    pr["front_spar_R"] = probe("Spars and center box (display)", [place(xf, y10 + 300, zm)])[0]
    pr["rear_spar_L"] = probe("Spars and center box (display)", [place(xr, y10 + 300, zm, -1)])[0]
    pr["mid_box_no_spar"] = probe("Spars and center box (display)", [place((xf + xr) / 2, y10 + 300, zm)])[0]
    pr["cwb_center"] = probe("Spars and center box (display)", [place((on(K1, d1, 1000) + on(K2, d2, 1000)) / 2, 1000, zm)])[0]
    _res["probes"] = pr
flush_log(_res)
print(json.dumps(_res, default=str)[:3000])
