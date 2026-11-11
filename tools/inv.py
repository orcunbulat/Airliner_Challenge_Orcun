import json, struct, sys
sys.stdout.reconfigure(encoding='utf-8')
j = json.load(open('starter_x/main__fn.json', encoding='utf-8'))
code = {c['id']: c for c in j['code']}
# leaves
b = open('starter_x/main__leaves.obj_container','rb').read()
n, = struct.unpack_from('<Q', b, 0); p = 8; leaves = {}
while p < len(b):
    typ = b[p+8:p+24].split(b'\0')[0].decode(); nm = b[p+24:p+40].split(b'\0')[0].decode()
    sz, = struct.unpack_from('<Q', b, p+40); body = b[p+128:p+128+sz]; p += 128+sz
    if nm == 'index':
        for e in json.loads(body): leaves[int(e['id'])] = e
    else: print('other leaf chunk', nm, typ, sz)
def val(e):
    v = e.get('value', {})
    if isinstance(v, dict) and 'val' in v:
        u = v.get('units') or {}
        return f"{v['val']:g}" + (' '+','.join(f'{k}^{x}' if x!=1 else k for k,x in u.items()) if u else '') if isinstance(v['val'],(int,float)) else repr(v['val'])
    if isinstance(v, dict) and isinstance(v.get('value'), list):
        return '(' + ', '.join(f"{c.get('val',0):g}" for c in v['value']) + ')'
    return json.dumps(v)[:60]
def short(f): return f.split('<')[0] if f else ''
root = code[100]
kids = [i['instanceId'] for i in root['inputs']]
poles = json.load(open('starter_x/sections.json'))['poles']
names = [d['name'] for d in json.load(open('starter_x/sections.json'))['decorations']]
print('top-level blocks', len(kids), 'total', len(code), 'leaves', len(leaves))
for k, bid in enumerate(kids):
    for s, pole in enumerate(poles):
        if pole == k and s < len(names): print(f'\n### {names[s]}')
    c = code[bid]
    f = c.get('func') or ''
    line = f"  [{bid}] {c.get('name','')!s:38s} {short(f) or 'literal:'+c.get('type','')}"
    if not f and bid in leaves: line += '  = ' + val(leaves[bid])
    elif f and len(c['inputs']) and f.startswith('core.var'):
        src = c['inputs'][0]['instanceId']; sc = code.get(src, {})
        if not sc.get('func') and src in leaves: line += '  = ' + val(leaves[src])
        else: line += f"  <- {sc.get('name','')} ({short(sc.get('func',''))})"
    print(line)
