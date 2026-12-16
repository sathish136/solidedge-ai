"""WTT panel drawings from the starter calculation, EPLAN style (as the WTT Mini RO EPLAN set), live in BricsCAD.

Reference: ELECTRICAL DESIGN\\PROJECTS 2025 (ELECTRICAL)\\MINI RO\\EPLAN DRAWING\\MINI RO.edb\\DOC\\MINI RO.pdf on the design
share: A4 pages with a 0-9 column bar on top and the WTT title strip at the bottom (logo + address, DATE / DRAWN /
CHECKED / APPROVED, CUSTOMER NAME / PROJECT NO, PROJECT / PAGE DESCRIPTION, FORMAT / SCALE, PAGE n / N, disclaimer).
Devices carry IEC tags (-Q0 incomer, -F MCB, -K contactor, -Q overload relay, -L line reactor, -U drive, -XM terminals,
-W cable, -M motor) with contact terminal numbers 1/2 3/4 5/6; potentials arrive as arrows with a page.column
cross-reference to the incoming-supply page.

Set per panel:  01 PLANT COVER SHEET, 02 TABLE OF CONTENTS, SINGLE LINE DIAGRAM page(s) (5 feeders a page),
INCOMING SUPPLY (terminals -X0, incomer -Q0, R Y B N PE busbars, load summary), POWER CIRCUIT - MOTORS pages
(5 slots a page, a star-delta feeder takes 2).

Colour schemes (meta["scheme"]): "colour" (default, EPLAN look with the Indian conductor colours R red, Y yellow,
B blue, N black, PE green), "theme" (WTT navy / orange / green of the company artwork), "mono" (black print).
One DWG per panel; page k at x = 460 k on its own layer ELE-Snn; per-page PDF with the other page layers frozen
(EXPORTPDF), PNG previews, merged set.
"""
import datetime
import json
import math
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import elec_starter as es  # noqa: E402

TEMPLATE = os.path.join(os.path.dirname(HERE), "templates", "wtt_elec_template.dwg")   # LOGO_NEW block + styles
PITCH = 460.0
X0, X1, Y0, Y1 = 14.0, 408.0, 10.0, 287.0            # page border (A4 landscape, 420 x 297 units)
GRID_Y = 282.0                                        # column bar 0..9 between GRID_Y and Y1
TB_Y0, TB_Y1 = 13.3, 30.0                             # title strip (disclaimer row below TB_Y0)
TB_TOP = 37.0                                         # top of the WTT 2025 title block (content stays above ~40)
COLW = (X1 - X0) / 10.0
SLOT = COLW                                           # one DOL circuit = one column (2 for S-D / VFD)
SLOTS = 10
SLD_PER_SHEET = 5
ALIGN = dict(ml=9, mc=10, mr=11, bl=12, bc=13, br=14, tl=6, tc=7, tr=8)

NAVY, ORANGE, GREEN, WHITE, BLUE = (14, 42, 104), (255, 106, 0), (58, 140, 62), (255, 255, 255), (30, 110, 220)
# brand colours of the cover / logo tile, used in every scheme; the dark PDF maps them on purpose (WTT_DARK)
HERO, HERO2, HERO_TEXT, HERO_SUB = (12, 38, 96), (20, 54, 124), (253, 253, 253), (196, 211, 238)
TILE, CARD_LINE = (252, 252, 252), (205, 212, 226)
LOGO_PNG = os.path.join(os.path.dirname(HERE), "templates", "wtt_logo_full.png")   # WTT logo 951 x 1474 (user, 2026-10-29)
SCHEMES = {
    # the BricsCAD design: black items are ACI 7 (white on the dark model space, black in the PDF / print), blues bright
    # enough to read on both, no light fills (they turn into white bars on a dark screen)
    "colour": dict(frame=7, bar=None, bar_text=7, tb_fill=None, tb_label=BLUE, tb_text=7, accent=BLUE, sym=7, tag=BLUE,
                   rating=8, xref=(230, 110, 0), text=7, func=BLUE, bus=(215, 40, 40), motor=7,
                   R=(225, 35, 35), Y=(230, 165, 0), B=(40, 110, 235), N=7, PE=(0, 160, 70), head=BLUE,
                   head_text=WHITE, band=BLUE, band2=(255, 106, 0)),
    "theme": dict(frame=NAVY, bar=NAVY, bar_text=WHITE, tb_fill=(244, 246, 250), tb_label=NAVY, tb_text=NAVY, accent=ORANGE,
                  sym=NAVY, tag=ORANGE, rating=(70, 80, 100), xref=ORANGE, text=NAVY, func=NAVY, bus=ORANGE, motor=NAVY,
                  # conductors keep R / Y / B identification in the theme PDFs too (user: dark PDF must show RYB)
                  R=(225, 35, 35), Y=(230, 165, 0), B=(40, 110, 235), N=(110, 120, 140), PE=GREEN, head=NAVY,
                  head_text=WHITE, band=NAVY, band2=ORANGE),
    "mono": dict(frame=7, bar=None, bar_text=7, tb_fill=None, tb_label=7, tb_text=7, accent=7, sym=7, tag=7, rating=7, xref=7,
                 text=7, func=7, bus=7, motor=7, R=7, Y=7, B=7, N=7, PE=7, head=None, head_text=7, band=7, band2=7),
}
PAGE_DESC = {"cover": "TITLE PAGE", "toc": "TABLE OF CONTENTS", "sld": "SINGLE LINE DIAGRAM", "inc": "MAIN INCOMING",
             "dist": "DISTRIBUTION BLOCK", "earth": "EARTHING", "motors": "POWER CIRCUIT - MOTORS"}


def _v(*vals):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(x) for x in vals])


def _objs(objs):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, list(objs))


def col_of(x):
    return max(0, min(9, int((x - X0) / COLW)))


