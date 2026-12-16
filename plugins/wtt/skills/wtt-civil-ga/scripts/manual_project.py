"""Manual projects: a plant typed in by hand in Design Studio, for when there is no saved costing-tool proposal.

Every Design Studio module (Civil layout, P&ID, HF drawing, Electrical) reads a proposal through
costing_tool._get('/api/proposal/<id>') / costing_tool.proposal / costing_tool.from_proposal.  A manual project has
an id 'MAN-...' and those calls answer with to_proposal(): the same shape a saved proposal has -

    draft.fields.flow / plant-type, draft.selectedSystems, draft.generatedOutput.systemResults[{system, flow, data[]}]

- with the costing tool's own system names (ROTARY BRUSH SCREENER, LIFTING SUMP, DAF (DISSOLVED AIR FLOTATION) ...)
and one data row per equipment line (description, parent, qty, duty / standby, model, flow / head / kW) plus the
valves and instruments a pump set carries, so pid_systems.parse_system, hydraulic_plant.units,
elec_starter.system_motors and the civil planners read it unchanged.  RO / RRO / NF systems carry a capacity and
from_proposal answers with ro_sizing.design() + ro_items.build_items() (ro_design()).

Stored as JSON in <OUT_ROOT>/manual/<id>.json:
    {id, customer, project, plant_type, flow (m3/day), hours, saved,
     systems: [{key, on, variant? (screen: rotary | bar), items: [{desc, kind (pump|sub|blower|dosing|equip|diffuser|instr), qty, duty, flow (m3/h),
                head (bar), kw, lph, model, levels? (float), valves? {suction: [BFV ...], delivery: [NRV, BFV, PI ...]}}],
                ro?: {kld, tds, recovery, feed}}]}
"""
import json
import math
import os
import re
import time

OUT_ROOT = os.environ.get("WTT_OUT_ROOT", r"C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS\UI")
STORE = os.path.join(OUT_ROOT, "manual")
MOTORS = [0.37, 0.55, 0.75, 1.1, 1.5, 2.2, 3.0, 3.7, 5.5, 7.5, 9.3, 11, 15, 18.5, 22, 30, 37, 45, 55, 75, 90, 110, 132, 160]

