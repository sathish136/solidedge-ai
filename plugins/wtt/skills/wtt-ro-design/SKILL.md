---
name: wtt-ro-design
description: Automatic RO (reverse osmosis) skid design for WTT International - sizes the process, finds the closest existing design on the WTT design share (\\10.15.5.57\Design share), builds the 3D assembly + GA drawing in Solid Edge 2026 ("ST8") through COM, and writes the MR/BOM. Use this whenever the user asks to design, create, generate, size or model an RO / mini RO / RO90 / reject RO / NF plant or skid in 3D, asks for a vessel array, HPP, pipe sizes or MR for an RO, asks to "refer our designs" or "use the design share", or mentions Solid Edge / ST8 automation for water treatment equipment - even if they only give a capacity like "100 KLD" or "2 MLD".
---

# WTT RO design automation

You are the design agent for WTT International (water treatment plants, Tirupur). From a one-line
requirement you produce what a designer would start with: the process basis, the membrane array,
pumps and line sizes, a Solid Edge 3D assembly with a GA drawing, and an MR item list, all grounded
in WTT's own designs on the share. Solid Edge 2026 is what the user calls "ST8".

Everything runs from `scripts/` with `python -I`. Paths with spaces need quotes. The scripts attach
to the Solid Edge session the user already has open and work **visibly, in real time** ("real time in
ST8"): parts, frames and fittings appear in their window as they are placed, and the assembly is left
open for them. Never run hidden unless the user asks (`--hidden`). Never quit their Solid Edge.

## Workflow

1. **Ask first, one question at a time.** The user wants to be interviewed step by step before anything
   is built (they said so explicitly). Use AskUserQuestion with a single question per call, in this
   order, each with WTT's standard as the recommended option: project number / client; feed water
   (brackish / bore well / ETP permeate / low TDS) and TDS; layout (same as the approved RO90 model,
   single row, or other); piping spec per line (as P&ID: PVC-U before HPP, SS316 after); pump and
   valve type (CRN model, solenoid vs pneumatic); vessels / cartridge filter / CIP tank. Skip a
   question only when the prompt already answered it. Then size (step 2) and show the basis.
   Standard Mini RO sizes are 20 / 60 / 80 / 100 KLD (RO90 family); anything else is a custom train.

2. **Size it.** Three sources, in order of preference:
   - *Projection sheet uploaded* (Hydranautics IMSDesign PDF): read it directly,
     `python -I scripts/parse_projection.py "<sheet>.pdf" --project WTT-nnnn --out <work>/design.json`,
     which takes flows, recovery, HPP flow/pressure, stage table (vessels x elements, membrane) and dosing
     from the sheet and derives the rest.
   - *Via WTT's RO costing tool* (Proposal Costing Module, https://prp.wttint.com, LAN
     http://10.15.5.152:5001; the user's normal flow): they upload the sheet on the RO Standard page, pick
     pumps/instruments, save the proposal, and give its number. Then
     `scripts/costing_tool.py from-proposal PROP-26-10-00nn --out <work>/design.json --items-out <work>/items.json`
     builds the design from the saved RO Standard items (vessels per stage with PSI, membranes, feed pump,
     HPP, boosters with working/standby quantities) plus the tool's own PDF extraction. Login once with
     `costing_tool.py login --user itwtt --password ...` (ERP user, cookie cached). `proposals` lists
     them; `extract <pdf>` runs the tool's extraction on a sheet that is not saved yet. The tool's
     "RO Standard Items" table (vessels per stage with PSI, membranes, feed pump, HPP, boosters with
     working/standby quantities) is the authority for equipment: put it in an items JSON (see
     `AI-DESIGNS\work\costing_items_0781.json` for the format) and overlay it with
     `costing_tool.py apply-items design.json items.json --out design.json`. Without a Proposal App
     login the tool's extraction can still be run read-only over SSH (stdin streaming, see
     `references/costing-tool.md`); newer IMSDesign PDFs have no text layer, so only the tool's OCR
     path reads them.
   - *Plain prompt*:
   ```
   python -I scripts/ro_sizing.py --prompt "<the user's words>" [--project WTT-1300] [--client "..."] --out <work>/design.json
   ```
   Prints the design basis and writes `design.json` (process, array, pumps, lines, skid, references).
   Show the user the basis before building anything big; correct inputs with `--kld --feed --tds --recovery --hours`.

3. **Refer to WTT's existing designs.**
   ```
   python -I scripts/find_reference.py --kld <n> --type <brackish|industrial|raw|reject|nf>
   python -I scripts/find_reference.py --standard          # curated anchors (RO90 top assemblies, libraries, templates)
   python -I scripts/se_inspect.py "<top asm>" --json <work>/ref.json [--props]   # tree, BOM counts, size
   ```
   If `cache/share_index.json` is missing or older than the newest project, rebuild it with
   `python -I scripts/index_share.py` (about 30 s for ~340k files). Read the reference's P&ID / MR
   from the hits when the user wants the new design to follow a specific project.

