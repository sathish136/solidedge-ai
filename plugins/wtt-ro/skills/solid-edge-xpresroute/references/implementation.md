# Implementation and evidence

## Execution boundary

Solid Edge automation must execute in a compatible Windows environment with Solid Edge installed and the required routing functionality licensed. A ChatGPT skill supplies instructions and reusable knowledge; it does not itself install Solid Edge, connect to a desktop or expose CAD APIs. Inspect available tools before proposing a connector. Do not create a network listener or install a service without a user request for that integration.

Choose C#/.NET, VB.NET, or Python COM to match the existing project and verified installation. Check runtime and interop compatibility rather than imposing a guessed framework version. Use installed Solid Edge interop/type libraries for strongly typed development where available. Keep COM work on an appropriate apartment thread, handle busy/rejected calls with bounded retries, and release only owned resources. Do not close the user's application or discard unsaved work.

Use a separate output assembly and copy referenced documents appropriately before mutation. An assembly-only copy may still reference original parts. Record created/modified file paths and permit recovery after a partial failure. Avoid retrying a mutating call unless its completion state can be determined.

## API verification

Record owner object, exact member, arguments, units, return type and source release for each required operation. Do not equate a UI command with a public automation method. Confirm route creation, tube creation, fittings placement, regeneration, report extraction and export separately. Do not assume the presence of one proves all the others.

Use explicit units at the input boundary. Siemens' historical API documentation specifies metres for distance and radians for angle; confirm member-specific exceptions. Convert mm/1000 and degrees*pi/180 once at the adapter boundary. Keep nominal DN separate from physical OD and ID. Transform local nozzle points and directions into the assembly coordinate frame; validate orientation and handedness.

Siemens documents Occurrences.AddTube in the historical API. Use this as a search starting point, not a ready-to-use signature or proof of native piping-route support. Resolve the installed API signature before implementing. Query type metadata or documentation rather than probing unknown methods on a live assembly.

## Verified on the WTT workstation (Solid Edge 2026, 17-11-2026)

- Bent tubing: `asm.LineSegments.Add([x,y,z], [x,y,z])` (metres) then `asm.Occurrences.AddTube([segments], partFile,
  templateFile, IsSolid, Material, BendRadius, OuterDiameter, MinimumFlatLength, WallThickness, ExtendStart, ExtendEnd,
  AddConnectRelations, 5 start end-treatment values, 5 end end-treatment values)` created a DN25 tube with two bends.
  Passing 3D sketch lines instead of tube segments is refused.
- Rigid pipe + fittings with mates, the full call record and the anti-flip rule:
  `~\.claude\skills\wtt-ro-design\references\solidedge-api.md`; manual notes: `...\references\se-fundamentals\`.

## Primary sources

Checked 2026-11-06. These include historical documentation and must not be treated as current release or licensing guarantees.

- Siemens XpresRoute product brief (2019): https://media.plm.automation.siemens.com/solidedge/data-brief/Siemens-SW-Solid-Edge-Xpresroute-FS-1240-C9.pdf
  Describes associative pipe/tube routing, fittings, BOM/cut lists and bend-table capabilities. Does not establish API coverage or machine-postprocessor compatibility.
- Siemens historical API guide: https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgeTOC.html
- Siemens historical AddTube reference: https://support.industrysoftware.automation.siemens.com/trainings/se/106/api/SolidEdgeAssembly~Occurrences~AddTube.html
- Siemens API units: https://support.industrysoftware.automation.siemens.com/trainings/se/106/api/UnitsOfMeasure.html
- Siemens transformations discussion: https://blogs.sw.siemens.com/solidedge/conversions-and-transformations-using-the-solid-edge-api-part-1/

Prefer the installed SDK and current official Siemens documentation for the user's release. Never use SolidWorks or unrelated Siemens Industrial Edge documentation as Solid Edge API evidence.