class Canvas:
    """BricsCAD document with A4 pages side by side; coordinates are page units, colours scheme keys / RGB / ACI"""

    def __init__(self, dwg, scheme="colour", log=None, live=True):
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        self.say = log or (lambda m: None)
        self.live = live
        self.dwg = dwg
        self.S = SCHEMES.get(scheme, SCHEMES["colour"])
        self.ox = 0.0
        self.layer = "0"
        self.sheets = []
        self._w = {}
        self.links = []                 # per page: [(x0, y0, x1, y1, target page no)] in page units (PDF hyperlinks)
        self.goto = {}                  # page numbers the drawing code links to (inc, toc, motor_of / sld_of feeder no)
        os.makedirs(os.path.dirname(dwg), exist_ok=True)
        app = win32com.client.Dispatch("BricscadApp.AcadApplication")
        app.Visible = True
        for i in range(app.Documents.Count - 1, -1, -1):
            try:
                d_ = app.Documents.Item(i)
                if os.path.normcase(d_.FullName) == os.path.normcase(dwg):
                    d_.Close(False)
            except Exception:
                pass
        shutil.copyfile(TEMPLATE, dwg)
        self.app = app
        self.doc = app.Documents.Open(dwg)
        self.ms = self.doc.ModelSpace
        for i in range(self.ms.Count - 1, -1, -1):
            self.ms.Item(i).Delete()
        for nm, font, w in (("WTT-EPL", "verdana.ttf", 0.88), ("WTT-EPL-B", "verdanab.ttf", 0.88)):
            try:
                st = self.doc.TextStyles.Add(nm)
                st.fontFile = font
                st.Width = w
            except Exception:
                pass
        try:
            self.doc.Linetypes.Load("DASHED", "default.lin")
        except Exception:
            pass

    # ------------------------------------------------------------------ pages
    def page(self, k):
        self.ox = k * PITCH
        self.layer = f"ELE-S{k + 1:02d}"
        try:
            self.doc.Layers.Add(self.layer)
        except Exception:
            pass
        self.sheets.append(self.layer)
        self.links.append([])
        if self.live:
            try:
                self.doc.Activate()
                self.app.WindowState = 3
                self.app.ZoomWindow(_v(self.ox - 5, -5, 0), _v(self.ox + 425, 302, 0))
            except Exception:
                pass

    def refresh(self):
        if self.live:
            try:
                self.app.Update()
            except Exception:
                pass

    def link(self, x0, y0, x1, y1, page_no):
        """clickable area on the current page that opens page_no of the set in the PDF (EPLAN-style cross-reference)"""
        if page_no:
            self.links[-1].append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), int(page_no)))

    # ------------------------------------------------------------------ primitives
    def _own(self, e, color="sym", lw=None):
        e.Layer = self.layer
        c = self.S.get(color, color) if isinstance(color, str) else color
        if c is None:
            c = 7
        if isinstance(c, tuple):
            tc = e.TrueColor
            tc.SetRGB(*c)
            e.TrueColor = tc
        else:
            e.Color = c
        if lw is not None:
            try:
                e.Lineweight = lw
            except Exception:
                pass
        return e

    def ln(self, x0, y0, x1, y1, color="sym", lw=None, dashed=False):
        e = self._own(self.ms.AddLine(_v(self.ox + x0, y0, 0), _v(self.ox + x1, y1, 0)), color, lw)
        if dashed:
            # DASHED from default.lin is 0.5 dash / 0.25 gap (imperial template): scale 3 -> 1.5 / 0.75 mm for
            # mechanical linkages; a number gives its own scale (I/O card outline 8 -> 4 / 2 mm as on WTT-0871)
            try:
                e.Linetype = "DASHED"
                e.LinetypeScale = 3.0 if dashed is True else float(dashed)
            except Exception:
                pass
        return e

    def pl(self, pts, closed=False, color="sym", lw=None):
        flat = []
        for x, y in pts:
            flat += [self.ox + x, y]
        p = self.ms.AddLightWeightPolyline(_v(*flat))
        p.Closed = closed
        return self._own(p, color, lw)

    def rect(self, x0, y0, x1, y1, color="sym", lw=None):
        return self.pl([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True, color, lw)

    def fill(self, x0, y0, x1, y1, color):
        """solid filled rectangle (drawn before the texts on it)"""
        c = self.S.get(color, color) if isinstance(color, str) else color
        if c is None:
            return None
        p = self.rect(x0, y0, x1, y1, c)
        try:
            h = self.ms.AddHatch(1, "SOLID", True)
            h.AppendOuterLoop(_objs([p]))
            h.Evaluate()
            self._own(h, c)
        except Exception:
            pass
        return p

    def circle(self, x, y, r, color="sym"):
        return self._own(self.ms.AddCircle(_v(self.ox + x, y, 0), r), color)

    def arc(self, x, y, r, a0, a1, color="sym"):
        return self._own(self.ms.AddArc(_v(self.ox + x, y, 0), r, math.radians(a0), math.radians(a1)), color)

    def solid(self, pts, color="sym"):
        p = list(pts) + [pts[-1]] * (4 - len(pts))
        return self._own(self.ms.AddSolid(*[_v(self.ox + x, y, 0) for x, y in p]), color)

    def tx(self, x, y, s, h=2.0, al="ml", color="text", bold=False, rot=0.0):
        t = self.ms.AddText(str(s), _v(self.ox + x, y, 0), h)
        try:
            t.StyleName = "WTT-EPL-B" if bold else "WTT-EPL"
        except Exception:
            pass
        if al != "bl":
            t.Alignment = ALIGN[al]
            t.TextAlignmentPoint = _v(self.ox + x, y, 0)
        if rot:
            t.Rotation = math.radians(rot)
        return self._own(t, color)

    def mt(self, x, y, w, s, h=2.0, attach=2, color="text", bold=False):
        m = self.ms.AddMText(_v(self.ox + x, y, 0), w, s)
        m.Height = h
        m.AttachmentPoint = attach
        m.InsertionPoint = _v(self.ox + x, y, 0)
        try:
            m.StyleName = "WTT-EPL-B" if bold else "WTT-EPL"
        except Exception:
            pass
        return self._own(m, color)

    def text_w(self, s, h, bold=False):
        key = (s, round(h, 3), bold)
        if key not in self._w:
            t = self.ms.AddText(str(s), _v(0, 0, 0), h)
            try:
                t.StyleName = "WTT-EPL-B" if bold else "WTT-EPL"
                a, b = t.GetBoundingBox()
                self._w[key] = b[0] - a[0]
            except Exception:
                self._w[key] = len(s) * h * 0.75
            t.Delete()
        return self._w[key]

    def fit(self, x, y, s, h, maxw, al="ml", color="text", bold=False):
        w = self.text_w(s, h, bold)
        if w > maxw:
            h = max(0.8, h * maxw / w)
        return self.tx(x, y, s, h, al, color, bold)

    def dot(self, x, y, r=0.55, color="sym"):
        c = self.circle(x, y, r, color)
        try:
            hh = self.ms.AddHatch(1, "SOLID", True)
            hh.AppendOuterLoop(_objs([c]))
            hh.Evaluate()
            self._own(hh, color)
        except Exception:
            pass

    def fill_poly(self, pts, color):
        c = self.S.get(color, color) if isinstance(color, str) else color
        p = self.pl(pts, True, c)
        try:
            h = self.ms.AddHatch(1, "SOLID", True)
            h.AppendOuterLoop(_objs([p]))
            h.Evaluate()
            self._own(h, c)
        except Exception:
            pass

    def logo(self, cx, cy, h):
        """the WTT logo image (templates/wtt_logo_full.png, copied next to the DWG) centred at (cx, cy), height h;
        the vector LOGO_NEW block when the image cannot be placed"""
        png = os.path.join(os.path.dirname(self.dwg), "wtt_logo.png")
        try:
            if not os.path.exists(png):
                shutil.copyfile(LOGO_PNG, png)
            w = h * 951.0 / 1474.0
            img = self.ms.AddRaster(png, _v(self.ox + cx - w / 2, cy - h / 2, 0), w, 0.0)
            img.Layer = self.layer
            try:
                self.doc.SetVariable("IMAGEFRAME", 0)
            except Exception:
                pass
            return
        except Exception as ex:
            self.say(f"logo image: {str(ex)[:60]} - vector logo used")
        try:
            r = self.ms.InsertBlock(_v(0, 0, 0), "LOGO_NEW", 1.0, 1.0, 1.0, 0.0)
            a, b = r.GetBoundingBox()
            k = h / max(1e-6, b[1] - a[1])
            r.XScaleFactor = r.YScaleFactor = r.ZScaleFactor = k
            a, b = r.GetBoundingBox()
            r.Move(_v((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0), _v(self.ox + cx, cy, 0))
            r.Layer = self.layer
        except Exception as ex:
            self.say(f"logo: {str(ex)[:60]}")

    # ------------------------------------------------------------------ export
    def export(self, layer, pdf):
        doc = self.doc
        try:
            doc.ActiveLayer = doc.Layers.Item("0")
        except Exception:
            pass
        for nm in self.sheets:
            try:
                doc.Layers.Item(nm).Freeze = nm != layer
            except Exception:
                pass
        try:
            doc.Regen(1)
        except Exception:
            pass
        if os.path.exists(pdf):
            os.remove(pdf)
        old = doc.GetVariable("FILEDIA")
        doc.SetVariable("FILEDIA", 0)
        for var, val in (("PDFPAPERSIZEOVERRIDE", 1), ("PDFPAPERWIDTH", 297), ("PDFPAPERHEIGHT", 210), ("PDFZOOMTOEXTENTSMODE", 1)):
            try:
                doc.SetVariable(var, val)
            except Exception:
                pass
        doc.SendCommand('_EXPORTPDF "' + pdf + '"\n')
        for _ in range(80):
            if os.path.exists(pdf) and os.path.getsize(pdf) > 0:
                break
            time.sleep(0.4)
        time.sleep(0.4)
        try:
            doc.SetVariable("FILEDIA", old)
        except Exception:
            pass
        return os.path.exists(pdf)

    def thaw_all(self):
        for nm in self.sheets:
            try:
                self.doc.Layers.Item(nm).Freeze = False
            except Exception:
                pass
        try:
            self.doc.Regen(1)
            self.app.ZoomExtents()
        except Exception:
            pass


# ---------------------------------------------------------------------- page frame (EPLAN / WTT)
def _tbx(x):
    """x of the WTT 2025 title block (measured on WTT-0805 BRINE PANEL as-built, 420-unit page) -> this frame"""
    return X0 + x * (X1 - X0) / 419.8


def _tby(y):
    return TB_Y0 + (y - 3.7) * (TB_TOP - TB_Y0) / (32.0 - 3.7)


def frame(c, meta, page_no, total, kind, desc=None):
    """A4 frame with the 0-9 column bar and the WTT title block as on WTT's 2025 panel sets (WTT-0805 Vardhman Brine
    panel as-built, user 2026-10-29 'check recent electrical diagram'): REV NO / DATE / MODIFICATION grid, DATE / DRAWN
    BY / CHECKED BY / APPROVED BY, logo + address, PROJECT / PAGE DESCRIPTION, CUSTOMER NAME / PROJECT NO / DRAWING NO /
    FORMAT / SCALE / PAGE NO, disclaimer row"""
    S = c.S
    X, Yt = _tbx, _tby
    if S.get("bar"):
        c.fill(X0, GRID_Y, X1, Y1, "bar")
    if S.get("tb_fill"):
        c.fill(X0, TB_Y0, X1, TB_TOP, "tb_fill")
    c.rect(X0, Y0, X1, Y1, "frame", 35)
    c.ln(X0, GRID_Y, X1, GRID_Y, "frame")
    for i in range(10):
        if i:
            c.ln(X0 + i * COLW, GRID_Y, X0 + i * COLW, Y1, "frame" if not S.get("bar") else "bar_text")
        c.tx(X0 + (i + 0.5) * COLW, (GRID_Y + Y1) / 2, str(i), 1.7, "mc", "bar_text")
    c.ln(X0, TB_TOP, X1, TB_TOP, "accent" if S.get("bar") else "frame", 50 if S.get("bar") else 35)
    c.ln(X0, TB_Y0, X1, TB_Y0, "frame")
    for x in (13.0, 29.7, 96.3, 120.3, 175.5, 244.2, 310.8):                # full-height cell walls
        c.ln(X(x), TB_Y0, X(x), TB_TOP, "frame")
    for x in (340.6, 370.4):
        c.ln(X(x), TB_Y0, X(x), Yt(10.8), "frame")
    for y in (10.8, 15.0, 19.2, 23.3, 27.5):                                 # revision grid
        c.ln(X0, Yt(y), X(96.3), Yt(y), "frame")
    for y in (10.8, 17.8, 24.9):
        c.ln(X(96.3), Yt(y), X(175.5), Yt(y), "frame")
        c.ln(X(310.8), Yt(y), X1, Yt(y), "frame")
    c.ln(X(244.2), Yt(17.8), X(310.8), Yt(17.8), "frame")
    lab, val = 1.75, 2.15
    for x, s in ((1.5, "REV NO"), (17.0, "DATE"), (52.6, "MODIFICATION")):
        c.tx(X(x), Yt(7.2), s, lab, "ml", "tb_label", True)
    rev = meta.get("rev") or "R0"
    c.tx(X(5.0), Yt(13.0), rev.replace("R", "") or "0", val * 0.85, "ml", "tb_text")
    c.fit(X(15.0), Yt(13.0), meta.get("date") or "", val * 0.75, X(29.4) - X(15.0), "ml", "tb_text")
    c.fit(X(31.0), Yt(13.0), meta.get("rev_note") or "FIRST ISSUE", val * 0.8, X(95.5) - X(31.0), "ml", "tb_text")
    for y, l, v in ((28.4, "DATE", meta.get("date")), (21.3, "DRAWN BY", meta.get("drawn")), (14.3, "CHECKED BY", meta.get("checked")),
                    (7.2, "APPROVED BY", meta.get("approved"))):
        c.tx(X(98.0), Yt(y), l, lab, "ml", "tb_label", True)
        c.fit(X(122.5), Yt(y), (v or "-").upper(), val, X(174.5) - X(122.5), "ml", "tb_text")
    c.fill(X(175.9), TB_Y0 + 0.4, X(197.4), TB_TOP - 0.4, TILE)             # logo always on white
    c.logo(X(186.6), (TB_Y0 + TB_TOP) / 2 + 0.6, (TB_TOP - TB_Y0) - 2.4)
    c.fit(X(198.6), Yt(28.0), "WTT INTERNATIONAL PRIVATE LIMITED", 1.9, X(243.6) - X(198.6), "ml", "tb_label", True)
    for i, s in enumerate(("3,College cross road, Avarangadu,", "Tirupur-641 602. Tamilnadu.", "PH: +91 4212247770",
                           "E-mail: enquiry@wttint.com", "Web: www.wttint.com")):
        c.fit(X(198.6), Yt(24.0 - i * 3.9), s, 1.55, X(243.6) - X(198.6), "ml", "tb_text")
    c.tx(X(246.0), Yt(29.2), "PROJECT DESCRIPTION:", lab, "ml", "tb_label", True)
    c.fit(X(249.0), Yt(21.4), (meta.get("panel") or "-").upper(), val, X(309.5) - X(249.0), "ml", "tb_text")
    c.tx(X(246.0), Yt(14.8), "PAGE DESCRIPTION:", lab, "ml", "tb_label", True)
    c.fit(X(249.0), Yt(7.4), (desc or PAGE_DESC[kind]).upper(), val, X(309.5) - X(249.0), "ml", "tb_text", True)
    for y, l, v in ((28.4, "CUSTOMER NAME:", meta.get("customer")), (21.3, "PROJECT NO:", meta.get("project")),
                    (14.3, "DRAWING NO:", meta.get("drawing_no"))):
        c.tx(X(312.3), Yt(y), l, lab, "ml", "tb_label", True)
        c.fit(X(312.3) + c.text_w(l, lab, True) + 2.0, Yt(y), (v or "-").upper(), val, X1 - X(312.3) - c.text_w(l, lab, True) - 3.0,
              "ml", "tb_text")
    for x0, l, v in ((312.3, "FORMAT:", "A4"), (342.1, "SCALE:", "1:1"), (371.9, "PAGE NO:", f"{page_no} / {total}")):
        c.tx(X(x0), Yt(7.2), l, lab, "ml", "tb_label", True)
        c.fit(X(x0) + c.text_w(l, lab, True) + 1.5, Yt(7.2), v, val, X(x0 + 29.0) - X(x0) - c.text_w(l, lab, True) - 2.0, "ml", "tb_text")
    if kind != "toc":
        c.link(X(370.4), TB_Y0, X1, Yt(10.8), c.goto.get("toc"))          # "PAGE NO" -> table of contents
    c.tx((X0 + X1) / 2, (Y0 + TB_Y0) / 2, "THIS DRAWING IS EXCLUSIVE PROPERTY OF WTT INTERNATIONAL PVT LTD. ANY REPRODUCTION WITHOUT THE "
                                         "EXPRESS WRITTEN CONSENT OF WTT INTERNATIONAL PVT LTD. IS PROHIBITED.", 1.0, "mc", "tb_text")


# ---------------------------------------------------------------------- cover + contents
def draw_cover(c, meta, panel, total):
    """EPLAN 'PLANT COVER SHEET' as in the WTT Mini RO set (user asked to revert the modern cover, 2026-10-29): two WTT
    navy bands with orange stripes, logo (on a white tile so it reads in the dark PDF) + address, title, then the
    Company / Project / Job number table and the panel details"""
    S = c.S
    c.fill(20, 262, 402, 265.5, HERO)
    c.fill(20, 222, 402, 225.5, HERO)
    c.fill(20, 259.6, 402, 260.8, ORANGE)
    c.fill(20, 226.7, 402, 227.9, ORANGE)
    c.fill(41, 229, 69, 258, TILE)
    c.logo(55, 243.5, 27)
    c.tx(95, 253, "WTT INTERNATIONAL PVT LTD", 4.0, "ml", "func", True)
    for i, s in enumerate(("No.3, College Cross Road, Avarangadu,", "Tiruppur 641 602, Tamilnadu", "E-mail: enquiry@wttint.com",
                           "www.wttint.com")):
        c.tx(95, 246 - i * 4.2, s, 2.4, "ml", "text")
    c.tx(310, 243.5, "PLANT COVER SHEET", 9.0, "mc", "func", True)
    if S.get("bar"):
        c.fill(26, 84, 402, 196, (14, 42, 104))
        c.fill(22, 88, 398, 200, WHITE)
    else:
        c.pl([(26, 84), (402, 84), (402, 196)], False, "frame", 70)
    c.rect(22, 88, 398, 200, "frame", 35)
    c.ln(22, 157, 398, 157, "frame")
    c.ln(22, 104, 398, 104, "frame")
    inc = panel["incomer"]
    # the WTT-0871 title page rows: Customer code (project no), Project description (customer), Job name (panel)
    big = (("Customer code", meta.get("project")), ("Project description", meta.get("customer")),
           ("Job name", panel["name"]), ("Commission", meta.get("industry") or "WTT INTERNATIONAL PRIVATE LIMITED"))
    for i, (lab, val) in enumerate(big):
        y = 191 - i * 8.6
        c.tx(30, y, lab, 3.4, "ml", "text")
        c.fit(150, y, (val or "-").upper(), 3.4, 240, "ml", "func")
    small = (("Manufacturer (company)", "WTT INTERNATIONAL PVT LTD"), ("Place of installation", f"CONTROL PANEL ROOM - {panel['name']}"),
             ("Feeders", f"{len(panel['feeders'])}  (connected {es.fmt(inc['connected_kw'], 1)} kW, running {es.fmt(inc['running_kw'], 1)} kW)"),
             ("Panel incomer", f"-0Q1 {inc['text']}  ({int(inc['factor'] * 100)}% of {es.fmt(inc['continuous'], 1)} A continuous load), "
                               f"CT {inc.get('ct', '-')}, {inc.get('meter', '')}"),
             ("Drawing number", meta.get("drawing_no")), ("Source", f"Starter calculation {meta.get('proposal') or ''}".strip()))
    for i, (lab, val) in enumerate(small):
        y = 151 - i * 7.6
        c.tx(30, y, lab, 2.4, "ml", "text")
        c.fit(150, y, str(val or "-"), 2.4, 240, "ml", "text")
    c.tx(30, 98, "Created on", 2.4, "ml", "text")
    c.tx(95, 98, meta.get("date") or "-", 2.4, "ml", "text")
    c.tx(150, 98, "by (short name)", 2.4, "ml", "text")
    c.tx(205, 98, meta.get("drawn") or "-", 2.4, "ml", "text")
    c.tx(330, 98, "Number of pages", 2.4, "ml", "text")
    c.tx(388, 98, str(total), 2.4, "mr", "func", True)
    c.tx(30, 92.5, "Rev", 2.4, "ml", "text")
    c.tx(95, 92.5, meta.get("rev") or "R0", 2.4, "ml", "text")
    c.link(22.0, 88.0, 398.0, 200.0, c.goto.get("toc"))                  # cover table -> contents


def draw_toc(c, pages, meta):
    """contents: one column up to 28 pages, two narrower columns for the long sets with the PLC pages"""
    c.tx(30, 262, "TABLE OF CONTENTS", 4.2, "ml", "func", True)
    ncol = 1 if len(pages) <= 28 else 2
    per = math.ceil(len(pages) / ncol)
    pitch = min(7.2, 198.0 / max(1, per))
    h = min(2.0, pitch * 0.42)
    cw = 370.0 / ncol
    for k in range(ncol):
        x0 = 26 + k * cw
        x1 = x0 + cw - (4 if ncol > 1 else 0)
        y = 250
        c.fill(x0, y - 3.6, x1, y + 3.6, "head")
        cols = [(4, "PAGE"), (20, "PAGE DESCRIPTION"), (cw * 0.47, "PANEL / CONTENT")] + ([(cw - 66, "DATE")] if ncol == 1 else [])
        for dx, t in cols:
            c.tx(x0 + dx, y, t, 2.0 if ncol == 1 else 1.7, "ml", "head_text" if c.S.get("head") else "func", True)
        y -= 3.6 + pitch / 2
        for p in pages[k * per:(k + 1) * per]:
            c.tx(x0 + 4, y, f"{p['no']:02d}", h, "ml", "text")
            c.fit(x0 + 20, y, PAGE_DESC[p["kind"]], h, cw * 0.47 - 22, "ml", "text")
            c.fit(x0 + cw * 0.47, y, p.get("note") or "", h, cw * 0.53 - (70 if ncol == 1 else 8), "ml", "text")
            if ncol == 1:
                c.tx(x0 + cw - 66, y, meta.get("date") or "", h, "ml", "text")
            c.link(x0, y - pitch / 2, x1, y + pitch / 2, p["no"])
            c.ln(x0, y - pitch / 2, x1, y - pitch / 2, (200, 205, 215) if c.S.get("tb_fill") else "frame")
            y -= pitch


# ---------------------------------------------------------------------- single line diagram
def _sld_breaker(c, x, y, tag, rating):
    c.rect(x - 3.2, y - 3.6, x + 3.2, y + 3.6, "sym")
    c.arc(x - 0.4, y, 1.7, -75, 75, "sym")
    c.tx(x - 4.6, y + 1.3, tag, 2.0, "mr", "tag", True)
    c.tx(x - 4.6, y - 1.9, rating, 1.8, "mr", "rating")


def _sld_contact(c, x, ytop, ybot, rows, side="l"):
    mid = (ytop + ybot) / 2
    c.ln(x, ytop, x, mid + 3.2)
    c.ln(x, mid - 3.2, x, ybot)
    c.ln(x, mid - 3.2, x - 2.6, mid + 3.0)
    xx, al = (x - 4.2, "mr") if side == "l" else (x + 2.2, "ml")
    for i, s in enumerate(rows):
        c.tx(xx, mid + 2.2 - i * 2.6, s, 2.0 if i == 0 else 1.8, al, "tag" if i == 0 else "rating", i == 0)


def _sld_olr(c, x, y, tag, rng):
    c.rect(x - 3.0, y - 3.4, x + 3.0, y + 3.4)
    c.pl([(x, y - 3.4), (x, y - 1.6), (x + 1.4, y - 1.6), (x + 1.4, y + 1.6), (x, y + 1.6), (x, y + 3.4)])
    c.tx(x - 4.4, y + 1.3, tag, 2.0, "mr", "tag", True)
    c.tx(x - 4.4, y - 1.9, rng, 1.8, "mr", "rating")


def _sld_mpcb(c, x, y, tag, rng):
    """motor protection circuit breaker on the single line: breaker box with the thermal / magnetic release (I>)"""
    c.rect(x - 3.2, y - 5.0, x + 3.2, y + 5.0, "sym")
    c.ln(x, y + 5.0, x, y + 2.2, "sym")
    c.ln(x, y + 2.2, x - 2.2, y + 4.6, "sym")
    c.rect(x - 2.4, y - 4.4, x + 2.4, y - 0.4, "sym")
    c.tx(x, y - 2.4, "I>", 1.5, "mc", "sym")
    c.ln(x - 3.2, y + 5.0, x - 5.2, y + 5.0, "sym")                 # handle
    c.rect(x - 6.6, y + 4.2, x - 5.2, y + 5.8, "sym")
    c.tx(x - 7.4, y + 1.3, tag, 2.0, "mr", "tag", True)
    c.tx(x - 7.4, y - 1.9, f"MPCB {rng}", 1.7, "mr", "rating")


def cable_short(s):
    """'2R x 3C x 6 SQMM CU' -> '2Rx3Cx6mm²'"""
    return s.replace(" CU", "").replace(" x ", "x").replace(" SQMM", "mm²").replace("SQMM", "mm²").strip()


def _wave(c, x, y, w=4.0, a=0.9, color="sym"):
    c.pl([(x - w / 2 + w * i / 12.0, y + a * math.sin(2 * math.pi * i / 12.0)) for i in range(13)], color=color)


def _motor(c, x, y, phase=3, r=6.5):
    c.circle(x, y, r, "motor")
    c.tx(x, y + 1.8, "M", 3.2, "mc", "motor")
    c.tx(x, y - 2.4, "1~" if phase == 1 else "3~", 2.2, "mc", "motor")


def _func_text(c, x, y, f, width=64):
    """function text under a circuit: description, (P&ID tag), standby"""
    s = f.get("desc") or ""
    h = 2.1
    if c.text_w(s, h, True) > width:
        c.mt(x, y + h * 0.6, width, s, h, 2, "func", True)
        y -= h * 1.67 * math.ceil(c.text_w(s, h, True) / (width * 0.95))
    else:
        c.tx(x, y, s, h, "mc", "func", True)
        y -= h * 1.6
    tail = (f"TAG- {f['tag']}" if f.get("tag") else "") + ("  (STANDBY)" if f.get("standby") else "")
    if tail:
        c.tx(x, y, tail, 1.9, "mc", "func")


def sld_feeder(c, x, f, ybus):
    n, st = f["no"], f["starter"]
    c.dot(x, ybus, 0.6, "bus")
    mcb_y, cont_top, cont_bot, olr_y, mot_y = 195.5, 168.0, 154.0, 131.5, 101.0
    mpcb = (f.get("sw") or "MPCB") == "MPCB"
    has_olr = f.get("olr") not in (None, "-", "")
    c.ln(x, ybus, x, mcb_y + (5.0 if mpcb else 3.6))
    if mpcb:
        _sld_mpcb(c, x, mcb_y, f"-Q{n}", f.get("sw_rating") or "-")
        y = mcb_y - 5.0
    else:
        rating = (f"{es.fmt(f.get('mcb'))}A" if f.get("mcb") else "-") + (", SP" if f.get("phase") == 1 else "")
        _sld_breaker(c, x, mcb_y, f"-F{n}", f"{f.get('sw') or 'MCB'} {rating}")
        y = mcb_y - 3.6
    low = olr_y - 3.4
    if st == "VFD":
        if f.get("reactor"):
            c.ln(x, y, x, 176.0)
            c.rect(x - 3.6, 170.0, x + 3.6, 176.0)
            for k in range(3):
                c.arc(x - 2.2 + k * 2.2, 172.4, 1.1, 0, 180)
            c.tx(x + 5.0, 174.4, f"-L{n}", 2.0, "ml", "tag", True)
            c.tx(x + 5.0, 171.6, "LINE REACTOR", 1.6, "ml", "rating")
            y = 170.0
        c.ln(x, y, x, 150.5)
        x0, x1, y0, y1 = x - 12, x + 12, 133.5, 150.5
        c.rect(x0, y0, x1, y1)
        c.ln(x0, y0, x1, y1)
        _wave(c, x0 + 5.0, y1 - 4.2, 4.0, 0.8)
        _wave(c, x1 - 5.0, y0 + 4.6, 4.0, 0.8)
        c.tx(x0 - 1.5, 144.0, f"-U{n}", 2.0, "mr", "tag", True)
        c.tx(x0 - 1.5, 141.0, f"VFD {es.fmt(f.get('vfd'))}kW", 1.8, "mr", "rating")
        low = y0
        c.ln(x, low, x, mot_y + 6.5)
    elif st == "SOFT":
        c.ln(x, y, x, 154.0)
        c.rect(x - 7, 142.0, x + 7, 154.0)
        c.tx(x, 149.6, "SOFT", 1.8, "mc")
        c.tx(x, 146.4, "STARTER", 1.5, "mc")
        c.tx(x - 8.5, 150.0, f"-U{n}", 2.0, "mr", "tag", True)
        low = 142.0
        c.ln(x, low, x, mot_y + 6.5)
    elif st == "SD":
        parts = str(f.get("contactor") or "--").split("-") + ["", "", ""]
        xd, xs = x + 12.0, x + 28.0
        c.ln(x, y, x, cont_top)
        c.dot(x, 176.0, 0.45)
        c.pl([(x, 176.0), (xd, 176.0), (xd, cont_top)])
        _sld_contact(c, x, cont_top, cont_bot, [f"-K{n}M", f"{parts[0]}A"], "l")
        _sld_contact(c, xd, cont_top, cont_bot, [f"-K{n}D", f"{parts[1]}A"], "r")
        _sld_contact(c, xs, cont_top + 4.0, cont_bot, [f"-K{n}S", f"{parts[2]}A"], "r")
        if has_olr:
            c.ln(x, cont_bot, x, olr_y + 3.4)
            _sld_olr(c, x, olr_y, f"-QR{n}", f.get("olr") or "-")
            c.ln(x, olr_y - 3.4, x, mot_y + 6.5)
        else:
            c.ln(x, cont_bot, x, mot_y + 6.5)
        c.pl([(xd, cont_bot), (xd, mot_y), (x + 6.5, mot_y)])
        c.pl([(xs, cont_bot), (xs, 140.0), (xd, 140.0)])
        c.dot(xd, 140.0, 0.45)
    else:
        c.ln(x, y, x, cont_top)
        _sld_contact(c, x, cont_top, cont_bot, [f"-K{n}", f.get("contactor") or "-"], "l")
        if has_olr:
            c.ln(x, cont_bot, x, olr_y + 3.4)
            _sld_olr(c, x, olr_y, f"-QR{n}", f.get("olr") or "-")
            c.ln(x, olr_y - 3.4, x, mot_y + 6.5)
        else:
            c.ln(x, cont_bot, x, mot_y + 6.5)
            low = cont_bot
    if f.get("cable_text") and f.get("cable_text") != "-":
        c.tx(x - 1.7, (low + mot_y + 6.5) / 2, f"-W{n:02d} " + (f.get("cable_dwg") or cable_short(f["cable_text"])), 1.35, "mc", "rating", rot=90)
    _motor(c, x, mot_y, f.get("phase", 3))
    lx, al = (x - 8.0, "mr") if st == "SD" else (x + 8.0, "ml")      # star-delta: the delta wire runs on the right
    c.tx(lx, mot_y + 1.4, f"-M{n}", 1.9, al, "tag", True)
    c.tx(lx, mot_y - 1.6, es.kw_text(f.get("kw")), 1.6, al, "rating")
    _func_text(c, x, 88.0, f, 58)
    c.link(x - 28, 80.0, x + 28, 200.0, c.goto.get("motor_of", {}).get(n))   # feeder -> its power circuit page


def draw_sld(c, feeders, first, last, inc, ybus=218.7):
    if first:
        c.ln(150, 264.5, 270, 264.5, "bus")
        c.tx(210, 268.5, "INCOMING SUPPLY 415V, 3PH, 4W, 50HZ", 2.3, "mc", "func", True)
        c.ln(210, 264.5, 210, 259.0, "bus")
        c.pl([(207.6, 259.0), (212.4, 259.0), (210.0, 255.2)], True, "bus")
        for k in range(4):
            yy = 252.5 - k * 1.1
            c.ln(208.4, yy - 0.9, 211.6, yy + 0.9, "bus")
        c.ln(210, 255.2, 210, 240.4, "bus")
        c.rect(206.6, 231.6, 213.4, 240.4, "sym")
        c.arc(209.6, 236.0, 1.9, -75, 75)
        if inc["kind"] == "MCCB":
            c.rect(207.6, 232.4, 212.4, 234.6, "sym")
            c.tx(210.0, 233.5, "I>", 1.1, "mc", "sym")
        c.tx(215.5, 238.6, "-0Q1", 2.1, "ml", "tag", True)
        c.tx(215.5, 235.6, inc["kind"].replace("ROTARY SWITCH", "ROTARY SW"), 1.8, "ml", "rating")
        c.tx(215.5, 232.8, f"{inc['rating']}A {inc['poles']}", 1.8, "ml", "rating")
        c.tx(204.0, 246.0, f"-CT1..3 {inc.get('ct', '')}  -EM1 {inc.get('meter', '')}", 1.4, "mr", "rating")
        c.ln(210, 231.6, 210, ybus, "bus")
        c.dot(210, ybus, 0.7, "bus")
        c.link(196.0, 229.0, 250.0, 272.0, c.goto.get("inc"))          # incomer -> incoming supply page
        if inc.get("incoming_cable") and inc["incoming_cable"] != "BY CLIENT":
            c.tx(214.0, 249.0, "-W0  " + inc["incoming_cable"] + " (BY CLIENT)", 1.6, "ml", "rating")
    xa, xb = 40.0, 382.0
    c.ln(xa + 3.5, ybus, xb - 3.5, ybus, "bus", 60)
    for x, s in ((xa, "A"), (xb, "B")):
        c.circle(x, ybus, 3.5, "bus")
        c.tx(x, ybus, s, 2.3, "mc", "bus", True)
    for k, f in enumerate(feeders):
        sld_feeder(c, 77.0 + k * 63.5, f, ybus)
    if last:
        c.mt(20, 72.0, 380,
             f"PANEL FULL LOAD CURRENT = {es.fmt(inc['full_load'], 1)} A,  CONTINUOUS LOAD = {es.fmt(inc['continuous'], 1)} A "
             f"(STANDBY EXCLUDED),  CONNECTED LOAD = {es.fmt(inc['connected_kw'], 1)} KW.  INCOMER {int(inc['factor'] * 100)}% OF "
             f"CONTINUOUS LOAD = {es.fmt(inc['calc'], 1)} A -> {inc['text']}.", 1.6, 1, "text")


# ---------------------------------------------------------------------- potentials (EPLAN interruption points)
def _arrow_r(c, x, y, key, label, xref=None, page=None):
    """potential leaving the page to the right: '-> R / 5.4'"""
    c.solid([(x, y + 1.3), (x, y - 1.3), (x + 3.5, y)], key)
    c.tx(x + 4.5, y + 0.9, label, 2.0, "ml", key, True)
    if xref:
        c.tx(x + 4.5 + c.text_w(label, 2.0, True) + 1.2, y + 0.9, f"/ {xref}", 1.3, "ml", "xref")
    if page:
        c.link(x - 2.0, y - 3.0, x + 34.0, y + 3.0, page)


def _arrow_l(c, x, y, key, label, xref=None, page=None):
    """potential entering from the left: 'R / 4.8 ->'"""
    c.solid([(x - 3.5, y + 1.3), (x - 3.5, y - 1.3), (x, y)], key)
    s = f"{label} / {xref}" if xref else label
    c.tx(x - 4.5, y + 0.9, label, 2.0, "mr", key, True)
    if xref:
        c.tx(x - 4.5 - c.text_w(label, 2.0, True) - 1.2, y + 0.9, f"{xref} /", 1.3, "mr", "xref")
    if page:
        c.link(x - 34.0, y - 3.0, x + 2.0, y + 3.0, page)
    return s


def _arrow_u(c, x, y, key, label, xref=None, page=None):
    """potential leaving the page upwards (earthing page PE1 ... to the power pages)"""
    c.solid([(x - 1.2, y), (x + 1.2, y), (x, y + 3.2)], key)
    c.tx(x, y + 5.4, label, 1.7, "mc", key, True)
    if xref:
        c.tx(x, y + 8.0, xref, 1.2, "mc", "xref")
    if page:
        c.link(x - 6.0, y - 1.0, x + 6.0, y + 10.0, page)


def _ct(c, x, y, tag, ratio):
    """current transformer on a horizontal conductor at (x, y): core arcs on the line, S1 / S2 lead points below"""
    for k in range(2):
        c.arc(x - 1.5 + k * 3.0, y, 1.5, 0, 180, "sym")
    c.tx(x, y + 4.6, tag, 1.6, "mc", "tag", True)
    c.tx(x, y + 7.2, ratio, 1.2, "mc", "rating")
    c.tx(x - 4.4, y - 2.4, "S1", 1.0, "mc", "rating")
    c.tx(x + 4.4, y - 2.4, "S2", 1.0, "mc", "rating")


def _breaker3(c, xs, keys, yt, yb, kind, tag, rating):
    """3-pole MCB (contact + cross) or MCCB (+ I> thermal-magnetic release boxes) between yt (top) and yb;
    terminal numbers 1 3 5 on top, 2 4 6 below, mechanical link and handle at the left"""
    mid = (yt + yb) / 2 + (2.0 if kind == "MCCB" else 0.0)
    for i, (x, k) in enumerate(zip(xs, keys)):
        c.ln(x, yt, x, mid + 2.6, k)
        c.ln(x, mid - 2.6, x - 2.1, mid + 2.4, "sym")
        if kind == "MCCB":
            c.rect(x - 2.4, mid - 7.0, x + 2.4, mid - 2.6, "sym")
            c.tx(x, mid - 4.8, "I>", 1.3, "mc", "sym")
            c.ln(x, mid - 7.0, x, yb, k)
        else:
            c.ln(x - 0.7, mid + 2.6 - 0.7, x + 0.7, mid + 2.6 + 0.7, "sym")
            c.ln(x - 0.7, mid + 2.6 + 0.7, x + 0.7, mid + 2.6 - 0.7, "sym")
            c.ln(x, mid - 2.6, x, yb, k)
        c.tx(x + 0.8, yt - 1.0, str(2 * i + 1), 1.15, "ml", "rating")
        c.tx(x + 0.8, yb + 1.1, str(2 * i + 2), 1.15, "ml", "rating")
    c.ln(xs[0] - 4.6, mid, xs[-1] + 0.2, mid, "sym", dashed=True)
    c.rect(xs[0] - 6.2, mid - 0.8, xs[0] - 4.6, mid + 0.8, "sym")
    c.tx(xs[0] - 7.2, mid + 1.4, tag, 2.1, "mr", "tag", True)
    c.tx(xs[0] - 7.2, mid - 1.6, rating, 1.6, "mr", "rating")


def _fuse(c, x, yt, yb, tag, rating):
    """fuse (1F4 2A) on a vertical conductor between yt and yb"""
    c.rect(x - 1.3, yb, x + 1.3, yt, "sym")
    c.ln(x, yb, x, yt, "sym")
    c.tx(x - 2.0, (yt + yb) / 2 + 0.9, tag, 1.4, "mr", "tag", True)
    c.tx(x - 2.0, (yt + yb) / 2 - 1.4, rating, 1.1, "mr", "rating")
    c.tx(x + 1.6, yt - 1.0, "1", 0.95, "ml", "rating")
    c.tx(x + 1.6, yb + 1.0, "2", 0.95, "ml", "rating")


# ---------------------------------------------------------------------- main incoming (WTT-0871 page 4)
def draw_incoming(c, inc, panel, goto):
    """MAIN INCOMING as on every WTT-0871 panel: -X0 terminals (L1 L2 L3 NEU 1PE 2PE) bottom left with the supply
    arrows, -0Q1 MCB (<= 125 A) or MCCB, the three phases up and across the page to the R / Y / B potential arrows
    (distribution block or first power circuit page), N to the transformer page, 1PE / 2PE to the earthing page;
    CTs on the phases into the SELEC MFM384 energy meter (voltage through 1F4-1F6 2 A fuses, 230 V supply on -X5,
    RS485 to the Ethernet converter -A10 and on to the network page); panel load box bottom right"""
    xs = [52.0, 60.0, 68.0, 76.0, 86.0, 94.0]
    keys = ["R", "Y", "B", "N", "PE", "PE"]
    names = ["L1", "L2", "L3", "NEU", "1PE", "2PE"]
    yt = 66.0
    c.tx(44.0, yt, "-X0", 2.2, "mr", "tag", True)
    for x, nm, k in zip(xs, names, keys):
        c.circle(x, yt, 0.9, k)
        c.ln(x, yt - 0.9, x, yt - 6.0, k)
        c.solid([(x - 1.1, yt - 10.0), (x + 1.1, yt - 10.0), (x, yt - 6.0)], k)
        if nm in ("1PE", "2PE"):
            c.tx(x + 1.2, yt + 1.2, nm, 1.1, "ml", "rating")
            c.tx(x + 0.8, yt - 11.5, "POWER EARTH" if nm == "1PE" else "CONTROL EARTH", 1.3, "mr", "PE", rot=90)
        else:
            c.tx(x, yt - 13.4, nm, 1.6, "mc", k, True)
    c.tx(110.0, yt - 20.0, "INCOMING SUPPLY 415V, 3PH, 4W, 50HZ" + ("" if inc.get("incoming_cable") in (None, "BY CLIENT")
                                                                   else f"  -W0 {inc['incoming_cable']}") + "  (BY CLIENT)", 1.4, "ml", "rating")
    yq0, yq1 = 152.0, 168.0
    for x, k in zip(xs[:3], keys[:3]):
        c.ln(x, yt + 0.9, x, yq0, k)
    _breaker3(c, xs[:3], keys[:3], yq1, yq0, inc["kind"], "-0Q1", f"{inc['kind']} {inc['rating']}A")
    c.link(X0 + 4.0, yq0 - 2.0, xs[2] + 6.0, yq1 + 2.0, goto.get("sld"))
    # phases up and across the page; CTs on the horizontal runs
    ybus = {"R": 254.0, "Y": 248.0, "B": 242.0}
    xr = 372.0
    tgt = goto.get("dist") or goto.get("first_motor")
    for x, k in zip(xs[:3], keys[:3]):
        c.pl([(x, yq1), (x, ybus[k]), (xr, ybus[k])], color=k)
        _arrow_r(c, xr, ybus[k], k, k, f"{tgt}.0" if tgt else None, tgt)
    c.pl([(xs[3], yt + 0.9), (xs[3], 228.0), (128.0, 228.0)], color="N")
    _arrow_r(c, 128.0, 228.0, "N", "N", f"{goto.get('trafo')}.0" if goto.get("trafo") else None, goto.get("trafo"))
    for x, nm, yy, col in ((xs[4], "1PE", 220.0, 1), (xs[5], "2PE", 212.0, 6)):
        c.pl([(x, yt + 0.9), (x, yy), (128.0, yy)], color="PE")
        _arrow_r(c, 128.0, yy, "PE", nm, f"{goto.get('earth')}.{col}" if goto.get("earth") else None, goto.get("earth"))
    # energy meter
    mx0, my0, mx1, my1 = 150.0, 140.0, 262.0, 182.0
    c.rect(mx0, my0, mx1, my1, "sym", 35)
    c.tx(mx0 - 2.0, my1 - 4.0, "-EM1", 2.2, "mr", "tag", True)
    c.tx(mx0 + 6.0, my0 + 24.0, (inc.get("meter") or es.ENERGY_METER).split(" ")[0], 3.2, "ml", "text", True)
    c.tx(mx0 + 6.0, my0 + 18.0, " ".join((inc.get("meter") or es.ENERGY_METER).split(" ")[1:]), 2.4, "ml", "text")
    c.tx(mx1 - 6.0, my0 + 21.0, "ENERGY METER", 2.4, "mr", "text")
    top = [("I1 S1", 160.0), ("I1 S2", 168.0), ("I2 S1", 176.0), ("I2 S2", 184.0), ("I3 S1", 192.0), ("I3 S2", 200.0),
           ("+", 238.0), ("-", 246.0)]
    for nm, x in top:
        c.circle(x, my1, 0.8, "sym")
        c.tx(x - 0.9, my1 + 1.6, nm, 0.95, "ml", "rating", rot=90)
    c.tx(242.0, my1 - 4.0, "RS485", 1.3, "mc", "rating")
    bot = [("VN", 160.0), ("V1", 168.0), ("V2", 176.0), ("V3", 184.0), ("L", 216.0), ("N", 224.0)]
    for nm, x in bot:
        c.circle(x, my0, 0.8, "sym")
        c.tx(x + 0.9, my0 - 1.4, nm, 0.95, "mr", "rating", rot=90)
    ct_x = {"R": 186.0, "Y": 200.0, "B": 214.0}
    for i, (k, (s1, s2)) in enumerate(zip(("R", "Y", "B"), ((160.0, 168.0), (176.0, 184.0), (192.0, 200.0)))):
        x, y = ct_x[k], ybus[k]
        _ct(c, x, y, f"-CT{i + 1}", inc.get("ct") or "")
        yj = 232.0 - i * 4.0
        c.pl([(x - 3.0, y - 1.0), (x - 3.0, yj), (s1, yj), (s1, my1 + 0.8)], color="sym")
        c.pl([(x + 3.0, y - 1.0), (x + 3.0, yj - 2.0), (s2, yj - 2.0), (s2, my1 + 0.8)], color="sym")
    c.pl([(168.0, 206.0), (184.0, 206.0), (200.0, 206.0)], color="PE")                   # CT secondaries earthed
    c.pl([(200.0, 206.0), (268.0, 206.0)], color="PE")
    _arrow_r(c, 268.0, 206.0, "PE", "PE1", f"{goto.get('earth')}.3" if goto.get("earth") else None, goto.get("earth"))
    # voltage inputs through 2 A fuses from the load side of -0Q1, neutral straight
    for i, (k, x, fx, yt_, yb_) in enumerate(zip(("R", "Y", "B"), xs[:3], (118.0, 124.0, 130.0), (196.0, 192.0, 188.0), (131.0, 128.0, 125.0))):
        c.dot(x, yt_, 0.5, k)
        c.pl([(x, yt_), (fx, yt_), (fx, 150.0 + 6.0)], color=k)
        _fuse(c, fx, 156.0, 150.0, f"1F{4 + i}", "2A")
        c.pl([(fx, 150.0), (fx, yb_), (bot[i + 1][1], yb_), (bot[i + 1][1], my0 - 0.8)], color=k)
    c.dot(xs[3], 200.0, 0.5, "N")
    c.pl([(xs[3], 200.0), (112.0, 200.0), (112.0, 134.0), (160.0, 134.0), (160.0, my0 - 0.8)], color="N")
    # 230 V supply of the meter on -X5
    for nm, x, no in (("L", 216.0, "7"), ("N", 224.0, "107")):
        c.ln(x, my0 - 0.8, x, 112.0, "sym")
        c.circle(x, 110.0, 0.8, "sym")
        c.tx(x + 1.2, 110.0, no, 1.1, "ml", "rating")
    c.tx(212.0, 110.0, "-X5", 1.8, "mr", "tag", True)
    c.pl([(216.0, 109.2), (216.0, 102.0), (372.0, 102.0)], color="sym")
    c.pl([(224.0, 109.2), (224.0, 97.0), (372.0, 97.0)], color="sym")
    tr = goto.get("trafo")
    _arrow_r(c, 372.0, 102.0, "sym", "F2:2", f"{tr}.8" if tr else None, tr)
    _arrow_r(c, 372.0, 97.0, "sym", "F2:4", f"{tr}.8" if tr else None, tr)
    c.tx(300.0, 105.0, "230VAC", 2.0, "ml", "func", True)
    # RS485 -> Ethernet converter
    ax0, ay0, ax1, ay1 = 300.0, 150.0, 338.0, 180.0
    c.rect(ax0, ay0, ax1, ay1, "sym", 35)
    c.tx(ax0 - 2.0, ay1 - 2.0, "-A10", 2.0, "mr", "tag", True)
    c.tx((ax0 + ax1) / 2, (ay0 + ay1) / 2 + 1.0, "RS485 TO ETH", 1.8, "mc", "text")
    c.tx((ax0 + ax1) / 2, (ay0 + ay1) / 2 - 2.4, "MODBUS TCP", 1.2, "mc", "rating")
    for nm, x in (("+", 310.0), ("-", 328.0)):
        c.circle(x, ay1, 0.8, "sym")
        c.tx(x, ay1 - 3.2, nm, 1.4, "mc", "rating")
        c.ln(x, ay1 + 0.8, x, 196.0, "sym")
        c.circle(x, 198.0, 0.8, "sym")
    c.tx(306.0, 198.0, "-X4", 1.8, "mr", "tag", True)
    c.tx(311.2, 198.0, "2", 1.1, "ml", "rating")
    c.tx(329.2, 198.0, "102", 1.1, "ml", "rating")
    sm = goto.get("plc_sup")
    c.pl([(310.0, 198.8), (310.0, 214.0), (352.0, 214.0)], color="R")
    c.pl([(328.0, 198.8), (328.0, 210.0), (352.0, 210.0)], color="B")
    _arrow_r(c, 352.0, 214.0, "R", "L+", f"{sm}.0" if sm else None, sm)
    _arrow_r(c, 352.0, 210.0, "B", "M", f"{sm}.0" if sm else None, sm)
    for nm, x in (("A", 310.0), ("B", 328.0)):
        c.circle(x, ay0, 0.8, "sym")
        c.tx(x, ay0 + 2.0, nm, 1.4, "mc", "rating")
    c.pl([(238.0, my1 + 0.8), (238.0, 190.0), (292.0, 190.0), (292.0, 136.0), (310.0, 136.0), (310.0, ay0 - 0.8)], color="sym")
    c.pl([(246.0, my1 + 0.8), (246.0, 194.0), (296.0, 194.0), (296.0, 132.0), (328.0, 132.0), (328.0, ay0 - 0.8)], color="sym")
    cm = goto.get("comm")
    c.ln(ax1, 165.0, 352.0, 165.0, "sym")
    _arrow_r(c, 352.0, 165.0, "sym", "P2", f"{cm}.0" if cm else None, cm)
    c.tx(370.0, 160.0, "TO NETWORK SWITCH", 1.4, "ml", "rating")
    # no panel load table on the MAIN INCOMING page (electrical team 2026-11-16) - the load stays in the starter workbook


# ---------------------------------------------------------------------- distribution block (WTT-0871 main panel page 5)
def draw_dist(c, inc, mot_pages, goto):
    """R / Y / B from the main incoming into a UD distribution block, one tap per power circuit page (R1 / 7.4 ...)"""
    inc_p = goto.get("inc")
    n = len(mot_pages)
    step = min(8.0, 96.0 / (n + 2))
    for k, yin, xcol in (("R", 252.0, 70.0), ("Y", 246.0, 196.0), ("B", 240.0, 322.0)):
        _arrow_l(c, 44.0, yin, k, k, f"{inc_p}.8" if inc_p else None, inc_p)
        c.pl([(44.0, yin), (xcol, yin), (xcol, 130.0)], color=k)
        c.tx(xcol - 3.0, 130.0, k, 2.2, "mr", k, True)
        c.ln(xcol, 130.0, xcol + step * (n + 1), 130.0, k, 50)
        for j, pg in enumerate(mot_pages):
            x = xcol + step * (j + 1)
            c.circle(x, 130.0, 0.8, k)
            yy = 122.0 - 4.4 * j
            c.pl([(x, 129.2), (x, yy), (xcol + step * (n + 2) + 8.0, yy)], color=k)
            _arrow_r(c, xcol + step * (n + 2) + 8.0, yy, k, f"{k}{j + 1}", f"{pg}.0", pg)
    c.tx(44.0, 140.0, f"UD-{inc['rating']}A", 2.4, "ml", "func", True)
    c.tx(44.0, 70.0, "DISTRIBUTION BLOCK (COMB BUSBAR): ONE TAP PER POWER CIRCUIT PAGE, R1 Y1 B1 ... FEED THE GV1G09 COMBS", 1.5, "ml", "rating")


# ---------------------------------------------------------------------- earthing (WTT-0871 page 4.1)
def draw_earth(c, panel, mot_pages, goto):
    """power earth bar -XPE (side panels and doors with 10 mm², PE1 ... PEn to the power circuit pages, CT earth),
    control earth to the -X2 / -X3 / -X4 terminal PEs and the SMPS (PE1A)"""
    inc_p = goto.get("inc")
    _arrow_l(c, 60.0, 236.0, "PE", "1PE", f"{inc_p}.1" if inc_p else None, inc_p)
    c.tx(80.0, 240.0, "POWER EARTH", 1.5, "ml", "rating")
    c.pl([(60.0, 236.0), (106.0, 236.0), (106.0, 160.0)], color="PE")
    c.tx(100.0, 160.0, "-XPE", 2.2, "mr", "tag", True)
    terms = [("1", None), ("2", "SIDE PANEL-1"), ("3", "SIDE PANEL-2"), ("4", "DOOR-1"), ("5", "DOOR-2")]
    pes = [(f"PE{i + 1}", pg) for i, pg in enumerate(mot_pages)] + [("PE1", None)]
    pes[-1] = ("PE CT", goto.get("inc"))
    pitch = min(14.0, 150.0 / (len(terms) + len(pes)))
    xs = [106.0 + pitch * i for i in range(len(terms) + len(pes))]
    c.ln(xs[0], 160.0, xs[-1], 160.0, "PE", 50)
    for x, (no, what) in zip(xs, terms):
        c.circle(x, 160.0, 0.9, "PE")
        c.tx(x + 1.3, 158.4, no, 1.1, "ml", "rating")
        if what:
            up = "SIDE" in what
            y1 = 196.0 if up else 124.0
            c.ln(x, 160.0 + (0.9 if up else -0.9), x, y1, "PE")
            c.circle(x, y1, 0.9, "PE")
            c.tx(x, y1 + (3.0 if up else -4.2), what, 1.2, "mc", "func")
            c.tx(x - 1.2, (160.0 + y1) / 2, "10 mm²", 1.1, "mr", "rating")
    for i, (x, (nm, pg)) in enumerate(zip(xs[len(terms):], pes)):
        c.circle(x, 160.0, 0.9, "PE")
        c.tx(x + 1.3, 158.4, str(len(terms) + i + 1), 1.1, "ml", "rating")
        c.ln(x, 160.9, x, 186.0, "PE")
        _arrow_u(c, x, 186.0, "PE", nm, f"{pg}.{1 + i}" if pg else None, pg)
    c.tx((xs[0] + xs[-1]) / 2, 100.0, "POWER EARTHING", 2.2, "mc", "func", True)
    # control earth
    _arrow_l(c, 250.0, 236.0, "PE", "2PE", f"{inc_p}.1" if inc_p else None, inc_p)
    c.tx(270.0, 240.0, "CONTROL EARTH", 1.5, "ml", "rating")
    c.pl([(250.0, 236.0), (300.0, 236.0), (300.0, 150.0)], color="PE")
    c.circle(300.0, 160.0, 0.9, "PE")
    c.tx(301.3, 158.4, "1", 1.1, "ml", "rating")
    # PE1A to the SMPS page removed (16-11-2026): the SMPS is earthed by PE4, closed at its PE terminal
    c.ln(300.0, 150.0, 300.0, 140.0, "PE")
    for i, (nm, x) in enumerate((("X2", 300.0), ("X3", 320.0), ("X4", 340.0))):
        c.pl([(300.0, 140.0), (x, 140.0), (x, 124.0)], color="PE")
        c.circle(x, 122.0, 0.9, "PE")
        c.tx(x + 1.3, 122.0, "PE", 1.1, "ml", "rating")
        c.tx(x - 1.6, 122.0, nm, 1.6, "mr", "tag", True)
    c.tx(320.0, 100.0, "CONTROL EARTHING", 2.2, "mc", "func", True)


# ---------------------------------------------------------------------- power circuits (WTT-0871 POWER CIRCUIT - MOTORS)
# One column (COLW) per DOL circuit, two for star-delta / VFD / soft starter: 10 contactors a page (electrical team
# 2026-11-03).  As the 0871 pages: R Y B (N) bus lines only - no PE bus; the earth starts at the -X1 PE terminal, runs
# in the motor cable (GNYE core) to the motor frame earth.
Y_R, Y_Y, Y_B, Y_N = 260.0, 255.0, 250.0, 245.0                    # bus lines across the page
YQ = (216.0, 200.0)                                                # -Q MPCB (or -F MCB)
YK = (176.0, 162.0)                                                # -K contactor
Y_X1, Y_W, Y_MOT, Y_FUNC = 134.0, 118.0, 90.0, 60.0                # -X1 terminals, -W cable, motor, function text
Y_LR = (192.0, 178.0)                                              # line reactor
Y_DRV = (172.0, 142.0)                                             # VFD / soft starter box (top, bottom)
Y_STAR = (157.0, 145.0)                                            # star contactor of a star-delta circuit (fed at 2/4/6, star point on 1/3/5)
CORE = {"R": "RD", "Y": "YE", "B": "BU", "N": "BK", "PE": "GNYE"}
Y_WIRE = 145.0                                                     # (kept for callers of _wire_no)
Y_XM = Y_X1
PH_PITCH = 6.0                                                     # conductor pitch inside a circuit
X_OFF = 18.0                                                       # first conductor from the slot's left edge


def _mpcb(c, xs, keys, yt, yb, tag, rng, aux=None, aux_xref=None, aux_page=None):
    """-Q motor protection circuit breaker: contact per pole, common thermal / magnetic release (I>), terminal numbers
    1/2 3/4 5/6, mechanical link + handle at the left, 43/44 auxiliary contact (-> PLC HEALTHY) at the right"""
    mid = (yt + yb) / 2 + 2.6
    for i, (x, k) in enumerate(zip(xs, keys)):
        c.ln(x, yt, x, mid + 2.6, k)
        c.ln(x, mid - 2.6, x - 2.1, mid + 2.4, "sym")
        c.rect(x - 2.4, mid - 7.4, x + 2.4, mid - 2.6, "sym")
        c.tx(x, mid - 5.0, "I>", 1.3, "mc", "sym")
        c.ln(x, mid - 7.4, x, yb, k)
        c.tx(x + 0.6, yt - 1.0, str(2 * i + 1), 1.05, "ml", "rating")
        c.tx(x + 0.6, yb + 1.1, str(2 * i + 2), 1.05, "ml", "rating")
    c.ln(xs[0] - 4.8, mid, xs[-1] + 0.2, mid, "sym", dashed=True)
    c.rect(xs[0] - 3.0, mid - 8.0, xs[-1] + 3.0, mid - 2.0, "sym")
    c.rect(xs[0] - 6.4, mid - 0.8, xs[0] - 4.8, mid + 0.8, "sym")
    c.pl([(xs[0] - 5.6, mid - 0.8), (xs[0] - 5.6, mid - 5.0), (xs[0] - 3.0, mid - 5.0)], color="sym")
    c.tx(xs[0] - 7.0, mid + 1.4, tag, 1.9, "mr", "tag", True)
    c.tx(xs[0] - 7.0, mid - 1.6, rng, 1.4, "mr", "rating")
    if aux:
        xa = xs[-1] + 9.0
        a, b = aux.split("/")[0], aux.split("/")[-1]
        c.ln(xa, mid + 6.0, xa, mid + 2.6, "sym")
        c.ln(xa, mid - 2.6, xa - 2.1, mid + 2.4, "sym")
        c.ln(xa, mid - 2.6, xa, mid - 6.0, "sym")
        c.tx(xa + 0.6, mid + 4.6, a, 1.05, "ml", "rating")
        c.tx(xa + 0.6, mid - 4.6, b, 1.05, "ml", "rating")
        if aux_xref:
            c.tx(xa - 0.8, mid - 7.0, f"/{aux_xref}", 1.05, "mr", "xref", rot=90)
        if aux_page:
            c.link(xa - 4.0, mid - 16.0, xa + 4.0, mid + 7.0, aux_page)


def _contactor(c, xs, keys, yt, yb, tag, rating, xref=None, page=None, side="l"):
    mid = (yt + yb) / 2
    for i, (x, k) in enumerate(zip(xs, keys)):
        c.ln(x, yt, x, mid + 2.8, k)
        c.ln(x, mid - 2.8, x, yb, k)
        c.ln(x, mid - 2.8, x - 2.1, mid + 2.5, "sym")
        c.arc(x, mid + 2.8 + 0.6, 0.6, 180, 360, "sym")
        c.tx(x + 0.6, yt - 1.0, str(2 * i + 1), 1.05, "ml", "rating")
        c.tx(x + 0.6, yb + 1.1, str(2 * i + 2), 1.05, "ml", "rating")
    if len(xs) > 1:
        c.ln(xs[0] - 1.0, mid, xs[-1] + 0.2, mid, "sym", dashed=True)
    lx, al = (xs[0] - 3.2, "mr") if side == "l" else (xs[-1] + 3.4, "ml")
    c.tx(lx, mid + 2.6, tag, 1.9, al, "tag", True)
    if xref:
        c.tx(lx, mid, f"/{xref}", 1.15, al, "xref")
    c.tx(lx, mid - 2.6, rating, 1.4, al, "rating")
    if page:
        c.link(lx - (12.0 if side == "l" else 0.0), mid - 4.5, lx + (0.0 if side == "l" else 12.0), mid + 4.5, page)


def _switch(c, xs, keys, yt, yb, kind, tag, rating, nums=True, label_x=None):
    """3/2-pole -F breaker (MCB / MCCB feeder) or plain -K contactor between yt and yb on the conductors xs"""
    mid = (yt + yb) / 2
    for i, (x, k) in enumerate(zip(xs, keys)):
        c.ln(x, yt, x, mid + 2.8, k)
        c.ln(x, mid - 2.8, x, yb, k)
        c.ln(x, mid - 2.8, x - 2.1, mid + 2.5, "sym")
        if kind == "F":
            c.ln(x - 0.7, mid + 2.8 - 0.7, x + 0.7, mid + 2.8 + 0.7, "sym")
            c.ln(x - 0.7, mid + 2.8 + 0.7, x + 0.7, mid + 2.8 - 0.7, "sym")
        else:
            c.arc(x, mid + 2.8 + 0.6, 0.6, 180, 360, "sym")
        if nums:
            c.tx(x + 0.6, yt - 1.0, str(2 * i + 1), 1.05, "ml", "rating")
            c.tx(x + 0.6, yb + 1.1, str(2 * i + 2), 1.05, "ml", "rating")
    if len(xs) > 1:
        c.ln(xs[0] - 1.0, mid, xs[-1] + 0.2, mid, "sym", dashed=True)
    lx = label_x if label_x is not None else xs[0] - 3.2
    c.tx(lx, mid + 1.4, tag, 1.9, "mr", "tag", True)
    c.tx(lx, mid - 1.6, rating, 1.4, "mr", "rating")


def _olr(c, xs, keys, y, tag, rng, label_x=None):
    h = 2.4
    x0, x1 = xs[0] - 2.4, xs[-1] + 2.4
    c.rect(x0, y - h, x1, y + h, "sym")
    for i, x in enumerate(xs):
        if i:
            c.ln((xs[i - 1] + x) / 2, y - h, (xs[i - 1] + x) / 2, y + h, "sym")
        c.pl([(x, y - h), (x, y - 1.0), (x + 1.2, y - 1.0), (x + 1.2, y + 1.0), (x, y + 1.0), (x, y + h)], color=keys[i])
        c.tx(x + 0.6, y + h + 1.0, str(2 * i + 1), 1.05, "ml", "rating")
        c.tx(x + 0.6, y - h - 1.0, str(2 * i + 2), 1.05, "ml", "rating")
    lx = label_x if label_x is not None else x0 - 1.2
    c.tx(lx, y + 1.4, tag, 1.9, "mr", "tag", True)
    c.tx(lx, y - 1.6, rng, 1.4, "mr", "rating")


def _wires(c, xs, keys, y0, y1):
    for x, k in zip(xs, keys):
        c.ln(x, y0, x, y1, k)


def _wire_no(c, xs, keys, names, y=None):
    y = Y_WIRE if y is None else y
    for x, k, s in zip(xs, keys, names):
        c.ln(x - 0.9, y - 1.2, x + 0.9, y + 1.2, k)
        c.tx(x + 1.2, y + 0.4, s, 1.5, "ml", k)


def _x1(c, xs, keys, names, y=None, label="-X1"):
    """-X1 motor terminals: 1U 1V 1W PE1 ..."""
    y = Y_X1 if y is None else y
    for x, k, nm in zip(xs, keys, names):
        c.circle(x, y, 0.8, k)
        c.tx(x + 1.0, y - 0.2, nm, 1.0, "ml", "rating")
    if label:
        c.tx(xs[0] - 3.2, y, label, 1.8, "mr", "tag", True)


def _terms(c, xs, keys, start, label="-XM", y=None):
    y = Y_X1 if y is None else y
    for i, (x, k) in enumerate(zip(xs, keys)):
        c.circle(x, y, 0.8, k)
        c.tx(x + 1.0, y - 0.2, str(start + i), 1.1, "ml", "rating")
    c.tx(xs[0] - 3.2, y, label, 1.8, "mr", "tag", True)
    return start + len(xs)


def _cable(c, xs, tag, text, y=None, keys=None):
    """-W cable marker with the core colours (RD YE BU GNYE) as on the WTT-0871 power pages"""
    y = Y_W if y is None else y
    c.ln(xs[0] - 3.0, y, xs[-1] + 3.0, y, "sym")
    for i, x in enumerate(xs):
        c.ln(x - 1.0, y - 1.0, x + 1.0, y + 1.0, "sym")
        if keys:
            c.tx(x + 0.3, y - 2.2, CORE.get(keys[i], ""), 0.75, "ml", keys[i])
    c.tx(xs[0] - 3.8, y + 1.8, tag, 1.8, "mr", "tag", True)
    c.tx(xs[0] - 3.8, y - 1.3, text, 1.25, "mr", "rating")


def _frame_earth(c, xpe, xm, r):
    """earth of the motor frame as on the 0871 pages: the GNYE core runs down beside the motor and ends on the frame
    (no earth lead into the motor winding - electrical team 2026-11-03)"""
    yb = Y_MOT - r - 4.0
    px, py = xm + r * math.cos(math.radians(-40)), Y_MOT + r * math.sin(math.radians(-40))
    c.pl([(xpe, Y_W), (xpe, yb), (px + 2.2, yb), (px + 2.2, py - 1.2)], color="PE")
    c.ln(px + 1.0, py - 2.4, px + 3.4, py, "sym")
    c.tx(px + 3.0, py - 2.2, "PE", 1.05, "ml", "PE")


def _motor_ep(c, xm, ins, keys, pe_x, f, r=6.0, term=("U1", "V1", "W1")):
    """conductors ins (x at Y_W) into the motor top, PE to the frame, tag + kW / A at the left"""
    n = len(ins)
    for i, (x, k) in enumerate(zip(ins, keys)):
        ang = math.radians(150 - 120 * i / max(1, n - 1)) if n > 1 else math.radians(90)
        px, py = xm + r * math.cos(ang), Y_MOT + r * math.sin(ang)
        c.pl([(x, Y_W), (x, py + 4.0), (px, py)], color=k)
        if i < len(term):
            c.tx(px + (0.5 if px >= xm else -0.5), py + 1.6, term[i], 1.0, "ml" if px >= xm else "mr", "rating")
    _motor(c, xm, Y_MOT, f.get("phase", 3), r)
    if pe_x is not None:
        _frame_earth(c, pe_x, xm, r)
    _motor_data(c, xm - r - 1.5, f)


def _motor_data(c, x, f, y=None):
    """motor block as on the WTT-0871 power pages: tag, 'kW / A', connection"""
    y = Y_MOT if y is None else y
    conn = "STAR-DELTA" if f.get("starter") == "SD" else ("STAR CONNECTION" if (f.get("kw") or 0) <= 3 else "DELTA CONNECTION")
    if f.get("phase") == 1:
        conn = f"{f.get('v') or 230}V 1 PHASE"
    c.tx(x, y + 2.0, f.get("tag") or f"-M{f['no']}", 1.8, "mr", "tag", True)
    amps = es.fmt(f.get("flc"), 2) if f.get("flc") else "TBC"
    c.tx(x, y - 0.6, f"{es.kw_text(f.get('kw')).replace('kW', 'KW')} / {amps}A", 1.2, "mr", "rating")
    c.tx(x, y - 2.8, conn, 0.9, "mr", "rating")


def _drive_box(c, xs, keys, xpe, x0, x1, f, vfd_make, goto):
    """-U VFD / soft starter box between Y_DRV: mains R/L1 S/L2 T/L3 on top, motor U/T1 V/T2 W/T3 + PE below, the
    control terminal groups (digital inputs, analogue, relay outputs) along the bottom as on the Yaskawa page"""
    n = f["no"]
    ytop, ybot = Y_DRV
    c.rect(x0, ybot, x1, ytop, "sym", 35)
    st = f.get("starter")
    c.tx(x0 - 1.2, ytop - 3.0, f"-U{n}", 1.9, "mr", "tag", True)
    c.tx(x0 - 1.2, ytop - 6.0, f"{es.fmt(f.get('vfd'))} kW" if st == "VFD" else "SOFT", 1.3, "mr", "rating")
    c.tx((x0 + x1) / 2 + 12.0, (ytop + ybot) / 2 + 4.0, (vfd_make or "VFD").upper(), 2.8, "mc", "text", True)
    c.tx((x0 + x1) / 2 + 12.0, (ytop + ybot) / 2 - 1.0, f"{'VFD' if st == 'VFD' else 'SOFT STARTER'} {es.fmt(f.get('vfd') or f.get('kw'))} kW  415V 3PH"
         + ("  ND" if st == "VFD" else ""), 1.2, "mc", "rating")
    for x, nm in zip(xs, ("R/L1", "S/L2", "T/L3")):
        c.circle(x, ytop, 0.8, "sym")
        c.tx(x + 0.8, ytop - 2.2, nm, 0.85, "ml", "rating")
    c.tx(xs[0] - 1.0, ytop - 4.6, "power supply", 0.85, "ml", "rating")
    for x, nm in zip(xs + [xpe], ("U/T1", "V/T2", "W/T3", "PE")):
        c.circle(x, ybot, 0.8, "sym")
        c.tx(x + 0.8, ybot + 1.6, nm, 0.85, "ml", "rating")
    c.tx(xs[0] - 1.0, ybot + 4.0, "motor", 0.85, "ml", "rating")
    groups = [("S1", "RUN"), ("S2", ""), ("SN", "COM"), ("A1", "REF"), ("AC", ""), ("AM", "FB"), ("M1", "RUN"), ("M2", ""),
              ("MA", "FLT"), ("MB", ""), ("MC", "")]
    gx = xpe + 10.0
    for i, (t, s) in enumerate(groups):
        x = gx + i * 5.0
        if x > x1 - 3.0:
            break
        c.circle(x, ybot, 0.8, "sym")
        c.tx(x, ybot + 1.6, t, 0.8, "mc", "rating")
        if s:
            c.tx(x, ybot + 3.6, s, 0.75, "mc", "xref")
    c.tx(gx, ytop - 2.6, "DI S1-S8 / AI A1-A3 / RELAY M1-M2, MA-MC (PLC PAGES)", 0.85, "ml", "rating")
    c.link(x0, ybot, x1, ytop, goto.get("ao_of", {}).get(n) or goto.get("do_of_feeder", {}).get(n))


def slot_width(f):
    return 2 if f.get("starter") in ("SD", "VFD", "SOFT") else 1


def motor_circuit(c, sx0, f, goto, ph1="R", vfd_make=None):
    """one WTT-0871 power circuit in the column starting at sx0: taps off the R Y B (N) bus lines, -Q MPCB with its
    43/44 aux (-> PLC HEALTHY page), -K contactor (-> control page), -X1 terminals nU nV nW PEn, -W0n cable with core
    colours, motor with tag / kW / A and frame earth, function text.  VFD / soft starter and star-delta take two columns."""
    n, st = f["no"], f["starter"]
    one = f.get("phase") == 1
    wide = slot_width(f)
    mpcb = (f.get("sw") or "MPCB") == "MPCB"
    keys = [ph1, "N"] if one else ["R", "Y", "B"]
    xs = [sx0 + X_OFF + i * PH_PITCH for i in range(len(keys))]
    xpe = xs[-1] + PH_PITCH
    ybus = {"R": Y_R, "Y": Y_Y, "B": Y_B, "N": Y_N}
    for x, k in zip(xs, keys):
        c.dot(x, ybus[k], 0.5, k)
        c.ln(x, ybus[k], x, YQ[0], k)
    di = goto.get("di_of", {}).get(n)
    qtag = f"-Q{n}" if mpcb else f"-F{n}"
    if mpcb:
        _mpcb(c, xs, keys, YQ[0], YQ[1], qtag, f.get("sw_rating") or "-", "43/44", f"{di[0]}.{di[1]}" if di else None, di[0] if di else None)
    else:
        _switch(c, xs, keys, YQ[0], YQ[1], "F", qtag, f.get("sw_text") or "MCB")
    cx = sx0 + SLOT * wide / 2
    ct = goto.get("ctrl_of", {}).get(n)
    ccol = goto.get("ctrl_col", {}).get(n, 0)
    cxref = f"{ct}.{ccol}" if ct else None
    has_olr = f.get("olr") not in (None, "-", "")
    if st in ("VFD", "SOFT"):
        y = YQ[1]
        if st == "VFD" and f.get("reactor"):
            _wires(c, xs, keys, y, Y_LR[0])
            for i, (x, k) in enumerate(zip(xs, keys)):
                for j in range(3):
                    c.arc(x, Y_LR[1] + 3.0 + j * 2.6, 1.3, 270, 90, k)
                c.ln(x, Y_LR[0], x, Y_LR[1] + 3.0 + 2 * 2.6 + 1.3, k)
                c.ln(x, Y_LR[1], x, Y_LR[1] + 3.0 - 1.3, k)
                c.tx(x + 0.8, Y_LR[0] - 1.0, f"X{2 * i + 1}", 0.85, "ml", "rating")
                c.tx(x + 0.8, Y_LR[1] + 1.0, f"X{2 * i + 2}", 0.85, "ml", "rating")
            c.tx(xs[0] - 3.2, (Y_LR[0] + Y_LR[1]) / 2 + 1.4, f"-LR{n}", 1.9, "mr", "tag", True)
            c.tx(xs[0] - 3.2, (Y_LR[0] + Y_LR[1]) / 2 - 1.6, f"{es.fmt(f.get('vfd'))}KW", 1.3, "mr", "rating")
            y = Y_LR[1]
        _wires(c, xs, keys, y, Y_DRV[0] + 0.8)
        _drive_box(c, xs, keys, xpe, sx0 + 8.0, sx0 + 2 * SLOT - 6.0, f, vfd_make, goto)
        _wires(c, xs, keys, Y_DRV[1] - 0.8, Y_X1 + 0.8)
        c.ln(xpe, Y_DRV[1] - 0.8, xpe, Y_X1 + 0.8, "PE")                     # drive PE terminal -> -X1 PE
    elif st == "SD":
        return _sd_circuit(c, sx0, f, xs, keys, xpe, qtag, mpcb, cxref, ct, goto)
    else:
        _wires(c, xs, keys, YQ[1], YK[0])
        _contactor(c, xs, keys, YK[0], YK[1], f"-K{n}", f.get("contactor") or "-", cxref, ct)
        y_low = YK[1]
        if has_olr:
            _wires(c, xs, keys, YK[1], YK[1] - 6.0 + 2.4)
            _olr(c, xs, keys, YK[1] - 6.0, f"-QR{n}", f.get("olr") or "-")
            y_low = YK[1] - 6.0 - 2.4
        _wires(c, xs, keys, y_low, Y_X1 + 0.8)
    names = [f"{n}P", f"{n}N", f"PE{n}"] if one else [f"{n}U", f"{n}V", f"{n}W", f"PE{n}"]
    _x1(c, xs + [xpe], keys + ["PE"], names)
    _wires(c, xs + [xpe], keys + ["PE"], Y_X1 - 0.8, Y_W)
    _cable(c, xs + [xpe], f"-W{n:02d}", f.get("cable_dwg") or cable_short(f.get("cable_text") or "-"), keys=keys + ["PE"])
    _motor_ep(c, xs[1] if not one else (xs[0] + xs[1]) / 2, xs, keys, xpe, f, term=("1", "2") if one else ("U1", "V1", "W1"))
    _func_text(c, cx, Y_FUNC, f, SLOT * wide - 5)
    c.link(sx0 + 2, Y_FUNC - 7.0, sx0 + SLOT * wide - 2, Y_MOT + 9.0, goto.get("ctrl_of", {}).get(n))
    return None


def _sd_circuit(c, sx0, f, xs, keys, xpe, qtag, mpcb, cxref, ct, goto):
    """star-delta over two columns: MPCB on the line, -KnM main and -KnD delta contactors fed by nested bridges from the
    MPCB output (B highest, no crossing - as the shared-MPCB pairs of the 0871 set), -KnS star contactor on the delta
    outputs with the star point below it, six motor leads on two cables -W0nA / -W0nB"""
    n = f["no"]
    parts = str(f.get("contactor") or "--").split("-") + ["", "", ""]
    xd = [sx0 + 42.0 + i * PH_PITCH for i in range(3)]
    xpe = xd[-1] + PH_PITCH
    xst = [sx0 + 65.0 + i * PH_PITCH for i in range(3)]
    for i, (x, k, dx) in enumerate(zip(xs, keys, xd)):              # MPCB outputs bridged to the delta contactor
        yy = YQ[1] - 3.0 - (2 - i) * 3.0
        c.dot(x, yy, 0.45, k)
        c.pl([(x, yy), (dx, yy), (dx, YK[0])], color=k)
    _wires(c, xs, keys, YQ[1], YK[0])
    _contactor(c, xs, keys, YK[0], YK[1], f"-K{n}M", f"{parts[0]}A", cxref, ct)
    _contactor(c, xd, keys, YK[0], YK[1], f"-K{n}D", f"{parts[1]}A", cxref, ct)
    has_olr = f.get("olr") not in (None, "-", "")
    y_low = YK[1]
    if has_olr:
        _wires(c, xs, keys, YK[1], YK[1] - 6.0 + 2.4)
        _olr(c, xs, keys, YK[1] - 6.0, f"-QR{n}", f.get("olr") or "-")
        y_low = YK[1] - 6.0 - 2.4
    _wires(c, xs, keys, y_low, Y_X1 + 0.8)
    ytop_s, ybot_s = YK                                             # star contactor in line with -KnM / -KnD (2026-11-16)
    for i, (dx, sx, k) in enumerate(zip(xd, xst, keys)):            # delta outputs, star contactor across them
        c.ln(dx, YK[1], dx, Y_X1 + 0.8, k)
        yy = ybot_s - 3.0 - i * 2.4                                 # fed from below into 2/4/6 (B lowest, no crossing)
        c.dot(dx, yy, 0.45, k)
        c.pl([(dx, yy), (sx, yy), (sx, ybot_s)], color=k)
    _contactor(c, xst, keys, ytop_s, ybot_s, f"-K{n}S", f"{parts[2]}A", cxref, ct, side="l")
    c.ln(xst[0], ytop_s + 2.0, xst[-1], ytop_s + 2.0, "sym")        # star point shorted across the top 1/3/5
    for sx in xst:
        c.ln(sx, ytop_s, sx, ytop_s + 2.0, "sym")
    c.tx((xst[0] + xst[-1]) / 2, ytop_s + 3.4, "STAR POINT", 1.0, "mc", "rating")
    _x1(c, xs, keys, [f"{n}U1", f"{n}V1", f"{n}W1"])
    _x1(c, xd + [xpe], keys + ["PE"], [f"{n}U2", f"{n}V2", f"{n}W2", f"PE{n}"], label=None)
    _wires(c, xs + xd + [xpe], keys + keys + ["PE"], Y_X1 - 0.8, Y_W)
    run = (f.get("cable_dwg") or "-").replace(" x2", "")
    _cable(c, xs, f"-W{n:02d}A", run, keys=keys)
    _cable(c, xd + [xpe], f"-W{n:02d}B", run, keys=keys + ["PE"])
    xm = (xs[-1] + xd[0]) / 2
    r = 7.0
    pts = list(zip(xs, keys)) + list(zip(xd, keys))
    for i, (x, k) in enumerate(pts):
        ang = math.radians(165 - 150 * i / 5)
        px, py = xm + r * math.cos(ang), Y_MOT + r * math.sin(ang)
        c.pl([(x, Y_W), (x, py + 4.0), (px, py)], color=k)
        c.tx(px + (0.5 if px >= xm else -0.5), py + 1.5, ("U1", "V1", "W1", "W2", "U2", "V2")[i], 0.95,
             "ml" if px >= xm else "mr", "rating")
    _motor(c, xm, Y_MOT, 3, r)
    _frame_earth(c, xpe, xm, r)
    _motor_data(c, xm - r - 1.5, f)
    _func_text(c, sx0 + SLOT, Y_FUNC, f, 2 * SLOT - 6)
    c.link(sx0 + 2, Y_FUNC - 7.0, sx0 + 2 * SLOT - 2, Y_MOT - r - 1.0, goto.get("ctrl_of", {}).get(n))
    return None


def _vfd_page(part):
    """plan fields of a VFD page: the page description is the drive's tag and name ('AB-101 BIO BLOWER-I', 0871)"""
    if len(part) == 1 and part[0].get("starter") == "VFD":
        f = part[0]
        return dict(vfd=True, desc=" ".join(x for x in (f.get("tag"), f.get("desc")) if x).upper()[:48] or f"-U{f['no']} VFD")
    return {}


def motor_pages(feeders):
    """power pages: 10 columns of DOL / star-delta / soft-starter circuits; every VFD on a page of its own (WTT-0871
    FILTRATION VFD PANEL, drawn by draw_vfd), in feeder order"""
    pages, cur, used = [], [], 0
    for f in feeders:
        if f.get("starter") == "VFD":
            if cur:
                pages.append(cur)
                cur, used = [], 0
            pages.append([f])
            continue
        s = slot_width(f)
        if used + s > SLOTS and cur:
            pages.append(cur)
            cur, used = [], 0
        cur.append(f)
        used += s
    if cur:
        pages.append(cur)
    return pages


def draw_motors(c, part, goto, src, src_col, nxt, vfd_make=None, rot=0):
    """one POWER CIRCUIT - MOTORS page: R Y B (N) bus lines across the page from the left potentials (distribution
    block / main incoming / previous page) through a GV1G09 comb busbar to the right potentials (next page), then the
    feeder circuits of `part`; returns the 1-phase rotation counter"""
    lines = [("R", Y_R), ("Y", Y_Y), ("B", Y_B)]
    if any(f.get("phase") == 1 for f in part):
        lines.append(("N", Y_N))
    xl, xr = X0 + 16.0, X1 - 30.0                       # bus starts left of the first circuit's taps (2026-11-16)
    for k, y in lines:
        if k == "N":
            src_p, col = goto.get("trafo") or goto.get("inc"), 0
        else:
            src_p, col = src, src_col
        _arrow_l(c, xl, y, k, k, f"{src_p}.{col}" if src_p else None, src_p)
        c.ln(xl, y, xr, y, k, 35 if k in ("R", "Y", "B") else None)
        if nxt and k in ("R", "Y", "B"):
            _arrow_r(c, xr, y, k, k, f"{nxt}.0", nxt)
        else:
            c.ln(xr, y, xr + 2.0, y, k)
    slot = 0
    for f in part:
        ph1 = "R"
        if f.get("phase") == 1:
            ph1 = ("R", "Y", "B")[rot % 3]
            rot += 1
        motor_circuit(c, X0 + slot * SLOT, f, goto, ph1, vfd_make)
        slot += slot_width(f)
    return rot


# ---------------------------------------------------------------------- VFD page (WTT-0871 FILTRATION VFD PANEL, one page per drive)
# User 2026-11-04 'vfd diagram also same like eplan library': every VFD feeder gets its own page as in the 0871 VFD
# panel ('AB-101 BIO BLOWER-I'): R Y B taps -> -Qn MPCB -> -LRn line reactor (housing to PE) -> -Un drive drawn as the
# maker's EPLAN macro (elec_vfd.LIB: all power / control terminals with their names and groups, logo, series, on-board
# switches and ports) -> -X1 nU nV nW PEn -> -W0n with core colours -> motor (frame earth; PTC to the drive through -X2
# for submersibles).  The hard-wired PLC signals leave the drive terminals as EPLAN interruption arrows with the PLC
# address and page.column (RUN from -SRn 11/14 on the control page, RUNNING / HEALTHY to the DI card, speed reference
# from the AO card, frequency feedback to the AI card); Modbus RTU D+ / D- to the network page.
VY_Q = (236.0, 218.0)                                   # MPCB
VY_LR = (210.0, 194.0)                                  # line reactor
VY_TOP, VY_BOT = 186.0, 128.0                           # drive box
VY_TT, VY_TB = 182.5, 131.5                             # top / bottom terminal rows
VY_X1, VY_W, VY_MOT, VY_FUNC = 106.0, 92.0, 66.0, 44.0  # -X1, cable, motor, function text
V_PITCH = 7.6


def _vt(c, x, y, name, below=True, h=1.05):
    """drive terminal: circle + name (and the small function text of a numbered terminal '53:AI')"""
    c.circle(x, y, 0.9, "sym")
    nm, _, sub = str(name).partition(":")
    s = -1.0 if below else 1.0
    c.tx(x, y + s * 2.4, nm, h, "mc", "text")
    if sub:
        c.tx(x, y + s * 4.1, sub, 0.75, "mc", "rating")


def _v_row(groups, x_from, x_to, max_pitch=11.5):
    """positions of the grouped terminals between x_from and x_to: [(x, name, group_index)], group centres"""
    nt = sum(len(t) for _, t in groups)
    ng = len(groups)
    if not nt:
        return [], []
    pitch = min(max_pitch, (x_to - x_from) / max(1.0, nt - 1 + 1.6 * (ng - 1)))
    out, centres, x = [], [], x_from
    for gi, (_, terms) in enumerate(groups):
        xs = []
        for t in terms:
            out.append((x, t, gi))
            xs.append(x)
            x += pitch
        centres.append((xs[0] + xs[-1]) / 2 if xs else x)
        x += pitch * 0.6
    return out, centres


def _v_find(pos, name, near=None):
    cand = [x for x, t, _ in pos if es_tname(t) == es_tname(name)]
    if not cand:
        return None
    return min(cand, key=lambda x: abs(x - near)) if near is not None else cand[0]


def es_tname(t):
    return str(t).split(":")[0]


def _v_feature(c, kind, x, yc, lines):
    """on-board switch / port of the drive (EPLAN macro detail); returns the width used"""
    th = 1.6
    if kind == "toggle":
        c.rect(x, yc - 7.0, x + 6.0, yc + 7.0, "sym")
        c.circle(x + 3.0, yc + 3.5, 1.8, "sym")
        c.circle(x + 3.0, yc - 3.5, 1.8, "sym")
        c.ln(x + 1.2, yc - 3.5, x + 4.8, yc - 3.5, "sym")
        c.ln(x + 3.0, yc - 5.3, x + 3.0, yc - 1.7, "sym")
        c.tx(x + 7.4, yc + 3.5, "ON", 1.5, "ml", "text")
        c.tx(x + 7.4, yc - 3.5, "OFF", 1.5, "ml", "text")
        for i, s in enumerate(lines):
            c.tx(x - 1.0, yc - 9.6 - i * 2.4, s, th, "ml", "text")
        return max(15.0, max(c.text_w(s, th) for s in lines) - 1.0)
    if kind in ("dip", "slide"):
        w = 22.0
        c.rect(x, yc - 2.2, x + w, yc + 2.2, "sym")
        a, b = ("V", "I") if kind == "dip" else ("Off", "On")
        c.tx(x + 1.4, yc, a, 1.5, "ml", "text")
        c.tx(x + w - 1.4, yc, b, 1.5, "mr", "text")
        c.rect(x + 8.0, yc - 1.3, x + 14.0, yc + 1.3, "sym")
        c.fill(x + (11.0 if kind == "dip" else 8.0), yc - 1.3, x + (14.0 if kind == "dip" else 11.0), yc + 1.3, "sym")
        for i, s in enumerate(lines):
            c.tx(x + w + 2.0, yc + 1.2 - i * 2.4, s, th, "ml", "text")
        return w + 2.0 + max(c.text_w(s, th) for s in lines)
    if kind == "ptcsel":
        c.rect(x, yc - 10.0, x + 6.0, yc + 10.0, "sym")
        c.tx(x + 3.0, yc + 7.6, "PTC", 1.4, "mc", "text")
        c.tx(x + 3.0, yc - 7.6, "AI", 1.4, "mc", "text")
        c.rect(x + 1.8, yc - 4.0, x + 4.2, yc + 3.0, "sym")
        c.fill(x + 1.8, yc - 4.0, x + 4.2, yc - 0.5, "sym")
        for i, s in enumerate(lines):
            c.tx(x + 8.0, yc + 8.0 - i * 2.4, s, th, "ml", "text")
        return 8.0 + max(c.text_w(s, th) for s in lines)
    if kind == "jumper":
        c.rect(x, yc - 10.0, x + 10.0, yc + 10.0, "sym")
        c.fill(x + 1.2, yc + 0.8, x + 4.4, yc + 8.8, "sym")
        c.fill(x + 5.6, yc + 0.8, x + 8.8, yc + 8.8, "sym")
        c.circle(x + 2.8, yc - 5.0, 1.4, "sym")
        c.circle(x + 7.2, yc - 5.0, 1.4, "sym")
        c.pl([(x - 1.0, yc + 8.0), (x - 2.2, yc + 8.0), (x - 2.2, yc - 8.0), (x - 1.0, yc - 8.0)], color="sym")
        c.tx(x - 3.0, yc + 4.0, "V", 1.3, "mr", "text")
        c.tx(x - 3.0, yc - 4.0, "I", 1.3, "mr", "text")
        for i, s in enumerate(lines):
            c.tx(x + 12.0, yc + 6.0 - i * 2.4, s, th, "ml", "text")
        return 12.0 + max(c.text_w(s, th) for s in lines)
    if kind == "rj45":
        c.rect(x, yc - 5.0, x + 11.0, yc + 5.0, "sym", 30)
        c.pl([(x + 2.0, yc - 2.5), (x + 9.0, yc - 2.5), (x + 9.0, yc + 1.5), (x + 7.0, yc + 1.5), (x + 7.0, yc + 3.0),
              (x + 4.0, yc + 3.0), (x + 4.0, yc + 1.5), (x + 2.0, yc + 1.5)], True, "sym")
        c.ln(x + 2.0, yc - 1.0, x + 9.0, yc - 1.0, "sym")
        for i, s in enumerate(lines):
            c.tx(x + 13.0, yc + 2.4 - i * 2.4, s, th, "ml", "text")
        return 13.0 + max(c.text_w(s, th) for s in lines)
    if kind == "usb":
        c.rect(x, yc - 2.2, x + 10.0, yc + 2.2, "sym", 30)
        c.fill(x + 2.0, yc - 0.6, x + 8.0, yc + 1.0, "sym")
        for i, s in enumerate(lines):
            c.tx(x + 12.0, yc + 1.2 - i * 2.4, s, th, "ml", "text")
        return 12.0 + max(c.text_w(s, th) for s in lines)
    # keypad
    c.rect(x, yc - 10.0, x + 15.0, yc + 10.0, "sym", 30)
    c.rect(x + 2.0, yc + 1.5, x + 13.0, yc + 8.0, "sym")
    for i in range(3):
        for j in range(2):
            c.circle(x + 3.5 + i * 4.0, yc - 2.5 - j * 4.0, 1.0, "sym")
    for i, s in enumerate(lines):
        c.tx(x + 17.0, yc + 4.0 - i * 2.4, s, th, "ml", "text")
    return 17.0 + max(c.text_w(s, th) for s in lines)


def _v_relay(c, xcom, xno, xnc, y):
    """relay contact drawn above its terminals inside the drive (Yaskawa M1/M2, MA/MB/MC ...)"""
    yt = y + 6.5
    if xno is not None:
        c.ln(xno, y + 0.9, xno, y + 4.6, "sym")
    if xnc is not None:
        c.pl([(xnc, y + 0.9), (xnc, yt), (xnc + 1.6 * (1 if xcom > xnc else -1), yt)], color="sym")
    c.ln(xcom, y + 0.9, xcom, y + 3.6, "sym")
    tip = xno if xno is not None else xcom + 3.0
    c.ln(xcom, y + 3.6, tip + (0.8 if tip < xcom else -0.8), yt + 0.6, "sym")


def _v_down(c, x, y, txt, ref=None, page=None, key="sym"):
    c.solid([(x - 1.0, y + 2.4), (x + 1.0, y + 2.4), (x, y)], key)
    if txt:
        c.tx(x - 0.6, y - 1.5, txt, 1.2, "mr", "func", rot=90)
    if ref:
        c.tx(x + 1.2, y - 1.5, ref, 1.0, "mr", "xref", rot=90)
    if page:
        c.link(x - 3.0, y - 30.0, x + 3.0, y + 3.0, page)


def _v_up(c, x, y, txt, ref=None, page=None, key="sym"):
    c.solid([(x - 1.0, y), (x + 1.0, y), (x, y + 2.4)], key)
    if txt:
        c.tx(x - 0.6, y + 3.6, txt, 1.2, "ml", "func", rot=90)
    if ref:
        c.tx(x + 1.2, y + 3.6, ref, 1.0, "ml", "xref", rot=90)
    if page:
        c.link(x - 3.0, y - 1.0, x + 3.0, y + 32.0, page)


def draw_vfd(c, f, panel, goto, src, src_col, nxt):
    import elec_vfd as ev
    L = ev.lib(panel.get("vfd_make"))
    n = f["no"]
    tag = f.get("tag") or f"M{n}"
    keys = ["R", "Y", "B"]
    xs = [X0 + 28.0 + i * V_PITCH for i in range(3)]
    xpe = xs[-1] + V_PITCH
    # bus lines across the page (taps for this drive), interruption points to the neighbouring power pages
    xl, xr = X0 + 22.0, X1 - 30.0
    for k, y in (("R", Y_R), ("Y", Y_Y), ("B", Y_B)):
        _arrow_l(c, xl, y, k, k, f"{src}.{src_col}" if src else None, src)
        c.ln(xl, y, xr, y, k, 35)
        if nxt:
            _arrow_r(c, xr, y, k, k, f"{nxt}.0", nxt)
        else:
            c.ln(xr, y, xr + 2.0, y, k)
    ybus = {"R": Y_R, "Y": Y_Y, "B": Y_B}
    for x, k in zip(xs, keys):
        c.dot(x, ybus[k], 0.5, k)
        c.ln(x, ybus[k], x, VY_Q[0], k)
    mpcb = (f.get("sw") or "MPCB") == "MPCB"
    if mpcb:
        _mpcb(c, xs, keys, VY_Q[0], VY_Q[1], f"-Q{n}", f.get("sw_rating") or "-")
    else:
        _switch(c, xs, keys, VY_Q[0], VY_Q[1], "F", f"-F{n}", f.get("sw_text") or "MCB")
    y = VY_Q[1]
    earth = goto.get("earth")
    if f.get("reactor"):
        _wires(c, xs, keys, y, VY_LR[0])
        for i, (x, k) in enumerate(zip(xs, keys)):
            for j in range(3):
                c.arc(x, VY_LR[1] + 3.0 + j * 2.6, 1.3, 270, 90, k)
            c.ln(x - 1.6, VY_LR[1] + 2.0, x - 1.6, VY_LR[0] - 2.0, "sym")                # iron core
            c.ln(x, VY_LR[0], x, VY_LR[1] + 3.0 + 2 * 2.6 + 1.3, k)
            c.ln(x, VY_LR[1], x, VY_LR[1] + 3.0 - 1.3, k)
            c.tx(x + 0.8, VY_LR[0] - 1.0, f"X{2 * i + 1}", 0.95, "ml", "rating")
            c.tx(x + 0.8, VY_LR[1] + 1.0, f"X{2 * i + 2}", 0.95, "ml", "rating")
        ym = (VY_LR[0] + VY_LR[1]) / 2
        c.ln(xs[0] - 1.6, VY_LR[1] + 2.0, xs[-1] + 1.3, VY_LR[1] + 2.0, "sym")
        c.circle(xs[-1] + 1.8, ym, 0.6, "PE")
        c.ln(xs[-1] + 2.4, ym, xs[-1] + 14.0, ym, "PE")
        _arrow_r(c, xs[-1] + 14.0, ym, "PE", f"{n}PE", f"{earth}.0" if earth else None, earth)
        c.tx(xs[0] - 3.2, ym + 1.4, f"-LR{n}", 1.9, "mr", "tag", True)
        c.tx(xs[0] - 3.2, ym - 1.6, f"{es.fmt(f.get('vfd'))}KW", 1.3, "mr", "rating")
        y = VY_LR[1]
    _wires(c, xs, keys, y, VY_TT + 0.9)
    # ---- drive box (maker macro)
    bx0, bx1 = X0 + 20.0, X1 - 16.0
    c.rect(bx0, VY_BOT, bx1, VY_TOP, "sym", 35)
    c.tx(bx0 - 1.5, VY_TOP - 3.0, f"-U{n}", 2.2, "mr", "tag", True)
    c.tx(bx0 - 1.5, VY_TOP - 6.2, f"{es.fmt(f.get('vfd'))} kW", 1.3, "mr", "rating")
    for x, t in zip(xs, L["mains"]):
        _vt(c, x, VY_TT, t, True)
    c.tx(xs[1], VY_TT - 7.0, "power supply", 1.2, "mc", "text")
    top_pos, top_c = _v_row(L["top"], xpe + 16.0, bx1 - 16.0)
    for x, t, gi in top_pos:
        _vt(c, x, VY_TT, t, True)
    for (lab, _), xc in zip(L["top"], top_c):
        c.tx(xc, VY_TT - 7.0, lab, 1.2, "mc", "text")
    sx, sy = bx1 - 7.0, VY_TT - 4.0                                                      # shield / earth symbol
    c.circle(sx, sy, 2.6, "sym")
    for i, w in enumerate((3.0, 2.0, 1.0)):
        c.ln(sx - w / 2, sy - 0.4 - i * 0.9, sx + w / 2, sy - 0.4 - i * 0.9, "sym")
    c.ln(sx, sy + 0.4, sx, sy + 2.0, "sym")
    c.ln(sx + 1.8, sy + 1.9, sx + 1.8, sy + 4.6, "sym")
    c.tx(sx + 2.4, sy + 4.2, es_tname(L["shield"]), 1.0, "ml", "text")
    motor_terms = list(L["motor"]) + [L["pe"]]
    for x, t in zip(xs + [xpe], motor_terms):
        _vt(c, x, VY_TB, t, False)
    c.tx(xs[1] + V_PITCH / 2, VY_TB + 7.6, "motor", 1.2, "mc", "text")
    c.tx(xpe + 1.6, VY_TB, "", 1.0, "ml", "text")
    bot_pos, bot_c = _v_row(L["bottom"], xpe + 22.0, bx1 - 6.0)
    for x, t, gi in bot_pos:
        _vt(c, x, VY_TB, t, False)
    relay_terms = {es_tname(t) for r in L["relays"] for t in r if t}
    for (lab, terms), xc in zip(L["bottom"], bot_c):
        is_rel = any(es_tname(t) in relay_terms for t in terms)
        c.tx(xc, VY_TB + (14.4 if is_rel else 7.6), lab, 1.2, "mc", "text")
    for com, no, nc in L["relays"]:
        xc_ = _v_find(bot_pos, com)
        if xc_ is None:
            continue
        _v_relay(c, xc_, _v_find(bot_pos, no, xc_) if no else None, _v_find(bot_pos, nc, xc_) if nc else None, VY_TB + 4.6)
    # logo, series, rating and the on-board switches / ports
    lx = xpe + 14.0
    c.tx(lx, 163.0, L["title"], 7.0, "ml", L["logo"], True)
    model = f.get("vfd_model") or L["series"]
    c.fit(lx, 153.0, model, 2.0, 70.0, "ml", "text")
    c.tx(lx, 149.4, f"{es.fmt(f.get('vfd'))} kW  415V 3PH  ND", 1.5, "ml", "rating")
    fx = lx + max(c.text_w(L["title"], 7.0, True), min(70.0, c.text_w(model, 2.0))) + 12.0
    cols, cur = [], []
    for kind, lines in L["features"]:                                   # consecutive DIP switches stack in one column
        if kind == "dip" and cur and cur[0][0] == "dip" and len(cur) < 3:
            cur.append((kind, lines))
            continue
        if cur:
            cols.append(cur)
        cur = [(kind, lines)]
    if cur:
        cols.append(cur)
    for col in cols:
        if fx > bx1 - 26.0:
            break
        if col[0][0] == "dip":
            w = max(_v_feature(c, k, fx, 169.0 - i * 8.0, ln) for i, (k, ln) in enumerate(col))
        else:
            w = _v_feature(c, col[0][0], fx, 161.0, col[0][1])
        fx += w + 7.0
    # ---- hard-wired PLC signals / Modbus at the drive terminals
    design = panel.get("design") or {}
    sig_at = goto.get("sig_at") or {}
    sigs = {s["desc"].rsplit(" ", 2)[-1] if s["desc"].endswith(("FB", "REF")) else s["desc"].split()[-1]: s
            for s in design.get("io") or [] if s.get("tag") == tag}
    modbus = any(nd.get("tag") == f"-U{n}" for nd in (design.get("comm") or {}).get("rtu") or [])
    role = L["role"]

    def where(s):
        at = sig_at.get((s["tag"], s["desc"])) if s else None
        if not at:
            return None, None
        return f"/{at[0]}.{at[1]}", at[0]

    def pair_down(r, s, label):
        if not r:
            return
        x0_ = _v_find(bot_pos, r[0])
        xb_ = _v_find(bot_pos, r[1], x0_) if x0_ is not None else None
        if x0_ is None or xb_ is None:
            return
        ref, pg = where(s)
        addr = (s or {}).get("addr_v") or ""
        for i, x in enumerate((x0_, xb_)):
            c.ln(x, VY_TB - 0.9, x, VY_BOT - 12.0, "sym")
            _v_down(c, x, VY_BOT - 14.4, f"{label} {addr}".strip() if i == 0 else None, ref if i == 0 else None, pg)

    def pair_up(r, s, label, ref=None, pg=None):
        if not r:
            return
        x0_ = _v_find(top_pos, r[0])
        xb_ = _v_find(top_pos, r[1], x0_) if x0_ is not None else None
        if x0_ is None or xb_ is None:
            return
        if ref is None:
            ref, pg = where(s)
        addr = (s or {}).get("addr_v") or ""
        for i, x in enumerate((x0_, xb_)):
            c.ln(x, VY_TT + 0.9, x, VY_TOP + 6.0, "sym")
            _v_up(c, x, VY_TOP + 6.0, f"{label} {addr}".strip() if i == 0 else None, ref if i == 0 else None, pg)

    def pair(r, s, label, ref=None, pg=None):
        """arrows on whichever row the make has the terminals (Danfoss AO 42/39 sit on top, Yaskawa AM/AC below)"""
        if not r:
            return
        if _v_find(bot_pos, r[0]) is not None:
            pair_down(r, s, label)
        else:
            pair_up(r, s, label, ref, pg)

    ct = goto.get("ctrl_of", {}).get(n)
    if "ON" in sigs or not modbus:
        pair(role.get("run"), None, f"RUN -SR{n} 11/14", f"/{ct}.{goto.get('ctrl_col', {}).get(n, 0)}" if ct else "", ct)
    if "REF" in sigs:
        pair(role.get("ref"), sigs["REF"], "SPEED REF")
    if "RUNNING" in sigs:
        pair(role.get("running"), sigs["RUNNING"], "RUNNING")
    if "HEALTHY" in sigs:
        pair(role.get("healthy"), sigs["HEALTHY"], "HEALTHY")
    if "FB" in sigs:
        pair(role.get("fb"), sigs["FB"], "FREQ FB")
    if modbus and role.get("rs485"):
        r = role["rs485"]
        comm = goto.get("comm")
        for i, t in enumerate([t for t in r if t]):
            x = _v_find(bot_pos, t)
            if x is None:
                continue
            c.ln(x, VY_TB - 0.9, x, VY_BOT - 12.0, "sym")
            _v_down(c, x, VY_BOT - 14.4, "MODBUS RTU" if i == 0 else None, f"/{comm}.0" if comm and i == 0 else None, comm)
    c.link(bx0, VY_BOT, bx1, VY_TOP, goto.get("ao_of", {}).get(n) or goto.get("do_of_feeder", {}).get(n))
    # ---- drive -> -X1 -> cable -> motor (frame earth)
    _wires(c, xs, keys, VY_TB - 0.9, VY_X1 + 0.8)
    c.ln(xpe, VY_TB - 0.9, xpe, VY_X1 + 0.8, "PE")
    _x1(c, xs + [xpe], keys + ["PE"], [f"{n}U", f"{n}V", f"{n}W", f"PE{n}"], y=VY_X1)
    _wires(c, xs + [xpe], keys + ["PE"], VY_X1 - 0.8, VY_W)
    _cable(c, xs + [xpe], f"-W{n:02d}", f.get("cable_dwg") or cable_short(f.get("cable_text") or "-"), y=VY_W, keys=keys + ["PE"])
    xm, r = xs[1], 6.5
    for i, (x, k) in enumerate(zip(xs, keys)):
        ang = math.radians(150 - 60 * i)
        px, py = xm + r * math.cos(ang), VY_MOT + r * math.sin(ang)
        c.pl([(x, VY_W), (x, py + 4.0), (px, py)], color=k)
        c.tx(px + (0.5 if px >= xm else -0.5), py + 1.6, ("U1", "V1", "W1")[i], 1.0, "ml" if px >= xm else "mr", "rating")
    _motor(c, xm, VY_MOT, 3, r)
    px, py = xm + r * math.cos(math.radians(-20)), VY_MOT + r * math.sin(math.radians(-20))
    c.pl([(xpe, VY_W), (xpe, py)], color="PE")
    c.ln(xpe, py, px + 1.6, py, "PE")
    c.ln(px + 1.6, py - 1.4, px + 1.6, py + 1.4, "sym")
    c.tx(xpe + 0.8, py + 2.0, "PE", 1.0, "ml", "PE")
    _motor_data(c, xm - r - 1.5, f, VY_MOT)
    if ev.thermistor_on_drive(f) and role.get("ptc"):                     # PTC -> -X2 -> drive thermistor input
        c.rect(xm - 2.0, VY_MOT - 4.6, xm + 2.0, VY_MOT - 3.0, "sym")
        c.ln(xm - 2.6, VY_MOT - 5.2, xm + 2.6, VY_MOT - 2.4, "sym")
        xt = [xpe + 26.0, xpe + 34.0]
        for i, x in enumerate(xt):
            yy = VY_MOT - 12.0 - i * 3.0
            c.pl([(xm - 3.0 + 6.0 * i, VY_MOT - r + 0.5), (xm - 3.0 + 6.0 * i, yy), (x, yy), (x, VY_W - 0.0)], color="sym")
            c.tx(xm - 3.6 + 6.0 * i, VY_MOT - r - 1.6, f"T{i + 1}", 1.0, "mr", "rating")
        _cable(c, xt, f"-W{n:02d}A", "2x0,5mm²", y=VY_W)
        for i, (x, t) in enumerate(zip(xt, role["ptc"][:2])):
            c.ln(x, VY_W, x, VY_X1 - 0.8, "sym")
            c.circle(x, VY_X1, 0.8, "sym")
            c.tx(x + 1.0, VY_X1 - 0.2, f"{n}T{i + 1}", 1.0, "ml", "rating")
            pos = bot_pos if _v_find(bot_pos, t) is not None else None
            xd = _v_find(bot_pos, t) if pos else None
            if xd is not None:                                            # PTC input on the bottom row: wire straight up
                c.pl([(x, VY_X1 + 0.8), (x, VY_X1 + 6.0 + i * 3.0), (xd, VY_X1 + 6.0 + i * 3.0), (xd, VY_TB - 0.9)], color="sym")
            else:                                                         # on the top row: interruption arrows both sides
                c.ln(x, VY_X1 + 0.8, x, VY_X1 + 6.0, "sym")
                _v_up(c, x, VY_X1 + 6.0, f"-U{n}:{es_tname(t)}" if True else None)
                xu = _v_find(top_pos, t)
                if xu is not None:
                    c.ln(xu, VY_TT + 0.9, xu, VY_TOP + 6.0, "sym")
                    _v_up(c, xu, VY_TOP + 6.0, f"PTC -X2:{n}T{i + 1}")
        c.tx(xt[0] - 2.0, VY_X1, "-X2", 1.8, "mr", "tag", True)
    _func_text(c, xs[1] + 4.0, VY_FUNC, f, 62)
    c.link(xs[0] - 20.0, VY_FUNC - 7.0, xs[-1] + 30.0, VY_MOT + 9.0, ct)


def _rasterise(pdfs):
    code = ("import sys, pymupdf\n"
            "for pdf in sys.argv[1:]:\n"
            "    d = pymupdf.open(pdf); d[0].get_pixmap(dpi=110).save(pdf[:-4] + '.png'); d.close()\n")
    try:
        subprocess.run([sys.executable, "-I", "-c", code] + list(pdfs), check=True, timeout=300, capture_output=True)
    except Exception:
        pass


def draw_panel(panel, out_dir, meta, log=None, live=True, index=1):
    """panel (calc_panel output) -> <out_dir>/<PROJECT>-<PANEL>-ELE.dwg (EPLAN design, colour scheme) + one PDF/PNG per
    page + merged set PDF.  meta["theme_pdf"]: also a PDF set in the WTT theme colours (navy / orange), drawn into a
    temporary copy that is deleted after the export - the DWG itself is always the EPLAN design."""
    say = log or (lambda m: None)
    proj = meta.get("project") or "WTT-XXXX"
    pname = panel["name"]
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in f"{proj}-{pname}").strip("-")
    dwg = os.path.join(out_dir, f"{safe}-ELE.dwg")
    r = _draw_set(panel, dwg, out_dir, "sheets", safe, f"{safe}-ELE.pdf", meta, "colour", say, live, index)
    if meta.get("theme_pdf"):
        say(f"{pname}: WTT theme colour PDF")
        tmp = os.path.join(out_dir, "sheets-wtt-theme", f"{safe}-THEME-TMP.dwg")
        t = _draw_set(panel, tmp, out_dir, "sheets-wtt-theme", safe, f"{safe}-ELE-WTT-THEME.pdf", meta, "theme", say, False,
                      index, keep_dwg=False)
        r["theme_pdf"] = t["pdf"]
        r["theme_sheets"] = t["sheets"]
        r["theme_links"] = t["links"]
    return r


def _draw_set(panel, dwg, out_dir, sheet_sub, safe, set_name, meta, scheme, say, live, index, keep_dwg=True):
    """draw the page set of one panel into `dwg` in `scheme`, export one PDF per page to out_dir\\sheet_sub and the
    merged set to out_dir\\set_name; keep_dwg False closes and deletes the drawing afterwards"""
    proj = meta.get("project") or "WTT-XXXX"
    pname = panel["name"]
    sheet_dir = os.path.join(out_dir, sheet_sub)
    feeders = panel["feeders"]
    import elec_plc as ep
    import elec_plc_draw as epd
    PAGE_DESC.update(epd.PAGE_DESC)
    jb = ep.is_jb(panel)
    mot = motor_pages(feeders) or [[]]
    # WTT 2026 order (WTT-0871 Guetermann EPLAN sets; electrical team 2026-11-03: no contents page, no single line
    # diagram): title, panel outer GA / inner GA, MAIN INCOMING, DISTRIBUTION BLOCK (several power pages), EARTHING,
    # POWER CIRCUIT - MOTORS, then the control transformer / SMPS / 230 V control circuits / PLC pages
    # (elec_plc_draw.page_plan).  A junction box: title, inner GA, PLC arrangement, incoming supply, PLC connection,
    # I/O cards, pneumatic valves, flow meters, transmitter box (elec_plc_draw.jb_page_plan).
    if jb:
        plan = [dict(kind="cover")] + epd.ga_plan(panel) + epd.jb_page_plan(panel)
    else:
        plan = [dict(kind="cover")] + epd.ga_plan(panel) + [dict(kind="inc")] + \
               ([dict(kind="dist")] if len(mot) > 1 else []) + [dict(kind="earth")] + \
               [dict(kind="motors", part=p, i=i, **_vfd_page(p)) for i, p in enumerate(mot)] + epd.page_plan(panel)
    if meta.get("toc"):                                                          # contents page only on request
        plan.insert(1 + len(epd.ga_plan(panel)), dict(kind="toc"))
    total = len(plan)
    for k, p in enumerate(plan):
        p["no"] = k + 1
        if p["kind"] in ("sld", "motors"):
            p["note"] = ", ".join(f.get("tag") or f"M{f['no']}" for f in p["part"])
    inc_page = next((p["no"] for p in plan if p["kind"] == "inc"), None)
    mot_pages = [p["no"] for p in plan if p["kind"] == "motors"]
    first_motor = mot_pages[0] if mot_pages else None
    toc_page = next((p["no"] for p in plan if p["kind"] == "toc"), None)
    plan[0]["note"] = pname
    if toc_page:
        plan[toc_page - 1]["note"] = f"{total} pages"
    inc = panel["incomer"]
    if inc_page:
        plan[inc_page - 1]["note"] = f"-0Q1 {inc['text']}, CT {inc.get('ct', '')}, {inc.get('meter', '')}"
    for p in plan:
        if p["kind"] == "dist":
            p["note"] = f"UD-{inc['rating']}A, {len(mot)} power circuit pages"
        elif p["kind"] == "earth":
            p["note"] = "-XPE POWER EARTH, CONTROL EARTH"
    dno = meta.get("drawing_no") or f"{proj}-ELE-{index}"
    m = dict(meta, project=proj, panel=pname, drawing_no=dno, customer=(meta.get("customer") or "-"),
             date=meta.get("date") or datetime.date.today().strftime("%d-%m-%Y"))
    c = Canvas(dwg, scheme, say, live)
    pg = lambda kind: next((p["no"] for p in plan if p["kind"] == kind), None)
    ctrl_of, ctrl_col = {}, {}
    for p in plan:
        if p["kind"] == "ctrl":
            import elec_plc_draw as epd                         # equal control slots -> page grid column
            col = 2 if p.get("first") else 0
            for f in p["part"]:
                ctrl_of[f["no"]] = p["no"]
                ctrl_col[f["no"]] = epd.ctrl_grid_col(col)
                col += epd.ctrl_slots(f)
    tag_no = {(f.get("tag") or f"M{f['no']}"): f["no"] for f in feeders}
    pw_col = {}
    for p in plan:
        if p["kind"] == "motors":
            slot = 0
            for f in p["part"]:
                pw_col[f["no"]] = slot
                slot += slot_width(f)
    therm_of = {}
    for p in plan:
        if p["kind"] == "therm":
            for i, f in enumerate(p["part"]):
                therm_of[f["no"]] = (p["no"], min(9, 1 + int(i * 9 / 6)))
    valves = [s for s in (panel.get("design") or {}).get("io") or [] if s["io"] == "DO" and s.get("src") == "valve"]
    di_of, do_f, ao_of, do_valve, valve_of = {}, {}, {}, {}, {}
    for p in plan:
        if p["kind"] in ("di", "do", "ao"):
            for s in p.get("sigs") or []:
                if s.get("card") == p["card"]["no"] and s.get("ch") in p["chans"]:
                    col = int(p["chans"].index(s["ch"]) * 10 / max(1, len(p["chans"])))
                    if p["kind"] == "do" and s.get("src") == "valve" and s in valves:
                        do_valve[valves.index(s) + 1] = (p["no"], col)
                    if s.get("tag") not in tag_no:
                        continue
                    if p["kind"] == "di" and "HEALTHY" in str(s.get("desc", "")):
                        di_of[tag_no[s["tag"]]] = (p["no"], col)
                    elif p["kind"] == "do":
                        do_f.setdefault(tag_no[s["tag"]], (p["no"], col))
                    elif p["kind"] == "ao":
                        ao_of[tag_no[s["tag"]]] = p["no"]
        elif p["kind"] == "valves":
            for i, s in enumerate(p["part"]):
                valve_of[p.get("first", 0) + i + 1] = (p["no"], i)
    sig_at = {}                                                     # (tag, desc) -> (page, column, address)
    for p in plan:
        if p["kind"] in ("di", "do", "ai", "ao"):
            for s_ in p.get("sigs") or []:
                if s_.get("card") == p["card"]["no"] and s_.get("ch") in p["chans"]:
                    col_ = int(p["chans"].index(s_["ch"]) * 10 / max(1, len(p["chans"])))
                    sig_at[(s_.get("tag"), s_.get("desc"))] = (p["no"], col_, s_.get("addr_v"))
    c.goto = dict(sig_at=sig_at, toc=toc_page, inc=inc_page, sld=pg("sld"), dist=pg("dist"), earth=pg("earth"), trafo=pg("trafo"),
                  plc_sup=pg("plc_sup"), comm=pg("comm"), first_motor=first_motor, mot_pages=mot_pages,
                  motor_of={f["no"]: p["no"] for p in plan if p["kind"] == "motors" for f in p["part"]},
                  sld_of={f["no"]: p["no"] for p in plan if p["kind"] == "sld" for f in p["part"]},
                  ctrl_of=ctrl_of, ctrl_col=ctrl_col, ctrl_pages=[p["no"] for p in plan if p["kind"] == "ctrl"],
                  do_of={p["card"]["no"]: p["no"] for p in plan if p["kind"] == "do"},
                  di_of=di_of, do_of_feeder={k: v[0] for k, v in do_f.items()}, do_col={k: v[1] for k, v in do_f.items()}, ao_of=ao_of,
                  pw_col=pw_col, di_pages=[p["no"] for p in plan if p["kind"] == "di"],
                  io_pages=[p["no"] for p in plan if p["kind"] in ("di", "do", "ai", "ao")],
                  therm_pages=[p["no"] for p in plan if p["kind"] == "therm"], therm_of=therm_of,
                  jb_inc=pg("jb_inc"), jb_plc=pg("jb_plc"), flowm=pg("flowm"), xmit=pg("xmit"),
                  valve_pages=[p["no"] for p in plan if p["kind"] == "valves"], flowm_pages=[p["no"] for p in plan if p["kind"] == "flowm"],
                  do_of_valve=do_valve, valve_of=valve_of, main_panel=meta.get("main_panel") or "MAIN PANEL")
    rot = 0
    vfd_make = panel.get("vfd_make") or ""
    for k, p in enumerate(plan):
        if keep_dwg:
            say(f"{pname}: page {p['no']}/{total} {PAGE_DESC[p['kind']].lower()}")
        c.page(k)
        p["layer"] = c.layer
        frame(c, m, p["no"], total, p["kind"], p.get("desc"))
        if p["kind"] == "cover":
            draw_cover(c, m, panel, total)
        elif p["kind"] == "toc":
            draw_toc(c, plan, m)
        elif p["kind"] == "inc":
            draw_incoming(c, panel["incomer"], panel, c.goto)
        elif p["kind"] == "dist":
            draw_dist(c, panel["incomer"], mot_pages, c.goto)
        elif p["kind"] == "earth":
            draw_earth(c, panel, mot_pages, c.goto)
        elif p["kind"] != "motors":
            epd.draw(c, p, panel, m, c.goto)
        else:
            i = p["i"]
            if i == 0:
                src, src_col = (c.goto["dist"], 8) if c.goto.get("dist") else (inc_page, 8)
            else:
                src, src_col = mot_pages[i - 1], 9
            nxt = mot_pages[i + 1] if i + 1 < len(mot_pages) else None
            if p.get("vfd"):
                draw_vfd(c, p["part"][0], panel, c.goto, src, src_col, nxt)
            else:
                rot = draw_motors(c, p["part"], c.goto, src, src_col, nxt, vfd_make, rot)
        c.refresh()
    c.doc.Save()
    pdfs = []
    out = []
    for p in plan:
        pdf = os.path.join(sheet_dir, f"{safe}-{p['no']:02d}.pdf")
        os.makedirs(sheet_dir, exist_ok=True)
        s = dict(kind={"sld": "SLD", "motors": "POWER", "inc": "INCOMING", "dist": "DISTRIBUTION", "earth": "EARTHING", "cover": "COVER",
                       "toc": "CONTENTS", **epd.SHEET_KIND}[p["kind"]],
                 sheet=p["no"], layer=p["layer"], title=PAGE_DESC[p["kind"]])
        if c.export(p["layer"], pdf):
            s["pdf"] = pdf
            pdfs.append(pdf)
        else:
            say(f"PDF export failed for page {p['no']}")
        out.append(s)
    c.thaw_all()
    if keep_dwg:
        c.doc.Save()
    else:                                              # theme copy: PDFs only, the drawing is thrown away
        c.doc.Close(False)
        for ext in (".dwg", ".dwl", ".dwl2", ".bak"):
            try:
                os.remove(os.path.splitext(dwg)[0] + ext)
            except OSError:
                pass
    _rasterise(pdfs)
    for s in out:
        if s.get("pdf") and os.path.exists(s["pdf"][:-4] + ".png"):
            s["png"] = s["pdf"][:-4] + ".png"
    from pid_systems import merge_pdfs
    set_pdf = merge_pdfs(pdfs, os.path.join(out_dir, set_name)) if pdfs else None
    links = [lk if s.get("pdf") else [] for lk, s in zip(c.links, out)]
    if set_pdf and len(pdfs) == len(plan):
        n = add_links(set_pdf, [dict(page=i, links=lk) for i, lk in enumerate(links)])
        say(f"{pname}: {n} PDF links (cross-references, feeder <-> control circuit, PLC pages)")
    if keep_dwg:
        say(f"{pname}: {total} pages -> {os.path.basename(dwg)}")
    ferrules = []
    if keep_dwg:
        try:
            import elec_ferrule
            ferrules = elec_ferrule.ferrule_rows(panel, c.goto)
        except Exception as ex:
            say(f"ferrule list: {str(ex)[:80]}")
    return dict(panel=pname, dwg=dwg if keep_dwg else None, pdf=set_pdf, sheets=out, drawing_no=dno, links=links, ferrules=ferrules,
                goto=c.goto)


LINK_CODE = r"""
import json, sys, pymupdf
pdf, spec = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8"))
X0, X1, Y0, Y1 = spec["frame"]
doc = pymupdf.open(pdf)
n = 0
for item in spec["pages"]:
    pg = doc[item["page"]]
    rects = [d["rect"] for d in pg.get_drawings() if d.get("rect") is not None]
    fr = max(rects, key=lambda r: r.width * r.height) if rects else None
    if fr is None or fr.width < pg.rect.width * 0.6:          # no frame found: assume the page is the frame
        fr = pg.rect
    sx, sy = fr.width / (X1 - X0), fr.height / (Y1 - Y0)
    for x0, y0, x1, y1, tgt in item["links"]:
        if not (0 <= tgt < doc.page_count) or tgt == item["page"]:
            continue
        r = pymupdf.Rect(fr.x0 + (x0 - X0) * sx, fr.y0 + (Y1 - y1) * sy, fr.x0 + (x1 - X0) * sx, fr.y0 + (Y1 - y0) * sy)
        pg.insert_link({"kind": pymupdf.LINK_GOTO, "from": r, "page": tgt, "to": pymupdf.Point(0, 0)})
        n += 1
doc.saveIncr()
print(n)
"""


DARK_CODE = r"""
import colorsys, json, re, sys, pymupdf
src, dst, spec = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
BG = [v / 255 for v in spec["bg"]]
MAP = [([v / 255 for v in a], [v / 255 for v in b]) for a, b in spec["map"]]
def flip(m):
    c = [float(m.group(i)) for i in (1, 2, 3)]
    for a, b in MAP:                                   # exact WTT theme colours
        if max(abs(x - y) for x, y in zip(a, c)) < 0.003:   # BricsCAD writes c / 255 with 6 decimals
            return b"%.4f %.4f %.4f " % tuple(b) + m.group(4)
    h, l, s = colorsys.rgb_to_hls(*c)                  # anything else (logo ...): greys invert, colours stay
    if s < 0.25:
        c = colorsys.hls_to_rgb(h, 1.0 - l, s)
    return b"%.4f %.4f %.4f " % tuple(c) + m.group(4)
pat = re.compile(rb"([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+(RG|rg)\b")
doc = pymupdf.open(src)
for pg in doc:
    for x in pg.get_contents():
        doc.update_stream(x, pat.sub(flip, doc.xref_stream(x)))
    pg.draw_rect(pg.rect, color=None, fill=BG, overlay=False)
doc.save(dst, garbage=1, deflate=True)
"""
# WTT theme (bright) colour -> WTT theme dark colour; page background deep WTT navy
WTT_DARK = dict(bg=(9, 24, 58), map=[
    (NAVY, (236, 241, 250)), (WHITE, (9, 24, 58)), (ORANGE, ORANGE), (GREEN, (96, 196, 102)),
    ((244, 246, 250), (20, 42, 92)), ((70, 80, 100), (176, 189, 214)), ((110, 120, 140), (160, 172, 198)),
    ((200, 205, 215), (40, 62, 112)), ((0, 0, 0), (236, 241, 250)),
    (HERO, (22, 52, 118)), (HERO2, (34, 72, 152)), (HERO_TEXT, HERO_TEXT), (HERO_SUB, HERO_SUB), (TILE, TILE),
    (CARD_LINE, (44, 68, 120))])


def dark_pdf(src, dst):
    """WTT theme DARK copy of a WTT theme (bright) PDF, vector: navy page, navy lines / text -> near white, white fills
    -> navy, orange stays, green lightened; links kept"""
    subprocess.run([sys.executable, "-I", "-c", DARK_CODE, src, dst, json.dumps(WTT_DARK)], check=True, timeout=300,
                   capture_output=True)
    return dst


def add_links(pdf, pages, offset=0):
    """EPLAN-style hyperlinks into a set PDF.  pages = [{page: index in this PDF, links: [(x0, y0, x1, y1, target page
    no of the panel set)]}]; targets are shifted by `offset` (the panel's first page index in a merged set).  The page
    frame (largest rectangle drawn) maps page units to PDF points.  Child process: MuPDF holds the GIL."""
    import tempfile
    spec = dict(frame=[X0, X1, Y0, Y1],
                pages=[dict(page=p["page"], links=[[*lk[:4], lk[4] - 1 + offset] for lk in p["links"]]) for p in pages])
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(spec, f)
    try:
        r = subprocess.run([sys.executable, "-I", "-c", LINK_CODE, pdf, path], check=True, timeout=180, capture_output=True, text=True)
        return int((r.stdout or "0").strip() or 0)
    except Exception:
        return 0
    finally:
        os.remove(path)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("panels_json", help="elec_starter.py --json output (calculated panels)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--project")
    ap.add_argument("--customer")
    ap.add_argument("--theme-pdf", action="store_true", help="also a PDF set in the WTT theme colours")
    ap.add_argument("--panel", type=int, help="only this panel (1-based)")
    a = ap.parse_args()
    with open(a.panels_json, encoding="utf-8") as f:
        panels = json.load(f)
    for i, p in enumerate(panels):
        if a.panel and a.panel != i + 1:
            continue
        r = draw_panel(p, a.out, dict(project=a.project, customer=a.customer, theme_pdf=a.theme_pdf), log=print, live=True,
                       index=i + 1)
        print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
