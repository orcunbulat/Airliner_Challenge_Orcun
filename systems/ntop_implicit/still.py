import os
_O = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems\out"
_c0 = view.get_camera(); _CAB = "Cabin interior (seats, bins, galleys, lavatories)"
notebook.set_block_visibility(_CAB, False)
try:
    view.set_camera(eye=[13200.0, -2600.0, 300.0], target=[15600.0, 1200.0, -1050.0], up=[0, 0, 1], view_width=3000.0, projection="perspective")
    view.screenshot(os.path.join(_O, "ntop_implicit_close.png"), width=3840, height=2160, render_mode="highest")
finally:
    notebook.set_block_visibility(_CAB, True); view.set_camera(**_c0)
print("ok")
