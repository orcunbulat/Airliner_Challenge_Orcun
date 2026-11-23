"""View spec for tools/ntop_patch_view.py: system implicits by colour, graphs hidden, boxes, OML Viz translucent,
holed structure, final geometry hidden. Writes ntop_implicit/colour_spec.json."""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
G = json.load(open(HERE / "ntop_implicit" / "groups.json"))
old = json.load(open(HERE / "ntop_import" / "colour_spec_full.json"))
spec = {}
for k, e in G.items():
    spec[e["name"]] = {"color": list(e["color"]), "opacity": 1.0, "visible": True}
    spec[e["name"] + " graph"] = {"visible": False}
spec["Systems equipment, PSUs and seat boxes"] = {"color": [0.22, 0.23, 0.27], "opacity": 1.0, "visible": True}
for k in ("Frames (display)", "Stringers (display)", "Floor beams with systems holes", "Bulkheads with grommet holes",
          "Ribs R (display)", "Ribs L (display)", "Spars and center box (display)", "Systems holes: floor beams"):
    spec[k] = {"visible": False}
spec["Fuselage structure (display)"] = {"color": [0.62, 0.65, 0.70], "opacity": 1.0, "visible": True}
spec["Wing structure (display)"] = {"color": [0.55, 0.58, 0.64], "opacity": 1.0, "visible": True}
for k in [n for n in spec if n.startswith("Clamps")]:
    spec[k]["visible"] = False
for k in ("Cabin interior (seats, bins, galleys, lavatories)", "OML Viz", "Airliner final geometry"):
    spec[k] = old[k]
json.dump(spec, open(HERE / "ntop_implicit" / "colour_spec.json", "w"), indent=1)
print(len(spec))
