"""Run Command entry point for live harness routing inside the airframe notebook.

    python ntop_route_adapter.py --setup --live <dir>          # once: write the grid point files nTop evaluates
    python ntop_route_adapter.py --live <dir> --params v1 ... v17

Params (from the notebook, mm and deg): L, dihedral, Wing root LE xyz, front spar kink xyz, front spar direction xyz,
rear spar kink xyz, rear spar direction xyz.
Inputs: <live>/export_<field>.csv written by export_point_map (x, y, z in mm; value in metres).
Outputs: <live>/routes/<ROUTE>.csv (x,y,z mm per line) + report.json. Rejected requests delete the old route
files and exit 1, so the notebook never re-imports a stale result.
"""
import argparse, hashlib, json, os, shutil, sys, time
from pathlib import Path
import numpy as np

GRIDS = {   # name: (x0, x1, dx), (y0, y1, dy), (z0, z1, dz) -- z fastest
    "fuselage": ((-100, 41000, 75), (0, 2100, 75), (-2100, 2100, 75)),
    "wing_inner_local": ((13400, 21050, 75), (0, 10050, 75), (-2100, -600, 75)),
    "keepout": ((1500, 25000, 100), (-3600, 3600, 100), (-2700, 0, 100)),
}
NAMES = ["L", "dihedral_deg", "Cx", "Cy", "Cz", "K1x", "K1y", "K1z", "D1x", "D1y", "D1z", "K2x", "K2y", "K2z", "D2x", "D2y", "D2z"]


def axis(a, b, s): return np.arange(a, b + 1e-9, s, dtype=float)


def setup(live):
    live.mkdir(parents=True, exist_ok=True)
    meta = {}
    for name, (gx, gy, gz) in GRIDS.items():
        xs, ys, zs = axis(*gx), axis(*gy), axis(*gz)
        X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
        np.savetxt(live / f"grid_{name}.csv", np.c_[X.ravel(), Y.ravel(), Z.ravel()], fmt="%.1f", delimiter=",")
        meta[name] = {"x0": xs[0], "dx": gx[2], "nx": len(xs), "y0": ys[0], "dy": gy[2], "ny": len(ys),
                      "z0": zs[0], "dz": gz[2], "nz": len(zs), "order": "x,y,z (z fastest)"}
        print(name, X.size, "points")
    json.dump(meta, open(live / "grids_live.json", "w"), indent=1)


def load_exports(live, fields_dir):
    meta = json.load(open(live / "grids_live.json"))
    fields_dir.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1()
    for name, m in meta.items():
        f = live / f"export_{name}.csv"
        vals = np.loadtxt(f, delimiter=",", usecols=3, dtype=np.float64) * 1000.0     # metres -> mm
        # key on values rounded to 0.01 mm: nTop's exports of the same geometry differ in the last digits
        h.update(np.round(vals, 2).tobytes())
        n = m["nx"] * m["ny"] * m["nz"]
        if vals.size != n:
            raise RuntimeError(f"{f.name}: {vals.size} rows, expected {n} (export incomplete?)")
        vals.astype(np.float32).tofile(fields_dir / f"{name}.bin")
    json.dump(meta, open(fields_dir / "grids.json", "w"), indent=1)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", required=True)
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--params", nargs="*")
    a = ap.parse_args()
    live = Path(a.live)
    if a.setup:
        setup(live); return 0
    t0 = time.time()
    routes_dir = live / "routes"; routes_dir.mkdir(parents=True, exist_ok=True)
    for f in routes_dir.glob("*"): f.unlink()                     # never leave a stale result behind
    report = {"accepted": False, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        vals = [float(v) for v in a.params]
        if len(vals) != len(NAMES): raise ValueError(f"expected {len(NAMES)} params, got {len(vals)}")
        p = dict(zip(NAMES, vals))
        params = {"L": p["L"], "dihedral_deg": p["dihedral_deg"], "C": [p["Cx"], p["Cy"], p["Cz"]],
                  "K1": [p["K1x"], p["K1y"], p["K1z"]], "D1": [p["D1x"], p["D1y"], p["D1z"]],
                  "K2": [p["K2x"], p["K2y"], p["K2z"]], "D2": [p["D2x"], p["D2y"], p["D2z"]]}
        report["params"] = params
        fields_dir = live / "fields"
        digest = hashlib.sha1((json.dumps(params, sort_keys=True) + load_exports(live, fields_dir)).encode()).hexdigest()[:16]
        cache = live / "cache" / digest
        report["cache_key"] = digest
        if (cache / "routes.json").exists():
            report["reused_cached_result"] = True
        else:
            os.environ["HARNESS_PARAMS"] = json.dumps(params)
            os.environ["HARNESS_FIELDS_DIR"] = str(fields_dir)
            cache.mkdir(parents=True, exist_ok=True)
            os.environ["HARNESS_OUT"] = str(cache / "routes.json")
            sys.path.insert(0, str(Path(__file__).parent))
            import route_harness
            route_harness.main()
        R = json.load(open(cache / "routes.json"))
        for r in R["routes"]:
            np.savetxt(routes_dir / f"{r['name']}.csv", np.array(r["points"]), fmt="%.3f", delimiter=",")
        report.update(accepted=True, routes={r["name"]: {k: r[k] for k in ("length_mm", "min_clearance_to_structure_mm",
                      "min_bend_radius_mm", "max_clamp_spacing_mm")} for r in R["routes"]},
                      separations_surface_mm=R.get("separations_surface_mm"))
    except Exception as e:
        import traceback
        report["error"] = traceback.format_exc()
        print(report["error"], file=sys.stderr)
    report["seconds"] = round(time.time() - t0, 1)
    json.dump(report, open(routes_dir / "report.json", "w"), indent=1)
    if not report["accepted"]:
        for f in routes_dir.glob("*.csv"): f.unlink()
        return 1
    print(f"accepted {len(report['routes'])} routes in {report['seconds']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
