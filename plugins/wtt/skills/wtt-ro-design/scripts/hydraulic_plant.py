"""Plant hydraulic flow drawing (animated SVG) for a saved ETP / STP / RO proposal.

Modelled on WTT's tentative hydraulic flow drawings (e.g. WTT-0774 GM Greentech, "TENTATIVE HYDRAULIC FLOW
DRAWING"): every unit of the plant in process order, the pumps on each unit with their rated flow, the plant
flow on the main line, sludge / recirculation / return lines, and the outlets. Flow lines are animated: a dash
pattern runs along each line in the direction of flow (CSS keyframes inside the SVG, so it moves when the file
is opened in a browser or in the Design Studio).

Sources (nothing is recalculated):
  - pid_systems.proposal_areas(p): the proposal's plant areas and systems in process order, with pumps,
    blowers and dosing parsed from the costing tool's BOM;
  - fields.flow of the proposal (m3/day) = the main line flow; pump rated flows come from their model text
    ("37.5 m3/hr @ 1.05 bar").

    python -I hydraulic_plant.py PROP-26-10-0078 [--out <file>.svg]
    svg = hydraulic_plant.svg(p, title)       # p = saved proposal dict (costing tool)
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.join(os.path.expanduser("~"), "Desktop", "ST8 3d")
sys.path.insert(0, HERE)

COL = {"feed": "#1f5fd6", "sludge": "#8b5a2b", "recirc": "#1aa3c2", "air": "#19b5d8", "dosing": "#8a8f99",   # WTT-0774:
       "perm": "#1fae3a", "rej": "#e01b1b", "box": "#0a1f4d", "text": "#1b2433"}                            # process blue, treated green
SLUDGE = re.compile(r"SLUDGE|THICKENER|PRESS|SRS|DECANTER|SUMP RETURN")
RECIRC = re.compile(r"RECI|RETURN|BACKWASH")
W, H = 150, 134            # unit box
GAP = 70                   # horizontal gap between units
ROW_GAP = 60               # vertical gap between rows
PER_ROW = 6
MARGIN_X, MARGIN_Y = 96, 110

CSS = """
.flow { fill: none; stroke-width: 3; stroke-dasharray: 9 7; animation: flow 1.1s linear infinite; }
.flow.slow { animation-duration: 2.2s; }
.flow.rev { animation-direction: reverse; }
.static { fill: none; stroke-width: 2; }
@keyframes flow { to { stroke-dashoffset: -16; } }
@media (prefers-reduced-motion: reduce) { .flow { animation: none; } }
"""


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _flow_m3h(text):
    m = re.search(r"(\d+(?:\.\d+)?)\s*m3\s*/\s*h", str(text or ""), re.I)
    return float(m.group(1)) if m else None


def _wrap(name, n=2, per=17):
    words, lines, cur = name.split(), [], ""
    for w_ in words:
        if cur and len(cur) + 1 + len(w_) > per and len(lines) < n - 1:
            lines.append(cur)
            cur = w_
        else:
            cur = (cur + " " + w_).strip()
    lines.append(cur)
    return lines[:n]


def _title(s):
    """costing system name -> drawing name: 'DAF (DISSOLVED AIR FLOTATION)' -> 'DAF', 'MBR - CERAWTT' -> 'MBR - CERAWTT'"""
    t = re.sub(r"\s*\(.*?\)", "", re.sub(r"\s+system\b", "", s, flags=re.I)).strip().title()
    for a, b in (("Daf", "DAF"), ("Mbr", "MBR"), ("Cerawtt", "CERAWTT"), ("Lps", "LPS"), ("Do ", "DO ")):
        t = t.replace(a, b)
    return re.sub(r"\b(Ro|Rro|Uf|Nf|Cts|Srs|Crs)\b", lambda m_: m_.group(1).upper(), t)   # acronyms stay capital


def units(p):
    """Plant units in process order: dict(name, sludge, recirc, flow_m3d, pumps, blowers, dosing, area)."""
    import pid_systems as psys
    out = []
    for a in psys.proposal_areas(p):
        for s in a["systems"]:
            name = _title(s["name"])
            u = dict(name=name, code=a["code"], area=a["title"].title(), sludge=bool(SLUDGE.search(s["name"].upper())),
                     flow_m3d=float(s.get("flow") or 0), pumps=[], blowers=[], dosing=[])
            for k, pm in (s.get("pumps") or {}).items():
                u["pumps"].append(dict(desc=k, qty=int(round(pm.get("qty") or 0)), kind=pm.get("kind"),
                                       flow=_flow_m3h(pm.get("model")), model=pm.get("model") or "",
                                       recirc=bool(RECIRC.search(k))))
            for k, b in (s.get("blowers") or {}).items():
                u["blowers"].append(dict(desc=k, qty=int(b.get("qty") or 0), model=b.get("model") or ""))
            for k, d in (s.get("dosing") or {}).items():
                u["dosing"].append(dict(chem=d.get("chem") or "", qty=int(d.get("qty") or 0), lph=d.get("lph")))
            out.append(u)
    return out


def _pump_lines(u):
    """short pump text for a unit box: 'SBP 5 · 37.5 m³/h' per pump set (duty + standby split)"""
    txt = []
    for pm in u["pumps"]:
        if pm["qty"] <= 0:
            continue
        tag = "SBP" if pm["kind"] == "sub" else "SMP"
        if pm["recirc"]:
            tag = "RECIRC"
        q = f" {pm['flow']:g} m³/h" if pm["flow"] else ""
        txt.append(f"{tag} ×{pm['qty']}{q}")
    for b in u["blowers"]:
        txt.append(f"AB ×{b['qty']}")
    for d in u["dosing"]:
        txt.append(f"DP {d['chem']} ×{d['qty']}")
    return txt[:3]


def _pos(i):
    row, c = divmod(i, PER_ROW)
    col = c if row % 2 == 0 else PER_ROW - 1 - c           # snake: rows alternate direction
    x = MARGIN_X + col * (W + GAP)
    y = MARGIN_Y + row * (H + ROW_GAP)
    return x, y, row, col


def _path(d, color, slow=False, rev=False, width=3, cls="flow"):
    k = " slow" if slow else ""
    r = " rev" if rev else ""
    return f'<path class="{cls}{k}{r}" d="{d}" stroke="{color}" stroke-width="{width}" marker-end="url(#arr-{_mk(color)})"/>'


def _mk(color):
    return color.strip("#")


def svg(p, title="", code=None):
    fields = (p.get("draft") or {}).get("fields") or {}
    if isinstance(p.get("draft"), str):
        import json
        fields = json.loads(p["draft"]).get("fields") or {}
    Q = float(fields.get("flow") or 0)
    qh = Q / 24.0
    order = [str(x).upper() for x in (fields.get("selectedSystems") or (p.get("draft") or {}).get("selectedSystems") or [])]

    def rank(u):                                   # the costing tool's own selected-systems order = process order
        key = u["name"].upper()
        return next((i for i, s in enumerate(order) if s.split() and s.split()[0] in key), 99)
    import pid_systems as psys
    areas = [(a["code"], a["title"]) for a in psys.proposal_areas(p)]
    cur = next((i for i, (c, _) in enumerate(areas) if c == code), None) if code is not None else None
    prev_t = _title(areas[cur - 1][1]) if cur else None
    next_t = _title(areas[cur + 1][1]) if cur is not None and cur + 1 < len(areas) else None
    us = sorted(units(p), key=rank)
    if code is not None:                           # one system area per sheet
        us = [u for u in us if u["code"] == code]
    n = len(us)
    rows = max(1, math.ceil(n / PER_ROW))
    cols = min(PER_ROW, n) if n else 1
    width = max(1000, MARGIN_X * 2 + cols * W + (cols - 1) * GAP + 260)     # room for the title / notes lines
    height = MARGIN_Y + rows * H + (rows - 1) * ROW_GAP + 170
    cust = p.get("customer") or ""
    pid = p.get("proposal_id") or p.get("proposal_no") or ""
    body = []
    body.append(f'<text x="{MARGIN_X}" y="38" font-size="20" font-weight="bold" font-family="Arial" fill="{COL["box"]}">{_esc(title or "TENTATIVE HYDRAULIC FLOW DRAWING")}</text>')
    body.append(f'<text x="{MARGIN_X}" y="60" font-size="12" font-family="Arial" fill="#555">{_esc(cust)} · {_esc(pid)} · inlet {Q:.0f} m³/day = {qh:.1f} m³/h</text>')
    body.append(f'<text x="{MARGIN_X}" y="78" font-size="11" font-family="Arial" fill="#777">Process flow runs left to right, row by row (snake). Animated lines show the direction of flow. Preliminary: pump flows from the costing tool; the designer confirms the hydraulics.</text>')
    # inlet
    x0, y0, _, _ = _pos(0)
    body.append(f'<text x="{x0}" y="{y0 - 8}" font-size="11" font-weight="bold" font-family="Arial" fill="{COL["feed"]}">{("FROM " + prev_t.upper() if prev_t else "INLET") + f" · {Q:.0f} m³/d"}</text>')
    body.append(_path(f"M{x0 - 36} {y0 + H / 2} L{x0 - 2} {y0 + H / 2}", COL["feed"], width=3))
    # units + connections
    centers = []
    for i, u in enumerate(us):
        x, y, row, col = _pos(i)
        centers.append((x, y))
        col_line = COL["sludge"] if u["sludge"] else COL["feed"]
        body.append(f'<rect x="{x}" y="{y}" width="{W}" height="{H}" rx="6" fill="#fff" stroke="{col_line}" stroke-width="2"/>')
        body.append(f'<text x="{x + 8}" y="{y + 12}" font-size="10" font-family="Arial" fill="#777">{i + 1:02d}</text>')
        for k, ln in enumerate(_wrap(u["name"])):
            body.append(f'<text x="{x + W / 2}" y="{y + 30 + k * 15}" font-size="13" font-weight="bold" font-family="Arial" fill="{COL["box"]}" text-anchor="middle">{_esc(ln)}</text>')
        body.append(f'<text x="{x + W / 2}" y="{y + 30 + 2 * 15 + 2}" font-size="11" font-family="Arial" fill="#333" text-anchor="middle">{qh:.1f} m³/h</text>')
        for k, t in enumerate(_pump_lines(u)):
            body.append(f'<text x="{x + W / 2}" y="{y + 100 + k * 12}" font-size="10" font-family="Arial" fill="#333" text-anchor="middle">{_esc(t)}</text>')
    # main-line connections
    for i in range(n - 1):
        (xa, ya), (xb, yb) = centers[i], centers[i + 1]
        ra, ca = divmod(i, PER_ROW)
        rb = divmod(i + 1, PER_ROW)[0]
        cy = ya + H / 2
        if ra == rb:
            if xb > xa:
                d = f"M{xa + W} {cy} L{xb - 2} {cy}"
            else:
                d = f"M{xa} {cy} L{xb + W + 2} {cy}"
            body.append(_path(d, COL["feed"]))
        else:                                                    # row turn: straight down at the shared column
            xm = xa + W / 2
            body.append(_path(f"M{xm} {ya + H} L{xm} {yb - 2}", COL["feed"]))
    # sludge outlets and recirculation loops
    for i, u in enumerate(us):
        x, y = centers[i]
        if u["sludge"] and i + 1 < n:
            body.append(_path(f"M{x + W / 2} {y + H} L{x + W / 2} {y + H + 26}", COL["sludge"], width=2.5))
            body.append(f'<text x="{x + W / 2 + 6}" y="{y + H + 20}" font-size="10" font-family="Arial" fill="{COL["sludge"]}">sludge</text>')
        rec = [pm for pm in u["pumps"] if pm["recirc"] and pm["qty"] > 0]
        if rec and i > 0:
            xb, yb = centers[i - 1]
            r_ = rec[0]
            if abs(yb - y) < 1:                                  # same row: loop above the boxes
                ya2 = y - 16
                d = f"M{x + W / 2} {y} L{x + W / 2} {ya2} L{xb + W / 2} {ya2} L{xb + W / 2} {yb - 2}"
            else:
                d = f"M{x + W / 2} {y} L{x + W / 2} {yb + H + 6}"
            body.append(_path(d, COL["recirc"], slow=True, rev=True, width=2.5))
            q = f" {r_['flow']:g} m³/h" if r_["flow"] else ""
            body.append(f'<text x="{x + W / 2 + 6}" y="{y - 20}" font-size="10" font-family="Arial" fill="{COL["recirc"]}">recirc{q}</text>')
    # outlet below the last unit (the snake's last box can sit at either side, so the line goes straight down)
    if us:
        mi = [i for i, u in enumerate(us) if not u["sludge"]]
        ref = mi[-1] if mi else n - 1            # the main line leaves the last non-sludge unit, never a sludge unit
        x, y = centers[ref]
        xo, yo = x + W + 50, y + H / 2 - 26
        xm = xo + 75
        body.append(_path(f"M{x + W} {y + H / 2} L{xo - 2} {y + H / 2}", COL["perm"], width=3))
        body.append(f'<rect x="{xo}" y="{yo}" width="150" height="52" rx="6" fill="#fff" stroke="{COL["perm"]}" stroke-width="2"/>')
        body.append(f'<text x="{xm}" y="{yo + 22}" font-size="12" font-weight="bold" font-family="Arial" fill="{COL["perm"]}" text-anchor="middle">{"TO " + next_t.upper() if next_t else "TREATED WATER"}</text>')
        body.append(f'<text x="{xm}" y="{yo + 38}" font-size="11" font-family="Arial" fill="#333" text-anchor="middle">{Q:.0f} m³/day</text>')
    body.append(f'<text x="{MARGIN_X}" y="{height - 16}" font-size="10" font-family="Arial" fill="#999">Reference: WTT-0774 GM Greentech TENTATIVE HYDRAULIC FLOW DRAWING - layout style only, numbers from this proposal.</text>')
    markers = "".join(
        f'<marker id="arr-{_mk(c)}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker>'
        for c in (COL["feed"], COL["sludge"], COL["recirc"], COL["perm"]))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            f'style="background:#fff"><defs>{markers}<style>{CSS}</style></defs>' + "".join(body) + "</svg>")


def sheets(p, title=""):
    """one SVG per plant system area (WTT P&ID-set style: one sheet per area code), in process order"""
    import pid_systems as psys
    head = title or "TENTATIVE HYDRAULIC FLOW DRAWING"
    return [dict(code=a["code"], title=_title(a["title"]),
                 svg=svg(p, title=f"{head} - {_title(a['title'])}", code=a["code"]))
            for a in psys.proposal_areas(p)]


def set_pdf(p, out_dir, name, title=""):
    """merged PDF of the system sheets. PDF cannot animate: the flow lines are drawn as static lines."""
    import pymupdf
    os.makedirs(out_dir, exist_ok=True)
    merged = pymupdf.open()
    titles = []
    W_, H_ = pymupdf.paper_size("a3-l")                  # every sheet on the same A3 landscape page, drawing fitted
    m = 18
    for s in sheets(p, title):
        src = pymupdf.open(stream=s["svg"].encode("utf-8"), filetype="svg")
        page = pymupdf.open(stream=src.convert_to_pdf(), filetype="pdf")
        src.close()
        sheet = merged.new_page(width=W_, height=H_)
        sheet.show_pdf_page(pymupdf.Rect(m, m, W_ - m, H_ - m), page, 0)
        page.close()
        titles.append(s["title"])
    path = os.path.join(out_dir, name + ".pdf")
    merged.save(path)
    merged.close()
    return path, titles


if __name__ == "__main__":
    import argparse
    import json
    ap = argparse.ArgumentParser(description="animated plant hydraulic flow drawing from a saved proposal")
    ap.add_argument("proposal")
    ap.add_argument("--out", default=None)
    ap.add_argument("--pdf", action="store_true", help="one hydraulic sheet per system area, merged into one PDF")
    a = ap.parse_args()
    import costing_tool as ct
    ct.ensure_login()
    pr = ct._get(f"/api/proposal/{a.proposal}", 120)
    pr = pr.json() if hasattr(pr, "json") else pr
    if a.pdf:
        folder = os.path.join(PROJECT, "AI-DESIGNS", "UI", "HYDRAULIC", a.proposal)
        path, titles = set_pdf(pr, folder, f"{a.proposal}-HYDRAULIC-SET", title=pr.get("customer") or a.proposal)
        print(json.dumps(dict(pdf=path, sheets=titles), indent=1))
        raise SystemExit(0)
    out = a.out or os.path.join(PROJECT, "AI-DESIGNS", "UI", "HYDRAULIC", a.proposal, f"{a.proposal}-HYDRAULIC-PLANT.svg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(svg(pr, title=f"{pr.get('customer') or a.proposal} - TENTATIVE HYDRAULIC FLOW DRAWING"))
    print(json.dumps(dict(svg=out, units=[(u["name"], u["flow_m3d"]) for u in units(pr)]), indent=1))
