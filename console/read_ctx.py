# Read-only: expand selected blocks into expressions + build state, write ctx_out.json.
import json
_vars = {v['id']: v for v in notebook.list_variables()}

def _fmt(v):
    if isinstance(v, float): return round(v, 6)
    return v

def _expr(bid, depth=0):
    if depth > 4: return bid + '(...)'
    parts = []
    try:
        ins = notebook.list_block_inputs(bid)
    except Exception as e:
        return '%s<%s>' % (bid, e)
    for i in ins:
        if i.get('isReturnValue'): continue
        try:
            m = notebook.get_block_input_meta(bid, i['name'])
        except Exception as e:
            parts.append('%s=<%s>' % (i['name'], type(e).__name__)); continue
        if m.get('type') == 'block':
            src = m['blockId']
            parts.append('%s=%s' % (i['name'], '@' + src if src in _vars and depth > 0 else _expr(src, depth + 1)))
        else:
            parts.append('%s=%s%s' % (i['name'], _fmt(m.get('value')), (' ' + m['units']) if m.get('units') else ''))
    return '%s(%s)' % (bid, ', '.join(parts))

_ids = ["FUSELAGE", "Fuselage bounds", "X field plane", "Y field plane", "Z field plane", "Mirrored coordinates",
        "Fuselage half field", "Wing half", "Wing right", "WING", "Wing skin inner field", "Outside wing skin field",
        "Fore of front spar (tool)", "Aft of rear spar (tool)", "Wing tank half", "FUEL WING RIGHT", "FUEL WING LEFT",
        "Symmetry plane", "Center tank half", "Wing semispan", "Wing box height", "Wing tank outer Y",
        "Top barrel length", "Nose length", "Top tail length", "Fuselage radius", "Barrel center Z"]
_out = {}
for _i in _ids:
    try:
        _st = notebook.block_state(_i)
    except Exception as e:
        _st = repr(e)
    _out[_i] = {"state": _st, "expr": _expr(_i), "funcId": _vars.get(_i, {}).get('funcId') or _vars.get(_i, {}).get('name')}
# notebook inputs: variables not found in any section
_in_sections = set()
for _s in notebook.list_sections():
    for _b in notebook.list_blocks(_s['id']):
        _in_sections.add(_b['id'])
_out["_vars_not_in_sections"] = [v for v in _vars if v not in _in_sections]
with open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\ctx_out.json", "w", encoding="utf-8") as _f:
    json.dump(_out, _f, indent=1, default=str)
print("ctx ok", len(_out))
