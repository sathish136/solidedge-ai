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
ROAD_W = 6.0
# schedule grid (sheet mm): column boundaries per group, row band
GROUPS = [(3.3, 13.0, 61.0, 82.0), (82.0, 92.0, 150.0, 170.0), (170.0, 180.0, 238.0, 252.0)]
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
    names = [(alt, (1.7, 1.5, 1.3, 1.15, 1.0, 0.85), True)] if (force_alt and alt) else \
        [(nm, (1.7, 1.5, 1.3, 1.15, 1.0), False)] + ([(alt, (1.7, 1.5, 1.3, 1.15, 1.0, 0.85), True)] if alt else [])
    for name, fonts, is_alt in names:
        for with_size in (True, False):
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
    return f"{name} Retention Time: {int(hrs):02d} Hrs"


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
    two_groups = len(rows) <= 20
    # ---------------- scale: fit the plan (ETP + road + evaporator + dimension margins) into the plan region
    mee_w = mee["L"] if mee else 0.0
    plan_w = W + ((ROAD_W + mee_w) if mee else 0.0)
    reg = (14.0, 78.0, 408.0, 284.0) if two_groups else (14.0, 78.0, 314.0, 284.0)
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
    site_ = None if (site_ and site_.get("compact")) else site_
    # extents in plan metres: the client site boundary (drawn from -1.7, -1.7) must fit on the sheet too
    ex0 = -1.7 if site_ else 0.0
    ex1 = max(plan_w, site_["L"] - 1.7) if site_ else plan_w
    ey1 = max(H, site_["W"] - 1.7) if site_ else H
    fit_w, fit_h = ex1 - ex0, ey1 - ex0
    S = max(fit_w / rw, fit_h / rh)
    nice = [0.05, 0.06, 0.075, 0.08, 0.1, 0.12, 0.125, 0.15, 0.16, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.75, 0.8, 1.0, 1.2, 1.5, 2.0]
    S = next((v for v in nice if v >= S), S)
    ox = (reg[0] + 16.0 + LEFT_X) * S + ((rw * S) - fit_w) / 2.0 - ex0
    oy = (reg[1] + 8.0) * S + ((rh * S) - fit_h) / 2.0 - ex0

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

    def balloon(x, y, num, scale):
        try:
            br = ms.InsertBlock(pt(x, y), "Number Balloon", scale, scale, scale, 0.0)
            br.Layer = "0"
            for a in br.GetAttributes():
                if a.TagString.upper() == "NUMBER":
                    a.TextString = num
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
        if mode == "stack":
            top = cy + (2 * rb + 0.2 + tb) / 2
            balloon(cx, top - rb, sno, bs)
            y = top - 2 * rb - 0.2
            for s_, hh, lay, col, p_ in rows:
                text_c(cx, y - p_ / 2, s_, hh, lay, col)
                y -= p_
        elif mode == "side":
            x = cx - (2 * rb + 0.3 + tw) / 2
            balloon(x + rb, cy, sno, bs)
            y = cy + tb / 2
            for s_, hh, lay, col, p_ in rows:
                text_c(x + 2 * rb + 0.3 + tw / 2, y - p_ / 2, s_, hh, lay, col)
                y -= p_
        else:                                                      # along a slim cell: balloon on top, text turned 90 deg
            yt = cy + (2 * rb + 0.3 + tw) / 2
            balloon(cx, yt - rb, sno, bs)
            x = cx - tb / 2                                        # first line leftmost (turned text faces -x)
            for s_, hh, lay, col, p_ in rows:
                text_c(x + p_ / 2, yt - 2 * rb - 0.3 - tw / 2, s_, hh, lay, col, math.pi / 2)
                x += p_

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
    if daf_u:                                                      # slab under the DAF tanks, wall to wall
        ax0_, ay0_, ax1_, ay1_ = daf_u["access"]
        sl_rects.append((ax0_, ay0_, ax1_, ay1_))
        daf_slab = (ax0_, ay0_, ax1_, ay1_)                        # lower level: never merged with the walkways
        lr_ = next((r for r in lift_rects), None)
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
        by0, by1 = 0.0, H
        slab_box = (bx0, by0, bx1, by1)
        slab_boxes.append(slab_box)
        holes_ = []
        dt = next((u for u in units if u["key"] == "dt"), None)
        if dt:
            r = dt["rects"][0]
            cxm, cym = r.get("ct_open") or (r["x"] + r["w"] / 2, r["y"] + r["h"] / 2)   # under the cooling tower
            holes_.append((cxm - 0.92, cym - 0.92, cxm + 0.92, cym + 0.92))
        rooms_ = [o for o in plan.get("overlays") or [] if o["name"] in ("Blower Room", "Electrical Panel Room")]
        adds_ = [(o["x"], o["y"], o["x"] + o["w"], o["y"] + o["h"]) for o in plan.get("overlays") or [] if o.get("kind") == "slab"]
        if rooms_:                                                 # blower + panel rooms stand on a concrete floor slab
            adds_.append((min(o["x"] for o in rooms_), min(o["y"] for o in rooms_),   # (user 2026-11-12: fill them,
                          max(o["x"] + o["w"] for o in rooms_), max(o["y"] + o["h"] for o in rooms_)))   # no wall hatch)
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
    covered = list(sl_rects) + ([fo_box] if fo else [])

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
        lvl = [q_ for q_ in covered if q_ != daf_slab]
        side_a = [((max(lo, y0_), min(hi, y1_)) if vert else (max(lo, x0_), min(hi, x1_))) for x0_, y0_, x1_, y1_ in lvl
                  if (vert and abs(x1_ - c) < 1e-3 and x1_ - x0_ > 1e-3) or (not vert and abs(y1_ - c) < 1e-3 and y1_ - y0_ > 1e-3)]
        side_b = [((max(lo, y0_), min(hi, y1_)) if vert else (max(lo, x0_), min(hi, x1_))) for x0_, y0_, x1_, y1_ in lvl
                  if (vert and abs(x0_ - c) < 1e-3 and x1_ - x0_ > 1e-3) or (not vert and abs(y0_ - c) < 1e-3 and y1_ - y0_ > 1e-3)]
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
    band, _ = slab_region((0, 0, W, H), [cell_outline(r, 0.0) for r in cells], covered)   # wall band outside the slabs
    for a_, b_, c_, d_ in band:
        bd_ = rect_m(a_, b_, c_ - a_, d_ - b_, layer="hatch2")
        hatch(bd_, (), "SOLID", None, layer="hatch2", assoc=False)
        try:
            bd_.Delete()
        except Exception:
            pass
    rect_m(0, 0, W, H, layer="RCC Wall")
    mo = rect_m(0, 0, W, H, layer="0", color=6)
    refresh()
    # ---------------- slabs over the biological group, the distribution tank and the RO group
    say("slabs, rooms over tanks, walkways ...")
    if sl_rects:
        if bio_rects and dt:                                       # (slab extent shows by its hatch; no box line)
            rect_m(cxm - 0.92, cym - 0.92, 1.84, 1.84, layer="Hidden Wall")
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
        fr = rect_m(fo_box[0], fo_box[1], fo_box[2] - fo_box[0], fo_box[3] - fo_box[1], layer="Hidden Wall", ltype="HIDDEN")
        hatch(fr, (), "CONCRETE2", 9, scale=0.05 * S / 0.187, layer="Hidden Wall", transp=70)
        # brick walls round the filtration room, brick hatch (user 2026-11-14, like the blower room), standing on the
        # RCC walls round the room: outer line = the walls' outer faces (user's mark-up 2026-11-14)
        bx0_, by0_, bx1_, by1_ = fo_box
        ow = rect_m(bx0_, by0_, bx1_ - bx0_, by1_ - by0_, layer="BRICK WALL", color=32)
        iw = rect_m(bx0_ + 0.23, by0_ + 0.23, bx1_ - bx0_ - 0.46, by1_ - by0_ - 0.46, layer="BRICK WALL", color=32)
        hatch(ow, [iw], "ANGLE", 32, scale=0.02 * S / 0.187, layer="BRICK WALL")
    refresh()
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
                if abs(ex["y"] - ov["y"]) < 1e-6:
                    xs_ = ex["x"] + ex["w"] if ex["x"] < ov["x"] else ex["x"]
                    a_, b_ = M(xs_, y0_ + 0.23), M(xs_, y0_ + h_ - 0.23)
                else:
                    ys_ = ex["y"] + ex["h"] if ex["y"] < ov["y"] else ex["y"]
                    a_, b_ = M(x0_ + 0.23, ys_), M(x0_ + w_ - 0.23, ys_)
                ln = ms.AddLine(pt(*a_), pt(*b_))
                ln.Layer = "BRICK WALL"
                cxe, cye = M(ex["x"] + ex["w"] / 2, ex["y"] + ex["h"] / 2)
                text_c(cxe, cye, "Electrical Panel Room", 1.6 * S, "text c", 5, math.pi / 2 if ex["h"] > ex["w"] else 0.0)
            if ov["h"] > ov["w"]:                                  # long side vertical: label along it
                cxb, cyb = M(ov["x"] + ov["w"] / 2, ov["y"] + ov["h"] / 2)
                text_c(cxb, cyb, "Biological Blower", 1.9 * S, "text c", 5, math.pi / 2)
            else:
                cxb, cyb = M(ov["x"] + ov["w"] / 2, ov["y"] + ov["h"] * 0.8)
                text_c(cxb, cyb, "Biological Blower", 1.9 * S, "text c", 5)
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
        for i in range(n_ + 1):
            for c0 in (0.0, P_ + A_):
                xa, ya = at(i * (P_ + B_), c0)
                pil_ = rect_m(xa, ya, P_, P_, layer="RCC Wall")
                hatch(pil_, (), "SOLID", None, layer="hatch2")
        for i in range(n_):
            (xa, ya), (xb, yb) = at(P_ + i * (P_ + B_), P_), at(P_ + i * (P_ + B_) + B_, P_ + A_)
            x0c, y0c, x1c, y1c = min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)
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
        tx_, ty_ = M(ov["x"] + ov["w"] / 2, ov["y"] + ov["h"] / 2)
        nm_ = ov["name"] + (f" ({n_} Nos)" if n_ > 1 else "")
        rot_ = vert and n_ > 1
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
        return M(x, y), w, h, nm, r.get("short"), size_txt, under, had_lab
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
                    ln.Layer = "RCC Wall"
                poly([(cx_ - o, cy_ - o), (cx_ + o, cy_ - o), (cx_ + o, cy_ + o), (cx_ - o, cy_ + o)])
            if u["key"] == "bulk":
                hb = rect_m(r["x"], r["y"], r["w"], r["h"], layer="EQUIPMENT")
                hatch(hb, (), "ANSI37", 9, scale=0.25 * S / 0.187, layer="EQUIPMENT", transp=60)
            if u["key"] == "screener":
                # green inlet arrow into the screener channel
                ya = y0_ + r["h"] / 2
                if scr_left:                                       # from under the inlet text, tip just inside
                    bx_ = M(0, 0)[0]
                    tip = x0_ + min(0.6, r["w"] * 0.15) + 1.6 * S
                    ln = ms.AddLine(pt(bx_ - (3.0 + INL_W) * S, ya), pt(tip, ya))
                    mtext(bx_ - 3.0 * S, ya + 0.9 * S, INL_W * S, "\\P".join(inl_txt), INL_H * S, "0", 3, attach=9)
                else:
                    ln = ms.AddLine(pt(x0_ - 4.0 * S * 2, ya), pt(x0_ + r["w"] * 0.4, ya))
                    tip = x0_ + r["w"] * 0.4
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
            (lx0, ly0), lw, lh, nm, alt, size_txt, under_room, had_lab = label_in(u, k)
            spec = None if under_room else (fit_label(nm, size_txt, lw, lh, S, 0.375 * bscale, alt=alt, **group)
                                            or fit_label(nm, size_txt, lw, lh, S, 0.375 * bscale, alt=alt))
            if spec:
                draw_label(lx0, ly0, lw, lh, sno, spec, size_txt)
            elif u["key"] == "screener" and not had_lab:           # channel too shallow: balloon under its wall
                balloon(x0_ + r["w"] / 2, y0_ - t - 0.375 * bscale * 0.92, sno, bscale * 0.8)
            else:
                balloon(lx0 + lw / 2, ly0 + lh / 2, sno, bscale if min(lw, lh) > 2.0 else bscale * 0.8)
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
    # ---------------- client site boundary
    site = plan.get("site")
    if site and not site.get("compact"):                           # compact block = the client space itself
        sb = rect_m(-1.7, -1.7, site["L"], site["W"], layer="0", color=1, ltype="DASHDOT")
        cxs, cys = M(-1.7 + site["L"] / 2, -1.7 + site["W"] - 0.4)
        text_c(cxs, cys, f"CLIENT SITE {site['L']:.1f} x {site['W']:.1f} m - {site.get('msg', '')}", 1.8 * S, "0", 1)
    # ---------------- dimensions (blue, JK) + inlet text
    say("dimensions ...")
    top_y = H + 9.0 * S
    a, b = M(0, H), M(W, H)
    dim(a, b, (a[0] + W / 2, b[1] + 9.0 * S), 0.0)
    a, b = M(0, 0), M(0, H)
    dim(a, b, (a[0] - (INL_W + 6.0 if scr_left else 12.0) * S, a[1] + H / 2), math.pi / 2)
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
    per = 10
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
        for txt_, xx, f_ in (("S.no", c0 + 0.8, 0.9), ("Tank Description", c1 + 1.5, 1.0), ("Water Volume", c2 + 0.5, 0.68)):
            tx = ms.AddText(txt_, pt(*Ps(xx, SCHED_TOP - pitch * 0.72)), th_s * f_ * S)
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
        notes.append(f"Client site {site['L']:.1f} m x {site['W']:.1f} m : {site.get('msg', '')}")
    tent_ = "\\fArial|b1|i0|c0|p0;\\BTENTATIVE"
    if two_groups:
        # notes in a box right after the schedule, TENTATIVE in a box of its own up to the title block (user
        # 2026-11-16, EAKTA WTT-0839 format)
        x_n0 = GROUPS[max(1, len(groups)) - 1][3]
        bh_ = SCHED_TOP - SCHED_BOT
        nh = min(2.3, (bh_ - 4.0) / (len(notes) * 1.9))
        plain_ = [re.sub(r"\\[A-Za-z][^;]*;|\\S\d\^;", "", n_) for n_ in notes]
        nw_ = min(max(70.0, max(len(p_) for p_ in plain_) * nh * 0.72 + 6.0), TITLE_X0 - x_n0 - 45.0)
        while nh > 1.2 and sum(math.ceil(len(p_) * nh * 0.72 / (nw_ - 5.0)) for p_ in plain_) * nh * 1.9 > bh_ - 4.0:
            nh -= 0.05                                             # wrapped lines too: shrink until it all fits
        rect_s(x_n0, SCHED_BOT, nw_, bh_, layer="0")
        mtext(*Ps(x_n0 + 2.5, SCHED_TOP - 2.0), (nw_ - 4.0) * S, "\\A1;" + "\\P".join(notes), nh * S, "0", attach=1)
        x_t0 = x_n0 + nw_
        rect_s(x_t0, SCHED_BOT, TITLE_X0 - x_t0, bh_, layer="0")
        th_t = min(5.0, (TITLE_X0 - x_t0 - 6.0) / 7.6)
        mtext(*Ps((x_t0 + TITLE_X0) / 2, (SCHED_TOP + SCHED_BOT) / 2), 60 * S, tent_, th_t * S, "text c", 1, attach=5, rot=math.radians(18))
    else:
        nx, ny, nw, nh = 322.5, 150.5, 96.0, min(2.5, 78.0 / (len(notes) * 1.75))
        rect_s(320.0, 70.0, 100.6, 82.5, layer="0")
        mtext(*Ps(nx, ny), nw * S, "\\A1;" + "\\P".join(notes), nh * S, "0", attach=1)
        mtext(*Ps(285.0, 24.0), 60 * S, tent_, 5.0 * S, "text c", 1, attach=5, rot=math.radians(18))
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
        for _ in range(60):
            if os.path.exists(pdf) and os.path.getsize(pdf) > 0:
                break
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
