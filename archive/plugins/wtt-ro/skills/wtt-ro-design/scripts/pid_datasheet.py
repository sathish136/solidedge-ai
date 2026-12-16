"""P&ID automation data sheets: one questionnaire per system, filled before the P&ID is drawn.

The user's "P&ID Automation - Pre Treatment system" document (2026-10-29) lists, per system, the data the designer
needs (S.NO | Description | Remarks).  Its pretreatment lists are copied word for word below; the other systems
(neutralization, MBR, CTS, UF, RO, CIP, degasser, press ...) follow the same pattern.

Every field has a role that ties it to the P&ID wizard's equipment rows (pid_wizard.area_rows), so the sheet is
pre-filled from the proposal and the values the designer types flow back into the drawing:

    tank.cap / tank.dims            tank row capacity -> tank label + tank list ("120 m3, 6.0 x 5.0 x 4.0 m")
    unit.qty / unit.cap / unit.model / unit.moc / unit.mesh     the equipment unit row (screener, CT, press ...)
    pump[KEY].qty / .cap / .head    pump row of the system (KEY: word in the pump description, '' = main pump);
                                    qty "4 + 1" = duty + standby
    blower.qty / .cap / .dp         blower row
    dosing.qty / .lph / .chem       dosing row
    instr.LT|LF|PI|PT|pH|DO|EMFM.qty   instrument rows; instr.EMFM.range -> "Q: 0-50 M3/HR" on the sheet
    anything else                   kept as data (printed in the exported data sheet)
"""
import collections
import datetime
import os
import re

PRE = "P&ID Automation"

