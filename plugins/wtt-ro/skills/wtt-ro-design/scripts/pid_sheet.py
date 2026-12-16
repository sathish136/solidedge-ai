"""RO P&ID sheet in BricsCAD, in the WTT style of RO90-250KLD P&ID-07 (design share
PROJECT(2026)\\RO90\\RO-250-KLD\\P&ID).

    spec = build_spec(design, opts)          # tags, line labels, schedules (pure python, shown in the UI)
    res  = draw_pid(spec, out_dir, name)     # live drawing in BricsCAD + EXPORTPDF

Template: templates/wtt_pid_template.dwg = the 250 KLD sheet's TEMPLATE frame (exploded, at 0,0,
454.3 x 323.5 units) with the whole symbol library of that DWG kept as block definitions
(BV, NRV-01, SV, PT, PI, GLV, BFV, YS, BPV, LS, PH, EMFM556 balloons; HPP, Lowara pump, PV1SA,
cartridge / bag filter, CIP tank, EMFM body, rotameter, dosing pump, Y-strainer).
"""
import datetime
import math
import os
import re
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "templates", "wtt_pid_template.dwg")

# tag prefix -> (balloon block, schedule description)
TAGS = {
    "BV": ("BV", "BALL VALVE"), "NRV": ("NRV-01", "NON RETURN VALVE"), "SBV": ("SV", "SOLENOID BALL VALVE"),
    "GLV": ("GLV", "GLOBE VALVE"), "BFV": ("BFV", "BUTTERFLY VALVE"), "BPV": ("BPV", "BACK PRESSURE VALVE"),
    "YS": ("YS", "Y - STRAINER"), "PT": ("PT", "PRESSURE TRANSMITTER"), "PI": ("PI", "PRESSURE INDICATOR"),
    "RM": (None, "ROTAMETER"), "EMFM": ("EMFM556", "ELECTRO MAGNETIC FLOWMETER"), "pH": ("PH", "pH SENSOR"),
    "CS": (None, "CONDUCTIVITY SENSOR"), "LS": ("LS", "LEVEL SWITCH"),
}
NICE_Q = [0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 80, 100, 120, 150, 200, 250, 300]
NICE_BAR = [6, 10, 16, 20, 25, 40, 60, 70, 100]
NICE_L = [200, 300, 500, 800, 1000, 1500, 2000, 3000, 5000]


def _nice(v, seq):
    return next((x for x in seq if x >= v), seq[-1])


def _fmt(v):
    try:
        v = round(float(v), 2)
    except (TypeError, ValueError):
        return str(v)
    return f"{v:g}" if abs(v - round(v)) > 1e-6 else f"{int(round(v))}"


# ------------------------------------------------------------------ spec
def line_code(ln):
    """'DN50-SS316L-SCH05' / 'DN50-PVC-U-PN10' from a ro_sizing line dict."""
    mat = (ln.get("material") or "").split("/")[0].strip().upper()
    dn = ln.get("dn") or "DN?"
    if "PVC" in mat:
        return f"{dn}-PVC-U-PN10"
    g = re.search(r"SS\s?(\d{3}L?)", mat)
    grade = "SS" + (g.group(1) if g else "316")
    sch = (ln.get("schedule") or "SCH-5").upper()
    m = re.search(r"(\d+)", sch) if "SCH" in sch else None
    s = f"SCH{int(m.group(1)):02d}" if m else "SCH05"
    m2 = re.search(r"SCH-?(\d+)", mat)
    if m2:
        s = f"SCH{int(m2.group(1)):02d}"
    return f"{dn}-{grade}-{s}"


def _line(d, keys, flow, sch="SCH-5", mat="SS316L"):
    L = d.get("lines") or {}
    for k in keys:
        if k in L and L[k].get("dn"):
            x = dict(L[k])
            x.setdefault("flow", flow)
            return x
    try:
        import ro_sizing as rs
        p = rs.pick_pipe(flow, 2.0, sch)
        return dict(p, flow=round(flow, 2), material=mat, schedule=sch)
    except Exception:
        return dict(dn="DN?", flow=round(flow, 2), material=mat, schedule=sch)


class Reg:
    """Tag counters per prefix (WTT RO area series 301, 302 ...)."""

    def __init__(self, base=301):
        self.base = base
        self.n = {}
        self.items = []

    def __call__(self, prefix, note=""):
        k = self.n.get(prefix, self.base)
        self.n[prefix] = k + 1
        self.items.append((prefix, k, note))
        return str(k)

    def schedule(self):
        out = []
        for p, (_, desc) in TAGS.items():
            nums = [k for (q, k, _) in self.items if q == p]
            if nums:
                rng = f"{p}-{min(nums)}" + (f" to {max(nums)}" if len(nums) > 1 else "")
                out.append(dict(tag=rng, description=desc, qty=len(nums)))
        return out


def _dosing(d):
    """[(chemical, lph, point)] point = 'RO INLINE' | 'PERMEATE DOSING'."""
    out = []
    ct = ((d.get("process") or {}).get("costing_tool") or {}).get("ro_dosing_design") or {}
    for p in ct.get("pumps") or []:
        chem = str(p.get("chemical") or "").upper().replace("-98%", "").replace("98%", "").strip(" -") or "CHEMICAL"
        out.append((chem, float(p.get("design_flow_lph") or p.get("actual_dosing_pump_capacity_lph") or 5), "RO INLINE"))
    if not out:
        ds = (d.get("pumps") or {}).get("dosing") or {}
        if ds.get("acid_lph"):
            out.append(("HCL", float(ds["acid_lph"]), "RO INLINE"))
        if ds.get("antiscalant_lph"):
            out.append(("ANTISCALANT", float(ds["antiscalant_lph"]), "RO INLINE"))
    ds = (d.get("pumps") or {}).get("dosing") or {}
    if ds.get("caustic_lph") and not any("CAUSTIC" in c or "NAOH" in c for c, _, _ in out):
        out.append(("CAUSTIC", float(ds["caustic_lph"]), "PERMEATE DOSING"))
    return out[:5]


