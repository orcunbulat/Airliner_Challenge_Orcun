"""Parametric sweep: re-run the whole systems definition and routing for several aircraft inputs in parallel,
then tabulate what changed. Writes systems/out/sweep.json.

    python systems/sweep.py
"""
import json, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
CASES = [dict(L=35500, pitch=787), dict(L=37500, pitch=787), dict(L=39500, pitch=787), dict(L=37500, pitch=762)]


def main():
    t0 = time.time()
    procs = []
    for c in CASES:
        tag = f"L{c['L']}_p{c['pitch']}"
        if (HERE / "out" / f"systems_{tag}.json").exists() and "--force" not in sys.argv and c == dict(L=37500, pitch=787):
            continue
        log = open(HERE / "out" / f"run_{tag}.txt", "w")
        procs.append((tag, subprocess.Popen([PY, str(HERE / "run.py"), "--L", str(c["L"]), "--pitch", str(c["pitch"])],
                                            stdout=log, stderr=subprocess.STDOUT)))
    for tag, p in procs:
        p.wait()
        print(tag, "exit", p.returncode, f"{time.time() - t0:.0f} s", flush=True)
    rows = []
    for c in CASES:
        tag = f"L{c['L']}_p{c['pitch']}"
        S = json.load(open(HERE / "out" / f"systems_{tag}.json"))["summary"]
        rows.append(dict(tag=tag, L=c["L"], pitch=c["pitch"], frames=S["aircraft"]["frames"], rows=S["aircraft"]["rows"],
                         seats=S["aircraft"]["seats"], routes_ok=S["routes_ok"], routes_total=S["routes_total"],
                         length_m=S["total_length_m"], wire_km=S["wire_length_km"], wire_kg=S["wire_mass_kg"],
                         clamps=S["clamps"], min_clear=S["min_struct_clear_mm"], violations=len(S["separation_violations"]),
                         parts=S["parts"]["total"], runtime_s=S["runtime_s"]["total"], failed=[f[0] for f in S["failed"]]))
    json.dump(rows, open(HERE / "out" / "sweep.json", "w"), indent=1)
    for r in rows:
        print(json.dumps({k: v for k, v in r.items() if k != "failed"}), "failed:", r["failed"])


if __name__ == "__main__":
    main()
