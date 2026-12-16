"""WTT standard civil layout (tentative general arrangement) as a BricsCAD DWG.

Sources, in authority order (see references/civil-ga-skill/*):
1. the proposal's approved schedule / selected systems (costing tool values win over rules);
2. Gopikrishnan's brief (`references/civil-layout-brief-gopikrishnan.txt`) and `process-sizing.md`:
   Q/24 main train, Q/20 MBR-RO train; lifting 4 h @ 4 m, equalization 24 h, distribution 3 h, biological
   48 h (72 h heavy load; 1 tank <= 500 m3/d else 2), lamella feed 1 h, denitrification 16 h ETP / 9 h STP, lamella 6 h @ (SWD-1.5), MBR buffer
   1 h @ 1.5 m, RO feed 6 h, permeate 3 h, reject 3 h, SRS 1 h, CRS 10 % x 6 h @ (SWD-1.5), thickener 1 h @
   4.5 m; DAF 2 x 5 nested in the lifting sump; screw press 4 x 5.5 / belt press 42 m2; blower + electrical
   block 7 x 17.5 with a 3.5 m panel strip; walkways 1.2 m; distribution opening 1.84 x 1.84; hopper 0.3 x
   0.3; ceramic MBR stacks 0.75 x 0.71 x 1.407 (0.2 / 0.3 / 0.085 clearances); wall 0.30 (<= 1000) / 0.50;
3. the WTT layout grammar (`civil-ai-SKILL.md`, `wtt-drafting-standard.md`): one compact common-wall
   envelope; the designer's arrangement (PUJA SPINTEX review 2026-10-28, see `layout_block`): screener channel
   and DAF inside the lifting sump over the equalization tank, no separate neutralization tank, Distribution
   Tank at the left middle cut into the corners of Bio-II (top) / Bio-I, then a column with the pump room,
   MBR tanks I..n, MBR buffer on the Bio-I/II wall, thickener, screw press and chemical store, RO tanks,
   service / future expansion at the right end; filtration room over the RO group, separate MEE strip for ZLD; grey solid wall bands, Arial
   only, number-only callouts + schedule legend (S.no | Tank Description | Water Volume), cyan diffuser grids,
   blue dimensions outside the plan, orange MEE hatch, red TENTATIVE stamp, 6 x 4 double border drawn last.

    plan = plan_from_proposal(<GET /api/proposal/<id> payload>, opts)   or   layout_block(std_sizes(Q, H1, opts))
    out  = draw_dwg(plan, out_dir)     # DWG via BricsCAD V23 COM + PNG preview + XLSX schedule + JSON
"""
import datetime
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "wtt_civil_template.dwg")
DAF_GAP = 0.0         # m between the DAF row and the lifting sump's right wall (user's mark-up 2026-11-12: tight)
DAF_SEP = 0.0         # m between two DAF tanks of the row (touching, as in the user's mark-up)
DAF_WALL = 0.2       # m DAF shell; the given DAF L x W (7 x 2 / 8 x 3) are INSIDE sizes, the shell is outside (user 2026-11-14)
DAF_ACCESS = 1.5      # m access slab round the DAF row (left of it and above it, user 2026-11-16: only 1.5 m, never the
                      # whole sump length)
LS_OPEN_W = 2.0       # m of open lifting sump left along its left wall (beside the slab)
LS_OPEN_H = 1.5       # m of open sump along the top when there is no screener row
SCR_MIN_GAP = 1.0    # m of sump slab left beside the screener channel; less -> the channel runs to the sump wall
SCREENER_TRENCH = [(2150, 0.6), (4600, 0.8), (7000, 1.2), (9000, 1.5), (1e9, 2.0)]      # (max Q m3/d, width); length 4.5
STACK_L, STACK_W, STACK_H = 0.75, 0.71, 1.407
FREE_LR, FREE_TB, GAP = 0.2, 0.3, 0.085
STACK_M3H = 0.825 * 9                                      # one ceramic stack = 9 modules of 0.825 m3/h
WALK = 1.2
DT_OPENING = 1.84
DNT_HOURS = {"ETP": 16.0, "STP": 9.0}     # denitrification (anoxic) retention, WTT standard
MIN_STRIP = 1.5                       # MBR buffer arm over the MBR tanks: at least this deep, else a plain rectangle
FILT_RATIO = 2.0                      # filtration-only block: column A width = sqrt(largest tank area x this)
LAM_MIN_W = 2.5                       # narrowest lamella settler when it is re-shaped into free column height
DT_MIN_W = 2.6                     # distribution tank: least width that takes the 1.84 m cover opening


def _f(v, d=0.0):
    try:
        if v in (None, "", "None"):
            return d
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return d


def _rect(area, ratio=1.5, min_side=1.5):
    w = max(min_side, math.sqrt(area / ratio))
    return round(area / w, 2), round(w, 2)


# --------------------------------------------------------------------------------------- sizing
def std_sizes(Q, H1=8.0, opts=None, proposal=None):
    """Unit list with clear areas and water volumes; proposal values override where the costing tool has
    them, and only the proposal's selected systems are included (no unit is invented from a picture)."""
    o = opts or {}
    Q1 = Q / 24.0
    Q8 = Q / float(o.get("ro_hours", 20) or 20)
    rec = _f(o.get("recovery"), 97.0) / 100.0
    heavy = str(o.get("bio_hours", "48")) == "72" or bool(o.get("heavy_bio"))
    bio_hrs = 72.0 if heavy else 48.0
    t = 0.3 if Q <= 1000 else 0.5
    bf, cera, flow_fields = {}, {}, {}
    sel = None
    if proposal:
        d = proposal.get("draft") or {}
        if isinstance(d, str):
            d = json.loads(d)
        go = d.get("generatedOutput") or {}
        bf = go.get("blowerFormValues") or {}
        cera = go.get("cerawttCalculationResult") or {}
        flow_fields = d.get("fields") or {}
        sel = " | ".join(str(s).upper() for s in (d.get("selectedSystems") or []))
    H1 = _f(o.get("H1")) or _f(bf.get("tank_height")) or H1         # user entry > costing tool > default 8 m
    plant_type = str(flow_fields.get("plant-type") or (proposal or {}).get("plant_type") or o.get("plant_type") or "").upper()
    is_stp = bool(re.search(r"\bSTP\b|SEWAGE", plant_type))
    H3 = max(3.0, H1 - 1.5)

    def tool_hrs(key):
        """retention hours typed in the costing tool's aeration sheet (prp.wttint.com "RET IN HR", 2026-11-03):
        ret_in_hr1 biological, ret_in_hr_eqt, ret_in_hr_nt, ret_in_hr_dt, ret_in_hr_cft, ret_in_hr_srs"""
        v = _f(bf.get(key))
        return v if v > 0 else None

    def hrs_note(h, from_tool, extra=""):
        return f"{h:g} h{extra}" + (" (costing tool)" if from_tool else "")

    if not heavy and tool_hrs("ret_in_hr1"):
        bio_hrs = tool_hrs("ret_in_hr1")                            # the proposal's own biological retention

    def has(*names):
        if sel is None:
            return True                                    # no proposal: full standard scheme
        return any(n in sel for n in names)
    scr_w = next(w for qmax, w in SCREENER_TRENCH if Q <= qmax)
    units = []
    retention = {}

    def add(key, name, area=None, L=None, W=None, H=H1, qty=1, kind="tank", civil="RCC tank", note="", vol=None, ret=None, hrs=None, q=None, src=""):
        """hrs / q: retention hours and the flow (m3/h) they apply to, per tank - shown as their own column in the UI
        schedule (editable: area = q x hrs / H) and in the XLSX; src = "costing tool" when the proposal gave the hours"""
        if area is not None and (L is None or W is None):
            L, W = _rect(area, 1.5)
        a = float(area if area is not None else L * W)
        v = vol if vol is not None else (a * H * qty if kind in ("tank", "hopper", "channel") and H else None)
        u = dict(key=key, name=name, area=round(a, 1), L=round(L, 2), W=round(W, 2), H=round(H, 2), qty=int(qty), kind=kind,
                 civil=civil, note=note, vol=round(v, 1) if v is not None else None,
                 hrs=round(float(hrs), 2) if hrs else None, q_h=round(float(q), 3) if q else None, hrs_src=src or "")
        if ret:
            u["ret_name"] = re.sub(r"\s+[\d.]+\s*h$", "", ret)
            retention[name] = ret
        units.append(u)
    if has("SCREEN"):
        add("screener", "Bar Screener" if has("BAR SCREEN") and not has("ROTARY") else "Rotary Brush Screener", L=4.5, W=scr_w, H=1.5, kind="channel", civil="RCC screen channel", note=f"trench {scr_w} x 4.5 m", vol=None)
    if sel is not None and ("OIL" in sel or "GREASE" in sel):
        # oil & grease trap (small STPs, WTT-1004 2026-11-16): 1 h, editable in the schedule
        h_og = _f(o.get("ogt_hours")) or tool_hrs("ret_in_hr_ogt") or 1.0
        add("ogt", "Oil & Grease Trap", area=max(2.0, Q1 * h_og / H1), note=f"{h_og:g} h @ {H1:g} m", ret=f"Oil & grease trap {h_og:g} h",
            hrs=h_og, q=Q1)
    if has("LIFT", "SUMP", "EQUALIZATION", "DAF") and not (sel is not None and "LIFT" not in sel and "SUMP" not in sel
                                                         and str(o.get("layout")) == "compact"):
        add("lift", "Lifting Sump", area=Q1 * 4 / 4.0, H=4.0, note="4 h @ 4 m", ret="Lifting sump 4 h", hrs=4, q=Q1)
    if has("DAF"):
        # DAF size by capacity (user 2026-11-12): up to 3000 m3/d 7 x 2 m, above that 8 x 3 m; qty = the input's DAF
        # quantity (Civil option daf_qty), else one per 4000 m3/d
        dL, dW = (7.0, 2.0) if Q <= 3000 else (8.0, 3.0)
        dq = int(_f(o.get("daf_qty")) or max(1, math.ceil(Q / 4000.0)))
        add("daf", "DAF Tank", L=dL, W=dW, H=3.0, qty=dq, kind="unit", civil="nested in the lifting sump", vol=None,
            note=f"{dL:g} x {dW:g} m" + (f" x {dq} nos" if dq > 1 else ""))
    if has("NEUTRAL") and str(o.get("neutralization", "")).lower() in ("1", "true", "yes", "on"):   # not drawn unless asked (designer, 2026-10-28)
        h_nt = tool_hrs("ret_in_hr_nt") or 1.0
        a_nt = _f(bf.get("area_nt")) or Q1 * h_nt / H1
        add("nt", "Neutralization Tank", area=max(4.0, a_nt), note=hrs_note(h_nt, tool_hrs("ret_in_hr_nt"), ", acid-proof lining"), ret=f"Neutralization {h_nt:g} h",
            hrs=h_nt, q=Q1, src="costing tool" if tool_hrs("ret_in_hr_nt") else "")
    if has("EQUALIZATION"):
        h_eqt = tool_hrs("ret_in_hr_eqt") or 24.0
        a_eqt = _f(bf.get("area_eqt")) or Q1 * h_eqt / H1
        add("eqt", "Equalization Tank", area=a_eqt, note=hrs_note(h_eqt, tool_hrs("ret_in_hr_eqt") or bf.get("area_eqt"), f" @ {H1:g} m"), ret=f"Equalization {h_eqt:g} h",
            hrs=h_eqt, q=Q1, src="costing tool" if tool_hrs("ret_in_hr_eqt") else "")
    if has("DISTRIBUTION") and (sel is None or _f(bf.get("area_dt")) > 0 or tool_hrs("ret_in_hr_dt")):
        h_dt = tool_hrs("ret_in_hr_dt") or 3.0
        a_dt = _f(bf.get("area_dt")) or Q1 * h_dt / H1
        add("dt", "Distribution Tank", area=a_dt, note=hrs_note(h_dt, tool_hrs("ret_in_hr_dt")), ret=f"Distribution {h_dt:g} h",
            hrs=h_dt, q=Q1, src="costing tool" if tool_hrs("ret_in_hr_dt") else "")
    if has("DE-NITRI", "DENITRI", "ANOXIC"):
        # WTT standard retention (user 2026-11-04): ETP 16 h, STP 9 h - the costing tool has no DNT retention field;
        # "STP" / "Sewage ..." plant types are STP, every other type (ETP, CETP, discharge plant, blank) is ETP
        h_dnt = _f(o.get("dnt_hours")) or tool_hrs("ret_in_hr_dnt") or (DNT_HOURS["STP"] if is_stp else DNT_HOURS["ETP"])
        add("anox", "Denitrification Tank", area=Q1 * h_dnt / H1, note=f"{h_dnt:g} h @ {H1:g} m ({'STP' if is_stp else 'ETP'} standard)",
            ret=f"Denitrification {h_dnt:g} h", hrs=h_dnt, q=Q1)
    if has("BIOLOGICAL"):
        n_tool = int(_f(bf.get("no_of_bio_tanks")) or 0)
        n_bio = 1 if Q <= 500 else 2                                # designer's rule (2026-10-28): one tank up to 500 KLD, two above
        # costing tool: `volume` = Q/24 x RET IN HR (its own retention), else area1 x height, else bio_tank per tank
        v_tool = (_f(bf.get("volume")) or _f(bf.get("area1")) * _f(bf.get("tank_height")) or _f(bf.get("bio_tank")) * (n_tool or n_bio)) if not heavy else 0.0
        v_bio = v_tool if v_tool else Q1 * bio_hrs
        add("bio", "Biological Tank", area=v_bio / H1 / n_bio, qty=n_bio, vol=v_bio,
            note=f"{round(v_bio)} m3 total, {hrs_note(bio_hrs, bool(v_tool) or bool(tool_hrs('ret_in_hr1') and not heavy))}, {n_bio} tank(s)"
                 + (f"; costing tool had {n_tool}" if n_tool and n_tool != n_bio else ""),
            ret=f"Biological {bio_hrs:g} h", hrs=bio_hrs, q=Q1 / n_bio, src="costing tool" if (v_tool or (tool_hrs("ret_in_hr1") and not heavy)) else "")
    if has("LAMELLA FEED", "CLARIFIER FEED"):
        h_cft = tool_hrs("ret_in_hr_cft") or 1.0
        a_lft = _f(bf.get("area_cft")) or Q1 * h_cft / H1
        add("lft", "Lamella Feed Tank", area=max(4.0, a_lft), note=hrs_note(h_cft, tool_hrs("ret_in_hr_cft")), ret=f"Lamella feed {h_cft:g} h",
            hrs=h_cft, q=Q1, src="costing tool" if tool_hrs("ret_in_hr_cft") else "")
    if has("LAMELLA", "SETTLER", "CLARIFIER"):
        h_lam = tool_hrs("ret_in_hr_lam") or 6.0
        add("lam", "Lamella Settler Tank", area=Q1 * h_lam / H3, H=H3, kind="hopper", note=f"{h_lam:g} h, pyramidal hopper",
            ret=f"Lamella settler {h_lam:g} h", hrs=h_lam, q=Q1)
    uv_sel = sel is not None and bool(re.search(r"\bUV\b", sel))
    if uv_sel:                                     # UV system: UV feed tank 6 h; the treated water tank after it 3 h
        h_uv = tool_hrs("ret_in_hr_uvf") or 6.0
        add("uvf", "UV Feed Tank", area=Q1 * h_uv / H1, note=f"{h_uv:g} h @ {H1:g} m", ret=f"UV feed {h_uv:g} h", hrs=h_uv, q=Q1)
    if uv_sel or (sel is not None and "TREATED WATER" in sel):
        h_tw = tool_hrs("ret_in_hr_tw") or 3.0
        add("tw", "Treated Water Tank", area=Q1 * h_tw / H1, note=f"{h_tw:g} h @ {H1:g} m", ret=f"Treated water {h_tw:g} h", hrs=h_tw, q=Q1)
    if has("SRS", "SLUDGE RETURN"):
        h_srs = tool_hrs("ret_in_hr_srs") or 1.0
        a_srs = _f(bf.get("area_srs")) or Q1 * h_srs / H1
        add("srs", "Sludge Return Sump (SRS)", area=max(4.0, a_srs), note=hrs_note(h_srs, tool_hrs("ret_in_hr_srs")), ret=f"SRS {h_srs:g} h",
            hrs=h_srs, q=Q1, src="costing tool" if tool_hrs("ret_in_hr_srs") else "")
    if has("THICKENER"):
        add("thick", "Biological Sludge Thickener", area=max(4.0, Q1 * 1 / 4.5), H=4.5, kind="hopper", note="1 h @ 4.5 m", ret="Sludge thickener 1 h", hrs=1, q=Q1)
    dew = str(o.get("dewatering", "screw")).lower()
    if sel is not None and "BELT" in sel and "SCREW" not in sel:
        dew = "belt"
    if has("PRESS", "DEWATER"):
        if dew.startswith("screw"):
            add("dew", "Screw Press Area", L=5.5, W=4.0, H=0.0, kind="area", civil="RCC platform, filtrate drain", vol=None)
        else:
            add("dew", "Belt Press Area", area=42.0, H=0.0, kind="area", civil="RCC platform, filtrate drain", vol=None)
    if has("MBR"):
        add("mbrbuf", "MBR Buffer Tank", area=Q8 * 1 / 1.5, H=1.5, note="1 h @ 1.5 m", ret="MBR buffer 1 h", hrs=1, q=Q8)
        stacks = int(_f((cera.get("estimation") or {}).get("total_stocks")) or math.ceil(Q8 / STACK_M3H))
        trains = int(_f(cera.get("mbr_tank_qty")) or 2)
        spt = max(1, math.ceil(stacks / trains))
        cols = min(5, spt)
        rows = math.ceil(spt / cols)
        W1 = FREE_LR * 2 + STACK_L * cols + GAP * (cols - 1)
        L1 = FREE_TB * 2 + STACK_W * rows + GAP * (rows - 1)
        add("mbr", "MBR Tank", L=round(W1, 2), W=round(L1, 2), H=STACK_H + 2.3, qty=trains, note=f"{stacks} ceramic stacks, {spt}/tank ({cols} x {rows})")
        add("bw", "MBR Backwash Tank", L=2.0, W=2.0)
    if has("REVERSE OSMOSIS", " RO", "RO "):
        add("rofeed", "RO Feed Tank", area=Q8 * 6 / H1, note="6 h", ret="RO feed 6 h", hrs=6, q=Q8)
        add("roperm", "RO Permeate Tank", area=Q8 * rec * 3 / H1, note=f"3 h @ {int(rec * 100)} % recovery", ret="RO permeate 3 h", hrs=3, q=Q8 * rec)
        add("rorej", "RO Reject Tank", area=max(4.0, Q8 * (1 - rec) * 3 / H1), note="3 h", ret="RO reject 3 h", hrs=3, q=Q8 * (1 - rec))
        add("crs", "CRS Lamella Settler Tank", area=max(4.0, Q * 0.10 / 20 * 6 / H3), H=H3, kind="hopper", note="10 % x 6 h", ret="CRS lamella 6 h", hrs=6, q=Q * 0.10 / 20)
    mbr_sel, ro_sel = has("MBR"), has("REVERSE OSMOSIS", " RO", "RO ")
    filt_sel = has("ULTRA", "UF SYSTEM", "NANO", "QUARTZ", "PRESSURE SAND", "MULTI GRADE", "MGF", "ACF", "CARBON FILTER", "SOFTENER")
    if mbr_sel or ro_sel or filt_sel:              # a plant ending at the lamella settler / SRS / thickener / press has no pump room
        add("pump", "MBR / RO Pump Room" if (mbr_sel and ro_sel) else "MBR Pump Room" if mbr_sel else
            "RO / Filtration Pump Room" if ro_sel else "Filtration Pump Room", L=4.0, W=6.0, H=0.0, kind="room", civil="RCC floor, PCC pump pads", vol=None)
    add("bulk", "Chemical Bulk Storage Area", L=6.0, W=4.0, H=0.0, kind="area", civil="RCC floor, acid-proof bund (hatched)", vol=None)
    zld = bool(o.get("mee", False)) or (sel is not None and ("MEE" in sel or "EVAPOR" in sel or "ZLD" in sel))
    if zld:
        add("mee", "MEE / Evaporator Area", L=7.0, W=1.0, H=0.0, kind="mee", civil="separate strip, vendor footprint (hatched)", vol=None)
    site = dict(L=_f(o.get("site_L")), W=_f(o.get("site_W"))) if _f(o.get("site_L")) and _f(o.get("site_W")) else None
    plan = dict(site=site, scheme="WTT standard block", Q=Q, H1=H1, wall=t, Q1=round(Q1, 2), Q8=round(Q8, 2), recovery=rec, bio_hours=int(bio_hrs), plant_kind="STP" if is_stp else "ETP", units=units,
                retention=list(retention.values()), options=dict(dewatering=dew, blower_room=bool(o.get("blower_room", True)), service_w=_f(o.get("service_w"), 4.0),
                             ro_reject=str(o.get("ro_reject") or "auto"), dt_orient=str(o.get("dt_orient") or "across"),
                             layout=str(o.get("layout") or "standard"), room_area=_f(o.get("room_area")),
                             underground=str(o.get("underground") or "").lower() in ("1", "true", "yes", "on"),
                             country=str(o.get("country") or "").strip(), rev=str(o.get("rev") or "").strip()),
                systems=sel.split(" | ") if sel else [])
    # cooling towers (user's Prombt-4, 2026-11-16): one entry per cooling tower system of the proposal (CT-I, CT-II),
    # each with its tower qty and model capacity from the costing tool; Civil option ct_qty overrides the qty
    cts_ = []
    if sel is not None:
        n_ct = sum(1 for s_ in sel.split(" | ") if "COOLING" in s_)
        srs_ = [sr for sr in ((go.get("systemResults") or []) if proposal else []) if "COOLING" in str(sr.get("system") or "").upper()]
        for i in range(n_ct):
            row = ((srs_[i].get("data") or [{}])[0] if i < len(srs_) else {}) or {}
            cap = _f((re.findall(r"(\d+)", str(row.get("model") or "")) or [0])[-1]) or Q
            qty = int(_f(o.get("ct_qty")) or _f(row.get("qty")) or 1)
            cts_.append(dict(qty=max(1, qty), cap=cap))
    elif o.get("ct_qty"):
        cts_.append(dict(qty=int(_f(o.get("ct_qty"))), cap=Q))
    plan["cooling_towers"] = cts_
    if proposal:
        plan["proposal"] = dict(id=proposal.get("proposal_id") or proposal.get("proposal_no"), customer=proposal.get("customer"),
                                project=proposal.get("project") or proposal.get("project_name"), plant_type=proposal.get("plant_type") or flow_fields.get("plant-type"),
                                flow_m3d=Q, revision=proposal.get("revision"), country=proposal.get("country") or "")
    return plan


