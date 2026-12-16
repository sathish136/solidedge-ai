# WTT procedure - 3D pipe routing with XpresRoute (user, 18-11-2026)

Authoritative designer sequence. Automation must follow it in this order.

## 1. 3D sketch in the assembly
1. Assembly environment.
2. Fix the starting point of the route.
3. Create a 3D sketch connecting the route points.
4. End conditions: fixed end point, or open end point.
5. Fully constrain the sketch.
6. Driving dimensions control pipe lengths and routing positions.
7. Sketch stays editable; dimensions and 3D relationships kept.

## 2. Piping Options (Tools > XpresRoute > Piping Route > Piping Options)
1. Browse for Pipes -> `Z:\WTT-SE NEW LIBRARY` (Z: = \\10.15.5.57\Design share), required pipe library.
2. Browse for Fittings -> `Z:\WTT-SE NEW LIBRARY`, required fitting library.
3. Butt Weld Fitting.
4. OK.

## 3. Generate the pipe
Select the 3D sketch, apply the piping route; Solid Edge builds the pipe along the path with the fittings.

## User's reference model (studied 18-11-2026: Downloads\test routing\sample .asm, DN65 SS316L SCH-05 SR)
- Sketch: 6 lines, relations = Connect chain (line n+1 start -> line n end) + line 1 start Connected to the Base CS
  origin VERTEX (keypoint 6) + every line PARALLEL to a Base CS axis EDGE (cs.Axis(1/2/3) = X/Y/Z). No HV, no Lock.
- Dimensions: one driving length per line; each carries its own measuring plane (Z legs on an xz plane).
  API: set `Sketch3D.Dimensions.Plane = <ref plane containing the leg>` BEFORE `AddLength` - otherwise Top (xy) is
  used and a vertical leg reads 0.
- Pipe "Pipe_Route 1": PipeSegmentStandard / PipeFittingStandard = ANSI, DefaultEndTreatment 4.
- Elbows (library file, not copied): 2 x igAxialRelation3d each, to the two sketch lines at the corner.
- Pipes: igAxialRelation3d + igPlanarRelation3d (mate, offset 0, fixed) to their elbow; 22 relations in all.
- GUI pipes reference the LIBRARY pipe file directly, are NOT adjustable, yet bodies are cut (1650/698/...):
  the cut bodies live in the assembly model ("Pipe_Route 1 ... Design Body_n"). Pipes.Add through the API with the
  same files gives right GetPipeLengths but 250 mm bodies -> the adjustable *_ADJ.par copy stays the API route
  until the GUI mechanism is found.

## Automation mapping (verified live 18-11-2026, SE 2026)
| Step | API | Status |
|---|---|---|
| 1.2 start away from origin | `asm.CoordinateSystems.Add(x,y,z,0,0,0)` + `AddConnect(line1, 1, cs.Axis(1).StartVertex, 6)` | verified 18-11 (holds under every leg edit) |
| 1.2 / 1.4 locked point | `Points3D.Add(3,[x,y,z])` + `Sketch3DRelations.AddLock` + `AddConnect(pt,0,line,1|2)` | accepted but does NOT hold: start drifted when a -Y leg was lengthened |
| 1.3 connect | `Sketch3DRelations.AddConnect(l1,2,l2,1)` | verified |
| 1.5 axis | `Sketch3DRelations.AddParallel(line, cs.Axis(1/2/3))` (never AddHV - flattens 3D) | verified |
| 1.2 start at origin | `AddConnect(line1, 1, cs.Axis(1).StartVertex, 6)` | verified |
| 1.6 dims | `Dimensions.Plane = <ref plane THROUGH the leg>` (`AsmRefPlanes.AddParallelByDistance(Top, z)` for X/Y legs, `(Front, y)` for Z legs; check GetRootPoint for the side), then `AddLength` + Constraint | right value + sits on its line. Base Top/Front put it far from an off-plane leg (user 18-11) |
| 1.6 driving | none | API dims are NEVER driving (see below) |
| 2 browse | Pipes.Add takes the pipe + elbow file paths directly (registry PipeBrowseLocation / FittingBrowseLocation not needed) | verified |
| 3 pipe | `asm.Pipes.Add(OD, n, lines, False, 0, pipe, elbow, tee, cross, coupling)` then per-segment adjustable LL | verified: DN50 SS316L SCH-10 LR, 1000/800/600 legs -> 924/648/524, 2 elbows |

## Dimension edits (user 18-11-2026: "edit the line dimension, no update") - tested in a private SE 2026 instance
- GUI dims: `True3DSketchDimension` True, 2 keypoint parents, own hidden "Coincident n" plane. `dm.Value = x` on one
  moves the line AND the native pipe (GetPipeLengths follows). Do not use `Variables.Edit(name, "1900")` - unit-less
  text is read in the document's display unit (inch file -> 48260 mm).
