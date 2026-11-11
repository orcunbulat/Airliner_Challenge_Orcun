# Airframe build library for the Airliner Challenge, run inside nTop's console (ntc.ps1 -File).
# Every family is one list-processed chain: a station list (Sequence) -> slab fields -> max with a
# shell/box field -> set_bounding_box with per-instance boxes -> list<implicit>. Block count stays
# constant when the station count changes. Numbers mirror spec/airframe_spec.py.
import json, re, time

LOG = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\console\build_log.json"
_log = []

def _ver(fid):
    m = re.search(r"\[(\d+)\.(\d+)\.(\d+)\]$", fid)
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)

def resolve(sig):
    c = [f for f in notebook.list_available_blocks(sig) if f == sig or f.startswith(sig + "[")]
    if not c:
        raise KeyError(sig)
    return max(c, key=_ver)

def section(name):
    for s in notebook.list_sections():
        if s["name"] == name:
            return s["id"]
    return notebook.add_section(name)["id"]

def exists(bid):
    try:
        notebook.block_state(bid)
        return True
    except Exception:
        return False

def param(name, value, units, sec, comment=""):
    if exists(name):
        return name
    vid = notebook.add_real_variable(name, value, units, sec)["id"]
    if comment:
        notebook.set_block_comment(vid, comment)
    return vid

def conn(src, prop, dst, inp):
    notebook.connect_block_property(src, prop, dst, inp)
    if prop == "":
        try:
            m = notebook.get_block_input_meta(dst, inp)
        except Exception as e:
            if "is not a" in str(e):   # a list feeding a scalar input (list processing): wire is there
                return
            raise
        if m.get("type") != "block":
            raise RuntimeError("wire did not land: %s -> %s.%s : %s" % (src, dst, inp, m))
    if prop != "":
        # 6.3.3: get_block_input returns None for a property wire; get_block_input_meta raises
        # "is not a ... value" when a reference is there.
        ok = False
        try:
            mm = notebook.get_block_input_meta(dst, inp)
            ok = mm.get("type") == "block"
        except Exception as e:
            ok = "is not" in str(e)
        if not ok:
            raise RuntimeError("property wire did not land: %s.%s -> %s.%s" % (src, prop, dst, inp))

def blk(sig, sec, inputs, name=None, comment=""):
    """inputs: {input_name: ('@', src[, prop]) | (value, units) | value}. Returns block or variable id."""
    if name and exists(name):
        return name
    b = notebook.add_block(resolve(sig), sec)["id"]
    try:
        for inp, v in inputs.items():
            if isinstance(v, tuple) and v and v[0] == "@":
                conn(v[1], v[2] if len(v) > 2 else "", b, inp)
            elif isinstance(v, tuple):
                notebook.set_block_input(b, inp, v[0], v[1])
            else:
                notebook.set_block_input(b, inp, v)
    except Exception:
        try:
            notebook.delete_block(b)   # don't leave a half-wired orphan behind
        except Exception:
            pass
        raise
    if name:
        b = notebook.add_variable(name, b)["id"]
    if comment:
        notebook.set_block_comment(b, comment)
    _log.append({"id": b, "sig": sig})
    return b

def state(bid):
    s = notebook.block_state(bid)
    return s.get("buildState"), s.get("error")

def flush_log(extra=None):
    with open(LOG, "w", encoding="utf-8") as f:
        json.dump({"blocks": _log, "extra": extra}, f, indent=1, default=str)

# ---------------------------------------------------------------- shared
def build_params():
    P = section("16 - Airframe Parameters")
    param("Frame pitch", 533, "mm", P, "Explorer key parameter. Frame count follows from fuselage length.")
    param("First frame station", 1000, "mm", P, "Frames are numbered from the nose datum, so a stretch adds frames at the tail.")
    param("Frame aft margin", 500, "mm", P)
    param("Frame depth", 100, "mm", P, "Notional frame envelope depth (radial).")
    param("Frame width", 25, "mm", P, "Notional frame envelope width (axial).")
    param("Section extent margin", 150, "mm", P)
    blk("add<real,real>", P, {"Operand A": ("@", "Fuselage radius"), "Operand B": ("@", "Section extent margin")},
        name="Fuselage section extent", comment="Half-size of each fuselage part's bounding box in y and z.")
    return P

