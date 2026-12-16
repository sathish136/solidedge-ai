# WTT standard - hollow-fibre MBR system P&ID (sheet -900)

Reference drawing: WTT-1045-900 rev 03 (Maharaja Shree Umaid Mills, 500 KLD ETP,
12-02-2026). Use this sheet whenever the datasheet gives a **hollow-fibre** MBR.
A ceramic / submerged MBR uses the other -900 layout (buffer tank, AGT,
membrane tank, permeate pumps, degasser) and keeps the clarifier train on the
pre-treatment sheet.

## Where it sits in the plant

- Hollow-fibre MBR is fed **directly from the biological tank**. On the
  pre-treatment sheet there is **no clarifier feed tank, clarifier, SRS or
  clarifier permeate tank**; the MBR tank and permeate tank are shown as a
  ghost in a "REFER MBR P&ID (-900)" cloud.
- Sequence: biological tank -> MBR tank -> (permeate pump) -> MBR permeate tank.
- Sludge recirculation: from the MBR tank back to the **distribution tank**
  (or the denitrification tank when the project has one) at **4 x plant flow**.
- Ceramic / submerged MBR (e.g. "Submerged Ceramic MBR", "CTS MBR" in the
  datasheet): the clarifier train stays and the clarified water goes to a
  clarifier permeate tank -> transfer pumps -> MBR buffer tank.

## Membrane data (supplier design sheet)

The supplier sheet gives: module type (e.g. PSH 1800-44 = 44/44 membrane rows,
1,800 m² per module), number of installed trains, installed modules per train,
empty module positions per train, total installed modules and membrane area,
maximum MLSS in the membrane tank (12 g/l). On the P&ID:

- one **module** = one cassette drawn in the MBR tank; one **train** = one
  cassette line with its own feed valve and permeate header (trains are drawn
  side by side in the tank, labelled TRAIN 1, 2 ...);
- net permeate = total membrane area x net flux (WTT-1045: 1,800 m² at
  11.6 LMH net = 20.8 m³/h for 500 KLD; MBR rated 27 m³/h = 15 LMH; permeate
  pump 54 m³/h = 30 LMH during filtration);
- the equipment list carries "n TRAIN x m MODULE x area m² (total m²)" and
  the net flow; the notes carry the net flux and the MLSS limit.
- **Per project, never assumed:** whether the permeate pump and blower sets
  are common or one per train; the permeate pump flow (flux); the
  recirculation flow and pump count (2W+1S at 4 x Q on WTT-1045); any second
  inlet such as "COLLECTION TANK". Take them from the project datasheet; when
  one is missing, draw the WTT-1045 value and mark it CONFIRM.

## Equipment on the sheet (tags 9xx)

| Tag | Item | Rule |
|---|---|---|
| T-901 | MBR tank, RCC (red = civil by client when so scoped) | LT on the tank; overflow nozzle "OVERFLOW (HANDLING - CLIENT SCOPE)" |
| MBR-901 | Hollow-fibre cassettes (e.g. PSH 1800-44) | net permeate = plant flow / 24 |
| AB-901/902 | Scouring air blowers, lobe, 1W+1S, VFD | BFV on each, common header with BV + PI + PT (0-1 bar), two DN150 drops into the tank, each with a pneumatic BFV |
| OIP-901..903 | Recirculation pumps, surface mount, 2W+1S | total 4 x Q; suction BFV per pump, NRV + BFV on each delivery; common delivery header -> KGV -> "DT TANK" flag |
| | Excess sludge branch | tee on the recirculation header, BV, SS316L -> HDPE transition, to sludge thickener / dynamic thickener |
| BT-901 | Bubble trap, SS316L vessel on the permeate header | DN40 vent with pneumatic BFV back to the MBR tank |
| SMP-901 | Permeate pump, VFD (SMP-902 store standby) | pneumatic BFV on suction, BFV on delivery, sampling ball valve on delivery |
| T-902 | MBR permeate tank, RCC | LF low + LF high, free board 600 mm |
| SMP-903/904 | Backwash pumps, VFD, 1W+1S | suction from the permeate tank with BFV, NRV + BFV on delivery, pneumatic BFV on the backwash header |
| TK-DT-901 + AG-901 | Citric acid tank (250 L) with agitator | DP-901 dosing pump -> BPV -> DN15 PVC-U -> NRV at the backwash line |
| TK-DT-902 | Hypochlorite tank (1200 L) | DP-902 (CEB, DN15 PVC-U) and DP-903 (maintenance, 8 mm PP hose), each with BV + Y-strainer + BPV |

Flows on the reference (500 KLD, Q = 20.8 m³/h): permeate pump 54 m³/h,
backwash 54 m³/h, recirculation 2 x 41.5 = 83 m³/h (4Q), MBR net 27 m³/h,
blowers 1147 m³/h (880 Nm³/h), citric 85 LPH, hypo CEB 435 LPH, hypo
maintenance 14 LPH. These ratios are WTT-1045 values, not rules: every project gives its own.
When the datasheet is silent the sheet is drawn at permeate pump 2.6 x Q,
backwash = permeate pump, recirculation 4 x Q, excess sludge 3 % of Q, each
flagged CONFIRM.

## Instruments and valves

- Instruments: LT 901 (MBR tank), LF 901/902 (permeate tank), PI/PT 901 (air
  header, 0-1 bar), PI/PT 902 (permeate suction, -1 to 2 bar), EMFM 901 on the
  permeate line after the bubble trap, SBV 901 sampling on the permeate delivery.
- Valves: pneumatic BFV on membrane feed, scouring air drops, permeate header,
  bubble-trap vent, permeate pump suction and backwash header; manual BFV on
  blower outlets and pump deliveries; NRV on every pump delivery; KGV on the
  recirculation delivery (DN50 and above = knife gate, below DN50 = gate valve);
  BPV + Y-strainer on each dosing line; BV on drains / instrument tappings.
- Permeate / backwash line: SS316L SCH-05 with PVC-U spools at the chemical
  injection points.

## Line sizing (WTT velocity rule)

pumped 2.35 m/s, pump suction 1.2 m/s, gravity 1.0 m/s, sludge gravity
0.3 m/s, air 19.5 m/s; nearest standard DN above the velocity. Excess sludge
branch minimum DN40. Line tags 900-01, 900-02 ... in flow order.

## Datasheet mapping (ERP detail datasheet)

- System name containing "hollow" -> hollow-fibre layout; any other "MBR"
  system -> ceramic layout.
- Pumps under the MBR system: "permeate" -> permeate pump flow, "backwash" ->
  backwash flow, "recirc" / "sludge transfer" -> recirculation (x2 when
  2W+1S), "blower" -> scouring air.
- Parameters under the MBR system: "Module Type", "Membrane Area per Module",
  "Number of Installed Trains", "Installed Modules per Train", "Maximum MLSS".
- Dosing under the MBR system: "citric" -> CEB acid; hypochlorite rows: the
  larger flow is the CEB dose, the smaller the maintenance dose.
