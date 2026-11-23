"""Render the systems animation (offscreen VTK -> H.264 MP4) from the routed states.

    python systems/render.py                 # full film: systems/out/airliner_systems_routing.mp4
    ANIM_TEST=1 python systems/render.py     # a few stills per shot into systems/out/test_*.png
"""
from __future__ import annotations
import json, math, os, sys, time
from pathlib import Path
import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
W, H = 3840, 2160          # 4K output
SS = 1.5                   # rendered at 5760 x 3240, downsampled (Lanczos)
U = W / 1920.0             # overlay layout is authored at 1920 x 1080
PACE = 0.70                # shot lengths x 0.70 vs the previous cut (faster film)
FPS = 30
XS = 21000.0
BASE, STRETCH = "L37500_p787", "L39500_p787"


def polydata(v, f):
    pts = vtk.vtkPoints(); pts.SetData(numpy_to_vtk(np.ascontiguousarray(v, np.float64), deep=True))
    ca = vtk.vtkCellArray()
    ca.SetData(numpy_to_vtkIdTypeArray(np.arange(0, 3 * len(f) + 1, 3, dtype=np.int64), deep=True),
               numpy_to_vtkIdTypeArray(np.ascontiguousarray(f, np.int64).ravel(), deep=True))
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(ca)
    return pd


def normals(pd, smooth=False, feature=35.0, iters=15):
    if smooth:
        s = vtk.vtkWindowedSincPolyDataFilter(); s.SetInputData(pd); s.SetNumberOfIterations(iters); s.SetPassBand(0.06)
        s.NormalizeCoordinatesOn(); s.Update(); pd = s.GetOutput()
    n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SetFeatureAngle(feature); n.SplittingOn(); n.ConsistencyOn()
    n.AutoOrientNormalsOff(); n.Update()
    return n.GetOutput()


def actor(pd, color, opacity=1.0, spec=0.3, power=40, amb=0.10, diff=0.85):
    m = vtk.vtkPolyDataMapper(); m.SetInputData(pd); m.ScalarVisibilityOff()
    a = vtk.vtkActor(); a.SetMapper(m)
    p = a.GetProperty(); p.SetColor(*color); p.SetOpacity(opacity); p.SetSpecular(spec); p.SetSpecularPower(power)
    p.SetDiffuse(diff); p.SetAmbient(amb)
    return a


def tube(points, radii, sides=14):
    """Tube with per-point radius; point array 'frac' = arc-length fraction (for growing)."""
    pts = np.asarray(points, float)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    dense, rad = [pts[0]], [radii[0]]
    for i, (a, b, l) in enumerate(zip(pts[:-1], pts[1:], seg)):
        n = max(1, int(l / 120.0))
        for k in range(1, n + 1):
            dense.append(a + (b - a) * k / n); rad.append(radii[i] + (radii[i + 1] - radii[i]) * k / n)
    dense = np.array(dense); rad = np.array(rad)
    keep = np.r_[True, np.linalg.norm(np.diff(dense, axis=0), axis=1) > 1e-6]
    dense, rad = dense[keep], rad[keep]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))]
    frac = s / max(s[-1], 1e-9)
    vp = vtk.vtkPoints(); vp.SetData(numpy_to_vtk(np.ascontiguousarray(dense), deep=True))
    line = vtk.vtkCellArray(); line.InsertNextCell(len(dense))
    for i in range(len(dense)): line.InsertCellPoint(i)
    pd = vtk.vtkPolyData(); pd.SetPoints(vp); pd.SetLines(line)
    ra = numpy_to_vtk(np.ascontiguousarray(rad), deep=True); ra.SetName("radius")
    fa = numpy_to_vtk(np.ascontiguousarray(frac), deep=True); fa.SetName("frac")
    pd.GetPointData().AddArray(ra); pd.GetPointData().AddArray(fa); pd.GetPointData().SetActiveScalars("radius")
    tf = vtk.vtkTubeFilter(); tf.SetInputData(pd); tf.SetVaryRadiusToVaryRadiusByAbsoluteScalar()
    tf.SetNumberOfSides(sides); tf.CappingOn(); tf.Update()
    o = tf.GetOutput(); o.GetPointData().SetActiveScalars("frac")
    return o


