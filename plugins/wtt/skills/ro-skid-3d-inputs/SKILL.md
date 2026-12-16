---
name: "ro-skid-3d-inputs"
description: "WTT RO skid AI 3D work: collect the required input fields and enforce the skid design rules (frames, piping, valves, instruments, limits) before and during any RO skid 3D model build."
---

# RO skid AI 3D work - input fields and design rules (WTT)

Source: WTT document "RO SKID AI 3D WORK INPUT FIELDS" (notes 1-27) + notes 28-36 added 04-12-2026 from the
Solid Edge 2026 3D trials + WTT-0774 (09) rules of 12-14 Dec 2026. Piping / instrument build and checks for any RO
type: `ro-skid-piping-layout`. Use this skill FIRST for any RO skid 3D model, then build with `wtt-ro-skid-builder`
(vessels, frames, pumps) and `st-piping-skill` (XpresRoute piping, valves, fasteners).

## 1. Collect the input fields before modelling

Ask only for what is missing; list what was received. Do not start the 3D build without items 1-4 and 6.

| # | Input | Options / notes |
|---|---|---|
| 1 | RO projection sheet upload | IMSDesign / projection PDF: stages, vessels, elements, pressures, flows |
| 2 | P&ID with the SKID LIMIT marked | lines / valves outside the marked area are excluded (see rule P1) |
| 3 | Pump model numbers + CAD models | Grundfos CRN / NB / NK etc.; check model no. = CAD file |
| 4 | Pressure vessel brand (GA default by brand) | PROTEC / PENTAIR / ROPV |
| 5a | Outer (main) frame tube | 80x80x3 / 100x100x3 / 100x100x5 mm |
| 5b | Pressure vessel support frame tube | 50x30x3 / 60x40x3 / 60x40x5 mm |
| 5c | Instrument + pipe support frame tube | 50x30x3 / 50x50x3 / 80x80x3 mm |
| 6 | Skid allowable dimensions (W x H x L) | 2150 x 2150 x 7000 mm (standard) / 2150 x 2550 x 7000 mm (optional) |
| 7 | CAD model uploads (2D or 3D) | pumps, valves (auto globe valve, 3-way pneumatic ball valve) not in the WTT library |

Frame tube sizes were selected from structural analysis, space and welded-frame fabrication (note 1): use only these.

## 2. Skid limits

- L1 Keep the skid within the allowable limits. If exceeded slightly, highlight the changed dimensions; the maximum
  tolerated excess is the allowable + 100 mm only (note 3).
- L2 PI-PT final heights, the common air vent and all stage permeate lines stay inside the skid limits (notes 12c, 26).
- L3 Valve actuator heads never above the frame limits; keep a 100 mm cushion between actuators and frames (note 24).
- L4 All outlet lines leaving the skid: top-facing connections by default, side-facing only when required, properly
  supported by the frames (note 16). Top-facing flanges sit BELOW the frame top: flange face 180 mm under the frame
  top (WTT-0774: 1486 - 180 = z 1306), all at one level, flange welded on the pipe (no stub end) (user 12-12-2026).
- L5 Instruments decide the limits too: PI-PT sets, gauges and couplings count in the length / height check. A PI-PT
  set on a header beyond the vessel ends is turned to a tap that keeps the skid inside the limit (inward over the
  vessel tops, or axial on the header end cap) - never out past the vessel caps (WTT-0774 12-12).

## 3. Piping rules

- P1 Lines in the excluded (marked) area are not routed in the skid; name them by line / valve tag numbers in the
  report and keep their routings away from the skid routings (note 2).
- P2 CIP lines converting from SS316L to PVC-U: stop the SS316L routing at the conversion - skid scope is SS316L /
  SS316 piping only (note 6).
- P3 Line size: if the P&ID reduces DN100 to DN80 but the pump end connection is DN100, do not reduce for a short
  route (note 9).
