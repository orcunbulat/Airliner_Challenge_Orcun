# Inputs/properties of the live-loop blocks (throwaway instances). Writes names3_out.json.
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
_out = {"BP Length Unit exists": exists("BP Length Unit")}
for _m in ["run_command", "export_point_map", "point_map<", "import_points", "text_from_scalar", "concatenate", "evaluate_field<real_field,list<point>>"]:
    _out["ids:" + _m] = notebook.list_available_blocks(_m)[:8]
_sigs = ["run_command<text,bool,bool,real,file_path>", "export_point_map<file_path,real_point_map,unit_length_enum>",
         "point_map<list<point>,list<real>>", "import_points<file_path,unit_length_enum>", "text_from_scalar<real,real,integer>",
         "concatenate<list<text>>"]
_sec = notebook.list_sections()[-1]["id"]
for _s in _sigs:
    try:
        _fid = resolve(_s)
    except KeyError:
        _out[_s] = "NOT FOUND"; continue
    _b = notebook.add_block(_fid, _sec)
    try:
        _ins = [(i["name"], i.get("type")) for i in notebook.list_block_inputs(_b["id"]) if not i.get("isReturnValue")]
        try: _props = [p["name"] + ":" + p["type"] for p in notebook.list_block_properties(_b["id"])]
        except Exception as e: _props = repr(e)
        _out[_s] = {"fid": _fid, "inputs": _ins, "props": _props}
    finally:
        try: notebook.delete_block(_b["id"])
        except Exception: notebook.delete_variable(_b["id"])
json.dump(_out, open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\names3_out.json", "w"), indent=1, default=str)
print("names3 ok")
