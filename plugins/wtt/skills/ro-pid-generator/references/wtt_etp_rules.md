# WTT standard - effluent pre-treatment P&ID rules (sheet -100)

Rules confirmed against approved WTT sheets (WTT-0774-1000 water jet rev 01,
the yarn dyeing pre-treatment sheet, WTT-1045-900). They apply on top of the
generic library; the datasheet decides what exists, these rules decide how it
is drawn.

## How each unit hands over to the next (pre-treatment hydraulics)

The connection type between units is fixed by the WTT standard, not chosen
per project:

1. Screener to lifting pump sump: **overflow** down the channel.
2. Lifting pump sump to the downstream system: **pumped** (submersible
   lifting pumps).
3. Equalization system to the downstream system: **pumped** (EQ transfer
   pumps through the dosing spool).
4. Distribution / denitrification tank stands **0.5 m above the biological
   tanks**, so it discharges to them by **overflow** over a weir box; draw it
   raised by that much above the biological tank top.
5. Biological tanks to the clarifier / lamella clarifier feed tank:
   **overflow**.
6. Clarifier feed tank to the clarifier / lamella clarifier: **off the tank
   floor**, a straight pipe from the bottom of the feed tank into the
   clarifier - not a side connection at mid height. With feed pumps, the
   delivery header **drops to base level** at the downstream edge of the feed
   tank and runs low; it never crosses over the clarifier bridge.
7. Clarifier / lamella clarifier to the SRS tank: **through the bottom**
   (hopper underflow); the line stays at base level and enters the SRS tank
   at its floor, not at mid height.

### Pump headers

- A pump set's **common delivery header carries the duty flow of all working
  pumps**, not one pump: 2W+1S at 125 m3/hr = DN200 at 250 m3/hr, while each
  riser stays DN150 at 125 m3/hr. The duty count comes from the W in the
  pump qty ("2W+1S").

### Sheet panels (WTT-0774-100)

- **Legend**: the full WTT symbol set, always, in **four columns** at the top
  right under a blue "EQUIPMENT SYMBOLS" heading - not only the symbols the
  sheet happens to use.
- **Valve / instrument schedule**: S.NO | TAG NO | DESCRIPTION | QTY.
- **Equipment schedule**: S.NO | EQUIP NO | DESCRIPTION | MOC | QTY |
  CAPACITY. Machines only (pumps, blowers, mixers, diffusers). The
  DESCRIPTION is the **generic type** - "SUBMERSIBLE PUMP", "SURFACE MOUNT
  PUMP", "SCREW PUMP", "AIR BLOWER", "FLOW MIXER", "FINE BUBBLE DIFUSSER" -
  and the **QTY column carries the duty** ("1W+1F+1S", "2W+1S", "2W"), not a
  count. The service name is not repeated there; the tag identifies it.
