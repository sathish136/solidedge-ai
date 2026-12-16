# Solid Edge 2026 automation notes (verified on this workstation)

Solid Edge 2026 (version 226.00.06) is installed at `C:\Program Files\Siemens\Solid Edge 2026`.
The user calls it "ST8". Automation is through COM from Python 3.10 + pywin32 (`pip install pywin32`).
`scripts/se_common.py` wraps everything below; prefer it over raw COM.

## Large-train router notes (ro_train_piping.py, 2026-10-27)

- Library pipes: `SE LIBRARIES\SE PIPES\SS PIPES\SS316L\SCH_10\PIPE_DN{n}_SS316L_SCH_10.par` run along +X,
  `WTT-SE NEW LIBRARY\SS316L\SCH-10\PIPE\PIPE_ASME_SS316L_SCH10_DN{n}.par` along +Y; `pipe_spec` measures
  the end rings and passes `axis` to `Router.pipe`. Some SE PIPES sizes use DIN ODs, so the axis is taken
  from the two largest opposite rings, not from the nominal OD.
- Measured part facts: Protec 6E vessel = axis Y, half length 3.281, shell r 0.125, side port face at
  x=+0.149, y=-3.136 (rings r 0.0445/0.0365/0.0301/0.0242 = DN80/65/50/40 options); the CRN 64 part has
  its in-line flanges along part Z at y=-0.217 (r 0.15 rings); other CRN parts expose no planar flange
  rings, so ports are given explicitly in `PUMPS`; EMFM parts are in-line along X with the head on +Z;
  PI-PT SCH10 sets mount on (0,0,-0.1165) facing -Z; BFV set-up assemblies and the DN125 BFV part give
  no usable rings (bounding-box fallback).
- `View.ApplyNamedView("iso"|"top"|"front")` + `View.Fit()` + `View.SaveAsImage(path, w, h)` gives a PNG
  of the live window for a visual check (used by the test script, ~1 s each).

## Connection

```python
from win32com.client import gencache
app = gencache.EnsureDispatch("SolidEdge.Application")   # early-bound: needed so [profile] lists are accepted
app.DisplayAlerts = False     # never let a dialog block an unattended run
app.Visible = False           # pass --visible to the scripts to watch it work
...
app.Quit()                    # always, in finally
```

Type libraries live in `...\Solid Edge 2026\Program\*.tlb` (framewrk, fwksupp, part, assembly, draft, geometry,
constant, RevMgr). `gencache.EnsureModule` on them gives `win32com.client.constants`.

## Constants that matter

| Constant | Value | Use |
|---|---|---|
| igProfileClosed | 1 | `profile.End(1)` returns 0 when the sketch is valid |
| igLineStart / igLineEnd | 0 / 1 | `Relations2d.AddKeypoint(l1, 1, l2, 0, True)` joins line ends |
| igLeft / igRight / igSymmetric | 1 / 2 / 3 | extrusion side |
| seModelingModeSynchronous / Ordered | 1 / 2 | `part.ModelingMode = 2` before sketch-based features |
| igTopView 1, igRightView 2, igLeftView 3, igFrontView 4, igBottomView 5, igBackView 6, iso 7, igDimetricTopFrontRightView 17 | | `DrawingViews.AddPartView(modelLink, orientation, scale, x, y, 3)` |

Document types: `doc.Type` 1 = part, 3 = assembly, 4 = sheet metal, 2 = draft.

## Verified calls

