# WTT piping - MANDATORY rules (user, 19-11-2026)

Developed and confirmed with the user on 19-11-2026. Every build, update, size change or fitting insert must
follow ALL of them. Code: `Documents\api\pipeapi\` (pump_route, line_assembly, ui_dimension, wtt_library,
flange_set, inline_valve) + `Documents\api\tools\`.

## 1. Sketch links to equipment (MAIN - never coordinates)
- Every line end is LINKED to the equipment / vessel nozzle edge (main assembly: included nozzle circle; line
  sub-assembly: inter-part link made by the Connect pick, line end keypoint first then nozzle edge centre).
- START is the defined point: the origin or a reference point (nozzle / reference geometry).
- END: connect to the nozzle if one is available; otherwise leave it OPEN. NEVER a dummy coordinate system
  (no START / END anchors - `draw_route(anchors=False)`).
- Equipment moves -> sketch follows natively.
- `sync`: lines updated in the main assembly; a rebuilt line is re-linked to the equipment by the screen method
  (`link_ends`). Done + tested 19-11-2026 (TEST-VESSEL-SYNC, PV-3 -300 Z, L-702 rebuilt + re-linked).
- `check` reports an end on coordinates as PROBLEM; use `equipment_linked(line_doc)` (an anchor connect is not a link).
- Check links with `line_assembly.linked_ends` (Sketch3DRelation.ParentGeoms), not by end positions.

## 2. Driving dimensions - screen (GUI) method
- API sketch dimensions never drive; driving dims only by `ui_dimension` (Edit Definition 40231 -> Smart Dimension
  10091 -> Close 10231, real mouse picks). Warn the user "hands off" before screen work.
- Sketch fully constrained; per axis the leg nearest the FAR end stays free (hidden driven dim) -> total length
  locked from the pump (start) end. Every other leg gets a driving dim. Pipe LL linked to the dims (set_cut_lengths).

## 3. Pipe parts stay under their Pipe node
- No assembly groups for lines (groups pull parts out of the Pipe node).

## 4. WTT library only
- Pipes, elbows, reducers, stub ends, flanges, gaskets, fasteners, valves ONLY from `Z:\WTT-SE NEW LIBRARY`
  (\\10.15.5.57\Design share). Never Standard Parts. Adjustable pipe copies (_ADJ / WTT_XPRESROUTE_LIBRARY).

## 5. Inline fittings by relationships (follow mode)
- Reducer: one sketch split by a gap line (= reducer length, dimensioned); reducer held by 3 planar relationships
  whose offsets are FORMULAS of the sketch dims before it (offset0 + (V_dim - dim0)) -> moves with sketch edits.
- Follow mode is the default (drag mode broke relationships - rejected).

## 6. Size change
- Replace / refit with MOC + schedule + DN selection (`refit(replace={pipe: (dn, moc, cls)})`, toolbar buttons).
- Reducer always follows the two sizes; no SCH-40 reducers -> nearest schedule of same MOC (SCH-10, then SCH-05).
- GUI Piping Route edit cannot seat WTT elbows -> use Replace size / Refit.

## 7. Flanged connections (compulsory where flanged)
- Stub end + LJ flange (match the opposite flange; else ASME CL150; EN where the item is EN) + gasket (EPDM; SCH-10
  RO high-pressure lines metallic) + bolt + nut + 2 plain washers, shortest bolt >= need. Rigid set with equipment.

## 8. Valves / instrument assemblies
- Insert the valve ASSEMBLY as it is (one occurrence, no rebuild from parts, no extra stub end added).
- Do NOT break the line; mount on the straight leg, axis along the leg, handle up, held by 3 planar relationships to
  the line's reducer (or equipment); the offset along the leg is the adjustable position (`inline_valve.mount`).

- Inline items ALWAYS get their flanged connection (user 20-11-2026 "missing flange and fasteners"),
  `pipeapi\inline_flanges.connect`: flange standard follows the item (EN item -> EN flange + EN EPDM gasket;
  ASME -> CL150 LJ). Flanged item (flow meter): gasket + stub end + flange per face, bolts through the item flange.
  Wafer valve (PBFV): stub end + LJ flange each side, no gasket, long bolts across the valve. Bolt size from the
  holes (18 / 19.1 -> M16), bolt + nut + 2 washers, rigid set with the item (slides with it).
- Library: the hand-operated BFV parts (VALVES\BFV\ASME\*) are EMPTY (35 mm stub body) - use PBFV until fixed.

## 8b. Grooved ends (user 19-11-2026, to build)
- Equipment / vessel end shown as GROOVED -> assemble a Victaulic coupling (WTT library) to connect it.
- Victaulic MOC ALWAYS SS304: `SS304\VICTAULIC COUPLING\ASME|EN\VICTAULIC COUPLING-DNxx-SS304-...-PN63.par`;
  grooved pipe `SS304\SCH-40\GROOVE PIPE\SS304\DN-xx\` (generic + fixed GP_..._<L>MM lengths).
- Long route between vessels -> grooved pipe in the piping + Victaulic couplings to complete the connection.
- Built 19-11-2026 (`pipeapi\groove_set.py`, tested TEST-VESSEL-GROOVE): "short groove spool + weld".
  Spool + coupling connected to a line go IN THAT LINE'S sub-assembly; the line is NOT broken:
  sketch starts linked to the vessel's grooved end, first/last line = SPOOL LEG (100 mm, driving dim, no pipe),
  one continuous welded pipe after it. Spool + coupling FIXED in the line assembly, PLACED BY SYNC after every move
  (user's choice 20-11-2026). Flow: `groove_set.mark(top)` -> `line_assembly.sync(top, force=lines)`.
- NEVER mate anything to an XpresRoute pipe segment (cut end or start face): the segment turns sideways on the next
  update (tested 20-11-2026, control without spools = OK). API cannot mate a part to a 3D-sketch point
  (AddPoint / AddPointWithInferredGeometry refused) and AsmRefPlanes.AddNormalToCurve* just copies the Top plane.
- A grooved end with NO pipe connected: coupling stays in the main assembly (not built yet).
- A non-pipe part given to Pipes.Add lands at the origin with no relations - do not use XpresRoute for the spool.

## 9. Tools for the designer
- QAT buttons + PathFinder pop-up bar (WTT Pipe Bar: Replace size / Refit), installed per user (HKCU Run, no admin).

## 9b. Speed (user 20-11-2026 "why take so much time")
- Test routes: ONE command `python -m pipeapi.quick_route spec.json` (route + items + flanges + check + open);
  example `tools\quick_route_example.json`. 17 s with a warm cache (was minutes).
- Library files come from `Documents\api\lib_cache` (share read once per file, never locked by another SE);
  part geometry cached in `lib_cache\_geometry_cache.json`. Run project modules with `python -m`, not `-I`.
- Few questions, one script per request, short reports.

## 10. Robustness
- Busy Solid Edge (RPC_E_CALL_REJECTED): `_busy_retry` / `Patient` proxy around COM calls.
- Router must not cross itself (self_gap); clash checks skip RED- / FL- inline items.
- Never discard / overwrite the user's unsaved SE work without asking; do not modify shared Z: library files.

## 11. Way of working
- One correction at a time; after each: file location + assembly name, wait for the user's check.
- Short point-wise explanations.

## 12. Confirmed line method (user 20-11-2026, WTT-0774 (02) sample) - apply every time, do not ask
1. ROUTE sketch first, nozzle CENTRE to nozzle centre; the point = centre of the included nozzle BORE circle (keypoint 5).
2. Joint leg at each flanged end (gasket + stub end, DN100 EN-PN40 HP = 80.5 mm), no pipe on it (draw_route end_gaps);
   plan the route with the joint included so no short pipe piece is left. Pipe only on the middle legs.
3. A fitting (stub end) is never the sketch reference.
4. Only the base equipment is grounded; equipment related to the base; joint parts held to their equipment (grounds
   removed); bolt-sets related to their flange. Check "grounded = base only".
5. Fasteners from the flange holes; one bolt-set assembly per hole (flange_set.build counter=False places none).
6. Driving dims by ui_dimension on joint legs + non-free legs (hands-off warning, capped tries, debug shots).
7. Sync test: move equipment by its offset, pump_route check.

## 13. Update the skill after every chat (user 04-12-2026)
- At the end of every WTT piping chat, write what was learned (new facts, failures, workarounds, user decisions)
  into this skill: rules here, facts / tests / open items in wtt-central-skillset.md. Deliver the updated skill
  package to the user in the same chat.
- Results go into the user's VISIBLE Solid Edge 2026 ("ST 26"), not only a hidden instance (user 04-12-2026).

## 14. Reducer line without equipment (user trial 04-12-2026)
- One sketch split by the reducer gap line (start = origin, end open); reducer related to the base planes, offsets
  follow the dims of the legs before it; an inline valve after the reducer is held to the REDUCER (no follow_sketch).
- Reference build: `TEST-DN150-DN100-PBFV\build_trial.py` until quick_route gets a reducer option.

## 15. Elbows SHORT RADIUS only (user 04-12-2026)
- Every route uses `ELBOW\SHORT RADIUS\ELBOW_ASME_<MOC>_SR_<SCH>_DNxx.par` (SR take-off) unless the user says LR.

## 16. Fully constrained sketch for ALL pipe routes (user 04-12-2026)
- Every route sketch fully constrained: start linked (origin / nozzle), every leg Parallel to a base axis, driving
  dims (screen method) on every leg - also the reducer gap and joint legs. Both ends linked -> per axis the leg
  nearest the far end stays free (rule 2); open end -> no free leg. Then re-link pipe LL (set_cut_lengths) and
  inline-fitting formulas to the new driving dims, and run a dm.Value drive test.
- Lines in multi-assembly files keep their references to equipment in OTHER sub-assemblies by inter-part links
  (line_assembly.link_ends), never by coordinates.

## 17. Valve / instrument = its own SUB-ASSEMBLY with proper mates (user 04-12-2026)
- One VA-<item>.asm per inline valve: item grounded as its base; ONE stub end (side A) is enough for all cases;
  flanges axial + face planar + clocking plane; inserted in the line as one occurrence, MATED to the reducer /
  equipment (axial + planar slide offset + planar handle-up), never rigid sets, never 3 bare plane offsets.
- `pipeapi\valve_assembly.py` (build_valve, build_flanged_valve, mount_in_line, mount_on_planes; copy in skill scripts/). Every relationship must solve (Status 1) and keep the
  part's pose; report the full relationship audit after a build.

## 18. Fasteners = ONE bolt-set sub-assembly + PATTERN (user 04-12-2026)
- BOLTSET-<M>x<L>-G<grip>.asm (bolt grounded + washers + nut, each axial + planar). One set mated in hole 1
  (axial to the hole + planar on the flange back face), the rest by an assembly pattern on a Layout-sketch circular
  pattern (or a part pattern where the flange has one). No per-hole occurrences, no rigid sets.

## 19. NO formulas on mates - edit by VALUE (user 04-12-2026 11:59, replaces the 11:54 follow formula)
- Mate offsets (valve slide, item positions) are PLAIN values the designer edits in the mate itself ("edit by the
  value driving dimensions and distance adjustments"). A formula-driven offset cannot be typed in the mate -> rejected.
- Items mated to the reducer still move with it; if a leg is shortened below an item's offset, the check reports it
  (do not hide it with a formula). valve_assembly.mount_in_line(follow_leg=False) is the default.
- Open: the reducer's 3 offsets are still follow formulas of the DN150 dims (rule 5) - ask the user before changing.

## 20. Never probe unknown command IDs (04-12-2026)
- StartCommand only with IDs listed in wtt-central-skillset.md section 3. A command-ID scan crashed Solid Edge and
  lost the user's unsaved edits. Save the user's documents (or ask) before any risky screen / command work.

## 21. Fully constrained check (04-12-2026)
- Check in sketch edit with Relationship Colours ON (3D sketch toggle 11827, the user's setting): every route line
  BLACK. Blue line = a leg without a driving dimension or a missing Connect / Parallel -> fix it before handing over.
- Method that gives black: Connect chain + start Connect to origin / nozzle + Parallel to a base axis per leg + one
  driving Smart Dimension (screen method) per leg, including reducer gap and joint legs.

## 22. Main piping assembly = line sub-assemblies linked to each other (user 04-12-2026)
- MAIN-*.asm holds one sub-assembly per line (placed at identity). A line that continues another line starts with an
  INTER-PART link to the upstream line's end (in-place Connect pick), never a coordinate; equipment ends link to
  nozzles (rule 1). Moving / editing an upstream line must move the downstream lines (test it).
- After linking: re-run set_cut_lengths on every line, analyse() every line (bodies = expected), save via the main.

## 23. Branch / centre-port line of a valve = SEPARATE line sub-assembly linked to the valve port (user 04-12-2026)
- The branch line starts with an inter-part link to the branch stub end's pipe-end circle centre (inside the valve
  sub-assembly). Moving the valve (its slide mate value) must move the branch line - test both directions.
- Pick safety: hide everything of the upstream line / valve except the target part during the Connect pick, and
  check the linked start equals the expected point (< 0.5 mm); otherwise delete that connect and pick again.
