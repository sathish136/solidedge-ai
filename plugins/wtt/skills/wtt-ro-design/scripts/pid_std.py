"""WTT P&ID sheet canvas, WTT-0871 (Guetermann) standard.

Template: templates/wtt_pid_template_0871.dwg (build_pid_template_0871.py) - frame 510.5 x 363.6 at 0,0:
  process area   x 8..420, y 90..357 (colour key box at x < 50, y < 128)
  legend column  x 424.8..507; EQUIPMENT SYMBOLS grid above y 203, project tables below (to y 86)
  revision band  x 4.4..378, y 4..85.6 (two columns, split at x 191); title block x 378..507, y 4..85.6
Symbols are the WTT library blocks of the reference drawing (valves, balloons with a number attribute,
pumps, blowers, vessels ...).  Everything on a sheet is drawn black (BY WTT) unless its scope says
otherwise: existing at site = red, client scope = magenta, long pipe route = green.
"""
import datetime
import math
import os
import re
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "templates", "wtt_pid_template_0871.dwg")
W, H = 510.5, 363.6
PX0, PX1, PY0, PY1 = 8.0, 420.0, 90.0, 357.0          # process area
LX0, LX1, LTOP, LBOT = 424.8, 507.0, 203.0, 86.5      # legend-column tables
SCOPE_COLOR = {"wtt": 7, "existing": 1, "client": 6, "longpipe": 3}
# colour mode (the earlier Design Studio P&IDs): process lines by service; WTT scope lines only, other scopes keep
# their scope colour.  Sheet.colour = False gives the monochrome WTT-0871 print.
SERVICE_COLOR = {"feed": 3, "permeate": 5, "reject": 1, "cip": 6, "air": 4, "sludge": 32, "dosing": 8}

# valve kind -> (block, natural flow axis 'h'|'v', drawn length along the flow, balloon prefix, description)
VALVES = {
    "bfv": ("Clipboard2687", "v", 3.4, "BFV", "BUTTERFLY VALVE"),
    "nrv": ("Clipboard3301", "v", 3.4, "NRV", "NON-RETURN VALVE"),
    "bv": ("Clipboard26325", "h", 3.0, "BV", "BALL VALVE"),
    "gv": ("Clipboard9068", "v", 3.6, "GV", "GATE VALVE"),
    "kgv": ("Clipboard3543", "h", 3.4, "KGV", "KNIFE GATE VALVE"),
    "pbfv": ("Clipboard5791", "v", 3.8, "PBFV", "PNEUMATIC BUTTERFLY VALVE"),
    "pbv": ("Clipboard19467", "h", 3.6, "PBV", "PNEUMATIC BALL VALVE"),
    "glv": ("Clipboard5371", "v", 3.6, "GLV", "GLOBE VALVE"),
    "agv": ("Clipboard5371", "v", 3.6, "AGV", "AUTO GLOBE VALVE"),       # library AGV block is greyed
    "sbv": ("Clipboard6763", "h", 3.0, "SBV", "SAMPLING BALL VALVE"),
    "bpv": ("Clipboard18612", "v", 4.2, "BPV", "BACK PRESSURE VALVE"),
    "ys": ("Clipboard18187", "v", 3.6, "YS", "Y-STRAINER"),
    "needle": ("Clipboard6253", "h", 2.8, "NV", "NEEDLE VALVE"),
}
VALVE_KEY = {v[3]: k for k, v in VALVES.items() if k != "agv"}          # balloon code (BFV, NRV ...) -> VALVES key
VALVE_KEY.update(AGV="agv")
# balloon prefix -> library block (number attribute); others are drawn as circle + text
BALLOONS = {"3PBV": "3PBV", "AGV": "AGV", "ARV": "ARV", "BF": "BF", "BFV": "BFV", "BV": "BV", "LT": "LT", "BPV": "Clipboard4260",
            "DO": "DO", "EMFM": "EMFM", "GLV": "GLV", "GV": "GV", "IDU": "INLINE DOSING UNIT", "KGV": "KNIFE GATE VALVE",
            "LF": "LF", "LH": "LH", "NRV": "NRV", "PBFV": "PBFV", "PBV": "PBV", "pH": "PH", "PI": "PI", "PT": "PT", "SBV": "SBV",
            "SM": "SM", "FV": "Clipboard1121", "RM": "Clipboard17976", "AFI": "Clipboard16607"}
DESC = {"BFV": "BUTTERFLY VALVE", "NRV": "NON-RETURN VALVE", "BV": "BALL VALVE", "GV": "GATE VALVE", "KGV": "KNIFE GATE VALVE",
        "PBFV": "PNEUMATIC BUTTERFLY VALVE", "PBV": "PNEUMATIC BALL VALVE", "GLV": "GLOBE VALVE", "AGV": "AUTO GLOBE VALVE",
        "SBV": "SAMPLING BALL VALVE", "BPV": "BACK PRESSURE VALVE", "YS": "Y-STRAINER", "3PBV": "3 WAY PNEUMATIC BALL VALVE",
        "PI": "PRESSURE INDICATOR", "PT": "PRESSURE TRANSMITTER", "LT": "LEVEL TRANSMITTER", "LF": "LEVEL FLOAT",
        "EMFM": "ELECTROMAGNETIC FLOW METER", "pH": "pH SENSOR", "DO": "DO SENSOR", "CS": "CONDUCTIVITY SENSOR",
        "IDU": "INLINE DOSING UNIT", "SM": "STATIC MIXER", "INV": "INJECTION VALVE", "RM": "ROTAMETER", "LH": "LIFTING HOIST",
        "ARV": "AIR RELIEF VALVE", "BF": "BAG FILTER", "NV": "NEEDLE VALVE", "AFI": "AIR FLOW METER",
        "LHB": "LIFTING HOIST BASE", "IQ": "INJECTION QUILL"}
