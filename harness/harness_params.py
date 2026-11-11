"""Geometry inputs for the router. The live adapter passes them (from the notebook) through HARNESS_PARAMS;
the defaults are the baseline notebook values (L = 37,500 mm)."""
import json, os

P = {
    "L": 37500.0,                                   # Fuselage length (notebook input)
    "dihedral_deg": 5.0,                            # Wing dihedral (notebook input)
    "C": [13500.0, 0.0, -1400.0],                   # Wing root LE
    "K1": [16976.92496, 5950.0, -1400.0], "D1": [5410.00768, 11050.0, 0.0],   # front spar kink point, direction
    "K2": [18461.08675, 5950.0, -1400.0], "D2": [4675.84589, 11050.0, 0.0],   # rear spar kink point, direction
}
P.update(json.loads(os.environ.get("HARNESS_PARAMS", "{}")))
L = float(P["L"])