- Open: `app.Documents.Open(path)` (0.3-7 s from the share). New: `app.Documents.Add("SolidEdge.AssemblyDocument", template)`.
- Place: `asm.Occurrences.AddWithTransform(file, x, y, z, rx, ry, rz)` metres/radians; `occ.Rotate(x1,y1,z1,x2,y2,z2,angle)`; `occ.Move(dx,dy,dz)`.
- Tree: `asm.Occurrences.Item(i)` -> `.Name` ("file.par:3"), `.Subassembly`, `.OccurrenceFileName`, `.SubOccurrences` (sub-occurrences have `.Name` but **not** `.OccurrenceFileName`).
- Size: `asm.Range()` -> 6 floats; part: `Models.Item(1).Body.GetRange()` -> ((min),(max)) **only on a late-bound object** (`win32com.client.dynamic.Dispatch(body._oleobj_)`); early-bound GetRange raises "Type mismatch".
- Properties: `doc.Properties.Item("SummaryInformation").Item("Title").Value`, `Properties.Item("Custom").Add(name, value)` / `.Item(name).Value`.
- Variables: `doc.Variables.Item("LL").Value = 0.85` (library pipes); frame tubes have no length variable.
- Sketch + extrude (ordered mode): `prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(3))` (front plane; extrusion grows along +Y), `prof.Lines2d.AddBy2Points(...)`, keypoint relations, `prof.End(1) == 0`, `part.Models.AddFiniteExtrudedProtrusion(1, [prof], 2, length)`. A circle (`prof.Circles2d.AddByCenterRadius`) always works; a two-loop (hollow) rectangle returned validation -113, so `make_tube()` falls back to a solid bar and records `SHAPE` in custom properties.
- Save/export: `doc.SaveAs(path)`; `doc.SaveCopyAs("x.stp")` for STEP; draft `SaveAs("x.pdf")` exports PDF.
- Draft: `dft = app.Documents.Add("SolidEdge.DraftDocument", template)`, `ml = dft.ModelLinks.Add(asm_path)`, `dft.ActiveSheet.DrawingViews.AddPartView(ml, orientation, scale, x, y, 3)`, `dft.PartsLists.Add(view, "", True, True)` (on the **document**, not the sheet). Title block of the WTT template: `sheet.Background.TextBoxes` with texts starting `DWG NO:`, `DESCRIPTION`, `DRAWN BY`, `CHECKED`, `APPROVED`, `WEIGHT :`, `MATERIAL :` - set `.Text`.
  - gen_py trap: once the Part type library is cached, `Sheet.DrawingViews` comes back typed as the Part library's `SketchDrawingViews` (no `AddPartView`). Wrap it late-bound: `win32com.client.dynamic.Dispatch(sheet.DrawingViews._oleobj_)`.
  - Sheets: `dft.Sheets.AddSheet("BOM", 0)` (0 = working sheet tab; the WTT template's spare `A3-SPLIT/A4/A3` sheets are section 1, backgrounds 2, `2D Model` 3), `s.Background = sheet1.Background`, `s.Activate()`, `dft.Sheets.Rename(old, new)`. `dft.SaveAs("x.pdf")` exports the **active sheet only**: activate each section-0 sheet, save one PDF each and join them (PyMuPDF `fitz` is installed - `se_common.merge_pdfs`).
  - BOM sheet (`se_common.add_bom_tables`): generic tables, `t = dft.Tables.Add()` on the active sheet, `t.Columns.Add(idx, True)`, `col.Header/Width/DataFitToWidth`, `t.Rows.Add(idx, True)`, `t.Cell(r, c).value = "..."` (rows are 1-based, header is not a cell), `t.DataFixedRowHeight`, `t.HeaderFixedRowHeight`, `t.SetOrigin(x, y_top)`, `t.Update()`. 50 rows x 4 cells fill in under a second. One table per column block, three per A3, continuation sheets `BOM-2...` only beyond ~150 rows.
  - Parts list (fallback, `add_bom_sheet`): `pl = dft.PartsLists.Add(view, "ISO", False, True)` lands on the **active** sheet (may differ from the view's sheet). Saved settings: `pl.GetListOfSavedSettings()` -> TEAM TEMP, ANSI, ISO, ISO - New Sheets, ANSI - New Sheets, Exploded. Columns via `pl.Columns`; `PropertyText` **must** carry `|G` (`%{Item Number|G}`, `%{Quantity|G}`, `%{Title|G}`, `%{File Name (no extension)|G}`), otherwise it resolves against the draft. Font size is read-only (template text 3.175 mm). Paging: `MaximumHeightFirstPage` / `MaximumHeightAdditionalPages` (the plain `MaximumHeight` limits the first page only), `PageGap`, `pl.Pages.Count`, `Pages.Item(i).GetOrigin()/Sheet` (name string). Pages are laid side by side on the sheet and run off its edge; with `CreateNewSheetsForTable = True` Solid Edge moves only pages *created while the flag is on* and puts **one page per new sheet** (`Table1:1`...). That is why the BOM uses generic tables.
- Templates: `...\Template\WTT\TEMPLATE.dft` (A3, WTT title block), `...\Template\ISO Metric\iso metric {part.par, assembly.asm, draft.dft}`.

## Revision Manager (Design Manager) automation

`win32com.client.Dispatch("RevisionManager.Application")` (no type info, so late-bound only). `Document` members:
`LinkedDocuments`, `Occurrences`, `Copy`, `Rename`, `Replace`, `Revise`, `SaveAllLinks`, `SetPath`, `Close`.
`scripts/copy_reference.py --rename-subs` uses `LinkedDocuments.Item(i).Rename(new)` + `SaveAllLinks()`; if the
call refuses, the copy still works because links resolve from the assembly's own folder.

## Gotchas

- The share name has a space: `\\10.15.5.57\Design share`.
- `.selock` files mean someone has the document open; copy, do not edit in place.
- Library frame tubes are 150-200 mm stubs without a length variable; generate tubes with `se_common.make_tube`.
- Library vessels are not all oriented the same way (8" 6E and 8" 1E along Y, 4" 1E along X); `se_build.vessel_orientation()` reads the bounding box and rotates to the skid X axis.
- **Matrix convention (verified with the asymmetric CRN pump part):** `Occurrence.PutMatrix(M, True)` and
  `GetMatrix` use the row-vector convention: row i of the 4x4 (`M[4i..4i+2]`) is the world image of part
  axis i, translation in `M[12..14]`, i.e. world = local * M. `se_piping.se_matrix(R, t)` therefore writes the
  columns of a normal rotation R as rows. Getting this backwards places every fitting with the inverse
  rotation (elbows miss, pumps hang upside down) - that was the cause of the first "not properly routing".
- `AddWithTransform` / `PutTransform` take Euler angles (radians) about X, Y, Z; single-axis rotations behave as
  standard right-hand rotations.
- Native frames: `asm.Sketches3D.Add()`, `sketch.Lines3D.Add(x1,y1,z1,x2,y2,z2)`, then
  `asm.StructuralFrames.AddByOrientation(sectionPartPath, "", 1, [line])` per member with the section taken
  from the library folder on the share (a copied section file is refused). Some members at shared endpoints
  are refused; `ro_mini_piping.frames` then generates a tube for that member.
- XpresRoute `Occurrences.AddTube(TubeSegments, PartFileName, TemplateFileName, IsSolid, Material, BendRadius,
  OuterDiameter, MinimumFlatLength, WallThickness, ...)` WORKS (verified 2026-11-18,
  `Desktop\ST8 3d\AI-DESIGNS\XPRESROUTE-SAMPLE\xpres_sample.py`): pass the connected `Lines3D` of an assembly
  `Sketches3D` as a plain Python list (a VARIANT array is rejected), metres; `IsSolid=False` for a hollow tube
  (True makes a solid bar). Result is a bent-tube part (feature `Tube_1`) with bends at BendRadius. Skid pipes
  are still library pipe parts with `LL` set (fittings/flanges are not placed by AddTube).
- Native piping `asm.Pipes.Add(OD, n, [Lines3D], False, 0.0, pipeFile, elbowFile, "", "", "")` (verified
  2026-11-18) makes a "Pipe_Route" with one segment per line + auto elbows and correct `GetPipeLengths`, BUT
  the segments are NOT stretched (stay at the part's LL = 250 mm) and `PipeSegmentStandard` stays blank
  (setting it -> E_NOTIMPL). WTT-0871-300-12-01-00 shows "ANSI": those pipes were made with the UI Pipe command
  through Standard Parts, which is what stretches them. Making the part adjustable (AdjustableDefinition
  .SetAdjustables(1, [LL variable object], [note])) does not change that. 3D sketch dimensions from COM come
  out driven, measured in XY (vertical lines 0 / AddDistanceBetweenObjects refused) and setting a value does
  not re-solve the sketch. Confirmed 18-11-2026 by a user sketch edit in the UI: the sketch re-solved, elbows
  moved and GetPipeLengths updated (1616/1009/1199) but the segment bodies stayed 250 mm and the Pipe showed an
  error -> only the interactive Pipe command makes stretchable segments; not automatable via COM (no Pipe
  command ID in the constants, only AssemblyEnvironmentsXpresRoute = 10438). => for automated sketch-driven piping use route_tool capture + route_link
  (verified: AI-DESIGNS\DN50-PIPING-SAMPLE, riser +300 mm re-cut 698 -> 998, parts followed).
- Drawing views in a live session draw lazily: call `DrawingView.Update()` on each view and `app.DoIdle()`
  before exporting the PDF, otherwise the PDF is blank.
- Never close a document the user already had open: `se_common.find_open(path)` before Open/Close.
- Keep every generated project self-contained: `se_build.py` copies the library parts it uses into `PARTS\`.