- P4 Schedule as per P&ID: SCH10 for high-pressure lines, SCH05 where the P&ID says (CIP). A PBFV may be SCH10 one side
  and SCH05 the other. For a short route do not change SCH10 to SCH05 - keep SCH10 (higher pressure limit) (note 10).
- P5 Removability: every routing must be removable from one side and re-assembled; if not, split it with a Victaulic
  coupling sub-assembly. Only flanged and Victaulic joints are assembled / disassembled in the skid (note 13).
- P6 Avoid complex routings and extra elbows; keep pipe lengths short (note 18).
- P7 No tees: branches are direct profile (set-on) connections (note 19).
- P8 No routing crossing close to the pumps or above the pump top - keep routings away (note 21).
- P9 Elbows: SHORT RADIUS only unless long radius is specified for a line (note 28).
- P10 Every 3D route sketch fully constrained: start linked to the nozzle / origin / upstream line, every leg
  parallel to an axis with a driving dimension; check in sketch edit with Relationship Colours ON - all lines black
  (blue = missing dimension or relation) (note 29).
- P11 Main piping assembly split into line sub-assemblies; a continuing line and a 3-way valve centre-port (branch)
  line are separate sub-assemblies LINKED to the upstream line end / valve port - moving the line or valve moves
  them (note 33). All frames and routings keep references so they can be edited after generation (note 27).
- P12 Air vent: if permeate lines need an air vent (high points), use the sampling valve as the air vent at the
  operating position height (note 7).
- P13 No stub ends at flow meters (EMFM between EN PN10(WTT) flanges welded on the pipe, gap = face-to-face + 2 x 2 mm
  gaskets) and at top-facing outlets (flange welded on the pipe) (user 12-12-2026).
- P14 3-way valves: process (feed / reject / permeate) straight through the in-line ports, CIP on the 90 deg branch.
  CIP branches are joined on the skid exactly as the P&ID shows - one connection per tank and duty (feed, return,
  permeate), each branch line set on the connection riser of its partner.
- P15 Nothing in front of the pressure vessel ends (feed and reject side): no pipe, valve or instrument beyond the end
  caps inside the vessels' outline - that space stays free for membrane loading.
- P16 Permeate system on one side inside the frame (S1 side), all stage meters stacked at one station; lines that must
  cross a riser lane are planned before building (the reference way: CIP permeate risers beside the main riser).

## 4. Flanges, gaskets, fasteners

- F1 (WTT) flanges (ASME(WTT), EN(WTT)) are for normal-pressure lines only. High-pressure end connections of valves
  and pumps must match ASME or EN flanges of the right rating: CLASS150, CLASS300, PN10, PN16, PN25, PN40, PN63 (note 14).
- F2 Metallic gaskets only for high-pressure line connections; PBFV in CLASS300 needs metallic gaskets, CLASS150 PBFV
  does not (note 15).
- F3 Pump mounting on the frame: two plain + spring washers with double nut - plain and spring washer on both the
  bolt top side and under the bottom nuts (note 20).
- F4 Fasteners in the model: ONE bolt-set sub-assembly (bolt, two plain washers, nut, mated) in one flange hole, the
  other holes by the pattern option (note 31).

## 5. Valves and instruments

- V1 Every valve and instrument must be reachable for maintenance in the routing (note 8) and properly supported by
  the skid frame for its own weight (note 25), with special support extensions from the skid frames (note 17).
- V2 Each valve / instrument is its own sub-assembly with proper mates (axial, planar face, clocking plane for the
  bolt holes), no rigid sets, nothing grounded except the valve as its base; one-side stub end in the valve assembly
  is enough for all cases (note 30).
- V3 Mate distances are plain editable values (no formulas): the designer edits the mate to move the valve; a line
  shortened below the valve position must be highlighted by the check (note 32).
