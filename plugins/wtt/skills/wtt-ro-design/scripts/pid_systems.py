"""System-wise P&ID set from a saved costing-tool proposal (WTT area numbering).

WTT issues one P&ID per system area, e.g. WTT-0871-100-PRETREATMENT, -300-RO SYSTEM, -500-CIP,
-700-RRO, -900-MBR, -1100-SF, -1200-UF, -1300-QF, -1400-DAF (design share
PROJECT(2026)\\AUTO VALVES FOR CHEMICAL DOSING LINES\\WTT-0871, WTT-1045 ...).  This module:

    areas = proposal_areas(p)                 # [{code, title, kind, systems:[{name, flow, items}]}]
    res   = draw_area(area, out_dir, ctx)     # one BricsCAD sheet per non-RO area
RO / RRO / NF areas are drawn by pid_sheet.py (series 301 / 701 / 801).

Items come from each system's costing BOM (`generatedOutput.systemResults[].data`): pumps with
quantity and model, blowers, dosing sets, valves, instruments, diffusers, equipment.
"""
import collections
import math
import os
import re

from pid_canvas import Canvas, fmt

AREAS = [  # (code, title, keywords in the costing system name) - first match wins
    (300, "RO SYSTEM", ("REVERSE OSMOSIS", "RO SYSTEM", "RAW WATER RO", "RAW_RO")),
    (700, "REJECT RO SYSTEM", ("REJECT RO", "RRO")),
    (800, "NF SYSTEM", ("NANO", "NF SYSTEM")),
    (500, "CIP SYSTEM", ("CIP",)),
    (900, "MBR SYSTEM", ("MBR",)),
    (1400, "DAF SYSTEM", ("DAF", "DISSOLVED AIR")),
    (1100, "SF SYSTEM", ("SOFTENER",)),
    (1200, "UF SYSTEM", ("ULTRA", "UF SYSTEM")),
    (1300, "QF SYSTEM", ("QUARTZ", "PRESSURE SAND", "MULTI GRADE", "MGF", "ACF", "CARBON FILTER")),
    (1500, "DEGASSER SYSTEM", ("DEGASSER",)),
    (1600, "CTS SYSTEM", ("COLOR REMOVAL", "COLOUR REMOVAL", "CTS", "TARS", "OZONE")),
    (1000, "DEWATERING SYSTEM", ("THICKENER", "SCREW PRESS", "BELT PRESS", "FILTER PRESS", "DECANTER", "SLUDGE DRYING")),
    (100, "PRETREATMENT SYSTEM", ("SCREEN", "LIFTING", "SUMP", "EQUALI", "NEUTRALI", "COOLING", "DISTRIBUTION", "BIOLOG",
                                  "CLARIFIER", "LAMELLA", "SETTLER", "THICKENER", "SCREW PRESS", "BELT PRESS", "FILTER PRESS",
                                  "DECANTER", "SLUDGE", "OIL", "GRIT", "AERATION", "ANOXIC", "DENITRI", "DE-NITRI", "DE NITRI", "COLLECTION", "SRS")),
]
RO_KIND = {300: "RO", 700: "RRO", 800: "NF"}

SKIP_CODE = re.compile(r"^(BT|NT|WS|TR|AP|LAN|FB|CT|CTA|BNW|PC|CC|CL|CG|TB|MPCB|MBB|PCAM|AOB|RS4|RSA|SRP|TRS|PE|PL|PU|PF|PAS|"
                       r"PCC|ELA|ELE|FLA|FLE|SEA|SEE|RDA|RDE|EDC|MGA|RIS|SHA|TMB|CLM|GK|SB|SHT|DRA|DRS|FS|MTA|PCX|EHC|SP|TEE|LOR|"
                       r"EAR|ARP|DST|LPC|LPA|SQT|VNOTCH|PRP)", re.I)
SKIP_DESC = ("GASKET", "FLANGE", "STUB", "ELBOW", "REDUCER", "CLAMP", "TUBE", "CHANNEL", "<DIV", "FRAME", "SOLVENT", "PLC",
             "MOTOR", "VFD", "REACTOR", "CONTACTOR", "TIMER", "HOIST BASE", "DRAIN COST", "TEE", "ORING", "ADAPTER", "NIPPLE",
             "THREADED", "PALL", "DUMMY", "HOUSING", "SENSOR TRANSMITTER", "FTA", "MTA", "L-ANGLE", "ANCHOR", "BOLT", "NUT",
             "WASHER", "PASTE", "RAW MATERIAL", "SUPPORT", "LATERAL", "END CAP", "PIPE", "ELECTRICAL", "CABLE")

HARD_ANY = ("CABLE", "TRAY", "WASHER", " NUT", "BOLT", "THREADED ROD", "ANCHORING", "GASKET", "ELECTRICAL ", "LUG", "GLAND",
            "TERMINAL", "FUSE", "SOLVENT", "SURFPUMP")
VALVE_RULES = [("PNEUMATIC BUTTERFLY", "PBFV"), ("PBFV", "PBFV"), ("KNIFE GATE", "KGV"), ("GATE VALVE", "GV"),
               ("BUTTERFLY", "BFV"), ("BFV", "BFV"), ("NON RETURN", "NRV"), ("NRV", "NRV"), ("BACK PRESSURE", "BPV"),
               ("Y-ST", "YS"), ("Y ST", "YS"), ("PNEUMATIC BALL", "PBV"), ("GLOBE", "GLV"), ("BALL VALVE", "BV")]
INSTR_RULES = [("PRESSURE GAUGE", "PI"), ("PRESSURE INDICATOR", "PI"), ("PRESSURE TRANSMITTER", "PT"),
               ("LEVEL TRANSMITTER", "LT"), ("LEVEL FLOAT", "LF"), ("FLOW METER", "EMFM"), ("FLOWMETER", "EMFM")]
