# Run in nTop's console: 4K perspective glide along the right wing (implicit tubes resolve crisply up close).
import json, math, os, time
_OUT = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems\out\ntop_glide"
os.makedirs(_OUT, exist_ok=True)
_CAB = "Cabin interior (seats, bins, galleys, lavatories)"
_cam0 = view.get_camera(); _n = int(globals().get("_N", 60)); _log = []
notebook.set_block_visibility(_CAB, False)
try:
    for _k in range(_n):
        _t = _k / max(1, _n - 1); _e = 0.5 - 0.5 * math.cos(math.pi * _t)
        _tg = [16800.0 + 3400.0 * _e, 2600.0 + 7400.0 * _e, -1150.0 + 250.0 * _e]
        _eye = [_tg[0] - 4200.0 + 1200.0 * _e, _tg[1] + 4800.0, _tg[2] + 3600.0 - 800.0 * _e]
        view.set_camera(eye=_eye, target=_tg, up=[0, 0, 1], view_width=6000.0, projection="perspective")
        _s = time.time()
        view.screenshot(os.path.join(_OUT, f"g{_k:03d}.png"), width=3840, height=2160, render_mode="highest")
        _log.append(round(time.time() - _s, 1))
finally:
    notebook.set_block_visibility(_CAB, True); view.set_camera(**_cam0)
print("glide", len(_log), sum(_log), "s")