# key, label, costing-tool system name (systemResults), name in selectedSystems, kind
CATALOG = [
    ("screen", "Screener", "ROTARY BRUSH SCREENER", "Rotary Brush Screener", "plant"),
    ("ogt", "Oil & grease trap", "OIL & GREASE TRAP", "Oil & grease trap", "plant"),
    ("lift", "Lifting sump", "LIFTING SUMP", "Lifting sump", "plant"),
    ("daf", "DAF", "DAF (DISSOLVED AIR FLOTATION)", "DAF (Dissolved Air Flotation)", "plant"),
    ("dsh", "DAF sludge holding tank", "DAF SLUDGE HOLDING TANK", "DAF Sludge Holding Tank", "plant"),
    ("eq", "Equalization", "EQUALIZATION SYSTEM", "Equalization System", "plant"),
    ("nt", "Neutralization", "NEUTRALIZATION SYSTEM", "Neutralization System", "plant"),
    ("ct", "Cooling tower", "COOLING TOWER", "Cooling Tower", "plant"),
    ("dist", "Distribution", "DISTRIBUTION SYSTEM", "Distribution system", "plant"),
    ("dnt", "De-nitrification (anoxic)", "DE-NITRIFICATION SYSTEM", "De-Nitrification System", "plant"),
    ("bio", "Biological oxidation", "BIOLOGICAL OXIDATION SYSTEM", "Biological Oxidation System", "plant"),
    ("cft", "Clarifier feed tank", "CLARIFIER FEED TANK", "Clarifier Feed Tank", "plant"),
    ("lam", "Lamella settler", "LAMELLA SETTLER", "Lamella Settler", "plant"),
    ("clar", "Circular clarifier", "CIRCULAR CLARIFIER", "Circular Clarifier", "plant"),
    ("cpt", "Clarifier permeate tank", "CLARIFIER PERMEATE TANK", "Clarifier Permeate Tank", "plant"),
    ("uv", "UV system (UV feed tank)", "UV SYSTEM", "UV", "plant"),
    ("tw", "Treated water tank", "TREATED WATER TANK", "Treated Water Tank", "plant"),
    ("srs", "SRS (sludge recirculation)", "SRS SYSTEM", "SRS System", "plant"),
    ("thick", "Sludge thickener", "SLUDGE THICKENER", "Sludge Thickener", "plant"),
    ("press", "Screw press", "SCREW PRESS", "Screw Press", "plant"),
    ("mbr", "MBR", "SUBMERGED MBR SYSTEM", "MBR - CERAWTT", "plant"),
    ("uf", "UF", "ULTRA FILTRATION SYSTEM", "Ultra Filtration System", "plant"),
    ("mgf", "Multi grade filter", "MULTI GRADE FILTER SYSTEM", "Multi Grade Filter System", "plant"),
    ("degas", "Degasser", "DEGASSER SYSTEM", "Degasser System", "plant"),
    ("ro", "RO", "RO SYSTEM", "Reverse Osmosis", "ro"),
    ("rro", "Reject RO", "REJECT RO", "Reject Reverse Osmosis", "ro"),
    ("nf", "NF", "NANO FILTRATION", "Nano Filtration", "ro"),
    ("cip", "CIP", "CIP SYSTEM", "CIP System", "plant"),
]
BY_KEY = {c[0]: c for c in CATALOG}
# systems that come in more than one type: key -> {variant: (label, costing-tool system name, selectedSystems name)};
# the first variant is the default and the one CATALOG names
VARIANTS = {
    "screen": {"rotary": ("Rotary brush screener", "ROTARY BRUSH SCREENER", "Rotary Brush Screener"),
               "bar": ("Bar screener", "BAR SCREENER", "Bar Screener")},
}
RO_SLOT = {"RO": "ro", "RAW_RO": "ro", "RRO": "rro", "NF": "nf"}


def is_manual(pid):
    """a manual project (MAN-...) or an ERP Detail datasheet read as one (ERPDS-..., erp_datasheet.py)"""
    return str(pid or "").upper().startswith(("MAN-", "ERPDS-"))


def motor(kw):
    """next standard motor size"""
    return next((m for m in MOTORS if m >= kw * 1.15), MOTORS[-1]) if kw else 0


def pump_kw(flow_m3h, head_bar, eff=0.55):
    return motor(flow_m3h * head_bar * 100.0 / 3600.0 / eff) if flow_m3h and head_bar else 0


def _p(desc, qty, duty, flow, head, kind="pump"):
    return dict(desc=desc, kind=kind, qty=qty, duty=duty, flow=round(flow, 1), head=head, kw=pump_kw(flow, head), lph=0, model="")


def names(key, variant=None):
    """(costing-tool system name, selectedSystems name) of a system, by its variant when it has types"""
    v = VARIANTS.get(key)
    if v:
        _, name, sel = v.get(variant) or next(iter(v.values()))
        return name, sel
    return BY_KEY[key][2], BY_KEY[key][3]


