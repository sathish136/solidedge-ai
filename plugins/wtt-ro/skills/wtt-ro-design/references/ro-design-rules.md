# WTT RO design rules (extracted from the share, 2026-10-27)

These are the numbers WTT actually uses, pulled from their IMSDesign runs, capacity
tables, pipe-sizing workbooks and vessel arrangement sheets. `scripts/ro_sizing.py`
encodes them. Treat the output as a preliminary basis: the process engineer's IMSDesign
projection and the designer's review are the authority.

## 1. Capacity, flows, hours

- Capacity is quoted in KLD (m3/day of permeate) or MLD. Mini RO runs 20 h/day; large plants 24 h/day.
- Permeate (m3/h) = KLD / hours. Feed = permeate / recovery. Reject = feed - permeate.
- RO90 Mini RO table (source `DHIVAKAR\MINI RO-00\table for capacities...xlsx`):

| KLD | Feed m3/h | Permeate m3/h | Connected kW | kWh/m3 | Skid L x W x H (m) | Vessels | HPP |
|---|---|---|---|---|---|---|---|
| 20 | 1.11 | 1.0 | 5 | 2.45 | 1.25 x 0.7 x 1.4 | 6 x 4" 1E, 300 PSI | CRN 1-27 (1.7 m3/h @ 12.7 bar, 1.5 kW); CRN 1-30 with cushion |
| 60 | 3.33 | 3.0 | 9 | 1.35 | 1.7 x 0.8 x 1.55 | 4 x 8" 1E | CRN 5-22 (5.83 @ 11.5, 4 kW); CRN 5-26 with cushion |
| 80 | 4.44 | 4.0 | 9 | 1.02 | 1.7 x 1.45 x 1.56 | 5 x 8" 1E | CRN 5-26 (6.94 @ 11.9, 4 kW); CRN 5-32 with cushion |
| 100 | 5.56 | 5.0 | 12 | 1.08 | 1.7 x 1.45 x 1.4 | 6 x 8" 1E (2 stages x 3) | CRN 10-14 (7.96 @ 12.1, 5.5 kW); CRN 10-16 with cushion |

- 100 KLD IMSDesign (DRO-90, brackish well high-fouling, 3 yr, 25 C): raw 5.56 m3/h, permeate 5.0, recovery 62.8 % per pass with 2.4 m3/h concentrate recirculation giving 90 % system recovery, HP pump 7.96 m3/h @ 12.1 bar, average flux 22.4 lmh, CPA5-LD 3 + 3 elements (1 x 3M + 1 x 3M), HCl dosing to pH 6.0, NaOH post-dosing, specific energy 0.67 kWh/m3.

## 2. Membranes and flux

- Hydranautics: CPA5-LD-4040 (4", 7.9 m2) for 20 KLD; CPA5-LD-8040 / LX40 (8", 37 m2) for 60-100 KLD; PRO-XR1 (stage 1) and PRO-LF1 (later stages) for industrial waste trains; 6 elements per 8" vessel on large plants, 1 element per vessel on Mini RO.
- Design flux (3-year, fouling factor 0.7-0.8): brackish well 22 lmh; industrial waste (MF/UF pretreated) 16.5 lmh; raw water ~18; reject RO ~12.
- Stage flux and beta from WTT-0850 (2 MLD, 94 % recovery, 5000 ppm): stage 1 18.7 lmh, stages 2-4 14.3 / 13.4 / 10.7 lmh; beta <= 1.2.
- Per-vessel feed flow: 6-7 m3/h (RO, 6E vessels), 10 m3/h raw water RO, 5.3-5.7 m3/h reject RO, 6 m3/h NF.

## 3. Vessel arrays and pressure ratings (vessel overall data sheet)

| Project | Train | Feed m3/h | Array (stage: PSI x vessels x elements) |
|---|---|---|---|
| WTT-0871 | RO 200 KLD | 13.8 | 300 PSI: 2 x 5E + 3 x 3E (single stage, arrays) |
| WTT-0871 | Reject RO | 10.5 | 450: 2 x 4E; 450: 1 x 3E; 450: 1 x 3E |
| WTT-0528 | RO 5.75 MLD | 292 | 300: 41; 300: 19; 450: 9; 600: 5 (all 6E) |
| WTT-0524 | RO 2 MLD | 102 | 300: 15; 450: 7; 450: 3; 600: 2; 600: 1 |
| WTT-0765 | Raw water RO 3 MLD | 160 | 300: 16; 300: 8 |
| WTT-0805 | NF 400 KLD | 24 | 450: 4; 450: 2; 450: 1 |
| WTT-0558 | Reject RO 300 KLD | 17 | 1000: 3; 1500/1800: 2 |
| WTT-0675 | RO 1.5 MLD | 81 | 450: 11; 600: 6; 1000: 3; 1500: 2 |
| WTT-0711 | RO 0.5 MLD | 27 | 300: 3; 450: 2; 600: 1; 1000: 1 |
| WTT-0447 | RO 1.2 MLD | 70 | 450: 10; 1000: 4; 1000: 2; 1500: 2 |
| WTT-0774 | RO 2 MLD | 100 | 300: 14; 300: 6; 600: 3; 600: 2 |
| WTT-0774 | Raw water RO 1.2 MLD | 60 | 300: 6 + 3 + 2 (arrays) |
| WTT-0774 | Reject RO | 26.7 | 1000: 4; 1200: 2; 1800: 1 |
| WTT-0850 | Main RO 2.82 MLD | 125 | 300: 18 (PRO-XR1); 450: 8; 600: 4; 1000: 2 (PRO-LF1), inter-stage boosters |