4. **Build the 3D design live in Solid Edge.**
   ```
   python -I scripts/se_build.py <work>/design.json --out "<out root>"
   ```
   - *RO90 Mini RO* (design.json `family` starts with "RO90"): by default `ro_mini_compact.py` builds the
     agent's compact arrangement (the user asked for "my best compact look", not the WTT reference):
     pump bay beside the rack, manifolds on front/back faces, all outlets at the x=0 end, CIP tank in the
     far corner, about 2.3 x 1.6 x 1.6 m for 100 KLD. Set `WTT_LAYOUT=reference` (or `"layout":
     "reference"` in design.json) for `ro_mini_piping.py`, which follows the approved WTT-RO100-090
     arrangement (pump bay in front). Both use: vessels 3 high x 2 wide with side ports outward,
     **native Solid Edge structural frames** (WTT 50x50x3 and 50x30x3 sections along 3D sketch lines),
     Grundfos CRN upright and cartridge filter placed by their real flange positions, and **routed
     piping with library fittings**: feed line (reducer, PT, MTA + solenoid valve), vertical DN40
     manifolds with Victaulic couplings and groove-pipe stubs at every vessel port, end caps, crossover,
     reject line (reducer, solenoid valve, globe valve, rotameter), permeate header with hose collars and
     hoses, inlet with ball valve and PT, suction with solenoid valve and PVC-U adaptors.
   - *Custom capacity* (any multi-stage train): `ro_train_piping.py` builds the complete routed skid from
     the item list: Protec side-port vessels in column pairs facing a shared vertical manifold (DN50 groove
     stub + Victaulic at every port), stage feed/concentrate headers with equal tees and end caps (flow
     direction alternates per stage so interstage jogs are short), PI/PT in & out and a CIP branch at every
     interstage, booster banks (working + standby, BV suction, axial NRV discharge, reducers), the feed
     train alongside the rack (inlet BFV, feed pump bank, dosing unit + static mixer spools with DN15
     stubs, pH sensor, PI/PT, cartridge filter, feed EMFM, HPP bank), reject throttling (PI/PT, pneumatic
     BV, auto globe valve, BFV), per-stage permeate headers with hose collars, stage EMFMs and a common
     collector, dosing tanks + dosing pumps and the CIP tank + pump, native frames. Tanks and dosing pumps
     come from `se_tanks.py` (all three builders): generated ICS-style vertical tanks (ribs, conical top,
     manhole neck + lid, flanged nozzles; dosing tanks with an agitator motor and front/back nozzles because
     they stand 0.9 m apart; `make_tank(path, liters, kind, dia=, height=)` keeps a builder's own footprint,
     e.g. the compact Mini RO's slim 0.46 m CIP tank) coloured by `se_tanks.colour` (LLDPE blue CIP, natural
     HDPE dosing), and a diaphragm dosing pump outline with its outlet at 0.26 m. Router rules learnt on
     WTT-0825 (29 open pipe ends -> 0 real): no elbow where a route runs straight through a point
     (`se_piping._route`), inline components clamped onto their segment (a PI/PT 0.5 m along a 0.08 m drop
     hung a pipe below the floor), stage top/bottom headers joined by a riser TEE (`merge_edge`; the old riser
     stopped 0.3 m short), lines into that tee come in along its axis (HPP discharge, booster discharge), and a
     level change smaller than two elbows rises first (`hpp_out`). Check a build with the open-end test
     (straight pipe ends touching no other part, pipes shorter than 1.3 x OD skipped). Line sizes come from the
     costing tool rows (`in_dn`/`out_dn`) or `lines`. Library sizes start at DN25. Pumps: Grundfos CRN
     3..155 and NB/NK 65/80 library parts with explicit in-line ports (`PUMPS` table); other families get a
     labelled placeholder with ports so the piping still connects. `"layout": "legacy"` keeps the old
     straight-header rack. Layout options come from `design["options"]` (the UI's "3D options" panel):
     `style` classic|corridor (classic = default, the old WTT skids Bhilwara WTT-0447 / Vishveswara WTT-0675:
     an HPP bay inside the frame at the feed end with skid-inlet BFV, cartridge filter, PI/PT, feed EMFM and
     the HPP bank standing on the floor within the rack width, discharge along the front lane and up a riser
     into the stage-1 header; the feed pumps, inline dosing unit, static mixer, pH, dosing tanks and pumps
     form an off-skid feed group on their own base frame before the skid; booster banks stand inside the end
     bays; reject throttling leaves low at the far end; permeate collector low along the front to the feed
     end; CIP tank and pump beyond the far end. corridor = feed train alongside the rack on one base frame),
     `permeate_level` front|top|mid (front = default, WTT standard; the routing references the user wants
     followed are the old skids Bhilwara WTT-0447 and Vishveswara WTT-0675 - see memory `wtt-reference-old-ro`:
     stage headers over the rack, each stage line down the corridor face to its own operator-height lane
     with the stage EMFM at one x -> a vertical stack of flow meters on the skid front, vertical collector
     and low run out; mid = headers and flow meters at ~1.6 m on the far side; top = everything above),
     `pump_bay` alongside|end, `manifold` pair|single, `rows` 1-8, `frame` auto|50x50|80x80, `pt_side`
     top|side, `dosing`, `cip`, `cip_connections` (booleans).
   - The clone of the approved model is still available when the designer wants to start from it:
     `copy_reference.py "<RO90 top asm from --standard>" --dest ... --new-name <PROJECT>-RO-000-00`.
   Outputs: assembly (left open in Solid Edge), STEP, GA drawing (.dft + .pdf, WTT A3 template:
   sheet 1 = plan/elevation/end/iso views, sheet 2 "BOM" = the complete assembly-level BOM as
   ITEM | QTY | DESCRIPTION | FILE NAME tables, three columns of ~50 rows per A3 (one page up to ~150
   distinct parts; `BOM-2`... only beyond that); the PDF has every sheet), `bom.json` (`bom` = leaf
   parts at any depth, `bom_top` = the BOM sheet rows),
   `instrument_check.xlsx` + the "Instrument check" table in `build_report.md` and in the UI (every
   instrument row of the RO Standard list vs the tags the builder placed: OK / PARTIAL / MISSING /
   NOT MODELLED, plus instruments in 3D that the list did not ask for - `scripts/coverage.py`),
   `build_report.md` (every placement + "Still for the designer" list) under
   `<out root>\<PROJECT>-RO-<KLD>KLD\3D DESIGN\`. Default `<out root>` is
   `C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS`; say so. Never write into the share's project folders unless asked.
   Piping mechanics: `se_ports.py` measures each library part's ports (planar end faces); `se_piping.py`
   chains pipes (library pipe + `LL`), elbows, tees, in-line valves/adaptors and terminals along
   axis-aligned routes with full-matrix placement. Re-measure with `python -I scripts/se_ports.py <part>`.

5. **Write the MR.**
   ```
   python -I scripts/make_mr.py <work>/design.json --out "<out>\...\MR\<PROJECT>-RO-MR.xlsx" --bom "<...>\3D DESIGN\bom.json"
   ```

6. **Report** in a few lines: capacity and basis, array (stages x vessels x elements, PSI), HPP, skid
   size, where the files are, and what is preliminary (piping routing, valves/instruments, panel,
   nesting, IMSDesign confirmation). Give absolute paths.

## The UI (what the user normally uses)

React app in `ui/` (Vite + React 19; `npm run build` writes `ui/dist`, which `scripts/ui_app.py` serves at
http://127.0.0.1:8765/app; launcher `Desktop\ST8 3d\Start RO 3D Designer.cmd`; the old single-file page
stays at `/classic`). Flow: upload the projection sheet **or pick a saved costing-tool proposal from the
dropdown** (id, customer, date) -> animated step progress while the costing tool's OCR reads the sheet
(30-60 s) -> the **complete RO Standard list exactly as the costing module shows it, without prices**
(membranes, vessels per stage, pumps W/Sb/Ssb, dosing, instruments, frames, and every pipe set expanded
into its sub-items: feed pump suction/delivery, cartridge outlet, HP & booster connections, stage vessel
in/out, reject throttling, permeate, CIP, hose connections, grooved raw material, electrical) plus the
hydraulic reference tables (RO item reference, feed pump / permeate / HP & booster / reject lines), the
RO frame table and the membrane list -> tick / edit quantities -> "Create 3D in ST8" builds live in the
open Solid Edge with the same stepper, then STEP, drawing, report and MR land under `AI-DESIGNS\UI\`.

- `scripts/ro_items.py` generates the item tree from design.json with WTT's sizing rules (1 m/s suction,
  2 m/s delivery, SCH 5S/10, 30 vessels per frame); when the proposal was saved in the costing tool its own
  rows (`costing_rows`, zero quantities included) are the list and the generated sub-rows are attached.
- Login is automatic: `ERP_USER` / `ERP_PASSWORD` (and `SSH_*`) live in the skill's `.env`
  (`costing_tool.load_env`, `ensure_login`, re-login on 401). No login form; never paste the passwords
  into chat, docs or memory. `/api/session` also reports whether Solid Edge (`Edge.exe`) is running.
- Jobs: `/api/extract` and `/api/build` return a job id; `/api/status/<job>` gives `step`, `log`, `elapsed`.
- **Desktop app**: `scripts/desktop_app.py` opens the same UI in its own window (pywebview 5.3.2 on Edge WebView2),
  reusing a server already on 8765 or starting one in-process (stops with the window). Desktop shortcut
  "WTT Design Studio.lnk" -> `pythonw -I desktop_app.py`, icon `ui/design_studio.ico`; recreate with
  `python -I desktop_app.py --shortcut`. Log + WebView2 profile (keeps the login) in `AI-DESIGNS\UI\work\desktop`.
- **2D drafting** tab (`ui/src/components/DraftingPanel.jsx`, `scripts/st26_bridge.py`): the team's ST-26 tools
  (`Desktop\ST-26`, their code is called, never edited). ST Draft mirrors their `se_ui.py`: fixed server folder =
  their `DEFAULT_SERVER_PATH` (read from the source; REV-11 on the Design share) for both the list and the output
  (user's choice 02-11-2026); Connect / Refresh = the given assembly, else the one open in Solid Edge, else the
  folder's .asm list; Related groups / Single parts / Both; Choose / Biggest N / First N / All; Dims / BOM / Full top
  ASM / Color; Start / Stop (`/api/st26/stop/<job>`), progress bar, Open output folder. Their batch turns
  ScreenUpdating off for speed; `LIVE_DRAFT_CODE` turns it back on per draft and fits the sheet after every view so
  the drawing is watched live.
  GA plan levels: default drawing `Desktop\20-09-2026\WTT-0774-General Layout.asm` (`GA_DEFAULT`). Their plan.py walks
  only the layout's top level, so tanks inside a sub-assembly (WTT-0774: 36 parts in "Filtration System
  Assembly.asm") came out as bare gold outlines; `GA_CODE` hands plan.py a flat occurrence list (nested parts answer
  Name / GetRangeBox / GetOrigin / GetMatrix / OccurrenceDocument in layout coordinates via ThisAsOccurrence and the
  parent matrices) and, with "Tanks only", leaves nested slabs / steps / rooms out ("MBR Buffer Tank Slab" says tank).
- **3D animation** (`scripts/se_animate.py`, top tab "3D animation" + card after a build,
  `ui/src/components/AnimationCard.jsx` with a skid picker: open in ST8 / recent builds / Browse; endpoints
  `/api/animate` {assembly | empty = the assembly open in ST8}, `/api/animate/frame/<job>/<n>`,
  `/api/animate/video/<job>`): live in the user's Solid Edge, perspective camera (SetCamera persp, FOV 0.6 rad,
  keyframes target/distance/yaw/pitch with smoothstep). The skid builds up (frame, vessels, pumps / CF / tanks,
  piping in flow order, valves + instruments) while the camera sweeps; then vessels and pipes turn to tinted
  glass (face style Opacity) and streams of small water dots run inside them in service colours - the front
  advancing in flow order - while the camera flies to the pump bay, close along the vessel rack (dense green dots
  in the annulus of every vessel, blue permeate dots down the centre tube), to the permeate outlet, then orbits.
  Each stream is ONE sub-assembly (`ANIMATION\flow\CLOUD_<svc>_<len>_<r0>_<r1>_<dot>_<period>_<n>.asm`, cached,
  dots = tiny generated cylinders coloured inside the sub-assembly - a style on the sub-assembly occurrence does
  not reach its parts; a revolved sphere profile failed) whose random dots repeat every period (pipes 0.25 m,
  vessels 0.5 m), slid along its run modulo the period: one PutTransform per stream per frame (~0.1 ms with
  `ScreenUpdating` off + `DelayCompute` on; verified the moves render). Pipe runs shorter than two periods get none.
  316 KLD skid: 44 streams, 1806 dots, ~37 s clip, ~6 min first run. Parts are tagged from the build's `bom.json`
  (same file + nearest origin; untagged fittings take the nearest pipe's line).
  Solid Edge's View movie recorder writes `<asm dir>\ANIMATION\<name>_animation.wmv` (CreateMovieRecorder(1),
  codec "Windows Media Video 9"); JPEG frames + `animation.json` (fps, chapters) feed the browser player (WMV does
  not play in browsers). `View.RotateCamera` does nothing here: orbit with `SetCamera`. The document is never
  closed or saved: visibility / styles / triads / camera / update flags are snapshotted and restored (verified
  pixel-identical), the bead occurrences and the `WTT-FLOW-*` / `WTT-GLASS-*` face styles deleted. Refused (409)
  while a build or another animation runs. Speed: `DOT_BUDGET` 2600 dots (vessels first; 6786 dots on the
  18-vessel WTT-0825 took ~6 s a frame, 35 min), player JPEGs only every 2nd frame at 960 px (`PREVIEW_STEP`,
  each SaveAsImage is a second render; animation.json fps/frames describe the JPEG sequence, the WMV keeps
  every frame). A run killed half way (the server restarted) leaves dots, glass styles and an open movie
  recorder (which locks the WMV) in the document: `_cleanup_leftovers` removes them before the next run, and a
  locked WMV gets a new timestamped name. Big skids (> `BIG_SKID_PIPING` 350 piping parts): glass on hundreds of
  pipes was the real cost (~4 s a frame, the orbit alone 19 min), so pipes take solid service colours in flow order
  and the dots stay in the vessels; every bulk per-part loop (snapshot, triads, hide all, place streams, restore)
  runs inside `_Quiet` (ScreenUpdating off) - WTT-0825 (778 parts, 18 vessels): 39 min -> 10 min. The orbit refits
  its distance at every angle (`fit_d`). NEVER set `Application.DelayCompute`: through the generated wrapper it does
  nothing, and the one time it really took effect (late-bound) Solid Edge crashed during the next PutTransform /
  redraw and the user's session was lost (29-10-2026). ScreenUpdating alone gives the speed-up.
- **Plant / system animation of WTT's own designs** (separate module, `scripts/plant_animate.py` +
  `scripts/system_catalog.py`; same "3D animation" tab, sources "Our RO skid" | "WTT system (X:)" | "Whole plant"):
  the designers' hand-made assemblies on X: (`\\10.15.5.55\common-design`), eight system types - screener, cooling
  tower, MBR, CTS MBR, UF, RO, degasser, poly unit (agitator tanks).
  `system_catalog.py scan` walks X: (~62k .asm, ~25 min, 24 threads) into `cache/x_asm_index.csv`; `build` keeps the
  top assemblies (WTT numbers `-00-00-00`, GA/ASSY/MAIN/FINAL/OVERALL or the biggest in the folder; no STEP artefacts
  `x.asm0.asm`, trash/old/backup, hardware sub-assemblies; copies merged newest first) typed by file name first, then
  the folders nearest first (`kind_of`), plus "plant" (OVERALL / FILTRATION / GENERAL LAYOUT / `-000-00-00-00`, > 3 MB)
  -> `cache/system_catalog.json`. Endpoints `/api/systems`, `/api/systems/rescan`, `/api/animate` {mode system|plant,
  kind, assembly | compose:[...]}.
  `plant_animate.py system <asm> [--kind]` | `plant <overall.asm>` | `plant --compose a.asm b.asm ...`:
  * **Always local**: the assembly's folder is robocopied (Solid Edge files) to `AI-DESIGNS\ANIMATIONS\_cache` first -
    opening the 700-part STEP CT-750 in place on X: took > 10 min with Solid Edge "Not Responding"; local 7 s copy +
    7 s open, links resolve to the copy. Output `AI-DESIGNS\ANIMATIONS\<project name>\` (wmv, frames, animation.json);
    nothing is written to the share.
  * Pieces: top-level occurrences, the biggest sub-assemblies expanded (SubOccurrences: `.Visible`, `.GetRangeBox`,
    `.SubOccurrenceFileName`, `.ThisAsOccurrence` all work) up to ~320. Role from the name (NAME_ROLES) unless the
    file is a numbered STEP part, else from size / shape (`role_of`). Build-up order structure > shells > vessels >
    equipment > rotors > piping > instruments > fasteners.
  * Effects (`effect`): RO/UF glass vessels + feed/permeate dots (vessels by name or long round parts > 90 mm);
    MBR/CTS MBR air-bubble columns on a grid over membrane modules / tanks, tanks glass; cooling tower rain through
    the union of the shell pieces (STEP casing = 4 wall plates) + fan spin; degasser rain down + air up in the tallest
    shell; screener drum spin about its odd axis + water; poly unit impeller spin + swirling annulus clouds
    (PutMatrix). Rotors: `blade_set` = 3-8 same-size parts at one height equally far from one vertical axis, scored
    by radius x count x part size (a ring of guard bolts must lose), + hub parts on the axis. Spinning = PutMatrix
    `local * (P S P^-1)` (P = parent frame chain via ThisAsOccurrence), restored afterwards.
  * Plant: top-level sub-assemblies = systems typed by name (or by their children's names: WTT-0871-1100 is numbers
    only, its child SF-1100 says sand filter), in PROCESS_ORDER (screener, CT, MBR, CTS MBR, filters, UF, RO,
    degasser, poly); the civil / general layout = setting (opened one level first so walls / roofs / slabs are
    separate pieces), untyped tops join the nearest system. Site shot builds the setting, then a cutaway hides the
    walls / roofs standing > 1.5 m over the process area (not the site base) while the camera flies in - with the
    WTT-0871 building in place every filter shot was a wall. Per system fly-to its effect area + quick build + effect,
    water links along the floor to the next; orbit; site shot with the building back. `compose_plant` places system
    assemblies side by side along X (gap 2.5 m) in `ANIMATIONS\_plants\PLANT-<time>.asm`.
  * System mode on a big civil model (CTS MBR WTT-0558-120: MBR tanks under the filtration building): `_lid` lifts
    off the tall pieces round the working area for the close-up and puts them back once the camera is out wide.
    MBR bubbles: membrane modules by name (OVIVO / MODULE / CASSETTE ...) inside MBR / aeration tanks by name
    (buffer / backwash / drain / sludge excluded), else the tanks, else vessels / big shells.
  * Triads: switched off on every piece and inside every sub-assembly piece (WTT-0871-1300-05-01 had its own on),
    put back afterwards.
  * **Piece budget 320.** WTT-0871 at 520 pieces crashed Solid Edge (OPENGL32 fault in `SaveAsImage`) - the user's
    session was lost and the next run started a new one. A failed frame grab now ends the recording with the frames
    so far (`stopped` in animation.json) instead of a traceback.
  * Catalogue also keeps assemblies named for their system with no drawing sub-number and no part word
    (WTT-STD-POLYUNIT_ASM is the real poly unit; "POLY AGITATOR.asm" is only the gear motor); poly unit lists
    POLYUNIT names first.
  * **Cooling tower HD clip - `scripts/ct_animate.py`** (the user rejected the dot videos as "wasted"; this is the
    quality bar). `python -I ct_animate.py [asm] [--quick]`, 1920x1080 25 fps, ~37 s, ~10 min render, output
    `AI-DESIGNS\ANIMATIONS\COOLING TOWER WTT-CT-750 HD\`. Model = the complete STEP CT-750
    (`_cache\CT750-test\WTT-CT-750-00-00-00_0.asm`; the native `X:\PROJECT(2026)\COOLING TOWER -750M3DAY` model is
    unfinished). Only the 4 blades + hub spin (`blade_set`, motor excluded), ramped up. Water as props in
    `<out>\ANIMATION` (deleted after): red hot-water riser + header + 3 laterals + 9 nozzles between the fill top and
    the fan, a spray cone of streaks under each nozzle (turned about Z = shimmer), a rain cluster of 9 x 9 streak
    columns through the fill moved down modulo its period and ending in the basin, a translucent basin water body
    (bobbing), blue cold-water outlet, faint air wisps rising out of the stack. Casing / logo plates + stack glass,
    fill green glass. Shots: outside > glass > fan close-up > sprays > fill > basin > stack > full orbit.
  * **RO plant HD clip - `scripts/ro_flow_animate.py`** on the reference old design Bhilwara WTT-0447 (Y up in that
    file: `CamY` / `viewY`). Pipe paths = XpresRoute stems + 4-digit numbers, service by name (FED_TO_FIL / FITER
    LP blue, RO1S_FEED HP red, RO1_REJECT + RO2_STAGE_2_FEED interstage maroon, *_PER_* permeate green, CIP idle);
    flow direction from where the line must end up (CF, HPP1, HPP2, the EMFMs) - the drawing order is not reliable
    (RO1_REJECT was drawn pump -> vessel). Streaks merged into one world-coordinate sub-assembly per (start step,
    service, direction): 74 separate moving streams cost ~2.5 s a frame, 17 groups ~0.6 s. Vessels glass, 4 red
    annulus + 1 green core streak lines per vessel, +X (feed) -> -X. Pumps (user rejected a turning
    ring round the pump - "HP pump not rotating"): `pump_core` finds the sleeve / BM shell (glass, plus motor stool
    and coupling guards), `impellers` builds a vane stack (stages from "CRN95-10", one cyan vane a stage) + shaft +
    striped coupling, turned by `Spinner` (late-bound `se.dyn(occ)` or GetMatrix fails); a pump that is one closed
    piece (77A1) goes all glass. EMFM read-outs sit ON the meter head (user: "display on the flowmeter, not
    separate"), PI-PT on top; seven-segment XX.X (green m3/h, amber bar; illustrative), 00.0 until the line starts,
    `face` +1 for instruments read from the back. Camera goes step by step close (user: "zoom every stage"): feed
    meter > CF body > HP pump > coupling > vessel feed ends > along > outlet ends > stage-2 pump > BM modules > each
    permeate meter > orbit. 1920x1080 25 fps, ~55 s, ~30 min render
    (AddFrameToMovie ~0.6 s/frame; preview jpg only every 5th frame). `--out` for test renders. `WTT_ANIM_PROFILE=1` prints per-frame costs.
    Later rounds (user): WTT P&ID colours (feed green, HP deep green, reject red, permeate blue), stage by stage 10:4:2:2
    (`vessel_stages`), valves open before their line (Bene Inox actuator red -> green + yellow indicator turning;
    the handle copy goes top-level because the DN50 valve sub-assembly is shared by two lines), 70 s, ~45 min.
    `Display(..., up, nax)` works in Y-up and Z-up files. NEVER write a script with `open(f, "w", newline=<bad>)`:
    the ValueError comes after the truncate (emptied ro_flow_animate.py once; restored from ~/.claude/file-history).
  * **Sachin RO skid - `scripts/ro_flow_sachin.py`** (WTT-0528, only as a video, never as a design reference). REV-05
    links 451 parts to \\10.15.5.7 (unreachable) -> use REV02 `WTT-0528-000-00-00-00-REV02\WTT-0528-300-00-00-00.asm`
    (Z up). Pipes are plain parts: one line per spool WTT-0528-300-xx (titles from the REV-05 2D spool drawings:
    26 suction, 02/15 HP to stage 1, 11/03 stage-1 reject -> HPP02, 04 stage 2 feed, 05/06 stage 3, 07/08 stage 4,
    09 final reject, 17-20 permeate per stage, 21 header); direction from `flow_network` (pipe ends joined, walked
    from / to the pump or spool). Vessel stage from the nearest permeate hose (st-1 / st-2 / st-331 / 4STAGE =
    41/19/9/5). Hidden CRN155 pumps stay out; MANKIN figures hidden while recording; close-ups look from outside
    the skid (`oyaw`). `--intro` stops after the operator chapter (check the walk / press at full timing).
  * **Operator + HMI - `scripts/ro_operator.py`** (used by the Sachin clip): the HMI goes on the panel the model's
    MANKIN stands nearest to, on its door facing the mannequin; floor = the mannequin's foot level. HMI pages are PIL
    pictures used as face-style textures (`TextureFileName`, `TextureUnits = 2` fits the picture to the face; SE lays
    it a quarter turn clockwise, so pages are saved turned 90 deg anticlockwise); `page(name)` swaps the screen's
    style as each stage starts (ready / pressed / s1..s4 / all). The operator is jointed (capsule / ball parts
    revolved from ARC profiles - a polyline profile shows every facet as a stripe; arcs need keypoint relations,
    arc start / end = 1 / 2, line 0 / 1), posed by FK every frame (walk cycle, turn, right-arm IK reach + press,
    then a step aside so the screen stays visible). Safety glasses + badge show which way it faces.
- **P&ID standard = WTT-0871** (`PROJECT(2026)\WTT-0871 GUETERMANN\P&ID\27-06-2026(P&ID -REV02)`). Every sheet,
  plant or RO, is drawn on `templates/wtt_pid_template_0871.dwg` (built by `scripts/build_pid_template_0871.py`
  from that DWG: frame block Clipboard8613 510.5 x 363.6, EQUIPMENT SYMBOLS legend top-right, colour key box,
  revision band, title block with WTT address, whole block library; block list in `wtt_pid_blocks_0871.txt`).
  `scripts/pid_std.py` is the sheet canvas (process area x 8..420 / y 90..357, the three lists right of x 424.8:
  valve & instrument schedule, equipment list S.NO / EQUIP NO / DESCRIPTION / MOC / QTY / CAPACITY & MODEL, tank
  list; line labels `DN50-SCH05-SS316L` above and `(Q) : x M3 / hr` below; balloons from the library; scope colours
  wtt black, existing red, client magenta, long pipe green; `title()` swaps the reference title-block values).
  `scripts/pid_plant.py` draws a plant area (tanks, submersible risers, pump sets on a floor header, DAF / lamella /
  screener / cooling tower / degasser / screw press blocks, blower bank, dosing, EMFM / IDU / SM inline, one or
  two rows). `scripts/pid_ro.py` draws RO / RRO / NF (feed tank, feed pumps, dosing, SM, EMFM+CS, CF, HPP + VFD,
  one vessel symbol per stage when >= 3 stages, inline boosters, per-stage permeate EMFM, permeate / reject tanks,
  CIP feed / return / flushing). Tags in the area series (SMP-301, PV-300-S1, BFV 1401-1408).
  **Colour mode is the default** (the user wants every P&ID in colour): process lines by service
  (`pid_std.SERVICE_COLOR`: feed/process green 3, permeate blue 5, reject red 1, CIP magenta 6, air cyan 4, sludge
  brown 32, dosing grey 8) via `Sheet.service`, set by the drawers per section; non-WTT scope lines keep the scope
  colour; a LINE COLOUR key is drawn above the scope key. `tb["colour"] = "mono"` gives the black WTT-0871 print.
  Do not drive BricsCAD from two sessions at once (a parallel civil-layout run spoiled a P&ID export once).
- **Manual projects (no saved proposal)** - every proposal-driven module (Civil layout, P&ID wizard, HF drawing,
  Electrical) has a "From proposal / Manual" toggle (`ui/src/components/SourcePicker.jsx`, editor
  `ManualEditor.jsx`): customer, project, plant type, flow m3/day, hours, systems switched on with toggles from a
  catalogue in WTT process order, each with editable equipment (type pump / submersible / blower / dosing /
  equipment / diffusers, qty, duty, flow, head, kW, LPH; "Size equipment from flow" restores the defaults) and RO /
  RRO / NF with capacity KLD, TDS, recovery. `scripts/manual_project.py` stores them as
  `AI-DESIGNS\UI\manual\MAN-<yymmdd-hhmmss>.json` and answers a MAN- id in the saved proposal's own shape
  (`to_proposal`: draft.fields.flow / plant-type, selectedSystems, generatedOutput.systemResults with the costing
  tool's system names - ROTARY BRUSH SCREENER, LIFTING SUMP, DAF (DISSOLVED AIR FLOTATION), ... - and one data row
  per equipment line plus the BFV / NRV / PI a pump set carries and an LT per tank). Systems with types
  (`VARIANTS`): the Screener is "Rotary brush screener" (ROTARY BRUSH SCREENER, default) or "Bar screener"
  (BAR SCREENER, hand raked at 0 kW = no starter; a kW makes it mechanical); the variant picks the system name, the
  default equipment, the civil unit, the P&ID datasheet ("Bar spacing") and the P&ID symbol (`pid_std.BAR_SCREEN`,
  defined in the sheet because the WTT libraries have only the rotary SCREENER block). Instrument rows (type
  "Instrument", or any FLOAT / TRANSMITTER / SENSOR / GAUGE / METER / SWITCH description - `is_instr`) carry no motor
  or pump-set valves; a LEVEL FLOAT picks its switching levels LOW / MID / HIGH (each optional, default low + high,
  one float per level) -> row 'LEVEL FLOAT' qty = levels, technical_description 'LOW / MID / HIGH' -> parsed
  `lf_levels` -> wizard LF row capacity -> P&ID leaders end at those levels (up to 3 LF) and Electrical gives each
  float its own tag and DI ('LEVEL FLOAT SWITCH - HIGH'). Valves per pump / blower row: the user picks them per
  position in flow order (pump: suction + delivery, submersible / blower: delivery; codes BFV NRV BV GV KGV PBFV PBV
  GLV YS PI PT; WTT's standard set until changed - `manual_project.STD_VALVES`) -> valve rows 'DELIVERY - <pump>' +
  the pump row's `pid_valves` 'SUCTION: BV, YS | DELIVERY: NRV, PBFV, PI' -> `pid_systems.valves_spec` -> the sheet
  draws exactly those (`Sheet.line_items`): WTT-0871-100 style, suction valves on the horizontal run into the pump
  with tags above (run lengthened by `suction_room`), delivery valves up the riser, blower valves down to the air
  header. Rows without a pick keep the old standard drawing. The editor (`ui/src/components/ManualEditor.jsx`) is a
  full-screen 4-step wizard: Project & flow -> Systems -> Equipment, valves & instruments (every system a section in
  process order; valve sequence under each pump; instruments by name from a list or "Other" typed) with a sticky
  preview on the right (`ManualPreview.jsx`, live SVG sketch of the clicked system) and "Show the real P&ID sheet"
  (POST `/api/manual/preview` {project, system} draws the area's sheet with pid_plant in BricsCAD, closed again, PNG
  under `AI-DESIGNS\UI\work\manual_preview`, served by `/api/manual-preview/<png>`; one at a time) -> Review & save.
  Hooks: `costing_tool._get`
  serves `/api/proposal/MAN-...`, `costing_tool.from_proposal` sizes MAN- RO / RRO / NF with `ro_sizing.design` +
  `ro_items.build_items`, `ui_app._proposal_full` reads MAN- ids fresh (no PROP_CACHE) and the civil plan goes
  through it. So the module code itself is unchanged. Endpoints `/api/manual` (GET list, POST save), `/api/manual/
  catalog?flow=&hours=`, `/api/manual/<id>` (GET, DELETE). Reject RO is named "REJECT RO" (not "... RO SYSTEM",
  which `pid_systems.area_of` would read as the main RO).
- **P&ID wizard** (P&ID tab, "Wizard (proposal)", `ui/src/components/PidWizard.jsx`): 1 proposal -> 2 systems &
  area codes (include, order, renumber, retitle; tags follow a new code) -> 3 equipment per sheet (qty, duty /
  standby, MOC, capacity & model, scope colour) -> 4 title block, revision notes, line colour -> 5 generate, sheet
  tabs + set PDF. Step 3 has a right panel (`PidPreview.jsx`): a palette (RCC tank, screener, cooling tower,
  degasser, screw press, surface / submersible pump set, air blower, dosing pump, list-only item) to drag onto a
  small approximate preview of the sheet - between units = new unit there, on a unit = item on it; units drag to
  reorder. Added rows have id `new|...` with `add` + `attach`; the sheet's process order = order of the unit rows
  (`pid_wizard._add_rows`). User fixes 2026-10-29: every table row has ↑ / ↓ (`moveRow`: a unit row moves its block =
  process order; an item moves inside its unit and past the first / last item onto the neighbouring unit -> `attach`,
  which `_add_rows` honours for proposal rows too: pumps / blowers / dosing / instrument counts move to that system);
  rows also drag by the ⠿ handle (user asked repeatedly, 2026-10-29): `dragRow` - a unit drops before / after the
  target's block with its items, an item drops next to the target item or as first item of a target unit (`attach`);
  orange line = drop position; palette items can be dropped on table rows too (`dropOnRow`);
  a Qty change renumbers that tag family in table order (`renumber`: SBP-101 to 106, next SBP-107 ...; BP / HPP / PV /
  MBR kept); `pid_plant` draws every pump (submersibles: the tank widens to 18 + 8 x n, spacing shrinks to fit; surface
  sets up to MAX_SET = 8, was capped at 3); `pid_std.Sheet.compact_legend` (run in `finish`) keeps only the EQUIPMENT
  SYMBOLS cells whose block is drawn on the sheet (LEG_ALIAS PUMP -> Clipboard7959, Clipboard12180 -> Clipboard9404) or
  whose tag prefix is used (LEG_PREFIX, e.g. LF / INV / CS), pairs each label with the symbol left of it, re-packs the
  cells in the 4-column grid (2 columns for wide symbols / long labels), redraws the grid lines, and draws a balloon
  cell for a used instrument whose legend cell has no block (level float).
  **System data step** (between Systems and Equipment, so the wizard has 6 steps): the user's "P&ID Automation"
  questionnaire per system (`scripts/pid_datasheet.py` SHEETS: the user's Pre Treatment lists word for word + the
  other systems, GENERIC fallback), S.No / Description / Remarks, pre-filled from the proposal and rows
  (`build`, roles like `pump[KEY].qty|cap|head`, `instr.EMFM.range`, `tank.cap`, `dosing.chem`, `blower.qty`).
  `apply` writes the values back into the rows (duty + standby, capacity text, instrument / dosing / blower rows
  added on the unit when missing, never on RO sheets, tags renumbered like the UI, idempotent). Endpoints
  `/api/pid/datasheet`, `/api/pid/datasheet_apply`; the set job writes `<proj>-P&ID-DATA-SHEET.xlsx` in the doc
  format (`/api/pid/xlsx/<job>`). **WTT theme PDFs** (as the electrical set): results have a PDF style dropdown
  (as drawn / WTT bright / WTT dark) + Download; `/api/pid/pdf/<job>?theme=bright|dark&download=1` makes a cached
  `-WTT-THEME(-DARK).pdf` with `scripts/pdf_theme.py` (rewrites the RG/rg colour operators: bright = black ->
  WTT navy; dark = navy page, greys inverted, service colours lightened). The BricsCAD drawing is never changed.
  Endpoints: `/api/pid/areas` (areas + `pid_wizard.area_rows`), `/api/pid/ro_rows` (RO design ->
  `pid_wizard.ro_rows`, spec cached in `RO_SPEC`), `/api/pid/draw_set` {proposal, title, areas:[{code, new_code,
  title, rows}]} -> `pid_wizard.apply_rows` -> `pid_plant.draw_area` / `pid_ro.draw_ro`, merged
  `<PROJECT>-P&ID-SET.pdf` in `AI-DESIGNS\<PROJECT>-<PROPOSAL>\PID\`. Area parsing from the costing BOM stays in
  `pid_systems.py` (`proposal_areas`, `parse_system`; capacity text from the row's flow / head / kW / technical
  description, never the raw item code). The single-RO modes ("RO by capacity", "RO 3D design", `/api/pid/draw`)
  also draw with `pid_ro.py`. `pid_sheet.py` is still the RO spec builder (`build_spec`); its old `draw_pid`
  and `pid_systems.draw_area` / `pid_canvas.py` (RO90 template) are superseded.
- **Electrical: starter calculation -> diagram** (top tab "Electrical", `ui/src/components/ElecPanel.jsx`; user asked
  2026-10-29 "electrical starter calculation to diagram, refer our diagrams on the share"). References on the design
  share `ELECTRICAL DESIGN\`: ~150 "STARTER CALCULATION" workbooks (one per panel per project) and the panel drawings made
  from them - Bhilwara WTT-0447 as-built (`PROJECTS 2024 (ELECTRICAL)\WTT-0447 BHILWARA SPINNERS\DRAWINGS\ELECTRICAL WIRING
  DRAWING\ASBUILT`), Mini RO EPLAN set. Wizard: 1 saved proposal -> 2 panels (PRETREATMENT = areas 100/1400, DEWATERING =
  press / thickener / poly, FILTRATION = MBR, CTS, UF, QF, SF, degasser, RO/RRO/NF, CIP, UV) with one editable feeder row
  per installed motor (standby yes, store standby no; tags in the P&ID area series SMP-/SBP-/AB-/DP-/AG-/M-/HPP-/BP-),
  live recalculation (`/api/elec/calc`, 350 ms debounce; the page sends inputs only - `flc_ds` is the data-sheet FLC
  override, AUTO starters keep following the kW), move rows between panels -> 3 title block + generate.
  **Standard since 2026-11-02 = WTT's 2026 sets, WTT-0871 Guetermann** (user: "electrical should be like this diagram and
  concept, we will have 2 types of switchgear MCB / MCCB, same like the 871 ref"): reference folder
  `\\10.15.5.55\common-design\ELECTRICAL DESIGN\PROJECTS 2026 (ELECTRICAL)\WTT-0871 Guetermann India\` (PRINT OUT\*.pdf =
  the EPLAN sets of the PRETREATMENT / MAIN FILTRATION / FILTRATION VFD panels + JB-1..5, STARTER CALCULATION\WTT-0871
  STARTER CALCULATION.xlsx; MINI RO - 100 KLD and RO 250 KLD starter calculations in the same folder). Concept: every
  motor feeder = **MPCB** (-Qn, GV2ME / GV3 range by FLC, thermal + magnetic, 43/44 aux -> PLC HEALTHY) + contactor -Kn
  (230 V AC coil), no OLR; the engineer may pick **MCB** per feeder (then + OLR -QRn - user 2026-11-03: "MCB chosen ->
  OLR must show, MCCB not needed" on feeders; MCCB is only the panel incomer frame past 125 A); panel incomer -0Q1 =
  **MCB up to 125 A, MCCB above** (or chosen per panel), with CTs -CT1..3, SELEC MFM384-R-C-CE energy meter -EM1 and an
  RS485 -> Ethernet converter -A10 on every panel, 1 kVA control transformer -1T1 for 230 V control, slim relays -SRn
  between the PLC outputs and the 230 V contactor coils, thermistor relays -R2n for submersibles. Workbook columns =
  the 871 sheet (INCOMER TYPE MPCB / MCB / MCCB, INCOMER RATING, CONTACTOR RATING, cable "4G1.5", OD, glands panel end
  PG11 / motor end M20, TYPE OF CONNECTION, THERMISTER CABLE 3G0.5, LOCAL SWITCH 4P 16A / 32A, FIELD CABLE LENGTH for
  the site, instrument list with cores). Door devices as 871 (H1-H3, S1 selector 24 V DC, S2 white ACK, S3 yellow
  RESET, S4 green CONTROL ON, S5.. local selector per agitator, S0 E-stop, 0Q1 handle) - no per-feeder door lamps.
  `scripts/elec_starter.py` = the calculation, WTT practice mined from 6069 motor rows of those workbooks: DOL <= 5.5 kW,
  star-delta above, VFD for HPP / booster / permeate / backwash (sheet note 1-2); FLC_415 table; MPCB range `mpcb_range`
  (first range whose top reaches the FLC, from 4 A the top must exceed it: 1.0 A -> 0.63-1A, 32 A -> 30-40A) or MCB /
  MCCB 300 % DOL, 250 % S-D / soft, 185 % VFD -> next standard (MCCB > 125 A); contactors DOL_CONT (871: <= 2.2 kW 9 A,
  3.7-4.9 kW 12 A, 5.5 kW 18 A) / SD_CONT ("32-32-12" = main-delta-star); OLR only on MCB / MCCB feeders; cable by FLC
  (4G1.5 to 4.7 A, 4G2.5 to 13 A, 4G4 to 20 A, 4G6 to 28 A, 4G10 to 40 A; 1.5 sq mm minimum), both S-D runs on the full
  FLC; OD -> PG gland (panel end) + metric gland (motor end); VFD one size above the motor, line reactor from 7.5 kW;
  230 V 1-phase for dosing pumps <= 0.25 kW; incomer 160 % of the duty-motor current (200 % up to 20 A) -> MCB <= 125 A
  else MCCB, CT = next standard of 1.5 x continuous load (871: 29 A -> 50/5A). Motor rows carry `sw` (AUTO / MPCB / MCB; auto = MPCB
  to 100 A then MCB + OLR), panels `inc_kind` (AUTO / MCB / MCCB); feeders get sw / sw_rating / sw_text / aux / thermistor / local_sel
  (agitators run from a door selector, no PLC output) / local_sw / gland_motor / cable_dwg. Motor kW: proposal
  `motor_kw/kw/pump_kw`; pumps without it from flow x head (`ro_sizing.pick_hpp`); bio blowers from the costing tool's
  per-blower air in `_bio_blower_capacity_logic` ("2029 m3/hr x 9 duty"; `blower_cpa` is the plant total); other blowers /
  agitators stay "kW missing"; dosing "kW" >= 2 is watts; RO motors from the RO Standard items (flow = system flow /
  working pumps; frames, suction / delivery / connection sets skipped). Duplicate BOM rows of one item merge (name +
  model). Estimated kW rows are yellow, missing red, in the page and the workbook. `write_xlsx` = the WTT workbook layout
  (header, formula note, incomer box, live formulas =H*3 / =H*0.58, system group rows, legend, SUMMARY sheet).
  `scripts/elec_sld.py` draws in BricsCAD in the EPLAN style of WTT's Mini RO EPLAN set (user 2026-10-29: "drawing should
  be same like EPLAN style and colourful, option diagram PDF in our theme colour"; the earlier WTT-0447 BORDER style is
  replaced). Own A4 frame (420 x 297 units): 0-9 column bar on top, bottom title strip = WTT logo + WTT address | DATE /
  DRAWN BY / CHECKED BY / APPROVED BY | CUSTOMER NAME / PROJECT NO | PROJECT DESCRIPTION (panel) / PAGE DESCRIPTION |
  FORMAT A4 / SCALE 1:1 | PAGE NO / PAGE n / N, disclaimer row. LOGO = the user's logo image
  `templates/wtt_logo_full.png` (951 x 1474, given 2026-10-29), placed with `ms.AddRaster` (copied as `wtt_logo.png` next
  to the DWG, IMAGEFRAME 0) ALWAYS on a white TILE so it reads on dark pages; vector LOGO_NEW block only as fallback.
  Cover = the EPLAN "PLANT COVER SHEET" (a modern cover was tried and the user asked to revert it): two HERO navy bands
  with orange stripes, logo on a white tile + WTT address, company / project / job number table, panel details. The
  brand colours HERO / HERO2 / HERO_TEXT / HERO_SUB / TILE / CARD_LINE are the same in every scheme and have explicit
  entries in WTT_DARK (exact match, 0.003 tolerance) so the cover and logo stay clean in the dark PDF.
  Pages per panel (WTT-0871 order, `elec_sld._draw_set` + `elec_plc_draw.page_plan`): TITLE PAGE (871 rows Customer
  code / Project description / Job name), OUTER GA, SIDE VIEW, INNER GA, TABLE OF CONTENTS, SINGLE LINE DIAGRAM (5 feeders
  a page, -0Q1 incomer + CT / meter note, -Q MPCB box with I>, -K, -U, -W, -M), MAIN INCOMING (`draw_incoming`: -X0 L1 L2
  L3 NEU 1PE 2PE bottom left with supply arrows, -0Q1 MCB / MCCB (`_breaker3`), phases up and across to the R / Y / B
  arrows -> distribution block or first power page, N -> transformer page, 1PE / 2PE -> earthing page, -CT1..3 on the
  phase runs into -EM1 SELEC MFM384 (I1S1.. / VN V1 V2 V3 through 1F4-1F6 2 A / L N from -X5:7/107 = F2:2 / F2:4),
  -A10 RS485 TO ETH (+/- from -X4 L+ / M, A / B from the meter, P2 -> network page), panel load box), DISTRIBUTION BLOCK
  (`draw_dist`, only when there are several power pages: UD-xxxA block, R1 Y1 B1 .. one tap per power page), EARTHING
  (`draw_earth`: -XPE with side panels / doors 10 mm², PE1..PEn arrows to the power pages + PE CT, control earth -> X2 X3
  X4 PE + PE1A -> SMPS), POWER CIRCUIT - MOTORS (`draw_motors` / `motor_circuit`: R Y B (N) PE bus lines across the
  page between left / right potential arrows with a GV1G09 comb box, 5 slots; per feeder taps off the bus, -Qn MPCB
  (`_mpcb`: contacts, common I> release housing, handle, 43/44 aux with vertical "/DI page.col" xref) or -Fn MCB / MCCB,
  -Kn contactor with "/control page.col" xref and rating, -X1 terminals nU nV nW PEn (1-phase nP nN PEn), -W0n cable
  "4x1.5 mm²" with core colours RD YE BU GNYE, motor circle with tag + "0.37KW / 1.0A" + connection, function text;
  VFD / soft starter = 2 slots: MPCB -> -LRn line reactor (X1..X6) -> -Un drive box (R/L1 S/L2 T/L3, U/T1 V/T2 W/T3 PE,
  control terminal row S1.. A1.. M1.. MA..) -> -X1; star-delta = 2 slots: -KnM / -KnD / -KnS, -W0nA / -W0nB), then
  (`elec_plc_draw`) CONTROL CIRCUIT - MOTORS (thermistor relays -R2n of the submersibles, 230 V, 11/14 -> DI HEALTHY),
  TRANSFORMER (`draw_trafo`: R / Y -> -F1 6A -> -1T1 1KVA -> -F2 6A -> -X5:1/101 -> 230VAC rails F2:2 / F2:4; loads -F4
  LAP socket, -E1 ventilation fan, K0 CONTROL ON contactor -> "230V Ph K0 / Ne K0", -F5 2A panel lamp), SMPS
  (`draw_plc_sup`: -X5:5/105/PE5 -> -T1 OMRON SMPS INPUT L N PE / OUTPUT V1+ V2+ V1- V2- V3- -> -F3 10A -> -X4:1/101 ->
  L+ / M rails, PE1A, 24 V load table), CONTROL CIRCUIT 230VAC (`draw_ctrl`: rails 230V Ph K0 / Ne K0 with page
  cross-references; first page = CONTROL ON circuit F2:2 -> -X5:6 -> -S0 EMG -> -S4 PB / K0 13-14 -> K0 coil / -S4 lamp
  -> -X5:106 -> F2:4; one column per motor: -SRn 11/14 (xref to its DO page) -> NC interlock of the duty / standby twin
  (`_twins` by description) -> -Kn coil with "/power page.col"; agitators: door selector -S(n+4) -> -Qn 43/44 -> coil +
  lamp; star-delta: -KnM, timer -KTn, -KnS / -KnD with interlocks (4 branches, 2 columns); drives: -SRn dry contact to
  -Un SN / S1; hooter -SRH -> -H11 on the last page; EPLAN contact cross-reference table under every coil), PLC
  ARRANGEMENT, PLC INPUTS DI (-K 13/14 RUNNING, -Q 43/44 HEALTHY, -R2n 11/14, -K0 53/54, -S2 / -S3, floats), PLC
  OUTPUTS DO (-SRn SLIM RELAY coils with "11/14 -> /control page"), AI, AO, NETWORK SWITCH. The BricsCAD DWG (and its PDF set) is
  ALWAYS the EPLAN design in the "colour" scheme (R red, Y yellow, B blue, N black, PE green, navy tags) - user
  2026-10-29: "our theme colour only as an optional PDF, otherwise the design is the EPLAN design in BricsCAD". Optional
  `meta["theme_pdf"]` (UI checkbox "Also make a PDF in the WTT theme colours"): the set is drawn again in the "theme"
  scheme (navy 14,42,104 / orange 255,106,0 / green) into `sheets-wtt-theme\<..>-THEME-TMP.dwg`, exported, and that DWG is
  closed and deleted -> `<..>-ELE-WTT-THEME.pdf`, merged `<PROJECT>-ELECTRICAL-SET-WTT-THEME.pdf`, `/api/elec/pdf/<job>?theme=1`.
  ("mono" scheme exists in SCHEMES but is not offered.) The "colour" scheme must read on BricsCAD's DARK model space
  (user screenshot 2026-10-29: dark greys / navy / light fills were invisible): black items are ACI 7 (white on screen,
  black in PDF), ratings ACI 8, tags / titles BLUE 30,110,220, no light fills. PDF styles at download (UI dropdown "PDF style"):
  EPLAN (as drawn) | WTT theme · bright | WTT theme · dark - user 2026-10-29: "bright and dark theme should be our theme
  colours only". The WTT theme PDFs need the (default-ticked) "Prepare the WTT theme PDFs" option at Generate; the dark
  one is made on demand from the bright one by `elec_sld.dark_pdf` (exact palette map WTT_DARK on the `r g b RG|rg`
  operators: navy -> near-white, white -> deep navy 9,24,58, orange stays, green lighter; deep-navy page; vector, links
  kept), `/api/elec/pdf/<job>?dark=1` -> `<theme set>-DARK.pdf`. PDF hyperlinks like EPLAN: `Canvas.link()` records areas per page (contents rows ->
  page, potential arrows -> incoming supply, busbar arrows -> motor page, SLD feeder -> its power circuit, motor ->
  its SLD page, "PAGE n / N" -> contents); `add_links` maps them onto the frame found in the PDF (largest drawn rect)
  and inserts LINK_GOTO annotations (panel set + merged project set with page offsets). True colour = `entity.TrueColor` object -> `SetRGB` -> assign back (`BricscadApp.AcCmColor` does not exist;
  `BricscadDb.AcadAcCmColor` works). One DWG per panel, page k at x = 460 k on layer ELE-Snn; per-page PDF by freezing the
  other page layers during EXPORTPDF (verified), PNG previews, merged set. Drawing no `<PROJECT>-ELE-<n>`.
  (`build_elec_template.py` / `wtt_elec_titleblock.json` remain only as the source of the LOGO_NEW block.)
  Endpoints `/api/elec/panels` {proposal} -> {panels (inputs), calc}, `/api/elec/calc`, `/api/elec/draw` (job, refused
  while a P&ID / civil / electrical job runs), `/api/elec/pdf/<job>?i=`, `/api/elec/xlsx/<job>`. Output
  `AI-DESIGNS\<PROJECT>-<PROPOSAL>\ELECTRICAL\` (`<PROJECT>-STARTER CALCULATION.xlsx`, `<PROJECT>-<PANEL>-ELE.dwg/.pdf`,
  `sheets\`, `<PROJECT>-ELECTRICAL-SET.pdf`). CLI: `elec_starter.py PROP-.. --json p.json --out x.xlsx`,
  `elec_sld.py p.json --out <dir> --project WTT-..`.
  **Panels & PLC** (wizard step 3, user 2026-10-29: "we choose panel size, make; panel size depends on the models incl.
  PLC cards; instrument communication missing - make it and the wiring; how many panels - we choose per project; check
  what was recently procured in ERP (login itwtt)"). ERP = ERPNext `https://erp.wttint.com` (`/api/method/login` with the
  .env ERP_USER / ERP_PASSWORD; read-only `frappe.client.get_list` on Purchase Order Item, parent Purchase Order). 2026 POs
  show: Beckhoff C6015 IPC + one EK1100 per panel + EL1809/EL1008 DI, EL2809/EL2008 DO, EL3058/EL3054 AI, EL4024/EL4022
  AO, EL6021 RS485, EL3403 power measurement, EL9410, EL9011, TF6250 Modbus TCP (WTT standard); S7-1200 CPU1214C +
  DI16/DO16 + CB1241 + 7" HMI on small jobs (WTT-1212); HART->Modbus TCP and RS485->Modbus TCP converters, Teltonika
  TSW030 switch / RUTM31 router; enclosures RAL7035 FM 600/800/1000/1200 x 1800/2000 x 500/600 + side panels, WM
  400x500x210 .. 800x1200x300 (RSV Automation mostly, Rittal); contactors with 24 V DC coils. `scripts/elec_plc.py`
  (`design(calc_panel + instruments + settings, opts)`): I/O per feeder as WTT-0871 (DI RUNNING -K 13/14 + HEALTHY -Q
  43/44 / -R2n 11/14 thermistor / -QR 97/98 OLR / drive M1-M2 + MA-MB, DO "<motor> ON" through a slim relay -SRn (src
  "sr"; none for agitators on a door selector), VFD + AI FREQ FB + AO FREQ REF, or Modbus RTU node with "VFD control:
  Modbus"), instruments (4-20 mA AI, Modbus RTU / HART nodes, floats DI, valves DO + 2 DI, gauges local), panel DI
  CONTROL ON -K0 53/54 / ACKNOWLEDGEMENT -S2 / RESET -S3, DO HOOTER -SRH; cards per family with spare % (default 20),
  addresses "DI card.ch"; comm devices; 24 V load (slim relays 0.03 A, contactor coils are 230 V AC)
  -> SMPS 5/10/20/40 A (ERP names); mounting-plate shelf packing (incomer row with CTs, -EM1 meter, -A10 converter,
  -1T1 transformer, control MCBs / fuses, -K0; PLC + SMPS + slim / thermistor relays; feeder columns MPCB over
  contactor (`sw_size`: GV2ME 45 x 89, GV3 55 x 140), drives, terminals; 40 mm ducts, side ducts, bottom gland zone) + door device check + depth ->
  smallest ERP enclosure, then 1200-section line-ups; or a fixed size (`panel.size` 'FM:1200x2000x600', note when too
  small); BOM with ERP item names + makes (enclosure / switchgear / VFD make per panel). Instruments come with the
  proposal (`proposal_panels`: plant areas via `pid_wizard.area_rows`, RO from the RO Standard items `RO_ITEMS`).
  `elec_plc_draw.py` adds EPLAN pages after the power circuits: CONTROL CIRCUIT (24 V DC, MAN-OFF-AUTO -S, PLC DO in
  AUTO, -Q 95/96, -K coil or -KA relay, RUN / TRIP lamps; 10 columns a page), PLC ARRANGEMENT (rack + ERP table), PLC
  SUPPLY 24V DC (-F02 -> -G1 SMPS -> L+/M, -F21..-F25, load table), DI / DO / AI / AO per card (contacts -K 13/14, -Q
  97/98, -S; field terminals -X1 / -XA; 2-wire transmitters with range; VFD AO1 / AI1), COMMUNICATION / NETWORK
  (SCADA / HMI / router -> switch -> CPU -> EtherCAT to every panel; RS485 Modbus RTU nodes, HART converter), PANEL GA
  (outer view with door devices + dimensions, mounting plates from the packing). Contents goes 2-column above 28 pages.
  Workbook: `elec_plc_xlsx.add_sheets` -> "PANELS & PLC" summary, "IO <panel>" (WTT IO TAG LIST layout + card / channel
  / device), "BOM <panel>". UI (user 2026-10-29: "UI not easy, we choose multiple panels, PLC family is not a single
  model, don't mix electrical and PLC on one page"): wizard 1 proposal -> 2 starter calculation -> 3 **Panels** (electrical
  only: ONE TABLE ROW PER PANEL - name, motors, incomer, mounting, size auto / ERP list, enclosure / switchgear / VFD make,
  IP, result size; "+ Add panel", BOM of the selected row) -> 4 **PLC & instruments** (one row per panel: PLC in panel
  CPU / remote I/O / none - several CPUs allowed, PLC MODEL PER PANEL grouped by make: Beckhoff C6015, S7-1200 1214C /
  1215C, S7-1500 1515-2 PN + ET200SP (IM155-6PN, base units A0/B0, as WTT-0528), Inovance Easy; HMI per panel auto / 7 /
  10 / none; I/O used/installed, modules, comm; then spare % / VFD control / SCADA / router and the instrument table of
  the selected panel + its I/O list) -> 5 title + generate. Dropdown lists come from `GET /api/elec/options` on page load
  (they were empty when the proposal had been loaded before a server restart). `/api/elec/calc` {panels, plc} returns
  calc[i].design + pages.
  References used: Mini RO EPLAN set pages 7-17, `MINI RO\EXCEL\MINI-RO IO TAG LIST.xlsx`, `MINI RO\PANEL GA`.
  **Drafting standard = WTT's 2025 sets** (user 2026-10-29: "drafting not satisfied, check recent electrical diagram,
  panel layout should come on the first page"): reference `PROJECTS 2025 (ELECTRICAL)\WTT-0805 VARDHMAN BRINE RECOVERY\
  DRAWINGS\1.AS-BUILD DRAWING\PDF\BRINE PANEL DRAWING.pdf` (71 pages). `elec_sld.frame` = its title block, measured
  (`_tbx/_tby`, TB_TOP 37): REV NO / DATE / MODIFICATION grid, DATE / DRAWN BY / CHECKED BY / APPROVED BY, logo +
  address, PROJECT / PAGE DESCRIPTION, CUSTOMER NAME / PROJECT NO / DRAWING NO / FORMAT / SCALE / PAGE NO; page content
  stays above y ~40. Page order: COVER, PANEL OUTER GA (front view, numbered door devices 1 R / 2 Y / 3 B / 4 control
  ON / 5 ack / 6 reset / 7 E-stop + one RUN / TRIP / MAN-OFF-AUTO group per feeder, legend box, PANEL-n sections with
  widths, hatched 100 plinth, FAN FILTER / AIR VENT, -Q0 handle, HMI DISPLAY), PANEL SIDE VIEW (FM), PANEL INNER GA
  (plates from `elec_plc.pack`: 60 x 100 horizontal / 80 x 100 side cable ducts written in them (WM 40 / 60), device
  boxes -F / -K / -Q / -U with ratings, pink DIN rails, R Y B N busbar chamber when the incomer > 63 A, EARTH BUSBAR,
  gland zone, dimensions, blue note box with busbar / earth / DIN rail / duct sizes), then CONTENTS, SLD, incoming,
  motors (wire numbers on every segment nR1 / nR2 / nR3, motor block kW / VOLTAGE / AMPS / connection, "TAG-"),
  control, PLC pages. `elec_plc_draw.ga_plan` / `draw_ga_out` / `draw_ga_in`.
  **I/O card + PLC arrangement as EPLAN (user 2026-11-04 "io card ga and design should be same like eplan"):** every
  DI / DO / AI / AO page draws the module as on WTT-0871: one dashed outline across the page (`_card_box`, dash scale 8),
  every terminal of the card (push-in square + screw circle, numbered 1..n; ET200SP always 16, other cards their channel
  count, min 8; `_term_xs`), the vendor address "I0.0:" under the used terminals only, the big "8DI" / "16DQ" type,
  a divider line, the order code + ERP item and the make ("SIEMENS") in the lower band, card L+ / M terminals at the
  right end wired through -X4 to the rails; DI / AI card in the lower half (function texts below it), DO / AO card on
  top (function texts above it, reading up). PLC ARRANGEMENT = front views only, no table (`_mod_head`: make logo,
  SIMATIC / family, rotated CPU / IM name, LK / P1R / P2R, X80 24VDC plug 1L+ 1M 2L+ 2M, MAC ADDRESS, IP below;
  `_mod_io`: "DI 8x24VDC ST", DIAG, label window, .0-.7 LEDs, PWR, order code, address range, push-in terminal block),
  "-A0 -A1 .." above each module. `elec_sld.Canvas.ln(dashed=...)`: True = scale 3 (mechanical linkages), a number
  = its own scale (the template is imperial, DASHED 0.5 / 0.25 - the old 0.2 printed solid).
  **VFD pages as the EPLAN library (user 2026-11-04 "vfd diagram also same like eplan library"):** every VFD feeder
  gets its own power page as in the WTT-0871 FILTRATION VFD PANEL (`elec_sld.motor_pages` / `draw_vfd`, page
  description "HPP-A301 HP PUMP-I"): R Y B taps -> -Qn MPCB -> -LRn line reactor (housing -> nPE arrow to the earthing
  page) -> -Un drawn as the maker's macro from `elec_vfd.LIB` (YASKAWA GA700 as 0871, DANFOSS FC 202 = default make,
  ABB ACS580, SCHNEIDER ATV630, DELTA C2000, SIEMENS G120): every power / control terminal with the maker's names and
  group labels, relay contacts, logo, series, kW, the on-board switches and ports (EMC filter, DIP S1/S4/S2, jumper S5,
  RJ45, USB, keypad) -> -X1 nU nV nW PEn -> -W0n core colours -> motor with frame earth.  Hard-wired PLC signals leave the
  drive terminals as interruption arrows with address + page.col (RUN from -SRn 11/14, RUNNING / HEALTHY to DI,
  SPEED REF from AO, FREQ FB to AI; Modbus D+/D- to the network page).  A submersible on a VFD wires its PTC through
  -X2 nT1/nT2 + -W0nA 2x0.5 into the drive's thermistor input (no -R2 relay, no thermistor page entry, no BOM relay:
  `elec_vfd.thermistor_on_drive`).  The role map in `elec_vfd` feeds the control page run terminals, the I/O list
  devices ("-U1 M1/M2", "-U1 04/05") and the ferrule list.  Star-delta / soft starter stay on the 10-column pages.
  **Electrical team review 2026-11-03 (handwritten list, all applied):** no TABLE OF CONTENTS and no SINGLE LINE
  DIAGRAM pages (the 0871 set has neither; `meta["toc"]` brings the contents page back on request); POWER CIRCUIT pages
  hold **10 contactors** (one column per DOL circuit, two for star-delta / VFD / soft; `SLOT = COLW`, `SLOTS = 10`,
  conductor pitch 6); **no PE bus** on the power pages - the earth starts at the -X1 PEn terminal, runs as the GNYE core
  and ends on the motor **frame earth** (`_frame_earth`), never into the motor winding; star-delta bridges from the MPCB
  output to the delta contactor (and delta output to star contactor) are nested, B highest, no crossing; the NC contact
  symbol is the 0871 one (`_nc_sym`: stub to the right, blade from the lower terminal resting on it); **page references**
  under every DI contact tag (`_dev_xref`: coil page.col, MPCB page.col, thermistor relay, -K0) and the SR relay
  contact references **at the bottom** of the DO page (`_xref_table` at y 74); relay A1 wire reaches the coil (A1 gap
  fixed); **PLC +/- wiring**: every DI / DO / AI / AO page has L+ and M rails (M L+ PE on AI), the card's own L+: / M:
  terminals at the right end of the card box wired through -X4 to the rails (`_card_sup`), DI contacts fed from L+ via
  -X4 and a distribution line, AI 2-wire transmitters + from L+, - through a 100 mA fuse; **PLC addresses** per
  vendor on the channel wires, in the card box and the PLC ARRANGEMENT module / table (`elec_plc._addr` /
  `_vendor_addrs`: S7-1200 I0.0 / Q0.0 on-board, SM from I8.0 / Q8.0, IW96 / QW96; ET200SP I0.0..; Beckhoff %IX0.0 /
  %QX / %IW / %QW; Inovance X0..X7 X10.. octal); cable **core colours** on every cable marker (thermistor BK BK BK,
  JB 24 V RD BK GNYE, 230 V RD BK GNYE); **ferrule list** `elec_ferrule.ferrule_rows(panel, goto)` -> `<PROJECT>-FERRULE
  LIST.xlsx` (one sheet per panel: wire no = ferrule text both ends, from / to device:terminal, size, colour, circuit,
  page.col; power nL1.. / nU nV nW / PEn, 230 V Cn1 Cn2.., PLC wires carry the address) + the same sheets appended to the
  starter workbook, `/api/elec/ferrule/<job>`; **GA as 0871**: outer GA = front view with doors (a section >= 1000 mm
  has two), FAN & FILTER UNIT / FILTER UNIT boxes on the first door, H1-H3 / HMI / S1-S3 / S4-S6 / S0 labelled on the
  last door, side view beside it (0Q1 on the side wall of a wall-mount box, on the first door of a floor-mount one),
  plain-text legend "H1 - R PHASE INDICATION" (no separate side-view page any more); inner GA = ducts written short
  ("60X100"), row heights dimensioned at the left, terminal legend "X0 - INCOMING SUPPLY / X1 - MOTORS / X2 -
  THERMISTOR / X3 - INSTRUMENTS / X4 - 24VDC / X5 - 230VAC / X6 - FLOW METER" (`terminal_legend`), notes box below it;
  **JB drawing** = junction box set as 0871 JB-1..5 (`elec_plc.is_jb`: a panel flagged `jb`, named JB-n or with
  instruments and no motors; UI "+ Add junction box" in the Panels step, then move instruments / valves / flow meters
  into it in step 4): TITLE, INNER GA, PLC ARRANGEMENT, INCOMING SUPPLY (24 V DC 3x1.5 and 230 V AC 3x0.5 from the main
  panel -> -X8 / -X9 -> -1F1 10 A / -1F2 6 A -> L+ M PE / Ph Ne 1PE arrows), PLC CONNECTION (-X8:2/102 -> -F1 / -F2
  2 A -> coupler 1L+ 1M 2L+ 2M, P1R/P2R Ethernet -> TSW030 switch ports: main panel, flow meters, transmitter box;
  switch + - PE), the I/O card pages, PNEUMATIC VALVES (L+ -> -SRVn 11/14 with the DO page.col -> -X2 -> solenoid
  x1/x2 -> -X2 -> M, 10 a page), FLOW METERS (fuses -F9.. -> -X5 -> EMFM + - 22 23 RTU -> RS485 A/B on -X5 -> RS485 TO
  ETH converter with 120 ohm termination, 4 a page), TRANSMITTER BOX (Ph / Ne / 1PE -> -F17 / -F18 5 A -> -X6 ->
  multi-channel transmitter, pH / ORP / DO / COND / TURB sensors on its channels); a JB has no incomer / CTs / meter /
  transformer / SMPS / door devices in its plate items and BOM (`is_jb` guards in `plate_items` / `bom`);
  `meta["main_panel"]` = the first motor panel (named on the JB incoming page). UI: one **Download PDF** button
  (full set, EPLAN, made automatically at the end of the job - "single click PDF"); the WTT theme views stay in the
  small select with their own "Download this view"; "Ferrule list .xlsx" beside the starter workbook.
