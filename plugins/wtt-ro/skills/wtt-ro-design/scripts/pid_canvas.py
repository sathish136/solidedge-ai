"""Shared BricsCAD drawing canvas for WTT P&ID sheets (template, primitives, balloons, valves,
title block, legend, schedules, PDF export).  Used by pid_systems.py; pid_sheet.py (RO) keeps its own
copy of the same primitives.

Sheet units: the WTT TEMPLATE frame at 0,0 (454.3 x 323.5); process area x 8..334, y 72..318,
right panel x 338..452 / y 78..318, title block below it.
"""
import datetime
import math
import os
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "templates", "wtt_pid_template.dwg")

# tag prefix -> (balloon block in the template library or None = drawn balloon, schedule description)
TAGS = {
    "BV": ("BV", "BALL VALVE"), "NRV": ("NRV-01", "NON RETURN VALVE"), "SBV": ("SV", "SOLENOID BALL VALVE"),
    "GV": ("GV", "GATE VALVE"), "KGV": (None, "KNIFE GATE VALVE"), "GLV": ("GLV", "GLOBE VALVE"),
    "BFV": ("BFV", "BUTTERFLY VALVE"), "PBFV": (None, "PNEUMATIC BUTTERFLY VALVE"),
    "BPV": ("BPV", "BACK PRESSURE VALVE"), "YS": ("YS", "Y - STRAINER"),
    "PT": ("PT", "PRESSURE TRANSMITTER"), "PI": ("PI", "PRESSURE INDICATOR"), "RM": (None, "ROTAMETER"),
    "EMFM": ("EMFM556", "ELECTRO MAGNETIC FLOWMETER"), "pH": ("PH", "pH SENSOR"), "DO": ("DO", "DO SENSOR"),
    "CS": (None, "CONDUCTIVITY SENSOR"), "LS": ("LS", "LEVEL SWITCH"), "LF": (None, "LEVEL FLOAT"),
    "LT": ("LT", "LEVEL TRANSMITTER"), "IDU": (None, "INLINE DOSING UNIT"), "SM": (None, "STATIC MIXER"),
    "LH": (None, "LIFTING HOIST"),
}
LAYERS = {  # name: (color, lineweight 1/100 mm)
    "PID-FEED": (3, 30), "PID-REJECT": (1, 30), "PID-PERMEATE": (5, 30), "PID-CIP": (6, 25),
    "PID-AIR": (4, 25), "PID-SLUDGE": (32, 25), "PID-DOSING": (8, 18), "PID-VALVE": (1, 13),
    "PID-INSTR": (6, 13), "PID-TEXT": (7, 9), "PID-LABEL": (1, 9), "PID-EQUIP": (7, 13),
    "PID-TANK": (8, 25), "PID-TABLE": (7, 9),
}
ALIGN = dict(ml=9, mc=10, mr=11, bl=12, bc=13, br=14, tl=6, tc=7, tr=8)


def fmt(v):
    try:
        v = round(float(v), 2)
    except (TypeError, ValueError):
        return str(v)
    return f"{v:g}" if abs(v - round(v)) > 1e-6 else f"{int(round(v))}"


def _variant(vals):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(v) for v in vals])


def _objs(objs):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, list(objs))


class Reg:
    """Tag counters per prefix in an area series (101, 102 ... / 901 ...)."""

    def __init__(self, base=101):
        self.base = base
        self.n = {}
        self.items = []
        self.bom = {}            # prefix -> quantity in the proposal BOM (schedule shows the larger)

    def __call__(self, prefix, note=""):
        k = self.n.get(prefix, self.base)
        self.n[prefix] = k + 1
        self.items.append((prefix, k, note))
        return str(k)

    def schedule(self):
        out = []
        for p, (_, desc) in TAGS.items():
            drawn = sum(1 for (q, _, _) in self.items if q == p)
            n = max(drawn, int(round(self.bom.get(p, 0))))
            if n:
                rng = f"{p}-{self.base}" + (f" to {self.base + n - 1}" if n > 1 else "")
                out.append(dict(tag=rng, description=desc, qty=n))
        return out


