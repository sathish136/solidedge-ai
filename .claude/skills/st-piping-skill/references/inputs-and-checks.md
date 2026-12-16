# Inputs and acceptance checks

## Input contract

Accept Excel/CSV, JSON or the user's existing format. Do not force all fields for a simple task. Mark missing blocking values instead of inventing dimensions or standards.

| Group | Inputs as applicable |
|---|---|
| Project | project code, release/build, source assembly, output directory, coordinate frame, input units |
| Route | stable route ID, service, piping/tube type, start/end equipment and nozzle IDs, nozzle positions/directions, ordered waypoints |
| Pipe | nominal size and standard, actual OD, wall/schedule/SDR, material, pressure class, joint/end type, catalog IDs |
| Tube | actual OD, wall, material, centreline bend radius, minimum straight/clamp lengths, end treatment, bend limits |
| Constraints | keep-outs, minimum clearance, insulation allowance, access envelopes, slope direction and magnitude, fixed waypoints |
| Output | assembly, BOM, cut list, drawing, bend table, requested format and naming |

Keep hydraulic sizing and mechanical routing separate. If asked to size pipe, obtain flow and service/design basis; do not treat a routing diameter as a verified hydraulic or pressure-design result.

## Geometry and manufacturability

- Validate positive dimensions, wall < OD/2, finite coordinates and consistent units.
- Reject zero-length segments, disconnected endpoints and incompatible terminal orientations.
- Check local-to-assembly transforms using a known point and direction.
- For a tangent fillet with deflection angle theta, setback = R*tan(theta/2); arc length = R*theta with theta in radians. Check each straight has room for both adjacent setbacks and required tangent/clamp allowance. Handle near-180-degree turns separately.
- For bent tubes, sum tangent straight lengths and centreline arc lengths for geometric developed length. Identify end allowances and machine/material correction data separately; do not label geometric length as an approved manufacturing cut length without the required basis.
- For fitting-based piping, obtain actual catalog dimensions and joint insertion/weld allowances; do not use the total route centreline length as a pipe cut length.
- Check branches, reducers, mating standards and pressure class. Do not substitute a similar-looking fitting for an exact compatible part.
- Check clashes including insulation and maintenance access. A path optimizer's output is only a candidate until obstacle checks pass.

## Practical acceptance sequence

1. Validate one straight route and its endpoints/dimensions.
2. Validate a route with two bends or elbows, including lengths and orientation.
3. Validate a constrained route with an obstacle and required access/slope if applicable.
4. Change an endpoint and verify the intended associative update or explicit rebuild.
5. Rerun the same input and verify no duplicate routes/components.
6. Confirm BOM quantities, part codes, cut lengths and bend data against the model.
7. Save and reopen the output assembly; check missing references and model errors.

When no Windows CAD runtime is accessible, perform only applicable data/code checks and label CAD execution untested. Keep unknown API operations explicit. Return the smallest next action needed to finish verification on the user's installation.
