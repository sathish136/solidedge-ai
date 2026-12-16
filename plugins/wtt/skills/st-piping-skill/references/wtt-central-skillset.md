# WTT piping central skill set (Solid Edge 2026 XpresRoute) - as of 20-11-2026

One place for everything built and tested 17-20 Nov 2026. The rules themselves are in
[wtt-mandatory-rules.md](wtt-mandatory-rules.md) (read first); the designer procedure in
[wtt-xpresroute-procedure.md](wtt-xpresroute-procedure.md). This file maps **task -> command -> module -> proving test**.

Code root: `C:\Users\<user>\Documents\api` (wtt1367 on the first PC; `Administrator` on DESKTOP-B6PFB92, 04-12-2026 - find it, never assume) (run modules with `python -m`, from that folder, plain `python`, not `-I`).
Library: `Z:\WTT-SE NEW LIBRARY` = `\\10.15.5.57\Design share\WTT-SE NEW LIBRARY` (read via `lib_cache`).
Tests: `C:\Users\wtt1367\Documents\api\test_assemblies\TEST-*` (one folder per test, never overwritten).

## 1. Setup on a new PC

1. Python 3.10 + `pip install pywin32`; Solid Edge 2026 (v226) with ISO Metric templates.
2. Copy `api\` to `C:\Users\<user>\Documents\api` (paths in `sketch_route.ASM_TEMPLATE`, `quick_route.LIB` - adjust if
   the user / drive differs).
3. Build the adjustable XpresRoute pipe copies once: `python tools\make_xpresroute_library.py`
   (-> `api\WTT_XPRESROUTE_LIBRARY\SS316L\SCH-10`, 19 pipes, 38 elbows, 45 reducers).
4. Designer tools (no admin): run `tools\WTT Piping Tools Setup.exe` (QAT buttons + PathFinder "WTT Pipe Bar").
5. Daily skill backup (optional): `powershell -ExecutionPolicy Bypass -File tools\backup_skill.ps1 -Force`.
6. Copy the skill folder to `C:\Users\<user>\.claude\skills\st-piping-skill` and the memory notes to the
   project memory folder.

## 2. Task -> command

| Task | Command | Module(s) | Proven by |
|---|---|---|---|
| **Fast test route** (route + valves + flow meters + flanges + check + open, ~17 s) | `python -m pipeapi.quick_route spec.json [--no-open]` | `quick_route` | TEST-QUICK, TEST-3ITEMS-D |
| Route on a sketch (points), editable dims | `python -m pipeapi.sketch_route build spec.json [--ui-dims]` | `sketch_route`, `ui_dimension` | DN50-LR, DN80-LR |
| Apply typed dims / re-cut pipes | `python -m pipeapi.sketch_route update|watch|check <asm>` | `sketch_route` | DN80-LR |
| Driving dims by screen method (hands off mouse) | `python -m pipeapi.ui_dimension <asm> [--sketch NAME]` | `ui_dimension` | TEST-PUMPDRIVE-* |
| Equipment-to-equipment lines (pumps / vessels) | `python -m pipeapi.pump_route build spec.json` | `pump_route`, `router`, `equipment_ports` | TEST-PUMPREF-*, TEST-VESSELS, TEST-SIMPLE |
| Check / update / watch after moves | `python -m pipeapi.pump_route check|update [--rebuild]|watch <asm>` | `pump_route` | TEST-PUMPREF-WATCH |
| Expansion (reducer) in a line, follow mode | route `"reducer": {...}` in the spec; `--reducer-mode follow` | `pump_route.add_reducer`, `link_fitting_to_dimensions` | TEST-PUMPREF-EXPAND |
| Size change after build (MOC + SCH + DN) | `python -m pipeapi.pump_route replace <pipe> <dn> <asm>` / `refit <asm>`, or Pipe Bar "Replace size" | `pump_route.refit/resize`, `wtt_library` | TEST-PUMPREF-EXPAND |
| Each line its own sub-assembly, linked to vessels | `python -m pipeapi.line_assembly build spec.json`; `link <top>` | `line_assembly` | TEST-VESSEL-LINES |
| Sync lines after equipment moved | `python -m pipeapi.line_assembly sync <top.asm>` then `check` | `line_assembly` | TEST-VESSEL-SYNC |
| Flange set at a nozzle (stub + LJ + gasket + bolts) | `flange_set.connect(asm, line, end, counter, ...)` | `flange_set` | TEST-FLANGE-PAIR |
| Valve / instrument inline (not breaking the line) | `inline_valve.mount(...)` + `follow_sketch(...)` | `inline_valve` | TEST-FM-BFV, TEST-QUICK |
| Flanges + fasteners for inline items | `inline_flanges.connect(asm, item, faces, dn, std, ...)` | `inline_flanges` | TEST-FM-BFV, TEST-ROUTE-6DIR |
| 3-way valve (3 flanged ends) + branch line with elbows | item `{"type": "3wbv", "leg": n, "branch_line": {...}}` | `quick_route._branch_line` | TEST-3ITEMS-D |
| Grooved vessel end (Victaulic SS304 + 100 mm spool) | `groove_set.mark(top)` -> `line_assembly.sync(top, force=lines)` | `groove_set` | TEST-VESSEL-GROOVE, TEST-GROOVE-NOUI |
| Recognise nozzles by diameter | `python -m pipeapi.equipment_ports <part.par>` | `equipment_ports` | TEST-VESSELS |
| Record SE command IDs from the GUI | `python tools\record_commands.py [--shots]` | tools | (dev tool) |
| Database-driven API (AI intent -> DB -> CAD, HTTP) | `python -m pipeapi <workdir> import|plan|build|sync|serve` | `intent, db, router, layout, service, server` | `tests\test_core.py` (20 OK), `test_se_integration` |

### quick_route spec (all keys)

```json
{
  "assembly": "C:\\Users\\wtt1367\\Documents\\api\\test_assemblies\\TEST-NAME\\NAME.asm",
  "line": "L-910", "dn": 100, "moc": "SS316L", "sch": "SCH-10",
  "points_mm": [[0,0,0], [2500,0,0], [2500,1500,0], [2500,1500,1000], [0,1500,1000]],
  "items": [{"type": "flowmeter", "leg": 1, "at_mm": 800},
            {"type": "pbfv", "leg": 2},
            {"type": "3wbv", "leg": 4,
             "branch_line": {"line": "L-910-B", "first_mm": 400,
                             "then_mm": [[0,0,800], [-800,0,0], [0,600,0]]}}]
}
```
- Item types: `pbfv` (wafer, ASME CL150, no gasket, long bolts), `flowmeter` (EMFM PTFE-L, EN PN10 + EN EPDM gasket),
  `3wbv` (3-way pneumatic BV, flanged ASME SS316, run axis x, actuator +y, branch +z; faces fixed for DN100 only).
- Start = assembly origin (linked), end open. Build never overwrites: new `assembly` name each run.
- `branch_line.then_mm` are world offsets; every leg must turn 90 deg to the previous one (the check does not yet
  catch a reversed leg - see TEST-3ITEMS-C). Branch start is not linked to the stub end yet.
- Minimum leg with an inline item: item length with flanges + elbow take-offs + pipe (DN100: ~550 mm).

## 3. Verified Solid Edge 2026 facts (do not re-discover)

- API 3D-sketch dimensions never drive (seNonDrivablePMI); GUI Smart Dimension ones do -> `ui_dimension`.
  `Line3D.Length` moves a route. Dimension plane must contain the leg (`_plane_through`).
- `Pipes.Add(od, n, lines, False, 0, pipe_adj, elbow_local, "", "", "")`; elbow must be a local copy; pipe an
  `_ADJ` copy with adjustable LL; LL linked to an assembly variable `"<dim> - <takeoff>"` -> cut lengths follow natively.
- Connect order `AddConnect(next, 1, this, 2)`; start to origin `AddConnect(line, 1, cs.Axis(1).StartVertex, 6)`.
- Equipment link: `sketch.IncludeEdge(asm.CreateReference(occ, edge))` in the SAME assembly; a sub-assembly sketch
  only gets static copies via API -> inter-part link by the screen Connect pick (`link_ends`), `sync` keeps it.
- Relationship offsets are variables: `Variables.GetName(rel)` / `Variables.Edit(name, formula)` -> follow mode.
- `AddRigidSet` works (flange / fastener sets with their item). Ground relation type 1959028688.
- NEVER mate to an XpresRoute pipe segment (it turns sideways on update). `AddPoint` to a 3D sketch is refused.
- GUI Piping Route edit cannot seat WTT elbows -> Replace size / Refit. Standard Parts route = not replaceable.
- Ribbon API cannot add macros -> Customize dialog by window handles. Services can't show UI -> HKCU Run.
- Task Scheduler is denied on the domain PC. Busy SE (RPC_E_CALL_REJECTED) -> `_busy_retry` / `Patient`.
- Command IDs: Edit Definition 40231, Smart Dimension 3D 10091, Close 3D Sketch 10231, Connect 11226, 3D Line 11206,
  Edit in place 57872, Close and Return 40013, XpresRoute env 10438, XpresRoute options 25042, Customize 40010,
  ISO 32810, Front 32811, Right 32812, Top 32813, Fit 33022, Select 45000.

## 4. Library facts

- Metals SS316L / SS316 / SS304: `SCH-05|10|40\PIPE`, `ELBOW\LONG RADIUS`, `REDUCER`, `STUBEND`; SCH-40 has no reducers.
- Flanges `SS316|SS304\FLANGE\ASME FLANGE\ASME CLASS 150|150(WTT)|300|300(WTT)\Flange-DNxx-...-LJ.par`, `EN FLANGE\EN-PNxx`.
- Gaskets `GASKET\EPDM\ASME|EN`, `GASKET\METALIC GASKET\ASME\CLS-150` (no metallic for EN PN10).
- Fasteners `FASTENER\SS316\HEX. BOLTS\M16\M16xL_HEX.BOLT_SS316.par`, `HEX. NUT`, `PLAIN WASHER`.
- Valves: `VALVES\PBFV\SS316\PN 10\PBFV_DNxx_CI_SS316_ASME_PN10.par`;
  `VALVES\PBV\3-WAY\ASME\FLANGED END\SS316\3WAY-PNEUMATIC_BV-DNxx-ASME-SS316-FE.par` (also SS304, CLASS150/300, WELDED END);
  hand BFV `VALVES\BFV\ASME\*` are EMPTY (35 mm body) - use PBFV.
- Flow meter `INSTRUMENTS\FLOW METERS\FLOW METERS -EN STD\EMFM PTFE-L\EMFM-DNxx-EN-PN10(PTFE-L).par` (axis x, head z).
- Victaulic `SS304\VICTAULIC COUPLING\ASME|EN\...-PN63.par`; grooved pipe `SS304\SCH-40\GROOVE PIPE\SS304\DN-xx\`.
- No EN stub end in the library -> ASME SCH-10 stub end with EN loose flange.

## 5. Test catalog (what each assembly proves)

| Test | Proves | Known failure / limit |
|---|---|---|
| DN50-LR, DN80-LR | native pipe + LR elbows on a dimensioned sketch; dim edit re-cuts | API dims non-driving |
| TEST-PUMPDRIVE-PAIR/ROTATED/PLINTH | pump lines with screen-method driving dims | mouse tests not rerun since |
| TEST-PUMPREF-PAIR/ROTATED/PLINTH/CROSS/CHAIN/WATCH | backend pump routing, base + related pumps, moves follow (7/7) | - |
| TEST-PUMPREF-EXPAND | reducer follow mode X/Y/Z, refit/replace, PBFV DN125 mount | rebuild -> valve loses hold; DN125 vs DN100 nozzle |
| TEST-VESSELS | vessel nozzles by diameter, main-assembly lines follow | axial move needs update |
| TEST-VESSEL-LINES | sub-assembly lines linked to vessels (8 ends) | API includes are static |
| TEST-VESSEL-SYNC | sync + re-link of a rebuilt line, no coordinates | - |
| TEST-VESSEL-GROOVE | Victaulic + spool inside line assemblies | spool mated to segment broke pipe |
| TEST-GROOVE-NOUI | spool fixed + re-placed by sync, no pipe breaks | no-UI rebuild not re-linked |
| TEST-STDPARTS / TEST-ZLIB-DIRECT | Standard Parts not replaceable / direct Z: pipes stay 250 mm | negative tests |
| TEST-FLANGE-PAIR | flange set at a pump nozzle | - |
| TEST-SIMPLE | no-UI pump line follows moves on plain update | driven dims only |
| TEST-FM-BFV | PBFV + EMFM inline + flanges, slide test | - |
| TEST-ROUTE-6DIR | 6-direction route from origin, open end, items + flanges | driven dims only |
| TEST-QUICK | one-command build 17 s, items follow leg edits | leg >= ~550 mm with item |
| TEST-3ITEMS / -B | 3-way valve inline / all 3 ends flanged | -B log prints flange count x2 |
| TEST-3ITEMS-C | (bad) branch doubled back, check said OK | reversed-leg check missing |
| TEST-3ITEMS-D | branch with 3 elbows from the 3-way side port | branch start not linked |
| CAD FILES | user's source models (PROTEC vessels etc.) - keep | - |

## 6. Open items (20-11-2026)

1. Fasteners as assembly patterns (now ~32 occurrences per face). 2. Branch start linked to the stub end.
3. Reversed-leg check. 4. Grooved end without pipe -> coupling in main assembly. 5. P-602 DN100 vs DN125 line.
6. Auto re-mount of valves after a line rebuild. 7. Opposite-flange recognition (ASME/EN class).
8. Rerun mouse tests. 9. Plastics untested. 10. Hand BFV library parts empty. 11. 3-way valve faces for sizes other
than DN100. 12. README "Limits" section is outdated (flanges / valves now exist).

## 7. Session log 04-12-2026 (DESKTOP-B6PFB92, user Administrator, SE 226.00.06.03)

Test: `api\test_assemblies\TEST-SIMPLE3D\SIMPLE3D.asm` - DN50 SS316L SCH-10 LR, origin -> X1000 -> Y800 -> Z600,
open end. 3 pipes (cut 924/648/524) + 2 elbows, 1 Pipe node, sketch 6 relations, 0 grounded. Built in 4 s.

Facts found:
- Z: is NOT mapped on this PC; `\\10.15.5.57\Design share\WTT-SE NEW LIBRARY` (UNC) works, quick_route.LIB uses UNC.
  No `lib_cache` folder yet (first run reads the share).
- quick_route `DispatchEx` (hidden 2nd SE) failed: com_error -2146959355 "Server execution failed" while the user's
  SE 2026 was open and 2 window-less stale Edge.exe (from 09:39) were alive. Workaround that worked:
  `TEST-SIMPLE3D\run_in_open_se.py` - patches `q.wc.DispatchEx` to a proxy of `GetActiveObject` that ignores
  `Visible` and makes `Quit` a no-op, then `q.build(spec, open_after=True)`. Builds in the user's visible ST 2026.
  Kill stale window-less Edge.exe before a hidden build (ask the user first).
- Solid Edge MCP `run_python` waits max ~140 s; on timeout the MCP server restarts and KILLS child processes.
  Launch long scripts with `subprocess.Popen(..., stdout=<log file>, creationflags=0x8|0x200)` (detached, new
  group) and poll the log. ui_dimension ran fine with `creationflags=0x200` (needs the interactive desktop).
- `ui_dimension` on a quick_route line: removed the 3 non-driving dims, placed 3 driving (StatusOfDimension 3),
  1000/800/600. Leg edit 1000 -> 1200 moved the sketch line, but the PIPE BODY stayed 924 (GetRangeBox): the LL
  links pointed to the removed API dims. => after ui_dimension ALWAYS re-link LL to the new dims
  (`set_cut_lengths` / `sketch_route update`) and repeat the edit test. Fix not yet applied (awaiting user).
- Drive test recipe: `sk.Dimensions.Item(i).Value = m; doc.UpdateAll()`; read `sk.Lines3D.Item(i).Length` and
  pipe `Occurrence.GetRangeBox()`; revert the value afterwards.

Open items added: 13. quick_route must reuse the open SE (or kill stale instances) instead of failing on DispatchEx.
14. ui_dimension must re-link pipe LL to the new driving dims automatically. 15. Paths hard-coded to wtt1367 in
docs/setup (code itself uses the UNC share + template path).

## 8. Session log 04-12-2026 (b) - trial DN150 -> reducer -> DN100 + PBFV (DESKTOP-B6PFB92)

Test: `api\test_assemblies\TEST-DN150-DN100-PBFV\TRIAL-DN150-DN100-PBFV.asm` (script `build_trial.py <asm>`, log `run.log`).
SS316L SCH-10 line `L-TRIAL`: origin -> X1500 -> Y900 (DN150, cut 1271/671, 1 LR elbow, take-off 229) | reducer
`REDUCER_ASME_SS316L_SCH10_DN150XDN100` (length 140, axis local X) | DN100 Y1400 -> Z1000 open end (cut 1248/848,
take-off 152); PBFV DN100 on leg 4 at 700 mm, related to the REDUCER (Y offset -840 = slide), 2 stub ends + 2 ASME
CL150 LJ flanges + 8 x M16x130 bolt sets, no gasket. 44 occurrences, 2 pipes, 0 grounded, analyse OK. 33 s, built
in the user's visible ST 2026 (GetActiveObject, no DispatchEx).
Follow test OK: DN150 leg 1 1500 -> 1700 moved reducer + valve +200 X, DN150 cut 1271 -> 1471, DN100 unchanged; reverted.

Facts found:
- quick_route has NO reducer option; pump_route reducer needs equipment nozzles (add_reducer -> plan_nodes / base).
- `draw_route(split=..., include_refs=None)` raises NameError (cg1 only set inside the include_refs block) -> for an
  origin-start / open-end reducer line the trial script draws the split sketch itself (same steps as draw_route).
- No equipment: reducer related to the base planes by `inline_valve.relate(asm, occ, None)`, then
  `link_fitting_to_dimensions(asm, line, gap, occ)` works with the HIDDEN driven dims (follow mode without screen work).
- Valve held to the reducer (`mount(..., ref_name=<reducer occ>)`) follows reducer moves with no formula; do NOT add
  `follow_sketch` then (its formulas assume base-plane offsets).
- Library on the share: DN150 SCH-10 SS316L reducers to DN125/100/80/65; PBFV SS316 PN10 DN25..DN300.

Open items added: 16. Add `"reducer": {"to_dn": 100, "leg": n}` to quick_route (port build_trial.py).
17. Fix draw_route split + include_refs=None. 18. Trial has driven dims only: run `ui_dimension` for driving dims,
then re-link LL (open item 14).

## 9. Session log 04-12-2026 (c) - SR elbows + fully constrained trial line
Test: `TEST-DN150-DN100-PBFV\TRIAL-SR-DN150-DN100-PBFV.asm` (`build_trial.py <asm>`, env TRIAL_ELBOW=SR|LR default SR,
TRIAL_DRIVING=1 default; log `run_sr.log`). 54 s incl. screen dims.
- SR take-offs (SS316L SCH-10): DN150 152 mm, DN100 102 mm (LR: 229 / 152). SR files
  `ELBOW\SHORT RADIUS\ELBOW_ASME_SS316L_SR_SCH-10_DNxx.par`. analyse() checks SR elbows the same as LR.
- Fully constrained open-end line = start Connect to origin + every leg Parallel to a base axis + a DRIVING dim on
  EVERY leg incl. the reducer gap (no free leg when the end is open). 10 sketch relations, 5 driving dims.
- Order that works: sketch + hidden dims -> Pipes.Add -> ui_dimension (all legs; the 140 mm gap leg needed the
  per-leg zoom, OK) -> set_cut_lengths (LL re-linked: closes open item 14 for this flow) -> reducer + 
  link_fitting_to_dimensions (formulas now on the DRIVING dims) -> valve + flanges. Dims before parts = no clicks
  blocked by flanges / bolts.
- Drive test (dm.Value): leg1 1500->1700 -> DN150 body 1348->1548, reducer + valve +200 X; leg4 1400->1600 -> DN100
  body 1298->1498, reducer/valve unchanged; reverted, all OK.
- User 04-12: "fully constrain only" for now; equipment links in another sub-assembly (line_assembly.link_ends,
  inter-part Connect) wanted later - no skid assembly on DESKTOP-B6PFB92 yet (only WTT-0675 PLANT-ANIMATION).
Open item 19: fold SR / driving-dims / reducer options into quick_route.

## 10. Session log 04-12-2026 (d) - valve sub-assembly, proper mates, bolt-set pattern, sketch colour
Test: `TEST-DN150-DN100-PBFV\TRIAL-SR-VA-DN150-DN100-PBFV.asm` (`build_trial2.py <asm>`, log `run_va.log`) +
`VA-PBFV_DN100_CI_SS316_ASME_PN10.asm` + `BOLTSET-M16x125-G100.7-SS316.asm` (same folder). Module
`pipeapi\valve_assembly.py` (build_boltset, build_valve, mount_in_line, mate, clock, nested, faces/plane/round_face).
- Audit of the old trial: flanges / stub ends / bolts / nuts / washers had ONLY a rigid set with the valve (no mates);
  valve = 3 planar offsets to the reducer planes. User: "not a proper mate assembly".
- New structure (all relationships verified Status 1 + pose kept):
  VA sub-assembly: valve GROUND (base) | stub end side A only: axial (stub OD - valve bore) + planar (lap - valve
  face A) | flange A: axial + planar (front - stub lap back) + clocking planar (ref plane through axis) | flange B:
  axial + planar (front - valve face B, offset 0, NO stub end) + clocking | bolt set x1: axial (shank - hole 1) +
  planar (washer - flange B back) | assembly pattern on a LAYOUT sketch circular pattern: 8/8 holes.
  BOLTSET sub-assembly: bolt GROUND + washer / washer / nut each axial (shank) + planar; grip = planar offset.
  Line: VA axial (valve bore, nested) - reducer CONE + planar slide (VA Top plane - reducer small-end face, offset
  -700 = position) + planar clocking (VA plane - reducer plane: handle up).
- Tests: leg1 1500->1700: reducer + VA +200 X, DN150 body 1348->1548; slide 700->500 moved VA -200 Y; reverted OK.
Verified API facts:
- Face.Geometry.Type: plane -1909484335, cylinder -114972029, cone -114972031, torus -114972025. Face.GetRange via
  InvokeTypes (2 x VT_ARRAY|VT_R8|BYREF). Relations3d types: planar -2058948880, axial 1472929712, rigid set
  1917428400, ground 1959028688.
- Nested reference (face of a part inside a sub-assembly occurrence): `inner = subOcc.OccurrenceDocument.
  CreateReference(partOccInSub, face)`, then `asm.CreateReference(subOcc, inner)`. CreateReference(SubOccurrence)
  = type mismatch; CreateReference2 = E_NOTIMPL.
- Assembly pattern: `lay = asm.Layouts.Add(AsmRefPlane, 1)[0]; p = lay.Profile; c = p.Circles2d.AddByCenterRadius;
  pat = p.CircularPatterns2d.AddByCircleEx([c], 1, cx, cy, sx, sy, 1, 0, n, 2*pi); asm.AssemblyPatterns.Create(name,
  [master], pat, c)`. With ProfileSets.Add().Profiles.Add the copies are LOST on save/reopen (profile not ended).
  Pattern copies have no relations of their own (driven by the pattern). WTT flanges are copied parts: no hole
  pattern feature -> pattern-by-part-pattern impossible, sketch pattern used.
- PBFV DN100: flat wafer faces z +-26.5 (seat circles +-27.5 are the curved liner lip), bore cyl 96; flange LJ DN100
  axis local Y, faces +-11.1, 8 x 19 holes PCD 190.5; bolt head underside z 0, shank -z; nut axis x.
- fs.geometry(app, path) opens + CLOSES the part: never call it on a part whose live OccurrenceDocument you hold
  (-> "object disconnected"). Read geometry first, then OccurrenceDocument.
- Planar contact of revolved parts was accepted as "align" (not "mate") with the pose kept: Solid Edge face-normal
  sense differs from the outward assumption; the pose check decides.
- Sketch colour (user: "not black"): edit mode shows every line BLUE with RED driving dims. Tested in
  TEST-SKETCH-BLACK: API Connect to CS vertex, Parallel to CS axis, both ends on fixed CS vertices, AddLock, OnPlane
  to base planes, Collinear to the X axis -> ALWAYS blue. No API relationship produced black; Sketch3D has no DOF /
  status property (Status / GetStatusEx = feature OK only). Open: find which GUI relationship turns a 3D-sketch line
  black (ask the user for a black reference sketch).
Open items added: 20. black (fully constrained) colour of route sketches. 21. CS triads of sub-assemblies shown in
the line view. 22. flowmeter (flanged item) sub-assembly with mates (only wafer PBFV done). 23. old quick_route /
inline_flanges still build rigid sets - switch them to valve_assembly.

## 11. Session log 04-12-2026 (e) - valve must follow the leg
- User edited leg 4 (DN100) 1400 -> 300: valve VA stayed at slide -700 -> 400 mm beyond the elbow, off the pipe
  ("if the pipes move the assembly can't"). Fix: slide offset = formula `-0.5 * V635` (fraction x the leg's driving
  dim; relation offset variable via Variables.GetName / Edit). Tested leg4 300 / 800 / 1400 -> VA at 1190 / 1440 /
  1740 (centre of the leg), DN100 body 198 / 698 / 1298; leg1 1800 -> reducer + VA +300 X. Now in
  valve_assembly.mount_in_line (fraction = at_mm / leg length).
- Editing a relation variable while the user is in the 3D sketch: close the sketch first (StartCommand 10231 keeps
  the user's edit), then Variables.Edit.
- Sketch colour still blue; no API status-colour switch (Application / AssemblyDocument / Sketch3DFeature have none;
  only 2D Layout.ShowSketchColors). Waiting for a user-made black reference line.

## 12. Session log 04-12-2026 (f) - editable mates, sketch colour facts
- User edited the VA slide mate (-125 -> -625) in the assembly: valve did not move (offset driven by the follow
  formula). User: "not apply formula, edit by value". VA slide V760 set to plain -625 mm; mate edit -625 -> -725 moved
  the valve +100 along the leg, back OK. Module default follow_leg=False.
- Sketch colour: `app.GetGlobalParameter(221)` seApplicationGlobalSetSketchColor = -1 (ON),
  188 IndicateUnderConstraintProfilesPF = False, 298 GraphicsColorConstraints = 16752704. Siemens KB PL8637895:
  3D sketch colour in an assembly = Edge colour of the Construction default face style. Test V7 (line between two
  GROUNDED part circles, included edges, + Parallel X) still blue. Every API-made variant blue -> the GUI reference
  (a hand-made black 3D line) is still needed.

## 13. Session log 04-12-2026 (g) - crash, new copy, 3D-sketch colour test
- CRASH: probing Sketch3d command IDs 11200-11261 with StartCommand (status-bar scan) killed Solid Edge. NEVER
  scan unknown command IDs. After the crash: the reopened TRIAL-SR-VA was READ-ONLY (stale lock from the dead
  Edge.exe) and unsaved user edits in TRIAL-SR were lost. User: "create a new one if required".
- New copy: `TEST-DN150-DN100-PBFV-2\TRIAL-SR-VA2-DN150-DN100-PBFV.asm` (build_trial2.py, 80 s): 5 driving dims,
  SR elbows, VA + BOLTSET with mates, slide mate plain -700 (edit -900 moved VA +200, back OK), writable.
- Colour test G1 (TEST-SKETCH-BLACK\GUI-CONNECT.asm): line from origin + Parallel X (API) + GUI Smart Dimension +
  GUI Connect (11226, picks line end then origin) -> 0 DOF, still BLUE in edit mode. So blue is NOT proof of a free
  DOF here: assembly 3D-sketch elements are drawn in the Construction style colour (Siemens KB PL8637895); the
  black status colour is a 2D sketch feature. Ask the user for a 3D sketch that shows black before more work.

## 14. SOLVED 04-12-2026 12:16 - black (fully constrained) 3D sketch = Relationship Colours ON
- Cause of "blue sketch": the 3D-sketch RELATIONSHIP COLOURS display was OFF (found by the user). Not a missing
  relationship. With it ON: a leg with a driving dim shows BLACK, a leg without one BLUE (user demo Asm5, recorded).
- Toggle command recorded in the 3D sketch (Sketch3d env): 11827 (BEFORE/AFTER 12:15:26, record_commands.py). It is a
  TOGGLE: never fire it blindly in a build (it would switch the user's setting off again).
- TRIAL-SR-VA2 checked with colours ON: all 5 legs black (Connect to origin + Parallel to CS axis + 1 driving
  Smart Dimension per leg incl. the 140 gap) = the WTT route-sketch method IS fully constrained.
- Earlier "blue" tests (V1..V7, G1) are invalid as constraint evidence (colours were off). The KB note about the
  Construction style colour applies when relationship colours are off.
- Recorder: `python tools\record_commands.py <log> --minutes 30 --shots 3` (detached), works with the user's demo.

## 15. Session log 04-12-2026 (h) - MAIN piping assembly, line sub-assemblies linked to each other
Test: `test_assemblies\TEST-MAIN-PIPING\MAIN-PIPING.asm` + `ROUTES\L-101|L-102|L-103.asm` (script build_main.py,
~4 min incl. screen dims + links). DN150 SS316L SCH-10 SR, each line placed at identity (line coords = main coords).
- L-101 start Connect to its origin (= main origin); L-102 start = INTER-PART link to L-101's end; L-103 start = link
  to L-102's end. Link method = line_assembly.link_ends picks (edit in place 57872, Edit Definition 40231, Connect
  11226: line start 5-12 px inside, hover the upstream last pipe's END CIRCLE edge, click its centre; own pipes hidden;
  Close sketch 10231, Close and Return 40013). Taken on attempt 1 for both; linked_ends() = {"from"}.
- Every leg Parallel + driving Smart Dimension -> fully constrained.
- Follow test: L-101 leg1 1500->1800 (edit in the line doc, main UpdateAll x2): L-102 + L-103 moved +300 X; L-101 leg2
  1000->1200 moved L-102 start to Y1200; reverted OK.
- FAILURE seen: after linking + the edit test, L-101's LAST segment body showed 250 (library default, LL unlinked).
  Fix: `sr.set_cut_lengths(lineDoc.Pipes.Item(1), lineDoc)` again -> 848 and follows edits. => after linking lines
  ALWAYS re-run set_cut_lengths on the upstream line (its last segment end is the link target) + analyse() all lines.
- Saving a line document opened inside the main (OccurrenceDocument.Save) raised E_FAIL: save via the MAIN assembly.
Open item 24: link target = the upstream PIPE end circle (works); test after Replace size / Refit (segment re-made) -
  the link may need re-picking (sync relink).

## 16. Session log 04-12-2026 (i) - 3-way valve, centre-port line as separate sub-assembly
Test: `test_assemblies\TEST-3WAY\MAIN-3WAY.asm` + `ROUTES\L-201.asm` (run, DN100) + `ROUTES\L-202.asm` (branch) +
`ROUTES\VA-3WAY-PNEUMATIC_BV-DN100-ASME-SS316-FE.asm` + BOLTSET-M16x80-G52.2 / M16x75-G49.2 (scripts build_3way.py,
relink_3way.py). Build 108 s + relink.
- 3-way DN100 FE geometry: run axis local X, raised faces +-174 (dia 157.2), valve flange backs +-150.1, branch (centre)
  port +Z raised face 174, actuator +Y, valve flange holes 8 x 19.1 PCD 190.5 (same pattern as the LJ flange ->
  clocking planes line the holes up). Run bore 96.7, port bores 110.
- valve_assembly.build_flanged_valve(ports={"A": (0,-1), "B": (0,1), "C": (2,1)}, stub_ports=("A","C")): per port
  EPDM gasket (axial + planar on the raised face) / stub end (axial + lap on gasket) / LJ flange (axial + face + clock) /
  1 bolt set (axial to hole 1 + washer on flange back; grip = flange back -> valve flange back) + layout pattern
  (layout plane normal to the port: Right for x, Top for z) - all 8/8 per port, every mate Status 1 + pose kept.
  Stub end on A (one-sided rule) and on C because the branch LINE starts from it (rule 12 joint).
- mount_on_planes(L-201, VA, (1000,0,0), slide_axis=0): 2 planar through the run axis + 1 planar SLIDE plain -1000.
- L-202 start = inter-part link (in place Connect) to the branch stub end's PIPE-END circle centre (nested L-201 > VA).
- FAILURE 1st pick: the Connect snapped to a BOLT-SET circle centre (963.5, 88, 215.3) - bolts / washers / gaskets
  surround the target. FIX: hide every sub-occurrence of the upstream line except the target part (VA > its
  SubOccurrences, Visible=False), delete the wrong external connect (relation Type 0 whose ParentGeoms hold ONE Line3D),
  re-pick -> start exactly (1000, 0, 253) on attempt 1. ALWAYS verify the linked start against the expected point.
- Test: valve slide 1000 -> 1400 -> 600 -> 1000: L-202 start followed exactly (1400/600/1000, 0, 253), L-202 bodies
  498 / 698 unchanged, all OK. Saved via the main.
- Busy SE right after a previous build: fs.geometry got RPC_E_CALL_REJECTED -> valve_assembly._geo (retry) now used.
Open item 25: run line L-201 still passes through the valve (not broken, rule 8); ports A/B have no pipe stub joint to
a run pipe yet. 26: put the pick-target hiding + point check into a reusable link function (line_assembly).

## 17. Session log 04-12-2026 (j) - skill renamed + scripts bundled
- User renamed the skill: `solid-edge-xpresroute` -> `st-piping-skill` (frontmatter name, title, setup path,
  agents/openai.yaml). Old plugin skill wtt-ro:solid-edge-xpresroute still exists - prefer st-piping-skill.
- `scripts/` now carries today's code: valve_assembly.py (pipeapi module: build_boltset, build_valve,
  build_flanged_valve, mount_in_line, mount_on_planes, mate / clock / nested / faces helpers), build_trial.py,
  build_trial2.py, build_main.py, build_3way.py, relink_3way.py. Install: copy valve_assembly.py to
  `Documents\api\pipeapi\`; the build_*.py take the target folder / .asm as argument.
- SKILL.md has a "Current WTT build method" summary of rules 15-23.
