"""Systems routing engine: routes every harness, duct and line of the catalog through the aircraft.

World: one voxel grid (75 mm) over fuselage + wings. For every candidate voxel (inside the fuselage or a wing) the
clearance to solid geometry, the fuselage field and the wing-bay fields are stored at the voxel center and at the
13 edge midpoints (so a move between voxels is only allowed if the edge itself clears, as in the 2D router).
Per route: allowed zones + earlier routes (with class separations) are folded in, a 26-connected Dijkstra finds the
path, then the user's router pipeline runs: line-of-sight shortcut -> 3D fillets at the bend radius -> repair ->
dense validation against the exact distance functions. Branches start on their parent (tap) and are routed after it.
"""
from __future__ import annotations
import json, math, sys, time
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

sys.path.insert(0, "C:/Users/orcunbulat/Documents/nTop-AI/Generic Mold Cooling Workflow/router/src")
from cooling_router.router3d import (shortcut, sample_path, Line3, Arc3, unit, OFFS, clean_polyline, fillet_repair)
from catalog import GAP

H = 75.0
STRUCT = 9.5
SMOOTH = True          # elastic-band pass before the fillets (removes the voxel staircase)
TOL = 0.3              # acceptance margin over the rules (validation and route obstacles sampled every 5 mm)
POS = [tuple(o) for o in OFFS if tuple(o) > (0, 0, 0)]