def plan_from_proposal(p, opts=None):
    d = p.get("draft") or {}
    if isinstance(d, str):
        d = json.loads(d)
    fields = d.get("fields") or {}
    Q = _f(fields.get("flow"), 0.0) or 700.0
    o = dict(opts or {})
    cts = d.get("ctsFlowSources") if isinstance(d.get("ctsFlowSources"), dict) else {}
    ro = (cts or {}).get("ro") or {}
    rec = ((ro.get("pdfData") or {}) if isinstance(ro, dict) else {}).get("recovery")
    if rec and not o.get("recovery"):
        o["recovery"] = _f(rec, 97.0)
    plan = std_sizes(Q, 8.0, o, p)
    return layout_block(plan)


# --------------------------------------------------------------------------------------- block layout
def U_daf_L(plan):
    """width the DAF (with its access slab) takes from the lifting sump's label area"""
    u = next((u for u in plan["units"] if u["key"] == "daf" and u.get("rects")), None)
    if not u:
        return 0.0
    return (u["access"][2] - u["access"][0]) if u.get("access") else u["rects"][0]["w"] + 0.3


def _roman(n):
    return ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")[n - 1] if 1 <= n <= 10 else str(n)


def cell_area(r):
    return r["w"] * r["h"] - sum(a * b for a, b in (r.get("notches") or {}).values())


def rect_name(u, k):
    r = u["rects"][k]
    return r.get("nm") or u["name"] + (f" - {k + 1}" if len(u["rects"]) > 1 else "")