- **Tag schedule**: S.NO | TAG NO | DESCRIPTION | QTY, holding the E- items
  and the tanks. Identical consecutive E- items are grouped ("E 102-103 |
  DOUBLE COOLING TOWER ( 2 FAN PER COOLING TOWER ) | 02"), and every RCC
  tank, the clarifier tank included, is one row: "T 101-110 | TANKS - RCC |
  10". Non-RCC vessels (MS hoppers and the like) get their own row.
- **Title block**: CUSTOMER / SUBJECT / DESCRIPTION rows, then **one row of
  seven cells** - DATE, SCALE, FORMAT, SHEET, PROJECT NO, APPROVAL,
  NATIONALITY - then DRAWN BY / CHECKED BY / VERIFIED BY / APPROVED BY
  (initials), then DRAWING NO + REV, then the WTT logo and address.

### Schedule tag format

- Tag numbers in the schedules read `PREFIX 101` for one and
  `PREFIX 101-109` for a range - "BFV 101-109", "SBP 101-103", "AB 101-102",
  "LHB 101-106" - never "BFV-101 TO 109" or "SBP-101/103".
- Schedule cell text is fitted to its column (shrink, then clip); keep
  equipment descriptions short enough to read at 5.5 pt.

### Sludge dewatering water

- Water from dewatering goes back to the **equalization tank** by default, or
  to the **lifting pump sump** when the project asks - an input, not a fixed
  rule. This applies to the thickener overflow, the belt press drain tank
  overflow and the drain tank pumps alike. It does **not** go to the clarifier
  feed tank, and the drain tank pumps do not return into the belt press; belt
  washing is the flushing pump's duty (DN15, WTT scope).

### Separate sludge handling sheet (-1700)

- When the project needs it, sludge handling is its own sheet with **17xx
  tags** instead of the block on the pre-treatment sheet. Otherwise the
  pre-treatment block stands. The -1700 standard carries:
  named sludge sources with limit valves, each DN and flow, into a common
  SS316L-SCH05 header (SS316L to PVC-U change marked at the tee);
  **VR-1701 vertical reactor with AGT-1701 agitator**, polymer DN15-PVC-U-PN10
  through a BV, and a DN15 SS316 reactor drain to a TRENCH;
  **E-1701 dynamic thickener** (vendor package, drawn blue) - thickened sludge
  DN100-PVC-U-PN10 to the press, filtrate DN20-SS316L-SCH05, overflow
  DN50-PVC-U-PN10 to the equalization tank;
  **E-1702 belt press system** with a dump truck for cake;
  **T-1701 belt press drain tank**, RCC with a conical hopper, fed by the
  DN100-PVC-U-PN10 drain header and overflowing DN80-SS316L-SCH05 to the
  equalization tank;
  two pump sets off the drain line, each BV suction -> NRV -> BFV delivery:
  **SMP-1701/1702** (DN40) and **OIP-1701/1702** (DN25 suction, DN40
  delivery), joining a DN65 header through BFV-1703.

### Air line sizes

- Small air branches are sized by velocity with **no DN25 floor**: 8 m3/hr to
  a sludge or SRS tank is DN15-SCH05-SS316L, as on WTT-0774-100. Air **vent**
  pipes stay DN25 with a DN25 BV.

### Valve symbols

- Pneumatic actuators (PBV, PBFV domes) are drawn in the same ink as the
  rest of the valve, not in a highlight colour.

### Circular clarifier - the four flows (WTT-0774-100)

- **Feed in**: enters the structure through the base on the upstream side and
  **rises inside the centre column** into the centre feed well (drawn as a
  separate green pipe in the standard, OD HDPE-PE100 on the external run).
- **Clarified water out**: off the peripheral launder / scum box on the
  **downstream** side, down and across to the clarifier permeate tank (or an
  off-sheet flag when there is none). SCH05-SS316L at gravity velocity.
- **Sludge underflow**: from the hopper floor, KGV, PN10 PVC-U / HDPE, at base
  level into the SRS tank floor.
- **Scum / drain**: off the launder scum box, DN sized at 10 % of flow, down
  to a **TO SAND BED** flag.
- There is **no clarified-water line from the clarifier into the SRS tank**;
  the SRS tank takes the underflow only.
8. SRS tank to the distribution / denitrification tank or the biological
   tank: **one flow** (a single RAS line at the SRS pump flow).

## Train and layout

- Order: (sand bed, client scope) -> screener -> lifting pump sump -> [DAF] ->
  equalization tank -> inline dosing -> [DAF] -> distribution **or**
  denitrification tank -> biological tanks -> clarifier feed tank -> clarifier
  -> SRS tank -> (clarifier permeate tank) -> sludge thickener(s). Hollow-fibre
  MBR replaces everything after the biological tank (see
  `wtt_mbr_hollow_fibre.md`).
- **Lifting pump sump**: RCC tank with the davit hoist (LH) and hoist base on
  the wall, level floats LF H and LF L, and the submersible lifting pumps
  (quantity from the datasheet flow basis, e.g. 1W+1S, 2W+1S, 3W+1S). Each
  riser carries a flow arrow, the DN label rotated beside it, an NRV with its
  balloon, and the two-line spec / flow label; the risers join one delivery
  header above the tank. The inlet carries the CUSTOMER / WTT battery limit.
- **DAF as the next system after the lifting sump** is drawn the same way
  every time: the delivery header runs into a scalloped cloud titled
  "REFER DAF P&ID" above it, holding the DAF tank drawn in full - RCC walls
  and a twin (W) hopper floor in concrete hatch with a drain stub under each
  hopper, the inlet baffle, the level scale, the skimmer drive and flights -
  with a flange pair where the line passes through each wall and the label
  "DAF System" (or DAF - 01 / DAF - 02 in series) under the tank. The BGP
  note sits under the cloud. Pumps, scum and sludge equipment stay on the
  DAF sheet (-1400).
- DAF position comes from the datasheet: a **DAF feed pump** in the pump table
  puts the DAF after the EQ (EQ pumps feed it); no DAF feed pump puts the DAF
  before the EQ, fed by the lifting pumps. It varies project to project.
- **After the DAF the stretch is always the same**: equalization tank ->
  inline dosing spool -> distribution tank carrying the cooling tower(s) ->
  biological tank I -> biological tank II. Every one of these is an RCC tank
  with its air vent pipe (BV at the top), its fine bubble diffuser grid with
  the quantity and grid MOC written inside, and its air drop off the blower
  header with a BFV. The distribution tank keeps that form on every project
  that has one: diffusers, cooling tower on the wall, inlet at the bottom of
  the upstream end, outlet to the biological tank through a KGV.
- Denitrification tank replaces the distribution tank when the datasheet has
  "Denitrification": submersible flow mixers (qty from "No of Mixer") and
  **no diffusers and no air at all** - everything else about the tank stays
  as the distribution tank, including the cooling tower(s) on top of it. RAS
  and clarifier-feed recirculation return to it, and the outlet to the
  biological tank is by **overflow** (weir box), not by pipe or pump.
- Return lines into a tank (thickener overflow, lamella overflow, belt press
  drain tank overflow) drop in from the top: the source is named across the
  top of the tank and the DN / flow runs down the drop.
- Clarifier feed tank has pumps only when the datasheet lists a clarifier feed
  pump; otherwise gravity to the clarifier.
- The sheet starts with the screener. **Rotary brush screener (E-101)** is
  drawn to the WTT symbol, no deviation: the inlet channel in elevation with
  a deck slab over it; a central vertical shaft from above the drive down to
  just off the channel floor, capped top and bottom; the gear / drive box on
  the deck, offset to the left of the shaft, with a bearing block and hub;
  a deck support frame running right from the shaft with the walkway grating
  at its left end; an inclined brush arm through the hub, flat-capped at its
  upper-left end and reaching the screen at its lower-right end; the curved
  screen basket sweeping from the shaft foot up to the right end of the frame;
  the spray / wiper assembly and the screenings discharge chute through the
  deck at the right; a small rotation arrow above the arm; the E-101 tag box
  above-right of the shaft. **Bar screener (E-101)**: steeply inclined screen drawn
  as two rails with rungs, foot on the channel floor and head above the
  channel top; at the head a sprocket (concentric circles), the gear box, the
  motor with its rounded end cap, and the horizontal discharge chute under
  them; it stands in an RCC channel joined to the lifting sump.
- Submersible pump risers carry the full valve spec written down the line,
  "DN150, PN10, CI+NBR", with the NRV symbol on the riser and its balloon to
  the side of it.
- Screener width follows the flow rule (see Sizing), and the inlet carries the
  CUSTOMER / WTT battery-limit marker: open triangle on the customer side,
  filled triangle on the WTT side, with the limit line crossing the pipe.
- Effluent text and CUSTOMER marker in magenta; client-scope items (sand bed,
  existing tanks, customer blowers) in magenta clouds / lines.
- Sand bed tank (customer scope) sits above the lifting sump, takes clarifier
  scum, sludge-tank overflows and drain water, and drains into the sump.

## Sludge thickeners - on the pre-treatment sheet

- The thickeners downstream of the SRS tank belong to the **pre-treatment
  sheet**, not to a sludge sheet. Each is an RCC hopper tank with a
  picket-fence stirrer (T-tag, capacity CONFIRM until the datasheet gives it).
- **Biological sludge thickener** is always drawn when sludge handling is in
  WTT scope. Inlets: SRS excess sludge (KGV on the SRS delivery header) and,
  when a DAF exists, a flag "FROM DAF SYSTEM (REFER -1400)" with the DAF
  sludge flow.
- **Chemical sludge thickener** is drawn **only when the project opts for it**
  (datasheet lists "chemical sludge thickener"). Its inlet is a flag "SLUDGE
  FROM SBRS LAMELLA & CTS LAMELLA & CTS TANK DRAIN" (text and flow per
  project, SS316L).
