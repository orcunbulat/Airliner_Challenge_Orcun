"""Route A320-style harnesses and hydraulic lines through the airframe model. Writes routes.json.

Rules (public sources; exact A320 routes are in controlled Airbus manuals):
- two segregated wiring sides: side 1 left (odd routes), side 2 right (even), kept far apart
- bend radius >= 10 x bundle diameter; >= 3/8 in (9.5 mm) to structure; clamps <= 24 in (610 mm)
- wiring above hydraulic lines; >= 2 in (50 mm) hard, 6 in (150 mm) preferred
- cable routes penetrate the aft pressure bulkhead to reach the tail (explorer interface)
"""
import json, math, sys, time
import numpy as np
from scipy.spatial import cKDTree
from fields import fuselage
import os
from harness_params import L
from airframe_sdf import structure, box_sdf, wing_le_domain, to_wing_global, to_wing_local, KO, W, K1, D1, FRAME_X
import sys
sys.path.insert(0, "C:/Users/orcunbulat/Documents/nTop-AI/Generic Mold Cooling Workflow/router/src")
from cooling_router.router3d import (Grid, RouteSpec, search, shortcut, fillet, sample_path, Line3, Arc3, unit, OFFS,
                                     clean_polyline, meet, fillet_repair)

T0 = time.time()
H = 75.0
STRUCT_CLEAR = 9.5

