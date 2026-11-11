"""Load nTop-sampled fields (grids.json + .bin) and interpolate them trilinearly."""
import json, os, numpy as np
from pathlib import Path
from scipy.ndimage import map_coordinates
HERE = Path(os.environ.get("HARNESS_FIELDS_DIR", str(Path(__file__).parent / "fields")))

class Field:
    def __init__(self, name):
        m = json.load(open(HERE / "grids.json"))[name]
        self.m = m
        self.v = np.fromfile(HERE / f"{name}.bin", dtype=np.float32).reshape(m["nx"], m["ny"], m["nz"])
        self.o = np.array([m["x0"], m["y0"], m["z0"]], float); self.d = np.array([m["dx"], m["dy"], m["dz"]], float)
        self.hi = self.o + self.d * (np.array(self.v.shape) - 1)
    def axes(self):
        return [self.o[i] + self.d[i] * np.arange(self.v.shape[i]) for i in range(3)]
    def __call__(self, p, outside=1e4):
        p = np.atleast_2d(np.asarray(p, float))
        idx = ((p - self.o) / self.d).T
        out = map_coordinates(self.v, idx, order=1, mode="nearest")
        bad = np.any((p < self.o - 1e-6) | (p > self.hi + 1e-6), axis=1)
        return np.where(bad, outside, out)

def fuselage(p):
    """FUSELAGE is mirror-symmetric in y; sampled for y >= 0."""
    p = np.atleast_2d(np.asarray(p, float)).copy(); p[:, 1] = np.abs(p[:, 1])
    return _F(p)
_F = Field("fuselage")
