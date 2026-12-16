"""Tentative civil layout (plot plan) from a saved costing-tool proposal.

The Proposal Costing Module stores, per selected system, the tool's own sizing: tank areas and heights
(`generatedOutput.blowerFormValues`: area_eqt, area_nt, area_cft, area_dt, area_srs, area1/volume,
bio_tank, no_of_bio_tanks, tank_height), unit models in the item rows ("CLARIFIER-30M", "PROBIG DAF 3X5",
"Rotary Brush Screener-1200mm", "COOLING TOWER-1500", belt press width), MBR tank counts
(`cerawttCalculationResult.mbr_tank_qty`), RO/RRO vessel counts (`ctsFlowSources.*.pdfData.pv_values`).

    plan = plan_from_proposal(proposal_json)        # units with footprints + a flow-order block layout
    out  = draw_plan(plan, out_dir)                   # WTT A3 draft: sheet 1 plan, sheet 2 schedule; PDF, PNG, XLSX

Every unit carries `kind` (tank | round | unit | shed | building), `L`, `W` (or `D`), `H` (depth/height),
`qty`, `civil` (construction note) and `row` (process group) so the UI can let the engineer correct sizes
before the drawing is made.  All sizes in metres.
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # python -I drops the script folder

ROWS =["PRE-TREATMENT", "BIOLOGICAL", "TERTIARY / RO", "SLUDGE & UTILITIES"]


def _f(v, default=0.0):
    try:
        if v in (None, "", "None"):
            return default
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return default


def _num_in(text, pattern, default=None):
    m = re.search(pattern, str(text or ""), re.I)
    return float(m.group(1)) if m else default


def _rect_from_area(area, ratio=2.0, min_side=2.0):
    """Rectangle L x W with L:W = ratio for a given area."""
    if area <= 0:
        return 0.0, 0.0
    w = max(min_side, math.sqrt(area / ratio))
    return round(area / w, 1), round(w, 1)


def _dia_from_area(area, min_d=2.0):
    return round(max(min_d, math.sqrt(4 * area / math.pi)), 1)


def _rows_of(res, system):
    for s in res:
        if str(s.get("system", "")).upper() == system.upper():
            d = s.get("data")
            return s, (d if isinstance(d, list) else [])
    return None, []


def _find(rows, desc_pat, key):
    for r in rows:
        if not isinstance(r, dict):
            continue
        if re.search(desc_pat, str(r.get("description") or r.get("parent") or ""), re.I) and r.get(key) not in (None, "", 0, "0"):
            return r.get(key), r
    return None, None


def plan_from_proposal(p, options=None):
    """Units with footprints from a GET /api/proposal/<id> payload."""
    opt = options or {}
    d = p.get("draft") or {}
    if isinstance(d, str):
        d = json.loads(d)
    fields = d.get("fields") or {}
    go = d.get("generatedOutput") or {}
    bf = go.get("blowerFormValues") or {}
    res = go.get("systemResults") or []
    selected = [str(s) for s in (d.get("selectedSystems") or [])]
    sel_up = {s.upper() for s in selected}
    flow = _f(fields.get("flow"), 0.0)                      # m3/day
    h_default = _f(bf.get("tank_height"), 6.0) or 6.0
    units = []
    n = [0]

    def add(name, kind, L=0.0, W=0.0, D=0.0, H=0.0, qty=1, civil="", row=0, system="", note="", hrs=None, src=""):
        n[0] += 1
        units.append(dict(no=n[0], name=name, kind=kind, L=round(L, 1), W=round(W, 1), D=round(D, 1), H=round(H, 1),
                          qty=int(qty), civil=civil, row=row, system=system, note=note,
                          hrs=round(float(hrs), 2) if hrs else None, hrs_src=src or ""))

    def has(*names):
        return any(any(x in s for x in names) for s in sel_up)

    RCC = "RCC tank, M30, waterproofing, 0.5 m freeboard"
    PCC = "PCC foundation pad 150 thk, M20"

    def hrs(key, default):
        """retention hours from the costing tool's aeration sheet (prp.wttint.com "RET IN HR"): (hours, from_tool)"""
        v = _f(bf.get(key))
        return (v, True) if v > 0 else (default, False)

    def hnote(h, tool, extra=""):
        return f"{h:g} h{extra}" + (" (costing tool)" if tool else "")
    # ------------------------------------------------------------------ row 0: pre-treatment
    for scr in ("ROTARY BRUSH SCREENER", "BAR SCREENER"):
        s, rows = _rows_of(res, scr)
        if s:
            model, r = _find(rows, r"SCREENER", "model")
            wid = (_num_in(model, r"(\d{3,4})\s*mm", 1200) or 1200) / 1000.0
            q = int(s.get("system_qty") or (r or {}).get("qty") or 1)
            add(scr, "unit", L=2.5, W=wid + 1.0, H=1.5, qty=q, civil="RCC inlet channel with screen platform", row=0, system=scr.title(), note=str(model or ""))
    if has("EQUALIZATION"):
        h_eqt, tool = hrs("ret_in_hr_eqt", 24.0)
        area = _f(bf.get("area_eqt")) or flow / 24 * h_eqt / h_default
        L, W = _rect_from_area(area, 2.0)
        add("EQUALIZATION TANK", "tank", L=L, W=W, H=_f(bf.get("tank_height"), h_default) or h_default, civil=RCC + "; diffuser grid at floor", row=0, system="Equalization System",
            note=f"{round(area)} m2, " + hnote(h_eqt, tool), hrs=h_eqt, src="costing tool" if tool else "")
    if has("NEUTRALIZATION"):
        _, rows = _rows_of(res, "NEUTRALIZATION SYSTEM")
        hgt, _r = _find(rows, r"PUMP", "design_tank_height_m")
        h_nt, tool = hrs("ret_in_hr_nt", 1.0)
        area = _f(bf.get("area_nt")) or flow / 24 * h_nt / h_default
        L, W = _rect_from_area(area, 1.5)
        add("NEUTRALIZATION TANK", "tank", L=L, W=W, H=_f(hgt, h_default) or h_default, civil=RCC + "; acid-proof lining", row=0, system="Neutralization System", note=f"{round(area)} m2, " + hnote(h_nt, tool), hrs=h_nt, src="costing tool" if tool else "")
    s, rows = _rows_of(res, "COOLING TOWER")
    if s:
        q = int(s.get("system_qty") or 1)
        model, _r = _find(rows, r"COOLING TOWER", "model")
        cap = _num_in(model, r"-(\d{3,5})", 1500) or 1500
        side = 3.0 if cap <= 500 else (4.0 if cap <= 1000 else 5.0)
        add("COOLING TOWER CELL", "unit", L=side, W=side, H=4.5, qty=q, civil="RCC basin 1.2 m deep + sump; PCC pad", row=0, system="Cooling Tower", note=str(model or ""))
    s, rows = _rows_of(res, "DAF (DISSOLVED AIR FLOTATION)")
    if s:
        model, r = _find(rows, r"DAF MECHANISM", "model")
        q = int((r or {}).get("qty") or s.get("system_qty") or 1)
        w = _num_in(model, r"(\d+(?:\.\d+)?)\s*X", 3.0) or 3.0
        L_ = _num_in(model, r"X\s*(\d+(?:\.\d+)?)", 5.0) or 5.0
        add("DAF UNIT", "tank", L=L_ + 1.0, W=w + 1.0, H=3.0, qty=q, civil="RCC flotation tank + saturation vessel pad; sludge sump", row=0, system="DAF", note=str(model or ""))
    if has("DISTRIBUTION"):
        h_dt, tool = hrs("ret_in_hr_dt", 2.0)
        area = _f(bf.get("area_dt")) or flow / 24 * h_dt / h_default
        L, W = _rect_from_area(area, 1.5)
        add("DISTRIBUTION TANK", "tank", L=L, W=W, H=h_default, civil=RCC, row=0, system="Distribution system", note=f"{round(area)} m2, " + hnote(h_dt, tool), hrs=h_dt, src="costing tool" if tool else "")
    # ------------------------------------------------------------------ row 1: biological
    if has("BIOLOGICAL OXIDATION"):
        nb_tool = int(_f(bf.get("no_of_bio_tanks"), 1) or 1)
        nb = 1 if flow <= 500 else 2                              # designer's rule: one tank up to 500 KLD, two above
        h_bio, tool = hrs("ret_in_hr1", 48.0)
        vol = _f(bf.get("volume")) or _f(bf.get("bio_tank")) * nb_tool or flow / 24 * h_bio
        hgt = _f(bf.get("tank_height"), h_default) or h_default
        area_each = (vol / hgt) / nb
        L, W = _rect_from_area(area_each, 2.0)
        add("BIOLOGICAL OXIDATION TANK", "tank", L=L, W=W, H=hgt, qty=nb, civil=RCC + "; diffuser grid, walkway", row=1, system="Biological Oxidation System",
            note=f"{round(vol)} m3 total, " + hnote(h_bio, tool) + f", {bf.get('bio_tank_type') or ''}", hrs=h_bio, src="costing tool" if tool else "")
    if has("CLARIFIER FEED TANK"):
        h_cft, tool = hrs("ret_in_hr_cft", 1.0)
        area = _f(bf.get("area_cft")) or flow / 24 * h_cft / h_default
        L, W = _rect_from_area(area, 1.5)
        add("CLARIFIER FEED TANK", "tank", L=L, W=W, H=h_default, civil=RCC, row=1, system="Clarifier Feed Tank", note=f"{round(area)} m2, " + hnote(h_cft, tool), hrs=h_cft, src="costing tool" if tool else "")
    s, rows = _rows_of(res, "CIRCULAR CLARIFIER SYSTEM")
    if s:
        model, r = _find(rows, r"CLARIFIER", "model")
        q = int(s.get("system_qty") or (r or {}).get("qty") or 1)
        cap = _f((r or {}).get("rated_capacity_m3day_per_unit"))
        dia = _num_in(model, r"-(\d+(?:\.\d+)?)\s*M", None) or _dia_from_area((cap or flow / q) / 24 / 0.8)
        add("CIRCULAR CLARIFIER", "round", D=dia, H=3.5, qty=q, civil="RCC circular tank with central hopper; mechanism bridge", row=1, system="Circular Clarifier System", note=str(model or ""))
    if has("SRS"):
        h_srs, tool = hrs("ret_in_hr_srs", 1.0)
        area = _f(bf.get("area_srs")) or max(4.0, flow / 24 * h_srs / h_default)
        L, W = _rect_from_area(area, 1.5)
        add("SLUDGE RECIRCULATION SUMP (SRS)", "tank", L=L, W=W, H=h_default, civil=RCC, row=1, system="SRS System", note=f"{round(area)} m2, " + hnote(h_srs, tool), hrs=h_srs, src="costing tool" if tool else "")
    s, rows = _rows_of(res, "DO INCREASED SYSTEM")
    if s and int(_f(s.get("system_qty"))) > 0:
        area = flow / 24 * 2 / h_default
        L, W = _rect_from_area(area, 2.0)
        add("DO INCREASE TANK", "tank", L=L, W=W, H=h_default, qty=int(_f(s.get("system_qty"))), civil=RCC, row=1, system="DO Increased System")
    # ------------------------------------------------------------------ row 2: tertiary / RO
    cera = go.get("cerawttCalculationResult") or {}
    if has("MBR - CERAWTT", "SUBMERGED MBR"):
        nt = int(_f(cera.get("mbr_tank_qty"), 1) or 1)
        est = cera.get("estimation") or {}
        cols, rws = int(_f(est.get("stock_columns"), 5) or 5), int(_f(est.get("stock_rows"), 2) or 2)
        add("MBR TANK (CERAWTT)", "tank", L=cols * 1.3 + 1.2, W=rws * 2.4 + 1.2, H=4.5, qty=nt, civil=RCC + "; membrane stock supports, permeate pump platform", row=2, system="MBR - CERAWTT",
            note=f"{est.get('stock_layout') or ''} stocks per tank")
    if has("CONTAMINANTS REMOVAL"):
        q = int(_f((_rows_of(res, "CONTAMINANTS REMOVAL SYSTEM")[0] or {}).get("system_qty"), 1) or 1)
        add("CONTAMINANTS REMOVAL FILTERS (MGF / ACF)", "unit", L=7.0, W=3.5, H=3.0, qty=q, civil=PCC + "; drain trench", row=2, system="Contaminants Removal System")
    s, rows = _rows_of(res, "DEGASSER SYSTEM")
    if s:
        q = int(_f(s.get("system_qty"), 1) or 1)
        add("DEGASSER TOWER", "round", D=2.5, H=6.0, qty=q, civil=PCC + "; degassed water sump below", row=2, system="Degasser System")
        add("DEGASSED WATER SUMP", "tank", *_rect_from_area(max(10.0, flow / 24 * 0.5 / 4.0), 1.5), H=4.0, civil=RCC, row=2, system="Degasser System")
    cts_src = d.get("ctsFlowSources") or {}
    ro_rooms = []
    for key, label in (("ro", "RO"), ("rro", "REJECT RO")):
        src = cts_src.get(key) or {}
        if not src and key == "ro" and not has("REVERSE OSMOSIS"):
            continue
        if key == "rro" and not has("REJECT REVERSE OSMOSIS"):
            continue
        pv = [int(_f(x)) for x in ((src.get("pdfData") or {}).get("pv_values") or [])]
        nv = sum(pv) or 6
        trains = max(1, math.ceil(nv / 40))
        per = math.ceil(nv / trains)
        pairs = max(1, math.ceil(per / 12))
        skid_L, skid_W = 6.56 + 5.0 + 3.4 + 0.3, 1.0 + 1.5 * pairs
        ro_rooms.append((label, trains, skid_L, skid_W, nv, src.get("flowM3Day")))
    if ro_rooms:
        L_room = max(r[2] for r in ro_rooms) + 9.0                      # membrane loading clearance + feed group
        W_room = sum(r[1] * (r[3] + 2.0) for r in ro_rooms) + 2.0
        add("RO BUILDING (" + " + ".join(f"{r[0]} {r[1]}x{r[4]} PV" for r in ro_rooms) + ")", "building", L=L_room, W=W_room, H=6.0,
            civil="RCC floor with PCC pads under skids, drain trench, 6 m clear height, vessel loading space", row=2, system="Reverse Osmosis",
            note=", ".join(f"{r[0]} {r[5]} m3/d" for r in ro_rooms))
        add("RO FEED / PERMEATE / REJECT TANKS", "tank", *_rect_from_area(max(30.0, sum(_f(r[5]) for r in ro_rooms) / 24 * 4 / 4.0), 3.0), H=4.0, civil=RCC + " (3 compartments)", row=2, system="Reverse Osmosis")
    if has("CTS"):
        q_cts = _f((d.get("ctsSystemFlowOverrides") or {}).get("cts_system_flow") and fields.get("cts_system_flow"), 0.0)
        add("CTS REACTION / SETTLING TANKS", "tank", *_rect_from_area(max(12.0, q_cts / 24 * 2 / 4.0), 2.0), H=4.0, civil=RCC + "; dosing pad", row=2, system="CTS", note=f"{round(q_cts)} m3/d")
    if has("COLOR REMOVAL"):
        add("COLOUR REMOVAL DOSING SKID", "unit", L=3.0, W=2.0, H=2.0, civil=PCC + "; chemical bund", row=2, system="Colour removal")
    if has("CTS MBR"):
        nt = int(_f((go.get("ctsMbrCalculationResult") or {}).get("mbr_tank_qty"), 1) or 1)
        add("CTS MBR TANK", "tank", L=6.0, W=4.5, H=4.5, qty=nt, civil=RCC, row=2, system="CTS MBR")
    if has("CTS TARS"):
        add("CTS DEGASSER (TARS)", "round", D=2.0, H=5.0, civil=PCC, row=2, system="CTS TARS")
    # ------------------------------------------------------------------ row 3: sludge & utilities, printing
    if has("SLUDGE THICKENER"):
        add("SLUDGE THICKENER", "round", D=round(max(4.0, math.sqrt(flow / 150.0)), 1), H=3.5, civil="RCC circular tank with mechanism bridge", row=3, system="Sludge Thickener")
    s, rows = _rows_of(res, "BELT PRESS")
    if s:
        wid, r = _find(rows, r"BELT PRESS", "belt_width_mm")
        q = int((r or {}).get("qty") or s.get("system_qty") or 1)
        add("BELT PRESS", "unit", L=5.0, W=2.5 + _f(wid, 1200) / 1000.0, H=2.5, qty=q, civil="Sludge dewatering shed with RCC platform, filtrate drain, sludge bay", row=3, system="Belt Press", note=f"belt {int(_f(wid, 1200))} mm")
        add("SLUDGE STORAGE BAY", "shed", L=8.0, W=5.0, H=1.5, civil="RCC floor with kerb, drain to SRS", row=3, system="Belt Press")
    msr = d.get("manualSystemRows") or {}
    n_blowers = sum(int(_f(r.get("qty"))) for k, v in msr.items() for r in v if "BLOWER" in str(r.get("description", "")).upper())
    if n_blowers or has("BIOLOGICAL", "MBR"):
        n_blowers = n_blowers or 4
        add("BLOWER ROOM", "building", L=max(8.0, 2.0 * n_blowers), W=6.0, H=4.0, civil="RCC floor, PCC pads with vibration pads, acoustic louvres", row=3, system="Utilities", note=f"{n_blowers} blowers")
    add("MCC / CONTROL ROOM", "building", L=8.0, W=5.0, H=3.5, civil="RCC floor 600 above ground, cable trench", row=3, system="Utilities")
    add("CHEMICAL STORAGE & DOSING", "building", L=8.0, W=5.0, H=3.5, civil="RCC floor with acid-proof bund, drain to neutralization", row=3, system="Utilities")
    s, rows = _rows_of(res, "PRINTING SCREENER")
    if s:
        model, r = _find(rows, r"SCREENER", "model")
        add("PRINTING SCREENER", "unit", L=2.0, W=(_num_in(model, r"(\d{3,4})\s*mm", 600) or 600) / 1000.0 + 0.8, H=1.5, qty=int(s.get("system_qty") or 1), civil="RCC channel", row=3, system="Printing Screener")
    s, rows = _rows_of(res, "PRINTING LIFTING SUMP")
    if s:
        hgt, _r = _find(rows, r"PUMP", "design_tank_height_m")
        qp = _f(s.get("flow"), 250)
        add("PRINTING LIFTING SUMP", "tank", *_rect_from_area(max(4.0, qp / 24 * 1 / _f(hgt, 6.0)), 1.5), H=_f(hgt, 6.0), civil=RCC + " (below ground)", row=3, system="Printing Lifting Sump")
    if has("AMMONIA STRIP"):
        add("AMMONIA STRIPPER", "round", D=2.5, H=6.0, civil=PCC, row=3, system="Printing Ammonia Stripper")
    if has("PVA REMOVAL"):
        add("PVA REMOVAL TANKS", "tank", L=6.0, W=4.0, H=4.0, civil=RCC + "; dosing pad", row=3, system="PVA Removal System")
    plan = dict(proposal=dict(id=p.get("proposal_id") or p.get("proposal_no"), customer=p.get("customer"), project=p.get("project") or p.get("project_name"),
                              plant_type=p.get("plant_type") or fields.get("plant-type"), region=p.get("region"), flow_m3d=flow, revision=p.get("revision")),
                systems=selected, units=units, options=dict(gap=_f(opt.get("gap"), 2.0) or 2.0, road=_f(opt.get("road"), 4.0) or 4.0, margin=_f(opt.get("margin"), 3.0) or 3.0))
    return layout(plan)


