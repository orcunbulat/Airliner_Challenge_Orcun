"""Systems catalog: every harness, duct and line in the aircraft, generated from the aircraft layout.

Each route is a dict:
  name, kind ('trunk' | 'branch'), parent, ata, system, cls, color, zones, side, waypoints, wires, dia, bend,
  ends (equipment ids its ends mate with), consumer.
Waypoints: ('conn', p, d, lead)  connector with a straight lead along d
           ('pass', p, d, length) fixed straight penetration (bulkhead grommet, wing-root pass)
           ('tap',)               start on the parent route, at the point closest to the consumer
Wire bundles are sized from a wire list (consumer -> wires); fluid lines and ducts have fixed diameters.

Rules (AC 43.13-1B / A320-style practice, public sources):
  wiring bend >= 10 x largest wire OD and >= 3 x bundle OD; tube bends >= 3 x OD; ducts >= 1.5 x OD
  >= 9.5 mm (3/8 in) to structure; clamps at every frame crossing, <= 610 mm (24 in) apart
  segregation: side 1 (left, orange) / side 2 (right, purple); power feeders >= 50 mm from signal wiring;
  wiring >= 50 mm from fluid lines and above them; oxygen >= 50 mm from wiring and fluids.
"""
from __future__ import annotations
import math
import numpy as np

# wire OD (mm) and mass (g/m), MIL-W-22759-class
AWG = {24: (1.07, 3.7), 22: (1.24, 5.5), 20: (1.47, 8.3), 18: (1.70, 12.0), 16: (1.98, 17.0), 14: (2.36, 26.0),
       12: (2.84, 40.0), 10: (3.56, 62.0), 8: (4.75, 100.0), 4: (7.2, 245.0), 2: (8.9, 380.0), "1/0": (11.1, 600.0),
       "CAT6A": (6.0, 48.0)}

COL = {
    "S1": (1.00, 0.55, 0.05), "S2": (0.62, 0.32, 0.98), "PWR": (0.93, 0.12, 0.14), "CAB": (0.00, 0.82, 0.92),
    "IFE": (0.98, 0.36, 0.72), "HYD-G": (0.10, 0.78, 0.28), "HYD-B": (0.16, 0.42, 1.00), "HYD-Y": (1.00, 0.86, 0.05),
    "ECS": (0.80, 0.83, 0.88), "WATER": (0.45, 0.82, 1.00), "WASTE": (0.58, 0.40, 0.22), "FUEL": (0.66, 0.10, 0.28),
    "OXY": (0.72, 1.00, 0.55), "PITOT": (0.98, 0.97, 0.92),
}

# consumer wire lists: (count, gauge)
WIRES = {
    "PSU": [(8, 24), (2, 20)], "SEB": [(1, "CAT6A"), (3, 16)], "DOOR": [(6, 22)], "SMOKE": [(4, 22)],
    "LAV": [(4, 22), (3, 16)], "ATT": [(12, 24), (2, 20)], "GALLEY-CTL": [(8, 22)],
    "LDG-LIGHT": [(2, 12)], "FUEL-PUMPS": [(6, 12), (4, 22)], "PYLON": [(40, 22), (6, 20)], "WAI-VALVE": [(3, 20)],
    "SLAT": [(6, 24)], "WTB": [(4, 20)], "NAV-LIGHT": [(4, 16), (2, 20)],
    "SPOILER": [(8, 22)], "FLAP-SENSOR": [(6, 24)], "AIL-ACT": [(10, 22)],
    "THS": [(16, 22)], "ELEV": [(12, 22)], "RUD": [(10, 22)], "APU-ECB": [(30, 22), (4, 16)], "TAIL-LIGHTS": [(4, 16)],
    "GEN-FEEDER": [(4, "1/0"), (6, 22)], "GALLEY-FEEDER": [(4, 4), (4, 22)], "EXT-PWR": [(4, "1/0"), (2, 20)],
}

FLUID = {   # cls, diameter, bend radius
    "HYD-MAIN": ("fluid", 19.0, 60.0), "HYD-BR": ("fluid", 9.5, 40.0), "ECS": ("air", 80.0, 120.0),
    "WATER": ("fluid", 19.0, 60.0), "WASTE": ("fluid", 38.0, 120.0), "FUEL": ("fluid", 25.0, 75.0),
    "OXY": ("oxy", 9.5, 40.0), "PITOT": ("air", 8.0, 40.0),
}

