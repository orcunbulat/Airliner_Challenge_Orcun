"""Before/after numbers for the report's accuracy section: path shape of the wing routes (turning, fillets,
excess length over the smoothed line) and the wing-field error. Writes systems/out/accuracy.json."""
import json, sys, numpy as np
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

def turning(p):
    p = np.asarray(p, float); d = np.diff(p, axis=0); L = np.linalg.norm(d, axis=1); d = d[L > 1e-6] / L[L > 1e-6, None]
    return float(np.degrees(np.arccos(np.clip((d[1:] * d[:-1]).sum(1), -1, 1))).sum())

def main(tag="L37500_p787"):
    old = {r["name"]: r for r in json.load(open(HERE / "out" / "prev_v3" / f"systems_{tag}.json"))["routes"] if r.get("points")}
    new = {r["name"]: r for r in json.load(open(HERE / "out" / f"systems_{tag}.json"))["routes"] if r.get("points")}
    both = [n for n in new if n in old]
    wing = [n for n in both if any(z in ("WTE", "WLE") for z in new[n]["zones"]) and new[n]["kind"] == "trunk"]
    t_old = sum(turning(old[n]["points"]) for n in wing); t_new = sum(turning(new[n]["points"]) for n in wing)
    a_old = sum(old[n]["arcs"] for n in both); a_new = sum(new[n]["arcs"] for n in both)
    ta_old = sum(turning(old[n]["points"]) for n in both); ta_new = sum(turning(new[n]["points"]) for n in both)
    out = dict(wing_trunks=wing, wing_turn_old=round(t_old), wing_turn_new=round(t_new),
               turn_cut=f"{100 * (1 - t_new / t_old):.0f}%", all_turn_cut=f"{100 * (1 - ta_new / ta_old):.0f}%",
               arcs_old=a_old, arcs_new=a_new, routes_compared=len(both))
    json.dump(out, open(HERE / "out" / "accuracy.json", "w"), indent=1)
    print(json.dumps(out))

if __name__ == "__main__":
    main(*sys.argv[1:])