def dprofile(r, pts):
    """Per-vertex radius from the bundle diameter profile (circuits peel off at the taps)."""
    pts = np.asarray(pts)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    prof = r.get("d_profile")
    if not prof:
        return np.full(len(pts), r["dia"] / 2)
    sv = np.array([p[0] for p in prof]); dv = np.array([p[1] for p in prof])
    idx = np.clip(np.searchsorted(sv, s, side="right") - 1, 0, len(dv) - 1)
    return dv[idx] / 2


GROUP_ORDER = [("air", 0.00), ("sig-trunk", 0.18), ("pwr", 0.30), ("fluid", 0.42), ("oxy", 0.50), ("branch", 0.58)]


class State:
    def __init__(self, tag, ren, label):
        self.tag = tag; self.ren = ren
        self.S = json.load(open(OUT / f"systems_{tag}.json"))
        z = np.load(OUT / f"meshes_{tag}.npz")
        keys = sorted({k[:-2] for k in z.files})
        self.actors = {}
        mat = {
            "skin": ((0.86, 0.88, 0.92), 0.35, 60), "frames": ((0.74, 0.77, 0.82), 0.3, 30), "stringers": ((0.62, 0.65, 0.70), 0.3, 30),
            "floor_beams": ((0.58, 0.61, 0.66), 0.3, 30), "bulkheads": ((0.70, 0.73, 0.78), 0.3, 30), "spars": ((0.55, 0.60, 0.70), 0.3, 30),
            "ribs": ((0.64, 0.69, 0.78), 0.3, 30), "center_box": ((0.50, 0.54, 0.62), 0.3, 30), "seats": ((0.22, 0.29, 0.44), 0.15, 10), "seats_J": ((0.46, 0.14, 0.17), 0.2, 12),
            "bins": ((0.80, 0.81, 0.83), 0.25, 20), "service": ((0.84, 0.84, 0.86), 0.25, 20), "cockpit": ((0.22, 0.23, 0.26), 0.3, 20),
            "equipment": ((0.20, 0.21, 0.24), 0.5, 40), "psu_seb": ((0.32, 0.34, 0.38), 0.4, 30), "floor": ((0.36, 0.38, 0.42), 0.1, 10),
            "ceiling": ((0.9, 0.9, 0.92), 0.2, 10),
        }
        self.group = {}
        for k in keys:
            v, f = z[k + ".v"], z[k + ".f"]
            if len(f) == 0: continue
            if k.startswith("skin_"):
                col, sp, pw = mat["skin"]; pd = normals(polydata(v, f), smooth=True, feature=80, iters=12 if k == "skin_fuselage" else 70)
                g = "skin"
            else:
                col, sp, pw = mat.get(k, ((0.7, 0.7, 0.75), 0.3, 30)); pd = normals(polydata(v, f))
                g = {"seats": "interior", "seats_J": "interior", "bins": "bins", "service": "interior", "cockpit": "interior", "psu_seb": "interior",
                     "floor": "interior", "ceiling": "ceiling", "equipment": "equip"}.get(k, "struct")
            a = actor(pd, col, 1.0, sp, pw); ren.AddActor(a)
            self.actors[k] = a; self.group[k] = g
        self.base_pts = {k: vtk_to_numpy(a.GetMapper().GetInput().GetPoints().GetData()).copy() for k, a in self.actors.items()}
        # routes
        self.routes = []
        R = self.S["routes"]
        order = {"air": 0, "sig": 1, "pwr": 2, "fluid": 3, "oxy": 4}
        R = sorted(R, key=lambda r: (r["kind"] == "branch", order.get(r["cls"], 5), r["name"]))
        nb = sum(r["kind"] == "branch" for r in R); nt = len(R) - nb
        it = ib = 0
        for r in R:
            pts = np.array(r["points"])
            rad = dprofile(r, pts)
            if r["kind"] == "trunk":
                t0 = 0.55 * it / max(1, nt - 1); dur = 0.30; it += 1
            else:
                t0 = 0.62 + 0.30 * ib / max(1, nb - 1); dur = 0.08; ib += 1
            self.routes.append(dict(r=r, pts=pts, rad=rad, t0=t0, dur=dur, cache={}, actor=None, clip=None))
        self.cur_scale = None
        self.clamp_actor = None
        self.label = label

    def build_routes(self, scale, rmin):
        key = (scale, rmin)
        for e in self.routes:
            if key not in e["cache"]:
                rr = np.maximum(e["rad"] * scale, rmin)
                e["cache"][key] = tube(e["pts"], rr, 24)
            pd = e["cache"][key]
            if e["actor"] is None:
                clip = vtk.vtkClipPolyData(); clip.SetInputData(pd); clip.InsideOutOn(); clip.SetValue(1.01)
                m = vtk.vtkPolyDataMapper(); m.SetInputConnection(clip.GetOutputPort()); m.ScalarVisibilityOff()
                a = vtk.vtkActor(); a.SetMapper(m)
                p = a.GetProperty(); p.SetColor(*e["r"]["color"]); p.SetSpecular(0.55); p.SetSpecularPower(50)
                p.SetDiffuse(0.85); p.SetAmbient(0.22)
                if e["r"]["cls"] == "air":
                    p.SetSpecular(0.25); p.SetAmbient(0.12)
                self.ren.AddActor(a); e["actor"] = a; e["clip"] = clip
            else:
                e["clip"].SetInputData(pd)
        # clamps
        if self.clamp_actor is not None:
            self.ren.RemoveActor(self.clamp_actor)
        app = vtk.vtkAppendPolyData()
        for e in self.routes:
            r = e["r"]; cp = np.array(r.get("clamp_pts") or [])
            if len(cp) < 3: continue
            P = e["pts"]
            # tangent at each clamp from the nearest polyline segment
            for c in cp[1:-1]:
                i = int(np.argmin(np.linalg.norm(P - c, axis=1)))
                t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
                if np.linalg.norm(t) < 1e-6: continue
                rr = max(r["dia"] / 2 * scale, rmin) * 1.18
                cs = vtk.vtkCylinderSource(); cs.SetRadius(rr); cs.SetHeight(max(10.0, rr * 0.7)); cs.SetResolution(12); cs.CappingOn()
                tr = vtk.vtkTransform()
                tr.Translate(*c)
                t = t / np.linalg.norm(t); yax = np.array([0, 1.0, 0])
                ax = np.cross(yax, t); ang = math.degrees(math.acos(np.clip(yax @ t, -1, 1)))
                if np.linalg.norm(ax) > 1e-6: tr.RotateWXYZ(ang, *ax)
                tf = vtk.vtkTransformPolyDataFilter(); tf.SetInputConnection(cs.GetOutputPort()); tf.SetTransform(tr); tf.Update()
                app.AddInputData(tf.GetOutput())
        app.Update()
        self.clamp_actor = actor(app.GetOutput(), (0.30, 0.32, 0.36), 1.0, 0.5, 40)
        self.ren.AddActor(self.clamp_actor)
        self.cur_scale = key

    def set(self, skin=1.0, struct=0.0, interior=0.0, equip=0.0, ceiling=0.0, routes=0.0, grow=1.0, clamps=0.0,
            scale=(4.0, 16.0), stretch=0.0, wing_skin=None, bhd=None, bins=None):
        if routes > 0.01 and self.cur_scale != scale:
            self.build_routes(*scale)
        for k, a in self.actors.items():
            g = self.group[k]
            op = {"skin": skin, "struct": struct, "interior": interior, "equip": equip, "ceiling": ceiling,
                  "bins": interior if bins is None else bins}[g]
            if k in ("skin_wing", "skin_ht", "skin_vt") and wing_skin is not None: op = wing_skin
            if k == "bulkheads" and bhd is not None: op = bhd
            a.SetVisibility(op > 0.005); a.GetProperty().SetOpacity(min(1.0, op))
            if stretch is not None and (g == "skin" or k in ("skin_fuselage",)):
                pts = a.GetMapper().GetInput().GetPoints(); arr = vtk_to_numpy(pts.GetData()); b = self.base_pts[k]
                if k in ("skin_fuselage", "skin_ht", "skin_vt"):
                    arr[:, 0] = np.where(b[:, 0] >= XS, b[:, 0] + stretch, b[:, 0]) if k == "skin_fuselage" else b[:, 0] + stretch
                    pts.Modified()
        for e in self.routes:
            a = e["actor"]
            if a is None: continue
            fr = 0.0 if routes <= 0.01 else min(1.0, max(0.0, (grow - e["t0"]) / e["dur"]))
            vis = fr > 0.0
            a.SetVisibility(vis)
            if vis:
                a.GetProperty().SetOpacity(min(1.0, routes))
                e["clip"].SetValue(fr + 1e-4 if fr < 1 else 1.01)
        if self.clamp_actor is not None:
            self.clamp_actor.SetVisibility(clamps > 0.01 and routes > 0.01)
            self.clamp_actor.GetProperty().SetOpacity(min(1.0, clamps))


