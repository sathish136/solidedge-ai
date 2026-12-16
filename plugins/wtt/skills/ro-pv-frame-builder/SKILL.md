---
name: "ro-pv-frame-builder"
description: "WTT RO skid PV frame builder for Solid Edge 2026: vessel-referenced portal sketches, runners, frames, legs, PV rails, tube selection, box points and rail bolt holes."
---

# RO PV frame builder (Solid Edge 2026 = "ST")

Builds the pressure-vessel frame of an RO skid the way the WTT designers do it (reference: WTT-0774-300-01-00-00,
frame group 01-02-00), but fully linked to the vessels. Learnt 04-12-2026 on TEST-RO-FRAME-B (6 vessels) and
TEST-RO-FRAME-C (9 vessels, `Documents\api\test_assemblies`), tube selection / box points / holes 08-12-2026.

## Skill register (show this table, with row numbers, at the end of EVERY chat)

| Row | Skill | Covers |
|---|---|---|
| 1 | st-piping-skill | piping / XpresRoute: 3D sketch, routes, fittings, valves, bolt sets |
| 2 | ro-pv-frame-builder (this skill) | PV frame: portal sketches, runners, frames, legs, PV rails, end conditions, rail holes |
| 3 | ro-pressure-vessel-generator | PV parts (master part, ports, saddles) and the vessel group assembly |
| 4 | ro-skid-3d-inputs | input fields and skid design rules |
| 5 | wtt-ro-skid-builder | skid GUI / engines / project history (orchestration only) |
| 6 | (planned) vessel port configuration | port codes per vessel position, Victaulic sizes |
| 7+ | (new modules are appended here) | |

At the end of every chat: show this table with the row numbers, list the chat's learnings, and ASK the user which
row each learning is saved to. Update only the skill(s) the user names, then deliver it.

## User rules (always)

1. Vessel group and frame group are SEPARATE sub-assemblies of the group assembly (`<PRJ>-01-00-00`); the frame
   group (`<PRJ>-01-0x-00`) is edited IN PLACE from the group assembly so the vessel references resolve.
2. **Centre portal sketch is prepared from the pressure vessels; feed and reject portal sketches are prepared from
   the centre sketch.** Editing the centre sketch (or moving a vessel) must move all three portals and the runners.
3. **Do NOT project vessel geometry into the sketch.** The vessel reference is kept only by DIMENSIONS / RELATIONS
   locked to the vessel (Distance Between, Connect), picked on screen. One dimension per line, no duplicates.
   Reference the vessel BODY (bell rim) or the saddle bolts - never features that may be replaced (ports).
4. Every sketch fully constrained (Relationship Colours ON -> all lines black). Plain driving values, no formulas.
   Why: a free line can be dragged by accident (WTT-TEST-902: rails pulled to x 669 / -1164 / -1263 and the frame
   members followed silently), and a vessel move / pitch change only drives the frame predictably when nothing is
   free. Check: equations = 4 x lines (Keypoint 2, Collinear on a shared point 1, PointOn / H / V / align / dim 1
   each). Geometric relations first, dimensions only for real sizes (user 08-12-2026).
5. GUI way: use the ribbon buttons (Distance Between, Connect, Equal, Project to Sketch, 3D Line, Close Sketch, Close
   3D Sketch, Close and Return, Features -> Cut) and the PathFinder right-click mini toolbar (Edit Profile / Edit
   Definition). Do NOT use the command search box / Command Finder when the button is on the ribbon.
6. Clearances: saddle to frame (post inner face) **35 mm min, 100 mm max** depending on the skid overall size
   (default 60).
   **Bottom PV rail underside -> base beam top: 100 mm default (minimum)**, driven by a dimension bottom rail line ->
   base beam line = rail depth + 100 + half the base tube (REC 60x40 + SQ80: 40+100+40 = 180).
   **Under the base beam (floor -> base beam underside): minimum 150 mm**, maximum set by the design. Report both
   after every build (WTT-TEST-903: 100 and 160).