EQUIP_RULES = [("CLARIFIER MECHANISM", "clarmech"), ("FLOW MIXER", "mixer"), ("SUBMERSIBLE MIXER", "mixer"), ("SCREENER", "screen"), ("COOLING TOWER", "ct"), ("MBR STACK", "stack"), ("DEGASSER TOWER", "degas"),
               ("SCREW PRESS SYSTEM", "press"), ("SCREW PRESS-", "press"), ("POLYUNIT", "poly"), ("POLY UNIT", "poly"),
               ("INLINE DOSING UNIT", "IDU"), ("STATIC MIX", "SM"), ("LIFTING HOIST", "LH"), ("BUBBLE TRAP", "trap"),
               ("V-NOTCH", "vnotch"), ("AGITATOR", "agit")]
CHEMS = ("H2SO4", "HCL", "NAOH", "CAUSTIC", "HYPO", "CITRIC", "ANTISCALANT", "SMBS", "BIOCIDE", "POLY", "ALUM", "PAC",
         "LIME", "FECL3", "FERRIC", "UREA", "DAP", "NUTRIENT", "DECOLOUR", "DECOLOR", "ACID")


def _dn(code):
    m = re.search(r"DN(\d{2,3})", code or "")
    return f"DN{m.group(1)}" if m else ""


def _model(code, desc=""):
    c = (code or "").strip()
    if not c:
        return ""
    m = re.match(r"(N[BK]\s?\d+-\d+/\d+)", c)
    if m:
        return m.group(1)
    m = re.match(r"(SL1\.\d+\.\d+\.\d+)", c)
    if m:
        return m.group(1)
    return c[:22]


def _num(x, *keys):
    for k in keys:
        try:
            v = float(x.get(k) or 0)
        except (TypeError, ValueError):
            continue
        if v > 0:
            return v
    return 0.0


def _capacity(x, code, desc=""):
    """'CAPACITY & MODEL' text of a BOM row: the duty point when the costing tool gives one, else what the
    technical description / item code says (2800 M3/HR, DIA 1800MM ...), else the model."""
    q = _num(x, "pump_flow", "design_flow", "pricing_flow")
    if q:
        h, kw = _num(x, "pump_range", "range", "design_range"), _num(x, "pump_kw", "kw", "motor_kw")
        return f"{round(q, 1):g} m3/hr" + (f" @ {h:g} bar" if h else "") + (f", {kw:g} kW" if kw else "")
    model = str(x.get("model") or x.get("pump_model") or "").strip()
    if model:
        return _model(model) if re.match(r"N[BK]\s?\d", model) else model     # 'NB 32-125/130 AAF2...' -> 'NB 32-125/130'
    txt = (str(x.get("technical_description") or "") + " " + code).upper()
    parts = []
    m = re.search(r"DIA\s*:?\s*(\d+)\s*MM", txt)
    if m:
        parts.append(f"DIA {m.group(1)}MM")
    m = re.search(r"(\d+(?:\.\d+)?(?:\s?-\s?\d+(?:\.\d+)?)?)\s?M3/(HR|DAY)", txt)
    if m:
        parts.append(f"{m.group(1).replace(' ', '')} M3/{m.group(2)}")
    return ", ".join(parts) or _model(code, desc)


def valves_spec(s):
    """'SUCTION: BFV | DELIVERY: NRV, BFV, PI' (manual projects: the valves picked per pump) -> {position: [codes]};
    None when the row has none, so the sheet draws WTT's standard set"""
    out = {}
    for part in str(s or "").split("|"):
        pos, _, codes = part.partition(":")
        if pos.strip():
            out[pos.strip().lower()] = [c.strip().upper() for c in codes.split(",") if c.strip()]
    return out or None