def ease(t):
    t = min(1.0, max(0.0, t)); return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * t


def font(size, bold=False):
    for f in (("segoeuib.ttf" if bold else "segoeui.ttf"), "arialbd.ttf" if bold else "arial.ttf"):
        try: return ImageFont.truetype(f"C:/Windows/Fonts/{f}", size)
        except OSError: pass
    return ImageFont.load_default()


FT, FS, FL, FN, FB = font(int(40 * U), True), font(int(22 * U)), font(int(19 * U)), font(int(46 * U), True), font(int(17 * U), True)
LEGEND = [("S1", "Side 1 technical wiring"), ("S2", "Side 2 technical wiring"), ("PWR", "Power feeders"),
          ("CAB", "Cabin systems"), ("IFE", "IFE / seat power"), ("ECS", "Air-conditioning ducts"),
          ("HYD-G", "Hydraulic green"), ("HYD-B", "Hydraulic blue"), ("HYD-Y", "Hydraulic yellow"),
          ("FUEL", "APU fuel"), ("WATER", "Potable water"), ("WASTE", "Vacuum waste"), ("OXY", "Crew oxygen"),
          ("PITOT", "Pitot-static")]


def overlay(img, title, sub, alpha_t=1.0, legend=0.0, stats=None, alpha_s=1.0, card=None):
    from catalog import COL
    im = img.convert("RGBA")
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    if alpha_t > 0.01:
        d.rectangle([0, 0, W, 118 * U], fill=(6, 8, 12, int(150 * alpha_t)))
        d.text((44 * U, 22 * U), title, font=FT, fill=(240, 243, 248, int(255 * alpha_t)))
        d.text((46 * U, 74 * U), sub, font=FS, fill=(170, 178, 192, int(255 * alpha_t)))
    if legend > 0.01:
        x0, y0 = W - 330 * U, 150 * U
        d.rounded_rectangle([x0 - 18 * U, y0 - 16 * U, W - 26 * U, y0 + (28 * len(LEGEND) + 6) * U], 12 * U, fill=(8, 10, 14, int(150 * legend)))
        for i, (k, t) in enumerate(LEGEND):
            c = tuple(int(255 * v) for v in COL[k])
            d.rounded_rectangle([x0, y0 + (28 * i + 3) * U, x0 + 30 * U, y0 + (28 * i + 17) * U], 4 * U, fill=c + (int(255 * legend),))
            d.text((x0 + 42 * U, y0 + (28 * i - 2) * U), t, font=FL, fill=(225, 229, 236, int(255 * legend)))
    if stats and alpha_s > 0.01:
        x0, y = 44 * U, H - (70 + 34 * len(stats)) * U
        d.rounded_rectangle([x0 - 18 * U, y - 16 * U, x0 + 545 * U, H - 46 * U], 12 * U, fill=(8, 10, 14, int(150 * alpha_s)))
        for k, v in stats:
            d.text((x0, y), k, font=FL, fill=(170, 178, 192, int(255 * alpha_s)))
            d.text((x0 + 270 * U, y - 2 * U), v, font=FB, fill=(240, 243, 248, int(255 * alpha_s)))
            y += 34 * U
    if card and card[0] > 0.01:
        a = card[0]
        d.rectangle([0, 0, W, H], fill=(5, 7, 10, int(170 * a)))
        y = H // 2 - (40 * len(card[1]) // 2 + 40) * U
        for i, (txt, big) in enumerate(card[1]):
            f = FN if big else FS
            tw = d.textlength(txt, font=f)
            d.text(((W - tw) / 2, y), txt, font=f, fill=(240, 243, 248, int(255 * a)) if big else (180, 188, 200, int(255 * a)))
            y += (64 if big else 40) * U
    return Image.alpha_composite(im, lay).convert("RGB")


