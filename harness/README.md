# Harness and hydraulic routing (A320-style)

Routes wiring and hydraulic lines through the airframe in `../Airliner - Airframe.ntop` and builds them there as coloured bodies (sections 21-23).

## Live mode (in the notebook, section 24)
Routes now rebuild themselves when the airframe changes:

1. `Live export fuselage / wing_inner_local / keepout` evaluate FUSELAGE, the wing inner-skin field and the starter keep-out on fixed grids. The grid point files come from `ntop_route_adapter.py --setup`, and the values are written with `export_point_map`.
2. `Harness command` builds the parameter text (fuselage length, dihedral, wing-root point, spar planes). It sits behind `await` blocks on all three exports.
3. `Route harnesses (router)` (Run Command) runs `ntop_route_adapter.py`, which routes, validates and writes `live/routes/<ROUTE>.csv` and `report.json`.
4. `<ROUTE> live points` (`import_points`, behind an `await` on the Run Command) feed each `<ROUTE> centerline`, and so the tube. Each tube's box follows its centerline.

Measured on 6.3.3: a fuselage-length change takes about 180 s from the edit to the rebuilt tubes, about half field export and half routing. A geometry seen before reuses its cached result (cache key = parameters + field values rounded to 0.01 mm), and the routing step then takes about 1 s. A rejected request deletes the route files and exits 1, so the imports fail visibly rather than showing stale tubes.

Still static: the slat-actuator and pylon-connector boxes in the wing are fixed in the notebook. The router recomputes their positions from the live wing field, so after a span or sweep change the routes are right but those two boxes need moving.

## Run order (offline / first time)
1. `../console/sample_fields.py` (nTop console): samples FUSELAGE, the wing inner-skin field and the starter's wells, stowed gear and center tank onto grids (`fields/`).
2. `python route_harness.py`: places equipment, routes 10 lines, validates them and writes `routes.json` (about 90 s).
3. `../console/build_harness.py` (nTop console): builds routes, equipment and the aft-bulkhead penetrations.
4. `../console/verify_harness.py` (nTop console): re-checks every route against the real nTop structure bodies (`verify_ntop.json`).
5. `python ../tools/ntop_patch_view.py <file> view_spec.json`: colours. nTop has to save the file first; open the patched copy and `save_notebook_as` it.

## Method
This is the cooling router's pipeline (`Generic Mold Cooling Workflow/router`) generalized to 3D. The 3D router now lives in your package as `Generic Mold Cooling Workflow/router/src/cooling_router/router3d.py`, and `route_harness.py` imports it from there:
- a 26-connected voxel graph at 75 mm, searched with scipy Dijkstra;
- every voxel move is checked at its midpoint (the 3D version of `edge_allowed`);
- line-of-sight shortcut, then line-and-arc fillets at the bend radius;
- a repair step that drops or merges corners;
- dense validation of the final path.

Structure clearance comes from `airframe_sdf.py`, which mirrors the notebook's frames, stringers, floor beams, bulkheads and center wing box exactly (checked against nTop probes).

## Rules applied
Exact A320 routes are in controlled Airbus manuals, so these are the public rules:
- Side 1 (left) and side 2 (right) are segregated.
- Bend radius is at least 10 × bundle OD for wiring and 3 × OD for hydraulic tube.
- At least 9.5 mm (3/8 in) to structure.
- Clamps are at most 600 mm apart, at the frames.
- Wiring is at least 50 mm from hydraulics (150 mm preferred) and above them where practical.
- Routes cross the aft pressure bulkhead through grommeted holes and leave the fuselage at defined wing-root penetrations between FR26 and FR27.

## Known limits
- **Notional envelopes:** the cargo holds, avionics racks and actuators are placeholder boxes.
- **Static route geometry:** routes are fixed for L = 37,500 mm. After a parameter change, rerun steps 1-3; the bulkhead holes already follow the bulkhead station.
- **One exception to the routing order:** `HYD-BLUE` runs over `EFCS-1` for 0.29 m beside the main gear bay. The gap is 97 mm, above the 50 mm minimum.
