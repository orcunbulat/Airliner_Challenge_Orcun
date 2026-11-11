exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\probe_points.py", encoding="utf-8").read(), "probe_points.py", "exec"))
hide(["Fuselage section extent", "Frame count (real)", "Frame stations", "Fuselage frame-depth offset field",
      "Frame shell field", "Frame slab fields", "Frame fields", "Frame boxes", "FRAMES", "Frame half width"])
x20 = 1000 + 19 * 533.0
pts = [(x20, 0, 1925), (x20 + 40, 0, 1925), (x20, 0, 1825), (x20, 1925, 0), (x20, 0, -1925),
       (1000 + 67 * 533.0 + 600, 0, 1100), (1000 - 600, 0, 0)]
vals = probe("Frames (display)", pts)
vis = {}
for s in notebook.list_sections():
    for b in notebook.list_blocks(s["id"]):
        try:
            if notebook.get_block_visibility(b["id"]):
                vis[b["id"]] = b["funcId"]
        except Exception:
            pass
res = {"probes": list(zip([list(p) for p in pts], vals)), "visible": vis}
with open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\verify_out.json", "w") as f:
    json.dump(res, f, indent=1, default=str)
print(json.dumps(res["probes"]))
print(len(vis), "visible blocks")