# (title, words in the costing system name, [(description, role)])
SHEETS = [
    ("BAR SCREENER", ("BAR SCREEN",), [
        ("Bar Screener Quantity (No's)", "unit.qty"), ("Capacity", "unit.cap"), ("Bar Spacing (mm)", "unit.mesh"),
        ("Cleaning (Manual / Mechanical)", "unit.model"), ("MOC", "unit.moc")]),
    ("ROTARY BRUSH SCREENER", ("SCREENER",), [
        ("Rotary Brush Screener Quantity (No's)", "unit.qty"), ("Capacity", "unit.cap"), ("Mesh Size", "unit.mesh"),
        ("MOC", "unit.moc"), ("Model", "unit.model")]),
    ("LIFTING SUMP", ("LIFTING",), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"), ("Lifting Hoist Quantity (No's)", "hoist.qty"),
        ("Level Float Quantity (No's) (Low / High)", "instr.LF.qty"), ("Level Float Location", "instr.LF.loc"),
        ("Lifting Pump Capacity (m3/Hr)", "pump.cap"), ("Lifting Pump Head (m)", "pump.head"),
        ("Lifting Pump Quantity (No's) (Duty + Standby)", "pump.qty"),
        ("Electromagnetic Flow Meter Quantity (No's)", "instr.EMFM.qty"), ("Electromagnetic Flow Meter Location", "instr.EMFM.loc"),
        ("Electromagnetic Flow Meter Flow Range", "instr.EMFM.range")]),
    ("EQUALIZATION SYSTEM", ("EQUALI",), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"),
        ("Level Transmitter Quantity (No's)", "instr.LT.qty"), ("Level Transmitter Location", "instr.LT.loc"),
        ("Level Transmitter Type", "instr.LT.type"),
        ("Electromagnetic Flow Meter Quantity (No's)", "instr.EMFM.qty"), ("Electromagnetic Flow Meter Location", "instr.EMFM.loc"),
        ("Electromagnetic Flow Meter Flow Range", "instr.EMFM.range"),
        ("Transfer Pump Capacity (m3/Hr)", "pump.cap"), ("Transfer Pump Head (m)", "pump.head"),
        ("Transfer Pump Quantity (No's) (Duty + Standby)", "pump.qty"),
        ("Dosing Pump Quantity (No's)", "dosing.qty"), ("Dosing Pump Capacity (LPH)", "dosing.lph"), ("Dosing Chemical", "dosing.chem"),
        ("pH Sensor for Automation", "instr.pH.auto"), ("pH Sensor Location", "instr.pH.loc"),
        ("pH Sensor Quantity (No's)", "instr.pH.qty"), ("pH Sensor Range", "instr.pH.range")]),
    ("COOLING TOWER", ("COOLING",), [
        ("Capacity (m3/day)", "unit.cap"), ("Circulation Pump Capacity (m3/Hr)", "pump.cap"),
        ("Circulation Pump Head (m)", "pump.head"), ("Circulation Pump Quantity (No's)", "pump.qty"),
        ("Pressure Gauge Quantity (No's)", "instr.PI.qty"), ("Pressure Gauge Location", "instr.PI.loc")]),
    ("DISSOLVED AIR FLOTATION SYSTEM", ("DAF", "DISSOLVED"), [
        ("DAF", "unit.model"), ("DAF Scraper Mechanism", "daf.scraper"), ("DAF Nanobubble Generation Pump", "daf.nbp"),
        ("Air Flow Indicator Quantity (No's)", "afi.qty"), ("Air Flow Indicator Location", "afi.loc"),
        ("Pressure Gauge Quantity (No's)", "instr.PI.qty"), ("Pressure Gauge Location", "instr.PI.loc"),
        ("Nanobubble Pump Capacity (m3/Hr)", "pump[BUBBLE].cap"), ("Nanobubble Pump Head (m)", "pump[BUBBLE].head"),
        ("Nanobubble Pump Quantity (No's)", "pump[BUBBLE].qty"),
        ("Level Float Quantity (No's) (Low / High)", "instr.LF.qty"), ("Level Float Location", "instr.LF.loc"),
        ("Sludge Pump Capacity (m3/Hr)", "pump[SLUDGE].cap"), ("Sludge Pump Head (m)", "pump[SLUDGE].head"),
        ("Sludge Pump Quantity (No's)", "pump[SLUDGE].qty")]),
    ("DISTRIBUTION TANK", ("DISTRIBUTION",), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"), ("Diffuser Quantity (No's)", "diffuser.qty"),
        ("Airline Piping MOC", "airline.moc")]),
    ("BIOLOGICAL SYSTEM", ("BIOLOG",), [
        ("No. of Biological Tanks", "bio.tanks"), ("Biological Tank - 1 Capacity (m3)", "tank.cap"),
        ("Biological Tank - 1 Dimensions", "tank.dims"), ("Biological Tank - 2 Capacity (m3)", "tank2.cap"),
        ("Biological Tank - 2 Dimensions", "tank2.dims"), ("Biological Tank - 1 & 2 Diffuser Quantity (No's)", "diffuser.qty"),
        ("Biological Tank - 1 & 2 Diffuser Type", "diffuser.type"), ("Biological Tank - 1 & 2 Diffuser MOC", "diffuser.moc"),
        ("Biological Tank - 1 & 2 Airline Piping MOC", "airline.moc"),
        ("DO Sensor Quantity (No's)", "instr.DO.qty"), ("DO Sensor Range", "instr.DO.range"), ("DO Sensor Location", "instr.DO.loc"),
        ("Blower Quantity (No's) (Duty + Standby)", "blower.qty"), ("Blower Capacity (m3/hr)", "blower.cap"),
        ("Blower Differential Pressure (mbar)", "blower.dp"),
        ("Pressure Transmitter Quantity (No's)", "instr.PT.qty"), ("Pressure Transmitter Location", "instr.PT.loc"),
        ("Pressure Transmitter Range (bar)", "instr.PT.range"),
        ("Pressure Gauge Quantity (No's)", "instr.PI.qty"), ("Pressure Gauge Location", "instr.PI.loc"),
        ("Pressure Gauge Range (bar)", "instr.PI.range")]),
    ("LAMELLA SETTLER FEED TANK", ("CLARIFIER FEED", "LAMELLA FEED", "SETTLER FEED"), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"), ("Diffuser Quantity (No's)", "diffuser.qty"),
        ("Diffuser Type", "diffuser.type"), ("Diffuser Make", "diffuser.make"), ("Airline Piping MOC", "airline.moc")]),
    ("LAMELLA SETTLER", ("LAMELLA", "SETTLER"), [
        ("Lamella Settler Quantity (No's)", "lamella.qty"), ("Lamella Settler Packs", "lamella.packs"),
        ("Lamella Settler Frame MOC", "lamella.moc"), ("Angle of Inclination for Packs", "lamella.angle"),
        ("Pump Quantity (No's)", "pump.qty"), ("Pump Capacity (m3/hr)", "pump.cap"), ("Pump Head (m)", "pump.head")]),
    ("BIOLOGICAL SLUDGE THICKENER", ("THICKENER",), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"), ("Biological Sludge Thickener", "unit.model"),
        ("Piping for Sludge Thickener", "thick.piping"), ("Piping MOC", "thick.moc")]),
    # ---- the other systems, same pattern
    ("NEUTRALIZATION SYSTEM", ("NEUTRALI",), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"),
        ("pH Sensor Quantity (No's)", "instr.pH.qty"), ("pH Sensor Location", "instr.pH.loc"), ("pH Sensor Range", "instr.pH.range"),
        ("Dosing Pump Quantity (No's)", "dosing.qty"), ("Dosing Pump Capacity (LPH)", "dosing.lph"), ("Dosing Chemical", "dosing.chem"),
        ("Transfer Pump Capacity (m3/Hr)", "pump.cap"), ("Transfer Pump Head (m)", "pump.head"),
        ("Transfer Pump Quantity (No's) (Duty + Standby)", "pump.qty"),
        ("Level Transmitter Quantity (No's)", "instr.LT.qty"), ("Level Transmitter Location", "instr.LT.loc"),
        ("Electromagnetic Flow Meter Quantity (No's)", "instr.EMFM.qty"), ("Electromagnetic Flow Meter Flow Range", "instr.EMFM.range")]),
    ("DE-NITRIFICATION SYSTEM", ("NITRIFICATION",), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"), ("Mixer Quantity (No's)", "mixer.qty"),
        ("Recirculation Pump Capacity (m3/Hr)", "pump.cap"), ("Recirculation Pump Head (m)", "pump.head"),
        ("Recirculation Pump Quantity (No's) (Duty + Standby)", "pump.qty"),
        ("DO / ORP Sensor Quantity (No's)", "instr.DO.qty"), ("DO / ORP Sensor Location", "instr.DO.loc")]),
    ("CIRCULAR CLARIFIER", ("CLARIFIER",), [
        ("Clarifier Quantity (No's)", "unit.qty"), ("Clarifier Diameter x Depth (m)", "tank.dims"),
        ("Clarifier Mechanism / Drive", "unit.model"), ("Launder & Weir MOC", "unit.moc"),
        ("Sludge Pump Capacity (m3/Hr)", "pump.cap"), ("Sludge Pump Head (m)", "pump.head"),
        ("Sludge Pump Quantity (No's) (Duty + Standby)", "pump.qty")]),
    ("SLUDGE RECIRCULATION SYSTEM (SRS)", ("SRS",), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"),
        ("Sludge Recirculation Pump Capacity (m3/Hr)", "pump.cap"), ("Sludge Recirculation Pump Head (m)", "pump.head"),
        ("Sludge Recirculation Pump Quantity (No's) (Duty + Standby)", "pump.qty"),
        ("Level Float Quantity (No's) (Low / High)", "instr.LF.qty"),
        ("Electromagnetic Flow Meter Quantity (No's)", "instr.EMFM.qty"), ("Electromagnetic Flow Meter Flow Range", "instr.EMFM.range")]),
    ("DO INCREASE SYSTEM", ("DO INCREASE",), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"), ("Diffuser Quantity (No's)", "diffuser.qty"),
        ("Blower Quantity (No's) (Duty + Standby)", "blower.qty"), ("Blower Capacity (m3/hr)", "blower.cap"),
        ("Blower Differential Pressure (mbar)", "blower.dp"),
        ("DO Sensor Quantity (No's)", "instr.DO.qty"), ("DO Sensor Range", "instr.DO.range")]),
    ("OIL & GREASE TRAP", ("OIL", "GREASE"), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"), ("Oil Skimmer Quantity (No's)", "skimmer.qty"),
        ("Oil Collection Tank Capacity (m3)", "oil.tank")]),
    ("MBR SYSTEM", ("MBR",), [
        ("No. of MBR Tanks", "mbr.tanks"), ("MBR Tank Capacity (m3)", "tank.cap"), ("MBR Tank Dimensions", "tank.dims"),
        ("Membrane Type / Make", "mbr.make"), ("No. of Membrane Stacks / Modules", "mbr.stacks"),
        ("Permeate Pump Capacity (m3/Hr)", "pump[PERMEATE].cap"), ("Permeate Pump Head (m)", "pump[PERMEATE].head"),
        ("Permeate Pump Quantity (No's) (Duty + Standby)", "pump[PERMEATE].qty"),
        ("Backwash Pump Capacity (m3/Hr)", "pump[B/W].cap"), ("Backwash Pump Quantity (No's) (Duty + Standby)", "pump[B/W].qty"),
        ("Sludge / Drain Pump Quantity (No's) (Duty + Standby)", "pump[DRAIN].qty"),
        ("MBR Blower Quantity (No's) (Duty + Standby)", "blower.qty"), ("MBR Blower Capacity (m3/hr)", "blower.cap"),
        ("MBR Blower Differential Pressure (mbar)", "blower.dp"),
        ("Pressure Transmitter Quantity (No's)", "instr.PT.qty"), ("Pressure Transmitter Range (bar)", "instr.PT.range"),
        ("Level Transmitter Quantity (No's)", "instr.LT.qty"),
        ("Electromagnetic Flow Meter Quantity (No's)", "instr.EMFM.qty"), ("Electromagnetic Flow Meter Flow Range", "instr.EMFM.range"),
        ("CIP Dosing Pump Quantity (No's)", "dosing.qty"), ("CIP Dosing Pump Capacity (LPH)", "dosing.lph"),
        ("CIP Chemical", "dosing.chem")]),
    ("COLOUR / CONTAMINANT REMOVAL (CTS)", ("CTS", "COLOR", "COLOUR", "CONTAMINANT", "SUSPENDS", "TARS"), [
        ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"), ("Agitator Quantity (No's)", "agitator.qty"),
        ("Dosing Pump Quantity (No's)", "dosing.qty"), ("Dosing Pump Capacity (LPH)", "dosing.lph"), ("Dosing Chemical", "dosing.chem"),
        ("pH Sensor Quantity (No's)", "instr.pH.qty"), ("pH Sensor Range", "instr.pH.range"),
        ("Transfer Pump Capacity (m3/Hr)", "pump.cap"), ("Transfer Pump Head (m)", "pump.head"),
        ("Transfer Pump Quantity (No's) (Duty + Standby)", "pump.qty"),
        ("Sludge Pump Quantity (No's)", "pump[SLUDGE].qty")]),
    ("ULTRA FILTRATION (UF)", ("ULTRA", "UF "), [
        ("UF Module Quantity (No's)", "uf.modules"), ("UF Module Model", "unit.model"),
        ("UF Feed Pump Capacity (m3/Hr)", "pump[FEED].cap"), ("UF Feed Pump Head (m)", "pump[FEED].head"),
        ("UF Feed Pump Quantity (No's) (Duty + Standby)", "pump[FEED].qty"),
        ("Backwash Pump Capacity (m3/Hr)", "pump[BACK].cap"), ("Backwash Pump Quantity (No's)", "pump[BACK].qty"),
        ("Auto Strainer / Pre-filter", "uf.strainer"), ("Air Scour Blower", "blower.qty"),
        ("Pressure Transmitter Quantity (No's)", "instr.PT.qty"),
        ("Electromagnetic Flow Meter Quantity (No's)", "instr.EMFM.qty"), ("Electromagnetic Flow Meter Flow Range", "instr.EMFM.range"),
        ("CEB Dosing Pump Quantity (No's)", "dosing.qty"), ("CEB Dosing Pump Capacity (LPH)", "dosing.lph"),
        ("CEB Chemical", "dosing.chem")]),
    ("PRESSURE / CARBON FILTERS", ("QUARTZ", "PRESSURE SAND", "MULTI GRADE", "MGF", "ACF", "CARBON"), [
        ("Filter Quantity (No's)", "unit.qty"), ("Filter Diameter x Height (mm)", "unit.cap"), ("Filter Media", "filter.media"),
        ("Filter MOC", "unit.moc"), ("Feed Pump Capacity (m3/Hr)", "pump.cap"), ("Feed Pump Head (m)", "pump.head"),
        ("Feed Pump Quantity (No's) (Duty + Standby)", "pump.qty"), ("Backwash Pump Quantity (No's)", "pump[BACK].qty"),
        ("Pressure Gauge Quantity (No's)", "instr.PI.qty"), ("Electromagnetic Flow Meter Quantity (No's)", "instr.EMFM.qty")]),
    ("SOFTENER", ("SOFTENER",), [
        ("Softener Vessel Quantity (No's)", "unit.qty"), ("Vessel Diameter x Height (mm)", "unit.cap"),
        ("Resin Volume (L)", "sf.resin"), ("Brine Tank Capacity (L)", "sf.brine"),
        ("Feed Pump Quantity (No's) (Duty + Standby)", "pump.qty"), ("Hardness Analyser", "sf.analyser")]),
    ("DEGASSER SYSTEM", ("DEGASSER",), [
        ("Degasser Tower Quantity (No's)", "unit.qty"), ("Tower Diameter x Height (m)", "unit.cap"),
        ("Packing Media", "degas.media"), ("Tower MOC", "unit.moc"),
        ("Degasser Blower Quantity (No's)", "blower.qty"), ("Blower Capacity (m3/hr)", "blower.cap"),
        ("Transfer Pump Capacity (m3/Hr)", "pump.cap"), ("Transfer Pump Head (m)", "pump.head"),
        ("Transfer Pump Quantity (No's) (Duty + Standby)", "pump.qty"),
        ("pH Sensor Quantity (No's)", "instr.pH.qty"), ("Level Float Quantity (No's) (Low / High)", "instr.LF.qty")]),
    ("REVERSE OSMOSIS SYSTEM", ("REVERSE OSMOSIS", "RO SYSTEM", "RAW WATER RO", "NANO", "NF SYSTEM", "REJECT RO", "RRO"), [
        ("Plant Capacity (m3/day)", "ro.cap"), ("Recovery (%)", "ro.recovery"), ("Array / Stages", "ro.array"),
        ("Membrane Model & Quantity", "ro.membrane"), ("Pressure Vessel Quantity (No's)", "ro.vessels"),
        ("RO Feed Pump Capacity (m3/Hr)", "pump[FEED].cap"), ("RO Feed Pump Head (m)", "pump[FEED].head"),
        ("RO Feed Pump Quantity (No's) (Duty + Standby)", "pump[FEED].qty"),
        ("Cartridge Filter Quantity (No's) / Micron", "ro.cf"),
        ("High Pressure Pump Capacity (m3/Hr)", "pump[HIGH].cap"), ("High Pressure Pump Pressure (bar)", "pump[HIGH].head"),
        ("High Pressure Pump Quantity (No's)", "pump[HIGH].qty"), ("Booster Pump Quantity (No's)", "pump[BOOSTER].qty"),
        ("Dosing Pumps (Antiscalant / SMBS / Acid) Quantity (No's)", "dosing.qty"),
        ("Electromagnetic Flow Meter Quantity (Feed / Permeate / Reject)", "instr.EMFM.qty"),
        ("Pressure Transmitter / Gauge Quantity (No's)", "instr.PT.qty"),
        ("Conductivity / pH Sensor Quantity (No's)", "ro.cs")]),
    ("CIP SYSTEM", ("CIP",), [
        ("CIP Tank Capacity (m3)", "tank.cap"), ("CIP Pump Capacity (m3/Hr)", "pump.cap"), ("CIP Pump Head (m)", "pump.head"),
        ("CIP Pump Quantity (No's)", "pump.qty"), ("CIP Cartridge Filter", "cip.cf"), ("Heater (kW)", "cip.heater"),
        ("Dosing Pump Quantity (No's)", "dosing.qty"), ("Dosing Chemical", "dosing.chem")]),
    ("SLUDGE DEWATERING (PRESS)", ("SCREW PRESS", "BELT PRESS", "FILTER PRESS", "DECANTER"), [
        ("Press Quantity (No's)", "unit.qty"), ("Press Capacity (kg DS/hr or m3/hr)", "unit.cap"), ("Press Model", "unit.model"),
        ("Sludge Feed Pump Capacity (m3/Hr)", "pump.cap"), ("Sludge Feed Pump Head (m)", "pump.head"),
        ("Sludge Feed Pump Quantity (No's) (Duty + Standby)", "pump.qty"),
        ("Polymer Dosing Pump Quantity (No's)", "dosing.qty"), ("Polymer Dosing Pump Capacity (LPH)", "dosing.lph"),
        ("Polymer Preparation Tank / Poly Unit", "press.poly"), ("Wash Water Pump Quantity (No's)", "pump[WASH].qty")]),
    ("UV SYSTEM", ("UV",), [
        ("UV System Quantity (No's)", "unit.qty"), ("UV Capacity (m3/Hr)", "unit.cap"), ("UV Model", "unit.model"),
        ("Feed Pump Capacity (m3/Hr)", "pump.cap"), ("Feed Pump Head (m)", "pump.head"),
        ("Feed Pump Quantity (No's) (Duty + Standby)", "pump.qty")]),
]
GENERIC = ("SYSTEM", (), [
    ("Tank Capacity (m3)", "tank.cap"), ("Tank Dimensions", "tank.dims"),
    ("Pump Capacity (m3/Hr)", "pump.cap"), ("Pump Head (m)", "pump.head"), ("Pump Quantity (No's) (Duty + Standby)", "pump.qty"),
    ("Level Float Quantity (No's)", "instr.LF.qty"), ("Electromagnetic Flow Meter Quantity (No's)", "instr.EMFM.qty")])
