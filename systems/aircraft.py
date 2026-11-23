"""Parametric aircraft for the systems router: airframe distance fields + cabin, service zones and equipment.

The outer mould line, keep-outs and wing come from fields sampled out of the nTop notebook
("Airliner - Airframe.ntop", built from the challenge starter). The structure follows the explorer rules
(frames every 533 mm from the nose, 40 stringers, floor beams, two pressure bulkheads, spars, ribs).
Cabin, doors, windows, galleys, lavatories and all systems equipment are generated here from the same
inputs, so a change of fuselage length or seat pitch regenerates everything.

Inputs: L (fuselage length), seat_pitch (economy), biz_rows, biz_pitch.
Axes: x aft from the nose tip, y right, z up, mm. A stretch is a constant-section plug at XS (aft of the wing),
which is how the notebook grows the fuselage (wing fixed 13.5 m from the nose).
"""
from __future__ import annotations
import json, math, hashlib
from dataclasses import dataclass, asdict, field
from pathlib import Path
import numpy as np
from scipy.ndimage import map_coordinates

ROOT = Path(__file__).resolve().parents[1]
XS = 21000.0
L0 = 37500.0
WING = json.load(open(ROOT / "harness" / "live" / "routes" / "report.json"))["params"]


class Sampled:
    """Trilinear lookup of an nTop-sampled field (grids.json + .bin); y-mirrored when sampled for y >= 0."""
    def __init__(self, folder, name):
        m = json.load(open(Path(folder) / "grids.json"))[name]
        self.v = np.fromfile(Path(folder) / f"{name}.bin", np.float32).reshape(m["nx"], m["ny"], m["nz"])
        self.o = np.array([m["x0"], m["y0"], m["z0"]], float)
        self.d = np.array([m["dx"], m["dy"], m["dz"]], float)
        self.hi = self.o + self.d * (np.array(self.v.shape) - 1)
        self.half = m["y0"] >= 0

    def __call__(self, p, outside=1e4):
        p = np.atleast_2d(np.asarray(p, float))
        if self.half:
            p = p.copy(); p[:, 1] = np.abs(p[:, 1])
        out = map_coordinates(self.v, ((p - self.o) / self.d).T, order=1, mode="nearest")
        bad = np.any((p < self.o - 1e-6) | (p > self.hi + 1e-6), axis=1)
        return np.where(bad, outside, out)


_FUS = Sampled(ROOT / "harness" / "fields", "fuselage")
_KO = Sampled(ROOT / "harness" / "fields", "keepout")
_WING_COARSE = Sampled(ROOT / "anim" / "fields", "wing")   # outer wing OML, global 60 mm grid (dihedral included)


class WingFine:
    """The WING body resampled in nTop on a wing-aligned grid (dihedral removed, 20 x 50 x 8 mm, thickness on its own
    axis), so the thin trailing edge is resolved instead of stepping between 60 mm global layers. Outside the probed
    band (|f| >= 160 mm) and outside the grid it falls back to the coarse field."""
    def __init__(self, folder, coarse):
        g = json.load(open(Path(folder) / "grid.json"))
        v = np.load(Path(folder) / "coarse.npy")
        band = np.load(Path(folder) / "band.npy")
        v[band] = np.fromfile(Path(folder) / "vals.bin", np.float32)
        self.v = v.reshape(g["nx"], g["ny"], g["nz"])
        self.o = np.array([g["x0"], g["y0"], g["z0"]]); self.d = np.array([g["dx"], g["dy"], g["dz"]])
        self.hi = self.o + self.d * (np.array(self.v.shape) - 1)
        self.coarse = coarse
        self.C = np.array(WING["C"], float); self.DIH = math.radians(WING["dihedral_deg"])

    def local(self, p):
        p = np.atleast_2d(np.asarray(p, float)).copy(); p[:, 1] = np.abs(p[:, 1])
        dy, dz = p[:, 1] - self.C[1], p[:, 2] - self.C[2]
        c, s = math.cos(self.DIH), math.sin(self.DIH)
        q = p.copy(); q[:, 1] = self.C[1] + dy * c + dz * s; q[:, 2] = self.C[2] - dy * s + dz * c
        return q

    def __call__(self, p, outside=1e4):
        p = np.atleast_2d(np.asarray(p, float))
        q = self.local(p)
        out = map_coordinates(self.v, ((q - self.o) / self.d).T, order=1, mode="nearest")
        bad = np.any((q < self.o - 1e-6) | (q > self.hi + 1e-6), axis=1)
        if bad.any():
            out = np.where(bad, self.coarse(p, outside), out)
        return out


