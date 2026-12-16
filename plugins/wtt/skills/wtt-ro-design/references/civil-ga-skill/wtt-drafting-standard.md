# WTT tentative GA drafting standard

## Contents

1. Sheet composition
2. Graphic language
3. Tank and room details
4. Schedule and notes
5. Title block
6. Sheet QA

## 1. Sheet composition

Use a landscape sheet with a double border and coordinate bands:

- 6 numbered columns across the top and bottom;
- 4 lettered rows, A at top through D at bottom;
- A3 as the default conceptual sheet;
- A2 or a larger drawing area when a dense multi-stream layout becomes unreadable.

Place the plan in the upper/left dominant area. Place the schedule along the bottom when the plant is wide, or in a right-side column when the plant is tall. Place design notes beside the schedule and the title block at the bottom-right. Reserve whitespace rather than letting plan geometry overlap the sheet-information band.

For a free-layout concept, draw and dimension the plant, schedule, notes, and title information first. Union their bounding boxes, fit a landscape frame with `scripts/etp_ga_solver.py --content-bbox X0 Y0 X1 Y1`, choose the plotting format/scale for legibility, then draw the border last with a clear margin around every content band. When the user supplies an approved fixed sheet/template, treat its drawing area as a hard limit from the start instead.

## 2. Graphic language

Repeated conventions across the supplied references:

| Role | Treatment |
| --- | --- |
| Tank/perimeter walls | grey solid wall band; structural thickness from the design basis |
| Internal process-space hatch | restrained concrete pattern, typically transparency 60 |
| Walls hidden below slabs/rooms | HIDDEN line, transparency 70 |
| Solid wall hatch | grey fill, transparency 70 |
| Overall dimensions | bright blue, outside the plan |
| Equipment and equipment names | blue |
| Duty/working pump | green, often marked `(W)` |
| Standby pump | orange, often marked `(S)` |
| Biological diffusers | cyan ring grid with connector lines |
| Influent arrow and flow note | green |
| Evaporator/MEE area | orange diagonal hatch with a centred label box |
| Future/optional units | magenta outline or callout plus an explanatory note |
| Status stamp | large red diagonal `TENTATIVE` in the information band |

Keep colours functional. Do not colour every cell. Use black/grey for civil geometry and reserve saturated colours for dimensions, flows, equipment, process internals, and status.

Use number-only circular callouts inside the plan (`01`, `08a`, `10b`). Map them to full names and volumes in the schedule. Do not fill small cells with long tank names.

Show only useful dimensions on a tentative GA: overall ETP width/height, separate MEE/evaporator extents, and a controlling split dimension when needed. Avoid a dense construction-dimension chain.

## 3. Tank and room details

### Walls and common envelope

Use shared walls, not adjacent independent rectangles. Butt perimeter-wall corners rather than overlapping solid wall bands.

### Biological tanks

Fill the clear tank interior with cyan diffuser arrays. Keep an even margin from wall faces and avoid drawing diffusers under blower/electrical slabs.

### Blower and electrical rooms

Place the 7.0 x 17.5 m block evenly across and perpendicular to the Biological I/II centre wall. Partition a 3.5 m electrical-panel strip and use the remaining area for blowers. Add front and back walkways and connect them to the biological walkway system.

### Walkways

- Use 1.2 m width as the standard minimum; use a disclosed wider width when the site brief calls for generous access.
- Surround Biological I/II.
- Cover the distribution tank except for a centred 1.84 x 1.84 m opening.
- Add a slab only on the biological-facing side of the lamella-feed tank.
- Surround equalization except along the biological shared side.
- Connect slabs into a continuous access route.
- Do not let a generic ring walkway spill into a neighbouring lifting sump, DAF, or shared tank. Skip the shared side or model the intentional cover slab explicitly.
- Fill with concrete hatch at transparency 60.
- Convert crossed tank walls beneath slabs to hidden lines at transparency 70.

### Filtration room

Cover the combined RO feed, RO permeate, and RO pump-room footprint with the filtration room. Convert underlying tank walls to hidden lines. Fill the room with concrete hatch at transparency 60.

### DAF

Use the 2 x 5 m standard tank inside the lifting sump when feasible. Attach its width side to the Biological I top-wall line and its right/length side to the equalization left-wall line.

### Hoppers

Add a four-face pyramidal hopper with a 0.30 x 0.30 m centre opening to rectangular lamella settlers and biological/chemical sludge thickeners when present.

### Circular tanks and equipment

Draw circular clarifiers as standalone circles rather than envelope cells. Insert pumps, blowers, skids, towers, filter presses, and tanks only when an exact block exists in the active drawing. A blank or simplified zoning box is preferable to a fabricated symbol.

## 4. Schedule and notes

Use schedule columns:

```text
S.no | Tank Description | Water Volume
```

Keep number suffixes exactly (`8a`, `8b`, `10a`). Use `-` for equipment/rooms without a water volume. Split a long schedule into adjacent three-column groups if needed.

Include a notes block with the applicable items:

- each inlet stream and `m3/day`;
- tank height as `08 SWD + 0.5 FB` or the project basis;
- `All Dimensions are in Meters` unless explicitly overridden;
- `Equipment Supply Will be as per proposal`;
- the retention times that drove the schedule;
- required ETP footprint and dimensions;
- required MEE/evaporator footprint and dimensions;
- explanation for hidden/underlying or future-highlighted tanks.

Do not state a retention time that was not used in the calculation.

## 5. Title block

Use these fields when available:

- `NAME`: client/project name;
- `TYPE OF INDUSTRY`: Effluent Treatment Plant or project-specific type;
- `DESCRIPTION`: Tentative General Layout/Arrangement Drawing plus scheme;
- `PROJECT NO`;
- `DATE`;
- `FORMAT`;
- `SHEET`: `01 OF 01`;
- `DRAWING NO`: `WTT-####-100A-REV##` or the approved numbering pattern;
- `SCALE`: usually `-` or `NTS` for a conceptual GA;
- `DRAWN`, `CHECKED`, `APPROVED`, and `REV NO`.

Do not invent client, checker, approver, project number, or revision. Use placeholders or ask when absent.

The current BricsCAD title-block tool does not reproduce the complete corporate logo/legal strip or rotated red stamp. State any such manual finishing requirement.

## 6. Sheet QA

Before handoff, verify:

- the plan, legend, notes, and title block stay inside their allocated bands;
- callout numbers match the legend one-for-one;
- overall dimensions equal solved geometry;
- every volume carries `m3` and every footprint carries `m2`;
- text is legible at the intended sheet size;
- hatches do not obscure labels or equipment;
- hidden lines exist only where covered by slabs/rooms;
- future/optional items are explained;
- the sheet remains visibly tentative.
- the border encloses the measured content and was added only after the final content-extents check, unless an approved fixed template governed the layout.