INSTR_KEYS = ("LT", "LF", "PI", "PT", "pH", "DO", "EMFM")
INSTR_DESC = {"LT": "LEVEL TRANSMITTER", "LF": "LEVEL FLOAT SWITCH", "PI": "PRESSURE GAUGE", "PT": "PRESSURE TRANSMITTER",
              "pH": "pH SENSOR", "DO": "DO SENSOR", "EMFM": "ELECTROMAGNETIC FLOW METER"}


def sheet_for(name):
    n = (name or "").upper()
    for title, words, fields in SHEETS:
        if any(w in n for w in words):
            return title, fields
    return n.title().upper() or "SYSTEM", GENERIC[2]


def _num(s):
    m = re.search(r"-?\d+(?:\.\d+)?", str(s or ""))
    return float(m.group(0)) if m else None


def _fmt(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v or "")
    return f"{v:g}"


def _pump_rows(rows, si, key=""):
    pr = [r for r in rows if r.get("group") == "pump" and _owner(r) == str(si)]
    if key:
        hit = [r for r in pr if key in (r.get("desc") or "").upper()]
        return hit[:1]
    return pr[:1]


def _owner(r):
    """system index a row belongs to ('ro|...' rows of an RO sheet belong to its single system 0)"""
    rid = str(r.get("id", ""))
    if rid.startswith("ro|"):
        return "0"
    if r.get("attach") and not rid.endswith(("|tank", "|unit")):
        return str(r["attach"]).split("|")[0]
    return rid.split("|")[0]


