"""Build the point list for a fine, wing-aligned resample of the WING body (probed in nTop by ntop_sample_wing.py).
Local frame = aircraft.to_wing_local (dihedral removed), so the thin direction is a grid axis:
dx 20 mm (chord), dy 50 mm (span), dz 8 mm (thickness). Only points within 160 mm of the coarse surface are probed;
the rest are filled from the coarse field."""
import json, sys, numpy as np
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from aircraft import Aircraft, Params, _WING_COARSE as _WING
ac = Aircraft(Params())
c = _WING
I = np.argwhere(c.v < 40.0)
gp = c.o + I * c.d
lp = ac.to_wing_local(gp)
lo, hi = lp.min(0) - 120, lp.max(0) + 120
d = np.array([20.0, 50.0, 8.0])
n = np.ceil((hi - lo) / d).astype(int) + 1
print("local box", lo.round(), hi.round(), "n", n, n.prod())
X, Y, Z = [lo[k] + d[k] * np.arange(n[k]) for k in range(3)]
G = np.stack(np.meshgrid(X, Y, Z, indexing="ij"), -1).reshape(-1, 3)
P = ac.to_wing_global(G, 1)
coarse = c(P).astype(np.float32)
band = np.abs(coarse) < 160.0
print("band", band.sum())
out = HERE / "ntop_import" / "wing_fine"; out.mkdir(exist_ok=True)
P[band].astype(np.float32).tofile(out / "pts.bin")
np.save(out / "coarse.npy", coarse); np.save(out / "band.npy", band)
json.dump(dict(x0=float(lo[0]), y0=float(lo[1]), z0=float(lo[2]), dx=d[0], dy=d[1], dz=d[2], nx=int(n[0]), ny=int(n[1]), nz=int(n[2]),
               n_probe=int(band.sum())), open(out / "grid.json", "w"), indent=1)
