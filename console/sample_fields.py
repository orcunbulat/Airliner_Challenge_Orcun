# Sample nTop fields on regular grids for the 3D harness router. Writes float32 .bin + grids.json.
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
exec(compile(open(r"C:\Users\orcunbulat\.claude\skills\ntop-notebook-api\scripts\batch_probe.py", encoding="utf-8").read(), "batch_probe.py", "exec"))
import array, os
OUT = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\harness\fields"
os.makedirs(OUT, exist_ok=True)

R = section("21 - Harness Routing")
if not exists("Router keep-out (starter systems)"):
    u = blk("boolean_union<blend_enum,real_field,list<implicit>>", R, {})
    for b in ("MAIN WHEEL WELL", "NOSE WHEEL WELL", "MAIN GEAR STOWED R", "MAIN GEAR STOWED L", "NOSE GEAR STOWED", "FUEL CENTER"):
        notebook.append_to_list(b, u, "Bodies")
    notebook.add_variable("Router keep-out (starter systems)", u)
    notebook.set_block_visibility("Router keep-out (starter systems)", False)

def rng(a, b, s):
    n = int(round((b - a) / s)) + 1
    return [a + i * s for i in range(n)]

GRIDS = {
    "fuselage": ("FUSELAGE", rng(-100, 37700, 75), rng(0, 2100, 75), rng(-2100, 2100, 75)),
    "wing_inner_local": ("Wing skin inner field", rng(13400, 21050, 75), rng(0, 10050, 75), rng(-2100, -600, 75)),
    "keepout": ("Router keep-out (starter systems)", rng(1500, 25000, 100), rng(-3600, 3600, 100), rng(-2700, 0, 100)),
}
meta = {}
for name, (body, xs, ys, zs) in GRIDS.items():
    t0 = time.time()
    pts = [(x, y, z) for x in xs for y in ys for z in zs]       # z fastest
    vals = array.array("f")
    for i in range(0, len(pts), 100000):
        vals.extend(batch_probe(body, pts[i:i + 100000], timeout=300.0))
    with open(os.path.join(OUT, name + ".bin"), "wb") as f:
        vals.tofile(f)
    meta[name] = {"body": body, "x0": xs[0], "dx": xs[1] - xs[0], "nx": len(xs), "y0": ys[0], "dy": ys[1] - ys[0], "ny": len(ys),
                  "z0": zs[0], "dz": zs[1] - zs[0], "nz": len(zs), "order": "x,y,z (z fastest)", "s": round(time.time() - t0, 1)}
    batch_probe_remove(body)
    print(name, len(pts), meta[name]["s"], "s")
with open(os.path.join(OUT, "grids.json"), "w") as f:
    json.dump(meta, f, indent=1)
print("sampled", list(meta))