class Canvas:
    def __init__(self, dwg, base=101, log=None, live=True, step_delay=0.02):
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        self.say = log or (lambda m: None)
        self.live = live
        self.step_delay = step_delay
        self.T = Reg(base)
        self.dwg = dwg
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
        for nm, (c, lw) in LAYERS.items():
            try:
                L = self.doc.Layers.Add(nm)
                L.Color = c
                L.Lineweight = lw
            except Exception:
                pass
        for lt in ("HIDDEN", "DASHED"):
            try:
                self.doc.Linetypes.Load(lt, "default.lin")
            except Exception:
                pass
        for i in range(self.ms.Count):          # the logo MText box is 216 wide; keep extents on the frame
            e = self.ms.Item(i)
            try:
                if e.ObjectName == "AcDbMText" and "WTT INTERNATIONAL" in e.TextString:
                    e.Width = 70.0
            except Exception:
                pass
        if live:
            self.front()

    # ------------------------------------------------------------ housekeeping
    def front(self):
        try:
            self.doc.Activate()
            self.app.WindowState = 3
            self.app.ZoomExtents()
        except Exception:
            pass

    def refresh(self):
        if self.live:
            try:
                self.app.Update()
            except Exception:
                pass
            if self.step_delay:
                time.sleep(self.step_delay)

    @staticmethod
    def P(x, y):
        return _variant([x, y, 0.0])

    # ------------------------------------------------------------ primitives
    def pl(self, pts, layer, closed=False, color=None, ltype=None, width=None, ltscale=0.25):
        flat = []
        for x, y in pts:
            flat += [x, y]
        p = self.ms.AddLightWeightPolyline(_variant(flat))
        p.Closed = closed
        p.Layer = layer
        if color is not None:
            p.Color = color
        if ltype:
            try:
                p.Linetype = ltype
                p.LinetypeScale = ltscale
            except Exception:
                pass
        if width:
            p.ConstantWidth = width
        return p

    def ln(self, x0, y0, x1, y1, layer="PID-TEXT", color=None):
        e = self.ms.AddLine(self.P(x0, y0), self.P(x1, y1))
        e.Layer = layer
        if color is not None:
            e.Color = color
        return e

    def rect(self, x0, y0, x1, y1, layer="PID-EQUIP", color=None, ltype=None):
        return self.pl([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, True, color, ltype)

    def tx(self, x, y, s, h=1.53, al="ml", layer="PID-TEXT", color=None, rot=0.0, style="JK"):
        t = self.ms.AddText(str(s), self.P(x, y), h)
        try:
            t.StyleName = style
        except Exception:
            pass
        if al != "bl":
            t.Alignment = ALIGN[al]
            t.TextAlignmentPoint = self.P(x, y)
        if rot:
            t.Rotation = math.radians(rot)
        t.Layer = layer
        if color is not None:
            t.Color = color
        return t

    def mt(self, x, y, w, s, h=1.53, attach=1, layer="PID-TEXT", color=None):
        m = self.ms.AddMText(self.P(x, y), w, s)
        m.Height = h
        m.AttachmentPoint = attach
        m.InsertionPoint = self.P(x, y)
        m.Layer = layer
        if color is not None:
            m.Color = color
        try:
            m.StyleName = "JK"
        except Exception:
            pass
        return m

    def boxed(self, x, y, rows, h=1.3, al="mc", layer="PID-LABEL", color=1, pad=0.6, rot=0.0):
        for k, s in enumerate(rows):
            yy = y - k * (h + 2.2 * pad + 0.6)
            t = self.tx(x, yy, s, h, al, layer, color, rot)
            try:
                a, b = t.GetBoundingBox()
                self.rect(a[0] - pad, a[1] - pad, b[0] + pad, b[1] + pad, layer, color)
            except Exception:
                pass

    def connector(self, x, y, text, side="r", h=1.6, color=7):
        """off-page connector box (arrow-ended) like 'TO DT TANK' on the WTT sheets; (x, y) = line end"""
        t = self.tx(0, 0, text, h, "ml", "PID-TEXT", color)
        a, b = t.GetBoundingBox()
        w = b[0] - a[0]
        t.Delete()
        pad = 1.2
        H = h + 2 * pad
        if side == "r":               # line comes from the left, box to the right of (x, y)
            pts = [(x, y), (x + 2.5, y + H / 2), (x + 2.5 + w + 2 * pad, y + H / 2), (x + 2.5 + w + 2 * pad, y - H / 2), (x + 2.5, y - H / 2)]
            self.pl(pts, "PID-EQUIP", True)
            self.tx(x + 2.5 + pad, y, text, h, "ml", "PID-TEXT", color)
        else:                         # box to the left of (x, y), pointing at it
            pts = [(x, y), (x - 2.5, y + H / 2), (x - 2.5 - w - 2 * pad, y + H / 2), (x - 2.5 - w - 2 * pad, y - H / 2), (x - 2.5, y - H / 2)]
            self.pl(pts, "PID-EQUIP", True)
            self.tx(x - 2.5 - pad, y, text, h, "mr", "PID-TEXT", color)

    def solid_tri(self, pts, layer, color=None):
        p = list(pts) + [pts[-1]]
        s = self.ms.AddSolid(self.P(*p[0]), self.P(*p[1]), self.P(*p[2]), self.P(*p[3]))
        s.Layer = layer
        if color is not None:
            s.Color = color
        return s

    def arrow(self, x, y, dirn, layer, color=None, s=1.6):
        dx, dy = {"r": (1, 0), "l": (-1, 0), "u": (0, 1), "d": (0, -1)}[dirn]
        px, py = -dy, dx
        tip = (x + dx * s / 2, y + dy * s / 2)
        b1 = (x - dx * s / 2 + px * s * 0.38, y - dy * s / 2 + py * s * 0.38)
        b2 = (x - dx * s / 2 - px * s * 0.38, y - dy * s / 2 - py * s * 0.38)
        self.solid_tri([tip, b1, b2], layer, color)

    def dot(self, x, y, layer, r=0.55):
        c = self.ms.AddCircle(self.P(x, y), r)
        c.Layer = layer
        try:
            h = self.ms.AddHatch(1, "SOLID", True)
            h.AppendOuterLoop(_objs([c]))
            h.Layer = layer
            h.Evaluate()
        except Exception:
            pass

    def hatch(self, outer, inners=(), pattern="AR-CONC", scale=0.015, layer="PID-TANK", color=None):
        try:
            h = self.ms.AddHatch(1, pattern, True)
            h.AppendOuterLoop(_objs([outer]))
            for il in inners:
                h.AppendInnerLoop(_objs([il]))
            if pattern != "SOLID":
                h.PatternScale = scale
            h.Layer = layer
            if color is not None:
                h.Color = color
            h.Evaluate()
            return h
        except Exception:
            return None

    def blk(self, nm, x, y, size, rot=0.0, attr=None, fit="max", layer="0", mirror=False):
        try:
            r = self.ms.InsertBlock(self.P(0, 0), nm, 1.0, 1.0, 1.0, math.radians(rot))
        except Exception as ex:
            self.say(f"block {nm} missing: {str(ex)[:60]}")
            return None
        a, b = r.GetBoundingBox()
        w, h = b[0] - a[0], b[1] - a[1]
        ref = {"max": max(w, h), "w": w, "h": h}[fit] or 1.0
        k = size / ref
        r.XScaleFactor = -k if mirror else k
        r.YScaleFactor = k
        r.ZScaleFactor = k
        a, b = r.GetBoundingBox()
        r.Move(self.P((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), self.P(x, y))
        r.Layer = layer
        if attr is not None and r.HasAttributes:
            for at in r.GetAttributes():
                at.TextString = str(attr)
        a, b = r.GetBoundingBox()
        return r, (a[0], a[1], b[0], b[1])

    def balloon(self, prefix, num, x, y, size=5.0):
        nm = TAGS.get(prefix, (None, ""))[0]
        if nm and self.blk(nm, x, y, size, attr=num, layer="PID-INSTR"):
            return
        c = self.ms.AddCircle(self.P(x, y), size / 2)
        c.Layer = "PID-INSTR"
        self.ln(x - size / 2, y, x + size / 2, y, "PID-INSTR")
        hh = size * (0.22 if len(prefix) <= 3 else 0.17)
        self.tx(x, y + size * 0.22, prefix, hh, "mc", "PID-INSTR", 7)
        self.tx(x, y - size * 0.22, num, size * 0.22, "mc", "PID-INSTR", 7)

    def tag(self, prefix, x, y, up=True, dist=6.0, size=5.0, note="", side=None):
        num = self.T(prefix, note)
        if side in ("l", "r"):
            bx = x - dist if side == "l" else x + dist
            self.ln(x + (-1.4 if side == "l" else 1.4), y, bx + (size / 2 if side == "l" else -size / 2), y, "PID-INSTR")
            self.balloon(prefix, num, bx, y, size)
            return num
        by = y + dist if up else y - dist
        self.ln(x, y + (1.4 if up else -1.4), x, by - (size / 2 if up else -size / 2), "PID-INSTR")
        self.balloon(prefix, num, x, by, size)
        return num

    def valve(self, x, y, kind="ball", vertical=False, prefix="BV", tag_side=None, dn=None, size=1.0, note=""):
        """WTT red bow-tie valve centred on the line. tag_side: 'u','d' (horizontal) / 'l','r' (vertical)"""
        w, hh = 2.1 * size, 1.25 * size
        rot = (lambda p: (x - p[1], y + p[0])) if vertical else (lambda p: (x + p[0], y + p[1]))
        pts1 = [(-w, hh), (-w, -hh), (0, 0)]
        pts2 = [(w, hh), (w, -hh), (0, 0)]
        if kind == "nrv":
            self.solid_tri([rot(p) for p in pts1], "PID-VALVE")
            self.pl([rot(p) for p in pts2], "PID-VALVE", True)
            self.pl([rot((w * 1.15, hh * 1.1)), rot((w * 1.15, -hh * 1.1))], "PID-VALVE")
        else:
            self.pl([rot(p) for p in pts1], "PID-VALVE", True)
            self.pl([rot(p) for p in pts2], "PID-VALVE", True)
        if kind == "ball":
            c = self.ms.AddCircle(self.P(x, y), 0.55 * size)
            c.Layer = "PID-VALVE"
        elif kind == "globe":
            self.dot(x, y, "PID-VALVE", 0.7 * size)
        elif kind in ("butterfly", "pbfv"):
            self.pl([rot((0, hh * 1.2)), rot((0, -hh * 1.2))], "PID-VALVE")
            if kind == "pbfv":
                self.pl([rot((0, hh * 1.2)), rot((0, hh + 2.0))], "PID-VALVE")
                x0, y0 = rot((0, hh + 2.6))
                c = self.ms.AddCircle(self.P(x0, y0), 0.9)
                c.Layer = "PID-VALVE"
        elif kind in ("gate", "kgv"):
            self.pl([rot((0, 0)), rot((0, hh + 1.6))], "PID-VALVE")
            self.pl([rot((-0.9, hh + 1.6)), rot((0.9, hh + 1.6))], "PID-VALVE")
        elif kind == "solenoid":
            self.pl([rot((0, 0)), rot((0, hh + 1.2))], "PID-VALVE")
            x0, y0 = rot((0, hh + 2.3))
            self.rect(x0 - 1.1, y0 - 1.1, x0 + 1.1, y0 + 1.1, "PID-VALVE", 4)
            self.tx(x0, y0, "S", 1.2, "mc", "PID-VALVE", 4)
        if dn:
            if vertical:
                self.tx(x + 2.2, y, dn, 1.1, "ml", "PID-TEXT", 7, rot=90)
            else:
                self.tx(x, y - hh - 1.3, dn, 1.1, "tc", "PID-TEXT", 7)
        if prefix and tag_side:
            if vertical and tag_side in ("l", "r"):
                return self.tag(prefix, x, y, side=tag_side, dist=6.2, note=note)
            return self.tag(prefix, x, y, up=(tag_side != "d"), dist=6.0, note=note)
        if prefix:
            return self.T(prefix, note)
        return None

    def gauge(self, x, y, prefix="PI", rng="", up=True, left=False):
        n = self.T(prefix)
        if left:
            self.ln(x, y, x - 7.0, y, "PID-INSTR")
            self.valve(x - 3.4, y, "ball", prefix=None, size=0.6)
            self.balloon(prefix, n, x - 9.6, y, 5.0)
            if rng:
                self.tx(x - 12.6, y, rng, 1.1, "mr")
            return n
        s = 1 if up else -1
        self.ln(x, y, x, y + s * 7.0, "PID-INSTR")
        self.valve(x, y + s * 3.4, "ball", vertical=True, prefix=None, size=0.6)
        self.balloon(prefix, n, x, y + s * 9.6, 5.0)
        if rng:
            self.tx(x, y + s * 12.8, rng, 1.1, "bc" if up else "tc")
        return n

    def lab(self, x, y, code, q=None, al="mc", rot=0.0):
        rows = [code] + ([f"(Q) : {fmt(q)} M3 / hr"] if q else [])
        self.boxed(x, y, rows, 1.2, al, rot=rot)

    # ------------------------------------------------------------ sheet furniture
    def title(self, customer, subject, description, project, dwgno, sheet="01 of 01", drawn="-", rev="00"):
        today = datetime.date.today().strftime("%d-%m-%Y")
        repl = {"1:1": "NTS", "WTT-DMR250-300": dwgno, "WTT-DMR 250": project or "-", "SD": "-", "HA": "-", "DV": "-",
                "01 of 01": sheet}
        for i in range(self.ms.Count):
            e = self.ms.Item(i)
            try:
                if e.ObjectName == "AcDbText" and e.TextString in repl:
                    e.TextString = repl[e.TextString]
            except Exception:
                pass
        self.tx(345.0, 34.6, today, 1.66, "mc", "PID-TEXT", 0)
        self.tx(341.5, 25.6, drawn, 1.66, "mc", "PID-TEXT", 0)
        self.tx(440.3, 27.3, rev, 1.66, "mc", "PID-TEXT", 0)
        self.tx(361.0, 67.2, customer or "-", 1.73, "ml", "PID-TEXT", 0)
        self.tx(361.0, 58.4, subject, 1.73, "ml", "PID-TEXT", 0)
        self.tx(361.0, 49.2, description, 1.73, "ml", "PID-TEXT", 0)

    LEGEND = {
        "ball": ("v", "ball", "BALL VALVE"), "nrv": ("v", "nrv", "NON RETURN VALVE"), "butterfly": ("v", "butterfly", "BUTTERFLY VALVE"),
        "pbfv": ("v", "pbfv", "PNEUMATIC BUTTERFLY VALVE"), "gate": ("v", "gate", "GATE / KNIFE GATE VALVE"),
        "globe": ("v", "globe", "GLOBE VALVE"), "solenoid": ("v", "solenoid", "SOLENOID VALVE"),
        "ys": ("b", "Clipboard24842", "Y - STRAINER"), "sub": ("b", "Clipboard8625", "SUBMERSIBLE PUMP"),
        "smp": ("b", "lOWARA 40-160-40- side view", "SURFACE MOUNT PUMP"), "blower": ("b", "Clipboard19958", "AIR BLOWER"),
        "dp": ("b", "Clipboard18292", "DOSING PUMP"), "dtank": ("b", "Clipboard351", "DOSING TANK"),
        "emfm": ("b", "EMFM DN100 PN10 Elevation View", "ELECTROMAGNETIC FLOW METER"), "sm": ("b", "Clipboard18720", "STATIC MIXER"),
        "agit": ("b", "Clipboard19131", "AGITATOR"), "ct": ("b", "cooling tower", "COOLING TOWER"), "screen": ("b", "SCREENER", "ROTARY BRUSH SCREENER"),
        "degas": ("b", "degassor tower", "DEGASSER TOWER"), "press": ("b", "SCREW PRESS", "SCREW PRESS"),
        "pt": ("i", "PT", "PRESSURE TRANSMITTER"), "pi": ("i", "PI", "PRESSURE INDICATOR"), "lt": ("i", "LT", "LEVEL TRANSMITTER"),
        "lf": ("i", "LF", "LEVEL FLOAT"), "ph": ("i", "pH", "pH SENSOR"), "do": ("i", "DO", "DO SENSOR"),
        "diff": ("d", "", "FINE BUBBLE DIFFUSER"),
    }

    def right_panel(self, legend_keys, equipment, schedule, x0=338.0, x1=452.0, ytop=318.0, ybot=78.0):
        """legend (2 columns) + equipment list + valve & instrument schedule, shrunk to fit the panel"""
        self.rect(x0, ybot, x1, ytop, "PID-TABLE")
        self.tx((x0 + x1) / 2, ytop - 2.6, "EQUIPMENT SYMBOLS", 1.6, "mc", color=5)
        self.ln(x0, ytop - 4.6, x1, ytop - 4.6, "PID-TABLE")
        keys = [k for k in legend_keys if k in self.LEGEND]
        n_rows = len(equipment) + len(schedule)
        rh_t = max(2.0, min(2.9, (ytop - ybot - 22 - ((len(keys) + 1) // 2) * 5.6) / max(n_rows + 4, 1)))
        lrh = 5.6 if n_rows * rh_t < 120 else 4.6
        cw = (x1 - x0) / 2
        for k, key in enumerate(keys):
            kind, ref, text_ = self.LEGEND[key]
            cx0 = x0 + (k % 2) * cw
            cy = ytop - 8.0 - (k // 2) * lrh
            if kind == "v":
                self.valve(cx0 + 6, cy, ref, prefix=None, size=0.8)
            elif kind == "i":
                self.balloon(ref, "", cx0 + 6, cy, 4.2)
            elif kind == "d":
                self.ln(cx0 + 2, cy - 1, cx0 + 10, cy - 1, "PID-AIR")
                for j in range(4):
                    c = self.ms.AddCircle(self.P(cx0 + 3 + j * 2, cy), 0.5)
                    c.Layer = "PID-AIR"
            else:
                self.blk(ref, cx0 + 6, cy, 7.0)
            self.tx(cx0 + 12.0, cy, text_, 1.05, "ml")
        y = ytop - 8.0 - ((len(keys) + 1) // 2) * lrh - 0.5
        self.ln(x0, y, x1, y, "PID-TABLE")
        y = self.table(y, "PUMPS & EQUIPMENT", [("S.NO", 7), ("TAG NO", 22), ("DESCRIPTION", 38), ("MOC", 10), ("QTY", 8), ("CAPACITY / MODEL", 29)],
                       [(f"{k + 1:02d}", *r) for k, r in enumerate(equipment)], x0, x1, rh_t)
        y = self.table(y - 0.8, "VALVE & INSTRUMENT LIST", [("S.NO", 7), ("TAG NO", 32), ("DESCRIPTION", 61), ("QTY", 14)],
                       [(f"{k + 1:02d}", r["tag"], r["description"], r["qty"]) for k, r in enumerate(schedule)], x0, x1, rh_t)
        if y < ybot:
            self.say(f"note: lists run {ybot - y:.0f} units below the panel")

    def table(self, y_top, title, cols, rows, x0, x1, h_=2.9):
        self.tx((x0 + x1) / 2, y_top - 2.0, title, 1.4, "mc", color=5)
        y = y_top - 3.8
        self.ln(x0, y, x1, y, "PID-TABLE")
        xs = [x0]
        for _, w_ in cols:
            xs.append(xs[-1] + w_)
        for j, (hd, _) in enumerate(cols):
            self.tx((xs[j] + xs[j + 1]) / 2, y - h_ / 2, hd, min(0.95, h_ * 0.33), "mc", color=1)
        y -= h_
        self.ln(x0, y, x1, y, "PID-TABLE")
        for rw in rows:
            for j, v in enumerate(rw):
                s_ = str(v)
                wmax = xs[j + 1] - xs[j] - 0.8
                hh = min(0.95, h_ * 0.33, wmax / max(len(s_) * 0.62, 1))
                self.tx((xs[j] + xs[j + 1]) / 2, y - h_ / 2, s_, hh, "mc")
            y -= h_
            self.ln(x0, y, x1, y, "PID-TABLE")
        for xv in xs[1:-1]:
            self.ln(xv, y_top - 3.8, xv, y, "PID-TABLE")
        return y

    def finish(self, close=False):
        from civil_ga_sheet import export_pdf_png
        try:
            self.app.ZoomExtents()
        except Exception:
            pass
        self.doc.Save()
        base = os.path.splitext(self.dwg)[0]
        pdf, png = base + ".pdf", base + ".png"
        ok = export_pdf_png(self.app, self.doc, pdf, png, self.say)
        if close:
            self.doc.Close(True)
        elif self.live:
            self.front()
        return dict(dwg=self.dwg, pdf=pdf if ok else None, png=png if ok else None)
