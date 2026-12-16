---
name: "wtt-ro-skid-builder"
description: "WTT RO skid 3D builder for Solid Edge 2026 (ST): skid GUI/exe, engines, API, build rules, WTT-0774 project history and 3-designer workflow. Use for any RO skid model, vessel, frame or piping work."
---

# WTT RO skid builder (editable model method)

Built on WTT-0774 GM GREENTECH main RO 2 MLD (03/04-12-2026). Solid Edge 2026 = "ST".

## Using this skill from Claude chat (not Claude Code)
- Solid Edge is reached through the `solidedge` MCP tools on the PC (desktop-b6pfb92). For anything the dedicated tools
  do not cover use `run_python` (names: app, doc, win32com, pythoncom; API units metres / radians).
- The device file tools refuse UNC paths (`\\10.15.5.57\...`) and `~\.claude`; read the server share and local
  skill files with plain Python (`os.scandir`, `open`) inside `run_python`. Never `os.walk` the whole AI WORKS folder
  in one call (times out after 140 s) - list one level, then the folders that matter.
- A long build (complete skid, ro_skid_build06) must be launched detached from `run_python` via PowerShell
  (`python -I -u <script> <job.json> *> <log>`) and followed through its log, never run inline.
- Do NOT start a 3D build unless the user clearly asks to create the model now. "Update the skill / memory" means
  update this skill only.

## Rules (from the user - always follow)
1. **Never copy model files** from a reference project. Reference assemblies are opened READ-ONLY only to read
   values (positions, sections) and closed with `Close(False)`. Everything is created new with the skills.
2. The model must be **editable**: named reference planes, plane distances driven by named variables, parts held by
   relations (not grounded), 3D sketches for frames/routes. A designer changes a variable -> the model follows.
3. **Frames follow the vessels**: frame sketch planes are formulas of the vessel-group variables (inter-file links,
   `Variables.CopyToClipboard` in the vessel group -> `AddFromClipboard` in the frame group). Vessel moves -> frame moves.
4. Frames and pipe routing are done the **GUI way** (native Solid Edge features driven live, visible) - never hidden.
5. Do not stop for questions once the inputs are given; run the build through and report.
6. Python that touches the server share runs from **PowerShell** (`python -I ...`); never quit the user's Solid Edge.

## The GUI (what designers use)
Desktop shortcut **"WTT RO Skid Builder"** -> `Documents\api\skid\WTT RO Skid Builder.exe` (thin launcher built from
`ro_skid_launcher.py`: starts `ro_skid_gui.py` next to it in the installed pythonw, so script updates need no new exe;
PyInstaller of the full GUI fails on Python 3.10.0 - dis.py IndexError - so keep the launcher design).
Two ways to build, same window:
- **Tab 5 COMPLETE SKID** (normal for a new project): the complete skid by the wtt-ro-design pipeline
  (`ro_full_skid.py`): A requirement (text / IMSDesign PDF / costing proposal no) + project, client, KLD, feed, TDS,
  recovery, hours -> **1. SIZE IT** (basis + stage table) -> B stage table (vessels, elements, PSI, booster pump per stage;
  "keep my stage table" stops SIZE IT overwriting it) -> C1-C5 **all** options of the web UI "3D options" panel
  (layout/frame, piping, instruments/permeate, supports, scope/checks) -> D outputs (GA+PDF, STEP, MR, folder; default
  `<tab 1 folder>\COMPLETE SKID`) -> **2. CREATE COMPLETE SKID**: se_build.py -> ro_train_piping.py builds vessels, frames,
  HPP + boosters, CF, feed pumps, dosing, CIP, all routed piping with library fittings and every instrument, then STEP,
  GA, bom.json, build_report.md, instrument check, MR. Job saved to `<out>\INPUT FIELDS\complete_skid_inputs.json`.
  Command line: `python -I ro_full_skid.py job.json [--size-only]` (prints DESIGN, BASIS, RESULT lines).
  Preview (indicative): end view = vessel rack by stage, plan view = rack + HPP bay + boosters + feed group + CIP + outlets.