def default_items(key, flow, hours=24, variant=None):
    """editable starting equipment of a system for a plant of `flow` m3/day (rules of thumb, the user corrects them)"""
    qh = flow / max(1.0, hours)
    blower = lambda desc, kw, n=2: dict(desc=desc, kind="blower", qty=n, duty=max(1, n - 1), flow=0, head=0.5, kw=motor(kw), lph=0, model="")  # noqa: E731
    dosing = lambda chem, lph, n=2: dict(desc=f"{chem} DOSING PUMP", kind="dosing", qty=n, duty=max(1, n - 1), flow=0, head=0, kw=0.37, lph=lph, model="")  # noqa: E731
    equip = lambda desc, kw=0.0, n=1: dict(desc=desc, kind="equip", qty=n, duty=n, flow=0, head=0, kw=motor(kw) if kw else 0, lph=0, model="")  # noqa: E731
    diff = lambda n: dict(desc="FINE BUBBLE DIFFUSERS", kind="diffuser", qty=n, duty=n, flow=0, head=0, kw=0, lph=0, model="")  # noqa: E731
    if key == "screen" and variant == "bar":
        return [equip("BAR SCREENER")]                      # hand raked; a kW makes it a mechanical screen with a starter
    t = {
        "screen": [equip("ROTARY BRUSH SCREENER", 0.75)],
        "lift": [_p("SUBMERSIBLE PUMP", 2, 1, qh * 1.5, 1.5, "sub")],
        "daf": [_p("BUBBLE GENERATION PUMP", 2, 1, qh * 0.3, 4.0), _p("DAF SLUDGE TRANSFER PUMP", 2, 1, max(2.0, qh * 0.05), 1.5),
                dosing("POLY", 15)],
        "eq": [_p("SUBMERSIBLE PUMP", 2, 1, qh * 1.2, 2.0, "sub"), blower("EQUALIZATION AIR BLOWER", flow * 0.004), diff(max(10, int(flow / 25)))],
        "nt": [_p("SUBMERSIBLE PUMP", 2, 1, qh * 1.2, 2.0, "sub"), dosing("H2SO4", max(5, round(flow / 40)))],
        "ct": [equip("COOLING TOWER", max(1.5, flow * 0.0015))],
        "dist": [],
        "dnt": [equip("SUBMERSIBLE MIXER", max(1.5, flow * 0.002), 2)],
        "bio": [blower("BIO AIR BLOWER", flow * 0.012), diff(max(20, int(flow / 6)))],
        "cft": [_p("SUBMERSIBLE PUMP", 2, 1, qh * 1.2, 2.0, "sub")],
        "lam": [],
        "ogt": [],
        "uv": [_p("UV FEED PUMP", 2, 1, qh * 1.1, 2.0), equip("UV SYSTEM", max(0.37, flow * 0.002))],
        "tw": [_p("TREATED WATER TRANSFER PUMP", 2, 1, qh * 1.1, 2.0)],
        "clar": [equip("CLARIFIER MECHANISM", 1.5)],
        "cpt": [_p("CLARIFIER PERMEATE TRANSFER PUMP", 2, 1, qh * 1.1, 2.0)],
        "srs": [_p("SLUDGE RECIRCULATION PUMP", 2, 1, qh * 1.0, 1.5, "sub")],
        "dsh": [_p("DAF SLUDGE TRANSFER PUMP", 2, 1, max(1.0, qh * 0.1), 1.5, "sub")],
        "thick": [_p("SLUDGE TRANSFER PUMP", 2, 1, max(3.0, qh * 0.08), 2.0)],
        "press": [equip("SCREW PRESS SYSTEM", max(1.5, flow * 0.001)), _p("DEWATERING FEED PUMP", 2, 1, max(2.0, qh * 0.05), 2.0),
                  dosing("POLY", 20, 1), equip("POLY UNIT", 0.75)],
        "mbr": [_p("MBR PERMEATE PUMP", 2, 1, qh * 1.1, 2.0), _p("MBR B/W PUMP", 2, 1, qh * 1.5, 2.0),
                blower("MBR AIR BLOWER", flow * 0.015), equip("MBR STACK", 0, max(1, math.ceil(flow / 500)))],
        "uf": [_p("UF FEED PUMP", 2, 1, qh * 1.1, 3.0), _p("UF BACKWASH PUMP", 1, 1, qh * 1.5, 2.0)],
        "mgf": [_p("FILTER FEED PUMP", 2, 1, qh * 1.1, 3.5)],
        "degas": [equip("DEGASSER TOWER", 0), blower("DEGASSER AIR BLOWER", max(1.5, flow * 0.002), 1),
                  _p("DEGASSED WATER TRANSFER PUMP", 2, 1, qh, 2.5)],
        "cip": [_p("CIP PUMP", 1, 1, max(5.0, qh * 0.5), 3.0)],
    }
    return t.get(key, [])


