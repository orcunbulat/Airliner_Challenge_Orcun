# Airliner Challenge: airframe + routed systems

This is a submission for the internal [Commercial Airliner Challenge](https://claude.ai/artifact/RmDGwT9Ao7v7ALSGawoNjk) (#airliner-challenge-november). It starts from the A320-class seed OML, built in nTop 6.3.3 through the Notebook API with Claude Code. The airframe structure goes into the notebook as list-processed part families. A 3D path-finder then routes A320-style wiring harnesses and hydraulic lines through it, and runs live inside the notebook.

![Airframe + systems](anim/poster_routes.png)

Animation: [`anim/airliner_systems.gif`](anim/airliner_systems.gif) (27 s). There's a smaller copy in `anim/airliner_systems.webp`.

## What's in the model (`Airliner - Airframe.ntop`, stored with Git LFS)

| Notebook section | Content |
|---|---|
| 16 Airframe Parameters | Frame pitch 533 mm, 40 stringers, floor z −600 mm, bulkhead stations, spars at 15 / 65 %, rib pitch 600 mm |
| 17 Fuselage Structure | 68 frames, 40 stringers, 52 floor beams, 2 pressure bulkheads (aft one with 5 grommeted penetrations) |
| 18 Wing Structure | Front/rear spars, 25 ribs per wing and the center wing box, all with dihedral, mirrored like the starter's fuel tanks |
| 19-20 Display, Mass Properties | Family unions, mass / volume / CG per family (envelope masses) |
| 21-23 Harness | 10 colored routes, systems equipment, aft-bulkhead penetrations |
| 24 Harness Live Routing | Field exports → awaited Run Command (router) → route imports, so routes re-plan when the airframe changes |

The parts are list-processed, so the block count doesn't change with the station count. A ±2,000 mm fuselage change gives 72/56 or 64/49 frames/floor beams; every family stays `e_OK` and rebuilds in about 15 s.

### Routes

| Route | Color | Path | Length |
|---|---|---|---|
| EFCS-1 / EFCS-2 (side 1 left / side 2 right) | orange / purple | Avionics rack → sidewall → aft bulkhead → elevator/THS actuator | 29.7 m each |
| WING-1 / WING-2 | orange / purple | Avionics rack → wing-root pass-through (FR26/27) → leading-edge bay → slat actuator | 17.8 m each |
| FEEDER-1 / FEEDER-2 | red | Pylon connector → leading-edge bay → wing root → avionics rack | 13.4 m each |
| CABIN | cyan | Crown route, kept apart from the technical routes | 24.9 m |
| HYD-GREEN / YELLOW / BLUE | green / yellow / blue | Main gear bay (G, Y) or cockpit (B) → aft bulkhead → tail actuator | 15.5 / 15.5 / 32.5 m |

The routing follows the public rules. The exact A320 routes are in controlled Airbus manuals, so this isn't a copy of them.
- Side 1 and side 2 harnesses are segregated.
- Bend radius is at least 10 × bundle diameter for wiring and 3 × OD for hydraulic tube.
- At least 9.5 mm to structure; checked against the real nTop bodies, the minimum is 14.7 mm.
- Clamps are at most 600 mm apart (428 clamps, in `harness/clamps.csv`).
- Wiring is at least 50 mm from hydraulics and above it where practical. There is one documented exception: 0.29 m beside the main gear bay with a 97 mm gap.

## Layout

| Folder | Content |
|---|---|
| `spec/` | `airframe_spec.py`: the source of truth for part IDs (FRnn, STRnn, FBnn, RIBnn-L/R, ...) and instance tables for baseline and ±2,000 mm |
| `console/` | Scripts sent to nTop's Python console with `ntc.ps1 -File` (from nTopology/ntop-api-skills): airframe build, harness build, live loop, verification |
| `harness/` | Routing: `route_harness.py` (routes and rules), `airframe_sdf.py` (structure clearance fields), `ntop_route_adapter.py` (Run Command entry point), results and `README.md` |
| `anim/` | `build_meshes.py` and `render_anim.py` (offline VTK render) and the animation |
| `tools/` | Offline `.ntop` reader and the view/colour patcher |

**Dependency:** the 3D router is in the `cooling_router` package as `cooling_router/router3d.py`, alongside the planar cooling router it extends. `harness/route_harness.py` imports it from `Documents/nTop-AI/Generic Mold Cooling Workflow/router/src`; adjust that path, or ask for the package.

## Running it

- **Python 3.10** with numpy and scipy for routing. Add VTK, scikit-image and Pillow to render the animation.
- **Rebuilding the router's inputs:** the regenerable data (sampled fields, live exports, caches, meshes; about 150 MB) isn't in the repo. Rebuild it with:
  - `console/sample_fields.py`, sent to nTop;
  - `python harness/ntop_route_adapter.py --setup --live harness/live`;
  - then `python harness/route_harness.py`.
- **Live loop on another machine:** the Run Command block in section 24 points to this machine's Python and folders. Update the paths in `Harness command prefix` and `Harness working directory` (and in `console/*.py`) before relying on it. The notebook opens with the cached build either way.

## Known limits

- **Notional envelopes:** the frames, stringers and other parts are notional envelopes, so masses are envelope masses. The center wing box is still solid.
- **Wing equipment:** the slat-actuator and pylon-connector boxes don't follow span or sweep changes yet. The routes themselves do.
- **Placeholders:** there are no engines in the seed. The avionics racks and cargo holds are placeholder boxes.
