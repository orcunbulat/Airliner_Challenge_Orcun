# Pull the live loop and report timings, router report and import states.
import json, time, os
_H = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\harness"
_r = {}
for _b in ["Live export fuselage", "Live export wing_inner_local", "Live export keepout", "Route harnesses (router)", "EFCS-1 live points", "HYD-BLUE live points"]:
    _t = time.time()
    try: notebook.get_block_output_meta(_b)
    except Exception as _e: pass
    _s = notebook.block_state(_b)
    _r[_b] = [_s["buildState"], _s.get("error", "")[:300] if _s.get("error") else "", round(time.time() - _t, 1)]
_rep = os.path.join(_H, "live", "routes", "report.json")
_r["report"] = json.load(open(_rep)) if os.path.exists(_rep) else "missing"
if isinstance(_r["report"], dict):
    _r["report"] = {k: _r["report"].get(k) for k in ("accepted", "seconds", "cache_key", "reused_cached_result", "error")}
_r["route_files"] = sorted(os.listdir(os.path.join(_H, "live", "routes"))) if os.path.isdir(os.path.join(_H, "live", "routes")) else []
json.dump(_r, open(os.path.join(_H, "live", "check_live.json"), "w"), indent=1)
print(json.dumps(_r)[:2500])