- **Tabs 1-4**: the editable (06) vessel model with planes / variables / relations + pumps + instruments (below).
- **AI assistant** (box under the preview, `ro_skid_ai.py`, Claude API): type a correction in plain words (Tamil-English
  is fine: "stage 2 one more vessel", "cip venam", "HPP-C301 300 mm +y") -> Claude returns corrected fields + explanation
  -> a dialog lists every change -> OK applies it. Works on tab 5 (kind "complete") and tabs 1-4 (kind "editable").
  **Explain last error** sends the log tail -> cause + fix. Key: `ANTHROPIC_API_KEY=` (+ optional `WTT_AI_MODEL=`,
  default claude-opus-5-5) in `Documents\api\skid\.env` on **each PC** - never on the share, in code, memory or chat.
  Opus 5.5 rejects a forced tool_choice -> use auto + text fallback.
Left = 4 tabs of fields, right = live **preview** (End / Side / Plan view radio buttons). Hover an item for its
details, click it to jump to its fields. Red = clash (vessels overlapping, pump inside the vessel rack).
Header buttons: *Example: WTT-0774 2 MLD*, *New blank*, *Open inputs*, *Save inputs*.
1. **Project**: project no (WTT-xxxx), skid no (300), elements per vessel (6), output folder (the AI WORKS model
   folder; the model goes to `<folder>\3D MODEL`, inputs saved to `<folder>\INPUT FIELDS\ro_skid_inputs.json`).
2. **Vessel layout**:
   - *Groups* (one sub-assembly each): code (01, 02..), name, column pitch mm, column direction
     (-1 = columns go -x), offset x/y/z mm of the group in TOP.
   - *Columns / runs* (vessels stacked in one column): group, stage (S1/S2/S3), PSI (450/600/1000), column no,
     start z mm, count, pitch mm (+ up / - down), first / middle / last vessel code.
     Code = `PORTS:ORIENT`, e.g. `1F3F5D7D:A`. A = ports up/down, B = turned over, D = ports to panel side,
     T = turned about the axis (E/D swapped, stage-1 top vessels).
