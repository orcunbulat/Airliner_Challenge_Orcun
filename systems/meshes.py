"""Render meshes for one routed state: skin (marching cubes on the nTop fields), structure, cabin, equipment.
Writes systems/out/meshes_<tag>.npz. Routes are tubed at render time (radius scale changes per shot)."""
from __future__ import annotations
import json, math, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(ROOT / "anim"))
from aircraft import Aircraft, Params, XS, _WING, WingFine
from skimage.measure import marching_cubes
import build_meshes as bm


class M:
    def __init__(self): self.v, self.f, self.n = [], [], 0
    def add(self, v, f):
        self.v.append(np.asarray(v, float)); self.f.append(np.asarray(f, np.int64) + self.n); self.n += len(v)
    def box(self, lo, hi):
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        v = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        f = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
        self.add(v, f)
    def obox(self, c, axes, h):
        """oriented box: center c, axes (3x3 rows), half sizes h."""
        v = np.array([c + sx * h[0] * axes[0] + sy * h[1] * axes[1] + sz * h[2] * axes[2]
                      for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
        f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
        if np.linalg.det(np.asarray(axes, float)) < 0:      # left-handed axes: keep the faces pointing outward
            f = f[:, ::-1]
        self.add(v, f)
    def out(self):
        return (np.vstack(self.v) if self.v else np.zeros((0, 3)), np.vstack(self.f) if self.f else np.zeros((0, 3), np.int64))


def seat(m, x, y0, y1, cls, z0=-600.0):
    """Seat block: legs frame, cushions, backrests, armrests per place."""
    n = 2 if cls == "J" else 3
    w = (y1 - y0) / n
    d = 520.0 if cls == "Y" else 620.0
    for k in range(n):
        ya, yb = y0 + k * w + 25, y0 + (k + 1) * w - 25
        m.box([x + 60, ya, z0 + 380], [x + 60 + d, yb, z0 + 470])                     # cushion
        back = np.array([1.0, 0, 0]); up = unit(np.array([0.22, 0, 1.0]))
        c = np.array([x + 40, (ya + yb) / 2, z0 + 470 + 330])
        m.obox(c, np.array([unit(np.cross(np.array([0, 1.0, 0]), up)) * -1, [0, 1.0, 0], up]), [45, (yb - ya) / 2, 330])
    for k in range(n + 1):
        ya = y0 + k * w
        m.box([x + 80, ya - 22, z0 + 470], [x + 80 + d - 40, ya + 22, z0 + 560])       # armrests
    for yy in (y0 + 60, y1 - 60):
        m.box([x + 120, yy - 20, z0], [x + 160, yy + 20, z0 + 380])                    # legs
        m.box([x + d - 60, yy - 20, z0], [x + d - 20, yy + 20, z0 + 380])
    m.box([x + 120, y0 + 40, z0 + 300], [x + d - 20, y1 - 40, z0 + 340])                # beam


def unit(v): v = np.asarray(v, float); return v / np.linalg.norm(v)


def build(tag):
    S = json.load(open(HERE / "out" / f"systems_{tag}.json"))
    P = S["summary"]["params"]
    ac = Aircraft(Params(L=P["L"], seat_pitch=P["seat_pitch"], biz_rows=P["biz_rows"]))
    L, dL = ac.L, ac.dL
    out = {}
    vf = ROOT / "anim" / "fields"
    xmap = (lambda x: np.where(x < XS, x, x - dL)) if dL else None
    fus = bm.Field(vf, "fus_fairing", xmap=xmap, xmax=37700 + dL)
    out["skin_fuselage"] = bm.mc(fus, True)
    if isinstance(_WING, WingFine):                # fine wing-aligned field: sharp trailing edge
        v, f, _, _ = marching_cubes(_WING.v, 0.0, spacing=tuple(_WING.d)); v = v + _WING.o
        vs = [ac.to_wing_global(v, 1), ac.to_wing_global(v, -1)]
        out["skin_wing"] = (np.vstack(vs), np.vstack([f, f[:, ::-1] + len(v)]))
    else:
        out["skin_wing"] = bm.mc(bm.Field(vf, "wing"), True)
    for t in ("ht", "vt"):
        v, f = bm.mc(bm.Field(vf, t), t == "ht"); v[:, 0] += dL; out[f"skin_{t}"] = (v, f)
    Wp = json.load(open(ROOT / "harness" / "live" / "routes" / "report.json"))["params"]; Wp["L"] = L
    out.update(bm.structure(ac.fus, L, Wp))
    out.update(bm.wing_struct(_WING, Wp))
    # cabin interior ---------------------------------------------------------
    seatsJ, seats, bins, mon, floor, svc, ckpt, equip, psu = M(), M(), M(), M(), M(), M(), M(), M(), M()
    for it in S["items"]:
        fam = it["family"]; lo, hi = np.array(it["lo"]), np.array(it["hi"])
        if fam.startswith("seat_"):
            seat(seatsJ if fam[-1] == "J" else seats, lo[0], lo[1], hi[1], fam[-1])
        elif fam == "overhead_bin":
            bins.box(lo, hi)
        elif fam in ("galley", "lavatory"):
            svc.box(lo, hi)
        elif fam in ("cockpit_seat", "cockpit_panel", "cockpit_bulkhead"):
            ckpt.box(lo, hi)
        elif fam == "cargo_hold":
            pass
        elif it["frame"] == "w":
            for s in (1, -1):
                m = M(); m.box(lo, hi); v, f = m.out()
                equip.add(ac.to_wing_global(v, s), f if s > 0 else f[:, ::-1])
        else:
            equip.box(lo, hi)
    # PSUs under the bins, SEBs under the seats, floor panels
    for row in ac.rows:
        for s in (-1, 1):
            psu.box([row["x"] + 150, s * 1000 - 130 if s > 0 else -1000 - 130, 740], [row["x"] + 600, s * 1000 + 130 if s > 0 else -1000 + 130, 790])
            yc = s * (960.0 if row["cls"] == "Y" else 1105.0)
            psu.box([row["x"] + 260, yc - 120, -590], [row["x"] + 480, yc + 120, -500])
    x0, x1 = ac.x_ckpt, ac.x_aft_svc[1] - 30
    for xa in np.arange(x0, x1, 1066.0):
        xb = min(xa + 1060.0, x1)
        ym = bm.ray_level(ac.fus, (xa + xb) / 2, np.array([0.0, -595.0]), np.array([[1.0, 0.0]]), -110.0)[0]
        floor.box([xa + 3, -ym, -610], [xb - 3, ym, -595])
    # lining/ceiling panels as thin translucent shells: crown ceiling + sidewall (render only)
    lining = M()
    th = np.linspace(-0.78, 0.78, 22)
    for xa in np.arange(ac.rows[0]["x"] - 300, ac.x_cabin_end, 533.0):
        g = np.zeros((2, len(th), 3))
        for k, xx in enumerate((xa + 4, xa + 529)):
            for j, t in enumerate(th):
                g[k, j] = [xx, 1570 * math.sin(t), 1570 * math.cos(t) - 0.0]
        lining.add(g.reshape(-1, 3), [[i, i + 1, i + len(th) + 1] for i in range(len(th) - 1)] + [[i, i + len(th) + 1, i + len(th)] for i in range(len(th) - 1)])
    out.update({"seats": seats.out(), "seats_J": seatsJ.out(), "bins": bins.out(), "service": svc.out(), "cockpit": ckpt.out(),
                "equipment": equip.out(), "psu_seb": psu.out(), "floor": floor.out(), "ceiling": lining.out()})
    np.savez_compressed(HERE / "out" / f"meshes_{tag}.npz", **{k + ".v": v for k, (v, f) in out.items()},
                        **{k + ".f": f for k, (v, f) in out.items()})
    print(tag, {k: len(v[1]) for k, v in out.items()})


if __name__ == "__main__":
    for t in sys.argv[1:]:
        build(t)