def build_spec(d, opts=None):
    opts = opts or {}
    T = Reg(int(opts.get("series") or 301))
    pr = d.get("process") or {}
    kld = (d.get("inputs") or {}).get("kld") or round((pr.get("permeate_m3h") or 0) * (pr.get("hours_per_day") or 20))
    feed = float(pr.get("feed_m3h") or 0)
    perm = float(pr.get("permeate_m3h") or 0)
    rej = float(pr.get("reject_m3h") or max(feed - perm, 0))
    hpp = (d.get("pumps") or {}).get("hpp") or {}
    hp_bar = float(pr.get("hpp_pressure_bar") or hpp.get("head_bar") or 12)
    mem = d.get("membranes") or {}
    size_in = mem.get("size_in") or 8
    stages = []
    for s in d.get("array") or []:
        stages.append(dict(stage=int(s.get("stage", len(stages) + 1)), vessels=int(s.get("vessels") or 1),
                           epv=int(s.get("elems_per_vessel") or 1), psi=int(s.get("psi") or 300),
                           feed=float(s.get("feed_m3h") or feed), perm=float(s.get("permeate_m3h") or 0),
                           conc=float(s.get("concentrate_m3h") or 0), bar=float(s.get("feed_pressure_bar") or hp_bar),
                           booster=bool(s.get("booster_pump"))))
    if not stages:
        stages = [dict(stage=1, vessels=1, epv=1, psi=300, feed=feed, perm=perm, conc=rej, bar=hp_bar, booster=False)]
    for s in stages:
        if not s["perm"]:
            s["perm"] = round(perm / len(stages), 2)
        if not s["conc"]:
            s["conc"] = round(s["feed"] - s["perm"], 2)
    hp_sch = "SCH-10" if hp_bar <= 25 else "SCH-40"
    lines = dict(
        suction=_line(d, ["ro_feed_pump_suction", "feed_before_hpp"], feed),
        feed=_line(d, ["feed_before_hpp", "ro_feed_pump_delivery", "cartridge_filter_in_out"], feed),
        hp=_line(d, ["feed_after_hpp", "hpp_delivery_stage1_feed"], feed, hp_sch),
        permeate=_line(d, ["common_permeate", "permeate"], perm, mat="SS316L"),
        reject=_line(d, ["final_reject", "reject"], rej, hp_sch),
        cip=_line(d, ["cip_feed"], max(feed, 1.0)),
    )
    for s in stages:
        n = s["stage"]
        if n > 1:
            lines[f"s{n}_feed"] = _line(d, [f"stage{n}_feed"], s["feed"], hp_sch)
        lines[f"s{n}_perm"] = _line(d, [f"stage{n}_permeate"], s["perm"], mat="SS316L")
    labels = {k: dict(code=line_code(v), q=round(float(v.get("flow") or 0), 2)) for k, v in lines.items()}
    for s in stages:                 # proposal line lists sometimes carry no flow for later stages
        for key, q in ((f"s{s['stage']}_feed", s["feed"]), (f"s{s['stage']}_perm", s["perm"])):
            if key in labels and not labels[key]["q"]:
                labels[key]["q"] = round(q, 2)
    dos = _dosing(d)
    fp = (d.get("pumps") or {}).get("feed_pump") or {}
    cip = d.get("cip") or {}
    boosters = {int(b.get("stage") or 0): b for b in (d.get("pumps") or {}).get("boosters") or []}
    spec = dict(
        kld=kld, feed=round(feed, 2), perm=round(perm, 2), reject=round(rej, 2), hp_bar=round(hp_bar, 1),
        recovery=pr.get("recovery_pct"), size_in=size_in, membrane=mem.get("model") or "",
        stages=stages, labels=labels, dosing=[dict(chem=c, lph=l, point=p) for c, l, p in dos],
        hpp=dict(model=hpp.get("model") or hpp.get("family") or "HPP", flow=round(float(hpp.get("flow_m3h") or feed), 2),
                 bar=round(float(hpp.get("head_bar") or hp_bar), 1), kw=hpp.get("motor_kw")),
        feed_pump=dict(model=fp.get("model") or fp.get("family") or "", flow=round(float(fp.get("flow_m3h") or feed), 1),
                       bar=float(fp.get("head_bar") or 3), standby=int(fp.get("standby") or 1)),
        boosters=boosters, cip_l=int(cip.get("tank_liters") or _nice(feed * 60, NICE_L)),
        customer=opts.get("customer") or d.get("client") or "", project=opts.get("project") or d.get("project") or "WTT-XXXX",
        title=opts.get("title") or f"{_fmt(kld)} KLD RO PLANT", drawn=opts.get("drawn") or "-",
        feed_from=opts.get("feed_from") or "RO FEED TANK", reject_to=opts.get("reject_to") or "RO REJECT TO RRO / ETP",
        perm_to=opts.get("perm_to") or "RO PERMEATE TO STORAGE TANK",
        dwgno=opts.get("dwgno"), sheet=opts.get("sheet"), subject=opts.get("subject") or "RO SYSTEM - P&ID",
    )
    spec["_reg"] = T
    return spec


def public_spec(spec):
    s = {k: v for k, v in spec.items() if not k.startswith("_")}
    s["boosters"] = {str(k): v for k, v in spec["boosters"].items()}
    return s


# ------------------------------------------------------------------ drawing
def _variant(vals):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(v) for v in vals])


LAYERS = {  # name: (color, lineweight 1/100 mm)
    "PID-FEED": (3, 30), "PID-REJECT": (1, 30), "PID-PERMEATE": (5, 30), "PID-CIP": (6, 25),
    "PID-DOSING": (8, 18), "PID-VALVE": (1, 13), "PID-INSTR": (6, 13), "PID-TEXT": (7, 9),
    "PID-LABEL": (1, 9), "PID-EQUIP": (7, 13), "PID-TABLE": (7, 9),
}


