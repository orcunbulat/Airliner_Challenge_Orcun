"""Patch per-block colour / transparency / visibility in a saved .ntop (format 6.3.3) with nTop not saving it.

    python tools/ntop_patch_view.py <file.ntop> <spec.json>

spec.json: {"<block name>": {"color": [r,g,b], "opacity": 0.15, "visible": true}, ...}
Writes <file>.bak first, proves a byte-exact round trip of the unmodified container, then rewrites the
top-level `view` JSON chunk and the chunk table offsets.
"""
import json, shutil, struct, sys


def read(path):
    d = open(path, "rb").read()
    n, = struct.unpack_from("<Q", d, 8)
    tab = []
    for i in range(n):
        o = 0x10 + 24 * i
        off, = struct.unpack_from("<Q", d, o)
        tab.append((d[o + 8:o + 24], off))
    base = d.index(b"MAGIC@@9", 0x10 + 24 * n)
    chunks = []
    for raw_name, off in tab:
        p = base + off
        size, = struct.unpack_from("<Q", d, p + 40)
        chunks.append([raw_name, bytearray(d[p:p + 128]), d[p + 128:p + 128 + size]])
    end = base + tab[-1][1] + 128 + len(chunks[-1][2])
    return d, n, base, chunks, d[end:]


def write(d, n, base, chunks, tail):
    out = bytearray(d[:base])
    body = bytearray(); offs = []
    for raw_name, hdr, payload in chunks:
        offs.append(len(body))
        h = bytearray(hdr); struct.pack_into("<Q", h, 40, len(payload))
        body += h + payload
    for i, (raw_name, _, _) in enumerate(chunks):
        struct.pack_into("<Q", out, 0x10 + 24 * i, offs[i])
    return bytes(out + body + tail)


def main(path, spec_path):
    spec = json.load(open(spec_path))
    d, n, base, chunks, tail = read(path)
    if write(d, n, base, chunks, tail) != d:
        raise SystemExit("round trip of the unmodified file is not byte-exact; refusing to patch")
    by = {c[0].split(b"\0")[0].decode(): c for c in chunks}
    main_fn = by["main"][2]
    p = 0; fn = None
    while p < len(main_fn):          # nested chunks of `main`: find fn json
        nm = main_fn[p + 24:p + 40].split(b"\0")[0].decode(); sz, = struct.unpack_from("<Q", main_fn, p + 40)
        if nm == "fn": fn = json.loads(main_fn[p + 128:p + 128 + sz])
        p += 128 + sz
    ids = {c.get("name"): c["id"] for c in fn["code"]}
    view = json.loads(by["view"][2])
    entries = {e["id"]: e for e in view}
    done, missing = [], []
    for name, s in spec.items():
        bid = ids.get(name)
        e = entries.get(bid)
        if e is None:
            missing.append(name); continue
        attrs = {a["name"]: a for a in e.get("attributes", [])}
        if "color" in s:
            rgba = list(s["color"]) + [1.0]
            if "color" in attrs: attrs["color"]["value"] = rgba[:4]
        if "opacity" in s:
            e["transparent"] = s["opacity"] < 1.0; e["opacity"] = float(s["opacity"])
            if "transparency" in attrs: attrs["transparency"]["value"] = 1 if s["opacity"] < 1.0 else 0
            if "opacity" in attrs: attrs["opacity"]["value"] = int(round(100 * s["opacity"]))
        if "visible" in s:
            e["visible"] = bool(s["visible"])
        done.append(name)
    new = json.dumps(view, separators=(",", ":")).encode()
    # 6.3.3 refuses the file (error -60) if this chunk gets shorter; same length or longer opens fine.
    if len(new) < len(by["view"][2]):
        new += b" " * (len(by["view"][2]) - len(new))
    by["view"][2] = new
    shutil.copyfile(path, path + ".bak")
    open(path, "wb").write(write(d, n, base, chunks, tail))
    d2, *_ = read(path)
    print(json.dumps({"patched": len(done), "missing": missing, "bytes": len(d2)}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
