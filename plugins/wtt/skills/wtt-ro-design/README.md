# WTT Design Studio

Engineering design automation for WTT International water / effluent treatment plants.
One saved proposal from the WTT proposal tool drives every module: the engineer picks the proposal,
checks the sizing the tool derived, and the drawings, 3D models, workbooks and videos are generated
live in the CAD applications on the same PC.

| Tab | What it makes | Engine |
|---|---|---|
| RO 3D | RO / mini RO / reject RO skid assembly, GA drawing, MR / BOM | Siemens Solid Edge 2026 (COM) |
| Civil layout | Tentative general arrangement: WTT standard common-wall RCC block, schedule, notes | BricsCAD (COM) |
| P&ID | System-wise P&IDs on the WTT-0871 sheet standard | BricsCAD |
| HF Drawing | Hydraulic flow sheets, system wise, with the animated "Hydraulic" player | BricsCAD / Design Studio player |
| Electrical | Starter calculation -> EPLAN-style MCC drawing set (WTT-0871 concept) + workbook | BricsCAD + openpyxl |
| 3D animation | Skid build-up and flow videos, equipment animations | Solid Edge |

## Screenshots

### Civil layout

The sizing step: every tank with its retention hours (from the proposal tool where the engineer typed them,
else the WTT brief), depth, area and basis. Hours are editable and the areas follow.

![Civil layout - tank sizes](docs/screenshots/ui-civil-tank-sizes.png)

The generated tentative general arrangement: one compact common-wall RCC block, number callouts, schedule
with water volumes, retention notes, title block. Drawn live in BricsCAD, saved as DWG + PDF + XLSX.

![Civil GA block](docs/screenshots/civil-ga-block.png)

### Electrical

Starter calculation per panel: feeder list from the proposal, starter type, MPCB / MCB switchgear,
contactor, OLR, cable, glands and the panel incomer with CTs and energy meter.

![Electrical - starter calculation](docs/screenshots/ui-electrical-starter-calc.png)

The drawing set follows WTT's 2026 EPLAN concept: single line diagram, main incoming, power circuits
with MPCB + contactor per motor, 230 V control circuit, PLC inputs / outputs, network, panel GA.

![Electrical - single line diagram](docs/screenshots/electrical-sld.png)

![Electrical - power circuit](docs/screenshots/electrical-power-circuit.png)

![Electrical - PLC inputs](docs/screenshots/electrical-plc-inputs.png)

### P&ID

One sheet per system, lines coloured by service, equipment symbol legend, valve / instrument / equipment
lists in the sheet.

![P&ID - RO system](docs/screenshots/pid-ro-system.png)

### Hydraulic flow drawing

Flow sheet per system with the pump flows from the proposal; lines leaving a sheet end in a box naming
the next sheet.

![Hydraulic flow sheet](docs/screenshots/hydraulic-flow-sheet.png)

### RO 3D

The skid assembly built from the WTT part library in Solid Edge: vessel array, HPP, cartridge filter,
dosing, piping, frame.

![RO 3D skid](docs/screenshots/ro-3d-skid.png)

### 3D animation

Skid build-up and water flow recorded in Solid Edge; equipment animations (screener, cooling tower).

![RO skid animation](docs/screenshots/animation-ro-skid.jpg)

![Screener animation](docs/screenshots/animation-screener.jpg)

## Layout

- `SKILL.md` - the design rules (the skill file the agent follows)
- `scripts/` - Python 3.10 automation (`python -I`): sizing, costing-tool client, Solid Edge / BricsCAD drivers, Flask UI server `ui_app.py`
- `ui/` - React + Vite front end (`npm run build` -> `ui/dist`, served by `ui_app.py` on 127.0.0.1:8765)
- `templates/` - WTT drawing templates (DWG / DFT)
- `references/` - design briefs and standards notes
- `assets/` - logos and UI images
- `docs/screenshots/` - the images above

## Run

```
cd scripts
python -I ui_app.py          # http://127.0.0.1:8765/app
```

Credentials (costing tool / ERP) live in a local `.env` next to `SKILL.md` and are not part of the repo:

```
WTT_COSTING_URL=...
ERP_USER=...
ERP_PASSWORD=...
```

Requirements: Windows, Python 3.10 with pywin32 / openpyxl / requests / Flask / Pillow, Node 18+ for the UI build,
Solid Edge 2026 and BricsCAD installed and licensed on the same PC.