Rules of thumb used by `ro_sizing.py`: stage vessel counts halve roughly each stage (per-stage recovery 0.60, 0.52, 0.50, 0.42); pressure rating rises with stage (300 -> 450 -> 600 -> 1000 -> 1500 PSI for industrial waste; 300/300/450 for brackish and raw water); inter-stage booster pumps for industrial/reject trains (stage 2 feed ~23 bar, stage 3 ~34 bar, stage 4 ~50 bar in WTT-0850).

Vessel side ports (multi-port Protec/Pentair, port pattern like `1G3G5E7E`): D = DN40, E = DN50, F = DN65, G = DN80, sized for the flow passing through that port at <= 2.4 m/s. Rack pitch 300 mm for 8" vessels (2100 x 2200 mm rack for 4 x 6 vessels in WTT-0765), 6 rows max; feed manifold on one side ("FM side"), valves on the other.

## 4. Pumps

- HPP: Grundfos CRN (SS316) with VFD; Mini RO models above. Large: CR 185-4 (125 m3/h @ 15 bar), CR 45-5 (49.7 @ 26 bar, inter-stage), CR 20-14 (24 @ 37 bar), CR 10-17 (12 @ 53 bar) from WTT-0850; CRN 95-5 for 3 MLD raw water RO (WTT-0765).
- Feed pump before cartridge filter: 4 bar, CI/SS316 (SMP-301/302 in WTT-0850).
- CIP feed pump: NK 80-160, 168 m3/h @ 3.5 bar for 3 MLD plant; CIP via HPP on Mini RO.
- Dosing: antiscalant 1 LPH, H2SO4/HCl 10 LPH, caustic 2 LPH (100 KLD); citric 20 LPH + caustic 15 LPH to CIP tank; LDPE/PTFE M8 hose.

## 5. Pipe sizing (WTT workbook `PIPE SIZING RO SYSTEM.xlsx`)

- Velocity limits: pump suction 1.2 m/s; delivery / pressure lines 2.4 m/s; permeate ~1.5 m/s.
- Material SS316L ERW ASME; schedule SCH-5 for low pressure (feed suction/delivery, permeate, CIP), SCH-10 for HPP delivery (12-20 bar) and Mini RO SS lines, SCH-40 / higher for 25-55 bar stage feeds (RO-250 used SCH-160 DN25 seamless for the HPP line).
- PVC-U PN10 for feed before HPP and permeate on Mini RO; SS316 SCH-10 after HPP; SS316 SCH-05 permeate/reject.
- Wall thickness check per ASME B31.3 with 0.8 mm corrosion allowance, 12.5 % mill tolerance, E = 0.8, allowable stress 16.7 ksi.
- Mini RO line sizes (100 KLD P&ID): feed DN50 PVC-U PN10 (9 m3/h max), HPP delivery DN40 SS316 SCH10, permeate DN25 SS316 SCH05, concentrate recirculation / reject DN20 SS316 SCH05, drains and sampling DN15/DN8.
- Electro (solenoid) valve sizes, RO90 family:

| Line | 20 KLD | 60 KLD | 80/100 KLD | PN |
|---|---|---|---|---|
| RO feed before HPP | DN25 | DN40 | DN50 | PN10 |
| CIP feed | DN25 | DN50 | DN50 | PN10 |
| RO feed after HPP | DN20 | DN40 | DN40 | PN20 |
| CIP recirculation | DN20 | DN40 | DN40 | PN20 |
| RO permeate | DN15 | DN25 | DN25 | PN10 |
| CIP permeate | DN15 | DN15 | DN15 | PN10 |
| RO reject | DN15 | DN20 | DN20 | PN20 |
| CIP reject | DN20 | DN40 | DN40 | PN20 |

## 6. Skid construction

- Frame: SS316 square tube 50x50x3 (Mini RO) with 50x30x3 rectangular cross members, 30x30x3 for instrument panels; larger racks 75x75x3 / 80x80x3 / 100x100x3. Adjustable feet SS304 M16 x 100/200 mm, 450 kg. Fasteners SS316 M6/M8/M12/M16.
- Stock sizes (FRAMES LIST.xlsx): square 30/50/75/80/100 x 3 mm; rectangular 50x30, 50x25, 60x30, 60x40 x 3/5 mm; flats 25-100 x 3/5; angles 20-75 x 3/5.
- Mini RO skid envelope: 20 KLD 1250 x 700 x 1400; 60 KLD 1700 x 800 x 1550; 80 KLD 1700 x 1450 x 1560; 100 KLD 1700 x 1450 x 1400 mm (vessels stacked 2 high on 80/100).
- Cartridge filter 5 micron PVC-U (Mini RO, 2" union housing) or multi-cartridge SS housing (17-160 m3/h) for large plants; CIP tank 150-250 L LLDPE (Mini RO), 500 L+ for large plants; control panel on skid.
- Instruments: PT at HPP suction/delivery and reject (0-7 / 0-10 / 0-25 bar), rotameters on feed/reject/permeate, pH on feed and permeate, conductivity on permeate; EMFM on large plants.

## 7. Deliverables of a design package (what the agent should produce)

1. Design basis (process numbers, array, pumps, line sizes) as markdown and in the MR workbook "Design basis" sheet.
2. 3D assembly in Solid Edge with STEP export, saved under the project folder with its parts.
3. GA drawing (plan, elevation, end view, iso) on the WTT A3 template with parts list, as .dft and .pdf.
4. MR item list workbook in the ERP bulk-edit layout (Item Code, Item Name, Description, Technical Description, Quantity, UOM, Drawing No).
5. A note of what is preliminary and what the designer still has to do (piping routing, valves, instruments, panel, nesting drawings).
