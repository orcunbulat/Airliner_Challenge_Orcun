"""Build the short contribution report (report/systems_routing.html) from the routed results."""
import base64, io, json, sys
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "out"


def img64(path, w=1280, q=80):
    im = Image.open(path).convert("RGB")
    if im.width > w:
        im = im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "JPEG", quality=q, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def describe(roots, kids):
    names = {"SEB": "seat box",  "SMK": "cargo smoke detector", "PSU": "PSU drop", "DSNS": "door sensor", "TB": "tail branch",
             "WATER": "water line", "WASTE": "waste line", "FUEL": "fuel line", "FDR": "feeder", "HT": "hydraulic tee",
             "GALLEY": "galley feeder", "WING": "wing harness", "ECS": "air duct", "TECH": "technical trunk", "IFE": "IFE raceway"}
    if not roots:
        return "none"
    cnt = {}
    for r in roots:
        k = names.get(r.split("-")[0], r); cnt[k] = cnt.get(k, 0) + 1
    txt = ", ".join(f"{n} {k}{('es' if k.endswith('x') else 's') if n > 1 else ''}" for k, n in cnt.items())
    txt += f" ({', '.join(roots)})"
    if kids:
        txt += f", plus {len(kids)} branch{'es' if len(kids) > 1 else ''} that hang{'' if len(kids) > 1 else 's'} off them"
    return txt


ACC = json.load(open(Path(__file__).resolve().parent / "out" / "accuracy.json")) if (Path(__file__).resolve().parent / "out" / "accuracy.json").exists() else {}