GAP = {}    # surface-to-surface separation by class pair (mm)
for a in ("sig", "pwr", "fluid", "air", "oxy"):
    for b in ("sig", "pwr", "fluid", "air", "oxy"):
        GAP[(a, b)] = 25.0
for a, b, g in (("sig", "sig", 15.0), ("sig", "pwr", 50.0), ("sig", "fluid", 50.0), ("pwr", "fluid", 50.0),
                ("sig", "oxy", 50.0), ("pwr", "oxy", 50.0), ("fluid", "oxy", 50.0)):
    GAP[(a, b)] = GAP[(b, a)] = g


def bundle(wires):
    """Bundle OD, minimum bend radius, mass per metre and wire count from a wire list."""
    if not wires:
        return 0.0, 0.0, 0.0, 0
    s2 = sum(n * AWG[g][0] ** 2 for n, g in wires)
    D = max(5.0, 1.2 * math.sqrt(s2) + 2.0)
    big = max(AWG[g][0] for n, g in wires)
    bend = max(40.0, 10.0 * big, 3.0 * D)
    bend = 5.0 * math.ceil(bend / 5.0)
    mass = sum(n * AWG[g][1] for n, g in wires) / 1000.0 * 1.15        # kg/m incl. sleeving and ties
    return D, bend, mass, sum(n for n, g in wires)


def unit(v):
    v = np.asarray(v, float); return v / np.linalg.norm(v)


