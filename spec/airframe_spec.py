"""Airframe spec: the source of truth for structural part placement.

Key parameters come from the starter notebook's inputs (L, D, span, sweep, dihedral) and the
challenge explorer (frame pitch, stringers, spars, rib pitch, floor, bulkheads). The nTop notebook
computes the same placements from the same parameters with list processing; this file gives
every part a stable id so the instance table can be diffed between versions.

    python spec/airframe_spec.py                  # baseline, writes spec/instances_baseline.csv
    python spec/airframe_spec.py --dL 2000        # fuselage +2,000 mm, writes instances_dL+2000.csv

Units: mm, degrees. Axes match the starter: x aft from the nose tip, y right, z up,
barrel centerline at z = 0.
"""
from __future__ import annotations

import argparse
import csv
import math
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Params:
    # starter notebook inputs
    L: float = 37500.0          # fuselage length
    D: float = 3950.0           # fuselage diameter
    span: float = 34000.0       # tip to tip
    le_sweep: float = 27.0      # deg
    dihedral: float = 5.0       # deg
    # starter internal variables
    wing_x: float = 13500.0     # root LE station (fixed from nose)
    root_chord: float = 6000.0
    tip_chord: float = 1500.0
    # explorer structural parameters
    frame_pitch: float = 533.0
    frame_first: float = 1000.0
    frame_aft_margin: float = 500.0
    stringers: int = 40
    stringer_x0: float = 2500.0
    stringer_aft_margin: float = 4500.0     # 33,000 at L = 37,500
    floor_z: float = -600.0
    floor_x0: float = 3000.0
    floor_aft_margin: float = 6700.0        # 30,800 at L = 37,500
    fwd_bulkhead_x: float = 1800.0
    aft_bulkhead_margin: float = 6500.0     # 31,000 at L = 37,500
    front_spar: float = 0.15
    rear_spar: float = 0.65
    rib_pitch: float = 600.0
    rib_tip_margin: float = 200.0
    # notional section envelopes (not to sizing)
    frame_depth: float = 100.0
    frame_width: float = 25.0
    stringer_height: float = 30.0
    stringer_width: float = 25.0
    beam_depth: float = 150.0
    beam_width: float = 40.0
    bulkhead_thickness: float = 30.0
    spar_thickness: float = 20.0
    rib_thickness: float = 15.0
    skin_thickness: float = 2.0
    density_al: float = 2.78e-6             # kg/mm3, 2024-T3
    stretch: dict = field(default_factory=dict)

    @property
    def R(self) -> float:
        return self.D / 2

    @property
    def semi(self) -> float:
        return self.span / 2


def stations(p: Params) -> dict[str, list]:
    frames, x = [], p.frame_first
    while x <= p.L - p.frame_aft_margin + 1e-6:
        frames.append(x)
        x += p.frame_pitch
    beams = [x for x in frames if p.floor_x0 <= x <= p.L - p.floor_aft_margin]
    stringer_angles = [360.0 / p.stringers * (k + 0.5) for k in range(p.stringers)]
    ribs, y = [], p.R
    while y <= p.semi - p.rib_tip_margin + 1e-6:
        ribs.append(y)
        y += p.rib_pitch
    return {
        "frames": frames,
        "beams": beams,
        "stringer_angles": stringer_angles,
        "stringer_x": [p.stringer_x0, p.L - p.stringer_aft_margin],
        "bulkheads": [p.fwd_bulkhead_x, p.L - p.aft_bulkhead_margin],
        "ribs_y": ribs,
    }


def instances(p: Params) -> list[dict]:
    """One row per part occurrence. Ids are keyed to the nose datum so they survive a stretch."""
    s = stations(p)
    rows = []
    for k, x in enumerate(s["frames"]):
        rows.append(dict(id=f"FR{k + 1:02d}", family="frame", subsystem="fuselage_structure",
                         x=round(x, 1), y=0, z=0, param=""))
    for k, x in enumerate(s["beams"]):
        fr = s["frames"].index(x) + 1
        rows.append(dict(id=f"FB{fr:02d}", family="floor_beam", subsystem="fuselage_structure",
                         x=round(x, 1), y=0, z=p.floor_z, param=f"frame=FR{fr:02d}"))
    for k, a in enumerate(s["stringer_angles"]):
        rows.append(dict(id=f"STR{k + 1:02d}", family="stringer", subsystem="fuselage_structure",
                         x=round(s["stringer_x"][0], 1), y=round(p.R * math.sin(math.radians(a)), 1),
                         z=round(p.R * math.cos(math.radians(a)), 1),
                         param=f"angle={a:.1f};x1={s['stringer_x'][1]:.0f}"))
    for name, x in zip(("BHD-FWD", "BHD-AFT"), s["bulkheads"]):
        rows.append(dict(id=name, family="bulkhead", subsystem="fuselage_structure",
                         x=round(x, 1), y=0, z=0, param=""))
    for side, sgn in (("R", 1), ("L", -1)):
        for spar, f in (("FS", p.front_spar), ("RS", p.rear_spar)):
            rows.append(dict(id=f"{spar}-{side}", family="spar", subsystem="wing_structure",
                             x=p.wing_x, y=sgn * p.R, z=0, param=f"chord_frac={f}"))
        for k, y in enumerate(s["ribs_y"]):
            rows.append(dict(id=f"RIB{k + 1:02d}-{side}", family="rib", subsystem="wing_structure",
                             x=p.wing_x, y=round(sgn * y, 1), z=0, param="local y before dihedral"))
    rows.append(dict(id="CWB", family="center_wing_box", subsystem="wing_structure",
                     x=p.wing_x, y=0, z=0, param="between spars, |y| <= R"))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dL", type=float, default=0.0, help="fuselage length change, mm")
    a = ap.parse_args()
    p = Params(L=Params().L + a.dL)
    rows = instances(p)
    tag = "baseline" if a.dL == 0 else f"dL{a.dL:+.0f}"
    out = Path(__file__).with_name(f"instances_{tag}.csv")
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    s = stations(p)
    counts = {}
    for r in rows:
        counts[r["family"]] = counts.get(r["family"], 0) + 1
    print(f"L = {p.L:.0f} mm -> {len(rows)} parts: {counts}")
    print(f"frames {s['frames'][0]:.0f}..{s['frames'][-1]:.0f}, ribs per wing {len(s['ribs_y'])}, "
          f"bulkheads {s['bulkheads']}, wrote {out.name}")


if __name__ == "__main__":
    main()
