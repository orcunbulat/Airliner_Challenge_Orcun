"""Export the routed systems for nTop as native implicit geometry: one thick-lattice graph (.ltcx) per system colour,
every route a chain of beams along its centreline with the bundle radius at each node (tapers where circuits peel off),
plus one graph for the clamps (a short beam along the route at every clamp). nTop builds each with
implicit_from_thick_lattice, so the tubes are exact implicits, not meshes.
Writes systems/ntop_implicit/<KEY>.ltcx, import_recipe.json and groups.json."""
import json, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from catalog import COL
from export_ntop import NAMES, key_of
from render import dprofile

OUT = HERE / "ntop_implicit"
FWD = str(OUT).replace("\\", "/")          # nTop's recipe import un-escapes backslashes ("\t" -> tab)


# Display families (nTop renders at most ~10 implicit bodies at once; structure uses 3 of them)
FAMILIES = {"S1": ("SIDE1", "Side 1 technical wiring"), "S2": ("SIDE2", "Side 2 technical wiring"),
            "CAB": ("CABIN-W", "Cabin, IFE and seat-power wiring"), "IFE": ("CABIN-W", "Cabin, IFE and seat-power wiring"),
            "PWR": ("PWR", "Power feeders"),
            "HYD-G": ("HYD", "Hydraulic lines (green, blue, yellow)"), "HYD-B": ("HYD", "Hydraulic lines (green, blue, yellow)"),
            "HYD-Y": ("HYD", "Hydraulic lines (green, blue, yellow)"),
            "ECS": ("AIR", "Air-conditioning ducts and pitot-static"), "PITOT": ("AIR", "Air-conditioning ducts and pitot-static"),
            "FUEL": ("FLUID", "Fuel, water, waste and oxygen lines"), "WATER": ("FLUID", "Fuel, water, waste and oxygen lines"),
            "WASTE": ("FLUID", "Fuel, water, waste and oxygen lines"), "OXY": ("FLUID", "Fuel, water, waste and oxygen lines")}
FAM_COLOUR = {"SIDE1": COL["S1"], "SIDE2": COL["S2"], "CABIN-W": COL["CAB"], "PWR": COL["PWR"], "HYD": COL["HYD-G"],
              "AIR": COL["ECS"], "FLUID": COL["WATER"]}


def write_ltcx(path, nodes, rads, beams):
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<graph id="0" name="" units="mm" type="rnd">\n    <nodegroup>\n')
        for i, (p, r) in enumerate(zip(nodes, rads)):
            f.write(f'        <node id="{i}" x="{p[0]:.3f}" y="{p[1]:.3f}" z="{p[2]:.3f}" r="{r:.3f}"/>\n')
        f.write('    </nodegroup>\n    <beamgroup>\n')
        for i, (a, b) in enumerate(beams):
            f.write(f'        <beam id="{i}" n1="{a}" n2="{b}"/>\n')
        f.write('    </beamgroup>\n</graph>\n')


def main(tag="L37500_p787"):
    S = json.load(open(HERE / "out" / f"systems_{tag}.json"))
    OUT.mkdir(exist_ok=True)
    groups = {}
    for r in S["routes"]:
        if r.get("points"):
            groups.setdefault(FAMILIES[key_of(r["color"])][0], []).append(r)
    info, body = {}, []
    cn, cr, cb = [], [], []
    for k, rs in groups.items():
        nodes, rads, beams = [], [], []
        for r in rs:
            P = np.asarray(r["points"], float)
            keep = np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 0.05]
            P = P[keep]; R = dprofile(r, P)
            base = len(nodes)
            nodes += list(P); rads += list(R); beams += [(base + i, base + i + 1) for i in range(len(P) - 1)]
            for c in np.asarray(r.get("clamp_pts") or [])[1:-1]:          # clamps: a short collar on the route
                i = int(np.argmin(np.linalg.norm(P - c, axis=1)))
                t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
                if np.linalg.norm(t) < 1e-6: continue
                t /= np.linalg.norm(t); rr = r["dia"] / 2 * 1.18 + 1.5; h = max(8.0, rr * 0.6) / 2
                j = len(cn); cn += [c - t * h, c + t * h]; cr += [rr, rr]; cb.append((j, j + 1))
        fn = f"{k}.ltcx"
        write_ltcx(OUT / fn, nodes, rads, beams)
        fam = next(v[1] for v in FAMILIES.values() if v[0] == k)
        name = f"{fam} ({len(rs)} route{'s' if len(rs) > 1 else ''})"
        info[k] = dict(name=name, file=fn, color=FAM_COLOUR[k], routes=len(rs), nodes=len(nodes), beams=len(beams),
                       length_m=round(sum(r["length_mm"] for r in rs) / 1000, 1))
        print(k, name, len(nodes), "nodes")
    write_ltcx(OUT / "CLAMPS.ltcx", cn, cr, cb)
    info["CLAMPS"] = dict(name=f"Clamps ({len(cb)})", file="CLAMPS.ltcx", color=(0.33, 0.35, 0.40), routes=0, nodes=len(cn), beams=len(cb))
    for k, e in info.items():
        body.append({"contents": {"func": "import_thick_lattice<file_path>", "type": "thick_lattice", "id": f"t_{k}",
                                  "name": "import_thick_lattice", "inputs": [{"type": "file_path", "value": {"val": f"{FWD}/{e['file']}"}}]},
                     "id": f"inst_{k}", "name": f"{e['name']} graph", "type": "thick_lattice", "variable": True})
    json.dump({"description": "", "displayname": "", "inputs": [], "namespaces": [], "name": "systems_implicit_import",
               "version": [1, 0, 0], "body": body}, open(OUT / "import_recipe.json", "w"), indent=1)
    # equipment and cabin are generated boxes (not implicits): exported by export_ntop.py as STL, imported as meshes
    imp = str(HERE / "ntop_import").replace("\\", "/")
    boxes = [("EQUIPMENT", "Systems equipment, PSUs and seat boxes"), ("CABIN", "Cabin interior (seats, bins, galleys, lavatories)")]
    json.dump({"description": "", "displayname": "", "inputs": [], "namespaces": [], "name": "systems_boxes_import", "version": [1, 0, 0],
               "body": [{"contents": {"func": "import_mesh<file_path,unit_length_enum>[1.1.0]", "type": "mesh", "id": f"m_{k}", "name": "import_mesh",
                                      "inputs": [{"type": "file_path", "value": {"val": f"{imp}/{k}.stl"}}, {"type": "unit_length_enum", "value": {"id": "mm"}}]},
                         "id": f"inst_{k}", "name": nm, "type": "mesh", "variable": True} for k, nm in boxes]},
              open(OUT / "boxes_recipe.json", "w"), indent=1)
    json.dump(info, open(OUT / "groups.json", "w"), indent=1)
    print("groups", len(info), "clamps", len(cb))


if __name__ == "__main__":
    main(*(sys.argv[1:] or []))