class Catalog:
    def __init__(self, ac):
        self.ac = ac
        self.items = {it["id"]: it for it in ac.items}
        self.routes = []
        self.build()

    # ---------------------------------------------------------------- connectors
    def face(self, iid, face, at=None, out=30.0, lead=150.0):
        it = self.items[iid]
        lo, hi = np.array(it["lo"]), np.array(it["hi"])
        c = (lo + hi) / 2
        ax = "xyz".index(face[1]); sg = 1 if face[0] == "+" else -1
        p = c.copy()
        if at:
            for k, v in at.items(): p["xyz".index(k)] = v
        p[ax] = (hi if sg > 0 else lo)[ax] + sg * out
        d = np.zeros(3); d[ax] = sg
        return ("conn", p, d, lead)

    def wface(self, nm, face, side, out=25.0, lead=120.0, dz=0.0):
        """Connector on a wing-local equipment box, mapped to the global frame for one side."""
        c, h, bay = self.ac.wing_equ[nm]
        ax = "xyz".index(face[1]); sg = 1 if face[0] == "+" else -1
        p = c.copy(); p[ax] = c[ax] + sg * (h[ax] + out); p[2] += dz
        d = np.zeros(3); d[ax] = sg
        pg = self.ac.to_wing_global(p, side)[0]
        dg = self.ac.to_wing_global(p + d, side)[0] - pg
        return ("conn", pg, unit(dg), lead)

    def wall(self, x, theta, depth, side, d=None, lead=120.0):
        p = self.ac.wall_point(x, theta, depth, side)
        if d is None:   # lead pointing outward along the wall normal
            d = np.array([0.0, side * math.sin(math.radians(theta)), math.cos(math.radians(theta))])
        return ("conn", p, unit(d), lead)

    def wall_z(self, x, z, depth, side, lead=100.0):
        """Point at height z, `depth` inside the skin, lead pointing outboard."""
        lo, hi = 0.0, 2600.0
        for _ in range(40):
            m = (lo + hi) / 2
            if self.ac.fus(np.array([[x, side * m, z]]))[0] < -depth: lo = m
            else: hi = m
        return ("conn", np.array([x, side * lo, z]), np.array([0.0, float(side), 0.0]), lead)

    def root_pass_le(self, x, side, L=300.0, alpha=60.0, theta=126.0, r=1925.0):
        th, a = math.radians(theta), math.radians(alpha)
        rad = np.array([0.0, side * math.sin(th), math.cos(th)])
        d = math.cos(a) * np.array([1.0, 0, 0]) + math.sin(a) * rad
        return ("pass", np.array([x, 0.0, 0.0]) + r * rad, d * np.sign(L), abs(L))

    def root_pass_te(self, x, side, L=900.0):
        """Straight outboard pass from the lower lobe into the trailing-edge bay at station x."""
        ac = self.ac
        zs = np.arange(-1700.0, -600.0, 5.0)
        mids = []
        for y in (1450.0, 1975.0, 2350.0):
            w = ac.wte(np.c_[np.full(len(zs), x), np.full(len(zs), side * y), zs])
            ins = zs[w < 0]
            mids.append((ins.min() + ins.max()) / 2 if len(ins) else -1200.0)
        a = np.array([x, side * 1450.0, mids[0]]); b = np.array([x, side * 2350.0, mids[2]])
        return ("pass", (a + b) / 2, unit(b - a), np.linalg.norm(b - a))

    def bhd_window(self, name, y, z, r):
        ac = self.ac; x = ac.BHD[1]
        p = np.array([x, y, z])
        sec = ac.section(x); zc = (sec[0] + sec[1]) / 2
        for _ in range(60):          # pull toward the section center until the hole has room
            if -ac.fus(p[None])[0] >= r + 90.0: break
            p[1] *= 0.95; p[2] = zc + (p[2] - zc) * 0.95
        ac.bhd_windows.append((p[1], p[2], r + 9.5 + 20.0, x))
        self.windows[name] = p
        return ("pass", p, np.array([1.0, 0, 0]), 300.0)

    # ---------------------------------------------------------------- route factory
    def add(self, name, ata, system, cls, color, zones, wps, side=0, kind="trunk", parent=None, wires=None,
            fluid=None, ends=(), consumer=None, wire_key=None):
        color = COL[color] if isinstance(color, str) else color
        r = dict(name=name, ata=ata, system=system, cls=cls, color=color, zones=list(zones), waypoints=wps,
                 side=side, kind=kind, parent=parent, wires=wires or [], ends=list(ends), consumer=consumer,
                 wire_key=wire_key)
        if fluid:
            c, D, bend = FLUID[fluid]; r.update(cls=c, dia=D, bend=bend, fluid=fluid)
        self.routes.append(r)
        return r

    def build(self):
        ac, f = self.ac, self.face
        L = ac.L
        self.windows = {}
        T = ("UF", "DADO", "AFTSVC", "TAIL")
        sides = ((-1, "1", "L", "S1"), (1, "2", "R", "S2"))
        # aft pressure bulkhead grommet holes (wiring high, fluids low)
        win = {}
        for nm, y, z, r in (("TECH-1", -1000, 250, 26), ("TECH-2", 1000, 250, 26), ("FDR-APU", 1000, 650, 18),
                            ("HYD-G", -270, -700, 9.5), ("HYD-B", 0, -700, 9.5), ("HYD-Y", 270, -700, 9.5),
                            ("FUEL-APU", -540, -700, 12.5)):
            win[nm] = self.bhd_window(nm, y, z, r)
        win["FDR-APU"] = ("pass", win["FDR-APU"][1], np.array([-1.0, 0, 0]), 300.0)   # runs tail -> front

        # ---------------- technical wiring, side 1 / side 2 (ATA 27 flight controls, 26, 52, 49, 33)
        for s, n, LR, ck in sides:
            rack = f"RACK-{n}"
            self.add(f"TECH-{n}", "ATA 27/31", f"side {n} technical trunk: EFCS, doors, smoke, tail", "sig", ck, T,
                     [f(rack, "-y" if s < 0 else "+y", at={"x": 6500, "z": -1050}), win[f"TECH-{n}"],
                      f("THS-ACT", "-x", at={"y": s * 150, "z": 950})], side=s, ends=[rack, "THS-ACT"],
                     consumer="THS-ACT", wire_key="THS")
            self.add(f"WING-LE-{n}", "ATA 27/28/30/33", f"side {n} wing leading-edge harness", "sig", ck,
                     ("UF", "DADO", "WLE"),
                     [f(rack, "-y" if s < 0 else "+y", at={"x": 5000, "z": -1050}), self.root_pass_le(14460.0, s),
                      self.wface("WTB", "-y", s)], side=s, ends=[rack, "WTB"], consumer="WTB",
                     wire_key="WTB")      # the tip run to the nav light is its own small branch (tapered harness)
            self.add(f"WING-TE-{n}", "ATA 27", f"side {n} wing trailing-edge harness", "sig", ck,
                     ("UF", "DADO", "WTE"),
                     [f(rack, "-y" if s < 0 else "+y", at={"x": 5750, "z": -1000}),
                      self.wface("AIL-ACT-2", "+z", s, lead=60.0)], side=s, ends=[rack, "AIL-ACT-2"], consumer="AIL-ACT-2",
                     wire_key="AIL-ACT")
            # power feeders: engine-driven generator -> EPC
            self.add(f"FEEDER-{n}", "ATA 24", f"generator {n} feeder (P route)", "pwr", COL["PWR"],
                     ("UF", "DADO", "WLE"),
                     [self.wface("PYLON", "-y", s, dz=0.0), self.root_pass_le(14700.0, s, L=-300.0),
                      f("EPC", "-y" if s < 0 else "+y", at={"x": 3400, "z": -1050})], side=s, ends=["PYLON", "EPC"],
                     wires=WIRES["GEN-FEEDER"])
            # cabin (commercial) crown raceway and IFE floor raceway
            self.add(f"CABIN-{LR}", "ATA 23/33/44", f"cabin raceway {LR}: CIDS, PSU, lights, attendant panels", "sig",
                     COL["CAB"], ("CROWN",),
                     [f(f"CIDS-{n}", "+x", lead=200.0),
                      ("conn", ac.wall_point(ac.x_cabin_end - 150, 22.0, 230.0, s), np.array([-1.0, 0, 0]), 150.0)],
                     side=s, ends=[f"CIDS-{n}"])
            last = ac.rows[-1]
            self.add(f"IFE-{LR}", "ATA 44", f"in-flight entertainment and seat power raceway {LR}", "sig", COL["IFE"],
                     ("UF", "DADO"),
                     [f(rack, "-y" if s < 0 else "+y", at={"x": 4700, "z": -1150}), self.seb_conn(last, s)],
                     side=s, ends=[rack], consumer=f"SEB-{last['n']:02d}{LR}", wire_key="SEB")
        # APU feeder, galley feeders, external power (ATA 24)
        self.add("FDR-APU", "ATA 24/49", "APU generator feeder", "pwr", COL["PWR"], T,
                 [f("APU", "-x", at={"y": 80, "z": 960}), win["FDR-APU"], f("EPC", "-y", at={"x": 3850, "z": -950})],
                 side=0, ends=["APU", "EPC"], wires=WIRES["GEN-FEEDER"])
        self.add("GALLEY-FDR-1", "ATA 24/25", "forward galley feeder", "pwr", COL["PWR"], ("UF", "DADO"),
                 [f("EPC", "+y", at={"x": 3650, "z": -900}),
                  ("conn", np.array([5850.0, 1000.0, -690.0]), np.array([0, 0, -1.0]), 60.0)],
                 side=1, ends=["EPC", "GALLEY-1"], wires=WIRES["GALLEY-FEEDER"])
        self.add("GALLEY-FDR-2", "ATA 24/25", "aft galley feeder", "pwr", COL["PWR"], ("UF", "DADO", "AFTSVC"),
                 [f("EPC", "+y", at={"x": 3300, "z": -1100}),
                  ("conn", np.array([ac.x_aft_svc[1] - 700, 450.0, -690.0]), np.array([0, 0, -1.0]), 60.0)],
                 side=1, ends=["EPC", "GALLEY-2"], wires=WIRES["GALLEY-FEEDER"])
        self.add("EXT-PWR", "ATA 24", "external power receptacle feeder", "pwr", COL["PWR"], ("UF",),
                 [f("EXT-PWR", "+x", lead=100.0), f("EPC", "+y", at={"x": 4000, "z": -1150})],
                 side=1, ends=["EXT-PWR", "EPC"], wires=WIRES["EXT-PWR"])
        # ---------------- ECS (ATA 21): mix unit -> forward risers -> crown distribution ducts
        xm = (ac.rows[0]["x"] + ac.x_cabin_end) / 2
        for s, n, LR, ck in sides:
            for part, xe, zone in (("FWD", xm - 150.0, None), ("AFT", ac.x_cabin_end - 900.0, None)):
                at = {"x": 13500 if part == "FWD" else 13850, "z": -1250}
                self.add(f"ECS-{LR}-{part}", "ATA 21", f"conditioned-air duct {LR} {part.lower()} (mix unit -> crown)",
                         "air", COL["ECS"], ("UF", "DADO", "RISER", "CROWN"),
                         [f("MIX-UNIT", "-y" if s < 0 else "+y", at=at, lead=150.0),
                          ("conn", ac.wall_point(xe, 13.0 if part == "FWD" else 16.0, 250.0, s),
                           np.array([1.0 if part == "FWD" else -1.0, 0, 0]), 200.0)],
                         side=s, ends=["MIX-UNIT"], fluid="ECS")
        self.add("ECS-CKPT", "ATA 21", "flight-deck supply duct", "air", COL["ECS"], ("UF", "RISER"),
                 [f("MIX-UNIT", "-y", at={"x": 13150 + 950, "z": -1050}, lead=150.0),
                  self.wall(3000.0, 100.0, 170.0, -1, d=np.array([-1.0, 0, 0]))], side=-1, ends=["MIX-UNIT"], fluid="ECS")
        self.routes[-1]["dia"] = 65.0
        # ---------------- hydraulics (ATA 29): G / B / Y mains to the tail, wing TE lines, NLG
        for nm, start, y in (("G", f("HYD-G-RES", "+x", at={"z": -950}), -200), ("Y", f("HYD-Y-RES", "+x", at={"z": -950}), 200),
                             ("B", f("HYD-B-RES", "+x", at={"z": -1150}), 0)):
            xe = (L - 3500) if nm != "B" else (L - 3200)
            self.add(f"HYD-{nm}", "ATA 29", f"{'green' if nm == 'G' else 'yellow' if nm == 'Y' else 'blue'} hydraulic main to tail",
                     "fluid", COL[f"HYD-{nm}"], T,
                     [start, win[f"HYD-{nm}"], f("THS-ACT", "-z", at={"x": xe, "y": y}, lead=120.0)],
                     side=-1 if nm == "G" else (1 if nm == "Y" else 0), ends=[f"HYD-{nm}-RES", "THS-ACT"], fluid="HYD-MAIN")
        wing_h = (("G", -1, "L", 18855.0, f("HYD-G-RES", "-x", at={"z": -1010})),
                  ("Y", 1, "R", 18855.0, f("HYD-Y-RES", "-x", at={"z": -1010})))
        for nm, s, LR, xp, st in wing_h:
            res = f"HYD-{nm}-RES"
            end = "SPOILER-5"          # ailerons are electro-hydrostatic (EHA): electrical only
            self.add(f"HYD-{nm}-W{LR}", "ATA 29/27", f"{nm} hydraulic line, {LR} wing trailing edge", "fluid",
                     COL[f"HYD-{nm}"], ("UF", "DADO", "WTE"),
                     [st, self.wface(end, "-y", s, lead=100.0)], side=s,
                     ends=[res, end], fluid="HYD-MAIN")
            self.routes[-1]["dia"] = 12.7
        self.add("HYD-G-NLG", "ATA 29/32", "green hydraulic line to the nose landing gear", "fluid", COL["HYD-G"],
                 ("UF", "DADO"), [f("HYD-G-RES", "-x", at={"z": -860}),
                                  ("conn", np.array([6200.0, -380.0, -1450.0]), np.array([0, 1.0, 0]), 60.0)],
                 side=-1, ends=["HYD-G-RES"], fluid="HYD-MAIN")
        self.routes[-1]["dia"] = 12.7
        # ---------------- fuel, water, waste, oxygen, pitot-static
        self.add("FUEL-APU", "ATA 28/49", "APU fuel feed line (shrouded)", "fluid", COL["FUEL"], T,
                 [("conn", np.array([16725.0, -1350.0, -1000.0]), np.array([1.0, 0, 0]), 120.0), win["FUEL-APU"],
                  f("APU", "-x", at={"y": -80, "z": 820})], side=-1, ends=["APU"], fluid="FUEL")
        self.add("WATER-FWD", "ATA 38", "potable water to forward galley", "fluid", COL["WATER"], ("UF", "DADO"),
                 [f("WATER-TANK", "-x", at={"z": -1100}), ("conn", np.array([5700.0, 1150.0, -690.0]), np.array([0, 0, -1.0]), 60.0)],
                 side=1, ends=["WATER-TANK", "GALLEY-1"], fluid="WATER")
        self.add("WATER-AFT", "ATA 38", "potable water to aft galley", "fluid", COL["WATER"], ("UF", "DADO", "AFTSVC"),
                 [f("WATER-TANK", "+x", at={"z": -1100}),
                  ("conn", np.array([ac.x_aft_svc[1] - 600, -300.0, -690.0]), np.array([0, 0, -1.0]), 60.0)],
                 side=0, ends=["WATER-TANK", "GALLEY-2"], fluid="WATER")
        self.add("WASTE-FWD", "ATA 38", "vacuum waste line, forward lavatory to tank", "fluid", COL["WASTE"], ("UF", "DADO"),
                 [("conn", np.array([5850.0, -950.0, -700.0]), np.array([0, 0, -1.0]), 60.0),
                  f("WASTE-TANK", "+z", at={"x": 27850}, lead=100.0)], side=1, ends=["LAV-A", "WASTE-TANK"], fluid="WASTE")
        for s, nm in ((-1, "D"), (1, "E")):
            lv = self.items[f"LAV-{nm}"]; xl = (lv["lo"][0] + lv["hi"][0]) / 2
            self.add(f"WASTE-{nm}", "ATA 38", f"vacuum waste line, aft lavatory {nm}", "fluid", COL["WASTE"],
                     ("UF", "DADO", "AFTSVC"),
                     [("conn", np.array([xl, s * 900.0, -700.0]), np.array([0, 0, -1.0]), 60.0),
                      f("WASTE-TANK", "+y" if s > 0 else "+x", at={"z": -1150} if s > 0 else {"z": -1050}, lead=100.0)],
                     side=s, ends=[f"LAV-{nm}", "WASTE-TANK"], fluid="WASTE")
        self.add("OXY-CREW", "ATA 35", "crew oxygen, bottle to captain mask", "oxy", COL["OXY"], ("UF", "RISER"),
                 [f("O2-BOTTLE", "-x", lead=100.0), self.wall(3350.0, 104.0, 150.0, -1, d=np.array([0, 0, -1.0]))],
                 side=-1, ends=["O2-BOTTLE"], fluid="OXY")
        for nm, s, th, rk in (("PITOT-1", -1, 92.0, "RACK-1"), ("PITOT-2", 1, 92.0, "RACK-2"), ("PITOT-3", -1, 108.0, "RACK-1")):
            self.add(nm, "ATA 34", f"pitot-static line {nm[-1]}", "air", COL["PITOT"], ("UF", "RISER"),
                     [self.wall(2650.0, th, 70.0, s, d=np.array([1.0, 0, 0])),
                      f(rk, "-x", at={"y": s * (650 if th < 100 else 950), "z": -1000 if th < 100 else -1150})],
                     side=s, ends=[rk], fluid="PITOT")
        # ---------------- branches
        self.branches()

    def seb_conn(self, row, s):
        ac = self.ac
        xr = row["x"] + 370.0
        if 14000.0 <= xr <= 18800.0:          # centre tank and MLG bay below: feed from the sidewall dado
            return self.wall_z(xr, -470.0, 190.0, s)
        xmid = ac.nearest(ac.FRAME_X, np.array([xr]))[0]
        xc = xmid + (266.5 if xr >= xmid else -266.5)
        y = s * (960.0 if row["cls"] == "Y" else 1105.0)
        return ("conn", np.array([xc, y, -690.0]), np.array([0, 0, -1.0]), 50.0)

    def branches(self):
        ac, f, B = self.ac, self.face, self.add
        sides = ((-1, "1", "L", "S1"), (1, "2", "R", "S2"))
        for s, n, LR, ck in sides:
            par = {r["name"]: r for r in self.routes}
            # cabin raceway taps: PSU per row, attendant panels, lavatories, galley control
            for row in ac.rows:
                p = ac.wall_point(row["x"] + 300.0, 33.0, 255.0, s)
                B(f"PSU-{row['n']:02d}{LR}", "ATA 33/35", "passenger service unit", "sig", COL["CAB"], ("CROWN",),
                  [("tap",), ("conn", p, np.array([0, 0, -1.0]), 60.0)], side=s, kind="branch", parent=f"CABIN-{LR}",
                  wires=WIRES["PSU"], consumer=f"PSU-{row['n']:02d}{LR}")
            for d in ac.doors:
                if d["side"] != s or d.get("overwing"): continue
                p = ac.wall_point(d["x"], 28.0, 250.0, s)
                B(f"ATT-{d['id'][-2:]}", "ATA 23", "attendant panel / interphone", "sig", COL["CAB"], ("CROWN",),
                  [("tap",), ("conn", p, np.array([0, 0, -1.0]), 60.0)], side=s, kind="branch", parent=f"CABIN-{LR}",
                  wires=WIRES["ATT"], consumer=d["id"])
            for lid in (("LAV-A",) if s < 0 else ()) + (("LAV-D",) if s < 0 else ("LAV-E",)):
                lv = self.items[lid]; xl = (lv["lo"][0] + lv["hi"][0]) / 2
                B(f"LAVC-{lid[-1]}", "ATA 26/38", "lavatory smoke detector, call, power", "sig", COL["CAB"], ("CROWN",),
                  [("tap",), ("conn", ac.wall_point(xl, 33.0, 250.0, s), np.array([0, 0, -1.0]), 60.0)],
                  side=s, kind="branch", parent=f"CABIN-{LR}", wires=WIRES["LAV"], consumer=lid)
            gid = "GALLEY-1" if s > 0 else None
            for g in (("GALLEY-1",) if s > 0 else ()) + (("GALLEY-2",) if s < 0 else ()):
                gi = self.items[g]; xg = (gi["lo"][0] + gi["hi"][0]) / 2
                B(f"GALC-{g[-1]}", "ATA 25", "galley control", "sig", COL["CAB"], ("CROWN",),
                  [("tap",), ("conn", ac.wall_point(xg, 30.0, 250.0, s), np.array([0, 0, -1.0]), 60.0)],
                  side=s, kind="branch", parent=f"CABIN-{LR}", wires=WIRES["GALLEY-CTL"], consumer=g)
            # IFE / seat power: SEB per seat block (last row is the raceway end)
            for row in ac.rows[:-1]:
                B(f"SEB-{row['n']:02d}{LR}", "ATA 44", "seat electronics box (IFE + seat power)", "sig", COL["IFE"],
                  ("UF", "DADO"), [("tap",), self.seb_conn(row, s)], side=s, kind="branch", parent=f"IFE-{LR}",
                  wires=WIRES["SEB"], consumer=f"SEB-{row['n']:02d}{LR}")
            # technical trunk taps: doors and exits, cargo smoke detectors, tail equipment
            for d in ac.doors:
                if d["side"] != s: continue
                zc = -300.0 if d.get("overwing") else -770.0
                B(f"DSNS-{d['id']}", "ATA 52", "door / exit proximity sensors", "sig", ck, ("UF", "DADO"),
                  [("tap",), self.wall_z(d["x"] + (d["w"] / 2 + 160.0 if d.get("overwing") else 0.0), zc, 160.0, s)],
                  side=s, kind="branch", parent=f"TECH-{n}", wires=WIRES["DOOR"], consumer=d["id"])
            xs = [8500.0, 10500.0, 12500.0, 20500.0, 23000.0, 25500.0 + max(0.0, ac.dL)]
            for k, x in enumerate(xs):
                if (k % 2 == 0) != (s < 0): continue
                xb = ac.nearest(ac.FRAME_X, np.array([x]))[0] + 266.5
                B(f"SMK-{k + 1}", "ATA 26", "cargo smoke detector", "sig", ck, ("UF",),
                  [("tap",), ("conn", np.array([xb, s * 350.0, -815.0]), np.array([0, 0, -1.0]), 40.0)],
                  side=s, kind="branch", parent=f"TECH-{n}", wires=WIRES["SMOKE"], consumer=f"SMK-{k + 1}")
            tail = [(f"ELEV-ACT-{LR}", "ELEV", "-x", None)]
            tail += [("RUD-ACT-1", "RUD", "-x", None), ("RUD-ACT-3", "RUD", "+x", None)] if s < 0 else \
                    [("RUD-ACT-2", "RUD", "-x", None), ("APU", "APU-ECB", "+y", {"x": 35600}),
                     ("TAIL-LIGHTS", "TAIL-LIGHTS", "-x", None)]
            for iid, wk, fc, at in tail:
                if iid.startswith("RUD"):
                    at = {"y": s * 60.0}
                B(f"TB-{iid}-{n}", "ATA 27/49/33", f"{iid.lower()} (side {n})", "sig", ck, ("TAIL", "AFTSVC"),
                  [("tap",), f(iid, fc, at=at, lead=100.0)], side=s, kind="branch", parent=f"TECH-{n}",
                  wires=WIRES[wk], ends=[iid], consumer=iid)
            # wing LE / TE taps
            for nm in ("LDG-LIGHT", "FUEL-PUMPS", "PYLON", "WAI-VALVE", "SLAT-1", "SLAT-2", "SLAT-3", "SLAT-4", "SLAT-5", "NAV-LIGHT"):
                wk = "SLAT" if nm.startswith("SLAT") else nm
                B(f"LE-{nm}-{LR}", "ATA 27/28/30/33/73", f"{nm.lower()} ({LR} wing)", "sig", ck, ("WLE",),
                  [("tap",), self.wface(nm, "-x" if nm == "PYLON" else "+z", s, lead=60.0)],     # box on the lower skin, plug up
                  side=s, kind="branch", parent=f"WING-LE-{n}", wires=WIRES[wk], ends=[nm], consumer=nm)
            for nm in ("SPOILER-1", "SPOILER-2", "SPOILER-3", "SPOILER-4", "SPOILER-5", "FLAP-SENSOR", "AIL-ACT-1"):
                wk = "SPOILER" if nm.startswith("SPOILER") else ("AIL-ACT" if nm.startswith("AIL") else nm)
                B(f"TE-{nm}-{LR}", "ATA 27", f"{nm.lower()} ({LR} wing)", "sig", ck, ("WTE",),
                  [("tap",), self.wface(nm, "+z", s, lead=60.0)], side=s, kind="branch",
                  parent=f"WING-TE-{n}", wires=WIRES[wk], ends=[nm], consumer=nm)
        # hydraulic tees: wing spoilers, tail actuators
        for nm, s, LR in (("G", -1, "L"), ("Y", 1, "R")):
            ks = (1, 2, 3, 4)
            for k in ks:
                B(f"HT-SP{k}-{nm}{LR}", "ATA 29/27", f"spoiler {k} actuator ({nm}, {LR} wing)", "fluid", COL[f"HYD-{nm}"],
                  ("WTE",), [("tap",), self.wface(f"SPOILER-{k}", "-x", s, out=10.0, lead=40.0)], side=s, kind="branch",
                  parent=f"HYD-{nm}-W{LR}", ends=[f"SPOILER-{k}"], fluid="HYD-BR", consumer=f"SPOILER-{k}")
        for iid, sysn, fc in (("ELEV-ACT-L", "G", "-z"), ("ELEV-ACT-L", "B", "-x"), ("ELEV-ACT-R", "Y", "-z"),
                              ("ELEV-ACT-R", "B", "-x"), ("RUD-ACT-1", "G", "-z"), ("RUD-ACT-2", "B", "-z"),
                              ("RUD-ACT-3", "Y", "-z")):
            at = {"z": 720.0} if fc == "-x" else None
            B(f"HT-{iid}-{sysn}", "ATA 29/27", f"{iid.lower()} ({sysn})", "fluid", COL[f"HYD-{sysn}"], ("TAIL", "AFTSVC"),
              [("tap",), f(iid, fc, at=at, lead=80.0)], side=0, kind="branch", parent=f"HYD-{sysn}", ends=[iid],
              fluid="HYD-BR", consumer=iid)
        # water / waste / oxygen branches
        lv = self.items["LAV-A"]
        B("WATER-LAV-A", "ATA 38", "potable water, forward lavatory", "fluid", COL["WATER"], ("UF", "DADO"),
          [("tap",), ("conn", np.array([5600.0, -950.0, -690.0]), np.array([0, 0, -1.0]), 60.0)], side=-1, kind="branch",
          parent="WATER-FWD", fluid="WATER", consumer="LAV-A")
        for s, nm in ((-1, "D"), (1, "E")):
            lv = self.items[f"LAV-{nm}"]; xl = lv["lo"][0] + 200.0
            B(f"WATER-LAV-{nm}", "ATA 38", f"potable water, aft lavatory {nm}", "fluid", COL["WATER"], ("UF", "DADO", "AFTSVC"),
              [("tap",), ("conn", np.array([xl, s * 900.0, -690.0]), np.array([0, 0, -1.0]), 60.0)], side=s, kind="branch",
              parent="WATER-AFT", fluid="WATER", consumer=f"LAV-{nm}")
        for r in self.routes:
            if r.get("fluid") == "WATER" and r["kind"] == "branch":
                r["dia"] = 12.7
        B("OXY-FO", "ATA 35", "crew oxygen, first-officer mask", "oxy", COL["OXY"], ("UF", "RISER"),
          [("tap",), self.wall(3350.0, 104.0, 150.0, 1, d=np.array([0, 0, -1.0]))], side=1, kind="branch",
          parent="OXY-CREW", fluid="OXY", consumer="FO mask")

    # ---------------------------------------------------------------- sizing
    def size(self):
        """Bundle diameter and bend radius for every wiring route (trunk = all circuits it carries)."""
        kids = {}
        for r in self.routes:
            if r["parent"]: kids.setdefault(r["parent"], []).append(r)
        for r in self.routes:
            if r.get("fluid"):
                continue
            w = list(r["wires"])
            if r["kind"] == "trunk" and r.get("wire_key"):
                w = w + WIRES[r["wire_key"]]          # the consumer at the trunk's own end
            for k in kids.get(r["name"], []):
                w = w + k["wires"]
            if r["name"].startswith("IFE-"):        # area distribution boxes every 4 rows; seats daisy-chain from them
                nk = len(kids.get(r["name"], [])) + 1
                w = [(2 * math.ceil(nk / 4), "CAT6A"), (3 * math.ceil(nk / 4), 12)]
            r["all_wires"] = w
            D, bend, mass, n = bundle(w)
            r.update(dia=round(D, 1), bend=bend, kg_per_m=round(mass, 3), n_wires=n)
        return self.routes
