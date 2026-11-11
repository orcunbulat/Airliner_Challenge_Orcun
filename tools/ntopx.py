import struct, sys, os, json
d = open(sys.argv[1], 'rb').read(); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
n, = struct.unpack_from('<Q', d, 8)
tab = []
for i in range(n):
    o = 0x10 + 24*i
    off, = struct.unpack_from('<Q', d, o)
    name = d[o+8:o+24].split(b'\0')[0].decode()
    tab.append((name, off))
base = 0x10 + 24*n + 0x68 - 0x60  # guess; verify below
# locate first MAGIC@@9 after table
base = d.index(b'MAGIC@@9', 0x10 + 24*n)
def chunk(p):
    assert d[p:p+8] == b'MAGIC@@9', (p, d[p:p+16])
    typ = d[p+8:p+24].split(b'\0')[0].decode()
    nm = d[p+24:p+40].split(b'\0')[0].decode()
    sz, = struct.unpack_from('<Q', d, p+40)
    return typ, nm, d[p+128:p+128+sz]
for name, off in tab:
    typ, nm, body = chunk(base+off)
    assert nm == name, (nm, name)
    fn = os.path.join(out, f'{name}.{typ}')
    open(fn, 'wb').write(body)
    print(f'{name:16s} {typ:10s} {len(body):9d}  {body[:70]!r}')