TAG_ORDER = ["BFV", "NRV", "PBFV", "BV", "SBV", "GV", "KGV", "GLV", "AGV", "PBV", "3PBV", "BPV", "YS", "NV", "ARV", "IDU", "INV",
             "SM", "PI", "PT", "LT", "LF", "EMFM", "pH", "CS", "DO", "RM", "AFI", "BF", "LH", "LHB", "IQ"]
LAYERS = {"P-PROCESS": (7, 25), "P-SYMBOL": (7, 18), "P-INSTR": (7, 13), "P-TEXT": (7, 13), "P-EQUIP": (7, 25),
          "P-TANK": (7, 35), "P-HATCH": (8, 9), "P-TABLE": (7, 13), "P-REV": (7, 13)}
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


def suction_room(valves):
    """extra length of a pump's suction run for the valves picked on it (None = WTT standard set, drawn as before)"""
    return 5.5 * len((valves or {}).get("suction") or []) if valves is not None else 0.0


BAR_SCREEN = "BAR SCREENER"


def define_bar_screen(doc):
    """The WTT block libraries carry only the rotary brush SCREENER.  A bar screen - open channel with an inclined
    bar rack joined at the top, raked onto a platform - is added to the drawing's blocks the first time a sheet
    needs it (colour BYBLOCK so the scope colour of the insert applies)."""
    try:
        doc.Blocks.Item(BAR_SCREEN)
        return
    except Exception:
        pass
    b = doc.Blocks.Add(_variant([0.0, 0.0, 0.0]), BAR_SCREEN)
    segs = [((0, 10), (0, 0)), ((0, 0), (14, 0)), ((14, 0), (14, 10)),        # channel
            ((14, 10), (16.5, 10))]                                          # screenings platform
    for i in range(6):                                                       # bars at 60 deg
        x = 1.6 + i * 1.5
        segs.append(((x, 0.4), (x + 4.6, 8.4)))
    segs.append(((6.2, 8.4), (13.7, 8.4)))                                   # top of the rack
    for (x0, y0), (x1, y1) in segs:
        e = b.AddLine(_variant([x0, y0, 0.0]), _variant([x1, y1, 0.0]))
        e.Color = 0
        e.Layer = "0"


def _objs(objs):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, list(objs))


class Tags:
    """Tag counters per prefix in the area series (301, 302 ...) and the instrument list."""

    def __init__(self, base):
        self.base = base
        self.n = {}
        self.items = []

    def __call__(self, prefix):
        k = self.n.get(prefix, self.base)
        self.n[prefix] = k + 1
        self.items.append((prefix, k))
        return str(k)

    def schedule(self):
        out = []
        pres = [p for p in TAG_ORDER if p in self.n] + [p for p in self.n if p not in TAG_ORDER]
        for p in pres:
            nums = sorted(k for q, k in self.items if q == p)
            rng = f"{p} {nums[0]}" + (f"-{nums[-1]}" if len(nums) > 1 else "")
            out.append(dict(tag=rng, description=DESC.get(p, p), qty=len(nums)))
        return out


