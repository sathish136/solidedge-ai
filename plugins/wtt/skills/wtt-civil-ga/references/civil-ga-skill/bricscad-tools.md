# BricsCAD tool workflow

## Contents

1. Connection and units
2. Tool map
3. Recommended call order
4. Editing and handles
5. Current limitations

## 1. Connection and units

Call the connection check before drawing. Every mutation targets the drawing currently open in BricsCAD. The integration does not open, save, or export drawings.

Confirm the active drawing name and inspect the intended insertion area before the first write. If the active file contains a rejected prior attempt, ask for a clean drawing or an explicit new offset rather than layering another layout over it.

Tool geometry arguments use metres; text heights use millimetres. Convert user dimensions before calling. Execute live CAD write calls sequentially to avoid state races.

## 2. Tool map

### Baseline calculation and automatic layout

- `calculate_etp_tanks`: calculate the baseline tank schedule and legend entries for standard schemes. Use it as a sanity check even when a custom schedule exists.
- `draw_etp_layout`: calculate and draw a quick whole-plant starting layout from flow. Use `layout_style="ga"`, `label_mode="number"`, and diffusers for an unconstrained concept. Do not use it when a supplied schedule or site boundary must be matched exactly.

### Civil geometry

- `draw_envelope`: draw a common outer boundary plus shared partitions and number-only labels. Put every wall in one authoritative cell's `walls` list to avoid partial-overlap duplication.
- `draw_partition_wall`: add one shared or perimeter wall.
- `draw_single_tank`: create one standalone rectangular tank only.
- `draw_polyline`: create irregular/notched boundaries and simple open routes.
- `draw_circle`: create a circular clarifier or round tank.
- `draw_solid_wall_hatch`: render wall bands with grey fill.
- `draw_hidden_line`: add a covered/hidden wall line.
- `make_walls_hidden`: convert known wall handles under a room or walkway.

### Standard WTT details

- `draw_diffuser_grid`: fill biological clear bounds with cyan diffuser symbols.
- `draw_daf_tank`: add the standard DAF inside the lifting sump.
- `draw_pyramidal_hopper`: detail lamella settlers and sludge thickeners.
- `draw_blower_and_electrical_rooms`: add the centred 7 x 17.5 m service block and 3.5 m electrical strip.
- `draw_walkway_slab`: add 1.2 m concrete walkways, selected sides, and the 1.84 m distribution gap.
- `draw_filtration_room`: cover the RO feed/permeate/pump group.
- `draw_concrete_hatch` and `draw_hatch`: fill rooms, walkways, wall areas, equipment areas, and the evaporator zone.

### Sheet composition

- `draw_sheet_border`: for a free-layout concept, call last after measuring all plan and information-band extents; use 6 columns and 4 rows to match the supplied sheets. Call first only when an approved existing sheet/template is the governing constraint.
- `draw_dimension_linear`: add overall ETP and MEE dimensions.
- `draw_schedule_legend`: add number, description, and volume schedule plus notes.
- `draw_title_block`: add project and revision fields.

### Equipment and inspection

- `insert_block`: insert an equipment symbol only when the exact block name is known to exist.
- `find_entities_near`, `get_entity_info`, and `list_selected_entities`: resolve handles and verify geometry.
- `edit_size_by_handle`, `resize_at_point`, `move_entity_by_handle`, and `edit_polyline_by_handle`: edit existing geometry in place.
- `merge_entities_by_handle`: join compatible existing geometry.
- `delete_entities_by_handle`: delete only positively identified targets.

## 3. Recommended call order

1. Connection check.
2. Tank calculation/audit.
3. Active-drawing and insertion-area check.
4. Envelope, site/access zoning, shared walls, and standalone shapes.
5. Perimeter wall fills, hoppers, DAF, diffusers, blower/electrical rooms, walkways, and filtration room.
6. Hidden-wall conversions and hatches.
7. Confirmed equipment blocks.
8. Dimensions.
9. Schedule/notes and title block.
10. Content-extents check and standard sheet selection.
11. Sheet border last.
12. Representative entity spot-checks and final connection check.

Track every returned handle in a local revision map with the semantic name and bounding box.

Maintain a running union of the plan, dimensions, schedule, notes, and title-block extents. Feed that union to `scripts/etp_ga_solver.py --content-bbox X0 Y0 X1 Y1`; use the returned `sheet_bbox` for `draw_sheet_border` and keep the border call last.

If a live write returns a timeout, 502/504, or transport error, assume it may have drawn partially. Check the connection and inspect the exact target/known handles before retrying. Never blindly repeat a failed write, especially a diffuser grid, hatch, schedule, title block, or sheet border.

## 4. Editing and handles

Use the current selection or inspect a known handle before editing. For a pure resize or move, edit the original entity; never draw a replacement on top.

The inspection and deletion tools primarily expose geometric entities. Text labels are not reliably discoverable/deletable, and internal labels do not automatically follow a rebuilt subdivision. If numbering, labels, or multiple partitions change, draw a complete revised copy at a new offset and identify the superseded copy.

Delete only an explicit list of verified handles. Do not use broad searches or approximate points as deletion authority.

## 5. Current limitations

Be explicit about remaining manual work:

- no guaranteed equipment block library;
- no automatic corporate logo/legal strip;
- no general arbitrary rotated text/stamp tool;
- no DWG open, save, export, or print operation;
- no structural or hydraulic validation;
- no automatic clash/access analysis;
- simple polylines are not a complete process-piping or P&ID engine.

The integration can now produce a strong GA sheet with walls, hatches, walkways, diffusers, hoppers, dimensions, legend, and title block. Do not repeat the obsolete claim that it can create only a bare zoning skeleton.
