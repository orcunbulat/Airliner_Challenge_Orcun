"""Analytic distance fields that mirror the airframe blocks in the nTop notebook (console/airframe_lib.py),
plus the nTop-sampled fields (fields.py). Negative = inside. Units mm. Used by the router for fast,
vectorized clearance; every accepted route is re-checked against the real nTop bodies afterwards."""
import math
import numpy as np
from fields import Field, fuselage

# --- mirrored notebook parameters (from harness_params: baseline or the live notebook) ---------
from harness_params import P, L
FRAME_X = 1000.0 + 533.0 * np.arange(int((L - 500.0 - 1000.0) // 533.0) + 1)
_B0 = 1000.0 + 533.0 * 4
BEAM_X = _B0 + 533.0 * np.arange(int((L - 6700.0 - _B0) // 533.0) + 1)
FRAME_DEPTH, FRAME_HW = 100.0, 12.5
STR_H, STR_HW, STR_X0, STR_X1 = 30.0, 12.5, 2500.0, L - 4500.0
STR_ANG = np.radians(4.5 + 9.0 * np.arange(40))
FLOOR_Z, BEAM_D, BEAM_HW = -600.0, 150.0, 20.0
BHD_X, BHD_HT = (1800.0, L - 6500.0), 15.0
WING_C = np.array(P["C"], float); DIHEDRAL = math.radians(float(P["dihedral_deg"]))
K1, D1 = np.array(P["K1"], float), np.array(P["D1"], float)
K2, D2 = np.array(P["K2"], float), np.array(P["D2"], float)
R_FUS = 1975.0
N1 = np.array([D1[1], -D1[0], 0.0]) / np.linalg.norm(D1)      # fore-of-front-spar plane: < 0 ahead of it
N2 = np.array([-D2[1], D2[0], 0.0]) / np.linalg.norm(D2)      # aft-of-rear-spar plane: < 0 aft of it

W = Field("wing_inner_local")
KO = Field("keepout")


def to_wing_local(p):
    """Global -> undihedraled right-wing frame (left side mirrored)."""
    p = np.atleast_2d(p).astype(float).copy()
    p[:, 1] = np.abs(p[:, 1])
    dy, dz = p[:, 1] - WING_C[1], p[:, 2] - WING_C[2]
    c, s = math.cos(DIHEDRAL), math.sin(DIHEDRAL)
    q = p.copy()
    q[:, 1] = WING_C[1] + dy * c + dz * s
    q[:, 2] = WING_C[2] - dy * s + dz * c
    return q


def to_wing_global(q, side=1):
    q = np.atleast_2d(q).astype(float)
    dy, dz = q[:, 1] - WING_C[1], q[:, 2] - WING_C[2]
    c, s = math.cos(DIHEDRAL), math.sin(DIHEDRAL)
    p = q.copy()
    p[:, 1] = side * (WING_C[1] + dy * c - dz * s)
    p[:, 2] = WING_C[2] + dy * s + dz * c
    return p


def nearest(vals, x):
    i = np.clip(np.searchsorted(vals, x), 1, len(vals) - 1)
    return np.where(np.abs(x - vals[i - 1]) < np.abs(x - vals[i]), vals[i - 1], vals[i])


def structure(p, bhd_windows=()):
    """min over frames, stringers, floor beams, bulkheads (with penetration windows), center wing box."""
    p = np.atleast_2d(p).astype(float)
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    F = fuselage(p)
    frames = np.maximum.reduce([F, -(F + FRAME_DEPTH), np.abs(x - nearest(FRAME_X, x)) - FRAME_HW])
    phi = np.arctan2(-y, z) % (2 * np.pi)
    k = np.round((phi - STR_ANG[0]) / np.radians(9.0)) % 40
    th = STR_ANG[k.astype(int)]
    yl = y * np.cos(th) + z * np.sin(th); zl = -y * np.sin(th) + z * np.cos(th)
    tool = np.maximum.reduce([np.abs(yl) - STR_HW, -zl, STR_X0 - x, x - STR_X1])
    stringers = np.maximum.reduce([F, -(F + STR_H), tool])
    beams = np.maximum.reduce([F + FRAME_DEPTH, np.abs(z - (FLOOR_Z - BEAM_D / 2)) - BEAM_D / 2,
                               np.abs(x - nearest(BEAM_X, x)) - BEAM_HW])
    bhd = np.full(len(p), 1e4)
    for bx in BHD_X:
        b = np.maximum(F, np.abs(x - bx) - BHD_HT)
        for (wy, wz, wr, _) in [w for w in bhd_windows if abs(w[3] - bx) < 1]:
            b = np.maximum(b, wr - np.hypot(y - wy, z - wz))      # hole through the plate
        bhd = np.minimum(bhd, b)
    q = to_wing_local(p)
    box = np.maximum.reduce([W(q, outside=1e4), q @ (-N1) + K1 @ N1, q @ (-N2) + K2 @ N2])
    cwb = np.maximum(box, q[:, 1] - R_FUS)
    return np.minimum.reduce([frames, stringers, beams, bhd, cwb])


def box_sdf(p, lo, hi):
    p = np.atleast_2d(p); c = (np.asarray(lo) + hi) / 2; h = (np.asarray(hi) - lo) / 2
    d = np.abs(p - c) - h
    return np.linalg.norm(np.maximum(d, 0), axis=1) + np.minimum(d.max(axis=1), 0)


def wing_le_domain(p):
    """< 0 inside the wing skin and ahead of the front spar (leading-edge bay)."""
    q = to_wing_local(p)
    return np.maximum(W(q, outside=1e4), q @ N1 - K1 @ N1 + 10.0)
