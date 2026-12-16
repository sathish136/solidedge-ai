"""WTT tentative general layout sheet in Gopikrishnan's style (BricsCAD DWG).

Template `templates/wtt_ga_template.dwg` = his WTT-1274 drawing: BORDER block (A3 frame 420 x 297 with
the WTT title block and logo), "Number Balloon" block (attribute NUMBER), JK dimension style, layers
RCC Wall / Wall / hatch2 / Hidden Wall / Platform / BRICK WALL / EQUIPMENT / text c / T TEXT / FUTURE,
hatch patterns SOLID, CONCRETE2, ANGLE, ANSI31, ANSI37 (AddHatch pattern type 1 = predefined).

Graphic grammar copied from his sheets (WTT-1274 600 KLD, WTT-1260 1500 KLD, WTT-1278 300 KLD):
- light-grey solid wall bands (SOLID on hatch2) with the tank cells as holes, black cell outlines,
  magenta ETP outline;
- concrete-hatched slabs (CONCRETE2, transparency 70) around the biological tanks and over the RO
  group (filtration / pump rooms) and the distribution tank (with its 1.84 m opening); biological tank
  outlines in yellow; blower + electrical room as a brick-walled room (ANGLE) with vertical blue labels;
- road strip (grey ANSI31, bold blue "Road" x3) between the ETP and the orange-hatched evaporator area
  with a boxed "Evaporator Area" label;
- blue JK dimensions: ETP width on top, height left and right, evaporator width on top;
- green "Effluent Inlet Flow / Q m3/day" text and arrow at the screener;
- number balloons (block) in every tank, plus name and clear size where the cell is big enough;
- notched cells (tanks cut into the biological tanks' corners) drawn as their real outline, screener
  channel outlined inside the lifting sump;
- information band: schedule grid S.no | Tank Description | Water Volume in up to 3 groups, notes,
  red TENTATIVE, title block fields filled.
Sheet units are A3 millimetres; the BORDER block is inserted at the origin with scale S (metres per mm).
"""
import datetime
import itertools
import math
import os
import re
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "templates", "wtt_ga_template.dwg")
# equipment blocks taken from the proposal drawings on Z:\GOPIKRISHNAN\PROPOSAL DRAWINGS (WTT-0839 Eakta, WTT-0906
# Tajpur, WTT-0961 Wazir GAs, user 2026-11-17); block -> metres per drawing unit (true size, never enlarged)
EQLIB = os.path.join(os.path.dirname(HERE), "templates", "civil_equipment_lib.dwg")
# WTT pump + diffuser blocks taken as drawn from the EAKTA WTT-0839 layout (own layers wORKING / sTANDBY / AIR LINES)
PUMPLIB = os.path.join(os.path.dirname(HERE), "templates", "civil_pump_lib.dwg")
SKIDLIB = os.path.join(os.path.dirname(HERE), "templates", "civil_skid_lib.dwg")
EQ_UNIT = {"RO": 1.0, "CIP": 1.0, "ds": 0.001, "PAC Tank": 1.0, "DG-2mld": 0.001, "MBR3": 1.0, "SCR": 50.0,
           "Screw Press": 1.0, "polyunit": 1.0, "sintex water tank pl": 0.08, "BB2": 1.0, "scrf1": 50.0}
ROAD_W = 6.0
# schedule grid (sheet mm): column boundaries per group, row band
GROUPS = [(3.3, 13.0, 61.0, 82.0), (82.0, 92.0, 150.0, 170.0), (170.0, 180.0, 236.0, 252.0)]
SCHED_TOP, SCHED_BOT = 69.3, 3.3
# title block value positions (sheet mm) and text heights, from WTT-1274
TB = dict(name=(345.1, 65.1, 1.6), industry=(346.6, 57.4, 1.94), nationality=(406.2, 56.6, 1.69), desc=(371.1, 48.3, 1.94),
          date=(336.9, 42.9, 1.69), projno=(404.1, 42.9, 1.69), scale=(340.1, 37.2, 1.5), format=(358.3, 37.1, 1.69),
          sheet=(368.2, 37.0, 1.69), dwgno=(383.2, 37.0, 1.94), drawn=(340.9, 31.9, 1.94), checked=(340.9, 26.1, 1.94),
          approved=(341.1, 20.4, 1.94), rev=(341.4, 14.7, 1.94))


def _variant(vals):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(v) for v in vals])


def _objs(objs):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, list(objs))


def rev_no(plan):
    """drawing revision from the Civil option rev ("2" -> "02"), default 00"""
    r_ = str((plan.get("options") or {}).get("rev") or "").strip().upper().lstrip("R").strip()
    return f"{int(r_):02d}" if r_.isdigit() else (r_ or "00")


TITLE_X0 = 320.0                     # left edge of the BORDER block's title block (sheet mm)
INL_H = 2.9                          # inlet text height (sheet mm)


SMALL_W = 4.5                        # tanks narrower than this get their pump label under the pumps (plan m)
CIP_W, CIP_H = 2.16, 3.12            # WTT CIP skid block as drawn (plan m), upright
DOSE_GAP = 0.25                      # between the dosing tank set and the single dosing tank (user 2026-11-24 sample)


def notch_boxes(r):
    """plan boxes (x0, y0, x1, y1) of a cell's corner notches (parts cut out of it for other tanks)"""
    out = []
    for cn_, (nw_, nh_) in (r.get("notches") or {}).items():
        x0 = r["x"] if cn_ in ("bl", "tl") else r["x"] + r["w"] - nw_
        y0 = r["y"] if cn_ in ("bl", "br") else r["y"] + r["h"] - nh_
        out.append((x0, y0, x0 + nw_, y0 + nh_))
    return out


def scr_inset(L):
    """screener start from the trench's inlet wall (plan m): the green inlet arrow sits in this gap, the screener
    after it (user's reference 2026-11-18: about 1/8 of the trench length)"""
    return min(0.6, L * 0.13)


def cell_outline(r, d=0.0):
    """Clear outline of a layout cell (plan metres), with the corner notches cut for nested tanks
    (`notches` {corner: [w, h]}, corners bl / br / tr / tl), optionally inset by d; counter-clockwise."""
    x0, y0, x1, y1 = r["x"] + d, r["y"] + d, r["x"] + r["w"] - d, r["y"] + r["h"] - d
    n = r.get("notches") or {}
    pts = []
    if n.get("bl"):
        w, h = n["bl"]
        pts += [(x0, y0 + h), (x0 + w, y0 + h), (x0 + w, y0)]
    else:
        pts.append((x0, y0))
    if n.get("br"):
        w, h = n["br"]
        pts += [(x1 - w, y0), (x1 - w, y0 + h), (x1, y0 + h)]
    else:
        pts.append((x1, y0))
    if n.get("tr"):
        w, h = n["tr"]
        pts += [(x1, y1 - h), (x1 - w, y1 - h), (x1 - w, y1)]
    else:
        pts.append((x1, y1))
    if n.get("tl"):
        w, h = n["tl"]
        pts += [(x0 + w, y1), (x0 + w, y1 - h), (x0, y1 - h)]
    else:
        pts.append((x0, y1))
    return pts


CW = 0.70                            # Arial character width / text height as BricsCAD draws it (~0.68 measured)


def _wrap(s, n):
    """s on n lines split at word gaps ("Tank - II" and "Service /" stay together), most even split; None if it can't."""
    toks = [w.replace("\x00", " ") for w in s.replace(" - ", "\x00-\x00").replace(" / ", "\x00/ ").split(" ")]
    if n == 1 or len(toks) < n:
        return [s] if n == 1 else None
    best = None
    for cut in itertools.combinations(range(1, len(toks)), n - 1):
        b = (0,) + cut + (len(toks),)
        lines = [" ".join(toks[b[i]:b[i + 1]]) for i in range(n)]
        if best is None or max(map(len, lines)) < max(map(len, best)):
            best = lines
    return best


def fit_label(nm, size_txt, w, h, S, rb_full, alt=None, max_th=None, force_alt=False, max_rb=None):
    """Largest label layout that fits a w x h cell (metres): "stack" (balloon over name over size), "side" (balloon
    left of the text) or "along" (turned 90 deg along a slim cell); the size line goes before the name does, and the
    short name `alt` (e.g. "MBR-II") is tried only when the full name will not fit at 1 mm.
    Returns (mode, text height, name lines, with size, balloon radius, used alt) or None (balloon only)."""
    if force_alt and alt:
        tries = [(alt, (1.7, 1.5, 1.3, 1.15, 1.0, 0.85), True, ws_) for ws_ in (True, False)]
    elif alt:
        # a readable short name (>= 1.3 mm, with or without the size line) before the full name in small print
        # (user 2026-11-25: the SRS name at 1 mm was not visible)
        big_, small_ = (1.7, 1.5, 1.3), (1.15, 1.0)
        tries = [(nm, big_, False, True), (alt, big_, True, True), (nm, big_, False, False), (alt, big_, True, False),
                 (nm, small_, False, True), (alt, small_ + (0.85,), True, True), (nm, small_, False, False),
                 (alt, small_ + (0.85,), True, False)]
    else:
        tries = [(nm, (1.7, 1.5, 1.3, 1.15, 1.0), False, ws_) for ws_ in (True, False)]
    for name, fonts, is_alt, with_size in tries:
        if True:
            for f in fonts:
                th = f * S
                if max_th and th > max_th + 1e-9:
                    continue
                sh = 0.85 * th
                for n in (1, 2, 3):
                    lines = _wrap(name, n)
                    if not lines:
                        continue
                    tw = max(len(ln) for ln in lines) * CW * th
                    sw = len(size_txt) * CW * sh if with_size else 0.0
                    tb = n * th * 1.4 + (sh * 1.5 if with_size else 0.0)
                    for rb in (rb_full, rb_full * 0.8):
                        if max_rb and rb > max_rb + 1e-9:
                            continue
                        if max(tw, sw, 2 * rb) + 0.4 <= w and 2 * rb + 0.2 + tb + 0.3 <= h:
                            return "stack", th, lines, with_size, rb, is_alt
                    for rb in (rb_full * 0.8, rb_full * 0.65):         # smaller balloon only in tight cells
                        if max_rb and rb > max_rb + 1e-9:
                            continue
                        if 2 * rb + 0.3 + max(tw, sw) + 0.4 <= w and max(2 * rb, tb) + 0.2 <= h:
                            return "side", th, lines, with_size, rb, is_alt
                        if h > w and 2 * rb + 0.3 + max(tw, sw) + 0.4 <= h and max(2 * rb, tb) + 0.2 <= w:
                            return "along", th, lines, with_size, rb, is_alt
    return None


def slab_region(box, openings, holes=(), adds=()):
    """Rectilinear slab = box minus openings (cell outline polygons) minus holes, plus adds (rects x0, y0, x1, y1),
    solved on the grid of all their coordinates. Returns (slab rectangles, slab / opening edge segments)."""
    X0, Y0, X1, Y1 = box
    xs, ys = {X0, X1}, {Y0, Y1}
    for p in openings:
        xs.update(x for x, _ in p)
        ys.update(y for _, y in p)
    for a, b, c, d in list(holes) + list(adds):
        xs.update((a, c))
        ys.update((b, d))
    xs = sorted(x for x in xs if X0 <= x <= X1)
    ys = sorted(y for y in ys if Y0 <= y <= Y1)

    def in_poly(px, py, p):
        inside = False
        for (xa, ya), (xb, yb) in zip(p, p[1:] + p[:1]):
            if (ya > py) != (yb > py) and px < xa + (py - ya) * (xb - xa) / (yb - ya):
                inside = not inside
        return inside

    def in_rect(px, py, r):
        return r[0] < px < r[2] and r[1] < py < r[3]
    nx, ny = len(xs) - 1, len(ys) - 1
    st = [[0] * ny for _ in range(nx)]                         # 0 nothing, 1 slab, 2 opening
    for i in range(nx):
        for j in range(ny):
            cx, cy = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
            if any(in_rect(cx, cy, h) for h in holes):
                st[i][j] = 0
            elif any(in_rect(cx, cy, a) for a in adds):
                st[i][j] = 1
            elif any(in_poly(cx, cy, p) for p in openings):
                st[i][j] = 2
            else:
                st[i][j] = 1
    rects, open_ = [], {}
    for j in range(ny + 1):                                    # row runs of slab cells, merged upwards while unchanged
        runs = set()
        if j < ny:
            i = 0
            while i < nx:
                if st[i][j] == 1:
                    i0 = i
                    while i < nx and st[i][j] == 1:
                        i += 1
                    runs.add((i0, i))
                else:
                    i += 1
        for run in list(open_):
            if run not in runs:
                rects.append((xs[run[0]], ys[open_.pop(run)], xs[run[1]], ys[j]))
        for run in runs:
            open_.setdefault(run, j)
    segs = []
    for i in range(nx):
        for j in range(ny):
            if i + 1 < nx and {st[i][j], st[i + 1][j]} == {1, 2}:
                segs.append(("v", xs[i + 1], ys[j], ys[j + 1]))
            if j + 1 < ny and {st[i][j], st[i][j + 1]} == {1, 2}:
                segs.append(("h", ys[j + 1], xs[i], xs[i + 1]))
    merged = []
    for s in sorted(segs):
        if merged and merged[-1][0] == s[0] and abs(merged[-1][1] - s[1]) < 1e-9 and abs(merged[-1][3] - s[2]) < 1e-9:
            merged[-1] = (s[0], s[1], merged[-1][2], s[3])
        else:
            merged.append(s)
    edges = [((k, a), (k, b)) if o == "v" else ((a, k), (b, k)) for o, k, a, b in merged]
    return rects, edges


def _ret_line(r):
    m = re.match(r"(.+?)\s+(\d+(?:\.\d+)?)\s*h", r)
    if not m:
        return r
    name, hrs = m.group(1), float(m.group(2))
    # whole hours as "04 Hrs"; a part hour as it is ("0.5 Hrs", MF backwash) - int() printed 0.5 h as "00"
    return f"{name} Retention Time: {int(hrs):02d} Hrs" if abs(hrs - round(hrs)) < 1e-6 else f"{name} Retention Time: {hrs:g} Hrs"


