# Probe (run in nTop's console): mesh import block identifiers, their inputs, and whether a file path can be set live.
import json
_o = {}
_o["import"] = [b for b in notebook.list_available_blocks("import") if "mesh" in b.lower() or "stl" in b.lower()][:30]
_o["methods"] = [m for m in dir(notebook) if not m.startswith("_")]
_cand = [b for b in _o["import"] if b.startswith("import_mesh")]
_o["cand"] = _cand
_sec = notebook.add_section("zz probe")["id"]
_r = {}
for _b in _cand[-2:]:
    try:
        _id = notebook.add_block(_b, _sec)["id"]
        _r[_b] = {"inputs": notebook.list_block_inputs(_id)}
        try:
            notebook.set_block_input(_id, _r[_b]["inputs"][0]["name"] if isinstance(_r[_b]["inputs"][0], dict) else _r[_b]["inputs"][0],
                                     r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems\ntop_import\OXY.stl")
            _r[_b]["set_path"] = "ok"
        except Exception as ex:
            _r[_b]["set_path"] = str(ex)[:300]
        _r[_b]["state"] = notebook.block_state(_id)
        _r[_b]["id"] = _id
    except Exception as ex:
        _r[_b] = str(ex)[:300]
_o["probe"] = _r
json.dump(_o, open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems\out\ntop_probe.json", "w"), indent=1, default=str)
print("probe written")