def layout(plan):
    """Flow-order block layout: units in process rows left to right, rows stacked with a road between."""
    o = plan.get("options") or {}
    gap, road, margin = _f(o.get("gap"), 2.0) or 2.0, _f(o.get("road"), 4.0) or 4.0, _f(o.get("margin"), 3.0) or 3.0
    rows = {}
    for u in plan["units"]:
        rows.setdefault(int(u.get("row", 0)), []).append(u)
    # pass 1: x positions and row depths
    depth = {}
    plot_L = 0.0
    for ri in sorted(rows):
        x = margin
        dep = 0.0
        for u in rows[ri]:
            w = u["L"] if u["kind"] != "round" else u["D"]
            h = u["W"] if u["kind"] != "round" else u["D"]
            q = max(1, int(u.get("qty", 1)))
            per_row = q if q <= 4 else math.ceil(q / 2)       # identical units side by side, two sub-rows beyond 4
            sub = math.ceil(q / per_row)
            u["x"] = round(x, 2)
            u["pitch_x"], u["pitch_y"], u["per_row"] = round(w + 1.0, 2), round(h + 1.0, 2), per_row
            u["_h"] = sub * (h + 1.0) - 1.0
            x += per_row * (w + 1.0) - 1.0 + gap
            dep = max(dep, u["_h"])
        plot_L = max(plot_L, x - gap + margin)
        depth[ri] = dep
    plot_W = margin * 2 + sum(depth.values()) + road * (len(depth) - 1)
    # pass 2: rows from the top (process order reads top to bottom), units top-aligned in their row
    y_top = plot_W - margin
    row_info = []
    for ri in sorted(rows):
        for u in rows[ri]:
            u["y"] = round(y_top - u.pop("_h"), 2)
        row_info.append(dict(no=ri, name=ROWS[ri] if ri < len(ROWS) else f"ROW {ri+1}", depth=round(depth[ri], 1), y_top=round(y_top, 2)))
        y_top -= depth[ri] + road
    plan["plot"] = dict(L=round(plot_L, 1), W=round(plot_W, 1), area_m2=round(plot_L * plot_W), rows=row_info)
    return plan


