exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
M = section("20 - Mass Properties")
P = section("16 - Airframe Parameters")
FAM = {"Frames": "Frames (display)", "Stringers": "Stringers (display)", "Floor beams": "Floor beams (display)",
       "Bulkheads": "Bulkheads (display)", "Ribs R": "Ribs R (display)", "Ribs L": "Ribs L (display)",
       "Spars + center box": "Spars and center box (display)"}
res = {"error": None}
try:
    if not exists("Airframe density"):
        param("Al 2024 mass per m3", 2780, "kg", P, "Divided by 1 m three times below: compound units can't be set directly.")
        d1 = blk("divide<real,real>", P, {"Operand A": ("@", "Al 2024 mass per m3"), "Operand B": (1.0, "m")})
        d2 = blk("divide<real,real>", P, {"Operand A": ("@", d1), "Operand B": (1.0, "m")})
        blk("divide<real,real>", P, {"Operand A": ("@", d2), "Operand B": (1.0, "m")}, name="Airframe density",
            comment="2780 kg/m3, aluminium 2024. Envelope parts are solid, so masses are envelope masses.")
    for fam, body in FAM.items():
        mp = blk("mass_properties<implicit,real_field,real>", M, {"Body": ("@", body), "Density": ("@", "Airframe density"),
                 "Relative Error": 0.01}, name="MP " + fam)
        for q, prop in (("mass", "mass"), ("volume", "volume"), ("cg x", "center of gravity.x"), ("cg y", "center of gravity.y"),
                        ("cg z", "center of gravity.z")):
            blk("divide<real,real>", M, {"Operand A": ("@", mp, prop), "Operand B": 1.0}, name="%s %s" % (fam, q))
except Exception:
    import traceback; res["error"] = traceback.format_exc()
if not res["error"]:
    hide([b["id"] for b in _log])
    for fam in FAM:
        row = {}
        ts = time.time()
        for q in ("mass", "volume", "cg x", "cg y", "cg z"):
            try:
                m = notebook.get_block_output_meta("%s %s" % (fam, q))
                row[q] = (m.get("value"), m.get("units"))
            except Exception as e:
                row[q] = "ERR " + str(e)[:150]
        row["s"] = round(time.time() - ts, 2)
        row["state"] = state("MP " + fam)
        res[fam] = row
notebook.save_notebook()
flush_log(res)
with open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\mass_out.json", "w") as f:
    json.dump(res, f, indent=1, default=str)
print(json.dumps(res, default=str)[:3000])
