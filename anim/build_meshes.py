"""Meshes for the airframe + systems animation, all from the model's own data:
OML = marching cubes on nTop-sampled fields; structure = the notebook's rules on the nTop fuselage field;
routes = the router output the notebook imports. Writes meshes_<state>.npz (vertices/faces per group)."""
import json, math, sys
from pathlib import Path
import numpy as np
from scipy.ndimage import map_coordinates
from skimage.measure import marching_cubes

A = Path(__file__).parent
H = A.parent / "harness"


class Field:
    def __init__(self, d, name, xmap=None, xmax=None):
        m = json.load(open(Path(d) / "grids.json"))[name]
        self.v = np.fromfile(Path(d) / f"{name}.bin", np.float32).reshape(m["nx"], m["ny"], m["nz"])
        self.o = np.array([m["x0"], m["y0"], m["z0"]], float); self.d = np.array([m["dx"], m["dy"], m["dz"]], float)
        self.half = m["y0"] >= 0 and name != "vt"
        if xmap is not None:                      # remap x (fuselage stretch: barrel is constant)
            xs = np.arange(m["x0"], xmax + 1e-6, m["dx"]); ix = (xmap(xs) - m["x0"]) / m["dx"]
            I, J, K = np.meshgrid(ix, np.arange(m["ny"]), np.arange(m["nz"]), indexing="ij")
            self.v = map_coordinates(self.v, [I, J, K], order=1, mode="nearest").astype(np.float32)
    def __call__(self, p):
        p = np.atleast_2d(np.asarray(p, float)).copy()
        if self.half: p[:, 1] = np.abs(p[:, 1])
        idx = ((p - self.o) / self.d).T
        out = map_coordinates(self.v, idx, order=1, mode="nearest")
        hi = self.o + self.d * (np.array(self.v.shape) - 1)
        bad = np.any((p < self.o - 1e-6) | (p > hi + 1e-6), axis=1)
        return np.where(bad, 1e4, out)


def mc(f, mirror):
    v, fc, _, _ = marching_cubes(f.v, 0.0, spacing=tuple(f.d))
    v = v + f.o
    if mirror:
        v2 = v.copy(); v2[:, 1] *= -1
        fc = np.vstack([fc, fc[:, ::-1] + len(v)]); v = np.vstack([v, v2])
    return v, fc


class Mesh:
    def __init__(self): self.v, self.f, self.n = [], [], 0
    def add(self, v, f):
        self.v.append(np.asarray(v, float)); self.f.append(np.asarray(f, np.int64) + self.n); self.n += len(v)
    def quads(self, grid, closed_u=False, closed_v=False):
        """grid: (nu, nv, 3) -> two triangles per cell."""
        nu, nv, _ = grid.shape
        idx = np.arange(nu * nv).reshape(nu, nv)
        us = range(nu if closed_u else nu - 1); vs = range(nv if closed_v else nv - 1)
        f = []
        for i in us:
            for j in vs:
                a, b, c, d = idx[i, j], idx[(i + 1) % nu, j], idx[(i + 1) % nu, (j + 1) % nv], idx[i, (j + 1) % nv]
                f += [[a, b, c], [a, c, d]]
        self.add(grid.reshape(-1, 3), f)
    def out(self):
        return (np.vstack(self.v) if self.v else np.zeros((0, 3)), np.vstack(self.f) if self.f else np.zeros((0, 3), np.int64))


def ray_level(F, x, origin, dirs, level, rmax=2600.0, it=36):
    """Distance along each (y,z) direction from origin to where F == level (inside -> outside)."""
    lo = np.zeros(len(dirs)); hi = np.full(len(dirs), rmax)
    for _ in range(it):
        mid = (lo + hi) / 2
        p = np.c_[np.full(len(dirs), x), origin[0] + mid * dirs[:, 0], origin[1] + mid * dirs[:, 1]]
        inside = F(p) < level
        lo = np.where(inside, mid, lo); hi = np.where(inside, hi, mid)
    return (lo + hi) / 2


def section_center(F, x):
    zs = np.arange(-2600, 2600, 10.0)
    inside = F(np.c_[np.full(len(zs), x), np.zeros(len(zs)), zs]) < 0
    return np.array([0.0, (zs[inside].min() + zs[inside].max()) / 2]) if inside.any() else None