# ---------------------------------------------------------------- frames
def build_frames():
    P = build_params()
    F = section("17 - Fuselage Structure")
    a = blk("subtract<real,real>", P, {"Operand A": ("@", "Fuselage length"), "Operand B": ("@", "First frame station")})
    b = blk("subtract<real,real>", P, {"Operand A": ("@", a), "Operand B": ("@", "Frame aft margin")})
    c = blk("divide<real,real>", P, {"Operand A": ("@", b), "Operand B": ("@", "Frame pitch")})
    blk("add<real,real>", P, {"Operand A": ("@", c), "Operand B": 1.0}, name="Frame count (real)",
        comment="floor((L - first - aft margin) / pitch) + 1 via the floor property.")
    blk("sequence<real,real,integer>", P, {"Start": ("@", "First frame station"), "Increment": ("@", "Frame pitch"),
        "Count": ("@", "Frame count (real)", "floor")}, name="Frame stations",
        comment="x of every frame, FR01 first. Same rule as spec/airframe_spec.py.")
    # shell between the OML and an inward offset of Frame depth
    blk("add<real_field,real_field>", F, {"Operand A": ("@", "FUSELAGE"), "Operand B": ("@", "Frame depth")},
        name="Fuselage frame-depth offset field")
    blk("max<real_field,real_field>", F, {"Operand A": ("@", "FUSELAGE"),
        "Operand B": ("@", "Fuselage frame-depth offset field", "negative")}, name="Frame shell field",
        comment="Shell between the OML and Frame depth inside it.")
    # one slab per station: |x - x_i| - w/2
    s1 = blk("subtract<real_field,real_field>", F, {"Operand A": ("@", "X field plane"), "Operand B": ("@", "Frame stations")})
    s2 = blk("abs<real_field>", F, {"Operand": ("@", s1)})
    blk("multiply<real,real>", P, {"Operand A": ("@", "Frame width"), "Operand B": 0.5}, name="Frame half width")
    blk("subtract<real_field,real_field>", F, {"Operand A": ("@", s2), "Operand B": ("@", "Frame half width")},
        name="Frame slab fields")
    blk("max<real_field,real_field>", F, {"Operand A": ("@", "Frame shell field"), "Operand B": ("@", "Frame slab fields")},
        name="Frame fields")
    # per-frame bounding boxes
    xlo = blk("subtract<real,real>", F, {"Operand A": ("@", "Frame stations"), "Operand B": ("@", "Frame width")})
    xhi = blk("subtract<real,real>", F, {"Operand A": ("@", "Frame stations"), "Operand B": ("@", "Frame width", "negative")})
    p1 = blk("point<real,real,real>", F, {"X": ("@", xlo), "Y": ("@", "Fuselage section extent", "negative"),
             "Z": ("@", "Fuselage section extent", "negative")})
    p2 = blk("point<real,real,real>", F, {"X": ("@", xhi), "Y": ("@", "Fuselage section extent"),
             "Z": ("@", "Fuselage section extent")})
    blk("create_bounding_box<point,point>", F, {"Point 1": ("@", p1), "Point 2": ("@", p2)}, name="Frame boxes")
    blk("set_bounding_box<real_field,bounding_box>", F, {"Scalar Field": ("@", "Frame fields"),
        "Bounding Box": ("@", "Frame boxes")}, name="FRAMES",
        comment="list<implicit>, one body per frame in station order: index k = FR(k+1).")
    return "FRAMES"

def x_slabs(stations, half_width, sec, name):
    """|x - x_i| - w/2 for every station in a list."""
    s1 = blk("subtract<real_field,real_field>", sec, {"Operand A": ("@", "X field plane"), "Operand B": ("@", stations)})
    s2 = blk("abs<real_field>", sec, {"Operand": ("@", s1)})
    return blk("subtract<real_field,real_field>", sec, {"Operand A": ("@", s2), "Operand B": ("@", half_width)}, name=name)

def x_boxes(stations, pad, zlo, zhi, sec, name):
    """Per-station bounding boxes: x_i -/+ pad, y in +/- section extent, z from zlo to zhi (ids or (v,u))."""
    xlo = blk("subtract<real,real>", sec, {"Operand A": ("@", stations), "Operand B": ("@", pad)})
    xhi = blk("subtract<real,real>", sec, {"Operand A": ("@", stations), "Operand B": ("@", pad, "negative")})
    p1 = blk("point<real,real,real>", sec, {"X": ("@", xlo), "Y": ("@", "Fuselage section extent", "negative"), "Z": zlo})
    p2 = blk("point<real,real,real>", sec, {"X": ("@", xhi), "Y": ("@", "Fuselage section extent"), "Z": zhi})
    return blk("create_bounding_box<point,point>", sec, {"Point 1": ("@", p1), "Point 2": ("@", p2)}, name=name)

