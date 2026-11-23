"""Independent re-check of a routed state, from the saved polylines only (not the router's own samples).

- clearance to structure + zone boundaries at 5 mm sampling (exact distance functions)
- bend radius: circumradius of consecutive polyline vertices on the arcs
- pairwise surface gaps against the class table, 5 mm sampling (connector mating zones and parent/child taps excluded)
- clamp spacing, end points on their connectors
Writes systems/out/check_<tag>.json and the centreline samples for the nTop check (check_points_<tag>.csv).
"""
import json, math, sys
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from aircraft import Aircraft, Params
from catalog import Catalog, GAP
from engine import zone_union, STRUCT


def dense(pts, step):
    pts = np.asarray(pts, float); out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(1, int(math.ceil(np.linalg.norm(b - a) / step)))
        out += [a + (b - a) * k / n for k in range(1, n + 1)]
    return np.array(out)


def main(tag="L37500_p787"):
    S = json.load(open(HERE / "out" / f"systems_{tag}.json"))
    P = S["summary"]["params"]
    ac = Aircraft(Params(L=P["L"], seat_pitch=P["seat_pitch"], biz_rows=P["biz_rows"]))
    cat = Catalog(ac); spec = {r["name"]: r for r in cat.size()}
    R = S["routes"]
    res, worst = {}, []
    samples = {}
    for r in R:
        sp = spec[r["name"]]
        q = dense(r["points"], 5.0)
        rad = r["dia"] / 2
        ends = [q[0], q[-1]]
        m = np.ones(len(q), bool)
        for e in ends:
            m &= np.linalg.norm(q - e, axis=1) > 60.0 + rad
        F = ac.fus(q); ql = ac.to_wing_local(q)
        geom = ac.geom(q, F, exclude=set(sp.get("ends", [])))
        zone = zone_union(ac, r["zones"], q[:, 0], q[:, 1], q[:, 2], F, ac.wle(q, ql), ac.wte(q, ql))
        cl = np.minimum(geom, zone) - rad
        if r["parent"]:
            m &= np.linalg.norm(q - q[0], axis=1) > rad + spec[r["parent"]]["dia"] / 2 + 20
        mincl = float(cl[m].min()) if m.any() else None
        # bend radius from consecutive vertices (arcs are sampled every 5 degrees)
        # bend radius: circumradius of vertices k apart (k = 2, 3) along each arc. Points sampled from one arc give its
        # radius exactly; triples that straddle a tangent line give a larger value, never a smaller one. Wider spacing
        # keeps the 0.01 mm rounding of the stored points out of the result.
        P3 = np.asarray(r["points"], float); rmin = None
        for k in (2, 3):
            for i in range(k, len(P3) - k):
                a, b, c = P3[i - k], P3[i], P3[i + k]
                ab, bc, ca = np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c)
                if min(ab, bc) < 6.0: continue
                area = np.linalg.norm(np.cross(b - a, c - a)) / 2
                if area < 1e-3: continue
                Rc = ab * bc * ca / (4 * area)
                rmin = Rc if rmin is None else min(rmin, Rc)
        # end points on the connectors (connector point + lead)
        wp = [w for w in sp["waypoints"] if w[0] == "conn"]
        conn_err = []
        for w in wp:
            p = np.asarray(w[1]); conn_err.append(float(min(np.linalg.norm(P3[0] - p), np.linalg.norm(P3[-1] - p))))
        cp = np.asarray(r["clamp_pts"])
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(cp, axis=0), axis=1))] if len(cp) > 1 else np.zeros(1)
        res[r["name"]] = dict(cls=r["cls"], dia=r["dia"], min_clear_mm=None if mincl is None else round(mincl, 1),
                              ok_clear=mincl is None or mincl >= STRUCT - 0.5,
                              min_bend_mm=None if rmin is None else round(rmin, 1), bend_rule=r["bend"],
                              ok_bend=rmin is None or rmin >= r["bend"] * 0.98 - 0.05,   # arcs are built at the rule; 2 % covers point rounding
                              max_clamp_gap_mm=round(float(np.diff(s).max()), 1) if len(s) > 1 else 0.0,
                              ok_clamps=(len(s) < 2) or float(np.diff(s).max()) <= 610.0 + 25.0,
                              conn_error_mm=round(max(conn_err), 1) if conn_err else 0.0, ok_conn=(not conn_err) or max(conn_err) < 1.0)
        samples[r["name"]] = (q, rad, r)
    # pairwise separation at 5 mm
    names = list(samples); trees = {n: cKDTree(samples[n][0]) for n in names}
    viol = []
    for i, a in enumerate(names):
        qa, ra, A = samples[a]
        for b in names[i + 1:]:
            qb, rb, B = samples[b]
            if A["parent"] == b or B["parent"] == a:
                continue
            need = GAP[(A["cls"], B["cls"])]
            d, k = trees[b].query(qa, distance_upper_bound=ra + rb + need)
            mk = np.isfinite(d)
            if not mk.any(): continue
            pa, pb, g = qa[mk], qb[k[mk]], d[mk] - ra - rb
            mate = np.zeros(len(pa), bool)
            for e in (qa[0], qa[-1]): mate |= np.linalg.norm(pa - e, axis=1) < 60 + ra
            for e in (qb[0], qb[-1]): mate |= np.linalg.norm(pb - e, axis=1) < 60 + rb
            if A["parent"] and A["parent"] == B["parent"]:
                mate |= np.linalg.norm(pa - qa[0], axis=1) < 300
            g = g[~mate]
            if len(g) and g.min() < need - 0.5:
                viol.append(dict(a=a, b=b, gap_mm=round(float(g.min()), 1), rule_mm=need))
    summ = dict(routes=len(R), clearance_ok=sum(v["ok_clear"] for v in res.values()), bend_ok=sum(v["ok_bend"] for v in res.values()),
                clamps_ok=sum(v["ok_clamps"] for v in res.values()), connectors_ok=sum(v["ok_conn"] for v in res.values()),
                min_clear_mm=min(v["min_clear_mm"] for v in res.values() if v["min_clear_mm"] is not None),
                separation_violations=len(viol), samples=int(sum(len(v[0]) for v in samples.values())))
    out = dict(summary=summ, violations=viol, routes=res,
               failures={k: v for k, v in res.items() if not (v["ok_clear"] and v["ok_bend"] and v["ok_clamps"] and v["ok_conn"])})
    json.dump(out, open(HERE / "out" / f"check_{tag}.json", "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    # centreline samples at 20 mm for the nTop check (name, x, y, z, radius); ends excluded
    with open(HERE / "out" / f"check_points_{tag}.csv", "w") as f:
        for n, (q, rad, r) in samples.items():
            qq = dense(r["points"], 20.0)
            for p in qq:
                if min(np.linalg.norm(p - qq[0]), np.linalg.norm(p - qq[-1])) > 60 + rad:
                    f.write(f"{n},{p[0]:.2f},{p[1]:.2f},{p[2]:.2f},{rad:.2f}\n")
    print(json.dumps(summ, default=lambda o: o.item())); print("violations", viol[:10]); print("failures", list(out["failures"].items())[:10])


if __name__ == "__main__":
    main(*(sys.argv[1:] or []))