def default_ro(key, flow):
    kld = {"ro": 0.8 * flow, "rro": 0.2 * flow, "nf": 0.8 * flow}.get(key, flow)
    return dict(kld=round(kld), tds={"rro": 8000}.get(key, 3000), recovery={"rro": 60, "nf": 85}.get(key, 75),
                feed={"rro": "reject", "nf": "nf"}.get(key, "brackish"))


def catalog(flow=1000, hours=24):
    """systems the user can switch on, each with its default equipment for this flow; a system with types carries
    variants [{key, label, system, items}] and starts on the first"""
    out = []
    for key, label, name, sel, kind in CATALOG:
        c = dict(key=key, label=label, system=name, kind=kind)
        if kind == "ro":
            c["ro"] = default_ro(key, flow)
        else:
            c["items"] = default_items(key, flow, hours)
        if key in VARIANTS:
            c["variants"] = [dict(key=v, label=lab, system=nm, items=default_items(key, flow, hours, v))
                             for v, (lab, nm, _) in VARIANTS[key].items()]
            c["variant"] = c["variants"][0]["key"]
        out.append(c)
    return out


# ------------------------------------------------------------------ storage
def _path(pid):
    return os.path.join(STORE, re.sub(r"[^A-Za-z0-9_-]+", "_", pid) + ".json")