def build_stringers():
    P = section("16 - Airframe Parameters"); F = section("17 - Fuselage Structure")
    param("Stringer count", 40, "", P, "Main stringers, evenly spaced around the circumference.")
    param("Stringer height", 30, "mm", P); param("Stringer width", 25, "mm", P)
    param("Stringer start station", 2500, "mm", P); param("Stringer aft margin", 4500, "mm", P)
    param("Full turn", 360, "deg", P)
    blk("divide<real,real>", P, {"Operand A": ("@", "Full turn"), "Operand B": ("@", "Stringer count")}, name="Stringer angle step")
    blk("multiply<real,real>", P, {"Operand A": ("@", "Stringer angle step"), "Operand B": 0.5}, name="Stringer first angle")
    blk("sequence<real,real,integer>", P, {"Start": ("@", "Stringer first angle"), "Increment": ("@", "Stringer angle step"),
        "Count": ("@", "Stringer count", "round")}, name="Stringer angles",
        comment="Angle of each stringer about the fuselage axis, STR01 first; half-step offset keeps the crown clear.")
    blk("subtract<real,real>", P, {"Operand A": ("@", "Fuselage length"), "Operand B": ("@", "Stringer aft margin")},
        name="Stringer end station")
    blk("add<real_field,real_field>", F, {"Operand A": ("@", "FUSELAGE"), "Operand B": ("@", "Stringer height")},
        name="Fuselage stringer-depth offset field")
    blk("max<real_field,real_field>", F, {"Operand A": ("@", "FUSELAGE"),
        "Operand B": ("@", "Fuselage stringer-depth offset field", "negative")}, name="Stringer band field")
    # crown tool: |y| <= w/2, z >= 0, start <= x <= end
    blk("multiply<real,real>", P, {"Operand A": ("@", "Stringer width"), "Operand B": 0.5}, name="Stringer half width")
    ay = blk("abs<real_field>", F, {"Operand": ("@", "Y field plane")})
    sy = blk("subtract<real_field,real_field>", F, {"Operand A": ("@", ay), "Operand B": ("@", "Stringer half width")})
    nz = blk("multiply<real_field,real_field>", F, {"Operand A": ("@", "Z field plane"), "Operand B": ("@", "Minus one")})
    t1 = blk("max<real_field,real_field>", F, {"Operand A": ("@", sy), "Operand B": ("@", nz)})
    # 6.3.3: a real into Operand A of a real_field op asks for the real overload; pass its 'scalar field' property.
    xa = blk("subtract<real_field,real_field>", F, {"Operand A": ("@", "Stringer start station", "scalar field"),
             "Operand B": ("@", "X field plane")})
    xb = blk("subtract<real_field,real_field>", F, {"Operand A": ("@", "X field plane"), "Operand B": ("@", "Stringer end station")})
    t2 = blk("max<real_field,real_field>", F, {"Operand A": ("@", xa), "Operand B": ("@", xb)})
    blk("max<real_field,real_field>", F, {"Operand A": ("@", t1), "Operand B": ("@", t2)}, name="Crown stringer tool field")
    blk("point<real,real,real>", P, {"X": (0.0, "mm"), "Y": (0.0, "mm"), "Z": ("@", "Barrel center Z")}, name="Fuselage axis origin")
    blk("rotate<spatial3d,point,vector,real>", F, {"Object": ("@", "Crown stringer tool field"),
        "Rotation Center": ("@", "Fuselage axis origin"), "Axis": [1.0, 0.0, 0.0], "Angle": ("@", "Stringer angles")},
        name="Stringer tool fields")
    blk("max<real_field,real_field>", F, {"Operand A": ("@", "Stringer band field"), "Operand B": ("@", "Stringer tool fields")},
        name="Stringer fields")
    pa = blk("point<real,real,real>", F, {"X": ("@", "Stringer start station"), "Y": ("@", "Fuselage section extent", "negative"),
             "Z": ("@", "Fuselage section extent", "negative")})
    pb = blk("point<real,real,real>", F, {"X": ("@", "Stringer end station"), "Y": ("@", "Fuselage section extent"),
             "Z": ("@", "Fuselage section extent")})
    blk("create_bounding_box<point,point>", F, {"Point 1": ("@", pa), "Point 2": ("@", pb)}, name="Stringer box")
    blk("set_bounding_box<real_field,bounding_box>", F, {"Scalar Field": ("@", "Stringer fields"),
        "Bounding Box": ("@", "Stringer box")}, name="STRINGERS",
        comment="list<implicit>, index k = STR(k+1). Stringers pass through the frames (clip joints, not clashes).")
    return "STRINGERS"