def _row(rows, si, grp):
    return next((r for r in rows if r.get("group") == grp and _owner(r) == str(si)), None)


def _parse_cap(text):
    """'62.5 m3/hr @ 1.5 bar, 5.5 kW' -> (62.5, head in m)"""
    t = str(text or "")
    q = re.search(r"(\d+(?:\.\d+)?)\s*m3/h", t, re.I)
    hb = re.search(r"@\s*(\d+(?:\.\d+)?)\s*bar", t, re.I)
    hm = re.search(r"@\s*(\d+(?:\.\d+)?)\s*m\b", t, re.I)
    head = float(hm.group(1)) if hm else (round(float(hb.group(1)) * 10.2, 1) if hb else None)
    return (float(q.group(1)) if q else None), head


def build(area, rows, flow=0):
    """data sheets of one P&ID area: [{si, system, title, fields: [{id, no, label, role, value}]}], pre-filled from the
    proposal (parsed systems) and the current equipment rows"""
    out = []
    for si, s in enumerate(area.get("systems") or []):
        if s.get("ref"):                                   # DAF outline on the pretreatment sheet: data on its own sheet
            continue
        title, fields = sheet_for(s.get("name"))
        unit = next((r for r in rows if r.get("id") == f"{si}|unit"), None)
        tank = next((r for r in rows if r.get("id") == f"{si}|tank"), None)
        dosing, blower = _row(rows, si, "dosing"), _row(rows, si, "blower")
        saved = (s.get("datasheet") or {})
        vals = []
        for k, (label, role) in enumerate(fields):
            v = saved.get(role)
            if v in (None, ""):
                v = prefill(role, s, si, rows, unit, tank, dosing, blower, flow)
            vals.append(dict(id=f"{si}|{role}|{k}", no=k + 1, label=label, role=role, value="" if v is None else str(v)))
        out.append(dict(si=si, system=s.get("name"), title=title, fields=vals))
    return out