def draw_sheet(plan, out_dir, name, log=None, live=True, step_delay=0.08, schedule_rows=None, U_daf_L=None):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    say = log or (lambda m: None)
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
    say(f"BricsCAD: opened {os.path.basename(dwg)} (WTT GA template)")
    ms = doc.ModelSpace
    for i in range(ms.Count - 1, -1, -1):
        try:
            ms.Item(i).Delete()
        except Exception:
            pass
    for lt in ("HIDDEN", "DASHDOT"):
        try:
            doc.Linetypes.Load(lt, "default.lin")
        except Exception:
            pass
    # light, hairline look like his printed sheets (the 0.25 mm default made the export heavy and black)
    LW = {"BOARDER": 13, "0": 13, "RCC Wall": 18, "Wall": 13, "hatch2": 0, "Hidden Wall": 9, "Platform": 13, "text c": 13,
          "T TEXT": 9, "EQUIPMENT": 9, "BRICK WALL": 18, "AIR LINES": 9, "FUTURE": 9}
    for i in range(doc.Layers.Count):
        L = doc.Layers.Item(i)
        if L.Name in LW:
            try:
                L.Lineweight = LW[L.Name]
            except Exception:
                pass

    def refresh():
        if not live:
            return
        try:
            app.Update()
        except Exception:
            pass
        if step_delay:
            time.sleep(step_delay)

    def front():
        try:
            doc.Activate()
            app.WindowState = 3
        except Exception:
            pass
        try:
            import win32con
            import win32gui
            hwnd = int(app.HWND)
            win32gui.ShowWindow(hwnd, win32con.SW_SHOWMAXIMIZED)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass

    pr = plan.get("proposal") or {}
    B = plan["block"]
    W, H, t = B["W"], B["H"], plan["wall"]
    units = plan["units"]
    mee = next((u for u in units if u["key"] == "mee"), None)
    rows = schedule_rows(plan)
    # schedule rows per group: 10, up to 12 so that two groups hold 24 rows (the notes box then follows the schedule)
    per = 10 if len(rows) <= 20 else min(12, max(10, int(math.ceil(len(rows) / 2.0))))
    # ---------------- scale: fit the plan (ETP + road + evaporator + dimension margins) into the plan region
    # (user 2026-11-24: the whole width above the information band, no blank area round the layout)
    mee_w = mee["L"] if mee else 0.0
    plan_w = W + ((ROAD_W + mee_w) if mee else 0.0)
    reg = (14.0, 78.0, 408.0, 284.0)
    rw, rh = reg[2] - reg[0] - 26.0, reg[3] - reg[1] - 24.0
    # inlet text beside the screener trench, left of the block, with the height dimension further out (user
    # 2026-11-16: the inlet arrow / text never over the dimension or the tank lines)
    scr_u = next((u for u in units if u["key"] == "screener" and u.get("rects")), None)
    scr_left = bool(scr_u and scr_u["rects"][0]["x"] <= plan["wall"] + 0.05 and not scr_u.get("nested"))
    inl_txt = ["Effluent Inlet Flow", f"{int(plan['Q'])} m3/day"]
    INL_W = max(len(x_) for x_ in inl_txt) * INL_H * 0.62 + 1.0 if scr_left else 0.0
    LEFT_X = INL_W + 6.0 - 12.0 if scr_left else 0.0             # extra left margin over the old 12 mm dimension
    rw -= LEFT_X
    site_ = plan.get("site")
    site_ = None if (site_ and (site_.get("compact") or not site_.get("draw_L"))) else site_
    # extents in plan metres: the client's area (drawn from its x0, y0 = the walkway's outer edge) must fit on the
    # sheet too
    ex0 = site_.get("x0", -1.2) if site_ else 0.0
    ex1 = max(plan_w, ex0 + site_["draw_L"]) if site_ else plan_w
    ey1 = max(H, site_.get("y0", -1.2) + site_["draw_W"]) + (1.5 if site_ else 0.0) if site_ else H
    # round clarifier below the block, beside the biological tanks (user 2026-11-19): CL_GAP walkway / pipe gap
    clar_ = plan.get("clarifier")
    CL_GAP = 2.0
    ey0 = ex0
    if clar_:
        ey0 = min(ex0, -(CL_GAP + clar_["D"] + 2 * clar_["wall"] + 1.0))
    fit_w, fit_h = ex1 - ex0, ey1 - ey0
    S = max(fit_w / rw, fit_h / rh)
    # the layout as large as the region allows (user 2026-11-24): scale rounded up to the next 1:5 step only
    S = max(0.05, math.ceil(S / 0.005 - 1e-9) * 0.005)
    ox = (reg[0] + 16.0 + LEFT_X) * S + ((rw * S) - fit_w) / 2.0 - ex0
    oy = (reg[1] + 8.0) * S + ((rh * S) - fit_h) / 2.0 - ey0

    def M(x, y):                     # plan metres -> model
        return ox + x, oy + y

    def Ps(x, y):                    # sheet mm -> model
        return x * S, y * S

    def pt(x, y):
        return _variant([x, y, 0.0])

    def poly(pts, layer="RCC Wall", color=None, ltype=None, closed=True):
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
                p.LinetypeScale = 0.5 * S * 10
            except Exception:
                pass
        return p

    def rect_m(x, y, w, h, **kw):    # plan-metre rectangle
        x0, y0 = M(x, y)
        return poly([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)], **kw)

    def cell_m(r, d=0.0, **kw):      # plan-metre cell outline (notched where tanks are cut into it)
        return poly([M(x, y) for x, y in cell_outline(r, d)], **kw)

    def rect_s(x, y, w, h, **kw):    # sheet-mm rectangle
        x0, y0 = Ps(x, y)
        return poly([(x0, y0), (x0 + w * S, y0), (x0 + w * S, y0 + h * S), (x0, y0 + h * S)], **kw)

    def hatch(outer, inners=(), pattern="SOLID", color=None, scale=None, layer="hatch2", transp=None, angle=None, assoc=True):
        try:
            h = ms.AddHatch(1, pattern, assoc)
            h.AppendOuterLoop(_objs([outer]))
            for il in inners:
                h.AppendInnerLoop(_objs([il]))
            if scale is not None and pattern != "SOLID":
                h.PatternScale = scale
            if angle is not None:
                h.PatternAngle = angle
            h.Layer = layer
            if color is not None:
                h.Color = color
            h.Evaluate()
            if transp is not None:
                try:
                    h.EntityTransparency = str(int(transp))
                except Exception:
                    pass
            return h
        except Exception:
            return None

    def mtext(x, y, w, s_, h, layer="0", color=None, attach=1, rot=0.0):
        try:
            m = ms.AddMText(pt(x, y), w, s_)
            m.Height = h
            m.AttachmentPoint = attach
            m.InsertionPoint = pt(x, y)
            if rot:
                m.Rotation = rot
            m.Layer = layer
            if color is not None:
                m.Color = color
            return m
        except Exception:
            tx = ms.AddText(re.sub(r"\\[A-Za-z][^;]*;|[{}]", "", s_).replace("\\P", " "), pt(x, y), h)
            tx.Layer = layer
            return tx

    def text_c(x, y, s_, h, layer="0", color=None, rot=0.0):
        tx = ms.AddText(s_, pt(x, y), h)
        try:
            tx.Alignment = 10
            tx.TextAlignmentPoint = pt(x, y)
            if rot:
                tx.Rotation = rot
        except Exception:
            pass
        tx.Layer = layer
        if color is not None:
            tx.Color = color
        return tx

    lab_boxes_ = []                  # model boxes of every balloon / tank label (diffusers keep clear of them)
    lab_groups_ = []                 # tank labels (balloon + name + size): entities, box, own cell - moved clear of
    cur_cell_ = [None]               # the equipment drawn later when they end up under it (user 2026-12-07)
    hop_lines_ = []                  # hopper diagonals: cut where a balloon / label sits on them (user 2026-11-19)
    hop_sq_ = []                     # hopper centre squares (dropped under a balloon)

    def balloon(x, y, num, scale):
        lab_boxes_.append((x - 0.4 * scale, y - 0.4 * scale, x + 0.4 * scale, y + 0.4 * scale))
        try:
            br = ms.InsertBlock(pt(x, y), "Number Balloon", scale, scale, scale, 0.0)
            br.Layer = "0"
            for a in br.GetAttributes():
                if a.TagString.upper() == "NUMBER":
                    a.TextString = num
                    if len(num) > 2:                               # 06a / 13b: narrower, kept inside the circle
                        try:
                            a.ScaleFactor = a.ScaleFactor * 2.0 / len(num)
                        except Exception:
                            pass
            return br
        except Exception:
            c = ms.AddCircle(pt(x, y), 0.375 * scale)
            c.Layer = "text c"
            text_c(x, y, num, 0.3 * scale, "text c")

    def draw_label(x0, y0, w, h, sno, spec, size_txt):
        """Balloon + name lines (+ clear size) of a fit_label() layout, centred in the w x h cell at (x0, y0)."""
        mode, th, lines, with_size, rb = spec[:5]
        sh = 0.85 * th
        rows = [(ln_, th, "0", None, th * 1.4) for ln_ in lines] + ([(size_txt, sh, "Platform", 5, sh * 1.5)] if with_size else [])
        tb = sum(r_[4] for r_ in rows)
        tw = max(len(r_[0]) * CW * r_[1] for r_ in rows)
        cx, cy = x0 + w / 2, y0 + h / 2
        bs = rb / 0.375
        bw_, bh_ = ((max(2 * rb, tw), 2 * rb + 0.2 + tb) if mode == "stack" else
                    (2 * rb + 0.3 + tw, max(2 * rb, tb)) if mode == "side" else (max(2 * rb, tb), 2 * rb + 0.3 + tw))
        lab_boxes_.append((cx - bw_ / 2, cy - bh_ / 2, cx + bw_ / 2, cy + bh_ / 2))
        ents_ = []
        if mode == "stack":
            top = cy + (2 * rb + 0.2 + tb) / 2
            ents_.append(balloon(cx, top - rb, sno, bs))
            y = top - 2 * rb - 0.2
            for s_, hh, lay, col, p_ in rows:
                ents_.append(text_c(cx, y - p_ / 2, s_, hh, lay, col))
                y -= p_
        elif mode == "side":
            x = cx - (2 * rb + 0.3 + tw) / 2
            ents_.append(balloon(x + rb, cy, sno, bs))
            y = cy + tb / 2
            for s_, hh, lay, col, p_ in rows:
                ents_.append(text_c(x + 2 * rb + 0.3 + tw / 2, y - p_ / 2, s_, hh, lay, col))
                y -= p_
        else:                                                      # along a slim cell: balloon on top, text turned 90 deg
            yt = cy + (2 * rb + 0.3 + tw) / 2
            ents_.append(balloon(cx, yt - rb, sno, bs))
            x = cx - tb / 2                                        # first line leftmost (turned text faces -x)
            for s_, hh, lay, col, p_ in rows:
                ents_.append(text_c(x + p_ / 2, yt - 2 * rb - 0.3 - tw / 2, s_, hh, lay, col, math.pi / 2))
                x += p_
        if cur_cell_[0]:
            lab_groups_.append(dict(ents=[e_ for e_ in ents_ if e_ is not None],
                                    box=(cx - bw_ / 2, cy - bh_ / 2, cx + bw_ / 2, cy + bh_ / 2), cell=cur_cell_[0]))

    def resolve_labels():
        """Tank names (balloon + name + size) are placed before the equipment: one that ends up under a pump, skid,
        tank block or another text is moved to the nearest clear spot inside its own cell (user 2026-12-07, image
        216: "text overlapping with drawing lines").  Nothing else moves; a label with no clear spot stays."""
        own_ = set()
        for g in lab_groups_:
            for e_ in g["ents"]:
                try:
                    own_.add(e_.Handle)
                except Exception:
                    pass
        X0_, Y0_ = M(0.0, 0.0)
        X1_, Y1_ = M(W, H)
        # pump / equipment names (multi-line text) running over an equipment block: narrowed so they wrap clear
        blocks_ = []
        for i_ in range(ms.Count):
            try:
                e_ = ms.Item(i_)
                if e_.ObjectName != "AcDbBlockReference" or e_.Name in ("Number Balloon", "BORDER", "WTT DIFFUSER"):
                    continue
                a_, b_ = e_.GetBoundingBox()
                bb_ = (a_[0], a_[1], b_[0], b_[1])
                if X0_ <= bb_[0] and bb_[2] <= X1_ and Y0_ <= bb_[1] and bb_[3] <= Y1_ \
                        and (bb_[2] - bb_[0]) < 0.6 * (X1_ - X0_):
                    blocks_.append(bb_)
            except Exception:
                continue
        for i_ in range(ms.Count):
            try:
                e_ = ms.Item(i_)
                if e_.ObjectName != "AcDbMText" or e_.Handle in own_:
                    continue
                a_, b_ = e_.GetBoundingBox()
            except Exception:
                continue
            bb_ = (a_[0], a_[1], b_[0], b_[1])
            if not (X0_ <= bb_[0] and bb_[2] <= X1_ and Y0_ <= bb_[1] and bb_[3] <= Y1_):
                continue
            hit_ = [o for o in blocks_ if bb_[0] < o[2] and bb_[2] > o[0] and bb_[1] < o[3] and bb_[3] > o[1]
                    and not (o[0] <= bb_[0] and bb_[2] <= o[2] and o[1] <= bb_[1] and bb_[3] <= o[3])]
            if not hit_:
                continue
            try:
                ip_ = list(e_.InsertionPoint)[:2]
                att_ = int(e_.AttachmentPoint)
            except Exception:
                continue
            right_ = att_ in (3, 6, 9)                             # right-attached: the text runs to the left
            lim_ = (max(o[2] for o in hit_ if o[0] < ip_[0]) if right_ and any(o[0] < ip_[0] for o in hit_) else None) \
                if right_ else (min(o[0] for o in hit_ if o[2] > ip_[0]) if any(o[2] > ip_[0] for o in hit_) else None)
            if lim_ is None:
                continue
            wn_ = (ip_[0] - lim_ - 0.1) if right_ else (lim_ - ip_[0] - 0.1)
            if wn_ >= 4.0 * float(e_.Height):
                try:
                    e_.Width = wn_
                except Exception:
                    pass
        obst_ = []
        for i_ in range(ms.Count):
            try:
                e_ = ms.Item(i_)
                on_ = e_.ObjectName
                if on_ == "AcDbBlockReference":
                    if e_.Name == "BORDER":
                        continue
                elif on_ == "AcDbCircle":
                    if e_.Radius > 0.5:                            # diffusers / drain points, not a clarifier ring
                        continue
                elif on_ == "AcDbPolyline":                        # small boxes (pump set frames), not cell walls
                    a_, b_ = e_.GetBoundingBox()
                    if b_[0] - a_[0] > 2.5 or b_[1] - a_[1] > 2.5:
                        continue
                elif on_ not in ("AcDbText", "AcDbMText"):
                    continue
                if e_.Handle in own_:
                    continue
                a_, b_ = e_.GetBoundingBox()
            except Exception:
                continue
            bb_ = (a_[0], a_[1], b_[0], b_[1])
            if bb_[2] < X0_ or bb_[0] > X1_ or bb_[3] < Y0_ or bb_[1] > Y1_:
                continue                                           # outside the block (title block, dimensions)
            if (bb_[2] - bb_[0]) > 0.6 * (X1_ - X0_) or (bb_[3] - bb_[1]) > 0.6 * (Y1_ - Y0_):
                continue
            obst_.append(bb_)
        cells_ = [(id(q),) + M(q["x"] - t, q["y"] - t) + M(q["x"] + q["w"] + t, q["y"] + q["h"] + t)
                  for v in units if v["key"] != "mee" for q in v.get("rects") or []]

        def hits(b, boxes, m=0.04):
            return any(b[0] < o[2] + m and b[2] > o[0] - m and b[1] < o[3] + m and b[3] > o[1] - m for o in boxes)
        for gi_, g in enumerate(lab_groups_):
            cx0_, cy0_, cx1_, cy1_, cid_ = g["cell"]
            # the other cells standing in this one (DAF / screener in the sump, backwash tank in the RO feed tank)
            inner_ = [c_[1:] for c_ in cells_ if c_[0] != cid_ and c_[1] < cx1_ and c_[3] > cx0_
                      and c_[2] < cy1_ and c_[4] > cy0_]
            others_ = [h_["box"] for j_, h_ in enumerate(lab_groups_) if j_ != gi_]
            bx_ = g["box"]
            if not (hits(bx_, obst_, 0.12) or hits(bx_, inner_, 0.0)):
                continue
            ox_, oy_ = (bx_[0] + bx_[2]) / 2, (bx_[1] + bx_[3]) / 2
            best_ = None
            # full size first; where no gap in the cell takes it, a smaller label (never under 55 %)
            for k_ in (1.0, 0.85, 0.7, 0.55, 0.45):
                bw_, bh_ = (bx_[2] - bx_[0]) * k_, (bx_[3] - bx_[1]) * k_
                st_ = 0.1
                nx_ = int((cx1_ - cx0_ - bw_ - 0.3) / st_) + 1
                ny_ = int((cy1_ - cy0_ - bh_ - 0.3) / st_) + 1
                for ix_ in range(max(0, nx_)):
                    for iy_ in range(max(0, ny_)):
                        px_ = cx0_ + 0.15 + bw_ / 2 + ix_ * st_
                        py_ = cy0_ + 0.15 + bh_ / 2 + iy_ * st_
                        b_ = (px_ - bw_ / 2, py_ - bh_ / 2, px_ + bw_ / 2, py_ + bh_ / 2)
                        if hits(b_, obst_, 0.12) or hits(b_, inner_, 0.05) or hits(b_, others_, 0.05):
                            continue
                        d_ = (px_ - ox_) ** 2 + (py_ - oy_) ** 2
                        if best_ is None or d_ < best_[0]:
                            best_ = (d_, px_, py_, b_, k_)
                if best_:
                    break
            if not best_:
                say("  label kept (no clear spot in its cell)")
                continue
            _, px_, py_, b_, k_ = best_
            for e_ in g["ents"]:
                try:
                    e_.Move(pt(ox_, oy_), pt(px_, py_))
                    if k_ < 1.0:
                        e_.ScaleEntity(pt(px_, py_), k_)
                except Exception:
                    pass
            g["box"] = b_

    def dim(p1, p2, ptxt, rot):
        try:
            d = ms.AddDimRotated(pt(*p1), pt(*p2), pt(*ptxt), rot)
            try:
                d.StyleName = "JK"
            except Exception:
                pass
            d.Layer = "Platform"
            d.TextHeight = 3.2 * S
            d.ArrowheadSize = 2.6 * S
            for prop in ("DimensionLineColor", "ExtensionLineColor", "TextColor"):
                try:
                    setattr(d, prop, 5)
                except Exception:
                    pass
            try:
                d.TextSuffix = " m"
                d.PrimaryUnitsPrecision = 2
            except Exception:
                pass
            return d
        except Exception:
            return None

    front()
    if live:
        try:
            app.ZoomWindow(pt(*Ps(0, 0)), pt(*Ps(420, 297)))
        except Exception:
            pass
    # ---------------- sheet border + title block (his BORDER block)
    try:
        bd = ms.InsertBlock(pt(0, 0), "BORDER", S, S, S, 0.0)
        bd.Layer = "text c"
    except Exception as ex:
        say("BORDER block insert failed: " + str(ex)[:60])
    refresh()
    # ---------------- RCC block: grey wall band with the cells as holes, cell outlines, magenta outline
    say(f"RCC envelope {W:.2f} x {H:.2f} m, wall {int(t * 1000)} mm ...")
    cells = [r for u in units if u["key"] not in ("mee", "daf") and not u.get("nested") for r in u["rects"]]
    free_ = list(plan.get("free") or [])                           # compact layout: client space left unused
    cells += free_
    # slab areas first (geometry only): the wall band is not hatched under a slab, and the tank lines under a slab
    # are hidden lines (user 2026-11-12: wall hatch merged with the slab hatch)
    bio_rects = [r for u in units if u["key"] == "bio" for r in u["rects"]]
    sl_rects, sl_edges, slab_box, slab_boxes = [], [], None, []
    solid_faces_ = []                # wall faces under a slab still drawn solid (sump wall under the DAF slab)
    # walkway slab over the lifting sump + equalization tank too (user 2026-11-12), out to the outer wall faces;
    # on a wall shared with the biological slab each slab takes half of it
    # the lifting sump has no walkway, only the DAF access slab (user 2026-11-12)
    c1_rects = [r for u in units if u["key"] == "eqt" for r in u["rects"]]
    lift_rects = [r for u in units if u["key"] == "lift" for r in u["rects"]]
    if c1_rects and not plan.get("underground"):        # underground block (under a building): no walkway slabs
        cx1 = max(r["x"] + r["w"] for r in c1_rects)
        cy1 = max(r["y"] + r["h"] for r in c1_rects)
        shared = bool(bio_rects) and abs(min(r["x"] for r in bio_rects) - t - cx1) < 0.05
        # the whole sump / EQT common wall is walkway (its outer boundary is the sump face, user 2026-11-12)
        c1_box = (max(0.0, min(r["x"] for r in c1_rects) - t), max(0.0, min(r["y"] for r in c1_rects) - t),
                  cx1 + (0.0 if shared else t), min(H, cy1 + t))   # the biological walkway takes the shared wall
        slab_boxes.append(c1_box)
        rs_, es_ = slab_region(c1_box, [cell_outline(r, 0.6) for r in c1_rects])
        sl_rects += rs_
        sl_edges += es_
    daf_u = next((u for u in units if u["key"] == "daf" and u.get("access")), None)
    daf_slab = None
    daf_acc_box = None
    if daf_u:                                                      # slab under the DAF tanks, wall to wall
        ax0_, ay0_, ax1_, ay1_ = daf_u["access"]
        # concrete hatch only on the slab the DAF tanks stand on (user 2026-11-21: "remove the concrete hatch on the
        # lifting sump except the DAF tank slab"); the access strip keeps its edges but no hatch
        dr_ = [q for q in daf_u.get("rects") or []]
        if dr_:
            sl_rects.append((min(q["x"] for q in dr_), min(q["y"] for q in dr_),
                             max(q["x"] + q["w"] for q in dr_), max(q["y"] + q["h"] for q in dr_)))
        daf_acc_box = (ax0_, ay0_, ax1_, ay1_)
        daf_slab = (ax0_, ay0_, ax1_, ay1_)                        # lower level: never merged with the walkways
        lr_ = next((r for r in lift_rects), None)
        if lr_ and ax0_ < lr_["x"] + lr_["w"]:
            # the sump's bottom wall face under the DAF slab, from the slab edge to the DAF tank: a solid line (user
            # 2026-11-19), drawn with the slab edges
            dx_ = min([q["x"] for v in units if v["key"] == "daf" for q in v.get("rects") or []] or [ax1_])
            if ay0_ < lr_["y"] < ay1_ and dx_ > ax0_:
                solid_faces_.append(((ax0_, lr_["y"]), (dx_, lr_["y"])))
        if lr_:                                                    # its open edges into the sump (yellow, like openings)
            sl_edges.append(((ax0_, max(ay0_, lr_["y"])), (ax0_, min(ay1_, lr_["y"] + lr_["h"]))))
            if ay1_ < lr_["y"] + lr_["h"] - 1e-3:                  # top edge when the sump stays open above the slab
                sl_edges.append(((ax0_, ay1_), (min(ax1_, lr_["x"] + lr_["w"]), ay1_)))
        sl_edges.append(((ax1_, ay0_), (ax1_, ay1_)))              # step to the higher biological walkway (separate)
        if c1_rects and abs(ay0_ - (cy1 + t)) < 0.05:              # step to the higher EQT walkway below it
            sl_edges.append(((max(ax0_, c1_box[0]), ay0_), (min(ax1_, c1_box[2]), ay0_)))
    if bio_rects and not plan.get("underground"):
        bx_l = min(r["x"] for r in bio_rects)
        bx0 = bx_l - t                                             # the whole wall, out to its far face (user 2026-11-12)
        bx1 = min(W, max(r["x"] + r["w"] for r in bio_rects) + t)
        # the biological tanks' own row (two-row block, 2026-11-21): the full block height in a one-row block
        by0 = max(0.0, min(r["y"] for r in bio_rects) - t)
        by1 = min(H, max(r["y"] + r["h"] for r in bio_rects) + t)
        slab_box = (bx0, by0, bx1, by1)
        slab_boxes.append(slab_box)
        holes_ = []
        dt = next((u for u in units if u["key"] == "dt"), None)
        if dt:
            r = dt["rects"][0]
            cxm, cym = r.get("ct_open") or (r["x"] + r["w"] / 2, r["y"] + r["h"] / 2)   # under the cooling tower:
            # no opening any more - the slab (concrete hatch) is continuous under the cooling tower pillars (user 2026-11-17)
        rooms_ = [o for o in plan.get("overlays") or [] if o["name"] in ("Blower Room", "Electrical Panel Room")]
        adds_ = [(o["x"], o["y"], o["x"] + o["w"], o["y"] + o["h"]) for o in plan.get("overlays") or [] if o.get("kind") == "slab"]
        if rooms_:                                                 # blower + panel rooms stand on a concrete floor slab
            adds_.append((min(o["x"] for o in rooms_), min(o["y"] for o in rooms_),   # (user 2026-11-12: fill them,
                          max(o["x"] + o["w"] for o in rooms_), max(o["y"] + o["h"] for o in rooms_)))   # no wall hatch)
        if dt and dt.get("rects"):
            # round the distribution tank the slab covers only the tank and its walls, out to their outer face; the
            # open ground between it and the biological tanks / rooms gets no concrete hatch (user 2026-11-18)
            rd_ = dt["rects"][0]
            occ_ = [cell_outline(q, -t) for v in units if v["key"] != "mee" for q in v.get("rects") or []]
            nb_ = (max(bx0, rd_["x"] - 4.0), max(by0, rd_["y"] - 4.0), min(bx1, rd_["x"] + rd_["w"] + 4.0), min(by1, rd_["y"] + rd_["h"] + 4.0))
            gx_ = {nb_[0], nb_[2]}
            gy_ = {nb_[1], nb_[3]}
            for p_ in occ_:
                gx_.update(x for x, _ in p_ if nb_[0] < x < nb_[2])
                gy_.update(y for _, y in p_ if nb_[1] < y < nb_[3])
            for a_, b_, c_, d_ in adds_:
                gx_.update(v for v in (a_, c_) if nb_[0] < v < nb_[2])
                gy_.update(v for v in (b_, d_) if nb_[1] < v < nb_[3])
            gx_, gy_ = sorted(gx_), sorted(gy_)

            def in_pg(px, py, p):
                ins_ = False
                for (xa, ya), (xb, yb) in zip(p, p[1:] + p[:1]):
                    if (ya > py) != (yb > py) and px < xa + (py - ya) * (xb - xa) / (yb - ya):
                        ins_ = not ins_
                return ins_
            # the walkway bands of the biological tanks along the distribution tank (0.6 m beyond its outer wall
            # line) are not slab either: the hatch stops at the distribution tank's outer wall line
            dto_ = (rd_["x"] - t, rd_["y"] - t, rd_["x"] + rd_["w"] + t, rd_["y"] + rd_["h"] + t)
            band_ = (dto_[0] - 0.65, dto_[1] - 0.65, dto_[2] + 0.65, dto_[3] + 0.65)
            for v in (dto_[0], dto_[2], band_[0], band_[2]):
                if nb_[0] < v < nb_[2]:
                    gx_.append(v)
            for v in (dto_[1], dto_[3], band_[1], band_[3]):
                if nb_[1] < v < nb_[3]:
                    gy_.append(v)
            # a narrow gap (< 1.2 m) between the distribution tank and the blower / panel room stays slab: the
            # slab runs on from the tank top to the room floor (user 2026-11-18)
            gaps_ = []
            for a_, b_, c_, d_ in adds_:
                yo0, yo1 = max(b_, dto_[1]), min(d_, dto_[3])
                xo0, xo1 = max(a_, dto_[0]), min(c_, dto_[2])
                if yo1 > yo0 and 0 < a_ - dto_[2] < 1.2:
                    gaps_.append((dto_[2], yo0, a_, yo1))
                if yo1 > yo0 and 0 < dto_[0] - c_ < 1.2:
                    gaps_.append((c_, yo0, dto_[0], yo1))
                if xo1 > xo0 and 0 < b_ - dto_[3] < 1.2:
                    gaps_.append((xo0, dto_[3], xo1, b_))
                if xo1 > xo0 and 0 < dto_[1] - d_ < 1.2:
                    gaps_.append((xo0, d_, xo1, dto_[1]))
            for a_, b_, c_, d_ in gaps_:
                gx_ += [v for v in (a_, c_) if nb_[0] < v < nb_[2]]
                gy_ += [v for v in (b_, d_) if nb_[1] < v < nb_[3]]
            # the walkway along a biological tank's own outer walls (0.6 m) runs on into the distribution tank slab:
            # the band cut stops at it (user 2026-11-18: walkway joined at the tank corners, no step lines)
            WK_ = 0.6
            for q in bio_rects:
                gx_ += [v for v in (q["x"] + WK_, q["x"] + q["w"] - WK_) if nb_[0] < v < nb_[2]]
                gy_ += [v for v in (q["y"] + WK_, q["y"] + q["h"] - WK_) if nb_[1] < v < nb_[3]]

            def on_walkway(px, py):
                for q in bio_rects:
                    if q["x"] < px < q["x"] + q["w"] and q["y"] < py < q["y"] + q["h"] and (
                            px < q["x"] + WK_ or px > q["x"] + q["w"] - WK_ or py < q["y"] + WK_ or py > q["y"] + q["h"] - WK_):
                        return True
                return False
            gx_, gy_ = sorted(set(gx_)), sorted(set(gy_))

            def snap_(vs):                                         # 1 mm rounding steps between the tank sizes
                out_ = []
                for v in vs:
                    if not out_ or v - out_[-1] > 0.005:
                        out_.append(v)
                return out_
            gx_, gy_ = snap_(gx_), snap_(gy_)
            for i_ in range(len(gx_) - 1):
                for j_ in range(len(gy_) - 1):
                    cxg, cyg = (gx_[i_] + gx_[i_ + 1]) / 2, (gy_[j_] + gy_[j_ + 1]) / 2
                    if any(a_ < cxg < c_ and b_ < cyg < d_ for a_, b_, c_, d_ in adds_ + gaps_):
                        continue                                   # blower / panel room floor (+ the gap) stays
                    if dto_[0] < cxg < dto_[2] and dto_[1] < cyg < dto_[3]:
                        continue                                   # the distribution tank top + its walls
                    # only the walkway band over the biological tanks' water goes (their walls stay slab, so the
                    # walkway round the distribution tank stays joined at its corners, user 2026-11-18)
                    in_band = band_[0] < cxg < band_[2] and band_[1] < cyg < band_[3] and \
                        any(in_pg(cxg, cyg, cell_outline(q, 0.0)) for q in bio_rects) and not on_walkway(cxg, cyg)
                    if in_band or not any(in_pg(cxg, cyg, p_) for p_ in occ_):
                        holes_.append((gx_[i_], gy_[j_], gx_[i_ + 1], gy_[j_ + 1]))
            # slab edge lines round the cut-outs where the slab runs over tank water (walkway ends at the distribution
            # tank, the strip to the blower room): the slab line runs on to the room / the walkway (user 2026-11-18)
            lftr_ = [q for v in units if v["key"] == "lft" for q in v.get("rects") or []]
            opens_ = [cell_outline(q, 0.6) for q in bio_rects] + [cell_outline(q, 0.0) for q in lftr_]
            water_ = [cell_outline(q, 0.0) for v in units if v["key"] != "mee" for q in v.get("rects") or []]

            def is_slab(px, py):
                if not (bx0 < px < bx1 and by0 < py < by1):
                    return False
                if any(a_ < px < c_ and b_ < py < d_ for a_, b_, c_, d_ in holes_):
                    return False
                if any(a_ < px < c_ and b_ < py < d_ for a_, b_, c_, d_ in adds_):
                    return True
                return not any(in_pg(px, py, p_) for p_ in opens_)
            for a_, b_, c_, d_ in holes_:
                for p_, q_, (nx_, ny_) in (((a_, b_), (c_, b_), (0, -1)), ((c_, b_), (c_, d_), (1, 0)),
                                           ((a_, d_), (c_, d_), (0, 1)), ((a_, b_), (a_, d_), (-1, 0))):
                    mx_, my_ = (p_[0] + q_[0]) / 2 + nx_ * 0.01, (p_[1] + q_[1]) / 2 + ny_ * 0.01
                    if is_slab(mx_, my_) and any(in_pg(mx_, my_, w_) for w_ in water_):
                        sl_edges.append((p_, q_))
        # the lamella feed tank is an open tank (user 2026-11-16): the walkway runs on its walls, never over it
        lft_rects = [r for u in units if u["key"] == "lft" for r in u["rects"]]
        rs_, es_ = slab_region(slab_box, [cell_outline(r, 0.6) for r in bio_rects] + [cell_outline(r, 0.0) for r in lft_rects],
                               holes_, adds_)
        sl_rects += rs_
        sl_edges += es_
    for o in plan.get("overlays") or []:                           # slab areas outside the biological slab box (MBR
        if o.get("kind") != "slab":                                # pump room slab, pump platforms): slabs of their own
            continue
        r_ = (o["x"], o["y"], o["x"] + o["w"], o["y"] + o["h"])
        if not (slab_box and slab_box[0] - 1e-3 <= r_[0] and r_[2] <= slab_box[2] + 1e-3):
            sl_rects.append(r_)
    fo = next((o for o in plan.get("overlays") or [] if o["name"].startswith("Filtration Room")), None)
    # filtration room slab out to the outer faces of its RCC walls (the brick wall line, user 2026-11-14): the walls
    # under it lose the wall hatch and their lines are hidden lines
    fo_box = ((max(0.0, fo["x"] - t), max(0.0, fo["y"] - t), min(W, fo["x"] + fo["w"] + t), min(H, fo["y"] + fo["h"] + t))
              if fo else None)
    # L-shaped filtration room (user 2026-12-03): a top-left notch keeps the MBR buffer / MBR tanks out of the
    # room, so the slab, its brick wall and the "under the slab" test all follow the L, not the bounding box
    fo_ntl = (fo.get("notch_tl") if fo else None)
    fo_rect = (dict(x=fo_box[0], y=fo_box[1], w=fo_box[2] - fo_box[0], h=fo_box[3] - fo_box[1],
                    **(dict(notches={"tl": [float(fo_ntl[0]), float(fo_ntl[1])]}) if fo_ntl else {}))
               if fo else None)
    fo_boxes = ([] if not fo else [fo_box] if not fo_ntl else
                [(fo_box[0], fo_box[1], fo_box[2], fo_box[3] - float(fo_ntl[1])),
                 (fo_box[0] + float(fo_ntl[0]), fo_box[3] - float(fo_ntl[1]), fo_box[2], fo_box[3])])
    covered = list(sl_rects) + fo_boxes + ([daf_acc_box] if daf_acc_box else [])

    def under_slab(r):                                             # cell overlapping a slab by more than a sliver
        return any(min(r["x"] + r["w"], c) - max(r["x"], a) > 0.05 and min(r["y"] + r["h"], d) - max(r["y"], b) > 0.05
                   for a, b, c, d in covered)
    def hidden_outline(pts, dash=0.4, gap=0.25, closed=True):
        """outline as real dash segments (BricsCAD's PDF export draws a HIDDEN linetype solid), light grey,
        50 % transparent"""
        for (xa, ya), (xb, yb) in zip(pts, pts[1:] + (pts[:1] if closed else [])):
            L_ = math.hypot(xb - xa, yb - ya)
            if L_ < 1e-6:
                continue
            ux, uy = (xb - xa) / L_, (yb - ya) / L_
            s_ = 0.0
            while s_ < L_ - 1e-6:
                e_ = min(L_, s_ + dash)
                ln = ms.AddLine(pt(xa + ux * s_, ya + uy * s_), pt(xa + ux * e_, ya + uy * e_))
                ln.Layer = "Hidden Wall"
                ln.Color = 253
                try:
                    ln.EntityTransparency = "50"
                except Exception:
                    pass
                s_ = e_ + gap
    def covered_runs(a, b):
        """split the axis-parallel segment a-b (plan metres) into (p, q, under_slab) runs: the part of a tank
        line that runs under a slab (strictly inside it) is hidden, the rest a normal wall line"""
        vert = abs(a[0] - b[0]) < 1e-9
        k0, k1 = (a[1], b[1]) if vert else (a[0], b[0])
        c = a[0] if vert else a[1]
        lo, hi = min(k0, k1), max(k0, k1)
        cuts = {lo, hi}
        spans = []
        for x0_, y0_, x1_, y1_ in covered:
            if vert and x0_ + 1e-3 < c < x1_ - 1e-3:
                spans.append((max(lo, y0_), min(hi, y1_)))
            elif not vert and y0_ + 1e-3 < c < y1_ - 1e-3:
                spans.append((max(lo, x0_), min(hi, x1_)))
        for s0, s1 in spans:
            if s1 > s0:
                cuts.update((s0, s1))
        # a line on the seam between two walkway slabs of the same level (EQT + biological, user 2026-11-12:
        # one walkway) is under the slab too; the lower DAF access slab never joins them
        lvl = [q_ for q_ in covered if q_ != daf_slab and not (daf_slab and q_[0] >= daf_slab[0] - 1e-3 and q_[2] <= daf_slab[2] + 1e-3
                                                                 and q_[1] >= daf_slab[1] - 1e-3 and q_[3] <= daf_slab[3] + 1e-3)]
        side_a = [((max(lo, y0_), min(hi, y1_)) if vert else (max(lo, x0_), min(hi, x1_))) for x0_, y0_, x1_, y1_ in lvl
                  if (vert and abs(x1_ - c) < 6e-3 and x1_ - x0_ > 1e-3) or (not vert and abs(y1_ - c) < 6e-3 and y1_ - y0_ > 1e-3)]
        side_b = [((max(lo, y0_), min(hi, y1_)) if vert else (max(lo, x0_), min(hi, x1_))) for x0_, y0_, x1_, y1_ in lvl
                  if (vert and abs(x0_ - c) < 6e-3 and x1_ - x0_ > 1e-3) or (not vert and abs(y0_ - c) < 6e-3 and y1_ - y0_ > 1e-3)]
        for sa in side_a:
            for sb in side_b:
                s0, s1 = max(sa[0], sb[0]), min(sa[1], sb[1])
                if s1 > s0:
                    spans.append((s0, s1))
                    cuts.update((s0, s1))
        cuts = sorted(cuts)
        out = []
        for s0, s1 in zip(cuts, cuts[1:]):
            if s1 - s0 < 1e-6:
                continue
            m_ = (s0 + s1) / 2
            hid = any(p0 - 1e-6 <= m_ <= p1 + 1e-6 for p0, p1 in spans)
            if out and out[-1][2] == hid:
                out[-1] = (out[-1][0], s1, hid)
            else:
                out.append((s0, s1, hid))
        return [(((c, s0) if vert else (s0, c)), ((c, s1) if vert else (s1, c)), hid) for s0, s1, hid in out]
    for r in cells:                                                # tank / room outlines: hidden + faded under a slab
        pts_ = cell_outline(r, 0.0)
        if not under_slab(r):
            cell_m(r, layer="RCC Wall")
            continue
        for p_, q_ in zip(pts_, pts_[1:] + pts_[:1]):
            for a_, b_, hid in covered_runs(p_, q_):
                if hid:
                    hidden_outline([M(*a_), M(*b_)], closed=False)
                else:
                    ln = ms.AddLine(pt(*M(*a_)), pt(*M(*b_)))
                    ln.Layer = "RCC Wall"
    for p_, q_ in solid_faces_:
        ln = ms.AddLine(pt(*M(*p_)), pt(*M(*q_)))
        ln.Layer = "RCC Wall"
    band, _ = slab_region((0, 0, W, H), [cell_outline(r, 0.0) for r in cells], covered)   # wall band outside the slabs
    for a_, b_, c_, d_ in band:
        bd_ = rect_m(a_, b_, c_ - a_, d_ - b_, layer="hatch2")
        hatch(bd_, (), "SOLID", None, layer="hatch2", assoc=False)
        try:
            bd_.Delete()
        except Exception:
            pass
    # where a slab stops on the wall band (not at a tank face, not at another slab) its edge is a line (user
    # 2026-11-19: the slab / wall hatch boundary at the column joints and the lifting sump - EQT wall was open)
    cell_pgs_ = [cell_outline(r, 0.0) for r in cells]

    def in_poly_(px, py, p):
        ins_ = False
        for (xa, ya), (xb, yb) in zip(p, p[1:] + p[:1]):
            if (ya > py) != (yb > py) and px < xa + (py - ya) * (xb - xa) / (yb - ya):
                ins_ = not ins_
        return ins_

    def on_band(px, py):
        if not (0.0 < px < W and 0.0 < py < H):
            return False
        if any(a_ - 1e-6 <= px <= c_ + 1e-6 and b_ - 1e-6 <= py <= d_ + 1e-6 for a_, b_, c_, d_ in covered):
            return False
        return not any(in_poly_(px, py, p_) for p_ in cell_pgs_)
    STEP_ = 0.05
    for a_, b_, c_, d_ in covered:
        for (xa, ya), (xb, yb), (nx_, ny_) in (((a_, b_), (c_, b_), (0, -1)), ((c_, b_), (c_, d_), (1, 0)),
                                               ((a_, d_), (c_, d_), (0, 1)), ((a_, b_), (a_, d_), (-1, 0))):
            L_ = math.hypot(xb - xa, yb - ya)
            n_ = max(1, int(round(L_ / STEP_)))
            run_ = None
            for k_ in range(n_ + 1):
                ok_ = False
                if k_ < n_:
                    f_ = (k_ + 0.5) / n_
                    ok_ = on_band(xa + (xb - xa) * f_ + nx_ * 0.03, ya + (yb - ya) * f_ + ny_ * 0.03)
                if ok_ and run_ is None:
                    run_ = k_
                elif not ok_ and run_ is not None:
                    f0_, f1_ = run_ / n_, k_ / n_
                    if (f1_ - f0_) * L_ > 0.04:
                        ln = ms.AddLine(pt(*M(xa + (xb - xa) * f0_, ya + (yb - ya) * f0_)),
                                        pt(*M(xa + (xb - xa) * f1_, ya + (yb - ya) * f1_)))
                        ln.Layer = "RCC Wall"
                    run_ = None
    rect_m(0, 0, W, H, layer="RCC Wall")
    mo = rect_m(0, 0, W, H, layer="0", color=6)
    refresh()
    # ---------------- slabs over the biological group, the distribution tank and the RO group
    say("slabs, rooms over tanks, walkways ...")
    if sl_rects:
        for a_, b_, c_, d_ in sl_rects:                            # concrete slab, tank openings edged in yellow
            bd_ = rect_m(a_, b_, c_ - a_, d_ - b_, layer="Hidden Wall")
            hatch(bd_, (), "CONCRETE2", 9, scale=0.05 * S / 0.187, layer="Hidden Wall", transp=70, assoc=False)
            try:
                bd_.Delete()
            except Exception:
                pass
        for p_, q_ in sl_edges:
            ln = ms.AddLine(pt(*M(*p_)), pt(*M(*q_)))
            ln.Layer = "Platform"
            ln.Color = 40
    if fo:                                                         # slab of the filtration room over the RO group
        fr = cell_m(fo_rect, 0.0, layer="Hidden Wall", ltype="HIDDEN")
        hatch(fr, (), "CONCRETE2", 9, scale=0.05 * S / 0.187, layer="Hidden Wall", transp=70)
        # brick walls round the filtration room, brick hatch (user 2026-11-14, like the blower room), standing on the
        # RCC walls round the room: outer line = the walls' outer faces (user's mark-up 2026-11-14); the outline
        # follows the L where the MBR buffer / MBR tank corner is notched out (user 2026-12-03)
        ow = cell_m(fo_rect, 0.0, layer="BRICK WALL", color=32)
        iw = cell_m(fo_rect, 0.23, layer="BRICK WALL", color=32)
        hatch(ow, [iw], "ANGLE", 32, scale=0.02 * S / 0.187, layer="BRICK WALL")
    refresh()

    def lib_blocks():
        """block names of the drawing, after loading the WTT pump / blower / cooling tower library (EAKTA shapes)"""
        names_ = {doc.Blocks.Item(i_).Name for i_ in range(doc.Blocks.Count)}
        if "WTT COOLING TOWER" not in names_ and os.path.exists(PUMPLIB):
            try:
                l_ = ms.InsertBlock(pt(-1.0e6, -1.0e6), PUMPLIB, 1.0, 1.0, 1.0, 0.0)
                l_.Delete()
                names_ = {doc.Blocks.Item(i_).Name for i_ in range(doc.Blocks.Count)}
            except Exception:
                pass
        return names_
    eq_lib_on = str((plan.get("options") or {}).get("equipment", "yes")).lower() not in ("0", "no", "false", "off")
    lib_names = lib_blocks() if eq_lib_on else set()
    BLW, BLH = 1.496, 1.309                                        # WTT biological blower (EAKTA), plan m

    def room_equipment(ov, ex):
        """biological blowers in the blower room - as many as the proposal's biological system has (all but one
        working), W / S on their own layers - and the electrical panel in the panel room (user 2026-11-18, EAKTA)"""
        bb_ = plan.get("bio_blowers") or dict(qty=3, duty=2, standby=1)
        n_ = int(bb_["qty"])
        if "WTT BLOWER W" in lib_names and n_ > 0:
            vert_ = ov["h"] > ov["w"]
            L_, Wd_ = (ov["h"], ov["w"]) if vert_ else (ov["w"], ov["h"])
            # WTT blower room detail (user 2026-11-25): the blower at TRUE size in a 1.5 m slot, 1.5 m from the
            # end walls, 0.8 m apart, 2 m from the side wall carrying the room name and 1.5 m from the other
            # (smaller only when the room is too small for them)
            BW_, SL_, GP_, E_ = 0.23, 1.5, 0.8, 1.5
            in_L = L_ - 2 * BW_
            k_ = max(0.3, min(1.0, (in_L - 2 * 0.5) / (n_ * SL_ + (n_ - 1) * GP_), (Wd_ - 2 * BW_ - 1.6) / SL_))
            sl_, gp_ = SL_ * k_, GP_ * k_
            e_ = max(0.5, min(E_, (in_L - n_ * sl_ - (n_ - 1) * gp_) / 2))
            side_ = min(2.0, max(0.6, Wd_ - 2 * BW_ - sl_ - 1.5))  # the 2 m side, 1.5 m kept on the other
            ylo_ = None
            for i_ in range(n_):
                working_ = i_ < bb_["duty"]
                bn_ = "WTT BLOWER W" if working_ else "WTT BLOWER S"
                if vert_:                                           # a column along the room, label along the wall
                    cy_ = ov["y"] + ov["h"] - BW_ - e_ - sl_ / 2 - i_ * (sl_ + gp_)
                    cx_ = ov["x"] + BW_ + side_ + sl_ / 2
                else:                                               # a row; the 2 m side at the bottom (names above)
                    cx_ = ov["x"] + BW_ + e_ + sl_ / 2 + i_ * (sl_ + gp_)
                    cy_ = ov["y"] + BW_ + side_ + sl_ / 2
                x0_, y0_ = cx_ - BLW * k_ / 2, cy_ - BLH * k_ / 2
                ms.InsertBlock(pt(*M(x0_, y0_)), bn_, k_, k_, k_, 0.0)
                t_ = ms.AddText("(W)" if working_ else "(S)", pt(*M(x0_ - 0.5, cy_ - 0.09)), 0.18)
                try:
                    t_.Layer = "wORKING" if working_ else "sTANDBY"
                except Exception:
                    pass
                ylo_ = y0_ if ylo_ is None else min(ylo_, y0_)
                # each blower's own name beside it, two lines (EAKTA, user 2026-11-18)
                ROM_ = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
                nm2_ = ("Biological", "Blower-" + (ROM_[i_] if i_ < len(ROM_) else str(i_ + 1)))
                thb_ = 0.3
                if vert_:                                          # turned, right of the blower
                    xr_ = cx_ + BLW * k_ / 2 + 0.3
                    for j_, s_ in enumerate(nm2_):
                        text_c(*M(xr_ + thb_ * (0.6 + 1.4 * j_), cy_), s_, thb_, "text c", 7, math.pi / 2)
                else:                                              # above the blower
                    yt_ = cy_ + BLH * k_ / 2 + 0.3
                    for j_, s_ in enumerate(nm2_):
                        text_c(*M(cx_, yt_ + thb_ * (0.6 + 1.4 * (1 - j_))), s_, thb_, "text c", 7)
            # the equipment name under the blowers (user 2026-11-18)
            cxl_ = ov["x"] + ov["w"] * 0.6 if vert_ else ov["x"] + ov["w"] / 2
            text_c(*M(cxl_, (ov["y"] + ylo_) / 2), "Air Blower %dW + %dS" % (bb_["duty"], n_ - bb_["duty"]),
                   0.22, "text c", 7)
        if ex is not None and "WTT ELEC PANEL" in lib_names:          # panel along the top wall of its room
            kp_ = min(2.0, (max(ex["w"], ex["h"]) - 0.9) / 1.531)  # double size (user 2026-11-18)
            pw_, ph_ = 1.531 * kp_, 0.306 * kp_
            if ex["w"] >= ex["h"]:
                ms.InsertBlock(pt(*M(ex["x"] + (ex["w"] - pw_) / 2, ex["y"] + ex["h"] - 0.45 - ph_)), "WTT ELEC PANEL", kp_, kp_, kp_, 0.0)
            else:                                                  # tall room: panel turned along its side wall
                ms.InsertBlock(pt(*M(ex["x"] + ex["w"] - 0.45, ex["y"] + (ex["h"] - pw_) / 2)), "WTT ELEC PANEL", kp_, kp_, kp_, math.pi / 2)

    # blower + electrical room: brick walls, centred on the biological pair
    for ov in plan.get("overlays") or []:
        if ov["name"] == "Blower Room":
            ex = next((o for o in plan["overlays"] if o["name"] == "Electrical Panel Room"), None)
            rooms = [ov] + ([ex] if ex else [])
            x0_, y0_ = min(o["x"] for o in rooms), min(o["y"] for o in rooms)
            w_, h_ = max(o["x"] + o["w"] for o in rooms) - x0_, max(o["y"] + o["h"] for o in rooms) - y0_
            ow = rect_m(x0_, y0_, w_, h_, layer="BRICK WALL", color=32)
            iw = rect_m(x0_ + 0.23, y0_ + 0.23, w_ - 0.46, h_ - 0.46, layer="BRICK WALL", color=32)
            hatch(ow, [iw], "ANGLE", 32, scale=0.02 * S / 0.187, layer="BRICK WALL")
            if ex:                                                 # partition on the shared edge (side by side or stacked)
                # the partition is a brick wall too (user 2026-11-24 mark-up): 0.23 m, hatched like the outer walls
                if abs(ex["y"] - ov["y"]) < 1e-6:
                    xs_ = ex["x"] + ex["w"] if ex["x"] < ov["x"] else ex["x"]
                    pw_ = rect_m(xs_ - 0.115, y0_ + 0.23, 0.23, h_ - 0.46, layer="BRICK WALL", color=32)
                else:
                    ys_ = ex["y"] + ex["h"] if ex["y"] < ov["y"] else ex["y"]
                    pw_ = rect_m(x0_ + 0.23, ys_ - 0.115, w_ - 0.46, 0.23, layer="BRICK WALL", color=32)
                hatch(pw_, (), "ANGLE", 32, scale=0.02 * S / 0.187, layer="BRICK WALL")
                # room name in the free strip beside the panel, fitted inside the brick walls
                # (user 2026-11-19: the name overlapped the panel and the walls)
                wide_ = ex["w"] >= ex["h"]
                fx0_, fy0_ = ex["x"] + 0.23 + 0.1, ex["y"] + 0.23 + 0.1
                fx1_, fy1_ = ex["x"] + ex["w"] - 0.23 - 0.1, ex["y"] + ex["h"] - 0.23 - 0.1
                if "WTT ELEC PANEL" in lib_names:
                    kp_ = min(2.0, (max(ex["w"], ex["h"]) - 0.9) / 1.531)
                    if wide_:
                        fy1_ = ex["y"] + ex["h"] - 0.45 - 0.306 * kp_ - 0.1
                    else:
                        fx1_ = ex["x"] + ex["w"] - 0.45 - 0.306 * kp_ - 0.1
                L_ = (fx1_ - fx0_) if wide_ else (fy1_ - fy0_)     # room along the text
                T_ = (fy1_ - fy0_) if wide_ else (fx1_ - fx0_)     # room across the text
                cxe, cye = M((fx0_ + fx1_) / 2, (fy0_ + fy1_) / 2)
                he_ = min(1.6 * S, 0.45 * T_)
                te_ = ms.AddText("Electrical Panel Room", pt(cxe, cye), he_)
                try:
                    lo_, hi_ = te_.GetBoundingBox()
                    len_ = max(1e-6, hi_[0] - lo_[0])
                    if len_ > 0.92 * L_:
                        he_ *= 0.92 * L_ / len_
                        te_.Height = he_
                except Exception:
                    pass
                te_.Delete()
                text_c(cxe, cye, "Electrical Panel Room", he_, "text c", 5, 0.0 if wide_ else math.pi / 2)
            blw_in = eq_lib_on and "WTT BLOWER W" in lib_names
            if ov["h"] > ov["w"]:                                  # long side vertical: label along it
                # with the blowers in the room the label runs along its wall (left of the blowers)
                cxb, cyb = M(ov["x"] + (0.75 if blw_in else ov["w"] / 2), ov["y"] + ov["h"] / 2)
                text_c(cxb, cyb, "Biological Blower Room" if blw_in else "Biological Blower", 1.9 * S, "text c", 5, math.pi / 2)
            else:
                # (blowers in the room: in the 2 m strip under them - their names stand above them, 2026-11-25)
                cxb, cyb = M(ov["x"] + ov["w"] / 2, ov["y"] + (0.23 + 0.45 if blw_in else ov["h"] * 0.85))
                text_c(cxb, cyb, "Biological Blower Room" if blw_in else "Biological Blower", 1.9 * S, "text c", 5)
            if eq_lib_on:
                room_equipment(ov, ex)
    refresh()
    # ---------------- every tank: outline detail, balloon, name + size where it fits
    bscale = S / 0.16

    # cooling tower mounting pillars (user's Prombt-4, 2026-11-16): 0.3 m grey pillars, each tower a magenta box
    # with its diagonals between the pillar faces; CT-I inside a 150 mm brick wall 300 mm clear of the pillars
    for ov in plan.get("overlays") or []:
        if ov.get("kind") != "ct":
            continue
        P_, A_, B_, n_ = ov["P"], ov["A"], ov["B"], int(ov["n"])
        vert = ov["vert"]

        def at(s_, c_):                                            # s_ along the tower row, c_ across it (plan m)
            return (ov["x"] + c_, ov["y"] + s_) if vert else (ov["x"] + s_, ov["y"] + c_)
        ct_blk = "WTT COOLING TOWER" in lib_names
        # with the WTT cooling tower shape (its own corner brackets = the mounting) no separate pillars (user
        # 2026-11-18: pillars removed, the exact tower shape only)
        for i in range(0 if ct_blk else n_ + 1):
            for c0 in (0.0, P_ + A_):
                xa, ya = at(i * (P_ + B_), c0)
                pil_ = rect_m(xa, ya, P_, P_, layer="RCC Wall")
                hatch(pil_, (), "SOLID", None, layer="hatch2")
        for i in range(n_):
            (xa, ya), (xb, yb) = at(P_ + i * (P_ + B_), P_), at(P_ + i * (P_ + B_) + B_, P_ + A_)
            x0c, y0c, x1c, y1c = min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)
            if ct_blk:
                # the WTT cooling tower (EAKTA shape) standing on its pillars: it spans the pillar square, its
                # corners on the pillars (user 2026-11-18)
                # the whole EAKTA tower (outer + inner frame, corner brackets, fan: 1.748 x 1.718 as drawn, user
                # 2026-11-19) spanning the tower footprint
                CTW_, CTH_ = 1.7477, 1.7179
                s_ = max(x1c - x0c, y1c - y0c) + P_
                k_ = s_ / CTW_
                cxc, cyc = (x0c + x1c) / 2, (y0c + y1c) / 2
                ms.InsertBlock(pt(*M(cxc - CTW_ * k_ / 2, cyc - CTH_ * k_ / 2)), "WTT COOLING TOWER", k_, k_, k_, 0.0)
                continue
            rect_m(x0c, y0c, x1c - x0c, y1c - y0c, layer="EQUIPMENT", color=6)
            for (p1, p2) in (((x0c, y0c), (x1c, y1c)), ((x0c, y1c), (x1c, y0c))):
                ln = ms.AddLine(pt(*M(*p1)), pt(*M(*p2)))
                ln.Layer = "EQUIPMENT"
                ln.Color = 6
        if ov.get("brick"):
            g_ = 0.30
            ow = rect_m(ov["x"] - g_ - 0.15, ov["y"] - g_ - 0.15, ov["w"] + 2 * (g_ + 0.15), ov["h"] + 2 * (g_ + 0.15), layer="BRICK WALL", color=32)
            iw = rect_m(ov["x"] - g_, ov["y"] - g_, ov["w"] + 2 * g_, ov["h"] + 2 * g_, layer="BRICK WALL", color=32)
            hatch(ow, [iw], "ANGLE", 32, scale=0.02 * S / 0.187, layer="BRICK WALL")
        nm_ = ov["name"] + (f" ({n_} Nos)" if n_ > 1 else "")
        rot_ = vert and n_ > 1
        if ct_blk:                                                 # tower drawn: its name just below the pillars
            th_ = 0.22
            # below the brick wall round it when it has one - never on the wall (user 2026-12-07, image 216)
            tx_, ty_ = M(ov["x"] + ov["w"] / 2, ov["y"] - (0.45 + 0.12 + th_ / 2 if ov.get("brick") else 0.3))
            text_c(tx_, ty_, nm_, th_, "text c", 6)
            tw_ = len(nm_) * CW * th_                              # the diffusers keep clear of it
            lab_boxes_.append((tx_ - tw_ / 2 - 0.15, ty_ - th_ / 2 - 0.15, tx_ + tw_ / 2 + 0.15, ty_ + th_ / 2 + 0.15))
        else:
            tx_, ty_ = M(ov["x"] + ov["w"] / 2, ov["y"] + ov["h"] / 2)
            th_ = min(0.3, (ov["h"] if rot_ else ov["w"]) * 0.85 / (len(nm_) * 0.62))
            text_c(tx_, ty_ + (0 if rot_ else 0.25), nm_, th_, "text c", 6, math.pi / 2 if rot_ else 0.0)
    refresh()

    LAUN, LAUN_T = 0.3, 0.15                                       # launder: 0.3 m clear from the wall + 0.15 m wall

    def launder_sides(u, r):
        """overflow launder sides of a hopper tank (user 2026-11-16): lamella settler - one side, on the MBR buffer
        tank wall (else the side away from the biological tanks); CRS lamella - one side, on the biological tank
        wall; sludge thickener - all four sides"""
        if u["key"] not in ("lam", "crs"):
            return ("l", "r", "b", "t")

        def touch(keys):
            out = []
            for v in units:
                if v["key"] not in keys:
                    continue
                for n in v["rects"]:
                    oy = min(r["y"] + r["h"], n["y"] + n["h"]) - max(r["y"], n["y"])
                    ox = min(r["x"] + r["w"], n["x"] + n["w"]) - max(r["x"], n["x"])
                    if oy > 0.3 and abs(n["x"] - (r["x"] + r["w"] + t)) < 0.05:
                        out.append(("r", oy))
                    if oy > 0.3 and abs(n["x"] + n["w"] - (r["x"] - t)) < 0.05:
                        out.append(("l", oy))
                    if ox > 0.3 and abs(n["y"] - (r["y"] + r["h"] + t)) < 0.05:
                        out.append(("t", ox))
                    if ox > 0.3 and abs(n["y"] + n["h"] - (r["y"] - t)) < 0.05:
                        out.append(("b", ox))
            return max(out, key=lambda s: s[1])[0] if out else None
        bio_ = touch(("bio",))
        if u["key"] == "crs":
            s_ = bio_ or touch(("lam", "dt", "lft")) or "l"
        else:
            s_ = touch(("mbrbuf", "uvf")) or touch(("mbr", "rofeed", "pump", "bw")) or {"l": "r", "r": "l", "t": "b", "b": "t"}.get(bio_, "r")
        return (s_,)

    def launder_rest(u, r):                                        # tank area left beside / inside the launder
        d = LAUN + LAUN_T
        x0, y0, x1, y1 = r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]
        for s_ in launder_sides(u, r):
            if s_ == "l":
                x0 += d
            elif s_ == "r":
                x1 -= d
            elif s_ == "b":
                y0 += d
            else:
                y1 -= d
        return x0, y0, x1, y1

    def label_in(u, k):
        """Label inputs of rect k of unit u: model corner + free w x h (its `lab` part, clear of the DAF, inside a
        hopper's inner outline), name, short name, clear-size text, whether a room covers it, whether `lab` was used."""
        r = u["rects"][k]
        size_txt = f"{r['w']:.2f} x {r['h']:.2f} m"
        had_lab = bool(r.get("lab"))
        if had_lab:
            lx_, ly_, lw_, lh_ = r["lab"]
            r = dict(r, x=lx_, y=ly_, w=lw_, h=lh_)
        x, y, w, h = r["x"], r["y"], r["w"] - (U_daf_L(plan) if u["key"] == "lift" and not had_lab else 0.0), r["h"]
        if u["kind"] == "hopper" and not had_lab:                  # clear of the launder and of the hopper lines:
            a_, b_, c_, d_ = launder_rest(u, r)                    # in the top triangle (user 2026-11-16)
            hw_, hh_ = c_ - a_, d_ - b_
            x, y, w, h = a_ + hw_ * 0.22, b_ + hh_ * 0.74, hw_ * 0.56, hh_ * 0.24
        nm = r.get("nm") or u["name"] + (f" - {k + 1}" if len(u["rects"]) > 1 else "")
        under = any(o["name"] == "Blower Room" and o["x"] - 4 < r["x"] < o["x"] + o["w"] and o["y"] < r["y"] + r["h"] / 2 < o["y"] + o["h"]
                    for o in plan.get("overlays") or [])
        alt_ = r.get("short")
        if not alt_:                                               # "Sludge Return Sump (SRS)" -> "SRS"
            m_ = re.search(r"\(([A-Z]{2,5})\)", nm)
            alt_ = m_.group(1) if m_ else None
        return M(x, y), w, h, nm, alt_, size_txt, under, had_lab
    eq_on = os.path.exists(EQLIB) and str((plan.get("options") or {}).get("equipment", "yes")).lower() not in ("0", "no", "false", "off")
    # pump room equipment spread over the filtration room on the RO feed / permeate tanks (user 2026-11-18 mark-up)
    ro_spread = None
    n_cip_ = max(1, int(plan.get("cip_skids") or 1))
    floor_eq_ = []                   # plan boxes of the filtration equipment standing over the sludge band (2026-11-24)

    def free_part(r, boxes_):
        """the biggest part [x, y, w, h] of cell r clear of the boxes that overlap it (None: nothing overlaps)"""
        hit_ = [b for b in boxes_ if b[0] < r["x"] + r["w"] and b[2] > r["x"] and b[1] < r["y"] + r["h"] and b[3] > r["y"]]
        if not hit_:
            return None
        x0_, y0_, x1_, y1_ = r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]
        bx0_, by0_ = min(b[0] for b in hit_), min(b[1] for b in hit_)
        bx1_, by1_ = max(b[2] for b in hit_), max(b[3] for b in hit_)
        cands_ = [(x0_, y0_, x1_ - x0_, by0_ - 0.1 - y0_), (x0_, by1_ + 0.1, x1_ - x0_, y1_ - by1_ - 0.1),
                  (x0_, y0_, bx0_ - 0.1 - x0_, y1_ - y0_), (bx1_ + 0.1, y0_, x1_ - bx1_ - 0.1, y1_ - y0_)]
        cands_ = [c for c in cands_ if c[2] >= 1.0 and c[3] >= 1.0]
        if not cands_:
            return [x0_, y0_, 0.0, 0.0]
        return [round(v, 3) for v in max(cands_, key=lambda c: c[2] * c[3])]

    def narrow_perm(P_):
        """RO permeate floor that is a tall narrow column (layout9): the CIP skids and the dosing tanks are
        stacked up it rather than set side by side across a wide row"""
        return bool(P_) and P_["w"] < 3.5 and P_["h"] >= 4.5

    def cip_box(P_, arm_lab=False):
        """plan x0, x1, y1 of the CIP skids at the top left of the RO permeate floor P_: the WTT CIP block upright
        as drawn (CIP_W x CIP_H m, user 2026-11-24 sample), true size or smaller to fit the floor, the second skid
        mirrored beside the first; never into a tank standing in the floor (RO reject tank). arm_lab: the
        permeate's name goes on the arm over its corner reject tank - no room kept beside the skids for it"""
        # layout9: the permeate is a TALL NARROW column, so the skids take its full width (its name is drawn
        # upright on the tank itself, no room has to be kept beside them) - user 2026-12-03
        narrow_ = narrow_perm(P_)
        mg_ = 0.05 if narrow_ else 0.4
        xlim_ = P_["x"] + P_["w"] - mg_
        for q in (q for v in units if v["key"] not in ("roperm", "rofeed") and v.get("kind") in ("tank", "hopper")
                  for q in v.get("rects") or []):
            if q["x"] > P_["x"] + 0.5 and q["x"] < xlim_ and q["y"] < P_["y"] + P_["h"] and q["y"] + q["h"] > P_["y"]:
                xlim_ = min(xlim_, q["x"] - t - (0.15 if arm_lab else 0.45))   # 0.45: the name stands upright here
        # the skids stand on the permeate row from 0.35 m above its bottom wall, reaching up past the row's top
        # wall beside the RO skid when the row is low (user 2026-11-25: never over the brick wall into the band)
        hmax_ = P_["h"] + t - 0.15
        # 1.0 m kept right of the skids for the permeate tank's upright number / name
        res_ = 0.0 if (arm_lab or narrow_) else 1.0
        k_ = max(0.3, min(1.0, hmax_ / CIP_H, (xlim_ - P_["x"] - mg_ - res_) / (n_cip_ * CIP_W)))
        return P_["x"] + mg_, P_["x"] + mg_ + n_cip_ * CIP_W * k_, P_["y"] + 0.35 + CIP_H * k_

    def perm_arm(P0):
        """height of the RO permeate tank's arm over a reject tank set into its bottom-right corner (0: none)"""
        nh_ = ((P0 or {}).get("notches") or {}).get("br")
        return (P0["h"] - nh_[1]) if nh_ else 0.0
    if eq_on and any(o["name"].startswith("Filtration Room") for o in plan.get("overlays") or []) \
            and any(u["key"] == "pump" for u in units):
        F_r = next((q for u in units if u["key"] == "rofeed" for q in u.get("rects") or []), None)
        P_r = next((q for u in units if u["key"] == "roperm" for q in u.get("rects") or []), None)

        def zone_(q):
            """the equipment floor of a tank row: the cell before a tank was cut back to its calculated volume (the
            rest of the row is slab under the filtration room, 2026-11-20)"""
            if q and (q.get("floor") or q.get("zone")):          # floor: the band under the RO tanks counts too
                zx, zy, zw, zh = q.get("floor") or q["zone"]
                return dict(q, x=zx, y=zy, w=zw, h=zh)
            return q
        F0_, P0_ = F_r, P_r                                # the tank cells themselves (they carry the name labels)
        F_r, P_r = zone_(F_r), zone_(P_r)
        # permeate | reject in one row: the permeate is narrower.  layout9 (user 2026-12-03): the permeate is a
        # tall narrow column beside the feed tank - the skids / dosing tanks stack up it, so it counts too
        if F_r and P_r and F_r["w"] > 6.0 and (P_r["w"] > 3.0 or narrow_perm(P_r)):
            ro_spread = (F_r, P_r)
            # narrow floor (tank cut back to its calculated volume, 2026-11-20): the MBR backwash tank (degasser on it)
            # stands in the strip the 7 m RO skid lies in - the skid then goes above it, the tank name below the skid
            bw0_ = next((q for u in units if u["key"] == "bw" for q in u.get("rects") or []), None)
            try:
                skw_ = 3.5 if float(plan.get("Q") or 0.0) > 1000.0 else 2.0
            except (TypeError, ValueError):
                skw_ = 2.0
            if bw0_ and bw0_["x"] < F_r["x"] + 0.6 + 7.0 + 0.3 and bw0_["y"] < F_r["y"] + 0.5 + skw_ + 0.3 \
                    and bw0_["y"] + bw0_["h"] > F_r["y"]:
                up_ = bw0_["y"] + bw0_["h"] + t + 0.3 - F_r["y"]
                if F_r["h"] >= up_ + skw_ + 0.45:
                    F_r["skid_up"] = up_
                    wl_ = bw0_["x"] - t - F_r["x"] - 0.4
                    if wl_ >= 2.5 and not F0_.get("lab"):
                        F0_["lab"] = [F_r["x"] + 0.2, F_r["y"] + 0.1, wl_, up_ - 0.3]
            if bw0_ and not F0_.get("lab") and bw0_["y"] + bw0_["h"] >= F0_["y"] + F0_["h"] - 0.05 \
                    and bw0_["x"] > F0_["x"] + 3.0:
                # backwash tank (degasser on it) in the top-right corner, under the MBR tanks (user 2026-11-25): the
                # RO feed name in the top-left part, above the RO skid, clear of the degasser's balloon
                y0l_ = F_r["y"] + F_r.get("skid_up", 0.5) + skw_ + 0.6
                x0l_ = F0_["x"] + 0.2
                wl_, hl_ = bw0_["x"] - t - 0.9 - x0l_, F0_["y"] + F0_["h"] - 0.1 - y0l_
                if wl_ >= 2.0 and hl_ >= 1.2:
                    F0_["lab"] = [x0l_, y0l_, wl_, hl_]
            nt_ = (P0_.get("notches") or {}).get("tr")
            if nt_ and not P0_.get("lab"):
                # WTT RO arrangement 03 (user 2026-11-26): the permeate at the foot of the pump-room column with the
                # reject in its top-right corner - its name in the part under the reject, the balloon beside it
                # (the CIP skids and dosing tanks stand in the lower part: the name goes left of the reject first)
                wl_, hl_ = P0_["w"] - nt_[0] - 0.2, P0_["h"] - nt_[1] - 0.2
                if wl_ >= 1.5 and nt_[1] - 0.2 >= 0.9:
                    P0_["lab"] = [P0_["x"] + 0.1, P0_["y"] + P0_["h"] - nt_[1] + 0.1, wl_, nt_[1] - 0.2]
                elif hl_ >= 0.9 and P0_["w"] >= 2.0:
                    P0_["lab"] = [P0_["x"] + 0.15, P0_["y"] + 0.1, P0_["w"] - 0.3, hl_]
            if P0_.get("zone") and not P0_.get("lab"):
                # RO permeate tank cut back to its calculated volume: its name at the bottom left of the floor, under
                # the CIP skid (the dosing tanks stand where the name used to go)
                P0_["lab"] = [P_r["x"] + 0.2, P_r["y"] + 0.1, min(4.4, 0.45 * P_r["w"]), max(1.2, 0.45 * P_r["h"])]
            arm_lab_ = perm_arm(P0_) >= 0.75             # name on the arm over the corner reject (2026-11-25)
            cx0_, cx1_, cy1_ = cip_box(P_r, arm_lab_)
            cip_on_tank_ = cy1_ > P0_["y"] + 0.3 and cy1_ - CIP_H < P0_["y"] + P0_["h"]
            if not P0_.get("lab") and cip_on_tank_:
                # CIP skids upright at the left of the RO permeate floor (user 2026-11-24 sample): the tank's name
                # right of them and of their name, above a tank standing in the floor's corner (RO reject tank)
                T_ = P0_                                     # the tank itself (the floor may run on over the band)
                lx0_ = cx1_ + 0.15                           # (the skids' name is under them)
                ly0_ = T_["y"] + 0.1
                for q in (q for v in units if v["key"] not in ("roperm", "rofeed") for q in v.get("rects") or []):
                    if q["x"] < T_["x"] + T_["w"] and q["x"] + q["w"] > lx0_ and q["y"] < T_["y"] + T_["h"] \
                            and q["y"] + q["h"] > T_["y"]:
                        ly0_ = max(ly0_, q["y"] + q["h"] + t + 0.1)
                hmin_ = 0.62 if arm_lab_ else 0.9           # (the arm: balloon beside the name)
                if T_["x"] + T_["w"] - 0.1 - lx0_ >= 0.8 and T_["y"] + T_["h"] - 0.08 - ly0_ >= hmin_:
                    P0_["lab"] = [lx0_, ly0_, T_["x"] + T_["w"] - 0.1 - lx0_, T_["y"] + T_["h"] - 0.08 - ly0_]
            if F0_.get("floor") or P0_.get("floor"):
                # the filtration room floor runs on over the sludge band (user 2026-11-24 sample): the RO skid and the
                # CIP skids stand there - the press area / chemical store under them keep their names and their own
                # equipment in the part left clear (the dosing tanks are added at drawing time)
                su_ = F_r.get("skid_up", 0.5)
                floor_eq_[:] = [(F_r["x"] + 0.6, F_r["y"] + su_, F_r["x"] + 0.6 + min(7.0, F_r["w"] - 1.2),
                                 F_r["y"] + su_ + min(skw_, 0.5 * F_r["h"]) + 0.45)]
                cx0_, cx1_, cy1_ = cip_box(P_r, arm_lab_)
                floor_eq_.append((cx0_, cy1_ - CIP_H * (cx1_ - cx0_) / (n_cip_ * CIP_W) - 0.5, cx1_, cy1_))
                for u in units:
                    if u["key"] not in ("dew", "bulk"):
                        continue
                    for r in u.get("rects") or []:
                        fr_ = free_part(r, floor_eq_)
                        if fr_ is not None and fr_[2] > 0:
                            # name band at the top of the clear part (the equipment is drawn under it)
                            lb_ = min(1.0 if (u["key"] == "dew" and r["h"] < 7.0) else 2.2, fr_[3])
                            r["lab"] = [fr_[0], round(fr_[1] + fr_[3] - lb_, 3), fr_[2], lb_]
            for q0, q, x0f, y0f in ((F0_, F_r, 0.45, 0.3), (P0_, P_r, 0.55, 0.42)):   # names move right, clear of the skids
                if q0.get("floor") and not q0.get("lab"):
                    continue                             # floor of its own (sludge band / pump room): own cell label
                if not q0.get("lab"):
                    q0["lab"] = [q["x"] + x0f * q["w"], q["y"] + y0f * q["h"], (0.83 - x0f) * q["w"], (0.95 - y0f) * q["h"]]
    mf_ = bool(plan.get("mf_scheme"))
    if eq_on and mf_:
        # MF scheme (WTT-0906, user 2026-11-20): names clear of the MF skid / degasser / dosing tanks (MF feed tank,
        # top right), of the RO skid standing on the RO permeate tank (above it) and of the CIP skids (RO feed, right)
        for u in units:
            for r in u.get("rects") or []:
                if u["key"] == "mff":
                    r["lab"] = [r["x"] + 0.45 * r["w"], r["y"] + r["h"] - 2.4, 0.55 * r["w"], 2.4]
                elif u["key"] == "roperm":
                    nh_ = ((r.get("notches") or {}).get("tr") or [0.0, 0.0])[1]
                    r["lab"] = [r["x"], r["y"] + 8.2, r["w"], max(1.5, r["h"] - 8.2 - nh_)]
                elif u["key"] == "rofeed" and r["w"] > 7.0:
                    r["lab"] = [r["x"] + 5.4, r["y"], r["w"] - 5.4, r["h"]]
    if eq_on:                                                      # name band clear of the equipment placed below
        for u in units:
            for r in u.get("rects") or []:
                if u["key"] == "lift" and r.get("lab") and abs(r["lab"][1] - r["y"]) < 0.2 and r["lab"][3] >= 3.4:
                    # the sump's name band starts at its floor corner, where the lifting pumps stand: above
                    # them (user 2026-12-07, image 216)
                    r["lab"] = [r["lab"][0], r["lab"][1] + 1.6, r["lab"][2], r["lab"][3] - 1.6]
                if r.get("lab"):
                    continue
                if u["key"] == "dew" and r["h"] < 7.0 and "BELT" not in u["name"].upper():
                    # low screw press area (user 2026-11-25, image 109): balloon beside the name in a 1 m band right
                    # under the top wall (the brick wall of the filtration room above it)
                    r["lab"] = [r["x"], r["y"] + r["h"] - 1.0, r["w"], 0.95]
                elif u["key"] in ("pump", "dew", "bulk"):
                    r["lab"] = [r["x"], r["y"] + r["h"] - 2.2, r["w"], 2.2]
                elif u["key"] == "mbr" and not u.get("stacks"):            # old MBR3 picture: label beside it
                    r["lab"] = [r["x"] + r["w"] * 0.55, r["y"], r["w"] * 0.45, r["h"]]
                elif u["key"] == "srs" and r["w"] < 3.0 and r["h"] <= 2.4:
                    # minimum-size sump (2 x 2 m, user 2026-11-20): the SRS pumps and their label fill it - its number
                    # and name go just under it, in the corner of the press / chemical store area below
                    below_ = next((q for v in units if v["key"] in ("dew", "bulk") for q in v.get("rects") or []
                                   if abs(q["y"] + q["h"] + t - r["y"]) < 0.1 and q["x"] <= r["x"] + 0.05
                                   and q["x"] + q["w"] >= r["x"] + 3.2 and q["w"] >= 7.0 and q["h"] >= 3.5), None)
                    if below_:
                        r["lab"] = [r["x"] + 0.1, r["y"] - t - 1.35, 3.1, 1.25]
                    elif r["y"] + r["h"] >= H - t - 0.05:           # sump on the block's top wall: just above the block
                        r["lab"] = [r["x"] - 0.4, H + 0.1, 3.2, 1.25]
                    else:                                          # else on the platform slab beside it
                        side_ = next((o for o in plan.get("overlays") or [] if o.get("kind") == "slab"
                                      and abs(o["x"] - (r["x"] + r["w"] + t)) < 0.1 and o["w"] >= 1.2
                                      and o["y"] <= r["y"] + 0.1 and o["y"] + o["h"] >= r["y"] + r["h"] - 0.1), None)
                        # sump standing in the biological tank's corner (WTT sample arrangement): just under it, on
                        # the biological tank (the diffusers keep clear of label boxes)
                        bio_ = next((q for v in units if v["key"] == "bio" for q in v.get("rects") or []
                                     if q["x"] <= r["x"] - 0.8 and q["x"] + q["w"] >= r["x"] + r["w"] - 0.05
                                     and q["y"] + q["h"] >= r["y"] + r["h"] - 0.05 and q["y"] <= r["y"] - t - 1.5), None)
                        # sump right under the lamella settler (sludge column, user 2026-11-24): its number and name
                        # on the settler's bottom strip (the plate pack keeps an island clear)
                        lam_ = next((q for v in units if v["key"] == "lam" for q in v.get("rects") or []
                                     if abs(q["y"] - (r["y"] + r["h"] + t)) < 0.1 and q["x"] <= r["x"] + 0.05
                                     and q["x"] + q["w"] >= r["x"] + r["w"] - 0.05 and q["h"] >= 4.0), None)
                        if side_:
                            r["lab"] = [side_["x"] + 0.05, r["y"], side_["w"] - 0.1, r["h"]]
                        elif bio_:
                            r["lab"] = [r["x"] - 0.8, r["y"] - t - 1.35, r["w"] + 0.8, 1.25]
                        elif (lam_ or plan.get("layout7") or plan.get("layout9")) and r["w"] - 1.65 >= 0.9:
                            # (user 2026-11-25: the name stays IN the SRS - right of its pumps and their (W) / (S),
                            # whose label is under them; "SRS" in readable text, the balloon over it)
                            r["lab"] = [r["x"] + 1.65, r["y"] + 0.05, r["w"] - 1.7, r["h"] - 0.1]
                elif u["key"] in ("srs", "eqt") and r["w"] < SMALL_W and r["h"] > 2.4:
                    # narrow tank with submersible pumps at the top (+ their label under them): its own label below
                    r["lab"] = [r["x"], r["y"], r["w"], r["h"] - 1.75]
    for u in units:
        if u["key"] != "eqt":
            continue
        for r in u.get("rects") or []:
            # cooling tower standing in it inside a brick wall: the name below the tower (and below the tower's own
            # name when that is written under it), so the diffusers keep clear of it and nothing runs over the
            # brick wall (user 2026-12-07, image 216)
            ct_ = next((o for o in plan.get("overlays") or [] if o.get("kind") == "ct" and o.get("brick")
                        and r["x"] < o["x"] < r["x"] + r["w"] and r["y"] < o["y"] < r["y"] + r["h"]), None)
            if r.get("lab") or not ct_:
                continue
            y1_ = ct_["y"] - 0.45 - (0.12 + 0.22 + 0.25 if "WTT COOLING TOWER" in lib_names else 0.2)
            y0_ = r["y"] + 0.6 + (1.5 if eq_on else 0.3)         # above the Bio Feed pumps in its bottom corner
            if y1_ - y0_ < 1.6:
                y0_ = r["y"] + 0.9
            if y1_ - y0_ >= 1.6:
                r["lab"] = [r["x"] + 0.9, y0_, r["w"] - 1.8, y1_ - y0_]
    for u in units:
        if u["key"] == "mee":
            continue
        say(f"  {u['sno']} {u['name']}")
        group = {}
        if len(u["rects"]) > 1:                                    # tanks of one unit: same name style and text height
            fl = []
            for k in range(len(u["rects"])):
                _, w_l, h_l, nm_l, alt_l, sz_l, und_l, _ = label_in(u, k)
                fl.append(None if und_l else fit_label(nm_l, sz_l, w_l, h_l, S, 0.375 * bscale, alt=alt_l))
            if all(fl):
                group = dict(force_alt=any(f_[5] for f_ in fl), max_th=min(f_[1] for f_ in fl), max_rb=min(f_[4] for f_ in fl))
        for k, r in enumerate(u["rects"]):
            refresh()
            x0_, y0_ = M(r["x"], r["y"])
            if u["key"] == "daf":
                # DAF tank as the designer's DAF plan (user 2026-11-12, 5.00 x 2.00 m reference): grey wall band,
                # baffle lines at 0.30 | 0.90 | 0.20 | 0.90 | 0.20 | 0.90 | 0.20 | 0.90 | 0.20 | 0.30 m of 5.00 m
                # (scaled to the tank length), two drain points, "DAF Tank" along the outlet compartment
                # standing tank (h > w): length along y, inlet at the top, outlet compartment at the bottom on the
                # wall shared with the equalization tank (user 2026-11-12); lying tank: inlet left, outlet right
                vert = r["h"] > r["w"]
                Lr, Wr = (r["h"], r["w"]) if vert else (r["w"], r["h"])
                wt = 0.2                                           # shell OUTSIDE the given inside size (civil_dwg DAF_WALL)
                ob = rect_m(r["x"], r["y"], r["w"], r["h"], layer="RCC Wall")
                ib = rect_m(r["x"] + wt, r["y"] + wt, r["w"] - 2 * wt, r["h"] - 2 * wt, layer="RCC Wall")
                hatch(ob, [ib], "SOLID", None, layer="hatch2")
                k5 = Lr / 5.0

                def at(s_, c_):                                    # s_ along the flow from the inlet, c_ across it
                    return (x0_ + c_, y0_ + Lr - s_) if vert else (x0_ + s_, y0_ + c_)
                for sb in (0.3, 1.2, 1.4, 2.3, 2.5, 3.4, 3.6, 4.5, 4.7):
                    ln = ms.AddLine(pt(*at(sb * k5, wt)), pt(*at(sb * k5, Wr - wt)))
                    ln.Layer = "RCC Wall"
                for sc in (1.3, 3.5):                              # drain points
                    try:
                        cc = ms.AddCircle(pt(*at(sc * k5, Wr / 2)), 0.06)
                        cc.Layer = "RCC Wall"
                    except Exception:
                        pass
                tx_, ty_ = at(4.05 * k5, Wr / 2)
                text_c(tx_, ty_, "DAF Tank", min(0.3, (Wr - 2 * wt) * 0.13), "text c", 5, 0.0 if vert else math.pi / 2)
            elif u.get("nested"):                                  # screener channel inside the lifting sump
                rect_m(r["x"], r["y"], r["w"], r["h"], layer="RCC Wall")
            if u["key"] == "screener" and r.get("shell"):
                # the screener channel's own outer wall inside the lifting sump, right side + bottom (user
                # 2026-12-07, image 215), grey like the RCC walls it joins
                ts_ = float(r["shell"])
                X0, Y0, X1, Y1 = r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]
                sw_ = poly([M(X0, Y0 - ts_), M(X1 + ts_, Y0 - ts_), M(X1 + ts_, Y1), M(X1, Y1), M(X1, Y0), M(X0, Y0)])
                sw_.Layer = "RCC Wall"
                hatch(sw_, (), "SOLID", None, layer="hatch2")
            if u["kind"] == "hopper":
                # overflow launder 0.3 m from the wall, 0.15 m launder wall (grey like the RCC walls); the pyramid
                # hopper in the rest of the tank (user 2026-11-16)
                sides = launder_sides(u, r)
                X0, Y0, X1, Y1 = r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]
                if len(sides) == 4:
                    ob = rect_m(X0 + LAUN, Y0 + LAUN, r["w"] - 2 * LAUN, r["h"] - 2 * LAUN, layer="RCC Wall")
                    ib = rect_m(X0 + LAUN + LAUN_T, Y0 + LAUN + LAUN_T, r["w"] - 2 * (LAUN + LAUN_T), r["h"] - 2 * (LAUN + LAUN_T), layer="RCC Wall")
                    hatch(ob, [ib], "SOLID", None, layer="hatch2")
                else:
                    s_ = sides[0]
                    if s_ in ("l", "r"):
                        lx = X0 + LAUN if s_ == "l" else X1 - LAUN - LAUN_T
                        lw_ = rect_m(lx, Y0, LAUN_T, r["h"], layer="RCC Wall")
                    else:
                        ly = Y0 + LAUN if s_ == "b" else Y1 - LAUN - LAUN_T
                        lw_ = rect_m(X0, ly, r["w"], LAUN_T, layer="RCC Wall")
                    hatch(lw_, (), "SOLID", None, layer="hatch2")
                hx0, hy0, hx1, hy1 = launder_rest(u, r)
                hx0_, hy0_ = M(hx0, hy0)
                hw_, hh_ = hx1 - hx0, hy1 - hy0
                cx_, cy_ = hx0_ + hw_ / 2, hy0_ + hh_ / 2
                o = 0.15
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    ln = ms.AddLine(pt(hx0_ + (hw_ if sx > 0 else 0), hy0_ + (hh_ if sy > 0 else 0)), pt(cx_ + sx * o, cy_ + sy * o))
                    hop_lines_.append(ln)                          # trimmed at the balloon / label later
                    ln.Layer = "RCC Wall"
                hop_sq_.append((poly([(cx_ - o, cy_ - o), (cx_ + o, cy_ - o), (cx_ + o, cy_ + o), (cx_ - o, cy_ + o)]), cx_, cy_))
            if u["key"] in ("bulk", "dew"):                        # concrete floor (bulk storage, screw / belt press
                                                                   # area), same hatch as the MBR pump room
                hb = rect_m(r["x"], r["y"], r["w"], r["h"], layer="Hidden Wall")   # slab (user 2026-11-17)
                hatch(hb, (), "CONCRETE2", 9, scale=0.05 * S / 0.187, layer="Hidden Wall", transp=70, assoc=False)
                try:
                    hb.Delete()
                except Exception:
                    pass
            if u["key"] == "screener":
                # green inlet arrow into the screener channel
                ya = y0_ + r["h"] / 2
                tip = x0_ + scr_inset(max(r["w"], r["h"])) - 0.03            # tip just short of the screener
                if scr_left:
                    # EAKTA style (user 2026-11-18): the inlet line comes up along the left of the block, turns into
                    # the screener; the inlet text runs along the upright part, turned 90 deg
                    bx_ = M(0, 0)[0]
                    xv_ = bx_ - 3.0 * S
                    lv_ = (INL_W + 4.0) * S
                    lu_ = ms.AddLine(pt(xv_, ya - lv_), pt(xv_, ya))
                    lu_.Color = 3
                    ln = ms.AddLine(pt(xv_, ya), pt(tip, ya))
                    for k_, s_ in enumerate(inl_txt):              # first line outermost (turned text tops face left)
                        text_c(xv_ - (1.0 + INL_H * (0.6 + 1.4 * (len(inl_txt) - 1 - k_))) * S, ya - lv_ / 2, s_,
                               INL_H * S, "0", 3, math.pi / 2)
                else:
                    ln = ms.AddLine(pt(x0_ - 4.0 * S * 2, ya), pt(tip, ya))
                ln.Color = 3
                try:
                    so = ms.AddSolid(pt(tip, ya), pt(tip - 1.6 * S, ya + 0.55 * S), pt(tip - 1.6 * S, ya - 0.55 * S), pt(tip - 1.6 * S, ya - 0.55 * S))
                    so.Color = 3
                except Exception:
                    pass
            sno = (u.get("snos") or [u["sno"]])[k]
            if u["key"] == "daf":                                  # its name is the vertical "DAF Tank": balloon only
                if r["h"] > r["w"]:                                # standing: inlet compartment at the top
                    balloon(x0_ + r["w"] / 2, y0_ + r["h"] - 0.75 * r["h"] / 5.0, sno, bscale * 0.7)
                else:
                    balloon(x0_ + 0.75 * r["w"] / 5.0, y0_ + r["h"] / 2, sno, bscale * 0.7)
                continue
            if u["key"] == "screener" and not u.get("nested") and not r.get("lab"):
                # screener trench as the WTT-0839 EAKTA sheet (user 2026-11-18): "Screener" above the trench over
                # the screener, the balloon just past the trench's far end, both outside the trench
                Rb_ = 0.375 * bscale * 0.92
                th_s_ = 2.4 * S
                if r["w"] >= r["h"]:
                    off_ = scr_inset(r["w"])
                    sl_ = min(r["h"] * 3.01, 0.95 * (r["w"] - off_))      # screener length (frame 2.53 : 0.84)
                    text_c(x0_ + off_ + sl_ / 2, y0_ + r["h"] + t + 0.8 * S + th_s_ / 2, "Screener", th_s_, "text c", 7)
                    # past the trench end, clear below the top line of the cell beside it
                    balloon(x0_ + r["w"] + t + Rb_ + 1.2 * S, y0_ + r["h"] - Rb_ - 1.2 * S, sno, bscale * 0.8)
                else:
                    off_ = scr_inset(r["h"])
                    sl_ = min(r["w"] * 3.01, 0.95 * (r["h"] - off_))
                    yc_ = y0_ + r["h"] - off_ - sl_ / 2
                    if scr_left:
                        # wholly above the inlet arrow / the upright inlet line (user 2026-12-07, image 216)
                        yc_ = max(yc_, y0_ + r["h"] / 2 + 0.6 * S + len("Screener") * CW * th_s_ / 2)
                    text_c(x0_ - t - 0.8 * S - th_s_ / 2, yc_, "Screener", th_s_, "text c", 7, rot=math.pi / 2)
                    if r.get("shell"):
                        # channel with its own wall inside the sump: the balloon in the sump beside its bottom
                        # end, clear of both walls (user 2026-12-07, image 216)
                        Rs_ = 0.375 * bscale * 0.8
                        balloon(x0_ + r["w"] + float(r["shell"]) + Rs_ + 0.15, y0_ + Rs_ + 0.1, sno, bscale * 0.8)
                    else:
                        balloon(x0_ + r["w"] / 2, y0_ - t - Rb_ - 0.8 * S, sno, bscale * 0.8)
                continue
            if u["key"] == "clar":
                # clarifier tank of the MF scheme (WTT-0906, user 2026-11-20): the round clarifier in its RCC cell -
                # wall, launder, centre well and scraper bridge; balloon and name inside the ring
                D_ = float(u.get("D") or max(1.0, min(r["w"], r["h"]) - 1.6))
                R_ = D_ / 2.0
                Ro_ = R_ + float(u.get("wall") or 0.3)
                ccx, ccy = r["x"] + r["w"] / 2.0, r["y"] + r["h"] / 2.0
                try:
                    co_ = ms.AddCircle(pt(*M(ccx, ccy)), Ro_)
                    co_.Layer = "RCC Wall"
                    ci_ = ms.AddCircle(pt(*M(ccx, ccy)), R_)
                    ci_.Layer = "RCC Wall"
                    hatch(co_, [ci_], "SOLID", None, layer="hatch2", assoc=False)
                    for rr_, lt_ in ((R_ - 0.6, "HIDDEN"), (max(0.6, D_ * 0.08), None)):   # launder, centre well
                        c_ = ms.AddCircle(pt(*M(ccx, ccy)), rr_)
                        c_.Layer = "RCC Wall"
                        if lt_:
                            try:
                                c_.Linetype = lt_
                            except Exception:
                                pass
                    for dy_ in (-0.5, 0.5):                     # scraper bridge across the tank
                        ln_ = ms.AddLine(pt(*M(ccx - Ro_, ccy + dy_)), pt(*M(ccx + Ro_, ccy + dy_)))
                        ln_.Layer = "EQUIPMENT"
                except Exception as ex_:
                    say("clarifier: %s" % str(ex_)[:80])
                balloon(*M(ccx, ccy + R_ * 0.5), sno, bscale)
                th_c = min(0.6, R_ * 0.1)
                text_c(*M(ccx, ccy - R_ * 0.35), u["name"], th_c, "text c", 7)
                text_c(*M(ccx, ccy - R_ * 0.35 - 1.6 * th_c), "dia %.2f m" % D_, th_c * 0.8, "text c", 5)
                lab_boxes_.append((*M(ccx - R_ * 0.6, ccy - R_ * 0.35 - 2.2 * th_c), *M(ccx + R_ * 0.6, ccy + R_ * 0.5 + 1.0)))
                continue
            if u["key"] == "crs" and u["kind"] == "hopper":
                # small CRS lamella settler: the balloon at the centre of the hopper (the lamella pack and the hopper
                # lines keep clear of it, user 2026-11-19)
                hx0, hy0, hx1, hy1 = launder_rest(u, r)
                balloon(*M((hx0 + hx1) / 2, (hy0 + hy1) / 2), sno, bscale * 0.8)
                continue
            if u["key"] == "bw" and ro_spread and eq_lib_on and \
                    "DEGAS" in " | ".join(str(x_) for x_ in (plan.get("systems") or [])).upper():
                # the degasser tower stands on the backwash tank: its balloon just outside the tank's top left corner
                Rb_ = 0.375 * bscale * 0.8
                Fz_ = ro_spread[0]
                sk_y0 = Fz_["y"] + Fz_.get("skid_up", 0.5)
                bxp_, byp_ = r["x"] - t - Rb_ - 0.1, r["y"] + r["h"] - Rb_       # plan position of the usual spot
                if Fz_["x"] + 0.6 - Rb_ < bxp_ < Fz_["x"] + 7.6 + Rb_ + 0.2 and sk_y0 - Rb_ < byp_ < sk_y0 + 3.5 + Rb_:
                    # narrow filtration floor: the RO skid's end lies there - balloon above the tank's top-left corner
                    balloon(x0_ + Rb_ + 0.1, y0_ + r["h"] + t + Rb_ + 0.15, sno, bscale * 0.8)
                else:
                    balloon(x0_ - t - Rb_ - 0.1, y0_ + r["h"] - Rb_, sno, bscale * 0.8)
                continue
            if u["key"] == "mbr" and u.get("stacks") and not r.get("lab"):
                # the stacks fill the MBR tank: its balloon just outside the tank's open (pump room) side
                Rb_ = 0.375 * bscale * 0.92
                Rb_ *= 0.8 / 0.92
                pr_q = next((q for v in units if v["key"] == "pump" for q in v.get("rects") or []), None)
                pumps_right = pr_q is not None and abs(pr_q["x"] - (r["x"] + r["w"] + t)) < 0.1
                if r["w"] >= r["h"] and pumps_right:                       # the MBR pumps stand in front of the
                    balloon(x0_ - t - Rb_ - 0.15, y0_ + r["h"] / 2, sno, bscale * 0.8)  # tanks: balloon on the other side,
                    # clear of the MBR tank wall (user 2026-11-19)
                elif r["w"] >= r["h"]:                                     # past the tank's wall: clear of the
                    balloon(x0_ + r["w"] + t + Rb_ + 0.1, y0_ + r["h"] / 2, sno, bscale * 0.8)   # pump room skids
                else:
                    balloon(x0_ + r["w"] / 2, y0_ - Rb_ - 0.6 * S, sno, bscale * 0.8)
                continue
            (lx0, ly0), lw, lh, nm, alt, size_txt, under_room, had_lab = label_in(u, k)
            spec = None if under_room else (fit_label(nm, size_txt, lw, lh, S, 0.375 * bscale, alt=alt, **group)
                                            or fit_label(nm, size_txt, lw, lh, S, 0.375 * bscale, alt=alt))
            if spec:
                # its own cell (model box + the rect) - the label may move inside it later, clear of the equipment
                cur_cell_[0] = None if u["kind"] == "hopper" else (M(r["x"], r["y"]) + M(r["x"] + r["w"], r["y"] + r["h"]) + (id(r),))
                draw_label(lx0, ly0, lw, lh, sno, spec, size_txt)
                cur_cell_[0] = None
            elif u["key"] == "screener" and not had_lab:           # channel too shallow: balloon under its wall
                balloon(x0_ + r["w"] / 2, y0_ - t - 0.375 * bscale * 0.92, sno, bscale * 0.8)
            else:
                balloon(lx0 + lw / 2, ly0 + lh / 2, sno, bscale if min(lw, lh) > 2.0 else bscale * 0.8)
    # hopper diagonals stop at the balloons / labels on them (no line through a balloon or its text)
    for sq_, cx_, cy_ in hop_sq_:
        if any(a_ <= cx_ <= c_ and b_ <= cy_ <= d_ for a_, b_, c_, d_ in lab_boxes_):
            try:
                sq_.Delete()
            except Exception:
                pass
    for ln_ in hop_lines_:
        try:
            sp_, ep_ = list(ln_.StartPoint)[:2], list(ln_.EndPoint)[:2]
        except Exception:
            continue
        dx_, dy_ = ep_[0] - sp_[0], ep_[1] - sp_[1]
        cuts_ = []
        for a_, b_, c_, d_ in lab_boxes_:                          # Liang-Barsky: the part inside the box (+ margin)
            a_, b_, c_, d_ = a_ - 0.05, b_ - 0.05, c_ + 0.05, d_ + 0.05
            t0_, t1_ = 0.0, 1.0
            for p_, q_ in ((-dx_, sp_[0] - a_), (dx_, c_ - sp_[0]), (-dy_, sp_[1] - b_), (dy_, d_ - sp_[1])):
                if abs(p_) < 1e-12:
                    if q_ < 0:
                        t0_, t1_ = 1.0, 0.0
                        break
                    continue
                r_ = q_ / p_
                if p_ < 0:
                    t0_ = max(t0_, r_)
                else:
                    t1_ = min(t1_, r_)
            if t1_ > t0_:
                cuts_.append((t0_, t1_))
        if not cuts_:
            continue
        cuts_.sort()
        keep_, s_ = [], 0.0
        for t0_, t1_ in cuts_:
            if t0_ > s_:
                keep_.append((s_, t0_))
            s_ = max(s_, t1_)
        if s_ < 1.0:
            keep_.append((s_, 1.0))
        lay_ = ln_.Layer
        ln_.Delete()
        for t0_, t1_ in keep_:
            if (t1_ - t0_) * math.hypot(dx_, dy_) > 0.02:
                n_ = ms.AddLine(pt(sp_[0] + dx_ * t0_, sp_[1] + dy_ * t0_), pt(sp_[0] + dx_ * t1_, sp_[1] + dy_ * t1_))
                n_.Layer = lay_
    # ---------------- equipment (user 2026-11-17): WTT blocks from the proposal drawings, true size (scaled down
    # only to fit), in the units the plant has: screener, pump room (RO skid, CIP, dosing, degasser, PAC tank),
    # screw press area (screw press + poly unit), chemical bulk storage (bulk tanks), MBR modules
    if os.path.exists(EQLIB) and str((plan.get("options") or {}).get("equipment", "yes")).lower() not in ("0", "no", "false", "off"):
        say("equipment ...")
        try:
            lib_ = ms.InsertBlock(pt(-1.0e6, -1.0e6), EQLIB, 1.0, 1.0, 1.0, 0.0)
            lib_.Delete()
            if os.path.exists(PUMPLIB):                    # WTT pump / diffuser shapes (EAKTA CAD), own layers
                lib_ = ms.InsertBlock(pt(-1.0e6, -1.0e6), PUMPLIB, 1.0, 1.0, 1.0, 0.0)
                lib_.Delete()
            if os.path.exists(SKIDLIB):                    # RO skids / belt press of WTT-0931 (user 2026-11-19)
                lib_ = ms.InsertBlock(pt(-1.0e6, -1.0e6), SKIDLIB, 1.0, 1.0, 1.0, 0.0)
                lib_.Delete()
                # the 0931 skid lines sit on "PIPE LINE ROUTING" (Default = 0.25 mm, printed far too heavy for the
                # dense RO skid): give it the EQUIPMENT line weight
                # (+ the layers the WTT-0906 MF skid / MF CIP skid brought in, listed beside the library)
                thin_ = ["PIPE LINE ROUTING"]
                try:
                    import json as json_
                    with open(os.path.splitext(SKIDLIB)[0] + "_thin_layers.json", encoding="utf-8") as f_:
                        thin_ = sorted(set(thin_) | set(json_.load(f_)))
                except Exception:
                    pass
                try:
                    lw_ = doc.Layers.Item("EQUIPMENT").Lineweight
                except Exception:
                    lw_ = 9
                for ln_ in thin_:
                    if ln_ in ("0", "EQUIPMENT"):
                        continue
                    try:
                        L_ = doc.Layers.Item(ln_)
                        if L_.Lineweight == -3:                    # Default only: the template's own weights stay
                            L_.Lineweight = lw_ if lw_ >= 0 else 9
                    except Exception:
                        pass
            have = set()
            for i_ in range(doc.Blocks.Count):
                have.add(doc.Blocks.Item(i_).Name)

            def fit_block(name_, x0, y0, x1, y1, fill=0.82):
                """block centred in the plan box (x0, y0)-(x1, y1), turned 90 deg when that fits better"""
                if name_ not in have or x1 - x0 < 0.3 or y1 - y0 < 0.3:
                    return None
                r_ = ms.InsertBlock(pt(0.0, 0.0), name_, 1.0, 1.0, 1.0, 0.0)
                lo, hi = r_.GetBoundingBox()
                w_, h_ = hi[0] - lo[0], hi[1] - lo[1]
                if w_ <= 0 or h_ <= 0:
                    r_.Delete()
                    return None
                bw_, bh_ = x1 - x0, y1 - y0
                k1, k2 = min(bw_ / w_, bh_ / h_), min(bw_ / h_, bh_ / w_)
                rot_ = k2 > k1 * 1.05
                if rot_:
                    r_.Rotate(pt(0.0, 0.0), math.pi / 2)
                k_ = min((k2 if rot_ else k1) * fill, EQ_UNIT.get(name_, 1.0))
                r_.ScaleEntity(pt(0.0, 0.0), k_)
                lo, hi = r_.GetBoundingBox()
                cx_, cy_ = M((x0 + x1) / 2, (y0 + y1) / 2)
                r_.Move(pt((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2), pt(cx_, cy_))
                try:
                    r_.Layer = "EQUIPMENT"
                except Exception:
                    pass
                return r_

            def zones(r, n, lab_h=0.0):
                """n equal zones along the long side of rect r (plan metres), clear of a label band"""
                x0, y0, x1, y1 = r["x"] + 0.25, r["y"] + 0.25, r["x"] + r["w"] - 0.25, r["y"] + r["h"] - 0.25 - lab_h
                out_ = []
                for i_ in range(n):
                    if (x1 - x0) >= (y1 - y0):
                        a_ = x0 + (x1 - x0) * i_ / n
                        out_.append((a_, y0, a_ + (x1 - x0) / n, y1))
                    else:
                        a_ = y1 - (y1 - y0) * (i_ + 1) / n
                        out_.append((x0, a_, x1, a_ + (y1 - y0) / n))
                return out_
            def frame_ext(name_):
                """the block's frame in block units (inserted at the origin, unrotated): axis = its long axis ("x" /
                "y"), a0..a1 = its overall length along it, c0..c1 = the frame across it = the most common low / high
                edge of the pieces spanning the width, so marks and arrows sticking out of the frame don't count.
                Measured once by exploding a temporary copy, cached beside the equipment library."""
                key_ = name_ + "#v3"
                import json
                from collections import Counter
                cache_f = os.path.splitext(EQLIB)[0] + "_frames.json"
                try:
                    with open(cache_f, encoding="utf-8") as f_:
                        cache_ = json.load(f_)
                except Exception:
                    cache_ = {}
                if key_ in cache_:
                    return cache_[key_]
                if name_ not in have:
                    return None
                r_ = ms.InsertBlock(pt(0.0, 0.0), name_, 1.0, 1.0, 1.0, 0.0)
                lo, hi = r_.GetBoundingBox()
                bb_ = []
                try:
                    parts_ = r_.Explode()
                except Exception:
                    parts_ = ()
                r_.Delete()
                for p_ in parts_:
                    try:
                        a_, b_ = p_.GetBoundingBox()
                        bb_.append((a_[0], a_[1], b_[0], b_[1]))
                    except Exception:
                        pass
                    try:
                        p_.Delete()
                    except Exception:
                        pass
                ax_ = "x" if hi[0] - lo[0] >= hi[1] - lo[1] else "y"
                i0, i1 = (1, 3) if ax_ == "x" else (0, 2)              # across = the short axis
                lo_c, hi_c = (lo[1], hi[1]) if ax_ == "x" else (lo[0], hi[0])
                W_ = hi_c - lo_c
                # the screener body = its full-width parts (frame, flanges); a motor / gearbox or mark on one side
                # is narrower and doesn't count (user 2026-11-18: screener width = trench width)
                wide_ = [(q[i0], q[i1]) for q in bb_ if q[i1] - q[i0] > 0.5 * W_]
                c0_, c1_ = lo_c, hi_c
                if wide_:
                    c0_, c1_ = min(q[0] for q in wide_), max(q[1] for q in wide_)
                a0_, a1_ = (lo[0], hi[0]) if ax_ == "x" else (lo[1], hi[1])
                res_ = dict(axis=ax_, a0=a0_, a1=a1_, c0=c0_, c1=c1_, bc0=lo_c, bc1=hi_c, n=len(bb_))
                cache_[key_] = res_
                try:
                    with open(cache_f, "w", encoding="utf-8") as f_:
                        json.dump(cache_, f_, indent=1)
                except Exception:
                    pass
                return res_

            def stretch_block(name_, x0, y0, x1, y1, fx=0.9, fy=0.8):
                """block stretched to fill the plan box (screener in its channel), long side along the box"""
                if name_ not in have:
                    return None
                try:
                    doc.Blocks.Item(name_).BlockScaling = 0              # allow a non-uniform (stretched) insert
                except Exception:
                    pass
                r_ = ms.InsertBlock(pt(0.0, 0.0), name_, 1.0, 1.0, 1.0, 0.0)
                lo, hi = r_.GetBoundingBox()
                w_, h_ = hi[0] - lo[0], hi[1] - lo[1]
                r_.Delete()
                bw_, bh_ = x1 - x0, y1 - y0
                rot_ = (bw_ >= bh_) != (w_ >= h_)
                lw_, sw_ = (h_, w_) if rot_ else (w_, h_)            # block extent along / across the box's x
                r_ = ms.InsertBlock(pt(0.0, 0.0), name_, bw_ * fx / lw_, bh_ * fy / sw_, 1.0, math.pi / 2 if rot_ else 0.0)
                lo, hi = r_.GetBoundingBox()
                cx_, cy_ = M((x0 + x1) / 2, (y0 + y1) / 2)
                r_.Move(pt((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2), pt(cx_, cy_))
                try:
                    r_.Layer = "EQUIPMENT"
                except Exception:
                    pass
                return r_

            PL_, PD_ = 1.1, 0.42                                 # pump symbol (plan m): base length x depth
            # WTT pump shapes from the EAKTA WTT-0839 CAD (templates/civil_pump_lib.dwg, user 2026-11-18): true size,
            # inserted as drawn - their own layers wORKING / sTANDBY and properties are kept
            PSZ = {"sub": (1.02, 0.412), "surf": (1.003, 0.463)}

            WS_OVR = {"left": None}                    # (W) / (S) side forced for a pump set (clear of a tank)

            def wlab_left(kind, flip):
                """(W) / (S) beside the pump: left of a submersible pump, right of a surface pump (EAKTA); turned
                180 deg the other side"""
                if WS_OVR["left"] is not None:
                    return WS_OVR["left"]
                return (kind == "sub") != bool(flip)

            def pump_blk(x, y, working, kind, flip=False):
                """WTT pump block with its lower left corner at plan (x, y), turned 180 deg when flip; (W) / (S) on
                the pump's own layer"""
                bn_ = "WTT %s PUMP %s" % ("SUB" if kind == "sub" else "SURF", "W" if working else "S")
                if bn_ not in have:
                    return False
                w_, h_ = PSZ[kind]
                if flip:                                           # 180 deg about the base: insert at the far corner
                    ms.InsertBlock(pt(*M(x + w_, y + h_)), bn_, 1.0, 1.0, 1.0, math.pi)
                else:
                    ms.InsertBlock(pt(*M(x, y)), bn_, 1.0, 1.0, 1.0, 0.0)
                lay_ = "wORKING" if working else "sTANDBY"
                tx_ = x - 0.42 if wlab_left(kind, flip) else x + w_ + 0.08
                t_ = ms.AddText("(W)" if working else "(S)", pt(*M(tx_, y + h_ / 2 - 0.09)), 0.18)
                try:
                    t_.Layer = lay_                                # colour ByLayer
                except Exception:
                    pass
                return True

            def pump_sym(x, y, working, kind="surf", flip=False):
                """pump top view: the WTT CAD block when the library has it, else a drawn base / motor / casing;
                green (W) working, orange (S) standby"""
                if pump_blk(x, y, working, kind, flip):
                    return
                col_ = 94 if working else 30
                b_ = rect_m(x, y, PL_, PD_, layer="EQUIPMENT", color=col_)
                mo_ = rect_m(x + 0.05, y + 0.08, PL_ * 0.55, PD_ - 0.16, layer="EQUIPMENT", color=col_)
                hatch(mo_, (), "SOLID", col_, layer="EQUIPMENT")
                cx_, cy_ = M(x + PL_ * 0.78, y + PD_ / 2)
                try:
                    c_ = ms.AddCircle(pt(cx_, cy_), PD_ * 0.42)
                    c_.Layer, c_.Color = "EQUIPMENT", col_
                    hatch(c_, (), "SOLID", col_, layer="EQUIPMENT")
                except Exception:
                    pass
                tx_, ty_ = M(x + PL_ + 0.08, y + PD_ / 2 - 0.09)
                t_ = ms.AddText("(W)" if working else "(S)", pt(tx_, ty_), 0.18)
                t_.Layer, t_.Color = "EQUIPMENT", col_
                _ = b_

            def pump_dims(kind):
                lib_ok = ("WTT %s PUMP W" % ("SUB" if kind == "sub" else "SURF")) in have
                pw_, pd_ = PSZ[kind] if lib_ok else (PL_, PD_)
                return pw_, pd_, pd_ + (0.09 if lib_ok else 0.18)  # EAKTA: W / S pumps ~0.5 m apart

            def pump_box(bx0, by0, bx1, by1, corner, wr):
                """box round a submersible pump set in a tank corner (user 2026-11-18): its two free sides, run out
                to the tank walls of that corner (the walls are the other two sides)"""
                xw0, yw0, xw1, yw1 = wr["x"], wr["y"], wr["x"] + wr["w"], wr["y"] + wr["h"]
                segs_ = {"bl": [((xw0, by1), (bx1, by1)), ((bx1, by1), (bx1, yw0))],
                         "br": [((bx0, by1), (xw1, by1)), ((bx0, by1), (bx0, yw0))],
                         "tl": [((xw0, by0), (bx1, by0)), ((bx1, by0), (bx1, yw1))],
                         "tr": [((bx0, by0), (xw1, by0)), ((bx0, by0), (bx0, yw1))]}[corner]
                for p_, q_ in segs_:
                    ln_ = ms.AddLine(pt(*M(*p_)), pt(*M(*q_)))
                    ln_.Layer = "RCC Wall"

            def pump_group(xr, ytop, ps, label, kind="surf", below=False, xl=None, flip=False, lab_side="left",
                           corner=None, wall_r=None, two_line=False):
                """W pumps then S pumps stacked down from ytop (plan m), against the right edge xr - or with their
                left edge at xl; flip turns them 180 deg. The set label left / right of the pumps, or under them
                (below, narrow tanks). kind "sub" = submersible (lifting sump, equalization, SRS), "surf" = surface"""
                n_ = ps["duty"] + ps["standby"]
                pw_, pd_, pitch_ = pump_dims(kind)
                wl_ = wlab_left(kind, flip)
                if xl is not None:
                    x_ = xl + (0.45 if wl_ else 0.0)
                else:
                    x_ = xr - pw_ - (0.1 if wl_ else 0.45)
                for i_ in range(n_):
                    pump_sym(x_, ytop - (i_ + 1) * pitch_, i_ < ps["duty"], kind, flip)
                g0_, g1_ = x_ - (0.45 if wl_ else 0.0), x_ + pw_ + (0.0 if wl_ else 0.45)   # pumps + (W) / (S)
                if corner and wall_r:
                    pump_box(g0_ - 0.12, ytop - n_ * pitch_ - 0.12, g1_ + 0.12, ytop + 0.12, corner, wall_r)
                txt_ = label + (" \\P" if two_line else " ") + "%dW + %dS" % (ps["duty"], ps["standby"])
                if below:                                          # narrow tank: label under the pumps, inside
                    busy_.append((g0_ - 0.1, ytop - n_ * pitch_ - 0.8, g1_ + 0.1, ytop + 0.1))
                    yl_ = ytop - n_ * pitch_ - (0.22 if corner else 0.08)    # below the box line when boxed
                    if lab_side == "left":
                        lx_, ly_ = M(g0_, yl_)
                        mtext(lx_, ly_, 3.2, txt_, 0.16 if two_line else 0.2, "EQUIPMENT", None, attach=1)
                    else:
                        lx_, ly_ = M(g1_, yl_)
                        mtext(lx_, ly_, 3.2, txt_, 0.2, "EQUIPMENT", None, attach=3)
                    return ytop - n_ * pitch_ - 0.6
                txt_ = label + "\\P%dW + %dS" % (ps["duty"], ps["standby"])
                if lab_side == "right":                            # set label right of the pumps
                    lw_ = 3.2
                    # (pumps standing above the filtration room wall: the staircase is below it - no wrap, 2026-11-25)
                    if stair_box_ and stair_box_[1] < ytop + 0.1 and stair_box_[3] - 0.1 > ytop - n_ * pitch_ \
                            and stair_box_[0] > g1_ + 0.2 + 1.0:
                        lw_ = min(lw_, stair_box_[0] - (g1_ + 0.2))        # wrapped short of the staircase
                    busy_.append((g0_ - 0.1, ytop - n_ * pitch_ - 0.2, g1_ + 0.2 + min(2.8, lw_), ytop + 0.1))
                    lx_, ly_ = M(g1_ + 0.2, ytop - 0.3)
                    mtext(lx_, ly_, lw_, txt_, 0.22, "EQUIPMENT", None, attach=1)
                else:
                    busy_.append((g0_ - 0.2 - 2.8, ytop - n_ * pitch_ - 0.2, g1_ + 0.1, ytop + 0.1))
                    lx_, ly_ = M(g0_ - 0.2, ytop - 0.3)
                    mtext(lx_, ly_, 3.2, txt_, 0.22, "EQUIPMENT", None, attach=3)
                return ytop - n_ * pitch_ - 0.4

            pumps_ = plan.get("pumps") or []
            busy_ = []                                     # plan boxes taken by pumps (kept free of diffusers)
            stair_box_ = []                                # pump room staircase (x0, y0, x1, y1), set before the pumps

            def find_ps(*words):
                return next((ps for ps in pumps_ if all(w in (ps["system"] + " " + ps["desc"] + " " + ps["set"]).upper() for w in words)), None)
            lift_u = next((u for u in units if u["key"] == "lift" and u.get("rects")), None)
            if lift_u:
                lr_ = lift_u["rects"][0]
                in_ = [r for u in units if u["key"] == "daf" for r in u.get("rects") or []
                       if lr_["x"] - 0.01 <= r["x"] < lr_["x"] + lr_["w"] and lr_["y"] - 0.01 <= r["y"] < lr_["y"] + lr_["h"]]
                xr_ = (min(r["x"] for r in in_) - 0.3 if in_ else lr_["x"] + lr_["w"]) - 0.2   # left of DAFs in the sump
                scr_r = next((r for u in units if u["key"] == "screener" for r in u.get("rects") or []), None)
                y_ = lr_["y"] + lr_["h"] - 0.3 - ((scr_r["h"] + 1.6) if scr_r else 0.0)   # below the screener + balloon
                # DAF pumps on the DAF access slab, beside the DAF tanks (user 2026-11-18); set labels left of them
                daf_acc = next((u.get("access") for u in units if u["key"] == "daf" and u.get("access")), None)
                if daf_acc:
                    xl_daf, y_ = daf_acc[0] + 0.15, daf_acc[3] - 0.3
                # DAF in its own column (WTT sample arrangement, 2026-11-21): its pumps on the strip beside it, top down
                daf_ps = next((u.get("pump_strip") for u in units if u["key"] == "daf" and u.get("pump_strip")), None)
                if daf_ps:
                    y_ = daf_ps[3] - 0.3
                # DAF lying across the sump (rotated, 2026-11-21): its pump sets side by side on the access strip
                # over it, labels right of each set
                daf_ly = next((u for u in units if u["key"] == "daf" and u.get("lying") and u.get("rects")), None)
                xl_ly = (min(r["x"] for r in daf_ly["rects"]) + 0.2) if daf_ly else 0.0
                for words, lab in ((("DAF", "SLUDGE"), "DAF Sludge Pump"), (("DAF", "RECIRC"), "DAF Recirculation Pump")):
                    ps = find_ps(*words)
                    if ps and any(u["key"] == "daf" for u in units):
                        if daf_ly and daf_acc:
                            pump_group(None, daf_acc[3] - 0.1, ps, lab, xl=xl_ly, lab_side="right")
                            xl_ly += pump_dims("surf")[0] + 0.45 + 3.6
                        elif daf_ps:
                            y_ = pump_group(None, y_, ps, lab, below=True, xl=daf_ps[0] + 0.15, lab_side="right") - 0.5
                        elif daf_acc:                      # (W) / (S) left of the pumps: clear of the DAF tank
                            WS_OVR["left"] = True             # (user 2026-11-19)
                            y_ = pump_group(None, y_, ps, lab, xl=daf_acc[0])
                            WS_OVR["left"] = None
                        else:
                            y_ = pump_group(xr_, y_, ps, lab)
                # lifting pumps in the sump corner opposite the DAF side (user 2026-11-18): bottom left, set label
                # right of them
                ps = find_ps("LIFTING") or dict(duty=1, standby=1)
                n_ = ps["duty"] + ps["standby"]
                if daf_ly and daf_acc and lr_["y"] + lr_["h"] - daf_acc[3] >= 1.4:
                    # lying DAF: the lifting pumps at the top-left of the open strip above the access slab (under
                    # the screener trench when it sits in that corner), set label right of them (the sump's name follows)
                    scr_in_ = scr_r if (scr_r and lr_["x"] - 0.01 <= scr_r["x"] < lr_["x"] + lr_["w"]
                                        and scr_r["y"] >= lr_["y"] + lr_["h"] - scr_r["h"] - t - 0.01) else None
                    ytop_ = (scr_in_["y"] - t if scr_in_ else lr_["y"] + lr_["h"]) - 0.25
                    pump_group(None, ytop_, ps, "Lifting Pump", "sub", xl=lr_["x"] + 0.2, lab_side="right")
                elif (lr_.get("notches") or {}).get("bl") or lift_u.get("daf_on_top"):
                    # the DAF stands into the sump's bottom-left corner (WTT sample arrangement): pumps in the top-right
                    # corner, set label under them
                    pw_ = pump_dims("sub")[0]
                    pump_group(None, lr_["y"] + lr_["h"] - 0.25, ps, "Lifting Pump", "sub", below=True,
                               xl=lr_["x"] + lr_["w"] - pw_ - 0.6, lab_side="left", corner="tr", wall_r=lr_)
                else:
                    pump_group(None, lr_["y"] + 0.25 + n_ * pump_dims("sub")[2], ps, "Lifting Pump", "sub",
                               xl=lr_["x"] + 0.2, lab_side="right", corner="bl", wall_r=lr_)
            # submersible pumps (user 2026-11-18): equalization (bio feed) in the corner opposite the DAF outlet that
            # feeds it - bottom right; SRS turned 180 deg against the biological tank wall
            for key_, words_, lab_ in (("eqt", (("EQUALI",), ("BIO", "FEED")), "Bio Feed Pump"),
                                       ("srs", (("SRS",), ("SLUDGE", "RECIRC"), ("SLUDGE", "RETURN")), "SRS Pump")):
                u_ = next((u for u in units if u["key"] == key_ and u.get("rects")), None)
                if not u_:
                    continue
                ps = next((p_ for p_ in (find_ps(*w_) for w_ in words_) if p_), None) or dict(duty=1, standby=1)
                r_ = max(u_["rects"], key=lambda q: q["w"] * q["h"])
                n_ = ps["duty"] + ps["standby"]
                narrow_ = r_["w"] < SMALL_W
                if key_ == "eqt":
                    # clear of the walkway slab over the tank edge (0.6 m) when there is one (user 2026-11-18)
                    off_ = 0.25 if plan.get("underground") else 0.8
                    pump_group(r_["x"] + r_["w"] - off_, r_["y"] + off_ + n_ * pump_dims("sub")[2] + (0.6 if narrow_ else 0.0),
                               ps, lab_, "sub", below=narrow_, corner="br",
                               # box lines out to the walkway slab edge (0.6 m in), never over the slab (user 2026-11-18)
                               wall_r=r_ if plan.get("underground") else
                               dict(x=r_["x"] + 0.6, y=r_["y"] + 0.6, w=r_["w"] - 1.2, h=r_["h"] - 1.2))
                else:
                    # the biological tank side of the SRS (its wall shared with a biological tank), else the left
                    bio_rs = [q for v in units if v["key"] == "bio" for q in v.get("rects") or []]
                    bio_right = any(abs(q["x"] - (r_["x"] + r_["w"] + t)) < 0.1 for q in bio_rs)
                    if bio_right:
                        pump_group(r_["x"] + r_["w"] - 0.2, r_["y"] + r_["h"] - 0.25, ps, lab_, "sub", below=narrow_,
                                   flip=True, lab_side="right", corner="tr", wall_r=r_)
                    else:                                          # boxed in its corner like the lifting pumps
                        # set label under the box, inside the sump: the biological tank beside it keeps its
                        # diffusers (user 2026-11-19)
                        pump_group(None, r_["y"] + r_["h"] - 0.25, ps, lab_, "sub", below=True, two_line=True, xl=r_["x"] + 0.15,
                                   flip=True, lab_side="left", corner="tl", wall_r=r_)
            # pump room (user 2026-11-18, EAKTA WTT-0839): MBR permeate pumps in front of the MBR tanks with the MBR
            # sludge pumps next to them (below in a vertical room, beside in a horizontal one), RO feed pumps in front
            # of the RO feed tank - surface pumps against the wall the tanks are behind, set label beside them
            pr_u = next((u for u in units if u["key"] == "pump" and u.get("rects")), None)
            if pr_u:
                pr_ = pr_u["rects"][0]
                vert_pr = pr_["h"] >= pr_["w"] or bool(plan.get("layout7"))
                pw_s, _, pit_s = pump_dims("surf")

                def facing(key):
                    """the rects of unit `key` that stand against the pump room, and the room wall they are behind (a
                    tank cut back to its calculated volume: its whole row, the zone it was cut from, 2026-11-21)"""
                    rs_ = [(dict(q, x=q["zone"][0], y=q["zone"][1], w=q["zone"][2], h=q["zone"][3]) if q.get("zone") else q)
                           for v in units if v["key"] == key for q in v.get("rects") or []]
                    out_ = []
                    if plan.get("layout9"):                      # image 160: the three pump sets are placed by hand below
                        return out_
                    for q in rs_:
                        if vert_pr and min(q["y"] + q["h"], pr_["y"] + pr_["h"]) - max(q["y"], pr_["y"]) > 0.3:
                            if abs(q["x"] + q["w"] + t - pr_["x"]) < 0.6:
                                out_.append((q, "l"))
                            elif abs(pr_["x"] + pr_["w"] + t - q["x"]) < 0.6:
                                out_.append((q, "r"))
                        elif not vert_pr and min(q["x"] + q["w"], pr_["x"] + pr_["w"]) - max(q["x"], pr_["x"]) > 0.3:
                            if abs(pr_["y"] + pr_["h"] + t - q["y"]) < 0.6:
                                out_.append((q, "t"))
                            elif abs(q["y"] + q["h"] + t - pr_["y"]) < 0.6:
                                out_.append((q, "b"))
                        elif not vert_pr and min(q["y"] + q["h"], pr_["y"] + pr_["h"]) - max(q["y"], pr_["y"]) > 0.3:
                            # tanks beside a horizontal pump room (MBR tanks in the WTT sample arrangement, 2026-11-21)
                            if abs(q["x"] + q["w"] + t - pr_["x"]) < 0.6:
                                out_.append((q, "l"))
                            elif abs(pr_["x"] + pr_["w"] + t - q["x"]) < 0.6:
                                out_.append((q, "r"))
                    return out_

                pr_used_ = []                                 # pump-room heights taken by pump groups (plan y0, y1)
                side_used_ = []                               # end walls of a horizontal pump room with pump sets
                if fo and vert_pr and not plan.get("no_stair") and pr_["y"] + 3.5 < fo["y"] + fo["h"] < pr_["y"] + pr_["h"] - 1.0:
                    # the staircase drawn below (1 m wide against the far wall, 3 m down from the filtration room wall):
                    # pump set labels beside it wrap to stay clear of it (user 2026-11-24, PROP-26-11-0026)
                    stair_box_[:] = [pr_["x"] + pr_["w"] - 0.1 - 1.0 - 0.45, fo["y"] + fo["h"] - 3.4,
                                     pr_["x"] + pr_["w"], fo["y"] + fo["h"] + 0.1]

                if plan.get("layout7") and vert_pr:           # staircase at the partition: pump labels wrap short of it
                    stair_box_[:] = [pr_["x"] + pr_["w"] - 0.1 - 1.0 - 0.45, pr_["y"] + 0.1, pr_["x"] + pr_["w"], pr_["y"] + 3.1]

                def room_sets(key, sets_):
                    """pump sets [(ps, label)] in front of unit `key`, one after the other"""
                    f_ = facing(key)
                    if not f_ or not sets_:
                        return
                    side_ = f_[0][1]
                    qs_ = [q for q, _ in f_]
                    if vert_pr:
                        s0_ = max(min(q["y"] for q in qs_), pr_["y"])
                        s1_ = min(max(q["y"] + q["h"] for q in qs_), pr_["y"] + pr_["h"])
                        need_ = sum((ps_["duty"] + ps_["standby"]) * pit_s + 0.5 for ps_, _ in sets_)
                        # clear of the room label at the top and of a room wall crossing the pump room (filtration
                        # room over the RO tanks): the sets stay on the tanks' side of it
                        lo_, hi_ = pr_["y"] + 0.3, pr_["y"] + pr_["h"] - 1.8
                        mid_ = (s0_ + s1_) / 2
                        for o_ in plan.get("overlays") or []:
                            if o_.get("kind") != "room" or o_["x"] >= pr_["x"] + pr_["w"] or o_["x"] + o_["w"] <= pr_["x"]:
                                continue
                            if o_["y"] + o_["h"] <= mid_:
                                lo_ = max(lo_, o_["y"] + o_["h"] + t + 0.3)
                            elif o_["y"] >= mid_:
                                hi_ = min(hi_, o_["y"] - t - 0.3)
                        y_ = min(hi_, max(mid_ + need_ / 2, lo_ + need_))          # centred on the tanks
                        # never over a pump group placed before (short pump room, 2026-11-21): the next free height
                        # below it, else above it
                        for _i in range(6):
                            hit_ = [iv for iv in pr_used_ if y_ - need_ < iv[1] and iv[0] < y_]
                            if not hit_:
                                break
                            below_ = min(iv[0] for iv in hit_) - 0.2
                            above_ = max(iv[1] for iv in hit_) + 0.2 + need_
                            y_ = below_ if below_ - need_ >= lo_ - 0.01 else min(above_, pr_["y"] + pr_["h"] - 0.3)
                        pr_used_.append((y_ - need_, y_))
                        for ps_, lab_ in sets_:
                            if side_ == "l":                       # turned 180 deg: facing the tanks (user 2026-11-18)
                                y_ = pump_group(None, y_, ps_, lab_, "surf", xl=pr_["x"] + 0.1, lab_side="right", flip=True)
                            else:
                                y_ = pump_group(pr_["x"] + pr_["w"] - 0.3, y_, ps_, lab_, "surf", lab_side="left")
                            y_ -= 0.1
                            busy_.append((pr_["x"], y_, pr_["x"] + pr_["w"], y_ + 3.0))
                    elif side_ in ("l", "r"):                       # horizontal room, tanks at its end wall
                        side_used_.append(side_)
                        y_ = pr_["y"] + pr_["h"] - 0.3
                        for ps_, lab_ in sets_:
                            if side_ == "l":
                                y_ = pump_group(None, y_, ps_, lab_, "surf", xl=pr_["x"] + 0.1, lab_side="right", flip=True)
                            else:
                                y_ = pump_group(pr_["x"] + pr_["w"] - 0.3, y_, ps_, lab_, "surf", lab_side="left")
                            y_ -= 0.1
                            busy_.append((pr_["x"], y_, pr_["x"] + pr_["w"], y_ + 3.0))
                    else:
                        s0_ = max(min(q["x"] for q in qs_), pr_["x"])
                        x_ = s0_ + 0.3
                        below_ = bool(side_used_)                    # end-wall pump sets too: label under the pumps
                        for ps_, lab_ in sets_:
                            n_ = ps_["duty"] + ps_["standby"]
                            ytop_ = pr_["y"] + pr_["h"] - 0.3 if side_ == "t" else pr_["y"] + 0.3 + n_ * pit_s
                            pump_group(None, ytop_, ps_, lab_, "surf", xl=x_, lab_side="right", below=below_)
                            x_ += pw_s + 0.45 + 0.2 + (1.2 if below_ else 2.6)   # pumps + (W) / (S) + set label
                d11 = dict(duty=1, standby=1)
                room_sets("mbr", [(find_ps("MBR", "PERMEATE") or d11, "MBR Permeate Pump"),
                                  (find_ps("MBR", "SLUDGE") or d11, "MBR Sludge Pump")])
                if any(u["key"] == "rofeed" for u in units):
                    room_sets("rofeed", [(find_ps("RO ", "FEED") or find_ps("REVERSE", "FEED") or d11, "RO Feed Pump")])
                if plan.get("mf_scheme") and any(u["key"] == "mff" for u in units):
                    # MF scheme (WTT-0906): MF feed and RO feed pumps along the MF feed tank wall of the pump room
                    room_sets("mff", [(find_ps("MF", "FEED") or find_ps("MICRO", "FEED") or d11, "MF Feed Pump"),
                                      (find_ps("RO ", "FEED") or find_ps("REVERSE", "FEED") or d11, "RO Feed Pump")])
                # staircase from the MBR pump room down into the RO pump room under the filtration room slab (user
                # 2026-11-19): against the far wall, from the filtration room wall down, treads 0.25 m, "DN" arrow
                if fo and vert_pr and not plan.get("no_stair") and pr_["y"] + 3.5 < fo["y"] + fo["h"] < pr_["y"] + pr_["h"] - 1.0:
                    SW_, SL_, TR_ = 1.0, 3.0, 0.25
                    sx0 = pr_["x"] + pr_["w"] - 0.1 - SW_
                    sy1 = fo["y"] + fo["h"] - 0.1
                    sy0 = sy1 - SL_
                    # hidden lines (user 2026-11-19): the stair is under the filtration room slab
                    hidden_outline([M(sx0, sy0), M(sx0 + SW_, sy0), M(sx0 + SW_, sy1), M(sx0, sy1)], dash=0.15, gap=0.08)
                    k_ = 1
                    while TR_ * k_ < SL_ - 1e-6:
                        hidden_outline([M(sx0, sy1 - TR_ * k_), M(sx0 + SW_, sy1 - TR_ * k_)], dash=0.15, gap=0.08, closed=False)
                        k_ += 1
                    xm_ = sx0 + SW_ / 2
                    hidden_outline([M(xm_, sy1 - 0.15), M(xm_, sy0 + 0.35)], dash=0.15, gap=0.08, closed=False)
                    try:
                        so_ = ms.AddSolid(pt(*M(xm_, sy0 + 0.15)), pt(*M(xm_ - 0.12, sy0 + 0.4)), pt(*M(xm_ + 0.12, sy0 + 0.4)),
                                          pt(*M(xm_ + 0.12, sy0 + 0.4)))
                        so_.Layer, so_.Color = "0", 7
                    except Exception:
                        pass
                    text_c(*M(xm_ + 0.3, sy1 - 0.35), "DN", 0.18, "text c", 7)
                    text_c(*M(sx0 - 0.25, (sy0 + sy1) / 2), "Staircase", 0.2, "text c", 7, math.pi / 2)
                    busy_.append((sx0 - 0.5, sy0, sx0 + SW_, sy1))
                if plan.get("layout9"):
                    # one MBR & RO pump room (user 2026-12-01, image 160): MBR permeate, MBR sludge and RO feed pump sets
                    # stacked against the right wall, set labels to their left, under the room title
                    ym_ = pr_["y"] + pr_["h"] - 1.5
                    for ps_, lab_ in ((find_ps("MBR", "PERMEATE") or d11, "MBR Permeate Pump"),
                                      (find_ps("MBR", "SLUDGE") or d11, "MBR Sludge Pump"),
                                      (find_ps("RO ", "FEED") or find_ps("REVERSE", "FEED") or d11, "RO Feed Pump")):
                        ym_ = pump_group(pr_["x"] + pr_["w"] - 0.3, ym_, ps_, lab_, "surf", lab_side="left")
                        ym_ -= 0.1
                        busy_.append((pr_["x"], ym_, pr_["x"] + pr_["w"], ym_ + 3.0))
                # split pump rooms (Layout-7s, user 2026-12-01): MBR pumps in the MBR pump room, staircase in the RO pump
                # room against its far wall from the partition to the MBR pump room (MBR -> RO access)
                pm_ = pr_u["rects"][1] if len(pr_u["rects"]) > 1 and str(pr_u["rects"][1].get("nm")) == "MBR Pump Room" else None
                if pm_ and vert_pr:
                    ym_ = pm_["y"] + pm_["h"] - 1.3
                    for ps_, lab_ in ((find_ps("MBR", "PERMEATE") or d11, "MBR Permeate Pump"),
                                      (find_ps("MBR", "SLUDGE") or d11, "MBR Sludge Pump")):
                        ym_ = pump_group(pm_["x"] + pm_["w"] - 0.3, ym_, ps_, lab_, "surf", lab_side="left")
                        ym_ -= 0.1
                        busy_.append((pm_["x"], ym_, pm_["x"] + pm_["w"], ym_ + 3.0))
                    SW_, SL_, TR_ = 1.0, 3.0, 0.25
                    sx0 = pr_["x"] + pr_["w"] - 0.1 - SW_
                    sy0 = pr_["y"] + 0.1
                    sy1 = sy0 + SL_
                    hidden_outline([M(sx0, sy0), M(sx0 + SW_, sy0), M(sx0 + SW_, sy1), M(sx0, sy1)], dash=0.15, gap=0.08)
                    k_ = 1
                    while TR_ * k_ < SL_ - 1e-6:
                        hidden_outline([M(sx0, sy0 + TR_ * k_), M(sx0 + SW_, sy0 + TR_ * k_)], dash=0.15, gap=0.08, closed=False)
                        k_ += 1
                    xm_ = sx0 + SW_ / 2
                    hidden_outline([M(xm_, sy0 + 0.15), M(xm_, sy1 - 0.35)], dash=0.15, gap=0.08, closed=False)
                    try:
                        so_ = ms.AddSolid(pt(*M(xm_, sy1 - 0.15)), pt(*M(xm_ - 0.12, sy1 - 0.4)), pt(*M(xm_ + 0.12, sy1 - 0.4)),
                                          pt(*M(xm_ + 0.12, sy1 - 0.4)))
                        so_.Layer, so_.Color = "0", 7
                    except Exception:
                        pass
                    text_c(*M(xm_ + 0.3, sy0 + 0.35), "UP", 0.18, "text c", 7)
                    text_c(*M(xm_ - 0.3, (sy0 + sy1) / 2), "Staircase", 0.2, "text c", 7, math.pi / 2)
                    busy_.append((sx0 - 0.5, sy0, sx0 + SW_, sy1))
            # fine bubble diffusers (user 2026-11-18, EAKTA WTT-0839): the WTT diffuser (3 rings, layer AIR LINES) on a
            # 0.6 m grid filling the equalization, distribution and biological tanks, on air laterals along the
            # tank's long side with a header at one end; clear of the tank label, the pumps and a cooling tower
            if "WTT DIFFUSER" in have:
                say("diffusers ...")
                DP_, DM_ = 0.6, 0.45                       # grid pitch, clearance from the walls (plan m)
                ct_boxes = [(o["x"] - 0.3, o["y"] - 0.3, o["x"] + o["w"] + 0.3, o["y"] + o["h"] + 0.3)
                            for o in plan.get("overlays") or [] if o.get("kind") == "ct"]

                # rooms standing on the tanks (blower / panel room) and the tank labels as drawn stay clear
                ct_boxes += [(o["x"], o["y"], o["x"] + o["w"], o["y"] + o["h"]) for o in plan.get("overlays") or []
                             if o.get("kind") == "room"]

                def in_box(px, py, boxes):
                    if any(a - 0.2 <= px <= c + 0.2 and b - 0.2 <= py <= d + 0.2 for a, b, c, d in boxes):
                        return True
                    mx_, my_ = M(px, py)
                    return any(a - 0.3 <= mx_ <= c + 0.3 and b - 0.3 <= my_ <= d + 0.3 for a, b, c, d in lab_boxes_)

                def air_line(p, q):
                    ln_ = ms.AddLine(pt(*M(*p)), pt(*M(*q)))
                    try:
                        ln_.Layer = "AIR LINES"
                    except Exception:
                        pass

                # one circle per diffuser, the WTT diffuser's outer ring only (user 2026-11-20: the inner rings took
                # long to draw and load); drawn on AIR LINES made current, so each diffuser is one call
                try:
                    e_ = ms.InsertBlock(pt(0.0, 0.0), "WTT DIFFUSER", 1.0, 1.0, 1.0, 0.0)
                    lo_, hi_ = e_.GetBoundingBox()
                    R_dif = max(0.05, min(hi_[0] - lo_[0], hi_[1] - lo_[1]) / 2.0)
                    e_.Delete()
                except Exception:
                    R_dif = 0.2
                lay0_ = None
                try:
                    lay0_ = doc.ActiveLayer
                    doc.ActiveLayer = doc.Layers.Item("AIR LINES")
                except Exception:
                    lay0_ = None

                for u in units:
                    if u["key"] not in ("eqt", "bio"):             # the distribution tank is closed: no diffusers
                        continue
                    # clear of the walkway slab where it overlaps the tank (user 2026-11-18): the slab rectangles
                    # themselves are kept free, so where the slab stops (beside the distribution tank) the grid
                    # runs up to the wall
                    DM_ = 0.45
                    for r in u.get("rects") or []:
                        refresh()
                        # every other tank / room (the biological tanks wrap round the distribution and lamella
                        # feed tanks) and this cell's own notches stay free, with the wall clearance
                        skip = busy_ + ct_boxes + [(a_ - 0.1, b_ - 0.1, c_ + 0.1, d_ + 0.1) for a_, b_, c_, d_ in sl_rects]
                        cells_ =[q for v in units if v is not u for q in v.get("rects") or []]
                        own_n = notch_boxes(r)

                        def taken(px, py):
                            """in another cell (its notches are not part of it) or in this cell's own notch"""
                            c_ = DM_ - 0.2
                            if any(a - c_ <= px <= cc + c_ and b - c_ <= py <= d + c_ for a, b, cc, d in own_n):
                                return True
                            for q in cells_:
                                if q["x"] - c_ <= px <= q["x"] + q["w"] + c_ and q["y"] - c_ <= py <= q["y"] + q["h"] + c_:
                                    if not any(a + c_ < px < cc - c_ and b + c_ < py < d - c_ for a, b, cc, d in notch_boxes(q)):
                                        return True
                            return False
                        if r.get("ct_open"):
                            cxo, cyo = r["ct_open"]
                            skip.append((cxo - 0.95, cyo - 0.95, cxo + 0.95, cyo + 0.95))
                        x0d, y0d, x1d, y1d = r["x"] + DM_, r["y"] + DM_, r["x"] + r["w"] - DM_, r["y"] + r["h"] - DM_
                        if x1d - x0d < DP_ or y1d - y0d < DP_:
                            continue
                        along_x = r["w"] >= r["h"]                 # laterals along the long side
                        na, nb = (int((x1d - x0d) // DP_) + 1, int((y1d - y0d) // DP_) + 1)
                        ox_ = x0d + ((x1d - x0d) - (na - 1) * DP_) / 2
                        oy_ = y0d + ((y1d - y0d) - (nb - 1) * DP_) / 2
                        rows_ = range(nb) if along_x else range(na)
                        for j_ in rows_:
                            run_ = []                              # diffusers of this lateral, in order
                            for i_ in (range(na) if along_x else range(nb)):
                                px, py = (ox_ + i_ * DP_, oy_ + j_ * DP_) if along_x else (ox_ + j_ * DP_, oy_ + i_ * DP_)
                                run_.append((px, py, not in_box(px, py, skip) and not taken(px, py)))
                            seg_ = []
                            for px, py, ok_ in run_ + [(None, None, False)]:
                                if ok_:
                                    ms.AddCircle(pt(*M(px, py)), R_dif)
                                    seg_.append((px, py))
                                elif seg_:
                                    if len(seg_) > 1:
                                        air_line(seg_[0], seg_[-1])
                                    seg_ = []
                        # header along the inlet end of the laterals, only over the laterals that start there
                        if along_x:
                            ends_ = [(ox_, oy_ + j_ * DP_) for j_ in range(nb)]
                            hdr_ = lambda p: (p[0] - 0.25, p[1])
                        else:
                            ytop_ = oy_ + (nb - 1) * DP_
                            ends_ = [(ox_ + j_ * DP_, ytop_) for j_ in range(na)]
                            hdr_ = lambda p: (p[0], p[1] + 0.25)
                        run_h = []
                        for p_ in ends_ + [None]:
                            ok_ = p_ is not None and not in_box(*p_, skip) and not taken(*p_)
                            if ok_:
                                air_line(hdr_(p_), p_)
                                run_h.append(p_)
                            elif run_h:
                                if len(run_h) > 1:
                                    air_line(hdr_(run_h[0]), hdr_(run_h[-1]))
                                run_h = []
                if lay0_ is not None:                              # the layer current before the diffusers
                    try:
                        doc.ActiveLayer = lay0_
                    except Exception:
                        pass

            def place_eq(e, k, maxw, maxh, anchor):
                """scale an inserted equipment block by k about its centre (capped to maxw x maxh plan m), then put
                its centre at anchor(w, h) -> plan (x, y); returns its plan box"""
                if e is None:
                    return None
                lo, hi = e.GetBoundingBox()
                w0, h0 = hi[0] - lo[0], hi[1] - lo[1]
                if w0 <= 0 or h0 <= 0:
                    return None
                k = min(k, maxw / w0 if maxw else k, maxh / h0 if maxh else k)
                c0 = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2)
                if abs(k - 1.0) > 1e-6:
                    e.ScaleEntity(pt(*c0), k)
                w, h = w0 * k, h0 * k
                cx, cy = anchor(w, h)
                e.Move(pt(*c0), pt(*M(cx, cy)))
                return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)

            def spread_ro_room(blk_):
                """filtration room over the RO tanks (user 2026-11-18 mark-up): RO skid in the RO feed tank area
                (lower left), RO CIP skid at the top left of the RO permeate tank area - both double size - the
                dosing tank and the PAC tank along its bottom after the CIP skid, the degasser beside the MBR
                backwash tank"""
                F_, P_ = ro_spread
                P0_r = next((q for u in units if u["key"] == "roperm" for q in u.get("rects") or []), {})
                TH_ = 0.22                                         # equipment name text (user 2026-11-18)

                def name_at(box_, s_, above=False):
                    if box_:
                        y_ = box_[3] + 0.25 if above else box_[1] - 0.3
                        text_c(*M((box_[0] + box_[2]) / 2, y_), s_, TH_, "text c", 7)
                # RO skid of WTT-0931 by capacity (user 2026-11-19): up to 1000 KLD 7 x 2 m (small skid), above
                # 7 x 3.5 m (large skid), lying along the bottom of the RO feed tank area
                try:
                    big_ = float(plan.get("Q") or 0.0) > 1000.0
                except (TypeError, ValueError):
                    big_ = False
                sk_ = "WTT RO SKID L" if big_ else "WTT RO SKID S"
                if sk_ in have:
                    try:
                        if blk_.get("RO") is not None:
                            blk_["RO"].Delete()
                        e_ = ms.InsertBlock(pt(0.0, 0.0), sk_, 1.0, 1.0, 1.0, 0.0)
                        lo_, hi_ = e_.GetBoundingBox()
                        w0_, h0_ = hi_[0] - lo_[0], hi_[1] - lo_[1]
                        e_.Delete()
                        L_, W_ = 7.0, (3.5 if big_ else 2.0)
                        e_ = ms.InsertBlock(pt(0.0, 0.0), sk_, L_ / w0_, W_ / h0_, 1.0, 0.0)
                        try:
                            e_.Layer = "EQUIPMENT"
                        except Exception:
                            pass
                        blk_["RO"] = e_
                    except Exception:
                        pass
                rb_ = place_eq(blk_.get("RO"), 1.0 if sk_ in have else 2.0,
                               (F_["w"] - 1.2) if sk_ in have else 0.5 * F_["w"],
                               (F_["h"] - 1.0) if F_.get("floor") else 0.5 * F_["h"],
                               lambda w, h: (F_["x"] + 0.6 + w / 2, F_["y"] + F_.get("skid_up", 0.5) + h / 2))
                name_at(rb_, "RO Skid", above=True)
                def as_drawn(nm_, rot=0.0):
                    """the library block again at its true size, turned by rot (user 2026-11-24 sample: CIP skids
                    and dosing tanks the WTT way, agitators / pumps at the top)"""
                    if blk_.get(nm_) is not None:
                        try:
                            blk_[nm_].Delete()
                        except Exception:
                            pass
                        blk_[nm_] = None
                    if nm_ not in have:
                        return None
                    u_ = EQ_UNIT.get(nm_, 1.0)
                    e_ = ms.InsertBlock(pt(0.0, 0.0), nm_, u_, u_, u_, rot)
                    try:
                        e_.Layer = "EQUIPMENT"
                    except Exception:
                        pass
                    blk_[nm_] = e_
                    return e_

                def put_at(e_, x0, y0, k=1.0):
                    """block e_ scaled by k, its lower left corner at plan (x0, y0); returns its plan box"""
                    if k != 1.0:
                        e_.ScaleEntity(pt(0.0, 0.0), k)
                    lo_, hi_ = e_.GetBoundingBox()
                    e_.Move(pt(lo_[0], lo_[1]), pt(*M(x0, y0)))
                    return (x0, y0, x0 + hi_[0] - lo_[0], y0 + hi_[1] - lo_[1])

                # CIP skids (user 2026-11-24 sample): upright as drawn - tank at the bottom, pumps above it, cartridge
                # filter on the outer side - the second skid mirrored beside the first, top left of the RO permeate floor
                cb_ = None
                if ro_spread and as_drawn("CIP") is not None:
                    cx0_, cx1_, cy1_ = cip_box(P_, perm_arm(P0_r) >= 0.75)
                    k_c = (cx1_ - cx0_) / (n_cip_ * CIP_W)
                    try:
                        cb_ = put_at(blk_["CIP"], cx0_, cy1_ - CIP_H * k_c, k_c)
                        if n_cip_ >= 2:
                            xm_, _ = M(cb_[2], 0.0)
                            blk_["CIP"].Mirror(pt(xm_, 0.0), pt(xm_, 1.0))
                            cb_ = (cb_[0], cb_[1], cb_[2] + (cb_[2] - cb_[0]), cb_[3])
                    except Exception:
                        cb_ = None
                if cb_:                                            # name just under the skids (above the wall)
                    text_c(*M((cb_[0] + cb_[2]) / 2, cb_[1] - 0.17), "RO CIP Skid", 0.18, "text c", 7)
                # dosing tanks (user 2026-11-24 sample): the 3-tank dosing set and the single dosing tank side by side
                # as drawn (agitators at the top), at the bottom of the pump room under the filtration room, names
                # under them; else after the CIP skids on the RO permeate floor
                # the library blocks have the agitators at the bottom (dosing set) / on the right (single tank): turned
                # 180 / 90 deg so they stand at the top as in the sample
                ds_e, pac_e = as_drawn("ds", math.pi), as_drawn("PAC Tank", math.pi / 2)
                parts_ = []
                for e_, lab_ in ((ds_e, "Dosing Tanks"), (pac_e, "Dosing Tank")):
                    if e_ is not None:
                        lo_, hi_ = e_.GetBoundingBox()
                        parts_.append((e_, lab_, hi_[0] - lo_[0], hi_[1] - lo_[1]))
                if parts_:
                    rw_ = sum(p_[2] for p_ in parts_) + DOSE_GAP * (len(parts_) - 1)
                    rh_ = max(p_[3] for p_ in parts_)
                    spot_ = None
                    stack_ = False
                    # layout9 (user 2026-12-03 "dosing and CIP tanks place at RO permeate tank"): the dosing
                    # tanks stand on the permeate column ABOVE the CIP skids, one over the other, never in the
                    # pump room - the column is too narrow to take them side by side
                    if narrow_perm(P_) and cb_:
                        hsum_ = sum(p_[3] for p_ in parts_) + 0.55 * (len(parts_) - 1)
                        availw_ = P_["w"] - 0.2
                        availh_ = P_["y"] + P_["h"] - 0.3 - (cb_[3] + 0.6)
                        if availh_ > 0.6:
                            k_d = max(0.25, min(1.0, availw_ / max(p_[2] for p_ in parts_), availh_ / hsum_))
                            spot_ = (P_["x"] + 0.1, cb_[3] + 0.6, k_d)
                            stack_ = True
                    pr_rs = [q for v in units if v["key"] == "pump" for q in v.get("rects") or []]
                    pr_r = max(pr_rs, key=lambda q: q["w"]) if pr_rs else None   # the widest part of the room
                    if spot_ is None and pr_r and pr_r["w"] >= rw_ + 0.4:
                        sx_, sy_ = pr_r["x"] + (pr_r["w"] - rw_) / 2, pr_r["y"] + 0.65
                        box_ = (sx_ - 0.1, sy_ - 0.5, sx_ + rw_ + 0.1, sy_ + rh_ + 0.2)
                        if not any(b_[0] < box_[2] and b_[2] > box_[0] and b_[1] < box_[3] and b_[3] > box_[1] for b_ in busy_):
                            spot_ = (sx_, sy_, 1.0)
                    if spot_ is None:                              # beside the CIP skids, scaled down to the floor
                        x0d_ = (cb_[2] + 0.7) if cb_ else P_["x"] + 0.4
                        # never into a tank standing in the floor (RO reject tank in its corner, user 2026-12-07,
                        # image 216: the dosing tanks were drawn inside the reject tank)
                        in_ = [q for v in units if v["key"] not in ("roperm", "rofeed", "pump") and v.get("kind") in ("tank", "hopper")
                               for q in v.get("rects") or [] if q["x"] > P_["x"] + 0.5 and q["x"] < P_["x"] + P_["w"]
                               and q["y"] < P_["y"] + P_["h"] and q["y"] + q["h"] > P_["y"]]
                        xlim_ = min([q["x"] - t - 0.2 for q in in_ if q["x"] > x0d_ - 0.5] + [P_["x"] + P_["w"] - 0.3])
                        k_d = min(1.0, (xlim_ - x0d_) / rw_, 0.45 * P_["h"] / rh_)
                        if k_d < 0.45 and in_:
                            # no room beside the skids: on the floor above the corner tank, names under them
                            q_ = max(in_, key=lambda q: q["x"])
                            y0d_ = q_["y"] + q_["h"] + t + 0.5
                            wav_, hav_ = P_["x"] + P_["w"] - 0.15 - q_["x"], P_["y"] + P_["h"] - 0.15 - y0d_
                            k2_ = min(1.0, wav_ / rw_, hav_ / rh_)
                            if k2_ > k_d:
                                spot_ = (q_["x"], y0d_, max(0.3, k2_))
                        if spot_ is None:
                            spot_ = (x0d_, P_["y"] + 0.6, max(0.3, k_d))
                    sx_, sy_, k_d = spot_
                    named_ = []
                    for e_, lab_, w_, h_ in parts_:
                        try:
                            bx_ = put_at(e_, sx_, sy_, k_d)
                        except Exception:
                            continue
                        named_.append((bx_, lab_))
                        busy_.append((bx_[0], bx_[1] - 0.45, bx_[2], bx_[3]))
                        if floor_eq_:                              # over the sludge band: its units keep clear
                            floor_eq_.append((bx_[0] - 0.1, bx_[1] - 0.5, bx_[2] + 0.1, bx_[3] + 0.1))
                        if stack_:                                 # up the permeate column, room for each name
                            sy_ = bx_[3] + 0.55 * k_d + 0.3
                        else:
                            sx_ = bx_[2] + DOSE_GAP * k_d
                    # names under the tanks; side by side and scaled down, the two names would run into each
                    # other (user 2026-12-07, image 216) - then ONE name under the set
                    if not stack_ and len(named_) > 1 and any(len(l_) * CW * TH_ > (b_[2] - b_[0]) + DOSE_GAP * k_d
                                                              for b_, l_ in named_):
                        name_at((min(b_[0] for b_, _ in named_), min(b_[1] for b_, _ in named_),
                                 max(b_[2] for b_, _ in named_), max(b_[3] for b_, _ in named_)), "Dosing Tanks")
                    else:
                        for b_, l_ in named_:
                            name_at(b_, l_)
                bw_r = next((q for v in units if v["key"] == "bw" for q in v.get("rects") or []), None)
                if bw_r:                                           # degasser tower on top of the MBR backwash tank
                    db_ = place_eq(blk_.get("DG-2mld"), 1.0, None, None,
                                   lambda w, h: (bw_r["x"] + bw_r["w"] / 2, bw_r["y"] + bw_r["h"] / 2))
                    name_at(db_, "Degasser Tower")
            def lamella_pack(r):
                """lamella plate pack over the whole settler (user 2026-11-18, EAKTA WTT-0839: HONEY hatch), the tank's
                balloon / label left clear (islands)"""
                # 300 mm clear between the wall and the pack at the top and the bottom (user 2026-11-18, EAKTA)
                x0, y0 = M(r["x"] + 0.05, r["y"] + 0.3)
                x1, y1 = M(r["x"] + r["w"] - 0.05, r["y"] + r["h"] - 0.3)
                isl_ = []
                for a, b, c, d in lab_boxes_:
                    a, b, c, d = max(a, x0 + 0.05), max(b, y0 + 0.05), min(c, x1 - 0.05), min(d, y1 - 0.05)
                    if c - a > 0.05 and d - b > 0.05:
                        isl_.append([a, b, c, d])
                merged_ = True
                while merged_:                                     # islands must not overlap: merge them
                    merged_ = False
                    for i_ in range(len(isl_)):
                        for j_ in range(i_ + 1, len(isl_)):
                            p_, q_ = isl_[i_], isl_[j_]
                            if p_[0] <= q_[2] and q_[0] <= p_[2] and p_[1] <= q_[3] and q_[1] <= p_[3]:
                                isl_[i_] = [min(p_[0], q_[0]), min(p_[1], q_[1]), max(p_[2], q_[2]), max(p_[3], q_[3])]
                                isl_.pop(j_)
                                merged_ = True
                                break
                        if merged_:
                            break
                ob_ = poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer="EQUIPMENT")
                ils_ = [poly([(a, b), (c, b), (c, d), (a, d)], layer="EQUIPMENT") for a, b, c, d in isl_]
                # BricsCAD's HONEYCOMB = AutoCAD's HONEY (EAKTA); its cell 0.225 (default.pat) / 5.715 (iso.pat)
                # scaled to the EAKTA look, ~0.09 m cells
                try:
                    base_ = 5.715 if int(doc.GetVariable("MEASUREMENT")) == 1 else 0.225
                except Exception:
                    base_ = 5.715
                if hatch(ob_, ils_, "HONEYCOMB", None, scale=0.09 / base_, layer="EQUIPMENT", assoc=False) is None:
                    hatch(ob_, ils_, "ANSI31", None, scale=0.05 * S / 0.187, layer="EQUIPMENT", assoc=False)
                for e_ in ils_:                                    # the pack keeps its outline (user 2026-11-19)
                    try:
                        e_.Delete()
                    except Exception:
                        pass

            def own_layer(name_):
                try:
                    doc.Layers.Item(name_)
                except Exception:
                    try:
                        doc.Layers.Add(name_)
                    except Exception:
                        return "EQUIPMENT"
                return name_

            def ws_text(x, y, working):
                t_ = ms.AddText("(W)" if working else "(S)", pt(*M(x, y)), 0.18)
                try:
                    t_.Layer = own_layer("wORKING" if working else "sTANDBY")
                except Exception:
                    pass

            def aod_sym(x, ytop, working, w_max):
                """WTT AOD pump (EAKTA WTT-0839 block "aod", as drawn) with its upper left corner at plan (x, ytop)"""
                if "aod" in have:
                    e_ = ms.InsertBlock(pt(0.0, 0.0), "aod", 1.0, 1.0, 1.0, 0.0)
                    lo, hi = e_.GetBoundingBox()
                    k_ = min(1.0, w_max / max(hi[0] - lo[0], 1e-6))
                    if k_ < 1.0:
                        e_.ScaleEntity(pt(0.0, 0.0), k_)
                        lo, hi = e_.GetBoundingBox()
                    w_, h_ = hi[0] - lo[0], hi[1] - lo[1]
                    e_.Move(pt(lo[0], lo[1]), pt(*M(x, ytop - h_)))
                else:
                    w_, h_ = min(1.0, w_max), 0.55
                    rect_m(x, ytop - h_, w_, h_, layer="EQUIPMENT", color=6)
                y = ytop - h_
                ws_text(x + w_ + 0.08, y + h_ / 2 - 0.09, working)
                return w_, h_

            def screw_pump_sym(x, y, working, w_max):
                """screw (progressive cavity) pump, top view: base, motor, gearbox, stator tube, suction housing"""
                L_ = min(1.2, w_max)
                D_ = 0.36
                lay_ = own_layer("wORKING" if working else "sTANDBY")
                rect_m(x, y, L_, D_, layer=lay_)
                rect_m(x + 0.02 * L_, y + 0.05, 0.26 * L_, D_ - 0.1, layer=lay_)              # motor
                rect_m(x + 0.28 * L_, y + 0.09, 0.1 * L_, D_ - 0.18, layer=lay_)              # gearbox
                rect_m(x + 0.38 * L_, y + 0.12, 0.5 * L_, D_ - 0.24, layer=lay_)              # stator
                rect_m(x + 0.88 * L_, y + 0.06, 0.1 * L_, D_ - 0.12, layer=lay_)              # suction housing
                try:
                    c_ = ms.AddCircle(pt(*M(x + 0.93 * L_, y + D_ / 2)), 0.04)
                    c_.Layer = lay_
                except Exception:
                    pass
                ws_text(x + L_ + 0.08, y + D_ / 2 - 0.09, working)
                return L_, D_

            def wrap_txt(s_, h_, w_):
                """s_ broken at word gaps into lines no wider than w_ at text height h_ (its "\\P" breaks kept)"""
                out_ = []
                for par_ in s_.split("\\P"):
                    cur_ = ""
                    for wd_ in par_.split():
                        try_ = (cur_ + " " + wd_).strip()
                        if cur_ and len(try_) * CW * h_ > w_:
                            out_.append(cur_)
                            cur_ = wd_
                        else:
                            cur_ = try_
                    out_.append(cur_)
                return out_

            def put_blk(name_, x0, ytop, rot, k):
                """WTT block at scale k turned rot, the top-left of its outline at plan (x0, ytop); its plan box"""
                e_ = ms.InsertBlock(pt(0.0, 0.0), name_, k, k, k, rot)
                lo, hi = e_.GetBoundingBox()
                e_.Move(pt(lo[0], hi[1]), pt(*M(x0, ytop)))
                try:
                    e_.Layer = "EQUIPMENT"
                except Exception:
                    pass
                return (x0, ytop - (hi[1] - lo[1]), x0 + (hi[0] - lo[0]), ytop)

            def dew_column(u, r, LB_):
                """low screw press area (the band under the RO tanks, user 2026-11-25 image 109): the pump sets in a
                column on the contaminant lamella settler side (W / S stacked, the set label under each), the poly
                unit and the screw press standing beside it at their TRUE size (WTT blocks - never shrunk into
                rectangles), a small electrical panel under them. False when the area is too small for it."""
                if "Screw Press" not in have or "polyunit" not in have:
                    return False
                crs_r = next((q for v in units if v["key"] == "crs" for q in v.get("rects") or []), None)
                left_ = crs_r is None or crs_r["x"] + crs_r["w"] / 2 <= r["x"] + r["w"] / 2
                PCW_, GAP_ = 1.5, 0.15
                x0_, x1_ = r["x"] + 0.25, r["x"] + r["w"] - 0.25
                y0_, y1_ = r["y"] + 0.25, r["y"] + r["h"] - LB_ - 0.1
                PW_, PH_, SW_, SH_ = 1.068, 2.097, 0.664, 2.055          # poly unit / screw press standing (as drawn)
                if x1_ - x0_ < PCW_ + GAP_ + 1.2:
                    return False
                k_ = min(1.0, (x1_ - x0_ - PCW_ - GAP_) / (PW_ + 0.2 + SW_))
                px0_ = x0_ if left_ else x1_ - PCW_
                ex0_ = px0_ + PCW_ + GAP_ if left_ else x0_
                ex1_ = x1_ if left_ else px0_ - GAP_
                d11 = dict(duty=1, standby=1)
                sets_ = []
                if crs_r is not None:
                    sets_.append((find_ps("CONTAMIN") or d11, "Contaminant Lamella Sludge Pump", "surf"))
                sets_.append((find_ps("SCREW", "FEED") or find_ps("SCREW", "DEWATER") or find_ps("DEWATER") or d11,
                              "Screw Press Feed Pump (AOD)", "aod"))
                pw_s, pd_s, _ = pump_dims("surf")
                aod_h = 0.824 * 0.8 / 1.431 if "aod" in have else 0.55
                for th_ in (0.13, 0.11, 0.1):                            # the column fits the area height
                    need_ = 0.0
                    for ps_, lab_, kind_ in sets_:
                        n_ = ps_["duty"] + ps_["standby"]
                        need_ += n_ * ((pd_s if kind_ == "surf" else aod_h) + 0.09)
                        need_ += 0.02 + th_ * 1.7 * (len(wrap_txt(lab_, th_, PCW_)) + 1) + 0.2
                    if need_ <= y1_ - y0_ + 1e-6:
                        break
                else:
                    return False
                y_ = y1_
                for ps_, lab_, kind_ in sets_:
                    for i_ in range(ps_["duty"] + ps_["standby"]):
                        wk_ = i_ < ps_["duty"]
                        if kind_ == "surf":
                            y_ -= pd_s
                            pump_sym(px0_, y_, wk_, "surf", flip=False)
                            y_ -= 0.09
                        else:
                            _, h_ = aod_sym(px0_, y_, wk_, 0.8)
                            y_ -= h_ + 0.09
                    lines_ = wrap_txt(lab_, th_, PCW_) + ["%dW + %dS" % (ps_["duty"], ps_["standby"])]
                    mtext(*M(px0_, y_ - 0.02), PCW_ + 0.6, "\\P".join(lines_), th_, "EQUIPMENT", None, attach=1)
                    y_ -= 0.02 + th_ * 1.7 * len(lines_) + 0.2
                # poly unit (nearer the pumps, user 2026-11-19) and the screw press standing beside it
                pb_ = put_blk("polyunit", ex0_ if left_ else ex1_ - PW_ * k_, y1_, 0.0, k_)
                sx_ = pb_[2] + 0.2 * k_ if left_ else pb_[0] - 0.2 * k_ - SW_ * k_
                sb_ = put_blk("Screw Press", sx_, y1_, math.pi / 2, k_)
                ylo_ = min(pb_[1], sb_[1])
                text_c(*M((pb_[0] + pb_[2]) / 2, ylo_ - 0.2), "Poly Unit", 0.16, "text c", 7)
                cxs_ = min((sb_[0] + sb_[2]) / 2, x1_ + 0.2 - 11 * CW * 0.16 / 2)   # name kept inside the area
                cxs_ = max(cxs_, x0_ - 0.2 + 11 * CW * 0.16 / 2)
                text_c(*M(cxs_, ylo_ - 0.45), "Screw Press", 0.16, "text c", 7)
                # small electrical panel (user 2026-11-25) under them, its name under it
                if "WTT ELEC PANEL" in have:
                    kp_ = min(0.75, (ex1_ - ex0_) / 1.531)
                    ptop_ = max(ylo_ - 0.85, y0_ + 0.306 * kp_ + 0.3)
                    cx_ = (ex0_ + ex1_) / 2
                    eb_ = put_blk("WTT ELEC PANEL", cx_ - 1.531 * kp_ / 2, ptop_, 0.0, kp_)
                    text_c(*M(cx_, eb_[1] - 0.18), "Electrical Panel", 0.14, "text c", 7)
                return True

            def dewatering_area(u, r):
                """screw press / belt press area (user 2026-11-18): the press skid + poly unit, the press feed pumps
                (screw press: AOD pumps, belt press: screw pumps) and the contaminant lamella settler sludge pumps
                in a column on the side of the contaminant lamella settler tank"""
                belt_ = "BELT" in u["name"].upper()
                # label band at the top (balloon + name + size); a big area gets a bigger label (MF scheme 10 x 9 m)
                LB_ = 1.7 if r["w"] * r["h"] < 60.0 else 2.6
                lab_ = r.get("lab")
                if lab_ and abs(lab_[1] + lab_[3] - (r["y"] + r["h"])) < 0.1 and lab_[3] < LB_:
                    LB_ = r["y"] + r["h"] - lab_[1]               # the thin name band set for a low area
                if not belt_ and r["h"] < 7.0 and dew_column(u, r, LB_):
                    return
                crs_r = next((q for v in units if v["key"] == "crs" for q in v.get("rects") or []), None)
                left_ = crs_r is None or crs_r["x"] + crs_r["w"] / 2 <= r["x"] + r["w"] / 2
                PC_ = min(2.1, r["w"] * 0.48)
                cx0 = r["x"] + 0.2 if left_ else r["x"] + r["w"] - 0.2 - PC_
                ex0, ex1 = (cx0 + PC_ + 0.15, r["x"] + r["w"] - 0.25) if left_ else (r["x"] + 0.25, cx0 - 0.15)
                ey0, ey1 = r["y"] + 0.25, r["y"] + r["h"] - 0.25 - LB_
                d11 = dict(duty=1, standby=1)
                sets_ = []
                if crs_r is not None:
                    sets_.append((find_ps("CONTAMIN") or d11, "Contaminant Lamella\\PSludge Pump", "surf"))
                if belt_:
                    sets_.append((find_ps("BELT", "FEED") or find_ps("DEWATER") or d11, "Belt Press Feed\\PPump (Screw Pump)", "screw"))
                else:
                    sets_.append((find_ps("SCREW", "FEED") or find_ps("SCREW", "DEWATER") or find_ps("DEWATER") or d11,
                                  "Screw Press Feed\\PPump (AOD)", "aod"))
                # a low area (the band under the RO tanks, 2026-11-24): the pump column would run out of the area -
                # the pump sets go in a ROW under the name band, their labels under them, the press + poly unit below
                pw_s, pd_s, _ = pump_dims("surf")
                need_col = sum((ps_["duty"] + ps_["standby"]) * (pd_s + 0.12) + 0.75 for ps_, _, _ in sets_) + 0.1
                if need_col > ey1 - ey0 + 1e-6:
                    # one row per set when they do not fit side by side (user 2026-11-25: the press feed pumps ran
                    # into the chemical store - they go between the contaminant pumps and the press / poly unit)
                    def set_w(ps_, kind_):
                        n_ = ps_["duty"] + ps_["standby"]
                        return max(2.0, n_ * ((0.45 + pw_s + 0.1) if kind_ == "surf" else 0.9))
                    one_row = sum(set_w(ps_, k_) for ps_, _, k_ in sets_) + 0.3 * (len(sets_) - 1) <= r["w"] - 0.5
                    y_top = ey1 - 0.1
                    x_ = r["x"] + 0.25
                    hmax_ = 0.0
                    for ps_, lab_, kind_ in sets_:
                        if not one_row and hmax_ > 0.0:            # next set in its own row under the last
                            y_top -= hmax_ + 0.08 + 0.14 * 1.7 * 3 + 0.15
                            x_, hmax_ = r["x"] + 0.25, 0.0
                        xs0_ = x_
                        for i_ in range(ps_["duty"] + ps_["standby"]):
                            wk_ = i_ < ps_["duty"]
                            if kind_ == "surf":
                                pump_sym(x_ + 0.45, y_top - pd_s, wk_, "surf", flip=False)
                                x_ += 0.45 + pw_s + 0.1
                                hmax_ = max(hmax_, pd_s)
                            elif kind_ == "aod":
                                w_, h_ = aod_sym(x_, y_top, wk_, 0.8)
                                x_ += w_ + 0.1
                                hmax_ = max(hmax_, h_)
                            else:
                                screw_pump_sym(x_, y_top - 0.36, wk_, 0.8)
                                x_ += 0.8 + 0.1
                                hmax_ = max(hmax_, 0.36)
                        txt_ = "%s\\P%dW + %dS" % (lab_, ps_["duty"], ps_["standby"])
                        lx_, ly_ = M(xs0_, y_top - hmax_ - 0.08)
                        mtext(lx_, ly_, 2.2, txt_, 0.14, "EQUIPMENT", None, attach=1)
                        x_ = max(x_, xs0_ + 2.0) + 0.3
                    ey1 = y_top - hmax_ - 0.08 - 0.14 * 1.7 * 3 - 0.15
                    ex0, ex1 = r["x"] + 0.25, r["x"] + r["w"] - 0.25
                    sets_ = []                                     # placed
                # the press skid and the poly unit, along the long side of what is left
                if ex1 - ex0 >= ey1 - ey0:
                    zs_ = [(ex0, ey0, (ex0 + ex1) / 2, ey1), ((ex0 + ex1) / 2, ey0, ex1, ey1)]
                else:
                    zs_ = [(ex0, (ey0 + ey1) / 2, ex1, ey1), (ex0, ey0, ex1, (ey0 + ey1) / 2)]
                zs_ = zs_[::-1]                                    # poly unit first, the press after (user 2026-11-19)
                # belt press: the WTT-0931 belt press shape (user 2026-11-19)
                for (nm_, lab_), z_ in zip(((("WTT BELT PRESS" if belt_ else "Screw Press"), ("Belt Press Skid" if belt_ else "Screw Press")),
                                            ("polyunit", "Poly Unit")), zs_):
                    zz_ = (z_[0], z_[1] + 0.35, z_[2], z_[3])     # room for its name under it
                    e_ = fit_block(nm_, *zz_)
                    if e_ is None:                                 # no CAD block (belt press): outline + name
                        w_, h_ = (zz_[2] - zz_[0]) * 0.8, (zz_[3] - zz_[1]) * 0.8
                        rect_m((zz_[0] + zz_[2] - w_) / 2, (zz_[1] + zz_[3] - h_) / 2, w_, h_, layer="EQUIPMENT")
                        yb_ = (zz_[1] + zz_[3] - h_) / 2
                    else:
                        lo, hi = e_.GetBoundingBox()
                        yb_ = lo[1] - M(0.0, 0.0)[1]
                    text_c(*M((z_[0] + z_[2]) / 2, yb_ - 0.25), lab_, 0.18, "text c", 7)
                # pump column, down from under the label band
                y_ = ey1 + 0.1
                wsym_ = min(PC_ - 0.55, 0.8)                       # symbol + (W) / (S) in the column
                for ps_, lab_, kind_ in sets_:
                    n_ = ps_["duty"] + ps_["standby"]
                    for i_ in range(n_):
                        wk_ = i_ < ps_["duty"]
                        if kind_ == "surf":                        # facing the contaminant lamella tank side
                            pw_, pd_, _ = pump_dims("surf")
                            y_ -= pd_ + 0.09
                            pump_sym(cx0 + (0.45 if left_ else 0.0), y_, wk_, "surf", flip=left_)
                        elif kind_ == "aod":
                            w_, h_ = aod_sym(cx0, y_ - 0.05, wk_, wsym_)
                            y_ -= h_ + 0.12
                        else:
                            screw_pump_sym(cx0, y_ - 0.36, wk_, wsym_)
                            y_ -= 0.36 + 0.12
                    # lines broken by hand, each short of the column width (clear of the press names beside it)
                    txt_ = "%s\\P%dW + %dS" % (lab_, ps_["duty"], ps_["standby"])
                    lx_, ly_ = M(cx0, y_ - 0.02)
                    mtext(lx_, ly_, PC_ + 1.0, txt_, 0.14, "EQUIPMENT", None, attach=1)
                    y_ -= 0.02 + 0.14 * 1.7 * (txt_.count("\\P") + 1) + 0.15

            # ---- MF scheme equipment (WTT-0906 Tajpur Road, user 2026-11-20)
            TH_MF = 0.22

            def plan_box(e_):
                lo, hi = e_.GetBoundingBox()
                ox_, oy_ = M(0.0, 0.0)
                return (lo[0] - ox_, lo[1] - oy_, hi[0] - ox_, hi[1] - oy_)

            def mf_skid_sym(x0, y0, w, h, n_mod):
                """MF skid, top view (no WTT block yet): frame, two module rows on their headers"""
                rect_m(x0, y0, w, h, layer="EQUIPMENT")
                rect_m(x0 + 0.08, y0 + 0.08, w - 0.16, h - 0.16, layer="EQUIPMENT")
                per_ = max(2, int(math.ceil(n_mod / 2.0)))
                pit_ = (h - 0.6) / per_
                d_ = min(0.32, pit_ * 0.8, w * 0.22)
                for cxf_ in (0.3, 0.7):
                    xh_ = x0 + w * cxf_
                    ln_ = ms.AddLine(pt(*M(xh_, y0 + 0.2)), pt(*M(xh_, y0 + h - 0.2)))
                    ln_.Layer = "EQUIPMENT"
                    for j_ in range(per_):
                        try:
                            c_ = ms.AddCircle(pt(*M(xh_, y0 + 0.3 + pit_ * (j_ + 0.5))), d_ / 2)
                            c_.Layer = "EQUIPMENT"
                        except Exception:
                            pass

            def mf_feed_eq(r):
                """MF skid standing at the left, the degasser tower top right under the tank name, the dosing tanks
                along the bottom right"""
                n_mod = int(float(plan.get("mf_modules") or 24))
                wl_ = min(3.0, 0.42 * r["w"])                               # WTT-0906 MF skid 2.83 x 6.56 m
                hl_ = min(r["h"] - 1.4, max(4.0, 0.5 * r["h"]))
                x0_, y0_ = r["x"] + 0.4, r["y"] + 0.9
                if "WTT MF SKID" in have:
                    e_ = fit_block("WTT MF SKID", x0_, y0_, x0_ + wl_, y0_ + hl_, 0.95)
                    bx_ = plan_box(e_) if e_ is not None else None
                else:
                    mf_skid_sym(x0_, y0_, wl_, hl_, n_mod)
                    bx_ = (x0_, y0_, x0_ + wl_, y0_ + hl_)
                if bx_:
                    text_c(*M((bx_[0] + bx_[2]) / 2, bx_[1] - 0.35), "MF Skid", TH_MF, "text c", 7)
                xr0_, xr1_ = x0_ + wl_ + 0.5, r["x"] + r["w"] - 0.3
                yt_ = r["y"] + r["h"] - 2.5                                  # under the tank name
                e_ = fit_block("DG-2mld", xr0_, max(r["y"] + 3.2, yt_ - 3.0), xr1_, yt_, 0.8)
                if e_ is not None:
                    b_ = plan_box(e_)
                    text_c(*M((b_[0] + b_[2]) / 2, b_[1] - 0.3), "Degasser Tower", TH_MF, "text c", 7)
                zx_ = xr0_
                for nm_, lab_ in (("ds", "Dosing Tanks"), ("PAC Tank", "Dosing Tank")):
                    e_ = fit_block(nm_, zx_, r["y"] + 0.7, min(xr1_, zx_ + 0.5 * (xr1_ - xr0_)), r["y"] + 2.6, 0.9)
                    if e_ is not None:
                        b_ = plan_box(e_)
                        text_c(*M((b_[0] + b_[2]) / 2, b_[1] - 0.3), lab_, TH_MF * 0.85, "text c", 7)
                        zx_ = b_[2] + 0.4

            def ro_skid_standing(r):
                """the WTT-0931 RO skid (7 m long, 2 / 3.5 m wide by capacity) standing on the RO permeate tank"""
                try:
                    big_ = float(plan.get("Q") or 0.0) > 1000.0
                except (TypeError, ValueError):
                    big_ = False
                sk_ = "WTT RO SKID L" if big_ else "WTT RO SKID S"
                L_, W_ = 7.0, (3.5 if big_ else 2.0)
                if W_ > r["w"] - 0.6:                                        # narrow cell: scaled down to fit
                    k_ = (r["w"] - 0.6) / W_
                    L_, W_ = L_ * k_, W_ * k_
                if sk_ in have:
                    e_ = ms.InsertBlock(pt(0.0, 0.0), sk_, 1.0, 1.0, 1.0, 0.0)
                    lo_, hi_ = e_.GetBoundingBox()
                    w0_, h0_ = hi_[0] - lo_[0], hi_[1] - lo_[1]
                    e_.Delete()
                    e_ = ms.InsertBlock(pt(0.0, 0.0), sk_, L_ / w0_, W_ / h0_, 1.0, math.pi / 2)
                    try:
                        e_.Layer = "EQUIPMENT"
                    except Exception:
                        pass
                    lo_, hi_ = e_.GetBoundingBox()
                    e_.Move(pt(lo_[0], lo_[1]), pt(*M(r["x"] + (r["w"] - W_) / 2, r["y"] + 0.5)))
                else:
                    rect_m(r["x"] + (r["w"] - W_) / 2, r["y"] + 0.5, W_, L_, layer="EQUIPMENT")
                text_c(*M(r["x"] + r["w"] / 2, r["y"] + 0.5 + L_ + 0.35), "RO Skid", TH_MF, "text c", 7)

            def cip_pair(r):
                """MF CIP skid and RO CIP skid side by side at the left of the RO feed tank, names above them"""
                x_ = r["x"] + 0.4
                for lab_, bn_ in (("MF CIP Skid", "WTT MF CIP SKID" if "WTT MF CIP SKID" in have else "CIP"), ("RO CIP Skid", "CIP")):
                    e_ = fit_block(bn_, x_, r["y"] + 0.5, x_ + 2.8, min(r["y"] + r["h"] - 0.8, r["y"] + 4.4), 0.95)
                    if e_ is None:
                        break
                    b_ = plan_box(e_)
                    text_c(*M((b_[0] + b_[2]) / 2, b_[3] + 0.3), lab_, TH_MF, "text c", 7)
                    x_ = b_[2] + 0.3

            sysn = " | ".join(str(x_) for x_ in (plan.get("systems") or [])).upper()
            has_ro = bool(re.search(r"\bRO\b|REVERSE OSMOSIS", sysn)) or any(u["key"] in ("rofeed", "roperm") for u in units)
            # the pump room first (filtration equipment on the floor over the sludge band, 2026-11-24): the press area /
            # chemical store equipment then keeps clear of it
            for u in sorted(units, key=lambda v: 0 if v["key"] == "pump" else 1):
                k = u["key"]
                for r in u.get("rects") or []:
                    if k in ("dew", "bulk") and floor_eq_:
                        fr_ = free_part(r, floor_eq_)
                        if fr_ is not None:
                            if fr_[2] <= 0:
                                continue                           # covered: no equipment of its own drawn
                            r = dict(r, x=fr_[0], y=fr_[1], w=fr_[2], h=fr_[3])
                    if k == "screener":
                        # ONE screener in the trench, at the inlet end (user 2026-11-17); its FRAME width = the clear
                        # trench width and the frame centred across the trench (user 2026-11-18) - the marks / arrows
                        # of the block that stick out of the frame are not counted
                        long_x = r["w"] >= r["h"]
                        L_, S_ = (r["w"], r["h"]) if long_x else (r["h"], r["w"])
                        off_ = scr_inset(L_)                           # after the green inlet arrow
                        fe_ = frame_ext("scrf1")
                        if not fe_:
                            continue
                        fw_, bl_ = fe_["c1"] - fe_["c0"], fe_["a1"] - fe_["a0"]
                        k_ = min(S_ / fw_, (L_ - off_) * 0.95 / bl_)
                        fc_ = k_ * (fe_["c0"] + fe_["c1"]) / 2          # frame centre across, after scaling
                        # block point (along, across) after insert at the origin with rotation rot_ (scale k_):
                        # the inlet end of the block (as the WTT block is drawn) goes to the trench inlet end
                        if fe_["axis"] == "y":                         # block drawn standing: inlet at its top
                            rot_ = math.pi / 2 if long_x else 0.0      # lying trench: turned so the inlet is left
                            src_ = (-k_ * fe_["a1"], fc_) if long_x else (fc_, k_ * fe_["a1"])
                        else:                                          # block drawn lying: inlet at its left
                            rot_ = 0.0 if long_x else -math.pi / 2
                            src_ = (k_ * fe_["a0"], fc_) if long_x else (fc_, -k_ * fe_["a0"])
                        if long_x:                                     # inlet at the left, flow to the right
                            tx_, ty_ = M(r["x"] + off_, r["y"] + r["h"] / 2)
                        else:                                          # inlet at the top, flow down
                            tx_, ty_ = M(r["x"] + r["w"] / 2, r["y"] + r["h"] - off_)
                        r_ = ms.InsertBlock(pt(0.0, 0.0), "scrf1", k_, k_, k_, rot_)
                        r_.Move(pt(*src_), pt(tx_, ty_))
                        try:
                            r_.Layer = "EQUIPMENT"
                        except Exception:
                            pass
                    elif k == "dew":
                        dewatering_area(u, r)
                    elif k in ("lam", "crs") or "LAMELLA SETTLER" in u["name"].upper():
                        lamella_pack(r)
                    elif k == "bulk":
                        for z in zones(r, 2, 2.2):
                            fit_block("sintex water tank pl", *z)
                    elif k == "mbr" and u.get("stacks"):
                        # every ceramic stack at true size, as many per tank as PRP gives ("Stocks Per Tank"), in its
                        # rows x columns with the sizing clearances (user 2026-11-18: 5 per tank, not the 3 of MBR3)
                        st_ = u["stacks"]
                        along_x = abs(r["w"] - st_["along"]) <= abs(r["h"] - st_["along"])
                        nc_, nr_ = st_["cols"], st_["rows"]
                        sl_, sw_, g_ = st_["L"], st_["W"], st_["gap"]
                        # block of stacks centred in the tank
                        bw_ = nc_ * sl_ + (nc_ - 1) * g_
                        bh_ = nr_ * sw_ + (nr_ - 1) * g_
                        if not along_x:
                            bw_, bh_ = bh_, bw_
                        x0s, y0s = r["x"] + (r["w"] - bw_) / 2, r["y"] + (r["h"] - bh_) / 2
                        for i_ in range(st_["n"]):
                            ci_, ri_ = i_ % nc_, i_ // nc_
                            if along_x:
                                sx_, sy_, w_, h_ = x0s + ci_ * (sl_ + g_), y0s + bh_ - (ri_ + 1) * sw_ - ri_ * g_, sl_, sw_
                            else:
                                sx_, sy_, w_, h_ = x0s + ri_ * (sw_ + g_), y0s + bh_ - (ci_ + 1) * sl_ - ci_ * g_, sw_, sl_
                            rect_m(sx_, sy_, w_, h_, layer="EQUIPMENT", color=5)
                            in_ = rect_m(sx_ + 0.06, sy_ + 0.06, w_ - 0.12, h_ - 0.12, layer="EQUIPMENT", color=5)
                            hatch(in_, (), "SOLID", 5, layer="EQUIPMENT")
                    elif k == "mbr":
                        fit_block("MBR3", r["x"], r["y"], r["x"] + r["w"] * 0.55, r["y"] + r["h"], 0.85)
                    elif k == "pstrip":
                        # ammonia stripper: degasser-type tower at its true dia (1 m, user 2026-11-20) in the middle of
                        # its platform, the fan hub as in the degasser symbol
                        d_t = float(u.get("tower_d") or 1.0)
                        cxs_, cys_ = r["x"] + r["w"] / 2, r["y"] + r["h"] / 2
                        for rr_ in (d_t / 2, d_t / 2 - 0.05):
                            c_ = ms.AddCircle(pt(*M(cxs_, cys_)), rr_)
                            c_.Layer = "EQUIPMENT"
                        hub_ = ms.AddCircle(pt(*M(cxs_, cys_)), 0.08)
                        hub_.Layer = "EQUIPMENT"
                        hatch(hub_, (), "SOLID", 5, layer="EQUIPMENT")
                    elif k == "mff":
                        mf_feed_eq(r)
                    elif k == "roperm" and mf_:
                        ro_skid_standing(r)
                    elif k == "rofeed" and mf_:
                        cip_pair(r)
                    elif k == "pump" and mf_:
                        pass                                       # MF scheme: pumps only (pump section above)
                    elif k == "pump" and r is not u["rects"][0]:
                        pass                                       # pump room floor under the RO tanks: no 2nd set
                    elif k == "pump":
                        items = (["RO", "CIP"] if has_ro else []) + ["ds"] + (["DG-2mld"] if "DEGAS" in sysn else []) + ["PAC Tank"]
                        blk_ = {}
                        for nm_, z in zip(items, zones(r, len(items), 2.2)):
                            blk_[nm_] = fit_block(nm_, *z)
                        if ro_spread:
                            spread_ro_room(blk_)
            refresh()
        except Exception as ex_:
            say("equipment skipped: %s" % str(ex_)[:120])
    if eq_on and lab_groups_:
        try:
            resolve_labels()
        except Exception as ex_:
            say("label clean-up skipped: %s" % str(ex_)[:120])
    # ---------------- free space (compact layout, user 2026-11-16): light hatch + "FREE SPACE" and its size
    for r in free_:
        fb = rect_m(r["x"], r["y"], r["w"], r["h"], layer="RCC Wall")
        hatch(fb, (), "ANSI31", 8, scale=0.6 * S / 0.187, layer="hatch2", transp=70, assoc=False)
        cx_, cy_ = M(r["x"] + r["w"] / 2, r["y"] + r["h"] / 2)
        rot_ = r["h"] > r["w"] * 1.3
        span_ = r["h"] if rot_ else r["w"]
        th_ = min(0.30, span_ * 0.85 / (10 * 0.95), span_ * 0.85 / (26 * 0.6 * 0.95), (r["w"] if rot_ else r["h"]) * 0.28)
        if th_ < 0.06:
            continue
        ang_ = math.pi / 2 if rot_ else 0.0
        dx_, dy_ = (-th_ * 0.8, 0.0) if rot_ else (0.0, th_ * 0.8)
        text_c(cx_ + dx_, cy_ + dy_, "FREE SPACE", th_, "text c", 8, ang_)
        text_c(cx_ - dx_, cy_ - dy_, f"{r['w']:.2f} x {r['h']:.2f} m = {r['w'] * r['h']:.1f} m2", th_ * 0.6, "text c", 8, ang_)
    # ---------------- road + evaporator area
    if mee:
        say("road and evaporator area ...")
        rx = W
        road = rect_m(rx, 0, ROAD_W, H, layer="0", color=8)
        hatch(road, (), "ANSI31", 8, scale=1.0 * S / 0.187, layer="0", transp=40)
        for fy in (0.25, 0.55, 0.85):
            cxr, cyr = M(rx + ROAD_W / 2, H * fy)
            mtext(cxr, cyr, 12 * S, "\\fArial|b1|i0|c0|p0;Road", 2.7 * S, "text c", 5, attach=5, rot=math.pi / 2)
        ex0 = rx + ROAD_W
        mr = rect_m(ex0, 0, mee_w, H, layer="0", color=30)
        bw_, bh_ = min(mee_w * 0.8, 26 * S), 9 * S
        bx_, by_ = ex0 + mee_w / 2 - bw_ / 2, H / 2 - bh_ / 2
        box = rect_m(bx_, by_, bw_, bh_, layer="0", color=30)
        hatch(mr, [box], "ANSI31", 30, scale=1.0 * S / 0.187, layer="0")
        cxm, cym = M(ex0 + mee_w / 2, H / 2)
        mtext(cxm, cym, bw_, "Evaporator\\PArea", 3.2 * S, "0", None, attach=5)
    refresh()
    # ---------------- circular clarifier (legacy flowcharts): own round RCC tank below the block, centred on the
    # biological tanks, with its centre well, launder and scraper bridge
    if clar_:
        say("circular clarifier ...")
        R_ = clar_["D"] / 2.0
        Ro_ = R_ + clar_["wall"]
        bio_rs = [q for v in units if v["key"] == "bio" for q in v.get("rects") or []]
        if bio_rs:
            xa_, xb_ = min(q["x"] for q in bio_rs), max(q["x"] + q["w"] for q in bio_rs)
        else:
            xa_, xb_ = 0.0, W
        ccx = min(max((xa_ + xb_) / 2.0, Ro_), max(Ro_, W - Ro_))
        ccy = -(CL_GAP + Ro_)
        try:
            co_ = ms.AddCircle(pt(*M(ccx, ccy)), Ro_)
            co_.Layer = "RCC Wall"
            ci_ = ms.AddCircle(pt(*M(ccx, ccy)), R_)
            ci_.Layer = "RCC Wall"
            hatch(co_, [ci_], "SOLID", None, layer="hatch2", assoc=False)
            for rr_, lt_ in ((R_ - 0.6, "HIDDEN"), (max(0.6, clar_["D"] * 0.08), None)):   # launder, centre well
                c_ = ms.AddCircle(pt(*M(ccx, ccy)), rr_)
                c_.Layer = "RCC Wall"
                if lt_:
                    try:
                        c_.Linetype = lt_
                    except Exception:
                        pass
            for dy_ in (-0.5, 0.5):                     # scraper bridge across the tank
                ln_ = ms.AddLine(pt(*M(ccx - Ro_, ccy + dy_)), pt(*M(ccx + Ro_, ccy + dy_)))
                ln_.Layer = "EQUIPMENT"
        except Exception as ex_:
            say("clarifier: %s" % str(ex_)[:80])
        bsc_ = S / 0.16
        balloon(*M(ccx, ccy + R_ * 0.5), clar_.get("sno") or "", bsc_)
        th_c = min(0.9, R_ * 0.12)
        text_c(*M(ccx, ccy - R_ * 0.35), "Circular Clarifier", th_c, "text c", 7)
        text_c(*M(ccx, ccy - R_ * 0.35 - 1.6 * th_c), "dia %.2f m" % clar_["D"], th_c * 0.8, "text c", 5)
    # ---------------- client site boundary
    site = plan.get("site")
    if site and not site.get("compact") and site.get("draw_L"):    # compact block = the client space itself
        # client's area (user 2026-11-21): the layout lies inside it, what is left over is marked "Free space"
        sx0_, sy0_ = site.get("x0", -1.2), site.get("y0", -1.2)
        sL_, sW_ = site["draw_L"], site["draw_W"]
        for f_ in site.get("free") or []:
            fr_ = rect_m(f_["x"], f_["y"], f_["w"], f_["h"], layer="0", color=3, ltype="DASHDOT")
            try:
                hatch(fr_, pattern="ANSI31", color=3, scale=max(1.0, 12.0 * S), layer="0", transp=70)
            except Exception:
                pass
            th_f = max(1.8 * S, min(0.6, 0.12 * min(f_["w"], f_["h"]), f_["w"] / 12.0))
            vert_ = f_["h"] > 2.0 * f_["w"]                         # a narrow upright strip: the text turned
            # beside the block: right of the block's height dimension (it stands 8 mm off the wall)
            fxc, fyc = M(f_["x"] + (max(f_["w"] / 2, min(f_["w"] - 1.5, 8.0 * S + 2.5)) if f_["y"] < H else f_["w"] / 2), f_["y"] + f_["h"] / 2)
            if vert_ and f_["y"] < H and f_["w"] < 8.0 * S + 2.4:
                # a strip too narrow for upright text beside the block's height dimension: one line above the strip
                th_f = max(1.8 * S, 0.45)
                text_c(*M(f_["x"] + f_["w"] / 2, f_["y"] + f_["h"] + 0.35 + th_f / 2), f"Free space {f_['w']:.2f} x {f_['h']:.2f} m", th_f, "0", 3)
            elif vert_:
                th_f = max(1.8 * S, min(0.6, 0.12 * f_["w"] * 3, f_["h"] / 12.0, f_["w"] * 0.3))
                if f_["y"] < H:                                      # beside the block: past its height dimension
                    fxc, fyc = M(f_["x"] + max(f_["w"] - 1.1 * th_f, min(f_["w"] / 2, 8.0 * S + 1.0)), f_["y"] + f_["h"] / 2)
                text_c(fxc - 0.8 * th_f, fyc, "Free space", th_f, "0", 3, rot=math.pi / 2)
                text_c(fxc + 0.8 * th_f, fyc, f"{f_['w']:.2f} x {f_['h']:.2f} m", th_f * 0.8, "0", 3, rot=math.pi / 2)
            elif f_["y"] >= H:
                # the strip above the block: one line near its right end, clear of the block's length dimension
                th_f = max(1.8 * S, min(0.5, 0.3 * f_["h"]))
                fxc, fyc = M(f_["x"] + 0.8 * f_["w"], f_["y"] + (f_["h"] - 1.2 * th_f if f_["h"] >= 2.5 else f_["h"] / 2))
                text_c(fxc, fyc, f"Free space {f_['w']:.2f} x {f_['h']:.2f} m", th_f, "0", 3)
            else:
                text_c(fxc, fyc + 0.8 * th_f, "Free space", th_f, "0", 3)
                text_c(fxc, fyc - 0.8 * th_f, f"{f_['w']:.2f} x {f_['h']:.2f} m", th_f * 0.8, "0", 3)
        sb = rect_m(sx0_, sy0_, sL_, sW_, layer="0", color=1, ltype="DASHDOT")
        cxs, cys = M(sx0_ + sL_ / 2, sy0_ - 0.9)                    # under the area: its outline is the block's outer wall
        given_ = " x ".join(f"{v:.1f}" if v else "auto" for v in (float(site.get("L") or 0), float(site.get("W") or 0)))
        text_c(cxs, cys, f"CLIENT AREA {given_} m - {site.get('msg', '')}", 1.8 * S, "0", 1)
    # ---------------- dimensions (blue, JK) + inlet text
    say("dimensions ...")
    top_y = H + 9.0 * S
    a, b = M(0, H), M(W, H)
    dim(a, b, (a[0] + W / 2, b[1] + 9.0 * S), 0.0)
    # no height dimension on the left (user 2026-11-18: removed, the block stays where it is); the right one stays
    right = W + ((ROAD_W + mee_w) if mee else 0.0)
    a, b = M(right, 0), M(right, H)
    dim(a, b, (a[0] + 8.0 * S, a[1] + H / 2), math.pi / 2)
    if mee:
        a, b = M(W + ROAD_W, H), M(W + ROAD_W + mee_w, H)
        dim(a, b, (a[0] + mee_w / 2, b[1] + 9.0 * S), 0.0)
    if not scr_left:
        xi, yi = M(-5.5 * S, H * 0.22)
        mtext(xi, yi, 40 * S, f"Effluent Inlet Flow\\P{int(plan['Q'])} m3/day", 2.9 * S, "0", 3, attach=5, rot=math.pi / 2)
    _ = top_y
    refresh()
    # ---------------- schedule grid (his columns), notes, note legend, TENTATIVE, title block
    say("schedule, notes and title block ...")
    groups = [rows[i:i + per] for i in range(0, len(rows), per)][:3]
    pitch = (SCHED_TOP - SCHED_BOT) / (per + 1)
    th_s = min(2.7, pitch * 0.48)
    for gi, grp in enumerate(groups):
        c0, c1, c2, c3 = GROUPS[gi]
        for j in range(per + 2):
            yy = SCHED_TOP - j * pitch
            ln = ms.AddLine(pt(*Ps(c0, yy)), pt(*Ps(c3, yy)))
            ln.Layer = "0"
        for cx in (c0, c1, c2, c3):
            ln = ms.AddLine(pt(*Ps(cx, SCHED_TOP)), pt(*Ps(cx, SCHED_BOT)))
            ln.Layer = "0"
        for txt_, xx, f_, x1_ in (("S.no", c0 + 0.8, 0.9, c1), ("Tank Description", c1 + 1.5, 1.0, c2), ("Water Volume", c2 + 0.5, 0.68, c3)):
            # header text never wider than its column (user 2026-11-24: "Water Volume" ran over the last column line)
            fh_ = min(th_s * f_, (x1_ - xx - 0.6) / (0.66 * len(txt_)))
            tx = ms.AddText(txt_, pt(*Ps(xx, SCHED_TOP - pitch * 0.72)), fh_ * S)
            tx.Layer = "0"
        for j, row in enumerate(grp, 1):
            yy = SCHED_TOP - (j + 0.72) * pitch
            sno, desc, vol = row[0], row[1], row[2]
            tx = ms.AddText(sno, pt(*Ps(c0 + 2.0, yy)), th_s * S)
            tx.Layer = "0"
            room = c2 - c1 - 2.5
            fh = th_s if len(desc) * 0.62 * th_s <= room else max(1.6, room / (0.62 * len(desc)))
            tx = ms.AddText(desc, pt(*Ps(c1 + 1.5, yy)), fh * S)
            tx.Layer = "0"
            if vol != "-":
                mtext(Ps(c2 + 1.5, 0)[0], Ps(0, yy + th_s)[1], (c3 - c2) * S, "\\A1;" + vol.replace(" m3", " m\\H0.70x;\\S3^;"), th_s * S, "0", attach=1)
            else:
                tx = ms.AddText("-", pt(*Ps((c2 + c3) / 2, yy)), th_s * S)
                tx.Layer = "0"
    notes = [f"Effluent water Inlet :{int(plan['Q'])} m3/Day", f"Tank Height : {plan['H1']:02.0f} SWD + 0.5 FB" if float(plan['H1']).is_integer() else f"Tank Height : {plan['H1']} SWD + 0.5 FB",
             "All Dimensions are in Meters", "(* Equipment Supply Will be as Per proposal )"]
    notes += [_ret_line(r) for r in plan.get("retention") or []]
    notes += list(plan.get("notes_extra") or [])
    kind_ = "STP" if "STP" in str((plan.get("proposal") or {}).get("plant_type") or "").upper() else "ETP"
    notes.append(f"Required  Area for {kind_}: ({W:.2f} m x {H:.2f} m) {W * H:.0f} m\\H0.70x;\\S2^;\\H1.4286x;")
    if mee:
        notes.append(f"Required  Area for MEE: ({mee_w:.2f} m x {H:.2f} m) {mee_w * H:.0f} m\\H0.70x;\\S2^;\\H1.4286x;")
    if site:
        notes.append("Client area (L x W) %s m : %s" % (" x ".join(f"{float(v):.1f}" if v else "auto" for v in (site.get("L"), site.get("W"))), site.get("msg", "")))
    tent_ = "\\fArial|b1|i0|c0|p0;\\BTENTATIVE"
    # notes in a box right after the schedule, TENTATIVE in a box of its own between the notes and the title block
    # (user 2026-11-16 EAKTA WTT-0839 format; user 2026-11-24: also with three schedule groups - the notes box then
    # takes the room left of a narrow box with TENTATIVE standing upright, never a box above the title block)
    x_n0 = GROUPS[max(1, len(groups)) - 1][3]
    bh_ = SCHED_TOP - SCHED_BOT
    room_ = TITLE_X0 - x_n0
    wide_ = room_ >= 100.0
    nh = min(2.3 if wide_ else 2.0, (bh_ - 4.0) / (len(notes) * 1.9))
    plain_ = [re.sub(r"\\[A-Za-z][^;]*;|\\S\d\^;", "", n_) for n_ in notes]
    if wide_:
        nw_ = min(max(70.0, max(len(p_) for p_ in plain_) * nh * 0.72 + 6.0), room_ - 45.0)
    else:
        nw_ = room_ - 20.0
    while nh > 1.0 and sum(math.ceil(len(p_) * nh * 0.72 / (nw_ - 5.0)) for p_ in plain_) * nh * 1.9 > bh_ - 4.0:
        nh -= 0.05                                             # wrapped lines too: shrink until it all fits
    rect_s(x_n0, SCHED_BOT, nw_, bh_, layer="0")
    mtext(*Ps(x_n0 + 2.5, SCHED_TOP - 2.0), (nw_ - 4.0) * S, "\\A1;" + "\\P".join(notes), nh * S, "0", attach=1)
    x_t0 = x_n0 + nw_
    tw_ = TITLE_X0 - x_t0
    rect_s(x_t0, SCHED_BOT, tw_, bh_, layer="0")
    if tw_ >= 30.0:
        th_t = min(5.0, (tw_ - 6.0) / 7.6)
        mtext(*Ps((x_t0 + TITLE_X0) / 2, (SCHED_TOP + SCHED_BOT) / 2), 60 * S, tent_, th_t * S, "text c", 1, attach=5, rot=math.radians(18))
    else:
        th_t = min(4.5, (tw_ - 4.0) / 1.3, (bh_ - 6.0) / 7.6)
        mtext(*Ps((x_t0 + TITLE_X0) / 2, (SCHED_TOP + SCHED_BOT) / 2), 60 * S, tent_, th_t * S, "text c", 1, attach=5, rot=math.pi / 2)
    # title block values
    ptype = str(pr.get("plant_type") or "ETP")
    industry = {"ETP": "Effluent Treatment Plant", "STP": "Sewage Treatment Plant", "WTP": "Water Treatment Plant",
                "ZLD": "Zero Liquid Discharge Plant"}.get(ptype.upper(), ptype if "plant" in ptype.lower() else f"{ptype} Plant")
    vals = dict(name=pr.get("customer") or "-", industry=industry,
                nationality=str(pr.get("country") or "INDIA").upper(), desc="Tentative General Layout Drawing", date=datetime.date.today().strftime("%d-%m-%Y"),
                projno=(pr.get("project") or pr.get("id") or "-"), scale="-", format="A3", sheet="01 OF 01",
                dwgno=f"{(pr.get('project') or pr.get('id') or 'WTT')}-100A-REV{rev_no(plan)}", drawn="-", checked="-", approved="-",
                rev=rev_no(plan))
    # value cells of his title block (x0, x1, y0, y1 in sheet mm, read from the BORDER block lines);
    # NAME / TYPE / DESCRIPTION values sit right of their label text ("NAME   :")
    CELLS = dict(name=(346.0, 399.6, 59.7, 67.1), industry=(346.0, 399.6, 52.3, 59.7), desc=(346.0, 399.6, 44.8, 52.3),
                 nationality=(400.4, 417.0, 52.3, 59.7), projno=(400.4, 417.0, 38.9, 44.8), date=(333.3, 352.7, 38.9, 44.8),
                 scale=(333.3, 352.7, 33.7, 38.9), format=(352.7, 365.7, 33.7, 38.9), sheet=(365.7, 379.5, 33.7, 38.9),
                 dwgno=(379.5, 417.0, 33.7, 38.9), drawn=(333.3, 352.7, 28.0, 33.7), checked=(333.3, 352.7, 22.2, 28.0),
                 approved=(333.3, 352.7, 16.5, 22.2), rev=(333.3, 352.7, 10.7, 16.5))
    for k_, (x0c, x1c, y0c, y1c) in CELLS.items():
        v_ = str(vals[k_])
        w_c, h_c = x1c - x0c - 1.2, y1c - y0c
        # his sizes: about 1.3-1.5 mm, plain black, same weight as the printed labels
        hh = min(1.5 if k_ in ("name", "industry", "desc") else 1.3, h_c * 0.3, w_c / (0.78 * max(len(v_), 1)))
        txt_ = "\\fArial|b0|i0|c0|p0;" + v_.replace("\\", "/")
        cx_, cy_ = Ps((x0c + x1c) / 2, (y0c + y1c) / 2)
        mtext(cx_, cy_, w_c * S, txt_, hh * S, "0", None, attach=5)   # middle-centre
    refresh()
    try:
        app.ZoomExtents()
    except Exception:
        pass
    doc.Save()
    say(f"saved {os.path.basename(dwg)}  (1 mm on A3 = {S:g} m, scale 1:{int(round(S * 1000))})")
    pdf = os.path.join(out_dir, name + ".pdf")
    png = os.path.join(out_dir, name + ".png")
    ok = export_pdf_png(app, doc, pdf, png, say)
    if live:
        front()
    else:
        doc.Close(True)
    return dict(dwg=dwg, pdf=pdf if ok else None, png=png if ok else None, scale_m_per_mm=S, scale=f"1:{int(round(S * 1000))}")


def export_pdf_png(app, doc, pdf, png, say=None):
    """BricsCAD EXPORTPDF of the model extents, then a PNG of the drawn sheet (white margins cropped)."""
    say = say or (lambda m: None)
    try:
        if os.path.exists(pdf):
            os.remove(pdf)
        old = doc.GetVariable("FILEDIA")
        doc.SetVariable("FILEDIA", 0)
        for var, val in (("PDFPAPERSIZEOVERRIDE", 1), ("PDFPAPERWIDTH", 420), ("PDFPAPERHEIGHT", 297), ("PDFZOOMTOEXTENTSMODE", 1)):
            try:                                                   # A3 landscape page so the sheet fills it
                doc.SetVariable(var, val)
            except Exception:
                pass
        doc.SendCommand('_EXPORTPDF "' + pdf + '"\n')
        # up to 3 min: on the M: network share the export can take well over 30 s (user 2026-12-08: layout sheets
        # saved there came out without a PDF); then wait until the file stops growing
        last_ = -1
        for _ in range(360):
            if os.path.exists(pdf) and os.path.getsize(pdf) > 0:
                sz_ = os.path.getsize(pdf)
                if sz_ == last_:
                    break
                last_ = sz_
            time.sleep(0.5)
        time.sleep(0.5)
        try:
            doc.SetVariable("FILEDIA", old)
        except Exception:
            pass
        if not os.path.exists(pdf):
            say("PDF export did not finish")
            return False
        # rasterise in a child process: MuPDF holds the GIL while rendering the dense concrete hatches,
        # which would freeze the web server for ~45 s
        import subprocess
        import sys as _sys
        code = ("import sys, fitz\nfrom PIL import Image, ImageChops\n"
                "pdf, png = sys.argv[1], sys.argv[2]\n"
                "d = fitz.open(pdf); pix = d[0].get_pixmap(dpi=160); d.close()\n"
                "tmp = png + '.tmp.png'; pix.save(tmp)\n"
                "im = Image.open(tmp).convert('RGB'); bb = ImageChops.difference(im, Image.new('RGB', im.size, 'white')).getbbox()\n"
                "im = im.crop((max(0, bb[0]-10), max(0, bb[1]-10), min(im.width, bb[2]+10), min(im.height, bb[3]+10))) if bb else im\n"
                "im.save(png)\nimport os; os.remove(tmp)\n"
                "if bb:\n"                                   # crop the PDF page to the sheet (and turn it landscape)
                "    k = 72.0 / 160.0\n"
                "    d = fitz.open(pdf); pg = d[0]; r0 = pg.rect\n"
                "    cb = fitz.Rect(max(0, bb[0]*k-4), max(0, bb[1]*k-4), min(r0.width, bb[2]*k+4), min(r0.height, bb[3]*k+4))\n"
                "    pg.set_cropbox(cb)\n"
                "    if cb.width < cb.height * 0.9 and False: pass\n"
                "    out = pdf + '.crop.pdf'; d.save(out); d.close(); os.replace(out, pdf)\n")
        say("rendering the preview image ...")
        subprocess.run([_sys.executable, "-I", "-c", code, pdf, png], check=True, timeout=300, capture_output=True)
        say(f"PDF + preview: {os.path.basename(pdf)}")
        return True
    except Exception as ex:
        say("PDF export failed: " + str(ex)[:80])
        return False