def structure(F, L, P):
    th = np.linspace(0, 2 * np.pi, 160, endpoint=False); dirs = np.c_[np.sin(th), np.cos(th)]
    frames, strs, beams, bhd = Mesh(), Mesh(), Mesh(), Mesh()
    FR = 1000.0 + 533.0 * np.arange(int((L - 500 - 1000) // 533) + 1)
    for x in FR:
        c = section_center(F, x)
        if c is None: continue
        r0 = ray_level(F, x, c, dirs, 0.0); r1 = ray_level(F, x, c, dirs, -100.0)
        g = np.zeros((4, len(th), 3))
        for k, (dx, r) in enumerate([(-12.5, r0), (-12.5, r1), (12.5, r1), (12.5, r0)]):
            g[k] = np.c_[np.full(len(th), x + dx), c[0] + r * dirs[:, 0], c[1] + r * dirs[:, 1]]
        frames.quads(g, closed_u=True, closed_v=True)
    sx = np.arange(2500.0, L - 4500.0 + 1, 150.0)
    for k in range(40):
        a = math.radians(4.5 + 9 * k); u = np.array([-math.sin(a), math.cos(a)]); t = np.array([math.cos(a), math.sin(a)])
        rm = np.array([ray_level(F, x, np.zeros(2), u[None], -15.0)[0] for x in sx])
        g = np.zeros((len(sx), 4, 3))
        for j, (dr, dt) in enumerate([(-15, -12.5), (15, -12.5), (15, 12.5), (-15, 12.5)]):
            yz = (rm + dr)[:, None] * u + dt * t
            g[:, j] = np.c_[sx, yz]
        strs.quads(g, closed_v=True)
    B0 = 1000.0 + 533.0 * 4
    for x in B0 + 533.0 * np.arange(int((L - 6700 - B0) // 533) + 1):
        ym = ray_level(F, x, np.array([0.0, -675.0]), np.array([[1.0, 0.0]]), -100.0)[0]
        box(beams, [x - 20, -ym, -750], [x + 20, ym, -600])
    for x in (1800.0, L - 6500.0):
        c = section_center(F, x); r0 = ray_level(F, x, c, dirs, 0.0)
        ring = np.c_[c[0] + r0 * dirs[:, 0], c[1] + r0 * dirs[:, 1]]
        for dx in (-15, 15):
            v = np.vstack([[x + dx, *c], np.c_[np.full(len(th), x + dx), ring]])
            bhd.add(v, [[0, 1 + i, 1 + (i + 1) % len(th)] for i in range(len(th))])
        g = np.stack([np.c_[np.full(len(th), x - 15), ring], np.c_[np.full(len(th), x + 15), ring]])
        bhd.quads(g, closed_v=True)
    return {"frames": frames.out(), "stringers": strs.out(), "floor_beams": beams.out(), "bulkheads": bhd.out()}


def box(mesh, lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    v = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    f = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    mesh.add(v, f)


def wing_struct(Wg, P):
    """Spars, ribs and center box in the undihedraled wing frame, mapped to global (both sides)."""
    C = np.array(P["C"]); phi = math.radians(P["dihedral_deg"])
    K1, D1, K2, D2 = (np.array(P[k], float) for k in ("K1", "D1", "K2", "D2"))
    def to_g(q, s):
        q = np.atleast_2d(q); dy, dz = q[:, 1] - C[1], q[:, 2] - C[2]
        return np.c_[q[:, 0], s * (C[1] + dy * math.cos(phi) - dz * math.sin(phi)), C[2] + dy * math.sin(phi) + dz * math.cos(phi)]
    W = lambda q: Wg(to_g(q, 1)) + 5.0                        # inner skin, 5 mm
    def zspan(x, y):
        zs = np.arange(-2200.0, 300.0, 5.0)
        ins = W(np.c_[np.full(len(zs), x), np.full(len(zs), y), zs]) < 0
        return (zs[ins].min(), zs[ins].max()) if ins.any() else None
    xs_at = lambda K, D, y: K[0] + (y - K[1]) / D[1] * D[0]
    semi = P.get("semi", 17000.0); R = 1975.0
    meshes = {"spars": Mesh(), "ribs": Mesh(), "center_box": Mesh()}
    for (K, D) in ((K1, D1), (K2, D2)):
        ys = np.arange(R, semi - 200 + 1, 250.0); rows = []
        for y in ys:
            x = xs_at(K, D, y); zz = zspan(x, y)
            if zz: rows.append((x, y, zz))
        n = np.array([D[1], -D[0], 0.0]) / np.linalg.norm(D)
        g = np.zeros((len(rows), 4, 3))
        for i, (x, y, (zl, zh)) in enumerate(rows):
            base = np.array([x, y, 0.0])
            g[i] = [base + [0, 0, zl] - 10 * n, base + [0, 0, zh] - 10 * n, base + [0, 0, zh] + 10 * n, base + [0, 0, zl] + 10 * n]
        for s in (1, -1):
            gg = to_g(g.reshape(-1, 3), s).reshape(g.shape)
            meshes["spars"].quads(gg if s == 1 else gg[:, ::-1], closed_v=True)
    def rib_outline(y):
        xf, xr = xs_at(K1, D1, y) + 10, xs_at(K2, D2, y) - 10
        top, bot = [], []
        for x in np.linspace(xf, xr, 24):
            zz = zspan(x, y)
            if zz: bot.append([x, zz[0]]); top.append([x, zz[1]])
        return np.array(top), np.array(bot)
    for y in R + 600.0 * np.arange(int((semi - 200 - R) // 600) + 1):
        top, bot = rib_outline(y)
        if len(top) < 3: continue
        for s in (1, -1):
            for dy in (-7.5, 7.5):
                g = np.stack([np.c_[top[:, 0], np.full(len(top), y + dy), top[:, 1]],
                              np.c_[bot[:, 0], np.full(len(bot), y + dy), bot[:, 1]]])
                meshes["ribs"].quads(to_g(g.reshape(-1, 3), s).reshape(g.shape))
    for s in (1, -1):
        outs = [rib_outline(y) for y in (0.0, R)]
        rings = [np.vstack([np.c_[t[:, 0], np.full(len(t), y), t[:, 1]], np.c_[b[::-1, 0], np.full(len(b), y), b[::-1, 1]]])
                 for (t, b), y in zip(outs, (0.0, R))]
        n = min(len(rings[0]), len(rings[1])); g = np.stack([rings[0][:n], rings[1][:n]])
        meshes["center_box"].quads(to_g(g.reshape(-1, 3), s).reshape(g.shape), closed_v=True)
    return {k: m.out() for k, m in meshes.items()}


def routes(path):
    R = json.load(open(path))
    return [{"name": r["name"], "color": r["color"], "r": r["diameter_mm"] / 2, "pts": np.array(r["points"])} for r in R["routes"]], R


def equipment(R, P, L, side_boxes=True):
    out = {}
    for k, e in R["equipment"].items():
        lo, hi = np.array(e["lo"]), np.array(e["hi"])
        if "tail" in k: lo[0] += L - 37500; hi[0] += L - 37500
        m = Mesh(); box(m, lo, hi); out[k] = m.out()
    C = np.array(P["C"]); phi = math.radians(P["dihedral_deg"])
    for k, e in R["wing_equipment_local"].items():
        c, h = np.array(e["center"]), np.array(e["half"])
        for s in (1, -1):
            m = Mesh(); box(m, c - h, c + h); v, f = m.out()
            dy, dz = v[:, 1] - C[1], v[:, 2] - C[2]
            v = np.c_[v[:, 0], s * (C[1] + dy * math.cos(phi) - dz * math.sin(phi)), C[2] + dy * math.sin(phi) + dz * math.cos(phi)]
            out[f"{k} {'R' if s > 0 else 'L'}"] = (v, f)
    return out


def build(state):
    L = 37500.0 if state == "L37500" else 39500.0
    P = json.load(open(H / "live" / "routes" / "report.json"))["params"]; P["L"] = L
    fdir = H / "live" / "fields" if state == "L37500" else A / "fields_L39500"
    F = Field(fdir, "fuselage")
    vf = A / "fields"
    out = {}
    shift = L - 37500.0
    fus = Field(vf, "fus_fairing", xmap=(lambda x: np.where(x < 21000, x, x - shift)) if shift else None, xmax=37700 + shift)
    out["skin_fuselage"] = mc(fus, True)
    out["skin_wing"] = mc(Field(vf, "wing"), True)
    for t in ("ht", "vt"):
        v, f = mc(Field(vf, t), t == "ht"); v[:, 0] += shift; out[f"skin_{t}"] = (v, f)
    out.update(structure(F, L, P))
    out.update(wing_struct(Field(vf, "wing"), P))
    rpath = H / "routes.json" if state == "L37500" else A / "routes_L39500.json"
    rts, R = routes(rpath)
    for k, (v, f) in equipment(R, P, L).items(): out["equip:" + k] = (v, f)
    np.savez_compressed(A / f"meshes_{state}.npz", **{k + ".v": v for k, (v, f) in out.items()},
                        **{k + ".f": f for k, (v, f) in out.items()})
    json.dump([{**r, "pts": r["pts"].tolist()} for r in rts], open(A / f"routes_{state}.json", "w"))
    print(state, {k: len(v[1]) for k, v in out.items()})


if __name__ == "__main__":
    for s in sys.argv[1:] or ["L37500", "L39500"]:
        build(s)
