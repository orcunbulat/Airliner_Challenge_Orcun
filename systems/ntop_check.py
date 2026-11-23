# Run in nTop's console: check every route centreline against the real nTop bodies of this notebook.
#  - primary structure (frames, stringers, floor beams, bulkheads, ribs, spars, centre box): clearance >= 9.5 mm
#  - outer mould line (fuselage + wing): every sample inside the skin
import json, os, time, math
exec(compile(open(r"C:\Users\orcunbulat\.claude\skills\ntop-notebook-api\scripts\batch_probe.py", encoding="utf-8").read(), "batch_probe.py", "exec"))
_D = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems"
_sec = [s["id"] for s in notebook.list_sections() if s["name"].startswith("25 - Systems Routing")][0]
_out = {"bodies": {}}

def _exists(b):
    try:
        notebook.block_state(b); return True
    except Exception:
        return False

def _union(name, parts):
    if _exists(name):
        return name
    u = notebook.add_block([f for f in notebook.list_available_blocks("boolean_union<blend_enum,real_field,list<implicit>>")][-1], _sec)["id"]
    used = []
    for b in parts:
        if _exists(b):
            notebook.append_to_list(b, u, "Bodies"); used.append(b)
    v = notebook.add_variable(name, u)["id"]
    notebook.set_block_visibility(v, False)
    _out["bodies"][name] = used
    return v

_S = "Check: primary structure (holed)" if _exists("Check: primary structure (holed)") else _union("Check: primary structure", ["Frames (display)", "Stringers (display)", "Floor beams (display)", "Bulkheads (display)",
                                         "Ribs R (display)", "Ribs L (display)", "Spars and center box (display)"])
_O = _union("Check: outer mould line", ["FUSELAGE", "WING", "Fuselage", "Wing"])
_pts, _who, _rad = [], [], []
for _ln in open(os.path.join(_D, "out", "check_points_L37500_p787.csv")):
    _n, _x, _y, _z, _r = _ln.strip().split(",")
    _pts.append([float(_x), float(_y), float(_z)]); _who.append(_n); _rad.append(float(_r))
_t = time.time()
_vs = batch_probe(_S, _pts, timeout=900.0)
_vo = batch_probe(_O, _pts, timeout=900.0) if _out["bodies"].get("Check: outer mould line") else None
_out["probe_s"] = round(time.time() - _t, 1); _out["samples"] = len(_pts)
_per = {}
for i, n in enumerate(_who):
    g = _vs[i] - _rad[i]
    e = _per.setdefault(n, {"min_gap_mm": 1e9, "outside_skin": 0})
    if g < e["min_gap_mm"]:
        e["min_gap_mm"] = round(g, 1); e["at"] = [round(c) for c in _pts[i]]
    if _vo is not None and _vo[i] > 0:
        e["outside_skin"] += 1
_out["routes"] = _per
_out["min_gap_mm"] = min(v["min_gap_mm"] for v in _per.values())
_out["below_9_5"] = sorted([(k, v["min_gap_mm"]) for k, v in _per.items() if v["min_gap_mm"] < 9.5], key=lambda t: t[1])
_out["outside_skin_routes"] = [k for k, v in _per.items() if v["outside_skin"]]
json.dump(_out, open(os.path.join(_D, "out", "ntop_check.json"), "w"), indent=1)
print(json.dumps({k: _out[k] for k in ("bodies", "samples", "probe_s", "min_gap_mm", "below_9_5", "outside_skin_routes")})[:2000])
