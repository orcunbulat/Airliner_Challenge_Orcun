# Run in nTop's console: 4K orbit of the Systems notebook in Adaptive render mode (sharp features).
#   _FRAMES = range(90) (default) or a list; _OUT = folder. Cabin hidden during the capture, restored after.
import json, math, os, time
_OUT = globals().get("_OUT", r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems\out\ntop_orbit")
_FR = list(globals().get("_FRAMES", range(90)))
os.makedirs(_OUT, exist_ok=True)
_CAB = "Cabin interior (seats, bins, galleys, lavatories)"
_cam0 = view.get_camera()
_T = [18800.0, 0.0, -300.0]
_log = []
notebook.set_block_visibility(_CAB, False)
try:
    for _k in _FR:
        _az = math.radians(205.0 + 360.0 * _k / 90.0); _el = math.radians(27.0 + 5.0 * math.sin(2 * math.pi * _k / 90.0))
        _R = 60000.0
        _eye = [_T[0] + _R * math.cos(_el) * math.cos(_az), _T[1] + _R * math.cos(_el) * math.sin(_az), _T[2] + _R * math.sin(_el)]
        view.set_camera(eye=_eye, target=_T, up=[0, 0, 1], view_width=41000.0, projection="orthographic")
        _t = time.time()
        view.screenshot(os.path.join(_OUT, f"f{_k:03d}.png"), width=3840, height=2160, render_mode=globals().get("_MODE", "adaptive"), ambient_occlusion=True)
        _log.append((_k, round(time.time() - _t, 1)))
finally:
    notebook.set_block_visibility(_CAB, True)
    view.set_camera(**_cam0)
json.dump(_log, open(os.path.join(_OUT, "capture_log.json"), "w"))
print("orbit", len(_log), "frames", sum(t for _, t in _log), "s")