def layout_block(plan):
    """Place every present unit inside one rectangular block with common walls of thickness t (clear sizes).
    Coordinates: x right, y up, (0,0) = outer bottom-left corner of the block.

    Columns from the left (designer's arrangement, PUJA SPINTEX review 2026-10-28):
    1. lifting sump on top with the screener channel and the DAF nested inside it, equalization below;
    2. biological tanks, Bio-II on top of Bio-I; the distribution tank at the left middle, cut into the
       bottom-left corner of Bio-II and the top-left corner of Bio-I (a lamella feed tank the same way at the
       right middle); one biological tank (up to 500 KLD): DT in its bottom-left corner next to the
       equalization tank, lamella feed tank in the diagonally opposite top-right corner next to the lamella
       settler; the denitrification (anoxic) tank (16 h ETP / 9 h STP) is its own full-height column between
       the equalization tank and the biological tanks (2026-11-04; dnt_place="bio" = the old band next to the DT);
    3. lamella settler / SRS / CRS when the proposal has them;
    4. pump room in the top-right corner of Bio-II, MBR tanks I..n below it, MBR buffer centred on the
       Bio-I/II common wall, then sludge thickener, screw / belt press and chemical bulk storage;
       MBR followed by RO: columns A / B before it instead (see below) and column 4 keeps the sludge units;
    5. RO feed (+ MBR backwash), permeate + reject when RO is selected without MBR;
    6. service / future expansion area at the right end (it also takes the space under the RO tanks).
    A cell rect may carry `notches` {corner: [w, h]} (corners bl / br / tr / tl) for the tanks cut into it,
    `nm` (its own name, e.g. "Biological Tank - II") and `lab` [x, y, w, h] (where its label goes)."""
    t = plan["wall"]
    opts = plan.get("options") or {}
    plan["units"] = [u for u in plan["units"] if u["key"] != "svc" and not u["key"].startswith("open")]   # re-derived below
    for u in plan["units"]:
        u.pop("rects", None)
        u.pop("nested", None)
        if "note0" in u:
            u["note"] = u["note0"]
    # retention note 5 from the units' hours (the UI may have edited them after std_sizes)
    rl = [f"{u['ret_name']} {float(u['hrs']):g} h" for u in plan["units"] if u.get("ret_name") and u.get("hrs")]
    if rl:
        plan["retention"] = rl
    if (plan.get("proposal") or {}) is not None and opts.get("country"):
        plan.setdefault("proposal", {})["country"] = opts["country"]
    if str(opts.get("layout")) == "compact":
        return layout_compact(plan)
    U = {u["key"]: u for u in plan["units"]}
    g = U.get

    def annotate(u, txt):
        base = u.setdefault("note0", u.get("note") or "")
        u["note"] = (base + "; " if base else "") + txt

    def put(key, x, y, w, h, **kw):
        r = dict(x=round(x, 3), y=round(y, 3), w=round(w, 3), h=round(h, 3), **kw)
        U[key].setdefault("rects", []).append(r)
        return r

    def need(items):
        return sum(h for _, h in items) + t * max(0, len(items) - 1)

    def spread(items, spare):
        """Spare height of a stack goes to its rooms / open areas (tanks keep their volume), else to the last item."""
        if not items or spare <= 1e-6:
            return items
        idx = [i for i, (k, _) in enumerate(items) if U[k]["kind"] in ("room", "area")] or [len(items) - 1]
        return [(k, h + (spare / len(idx) if i in idx else 0.0)) for i, (k, h) in enumerate(items)]
    # ---------------- column 1: lifting sump (screener channel + DAF inside it), equalization fills below
    scr, lift, daf, nt, eqt = g("screener"), g("lift"), g("daf"), g("nt"), g("eqt")
    scr_in = bool(scr and lift)
    scr_h = scr["W"] if scr else 0.0
    daf_n = int(daf.get("qty") or 1) if daf else 0
    if daf:                                          # L / W are written back from the drawn (standing) rect, so a
        daf["L"], daf["W"] = max(daf["L"], daf["W"]), min(daf["L"], daf["W"])   # second pass must not swap them
    # DAF tank(s) STAND lengthwise in the sump's bottom-right corner, outlet end on the bottom wall (shared with the
    # equalization tank, which the DAF outlet feeds), side by side against the right wall, on a slab strip down the
    # right side of the sump from the bottom wall to the top wall (user confirmed 2026-11-12)
    daf_oL = daf["L"] + 2 * DAF_WALL if daf else 0.0                       # outside size = inside + shell both sides
    daf_oW = daf["W"] + 2 * DAF_WALL if daf else 0.0
    daf_blk = daf_n * daf_oW + (daf_n - 1) * DAF_SEP + DAF_GAP if daf else 0.0   # DAF row across the corner
    w1 = max((scr["L"] + 0.5) if scr else 0.0, math.sqrt(eqt["area"] / 1.6) if eqt else 0.0, math.sqrt(lift["area"] / 1.2) if lift else 0.0, 3.0,
             (daf_blk + DAF_ACCESS + LS_OPEN_W) if daf and lift else 0.0)   # + access walk + open sump strip at the left

    if not (scr or lift or nt or eqt):
        w1 = 0.0                                     # no inlet units: no empty column at the left

    def col1(w1):
        cut1 = (scr["L"] + t) * (scr_h + t) if scr_in else 0.0             # screener channel + its partition wall
        cut1 += daf_blk * daf_oL if daf else 0.0                            # DAF tanks inside: sump keeps its volume
        lift_h = max((lift["area"] + cut1) / w1, ((daf_oL + DAF_ACCESS) if daf else 0.6) + (scr_h + t if scr_in else 0.3)) if lift else 0.0
        nt_h = max(1.5, nt["area"] / w1) if nt else 0.0
        return lift_h, nt_h, (scr_h + t if scr and not scr_in else 0.0) + (lift_h + t if lift else 0.0) + (nt_h + t if nt else 0.0)
    lift_h, nt_h, fixed1 = col1(w1)
    # ---------------- column 3: lamella settler / SRS / CRS
    lam, srs, crs = g("lam"), g("srs"), g("crs")
    # filtration-only plant (MBR + RO, no inlet / biological / lamella train): the CRS lamella settler goes under the
    # filtration pump room, right of the chemical bulk storage, and the MBR buffer / RO tanks keep an average shape
    # at their calculated areas instead of being stretched to a block height (user 2026-11-04)
    filt_plant = bool(g("rofeed") or g("mbr")) and not any(
        g(k) for k in ("screener", "lift", "nt", "eqt", "bio", "dt", "anox", "lft", "lam", "srs"))
    filt_only = filt_plant and bool(g("mbr") and g("mbrbuf") and g("rofeed"))     # MBR + RO (columns A / B)
    filt_ro = filt_plant and not filt_only                                        # RO / filtration without MBR
    crs_band = crs if filt_plant else None
    # filtration-only block: open areas left beside / under the RO tanks and the CRS settler go to those tanks (user
    # 2026-11-04, TEXTILES MONT BLANC: "remove the open area, match that area to the MBR buffer, RO tanks and CRS");
    # Civil option fill_open = "no" keeps them as open areas with every tank at its calculated area
    fill_open = filt_plant and str(opts.get("fill_open", "yes")).lower() not in ("no", "0", "false", "off")
    if filt_plant:
        crs = None
    crs_w = max(2.0, math.sqrt(crs_band["area"])) if crs_band else 0.0           # RO-only: beside the chemical store
    crs_h = crs_band["area"] / crs_w if crs_band else 0.0
    w3 = max(math.sqrt(lam["area"] / 2.0) if lam else 0.0, math.sqrt(srs["area"] / 2.5) if srs else 0.0, 2.0 if crs else 0.0, 4.0 if lam else 0.0)
    # narrowest column 3: lamella settler 2.5 m wide and no slimmer than 8 : 1, SRS / CRS 2 m (user 2026-11-04: free space
    # after the lamella settler is taken up by re-shaping the settler, SRS and CRS - never by a bigger area)
    w3_floor = max(LAM_MIN_W if lam else 2.0, math.sqrt(lam["area"] / 8.0) if lam else 0.0)

    def size_col3(w3):
        """stack of column 3 for a width: the SRS is a compact tank, not a strip across the column (user 2026-11-03:
        "reduce the length of the sludge return sump"): with a CRS settler the two share one band side by side
        while the column is wide (>= 6 m), stacked one under the other in a narrow column; alone the SRS keeps a
        2 : 1 shape at most and the rest of its band is the SRS pump platform (slab)"""
        band3 = None
        if srs and crs and w3 >= 6.0:
            h_b = max(2.0, (srs["area"] + crs["area"]) / max(w3 - t, 1.0))
            stack3 = ([("lam", lam["area"] / w3)] if lam else []) + [("srs", h_b)]
            band3 = "pair"
        elif srs and not crs and w3 > math.sqrt(srs["area"] * 2.0) + 1.5 + t:
            w_s = max(2.0, math.sqrt(srs["area"] * 2.0))
            stack3 = ([("lam", lam["area"] / w3)] if lam else []) + [("srs", max(1.5, srs["area"] / w_s))]
            band3 = "platform"
        else:
            stack3 = [(k, max(m_, U[k]["area"] / w3)) for k, m_ in (("lam", 0.0), ("srs", 1.5), ("crs", 1.5)) if dict(lam=lam, srs=srs, crs=crs)[k]]   # min 1.5 m: SRS / CRS keep their area
        return stack3, band3, need(stack3)
    stack3, band3, col3_h = size_col3(w3)

    def fill_col3(Hb):
        """narrow column 3 until the lamella settler + SRS / CRS fill the block height at their calculated areas
        (user 2026-11-03: "increase the length of the lamella settler, adjust length and width, not the area";
        2026-11-04: "any open area after positioning the lamella settler - adjust the lamella settler, SRS and CRS
        length and width to match the free space, not exceeding the calculated area") - down to `w3_floor`;
        only what is still spare at that width becomes the open area"""
        nonlocal w3, stack3, band3, col3_h
        if not stack3 or Hb <= col3_h + 0.05:
            return
        lo, hi = w3_floor, w3
        if size_col3(lo)[2] < Hb:                      # even the floor width leaves spare: take the floor
            w3 = lo
        else:
            for _ in range(40):                        # bisection: the narrowest width whose stack still fits
                mid_ = (lo + hi) / 2
                if size_col3(mid_)[2] <= Hb:
                    hi = mid_
                else:
                    lo = mid_
            w3 = hi
        stack3, band3, col3_h = size_col3(w3)
    plat3 = []
    # ---------------- column 4: pump room, MBR tanks, MBR buffer, thickener, dewatering, chemical store
    # (MBR followed by RO: the MBR / RO group gets its own two columns A and B with the sludge units in a band
    #  under the RO permeate / reject tanks, so column 4 is empty)
    rofeed, roperm, rorej = g("rofeed"), g("roperm"), g("rorej")
    mbr_ro = bool(g("mbr") and g("mbrbuf") and rofeed)
    mbr, mbrbuf = (None, None) if mbr_ro else (g("mbr"), g("mbrbuf"))
    MIN_H = dict(pump=3.0, mbrbuf=2.0, thick=2.0, dew=3.0, bulk=2.5)
    r_top = [k for k in ("pump",) if g(k) and not mbr_ro and not filt_ro]   # RO-only filtration: columns A / B instead
    sludge_keys = [k for k in ("thick", "dew", "bulk") if g(k)]
    r_bot = [] if (mbr_ro or filt_ro) else sludge_keys
    n_mbr = mbr["qty"] if mbr else 0
    mL, mW = (max(mbr["L"], mbr["W"]), min(mbr["L"], mbr["W"])) if mbr else (0.0, 0.0)
    mbr_row = bool(mbr) and n_mbr * mW + (n_mbr - 1) * t <= 6.5              # tanks I..n side by side, long side down
    mb_h = (mL if mbr_row else n_mbr * mW + (n_mbr - 1) * t) if mbr else 0.0
    has_r = bool(r_top or r_bot or mbr or mbrbuf)
    wr_min = max(4.0, (n_mbr * mW + (n_mbr - 1) * t) if mbr_row else mL,
                 math.sqrt(mbrbuf["area"] / 2.0) if mbrbuf else 0.0) if has_r else 0.0   # buffer no slimmer than 2 : 1
    crs_r = bool(crs_band) and filt_ro and "bulk" in r_bot          # CRS right of the chemical store, under the pump room
    if crs_r:
        wr_min = max(wr_min, crs_w + t + 2.5)

    def r_stack(wr):
        top_ = [(k, max(MIN_H[k], U[k]["area"] / wr)) for k in r_top] + ([("mbr", mb_h)] if mbr else [])
        bot_ = [(k, max(MIN_H[k], U[k]["area"] / (wr - crs_w - t), crs_h) if (crs_r and k == "bulk") else max(MIN_H[k], U[k]["area"] / wr))
                for k in r_bot]
        return top_, (max(MIN_H["mbrbuf"], mbrbuf["area"] / wr) if mbrbuf else 0.0), bot_

    def r_need(wr):
        top_, buf_h, bot_ = r_stack(wr)
        return need(top_ + ([("mbrbuf", buf_h)] if mbrbuf else []) + bot_)
    # ---------------- column 2: biological tanks with the distribution / lamella feed tanks cut into their corners
    bio, dt, lft, anox = g("bio"), g("dt"), g("lft"), g("anox")
    n_bio = bio["qty"] if bio else 0
    split = n_bio >= 2                                                       # nested tanks straddle the Bio-I/II wall
    k0 = n_bio // 2 - 1 if split else 0                                      # tank just above that wall (top = 0)
    # distribution + denitrification tanks: one band of equal width (across), side by side along the edge, DT
    # first (two bio tanks: straddling the Bio-I/II wall, overflowing into both; one tank: its bottom edge by
    # the equalization tank) - the DNT follows the DT rule (designer 2026-10-29)
    if not bio:
        dt = anox = None
    # the denitrification tank is its own full-height tank between the equalization tank and the biological tanks
    # (user 2026-11-04, with the 16 h ETP / 9 h STP retention it is too big for a corner of the bio tanks); option
    # dnt_place="bio" keeps the earlier corner band next to the DT
    dnt_col = g("anox") if str(opts.get("dnt_place") or "column") != "bio" else None
    if dnt_col:
        anox = None
    A_dt = dt["area"] if dt else 0.0
    A_dn = anox["area"] if anox else 0.0
    A_s = A_dt + A_dn
    dt_h = A_s / max(2.0, math.sqrt(A_s * 1.3)) if A_s else 0.0           # band width across the edge
    w_in = t if (dt and anox) else 0.0                                       # wall between the DT and the DNT

    def lens():
        return (A_dt / dt_h if dt else 0.0), (A_dn / dt_h if anox else 0.0)
    dt_w, dn_w = lens()
    lft_w = max(2.0, math.sqrt(lft["area"])) if (lft and bio) else 0.0
    lft_h = lft["area"] / lft_w if lft_w else 0.0

    def notch_h(h_):
        return (h_ / 2 + t / 2) if split else (h_ + t)

    def slen():                                                              # band length incl. its walls
        return (dt_w + t if dt else 0.0) + (dn_w + t if anox else 0.0)

    def cut():
        return (slen() * notch_h(dt_h) if A_s else 0.0) + ((lft_w + t) * notch_h(lft_h) if lft_w else 0.0)
    Hb_bio = 0.0
    if bio:
        hb_nat = math.sqrt((bio["area"] + cut()) / 1.2)
        Hb_bio = n_bio * hb_nat + t * (n_bio - 1)
    if mbr_ro:                                                               # column B: MBR tanks + a 3 m pump room at least
        M_ = g("mbr")
        mL_, mW_ = max(M_["L"], M_["W"]), min(M_["L"], M_["W"])
        mstack = M_["qty"] * mW_ + (M_["qty"] - 1) * t
    ro_rows_f, w4_f, ro_cells_f = [], 0.0, {}
    if filt_ro and (rofeed or roperm):
        # RO-only filtration, same arrangement as MBR + RO (user 2026-11-04): column A = RO feed / RO permeate (reject in
        # its corner) as wide as the average of the tanks at FILT_RATIO, column B = the pump room in front of them,
        # a band under both: chemical store (+ sludge units) under column A, the CRS settler under the pump room
        bw_, rr_ = (g("bw") if rofeed else None), rorej if (rorej and roperm) else None
        rw_ = max(2.0, math.sqrt(rr_["area"])) if rr_ else 0.0
        if rofeed:
            ro_cells_f["rofeed"] = (rofeed["area"] + ((bw_["L"] + t) * (bw_["W"] + t) if bw_ else 0.0), (bw_["W"] + t + 1.0) if bw_ else 2.0)
        if roperm:
            ro_cells_f["roperm"] = (roperm["area"] + ((rw_ + t) * (rr_["area"] / rw_ + t) if rr_ else 0.0), (rr_["area"] / rw_ + t + 1.0) if rr_ else 2.0)
        nat = [math.sqrt(a * FILT_RATIO) for a, _ in ro_cells_f.values()]
        w4_f = max(4.0, (bw_["L"] + t + 2.0) if bw_ else 0.0, (rw_ + t + 2.0) if rr_ else 0.0, sum(nat) / len(nat))
        ro_rows_f = [(k, max(m, a / w4_f)) for k, (a, m) in ro_cells_f.items()]
        wbB_f = 4.0 if g("pump") else 0.0
        crs_h = crs_band["area"] / (wbB_f or crs_w) if crs_band else 0.0
        band_f = (max(3.0, sum(U[k]["area"] for k in sludge_keys) / w4_f if sludge_keys else 0.0, crs_h)
                  if (sludge_keys or crs_band) else 0.0)
    Hb = max(0.0 if filt_plant else 12.0, Hb_bio, col3_h, fixed1 + (3.0 if eqt else -t), (need(ro_rows_f) + (t + band_f if band_f else 0.0)) if ro_rows_f else 0.0,
             r_need(8.0) if has_r and not filt_plant else 0.0,
             (mstack + 4 * t + 8.0 + sum(MIN_H[k] + t for k in sludge_keys)) if mbr_ro else 0.0)   # column A + sludge band
    if eqt and (Hb - fixed1) * w1 < eqt["area"]:
        w1 = eqt["area"] / max(Hb - fixed1, 3.0)
        lift_h, nt_h, fixed1 = col1(w1)
    fill_col3(Hb)
    top = t + Hb
    wd = hd = 0.0
    if dnt_col:                                       # full height at its area; never narrower than 2.5 m (rest = open area)
        wd = max(LAM_MIN_W, dnt_col["area"] / Hb)
        hd = min(Hb, dnt_col["area"] / wd)
    w2 = hb = 0.0
    mid = None
    if bio:
        avail = Hb - t * (n_bio - 1)
        hb = avail / n_bio
        lim = (hb - 1.5) * (2.0 if split else 1.0) - t                     # a nested tank leaves the bio tank usable
        if A_s and dt_h > lim:
            dt_h = max(2.0, lim)
            dt_w, dn_w = lens()
        if lft_w and lft_h > lim:
            lft_h = max(2.0, lim)
            lft_w = lft["area"] / lft_h
        w2 = (bio["area"] + cut()) / hb
        across = str(opts.get("dt_orient") or "across") == "across"
        if A_s and across:
            # DT (+ DNT) band standing ACROSS the Bio-I/II wall (user 2026-11-03: "rotate the distribution tank 90 deg
            # in its position", then "proper ratio, don't over-length"): a 1.5 : 1 tank, long side across the wall,
            # at least the 2.6 m cover-opening width along it, no deeper than the usable-depth limit
            a_lead = A_dt if dt else A_dn
            dt_h = min(max(DT_MIN_W, lim), max(DT_MIN_W, math.sqrt(a_lead * 1.5)))
            if a_lead / dt_h < DT_MIN_W:                                     # small tank: keep the opening width
                dt_h = max(2.0, a_lead / DT_MIN_W)
            dt_w, dn_w = lens()
            w2 = (bio["area"] + cut()) / hb
        elif split and A_s:                   # long narrow DT (+ DNT) band along the Bio-I/II wall: least width across it
            blower = (8.0 + t) if opts.get("blower_room", True) else 0.0
            for _ in range(4):
                # band length the natural tank width allows: lamella feed tank + walls + the 3 m clearance kept
                # by w_min below (the clearance was missing here, so the band filled the width and the tank was
                # then widened by 3 m beyond its calculated area - Sky Clothing 2026-11-03)
                L_all = w2 - (lft_w + t if lft_w else 0.0) - t - w_in - 3.0
                # keep wall room for the blower block only while the band stays within 4 m width
                L_max = L_all - blower if blower and A_s / max(L_all - blower, 0.1) <= 4.0 else L_all
                dt_h = min(max(DT_MIN_W, lim), max(DT_MIN_W, A_s / max(L_max, 2.0)))
                dt_w, dn_w = lens()
                w2 = (bio["area"] + cut()) / hb
        w_min = max(4.0, slen() + (lft_w + t if lft_w else 0.0) + 3.0)
        if w2 < w_min:
            w2 = w_min
            annotate(bio, f"widened to {w_min:.1f} m")
        if split:
            mid = top - (k0 + 1) * hb - k0 * t - t / 2
    # ---------------- columns A / B: MBR followed by RO (designer 2026-10-29)
    # A: MBR buffer turned -90 deg (tall), MBR tanks I..n stacked below it (long side across), RO feed with the
    #    MBR backwash tank cut into its bottom-right corner, RO permeate, RO reject inside the permeate's
    #    bottom-right corner (small) or below it; B: the common MBR / RO pump room, one room along the whole
    #    column, so it stands in front of the MBR tanks, RO feed, permeate and reject tanks (each shares a wall
    #    with it).  High reject volume (or ro_reject="front"): the reject tank goes below the pump room, in front
    #    of the permeate tank.
    wa = wbB = 0.0
    if ro_rows_f:
        wa, wbB = w4_f, wbB_f
    if mbr_ro:
        B_, bwU = g("mbrbuf"), g("bw")
        pa = roperm["area"] if roperm else 0.0
        ra = rorej["area"] if rorej else 0.0
        rmode = str(opts.get("ro_reject") or "auto").lower()
        if not rorej:
            rmode = "none"
        elif not roperm:
            rmode = "below"
        elif rmode not in ("inside", "below", "front"):
            rmode = "front" if ra > 0.5 * pa else ("inside" if ra <= (0.5 if filt_only else 0.3) * pa else "below")
        rej_w = max(2.0, math.sqrt(ra)) if ra else 0.0
        rej_h = ra / rej_w if rej_w else 0.0
        cells = [("rofeed", rofeed["area"] + ((bwU["L"] + t) * (bwU["W"] + t) if bwU else 0.0))]
        if roperm:
            cells.append(("roperm", pa + ((rej_w + t) * (rej_h + t) if rmode == "inside" else 0.0)))
        if rmode == "below":
            cells.append(("rorej", ra))
        h_rf = max(2.0, ra / 4.0) if rmode == "front" else 0.0          # reject below the 4 m pump room strip
        mins = dict(rofeed=(bwU["W"] + t + 1.5) if bwU else 2.0,
                    roperm=(rej_h + t + 1.5) if rmode == "inside" else (h_rf + t + 1.0) if rmode == "front" else 2.0, rorej=2.0)
        mcut = (mL_ + t) * (mstack + t)                  # MBR tanks at true size, against the pump room wall
        wbB = 4.0                                        # the pump room strip
        band_a = sum(U[k]["area"] for k in sludge_keys)
        wa = max(4.0, mL_ + t + 2.0, (bwU["L"] + t + 2.0) if bwU else 0.0, (rej_w + t + 2.0) if rmode == "inside" else 0.0,
                 (B_["area"] + mcut + sum(a for _, a in cells)) / max(Hb - t * len(cells) - (3.0 + t if sludge_keys else 0.0), 1.0))

        def a_stack(w):
            """top block (MBR buffer left of / over the MBR tanks), the RO tanks, then one band under the RO permeate /
            reject tanks across columns A and B: thickener | belt / screw press | chemical bulk storage side by side"""
            rows = [("top", max(mstack, (B_["area"] + mcut) / w))] + [(k, max(mins[k], a / w)) for k, a in cells]
            span = w + t + wbB - t * (len(sludge_keys) - 1)
            return rows, ([("band", max(3.0, band_a / span))] if sludge_keys else [])
        if filt_only:
            # average shape: column A as wide as the average of its tanks at FILT_RATIO (long : short), every tank then
            # at its calculated area; the block height follows column A plus the band, the band carries the sludge
            # units / chemical store under column A and the CRS settler under the pump room
            nat = [math.sqrt(a * FILT_RATIO) for a in [B_["area"] + mcut] + [a for _, a in cells]]
            wa = max(4.0, mL_ + t + 2.0, (bwU["L"] + t + 2.0) if bwU else 0.0, (rej_w + t + 2.0) if rmode == "inside" else 0.0,
                     sum(nat) / len(nat))                # the average of the tanks' natural widths
            if 0.0 < max(mstack, (B_["area"] + mcut) / wa) - mstack - t < MIN_STRIP:
                wa = max(wa, B_["area"] / mstack + mL_ + t)   # thin buffer arm over the MBR tanks: rectangle beside them
            a_rows = [("top", max(mstack, (B_["area"] + mcut) / wa))] + [(k, max(mins[k], a / wa)) for k, a in cells]
            crs_h = crs_band["area"] / wbB if crs_band else 0.0
            hB = max(3.0, band_a / wa if sludge_keys else 0.0, crs_h)
            band = [("band", hB)] if (sludge_keys or crs_band) else []
            Hb = need(a_rows + band)
            top = t + Hb
        else:
            while need(sum(a_stack(wa), [])) > Hb + 1e-6 and wa < 80.0:
                wa += 0.1
            if 0.0 < max(mstack, (B_["area"] + mcut) / wa) - mstack - t < MIN_STRIP:
                wa = max(wa, B_["area"] / mstack + mL_ + t)   # thin buffer arm over the MBR tanks: rectangle beside them
            a_rows, band = a_stack(wa)
            spare = Hb - need(a_rows + band)
            if band:
                band = [("band", band[0][1] + spare)]       # spare height to the band (press / chemical store widen)
            elif spare > 0.05:
                a_rows = [(k, h + spare) if k == "rofeed" else (k, h) for k, h in a_rows]
                annotate(rofeed, "enlarged to fill the column")
    # column 4 width: the narrowest that keeps the MBR buffer centred on the Bio-I/II wall, else a plain stack
    wr, seq_r = 0.0, []
    if has_r:
        if mbrbuf and mid is not None:
            for i in range(400):
                wr_ = wr_min + 0.05 * i
                top_, buf_h, bot_ = r_stack(wr_)
                room_top = top - (mid + buf_h / 2) - t
                room_bot = mid - buf_h / 2 - 2 * t
                if top_ and bot_ and need(top_) <= room_top + 1e-6 and need(bot_) <= room_bot + 1e-6:
                    wr = wr_
                    seq_r = spread(top_, room_top - need(top_)) + [("mbrbuf", buf_h)] + spread(bot_, room_bot - need(bot_))
                    break
        if not seq_r:
            wr = wr_min
            if r_need(wr) > Hb:
                lo, hi = wr_min, 60.0
                for _ in range(60):
                    m_ = (lo + hi) / 2
                    lo, hi = (lo, m_) if r_need(m_) <= Hb else (m_, hi)
                wr = hi
            top_, buf_h, bot_ = r_stack(wr)
            items = top_ + ([("mbrbuf", buf_h)] if mbrbuf else []) + bot_
            seq_r = spread(items, Hb - need(items))
    # ---------------- column 5: RO feed (+ MBR backwash beside it), permeate + reject (RO without MBR)
    bw = g("bw") if rofeed else None
    rorej_w = max(2.0, math.sqrt(rorej["area"])) if (rorej and roperm) else 0.0
    w4, ro_rows = 0.0, []
    if ro_rows_f:
        pass                                             # RO-only filtration: the RO tanks are in column A
    elif (rofeed or roperm) and not mbr_ro:
        w4 = max(6.0, math.sqrt(rofeed["area"] * 1.3) if rofeed else 0.0, math.sqrt(roperm["area"] * 1.6) if roperm else 0.0,
                 (bw["L"] + t + 2.0) if bw else 0.0, (rorej_w + t + 2.0) if rorej_w else 0.0)

        def ro_stack(w):
            rows = []
            if rofeed:
                rows.append(("rofeed", max(rofeed["area"] / (w - (bw["L"] + t if bw else 0.0)), bw["W"] if bw else 0.0)))
            if roperm:
                rows.append(("roperm", max(roperm["area"] / (w - (rorej_w + t if rorej_w else 0.0)), rorej["area"] / rorej_w if rorej_w else 0.0)))
            return rows
        while need(ro_stack(w4)) > Hb and w4 < 60.0:
            w4 += 0.25
        ro_rows = ro_stack(w4)
        if Hb - need(ro_rows) - t < 2.0:                                     # no useful space under them: the last row fills
            ro_rows = ro_rows[:-1] + [(ro_rows[-1][0], ro_rows[-1][1] + Hb - need(ro_rows))]
    # ---------------- column 6: service / future expansion strip at the right end
    svc_w = max(0.0, _f(opts.get("service_w"), 4.0))
    cols = dict(c1=w1, cd=wd, c2=w2, c3=w3 if stack3 else 0.0, ca=wa, cb=wbB, c4=wr, c5=w4, c6=svc_w)
    xs, x = {}, t
    for k, w in cols.items():
        xs[k] = x
        if w > 0:
            x += w + t
    Wb = x
    x1, x2, x3, xa, xb, x4, x5, x6 = (xs[k] for k in ("c1", "c2", "c3", "ca", "cb", "c4", "c5", "c6"))
    # denitrification column (between the equalization tank and the biological tanks)
    if dnt_col:
        xd = xs["cd"]
        put("anox", xd, top - hd, wd, hd)
        spare_d = Hb - hd - t
        if spare_d >= 0.3:
            plan["units"].append(dict(key="open_dnt", name="Open Area", kind="area", L=round(wd, 2), W=round(spare_d, 2), H=0.0, qty=1,
                                      area=round(wd * spare_d, 1), civil="open ground inside the block, PCC flooring",
                                      note="spare column height beside the denitrification tank (no tank)", vol=None,
                                      rects=[dict(x=round(xd, 3), y=round(t, 3), w=round(wd, 3), h=round(spare_d, 3))]))
            U["open_dnt"] = plan["units"][-1]
    # column 1
    y = top
    if scr and not scr_in:
        put("screener", x1, y - scr_h, scr["L"], scr_h)
        y -= scr_h + t
    if lift:
        if not (nt or eqt):
            lift_h = y - t
        scr_L = scr["L"] if scr else 0.0
        if scr_in and w1 - (scr_L + t) < SCR_MIN_GAP:     # no sliver of slab beside the channel (user 2026-11-11):
            scr_L = w1                                    # under 1 m left -> the channel runs to the sump wall
        if scr_in and scr_L >= w1 - 1e-6:                 # full width: its partition wall is a cross wall of the sump
            put("lift", x1, y - lift_h, w1, lift_h - scr_h - t)
            put("screener", x1, y - scr_h, w1, scr_h)
        else:
            put("lift", x1, y - lift_h, w1, lift_h, **(dict(notches={"tl": [round(scr_L + t, 3), round(scr_h + t, 3)]}) if scr_in else {}))
            if scr_in:                                   # channel in the sump's top-left (inlet) corner, RCC partition wall t
                put("screener", x1, y - scr_h, scr_L, scr_h)
        if scr_in and scr_L != scr["L"]:
            U["screener"]["note"] = "trench %s x %.1f m (to the sump wall)" % (scr["W"], scr_L)
        daf_top = y - lift_h
        if daf:                                          # full-size DAF tank(s) standing in the bottom-right corner:
            daf_L, daf_W = daf_oL, daf_oW                # outside size; inlet at the top, outlet end on the bottom (EQT) wall
            ybot = y - lift_h
            for i in range(daf_n):
                put("daf", x1 + w1 - DAF_GAP - (i + 1) * daf_W - i * DAF_SEP, ybot, daf_W, daf_L)
            daf["nested"] = "lift"
            ax0 = x1 + w1 - daf_blk - DAF_ACCESS           # slab strip: DAF row + 1.2 m walk in front, bottom wall to
            ay1 = y + t                                   # the outer face of the top wall,
            if scr_in and x1 + scr_L > ax0:               # or to the screener partition when the channel runs over it
                ay1 = y - scr_h - t / 2
            ay1 = min(ay1, ybot + daf_L + DAF_ACCESS)     # 1.5 m beyond the DAF's inlet end, not up the whole sump
            daf["access"] = [round(ax0, 3), round(ybot, 3), round(x1 + w1, 3), round(ay1, 3)]   # stops at the sump face:
            # it is lower than the biological walkway, which takes the whole common wall (user 2026-11-12); the EQT walkway
                                                                                    # takes the whole common wall below it
            daf_top = ybot + daf_L
        # labels: the screener's in the strip of sump under its partition, the sump's in the open strip left of the slab
        lab_top = y - (scr_h + t if scr_in else 0.0)
        if scr_in and lab_top - 1.4 - daf_top >= 2.0:
            U["screener"]["rects"][0]["lab"] = [round(x1, 3), round(lab_top - 1.4, 3), round(w1, 3), 1.4]
            lab_top -= 1.4
        if daf:
            U["lift"]["rects"][0]["lab"] = [round(x1, 3), round(y - lift_h, 3), round(max(1.0, ax0 - x1), 3),
                                            round(lab_top - (y - lift_h), 3)]
        y -= lift_h + t
    if nt:
        if not eqt:
            nt_h = y - t
        put("nt", x1, y - nt_h, w1, nt_h)
        y -= nt_h + t
    if eqt:
        put("eqt", x1, t, w1, y - t)
    # column 2
    if bio:
        y = top
        bio_top = y
        for i in range(n_bio):
            nch = {}
            if i == k0:                                                      # above the common wall (or the only tank)
                if A_s:
                    nch["bl"] = [round(slen(), 3), round(notch_h(dt_h), 3)]
                if lft_w:                                                    # single tank: diagonally opposite the DT,
                    nch["br" if split else "tr"] = [round(lft_w + t, 3), round(notch_h(lft_h), 3)]   # by the lamella settler
            elif split and i == k0 + 1:
                if A_s:
                    nch["tl"] = [round(slen(), 3), round(notch_h(dt_h), 3)]
                if lft_w:
                    nch["tr"] = [round(lft_w + t, 3), round(notch_h(lft_h), 3)]
            r = put("bio", x2, y - hb, w2, hb, **(dict(notches=nch) if nch else {}))
            if n_bio > 1:
                r["nm"] = f"{bio['name']} - {_roman(n_bio - i)}"
            y -= hb + t
        y_band = (mid - dt_h / 2) if split else t
        if anox:                                                         # denitrification tank next to the DT, same band
            put("anox", x2 + (dt_w + t if dt else 0.0), y_band, dn_w, dt_h)
        if dt:
            r = put("dt", x2, y_band, dt_w, dt_h)
            if dt_w / 2 - DT_OPENING / 2 - 0.1 >= 3.0 and dt_w > dt_h:         # long DT: label left of the cover opening
                r["lab"] = [r["x"], r["y"], round(dt_w / 2 - DT_OPENING / 2 - 0.1, 3), r["h"]]
            elif dt_h / 2 - DT_OPENING / 2 - 0.1 >= 1.5:                       # label above the 1.84 m cover opening
                r["lab"] = [r["x"], round(r["y"] + dt_h / 2 + DT_OPENING / 2 + 0.1, 3), r["w"], round(dt_h / 2 - DT_OPENING / 2 - 0.1, 3)]
        if lft_w:
            put("lft", x2 + w2 - lft_w, (mid - lft_h / 2) if split else bio_top - lft_h, lft_w, lft_h)
    # column 3
    if stack3:
        spare = Hb - col3_h
        # fill_col3 has already re-shaped the tanks into the column; height still spare at the narrowest width is an
        # open area under the lamella settler, never a bigger tank (user 2026-11-03 / 11-04: tanks never exceed
        # their calculated area); a sliver under 0.3 m is left as wall
        open3_h = spare - t if spare - t >= 0.3 else 0.0
        y = top
        for n_, (key, h) in enumerate(stack3):
            if key == "srs" and band3:
                w_s = min(w3, srs["area"] / h)                                   # SRS keeps its area at the band height
                put("srs", x3, y - h, w_s, h)
                rest = w3 - w_s - t
                if band3 == "pair":                                              # CRS at its area too; any rest = platform
                    w_c = min(rest, crs["area"] / h)
                    put("crs", x3 + w_s + t, y - h, w_c, h)
                    rest -= w_c + t
                    x_rest = x3 + w_s + t + w_c + t
                else:
                    x_rest = x3 + w_s + t
                if rest >= 1.0:
                    plat3.append(dict(kind="slab", name="SRS pump platform", x=round(x_rest, 3), y=round(y - h, 3), w=round(rest, 3), h=round(h, 3)))
            elif key in ("srs", "crs") and w3 * h > U[key]["area"] * 1.01:   # small sump at its min length: keeps its area
                w_k = U[key]["area"] / h
                put(key, x3, y - h, w_k, h)
                if w3 - w_k - t >= 1.0:
                    plat3.append(dict(kind="slab", name="SRS pump platform" if key == "srs" else "CRS platform",
                                      x=round(x3 + w_k + t, 3), y=round(y - h, 3), w=round(w3 - w_k - t, 3), h=round(h, 3)))
            else:
                put(key, x3, y - h, w3, h)
            y -= h + t
            if n_ == 0 and open3_h:                                             # open area right under the first (lamella) cell
                r_open = dict(x=round(x3, 3), y=round(y - open3_h, 3), w=round(w3, 3), h=round(open3_h, 3))
                plan["units"].append(dict(key="open3", name="Open Area", kind="area", L=round(w3, 2), W=round(open3_h, 2), H=0.0, qty=1,
                                          area=round(w3 * open3_h, 1), civil="open ground inside the block, PCC flooring", note="spare column height (no tank)",
                                          vol=None, rects=[r_open]))
                U["open3"] = plan["units"][-1]
                y -= open3_h + t
    # columns A / B (MBR followed by RO)
    if mbr_ro:
        y = top
        for k, h in a_rows:
            if k == "rofeed" and bwU:
                put("rofeed", xa, y - h, wa, h, notches={"br": [round(bwU["L"] + t, 3), round(bwU["W"] + t, 3)]})
                put("bw", xa + wa - bwU["L"], y - h, bwU["L"], bwU["W"])
            elif k == "roperm" and rmode == "inside":
                put("roperm", xa, y - h, wa, h, notches={"br": [round(rej_w + t, 3), round(rej_h + t, 3)]})
                put("rorej", xa + wa - rej_w, y - h, rej_w, rej_h)
            elif k == "top":                             # buffer (tall, left) -> MBR tanks -> pump room, left to right
                bwid = wa - mL_ - t
                if h - mstack - t >= MIN_STRIP - 1e-6:   # buffer also runs over the MBR tanks: L-shaped cell, arm >= 1.5 m
                    rb = put("mbrbuf", xa, y - h, wa, h, notches={"br": [round(mL_ + t, 3), round(mstack + t, 3)]})
                    if bwid >= 3.0:
                        rb["lab"] = [round(xa, 3), round(y - h, 3), round(bwid, 3), round(h, 3)]
                    elif h - mstack - t >= 2.0:
                        rb["lab"] = [round(xa, 3), round(y - h + mstack + t, 3), round(wa, 3), round(h - mstack - t, 3)]
                else:
                    if bwid * h > B_["area"] and bwid - B_["area"] / h < 1.0:   # a few cm over: trim, the rest stays wall
                        bwid = B_["area"] / h
                    put("mbrbuf", xa, y - h, bwid, h)
                    if bwid * h > B_["area"] * 1.05:
                        annotate(B_, "enlarged to the height of the MBR tanks")
                many = M_["qty"] > 1
                ym = y - h + mstack
                for i in range(M_["qty"]):
                    put("mbr", xa + wa - mL_, ym - mW_, mL_, mW_, **(dict(nm=f"{M_['name']} - {_roman(i + 1)}", short=f"MBR-{_roman(i + 1)}") if many else {}))
                    ym -= mW_ + t
            else:
                put(k, xa, y - h, wa, h)
            y -= h + t
        if filt_only and fill_open:                      # open area given to the tank: full row width
            for k in ("rofeed", "roperm"):
                if g(k) and U[k].get("rects"):
                    r = U[k]["rects"][0]
                    a_ = cell_area(r)
                    if a_ > U[k]["area"] * 1.02:
                        annotate(U[k], f"enlarged to {round(a_, 1)} m2 (open area given to the tank)")
        elif filt_only:                                  # tanks narrower than the column keep their area: rest = open
            for k in ("rofeed", "roperm", "rorej"):
                for r in (U[k]["rects"] if g(k) and U[k].get("rects") else [])[:1]:
                    nch = r.get("notches") or {}
                    tw = (U[k]["area"] + sum(a_ * b_ for a_, b_ in nch.values())) / r["h"]
                    if r["w"] - tw < 0.05:
                        continue
                    dx = r["w"] - tw
                    r["w"] = round(tw, 3)
                    for kk in (("bw",) if k == "rofeed" else ("rorej",) if k == "roperm" else ()):
                        for q in (U[kk].get("rects") or []) if g(kk) and nch else []:
                            q["x"] = round(q["x"] - dx, 3)     # the corner tank moves with the tank's right end
                    ox = r["x"] + tw + t
                    if dx - t < 1.0:                     # a leftover under 1 m stays wall
                        continue
                    plan["units"].append(dict(key=f"open_{k}", name="Open Area", kind="area", L=round(dx - t, 2), W=round(r["h"], 2), H=0.0, qty=1,
                                              area=round((dx - t) * r["h"], 1), civil="open ground inside the block, PCC flooring",
                                              note=f"rest of the {U[k]['name']} row (tank at its calculated area)", vol=None,
                                              rects=[dict(x=round(ox, 3), y=r["y"], w=round(dx - t, 3), h=r["h"])]))
                    U[f"open_{k}"] = plan["units"][-1]
        ybase = y + t                                    # bottom of the RO permeate / reject tanks
        yb = ybase + ((h_rf + t) if rmode == "front" else 0.0)
        put("pump", xb, yb, wbB, top - yb)               # in front of the MBR tanks and all RO tanks
        if rmode == "front":
            put("rorej", xb, ybase, wbB, h_rf)
        if band and crs_band:                            # CRS settler right under the pump room (or the reject below it)
            hB = band[0][1]
            yc = yb - t - crs_h if rmode != "front" else ybase - t - crs_h
            if fill_open:                                # the CRS takes the whole band under the pump room
                yc = y - hB
                crs_h = (yb - t if rmode != "front" else ybase - t) - yc
                if wbB * crs_h > crs_band["area"] * 1.02:
                    annotate(crs_band, f"enlarged to {round(wbB * crs_h, 1)} m2 (open area given to the tank)")
            put("crs", xb, yc, wbB, crs_h)
            if yc - t - (y - hB) >= 0.3:
                h_o = yc - t - (y - hB)
                plan["units"].append(dict(key="open_crs", name="Open Area", kind="area", L=round(wbB, 2), W=round(h_o, 2), H=0.0, qty=1,
                                          area=round(wbB * h_o, 1), civil="open ground inside the block, PCC flooring",
                                          note="spare band height under the CRS settler (no tank)", vol=None,
                                          rects=[dict(x=round(xb, 3), y=round(y - hB, 3), w=round(wbB, 3), h=round(h_o, 3))]))
                U["open_crs"] = plan["units"][-1]
        if band and sludge_keys:                         # sludge band under the RO tanks, across columns A and B
            hB = band[0][1]
            span = (wa if filt_only else wa + t + wbB) - t * (len(sludge_keys) - 1)
            rest = [k for k in sludge_keys if k != "thick"]
            widths = {}
            if "thick" in sludge_keys:                   # the thickener keeps its volume, the areas take the rest
                widths["thick"] = span if not rest else min(span - 2.0 * len(rest), max(2.0, U["thick"]["area"] / hB))
            rem = span - widths.get("thick", 0.0)
            tot = sum(U[k]["area"] for k in rest) or 1.0
            for k in rest:
                widths[k] = rem * U[k]["area"] / tot
            x_ = xa
            for k in sludge_keys:
                put(k, x_, y - hB, widths[k], hB)
                x_ += widths[k] + t
    # columns A / B for an RO-only filtration plant
    if ro_rows_f:
        y = top
        for key, h in ro_rows_f:
            corner = (g("bw") if key == "rofeed" else (rorej if (rorej and roperm) else None))
            cL, cW = ((corner["L"], corner["W"]) if key == "rofeed" else (rw_, rorej["area"] / rw_)) if corner else (0.0, 0.0)
            tw = wa if fill_open else min(wa, ro_cells_f[key][0] / h)
            put(key, xa, y - h, tw, h, **(dict(notches={"br": [round(cL + t, 3), round(cW + t, 3)]}) if corner else {}))
            if corner:
                put("bw" if key == "rofeed" else "rorej", xa + tw - cL, y - h, cL, cW)
            if fill_open and tw * h - (cL + t) * (cW + t) > U[key]["area"] * 1.02:
                annotate(U[key], f"enlarged to {round(tw * h - (cL + t) * (cW + t), 1)} m2 (open area given to the tank)")
            if wa - tw - t >= 1.0:
                plan["units"].append(dict(key=f"open_{key}", name="Open Area", kind="area", L=round(wa - tw - t, 2), W=round(h, 2), H=0.0, qty=1,
                                          area=round((wa - tw - t) * h, 1), civil="open ground inside the block, PCC flooring",
                                          note=f"rest of the {U[key]['name']} row (tank at its calculated area)", vol=None,
                                          rects=[dict(x=round(xa + tw + t, 3), y=round(y - h, 3), w=round(wa - tw - t, 3), h=round(h, 3))]))
                U[f"open_{key}"] = plan["units"][-1]
            y -= h + t
        ybase = y + t
        if wbB:
            put("pump", xb, ybase, wbB, top - ybase)                 # in front of the RO feed and permeate tanks
        if band_f:
            hB = band_f
            if sludge_keys:                                          # chemical store (+ thickener / press) under column A
                rest_w = wa - t * (len(sludge_keys) - 1)
                tot = sum(U[k]["area"] for k in sludge_keys) or 1.0
                x_ = xa
                for k in sludge_keys:
                    w_ = rest_w * U[k]["area"] / tot
                    put(k, x_, y - hB, w_, hB)
                    x_ += w_ + t
            if crs_band:                                             # CRS settler under the pump room
                cw_ = wbB or crs_w
                ch_ = hB if fill_open else crs_band["area"] / cw_
                if fill_open and cw_ * ch_ > crs_band["area"] * 1.02:
                    annotate(crs_band, f"enlarged to {round(cw_ * ch_, 1)} m2 (open area given to the tank)")
                put("crs", xb, ybase - t - ch_, cw_, ch_)
                if hB - ch_ - t >= 1.0:
                    plan["units"].append(dict(key="open_crs", name="Open Area", kind="area", L=round(cw_, 2), W=round(hB - ch_ - t, 2), H=0.0, qty=1,
                                              area=round(cw_ * (hB - ch_ - t), 1), civil="open ground inside the block, PCC flooring",
                                              note="spare band height under the CRS settler (no tank)", vol=None,
                                              rects=[dict(x=round(xb, 3), y=round(y - hB, 3), w=round(cw_, 3), h=round(hB - ch_ - t, 3))]))
                    U["open_crs"] = plan["units"][-1]
    # column 4
    y = top
    for key, h in seq_r:
        if key == "mbr":
            many = n_mbr > 1
            if mbr_row:
                tw = (wr - (n_mbr - 1) * t) / n_mbr
                for i in range(n_mbr):
                    put("mbr", x4 + i * (tw + t), y - h, tw, h, **(dict(nm=f"{mbr['name']} - {_roman(i + 1)}", short=f"MBR-{_roman(i + 1)}") if many else {}))
                wide = tw > mW + 0.05
            else:
                th_ = (h - (n_mbr - 1) * t) / n_mbr
                for i in range(n_mbr):
                    put("mbr", x4, y - (i + 1) * th_ - i * t, wr, th_, **(dict(nm=f"{mbr['name']} - {_roman(i + 1)}", short=f"MBR-{_roman(i + 1)}") if many else {}))
                wide = wr > mL + 0.05
            if wide:
                annotate(mbr, f"widened to fill the {wr:.2f} m column")
        elif key == "bulk" and crs_r:                    # chemical store, CRS settler at its right under the pump room
            put("bulk", x4, y - h, wr - crs_w - t, h)
            if fill_open and h > crs_h + 0.05:
                annotate(crs_band, f"enlarged to {round(crs_w * h, 1)} m2 (open area given to the tank)")
            put("crs", x4 + wr - crs_w, y - (h if fill_open else crs_h), crs_w, h if fill_open else crs_h)
            if not fill_open and h - crs_h - t >= 0.3:
                plan["units"].append(dict(key="open_crs", name="Open Area", kind="area", L=round(crs_w, 2), W=round(h - crs_h - t, 2), H=0.0, qty=1,
                                          area=round(crs_w * (h - crs_h - t), 1), civil="open ground inside the block, PCC flooring",
                                          note="spare height under the CRS settler (no tank)", vol=None,
                                          rects=[dict(x=round(x4 + wr - crs_w, 3), y=round(y - h, 3), w=round(crs_w, 3), h=round(h - crs_h - t, 3))]))
                U["open_crs"] = plan["units"][-1]
        else:
            put(key, x4, y - h, wr, h)
        y -= h + t
    # column 5
    y = top
    for key, h in (ro_rows if ro_rows_f else []):       # filtration: corner tanks as notches, rest of a row = open area
        corner = bw if key == "rofeed" else (rorej if rorej_w else None)
        cL, cW = ((bw["L"], bw["W"]) if key == "rofeed" else (rorej_w, rorej["area"] / rorej_w)) if corner else (0.0, 0.0)
        tw = w4 if fill_open else min(w4, ro_cells_f[key][0] / h)   # (no fill: a leftover under 1 m stays wall)
        if fill_open and tw * h - (cL + t) * (cW + t) > U[key]["area"] * 1.02:
            annotate(U[key], f"enlarged to {round(tw * h - (cL + t) * (cW + t), 1)} m2 (open area given to the tank)")
        put(key, x5, y - h, tw, h, **(dict(notches={"br": [round(cL + t, 3), round(cW + t, 3)]}) if corner else {}))
        if corner:
            put("bw" if key == "rofeed" else "rorej", x5 + tw - cL, y - h, cL, cW)
        if w4 - tw - t >= 1.0:
            plan["units"].append(dict(key=f"open_{key}", name="Open Area", kind="area", L=round(w4 - tw - t, 2), W=round(h, 2), H=0.0, qty=1,
                                      area=round((w4 - tw - t) * h, 1), civil="open ground inside the block, PCC flooring",
                                      note=f"rest of the {U[key]['name']} row (tank at its calculated area)", vol=None,
                                      rects=[dict(x=round(x5 + tw + t, 3), y=round(y - h, 3), w=round(w4 - tw - t, 3), h=round(h, 3))]))
            U[f"open_{key}"] = plan["units"][-1]
        y -= h + t
    y = top
    for key, h in ([] if ro_rows_f else ro_rows):
        if key == "rofeed":
            put("rofeed", x5, y - h, w4 - (bw["L"] + t if bw else 0.0), h)
            if bw:
                put("bw", x5 + w4 - bw["L"], y - h, bw["L"], h)
        else:
            put("roperm", x5, y - h, w4 - (rorej_w + t if rorej_w else 0.0), h)
            if rorej_w:
                put("rorej", x5 + w4 - rorej_w, y - h, rorej_w, h)
        y -= h + t
    # column 6 (+ the space under the RO tanks): service / future expansion
    ro_h = need(ro_rows) if ro_rows else 0.0
    under = Hb - ro_h - t if ro_rows else 0.0
    svc_r = None
    if ro_rows and under >= 2.0:
        if svc_w > 0:
            wtot = w4 + t + svc_w
            svc_r = dict(x=x5, y=t, w=wtot, h=Hb, notches={"tl": [round(w4 + t, 3), round(ro_h + t, 3)]},
                         lab=[x6, t, svc_w, Hb] if svc_w * Hb >= wtot * under else [x5, t, wtot, under])
        else:
            svc_r = dict(x=x5, y=t, w=w4, h=under)
    elif svc_w > 0:
        svc_r = dict(x=x6, y=t, w=svc_w, h=Hb)
    if svc_r:
        svc_r = {k: (round(v, 3) if isinstance(v, float) else [round(c, 3) for c in v] if k == "lab" else v) for k, v in svc_r.items()}
        svc = dict(key="svc", name="Service / Future Expansion Area", kind="area", L=round(svc_w, 2), W=round(Hb, 2), H=0.0, qty=1,
                   area=round(cell_area(svc_r), 1), civil="open service area, PCC flooring", note="access / future equipment", vol=None,
                   rects=[svc_r])
        plan["units"].append(svc)
        U["svc"] = svc
    for u in plan["units"]:
        if u.get("rects") and u["key"] not in ("mbr", "svc"):               # MBR keeps its stack footprint, svc its strip width
            r = u["rects"][0]
            u["L"], u["W"] = r["w"], r["h"]
            if u["key"] == "daf":                                           # DAF keeps its INSIDE size (shell outside)
                u["L"], u["W"] = round(r["w"] - 2 * DAF_WALL, 3), round(r["h"] - 2 * DAF_WALL, 3)
    plan["block"] = dict(W=round(Wb, 2), H=round(Hb + 2 * t, 2), wall=t, cols=[round(v, 2) for v in cols.values() if v > 0])
    site = plan.get("site")
    if site:                                                           # client's available space: fit check (MEE strip included)
        need_L = Wb + (2.0 + 7.0 if any(u["key"] == "mee" for u in plan["units"]) else 0.0) + 2 * WALK
        need_W = Hb + 2 * t + 2 * WALK
        fits = need_L <= site["L"] and need_W <= site["W"]
        fits_rot = need_W <= site["L"] and need_L <= site["W"]
        site.update(need_L=round(need_L, 2), need_W=round(need_W, 2), fits=fits, fits_rotated=(not fits and fits_rot),
                    spare_L=round(site["L"] - need_L, 2), spare_W=round(site["W"] - need_W, 2),
                    msg=("fits" if fits else ("fits if the block is rotated 90°" if fits_rot else
                         f"exceeds site by {max(0, need_L - site['L']):.1f} m (L) / {max(0, need_W - site['W']):.1f} m (W)")))
    # MEE strip: separate, to the right of the block
    mee = g("mee")
    if mee:
        mee_w = mee["L"]
        mee["rects"] = [dict(x=round(Wb + 2.0, 3), y=0.0, w=mee_w, h=round(Hb + 2 * t, 3))]
        mee["L"], mee["W"] = mee_w, round(Hb + 2 * t, 2)
        mee["area"] = round(mee_w * (Hb + 2 * t), 1)
    # overlays: blower + electrical block across the Bio-I/II common wall (right of the DT), walkways, DT cover, filtration room
    overlays = list(plat3)
    # blower + panel rooms always stand on the biological tank (user 2026-11-14): two tanks - across their common
    # centre wall beside the DT band (as before, narrowed to the free length); one tank - along its DT-side wall,
    # right beside the distribution tank, the panel room at the DT end
    if opts.get("blower_room", True) and bio and not split and n_bio == 1:
        # beside the DT (bottom-left corner of the tank): along the bottom wall right of it, or along the left (EQ
        # side) wall above it - whichever side leaves the longer block; the panel room at the DT end
        lft_bottom = 0.0
        xA0 = x2 + (slen() + 0.2 if A_s else 0.2)
        dA = min(7.0, hb - 3.0)
        LA = min(17.5, x2 + w2 - 0.2 - xA0)
        yB0 = t + (notch_h(dt_h) + 0.2 if A_s else 0.2)
        dB = min(7.0, w2 - 1.5 - ((lft_w + t) if lft_w else 0.0))
        LB = min(17.5, t + hb - 0.2 - yB0)
        r = bio["rects"][0]
        if dA >= 4.0 and LA >= 7.0 and (LA >= LB or dB < 4.0):
            overlays.append(dict(kind="room", name="Electrical Panel Room", x=xA0, y=t + 0.2, w=3.5, h=dA))
            overlays.append(dict(kind="room", name="Blower Room", x=xA0 + 3.5, y=t + 0.2, w=LA - 3.5, h=dA))
            if r["h"] - dA >= 4.0:                                           # bio label clear of the block
                r["lab"] = [r["x"], round(t + 0.2 + dA, 3), r["w"], round(r["y"] + r["h"] - t - 0.2 - dA, 3)]
        elif dB >= 4.0 and LB >= 7.0:
            overlays.append(dict(kind="room", name="Electrical Panel Room", x=x2 + 0.2, y=yB0, w=dB, h=3.5))
            overlays.append(dict(kind="room", name="Blower Room", x=x2 + 0.2, y=yB0 + 3.5, w=dB, h=LB - 3.5))
            if r["w"] - dB - 0.2 >= 3.0:
                r["lab"] = [round(x2 + 0.2 + dB, 3), r["y"], round(r["w"] - dB - 0.2, 3), r["h"]]
    if opts.get("blower_room", True) and split:
        sx0, sx1 = x2 + slen(), x2 + w2 - (lft_w + t if lft_w else 0.0)
        br_w, br_L = min(7.0, sx1 - sx0 - 0.4), min(17.5, 2 * hb + t - 2.0)  # 7 x 17.5 block turned 90 deg (designer, 2026-10-28),
        if br_w >= 4.0 and br_L >= 9.0:                                      # narrowed to the free length; long side across the wall
            cx, y0b = (sx0 + sx1) / 2, mid - br_L / 2
            overlays.append(dict(kind="room", name="Blower Room", x=cx - br_w / 2, y=y0b + 3.5, w=br_w, h=br_L - 3.5))
            overlays.append(dict(kind="room", name="Electrical Panel Room", x=cx - br_w / 2, y=y0b, w=br_w, h=3.5))
            side = min(WALK, (sx1 - sx0 - br_w) / 2 - 0.2)                   # slab strips left and right of the block
            if side >= 0.6:
                for xs_ in (cx - br_w / 2 - side, cx + br_w / 2):
                    overlays.append(dict(kind="slab", name="Blower room side slab", x=xs_, y=y0b, w=side, h=br_L))
            for i, r in enumerate(bio["rects"]):                             # bio labels clear of the block
                if i == k0 and r["y"] + r["h"] - (y0b + br_L) >= 4.0:
                    r["lab"] = [r["x"], round(y0b + br_L, 3), r["w"], round(r["y"] + r["h"] - y0b - br_L, 3)]
                elif i == k0 + 1 and y0b - r["y"] >= 4.0:
                    r["lab"] = [r["x"], r["y"], r["w"], round(y0b - r["y"], 3)]
        # 1.2 m walkway slabs front and back of the block, around the biological pair (not the shared EQT side)
        overlays.append(dict(kind="walk", name="walkway", x=x2, y=t - WALK, w=w2, h=WALK))
        overlays.append(dict(kind="walk", name="walkway", x=x2, y=top, w=w2, h=WALK))
    if dt and dt.get("rects"):
        r = dt["rects"][0]
        overlays.append(dict(kind="cover", name="Distribution tank cover slab (1.84 x 1.84 opening)", x=r["x"], y=r["y"], w=r["w"], h=r["h"]))
    ro_rects = [u["rects"][0] for k in ("rofeed", "roperm", "rorej", "pump") if (u := g(k)) and u.get("rects")]
    if rofeed and rofeed.get("rects"):
        fx0, fy0 = min(r["x"] for r in ro_rects), min(r["y"] for r in ro_rects)
        fx1, fy1 = max(r["x"] + r["w"] for r in ro_rects), max(r["y"] + r["h"] for r in ro_rects)
        if mbr_ro:                                                     # slab stops under the MBR buffer / MBR tanks
            fy1 = min(r["y"] + r["h"] for r in ro_rects if r is rofeed["rects"][0] or r is U["pump"]["rects"][0])
        overlays.append(dict(kind="room", name="Filtration Room (over RO tanks + pump room)", x=fx0, y=fy0, w=fx1 - fx0, h=fy1 - fy0))
        pr_ = U["pump"]["rects"][0] if U.get("pump") and U["pump"].get("rects") else None
        if pr_ and pr_["y"] + pr_["h"] > fy1 + 0.3:                      # rest of the MBR pump room: closed by a slab
            # out to the outer faces of the pump room walls (left, right, top), down to the filtration room's brick
            # wall on the RCC wall above the RO feed tank (user's mark-up 2026-11-14)
            overlays.append(dict(kind="slab", name="MBR pump room slab (MBR access)", x=round(pr_["x"] - t, 3), y=round(fy1 + t, 3),
                                 w=round(pr_["w"] + 2 * t, 3), h=round(pr_["y"] + pr_["h"] - fy1, 3)))
    overlays += ct_overlays(plan, g, t)
    plan["overlays"] = overlays
    # schedule numbering: 01, 02, ... with a/b for multiple identical tanks
    n = 0
    for u in plan["units"]:
        if not u.get("rects"):
            u["sno"] = ""
            continue
        n += 1
        u["no"] = n
        u["sno"] = f"{n:02d}"
        u["snos"] = [f"{n:02d}{chr(97 + k)}" for k in range(len(u["rects"]))] if len(u["rects"]) > 1 else [u["sno"]]
    plan["units"] = [u for u in plan["units"] if u.get("rects")]
    return plan


