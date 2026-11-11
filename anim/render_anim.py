"""Render the airframe + systems animation (offscreen VTK) to anim/airliner_systems.gif."""
import json, math
from pathlib import Path
import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
from PIL import Image, ImageDraw, ImageFont

A = Path(__file__).parent
W, H, SS, FPS = 800, 450, 2, 12
BG_TOP, BG_BOT = (0.17, 0.18, 0.21), (0.07, 0.075, 0.09)


def polydata(v, f):
    pts = vtk.vtkPoints(); pts.SetData(numpy_to_vtk(np.ascontiguousarray(v, np.float64), deep=True))
    ca = vtk.vtkCellArray()
    ca.SetData(numpy_to_vtkIdTypeArray(np.arange(0, 3 * len(f) + 1, 3, dtype=np.int64), deep=True),
               numpy_to_vtkIdTypeArray(np.ascontiguousarray(f, np.int64).ravel(), deep=True))
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(ca)
    return pd


def finish(pd, smooth=False, feature=35.0, iters=12):
    if smooth:
        s = vtk.vtkWindowedSincPolyDataFilter(); s.SetInputData(pd); s.SetNumberOfIterations(iters); s.SetPassBand(0.05 if iters > 12 else 0.08)
        s.NormalizeCoordinatesOn(); s.Update(); pd = s.GetOutput()
    n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SetFeatureAngle(feature); n.SplittingOn(); n.ConsistencyOn()
    n.AutoOrientNormalsOff(); n.Update()
    return n.GetOutput()


def actor(pd, color, opacity=1.0, spec=0.25):
    m = vtk.vtkPolyDataMapper(); m.SetInputData(pd); m.ScalarVisibilityOff()
    a = vtk.vtkActor(); a.SetMapper(m)
    p = a.GetProperty(); p.SetColor(*color); p.SetOpacity(opacity); p.SetSpecular(spec); p.SetSpecularPower(30)
    p.SetDiffuse(0.85); p.SetAmbient(0.12)
    return a


def tube_pd(pts, r, frac=1.0, scale=1.0):
    r = r * scale
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); s = np.r_[0, np.cumsum(seg)]; Ltot = s[-1]
    # densify lines so partial drawing is smooth
    dense = [pts[0]]
    for a, b, l in zip(pts[:-1], pts[1:], seg):
        n = max(1, int(l / 100.0))
        dense += [a + (b - a) * k / n for k in range(1, n + 1)]
    pts = np.array(dense); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    keep = s <= frac * Ltot + 1e-6
    p = pts[keep]
    if frac < 1.0 and keep.sum() < len(pts):
        i = keep.sum(); t = (frac * Ltot - s[i - 1]) / max(1e-9, s[i] - s[i - 1]); p = np.vstack([p, pts[i - 1] + t * (pts[i] - pts[i - 1])])
    if len(p) < 2: p = pts[:2] if frac > 0 else np.array([pts[0], pts[0] + 1e-3])
    line = vtk.vtkPolyLineSource(); vp = vtk.vtkPoints(); vp.SetData(numpy_to_vtk(np.ascontiguousarray(p), deep=True))
    line.SetPoints(vp)
    tf = vtk.vtkTubeFilter(); tf.SetInputConnection(line.GetOutputPort()); tf.SetRadius(r); tf.SetNumberOfSides(14); tf.CappingOn(); tf.Update()
    return tf.GetOutput()


