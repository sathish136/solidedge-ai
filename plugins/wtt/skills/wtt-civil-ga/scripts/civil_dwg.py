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
SCR_SHELL = 0.2      # m screener channel wall inside the lifting sump (right side + bottom, user 2026-12-07)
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
SITE_PAD = 0.0           # m outside the block counted in the client's area: none - the given length / width is wall to wall (user 2026-11-21)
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
    # legacy flowchart import (flowchart_import.py, user 2026-11-19): retention hours / sizes given by hand
    lg = ((proposal or {}).get("legacy") or {}) if proposal else {}
    legacy_ = bool(proposal) and proposal.get("legacy") is not None   # flowchart import (not an ERP proposal)

    def lgv(k, d):
        v = _f(lg.get(k))
        return v if v > 0 else d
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
    # printing / PVA stream (user 2026-11-20: the tank sizes show the printing stream systems of the flowchart): its
    # own screener channel, lifting sump, ammonia stripper platform, pH correction tank and PVA lamella settler, sized
    # on the printing flow the proposal gives its printing systems, with the WTT rules of the matching main units;
    # the main lifting sump then takes the dyeing stream only (its own system flow)
    prn = sel is not None and ("PRINTING" in sel or re.search(r"\bPVA\b", sel) is not None)
    sf_ = system_flows(proposal) if prn else {}
    Qp = max([v for k, v in sf_.items() if "PRINTING" in k or k.startswith("PVA")] or [0.0]) or _f(flow_fields.get("pva_flow")) or 0.0
    Qp = min(Qp, Q) if Qp > 0 else 0.0
    Q1l = Q1
    if prn and 0 < _f(sf_.get("LIFTING SUMP")) < Q:
        Q1l = _f(sf_.get("LIFTING SUMP")) / 24.0
    if has("LIFT", "SUMP", "EQUALIZATION", "DAF") and not (sel is not None and "LIFT" not in sel and "SUMP" not in sel
                                                         and str(o.get("layout")) == "compact"):
        add("lift", "Lifting Sump", area=Q1l * 4 / 4.0, H=4.0, note="4 h @ 4 m" + (f" on the dyeing stream {Q1l * 24:g} m3/day" if Q1l != Q1 else ""),
            ret="Lifting sump 4 h", hrs=4, q=Q1l)
    if prn and Qp > 0:
        Qp1 = Qp / 24.0
        ps_ = f"printing stream {Qp:g} m3/day"
        if "PRINTING SCREEN" in sel:
            scr_wp = next(w for qmax, w in SCREENER_TRENCH if Qp <= qmax)
            add("pscr", "Printing Screener", L=4.5, W=scr_wp, H=1.5, kind="channel", civil="RCC screen channel",
                note=f"trench {scr_wp} x 4.5 m, {ps_}", vol=None)
        if "PRINTING LIFT" in sel:
            add("plift", "Printing Lifting Sump", area=max(4.0, Qp1 * 4 / 4.0), H=4.0, note=f"4 h @ 4 m, {ps_}",
                ret="Printing lifting sump 4 h", hrs=4, q=Qp1)
        if "AMMONIA" in sel:
            # the ammonia stripper is a degasser-type tower, 1 m dia (user 2026-11-20): its area is the tower's footprint
            # only, 1 x 1 m ("1 m max"), no platform round it
            add("pstrip", "Ammonia Stripper Area", L=STRIP_DIA, W=STRIP_DIA, H=0.0, kind="area", civil="stripper tower foundation (degasser type)",
                vol=None, note=f"stripper tower dia {STRIP_DIA:g} m (degasser type), {STRIP_DIA:g} x {STRIP_DIA:g} m, {ps_}")
            units[-1]["tower_d"] = STRIP_DIA
        if "PH CORRECTION" in sel or "AMMONIA" in sel:
            # the ammonia stripper stands on a slab over the pH correction tank (user 2026-11-21 mark-up): a stripper
            # always comes with its pH correction tank, a partly open tank, 1 h on the printing flow
            add("pph", "pH Correction Tank", area=max(4.0, Qp1 * 1.0 / H1),
                note=f"1 h, {ps_}" + ("; partly open, the ammonia stripper on a slab over it" if "AMMONIA" in sel else ""),
                ret="pH correction 1 h", hrs=1, q=Qp1)
        if re.search(r"\bPVA\b", sel):
            add("pva", "PVA Lamella Settler Tank", area=max(4.0, Qp1 * 6.0 / H3), H=H3, kind="hopper",
                note=f"6 h, pyramidal hopper, {ps_}", ret="PVA lamella settler 6 h", hrs=6, q=Qp1)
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
    # legacy flowchart with a circular clarifier = the WTT MF scheme (WTT-0906 Tajpur Road, user 2026-11-20): the
    # distribution tank (cooling tower) and the clarifier feed tank cut into the biological tanks' common wall, the
    # clarifier tank in the block beside the biological tanks, the MF feed / backwash tanks before the RO tanks
    mf_scheme = bool(legacy_ and sel and "CIRCULAR CLARIFIER" in sel)
    # ERP proposal whose (verified) flowchart has a circular clarifier and no lamella settler (user 2026-11-20): the
    # tank sizes follow the flowchart - a clarifier feed tank and a round clarifier outside the block
    # (plan["clarifier"], drawn below the biological tanks), not a lamella feed tank / lamella settler
    circ_ = bool(not legacy_ and sel is not None and "CIRCULAR CLARIFIER" in sel and not has("LAMELLA"))
    if (has("DISTRIBUTION") and (sel is None or _f(bf.get("area_dt")) > 0 or tool_hrs("ret_in_hr_dt"))) or \
            (mf_scheme and has("BIOLOGICAL")):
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
    if has("LAMELLA FEED", "CLARIFIER FEED") or ((mf_scheme or circ_) and has("BIOLOGICAL")):
        h_cft = tool_hrs("ret_in_hr_cft") or 1.0
        a_lft = _f(bf.get("area_cft")) or Q1 * h_cft / H1
        nm_ = "Clarifier Feed Tank" if (mf_scheme or circ_) else "Lamella Feed Tank"
        add("lft", nm_, area=max(4.0, a_lft), note=hrs_note(h_cft, tool_hrs("ret_in_hr_cft")), ret=f"{nm_.replace(' Tank', '').capitalize()} {h_cft:g} h",
            hrs=h_cft, q=Q1, src="costing tool" if tool_hrs("ret_in_hr_cft") else "")
    if mf_scheme:
        # clarifier tank: the round clarifier (dia as given in the wizard, else 0.75 m3/m2/h surface loading on Q/24,
        # 4 m SWD) in a square RCC cell 0.5 m clear round its wall
        D_c = lgv("clarifier_dia", 0) or round(math.sqrt(4.0 * (Q1 / 0.75) / math.pi), 1)
        H_c, cw_ = CLAR_SWD, 0.3
        side_ = round(D_c + 2 * cw_ + 1.0, 2)
        add("clar", "Clarifier Tank", L=side_, W=side_, H=H_c, vol=round(math.pi / 4.0 * D_c * D_c * H_c, 1),
            note=f"circular clarifier dia {D_c:g} m @ {H_c:g} m SWD", ret=f"Clarifier dia {D_c:g} m")
        units[-1].update(D=D_c, wall=cw_)
    # a circular clarifier is not a lamella settler: legacy flowcharts (MF scheme) and, since 2026-11-20, ERP proposals
    # (circ_, round clarifier outside the block, as the PRP flowchart shows it); before that ERP proposals drew their
    # "Circular Clarifier System" as the lamella settler (0097 / 0108)
    sel_l = (sel.replace("CIRCULAR CLARIFIER", "") if (legacy_ or circ_) else sel) if sel is not None else None
    if has("LAMELLA", "SETTLER") or (sel_l is not None and "CLARIFIER" in sel_l and not circ_) or sel is None:
        h_lam = tool_hrs("ret_in_hr_lam") or 6.0
        add("lam", "Lamella Settler Tank", area=Q1 * h_lam / H3, H=H3, kind="hopper", note=f"{h_lam:g} h, pyramidal hopper",
            ret=f"Lamella settler {h_lam:g} h", hrs=h_lam, q=Q1)
    clar_out = None
    if circ_:
        # round clarifier outside the block, sized as the proposal gives it (user 2026-11-20 "based on the given data"):
        # the CIRCULAR CLARIFIER item's model CLARIFIER-<dia>M of the PRP costing; a dia typed in the Civil form wins;
        # only without either it is calculated (0.75 m3/m2/h on Q/24) and says so. 4 m SWD; editable in the schedule
        D_prp, q_prp = clarifier_model(proposal)
        D_c = _f(o.get("clarifier_dia")) or D_prp or round(math.sqrt(4.0 * (Q1 / 0.75) / math.pi), 1)
        src_c = (o.get("clarifier_src") or "Civil form") if _f(o.get("clarifier_dia")) else (f"proposal model CLARIFIER-{D_prp:g}M" if D_prp else "calculated, 0.75 m3/m2/h - not in the proposal")
        H_c, cw_ = CLAR_SWD, 0.3
        clar_out = dict(name="Circular Clarifier", D=D_c, H=H_c, wall=cw_, vol=round(math.pi / 4.0 * D_c * D_c * H_c, 1),
                        note=f"dia {D_c:g} m @ {H_c:g} m SWD ({src_c})" + (f"; proposal qty {q_prp}" if q_prp and q_prp > 1 else "")
                             + "; round RCC tank below the block",
                        src=(o.get("clarifier_src") or "edited") if _f(o.get("clarifier_dia")) else ("proposal tool" if D_prp else "calculated"),
                        ret_name="Clarifier dia")
        retention["Circular Clarifier"] = f"Clarifier dia {D_c:g} m"
    uv_sel = sel is not None and bool(re.search(r"\bUV\b", sel))
    if uv_sel:                                     # UV system: UV feed tank 6 h; the treated water tank after it 3 h
        h_uv = tool_hrs("ret_in_hr_uvf") or 6.0
        add("uvf", "UV Feed Tank", area=Q1 * h_uv / H1, note=f"{h_uv:g} h @ {H1:g} m", ret=f"UV feed {h_uv:g} h", hrs=h_uv, q=Q1)
    if uv_sel or (sel is not None and "TREATED WATER" in sel):
        h_tw = tool_hrs("ret_in_hr_tw") or 3.0
        add("tw", "Treated Water Tank", area=Q1 * h_tw / H1, note=f"{h_tw:g} h @ {H1:g} m", ret=f"Treated water {h_tw:g} h", hrs=h_tw, q=Q1)
    if has("SRS", "SLUDGE RETURN") or ((mf_scheme or circ_) and has("BIOLOGICAL")):     # clarifier sludge back to the bio tanks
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
        h_mb = lgv("mbr_buffer_hrs", 1.0)
        add("mbrbuf", "MBR Buffer Tank", area=Q8 * h_mb / 1.5, H=1.5, note=f"{h_mb:g} h @ 1.5 m", ret=f"MBR buffer {h_mb:g} h", hrs=h_mb, q=Q8,
            src="flowchart" if lg.get("mbr_buffer_hrs") else "")
        est_ = cera.get("estimation") or {}
        stacks = int(_f(est_.get("total_stocks")) or math.ceil(Q8 / STACK_M3H))
        trains = int(_f(cera.get("mbr_tank_qty")) or _f(est_.get("mbr_tank_qty")) or 2)
        # stacks per tank and their rows x columns as the PRP CeraWTT sheet gives them ("Stocks Per Tank",
        # stock_rows / stock_columns, user 2026-11-18), else from the total
        spt = int(_f(est_.get("stocks_per_tank")) or max(1, math.ceil(stacks / trains)))
        cols = int(_f(est_.get("stock_columns")) or min(5, spt))
        rows = int(_f(est_.get("stock_rows")) or math.ceil(spt / cols))
        if cols * rows < spt:
            rows = math.ceil(spt / cols)
        W1 = FREE_LR * 2 + STACK_L * cols + GAP * (cols - 1)
        L1 = FREE_TB * 2 + STACK_W * rows + GAP * (rows - 1)
        # legacy flowchart: the given tank size wins when it holds the stacks
        if lgv("mbr_tank_L", 0) >= W1 and lgv("mbr_tank_W", 0) >= L1:
            W1, L1 = lgv("mbr_tank_L", W1), lgv("mbr_tank_W", L1)
        add("mbr", "MBR Tank", L=round(W1, 2), W=round(L1, 2), H=lgv("mbr_tank_H", STACK_H + 2.3), qty=trains, note=f"{stacks} ceramic stacks, {spt}/tank ({cols} x {rows})")
        units[-1]["stacks"] = dict(n=spt, cols=cols, rows=rows, L=STACK_L, W=STACK_W, gap=GAP, free_lr=FREE_LR, free_tb=FREE_TB,
                                   along=round(W1, 3), across=round(L1, 3))
        add("bw", "MBR Backwash Tank", L=2.0, W=2.0)
    if mf_scheme and has("MICRO FILTRATION"):
        # MF feed tank 1 h (its cell carries the MF skid, degasser and dosing tanks on its slab), MF backwash 0.5 h
        h_mf, h_mb_ = lgv("mf_feed_hrs", 1.0), lgv("mf_bw_hrs", 0.5)
        add("mff", "MF Feed Tank", area=max(4.0, Q8 * h_mf / H1), note=f"{h_mf:g} h", ret=f"MF feed {h_mf:g} h", hrs=h_mf, q=Q8)
        add("mfbw", "MF Backwash Tank", area=max(4.0, Q8 * h_mb_ / H1), note=f"{h_mb_:g} h", ret=f"MF backwash {h_mb_:g} h", hrs=h_mb_, q=Q8)
    if has("REVERSE OSMOSIS", " RO", "RO "):
        h_rf, h_rp, h_rr = lgv("rofeed_hrs", 6.0), lgv("roperm_hrs", 3.0), lgv("rorej_hrs", 3.0)
        src_ = "flowchart" if lg else ""
        add("rofeed", "RO Feed Tank", area=Q8 * h_rf / H1, note=f"{h_rf:g} h", ret=f"RO feed {h_rf:g} h", hrs=h_rf, q=Q8, src=src_)
        if lgv("roperm_m3", 0):                 # "as per customer": the volume given
            v_rp = lgv("roperm_m3", 0)
            add("roperm", "RO Permeate Tank", area=v_rp / H1, note=f"{v_rp:g} m3 (customer)", ret="RO permeate (customer)", vol=v_rp)
        else:
            add("roperm", "RO Permeate Tank", area=Q8 * rec * h_rp / H1, note=f"{h_rp:g} h @ {int(rec * 100)} % recovery", ret=f"RO permeate {h_rp:g} h", hrs=h_rp, q=Q8 * rec)
        add("rorej", "RO Reject Tank", area=max(4.0, Q8 * (1 - rec) * h_rr / H1), note=f"{h_rr:g} h", ret=f"RO reject {h_rr:g} h", hrs=h_rr, q=Q8 * (1 - rec), src=src_)
        add("crs", "CRS Lamella Settler Tank", area=max(4.0, Q * 0.10 / 20 * 6 / H3), H=H3, kind="hopper", note="10 % x 6 h", ret="CRS lamella 6 h", hrs=6, q=Q * 0.10 / 20)
    mbr_sel, ro_sel = has("MBR"), has("REVERSE OSMOSIS", " RO", "RO ")
    filt_sel = has("ULTRA", "UF SYSTEM", "MICRO FILTRATION", "NANO", "QUARTZ", "PRESSURE SAND", "MULTI GRADE", "MGF", "ACF", "CARBON FILTER", "SOFTENER")
    if mbr_sel or ro_sel or filt_sel:              # a plant ending at the lamella settler / SRS / thickener / press has no pump room
        add("pump", "MBR / RO Pump Room" if (mbr_sel and ro_sel) else "MBR Pump Room" if mbr_sel else
            "MF / RO Pump Room" if (mf_scheme and ro_sel and has("MICRO FILTRATION")) else
            "RO / Filtration Pump Room" if ro_sel else "Filtration Pump Room", L=4.0, W=6.0, H=0.0, kind="room", civil="RCC floor, PCC pump pads", vol=None)
    # bulk storage by capacity (user 2026-11-17): up to 500 KLD 3.5 x 9.6 m, 500 - 5000 KLD 6 x 10 m, above 7 x 25 m
    bW, bL = (3.5, 9.6) if Q <= 500 else (6.0, 10.0) if Q <= 5000 else (7.0, 25.0)
    add("bulk", "Chemical Bulk Storage Area", L=bL, W=bW, H=0.0, kind="area", civil="RCC floor, acid-proof bund (concrete hatch)",
        vol=None, note="%g x %g m" % (bW, bL))
    units[-1]["tgt"] = [bW, bL]
    zld = bool(o.get("mee", False)) or (sel is not None and ("MEE" in sel or "EVAPOR" in sel or "ZLD" in sel))
    if zld:
        add("mee", "MEE / Evaporator Area", L=7.0, W=1.0, H=0.0, kind="mee", civil="separate strip, vendor footprint (hatched)", vol=None)
    # client's area (user 2026-11-21): width fixed first, the length as short as the layout needs; either may be
    # left empty (0 = not given): no width and no length = automatic block
    site = dict(L=_f(o.get("site_L")), W=_f(o.get("site_W"))) if (_f(o.get("site_L")) or _f(o.get("site_W"))) else None
    # MBR + RO on a narrow client width (user 2026-12-02, sample 9a): the three-row right block is the standard
    # arrangement there, so Design Studio gets it without an option; a layout named on the options still wins
    _mrl = str(o.get("mbr_ro_layout") or "").strip()
    if not _mrl and mbr_sel and ro_sel and site and 0 < _f(site.get("W")) <= 18.0:
        _mrl = "s160"
    plan = dict(site=site, scheme="WTT standard block", Q=Q, H1=H1, wall=t, Q1=round(Q1, 2), Q8=round(Q8, 2), recovery=rec, bio_hours=int(bio_hrs), plant_kind="STP" if is_stp else "ETP", units=units,
                retention=list(retention.values()), options=dict(dewatering=dew, blower_room=bool(o.get("blower_room", True)), service_w=_f(o.get("service_w"), 0.0),
                             ro_reject=str(o.get("ro_reject") or "auto"), dt_orient=str(o.get("dt_orient") or "across"),
                             layout=str(o.get("layout") or "standard"), room_area=_f(o.get("room_area")),
                             fill_open=str(o.get("fill_open") or "yes"), ro_arrangement=str(o.get("ro_arrangement") or "auto"),
                             underground=str(o.get("underground") or "").lower() in ("1", "true", "yes", "on"),
                             country=str(o.get("country") or "").strip(), rev=str(o.get("rev") or "").strip(),
                             lam_placement=str(o.get("lam_placement") or "").strip(),
                             mbr_ro_layout=_mrl,
                             bio_orient=str(o.get("bio_orient") or "auto"),
                             inlet_order=str(o.get("inlet_order") or "auto"),
                             eqt_shape=str(o.get("eqt_shape") or "rect"),
                             inlet_group=str(o.get("inlet_group") or "auto"),
                             equipment=str(o.get("equipment") or "yes")),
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
    if clar_out:
        plan["clarifier"] = clar_out
    if mf_scheme:
        # the clarifier is a tank cell of the block now (WTT-0906 MF scheme, user 2026-11-20), not a round tank
        # outside it (user 2026-11-19); the old outside clarifier stays for plans saved before (plan["clarifier"])
        plan["mf_scheme"] = True
        plan["mf_modules"] = lgv("mf_modules", 0) or None          # MF skid drawing (module rows)
    if lg:                                         # legacy flowchart: what the WTT block does not draw yet
        nd_ = []
        if sel and "MICRO FILTRATION" in sel and not mf_scheme:
            nd_.append("Micro Filtration" + (f" {lgv('mf_modules', 0):g} modules" if lgv("mf_modules", 0) else "")
                       + (f" / {lgv('mf_loops', 0):g} loops" if lgv("mf_loops", 0) else "") + " - pump room only, no MF feed tank / skid")
        plan["legacy_notes"] = nd_
    if proposal:
        plan["proposal"] = dict(id=proposal.get("proposal_id") or proposal.get("proposal_no"), customer=proposal.get("customer"),
                                project=proposal.get("project") or proposal.get("project_name"), plant_type=proposal.get("plant_type") or flow_fields.get("plant-type"),
                                flow_m3d=Q, revision=proposal.get("revision"), country=proposal.get("country") or "")
    return plan


CLAR_SWD = 3.5          # circular clarifier water depth, m (user 2026-11-20)
PRN_KEYS = ("pscr", "plift", "pstrip", "pph", "pva")    # printing / PVA stream units (their own column of the block)
STRIP_DIA = 1.0         # ammonia stripper tower dia, m: same as the degasser tower (user 2026-11-20)


def system_flows(p):
    """flow (m3/day) the proposal gives each selected system, by upper-case name: the flowchart verified in the Civil
    step (draft._sys_flow) over the portfolio snapshot (portfolio_payload.systems) over the costing results"""
    if not p:
        return {}
    d_ = p.get("draft") or {}
    d_ = json.loads(d_) if isinstance(d_, str) else d_
    pp_ = p.get("portfolio_payload") or {}
    pp_ = json.loads(pp_) if isinstance(pp_, str) else pp_
    out = {}
    for sr in ((d_.get("generatedOutput") or {}).get("systemResults") or []) if isinstance(d_, dict) else []:
        out[str(sr.get("system") or "").upper().strip()] = _f(sr.get("flow"))
    for s in (pp_.get("systems") or []) if isinstance(pp_, dict) else []:
        out[str(s.get("name") or "").upper().strip()] = _f(s.get("flow"))
    for k, v in ((d_.get("_sys_flow") or {}) if isinstance(d_, dict) else {}).items():
        out[str(k).upper().strip()] = _f(v)
    return {k: v for k, v in out.items() if k and v > 0}


def clarifier_model(p):
    """(dia m, qty) of the proposal's circular clarifier: the CIRCULAR CLARIFIER item of the PRP costing
    (generatedOutput.systemResults, model CLARIFIER-9M / CLARIFIER-16M ...), else any CLARIFIER-<n>M in the proposal;
    (None, None) when it has none"""
    if not p:
        return None, None
    d_ = p.get("draft") or {}
    d_ = json.loads(d_) if isinstance(d_, str) else d_
    pat = re.compile(r"CLARIFIER\s*-\s*(\d+(?:\.\d+)?)\s*M\b", re.I)
    for sr in ((d_.get("generatedOutput") or {}).get("systemResults") or []) if isinstance(d_, dict) else []:
        if "CIRCULAR CLARIFIER" not in str(sr.get("system") or "").upper():
            continue
        for it in sr.get("data") or []:
            m = pat.search(str(it.get("model") or "")) if "CLARIFIER" in str(it.get("description") or "").upper() else None
            if m:
                return float(m.group(1)), int(_f(it.get("qty"), 1) or 1) * int(_f(sr.get("system_qty"), 1) or 1)
    m = pat.search(json.dumps(d_)) if d_ else None
    return (float(m.group(1)), 1) if m else (None, None)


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
    try:
        plan["pumps"] = pump_sets(p)
    except Exception:
        plan["pumps"] = []
    try:
        plan["bio_blowers"] = bio_blower_set(p)
    except Exception:
        plan["bio_blowers"] = None
    try:
        plan["cip_skids"] = cip_skid_count(p)
    except Exception:
        plan["cip_skids"] = 1
    return layout_block(plan)


def cip_skid_count(p):
    """RO CIP skids of the proposal (user 2026-11-19): the distinct CIP-nn groups of the RO costing
    (fixedROSlots/*/savedState/cipGroups), at least 1"""
    import re as _re
    d_ = p.get("draft") or {}
    d_ = json.loads(d_) if isinstance(d_, str) else d_
    slots_ = d_.get("fixedROSlots") if isinstance(d_, dict) else None
    if isinstance(slots_, dict) and isinstance(slots_.get("RO"), dict):
        d_ = slots_["RO"]                                  # the main RO only (the reject RO has its own CIP)
    names = set()

    def walk(o_):
        if isinstance(o_, dict):
            for k_, v_ in o_.items():
                if k_ == "cipGroups" and isinstance(v_, list):
                    for g_ in v_:
                        for it_ in (g_.get("items") or []) if isinstance(g_, dict) else []:
                            m_ = _re.match(r"\s*(CIP-\d+)\b", str(it_.get("description") or it_.get("desc") or ""), _re.I)
                            if m_:
                                names.add(m_.group(1).upper())
                else:
                    walk(v_)
        elif isinstance(o_, list):
            for v_ in o_:
                walk(v_)
    walk(d_)
    return max(1, len(names))


def bio_blower_set(p):
    """biological air blowers of the proposal (blower room, user 2026-11-18): qty of the biological system's blowers,
    all but one working"""
    import pid_systems as psys
    for a in psys.proposal_areas(p):
        for s in a["systems"]:
            if "BIOLOG" not in str(s.get("name") or "").upper():
                continue
            qty = sum(int(round(_f(b.get("qty"), 0.0))) for b in (s.get("blowers") or {}).values())
            if qty > 0:
                duty = qty - 1 if qty > 1 else 1
                return dict(qty=qty, duty=duty, standby=qty - duty)
    return None


def pump_sets(p):
    """pump sets of the proposal for the GA equipment (user 2026-11-17): system, pump, set, total qty and the
    working / standby split from the costing tool's item rows (duty_qty / standby_qty), else all but one working"""
    import pid_systems as psys
    recs = {}

    def walk(o_):
        if isinstance(o_, dict):
            dsc = o_.get("description") or o_.get("desc")
            if dsc and ("duty_qty" in o_ or "duty" in o_):
                recs.setdefault((str(dsc).upper().strip(), str(o_.get("parent") or o_.get("set") or "").upper().strip()), o_)
            for v_ in o_.values():
                walk(v_)
        elif isinstance(o_, list):
            for v_ in o_:
                walk(v_)
    d_ = p.get("draft") or {}
    walk(json.loads(d_) if isinstance(d_, str) else d_)
    out = []
    for a in psys.proposal_areas(p):
        for s in a["systems"]:
            for k, pm in (s.get("pumps") or {}).items():
                qty = int(round(_f(pm.get("qty"), 0.0)))
                if qty <= 0:
                    continue
                r_ = recs.get((k.upper().strip(), str(pm.get("set") or "").upper().strip()))
                duty = None
                if r_:
                    duty = int(_f(r_.get("duty_qty", r_.get("duty")), 0.0)) or None
                if not duty or duty > qty:
                    duty = qty - 1 if qty > 1 else 1
                out.append(dict(system=s["name"], code=a["code"], desc=k, set=pm.get("set") or "", qty=qty, duty=duty,
                                standby=qty - duty, model=pm.get("model") or ""))
    return out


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


def blower_w(Q):
    """width (across) of the blower + panel room by plant capacity: 4.5 - 5.5 m, never more (user 2026-11-24)"""
    q = _f(Q)
    return 4.5 if q <= 500 else 5.0 if q <= 2000 else 5.5


BR_WALL = 0.23                      # brick wall of the blower / panel rooms (the sheet draws it inside the overlay)


def blower_room(plan):
    """outer (across, blower room length, panel room length) of the blower + panel room block, from the WTT detail
    (user 2026-11-25, "Biological Blower Room Details"): inside the brick walls 2 m + blower 1.5 m + 1.5 m across;
    1.5 m + the blowers (1.5 m each, 0.8 m apart) + 1.5 m along; the panel room 3.5 m inside. The partition between
    the rooms is shared (half of it in each length)."""
    bb = plan.get("bio_blowers") or {}
    try:
        n = max(1, int(bb.get("qty") or 3))
    except (TypeError, ValueError):
        n = 3
    w = 2.0 + 1.5 + 1.5 + 2 * BR_WALL
    lb = BR_WALL + 1.5 + n * 1.5 + (n - 1) * 0.8 + 1.5 + BR_WALL / 2
    lp = BR_WALL + 3.5 + BR_WALL / 2
    return round(w, 3), round(lb, 3), round(lp, 3)


def pump_w(Q):
    """MBR / filtration pump room width by capacity (user 2026-11-17): up to 2000 KLD 4.5 m, 2000 - 5000 KLD 5 m,
    above 6 - 8 m (growing with the flow, 8 m from 10000 KLD)"""
    Q = float(Q or 0)
    return 4.5 if Q <= 2000 else 5.0 if Q <= 5000 else round(min(8.0, 6.0 + 2.0 * (Q - 5000) / 5000.0), 2)


# ------------------------------------------------------------------ client's area (user 2026-11-21)
# "If we enter the length and width of the area, the layout should be placed inside the area only, first preference to
# the width. Width fixed, the length can be reduced accordingly. Not sufficient -> pop-up. Free space marked as Free
# space. Neither given = auto. Only the width given: fixed, the length planned to the need."
# site = {L, W} (0 = not given); the layout with its 1.2 m walkway all round (and an outside clarifier / MEE strip)
# has to lie inside it. Block length = along x (site L), block depth = along y (site W).
def _site_dims(plan):
    s = plan.get("site") or {}
    return _f(s.get("L")), _f(s.get("W"))


EXC_W = 30.0             # candidate score: 1 m2 of tank over its calculated area (+ cushion) counts as 30 m2 of block
EXC_A = 5.0              # the same in the fitting-candidates AREA key (user 2026-11-27: the occupied area is the
                         # benchmark - 30 x let a longer, free-strip block beat the full-width standard form)
                         # (user 2026-11-24: in every input mode the tanks stay at their calculated size)


def tank_excess(p_):
    """m2 of tank water area drawn over the calculated area + CUSHION_MAX (all tanks of the layout p_)"""
    U_ = {u["key"]: u for u in p_.get("units") or []}
    ex_ = 0.0
    for u in p_.get("units") or []:
        if u.get("kind") not in ("tank", "hopper") or not u.get("H") or not u.get("rects") or u["key"] in ("screener", "daf", "clar", "mee"):
            continue
        H_ = float(u["H"])
        a_ = sum(cell_area(r) for r in u["rects"])
        if u["key"] == "lift" and U_.get("daf") and U_["daf"].get("nested") == "lift":
            a_ -= sum(r["w"] * r["h"] for r in U_["daf"].get("rects") or [])
        if u["key"] == "lift" and U_.get("screener"):
            # the screener channel standing in the sump is not sump water either (its rect lies inside the sump's)
            s_ = u["rects"][0]
            for r in U_["screener"].get("rects") or []:
                if s_["x"] - 0.5 <= r["x"] and r["x"] + r["w"] <= s_["x"] + s_["w"] + 0.5 and \
                        s_["y"] - 0.5 <= r["y"] and r["y"] + r["h"] <= s_["y"] + s_["h"] + 0.5:
                    a_ -= r["w"] * r["h"]
        calc_ = float(u.get("vol") or 0.0) / H_ if u["key"] == "bio" and u.get("vol") else \
            float(u.get("area0") or u["area"]) * int(u.get("qty") or 1)
        ex_ += max(0.0, a_ - calc_ - CUSHION_MAX / H_)
    # open areas inside the block count the same (user 2026-11-23 / 24: no free space, no stretched tanks)
    ex_ += sum(cell_area(r) for u in p_.get("units") or [] if str(u.get("key", "")).startswith("open") for r in u.get("rects") or [])
    if any(_site_dims(p_)) and _site_dims(p_)[0] < 1e5:
        # press area / chemical store away from their size in a client's area (user 2026-11-26: 15.35 m long at
        # 30 x 30, 3.35 m deep at 48 x 18 with the equipment outside it): the stretch beyond 1.3 x counts like tank
        # excess, a shortfall under 0.85 x (0.75 x for the store: the standard draws the 6 x 10 m store 8.0 x 5.72)
        # twice over, a screw press area under 4 m on a side as 10 m2
        for u in p_.get("units") or []:
            if u.get("key") not in ("dew", "bulk") or not u.get("rects"):
                continue
            tg_ = u.get("tgt")
            need_ = float(tg_[0]) * float(tg_[1]) if (u["key"] == "bulk" and tg_) else float(u.get("area") or 0.0)
            if need_ <= 0:
                continue
            a_ = sum(r["w"] * r["h"] for r in u["rects"])
            lo_ = 0.75 if u["key"] == "bulk" else 0.85
            ex_ += max(0.0, a_ - 1.3 * need_) + 2.0 * max(0.0, lo_ * need_ - a_)
            if u["key"] == "dew" and "BELT" not in str(u.get("name", "")).upper() and min(min(r["w"], r["h"]) for r in u["rects"]) < 4.0 - 1e-6:
                ex_ += 10.0
        # (scoring plain platform slabs like open area was tried 2026-11-26 and dropped: PROP-26-11-0006 at its given
        #  width then took +100 m3 of tank instead of a slab, and the strip under the sump of a two-row 30 x 30 m
        #  block stayed anyway - that row is as deep as the biological tanks)
    return ex_


def _cells_ok(p_):
    """candidate filter: no cell thinner than 0.5 m, no notch eating its cell, and every cell inside the block (the
    'front' reject mode could push the RO column below a two-row band; such a candidate used to lose on tank excess
    and won once the client-area trim lowered the excess - 2026-11-25)"""
    B_ = p_.get("block") or {}
    Wb_, Hb_ = float(B_.get("W") or 1e9), float(B_.get("H") or 1e9)
    for u in p_["units"]:
        for r in u.get("rects") or []:
            if r["w"] < 0.5 or r["h"] < 0.5:
                return False
            for nw, nh in (r.get("notches") or {}).values():
                if nw >= r["w"] - 0.3 or nh >= r["h"] - 0.3:
                    return False
            if u.get("key") != "mee" and (r["x"] < -0.01 or r["y"] < -0.01 or r["x"] + r["w"] > Wb_ + 0.01 or r["y"] + r["h"] > Hb_ + 0.01):
                return False
    return True


def _site_key(plan, need_L, need_W, base, exc=0.0):
    """sort key of a layout candidate (smaller = better) under the client's area: candidates inside the area first,
    the smallest OCCUPIED AREA + EXC_W x tank excess winning (user 2026-11-27: the standard layout's area is the
    benchmark - changing the length / width must change the geometry, never grow the total area; ranking fitting
    candidates by length alone let a short, fat row full of slabs win a square 32 x 32 m site); then those too long
    (shortest first), then those too wide (least over the width first). After a search `_full_width_pick()` moves
    the choice to the deepest of the near-best candidates (the full given width)."""
    L, W = _site_dims(plan)
    if not (L or W):
        return (0, base, base)
    if W and need_W > W + 1e-6:
        return (2, round(need_W - W, 3), need_L)
    if L and need_L > L + 1e-6:
        return (1, round(need_L, 3), base)
    return (0, round(need_L * need_W + EXC_A * exc, 2) if W else base, base)


def _full_width_pick(plan, cands, tol=0.05, full=False):
    """user 2026-11-26 ("give the full width to create the layout", after a 16 m width gave a 15.77 m deep block):
    with a width given, among the candidates inside the area whose area score (key[1] = area + EXC_W x tank
    excess) is within `tol` of the best, the deepest one (nearest the full given width) wins - never at the
    price of a much bigger block or stretched tanks (PROP-26-11-0006 would turn into a 41.7 m square, 0059 gain
    80 m3 of tank). With both L and W given this keeps the free space on ONE side of the layout (user 2026-11-27:
    "free space only left or right, not top / bottom / two sides"): the area tolerance keeps the fat stretched
    blocks out, the deepest of the near-best candidates uses the full given width. cands = [(key, need_W, need_L,
    obj)]; None = keep the best."""
    L, W = _site_dims(plan)
    fit = [c for c in cands if c[0][0] == 0]
    if not W or not fit:
        return None
    if full:
        # the full given width first - the deepest fitting candidate, the least area / tank excess among those
        # within 0.1 m of it; no top strip, whatever the area tolerance says.  Both L and W given (user
        # 2026-11-30: "fixed width of 25 m, minimum possible utilized length, free space only on the right") and
        # a width alone with the length auto (user 2026-12-03: "free space never at the top of the layout, only
        # left or right - should be drawn to the full given width") follow the same rule.
        # (not for the two-row folds: rows of different length would only leave a notch, not a full-height block)
        deepest = max(c[1] for c in fit)
        near = [c for c in fit if c[1] >= deepest - 0.1]
        return min(near, key=lambda c: c[0][1])[3]
    best_v = min(c[0][1] for c in fit)
    near = [c for c in fit if c[0][1] <= best_v * (1.0 + tol) + 0.3]
    return max(near, key=lambda c: (round(c[1], 2), -c[0][1]))[3]


def _site_check(plan, need_L, need_W, below=0.0):
    """fit check + the free space left in the client's area. `below` = m taken under the block (outside clarifier)."""
    site = plan.get("site")
    if not site:
        return
    L, W = _f(site.get("L")), _f(site.get("W"))
    need_L, need_W = round(need_L, 2), round(need_W, 2)
    oL = max(0.0, need_L - L) if L else 0.0
    oW = max(0.0, need_W - W) if W else 0.0
    fits = oL <= 0.005 and oW <= 0.005
    x0, y0 = -SITE_PAD, -SITE_PAD - below
    free = []
    if fits:
        if L and L - need_L >= 0.5:                    # beyond the layout's end — full site height (user: free space left/right only, not top)
            free.append(dict(x=round(x0 + need_L, 3), y=round(y0, 3), w=round(L - need_L, 3), h=round(W or need_W, 3)))
        elif W and W - need_W >= 0.5:                  # only when no L spare: strip above the layout (user 2026-11-28: no top strip when right strip exists)
            free.append(dict(x=round(x0, 3), y=round(y0 + need_W, 3), w=round(need_L, 3), h=round(W - need_W, 3)))
    if fits:
        fa = sum(f_["w"] * f_["h"] for f_ in free)
        msg = "fits" + (f", free space {fa:.0f} m2" if free else "")
    else:
        why = []
        if oW > 0.005:
            why.append(f"width {need_W:.1f} m needed ({oW:.1f} m more)")
        if oL > 0.005:
            why.append(f"length {need_L:.1f} m needed ({oL:.1f} m more)")
        # identify limiting units for a clearer diagnostic
        rows_ = plan.get("block", {}).get("rows") or []
        lr_ = plan.get("layout_rows") or 1
        if oL > 0.005 and lr_ in (1, 2, "sample") and plan.get("units"):
            by_row = {}
            for u in plan.get("units") or []:
                for r in u.get("rects") or []:
                    rx = round(float(r["x"]) + float(r["w"]), 2)
                    by_row.setdefault(u["key"], 0)
                    by_row[u["key"]] = max(by_row[u["key"]], rx)
            top2 = sorted(by_row.items(), key=lambda kv: -kv[1])[:3]
            if top2:
                detail = ", ".join(f"{k}={v:.2f} m" for k, v in top2)
                why.append(f"widest units: {detail}")
        msg = "Space is not sufficient: " + ", ".join(why)
    site.update(need_L=need_L, need_W=need_W, fits=fits, fits_rotated=False, x0=round(x0, 3), y0=round(y0, 3),
                draw_L=round(L or need_L, 2), draw_W=round(W or need_W, 2),
                spare_L=round(L - need_L, 2) if L else None, spare_W=round(W - need_W, 2) if W else None,
                free=free, msg=msg)


# every tank at its calculated volume + a small cushion (user 2026-11-20: "all system creation and arrangements based on
# calculation only, no extra value from the calculation; add a cushion of 2 or 3 m3")
SB_MIN_H = 2.5           # m: least band height under the RO tanks that takes sludge units (critical case, 2026-11-24)
SB_MAX_H = 8.0           # m: deepest such band in a client's area (deeper would stretch the press / store, 2026-11-26)
DEW_MIN_H = 5.0          # m: screw press area depth in a client's area (the press, poly unit and pump sets, 2026-11-26)
AREA_MAX = 2.0           # press / store cell up to this x its size in a client's area (else the candidate is dropped;
                         # the 30 x 30 m drawing had the store at 2.7 x - user 2026-11-26)
SB_OVER_MAX = 1.2        # m: the RO skid / CIP floor may run on over the band by at most this depth
# m: least width of a low screw press area (band under the RO tanks): 0.25 + pump column 1.5 + 0.15 + poly unit
# 1.07 + 0.2 + screw press standing 0.66 + 0.25 (sheet: civil_ga_sheet dewatering_area, user 2026-11-25)
DEW_EQ_W = 4.1
CUSHION_MAX, CUSHION = 3.0, 2.0          # m3 over the calculated volume: allowed / kept when a cell is cut back
TRIM_SKIP = ("daf", "screener", "mbr", "dt", "lft", "clar", "mee", "svc")   # nested / true-size units
TRIM_MIN = 1.0           # m: a cut-back tank keeps at least this width
FILL_MAX = None          # a cell up to this x the calculated area is filled by the tank; None = always (user
                         # 2026-11-23, twice: "don't create free space" - the tank takes its whole cell, the schedule
                         # note says how far it is over its calculated volume)


def trim_tanks(plan, t, annotate=None):
    """A tank cell the packer made bigger than its calculated volume + CUSHION_MAX is cut back to the calculated
    volume + CUSHION, from sides without corner notches (the longer side first, a second side if the first cannot
    give it all); the strip it frees (beyond the new wall) becomes a platform slab - never a bigger tank, never an
    open area. The lifting sump with the DAF standing in it keeps its size (the DAF row + access set it)."""
    ov = plan.setdefault("overlays", [])
    daf_in_sump = any(v["key"] == "daf" and v.get("nested") == "lift" for v in plan["units"])
    # client's area given (user 2026-11-25: "utilize the required area, the remaining is free space - don't use it
    # expanding the tank area"): a tank never fills a cell the given width / length forced bigger than its calculated
    # volume - it is cut back and the strip (1 m or more, no slivers) is a platform slab
    site_on = any(_site_dims(plan))
    for u in plan["units"]:
        if u["key"] in TRIM_SKIP or u.get("kind") not in ("tank", "hopper") or not u.get("H") or not u.get("rects"):
            continue
        if (u["key"] == "lift" and daf_in_sump) or u.get("no_trim"):
            continue
        H = float(u["H"])
        n = len(u["rects"])
        calc = float(u["area"]) * int(u.get("qty") or 1) / n if n != int(u.get("qty") or 1) else float(u["area"])
        cut_any = 0.0
        for r in u["rects"]:
          for _pass in range(3):
            a = cell_area(r)
            if (a - calc) * H <= CUSHION_MAX:
                break
            ex = a - (calc + CUSHION / H)
            r.setdefault("zone", [r["x"], r["y"], r["w"], r["h"]])   # the cell before the cut: slab floor for equipment
            nch = set((r.get("notches") or {}).keys())
            sides = []
            if r["h"] >= r["w"]:
                sides += [s for s, bad in (("bottom", {"bl", "br"}), ("top", {"tl", "tr"})) if not nch & bad]
            sides += [s for s, bad in (("right", {"tr", "br"}), ("left", {"tl", "bl"})) if not nch & bad]
            if r["h"] < r["w"]:
                sides += [s for s, bad in (("bottom", {"bl", "br"}), ("top", {"tl", "tr"})) if not nch & bad]
            # an open area unit (screw press / chemical store / service area) directly under or over the tank, the
            # same width: cut that side first and give the strip to the area - no slab sliver left beside the tank
            # (user 2026-11-23: "what is this?" - a 1.3 m platform slab beside a cut-back thickener)
            nb_area = None
            for v in plan["units"]:
                if v.get("kind") != "area" or not v.get("rects"):
                    continue
                for q in v["rects"]:
                    if abs(q["x"] - r["x"]) < 0.05 and abs(q["w"] - r["w"]) < 0.05:
                        if abs(q["y"] + q["h"] + t - r["y"]) < 0.05:
                            nb_area = ("bottom", v, q)
                        elif abs(r["y"] + r["h"] + t - q["y"]) < 0.05:
                            nb_area = ("top", v, q)
            # no free space from a cut-back (user 2026-11-23: "don't create free space, match that area with the
            # nearby tanks"): a tank is only cut back when the strip joins the open area beside it; otherwise it
            # keeps its cell and the schedule says how much it is over its calculated volume
            # (a cell far bigger than the tank - the filtration room floor sized for the 7 m RO skid, CIP and dosing
            # - still gets the tank cut back: the rest is that equipment floor, not a tank 3 - 5 x its volume)
            if nb_area and nb_area[0] in sides:
                sides = [nb_area[0]]
            elif (FILL_MAX is None or a <= calc * FILL_MAX) and not site_on:
                r.pop("zone", None)
                if annotate and (a - calc) * H > CUSHION_MAX:
                    annotate(u, f"fills its cell of the block ({(a - calc) * H:.0f} m3 over its calculated volume)")
                break
            done_ = False
            for s in sides:
                span = r["w"] if s in ("bottom", "top") else r["h"]
                keep = (r["h"] if s in ("bottom", "top") else r["w"])
                nk_ = max((nw_ if s in ("left", "right") else nh_) for nw_, nh_ in (r.get("notches") or {"_": (0.0, 0.0)}).values())
                d = min(ex / span, keep - max(TRIM_MIN, nk_ + 0.5))
                if d < 0.05 or (site_on and not (nb_area and s == nb_area[0]) and d - t < 1.0):
                    continue
                if s == "bottom":
                    strip = (r["x"], r["y"], r["w"], d - t)
                    r["y"], r["h"] = round(r["y"] + d, 3), round(r["h"] - d, 3)
                elif s == "top":
                    strip = (r["x"], r["y"] + r["h"] - d + t, r["w"], d - t)
                    r["h"] = round(r["h"] - d, 3)
                elif s == "right":
                    strip = (r["x"] + r["w"] - d + t, r["y"], d - t, r["h"])
                    r["w"] = round(r["w"] - d, 3)
                else:
                    strip = (r["x"], r["y"], d - t, r["h"])
                    r["x"], r["w"] = round(r["x"] + d, 3), round(r["w"] - d, 3)
                if r.get("lab"):                                   # label box clipped to the smaller cell
                    lx, ly, lw, lh = r["lab"]
                    x0_, y0_ = max(lx, r["x"]), max(ly, r["y"])
                    x1_, y1_ = min(lx + lw, r["x"] + r["w"]), min(ly + lh, r["y"] + r["h"])
                    r["lab"] = [round(x0_, 3), round(y0_, 3), round(x1_ - x0_, 3), round(y1_ - y0_, 3)] if (x1_ - x0_ > 1.0 and y1_ - y0_ > 1.0) else None
                    if not r["lab"]:
                        r.pop("lab")
                if nb_area and s == nb_area[0]:
                    # the strip joins the open area unit beside it (its wall moves to the tank's new face)
                    v_, q_ = nb_area[1], nb_area[2]
                    if s == "bottom":
                        q_["h"] = round(q_["h"] + d, 3)
                    else:
                        q_["y"], q_["h"] = round(q_["y"] - d, 3), round(q_["h"] + d, 3)
                    v_["L"], v_["W"] = q_["w"], q_["h"]
                    v_["area"] = round(q_["w"] * q_["h"], 1)
                    if annotate:
                        annotate(v_, f"+ {d * span:.1f} m2 freed by the {u['name'].lower()} at its calculated size")
                elif strip[2] >= 0.15 and strip[3] >= 0.15:
                    ov.append(dict(kind="slab", name="Platform slab", x=round(strip[0], 3), y=round(strip[1], 3),
                                   w=round(strip[2], 3), h=round(strip[3], 3)))
                cut_any += d * span * H
                done_ = True
                break
            if not done_:
                break
        if cut_any:
            r0 = u["rects"][0]
            if u["key"] not in ("mbr", "svc"):
                u["L"], u["W"] = r0["w"], r0["h"]
            if annotate:
                annotate(u, f"at its calculated volume + {CUSHION:g} m3 ({cut_any:.0f} m3 of packing space is a platform slab)")


# two-row block (user 2026-11-21 sample sketch, order kept): top row = inlet (screener + lifting sump with the DAF),
# printing units, biological tanks (DT / clarifier feed tank in their corners) and the circular clarifier in its own
# square cell at the right end; bottom row = equalization tank (under the sump: the DAF outlet feeds it), sludge units
# (SRS / CRS / thickener, press, chemical bulk storage), MBR / RO tanks and the pump room at the right end
ROW_TOP = ("screener", "ogt", "lift", "daf", "nt", "dt", "bio", "lft", "anox", "clar")
ROW_GROUPS = (("printing", ("pscr", "plift", "pstrip", "pph", "pva")),     # either row - the one giving the smaller block
              ("sludge", ("srs", "crs", "thick", "dew", "bulk")),
              ("lam_grp", ("lam",)))        # allow lamella settler in either row (user 2026-11-28: not an engineering constraint)
ORDER_TOP = ["c1", "cp", "c4", "cd", "c2", "c3", "cc"]
ORDER_BOT = ["c1", "c4", "cp", "ca", "cb", "c5", "c3"]
# WTT sample 04 fold (user 2026-11-27): the equalization tank joins the inlet column in the TOP row (the sump nests
# in its corner); the bottom row runs RO / MBR + pump room | lamella / SRS / CRS / thickener | press / chemical store
ORDER_BOT2 = ["cz", "ca", "cb", "c3", "c4", "c5", "cp", "c1"]   # cz = chemical store, c5 = press (2026-12-04 sample)


def rows2_wanted(plan):
    """the two-row layout: a plant with biological tanks, an equalization tank and a circular clarifier (ERP proposal),
    unless the Civil option layout is 'row' (one row) or 'compact'"""
    o = plan.get("options") or {}
    keys = {u["key"] for u in plan.get("units") or []}
    if str(o.get("layout") or "standard") not in ("standard", "rows2") or plan.get("mf_scheme"):
        return False
    has_clar = bool(plan.get("clarifier")) or "clar" in keys
    return str(o.get("layout")) == "rows2" or (has_clar and "bio" in keys and "eqt" in keys)


def layout_rows2(plan):
    import copy as _cp
    t = plan["wall"]
    opts0 = dict(plan.get("options") or {})
    opts0.pop("_Hb", None)
    plan["options"] = opts0
    units0 = [u for u in plan["units"] if u["key"] != "svc" and not u["key"].startswith("open")]
    for u in units0:                                   # a clarifier cell already in the plan: its cell from its dia
        if u["key"] == "clar" and u.get("D"):          # (the dia may have been edited in the schedule)
            u["L"] = u["W"] = round(float(u["D"]) + 2 * float(u.get("wall") or 0.3) + 1.0, 2)
            u["area"] = round(u["L"] * u["W"], 1)
            u["vol"] = round(math.pi / 4.0 * float(u["D"]) ** 2 * float(u.get("H") or CLAR_SWD), 1)
    cl = plan.get("clarifier")
    if cl and not any(u["key"] == "clar" for u in units0):       # the round clarifier becomes a cell of the block
        side = round(float(cl["D"]) + 2 * float(cl.get("wall") or 0.3) + 1.0, 2)
        units0.append(dict(key="clar", name=cl.get("name") or "Circular Clarifier", kind="tank", L=side, W=side,
                           H=float(cl.get("H") or CLAR_SWD), qty=1, area=round(side * side, 1), D=float(cl["D"]),
                           wall=float(cl.get("wall") or 0.3), vol=cl.get("vol"), civil="RCC round tank in its cell",
                           note=(cl.get("note") or "").replace("; round RCC tank below the block", "") + "; in its cell of the block",
                           clar_src=cl.get("src")))
    order0 = [u["key"] for u in units0]
    keys0 = {u["key"] for u in units0}

    def band(us, order, Hb_try):
        p_ = _cp.deepcopy(plan)
        p_["units"] = _cp.deepcopy(us)
        p_.pop("clarifier", None)
        p_["options"] = dict(opts0, _Hb=round(Hb_try, 3), _col_order=order)
        return _layout_block_core(p_)

    ok = _cells_ok
    groups = [(nm, set(ks) & keys0) for nm, ks in ROW_GROUPS if set(ks) & keys0]
    best, best_s = None, (9,)
    cands_ = []
    site_on = any(_site_dims(plan))
    mee_x = (2.0 + 7.0) if "mee" in keys0 else 0.0
    for mask in range(2 ** (len(groups) + (1 if site_on else 0))):   # each movable group in the top or the bottom row
        row_top = set(ROW_TOP)
        # the WTT sample 04 fold (user 2026-11-27, 32 x 32 m "this arrangement wrong"): the EQ joins the inlet
        # column in the top row (the sump nests in its corner) and the bottom row starts with the RO / MBR group
        eqt_top = bool(mask >> len(groups) & 1)
        # inlet_group="one": the equalization tank must stay in the inlet column with the lifting sump
        if not eqt_top and str(opts0.get("inlet_group") or "auto").lower() in ("one", "together"):
            continue
        if eqt_top:
            row_top.add("eqt")
        order_bot = ORDER_BOT2 if eqt_top else ORDER_BOT
        for i_, (nm, ks) in enumerate(groups):
            if mask >> i_ & 1:
                row_top |= ks
        if "dew" not in row_top and "dew" in keys0 and (row_top & set(PRN_KEYS)) and not (row_top & {"bulk", "thick"}):
            row_top.add("dew")                         # the press area goes under the printing units (fills that column)
        # the lamella settler goes with the sludge units (user 2026-12-04 sample image 192): its band stands at the
        # head of their column, so a fold that puts them in different rows cannot draw that arrangement
        if (str(opts0.get("sludge_form") or "auto").lower() != "stack" and "lam" in keys0 and "dew" in keys0
                and ("lam" in row_top) != ("dew" in row_top)):
            continue
        top_u = [u for u in units0 if u["key"] in row_top]
        bot_u = [u for u in units0 if u["key"] not in row_top]
        if not bot_u or (not eqt_top and not any(u["key"] == "eqt" for u in bot_u)):
            continue
        try:
            nat_t = float(band(top_u, ORDER_TOP, 0.0).get("_Hb_nat") or 10.0)
            nat_b = float(band(bot_u, order_bot, 0.0).get("_Hb_nat") or 10.0)
        except Exception:
            continue
        tops, bots = [], []
        for i in range(45 if site_on else 21):         # a client's area: a wider range of row heights
            f_ = (0.3 if site_on else 0.45) + 0.05 * i
            for us, order, nat, acc in ((top_u, ORDER_TOP, nat_t, tops), (bot_u, order_bot, nat_b, bots)):
                try:
                    r_ = band(us, order, nat * f_)
                except Exception:
                    continue
                if ok(r_):
                    acc.append(r_)
        W_site = _site_dims(plan)[1]
        if W_site:                                         # the given width exactly: the top row takes what is left
            for pb_ in bots:
                try:
                    r_ = band(top_u, ORDER_TOP, W_site - 2 * SITE_PAD - pb_["block"]["H"] + t - 2 * t)
                except Exception:
                    continue
                if ok(r_):
                    tops.append(r_)
        for pt_ in tops:
            for pb_ in bots:
                W_ = max(pt_["block"]["W"], pb_["block"]["W"])
                H_ = pt_["block"]["H"] + pb_["block"]["H"] - t
                asp = W_ / max(1e-6, H_)
                ex_ = tank_excess(pt_) + tank_excess(pb_)                # tanks over their calculation (2026-11-24)
                # (a penalty on rows of different length was tried 2026-12-04 and dropped: the pocket beside the
                #  biological tanks is already inside the bounding box, and every balanced fold stretched tanks)
                s_ = W_ * H_ * (1.0 + 0.25 * abs(asp - 2.0)) + EXC_W * ex_   # smallest block, about 2 : 1 (the sample)
                s_ = _site_key(plan, W_ + mee_x + 2 * SITE_PAD, H_ + 2 * SITE_PAD, s_, ex_)
                cands_.append((s_, H_ + 2 * SITE_PAD, W_ + mee_x + 2 * SITE_PAD, (pt_, pb_), eqt_top,
                               round(abs(pt_["block"]["W"] - pb_["block"]["W"]), 3)))
                if s_ < best_s:
                    best, best_s = (pt_, pb_), s_
    # the sample 04 fold wins whenever it lies inside the area (user 2026-11-27: "refer image 04, this arrangement
    # wrong" - the EQ-in-the-bottom-row fold scored a little smaller but was rejected)
    if site_on and any(c[0][0] == 0 and c[4] for c in cands_):
        cands_ = [c for c in cands_ if c[4]]
        best = min((c for c in cands_ if c[0][0] == 0), key=lambda c: c[0])[3]
    # both rows the same length (user 2026-12-04: "the sump / EQ / biological tanks should match the full length
    # of the area, the width reduced to suit"): a fold that leaves a pocket beside the shorter row is dropped
    # whenever one without it fits, even where the even rows cost some tank area
    if site_on and any(c[0][0] == 0 and c[5] <= 0.6 for c in cands_):
        cands_ = [c for c in cands_ if c[5] <= 0.6]
        best = min((c for c in cands_ if c[0][0] == 0), key=lambda c: c[0])[3]
    # (forcing the full depth with both L and W given was tried 2026-12-04 and again 2026-12-05 and reverted both
    #  times: it re-proportions every cell and loses the arrangement the user has fixed - image 208)
    best = _full_width_pick(plan, cands_) or best
    # both L and W given and the pick is short of the full width (user 2026-12-08, PROP-26-11-0084 at 30 x 30: a
    # 26.97 m deep block left a band at the top and two free strips): take the full-depth fold when one fits.
    # Only a FALLBACK - a fold already at the full width (the fixed 0111 30 x 30 sheet) keeps its pick.
    L_s, W_s = _site_dims(plan)
    if best and site_on and L_s and W_s and L_s < 1e5:
        d_best = next((c[1] for c in cands_ if c[3] is best), None)
        if d_best is not None and d_best < W_s - 0.1 and any(c[0][0] == 0 and c[1] >= W_s - 0.1 for c in cands_):
            best = _full_width_pick(plan, cands_, full=True) or best
    if not best:
        return None
    pt_, pb_ = best
    Wt, Wbo = pt_["block"]["W"], pb_["block"]["W"]
    Ht, Hbo = pt_["block"]["H"], pb_["block"]["H"]
    W_ = max(Wt, Wbo)
    dy = Hbo - t                                       # top row over the bottom one, the middle wall shared

    def shift(d, dy_):
        d["y"] = round(d["y"] + dy_, 3)
        if d.get("lab"):
            d["lab"] = [d["lab"][0], round(d["lab"][1] + dy_, 3), d["lab"][2], d["lab"][3]]
        if d.get("zone"):
            d["zone"] = [d["zone"][0], round(d["zone"][1] + dy_, 3), d["zone"][2], d["zone"][3]]
    by_key = {}
    for u in pt_["units"]:
        for r in u.get("rects") or []:
            shift(r, dy)
        if u.get("access"):
            a_ = u["access"]
            u["access"] = [a_[0], round(a_[1] + dy, 3), a_[2], round(a_[3] + dy, 3)]
        by_key[u["key"]] = u
    for u in pb_["units"]:
        by_key.setdefault(u["key"], u)
    ov = []
    for o in pt_.get("overlays") or []:
        if all(k in o for k in ("x", "y", "w", "h")):
            if o.get("kind") == "walk" and o["y"] < t - 0.01:           # walkway under the top row: on the middle wall
                continue
            o = dict(o, y=round(o["y"] + dy, 3))
        ov.append(o)
    for o in pb_.get("overlays") or []:
        if all(k in o for k in ("x", "y", "w", "h")) and o.get("kind") == "walk" and o["y"] + o["h"] > Hbo - t + 0.01:
            continue                                                     # walkway over the bottom row: middle wall
        ov.append(o)
    short_free = []
    for (Wr, y0_, h_) in ((Wt, dy + t, Ht - 2 * t), (Wbo, t, Hbo - 2 * t)):
        if W_ - Wr >= 0.3:
            if site_on:
                # in a client's area the end of the shorter row is ground outside the tanks, part of the free
                # space at the block's right (user 2026-11-27: free space at one side, no concrete slabs)
                # (a sliver under 0.5 m is no free space: _right_wall_fix closes it - user 2026-12-08, "0.07 x 12.11")
                if W_ - Wr - t < 0.5:
                    continue
                short_free.append(dict(x=round(Wr + t, 3), y=round(y0_ - t, 3), w=round(W_ - Wr - t, 3), h=round(h_ + 2 * t, 3)))
            else:                                                        # the shorter row ends in a platform slab
                ov.append(dict(kind="slab", name="Platform slab", x=round(Wr, 3), y=round(y0_, 3), w=round(W_ - Wr - t, 3), h=round(h_, 3)))
    out = dict(pb_)
    out["units"] = [by_key[k] for k in order0 if k in by_key and by_key[k].get("rects")] + \
                   [u for k, u in by_key.items() if k not in order0 and u.get("rects")]
    out["overlays"] = ov
    out.pop("clarifier", None)
    out["block"] = dict(W=round(W_, 2), H=round(Ht + Hbo - t, 2), wall=t, cols=[], rows=[round(Ht, 2), round(Hbo, 2)])
    out["layout_rows"] = 2
    out["options"] = dict(opts0)
    rl = [f"{u['ret_name']} {float(u['hrs']):g} h" for u in out["units"] if u.get("ret_name") and u.get("hrs")]
    cu = by_key.get("clar")
    if cu:
        rl.append(f"Clarifier dia {float(cu['D']):g} m")
    out["retention"] = rl
    mee = by_key.get("mee")
    if mee and mee.get("rects"):                                         # MEE strip right of the whole block
        mee["rects"] = [dict(x=round(W_ + 2.0, 3), y=0.0, w=mee["L"], h=round(out["block"]["H"], 3))]
    _site_check(out, W_ + (2.0 + 7.0 if mee else 0.0) + 2 * SITE_PAD, out["block"]["H"] + 2 * SITE_PAD)
    s_ = out.get("site")
    if s_ and s_.get("fits") and short_free:
        s_.setdefault("free", []).extend(short_free)
        fa_ = sum(f_["w"] * f_["h"] for f_ in s_["free"])
        s_["msg"] = "fits" + (f", free space {fa_:.0f} m2" if s_["free"] else "")
    n = 0                                                                 # schedule numbers in process order
    for u in out["units"]:
        n += 1
        u["no"] = n
        u["sno"] = f"{n:02d}"
        u["snos"] = [f"{n:02d}{chr(97 + k)}" for k in range(len(u["rects"]))] if len(u["rects"]) > 1 else [u["sno"]]
    return out


# ------------------------------------------------------------------ the WTT sample arrangement (user 2026-11-21 sketch)
# top row: inlet group (printing screener over the top, main screener as a strip down the left edge, printing lifting
# sump | pH correction / ammonia stripper, PVA lamella settler, lifting sump | distribution tank), biological tank
# (clarifier feed tank + SRS in its top-right corner), circular clarifier in its square cell; bottom row: DAF tank
# (standing up into the lifting sump), equalization tank, RO permeate over the RO reject / MEE feed tank, RO feed +
# MBR backwash over the RO / MBR pump room, CRS lamella + sludge thickener over the MBR buffer (MBR tanks I / II in its
# corner), screw press area, chemical bulk storage (not in the sketch - added as usual)
SAMPLE_KEYS = {"screener", "lift", "daf", "pscr", "plift", "pph", "pstrip", "pva", "dt", "bio", "lft", "srs", "clar",
               "eqt", "roperm", "rorej", "rofeed", "bw", "pump", "crs", "thick", "mbrbuf", "mbr", "dew", "bulk"}
DAF_IN = 1.0            # m the DAF tank stands into the lifting sump (its inlet end), as in the sketch
DAF_PUMP_W = 1.6        # m strip beside the DAF for its sludge / recirculation pump sets
DAF_ACC = 1.2           # m access space in front of (left of) the DAF (user 2026-11-21 mark-up)


def _clar_cell(plan, units):
    """the circular clarifier as a square cell unit of the block (key 'clar'), its cell from its dia"""
    for u in units:
        if u["key"] == "clar" and u.get("D"):
            u["L"] = u["W"] = round(float(u["D"]) + 2 * float(u.get("wall") or 0.3) + 1.0, 2)
            u["area"] = round(u["L"] * u["W"], 1)
            u["vol"] = round(math.pi / 4.0 * float(u["D"]) ** 2 * float(u.get("H") or CLAR_SWD), 1)
    cl = plan.get("clarifier")
    if cl and not any(u["key"] == "clar" for u in units):
        side = round(float(cl["D"]) + 2 * float(cl.get("wall") or 0.3) + 1.0, 2)
        units.append(dict(key="clar", name=cl.get("name") or "Circular Clarifier", kind="tank", L=side, W=side,
                          H=float(cl.get("H") or CLAR_SWD), qty=1, area=round(side * side, 1), D=float(cl["D"]),
                          wall=float(cl.get("wall") or 0.3), vol=cl.get("vol"), civil="RCC round tank in its cell",
                          note=(cl.get("note") or "").replace("; round RCC tank below the block", "") + "; in its cell of the block",
                          clar_src=cl.get("src")))
    return units


def layout_sample(plan):
    import copy as _cp
    t = plan["wall"]
    opts = dict(plan.get("options") or {})
    for k_ in ("_Hb", "_col_order"):
        opts.pop(k_, None)
    units = [_cp.deepcopy(u) for u in plan["units"] if u["key"] != "svc" and not u["key"].startswith("open")]
    units = _clar_cell(plan, units)
    for u in units:
        for k_ in ("rects", "nested", "access", "no", "sno", "snos"):
            u.pop(k_, None)
        if "note0" in u:
            u["note"] = u.pop("note0")
    U = {u["key"]: u for u in units}
    if not {"bio", "eqt", "clar", "lift"} <= set(U) or set(U) - SAMPLE_KEYS:
        return None
    A = lambda k: float(U[k]["area"]) if k in U else 0.0
    Q = float(plan.get("Q") or 0.0)

    def dims(k, long_first=True):
        u = U[k]
        a, b = float(u["L"]), float(u["W"])
        return (max(a, b), min(a, b)) if long_first else (min(a, b), max(a, b))
    # ---- fixed pieces
    ws_, ls_ = (dims("screener")[1], dims("screener")[0]) if "screener" in U else (0.0, 0.0)
    h1, l1 = (dims("pscr")[1], dims("pscr")[0]) if "pscr" in U else (0.0, 0.0)
    dtw = max(DT_MIN_W, math.sqrt(A("dt") * 1.1)) if "dt" in U else 0.0
    dth = A("dt") / dtw if dtw else 0.0
    dafu = U.get("daf")
    n_daf = int(dafu.get("qty") or 1) if dafu else 0
    if dafu:
        dafu["L"], dafu["W"] = dims("daf")
    oL = (dafu["L"] + 2 * DAF_WALL) if dafu else 0.0
    oW = (dafu["W"] + 2 * DAF_WALL) if dafu else 0.0
    wD = n_daf * oW + max(0, n_daf - 1) * DAF_SEP
    c = float(U["clar"]["L"])
    n_bio = int(U["bio"].get("qty") or 1)
    sq = lambda k: (math.sqrt(A(k)), A(k) / math.sqrt(A(k))) if k in U and A(k) > 0 else (0.0, 0.0)
    lw_, lh_ = (2.0, A("lft") / 2.0) if "lft" in U else (0.0, 0.0)
    sw_, sh_ = (2.0, A("srs") / 2.0) if "srs" in U else (0.0, 0.0)
    wn = max(lw_, sw_)
    hn = lh_ + (t + sh_ if sh_ else 0.0)
    notch_b = (wn + t, hn + t) if wn else None
    # distribution tank cut into the biological tank's bottom-left corner (standard alignment, user 2026-11-21)
    notch_dt = (dtw + t, dth + t) if dtw else None
    a_dt = notch_dt[0] * notch_dt[1] if notch_dt else 0.0
    prn = [k for k in ("plift", "pph", "pstrip") if k in U]

    def cluster(Ht, wL):
        """inlet group of width wL in a top row of height Ht (the sketch, user 2026-11-21): printing screener over
        the printing lifting sump with the pH correction tank / ammonia stripper beside both at the right; the PVA
        lamella settler across the group right of the main screener strip; the lifting sump (round the strip's foot
        and the DAF's inlet end) beside the distribution tank. Every row fills the group's width."""
        # the right-hand column (user 2026-11-21 mark-up): the pH correction tank down the whole group beside the
        # printing screener / printing lifting sump / PVA settler, the ammonia stripper on a slab at its top
        rc = "pph" in U or "pstrip" in U
        wc, h2, h3, wa, h_rc = 0.0, 0.0, 0.0, wL, 0.0
        for _ in range(12):
            wa = wL - (t + wc if wc else 0.0)
            # rows at their tanks' exact areas across the group (user 2026-11-21: no free space in the PVA row)
            if "plift" in U:
                h2 = max(1.0, A("plift") / max(0.5, wa - ws_ - t))
            elif rc:
                h2 = 1.0
            h12 = (h1 + t if h1 else 0.0) + h2
            h3 = max(1.0, A("pva") / max(0.5, wa - ws_ - t)) if "pva" in U else 0.0
            h_rc = h12 + (t + h3 if h3 else 0.0)
            if "pph" in U:
                wc_n = max(STRIP_DIA if "pstrip" in U else 0.0, A("pph") / max(0.5, h_rc))
            else:
                wc_n = STRIP_DIA if "pstrip" in U else 0.0
            if abs(wc_n - wc) < 1e-3:
                break
            wc = wc_n
        strip_col = rc
        pva_w = wa - ws_ - t
        used = (h1 + t if h1 else 0.0) + (h2 + t if h2 else 0.0) + (h3 + t if h3 else 0.0)
        h4 = Ht - used
        if h4 < 2.5:
            return None
        wdt = dth_ = 0.0              # the distribution tank is in the biological tank's corner (standard alignment)
        ov_ = ls_ - ((h2 + t if h2 else 0.0) + (h3 + t if h3 else 0.0))   # screener strip's foot in the sump
        n_tl = (ws_ + t, min(ov_, h4 - 1.0) + t) if (ws_ and ov_ > 0.05) else None
        n_bl = None                                    # the DAF stands on top of the sump (user 2026-11-21 mark-up)
        wl = wL - (t + wdt if wdt else 0.0)
        a_l = wl * h4 - (n_tl[0] * n_tl[1] if n_tl else 0.0)
        ok_ = (wl >= max(3.0, ws_ + t + 1.5) and (not h1 or wa >= l1 - 1e-6)
               and (not "plift" in U or wa - ws_ - t >= 1.5) and a_l >= A("lift") - 1e-6)
        return dict(wL=wL, wa=wa, wc=wc, h2=h2, h3=h3, h4=h4, wdt=wdt, dth=dth_, n_tl=n_tl, n_bl=n_bl, wl=wl, ok=ok_,
                    strip_col=strip_col, pva_w=pva_w, h_rc=h_rc)

    def top_band(Ht):
        """the top row at height Ht: (width, placement data) or None"""
        if Ht < c - 1e-6:
            return None
        lo, hi = 3.0, 80.0                                 # the narrowest group whose lifting sump has its area
        cl_hi = cluster(Ht, hi)
        if not cl_hi or not cl_hi["ok"]:
            return None
        for _ in range(50):
            m_ = (lo + hi) / 2
            cm_ = cluster(Ht, m_)
            if cm_ and cm_["ok"]:
                hi = m_
            else:
                lo = m_
        cl = cluster(Ht, hi)
        wL, h2, h3, h4 = cl["wL"], cl["h2"], cl["h3"], cl["h4"]
        wI = wL - ws_ - t
        a_n = notch_b[0] * notch_b[1] if notch_b else 0.0
        if n_bio > 1:
            hb_ = (Ht - t * (n_bio - 1)) / n_bio
            wb = max((A("bio") + a_dt) / hb_, (A("bio") + a_n) / hb_)
        else:
            hb_ = Ht
            wb = (A("bio") + a_n + a_dt) / Ht
        wb = max(wb, (wn + t + 4.0) if wn else 4.0, (dtw + t + 4.0) if dtw else 0.0)
        if notch_b and notch_b[1] >= hb_ - 1.5:
            return None
        if notch_dt and notch_dt[1] >= hb_ - 1.5:
            return None
        if n_bio == 1 and notch_b and notch_dt and notch_b[1] + notch_dt[1] >= hb_ - 0.5 and notch_b[0] + notch_dt[0] >= wb - 0.5:
            return None
        W_ = t + wL + t + wb + t + c + t
        bk_ = None
        if bulk_top:                                      # chemical store at the right end of the top row
            if bt and Ht >= bt[1] - 1e-6:
                bk_ = (bt[0], bt[1])
            elif bt and Ht >= bt[0] - 1e-6:
                bk_ = (bt[1], bt[0])
            else:
                bk_ = (A("bulk") / Ht, Ht)
            W_ += bk_[0] + t
        return W_, dict(Ht=Ht, wI=wI, wL=wL, h2=h2, h3=h3, h4=h4, cl=cl, wb=wb, hb=hb_, bulk=bk_)

    # ---- bottom row
    hp = pump_w(Q) if "pump" in U else 0.0
    if hp and "rofeed" in U and "mbr" in U:              # RO feed + MBR pump sets and the RO skid / CIP / dosing in it
        hp = max(hp, 6.0)
    mL, mW = dims("mbr") if "mbr" in U else (0.0, 0.0)
    n_mbr = int(U["mbr"].get("qty") or 1) if "mbr" in U else 0
    mstack = n_mbr * mW + max(0, n_mbr - 1) * t
    bwL, bwW = dims("bw") if ("bw" in U) else (0.0, 0.0)
    bt = (U.get("bulk") or {}).get("tgt")

    def bot_band(Hb):
        cols = []
        if dafu:
            if Hb < oL - 1e-6:                             # the DAF stands in the bottom row
                return None
            cols.append(("daf", DAF_ACC + wD + t + DAF_PUMP_W))   # access | DAF | strip for its sludge / recirc. pumps
        cols.append(("eqt", max(3.0, A("eqt") / Hb)))
        if "roperm" in U or "rorej" in U:
            ap_, ar_ = A("roperm"), A("rorej")
            w3 = max(2.0, (ap_ + ar_) / max(1.0, Hb - (t if (ap_ and ar_) else 0.0)))
            cols.append(("ro3", w3))
        if "pump" in U or "rofeed" in U:
            ht_ = Hb - (hp + t if hp else 0.0)
            if "rofeed" in U and ht_ < max(2.0, bwW + 0.5):
                return None
            wrf = A("rofeed") / ht_ if "rofeed" in U else 0.0
            w4 = max(5.0, (wrf + (t + bwL if bwL else 0.0)) if wrf else 0.0, A("pump") / hp if hp else 0.0,
                     7.6 if "rofeed" in U else 0.0)       # the RO skid (7 m) + CIP / dosing stand in the pump room
            cols.append(("c4", w4))
        if any(k in U for k in ("crs", "thick", "mbrbuf", "mbr")):
            ks_ = [k for k in ("crs", "thick") if k in U]
            hr = max([1.5] + [math.sqrt(A(k)) for k in ks_]) if ks_ else 0.0
            w5a = sum(A(k) / hr for k in ks_) + t * max(0, len(ks_) - 1) if ks_ else 0.0
            hrem = Hb - (hr + t if hr else 0.0)
            if hrem < max(1.5, mstack + 0.5):
                return None
            w5b = 0.0
            if "mbrbuf" in U or "mbr" in U:
                w5b = max(mL + t + 1.5 if mL else 2.0, (A("mbrbuf") + ((mL + t) * (mstack + t) if mL else 0.0)) / hrem)
            cols.append(("c5", max(w5a, w5b, 2.0), hr))
        if "dew" in U:
            cols.append(("dew", max(4.5, A("dew") / Hb)))
        if "bulk" in U and not bulk_top:
            if bt and Hb >= bt[1] - 1e-6:
                cols.append(("bulk", bt[0], bt[1]))
            elif bt and Hb >= bt[0] - 1e-6:
                cols.append(("bulk", bt[1], bt[0]))
            else:
                cols.append(("bulk", A("bulk") / Hb, Hb))
        W_ = t + sum(c_[1] for c_ in cols) + t * len(cols)
        return W_, dict(Hb=Hb, cols=cols)

    best, best_s = None, (9,)
    cands_ = []
    for bulk_top in ((False, True) if "bulk" in U else (False,)):   # the chemical store in the row that suits best
        tops, bots = [], []
        for i in range(80):
            r_ = top_band(c + 0.25 * i)
            if r_:
                tops.append(r_)
            hb0 = max(3.0, oL if dafu else 0.0, hp + t + 2.5 if hp else 0.0)
            r_ = bot_band(hb0 + 0.25 * i)
            if r_:
                bots.append(r_)
        W_site = _site_dims(plan)[1]
        if W_site:                                         # the given width exactly: the top row takes what is left
            for WB, dB in bots:
                r_ = top_band(W_site - 2 * SITE_PAD - 3 * t - dB["Hb"])
                if r_:
                    tops.append(r_)
        for WT, dT in tops:
            for WB, dB in bots:
                W_ = max(WT, WB)
                H_ = dT["Ht"] + dB["Hb"] + 3 * t
                s_ = W_ * H_ * (1.0 + 0.25 * abs(W_ / H_ - 2.0))
                s_ = _site_key(plan, W_ + 2 * SITE_PAD, H_ + 2 * SITE_PAD, s_)
                cands_.append((s_, H_ + 2 * SITE_PAD, W_ + 2 * SITE_PAD, (WT, dT, WB, dB)))
                if s_ < best_s:
                    best, best_s = (WT, dT, WB, dB), s_
    best = _full_width_pick(plan, cands_) or best
    if not best:
        return None
    WT, dT, WB, dB = best
    W_ = max(WT, WB)
    Ht, Hb = dT["Ht"], dB["Hb"]
    H_ = Ht + Hb + 3 * t
    y0b, y0t = t, t + Hb + t
    ov = []

    def put(key, x, y, w, h, **kw):
        r = dict(x=round(x, 3), y=round(y, 3), w=round(w, 3), h=round(h, 3), **kw)
        U[key].setdefault("rects", []).append(r)
        return r

    def slab(x, y, w, h, name="Platform slab"):
        if w >= 0.3 and h >= 0.3:
            ov.append(dict(kind="slab", name=name, x=round(x, 3), y=round(y, 3), w=round(w, 3), h=round(h, 3)))

    def annotate(u, txt):
        base = u.setdefault("note0", u.get("note") or "")
        u["note"] = (base + "; " if base else "") + txt
    # ---- top row: inlet group (the sketch: every row fills the group's width)
    cl = dT["cl"]
    wI, wL, h2, h3, h4 = dT["wI"], dT["wL"], dT["h2"], dT["h3"], dT["h4"]
    wa, wc = cl["wa"], cl["wc"]
    ytop = y0t + Ht
    h12 = (h1 + t if h1 else 0.0) + h2
    h_rc = cl["h_rc"]
    if wc:                                                   # right-hand column of the group (user 2026-11-21 mark-up):
        xr_ = t + wa + t                                     # the pH correction tank down the whole group, the ammonia
        if "pph" in U:                                       # stripper on a slab at its top (only that part is
            r_ph = put("pph", xr_, ytop - h_rc, wc, h_rc)    # covered - a partly open tank)
            if "pstrip" in U:
                put("pstrip", xr_, ytop - STRIP_DIA, STRIP_DIA, STRIP_DIA, )
                U["pstrip"]["nested"] = "pph"
                slab(xr_, ytop - STRIP_DIA, wc, STRIP_DIA, "Ammonia stripper slab (over the pH correction tank)")
                if h_rc - STRIP_DIA - t >= 1.0:              # the tank's name under the stripper slab
                    r_ph["lab"] = [round(xr_, 3), round(ytop - h_rc, 3), round(wc, 3), round(h_rc - STRIP_DIA - t, 3)]
        elif "pstrip" in U:                                  # a stripper alone: its footprint at the top, slab under it
            put("pstrip", xr_, ytop - STRIP_DIA, STRIP_DIA, STRIP_DIA)
            slab(xr_, ytop - h_rc, wc, h_rc - STRIP_DIA - t)
    y_ = ytop
    if h1:                                                   # printing screener over the top of the group
        put("pscr", t, y_ - h1, wa, h1)
        if wa > l1 + 0.05:
            U["pscr"]["note"] = "trench %.1f x %.2f m (across the group)" % (min(U["pscr"]["L"], U["pscr"]["W"]), wa)
        y_ -= h1 + t
    xI = t + ws_ + t
    if ws_:                                                  # main screener: a strip down the left edge
        ls_e = min(ls_, (y_ - y0t) - 1.0)
        put("screener", t, y_ - ls_e, ws_, ls_e)
    if h2:
        if "plift" in U:
            put("plift", xI, y_ - h2, wa - ws_ - t, h2)
        y_ -= h2 + t
    if h3:
        put("pva", xI, y_ - h3, cl["pva_w"], h3)
        y_ -= h3 + t
    if ws_ and ls_ < (ytop - (h1 + t if h1 else 0.0)) - (y_ + t) - 0.3:   # strip shorter than the rows: slab under it
        slab(t, y_ + t, ws_, (ytop - (h1 + t if h1 else 0.0) - ls_ - t) - (y_ + t))
    nch = {}
    if cl["n_tl"]:
        nch["tl"] = [round(cl["n_tl"][0], 3), round(cl["n_tl"][1], 3)]
    if cl["n_bl"]:
        nch["bl"] = [round(cl["n_bl"][0], 3), round(cl["n_bl"][1], 3)]
    wl_ = cl["wl"]
    r_lift = put("lift", t, y0t, wl_, h4, **(dict(notches=nch) if nch else {}))
    # the lifting sump is the whole bottom row of the inlet group (user 2026-11-21 mark-up, blue): it keeps that
    # cell even where it is bigger than its 4 h volume
    U["lift"]["no_trim"] = True
    a_cell = wl_ * h4 - (cl["n_tl"][0] * cl["n_tl"][1] if cl["n_tl"] else 0.0)
    if (a_cell - A("lift")) * float(U["lift"].get("H") or 4.0) > CUSHION_MAX:
        annotate(U["lift"], f"fills the inlet group's bottom row ({(a_cell - A('lift')) * float(U['lift'].get('H') or 4.0):.0f} m3 over its 4 h volume)")
    # biological tank(s): distribution tank cut into the bottom-left corner (standard alignment, beside the lifting
    # sump), clarifier feed tank + SRS in the top-right corner
    xb, wb, hb_ = t + wL + t, dT["wb"], dT["hb"]
    for i in range(n_bio):
        yb_ = y0t + i * (hb_ + t)
        nch_b = {}
        if i == n_bio - 1 and notch_b:
            nch_b["tr"] = [round(notch_b[0], 3), round(notch_b[1], 3)]
        if i == 0 and notch_dt:
            nch_b["bl"] = [round(notch_dt[0], 3), round(notch_dt[1], 3)]
        r_ = put("bio", xb, yb_, wb, hb_, **(dict(notches=nch_b) if nch_b else {}))
        if n_bio > 1:
            r_["nm"] = f"{U['bio']['name']} - {_roman(i + 1)}"
    if notch_dt:
        r_dt = put("dt", xb, y0t, dtw, dth)
    if notch_b:
        yn_ = ytop
        if "lft" in U:
            put("lft", xb + wb - lw_, yn_ - lh_, lw_, lh_)
            yn_ -= lh_ + t
        if "srs" in U:
            put("srs", xb + wb - sw_, yn_ - sh_, sw_, sh_)
    xc = xb + wb + t
    put("clar", xc, ytop - c, c, c)
    slab(xc, y0t, c, Ht - c - t)
    xe_ = xc + c + t
    if dT.get("bulk"):                                       # chemical store after the clarifier
        bw_, bh_ = dT["bulk"]
        put("bulk", xe_, y0t, bw_, bh_)
        slab(xe_, y0t + bh_ + t, bw_, Ht - bh_ - t)
        xe_ += bw_ + t
    if W_ - xe_ >= 0.3:
        slab(xe_, y0t, W_ - xe_ - t, Ht)
    # blower + panel rooms on the biological tank: upright along its left part (as in the one-row block), the tank's
    # name in its right part clear of the clarifier feed tank / SRS corner
    rb0 = U["bio"]["rects"][0]
    hR = rb0["h"] - 0.4
    # sized from the WTT blower room detail (user 2026-11-25): upright, the panel room at its foot
    wBR, lBR, lPR = blower_room(plan)
    lBR = min(lBR, hR - lPR)
    xR0 = rb0["x"] + (dtw + t if notch_dt else 0.0) + 0.2         # right of the distribution tank in the corner
    if lBR >= 4.0 and rb0["x"] + rb0["w"] - xR0 - wBR >= 3.0:
        ov.append(dict(kind="room", name="Electrical Panel Room", x=xR0, y=rb0["y"] + 0.2, w=wBR, h=lPR))
        ov.append(dict(kind="room", name="Blower Room", x=xR0, y=rb0["y"] + 0.2 + lPR, w=wBR, h=lBR))
        xl_ = xR0 + 0.2 + wBR
        rb0["lab"] = [round(xl_, 3), rb0["y"], round(rb0["x"] + rb0["w"] - (wn + t if wn and n_bio == 1 else 0.0) - xl_, 3), rb0["h"]]
    # ---- bottom row
    x = t
    for col in dB["cols"]:
        k, w = col[0], col[1]
        if k == "daf":
            # 1.2 m access in front of (left of) the DAF; the DAF down in the bottom of its column (user 2026-11-21
            # mark-up: "move the DAF to the free space at the bottom"), the strip for its pumps on its right
            slab(x, y0b, DAF_ACC, Hb, "DAF access slab (1.2 m)")
            xd_ = x + DAF_ACC
            for i in range(n_daf):
                put("daf", xd_ + i * (oW + DAF_SEP), y0b, oW, oL)
            slab(xd_, y0b + oL + t, wD, Hb - oL - t, "DAF platform slab")
            if DAF_PUMP_W >= 0.3:                             # pump strip beside the DAF: its sludge / recirculation pumps
                slab(xd_ + wD + t, y0b, DAF_PUMP_W, Hb, "DAF pump platform slab")
                U["daf"]["pump_strip"] = [round(xd_ + wD + t, 3), round(y0b, 3), round(x + w, 3), round(y0b + Hb, 3)]
        elif k == "eqt":
            put("eqt", x, y0b, w, Hb)
        elif k == "ro3":
            ap_, ar_ = A("roperm"), A("rorej")
            if ap_ and ar_:
                hr_ = max(1.5, ar_ / w)
                put("rorej", x, y0b, w, hr_)
                put("roperm", x, y0b + hr_ + t, w, Hb - hr_ - t)
            elif ap_:
                put("roperm", x, y0b, w, Hb)
            else:
                put("rorej", x, y0b, w, Hb)
        elif k == "c4":
            if hp:
                rp_ = put("pump", x, y0b, w, hp)
                if hp >= 5.5:                                  # name in the middle-left band: pump sets above /
                    rp_["lab"] = [round(x + 0.2, 3), round(y0b + 2.5, 3), round(w * 0.38, 3), 1.6]   # right, RO equipment below
            ht_ = Hb - (hp + t if hp else 0.0)
            yr_ = y0b + (hp + t if hp else 0.0)
            if "rofeed" in U:
                put("rofeed", x, yr_, w - (bwL + t if bwL else 0.0), ht_)
            if bwL:
                put("bw", x + w - bwL, y0b + Hb - bwW, bwL, bwW)
                slab(x + w - bwL, yr_, bwL, ht_ - bwW - t)
        elif k == "c5":
            hr = col[2]
            ks_ = [k_ for k_ in ("crs", "thick") if k_ in U]
            x_ = x
            for j, k_ in enumerate(ks_):
                w_ = A(k_) / hr if j < len(ks_) - 1 else (x + w - x_)
                put(k_, x_, y0b + Hb - hr, w_, hr)
                x_ += w_ + t
            hrem = Hb - (hr + t if hr else 0.0)
            if "mbrbuf" in U:
                put("mbrbuf", x, y0b, w, hrem, **(dict(notches={"bl": [round(mL + t, 3), round(mstack + t, 3)]}) if mL else {}))
            if mL:
                many = n_mbr > 1
                for i in range(n_mbr):
                    put("mbr", x, y0b + i * (mW + t), mL, mW, **(dict(nm=f"{U['mbr']['name']} - {_roman(i + 1)}", short=f"MBR-{_roman(i + 1)}") if many else {}))
                if "mbrbuf" not in U:
                    slab(x + mL + t, y0b, w - mL - t, hrem)
        elif k == "dew":
            put("dew", x, y0b, w, Hb)
        elif k == "bulk":
            hk = col[2]
            put("bulk", x, y0b, w, hk)
            slab(x, y0b + hk + t, w, Hb - hk - t)
        x += w + t
    if W_ - WB >= 0.3:
        slab(WB - t + t, y0b, W_ - WB, Hb)
    # ---- overlays: filtration room over the RO tanks + pump room, DT cover, cooling towers
    fr_ = [q for k in ("roperm", "rorej", "rofeed", "bw", "pump") if k in U for q in U[k].get("rects") or []]
    if fr_ and "rofeed" in U:
        fx0, fy0 = min(q["x"] for q in fr_), min(q["y"] for q in fr_)
        fx1, fy1 = max(q["x"] + q["w"] for q in fr_), max(q["y"] + q["h"] for q in fr_)
        ov.append(dict(kind="room", name="Filtration Room (over RO tanks + pump room)", x=fx0, y=fy0, w=fx1 - fx0, h=fy1 - fy0))
    if "dt" in U:
        ov.append(dict(kind="cover", name="Distribution tank cover slab (1.84 x 1.84 opening)", x=r_dt["x"], y=r_dt["y"], w=r_dt["w"], h=r_dt["h"]))
    plan_ = dict(plan)
    plan_["units"] = [u for u in units if u.get("rects")]
    ov += ct_overlays(plan_, lambda k: U.get(k), t)
    plan_["overlays"] = ov
    plan_.pop("clarifier", None)
    for u in plan_["units"]:
        if u["key"] not in ("mbr", "clar"):
            r0 = u["rects"][0]
            u["L"], u["W"] = r0["w"], r0["h"]
            if u["key"] == "daf":
                u["L"], u["W"] = round(r0["w"] - 2 * DAF_WALL, 3), round(r0["h"] - 2 * DAF_WALL, 3)
    trim_tanks(plan_, t, annotate)
    # the lifting sump's name (after any cut-back): right of the screener strip's foot, over the DAF's inlet end,
    # left of the lifting pumps in its top-right corner
    rl_ = U["lift"]["rects"][0]
    lx0_ = rl_["x"] + (ws_ + t if ws_ else 0.0) + 0.05
    ly0_ = rl_["y"] + 0.05
    lw_, lh_l = rl_["x"] + rl_["w"] - 1.3 - lx0_, rl_["y"] + rl_["h"] - 0.1 - ly0_
    if not U["lift"].get("daf_on_top"):
        # lifting pumps in its bottom-left corner: the name right of them
        if rl_["h"] - 1.7 >= 1.0:
            # above the pumps (they and their "Lifting Pump 1W + 1S" label fill ~1.5 m from the bottom edge)
            ly0_, lh_l = rl_["y"] + 1.6, rl_["h"] - 1.7
            lx0_, lw_ = rl_["x"] + 0.1, rl_["w"] - 0.2
        else:
            lx0_, lw_ = rl_["x"] + 4.2, rl_["w"] - 4.3
    if lw_ >= 1.2 and lh_l >= 1.0:
        rl_["lab"] = [round(lx0_, 3), round(ly0_, 3), round(lw_, 3), round(lh_l, 3)]
    plan_["block"] = dict(W=round(W_, 2), H=round(H_, 2), wall=t, cols=[], rows=[round(Ht + 2 * t, 2), round(Hb + 2 * t, 2)])
    plan_["layout_rows"] = "sample"
    plan_["options"] = opts
    rl = [f"{u['ret_name']} {float(u['hrs']):g} h" for u in plan_["units"] if u.get("ret_name") and u.get("hrs")]
    rl.append(f"Clarifier dia {float(U['clar']['D']):g} m")
    plan_["retention"] = rl
    _site_check(plan_, W_ + 2 * SITE_PAD, H_ + 2 * SITE_PAD)
    n = 0
    for u in plan_["units"]:
        n += 1
        u["no"], u["sno"] = n, f"{n:02d}"
        u["snos"] = [f"{n:02d}{chr(97 + k)}" for k in range(len(u["rects"]))] if len(u["rects"]) > 1 else [u["sno"]]
    return plan_


def _input_back(plan):
    """A second pass over a plan a previous layout_block() returned (the UI's Draw job re-lays the plan it showed) must
    pack the same input, so what the user saw is what is drawn (user 2026-11-25, image 113: a 15 m width gave a 58.6 m
    layout on screen and a 132.5 m drawing). Put back what the first pass changed, keeping the user's table edits:
    - L x W written back from the drawn rects -> the calculated sizes (the backwash tank, drawn as a 2 x 5.6 m strip
      of its row, came back as a 5.6 m deep tank and ran the RO column out to 80 m); an edited L / W is kept;
    - the round clarifier the two-row arrangements turn into a 'clar' cell -> the plan's clarifier again (the one-row
      packer sizes it below the block, so its width need, hence the fit and the arrangement, differed); an edited
      dia / depth is carried over;
    - units the two-row arrangements dropped for want of a rect (e.g. the backwash tank) -> back in the list."""
    for u in plan.get("units") or []:
        c_, d_ = u.pop("_calc", None), u.pop("_drawn", None)
        # L, W and area go back together, and only when none of them was edited (an edited L changes the area too)
        if c_ and d_ and all(abs(_f(u.get(k)) - _f(d_[i])) < 1e-6 for i, k in enumerate(("L", "W", "area"))):
            u["L"], u["W"], u["area"] = c_[0], c_[1], c_[2]
    pre = plan.pop("_pre", None)
    if not pre:
        return
    if pre.get("clarifier") and not plan.get("clarifier"):
        cl = pre["clarifier"]
        cu = next((u for u in plan["units"] if u.get("key") == "clar"), None)
        if cu:
            if _f(cu.get("D")) > 0:
                cl["D"] = _f(cu["D"])
            if _f(cu.get("H")) > 0:
                cl["H"] = _f(cu["H"])
            plan["units"] = [u for u in plan["units"] if u.get("key") != "clar"]
        plan["clarifier"] = cl
    for i, u in pre.get("dropped") or []:
        if not any(x.get("key") == u.get("key") for x in plan["units"]):
            plan["units"].insert(min(int(i), len(plan["units"])), u)


def layout_block(plan):
    import copy as _cp
    _input_back(plan)
    units0 = [u for u in plan.get("units") or [] if u.get("key") and u["key"] != "svc" and not u["key"].startswith("open")]
    calc_ = {u["key"]: [u.get("L"), u.get("W"), u.get("area")] for u in units0}
    pre = dict(clarifier=_cp.deepcopy(plan.get("clarifier")), units=[(i, _cp.deepcopy(u)) for i, u in enumerate(units0)])
    r = _fill_right(_layout_block_site(plan))
    keys_r = {u.get("key") for u in r.get("units") or []}
    for u in r.get("units") or []:
        if u.get("key") in calc_ and u.get("L") is not None:
            u["_calc"], u["_drawn"] = calc_[u["key"]], [u.get("L"), u.get("W"), u.get("area")]
    r["_pre"] = dict(clarifier=pre["clarifier"] if (pre["clarifier"] and not r.get("clarifier")) else None,
                     dropped=[(i, u) for i, u in pre["units"] if u["key"] not in keys_r])
    _inlet_fix(r)
    _right_wall_fix(r)
    _sump_fit(r)
    _sump_note(r)
    return r


def _inlet_fix(r):
    """User 2026-12-05 (image 210), on the fixed client-area arrangement: the screener stands on end (turned 90
    deg) at the sump's left wall, the DAF sits at the BOTTOM of the sump, and the sump is shortened to its
    calculated area + cushion.  The length the sump gives up goes to the chemical store directly below it, so no
    pocket is left.  A local change inside the inlet column - the layout is not re-solved."""
    L_, W_ = _site_dims(r)
    if not (L_ and W_ and L_ < 1e5) or (r.get("layout_rows") or 1) < 2:
        return                                       # client area with both sides given, two-row fold only
    U = {u.get("key"): u for u in r.get("units") or []}
    lift, daf, scr = U.get("lift"), U.get("daf"), U.get("screener")
    if not (lift and daf and scr) or len(lift.get("rects") or []) != 1:
        return
    s_, d_, c_ = lift["rects"][0], (daf.get("rects") or [None])[0], (scr.get("rects") or [None])[0]
    if not d_ or not c_:
        return
    x0, y0, w0, h0 = (float(s_[k]) for k in ("x", "y", "w", "h"))
    if not (x0 - 0.5 <= float(d_["x"]) and float(d_["x"]) + float(d_["w"]) <= x0 + w0 + 0.5):
        return                                       # the DAF does not stand in the sump: nothing to do here
    # the sump is ONE closed rectangle between the equalization tank, the chemical store and the biological tank
    # (user 2026-12-07, image 214): the corner notch of the old DAF position is dropped - it drew a grey block in
    # the sump and took phantom area off its water
    s_.pop("notches", None)
    # screener on end at the left wall, DAF at the bottom of the cell
    cw, ch = float(c_["w"]), float(c_["h"])
    if cw > ch:
        c_["w"], c_["h"] = round(ch, 3), round(cw, 3)
    # a DAF lying across a shallow sump stands up in the sump's top-right corner like the fixed 0111 sheet (user
    # 2026-12-08, PROP-26-11-0084 30 x 30): the sump grows upward into the equalization tank only by what that tank
    # has over its calculated area, so the EQ never falls short of its calculation
    eqt0 = U.get("eqt")
    dw_, dh_ = float(d_["w"]), float(d_["h"])
    if dw_ > dh_ and eqt0 and len(eqt0.get("rects") or []) == 1:
        e_ = eqt0["rects"][0]
        top0 = y0 + h0
        grow = round(dw_ - DAF_WALL - h0, 3)
        e_need = float(eqt0.get("area0") or eqt0.get("area") or 0.0) * int(eqt0.get("qty") or 1)
        if (grow > 0 and e_need and float(e_["y"]) >= top0 - 0.05 and float(e_["y"]) - top0 < 0.6
                and abs(float(e_["x"]) - x0) < 1.0 and float(e_["h"]) - grow > 2.0
                and cell_area(dict(e_, y=float(e_["y"]) + grow, h=float(e_["h"]) - grow)) >= e_need - 0.5):
            e_["y"] = round(float(e_["y"]) + grow, 3)
            e_["h"] = round(float(e_["h"]) - grow, 3)
            for k_ in ("lab", "zone"):
                b_ = e_.get(k_)
                if b_ and float(b_[1]) < float(e_["y"]):
                    cut_ = float(e_["y"]) - float(b_[1])
                    e_[k_] = [b_[0], round(float(e_["y"]), 3), b_[2], round(max(0.5, float(b_[3]) - cut_), 3)]
            s_["h"] = h0 = round(h0 + grow, 3)
            d_["w"], d_["h"] = round(dh_, 3), round(dw_, 3)
            daf.pop("lying", None)
    # the sump only as long as its calculated area needs (+ cushion), the DAF access kept above the DAF
    need = float(lift.get("area0") or lift.get("area") or 0.0) * int(lift.get("qty") or 1)
    H_ = float(lift.get("H") or 0.0)
    inside = float(d_["w"]) * float(d_["h"]) + float(c_["w"]) * float(c_["h"])   # DAF + screener stand in the cell
    want = need + (CUSHION / H_ if H_ else 0.0)                                  # calculated area + the cushion
    # as short as the DAF (lying, plus its access strip) and the screener allow, then as wide as that needs - up
    # to the column the equalization tank sets, so the sump keeps its calculated area at the shorter length
    # the sump takes the FULL width of the column the equalization tank sets (user 2026-12-05, image 211: no
    # sliver beside it), and is then as short as that width allows at the calculated area + cushion
    eqt = U.get("eqt")
    w1 = round(max((float(e["x"]) + float(e["w"]) for e in (eqt.get("rects") or [])), default=x0 + w0) - x0, 3) \
        if eqt else w0
    w1 = max(w1, w0)
    # the DAF lies at the bottom of the cell: its access strip may run beside it where the cell is wide enough
    side = w1 - float(d_["w"]) - float(c_["w"]) - 0.4
    lo, hi = round(float(d_["h"]) + (1.0 if side >= DAF_ACCESS else DAF_ACCESS), 3), h0
    lo = max(lo, round(float(c_["h"]) + 0.4, 3))
    h1 = h0
    if lo < h0:
        for _ in range(40):                          # cell_area() is the water inside the walls - solve for it
            mid = (lo + hi) / 2.0
            if cell_area(dict(s_, w=w1, h=mid)) - inside >= want:
                hi = h1 = mid
            else:
                lo = mid
        h1 = round(min(h1, h0), 3)
    if cell_area(dict(s_, w=w1, h=h1)) - inside < need - 0.05:
        h1, w1 = h0, w0                              # cannot hold the calculated area that short - leave it alone
    s_["w"] = w1
    cut = round(h0 - h1, 3)
    if cut > 0.05:
        # the length the sump gives up is SHARED between the lifting sump and the equalization tank above it (user
        # 2026-12-07, image 215 green mark) - not given to the chemical store: the sump keeps its bottom (on the
        # store / lamella wall, level with the biological row), half the cut stays with it, the other half goes
        # to the equalization tank, whose bottom wall comes down by that much (its top stays at the block edge)
        give = round(cut / 2.0, 3)
        top0 = y0 + h0
        s_["h"] = round(h1 + give, 3)
        for e in (eqt.get("rects") or []) if eqt else []:
            if float(e["y"]) >= top0 - 0.05 and float(e["y"]) - top0 < 0.6 and abs(float(e["x"]) - x0) < 1.0:
                e["y"] = round(float(e["y"]) - (cut - give), 3)
                e["h"] = round(float(e["h"]) + (cut - give), 3)
    # the screener at the TOP of the sump's left wall (user 2026-12-07, image 212), the DAF at the bottom
    c_["x"], c_["y"] = round(x0, 3), round(y0 + float(s_["h"]) - float(c_["h"]), 3)
    d_["y"] = round(y0 + 0.2, 3)
    # the DAF in the sump's TOP-RIGHT corner (user 2026-12-07, image 215): its top wall merged with the equalization
    # tank wall, its right wall merged with the biological tank-I wall - its own 0.2 m shell (drawn inside its
    # outline) lies in those common walls, so its inside faces are the sump's wall faces
    sx1, sy1 = x0 + float(s_["w"]), y0 + float(s_["h"])
    xr_ = round(sx1 + DAF_WALL - float(d_["w"]), 3)
    if xr_ - DAF_ACCESS >= x0 + float(c_["w"]) + 0.2:
        d_["x"] = xr_
        d_["y"] = round(sy1 + DAF_WALL - float(d_["h"]), 3)
    if float(d_["x"]) < x0 + float(c_["w"]) + 0.2:   # clear of the screener now standing at the left wall
        d_["x"] = round(x0 + float(c_["w"]) + 0.2, 3)
    # the screener channel gets its own outer wall inside the sump (user 2026-12-07, image 215): right side + bottom
    c_["shell"] = SCR_SHELL
    # everything drawn from the old sump outline follows the cell (user 2026-12-07, image 214: stray lines and a grey
    # block inside the sump): the DAF access slab = the DAF + its access strip at its left, the sump's full height;
    # the label box on the cell; the platform strips that stood beside the narrower sump now lie inside it - gone
    if daf.get("access"):
        daf["access"] = [round(max(x0 + float(c_["w"]) + 0.2, float(d_["x"]) - DAF_ACCESS), 3), round(y0, 3),
                         round(min(sx1, float(d_["x"]) + float(d_["w"])), 3), round(sy1, 3)]
    if s_.get("lab"):
        # the sump's name in the open part under the screener channel (its wall + balloon above), left of the
        # DAF access strip (user 2026-12-07, image 216: no text over the screener wall / balloon)
        xr_lab = float(daf["access"][0]) if daf.get("access") else float(d_["x"])
        hl_ = float(c_["y"]) - SCR_SHELL - 0.9 - y0
        if xr_lab - x0 - 0.2 >= 1.5 and hl_ >= 1.5:
            s_["lab"] = [round(x0 + 0.1, 3), round(y0 + 0.1, 3), round(xr_lab - x0 - 0.2, 3), round(hl_, 3)]
        else:
            lb = list(s_["lab"])
            s_["lab"] = [round(x0, 3), round(y0, 3), lb[2], round(float(s_["h"]), 3)]
    r["overlays"] = [o for o in (r.get("overlays") or [])
                     if not (o.get("kind") == "slab" and "lifting" in str(o.get("name", "")).lower()
                             and float(o["x"]) >= x0 - 0.05 and float(o["x"]) < sx1 - 0.05
                             and float(o["y"]) < sy1 and float(o["y"]) + float(o["h"]) > y0)]


def _right_wall_fix(r):
    """The block's right outer wall is the plan wall thickness everywhere (user 2026-12-07, image 216: 0.474 m beside
    the sludge thickener and the screw press, 0.30 m elsewhere): a cell that stops short of the right wall face is
    stretched out to it - the extra width goes to that cell.  Rect geometry only, nothing re-solved; client area
    with both sides given, two-row fold only (the one-row layouts are fixed)."""
    L_, W_ = _site_dims(r)
    if not (L_ and W_ and L_ < 1e5) or (r.get("layout_rows") or 1) < 2:
        return
    t = float(r.get("wall") or 0.3)
    face = round(float((r.get("block") or {}).get("W") or 0.0) - t, 3)
    if face <= 0:
        return
    for u in r.get("units") or []:
        if u.get("key") not in ("thick", "dew"):
            continue
        for c in u.get("rects") or []:
            gap = face - (float(c["x"]) + float(c["w"]))
            if 0.02 < gap < 0.6:
                c["w"] = round(face - float(c["x"]), 3)


def _taken_in(s_, c):
    """plan area a DAF / screener takes out of the sump cell s_: its rect clipped to the cell (a DAF shell standing
    in the sump's common walls takes no water), plus the screener channel's own wall (right side + bottom)"""
    def clip(x, y, w, h):
        x0, y0 = max(x, float(s_["x"])), max(y, float(s_["y"]))
        x1, y1 = min(x + w, float(s_["x"]) + float(s_["w"])), min(y + h, float(s_["y"]) + float(s_["h"]))
        return max(0.0, x1 - x0) * max(0.0, y1 - y0)
    x, y, w, h = (float(c[k]) for k in ("x", "y", "w", "h"))
    a = clip(x, y, w, h)
    t = float(c.get("shell") or 0.0)
    if t:
        a += clip(x + w, y - t, t, h + t) + clip(x, y - t, w, t)
    return a


def _sump_fit(r):
    """The sump cell carries the DAF and the screener, so its water area can fall short of the calculation even
    though the cell looks large (user 2026-12-05: "the lifting sump area must match the calculated area").  The
    sump is widened into the bay the equalization tank leaves beside it in the same column - a local change only,
    nothing else moves.  It never grows past the calculated area + cushion, nor into another cell."""
    U = {u.get("key"): u for u in r.get("units") or []}
    lift = U.get("lift")
    if not lift or len(lift.get("rects") or []) != 1 or not float(lift.get("H") or 0):
        return
    s_ = lift["rects"][0]
    H = float(lift["H"])
    need = float(lift.get("area0") or lift.get("area") or 0.0) * int(lift.get("qty") or 1)
    net = cell_area(s_) - sum(_taken_in(s_, c) for k in ("daf", "screener") for c in ((U.get(k) or {}).get("rects") or [])
                              if s_["x"] - 0.5 <= c["x"] and c["x"] + c["w"] <= s_["x"] + s_["w"] + 0.5
                              and s_["y"] - 0.5 <= c["y"] and c["y"] + c["h"] <= s_["y"] + s_["h"] + 0.5)
    short = need - net
    if not need or short <= 0.05 or float(s_["h"]) <= 0:
        return
    dw = short / float(s_["h"])
    x1 = float(s_["x"]) + float(s_["w"])
    room = 1e9
    for u in r.get("units") or []:                       # the nearest cell to the sump's right, in its own band
        if u is lift:
            continue
        for c in u.get("rects") or []:
            if float(c["x"]) + float(c["w"]) <= x1 + 0.01:
                continue
            if float(c["y"]) + float(c["h"]) <= float(s_["y"]) + 0.01 or float(c["y"]) >= float(s_["y"]) + float(s_["h"]) - 0.01:
                continue                                 # a different band - it cannot be in the way
            room = min(room, float(c["x"]) - x1)
    eqt = U.get("eqt")
    if eqt and eqt.get("rects"):                         # never past the column the equalization tank sets
        room = min(room, max(float(c["x"]) + float(c["w"]) for c in eqt["rects"]) - x1)
    dw = round(min(dw, max(0.0, room)), 3)
    if dw < 0.05:
        return
    s_["w"] = round(float(s_["w"]) + dw, 3)   # the cell only - u["L"] / u["W"] are read back as solver input


def _sump_note(r):
    """The lifting sump cell carries the DAF tank and the screener inside it, so its printed size is not its water
    area - say so on the sheet (user 2026-12-05, three times: "the lifting sump area does not match the
    calculation").  The sump is sized at its own SWD, 4.0 m here (user 2026-12-05), not the 8 m of the tank note."""
    U = {u.get("key"): u for u in r.get("units") or []}
    lift = U.get("lift")
    if not lift or not lift.get("rects") or not float(lift.get("H") or 0):
        return
    s_ = lift["rects"][0]
    net = sum(cell_area(c) for c in lift["rects"])
    inside = []
    for k in ("daf", "screener"):
        u = U.get(k)
        for c in (u.get("rects") or []) if u else []:
            if s_["x"] - 0.5 <= c["x"] and c["x"] + c["w"] <= s_["x"] + s_["w"] + 0.5 and \
                    s_["y"] - 0.5 <= c["y"] and c["y"] + c["h"] <= s_["y"] + s_["h"] + 0.5:
                net -= _taken_in(s_, c)
                inside.append("DAF tank" if k == "daf" else "screener")
    if not inside:
        return
    H = float(lift["H"])
    # the plan can pass through layout_block more than once - replace the line, never add a second one
    r["notes_extra"] = [n for n in (r.get("notes_extra") or []) if not str(n).startswith("Lifting sump cell")] + [
        f"Lifting sump cell {s_['w']:.2f} x {s_['h']:.2f} m includes the {' and '.join(dict.fromkeys(inside))} "
        f"standing in it; sump water area {net:.1f} m2 x {H:.1f} m SWD = {net * H:.0f} m3"]


def _fill_right(r):
    """The plot's spare length at the right goes to the screw press and the sludge thickener (user 2026-12-04,
    image 205).  Only the cells that already stand at the block's right edge are stretched - the layout is NOT
    re-solved, so the arrangement the user fixed (image 208: equalization tank over the sump with the screener
    strip at its left, press a column at the right) stays exactly as drawn.  fill_plot="no" switches it off."""
    # OFF by default (user 2026-12-05, image 211 + the rule they gave with it: on a square plot the free space is
    # ONE rectangle - a full-height strip at the right of the biological tank / thickener / press when the width
    # is fully used, or a band across the bottom when the length is.  Stretching only the cells at the right edge
    # leaves an L-shaped notch at the top right, which is neither).  fill_plot="yes" switches it back on.
    s = r.get("site") or {}
    if not s.get("fits") or str((r.get("options") or {}).get("fill_plot") or "no").lower() not in ("yes", "1", "true"):
        return r
    L, W, need_L = _f(s.get("L")), _f(s.get("W")), _f(s.get("need_L"))
    d = round(L - need_L, 3) if (L and L < 1e5 and W and need_L) else 0.0
    if d < 0.5:
        return r
    units = {u.get("key"): u for u in r.get("units") or []}
    xr = max((float(c["x"]) + float(c["w"]) for u in r.get("units") or [] for c in (u.get("rects") or [])), default=0.0)
    hit, ytop = False, 0.0
    for k in ("dew", "thick"):                     # screw press area, biological sludge thickener
        u = units.get(k)
        for c in (u.get("rects") or []) if u else []:
            if float(c["x"]) + float(c["w"]) < xr - 0.45:   # 0.45 m: a shared wall, not a cell behind another
                continue
            # only the drawn cell grows - u["area"] / u["L"] / u["W"] stay the CALCULATED values the schedule
            # and tank_excess() are measured against
            c["w"] = round(float(c["w"]) + d, 3)
            ytop = max(ytop, round(float(c["y"]) + float(c["h"]), 3))
            hit = True
    if not hit:
        return r
    b = r.get("block") or {}
    if b.get("W") is not None:
        b["W"] = round(float(b["W"]) + d, 2)
    # the rows above the grown cells still end where they did - that rest of the strip stays free space, on the
    # right as the user requires, and is marked as such instead of being left as an unlabelled pocket
    y0, yh = _f(s.get("y0")), round(W - ytop, 3)
    free = [dict(x=round(_f(s.get("x0")) + need_L, 3), y=round(y0 + ytop, 3), w=round(d, 3), h=yh)] if yh >= 0.5 else []
    fa = sum(f_["w"] * f_["h"] for f_ in free)
    s.update(need_L=round(need_L + d, 2), draw_L=round(L, 2), spare_L=0.0, free=free,
             msg="fits" + (f", free space {fa:.0f} m2" if free else ""))
    return r


def _layout_block_site(plan):
    """layout inside the client's area when one is given (see _site_key); a width too small for every arrangement
    gives the automatic layout back with site["fits"] = False and the least width that works (site["min_W"])"""
    import copy as _cp
    r = _layout_block_pick(plan)
    s = r.get("site") or {}
    L, W = _f(s.get("L")), _f(s.get("W"))
    if W and s.get("fits") is False and _f(s.get("need_W")) > W + 0.005 and not s.get("compact"):
        min_W = _f(s.get("need_W"))
        p2 = _cp.deepcopy(plan)
        p2["site"] = dict(L=1e6, W=0.0)                    # no limit: the automatic layout, its need worked out
        r2 = _layout_block_pick(p2)
        s2 = r2.get("site") or {}
        s2.update(L=L, W=W, fits=False, fits_rotated=False, free=[], min_W=round(min_W, 2), spare_L=None, spare_W=None,
                  draw_L=round(L or _f(s2.get("need_L")), 2), draw_W=round(W, 2),
                  msg=f"Space is not sufficient: the layout needs a width of at least {min_W:.1f} m ({W:.1f} m given)")
        r2["site"] = s2
        return r2
    return r


# ------------------------------------------------ three-row builder (user 2026-11-28: 28x28 same area, must fit)
# Row A (top):  inlet block   – screener / lift sump / DAF / equalisation tank
# Row B (mid):  bio block     – biological tanks / distribution tank / lamella / feed tank
# Row C (bot):  MBR+RO+sludge – MBR / RO / sludge dewatering / press / chemical store
# Used when both site L and W are given and the two-row arrangement does not fit.

def layout_rows3(plan):
    L_site, W_site = _site_dims(plan)
    if not L_site or not W_site:
        return None                                     # only when both dimensions are given
    import copy as _cp
    t = plan["wall"]
    opts0 = dict(plan.get("options") or {})
    opts0.pop("_Hb", None)
    plan["options"] = opts0
    units0 = [u for u in plan["units"] if u["key"] != "svc" and not u["key"].startswith("open")]
    for u in units0:
        if u["key"] == "clar" and u.get("D"):
            u["L"] = u["W"] = round(float(u["D"]) + 2 * float(u.get("wall") or 0.3) + 1.0, 2)
            u["area"] = round(u["L"] * u["W"], 1)
            u["vol"] = round(math.pi / 4.0 * float(u["D"]) ** 2 * float(u.get("H") or CLAR_SWD), 1)
    cl = plan.get("clarifier")
    if cl and not any(u["key"] == "clar" for u in units0):
        side = round(float(cl["D"]) + 2 * float(cl.get("wall") or 0.3) + 1.0, 2)
        units0.append(dict(key="clar", name=cl.get("name") or "Circular Clarifier", kind="tank",
                           L=side, W=side, H=float(cl.get("H") or CLAR_SWD), qty=1,
                           area=round(side * side, 1), D=float(cl["D"]),
                           wall=float(cl.get("wall") or 0.3), vol=cl.get("vol"),
                           civil="RCC round tank in its cell",
                           note=((cl.get("note") or "").replace("; round RCC tank below the block", "")
                                 + "; in its cell of the block"),
                           clar_src=cl.get("src")))
    keys0 = {u["key"] for u in units0}
    order0 = [u["key"] for u in units0]
    mee_x = (2.0 + 7.0) if "mee" in keys0 else 0.0

    ROW3_A = {"screener", "ogt", "lift", "daf", "nt", "eqt"}
    ROW3_B = {"bio", "dt", "lft", "lam", "lamlam", "anox", "clar"}

    a_u = [u for u in units0 if u["key"] in ROW3_A]
    b_u = [u for u in units0 if u["key"] in ROW3_B]
    c_u = [u for u in units0 if u["key"] not in ROW3_A and u["key"] not in ROW3_B]
    if not a_u or not b_u or not c_u:
        return None

    def band(us, order, Hb_try):
        p_ = _cp.deepcopy(plan)
        p_["units"] = _cp.deepcopy(us)
        p_.pop("clarifier", None)
        p_["options"] = dict(opts0, _Hb=round(Hb_try, 3), _col_order=order)
        return _layout_block_core(p_)

    ok = _cells_ok
    try:
        nat_a = float(band(a_u, ORDER_TOP, 0.0).get("_Hb_nat") or 10.0)
        nat_b = float(band(b_u, ORDER_TOP, 0.0).get("_Hb_nat") or 10.0)
        nat_c = float(band(c_u, ORDER_BOT, 0.0).get("_Hb_nat") or 10.0)
    except Exception:
        return None

    rows_a, rows_b, rows_c = [], [], []
    for i in range(45):
        f = 0.3 + 0.05 * i
        for nat, us, order, acc in ((nat_a, a_u, ORDER_TOP, rows_a),
                                    (nat_b, b_u, ORDER_TOP, rows_b),
                                    (nat_c, c_u, ORDER_BOT, rows_c)):
            try:
                r = band(us, order, nat * f)
                if ok(r):
                    acc.append(r)
            except Exception:
                continue
    # also try depths that together exactly fill the given width
    for pc in (rows_c or [])[:8]:
        for pa in (rows_a or [])[:8]:
            h_b_try = W_site - pa["block"]["H"] - pc["block"]["H"] + 2 * t
            if h_b_try > 2.0:
                try:
                    r = band(b_u, ORDER_TOP, h_b_try)
                    if ok(r):
                        rows_b.append(r)
                except Exception:
                    pass
    if not rows_a or not rows_b or not rows_c:
        return None

    # score + pick best (limit inner loop for speed)
    KEEP = 20
    rows_a = rows_a[:KEEP]; rows_b = rows_b[:KEEP]; rows_c = rows_c[:KEEP]
    best, best_s = None, (9,)
    cands_ = []
    for pa in rows_a:
        for pb in rows_b:
            for pc in rows_c:
                W_ = max(pa["block"]["W"], pb["block"]["W"], pc["block"]["W"])
                H_ = pa["block"]["H"] + pb["block"]["H"] + pc["block"]["H"] - 2 * t
                ex_ = tank_excess(pa) + tank_excess(pb) + tank_excess(pc)
                asp = W_ / max(1e-6, H_)
                s_base = W_ * H_ * (1.0 + 0.25 * abs(asp - 2.0)) + EXC_W * ex_
                s_ = _site_key(plan, W_ + mee_x + 2 * SITE_PAD, H_ + 2 * SITE_PAD, s_base, ex_)
                cands_.append((s_, (pa, pb, pc)))
                if s_ < best_s:
                    best, best_s = (pa, pb, pc), s_
    # widen to full site depth when that costs little (same 5 % rule as _full_width_pick)
    fit = [c for c in cands_ if c[0][0] == 0]
    if fit:
        bv = min(c[0][1] for c in fit)
        near = [c for c in fit if c[0][1] <= bv * 1.05 + 0.3]
        # deepest near-best (block H closest to W_site)
        best = max(near, key=lambda c: (round(sum(x["block"]["H"] for x in c[1]), 2), -c[0][1]))[1]
    if not best:
        if cands_:
            best = min(cands_, key=lambda c: c[0])[1]
        else:
            return None

    pa, pb, pc = best
    Ha, Hb, Hc = pa["block"]["H"], pb["block"]["H"], pc["block"]["H"]
    Wa, Wb, Wc = pa["block"]["W"], pb["block"]["W"], pc["block"]["W"]
    W_ = max(Wa, Wb, Wc)
    dy_b = Hc - t          # B sits above C (shared wall)
    dy_a = Hc - t + Hb - t # A sits above B

    def _shift(u_, dy_):
        for r in u_.get("rects") or []:
            r["y"] = round(r["y"] + dy_, 3)
            if r.get("lab"):
                r["lab"] = [r["lab"][0], round(r["lab"][1] + dy_, 3), r["lab"][2], r["lab"][3]]
            if r.get("zone"):
                r["zone"] = [r["zone"][0], round(r["zone"][1] + dy_, 3), r["zone"][2], r["zone"][3]]
        if u_.get("access"):
            a_ = u_["access"]
            u_["access"] = [a_[0], round(a_[1] + dy_, 3), a_[2], round(a_[3] + dy_, 3)]

    by_key = {}
    for u in pa["units"]:
        _shift(u, dy_a)
        by_key[u["key"]] = u
    for u in pb["units"]:
        _shift(u, dy_b)
        by_key.setdefault(u["key"], u)
    for u in pc["units"]:
        by_key.setdefault(u["key"], u)

    ov = []
    for o in pa.get("overlays") or []:
        if all(k in o for k in ("x", "y", "w", "h")):
            if o.get("kind") == "walk" and o["y"] + dy_a < dy_a + t + 0.01:
                continue
            o = dict(o, y=round(o["y"] + dy_a, 3))
        ov.append(o)
    for o in pb.get("overlays") or []:
        if all(k in o for k in ("x", "y", "w", "h")):
            if o.get("kind") == "walk":
                y_ = o["y"] + dy_b
                if y_ + o["h"] > dy_a + t + 0.01 or y_ < dy_b + t - 0.01:
                    continue
            o = dict(o, y=round(o["y"] + dy_b, 3))
        ov.append(o)
    for o in pc.get("overlays") or []:
        if all(k in o for k in ("x", "y", "w", "h")):
            if o.get("kind") == "walk" and o["y"] + o["h"] > Hc - t + 0.01:
                continue
        ov.append(o)

    short_free = []
    for Wr, y0_, h_ in ((Wa, dy_a + t, Ha - 2 * t), (Wb, dy_b + t, Hb - 2 * t), (Wc, t, Hc - 2 * t)):
        if W_ - Wr >= 0.3:
            short_free.append(dict(x=round(Wr + t, 3), y=round(y0_ - t, 3),
                                   w=round(W_ - Wr - t, 3), h=round(h_ + 2 * t, 3)))

    out = dict(pc)
    out["units"] = ([by_key[k] for k in order0 if k in by_key and by_key[k].get("rects")] +
                    [u for k, u in by_key.items() if k not in order0 and u.get("rects")])
    out["overlays"] = ov
    out.pop("clarifier", None)
    out["block"] = dict(W=round(W_, 2), H=round(Ha + Hb + Hc - 2 * t, 2), wall=t, cols=[],
                        rows=[round(Ha, 2), round(Hb, 2), round(Hc, 2)])
    out["layout_rows"] = 3
    out["options"] = dict(opts0)
    rl = [f"{u['ret_name']} {float(u['hrs']):g} h" for u in out["units"] if u.get("ret_name") and u.get("hrs")]
    out["retention"] = rl
    _site_check(out, W_ + mee_x + 2 * SITE_PAD, out["block"]["H"] + 2 * SITE_PAD)
    s_ = out.get("site")
    if s_ and s_.get("fits") and short_free:
        s_.setdefault("free", []).extend(short_free)
        fa_ = sum(f_["w"] * f_["h"] for f_ in s_["free"])
        s_["msg"] = "fits" + (f", free space {fa_:.0f} m2" if s_["free"] else "")
    n = 0
    for u in out["units"]:
        n += 1
        u["no"] = n
        u["sno"] = f"{n:02d}"
        u["snos"] = ([f"{n:02d}{chr(97 + k)}" for k in range(len(u["rects"]))]
                     if len(u["rects"]) > 1 else [u["sno"]])
    return out


def _layout_block_pick(plan):
    """Block layout with the block height searched (user 2026-11-20: tanks at their calculated size, the block
    rebalanced and shrunk): the packer is run for a range of block heights round its natural one and the smallest
    block (no long, thin blocks) is kept. Filtration-only plants, the MF scheme and the compact layout size their
    own height."""
    import copy as _cp
    opts0 = dict(plan.get("options") or {})
    opts0.pop("_Hb", None)
    plan["options"] = opts0
    if str(opts0.get("layout")) == "compact":
        return _layout_block_core(plan)
    # client's area (user 2026-11-21): the first arrangement that lies inside it is kept (sample, two rows, one
    # row); when none does, the nearest one is returned with site["fits"] = False (the UI's "space is not
    # sufficient" pop-up)
    site_on = any(_site_dims(plan))

    def skey(p_, base_=None, fac=1.0):
        s_, B_ = p_.get("site") or {}, p_["block"]
        ex_ = tank_excess(p_)
        a_ = float(B_["W"]) * float(B_["H"]) + EXC_W * ex_
        k_ = _site_key(plan, _f(s_.get("need_L")), _f(s_.get("need_W")), a_ if base_ is None else base_, ex_)
        return k_[:-2] + (round(k_[-2] * fac, 3), k_[-1]) if k_[0] == 0 else k_   # fac on the length / area score only
    cands = []
    if rows2_wanted(plan):
        rs_ = layout_sample(_cp.deepcopy(plan))           # the WTT sample arrangement (user 2026-11-21 sketch)
        if rs_ and (not site_on or skey(rs_)[0] == 0):
            return rs_
        if rs_:
            cands.append(rs_)
        r2_ = layout_rows2(_cp.deepcopy(plan))
        if r2_ and (not site_on or skey(r2_)[0] == 0):
            return r2_
        if r2_:
            cands.append(r2_)
        # three-row (user 2026-11-28: same area, different aspect – e.g. 28x28 for 0111 at 784m2)
        # tried when two-row does not fit in the given L x W
        if site_on and (not r2_ or skey(r2_)[0] != 0):
            r3_ = layout_rows3(_cp.deepcopy(plan))
            if r3_ and (not site_on or skey(r3_)[0] == 0):
                return r3_
            if r3_:
                cands.append(r3_)
    base = _layout_block_core(_cp.deepcopy(plan))
    nat = float(base.get("_Hb_nat") or 0.0)
    if not base.get("_Hb_search") or nat <= 0:
        return min(cands + [base], key=skey) if (site_on and cands and skey(base)[0] != 0) else base

    ok = _cells_ok

    def score(p_):
        B = p_["block"]
        W_, H_ = float(B["W"]), float(B["H"])
        asp = max(W_, H_) / max(1e-6, min(W_, H_))
        return W_ * H_ * (1.0 + 0.15 * max(0.0, asp - 3.0)) + EXC_W * tank_excess(p_)
    best, best_s = base, skey(base, score(base)) if ok(base) else (9,)

    def need_(p_):
        s_ = p_.get("site") or {}
        return _f(s_.get("need_W")), _f(s_.get("need_L"))
    cands_ = [(best_s,) + need_(base) + (base,)] if ok(base) else []
    tries = [nat * ((0.3 if site_on else 0.5) + 0.03 * i) for i in range(60 if site_on else 25)]   # 0.5 .. 1.22 x natural
    W_site = _site_dims(plan)[1]
    if W_site:
        # the given width exactly (user 2026-11-21: "I entered 30 m, why 26.97"): the block as deep as the area
        # allows = width - walkways - what stands below the block - the two outer walls
        sb_ = base.get("site") or {}
        extra_ = _f(sb_.get("need_W")) - float(base["block"]["H"])
        tries.append(W_site - extra_ - 2 * float(plan["wall"]))
    # the sludge units in a band under the RO tanks or in their own column (user 2026-11-24): both tried for every
    # height, the score decides (a given width: the shorter block; auto: the smaller block, tanks at calculation)
    sb_opts = ("auto", "fit", "no") if str(opts0.get("sludge_band") or "auto").lower() == "auto" else (opts0.get("sludge_band"),)

    _split_req = str(opts0.get("mbr_ro_layout") or "").lower() == "s160"

    def search(extra_):
        best_, best_s_ = best, best_s
        cands2_ = list(cands_)
        for Hb_try in tries:
            if Hb_try <= 0:
                continue
            for sb_o in sb_opts:
                p_ = _cp.deepcopy(plan)
                p_["options"] = dict(opts0, _Hb=round(Hb_try, 3), sludge_band=sb_o, **extra_)
                try:
                    r_ = _layout_block_core(p_)
                except Exception:
                    continue
                if not ok(r_):
                    continue
                if _split_req and not r_.get("layout9"):         # the 2026-12-01 (image 160) arrangement asked for
                    continue
                # the sludge units in the band (user's 2026-11-24 arrangement) win over their own column when the two
                # are about equal (1.5 %)
                s_ = skey(r_, score(r_), 1.0 if sb_o == "auto" else 1.015)
                cands2_.append((s_,) + need_(r_) + (r_,))
                if (s_ < best_s_) if (site_on or len(best_s_) < 3) else (s_[2] < best_s_[2] - 0.5):
                    best_, best_s_ = r_, s_
        return _full_width_pick(plan, cands2_, full=True) or best_

    def fits_(p_):
        return p_ is not None and ok(p_) and skey(p_)[0] == 0
    best = search({})
    if site_on and not fits_(best) and _site_dims(plan)[0] < 1e5:
        # critical case (user 2026-11-26: the standard arrangement first, the sample alternatives only when it cannot
        # be placed): second pass with the WTT RO arrangements 03 / 04 allowed
        b2_ = search(dict(_ro_alts=True))
        if fits_(b2_):
            best = b2_
    _Ls_, _Ws_ = _site_dims(plan)
    _both_given_ = bool(_Ls_) and bool(_Ws_) and _Ls_ < 1e5
    if site_on and not rows2_wanted(plan) and not (_split_req and best.get("layout9")) and (_both_given_ or (_Ls_ < 1e5 and not fits_(best))):
        # when both site L and W are given: always try the two-row arrangement (EQ + sump at top of bio tanks)
        # and prefer it over the column layout when it fits (user 2026-11-30: apply automatically for all client-area layouts)
        # critical fallback: ONLY when the column layout does not fit.  A width-fixed / length-auto layout keeps
        # the one-row column arrangement the user fixed (2026-12-04, image 203 vs 204) - letting the fold in on
        # "tank excess > 20" rebuilt those drawings as two-row blocks
        r2_ = layout_rows2(_cp.deepcopy(plan))
        # (user 2026-11-30: the free space is ONE rectangle on the right - a two-row block whose rows differ in
        #  length leaves a notch, so it only wins over a fitting one-row block when it has no such pocket)
        one_strip_ = lambda p_: len((p_.get("site") or {}).get("free") or []) <= 1
        # the fold is a FALLBACK: it is used only where the one-row column arrangement cannot be placed in the
        # client's area (user 2026-12-04: "this layout arrangement is already fixed, don't change it" - at 40 x 25
        # the column layout fits, so it stays; at 30 x 30 it needs 35.4 m of length and the fold takes over)
        if r2_ and fits_(r2_) and not fits_(best):
            best = r2_
        elif r2_:
            cands.append(r2_)
        # three-row: inlet | bio+lam | MBR+RO+sludge — for tight square / near-square areas (user 2026-11-28: 28x28)
        # tried when neither the one-row nor the two-row lies inside the client boundary
        if not fits_(best):
            r3_ = layout_rows3(_cp.deepcopy(plan))
            if r3_ and fits_(r3_) and (not fits_(best) or skey(r3_) < skey(best)):
                best = r3_
            elif r3_:
                cands.append(r3_)
    best.setdefault("options", {}).pop("_Hb", None)
    for k_ in ("_ro_alts",):
        best["options"].pop(k_, None)
    if str(opts0.get("sludge_band") or "auto").lower() == "auto":
        best["options"].pop("sludge_band", None)
    if site_on and cands and skey(best)[0] != 0:
        best = min(cands + [best], key=skey)
    # when nothing fits: annotate the site message with alternatives found across all arrangement types
    # (user 2026-11-28 spec s.9 – "best achievable layout", "alternative feasible client dimensions")
    if site_on and _site_dims(plan)[0] < 1e5 and not fits_(best):
        s_b = best.get("site") or {}
        bL = _f(s_b.get("need_L")) or 1e9; bW = _f(s_b.get("need_W")) or 1e9
        alts = []
        for cand_ in (cands or []):
            if cand_ is best:
                continue
            sb_ = cand_.get("site") or {}
            nL = _f(sb_.get("need_L")); nW = _f(sb_.get("need_W"))
            if nL and nW and (nL < bL - 0.5 or nW < bW - 0.5):   # only show if better in some dimension
                lr = cand_.get("layout_rows") or 1
                key_ = (round(nL, 1), round(nW, 1))
                if key_ not in [(a[0], a[1]) for a in alts]:
                    alts.append((round(nL, 1), round(nW, 1), lr))
        alts.sort(key=lambda a: a[0] * a[1])
        if alts:
            alt_txt = "; ".join(f"{a[0]:.1f}×{a[1]:.1f} m ({a[2]}-row)" for a in alts[:2])
            cur_msg = s_b.get("msg") or ""
            s_b["msg"] = cur_msg + f" · Other arrangements tried: {alt_txt}"
    return best


def _layout_block_core(plan):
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
    # a client's area given (not the L = 1e6 "space not sufficient" fallback, which shows the automatic layout)
    site_on_ = any(_site_dims(plan)) and _site_dims(plan)[0] < 1e5
    plan["units"] = [u for u in plan["units"] if u["key"] != "svc" and not u["key"].startswith("open")]   # re-derived below
    for u in plan["units"]:
        u.pop("rects", None)
        u.pop("nested", None)
        if "note0" in u:
            u["note"] = u["note0"]
    # retention note 5 from the units' hours (the UI may have edited them after std_sizes)
    rl = [f"{u['ret_name']} {float(u['hrs']):g} h" for u in plan["units"] if u.get("ret_name") and u.get("hrs")]
    cl_ = plan.get("clarifier")
    if cl_:                                          # round clarifier outside the block: dia / depth editable in the UI
        cl_["D"], cl_["H"] = float(cl_.get("D") or 0.0), float(cl_.get("H") or CLAR_SWD)
        cl_["wall"] = float(cl_.get("wall") or 0.3)
        cl_["vol"] = round(math.pi / 4.0 * cl_["D"] * cl_["D"] * cl_["H"], 1)
        rl.append(f"Clarifier dia {cl_['D']:g} m")
    if rl:
        plan["retention"] = rl
    if (plan.get("proposal") or {}) is not None and opts.get("country"):
        plan.setdefault("proposal", {})["country"] = opts["country"]
    if str(opts.get("layout")) == "compact":
        return layout_compact(plan)
    U = {u["key"]: u for u in plan["units"]}
    # WTT MF scheme (legacy flowchart with a circular clarifier, WTT-0906 Tajpur Road, user 2026-11-20): the units
    # right of the biological tanks are arranged by mf_zone() below, not by the standard columns 3 / 4 / 5
    mfz = bool(plan.get("mf_scheme")) and bool(U.get("clar"))
    MFZ_KEYS = ("dew", "srs", "thick", "crs", "lam", "clar", "mff", "mfbw", "pump", "rofeed", "roperm", "rorej", "bulk", "bw")

    def g(k):
        return None if (mfz and k in MFZ_KEYS) else U.get(k)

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
        idx = ([i for i, (k, _) in enumerate(items) if U.get(k, {}).get("kind") in ("room", "area") and k != "pump"]   # pump room
               or [i for i, (k, _) in enumerate(items) if k == "pump"]          # (2026-11-20: rather the pump room
               or [i for i, (k, _) in enumerate(items) if k not in ("pump", "mbr")][-1:]   # than a true-size MBR tank;
               or [len(items) - 1])                                             # a tank's extra is cut back later)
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
    # the DAF may also LIE across the sump (long side along x, the tanks stacked up the right wall) when standing
    # lengthwise would make the sump much bigger than its calculated area (user 2026-11-21: "in case difficult to
    # place the DAF, area insufficient length or width wise, the DAF can be rotated and rearranged")
    daf_blk_y = daf_n * daf_oW + (daf_n - 1) * DAF_SEP + DAF_GAP if daf else 0.0   # DAF stack up the wall, lying
    DAF_MODES = {"up": dict(need_w=daf_blk + DAF_ACCESS + LS_OPEN_W, need_h=daf_oL + DAF_ACCESS, cut=daf_blk * daf_oL),
                 "across": dict(need_w=daf_oL + DAF_ACCESS + LS_OPEN_W, need_h=daf_blk_y + DAF_ACCESS, cut=daf_oL * daf_blk_y)} if daf else {}
    daf_w_min = min(m_["need_w"] for m_ in DAF_MODES.values()) if daf else 0.0
    w1 = max((scr["L"] + 0.5) if scr else 0.0, math.sqrt(eqt["area"] / 1.6) if eqt else 0.0, math.sqrt(lift["area"] / 1.2) if lift else 0.0, 3.0,
             daf_w_min if daf and lift else 0.0)                                # + access walk + open sump strip at the left

    if not (scr or lift or nt or eqt):
        w1 = 0.0                                     # no inlet units: no empty column at the left

    # the lifting sump only as wide as it needs (screener channel / DAF row + access + open strip, else a 1 : 1.2
    # shape at its calculated area); the equalization tank wraps round it, the sump in its top-left corner (user
    # 2026-11-20: tanks at their calculated size - a sump across the whole column grew with the equalization tank)
    wrap1 = bool(lift and eqt and not nt and not (scr and not scr_in))
    # lifting sump water area with its slight cushion (user 2026-11-20: "slightly add cushion on lifting sump"): the
    # calculated volume + CUSHION m3, clear of the DAF tanks and the screener channel standing in it
    la_lift = (lift["area"] + CUSHION / float(lift.get("H") or 4.0)) if lift else 0.0
    w_l_min = max((scr["L"] + 0.5) if scr_in else 0.0, daf_w_min if daf else 0.0, 3.0)

    def wl(w1):
        """width of the lifting sump in a column of width w1: the whole column (user 2026-11-21: no open area beside
        the sump - the column is the lifting sump over the equalization tank, both plain rectangles)"""
        return w1

    def daf_mode(w1):
        """how the DAF stands in a sump of width w1: 'up' (lengthwise, outlet on the EQT wall) or 'across' (lying,
        stacked up the right wall) - whichever keeps the sump nearest its calculated area"""
        if not daf:
            return None
        cut0 = (scr["L"] + t) * (scr_h + t) if scr_in else 0.0
        best_ = None
        for nm_ in ("up", "across"):
            m_ = DAF_MODES[nm_]
            if m_["need_w"] > w1 + 1e-6:
                continue
            h_ = max((la_lift + cut0 + m_["cut"]) / w1, m_["need_h"] + (scr_h + t if scr_in else 0.3))
            if best_ is None or h_ < best_[0] - 0.05:
                best_ = (h_, nm_)
        return best_[1] if best_ else "up"

    # the DAF in a CELL OF ITS OWN under the sump instead of standing inside it (user 2026-12-04): the sump's
    # depth is then its own volume, not the DAF's 7.40 m + 1.5 m access, so the sump fills the column width the
    # equalization tank sets and no strip is left beside it.  Only in a band of the two-row fold - the one-row
    # layouts keep the DAF nested in the sump, as fixed earlier.
    # (tried 2026-12-04 and OFF by default: taking the DAF out of the sump changes the inlet column's proportions
    #  enough that the two-row fold stops keeping the sump and the equalization tank in one band - it put the EQ
    #  back in the bottom row, which the user had rejected.  daf_place="cell" still switches it on.)
    _daf_cell = bool(daf and lift and eqt and site_on_ and opts.get("_col_order")
                     and str(opts.get("daf_place") or "auto").lower() == "cell")
    _daf_cw = daf_oL if _daf_cell else 0.0              # the cell only has to take the DAF lying (7.4 m here)
    # DAF in a cell BESIDE the sump (user 2026-12-05): the sump then holds its own calculated volume only and the
    # bay the equalization tank's width leaves beside it carries the DAF instead of being a pump platform slab.
    # Two-row fold only - the one-row layouts keep the DAF standing inside the sump, as fixed earlier.
    # OFF by default (user 2026-12-05, image 208: the inlet column must stay as drawn - equalization tank on top,
    # the sump under it with the screener strip at its left.  Taking the DAF out of the sump re-proportions that
    # column and the fold with it).  daf_place = "side" still switches it on.
    _daf_side = bool(daf and lift and eqt and site_on_ and opts.get("_col_order") and not _daf_cell
                     and str(opts.get("daf_place") or "auto").lower() == "side")
    _daf_ch = (daf_blk_y + DAF_ACCESS) if _daf_cell else 0.0                # lying, with its access strip

    def col1(w1):
        w_s = wl(w1)
        cut1 = (scr["L"] + t) * (scr_h + t) if scr_in else 0.0             # screener channel + its partition wall
        md_ = daf_mode(w1)
        if _daf_cell and w1 >= _daf_cw - 1e-6:                              # DAF in its own cell below the sump
            lift_h = max((la_lift + cut1) / w_s, 1.5) if lift else 0.0
            nt_h = max(1.5, nt["area"] / w1) if nt else 0.0
            return lift_h, nt_h, ((scr_h + t if scr and not scr_in else 0.0) + (lift_h + t if lift else 0.0)
                                  + (nt_h + t if nt else 0.0) + _daf_ch + t)
        cut1 += DAF_MODES[md_]["cut"] if daf else 0.0                       # DAF tanks inside: sump keeps its volume
        lift_h = max((la_lift + cut1) / w_s, (DAF_MODES[md_]["need_h"] if daf else 0.6) + (scr_h + t if scr_in else 0.3)) if lift else 0.0
        nt_h = max(1.5, nt["area"] / w1) if nt else 0.0
        return lift_h, nt_h, (scr_h + t if scr and not scr_in else 0.0) + (lift_h + t if lift else 0.0) + (nt_h + t if nt else 0.0)

    def eqt_room(w1, Hb_):
        """water area the equalization tank gets in a column of width w1 and height Hb_"""
        lh_, _, fx_ = col1(w1)
        # the equalization tank stays a plain rectangle under the sump (user 2026-11-21: "don't change the
        # equalization tank shape - rectangular / square"); the column width beside a narrower sump is a slab
        return (Hb_ - fx_) * w1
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
    _lam_bottom = str(opts.get("lam_placement") or "").lower() == "bottom"
    _mbr_rot90 = str(opts.get("mbr_ro_layout") or "").lower() == "horizontal"
    _split7 = str(opts.get("mbr_ro_layout") or "").lower() == "split"
    _s160 = str(opts.get("mbr_ro_layout") or "").lower() == "s160"    # user 2026-12-01 image 160 arrangement (16 m wide)
    # user 2026-12-04 (sample on image 193): the MBR group at the RIGHT of the MBR / RO section, the RO tanks at
    # the left and the pump room between them - row 1 RO feed (backwash in its corner) | MBR buffer, row 2
    # RO permeate (reject in its corner) | pump room | MBR tanks.  mbr_ro_form = "sample" / "column" forces it.
    _mrf = str(opts.get("mbr_ro_form") or "auto").lower()
    # auto ONLY inside a band of the two-row fold (`_col_order`).  The one-row width-fixed blocks keep the
    # arrangement the user fixed earlier (user 2026-12-04, image 203 vs 204: "this layout arrangement is already
    # fixed, don't change it") - gating these forms on "a client area is given" reached those blocks as well.
    _s193 = (_mrf in ("sample", "s193") or
             (_mrf == "auto" and site_on_ and bool(opts.get("_col_order"))
              and not _split7 and not _s160 and not _mbr_rot90))
    if filt_plant:
        crs = None
    # no lamella settler (circular clarifier scheme, user 2026-11-20: tanks at their calculated size, no open area):
    # the SRS and CRS are small sumps, not a full-height column - they join the sludge units (thickener / press /
    # chemical store) as tanks at their calculated area
    c3_move = [k for k, v in (("srs", srs), ("crs", crs)) if v] if (not lam and not filt_plant and not mfz) else []
    if c3_move:
        srs = crs = None
    # user 2026-11-24 mark-up (image 107): with a lamella settler column the sludge thickener stacks in it under the
    # SRS / CRS (lamella | SRS | CRS | thickener, the column filled exactly); the band under the RO tanks then holds
    # the press area and the chemical store only
    thick3 = g("thick") if (lam and not filt_plant and not mfz and g("mbr") and g("mbrbuf") and g("rofeed")
                            and str(opts.get("thick_col") or "settler") != "band") else None
    # user 2026-12-04 (sample image 196, confirmed): the bottom row runs CHEMICAL STORE | MBR / RO section |
    # LAMELLA SETTLER column | SRS + CRS + THICKENER column | SCREW PRESS column - the settler keeps its own tall
    # column, the three sludge tanks stand in a column of their own beside it, and the store and the press take a
    # column each at the two ends of the row.  sludge_form = "sample" / "stack" forces it either way.
    _sf = str(opts.get("sludge_form") or "auto").lower()
    _lam_u = None
    _s196 = bool(lam and g("dew") and g("bulk") and not filt_plant and not mfz and not _split7 and not _s160
                 and str(opts.get("layout")) != "compact"
                 and (_sf in ("sample", "columns")
                      or (_sf == "auto" and site_on_ and bool(opts.get("_col_order")))))
    _sl_u = {}
    if _s196:
        # everything but the chemical store is drawn inside the MBR / RO section (`_s193` below): the settler band
        # with the SRS / CRS / thickener beside it across the top, the two tank rows under it and the screw press
        # as a column at their right - so none of them keeps a column of its own (user 2026-12-04, image 197)
        _sl_u = dict(lam=lam, srs=srs, crs=crs, thick=g("thick"), dew=g("dew"))
        lam = srs = crs = None
        thick3 = None
        c3_move = []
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
        elif srs and not crs and w3 > math.sqrt(srs["area"] * 2.0) + 1.5 + t and not site_on_:   # (no platform strip in a client's area, 2026-11-26)
            w_s = max(2.0, math.sqrt(srs["area"] * 2.0))
            stack3 = ([("lam", lam["area"] / w3)] if lam else []) + [("srs", max(1.5, srs["area"] / w_s))]
            band3 = "platform"
        else:
            m_srs = 2.0 if (srs and srs["area"] <= 4.3) else 1.5      # minimum-size SRS: 2 x 2 m (user 2026-11-20)
            if site_on_:
                # the SRS / CRS fill their row (user 2026-11-27, 16 m drawing: the concrete strip right of them was
                # marked unwanted), never shallower than 1.7 m ("tank minimum width 1.7 - 2.0 m, not below"): the
                # tank widens to the column up to 1.3 x its area, the placement caps the width
                m_srs = max(1.7, (srs["area"] / w3) if srs else 1.7)
                stack3 = [(k, max(m_, U[k]["area"] / w3)) for k, m_ in (("lam", 0.0), ("srs", m_srs), ("crs", max(1.7, (crs["area"] / w3) if crs else 1.7))) if dict(lam=lam, srs=srs, crs=crs)[k]]
            else:
                stack3 = [(k, max(m_, U[k]["area"] / w3)) for k, m_ in (("lam", 0.0), ("srs", m_srs), ("crs", 1.5)) if dict(lam=lam, srs=srs, crs=crs)[k]]   # min 1.5 m: SRS / CRS keep their area
        if thick3:
            stack3 = stack3 + [("thick", max(1.5, thick3["area"] / w3))]
        return stack3, band3, need(stack3)
    stack3, band3, col3_h = size_col3(w3)

    def fill_col3(Hb):
        """narrow column 3 until the lamella settler + SRS / CRS fill the block height at their calculated areas
        (user 2026-11-03: "increase the length of the lamella settler, adjust length and width, not the area";
        2026-11-04: "any open area after positioning the lamella settler - adjust the lamella settler, SRS and CRS
        length and width to match the free space, not exceeding the calculated area") - down to `w3_floor`;
        only what is still spare at that width becomes the open area"""
        nonlocal w3, stack3, band3, col3_h
        if stack3 and Hb < col3_h - 0.05:              # a lower block (height search): the column widens instead
            lo, hi = w3, 40.0
            for _ in range(40):
                mid_ = (lo + hi) / 2
                if size_col3(mid_)[2] <= Hb:
                    hi = mid_
                else:
                    lo = mid_
            w3 = hi
            stack3, band3, col3_h = size_col3(w3)
            return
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
    _s196_extra = 0.0            # plot length left over, handed to the press / thickener (set in the sizing below)
    # ---------------- column 4: pump room, MBR tanks, MBR buffer, thickener, dewatering, chemical store
    # (MBR followed by RO: the MBR / RO group gets its own two columns A and B with the sludge units in a band
    #  under the RO permeate / reject tanks, so column 4 is empty)
    rofeed, roperm, rorej = g("rofeed"), g("roperm"), g("rorej")
    mbr_ro = bool(g("mbr") and g("mbrbuf") and rofeed)
    mbr, mbrbuf = (None, None) if mbr_ro else (g("mbr"), g("mbrbuf"))
    MIN_H = dict(pump=3.0, mbrbuf=2.0, thick=2.0, dew=3.0, bulk=2.5, srs=1.5, crs=1.5)
    bt = (g("bulk") or {}).get("tgt")                   # chemical bulk storage W x L by capacity (user 2026-11-17)

    def A_(k):
        """area a unit takes in the layout shares: the bulk storage its old 6 x 4 m (the thickener / press rows keep
        their size and place); it is brought to its given size afterwards (block grows)"""
        if k == "bulk" and bt:
            # its own W x L from the start (user 2026-11-24: the stretch to the store's size afterwards lengthened the
            # tanks across the block); Civil option bulk_slot = "old" keeps the earlier 6 x 4 m share
            return 24.0 if str(opts.get("bulk_slot") or "") == "old" else float(bt[0]) * float(bt[1])
        return U[k]["area"]
    r_top = [k for k in ("pump",) if g(k) and not mbr_ro and not filt_ro]   # RO-only filtration: columns A / B instead
    sludge_keys = (["lam"] if _lam_u else []) + c3_move + [k for k in ("thick", "dew", "bulk") if g(k) and not (k == "thick" and thick3)]
    # printing / PVA stream column: the press area goes under the printing units (beside the PVA lamella settler, which
    # sends its sludge to it), so that column is used over its whole height (user 2026-11-20: no spare space)
    dew_p = bool(any(U.get(k) for k in PRN_KEYS) and g("dew") and not filt_plant and not mfz
                 and str(opts.get("layout")) != "compact")
    if dew_p:
        sludge_keys = [k for k in sludge_keys if k != "dew"]
    # MBR + RO: the sludge units (SRS / CRS / thickener / press / chemical store) are their own column right of the
    # MBR / RO pump room (user 2026-11-20), not a band under the RO tanks - the RO tank column is then only as wide as
    # the RO tanks need; filtration-only plants keep their band
    if _s196:
        sludge_keys = ["bulk"] if g("bulk") else []      # the rest is drawn inside the MBR / RO section
    filt_only_ = filt_plant and mbr_ro
    r_bot = [] if (filt_ro or filt_only_ or _s196) else sludge_keys
    sk_A = sludge_keys if filt_only_ else []            # band under the RO tanks (filtration-only MBR + RO plants)
    row_tk = ([k for k in r_bot if U[k]["kind"] in ("tank", "hopper") and k != "lam"]
              if (len(c3_move) and not _s196) else [])          # SRS / CRS / thickener (stacked, not a row, in _s196)
    if len(row_tk) < 2:
        row_tk = []
    # the chemical store keeps a column of its own at the left end of the row
    _bulk_col = bool(_s196 and g("bulk"))
    _dew_col = False

    def _bulk_wid():
        """width of the chemical store's own column (its area over the block height, its own short side at least)"""
        if not _bulk_col:
            return 0.0
        h_ = _f(opts.get("_Hb")) or 12.0          # Hb itself is still being computed on the first calls
        try:
            h_ = Hb if Hb > 0 else h_
        except (NameError, UnboundLocalError):
            pass
        # its calculated area over the column height, but never narrower than its own short side (6 m here) nor
        # wider than its long side - a 4.5 m wide store scored the whole two-row fold out of the client's area
        w_ = max(2.5, A_("bulk") / max(h_ - 2 * t, 1.0))
        if bt:
            w_ = min(max(w_, float(min(bt))), float(max(bt)))
        return round(w_, 3)

    def row_w(k, h):
        """width of sump k in a side-by-side row of height h: a minimum-size SRS / CRS is 2 m (2 x 2 m), else its area"""
        return 2.0 if (k in ("srs", "crs") and U[k]["area"] <= 4.3 and h >= 1.999) else U[k]["area"] / h
    n_mbr = mbr["qty"] if mbr else 0
    mL, mW = (max(mbr["L"], mbr["W"]), min(mbr["L"], mbr["W"])) if mbr else (0.0, 0.0)
    mbr_row = bool(mbr) and n_mbr * mW + (n_mbr - 1) * t <= 6.5              # tanks I..n side by side, long side down
    mb_h = (mL if mbr_row else n_mbr * mW + (n_mbr - 1) * t) if mbr else 0.0
    has_r = bool(r_top or r_bot or mbr or mbrbuf)
    wr_min = max(4.0, (n_mbr * mW + (n_mbr - 1) * t) if mbr_row else mL,
                 math.sqrt(mbrbuf["area"] / 2.0) if mbrbuf else 0.0,          # buffer no slimmer than 2 : 1
                 bt[0] if (bt and "bulk" in r_bot) else 0.0) if has_r else 0.0   # the store's short side fits
    crs_r = bool(crs_band) and filt_ro and "bulk" in r_bot          # CRS right of the chemical store, under the pump room
    if crs_r:
        wr_min = max(wr_min, crs_w + t + 2.5)

    def r_stack(wr):
        top_ =[(k, min(max(MIN_H[k], U[k]["area"] / wr), max(MIN_H[k], pump_w(plan.get("Q")))) if k == "pump"   # room width
                 else max(MIN_H[k], U[k]["area"] / wr)) for k in r_top] + ([("mbr", mb_h)] if mbr else [])          # by capacity
        bot_ = [(k, 0.0 if (_bulk_col and k == "bulk") else                     # drawn as its own column instead
                 max(MIN_H[k], A_(k) / (wr - crs_w - t), crs_h) if (crs_r and k == "bulk") else
                 ((bt[0] if wr >= bt[1] - 1e-6 else bt[1]) if (k == "bulk" and bt and wr >= bt[0] - 1e-6) else   # its own
                  max(MIN_H.get(k, 1.5), A_(k) / wr))) for k in r_bot if k not in row_tk]                  # W x L
        if row_tk:                                       # the small sumps side by side in one row (2026-11-20)
            # row at least 2 m deep: a minimum-size (4 m2) SRS / CRS sump is then 2 x 2 m (user 2026-11-20)
            h_row = max(2.0, sum(U[k]["area"] for k in row_tk) / max(1.0, wr - t * (len(row_tk) - 1)))
            bad_row = (any(h_row > 3.0 * (U[k]["area"] / h_row) for k in row_tk) or
                       sum(row_w(k, h_row) for k in row_tk) + t * (len(row_tk) - 1) > wr + 1e-6)
            if _lam_u and bot_ and bot_[0][0] == "lam":
                # the settler band first, the SRS / CRS / thickener under it (user 2026-12-04 sample) - side by
                # side where the column takes them (wr_min below widens it for that), else one under the other
                bot_ = ([bot_[0]] + [(k, max(2.0 if (k == "srs" and U[k]["area"] <= 4.3) else MIN_H.get(k, 1.5),
                                             U[k]["area"] / wr)) for k in row_tk] + bot_[1:]) if bad_row else \
                       ([bot_[0], ("_row", h_row)] + bot_[1:])
            elif bad_row:
                # bigger tanks would stand as slivers side by side, or the row does not fit across the column
                # bigger tanks would stand as slivers side by side: each one across the column instead
                bot_ = [(k, max(2.0 if (k == "srs" and U[k]["area"] <= 4.3) else MIN_H.get(k, 1.5),   # min SRS: 2 x 2 m
                                U[k]["area"] / wr)) for k in row_tk] + bot_
            else:
                bot_ = [("_row", h_row)] + bot_
        return top_, (max(MIN_H["mbrbuf"], mbrbuf["area"] / wr) if mbrbuf else 0.0), bot_

    def r_need(wr):
        top_, buf_h, bot_ = r_stack(wr)
        return need(top_ + ([("mbrbuf", buf_h)] if mbrbuf else []) + bot_)
    # ---------------- column 2: biological tanks with the distribution / lamella feed tanks cut into their corners
    bio, dt, lft, anox = g("bio"), g("dt"), g("lft"), g("anox")
    n_bio = bio["qty"] if bio else 0
    split = n_bio >= 2                                                       # nested tanks straddle the Bio-I/II wall
    k0 = n_bio // 2 - 1 if split else 0                                      # tank just above that wall (top = 0)
    # user 2026-12-03 (image 185, "rotate the biological system -90 degree at its position"): bio_orient="up"
    # turns the whole biological group a quarter turn clockwise in its own footprint - the tanks stand SIDE BY
    # SIDE as full-height columns, the distribution tank band across their common wall at the top, the lamella
    # feed tank across it at the foot, the blower / panel block between them (WTT samples 02 / 04)
    _bo_ = str(opts.get("bio_orient") or "auto").lower()
    bio_auto = split and _bo_ in ("", "auto")
    bio_up = split and _bo_ in ("up", "side", "90", "-90")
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
        # minimum row 2 m (user 2026-11-24: tanks at their calculated size): a shallow row gets its backwash / reject
        # tank beside the RO tank instead of a deeper row round a corner notch (placement below)
        if rofeed:
            ro_cells_f["rofeed"] = (rofeed["area"] + ((bw_["L"] + t) * (bw_["W"] + t) if bw_ else 0.0), max(2.0, bw_["W"]) if bw_ else 2.0)
        if roperm:
            ro_cells_f["roperm"] = (roperm["area"] + ((rw_ + t) * (rr_["area"] / rw_ + t) if rr_ else 0.0), max(2.0, rr_["area"] / rw_) if rr_ else 2.0)
        nat = [math.sqrt(a * FILT_RATIO) for a, _ in ro_cells_f.values()]
        w4_f = max(4.0, (bw_["L"] + t + 2.0) if bw_ else 0.0, (rw_ + t + 2.0) if rr_ else 0.0, sum(nat) / len(nat))
        ro_rows_f = [(k, max(m, a / w4_f)) for k, (a, m) in ro_cells_f.items()]
        wbB_f = pump_w(plan.get("Q")) if g("pump") else 0.0
        crs_h = crs_band["area"] / (wbB_f or crs_w) if crs_band else 0.0
        band_f = (max(3.0, sum(A_(k) for k in sludge_keys) / w4_f if sludge_keys else 0.0, crs_h)
                  if (sludge_keys or crs_band) else 0.0)
    # MF scheme: the clarifier cell (bottom band) + the screw press area over the sludge row (top band)
    mf_hmin = (U["clar"]["L"] + t + 2.5 + t + 4.0) if mfz else 0.0
    Hb = max(0.0 if filt_plant else 12.0, Hb_bio, col3_h, mf_hmin, fixed1 + (3.0 if eqt else -t), (need(ro_rows_f) + (t + band_f if band_f else 0.0)) if ro_rows_f else 0.0,
             r_need(8.0) if has_r and not filt_plant else 0.0,
             (mstack + 4 * t + 8.0 + sum(MIN_H[k] + t for k in sk_A)) if mbr_ro else 0.0)   # column A + sludge band
    plan["_Hb_nat"] = round(Hb, 3)
    plan["_Hb_search"] = not filt_plant and not mfz
    Hb_f = _f(opts.get("_Hb"))
    if Hb_f > 0 and not filt_plant and not mfz:
        # block height chosen by layout_block()'s search (user 2026-11-20: tanks at their calculated size, the block
        # rebalanced and shrunk): never below what column 1 (sump / screener / DAF) and the MBR stack need
        Hb = max(Hb_f, fixed1 + (3.0 if eqt else 0.0), (mstack + 4 * t + 6.0) if mbr_ro else 0.0, 6.0)
    # circular clarifier in its own square cell inside the block (two-row layout, user 2026-11-20 sample): a column of
    # its own, the block at least that high
    clar_c = U.get("clar") if not mfz else None
    if clar_c:
        Hb = max(Hb, float(clar_c["L"]))
        plan["_Hb_nat"] = round(max(plan["_Hb_nat"], float(clar_c["L"])), 3)
    side1 = None                                      # (sump width, equalization tank width): side by side, full height
    wrap2 = None                                      # (sump width, sump height): EQ L-shaped round the sump (sample 04)
    if eqt:
        # column 1 as narrow as the equalization tank allows at its calculated area (wrapped round the sump), never
        # narrower than the screener channel / DAF row need (user 2026-11-20: tanks at their calculated size)
        w1_hard = max((scr["L"] + 0.5) if scr else 0.0, 3.0, daf_w_min if daf and lift else 0.0)
        def w1_from(lo_):
            if eqt_room(lo_, Hb) >= eqt["area"]:
                return lo_
            lo, hi = lo_, 200.0
            for _ in range(60):
                m_ = (lo + hi) / 2
                lo, hi = (lo, m_) if eqt_room(m_, Hb) >= eqt["area"] else (m_, hi)
            return hi
        w1 = w1_from(w1_hard)
        # (user 2026-12-04: the guard "and not site_on_" kept this out of every client-area layout, where the
        #  standing DAF is exactly what forces the sump over its area and the inlet column too wide to keep the
        #  equalization tank beside it - the comparison below decides it on the sump's excess either way)
        if daf and lift and daf_mode(w1) == "up" and DAF_MODES["across"]["need_w"] > w1 + 1e-6:
            # the DAF standing lengthwise can force a sump far over its calculated area (given width 16 m, user
            # 2026-11-26: a 10.6 x 9.8 m sump for 37.5 m2); the lying DAF in the slightly wider column it needs is
            # tried too and the column whose sump is nearest its calculated area is kept
            def sump_ex(w_):
                cut_ = ((scr["L"] + t) * (scr_h + t) if scr_in else 0.0) + DAF_MODES[daf_mode(w_)]["cut"]
                # the column carries the equalization tank too, so its excess counts as well (user 2026-12-04:
                # judging it on the sump alone bought a 10.90 m wide column that blew the EQ up to 102 m2 for a
                # 56 m2 tank, and made the inlet column too wide to keep both in one row)
                return (col1(w_)[0] * w_ - cut_ - la_lift) + max(0.0, eqt_room(w_, Hb) - eqt["area"])
            w_ac = w1_from(DAF_MODES["across"]["need_w"])
            if sump_ex(w_ac) < sump_ex(w1) - 1.0:
                w1 = w_ac
        # eqt_shape (user 2026-12-04, image 187: "change the equalization tank shape to rectangular, both tanks at
        # their calculated area and a limited cushion"): "rect" (the default now) keeps the inlet group as ONE
        # column with the two tanks stacked as plain rectangles, each at its own area - neither the L-shaped
        # sample 04 tank ("wrap") nor the side-by-side sample 06 pair ("side"), which splits them apart
        # user 2026-12-04 (last round): the sump must stay at its calculated volume AND no open strip may be left
        # beside it - only the wrapped (sample 04) equalization tank does both, since the strip beside the sump
        # becomes part of the EQ instead of a slab.  Both tanks then sit exactly on their calculated areas.
        _eqs = str(opts.get("eqt_shape") or "rect").lower()
        if _eqs in ("side", "side1", "sample06", "auto") and lift and not nt and (scr_in or not scr) and Hb > 0:
            # column 1 the other way (user 2026-11-26, sample 06 and the marked 16 / 18 m drawings: no slab beside
            # or under the equalization tank): the sump and the equalization tank side by side, both the full column
            # height - kept when that leaves less tank area over calculation than the sump over the tank (the
            # standard at its natural height: the sump over the tank, both at their area)
            cut0_ = (scr["L"] + t) * (scr_h + t) if scr_in else 0.0

            def sump_ex1(w_, h_, md_):
                return w_ * h_ - cut0_ - (DAF_MODES[md_]["cut"] if daf else 0.0) - la_lift
            ex_st = max(0.0, sump_ex1(w1, col1(w1)[0], daf_mode(w1))) + max(0.0, eqt_room(w1, Hb) - eqt["area"])
            w_s1 = max(w_l_min, (la_lift + cut0_ + (DAF_MODES["up"]["cut"] if daf else 0.0)) / Hb)
            md1 = daf_mode(w_s1)
            ok1 = (not daf) or (DAF_MODES[md1]["need_h"] + (scr_h + t if scr_in else 0.3) <= Hb + 1e-6)
            w_e1 = eqt["area"] / Hb
            if ok1 and w_e1 >= 2.0 and max(0.0, sump_ex1(w_s1, Hb, md1)) < ex_st - 1.0:
                side1 = (w_s1, w_e1)
                w1 = w_s1 + t + w_e1
        # the L-shaped (sample 04) equalization tank only on request now: the user asked on 2026-12-04 (image 187)
        # for "the equalization tank in rectangular shape", so the plain stacked column is the default again
        if _eqs in ("wrap", "l", "sample04") and site_on_ and lift and not nt and (scr_in or not scr) and Hb > 0:
            # EQ wraps round the sump's top-left corner (user 2026-11-27 sample 04 and the marked 16 m drawing:
            # "remove unwanted area, adjust and rearrange the lifting sump and equalization tank" - the pump
            # platform under the side-by-side sump was crossed out): the sump at its volume in the top-left,
            # the EQ L-shaped round it at ITS calculated area, the column exactly as wide as the two need
            w_s2 = max(w_l_min, 3.0)
            h_s2 = col1(w_s2)[0]
            w1_2 = (eqt["area"] + (w_s2 + t) * (h_s2 + t)) / Hb
            arm_2 = w1_2 - w_s2 - t
            if h_s2 + t + 2.0 <= Hb + 1e-6 and arm_2 >= 1.5 and w1_2 < w1 - 0.3:
                wrap2 = (w_s2, h_s2)
                side1 = None
                w1 = w1_2
        if _s160 and lift and not nt:                     # image 160: lifting sump over the equalization tank, plain rectangles
            wrap2, side1 = None, None
            w1 = w1_from(w1_hard)
            # the DAF standing lengthwise ("up") in a narrow column forces the sump much higher than its calculated
            # area (user 2026-12-03: 10.6 x 9.8 m sump for 37.5 m2 on a 16 m site); the lying ("across") DAF needs
            # a slightly wider column but keeps the sump near its calculated area - try it and keep whichever gives
            # less excess sump area (same logic as the non-site_on_ fix above, extended here for s160)
            if daf and daf_mode(w1) == "up" and "across" in DAF_MODES:
                def _sump_ex_s(w_):
                    md__ = daf_mode(w_)
                    cut__ = ((scr["L"] + t) * (scr_h + t) if scr_in else 0.0) + (DAF_MODES[md__]["cut"] if md__ else 0.0)
                    return col1(w_)[0] * w_ - cut__ - la_lift
                _w_ac = w1_from(DAF_MODES["across"]["need_w"])
                if _sump_ex_s(_w_ac) < _sump_ex_s(w1) - 1.0:
                    w1 = _w_ac
        lift_h, nt_h, fixed1 = col1(w1)
    fill_col3(Hb)
    top = t + Hb
    wd = hd = 0.0
    if dnt_col:                                       # full height at its area; never narrower than 2.5 m (rest = open area)
        wd = max(LAM_MIN_W, dnt_col["area"] / Hb)
        hd = min(Hb, dnt_col["area"] / wd)
    w2 = hb = wbio = 0.0
    mid = mid_x = None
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
        if bio_auto:
            # auto: turn the group only where that clearly improves the tanks' proportion - a long shallow pair
            # (the folded two-row blocks: 20.7 x 7.5 m bands) becomes two near-square columns, while a group that
            # is already in proportion keeps the standard stacked form
            asp_a = max(w2, hb) / max(1e-6, min(w2, hb))
            wu_ = (bio["area"] + cut()) / Hb
            asp_u = max(wu_, Hb) / max(1e-6, min(wu_, Hb))
            # only inside a client's area, where the user asked for it (image 185); an automatic block keeps the
            # arrangement they have been approving all along unless bio_orient says otherwise.  In a band of the
            # two-row fold (`_col_order`) the turned pair is the approved form whatever the row's proportion -
            # the aspect test flipped it back as soon as the fold re-balanced its rows (user 2026-12-04)
            # ONLY in a band of the two-row fold (`_col_order`), where the user approved the turned pair on
            # 2026-12-03.  A one-row block keeps the stacked tanks (user 2026-12-04: "this layout arrangement is
            # fixed, why did you change the biological tanks' orientation" on the 16 m width-only drawing) - the
            # aspect test that used to decide it reached those blocks too.
            bio_up = site_on_ and bool(opts.get("_col_order"))
        if bio_up:
            # rotated: every tank is a full-height column, so the DT band and the lamella feed tank run ALONG the
            # common wall in y (they must fit the block height) and their notches cut into the tanks in x (the
            # "leaves the tank usable" limit therefore applies to the tank's width, not its height)
            for _ in range(4):
                lim_u = ((bio["area"] + cut()) / Hb - 1.5) * 2.0 - t
                ch_ = False
                if A_s and dt_h > lim_u:
                    dt_h = max(2.0, lim_u)
                    dt_w, dn_w = lens()
                    ch_ = True
                if lft_w and lft_h > lim_u:
                    lft_h = max(2.0, lim_u)
                    lft_w = lft["area"] / lft_h
                    ch_ = True
                if not ch_:
                    break
            wbio = (bio["area"] + cut()) / Hb
            if wbio >= 3.0 and w_min <= Hb:
                hb, w2 = Hb, n_bio * wbio + t * (n_bio - 1)
            else:
                bio_up = False                # no room along the common wall: keep the standard arrangement
                w2 = (bio["area"] + cut()) / hb
        if not bio_up:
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
    a_ext = 0.0                                          # column A widened beside the RO tanks for the sludge band
    if ro_rows_f:
        wa, wbB = w4_f, wbB_f
    sb_keys, sb_w_ = [], {}
    ro_floor_ = []                                       # RO feed floor depth for the skid when the band carries the rest
    pump_floor_ = []                                     # [True]: the band under the RO tanks is the pump room floor
    pump_y0_ = []                                        # [y]: bottom of the pump room over a spanning permeate row
    CIP_H_ = 3.12                                        # WTT CIP skid block length (the sheet draws it upright)

    def sludge_band(spare_, span_, allow_=0.0):
        """critical case of the MBR + RO group (user 2026-11-24 sample): which units of the sludge column fit a band of
        height spare_ - t and length span_ under the RO tanks - tanks at their calculated area, the press area /
        chemical store at least their size; one of those areas takes the rest of the band length (an area, never a
        tank, grows). The band may grow by up to allow_ m beyond span_ (column A widens beside the RO tanks, user
        2026-11-24 mark-up: the pump room keeps its 4 - 4.5 m) when the units want more. Returns (keys, widths, span
        used); None when the band is too low or holds no area unit."""
        if str(opts.get("sludge_band") or "auto").lower() in ("no", "0", "false", "off") or not r_bot:
            return None
        hB_ = spare_ - t
        if hB_ < SB_MIN_H - 1e-6:
            return None
        # (user 2026-11-30: with BOTH L and W given the block must fill the full width, so the band may deepen
        #  beyond SB_MAX_H - a separate sludge column would cost length, a deeper band costs none)
        if site_on_ and hB_ > SB_MAX_H + 1e-6 and not (_site_dims(plan)[0] < 1e5 and _site_dims(plan)[1] and not opts.get("_col_order")):
            return None                                  # a band that deep would stretch the press / store (2026-11-26)
        keys_, w_, want_, used_ = [], {}, {}, 0.0
        for k in r_bot:
            u_ = U[k]
            if site_on_ and k == "dew" and "BELT" not in u_["name"].upper() and hB_ < DEW_MIN_H - 1e-6:
                continue                                 # screw press, poly unit and pumps need the depth (image 120)
            if site_on_ and k == "bulk" and bt and hB_ < 0.9 * min(float(bt[0]), float(bt[1])) - 1e-6:
                continue                                 # the store near its own W x L (the standard: 8.0 x 5.72 for 6 x 10), never a shallow strip
            if u_["kind"] in ("tank", "hopper"):
                if hB_ < MIN_H.get(k, 1.5) - 1e-6:
                    continue
                wk = max(2.0 if k in ("srs", "crs") and u_["area"] <= 4.3 else 1.5, u_["area"] / hB_)
                wmin = wk
            elif k == "bulk" and bt:
                s_, l_ = sorted(float(v) for v in bt[:2])
                # the store's own W x L where the band is deep enough; else its area in the available depth - and
                # where the band is too short for that, whatever length is left (user 2026-11-24: "if the area is
                # insufficient, don't proceed on the given length / width - proceed on the available length and
                # width"), never under 2.5 m
                if hB_ < 2.5 - 1e-6:
                    continue
                wk = s_ if hB_ >= l_ - 1e-6 else l_ if hB_ >= s_ - 1e-6 else s_ * l_ / hB_
                wmin = 2.5                               # the store takes what the band leaves (user 2026-11-25)
            else:
                if hB_ < MIN_H.get(k, 2.5) - 1e-6:
                    continue
                wk = max(MIN_H.get(k, 2.5), u_["area"] / hB_)
                wmin = MIN_H.get(k, 2.5)
                if k == "dew" and "BELT" not in u_["name"].upper() and hB_ < 7.0:
                    # low screw press area (user 2026-11-25, image 109): the pump sets in a column beside the
                    # screw press + poly unit at their TRUE size (the WTT blocks, never shrunk to rectangles) and a
                    # small electrical panel - DEW_EQ_W wide at least; the chemical store gives the length
                    wk = max(wk, DEW_EQ_W)
                    wmin = max(wmin, DEW_EQ_W)
            if used_ + wmin + (t if keys_ else 0.0) > span_ + allow_ + 1e-6:
                continue
            used_ += wmin + (t if keys_ else 0.0)
            keys_.append(k)
            w_[k] = wmin
            want_[k] = wk
        areas_ = [k for k in keys_ if U[k]["kind"] not in ("tank", "hopper")]
        if not areas_:
            return None
        # the band grows (column A widens) up to what the units want, as far as allow_ permits
        total_ = sum(want_[k] for k in keys_) + t * (len(keys_) - 1)
        if total_ > span_ + 1e-6 and allow_ > 1e-6:
            span_ = min(total_, span_ + allow_)
        span_ = max(span_, used_)                        # at least the minimum widths admitted above
        # the length left after the minimum widths: to the areas, first up to what they want (in proportion), the
        # rest in proportion to their sizes
        rest_ = span_ - used_
        short_ = {k: max(0.0, want_[k] - w_[k]) for k in areas_}
        tot_s = sum(short_.values())
        if tot_s > 1e-6:
            f_ = min(1.0, rest_ / tot_s)
            for k in areas_:
                w_[k] += short_[k] * f_
            rest_ -= tot_s * f_
        if rest_ > 1e-6:
            tot_w = sum(want_[k] for k in areas_) or 1.0
            for k in areas_:
                w_[k] += rest_ * want_[k] / tot_w
        return keys_, w_, span_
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
        # the filtration room floor over the RO feed / permeate tanks carries the RO skid (7 x 2 m, 7 x 3.5 m above
        # 1000 KLD), the CIP skid and the dosing tanks: rows at least that deep, the column at least the skid long; the
        # tanks themselves are cut back to their calculated volume, the rest of the row is slab (2026-11-20)
        skid_w = 3.5 if float(plan.get("Q") or 0.0) > 1000.0 else 2.0
        if filt_only:
            # tanks at their calculated size (user 2026-11-24): a shallow RO feed / permeate row gets its backwash /
            # reject tank beside it (placement below) instead of a deep row round a corner notch
            mins["rofeed"] = max(2.0, bwU["W"]) if bwU else 2.0
            if rmode == "inside":
                mins["roperm"] = 2.0
        mins0 = dict(mins)                               # without the equipment floor (the sludge band case below)
        if not filt_only and roperm:
            mins["rofeed"] = max(mins["rofeed"], skid_w + 1.5,
                                 (bwU["W"] + t + 0.3 + skid_w + 0.7) if bwU else 0.0)   # skid above the backwash tank
            mins["roperm"] = max(mins["roperm"], 3.5)
        mcut = (mL_ + t) * (mstack + t)                  # MBR tanks at true size, against the pump room wall
        # MBR tank arrangements for submerged MBR (user 2026-11-27 sample image, arrangements 01 - 03): Civil option
        # mbr_arrangement="row" stands the tanks in a ROW under the buffer. NEVER automatic: the tanks' long side
        # must face the MBR pump room (user 2026-11-27 marked drawings: "MBR tank rotate 90 degree - the MBR tank
        # faces the MBR pump room"), so the stack against the pump room wall is the standard
        mbr_rot = str(opts.get("mbr_arrangement") or "") == "row" and mL_ < mstack - 1e-6 and not filt_only
        m_w, m_h = (mstack, mL_) if mbr_rot else (mL_, mstack)   # MBR block: width x height in column A
        wbB = pump_w(plan.get("Q"))                                # the pump room strip (width by capacity)
        band_a = sum(A_(k) for k in sk_A)
        wa = max(4.0, m_w + t + 2.0, (bwU["L"] + t + 2.0) if bwU else 0.0, (rej_w + t + 2.0) if rmode == "inside" else 0.0,
                 7.6 if (not filt_only and roperm) else 0.0,                 # RO skid 7 m long + 0.6 m clear
                 (B_["area"] + mcut + sum(a for _, a in cells)) / max(Hb - t * len(cells) - (3.0 + t if sk_A else 0.0), 1.0))

        ro1_w = {}

        def ro_one(w):
            """small RO tanks (sludge band case, 2026-11-24): RO permeate | RO reject | MBR backwash | RO feed side by
            side in one row of column A, the RO feed by the pump room - (row height, widths, m2 over calculation)"""
            its_ = [(k, U[k]["area"]) for k in ("roperm", "rorej") if g(k)] + ([("bw", None)] if bwU else []) + [("rofeed", rofeed["area"])]
            fw_ = bwU["L"] if bwU else 0.0
            flex_ = sum(a_ for _, a_ in its_ if a_ is not None)
            h_ = max(2.0, bwU["W"] if bwU else 0.0, flex_ / max(w - fw_ - t * (len(its_) - 1), 1.0))
            for _ in range(200):                         # deeper until the 1.5 m minimum widths fit across
                ws_ = {k: (fw_ if k == "bw" else max(1.5, a_ / h_)) for k, a_ in its_}
                left_ = w - sum(ws_.values()) - t * (len(its_) - 1)
                if left_ >= -1e-6:
                    break
                h_ += 0.05
            else:
                return None
            ws_["rofeed"] += left_
            ex_ = sum(max(0.0, ws_[k] * h_ - (a_ if a_ is not None else bwU["L"] * bwU["W"])) for k, a_ in its_)
            return h_, ws_, ex_

        perm_span_ = []                                   # [span]: RO permeate + reject row across columns A and B

        # the WTT sample RO arrangements (user 2026-11-26, image 115) as alternatives in the critical case, the one
        # with the least tank area over calculation wins: 01 = the standard (feed with the backwash in its top-right
        # corner over the L-shaped permeate round the reject, pump room beside), 02 = the "front" reject mode (reject
        # under the pump room), 03 = the feed fills column A, the permeate (reject in its top-right corner) at the
        # foot of column B under the pump room, 04 = the reject under the feed in column A, the permeate across
        # columns A and B under both
        def ro_alt3(w, h_top_):
            if not (roperm and rofeed) or crs_band:
                return None
            fcell_ = rofeed["area"] + ((bwU["L"] + t) * (bwU["W"] + t) if bwU else 0.0)
            hf_ = max(mins["rofeed"], fcell_ / w)
            pcell_ = pa + ((rej_w + t) * (rej_h + t) if rorej else 0.0)
            hp_ = max((rej_h + t + 1.0) if rorej else 2.0, pcell_ / wbB)
            pump_min_ = max(5.0, float(U["pump"]["area"]) / wbB) if U.get("pump") else 5.0
            if hp_ + t + pump_min_ > h_top_ + t + hf_:    # the pump room over the permeate, beside the MBR stack + feed
                return None
            ex_ = max(0.0, w * hf_ - fcell_) + max(0.0, wbB * hp_ - pcell_)
            return ex_, [("ro3", hf_)], dict(_alt=3, hp=hp_, rw=rej_w, rh=rej_h)

        def ro_alt4(w):
            if not (roperm and rofeed and rorej) or crs_band:
                return None
            fcell_ = rofeed["area"] + ((bwU["L"] + t) * (bwU["W"] + t) if bwU else 0.0)
            hf_ = max(mins["rofeed"], fcell_ / w)
            hr_ = max(1.0, ra / w)
            span_ = w + t + wbB
            hp_ = max(2.0, pa / span_)
            ex_ = max(0.0, w * hf_ - fcell_) + max(0.0, w * hr_ - ra) + max(0.0, span_ * hp_ - pa)
            return ex_, [("rofeed", hf_), ("rorej", hr_), ("roperm", hp_)], dict(_alt=4, span=span_)

        def a_stack(w):
            """top block (MBR buffer left of / over the MBR tanks), the RO tanks, then (filtration-only plants) one band
            under the RO permeate / reject tanks across columns A and B: thickener | press | chemical store side by side"""
            th_ = max(m_h, (B_["area"] + mcut) / w)
            if site_on_ and 0.0 < th_ - m_h - t < 0.3:
                th_ = max(m_h, B_["area"] / max(w - m_w - t, 1.0))   # plain rectangle beside the MBR block, at its area
            rows = [("top", th_)]
            for k, a in cells:
                if k == "roperm" and perm_span_:         # permeate (+ reject at its end) across both columns
                    rows.append((k, max(mins[k], (pa + ra) / perm_span_[0])))
                else:
                    rows.append((k, max(mins[k], a / w)))
            span = w + t + (4.0 if bt else wbB) - t * (len(sk_A) - 1)   # sized store: rows as with the 4 m room
            return rows, ([("band", max(3.0, band_a / span))] if sk_A else [])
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
            # widen only while it makes the rows shallower: rows at their minimum depth (RO skid floor, backwash tank,
            # MBR stack) deeper than the block are not helped by a wider column (it ran on to 80 m, user 2026-11-25)
            need_min_ = need(sum(a_stack(1e4), []))
            while need(sum(a_stack(wa), [])) > max(Hb, need_min_) + 1e-6 and wa < 80.0:
                wa += 0.1
            if 0.0 < max(m_h, (B_["area"] + mcut) / wa) - m_h - t < (0.3 if site_on_ else MIN_STRIP):
                wa = max(wa, B_["area"] / m_h + m_w + t)   # thin buffer arm over the MBR tanks: rectangle beside them
            a_rows, band = a_stack(wa)
            spare = Hb - need(a_rows + band)
            # the band under the RO tanks lies in column A only (user 2026-11-24 mark-up: the pump room keeps its
            # 4 - 4.5 m over the whole height); column A may widen beside the RO tanks for it - as far as a given
            # client length allows, freely in auto / width-only mode
            L_site = _site_dims(plan)[0]
            known_ = t + sum(w_ + t for w_ in (w1, wd, w2, (w3 if stack3 else 0.0), wa, wbB) if w_ > 0)
            # user 2026-11-25 (image 108): the band never runs past the pump room (no strip beside it) - the store
            # takes what the RO column + pump room give
            allow_b = 0.0
            # user 2026-11-24 mark-up (image 107): the band runs under the RO tanks AND the pump room (the chemical
            # store under the pump room, right of the press area); the pump room stops above it
            bspan_ = wa + t + wbB
            sb_ = sludge_band(spare, bspan_, allow_b) if not band else None
            mins_f = dict(mins)
            if not band and r_bot:
                # the band under the RO tanks is part of the filtration room floor (user 2026-11-24 sample: the CIP
                # skids stand over it): the RO feed / permeate rows need not be deep enough for the skids themselves
                # - the tanks at their calculated size, the band takes the rest of the column
                mins.clear()
                mins.update(mins0)
                if rmode == "inside":                    # reject beside the permeate tank when the row is shallow
                    mins["roperm"] = 2.0
                if site_on_ and str(opts.get("sludge_band") or "auto").lower() not in ("no", "0", "false", "off"):
                    # the standard band (press area / chemical store under the RO tanks, the pump room stopping above
                    # it) first (user 2026-11-26, marked 18 m drawing): column A widens until the whole sludge column
                    # fits the band at its size, before those units go to a stretched column of their own
                    wa0_ = wa
                    for i_ in range(1, 61):
                        wt_ = wa0_ + 0.25 * i_
                        if wt_ > wa0_ * 1.8 + 1e-6:
                            break
                        a2t_, b2t_ = a_stack(wt_)
                        sbt_ = sludge_band(Hb - need(a2t_ + b2t_), wt_ + t + wbB, allow_b)
                        if os.environ.get("CD_DEBUG"):
                            print("  band try Hb=%.2f (_Hb=%s) wa=%.2f rows=%s need=%.2f spare=%.2f -> %s" % (Hb, opts.get("_Hb"), wt_, [(k, round(h, 2)) for k, h in a2t_], need(a2t_ + b2t_), Hb - need(a2t_ + b2t_), sbt_ and sbt_[0]))
                        if sbt_ and len(sbt_[0]) == len(r_bot):
                            wa = wt_
                            break
                    if wa > wa0_:
                        a_rows, band = a_stack(wa)
                        spare = Hb - need(a_rows + band)
                        bspan_ = wa + t + wbB
                        sb_ = sludge_band(spare, bspan_, allow_b)
                opts_ = []
                a2_, b2_ = a_stack(wa)
                ex2_ = sum(max(0.0, h_ * wa - a_) for (k_, h_), (_, a_) in zip(a2_[1:], cells))
                opts_.append((ex2_, a2_, b2_, None))
                # (a permeate row running on under the pump room was tried 2026-11-24; the later mark-up keeps the
                #  pump room a full-height 4 - 4.5 m column, so that option is off)
                r1_ = ro_one(wa)
                if r1_:                                  # small RO tanks: all of them in one row
                    h1_, w1s_, ex1_ = r1_
                    opts_.append((ex1_, a2_[:1] + [("ro1", h1_)], b2_, w1s_))
                # WTT sample arrangements 03 / 04: alternatives for the critical case only (user 2026-11-26: "if you
                # face any critical / complication use this idea") - a client's area given, or asked for by the
                # Civil option ro_arrangement; the automatic layout keeps the standard arrangement
                if (site_on_ and opts.get("_ro_alts")) or str(opts.get("ro_arrangement") or "auto") != "auto":
                    # (user 2026-11-26, marked 16 m drawing "where is the RO pump room": only in the search's second
                    #  pass, when no layout with the standard arrangement lies inside the client's area)
                    for alt_ in (ro_alt3(wa, a2_[0][1]), ro_alt4(wa)):
                        if alt_:
                            opts_.append((alt_[0], a2_[:1] + alt_[1], b2_, alt_[2]))
                floor_need_ = mins_f.get("rofeed", 0.0) + t + mins_f.get("roperm", 0.0)
                # equipment floor of its own (pump room under the RO tanks): the RO skid above the CIP skids
                eq_need_ = skid_w + 1.5 + CIP_H_ + 0.9
                n_cip_c = max(1, int(plan.get("cip_skids") or 1))
                # room long enough: the CIP skids and the dosing tanks beside the RO skid, so the floor is only as
                # deep as the CIP skid needs (user 2026-11-24: a cushion for the skid, not an excess)
                side_eq_ = wa + t + wbB >= 7.6 + 0.3 + n_cip_c * 2.16 + 0.8 + 3.4
                if side_eq_:
                    eq_need_ = max(skid_w + 1.5, CIP_H_ + 0.9)
                done_ = False
                def opt_key(o_):
                    """options holding the whole sludge column in the band first (the right-hand column goes), then
                    the least tank area over calculation"""
                    sp_ = Hb - need(o_[1] + o_[2])
                    sbx_ = sludge_band(sp_, bspan_, allow_b)
                    miss_ = len(r_bot) - (len(sbx_[0]) if sbx_ else 0)
                    # Civil option ro_arrangement 3 / 4: that WTT sample arrangement first (user 2026-11-26)
                    want_ = str(opts.get("ro_arrangement") or "")
                    pref_ = 0 if (want_ and str((o_[3] or {}).get("_alt", "")) == want_) else 1
                    return (miss_, pref_, o_[0])
                for ex_, ar_, br_, w1s_ in sorted(opts_, key=opt_key):
                    sp_ = Hb - need(ar_ + br_)
                    sbx_ = sludge_band(sp_, bspan_, allow_b)
                    if sbx_:
                        # the RO skid / CIP floor that runs on over the band must fit in what the press area /
                        # chemical store have beyond their own size (their equipment keeps clear of it)
                        # (user 2026-11-25: the CIP skids stand in the permeate row, reaching up beside the RO skid,
                        #  never over the band - no floor needed there)
                        over_ = 0.0
                        # (the chemical store takes the available area anyway - user 2026-11-24 - so all of it
                        #  beyond a 2.5 m strip counts as room for the skids)
                        room_ = sum(max(0.0, sbx_[1][k] * (sp_ - t) - (2.5 * (sp_ - t) if k == "bulk" else A_(k)))
                                    for k in sbx_[0] if U[k]["kind"] not in ("tank", "hopper"))
                        # (and only a strip of it: deeper, the skids would cover the press itself - small RO
                        # plants like PROP-26-11-0026 keep the earlier arrangement, 2026-11-24)
                        if over_ > room_ + 1e-6 or over_ > SB_OVER_MAX * wa + 1e-6:
                            sbx_ = None
                    if sbx_ and need(ar_[1:]) + sp_ >= floor_need_ - 1e-6:
                        a_rows, band, spare, sb_ = ar_, br_, sp_, sbx_
                        ro_floor_[:] = [mins_f.get("rofeed", 0.0)]
                        if w1s_:
                            ro1_w.update(w1s_)
                            rmode = "row"
                        done_ = True
                        break
                if not done_:
                    # small RO tanks under a big equipment floor (user 2026-11-24: tank sizes are fixed by flow and
                    # retention time, whatever the area): the tanks at their calculated size, the floor under them is
                    # the MBR / RO pump room (RO skid, CIP and dosing on it) - never a stretched tank or free space
                    for ex_, ar_, br_, w1s_ in sorted(opts_, key=lambda o_: o_[0]):
                        sp_ = Hb - need(ar_ + br_)
                        if sp_ - t >= eq_need_ - 1e-6:
                            a_rows, band, spare = ar_, [("band", sp_ - t)], 0.0   # the band fills the column
                            pump_floor_[:] = [True, side_eq_]
                            if w1s_:
                                ro1_w.update(w1s_)
                                rmode = "row"
                            done_ = True
                            break
                if not done_:
                    mins.clear()
                    mins.update(mins_f)
                elif ro1_w.get("_alt"):
                    plan["ro_arrangement"] = int(ro1_w["_alt"])
                    annotate(rofeed, f"WTT RO arrangement {int(ro1_w['_alt']):02d}")
                    if ro1_w["_alt"] == 4:
                        perm_span_[:] = [ro1_w["span"], 4]
            if sb_:
                a_ext = max(0.0, sb_[2] - bspan_)        # column A widened beside the RO tanks for the band
                # critical case (user 2026-11-24 sample on PROP-26-10-0111): the RO tanks stay at their calculated
                # size and the spare column height under them takes the sludge units (thickener | screw press area |
                # chemical store) in a band across columns A and B - their own column at the right end goes
                sb_keys[:], sb_w_ = sb_[0], sb_[1]
                band = [("band", spare - t)]
                r_bot = [k for k in r_bot if k not in sb_keys]
                row_tk = [k for k in row_tk if k not in sb_keys]
                if len(row_tk) < 2:
                    row_tk = []
                has_r = bool(r_top or r_bot or mbr or mbrbuf)
            elif band:
                band = [("band", band[0][1] + spare)]       # spare height to the band (press / chemical store widen)
            elif spare > 0.05:
                a_rows = [(k, h + spare) if k == "rofeed" else (k, h) for k, h in a_rows]
                annotate(rofeed, "enlarged to fill the column")
    # column 4 width: the narrowest that keeps the MBR buffer centred on the Bio-I/II wall, else a plain stack
    wr, seq_r = 0.0, []
    if _lam_u and row_tk:
        # wide enough for the SRS / CRS / thickener to stand side by side under the settler band (the sample form)
        w_ = max(4.0, wr_min - (_bulk_wid() + t if _bulk_col else 0.0))
        for _ in range(300):
            h_ = max(2.0, sum(U[k]["area"] for k in row_tk) / max(1.0, w_ - t * (len(row_tk) - 1)))
            if not (any(h_ > 3.0 * (U[k]["area"] / h_) for k in row_tk) or
                    sum(row_w(k, h_) for k in row_tk) + t * (len(row_tk) - 1) > w_ + 1e-6):
                break
            w_ += 0.1
        wr_min = max(wr_min, w_ + (_bulk_wid() + t if _bulk_col else 0.0))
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
        if _s196 and r_bot and Hb > 0:
            # the SRS / CRS / thickener column: only as wide as filling the row height needs, so no empty foot
            # is left under them (the 4 m default width left a 23 m2 pocket)
            _at = sum(U[k]["area"] for k in r_bot)
            wr = max(2.0, round(_at / max(Hb - t * max(0, len(r_bot) - 1), 1.0), 3))
            _t2, _b2h, _b2 = r_stack(wr)
            _it = _t2 + ([("mbrbuf", _b2h)] if mbrbuf else []) + _b2
            seq_r = spread(_it, Hb - need(_it))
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
        if need(ro_stack(w4)) > Hb:                      # the narrowest width whose stack fits the block height
            lo, hi = w4, 60.0
            for _ in range(50):
                m_ = (lo + hi) / 2
                lo, hi = (lo, m_) if need(ro_stack(m_)) <= Hb else (m_, hi)
            w4 = hi
        ro_rows = ro_stack(w4)
        if Hb - need(ro_rows) - t < 2.0:                                     # no useful space under them: the last row fills
            ro_rows = ro_rows[:-1] + [(ro_rows[-1][0], ro_rows[-1][1] + Hb - need(ro_rows))]
    # ---------------- MF scheme zone right of the biological tanks (WTT-0906 Tajpur Road MF scheme, user 2026-11-20)
    # top band, left to right: screw press area over the SRS | thickener | CRS row, MF feed tank (MF skid, degasser,
    # dosing tanks on its slab), MF / RO pump room with the MF backwash tank at its foot, RO permeate tank with the RO
    # reject tank in its top-right corner (RO skid on it); bottom band: the clarifier tank cell (round clarifier
    # inside), RO feed tank (MF / RO CIP skids on it) over the chemical bulk storage
    def mf_zone(Hb):
        Z = U.get
        C_ = U["clar"]["L"]
        hB = C_
        hT = Hb - hB - t
        row = [k for k in ("srs", "thick", "crs") if Z(k)]
        A_row = sum(U[k]["area"] for k in row)
        if row and Z("dew"):                            # row about as wide as the press area over it
            w_row = max(6.0, math.sqrt(2.0 * A_row)) - t * (len(row) - 1)
            hS = max(2.5, min(hT - 4.0 - t, A_row / w_row))
        else:
            hS = hT if row else 0.0
        ws = {k: max(1.5, U[k]["area"] / hS) for k in row}
        wL = max(6.0 if Z("dew") else 0.0, (sum(ws.values()) + t * (len(row) - 1)) if row else 0.0)
        wM = max(6.0, U["mff"]["area"] / hT) if Z("mff") else 0.0
        wP = max(pump_w(plan.get("Q")) if Z("pump") else 0.0, 2.5 if Z("mfbw") else 0.0)
        rp, rj = Z("roperm"), Z("rorej")
        rej_w = max(2.0, math.sqrt(rj["area"])) if rj else 0.0
        rej_h = rj["area"] / rej_w if rj else 0.0
        if rp:
            wR = max(4.5, (rej_w + t + 2.0) if rj else 0.0, (rp["area"] + ((rej_w + t) * (rej_h + t) if rj else 0.0)) / hT)
        else:
            wR = max(2.0, rej_w) if rj else 0.0
        rf, bk = Z("rofeed"), Z("bulk")
        bt_ = sorted((bk or {}).get("tgt") or [3.5, 6.0])

        def bottom(wRt):
            h_rf = min(hB, max(3.5, rf["area"] / wRt)) if rf else 0.0
            return h_rf, (hB - h_rf - t) if rf else hB

        def fits(wRt):
            h_rf, h_bk = bottom(wRt)
            if not bk:
                return True
            return (wRt >= bt_[1] - 1e-6 and h_bk >= bt_[0] - 1e-6) or (wRt >= bt_[0] - 1e-6 and h_bk >= bt_[1] - 1e-6)
        ws_top = [w for w in (wL, wM, wP, wR) if w > 0]
        Wtop = sum(ws_top) + t * (len(ws_top) - 1)
        wRt = Wtop - C_ - t
        need_ = max(6.0 if (rf or bk) else 0.0, wRt)
        while not fits(need_) and need_ < 60.0:
            need_ += 0.25
        if need_ > wRt + 1e-6:                          # the screw press area and the MF feed cell share the widening
            grow_ = [c for c, w in (("L", wL), ("M", wM)) if w > 0] or ["L"]
            d_ = (need_ - wRt) / len(grow_)
            wL += d_ if "L" in grow_ else 0.0
            wM += d_ if "M" in grow_ else 0.0
            Wtop += need_ - wRt
            wRt = need_
        h_rf, h_bk = bottom(wRt)

        def place(xz):
            yT = t + hB + t
            x_ = xz
            if wL:
                if row:
                    xr_ = x_
                    for k in row:
                        put(k, xr_, yT, ws[k], hS)
                        xr_ += ws[k] + t
                    rest_ = x_ + wL - xr_
                    if rest_ >= 1.0:                    # rest of the sludge row: pump platform (tanks keep their area)
                        plat3.append(dict(kind="slab", name="Sludge pump platform", x=round(xr_, 3), y=round(yT, 3),
                                          w=round(rest_, 3), h=round(hS, 3)))
                if Z("dew"):
                    put("dew", x_, yT + (hS + t if row else 0.0), wL, hT - (hS + t if row else 0.0))
                x_ += wL + t
            if wM:
                put("mff", x_, yT, wM, hT)
                if wM * hT > U["mff"]["area"] * 1.05:
                    annotate(U["mff"], f"cell {wM * hT:.1f} m2 for the MF skid, degasser and dosing tanks on its slab")
                x_ += wM + t
            if wP:
                hbw = 0.0
                if Z("mfbw"):
                    hbw = max(2.0, U["mfbw"]["area"] / wP)
                    put("mfbw", x_, yT, wP, hbw)
                if Z("pump"):
                    put("pump", x_, yT + (hbw + t if hbw else 0.0), wP, hT - (hbw + t if hbw else 0.0))
                x_ += wP + t
            if rp:
                put("roperm", x_, yT, wR, hT, **(dict(notches={"tr": [round(rej_w + t, 3), round(rej_h + t, 3)]}) if rj else {}))
                if rj:
                    put("rorej", x_ + wR - rej_w, yT + hT - rej_h, rej_w, rej_h)
                if wR * hT - ((rej_w + t) * (rej_h + t) if rj else 0.0) > rp["area"] * 1.05:
                    annotate(rp, "widened for the RO skid on its slab")
            elif rj:
                put("rorej", x_, yT, wR, hT)
            put("clar", xz, t, C_, hB)
            xb_ = xz + C_ + t
            if rf:
                put("rofeed", xb_, t + hB - h_rf, wRt, h_rf)
            if bk:
                put("bulk", xb_, t, wRt, h_bk)
            elif rf and h_bk >= 1.0:
                plan["units"].append(dict(key="open_mf", name="Open Area", kind="area", L=round(wRt, 2), W=round(h_bk, 2), H=0.0, qty=1,
                                          area=round(wRt * h_bk, 1), civil="open ground inside the block, PCC flooring",
                                          note="under the RO feed tank (no tank)", vol=None,
                                          rects=[dict(x=round(xb_, 3), y=round(t, 3), w=round(wRt, 3), h=round(h_bk, 3))]))
                U["open_mf"] = plan["units"][-1]
        return Wtop, place
    wz, mf_place = mf_zone(Hb) if mfz else (0.0, None)
    # ---------------- column 6: service / future expansion strip at the right end
    # no service / future expansion strip unless asked for (user 2026-11-18: removed from the civil layout)
    svc_w = max(0.0, _f(opts.get("service_w"), 0.0))
    # ---------------- printing / PVA stream column (user 2026-11-20), at the right end of the block: screener channel,
    # lifting sump, stripper platform, pH correction tank, PVA lamella settler top to bottom, each at its calculated
    # size; what is left of a row / of the column is platform slab
    pk = [k for k in PRN_KEYS if U.get(k) and str(opts.get("layout")) != "compact"] + (["dew"] if dew_p else [])
    wp, p_rows = 0.0, []

    def p_stack(w):
        rows = []
        for k in pk:
            u_ = U[k]
            if k == "dew":                               # press area across the column, at least 5 m deep: the press,
                rows.append((k, max(5.0, u_["area"] / w), w))   # poly unit and their pump sets stand in it
            elif u_["kind"] == "channel":
                rows.append((k, min(u_["L"], u_["W"]), min(w, max(u_["L"], u_["W"]))))
            elif u_["kind"] == "area":
                s_ = math.sqrt(u_["area"])
                rows.append((k, s_, min(w, s_)))
            else:
                h_ = max(1.5, min(u_["area"] / 2.0, u_["area"] / w))       # at its area, at least 2 m wide
                rows.append((k, h_, u_["area"] / h_))
        return rows
    if pk:
        wp = max(3.0, max((max(U[k]["L"], U[k]["W"]) for k in pk if U[k]["kind"] == "channel"), default=0.0),
                 max((math.sqrt(U[k]["area"]) for k in pk), default=0.0))
        while sum(h for _, h, _ in p_stack(wp)) + t * (len(pk) - 1) > Hb + 1e-6 and wp < 60.0:
            wp += 0.25
        p_rows = p_stack(wp)
        spare_p = Hb - (sum(h for _, h, _ in p_rows) + t * (len(pk) - 1))
        if dew_p and spare_p > 0.05:                     # the press area takes the rest of the column (areas take spare)
            p_rows = [(k, h + (spare_p if k == "dew" else 0.0), w) for k, h, w in p_rows]
    if _s193 and mbr_ro and rofeed and roperm and g("mbrbuf") and g("pump") and Hb > 0:
        # the sample form is a 2-ROW section, not two columns: make it as wide as it needs to be exactly the
        # block's height - row 1 RO feed + backwash + MBR buffer, row 2 permeate + reject + pump room + MBR tanks
        _A1 = U["rofeed"]["area"] + U["mbrbuf"]["area"] + ((g("bw")["area"] + 2.0) if g("bw") else 0.0)
        _A2 = (U["roperm"]["area"] + ((U["rorej"]["area"] + 2.0) if rorej else 0.0)
               + max(_f(U["pump"].get("area")), 7.6 * 5.5)          # room enough for the RO skid + CIP / dosing
               + mL_ * mstack)
        # the settler + SRS / CRS / thickener band over the two rows and the press column at their right
        _Ab = sum(_sl_u[k]["area"] + 1.5 for k in ("lam", "srs", "crs", "thick") if _sl_u.get(k)) if _s196 else 0.0
        _Ap = (_sl_u["dew"]["area"] if (_s196 and _sl_u.get("dew")) else 0.0)

        def _need_h(W_):
            # band on top, press column at the right, the MBR column (buffer over the tanks) at the right of the
            # two RO rows - what is left carries the RO feed row over the permeate + pump room row
            hb_ = (_Ab / max(W_ - t, 1.0) + t) if _Ab else 0.0
            Hs_ = max(Hb - hb_, 4.0)
            wp_ = (_Ap / max(Hs_, 1.0) + t) if _Ap else 0.0
            Ws_ = max(W_ - wp_, 8.0)
            wmb_ = min(max(mL_ + 1.5, (U["mbrbuf"]["area"] + (mL_ + t) * (mstack + t)) / max(Hs_, 1.0)), Ws_ - 8.0)
            Wro_ = max(Ws_ - wmb_ - t, 4.0)
            return hb_ + (U["rofeed"]["area"] + 6.0) / Wro_ + t + \
                (U["roperm"]["area"] + 6.0 + max(_f(U["pump"].get("area")), 4.5 * 4.5)) / Wro_
        _lo, _hi = 6.0, 80.0
        for _ in range(70):
            _m = (_lo + _hi) / 2
            _lo, _hi = (_m, _hi) if _need_h(_m) > Hb else (_lo, _m)
        wa = max(4.0, round(_hi - t - wbB, 3))
        # the plot's spare length goes to the screw press and the sludge thickener (user 2026-12-04, image 205:
        # "the free space should be added to the screw press and sludge thickener area") - the row then reaches
        # the client's length instead of leaving a strip beside it
        # OFF by default (user 2026-12-05, image 208): solving the row to the plot's length re-proportions every
        # cell of the fold and loses the fixed arrangement.  The press / thickener are grown instead by
        # _fill_right() below, which only stretches the cells at the right edge.  fill_plot = "solve" for this one.
        _Ls196 = _site_dims(plan)[0] if str(opts.get("fill_plot") or "no").lower() == "solve" else 0.0
        if _s196 and _Ls196 and _Ls196 < 1e5:
            _wrow = 2 * t + ((_bulk_wid() + t) if _bulk_col else 0.0) + wa + t + wbB
            if _Ls196 - _wrow > 0.5:
                _s196_extra = round(_Ls196 - _wrow, 3)
                wa = round(wa + _s196_extra, 3)
    if _bulk_col and Hb > 0:            # chemical store: its own column at the LEFT end of the row (cz)
        wz = _bulk_wid()
    if _dew_col and Hb > 0:             # screw press: its own column at the RIGHT end of the row (c5)
        w4 = max(3.0, round(U["dew"]["area"] / max(Hb, 1.0), 3))
    wc = float(clar_c["L"]) if clar_c else 0.0
    cols = dict(c1=w1, cd=wd, c2=w2, c3=w3 if stack3 else 0.0, ca=wa, cb=wbB + a_ext, c4=wr, c5=w4, cz=wz, cp=wp, cc=wc, c6=svc_w)
    order_ = [k for k in (opts.get("_col_order") or []) if k in cols]
    if order_:                                       # a row of the two-row layout: its own column order
        cols = {k: cols[k] for k in order_ + [k for k in cols if k not in order_]}
    xs, x = {}, t
    for k, w in cols.items():
        xs[k] = x
        if w > 0:
            x += w + t
    Wb = x
    if clar_c:                                       # the clarifier cell at the top of its column, slab under it
        put("clar", xs["cc"], t + Hb - wc, wc, wc)
        if Hb - wc - t >= 0.3:
            plat3.append(dict(kind="slab", name="Platform slab", x=round(xs["cc"], 3), y=round(t, 3), w=round(wc, 3),
                              h=round(Hb - wc - t, 3)))
    x1, x2, x3, xa, xb, x4, x5, x6 = (xs[k] for k in ("c1", "c2", "c3", "ca", "cb", "c4", "c5", "c6"))
    if p_rows:
        xp_, yp_ = xs["cp"], t + Hb
        for k, h_, w_ in p_rows:
            rp_ = put(k, xp_, yp_ - h_, w_, h_)
            if wp - w_ - t >= 0.3:
                plat3.append(dict(kind="slab", name="Platform slab", x=round(xp_ + w_ + t, 3), y=round(yp_ - h_, 3),
                                  w=round(wp - w_ - t, 3), h=round(h_, 3)))
                if k == "pstrip" and wp - w_ - t >= 1.5:    # the tower fills its platform: name on the slab beside it
                    rp_["lab"] = [round(xp_ + w_ + t, 3), round(yp_ - h_, 3), round(wp - w_ - t, 3), round(h_, 3)]
            yp_ -= h_ + t
        if yp_ - t >= 0.3:
            plat3.append(dict(kind="slab", name="Platform slab", x=round(xp_, 3), y=round(t, 3), w=round(wp, 3), h=round(yp_ - t, 3)))
    if mf_place:
        mf_place(xs["cz"])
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
    _p3_0 = len(plat3)                                   # column-1 slabs start here (used by the inlet flip below)
    _daf_bay = None                                      # bay beside the sump that carries the DAF (2026-12-05)
    y = top
    if scr and not scr_in:
        put("screener", x1, y - scr_h, scr["L"], scr_h)
        y -= scr_h + t
    ws = wl(w1) if eqt else w1                           # sump width (the EQT wraps round a narrower sump)
    if wrap2:                                            # sump at its volume top-left, EQ wrapped round it (sample 04)
        ws = wrap2[0]
        lift_h = min(y - t, wrap2[1])
    elif side1:                                          # sump | equalization tank side by side (WTT arrangement 06)
        ws = side1[0]
        # the sump stops at its calculated volume + cushion (user 2026-11-27, 16 m drawing "check the lifting sump
        # volume & area": full height drew 91 m2 for 37.5 m2 calc); the strip below it is the lifting pump platform
        lift_h = min(y - t, col1(ws)[0]) if site_on_ else y - t
        if y - t - lift_h >= 1.0:
            plat3.append(dict(kind="slab", name="Lifting pump platform", x=round(x1, 3), y=round(t, 3),
                              w=round(ws, 3), h=round(y - t - lift_h - t, 3)))
        else:
            lift_h = y - t
    elif site_on_ and bool(opts.get("_col_order")) and lift and eqt and lift_h > 0:
        # both inlet tanks exactly on their calculated areas (user 2026-12-04: "the lifting sump is too large
        # compared to the calculated area").  The equalization tank under the sump fixes the column's width, so
        # the sump is only as wide as its own volume needs; the bay beside it carries the DAF in a cell of its
        # own (user 2026-12-05) or, where that will not fit, the lifting pump platform slab.
        _scut = (scr["L"] + t) * (scr_h + t) if scr_in else 0.0
        _cut0 = _scut + (0.0 if _daf_side else (DAF_MODES[daf_mode(ws)]["cut"] if daf else 0.0))
        _wsn = max(3.0 if _daf_side else (daf_w_min if daf else 3.0), (la_lift + _cut0) / max(lift_h, 1.0))
        _bay = ws - _wsn - t
        if _daf_side and _bay >= daf_blk + DAF_ACCESS - 0.3 and lift_h >= daf_oL + 0.3:
            _daf_bay = [round(x1 + _wsn + t, 3), round(_bay, 3)]      # x, width of the DAF's own bay
            ws = round(_wsn, 3)
        elif _bay >= 0.8:
            _daf_side = False
            plat3.append(dict(kind="slab", name="Lifting pump platform", x=round(x1 + _wsn + t, 3),
                              y=round(y - lift_h, 3), w=round(_bay, 3), h=round(lift_h, 3)))
            ws = round(_wsn, 3)
        else:
            _daf_side = False
    if lift:
        if not (nt or eqt):
            # last unit of the column: it keeps its own height (user 2026-11-20: tanks at their calculated size), the
            # rest of the column under it is a platform slab
            if y - t - lift_h - t >= 0.3:
                plat3.append(dict(kind="slab", name="Platform slab", x=round(x1, 3), y=round(t, 3), w=round(w1, 3),
                                  h=round(y - t - lift_h - t, 3)))
            else:
                lift_h = y - t
        scr_L = scr["L"] if scr else 0.0
        if scr_in and ws - (scr_L + t) < SCR_MIN_GAP:     # no sliver of slab beside the channel (user 2026-11-11):
            scr_L = ws                                    # under 1 m left -> the channel runs to the sump wall
        if scr_in and scr_L >= ws - 1e-6:                 # full width: its partition wall is a cross wall of the sump
            put("lift", x1, y - lift_h, ws, lift_h - scr_h - t)
            put("screener", x1, y - scr_h, ws, scr_h)
        else:
            put("lift", x1, y - lift_h, ws, lift_h, **(dict(notches={"tl": [round(scr_L + t, 3), round(scr_h + t, 3)]}) if scr_in else {}))
            if scr_in:                                   # channel in the sump's top-left (inlet) corner, RCC partition wall t
                put("screener", x1, y - scr_h, scr_L, scr_h)
        if scr_in and scr_L != scr["L"]:
            U["screener"]["note"] = "trench %s x %.1f m (to the sump wall)" % (scr["W"], scr_L)
        daf_top = y - lift_h
        if daf and _daf_side and _daf_bay:
            # the DAF stands in its own cell beside the sump, its 1.5 m access strip in front of it (user
            # 2026-12-05); the sump keeps its own calculated volume and no platform slab is left in the bay
            _bx, _bw = _daf_bay
            _dw = min(daf_blk, _bw)
            _dy = y - lift_h + max(0.0, (lift_h - daf_oL) / 2.0)
            for _i in range(daf_n):                       # standing, the row filled from the bay's far side
                put("daf", _bx + _bw - (_i + 1) * daf_oW - _i * DAF_SEP, _dy, daf_oW, daf_oL)
            daf.pop("lying", None)
            daf["note"] = (daf.get("note0") or daf.get("note") or "").split("; lying")[0] + "; in its own cell beside the lifting sump"
            if _bw - _dw - 0.2 >= 0.6:                    # access strip in front of the DAF row
                plat3.append(dict(kind="slab", name="DAF access slab (1.5 m)", x=round(_bx, 3), y=round(_dy, 3),
                                  w=round(_bw - _dw, 3), h=round(daf_oL, 3)))
            daf_top = _dy + daf_oL
        elif daf and _daf_cell:
            # the DAF in a cell of its own under the sump (user 2026-12-04): lying, its 1.5 m access strip in
            # front of it, so the sump above keeps the column's full width at its own calculated volume
            _dl = min(ws, daf_oL)
            _dy = y - lift_h - t - _daf_ch + DAF_ACCESS
            for _i in range(daf_n):
                put("daf", x1, _dy + _i * (daf_oW + DAF_SEP), _dl, daf_oW)
            daf["lying"] = True
            daf["note"] = (daf.get("note0") or daf.get("note") or "").split("; lying")[0] + "; lying in its own cell under the lifting sump"
            plat3.append(dict(kind="slab", name="DAF access slab (1.5 m)", x=round(x1, 3),
                              y=round(y - lift_h - t - _daf_ch, 3), w=round(w1, 3), h=round(DAF_ACCESS, 3)))
            if w1 - _dl - t >= 0.3:
                plat3.append(dict(kind="slab", name="DAF pump platform", x=round(x1 + _dl + t, 3), y=round(_dy, 3),
                                  w=round(w1 - _dl - t, 3), h=round(daf_blk_y, 3)))
            daf_top = y - lift_h
        elif daf:                                        # full-size DAF tank(s) in the sump's bottom-right corner:
            daf_L, daf_W = daf_oL, daf_oW                # outside size
            ybot = y - lift_h
            md_ = daf_mode(ws)
            if md_ == "across":                          # lying across the sump, stacked up the right wall (rotated:
                for i in range(daf_n):                   # user 2026-11-21); inlet at the left, outlet at the right wall
                    put("daf", x1 + ws - DAF_GAP - daf_L, ybot + i * (daf_W + DAF_SEP), daf_L, daf_W)
                ax0 = x1 + ws - daf_L - DAF_ACCESS
                daf_top = ybot + daf_blk_y
                daf["note"] = (daf.get("note0") or daf.get("note") or "").split("; lying")[0] + "; lying across the lifting sump (rotated to suit the sump's area)"
                daf["lying"] = True
            else:                                        # standing lengthwise: inlet at the top, outlet end on the
                daf.pop("lying", None)
                for i in range(daf_n):                   # bottom (EQT) wall
                    put("daf", x1 + ws - DAF_GAP - (i + 1) * daf_W - i * DAF_SEP, ybot, daf_W, daf_L)
                ax0 = x1 + ws - daf_blk - DAF_ACCESS       # slab strip: DAF row + 1.2 m walk in front, bottom wall to
                daf_top = ybot + daf_L
            daf["nested"] = "lift"
            ay1 = y + t                                   # the outer face of the top wall,
            if scr_in and x1 + scr_L > ax0:               # or to the screener partition when the channel runs over it
                ay1 = y - scr_h - t / 2
            ay1 = min(ay1, daf_top + DAF_ACCESS)          # 1.5 m beyond the DAF's inlet end, not up the whole sump
            daf["access"] = [round(ax0, 3), round(ybot, 3), round(x1 + ws, 3), round(ay1, 3)]   # stops at the sump face:
            # it is lower than the biological walkway, which takes the whole common wall (user 2026-11-12); the EQT walkway
                                                                                    # takes the whole common wall below it
        # labels: the screener's in the strip of sump under its partition, the sump's in the open strip left of the slab
        lab_top = y - (scr_h + t if scr_in else 0.0)
        if scr_in and lab_top - 1.4 - daf_top >= 2.0 and not (daf and daf.get("lying")):
            U["screener"]["rects"][0]["lab"] = [round(x1, 3), round(lab_top - 1.4, 3), round(ws, 3), 1.4]
            lab_top -= 1.4
        if daf and daf.get("lying") and lab_top - ay1 >= 1.0:
            # lying DAF: the sump's name in the open strip above the access slab, right of the lifting pumps
            U["lift"]["rects"][0]["lab"] = [round(x1 + 4.6, 3), round(ay1, 3), round(ws - 4.6, 3), round(lab_top - ay1, 3)]
        elif daf:
            U["lift"]["rects"][0]["lab"] = [round(x1, 3), round(y - lift_h, 3), round(max(1.0, ax0 - x1), 3),
                                            round(lab_top - (y - lift_h), 3)]
        y -= lift_h + t
        if _daf_cell and daf:
            y -= _daf_ch + t                             # the DAF's own cell under the sump
    if nt:
        if not eqt:
            nt_h = y - t
        put("nt", x1, y - nt_h, w1, nt_h)
        y -= nt_h + t
    if eqt and wrap2:
        # the equalization tank takes the whole column at its calculated area, wrapped round the sump's corner
        # (user 2026-11-27 sample 04: the lifting sump nests in the EQ's corner, no leftover area)
        put("eqt", x1, t, w1, top - t, notches={"tl": [round(ws + t, 3), round(lift_h + t, 3)]})
        annotate(eqt, "wrapped round the lifting sump at its calculated area (WTT sample 04)")
    elif eqt and side1:
        put("eqt", x1 + ws + t, t, side1[1], top - t)
        annotate(eqt, "beside the lifting sump, the full block height (WTT arrangement 06)")
    elif eqt and lift and ws < w1 - 1e-6:
        # the equalization tank a plain rectangle under the sump (user 2026-11-21: no L-shape round it); the column
        # width right of the narrower sump is a platform slab beside the DAF access
        put("eqt", x1, t, w1, y - t)
        ly0_ = y + t                                      # the sump's bottom wall face is at y + t (y = under it)
        plat3.append(dict(kind="slab", name="Platform slab (beside the lifting sump)", x=round(x1 + ws + t, 3),
                          y=round(ly0_, 3), w=round(w1 - ws - t, 3), h=round(lift_h, 3)))
    elif eqt:
        put("eqt", x1, t, w1, y - t)
    if eqt and lift and site_on_:
        # never cut back to a slab beside / under it in a client's area (user 2026-11-26 marked those slabs as
        # unwanted open area): its excess counts in the candidate score instead, and column 1 is laid out the other
        # way (side1) when that is smaller
        eqt["no_trim"] = True
    # the lifting sump and the equalization tank change places (user 2026-12-04, image 186: "interchange the
    # position of both tanks"): the whole inlet column is mirrored about its centre line, so the sump - with the
    # screener channel and the DAF that go with it - sits at the FOOT and the equalization tank at the top, each
    # keeping its own size and shape.  inlet_order = "eqt_top" / "sump_top" forces it; auto does it wherever the
    # biological group is turned (bio_orient="up"), which puts the distribution tank the EQ feeds at the top too.
    _io_ = str(opts.get("inlet_order") or "auto").lower()
    if eqt and lift and (_io_ in ("eqt_top", "eq_top", "flip") or (_io_ in ("", "auto") and bio_up)):
        _ylo, _yhi = t, top

        def _fy(y_, h_):
            return round(_ylo + _yhi - y_ - h_, 3)
        for _k in ("screener", "lift", "daf", "eqt", "nt"):
            _u = U.get(_k)
            if not _u:
                continue
            for _r in _u.get("rects") or []:
                _r["y"] = _fy(float(_r["y"]), float(_r["h"]))
                if _r.get("notches"):                    # a corner mirrors to the one above / below it
                    _r["notches"] = {("b" if c_[0] == "t" else "t") + c_[1]: v_ for c_, v_ in _r["notches"].items()}
                for _b in ("lab", "zone"):
                    if _r.get(_b):
                        _v = _r[_b]
                        _r[_b] = [_v[0], _fy(float(_v[1]), float(_v[3])), _v[2], _v[3]]
            if _u.get("access"):
                _a = _u["access"]                        # [x0, y0, x1, y1]
                _u["access"] = [_a[0], _fy(float(_a[3]), 0.0), _a[2], _fy(float(_a[1]), 0.0)]
        for _s in plat3[_p3_0:]:                         # the column's own platform slabs go with it
            _s["y"] = _fy(float(_s["y"]), float(_s["h"]))
        _re = (eqt.get("rects") or [None])[0]            # the EQ's name in its clear band over the sump, not on
        if _re and (_re.get("notches") or {}).get("bl"):  # the DAF that now stands in the middle of the column
            _nh = float(_re["notches"]["bl"][1])
            if float(_re["h"]) - _nh >= 1.5:
                _re["lab"] = [_re["x"], round(float(_re["y"]) + _nh, 3), _re["w"], round(float(_re["h"]) - _nh, 3)]
        annotate(eqt, "at the head of the inlet column, the lifting sump at its foot (user's arrangement)")
    # column 2
    if bio and bio_up:
        # the group a quarter turn clockwise (user 2026-12-03, image 185): tanks side by side over the whole
        # height, the distribution tank band across their common wall at the top, the lamella feed at the foot
        bio_top = top
        mid_x = x2 + (n_bio - 1 - k0) * (wbio + t) - t / 2
        for i in range(n_bio):
            nch = {}
            if i == k0:                                                      # right of the common wall
                if A_s:
                    nch["tl"] = [round(notch_h(dt_h), 3), round(slen(), 3)]
                if lft_w:
                    nch["bl"] = [round(notch_h(lft_h), 3), round(lft_w + t, 3)]
            elif i == k0 + 1:                                                # left of it
                if A_s:
                    nch["tr"] = [round(notch_h(dt_h), 3), round(slen(), 3)]
                if lft_w:
                    nch["br"] = [round(notch_h(lft_h), 3), round(lft_w + t, 3)]
            r = put("bio", x2 + (n_bio - 1 - i) * (wbio + t), t, wbio, Hb,
                    **(dict(notches=nch) if nch else {}))
            if n_bio > 1:
                r["nm"] = f"{bio['name']} - {_roman(n_bio - i)}"
        xd_b = mid_x - dt_h / 2                   # the band straddles the wall, hung from the top edge
        if anox:
            put("anox", xd_b, top - dt_w - t - dn_w, dt_h, dn_w)
        if dt:
            r = put("dt", xd_b, top - dt_w, dt_h, dt_w)
            if dt_w / 2 - DT_OPENING / 2 - 0.1 >= 1.5:          # name under the 1.84 m cover opening
                r["lab"] = [r["x"], r["y"], r["w"], round(dt_w / 2 - DT_OPENING / 2 - 0.1, 3)]
        if lft_w:
            put("lft", mid_x - lft_h / 2, t, lft_h, lft_w)
    elif bio:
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
    # Layout-7s (user 2026-11-30, image 155): the right section as an RO column | MBR column under a split pump band
    # (RO pump room | MBR pump room), the lamella settler a full-width band under the tank columns, the sludge band
    # (SRS / CRS / thickener column, press area, chemical store) at the foot
    _lam_h_b = 0.0
    _split7_geo = None
    if (_split7 or _s160) and stack3 and mbr_ro and band and g("lam") and roperm:
        _rw = w3 + t + wa + t + wbB
        _lam_h7 = U["lam"]["area"] / _rw
        _pump_h7 = wbB
        _c3 = [k for k, _ in stack3 if k != "lam"]
        _rjL, _rjW = (max(1.5, rorej["L"]), max(1.5, rorej["W"])) if rorej else (0.0, 0.0)   # reject: top-left corner of the feed
        _A_ro = rofeed["area"] + pa + ((_rjL + t) * (_rjW + t) if rorej else 0.0)
        _nq = M_["qty"]
        _row_h = mL_                                           # MBR tanks upright in a row, the backwash beside them
        _bw_w = (bwU["area"] / _row_h + t) if bwU else 0.0
        _row_w = _bw_w + _nq * mW_ + (_nq - 1) * t
        _notch_a = (_row_w + t) * (_row_h + t)
        _c3_max = max(U[k]["area"] for k in _c3) if _c3 else 0.0
        n_sl = max(1, len(sludge_keys))
        _sl_tks = [k for k in sludge_keys if U[k]["kind"] in ("tank", "hopper")]
        _sl_rest = [k for k in sludge_keys if k not in _sl_tks]

        def _w3s(hB_):                                         # SRS column width: the biggest tank at equal heights
            return max(w3, len(_c3) * _c3_max / max(hB_ - (len(_c3) - 1) * t, 0.5)) if _c3 else 0.0

        def _need7(k):                                         # press / store size wanted (the store's given W x L)
            tg_ = U[k].get("tgt")
            return float(tg_[0]) * float(tg_[1]) if (k == "bulk" and tg_) else A_(k)

        def _band7(hB_):
            """the sludge band at depth hB_: (fits, SRS column width, widths, m2 of press / store over 1.3 x)"""
            w3s_ = _w3s(hB_)
            span_ = _rw - (w3s_ + t if _c3 else 0.0) - t * (n_sl - 1)
            wd_ = {k: max(1.5, U[k]["area"] / hB_) for k in _sl_tks}
            for fb_ in (1.0, 0.75):                            # press at least 4 m on a side, the store its given size
                for k in _sl_rest:                             # (down to 0.75 x it when the band cannot hold it)
                    wd_[k] = max(4.0 if k == "dew" else 1.5, (fb_ if k == "bulk" else 1.0) * _need7(k) / hB_)
                rem_ = span_ - sum(wd_.values())
                if rem_ >= -1e-6:
                    break
            if rem_ < -1e-6:
                return False, w3s_, wd_, 0.0
            tot_ = sum(_need7(k) for k in _sl_rest) or 1.0
            for k in _sl_rest:                                 # the rest of the band to the press / store
                wd_[k] += rem_ * _need7(k) / tot_
            if not _sl_rest and _sl_tks:
                wd_[_sl_tks[-1]] += rem_
            over_ = sum(max(0.0, wd_[k] * hB_ - 1.3 * _need7(k)) for k in _sl_rest)
            return True, w3s_, wd_, over_

        _bwL, _bwW = (bwU["L"], bwU["W"]) if bwU else (0.0, 0.0)
        _row_w = _nq * mW_ + (_nq - 1) * t
        _feed_cell = rofeed["area"] + ((_bwL + t) * (_bwW + t) if bwU else 0.0)
        _perm_cell = pa + ((_rjL + t) * (_rjW + t) if rorej else 0.0)
        _A_ro = _feed_cell + _perm_cell
        _tg_b = U["bulk"].get("tgt") if g("bulk") else None
        _need_b = float(_tg_b[0]) * float(_tg_b[1]) if _tg_b else (A_("bulk") if g("bulk") else 0.0)
        _ok8 = bool(g("dew") and g("bulk") and g("thick") and g("srs") and g("crs") and set(_c3) <= {"srs", "crs", "thick"})

        def _try8(Ht_):
            """user 2026-12-01 (image 157): top zone = RO tanks | RO pump room over MBR pump room; below it the lamella
            settler over the thickener in a left column, the MBR buffer over SRS | CRS over the press, the MBR tanks
            over the chemical store. The section width follows from the areas."""
            Hl_ = Hb - Ht_ - t
            if Hl_ < 9.0 or Ht_ - t < 4.0:
                return None
            wL_ = max(2.5, (U["lam"]["area"] + U["thick"]["area"]) / (Hl_ - t))
            sd_ = U["srs"]["area"] + U["crs"]["area"]
            nt_ = (_row_w + t) * (mL_ + t)                      # MBR tanks in the buffer block's top-right corner
            wA_ = 4.5                                           # SRS cell >= 2.7 m (pumps + name), CRS >= 1.5 m
            while wA_ < 12.0:
                hs_, hp_ = sd_ / (wA_ - t), 1.25 * U["dew"]["area"] / wA_
                Hm_ = Hl_ - hs_ - hp_ - 2 * t                   # the MBR block takes the rest of column A's height
                hc_ = Hl_ - Hm_ - t                             # chemical store under it
                wB_ = max(_row_w + 0.4, 0.6 * _need_b / hc_)
                if hs_ >= 1.5 and hp_ >= 4.0 and Hm_ >= mL_ + t + 1.5 and Hm_ * (wA_ + t + wB_) >= B_["area"] + nt_:
                    break
                wA_ += 0.02
            else:
                return None
            rw_mid = wL_ + t + wA_ + t + wB_
            wR_ = _A_ro / (Ht_ - t)
            hpm_ = (Ht_ - t) * _perm_cell / _A_ro
            if hpm_ < max(3.2, (_rjW + t + 0.4 if rorej else 1.0)) or (Ht_ - t - hpm_) < (_bwW + t + 0.4 if bwU else 1.0):
                return None                                     # (permeate deep enough for the CIP skids + its name)
            rw_ = max(rw_mid, wR_ + t + max(4.5, 12.0 / ((Ht_ - t) / 2)))
            return dict(Ht=Ht_, Hl=Hl_, wL=wL_, wA=wA_, wB=wB_ + (rw_ - rw_mid), rw=rw_, wR=wR_, Hm=Hm_, hs=hs_, hp=hp_, hc=hc_)

        _g8 = None
        if _ok8 and not _s160:
            h_ = 6.0
            while h_ <= Hb - 9.0:
                r_ = _try8(h_)
                if r_ and (_g8 is None or r_["rw"] < _g8["rw"] - 1e-9):
                    _g8 = r_
                h_ += 0.05
        if _g8:
            Ht, Hl, wL, wA_, wB_, rw8, wR = (_g8[k] for k in ("Ht", "Hl", "wL", "wA", "wB", "rw", "wR"))
            Hm, hs, hp, hc = _g8["Hm"], _g8["hs"], _g8["hp"], _g8["hc"]
            y_lz = t + Hl                                       # top of the lower zone
            y_tz = top - Ht                                     # foot of the top zone
            # left column: lamella settler over the thickener
            hT = U["thick"]["area"] / wL
            put("thick", x3, t, wL, hT)
            put("lam", x3, t + hT + t, wL, Hl - hT - t)
            for k_ in ("thick", "lam"):
                U[k_]["no_trim"] = True
            # middle column A: press, SRS | CRS, MBR buffer
            xA = x3 + wL + t
            put("dew", xA, t, wA_, hp)
            wS = max(2.7, (wA_ - t) * U["srs"]["area"] / (U["srs"]["area"] + U["crs"]["area"]))
            plan["layout7"] = True
            put("srs", xA, t + hp + t, wS, hs)
            put("crs", xA + wS + t, t + hp + t, wA_ - t - wS, hs)
            # MBR block across columns A + B: the buffer wraps the MBR tanks in its top-right corner (user 2026-12-01, image 158)
            xB = xA + wA_ + t
            wM = wA_ + t + wB_
            rb = put("mbrbuf", xA, y_lz - Hm, wM, Hm, notches={"tr": [round(_row_w + t, 3), round(mL_ + t, 3)]})
            rb["lab"] = [round(xA, 3), round(y_lz - Hm, 3), round(wM - _row_w - t, 3), round(Hm, 3)]
            for k_ in ("srs", "crs", "dew", "mbrbuf"):
                U[k_]["no_trim"] = True
            if wM * Hm - (_row_w + t) * (mL_ + t) > B_["area"] * 1.05:
                annotate(B_, f"enlarged to {round(wM * Hm - (_row_w + t) * (mL_ + t), 1)} m2 (fills the MBR block)")
            many = _nq > 1
            xx = xB + wB_ - _row_w
            for i in range(_nq):
                put("mbr", xx, y_lz - mL_, mW_, mL_, **(dict(nm=f"{M_['name']} - {_roman(i + 1)}", short=f"MBR-{_roman(i + 1)}") if many else {}))
                xx += mW_ + t
            put("bulk", xB, t, wB_, hc)
            U["bulk"]["no_trim"] = True
            # top zone: RO feed (backwash bottom-right) under RO permeate (reject top-right) | RO / MBR pump rooms
            h_perm = (Ht - t) * _perm_cell / _A_ro
            h_feed = Ht - t - h_perm
            U["rofeed"]["no_trim"] = U["roperm"]["no_trim"] = True
            put("rofeed", x3, y_tz, wR, h_feed, **(dict(notches={"br": [round(_bwL + t, 3), round(_bwW + t, 3)]}) if bwU else {}))
            if bwU:
                put("bw", x3 + wR - _bwL, y_tz, _bwL, _bwW)
            put("roperm", x3, y_tz + h_feed + t, wR, h_perm, **(dict(notches={"tr": [round(_rjL + t, 3), round(_rjW + t, 3)]}) if rorej else {}))
            if rorej:
                put("rorej", x3 + wR - _rjL, top - _rjW, _rjL, _rjW)
            xm = x3 + wR + t
            w_p = rw8 - wR - t
            h1 = (Ht - t) / 2
            put("pump", xm, y_tz + h1 + t, w_p, h1, nm="RO Pump Room")
            rm_ = put("pump", xm, y_tz, w_p, h1, nm="MBR Pump Room")
            rm_["lab"] = [round(xm, 3), round(y_tz + h1 - 1.3, 3), round(w_p, 3), 1.3]   # title above the MBR pumps
            Wb = x3 + rw8 + t                                   # the section sets the block length
            cols["c3"], cols["ca"], cols["cb"] = wL, rw8 - wL - t, 0.0
            _split7_geo = dict(x0=x3, y0=y_tz, w_ro=rw8, xm=xm, w_mbr=w_p, mbr_y=y_tz, mbr_h=h1, Ht=Ht)
        def _try9(R_, H1_, H3_):
            """user 2026-12-03 (sample 9a): a right-hand column the full height of rows 1 + 2 carrying the RO Reject
            tank over the RO Permeate tank; left of it Row1 [ MBR Tanks I..n STACKED over the MBR Buffer |
            MBR & RO Pump Room (full Row 1 height) ] and Row2 [ RO Feed | MBR Backwash strip ];
            Row3 [Screw Press | Chemical Bulk] across the whole width.  Returns (score, dims) or None."""
            H2_ = Hb - 2 * t - H1_ - H3_
            if H2_ < 3.6 or H3_ < 4.0:
                return None
            # Row 1: the MBR buffer is L-SHAPED (user 2026-12-03 mark-up) - the MBR tanks stand stacked in the
            # notch cut out of its top-right corner, so no space is left free beside or under them
            hSt_ = _nq * mW_ + (_nq - 1) * t                      # MBR tanks stacked, long side across
            nW_, nH_ = mL_ + t, hSt_ + t                          # the notch they take out of the buffer
            if nH_ + 1.5 > H1_:
                return None
            wBL_ = max(nW_ + 1.5, (B_["area"] + nW_ * nH_) / H1_)  # L-shape: net water area = the calculated one
            # right column (rows 1 + 2): RO Reject on top, RO Permeate under it, both at their calculated areas
            Hc_ = H1_ + t + H2_
            wj_ = max(1.5, (_rjL * _rjW + pa) / (Hc_ - t))
            hRej_ = max(1.2, _rjL * _rjW / wj_)
            hPerm_ = Hc_ - t - hRej_
            if hPerm_ < 1.5:
                return None
            wbw_ = max(1.2, _bwL * _bwW / H2_) if bwU else 0.0        # MBR backwash strip, Row 2
            # Row 1: L buffer (tanks in its notch) | t | pump room | t | right column
            wp_ = R_ - wBL_ - wj_ - 2 * t
            if wp_ < 5.0:
                return None
            # Row 2: wF | t | wbw | t | wj - row 1 (buffer + pump room) is inherently wider than row 2, and the
            # spare width has to land somewhere: the user's 2026-12-03 red mark says not as a free strip beside
            # the feed tank, so the feed tank fills the bay and carries it (its excess is scored)
            wF_ = R_ - wj_ - t - ((wbw_ + t) if bwU else 0.0)
            if wF_ < max(4.0, rofeed["area"] / H2_):
                return None
            # Row 3: the chemical store at ITS own size (user 2026-12-03 "reduce its length"), the press area
            # taking what is left of the row instead of the store being stretched across it
            wC_ = max(4.0, _need_b / H3_)
            if _tg_b:                             # never longer than the store's own long side (6 x 10 m here)
                wC_ = min(wC_, max(float(_tg_b[0]), float(_tg_b[1])))
            wD_ = R_ - t - wC_
            if wD_ < max(3.0, U["dew"]["area"] / H3_):
                return None
            # score: total excess area (the row 2 slab counts, so the block stays as short as it can)
            eBuf_ = wBL_ * H1_ - nW_ * nH_ - B_["area"]
            eRej_ = wj_ * hRej_ - _rjL * _rjW
            ePerm_ = wj_ * hPerm_ - pa
            eBW_ = (wbw_ * H2_ - _bwL * _bwW) if bwU else 0.0
            ePump_ = wp_ * H1_ - U["pump"]["area"]
            eFeed_ = wF_ * H2_ - rofeed["area"]
            eDew_ = wD_ * H3_ - U["dew"]["area"]
            eBulk_ = abs(wC_ * H3_ - _need_b)     # both ways: a deeper row 3 gets it to its 6 x 10 m at 10 m long
            sc_ = (eBuf_ + eRej_ + ePerm_ + eBW_ + ePump_ + eFeed_ + eDew_ + eBulk_ + 0.01 * R_)
            return sc_, dict(R=R_, H1=H1_, H2=H2_, H3=H3_, wBL=wBL_, nW=nW_, nH=nH_, wj=wj_, wbw=wbw_,
                             wp=wp_, wF=wF_, hSt=hSt_, hRej=hRej_, hPerm=hPerm_, wD=wD_, wC=wC_)

        _g9 = None
        if _ok8 and rorej and bwU and _s160:
            best_ = None
            for pas_, span_ in ((0.2, None), (0.05, 0.3)):
                if span_ is None:
                    # H1 from 4.5 m: with the L-shaped buffer the shortest block wants a low row 1 and a deep
                    # row 3 (the chemical store at its 6 x 10 m shape) - a 6.5 m floor hid that optimum
                    rng_ = [(R_, h1_, h3_) for R_ in [9.0 + 0.2 * i for i in range(55)] for h1_ in [4.5 + 0.2 * j for j in range(50)]
                            for h3_ in [4.0 + 0.2 * k for k in range(45)]]
                else:
                    b0_ = best_[1]
                    n_ = int(span_ / pas_)
                    rng_ = [(b0_["R"] + a * pas_, b0_["H1"] + b * pas_, b0_["H3"] + c * pas_)
                            for a in range(-n_, n_ + 1) for b in range(-n_, n_ + 1) for c in range(-n_, n_ + 1)]
                for R_, h1_, h3_ in rng_:
                    r_ = _try9(R_, h1_, h3_)
                    if r_ and (best_ is None or r_[0] < best_[0] - 1e-9):
                        best_ = r_
                if best_ is None:
                    break
            if best_:
                _g9 = best_[1]
        if _g9:
            R9, H1, H2, H3 = _g9["R"], _g9["H1"], _g9["H2"], _g9["H3"]
            wBL, nW9, nH9, wj, wbw, wp9 = (_g9[k] for k in ("wBL", "nW", "nH", "wj", "wbw", "wp"))
            wF, wD, wC = (_g9[k] for k in ("wF", "wD", "wC"))
            hSt, hRej, hPerm = (_g9[k] for k in ("hSt", "hRej", "hPerm"))
            wL = max(2.8, (U["lam"]["area"] + U["thick"]["area"]) / max(3.0, Hb - 3 * t - 3.4))
            plan["layout9"] = True
            xs = x3 + wL + t
            y3, y2 = t, t + H3 + t
            y1 = y2 + H2 + t
            # left column, top down: thickener → CRS → SRS → lamella
            hT = U["thick"]["area"] / wL
            hS = max(1.9, U["srs"]["area"] / wL)
            hC = max(1.5, U["crs"]["area"] / wL)
            put("thick", x3, t, wL, hT)
            put("crs", x3, t + hT + t, wL, hC)
            put("srs", x3, t + hT + t + hC + t, wL, hS)
            yl0 = t + hT + t + hC + t + hS + t
            put("lam", x3, yl0, wL, top - yl0)
            for k_ in ("thick", "crs", "srs", "lam", "dew", "bulk", "mbrbuf", "rofeed", "roperm", "rorej", "pump", "bw"):
                U[k_]["no_trim"] = True
            xj = xs + R9 - wj          # right column, rows 1 + 2: RO Permeate at the foot, RO Reject over it
            put("roperm", xj, y2, wj, hPerm)
            put("rorej", xj, y2 + hPerm + t, wj, hRej)
            # Row 1 (top): L-shaped MBR Buffer, the MBR tanks I..n STACKED in its top-right notch | Pump Room
            put("mbrbuf", xs, y1, wBL, H1, notches={"tr": [round(nW9, 3), round(nH9, 3)]})
            many = _nq > 1
            xM = xs + wBL - mL_        # inside the notch, against the pump room wall
            yy = y1 + H1 - hSt         # top-aligned in the row
            for i in range(_nq):
                put("mbr", xM, yy, mL_, mW_,
                    **(dict(nm=f"{M_['name']} - {_roman(i + 1)}", short=f"MBR-{_roman(i + 1)}") if many else {}))
                yy += mW_ + t
            xp = xs + wBL + t          # pump room: right of the L buffer, full Row 1 height
            rp_ = put("pump", xp, y1, wp9, H1, nm="MBR & RO Pump Room")
            rp_["lab"] = [round(xp, 3), round(y1 + H1 - 1.3, 3), round(wp9, 3), 1.3]
            # Row 2 (middle): RO Feed (fills the bay) | MBR Backwash strip  (permeate is in the right column)
            put("rofeed", xs, y2, wF, H2)
            if bwU:
                put("bw", xs + wF + t, y2, wbw, H2)
            # Row 3 (foot): Screw Press | Chemical Bulk
            put("dew", xs, y3, wD, H3)
            put("bulk", xs + wD + t, y3, wC, H3)
            Wb = x3 + wL + t + R9 + t                           # the section sets the block length
            cols["c3"], cols["ca"], cols["cb"] = wL, R9, 0.0
            # the filtration room stands over the RO feed / permeate / reject tanks and the pump room ONLY
            # (user 2026-12-03): the MBR buffer / MBR tank corner of row 1 is cut out of it, so the room and
            # its brick wall are L-shaped - the notch is given in the room box's own (wall-to-wall) sizes
            # the notch corner lands ON the MBR buffer's own wall faces (user 2026-12-03 brown mark: "the brick
            # wall always in the MBR buffer tank and MBR tank wall"), not out on the pump room side of them
            _split7_geo = dict(x0=xs, y0=y2, w_ro=R9, v9=True,
                               notch_tl=[round(wBL + t, 3), round(top - y1 + t, 3)])

    # column 3
    if stack3 and not _split7_geo:
        spare = Hb - col3_h
        # fill_col3 has already re-shaped the tanks into the column; height still spare at the narrowest width is an
        # open area under the lamella settler, never a bigger tank (user 2026-11-03 / 11-04: tanks never exceed
        # their calculated area); a sliver under 0.3 m is left as wall
        open3_h = spare - t if spare - t >= 0.3 else 0.0
        # absorb the spare height into the SRS / CRS cell so it fills flush to the lamella settler with no gap
        # (user 2026-11-30: "remove the open area; reduced the SRS tank length, match this space SRS, CRS and Biological
        # Sludge thickener evenly") — distribute all spare height equally among the tanks below the lamella settler
        _srs_ext = False
        if open3_h and len(stack3) > 1:
            _lam_h = stack3[0][1]
            _n_bot = len(stack3) - 1
            _h_eq = (Hb - _lam_h - _n_bot * t) / _n_bot      # equal height: (space below lam − walls) ÷ n_tanks
            for _i in range(1, len(stack3)):
                stack3[_i] = (stack3[_i][0], _h_eq)
            open3_h = 0.0
            _srs_ext = True
            # prevent trim_tanks from reverting the extended heights back to the calculated areas
            _ext_keys = {k for k, _ in stack3[1:] if _h_eq * w3 > U[k]["area"] * 1.01}
            for _u in plan["units"]:
                if _u["key"] in _ext_keys:
                    _u["no_trim"] = True
        _lam_h_b = 0.0
        _right_w = 0.0
        if _lam_bottom and stack3 and stack3[0][0] == "lam" and g("lam"):
            _right_w = w3 + t + wa + t + wbB
            _lam_h_b = round(U["lam"]["area"] / _right_w, 3)
        y = top
        if _lam_h_b > 0:
            # Lamella goes to a horizontal band at the bottom of the right section;
            # draw SRS/CRS/Thick from bottom-up above it
            _y_b = t + _lam_h_b + t
            for _key, _hh in reversed(stack3[1:]):  # skip lam (index 0), draw from bottom up
                put(_key, x3, _y_b, w3, _hh)
                _y_b += _hh + t
            put("lam", x3, t, _right_w, _lam_h_b)
            y -= sum(hh + t for _, hh in stack3)    # advance y past all col3 items (y reset to top below anyway)
        else:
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
                elif key in ("srs", "crs") and not (n_ >= 1 and _srs_ext) and w3 * h > U[key]["area"] * 1.01:   # small sump at its min length: keeps its area
                    w_k = U[key]["area"] / h
                    if site_on_:
                        # no concrete strip beside the SRS / CRS in a client's area (user 2026-11-27): the sump widens to
                        # the column up to 1.3 x its area (a leftover under 0.5 m stays wall, never a platform)
                        w_k = min(w3, 1.3 * U[key]["area"] / h)
                    put(key, x3, y - h, w_k, h)
                    if w3 - w_k - t >= (1.0 if not site_on_ else 1e9):
                        plat3.append(dict(kind="slab", name="SRS pump platform" if key == "srs" else "CRS platform",
                                          x=round(x3 + w_k + t, 3), y=round(y - h, 3), w=round(w3 - w_k - t, 3), h=round(h, 3)))
                else:
                    put(key, x3, y - h, w3, h)
                y -= h + t
    # columns A / B (MBR followed by RO)
    _s193_done, _s193_room = False, None
    if mbr_ro and not _split7_geo:
        y = top
        if _s193 and rofeed and roperm and g("mbrbuf") and g("mbr") and g("pump"):
            _s193_done = True
            # the user's 2026-12-04 sample: MBR group right, RO tanks left, pump room between them at the foot
            _Ws, _Hs, _topS = wa + t + wbB, Hb, top
            if _s196:
                # band across the top: lamella settler | SRS | CRS | thickener (user 2026-12-04, image 197)
                _bk = [k for k in ("lam", "srs", "crs", "thick") if _sl_u.get(k)]
                _Abn = sum(_sl_u[k]["area"] + 1.5 for k in _bk)
                _hbn = max(2.0, _Abn / max(_Ws - t, 1.0))
                _xb_ = xa
                for _j, _k in enumerate(_bk):
                    _wk = (xa + _Ws - _xb_) if _j == len(_bk) - 1 else max(1.6, _sl_u[_k]["area"] / _hbn)
                    put(_k, _xb_, top - _hbn, _wk, _hbn)
                    _xb_ += _wk + t
                _Hs, _topS = _Hs - _hbn - t, top - _hbn - t    # the tank rows start under the band
                if _sl_u.get("dew"):                     # screw press: a column at the right of the two rows
                    _wpd = max(2.5, min(_Ws - 8.0, _sl_u["dew"]["area"] / max(_Hs, 1.0) + _s196_extra / 2.0))
                    put("dew", xa + _Ws - _wpd, t, _wpd, _Hs)
                    _Ws = _Ws - _wpd - t
            # the MBR group is a COLUMN at the right of the two RO rows - buffer over the MBR tanks - and the
            # filtration room covers the RO feed / backwash / permeate / reject and the pump room beside it
            # (user 2026-12-04, image 199: the grey block is that room)
            _Af, _Abu = U["rofeed"]["area"], U["mbrbuf"]["area"]
            _bwu = g("bw")
            _bww = max(1.6, math.sqrt(_bwu["area"])) if _bwu else 0.0
            _bwh = (_bwu["area"] / _bww) if _bwu else 0.0
            _cbw = (_bww + t) * (_bwh + t) if _bwu else 0.0
            _nq = int(U["mbr"]["qty"])
            _mst = _nq * mW_ + (_nq - 1) * t
            # MBR column: the buffer L-SHAPED round the tanks (user 2026-12-04, image 200), its own area kept
            _wmb = max(mL_ + 1.5, (_Abu + (mL_ + t) * (_mst + t)) / max(_Hs, 1.0))
            _wmb = min(_wmb, _Ws - 8.0)
            _Wro = _Ws - _wmb - t                                           # the RO rows + pump room
            _rjw = max(1.6, math.sqrt(U["rorej"]["area"])) if rorej else 0.0
            _rjh = (U["rorej"]["area"] / _rjw) if rorej else 0.0
            _crj = ((_rjw + t) * (_rjh + t)) if rorej else 0.0
            _A2r = U["roperm"]["area"] + _crj + max(_f(U["pump"].get("area")), 4.5 * 4.5)
            _h1 = max(2.5, min((_Af + _cbw) / max(_Wro, 1.0), _Hs - 3.5 - t))
            _h2 = _Hs - _h1 - t
            put("rofeed", xa, _topS - _h1, _Wro, _h1,                       # row 1: RO feed (+ backwash corner)
                **(dict(notches={"br": [round(_bww + t, 3), round(_bwh + t, 3)]}) if _bwu else {}))
            if _bwu:
                put("bw", xa + _Wro - _bww, _topS - _h1, _bww, _bwh)
            _y2 = _topS - _h1 - t - _h2                                     # row 2: RO permeate | pump room
            _wp = max(2.5, min((U["roperm"]["area"] + _crj) / _h2, _Wro - 4.5 - t))
            put("roperm", xa, _y2, _wp, _h2,
                **(dict(notches={"br": [round(_rjw + t, 3), round(_rjh + t, 3)]}) if rorej else {}))
            if rorej:
                put("rorej", xa + _wp - _rjw, _y2, _rjw, _rjh)
            put("pump", xa + _wp + t, _y2, _Wro - _wp - t, _h2, nm="MBR / RO Pump Room")
            _xm = xa + _Wro + t                                             # the MBR column, buffer L round them
            put("mbrbuf", _xm, _y2, _wmb, _Hs,
                notches={"bl": [round(mL_ + t, 3), round(_mst + t, 3)]})
            _yy = _y2
            for _i in range(_nq):
                put("mbr", _xm, _yy, mL_, mW_,
                    **(dict(nm=f"{M_['name']} - {_roman(_i + 1)}", short=f"MBR-{_roman(_i + 1)}") if _nq > 1 else {}))
                _yy += mW_ + t
            _s193_room = [round(xa, 3), round(_y2, 3), round(_Wro, 3), round(_h1 + t + _h2, 3)]
        elif _mbr_rot90:
            # --- 90° rotated MBR/RO: pump room as horizontal band at bottom, tanks as vertical columns ---
            _a_tot_h = sum(h for _, h in a_rows) + t * len(a_rows)   # total height consumed by a_rows loop
            _mbr_ro_y0 = top - _a_tot_h                               # bottom of the MBR/RO section
            _pump_h = wbB                                              # pump room height = original col-B width
            _col_y0 = _mbr_ro_y0                                      # tank columns start at bottom of MBR/RO section
            _col_h = top - _pump_h - t - _col_y0                     # column height (below pump room)
            _avail_w = wa + t + wbB                                   # full right-section width
            _total_row_h = sum(h for _, h in a_rows)
            _gap_w = t * (len(a_rows) - 1)
            _scale = (_avail_w - _gap_w) / max(_total_row_h, 0.01)
            # pump room as horizontal band at the TOP of the MBR/RO section
            put("pump", xa, top - _pump_h, _avail_w, _pump_h)
            # each original row becomes a vertical column, left to right
            _xc = xa
            for _k, _h in a_rows:
                _wc = round(_h * _scale, 3)
                if _k == "top":                                        # MBR Buffer + MBR Tanks column
                    _mt_h = mW_ * M_["qty"] + t * max(0, M_["qty"] - 1)
                    _my = _col_y0
                    _many = M_["qty"] > 1
                    for _mi in range(M_["qty"]):
                        put("mbr", _xc, _my, min(_wc, mL_), mW_,
                            **(dict(nm=f"{M_['name']} - {_roman(_mi + 1)}", short=f"MBR-{_roman(_mi + 1)}") if _many else {}))
                        _my += mW_ + t
                    put("mbrbuf", _xc, _col_y0 + _mt_h + t, _wc, _col_h - _mt_h - t)
                elif _k == "roperm":                                   # RO Permeate + Reject column
                    if roperm and rorej:
                        _rj_h = round(min(ra / _wc, _col_h - 1.0), 3)
                        put("rorej", _xc, _col_y0, _wc, _rj_h)
                        put("roperm", _xc, _col_y0 + _rj_h + t, _wc, _col_h - _rj_h - t)
                    else:
                        put(_k, _xc, _col_y0, _wc, _col_h)
                elif _k == "rofeed":                                   # RO Feed + Backwash column
                    if bwU:
                        _bw_h = round(min(bwU["area"] / _wc, _col_h - 1.0), 3)
                        put("bw", _xc, _col_y0, _wc, _bw_h)
                        put("rofeed", _xc, _col_y0 + _bw_h + t, _wc, _col_h - _bw_h - t)
                    else:
                        put(_k, _xc, _col_y0, _wc, _col_h)
                else:
                    put(_k, _xc, _col_y0, _wc, _col_h)
                _xc += _wc + t
            # set y so the sludge band code below (y - hB) gives the correct band bottom
            y = top - _a_tot_h
        rf_top_ = []
        for k, h in ([] if (_mbr_rot90 or _s193_done) else a_rows):
            if k in ("rofeed", "ro1"):
                rf_top_[:] = [y]                         # top of the RO feed row (the strip beside it starts here)
            if k == "ro1":                               # small RO tanks side by side, RO feed by the pump room
                x_ = xa
                for k1 in ("roperm", "rorej", "bw", "rofeed"):
                    if k1 in ro1_w:
                        put(k1, x_, y - h, ro1_w[k1], h)
                        x_ += ro1_w[k1] + t
            elif k == "ro3":
                # WTT sample 03 (user 2026-11-26): the RO feed fills column A (backwash top right), the permeate with
                # the reject in its top-right corner at the foot of column B, the pump room above it
                if bwU:
                    put("rofeed", xa, y - h, wa, h, notches={"tr": [round(bwU["L"] + t, 3), round(bwU["W"] + t, 3)]})
                    put("bw", xa + wa - bwU["L"], y - bwU["W"], bwU["L"], bwU["W"])
                else:
                    put("rofeed", xa, y - h, wa, h)
                hp3_ = ro1_w["hp"]
                if rorej:
                    rw3_, rh3_ = ro1_w["rw"], ro1_w["rh"]
                    put("roperm", xb, y - h, wbB, hp3_, notches={"tr": [round(rw3_ + t, 3), round(rh3_ + t, 3)]})
                    put("rorej", xb + wbB - rw3_, y - h + hp3_ - rh3_, rw3_, rh3_)
                else:
                    put("roperm", xb, y - h, wbB, hp3_)
                pump_y0_[:] = [y - h + hp3_ + t]
            elif k == "roperm" and perm_span_:
                # the permeate row across columns A and B, the reject tank at its right end (user 2026-11-24); WTT
                # sample 04 (2026-11-26): the reject is in column A over it, the permeate takes the whole span
                sp_ = perm_span_[0]
                if len(perm_span_) > 1:
                    put("roperm", xa, y - h, sp_, h)
                else:
                    rw1_ = max(1.5, ra / h)
                    put("roperm", xa, y - h, sp_ - rw1_ - t, h)
                    put("rorej", xa + sp_ - rw1_, y - h, rw1_, h)
                pump_y0_[:] = [y + t]
            elif k == "roperm" and rmode == "inside" and h < rej_h + t + 1.5 - 1e-6:
                # shallow permeate row (sludge band case): the reject tank in the row's bottom-right corner, the
                # permeate L-shaped round it with an arm of ARM_ m over the reject for its name (user 2026-11-25
                # sample sketch); side by side at the row height when the arm cannot be had
                # in a client's area the arm may be slimmer (user 2026-11-27: the RO feed, permeate AND reject must
                # all share a wall with the pump room - side by side the permeate loses that contact)
                ARM_ = 0.6 if site_on_ else 0.95
                rh_ = h - t - ARM_
                if rh_ >= (1.05 if site_on_ else 1.2) - 1e-6 and ra / rh_ + t + 2.0 <= wa + 1e-6:
                    rw_ = ra / rh_
                    # the few cm the row has over the two tanks go to the minimum-size reject (up to 0.35 m2),
                    # never to the permeate (the trim below keeps the permeate at its area)
                    rw_ = max(rw_, min((wa * h - pa) / (rh_ + t) - t, rw_ + 0.35 / rh_))
                    put("roperm", xa, y - h, wa, h, notches={"br": [round(rw_ + t, 3), round(rh_ + t, 3)]})
                    put("rorej", xa + wa - rw_, y - h, rw_, rh_)
                else:
                    rw1_ = max(1.5, ra / h)
                    put("roperm", xa, y - h, wa - rw1_ - t, h)
                    put("rorej", xa + wa - rw1_, y - h, rw1_, h)
                    if site_on_ and (wa - rw1_ - t) * h <= 1.3 * pa + 1e-6:
                        # no concrete gap between the permeate and the reject tank (user 2026-11-27, 16 m drawing):
                        # the permeate keeps the whole strip up to 1.3 x its calculated area instead of being trimmed
                        U["roperm"]["no_trim"] = True
            elif k == "rofeed" and bwU and h < bwU["W"] + t + 1.5 - 1e-6:
                # shallow RO feed row (tanks at their calculated size, 2026-11-24): the backwash tank beside it
                put("rofeed", xa, y - h, wa - bwU["L"] - t, h)
                put("bw", xa + wa - bwU["L"], y - h, bwU["L"], h)
            elif k == "rofeed" and bwU:
                # the MBR backwash tank (degasser on it) in the TOP-right corner, right under the MBR tanks (user
                # 2026-11-25, image 111 + sketch: "MBR backwash" top right of the RO feed tank); the RO skid below it
                put("rofeed", xa, y - h, wa, h, notches={"tr": [round(bwU["L"] + t, 3), round(bwU["W"] + t, 3)]})
                put("bw", xa + wa - bwU["L"], y - bwU["W"], bwU["L"], bwU["W"])
                if site_on_ and wa * h - (bwU["L"] + t) * (bwU["W"] + t) <= 1.3 * rofeed["area"] + 1e-6:
                    # no concrete strip left of the RO feed tank (user 2026-11-27 marked 16 m drawing): the tank
                    # keeps its whole row up to 1.3 x its calculated area instead of being trimmed
                    U["rofeed"]["no_trim"] = True
            elif k == "roperm" and rmode == "inside":
                put("roperm", xa, y - h, wa, h, notches={"br": [round(rej_w + t, 3), round(rej_h + t, 3)]})
                put("rorej", xa + wa - rej_w, y - h, rej_w, rej_h)
            elif k == "top":                             # buffer (tall, left) -> MBR tanks -> pump room, left to right
                bwid = wa - m_w - t
                # in a client's area the buffer wraps over the MBR tanks from a 0.5 m arm (MBR arrangement sample 02,
                # user 2026-11-27: a plain buffer beside the stack left a concrete strip above the MBR tanks)
                min_arm_ = 0.3 if site_on_ else MIN_STRIP
                if h - m_h - t >= min_arm_ - 1e-6:       # buffer also runs over the MBR tanks: L-shaped cell
                    rb = put("mbrbuf", xa, y - h, wa, h, notches={"br": [round(m_w + t, 3), round(m_h + t, 3)]})
                    if bwid >= 3.0:
                        rb["lab"] = [round(xa, 3), round(y - h, 3), round(bwid, 3), round(h, 3)]
                    elif h - m_h - t >= 2.0:
                        rb["lab"] = [round(xa, 3), round(y - h + m_h + t, 3), round(wa, 3), round(h - m_h - t, 3)]
                else:
                    if bwid * h > B_["area"] and bwid - B_["area"] / h < 1.0:   # a few cm over: trim, the rest stays wall
                        bwid = B_["area"] / h
                    put("mbrbuf", xa, y - h, bwid, h)
                    if bwid * h > B_["area"] * 1.05:
                        annotate(B_, "enlarged to the height of the MBR tanks")
                many = M_["qty"] > 1
                if mbr_rot:                              # tanks in a row under the buffer (MBR arrangement sample 02/03)
                    xm = xa + wa - m_w
                    for i in range(M_["qty"]):
                        put("mbr", xm, y - h, mW_, mL_, **(dict(nm=f"{M_['name']} - {_roman(i + 1)}", short=f"MBR-{_roman(i + 1)}") if many else {}))
                        xm += mW_ + t
                    if many:
                        annotate(M_, "side by side under the buffer (WTT MBR arrangement for submerged MBR)")
                else:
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
                    if k == "rorej" and g("roperm") and any((q.get("notches") or {}).get("br") for q in U["roperm"].get("rects") or []):
                        continue                         # its size is the permeate's corner notch (set above)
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
        if pump_y0_:
            yb = pump_y0_[0]                             # the pump room stops above the spanning permeate row
        crs_low = bool(band and crs_band and rmode != "front")
        if crs_low:
            # CRS settler at its calculated size at the foot of column B, the pump room runs down to it (user
            # 2026-11-24: tanks at their calculated size - the room, not the settler, takes the rest of the band)
            hB = band[0][1]
            crs_h = max(1.5, crs_band["area"] / wbB)
            put("crs", xb, y - hB, wbB, crs_h)
            yb = y - hB + crs_h + t
        if not (_mbr_rot90 or _s193_done):
            put("pump", xb, yb, wbB, top - yb)           # in front of the MBR tanks and all RO tanks
        if not (_mbr_rot90 or _s193_done) and band and pump_floor_:
            # small RO tanks (2026-11-24): the pump room also takes the floor under them, across columns A and B; the
            # RO skid on its upper part, the CIP skids under it (the sheet's equipment floors)
            hB = band[0][1]
            y0_ = y - hB
            rp2_ = put("pump", xa, y0_, wa + t + wbB, hB)
            for q_ in U["pump"]["rects"]:                # one room: the same name on both parts
                q_["nm"] = U["pump"]["name"]
            fF_ = skid_w + 1.5
            if pump_floor_[1]:                           # side by side: RO skid left, CIP skids + dosing right of it
                fl_F = [xa, y0_, 7.6, hB]
                fl_P = [xa + 7.9, y0_, wa + t + wbB - 7.9, hB]
                rp2_["lab"] = [round(xa + 7.9 + n_cip_c * 2.16 + 1.0, 3), round(y0_ + hB - 1.6, 3),
                               round(wa + t + wbB - 7.9 - n_cip_c * 2.16 - 1.2, 3), 1.5]
            else:
                fl_F = [xa, y0_ + hB - fF_, wa, fF_]
                fl_P = [xa, y0_, wa, hB - fF_ - 0.1]
                rp2_["lab"] = [round(xa + wa + t, 3), round(y0_, 3), round(wbB, 3), round(min(hB, 2.5), 3)]
            if U["rofeed"].get("rects"):
                U["rofeed"]["rects"][0]["floor"] = [round(v, 3) for v in fl_F]
            if roperm and U["roperm"].get("rects"):
                U["roperm"]["rects"][0]["floor"] = [round(v, 3) for v in fl_P]
        if not (_mbr_rot90 or _s193_done) and rmode == "front":
            put("rorej", xb, ybase, wbB, h_rf)
        if not (_mbr_rot90 or _s193_done) and band and crs_band and not crs_low:   # CRS settler right under the pump room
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
        if band and sb_keys:                             # critical case: sludge units under the RO tanks (2026-11-24)
            hB = band[0][1]
            if _lam_h_b > 0:
                hB = round(hB - _lam_h_b - t, 3)   # lamella occupies the bottom strip; sludge band shrinks up
            x_ = xa
            for k in sb_keys:
                put(k, x_, y - hB, sb_w_[k], hB)
                if U[k]["kind"] not in ("tank", "hopper") and sb_w_[k] * hB > A_(k) * 1.05 and k != "bulk":
                    annotate(U[k], "takes the rest of the band under the RO tanks")
                x_ += sb_w_[k] + t
            if a_ext >= t + 0.3:
                # the band longer than the RO columns: the strip right of the pump room above it is a platform slab
                plat3.append(dict(kind="slab", name="Platform slab", x=round(xb + wbB + t, 3), y=round(y + t, 3),
                                  w=round(a_ext - t, 3), h=round(top - y - t, 3)))
            if ro_floor_ and U["rofeed"].get("rects") and roperm and U["roperm"].get("rects"):
                # filtration room floor for the equipment (the sheet places the RO skid on the upper part, the CIP
                # skids on the lower part - over the RO permeate tank and the band, user 2026-11-24 sample)
                rf_ = U["rofeed"]["rects"][0]
                top_rf = rf_["y"] + rf_["h"]
                fh_ = max(rf_["h"], ro_floor_[0])
                if fh_ - rf_["h"] < 0.3 and rf_["w"] >= wa - 0.05:
                    fh_ = rf_["h"]                       # the RO feed tank itself carries the skid
                else:
                    rf_["floor"] = [round(xa, 3), round(top_rf - fh_, 3), round(wa, 3), round(fh_, 3)]
                # (the permeate row keeps its own cell: the CIP skids stand in it, user 2026-11-25)
        elif band and sludge_keys and not pump_floor_:   # sludge band under the RO tanks, across columns A and B
            hB = band[0][1]
            if _lam_h_b > 0:
                hB = round(hB - _lam_h_b - t, 3)   # lamella occupies the bottom strip; sludge band shrinks up
            span = (wa if filt_only else wa + t + wbB) - t * (len(sludge_keys) - 1)
            extra_ = (wbB - 4.0) if (bt and not filt_only and "bulk" in sludge_keys and wbB > 4.0) else 0.0
            span -= extra_                               # the wider pump strip (by capacity) goes to the bulk store
            tks = [k for k in sludge_keys if U[k]["kind"] in ("tank", "hopper")]   # thickener, SRS, CRS
            rest = [k for k in sludge_keys if k not in tks]
            widths = {}
            for k in tks:                                # the tanks keep their volume, the areas take the rest
                cap_ = (span - 2.0 * len(rest) - sum(widths.values())) / max(1, len(tks) - len(widths))
                widths[k] = cap_ if not rest and k == tks[-1] else min(cap_, max(1.5, U[k]["area"] / hB))
            if not rest and tks:                         # tanks only: the last one takes the rest of the span
                widths[tks[-1]] = span - sum(widths[k] for k in tks[:-1])
            rem = span - sum(widths.get(k, 0.0) for k in tks)
            tot = sum(A_(k) for k in rest) or 1.0
            for k in rest:
                widths[k] = rem * A_(k) / tot
            if extra_:
                widths["bulk"] += extra_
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
            if corner and h < cW + t + 1.0 - 1e-6:
                # shallow row (2026-11-24): the corner tank beside the RO tank, the row height, at its area
                cw_ = cL if key == "rofeed" else max(1.5, rorej["area"] / h)
                put(key, xa, y - h, wa - cw_ - t, h)
                put("bw" if key == "rofeed" else "rorej", xa + wa - cw_, y - h, cw_, h)
                y -= h + t
                continue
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
        crs_low_f = bool(band_f and crs_band and wbB)
        if crs_low_f:
            # CRS settler at its calculated size at the foot of the pump room column, the room runs down to it (user
            # 2026-11-24: the room, not the settler, takes the rest of the band)
            ch_ = max(1.5, crs_band["area"] / wbB)
            put("crs", xb, y - band_f, wbB, ch_)
            ybase = y - band_f + ch_ + t
        if wbB:
            put("pump", xb, ybase, wbB, top - ybase)                 # in front of the RO feed and permeate tanks
        if band_f:
            hB = band_f
            if sludge_keys:                                          # chemical store (+ thickener / press) under column A
                rest_w = wa - t * (len(sludge_keys) - 1)
                tot = sum(A_(k) for k in sludge_keys) or 1.0
                x_ = xa
                for k in sludge_keys:
                    w_ = rest_w * A_(k) / tot
                    put(k, x_, y - hB, w_, hB)
                    x_ += w_ + t
            if crs_band and not crs_low_f:                           # CRS settler under the pump room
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
    if _bulk_col and g("bulk") and wz > 0:          # chemical store: full-height column at the left of the row
        put("bulk", xs["cz"], t, wz, Hb)
    if _dew_col and g("dew") and w4 > 0:            # screw press: full-height column at the right of the row
        put("dew", x5, t, w4, Hb)
    for key, h in seq_r:
        if _bulk_col and key == "bulk":
            continue                                     # already drawn as the column at the right
        if key == "mbr":
            many = n_mbr > 1
            # MBR tanks at their true size (the ceramic stacks set it, user 2026-11-20: tanks at their calculated
            # size); the rest of the column width beside them is a platform slab (MBR access), not a wider tank
            if mbr_row:
                tw = min(mW, (wr - (n_mbr - 1) * t) / n_mbr)
                for i in range(n_mbr):
                    put("mbr", x4 + i * (tw + t), y - h, tw, h, **(dict(nm=f"{mbr['name']} - {_roman(i + 1)}", short=f"MBR-{_roman(i + 1)}") if many else {}))
                rest_ = wr - n_mbr * tw - (n_mbr - 1) * t - t
                if rest_ >= 0.3:
                    plat3.append(dict(kind="slab", name="MBR platform slab", x=round(x4 + n_mbr * (tw + t), 3), y=round(y - h, 3),
                                      w=round(rest_, 3), h=round(h, 3)))
            else:
                th_ = (h - (n_mbr - 1) * t) / n_mbr
                tw = min(wr, mL)
                for i in range(n_mbr):
                    put("mbr", x4, y - (i + 1) * th_ - i * t, tw, th_, **(dict(nm=f"{mbr['name']} - {_roman(i + 1)}", short=f"MBR-{_roman(i + 1)}") if many else {}))
                if wr - tw - t >= 0.3:
                    plat3.append(dict(kind="slab", name="MBR platform slab", x=round(x4 + tw + t, 3), y=round(y - h, 3),
                                      w=round(wr - tw - t, 3), h=round(h, 3)))
        elif key == "_row":                              # SRS / CRS / thickener side by side at their areas
            x_ = x4
            for j_, k in enumerate(row_tk):
                w_ = row_w(k, h) if j_ < len(row_tk) - 1 else (x4 + wr - x_)
                if k in ("srs", "crs") and U[k]["area"] <= 4.3 and h >= 1.999 and j_ < len(row_tk) - 1:
                    # minimum-size sump in a deeper row: 2 m wide at its area (2 x 2 m), slab under it (user 2026-11-20)
                    w_ = 2.0
                    h_k = U[k]["area"] / w_
                    put(k, x_, y - h_k, w_, h_k)
                    if h - h_k - t >= 0.15:
                        plat3.append(dict(kind="slab", name="Platform slab", x=round(x_, 3), y=round(y - h, 3),
                                          w=round(w_, 3), h=round(h - h_k - t, 3)))
                else:
                    put(k, x_, y - h, w_, h)
                x_ += w_ + t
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
        elif key == "srs" and U[key]["area"] <= 4.3 and 1.95 <= h <= 2.3 and wr - U[key]["area"] / h - t >= 0.3:
            # minimum-size SRS across a wider column: at its area (2 x 2 m), platform slab beside it (user 2026-11-20)
            w_k = U[key]["area"] / h
            put(key, x4, y - h, w_k, h)
            plat3.append(dict(kind="slab", name="Platform slab", x=round(x4 + w_k + t, 3), y=round(y - h, 3),
                              w=round(wr - w_k - t, 3), h=round(h, 3)))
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
    if ro_rows and under >= 2.0 and svc_w > 0:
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
        # sized from the WTT blower room detail (user 2026-11-25), never longer than the tank allows
        wBR_, lBR_, lPR_ = blower_room(plan)
        dA = min(wBR_, hb - 3.0)
        LA = min(lPR_ + lBR_, x2 + w2 - 0.2 - xA0)
        yB0 = t + (notch_h(dt_h) + 0.2 if A_s else 0.2)
        dB = min(wBR_, w2 - 1.5 - ((lft_w + t) if lft_w else 0.0))
        LB = min(lPR_ + lBR_, t + hb - 0.2 - yB0)
        r = bio["rects"][0]
        if dA >= 4.0 and LA >= 7.0 and (LA >= LB or dB < 4.0):
            overlays.append(dict(kind="room", name="Electrical Panel Room", x=xA0, y=t + 0.2, w=lPR_, h=dA))
            overlays.append(dict(kind="room", name="Blower Room", x=xA0 + lPR_, y=t + 0.2, w=LA - lPR_, h=dA))
            if r["h"] - dA >= 4.0:                                           # bio label clear of the block
                r["lab"] = [r["x"], round(t + 0.2 + dA, 3), r["w"], round(r["y"] + r["h"] - t - 0.2 - dA, 3)]
        elif dB >= 4.0 and LB >= 7.0:
            overlays.append(dict(kind="room", name="Electrical Panel Room", x=x2 + 0.2, y=yB0, w=dB, h=lPR_))
            overlays.append(dict(kind="room", name="Blower Room", x=x2 + 0.2, y=yB0 + lPR_, w=dB, h=LB - lPR_))
            if r["w"] - dB - 0.2 >= 3.0:
                r["lab"] = [round(x2 + 0.2 + dB, 3), r["y"], round(r["w"] - dB - 0.2, 3), r["h"]]
    if opts.get("blower_room", True) and split and bio_up:
        # the same block a quarter turn clockwise with the group (user 2026-12-03): a band ACROSS the two tanks'
        # common vertical wall, between the DT band at the top and the lamella feed tank at the foot
        sy0, sy1 = t + (lft_w + t if lft_w else 0.0), top - (slen() if A_s else 0.0)
        wBR_, lBR_, lPR_ = blower_room(plan)
        br_w, br_L = min(wBR_, sy1 - sy0 - 0.4), min(lPR_ + lBR_, 2 * wbio + t - 2.0)
        if br_w >= 4.0 and br_L >= lPR_ + 4.0:
            cy, x0b = (sy0 + sy1) / 2, mid_x - br_L / 2
            overlays.append(dict(kind="room", name="Electrical Panel Room", x=x0b, y=cy - br_w / 2, w=lPR_, h=br_w))
            overlays.append(dict(kind="room", name="Blower Room", x=x0b + lPR_, y=cy - br_w / 2, w=br_L - lPR_, h=br_w))
            side = min(WALK, (sy1 - sy0 - br_w) / 2 - 0.2)                   # slab strips over and under the block
            if side >= 0.6:
                for ys_ in (cy - br_w / 2 - side, cy + br_w / 2):
                    overlays.append(dict(kind="slab", name="Blower room side slab", x=x0b, y=ys_, w=br_L, h=side))
            by0_, by1_ = cy - br_w / 2 - max(side, 0.0), cy + br_w / 2 + max(side, 0.0)
            for i, r in enumerate(bio["rects"]):                             # bio labels clear of the block
                if i == k0 and r["x"] + r["w"] - (x0b + br_L) >= 4.0:
                    r["lab"] = [round(x0b + br_L, 3), r["y"], round(r["x"] + r["w"] - x0b - br_L, 3), r["h"]]
                elif i == k0 + 1 and x0b - r["x"] >= 4.0:
                    r["lab"] = [r["x"], r["y"], round(x0b - r["x"], 3), r["h"]]
                elif i in (k0, k0 + 1):
                    # no clear part beside the room: the taller clear part of the tank over / under it, out of
                    # the corner notches (the DT band at the top, the lamella feed tank at the foot)
                    nch_ = r.get("notches") or {}
                    cands_ = []
                    for y0c, y1c, cs_ in ((r["y"], by0_ - 0.2, ("bl", "br")), (by1_ + 0.2, r["y"] + r["h"], ("tl", "tr"))):
                        x0c, x1c = r["x"], r["x"] + r["w"]
                        for c_ in cs_:
                            if nch_.get(c_):
                                if c_[1] == "l":
                                    x0c = max(x0c, r["x"] + nch_[c_][0])
                                else:
                                    x1c = min(x1c, r["x"] + r["w"] - nch_[c_][0])
                        if x1c - x0c >= 1.8 and y1c - y0c >= 1.5:
                            cands_.append((x0c, y0c, x1c - x0c, y1c - y0c))
                    if cands_:
                        r["lab"] = [round(v_, 3) for v_ in max(cands_, key=lambda c_: c_[2] * c_[3])]
        # 1.2 m walkway slabs front and back of the block, around the biological pair (not the shared EQT side)
        overlays.append(dict(kind="walk", name="walkway", x=x2, y=t - WALK, w=w2, h=WALK))
        overlays.append(dict(kind="walk", name="walkway", x=x2, y=top, w=w2, h=WALK))
    if opts.get("blower_room", True) and split and not bio_up:
        sx0, sx1 = x2 + slen(), x2 + w2 - (lft_w + t if lft_w else 0.0)
        # sized from the WTT blower room detail (user 2026-11-25): 2 m + blower 1.5 m + 1.5 m across, 1.5 m + the
        # blowers 0.8 m apart + 1.5 m along, panel room 3.5 m - narrowed to the free length; long side across the wall
        wBR_, lBR_, lPR_ = blower_room(plan)
        br_w, br_L = min(wBR_, sx1 - sx0 - 0.4), min(lPR_ + lBR_, 2 * hb + t - 2.0)
        if br_w >= 4.0 and br_L >= lPR_ + 4.0:
            cx, y0b = (sx0 + sx1) / 2, mid - br_L / 2
            overlays.append(dict(kind="room", name="Blower Room", x=cx - br_w / 2, y=y0b + lPR_, w=br_w, h=br_L - lPR_))
            overlays.append(dict(kind="room", name="Electrical Panel Room", x=cx - br_w / 2, y=y0b, w=br_w, h=lPR_))
            side = min(WALK, (sx1 - sx0 - br_w) / 2 - 0.2)                   # slab strips left and right of the block
            if side >= 0.6:
                for xs_ in (cx - br_w / 2 - side, cx + br_w / 2):
                    overlays.append(dict(kind="slab", name="Blower room side slab", x=xs_, y=y0b, w=side, h=br_L))
            bx0_, bx1_ = cx - br_w / 2 - max(side, 0.0), cx + br_w / 2 + max(side, 0.0)   # room + side slabs
            for i, r in enumerate(bio["rects"]):                             # bio labels clear of the block
                if i == k0 and r["y"] + r["h"] - (y0b + br_L) >= 4.0:
                    r["lab"] = [r["x"], round(y0b + br_L, 3), r["w"], round(r["y"] + r["h"] - y0b - br_L, 3)]
                elif i == k0 + 1 and y0b - r["y"] >= 4.0:
                    r["lab"] = [r["x"], r["y"], r["w"], round(y0b - r["y"], 3)]
                elif i in (k0, k0 + 1):
                    # no clear band above / below the room (user 2026-11-24: the name sat on the panel room wall):
                    # the wider clear part of the tank beside the room, out of the corner notches
                    # (the part of that side above / below its corner notch - the DT / lamella feed tank)
                    nch_ = r.get("notches") or {}
                    cands_ = []
                    for x0c, x1c, cs_ in ((r["x"], bx0_ - 0.2, ("bl", "tl")), (bx1_ + 0.2, r["x"] + r["w"], ("br", "tr"))):
                        y0c, y1c = r["y"], r["y"] + r["h"]
                        for c_ in cs_:
                            if nch_.get(c_):
                                if c_[0] == "b":
                                    y0c = max(y0c, r["y"] + nch_[c_][1])
                                else:
                                    y1c = min(y1c, r["y"] + r["h"] - nch_[c_][1])
                        if x1c - x0c >= 1.8 and y1c - y0c >= 1.5:
                            cands_.append((x0c, y0c, x1c - x0c, y1c - y0c))
                    if cands_:
                        bc_ = max(cands_, key=lambda c_: c_[2] * c_[3])
                        r["lab"] = [round(v_, 3) for v_ in bc_]
        # 1.2 m walkway slabs front and back of the block, around the biological pair (not the shared EQT side)
        overlays.append(dict(kind="walk", name="walkway", x=x2, y=t - WALK, w=w2, h=WALK))
        overlays.append(dict(kind="walk", name="walkway", x=x2, y=top, w=w2, h=WALK))
    if dt and dt.get("rects"):
        r = dt["rects"][0]
        overlays.append(dict(kind="cover", name="Distribution tank cover slab (1.84 x 1.84 opening)", x=r["x"], y=r["y"], w=r["w"], h=r["h"]))
    ro_rects = [u["rects"][0] for k in ("rofeed", "roperm", "rorej", "pump") if (u := g(k)) and u.get("rects")]
    if U.get("pump") and len(U["pump"].get("rects") or []) > 1:
        ro_rects += U["pump"]["rects"][1:]                                  # pump room floor under / beside the RO tanks
    plan["no_stair"] = False                 # user 2026-11-25 (image 109): the staircase stays in the RO pump room
    if _s193_room:                                   # the grey block of the user's 2026-12-04 sample (image 199)
        overlays.append(dict(kind="room", name="Filtration Room (over RO tanks + pump room)",
                             x=_s193_room[0], y=_s193_room[1], w=_s193_room[2], h=_s193_room[3]))
    if _split7_geo:
        gq = _split7_geo
        _fo = dict(kind="room", name="Filtration Room (over RO tanks + pump room)", x=round(gq["x0"], 3), y=round(gq["y0"], 3),
                   w=round(gq["w_ro"], 3), h=round(top - gq["y0"], 3))
        if gq.get("notch_tl"):                       # L-shaped: clear of the MBR buffer / MBR tanks
            _fo["notch_tl"] = list(gq["notch_tl"])
        overlays.append(_fo)
        if not gq.get("v9"):
            overlays.append(dict(kind="slab", name="MBR pump room slab (MBR access)", x=round(gq["xm"] - t, 3), y=round(gq["mbr_y"], 3),
                                 w=round(gq["w_mbr"] + 2 * t, 3), h=round(gq["mbr_h"], 3)))
    elif rofeed and rofeed.get("rects"):
        fx0, fy0 = min(r["x"] for r in ro_rects), min(r["y"] for r in ro_rects)
        if sb_keys:
            # user 2026-11-24 (image 107): the filtration room covers the RO feed / permeate / reject tanks and the
            # pump room only - never the press area / chemical store band under them
            fy0 = min(u["rects"][0]["y"] for k in ("rofeed", "roperm", "rorej") if (u := g(k)) and u.get("rects"))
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
    # chemical bulk storage to its given W x L (user 2026-11-17): it keeps its slot; where the slot is short the whole
    # layout stretches through the slot's far edge (everything beyond moves on, the cells across that line lengthen),
    # no open area is made; a slot bigger than W x L stays with the bulk storage
    bk = g("bulk")
    if bt and bk and bk.get("rects") and "bulk" not in sb_keys:   # in the band under the RO tanks: the available area
        r0 = bk["rects"][0]
        opts_ = [(max(0.0, bt[1] - r0["w"]), max(0.0, bt[0] - r0["h"])),   # length across
                 (max(0.0, bt[0] - r0["w"]), max(0.0, bt[1] - r0["h"]))]   # length up
        # the stretch never runs through the MBR / filtration pump room (width fixed by capacity) nor through the
        # thickener / screw press row (user 2026-11-17)
        pr0 = (g("pump") or {}).get("rects", [None])[0] if g("pump") else None
        band_top = r0["y"] + r0["h"]
        under = bool(pr0 and pr0["y"] >= band_top - 0.01 and pr0["x"] < r0["x"] + r0["w"] - 0.3
                     and pr0["x"] + pr0["w"] > r0["x"] + 0.3 and abs(pr0["x"] - r0["x"]) > 0.05)   # store under the room
        same_col = bool(pr0 and abs(pr0["x"] - r0["x"]) <= 0.05)                                   # room + store, one column
        if same_col:                                     # least widening of the column (the room keeps its width)
            dw, dh = min(opts_, key=lambda v: (round(v[0], 3), round(v[1], 3)))
        else:                                            # least height change of the sludge row
            dw, dh = min(opts_, key=lambda v: (round(v[1], 3), v[0]))
        if dw > 1e-3 or dh > 1e-3:
            e = 1e-3
            X = (pr0["x"] - t / 2) if under else (r0["x"] + r0["w"])
            yc = band_top
            # true-size units never lengthen with the stretch (user 2026-11-20: tanks at their calculated size): the DAF,
            # MBR tanks, screener channel, nested corner tanks and a sump with the DAF standing in it keep size and
            # place; the gap the stretch opens beside them is a platform slab. The nested units of such a sump stay too.
            rigid_ = {"mbr", "bw", "rorej", "daf", "screener", "dt", "lft"}
            daf_nest = any(v["key"] == "daf" and v.get("nested") == "lift" for v in plan["units"])
            if daf_nest:
                rigid_.add("lift")
            lr_ = (g("lift") or {}).get("rects", [None])[0] if (daf_nest and g("lift")) else None
            stay_v = {"screener", "daf"} if (lr_ and lr_["y"] < yc - e < lr_["y"] + lr_["h"]) else set()
            stay_h = {"screener", "daf"} if (lr_ and lr_["x"] < X - e < lr_["x"] + lr_["w"]) else set()
            gaps_s = []

            def grow(d, key=""):
                if dw > 1e-3:
                    if under:                            # wall left of the pump strip: the room and all right of it
                        if d["x"] >= X - e:              # move, the tanks above the sludge row lengthen, the row
                            d["x"] = round(d["x"] + dw, 3)   # itself (thickener / press) stays
                        elif d["x"] + d["w"] >= X - t - e and d["y"] >= band_top - e:
                            if key in ("mbr", "bw", "rorej"):   # true-size tanks against the wall move with it
                                d["x"] = round(d["x"] + dw, 3)
                            elif key in rigid_:
                                gaps_s.append((d["x"] + d["w"] + t, d["y"], dw - t, d["h"]))
                            else:
                                d["w"] = round(d["w"] + dw, 3)
                                n_ = d.get("notches") or {}   # corner notches (tanks set into it) stay their size
                    else:
                        if d["x"] >= X - e:
                            if key not in stay_h:
                                d["x"] = round(d["x"] + dw, 3)
                        elif d["x"] + d["w"] >= X - e:
                            if key in ("mbr", "bw", "rorej") and d["x"] + d["w"] >= X - t - e:
                                d["x"] = round(d["x"] + dw, 3)   # corner tank: moves with its tank's notch
                            elif key in rigid_:
                                gaps_s.append((d["x"] + d["w"] + t, d["y"], dw - t, d["h"]))
                            else:
                                d["w"] = round(d["w"] + dw, 3)
                if dh > 1e-3:
                    if d["y"] >= yc - e:
                        if key not in stay_v:
                            d["y"] = round(d["y"] + dh, 3)
                    elif d["y"] + d["h"] >= yc - e:
                        if key in rigid_:
                            gaps_s.append((d["x"], d["y"] + d["h"] + t, d["w"], dh - t))
                        else:
                            d["h"] = round(d["h"] + dh, 3)
            x_before, w_before = r0["x"], r0["w"]
            for u in plan["units"]:
                for r in u.get("rects") or []:
                    lab = r.get("lab")
                    grow(r, u["key"])
                    if lab:
                        lb = dict(x=lab[0], y=lab[1], w=lab[2], h=lab[3])
                        grow(lb)
                        r["lab"] = [lb["x"], lb["y"], lb["w"], lb["h"]]
            if under and dw > 1e-3:                      # the store takes the stretched length in its own place
                r0["x"], r0["w"] = round(x_before, 3), round(w_before + dw, 3)
            for ov in overlays:
                if all(k in ov for k in ("x", "y", "w", "h")):
                    if under and dw > 1e-3 and ov["x"] >= X - t - e:   # pump room slab: moves with the room
                        ov["x"] = round(ov["x"] + dw, 3)
                        if dh > 1e-3:
                            if ov["y"] >= yc - e:
                                ov["y"] = round(ov["y"] + dh, 3)
                            elif ov["y"] + ov["h"] >= yc - e:
                                ov["h"] = round(ov["h"] + dh, 3)
                    else:
                        grow(ov)
            for gx_, gy_, gw_, gh_ in gaps_s:            # beside the true-size units: platform slab
                if gw_ >= 0.15 and gh_ >= 0.15:
                    overlays.append(dict(kind="slab", name="Platform slab", x=round(gx_, 3), y=round(gy_, 3),
                                         w=round(gw_, 3), h=round(gh_, 3)))
            Wb, Hb = Wb + dw, Hb + dh
            for u in plan["units"]:                       # sizes written back after the stretch
                if u.get("rects") and u["key"] not in ("mbr", "svc"):
                    u["L"], u["W"] = u["rects"][0]["w"], u["rects"][0]["h"]
                if u["kind"] in ("tank", "hopper") and u.get("H") and u.get("rects") and u["key"] not in ("mbr",):
                    a_ = sum(q["w"] * q["h"] for q in u["rects"])
                    if a_ > float(u["area"]) * float(u.get("qty") or 1) * 1.02:
                        annotate(u, f"lengthened with the block for the chemical bulk storage ({a_:.1f} m2)")
            plan["block"] = dict(plan["block"], W=round(Wb, 2), H=round(Hb + 2 * t, 2))
    # client's area: fit check with the MEE strip beside the block and a round clarifier below it (2 m gap + its
    # outer dia + 1 m, as the sheet draws it)
    cl_o = plan.get("clarifier")
    below_ = max(0.0, 2.0 + float(cl_o["D"]) + 2 * float(cl_o.get("wall") or 0.3) + 1.0 - SITE_PAD) if cl_o else 0.0
    _site_check(plan, float(plan["block"]["W"]) + (2.0 + 7.0 if any(u["key"] == "mee" for u in plan["units"]) else 0.0) + 2 * SITE_PAD,
                float(plan["block"]["H"]) + 2 * SITE_PAD + below_, below=below_)
    trim_tanks(plan, t, annotate)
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
    if site and not (_f(site.get("L")) and _f(site.get("W"))):     # the compact block needs both sides of the space
        site = None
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
            size_ = (f"dia {float(u['D']):.2f}" if (u["key"] == "clar" and u.get("D")) else
                     f"{u['rects'][k]['w']:.2f} x {u['rects'][k]['h']:.2f}")
            rows.append((sno, rect_name(u, k) if u["key"] in ("bio", "mbr") else u["name"],
                        f"{vol:.0f} m3" if vol else "-", size_, f"{u['H']:.1f}" if u.get("H") else "-"))
    cl = plan.get("clarifier")
    if cl:                                          # round clarifier outside the block: the next number
        nums = [int(m.group(1)) for m in (re.match(r"(\d+)", str(r_[0])) for r_ in rows) if m]
        cl["sno"] = "%02d" % ((max(nums) if nums else 0) + 1)
        rows.append((cl["sno"], "Circular Clarifier", f"{cl['vol']:.0f} m3", f"dia {cl['D']:.2f}", f"{cl['H']:.1f}"))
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
                + (("; client area (L x W) %s m - %s." % (" x ".join(f"{float(v):.1f}" if v else "auto" for v in (site.get("L"), site.get("W"))),
                                                          site.get("msg", ""))) if site else "."))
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
        _name_given = name
        name = name or f"{pid}-100A-REV{cgs.rev_no(plan)}"
        # equipment=no: save under a different file so the full drawing is never overwritten (user 2026-12-03)
        _eq_on = str((plan.get("options") or {}).get("equipment", "yes")).lower() not in ("0", "no", "false", "off")
        if not _eq_on and not _name_given:
            name = name + "-LAYOUT"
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
        if site and site.get("draw_L"):                                # client's area (red dash-dot), free space marked
            sx0_, sy0_ = site.get("x0", -WALK), site.get("y0", -WALK)
            site = dict(site, L=site["draw_L"], W=site["draw_W"])
            for f_ in site.get("free") or []:
                rect(f_["x"], f_["y"], f_["w"], f_["h"], "BORDER")
                label(f_["x"] + f_["w"] / 2, f_["y"] + f_["h"] / 2, f"FREE SPACE {f_['w']:.1f} x {f_['h']:.1f} m", 0.35 * s, "BORDER", 3)
            sb = rect(sx0_, sy0_, site["L"], site["W"], "BORDER")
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
            label(sx0_ + site["L"] / 2, sy0_ + site["W"] + 0.8 * s,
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
