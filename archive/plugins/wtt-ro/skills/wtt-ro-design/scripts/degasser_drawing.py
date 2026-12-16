"""2D drawing set for the PPH degasser (quotation GA + fabrication details), one multi-sheet draft on the WTT A3 template
and a single merged PDF - layout as the WTT-0871 WTT-DGT-1M reference: sheet 1 GA (views, nozzle table, notes), then
detail sheets per fabrication group (views + cutting list), last the full BOM.

    python -I degasser_drawing.py [--out <project folder>]
Output: <project>\\3D DESIGN\\<DWG>-2D.dft and <DWG>-2D.pdf
"""
import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se           # noqa: E402
import degasser_pph as dg        # noqa: E402
import re                        # noqa: E402
import win32com.client.dynamic   # noqa: E402
import se_fwk_gen                # noqa: E402  (makepy wrapper of fwksupp.tlb: typed Dimensions / DimStyle)
import se_frame_gen              # noqa: E402  (makepy wrapper of framewrk.tlb: typed Layer)

ROW_H, HDR_H = 0.0045, 0.006


def _dyn(o):
    return win32com.client.dynamic.Dispatch(getattr(o, "_oleobj_", o))


def table(dft, sheet, x, y_top, cols, rows):
    """generic draft table at (x, y_top): cols = [(header, width_m)], rows = [[cell, ...]]"""
    sheet.Activate()
    t = dft.Tables.Add()
    cs = t.Columns
    while cs.Count < len(cols):
        cs.Add(cs.Count, True)
    for i, (h, w) in enumerate(cols, 1):
        c = cs.Item(i)
        c.Header, c.Width = h, w
        c.DataFitToWidth = c.HeaderRowFitToWidth = True
    while t.Rows.Count < len(rows):
        t.Rows.Add(t.Rows.Count, True)
    for r, row in enumerate(rows, 1):
        for c, v in enumerate(row, 1):
            t.Cell(r, c).value = str(v)
    t.DataFixedRowHeight = ROW_H
    t.HeaderFixedRowHeight = HDR_H
    t.SetOrigin(x, y_top)
    t.Update()
    return t


def label(sheet, x, y, text):
    try:
        sheet.TextBoxes.Add(x, y, 0.0, text)
    except Exception:
        try:
            tb = sheet.TextBoxes.Add(x, y, 0.0)
            tb.Text = text
        except Exception:
            pass


def props(path):
    """summary title + custom properties of a part / assembly file (opened read-only, closed again)"""
    app = se.connect()
    open_before = se.find_open(path)
    doc = open_before or app.Documents.Open(path)
    out = {}
    try:
        try:
            out["TITLE"] = str(doc.Properties.Item("SummaryInformation").Item("Title").Value)
        except Exception:
            out["TITLE"] = os.path.basename(path)
        out.update(se.get_custom(doc))
    finally:
        if open_before is None:
            doc.Close(False)
    return out


class Drawing:
    def __init__(self, d3, dwg, title):
        self.app = se.connect()
        self.d3, self.dwg, self.title = d3, dwg, title
        self.dft = self.app.Documents.Add("SolidEdge.DraftDocument", se.TEMPLATES["dft_wtt"])
        self.sheet1 = self.dft.ActiveSheet
        self.sheets = [self.sheet1]
        self.links = {}
        self.styles = {}
        self.layers = {}
        self.sw, self.sh = self.sheet1.SheetSetup.SheetWidth, self.sheet1.SheetSetup.SheetHeight
        global DW
        DW = self
        try:
            bg = self.sheet1.Background
            for i in range(1, bg.TextBoxes.Count + 1):
                tb = bg.TextBoxes.Item(i)
                if tb.Text.startswith("DWG NO"):
                    tb.Text = f"DWG NO: {dwg}-2D"
                elif tb.Text.startswith("DESCRIPTION"):
                    tb.Text = f"DESCRIPTION: {title}"
        except Exception:
            pass

    def dims(self, sheet, sc):
        """the sheet's Dimensions collection with the default style set to the view scale (value = sheet length / scale)"""
        key = round(sc, 6)
        if key not in self.styles:
            st = self.dft.DimensionStyles.Add(f"WTT 1:{1/sc:g}", "ANSI (mm)")
            st = _dyn(st)
            st.DimensionScaleMode = 0
            st.DimensionScale = sc
            for pn, v in (("PrimaryDecimalRoundOff", 2),):                 # igDimStyleDecimal1: whole millimetres
                try:
                    setattr(st, pn, v)
                except Exception:
                    pass
            self.styles[key] = st
        dims = se_fwk_gen.Dimensions(sheet.Dimensions._oleobj_)
        try:
            dims.Style = se_fwk_gen.DimStyle(self.styles[key]._oleobj_)
        except Exception:
            pass
        return dims

    def ref_layer(self, sheet):
        """hidden layer for the dimension reference lines (created per sheet, hidden in finish())"""
        if "DIM-REF" not in self.layers:                                     # layers are document-wide: create once
            self.layers["DIM-REF"] = se_frame_gen.Layer(_dyn(sheet.Layers).Add("DIM-REF")._oleobj_)
        return "DIM-REF"

    def sheet(self, name):
        if name == "GA":
            s = self.sheet1
            try:
                s.Name = name
            except Exception:
                pass
        else:
            s = self.dft.Sheets.AddSheet(name, 0)
            try:
                s.Background = self.sheet1.Background
            except Exception:
                pass
            self.sheets.append(s)
        s.Activate()
        return s

    def link(self, path):
        if path not in self.links:
            self.links[path] = self.dft.ModelLinks.Add(path)
        return self.links[path]

    def view(self, s, path, name, scale, x, y, text=None, h=1.0, rot=None):
        """part view centred at (x, y); h = model extent (m) along the view's vertical, for the label below the view;
        rot: rotation angle (rad) applied to the view (Y-up models: 'right' + rot = the second elevation)"""
        dvs = _dyn(s.DrawingViews)
        dv = dvs.AddPartView(self.link(path), se.VIEW[name], scale, x, y, 3)
        if rot:
            try:
                dv.SetRotationAngle(rot)
            except Exception:
                pass
        try:
            dv.Update()
        except Exception:
            pass
        if text:
            label(s, x - 0.012 * min(len(text), 6) / 6 - 0.01, y - 0.5 * scale * h - 0.006, text)
        return dv

    def finish(self, dft_path, pdf_path):
        try:
            self.app.DoIdle()
        except Exception:
            pass
        for lay in self.layers.values():
            try:
                lay.HideEverywhere()
            except Exception:
                pass
        se.set_summary(self.dft, title=self.title, subject=self.dwg)
        self.sheet1.Activate()
        self.dft.SaveAs(dft_path)
        parts = []
        for i in range(1, self.dft.Sheets.Count + 1):
            s = self.dft.Sheets.Item(i)
            if s.SectionType != 0:
                continue
            s.Activate()
            p = os.path.splitext(pdf_path)[0] + f"_{i}.pdf"
            self.dft.SaveAs(p)
            parts.append(p)
        self.sheet1.Activate()
        self.dft.Save()
        if len(parts) > 1 and se.merge_pdfs(parts, pdf_path):
            return pdf_path
        if parts:
            os.replace(parts[0], pdf_path)
        return pdf_path


