# Change fuselage length, let the live loop re-route, check results, restore.
import json, time, os
_H = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\harness\live\routes"
_out = {"runs": []}
for _L in (39500.0, 37500.0):
    _t = time.time()
    notebook.set_block_input("Fuselage length", "Input", _L, "mm")
    _run = {"L": _L}
    for _b in ["Live export fuselage", "Route harnesses (router)", "EFCS-1 (harness)", "HYD-BLUE (tube)", "BHD-AFT", "Elevator-THS actuator (tail)"]:
        _ts = time.time()
        try: notebook.get_block_output_meta(_b)
        except Exception: pass
        _run[_b] = [notebook.block_state(_b)["buildState"], round(time.time() - _ts, 1)]
    _run["total_s"] = round(time.time() - _t, 1)
    _rep = json.load(open(os.path.join(_H, "report.json")))
    _run["report"] = {"accepted": _rep.get("accepted"), "L": _rep.get("params", {}).get("L"), "seconds": _rep.get("seconds"),
                      "cached": _rep.get("reused_cached_result"), "EFCS-1 length": _rep.get("routes", {}).get("EFCS-1", {}).get("length_mm"),
                      "error": (_rep.get("error") or "")[-300:]}
    _last = open(os.path.join(_H, "EFCS-1.csv")).read().strip().splitlines()[-1]
    _run["EFCS-1 end point"] = _last
    _out["runs"].append(_run)
notebook.save_notebook()
json.dump(_out, open(os.path.join(_H, "..", "stretch_test.json"), "w"), indent=1)
print(json.dumps(_out))
