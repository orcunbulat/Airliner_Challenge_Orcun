# Offline .ntop reader (format 6.3.3)

Reads a `.ntop` file without nTop. Paths are relative to this folder's parent.

```
python tools/ntopx.py "Airliner - Starter.ntop" <outdir>   # top-level chunks -> <outdir>/<name>.<type>
python tools/ntopfn.py <outdir>                            # splits each .ntopfn into __fn.json + __leaves.obj_container
python tools/inv.py                                        # expects starter_x/ in cwd; prints the section-by-section inventory
```

Container layout (observed on turver 6.3.3):
- Header: `MAGIC%$1`, u64 count, then `count` entries of (u64 offset, 16-byte name). Offsets are relative to the first `MAGIC@@9` after the table.
- Each chunk: `MAGIC@@9`, 16-byte type, 16-byte name, u64 size, padded to a 128-byte header, then the body.
- `main` / `sfN` (`ntopfn`) = nested chunks: `fn` (json: `code` block list, `def` notebook inputs) and `leaves` (u64 count + chunks; `index` json = literal values by block id, in SI units).
- `inpN` = notebook-level inputs (default values in their leaves). `sections` = section names + `poles` (indices into root group children).
