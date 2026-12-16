# Siemens "XpresRoute (tubing)" (spse01695, 2010, 57 pp) - study notes

User-supplied manual, read in full 17-11-2026. UI training for ST-era Solid Edge (Velocity series). Page numbers =
PDF pages (printed numbers in brackets). Covers **bent tubing** (one continuous tube part with bends), not pipe +
separate fittings. API findings from the 2026 type library and a live test are at the end.

## Workflow (p9-10 [2-1, 2-2])
- Assembly > Tools > Environs > **XpresRoute**. Tube parts are designed in the assembly context, are **directed parts**
  (shown below a dashed line in PathFinder, p13) and are **fully associative**: when the path changes, the tube changes.
- 1) create a path, 2) Tube command assigns tube attributes along the path segments.

## Paths (p10-12 [2-2..2-4])
- **PathXpres**: automatic 3D path between two ports, **orthogonal to the default reference planes**. Ports must be a
  circular / elliptical edge, a segment endpoint or a sketch-element endpoint. Next / Previous cycle the solutions,
  simplest first, **max 5 segments** (p10, p57). Picking the front vs rear edge of a hole sets the direction the path
  leaves in (p29).
- **Line Segment / Arc Segment**: manual path; arcs connect to lines or arcs (p11). The part must be active to attach a
  segment to it ("Activate Part" button).
- **OrientXpres** (p11-12, p23-24): locks a segment to an axis (Z key cycles axes) or plane (X key cycles planes),
  C clears, drag the origin to move the triad. Line Segment tips (p49): key in x,y,z; click a model keypoint; L + pick
  to lock to a linear/planar element; O to offset from a keypoint or plane.
- Sketch geometry of an **assembly layout** can be the path (p12).

## Relationships and dimensions on paths (p13-15 [2-5..2-7])
- Four relationship types: **connect, coaxial, parallel, tangent**. Handles show on the segments; delete a handle or
  delete it in PathFinder to remove the relationship.
- **Axis Dimension**: along a principal axis between a segment and a reference (segment, principal plane, part edge).
  **Angle** between two endpoint-connected segments. **SmartDimension** for segment length or arc radius. Edit a value
  via Dimension Value on the command bar.

## Editing paths (p15-18 [2-7..2-10])
- **Move Segment** moves a segment in its attached plane and keeps its relationships and those of the adjacent
  segments. **Split Segment** keeps the relationships on the new segment and adds a connect at the split point
  (coaxial-with-port stays on the port side; axis dimension stays end to end; planar and parallel are kept).
- **Curve Segment**: a 3D curve tangent to the first and last segments, through midpoints / endpoints / all points.
  No end treatment on curve segments (p19).
- After editing a path: Tools > Links > **Update Relationships** to make the tube follow (p44).

## Tube (p18-19 [2-10, 2-11], p32-33)
- **Tube** command on one segment or a chain, with extents at both ends. **Tube Options**: material, outside diameter,
  bend radius, **minimum flat length**, wall thickness, Solid; defaults in Solid Edge Options > Tube Properties.
  File tab: template, new file name, new file location (bypassing the dialog uses the default folder, p33).
- A tube that breaks minimum flat length or bend radius gives a warning ("The bend radius is too large"); with OK the
  tube is **not placed** (p42).
- **End treatments**: None, Expand, Reduce, Close, Flange (inside/outside diameter, depth, angle, radius; p19, p48).
- Edit later: Edit Definition (options, path, extents); Open the tube part to add features (p19).
- Hide / Show Path on the shortcut menu; Draft: View Properties > Annotation > **Show Centerlines** for tubes (p19-20).

## Output (p20 [2-12], p56)
- **Bend Table** (Tools > Assistants): one ASCII .txt per tube with cut length and, per bend, feed length, rotation
  angle, bend radius, bend angle; Reverse Bend Order. Tube properties go into reports and parts lists automatically
  (`WriteTubeFilePropertiesForReportsAndPartsList` named for v12-and-older tubes).
- **Transfer** a tube to another assembly: the path is copied (not associative to the source path), parameters and
  path relationships are re-established if the port part is at or below the target level (p20-21).

## API: verified on this PC (Solid Edge 2026, 17-11-2026, throwaway assembly in the scratchpad)
- `asm.LineSegments.Add([x1,y1,z1], [x2,y2,z2])` (metres) creates XpresRoute path segments (`ArcSegments.Add(Start,
  End, PlanePoint)` also exists).
- `asm.Occurrences.AddTube(TubeSegments, PartFileName, TemplateFileName, IsSolid, Material, BendRadius, OuterDiameter,
  MinimumFlatLength, WallThickness, ExtendStart, ExtendEnd, AddConnectRelations, <5 start end-treatment values>,
  <5 end end-treatment values>)` - pass the segment objects as a Python list (24 arguments after it, no count).
  **WORKED**: 3 segments (300 / 500 / 400 mm, two 90 deg corners), DN25 OD 33.4 / wall 2.77, bend radius 50 mm ->
  tube part saved, envelope 533 x 417 x 317 mm, volume 308 cm3 (hollow). So native XpresRoute tubing IS licensed here;
  the earlier "AddTube refused" came from passing Sketch3D lines instead of tube segments.
- Tube object (from the occurrence): `OuterDiameter`, `WallThickness`, `Material`, `BendTable(CutLength, NumOfBends,
  FeedLength, RotationAngle, BendRadius, ReverseBendOrder, SaveToFileName, BendAngle)` (out-params; plain call raised
  type mismatch - not yet resolved), `SetBendRadius`, `SetEndTreatment`, `Path`, `AddSegment / RemoveSegment`.
- `Sketch3D.AddRoutePath(firstKeyPointObject, firstKeyPointType, secondKeyPointObject, secondKeyPointType,
  numberOfSpacePoints, arrSpacePoints, arrLines, dPortSegmentLength, vCoordinateSystem)` exists (PathXpres-like); untested.

## Implications for WTT
- For **bent tube** work (permeate hoses as SS tube, sampling / instrument lines, small-bore CIP tubing) native
  XpresRoute is now usable from Python: segments -> AddTube -> bend table. It is one continuous bent part, so it does
  not replace the RO header piping made of butt-weld pipes + elbows (that stays on se_piping + stage-3 mates).
- Bend radius and minimum flat length must fit every segment or the tube is not created: check segment length >=
  2 x (R x tan(theta/2)) + min flat length in the planner first (same setback maths as mech_piping.py).
- Paths built from tube segments can carry connect/coaxial relationships to port circles (AddConnectRelations=True),
  which is the associativity the solid-edge-xpresroute skill wants.