class World:
    def __init__(self, ac, log=print):
        t0 = time.time()
        self.ac = ac
        L = ac.L
        self.o = np.array([-100.0, -17400.0, -2325.0])
        self.shape = (int((L + 400) // H) + 1, int(34800 // H) + 1, int(4650 // H) + 1)
        nx, ny, nz = self.shape
        xs = self.o[0] + H * np.arange(nx); ys = self.o[1] + H * np.arange(ny); zs = self.o[2] + H * np.arange(nz)
        cand = []
        # fuselage cells
        jy = np.nonzero(np.abs(ys) <= 2100)[0]
        X, Y, Z = np.meshgrid(np.arange(nx), jy, np.arange(nz), indexing="ij")
        ijk = np.c_[X.ravel(), Y.ravel(), Z.ravel()]
        p = self.o + H * ijk
        F = np.concatenate([ac.fus(p[i:i + 500000]) for i in range(0, len(p), 500000)])
        cand.append(ijk[F < 0])
        # wing cells
        ix = np.nonzero((xs >= 13000) & (xs <= 24700))[0]; iz = np.nonzero((zs >= -2300) & (zs <= 450))[0]
        X, Y, Z = np.meshgrid(ix, np.arange(ny), iz, indexing="ij")
        ijk = np.c_[X.ravel(), Y.ravel(), Z.ravel()]
        p = self.o + H * ijk
        Wv = np.concatenate([ac.wing_in(p[i:i + 500000]) for i in range(0, len(p), 500000)])
        cand.append(ijk[Wv < 0])
        ijk = np.unique(np.vstack(cand), axis=0)
        self.ijk = ijk.astype(np.int32)
        self.N = len(ijk)
        self.cpos = -np.ones(self.shape, np.int32)
        self.cpos[tuple(ijk.T)] = np.arange(self.N, dtype=np.int32)
        log(f"world: {self.N:,} candidate voxels ({time.time() - t0:.0f} s)")
        # per point quantities: centers (key ()) and positive edge midpoints
        self.q = {}
        for key in [()] + POS:
            off = np.zeros(3) if key == () else 0.5 * np.array(key, float)
            pts = self.o + H * (ijk + off)
            out = {k: np.empty(self.N, np.float32) for k in ("geom", "F", "wle", "wte")}
            for i in range(0, self.N, 250000):
                pp = pts[i:i + 250000]
                Fv = ac.fus(pp)
                qq = ac.to_wing_local(pp)
                out["F"][i:i + 250000] = Fv
                out["wle"][i:i + 250000] = ac.wle(pp, qq)
                out["wte"][i:i + 250000] = ac.wte(pp, qq)
                out["geom"][i:i + 250000] = ac.geom(pp, Fv)
            self.q[key] = out
            log(f"  field {key or 'center'} done ({time.time() - t0:.0f} s)")

    def centers(self, idx):
        return self.o + H * self.ijk[idx]

    def points(self, key, idx):
        off = np.zeros(3) if key == () else 0.5 * np.array(key, float)
        return self.o + H * (self.ijk[idx] + off)


def zone_union(ac, zones, x, y, z, F, wle, wte):
    v = ac.zone_values(x, y, z, F, wle, wte)
    return np.maximum.reduce([v[k] for k in zones])


class Obstacles:
    """Dense samples of the routes accepted so far, by class."""
    def __init__(self):
        self.pts, self.rad, self.own, self.cls = [], [], [], []
        self._cache = None

    def add(self, name, cls, q, r):
        self.pts.append(q); self.rad.append(np.full(len(q), r)); self.own.append(np.full(len(q), name, object))
        self.cls.append(np.full(len(q), cls, object)); self._cache = None

    def arrays(self):
        if self._cache is None:
            if not self.pts:
                self._cache = (np.zeros((0, 3)), np.zeros(0), np.zeros(0, object), np.zeros(0, object))
            else:
                self._cache = (np.vstack(self.pts), np.concatenate(self.rad), np.concatenate(self.own), np.concatenate(self.cls))
        return self._cache

    def view(self, cls_self, exclude=None, own=()):
        """KD-trees per class with the class gap folded in; `exclude` = (route name, center, radius) to drop,
        `own` = names whose samples are ignored entirely (the route's own connector reservations)."""
        P, R, O, C = self.arrays()
        trees = []
        own_m = np.isin(O, list(own)) if own else np.zeros(len(O), bool)
        for c in ("sig", "pwr", "fluid", "air", "oxy"):
            m = (C == c) & ~own_m
            if exclude is not None:
                nm, cen, rr = exclude
                m &= ~((O == nm) & (np.linalg.norm(P - cen, axis=1) < rr))
            if m.any():
                trees.append((cKDTree(P[m]), R[m], GAP[(cls_self, c)]))
        return trees

    @staticmethod
    def value(trees, p, bound=None):
        """Centerline allowance: min(dist - r_other - gap) + 9.5, comparable with need = r + 9.5."""
        v = np.full(len(p), 1e4)
        for tree, rad, gap in trees:
            k = min(8, tree.n)
            d, i = tree.query(p, k=k, distance_upper_bound=(bound or np.inf))
            if k == 1: d, i = d[:, None], i[:, None]
            ok = np.isfinite(d)
            val = np.where(ok, d - rad[np.minimum(i, len(rad) - 1)] - gap, 1e4)
            v = np.minimum(v, val.min(axis=1))
        return v + STRUCT


def relax(verts, prot, clr, need, h=30.0, iters=120, keep=3.0):
    """Elastic-band pass that takes the voxel staircase out of a path before it is filleted.
    Each run of unprotected vertices between two protected ones is resampled every h mm, then pulled toward the
    midpoint of its neighbours; a move is kept only where the clearance stays >= need + keep (or does not drop,
    where it was already below that). Protected vertices (connectors, fixed passes, leg joints) never move."""
    v = [np.asarray(p, float) for p in verts]
    out_v, out_f = [v[0]], [prot[0]]
    i = 0
    while i < len(v) - 1:
        j = i + 1
        while j < len(v) - 1 and prot[j] == 0: j += 1
        run = np.array(v[i:j + 1])
        seg = np.linalg.norm(np.diff(run, axis=0), axis=1)
        if len(run) > 2 and seg.sum() > 3 * h:
            s = np.r_[0, np.cumsum(seg)]
            t = np.linspace(0, s[-1], max(3, int(s[-1] / h) + 1))
            q = np.c_[[np.interp(t, s, run[:, k]) for k in range(3)]].T
            c0 = clr(q[1:-1])
            for _ in range(iters):
                tgt = q[1:-1] + 0.5 * (0.5 * (q[:-2] + q[2:]) - q[1:-1])
                c1 = clr(tgt)
                ok = (c1 >= need + keep) | (c1 >= c0)
                if not ok.any(): break
                q[1:-1][ok] = tgt[ok]; c0[ok] = c1[ok]
            out_v += list(q[1:-1]); out_f += [0] * (len(q) - 2)
        else:
            out_v += list(run[1:-1]); out_f += list(prot[i + 1:j])
        out_v.append(v[j]); out_f.append(prot[j])
        i = j
    return out_v, out_f


def reshortcut(verts, prot, ok):
    """Line-of-sight shortcut again over each free run of the relaxed path (now with off-grid vertices)."""
    out_v, out_f = [verts[0]], [prot[0]]
    i = 0
    while i < len(verts) - 1:
        j = i + 1
        while j < len(verts) - 1 and prot[j] == 0: j += 1
        pts = shortcut(list(verts[i:j + 1]), ok)
        out_v += [np.asarray(p) for p in pts[1:-1]]; out_f += [0] * (len(pts) - 2)
        out_v.append(verts[j]); out_f.append(prot[j])
        i = j
    return out_v, out_f


def route_one(world, spec, obstacles, log=print, parent_q=None):
    ac = world.ac
    r = spec["dia"] / 2.0
    need = r + STRUCT
    zones = spec["zones"]
    excl = set(spec.get("ends", []))
    # ---- chain of waypoints
    chain = []
    tap = None
    for w in spec["waypoints"]:
        if w[0] == "tap":
            dd = np.linalg.norm(parent_q - spec["waypoints"][-1][1], axis=1)
            cidx = np.nonzero(dd <= dd.min() + 400.0)[0]
            pc = parent_q[cidx]
            Fp = ac.fus(pc); qp = ac.to_wing_local(pc)
            room = np.minimum(ac.geom(pc, Fp), zone_union(ac, zones, pc[:, 0], pc[:, 1], pc[:, 2], Fp, ac.wle(pc, qp), ac.wte(pc, qp)))
            score = dd[cidx] + 4.0 * np.maximum(0.0, r + STRUCT + 45.0 - room)
            k = int(cidx[np.argmin(score)])
            tap = parent_q[k]
            spec["tap_index"] = k
            chain.append(("end", [tap, tap]))
        elif w[0] == "conn":
            _, p, d, Ld = w
            Ld = max(Ld, spec["bend"] * (2.0 if spec["cls"] == "air" and spec["dia"] >= 50 else 1.0) + 10.0)   # duct outlets: straight for two bend radii
            chain.append(("end", [np.asarray(p, float), np.asarray(p, float) + np.asarray(d, float) * Ld]))
        else:
            _, p, d, Ld = w
            p, d = np.asarray(p, float), np.asarray(d, float)
            chain.append(("fixed", [p - d * Ld / 2, p + d * Ld / 2]))
    ex = (spec["parent"], tap, r + spec.get("parent_r", 0) + 300.0) if tap is not None else None
    # a trunk may pass through the lead zones of its own branches (each taps the trunk right there)
    trees = obstacles.view(spec["cls"], ex, own=("rsv:" + spec["name"],) + tuple("rsv:" + c for c in spec.get("children", ())))
    wire_tree = fluid_tree = None
    P, R, O, C = obstacles.arrays()
    real = np.array([not str(o).startswith("rsv:") for o in O], bool) if len(O) else np.zeros(0, bool)
    P, C = P[real], C[real]
    if spec["cls"] == "fluid":
        m = (C == "sig") | (C == "pwr")
        if m.any(): wire_tree = (cKDTree(P[m]), P[m][:, 2])
    elif spec["cls"] in ("sig", "pwr"):
        m = C == "fluid"
        if m.any(): fluid_tree = (cKDTree(P[m]), P[m][:, 2])

    ends_pts = [c[1][0] for c in chain if c[0] == "end"]

    def clearance(p, with_routes=True):
        p = np.atleast_2d(p)
        F = ac.fus(p); q = ac.to_wing_local(p)
        v = np.minimum(ac.geom(p, F, exclude=excl),
                       zone_union(ac, zones, p[:, 0], p[:, 1], p[:, 2], F, ac.wle(p, q), ac.wte(p, q)))
        if with_routes and trees:
            v = np.minimum(v, Obstacles.value(trees, p, bound=need + 200.0))
        return v

    # ---- search grid: crop around the waypoints
    allp = np.vstack([np.vstack(c[1]) for c in chain])
    pad = np.array([900.0, 2300.0, 2300.0]) if spec["kind"] == "trunk" else np.array([700.0, 700.0, 700.0])
    lo = np.maximum(((allp.min(0) - pad - world.o) / H).astype(int), 0)
    hi = np.minimum(((allp.max(0) + pad - world.o) / H).astype(int) + 1, np.array(world.shape) - 1)
    if spec["kind"] == "trunk":                     # trunks may detour anywhere (risers, bulkhead holes)
        lo[0], hi[0] = 0, world.shape[0] - 1
    sub = world.cpos[lo[0]:hi[0] + 1, lo[1]:hi[1] + 1, lo[2]:hi[2] + 1]
    gidx = sub[sub >= 0]
    lijk = world.ijk[gidx] - lo
    Q = world.q[()]
    cpt = world.centers(gidx)
    eff = np.minimum(Q["geom"][gidx], zone_union(ac, zones, cpt[:, 0], cpt[:, 1], cpt[:, 2], Q["F"][gidx], Q["wle"][gidx], Q["wte"][gidx]))
    cand = eff >= need + 6.0
    near_obs = np.zeros(len(gidx), bool)
    if trees and cand.any():
        rv = Obstacles.value(trees, cpt[cand], bound=need + 3 * H)
        e2 = eff.copy(); e2[cand] = np.minimum(eff[cand], rv); eff = e2
        near_obs[np.nonzero(cand)[0][rv < need + H]] = True     # edges here are checked against routes too
    # soft costs
    w = np.ones(len(gidx))
    depth = -Q["F"][gidx]
    s = spec.get("side", 0)
    if s:
        t = s * -cpt[:, 1]
        w += 2.0 / (1 + np.exp(-(t + 250.0) / 120.0)) * (np.abs(cpt[:, 1]) < 2100)
    if "CROWN" not in zones or len(zones) > 1:
        w += 0.4 * np.clip((depth - 160.0) / 900.0, 0, 1) * (depth < 5000)
    if "WTE" in zones:                 # trailing-edge bay: hydraulics along the rear spar web, wiring aft of them
        inb = np.abs(cpt[:, 1]) > 1900
        if inb.any():
            ql = ac.to_wing_local(cpt[inb])
            dsp = -(ql @ ac.N2 - ac.K2 @ ac.N2)              # distance aft of the rear spar plane
            pref = np.clip(dsp / 350.0, 0, 1) if spec["cls"] == "fluid" else np.clip(1 - (dsp - 120.0) / 350.0, 0, 1)
            w[inb] += 1.2 * pref * (ac.wte(cpt[inb], ql) < 0)
    if wire_tree is not None:
        d, i = wire_tree[0].query(cpt, distance_upper_bound=400.0)
        near = np.isfinite(d)
        above = np.zeros(len(cpt), bool); above[near] = cpt[near, 2] > wire_tree[1][np.minimum(i[near], len(wire_tree[1]) - 1)] - 40
        w += np.where(near & above, 8.0, 0.0)
    if fluid_tree is not None:
        d, i = fluid_tree[0].query(cpt, distance_upper_bound=300.0)
        near = np.isfinite(d)
        below = np.zeros(len(cpt), bool); below[near] = cpt[near, 2] < fluid_tree[1][np.minimum(i[near], len(fluid_tree[1]) - 1)] + 40
        w += np.where(near & below, 4.0, 0.0)

    def search(a, b, slack):
        ok = eff >= need + slack
        # endpoints: nearest ok voxel within 3 cells
        nodes_ok = np.nonzero(ok)[0]
        if len(nodes_ok) == 0:
            raise RuntimeError("no free voxels")
        tree = cKDTree(cpt[nodes_ok])
        ends = []
        for pnt in (a, b):
            dd, ii = tree.query(pnt)
            if dd > 3.2 * H:
                # thin bays (wing tip) can be narrower than a voxel: accept a straight lead to a farther free voxel
                # when the lead itself clears (checked every 15 mm against the exact fields)
                ii = None
                for d2, j2 in zip(*tree.query(pnt, k=64, distance_upper_bound=2000.0)):
                    if not np.isfinite(d2): break
                    seg = pnt + np.linspace(0, 1, max(2, int(d2 / 15.0) + 1))[:, None] * (cpt[nodes_ok[j2]] - pnt)
                    m = np.linalg.norm(seg - pnt, axis=1) > 40.0
                    if not m.any() or (clearance(seg[m]) >= need + 0.5 * slack).all():
                        ii = j2; break
                if ii is None:
                    raise RuntimeError(f"endpoint {np.round(pnt).tolist()} has no free voxel within {3 * H:.0f} mm ({dd:.0f})")
            ends.append(nodes_ok[ii])
        lmap = -np.ones(sub.shape, np.int64)
        lmap[tuple(lijk[nodes_ok].T)] = np.arange(len(nodes_ok))
        nl = lijk[nodes_ok]
        rows, cols, vals = [], [], []
        for off in OFFS:
            nb = nl + off
            inb = np.all((nb >= 0) & (nb < np.array(sub.shape)), axis=1)
            src = np.nonzero(inb)[0]; dst = lmap[tuple(nb[inb].T)]
            g = dst >= 0; src, dst = src[g], dst[g]
            pos = tuple(off) > (0, 0, 0)
            key = tuple(off) if pos else tuple(-off)
            base = nodes_ok[src] if pos else nodes_ok[dst]
            gb = gidx[base]
            mp = world.points(key, gb)
            Qm = world.q[key]
            em = np.minimum(Qm["geom"][gb], zone_union(ac, zones, mp[:, 0], mp[:, 1], mp[:, 2], Qm["F"][gb], Qm["wle"][gb], Qm["wte"][gb]))
            sel = near_obs[nodes_ok[src]] | near_obs[nodes_ok[dst]]
            if sel.any():                  # a move between two clear voxels must not slice through a thin lead or route
                em[sel] = np.minimum(em[sel], Obstacles.value(trees, mp[sel], bound=need + 2 * H))
            keep = em >= need + slack * 0.5
            src, dst = src[keep], dst[keep]
            dlen = H * math.sqrt(float(np.dot(off, off)))
            rows.append(src); cols.append(dst); vals.append(dlen * 0.5 * (w[nodes_ok[src]] + w[nodes_ok[dst]]))
        n = len(nodes_ok)
        G = csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n))
        si = int(np.searchsorted(nodes_ok, ends[0])); ti = int(np.searchsorted(nodes_ok, ends[1]))
        dist, pred = dijkstra(G, indices=si, return_predecessors=True)
        if not np.isfinite(dist[ti]):
            d2 = dijkstra(G, indices=ti, return_predecessors=False)
            A = cpt[nodes_ok[np.isfinite(dist)]]; B = cpt[nodes_ok[np.isfinite(d2)]]
            msg = "no route on grid"
            if len(A) and len(B):
                dd, ii = cKDTree(B).query(A)
                k = int(np.argmin(dd))
                msg += f" (reach {len(A)}/{len(B)} voxels, closest {dd[k]:.0f} mm at {np.round(A[k]).astype(int).tolist()})"
            raise RuntimeError(msg)
        path = [ti]
        while path[-1] != si: path.append(pred[path[-1]])
        pts = cpt[nodes_ok[path[::-1]]]
        return np.vstack([a, pts, b])

    def make_legs(slacks):
        legs = []
        for i in range(len(chain) - 1):
            a = chain[i][1][-1]
            b = chain[i + 1][1][0] if chain[i + 1][0] == "fixed" else chain[i + 1][1][1]
            last = None
            for slack in slacks:
                try:
                    legs.append((a, b, search(a, b, slack))); last = None; break
                except RuntimeError as e:
                    last = e
            if last is not None:
                raise RuntimeError(f"{spec['name']}: leg {i}: {last}")
        return legs

    bad = []

    def ok_seg(a, b, margin):
        if bad and np.linalg.norm(b - a) > 1.8 * H:
            ab = b - a; L2 = float(ab @ ab)
            for zp in bad:
                t = np.clip((zp - a) @ ab / L2, 0, 1)
                if np.linalg.norm(a + t * ab - zp) < 400.0: return False
        n = max(2, int(np.linalg.norm(b - a) / 15.0) + 1)
        q = a + np.linspace(0, 1, n)[:, None] * (b - a)
        m = np.ones(n, bool)
        for e in ends_pts:
            m &= np.linalg.norm(q - e, axis=1) > 40.0
        if tap is not None:
            m &= np.linalg.norm(q - tap, axis=1) > r + spec.get("parent_r", 0) + 20
        if not m.any(): return True
        return bool((clearance(q[m]) >= need + margin).all())

    best, why = None, []
    if tap is not None and len(chain) == 2:          # short branch: try the straight drop first
        try:
            verts = [chain[0][1][0], chain[1][1][1], chain[1][1][0]]
            verts, prot = clean_polyline(verts, [2, 1, 2])
            segs = fillet_repair(verts, prot, spec["bend"], lambda u, v: ok_seg(u, v, 0.0))
            q = sample_path(segs, 5.0)
            m = np.ones(len(q), bool)
            for e in ends_pts:
                m &= np.linalg.norm(q - e, axis=1) > 40.0
            m &= np.linalg.norm(q - tap, axis=1) > r + spec.get("parent_r", 0) + 20
            if (not m.any()) or float(clearance(q[m]).min()) >= need + TOL:
                best = (segs, q)
        except ValueError:
            pass
    for slacks in (((12.0, 6.0, 0.0), (45.0, 25.0), (90.0, 60.0)) if best is None else ()):
        try:
            legs = make_legs(slacks)
        except RuntimeError as e:
            why.append(str(e)[:100]); continue
        bad.clear()
        for margin in ((25.0, 90.0, 0.0, 0.0, 0.0) if slacks[0] == 12.0 else (25.0, 0.0, 0.0)):
            try:
                verts, prot = [chain[0][1][0]], [2]
                for i, (a, b, raw) in enumerate(legs):
                    pts = shortcut(list(raw), lambda u, v: ok_seg(u, v, margin))
                    verts += [np.asarray(q) for q in pts]
                    lvl_a = 2 if chain[i][0] == "fixed" else 1
                    lvl_b = 2 if chain[i + 1][0] == "fixed" else 1
                    prot += [lvl_a] + [0] * (len(pts) - 2) + [lvl_b]
                    nxt = chain[i + 1]
                    verts.append(nxt[1][1] if nxt[0] == "fixed" else nxt[1][0]); prot.append(2)
                raw_v, raw_p = verts, prot
                cands = []
                if SMOOTH:
                    rv, rp = relax(raw_v, raw_p, clearance, need)
                    cands.append(reshortcut(rv, rp, lambda u, v: ok_seg(u, v, min(margin, 6.0))))
                cands.append((raw_v, raw_p))
                for ci, (verts, prot) in enumerate(cands):
                    verts, prot = clean_polyline(verts, prot)
                    try:
                        segs = fillet_repair(verts, prot, spec["bend"], lambda u, v: ok_seg(u, v, 0.0))
                    except ValueError:
                        if ci < len(cands) - 1: continue
                        raise
                    q = sample_path(segs, 5.0)
                    m = np.ones(len(q), bool)
                    for e in ends_pts:
                        m &= np.linalg.norm(q - e, axis=1) > 40.0
                    if tap is not None:
                        m &= np.linalg.norm(q - tap, axis=1) > r + spec.get("parent_r", 0) + 20
                    cl = clearance(q)
                    worst = float(cl[m].min()) if m.any() else 1e4
                    if worst >= need + TOL:
                        best = (segs, q); spec["smoothed"] = bool(SMOOTH and ci == 0); break
                if best is not None:
                    break
                k = int(np.argmin(np.where(m, cl, np.inf)))
                why.append(f"s{slacks[0]:.0f}m{margin:.0f}: {worst - need:.1f} at {np.round(q[k]).astype(int).tolist()}")
                if margin == 0.0: bad.append(q[k].copy())
            except ValueError as e:
                why.append(f"s{slacks[0]:.0f}m{margin:.0f}: {str(e)[:90]}")
        if best is not None:
            break
    if best is None:
        raise RuntimeError(f"{spec['name']}: no accepted path ({'; '.join(why[-3:])})")
    segs, q = best
    # results
    m = np.ones(len(q), bool)
    for e in ends_pts:
        m &= np.linalg.norm(q - e, axis=1) > 40.0
    if tap is not None:
        m &= np.linalg.norm(q - tap, axis=1) > r + spec.get("parent_r", 0) + 20
    struct_cl = clearance(q[m], with_routes=False) - r if m.any() else np.array([1e4])
    arcs = [sg for sg in segs if isinstance(sg, Arc3)]
    length = sum(sg.length for sg in segs)
    s_al = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    fx = ac.FRAME_X
    cs = [s_al[i] for i in range(1, len(q)) if np.any((q[i - 1, 0] - fx) * (q[i, 0] - fx) <= 0) and abs(q[i, 1]) < 2000]
    cs = sorted(set([0.0] + cs + [s_al[-1]]))
    filled = [cs[0]]
    for sv in cs[1:]:
        while sv - filled[-1] > 600.0: filled.append(filled[-1] + 600.0)
        filled.append(sv)
    clamps = q[np.clip(np.searchsorted(s_al, filled), 0, len(q) - 1)]
    pts = [segs[0].a]
    for sg in segs:
        if isinstance(sg, Line3): pts.append(sg.b)
        else: pts += list(sg.sample(1e9)[1:])
    spec["result"] = dict(length_mm=round(length, 1), min_struct_clear_mm=round(float(struct_cl.min()), 1),
                          min_bend_mm=min([a.r for a in arcs], default=None), arcs=len(arcs),
                          clamps=len(clamps), max_clamp_gap_mm=round(float(np.max(np.diff(filled))), 1) if len(filled) > 1 else 0.0,
                          tries=len(why) + 1)
    spec["points"] = np.round(np.array(pts), 2)
    spec["dense"] = q
    spec["clamp_pts"] = clamps
    return spec
