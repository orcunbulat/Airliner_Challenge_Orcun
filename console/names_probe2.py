# Record inputs/properties of the tube-building blocks with throwaway instances. Writes names2_out.json.
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
_sigs = ["split_text<text,text,bool>", "scalar_from_text<text>", "polyline<list<point>>", "curve_to_implicit<curve,real>",
         "box<point,real,real,real>", "cylinder<point,point,real>"]
_sec = notebook.list_sections()[-1]["id"]
_out = {}
for _s in _sigs:
    try:
        _fid = resolve(_s)
    except KeyError:
        _out[_s] = "NOT FOUND"; continue
    _b = notebook.add_block(_fid, _sec)
    try:
        _ins = [(i["name"], i.get("type")) for i in notebook.list_block_inputs(_b["id"]) if not i.get("isReturnValue")]
        try:
            _props = notebook.list_block_properties(_b["id"])
        except Exception as e:
            _props = repr(e)
        _defaults = {}
        for _n, _t in _ins:
            try:
                _defaults[_n] = notebook.get_block_input_meta(_b["id"], _n).get("value")
            except Exception as e:
                _defaults[_n] = "ERR"
        _out[_s] = {"fid": _fid, "inputs": _ins, "defaults": _defaults, "props": _props}
    finally:
        try:
            notebook.delete_block(_b["id"])
        except Exception:
            notebook.delete_variable(_b["id"])
with open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\names2_out.json", "w", encoding="utf-8") as _f:
    json.dump(_out, _f, indent=1, default=str)
print("names2 ok", len(_out))