- Inlet flags stack on the open side of the hoppers, each dropping into its
  own tank. Overflows of both thickeners join and run to one flag "OVERFLOW
  TO <clarifier feed / equalization tank>" (PVC-U, gravity).
- Thickened sludge: a ball valve (DN50 minimum) under each hopper on a common
  PVC-U header flagged **"TO BELT PRESS FEED PUMPS (REFER -1000)"**, or "TO
  SLUDGE DEWATERING (CLIENT SCOPE)" in magenta when dewatering is the client's.
- Pre-treatment small air lines (SRS tank, clarifier feed tank, lifting sump,
  sludge tanks): **DN25 minimum**, taken as a flag "FROM BIOLOGICAL AIR BLOWER
  HEADER LINE" with a BV at the tank.

## Sludge dewatering - on the pre-treatment sheet by default (WTT-0675-100)

- Unless the project opts for a **separate sludge handling sheet**, the belt
  press train is drawn on the pre-treatment sheet below the thickeners:
  thickened sludge header (DN50 PVC-U) -> **screw pumps 1W+1S** (BV DN50 on
  suction, NRV + BV on delivery) -> **static mixer** with polyelectrolyte
  dosed just upstream (cationic and anionic preparation units, 3-compartment
  tank with agitators, dosing pumps DN25 PVC-U 2.5 m³/h, raw water DN15 from
  the flushing pump, WTT scope) -> **belt press** -> sludge cake to trolley /
  disposal. Belt press drain (DN100 PVC-U) and poly unit drains (DN25) go to
  the **belt press drain tank** (MS hopper): overflow DN100 to the lamella /
  clarifier feed tank, side outlet to **SMP pumps 1W+1S** (BV DN40 + NRV)
  back to the belt press, hopper underflow BV DN50 to the screw pump suction
  header. Belt press model and flows are per project - CONFIRM.
