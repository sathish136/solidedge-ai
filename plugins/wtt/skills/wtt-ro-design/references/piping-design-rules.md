# WTT piping design rules (MECH-Design > Piping design)

User's design consideration points, 17-11-2026 (authoritative; follow them over any default):

1. **Make the 3D sketch fully constrained** using dimensions and 3D IntelliSketch relationships.
2. **A routing path may be used** instead of (or as) the 3D sketch (XpresRoute path segments / PathXpres).
3. **Go to the piping route, select the pipe size from the input and apply it to the 3D sketch.** The elbow is taken
   automatically from the library based on the pipe selection.
4. **Every valve or EMFM is installed the proper way, with its required fittings.**
5. **Where a reducer is needed, size it from the pipe sizes** on each side.

## Status in the code (17-11-2026)

| Rule | Implemented | Where / notes |
|---|---|---|
| 1 | Partly | `mech_piping_se.py` stage 1: connect + AddHV on every leg + locked start point (Points3D + AddLock) + length dims on X/Y legs. Open: `Dimensions.AddLength` on a Z leg reads 0; editing a dimension Value does not drive the sketch via API. |
| 2 | API verified only | `asm.LineSegments.Add` + `Occurrences.AddTube` work (bent tube). Not yet a path option for rigid pipe + elbows. `Sketch3D.AddRoutePath` (PathXpres-like) untested. |
| 3 | Yes | `pipe_catalog.py` (pipe -> elbow, SR/LR), stage 2 router, stage 3 mates. |
| 4 | Yes (stage 2) | Inline items per route (table; P&ID / line-list import still to do). `inline_catalog.py` picks the WTT set (EMFM, PBFV, KGV, SCV, 3-way flanged) or the welded-end part (PBV 2/3-way WE, axial NRV). `inline_place.py` places it heads-up / actuator-up and AUTO-ADDS missing stub ends (user choice 17-11-2026; library sets untouched). EMFM 5D / 2D and bottom-to-top checked. Tested live: EMFM DN50 + PBV + NRV + reducer + PBV DN40 route. Stage 3 mates for items: not yet (route stays grounded). |
| 5 | Yes | `REDUCER` item with "to DN": concentric reducer of the pipe's material / schedule; all later pipes and elbows switch size. |

**Sketch drives the pipes** (user, 17-11-2026: "if I edit the 3D sketch, the pipe needs to update"):
`mech_piping_se.update_from_sketch(run_dir)` reads each route sketch (named by route id) from the open assembly,
re-plans with the new points (inline items keep segment + distance from segment start), deletes ONLY that route's
recorded occurrences (`occ_names` in run.json; relations go with them) and rebuilds stages 2(+3) in the same assembly.
The sketch is never modified. Verified live: legs 600/1000/700 -> 800/1300/700 gave pipes 749/1198/649 mm, 11
relations all solved, second update = no change. Triggers: UI "Update pipes from edited sketch" and the PIPING LINK
console (`piping_link.py <run folder>`, polls every 2 s, UI "Start live link"). An edit that fails the checks (e.g. a
leg off-axis, items no longer fit) leaves the parts as they were and reports why. Each rebuild adds new hidden assembly
planes for elbow alignment (old ones are left; harmless).

Library finding (17-11-2026): WTT-0774 sets are incomplete - EMFM-DN50-EN(WTT) has NO stub ends (flange placed directly
on the gasket, so an added stub lap overlaps it by 1.6 mm), PBFV-DN50-ASME(WTT) has ONE stub end. The generator adds
the missing ones (SS316L SCH05 for (WTT)/PN10 sets, SCH10 otherwise) and logs it.

## Rules that apply to point 4 (from earlier user corrections, see memory)

- **EMFM (E+H)**: heads-up (transmitter on top), display to the operating side, 5D straight upstream / 2D downstream,
  pipe always full; horizontal runs or vertical bottom-to-top only; stacked lanes >= 350 mm pitch. EN(WTT) flanges by
  rating, stub end SCH05/10/40 for PN10/16/25-40, gasket EPDM (normal) / SS316 metallic (HP).
- **Valve end type** (welded / flanged) is a per-project condition from the user; 3-way below DN100 welded end.
- **Flanges**: ASME lap-joint, CL150 up to 20 bar, CL300 above; normal / CIP lines ASME(WTT) + SCH05 stub + PN10 valve;
  HP lines ASME + SCH10 stub + PN16+. Lap-joint flanges SS304, stub ends SS316L. Gaskets: none at SCV / PBFV;
  EPDM / SS316 metallic at pumps, meters, KGV, flanged 2/3-way. Bolting: hex bolt + nut + 2 plain washers (ASME B16.5).
- **NRV**: axial welded normally; > DN100 within PN16 swing check (SCV flanged set). Pump discharge: pump -> NRV -> PI/PT.
- **Valve sets** (valve + stub ends + flanges + gasket + bolts as one .asm) live in
  `\\10.15.5.57\Design share\PROJECT(2026)\WTT-0774 GM GREENTECH\3D DESIGN\3D CAD FILES\<TYPE>\<TYPE>-DN<nn>-<STD>\`;
  build a missing size in the same pattern there (allowed folder).
- **Supports / space**: clamp on the spool each side of every valve or meter, heavy valve body support (SQ 50x50x3),
  actuator + limit-switch box envelope 130.5 x 111 x 142 mm + 50 mm clear, nothing above the frame top.
