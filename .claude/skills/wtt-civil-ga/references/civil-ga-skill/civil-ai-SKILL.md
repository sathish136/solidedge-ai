---
name: civil-ai
description: WTT civil/ETP/ZLD/MBR GA design and BricsCAD/DXF workflow. Use for creating, revising, auditing, or compacting WTT-style treatment-plant general arrangement drawings, especially Pretreatment + MBR + RO layouts, using WTT proposal drawings and the user's master DWG/image as the visual and composition standard.
---

# Civil AI

Create WTT proposal GAs by **matching WTT layout grammar first**, then solving engineering geometry. A technically plausible plant that does not look and read like a WTT proposal drawing is not acceptable.

## 1. Authority order

Use this order whenever sources conflict:

1. User's explicit current instruction.
2. User-approved project schedule, site boundary, process scheme, dimensions, and latest master DWG/image.
3. Project-specific WTT proposal/reference drawing.
4. WTT model drawings nearest to the requested capacity.
5. Calculated sizing basis and engineering recommendation.

Never import a process unit merely because it appears in a visual reference. A reference image controls **composition/style** unless its process schedule is also the approved process basis.

## 2. Mandatory pre-draw study

Before creating any GA:

1. Identify capacity, process scheme, industry/load, SWD/freeboard, operating hours, retention basis, and wall thickness.
2. Read `references/wtt-master-composition.md`.
3. For MBR work, read `references/wtt-mbr-ga.md` and `references/wtt-ga-design-rules.md`.
4. Build a **process-unit whitelist** from the approved scheme/schedule. Draw only whitelisted units plus explicitly approved auxiliaries.
5. Build a **topology sketch in words** before CAD. Example for standard WTT MBR:
   `Screener -> Lifting -> EQ -> Distribution -> Bio-I/Bio-II -> Lamella Feed -> Lamella Settler -> MBR Buffer/MBR -> RO Feed/Permeate/Reject`, with sludge branch to SRS/thickener/screw press and a separate MEE/evaporator strip when required.
6. Record which systems are ground tanks, which are equipment decks/rooms above tanks, which are nested/under tanks, and which must remain separate.
7. Only after steps 1-6 are complete, solve dimensions and draw.

If the source drawing cannot be inspected sufficiently to establish its layout grammar, do not claim an exact match. Use known WTT standards and label the result as a WTT-style concept.

## 3. WTT layout grammar - hard rules

### Compact ground footprint

- Treat the tank envelope as the primary ground footprint.
- Prefer shared walls and continuous wall alignments.
- Do not create detached room islands or decorative empty gaps just to make the sheet look balanced.
- Put compatible systems/rooms **on the tank slab or directly over their process tank group** when the WTT reference does so: blower/electrical over the biological interface zone; MBR/filtration/RO equipment over the MBR/RO tank group; dewatering over/adjacent to the sludge group; chemical systems over/adjacent to the chemical/process zone.
- Keep only functional access: walkways, maintenance pull space, equipment service clearance, piping access, vehicle access where actually required.
- Empty rectangles must have a purpose. If an open area is not needed for access, maintenance, safety, piping, future expansion, or site constraint, re-pack the layout.

### Process fidelity

- Never invent a Clarifier for an MBR GA unless the approved scheme explicitly includes one.
- Standard WTT MBR uses a **rectangular Lamella Feed Tank + Lamella Settler** where required by the approved MBR schedule.
- Never add DAF, colour removal, softener, UF/MF, extra RO stage, ammonia stripping, extra chemical tanks, or other treatment units only because they appear in a reference image.
- Never omit a unit from the approved process sequence merely to save space.
- The Rotary Brush Screener/inlet screener is mandatory in standard WTT MBR proposal GAs unless explicitly replaced or omitted by the approved project basis.

### Biological arrangement

- With Bio-I and Bio-II, the common Distribution Tank is a **fixed hydraulic node**.
- Place it exactly at the geometric centre of the Bio-I/Bio-II common interface so both tanks visibly receive equal/common feed.
- Do not place Distribution beside one tank, at an extreme end, or as an unrelated box above/below the pair.
- Keep both biological tanks visually parallel, not serial.
- Draw diffuser arrays inside every biological tank unless the user explicitly asks to omit them.
- Keep the diffuser field clear of wall bands, rooms, and intentional deck footprints.

### Equipment and room stacking

