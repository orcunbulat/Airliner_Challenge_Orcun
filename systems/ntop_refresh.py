# Run in nTop's console after a re-route + export_ntop.py:
#  remove "Airliner final geometry" (its union and implicit_from_mesh blocks are nested in it), re-import the system
#  meshes, rebuild the final geometry and set it as the notebook output again (ntop_output.py part 3).
import json, os
exec(compile(open(r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\console\airframe_lib.py", encoding="utf-8").read(), "airframe_lib.py", "exec"))
_D = r"C:\Users\orcunbulat\Documents\nTop-AI\Airliner_Challenge\Airliner_Challenge_Orcun\systems"
if exists("Airliner final geometry"):
    notebook.delete_variable("Airliner final geometry")
exec(compile(open(os.path.join(_D, "ntop_reimport.py"), encoding="utf-8").read(), "ntop_reimport.py", "exec"))
_src = open(os.path.join(_D, "ntop_output.py"), encoding="utf-8").read()
out = {"deleted": [], "errors": []}
exec(compile(_src[_src.index("# ---- 3. final geometry"):], "ntop_output.py#3", "exec"))
