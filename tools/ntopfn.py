import struct, sys, os
def chunks(b):
    p = 0; out = []
    while p < len(b):
        assert b[p:p+8] == b'MAGIC@@9', (p, b[p:p+12])
        typ = b[p+8:p+24].split(b'\0')[0].decode(); nm = b[p+24:p+40].split(b'\0')[0].decode()
        sz, = struct.unpack_from('<Q', b, p+40)
        out.append((typ, nm, b[p+128:p+128+sz])); p += 128 + sz
    return out
X = sys.argv[1]
for f in sorted(os.listdir(X)):
    if f.endswith('.ntopfn'):
        for typ, nm, body in chunks(open(os.path.join(X, f), 'rb').read()):
            o = os.path.join(X, f[:-7] + '__' + nm + '.' + typ)
            open(o, 'wb').write(body)
            if f.startswith('main'): print(f, nm, typ, len(body), body[:150])