def save(data):
    os.makedirs(STORE, exist_ok=True)
    data = dict(data)
    if not str(data.get("id") or "").upper().startswith("MAN-"):     # new, or an edited ERP datasheet -> its own MAN copy
        data.pop("source", None)
        data["id"] = "MAN-" + time.strftime("%y%m%d-%H%M%S")
    data["saved"] = time.strftime("%Y-%m-%d %H:%M")
    with open(_path(data["id"]), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return data


def load(pid):
    if str(pid or "").upper().startswith("ERPDS-"):          # read live from the ERP
        import erp_datasheet
        return erp_datasheet.load(pid)
    with open(_path(pid), encoding="utf-8") as f:
        return json.load(f)


def delete(pid):
    try:
        os.remove(_path(pid))
        return True
    except OSError:
        return False


def listing():
    out = []
    if os.path.isdir(STORE):
        for fn in os.listdir(STORE):
            if fn.lower().endswith(".json"):
                try:
                    with open(os.path.join(STORE, fn), encoding="utf-8") as f:
                        m = json.load(f)
                except Exception:
                    continue
                out.append(dict(id=m.get("id"), customer=m.get("customer") or "", project=m.get("project") or "",
                                flow=m.get("flow"), plant_type=m.get("plant_type") or "", saved=m.get("saved") or "",
                                systems=sum(1 for s in m.get("systems") or [] if s.get("on", True)),
                                ro=[dict(key=s["key"], kld=(s.get("ro") or {}).get("kld"), wizard=bool((s.get("ro") or {}).get("array")))
                                    for s in m.get("systems") or [] if s.get("on", True) and BY_KEY.get(s.get("key"), ("",) * 5)[4] == "ro"]))
    return sorted(out, key=lambda r: r["saved"], reverse=True)


# ------------------------------------------------------------------ proposal shape
def _model(it):
    if it.get("model"):
        return it["model"]
    fl, hd, kw = float(it.get("flow") or 0), float(it.get("head") or 0), float(it.get("kw") or 0)
    s = (f"{fl:g} m3/hr" + (f" @ {hd:g} bar" if hd else "")) if fl else ""
    return (s + (f", {kw:g} kW" if kw else "")).strip(", ")


INSTR_WORDS = re.compile(r"FLOAT|TRANSMITTER|SENSOR|GAUGE|FLOW ?METER|ROTAMETER|SWITCH|ANALY[SZ]ER|INDICATOR")
LEVELS = ("LOW", "MID", "HIGH")


def is_instr(it):
    return it.get("kind") == "instr" or bool(INSTR_WORDS.search(str(it.get("desc") or "").upper()))


def float_levels(it):
    """switching levels of a level float row (LOW / MID / HIGH, each optional; default low + high)"""
    lv = [x for x in LEVELS if x in [str(v).upper() for v in (it.get("levels") or [])]]
    return lv or ["LOW", "HIGH"]


# valves / gauges on a pump or blower, by position in flow order (codes as on the WTT P&ID balloons)
POSITIONS = ("suction", "delivery")
VALVE_DESC = {"BFV": "BUTTERFLY VALVE", "NRV": "NON RETURN VALVE", "BV": "BALL VALVE", "GV": "GATE VALVE",
              "KGV": "KNIFE GATE VALVE", "PBFV": "PNEUMATIC BUTTERFLY VALVE", "PBV": "PNEUMATIC BALL VALVE",
              "GLV": "GLOBE VALVE", "YS": "Y-STRAINER", "PI": "PRESSURE GAUGE", "PT": "PRESSURE TRANSMITTER"}
STD_VALVES = {"pump": {"suction": ["BFV"], "delivery": ["NRV", "BFV", "PI"]},
              "sub": {"delivery": ["NRV"]},                 # submersible: NRV only (WTT-0774 reference)
              "blower": {"delivery": ["NRV", "BFV"]}}


# material of construction when the row has none (same defaults as the editor's MOC column)
MOC_DEFAULT = {"pump": "CI/SS316", "sub": "CI/CI", "blower": "CI", "dosing": "PP", "equip": "SS304", "diffuser": "EPDM"}


def pump_valves(it):
    """{position: [codes]} of a pump / blower row; WTT's standard set when the user picked none"""
    v = it.get("valves")
    if not isinstance(v, dict):
        return STD_VALVES.get(it.get("kind") or "pump", {})
    return {pos: [str(c).upper() for c in (v.get(pos) or []) if str(c).upper() in VALVE_DESC] for pos in POSITIONS}


def _rows(system, items):
    rows = []
    for it in items or []:
        q = int(float(it.get("qty") or 0))
        if q <= 0:
            continue
        kind = it.get("kind") or "pump"
        desc = str(it.get("desc") or "").upper().strip()
        if not desc:
            continue
        if is_instr(it):                                    # instruments: no motor, no pump-set valves
            if "FLOAT" in desc:                             # one float switch per level: LF qty = levels picked
                lv = float_levels(it)
                rows.append(dict(description="LEVEL FLOAT", parent=system, qty=len(lv), technical_description=" / ".join(lv)))
            else:
                rows.append(dict(description=desc, parent=system, qty=q, technical_description=str(it.get("note") or "")))
            continue
        duty = min(q, int(float(it.get("duty") or q)))
        fl, hd, kw = float(it.get("flow") or 0), float(it.get("head") or 0), float(it.get("kw") or 0)
        parent = system
        code = ""
        if kind == "dosing":
            chem = desc.replace("DOSING PUMP", "").strip() or "CHEMICAL"
            parent = f"{chem} DOSING"
            if not desc.endswith("DOSING PUMP"):
                desc = f"{chem} DOSING PUMP"
            lph = float(it.get("lph") or 0)
            code = f"{lph:g} LPH" if lph else ""
        if kind == "sub" and "SUBMERSIBLE" not in desc:
            desc = f"SUBMERSIBLE {desc}" if "PUMP" in desc else desc
        if kind in ("pump", "sub") and "PUMP" not in desc:
            desc += " PUMP"
        if kind == "blower" and "BLOWER" not in desc:
            desc += " BLOWER"
        moc = str(it.get("moc") or MOC_DEFAULT.get(kind, "")).upper().strip()
        row = dict(description=desc, parent=parent, qty=q, duty_qty=duty, standby_qty=q - duty, model=_model(it), item_code=code, moc=moc,
                   pump_flow=fl or "", design_flow=fl or "", pump_range=hd or "", design_range=hd or "",
                   pump_kw=kw or "", kw=kw or "", motor_kw=kw or "", technical_description=str(it.get("note") or ""))
        for fld in ("cap_text", "mesh"):                   # unit capacity / mesh text (ERP datasheet)
            if it.get(fld):
                row[fld] = str(it[fld])
        rows.append(row)
        # the valves and gauges on each pump / blower: the user's pick per position, else WTT's standard set
        if kind in ("pump", "sub", "blower"):
            vs = pump_valves(it)
            if it.get("valves"):                            # picked in the editor: the P&ID draws exactly these
                row["pid_valves"] = " | ".join(f"{pos.upper()}: {', '.join(vs[pos])}" for pos in POSITIONS if vs.get(pos))
            for pos in POSITIONS:
                for c in vs.get(pos) or []:
                    rows.append(dict(description=VALVE_DESC[c], parent=system, qty=q,
                                     technical_description=f"{pos.upper()} - {desc}"))
    return rows


def to_proposal(data):
    """the manual project in the shape of a saved costing-tool proposal (see the module docstring)"""
    flow = float(data.get("flow") or 0)
    results, selected = [], []
    for s in data.get("systems") or []:
        if not s.get("on", True) or s.get("key") not in BY_KEY:
            continue
        key, label, name, sel, kind = BY_KEY[s["key"]]
        name, sel = names(key, s.get("variant"))
        selected.append(sel)
        rows = [] if kind == "ro" else _rows(name, s.get("items"))
        has_level = any(is_instr(it) and re.search(r"FLOAT|LEVEL", str(it.get("desc") or "").upper()) for it in s.get("items") or [])
        if (kind == "plant" and key in ("eq", "nt", "lift", "cft", "srs", "thick", "bio", "dnt", "dist", "mbr", "cip", "cpt")
                and not has_level and data.get("source") != "erp"):    # the ERP datasheet names its own level instruments
            rows.append(dict(description="LEVEL TRANSMITTER", parent=name, qty=1))
        sys_flow = float((s.get("ro") or {}).get("kld") or flow) if kind == "ro" else flow
        results.append(dict(system=name, flow=sys_flow, system_qty=1, data=rows))
    pid = data.get("id") or "MAN-NEW"
    pt = data.get("plant_type") or "ETP"
    # client retention hours / water depth (optional: {"retention": {"eqt": 9, "bio": 6, ...}, "swd": 3.5}) in the
    # costing tool's own fields, so the civil sizing reads them as proposal values (WTT-1004, 2026-11-16)
    bf = {}
    ret_keys = dict(eqt="ret_in_hr_eqt", bio="ret_in_hr1", cft="ret_in_hr_cft", lft="ret_in_hr_cft", dnt="ret_in_hr_dnt",
                    anox="ret_in_hr_dnt", nt="ret_in_hr_nt", dt="ret_in_hr_dt", srs="ret_in_hr_srs", lam="ret_in_hr_lam",
                    uvf="ret_in_hr_uvf", tw="ret_in_hr_tw", ogt="ret_in_hr_ogt", lift="ret_in_hr_lift")
    for k, v in (data.get("retention") or {}).items():
        if k in ret_keys and v not in (None, ""):
            bf[ret_keys[k]] = v
    if data.get("swd"):
        bf["tank_height"] = data["swd"]
    go = dict(systemResults=results)
    if bf:
        go["blowerFormValues"] = bf
    return dict(proposal_id=pid, proposal_no=pid, customer=data.get("customer") or "", project=data.get("project") or "",
                project_name=data.get("project") or "", plant_type=pt, revision="R0", manual=True, country=data.get("country") or "",
                draft=dict(fields={"flow": flow, "plant-type": pt}, selectedSystems=selected,
                           generatedOutput=go, fixedROSlots={}))


def proposal(pid):
    return to_proposal(load(pid))


def ro_design(pid, slot="RO", project=None, client=None, hours=None):
    """(design, items) for a manual project's RO / RRO / NF, like costing_tool.from_proposal returns"""
    import ro_items
    import ro_sizing as rs
    m = load(pid)
    key = RO_SLOT.get(str(slot).upper(), "ro")
    s = next((x for x in m.get("systems") or [] if x.get("key") == key and x.get("on", True)), None) \
        or next((x for x in m.get("systems") or [] if BY_KEY.get(x.get("key"), ("",) * 5)[4] == "ro" and x.get("on", True)), None)
    ro = dict(default_ro(key, float(m.get("flow") or 100)), **((s or {}).get("ro") or {}))
    inp = dict(kld=float(ro.get("kld") or 100), tds=float(ro.get("tds") or 3000), feed=ro.get("feed") or "brackish",
               hours=float(hours or ro.get("hours") or 20), project=project or m.get("project") or None,
               client=client or m.get("customer") or None, force_custom=True)
    if ro.get("recovery"):
        r = float(ro["recovery"])
        inp["recovery"] = r * 100.0 if r <= 1 else r          # ro_sizing takes per cent
    d = rs.design(inp)
    apply_ro_overrides(d, ro)
    items = ro_items.build_items(d)
    for it in items.get("items") or []:                     # costing-tool rows carry a 'type'; the generated ones 'renamed'
        it.setdefault("type", it.get("renamed") or "")
    d["source"] = dict(manual=True, proposal=pid, slot=slot)
    return d, items


def apply_ro_overrides(d, ro):
    """the RO 3D manual wizard's choices on top of the sizing: per-stage array (vessels, elements, PSI, membrane,
    booster), HPP and feed pump models / working + standby, skid options.  Missing keys keep the sizing."""
    arr = ro.get("array") or []
    if arr:
        base = d.get("array") or []
        new = []
        for i, a in enumerate(arr):
            st = dict(base[min(i, len(base) - 1)]) if base else {}
            st["stage"] = i + 1
            for k_in, k_out in (("vessels", "vessels"), ("elems", "elems_per_vessel"), ("psi", "psi")):
                if a.get(k_in) not in (None, ""):
                    st[k_out] = int(float(a[k_in]))
            if a.get("membrane"):
                st["membrane"] = a["membrane"]
            psi, ne = st.get("psi", 300), st.get("elems_per_vessel", 6)
            if ne == 6:                           # same rule as ro_sizing.custom_design.vessel_part
                st["vessel_part"] = f"SE LIBRARIES\RO PRESSURE VESSEL\PROTEC\{psi} PSI\PROTEC_PV_{psi}PSI_STDPORT_6E.par"
            elif ne != 1:
                st["vessel_part"] = f"PLACEHOLDER:8IN:{ne}E:{psi}PSI"
            b = a.get("booster") or {}
            st["booster_pump"] = bool(b.get("on"))
            new.append(st)
        d["array"] = new
        bo = []
        for st, a in zip(new, arr):
            b = a.get("booster") or {}
            if b.get("on"):
                bo.append(dict(stage=st["stage"], model=b.get("model") or None, family=b.get("model") or "CRN",
                               flow_m3h=st.get("feed_m3h"), head_bar=float(b.get("head_bar") or 3),
                               working=int(b.get("working") or 1), standby=int(b.get("standby") or 0)))
        d.setdefault("pumps", {})["boosters"] = bo
        mem = d.setdefault("membranes", {})
        mem["vessels"] = sum(st["vessels"] for st in new)
        mem["elements"] = sum(st["vessels"] * st.get("elems_per_vessel", 6) for st in new)
        mems = [a.get("membrane") for a in arr if a.get("membrane")]
        if mems:
            mem["model"] = " / ".join(dict.fromkeys(mems))
    pumps = d.setdefault("pumps", {})
    h = ro.get("hpp") or {}
    if h:
        pumps["hpp"] = dict(pumps.get("hpp", {}), **{k: v for k, v in dict(model=h.get("model") or None, working=int(h.get("working") or 1),
                                                                                standby=int(h.get("standby") or 0)).items() if v is not None})
    f = ro.get("feed_pump")
    if f is not None:
        if f.get("on", True):
            pumps["feed_pump"] = dict(pumps.get("feed_pump", {}), **{k: v for k, v in dict(model=f.get("model") or None, working=int(f.get("working") or 1),
                                                                                              standby=int(f.get("standby") or 0)).items() if v is not None})
        else:
            pumps.pop("feed_pump", None)
    if ro.get("options"):
        d["options"] = dict(d.get("options") or {}, **ro["options"])
    return d
