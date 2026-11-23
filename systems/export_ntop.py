"""Export the routed systems as one STL per system colour (true diameters, tapered bundles, clamps), plus the
cabin interior and the systems equipment, for import into the nTop notebook. Writes systems/ntop_import/*.stl
and groups.json (group -> file, colour, route count)."""
import json, sys
from pathlib import Path
import numpy as np
import vtk

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from catalog import COL
from render import tube, dprofile, polydata
from meshes import M, seat
from aircraft import Aircraft, Params

NAMES = {"S1": "Side 1 technical wiring", "S2": "Side 2 technical wiring", "PWR": "Power feeders", "CAB": "Cabin systems wiring",
         "IFE": "IFE and seat power", "ECS": "Air-conditioning ducts", "HYD-G": "Hydraulic green", "HYD-B": "Hydraulic blue",
         "HYD-Y": "Hydraulic yellow", "FUEL": "APU fuel line", "WATER": "Potable water", "WASTE": "Vacuum waste",
         "OXY": "Crew oxygen", "PITOT": "Pitot-static"}


def key_of(color):
    return min(COL, key=lambda k: sum((a - b) ** 2 for a, b in zip(COL[k], color)))


def write_stl(pd, path):
    tri = vtk.vtkTriangleFilter(); tri.SetInputData(pd); tri.Update()
    clean = vtk.vtkCleanPolyData(); clean.SetInputData(tri.GetOutput()); clean.Update()
    w = vtk.vtkSTLWriter(); w.SetFileName(str(path)); w.SetFileTypeToBinary(); w.SetInputData(clean.GetOutput()); w.Write()
    return clean.GetOutput().GetNumberOfPolys()


def clamps(r, scale=1.0):
    app = vtk.vtkAppendPolyData(); P = np.array(r["points"]); n = 0
    for c in np.array(r.get("clamp_pts") or [])[1:-1]:
        i = int(np.argmin(np.linalg.norm(P - c, axis=1)))
        t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
        if np.linalg.norm(t) < 1e-6: continue
        rr = r["dia"] / 2 * 1.18 + 1.5
        cs = vtk.vtkCylinderSource(); cs.SetRadius(rr); cs.SetHeight(max(8.0, rr * 0.6)); cs.SetResolution(12); cs.CappingOn()
        tr = vtk.vtkTransform(); tr.Translate(*c)
        t = t / np.linalg.norm(t); y = np.array([0, 1.0, 0]); ax = np.cross(y, t)
        ang = np.degrees(np.arccos(np.clip(y @ t, -1, 1)))
        if np.linalg.norm(ax) > 1e-6: tr.RotateWXYZ(ang, *ax)
        tf = vtk.vtkTransformPolyDataFilter(); tf.SetInputConnection(cs.GetOutputPort()); tf.SetTransform(tr); tf.Update()
        app.AddInputData(tf.GetOutput()); n += 1
    if n: app.Update(); return app.GetOutput(), n
    return None, 0


def main(tag="L37500_p787"):
    S = json.load(open(HERE / "out" / f"systems_{tag}.json"))
    out = HERE / "ntop_import"; out.mkdir(exist_ok=True)
    groups = {}
    for r in S["routes"]:
        groups.setdefault(key_of(r["color"]), []).append(r)
    info = {}
    allclamps = vtk.vtkAppendPolyData(); ncl = 0
    for k, rs in groups.items():
        app = vtk.vtkAppendPolyData()
        for r in rs:
            pts = np.array(r["points"])
            app.AddInputData(tube(pts, dprofile(r, pts), 16))
            c, n = clamps(r)
            if c is not None: allclamps.AddInputData(c); ncl += n
        app.Update()
        fn = f"{k}.stl"
        tris = write_stl(app.GetOutput(), out / fn)
        info[k] = dict(name=f"{NAMES[k]} ({len(rs)} routes)", file=fn, color=COL[k], routes=len(rs),
                       length_m=round(sum(r["length_mm"] for r in rs) / 1000, 1), triangles=tris)
        print(k, info[k]["name"], tris)
    allclamps.Update()
    info["CLAMPS"] = dict(name=f"Clamps ({ncl})", file="CLAMPS.stl", color=(0.33, 0.35, 0.40), routes=0,
                          triangles=write_stl(allclamps.GetOutput(), out / "CLAMPS.stl"))
    # equipment and cabin
    P = S["summary"]["params"]; ac = Aircraft(Params(L=P["L"], seat_pitch=P["seat_pitch"], biz_rows=P["biz_rows"]))
    eq, cab = M(), M()
    for it in S["items"]:
        fam = it["family"]; lo, hi = np.array(it["lo"]), np.array(it["hi"])
        if fam.startswith("seat_"):
            seat(cab, lo[0], lo[1], hi[1], fam[-1])
        elif fam in ("overhead_bin", "galley", "lavatory"):
            cab.box(lo, hi)
        elif fam in ("cockpit_seat", "cockpit_panel", "cockpit_bulkhead", "class_divider", "cargo_hold"):
            continue
        elif it["frame"] == "w":
            for s in (1, -1):
                m = M(); m.box(lo, hi); v, f = m.out()
                eq.add(ac.to_wing_global(v, s), f if s > 0 else f[:, ::-1])
        else:
            eq.box(lo, hi)
    for row in ac.rows:
        for s in (-1, 1):
            eq.box([row["x"] + 150, s * 1000 - 130, 740], [row["x"] + 600, s * 1000 + 130, 790])        # PSU
            yc = s * (960.0 if row["cls"] == "Y" else 1105.0)
            eq.box([row["x"] + 260, yc - 120, -590], [row["x"] + 480, yc + 120, -500])               # seat box
    for nm, m, col in (("EQUIPMENT", eq, (0.22, 0.23, 0.27)), ("CABIN", cab, (0.30, 0.38, 0.55))):
        v, f = m.out()
        tris = write_stl(polydata(v, f), out / f"{nm}.stl")
        info[nm] = dict(name="Systems equipment, PSUs and seat boxes" if nm == "EQUIPMENT" else "Cabin: seats, bins, galleys, lavatories",
                        file=f"{nm}.stl", color=col, routes=0, triangles=tris)
    json.dump(info, open(out / "groups.json", "w"), indent=1)
    print("groups", len(info))


if __name__ == "__main__":
    main(*(sys.argv[1:] or []))