def parse_system(r):
    """BOM rows of one costing system -> structured P&ID content."""
    name = str(r.get("system") or "").upper().strip()
    rows = r.get("data") if isinstance(r.get("data"), list) else []
    out = dict(name=name, flow=float(r.get("flow") or 0), pumps=collections.OrderedDict(), blowers=collections.OrderedDict(),
               dosing=collections.OrderedDict(), valves=collections.Counter(), instr=collections.Counter(),
               equip=collections.Counter(), diffusers=0, models={}, dn=collections.Counter(), stacks=0)
    for x in rows:
        if not isinstance(x, dict):
            continue
        q = float(x.get("qty") or 0)
        if q <= 0:
            continue
        full = re.sub(r"<[^>]+>", "", str(x.get("description") or "")).upper().strip()
        desc = full.split(" - ")[-1].strip()          # 'FLOW METER - CABLE TRAY - WASHER' -> 'WASHER'
        parent = str(x.get("parent") or "").upper().strip()
        code = str(x.get("item_code") or "")
        model = str(x.get("model") or "")
        moc = str(x.get("moc") or "").strip()            # manual projects carry the MOC per row
        words = set(re.findall(r"[A-Z0-9/]+", full))
        if (not desc or any(k in desc for k in SKIP_DESC if len(k) > 4) or any(k in words for k in SKIP_DESC if len(k) <= 4)
                or any(k.strip() in words if len(k.strip()) <= 5 else k in full for k in HARD_ANY)):
            continue
        if code and SKIP_CODE.match(code):
            continue
        if desc in ("DIFFUSERS",) or desc.endswith("DIFFUSERS"):
            out["diffusers"] += q
            continue
        if desc == "DOSING PUMP" or desc.endswith(" DOSING PUMP"):
            key = parent or "DOSING"
            chem = next((c for c in CHEMS if c in parent), None) or next((c for c in CHEMS if c in code.upper()), None)
            m = re.search(r"(\d+(?:\.\d+)?)\s?LPH", code.upper())
            ds = out["dosing"].setdefault(key, dict(set=key, chem=chem, lph=None, qty=0, tank=None, agit=False))
            ds["qty"] += q
            if moc and not ds.get("moc"):
                ds["moc"] = moc
            if m and not ds["lph"]:
                ds["lph"] = float(m.group(1))
            if chem and not ds["chem"]:
                ds["chem"] = chem
            continue
        if "STORAGE TANK" in desc or desc.endswith(" TANK") and "DOSING" in parent:
            ds = out["dosing"].setdefault(parent, dict(set=parent, chem=next((c for c in CHEMS if c in parent), None), lph=None, qty=0, tank=None, agit=False))
            ds["tank"] = desc.title()
            continue
        if "AGITATOR" in desc:
            for ds in out["dosing"].values():
                if ds["set"].split()[0] in desc or not ds["agit"]:
                    ds["agit"] = True
                    break
            out["equip"]["agit"] += q
            continue
        if "BLOWER" in desc and "SET" not in desc:
            b = out["blowers"].setdefault(desc, dict(desc=desc, qty=0, model=_capacity(x, code), set=parent))
            b["qty"] += q
            if moc and not b.get("moc"):
                b["moc"] = moc
            b["valves"] = b.get("valves") or valves_spec(x.get("pid_valves"))
            continue
        if "PUMP" in desc:
            sub = "SUBMERSIBLE" in desc or code.upper().startswith("SL1")
            k = desc.replace("RECICRCULATION", "RECIRCULATION")
            p = out["pumps"].setdefault(k, dict(desc=k, qty=0, model="", kind="sub" if sub else "smp", set=parent))
            p["qty"] += q
            if moc and not p.get("moc"):
                p["moc"] = moc
            p["model"] = p["model"] or _capacity(x, code, desc)
            p["valves"] = p.get("valves") or valves_spec(x.get("pid_valves"))
            continue
        hit = next((t for kw, t in VALVE_RULES if kw in desc), None)
        if hit:
            out["valves"][hit] += q
            d_ = _dn(code)
            if d_:
                out["dn"][(hit, parent)] = d_
            continue
        if desc.startswith("PH SENSOR") and ("- PH SENSOR" in desc or desc == "PH SENSOR"):
            out["instr"]["pH"] += q
            continue
        if desc.startswith("PH SENSOR") or "SENSOR -" in desc and "PH" in desc:
            continue
        if "DO SENSOR" in desc and ("- DO SENSOR" in desc or desc == "DO SENSOR"):
            out["instr"]["DO"] += q
            continue
        hit = next((t for kw, t in INSTR_RULES if kw in desc), None)
        if hit:
            out["instr"][hit] += q
            if hit == "LF":                                # switching levels (manual projects: 'LOW / MID / HIGH')
                out.setdefault("lf_levels", []).extend(re.findall(r"\b(LOW|MID|HIGH)\b", str(x.get("technical_description") or "").upper()))
            continue
        hit = next((t for kw, t in EQUIP_RULES if kw in desc), None)
        if hit:
            if hit == "stack":
                out["stacks"] += q
            out["equip"][hit] += q
            if moc:
                out.setdefault("mocs", {}).setdefault(hit, moc)
            for fld, store in (("cap_text", "caps"), ("mesh", "meshes")):    # ERP datasheet parameters of the unit
                if x.get(fld):
                    out.setdefault(store, {}).setdefault(hit, str(x[fld]))
            if model or (code and hit in ("press", "poly", "degas", "screen", "ct")):
                out["models"][hit] = model or _capacity(x, code, desc)
            continue
    # defaults for un-named dosing chemicals by system
    for ds in out["dosing"].values():
        if not ds["chem"]:
            ds["chem"] = ("H2SO4" if "NEUTRAL" in name else "HYPO" if "HYPO" in ds["set"] else "CHEMICAL")
        ds["qty"] = int(round(ds["qty"]))
    return out


def area_of(name):
    n = name.upper()
    for code, title, kws in AREAS:
        if any(k in n for k in kws):
            return code, title
    return None, None


def proposal_areas(p):
    """Saved proposal -> P&ID areas in process order, each with its parsed systems."""
    d = p.get("draft") or {}
    g = d.get("generatedOutput") or {}
    results = g.get("systemResults") or []
    if p.get("manual"):            # manual project / ERP datasheet: already in process order, a system may repeat (2nd CT)
        named = [(str(r.get("system") or "").upper(), r) for r in results]
    else:
        by_name = {str(r.get("system") or "").upper(): r for r in results}
        order = [str(s).upper() for s in (d.get("selectedSystems") or [])]
        names = list(by_name.keys())
        names.sort(key=lambda n: next((i for i, s in enumerate(order) if s.replace(" - ", " ").split()[0] in n), 99))
        named = [(n, by_name[n]) for n in names]
    areas = collections.OrderedDict()
    extra = 1700
    daf_at = None
    for seq, (n, r) in enumerate(named):
        code, title = area_of(n)
        if code is None:
            code, title = extra, n.title()
            extra += 100
        if code == 1400 and daf_at is None:
            daf_at = (seq, n, float(r.get("flow") or 0))
        a = areas.setdefault(code, dict(code=code, title=title, kind="ro" if code in RO_KIND else "plant", systems=[]))
        if code not in RO_KIND:
            s = parse_system(r)
            s["seq"] = seq
            a["systems"].append(s)
        else:
            a["systems"].append(dict(name=n, flow=float(r.get("flow") or 0)))
    # the pretreatment sheet shows the DAF as an outline only ('REFER DAF P&ID', WTT-0774-100) at its place in the flow
    if daf_at and 100 in areas:
        pre = areas[100]["systems"]
        ref = parse_system(dict(system=daf_at[1], flow=daf_at[2], data=[]))
        ref.update(ref=True, ref_note="REFER DAF P&ID", seq=daf_at[0])
        at = next((i for i, s in enumerate(pre) if s.get("seq", 0) > daf_at[0]), len(pre))
        if at > 0:                                       # only when something comes before it on that sheet
            pre.insert(at, ref)
    # RO slots saved in the RO standard module (fixedROSlots) even when not in systemResults
    for slot, code in (("RO", 300), ("RRO", 700), ("NF", 800), ("RAW_RO", 300)):
        s = ((d.get("fixedROSlots") or {}).get(slot) or {})
        if s.get("savedState") and code not in areas:
            areas[code] = dict(code=code, title=dict(AREAS_T)[code], kind="ro", systems=[dict(name=slot, flow=0)], slot=slot)
        if s.get("savedState") and code in areas:
            areas[code].setdefault("slot", slot)
    out = list(areas.values())
    first = {c: i for i, c in enumerate([100, 1400, 1000, 1600, 900, 1200, 1300, 1100, 1500, 300, 500, 700, 800])}
    out.sort(key=lambda a: first.get(a["code"], 50 + a["code"] / 100))
    for a in out:
        a["n_items"] = sum(sum(s.get("valves", {}).values()) + sum(s.get("instr", {}).values()) + len(s.get("pumps", {}))
                           for s in a["systems"]) if a["kind"] == "plant" else None
    return out