class State:
    def __init__(self, tag, ren):
        z = np.load(A / f"meshes_{tag}.npz"); keys = sorted({k[:-2] for k in z.files})
        self.groups = {}
        self.rts = json.load(open(A / f"routes_{tag}.json"))
        for k in keys:
            v, f = z[k + ".v"], z[k + ".f"]
            self.groups[k] = (v, f)
        self.ren = ren; self.actors = {}
        cols = {"frames": (0.80, 0.82, 0.86), "stringers": (0.68, 0.70, 0.75), "floor_beams": (0.60, 0.63, 0.68),
                "bulkheads": (0.74, 0.77, 0.82), "spars": (0.56, 0.62, 0.72), "ribs": (0.66, 0.71, 0.80), "center_box": (0.52, 0.56, 0.64)}
        for k, (v, f) in self.groups.items():
            if k.startswith("skin_"):
                a = actor(finish(polydata(v, f), smooth=True, feature=80, iters=12 if k == 'skin_fuselage' else 40), (0.84, 0.87, 0.92), 1.0, 0.35)
                self.actors[k] = (a, "skin")
            elif k.startswith("equip:"):
                self.actors[k] = (actor(finish(polydata(v, f)), (0.23, 0.24, 0.28)), "equip")
            else:
                self.actors[k] = (actor(finish(polydata(v, f)), cols.get(k, (0.7, 0.7, 0.75))), "struct")
        for k, (a, g) in self.actors.items(): ren.AddActor(a)
        self.route_actors = []; self.frac = {}
        for r in self.rts:
            a = actor(tube_pd(np.array(r["pts"]), r["r"]), tuple(r["color"]), 1.0, 0.45)
            ren.AddActor(a); self.route_actors.append((a, r))
        self.base = {k: vtk_to_numpy(a.GetMapper().GetInput().GetPoints().GetData()).copy() for k, (a, g) in self.actors.items()}

    def set(self, skin=1.0, struct=1.0, equip=1.0, routes=1.0, draw=1.0, explode=0.0, stretch=0.0, rscale=4.0, bhd=0.0):
        for k, (a, g) in self.actors.items():
            op = {"skin": skin, "struct": struct, "equip": equip}[g]
            if k == "bulkheads": op = max(op, bhd)
            a.SetVisibility(op > 0.01); a.GetProperty().SetOpacity(min(op, 1.0))
            dz = {"skin": 6000.0, "struct": 0.0, "equip": -5000.0}[g] * explode
            a.SetPosition(0, 0, dz)
            if stretch and (k.startswith("skin_fuselage") or k in ("skin_ht", "skin_vt") or "tail" in k):
                pts = a.GetMapper().GetInput().GetPoints(); arr = vtk_to_numpy(pts.GetData()); b = self.base[k]
                arr[:, 0] = np.where(b[:, 0] >= 21000.0, b[:, 0] + stretch, b[:, 0]); pts.Modified()
        for a, r in self.route_actors:
            a.SetVisibility(routes > 0.01 and draw > 0.0); a.GetProperty().SetOpacity(min(routes, 1.0))
            hyd = r["name"].startswith("HYD")
            a.SetPosition(0, 0, (-7500.0 if hyd else -4500.0) * explode)
            if self.frac.get(r["name"]) != (draw, rscale) and a.GetVisibility():
                a.GetMapper().SetInputData(tube_pd(np.array(r["pts"]), r["r"], draw, rscale)); self.frac[r["name"]] = (draw, rscale)


def ease(t): t = min(1.0, max(0.0, t)); return t * t * (3 - 2 * t)


def font(size, bold=False):
    for f in (("segoeuib.ttf" if bold else "segoeui.ttf"), "arial.ttf"):
        try: return ImageFont.truetype(f"C:/Windows/Fonts/{f}", size)
        except OSError: pass
    return ImageFont.load_default()


F1, F2 = font(19, True), font(14)


def caption(img, title, sub):
    d = ImageDraw.Draw(img)
    d.rectangle([0, H - 56, W, H], fill=(20, 21, 24))
    d.text((14, H - 52), title, font=F1, fill=(236, 238, 242))
    d.text((14, H - 26), sub, font=F2, fill=(168, 172, 180))
    return img