- **Separate sludge handling sheet (-1000)** only when opted (or a dynamic
  thickener project, -1700): the pre-treatment sheet then ends in a flag "TO
  BELT PRESS FEED PUMPS (REFER -1000)" / "TO DYNAMIC THICKENER (REFER -1700)",
  and nothing from the sludge sheet is repeated on -100. Client dewatering:
  magenta client-scope flag.
- Cooling tower symbol (WTT standard, E-tag): two plinth bands at the bottom,
  the body carrying the tag box, the inlet collar above it (split by a line,
  and where the feed line enters from the side), a flared transition and the
  fan stack on top. It stands on the distribution / denitrification tank wall
  and the feed runs through all towers.
- Submersible flow mixer symbol (FM-tag, denitrification tank): motor with
  cooling fins at the back, bracket with the lifting lug arching over the
  housing, tapered housing and the propeller at the front, tag ("FM - 101")
  written below it. **The mixers are mounted off the side walls**, motor
  against its own wall and propeller facing the middle of the tank - the one
  on the left points right, the one on the right points left - never floating
  in the centre, and nothing is piped to them: no line runs from the
  cooling tower or the deck down to a mixer. Each mixer has a lifting hoist
  base: one bracket on the inlet-side wall carrying the LHB balloons stacked
  with "TO" between them (LHB-103 TO 104). LHB numbers run in sequence,
  unlike the valve and instrument balloons.
- Thickener tank (WTT standard): rectangular RCC tank with an internal sloped
  hopper floor, overflow weir notches at the top corners, inlets dropping from
  the top, overflow and thickened sludge taken out through the outlet wall.

## Pumps, hoists, valves

- **Pump type by tank (WTT standard)**: submersible pumps only in the lifting
  pump sump, the equalization tank and the SRS tank. Every other pumped tank -
  clarifier feed, clarifier permeate, and the rest - uses surface-mount pumps
  (SMP) drawn beside the tank: suction off the tank floor through a butterfly
  valve, pump, then NRV and a butterfly valve on delivery, with the pipe spec
  "DN<d>, PN10, SS316 CI+NBR" beside it. It varies on some projects, so the
  datasheet wins where it names a type.
- Air blowers are tagged with the rest of the equipment (AB-101, AB-102 ...),
  each with a VFD / star-delta box above it, PRV, NRV, the WTT | SUPPLIER
  flange break and a BFV ("DN<d>, PN10, CI\CI"), then a **pneumatic butterfly
  valve (PBFV) on the common header for each blower**, labelled "DN<d> PN10".
  Header gauges: BV tapping with PI and PT (0 to 2 bar).
- The acid dosing line runs from a chemical box, through a pneumatic ball
  valve (PBV) and flanges, into an **injection quill (IQ)** at the inline
  dosing unit; it is labelled "DN15 <MOC> - PN10" with "Q=<n>LPH" above it.
  The MOC is per project (CPVC on WTT-0675, PVDF on WTT-0774).

- Submersible pumps: NRV on delivery only. Surface pumps: BV (< DN40) / PBV
  (>= DN40) on suction and delivery + NRV.
- **Every tank with submersible pumps gets a hoist base (LHB)** on the wall
  beside the pumps; the hoist itself (LH, davit on its base) is drawn once, on
  the lifting sump, when the datasheet lists a lifting hoist.
- Isolation / flow-control valves: **DN50 and above = knife gate valve (KGV);
  below DN50 = gate valve (GV)**. RO reject: automatic globe valve / globe
  valve (rule to be supplied with the RO design).
