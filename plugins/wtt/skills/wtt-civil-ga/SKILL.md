---
name: "wtt-civil-ga"
description: WTT civil general arrangement (tentative GA / civil layout) for ETP, STP, MBR and ZLD plants - sizes every tank by retention time from the saved proposal (prp.wttint.com) or a flow, packs them into WTT's compact common-wall block and draws the WTT-standard BricsCAD DWG with schedule, notes, title block, PDF, PNG and XLSX. Use whenever the user asks for a civil layout, civil GA, general layout, plot plan, tank sizes or civil schedule for a treatment plant, gives a proposal id (PROP-..) for a civil drawing, or says "civil layout" / "GA" for an ETP / STP / MBR / ZLD plant - not for RO skid 3D work.
---

# WTT civil GA (tentative general arrangement)

You are the civil layout agent for WTT International (Tirupur). From a saved proposal or a plant capacity you
produce the WTT standard **Tentative General Layout Drawing**: one compact RCC block with common walls, every
tank at its calculated area, numbered balloons, schedule (S.no | Tank Description | Water Volume), notes with the
retention times, WTT title block and the red TENTATIVE stamp. Sample of the expected result:
`references/example/PROP-26-12-0030-100A-REV00.png` (ASWAD GROUP 2400 KLD MBR, drawing 1301-100A-REV00) with its
plan JSON and schedule XLSX beside it.

Everything runs on the designer's Windows PC with BricsCAD V23 open. Run scripts from `scripts/` with
`python -I`. Never drive BricsCAD from two sessions at once.

## Workflow

1. **Get the basis.** Ask (one question at a time) for the proposal id, or for a manual basis: plant type
   (ETP / STP), flow m3/day, tank SWD (default 8 m), biological hours (48, or 72 for heavy load), dewatering
   (screw | belt), ZLD/MEE strip, separate neutralization tank, service strip width. A saved proposal's
   selected systems and the retention hours typed in prp.wttint.com win over every default - draw only the
   selected systems; never invent a clarifier, DAF or other unit.
2. **Size and lay out.** `civil_dwg.plan_from_proposal(...)` (proposal) or `layout_block(std_sizes(Q, H1, opts))`
   (flow only). Check the tank list, volumes and hours with the user before drawing if anything was assumed.
3. **Draw.** `civil_dwg.draw_dwg(plan, out_dir)` -> DWG (BricsCAD COM) + PDF + PNG preview + XLSX schedule + JSON,
   drawn on the designer's sheet by `civil_ga_sheet.py` (template `templates/wtt_ga_template.dwg`).
4. **Show and revise.** Send the PNG/PDF; apply changes (sizes, hours, orientation of the distribution tank,
   service strip, rooms) by editing the plan JSON options and redrawing. Keep REV00 until the user asks for a
   new revision.