GAP = 0.014                                   # spacing between stacked dimension lines on the sheet
DW = None                                     # the Drawing being built (dimension styles / reference layer)


class VM:
    """sheet mapping of a drawing view: view centre (x, y) = model bbox centre (cu, cv) of the projection; mu / mv = axis signs"""
    def __init__(self, x, y, sc, cu, cv, mu=1.0, mv=1.0):
        self.x, self.y, self.sc, self.cu, self.cv, self.mu, self.mv = x, y, sc, cu, cv, mu, mv

    def pt(self, u, v):
        return self.x + self.mu * (u - self.cu) * self.sc, self.y + self.mv * (v - self.cv) * self.sc


def dim(sheet, x1, y1, x2, y2, text=None, sc=1.0):
    """linear dimension between two sheet points lying on model edges: the reference line goes on the hidden DIM-REF
    layer (only the dimension shows) and the dimension style carries the view scale, so the value reads in true mm.
    text: None / number -> automatic value; a string -> its non-numeric parts become prefix / suffix (e.g. 'OD 2210 TOP')."""
    try:
        line = sheet.Lines2d.AddBy2Points(x1, y1, x2, y2)
        line.Layer = DW.ref_layer(sheet)
        dims = DW.dims(sheet, sc)
        d = _dyn(dims.AddLength(line))
        if isinstance(text, str):
            m = re.match(r"^(.*?)(\d+)(.*)$", text)
            if m:
                if m.group(1).strip():
                    d.PrefixString = m.group(1)
                if m.group(3).strip():
                    d.SuffixString = m.group(3)
            else:
                d.PrefixString = text + " "
        return d
    except Exception:
        return None


def vdim(sheet, vm, xs, v1, v2, text=None):
    """vertical dimension at sheet x = xs between model heights v1, v2"""
    return dim(sheet, xs, vm.pt(0, v1)[1], xs, vm.pt(0, v2)[1], text, vm.sc)


def hdim(sheet, vm, ys, u1, u2, text=None):
    """horizontal dimension at sheet y = ys between model abscissae u1, u2"""
    return dim(sheet, vm.pt(u1, 0)[0], ys, vm.pt(u2, 0)[0], ys, text, vm.sc)


def rdim(sheet, vm, u, v, r, text):
    """radius call-out on a (hidden) reference circle at model (u, v); text overrides the value (e.g. 'DIA 80')"""
    try:
        x, y = vm.pt(u, v)
        c = sheet.Circles2d.AddByCenterRadius(x, y, r * vm.sc)
        c.Layer = DW.ref_layer(sheet)
        dims = DW.dims(sheet, vm.sc)
        try:
            d = _dyn(dims.AddRadialDiameter(c))                      # value from the style scale, diameter symbol
            if text:
                d.SuffixString = " " + text
        except Exception:
            d = _dyn(dims.AddRadius(c))
            d.OverrideString = text
        return d
    except Exception:
        return None