- Equipment-room placement must follow process ownership. A room belongs over/next to the tanks it serves, not in arbitrary spare space.
- Align room/deck edges with tank walls below whenever practical.
- When a room covers tank walls, show the underlying tank geometry as hidden/covered instead of drawing conflicting visible walls through the room.
- Do not use overlapping text, equipment, hatches, rooms, or tank boundaries to simulate compactness.
- Intentional vertical stacking is allowed only when the drawing clearly communicates it.

## 4. Drawing appearance - hard rules

- Default WTT civil walls: **light-grey solid wall bands** with visible physical thickness.
- If the user specifies 0.30 m walls, use exactly 0.30 m in the concept and flag structural verification; do not silently replace it with a generic capacity rule.
- Use **Arial only** for all drawing text: labels, tank numbers, schedule, notes, dimensions, equipment text, callouts, attributes, and title block.
- Use number-only tank callouts inside plan cells and map full names/volumes in the schedule unless the user requests names in cells.
- Use cyan/blue process internals and equipment details in the restrained WTT style; do not colour-fill every tank.
- Draw the full WTT sheet: double border, coordinate bands, plan, useful overall dimensions, schedule, notes, title block, and tentative status.
- Keep the MEE/evaporator strip separate and visually distinct when the approved scheme requires it.

## 5. Reference matching rule

When the user provides a WTT master DWG/image, study and reproduce these relationships before inventing new geometry:

- density of the process block;
- relative position of inlet, biological, downstream membrane/RO, sludge/dewatering, and MEE zones;
- which equipment sits on tank slabs;
- wall alignments and shared-wall rhythm;
- service-area proportions;
- dimension placement;
- schedule/notes/title-block proportions;
- font, wall tone, hatch density, and equipment-detail level.

Do **not** copy process units that are outside the approved whitelist. Match the **visual grammar**, not the wrong process train.

## 6. Two-pass generation workflow

### Pass A - geometry-only skeleton

Create only:

- tank envelope and shared partitions;
- screener/inlet position;
- fixed centre Distribution relationship;
- biological tanks;
- downstream tank group;
- sludge group;
- MEE strip if required;
- room/deck bounding boxes;
- required walkways/access.

Before adding details, verify:

- every process unit appears exactly once;
- no unapproved unit exists;
- no accidental overlap exists;
- no unexplained gap exists;
- all rooms/decks align with the tank group they serve;
- centre Distribution is correct;
- footprint is compact and coherent.

### Pass B - WTT detailing

Only after Pass A passes:

- add wall fills/hatches;
- add diffusers and tank internals;
- add equipment/skid details only when justified;
- add hidden lines below rooms/decks;
- add dimensions;
- add schedule, notes, title block, and border;
- force all text to Arial.

Do not proceed to DXF/DWG handoff if Pass A is wrong.

## 7. No-overlap and no-waste gate

Before preview/export, test every room, system, tank, and annotation against these conditions:

- No two ground-level tank footprints overlap unless one is explicitly nested.
- No room/equipment footprint crosses another room/equipment footprint unintentionally.
- No text or equipment symbol obscures tank callout numbers.
- No room floats in a gap when it can align over the process tanks it serves.
- No large blank strip exists inside the main ETP envelope without a stated function.
- Walkways form a connected access route and do not consume unnecessary ground area.
- Schedule/title block do not overlap the plan.

If any condition fails, revise geometry before export.

## 8. DXF/BricsCAD execution

- Calculate/sanity-check tank volumes before drawing.
- Prefer one outer envelope with shared partitions over independent touching rectangles.
- Use actual wall bands, not zero-width lines.
- Use the BricsCAD connector when available; otherwise generate a clean DXF with explicit layers and one Arial text style.
- Do not duplicate an existing object to resize it; edit in place when revising a live drawing.
- Do not claim a BricsCAD live drawing was updated if the connector was unavailable.

## 9. Final delivery gate

Do not present the drawing as ready until all are true:

- approved process sequence only; no invented Clarifier or other unit;
- screener present when required;
- Distribution centred between Bio-I/Bio-II;
- Bio-I/Bio-II diffuser arrays present;
- rooms/systems aligned over or adjacent to their actual process tank group;
- no accidental overlaps;
- no unexplained wasted gaps;
- light-grey visible wall bands;
- requested wall thickness represented;
- Arial-only text;
- schedule numbering matches plan one-for-one;
- useful overall ETP/MEE dimensions shown;
- full border/notes/title block present;
- concept clearly marked tentative until process/civil/structural review.

If a visual preview does not resemble the user's WTT master drawing in composition and density, treat that as a failed QA even if the process math is correct.
