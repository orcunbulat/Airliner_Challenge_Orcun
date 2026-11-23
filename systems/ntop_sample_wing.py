# Run in nTop's console: probe the WING body at the fine wing-aligned points from prep_wing_fine.py
exec(compile(open(r"C:\Users\orcunbulat\.claude\skills\ntop-notebook-api\scripts\batch_probe.py", encoding="utf-8").read(), "batch_probe.py", "exec"))
import array, os, time
_W = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems\ntop_import\wing_fine"
_a = array.array("f"); _a.frombytes(open(os.path.join(_W, "pts.bin"), "rb").read())
_pts = [(_a[i], _a[i + 1], _a[i + 2]) for i in range(0, len(_a), 3)]
_t0 = time.time(); _vals = array.array("f")
for _i in range(0, len(_pts), 150000):
    _vals.extend(batch_probe("WING", _pts[_i:_i + 150000], timeout=900.0))
batch_probe_remove("WING")
open(os.path.join(_W, "vals.bin"), "wb").write(_vals.tobytes())
print("wing_fine", len(_vals), round(time.time() - _t0, 1), "s")