7. Frame concept (user sketch 17:25): three SEPARATE portal frames (feed / centre / reject at the saddles),
   connected by horizontal runners; **posts continue down as legs to the floor** (base beam underside >= 150 above the floor);
   **PV rails under the saddles of every vessel row**; main members SQ 80x80x3.
8. Hands off: the PC (including the Claude window on it) must not be used while the driver clicks - any focus
   change cancels the running Solid Edge command. Warn first; Windows key = pause / continue the driver.
9. Speed: work the designer way in one pass; do not probe / test inside the live model when the method is known.

## Workflow

1. **Planes (frame group, in place):** CENTRE = frame-group Front (xz) = vessel centre / middle saddle;
   FEED_SADDLE_PLANE / REJECT_SADDLE_PLANE = parallel distance planes at the saddle positions (driving).
2. **Centre portal sketch (Front plane):** lines drawn by API on the planned geometry (outer faces of the tubes):
   left post / right post (top to floor), top beam, base beam, one PV rail per vessel row. Relations: posts Vertical,
   top Horizontal + Connect to both posts, base and rails Horizontal + PointOn both posts, right post bottom
   HorizontalAlign to left post bottom; post length dimension (sets the floor once the top is referenced).
   **No `AddDistanceBetweenObjects` to a line keypoint** - it took the post TOP instead of the bottom and pulled the
   base and bottom rail up (WTT-TEST-903). Line-to-line distances (rail -> base 180) are fine.
   Each rail x post crossing (where a vertical crosses) needs a Connect at the crossing.
   Then in the GUI (Edit Profile, view Front, Fit) **Distance Between** clicks, one per line (frame LINE first, then
   the vessel - vessel first gives a driven dimension):
   - right post -> right-column bottom vessel end circle (centre) = saddle half-width + gap + tube (e.g. 130+60+80=270)
   - left post -> left-column bottom vessel circle = same
   - top beam -> top-row vessel circle = bell radius + gap + tube (e.g. 131+60+80=271)
   - base beam: internal dimension from the bottom rail (180), no vessel dimension
   - each PV rail -> its row vessel circle = 121 (rail top face = saddle seat)
   - intermediate verticals -> vessel bell rim, half the column pitch (e.g. 200)
   Maintain Relationships ON (Relate group) or new dimensions come out driven; fix a driven one with
   `dim.Constraint = True`. Close Sketch -> **Finish**.
3. **Feed / reject portal sketches (WTT-TEST-903 method):** same API lines + relations as the centre sketch on the
   FEED / REJECT saddle planes, and the SAME 7 Distance Between references to the vessels (posts 270, top 282, rails
   121) - every portal fully constrained and following the vessels. Projection alone (WTT-TEST-902) left the lines
   blue / draggable, and relating feed lines straight to centre-sketch lines (other plane) makes the sketch FAIL
   (igFeatureFailed 1216476311, whole tree red arrows) - never do that.
   **GUI Distance Between automation that works:** hide the other portal profiles; open the sketch (PathFinder
   right-click -> Edit Profile); the view changes on entering, so calibrate INSIDE the sketch from a screenshot
   (blue sketch lines b>180, r,g<80 -> post columns / rail rows, matched to the API line positions); pick a line
   where no dimension lies on it (the post-length dimension sits on the post: pick elsewhere / later); place the
   text OUTSIDE the x-range for a vertical distance and outside the z-range for a horizontal one; pick rails between
   the last vessel and the post (rail and saddle base edge coincide in the front view); identify the new dimension
   by its Name (not by index - SE inserts out of order), keep it only if it relates the target line + a vessel
   Reference (Type -768828720) and its value equals the current distance, else delete it; then Constraint = True,
   Value = target. An edited sketch commits only on Finish.