def main():
    ren = vtk.vtkRenderer(); ren.GradientBackgroundOn(); ren.SetBackground(*BG_BOT); ren.SetBackground2(*BG_TOP)
    ren.SetUseDepthPeeling(1); ren.SetMaximumNumberOfPeels(6); ren.SetOcclusionRatio(0.05)
    rw = vtk.vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.SetSize(W * SS, H * SS); rw.SetAlphaBitPlanes(1); rw.SetMultiSamples(0)
    rw.AddRenderer(ren)
    lk = vtk.vtkLightKit(); lk.AddLightsToRenderer(ren)
    s0, s1 = State("L37500", ren), State("L39500", ren)
    cam = ren.GetActiveCamera(); cam.SetViewAngle(28)
    w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(rw); w2i.SetInputBufferTypeToRGB(); w2i.ReadFrontBufferOff()

    def camera(center, dist, az, el):
        a, e = math.radians(az), math.radians(el)
        c = np.array(center); pos = c + dist * np.array([-math.cos(e) * math.cos(a), -math.cos(e) * math.sin(a), math.sin(e)])
        cam.SetFocalPoint(*c); cam.SetPosition(*pos); cam.SetViewUp(0, 0, 1); ren.ResetCameraClippingRange()

    WHOLE, TAIL = ((18800, 0, -200), 50000), ((31300, 0, 250), 9500)
    shots = []   # (n, fn(t) -> ((center, dist, az, el), s0 kwargs, s1 kwargs, title, sub))
    base = "L 37,500 mm · D 3,950 mm · span 34,000 mm · LE sweep 27° · dihedral 5°"
    S = lambda **k: k
    note = " · tubes drawn 4× thicker"
    shots.append((30, lambda t: ((*WHOLE, 28 + 14 * t, 22), S(skin=1.0 - 0.15 * t, struct=0, equip=0, routes=0), None,
                  "Commercial airliner challenge · A320-class airframe built in nTop 6.3.3", base)))
    shots.append((30, lambda t: ((*WHOLE, 42 + 14 * t, 22), S(skin=0.85 - 0.73 * ease(t), struct=ease(t) * 0.8, equip=0, routes=0), None,
                  "Airframe structure, list-processed in the notebook",
                  "68 frames · 40 stringers · 52 floor beams · 2 pressure bulkheads · 50 ribs · 4 spars · center wing box")))
    shots.append((48, lambda t: ((*WHOLE, 56 + 22 * t, 24), S(skin=0.12, struct=0.8 - 0.45 * ease(2 * t), equip=ease(2 * t), routes=1, draw=ease(t)), None,
                  "Systems routed through the structure by the 3D path-finder",
                  f"orange side 1 · purple side 2 · red feeders · cyan cabin · green / yellow / blue hydraulics · {int(100 * ease(t))} %" + note)))
    def dolly(t, back=False):
        u = ease(1 - t if back else t)
        c = np.array(WHOLE[0]) + u * (np.array(TAIL[0]) - np.array(WHOLE[0])); d = WHOLE[1] + u * (TAIL[1] - WHOLE[1])
        return (tuple(c), d), u
    sub_tail = "EFCS side 1 / side 2 at z +450 · hydraulics G / B / Y at z −300 (wiring above fluid lines) · to the elevator / THS actuator"
    shots.append((30, lambda t: ((*dolly(t)[0], 78 + 62 * dolly(t)[1], 24 - 6 * dolly(t)[1]),
                  S(skin=0.10, struct=0.35 - 0.12 * ease(t), equip=1, routes=1, rscale=4.0 - 2.2 * ease(t), bhd=0.6 * ease(t)), None,
                  "Aft pressure bulkhead: routes pass through grommeted penetrations", sub_tail)))
    shots.append((14, lambda t: ((*TAIL, 140 + 6 * t, 18), S(skin=0.10, struct=0.23, equip=1, routes=1, rscale=1.8, bhd=0.6), None,
                  "Aft pressure bulkhead: routes pass through grommeted penetrations",
                  "clearance ≥ 9.5 mm to structure, verified against the nTop bodies · bend radius ≥ 10 × bundle diameter")))
    shots.append((30, lambda t: ((*dolly(t, True)[0], 146 - 56 * ease(t), 18 - 8 * ease(t)),
                  S(skin=0.12, struct=0.23 + 0.12 * ease(t), equip=1, routes=1, rscale=1.8 + 2.2 * ease(t), bhd=0.6 * (1 - ease(t))), None,
                  "Systems overview", "210 m of harness and tube · 428 clamps, one per frame crossing (≤ 600 mm apart)" + note)))
    exsub = "skin +6,000 mm · wiring −4,500 mm · equipment −5,000 mm · hydraulics −7,500 mm"
    shots.append((30, lambda t: ((*WHOLE, 90 + 6 * t, 10), S(skin=0.35, struct=0.55, equip=1, routes=1, explode=ease(t)), None,
                  "Exploded view", f"{exsub} · explode {ease(t):.2f}")))
    shots.append((18, lambda t: ((*WHOLE, 96 + 4 * t, 10), S(skin=0.35, struct=0.55, equip=1, routes=1, explode=1.0), None,
                  "Exploded view", f"{exsub} · explode 1.00")))
    shots.append((24, lambda t: ((*WHOLE, 100 - 4 * t, 10 + 2 * t), S(skin=0.35 - 0.23 * ease(t), struct=0.55 - 0.2 * ease(t), equip=1, routes=1, explode=1 - ease(t)), None,
                  "Exploded view", f"collapsing · explode {1 - ease(t):.2f}")))
    def stretch(t):
        d = 2000 * ease(t); x = min(1.0, max(0.0, (t - 0.35) / 0.3))
        return ((WHOLE[0][0] + d / 2, 0, -200), WHOLE[1] + d), d, x, 37500 + d, (68 if x < 0.5 else 72)
    shots.append((48, lambda t: ((*stretch(t)[0], 96 - 6 * t, 12),
                  S(skin=0.12, struct=0.35 * (1 - stretch(t)[2]), equip=1, routes=1 - stretch(t)[2], stretch=stretch(t)[1]),
                  S(skin=0.0, struct=0.35 * stretch(t)[2], equip=0, routes=stretch(t)[2]),
                  "Fuselage +2,000 mm: structure regenerates and the routes are re-planned",
                  f"fuselage length {stretch(t)[3]:,.0f} mm · frames {stretch(t)[4]} · Run Command re-routes in 85 s · every rule re-verified")))
    shots.append((30, lambda t: (((WHOLE[0][0] + 1000, 0, -200), WHOLE[1] + 2000, 90 - 62 * ease(t), 12 + 10 * ease(t)),
                  S(skin=0.12, struct=0, equip=1, routes=0, stretch=2000), S(skin=0, struct=0.35, equip=0, routes=1),
                  "Airliner challenge · airframe + systems",
                  "fuselage length 39,500 mm · 72 frames · 10 routes accepted · ≥ 14.7 mm to structure · bend ≥ 10 × D")))
    import os
    test = os.environ.get("ANIM_TEST")
    if test:
        shots = [(1, (lambda fn: (lambda t: fn(0.6)))(fn)) for n, fn in shots]
    frames = []
    total = sum(n for n, _ in shots); k = 0
    for n, fn in shots:
        for i in range(n):
            t = i / max(1, n - 1)
            (center, dist, az, el), a0, a1, title, sub = fn(t)
            s0.set(**a0)
            s1.set(**(a1 or dict(skin=0, struct=0, equip=0, routes=0)))
            camera(center, dist, az, el)
            rw.Render(); w2i.Modified(); w2i.Update()
            img = w2i.GetOutput(); dims = img.GetDimensions()
            arr = vtk_to_numpy(img.GetPointData().GetScalars()).reshape(dims[1], dims[0], 3)[::-1]
            im = Image.fromarray(arr).resize((W, H), Image.LANCZOS)
            frames.append(caption(im, title, sub)); k += 1
            if k % 25 == 0: print(f"frame {k}/{total}", flush=True)
    if test:
        for i, f in enumerate(frames): f.save(A / f"test_{i:02d}.png")
        print("test stills", len(frames)); return
    frames[0].save(A / "poster.png")
    frames[len(frames) // 3].save(A / "poster_routes.png")
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=255, dither=Image.FLOYDSTEINBERG) for f in frames]
    pal[0].save(A / "airliner_systems.gif", save_all=True, append_images=pal[1:], duration=int(1000 / FPS), loop=0, optimize=True)
    frames[0].save(A / "airliner_systems.webp", save_all=True, append_images=frames[1:], duration=int(1000 / FPS), loop=0, quality=82)
    print("wrote", total, "frames")


if __name__ == "__main__":
    main()