def prefill(role, s, si, rows, unit, tank, dosing, blower, flow):
    m = re.match(r"pump(?:\[([^\]]+)\])?\.(qty|cap|head)$", role)
    if m:
        pr = _pump_rows(rows, si, m.group(1) or "")
        if not pr:
            return None
        r = pr[0]
        if m.group(2) == "qty":
            d, sb = int(r.get("duty") or 0), int(r.get("standby") or 0)
            return f"{d} + {sb}" if sb else str(int(r.get("qty") or 0))
        q, h = _parse_cap(r.get("capacity"))
        return _fmt(q) if m.group(2) == "cap" and q else (_fmt(h) if m.group(2) == "head" and h else None)
    m = re.match(r"instr\.(\w+)\.(qty|range)$", role)
    if m:
        r = next((r for r in rows if r.get("id") == f"{si}|instr|{m.group(1)}"), None) or \
            next((r for r in rows if r.get("group") == "instr" and _owner(r) == str(si) and (r.get("add") or "") == f"i_{m.group(1)}"), None)
        if m.group(2) == "qty":
            return str(int(r.get("qty") or 0)) if r else "0"
        if m.group(1) == "EMFM" and r and r.get("capacity"):
            return r["capacity"]
        if m.group(1) == "EMFM" and flow:
            return f"0-{_fmt(max(5, round(flow / 24.0 * 1.3)))} m3/hr"
        return {"pH": "0-14", "DO": "0-20 mg/l", "PT": "0-10", "PI": "0-10"}.get(m.group(1))
    if role == "unit.qty" and unit:
        return str(int(unit.get("qty") or 1))
    caps, meshes = s.get("caps") or {}, s.get("meshes") or {}      # ERP datasheet: capacity / mesh of the unit
    if role == "unit.cap" and caps:
        return next(iter(caps.values()))
    if role == "unit.mesh" and meshes:
        return next(iter(meshes.values()))
    if role == "unit.model" and caps:
        return None                                                   # the datasheet names no model
    if role in ("unit.cap", "unit.model") and unit:
        return unit.get("capacity") or None
    if role == "unit.moc" and unit:
        return unit.get("moc") if unit.get("moc") not in ("-", None) else None
    if role == "tank.cap" and tank and _num(tank.get("capacity")):
        return _fmt(_num(tank.get("capacity")))
    if role == "tank.dims" and tank and "," in (tank.get("capacity") or ""):
        return tank["capacity"].split(",", 1)[1].strip()
    if role == "dosing.qty":
        return str(int(dosing.get("qty") or 0)) if dosing else "0"
    if role == "dosing.lph" and dosing:
        return _fmt(_num(dosing.get("capacity"))) if _num(dosing.get("capacity")) else None
    if role == "dosing.chem" and dosing:
        return re.sub(r"\s*DOSING\s*PUMP.*$", "", dosing.get("desc") or "").strip() or None
    if role == "blower.qty" and blower:
        d, sb = int(blower.get("duty") or 0), int(blower.get("standby") or 0)
        return f"{d} + {sb}" if sb else str(int(blower.get("qty") or 0))
    if role == "blower.cap" and blower:
        return _fmt(_num(blower.get("capacity"))) if _num(blower.get("capacity")) else None
    if role == "diffuser.qty" and s.get("diffusers"):
        return str(int(round(s["diffusers"])))
    if role == "mbr.stacks" and s.get("stacks"):
        return str(int(s["stacks"]))
    if role in ("ro.cap",) and flow:
        return _fmt(flow)
    if role == "unit.cap" and "COOLING" in (s.get("name") or "").upper() and flow:
        return _fmt(flow)
    return None