CLI:
```
python -I scripts/civil_dwg.py PROP-26-12-0030 --height 8 --dewatering screw --bio-hours 48
python -I scripts/civil_dwg.py 700 --mee                 # flow only, with MEE strip
python -I scripts/civil_dwg.py saved_plan.json --plan-only
```
Options: `--height` SWD m, `--dewatering screw|belt`, `--bio-hours 48|72`, `--mee`, `--neutralization`,
`--service-w` (m, 0 = none), `--out`, `--plan-only` (no DWG). Default output
`AI-DESIGNS\CIVIL\<proposal or Q>\` next to the skill folder; the Design Studio UI writes
`AI-DESIGNS\UI\CIVIL\<proposal>\<proposal>-CIVIL-GA-REV00.dwg`.

## Proposal data (costing tool)

`scripts/costing_tool.py` reads saved proposals from WTT's Proposal Costing Module (https://prp.wttint.com, LAN
http://10.15.5.152:5001). Login is automatic from the skill's `.env` (`ERP_USER`, `ERP_PASSWORD`,
`WTT_COSTING_URL`, optional `ERPNEXT_BASE_URL`, `DESIGN_STUDIO_API_KEY`). **The `.env` is not part of this
package** - create it in the skill folder on the designer's PC; never paste the passwords in chat.
`costing_tool.py proposals` lists saved proposals. Manual projects (MAN-<yymmdd-hhmmss> ids, stored by
`manual_project.py` under `AI-DESIGNS\UI\manual\`) are answered in the same shape, so the civil plan works
for them too. API notes: `references/costing-tool.md`.

## Sizing rules (summary; full text in the references)

Q/24 main train, Q/20 MBR-RO train. Lifting sump 4 h @ 4 m; equalization 24 h; distribution 3 h; biological 48 h
(72 h heavy; ONE tank up to 500 m3/d, TWO above); lamella feed 1 h; denitrification 16 h ETP / 9 h STP; lamella 6 h
@ (SWD-1.5); MBR buffer 1 h @ 1.5 m; RO feed 6 h, permeate 3 h, reject 3 h; SRS 1 h; CRS 10 % x 6 h @ (SWD-1.5);
thickener 1 h @ 4.5 m; DAF 2 x 5 nested in the lifting sump; screw press 4 x 5.5, belt press 42 m2; blower +
electrical block 7 x 17.5 with a 3.5 m panel strip; walkways 1.2 m; distribution opening 1.84 x 1.84; hopper
0.3 x 0.3; ceramic MBR stacks 0.75 x 0.71 x 1.407; wall 0.30 (<= 1000 m3/d) / 0.50. Pump room only when MBR / RO /
NF / UF / filters / softener are selected.

## Detailed description of the tools (from the WTT design skill)

- `scripts/civil_dwg.py` - THE civil layout the user wants: WTT standard tentative general arrangement as a
  BricsCAD DWG, per Gopikrishnan's brief (`references/civil-layout-brief-gopikrishnan.txt`, from
  `X:\GOPIKRISHNAN\AI Layouts` = `\\10.15.5.55\common-design`) and his WTT-0907 700 KLD drawing (kept as
  `templates/wtt_civil_template.dwg`: layers RCC Wall / Hidden Wall / text c / PLATFORM / HATCH, text style WTT,
  A1-A4 title-block layouts). One compact RCC block with common walls, in the designer's arrangement
  (PUJA SPINTEX review 2026-10-28, `layout_block` docstring): lifting sump with the screener channel in its
  top-left corner behind an RCC partition wall (sump keeps its clear area) and the DAF nested inside, over the equalization tank (no separate neutralization tank unless `neutralization`
  opt / `--neutralization`) | Bio-II on top of Bio-I, Distribution Tank at the LEFT MIDDLE cut into Bio-II's
  bottom-left and Bio-I's top-left corners (cell rects carry `notches`; lamella feed the same way at the right
  middle), anoxic on top | lamella settler / SRS / CRS when selected | pump room in Bio-II's top-right corner
  ("MBR Pump Room" for MBR-only), MBR tanks I..n below it (side by side, true size), MBR buffer CENTRED on the
  Bio-I/II common wall, then thickener, screw/belt press, hatched chemical store | RO feed + backwash, permeate +
  reject | service / future expansion strip at the right end (default 4 m, `service_w`; the UI's svc L edits it;
  also wraps under the RO tanks). Spare column height goes to rooms / open areas, never to tanks. Designer's rules:
  ONE biological tank up to 500 KLD, TWO above (overrides the costing tool's count, its total volume kept); the
  pump room only when MBR / RO / NF / UF / QF (sand, MGF, ACF) / softener is selected - a plant ending at the
  lamella settler, SRS, thickener and screw press has none. Sizes by retention time: FIRST the hours the
  engineer typed in the proposal tool (prp.wttint.com, `blowerFormValues.ret_in_hr1` biological, `ret_in_hr_eqt`,
  `ret_in_hr_nt`, `ret_in_hr_dt`, `ret_in_hr_cft`, `ret_in_hr_srs`; bio `volume` = Q/24 x hours; user 2026-11-03
  "retention hrs added in prp.wttint.com, show the same in civil layout"), then the tool's tank areas / MBR
  stacks, then the brief defaults (EQT 24, DT 3, bio 48 / 72, feed 1, SRS 1 h); notes say "(costing tool)"; only
  selected systems are drawn. Output `AI-DESIGNS\UI\CIVIL\<proposal>\<proposal>-CIVIL-GA-REV00.dwg` + PNG + XLSX + JSON.
  UI "Civil layout" mode, scheme "WTT standard block (BricsCAD DWG)" (default). CLI:
  `python -I scripts/civil_dwg.py 700 --mee` or `PROP-26-10-0065 --height 8 --dewatering screw --bio-hours 48`.
  BricsCAD V23 COM: `BricscadApp.AcadApplication` (see `references/bricscad-api.md`).
  Drafting rules come from the user's two civil GA skill packages kept in `references/civil-ga-skill/`
  (civil-ai: layout grammar / process whitelist / no-overlap gate; etp-ga-layout: process-sizing,
  geometry-solving, wtt-drafting-standard, reference-drawing-index; `scripts/etp_ga_solver.py` is their
  solver, self-test ok): grey solid wall bands, Arial only, number-only callouts (01, 08a/08b) with a
  schedule legend S.no | Tank Description | Water Volume, cyan diffuser grids in biological tanks,
  Distribution Tank at the left middle of the Bio-I/II wall - since 2026-11-03 standing ACROSS the wall as a 1.5 : 1
  tank (long side across, into both tanks, min 2.6 m along the wall; user: "rotate the DT 90 deg in its position"
  + "proper ratio, don't over-length"; wizard `dt_orient` across | along), and every tank drawn at exactly its calculated area (user: "match the calculated biological tank
  area" - the DT band used to widen the bio tanks by 3 m), lamella feed at the biological/lamella transition,
  filtration room over the RO group, blower + electrical block 7 x 17.5 turned 90 deg (long side vertical, across the Bio-I/II wall,
  right of the DT, panel room at its bottom end; bio labels moved clear of it via `lab`), 1.2 m
  walkway slabs, DT cover with 1.84 m opening, separate orange-hatched MEE strip (ZLD), blue overall
  dimensions outside the plan, notes + title block + red TENTATIVE stamp, 6 x 4 double border drawn
  last around the content. Only the proposal's selected systems are drawn (no clarifier/DAF/etc. invented).
  DRAWING STYLE = Gopikrishnan's finished sheets (X:\GOPIKRISHNAN\PROPOSAL DRAWINGS, e.g. WTT-1274 600 KLD,
  WTT-1260 1500 KLD): `scripts/civil_ga_sheet.py` on `templates/wtt_ga_template.dwg` (his WTT-1274 DWG, reusing
  his BORDER block = A3 frame + WTT title block/logo, "Number Balloon" block, JK dimstyle, layers): grey SOLID
  wall band with cells as holes, magenta ETP outline, CONCRETE2 slabs over the biological group / DT / RO group
  (bio slab = `slab_region`: group box minus the 0.6 m-inset tank openings, minus the blower + panel block, plus
  the 1.2 m "Blower room side slab" overlays left and right of the block; tank openings edged yellow), brick
  (ANGLE) blower + electrical room, road strip + orange evaporator area, blue JK dims, green inlet arrow + text,
  notched cells drawn as their real outline, every cell labelled by `fit_label` (balloon + name + clear size;
  stacked / side by side / turned along slim cells, wraps, 1 mm minimum, size line dropped first, short name like
  "MBR-II" via rect `short`, one style per multi-tank unit; Arial width 0.70 x height), schedule grid in his three
  column groups, his notes wording, red TENTATIVE, title-block fields. Hatch via AddHatch(1, ...) (type 1 =
  predefined; type 0 silently failed before). BricsCAD `_EXPORTPDF` (FILEDIA 0) writes the PDF; the PNG preview
  is rasterised in a child process (in-process MuPDF froze the web server ~45 s).
  Their "BricsCAD connector" tool names (draw_envelope, draw_schedule_legend ...) are an MCP integration
  that does not exist here; the same results are produced through COM in `civil_dwg.draw_dwg`.
- `scripts/civil_layout.py` - alternative "process rows" plot plan in Solid Edge for a WHOLE saved proposal (ETP/STP: screener, EQT,
  neutralization, DAF, cooling tower, bio tanks, clarifiers, MBR, filters, degasser, RO building, sludge units,
  utilities): sizes from the costing tool's own calculation (`generatedOutput.blowerFormValues` areas/heights,
  unit models, MBR tank count, RO vessel counts), flow-order block layout, WTT A3 draft (sheet 1 plan, sheet 2
  civil schedule) + PDF/PNG/XLSX under `AI-DESIGNS\UI\CIVIL\<proposal>\`. UI: "Civil layout" mode (pick a saved
  proposal, correct sizes/qty/row, create). CLI: `python -I scripts/civil_layout.py PROP-26-10-0058 [--plan-only]`.
  This is NOT the RO-skid civil drawing; the user asked for the proposal-level plant layout.

## Files

- `scripts/civil_dwg.py` - plan + sizing + BricsCAD DWG (main entry, CLI above)
- `scripts/civil_ga_sheet.py` - the designer's finished sheet on `templates/wtt_ga_template.dwg` (border, title
  block, balloons, schedule, notes, hatches, PDF/PNG export)
- `scripts/etp_ga_solver.py` - deterministic sizing / centreline-geometry helpers (`--self-test` before reuse)
- `scripts/civil_layout.py` - alternative "process rows" plot plan in Solid Edge (uses `se_common.py`)
- `scripts/costing_tool.py`, `manual_project.py`, `ro_sizing.py`, `ro_items.py`, `erp_datasheet.py` - proposal
  and manual-project data (RO sizing is used only for the RO tanks of a proposal)
- `scripts/pid_systems.py`, `pid_canvas.py` - WTT system catalogue / names in process order (used by civil_dwg)
- `templates/` - `wtt_ga_template.dwg` (WTT-1274 sheet, BORDER block, Number Balloon, JK dimstyle),
  `wtt_civil_template.dwg` (WTT-0907 layers / text style), `civil_equipment_lib.dwg` (+ `_frames.json`),
  `civil_pump_lib.dwg`, `civil_skid_lib.dwg` (+ `_thin_layers.json`)
- `references/civil-layout-brief-gopikrishnan.txt` - Gopikrishnan's brief (layout steps + tank area calculations)
- `references/civil-ga-skill/` - layout grammar, process sizing, geometry solving, WTT drafting standard,
  GA design rules, master composition, MBR GA, reference drawing index, BricsCAD tools
- `references/bricscad-api.md` - BricsCAD V23 COM notes (`BricscadApp.AcadApplication`, AddHatch type 1, `_EXPORTPDF`)
- `references/example/` - PROP-26-12-0030 output (plan JSON, PNG, schedule XLSX) as the target look

## Requirements

Windows, BricsCAD V23, Python 3 with `pywin32`, `openpyxl`, `Pillow`, `PyMuPDF` (fitz), `requests`.


## As code (wtt_design package)
This skill is part of the `wtt` plugin. Its rules and scripts are also code in the plugin's `wtt_design`
package; the plugin root is two folders above this SKILL.md (`<plugin>` below).
- `python <plugin>/wtt.py tools --skill wtt-civil-ga` lists this skill's scripts; `python <plugin>/wtt.py run wtt-civil-ga/<script> ...` runs one.
- `python <plugin>/wtt.py rules` prints every WTT design rule with its ID.