_WF = ROOT / "systems" / "ntop_import" / "wing_fine"
_WING = WingFine(_WF, _WING_COARSE) if (_WF / "vals.bin").exists() else _WING_COARSE


def box_sdf(p, lo, hi):
    c = (np.asarray(lo) + hi) / 2; h = (np.asarray(hi) - lo) / 2
    d = np.abs(p - c) - h
    return np.linalg.norm(np.maximum(d, 0), axis=1) + np.minimum(d.max(axis=1), 0)


class BoxSet:
    """Union of axis-aligned boxes (optionally in the wing frame), distance capped at CAP for speed."""
    CAP = 400.0

    def __init__(self):
        self.items = []                 # (id, lo, hi, frame)  frame: 'g' global, 'w' wing-local (both sides)

    def add(self, bid, lo, hi, frame="g"):
        self.items.append((bid, np.asarray(lo, float), np.asarray(hi, float), frame))

    def __call__(self, p, ac, exclude=()):
        p = np.atleast_2d(p)
        d = np.full(len(p), self.CAP)
        q = None
        for bid, lo, hi, fr in self.items:
            if bid in exclude:
                continue
            pp = p
            if fr == "w":
                if q is None: q = ac.to_wing_local(p)
                pp = q
            m = np.all((pp > lo - self.CAP) & (pp < hi + self.CAP), axis=1)
            if m.any():
                d[m] = np.minimum(d[m], box_sdf(pp[m], lo, hi))
        return d