- It calls the same scripts as the workflow above (costing_tool, parse_projection, ro_items, se_build,
  make_mr); fix behaviour there, not in the page. Keep it bound to 127.0.0.1. After editing `ui/src`,
  run `npm run build` in `ui/` and restart `ui_app.py`.

## What "good" looks like

- Numbers match WTT practice: Mini RO table for 20-100 KLD; 6-7 m3/h per 8" x 6E vessel (10 for raw
  water); stage taper like 18:8:4:2; pressure ratings rising by stage; velocities 1.2 m/s suction,
  2.4 m/s delivery; SS316L SCH-5/10, PVC-U PN10 before the HPP on Mini RO; Grundfos CRN HPP with VFD.
- The 3D model uses WTT library parts (Protec/Pentair vessels, SS316L pipes with `LL` length, Grundfos
  pumps, cartridge filter) and labelled placeholders only where no part exists. Generated tubes are
  solid bars when Solid Edge refuses a hollow profile; the custom property `SHAPE` says so.
- Drawing on the WTT A3 template: plan, elevation, end, iso, parts list, DWG NO and DESCRIPTION filled.
- The MR uses WTT item-code grammar (`PVFRP8IN300PSI6E...`, `PASMESS316S10DN40-1 1/2INERW`, ...); say the
  ERP item master is the authority.
