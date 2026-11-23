"""Route every system of the aircraft for one parameter set and write systems_<tag>.json + reports.

    python systems/run.py                      # baseline L = 37,500 mm, economy pitch 787 mm
    python systems/run.py --L 39500            # fuselage +2,000 mm: cabin, structure and every route regenerate
    python systems/run.py --pitch 762 --only TECH-1,CABIN-L
"""
from __future__ import annotations
import argparse, json, math, sys, time, traceback
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from aircraft import Aircraft, Params
from catalog import Catalog, bundle, WIRES, GAP
from engine import World, Obstacles, route_one, STRUCT

ORDER = ["TECH-", "WING-LE-", "FEEDER-", "WING-TE-", "FDR-APU", "ECS-", "WASTE-", "CABIN-", "IFE-", "GALLEY-FDR",
         "EXT-PWR", "HYD-G", "HYD-Y", "HYD-B", "FUEL-", "WATER-", "OXY-", "PITOT-"]


def prio(r):
    if r["kind"] == "branch":
        return (1, 0)
    for i, p in enumerate(ORDER):
        if r["name"].startswith(p):
            return (0, i)
    return (0, 99)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--L", type=float, default=37500.0)
    ap.add_argument("--pitch", type=float, default=787.0)
    ap.add_argument("--only", default="")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    t0 = time.time()
    P = Params(L=a.L, seat_pitch=a.pitch)
    tag = a.tag or f"L{int(a.L)}_p{int(a.pitch)}"
    logf = open(HERE / "out" / f"log_{tag}.txt", "w")

    def log(*s):
        msg = " ".join(str(x) for x in s)
        print(msg, flush=True); logf.write(msg + "\n"); logf.flush()

    ac = Aircraft(P)
    cat = Catalog(ac)
    routes = cat.size()
    for r in routes:
        r["children"] = [c["name"] for c in routes if c.get("parent") == r["name"]]
    log(f"aircraft {json.dumps(ac.summary())}")
    log(f"catalog: {len(routes)} routes ({sum(r['kind'] == 'trunk' for r in routes)} trunks)")
    world = World(ac, log)
    t_world = time.time() - t0
    only = set(a.only.split(",")) if a.only else None
    byname = {r["name"]: r for r in routes}
    todo = sorted([r for r in routes if not only or r["name"] in only or (r["parent"] in only)],
                  key=lambda r: prio(r))
    import copy
    base_zones = {r["name"]: list(r["zones"]) for r in routes}

    def one_pass(order_names, passno):
        for r in routes:
            for k in ("dense", "points", "result", "clamp_pts", "tap_index", "tap_s", "d_profile"):
                r.pop(k, None)
            r["zones"] = list(base_zones[r["name"]])
        obst = Obstacles()
        # connector access zones are reserved before anything is routed (the lead of every connector)
        for r in routes:
            for wp in r["waypoints"]:
                if wp[0] == "conn":
                    _, p, d, Ld = wp
                    Ld = max(Ld, r["bend"] * (2.0 if r["cls"] == "air" and r["dia"] >= 50 else 1.0) + 10.0)
                    n = max(2, int(Ld / 20.0) + 1)
                    pts = np.asarray(p) + np.linspace(0, 1, n)[:, None] * np.asarray(d) * Ld
                    obst.add("rsv:" + r["name"], r["cls"], pts, r["dia"] / 2)
        done, failed = [], []
        for nm in order_names:
            r = byname[nm]
            if r["parent"] and "dense" not in byname.get(r["parent"], {}):
                failed.append((r["name"], "parent not routed")); continue
            if r["parent"]:
                r["zones"] = sorted(set(r["zones"]) | set(byname[r["parent"]]["zones"]))
                r["parent_r"] = byname[r["parent"]]["dia"] / 2
            t = time.time()
            try:
                route_one(world, r, obst, log, parent_q=byname[r["parent"]]["dense"] if r["parent"] else None)
            except Exception as e:
                failed.append((r["name"], str(e)[:300])); log(f"FAIL {r['name']}: {str(e)[:300]}")
                continue
            obst.add(r["name"], r["cls"], r["dense"], r["dia"] / 2)          # every 5 mm sample
            done.append(r)
            res = r["result"]
            log(f"{r['name']:18s} {r['cls']:5s} D{r['dia']:5.1f} {res['length_mm'] / 1000:6.2f} m  clr {res['min_struct_clear_mm']:6.1f}  "
                f"bend {res['min_bend_mm']}  clamps {res['clamps']}  {time.time() - t:5.1f} s")
        log(f"pass {passno}: {len(done)} / {len(order_names)} routed")
        return done, failed, {r["name"]: copy.deepcopy({k: r[k] for k in ("dense", "points", "result", "clamp_pts", "tap_index", "zones", "parent_r") if k in r}) for r in done}

    order = [r["name"] for r in todo]
    best = None
    promoted = []
    for passno in range(1, 4):
        done, failed, snap = one_pass(order, passno)
        if best is None or len(done) > len(best[0]):
            best = (list(done), list(failed), snap, list(order))
        roots = [f for f, why in failed if why != "parent not routed"]
        if not roots:
            break
        # negotiated ordering: failed roots move ahead of the routes they lost to
        promoted = [n for n in promoted if n not in roots] + roots
        trunks = [n for n in order if byname[n]["kind"] == "trunk"]
        branches = [n for n in order if byname[n]["kind"] == "branch"]
        pt = [n for n in promoted if byname[n]["kind"] == "trunk"]; pb = [n for n in promoted if byname[n]["kind"] == "branch"]
        order = pt + [n for n in trunks if n not in pt] + pb + [n for n in branches if n not in pb]
    done, failed, snap, order = best
    for r in routes:
        for k in ("dense", "points", "result", "clamp_pts", "tap_index", "tap_s", "d_profile"):
            r.pop(k, None)
        if r["name"] in snap:
            r.update(copy.deepcopy(snap[r["name"]]))
    done = [byname[r["name"]] for r in done]
    log(f"best pass: {len(done)} routed")
    t_route = time.time() - t0 - t_world
    # ---------------- trunk diameter profiles (circuits peel off at the taps)
    kids = {}
    for r in done:
        if r["parent"]: kids.setdefault(r["parent"], []).append(r)
    for r in done:
        if r.get("fluid") or r["kind"] != "trunk":
            continue
        q = r["dense"]; s_al = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
        own = list(r["wires"]) + (WIRES[r["wire_key"]] if r.get("wire_key") else [])
        taps = sorted([(s_al[min(k["tap_index"], len(s_al) - 1)], k["wires"]) for k in kids.get(r["name"], [])], key=lambda t: t[0])
        prof = []
        for i, (st, _) in enumerate([(0.0, None)] + taps):
            ws = own + [w for (sv, wl) in taps if sv >= st + 1e-6 for w in wl]
            if i == 0: ws = own + [w for (sv, wl) in taps for w in wl]
            if r["name"].startswith("IFE-"):
                nk = 1 + sum(1 for (sv, wl) in taps if (i == 0 or sv >= st + 1e-6))
                ws = [(2 * math.ceil(nk / 4), "CAT6A"), (3 * math.ceil(nk / 4), 12)]
            prof.append((round(float(st), 1), round(bundle(ws)[0], 1)))
        r["d_profile"] = prof
        for k in kids.get(r["name"], []):
            k["tap_s"] = float(s_al[min(k["tap_index"], len(s_al) - 1)])
    # ---------------- wire list, mass
    wire_m, wire_kg, circuits = 0.0, 0.0, 0
    from catalog import AWG
    for r in done:
        if r.get("fluid"): continue
        Lr = r["result"]["length_mm"] / 1000.0
        if r["kind"] == "branch":
            Lw = (r.get("tap_s", 0.0) / 1000.0 + Lr) * 1.08 + 0.5
            ws = r["wires"]
        else:
            Lw = Lr * 1.08 + 0.5
            ws = list(r["wires"]) + (WIRES[r["wire_key"]] if r.get("wire_key") else [])
        for n, g in ws:
            wire_m += n * Lw; wire_kg += n * Lw * AWG[g][1] / 1000.0 * 1.15; circuits += n
    # ---------------- separation audit (surface gaps by class, all route pairs)
    viol, pairs = [], {}
    samples = [(r["name"], r["cls"], r["dense"][::2], r["dia"] / 2, r) for r in done]
    trees = [cKDTree(s[2]) for s in samples]
    related = lambda a, b: a["parent"] == b["name"] or b["parent"] == a["name"] or (a["parent"] and a["parent"] == b["parent"])
    for i, (na, ca, qa, ra, A) in enumerate(samples):
        for j in range(i + 1, len(samples)):
            nb, cb, qb, rb, B = samples[j]
            gap_req = GAP[(ca, cb)]
            d, k = trees[j].query(qa, distance_upper_bound=ra + rb + gap_req + 1)
            m = np.isfinite(d)
            if not m.any(): continue
            g = d[m] - ra - rb
            pts = qa[m]
            pb = qb[np.minimum(k[m], len(qb) - 1)]
            # connector mating zones (60 mm at each end, as in routing) are not separation checks
            mate = np.zeros(len(pts), bool)
            for e in (A["dense"][0], A["dense"][-1]):
                mate |= np.linalg.norm(pts - e, axis=1) < 60.0 + ra
            for e in (B["dense"][0], B["dense"][-1]):
                mate |= np.linalg.norm(pb - e, axis=1) < 60.0 + rb
            g = np.where(mate, 1e4, g)
            # ignore shared ends (same equipment) and parent/child near the tap
            shared = set(A.get("ends", [])) & set(B.get("ends", []))
            keep = np.ones(len(pts), bool)
            if shared or related(A, B):
                ends = [A["dense"][0], A["dense"][-1], B["dense"][0], B["dense"][-1]]
                if A.get("tap_index") is not None: ends.append(A["dense"][0])
                for e in ends:
                    keep &= np.linalg.norm(pts - e, axis=1) > 400.0
                if related(A, B):
                    keep &= False if (A["parent"] == B["name"] or B["parent"] == A["name"]) else keep
            if keep.any() and g[keep].min() < gap_req - 1.0:
                viol.append((na, nb, round(float(g[keep].min()), 1), gap_req))
    def sep(a, b):
        if a not in byname or b not in byname or "dense" not in byname[a] or "dense" not in byname[b]: return None
        A, B = byname[a], byname[b]
        return round(float(cKDTree(B["dense"]).query(A["dense"])[0].min() - A["dia"] / 2 - B["dia"] / 2), 0)
    for a_, b_ in (("TECH-1", "TECH-2"), ("WING-TE-1", "FEEDER-1"), ("CABIN-L", "CABIN-R"), ("IFE-L", "IFE-R"),
                   ("FEEDER-1", "FEEDER-2"), ("HYD-G", "HYD-Y"), ("HYD-G", "HYD-B"), ("HYD-Y", "HYD-B")):
        pairs[f"{a_} | {b_}"] = sep(a_, b_)
    # wiring above fluid lines where they run within 300 mm
    wires = [r for r in done if r["cls"] in ("sig", "pwr")]; fl = [r for r in done if r["cls"] == "fluid"]
    above = near = 0
    if wires and fl:
        Wp = np.vstack([r["dense"][::3] for r in wires]); Fp = np.vstack([r["dense"][::3] for r in fl])
        d, i = cKDTree(Wp).query(Fp, distance_upper_bound=300.0)
        m = np.isfinite(d); near = int(m.sum()); above = int((Fp[m, 2] < Wp[i[m], 2]).sum())
    tot_len = sum(r["result"]["length_mm"] for r in done) / 1000.0
    clamps = sum(r["result"]["clamps"] for r in done)
    grommets = len(ac.bhd_windows) + 2 * 2 + 4 * 2 + sum(1 for r in done if r["name"].startswith("SEB-") or r["name"].startswith("IFE-"))
    structure_parts = len(ac.FRAME_X) + 40 + len(ac.BEAM_X) + 2 + 2 * 25 + 4 + 2
    interior = len(ac.items)
    seats = ac.seats
    summary = dict(tag=tag, params=dict(L=P.L, seat_pitch=P.seat_pitch, biz_rows=P.biz_rows), aircraft=ac.summary(),
                   routes_total=len(routes), routes_ok=len(done), routes_failed=len(failed), failed=failed,
                   trunks=sum(r["kind"] == "trunk" for r in done), branches=sum(r["kind"] == "branch" for r in done),
                   total_length_m=round(tot_len, 1), clamps=clamps, connectors=2 * len(done), grommets=grommets,
                   wire_length_km=round(wire_m / 1000.0, 2), wire_mass_kg=round(wire_kg, 1), circuits=circuits,
                   min_struct_clear_mm=min(r["result"]["min_struct_clear_mm"] for r in done) if done else None,
                   max_clamp_gap_mm=max(r["result"]["max_clamp_gap_mm"] for r in done) if done else None,
                   separations_mm=pairs, separation_violations=viol, fluid_below_wiring=f"{above}/{near}",
                   parts=dict(structure=structure_parts, interior_and_equipment=interior, harnesses_lines_ducts=len(done),
                              clamps=clamps, connectors=2 * len(done), grommets=grommets,
                              total=structure_parts + interior + len(done) + clamps + 2 * len(done) + grommets),
                   runtime_s=dict(world=round(t_world, 1), routing=round(t_route, 1), total=round(time.time() - t0, 1)))
    out = dict(summary=summary, items=ac.items, doors=ac.doors, windows=ac.windows.tolist(),
               bhd_windows=[list(map(float, w)) for w in ac.bhd_windows], wing_equ={k: [c.tolist(), h.tolist(), b] for k, (c, h, b) in ac.wing_equ.items()},
               routes=[dict(name=r["name"], kind=r["kind"], parent=r["parent"], ata=r["ata"], system=r["system"], cls=r["cls"],
                            color=r["color"], dia=r["dia"], bend=r["bend"], zones=r["zones"], side=r["side"],
                            n_wires=r.get("n_wires"), kg_per_m=r.get("kg_per_m"), d_profile=r.get("d_profile"),
                            tap_s=r.get("tap_s"), consumer=r.get("consumer"), points=r["points"].tolist(),
                            clamp_pts=np.round(r["clamp_pts"], 1).tolist(), **r["result"]) for r in done])
    json.dump(out, open(HERE / "out" / f"systems_{tag}.json", "w"))
    log(json.dumps(summary, indent=1, default=str))


if __name__ == "__main__":
    (HERE / "out").mkdir(exist_ok=True)
    main()