- V4 PI-PT sets: placed near the pressure vessel inlet / outlet (not near the pumps), as per P&ID; the PI-PT set is
  removed by rotating it in the main assembly - check the removal space so it does not hit pipes (note 12).
  Readable position (user 14-12-2026): on a riser or low run, gauge centre 0.7-1.5 m above the skid base, never
  above the frame top, never beyond the vessel end caps or outside the frame width; follow the reference skid.
- V5 Flow meters of all stages at the same height (bottom to top) for an even reading view (note 22).
- V5a Permeate station (user 14-12-2026): the isolation valves (KGV / gate), the sampling valves and the pressure
  gauges of all stage permeate lines each stand in ONE straight row (same position along the lines), so they read
  as one line; flow meters in one column. Details: `ro-skid-piping-layout` references/instrument-placement.md.
- V6 Panels: space for both panels 600x600x230 mm; panel mounting frame 50x30x3 mm, vertical support 80x80x3 or
  50x50x3 mm (note 23).
- V7 Positions follow the piping: flanges, stub ends, gaskets and bolts are mated to the valve / fitting faces (valve
  group sub-assembly), and a branch line takes its start from the line it joins (link to that line's route or port),
  so moving one line moves the lines connected to it (user 12-12-2026). Mates straight onto XpresRoute pipe faces are
  not stable (the pipe turns sideways on update) - use the valve group and the line links instead.
- V8 After every routing change compare each valve and instrument with the reference model position and the P&ID
  tag list (table: model x/y/z, reference x/y/z, distance, reason).

## 6. Pressure vessel sampling and permeate

- S1 PROTEC: direct DN8 sampling valve. PENTAIR and ROPV: DN25 connection converted to DN8 with the coupling CAD model
  provided (note 11a-b).
- S2 Permeate hose DN25 and hose collar are the same for all brands (note 11c).
- S3 Sampling side and permeate side are opposite: sampling on the feed side -> permeate hose on the reject side, and
  sampling on the reject side -> permeate hose on the feed side (note 11d).

## 7. Frames and pumps

- R1 Frames follow the pressure vessels: frame reference planes linked to the vessel-group variables (column / row
  pitch) - a vessel spacing change moves the frame (note 34).
- R2 Vessel support frames at every vessel row on the saddle positions; member ends trimmed at the joints, no
  overlapping members (note 35).
- R3 Vertical pumps (CRN) upright, pump foot on the frame base; check the pump CAD model matches the pump model number
  before routing (note 36).

## 8. Outputs and reporting

- Keep the assembly split-up as needed for 2D drafting and fabrication (note 5).
- Report: inputs used, skid overall dimensions vs the allowable limit (+ any excess, max +100 mm), excluded lines by
  tag (P1), the list of CAD models still required (note 4: models not in the WTT library), and every rule that could
  not be met with the reason.
- After a build, run the checks: P&ID line-by-line follow-up (every tag and every CIP join), shape-level clash check
  across all groups (face ranges, not only boxes), limits (section 2), clashes, actuator cushion, PI-PT removal space, black sketches,
  mate audit (no rigid sets), and the pump orientation / model match.


## As code (wtt_design package)
This skill is part of the `wtt` plugin. Its rules and scripts are also code in the plugin's `wtt_design`
package; the plugin root is two folders above this SKILL.md (`<plugin>` below).
- `python <plugin>/wtt.py tools --skill ro-skid-3d-inputs` lists this skill's scripts; `python <plugin>/wtt.py run ro-skid-3d-inputs/<script> ...` runs one.
- `python <plugin>/wtt.py rules` prints every WTT design rule with its ID.
- Before a build: save the inputs as JSON (`python <plugin>/wtt.py example inputs` shows the format) and run
  `python <plugin>/wtt.py check-inputs job.json`. Do not build while it prints NOT READY.
- After a build: put the measured values in JSON (`example build`) and run `check-build measured.json`;
  copy its ERROR / WARN lines into the build report. Values (tubes, envelopes, cushions) live in
  `wtt_design/rules/standards.py` - change a rule there and in this SKILL.md together.
