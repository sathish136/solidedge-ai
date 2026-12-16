"""System-wise HYDRAULIC FLOW DRAWING sheets (A3, animated SVG + draft PDF) for a saved proposal, in the WTT-0774
hydraulic flow drawing style.

One sheet per P&ID system area (100 pretreatment, 1400 DAF, 900 MBR, 1600 CTS, 1500 degasser, 1200 UF, 300 RO ...),
plus "Sludge Handling" (the pretreatment area's SRS / thickener / press) and "Printing Stream" (a separate printing
inlet: printing screener, lifting sump, ammonia stripper, PVA removal, joining at the equalization tank).
Lines: process blue, sludge brown, treated water green, recirculation cyan, air purple, dosing grey (WTT-0774).
A line that leaves a sheet ends in a box naming the sheet it goes to; the other sheet names where it comes from.

Process chain (only the units the proposal has):
    screener -> lifting sump -> cooling tower I -> DAF -> equalization -> cooling tower II -> neutralization ->
    distribution -> denitrification -> biological -> clarifier feed -> lamella / clarifier -> MBR ->
    tertiary systems (CTS / colour removal -> contaminant removal -> DO increase -> degasser -> UF -> sand / carbon
    filters -> softener) -> RO
    sludge: lamella (else MBR) -> SRS -> biological (recirculation) and -> thickener; DAF -> thickener -> press -> cake
Air: each unit with blowers gets a blower, an air line into the tank and its diffuser grid. Dosing: each unit with
dosing pumps gets the pump and its injection line (chemical named). Flows: process units carry the line flow, sludge
units and sludge / recirculation lines their pump flow (costing tool pump models).
RO / RRO / NF areas get the RO train diagram of hydraulic.py (stages, boosters, line DN + velocity).

    python -I hydraulic_set.py PROP-26-10-0078 --pdf
"""
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.join(os.path.expanduser("~"), "Desktop", "ST8 3d")
sys.path.insert(0, HERE)
import hydraulic_plant as hp  # noqa: E402  (units, pump lines, escaping, generic sheet)
import pid_systems as psys  # noqa: E402

import hydraulic_pictorial as hpic  # noqa: E402  (pictorial body, line colours, font)

A3W, A3H = 1191, 842
LINE = hpic.LINE
PROCESS, SLUDGE, PERM, RECIRC, AIR, DOSE = hpic.PROCESS, hpic.SLUDGE, hpic.PERM, hpic.RECIRC, hpic.AIR, hpic.DOSE
TXT, GRID, MUTED = "#1b2433", hpic.NAVY, hpic.MUTED
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
MAIN = ["scr", "lift", "ct", "daf", "eq", "ct2", "nt", "dt", "dnt", "bio", "cft", "lam", "mbr"]
SLUDGE_UNITS = ["srs", "thk", "scp"]
SLUDGE_SHEET, PRINT_SHEET = "100S", "100P"
CHAIN_AREAS = (100, 1400, 900)        # main-chain areas: a unit here that is not on the chain is listed, not guessed
TERT_RANK = [(("CTS", "COLOR", "COLOUR", "TARS"), 1), (("CONTAMINANT",), 2), (("DO INCREASE",), 3), (("DEGASSER",), 4),
             (("ULTRA", "UF "), 5), (("QUARTZ", "SAND", "MULTI GRADE", "MGF", "ACF", "CARBON"), 6), (("SOFTENER",), 7)]
GAP_S, SW = 30, 100                   # stub box distance from the node, stub box width
ROW_PITCH, COL_PITCH, PER_ROW = 250, 150, 6


def _key(name, taken):
    """costing system name -> main chain node key (None: not on the main chain; CTS and printing are their own)"""
    n = name.upper()
    if "CTS" in n or "PRINTING" in n:
        return None
    rules = [("scr", "SCREEN" in n), ("lift", "LIFTING" in n), ("ct", "COOLING" in n),
             ("daf", "DAF" in n or "DISSOLVED AIR" in n), ("eq", "EQUALI" in n), ("nt", "NEUTRAL" in n),
             ("dt", "DISTRIB" in n), ("dnt", "DENITRI" in n or "ANOXIC" in n), ("bio", "BIOLOG" in n),
             ("cft", "CLARIFIER FEED" in n or "LAMELLA FEED" in n),
             ("lam", "LAMELLA" in n or "CLARIFIER" in n or "SETTLER" in n), ("srs", "SRS" in n or "SLUDGE RETURN" in n),
             ("thk", "THICK" in n), ("scp", "PRESS" in n or "DECANTER" in n), ("mbr", "MBR" in n)]
    k = next((k for k, hit in rules if hit), None)
    if k == "ct" and "ct" in taken:
        k = "ct2"
    return None if (k is None or k in taken) else k


def _label(k, u, present):
    n = u["name"].upper()
    return {"scr": "SCREENER", "lift": "LIFTING SUMP", "ct": "COOLING TOWER" + (" - I" if "ct2" in present else ""),
            "ct2": "COOLING TOWER - II", "daf": "DAF", "eq": "EQUALIZATION", "nt": "NEUTRALIZATION", "dt": "DISTRIBUTION",
            "dnt": "DENITRIFICATION", "bio": "BIOLOGICAL TANK", "cft": "CLARIFIER FEED",
            "lam": "CLARIFIER" if "CIRCULAR" in n else "LAMELLA SETTLER", "srs": "SRS TANK", "thk": "SLUDGE THICKENER",
            "scp": "BELT PRESS" if "BELT" in n else "DECANTER" if "DECANTER" in n else "SCREW PRESS", "mbr": "MBR"}[k]


def _placed(u, present, merged):
    """the costing unit u is drawn (as a chain unit or folded into one)"""
    return any(v is u or v.get("_orig") is u for v in list(present.values()) + merged)


def _trank(name):
    n = name.upper() + " "
    return next((r for kws, r in TERT_RANK if any(k in n for k in kws)), 8)


def _esc_txt(x, y, s, size=9, color=TXT, anchor="start", bold=False, weight=None):
    w = weight or ("600" if bold else "400")
    return ('<text x="%.1f" y="%.1f" font-size="%s" font-family="%s" font-weight="%s" fill="%s" text-anchor="%s">%s</text>'
            % (x, y, size, hpic.FONT, w, color, anchor, hp._esc(s)))


def _wrap(s, per=17):
    words, lines, cur = s.split(), [], ""
    for w_ in words:
        if cur and len(cur) + 1 + len(w_) > per:
            lines.append(cur)
            cur = w_
        else:
            cur = (cur + " " + w_).strip()
    if cur:
        lines.append(cur)
    return lines or [""]