def build_floor_beams():
    P = section("16 - Airframe Parameters"); F = section("17 - Fuselage Structure")
    param("First floor beam frame index", 4, "", P, "0-based frame index of the first beam: ceil((3000 - first frame) / pitch). Update if pitch or floor start changes.")
    param("Floor beam aft margin", 6700, "mm", P); param("Floor height", -600, "mm", P, "Cabin floor, relative to the barrel centerline.")
    param("Floor beam depth", 150, "mm", P); param("Floor beam width", 40, "mm", P)
    k = blk("multiply<real,real>", P, {"Operand A": ("@", "Frame pitch"), "Operand B": ("@", "First floor beam frame index")})
    blk("add<real,real>", P, {"Operand A": ("@", "First frame station"), "Operand B": ("@", k)}, name="First floor beam station")
    a = blk("subtract<real,real>", P, {"Operand A": ("@", "Fuselage length"), "Operand B": ("@", "Floor beam aft margin")})
    b = blk("subtract<real,real>", P, {"Operand A": ("@", a), "Operand B": ("@", "First floor beam station")})
    c = blk("divide<real,real>", P, {"Operand A": ("@", b), "Operand B": ("@", "Frame pitch")})
    blk("add<real,real>", P, {"Operand A": ("@", c), "Operand B": 1.0}, name="Floor beam count (real)")
    blk("sequence<real,real,integer>", P, {"Start": ("@", "First floor beam station"), "Increment": ("@", "Frame pitch"),
        "Count": ("@", "Floor beam count (real)", "floor")}, name="Floor beam stations", comment="One beam per cabin frame; FBnn shares the frame number.")
    blk("multiply<real,real>", P, {"Operand A": ("@", "Floor beam depth"), "Operand B": 0.5}, name="Floor beam half depth")
    blk("multiply<real,real>", P, {"Operand A": ("@", "Floor beam width"), "Operand B": 0.5}, name="Floor beam half width")
    blk("subtract<real,real>", P, {"Operand A": ("@", "Floor height"), "Operand B": ("@", "Floor beam half depth")}, name="Floor beam center Z")
    z1 = blk("subtract<real_field,real_field>", F, {"Operand A": ("@", "Z field plane"), "Operand B": ("@", "Floor beam center Z")})
    z2 = blk("abs<real_field>", F, {"Operand": ("@", z1)})
    z3 = blk("subtract<real_field,real_field>", F, {"Operand A": ("@", z2), "Operand B": ("@", "Floor beam half depth")})
    blk("max<real_field,real_field>", F, {"Operand A": ("@", "Fuselage frame-depth offset field"), "Operand B": ("@", z3)},
        name="Floor beam section field", comment="Beam depth band at the floor, ending at the frames' inner faces.")
    x_slabs("Floor beam stations", "Floor beam half width", F, "Floor beam slab fields")
    blk("max<real_field,real_field>", F, {"Operand A": ("@", "Floor beam section field"), "Operand B": ("@", "Floor beam slab fields")},
        name="Floor beam fields")
    zlo = blk("subtract<real,real>", P, {"Operand A": ("@", "Floor height"), "Operand B": ("@", "Floor beam depth")})
    zlo = blk("subtract<real,real>", P, {"Operand A": ("@", zlo), "Operand B": (50.0, "mm")}, name="Floor beam box zmin")
    blk("add<real,real>", P, {"Operand A": ("@", "Floor height"), "Operand B": (50.0, "mm")}, name="Floor beam box zmax")
    x_boxes("Floor beam stations", "Floor beam width", ("@", "Floor beam box zmin"), ("@", "Floor beam box zmax"), F, "Floor beam boxes")
    blk("set_bounding_box<real_field,bounding_box>", F, {"Scalar Field": ("@", "Floor beam fields"),
        "Bounding Box": ("@", "Floor beam boxes")}, name="FLOOR BEAMS", comment="list<implicit>; seat tracks run along their tops.")
    return "FLOOR BEAMS"