CT_PIL = 0.30          # m square cooling tower mounting pillar
CT_GAP, CT_BRICK = 0.30, 0.15   # CT-I: brick wall 150 mm, 300 mm clear from the pillars (user's Prombt-4, 2026-11-16)


def ct_overlays(plan, g, t):
    """Cooling tower mounting pillars (user's Prombt-4, 2026-11-16): 2 x (qty + 1) pillars 0.3 m - qty 1: 4,
    2: 6, 3: 8; clear between pillars 1.84 across x 1.72 along each tower (capacity up to 750 KLD: 1.24 x 1.24).
    CT-II (or the only tower) stands on the distribution / denitrification tank, pillars only; CT-I (when the
    proposal has two cooling tower systems) on the equalization tank next to the DAF, pillars inside a 150 mm brick
    wall 300 mm clear of them."""
    cts = plan.get("cooling_towers") or []
    if not cts:
        return []
    out = []

    def group(ct):
        A, B = (1.24, 1.24) if ct["cap"] <= 750 else (1.84, 1.72)
        n = int(ct["qty"])
        return A, B, n, 2 * CT_PIL + A, (n + 1) * CT_PIL + n * B          # across, along

    def put(ct, name, cx, cy, vert, brick):
        A, B, n, wa, la = group(ct)
        w, h = (wa, la) if vert else (la, wa)
        out.append(dict(kind="ct", name=name, x=round(cx - w / 2, 3), y=round(cy - h / 2, 3), w=round(w, 3), h=round(h, 3),
                        n=n, vert=vert, A=A, B=B, P=CT_PIL, brick=brick, qty=n))
    host2 = g("dt") or g("anox")
    two = len(cts) >= 2
    if host2 and host2.get("rects"):
        # centred on the tank, the roof slab's 1.84 m cut-out under the tower, the tank's label beside it
        r = host2["rects"][0]
        vert = r["h"] >= r["w"]
        A, B, n, wa, la = group(cts[-1])
        cx, cy = r["x"] + r["w"] / 2, r["y"] + r["h"] / 2          # evenly at the centre of the tank (user 2026-11-16)
        if vert:                                                     # tank label in the strip above the pillar set
            lab = [r["x"], round(cy + la / 2 + 0.05, 3), r["w"], round(r["y"] + r["h"] - cy - la / 2 - 0.05, 3)]
        else:                                                        # or left of it
            lab = [r["x"], r["y"], round(cx - la / 2 - 0.05 - r["x"], 3), r["h"]]
        put(cts[-1], "Cooling Tower - II" if two else "Cooling Tower", cx, cy, vert, False)
        r["ct_open"] = [round(cx, 3), round(cy, 3)]
        if min(lab[2], lab[3]) >= 1.0:
            r["lab"] = lab
    if two:
        A, B, n, wa, la = group(cts[0])
        ring = CT_GAP + CT_BRICK
        eq = g("eqt")
        if eq and eq.get("rects"):                                   # top-right of the EQT, under the DAF in the sump
            r = eq["rects"][0]
            vert = r["h"] >= r["w"]
            w, h = ((wa, la) if vert else (la, wa))
            cx = r["x"] + r["w"] - 0.6 - ring - w / 2
            cy = r["y"] + r["h"] - 0.6 - ring - h / 2
        else:                                                        # no EQT: on the biological tank by column 1
            b = g("bio")
            r = max(b["rects"], key=lambda q: q["y"]) if b and b.get("rects") else None
            if not r:
                return out
            vert = True
            w, h = wa, la
            cx, cy = r["x"] + 0.6 + ring + w / 2, r["y"] + r["h"] - 0.6 - ring - h / 2
        put(cts[0], "Cooling Tower - I", cx, cy, vert, True)
    return out


