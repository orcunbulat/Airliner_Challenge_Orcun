# Open the colour-patched copy, check it, and let nTop save it over the working file.
import json
_d = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge"
notebook.open_notebook(_d + r"\Airliner - Airframe (colours).ntop")
_ids = ["EFCS-1 (harness)", "EFCS-2 (harness)", "WING-1 (harness)", "FEEDER-2 (harness)", "CABIN (harness)", "HYD-GREEN (tube)",
        "HYD-YELLOW (tube)", "HYD-BLUE (tube)", "Avionics rack L (side 1)", "Slat actuator L", "Frames (display)", "BHD-AFT", "OML Viz", "WINDOWS"]
_r = {i: [notebook.block_state(i)["buildState"], notebook.get_block_visibility(i)] for i in _ids}
if all(v[0] == "e_OK" for v in _r.values()):
    notebook.save_notebook_as(_d + r"\Airliner - Airframe.ntop")
    _r["_saved_as_main"] = True
json.dump(_r, open(_d + r"\console\adopt_out.json", "w"))
print(json.dumps(_r))
