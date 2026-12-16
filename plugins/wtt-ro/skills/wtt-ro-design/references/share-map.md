# WTT design share map

Root: `\\10.15.5.57\Design share` (the share name contains a space; `\\10.15.5.57\Design` does not exist).
Roughly 340,000 design files. `scripts/index_share.py` builds `cache/share_index.json`; `scripts/find_reference.py` searches it.

## Where RO designs live

| What | Path (relative to root) | Notes |
|---|---|---|
| RO90 "Mini RO" standard family | `PROJECT(2026)\RO90\` | 20 / 60 / 80 / 100 / 250 KLD, plus `DATA SHEET`, `GAD`, `MINI RO` (P&ID dwg/pdf), `DOCUMENTS` |
| RO90 20 KLD 3D | `PROJECT(2026)\RO90\RO-20-KLD\ro-090\WTT-RO-090-000.asm` (top), latest parts in `REV-04(03-09-2025)`, `NEW RO`, `NEW RO 2.0` | 4" x 1-element vessels x 6, Grundfos CRN 1/3 |
| RO90 60 KLD 3D | `PROJECT(2026)\RO90\RO-60-KLD\3D DESIGN\WTT-RO60-090-00-00.asm` | 8" x 1E x 4, CRN 5-22 |
| RO90 80 KLD | `PROJECT(2026)\RO90\RO-80-KLD` | data sheets only (CRN 5-29 / 5-32); use the 100 KLD model as the 3D base |
| RO90 100 KLD 3D | `PROJECT(2026)\RO90\RO-100-KLD\3D DESIGN\WTT-RO100-090-00-00.asm` | 8" x 1E x 6 (2 stages x 3), CRN 10-14/10-16; 11 sub-assemblies, see below |
| RO90 250 KLD 3D | `PROJECT(2026)\RO90\RO-250-KLD\3D-DESIGN\REV-03` (236 files), MR list `WTT-RO90-250KLD-MR -LIST.xlsx`, P&ID in `..\P&ID` | SS304 piping, 20 m3/h cartridge filter |
| Mini RO working folder (older copy) | `DHIVAKAR\MINI RO-00\` | capacity table xlsx, outer-dimension pdf, IMSDesign sheets (`DESIGN SHEET`), P&IDs per capacity, long-lead MR csv |
| Large RO projects (2025) | `PROJECT (2025)\WTT-0850 AK SPINTEX RO`, `WTT-0765 VARDHAMAN`, `WTT-0805-VARDHMAN BRINE REMOVAL PLANT`, `WTT-0528-SACHIN CETP 25MLD`, `WTT-0526 AK SPINTEX` | pipe sizing workbooks, pump lists, vessel lists, IMSDesign PDFs |
| Large RO projects (2026) | `PROJECT(2026)\WTT-0774 GM GREENTECH` (2 MLD RO + raw water RO + reject RO, vessel arrangements), `WTT-0871 GUETERMANN` (200 KLD RO + reject RO), `WTT-1045 ...` | |
| Older projects | `PRASATH\WTT-0524-SACHIN\...`, `DHILIP S\PREM KUMAR_WORK\PROJECT\WTT-0447-BILWARA SPINNERS` | Creo-era files (`.prt.N` versions are skipped by the indexer) |
| RO with CIP full assembly drawing | `WTT-0447-RO-WITH-CIP_ASM.pdf` (50 MB) | |
| Vessel array standards | `WTT-STANDARD\VESSEL ARRANGMENT-OVERALL DATA\` | `WTT RO Pressure Vessel overall data'-01.pdf` lists stage/vessel/PSI arrays of 14 projects; per-project arrangement PDFs |
| RO membrane puller | `WTT-STANDARD\WTT-RO-PULLER\WTT-RO-PULLER-01.asm` | |
| Equipment item code lists | `WTT-STANDARD\Equipment item code list\*.xlsx` | clarifier, cooling tower, DAF, lamella, screener, thickener |

## Libraries (Solid Edge parts)

