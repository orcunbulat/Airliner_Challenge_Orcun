exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\probe_points.py", encoding="utf-8").read(), "probe_points.py", "exec"))
import math
notebook.save_notebook()
DISPLAYS = ["Frames (display)", "Stringers (display)", "Floor beams (display)", "Bulkheads (display)",
            "Ribs R (display)", "Ribs L (display)", "Spars and center box (display)"]
res = {"runs": []}
L0 = notebook.get_block_input("Fuselage length", "Input")
for L in (L0 + 2000.0, L0 - 2000.0, L0):
    t0 = time.time()
    notebook.set_block_input("Fuselage length", "Input", L, "mm")
    run = {"L": L, "set_s": round(time.time() - t0, 2)}
    for d in DISPLAYS:
        ts = time.time()
        try: notebook.get_block_output_meta(d)
        except Exception: pass
        run[d] = [state(d)[0], round(time.time() - ts, 2)]
    run["rebuild_s"] = round(time.time() - t0, 2)
    run["frames"] = math.floor(notebook.get_block_input("Frame count (real)", "Input"))
    run["floor_beams"] = math.floor(notebook.get_block_input("Floor beam count (real)", "Input"))
    run["ribs_per_wing"] = math.floor(notebook.get_block_input("Rib count per wing (real)", "Input"))
    n = run["frames"]
    last = 1000 + (n - 1) * 533.0
    run["probe_last_frame"] = probe("Frames (display)", [(last, 0, 0)])[0]   # center of section: inside cabin -> positive
    run["probe_aft_bhd"] = probe("Bulkheads (display)", [(L - 6500.0, 0, 0)])[0]
    res["runs"].append(run)
with open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\stretch_out.json", "w") as f:
    json.dump(res, f, indent=1, default=str)
print(json.dumps(res, default=str))