def _port(n, side, off=0.0):
    x, y, w, h = n["x"], n["y"], n["w"], n["h"]
    return {"l": (x, y + h / 2 + off), "r": (x + w, y + h / 2 + off), "t": (x + w / 2 + off, y), "b": (x + w / 2 + off, y + h)}[side]


def _stub_box(n, side, lines, off=0.0, sw=SW):
    x, y, w, h = n["x"], n["y"], n["w"], n["h"]
    hh = 8 + 11 * len(lines)
    if side == "l":
        return x - GAP_S - sw, y + h / 2 - hh / 2 + off, sw, hh
    if side == "r":
        return x + w + GAP_S, y + h / 2 - hh / 2 + off, sw, hh
    if side == "t":
        return x + w / 2 - sw / 2 + off, y - GAP_S - hh, sw, hh
    return x + w / 2 - sw / 2 + off, y + h + GAP_S, sw, hh


def _box_port(bx, by, bw, bh, node_side):
    """point on the stub box that faces the node side"""
    return {"l": (bx + bw, by + bh / 2), "r": (bx, by + bh / 2), "t": (bx + bw / 2, by + bh), "b": (bx + bw / 2, by)}[node_side]


def _head(a, b, col, s=9.0):
    """filled arrow head at b, pointing from a (drawn as a polygon: the PDF converter drops SVG markers)"""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    base = (b[0] - s * ux, b[1] - s * uy)
    return ('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" fill="%s"/>'
            % (b[0], b[1], base[0] + s * 0.45 * px, base[1] + s * 0.45 * py, base[0] - s * 0.45 * px, base[1] - s * 0.45 * py, col))


def _poly(pts, kind, width=2.4, head=True):
    col = LINE[kind]
    d = "M" + " L".join("%.1f %.1f" % p_ for p_ in pts)
    o = '<path class="flow" d="%s" fill="none" stroke="%s" stroke-width="%s"/>' % (d, col, width)
    return o + (_head(pts[-2], pts[-1], col, 9.0 if width > 2 else 6.0) if head else "")


def _seg(a, b, kind, flow_txt=None):
    o = _poly([a, b], kind)
    if flow_txt:                                         # flow written beside the line
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        o += _esc_txt(mx + (4 if a[0] == b[0] else 0), my - (0 if a[0] == b[0] else 4), flow_txt, 7.5, LINE[kind],
                      "start" if a[0] == b[0] else "middle", True)
    return o


def _recirc(n, flow_txt=""):
    """cyan recirculation loop out of the top of a tank and back in (the tank's recirculation pumps)"""
    x, y, w = n["x"], n["y"], n["w"]
    top = y - 24
    x1, x2 = x + w * 0.22, x + w * 0.78
    return (_poly([(x1, y), (x1, top), (x2, top), (x2, y)], "recirc")
            + _esc_txt(x + w / 2, top - 6, ("RECIRCULATION " + flow_txt).strip(), 7.5, RECIRC, "middle", True))