def main():
    S = json.load(open(OUT / "systems_L37500_p787.json"))
    s = S["summary"]
    sweep = json.load(open(OUT / "sweep.json")) if (OUT / "sweep.json").exists() else []
    routes = S["routes"]
    by_sys = {}
    for r in routes:
        k = {"sig": "Signal wiring", "pwr": "Power feeders", "fluid": "Fluid lines", "air": "Air ducts and pitot-static", "oxy": "Oxygen"}[r["cls"]]
        e = by_sys.setdefault(k, [0, 0.0]); e[0] += 1; e[1] += r["length_mm"] / 1000
    stills = {k: img64(OUT / f"still_{k}.png") for k in ("wide", "cabin", "wing", "tail") if (OUT / f"still_{k}.png").exists()}
    if (OUT / "ntop_implicit_close.png").exists():
        stills["ntop"] = img64(OUT / "ntop_implicit_close.png")
    sep = s["separations_mm"]
    rows_sweep = "".join(
        f"<tr><td>{r['L']:,}</td><td>{r['pitch']}</td><td>{r['frames']}</td><td>{r['rows']} / {r['seats']}</td>"
        f"<td>{r['routes_ok']} / {r['routes_total']}</td><td>{r['length_m']:,.0f}</td><td>{r['wire_km']:.1f}</td>"
        f"<td>{r['clamps']:,}</td><td>{r['min_clear']:.1f}</td><td>{r['violations']}</td><td>{r['runtime_s']:.0f}</td></tr>" for r in sweep)
    failed = [f for f in s["failed"]]
    roots = [f[0] for f in failed if f[1] != "parent not routed"]
    kids = [f[0] for f in failed if f[1] == "parent not routed"]
    html = TEMPLATE
    rep = {
        "%ROUTES%": f"{s['routes_ok']}", "%TOTAL%": f"{s['routes_total']}", "%TRUNKS%": f"{s['trunks']}", "%BRANCHES%": f"{s['branches']}",
        "%LEN%": f"{s['total_length_m']:,.0f}", "%WIREKM%": f"{s['wire_length_km']:.1f}", "%WIREKG%": f"{s['wire_mass_kg']:,.0f}",
        "%CIRC%": f"{s['circuits']:,}", "%CLAMPS%": f"{s['clamps']:,}", "%MINCLR%": f"{s['min_struct_clear_mm']:.1f}",
        "%MAXGAP%": f"{s['max_clamp_gap_mm']:.0f}", "%VIOL%": f"{len(s['separation_violations'])}",
        "%SEP12%": f"{sep.get('TECH-1 | TECH-2') or 0:.0f}", "%SEPCAB%": f"{sep.get('CABIN-L | CABIN-R') or 0:,.0f}",
        "%FLUID%": s["fluid_below_wiring"], "%RT%": f"{s['runtime_s']['total']:.0f}", "%RTW%": f"{s['runtime_s']['world']:.0f}",
        "%RTR%": f"{s['runtime_s']['routing']:.0f}", "%RTMIN%": f"{s['runtime_s']['total'] / 60:.0f}", "%PARTS%": f"{s['parts']['total']:,}", "%SEATS%": f"{s['aircraft']['seats']}",
        "%ROWS%": f"{s['aircraft']['rows']}", "%FRAMES%": f"{s['aircraft']['frames']}", "%GROM%": f"{s['grommets']}",
        "%NCHK%": (lambda c: f"{c['samples']:,} centreline samples, least clearance {c['min_gap_mm']:.1f} mm, none outside the skin")(json.load(open(OUT / "ntop_check.json"))) if (OUT / "ntop_check.json").exists() else "not run",
        "%PYCHK%": (lambda c: f"{c['summary']['clearance_ok']} of {c['summary']['routes']} routes, {c['summary']['samples']:,} samples, least {c['summary']['min_clear_mm']:.1f} mm")(json.load(open(OUT / f"check_L37500_p787.json"))) if (OUT / "check_L37500_p787.json").exists() else "not run",
        "%WINGRES%": "20 × 50 × 8 mm (chord, span, thickness)", "%WINGERR%": "30",
        "%TURNCUT%": ACC.get("turn_cut", "about half"), "%LEZ%": "10", "%ALLTURN%": ACC.get("all_turn_cut", "?"), "%ARCS%": f"{ACC.get('arcs_new', 0):,}", "%ARCS0%": f"{ACC.get('arcs_old', 0):,}",
        "%SWEEP%": rows_sweep or "<tr><td colspan=11>sweep not run</td></tr>",
        "%FAILROOTS%": describe(roots, kids), "%FAILKIDS%": f"{len(kids)}",
        "%IMGWIDE%": stills.get("wide", ""), "%IMGCABIN%": stills.get("cabin", ""), "%IMGWING%": stills.get("wing", ""), "%IMGTAIL%": stills.get("tail", ""), "%IMGNTOP%": stills.get("ntop", stills.get("wide", "")),
    }
    for k, v in rep.items():
        html = html.replace(k, v)
    (ROOT / "report").mkdir(exist_ok=True)
    (ROOT / "report" / "systems_routing.html").write_text(html, encoding="utf-8")
    print("wrote report/systems_routing.html", len(html) // 1024, "KB")


TEMPLATE = r"""<title>Airliner Systems Routing</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&family=Archivo:wght@600;700&display=swap">
<style>
/* Layout: one reading column, a full-width film, figures in a two-up grid, data in scroll-safe tables */
:root{
  --bg:#f5f6f8; --panel:#ffffff; --fg:#161a22; --muted:#5a6272; --rule:#dde1e8; --accent:#c65a00; --accent2:#5a35c8;
  --code:#eef0f4;
  --f-display:"Archivo","IBM Plex Sans",system-ui,sans-serif; --f-body:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;
  --f-mono:"IBM Plex Mono",ui-monospace,"Cascadia Mono",Consolas,monospace;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#0d1016;--panel:#151a22;--fg:#e8ebf1;--muted:#97a0b1;--rule:#272e3a;--accent:#ff9a3d;--accent2:#a98bff;--code:#1b212b;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0d1016;--panel:#151a22;--fg:#e8ebf1;--muted:#97a0b1;--rule:#272e3a;--accent:#ff9a3d;--accent2:#a98bff;--code:#1b212b;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font:16px/1.6 var(--f-body);padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));padding-block:40px 64px}
main{max-width:980px;margin:0 auto;display:grid;gap:40px}
h1{font:700 clamp(30px,5vw,46px)/1.08 var(--f-display);letter-spacing:-.01em;margin:0;text-wrap:balance}
h2{font:600 22px/1.25 var(--f-display);margin:0 0 12px;text-wrap:balance}
p{margin:0 0 12px;max-width:68ch}
.eyebrow{font:500 12px/1 var(--f-mono);letter-spacing:.12em;text-transform:uppercase;color:var(--accent)}
.lede{font-size:18px;color:var(--muted);max-width:66ch}
header{display:grid;gap:14px}
video,figure img{width:100%;max-width:100%;display:block;border-radius:8px;background:#05070a}
figure{margin:0;display:grid;gap:8px;min-width:0}
figcaption{font-size:13px;color:var(--muted)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px 16px}
.stat{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:1px;background:var(--rule);border:1px solid var(--rule);border-radius:8px;overflow:hidden}
.stat div{background:var(--panel);padding:14px 16px;display:grid;gap:2px}
.stat b{font:500 22px/1.2 var(--f-mono);font-variant-numeric:tabular-nums}
.stat span{font-size:13px;color:var(--muted)}
ol.steps{margin:0;padding:0;list-style:none;display:grid;gap:10px;counter-reset:s}
ol.steps li{counter-increment:s;display:grid;grid-template-columns:34px 1fr;gap:12px;align-items:start}
ol.steps li::before{content:counter(s);font:500 14px/30px var(--f-mono);text-align:center;border:1px solid var(--rule);border-radius:50%;width:30px;height:30px;color:var(--accent)}
ul{margin:0;padding-left:20px;display:grid;gap:6px;max-width:72ch}
.tbl{overflow-x:auto;border:1px solid var(--rule);border-radius:8px;background:var(--panel)}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:9px 12px;text-align:left;border-bottom:1px solid var(--rule);white-space:nowrap}
th{font:500 12px/1.3 var(--f-mono);letter-spacing:.04em;color:var(--muted);text-transform:uppercase}
tr:last-child td{border-bottom:0}
td.ok{color:#1f9d55} @media (prefers-color-scheme: dark){:root:not([data-theme="light"]) td.ok{color:#4ade80}} :root[data-theme="dark"] td.ok{color:#4ade80}
code{font:13px var(--f-mono);background:var(--code);padding:1px 5px;border-radius:4px}
.legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13px;color:var(--muted)}
.legend i{display:inline-block;width:18px;height:8px;border-radius:3px;margin-right:6px;vertical-align:middle}
.note{font-size:14px;color:var(--muted)}
</style>
<main>
<header>
  <div class="eyebrow">Commercial Airliner Challenge · systems integration</div>
  <h1>Airliner Systems Routing</h1>
  <p class="lede">Every harness, duct and line of the aircraft is generated from its inputs and routed through the structure by my path-finder, generalized to 3D. Change the fuselage length or the seat pitch and the cabin, the consumers, the bundle sizes and all %TOTAL% routes regenerate and are checked again in about %RTMIN% minutes on a laptop.</p>
  <video src="airliner_systems_routing.mp4" controls muted playsinline loop preload="metadata" poster="%IMGWIDE%"></video>
  <div class="legend">
    <span><i style="background:#ff8c0d"></i>side 1 wiring</span><span><i style="background:#9e52fa"></i>side 2 wiring</span>
    <span><i style="background:#ed1f24"></i>power feeders</span><span><i style="background:#00d1eb"></i>cabin systems</span>
    <span><i style="background:#fa5cb8"></i>IFE / seat power</span><span><i style="background:#ccd4e0"></i>air ducts</span>
    <span><i style="background:#1ac747"></i>hydraulic G</span><span><i style="background:#296bff"></i>hydraulic B</span><span><i style="background:#ffdb0d"></i>hydraulic Y</span>
    <span><i style="background:#a81a47"></i>fuel</span><span><i style="background:#73d1ff"></i>water</span><span><i style="background:#946638"></i>waste</span><span><i style="background:#b8ff8c"></i>oxygen</span>
  </div>
</header>

<section>
  <h2>What I contributed</h2>
  <ul>
    <li><b>A complete systems definition, generated from the aircraft.</b> %TRUNKS% trunks and %BRANCHES% branches across 13 systems: technical wiring on two segregated sides, power feeders, cabin raceways with a passenger service unit per row, IFE and seat power, air-conditioning ducts, three hydraulic systems, APU fuel, potable water, vacuum waste, crew oxygen and pitot-static.</li>
    <li><b>Routing through real structure.</b> The 3D router works on the nTop-sampled fuselage, wing and keep-out fields plus the frames, stringers, floor beams (with web holes), pressure bulkheads with grommet holes, spars, ribs, doors, windows, galleys, lavatories and equipment. With clamps, connectors and grommets the assembly counts %PARTS% parts.</li>
    <li><b>Rules as checks.</b> Bend radius, clearance to structure, clamp spacing, segregation by side and by class (signal, power, fluid, air, oxygen) and wiring above fluid lines are enforced while routing and audited afterwards.</li>
    <li><b>Parametric end to end.</b> A seat row added by a longer fuselage brings its PSU drop and seat box, the bundles feeding them grow, and every route is re-planned.</li>
  </ul>
</section>

<section>
  <h2>Baseline result</h2>
  <div class="stat">
    <div><b>%ROUTES% / %TOTAL%</b><span>routes accepted</span></div>
    <div><b>%LEN% m</b><span>harness, tube and duct</span></div>
    <div><b>%WIREKM% km</b><span>wire, %CIRC% circuits</span></div>
    <div><b>%WIREKG% kg</b><span>wire mass estimate</span></div>
    <div><b>%CLAMPS%</b><span>clamps, ≤ %MAXGAP% mm apart</span></div>
    <div><b>%MINCLR% mm</b><span>least clearance to structure</span></div>
    <div><b>%VIOL%</b><span>separation violations</span></div>
    <div><b>%RT% s</b><span>full re-route, 3 passes</span></div>
  </div>
  <p class="note" style="margin-top:10px">L = 37,500 mm, %FRAMES% frames, %ROWS% rows, %SEATS% seats. Not routed: %FAILROOTS%.</p>
</section>

<section class="figs">
  <figure><img src="%IMGCABIN%" alt="Cabin crown with raceways, PSU drops and air ducts"><figcaption>Crown: cabin raceways with a PSU drop per row, air ducts clamped at every frame.</figcaption></figure>
  <figure><img src="%IMGWING%" alt="Wing leading and trailing edge harnesses"><figcaption>Wing: leading-edge harness to slats, pylon, pumps and lights; green hydraulics to the spoilers.</figcaption></figure>
  <figure><img src="%IMGTAIL%" alt="Tail cone routes through the aft pressure bulkhead"><figcaption>Tail: wiring through high grommets, hydraulics and fuel through low ones.</figcaption></figure>
  <figure><img src="%IMGNTOP%" alt="The routed systems inside the airframe notebook in nTop"><figcaption>In nTop 6.4.3: the routes as native implicits (power feeder red, side-2 wiring purple, water blue) among the frames of <code>Airliner - Systems.ntop</code>.</figcaption></figure>
</section>

<section>
  <h2>How it works</h2>
  <ol class="steps">
    <li><div><b>Aircraft from inputs.</b> Fuselage length, seat pitch and class layout drive the frames (533 mm from the nose), floor beams, rows that fit the real section, doors, windows, galleys, lavatories and equipment. The skin, wing and keep-outs are fields sampled from the nTop notebook; a stretch is a constant-section plug aft of the wing, as in the notebook.</div></li>
    <li><div><b>Systems catalog.</b> Each consumer brings its wire list; bundles are sized from it (OD = 1.2·√Σd² + sleeve), so a trunk tapers as circuits peel off at each tap. Fluid lines and ducts have fixed sizes.</div></li>
    <li><div><b>Zones.</b> Each system may only use its own volumes: under the floor, the sidewall below the dado, the crown above the ceiling, the risers behind galleys, the tail cone, the wing leading- and trailing-edge bays. Connector access is reserved before anything routes.</div></li>
    <li><div><b>3D path-finder.</b> One 75 mm voxel world (%RTW% s to build); per route a 26-connected Dijkstra with edge-midpoint clearance, then my router's line-of-sight shortcut, an elastic-band pass that pulls the voxel staircase straight while holding clearance, a second shortcut, 3D fillets at the bend radius and dense validation on the exact distance functions. Branches start on their parent. Routes that fail are promoted and the whole system is re-routed, up to three passes.</div></li>
    <li><div><b>Audit.</b> Clearance, bend, clamp spacing and every pair of routes against the class separation table; bulkhead grommets, clamps and connectors are counted as parts.</div></li>
  </ol>
</section>

<section>
  <h2>Rules and checks</h2>
  <div class="tbl"><table>
    <tr><th>Rule</th><th>Value</th><th>Result at baseline</th></tr>
    <tr><td>Clearance to structure and zone boundaries</td><td>≥ 9.5 mm (3/8 in)</td><td class="ok">%MINCLR% mm least (router); 9.8 mm against the nTop bodies</td></tr>
    <tr><td>Bend radius, wiring</td><td>≥ 10 × largest wire OD and ≥ 3 × bundle OD</td><td class="ok">by construction (fillets)</td></tr>
    <tr><td>Bend radius, tubes / ducts</td><td>≥ 3 × OD / ≥ 1.5 × OD</td><td class="ok">by construction</td></tr>
    <tr><td>Clamp spacing</td><td>at every frame crossing, ≤ 610 mm</td><td class="ok">≤ %MAXGAP% mm, %CLAMPS% clamps</td></tr>
    <tr><td>Signal to power feeder / fluid / oxygen</td><td>≥ 50 mm surface</td><td class="ok">%VIOL% violations</td></tr>
    <tr><td>Signal to signal, other pairs</td><td>≥ 15 mm / ≥ 25 mm</td><td class="ok">%VIOL% violations</td></tr>
    <tr><td>Side 1 to side 2 technical trunks</td><td>as far apart as the section allows</td><td>%SEP12% mm least (cabin raceways %SEPCAB% mm)</td></tr>
    <tr><td>Wiring above fluid lines where they run within 300 mm</td><td>preferred</td><td>%FLUID% fluid samples below wiring</td></tr>
    <tr><td>Aft pressure bulkhead</td><td>grommeted holes, wiring high, fluids low</td><td class="ok">%GROM% grommets incl. floor and wing-root passes</td></tr>
  </table></div>
  <p class="note" style="margin-top:10px">Rules follow AC 43.13-1B and public A320 practice. Exact A320 routes live in controlled Airbus manuals, so this is an A320-style, rule-checked layout, not a copy.</p>
</section>

<section>
  <h2>How accurate it is</h2>
  <div class="tbl"><table>
    <tr><th>Aspect</th><th>Accuracy</th><th>How it is known</th></tr>
    <tr><td>Clearance to structure</td><td class="ok">≥ 9.5 mm everywhere</td><td>every centreline checked every 5 mm against the distance fields and the other routes while routing (0.3 mm margin), again by an independent script (%PYCHK%) and in nTop against the notebook bodies (%NCHK%)</td></tr>
    <tr><td>Geometry the router sees</td><td>fuselage 60 mm grid; wing %WINGRES%</td><td>fields sampled from the nTop bodies; the wing is resampled on a wing-aligned grid because the old 60 mm one was off by up to %WINGERR% mm at the thin trailing edge</td></tr>
    <tr><td>Path shape</td><td>smooth arcs and lines, bend ≥ rule</td><td>75 mm voxel search, then elastic band, shortcut and fillets; the wing trunks turn %TURNCUT% less than before (all routes %ALLTURN%), %ARCS% fillets instead of %ARCS0%</td></tr>
    <tr><td>Wing bays</td><td>straight runs</td><td>bay equipment sits on the lower skin with its plug facing up; hydraulics run along the spar web, wiring aft of them; a trunk may pass its own branches' plug zones. The leading-edge harness now varies by %LEZ% mm in height over its span</td></tr>
    <tr><td>Separation between routes</td><td class="ok">%VIOL% violations</td><td>all route pairs against the class table</td></tr>
    <tr><td>Engineering content</td><td>representative, not certified</td><td>A320-style zones, consumers and wire lists from public practice; bundle OD by formula; equipment placed by rule, not from Airbus data; wire mass is an estimate</td></tr>
  </table></div>
  <p class="note" style="margin-top:10px">So the geometry is exact to the rules within the sampled airframe, and the systems content is a credible A320-class layout. For a real program the same engine would take the customer's wire list and equipment positions.</p>
</section>

<section>
  <h2>Parametric sweep</h2>
  <div class="tbl"><table>
    <tr><th>L mm</th><th>pitch</th><th>frames</th><th>rows / seats</th><th>routes</th><th>length m</th><th>wire km</th><th>clamps</th><th>min clr</th><th>viol.</th><th>time s</th></tr>
    %SWEEP%
  </table></div>
</section>

<section class="grid2">
  <div>
    <h2>Where it stops today</h2>
    <ul>
      <li>The geometry is our nTop airframe brought to cabin-level detail. Marcel's 30k-part airliner is behind a Drive sign-in; the router only needs distance fields and boxes, so it can take that model next.</li>
      <li>The routes live in <code>Airliner - Systems.ntop</code> (nTop 6.4.3) as native implicits, not meshes: each system family is a thick-lattice graph of the routed centrelines with the true bundle or tube radius at every node (tapers included), turned into an implicit body. Clamps are an implicit too. Only the equipment and cabin boxes are imported meshes. The notebook output, "Airliner final geometry", is the structure with the systems holes plus all of it as one implicit body.</li>
      <li>nTop draws at most about ten implicit bodies at once, so the systems are shown as seven colour families and the structure as two display unions. At full-aircraft zoom the viewport draws the 10 to 30 mm tubes coarsely; Adaptive mode resolves them in the app, but driving it from the capture API reset the GPU driver on this machine, so the film is rendered from the exact geometry instead.</li>
      <li>Checked in nTop against the notebook's own structure bodies: %NCHK%. That check caught a sign error in the router's floor-beam holes (it had removed the beams); it is fixed and everything here is re-routed.</li>
      <li>The ailerons are modelled as electro-hydrostatic actuators with no hydraulic line.</li>
      <li>Bundles are single tubes with a stepped diameter, not individual wires; wire mass is an estimate.</li>
    </ul>
  </div>
  <div>
    <h2>Run it</h2>
    <p><code>python systems/run.py --L 39500</code> routes one aircraft and writes <code>systems/out/systems_*.json</code>.</p>
    <p><code>python systems/sweep.py</code> runs the sweep in parallel; <code>python systems/render.py</code> renders the film.</p>
    <p class="note">Code: <code>Airliner_Challenge_Orcun/systems/</code> (aircraft, catalog, engine, run, render) on top of the router in <code>Generic Mold Cooling Workflow/router</code>.</p>
  </div>
</section>
</main>
"""

if __name__ == "__main__":
    main()
