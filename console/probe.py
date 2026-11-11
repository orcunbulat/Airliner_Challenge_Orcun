# Read-only probe, run with: ntc.ps1 -File console/probe.py
# Writes probe_out.json next to this file: version, API methods, sections, and block identifiers.
import json, os, nTopExtension as _e

_out = {"version": str(getattr(_e, "ntop_version", "unknown")),
        "has_view": "view" in globals(),
        "methods": sorted(m for m in dir(notebook) if not m.startswith("_"))}
try:
    _out["sections"] = notebook.list_sections()
except Exception as ex:
    _out["sections"] = repr(ex)

_masks = ["sequence<", "sequence_from_bounds", "boolean_intersect<", "boolean_subtract<", "boolean_union<",
          "offset_body", "shell<", "set_bounding_box", "plane_from_normal", "point<real,real,real>",
          "vector<real,real,real>", "translate<", "rotate<", "mirror_body", "max<real_field", "abs<real_field",
          "subtract<real_field", "mass_properties", "floor<real>", "box<", "cylinder<point,point",
          "evaluate_field<", "bounding_box<point,point>", "multiply<real_field", "list_size", "slab"]
_ids = {}
for _m in _masks:
    try:
        _ids[_m] = notebook.list_available_blocks(_m)[:40]
    except Exception as ex:
        _ids[_m] = repr(ex)
_out["identifiers"] = _ids
with open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\probe_out.json", "w", encoding="utf-8") as _f:
    json.dump(_out, _f, indent=1, default=str)
print("probe ok", _out["version"], len(_out["methods"]), "methods")
