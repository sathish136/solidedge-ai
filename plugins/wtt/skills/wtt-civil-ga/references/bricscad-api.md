# BricsCAD V23 automation from Python (civil layout DWGs)

Installed at `C:\Program Files\Bricsys\BricsCAD V23 en_US`. COM ProgID `BricscadApp.AcadApplication`
(`win32com.client.Dispatch`; the versioned `...AcadApplication.23` id does not exist). The object model is
the AutoCAD ActiveX one. Facts verified 2026-10-28:

- `app.Documents.Open(path, True)` read-only; `doc.Close(False)`; `doc.SaveAs(path)` / `doc.Save()`.
  `Dispatch` starts a hidden instance; `app.Visible = True` to show it; `app.Quit()` when `Documents.Count == 0`.
- Points and polylines need `VARIANT(VT_ARRAY | VT_R8, [...])`: `ms.AddLightWeightPolyline(arr(x1,y1,x2,y2,...))`
  (`.Closed = True`), `ms.AddLine(pt, pt)`, `ms.AddCircle(pt, r)`, `ms.AddText(text, pt, height)` then
  `Alignment = 10` (middle centre) and `TextAlignmentPoint = pt`, `ms.AddDimRotated(p1, p2, textPt, rotation)`
  (`TextHeight`, `ArrowheadSize`), `ms.AddHatch(0, "ANSI31", True)` + `AppendOuterLoop(VARIANT(VT_ARRAY|VT_DISPATCH,
  [polyline]))` + `Evaluate()`, `ms.AddTable(pt, rows, cols, rowH, colW)` with `SetText(r, c, s)` /
  `SetColumnWidth(c, w)` (row 0 = title, row 1 = header). `doc.Layers.Add(name).Color = aci`.
- Reading: `ms.Item(i).ObjectName` (AcDbPolyline, AcDbText, AcDbMText, AcDbLine, AcDbCircle,
  AcDbRotatedDimension, AcDbHatch, AcDbBlockReference, AcDbTable), `Coordinates` (flat x,y list for
  lightweight polylines), `InsertionPoint`, `TextString` (MText carries `\pxqc;{\fSESimplex|b1...;text}` codes),
  `Layer`, `Height`. `doc.GetVariable("EXTMIN")`, `INSUNITS` (6 = metres).
- Tables: `AddTable` row/column arguments are overridden by the table style (rows came out 120 m tall);
  set `tb.SetTextHeight(1|2|4, h)` (title/header/data), `tb.VertCellMargin/HorzCellMargin`, then
  `tb.SetRowHeight(r, h)` for every row and `SetColumnWidth(c, w)`. `ent.EntityTransparency = "70"`,
  `pl.Linetype = "HIDDEN"` after `doc.Linetypes.Load("HIDDEN", "default.lin")`, `tx.Rotation = radians`,
  `doc.TextStyles.Add("WTT-ARIAL").fontFile = "arial.ttf"` + `doc.ActiveTextStyle` for Arial-only text,
  dimension colours via `DimensionLineColor / ExtensionLineColor / TextColor`.
- `doc.Export(path, "bmp", selectionset)` fails with "Type mismatch" when given ModelSpace; plotting to
  "Print As PDF.pc3" through `doc.Plot.PlotToFile` also failed here. For pictures, read the entities and
  draw them with PIL (`scratchpad bcad_render.py` pattern) - that is what the UI preview does.
- Template `templates/wtt_civil_template.dwg` (Gopikrishnan's WTT-0907 GA): metres, text 0.3 m, layers
  `RCC Wall` (7), `Hidden Wall` (253), `text c` (166, balloons), `PLATFORM` (44), `HATCH` (9), `BRICK WALL`,
  `EQUIPMENT`; text styles Standard / WTT (times.ttf); dim styles Standard / JK / ISO-25; layouts A1..A4 with
  `BORDER` + `LOGO_NEW` blocks. `civil_dwg.draw_dwg` copies it, deletes model-space entities, draws, saves.