- API dims never drive, whatever is tried: AddLength, AddDistanceBetweenObjects(EX), `AddDimension(DimInitData)` with
  `SetTrue3DSketchDimension(True)` + 2 keypoint parents (creates only for X/Y legs on Top, X on Front; every Z leg
  refused 0x80041130), `Dimensions.Constraint` before or after, save + reopen, an API dim inside the GUI sketch. The
  typed value is kept, the line stays. `Sketch3D.AddRoutePath` crashes Solid Edge - do not call it.
- What works: `Line3D.Length = dim.Value`. Nothing holds the OTHER legs (leg 1 +400 made leg 3 -400), so set every
  leg's target (typed dim -> its value, others -> current length) and re-apply all until stable, then
  `set_cut_lengths`. XpresRoute returns |leg - take-offs| for a too-short leg (100 mm, 2 x 64 -> "28"): check geometry.
- `Pipes.Add` needs a LOCAL copy of the elbow: with the share path it returns 0 relations and 250/0/0/250 lengths, no error.
- Elbow ports: `CoordinateSystems` INPUT_POINT_1/2 origins (GetOrientation via InvokeTypes, 6 x VT_R8|BYREF out).
- DRIVING dims by screen automation (user 18-11: "use Selenium auto process") - WORKS, `pipeapi\ui_dimension.py`:
  `StartCommand(10438)` = XpresRoute env; click a sketch line (`View.TransformModelToDC` + `ClientToScreen(DrawHwnd)`),
  click the pop-up toolbar's Edit Definition icon (found by image; it appears above OR below the cursor) -> env
  "Sketch3d"; click ribbon Smart Dimension (image; StartCommand 65092 / 10914 do nothing there); click leg, click text
  position, Enter. Result: true3d, 2 keypoints, "Coincident n" plane, drives. Gotchas: mouse_event needs ~70 ms
  between down and up; an Alt tap for SetForegroundWindow closes open menus; the floating Smart Dimension panel
  covers part of the model (a click on it changes an option); the preview already counts in `Dimensions.Count` -
  wait for the status to leave "Click to create"; process must be per-monitor DPI aware.
- BACKEND analysis (18-11): API 3D-sketch dims are `StatusOfDimension` 6 = seNonDrivablePMI (or 3 but unsolved).
  Not fixable by: Sketch3D.Active=True (doesn't stick), AddParallelByDistance(...,Local=True) (ignored), creating
  them inside the edit session or while Smart Dimension runs. GUI dims = 3 + hidden LOCAL "Coincident n" plane.
  Command IDs recorded with gen_py `DISEApplicationEvents` (OnBeforeCommandRun; hand-made sinks get
  CONNECT_E_CANNOTCONNECT): Edit Definition 40231 (needs `SelectSet.Add(sketch.Sketch3DFeature)`; selecting
  the Sketch3D does nothing) -> it runs 11247 (alone = NEW empty sketch!), Smart Dimension in 3D sketch 10091,
  Close 3D Sketch 10231. Picks posted/sent to the "Jupiter 3D View" window are ignored -> only the 2 picks per
  leg need real mouse input (ui_dimension.py, no icon images any more).
- Pipe bodies follow a dimension edit NATIVELY only if LL is linked (user 18-11: "pipe not update when edit the
  sketch" - route and elbows moved, body stayed 1072 instead of 2872): `asm.Variables.Add("R_001_P03_LEN",
  "V420 - 128")` (no " mm" text - refused) and pass that Variable OBJECT to SetAdjustables (dispid 102). A float
  = frozen length; a formula string or the variable NAME = not linked. Map segment -> leg via GetPipeLengths
  LineSegments keypoints. GetPipeLengths shows XpresRoute's computed length, NOT the body: measure the body with
  `Occurrence.GetRangeBox` (InvokeTypes, 2 x VT_ARRAY|VT_R8|VT_BYREF).
- Code: `Documents\api\pipeapi\sketch_route.py` (build / update / watch / check, tests\test_sketch_route.py);
  mech_piping_se `leg_dim_plane` + `sync_dims` patched the same day (backup `.bak_20261118_dims`).

Library files: SS `<MAT>\SCH-xx\PIPE\PIPE_ASME_<MAT>_SCHxx_DNnn.par` (runs +Y, `LL` = length),
elbows `<MAT>\SCH-xx\ELBOW\LONG RADIUS|SHORT RADIUS\ELBOW_ASME_...`; plastics `PVCU|C-PVC|PVDF\PIPE\...`. No PP-H pipes.
Pass the elbow as a file path string - passing an object silently gives no elbows (lengths then exceed the legs).
Code: wtt-ro-design `scripts/mech_piping_se.py` + `native_pipe.py` + `pipe_catalog.py`.
