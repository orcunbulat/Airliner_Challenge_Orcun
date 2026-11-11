# Independent check of every route against the real nTop structure bodies (not the router's Python mirror).
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
exec(compile(open(r"C:\Users\orcunbulat\.claude\skills\ntop-notebook-api\scripts\batch_probe.py", encoding="utf-8").read(), "batch_probe.py", "exec"))
import math
ROUTES = json.load(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\harness\routes.json"))
R = section("21 - Harness Routing")
if not exists("Check: primary structure"):
    u = blk("boolean_union<blend_enum,real_field,list<implicit>>", R, {})
    for b in ("Frames (display)", "Stringers (display)", "Floor beams (display)", "Bulkheads (display)",
              "Ribs R (display)", "Ribs L (display)", "Spars and center box (display)"):
        notebook.append_to_list(b, u, "Bodies")
    notebook.add_variable("Check: primary structure", u)
    notebook.set_block_visibility("Check: primary structure", False)

def dense(pts, step=20.0):
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        L = math.dist(a, b); n = max(1, int(L / step))
        out += [[a[i] + (b[i] - a[i]) * k / n for i in range(3)] for k in range(n)]
    return out + [pts[-1]]

res = {}
t0 = time.time()
for r in ROUTES["routes"]:
    q = dense(r["points"])
    ends = [r["points"][0], r["points"][-1]]
    v = batch_probe("Check: primary structure", q, timeout=300.0)
    rad = r["diameter_mm"] / 2
    gaps = [(vv - rad, p) for vv, p in zip(v, q) if min(math.dist(p, e) for e in ends) > 40]
    g, p = min(gaps)
    body = f"{r['name']} ({'tube' if r['name'].startswith('HYD') else 'harness'})"
    self_v = batch_probe(body, [r["points"][len(r["points"]) // 2]], route="text")[0]
    batch_probe_remove(body)
    res[r["name"]] = {"samples": len(q), "min_gap_to_structure_mm": round(g, 1), "at": [round(c) for c in p],
                      "router_estimate_mm": r["min_clearance_to_structure_mm"], "tube_field_on_centerline": round(self_v, 2),
                      "radius": rad}
batch_probe_remove("Check: primary structure")
res["_s"] = round(time.time() - t0, 1)
with open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\harness\verify_ntop.json", "w") as f:
    json.dump(res, f, indent=1)
print(json.dumps(res))
