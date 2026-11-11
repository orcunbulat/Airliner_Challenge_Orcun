# Adds one throwaway instance of each candidate block in the last section, records its inputs and
# properties, then deletes it. Writes names_out.json.
import json, re

def _ver(fid):
    m = re.search(r"\[(\d+)\.(\d+)\.(\d+)\]$", fid)
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)

def resolve(sig):
    """Newest version of an exact signature, e.g. 'subtract<real_field,real_field>'."""
    c = [f for f in notebook.list_available_blocks(sig) if f == sig or f.startswith(sig + "[")]
    if not c:
        raise KeyError(sig)
    return max(c, key=_ver)

_sigs = ["add<real,real>", "subtract<real,real>", "divide<real,real>", "multiply<real,real>",
         "add<real_field,real_field>", "subtract<real_field,real_field>", "multiply<real_field,real_field>",
         "max<real_field,real_field>", "abs<real_field>", "sequence<real,real,integer>",
         "point<real,real,real>", "vector<real,real,real>", "create_bounding_box<point,point>",
         "set_bounding_box<real_field,bounding_box>", "boolean_union<blend_enum,real_field,list<implicit>>",
         "rotate<spatial3d,point,vector,real>", "mirror_body<implicit,plane>",
         "mass_properties<implicit,real_field,real>", "evaluate_field<real_field,point>",
         "core.list_element<list_interface,integer>"]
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
        _out[_s] = {"fid": _fid, "inputs": _ins, "props": _props}
    finally:
        try:
            notebook.delete_block(_b["id"])
        except Exception:
            notebook.delete_variable(_b["id"])
with open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\names_out.json", "w", encoding="utf-8") as _f:
    json.dump(_out, _f, indent=1, default=str)
print("names ok", len(_out))
