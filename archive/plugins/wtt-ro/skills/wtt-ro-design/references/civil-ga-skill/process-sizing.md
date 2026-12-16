# Process sizing basis

## Contents

1. Authority and units
2. Default operating basis
3. Retention and height table
4. Calculation formulas
5. Fixed and capacity-based details
6. Scheme selection
7. Known ambiguities and audit rules

## 1. Authority and units

Use this as a baseline when the user has not supplied an approved tank schedule. A project schedule always wins. Distinguish:

- flow, `Q`, in `m3/day`;
- operating flow, `q = Q / operating_hours`, in `m3/hour`;
- working volume, `V = q * retention_hours`, in `m3`;
- plan area, `A = V / SWD`, in `m2`.

Treat schedule values labelled `Water Volume` as working volumes, not plan areas. Model geometry is in metres. Use centreline plan areas for packing, then disclose that clear internal dimensions are smaller by the wall thickness.

## 2. Default operating basis

- Main biological train: 24 operating hours/day. One supplied workflow table prints 20 hours for the biological row while its written calculation and the repeated main-train convention use `Q/24`; keep the `Q/24` basis unless an approved project schedule explicitly overrides it.
- MBR/RO train: 20 operating hours/day.
- RO recovery: 97% unless the scheme or approved proposal states otherwise.
- Standard SWD: 8.0 m with 0.5 m freeboard.
- Heavy biological load: 72 hours only when stated, when a matching approved precedent requires it, or after confirmation. Otherwise use 48 hours.
- One biological tank for `Q <= 500 m3/day`; two equal tanks for `Q > 500 m3/day`.

The supplied drawings sometimes round scheduled volumes. Carry full precision through calculation and round only schedule display values.

## 3. Retention and height table

| Unit | Retention | Sizing height | Flow basis |
| --- | ---: | ---: | ---: |
| Lifting sump | 4 h | 4.0 m | `Q/24` |
| Equalization tank | 24 h | SWD | `Q/24` |
| Distribution tank | 3 h | SWD | `Q/24` |
| Biological tank total | 48 h standard; 72 h heavy | SWD | `Q/24` |
| Lamella feed tank | 1 h baseline | SWD unless fixed | `Q/24` |
| Lamella settler | 6 h | `SWD - 1.5 m` | `Q/24` |
| MBR buffer tank | 1 h | 1.5 m | `Q/20` |
| RO feed tank | 6 h | SWD | `Q/20` |
| RO permeate tank | 3 h | SWD | `(Q * recovery)/20` |
| RO reject tank | 3 h | SWD | `(Q * (1-recovery))/20` |
| Sludge return sump (SRS) | 1 h baseline | project-specific | `Q/24` |
| CRS lamella settler | 6 h | `SWD - 1.5 m` | `(Q * 10%)/20` |
| Sludge thickener | 1 h | 4.5 m | `Q/24` |

Reference sheets may use project-specific retention times. Copy those into the notes block when they drive the schedule.

## 4. Calculation formulas

Use these dimensionally consistent forms:

```text
q_main = Q / 24
q_downstream = Q / 20

V_lifting = q_main * 4
A_lifting = V_lifting / 4.0

V_equalization = q_main * 24
A_equalization = V_equalization / SWD

V_distribution = q_main * 3
A_distribution = V_distribution / SWD

V_biological_total = q_main * (48 or 72)
A_biological_each = (V_biological_total / biological_tank_count) / SWD

V_lamella = q_main * 6
A_lamella = V_lamella / (SWD - 1.5)

V_mbr_buffer = q_downstream * 1
A_mbr_buffer = V_mbr_buffer / 1.5

V_ro_feed = q_downstream * 6
A_ro_feed = V_ro_feed / SWD

q_ro_permeate = Q * recovery / 20
V_ro_permeate = q_ro_permeate * 3
A_ro_permeate = V_ro_permeate / SWD

q_ro_reject = Q * (1 - recovery) / 20
V_ro_reject = q_ro_reject * 3
A_ro_reject = V_ro_reject / SWD

q_crs = Q * 0.10 / 20
V_crs = q_crs * 6
A_crs = V_crs / (SWD - 1.5)

V_sludge_thickener = q_main * 1
A_sludge_thickener = V_sludge_thickener / 4.5
```

Calculate each tank as an independent audit row with: source flow, operating hours, retention, height, volume, area, schedule value, variance, and status.

## 5. Fixed and capacity-based details

### Screen trench