def main():
    test = os.environ.get("ANIM_TEST")
    ren = vtk.vtkRenderer(); ren.GradientBackgroundOn()
    ren.SetBackground(0.015, 0.02, 0.03); ren.SetBackground2(0.10, 0.12, 0.16)
    ren.SetUseDepthPeeling(1); ren.SetMaximumNumberOfPeels(8); ren.SetOcclusionRatio(0.02)
    ren.UseFXAAOn()
    rw = vtk.vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.SetSize(int(W * SS), int(H * SS)); rw.SetAlphaBitPlanes(1)
    rw.SetMultiSamples(0); rw.AddRenderer(ren)
    lk = vtk.vtkLightKit(); lk.SetKeyLightIntensity(0.95); lk.AddLightsToRenderer(ren)
    s0 = State(BASE, ren, "base")
    s1 = State(STRETCH, ren, "stretch") if (OUT / f"systems_{STRETCH}.json").exists() else None
    cam = ren.GetActiveCamera(); cam.SetViewAngle(30)
    w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(rw); w2i.SetInputBufferTypeToRGB(); w2i.ReadFrontBufferOff()
    S0, S1 = s0.S["summary"], (s1.S["summary"] if s1 else None)

    def orbit(c, dist, az, el):
        a, e = math.radians(az), math.radians(el)
        c = np.asarray(c, float)
        return c, c + dist * np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])

    def setcam(f, p, up=(0, 0, 1)):
        cam.SetFocalPoint(*f); cam.SetPosition(*p); cam.SetViewUp(*up); ren.ResetCameraClippingRange()
        near, far = cam.GetClippingRange(); cam.SetClippingRange(max(30.0, near * 0.2), far * 1.2)

    C = (18800.0, 0.0, -200.0)
    nS = S0
    stats0 = [("Routes (trunks + branches)", f"{nS['routes_ok']} ({nS['trunks']} + {nS['branches']})"),
              ("Harness, tube, duct", f"{nS['total_length_m']:,.0f} m"),
              ("Wire (circuits)", f"{nS['wire_length_km']:.1f} km ({nS['circuits']:,})"),
              ("Wire mass", f"{nS['wire_mass_kg']:,.0f} kg"),
              ("Clamps", f"{nS['clamps']:,}"),
              ("Min clearance to structure", f"{nS['min_struct_clear_mm']:.1f} mm")]
    title0 = "Parametric systems routing · A320-class airliner"
    shots = []
    # A: exterior
    shots.append((150, lambda t: (orbit(C, 52000, 200 + 18 * t, 16 + 2 * t), dict(skin=1.0),
                                  title0, "Every harness, duct and line generated from the aircraft inputs and routed through the structure", 1.0, 0.0, None)))
    # B: x-ray
    shots.append((120, lambda t: (orbit(C, 52000, 218 + 12 * t, 18 + 6 * t), dict(skin=1.0 - 0.9 * ease(t), struct=0.9 * ease(t), interior=0.9 * ease(t), equip=ease(t)),
                                  "Airframe, cabin and equipment", f"{S0['aircraft']['frames']} frames · 40 stringers · {S0['aircraft']['floor_beams']} floor beams · {S0['aircraft']['seats']} seats in {S0['aircraft']['rows']} rows · {S0['parts']['interior_and_equipment']} cabin and equipment items", 1.0, 0.0, None)))
    # C: grow
    shots.append((330, lambda t: (orbit(C, 52000 - 6000 * ease(t), 230 + 70 * t, 24 + 10 * math.sin(math.pi * t)),
                                  dict(skin=0.10, struct=0.55, interior=0.55, equip=1.0, routes=1.0, grow=ease(min(1, t * 1.15)), scale=(4.0, 16.0)),
                                  "Systems routed by the 3D path-finder", f"{S0['trunks']} trunks first, then {S0['branches']} branches tapped off them · tubes drawn 4× for visibility",
                                  1.0, ease(t * 3), stats0[:3] if t > 0.4 else None)))
    # D: cabin fly-through (inside, looking aft along the crown)
    def cabin(t):
        x = 9700 + 7000 * ease(t)
        return (np.array([x + 7000, -150 + 300 * t, 1000]), np.array([x, 0.0, 1150]))
    shots.append((240, lambda t: (cabin(t), dict(skin=0.05, struct=0.8, interior=1.0, bins=0.28, equip=1.0, routes=1.0, grow=1.0, clamps=1.0, scale=(1.0, 3.0)),
                                  "Cabin crown and lower lobe", "cabin raceways with a PSU drop per row · air-conditioning ducts · IFE and seat power under the floor",
                                  1.0, 0.0, stats0[3:5], )))
    # E: wing
    def wing(t):
        f = lerp((17000, -4300, -1250), (19400, -10200, -900), ease(t))
        return (f, f + np.array([-5600 + 1500 * t, -4600, 5200]))
    shots.append((210, lambda t: (wing(t), dict(skin=0.06, struct=0.35, interior=0.6, equip=1.0, routes=1.0, grow=1.0, clamps=1.0, scale=(1.6, 5.0), wing_skin=0.07),
                                  "Wing leading and trailing edge", "slat, pylon, fuel-pump, light and tip-brake branches ahead of the front spar · spoiler and aileron actuators aft of the rear spar",
                                  1.0, 0.0, None)))
    # F: tail
    def tail(t):
        f = lerp((30600, 0, 200), (32900, 0, 600), ease(t))
        return (f, f + np.array([-2600 + 3800 * t, -6800, 2600 - 600 * t]))
    shots.append((210, lambda t: (tail(t), dict(skin=0.05, struct=0.28, interior=0.8, equip=1.0, routes=1.0, grow=1.0, clamps=1.0, scale=(1.5, 4.0), bhd=0.45, wing_skin=0.08),
                                  "Aft pressure bulkhead and tail cone", "wiring through grommets high, hydraulics and fuel low · elevator, rudder, THS actuators and the APU",
                                  1.0, 0.0, [("Bulkhead grommets", f"{len(s0.S['bhd_windows'])}"), ("Separation side 1 | side 2", f"{S0['separations_mm'].get('TECH-1 | TECH-2', 0):.0f} mm")])))
    # G: stretch
    if s1:
        def G(t):
            out = ease((t - 0.10) / 0.13)                 # old systems, structure, cabin fade out
            d = 2000.0 * ease((t - 0.24) / 0.20)           # fuselage plug grows
            inn = ease((t - 0.46) / 0.10)                  # regenerated structure and cabin fade in
            grow = ease((t - 0.52) / 0.40)                 # every route re-planned
            cpos = orbit((C[0] + d / 2, 0, -200), 56000, 268 - 12 * t, 14 + 4 * t)
            L = 37500 + d
            new = t >= 0.46
            st = [("Fuselage length", f"{L:,.0f} mm"),
                  ("Seat rows / seats", f"{(S1 if new else S0)['aircraft']['rows']} / {(S1 if new else S0)['aircraft']['seats']}"),
                  ("Frames", f"{(S1 if new else S0)['aircraft']['frames']}"),
                  ("Routes accepted", f"{S1['routes_ok'] if t > 0.92 else (S0['routes_ok'] if t < 0.23 else '...')}"),
                  ("Harness, tube, duct", f"{S1['total_length_m']:,.0f} m" if t > 0.92 else (f"{S0['total_length_m']:,.0f} m" if t < 0.23 else "...")),
                  ("Re-route, all systems", f"{S1['runtime_s']['total']:.0f} s")]
            a0 = dict(skin=0.12 if not new else 0.0, struct=0.5 * (1 - out), interior=0.5 * (1 - out), equip=1 - out,
                      routes=1 - out, grow=1.0, stretch=d, scale=(4.0, 16.0))
            a1 = dict(skin=0.12 if new else 0.0, struct=0.5 * inn, interior=0.5 * inn, equip=inn,
                      routes=1.0 if grow > 0 else 0.0, grow=grow, scale=(4.0, 16.0), stretch=0.0)
            return cpos, a0, "Change one input: fuselage +2,000 mm", "frames, floor beams, seat rows, PSUs, seat boxes and every route regenerate and re-route against the rules", 1.0, 1.0, st, a1
        shots.append((330, G))
    # H: hero + card
    fin = S1 or S0
    def Hs(t):
        cpos = orbit((C[0] + (1000 if s1 else 0), 0, -200), 50000 + 6000 * t, 300 + 25 * t, 30 - 6 * t)
        card = (ease((t - 0.55) / 0.3), [(f"{fin['routes_ok']} routes · {fin['total_length_m']:,.0f} m · {fin['wire_length_km']:.0f} km of wire", True),
                                          (f"{fin['clamps']:,} clamps · ≥ {fin['min_struct_clear_mm']:.1f} mm to structure · bend ≥ 10 × wire OD · segregated by side and class", False),
                                          ("In nTop as native implicits (thick-lattice graphs) · checked against the notebook bodies · path-finder generalized to 3D", False)])
        a = dict(skin=0.12, struct=0.5, interior=0.5, equip=1.0, routes=1.0, grow=1.0, scale=(4.0, 16.0))
        return cpos, (a if not s1 else dict(skin=0, routes=0)), "Airliner systems · fully parametric", "", 1.0 - ease((t - 0.5) / 0.2), 1.0 - ease((t - 0.5) / 0.2), None, (a if s1 else None), card
    ntop_frames = []          # nTop's viewport draws thin implicits coarsely at full-aircraft zoom; the film stays on the exact geometry
    if ntop_frames:
        chk = json.load(open(OUT / "ntop_check.json")) if (OUT / "ntop_check.json").exists() else {}
        st_n = [("Notebook", "Airliner - Systems.ntop"), ("Notebook output", "Airliner final geometry"),
                ("Checked against nTop bodies", f"{chk.get('samples', 0):,} samples"),
                ("Least clearance in nTop", f"{chk.get('min_gap_mm', 0):.1f} mm")]
        shots.append((len(ntop_frames) * 2, lambda t: dict(image=ntop_frames[min(len(ntop_frames) - 1, int(t * (len(ntop_frames) - 1) + 0.5))],
                     title="The same routes in nTop 6.4.3",
                     sub="one coloured mesh per system in the airframe notebook · structure with the systems holes · final geometry set as the notebook output",
                     legend=1.0, stats=st_n)))
    shots.append((210, Hs))

    shots = [(max(2, int(round(n * PACE))), fn) for n, fn in shots]
    if test:
        shots = [(3, (lambda fn: (lambda t: fn(0.15 + 0.35 * t)))(fn)) for n, fn in shots]
    total = sum(n for n, _ in shots)
    writer = None
    if not test:
        import imageio_ffmpeg
        writer = imageio_ffmpeg.write_frames(str(OUT / "airliner_systems_routing.mp4"), (W, H), fps=FPS, codec="libx264",
                                             pix_fmt_out="yuv420p", output_params=["-crf", "18", "-preset", "slow", "-movflags", "+faststart"], macro_block_size=8)
        writer.send(None)
    k = 0; t0 = time.time(); stills = []
    for si, (n, fn) in enumerate(shots):
        for i in range(n):
            t = i / max(1, n - 1)
            res = fn(t)
            if isinstance(res, dict):                     # captured nTop frames, shown as they are
                im = Image.open(res["image"]).convert("RGB").resize((W, H), Image.LANCZOS)
                im = overlay(im, res["title"], res["sub"], 1.0, res.get("legend", 0.0), res.get("stats"), 1.0, None)
                if writer: writer.send(np.ascontiguousarray(np.asarray(im)))
                else: im.save(OUT / f"test_{si}_{i}.png")
                k += 1
                continue
            (f, p), a0, title, sub, at, lg, st = res[:7]
            a1 = res[7] if len(res) > 7 else None
            card = res[8] if len(res) > 8 else None
            s0.set(**a0)
            if s1: s1.set(**(a1 or dict(skin=0, routes=0)))
            setcam(f, p)
            rw.Render(); w2i.Modified(); w2i.Update()
            img = w2i.GetOutput(); dims = img.GetDimensions()
            arr = vtk_to_numpy(img.GetPointData().GetScalars()).reshape(dims[1], dims[0], 3)[::-1]
            im = Image.fromarray(arr).resize((W, H), Image.LANCZOS)
            STILLS = {2: ("wide", n - 1), 3: ("cabin", n // 2), 4: ("wing", int(n * 0.6)), 5: ("tail", n // 2)}
            if not test and si in STILLS and i == STILLS[si][1]:
                im.save(OUT / f"still_{STILLS[si][0]}.png")
            im = overlay(im, title, sub, at, lg, st, 1.0, card)
            if writer: writer.send(np.ascontiguousarray(np.asarray(im)))
            else: im.save(OUT / f"test_{si}_{i}.png")
            if k == int(total * 0.22): im.save(OUT / "poster_systems.png")
            k += 1
            if k % 30 == 0: print(f"frame {k}/{total}  {time.time() - t0:.0f} s", flush=True)
    if writer:
        writer.close()
        import subprocess, imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        for crf in (28, 31, 34):          # web copy for the report page (<= 14 MB)
            web = OUT / "airliner_systems_routing_web.mp4"
            subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(OUT / "airliner_systems_routing.mp4"), "-vf", "scale=1280:-2",
                            "-c:v", "libx264", "-crf", str(crf), "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(web)], check=True)
            if web.stat().st_size < 14e6: break
        print("web copy", web.stat().st_size // 1024, "KB")
        hd = OUT / "airliner_systems_routing_1080p.mp4"          # 1080p copy for Slack / phone (<= 30 MB)
        for crf in (19, 22, 25):
            subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(OUT / "airliner_systems_routing.mp4"), "-vf", "scale=1920:-2:flags=lanczos",
                            "-c:v", "libx264", "-crf", str(crf), "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(hd)], check=True)
            if hd.stat().st_size < 29e6: break
        print("1080p copy", hd.stat().st_size // 1024, "KB")
    print("done", total, "frames", f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    main()