@dataclass
class Params:
    L: float = 37500.0
    seat_pitch: float = 787.0          # economy, 31 in
    biz_rows: int = 3
    biz_pitch: float = 914.0           # 36 in
    frame_pitch: float = 533.0

    def key(self):
        return hashlib.sha1(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()[:10]


class Aircraft:
    FLOOR = -600.0
    DADO = -100.0
    CROWN_Z = 1350.0
    CROWN_DEPTH = 400.0
    SIDE_DEPTH = 340.0
    DADO_DEPTH = 350.0
    BEAM_HOLES = (-1275.0, -825.0, -375.0, 375.0, 825.0, 1275.0)

    def __init__(self, P: Params = Params()):
        self.P = P
        self.L = P.L
        self.dL = P.L - L0
        self.BHD = (1800.0, self.L - 6500.0)
        self.FRAME_X = 1000.0 + P.frame_pitch * np.arange(int((self.L - 500.0 - 1000.0) // P.frame_pitch) + 1)
        b0 = 1000.0 + P.frame_pitch * 4
        self.BEAM_X = b0 + P.frame_pitch * np.arange(int((self.L - 6700.0 - b0) // P.frame_pitch) + 1)
        self.STR_ANG = np.radians(4.5 + 9.0 * np.arange(40))
        self.STR_X = (2500.0, self.L - 4500.0)
        self.C = np.array(WING["C"], float); self.DIH = math.radians(WING["dihedral_deg"])
        self.K1, self.D1 = np.array(WING["K1"], float), np.array(WING["D1"], float)
        self.K2, self.D2 = np.array(WING["K2"], float), np.array(WING["D2"], float)
        self.N1 = np.array([self.D1[1], -self.D1[0], 0.0]) / np.linalg.norm(self.D1)
        self.N2 = np.array([-self.D2[1], self.D2[0], 0.0]) / np.linalg.norm(self.D2)
        self.R = 1975.0
        self.bhd_windows = []                 # (y, z, r, x) grommeted holes in the aft pressure bulkhead
        self.layout()

    # ------------------------------------------------------------------ fields
    def xmap(self, x):
        return np.where(x < XS, x, np.maximum(x - self.dL, XS)) if self.dL > 0 else np.where(x < XS, x, x - self.dL)

    def fus(self, p):
        p = np.atleast_2d(np.asarray(p, float)).copy(); p[:, 0] = self.xmap(p[:, 0])
        return _FUS(p)

    def keepout(self, p):
        p = np.atleast_2d(np.asarray(p, float)).copy(); p[:, 0] = self.xmap(p[:, 0])
        return _KO(p)

    def wing_in(self, p):
        """< 0 inside the wing inner skin (5 mm skin)."""
        return _WING(p) + 5.0

    def to_wing_local(self, p):
        p = np.atleast_2d(p).astype(float).copy(); p[:, 1] = np.abs(p[:, 1])
        dy, dz = p[:, 1] - self.C[1], p[:, 2] - self.C[2]
        c, s = math.cos(self.DIH), math.sin(self.DIH)
        q = p.copy(); q[:, 1] = self.C[1] + dy * c + dz * s; q[:, 2] = self.C[2] - dy * s + dz * c
        return q

    def to_wing_global(self, q, side=1):
        q = np.atleast_2d(q).astype(float)
        dy, dz = q[:, 1] - self.C[1], q[:, 2] - self.C[2]
        c, s = math.cos(self.DIH), math.sin(self.DIH)
        p = q.copy(); p[:, 1] = side * (self.C[1] + dy * c - dz * s); p[:, 2] = self.C[2] + dy * s + dz * c
        return p

    def wle(self, p, q=None):
        """< 0 in the leading-edge bay (inside the wing, ahead of the front spar web)."""
        q = self.to_wing_local(p) if q is None else q
        return np.maximum(self.wing_in(p), q @ self.N1 - self.K1 @ self.N1 + 12.0)

    def wte(self, p, q=None):
        """< 0 in the trailing-edge bay (inside the wing, aft of the rear spar web)."""
        q = self.to_wing_local(p) if q is None else q
        return np.maximum(self.wing_in(p), q @ self.N2 - self.K2 @ self.N2 + 12.0)

    def xs_spar(self, which, y):
        K, D = (self.K1, self.D1) if which == "FS" else (self.K2, self.D2)
        return K[0] + (y - K[1]) / D[1] * D[0]

    # ------------------------------------------------------------------ structure
    @staticmethod
    def nearest(vals, x):
        i = np.clip(np.searchsorted(vals, x), 1, len(vals) - 1)
        return np.where(np.abs(x - vals[i - 1]) < np.abs(x - vals[i]), vals[i - 1], vals[i])

    def structure(self, p, F=None):
        p = np.atleast_2d(p).astype(float)
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        F = self.fus(p) if F is None else F
        frames = np.maximum.reduce([F, -(F + 100.0), np.abs(x - self.nearest(self.FRAME_X, x)) - 12.5])
        phi = np.arctan2(-y, z) % (2 * np.pi)
        k = np.round((phi - self.STR_ANG[0]) / np.radians(9.0)) % 40
        th = self.STR_ANG[k.astype(int)]
        yl = y * np.cos(th) + z * np.sin(th); zl = -y * np.sin(th) + z * np.cos(th)
        tool = np.maximum.reduce([np.abs(yl) - 12.5, -zl, self.STR_X[0] - x, x - self.STR_X[1]])
        stringers = np.maximum.reduce([F, -(F + 30.0), tool])
        beams = np.maximum.reduce([F + 100.0, np.abs(z - (self.FLOOR - 75.0)) - 75.0,
                                   np.abs(x - self.nearest(self.BEAM_X, x)) - 20.0, 3000.0 - x])
        # lightening / systems holes in the floor-beam webs (r 45 mm at z -675, y = +-375, +-825, +-1275)
        holes = np.full(len(p), -1e4)          # > 0 inside a hole
        for yh in self.BEAM_HOLES:
            holes = np.maximum(holes, 45.0 - np.hypot(y - yh, z - (self.FLOOR - 75.0)))
        beams = np.maximum(beams, holes)
        bhd = np.full(len(p), 1e4)
        for bx in self.BHD:
            b = np.maximum(F, np.abs(x - bx) - 15.0)
            for (wy, wz, wr, wx) in self.bhd_windows:
                if abs(wx - bx) < 1:
                    b = np.maximum(b, wr - np.hypot(y - wy, z - wz))
            bhd = np.minimum(bhd, b)
        q = self.to_wing_local(p)
        box = np.maximum.reduce([self.wing_in(p), q @ (-self.N1) + self.K1 @ self.N1, q @ (-self.N2) + self.K2 @ self.N2])
        cwb = np.maximum(box, q[:, 1] - self.R)
        return np.minimum.reduce([frames, stringers, beams, bhd, cwb])

    # ------------------------------------------------------------------ helpers on the real section
    def section(self, x):
        """(z_keel, z_crown) and a ray function for station x."""
        zs = np.arange(-2600, 2600, 5.0)
        ins = self.fus(np.c_[np.full(len(zs), x), np.zeros(len(zs)), zs]) < 0
        return (zs[ins].min(), zs[ins].max()) if ins.any() else None

    def wall_point(self, x, theta_deg, depth, side=1, zc=None):
        """Point at `depth` inside the skin along the ray from (x, 0, zc) at angle theta from +z toward +y (side)."""
        if zc is None:
            s = self.section(x); zc = (s[0] + s[1]) / 2
        th = math.radians(theta_deg); u = np.array([0.0, side * math.sin(th), math.cos(th)])
        lo, hi = 0.0, 3000.0
        for _ in range(40):
            m = (lo + hi) / 2
            if self.fus(np.array([[x, *(np.array([0.0, zc]) + m * u[1:])]]))[0] < -depth: lo = m
            else: hi = m
        return np.array([x, 0.0, zc]) + lo * u

    def depth_at(self, p):
        return -self.fus(p)

    def fit_box(self, lo, hi, margin=60.0, floor=False):
        """Shrink a box toward its center until every corner is `margin` inside the skin.
        floor=True keeps the bottom face on the cabin floor (galleys, lavatories)."""
        lo, hi = np.asarray(lo, float).copy(), np.asarray(hi, float).copy()
        for _ in range(80):
            cor = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
            if (self.fus(cor) < -margin).all():
                break
            c = (lo + hi) / 2; h = (hi - lo) / 2
            if floor:
                bad = self.fus(cor) >= -margin
                ys = np.abs(cor[bad, 1]).max() if bad.any() else 0
                # pull the outboard face in first, then lower the top
                low_bad = bad.any() and (cor[bad, 2] < c[2]).any()
                if abs(c[1]) > 1 and (hi[1] - lo[1]) > 400:
                    if c[1] > 0: hi[1] -= 25
                    else: lo[1] += 25
                elif abs(c[1]) <= 1 and (hi[1] - lo[1]) > 700:
                    lo[1] += 15; hi[1] -= 15
                elif low_bad:
                    lo[0] += 20; hi[0] -= 20 if hi[0] - lo[0] > 500 else 0
                else:
                    hi[2] -= 25
            else:
                h[1:] *= 0.93
                lo, hi = c - h, c + h
        return lo, hi

    def wing_box(self, y, bay="LE", half=(80, 120, 50), margin=18.0):
        """Fit an equipment box in the LE or TE bay at local span y (wing-local frame)."""
        if bay == "LE":
            xsp = self.xs_spar("FS", y); xs = np.arange(xsp - 900, xsp, 5.0)
        else:
            xsp = self.xs_spar("RS", y); xs = np.arange(xsp, xsp + 1400, 5.0)
        zs = np.arange(-2100, 800, 5.0)
        X, Z = np.meshgrid(xs, zs, indexing="ij")
        q = np.c_[X.ravel(), np.full(X.size, y), Z.ravel()]
        w = self.wing_in(self.to_wing_global(q, 1)).reshape(X.shape)
        inside_x = xs[(w < -margin).any(axis=1)]
        if bay == "LE":
            xa, xb = inside_x.min(), xsp - 30
        else:
            xa, xb = xsp + 30, inside_x.max()
        xc = xa + 0.45 * (xb - xa) if bay == "LE" else xa + 0.30 * (xb - xa)
        col = self.wing_in(self.to_wing_global(np.c_[np.full(len(zs), xc), np.full(len(zs), y), zs], 1))
        h = np.array(half, float)
        inside = zs[col < -margin]
        # mounted on the lower skin (as real bay equipment is), leaving the upper bay for a straight harness run
        zc = (inside.min() + h[2] + 6.0) if len(inside) else zs[np.argmin(col)]
        c = np.array([xc, y, zc])
        for _ in range(40):
            cor = np.array([[c[0] + sx * h[0], c[1] + sy * h[1], c[2] + sz * h[2]]
                            for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
            okw = (self.wing_in(self.to_wing_global(cor, 1)) < -margin).all()
            oks = (cor[:, 0] < xsp - 30).all() if bay == "LE" else (cor[:, 0] > xsp + 30).all()
            if okw and oks:
                break
            h *= 0.92
            if len(inside): c[2] = inside.min() + h[2] + 6.0
        return c, h

    # ------------------------------------------------------------------ layout
    def layout(self):
        P, L = self.P, self.L
        sh = lambda x: x if x < XS else x + self.dL          # nose-datum stations aft of the plug move with it
        self.items = []                                       # render/BOM items: dict(id, family, lo, hi, frame, color)
        self.obst = BoxSet()                                  # boxes that the router must avoid
        self.conn = {}                                        # named connector points (+ lead direction)

        def item(iid, fam, lo, hi, frame="g", obstacle=True, **kw):
            lo, hi = np.asarray(lo, float), np.asarray(hi, float)
            self.items.append(dict(id=iid, family=fam, lo=lo.tolist(), hi=hi.tolist(), frame=frame, **kw))
            if obstacle:
                self.obst.add(iid, lo, hi, frame)

        # zones along the cabin -------------------------------------------------
        self.x_ckpt = 4400.0
        self.x_fwd_svc = (self.x_ckpt, 6300.0)
        self.doors = []
        for s in (-1, 1):
            self.doors.append(dict(id=f"DOOR-{'L' if s < 0 else 'R'}1", x=4950.0, w=810.0, z0=-560.0, z1=1290.0, side=s))
        # cockpit: seats, panels (render), CIDS directors in the crown above the forward entrance
        for s, nm in ((-1, "CAPT"), (1, "FO")):
            item(f"SEAT-{nm}", "cockpit_seat", [3150, s * 650 - 280, -600], [3700, s * 650 + 280, 450], obstacle=False)
        item("PANEL-MAIN", "cockpit_panel", [2350, -900, -150], [2600, 900, 500], obstacle=False)
        item("PEDESTAL", "cockpit_panel", [2600, -220, -600], [3500, 220, -50], obstacle=False)
        item("PANEL-OVHD", "cockpit_panel", [2600, -450, 1150], [3500, 450, 1300], obstacle=False)
        item("CKPT-BHD", "cockpit_bulkhead", [4380, -1850, -600], [4420, 1850, 1700], obstacle=False)
        # forward service zone: galley right, lavatory left
        g1 = self.fit_box([5400, 700, -600], [6280, 1700, 1050], 345.0, floor=True)
        item("GALLEY-1", "galley", *g1, obstacle=True)
        l1 = self.fit_box([5400, -1700, -600], [6280, -700, 1250], 345.0, floor=True)
        item("LAV-A", "lavatory", *l1, obstacle=True)
        # seats -----------------------------------------------------------------
        self.rows = []
        x = 6450.0
        exits = [15150.0, 15950.0]                     # over-wing exits, fixed to the wing
        def fits(xr, outboard):
            pts = np.array([[xr, outboard, -300], [xr + 750, outboard, -300], [xr, outboard - 90, 450], [xr + 750, outboard - 90, 450]])
            return (self.fus(pts) < -150).all()
        aft_limit = self.BHD[1] - 2300.0
        for r in range(P.biz_rows):
            self.rows.append(dict(n=r + 1, x=x, cls="J", blocks=[(-1650, -560), (560, 1650)], pitch=P.biz_pitch))
            x += P.biz_pitch
        x += 150.0                                         # class divider
        n = P.biz_rows
        while True:
            for e in exits:
                if x < e + 260 and x + 500 > e - 260:
                    x = e + 260
            if x + 750 > aft_limit or not fits(x, 1640):
                break
            n += 1
            self.rows.append(dict(n=n, x=x, cls="Y", blocks=[(-1640, -260), (260, 1640)], pitch=P.seat_pitch))
            x += P.seat_pitch
        self.x_cabin_end = self.rows[-1]["x"] + 800.0
        self.x_aft_svc = (self.x_cabin_end + 50.0, self.BHD[1])
        for s in (-1, 1):
            for e, k in zip(exits, (1, 2)):
                self.doors.append(dict(id=f"EXIT-{'L' if s < 0 else 'R'}{k}", x=e, w=510.0, z0=-150.0, z1=850.0, side=s, overwing=True))
            self.doors.append(dict(id=f"DOOR-{'L' if s < 0 else 'R'}2", x=self.x_aft_svc[0] + 520.0, w=810.0, z0=-560.0, z1=1290.0, side=s))
        seats = 0
        for row in self.rows:
            for (ya, yb) in row["blocks"]:
                w = 1100 if row["cls"] == "J" else 1410
                item(f"SEATS-{row['n']:02d}{'L' if ya < 0 else 'R'}", "seat_" + row["cls"],
                     [row["x"], ya, self.FLOOR], [row["x"] + (820 if row["cls"] == "J" else 740), yb, 520], obstacle=False,
                     seats=2 if row["cls"] == "J" else 3)
                seats += 2 if row["cls"] == "J" else 3
        self.seats = seats
        item("DIVIDER", "class_divider", [6450 + P.biz_rows * P.biz_pitch + 20, -1650, -600],
             [6450 + P.biz_rows * P.biz_pitch + 60, 1650, 1300], obstacle=False)
        # aft service zone: aft galley across, lavatories left/right
        xa0, xa1 = self.x_aft_svc
        ga = self.fit_box([xa1 - 1000, -1100, -600], [xa1 - 100, 1100, 1050], 110.0, floor=True)
        item("GALLEY-2", "galley", *ga)
        for s, nm in ((-1, "D"), (1, "E")):
            lv = self.fit_box([xa0 + 650, -1500 if s < 0 else 650, -600], [xa0 + 1500, -650 if s < 0 else 1500, 1250], 170.0, floor=True)
            lo, hi = np.minimum(lv[0], lv[1]), np.maximum(lv[0], lv[1])
            item(f"LAV-{nm}", "lavatory", lo, hi)
        # overhead bins and PSUs along each row
        for s in (-1, 1):
            xb = 6450.0
            k = 0
            while xb < self.x_cabin_end - 200:
                xe = min(xb + 1580.0, self.x_cabin_end)
                lo, hi = [xb + 10, 920, 790], [xe - 10, 1330, 1210]
                if s < 0: lo, hi = [lo[0], -1330, lo[2]], [hi[0], -920, hi[2]]
                k += 1
                item(f"BIN-{'L' if s < 0 else 'R'}{k:02d}", "overhead_bin", lo, hi, obstacle=False)
                xb = xe
        # windows (starter: 750 mm pitch), skipped at doors
        self.windows = []
        xw = 6650.0
        while xw < self.x_cabin_end - 300:
            if all(abs(xw - d["x"]) > d["w"] / 2 + 200 for d in self.doors):
                self.windows.append(xw)
            xw += 750.0
        self.windows = np.array(self.windows)
        # cargo holds -----------------------------------------------------------
        self.cargo = [(np.array([7100., -1300., -1900.]), np.array([13250., 1300., -870.])),
                      (np.array([19000., -1300., -1900.]), np.array([sh(28500.) - 900, 1300., -870.]))]
        for i, (lo, hi) in enumerate(self.cargo):
            item(f"CARGO-{'FWD' if i == 0 else 'AFT'}", "cargo_hold", lo, hi, obstacle=True)
        # equipment -------------------------------------------------------------
        for s, nm in ((-1, "1"), (1, "2")):
            lo, hi = np.array([4400., 450., -1250.]), np.array([6900., 1200., -850.])
            if s < 0: lo, hi = np.array([lo[0], -hi[1], lo[2]]), np.array([hi[0], -lo[1], hi[2]])
            item(f"RACK-{nm}", "avionics_rack", lo, hi, color="equip")
        item("EPC", "electrical_center", *self.fit_box([3150, -700, -1250], [4150, 700, -760], 80.0))
        c = self.wall_point(3750.0, 128.0, 260.0, -1)
        item("O2-BOTTLE", "oxygen_bottle", *self.fit_box(c - [380, 130, 130], c + [380, 130, 130], 70.0))
        for s, nm in ((-1, "1"), (1, "2")):
            c = self.wall_point(4900.0, 25.0, 230.0, s)
            item(f"CIDS-{nm}", "cids_director", c - [250, 140, 60], c + [250, 140, 60])
        item("MIX-UNIT", "ecs_mix_unit", *self.fit_box([13300, -650, -1600], [14050, 650, -930], 80.0))
        c = self.wall_point(3900.0, 128.0, 170.0, 1)
        item("EXT-PWR", "ext_power_receptacle", *self.fit_box(c - [200, 110, 110], c + [200, 110, 110], 40.0))
        xw0 = sh(28500.) - 820
        item("WATER-TANK", "potable_water_tank", *self.fit_box([xw0, -560, -1350], [xw0 + 700, 60, -930], 70.0))
        item("WASTE-TANK", "waste_tank", *self.fit_box([xw0, 160, -1350], [xw0 + 700, 760, -930], 70.0))
        # tail cone
        xt = self.BHD[1]
        item("APU", "apu", *self.fit_box([L - 2400, -380, 520], [L - 900, 380, 1260], 60.0))
        item("THS-ACT", "ths_actuator", [L - 3700., -300., 450.], [L - 2900., 300., 1050.])
        for s, nm in ((-1, "L"), (1, "R")):
            item(f"ELEV-ACT-{nm}", "elevator_actuator", *self.fit_box([L - 4500, s * 800 if s < 0 else 450, 650],
                                                                      [L - 3950, -450 if s < 0 else 800, 1000], 70.0))
        for k, xr in enumerate((xt + 1200.0, xt + 1900.0, xt + 2600.0)):
            sec = self.section(xr)
            item(f"RUD-ACT-{k + 1}", "rudder_actuator", [xr - 220, -150, sec[1] - 420], [xr + 220, 150, sec[1] - 160])
        item("TAIL-LIGHTS", "tail_lights", *self.fit_box([L - 650, -150, 820], [L - 350, 150, 1080], 30.0))
        # hydraulic reservoirs / manifolds (MLG bay walls)
        for s_, nm in ((-1, "G"), (1, "Y")):
            c = self.wall_point(19700.0, 122.0, 250.0, s_)
            item(f"HYD-{nm}-RES", "hyd_reservoir", *self.fit_box(c - [220, 160, 160], c + [220, 160, 160], 60.0))
        c = self.wall_point(13650.0, 132.0, 280.0, -1)
        item("HYD-B-RES", "hyd_reservoir", *self.fit_box(c - [280, 160, 160], c + [280, 160, 160], 60.0))
        # wing equipment (wing-local frame, both sides)
        self.wing_equ = {}
        le = [("LDG-LIGHT", 2700, (60, 90, 45)), ("FUEL-PUMPS", 3500, (90, 140, 55)), ("PYLON", 5750, (45, 45, 45)),
              ("WAI-VALVE", 6600, (60, 80, 45)), ("SLAT-1", 4300, (60, 90, 40)), ("SLAT-2", 7600, (60, 90, 40)),
              ("SLAT-3", 10000, (55, 85, 35)), ("SLAT-4", 12400, (50, 80, 30)), ("SLAT-5", 14600, (45, 70, 25)),
              ("WTB", 15800, (40, 60, 22)), ("NAV-LIGHT", 16700, (30, 50, 18))]
        te = [("SPOILER-1", 4000, (90, 100, 45)), ("SPOILER-2", 5400, (90, 100, 45)), ("SPOILER-3", 6800, (85, 95, 40)),
              ("SPOILER-4", 8200, (80, 90, 38)), ("SPOILER-5", 9600, (75, 85, 35)), ("FLAP-SENSOR", 11000, (50, 60, 28)),
              ("AIL-ACT-1", 12600, (75, 90, 32)), ("AIL-ACT-2", 14000, (70, 85, 28))]
        for bay, lst in (("LE", le), ("TE", te)):
            for nm, y, half in lst:
                c, h = self.wing_box(y, bay, half)
                self.wing_equ[nm] = (c, h, bay)
                item(f"{nm}", "wing_" + bay.lower() + "_equipment", c - h, c + h, frame="w")

    # ------------------------------------------------------------------ zones (value > 0 inside, = distance to the zone boundary)
    def zone_values(self, x, y, z, F, wle, wte):
        """Dict of zone name -> signed inside-distance arrays."""
        depth = -F
        xa, xb = 1815.0, self.BHD[1] - 15.0
        inx = np.minimum(x - xa, xb - x)
        out = {}
        out["UF"] = np.minimum.reduce([depth, self.FLOOR - 5.0 - z, inx])
        out["DADO"] = np.minimum.reduce([depth, self.DADO_DEPTH - depth, self.DADO - z, inx])
        out["CROWN"] = np.minimum.reduce([depth, self.CROWN_DEPTH - depth, z - self.CROWN_Z, inx])
        f0, f1 = 1815.0, self.x_fwd_svc[1]
        a0, a1 = self.x_aft_svc[0], xb
        svc = np.maximum(np.minimum(x - f0, f1 - x), np.minimum(x - a0, a1 - x))
        out["RISER"] = np.minimum.reduce([depth, self.SIDE_DEPTH - depth, svc])
        out["AFTSVC"] = np.minimum(depth, np.minimum(x - a0, self.BHD[1] + 25.0 - x))
        out["TAIL"] = np.minimum(depth, x - (self.BHD[1] - 25.0))
        out["WLE"] = -wle
        out["WTE"] = -wte
        return out

    def windows_doors(self, p, F):
        """Window reveals and door surrounds in the sidewall (only where routes could reach: depth < 330)."""
        x, z = p[:, 0], p[:, 2]
        depth = -F
        d = np.full(len(p), 400.0)
        if len(self.windows):
            xw = self.nearest(self.windows, x) if len(self.windows) > 1 else np.full(len(x), self.windows[0])
            win = np.maximum.reduce([np.abs(x - xw) - 140.0, np.abs(z - 330.0) - 190.0, depth - 250.0, -depth - 5])
            d = np.minimum(d, np.where(np.abs(p[:, 1]) > 900, win, 400.0))
        for dr in self.doors:
            m = (np.sign(p[:, 1]) == dr["side"])
            dd = np.maximum.reduce([np.abs(x - dr["x"]) - dr["w"] / 2 - 90.0, z - dr["z1"] - 90.0, dr["z0"] - 90.0 - z,
                                    depth - 260.0, -depth - 5])
            d = np.where(m, np.minimum(d, dd), d)
        return d

    def geom(self, p, F=None, exclude=()):
        """Clearance to everything solid: structure, keep-outs, equipment, cargo, windows/doors. Positive outside."""
        p = np.atleast_2d(p)
        F = self.fus(p) if F is None else F
        return np.minimum.reduce([self.structure(p, F), self.keepout(p), self.obst(p, self, exclude),
                                  self.windows_doors(p, F)])

    def summary(self):
        return dict(L=self.L, frames=len(self.FRAME_X), floor_beams=len(self.BEAM_X), rows=len(self.rows),
                    seats=self.seats, windows_per_side=len(self.windows), doors=len(self.doors),
                    cabin=[self.rows[0]["x"], self.x_cabin_end], aft_service=list(self.x_aft_svc),
                    aft_bulkhead=self.BHD[1])


if __name__ == "__main__":
    import sys, time
    t = time.time()
    for L in (37500.0, 39500.0, 35500.0):
        ac = Aircraft(Params(L=L))
        print(json.dumps(ac.summary()), f"{time.time() - t:.1f} s")
    ac = Aircraft()
    for k, (c, h, bay) in ac.wing_equ.items():
        print(k, bay, np.round(c), np.round(h))
    for it in ac.items:
        if it["family"] not in ("seat_Y", "seat_J", "overhead_bin"):
            print(it["id"], np.round(it["lo"]), np.round(it["hi"]))