3. **Pumps & instruments** (parts come from the existing skills' libraries, never drawn new):
   - *Pumps*: tag, model (16 Grundfos CRN / NB / NK models = `ro_train_piping.PUMPS` of wtt-ro-design),
     X/Y/Z mm (pump part origin in skid coordinates), rotation 0/90/180/270 about vertical, service text.
   - *Instruments*: tag, type (PI/PT 0-6 / 0-16 / 0-25 / 0-40 bar sets, EMFM, pH sensor, rotameter from the
     WTT-SE NEW LIBRARY), DN (EMFM only: `EMFM-DN{dn}-EN-PN10(PTFE-L).par`), X/Y/Z mm, direction
     (up, down, +x, -x, +y, -y, flow along x / y / vertical).
   - Add / Duplicate (+500 mm in y) / Delete. Tags must be unique.
4. **Create model**: summary, tick Vessel parts / Vessel groups / Skid structure / **Pumps & instruments**;
   *Rebuild existing groups* deletes and recreates them. Press **CREATE** - one click, Solid Edge builds live,
   progress bar + log. *Mode* card: tick **Start the optional API server** (stops when the window closes).

## Optional API (`ro_skid_api.py`, for other tools / scripts - the GUI stays the normal way)
`python -I ro_skid_api.py [--port 8771]` or the GUI tick box. Local only (127.0.0.1:8771), JSON:
`GET /api/health`, `GET /api/catalog` (pump models, instrument types, EMFM DNs, directions), `GET /api/example`
(WTT-0774 inputs), `POST /api/build {inputs}` -> `{job}`, `GET /api/job/<id>` -> state + log.
Complete skid: `GET /api/full/example`, `POST /api/full/size {job}`, `POST /api/full/build {job}` (same job JSON as tab 5).
AI: `POST /api/ai {kind, instruction, inputs, log?}` -> `{explanation, inputs, changes, warnings}`. One build at a time
(409 when busy - one Solid Edge). Python without a server: `import ro_skid_build06 as B; B.build(inputs)`.
Inputs = the same JSON as *Save inputs*: project, skid, root, elements, rebuild, steps, groups, runs, pumps, instruments.

## What the engine builds (`ro_skid_build06.py <inputs.json>`)
- `pv_spec_<psi>.json` from `se_vessel.PROTEC` (Protec datasheet: L, port cc, body, bell, port face, kg).
- Vessel parts `PARTS\PV_<psi>PSI_<ports>_<orient>.par` by `pv_part.make_part` (vessel + 3 saddles + straps + bolts).
- Vessel group `<PRJ>-<SKID>-<g>-01-00.asm` by `vessel_group06.py`: planes `COL_n`, `<stage>_C<col>_R<n>`;
  variables `COL_PITCH`, `<stage>_PITCH`, `<stage>_START` (mm) drive the plane distances; each vessel = 3 planar
  relations (part Front -> group Front, part Right/Top -> its COL / ROW plane by the target matrix).
- `<PRJ>-<SKID>-<g>-00-00.asm` holds the vessel group; TOP `<PRJ>-<SKID>-00-00-00.asm` holds each group by 3 planar
  relations with the offsets (editable, nothing grounded).
- Equipment step: `<PRJ>-<SKID>-21-00-00.asm` PUMPS and `-22-00-00.asm` INSTRUMENTS, placed in TOP at the origin.
  Per item: planes + variables `<TAG>_X / _Y / _Z` (mm), the library part held by 3 planar relations (editable: change
  the variable, the pump moves). Catalog + matrices in `ro_skid_catalog.py` (pump list parsed from `ro_train_piping.py`
  by ast, so nothing of that builder runs). The group is saved after every item.
WTT-0774 test: 7 parts + 27 vessels + structure in ~3 min, all OK; 3 pumps + 3 instruments OK (test skid 301).

## GUI driver = default build method (user 04-12-2026: COM had complaints, XpresRoute options missing)
`Documents\api\skid\se_gui_driver.py` drives ST like Selenium (pywinauto UIA + real mouse/keyboard); COM only reads.
- **Safety**: `guard()` before every input - Solid Edge must own the foreground window (AttachThreadInput +
  SetForegroundWindow, checked) else it waits / raises; a hand-moved mouse raises UserInterrupt. (A probe without the
  check typed into VS Code.) The PC must be left alone during a GUI build.
- **Command** (`command(query, entry)`): search box = UIA Edit "RichEdit Control" in xtpBarTop; clear it with UIA
  `iface_value.SetValue("")` (Backspace / Ctrl+A / End are ignored); type only the FIRST word (a space closes the list);
  drop-down = window class "Auto-Suggest Dropdown" with named ListItems -> click -> "Command Finder" (#32770) lists
  Hyperlinks "Name - description" -> click the entry (skip "...disabled..."). Finder fills slowly: poll up to 15 s.
- **Prompt** (`status()`): PromptBar = UIA Document class RICHEDIT50W (COM StatusBar and the XTPStatusBar window text
  are empty). Every step waits for the expected prompt text.
- **COM during a command** fails (CO_E_OBJNOTCONNECTED) - compute screen points (View.TransformModelToDC) BEFORE
  starting the command; never call DoIdle in wait loops.
- **Picks**: reference planes are picked on their BORDER, not inside; PathFinder click on a plane only toggles it.
  `find_edge()` walks the model line on a screenshot ~1 px per step (light grey lines: luminance < 215).
- **PathFinder**: floating "PathFinder" window, SysTreeView32 TreeItems by name (`pathfinder(...)`), click on the name.
- Tested: Parallel Plane from Top, 400 mm, side pick -> "Plane 1" + driving dimension 400 mm (`parallel_plane()`).

## Gotchas (learnt the hard way)
- `Variables.Add(name, value, 1)`: the value string is read in **mm** (0.4 -> 0.4 mm). Pass mm.
- Planar `NormalsAligned`: flipping only the "wrong" relations can give a 180 deg turn about the wrong axis or an offset
  solve. Search all 8 combinations and accept only when the matrix AND the position match.
- The plane-distance variable of a new ref plane = the new system variable `RefPlane_n_Distance`; diff the variable
  list before/after creating the plane, then `V.Edit(name, formula)`.
- `StructuralFrames.AddByOrientation` only works after `doc.Activate()`; rotation 0 is ignored, use 0.001 rad.
- **Read-only guard**: a group file open on another PC (or locked by a dead Edge.exe after a crash) opens with
  `doc.ReadOnly` true and Save fails. The engine skips that group with a message - close it on the other PC, or kill
  the dead Edge.exe (0 threads) and run again. Never force-save over it.
- If Solid Edge crashes mid-build ("remote procedure call failed"): restart ST, run CREATE again without Rebuild -
  finished items are kept (saved after each item).
- GUI files stay **ASCII only**; edit them with Python / the Edit tool, never PowerShell Set-Content (mojibake).
- Late-bound COM only: `dynamic.Dispatch(pythoncom.GetActiveObject("SolidEdge.Application").QueryInterface(IID_IDispatch))`.

## 3 designers in parallel (common server folder, 3 ST PCs)
- One model folder on the server; every PC opens it by the full `\\10.15.5.57\...` path (no drive letters).
- Each designer **saves only the group files they own** (status sheet `<folder>\WORKFLOW\ASSIGNMENT.md`).
  Solid Edge gives the second opener read-only - that is the protection; never force it.
- ST-1 (lead): vessel groups, TOP, frames. ST-2: pumps + piping first half. ST-3: piping second half + panel JB.
  Order: vessels -> frames -> pumps -> piping. Only ST-1 changes vessel variables.
- See others' work: reopen TOP or Update All Links.
- Each PC needs the `Documents\api\skid` folder (scripts + exe) and its own `.env` with the AI key (copied by hand),
  Python 3.10 with pywin32 + anthropic, and the desktop shortcut to the exe.
- Each PC needs: this skill + `wtt-ro-design` + `solid-edge-xpresroute` in `%USERPROFILE%\.claude\skills`,
  `Documents\api` (skid + pipeapi), Python 3.10 + pywin32, WTT Piping Tools, the WTT library on the share.
  One Claude Code session per PC, told exactly which groups it owns.

## Training a new designer
1. Read `<model folder>\WORKFLOW\WTT-0774-300 MODEL WORKFLOW AND REFERENCES.md` (structure, why each reference).
2. Run the GUI with *Load WTT-0774* into a TEST folder; open the result; change `COL_PITCH` / `S1_PITCH` in the
   Variable Table and watch the vessels move.
3. Build one frame portal and one pipe line in the GUI way with the lead reviewing; then take a real group.

## WTT-0774 GM GREENTECH - project history (as of 04-12-2026 10:50)
Root: `\\10.15.5.57\Design share\PROJECT(2026)\WTT-0774 GM GREENTECH\3D DESIGN\AI WORKS`
| Date | Folder | State |
|---|---|---|
| 17-11 to 20-11 | BACKUP-17/18/19/20-11-2026, trash-01 | daily backups |
| 18-11 to 25-11 | WTT-0774-300-00-00-00 (01) ... (04) | early versions of main RO skid 300 |
| 03-12 12:16 | WTT-0774-300-00-00-00(05) | TOP + 20 groups 300-01 ... 300-20 (old method, became the read-only reference) |
| 03-12 12:39 | WTT-0774-RO-2000KLD | complete RO 2000 KLD skid by wtt-ro-design: 27 vessels, pumps, dosing, CIP, piping, 18 instruments; 15 MB asm, build_report.md, bom.json, instrument_check.xlsx; 25.7 x 6.2 x 3.8 m |
| 03-12 17:27 | Complete skillset backup (03-12-2026) | all skills + scripts zip (21.5 MB), WTT Piping Tools install folder, PROJECT RULES (WTT-0774) |
| 03-12 18:00 to 04-12 09:30 | WTT-0774-300-00-00-00(06) | NEW editable method. Done: vessel groups 300-01-01 / 300-02-01 (GUI), TOP, 300-01-00, 300-02-00. Pending: frame A 300-01-02 rebuild linked to vessels, frame B 300-02-02, pumps HPP-B301/C301/D301, piping 300-03..20, panel JB/plates/fasteners (see WORKFLOW\ASSIGNMENT.md) |
| 04-12 09:53-09:58 | (06)\COMPLETE SKID | tab-5 complete skid run (inputs in INPUT FIELDS\complete_skid_inputs.json: 2 MLD brackish, S1 15x6E 450 psi, S2 7x6E 600 psi CRN 20, S3 5x6E 1000 psi CRN 15). asm only 1.5 MB and no build_report - probably stopped part way; check before reuse |
| 04-12 10:17 | ~\.claude\skills\wtt-ro-skid-builder, Documents\api\skid\se_gui_driver.py | skill + GUI driver updated in Claude Code |
Next 3D work (when the user asks): continue the (06) model in ASSIGNMENT order, or re-run the complete skid.

## WTT-0774 (09) build method (09-12 to 12-12-2026)
Scripts and specs: `Documents\api\test_assemblies\WTT-0774-07` on the PC. One JSON spec per line, built by
`build_line_v4b.py spec.json` (detached .bat, log per line): 3D sketch of axis-parallel legs -> GUI start link (screen
Connect pick to a port circle or to another line's ROUTE sketch) -> driving dims (Ctrl+Q hides the other assemblies
only while dimensioning, Ctrl+Q again shows all) -> XpresRoute pipes -> fittings (kind `valve3` = 3-way by in-line /
branch vectors, actuator = branch x in-line). `link_optional` builds without the link and logs LINK MISSING.
- `clear_line.py <codes>` empties a line in place before a rebuild (old parts at the port block the link pick).
- `lower_tops.py job.json` moves top flanges in place (route dimension + riser pipe length + flange offset); if the
  pipe length variable is formula-linked, change only the dimension.
- `add_fittings_09.py job.json` adds / replaces fittings (`delete` prefixes) in a line; `support_09.py sup.json` +
  clamps job rebuild 300-50 PIPE SUPPORTS; `clash_faces.py out.json` = shape-level clash check of all groups;
  `dump_leaves.py` = part boxes; `compare_ref.py` (cloud) = valves / instruments vs the reference.
- Start offset of a port link: 25 mm outside the port circle. With 150 mm the whole line moved +150 mm (line 40).
- Solid Edge crashes when the PBFV DN150 project assembly or the PN16 library part is placed in a line; the PN10
  part has 18 bodies (VA.build_valve fails) -> place it with separate stub ends + ASME CL150 LJ flanges.
- After a crash: user ends Edge.exe and reopens TOP; it can open in the Frame environment -> UIA invoke of
  "Close Frame". Never force-save a read-only file.
| 12-12 | (09) rev 1 | all P&ID items of the marked area built; top flanges z 1306; skid 3690 x 6917 x 2135; report rev 1 + valves vs reference in WORKFLOW |

## Pending (next releases of the GUI)
- Frames A/B: `frame06.py` (named planes -> 3D skeleton -> structural members) with plane distances linked to the
  vessel variables; fix member matching (centre-line + 80 % overlap) and the box check (perpendicular axes only).
- Piping groups 300-03..20 per the marked P&ID (connecting the placed pumps / instruments), plates/fasteners, report.
- WTT-0774 pump positions in the example are taken from the reference (03-12-2026) model; instruments are left empty
  for the designer (place them on the P&ID lines once piping exists).


## As code (wtt_design package)
This skill is part of the `wtt` plugin. Its rules and scripts are also code in the plugin's `wtt_design`
package; the plugin root is two folders above this SKILL.md (`<plugin>` below).
- `python <plugin>/wtt.py tools --skill wtt-ro-skid-builder` lists this skill's scripts; `python <plugin>/wtt.py run wtt-ro-skid-builder/<script> ...` runs one.
- `python <plugin>/wtt.py rules` prints every WTT design rule with its ID.
- Run `check-inputs` before tab 5 CREATE and `check-build` after it.
