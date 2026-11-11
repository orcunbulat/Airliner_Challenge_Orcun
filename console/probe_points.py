# probe(body, [(x,y,z), ...]) -> list of field values in mm (negative = inside). Small sets only.
def probe(body, pts):
    sec = section("19 - Airframe Display")
    out = []
    for (x, y, z) in pts:
        p = notebook.add_block(resolve("point<real,real,real>"), sec)["id"]
        notebook.set_block_input(p, "X", x, "mm"); notebook.set_block_input(p, "Y", y, "mm"); notebook.set_block_input(p, "Z", z, "mm")
        e = notebook.add_block(resolve("evaluate_field<real_field,point>"), sec)["id"]
        notebook.connect_block_property(body, "", e, "Scalar field")
        notebook.connect_block_property(p, "", e, "Point")
        try:
            v = notebook.get_block_output_meta(e).get("value")
        except Exception as ex:
            v = "ERR " + str(ex)[:120]
        out.append(v)
        notebook.delete_block(e)
    return out

def hide(ids):
    for i in ids:
        try:
            notebook.set_block_visibility(i, False)
        except Exception:
            pass
