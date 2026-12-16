---
name: "ro-pressure-vessel-generator"
description: "WTT RO pressure vessel generator for Solid Edge 2026: constrained PV parts (ports, saddles, bolts following SADDLE_X), PV data and weights, vessel group assembly and port rules."
---

# RO pressure vessel generator (Solid Edge 2026 = "ST")

## Skill register (show this table, with row numbers, at the end of EVERY chat)

| Row | Skill | Covers |
|---|---|---|
| 1 | st-piping-skill | piping / XpresRoute |
| 2 | ro-pv-frame-builder | PV frame: portal sketches, runners, frames, legs, PV rails, tube selection, rail holes |
| 3 | ro-pressure-vessel-generator (this skill) | PV parts, PV data and the vessel group assembly |
| 4 | ro-skid-3d-inputs | input fields and skid design rules |
| 5 | wtt-ro-skid-builder | skid GUI / engines / project history (orchestration only) |
| 6 | (planned) vessel port configuration | port codes per vessel position, Victaulic sizes |
| 7+ | (new modules are appended here) | |

At the end of every chat: show this table, list the learnings, ASK the user which row each learning goes to, update
only that skill after the user has checked it, and deliver it.

## User rules

1. **Edit, do not recreate:** one master PV part, editable, fully constrained, every feature referenced to its own
   planes / earlier features. A new port requirement = edit the master (variables / features), not a new model.
2. Every sketch / feature constrained, editable and reference-linked. Named feature tree (BODY, PORT_n, SADDLE_n,
   STRAP_n, BOLT_Y<y>_L/R).
3. **Every saddle item follows `SADDLE_X`:** saddle, strap and bolts are sketched on the SADDLE plane (the
   Front-parallel plane `SADDLE_X` drives). Old fault (fixed 08-12-2026): bolts were extrusions on Top-parallel planes
   at a fixed y and stayed at 2600 when `SADDLE_X` became 2575. Now each bolt = one revolve (head + shank + nut, M8)
   on the saddle plane (`skid\pv_bolts_fix.py`). Test: `SADDLE_X` 2575 -> 2500 -> 2575, the bolts follow.
4. **Every sketch fully constrained to the part's own planes:** H/V on every line, a length dim on every line, two
   construction lines tying the axis to the projected reference planes (`skid\pv_sketch_constrain.py`
   `constrain_revolve(part, feature, planes)`): bolts 114.5 from Right (x = 0) and 156.3 from Top; side ports 3137
   (port_cc / 2) from Front and 149 (port face) from Top. API: profile dims take MODEL coordinates
   (`profile.Convert2DCoordinate`); `AddDistanceBetweenObjects` to a projected plane measures along that projection,
   so use construction lines + `AddLength`; the colinear relation is `AddColinear`.
5. **Edit, never regenerate:** change a port / bolt by editing or replacing that FEATURE in the existing part; the part
   file, its occurrences and references to it stay. Replacing a feature still breaks references made to IT
   (08-12-2026: the frame's two 200 mm portal dimensions lost their vessel reference after port / bolt features of the
   bottom vessel were replaced; re-made to the bell rim). Frame / skid references go to the vessel BODY (bell rim) or
   the saddle bolts, never to ports; before replacing a feature, check who references it.
6. **Colours really applied:** apply per face `feature.Faces(1).Item(k).Style = style` (feature style override failed
   silently). Saddle = PROTEC SADDLE PU (dark), straps and bolts = SS316 BRIGHT, body = PROTEC FRP SHELL.
7. **Vessel-to-vessel ports: the two facing ports must be the SAME size** (one Victaulic coupling joins them). Check
   after every build: port ODs of facing ports (same column, faces ~3 mm apart) must match.
8. Never copy designer reference models; read them read-only and close with `Close(False)`.
9. **Simple and editable (user 08-12-2026): geometric relations first, dimensions only for real sizes; pattern and
   mirror features instead of repeated features.** Generator = `skid\pv_part3.py <3D MODEL> <psi> <code> ...` (copy in `scripts/`)
   (13 features for a 4-port vessel instead of 21, ~12 s per part):
   - BODY revolve: H/V, EQUAL feed / reject twins (bells, cones, recesses), lengths only on the feed half + both
     permeate bosses + axis; axis PointOn Right, one construction line to Front (15 dims).
   - Ports: master port + bore only; the twin = MIRROR (Top for 1/3, 5/7; Front for 1/5, 2/6, 3/7, 4/8; Right for
     2/4, 6/8) when the letters match (`split_code`). Port sketch: sizes + 2 anchors (7 dims), groove flanks EQUAL.
   - ONE saddle + strap + bolt on the Front plane (centre station): sketches SYMMETRIC about a construction centre line
     (`AddSymmetric(axis_line, a, b)` - a projected plane is refused as the axis), arcs CONCENTRIC / TANGENT, centre
     on the axis level; saddle 6 dims (R, base, wing h, wing l, horn, 121 centre line), strap 5 (2 R, lug).
     2nd bolt = MIRROR about Right. End stations = rectangular PATTERN on Top (Y count 2, spacing = SADDLE_X, one
     value to edit) + MIRROR of the pattern about Front.
   - Pattern / mirror copies do not inherit face styles: style their faces by size (saddle faces are SADDLE_L 51
     along y -> PROTEC SADDLE PU, the rest SS316 BRIGHT).
   - Check after every part: all feature status OK, every profile dimension driving, screenshot with profiles
     visible -> all sketch lines BLACK (blue = not fully constrained).

## PV data (source PROTEC datasheet `se_vessel.PROTEC`, `pv_spec_<psi>.json`)