class Sheet:
    def __init__(self, dwg, base=301, log=None, live=True, step_delay=0.0):
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        self.say = log or (lambda m: None)
        self.live = live
        self.step_delay = step_delay
        self.T = Tags(base)
        self.base = base
        self.dwg = dwg
        self.scope = "wtt"
        self.colour = True                    # service colours on process lines
        self.service = "feed"                 # what the lines being drawn now carry (SERVICE_COLOR key)
        self._used = set()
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
        try:
            st = self.doc.TextStyles.Add("WTT-PID")
            st.fontFile = "arial.ttf"
            st.Width = 0.82
        except Exception:
            pass
        try:
            st = self.doc.TextStyles.Add("WTT-PID-B")
            st.fontFile = "arialbd.ttf"
            st.Width = 0.9
        except Exception:
            pass
        for lt in ("HIDDEN", "DASHED"):
            try:
                self.doc.Linetypes.Load(lt, "default.lin")
            except Exception:
                pass
        self._bsize = {}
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

    def col(self, scope=None):
        return SCOPE_COLOR.get(scope or self.scope, 7)

    def lcol(self, layer, scope=None):
        """entity colour: scope colour for non-WTT scope, else the service colour on process lines (colour mode)"""
        sc = scope or self.scope
        if sc and sc != "wtt":
            return SCOPE_COLOR.get(sc, 7)
        if self.colour and layer == "P-PROCESS":
            self._used.add(self.service)
            return SERVICE_COLOR.get(self.service, 7)
        return 7

    def service_key(self):
        """colour mode: line-colour key above the scope key box (bottom left), only the services drawn"""
        names = {"feed": "PROCESS / FEED", "permeate": "PERMEATE", "reject": "REJECT", "cip": "CIP / FLUSHING",
                 "air": "AIR", "sludge": "SLUDGE", "dosing": "CHEMICAL DOSING"}
        used = [k for k in SERVICE_COLOR if k in self._used]
        if not self.colour or not used:
            return
        y = 131.0 + 3.0 * len(used)
        self.tx(9.5, y + 1.6, "LINE COLOUR", 1.1, "bl", "P-TEXT", 5, bold=True)
        for k in used:
            e = self.ms.AddLine(self.P(9.5, y), self.P(17.5, y))
            e.Layer, e.Color, e.Lineweight = "P-TEXT", SERVICE_COLOR[k], 50
            self.tx(19.0, y, names[k], 0.95, "ml", "P-TEXT")
            y -= 3.0

    # ------------------------------------------------------------ primitives
    def pl(self, pts, layer="P-PROCESS", closed=False, color=None, ltype=None, ltscale=0.3, scope=None):
        flat = []
        for x, y in pts:
            flat += [x, y]
        p = self.ms.AddLightWeightPolyline(_variant(flat))
        p.Closed = closed
        p.Layer = layer
        p.Color = color if color is not None else self.lcol(layer, scope)
        if ltype:
            try:
                p.Linetype = ltype
                p.LinetypeScale = ltscale
            except Exception:
                pass
        return p

    def ln(self, x0, y0, x1, y1, layer="P-INSTR", color=None, scope=None):
        e = self.ms.AddLine(self.P(x0, y0), self.P(x1, y1))
        e.Layer = layer
        e.Color = color if color is not None else self.lcol(layer, scope)
        return e

    def rect(self, x0, y0, x1, y1, layer="P-EQUIP", color=None, scope=None):
        return self.pl([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, True, color, scope=scope)

    def circle(self, x, y, r, layer="P-INSTR", color=None):
        c = self.ms.AddCircle(self.P(x, y), r)
        c.Layer = layer
        c.Color = color if color is not None else self.lcol(layer)
        return c

    def tx(self, x, y, s, h=1.25, al="ml", layer="P-TEXT", color=None, rot=0.0, bold=False):
        t = self.ms.AddText(str(s), self.P(x, y), h)
        try:
            t.StyleName = "WTT-PID-B" if bold else "WTT-PID"
        except Exception:
            pass
        if al != "bl":
            t.Alignment = ALIGN[al]
            t.TextAlignmentPoint = self.P(x, y)
        if rot:
            t.Rotation = math.radians(rot)
        t.Layer = layer
        t.Color = color if color is not None else self.col()
        return t

    def mt(self, x, y, w, s, h=1.25, attach=1, layer="P-TEXT", color=None, bold=False):
        m = self.ms.AddMText(self.P(x, y), w, s)
        m.Height = h
        m.AttachmentPoint = attach
        m.InsertionPoint = self.P(x, y)
        m.Layer = layer
        m.Color = color if color is not None else self.col()
        try:
            m.StyleName = "WTT-PID-B" if bold else "WTT-PID"
        except Exception:
            pass
        return m

    def text_w(self, s, h, bold=False):
        """real width of a text in this style (temporary entity, measured, deleted)"""
        key = (str(s), round(h, 3), bold)
        if key not in self._bsize:
            t = self.ms.AddText(str(s), self.P(0, 0), h)
            try:
                t.StyleName = "WTT-PID-B" if bold else "WTT-PID"
                a, b = t.GetBoundingBox()
                self._bsize[key] = b[0] - a[0]
            except Exception:
                self._bsize[key] = len(str(s)) * h * 0.7
            t.Delete()
        return self._bsize[key]

    def solid(self, pts, layer="P-PROCESS", color=None):
        p = list(pts) + [pts[-1]] * (4 - len(pts))
        s = self.ms.AddSolid(self.P(*p[0]), self.P(*p[1]), self.P(*p[2]), self.P(*p[3]))
        s.Layer = layer
        s.Color = color if color is not None else self.lcol(layer)
        return s

    def arrow(self, x, y, dirn, s=1.5, color=None):
        """filled flow arrow, tip at (x, y) pointing r/l/u/d"""
        dx, dy = {"r": (1, 0), "l": (-1, 0), "u": (0, 1), "d": (0, -1)}[dirn]
        px, py = -dy, dx
        b = (x - dx * s, y - dy * s)
        self.solid([(x, y), (b[0] + px * s * 0.32, b[1] + py * s * 0.32), (b[0] - px * s * 0.32, b[1] - py * s * 0.32)], color=color)

    def dot(self, x, y, r=0.45, color=None):
        c = self.circle(x, y, r, "P-PROCESS", color)
        try:
            h = self.ms.AddHatch(1, "SOLID", True)
            h.AppendOuterLoop(_objs([c]))
            h.Layer = "P-PROCESS"
            h.Color = color if color is not None else self.lcol("P-PROCESS")
            h.Evaluate()
        except Exception:
            pass

    def hatch(self, outer, inners=(), pattern="AR-CONC", scale=0.012, color=8):
        for pat, sc in ((pattern, scale), ("ANSI31", 0.25), ("SOLID", 1)):
            h = None
            try:
                h = self.ms.AddHatch(1, pat, True)
                if pat != "SOLID":
                    h.PatternScale = sc
                h.AppendOuterLoop(_objs([outer]))
                for il in inners:
                    h.AppendInnerLoop(_objs([il]))
                h.Layer = "P-HATCH"
                h.Color = color
                h.Evaluate()
                return h
            except Exception as ex:
                self.say(f"hatch {pat}: {str(ex)[:60]}")
                try:
                    if h is not None:
                        h.Delete()
                except Exception:
                    pass
        return None

    def blk(self, nm, x, y, size, rot=0.0, attr=None, fit="max", layer="P-SYMBOL", color=None, mirror=False):
        """library block scaled so its rotated bbox (fit = max | w | h) equals size, bbox centre at (x, y)"""
        try:
            if nm == BAR_SCREEN:
                define_bar_screen(self.doc)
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
        r.Color = color if color is not None else self.col()
        if r.HasAttributes:
            for at in r.GetAttributes():
                at.TextString = "" if attr is None else str(attr)
                at.Color = r.Color
        a, b = r.GetBoundingBox()
        return r, (a[0], a[1], b[0], b[1])

    # ------------------------------------------------------------ P&ID vocabulary
    def label(self, x, y, code, q=None, vertical=False, al="mc"):
        """WTT line label (WTT-0774-100): 'DN150-SCH05-SS316L' above the line, 'Q=125m³/hr' below - no box"""
        h = 1.15
        qs = f"Q={fmt(q)}m³/hr"
        if vertical:
            self.tx(x - 0.9, y, code, h, al if al != "mc" else "bc", rot=90)
            if q:
                self.tx(x + 0.9, y, qs, h, al if al != "mc" else "tc", rot=90)
        else:
            self.tx(x, y + 0.9, code, h, "bc" if al == "mc" else al.replace("m", "b"))
            if q:
                self.tx(x, y - 0.9, qs, h, "tc" if al == "mc" else al.replace("m", "t"))

    def line_no(self, x, y, text):
        """line number in a magenta box beside a line ('100-01', WTT-0774-100)"""
        return self.boxed(x, y, text, 1.05, bold=False, color=6, pad=0.5)

    def flange(self, x, y, vertical=False, s=1.6):
        g = 0.55
        if vertical:
            self.ln(x - s, y - g, x + s, y - g, "P-PROCESS")
            self.ln(x - s, y + g, x + s, y + g, "P-PROCESS")
        else:
            self.ln(x - g, y - s, x - g, y + s, "P-PROCESS")
            self.ln(x + g, y - s, x + g, y + s, "P-PROCESS")

    def balloon(self, prefix, num, x, y, d=4.2):
        nm = BALLOONS.get(prefix)
        if nm and self.blk(nm, x, y, d, attr=num, layer="P-INSTR"):
            return
        self.circle(x, y, d / 2)
        hh = d * (0.26 if len(prefix) <= 3 else 0.2)
        self.tx(x, y + d * 0.17, prefix, hh, "mc", "P-INSTR")
        self.tx(x, y - d * 0.2, num, d * 0.22, "mc", "P-INSTR")

    def tag_at(self, prefix, x, y, bx, by, d=4.2):
        """allocate a tag, leader from (x, y) to a balloon centred at (bx, by)"""
        num = self.T(prefix)
        L = math.hypot(bx - x, by - y)
        if L > d / 2 + 0.3:
            k = (L - d / 2) / L
            self.ln(x, y, x + (bx - x) * k, y + (by - y) * k, "P-INSTR")
        self.balloon(prefix, num, bx, by, d)
        return num

    def valve(self, kind, x, y, vertical=False, tag="auto", side=None, dn=None, d=3.4, bal=3.8):
        """valve symbol centred on the line; tag='auto' -> balloon of the valve prefix on `side`
        (horizontal line: 'u'|'d', vertical line: 'l'|'r'); dn text on the other side."""
        nm, axis, L, prefix, _ = VALVES[kind]
        rot = 0.0 if (axis == "v") == vertical else 90.0
        r = self.blk(nm, x, y, d, rot=rot, fit="h" if vertical else "w")
        num = None
        if tag:
            pre = prefix if tag == "auto" else tag
            side = side or ("l" if vertical else "u")
            off = d / 2 + bal / 2 + 1.2
            bx, by = {"u": (x, y + off), "d": (x, y - off), "l": (x - off, y), "r": (x + off, y)}[side]
            num = self.T(pre)
            self.balloon(pre, num, bx, by, bal)
        if dn:
            if vertical:
                o = -1 if side == "r" else 1
                self.tx(x + o * 2.6 - (0 if o > 0 else 0), y, dn, 1.05, "mc", rot=90)
            else:
                self.tx(x, y + (2.6 if side == "d" else -2.6), dn, 1.0, "mc")
        return num

    def gauge(self, x, y, prefix="PI", rng="0-6 bar", side="u", stem=7.0, dn="DN15", valve=True):
        """pressure tapping: stem with isolation ball valve + PI/PT balloon (+ range text)"""
        dx, dy = {"u": (0, 1), "d": (0, -1), "l": (-1, 0), "r": (1, 0)}[side]
        ex, ey = x + dx * stem, y + dy * stem
        self.ln(x, y, ex, ey, "P-PROCESS")
        if valve:
            self.valve("bv", x + dx * stem * 0.45, y + dy * stem * 0.45, vertical=dy != 0, tag=None, d=2.2)
            if dn:
                if dy:
                    self.tx(x + 1.6, y + dy * stem * 0.45, dn, 0.9, "mc", rot=90)
                else:
                    self.tx(x + dx * stem * 0.45, y - 1.6, dn, 0.9, "mc")
        num = self.T(prefix)
        bx, by = ex + dx * 2.1, ey + dy * 2.1
        self.balloon(prefix, num, bx, by, 4.2)
        if rng:
            if dy > 0:
                self.tx(bx, by + 2.9, rng, 0.9, "bc")
            elif dy < 0:
                self.tx(bx, by - 2.9, rng, 0.9, "tc")
            else:
                self.tx(bx, by + 2.9, rng, 0.9, "bc")
        return num

    def sensor(self, x, y, prefix, side="u", stem=6.0):
        """probe on a line / into a tank: leader + balloon"""
        dx, dy = {"u": (0, 1), "d": (0, -1), "l": (-1, 0), "r": (1, 0)}[side]
        return self.tag_at(prefix, x, y, x + dx * (stem + 2.1), y + dy * (stem + 2.1))

    def emfm(self, x, y, q_rng=None, dn=None, vertical=False, side="u"):
        """electromagnetic flow meter inline + EMFM balloon + 'Q: 0-x M3/HR / DNxx'"""
        self.blk("Clipboard9429", x, y, 5.0, rot=90 if vertical else 0, fit="h" if vertical else "w")
        num = self.T("EMFM")
        if vertical:
            self.ln(x - 2.6, y, x - 4.4, y, "P-INSTR")
            self.balloon("EMFM", num, x - 6.5, y, 4.4)
            if q_rng:
                self.tx(x + 3.5, y + 1.0, f"Q: {q_rng} M3/HR", 1.05, "ml", bold=True)
            if dn:
                self.tx(x + 3.5, y - 1.0, dn, 1.05, "ml", bold=True)
        else:
            o = 1 if side == "u" else -1
            self.ln(x, y + o * 2.0, x, y + o * 3.6, "P-INSTR")
            self.balloon("EMFM", num, x, y + o * 5.8, 4.4)
            ty = y - 3.4 if side == "u" else y + 3.4
            if q_rng:
                self.tx(x, ty, f"Q: {q_rng} M3/HR", 1.05, "tc" if side == "u" else "bc", bold=True)
            if dn:
                self.tx(x, ty - 1.9 if side == "u" else ty + 1.9, dn, 1.05, "tc" if side == "u" else "bc", bold=True)
        return num

    def connector(self, x, y, text, dirn="r", h=1.3, color=None):
        """off-page pentagon like 'TO RO CIP TANK(18M3/HR)'; (x, y) = where the line meets it"""
        w = self.text_w(text, h) + 2.6
        hh = h + 1.6
        if dirn == "r":
            pts = [(x, y + hh / 2), (x + w, y + hh / 2), (x + w + 2.2, y), (x + w, y - hh / 2), (x, y - hh / 2)]
            tx_, al = x + 1.2, "ml"
        elif dirn == "l":
            pts = [(x, y + hh / 2), (x - w, y + hh / 2), (x - w - 2.2, y), (x - w, y - hh / 2), (x, y - hh / 2)]
            tx_, al = x - 1.2, "mr"
        elif dirn == "d":   # box above (x, y), tip pointing down at (x, y): 'FROM DEGASSER OUTLET' into a tank
            pts = [(x - hh / 2, y + 2.2 + w), (x + hh / 2, y + 2.2 + w), (x + hh / 2, y + 2.2), (x, y), (x - hh / 2, y + 2.2)]
            self.pl(pts, "P-EQUIP", True, color)
            self.tx(x, y + 2.2 + w / 2, text, h, "mc", rot=90, color=color)
            return
        else:               # 'u': line ends at (x, y) and enters the box from below, tip pointing up
            pts = [(x - hh / 2, y), (x + hh / 2, y), (x + hh / 2, y + w), (x, y + w + 2.2), (x - hh / 2, y + w)]
            self.pl(pts, "P-EQUIP", True, color)
            self.tx(x, y + w / 2, text, h, "mc", rot=90, color=color)
            return
        self.pl(pts, "P-EQUIP", True, color)
        self.tx(tx_, y, text, h, al, color=color)

    def equipment_blk(self, nm, x, y, size, tag=None, color=None, fit="max"):
        """equipment block; when the library block carries a baked-in tag text (cooling tower 'E-102',
        cartridge filter 'CF-301' ...) it is exploded and that text replaced by `tag`"""
        r = self.blk(nm, x, y, size, fit=fit, layer="P-EQUIP", color=color)
        recolor = color not in (None, 7)                 # library entities carry their own colour: scope needs an explode
        if not r or not (tag or recolor):
            return r
        ref, bb = r
        try:
            parts = ref.Explode()
            hit = False
            for p in parts:
                if tag and p.ObjectName in ("AcDbText", "AcDbMText", "AcDbAttribute") and re.match(r"^[A-Z]{1,3}-\d{3}", p.TextString.strip()):
                    p.TextString = tag
                    hit = True
            if hit or recolor:
                ref.Delete()
                for p in parts:
                    try:
                        p.Layer = "P-EQUIP"
                        if recolor:
                            p.Color = color
                    except Exception:
                        pass
            else:
                for p in parts:
                    p.Delete()
        except Exception:
            pass
        return r

    def boxed(self, x, y, text, h=1.4, al="mc", bold=True, color=None, pad=0.7):
        t = self.tx(x, y, text, h, al, bold=bold, color=color)
        try:
            a, b = t.GetBoundingBox()
            self.rect(a[0] - pad, a[1] - pad, b[0] + pad, b[1] + pad, "P-TEXT", color)
        except Exception:
            pass
        return t

    # ------------------------------------------------------------ equipment
    def tank(self, x0, y0, x1, y1, name, tag, rcc=False, scope=None, open_top=None, below=True):
        """tank: HDPE/FRP = double outline with name box; RCC = hatched concrete walls (open top) + name under"""
        c = self.col(scope)
        wall = 1.6 if rcc else 1.3
        if rcc:
            o = self.pl([(x0, y1), (x0, y0), (x1, y0), (x1, y1), (x1 - wall, y1), (x1 - wall, y0 + wall), (x0 + wall, y0 + wall),
                         (x0 + wall, y1)], "P-TANK", True, c)
            self.hatch(o, (), "AR-CONC", 0.01, 8 if c == 7 else c)
        else:
            self.rect(x0, y0, x1, y1, "P-TANK", c)
            self.rect(x0 + wall, y0 + wall, x1 - wall, y1 if open_top else y1 - wall, "P-TANK", c)
        cx = (x0 + x1) / 2
        if rcc:
            self.boxed(cx, y1 - 6.0, tag, 1.2, bold=False, color=c)
            if below:
                self.mt(cx, y0 - 1.6, max(x1 - x0 + 10, 26), name, 1.9, 2, color=c)
        else:
            nw = min(self.text_w(name, 1.35, True), (x1 - x0) * 0.8)
            self.mt(cx, (y0 + y1) / 2 + 2.3, max(nw + 2, 12), name, 1.35, 8, color=c, bold=True)
            self.tx(cx, (y0 + y1) / 2 - 1.6, tag, 1.15, "mc", color=c)
        return (x0, y0, x1, y1)

    def pump(self, x, y, tag, kind="smp", scope=None, size=13.0, note=None, mirror=False, tag_side="b"):
        """surface pump (PUMP block: casing left, motor right) with its centreline at y; returns nozzles
        dict(suction=(x, y), discharge=(x, y_top))"""
        c = self.col(scope)
        if kind == "sub":
            r = self.blk("Clipboard8625", x, y, size * 0.75, fit="h", color=c, layer="P-EQUIP")
            bb = r[1] if r else (x - 2, y - size / 3, x + 2, y + size / 3)
            self.tx(x, bb[1] - 1.6, tag, 1.15, "tc", color=c)
            return dict(discharge=((bb[0] + bb[2]) / 2, bb[3]), bbox=bb)
        if kind == "hpp":
            r = self.blk("HPP", x, y, size, fit="h", color=c, layer="P-EQUIP", mirror=mirror)
            bb = r[1] if r else (x - 3, y - size / 2, x + 3, y + size / 2)
            if tag_side == "r":
                self.tx(bb[2] + 1.2, (bb[1] + bb[3]) / 2 + 1.0, tag, 1.05, "ml", color=c)
            else:
                self.tx(x, bb[1] - 1.6, tag, 1.3 if size > 12 else 1.05, "tc", color=c)
            ys_, yd_ = bb[1] + (bb[3] - bb[1]) * 0.18, bb[1] + (bb[3] - bb[1]) * 0.30
            if mirror:
                return dict(suction=(bb[2], ys_), discharge=(bb[0], yd_), bbox=bb)
            return dict(suction=(bb[0], ys_), discharge=(bb[2], yd_), bbox=bb)
        r = self.blk("PUMP", x, y, size, fit="w", color=c, layer="P-EQUIP", mirror=mirror)
        bb = r[1] if r else (x - size / 2, y - size * 0.3, x + size / 2, y + size * 0.3)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        cxp = bb[2] - w * 0.255 if mirror else bb[0] + w * 0.255         # casing centre
        self.tx((bb[0] + bb[2]) / 2, bb[1] - 1.5, tag, 1.3, "tc", color=c)
        if note:
            self.tx((bb[0] + bb[2]) / 2, bb[1] - 3.6, note, 1.0, "tc", color=c)
        suct = (bb[2], bb[1] + h * 0.52) if mirror else (bb[0], bb[1] + h * 0.52)
        return dict(suction=suct, discharge=(cxp, bb[3]), bbox=bb)

    def line_items(self, x, y0, y1, codes, side="r", dn=None, horizontal=False):
        """valves / gauges picked by the user (WTT codes BFV NRV GV ... PI PT, in flow order) spread evenly along a
        vertical line at x from y0 to y1 (y1 < y0 for a line flowing down); horizontal: along the line at y = x from
        x = y0 to y1, balloons on `side` u|d (WTT-0871: suction valves on the run into the pump, tags above)"""
        codes = [c for c in codes or [] if c in VALVE_KEY or c in ("PI", "PT")]
        if not codes:
            return
        step = (y1 - y0) / (len(codes) + 0.5)
        for k, c in enumerate(codes):
            t = y0 + step * (k + 0.75)
            px, py = (t, x) if horizontal else (x, t)
            if c in ("PI", "PT"):
                self.gauge(px, py, c, "0-6 bar" if c == "PI" else "", side=side, stem=5.0, dn=None)
            else:
                self.valve(VALVE_KEY[c], px, py, vertical=not horizontal, tag="auto", side=side, dn=dn)

    def pump_set(self, sx, sy, n, duty, tag_pre, tag_start, dn_s, dn_d, header_y, pitch=None, scope=None, kind="smp",
                 gauge=False, note=None, valves=None):
        """n pumps in a row (WTT UF-sheet style).  Suction header along the floor at sy from x = sx; each branch
        rises through a BFV and turns into the pump casing; discharge rises through NRV + BFV to header_y.
        valves = {suction: [codes], delivery: [codes]} replaces those standard valves with the user's pick.
        Returns dict(x0, x1 = first / last riser x, tags, right = right edge of the set)."""
        pitch = pitch or 26.0
        ext = suction_room(valves)                       # longer run into the pump for the suction valves
        pitch += ext
        xs, tags = [], []
        bx0 = sx + 5.0                                   # first suction branch x
        y_pump = sy + 9.0                                # pump centreline
        right = sx
        for j in range(n):
            bx = bx0 + j * pitch
            px = bx + 11.0 + ext
            tg = f"{tag_pre}-{tag_start + j}"
            nz = self.pump(px, y_pump, tg, kind, scope, note=(note if j < duty else "(STANDBY)") if (note or j >= duty) else None)
            su, di = nz["suction"], nz["discharge"]
            right = max(right, nz["bbox"][2])
            self.pl([(bx, sy), (bx, su[1]), su], scope=scope)
            self.pl([di, (di[0], header_y)], scope=scope)
            if valves is not None:
                self.line_items(su[1], bx, su[0], valves.get("suction"), side="u", dn=dn_s, horizontal=True)
                self.line_items(di[0], di[1] + 2.5, header_y - 1.5, valves.get("delivery"), side="r", dn=dn_d)
            else:
                self.valve("bfv", bx, (sy + su[1]) / 2 + 0.5, vertical=True, tag="auto", side="l", dn=dn_s)
                self.valve("nrv", di[0], di[1] + 6.5, vertical=True, tag="auto", side="r", dn=dn_d)
                self.valve("bfv", di[0], di[1] + 14.0, vertical=True, tag="auto", side="r", dn=dn_d)
                if gauge:
                    self.gauge(di[0], di[1] + 19.0, "PI", "0-6 bar", side="r", stem=5.0, dn=None)
            self.arrow(di[0], header_y, "u", 1.3)
            xs.append(di[0])
            tags.append(tg)
        self.pl([(sx, sy), (bx0 + (n - 1) * pitch, sy)], scope=scope)
        if n > 1:
            self.pl([(xs[0], header_y), (xs[-1], header_y)], scope=scope)
        return dict(x0=xs[0], x1=xs[-1], tags=tags, right=right)

    # ------------------------------------------------------------ sheet furniture
    def title(self, tb, description, dwgno, sheet="01 of 01"):
        """title block from the wizard (tb: customer, subject, nationality, project, date, drawn, checked,
        verified, approved, rev, approval) - replaces the reference sheet's values in place"""
        repl = {
            "M/s GUETERMANN INDIA Pvt. Ltd": tb.get("customer") or "-",
            "EFFLUENT TREATMENT PLANT P&ID": tb.get("subject") or "EFFLUENT TREATMENT PLANT P&ID",
            "INDIA": (tb.get("nationality") or "INDIA").upper(),
            "REVERSE OSMOSIS SYSTEM(200 KLD)": description,
            "24-07-2026": tb.get("date") or datetime.date.today().strftime("%d-%m-%Y"),
            "1:1": "NTS", "01 of 01": sheet, "WTT-0871": tb.get("project") or "WTT-XXXX",
            "FOR APPROVAL": tb.get("approval") or "FOR APPROVAL", "WTT-0871-300": dwgno, "02": tb.get("rev") or "00",
            "CP": tb.get("drawn") or "-", "SD": tb.get("checked") or "-", "SR": tb.get("verified") or "-", "DV": tb.get("approved") or "-",
        }
        for i in range(self.ms.Count):
            e = self.ms.Item(i)
            try:
                if e.ObjectName in ("AcDbText", "AcDbMText"):
                    s = e.TextString.strip()
                    if s in repl:
                        a, b = e.GetBoundingBox()
                        if (a[0] + b[0]) / 2 > 376 and (a[1] + b[1]) / 2 < 86:   # title block only (tables carry '02' too)
                            e.TextString = repl[s]
            except Exception:
                pass

    def revisions(self, notes, rev="00"):
        """'REVISION DETAILS- 0x:' block in the bottom-left band (one line per note)"""
        lines = [s.strip() for s in (notes or "").splitlines() if s.strip()] or ["1. FIRST ISSUE FOR APPROVAL"]
        y = 80.0
        self.tx(8.0, y, f"REVISION DETAILS- {rev}:", 1.6, "ml", "P-REV", bold=True)
        self.ln(8.0, y - 1.3, 8.0 + self.text_w(f"REVISION DETAILS- {rev}:", 1.6, True), y - 1.3, "P-REV")
        y -= 5.5
        for s in lines[:12]:
            self.tx(8.0, y, s.upper(), 1.45, "ml", "P-REV", bold=True)
            y -= 4.6

    def table(self, y_top, cols, rows, h_=3.6, hdr=True):
        """legend-column table (x LX0..LX1); cols [(header, width_fraction)]"""
        x0, x1 = LX0, LX1
        xs = [x0]
        for _, f in cols:
            xs.append(xs[-1] + (x1 - x0) * f)
        xs[-1] = x1
        y = y_top
        self.ln(x0, y, x1, y, "P-TABLE", 7)
        if hdr:
            for j, (hd, _) in enumerate(cols):
                self.tx((xs[j] + xs[j + 1]) / 2, y - h_ / 2, hd, 1.0, "mc", "P-TABLE", 5, bold=True)
            y -= h_
            self.ln(x0, y, x1, y, "P-TABLE", 7)
        for rw in rows:
            for j, v in enumerate(rw):
                s_ = str(v if v is not None else "")
                wmax = xs[j + 1] - xs[j] - 0.8
                hh = 1.0
                w = self.text_w(s_, 1.0, bold=True) if s_ else 0
                if w > wmax:                              # shrink to 0.62, then cut with an ellipsis
                    hh = max(0.62, wmax / w)
                    while len(s_) > 4 and self.text_w(s_, 1.0, bold=True) * hh > wmax:
                        s_ = s_[:-2].rstrip() + "…"
                self.tx((xs[j] + xs[j + 1]) / 2, y - h_ / 2, s_, hh, "mc", "P-TABLE", 7, bold=True)
            y -= h_
            self.ln(x0, y, x1, y, "P-TABLE", 7)
        for xv in xs:
            self.ln(xv, y_top, xv, y, "P-TABLE", 7)
        return y

    def tables(self, equipment, tanks, schedule=None):
        """instrument / valve list, equipment list (MOC, capacity) and tank list - the WTT-0871 right column.
        Row height shrinks to fit the column (y 203 .. 86.5)."""
        schedule = schedule if schedule is not None else self.T.schedule()
        n = len(schedule) + len(equipment) + len(tanks) + (3 if tanks else 2)
        h_ = max(2.2, min(3.6, (LTOP - LBOT - 3) / max(n, 1)))
        y = self.table(LTOP, [("S.NO", 0.1), ("TAG NO", 0.24), ("DESCRIPTION", 0.52), ("QTY", 0.14)],
                       [(f"{k + 1:02d}", r["tag"], r["description"], f"{r['qty']:02d}") for k, r in enumerate(schedule)], h_)
        y -= 1.2
        y = self.table(y, [("S.NO", 0.08), ("EQUIP NO", 0.2), ("DESCRIPTION", 0.3), ("MOC", 0.1), ("QTY", 0.08), ("CAPACITY & MODEL", 0.24)],
                       [(f"{k + 1:02d}", *r) for k, r in enumerate(equipment)], h_)
        if tanks:
            y -= 1.2
            y = self.table(y, [("S.NO", 0.1), ("TAG NO", 0.22), ("DESCRIPTION", 0.54), ("QTY", 0.14)],
                           [(f"{k + 1:02d}", *r) for k, r in enumerate(tanks)], h_)
        if y < LBOT:
            self.say(f"note: tables run {LBOT - y:.0f} units below the column")

    # ------------------------------------------------------------ EQUIPMENT SYMBOLS legend: only what is drawn
    LEG_BOX = (424.8, 506.1, 203.0, 351.7)             # legend cells (x0, x1, y_bottom, y_top below the title box)
    LEG_ALIAS = {"PUMP": "Clipboard7959", "Clipboard12180": "Clipboard9404"}   # drawn block -> its legend cell block
    LEG_PREFIX = {"LF": "LEVEL FLOAT", "INV": "INJECTION", "CS": "CONDUCTIVITY", "RM": "ROTAMETER", "AFI": "AIR FLOW",
                  "EMFM": "EMFM", "TBD": "TURBIDITY", "FV": "FOOT VALVE", "BF": "BAG FILTER", "LH": "LIFTING HOIST",
                  "SM": "STATIC MIXER", "IDU": "INLINE DOSING"}

    @staticmethod
    def _plain(s):
        s = re.sub(r"\\[A-Za-z][^;\\{}]*;", "", s or "")
        return re.sub(r"\s+", " ", s.replace("\\P", " ").replace("{", "").replace("}", "")).strip().upper()

    def compact_legend(self):
        """keep only the legend cells whose symbol appears on the sheet (user 2026-10-29: 'PDF should show the
        instrument icons only if they are in the diagram'), pack them into the 4-column grid and redraw its lines"""
        x0, x1, yb, yt = self.LEG_BOX
        colw = (x1 - x0) / 4.0
        used, ents = set(), []
        for i in range(self.ms.Count):
            e = self.ms.Item(i)
            try:
                a, b = e.GetBoundingBox()
            except Exception:
                continue
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            on = e.ObjectName
            if on == "AcDbBlockReference" and cx < x0 - 2:
                nm = getattr(e, "EffectiveName", None) or e.Name
                used.add(self.LEG_ALIAS.get(nm, nm))
            elif x0 - 1 <= cx <= x1 + 1 and yb - 0.5 <= cy <= yt and (b[1] - a[1]) < 40 and (b[0] - a[0]) < 90:
                ents.append((e, on, (a[0], a[1], b[0], b[1])))
        prefixes = set(self.T.n)
        used_words = {w for p, w in self.LEG_PREFIX.items() if p in prefixes}
        syms = [x for x in ents if x[1] in ("AcDbBlockReference", "AcDbCircle")]
        texts = [x for x in ents if x[1] in ("AcDbMText", "AcDbText")]
        grid = [x for x in ents if x[1] in ("AcDbPolyline", "AcDbLine")]
        if not syms:
            return
        cells = []                                     # one cell per symbol position (overlapping duplicates merged)
        for e, on, bb in syms:
            nm = (getattr(e, "EffectiveName", None) or e.Name) if on == "AcDbBlockReference" else "circle"
            c = next((c for c in cells if abs(c["bb"][0] - bb[0]) < 0.3 and abs(c["bb"][1] - bb[1]) < 0.3), None)
            if c:
                c["ents"].append(e)
                continue
            cells.append(dict(name=nm, bb=bb, ents=[e], label=""))
        for e, on, bb in texts:                        # a label sits right of / under its own symbol: nearest symbol
            tcx, tcy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2           # whose centre is left of the label centre
            cxs = lambda c: (c["bb"][0] + c["bb"][2]) / 2
            cys = lambda c: (c["bb"][1] + c["bb"][3]) / 2
            cand = [c for c in cells if cxs(c) <= tcx + 1.0 and abs(cys(c) - tcy) < 7.0
                    and tcx - c["bb"][0] < (2 * colw if c["bb"][2] - c["bb"][0] > 15.0 else colw) + 1.0]
            if not cand:                               # label of a cell drawn without a block (level float ...)
                e.Delete()
                continue
            c = min(cand, key=lambda c: math.hypot(cxs(c) - tcx, (cys(c) - tcy) * 2.0))
            c["ents"].append(e)
            c["label"] += " " + self._plain(e.TextString)
            try:
                h_ = float(e.Height)                   # character height; MText wraps inside its box width
            except Exception:
                h_ = (bb[3] - bb[1]) / (1 + 1.6 * e.TextString.count("\\P"))
            longest = max(len(self._plain(s)) for s in e.TextString.split("\\P"))
            c["need"] = max(c.get("need", 0.0), bb[0] - c["bb"][0] + min(bb[2] - bb[0], longest * h_ * 0.85))
        for c in cells:                                # cell width: two columns for a wide symbol or a long label
            wide = (c["bb"][2] - c["bb"][0]) > 15.0 or c.get("need", 0.0) > colw - 0.5
            c["span"] = 2 if wide else 1
        keep, drop = [], []
        for c in cells:
            lab = c["label"]
            hit = c["name"] in used or any(w in lab for w in used_words)
            (keep if hit else drop).append(c)
        covered = " ".join(c["label"] for c in keep)
        extra = [(p, w) for p, w in self.LEG_PREFIX.items() if p in prefixes and w not in covered]   # used, no block
        for c in drop:
            for e in c["ents"]:
                e.Delete()
        for e, _, _ in grid:
            e.Delete()
        keep.sort(key=lambda c: (-round(c["bb"][3], 0), c["bb"][0]))
        y = yt
        col, row_h, rows = 0, 0.0, []
        cur = []
        for c in keep:
            bx = [e.GetBoundingBox() for e in c["ents"]]
            ux0 = min(a[0] for a, _ in bx)
            uy0 = min(a[1] for a, _ in bx)
            uy1 = max(b[1] for _, b in bx)
            span = c["span"]
            if col + span > 4:
                rows.append((cur, row_h))
                cur, col, row_h = [], 0, 0.0
            cur.append((c, col, span, ux0, uy0, uy1))
            col += span
            row_h = max(row_h, uy1 - uy0 + 2.2)
        for p, w in extra:                             # used instrument without a legend block: balloon + label
            if col + 1 > 4:
                rows.append((cur, row_h))
                cur, col, row_h = [], 0, 0.0
            cur.append((dict(gen=(p, w)), col, 1, 0, 0, 5.0))
            col += 1
            row_h = max(row_h, 7.2)
        if cur:
            rows.append((cur, row_h))
        for cur, h in rows:
            for c, col, span, ux0, uy0, uy1 in cur:
                if c.get("gen"):
                    p, w = c["gen"]
                    cx_, cy_ = x0 + col * colw + 3.6, y - h / 2
                    self.balloon(p, "", cx_, cy_, 4.0)
                    self.tx(cx_ + 3.0, cy_, w, 1.0, "ml", "P-TABLE", 7)
                    continue
                ocol = max(0, min(3, int((c["bb"][0] - x0) / colw)))      # whole-column shift keeps the cell layout
                dx = (col - ocol) * colw
                dy = (y - 1.1 - (h - 2.2 - (uy1 - uy0)) / 2) - uy1
                for e in c["ents"]:
                    e.Move(self.P(0, 0), self.P(dx, dy))
            self.ln(x0, y - h, x1, y - h, "P-TABLE", 7)
            for c, col, span, *_ in cur:
                if col:
                    self.ln(x0 + col * colw, y, x0 + col * colw, y - h, "P-TABLE", 7)
            y -= h
        self.ln(x1, yt, x1, y, "P-TABLE", 7)
        self.say(f"legend: {len(keep)} symbols shown, {len(drop)} not on this sheet removed")

    def finish(self, close=False):
        from civil_ga_sheet import export_pdf_png
        try:
            self.compact_legend()
        except Exception as ex:
            self.say(f"legend compaction skipped: {str(ex)[:80]}")
        self.service_key()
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
