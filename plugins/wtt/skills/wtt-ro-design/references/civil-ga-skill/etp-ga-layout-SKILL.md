---
name: etp-ga-layout
description: Size, plan, draw, revise, and audit WTT-style effluent, sewage, and wastewater treatment plant general-arrangement layouts in BricsCAD from a flow rate, treatment scheme, tank schedule, site boundary, or reference drawing. Use for ETP/STP/WWTP/ZLD, MF, MBR, Hollow Fiber MBR, and conventional GA work; tank arrangement or repacking; shared walls; walkways; diffuser grids; blower, electrical, filtration, screw-press, and chemical areas; hoppers; sheet borders; schedules; dimensions; title blocks; or requests to match WTT tentative GA sheets.
---

# ETP GA Layout

Produce an engineering-auditable tank layout first, then compose it as a WTT-style tentative GA sheet. Treat the user's approved schedule, dimensions, and site boundary as hard inputs; use reference-derived formulas and visual conventions only to fill genuine gaps.

## Load the right references

- Read [process-sizing.md](references/process-sizing.md) before calculating tanks from flow or auditing a schedule.
- Read [geometry-solving.md](references/geometry-solving.md) before any custom packing, nesting, irregular boundary, or change that moves more than one wall.
- Read [wtt-drafting-standard.md](references/wtt-drafting-standard.md) before drawing a sheet, legend, dimensions, rooms, hatches, or details.
- Read [bricscad-tools.md](references/bricscad-tools.md) before mutating BricsCAD or revising existing geometry.
- Read [reference-drawing-index.md](references/reference-drawing-index.md) only when choosing a precedent or matching one of the supplied schemes/capacities.

## Source priority

Resolve conflicts in this order:

1. User-approved project schedule, dimensions, site boundary, and explicit revision instructions.
2. Project-specific notes on the selected reference drawing.
3. The sizing basis in `process-sizing.md` or the live tank calculator.
4. Repeated conventions across the reference sheets.
5. A clearly disclosed engineering assumption.

Never replace a supplied tank volume with a calculated default. Never hide a discrepancy between the schedule and the drawn geometry.

## Workflow

### 1. Establish the design basis

Obtain or infer only what is needed:

- plant flow and all distinct inlet streams;
- scheme: `STD_ZLD`, `MBR`, `MF`, `HollowFiberMBR`, or `Conventional`;
- tank SWD and freeboard;
- normal 48-hour or heavy-load 72-hour biological retention;
- tank schedule or required volumes/areas;
- site envelope, fixed edges, access constraints, and evaporator/MEE area;
- project name, number, drawing number, date, and revision;
- a user-locked sheet size when one exists; otherwise defer sheet selection until the drawing content extents are known.

Use metres for model geometry and displayed dimensions by default because every supplied WTT sheet states that dimensions are in metres. Convert a user's millimetre input exactly and honour an explicit millimetre-output request.

If the request is concept-only and the user delegates judgment, use a standard left-to-right or top-to-bottom process sequence and mark the result `TENTATIVE` / not for construction.

### 2. Calculate and audit before drawing

1. Check the active BricsCAD connection, active drawing name, and intended insertion area. If an old or rejected layout occupies the target area, use a clean drawing or a user-approved new offset rather than drawing over it.
2. When only flow and scheme are supplied, call the ETP tank calculator first.
3. Independently audit important volumes and areas with `scripts/etp_ga_solver.py`.
4. Compare calculated values with any supplied schedule. Keep the supplied schedule as the drawing basis and report differences.
5. Select wall thickness, operating-hour basis, biological retention, and RO recovery explicitly.
6. Print closure residuals for every row, band, column, nested tank, and the outer envelope. Require absolute residuals below `1e-6 m` or `1e-6 m2` before drawing.

Do not silently copy formula typos from a source document. `process-sizing.md` identifies the ambiguous formulas and the dimensional checks that resolve them.

### 3. Solve a coherent GA, not separate boxes