def _air(n, nb):
    """blower (top left) -> air line into the tank -> diffuser grid along its floor"""
    x, y, w, h = n["x"], n["y"], n["w"], n["h"]
    cx, cy, fy = x + 7, y - 15, y + h - 5
    o = ['<circle cx="%.1f" cy="%.1f" r="7" fill="#fff" stroke="%s" stroke-width="1.4"/>' % (cx, cy, AIR),
         _esc_txt(cx, cy + 2.2, "AB", 5.5, AIR, "middle", True),
         _poly([(cx, cy + 7), (cx, fy), (x + w - 8, fy)], "air", 1.5, head=False),
         _head((cx, cy + 7), (cx, y + 4), AIR, 6.0)]
    for i in range(int((w - 20) // 14) + 1):
        o.append('<circle cx="%.1f" cy="%.1f" r="1.6" fill="%s"/>' % (cx + 6 + i * 14, fy, AIR))
    if nb:
        o.append(_esc_txt(cx + 10, cy + 2, "x%d" % nb, 6.5, AIR, "start", True))
    return "".join(o)


def _dose(n, chems):
    """dosing pump (top right) with its injection line into the unit"""
    x, y, w = n["x"], n["y"], n["w"]
    rx, ry = x + w - 20, y - 22
    return ('<rect x="%.1f" y="%.1f" width="12" height="10" rx="2" fill="#fff" stroke="%s" stroke-width="1.3"/>' % (rx, ry, DOSE)
            + _esc_txt(rx + 6, ry + 7.5, "D", 6.5, DOSE, "middle", True)
            + _esc_txt(rx - 3, ry + 8, ", ".join(chems)[:28], 6.5, DOSE, "end", True)
            + _poly([(rx + 6, ry + 10), (rx + 6, y + 5)], "dosing", 1.4))


def _stub(n, side, lines, kind, direction, off=0.0, sw=SW):
    """a line that leaves / enters the sheet: arrow-ended, with a named box at the far end"""
    bx, by, bw, bh = _stub_box(n, side, lines, off, sw)
    q = _box_port(bx, by, bw, bh, side)
    lim = (n["w"] if side in "tb" else n["h"]) / 2 - 8
    p_ = _port(n, side, max(-lim, min(lim, off)))
    if side in "tb":
        q = (p_[0], q[1])                                # keep the line straight; the box sits around it
        bx = p_[0] - bw / 2
    else:
        q = (q[0], p_[1])
        by = p_[1] - bh / 2
    col = LINE[kind]
    o = ['<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="4" fill="#fff" stroke="%s" stroke-width="1.2"/>' % (bx, by, bw, bh, col)]
    for i, s_ in enumerate(lines):
        o.append(_esc_txt(bx + bw / 2, by + 12 + 11 * i, s_, 7.5, col, "middle", True))
    a, b = (q, p_) if direction == "in" else (p_, q)
    o.append(_seg(a, b, kind))
    return "".join(o)


def _pump_flow(u):
    """largest rated pump flow of a unit (m3/h) from the costing tool's pump models, or None"""
    f = [pm["flow"] for pm in u["pumps"] if pm.get("flow") and pm["qty"] > 0]
    return max(f) if f else None


def _node(key, g):
    x, y, w, h, u = g["x"], g["y"], g["w"], g["h"], g["u"]
    col = SLUDGE if key in SLUDGE_UNITS else PROCESS
    lines = _wrap(g["label"], 18)[:2]
    o = ['<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="5" fill="#fff" stroke="%s" stroke-width="1.8"/>' % (x, y, w, h, col)]
    for i, s_ in enumerate(lines):
        o.append(_esc_txt(x + w / 2, y + 16 + 11 * i, s_, 9.5 if len(s_) <= 15 else 8.5, GRID, "middle", True))
    dy = 11 * (len(lines) - 1)
    if key in SLUDGE_UNITS:                              # sludge units: their own pump flow, not the plant flow
        pf = _pump_flow(u)
        o.append(_esc_txt(x + w / 2, y + 31 + dy, ("%g m³/h pump" % pf) if pf else "sludge line", 9, SLUDGE, "middle"))
    else:
        o.append(_esc_txt(x + w / 2, y + 31 + dy, "%.1f m³/h" % (u["flow_m3d"] / 24.0), 9, TXT, "middle"))
        o.append(_esc_txt(x + w / 2, y + 43 + dy, "%d m³/d" % u["flow_m3d"], 9, TXT, "middle"))
    for k, t in enumerate(hp._pump_lines(u)):
        o.append(_esc_txt(x + w / 2, y + 58 + dy + 11 * k, t, 8, "#333", "middle"))
    rec = [pm for pm in u["pumps"] if (pm["recirc"] or "BUBBLE" in pm["desc"]) and pm["qty"] > 0]
    if rec:      # recirculation: the costing tool's recirc pumps, a DAF's bubble generation pump (pressurised recycle)
        o.append(_recirc(g, ("%g m³/h" % rec[0]["flow"]) if rec[0].get("flow") else ""))
    nb = sum(b["qty"] for b in u["blowers"] if b["qty"] > 0)
    if nb:
        o.append(_air(g, nb))
    chems = [d["chem"] for d in u["dosing"] if d["qty"] > 0 and d.get("chem")]
    if chems:
        o.append(_dose(g, chems))
    return "".join(o)


def _legend(x, y):
    """compact line key: three columns of three"""
    items = [("feed", "Process"), ("sludge", "Sludge"), ("perm", "Treated water"), ("recirc", "Recirculation"),
             ("air", "Air"), ("dosing", "Chemical dosing"), ("rej", "Reject"), ("hp", "High pressure")]
    o = [_esc_txt(x, y, "LINE KEY", 6.3, "#7b879c", bold=True)]
    for i, (k, lab) in enumerate(items):
        xx, yy = x + (i // 3) * 78, y + 13 + 12.5 * (i % 3)
        dash = ' stroke-dasharray="4 2.4"' if k == "dosing" else ""
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2.6" stroke-linecap="round"%s/>'
                 % (xx, yy - 2.6, xx + 15, yy - 2.6, LINE[k], dash))
        o.append(_esc_txt(xx + 20, yy, lab, 7, TXT))
    return "".join(o)


def _frame(no, n, fld, pid, cust, c, sheet_title, fmt="A3", ext=0.0):
    """compact WTT sheet frame (the earlier design, user 2026-10-29): thin rounded border and one orange-ruled info
    strip along the bottom: WTT logo + company, line key, drawing fields, drawn / checked / approved
    (A3 coordinates; the A1 combined sheet scales it; ext = extra sheet height, the strip moves down by it)"""
    o = ['<path d="M15 752 H1176 V818 a9 9 0 0 1 -9 9 H24 a9 9 0 0 1 -9 -9 Z" fill="#f3f6fb"/>',
         '<rect x="15" y="749.5" width="1161" height="2.6" fill="#FF6600"/>']
    s_, _bb = hpic._place("wtt_logo", 40, 819, h=58)
    o.append(s_)
    o.append(_esc_txt(64, 777, "WTT INTERNATIONAL PVT. LTD.", 11, GRID, weight="700"))
    o.append(_esc_txt(64, 791, "Water treatment technology · Tirupur, Tamil Nadu, India", 7.2, "#5f6b85"))
    o.append(_esc_txt(64, 803, "enquiry@wttint.com · +91 421 2247770 · www.wttint.com", 7.2, "#5f6b85"))
    o.append('<line x1="300" y1="760" x2="300" y2="818" stroke="#d6dde9"/>')
    o.append(_legend(312, 771))
    o.append('<line x1="548" y1="760" x2="548" y2="818" stroke="#d6dde9"/>')
    date = datetime.date.today().strftime("%d %b %Y")
    cells = [("CLIENT", cust or "-"), ("PROJECT NO", pid or "-"), ("DRAWING NO", "%s-HYD-%s" % (pid or "WTT", c)),
             ("SHEET", "%02d / %02d" % (no, n)), ("DESCRIPTION", "Hydraulic Flow Drawing"), ("DATE", date),
             ("SCALE · FORMAT", "NTS · %s" % fmt), ("REVISION", "DRAFT")]
    for i, (lab, val) in enumerate(cells):
        x, y = 562 + (i % 4) * 124, 768 + (i // 4) * 29
        o.append(_esc_txt(x, y, lab, 6, "#7b879c", bold=True))
        o.append(_esc_txt(x, y + 12, val[:26], 8.6 if len(val) <= 20 else 7.6, GRID, bold=True))
    o.append('<line x1="1052" y1="760" x2="1052" y2="818" stroke="#d6dde9"/>')
    for i, lab in enumerate(("DRAWN", "CHECKED", "APPROVED")):
        y = 772 + i * 17
        o.append(_esc_txt(1062, y, lab, 6, "#7b879c", bold=True))
        o.append(_esc_txt(1166, y, "WTT" if i == 0 else "–", 8, GRID, "end", True))
    return ('<rect x="14" y="14" width="1163" height="%.1f" rx="10" fill="none" stroke="%s" stroke-width="1.2"/>' % (814 + ext, GRID)
            + ('<g transform="translate(0 %.1f)">%s</g>' % (ext, "".join(o)) if ext else "".join(o)))


def _fields(p):
    d = p.get("draft") or {}
    if isinstance(d, str):
        d = json.loads(d)
    return d.get("fields") or {}


def _swd(p):
    """water depth (SWD, m) of the RCC tanks: plan H1 / costing tool tank height, default 8 m (as the civil layout)"""
    d = p.get("draft") or {}
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            d = {}
    bf = (d.get("generatedOutput") or {}).get("blowerFormValues") or {}
    for v in (p.get("H1"), (d.get("fields") or {}).get("H1"), bf.get("tank_height")):
        try:
            if v not in (None, "") and 3.0 <= float(v) <= 12.0:
                return float(v)
        except (TypeError, ValueError):
            pass
    return 8.0


def _embed(svg, x, y, w, h):
    """another module's SVG placed (scaled to fit, centred across, top aligned) inside a region of the A3 sheet;
    a plain group transform, because the PDF converter ignores x / y of a nested <svg>"""
    m = re.match(r"\s*<svg\b([^>]*)>", svg)
    W = float(re.search(r'width="([\d.]+)"', m.group(1)).group(1))
    H = float(re.search(r'height="([\d.]+)"', m.group(1)).group(1))
    inner = svg[m.end(): svg.rfind("</svg>")]
    k = min(w / W, h / H)
    return '<g transform="translate(%.2f %.2f) scale(%.4f)">%s</g>' % (x + (w - W * k) / 2, y, k, inner)


def _layout(keys):
    """chain positions: one big box alone, else process order in snake rows of up to 6"""
    if len(keys) == 1:
        return {keys[0]: dict(x=470, y=250, w=230, h=150, row=0)}
    n_rows = (len(keys) + PER_ROW - 1) // PER_ROW
    y0 = 300 if n_rows == 1 else 170
    pos = {}
    for i, k in enumerate(keys):
        r, c = divmod(i, PER_ROW)
        col = c if r % 2 == 0 else PER_ROW - 1 - c
        pos[k] = dict(x=160 + col * COL_PITCH, y=y0 + r * ROW_PITCH, w=116, h=100, row=r)
    return pos


def _chain_edges(present, seq, prn, Q, out_label):
    """(source, destination, kind, terminal label) of the whole plant, only between units the proposal has"""
    E = [("IN", seq[0], "feed", "INLET|%d m³/d" % Q)] if seq else []
    E += [(a, b, "feed", None) for a, b in zip(seq, seq[1:])]
    if seq:
        E.append((seq[-1], "OUT", out_label[0], out_label[1]))
    has = present.__contains__
    settle = "lam" if has("lam") else ("mbr" if has("mbr") else None)
    if has("srs") and settle:
        E.append((settle, "srs", "sludge", None))
        if has("bio"):
            E.append(("srs", "bio", "recirc", None))
        if has("thk"):
            E.append(("srs", "thk", "sludge", None))
    elif has("thk"):
        src = settle or ("bio" if has("bio") else None)
        if src:
            E.append((src, "thk", "sludge", None))
    if has("daf") and (has("thk") or has("scp")):
        E.append(("daf", "thk" if has("thk") else "scp", "sludge", None))
    if has("thk") and has("scp"):
        E.append(("thk", "scp", "sludge", None))
    end = "scp" if has("scp") else ("thk" if has("thk") else None)
    if end:
        E.append((end, "CAKE", "sludge", "SLUDGE CAKE|TO TRUCK" if end == "scp" else "THICKENED SLUDGE|TO DISPOSAL"))
    if prn:                                              # separate printing stream, joins the main plant at the EQ tank
        E.append(("INP", prn[0], "feed", "PRINTING INLET|%d m³/d" % present[prn[0]]["flow_m3d"]))
        E += [(a, b, "feed", None) for a, b in zip(prn, prn[1:])]
        join = "eq" if has("eq") else ("lift" if has("lift") else (seq[0] if seq else None))
        if join:
            E.append((prn[-1], join, "feed", None))
    return E


def _sheet(head_svg, body, frame, size=(A3W, A3H), scale=1):
    """the page; header + frame are drawn in A3 coordinates and scaled for a larger (A1 combined) page"""
    W, H = size
    deco = head_svg + frame if scale == 1 else '<g transform="scale(%g)">%s%s</g>' % (scale, head_svg, frame)
    return ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="%d" height="%d" '
            'viewBox="0 0 %d %d" style="background:#fff;font-family:%s">'
            '<style>.flow{fill:none;stroke-dasharray:9 7;animation:flow 1.1s linear infinite}'
            '@keyframes flow{to{stroke-dashoffset:-16}}'
            '.bub{animation:rise 2.4s linear infinite;transform-box:fill-box}'
            '@keyframes rise{0%%{transform:translateY(0);opacity:.95}100%%{transform:translateY(-34px);opacity:0}}'
            '@media print{.fo{display:none}.flow,.bub{animation:none}.flow{stroke-dasharray:none!important}}</style>'
            '<defs>%s</defs><rect width="%d" height="%d" fill="#fff"/>%s%s</svg>'
            % (W, H, W, H, hpic.FONT, hpic.DEFS, W, H, body, deco))


def _head(title, sub, note):
    """sheet header: navy title with an orange rule, subtitle, note (A3 coordinates)"""
    return (_esc_txt(32, 44, title, 17, GRID, weight="700")
            + '<rect x="32" y="51" width="46" height="3" rx="1.5" fill="#FF6600"/>'
            + _esc_txt(32, 69, sub, 9.5, MUTED, weight="500")
            + _esc_txt(32, 83, note, 7.5, "#8a94a6"))


def _ro_name(a):
    """RO / RRO / NF from the area (300 RO, 700 reject RO, 800 NF, else by its title)"""
    t = (a.get("title") or "").upper()
    return {700: "RRO", 800: "NF"}.get(a.get("code"), "RRO" if "REJECT" in t else "NF" if "NF" in t.split() else "RO")


def _ro_model(p, a):
    """hydraulic model (hydraulic.model: stages, pumps, line DN / flow / velocity) of the proposal's saved RO /
    RRO / NF design for this area, or None"""
    try:
        import costing_tool as ct
        import hydraulic as hyd
        pid = p.get("proposal_id") or p.get("proposal_no")
        d, _items = ct.from_proposal(pid, slot=a.get("slot") or psys.RO_KIND.get(a["code"], "RO"), hours=20)
        if not d.get("array"):
            return None
        return hyd.model(d)
    except (Exception, SystemExit):
        return None


def sheets(p, title="", style="pictorial", mode="system"):
    """mode "system": one A3 SVG per system area (+ Sludge Handling, + Printing Stream), in P&ID area order;
    mode "combined": the whole plant on one A1 sheet (process rows, printing stream, sludge, RO skids).
    style "pictorial" (default): WTT-0774 look (hydraulic_pictorial); "boxes": the block diagram."""
    fld = _fields(p)
    Q = float(fld.get("flow") or 0)
    hpic.set_levels(_swd(p))                             # tank levels above / below ground follow the water depth
    units = hp.units(p)
    areas = psys.proposal_areas(p)
    by_code = {a["code"]: a for a in areas}
    present, code_of, labels, tert, prn = {}, {}, {}, [], []
    merged = []                                          # units folded into another (their pumps drawn there)
    for u in units:
        u = dict(u, pumps=list(u["pumps"]), blowers=list(u["blowers"]), dosing=list(u["dosing"]), _orig=u)
        n = u["name"].upper()
        if (by_code.get(u["code"]) or {}).get("kind") == "ro":
            continue                                     # RO areas: their own RO train sheet
        if "PRINTING" in n or "PVA" in n:                # separate printing stream
            sub = "scr" if "SCREEN" in n else "lift" if "LIFTING" in n else "amm" if "AMMONIA" in n else "pva" if "PVA" in n else "x"
            k = "p_" + sub if "p_" + sub not in present else "p_%d" % len(prn)
            present[k], code_of[k], labels[k] = u, PRINT_SHEET, hp._title(u["name"]).upper()
            prn.append(k)
            continue
        if any(w in n for w in ("CTS", "COLOR", "COLOUR", "TARS", "CONTAMINANT")):   # side streams (user 2026-11-16)
            k = "t%d" % len(tert)
            present[k], code_of[k], labels[k] = u, u["code"], hp._title(u["name"]).upper()
            tert.append(k)
            continue
        k = _key(u["name"], present)
        if k:
            present[k] = u
            code_of[k] = SLUDGE_SHEET if (k in SLUDGE_UNITS and u["code"] == 100) else u["code"]
            continue
        k_dup = _key(u["name"], {})
        if k_dup in present and u["code"] in CHAIN_AREAS:   # the same unit in its own area (DAF SYSTEM 1400: the DAF
            v = present[k_dup]                           # bubble generation / sludge pumps): pumps join the chain unit
            v["pumps"] += u["pumps"]
            v["blowers"] += [b for b in u["blowers"] if b not in v["blowers"]]
            v["dosing"] += [d for d in u["dosing"] if d not in v["dosing"]]
            merged.append(u)
            continue
        if u["code"] in CHAIN_AREAS:
            continue                                     # listed on its sheet as not on the chain
        k = "t%d" % len(tert)                            # tertiary system: its own chain unit
        present[k], code_of[k], labels[k] = u, u["code"], hp._title(u["name"]).upper()
        tert.append(k)
    # ---- user's HF mark-up 2026-11-16
    # neutralization: no tank, inline dosing on the equalization tank's outlet line
    inline = {}
    if "nt" in present:
        nt_u = present.pop("nt")
        code_of.pop("nt", None)
        merged.append(nt_u)
        chems = [d["chem"] for d in nt_u["dosing"] if d["qty"] > 0 and d.get("chem")]
        src = "eq" if "eq" in present else next((k for k in reversed(MAIN[:MAIN.index("nt")]) if k in present), None)
        if src:
            inline[src] = chems or ["Chemical"]
    # MBR: buffer tank before it (lamella overflow), drain tank after it with the MBR sludge (drain) pumps
    if "mbr" in present:
        mu = present["mbr"]
        drain = [pm for pm in mu["pumps"] if "DRAIN" in pm["desc"].upper()]
        mu["pumps"] = [pm for pm in mu["pumps"] if pm not in drain]
        present["mbrbuf"] = dict(name="MBR Buffer Tank", code=mu["code"], area=mu.get("area"), sludge=False,
                                 flow_m3d=mu["flow_m3d"], pumps=[], blowers=[], dosing=[], virtual=True, kind_hint="tank")
        code_of["mbrbuf"], labels["mbrbuf"] = code_of["mbr"], "MBR BUFFER TANK"
        crs_ = next((k for k in tert if "CONTAMINANT" in present[k]["name"].upper()), None)
        if drain or crs_:
            present["mbrdr"] = dict(name="MBR Drain Tank", code=mu["code"], area=mu.get("area"), sludge=True, kind_hint="tank",
                                    flow_m3d=mu["flow_m3d"], blowers=[], dosing=[], virtual=True,
                                    pumps=[dict(pm, desc="MBR SLUDGE PUMP") for pm in drain])
            code_of["mbrdr"], labels["mbrdr"] = code_of["mbr"], "MBR DRAIN TANK"
    # TARS: alkalinity removal feed tank + feed pump, the alkalinity removal tower on colour removal tank - I
    tars_k = next((k for k in tert if "TARS" in present[k]["name"].upper()), None)
    col_k = next((k for k in tert if "COLOR" in present[k]["name"].upper() or "COLOUR" in present[k]["name"].upper()), None)
    if tars_k:
        tu = present[tars_k]
        present["tarsft"] = dict(name="Alkalinity Removal System Feed Tank", code=tu["code"], area=tu.get("area"), sludge=False,
                                 flow_m3d=tu["flow_m3d"], blowers=[], dosing=[], virtual=True,
                                 pumps=[dict(desc="ALKALINITY REMOVAL SYSTEM FEED PUMP", qty=2, kind="smp", flow=round(tu["flow_m3d"] / 20.0, 1) or None,
                                             recirc=False)])
        code_of["tarsft"], labels["tarsft"] = code_of[tars_k], "ALKALINITY REMOVAL SYSTEM FEED TANK"
        labels[tars_k] = "ALKALINITY REMOVAL SYSTEM"
        if col_k:                                        # its blower / dosing serve colour removal tank - II
            present[col_k]["blowers"] += tu["blowers"]
            tu["blowers"] = []
    if col_k:
        labels[col_k] = "COLOUR REMOVAL TANK - I & II"
    host = "dt" if "dt" in present else "dnt" if "dnt" in present else None   # CT-II stands on the DT (else the
    single_ct = "ct" in present and "ct2" not in present and bool(host)         # denitrification tank) roof slab
    if single_ct:                                        # the plant's only cooling tower stands on the DT roof slab
        present["ct2"] = present.pop("ct")               # (user 2026-11-12), drawn like CT-II there
        code_of["ct2"] = code_of.pop("ct")
    if "lift" in present:                                # front end = one levelled section on the lifting sump's sheet:
        for k in ("scr", "ct", "daf", "eq"):             # trench on the sump, DAF on its slab, CT-I over the EQ
            if k in present:
                code_of[k] = code_of["lift"]
    for k in present:
        if k in MAIN or k in SLUDGE_UNITS:
            labels[k] = _label(k, present[k], present)
    if single_ct:
        labels["ct2"] = "COOLING TOWER"
    if "daf" in present and "thk" not in present and "scp" not in present:
        present["daf"]["sludge_txt"] = "DAF sludge & scum to sludge thickener"
    if "daf" in present:                                 # DAF tank(s): one per 4000 m3/d (as the civil layout)
        n_d = max(1, -(-int(Q) // 4000))
        labels["daf"] = "DAF TANK" if n_d == 1 else "DAF TANK - %s (%d NOS)" % (" & ".join(("I", "II", "III", "IV")[:n_d]), n_d)
    tert.sort(key=lambda k: (_trank(present[k]["name"]), int(k[1:])))
    # after the MBR only the main line (degasser, UF, filters ... -> RO); contaminants removal and the CTS / TARS /
    # colour removal stream are side streams fed as in the user's flowchart (2026-11-16)
    crs_k = next((k for k in tert if "CONTAMINANT" in present[k]["name"].upper()), None)

    def cts_rank(k):
        n = present[k]["name"].upper()
        return 1 if "MBR" in n else 3 if k == tars_k else 4 if k == col_k else 0
    cts_s = sorted([k for k in tert if k != crs_k and any(w in present[k]["name"].upper() for w in ("CTS", "COLOR", "COLOUR", "TARS"))],
                   key=lambda k: (cts_rank(k), k))
    if tars_k:
        cts_s.insert(cts_s.index(tars_k), "tarsft")
    main_t = [k for k in tert if k != crs_k and k not in cts_s]
    seq = [k for k in MAIN if k in present] + main_t
    if "mbrbuf" in present:
        seq.insert(seq.index("mbr"), "mbrbuf")
    if "ct2" in present and host:                        # CT-II stands on the distribution (else denitrification) tank's
        seq.remove("ct2")                                # roof slab (user 2026-11-12 / 11-16): fed by the unit before it,
        seq.insert(seq.index(host), "ct2")               # falls into it
        code_of["ct2"] = code_of[host]
    if "cft" in present and "lam" in present and labels.get("lam") == "LAMELLA SETTLER":
        labels["cft"] = "LAMELLA FEED TANK"
    if crs_k:
        labels[crs_k] = "CONTAMINANTS REMOVAL LAMELLA SETTLER TANK"
        present[crs_k]["kind_hint"] = "lamella"
    if tars_k:
        present[tars_k]["kind_hint"] = "tower"
    if col_k:
        present[col_k]["part"] = True
    side = (["mbrdr"] if "mbrdr" in present else []) + ([crs_k] if crs_k else []) + cts_s
    used = set(code_of.values())
    codes = []
    for a in areas:
        if a["code"] in used or a.get("kind") == "ro":
            codes.append(a["code"])
        if a["code"] == 100:
            codes += [c for c in (SLUDGE_SHEET, PRINT_SHEET) if c in used]
    codes += [c for c in (SLUDGE_SHEET, PRINT_SHEET) if c in used and c not in codes]
    names = {a["code"]: hp._title(a["title"]) for a in areas}
    names.update({SLUDGE_SHEET: "Sludge Handling", PRINT_SHEET: "Printing Stream"})
    no = {c: i + 1 for i, c in enumerate(codes)}
    pid = p.get("proposal_id") or p.get("proposal_no") or ""
    cust = p.get("customer") or ""
    head = title or "HYDRAULIC FLOW DRAWING"
    stamp = ""                                           # no DRAFT stamp (user, 2026-10-29); REVISION field says DRAFT
    ro_first = next((c for c in codes if (by_code.get(c) or {}).get("kind") == "ro"), None)
    out_label = (("feed", "TO %s|SHEET %02d" % (names[ro_first].upper(), no[ro_first])) if ro_first
                 else ("perm", "TREATED WATER|%d m³/d" % Q))
    names_e = {("cft", "lam"): "Lamella settler tank feed line", ("lam", "mbrbuf"): "Overflow water to MBR Buffer Tank",
               ("mbrbuf", "mbr"): "MBR feed line", ("daf", "eq"): "DAF permeate water overflow to Equalization Tank"}

    def side_edges():
        e = []
        if "mbrdr" in present:
            e.append(("mbr", "mbrdr", "sludge", "MBR drain"))
            if crs_k:
                e.append(("mbrdr", crs_k, "sludge", "Sludge water from MBR drain tank to CRS lamella settler tank"))
            elif "thk" in present:
                e.append(("mbrdr", "thk", "sludge", "Sludge water from MBR drain tank"))
        if crs_k:
            back = next((k for k in ("dt", "dnt", "bio", "eq") if k in present), None)
            if back:
                e.append((crs_k, back, "feed", "Overflow water to %s" % nice_(labels[back])))
            e.append((crs_k, "OUT_CSL", "sludge", "SLUDGE TO|CHEMICAL SLUDGE THICKENER"))
        if cts_s:
            first = cts_s[0]
            e.append(("IN_C", first, "feed", "WATER FROM FILTER PRESS|alkalinity removal feed" if first == "tarsft"
                      else "RO REJECT|common RO reject tank"))
            for a_, b_ in zip(cts_s, cts_s[1:]):
                e.append((a_, b_, "feed", "Water from filter press" if b_ == "tarsft" else
                          "Alkalinity removal system feed line" if b_ == tars_k else None))
            e.append((cts_s[-1], "OUT_BR", "feed", "WATER OVERFLOW TO|BRINE & EVAPORATOR FEED TANK"))
        return e

    def nice_(s):
        return " ".join(w.capitalize() if len(w) > 2 else w.lower() for w in s.split())
    E = [(s_, d_, k_, l_ if l_ else names_e.get((s_, d_))) for s_, d_, k_, l_ in _chain_edges(present, seq, prn, Q, out_label)]
    E += side_edges()
    order = list(seq)
    if "mbrdr" in present:
        order.insert(order.index("mbr") + 1, "mbrdr")
    order += [k for k in side if k not in order]
    sludge_keys = SLUDGE_UNITS + (["mbrdr"] if "mbrdr" in present else [])

    def flow_of(k, kind):                                # flow written on sludge / recirculation lines
        if kind in ("sludge", "recirc") and k in present:
            f = _pump_flow(present["mbrdr" if (k == "mbr" and kind == "sludge" and "mbrdr" in present) else k])
            return ("%g m³/h" % f) if f else None
        return None
    note = ("Every line is named; a line that leaves this sheet names the sheet it goes to. Preliminary: pump flows "
            "from the costing tool; the designer confirms routing and sizes.")
    if mode == "combined":                               # the whole plant on one A1 sheet
        ro_keys = []
        for u in units:
            if (by_code.get(u["code"]) or {}).get("kind") == "ro":
                k = "ro%d" % len(ro_keys)
                present[k], labels[k] = u, hp._title(u["name"]).upper()
                ro_keys.append(k)
        # every RO / RRO / NF area with a saved design: its full RO train in its own panel below the plant rows (the
        # plant's last unit pipes into the first one); an RO area without a design stays a skid at the end of the chain.
        # When the rows leave too little room the A1 sheet grows taller instead of dropping the RO trains.
        sludge_g = [k for k in SLUDGE_UNITS if k in present]
        ro_panels, ro_skids = [], []
        for a in [a for a in areas if a.get("kind") == "ro"]:
            m = _ro_model(p, a)
            if m:
                ro_panels.append((a, m))
            else:
                ro_skids += [k for k in ro_keys if present[k]["code"] == a["code"]]
        seq_c = seq + ro_skids
        groups = [g_ for g_ in (seq_c, prn, side, sludge_g) if g_]
        if ro_panels:
            E_c = _chain_edges(present, seq_c, prn, Q, ("feed", "TO RO SYSTEM|panel %d below" % (len(groups) + 1)))
        else:
            E_c = _chain_edges(present, seq_c, prn, Q, ("perm", "TREATED WATER|%d m³/d" % Q))
        E_c += [(a_, b_, "rej", None) for a_, b_ in zip(ro_skids, ro_skids[1:])]     # RO reject -> reject RO
        n_rows = hpic.count_rows(groups, present, 2 * A3W) if groups else 0
        full_h = (2 * A3W - 80) / 1131.0 * hpic.RO_H     # an RO panel at full sheet width
        rows_h = (300 + 70 + 340 * n_rows) if groups else 210
        ro_each = 0.0
        extra = 0.0
        if ro_panels:
            room = (2 * 746 - rows_h) / len(ro_panels) - 16
            ro_each = max(600.0, min(full_h, room))
            extra = max(0.0, rows_h + len(ro_panels) * (ro_each + 16) - 2 * 746)   # extra sheet height (A1 units)
        H, B = 2 * A3H + extra, 2 * 746 + extra
        bottom = B - len(ro_panels) * (ro_each + 16)
        ro_boxes = [(40, bottom + 4 + i * (ro_each + 16), 2 * A3W - 80, ro_each) for i in range(len(ro_panels))]
        keys = sum(groups, [])
        code_all = {k: "ALL" for k in keys}
        sheet_title = "%s - Complete Plant" % (cust or "PLANT")
        body = []
        for i, ((a, m), box) in enumerate(zip(ro_panels, ro_boxes)):   # first, so the plant's line into it is on top
            body.append(hpic.ro_draw(m, "%s system" % names[a["code"]], len(groups) + 1 + i, box=box, name=_ro_name(a)))
        missing = [u["name"] for u in units if not _placed(u, present, merged)]
        if missing:
            body.append(_esc_txt(64, 200, "Not on the chain yet: " + ", ".join(missing), 15, "#c05a00", "start", True))
        if keys:
            body.append(hpic.draw(keys, dict(present=present, labels=labels, E=E_c, code_of=code_all, no={"ALL": 1}, c="ALL", Q=Q,
                                             flow_of=flow_of, pump_flow=_pump_flow, pump_lines=hp._pump_lines, sludge_units=sludge_keys, inline=inline,
                                             ro_in=hpic.ro_anchor(ro_boxes[0]) if ro_panels else None),
                                  canvas=(2 * A3W, H), groups=groups, bottom=bottom))
        for i in range(1, len(ro_panels)):               # reject RO / NF fed by the reject of the train above it
            body.append(hpic.ro_reject_link(ro_boxes[i - 1], ro_boxes[i], 2 * A3W - 50,
                                            "%s reject to %s" % (_ro_name(ro_panels[i - 1][0]), _ro_name(ro_panels[i][0]))))
        fmt = "A1" if not extra else "A1 extended"
        return [dict(code="ALL", title="Complete Plant", generic=False, kind="combined",
                     svg=_sheet(_head(sheet_title, "%s · %s · inlet %d m³/day (%.1f m³/h) · all systems" % (pid, head, Q, Q / 24.0), note),
                                "".join(body), _frame(1, 1, fld, pid, cust, "ALL", sheet_title, fmt, ext=extra / 2), (2 * A3W, H), 2))]
    out = []
    for c in codes:
        sheet_title = "%s - %s" % (cust or "PLANT", names[c])
        head_svg = _head(sheet_title, "%s · %s · inlet %d m³/day (%.1f m³/h) · %s" % (pid, head, Q, Q / 24.0, names[c]), note)
        frame = _frame(no[c], len(codes), fld, pid, cust, c, sheet_title)
        if c not in used:                                # RO train in the pictorial look (else the generic flow sheet)
            a = by_code.get(c) or {}
            m = _ro_model(p, a) if a.get("kind") == "ro" else None
            if m:
                out.append(dict(code=c, title=names[c], generic=False, kind="ro",
                                svg=_sheet(head_svg, hpic.ro_draw(m, names[c], no[c], name=_ro_name(a)), frame)))
            else:
                out.append(dict(code=c, title=names[c], generic=True, kind="generic",
                                svg=_sheet(head_svg, stamp + _embed(hp.svg(p, title=" ", code=c), 30, 100, 1130, 640), frame)))
            continue
        order_c = SLUDGE_UNITS if c == SLUDGE_SHEET else prn if c == PRINT_SHEET else order + [k for k in SLUDGE_UNITS if k not in order]
        keys = [k for k in order_c if code_of.get(k) == c]
        if style == "pictorial":                         # WTT-0774 look: tank sections + WTT equipment pictures
            body = [stamp]
            missing = [u["name"] for u in units if u["code"] == c and not _placed(u, present, merged)]
            if missing:
                body.append(_esc_txt(30, 96, "Not on this sheet's chain yet: " + ", ".join(missing), 8.5, "#c05a00", "start", True))
            body.append(hpic.draw(keys, dict(present=present, labels=labels, E=E, code_of=code_of, no=no, c=c, Q=Q,
                                             flow_of=flow_of, pump_flow=_pump_flow, pump_lines=hp._pump_lines,
                                             sludge_units=sludge_keys, inline=inline, title=names[c])))
            out.append(dict(code=c, title=names[c], generic=False, kind="chain", svg=_sheet(head_svg, "".join(body), frame)))
            continue
        pos = _layout(keys)
        idx = {k: i for i, k in enumerate(keys)}
        for k in keys:
            pos[k].update(u=present[k], label=labels[k])
        body = [stamp]
        missing = [u["name"] for u in units if u["code"] == c and not _placed(u, present, merged)]
        if missing:                                      # never drop a unit silently
            body.append(_esc_txt(30, 96, "Not on this sheet's chain yet: " + ", ".join(missing), 8.5, "#c05a00", "start", True))
        for k in keys:
            body.append(_node(k, pos[k]))

        def fwd(k):
            return "r" if pos[k]["row"] % 2 == 0 else "l"

        def back(k):
            return "l" if pos[k]["row"] % 2 == 0 else "r"

        def extra(k):
            return "t" if pos[k]["row"] % 2 == 0 else "b"
        stubs = []                                       # (node, side, lines, kind, direction)
        for s, d, kind, label in E:
            s_on, d_on = s in pos, d in pos
            if s.startswith("IN"):
                if d_on:
                    stubs.append((d, back(d) if idx[d] == 0 else extra(d), label.split("|"), kind, "in"))
                continue
            if d == "CAKE" or d.startswith("OUT"):
                if s_on:
                    stubs.append((s, fwd(s) if idx[s] == len(keys) - 1 else "b" if kind == "sludge" else extra(s), label.split("|"), kind, "out"))
                continue
            ft = flow_of(s, kind)
            if s_on and d_on and idx[d] == idx[s] + 1:  # neighbours in the chain: straight line between facing sides
                if pos[s]["row"] == pos[d]["row"]:
                    body.append(_seg(_port(pos[s], fwd(s)), _port(pos[d], back(d)), kind, ft))
                else:
                    body.append(_seg(_port(pos[s], "b"), _port(pos[d], "t"), kind, ft))
                continue
            if s_on:
                main_out = kind == "feed" and idx[s] == len(keys) - 1
                side = fwd(s) if main_out else "b" if kind == "sludge" else extra(s)
                where = "SHEET %02d" % no[code_of[d]] if code_of[d] != c else "THIS SHEET"
                stubs.append((s, side, _wrap("TO %s · %s" % (labels[d], where), 22) + ([ft] if ft else []), kind, "out"))
            if d_on:
                main_in = kind == "feed" and idx[d] == 0
                where = "SHEET %02d" % no[code_of[s]] if code_of[s] != c else "THIS SHEET"
                stubs.append((d, back(d) if main_in else extra(d), _wrap("FROM %s · %s" % (labels[s], where), 22) + ([ft] if ft else []), kind, "in"))
        groups = {}
        for st in stubs:
            groups.setdefault((st[0], st[1]), []).append(st)
        for (k, side), grp in groups.items():           # several stubs on one side: narrower boxes spread along it
            narrow = len(grp) > 1 and side in "tb"
            sw = (pos[k]["w"] + COL_PITCH - pos[k]["w"]) / 2 - 4 if narrow else SW
            for i, (_, _, lines, kind, direction) in enumerate(grp):
                if narrow:
                    lines = _wrap(" ".join(lines), 13)
                off = (i - (len(grp) - 1) / 2.0) * ((sw + 4) if side in "tb" else 40)
                body.append(_stub(pos[k], side, lines, kind, direction, off, sw))
        out.append(dict(code=c, title=names[c], generic=False, kind="chain", svg=_sheet(head_svg, "".join(body), frame)))
    return out


def _browser_pdf(svgs, path, size_mm):
    """print the sheets to one vector PDF with headless Edge / Chrome: full SVG (gradients, patterns, symbols,
    fonts), crisp at any zoom. False when no browser is installed or printing fails."""
    import shutil
    import subprocess
    import tempfile
    import pymupdf
    exe = next((b for b in BROWSERS if os.path.exists(b)), None)
    if not exe:
        return False
    tmp = tempfile.mkdtemp(prefix="hydpdf_")
    try:
        w, h = size_mm
        html = ('<!doctype html><html><head><meta charset="utf-8"><style>@page{size:%gmm %gmm;margin:0}html,body{margin:0;padding:0}'
                '.pg{width:%gmm;height:%gmm;overflow:hidden;break-after:page}.pg:last-child{break-after:auto}'
                '.pg svg{display:block;width:100%%;height:100%%}</style></head><body>%s</body></html>'
                % (w, h, w, h - 0.3, "".join('<div class="pg">%s</div>' % s for s in svgs)))
        src, out = os.path.join(tmp, "sheets.html"), os.path.join(tmp, "sheets.pdf")
        with open(src, "w", encoding="utf-8") as f:
            f.write(html)
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
                        "--user-data-dir=" + os.path.join(tmp, "profile"), "--print-to-pdf=" + out,
                        "file:///" + src.replace("\\", "/")], capture_output=True, timeout=240)
        if not os.path.exists(out):
            return False
        doc = pymupdf.open(out)
        if len(doc) < len(svgs):
            doc.close()
            return False
        if len(doc) > len(svgs):
            doc.select(list(range(len(svgs))))
        doc.save(path)
        doc.close()
        return True
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def set_pdf(p, out_dir, name, title="", mode="system"):
    """merged PDF, one page per sheet (A3; the combined drawing is one A1 page), printed by headless Edge so the
    drawing keeps every gradient and symbol; MuPDF (flat colours) when no browser is available. PDF is static: the
    flow animation is in the app view only."""
    import pymupdf
    os.makedirs(out_dir, exist_ok=True)
    shs = sheets(p, title, mode=mode)
    titles = [s["title"] for s in shs]
    path = os.path.join(out_dir, name + ".pdf")
    size = (420, 297)
    if mode == "combined":                               # A1 width; height follows the sheet (taller when extended)
        m = re.match(r'\s*<svg\b[^>]*width="([\d.]+)"[^>]*height="([\d.]+)"', shs[0]["svg"])
        size = (841, round(841 * float(m.group(2)) / float(m.group(1)), 1)) if m else (841, 594)
    if _browser_pdf([s["svg"] for s in shs], path, size):
        return path, titles
    merged = pymupdf.open()
    for s in shs:
        m = re.match(r'\s*<svg\b[^>]*width="([\d.]+)"[^>]*height="([\d.]+)"', s["svg"])
        W, H = (float(m.group(1)), float(m.group(2))) if m else (A3W, A3H)
        src = pymupdf.open(stream=hpic.flatten(s["svg"]).encode("utf-8"), filetype="svg")
        page = pymupdf.open(stream=src.convert_to_pdf(), filetype="pdf")
        src.close()
        sheet = merged.new_page(width=W, height=H)
        sheet.show_pdf_page(pymupdf.Rect(0, 0, W, H), page, 0)
        page.close()
    merged.save(path)
    merged.close()
    return path, titles


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="system-wise HYDRAULIC FLOW DRAWING sheets (A3 PDF) from a saved proposal")
    ap.add_argument("proposal")
    ap.add_argument("--pdf", action="store_true")
    a = ap.parse_args()
    import costing_tool as ct
    ct.ensure_login()
    pr = ct._get("/api/proposal/%s" % a.proposal, 120)
    pr = pr.json() if hasattr(pr, "json") else pr
    folder = os.path.join(PROJECT, "AI-DESIGNS", "UI", "HYDRAULIC", a.proposal)
    path, titles = set_pdf(pr, folder, "%s-HYDRAULIC-FLOW-DRAWING-DRAFT" % a.proposal, title="HYDRAULIC FLOW DRAWING")
    print(json.dumps(dict(pdf=path, sheets=titles), indent=1))
