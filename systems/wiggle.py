"""Zigzag metric: arc-length resample at 20 mm, compare with a 900 mm running mean; report the
amplitude of the high-pass part (wiggle) and the count of short alternating kinks."""
import json, sys, numpy as np
def resample(p, h=20.0):
    d = np.linalg.norm(np.diff(p, axis=0), axis=1); s = np.r_[0, np.cumsum(d)]
    t = np.arange(0, s[-1], h); return np.c_[[np.interp(t, s, p[:, k]) for k in range(3)]].T, s[-1]
def wiggle(p, win=900.0, h=20.0):
    q, L = resample(np.asarray(p, float), h)
    n = max(3, int(win / h) | 1)
    if len(q) < n + 2: return 0.0, L
    k = np.ones(n) / n
    sm = np.c_[[np.convolve(np.pad(q[:, j], n // 2, mode='edge'), k, 'valid') for j in range(3)]].T
    core = slice(n // 2, len(q) - n // 2)
    dev = np.linalg.norm(q[core] - sm[core], axis=1)
    return float(np.percentile(dev, 99)) if len(dev) else 0.0, L
if __name__ == "__main__":
    S = json.load(open(sys.argv[1])); rows = []
    for r in S["routes"]:
        if not r.get("points"): continue
        w, L = wiggle(r["points"]); rows.append((w, r["name"], r["kind"], round(L), r["zones"]))
    rows.sort(reverse=True)
    for x in rows[:25]: print(round(x[0], 1), x[1:])
    a = np.array([x[0] for x in rows]); print("n", len(a), "median", np.median(a).round(1), ">30mm:", (a > 30).sum(), ">60mm:", (a > 60).sum())