# ---------------------------------------------------------------------------------------------- drawing
def _scale_for(L, W, paper_w=0.33, paper_h=0.21):
    k = min(paper_w / max(L, 1e-6), paper_h / max(W, 1e-6))
    for s in (1 / 100, 1 / 150, 1 / 200, 1 / 250, 1 / 300, 1 / 400, 1 / 500, 1 / 750, 1 / 1000, 1 / 1500, 1 / 2000):
        if s <= k:
            return s
    return 1 / 2000


def draw_plan(plan, out_dir, name=None, template=None):
    """Sheet 1: plot plan with numbered units and overall dimensions; sheet 2: civil schedule. Returns paths."""
    import se_common as se
    os.makedirs(out_dir, exist_ok=True)
    pr = plan.get("proposal") or {}
    pid = str(pr.get("id") or "PROPOSAL").replace("/", "-")
    name = name or f"{pid}-CIVIL-01"
    dft_path, pdf_path, png_path = (os.path.join(out_dir, name + ext) for ext in (".dft", ".pdf", ".png"))
    app = se.connect()
    template = template or (se.TEMPLATES["dft_wtt"] if os.path.exists(se.TEMPLATES["dft_wtt"]) else se.TEMPLATES["dft_iso"])
    dft = app.Documents.Add("SolidEdge.DraftDocument", template)
    try:
        sheet = dft.ActiveSheet
        sw, sh = sheet.SheetSetup.SheetWidth, sheet.SheetSetup.SheetHeight
        plot = plan["plot"]
        k = _scale_for(plot["L"], plot["W"], sw * 0.64, sh * 0.60)
        ox, oy = 0.025, 0.075
        lines, circles, texts = sheet.Lines2d, sheet.Circles2d, sheet.TextBoxes

        def P(x, y):
            return ox + x * k, oy + y * k

        def line(x1, y1, x2, y2):
            a, b = P(x1, y1), P(x2, y2)
            return lines.AddBy2Points(a[0], a[1], b[0], b[1])

        def rect(x, y, w, h):
            return [line(x, y, x + w, y), line(x + w, y, x + w, y + h), line(x + w, y + h, x, y + h), line(x, y + h, x, y)]

        def ptext(px, py, s, scale=0.7, wd=0.08):
            """Text centred on a paper point: a text box of width wd whose middle is at (px, py)."""
            ht = 0.0055 * scale + 0.002
            try:
                tb = texts.AddByHtWdAng(px - wd / 2, py + ht / 2, 0, ht, wd, 0)
            except Exception:
                tb = texts.Add(px, py, 0)
            tb.Text = s
            try:
                tb.TextScale = scale
                tb.HorizontalAlignment = 1          # igTextHzAlignCenter
                tb.VerticalAlignment = 4            # middle
            except Exception:
                pass
            return tb

        def text(x, y, s, scale=0.7, wd=0.08):
            px, py = P(x, y)
            return ptext(px, py, s, scale, wd)

        def dim_h(x1, x2, y, label, off=0.0):
            """Horizontal dimension at world y (paper offset off, m): line, ticks, text above."""
            a, b = P(x1, y), P(x2, y)
            yy = a[1] + off
            lines.AddBy2Points(a[0], yy, b[0], yy)
            for xx in (a[0], b[0]):
                lines.AddBy2Points(xx, yy - 0.002, xx, yy + 0.002)
                lines.AddBy2Points(xx - 0.0015, yy - 0.0015, xx + 0.0015, yy + 0.0015)
            ptext((a[0] + b[0]) / 2, yy + 0.004, label, 0.75, 0.04)

        def dim_v(y1, y2, x, label, off=0.0):
            a, b = P(x, y1), P(x, y2)
            xx = a[0] + off
            lines.AddBy2Points(xx, a[1], xx, b[1])
            for yy in (a[1], b[1]):
                lines.AddBy2Points(xx - 0.002, yy, xx + 0.002, yy)
                lines.AddBy2Points(xx - 0.0015, yy - 0.0015, xx + 0.0015, yy + 0.0015)
            ptext(xx + 0.012, (a[1] + b[1]) / 2, label, 0.75, 0.024)

        # plot boundary (compound wall, double line) and process rows
        rect(0, 0, plot["L"], plot["W"])
        rect(-0.3, -0.3, plot["L"] + 0.6, plot["W"] + 0.6)
        dim_h(0, plot["L"], 0, f"{int(round(plot['L'] * 1000))}", off=-0.012)
        dim_v(0, plot["W"], plot["L"], f"{int(round(plot['W'] * 1000))}", off=0.012)
        for u in plan["units"]:
            q = max(1, int(u.get("qty", 1)))
            per_row = int(u.get("per_row", q))
            for i in range(q):
                cx = u["x"] + (i % per_row) * u["pitch_x"]
                cy = u["y"] + (i // per_row) * u["pitch_y"]
                if u["kind"] == "round":
                    pc = P(cx + u["D"] / 2, cy + u["D"] / 2)
                    circles.AddByCenterRadius(pc[0], pc[1], u["D"] / 2 * k)
                    w_, h_ = u["D"], u["D"]
                else:
                    rect(cx, cy, u["L"], u["W"])
                    if u["kind"] == "building":
                        rect(cx + 0.25, cy + 0.25, u["L"] - 0.5, u["W"] - 0.5)
                    w_, h_ = u["L"], u["W"]
                big = w_ * k > 0.028 and h_ * k > 0.012
                text(cx + w_ / 2, cy + h_ / 2 + (0.004 / k if big else 0), str(u["no"]), 0.9)
                if big and i == 0:
                    size = f"DIA {u['D']:.1f}" if u["kind"] == "round" else f"{u['L']:.1f} x {u['W']:.1f}"
                    text(cx + w_ / 2, cy + h_ / 2 - 0.004 / k, size + f" x {u['H']:.1f} m", 0.55)
        for r in plan["plot"]["rows"]:
            text(plot["L"] / 2, r["y_top"] + 0.7, r["name"], 0.6, 0.12)
        # north arrow + scale note
        nx, ny = P(plot["L"] + 1.5, plot["W"] + 1.5)
        lines.AddBy2Points(nx, ny, nx, ny + 0.015)
        lines.AddBy2Points(nx, ny + 0.015, nx - 0.003, ny + 0.010)
        lines.AddBy2Points(nx, ny + 0.015, nx + 0.003, ny + 0.010)
        tn = texts.Add(nx, ny + 0.019, 0)
        tn.Text = "N"
        t_title = texts.Add(ox, oy + plot["W"] * k + 0.03, 0)
        t_title.Text = (f"TENTATIVE CIVIL LAYOUT - {pr.get('customer') or ''} - {pr.get('plant_type') or ''} {int(pr.get('flow_m3d') or 0)} m3/day   "
                        f"SCALE 1:{int(round(1 / k))}   PLOT {plot['L']:.0f} x {plot['W']:.0f} m")
        try:
            t_title.TextScale = 1.0
        except Exception:
            pass
        # legend table at the right: NO | UNIT | QTY | SIZE
        rows = [(str(u["no"]), u["name"], str(u["qty"]), (f"DIA {u['D']:.1f}" if u["kind"] == "round" else f"{u['L']:.1f} x {u['W']:.1f}") + f" x {u['H']:.1f}") for u in plan["units"]]
        _table(dft, sheet, rows, [("NO", 0.008), ("UNIT", 0.058), ("QTY", 0.009), ("SIZE L x W x H (m)", 0.034)], sw - 0.012 - 0.109, sh - 0.015, row_h=0.0042)
        # title block
        try:
            bg = sheet.Background
            for i in range(1, bg.TextBoxes.Count + 1):
                tb = bg.TextBoxes.Item(i)
                if tb.Text.startswith("DWG NO"):
                    tb.Text = f"DWG NO: {pid}-CIVIL"
                elif tb.Text.startswith("DESCRIPTION"):
                    tb.Text = f"DESCRIPTION: CIVIL LAYOUT {pr.get('plant_type') or ''}"
        except Exception:
            pass
        # sheet 2: civil schedule
        s2 = dft.Sheets.AddSheet("SCHEDULE", 0)
        try:
            s2.Background = sheet.Background
        except Exception:
            pass
        s2.Activate()
        rows2 = [(str(u["no"]), u["name"], u.get("system", ""), str(u["qty"]),
                  (f"DIA {u['D']:.1f}" if u["kind"] == "round" else f"{u['L']:.1f} x {u['W']:.1f}"), f"{u['H']:.1f}", u.get("civil", ""), u.get("note", "")) for u in plan["units"]]
        cols2 = [("NO", 0.008), ("UNIT", 0.062), ("SYSTEM", 0.045), ("QTY", 0.009), ("SIZE (m)", 0.026), ("H / DEPTH (m)", 0.016), ("CIVIL CONSTRUCTION", 0.13), ("REMARKS", 0.07)]
        _table(dft, s2, rows2, cols2, 0.015, sh - 0.015, row_h=0.0055)
        try:
            notes = s2.TextBoxes.AddByHtWdAng(0.015, 0.085, 0, 0.04, 0.38, 0)     # wrapped notes block
        except Exception:
            notes = s2.TextBoxes.Add(0.015, 0.075, 0)
        notes.Text = ("NOTES: 1. Tentative layout for proposal stage, based on the costing-tool sizing; to be confirmed after site survey and soil investigation.  "
                      "2. Tank sizes are internal clear sizes; add wall thickness (RCC 250-300 mm) and 500 mm freeboard.  3. Roads 4 m wide between process rows; 2 m clearance between units.  "
                      "4. All underground tanks to be waterproofed; above-ground tanks on PCC M20 with RCC raft as per soil report.  5. Levels, slopes and inter-connecting trenches per hydraulic flow diagram.")
        try:
            notes.TextScale = 0.75
        except Exception:
            pass
        sheet.Activate()
        se.set_summary(dft, title=f"Civil layout {pr.get('customer') or ''}", subject=name)
        dft.SaveAs(dft_path)
        parts = []
        for i in range(1, dft.Sheets.Count + 1):
            s = dft.Sheets.Item(i)
            if s.SectionType != 0:
                continue
            s.Activate()
            pth = os.path.splitext(pdf_path)[0] + f"_{i}.pdf"
            dft.SaveAs(pth)
            parts.append(pth)
        sheet.Activate()
        if len(parts) > 1 and se.merge_pdfs(parts, pdf_path):
            pass
        elif parts:
            os.replace(parts[0], pdf_path)
    finally:
        dft.Close(False)
    try:
        import fitz
        doc = fitz.open(pdf_path)
        doc[0].get_pixmap(dpi=110).save(png_path)
        doc.close()
    except Exception:
        png_path = None
    xlsx = _schedule_xlsx(plan, os.path.join(out_dir, name + "-SCHEDULE.xlsx"))
    with open(os.path.join(out_dir, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    return dict(dft=dft_path, pdf=pdf_path, png=png_path, xlsx=xlsx, json=os.path.join(out_dir, name + ".json"), scale=f"1:{int(round(1 / k))}", plot=plan["plot"])


def _table(dft, sheet, rows, cols, x0, top, row_h=0.0045):
    """Generic draft table(s) on the given sheet, split into columns of ~rows_per when long."""
    sh = sheet.SheetSetup.SheetHeight
    per = max(5, int((top - 0.05 - 0.006) / row_h))
    width = sum(w for _, w in cols)
    chunks = [rows[i:i + per] for i in range(0, len(rows), per)] or [[]]
    for ci, chunk in enumerate(chunks):
        t = dft.Tables.Add()
        tc = t.Columns
        while tc.Count < len(cols):
            tc.Add(tc.Count, True)
        for i, (h, w) in enumerate(cols, 1):
            c = tc.Item(i)
            c.Header, c.Width = h, w
            c.DataFitToWidth = c.HeaderRowFitToWidth = True
        while t.Rows.Count < len(chunk):
            t.Rows.Add(t.Rows.Count, True)
        for r, vals in enumerate(chunk, 1):
            for c, v in enumerate(vals, 1):
                t.Cell(r, c).value = str(v)
        t.DataFixedRowHeight = row_h
        t.HeaderFixedRowHeight = 0.006
        t.SetOrigin(x0 + ci * (width + 0.008), top)
        t.Update()


def _schedule_xlsx(plan, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "CIVIL SCHEDULE"
    pr = plan.get("proposal") or {}
    ws.append([f"TENTATIVE CIVIL SCHEDULE - {pr.get('customer') or ''} - {pr.get('plant_type') or ''} {pr.get('flow_m3d') or ''} m3/day - proposal {pr.get('id') or ''}"])
    ws["A1"].font = Font(bold=True)
    ws.append(["NO", "UNIT", "SYSTEM", "QTY", "L / DIA (m)", "W (m)", "H / DEPTH (m)", "FOOTPRINT EACH (m2)", "CIVIL CONSTRUCTION", "REMARKS", "X (m)", "Y (m)"])
    for c in ws[2]:
        c.font = Font(bold=True)
    for u in plan["units"]:
        fp = (math.pi * u["D"] ** 2 / 4) if u["kind"] == "round" else u["L"] * u["W"]
        ws.append([u["no"], u["name"], u.get("system", ""), u["qty"], u["D"] if u["kind"] == "round" else u["L"], "" if u["kind"] == "round" else u["W"], u["H"], round(fp, 1), u.get("civil", ""), u.get("note", ""), u.get("x"), u.get("y")])
    ws.append([])
    ws.append(["PLOT", f"{plan['plot']['L']} x {plan['plot']['W']} m", "", "", "", "", "", plan["plot"]["area_m2"]])
    for col, w in zip("ABCDEFGHIJKL", (5, 40, 26, 6, 11, 9, 12, 16, 60, 34, 8, 8)):
        ws.column_dimensions[col].width = w
    wb.save(path)
    return path


if __name__ == "__main__":
    import argparse
    import sys
    ap = argparse.ArgumentParser(description="Civil layout from a saved proposal")
    ap.add_argument("proposal", help="proposal id (PROP-..) or a saved proposal json file")
    ap.add_argument("--out", default=None)
    ap.add_argument("--plan-only", action="store_true")
    a = ap.parse_args()
    if os.path.exists(a.proposal):
        with open(a.proposal, encoding="utf-8") as f:
            p = json.load(f)
    else:
        import costing_tool as ct
        ct.ensure_login()
        p = ct._get(f"/api/proposal/{a.proposal}", 120)
        p = p.json() if hasattr(p, "json") else p
    plan = plan_from_proposal(p)
    print(json.dumps(dict(proposal=plan["proposal"], plot=plan["plot"], units=[(u["no"], u["name"], u["qty"], u["L"] or u["D"], u["W"], u["H"]) for u in plan["units"]]), indent=1))
    if not a.plan_only:
        import pythoncom
        pythoncom.CoInitialize()
        out = a.out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "AI-DESIGNS", "CIVIL", str(plan["proposal"]["id"]))
        print(json.dumps(draw_plan(plan, out), indent=1))
