# Sample the OML bodies for the animation renderer (float32 .bin + grids.json in anim/fields).
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
exec(compile(open(r"C:\Users\orcunbulat\.claude\skills\ntop-notebook-api\scripts\batch_probe.py", encoding="utf-8").read(), "batch_probe.py", "exec"))
import array, os
OUT = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\anim\fields"
os.makedirs(OUT, exist_ok=True)
def rng(a, b, s):
    return [a + i * s for i in range(int(round((b - a) / s)) + 1)]
GRIDS = {
    "fus_fairing": ("FUSELAGE WITH FAIRING", rng(-100, 37700, 60), rng(0, 2520, 60), rng(-2700, 2100, 60)),
    "wing": ("WING", rng(13000, 24620, 60), rng(0, 17400, 60), rng(-2300, 400, 60)),
    "ht": ("HORIZONTAL TAIL", rng(30800, 37920, 40), rng(0, 6400, 40), rng(300, 1700, 40)),
    "vt": ("VERTICAL TAIL", rng(29500, 37620, 40), rng(-400, 400, 40), rng(1200, 7720, 40)),
}
meta = {}
for name, (body, xs, ys, zs) in GRIDS.items():
    t0 = time.time()
    pts = [(x, y, z) for x in xs for y in ys for z in zs]
    vals = array.array("f")
    for i in range(0, len(pts), 150000):
        vals.extend(batch_probe(body, pts[i:i + 150000], timeout=600.0))
    with open(os.path.join(OUT, name + ".bin"), "wb") as f:
        vals.tofile(f)
    meta[name] = {"body": body, "x0": xs[0], "dx": xs[1] - xs[0], "nx": len(xs), "y0": ys[0], "dy": ys[1] - ys[0], "ny": len(ys),
                  "z0": zs[0], "dz": zs[1] - zs[0], "nz": len(zs), "s": round(time.time() - t0, 1)}
    batch_probe_remove(body)
    print(name, len(pts), meta[name]["s"], "s", flush=True)
json.dump(meta, open(os.path.join(OUT, "grids.json"), "w"), indent=1)
print("done")