- You never claim a design is final: the designer routes piping and the process engineer confirms the
  IMSDesign projection.

## When things go wrong

- Share unreachable: check `Test-Connection 10.15.5.57` and the share name (it has a space).
- Solid Edge dialog or hang: it is hidden; `Get-Process Edge` and stop it, then re-run. Keep
  `DisplayAlerts = False`. `.selock` next to a file means someone has it open: copy, do not edit.
- A library part path moved: `find_reference.py --query "<name>"` to locate it, then fix `LIB` in `se_build.py`.
- API specifics (constants, verified calls, gotchas): `references/solidedge-api.md`.
- Where things are on the share and naming conventions: `references/share-map.md`.

## Files

- `scripts/ro_sizing.py` - prompt parsing + process/mechanical sizing -> design.json
- `scripts/find_reference.py` - search the share index; `--standard` prints the curated anchors
- `scripts/index_share.py` - crawl the share into `cache/share_index.json`
- `scripts/se_common.py` - Solid Edge COM helpers (connect, place, make tube/pipe/cylinder, draft, walk tree)
- `scripts/se_inspect.py` - dump an existing assembly (tree, BOM, size, props, STEP)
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
- `scripts/se_build.py` - generate the skid assembly + STEP + GA drawing + bom.json (live in the user's Solid Edge)
- `scripts/ro_mini_piping.py` - RO90 Mini RO builder: native frames, equipment by ports, routed piping with fittings
- `scripts/ro_train_piping.py` - large multi-stage train builder: paired columns + manifolds, stage headers, pump banks, instruments, permeate, reject
- `scripts/se_piping.py` - router (routes, elbows, tees, in-line components, matrix placement)
- `scripts/se_ports.py` - port measurement of library parts/sub-assemblies, cached in `cache/fittings.json`
- `scripts/copy_reference.py` - clone a standard skid folder under a new drawing number (Revision Manager rename optional)
- `scripts/make_mr.py` - MR workbook in the ERP bulk-edit layout
- `scripts/parse_projection.py` - IMSDesign projection PDF -> design.json
- `scripts/costing_tool.py` - client for the Proposal App RO Standard API (auto-login from `.env`, extract-pdf, proposals) -> design.json
- `scripts/ro_items.py` - complete RO Standard item tree + hydraulic / frame tables (no prices) from design.json
- `scripts/elec_starter.py` - electrical starter calculation (proposal -> panels -> feeders, WTT workbook)
- `scripts/elec_sld.py` - single line + power wiring diagrams in BricsCAD from the calculation
- `scripts/build_elec_template.py` - WTT electrical A4 sheet template from the WTT-0447 panel DWG
- `scripts/ui_app.py` + `ui/` - Flask API + React app (see "The UI")
- `references/ro-design-rules.md`, `references/share-map.md`, `references/solidedge-api.md`


## As code (wtt_design package)
This skill is part of the `wtt` plugin. Its rules and scripts are also code in the plugin's `wtt_design`
package; the plugin root is two folders above this SKILL.md (`<plugin>` below).
- `python <plugin>/wtt.py tools --skill wtt-ro-design` lists this skill's scripts; `python <plugin>/wtt.py run wtt-ro-design/<script> ...` runs one.
- `python <plugin>/wtt.py rules` prints every WTT design rule with its ID.