COMPACT_ORDER = ["screener", "ogt", "lift", "nt", "eqt", "dt", "anox", "bio", "lft", "lam", "srs", "crs", "uvf", "tw",
                 "mbrbuf", "mbr", "bw", "rofeed", "roperm", "rorej", "thick", "dew", "room"]


def layout_compact(plan):
    """Compact block for a small plant in a fixed client space (Civil option layout = compact; WTT-1004 Anowara 120
    KLD STP under a factory, 2026-11-16): the tanks in process order snake through 2-4 columns of one common-wall RCC
    block that fills the client space L x W (L along y); column widths follow their tanks' areas and every tank
    grows (never shrinks, when the space allows) to fill its column. The pump room / chemical store of the standard
    block become one dry equipment room at the end of the flow (blowers, panel, UV, pumps). Without a client space
    the block is about square at the calculated areas."""
    import itertools
    t = plan["wall"]
    opts = plan.get("options") or {}
    U = {u["key"]: u for u in plan["units"]}
    uv = "uvf" in U
    room_nm = "Blower / UV / Panel Room" if uv else "Blower / Panel Room"
    plan["units"] = [u for u in plan["units"] if u["key"] not in ("pump", "bulk", "daf", "mee", "room")]
    # no blower / panel room of its own unless a room area is given (user 2026-11-16: only the input values)
    if _f(opts.get("room_area")):
        room = dict(key="room", name=room_nm, area=round(_f(opts.get("room_area")), 1), L=3.0, W=3.0, H=0.0, qty=1, kind="room",
                    civil="RCC dry room (blowers, panel, pumps" + (", UV" if uv else "") + ")", note="equipment room", vol=None)
        plan["units"].append(room)
    # every tank exactly its input retention: area = flow x hours / water depth (no minimum areas)
    for u in plan["units"]:
        if u["kind"] in ("tank", "hopper") and u.get("hrs") and u.get("q_h") and u.get("H"):
            u["area"] = round(float(u["q_h"]) * float(u["hrs"]) / float(u["H"]) / max(1, int(u.get("qty") or 1)), 2)
    U = {u["key"]: u for u in plan["units"]}
    for u in plan["units"]:
        u.pop("rects", None)
    if "eqt" in U and "nt" not in U and any("NEUTRAL" in str(x).upper() for x in plan.get("systems") or []):
        U["eqt"]["name"] = "Equalization & Neutralization Tank"   # inline neutralization in the EQ (no tank of its own)
    items = []
    for k in COMPACT_ORDER + [u["key"] for u in plan["units"] if u["key"] not in COMPACT_ORDER]:
        u = U.get(k)
        if not u or any(it["k"] == k for it in items):
            continue
        n = int(u.get("qty") or 1) if k in ("bio", "mbr") else 1
        a = float(u["area"])
        for i in range(n):
            fixed = float(u["W"]) if k == "screener" else None        # the screen channel keeps its width (height)
            items.append(dict(k=k, i=i, a=float(u["area"]), fixed=fixed, Ln=float(u["L"]) if fixed else None, kind=u["kind"]))
    site = plan.get("site")
    tot = sum(it["a"] for it in items)
    if site:
        Wx, Hy = float(site["W"]), float(site["L"])
    else:
        Wx = Hy = round(math.sqrt(tot * 1.3) + 2 * t, 2)

    MIN_H = 1.0                                    # no tank strip under 1 m (small tanks keep a workable shape)
    ex_ = compact_exact(items, Wx, Hy, t, MIN_H) if site else None

    if ex_:
        ws, s_min, plan["free"] = ex_["ws"], 1.0, ex_["free"]
        for it, r in ex_["rects"]:
            u = U[it["k"]]
            if u["key"] == "bio" and int(u.get("qty") or 1) > 1:
                r["nm"] = f"{u['name']} - {_roman(it['i'] + 1)}"
            u.setdefault("rects", []).append(r)
    else:
        plan["free"] = []
        def col_h(p, w, Hin):
            """heights of a column's tanks filling Hin: fixed ones (screen channel) keep theirs, a small tank at least
            MIN_H, the rest share the height by area -> (heights, fill factor of the rest)"""
            fix = {i: it["fixed"] for i, it in enumerate(p) if it["fixed"]}
            for _ in range(len(p) + 1):
                fx = sum(fix.values()) + t * (len(p) - 1)
                var = sum(it["a"] / w for i, it in enumerate(p) if i not in fix)
                s_ = (Hin - fx) / var if var > 0 else 9.0
                low = [i for i, it in enumerate(p) if i not in fix and it["a"] * s_ / w < MIN_H]
                if not low:
                    break
                for i in low:
                    fix[i] = MIN_H
            return [fix.get(i, it["a"] * s_ / w) for i, it in enumerate(p)], s_

        def evaluate(parts, Wx, Hy):
            nc = len(parts)
            Win, Hin = Wx - 2 * t - (nc - 1) * t, Hy - 2 * t
            areas = [sum(it["a"] for it in p) for p in parts]
            ws = [Win * a / sum(areas) for a in areas]
            ss, lanky = [], 0
            for p, w in zip(parts, ws):
                hs, s_ = col_h(p, w, Hin)
                ss.append(min([s_] + [h * w / it["a"] for it, h in zip(p, hs) if not it["fixed"]]))
                lanky += sum(1 for it, h in zip(p, hs) if not it["fixed"] and max(h / w, w / h) > 2.6)   # near-square tanks
            s_min = min(ss)
            slim = sum(1 for w in ws if w < 2.0)
            return s_min - 0.6 * slim - 0.25 * lanky - 0.1 * (max(ss) - s_min), ws, ss
        best = None
        n = len(items)
        for nc in range(2, min(4, n) + 1):
            for cuts in itertools.combinations(range(1, n), nc - 1):
                b = (0,) + cuts + (n,)
                parts = [items[b[j]:b[j + 1]] for j in range(nc)]
                sc, ws, ss = evaluate(parts, Wx, Hy)
                if best is None or sc > best[0] + 1e-9:
                    best = (sc, parts, ws, ss)
        _, parts, ws, ss = best
        if not site:                                   # no client space: the block just holds the tallest column
            need = max(sum(it["fixed"] or max(MIN_H, it["a"] / w) for it in p) + t * (len(p) - 1) for p, w in zip(parts, ws))
            Hy = round(need + 2 * t, 2)
            _, ws, ss = evaluate(parts, Wx, Hy)
        s_min = min(ss)
        x = t
        for c, (p, w, s_) in enumerate(zip(parts, ws, ss)):
            hs, _f_ = col_h(p, w, Hy - 2 * t)
            seq = list(zip(p, hs))
            y = Hy - t if c % 2 == 0 else t             # snake: down the first column, up the next ...
            for it, h in seq:
                y0 = y - h if c % 2 == 0 else y
                r = dict(x=round(x, 3), y=round(y0, 3), w=round(w, 3), h=round(h, 3))
                u = U[it["k"]]
                if u["key"] == "bio" and int(u.get("qty") or 1) > 1:
                    r["nm"] = f"{u['name']} - {_roman(it['i'] + 1)}"
                u.setdefault("rects", []).append(r)
                y = y0 - t if c % 2 == 0 else y0 + h + t
            x += w + t
    order = []
    for it in items:
        if it["k"] not in order:
            order.append(it["k"])
    plan["units"] = [U[k] for k in order]
    for u in plan["units"]:
        r = u["rects"][0]
        u["L"], u["W"] = r["w"], r["h"]
        if u["kind"] in ("tank", "hopper") and u.get("H"):
            got = sum(q["w"] * q["h"] - sum(a_ * b_ for a_, b_ in (q.get("notches") or {}).values()) for q in u["rects"]) * float(u["H"])
            u["vol"] = round(got, 1)
    plan["block"] = dict(W=round(Wx, 2), H=round(Hy, 2), wall=t, cols=[round(w, 2) for w in ws])
    if site:
        site.update(compact=True, fits=s_min >= 0.999, fits_rotated=False,
                    msg=("block fills the client space" if s_min >= 0.999 else
                         f"too small: tanks get {s_min * 100:.0f} % of their calculated volume"))
    plan["underground"] = bool(opts.get("underground"))
    ex = []
    fa = sum(r["w"] * r["h"] for r in plan["free"])
    if fa > 0.05:
        ex.append(f"Free space (not used by the tanks) {fa:.1f} m2, marked FREE SPACE")
    if plan["underground"]:
        ex.append("Tanks underground, below the building floor slab")
    plan["notes_extra"] = ex
    plan["overlays"] = []
    n_ = 0
    for u in plan["units"]:
        n_ += 1
        u["no"], u["sno"] = n_, f"{n_:02d}"
        u["snos"] = [f"{n_:02d}{chr(97 + k)}" for k in range(len(u["rects"]))] if len(u["rects"]) > 1 else [u["sno"]]
    return plan