def draw_pid(spec, out_dir, name, log=None, live=True, step_delay=0.03):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    say = log or (lambda m: None)
    T = Reg(spec["_reg"].base)
    spec["_reg"] = T
    os.makedirs(out_dir, exist_ok=True)
    dwg = os.path.join(out_dir, name + ".dwg")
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
    doc = app.Documents.Open(dwg)
    ms = doc.ModelSpace
    say(f"BricsCAD: opened {os.path.basename(dwg)} (WTT P&ID template, RO90 250 KLD symbols)")
    for nm, (c, lw) in LAYERS.items():
        try:
            L = doc.Layers.Add(nm)
            L.Color = c
            L.Lineweight = lw
        except Exception:
            pass
    for lt in ("HIDDEN", "DASHED"):
        try:
            doc.Linetypes.Load(lt, "default.lin")
        except Exception:
            pass
    try:
        doc.ActiveLayer = doc.Layers.Item("PID-TEXT")
    except Exception:
        pass

    def front():
        try:
            doc.Activate()
            app.WindowState = 3
            app.ZoomExtents()
        except Exception:
            pass

    if live:
        front()

    def refresh():
        if live:
            try:
                app.Update()
            except Exception:
                pass
            if step_delay:
                time.sleep(step_delay)

    P = lambda x, y: _variant([x, y, 0.0])  # noqa: E731

    # ---------------------------------------------------------------- primitives
    def pl(pts, layer, closed=False, color=None, ltype=None, width=None):
        flat = []
        for x, y in pts:
            flat += [x, y]
        p = ms.AddLightWeightPolyline(_variant(flat))
        p.Closed = closed
        p.Layer = layer
        if color is not None:
            p.Color = color
        if ltype:
            try:
                p.Linetype = ltype
                p.LinetypeScale = 0.25
            except Exception:
                pass
        if width:
            p.ConstantWidth = width
        return p

    def ln(x0, y0, x1, y1, layer="PID-TEXT", color=None):
        e = ms.AddLine(P(x0, y0), P(x1, y1))
        e.Layer = layer
        if color is not None:
            e.Color = color
        return e

    def rect(x0, y0, x1, y1, layer="PID-EQUIP", color=None):
        return pl([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, True, color)

    ALIGN = dict(ml=9, mc=10, mr=11, bl=12, bc=13, br=14, tl=6, tc=7, tr=8)

    def tx(x, y, s, h=1.53, al="ml", layer="PID-TEXT", color=None, rot=0.0, style="JK"):
        t = ms.AddText(str(s), P(x, y), h)
        try:
            t.StyleName = style
        except Exception:
            pass
        if al != "bl":
            t.Alignment = ALIGN[al]
            t.TextAlignmentPoint = P(x, y)
        if rot:
            t.Rotation = math.radians(rot)
        t.Layer = layer
        if color is not None:
            t.Color = color
        return t

    def mt(x, y, w, s, h=1.53, attach=1, layer="PID-TEXT", color=None):
        m = ms.AddMText(P(x, y), w, s)
        m.Height = h
        m.AttachmentPoint = attach
        m.InsertionPoint = P(x, y)
        m.Layer = layer
        if color is not None:
            m.Color = color
        try:
            m.StyleName = "JK"
        except Exception:
            pass
        return m

    def boxed(x, y, lines_, h=1.53, al="mc", layer="PID-LABEL", color=1, pad=0.6, rot=0.0):
        """red boxed line label(s) like 'DN50-SS304-SCH05' / '(Q) : 18 M3 / hr'"""
        out = []
        for k, s in enumerate(lines_):
            yy = y - k * (h + 2.2 * pad + 0.6)
            t = tx(x, yy, s, h, al, layer, color, rot)
            try:
                a, b = t.GetBoundingBox()
                rect(a[0] - pad, a[1] - pad, b[0] + pad, b[1] + pad, layer, color)
            except Exception:
                pass
            out.append(t)
        return out

    def solid_tri(pts, layer, color=None):
        p = list(pts) + [pts[-1]]
        s = ms.AddSolid(P(*p[0]), P(*p[1]), P(*p[2]), P(*p[3]))
        s.Layer = layer
        if color is not None:
            s.Color = color
        return s

    def arrow(x, y, dirn, layer, color=None, s=1.6):
        dx, dy = {"r": (1, 0), "l": (-1, 0), "u": (0, 1), "d": (0, -1)}[dirn]
        px, py = -dy, dx
        tip = (x + dx * s / 2, y + dy * s / 2)
        b1 = (x - dx * s / 2 + px * s * 0.38, y - dy * s / 2 + py * s * 0.38)
        b2 = (x - dx * s / 2 - px * s * 0.38, y - dy * s / 2 - py * s * 0.38)
        solid_tri([tip, b1, b2], layer, color)

    def dot(x, y, layer, r=0.55):
        c = ms.AddCircle(P(x, y), r)
        c.Layer = layer
        try:
            h = ms.AddHatch(1, "SOLID", True)
            import pythoncom as pc
            import win32com.client as wc
            h.AppendOuterLoop(wc.VARIANT(pc.VT_ARRAY | pc.VT_DISPATCH, [c]))
            h.Layer = layer
            h.Evaluate()
        except Exception:
            pass

    def blk(nm, x, y, size, rot=0.0, attr=None, fit="max", layer="0", mirror=False):
        """library block scaled so its bbox (fit=max|w|h) = size, bbox centre at (x, y)"""
        try:
            r = ms.InsertBlock(P(0, 0), nm, 1.0, 1.0, 1.0, math.radians(rot))
        except Exception as ex:
            say(f"block {nm} missing: {str(ex)[:60]}")
            return None
        a, b = r.GetBoundingBox()
        w, h = b[0] - a[0], b[1] - a[1]
        ref = {"max": max(w, h), "w": w, "h": h}[fit] or 1.0
        k = size / ref
        r.XScaleFactor = -k if mirror else k
        r.YScaleFactor = k
        r.ZScaleFactor = k
        a, b = r.GetBoundingBox()
        r.Move(P((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), P(x, y))
        r.Layer = layer
        if attr is not None and r.HasAttributes:
            for at in r.GetAttributes():
                at.TextString = str(attr)
        a, b = r.GetBoundingBox()
        return r, (a[0], a[1], b[0], b[1])

    def balloon(prefix, num, x, y, size=5.0):
        nm = TAGS.get(prefix, (None, ""))[0]
        if nm and blk(nm, x, y, size, attr=num, layer="PID-INSTR"):
            return
        c = ms.AddCircle(P(x, y), size / 2)
        c.Layer = "PID-INSTR"
        ln(x - size / 2, y, x + size / 2, y, "PID-INSTR")
        tx(x, y + size * 0.22, prefix, size * 0.24, "mc", "PID-INSTR", 7)
        tx(x, y - size * 0.22, num, size * 0.24, "mc", "PID-INSTR", 7)

    def tag(prefix, x, y, up=True, dist=6.0, size=5.0, note=""):
        """allocate a tag number and draw its balloon with a leader"""
        num = T(prefix, note)
        by = y + dist if up else y - dist
        ln(x, y + (1.4 if up else -1.4), x, by - (size / 2 if up else -size / 2), "PID-INSTR")
        balloon(prefix, num, x, by, size)
        return num

    # valves drawn as WTT red bow-ties on the line (centre x, y)
    def valve(x, y, kind="ball", vertical=False, prefix="BV", tag_up=True, dn=None, size=1.0, note=""):
        w, hh = 2.1 * size, 1.25 * size
        pts1 = [(-w, hh), (-w, -hh), (0, 0)]
        pts2 = [(w, hh), (w, -hh), (0, 0)]
        rot = (lambda p: (x - p[1], y + p[0])) if vertical else (lambda p: (x + p[0], y + p[1]))
        if kind == "nrv":
            solid_tri([rot(p) for p in pts1], "PID-VALVE")
            pl([rot(p) for p in pts2], "PID-VALVE", True)
            pl([rot((w * 1.15, hh * 1.1)), rot((w * 1.15, -hh * 1.1))], "PID-VALVE")
        else:
            pl([rot(p) for p in pts1], "PID-VALVE", True)
            pl([rot(p) for p in pts2], "PID-VALVE", True)
        if kind == "ball":
            c = ms.AddCircle(P(x, y), 0.55 * size)
            c.Layer = "PID-VALVE"
        elif kind == "globe":
            dot(x, y, "PID-VALVE", 0.7 * size)
        elif kind == "butterfly":
            pl([rot((0, hh * 1.2)), rot((0, -hh * 1.2))], "PID-VALVE")
        elif kind == "solenoid":
            pl([rot((0, 0)), rot((0, hh + 1.2))], "PID-VALVE")
            x0, y0 = rot((0, hh + 2.3))
            rect(x0 - 1.1, y0 - 1.1, x0 + 1.1, y0 + 1.1, "PID-VALVE", 4)
            tx(x0, y0, "S", 1.2, "mc", "PID-VALVE", 4)
        if dn:
            if vertical:
                tx(x + 2.2, y, dn, 1.24, "ml", "PID-TEXT", 7, rot=90)
            elif tag_up or not prefix:
                tx(x, y - hh - 1.4, dn, 1.24, "tc", "PID-TEXT", 7)
            else:
                tx(x, y + hh + 1.4, dn, 1.24, "bc", "PID-TEXT", 7)
        num = None
        if prefix:
            if vertical:
                num = T(prefix, note)
                bx = x - 6.5 if tag_up else x + 6.5
                ln(x + (-1.6 if tag_up else 1.6), y, bx + (2.5 if tag_up else -2.5), y, "PID-INSTR")
                balloon(prefix, num, bx, y, 5.0)
            else:
                num = tag(prefix, x, y, up=tag_up, dist=6.0 if kind != "solenoid" else 8.5, note=note)
        return num

    def gauge(x, y, prefix="PT", rng="", up=True, valve_tag=True, left=False):
        """pressure tapping: DN8 isolation ball valve on a short stem + PT/PI balloon"""
        n = T(prefix)
        if left:
            ln(x, y, x - 7.5, y, "PID-INSTR")
            if valve_tag:
                valve(x - 3.6, y, "ball", prefix=None, size=0.7)
            balloon(prefix, n, x - 10.3, y, 5.6)
            if rng:
                tx(x - 13.6, y, rng, 1.24, "mr", "PID-TEXT", 7)
            return n
        s = 1 if up else -1
        ln(x, y, x, y + s * 7.5, "PID-INSTR")
        if valve_tag:
            valve(x, y + s * 3.6, "ball", vertical=True, prefix=None, size=0.7)
        balloon(prefix, n, x, y + s * 10.3, 5.6)
        if rng:
            tx(x, y + s * 13.9, rng, 1.24, "bc" if up else "tc", "PID-TEXT", 7)
        return n

    def lab(x, y, key, al="mc", rot=0.0, q=True):
        L_ = spec["labels"].get(key)
        if not L_:
            return
        rows = [L_["code"]] + ([f"(Q) : {_fmt(L_['q'])} M3 / hr"] if q else [])
        boxed(x, y, rows, 1.3, al, rot=rot)

    # ---------------------------------------------------------------- frame / title block
    for i in range(ms.Count):
        e = ms.Item(i)
        try:
            if e.ObjectName == "AcDbMText" and "WTT INTERNATIONAL" in e.TextString:
                e.Width = 70.0
        except Exception:
            pass
    today = datetime.date.today().strftime("%d-%m-%Y")
    dwgno = spec.get("dwgno") or f"{spec['project']}-PID-01"
    repl = {"1:1": "NTS", "WTT-DMR250-300": dwgno, "WTT-DMR 250": spec["project"], "SD": "-", "HA": "-", "DV": "-",
            "01 of 01": spec.get("sheet") or "01 of 01"}
    for i in range(ms.Count):
        e = ms.Item(i)
        try:
            if e.ObjectName == "AcDbText" and e.TextString in repl:
                e.TextString = repl[e.TextString]
        except Exception:
            pass
    tx(345.0, 34.6, today, 1.66, "mc", "PID-TEXT", 0)
    tx(341.5, 25.6, spec["drawn"], 1.66, "mc", "PID-TEXT", 0)
    tx(440.3, 27.3, "00", 1.66, "mc", "PID-TEXT", 0)
    tx(361.0, 67.2, spec["customer"] or "-", 1.73, "ml", "PID-TEXT", 0)
    tx(361.0, 58.4, spec.get("subject") or "RO SYSTEM - P&ID", 1.73, "ml", "PID-TEXT", 0)
    tx(361.0, 49.2, f"{spec['title']} - PIPING & INSTRUMENTATION DIAGRAM", 1.73, "ml", "PID-TEXT", 0)
    refresh()

    # ---------------------------------------------------------------- feed train (row B)
    YF = 262.0
    st = spec["stages"]
    say("feed tank, RO feed pump, flow meter, dosing points")
    rect(12, YF - 14, 40, YF + 18, "PID-EQUIP")
    rect(13.2, YF - 12.8, 38.8, YF + 16.8, "PID-EQUIP")
    tx(26, YF + 8, spec["feed_from"], 1.53, "mc")
    tx(26, YF + 3.5, f"T - {T.base}", 2.0, "mc")
    ln(13.2, YF + 12, 38.8, YF + 12, "PID-EQUIP", 5)
    x = 40.0
    pl([(x, YF), (x + 6, YF)], "PID-FEED")
    valve(x + 6, YF, "ball", dn=spec["labels"]["suction"]["code"].split("-")[0], tag_up=True)
    pl([(x + 8.1, YF), (x + 15, YF)], "PID-FEED")
    lab(x + 14, YF - 9, "suction")
    # feed pumps (duty + standby) on the Lowara side view
    px = x + 26
    r = blk("lOWARA 40-160-40- side view", px, YF + 2.5, 15.0, fit="w")
    tx(px, YF - 4.6, f"SMP-{T.base}", 1.53, "mc", color=7)
    fpd = spec["feed_pump"]
    tx(px, YF - 7.0, f"{_fmt(fpd['flow'])} M3/hr @ {_fmt(fpd['bar'])} bar", 1.24, "mc")
    pl([(x + 15, YF), (px - 7.5, YF)], "PID-FEED")
    if fpd.get("standby"):
        ys = YF - 22
        pl([(x + 11, YF), (x + 11, ys), (px - 7.5, ys)], "PID-FEED")
        blk("lOWARA 40-160-40- side view", px, ys + 2.5, 15.0, fit="w")
        tx(px, ys - 4.6, f"SMP-{T.base + 1} (STANDBY)", 1.53, "mc")
        pl([(px + 7.5, ys), (px + 13, ys), (px + 13, YF)], "PID-FEED")
        dot(x + 11, YF, "PID-FEED")
        dot(px + 13, YF, "PID-FEED")
    x = px + 7.5
    pl([(x, YF), (x + 4, YF)], "PID-FEED")
    valve(x + 9, YF, "nrv", prefix="NRV", dn=spec["labels"]["feed"]["code"].split("-")[0])
    pl([(x + 4, YF), (x + 22, YF)], "PID-FEED")
    valve(x + 17, YF, "ball", prefix="BV")
    x += 22
    # feed EMFM
    q = spec["feed"]
    x_emfm = x + 5
    blk("EMFM DN100 PN10 Elevation View", x + 5, YF, 8.0, fit="w")
    n = T("EMFM")
    blk("EMFM556", x + 5, YF + 12, 7.5, attr=n, layer="PID-INSTR")
    ln(x + 5, YF + 3, x + 5, YF + 8.3, "PID-INSTR")
    tx(x + 10.5, YF + 12, f"0-{_fmt(_nice(q * 1.25, NICE_Q))} M3/hr", 1.8, "ml")
    x += 10
    pl([(x, YF), (x + 4, YF)], "PID-FEED")
    x += 4
    refresh()
    # dosing injection points (hose arrows from below like the reference)
    inl = [dz for dz in spec["dosing"] if dz["point"] == "RO INLINE"]
    for dz in inl:
        pl([(x, YF), (x + 9, YF)], "PID-FEED")
        ln(x + 4.5, YF - 2.0, x + 4.5, YF - 24, "PID-DOSING")
        arrow(x + 4.5, YF - 1.6, "u", "PID-DOSING", 7, 1.8)
        tx(x + 3.3, YF - 23.5, f"6MM HOSE-LDPE  {_fmt(dz['lph'])} LPH  {dz['chem']}", 1.1, "ml", rot=90)
        x += 9
    lab(x_emfm - 4, YF - 9, "feed")
    pl([(x, YF), (x + 6, YF)], "PID-FEED")
    gauge(x + 3, YF, "PT", "0-6 bar")
    x += 6
    # cartridge filter
    pl([(x, YF), (x + 3, YF)], "PID-FEED")
    blk("Clipboard9098", x + 8, YF + 1.5, 21.0, fit="h")
    tx(x + 8, YF - 11.5, f"CF-{T.base}", 1.53, "mc")
    tx(x + 8, YF - 13.8, f"(Q) : {_fmt(q)} M3 / hr", 1.24, "mc")
    x += 13
    pl([(x, YF), (x + 8, YF)], "PID-FEED")
    gauge(x + 4, YF, "PT", "0-6 bar")
    valve(x + 6.5, YF, "solenoid", prefix="SBV", tag_up=False, note="low pressure trip")
    x += 8
    refresh()
    # HPP
    say(f"high pressure pump {spec['hpp']['model']}  {spec['hpp']['flow']} m3/h @ {spec['hpp']['bar']} bar")
    hx = x + 9
    pl([(x, YF), (hx - 3.6, YF)], "PID-FEED")
    blk("HPP", hx, YF + 6.5, 19.0, fit="h")
    tx(hx, YF - 5.2, f"HPP-{T.base}", 1.8, "mc")
    tx(hx, YF - 7.8, f"@{_fmt(spec['hpp']['bar'])} bar  VFD", 1.24, "mc")
    rect(hx - 3.2, YF - 12.2, hx + 3.2, YF - 9.6, "PID-EQUIP", 1)
    tx(hx, YF - 10.9, "VFD", 1.24, "mc", color=1)
    x = hx + 3.6
    pl([(x, YF), (x + 22, YF)], "PID-FEED")
    valve(x + 5, YF, "nrv", prefix="NRV", dn=spec["labels"]["hp"]["code"].split("-")[0])
    gauge(x + 12, YF, "PT", f"0-{_nice(spec['hp_bar'] * 1.6, NICE_BAR)} bar")
    valve(x + 18, YF, "butterfly", prefix="BFV")
    x += 22
    XT = x + 4                       # HP feed turns down here
    pl([(x, YF), (XT, YF), (XT, 240.0)], "PID-FEED")
    lab(XT + 2.5, YF - 2, "hp", "ml")
    refresh()

    # ---------------------------------------------------------------- membrane array
    say(f"pressure vessel array: {', '.join(str(s['vessels']) for s in st)} vessels per stage")
    XH, XV0, XV1, XC = 104.0, 116.0, 176.0, 186.0      # feed header, vessel ends, concentrate collector
    XRM, XPC = 210.0, 244.0                              # rotameter column, permeate collector
    Y0, Y1 = 236.0, 104.0
    band = (Y0 - Y1) / len(st)
    pl([(XT, 240.0), (XH, 240.0), (XH, Y0 - 4)], "PID-FEED")
    arrow((XT + XH) / 2, 240.0, "l", "PID-FEED", 3)
    perm_ys = []
    prev_out = None
    for i, s in enumerate(st):
        top = Y0 - i * band
        nv = min(s["vessels"], 2)
        rows = [top - band * 0.42 - k * 8.0 for k in range(nv)]
        if nv == 2:
            rows = [top - band * 0.33, top - band * 0.33 - 8.0]
        lbl = f'{spec["size_in"]}" {s["epv"]} ELEMENT VESSEL {s["vessels"]} NOS'
        tx(XH - 4, rows[0] - 1.6, lbl, 1.53, "mr")
        tx(XH - 4, rows[0] - 4.2, f"{s['psi']} PSI  STAGE {s['stage']}", 1.53, "mr")
        letters = [chr(65 + k) for k in range(s["vessels"])]
        for k, yv in enumerate(rows):
            blk("PV1SA", (XV0 + XV1) / 2, yv, XV1 - XV0, fit="w")
            nm_ = f"PV {s['stage']}S {letters[k]}" if s["vessels"] <= 2 else (f"PV {s['stage']}S A-{letters[-1]}" if k == 0 else "")
            if nm_:
                tx((XV0 + XV1) / 2, yv, nm_, 1.53, "mc")
            pl([(XH, yv), (XV0, yv)], "PID-FEED")
            arrow(XV0 - 2.5, yv, "r", "PID-FEED", 3, 1.4)
            pl([(XV1, yv - 1.4), (XC, yv - 1.4)], "PID-REJECT")
            pl([(XV1, yv + 1.4), (XV1 + 3, yv + 1.4), (XV1 + 3, yv + 3.2)], "PID-PERMEATE")
        # feed header for this stage
        pl([(XH, top - 2), (XH, rows[-1])], "PID-FEED")
        gauge(XH, top - 4.5, "PT", f"0-{_nice(s['bar'] * 1.6, NICE_BAR)} bar", left=True)
        # concentrate collector
        pl([(XC, rows[0] - 1.4), (XC, rows[-1] - 1.4)], "PID-REJECT")
        # stage permeate: right end -> rotameter -> permeate collector
        yp = rows[0] + 3.2
        pl([(XV1 + 3, yp), (XRM - 7, yp)], "PID-PERMEATE")
        blk("Clipboard27718", XRM, yp, 13.0, fit="w")
        rmn = T("RM")
        tx(XRM, yp - 4.2, f"RM {rmn}", 1.24, "mc", color=3)
        tx(XRM, yp + 4.2, f"0-{_fmt(_nice(s['perm'] * 1.25, NICE_Q))} M3/hr", 1.24, "mc")
        pl([(XRM + 6.5, yp), (XPC, yp)], "PID-PERMEATE")
        dot(XPC, yp, "PID-PERMEATE")
        perm_ys.append(yp)
        lab((XRM + 6.5 + XPC) / 2 + 1, yp + 3.6, f"s{s['stage']}_perm", q=False)
        if i == 0:
            lab(XH - 2, (240 + top) / 2 + 2, "hp", "mr", q=False)
        refresh()
        # concentrate to next stage (or to reject)
        if i < len(st) - 1:
            nxt_top = Y0 - (i + 1) * band
            yi = nxt_top - 1.0
            boost = st[i + 1]["booster"]
            pl([(XC, rows[-1] - 1.4), (XC, yi), (XH, yi), (XH, nxt_top - 2)], "PID-FEED" if boost else "PID-REJECT")
            arrow(XC - 6, yi, "l", "PID-FEED" if boost else "PID-REJECT", 3 if boost else 1, 1.4)
            if boost:
                bx = XH + 16
                blk("HPP", bx, yi + 5.0, 10.0, fit="h")
                bdat = spec["boosters"].get(st[i + 1]["stage"], {})
                tx(bx + 3.2, yi + 7.5, f"BP-{T.base + i}", 1.3, "ml")
                tx(bx + 3.2, yi + 5.2, f"{bdat.get('model') or bdat.get('family') or ''} @{_fmt(st[i + 1]['bar'])} bar", 1.1, "ml")
                valve(bx + 9, yi, "nrv", prefix=None, size=0.8)
            lab(XC - 24, yi + 6.0, f"s{st[i + 1]['stage']}_feed", q=True)
        prev_out = rows[-1] - 1.4
    # permeate collector up to the top header
    YT = 306.0
    pl([(XPC, min(perm_ys)), (XPC, YT)], "PID-PERMEATE")
    refresh()

    # ---------------------------------------------------------------- permeate header (row A)
    say("permeate header, EMFM, pH / conductivity, CIP tank")
    pl([(XPC, YT), (330.0, YT)], "PID-PERMEATE")
    arrow(XPC + 4, YT, "r", "PID-PERMEATE", 5)
    gauge(XPC + 9, YT, "PT", "0-6 bar", up=False)
    valve(XPC + 18, YT, "nrv", prefix="NRV", tag_up=False, dn=spec["labels"]["permeate"]["code"].split("-")[0])
    n = T("CS")
    balloon("CS", n, XPC + 27, YT - 9, 5.6)
    ln(XPC + 27, YT, XPC + 27, YT - 6.2, "PID-INSTR")
    n = T("pH")
    blk("PH", XPC + 35, YT - 9, 5.6, attr=n, layer="PID-INSTR")
    ln(XPC + 35, YT, XPC + 35, YT - 6.2, "PID-INSTR")
    blk("EMFM DN100 PN10 Elevation View", XPC + 48, YT, 8.0, fit="w")
    n = T("EMFM")
    blk("EMFM556", XPC + 48, YT - 11, 7.5, attr=n, layer="PID-INSTR")
    ln(XPC + 48, YT - 3, XPC + 48, YT - 7.3, "PID-INSTR")
    tx(XPC + 48, YT - 16.5, f"0-{_fmt(_nice(spec['perm'] * 1.25, NICE_Q))} M3/hr", 1.53, "mc")
    valve(XPC + 60, YT, "solenoid", prefix="SBV", tag_up=False, note="permeate to storage")
    lab(XPC + 40, YT + 4.8, "permeate", "mc")
    caustic = [dz for dz in spec["dosing"] if dz["point"] != "RO INLINE"]
    for k, dz in enumerate(caustic):
        xi = XPC + 68 + k * 6
        ln(xi, YT + 1.8, xi, YT + 9, "PID-DOSING")
        arrow(xi, YT + 1.6, "d", "PID-DOSING", 7, 1.6)
        tx(xi + 1.0, YT + 8.2, f"{dz['chem']} {_fmt(dz['lph'])} LPH", 1.1, "ml")
    rect(300.0, YT - 18, 333.0, YT - 8, "PID-EQUIP")
    mt(316.5, YT - 13, 31.0, spec["perm_to"], 1.8, 5)
    pl([(330.0, YT), (330.0, YT - 8)], "PID-PERMEATE")
    arrow(330.0, YT - 6, "d", "PID-PERMEATE", 5)
    refresh()

    # ---------------------------------------------------------------- CIP tank + pump (top middle, above the feed train)
    CX, cy = 150.0, 300.0
    blk("cip tank 1200lit", CX, cy, 15.0, fit="h", layer="PID-EQUIP")
    tx(CX - 9.0, cy + 4.5, f"TK-CIP-{T.base}", 1.53, "mr")
    tx(CX - 9.0, cy + 2.0, f"Capacity - {spec['cip_l']} lit", 1.24, "mr")
    tx(CX - 9.0, cy - 0.3, "LDPE TANK", 1.24, "mr")
    # permeate flush / CIP make-up: permeate header -> along the top -> tank top
    yt2 = 314.0
    pl([(XPC, YT), (XPC, yt2), (CX + 2.5, yt2), (CX + 2.5, cy + 8)], "PID-CIP")
    dot(XPC, YT, "PID-PERMEATE")
    arrow(CX + 2.5, cy + 9.2, "d", "PID-CIP", None)
    valve(XPC - 20, yt2, "solenoid", prefix="SBV", tag_up=False, note="permeate flush")
    tx((CX + XPC) / 2 - 8, yt2 + 1.4, "RO PERMEATE FLUSHING / CIP MAKE-UP", 1.24, "bc", color=6)
    # CIP return from reject into the tank side
    pl([(CX - 26, cy - 3), (CX - 7.6, cy - 3)], "PID-CIP")
    arrow(CX - 8.6, cy - 3, "r", "PID-CIP", None)
    tx(CX - 27, cy - 3, "CIP RETURN FROM REJECT", 1.1, "mr", color=6)
    # CIP pump + bag filter: tank bottom -> pump -> bag filter -> down into the HP corner at XT
    yc = 286.0
    pl([(CX, cy - 7.5), (CX, yc), (CX + 6, yc)], "PID-CIP")
    valve(CX + 4, yc, "ball", prefix="BV", tag_up=False)
    blk("lOWARA 40-160-40- side view", CX + 15, yc + 2.5, 12.0, fit="w")
    tx(CX + 15, yc - 3.8, f"SMP-{T.base + 2} CIP PUMP", 1.24, "tc")
    pl([(CX + 21, yc), (CX + 29, yc)], "PID-CIP")
    blk("Clipboard13287", CX + 33, yc + 2.0, 13.0, fit="h")
    tx(CX + 37, yc - 4.0, f"BF-{T.base}", 1.24, "ml")
    pl([(CX + 37, yc), (XT, yc), (XT, YF)], "PID-CIP")
    dot(XT, YF, "PID-FEED")
    valve(XT, YF + 13, "solenoid", vertical=True, prefix="SBV", tag_up=False, note="CIP supply")
    lab((CX + 37 + XT) / 2 + 2, yc + 4.5, "cip", "mc", q=False)
    refresh()

    # ---------------------------------------------------------------- reject line
    say("reject: globe valve, flow meter, outlet")
    YR = 92.0
    pl([(XC, prev_out), (XC, YR), (300.0, YR)], "PID-REJECT")
    gauge(XC + 8, YR, "PT", f"0-{_nice(spec['hp_bar'] * 1.6, NICE_BAR)} bar")
    valve(XC + 18, YR, "globe", prefix="GLV", dn=spec["labels"]["reject"]["code"].split("-")[0], note="reject throttling")
    valve(XC + 27, YR, "solenoid", prefix="SBV", tag_up=False, note="flush")
    blk("EMFM DN100 PN10 Elevation View", XC + 38, YR, 7.0, fit="w")
    n = T("EMFM")
    blk("EMFM556", XC + 38, YR + 10.5, 7.0, attr=n, layer="PID-INSTR")
    ln(XC + 38, YR + 2.6, XC + 38, YR + 7, "PID-INSTR")
    tx(XC + 43, YR + 10.5, f"0-{_fmt(_nice(spec['reject'] * 1.25, NICE_Q))} M3/hr", 1.53, "ml")
    lab(XC + 64, YR - 4.5, "reject", "mc")
    arrow(XC + 52, YR, "r", "PID-REJECT", 1)
    # CIP return branch (off-page to the CIP tank)
    xb = XC + 92
    pl([(xb, YR), (xb, YR + 16)], "PID-CIP")
    dot(xb, YR, "PID-REJECT")
    valve(xb, YR + 7, "solenoid", vertical=True, prefix="SBV", tag_up=True, note="CIP return")
    boxed(xb, YR + 19, ["TO CIP TANK"], 1.24, "mc", color=6)
    rect(300.0, YR - 6, 333.0, YR + 6, "PID-EQUIP")
    mt(316.5, YR, 31.0, spec["reject_to"], 1.8, 5)
    refresh()

    # ---------------------------------------------------------------- dosing strip (row G-H)
    say("dosing system: tanks, level switches, strainers, dosing pumps")
    dz_all = spec["dosing"]
    W = min(64.0, 318.0 / max(len(dz_all), 1))
    for k, dz in enumerate(dz_all):
        x0 = 10.0 + k * W
        vol = _nice(dz["lph"] * 16, NICE_L)
        rect(x0, 8.0, x0 + 24, 20.0, "PID-EQUIP")
        mt(x0 + 12, 14.0, 23.0, f"{vol} LIT LDPE TANK\\P{dz['chem']}", 1.3, 5)
        n = T("LS")
        blk("LS", x0 + 4, 26.0, 5.0, attr=n, layer="PID-INSTR")
        ln(x0 + 4, 20.0, x0 + 4, 23.5, "PID-INSTR")
        # outlet: BV -> YS -> dosing pump -> BPV -> up
        pl([(x0 + 24, 11.0), (x0 + 44, 11.0), (x0 + 44, 22.0)], "PID-DOSING")
        valve(x0 + 28, 11.0, "ball", prefix=None, size=0.8)
        tx(x0 + 28, 8.3, "DN15", 1.1, "tc")
        blk("Clipboard24842", x0 + 36, 11.6, 6.0, fit="w")
        n = T("YS")
        blk("YS", x0 + 36, 4.8, 4.2, attr=n, layer="PID-INSTR")
        blk("Clipboard18292", x0 + 44, 26.0, 9.0, fit="w")
        dp = T("DP") if False else None
        tx(x0 + 49.5, 30.5, f"DP-{T.base + k}", 1.53, "ml", color=7)
        tx(x0 + 49.5, 27.6, "AUTO", 1.1, "ml")
        tx(x0 + 49.5, 24.6, f"Q={_fmt(dz['lph'])}LPH", 1.3, "ml")
        tx(x0 + 49.5, 22.2, dz["chem"], 1.1, "ml")
        pl([(x0 + 44, 30.0), (x0 + 44, 50.0)], "PID-DOSING")
        n = T("BPV")
        blk("BPV", x0 + 39, 40.0, 5.0, attr=n, layer="PID-INSTR")
        valve(x0 + 44, 40.0, "nrv", vertical=True, prefix=None, size=0.7)
        tx(x0 + 45.5, 45.0, "6MM", 1.1, "ml", rot=90)
        boxed(x0 + 44, 53.0, [dz["point"]], 1.4, "mc", "PID-TEXT", 7)
        arrow(x0 + 44, 49.2, "u", "PID-DOSING", 7, 1.4)
        refresh()

    # ---------------------------------------------------------------- right panel: legend + schedules
    say("legend, valve / instrument schedule, equipment list")
    X0p, X1p = 338.0, 452.0
    yy = 318.0
    rect(X0p, 78.0, X1p, yy, "PID-TABLE")
    tx((X0p + X1p) / 2, yy - 2.6, "EQUIPMENT SYMBOLS", 1.6, "mc", color=5)
    ln(X0p, yy - 4.6, X1p, yy - 4.6, "PID-TABLE")
    legend = [("v:ball", "BALL VALVE"), ("v:nrv", "NON RETURN VALVE"), ("v:globe", "GLOBE VALVE"), ("v:butterfly", "BUTTERFLY VALVE"),
              ("v:solenoid", "SOLENOID VALVE"), ("b:Clipboard24842", "Y - STRAINER"), ("b:HPP", "HIGH PRESSURE PUMP"),
              ("b:lOWARA 40-160-40- side view", "CENTRIFUGAL PUMP"), ("b:Clipboard18292", "DOSING PUMP"),
              ("b:Clipboard9098", "CARTRIDGE FILTER"), ("b:Clipboard13287", "BAG FILTER"), ("b:PV1SA", "PRESSURE VESSEL"),
              ("b:EMFM DN100 PN10 Elevation View", "ELECTROMAGNETIC FLOW METER"), ("b:Clipboard27718", "ROTAMETER"),
              ("b:cip tank 1200lit", "CIP TANK"), ("i:PT", "PRESSURE TRANSMITTER"), ("i:pH", "pH METER"), ("i:LS", "LEVEL SWITCH")]
    cw = (X1p - X0p) / 2
    rh = 6.6
    for k, (sym, text_) in enumerate(legend):
        c, r_ = k % 2, k // 2
        cx0 = X0p + c * cw
        cyy = yy - 8.5 - r_ * rh
        kind, nm_ = sym.split(":", 1)
        if kind == "v":
            valve(cx0 + 6, cyy, nm_, prefix=None, size=0.8)
        elif kind == "i":
            balloon(nm_, "", cx0 + 6, cyy, 4.6)
        else:
            blk(nm_, cx0 + 6, cyy, 8.0 if nm_ not in ("PV1SA",) else 9.5, fit="max")
        tx(cx0 + 12.5, cyy, text_, 1.1, "ml")
    ytab = yy - 8.5 - ((len(legend) + 1) // 2) * rh - 1.0
    ln(X0p, ytab, X1p, ytab, "PID-TABLE")
    refresh()

    def table(y_top, title, cols, rows_):
        """cols [(header, width)], rows list of tuples"""
        h_ = 2.9
        tx((X0p + X1p) / 2, y_top - 2.0, title, 1.5, "mc", color=5)
        y_ = y_top - 3.8
        ln(X0p, y_, X1p, y_, "PID-TABLE")
        xs = [X0p]
        for _, w_ in cols:
            xs.append(xs[-1] + w_)
        for j, (hd, _) in enumerate(cols):
            tx((xs[j] + xs[j + 1]) / 2, y_ - h_ / 2, hd, 0.95, "mc", color=1)
        y_ -= h_
        ln(X0p, y_, X1p, y_, "PID-TABLE")
        for rw in rows_:
            for j, v in enumerate(rw):
                s_ = str(v)
                wmax = xs[j + 1] - xs[j] - 0.8
                hh_ = min(0.95, wmax / max(len(s_) * 0.62, 1))
                tx((xs[j] + xs[j + 1]) / 2, y_ - h_ / 2, s_, hh_, "mc")
            y_ -= h_
            ln(X0p, y_, X1p, y_, "PID-TABLE")
        for xv in xs[1:-1]:
            ln(xv, y_top - 3.8, xv, y_, "PID-TABLE")
        return y_

    # equipment list
    eq = []
    eq.append((f"SMP-{T.base}/{T.base + 1}", "RO FEED PUMP (1W+1S)", "SS304", 2, f"{_fmt(spec['feed_pump']['flow'])}m3/hr @{_fmt(spec['feed_pump']['bar'])}bar"))
    eq.append((f"CF-{T.base}", "CARTRIDGE FILTER 5 MICRON", "SS304", 1, f"{_fmt(spec['feed'])} m3/hr"))
    eq.append((f"HPP-{T.base}", "HIGH PRESSURE PUMP WITH VFD", "SS316", 1, f"{_fmt(spec['hpp']['flow'])}m3/hr @{_fmt(spec['hpp']['bar'])}bar"))
    for i, s in enumerate(st):
        if s["booster"]:
            b = spec["boosters"].get(s["stage"], {})
            eq.append((f"BP-{T.base + i - 1}", f"BOOSTER PUMP STAGE {s['stage']}", "SS316", 1, f"{_fmt(b.get('flow_m3h') or s['feed'])}m3/hr"))
    for s in st:
        eq.append((f"PV-{s['stage']}S", f'PRESSURE VESSEL {spec["size_in"]}" STAGE {s["stage"]}', "FRP", s["vessels"], f"{s['psi']} PSI {s['epv']} ELEMENT"))
    nmem = sum(s["vessels"] * s["epv"] for s in st)
    eq.append(("-", f"RO MEMBRANE {spec['membrane']}".strip(), "-", nmem, f'{spec["size_in"]}" ELEMENT'))
    for k, dz in enumerate(spec["dosing"]):
        eq.append((f"DP-{T.base + k}", f"{dz['chem']} DOSING PUMP", "PP", 1, f"{_fmt(dz['lph'])} LPH"))
    eq.append((f"SMP-{T.base + 2}", "CIP PUMP", "SS304", 1, f"{_fmt(spec['labels']['cip']['q'])} m3/hr"))
    eq.append((f"BF-{T.base}", "BAG FILTER", "SS304", 1, f"{_fmt(spec['labels']['cip']['q'])} m3/hr"))
    eq.append((f"TK-CIP-{T.base}", "RO CIP TANK", "LDPE", 1, f"{spec['cip_l']} LIT"))
    y_e = table(ytab, "EQUIPMENT LIST", [("S.NO", 7), ("TAG", 18), ("DESCRIPTION", 40), ("MOC", 10), ("QTY", 8), ("CAPACITY", 31)],
                [(f"{k + 1:02d}", *r_) for k, r_ in enumerate(eq)])
    refresh()
    sch = T.schedule()
    sch = [dict(tag=f"DP-{T.base} to {T.base + len(spec['dosing']) - 1}" if len(spec['dosing']) > 1 else f"DP-{T.base}",
                description="DOSING PUMP", qty=len(spec["dosing"]))] + sch if spec["dosing"] else sch
    y_s = table(y_e - 1.0, "VALVE & INSTRUMENT SCHEDULE", [("S.NO", 7), ("TAG NO", 30), ("DESCRIPTION", 63), ("QTY", 14)],
                [(f"{k + 1:02d}", r_["tag"], r_["description"], r_["qty"]) for k, r_ in enumerate(sch)])
    if y_s < 78:
        say(f"note: schedules run {78 - y_s:.0f} units below the panel")
    # notes
    tx(14.0, 72.0, "NOTE : ALL VALVE / INSTRUMENT TAGS IN 3xx SERIES (RO SYSTEM). LINE SIZES FROM RO SIZING; VERIFY WITH IMSDESIGN PROJECTION.", 1.1, "ml")
    tx(14.0, 69.6, f"FEED {_fmt(spec['feed'])} m3/hr, PERMEATE {_fmt(spec['perm'])} m3/hr, REJECT {_fmt(spec['reject'])} m3/hr"
       + (f", RECOVERY {_fmt(spec['recovery'])} %" if spec.get("recovery") else ""), 1.1, "ml")
    refresh()
    try:
        app.ZoomExtents()
    except Exception:
        pass
    doc.Save()
    say(f"saved {os.path.basename(dwg)}  ({len(T.items)} tagged valves / instruments)")
    pdf = os.path.join(out_dir, name + ".pdf")
    png = os.path.join(out_dir, name + ".png")
    from civil_ga_sheet import export_pdf_png
    ok = export_pdf_png(app, doc, pdf, png, say)
    if live:
        front()
    else:
        doc.Close(True)
    return dict(dwg=dwg, pdf=pdf if ok else None, png=png if ok else None, schedule=sch, equipment=eq,
                tags=len(T.items), drawing_no=dwgno)


if __name__ == "__main__":
    import argparse
    import json
    import sys
    sys.path.insert(0, HERE)
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", help="design json (ro_sizing / costing tool)")
    ap.add_argument("--kld", type=float)
    ap.add_argument("--tds", type=float, default=2000)
    ap.add_argument("--feed", default="brackish")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="RO_PID")
    a = ap.parse_args()
    if a.design:
        d = json.load(open(a.design, encoding="utf-8"))
    else:
        import ro_sizing as rs
        d = rs.design(dict(kld=a.kld, tds=a.tds, feed=a.feed))
    sp = build_spec(d)
    r = draw_pid(sp, a.out, a.name, log=print)
    print(json.dumps({k: v for k, v in r.items() if k in ("dwg", "pdf", "png", "tags")}, indent=1))
