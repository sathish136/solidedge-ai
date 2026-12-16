"""Plant-area P&ID sheet (pretreatment, MBR, DAF, degasser, UF, QF ...) in the WTT-0871 standard.

    res = draw_area(area, out_dir, ctx, log, live)

area  = pid_systems.proposal_areas(...)[i] after pid_wizard.apply_rows (items carry tag / scope / MOC)
ctx   = dict(tb=title-block dict, sheet='01 of 04', prev_area, next_area, flow (m3/day))

Layout (process area x 8..420, y 90..357):
  units (tanks / equipment) in one or two rows, process order left -> right (row 2 continues below);
  pumped transfer lane above each row, outlet lane, air lane fed from the blower bank (top right);
  dosing sets top left.  Pumps, valves and instruments are WTT library symbols with area-series tags.
"""
import math
import os
import re

from pid_std import Sheet, fmt, SCOPE_COLOR, BAR_SCREEN, suction_room

X_L, X_R = 54.0, 404.0                 # unit band (left of it: inlet text; right: outlet connector)
MAX_SET = 8                            # surface pumps drawn per set (the wizard quantity, was capped at 3)
SLUDGE = ("THICKENER", "SCREW PRESS", "BELT PRESS", "FILTER PRESS", "SLUDGE", "DECANTER")


def _short(name):
    n = name.replace(" SYSTEM", "").replace("HOLLOW FIBER MBR", "MBR").strip()
    return n.title().replace("Mbr", "MBR").replace("Lps", "LPS").replace("Do ", "DO ").replace("Srs", "SRS").replace("Daf", "DAF")


def _kind(s):
    if s.get("ref"):                                      # outline of a unit drawn on its own sheet (DAF on pretreatment)
        return "ref"
    if s.get("unit_kind"):                                # added in the wizard (screen / ct / degas / press)
        return s["unit_kind"]
    n = s["name"]
    eq = s.get("equip", {})
    if "SCREENER" in n or eq.get("screen"):
        return "screen"
    if "COOLING TOWER" in n:
        return "ct"
    if "DEGASSER" in n:
        return "degas"
    if any(k in n for k in ("SCREW PRESS", "BELT PRESS", "FILTER PRESS")):
        return "press"
    return "tank"


DN_STD = (15, 20, 25, 32, 40, 50, 65, 80, 100, 125, 150, 200, 250, 300, 350, 400, 450, 500, 600)


def dn_for(q_m3h, v_max=2.5):
    """smallest standard DN with the velocity <= v_max m/s (WTT-0774-100: 125 -> DN150, 250 -> DN200, 83.33 -> DN125)"""
    if not q_m3h:
        return None
    for d in DN_STD:
        if q_m3h / 3600.0 / (math.pi * (d / 1000.0) ** 2 / 4) <= v_max:
            return d
    return DN_STD[-1]


def _q(ps):
    """flow of one pump of a set from its capacity text ('125 m3/hr @ 1.5 bar')"""
    m = re.search(r"(\d+(?:\.\d+)?)\s*m3\s*/\s*h", str(ps.get("model") or ""), re.I)
    return float(m.group(1)) if m else 0.0


def _start(tag, default):
    m = re.search(r"-(\d+)", tag or "")
    return int(m.group(1)) if m else default


def _dn(s, kinds, default="DN50", words=None):
    """line size: the largest DN of the given valve kinds in the system BOM (optionally only valves whose
    BOM parent mentions one of `words`, e.g. the pump set name)"""
    best = 0
    for (t, parent), v in s.get("dn", {}).items():
        if t not in kinds:
            continue
        if words and not any(w in (parent or "") for w in words):
            continue
        m = re.search(r"\d+", v)
        if m:
            best = max(best, int(m.group()))
    if not best and words:
        return _dn(s, kinds, default)
    return f"DN{best}" if best else default


def _dest(desc, nxt):
    """where a pump set discharges to"""
    d = desc.upper()
    if "RECIRC" in d:
        return "TO BIO / DT TANK"
    if "B/W" in d or "BACK" in d:
        return "TO MBR (BACKWASH)"
    if "DRAIN" in d:
        return "TO DRAIN / EQ TANK"
    if "DEWATER" in d or "SLUDGE" in d:
        return "TO SCREW PRESS"
    if "BUBBLE" in d:
        return "TO DAF (AIR SATURATION)"
    if "CIP" in d:
        return "TO CIP"
    return f"TO {nxt}" if nxt else "TO NEXT STAGE"


def _svc(desc, sludge=False):
    """service (line colour) of a pump set's lines"""
    d = desc.upper()
    if "CIP" in d:
        return "cip"
    if "PERMEATE" in d or "B/W" in d or "BACKWASH" in d:
        return "permeate"
    if sludge or "SLUDGE" in d or "DEWATER" in d or re.search(r"\b(RAS|SRS)\b", d):
        return "sludge"
    return "feed"


def _main_set(sets):
    for key in ("PERMEATE", "TRANSFER", "FEED", "OUTLET", "SURFACE", "SURFACEMOUNT"):
        for p in sets:
            if key in p["desc"].upper():
                return p
    return sets[-1] if sets else None