# ---------------------------------------------------------------- equipment (placeholders)
def wing_box_local(y, half=(90, 150, 55)):
    """Fit an actuator box in the leading-edge bay at local span y."""
    xfs = K1[0] + (y - K1[1]) / D1[1] * D1[0]
    xs = np.arange(xfs - 600, xfs, 5.0); zs = np.arange(-1900, -800, 5.0)
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    w = W(np.c_[X.ravel(), np.full(X.size, y), Z.ravel()]).reshape(X.shape)
    xle = xs[np.argmax((w < 0).any(axis=1))]
    xc = (xle + xfs) / 2 + 20
    zc = zs[np.argmin(W(np.c_[np.full(len(zs), xc), np.full(len(zs), y), zs]))]
    c = np.array([xc, y, zc]); h = np.array(half, float)
    for _ in range(20):        # shrink until every corner is 15 mm inside the skin and ahead of the spar
        corners = np.array([[c[0] + sx * h[0], c[1] + sy * h[1], c[2] + sz * h[2]] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
        if (W(corners) < -15).all() and (corners[:, 0] < xfs - 25).all(): break
        h *= 0.9
    return c, h, xle, xfs

EQUIP = {}
EQUIP["Avionics rack L (side 1)"] = (np.array([4400., -1200., -1250.]), np.array([6900., -450., -850.]))
EQUIP["Avionics rack R (side 2)"] = (np.array([4400., 450., -1250.]), np.array([6900., 1200., -850.]))
EQUIP["Elevator-THS actuator (tail)"] = (np.array([L - 3700., -300., 450.]), np.array([L - 2900., 300., 1050.]))
sc, sh, sxle, sxfs = wing_box_local(9300.0)
pc, ph, _, pxfs = wing_box_local(5750.0, half=(40, 40, 40))
WING_EQUIP_LOCAL = {"Slat actuator": (sc, sh), "Pylon power connector": (pc, ph)}

def equip_sdf(p):
    p = np.atleast_2d(p)
    d = np.full(len(p), 1e4)
    for lo, hi in EQUIP.values():
        d = np.minimum(d, box_sdf(p, lo, hi))
    q = to_wing_local(p)
    for c, h in WING_EQUIP_LOCAL.values():
        d = np.minimum(d, box_sdf(q, c - h, c + h))
    return d

CARGO = [(np.array([7100., -1300., -1900.]), np.array([13900., 1300., -870.])),
         (np.array([19000., -1300., -1900.]), np.array([L - 9000., 1300., -870.]))]
FLOOR_TOP, DADO_TOP = -600.0, -100.0

# ---------------------------------------------------------------- penetrations (aft pressure bulkhead, x = 31,000)
BHD = L - 6500.0
WINDOWS = {"EFCS-1": (-600., 450.), "EFCS-2": (600., 450.), "HYD-GREEN": (-420., -300.),
           "HYD-BLUE": (0., -300.), "HYD-YELLOW": (420., -300.)}

def base_clearance(p, kind, windows, with_equip=True):
    """Distance the route centerline has to spare (before subtracting the tube radius)."""
    p = np.atleast_2d(p)
    F = fuselage(p)
    dom = np.minimum(F, wing_le_domain(p))                     # inside fuselage or wing leading-edge bay
    parts = [-dom, structure(p, windows), KO(p, outside=1e4)] + ([equip_sdf(p)] if with_equip else [])
    parts += [box_sdf(p, lo, hi) for lo, hi in CARGO]
    z = p[:, 2]
    if kind == "tech":                                          # under floor + sidewall strip below the dado
        x = p[:, 0]
        in_cabin = np.maximum(1800.0 - x, x - (L - 8000.0))          # pressurized passenger zone only
        cabin = np.maximum.reduce([F + 350.0, FLOOR_TOP - z, in_cabin])
        above_dado = np.maximum.reduce([F + 0.0, DADO_TOP - z, in_cabin])
        parts += [cabin, above_dado]
    else:                                                        # cabin systems: crown strip above the ceiling
        strip = np.maximum(1350.0 - z, -(F + 350.0))
        parts += [-strip]
    return np.minimum.reduce(parts)

# ---------------------------------------------------------------- routes
def conn(p, d, L=300.0): return (np.asarray(p, float), unit(d), L)
def window(name, r):
    y, z = WINDOWS[name]
    return ("window", np.array([BHD, y, z]), np.array([1.0, 0, 0]), 300.0, r)

def wing_conn(local_pt, local_dir, side, L=250.0):
    p = to_wing_global([local_pt], side)[0]
    d = to_wing_global([np.asarray(local_pt) + local_dir], side)[0] - p
    return conn(p, d, L)

slat_conn_local = sc + np.array([0.0, -sh[1] - 20.0, 0.0])
pyl_conn_local = pc + np.array([0.0, -ph[1] - 20.0, 0.0])
crown_z = 1975 - 100 - 200.0
ORANGE, PURPLE, RED, CYAN = (1.0, 0.5, 0.0), (0.55, 0.25, 0.85), (0.9, 0.1, 0.1), (0.0, 0.8, 0.85)
GREEN, BLUE, YELLOW = (0.1, 0.7, 0.2), (0.15, 0.35, 0.95), (1.0, 0.85, 0.0)

def root_pass(x, side, r_center=1925.0, theta_deg=126.0, L=400.0, alpha_deg=45.0):
    """Straight pass-through of the fuselage wall at the wing root, between frames FR26/FR27 and two stringers.
    Oblique: alpha_deg between the fuselage axis (+x, aft) and radially outward, so a sidewall run turns into it."""
    th, a = math.radians(theta_deg), math.radians(alpha_deg)
    rad = np.array([0.0, side * math.sin(th), math.cos(th)])          # side -1 = left (y < 0)
    d = math.cos(a) * np.array([1.0, 0, 0]) + math.sin(a) * rad
    p = np.array([x, 0.0, 0.0]) + r_center * rad
    return ("window", p, d, L, 0.0)

def wire_specs():
    S = []
    for s, nm, col in ((-1, "1", ORANGE), (1, "2", PURPLE)):
        y = s
        S.append(RouteSpec(f"EFCS-{nm}", f"side {nm} flight controls (route {6+int(nm)}M with {nm}M)", col, 25.0, 250.0, [
            conn([4997, y * 1220, -950], [0, y, 0]), window(f"EFCS-{nm}", 12.5), conn([L - 3720, y * 150, 900], [-1, 0, 0])]))
        S.append(RouteSpec(f"WING-{nm}", f"side {nm} wing harness to slat actuator", col, 20.0, 200.0, [
            conn([5530, y * 1220, -1050], [0, y, 0]), root_pass(14460.0, s, theta_deg=126.0, L=300.0, alpha_deg=60.0), wing_conn(slat_conn_local, -D1 / np.linalg.norm(D1), s)]))
        S.append(RouteSpec(f"FEEDER-{nm}", f"generator {nm} power feeder (P route)", RED, 30.0, 300.0, [
            wing_conn(pyl_conn_local, -D1 / np.linalg.norm(D1), s), root_pass(14700.0, s, theta_deg=126.0, L=-300.0, alpha_deg=60.0), conn([6063, y * 1220, -1150], [0, y, 0])]))
    S.append(RouteSpec("CABIN", "cabin systems (commercial, segregated from technical routes)", CYAN, 20.0, 200.0, [
        conn([4600, 300, crown_z], [1, 0, 0]), conn([L - 8000, 300, crown_z], [-1, 0, 0])]))
    return S

def hyd_specs():
    return [RouteSpec("HYD-GREEN", "green hydraulic, MLG bay to elevator/THS actuator", GREEN, 19.0, 60.0, [
                conn([18800, -1550, -900], [1, 0, 0]), window("HYD-GREEN", 9.5), conn([L - 3720, -200, 560], [-1, 0, 0])]),
            RouteSpec("HYD-YELLOW", "yellow hydraulic, MLG bay to elevator/THS actuator", YELLOW, 19.0, 60.0, [
                conn([18800, 1550, -900], [1, 0, 0]), window("HYD-YELLOW", 9.5), conn([L - 3720, 200, 560], [-1, 0, 0])]),
            RouteSpec("HYD-BLUE", "blue hydraulic, cockpit to elevator/THS actuator", BLUE, 19.0, 60.0, [
                conn([3300, -450, -1000], [1, 0, 0]), window("HYD-BLUE", 9.5), conn([L - 3720, 0, 560], [-1, 0, 0])])]

ALL = wire_specs() + hyd_specs()
WIN_R = {sp.name: sp.diameter / 2 + STRUCT_CLEAR + 6.0 for sp in ALL}
WIN_LIST = [(WINDOWS[n][0], WINDOWS[n][1], WIN_R[n], BHD) for n in WINDOWS]

# ---------------------------------------------------------------- grids
def make_grid(kind):
    xs = np.arange(-100, L + 200 + 1, H); ys = np.arange(-9900, 9900 + 1, H); zs = np.arange(-2100, 2100 + 1, H)
    shape = (len(xs), len(ys), len(zs))
    clear = np.full(shape, np.nan, np.float32)
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    cand = (np.abs(Y) <= 2100)
    if kind == "tech":
        cand |= (X >= 12500) & (X <= 21500) & (Z <= 0)
        cand &= (Z <= 0) | (X > L - 9500)          # cabin above the dado is never used by technical routes
    else:
        cand &= (Z >= 1000)
    idx = np.argwhere(cand)
    pts = np.c_[xs[idx[:, 0]], ys[idx[:, 1]], zs[idx[:, 2]]]
    vals = np.empty(len(pts), np.float32)
    for i in range(0, len(pts), 400000):
        vals[i:i + 400000] = base_clearance(pts[i:i + 400000], kind, WIN_LIST)
    clear[tuple(idx.T)] = vals
    cpos = -np.ones(shape, np.int32); cpos[tuple(idx.T)] = np.arange(len(idx), dtype=np.int32)
    emid = {}
    for off in [o for o in OFFS if tuple(o) > (0, 0, 0)]:
        m = pts + 0.5 * H * off
        e = np.empty(len(m), np.float32)
        for i in range(0, len(m), 400000):
            e[i:i + 400000] = base_clearance(m[i:i + 400000], kind, WIN_LIST)
        emid[tuple(off)] = e
    return Grid(np.array([xs[0], ys[0], zs[0]]), H, shape, clear, cpos, emid), pts, vals

# ---------------------------------------------------------------- costs
def cost_fn(spec, wires_tree, wires_z):
    side = -1 if spec.name.endswith("-1") or spec.name in ("HYD-GREEN", "HYD-BLUE") else (1 if spec.name.endswith("-2") or spec.name == "HYD-YELLOW" else 0)
    hyd = spec.name.startswith("HYD")
    def f(c):
        w = np.ones(len(c))
        if side:
            t = side * -c[:, 1]                               # > 0 on the wrong side
            w += 2.0 / (1 + np.exp(-(t + 250.0) / 120.0))
        if spec.name != "CABIN":
            F = fuselage(c)
            w += 0.4 * np.clip((-F - 160.0) / 900.0, 0, 1)        # stay near the sidewall / lower lobe skin
        if hyd and wires_tree is not None:
            d, i = wires_tree.query(c, distance_upper_bound=400.0)
            near = np.isfinite(d)
            above = np.zeros(len(c), bool); above[near] = c[near, 2] > wires_z[i[near]] - 40.0
            w += np.where(near & above, 12.0, 0.0) + np.where(np.isfinite(d) & (d < 150 + 30), 1.0, 0.0)
        return w
    return f

# ---------------------------------------------------------------- one route
def clearance_at(p, kind, extra, ends=()):
    v = base_clearance(p, kind, WIN_LIST)
    for e in ends:                               # the connector mates with its own box: ignore boxes within 60 mm
        m = np.linalg.norm(p - e, axis=1) < 60.0
        if m.any(): v[m] = base_clearance(p[m], kind, WIN_LIST, with_equip=False)
    for tree, rad in extra:
        d, _ = tree.query(p)
        v = np.minimum(v, d - rad)
    return v

def route(spec, grid, kind, extra):
    r = spec.diameter / 2
    need = r + STRUCT_CLEAR
    g = Grid(grid.o, grid.h, grid.shape, grid.clear.copy(), grid.cpos, grid.emid)
    if extra:                                    # earlier routes are obstacles too
        idx = np.argwhere(~np.isnan(g.clear)); c = g.o + g.h * idx
        v = g.clear[tuple(idx.T)]
        for tree, rad in extra:
            d, _ = tree.query(c, distance_upper_bound=rad + need + 3 * H)
            v = np.minimum(v, np.where(np.isfinite(d), d - rad, 1e4))
        g.clear[tuple(idx.T)] = v
    # waypoint chain -> fixed straight pieces + search legs
    chain = []
    for w in spec.waypoints:
        if isinstance(w[0], str) and w[0] == "window":
            _, p, d, L, _ = w
            chain.append(("fixed", [p - d * L / 2, p + d * L / 2]))
        else:
            p, d, L = w
            chain.append(("end", [p, p + d * L]))
    verts = []
    conns = [w[0] for w in spec.waypoints if not (isinstance(w[0], str) and w[0] == "window")]
    bad = []                                     # no-shortcut zones around validation failures
    def ok_seg(a, b, margin):
        if bad and np.linalg.norm(b - a) > 1.8 * H:
            ab = b - a; L2 = float(ab @ ab)
            for z in bad:
                t = np.clip((z - a) @ ab / L2, 0, 1)
                if np.linalg.norm(a + t * ab - z) < 400.0: return False
        n = max(2, int(np.linalg.norm(b - a) / 15.0) + 1)
        q = a + np.linspace(0, 1, n)[:, None] * (b - a)
        return bool((clearance_at(q, kind, extra, conns) >= need + margin).all())
    legs = []
    for i in range(len(chain) - 1):
        a = chain[i][1][-1] if chain[i][0] != "end" or i == 0 else chain[i][1][0]
        b = chain[i + 1][1][0] if chain[i + 1][0] == "fixed" else chain[i + 1][1][1]
        legs.append((a, b, search(g, need + 12.0, spec.cost, a, b)))
    best, why = None, []
    for margin in (25.0, 50.0, 90.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0):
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
            verts, prot = clean_polyline(verts, prot)
            segs = fillet_repair(verts, prot, spec.bend_radius, lambda u, v: ok_seg(u, v, 0.0))
            q = sample_path(segs, 10.0)
            cl = clearance_at(q, kind, extra, conns)
            ends = (np.linalg.norm(q - q[0], axis=1) < 40) | (np.linalg.norm(q - q[-1], axis=1) < 40)
            worst = float(cl[~ends].min())
            if worst >= need - 1e-6:
                best = (segs, q, worst); break
            k = int(np.argmin(np.where(ends, np.inf, cl)))
            pk = q[k:k + 1]
            comp = {"structure": float(structure(pk, WIN_LIST)[0]), "keepout": float(KO(pk, outside=1e4)[0]),
                    "equip": float(equip_sdf(pk)[0]), "base": float(base_clearance(pk, kind, WIN_LIST)[0]),
                    "routes": [round(float(t.query(pk)[0][0] - rd), 1) for t, rd in extra]}
            why.append(f"margin {margin}: clearance {worst - r:.1f} mm at {np.round(pk[0]).tolist()} {comp}")
            if margin == 0.0: bad.append(pk[0].copy())
        except ValueError as e:
            why.append(f"margin {margin}: {e}")
    if best is None:
        raise RuntimeError(f"{spec.name}: no accepted path ({'; '.join(why)})")
    segs, q, worst = best
    arcs = [s for s in segs if isinstance(s, Arc3)]
    length = sum(s.length for s in segs)
    # clamps: at every frame the route passes (frames carry the clamps), plus extra points so no gap > 600 mm
    s_along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    clamp_s = [s_along[i] for i in range(1, len(q)) if np.any((q[i - 1, 0] - FRAME_X) * (q[i, 0] - FRAME_X) <= 0)]
    clamp_s = sorted(set([0.0] + clamp_s + [s_along[-1]]))
    filled = [clamp_s[0]]
    for s in clamp_s[1:]:
        while s - filled[-1] > 600.0: filled.append(filled[-1] + 600.0)
        filled.append(s)
    clamps = [q[np.searchsorted(s_along, s).clip(0, len(q) - 1)].tolist() for s in filled]
    spec.result = {"length_mm": round(length, 1), "min_clearance_to_structure_mm": round(worst - r, 1),
                   "min_bend_radius_mm": min([a.r for a in arcs], default=None), "arcs": len(arcs),
                   "vertices": len(verts), "attempts": why, "clamps": clamps,
                   "max_clamp_spacing_mm": round(float(np.max(np.diff(filled))), 1) if len(filled) > 1 else 0.0}
    return segs, q

def polyline_points(segs):
    pts = [segs[0].a]
    for s in segs:
        if isinstance(s, Line3): pts.append(s.b)
        else: pts += list(s.sample(1e9)[1:])          # arcs at 5 deg steps
    return np.array(pts)

def main():
    out = {"equipment": {k: {"lo": v[0].tolist(), "hi": v[1].tolist()} for k, v in EQUIP.items()},
           "wing_equipment_local": {k: {"center": c.tolist(), "half": h.tolist()} for k, (c, h) in WING_EQUIP_LOCAL.items()},
           "bulkhead_windows": {k: {"x": BHD, "y": v[0], "z": v[1], "r": WIN_R[k]} for k, v in WINDOWS.items()},
           "routes": []}
    grids = {}
    done = []                                    # (name, is_hyd, radius, dense samples)
    for spec in ALL:
        kind = "cabin" if spec.name == "CABIN" else "tech"
        hyd = spec.name.startswith("HYD")
        if kind not in grids:
            t = time.time(); grids[kind] = make_grid(kind)[0]; print(f"grid {kind}: {time.time() - t:.0f} s", flush=True)
        wires = [d for d in done if not d[1]]
        tree = cKDTree(np.vstack([d[3] for d in wires])) if (hyd and wires) else None
        wires_z = np.vstack([d[3] for d in wires])[:, 2] if tree is not None else None
        spec.cost = cost_fn(spec, tree, wires_z)
        # earlier routes as obstacles: surface gap 20 mm between like routes, 50 mm wiring <-> hydraulics
        extra = [(cKDTree(d[3]), d[2] + (50.0 if d[1] != hyd else 20.0) - STRUCT_CLEAR) for d in done]
        t = time.time()
        segs, q = route(spec, grids[kind], kind, extra)
        done.append((spec.name, hyd, spec.diameter / 2, q))
        pts = polyline_points(segs)
        rec = {"name": spec.name, "system": spec.system, "color": spec.color, "diameter_mm": spec.diameter,
               "bend_radius_mm": spec.bend_radius, "points": np.round(pts, 2).tolist(), **spec.result}
        out["routes"].append(rec)
        print(f"{spec.name:11s} {rec['length_mm']/1000:6.2f} m  clr {rec['min_clearance_to_structure_mm']:6.1f}  "
              f"bend {rec['min_bend_radius_mm']}  arcs {rec['arcs']}  clamps {len(rec['clamps'])} (max gap {rec['max_clamp_spacing_mm']})  "
              f"{time.time() - t:.0f} s", flush=True)
    # separations (surface to surface, dense samples)
    D = {d[0]: d for d in done}
    def gap(a, b):
        return float(cKDTree(D[b][3]).query(D[a][3])[0].min()) - D[a][2] - D[b][2]
    sep = {}
    for a, b in [("EFCS-1", "EFCS-2"), ("WING-1", "WING-2"), ("FEEDER-1", "FEEDER-2")]:
        sep[f"{a} | {b}"] = round(gap(a, b), 0)
    for h in ("HYD-BLUE", "HYD-GREEN", "HYD-YELLOW"):
        sep[f"{h} | nearest wiring"] = round(min(gap(h, w) for w in D if not D[w][1]), 0)
    # wiring above hydraulics: where a hydraulic line is within 300 mm of wiring, is it below it?
    hyd_pts = np.vstack([D[n][3] for n in D if D[n][1]]); wire_pts = np.vstack([D[n][3] for n in D if not D[n][1]])
    d, i = cKDTree(wire_pts).query(hyd_pts, distance_upper_bound=300.0)
    near = np.isfinite(d)
    out["hydraulics_above_wiring_samples"] = int(np.sum(hyd_pts[near, 2] > wire_pts[i[near], 2]))
    out["hydraulics_near_wiring_samples"] = int(near.sum())
    out["separations_surface_mm"] = sep
    out["runtime_s"] = round(time.time() - T0, 1)
    out["params"] = {"L": L}
    json.dump(out, open(os.environ.get("HARNESS_OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "routes.json")), "w"), indent=1)
    print("separations:", json.dumps(sep))
    print("done", out["runtime_s"], "s")

if __name__ == "__main__":
    main()