| Item | 450 psi 8" x 6E (PRO-8-450-SP, dwg 105973) |
|---|---|
| Overall length L | 6572 mm |
| Port centre distance | 6274 mm |
| Body OD | 211.5 mm (bore 8.0" = 203.2 mm) |
| Bell (end) OD | 262 mm - use **265 mm** for clearances |
| Port face offset | 149 mm |
| Saddle seat below the vessel centre | 121 mm |
| Saddle positions `SADDLE_X` | -2575 / 0 / +2575 mm (was 2600; moved to the rail centres 08-12-2026) |
| Shell mass | 75 kg |
| Membranes | 6 x ~16 kg (8" 400 ft2, wet) |
| Water (full bore x element length) | ~207 kg |
| **Operating weight per vessel** | **~378 kg = 3.71 kN** |
| Saddle reactions (3 saddles) | centre 62.5 % = 2.32 kN, feed / reject 18.75 % = 0.70 kN |
| Saddle bolts | M8, 114.5 from the vessel centre (frame holes 10 mm) |

Other PSI classes (se_vessel.PROTEC; saddle 121 / 260 wide / bolts 114.5 the same for all):
| | 600 psi (PRO-8-600-SP, 105974) | 1000 psi (BPV-8-1000-SP, 105971) |
|---|---|---|
| L / port cc | 6580 / 6274 | 6645 / 6274 |
| Body / bell OD | 214 / 265 | 220 / 283 |
| Port face offset | 152 | 162 |
| Shell kg | 99 | 131 |
Minimum vessel pitch (user 08-12-2026): bell OD + 7 (1000 psi: 290); row pitch also >= seat 121 + rail + bell/2 + 5.

## Port codes

`PORTS:ORIENT` (e.g. `1F3F5D7D:A`): F/E/D = DN65 / DN50 / DN40 grooved ports. Port numbers (Protec drawing, user
08-12-2026): **feed end 1 bottom, 2 left, 3 top, 4 right; reject end 5 bottom, 6 (same side as 2), 7 top, 8 (same
side as 4)**. A = ports up/down, B = turned over, D = ports to the panel side, T = turned about the axis.
Preferred now: build every part in its final orientation (orient A, no rotation) with the real port numbers.
WTT-TEST-903 (end views from the user): ST-2 600 psi 1E3E5D7D / 3E7D (series end), ST-3 1000 psi 2D6D (panel side),
ST-4 1000 psi 1D5D; feed end view = panel on the left, reject end view = mirror.

## Column order of the part types (found 08-12-2026)

- B = turned over, ports point UP -> **bottom** vessel of a column; A -> middle; T (E/D swapped, built in the A frame)
  -> **top** vessel.
- WTT-TEST-902 placed T at the bottom and B at the top: reject ports DN50 met DN40 and the top ports pointed to
  nothing. Fixed by editing the port features: bottom file `PV_450PSI_1F3F5E7D_T.par` now 5E down / 7D up, top file
  `PV_450PSI_1F5D_B.par` now 3F7D (ports down). Names no longer describe the ports - rename with the port skill.

## Vessel group assembly (designer method, user 04-12-2026)

- **First vessel GROUNDED; every other vessel MATED to its neighbour** by 3 planar relations with plain driving
  offsets: column pitch (X), 0 (Y), row pitch (Z). No group planes, no formulas.
- Build: `Occurrences.AddWithMatrix(part, rotation + position)`, delete auto relations, ground V(1,1), then
  `pipeapi.valve_assembly.mate(...)`. Reference build: `TEST-RO-FRAME-B\build_test_c.py` -> TEST-RO-FRAME-C.
- `SADDLE_X` edit: open the part, `Variables` item `SADDLE_X` -> `Formula = "2575"`, Save, update the group and the
  group assembly (keep the frame saddle planes and `SADDLE_X` consistent).

## Pending

- Port-configuration skill (separate row): port codes per vessel position; the skid skill gets the port details.
- Rename the two test parts to their real port codes (occurrence Replace keeps the relations).
- Done 08-12-2026: pv_part3 (geometric, pattern / mirror) and 600 / 1000 psi rows. Next: 450 / 1500 psi parts with
  pv_part3; SADDLE_X edit test on the pattern spacing.

## Scripts (copies of the PC scripts, 08-12-2026; live copies in `Documents\api\skid` and the test folders)

| File | Use |
|---|---|
| `scripts/pv_part3.py` | vessel part generator (geometric relations, mirror / pattern) - use this |
| `scripts/pv_part2.py` | helpers imported by pv_part3 (projected planes, anchors, constrained loops); older all-dimension generator |
| `scripts/build_test_d.py` | pv_spec json, vessel group (ground + planar mates), empty frame group, group assembly - WTT-TEST-903 layout |

Needs on the PC: `skid\pv_vessel.py`, `skid\pv_part.py`, `wtt-ro-design\scripts\se_vessel.py`, `se_common.py`,
`pipeapi` (valve_assembly, pump_route), `ro_skid_build06.py`. Run detached (WMI `Win32_Process.Create`), poll the log.
WTT-TEST-903: `pv_part3.py "<3D MODEL>" 600 1E3E5D7D 600 3E7D 1000 2D6D 1000 1D5D`, then `build_test_d.py`.


## As code (wtt_design package)
This skill is part of the `wtt` plugin. Its rules and scripts are also code in the plugin's `wtt_design`
package; the plugin root is two folders above this SKILL.md (`<plugin>` below).
- `python <plugin>/wtt.py tools --skill ro-pressure-vessel-generator` lists this skill's scripts; `python <plugin>/wtt.py run ro-pressure-vessel-generator/<script> ...` runs one.
- `python <plugin>/wtt.py rules` prints every WTT design rule with its ID.
- Facing-port size (PV7) is checked by `check-build` (facing_ports).