def _split_qty(v):
    nums = [int(float(x)) for x in re.findall(r"\d+(?:\.\d+)?", str(v or ""))]
    if not nums:
        return None
    if len(nums) >= 2:
        return nums[0] + nums[1], nums[0], nums[1]
    return nums[0], nums[0], 0


def apply(area_code, rows, sheets, kind="plant"):
    """data sheet values -> equipment rows (qty, duty / standby, capacity text, instruments, dosing, blowers, tank
    capacity); rows that do not exist yet are added on the system's unit (not on RO sheets, whose equipment comes
    from the RO design).  Returns (rows, datasheets by si)."""
    rows = [dict(r) for r in rows]
    by_si = {}
    for sh in sheets or []:
        si = sh["si"]
        vals = {f["role"]: (f.get("value") or "").strip() for f in sh["fields"]}
        by_si[si] = vals
        unit_id = next((r["id"] for r in rows if r.get("id") in (f"{si}|tank", f"{si}|unit")), None)

        def add_row(group, add, tag_pre, desc, qty, extra=None):
            if kind == "ro" or not unit_id:
                return None
            n = len([r for r in rows if str(r.get("tag", "")).startswith(tag_pre + "-")])
            row = dict(id=f"new|ds|{si}|{add}|{len(rows)}", add=add, attach=unit_id or "", group=group,
                       tag=f"{tag_pre}-{area_code + 1 + n}", desc=desc, qty=qty, duty=qty, standby=0, moc="-",
                       capacity="", scope="wtt")
            row.update(extra or {})
            # keep it with its unit in the table
            idx = max([i for i, r in enumerate(rows) if _owner(r) == str(si) or r.get("id") == unit_id] + [len(rows) - 1])
            rows.insert(idx + 1, row)
            return row

        # pumps
        keys = sorted({re.match(r"pump(?:\[([^\]]+)\])?\.", r).group(1) or "" for r in vals if r.startswith("pump")})
        for key in keys:
            p = f"pump[{key}]" if key else "pump"
            q = _split_qty(vals.get(f"{p}.qty"))
            cap, head = _num(vals.get(f"{p}.cap")), _num(vals.get(f"{p}.head"))
            pr = _pump_rows(rows, si, key)
            if not pr and q and q[0] > 0:
                sub = any(w in (sh["system"] or "").upper() for w in ("LIFTING", "SUMP", "SRS", "NITRIFICATION"))
                new = add_row("pump", "sub" if sub else "smp", "SBP" if sub else "SMP",
                              (f"{key} PUMP" if key else "TRANSFER PUMP").replace("[", "").replace("]", ""), q[0],
                              dict(duty=q[1], standby=q[2], moc="CI/CI" if sub else "CI/SS316"))
                pr = [new] if new else []
            for r in pr:
                if q:
                    r["qty"], r["duty"], r["standby"] = q
                if cap or head:
                    r["capacity"] = (f"{_fmt(cap)} m3/hr" if cap else "") + (f" @ {_fmt(head)} m" if head else "")
        # instruments
        for k in INSTR_KEYS:
            qv = vals.get(f"instr.{k}.qty")
            if qv in (None, ""):
                continue
            n = int(_num(qv) or 0)
            r = next((r for r in rows if r.get("id") == f"{si}|instr|{k}"), None) or \
                next((r for r in rows if r.get("group") == "instr" and _owner(r) == str(si) and r.get("add") == f"i_{k}"), None)
            if r is None and n > 0:
                r = add_row("instr", f"i_{k}", k.upper(), INSTR_DESC[k], n)
            if r is not None:
                r["qty"] = r["duty"] = n
                if k == "EMFM" and vals.get("instr.EMFM.range"):
                    r["capacity"] = vals["instr.EMFM.range"]
                elif vals.get(f"instr.{k}.range"):
                    r["capacity"] = vals[f"instr.{k}.range"]
        # dosing
        dq = vals.get("dosing.qty")
        if dq not in (None, ""):
            n = int(_num(dq) or 0)
            r = _row(rows, si, "dosing")
            chem = vals.get("dosing.chem") or ""
            if r is None and n > 0:
                r = add_row("dosing", "dosing", "DP", f"{chem or 'CHEMICAL'} DOSING PUMP", n, dict(moc="PP"))
            if r is not None:
                r["qty"], r["duty"], r["standby"] = n, n, 0
                if chem:
                    r["desc"] = f"{chem.upper()} DOSING PUMP"
                if _num(vals.get("dosing.lph")):
                    r["capacity"] = f"{_fmt(_num(vals['dosing.lph']))} LPH"
        # blowers
        bq = _split_qty(vals.get("blower.qty"))
        r = _row(rows, si, "blower")
        if bq and r is None and bq[0] > 0:
            r = add_row("blower", "blower", "AB", "AIR BLOWER", bq[0], dict(moc="CI"))
        if r is not None:
            if bq:
                r["qty"], r["duty"], r["standby"] = bq
            cap, dp = _num(vals.get("blower.cap")), _num(vals.get("blower.dp"))
            if cap or dp:
                r["capacity"] = (f"{_fmt(cap)} m3/hr" if cap else "") + (f" @ {_fmt(dp)} mbar" if dp else "")
        # unit (screener, cooling tower, press ...)
        u = next((r for r in rows if r.get("id") == f"{si}|unit"), None)
        if u is not None:
            if _num(vals.get("unit.qty")):
                u["qty"] = int(_num(vals["unit.qty"]))
            txt = ", ".join(x for x in (vals.get("unit.cap"), vals.get("unit.model"), vals.get("unit.mesh") and f"mesh {vals['unit.mesh']}") if x)
            if txt:
                u["capacity"] = txt
            if vals.get("unit.moc"):
                u["moc"] = vals["unit.moc"]
        # tank
        t = next((r for r in rows if r.get("id") == f"{si}|tank"), None)
        if t is not None and (vals.get("tank.cap") or vals.get("tank.dims")):
            t["capacity"] = ", ".join(x for x in ((vals.get("tank.cap") and f"{vals['tank.cap']} m3"), vals.get("tank.dims")) if x)
    if kind != "ro":
        for pre in {m.group(1) for m in (TAG_RE.match(str(r.get("tag") or "")) for r in rows) if m}:
            _renumber(rows, pre)
    return rows, by_si


