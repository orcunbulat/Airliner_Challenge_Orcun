exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\probe_points.py", encoding="utf-8").read(), "probe_points.py", "exec"))
_t0 = time.time(); _err = None
try:
    with notebook.paused_updates():
        build_stringers()
        display_union("STRINGERS", "Stringers (display)")
        build_floor_beams()
        display_union("FLOOR BEAMS", "Floor beams (display)")
        build_bulkheads()
        _u = blk("boolean_union<blend_enum,real_field,list<implicit>>", section("19 - Airframe Display"), {}, name=None)
        notebook.append_to_list("BHD-FWD", _u, "Bodies")
        notebook.append_to_list("BHD-AFT", _u, "Bodies")
        notebook.add_variable("Bulkheads (display)", _u)
except Exception:
    import traceback; _err = traceback.format_exc()
_res = {"wire_s": round(time.time() - _t0, 2), "error": _err}
if not _err:
    for _v in ["Stringer angles", "Stringer tool fields", "STRINGERS", "Stringers (display)", "Floor beam count (real)",
               "Floor beam stations", "FLOOR BEAMS", "Floor beams (display)", "BHD-FWD", "BHD-AFT", "Bulkheads (display)"]:
        _ts = time.time()
        try: notebook.get_block_output_meta(_v)
        except Exception: pass
        _res[_v] = {"state": state(_v), "s": round(time.time() - _ts, 2)}
    _res["floor_beam_count_real"] = notebook.get_block_input("Floor beam count (real)", "Input")
    hide([b["id"] for b in _log if not b["id"].endswith("(display)")] +
         ["Stringer angles", "Stringer tool fields", "Stringer fields", "STRINGERS", "Floor beam stations", "FLOOR BEAMS",
          "BHD-FWD", "BHD-AFT", "Crown stringer tool field", "Stringer band field", "Floor beam section field",
          "Fuselage stringer-depth offset field", "Floor beam slab fields", "Floor beam fields", "Floor beam boxes", "Stringer box",
          "Fuselage axis origin", "Stringer angle step", "Stringer first angle", "Stringer end station", "Floor beam count (real)",
          "First floor beam station", "Aft bulkhead station"])
    x = 1000 + 19 * 533.0
    # STR01 at +4.5 deg from the crown (direction of rotation unknown, so test both sides), beam FB20, bulkheads
    import math
    a = math.radians(4.5); r = 1975 - 15
    _res["probes"] = {
        "str01_+": probe("Stringers (display)", [(x + 260, r * math.sin(a), r * math.cos(a))])[0],
        "str01_-": probe("Stringers (display)", [(x + 260, -r * math.sin(a), r * math.cos(a))])[0],
        "crown_gap": probe("Stringers (display)", [(x + 260, 0, r)])[0],
        "beam_FB20_top": probe("Floor beams (display)", [(x, 0, -610)])[0],
        "beam_between": probe("Floor beams (display)", [(x + 266, 0, -610)])[0],
        "beam_above_floor": probe("Floor beams (display)", [(x, 0, -560)])[0],
        "bhd_fwd": probe("Bulkheads (display)", [(1800, 0, 0)])[0],
        "bhd_aft": probe("Bulkheads (display)", [(31000, 0, 0)])[0],
        "bhd_between": probe("Bulkheads (display)", [(20000, 0, 0)])[0],
    }
flush_log(_res)
print(json.dumps({k: v for k, v in _res.items()}, default=str)[:2500])