def draw_area(area, out_dir, ctx, log=None, live=True):
    say = log or (lambda m: None)
    code = area["code"]
    tb = ctx.get("tb") or {}
    proj = tb.get("project") or ctx.get("project") or "WTT-XXXX"
    title = area["title"]
    dwgno = f"{proj}-{code}"
    S = Sheet(os.path.join(out_dir, f"{proj}-{code}-{title.replace(' ', '_')}.dwg"), base=code + 1, log=say, live=live)
    S.colour = (tb.get("colour") or "service") != "mono"
    units = [u for u in area["systems"]]
    # neutralization without a tank / pump of its own = acid dosing on the delivery of the unit before it (WTT-0774-100:
    # EQ pump common line -> EMFM, KGV, IDU (PTFE) with IQ + PBV, SM, pH)
    for i, u in enumerate(units):
        if i and "NEUTRALI" in u["name"] and not any(p["qty"] > 0 for p in u["pumps"].values()):
            prev = next((x for x in reversed(units[:i]) if not x.get("inline")), None)
            if prev is not None and _kind(prev) == "tank":
                u["inline"] = True
                prev["inline_nt"] = u
    units = [u for u in units if not u.get("inline")]
    flow_d = max([u.get("flow") or 0 for u in units] + [float(ctx.get("flow") or 0)])
    q_h = flow_d / 24.0 if flow_d else 0
    say(f"{title}: {', '.join(_short(u['name']) for u in units)}")
    tank_no = [code + 1]
    eq_no = [code + 1]

    # ------------------------------------------------------------------ widths and rows
    for u in units:
        u["k"] = _kind(u)
        u["sludge"] = any(k in u["name"] for k in SLUDGE) or "SRS" in u["name"].split() or "SLUDGE RECIRC" in u["name"]
        u["smp"] = [p for p in u["pumps"].values() if p["kind"] == "smp" and p["qty"] > 0]
        m_ = _main_set(u["smp"])
        if m_:                                             # the set that feeds the next stage is drawn last (rightmost)
            u["smp"] = [p for p in u["smp"] if p is not m_] + [m_]
        u["sub"] = [p for p in u["pumps"].values() if p["kind"] == "sub" and p["qty"] > 0]
        nsmp = sum(min(int(p["qty"]), MAX_SET) for p in u["smp"])
        base = {"screen": 26.0, "ct": 24.0, "degas": 26.0, "press": 32.0, "ref": 40.0}.get(u["k"], 34.0)
        if u["k"] == "tank" and (u.get("stacks") or u.get("diffusers", 0) > 80):
            base += 10
        if u["k"] == "tank":                               # every submersible pump drawn: the tank widens to hold them
            nsub_ = sum(int(p["qty"]) for p in u["sub"])
            nmix_ = int(u["equip"].get("mixer", 0) or 0)
            slots = sum(min(int(round(u["instr"].get(p, 0))), 3 if p == "LF" else 2) for p in ("LT", "LF", "pH", "DO")) \
                + (1 if nsub_ or nmix_ else 0)                         # instrument balloons + LHB at the right wall
            air = 12.0 if (u.get("diffusers") or u.get("aerate")) else 0.0   # air vent pipe drops
            base = max(base, 14.0 + 8.0 * nsub_ + 7.0 * min(nmix_, 3) + 5.2 * slots + air)
        u["tw"] = base
        u["pw"] = sum(min(int(p["qty"]), MAX_SET) * (23.0 + suction_room(p.get("valves"))) for p in u["smp"]) + (8.0 if nsmp else 0)
        if u.get("inline_nt"):                             # room for EMFM, KGV, IDU, SM, pH on the delivery line
            u["pw"] += 52.0
        u["w"] = u["tw"] + u["pw"]
    # a cooling tower stands on the unit after it (WTT-0774-100: CT on the DAF, CT on the denitrification tank)
    for a, b in zip(units, units[1:]):
        if a["k"] == "ct" and b["k"] in ("tank", "ref"):
            a["mount"] = b
            a["w"] = 0.0
            b["tw"] = max(b["tw"], 30.0)
            b["w"] = b["tw"] + b["pw"]
    gap = 9.0
    avail = X_R - X_L
    total = sum(u["w"] for u in units) + gap * (len(units) - 1)
    rows = [units]
    if total > avail and len(units) > 1:
        half, acc, cut = total / 2, 0, 1
        for i, u in enumerate(units):
            acc += u["w"] + gap
            if acc >= half:
                cut = max(1, min(i + 1, len(units) - 1))
                break
        if units[cut - 1].get("mount"):                   # a cooling tower stays with the unit it stands on
            cut = cut - 1 if cut > 1 else cut + 1
        rows = [units[:cut], units[cut:]]
    fill = min(avail / (sum(u["w"] for u in r) + gap * (len(r) - 1)) for r in rows)
    k = min(1.0, fill)
    pitch = 23.0 * max(k, 0.78)
    if len(rows) == 1:
        geo = [dict(yb=140.0, ht=72.0 if fill > 1.5 else 66.0)]
        if fill > 1.0:                                     # few units: bigger tanks rather than an empty sheet
            grow = min(1.9, 1 + (fill - 1) * 0.6)
            for u in units:
                u["tw"] *= grow
    else:
        geo = [dict(yb=212.0, ht=44.0), dict(yb=112.0, ht=44.0)]
    for g in geo:
        g["top"] = g["yb"] + g["ht"]
        g["lane"] = g["top"] + 17.0
        g["out"] = g["lane"] + 5.5
        g["air"] = g["lane"] + 11.0
    for ri, r in enumerate(rows):
        x = X_L
        for j, u in enumerate(r):
            u["row"] = ri
            if u.get("mount"):                             # placed on its unit below
                continue
            u["tw"] *= max(k, 0.7)
            u["pw"] = sum(min(int(p["qty"]), MAX_SET) for p in u["smp"]) * pitch + (6.0 if u["smp"] else 0) \
                + (52.0 * max(k, 0.8) if u.get("inline_nt") else 0)
            u["x0"] = x
            u["x1"] = x + u["tw"]
            nxt_u = r[j + 1] if j + 1 < len(r) else None
            # the bar / rotary screener stands in the sump's inlet channel: no gap to the sump
            x += u["tw"] + u["pw"] + (0.0 if u["k"] == "screen" and nxt_u is not None else gap * k)
        for u in r:
            if u.get("mount"):
                m = u["mount"]
                u["x0"] = m["x0"] + 3.0
                u["x1"] = u["x0"] + min(m["tw"] * 0.55, 20.0)

    # ------------------------------------------------------------------ units
    equipment, tanks = [], []
    for u in units:
        g = geo[u["row"]]
        yb, top, lane = g["yb"], g["top"], g["lane"]
        x0, x1 = u["x0"], u["x1"]
        label = _short(u["name"])
        tscope = u.get("tank_scope") or "wtt"
        u["in"] = None
        S.service = u["svc"] = "sludge" if u["sludge"] else "feed"
        if u["k"] == "tank":
            ttag = u.get("tank_tag") or f"T-{tank_no[0]}"
            tank_no[0] += 1
            if u.get("tank_name"):
                label = _short(u["tank_name"])
            nm = label + ("" if any(w in label.lower() for w in ("tank", "sump", "pit")) else " Tank")
            cap = (u.get("tank_cap") or "").strip()                  # system data sheet: capacity, dimensions
            S.tank(x0, yb, x1, top, nm + (f"\\P({cap})" if cap else ""), ttag, rcc=True, scope=tscope)
            tanks.append((ttag.replace("-", " "), nm.upper() + "-RCC" + (f" ({cap.upper()})" if cap else ""), "01"))
            u["in"] = (x0 + 4.0, top)
            # MBR stacks
            if u.get("stacks"):
                n = int(min(u["stacks"], 6))
                sw = min(6.0, (u["tw"] - 8) / max(n, 1) - 1.2)
                for j in range(n):
                    cx = x0 + 4 + j * (sw + 1.2)
                    S.rect(cx, yb + 7, cx + sw, yb + 7 + (top - yb) * 0.45, "P-EQUIP")
                    for m in range(1, 4):
                        S.ln(cx + m * sw / 4, yb + 8, cx + m * sw / 4, yb + 6 + (top - yb) * 0.45, "P-EQUIP", 8)
                S.tx((x0 + x1) / 2, yb + 9 + (top - yb) * 0.45, f"MBR STACK x {int(u['stacks'])}", 1.0, "bc")
            # diffusers
            if u.get("diffusers") or u.get("aerate"):        # aerate: a blower added on this tank in the wizard
                S.blk("Diffuser Elevation View", (x0 + x1) / 2, yb + 4.2, x1 - x0 - 6, fit="w")
                S.tx((x0 + x1) / 2, yb + 8.6, "FINE BUBBLE DIFFUSER", 0.95, "mc")
                if u.get("diffusers"):
                    S.tx((x0 + x1) / 2, yb + 7.2, f"QTY : {int(round(u['diffusers']))} no's", 0.95, "mc")
                u["aer"] = True
            # submersible pumps + risers
            risers = []
            nsub = sum(int(p["qty"]) for p in u["sub"])
            sp = min(8.0, (x1 - x0 - 12.0) / max(nsub, 1))          # pump spacing: all of them fit in the tank
            for ps in u["sub"]:
                n = int(ps["qty"])
                st = _start(ps.get("tag"), code + 1)
                for j in range(n):
                    px = x0 + 6.0 + len(risers) * sp
                    if px > x1 - 5:
                        break
                    nz = S.pump(px, yb + 6.5, f"SBP-{st + j}", "sub", ps.get("scope"), size=9.0)
                    risers.append((px, nz["discharge"][1], ps.get("scope"), ps.get("valves"), _q(ps), j >= int(ps.get("duty") or n)))
                equipment.append((ps.get("tag") or f"SBP-{st}", f"SUBMERSIBLE PUMP", ps.get("moc") or "CI/CI", f"{n:02d}",
                                  ps.get("model") or (f"{fmt(q_h)} m3/hr" if q_h else "")))
            if risers:
                vk = "gv" if u["valves"].get("GV") else ("kgv" if u["valves"].get("KGV") else "bfv")
                dn = _dn(u, ("NRV", "GV", "KGV", "BFV"))
                for j, (px, yd, sc, vs, qp, sb) in enumerate(risers):
                    S.pl([(px, yd), (px, lane)], scope=sc)
                    side = "r" if j == len(risers) - 1 else "l"
                    dn_p = f"DN{dn_for(qp)}" if qp else dn
                    if qp:                                 # WTT-0774-100: size and flow along every riser
                        S.label(px + 1.9, (yd + top) / 2 + 2.0, f"{dn_p}-SCH05-SS316L", qp, vertical=True)
                    if vs is not None:                    # the user's pick, in flow order up the riser
                        S.line_items(px, top + 1.0, lane - 1.5, vs.get("delivery"), side=side, dn=f"{dn_p}, PN10, CI+NBR")
                        S.arrow(px, lane, "u", 1.2)
                        continue
                    # WTT-0774-100: a submersible pump delivery carries the NRV only (no BFV)
                    S.valve("nrv", px, top + 6.0, vertical=True, tag="auto", side=side, dn=f"{dn_p}, PN10, CI+NBR")
                    S.arrow(px, lane, "u", 1.2)
                if len(risers) > 1:
                    S.pl([(risers[0][0], lane), (risers[-1][0], lane)])
                u["out"] = ("lane", risers[-1][0], lane)
                lq = sum(r_[4] for r_ in risers if not r_[5])  # duty pumps into the common delivery
                u["lq"] = lq or None
                u["ldn"] = f"DN{dn_for(lq)}" if lq else dn
            else:
                u["out"] = ("wall", x1, top - 5.0)
            # flow mixers (denitrification / anoxic tank): motor + propeller near the floor, FM tags
            nmix = int(u["equip"].get("mixer", 0) or 0)
            mx_end = x0 + 6.0 + len(risers) * sp
            for j in range(min(nmix, 3)):
                mx = mx_end + 2.0 + j * 7.0
                if mx > x1 - 6:
                    break
                my = yb + 7.0
                S.rect(mx - 2.4, my - 1.1, mx + 1.2, my + 1.1, "P-EQUIP")          # motor
                S.pl([(mx + 1.2, my), (mx + 2.4, my)], "P-EQUIP")
                S.pl([(mx + 2.4, my - 1.8), (mx + 3.2, my), (mx + 2.4, my + 1.8)], "P-EQUIP", closed=True)   # propeller
                S.ln(mx - 0.6, my + 1.1, mx - 0.6, top - 1.0, "P-EQUIP")            # guide rail / lifting chain
                S.tx(mx, my - 2.6, f"FM-{code + 1 + j}", 1.05, "tc")
            if nmix:
                equipment.append((f"FM-{code + 1}" + (f" to {code + nmix}" if nmix > 1 else ""), "FLOW MIXER",
                                  (u.get("mocs") or {}).get("mixer") or "CI/CI", f"{nmix:02d}", (u.get("models") or {}).get("mixer", "")))
                mx_end += 2.0 + min(nmix, 3) * 7.0
            # lifting hoist base over every sump with submersible pumps / mixers (WTT-0774-100: LHB 101..)
            u["lzone"] = mx_end + 2.0
            xi = x1 - 3.0
            if risers or nmix:                              # at the right wall, the instruments move one place left
                S.tag_at("LHB", xi, top, xi, top + 5.3, d=3.6)
                xi -= 5.2
            # instruments into the tank
            inst = [p for p in ("LT", "LF", "pH", "DO") for _ in range(min(int(round(u["instr"].get(p, 0))), 3 if p == "LF" else 2))]
            lf_lv = list(u.get("lf_levels") or [])         # float switching levels: the leader ends at that level
            for p in inst:
                yy = (top - 8.0) if p in ("LT", "LF") else (yb + 18.0)
                if p == "LF" and lf_lv:
                    lv = lf_lv.pop(0)
                    yy = {"HIGH": top - 6.0, "MID": (top + yb) / 2, "LOW": yb + 6.0}.get(lv, yy)
                    S.tx(xi + 0.7, yy, lv, 0.9, "ml")
                S.ln(xi, yy, xi, top + 3.0, "P-INSTR")
                S.tag_at(p, xi, top + 3.0, xi, top + 5.3 + 0.0)
                xi -= 5.2
                if xi < x0 + 3 + sp * len(risers):
                    break
            u["rzone"] = xi + 2.6
            if "DAF" in u["name"] or "DISSOLVED" in u["name"]:
                S.blk("Clipboard23498", (x0 + x1) / 2, top - 9.0, (x1 - x0) * 0.8, fit="w", layer="P-EQUIP")
                S.tx((x0 + x1) / 2, top - 15.5, "DAF MECHANISM", 1.0, "mc")
            if "CIRCULAR" in u["name"]:
                # WTT-0774-100 circular clarifier: sloped floor to the centre sludge pit, bridge with the mechanism
                cxm = (x0 + x1) / 2
                S.pl([(x0 + 1.6, yb + 9.0), (cxm - 3.0, yb + 3.0), (cxm - 3.0, yb + 1.6)], "P-TANK")
                S.pl([(x1 - 1.6, yb + 9.0), (cxm + 3.0, yb + 3.0), (cxm + 3.0, yb + 1.6)], "P-TANK")
                S.rect(x0 + 1.0, top + 0.6, x1 - 1.0, top + 2.6, "P-EQUIP", 5)                   # bridge
                for t_ in range(1, 6):
                    xx_ = x0 + 1.0 + t_ * (x1 - x0 - 2.0) / 6
                    S.ln(xx_, top + 0.6, xx_, top + 2.6, "P-EQUIP", 5)
                S.rect(cxm - 1.6, top - 1.0, cxm + 1.6, top + 0.6, "P-EQUIP", 5)                  # centre drive
                S.pl([(cxm, top - 1.0), (cxm, yb + 4.0)], "P-EQUIP", color=5)                     # drive shaft
                S.pl([(cxm, yb + 4.5), (x0 + 3.0, yb + 8.8)], "P-EQUIP", color=5)                 # scraper arms
                S.pl([(cxm, yb + 4.5), (x1 - 3.0, yb + 8.8)], "P-EQUIP", color=5)
                S.boxed(cxm + 5.0, top + 4.6, f"E-{eq_no[0]}", 1.1, bold=False)
                equipment.append((f"E-{eq_no[0]}", "CLARIFIER MECHANISM", (u.get("mocs") or {}).get("clarmech") or "-", "01",
                                  (u.get("models") or {}).get("clarmech", "")))
                eq_no[0] += 1
                dia = (u.get("models") or {}).get("clarmech") or ""
                if dia:
                    S.tx(cxm, yb - 4.6, f"Dia - {dia}", 1.6, "tc")
            elif any(w in u["name"] for w in ("LAMELLA", "SETTLER", "CLARIFIER")) and not any(w in u["name"] for w in ("FEED", "PERMEATE")):
                S.blk("lamella", (x0 + x1) / 2, (yb + top) / 2, (x1 - x0) * 0.7, fit="w", layer="P-EQUIP")
            # surface pump sets beside the tank
            sx = x1
            main_ps = _main_set(u["smp"])
            for ps in u["smp"]:
                n = int(ps["qty"])
                nd = min(n, MAX_SET)
                st = _start(ps.get("tag"), code + 1)
                S.service = _svc(ps["desc"], u["sludge"])
                duty = int(ps.get("duty") or max(1, math.ceil(n / 2)))
                ysu = yb + 4.0
                S.flange(sx + 1.6, ysu)
                ds = f"DN{dn_for(_q(ps))}" if _q(ps) else _dn(u, ("BFV", "NRV", "PBFV"), "DN65", words=ps["desc"].split()[:2])
                r = S.pump_set(sx, ysu, nd, min(duty, nd), "SMP", st, ds, ds, lane, pitch=pitch, scope=ps.get("scope"),
                               gauge=bool(u["instr"].get("PI")), valves=ps.get("valves"))
                S.tx(sx + 3, ysu - 3.2, f"{ps['desc'].title()} ({n} nos)", 0.95, "ml")
                equipment.append((ps.get("tag") or f"SMP-{st}", ps["desc"], ps.get("moc") or "CI/SS316", f"{n:02d}", ps.get("model") or ""))
                if ps is main_ps:
                    u["out"] = ("lane", r["x1"], lane)
                    u["lq"] = _q(ps) * duty or None
                    u["ldn"] = f"DN{dn_for(u['lq'])}" if u["lq"] else ds
                    u["svc"] = S.service
                else:                                     # own destination: short rise into an up-pointing connector
                    xc = (r["x0"] + r["x1"]) / 2 if nd > 1 else r["x1"]
                    S.pl([(xc, lane), (xc, lane + 4.0)], scope=ps.get("scope"))
                    S.connector(xc, lane + 4.0, _dest(ps["desc"], ctx.get("next_area")), "u", 1.1)
                sx = r["right"] + 2
        elif u["k"] == "ref":
            # outline only, greyed, with the reference note (the unit is detailed on its own sheet)
            S.pl([(x0, top), (x0, yb), (x1, yb), (x1, top)], "P-TANK", color=8, ltype="DASHED", ltscale=0.4)
            S.pl([(x0 - 1.5, yb - 1.5), (x1 + 1.5, yb - 1.5), (x1 + 1.5, top + 1.0), (x0 - 1.5, top + 1.0)], "P-TEXT",
                 closed=True, color=5, ltype="DASHED", ltscale=0.6)
            S.tx((x0 + x1) / 2, (yb + top) / 2, label.upper().replace(" (DISSOLVED AIR FLOTATION)", ""), 2.2, "mc", color=8)
            S.tx((x0 + x1) / 2, yb - 4.0, u.get("ref_note") or "REFER P&ID", 1.8, "mc", color=5)
            u["in"] = (x0 + 4.0, top)
            u["out"] = ("wall", x1, top - 5.0)
        elif u.get("mount"):
            # cooling tower standing on the next unit (WTT-0774-100): fed from above, drops into the unit below
            m = u["mount"]
            mg = geo[m["row"]]
            n_eq = int(u["equip"].get("ct", 1) or 1)
            etag = u.get("unit_tag") or f"E-{eq_no[0]}"
            eq_no[0] += 1
            cw = min(9.0, (x1 - x0) / max(n_eq, 1))
            bbs = []
            for j in range(max(1, min(n_eq, 3))):
                r = S.equipment_blk("cooling tower", x0 + cw * (j + 0.5), mg["top"] + 6.6, 12.0, tag=etag,
                                    color=SCOPE_COLOR.get(u.get("unit_scope") or "wtt", 7), fit="h")
                bbs.append(r[1] if r else (x0 + cw * j, mg["top"] + 0.6, x0 + cw * (j + 1), mg["top"] + 12.6))
            bb = (min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs))
            u["bb"] = bb
            S.boxed(bb[2] + 1.5 + S.text_w(etag, 1.1) / 2, (bb[1] + bb[3]) / 2, etag, 1.1, bold=False)
            label = _short(u.get("unit_name") or u["name"])
            umoc = u.get("unit_moc") or (u.get("mocs") or {}).get("ct") or "-"
            equipment.append((etag, label.upper(), umoc, f"{n_eq:02d}", (u.get("models") or {}).get("ct", "")))
            cxm = (bb[0] + bb[2]) / 2
            u["in"] = (cxm, bb[3])
            u["out"] = ("mount", cxm, bb[1])
        else:
            blk = {"screen": "SCREENER", "ct": "cooling tower", "degas": "degassor tower", "press": "SCREW PRESS"}[u["k"]]
            if u["k"] == "screen" and "BAR SCREEN" in f"{u.get('unit_name') or ''} {u.get('name') or ''}".upper():
                blk = BAR_SCREEN              # drawn into the sheet, the library has only the rotary one
            cx = (x0 + x1) / 2
            if u["k"] == "screen":                         # in the sump's inlet channel: against the sump wall
                cx = x1 - min(u["tw"] - 2, top - yb - 6) * 0.4
            etag = u.get("unit_tag") or f"E-{eq_no[0]}"
            eq_no[0] += 1
            if u.get("unit_name"):
                label = _short(u["unit_name"])
            r = S.equipment_blk(blk, cx, yb + (top - yb) * 0.45, min(u["tw"] - 2, top - yb - 6), tag=etag,
                                color=SCOPE_COLOR.get(u.get("unit_scope") or "wtt", 7))
            bb = r[1] if r else (x0, yb, x1, top)
            u["bb"] = bb
            S.boxed(cx, bb[1] - 2.6, etag, 1.15, bold=False)
            cap = re.search(r"([\d.]+)\s*m3/h", str((u.get("models") or {}).get(u["k"], "")), re.I)
            S.mt(cx, bb[1] - 4.6, max(u["tw"] + 8, 24), label + (f"\\P({cap.group(1)} m\\U+00B3/hr)" if cap else ""), 1.6, 2)
            n_eq = int(u["equip"].get(u["k"], 1) or 1)
            umoc = u.get("unit_moc") or (u.get("mocs") or {}).get(u["k"]) or ("SS304" if u["k"] in ("degas", "press") else "-")
            equipment.append((etag, label.upper(), umoc, f"{n_eq:02d}",
                              (u.get("models") or {}).get(u["k"], "")))
            u["in"] = (bb[0], (bb[1] + bb[3]) / 2)
            u["out"] = ("side", bb[2], (bb[1] + bb[3]) / 2)
            if u["k"] == "degas":                         # the tower block carries its own blower (legend: WITH BLOWER)
                hb = bb[3] - bb[1]
                for b in [b for b in u["blowers"].values() if b["qty"] > 0]:
                    n = int(b["qty"])
                    st = _start(b.get("tag"), code + 1)
                    S.boxed(bb[2] + 6.0, bb[1] + 0.27 * hb, b.get("tag") or f"AB-{st}", 1.1, bold=False)
                    equipment.append((b.get("tag") or f"AB-{st}", b["desc"].replace("AIRBLOWER", "AIR BLOWER"), b.get("moc") or "CI",
                                      f"{n:02d}", b.get("model") or "-"))
            for ps in u["pumps"].values():
                n = int(ps["qty"])
                st = _start(ps.get("tag"), code + 1)
                equipment.append((ps.get("tag") or f"SMP-{st}", ps["desc"], ps.get("moc") or "CI", f"{n:02d}", ps.get("model") or ""))
        # poly unit / IDU / static mixer listed with the unit
        if u["equip"].get("poly"):
            px_ = (x0 + x1) / 2
            py_ = (u["bb"][3] + 8.0) if u.get("bb") else top + 9.0
            S.blk("Clipboard28250", px_, py_, 8.0, layer="P-EQUIP")
            S.tx(px_ + 5.0, py_, f"E-{eq_no[0]} POLY UNIT", 0.95, "ml")
            equipment.append((f"E-{eq_no[0]}", "POLY UNIT", (u.get("mocs") or {}).get("poly") or "-", "01", (u.get("models") or {}).get("poly", "")))
            eq_no[0] += 1
        S.refresh()

    # ------------------------------------------------------------------ links between units
    main = [u for u in units if not u["sludge"]]
    sludge = [u for u in units if u["sludge"]]
    say(f"chain: {' > '.join(_short(u['name']) for u in main)}" + (f" | sludge: {', '.join(_short(u['name']) for u in sludge)}" if sludge else ""))

    def inline_items(a, x, y):
        """EMFM / IDU / static mixer / PI on the outgoing lane of unit a, starting at x (going right)"""
        nt = a.get("inline_nt")
        xs = max(x + 7.0, a["x1"] + 7.0) if nt else x + 7.0   # the dosing set stands clear of the tank's air drops
        if a["instr"].get("EMFM") or (nt and nt["instr"].get("EMFM")):
            rng = re.sub(r"\s*m3\s*/\s*h(r)?\s*$", "", a.get("emfm_range") or "", flags=re.I)   # data sheet range
            S.emfm(xs, y, rng or (f"0-{fmt(max(5, round(q_h * 1.3)))}" if q_h else None), a.get("ldn"))
            xs += 10.0
        if nt:
            # WTT-0774-100 neutralization on the common delivery: KGV, IDU (PTFE at the injection point) with the
            # dosing branch IQ + PBV from the acid line, then SS316L again, SM, pH sensor
            S.valve("kgv", xs, y, tag="auto", side="u")
            xs += 7.0
            S.flange(xs - 2.6, y)
            S.blk("Clipboard7834", xs, y + 1.2, 4.0)
            S.tag_at("IDU", xs, y + 3.2, xs, y + 7.4)
            S.flange(xs + 2.6, y)
            S.tx(xs, y - 1.4, "PTFE", 0.9, "tc", bold=True)
            yb_ = y - 13.0
            S.service = "dosing"
            S.pl([(xs, y - 2.4), (xs, yb_), (xs + 13.0, yb_)])
            S.tag_at("IQ", xs, y - 3.2, xs - 4.6, y - 3.4, d=3.4)
            S.valve("pbv", xs, y - 9.0, vertical=True, tag="auto", side="l", d=3.0)
            S.arrow(xs + 0.4, yb_, "l", 1.1)
            ds = next(iter(nt["dosing"].values()), None) if nt.get("dosing") else None
            chem = (ds or {}).get("chem") or "H2SO4"
            S.boxed(xs + 13.0 + S.text_w(chem, 1.2) / 2 + 1.0, yb_, chem, 1.2)
            if ds and ds.get("lph"):
                S.tx(xs + 6.5, yb_ + 0.8, f"Q={fmt(ds['lph'])}LPH", 0.9, "bc")
            S.tx(xs + 6.5, yb_ - 0.8, "DN15 PVDF - PN10", 0.85, "tc")
            if ds:
                n = int(ds.get("qty") or 1)
                equipment.append((ds.get("tag") or f"DP-{code + 1}", f"{chem} DOSING PUMP", ds.get("moc") or "PP", f"{n:02d}",
                                  f"{fmt(ds['lph'])} LPH" if ds.get("lph") else "-"))
            S.service = a.get("svc") or "feed"
            xs += 9.0
            S.tx(xs, y + 1.0, "SS316L", 0.85, "bc")
            xs += 4.0
            S.blk("Clipboard18720", xs, y, 4.6, rot=90, fit="w")
            S.tag_at("SM", xs, y - 1.6, xs, y - 6.6)
            xs += 8.0
            S.pl([(xs, y), (xs, y + 5.0), (xs + 3.5, y + 5.0)], "P-INSTR")
            S.valve("bv", xs, y + 2.6, vertical=True, tag="auto", side="l", d=2.2)
            S.tag_at("pH", xs + 3.5, y + 5.0, xs + 6.0, y + 5.0, d=3.8)
            S.tx(xs + 6.0, y + 8.0, "pH SENSOR", 0.9, "bc")
            xs += 12.0
            return xs
        if a["equip"].get("IDU"):
            S.blk("Clipboard7834", xs, y + 1.2, 4.0)
            S.tag_at("IDU", xs, y + 3.2, xs, y + 7.0)
            xs += 7.0
        if a["equip"].get("SM"):
            S.blk("Clipboard18720", xs, y, 4.6, rot=90, fit="w")
            S.tag_at("SM", xs, y + 1.6, xs, y + 6.6)
            xs += 7.0
        return xs

    # flow carried on: a gravity unit (overflow / DAF outline) passes on the flow of the pumps before it
    carry = None
    for u in main:
        if u.get("lq"):
            carry = u["lq"]
        elif carry:
            u["lq"], u["ldn"] = carry, f"DN{dn_for(carry)}"
    ln_n = [0]

    def lno(x, y):
        ln_n[0] += 1
        S.line_no(x, y, f"{code}-{ln_n[0]:02d}")

    def link(a, b, sludge_line=False):
        S.service = a.get("svc") or ("sludge" if sludge_line else "feed")
        ga, gb = geo[a["row"]], geo[b["row"]]
        kind, xo, yo = a["out"]
        xi, yi = b["in"]
        sc = (b.get("tank_scope") if b.get("tank_scope") == "longpipe" else None)
        code_ = f"{a.get('ldn') or 'DN50'}-SCH05-SS316L"
        qa = a.get("lq") or q_h
        if a["k"] == "screen" and b["k"] == "tank" and a["row"] == b["row"]:   # screener in the sump inlet channel
            S.pl([(xo, yo), (b["x0"] + 3.5, yo)], scope=sc)
            S.arrow(b["x0"] + 3.5, yo, "r", 1.3)
            return
        if a.get("mount"):                                # cooling tower -> the unit it stands on: straight down
            S.pl([(xo, yo), (xo, gb["top"] + 0.2)], scope=sc)
            S.arrow(xo, gb["top"] + 0.2, "d", 1.2)
            return
        if b.get("mount") and a["row"] == b["row"]:       # into the cooling tower from above
            if kind == "lane":
                xl = inline_items(a, xo, yo)
                S.pl([(xo, yo), (xi, yo), (xi, yi + 0.3)], scope=sc)
                if xi - xl > S.text_w(code_, 1.15) + 2:
                    S.label((xl + xi) / 2, yo, code_, qa)
                lno(xi - 6.0, yo + 3.2)
            else:
                S.pl([(xo, yo), (xo + 2.5, yo), (xo + 2.5, ga["lane"]), (xi, ga["lane"]), (xi, yi + 0.3)], scope=sc)
            S.arrow(xi, yi + 0.3, "d", 1.3)
            return
        if a["row"] == b["row"]:
            if kind == "lane":
                xl = inline_items(a, xo, yo)
                if b["k"] == "tank":
                    S.pl([(xo, yo), (xi, yo), (xi, yi + 0.4)], scope=sc)
                    S.arrow(xi, yi + 0.2, "d", 1.4)
                else:
                    S.pl([(xo, yo), (xi - 3, yo), (xi - 3, yi), (xi, yi)], scope=sc)
                    S.arrow(xi, yi, "r", 1.3)
                if xi - xl > S.text_w(code_, 1.15) + 2:
                    S.label((xl + xi) / 2, yo, code_, qa)
                lno(xi - 6.0, yo + 3.2)
            else:                                         # gravity overflow (tank wall) / side outlet (equipment)
                if b["k"] == "tank":
                    S.pl([(xo, yo), (xo + 2.5, yo), (xo + 2.5, ga["top"] + 3.0), (xi, ga["top"] + 3.0), (xi, yi + 0.4)], scope=sc)
                    S.arrow(xi, yi + 0.2, "d", 1.3)
                    if xi - xo > 14:
                        S.label((xo + xi) / 2 + 1.0, ga["top"] + 3.0, code_, qa)
                else:
                    xm = (xo + xi) / 2
                    S.pl([(xo, yo), (xm, yo), (xm, yi), (xi, yi)], scope=sc)
                    S.arrow(xi, yi, "r", 1.3)
        else:                                             # row 1 -> row 2: down the right edge, back along the return lane
            yr = (geo[0]["yb"] + geo[1]["air"]) / 2 + 2
            xe = 410.0
            if kind == "lane":
                xl = inline_items(a, xo, yo)
                S.pl([(xo, yo), (xe, yo), (xe, yr), (xi, yr), (xi, yi + 0.4)], scope=sc)
            else:
                S.pl([(xo, yo), (xo + 2.5, yo), (xo + 2.5, ga["out"]), (xe, ga["out"]), (xe, yr), (xi, yr), (xi, yi + 0.4)], scope=sc)
            S.arrow(xi, yi + 0.2, "d", 1.4)
            S.label((xi + xe) / 2, yr, code_, qa)
            lno(xe - 8.0, yr + 3.2)

    for a, b in zip(main, main[1:]):
        link(a, b)
    for a, b in zip(sludge, sludge[1:]):
        link(a, b, True)
    if sludge and main:
        S.service = "sludge"
        s0 = sludge[0]
        xi, yi = s0["in"]
        g = geo[s0["row"]]
        S.pl([(xi, g["out"] + 3), (xi, yi + 0.4)])
        S.arrow(xi, yi + 0.2, "d", 1.3)
        srs = "SRS" in s0["name"] or "RECIRC" in s0["name"]
        S.tx(xi + 1.2, g["out"] + 3.6, "SLUDGE FROM CLARIFIER" if srs else "EXCESS SLUDGE FROM BIO / MBR", 0.95, "bl")
        last = sludge[-1]
        if srs and last.get("out") and last["out"][0] == "lane":
            # WTT-0774-100: SRS pumps return the sludge (RAS) and send the excess to the dewatering sheet
            _, xo_, yo_ = last["out"]
            ys_ = yo_ + 4.0
            S.pl([(xo_, yo_), (xo_ + 4.0, yo_), (xo_ + 4.0, ys_)])
            S.connector(xo_ + 4.0, ys_, "TO DYNAMIC THICKENER", "u", 1.1)
            S.tx(xo_ + 6.4, ys_ + 1.0, "REFER DEWATERING P&ID", 1.0, "ml", rot=90, color=5)
            S.label(xo_ + 14.0, yo_, f"{last.get('ldn') or 'DN50'}-SCH05-SS316L", last.get("lq"))
            lno(xo_ + 9.0, yo_ + 3.2)
    S.refresh()

    # inlet
    prv, nxt = ctx.get("prev_area"), ctx.get("next_area")
    if main:
        S.service = "feed"
        f = main[0]
        g = geo[f["row"]]
        yy = g["top"] - 6.0 if f["k"] == "tank" else f["in"][1]
        xx = f["x0"] if f["k"] == "tank" else f["in"][0]
        S.pl([(12.0, yy), (xx - 0.2, yy)])
        S.arrow(xx - 0.2, yy, "r", 1.6)
        if prv:
            S.mt(12.0, yy + 9.0, 40, f"FROM\\P{prv}", 1.8, 1)
        else:
            S.mt(12.0, yy + 10.0, 40, f"EFFLUENT\\P({fmt(flow_d)} m\\U+00B3/day)" if flow_d else "EFFLUENT", 2.4, 1)
        # outlet
        l = main[-1]
        S.service = l.get("svc") or "feed"
        kind, xo, yo = l["out"]
        g = geo[l["row"]]
        tgt = f"TO {nxt}" if nxt else "TO NEXT STAGE"
        xe = 418.0 - S.text_w(tgt, 1.3) - 5.0
        # sludge units further right in this row use the same lane: the outlet climbs to the out lane before them
        xs = min((s["x0"] for s in sludge if s["row"] == l["row"] and s["x0"] > xo), default=None)
        if kind == "lane" and xs is not None:
            xl = inline_items(l, xo, yo)
            code_ = f"{l.get('ldn') or 'DN50'}-SCH05-SS316L"
            xt = max(xs - 4.0, xl + 2.0)
            S.pl([(xo, yo), (xt, yo), (xt, g["out"]), (xe, g["out"])])
            if xt - xl > S.text_w(code_, 1.15) + 2:
                S.label((xl + xt) / 2, yo, code_, l.get("lq") or q_h)
            else:                                         # near the connector, clear of the sludge line label below
                S.label(xe - S.text_w(code_, 1.15) / 2 - 6.0, g["out"], code_, l.get("lq") or q_h)
            S.connector(xe, g["out"], tgt)
        elif kind == "lane":
            xl = inline_items(l, xo, yo)
            S.pl([(xo, yo), (xe, yo)])
            S.label((xl + xe) / 2, yo, f"{l.get('ldn') or 'DN50'}-SCH05-SS316L", l.get("lq") or q_h)
            lno(xe - 8.0, yo + 3.2)
            S.connector(xe, yo, tgt)
        else:
            S.pl([(xo, yo), (xo + 2.5, yo), (xo + 2.5, g["out"]), (xe, g["out"])])
            S.connector(xe, g["out"], tgt)
    S.refresh()

    # ------------------------------------------------------------------ air blowers + air lanes
    bsets = [b for u in units if u["k"] != "degas" for b in u["blowers"].values() if b["qty"] > 0]
    aer = [u for u in units if u.get("aer")]
    if bsets and aer:
        say("air blowers and air header")
        S.service = "air"
        nb = sum(min(int(b["qty"]), 4) for b in bsets)
        bp = min(22.0, 120.0 / max(nb, 1))
        bx = 412.0 - bp / 2
        ycol = 303.0
        xs_b = []
        ab = code + 1
        qh_air = None
        for b in bsets:
            n = int(b["qty"])
            st = _start(b.get("tag"), ab)
            qb = _q(b)
            dnb = f"DN{dn_for(qb, 20.0)}" if qb else None          # air: up to 20 m/s (1877 m3/hr -> DN200)
            for j in range(min(n, 4)):
                sb_ = j >= int(b.get("duty") or max(1, n - 1)) and n > 1
                col = 8 if sb_ else SCOPE_COLOR.get(b.get("scope") or "wtt", 7)
                # WTT-0774-100 blower set: VFD box, blower, PRV, NRV, WTT / SUPPLIER break, BFV down to the header
                S.rect(bx - 3.0, 350.5, bx + 3.0, 354.5, "P-EQUIP", col)
                S.tx(bx, 352.5, "VFD", 1.1, "mc", color=col)
                S.ln(bx, 350.5, bx, 346.5, "P-INSTR")
                S.blk("Clipboard7270", bx, 340.0, min(11.0, bp * 0.6), layer="P-EQUIP", color=col)
                S.tx(bx - 6.5, 346.0, f"AB-{st + j}", 1.4, "mr", bold=True, color=col)
                S.pl([(bx, 334.0), (bx, ycol)])
                S.ln(bx, 331.0, bx - 3.2, 331.0, "P-PROCESS")                       # pressure relief valve
                S.circle(bx - 5.0, 331.0, 1.8, "P-INSTR", col)
                S.tx(bx - 5.0, 331.0, "PRV", 0.8, "mc", "P-INSTR", color=col)
                if b.get("valves") is not None:              # the user's pick, in flow order down to the air header
                    S.line_items(bx, 328.0, ycol + 2.0, b["valves"].get("delivery"), side="l" if j == 0 else "r")
                else:
                    S.valve("nrv", bx, 325.5, vertical=True, tag="auto", side="l")
                    S.flange(bx, 320.5, vertical=True)
                    S.tx(bx - 1.0, 319.3, "WTT", 0.85, "tr")
                    S.tx(bx + 1.0, 321.7, "SUPPLIER", 0.85, "bl", rot=90)
                    S.valve("bfv", bx, 313.5, vertical=True, tag="auto", side="r",
                            dn=f"{dnb}, PN10, CI\CI" if dnb else None)
                xs_b.append(bx)
                bx -= bp
            equipment.append((b.get("tag") or f"AB-{st}", b["desc"].replace("AIRBLOWER", "AIR BLOWER"), b.get("moc") or "CI", f"{n:02d}",
                              b.get("model") or "-"))
            ab = st + n
            qh_air = (qh_air or 0) + qb * int(b.get("duty") or max(1, n - 1)) if qb else qh_air
        S.pl([(min(xs_b), ycol), (max(xs_b), ycol)])
        S.gauge(min(xs_b) - 6.0, ycol, "PI", "0-2 bar", side="u", stem=5.0)
        S.gauge(min(xs_b) - 11.0, ycol, "PT", "0-2 bar", side="u", stem=5.0)
        if qh_air:
            S.label((min(xs_b) + max(xs_b)) / 2, ycol, f"DN{dn_for(qh_air, 20.0)}-SCH05-SS316L", qh_air)
        xm = min(xs_b) - 12.0                               # air main down to the rows
        rows_aer = sorted({u["row"] for u in aer})
        ylow = min(geo[r]["air"] for r in rows_aer)
        S.pl([(min(xs_b), ycol), (xm, ycol), (xm, ylow)])
        S.tx(xm - 1.0, ycol - 6.0, "AIR HEADER", 1.0, "mc", rot=90)
        for r in rows_aer:
            ya = geo[r]["air"]

            def drops(u):
                # air vent pipes into the diffuser grid (WTT-0774-100): in the free span between the pumps / hoist base
                # and the instruments; two when there is room
                zl, zr = u.get("lzone", u["x0"] + 4.0), min(u.get("rzone", u["x1"] - 4.0), u["x1"] - 4.0) - 3.0
                if zr - zl < 12.0:
                    return [max(min((zl + zr) / 2, u["x1"] - 3.0), u["x0"] + 3.0)]
                return [zl + (zr - zl) * 0.25, zl + (zr - zl) * 0.75]

            xd0 = min(min(drops(u)) for u in aer if u["row"] == r)
            S.pl([(xm, ya), (xd0, ya)])
            S.dot(xm, ya)
            for u in [u for u in aer if u["row"] == r]:
                for xd in drops(u):
                    S.pl([(xd, ya), (xd, geo[r]["yb"] + 5.0)])
                    S.dot(xd, ya)
                    S.valve("bv", xd, geo[r]["top"] + 6.0, vertical=True, tag="auto", side="l", d=2.6)
                    S.tx(xd + 1.8, geo[r]["top"] + 6.0, "DN25", 0.85, "mc", rot=90)
                    S.tx(xd - 1.3, (geo[r]["yb"] + geo[r]["top"]) / 2 + 2.0, "Air Vent Pipe", 1.0, "mc", rot=90, bold=True)
        S.refresh()

    # ------------------------------------------------------------------ dosing (top left)
    dsets = [(u, ds) for u in units for ds in u["dosing"].values() if ds["qty"] > 0]
    if dsets:
        say("dosing tanks and pumps")
        S.service = "dosing"
        xw = min(46.0, 230.0 / len(dsets))
        dp = code + 1
        for k_, (u, ds) in enumerate(dsets):
            x0 = 12.0 + k_ * xw
            tk = f"TK-DT-{code + k_ + 1}"
            col = SCOPE_COLOR.get(ds.get("scope") or "wtt", 7)
            r = S.blk("Clipboard12180", x0 + 6, 333.0, 18.0, fit="h", layer="P-EQUIP", color=col)
            if ds.get("agit"):
                S.blk("Clipboard19131", x0 + 6, 346.5, 6.0, layer="P-EQUIP")
            S.tx(x0 + 6, 320.6, tk, 1.0, "tc")
            S.tx(x0 + 6, 318.6, ds["chem"], 1.0, "tc", bold=True)
            yl = 309.0
            S.pl([(x0 + 6, 323.0), (x0 + 6, yl), (x0 + xw - 7, yl), (x0 + xw - 7, 296.0)])
            S.valve("bv", x0 + 10.5, yl, tag=None, d=2.4)
            S.valve("ys", x0 + 15.0, yl, tag=None, d=2.4)
            st = _start(ds.get("tag"), dp)
            n = int(ds["qty"])
            S.rect(x0 + 18.5, yl - 1.6, x0 + 23.5, yl + 1.6, "P-EQUIP", col)
            S.tx(x0 + 21.0, yl, "DP", 0.9, "mc", color=col)
            S.tx(x0 + 21.0, yl + 2.6, f"DP-{st}" + (f"/{st + n - 1}" if n > 1 else ""), 0.9, "bc")
            if ds.get("lph"):
                S.tx(x0 + 21.0, yl - 2.6, f"{fmt(ds['lph'])} LPH", 0.9, "tc")
            S.valve("nrv", x0 + xw - 7, 302.5, vertical=True, tag=None, d=2.6)
            S.arrow(x0 + xw - 7, 295.0, "d", 1.3)
            S.tx(x0 + xw - 5.6, 296.0, f"TO {_short(u['name']).upper()}", 0.95, "bl", rot=90)
            S.tx(x0 + xw - 8.6, 305.0, "6MM HOSE-PP", 0.8, "mc", rot=90)
            equipment.append((ds.get("tag") or f"DP-{st}", f"{ds['chem']} DOSING PUMP", ds.get("moc") or "PP", f"{n:02d}",
                              f"{fmt(ds['lph'])} LPH" if ds.get("lph") else "-"))
            tanks.append((tk.replace("-", " ", 1), f"{ds['chem']} DOSING TANK", "01"))
            dp = st + n
        S.refresh()

    # ------------------------------------------------------------------ tables, title, revisions
    rows = area.get("rows")
    if rows:                                              # wizard rows win: same tags / MOC / capacity as step 3
        equipment = [(r["tag"], r["desc"], r["moc"], f"{int(r['qty']):02d}", r["capacity"]) for r in rows
                     if r["group"] in ("pump", "blower", "dosing", "equip") and int(r.get("qty") or 0) > 0]
        tanks = [(r["tag"].replace("-", " "), r["desc"] + ("-RCC" if r["moc"] == "RCC" else ""), f"{int(r['qty']):02d}")
                 for r in rows if r["group"] == "tank" and int(r.get("qty") or 0) > 0] + [t for t in tanks if "DOSING" in t[1]]
    S.tables(equipment, tanks)
    S.title(tb, f"{title}({fmt(flow_d)} KLD)" if flow_d else title, dwgno, ctx.get("sheet", "01 of 01"))
    S.revisions(tb.get("notes"), tb.get("rev") or "00")
    say(f"saved {os.path.basename(S.dwg)}  ({len(S.T.items)} tags drawn)")
    res = S.finish(close=not live)
    res.update(code=code, title=title, drawing_no=dwgno)
    return res