def build_bulkheads():
    P = section("16 - Airframe Parameters"); F = section("17 - Fuselage Structure")
    param("Forward bulkhead station", 1800, "mm", P); param("Aft bulkhead margin", 6500, "mm", P)
    param("Bulkhead thickness", 30, "mm", P, "Notional flat pressure bulkheads.")
    blk("subtract<real,real>", P, {"Operand A": ("@", "Fuselage length"), "Operand B": ("@", "Aft bulkhead margin")}, name="Aft bulkhead station")
    blk("multiply<real,real>", P, {"Operand A": ("@", "Bulkhead thickness"), "Operand B": 0.5}, name="Bulkhead half thickness")
    out = []
    for nm, st in (("BHD-FWD", "Forward bulkhead station"), ("BHD-AFT", "Aft bulkhead station")):
        s1 = blk("subtract<real_field,real_field>", F, {"Operand A": ("@", "X field plane"), "Operand B": ("@", st)})
        s2 = blk("abs<real_field>", F, {"Operand": ("@", s1)})
        s3 = blk("subtract<real_field,real_field>", F, {"Operand A": ("@", s2), "Operand B": ("@", "Bulkhead half thickness")})
        f = blk("max<real_field,real_field>", F, {"Operand A": ("@", "FUSELAGE"), "Operand B": ("@", s3)})
        xlo = blk("subtract<real,real>", F, {"Operand A": ("@", st), "Operand B": ("@", "Bulkhead thickness")})
        xhi = blk("subtract<real,real>", F, {"Operand A": ("@", st), "Operand B": ("@", "Bulkhead thickness", "negative")})
        p1 = blk("point<real,real,real>", F, {"X": ("@", xlo), "Y": ("@", "Fuselage section extent", "negative"), "Z": ("@", "Fuselage section extent", "negative")})
        p2 = blk("point<real,real,real>", F, {"X": ("@", xhi), "Y": ("@", "Fuselage section extent"), "Z": ("@", "Fuselage section extent")})
        bb = blk("create_bounding_box<point,point>", F, {"Point 1": ("@", p1), "Point 2": ("@", p2)})
        out.append(blk("set_bounding_box<real_field,bounding_box>", F, {"Scalar Field": ("@", f), "Bounding Box": ("@", bb)}, name=nm))
    return out