def nozzle_rows():
    rows = []
    face = {"X": dg.D["overall_x"] / 2, "Z": dg.D["overall_z"] / 2, "A": dg.D["overall_z"] / 2}
    orient = {"-X": "LEFT (VIEW 1)", "+X": "RIGHT", "+Z": "FRONT", "-Z": "BACK", "-Y": "BOTTOM CENTRE", "+Y": "TOP CENTRE", "A-45": "45 DEG RIGHT-BACK", "A-30": "30 DEG RIGHT-BACK", "A-75": "75 DEG RIGHT-BACK"}
    for mark, service, dn, direction, h in dg.NOZZLES:
        fod, ft, nh, hd, pcd = dg.FLANGE[dn]
        if mark in ("N2", "N7"):
            end = "PLAIN PIPE END (DUCT / PIPE FUSED ON)"
            pn = pcd_s = holes = hole = thk = "-"
        else:
            end = "FULL FACE FLANGE"
            pn, pcd_s, holes, hole, thk = "PN10", int(pcd * 1000), nh, int(hd * 1000), int(ft * 1000)
        if h is None:
            elev = "-" if mark == "N7" else f"stand pipe {int(dg.STAND_PIPE*1000)} above bottom plate"
            ext = f"{int((dg.Y1 + dg.D['exhaust_h'])*1000)} top" if mark == "N7" else "floor level"
        else:
            elev = int(h * 1000)
            ext = int(face["A" if direction[0] == "A" else direction[1]] * 1000)
        if h is None or mark in ("N2", "N7"):
            behind = "-"
        else:
            seat = dg.R + dg.course_t(h) + (dg.course_t(h) if mark in dg.PADS_REQUIRED else 0.0)
            behind = int(round((face["A" if direction[0] == "A" else direction[1]] - ft - seat) * 1000))
        rows.append([mark, service, f"DN{dn}", end, pn, pcd_s, holes, hole, thk, elev, ext, behind, orient[direction], 1])
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("C:\\Users\\Administrator\\Desktop\\ST8 3d\\AI-DESIGNS", "Degasser-Design", "20FEET-DEG"))
    a = ap.parse_args()
    d3 = os.path.join(a.out, "3D DESIGN")
    P = lambda n: os.path.join(d3, "PARTS", n)              # noqa: E731
    S = lambda n: os.path.join(d3, "SUB ASSEMBLIES", n)     # noqa: E731
    asm = os.path.join(d3, f"{dg.DWG}.asm")
    bom = json.load(open(os.path.join(d3, "bom.json"), encoding="utf-8"))
    t0 = time.time()
    log = lambda m: print(f"[{time.time()-t0:5.0f} s] {m}", flush=True)   # noqa: E731

    log("collecting part data")
    files = sorted({r["file"] for r in bom} | {f"{dg.DWG}-01-0{k}-COURSE-{k-2}.par" for k in (3, 4, 5)})
    cache = os.path.join(d3, "2D_part_data.json")
    info = json.load(open(cache, encoding="utf-8")) if os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(asm) else {}
    for f in [f for f in files if f not in info]:
        for pth in (P(f), S(f)):
            if os.path.exists(pth):
                try:
                    info[f] = props(pth)
                except Exception as ex:
                    info[f] = {"TITLE": f, "ERR": str(ex)[:60]}
                break
    json.dump(info, open(cache, "w", encoding="utf-8"), indent=1)

    def cut_rows(names):
        rows = []
        n = 0
        for f in names:
            q = sum(r["qty"] for r in bom if r["file"] == f) or 1
            pr = info.get(f, {})
            n += 1
            rows.append([n, q, pr.get("TITLE", f)[:70], pr.get("SIZE", "") or pr.get("DEVELOPED", ""), pr.get("DEVELOPED", "") if pr.get("SIZE") else "", pr.get("HOLES", ""), pr.get("MOC", "")])
        return rows

    CUT_COLS = [("ITEM", 0.008), ("QTY", 0.008), ("DESCRIPTION", 0.055), ("SIZE", 0.036), ("DEVELOPED", 0.026), ("HOLES", 0.020), ("MOC", 0.013)]
    # Solid Edge view names for the models: the main assembly stands along Z (front / right = elevations, top = plan);
    # sub-assemblies and parts are modelled axis +Y -> elevations = "top" / "right", plan from above = "back"
    EL1, EL2, PLAN = "top", "right", "back"

    dw = Drawing(d3, dg.DWG, dg.TITLE)
    sw, sh = dw.sw, dw.sh
    # ---------------------------------------------------------------- sheet 1: GA for quotation
    log("sheet GA")
    s = dw.sheet("GA")
    sc = 0.02
    H = 5.84
    dw.view(s, asm, "front", sc, 0.07, 0.175, "VIEW 1 - FRONT (N4 MANHOLE)", H)
    dw.view(s, asm, "right", sc, 0.16, 0.175, "VIEW 2 - RIGHT (N3 FLUE GAS INLET)", H)
    dw.view(s, asm, "top", sc, 0.255, 0.225, "PLAN - NOZZLE ORIENTATION", 6.4)
    dw.view(s, asm, "iso", sc, 0.34, 0.12, "ISOMETRIC", 6.2)
    label(s, 0.295, 0.287, "NOTES:\n1. ALL DIMENSIONS IN MM. SHELL ID 2000, HEIGHT 5300\n   (5700 OVERALL); FLANGE FACES N1 / N3 1150 (2300 ACROSS),\n   N4 / N5 / N6 1100 (2200) FOR THE 2350 x 2250 CONTAINER.\n"
                           "2. HOUSING PPH ROLLED SHEET 15 / 12 / 10 MM (3 COURSES),\n   EXTRUSION / HOT GAS WELDED TO DVS 2207.\n"
                           "3. INTERNALS SS316: 2 SCREENER MESHES (ANGLE 50x50x3\n   + FLATS 25x3 @ 20 PITCH), 3 RHS 150x50x3 BEAMS.\n"
                           "4. PACKING PALL RINGS 25x25 PP, BED 2550 (7.9 m3),\n   CHARGED THROUGH THE BOLTED TOP COVER.\n"
                           "5. N2 OUTLET AND N7 EXHAUST: PLAIN PIPE ENDS,\n   CONNECTING PIPE / DUCT FUSED ON SITE.\n"
                           "6. EPDM 3 MM GASKETS + SS316 FASTENERS FOR TOP COVER,\n   MANHOLE AND DRAIN DUMMY.\n"
                           "7. LIFT EMPTY ONLY ON THE PPH LIFTING LUGS (4 TOP + 4 BOTTOM\n   ON THE DIAGONALS, SHEET 6). EMPTY 1100 KG, OPERATING 4760 KG.\n"
                           "8. NAME PLATE SS316 184x85 RIVETED ON A PPH MOUNTING\n   PLATE, 1600 ABOVE FLOOR; N6 DRAIN AT 45 DEG RIGHT-BACK,\n   PIPE ON THE BOTTOM PLATE (FULL DRAIN).")
    Y0, Y1 = dg.Y0, dg.Y1                                                  # shell bottom plate / top flange face (from the floor)
    noz = {m: (dn, d, h) for m, sv, dn, d, h in dg.NOZZLES}
    z = lambda m: Y0 + noz[m][2]                                            # nozzle CL above the floor  # noqa: E731
    v1 = VM(0.07, 0.175, sc, 0.018, 2.783)                                   # front: x -> x, z up
    xl = v1.pt(-1.141, 0)[0] - 0.009
    vdim(s, v1, xl, 0.0, Y0, "150")
    vdim(s, v1, xl, Y0, z("N1"), int(noz["N1"][2] * 1000))
    vdim(s, v1, xl - GAP, Y0, Y1, "5300")
    vdim(s, v1, xl - 2 * GAP, 0.0, Y1 + dg.D["exhaust_h"], "5700")
    xr = v1.pt(1.177, 0)[0] + 0.009
    vdim(s, v1, xr, Y0, z("N3"), int(noz["N3"][2] * 1000))
    vdim(s, v1, xr + GAP, Y0, z("N6"), int(noz["N6"][2] * 1000))
    vdim(s, v1, xr, Y1, Y1 + dg.D["exhaust_h"], "250")
    yb = v1.pt(0, -0.134)[1] - 0.009
    hdim(s, v1, yb, -dg.FACE["X"], dg.FACE["X"], f"{int(dg.FACE['X']*2000)}")
    v2 = VM(0.16, 0.175, sc, 0.0, 2.783)                                     # right: x -> +y (front on the left), z up
    xl2 = v2.pt(-1.28, 0)[0] - 0.009
    vdim(s, v2, xl2, Y0, z("N4"), int(noz["N4"][2] * 1000))
    xr2 = v2.pt(1.28, 0)[0] + 0.009
    vdim(s, v2, xr2, Y0, z("N5"), int(noz["N5"][2] * 1000))
    r1, r2, r3 = dg.D["rings"]
    vdim(s, v2, xr2 + GAP, Y0, Y0 + r1, int(r1 * 1000))
    vdim(s, v2, xr2 + GAP, Y0 + r1, Y0 + r2, int((r2 - r1) * 1000))
    vdim(s, v2, xr2 + GAP, Y0 + r2, Y0 + r3, int((r3 - r2) * 1000))
    vdim(s, v2, xr2 + GAP, Y0 + r3, Y1, int((dg.D["shell_h"] - r3) * 1000))
    hdim(s, v2, yb, -dg.FACE["Z"], dg.FACE["Z"], f"{int(dg.FACE['Z']*2000)}")
    vp = VM(0.255, 0.22, sc, 0.018, 0.0)                                     # plan: x -> x, y (back) up
    yp = vp.pt(0, -1.28)[1] - 0.009
    hdim(s, vp, yp, -dg.TF["od"] / 2, dg.TF["od"] / 2, "OD 2210")
    hdim(s, vp, vp.pt(0, 1.28)[1] + 0.012, -dg.PIPE[dg.GAS_DN][0] / 2, dg.PIPE[dg.GAS_DN][0] / 2, f"EXHAUST STUB OD {int(dg.PIPE[dg.GAS_DN][0]*1000)}")
    table(dw.dft, s, 0.015, 0.105,
          [("MARK", 0.010), ("SERVICE", 0.026), ("SIZE", 0.012), ("END", 0.040), ("PN", 0.009), ("PCD", 0.010), ("HOLES", 0.010), ("HOLE DIA", 0.012),
           ("FLG THK", 0.012), ("CL ELEV", 0.030), ("FACE FROM AXIS", 0.020), ("FREE BEHIND FLG", 0.018), ("ORIENTATION", 0.026), ("QTY", 0.008)],
          nozzle_rows())
    # ---------------------------------------------------------------- sheet 2: shell fabrication
    log("sheet SHELL")
    s = dw.sheet("SHELL")
    shell = S(f"{dg.DWG}-01-SHELL.asm")
    dw.view(s, shell, EL1, sc, 0.055, 0.17, "SHELL SET - FRONT", 5.6)
    dw.view(s, shell, EL2, sc, 0.135, 0.17, "SHELL SET - RIGHT", 5.6, rot=-math.pi / 2)
    dw.view(s, shell, PLAN, sc, 0.21, 0.225, "SHELL SET - PLAN", 2.4)
    dw.view(s, shell, "iso", sc, 0.21, 0.11, "SHELL SET - ISO", 6.0)
    cy_sh = (5.45 - 0.134) / 2 - 0.134 + 0.0                                # shell set bbox: anchors -0.134 .. top flange 5.45
    cy_sh = (-0.134 + Y1) / 2
    e1 = VM(0.055, 0.17, sc, 0.0, cy_sh)
    xl = e1.pt(-dg.FACE["X"], 0)[0] - 0.009
    vdim(s, e1, xl, 0.0, Y0, "150")
    vdim(s, e1, xl, Y0, Y0 + r1, int(r1 * 1000))
    vdim(s, e1, xl, Y0 + r1, Y0 + r2, int((r2 - r1) * 1000))
    vdim(s, e1, xl, Y0 + r2, Y1, int((dg.D["shell_h"] - r2) * 1000))
    vdim(s, e1, xl - GAP, Y0, Y1, "5300")
    xr = e1.pt(dg.FACE["X"], 0)[0] + 0.009
    vdim(s, e1, xr, Y0, z("N1"), f"{int(noz['N1'][2]*1000)} N1")
    vdim(s, e1, xr + GAP, Y0, z("N3"), f"{int(noz['N3'][2]*1000)} N3")
    vdim(s, e1, xr + 2 * GAP, Y0, z("N6"), f"{int(noz['N6'][2]*1000)} N6")
    yb = e1.pt(0, -0.134)[1] - 0.009 - GAP
    hdim(s, e1, yb, -dg.FACE["X"], dg.FACE["X"], f"{int(dg.FACE['X']*2000)} OVER N1 / N3 FACES")
    hdim(s, e1, yb - GAP, -dg.RO, dg.RO, "OD 2030")
    e2 = VM(0.135, 0.17, sc, 0.0, cy_sh, mu=-1.0)                             # right view: front (+z) on the left
    vdim(s, e2, e2.pt(dg.FACE["Z"], 0)[0] - 0.009, Y0, z("N4"), f"{int(noz['N4'][2]*1000)} N4")
    vdim(s, e2, e2.pt(-dg.FACE["Z"], 0)[0] + 0.009, Y0, z("N5"), f"{int(noz['N5'][2]*1000)} N5")
    hdim(s, e2, yb, -dg.FACE["Z"], dg.FACE["Z"], f"{int(dg.FACE['Z']*2000)} OVER N4 / N5 FACES")
    shell_files = [r["file"] for r in bom if r["description"].startswith("    01-")]
    seen = []
    for f in shell_files:
        if f not in seen:
            seen.append(f)
    table(dw.dft, s, 0.25, 0.285, CUT_COLS, cut_rows(seen))
    # ---------------------------------------------------------------- sheet 3: courses + stubs + pads (rolled items)
    log("sheet COURSES")
    s = dw.sheet("COURSES")
    x = 0.05
    for k in (1, 2, 3):
        f = P(f"{dg.DWG}-01-0{k+2}-COURSE-{k}.par")
        a, b, t = dg.D["courses"][k - 1]
        a_eff = a + (dg.D["plate_t"] if k == 1 else 0.0)
        b_eff = b - (dg.TF["t"] if k == 3 else 0.0)
        hk = b_eff - a_eff
        dw.view(s, f, EL1, sc, x, 0.225, f"COURSE {k} - FRONT", hk)
        dw.view(s, f, EL2, sc, x + 0.05, 0.225, f"COURSE {k} - RIGHT", hk, rot=-math.pi / 2)
        c1 = VM(x, 0.225, sc, 0.0, hk / 2)
        c2 = VM(x + 0.05, 0.225, sc, 0.0, hk / 2, mu=-1.0)
        vdim(s, c1, c1.pt(-dg.R - t, 0)[0] - 0.009, 0.0, hk, int(hk * 1000))
        for m, (dn, d, h) in noz.items():
            if h is None or not (a_eff <= h < b_eff):
                continue
            hl = h - a_eff
            if d in ("+X", "-X") or d[0] == "A":
                vdim(s, c1, c1.pt(dg.R + t, 0)[0] + 0.009 + (GAP if m == "N6" else 0), 0.0, hl, f"{int(hl*1000)} {m}")
            else:
                sgn = 1 if d == "+Z" else -1
                vdim(s, c2, c2.pt(sgn * (dg.R + t), 0)[0] - sgn * 0.009, 0.0, hl, f"{int(hl*1000)} {m}")
        hdim(s, c1, c1.pt(0, 0)[1] - 0.009, -dg.R - t, dg.R + t, f"OD {int((dg.R + t) * 2000)}")
        x += 0.10
    x = 0.04
    for mark, service, dn, direction, h in dg.NOZZLES:
        if mark == "N7":
            continue
        f = P(f"{dg.DWG}-01-08-PIPE-{mark}-DN{dn}.par")
        if os.path.exists(f):
            pod = dg.PIPE[dn][0]
            if mark == "N2":
                Ls, sag = dg.Y0 + dg.D["plate_t"] + dg.STAND_PIPE, 0.0
            elif mark == "N1":
                Ls, sag = dg.FACE["X"] + dg.X_JOINT, 0.0
            else:
                seat = dg.R + dg.course_t(h) + (dg.course_t(h) if mark in dg.PADS_REQUIRED else 0.0)
                Ls = dg.FACE["A" if direction[0] == "A" else direction[1]] - seat
                sag = (pod / 2) ** 2 / (2 * seat) * 1.3 + 0.010
            dw.view(s, f, EL1, 0.05, x, 0.115, f"{mark} STUB DN{dn}", Ls + sag)
            st = VM(x, 0.115, 0.05, 0.0, (Ls - sag) / 2)
            vdim(s, st, st.pt(pod / 2, 0)[0] + 0.006, -sag, Ls, int((Ls + sag) * 1000))
            x += 0.05
    for mark in sorted(dg.PADS_REQUIRED):
        f = P(f"{dg.DWG}-01-09-PAD-{mark}.par")
        if os.path.exists(f):
            dw.view(s, f, "right", 0.05, x, 0.115, f"{mark} WELD PAD", 0.9)
            x += 0.06
    # ---------------------------------------------------------------- sheet 4: internals
    log("sheet INTERNALS")
    s = dw.sheet("INTERNALS")
    dist = S(f"{dg.DWG}-07-DISTRIBUTOR-SET.asm")
    grid = S(f"{dg.DWG}-10-SUPPORT-GRID-SET.asm")
    mesh = P(f"{dg.DWG}-03-SCREENER-MESH.par")
    dw.view(s, dist, PLAN, 0.04, 0.07, 0.225, "DISTRIBUTOR SET - PLAN (SPRAY HOLES UNDERSIDE)", 1.9)
    dw.view(s, dist, EL1, 0.04, 0.07, 0.13, "DISTRIBUTOR SET - FRONT (N1 INTERNAL JOINT)", 0.55)
    dw.view(s, grid, PLAN, 0.04, 0.19, 0.225, "PACKING SUPPORT GRID - PLAN", 2.0)
    dw.view(s, grid, EL1, 0.04, 0.19, 0.13, "PACKING SUPPORT GRID - FRONT", 0.2)
    dw.view(s, mesh, PLAN, 0.04, 0.30, 0.225, "SCREENER MESH SS316 - PLAN (2 NOS)", 2.0)
    dw.view(s, mesh, EL1, 0.04, 0.30, 0.13, "SCREENER MESH - FRONT", 0.1)
    dp = VM(0.07, 0.225, 0.04, 0.0265, 0.0, mu=-1.0)                         # plan from above (x mirrored)
    xs_lat = [xx for xx in (-0.6, -0.3, 0.0, 0.3, 0.6)]
    yl = dp.pt(0, -0.95)[1] - 0.009
    for a_, b_ in zip(xs_lat[:-1], xs_lat[1:]):
        hdim(s, dp, yl, a_, b_, "300")
    hdim(s, dp, yl - GAP, dg.X_JOINT + 0.003, dg.R - 0.1, f"HEADER LENGTH {int((dg.R - 0.1 - dg.X_JOINT - 0.003)*1000)}")
    gp = VM(0.19, 0.225, 0.04, 0.0, 0.0, mu=-1.0)
    yg = gp.pt(0, -1.0)[1] - 0.009
    hdim(s, gp, yg, -1.0, 1.0, "RING OD 2000")
    for a_, b_ in zip(dg.D["grid_z"][:-1], dg.D["grid_z"][1:]):
        hdim(s, VM(0.19, 0.225, 0.04, 0.0, 0.0), yg - 2 * GAP, a_, b_, "500")
    mp = VM(0.30, 0.225, 0.04, 0.0, 0.0)
    hdim(s, mp, mp.pt(0, -1.0)[1] - 0.009, -(dg.R - 0.005), dg.R - 0.005, "OD 1990")
    table(dw.dft, s, 0.015, 0.095, CUT_COLS, cut_rows([f"{dg.DWG}-04-DISTRIBUTOR-HEADER.par", "FLANGE-PPH-DN350-PN10.par", "GASKET-EPDM-DN350-PN10.par",
                                                       "PACKING-SUPPORT-RING-PPH.par", "SUPPORT-BEAM-SS316-RHS150x50x3-L1930.par", "SUPPORT-BEAM-SS316-RHS150x50x3-L1650.par",
                                                       f"{dg.DWG}-03-SCREENER-MESH.par", "SUPPORT-LUG-PPH-100.par", "PALL-RING-25x25-PP.par"]))
    # ---------------------------------------------------------------- sheet 5: covers (top cover, manhole, drain)
    log("sheet COVERS")
    s = dw.sheet("COVERS")
    top = S(f"{dg.DWG}-06-TOP-COVER-SET.asm")
    mh = S(f"{dg.DWG}-05-MANHOLE-SET.asm")
    dr = S(f"{dg.DWG}-11-DRAIN-SET.asm")
    dw.view(s, top, PLAN, 0.04, 0.07, 0.225, "TOP COVER SET - PLAN (32 x M16, N7 PLAIN STUB)", 2.21)
    dw.view(s, top, EL1, 0.04, 0.07, 0.13, "TOP COVER SET - FRONT", 0.3)
    dw.view(s, mh, PLAN, 0.08, 0.19, 0.225, "N4 MANHOLE SET - FACE (20 x M24x120, 2 BRIDGE HANDLES)", 0.72)
    dw.view(s, mh, EL1, 0.08, 0.19, 0.13, "N4 MANHOLE SET - SIDE", 0.25)
    dw.view(s, dr, PLAN, 0.2, 0.30, 0.225, "N6 DRAIN DUMMY SET - FACE", 0.17)
    dw.view(s, dr, EL1, 0.2, 0.30, 0.13, "N6 DRAIN DUMMY SET - SIDE", 0.12)
    tp = VM(0.07, 0.225, 0.04, 0.0, 0.0)
    yt = tp.pt(0, -dg.TF["od"] / 2)[1] - 0.009
    hdim(s, tp, yt, -dg.TF["od"] / 2, dg.TF["od"] / 2, f"OD {int(dg.TF['od']*1000)}")
    hdim(s, tp, yt - GAP, -dg.TF["pcd"] / 2, dg.TF["pcd"] / 2, f"PCD {int(dg.TF['pcd']*1000)} - {dg.TF['n']} x DIA {int(dg.TF['hole']*1000)}")
    hdim(s, tp, yt - 2 * GAP, -dg.PIPE[dg.GAS_DN][0] / 2, dg.PIPE[dg.GAS_DN][0] / 2, f"EXHAUST STUB OD {int(dg.PIPE[dg.GAS_DN][0]*1000)}")
    fod, ft, nh, hd, pcd = dg.FLANGE[500]
    mp = VM(0.19, 0.225, 0.08, 0.0, 0.0)
    ym = mp.pt(0, -fod / 2)[1] - 0.009
    hdim(s, mp, ym, -fod / 2, fod / 2, f"OD {int(fod*1000)}")
    hdim(s, mp, ym - GAP, -pcd / 2, pcd / 2, f"PCD {int(pcd*1000)} - {nh} x DIA {int(hd*1000)}")
    fod, ft, nh, hd, pcd = dg.FLANGE[50]
    dp = VM(0.30, 0.225, 0.2, 0.0, 0.0)
    yd = dp.pt(0, -fod / 2)[1] - 0.009
    hdim(s, dp, yd, -fod / 2, fod / 2, f"OD {int(fod*1000)}")
    hdim(s, dp, yd - GAP, -pcd / 2, pcd / 2, f"PCD {int(pcd*1000)} - {nh} x DIA {int(hd*1000)}")
    table(dw.dft, s, 0.015, 0.095, CUT_COLS, cut_rows([f"{dg.DWG}-02-TOP-COVER.par", "GASKET-EPDM-TOP-COVER.par", "FLANGE-PPH-DN500-PN10.par", "GASKET-EPDM-DN500-PN10.par",
                                                       "MANHOLE-COVER-PPH-DN500.par", "CABINET_U_HANDLE.par", "FLANGE-PPH-DN50-PN10.par", "GASKET-EPDM-DN50-PN10.par", "BLIND-FLANGE-PPH-DN50.par"]))
    # ---------------------------------------------------------------- sheet 6: lugs, base, name plate
    log("sheet LUGS-BASE")
    s = dw.sheet("LUGS-BASE")
    lug = P("LIFTING-LUG-PPH-PLATE-250x350x30.par")
    dw.view(s, lug, "top", 0.2, 0.05, 0.2, "LIFTING LUG PPH 30 - 8 NOS (PROFILE, SLING HOLE 80)", 0.74)
    dw.view(s, lug, "right", 0.2, 0.115, 0.2, "LUG - SIDE", 0.74)
    dw.view(s, P(f"{dg.DWG}-01-10-LUG-PAD-TOP.par"), "right", 0.1, 0.185, 0.175, "LUG DOUBLER PAD TOP 10 THK (2)", 0.45)
    dw.view(s, P(f"{dg.DWG}-01-10-LUG-PAD-BOTTOM.par"), "right", 0.1, 0.25, 0.175, "LUG DOUBLER PAD BOTTOM 15 THK (2)", 0.45)
    dw.view(s, P("NAME-PLATE-MOUNT-PPH-200x100x10.par"), "top", 0.5, 0.30, 0.215, "NAME PLATE MOUNTING - FACE", 0.1)
    dw.view(s, P("NAME-PLATE-MOUNT-PPH-200x100x10.par"), "right", 0.5, 0.385, 0.215, "MOUNTING - SIDE", 0.1)
    dw.view(s, P(f"{dg.DWG}-01-00-BASE-RING.par"), PLAN, 0.025, 0.07, 0.085, "BASE MOUNTING RING PPH 20 - PLAN (8 x DIA 18)", 2.21)
    dw.view(s, P("BASE-RIB-PPH-GUSSET-90x200x15.par"), "top", 0.3, 0.165, 0.085, "BASE GUSSET RIB PPH 15 - 8 NOS", 0.2)
    dw.view(s, P("NAME-PLATE-SS316-184x85.par"), "top", 0.5, 0.27, 0.1, "NAME PLATE SS316 184x85x1.5, 4 x DIA 4.2", 0.085)
    L = dg.LUG
    lv = VM(0.05, 0.2, 0.2, L["w"] / 2, L["h"] / 2)
    hdim(s, lv, lv.pt(0, 0)[1] - 0.009 - GAP, 0.0, L["w"], int(L["w"] * 1000))
    vdim(s, lv, lv.pt(L["w"], 0)[0] + 0.009, 0.0, L["h"], int(L["h"] * 1000))
    vdim(s, lv, lv.pt(L["w"], 0)[0] + 0.009 + 2 * GAP, 0.0, L["h_out"], int(L["h_out"] * 1000))
    hdim(s, lv, lv.pt(0, 0)[1] - 0.009 - 2 * GAP, 0.0, L["hole"][0] if isinstance(L["hole"], tuple) else 0.110, "110")
    vdim(s, lv, lv.pt(0, 0)[0] - 0.009, 0.0, 0.190, "190")
    rdim(s, lv, 0.110, 0.190, 0.040, "SLING HOLE")
    hdim(s, lv, lv.pt(0, 0)[1] - 0.009, L["w"] - L["rebate"][0] if isinstance(L.get("rebate"), tuple) else L["w"] - 0.090, L["w"], "90 REBATE")
    pv = VM(0.185, 0.175, 0.1, 0.0, dg.D["lug_pad"]["h"] / 2)
    vdim(s, pv, pv.pt(-dg.D["lug_pad"]["w"] / 2, 0)[0] - 0.009, 0.0, dg.D["lug_pad"]["h"], int(dg.D["lug_pad"]["h"] * 1000))
    hdim(s, pv, pv.pt(0, 0)[1] - 0.009, -dg.D["lug_pad"]["w"] / 2, dg.D["lug_pad"]["w"] / 2, int(dg.D["lug_pad"]["w"] * 1000))
    bv = VM(0.07, 0.085, 0.025, 0.0, 0.0)
    yb2 = bv.pt(0, -dg.BASE["od"] / 2)[1] - 0.009 if "od" in dg.BASE else bv.pt(0, -1.105)[1] - 0.009
    hdim(s, bv, yb2, -1.105, 1.105, "OD 2210")
    hdim(s, bv, yb2 - GAP, -dg.BASE["pcd"] / 2, dg.BASE["pcd"] / 2, f"PCD {int(dg.BASE['pcd']*1000)} - {dg.BASE['n']} x DIA {int(dg.BASE['hole']*1000)}")
    rv = VM(0.165, 0.085, 0.3, 0.045, 0.1)
    hdim(s, rv, rv.pt(0, 0)[1] - 0.009, 0.0, 0.090, "90")
    vdim(s, rv, rv.pt(0, 0)[0] - 0.009, 0.0, 0.200, "200")
    nv = VM(0.30, 0.215, 0.5, 0.0, dg.NP["pad_h"] / 2)
    hdim(s, nv, nv.pt(0, 0)[1] - 0.009, -dg.NP["pad_w"] / 2, dg.NP["pad_w"] / 2, int(dg.NP["pad_w"] * 1000))
    hdim(s, nv, nv.pt(0, 0)[1] - 0.009 - GAP, -dg.NP["post_x"], dg.NP["post_x"], f"{int(2*dg.NP['post_x']*1000)} POSTS DIA {int(dg.NP['post_d']*1000)}")
    vdim(s, nv, nv.pt(dg.NP["pad_w"] / 2, 0)[0] + 0.009, 0.0, dg.NP["pad_h"], int(dg.NP["pad_h"] * 1000))
    npv = VM(0.27, 0.1, 0.5, 0.0, dg.NP["h"] / 2)
    hdim(s, npv, npv.pt(0, 0)[1] - 0.009, -dg.NP["w"] / 2, dg.NP["w"] / 2, int(dg.NP["w"] * 1000))
    vdim(s, npv, npv.pt(dg.NP["w"] / 2, 0)[0] + 0.009, 0.0, dg.NP["h"], int(dg.NP["h"] * 1000))
    table(dw.dft, s, 0.015, 0.285, [("ITEM", 0.008), ("QTY", 0.008), ("DESCRIPTION", 0.062), ("SIZE", 0.040), ("MOC", 0.014)],
          [[r[0], r[1], r[2], r[3], r[6]] for r in cut_rows(["LIFTING-LUG-PPH-PLATE-250x350x30.par", f"{dg.DWG}-01-10-LUG-PAD-TOP.par", f"{dg.DWG}-01-10-LUG-PAD-BOTTOM.par",
                                                             f"{dg.DWG}-01-00-BASE-RING.par", "BASE-RIB-PPH-GUSSET-90x200x15.par", "M16x200MM_THREADED_ROD_SS316_ISO.par",
                                                             "NAME-PLATE-MOUNT-PPH-200x100x10.par", "NAME-PLATE-SS316-184x85.par", "BLIND-RIVET-SS316-4x12.par"])])
    label(s, 0.185, 0.287, "LIFTING: LIFT EMPTY ONLY. VERTICAL LIFT ON THE 2 TOP LUGS (2-LEG SLING, 60 DEG MIN).\n"
                           "HORIZONTAL HANDLING: TOWER ON ITS BACK ON SADDLES, LIFT AT THE 2 UPWARD LUGS WITH A SPREADER,\n"
                           "OR BELT SLINGS AROUND THE SHELL (PREFERRED). NEVER LIFT LYING ON ITS SIDE. ALL LUGS ON ROLLED PPH\n"
                           "DOUBLER PADS, TOP EDGE FUSED UNDER THE TOP FLANGE RING / 1800 STIFFENER RIB. SEE THE DESIGN CHECK SHEET.")
    # ---------------------------------------------------------------- last: full BOM
    log("sheet BOM")
    rows = [(r["qty"], r["description"].strip(), r["file"]) for r in bom]
    try:
        se.add_bom_tables(dw.dft, dw.sheet1, rows)
    except Exception as ex:
        log(f"BOM sheet failed: {str(ex)[:100]}")
    log("saving + PDF")
    dft_path = os.path.join(d3, f"{dg.DWG}-2D.dft")
    pdf_path = os.path.join(d3, f"{dg.DWG}-2D.pdf")
    old = se.find_open(dft_path)
    if old is not None:
        old.Close(False)                                  # an earlier drawing open in the session blocks the overwrite
    for p in (dft_path, pdf_path):
        if os.path.exists(p):
            try:
                os.remove(p)
            except PermissionError:
                os.replace(p, p + ".old")
    out = dw.finish(dft_path, pdf_path)
    log(f"done: {dft_path}")
    log(f"PDF: {out}")


if __name__ == "__main__":
    main()