| Capacity | Width | Length | Area |
| --- | ---: | ---: | ---: |
| up to 2150 m3/day | 0.6 m | 4.5 m | 2.70 m2 |
| above 2150 to 4600 | 0.8 m | 4.5 m | 3.60 m2 |
| above 4600 to 7000 | 1.2 m | 4.5 m | 5.40 m2 |
| above 7000 to 9000 | 1.5 m | 4.5 m | 6.75 m2 |

Ask for a project design above 9000 m3/day.

### Wall thickness

- `Q <= 1000 m3/day`: 0.30 m.
- `Q > 1000 m3/day`: 0.50 m.

This is the supplied layout rule, not a structural design. A structural engineer must verify walls, foundations, joints, uplift, and retained-water loads.

### Fixed footprints and room details

- DAF tank: 2.0 x 5.0 m, nested in the lifting sump when the standard adjacency is feasible.
- Lamella feed tank: the written standard gives a 2.0 x 2.0 m starting footprint; override it when the approved schedule requires more volume.
- SRS: the written standard gives a 2.0 x 6.0 m starting footprint; override it when the approved schedule requires more volume.
- Screw press area: 4.0 x 5.5 m starting footprint.
- RO pump room: 4.0 x 6.0 m starting footprint.
- Blower/electrical block: 7.0 x 17.5 m with a 3.5 m electrical-panel strip.
- Walkway: 1.2 m wide.
- Distribution-tank centre opening: 1.84 x 1.84 m.
- Hopper centre opening: 0.30 x 0.30 m.

### Ceramic MBR stack geometry

- Stack: 0.75 m long x 0.71 m wide x 1.407 m high.
- Clearances: 0.20 m left/right; 0.30 m top/bottom; 0.085 m between stacks.
- Reference configuration: 4 stacks, 2 trains, 2 stacks/train.
- Tank count follows train count.

Compute a stack array by the number of rows and columns. Use the row count for vertical inter-stack gaps and the column count for horizontal gaps; the source document repeats `column` in one length formula and is dimensionally inconsistent.

## 6. Scheme selection

### Standard ZLD / MBR

Use the core train:

`screen/lifting -> equalization -> cooling/distribution -> biological -> lamella -> MBR buffer/tanks -> degasser/RO -> permeate and reject/evaporator`

Add the sludge branch from lamella/clarification to SRS, sludge thickener, and screw press.

Treat the supplied 1000 m3/day water-balance diagram as a process-sequence precedent only. Do not copy its flow, TDS, contaminant-removal recycle, or sludge-recycle figures into another capacity without an approved project water balance.

### MF

Expect a clarifier feed tank and circular clarifier before MF feed/backwash tanks and the MF skid. Keep the RO and dewatering service zones distinct.

### Hollow Fiber MBR

Expect multiple MBR trains and project-specific auxiliary streams. Do not invent HSRS, PVA, ammonia stripping, colour removal, or raw-water RO stages unless the schedule or selected precedent includes them.

### Conventional

Omit membrane tanks and membrane-specific pump rooms unless requested. Preserve equalization, biological treatment, clarification, sludge handling, and any tertiary system required by the proposal.

## 7. Known ambiguities and audit rules

The supplied calculation document contains several template errors or incomplete items:

- some downstream area equations cite the inflow variable instead of the retained-volume variable;
- the CRS equation cites an unrelated RO variable in one line;
- the workflow table and written formula disagree on biological operating hours; the formula uses the main-train `Q/24` basis;
- one SRS line prints `2 x 6 = 6 m2`; the footprint is `12 m2`;
- some RO permeate/reject rows divide hourly flow rather than retained volume by tank height;
- one MBR length expression uses the column count for a row gap and repeats right-side clearance where bottom clearance is required;
- the MBR-drain formula adds areas and wall thickness directly, which is dimensionally invalid unless interpreted as a footprint geometry;
- the chemical bulk-storage area is left blank;
- fixed lamella-feed and SRS footprints can conflict with scheduled volumes;
- some reference sheets use 95% rather than 97% apparent recovery after rounding or project-specific losses.

Resolve them as follows:

1. Enforce units on every equation.
2. Compute volume as flow times retention, then area as volume divided by the relevant liquid depth.
3. Size an MBR drain tank from the footprint beneath the buffer/train group only after that geometry is known.
4. Treat chemical storage and equipment rooms as proposal/vendor inputs when no footprint is supplied.
5. Show both calculated and scheduled values instead of forcing agreement.
6. Ask before accepting any deviation that materially changes retention, access, or process performance.