def compact_exact(items, Wx, Hy, t, MIN_H=1.0, MIN_FREE=0.6):
    """Compact block at EXACTLY the input tank areas (user 2026-11-16: no extra area; the rest of the client space
    is ONE free space at one end of the block, never pockets between the tanks): the tanks fill their columns wall
    to wall (column width = its tanks' area / column height) and the unused client space is a single strip, either
    beside the last column (full height) or across the bottom (full width) - whichever keeps the tanks better
    shaped. A small sump (under MIN_H deep across its column: oil & grease trap, lamella feed, SRS) is MIN_H deep
    at its own length, set into the corner of its neighbouring tank in the column (that tank is notched around it
    and keeps its own area). None when the tanks do not fit."""
    import itertools
    Win, Hin = Wx - 2 * t, Hy - 2 * t

    def blocks(p, w):
        """column p at width w -> [(height, main item, [(small item, 'pre'|'post', length)])]"""
        small = {}
        for j, it in enumerate(p):
            if not it["fixed"] and it["a"] / w < MIN_H and it["a"] / MIN_H + t <= w - MIN_FREE:
                small[j] = it["a"] / MIN_H
        host = {}
        for j in small:                             # next big tank in the column (not a hopper), else the previous
            nxt = [k for k in range(j + 1, len(p)) if k not in small and not p[k]["fixed"] and p[k].get("kind") != "hopper"]
            prv = [k for k in range(j - 1, -1, -1) if k not in small and not p[k]["fixed"] and p[k].get("kind") != "hopper"]
            if nxt and nxt[0] == j + 1 or (nxt and not prv):
                host[j] = (nxt[0], "pre")
            elif prv and prv[0] == j - 1:
                host[j] = (prv[0], "post")
            elif nxt:
                host[j] = (nxt[0], "pre")
            elif prv:
                host[j] = (prv[0], "post")
        out = []
        for k, it in enumerate(p):
            if k in host:
                continue
            if it["fixed"]:
                out.append((it["fixed"], it, []))
                continue
            sm = [(p[j], host[j][1], small[j]) for j in sorted(host) if host[j][0] == k]
            for pos in ("pre", "post"):             # sumps at one end of the host sit side by side in its corner
                if sum(L_ + t for _, q_, L_ in sm if q_ == pos) > w - MIN_FREE:
                    return None
            a_ = it["a"] + sum((L_ + t) * (MIN_H + t) for _, _, L_ in sm)
            h = max(MIN_H, a_ / w)
            if h < len({s_[1] for s_ in sm}) * (MIN_H + t) + 0.5:       # host too shallow for its sumps
                return None
            out.append((h, it, sm))
        return out

    def col_height(p, w):
        b = blocks(p, w)
        return None if b is None else sum(h for h, _, _ in b) + t * (len(b) - 1)

    def fill_w(p, Ht):                              # column width that makes the column exactly Ht tall
        lo, hi = 0.3, Win
        ch = col_height(p, hi)
        if ch is None or ch > Ht + 1e-9:
            return None
        for _ in range(60):
            mid = (lo + hi) / 2
            ch = col_height(p, mid)
            if ch is None or ch > Ht:
                lo = mid
            else:
                hi = mid
        return hi

    def fit_blocks(p, w, Ht):
        """blocks of column p filling exactly Ht: a sump just too long to set into its host at this width leaves the
        column a little short - the largest plain tank takes the rest (no pocket in the column)"""
        b = blocks(p, w)
        gap = Ht - (sum(h for h, _, _ in b) + t * (len(b) - 1))
        if gap > 1e-4:
            cand = [j for j, (h, it, sm) in enumerate(b) if not it["fixed"] and it.get("kind") != "hopper"] or                    [j for j, (h, it, sm) in enumerate(b) if not it["fixed"]]
            if cand:
                j = max(cand, key=lambda j: b[j][0])
                b[j] = (b[j][0] + gap, b[j][1], b[j][2])
        return b, max(0.0, gap)

    def score(parts, ws, fw, fh, Ht):
        pen = 0.0
        for p, w in zip(parts, ws):
            pen += 0.4 * fit_blocks(p, w, Ht)[1] * w     # extra area
            for h, it, sm in fit_blocks(p, w, Ht)[0]:
                if it["fixed"]:
                    continue
                if not sm and it["a"] / w < MIN_H:      # sump as a 1 m strip across the column: extra area
                    pen += 0.3 * (h * w - it["a"]) + 0.5
                    continue
                asp = max(h / w, w / h)
                pen += 0.05 * (asp - 1) + (1.0 if asp > 2.6 else 0.0)
            pen += 1.0 if w < 2.0 else 0.0
        if 1e-6 < min(fw, fh) < 1.0:                # a free strip too thin to use
            pen += 0.5
        return pen

    best = None
    n = len(items)
    for nc in range(1, min(4, n) + 1):
        for cuts in itertools.combinations(range(1, n), nc - 1):
            b = (0,) + cuts + (n,)
            parts = [items[b[j]:b[j + 1]] for j in range(nc)]
            # a) free strip beside the last column, full height
            ws = [fill_w(p, Hin) for p in parts]
            if all(w is not None for w in ws):
                used = sum(ws) + t * (nc - 1)
                fw = Win - used - t
                if used <= Win + 1e-6 and (fw >= MIN_FREE or Win - used < 1e-3):
                    fw = max(0.0, fw)
                    sc = score(parts, ws, fw, Hin, Hin)
                    if best is None or sc < best[0] - 1e-9:
                        best = (sc, parts, ws, Hin, "side")

            # b) free strip across the bottom, full width: the column height that fills the width
            def tot_w(Ht):
                ws_ = [fill_w(p, Ht) for p in parts]
                return None if any(w is None for w in ws_) else sum(ws_) + t * (nc - 1)
            tw_hi = tot_w(Hin)
            if tw_hi is None or tw_hi > Win:
                continue
            lo, hi = 0.5, Hin
            for _ in range(50):                     # total width falls as the columns get taller
                mid = (lo + hi) / 2
                tw_ = tot_w(mid)
                if tw_ is None or tw_ > Win:
                    lo = mid
                else:
                    hi = mid
            Ht = hi
            ws = [fill_w(p, Ht) for p in parts]
            fh = Hin - Ht - t
            if fh >= MIN_FREE and all(w is not None for w in ws):
                sc = score(parts, ws, Win, fh, Ht)
                if best is None or sc < best[0] - 1e-9:
                    best = (sc, parts, ws, Ht, "end")
    if not best:
        return None
    _, parts, ws, Ht, mode = best
    rects, free = [], []
    x = t
    y_top = Hy - t
    y_bot = y_top - Ht
    for c, (p, w) in enumerate(zip(parts, ws)):
        down = c % 2 == 0                           # snake: down the first column, up the next ...
        y = y_top if down else y_bot
        for h, it, sm in fit_blocks(p, w, Ht)[0]:
            y0 = y - h if down else y
            r = dict(x=round(x, 3), y=round(y0, 3), w=round(w, 3), h=round(h, 3))
            nb = nt_ = 0.0
            sx_ = {"pre": x, "post": x}
            for s_it, pos, L_ in sm:                # earlier in the flow = upstream end of the host
                at_top = (pos == "pre") == down
                sy = y0 + h - MIN_H if at_top else y0
                rects.append((s_it, dict(x=round(sx_[pos], 3), y=round(sy, 3), w=round(L_, 3), h=round(MIN_H, 3))))
                sx_[pos] += L_ + t
                r.setdefault("notches", {})["tl" if at_top else "bl"] = [round(sx_[pos] - x, 3), round(MIN_H + t, 3)]
                if at_top:
                    nt_ = MIN_H + t
                else:
                    nb = MIN_H + t
            if sm:                                  # label in the full-width part of the notched tank
                r["lab"] = [r["x"], round(y0 + nb, 3), r["w"], round(h - nb - nt_, 3)]
            rects.append((it, r))
            y = y0 - t if down else y0 + h + t
        x += w + t
    if mode == "side" and Wx - t - x > 0.05:
        free.append(dict(x=round(x, 3), y=round(t, 3), w=round(Wx - t - x, 3), h=round(Hin, 3)))
    elif mode == "end" and y_bot - 2 * t > 0.05:
        free.append(dict(x=round(t, 3), y=round(t, 3), w=round(Win, 3), h=round(y_bot - 2 * t, 3)))
    return dict(ws=ws, rects=rects, free=free)


# --------------------------------------------------------------------------------------- sheet frame
def fit_frame(x0, y0, x1, y1, padding=2.0, snap=5.0):
    """Landscape (sqrt 2) frame snapped to 5 m around the composed content (etp_ga_solver rule)."""
    req_w, req_h = (x1 - x0) + 2 * padding, (y1 - y0) + 2 * padding
    fh = math.ceil(max(req_h, req_w / math.sqrt(2)) / snap) * snap
    fw = math.ceil(max(req_w, fh * math.sqrt(2)) / snap) * snap
    fx0 = math.floor((x0 - padding) / snap) * snap
    fy0 = math.floor((y0 - padding) / snap) * snap
    return dict(x0=fx0, y0=fy0, x1=fx0 + fw, y1=fy0 + fh, w=fw, h=fh)


def schedule_rows(plan):
    rows = []
    for u in plan["units"]:
        for k, sno in enumerate(u.get("snos") or [u["sno"]]):
            vol = u.get("vol")
            if vol is not None and u["qty"] > 1:
                vol = vol / u["qty"]
            rows.append((sno, rect_name(u, k) if u["key"] in ("bio", "mbr") else u["name"],
                        f"{vol:.0f} m3" if vol else "-", f"{u['rects'][k]['w']:.2f} x {u['rects'][k]['h']:.2f}", f"{u['H']:.1f}" if u.get("H") else "-"))
    return rows


def notes_lines(plan):
    pr = plan.get("proposal") or {}
    B = plan["block"]
    lines = [f"1. Inlet effluent {int(plan['Q'])} m3/day ({pr.get('plant_type') or 'ETP'}).",
            f"2. Tank height {plan['H1']:.1f} m SWD + 0.5 m FB; RCC wall {int(plan['wall'] * 1000)} mm (structural design to be verified).",
            "3. All dimensions are in metres (clear internal sizes).",
            "4. Equipment supply will be as per proposal."]
    ret = plan.get("retention") or []
    chunks, cur = [], ""
    for r in ret:
        if len(cur) + len(r) > 80:
            chunks.append(cur.rstrip("; "))
            cur = ""
        cur += r + "; "
    if cur:
        chunks.append(cur.rstrip("; "))
    for i, c in enumerate(chunks):
        lines.append(("5. Retention basis: " if i == 0 else "    ") + c + ("." if i == len(chunks) - 1 else ";"))
    site = plan.get("site")
    lines.append(f"6. Required ETP area {B['W']:.2f} x {B['H']:.2f} m = {B['W'] * B['H']:.0f} m2"
                + (f"; client site {site['L']:.1f} x {site['W']:.1f} m - {site.get('msg', '')}." if site else "."))
    mee = next((u for u in plan["units"] if u["key"] == "mee"), None)
    if mee:
        lines.append(f"7. Required MEE / evaporator area {mee['L']:.2f} x {mee['W']:.2f} m = {mee['area']:.0f} m2 (separate strip).")
    n = 8 if mee else 7
    lines.append(f"{n}. Rooms shown dashed are decks over the tank slab; tank walls below them are hidden lines.")
    lines.append(f"{n + 1}. TENTATIVE - for proposal only, subject to process, civil and structural review.")
    return lines


# --------------------------------------------------------------------------------------- DWG (BricsCAD)
def _arr(vals):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(v) for v in vals])


def _pt(x, y):
    return _arr([x, y, 0.0])