AREAS_T = [(c, t) for c, t, _ in AREAS]


# ------------------------------------------------------------------ drawing one plant area
def _short(name):
    n = name.replace(" SYSTEM", "").replace("HOLLOW FIBER MBR", "MBR").strip()
    return n.title().replace("Mbr", "MBR").replace("Lps", "LPS").replace("Do ", "DO ")


def _unit_kind(s):
    n = s["name"]
    eq = s["equip"]
    if "SCREENER" in n or eq.get("screen"):
        return "screen"
    if "COOLING TOWER" in n:
        return "ct"
    if "DEGASSER" in n:
        return "degas"
    if "SCREW PRESS" in n or "BELT PRESS" in n or "FILTER PRESS" in n:
        return "press"
    return "tank"


def draw_area(area, out_dir, ctx, log=None, live=True):
    """Draw one plant area sheet (pretreatment, MBR, DAF ...) from the proposal BOM."""
    say = log or (lambda m: None)
    code = area["code"]
    proj = ctx.get("project") or "WTT-XXXX"
    name = f"{proj}-{code}-{area['title'].replace(' ', '_')}"
    C = Canvas(os.path.join(out_dir, name + ".dwg"), base=code + 1, log=say, live=live)
    T = C.T
    units = area["systems"]
    flow_d = max([u.get("flow") or 0 for u in units] + [float(ctx.get("flow") or 0)])
    q_h = flow_d / 24.0 if flow_d else 0
    say(f"{area['title']}: {', '.join(_short(u['name']) for u in units)}")
    legend = {"ball", "nrv", "butterfly"}
    equipment = []
    tanks = []

    # ---------------- slots
    X0, X1 = 46.0, 332.0
    YB, YTOP = 96.0, 146.0
    YH = 176.0                     # pumped header
    YA = 214.0                     # air header
    YO = 190.0                     # area outlet lane
    gap = 6.0
    for u in units:
        u["kind"] = _unit_kind(u)
        u["sludge"] = any(k in u["name"] for k in ("THICKENER", "SCREW PRESS", "BELT PRESS", "FILTER PRESS", "SLUDGE", "DECANTER"))
        smp_sets = [p for p in u["pumps"].values() if p["kind"] == "smp"]
        w = {"screen": 0.6, "ct": 0.55, "degas": 0.9, "press": 1.0}.get(u["kind"], 1.0)
        if u["kind"] == "tank" and u["diffusers"] > 60:
            w += 0.3
        w += 0.55 * len(smp_sets) * (1 if u["kind"] == "tank" else 0.4)
        if len(units) == 1:
            w = 1.0
        u["w"] = w
    tot = sum(u["w"] for u in units)
    span = X1 - X0 - gap * (len(units) - 1)
    x = X0
    for u in units:
        u["sw"] = span * u["w"] / tot
        u["sx"] = x
        x += u["sw"] + gap
    main = [u for u in units if not u["sludge"]]
    sludge = [u for u in units if u["sludge"]]
    aer = []
    sbp = [1]                      # running submersible pump number on this sheet

    # ---------------- units
    for i, u in enumerate(units):
        sx, sw = u["sx"], u["sw"]
        smp_sets = [p for p in u["pumps"].values() if p["kind"] == "smp"]
        sub_sets = [p for p in u["pumps"].values() if p["kind"] == "sub"]
        label = _short(u["name"])
        u["in"] = None
        if u["kind"] == "tank":
            tw = sw if not smp_sets else max(26.0, min(sw * (0.42 if len(units) > 1 else 0.28), 80.0))
            x0, x1 = sx, sx + tw
            o = C.rect(x0, YB, x1, YTOP, "PID-TANK")
            inn = C.rect(x0 + 1.6, YB + 1.6, x1 - 1.6, YTOP + 0.01, "PID-TANK")
            if not C.hatch(o, [inn], "AR-CONC", 0.012):
                C.hatch(o, [inn], "ANSI31", 0.25)
            C.pl([(x0 + 1.6, YTOP - 6), (x1 - 1.6, YTOP - 6)], "PID-PERMEATE", ltype="DASHED", ltscale=0.15)
            tno = len(tanks) + 1
            ttag = f"T-{code + tno}"
            tanks.append((ttag, label.upper() + (" TANK" if "TANK" not in label.upper() else "")))
            C.rect((x0 + x1) / 2 - 4.5, YTOP - 13.5, (x0 + x1) / 2 + 4.5, YTOP - 10.5, "PID-EQUIP")
            C.tx((x0 + x1) / 2, YTOP - 12.0, ttag, 1.05, "mc")
            C.mt((x0 + x1) / 2, YB - 2.0, max(tw + 6, 24), label + (" Tank" if "tank" not in label.lower() and "sump" not in label.lower() else ""), 1.6, 8)
            u["box"] = (x0, x1)
            u["in"] = (x0 + 3.5, YTOP)
            # MBR stacks
            if u["stacks"]:
                n = int(min(u["stacks"], 6))
                sw_ = min(7.0, (tw - 10) / max(n, 1) - 1.5)
                for k in range(n):
                    cx = x0 + 5 + k * (sw_ + 1.5)
                    C.rect(cx, YB + 8, cx + sw_, YB + 30, "PID-EQUIP", 8)
                    for j in range(1, 4):
                        C.ln(cx + j * sw_ / 4, YB + 9, cx + j * sw_ / 4, YB + 29, "PID-EQUIP", 8)
                C.tx(x0 + tw / 2, YB + 32.5, f"MBR STACK x {int(u['stacks'])}  {u['models'].get('stack', '')}".strip(), 1.2, "mc")
                aer.append(u)
            # diffusers
            if u["diffusers"]:
                C.ln(x0 + 3, YB + 3.2, x1 - 3, YB + 3.2, "PID-AIR")
                n = max(3, int((tw - 6) / 3))
                for k in range(n):
                    c = C.ms.AddCircle(C.P(x0 + 3.5 + k * (tw - 7) / max(n - 1, 1), YB + 4.3), 0.45)
                    c.Layer = "PID-AIR"
                C.tx((x0 + x1) / 2, YB + 7.5, "FINE BUBBLE DIFFUSER", 0.95, "mc", color=4)
                C.tx((x0 + x1) / 2, YB + 6.1, f"QTY : {int(round(u['diffusers']))} no's", 0.95, "mc", color=4)
                legend.add("diff")
                if not u["stacks"]:
                    aer.append(u)
            # submersible pumps + risers to the header
            risers = []
            for ps in sub_sets:
                n = int(round(ps["qty"]))
                nd = min(n, 3)
                for j in range(nd):
                    px = x0 + 5.0 + len(risers) * 7.5
                    if px > x1 - 6:
                        break
                    C.blk("Clipboard8625", px, YB + 7.0, 7.5, layer="PID-EQUIP")
                    risers.append(px)
                    C.tx(px, YB + 12.2, f"SBP-{code + sbp[0] + j}", 0.9, "mc")
                legend.add("sub")
                equipment.append((f"SBP-{code + sbp[0]}" + (f" to {code + sbp[0] + n - 1}" if n > 1 else ""), f"SUBMERSIBLE PUMP - {label.upper()}", "CI", n,
                                  ps["model"] or f"{fmt(q_h)} m3/hr"))
                sbp[0] += n
            if risers:
                vk = "gate" if u["valves"].get("GV") else ("kgv" if u["valves"].get("KGV") else "ball")
                vp = {"gate": "GV", "kgv": "KGV", "ball": "BV"}[vk]
                for k, px in enumerate(risers):
                    C.pl([(px, YB + 10.8), (px, YH)], "PID-FEED")
                    side = "l" if k == 0 else ("r" if k == len(risers) - 1 else None)
                    C.valve(px, YTOP + 6.0, "nrv", vertical=True, prefix="NRV", tag_side=side)
                    C.valve(px, YTOP + 15.0, vk, vertical=True, prefix=vp, tag_side=side)
                legend.add("gate" if vk != "ball" else "ball")
                xh = risers[-1]
                C.pl([(risers[0], YH), (xh, YH)], "PID-FEED")
                u["out"] = ("pumped", xh, YH)
                dn = next((v for (t, _), v in u["dn"].items() if t in ("NRV", "GV")), "") or "DN?"
                C.lab((risers[0] + x1) / 2 + 2, YH + 8.5, f"{dn}-SCH05-SS316L", q_h)
            else:
                u["out"] = ("gravity", x1, YTOP - 4)
            # instruments: grid above the riser valves (right part of the tank), dashed leaders into the tank
            inst = [(pre, key) for pre, key in (("LT", "lt"), ("LF", "lf"), ("pH", "ph"), ("DO", "do"))
                    for _ in range(min(int(round(u["instr"].get(pre, 0))), 2))]
            lim = (risers[-1] + 8.5) if risers else x0 + 3.0
            m = max(1, int((x1 - 3.0 - lim) / 5.4) + 1)
            for j, (pre, key) in enumerate(inst):
                r_, c_ = divmod(j, m)
                ix = x1 - 3.0 - c_ * 5.4 - (2.7 if r_ % 2 else 0)
                yi_ = YTOP + 22.0 + r_ * 5.8
                C.pl([(ix, YTOP - 9 if pre != "DO" else YB + 14), (ix, yi_ - 2.3)], "PID-INSTR", ltype="DASHED", ltscale=0.1)
                C.balloon(pre, T(pre), ix, yi_, 4.6)
                legend.add(key)
            # surface pump sets beside the tank
            if smp_sets:
                rx0 = x1 + 6.0
                rx1 = sx + sw
                rowh = min(24.0, (YH - 8 - YB) / len(smp_sets))
                for k, ps in enumerate(smp_sets):
                    n = int(round(ps["qty"]))
                    nd = min(n, 4)
                    yr = YB + 4 + k * rowh
                    pitch = min(16.0, (rx1 - rx0 - 10) / max(nd, 1))
                    C.pl([(x1, yr), (rx0 + 2, yr)], "PID-FEED")
                    for j in range(nd):
                        px = rx0 + 6 + j * pitch
                        C.pl([(rx0 + 2, yr), (px - 4.5, yr)], "PID-FEED")
                        C.blk("lOWARA 40-160-40- side view", px, yr + 2.2, min(10.0, pitch * 0.7), fit="w", layer="PID-EQUIP")
                        C.pl([(px + 3.8, yr + 3.8), (px + 3.8, yr + rowh * 0.62)], "PID-FEED")
                        C.valve(px + 3.8, yr + 7.8, "nrv", vertical=True, prefix="NRV", size=0.7)
                        C.valve(px + 3.8, yr + 12.0, "butterfly", vertical=True, prefix="BFV", size=0.7)
                        C.tx(px, yr - 2.6, f"SMP-{code + 50 + k * 4 + j}", 0.85, "mc")
                    yd = yr + rowh * 0.62
                    xe = rx0 + 6 + (nd - 1) * pitch + 3.8
                    C.pl([(rx0 + 9.8, yd), (rx1 - 1, yd)], "PID-FEED")
                    nxt_ = ctx.get("next_area")
                    dest = ("TO BIO / DT TANK" if "RECIRC" in ps["desc"]
                            else (f"TO {nxt_}" if nxt_ else "TO PERMEATE TANK") if "PERMEATE" in ps["desc"]
                            else "TO MBR (BACK WASH)" if "B/W" in ps["desc"] or "BACK" in ps["desc"]
                            else "TO SCREW PRESS" if "DEWATER" in ps["desc"] else "TO NEXT STAGE")
                    if "PERMEATE" in ps["desc"] and i == len(units) - 1:
                        u["out_done"] = True
                    C.tx(rx0 + 2, yd + 1.6, f"{ps['desc'].title()} ({n} nos)", 1.0, "bl")
                    bw_ = len(dest) * 1.3 * 0.72 + 5.0
                    C.pl([(rx1 - 1, yd), (min(rx1, 333.0 - bw_), yd)], "PID-FEED")
                    C.connector(min(rx1, 333.0 - bw_), yd, dest, "r", 1.3)
                    dn_ = next((v for (t, par), v in u["dn"].items() if t in ("NRV", "BFV", "PBFV") and any(w in par for w in ps["desc"].split()[:2])), "")
                    if dn_:
                        C.boxed((rx0 + 9.8 + min(rx1, 333.0 - bw_)) / 2 + 8, yd + 2.8, [f"{dn_}-SCH05-SS316L"], 1.1, "mc")
                    equipment.append((f"SMP-{code + 50 + k * 4}" + (f" to {code + 50 + k * 4 + n - 1}" if n > 1 else ""), ps["desc"], "CI/SS316", n, ps["model"]))
                    legend.add("smp")
        else:
            # equipment unit (screener, cooling tower, degasser tower, screw press)
            blk_name = {"screen": "SCREENER", "ct": "cooling tower", "degas": "degassor tower", "press": "SCREW PRESS"}[u["kind"]]
            bw = min(sw - 2, 26.0 if u["kind"] != "press" else 30.0) if len(units) > 1 else min(sw * 0.3, 70.0)
            cx = sx + sw / 2 if not u["pumps"] else sx + sw - bw / 2 - 1
            r = C.blk(blk_name, cx, (YB + YTOP) / 2 - 4, bw, fit="max", layer="PID-EQUIP")
            bb = r[1] if r else (cx - bw / 2, YB, cx + bw / 2, YTOP)
            eno = len([e for e in equipment if e[0].startswith("E-")]) + 1
            etag = f"E-{code + eno}"
            C.tx(cx, bb[1] - 2.0, etag, 1.1, "mc")
            C.mt(cx, YB - 2.0, max(sw, 22), label, 1.5, 8)
            n_eq = int(u["equip"].get({"screen": "screen", "ct": "ct", "degas": "degas", "press": "press"}[u["kind"]], 1) or 1)
            equipment.append((etag, label.upper(), "-", n_eq, u["models"].get(u["kind"], "")))
            legend.add({"screen": "screen", "ct": "ct", "degas": "degas", "press": "press"}[u["kind"]])
            u["box"] = (bb[0], bb[2])
            u["in"] = (bb[0], (bb[1] + bb[3]) / 2)
            u["out"] = ("side", bb[2], (bb[1] + bb[3]) / 2)
            if u["kind"] == "degas" and u["blowers"]:
                aer.append(u)
            for ps in u["pumps"].values():          # dewatering feed pumps etc.
                n = int(round(ps["qty"]))
                px = sx + 7
                C.blk("lOWARA 40-160-40- side view", px, YB + 8, 9.0, fit="w", layer="PID-EQUIP")
                C.tx(px, YB + 3.0, f"SMP-{code + 60} ({n} nos)", 0.9, "mc")
                C.pl([(px + 4, YB + 10), (px + 4, (bb[1] + bb[3]) / 2), (bb[0], (bb[1] + bb[3]) / 2)], "PID-SLUDGE")
                C.valve(px + 4, YB + 15, "nrv", vertical=True, prefix="NRV", size=0.7)
                equipment.append((f"SMP-{code + 60}" + (f"/{code + 61}" if n > 1 else ""), ps["desc"], "CI", n, ps["model"]))
                u["in"] = (px - 4.5, YB + 8)
                legend.add("smp")
            if u["equip"].get("poly"):
                C.rect(sx + 1, YTOP + 4, sx + 15, YTOP + 11, "PID-EQUIP")
                C.tx(sx + 8, YTOP + 7.5, "POLY UNIT", 0.95, "mc")
                equipment.append((f"E-{code + eno + 1}", "POLY UNIT", "-", 1, u["models"].get("poly", "")))
        # IDU / static mixer / EMFM / PI on the outgoing pumped header
        if u.get("out") and u["out"][0] == "pumped":
            xh = u["out"][1]
            xs = xh + 4.0
            if u["instr"].get("PI") or u["instr"].get("PT"):
                C.gauge(xs, YH, "PI" if u["instr"].get("PI") else "PT", "0-2 bar")
                xs += 6.0
                legend.add("pi")
            u["hdr_items"] = xs
        C.refresh()

    # ---------------- connections between units (main chain, then sludge chain)
    def link(a, b, layer="PID-FEED"):
        kind, xo, yo = a["out"]
        xi, yi = b["in"]
        if kind == "pumped":
            pts = [(xo, yo), (xi, yo), (xi, YTOP + 0.5)] if b["kind"] == "tank" else [(xo, yo), (xi - 2, yo), (xi - 2, yi), (xi, yi)]
            C.pl(pts, layer)
            # EMFM / IDU / SM inline on the vertical drop into the next unit (the header run is short)
            xv = xi if b["kind"] == "tank" else xi - 2
            ym = yo - 6.0
            ystop = (YTOP + 4) if b["kind"] == "tank" else yi + 4
            for pre, blkname in (("EMFM", "EMFM DN100 PN10 Elevation View"), ("IDU", None), ("SM", "Clipboard18720")):
                n = a["instr"].get(pre, 0) if pre == "EMFM" else a["equip"].get(pre, 0)
                if not n or ym - 4 < ystop:
                    continue
                if blkname == "Clipboard18720":
                    C.blk(blkname, xv, ym, 5.5, fit="h")
                elif blkname:
                    C.blk(blkname, xv, ym, 5.5, fit="w", rot=90)
                else:
                    C.rect(xv - 1.4, ym - 2.6, xv + 1.4, ym + 2.6, "PID-EQUIP", 1)
                C.ln(xv + 1.8, ym, xv + 4.2, ym, "PID-INSTR")
                C.balloon(pre, T(pre), xv + 6.5, ym, 4.6)
                legend.add({"EMFM": "emfm", "SM": "sm"}.get(pre, "emfm"))
                ym -= 8.0
            C.arrow(xi, YTOP + 2.5, "d", layer, None, 1.4) if b["kind"] == "tank" else C.arrow(xi - 0.8, yi, "r", layer, None, 1.3)
        elif kind == "gravity":
            yl = YTOP + 3.5
            pts = [(xo, yo), (xo + 1.5, yo), (xo + 1.5, yl), (xi, yl), (xi, YTOP + 0.5)] if b["kind"] == "tank" else [(xo, yo), (xo + 1.5, yo), (xo + 1.5, yi), (xi, yi)]
            C.pl(pts, layer)
            C.arrow((xo + xi) / 2 + 0.75, yl if b["kind"] == "tank" else yi, "r", layer, None, 1.3)
        else:   # side outlet of an equipment unit
            if b["kind"] == "tank":
                C.pl([(xo, yo), (xo + 1.5, yo), (xo + 1.5, YTOP + 3.5), (xi, YTOP + 3.5), (xi, YTOP + 0.5)], layer)
                C.arrow(xi, YTOP + 2.0, "d", layer, None, 1.3)
            else:
                C.pl([(xo, yo), (xi, yi)], layer)
                C.arrow(xi - 0.8, yi, "r", layer, None, 1.3)

    for a, b in zip(main, main[1:]):
        link(a, b)
    for a, b in zip(sludge, sludge[1:]):
        link(a, b, "PID-SLUDGE")
    C.refresh()
    # inlet / outlet
    nxt = ctx.get("next_area")
    prv = ctx.get("prev_area")
    if main:
        f = main[0]
        xi, yi = f["in"]
        yy = YTOP - 14 if f["kind"] == "tank" else yi
        C.pl([(12, yy), (f["box"][0] if f["kind"] == "tank" else xi, yy)], "PID-FEED")
        C.arrow(f["box"][0] - 1.5 if f["kind"] == "tank" else xi - 1.5, yy, "r", "PID-FEED", 3, 1.6)
        intext = (f"FROM {prv}" if prv else "EFFLUENT") + (f"\\P({fmt(flow_d)} KLD)" if flow_d and not prv else "")
        C.mt(12, yy + 7.5, 32, intext, 2.0, 1)
        l = main[-1]
        kind, xo, yo = l["out"] if not l.get("out_done") else (None, 0, 0)
    if main and not main[-1].get("out_done"):
        tgt = f"TO {nxt}" if nxt else "TO NEXT STAGE"
        bw = len(tgt) * 1.6 * 0.72 + 5.5
        xe = 334 - bw
        C.pl([(xo, yo), (xo + 2, yo), (xo + 2, YO), (xe, YO)], "PID-FEED")
        C.arrow(xe - 4, YO, "r", "PID-FEED", 3, 1.4)
        C.connector(xe, YO, tgt, "r", 1.6)
        C.lab((xo + xe) / 2, YO + 5.5, "OUTLET" if not nxt else nxt.replace(" SYSTEM", "") + " FEED", q_h)
    if sludge:
        s0 = sludge[0]
        xi, yi = s0["in"]
        C.pl([(xi, YO - 6), (xi, (YTOP + 0.5) if s0["kind"] == "tank" else yi)], "PID-SLUDGE") if s0["kind"] == "tank" else None
        if s0["kind"] == "tank":
            C.arrow(xi, YTOP + 2.2, "d", "PID-SLUDGE", None, 1.3)
            C.tx(xi + 1.5, YO - 7.5, "EXCESS SLUDGE FROM BIO / MBR", 1.1, "ml", color=32)
    C.refresh()

    # ---------------- air blowers + air header (top right)
    bsets = [b for u in units for b in u["blowers"].values()]
    if bsets and aer:
        say("air blowers and air header")
        nb = sum(min(int(round(b["qty"])), 4) for b in bsets)
        pitch = min(20.0, 90.0 / max(nb, 1))
        bx = 330.0 - pitch / 2
        xs_b = []
        for b in bsets:
            n = int(round(b["qty"]))
            for j in range(min(n, 4)):
                C.blk("Clipboard19958", bx, 296.0, min(12.0, pitch * 0.7), layer="PID-EQUIP")
                tg = f"AB-{code + len(xs_b) + 1}"
                C.tx(bx, 304.8, tg, 1.3, "mc")
                C.pl([(bx, 290.0), (bx, YA)], "PID-AIR")
                C.valve(bx, 281.0, "nrv", vertical=True, prefix="NRV", tag_side="l" if j == 0 else None, size=0.8)
                C.valve(bx, 272.0, "butterfly", vertical=True, prefix="BFV", tag_side="l" if j == 0 else None, size=0.8)
                xs_b.append(bx)
                bx -= pitch
            equipment.append((f"AB-{code + len(xs_b) - min(n, 4) + 1}" + (f" to {code + len(xs_b) - min(n, 4) + n}" if n > 1 else ""),
                              b["desc"].replace("AIRBLOWER", "AIR BLOWER"), "CI", n, b["model"] or "-"))
        legend.add("blower")
        xa0 = min(u["box"][1] - 3 for u in aer)
        C.pl([(xa0, YA), (max(xs_b), YA)], "PID-AIR")
        C.gauge(min(xs_b) - 6, YA, "PI", "0-1 bar")
        if any(u["instr"].get("PT") for u in units):
            C.gauge(min(xs_b) - 13, YA, "PT", "")
            legend.add("pt")
        legend.add("pi")
        C.tx(xa0 + 2, YA + 1.6, "AIR HEADER", 1.2, "bl", color=4)
        for u in aer:
            xd = u["box"][1] - 3
            C.pl([(xd, YA), (xd, YB + (4.3 if u["diffusers"] else 30))], "PID-AIR")
            C.dot(xd, YA, "PID-AIR", 0.45)
            vk = "kgv" if u["valves"].get("KGV") else "butterfly"
            C.valve(xd, YTOP + 26, vk, vertical=True, prefix="KGV" if vk == "kgv" else "BFV", tag_side="r", size=0.8)
        C.refresh()

    # ---------------- dosing (top left)
    dsets = [(u, ds) for u in units for ds in u["dosing"].values()]
    if dsets:
        say("dosing tanks and pumps")
        xw = min(52.0, 200.0 / len(dsets))
        for k, (u, ds) in enumerate(dsets):
            x0 = 12.0 + k * xw
            tk = f"TK-DT-{code + k + 1}"
            C.blk("Clipboard351", x0 + 7, 292.0, 20.0, fit="h", layer="PID-EQUIP")
            C.tx(x0 + 7, 305.0, tk, 1.2, "mc")
            C.tx(x0 + 7, 280.0, ds["chem"], 1.2, "mc")
            if ds["agit"]:
                C.blk("Clipboard19131", x0 + 7, 309.5, 6.0, layer="PID-EQUIP")
                legend.add("agit")
            legend.add("dtank")
            yl = 268.0
            C.pl([(x0 + 7, 282.0), (x0 + 7, yl), (x0 + xw - 6, yl), (x0 + xw - 6, 248.0)], "PID-DOSING")
            C.valve(x0 + 11, yl, "ball", prefix="BV", tag_side="d", size=0.7)
            C.blk("Clipboard24842", x0 + 17, yl + 0.6, 4.5, fit="w")
            T("YS")
            legend.add("ys")
            C.blk("Clipboard18292", x0 + 24, yl + 2.6, 7.5, fit="w", layer="PID-EQUIP")
            dps = f"DP-{code + 1 + sum(d['qty'] for _, d in dsets[:k])}" + (f" to {code + sum(d['qty'] for _, d in dsets[:k + 1])}" if ds["qty"] > 1 else "")
            C.tx(x0 + 24, yl + 7.6, dps, 1.0, "mc")
            C.tx(x0 + 24, yl - 3.6, f"{fmt(ds['lph'])} LPH" if ds["lph"] else "", 1.0, "mc")
            C.valve(x0 + xw - 6, 258.0, "nrv", vertical=True, prefix="NRV", size=0.6)
            T("BPV")
            dest = f"TO {_short(u['name']).upper()}" + (" IDU" if u["equip"].get("IDU") else "")
            C.tx(x0 + xw - 4.6, 248.0, dest, 0.95, "bl", rot=90)
            C.arrow(x0 + xw - 6, 247.0, "d", "PID-DOSING", 7, 1.3)
            equipment.append((dps, f"{ds['chem']} DOSING PUMP", "PP", ds["qty"], f"{fmt(ds['lph'])} LPH" if ds["lph"] else "-"))
            legend.add("dp")
        C.refresh()

    # ---------------- lists, title, export
    for u in units:
        for p_, n in u["valves"].items():
            T.bom[p_] = T.bom.get(p_, 0) + n
        for p_, n in u["instr"].items():
            T.bom[p_] = T.bom.get(p_, 0) + n
        for p_ in ("IDU", "SM", "LH"):
            if u["equip"].get(p_):
                T.bom[p_] = T.bom.get(p_, 0) + u["equip"][p_]
    if tanks:
        equipment.append((f"{tanks[0][0]}" + (f" to {tanks[-1][0]}" if len(tanks) > 1 else ""), "TANKS (RCC, CIVIL)", "RCC", len(tanks),
                          ", ".join(t[1].replace(" TANK", "") for t in tanks)[:40]))
    sched = T.schedule()
    order = ["ball", "nrv", "butterfly", "pbfv", "gate", "globe", "solenoid", "ys", "sub", "smp", "blower", "dp", "dtank", "emfm",
             "sm", "agit", "screen", "ct", "degas", "press", "diff", "pi", "pt", "lt", "lf", "ph", "do"]
    if any(u["valves"].get("PBFV") for u in units):
        legend.add("pbfv")
    C.right_panel([k for k in order if k in legend], equipment, sched)
    sheet = ctx.get("sheet", "01 of 01")
    dwgno = f"{proj}-{code}"
    C.title(ctx.get("customer") or "-", f"{area['title'].title().replace('Mbr', 'MBR').replace('Ro ', 'RO ')} P&ID",
            f"{proj}-{area['title']} P&ID", proj, dwgno, sheet, ctx.get("drawn") or "-")
    C.tx(14.0, 74.0, "NOTE : TAGS, QUANTITIES AND SIZES FROM THE SAVED PROPOSAL BOM; ROUTING IS TENTATIVE - VERIFY BEFORE ISSUE.", 1.1, "ml")
    say(f"saved {os.path.basename(C.dwg)}  ({len(T.items)} tags drawn)")
    res = C.finish(close=not live)
    res.update(code=code, title=area["title"], drawing_no=dwgno, equipment=equipment, schedule=sched)
    return res


def merge_pdfs(pdfs, out):
    """Merge sheet PDFs into one set (child process; MuPDF holds the GIL)."""
    import subprocess
    import sys
    pdfs = [p for p in pdfs if p and os.path.exists(p)]
    if not pdfs:
        return None
    code = ("import sys, fitz\nout = sys.argv[1]; d = fitz.open()\n"
            "for p in sys.argv[2:]:\n    s = fitz.open(p); d.insert_pdf(s); s.close()\n"
            "d.save(out); d.close()\n")
    subprocess.run([sys.executable, "-I", "-c", code, out] + pdfs, check=True, timeout=180, capture_output=True)
    return out
