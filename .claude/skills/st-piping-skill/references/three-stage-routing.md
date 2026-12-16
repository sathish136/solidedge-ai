# Three-stage RO skid piping automation

## Shared state

Maintain stable route_id, segment_id, port_id and occurrence IDs across stages. Store source assembly/revision, units, coordinate transforms, chosen size/specification, fitting catalog IDs, actual take-outs and relationship references. On rerun update only managed geometry; report ambiguity instead of selecting an arbitrary face. Preserve tube-bending functionality when explicitly requested; the following is the default rigid-piping workflow.

## Stage 1 — 3D sketch

1. Obtain nozzle start/end ports and the user's ordered XYZ waypoints or dimensional routing rules. Accept their demonstrated sequence of line/arc creation and constraints. Resolve assembly-coordinate positions and nozzle directions.
2. Create editable native 3D route/sketch geometry using the release-verified API or observed UI workflow. Identify whether the installed tool exposes an assembly 3D sketch or XpresRoute path object; preserve the user's intended editable result, and disclose any capability mismatch. Do not silently generate disconnected 2D sketches or use a rendering as CAD geometry.
3. Apply the required coincident, directional, dimensional and tangent relationships through verified capabilities. Fix design anchors while retaining intended editable dimensions. Detect duplicate points, zero-length segments and incompatible constraints.
4. Validate connectivity, dimensions, endpoint alignment, slope, keep-outs and required elbow space. Save the sketch-stage result and route-segment mapping before creating pipe bodies.

Acceptance: connected editable path; correct millimetre/metre conversion; no unresolved required dimensions; endpoint moves behave as specified. When dimensions or positions are missing, prepare input definitions and an explicitly illustrative route instead of claiming an actual skid design.

## Stage 2 — Piping route

1. Map the validated sketch/path to pipe specification, actual OD and wall, connection type and pressure class. Check catalog compatibility; nominal DN is not actual OD.
2. Determine fitting stations and actual catalog take-outs before final pipe cutting. Reserve these positions even when fittings will be inserted in stage 3. Model straight pipes to their connection interfaces, accounting for end engagement or weld gaps according to the design basis.
3. Create native route/pipe objects through verified XpresRoute capabilities. If native routing necessarily inserts elbows/fittings, record those occurrences and reconcile them in stage 3; never add duplicates. If the user wants manual fitting insertion only and the native command cannot produce that intermediate state, explain the conflict and obtain their implementation preference before substituting a different modeling approach.
4. Record pipe occurrence IDs, segment mappings, interface coordinates and provisional lengths. Regenerate the stage result and inspect continuity and clashes.

Acceptance: correctly sized pipes attached to the intended path; space for fittings; no unaccounted overlap at corners. Mark lengths provisional until the fitting and joint geometry is reconciled.

## Stage 3 — Insert fittings using Assemble/mates

1. Select the exact fitting part and interface metadata: ports, cylindrical axes, mating planes, flow/branch direction, take-out, insertion depth, and orientation reference. Validate size, standard and connection type. For an unfamiliar part, identify these from actual geometry or user-defined references; do not rely on guessed face indices.
2. Insert or reuse one fitting occurrence for each station. Compute an initial placement transform for proximity only; a placement transform alone is not an assembly mate.
3. Apply compatible assembly relationships in the user's demonstrated order. A typical cylindrical connection needs axial alignment to establish the common axis, a planar relationship to position mating faces with the specified offset and correct normals, and an angular/orientation relationship only when remaining rotation must be controlled. Select Mate versus Planar Align according to actual face normals. Check the exact installed API arguments instead of inventing AddMate or assuming UI labels equal method names.
4. For elbows, align the inlet axis and orient the outlet to the next segment. For tees, check all branch directions. For flanges, control bolt-hole clocking where required. For valves, preserve flow direction and operator access.
5. Use occurrence-context geometric references for nested parts and the appropriate local-to-assembly transforms. Prefer stable named reference geometry or verified geometric matching over raw face-number assumptions.
6. Solve after each relationship, inspect remaining degrees of freedom and detect redundancy or conflicts. On failure remove only the relationship created by the failed operation and report the unsatisfied requirement. Do not ground every fitting to hide missing mates. Keep any deliberately free rotation explicit.
7. Reconcile pipe endpoints and lengths with final fitting placement. Do not constrain both sides to incompatible fixed geometry or create circular driving dependencies. Verify design edits propagate according to the chosen route/assembly ownership.

Acceptance: required relationships exist and solve; intended degrees of freedom remain; fittings reconnect after a controlled dimension change; rerun creates no duplicates; no unintended gaps or clashes; final BOM and cut lengths match the assembled geometry.

## Capturing user demonstrations

For each supplied screenshot, recording or written procedure, record the command, selected entity, expected result, numerical option, orientation and next step. Ask only for selections/values that cannot be determined. Do not fabricate observations. Add reusable rules to this skill only when the user authorizes an update or is actively teaching this workflow. Keep project-specific geometry in project files.