def draw_dwg(plan, out_dir, name=None, log=None, live=True, step_delay=0.08, style="gopi"):
    """Draw the GA in BricsCAD. style "gopi" (default): Gopikrishnan's sheet (civil_ga_sheet, his BORDER /
    Number Balloon blocks, grey walls, concrete slabs, road + evaporator, schedule grid, notes, title
    block). Falls back to the basic drawing when his template is missing."""
    import civil_ga_sheet as cgs
    if style == "gopi" and os.path.exists(cgs.TEMPLATE):
        pr = plan.get("proposal") or {}
        pid = str(pr.get("id") or f"Q{int(plan['Q'])}").replace("/", "-")
        name = name or f"{pid}-100A-REV{cgs.rev_no(plan)}"
        res = cgs.draw_sheet(plan, out_dir, name, log=log, live=live, step_delay=step_delay, schedule_rows=schedule_rows, U_daf_L=U_daf_L)
        png = res.get("png") or _render_png(plan, os.path.join(out_dir, name + ".png"))   # real sheet image when the PDF export worked
        xlsx = _schedule_xlsx(plan, os.path.join(out_dir, name + "-SCHEDULE.xlsx"))
        with open(os.path.join(out_dir, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(plan, f, indent=2)
        return dict(dwg=res["dwg"], pdf=res.get("pdf"), png=png, xlsx=xlsx, json=os.path.join(out_dir, name + ".json"), block=plan["block"],
                    scale=res.get("scale"), engine="bricscad")
    return draw_dwg_basic(plan, out_dir, name, log, live, step_delay)


def draw_dwg_basic(plan, out_dir, name=None, log=None, live=True, step_delay=0.12):
    """Earlier self-drawn sheet (kept as fallback)."""
    import shutil
    import time as _time
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    os.makedirs(out_dir, exist_ok=True)
    pr = plan.get("proposal") or {}
    pid = str(pr.get("id") or f"Q{int(plan['Q'])}").replace("/", "-")
    name = name or f"{pid}-100A-REV00"
    dwg = os.path.join(out_dir, name + ".dwg")
    say = log or (lambda m: None)
    app = win32com.client.Dispatch("BricscadApp.AcadApplication")
    app.Visible = True
    for i in range(app.Documents.Count - 1, -1, -1):                 # a previous run of the same drawing is still open
        try:
            d_ = app.Documents.Item(i)
            if os.path.normcase(d_.FullName) == os.path.normcase(dwg):
                d_.Close(False)
        except Exception:
            pass
    shutil.copyfile(TEMPLATE, dwg)
    doc = app.Documents.Open(dwg)
    say(f"BricsCAD: opened {os.path.basename(dwg)}")

    def refresh():
        if not live:
            return
        try:
            app.Update()
        except Exception:
            try:
                doc.Regen(1)
            except Exception:
                pass
        if step_delay:
            _time.sleep(step_delay)

    def bring_front():
        try:
            doc.Activate()
            app.WindowState = 3                                        # maximized
        except Exception:
            pass
        try:
            import win32gui
            import win32con
            hwnd = int(app.HWND)
            win32gui.ShowWindow(hwnd, win32con.SW_SHOWMAXIMIZED)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
    try:
        ms = doc.ModelSpace
        for i in range(ms.Count - 1, -1, -1):
            try:
                ms.Item(i).Delete()
            except Exception:
                pass
        for lname, color in (("RCC Wall", 7), ("Hidden Wall", 253), ("text c", 166), ("PLATFORM", 44), ("HATCH", 9), ("EQUIPMENT", 150),
                             ("T TEXT", 64), ("AIR LINES", 4), ("DIMS", 5), ("BORDER", 7), ("MEE", 30)):
            try:
                doc.Layers.Add(lname).Color = color
            except Exception:
                pass
        try:                                                         # Arial only
            ts = doc.TextStyles.Add("WTT-ARIAL")
            try:
                ts.fontFile = "arial.ttf"
            except Exception:
                ts.SetFont("Arial", False, False, 0, 0)
            doc.ActiveTextStyle = ts
        except Exception:
            pass
        try:
            doc.SetVariable("INSUNITS", 6)
        except Exception:
            pass
        for lt in ("default.lin", "iso.lin", "acad.lin"):
            try:
                doc.Linetypes.Load("HIDDEN", lt)
                break
            except Exception:
                continue
        t = plan["wall"]
        B = plan["block"]
        s = max(0.7, min(2.0, B["W"] / 40.0))                        # annotation scale with plant size

        def transp(ent, pct):
            try:
                ent.EntityTransparency = str(int(pct))
            except Exception:
                pass

        def poly(pts, layer="RCC Wall", closed=True):
            flat = []
            for x, y in pts:
                flat += [x, y]
            p = ms.AddLightWeightPolyline(_arr(flat))
            p.Closed = closed
            p.Layer = layer
            return p

        def rect(x, y, w, h, layer="RCC Wall"):
            return poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], layer)

        def fill(pl, pattern="SOLID", color=254, scale=1.0, tr=70, layer="HATCH"):
            try:
                hz = ms.AddHatch(0, pattern, True)
                hz.AppendOuterLoop(win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [pl]))
                if pattern != "SOLID":
                    hz.PatternScale = scale
                hz.Layer = layer
                hz.Color = color
                hz.Evaluate()
                transp(hz, tr)
                return hz
            except Exception:
                return None

        def label(x, y, txt, h=0.3, layer="0", color=None, rot=0.0):
            tx = ms.AddText(txt, _pt(x, y), h)
            try:
                tx.Alignment = 10
                tx.TextAlignmentPoint = _pt(x, y)
            except Exception:
                pass
            if rot:
                try:
                    tx.Rotation = rot
                except Exception:
                    pass
            tx.Layer = layer
            if color is not None:
                try:
                    tx.Color = color
                except Exception:
                    pass
            return tx

        def callout(x, y, sno):
            c = ms.AddCircle(_pt(x, y), 0.45 * s)
            c.Layer = "text c"
            label(x, y, sno, 0.3 * s, "text c")

        def wrap(txt, h, width):
            """Split a name into lines that fit the cell width at text height h (Arial ~0.55 h per char)."""
            per = max(4, int((width - 0.2) / (0.55 * h)))
            out, cur = [], ""
            for w_ in txt.split():
                if cur and len(cur) + 1 + len(w_) > per:
                    out.append(cur)
                    cur = w_
                else:
                    cur = (cur + " " + w_).strip()
            if cur:
                out.append(cur)
            return out

        def tank_text(cx, cy, w, h, sno, name, size_txt):
            """Number balloon, tank name and clear size, centred and scaled to fit the cell."""
            th = max(0.12, min(0.3 * s, h / 7.0, w / 6.0))           # name text height
            sh = th * 0.8                                            # size text height
            lines = wrap(name, th, w)
            while len(lines) > 3 and th > 0.12:
                th *= 0.85
                sh = th * 0.8
                lines = wrap(name, th, w)
            rb = min(0.45 * s, h / 6.0, w / 5.0)
            block_h = 2 * rb + 0.15 + len(lines) * th * 1.35 + sh * 1.4
            if block_h > h * 0.95 or any(len(l_) * 0.55 * th > w for l_ in lines):
                # shallow / narrow cell: balloon at the left, name and size beside it, shrunk to the free width
                rb = min(rb, h * 0.4, w * 0.18)
                bx = cx - w / 2 + rb + 0.1
                c = ms.AddCircle(_pt(bx, cy), rb)
                c.Layer = "text c"
                label(bx, cy, sno, rb * 0.7, "text c")
                free = max(0.3, w - 2 * rb - 0.3)
                tx_c = bx + rb + 0.1 + free / 2
                one = max(0.06, min(th, h * 0.33, free / (0.55 * max(len(name), 1))))
                if one < 0.1 and h > 1.2:                              # very narrow: two lines of the name
                    ln2 = wrap(name, max(0.08, free / 8.0), free)
                    one = max(0.06, min(h * 0.22, free / (0.55 * max(len(x) for x in ln2))))
                    for j, l_ in enumerate(ln2[:2]):
                        label(tx_c, cy + one * (1.3 - 1.3 * j), l_, one, "0")
                    label(tx_c, cy - one * 1.4, size_txt, min(one, free / (0.55 * len(size_txt))), "DIMS", 5)
                    return
                label(tx_c, cy + one * 0.65, name, one, "0")
                label(tx_c, cy - one * 0.75, size_txt, min(one * 0.85, free / (0.55 * len(size_txt))), "DIMS", 5)
                return
            y = cy + block_h / 2 - rb
            c = ms.AddCircle(_pt(cx, y), rb)
            c.Layer = "text c"
            label(cx, y, sno, rb * 0.7, "text c")
            y -= rb + 0.15 + th * 0.7
            for ln_ in lines:
                label(cx, y, ln_, th, "0")
                y -= th * 1.35
            label(cx, y - sh * 0.1, size_txt, sh, "DIMS", 5)

        def hopper(r):
            cx, cy = r["x"] + r["w"] / 2, r["y"] + r["h"] / 2
            o = 0.15
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                ln = ms.AddLine(_pt(r["x"] + (r["w"] if sx > 0 else 0), r["y"] + (r["h"] if sy > 0 else 0)), _pt(cx + sx * o, cy + sy * o))
                ln.Layer = "RCC Wall"
                ln.Color = 4
            rect(cx - o, cy - o, 2 * o, 2 * o)

        def diffusers(r):
            margin = 1.0
            w, h = r["w"] - 2 * margin, r["h"] - 2 * margin
            if w < 1.0 or h < 1.0:
                return
            pitch = max(1.2, math.sqrt(w * h / 500.0))
            nx, ny = int(w // pitch) + 1, int(h // pitch) + 1
            ox, oy = r["x"] + margin + (w - (nx - 1) * pitch) / 2, r["y"] + margin + (h - (ny - 1) * pitch) / 2
            hdr = ms.AddLine(_pt(ox, oy), _pt(ox, oy + (ny - 1) * pitch))
            hdr.Layer = "AIR LINES"
            for j in range(ny):
                yy = oy + j * pitch
                ln = ms.AddLine(_pt(ox, yy), _pt(ox + (nx - 1) * pitch, yy))
                ln.Layer = "AIR LINES"
                for i in range(nx):
                    c = ms.AddCircle(_pt(ox + i * pitch, yy), 0.15)
                    c.Layer = "AIR LINES"

        def wall_band(x, y, w, h):
            pl = rect(x, y, w, h, "RCC Wall")
            fill(pl, "SOLID", 254, tr=70)
        # ---- envelope: outer wall band and the common walls (bands between clear rectangles)
        W, H = B["W"], B["H"]
        bring_front()
        if live:
            try:                                                       # look at the plant while it is being drawn
                app.ZoomWindow(_pt(-4.0, -4.0), _pt(W + 12.0, H + 4.0))
            except Exception:
                pass
        say(f"drawing RCC envelope {W:.2f} x {H:.2f} m ...")
        outer = rect(0, 0, W, H)
        from civil_ga_sheet import cell_outline
        inner_cells = [r for u in plan["units"] if u["key"] not in ("mee", "daf") and not u.get("nested") for r in u["rects"]]
        # wall bands = outer rectangle minus the clear cells: draw the cells as white islands over a grey block
        base = rect(0, 0, W, H, "HATCH")
        fill(base, "SOLID", 254, tr=70)
        refresh()
        for r in inner_cells:
            pl = poly(cell_outline(r), "RCC Wall")
            fill(pl, "SOLID", 7, tr=0, layer="HATCH")                 # white island (background) over the grey band
            refresh()
        for u in plan["units"]:
            if u["key"] == "mee":
                continue
            say(f"  {u['sno']} {u['name']}" + (f" x{len(u['rects'])}" if len(u["rects"]) > 1 else ""))
            for k, r in enumerate(u["rects"]):
                refresh()
                if u["key"] == "daf":                                  # nested: only the two faces meeting the host interior
                    ln = ms.AddLine(_pt(r["x"], r["y"]), _pt(r["x"], r["y"] + r["h"]))
                    ln.Layer = "RCC Wall"
                    ln = ms.AddLine(_pt(r["x"], r["y"] + r["h"]), _pt(r["x"] + r["w"], r["y"] + r["h"]))
                    ln.Layer = "RCC Wall"
                if u["kind"] == "hopper":
                    hopper(r)
                if u["key"] == "bio":
                    diffusers(r)
                if u["key"] == "bulk":
                    fill(rect(r["x"], r["y"], r["w"], r["h"], "HATCH"), "ANSI31", 9, scale=0.35 * s, tr=50)
                cx, cy = r["x"] + r["w"] / 2, r["y"] + r["h"] / 2
                avail_w = r["w"]
                if u["key"] == "lift":
                    avail_w = r["w"] - U_daf_L(plan)
                    cx = r["x"] + avail_w / 2
                sno = (u.get("snos") or [u["sno"]])[k]
                if u.get("nested") and u["key"] != "daf":
                    rect(r["x"], r["y"], r["w"], r["h"])
                nm = rect_name(u, k)
                size_txt = f"{r['w']:.2f} x {r['h']:.2f} m"
                if u.get("H") and u["kind"] not in ("area", "room"):
                    size_txt += f", H {u['H']:.1f}"
                tank_text(cx, cy, avail_w, r["h"], sno, nm, size_txt)
        # ---- overlays
        say("rooms, walkways and slabs over the tanks ...")
        for ov in plan.get("overlays") or []:
            refresh()
            if ov["kind"] == "walk":
                pl = rect(ov["x"], ov["y"], ov["w"], ov["h"], "PLATFORM")
                fill(pl, "ANSI37", 9, scale=0.25 * s, tr=60, layer="PLATFORM")
            elif ov["kind"] == "cover":
                pl = rect(ov["x"], ov["y"], ov["w"], ov["h"], "PLATFORM")
                fill(pl, "ANSI37", 9, scale=0.25 * s, tr=60, layer="PLATFORM")
                cx, cy = ov["x"] + ov["w"] / 2, ov["y"] + ov["h"] / 2
                rect(cx - DT_OPENING / 2, cy - DT_OPENING / 2, DT_OPENING, DT_OPENING, "PLATFORM")
            else:
                pl = rect(ov["x"], ov["y"], ov["w"], ov["h"], "Hidden Wall")
                try:
                    pl.Linetype = "HIDDEN"
                    pl.LinetypeScale = 1.5 * s
                except Exception:
                    pass
                transp(pl, 30)
                fill(pl, "ANSI37", 9, scale=0.3 * s, tr=70, layer="PLATFORM")
                label(ov["x"] + ov["w"] / 2, ov["y"] + ov["h"] - 0.5 * s, ov["name"], 0.25 * s, "Hidden Wall", 150)
        mee = next((u for u in plan["units"] if u["key"] == "mee"), None)
        if mee:
            r = mee["rects"][0]
            pl = rect(r["x"], r["y"], r["w"], r["h"], "MEE")
            fill(pl, "ANSI31", 30, scale=0.5 * s, tr=40, layer="MEE")
            box = rect(r["x"] + r["w"] / 2 - 2.5 * s, r["y"] + r["h"] / 2 - 0.6 * s, 5.0 * s, 1.2 * s, "MEE")
            fill(box, "SOLID", 7, tr=0, layer="MEE")
            label(r["x"] + r["w"] / 2, r["y"] + r["h"] / 2, "MEE / EVAPORATOR AREA", 0.35 * s, "MEE", 30)
        site = plan.get("site")
        if site:                                                       # client site boundary (red dash-dot) around the block
            sb = rect(-WALK - 0.5, -WALK - 0.5, site["L"], site["W"], "BORDER")
            try:
                doc.Linetypes.Load("DASHDOT", "default.lin")
            except Exception:
                pass
            try:
                sb.Linetype = "DASHDOT"
                sb.LinetypeScale = 2.0 * s
                sb.Color = 1
            except Exception:
                pass
            label(-WALK - 0.5 + site["L"] / 2, -WALK - 0.5 + site["W"] - 0.8 * s,
                  f"CLIENT SITE {site['L']:.1f} x {site['W']:.1f} m - {site.get('msg', '')}", 0.35 * s, "BORDER", 1)
        refresh()
        say("dimensions ...")
        # ---- dimensions (blue, outside the plan)
        def dim(p1, p2, pt_, rot):
            try:
                dm = ms.AddDimRotated(_pt(*p1), _pt(*p2), _pt(*pt_), rot)
                dm.TextHeight = 0.4 * s
                dm.ArrowheadSize = 0.3 * s
                dm.Layer = "DIMS"
                for prop in ("DimensionLineColor", "ExtensionLineColor", "TextColor"):
                    try:
                        setattr(dm, prop, 5)
                    except Exception:
                        pass
            except Exception:
                pass
        dim((0, 0), (W, 0), (W / 2, -2.0 * s), 0.0)
        dim((0, 0), (0, H), (-2.0 * s, H / 2), math.pi / 2)
        xc = t                                                         # column-width chain along the top
        for wcol in B["cols"]:
            dim((xc, H), (xc + wcol, H), (xc + wcol / 2, H + 1.2 * s), 0.0)
            xc += wcol + t
        col1 = [r for k_ in ("screener", "lift", "nt", "eqt") for u in plan["units"] if u["key"] == k_ for r in u["rects"]]
        for r in col1:                                                 # depths of the first column on the left
            if r["h"] > 1.0:
                dim((0, r["y"]), (0, r["y"] + r["h"]), (-0.9 * s, r["y"] + r["h"] / 2), math.pi / 2)
        if mee:
            r = mee["rects"][0]
            dim((r["x"], 0), (r["x"] + r["w"], 0), (r["x"] + r["w"] / 2, -2.0 * s), 0.0)
        refresh()
        say("schedule, notes and title block ...")
        if live:
            try:
                app.ZoomExtents()
            except Exception:
                pass
        # ---- information band under the plan (wide plants): schedule groups | notes | title block
        rows = schedule_rows(plan)
        plan_right = (mee["rects"][0]["x"] + mee["rects"][0]["w"]) if mee else W
        band_top = -3.5 * s
        col_w = (1.8 * s, 8.5 * s, 3.4 * s, 3.8 * s, 1.8 * s)
        tbl_w = sum(col_w)
        # schedule column beside the plan (split in two stacked groups beyond 26 rows)
        per = 26 if len(rows) <= 26 else math.ceil(len(rows) / 2)
        groups = [rows[i:i + per] for i in range(0, len(rows), per)] or [[]]
        tx_s = plan_right + 2.5 * s
        gy = H
        for gi, grp in enumerate(groups):
            try:
                tb = ms.AddTable(_pt(tx_s + gi * (tbl_w + 1.0 * s), gy), len(grp) + 2, 5, 0.75 * s, 5.0)
                for row_type in (1, 2, 4):                               # title, header, data rows
                    try:
                        tb.SetTextHeight(row_type, 0.3 * s if row_type != 1 else 0.35 * s)
                    except Exception:
                        pass
                try:
                    tb.VertCellMargin = 0.12 * s
                    tb.HorzCellMargin = 0.15 * s
                except Exception:
                    pass
                for r_ in range(len(grp) + 2):
                    try:
                        tb.SetRowHeight(r_, 0.75 * s)
                    except Exception:
                        pass
                tb.SetText(0, 0, "SCHEDULE OF TANKS" + (f" ({gi + 1}/{len(groups)})" if len(groups) > 1 else ""))
                for c, (hdr, w) in enumerate(zip(("S.no", "Tank Description", "Water Volume", "Clear L x W (m)", "H (m)"), col_w)):
                    tb.SetText(1, c, hdr)
                    tb.SetColumnWidth(c, w)
                for r_, row in enumerate(grp, 2):
                    for c, v in enumerate(row):
                        tb.SetText(r_, c, v)
                tb.Layer = "T TEXT"
            except Exception:
                pass
        sched_right = tx_s + len(groups) * tbl_w + (len(groups) - 1) * 1.0 * s
        # notes under the plan (left), title block under the plan (right)
        nx0 = 0.0
        label(nx0 + 2.0 * s, band_top - 0.3 * s, "NOTES", 0.4 * s)
        nl = notes_lines(plan)
        for i, line in enumerate(nl):
            tx = ms.AddText(line, _pt(nx0, band_top - (i + 1.6) * 0.65 * s), 0.28 * s)
            tx.Layer = "T TEXT"
        notes_h = (len(nl) + 2) * 0.65 * s
        notes_w = max(len(line) for line in nl) * 0.28 * s * 0.8
        tb_w, tb_h = 22.0 * s, 6.0 * s
        tb_x = max(notes_w + 1.5 * s, plan_right - tb_w)
        tb_y = band_top - max(notes_h, tb_h)
        tx0 = tb_x
        rect(tb_x, tb_y, tb_w, tb_h, "BORDER")
        fields = [("NAME", pr.get("customer") or "-"), ("TYPE OF INDUSTRY", f"{pr.get('plant_type') or 'ETP'} - EFFLUENT TREATMENT PLANT"),
                  ("DESCRIPTION", "TENTATIVE GENERAL ARRANGEMENT DRAWING"), ("PROJECT NO", pr.get("project") or pr.get("id") or "-"),
                  ("DATE", datetime.date.today().strftime("%d-%m-%Y")), ("DRAWING NO", f"{pid}-100A-REV00"), ("FORMAT / SCALE", "A3 / NTS"),
                  ("SHEET", "01 OF 01"), ("DRAWN / CHECKED / APPROVED", "-  /  -  /  -"), ("REV NO", "00")]
        rh = tb_h / len(fields)
        for i, (k, v) in enumerate(fields):
            yy = tb_y + tb_h - (i + 0.5) * rh
            ln = ms.AddLine(_pt(tb_x, tb_y + tb_h - (i + 1) * rh), _pt(tb_x + tb_w, tb_y + tb_h - (i + 1) * rh))
            ln.Layer = "BORDER"
            t1 = ms.AddText(k, _pt(tb_x + 0.3 * s, yy - 0.12 * s), 0.25 * s)
            t1.Layer = "T TEXT"
            t2 = ms.AddText(str(v)[:60], _pt(tb_x + 8.0 * s, yy - 0.12 * s), 0.25 * s)
            t2.Layer = "T TEXT"
        ln = ms.AddLine(_pt(tb_x + 7.6 * s, tb_y), _pt(tb_x + 7.6 * s, tb_y + tb_h))
        ln.Layer = "BORDER"
        label(tx0 + tb_w / 2, tb_y - 1.0 * s, "WTT INTERNATIONAL PRIVATE LIMITED", 0.35 * s)
        refresh()
        say("sheet border ...")
        # content bbox -> frame (border last, 6 x 4 coordinate bands)
        cx0, cy0 = -3.0 * s, tb_y - 1.6 * s
        cx1, cy1 = max(plan_right, tb_x + tb_w, sched_right) + 1.0, H + 1.0 * s
        fr = fit_frame(cx0, cy0, cx1, cy1, padding=2.0 * s, snap=5.0)
        inner = 1.0 * s
        rect(fr["x0"], fr["y0"], fr["w"], fr["h"], "BORDER")
        rect(fr["x0"] + inner, fr["y0"] + inner, fr["w"] - 2 * inner, fr["h"] - 2 * inner, "BORDER")
        for i in range(1, 6):
            xx = fr["x0"] + fr["w"] * i / 6
            for yy in (fr["y0"], fr["y1"] - inner):
                ln = ms.AddLine(_pt(xx, yy), _pt(xx, yy + inner))
                ln.Layer = "BORDER"
        for i in range(6):
            xx = fr["x0"] + fr["w"] * (i + 0.5) / 6
            label(xx, fr["y1"] - inner / 2, str(i + 1), 0.4 * s, "BORDER")
            label(xx, fr["y0"] + inner / 2, str(i + 1), 0.4 * s, "BORDER")
        for i in range(1, 4):
            yy = fr["y1"] - fr["h"] * i / 4
            for xx in (fr["x0"], fr["x1"] - inner):
                ln = ms.AddLine(_pt(xx, yy), _pt(xx + inner, yy))
                ln.Layer = "BORDER"
        for i in range(4):
            yy = fr["y1"] - fr["h"] * (i + 0.5) / 4
            label(fr["x0"] + inner / 2, yy, "ABCD"[i], 0.4 * s, "BORDER")
            label(fr["x1"] - inner / 2, yy, "ABCD"[i], 0.4 * s, "BORDER")
        label(fr["x0"] + fr["w"] / 2, fr["y1"] - inner - 1.2 * s,
              f"TENTATIVE GENERAL ARRANGEMENT DRAWING - {pr.get('customer') or ''} - {int(plan['Q'])} KLD {pr.get('plant_type') or 'ETP'}", 0.6 * s)
        tbl_h0 = (len(groups[0]) + 2) * 0.75 * s
        stamp_y = (H - tbl_h0) / 2 if H - tbl_h0 > 6 * s else tb_y + tb_h / 2
        stamp_x = tx_s + tbl_w / 2 if H - tbl_h0 > 6 * s else sched_right - 6 * s
        label(stamp_x, stamp_y, "TENTATIVE", 1.6 * s, "T TEXT", 1, math.radians(25))
        try:
            app.ZoomExtents()
        except Exception:
            pass
        doc.Save()
        say(f"saved {os.path.basename(dwg)}")
    finally:
        if live:
            bring_front()                                              # the finished drawing stays open on screen
        else:
            doc.Close(True)
    png = _render_png(plan, os.path.join(out_dir, name + ".png"))
    xlsx = _schedule_xlsx(plan, os.path.join(out_dir, name + "-SCHEDULE.xlsx"))
    with open(os.path.join(out_dir, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    return dict(dwg=dwg, png=png, xlsx=xlsx, json=os.path.join(out_dir, name + ".json"), block=plan["block"], engine="bricscad")


# --------------------------------------------------------------------------------------- preview (PIL)
def _render_png(plan, path, width=2400):
    from PIL import Image, ImageDraw, ImageFont
    from civil_ga_sheet import cell_outline
    B = plan["block"]
    rows = schedule_rows(plan)
    mee = next((u for u in plan["units"] if u["key"] == "mee"), None)
    plan_w = (mee["rects"][0]["x"] + mee["rects"][0]["w"]) if mee else B["W"]
    legend_w_m = plan_w * 0.42
    total_w = plan_w + legend_w_m + 6
    margin = 60
    k = (width - 2 * margin) / total_w
    H = int(B["H"] * k) + 2 * margin + 90
    im = Image.new("RGB", (width, H), "white")
    dr = ImageDraw.Draw(im)
    try:
        f1 = ImageFont.truetype("arial.ttf", 14)
        f2 = ImageFont.truetype("arial.ttf", 12)
        f3 = ImageFont.truetype("arialbd.ttf", 18)
    except Exception:
        f1 = f2 = f3 = ImageFont.load_default()

    def P(x, y):
        return margin + x * k, H - margin - 30 - y * k

    def R(x, y, w, h, outline="black", wd=1, fill_=None):
        a, b = P(x, y + h), P(x + w, y)
        dr.rectangle([a, b], outline=outline, width=wd, fill=fill_)
    # grey wall block with white cells
    R(0, 0, B["W"], B["H"], "#555", 1, "#cfcfcf")
    for u in plan["units"]:
        if u["key"] in ("mee", "daf"):
            continue
        for r in u["rects"]:
            if u.get("nested"):
                R(r["x"], r["y"], r["w"], r["h"], "#333", 1)
            else:
                dr.polygon([P(*p_) for p_ in cell_outline(r)], outline="#333", fill="white")
    for u in plan["units"]:
        for i, r in enumerate(u["rects"]):
            cx, cy = P(r["x"] + r["w"] / 2, r["y"] + r["h"] / 2)
            if u["key"] == "daf":
                a, b = P(r["x"], r["y"] + r["h"]), P(r["x"] + r["w"], r["y"])
                dr.line([(a[0], a[1]), (a[0], b[1])], fill="#333", width=1)
                dr.line([(a[0], a[1]), (b[0], a[1])], fill="#333", width=1)
            if u["kind"] == "hopper":
                for sx, sy in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    dr.line([P(r["x"] + sx * r["w"], r["y"] + sy * r["h"]), (cx, cy)], fill="#1aa", width=1)
            if u["key"] == "bio":
                margin_m = 1.0
                w, h = r["w"] - 2 * margin_m, r["h"] - 2 * margin_m
                if w > 1 and h > 1:
                    pitch = max(1.2, math.sqrt(w * h / 500.0))
                    nx, ny = int(w // pitch) + 1, int(h // pitch) + 1
                    ox, oy = r["x"] + margin_m + (w - (nx - 1) * pitch) / 2, r["y"] + margin_m + (h - (ny - 1) * pitch) / 2
                    for j in range(ny):
                        a, b = P(ox, oy + j * pitch), P(ox + (nx - 1) * pitch, oy + j * pitch)
                        dr.line([a, b], fill="#5bc8e8", width=1)
                        for ii in range(nx):
                            px, py = P(ox + ii * pitch, oy + j * pitch)
                            dr.ellipse([px - 2, py - 2, px + 2, py + 2], outline="#1a9fc8")
            if u["key"] == "bulk":
                x_a, y_b = P(r["x"], r["y"])
                x_b, y_a = P(r["x"] + r["w"], r["y"] + r["h"])
                layer = Image.new("RGB", im.size, "white")
                ld = ImageDraw.Draw(layer)
                for d in range(0, int((x_b - x_a) + (y_b - y_a)), 14):
                    ld.line([(x_a + d, y_b), (x_a + d - (y_b - y_a), y_a)], fill="#aaa", width=1)
                mask = Image.new("L", im.size, 0)
                ImageDraw.Draw(mask).rectangle([x_a + 1, y_a + 1, x_b - 1, y_b - 1], fill=255)
                im.paste(layer, (0, 0), mask)
            if u["key"] == "mee":
                R(r["x"], r["y"], r["w"], r["h"], "#d08000", 2)
                dr.text((cx - 60, cy - 7), "MEE / EVAPORATOR", fill="#d08000", font=f2)
                continue
            wpx = r["w"] * k
            hpx = r["h"] * k
            if u["key"] == "lift":
                wpx = (r["w"] - U_daf_L(plan)) * k
                cx = P(r["x"] + (r["w"] - U_daf_L(plan)) / 2, 0)[0]
            sno = (u.get("snos") or [u["sno"]])[i]
            nm = rect_name(u, i)
            size_txt = f"{r['w']:.2f} x {r['h']:.2f} m" + (f", H {u['H']:.1f}" if u.get("H") and u["kind"] not in ("area", "room") else "")
            words, lines, cur = nm.split(), [], ""
            for w_ in words:
                if cur and dr.textlength(cur + " " + w_, font=f2) > wpx - 8:
                    lines.append(cur)
                    cur = w_
                else:
                    cur = (cur + " " + w_).strip()
            lines.append(cur)
            if hpx < 24 + 15 * (len(lines) + 1) or any(dr.textlength(l_, font=f2) > wpx - 8 for l_ in lines):
                # shallow / narrow cell: balloon left, name + size beside it, font shrunk to the free width
                bx = cx - wpx / 2 + 13
                dr.ellipse([bx - 10, cy - 10, bx + 10, cy + 10], outline="#1a5fb4", width=1, fill="white")
                dr.text((bx - dr.textlength(sno, font=f2) / 2, cy - 7), sno, fill="#1a5fb4", font=f2)
                free = max(20, wpx - 30)
                sz = 12
                while sz > 7 and max(dr.textlength(nm, font=ImageFont.truetype("arial.ttf", sz)),
                                     dr.textlength(size_txt, font=ImageFont.truetype("arial.ttf", sz))) > free:
                    sz -= 1
                fs = ImageFont.truetype("arial.ttf", sz)
                parts = [nm]
                if dr.textlength(nm, font=fs) > free and hpx > 3 * sz + 10:
                    wds = nm.split()
                    parts = [" ".join(wds[:len(wds) // 2]), " ".join(wds[len(wds) // 2:])]
                yy = cy - (len(parts) + 1) * (sz + 2) / 2
                for p_ in parts:
                    dr.text((bx + 13, yy), p_, fill="black", font=fs)
                    yy += sz + 2
                dr.text((bx + 13, yy), size_txt, fill="#1a5fb4", font=fs)
                continue
            y = cy - (24 + 15 * (len(lines) + 1)) / 2 + 11
            dr.ellipse([cx - 11, y - 11, cx + 11, y + 11], outline="#1a5fb4", width=1, fill="white")
            dr.text((cx - dr.textlength(sno, font=f2) / 2, y - 7), sno, fill="#1a5fb4", font=f2)
            y += 15
            for ln_ in lines:
                dr.text((cx - dr.textlength(ln_, font=f2) / 2, y), ln_, fill="black", font=f2)
                y += 15
            dr.text((cx - dr.textlength(size_txt, font=f2) / 2, y), size_txt, fill="#1a5fb4", font=f2)
    for ov in plan.get("overlays") or []:
        a, b = P(ov["x"], ov["y"] + ov["h"]), P(ov["x"] + ov["w"], ov["y"])
        if ov["kind"] in ("walk", "cover"):
            dr.rectangle([a, b], outline="#999", width=1)
            if ov["kind"] == "cover":
                c = P(ov["x"] + ov["w"] / 2, ov["y"] + ov["h"] / 2)
                o = DT_OPENING / 2 * k
                dr.rectangle([c[0] - o, c[1] - o, c[0] + o, c[1] + o], outline="#999")
        else:
            dr.rectangle([a, b], outline="#777", width=1)
            dr.text(((a[0] + b[0]) / 2 - dr.textlength(ov["name"], font=f2) / 2, a[1] + 4), ov["name"], fill="#777", font=f2)
    # dimensions
    x0, y0 = P(0, 0)
    x1, _ = P(B["W"], 0)
    dr.line([(x0, y0 + 18), (x1, y0 + 18)], fill="#1a5fb4", width=1)
    dr.text(((x0 + x1) / 2 - 20, y0 + 22), f"{B['W']:.2f}", fill="#1a5fb4", font=f1)
    _, yt = P(0, B["H"])
    dr.line([(x0 - 18, y0), (x0 - 18, yt)], fill="#1a5fb4", width=1)
    dr.text((x0 - 56, (y0 + yt) / 2 - 7), f"{B['H']:.2f}", fill="#1a5fb4", font=f1)
    # legend
    lx = P(plan_w + 3, 0)[0]
    ly = P(0, B["H"])[1]
    dr.text((lx, ly), "S.no   Tank Description                               Water Volume   Clear L x W (m)", fill="black", font=f1)
    for i, row in enumerate(rows):
        yy = ly + 20 + i * 16
        if yy > H - 60:
            break
        dr.text((lx, yy), f"{row[0]:<5}  {row[1][:40]:<40}  {row[2]:>10}   {row[3]}", fill="black", font=f2)
    pr = plan.get("proposal") or {}
    dr.text((margin, 18), f"TENTATIVE GENERAL ARRANGEMENT DRAWING - {pr.get('customer') or ''} - {int(plan['Q'])} KLD - {plan.get('plant_kind') or 'ETP'} {B['W']} x {B['H']} m, wall {int(plan['wall'] * 1000)} mm, SWD {plan['H1']} m", fill="black", font=f3)
    dr.text((margin, 42), "Grey = RCC wall band; cyan = diffuser grid; dashed = rooms / slabs over tanks; hatch = chemical store / MEE.  TENTATIVE - subject to review.", fill="#a00", font=f2)
    im.save(path)
    return path


def _schedule_xlsx(plan, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "CIVIL SCHEDULE"
    pr = plan.get("proposal") or {}
    ws.append([f"TENTATIVE CIVIL SCHEDULE - {pr.get('customer') or ''} - {int(plan['Q'])} m3/day - SWD {plan['H1']} m + 0.5 FB - wall {plan['wall']} m"])
    ws["A1"].font = Font(bold=True)
    ws.append(["S.no", "Tank Description", "Retention (h)", "Water Volume (m3)", "Clear L x W (m)", "H (m)", "Area (m2)", "Basis", "Civil", "X (m)", "Y (m)"])
    for c in ws[2]:
        c.font = Font(bold=True)
    for u in plan["units"]:
        for k, sno in enumerate(u.get("snos") or [u["sno"]]):
            r = u["rects"][k]
            vol = u.get("vol")
            ws.append([sno, rect_name(u, k), u.get("hrs") if u.get("hrs") else "-", round(vol / u["qty"], 1) if vol else "-", f"{r['w']:.2f} x {r['h']:.2f}", u["H"],
                       round(cell_area(r), 1), u.get("note", ""), u.get("civil", ""), r["x"], r["y"]])
    ws.append([])
    ws.append(["ETP BLOCK", f"{plan['block']['W']} x {plan['block']['H']} m", round(plan["block"]["W"] * plan["block"]["H"], 1)])
    for line in notes_lines(plan):
        ws.append([line])
    for col, w in zip("ABCDEFGHIJK", (6, 34, 13, 16, 16, 7, 10, 40, 34, 8, 8)):
        ws.column_dimensions[col].width = w
    wb.save(path)
    return path


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="WTT standard civil layout as a BricsCAD DWG")
    ap.add_argument("source", help="plant capacity in m3/day, a proposal id (PROP-..) or a saved proposal json")
    ap.add_argument("--height", type=float, default=8.0, help="tank SWD H1 (m)")
    ap.add_argument("--dewatering", default="screw", help="screw | belt")
    ap.add_argument("--bio-hours", default="48", help="48 | 72 (heavy biological load)")
    ap.add_argument("--mee", action="store_true", help="add the separate MEE / evaporator strip (ZLD)")
    ap.add_argument("--neutralization", action="store_true", help="draw a separate neutralization tank (off by default)")
    ap.add_argument("--service-w", type=float, default=4.0, help="width of the service / future expansion strip at the right end (m, 0 = none)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--plan-only", action="store_true")
    a = ap.parse_args()
    opts = dict(H1=a.height, dewatering=a.dewatering, bio_hours=a.bio_hours, mee=a.mee, neutralization=a.neutralization, service_w=a.service_w)
    if os.path.exists(a.source):
        with open(a.source, encoding="utf-8") as f:
            plan = plan_from_proposal(json.load(f), opts)
    elif a.source.upper().startswith("PROP"):
        import costing_tool as ct
        ct.ensure_login()
        p = ct._get(f"/api/proposal/{a.source}", 120)
        plan = plan_from_proposal(p.json() if hasattr(p, "json") else p, opts)
    else:
        plan = layout_block(std_sizes(float(a.source), a.height, opts))
    print(json.dumps(dict(block=plan["block"], units=[(u["sno"], u["name"], u["qty"], u["L"], u["W"], u["H"], u.get("vol")) for u in plan["units"]]), indent=1))
    if not a.plan_only:
        out = a.out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "AI-DESIGNS", "CIVIL", str((plan.get("proposal") or {}).get("id") or f"Q{int(plan['Q'])}"))
        print(json.dumps(draw_dwg(plan, out), indent=1))