- Prefer one outer envelope subdivided by shared centreline walls.
- Use number-only cell labels (`01`, `02`, `08a`) and put names and volumes in the schedule legend.
- Group tanks by process stage while preserving the reference adjacency chain.
- Align walls across rows when possible; continuous walls are structurally cleaner and visually calmer.
- Nest a small tank only when the intended net/footprint area consequence is understood.
- Reserve service zones for blower/electrical rooms, filtration, dewatering, chemical storage, and access before declaring the plant footprint final.
- Keep the evaporator/MEE zone distinct and dimension it separately.

Use `scripts/etp_ga_solver.py` for row depths, spans, bisection, nested-area checks, and `draw_envelope` payload generation. Do not hand-round coupled geometry.

### 4. Compose the content, then fit the sheet

Perform live drawing writes sequentially.

1. Draw the common envelope, shared internal walls, site/access zoning, and separate MEE/evaporator zone.
2. Add solid wall fill and any irregular/circular standalone tanks.
3. Add 2 x 5 m DAF nesting, pyramidal hoppers, and tank-specific details.
4. Add the 7 x 17.5 m blower/electrical block when the biological arrangement supports it; for one biological tank, place the block in an adjacent service zone without inventing a centre wall.
5. Add the baseline 1.2 m walkway system, or a disclosed wider walkway when the site brief supports it.
6. Add the filtration room over RO feed, RO permeate, and RO pump-room footprints; convert covered tank walls to hidden line.
7. Add concrete hatches, diffuser grids, and the evaporator-area hatch.
8. Insert equipment blocks only after confirming their exact block names exist. Do not invent block names.
9. Add useful overall ETP, site, road, and MEE dimensions.
10. Add the numbered schedule, design notes, status note, and title block.
11. Union the plan, dimension, schedule, notes, and title-block bounding boxes; use `scripts/etp_ga_solver.py --content-bbox X0 Y0 X1 Y1` to fit a snapped landscape frame, then draw the 6-column by 4-row sheet border last.

Never draw a new sheet border at the start of a free-layout concept. The only exception is an existing user-approved sheet/title-block template that is itself a hard project constraint; in that case, keep all content inside its known drawing area.

Follow the placement, colour, hatch, transparency, numbering, and note rules in `wtt-drafting-standard.md`.

### 5. Verify the live drawing

- Confirm the active drawing name again after a long operation.
- Inspect representative envelope, biological, and service-zone entities by handle or nearby point.
- Check for duplicated or partially overlapping walls.
- Confirm all requested cells appear once in the legend and once in the plan.
- Confirm diffuser grids stay inside biological tank clear bounds.
- Confirm walkways, rooms, and hatches do not cover the schedule or title block.
- Confirm overall dimensions match the solved footprint and that ETP and MEE areas reconcile.
- Confirm the final border was fitted after content creation and contains the full plan, dimensions, schedule, notes, and title block with whitespace.
- Ask the user to save the drawing; the integration does not save or export DWG files.

## Revision rules

- Use in-place resize/move/edit tools for a pure existing-entity change when the relevant handle or current selection is known.
- Never create a second tank to simulate an edit.
- If labels, multiple partitions, nesting, or schedule numbering change, create a complete revised copy at a new offset. Existing text cannot be reliably located and deleted through the current tools.
- State which copy is current and which is superseded.
- Preserve unaffected rows when the geometry permits; say whether the change was contained or caused a cascade.

## Reporting contract

After drawing, report:

- active drawing and insertion offset;
- scheme, flow, SWD/freeboard, biological basis, wall thickness, and units;
- overall ETP and MEE footprints;
- every schedule-versus-drawn deviation with percentage and process consequence;
- assumptions introduced to close the geometry;
- features completed automatically and any manual CAD finishing still needed;
- that the sheet is tentative until reviewed by the responsible process/civil engineer.

Do not claim a concept GA is construction-ready. A polished sheet is not a substitute for hydraulic, structural, equipment-clearance, piping, safety, or access review.
