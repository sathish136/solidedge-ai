---
name: "ro-pid-generator"
description: Generate P&IDs for any WTT water or wastewater system - RO, UF, softener, DM, STP (MBBR, SBR, MBR), ETP, ZLD (MEE, ATFD) or a custom train - from project inputs, with auto-sized equipment and instrument lists. Use whenever the user asks for a P&ID, PID, process flow with instruments, or "create diagram from these inputs" for any treatment plant.
---

# WTT P&ID generator

Turns a project's inputs into a complete P&ID sheet - drawing, design basis,
equipment list and instrument list - in one HTML page. Every drawing uses
the same symbols, tag numbering and layout rules, so the team's sheets match.

It is library-driven: equipment types live in `library/units.json`, systems in
`library/systems/*.json`. The team extends it by editing those files; see
`references/team_guide.md`.

## Systems available

| Code | System |
|---|---|
| `RO` | Detailed RO sheet: vessel array, HPP, permeate/reject, CIP (inputs in `references/ro_inputs.md`) |
| `UF` | UF feed tank, strainer, UF skid, permeate tank, backwash/CEB |
| `SOFTENER` | PSF + softener with brine regeneration |
| `DM` | PSF, ACF, SAC, degasser, SBA, mixed bed |
| `STP-MBBR`, `STP-SBR`, `STP-MBR` | Sewage treatment trains + sludge handling |
| `ETP` | Physico-chemical + biological effluent treatment + sludge handling |
| `ETP-MBR-HF` | WTT effluent pre-treatment with a **hollow-fibre MBR** fed straight from the biological tank (no clarifier train); rules in `references/wtt_mbr_hollow_fibre.md` |
| `ZLD` | UF + RO membrane section, MEE + ATFD thermal section |
| custom | Any order of library units, given in the project file |

Run `python3 <skill-dir>/scripts/generate.py x.json out.html` with an unknown
system code to print the live list (it includes systems the team has added).

## Workflow

1. **Collect inputs.** Find the system and capacity (KLD or m³/h) in what the
   user gave (message, enquiry, uploaded project JSON). If the system is unclear
   and the user is present, ask once; otherwise pick the closest and say so.
   Map KLD → `flow_m3d`; operating hours → `hours` (default 20).
2. **Write the project file** in the working directory (never inside the skill
   folder), e.g. `projects/<project>.json`. Copy the closest file from this
   skill's `projects/` as a start. Fields: see `references/project_file.md`.
   Changes to a standard system go in `overrides`, `remove` and
   `insert_after`; a non-standard train goes in `custom_system`.
3. **Generate:**
   ```bash
   python3 <skill-dir>/scripts/generate.py projects/<project>.json out/<project>-PID.html
   ```
   Add `--lib <folder>` for a team library folder the user uploaded
   (it holds its own `units.json` and/or `systems/`).
4. **Check.** If Playwright is available, screenshot `#sheet` and look for
   overlapping labels or a missing unit. Fix by adjusting the project file
   (e.g. a shorter `name`), not by hand-editing the HTML.
5. **Deliver.** Publish the HTML as an artifact so the team can open and share
   it, and send the project JSON so it can be reused for revisions. Reply in 2–3
   lines: system, capacity, anything defaulted, and the limits below if they apply.
6. **Revisions:** edit the project JSON (bump `rev`), regenerate, republish to
   the same artifact.

## WTT standards (read before drawing an ETP or MBR sheet)

- `references/wtt_etp_rules.md` - the pre-treatment (-100) rules confirmed on
  approved WTT sheets: DAF position from the datasheet's DAF feed pump,
  denitrification tank in place of the distribution tank (flow mixers, towers,
  overflow outlet), hoist base on every submersible-pump tank, KGV from DN50
  (GV below), dosing line order, diffuser grid MOC per project, air per
  diffuser, screener width on the sizing flow, velocity line sizing, and the
  sludge thickeners: biological thickener always on the pre-treatment sheet,
  chemical sludge thickener only when opted, small air lines DN25 minimum.
  The belt press dewatering train (screw pumps, static mixer with poly,
  belt press, drain tank with SMP pumps) is drawn **on the pre-treatment
  sheet by default**; a separate sludge handling sheet (-1000 / -1700) only
  when the project opts for it, and then -100 just carries the flag.
- `references/wtt_mbr_hollow_fibre.md` - the hollow-fibre MBR (-900) sheet
  after WTT-1045-900: equipment, valves, instruments, dosing, flows and the
  datasheet mapping. A ceramic / submerged MBR uses the other -900 layout and
  keeps the clarifier train.
- The A3 WTT sheets with title block, equipment and line lists are produced
  by WTT-STUDIO (the team's P&ID artifact); this generator gives the
  library-driven sheet for quick checks and for systems WTT-STUDIO lacks.

## When the user wants a new unit or system

If they ask for equipment the library lacks (e.g. DAF, cooling tower), or want
a new standard system, follow `references/team_guide.md`: add the unit to a
copy of `units.json` or a new system file, test it, and return the updated
library files (or a re-packaged skill) so the whole team gets it. For a
one-off, use `custom_system` in the project file instead.

## Limits - say so when they apply

- Sizing is indicative (HRT, filtration velocity, surface loading, flux, pump
  head from library defaults). Not a process design.
- Recycle lines (RAS, MLR, backwash return) are not drawn; they appear as
  labelled side streams or in the Notes.
- One vessel is drawn per filter step; large flows may need parallel units
  (set `count` in an override to show it in the equipment list).


## As code (wtt_design package)
This skill is part of the `wtt` plugin. Its rules and scripts are also code in the plugin's `wtt_design`
package; the plugin root is two folders above this SKILL.md (`<plugin>` below).
- `python <plugin>/wtt.py tools --skill ro-pid-generator` lists this skill's scripts; `python <plugin>/wtt.py run ro-pid-generator/<script> ...` runs one.
- `python <plugin>/wtt.py rules` prints every WTT design rule with its ID.