| Library | Path | Contents |
|---|---|---|
| Pressure vessels | `SE LIBRARIES\RO PRESSURE VESSEL\PROTEC\{300,450,600,1000,1200,1500} PSI\` and `...\PENTAIR\...` | `PROTEC_PV_300PSI_STDPORT_6E.par` (8" x 6E, length 6.563 m along Y, OD ~0.29 m incl. ports), multi-port variants named by port pattern (`1D5D`, `1G3G5E7E`, `2D4D6D8D` ...). Letters: D=DN40, E=DN50, F=DN65, G=DN80 |
| Mini RO vessels | `DHIVAKAR\MINI RO-00\RO-100-KLD\3D DESIGN\PV_300PSI_2D6D_1E.par` (8" 1E, 1.5 m along Y), `DHIVAKAR\MINI RO-00\RO-20-KLD\RO_END_Port _01.par` (4" 1E, 1.12 m along X) | |
| Frames | `SE LIBRARIES\FRAMES\{SQUARE TUBE, REC TUBES, L-ANGLES, C-CHANNEL, FLAT BAR, I CHANNEL}\..._SS316` | fixed-length stubs (150-200 mm), no length variable; `WTT-SE NEW LIBRARY\REFERENCE MATERIAL\FRAMES LIST.xlsx` is the stock size list |
| Pipes | `SE LIBRARIES\SE PIPES\SS PIPES\SS316L\SCH_{05,10,40}\PIPE_DN{nn}_SS316L_SCH_10.par`, `...\PVC-U PIPES\ASME\PIPE_DN{nn}_PVCU_ASME.par`, also CPVC/PPH/PVDF | each pipe has variable `LL` = length (m) and `Diameter_1` |
| Fittings (new library) | `WTT-SE NEW LIBRARY\{SS316L,SS316,SS304,PVCU,C-PVC,PVDF,FRP,MS}\SCH-xx\{ELBOW,REDUCER,END CAP,STUBEND,PIPE,PI-PT}` | plus `FASTENER`, `GASKET`, `INSTRUMENTS` (flow meters, pressure gauges, PT 0-2 .. 0-250 bar), `VALVES` (AGV ARV BFV BV DIAPHRAM FOOT GATE GLOBE KGV NEEDLE NRV PBFV PBV Y-STRAINER) |
| Fittings (old library) | `SE LIBRARIES\{ELBOW,TEE,REDUCER,FLANGE,MTA,FTA,GROOVE PIPE,VICTAULIC COUPLING,CLAMP,BASE PLATE,...}` | |
| Equipment | `EQUIPMENT\{CATRIDGE FILTERS,BAG FILTER,TANK,AGITATOR,DAF,...}` | cartridge filters 17/27/100/130/160 m3; tanks 180-2000 L (Creo versions + .par) |
| Pumps | Grundfos CRN parts inside project folders, e.g. `...\RO-100-KLD\3D DESIGN\CRN10-16_A_FLEXICLAMP_...par`, `...\RO-20-KLD\REV-04...\CRN3-27_A_P_A_V_HQQV.par` | Grundfos data sheets in each `DATA SHEET` folder |
| Draft templates | local `C:\Program Files\Siemens\Solid Edge 2026\Template\WTT\TEMPLATE.dft` (A3, 10 sheets, title block text boxes: DRAWN BY / CHECKED / APPROVED / DESCRIPTION / DWG NO / WEIGHT / MATERIAL), share copies in `DHIVAKAR\WTT\`, `GUHAN\WTT\` | |
| Solid Edge settings | `PROJECT (2025)\Solidedge settings\*.sepref`, `PROJECT (2025)\SOLID EDGE ISSUES\FILE LOCATIONS.docx` | |

## Naming conventions

- Project number `WTT-nnnn`; drawing numbers `WTT-nnnn-<system>-<sub>-<rev>`; the RO90 family uses `WTT-RO100-090-00-00.asm` (top) and `-01-00 ... -11-00` for sub-assemblies, `-02-01` for sub-sub.
- RO100 sub-assemblies: 01 vessel rack + HPP + frame, 02 base frame + cartridge filter + rotameter panel + control panel, 03 PVC-U feed line, 04 feed/CIP line with solenoid valves (SS316L SCH10 DN40), 05 CIP recirculation, 06 reject, 07 permeate (DN25), 08 permeate manifold with solenoid valves, 09 drain DN15, 10 (empty), 11 sampling DN15.
- Parts carry custom properties `description`, `SIZE`, `MOC`, `STD`, `TYPE`, `PN-CLS-SCH` which feed the parts list and MR.
- MR item codes are concatenations of the technical description, e.g. `PVFRP8IN300PSI6EMP3INNIL...`, `ROMBWHYDCPA5-44IN`, `PASMESS316S10DN40-1 1/2INERW`, `SQTISOSS31650X503MMERW`, `HPPRORW2000...`. See `scripts/make_mr.py`.
- P&ID tags: HPP-01, CF-301, PV 1S A..F / 2S, SV 301-309 solenoid valves, BV 301-312, GV 301-302, PT 301-304, RM 301-303, pH 301-302, DP 301-304 dosing pumps, TK-CIP-301.
- Folders named BACK UP / BACKUP / TRASH / SEV / REV-0x / OLD DESIGN hold superseded copies; the index flags them `backupish` and the finder lists them last.
