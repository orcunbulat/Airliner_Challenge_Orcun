# Run in nTop's console (ntc.ps1 -File). Imports the routed systems (one mesh per system colour, plus clamps,
# equipment and cabin) into section "25 - Systems Routing" and hides the superseded ten-route harness.
import json, os
_D = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems"
_out = {}
# 1. remove the probe section left by ntop_probe.py
for _s in notebook.list_sections():
    if _s["name"] == "zz probe":
        for _b in notebook.list_blocks(_s["id"]):
            try: notebook.delete_block(_b["id"])
            except Exception as _e: _out.setdefault("probe_cleanup", []).append(str(_e)[:120])
        try: notebook.delete_section(_s["id"])
        except Exception as _e: _out["probe_section"] = str(_e)[:120]
# 2. section for the new systems
_sec = None
for _s in notebook.list_sections():
    if _s["name"].startswith("25 - Systems Routing"):
        _sec = _s["id"]
if _sec is None:
    _sec = notebook.add_section("25 - Systems Routing (213 routes, 13 systems)")["id"]
_out["section"] = _sec
# 3. import the meshes (file_path and unit enums cannot be set live)
_rec = json.load(open(os.path.join(_D, "ntop_import", "import_recipe.json")))
_names = [e["name"] for e in _rec["body"]]
_have = [n for n in _names if n in [v.get("name", v.get("id")) if isinstance(v, dict) else v for v in notebook.list_variables()]]
if not _have:
    notebook.import_recipe(os.path.join(_D, "ntop_import", "import_recipe.json"))
_out["vars_sample"] = notebook.list_variables()[-3:]
# 4. move into the section, report build state
_st = {}
for _n in _names:
    try:
        notebook.move_block(_n, _sec)
    except Exception as _e:
        _st[_n + " move"] = str(_e)[:160]
    try:
        _st[_n] = notebook.block_state(_n).get("buildState")
    except Exception as _e:
        _st[_n] = "missing: " + str(_e)[:120]
_out["state"] = _st
# 5. hide the superseded routes and equipment from the first iteration
_hid = []
for _sn in ("22 - Harness Routes", "23 - Systems Equipment"):
    for _s in notebook.list_sections():
        if _s["name"] == _sn:
            for _b in notebook.list_blocks(_s["id"]):
                try:
                    if notebook.get_block_visibility(_b["id"]):
                        notebook.set_block_visibility(_b["id"], False); _hid.append(_b["id"])
                except Exception:
                    pass
_out["hidden_old"] = len(_hid)
json.dump(_out, open(os.path.join(_D, "out", "ntop_build.json"), "w"), indent=1, default=str)
print(json.dumps(_out, default=str)[:1500])