4. **Runners: one 3D sketch** (Dimetric view, vessel group hidden): 3D Line from each centre-portal corner to the
   feed corner and to the reject corner. Missing connects by API (`Sketch3DRelations.AddConnect(l2, 1, l1, 1)`).
   A 3D sketch can FOLLOW 2D sketches but never move them.
5. **Frames (API, frame group):** one `StructuralFrames.AddByOrientation(SQ80, "", n, lines)` per portal (mitre end
   condition 6), one for the runners with `SingleFrameForCollinearPaths = False`, one REC frame for rails + verticals
   (`AddWithSplitOnIntersection`). Box points by `SetRedefineSectionPlacement(sectionId, rotation, x, y)`.
6. Close and Return (ribbon), save, then test: change a centre dimension / a vessel pitch -> everything follows.

## Tube selection (user 08-12-2026) - check BEFORE building

Two checks decide the tube; both must pass.
1. **Load** per vessel = shell (`pv_spec_<psi>.json` kg) + membranes (N x 16 kg for 8") + water (bore x element
   length, full) - 450 psi 6E: 75 + 96 + 207 = 378 kg = 3.71 kN. Saddle reactions (3 saddles): centre 0.625 W =
   2.32 kN, feed / reject 0.1875 W = 0.70 kN. Rail = beam between the post inner faces with one point load per vessel
   column. SS316: Fy 205 MPa, allowable 0.6 Fy = 123 MPa, E 193 GPa, deflection <= span / 360 (`rail_check.py`).
2. **Vessel removal clearance**: rail bottom to the vessel below >= 5 mm:
   `row pitch - saddle seat (121) - tube height - vessel OD/2 (265/2) >= 5`.
- Outer frame: **SQ 80x80x3 default**, SQ 100x100x3 when the check needs it. PV mounting rails: **REC 50x30x3 or
  REC 60x40x5**, always **50 (60) WIDE along the skid = saddle mounting face (min 50), 30 (40) HIGH**.
- WTT-TEST-902 (3 columns, span 1140, pitch 301): 50x30 posts only FAIL (256 MPa, 11 mm); 50x30 + 2 intermediate
  verticals OK (37 MPa, 0.1 mm, clearance 17.5); 60x40 posts only 3.3 mm sag (limit 3.2), clearance 7.5. Rule: if
  60x40 does not fit the clearance, use **50x30 + vertical supports between the vessel columns**. Base beam SQ80 with
  the verticals of 3 rows: 125 MPa (limit) -> SQ100 base beam or verticals to the floor (ask the user).

## Frame placement rules (box points, user 08-12-2026)

- Portal SQ80: outer faces on the sketch outer lines. **Centre portal centred on its plane; feed / reject portals
  with the OUTER face on the saddle plane** (members 2520..2600 / -2600..-2520).
- PV rails: rotation pi/2 + offset 15 -> 50 wide along the skid, **top face = saddle seat**; feed / reject rails also
  offset 25 so their outer face is on the saddle plane. Verticals: same orientation as the rails.