def build_wing():
    """Spars, ribs and center wing box in the starter's undihedraled wing half-frame, then rotated by
    the same dihedral about Wing root LE and mirrored across Symmetry plane, like the fuel tanks."""
    P = section("16 - Airframe Parameters"); W = section("18 - Wing Structure")
    param("Spar web thickness", 20, "mm", P, "Notional spar envelope.")
    param("Rib thickness", 15, "mm", P); param("Rib pitch", 600, "mm", P, "Rib count follows from span.")
    param("Rib tip margin", 200, "mm", P)
    blk("multiply<real,real>", P, {"Operand A": ("@", "Spar web thickness"), "Operand B": 0.5}, name="Spar half thickness")
    blk("multiply<real,real>", P, {"Operand A": ("@", "Rib thickness"), "Operand B": 0.5}, name="Rib half thickness")
    blk("subtract<real,real>", P, {"Operand A": ("@", "Wing semispan"), "Operand B": ("@", "Rib tip margin")}, name="Wing structure tip Y")
    # region between the spars, inside the wing skin
    nf = blk("multiply<real_field,real_field>", W, {"Operand A": ("@", "Fore of front spar (tool)"), "Operand B": ("@", "Minus one")})
    na = blk("multiply<real_field,real_field>", W, {"Operand A": ("@", "Aft of rear spar (tool)"), "Operand B": ("@", "Minus one")})
    bs = blk("max<real_field,real_field>", W, {"Operand A": ("@", nf), "Operand B": ("@", na)})
    blk("max<real_field,real_field>", W, {"Operand A": ("@", "Wing skin inner field"), "Operand B": ("@", bs)}, name="Wing box field",
        comment="Inside the wing skin, aft of the front spar plane and fore of the rear spar plane (undihedraled half-frame).")
    # spanwise limits for the spars: R <= y <= tip
    ya = blk("subtract<real_field,real_field>", W, {"Operand A": ("@", "Fuselage radius", "scalar field"), "Operand B": ("@", "Y field plane")})
    yb = blk("subtract<real_field,real_field>", W, {"Operand A": ("@", "Y field plane"), "Operand B": ("@", "Wing structure tip Y")})
    blk("max<real_field,real_field>", W, {"Operand A": ("@", ya), "Operand B": ("@", yb)}, name="Outer wing span field")
    for nm, plane in (("Front spar", "Fore of front spar (tool)"), ("Rear spar", "Aft of rear spar (tool)")):
        a1 = blk("abs<real_field>", W, {"Operand": ("@", plane)})
        a2 = blk("subtract<real_field,real_field>", W, {"Operand A": ("@", a1), "Operand B": ("@", "Spar half thickness")})
        a3 = blk("max<real_field,real_field>", W, {"Operand A": ("@", "Wing skin inner field"), "Operand B": ("@", a2)})
        a4 = blk("max<real_field,real_field>", W, {"Operand A": ("@", a3), "Operand B": ("@", "Outer wing span field")})
        blk("set_bounding_box<real_field,bounding_box>", W, {"Scalar Field": ("@", a4), "Bounding Box": ("@", "Wing half", "bounding box")},
            name=nm + " (local)")
    # ribs: y_i = R + k * pitch up to the tip margin
    a = blk("subtract<real,real>", P, {"Operand A": ("@", "Wing structure tip Y"), "Operand B": ("@", "Fuselage radius")})
    b = blk("divide<real,real>", P, {"Operand A": ("@", a), "Operand B": ("@", "Rib pitch")})
    blk("add<real,real>", P, {"Operand A": ("@", b), "Operand B": 1.0}, name="Rib count per wing (real)")
    blk("sequence<real,real,integer>", P, {"Start": ("@", "Fuselage radius"), "Increment": ("@", "Rib pitch"),
        "Count": ("@", "Rib count per wing (real)", "floor")}, name="Rib stations", comment="Local y of each rib, RIB01 at the side of body.")
    r1 = blk("subtract<real_field,real_field>", W, {"Operand A": ("@", "Y field plane"), "Operand B": ("@", "Rib stations")})
    r2 = blk("abs<real_field>", W, {"Operand": ("@", r1)})
    blk("subtract<real_field,real_field>", W, {"Operand A": ("@", r2), "Operand B": ("@", "Rib half thickness")}, name="Rib slab fields")
    blk("max<real_field,real_field>", W, {"Operand A": ("@", "Wing box field"), "Operand B": ("@", "Rib slab fields")}, name="Rib fields")
    blk("set_bounding_box<real_field,bounding_box>", W, {"Scalar Field": ("@", "Rib fields"), "Bounding Box": ("@", "Wing half", "bounding box")},
        name="Ribs (local)")
    # center wing box half: 0 <= y <= R
    c1 = blk("subtract<real_field,real_field>", W, {"Operand A": ("@", "Y field plane"), "Operand B": ("@", "Fuselage radius")})
    c2 = blk("multiply<real_field,real_field>", W, {"Operand A": ("@", "Y field plane"), "Operand B": ("@", "Minus one")})
    c3 = blk("max<real_field,real_field>", W, {"Operand A": ("@", c1), "Operand B": ("@", c2)})
    c4 = blk("max<real_field,real_field>", W, {"Operand A": ("@", "Wing box field"), "Operand B": ("@", c3)})
    blk("set_bounding_box<real_field,bounding_box>", W, {"Scalar Field": ("@", c4), "Bounding Box": ("@", "Wing half", "bounding box")},
        name="Center wing box half (local)")
    # place: rotate by dihedral (right), mirror (left)
    out = {}
    for local, right, left in (("Front spar (local)", "FS-R", "FS-L"), ("Rear spar (local)", "RS-R", "RS-L"),
                               ("Ribs (local)", "RIBS-R", "RIBS-L"), ("Center wing box half (local)", "CWB-R", "CWB-L")):
        blk("rotate<spatial3d,point,vector,real>[1.1.0]".split("[")[0], W, {"Object": ("@", local), "Rotation Center": ("@", "Wing root LE"),
            "Axis": [1.0, 0.0, 0.0], "Angle": ("@", "Wing dihedral")}, name=right)
        blk("mirror_body<implicit,plane>", W, {"Body": ("@", right), "Plane": ("@", "Symmetry plane")}, name=left)
        out[right] = left
    return out

def display_union(list_var, name, sec_name="19 - Airframe Display"):
    D = section(sec_name)
    return blk("boolean_union<blend_enum,real_field,list<implicit>>", D, {"Bodies": ("@", list_var)}, name=name)