TAG_RE = re.compile(r"^([A-Za-z]+)-(\d+)(?:\s*to\s*(\d+))?$")
KEEP_TAGS = ("BP", "HPP", "PV", "MBR")           # stage-numbered tags stay as they are (as the wizard's renumber)


def _renumber(rows, pre):
    """quantities changed -> consecutive tag ranges per prefix in table order (SBP-101 to 106, SMP-107 ...)"""
    if pre in KEEP_TAGS:
        return
    nxt = None
    for r in rows:
        m = TAG_RE.match(str(r.get("tag") or ""))
        q = int(_num(r.get("qty")) or 0)
        if not m or m.group(1) != pre or q <= 0:
            continue
        if nxt is None:
            nxt = int(m.group(2))
        r["tag"] = f"{pre}-{nxt}" + (f" to {nxt + q - 1}" if q > 1 else "")
        nxt += q


def write_xlsx(areas, path, meta):
    """the filled data sheets in the user's 'P&ID Automation' layout: one worksheet per area (Project No., P&ID No.,
    Division / System, Prepared by, Date; then '1. ROTARY BRUSH SCREENER' S.NO | Description | Remarks ...)"""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = openpyxl.Workbook()
    thin = Side(style="thin", color="000000")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    head = PatternFill("solid", fgColor="0E2A68")
    sec = PatternFill("solid", fgColor="FCE4D6")
    first = True
    for a in areas:
        ws = wb.active if first else wb.create_sheet()
        first = False
        ws.title = re.sub(r"[\[\]\*\?/\\:]", " ", f"{a['code']} {a['title']}")[:31]
        ws.column_dimensions["A"].width = 8
        ws.column_dimensions["B"].width = 58
        ws.column_dimensions["C"].width = 40
        ws.merge_cells("A1:C1")
        ws["A1"] = f"{PRE} – {a['title'].title()}"
        ws["A1"].font = Font(bold=True, size=14, color="FFFFFF")
        ws["A1"].fill = head
        ws["A1"].alignment = Alignment(horizontal="center")
        r = 2
        for lab, val in (("Project No.", meta.get("project")), ("P&ID No.", f"{meta.get('project') or ''}-{a['code']}"),
                         ("Division / System", a["title"]), ("Prepared by", meta.get("drawn")),
                         ("Date", meta.get("date") or datetime.date.today().strftime("%d-%m-%Y"))):
            ws.cell(r, 1, lab).font = Font(bold=True)
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
            ws.cell(r, 3, val or "")
            for c in (1, 2, 3):
                ws.cell(r, c).border = box
            r += 1
        r += 1
        for n, sh in enumerate(a.get("datasheet") or [], 1):
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
            ws.cell(r, 1, f"{n}. {sh['title']}").font = Font(bold=True, size=12)
            ws.cell(r, 1).fill = sec
            r += 1
            for c, h in enumerate(("S.NO", "Description", "Remarks"), 1):
                cell = ws.cell(r, c, h)
                cell.font = Font(bold=True)
                cell.border = box
            r += 1
            for f in sh["fields"]:
                ws.cell(r, 1, f["no"]).border = box
                ws.cell(r, 2, f["label"]).border = box
                ws.cell(r, 3, f.get("value") or "").border = box
                ws.cell(r, 3).alignment = Alignment(wrap_text=True)
                r += 1
            r += 1
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    wb.save(path)
    return path
