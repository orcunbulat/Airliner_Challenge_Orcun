# Try opening the single-edit test variants, then go back to the main notebook. Writes open_tests.json.
import json
_d = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge"
_r = {}
for _t in ("t1", "t2", "t3"):
    try:
        notebook.open_notebook(_d + r"\Airliner - Airframe (test " + _t + ").ntop")
        _r[_t] = "opened " + notebook.block_state("EFCS-1 (harness)")["buildState"]
    except Exception as _e:
        _r[_t] = str(_e)[-60:]
notebook.open_notebook(_d + r"\Airliner - Airframe.ntop")
_r["main"] = notebook.block_state("EFCS-1 (harness)")["buildState"]
json.dump(_r, open(_d + r"\console\open_tests.json", "w"))
print(json.dumps(_r))