- Vessel saddles sit fully on the rails: feed / reject saddles at the rail centre (`SADDLE_X` 2575, row 3).
- **A vertical crossing 3 rails = 4 path segments but ONE member** (the body takes the FIRST segment's placement);
  every segment keeps its OWN placement and the rail T-joint trims use the segment they meet. When a vertical is
  turned, set the SAME placement on EVERY segment (`GetSections()`, `GetSetionIDObject(id).GetMatrix()`), otherwise
  the lower rails stop at the old faces (10 mm gaps, WTT-TEST-902).
- Do NOT repair joints with `ApplyExtendTrimToTools` (one extend/trim set per frame, each call replaces it).
- Each frame change re-solves the whole frame (30 s - 3 min): batch, save at the end.
- WTT-TEST-903: portal planes at SADDLE_X + 30 (2605) so a 60-wide rail centres under the 51 saddle at 2575;
  REC 60x40 rails = rotation pi/2 (found by scoring), top face on the rail line, trimmed between the posts
  automatically; portal placement scored on outline + y range (centre +-40, feed / reject outer face on the plane).

## Sketches referenced to earlier parts / sketches - rail bolt holes (user recording 08-12-2026)

Use for every sketch that must follow the vessels (bolt holes, brackets, supports). NO Project to Sketch, NO formulas.
1. Group assembly open; frame group -> right-click -> **Edit** (in place).
2. **Hide the frame** (PathFinder "Frame Components" eye off, or GA sub-occurrences `Visible = False`).
3. **Sketch** -> plane step: a frame face / plane (e.g. rail-top level) -> Top view.
4. **Circle by Center Point** near each bolt; **Smart Dimension** one circle (Ø10 for M8); **Relate -> Equal**
   (primary = the dimensioned circle, then all others).
5. **Relate -> Connect** per circle: bolt centre keypoint on the vessel (hover the bolt ring, the centre shows) and
   the own circle. The circle jumps onto the bolt; the relation is a Keypoint relation whose 2nd object is a
   Reference with Parent = the vessel group occurrence -> the hole follows the bolt. (IntelliSketch alone does NOT
   give a peer part's centre while drawing; Connect / Dimension do.)
6. **HOLES ONLY IN THE PV MOUNTING RAILS** - never portal / base beams / runners.
   **Pass the holes PER INDIVIDUAL VESSEL (user 08-12-2026):** for each vessel saddle, its 2 bolt holes are cut only
   into the ONE rail segment under that saddle (Body Selection = that rail only). This keeps out every unwanted
   hole (base beams, other rows, rails without a vessel) - no removing of wrong bodies afterwards.
7. Close Sketch. **Features -> Cut**: Assembly Features; Create From = Select from Sketch (chain, the circles);
   Extent = through all ("Z"; in Top view SE asks to re-orient - OK); **Body Selection = Select Bodies**: SE
   PRE-SELECTS every body the cut crosses (WTT-TEST-902: 20 incl. 2 portal base beams) -> Ctrl+click out every
   non-rail body, check the count = rails only, Finish.
8. Show the frame, save frame group, Close and Return, save the group assembly.
- **Default = per vessel** (step 6). Shortcut only if the user asks: **Pitch rule:** EVEN pitch and same vessels -> ONE hole sketch through all rows; at least one hole per line and per
  column Connected to a bolt, the rest Vertical / Horizontal Align to those (API `Relations2d.AddVerticalAlign(c, 0,
  ref, 0, True)`, index 0 = circle centre). **Each hole belongs to ITS OWN vessel's bolt:** with DIFFERENT PSI vessels
  or NOT even pitch -> every hole Connected to its own vessel's bolt, a SEPARATE sketch per row (or column) and its
  own cut on that row's rails only.
- API: `AssemblyFeatures` of a frame group returns E_FAIL -> the Cut is GUI only. Circles + Equal can be added by
  API in the open sketch; Connect is GUI. `IncludeEdge` / `AddConcentric` to a peer edge are refused by API.
- Inside a sketch `View.SetCamera` / `RangeZoomCamera` change the API camera but the SCREEN may not follow (stale
  display, ghost graphics) -> locate click targets on a screenshot (colour blobs), not from camera maths. In the
  assembly environment `RangeZoomCamera` + screenshot blob detection worked for selecting sketch circles in Cut.
- Check: every hole circle has a Keypoint relation (768508992) to the vessel group occurrence or an align to such a
  hole, centre = bolt position (±0.1 mm); no 80x80 member has a hole.

## Solid Edge / automation facts

- API refuses sketch dimensions to other-assembly geometry (E_INVALIDARG); the designers' dimension exists only by
  clicking in the GUI. Same for 3D-sketch Connect to 2D layout lines.
- In-place edit: `SelectSet.Add(occ); StartCommand(57872)`; return `StartCommand(40013)`; close sketch 10231.
  A sub-assembly is READ-ONLY (Save fails) until edited in place. Save the frame group before closing windows.
- `Relations2d` keypoints: line start 0, end 1, circle centre 0. API delete of sketch elements is ignored while a
  command is active (Esc first).
- Command bars: move away with MoveWindow on the XTPDockingPaneMiniWnd (Distance Between / Project to Sketch / 3D
  Line / Cut).
- GUI work runs as a detached script; long jobs via WMI `Win32_Process.Create` (outside the MCP job) and poll the log
  with SHORT calls (< 90 s). While Solid Edge solves, COM calls block; an MCP call that times out restarts the MCP
  server and kills its child processes. `cmd /c` with a quoted exe + redirection needs an extra pair of quotes.
- Solid Edge crash -> dead Edge.exe (0 threads) locks the files: ask the user, kill, restart.

## Pending

- WTT-TEST-902 Cutout 2 (feed + reject rails) also cut the 2 portal base beams: Edit Definition -> Body Selection
  -> Ctrl+click both out (20 -> 18) -> Finish.
- Automate the Connect step reliably (screen-located targets). WTT-TEST-903 tries: hole circles by API (Equal, 10,
  left hole HorizontalAlign + 229 to the right hole) are fine; the GUI Connect to the bolt centre hit 1 of 9 (the
  bolt centre is inside the shank face, the click snaps to a silhouette point: keypoint 2 instead of 0, 4 mm off);
  GUI Concentric to the nut arc made a relation that did not solve. Zoom inside a sketch with the mouse wheel
  (x1.25 per notch) and calibrate from the hole circles themselves (blobs) worked (1.81 px/mm). Until solved: the
  designer makes the Connects (9 per row), then the per-row cut (finite depth through that row's rails only).
- Base beam SQ100 or verticals to the floor (user decision); vessel-move / pitch test; base / lug plates, eye bolts.

## Scripts (copies of the PC scripts, 08-12-2026; live copies in `Documents\api\test_assemblies\TEST-RO-FRAME-D`)

| File | Use |
|---|---|
| `scripts/api_portals_d.py` | saddle planes + 3 portal sketches (geometric relations, rail -> base 180, post length) |
| `scripts/gui_portal_dims.py` | GUI Distance Between to the vessels, screen calibrated inside the sketch (7 per portal) |
| `scripts/gui_runners.py` | runner 3D sketch, 8 x 3D Line corner to corner (vessel group hidden) |
| `scripts/api_frames_d.py` | SQ80 portal / runner frames + REC 60x40 rails, box points by scoring |
| `scripts/api_hole_sketches_d.py` | rail bolt-hole sketches per row (circles on the bolts; Connect still manual) |
| `scripts/gui_head.py` | GUI driver header imported by the gui_ scripts (press, ctx_at, bar_away, Windows-key pause) |

Order: parts + vessel group (row 3 scripts) -> api_portals_d -> gui_portal_dims -> gui_runners -> api_frames_d ->
api_hole_sketches_d -> designer Connects -> per-row cuts -> Close and Return, save. Adapt PRJ, ROOT, pitches, row
levels and vessel positions at the top of each script. Run detached (WMI `Win32_Process.Create`), poll the log.


## As code (wtt_design package)
This skill is part of the `wtt` plugin. Its rules and scripts are also code in the plugin's `wtt_design`
package; the plugin root is two folders above this SKILL.md (`<plugin>` below).
- `python <plugin>/wtt.py tools --skill ro-pv-frame-builder` lists this skill's scripts; `python <plugin>/wtt.py run ro-pv-frame-builder/<script> ...` runs one.
- `python <plugin>/wtt.py rules` prints every WTT design rule with its ID.
- Frame clearances (FR6a-c) are checked by `check-build` (saddle_to_post, rail_to_base_beam, floor_to_base_beam).
