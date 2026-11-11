exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
_t0 = time.time()
_err = None
try:
    with notebook.paused_updates():
        build_frames()
        display_union("FRAMES", "Frames (display)")
except Exception as e:
    import traceback
    _err = traceback.format_exc()
_t1 = time.time()
_res = {"wire_s": round(_t1 - _t0, 2), "error": _err}
if not _err:
    for _v in ["Frame count (real)", "Frame stations", "Frame shell field", "Frame fields", "Frame boxes", "FRAMES", "Frames (display)"]:
        _ts = time.time()
        try:
            notebook.get_block_output_meta(_v)   # waits until built
        except Exception as e:
            pass
        _res[_v] = {"state": state(_v), "s": round(time.time() - _ts, 2)}
    _res["frame_count_real"] = notebook.get_block_input("Frame count (real)", "Input")
flush_log(_res)
print(json.dumps(_res, default=str)[:1500])