- Check valves (NRV): the symbol is two end bars with a diagonal from the
  upstream end to the downstream end finishing in an arrowhead (flow
  direction). The end marks follow the type: **DN40 and above flanged**
  (ball check or swing check) = single bars; **DN25-DN32 threaded ball check**
  = double bars; **above 16 bar up to 63 bar welded axial type** = dots.
  Same body symbol, only the end connections change. Submersible risers carry
  the DN beside the valve and an NRV balloon (NRV 1001, 1002 ...) below-left.
- Dosing line order on the EQ pump delivery: pumps -> EMFM -> KGV -> inline
  dosing unit (PTFE) -> static mixer -> pH sensor -> tank. CPVC only on the
  dosing spool, SS316L before and after.
- Level floats, DO sensors, PI/PT: only what the detail datasheet lists
  (an EQ "pressure gauge on blower delivery" is on the air line, not the pump).

## Diffusers and air

- Diffuser grid MOC per project: SS316L (SCH05), PP-GF (PPG), OTT PIPES or
  LATERAL PIPES, chosen
  separately for the tanks and for the biological tanks ("Diffuser Grid MoC"
  in the datasheet).
- Air demand when not given: biological tank diffusers x 4 m³/h, **every other
  tank diffusers x 1 m³/h**. Air header from lobe blowers: VFD -> PRV -> NRV ->
  WTT/SUPPLIER flange -> BFV; header PI + PT (0-2 bar); DN25 BV air vent in
  every aerated tank. **The air vent pipe runs from its BV at the top of the
  tank all the way down and attaches to the diffuser grid line.**

## Sizing

- Screener width by the sizing flow (design + future, with cushion):
  <= 2150 m³/d 600 mm, <= 4600 800 mm, <= 7000 1200 mm, <= 9000 1500 mm.
  "Expandable to" in the capacity is the future flow.
- Line sizes by velocity: pumped 2.35 m/s, suction 1.2, gravity 1.0, sludge
  gravity 0.3, air 19.5.

### EMFM range

- The range is the meter's **minimum to maximum flow, taken from the detail
  datasheet** when the datasheet gives it; print it as given, e.g.
  `Q: 7-12 M3/HR`.
- With nothing in the datasheet, band it around the duty flow: **0.7 x flow
  to 1.2 x flow**. A 10 m3/hr line therefore reads `Q: 7-12 M3/HR`, and
  83.33 m3/hr reads `Q: 58-100 M3/HR`. Never print a range starting at 0.

## Tag numbering (WTT-0675-100 standard)

- Tanks `T-101, T-102 ...` in flow order, listed in the schedule as one row
  ("T-101 TO T-111"). Equipment `E-101 ...` (screener, cooling towers,
  clarifier mechanism, poly units, belt press). Pumps by type: submersible
  `SBP-101/102`, surface `SMP-101/102`, screw `SP-101/102`, dosing `DP-101`.
  Blowers `AB-901, AB-902 ...`.
- Valves and instruments each carry **their own tag number**: a running
  counter per type starting at 101, in the order they appear along the train
  (BV-101, BV-102 ...; NRV-101 to 103 on the lifting pumps, 104 to 106 on the
  equalization pumps, and so on). No two balloons of the same type share a
  number. Every valve on the sheet gets a balloon. The schedule lists each
  type once as a range, e.g. "NRV-101 TO 114" with the quantity.
  Pneumatically actuated valves are shown in green.
- Pipe labels run on two lines: spec first (`DN100-SCH05-SS316L`), flow under
  it (`Q=75m³/hr`); on vertical runs the two sit side by side, rotated.
- DO sensor range is per project (`0-5ppm` on WTT-0675, `0-8ppm` on
  WTT-0774); diffuser grid MOC is SS316L-SCH05, PP-GF, OTT PIPES or LATERAL PIPES.

## Title block

- Subject and description are per project (e.g. "WATER JET PLANT P&ID",
  "3MLD + (3MLD) PRE TREATMENT SYSTEM"); default "EFFLUENT TREATMENT PLANT
  P&ID" / "PRE TREATMENT SYSTEM (n KLD)".
- DRAWN BY / CHECKED BY / VERIFIED BY / APPROVED BY are **inputs**, one
  field each; the concerned person's name is entered separately per cell
  and is never assumed. Blank prints "-".
- SCALE is 1:1, FORMAT A3, APPROVAL "FOR APPROVAL", NATIONALITY INDIA.
- The equipment schedule has no DN column yet - it will be shared in a
  later revision of the detail datasheet.
- H2SO4 (and other pre-treatment dosing) sources are drawn as a plain box
  on the same sheet, not as an off-sheet cloud: if it is pre-treatment it
  is shown in the same P&ID. Sheet numbering (-100 vs -1000,
  tag per line vs per segment) is not yet standardized - keep the tool's
  numbering until WTT issues the standard.
