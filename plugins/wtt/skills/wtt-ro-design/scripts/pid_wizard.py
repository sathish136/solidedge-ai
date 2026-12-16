"""P&ID wizard data: proposal -> areas -> editable equipment rows -> drawing input.

Step 2 (systems) and step 3 (equipment) of the Design Studio P&ID wizard work on these rows:

    row = dict(id, group, tag, desc, qty, duty, standby, moc, capacity, scope)
    group: pump | blower | dosing | equip | tank | ro
    scope: wtt | existing | client | longpipe   (WTT colour key: black / red / magenta / green)

`area_rows(area)` builds the default rows from the proposal BOM; `apply_rows(area, rows)` writes the
edited quantities / models / MOC / scope back onto the parsed systems before the sheet is drawn, and keeps
the rows on the area (area["rows"]) for the equipment and tank tables.

Rows added in step 3 ("+ Add unit" / drag from the palette) have id "new|..." and carry `add` (what it is) and
`attach` (a unit row id):
    tank | screen | ct | degas | press   new unit in the process chain
    smp | sub | blower | dosing          drawn on the `attach` unit (last unit if none)
    i_PI i_PT i_LT i_LF i_pH i_DO i_EMFM instrument on the `attach` unit (adds to its instr count)
    item                                 equipment list only
The sheet's process order is the order of the unit rows ("{si}|tank", "{si}|unit", added units).
Instruments of the proposal are rows "{si}|instr|{key}" (group "instr"); their qty sets the unit's instr count.
"""
import collections
import math
import re

UNIT_ADDS = ("tank", "screen", "ct", "degas", "press")
# instrument keys the sheets draw: LT LF pH DO into the tank, PI / PT on the pump discharge, EMFM on the outlet line
INSTR = collections.OrderedDict([("LT", "LEVEL TRANSMITTER"), ("LF", "LEVEL FLOAT SWITCH"), ("PI", "PRESSURE GAUGE"),
                                 ("PT", "PRESSURE TRANSMITTER"), ("pH", "pH SENSOR"), ("DO", "DO SENSOR"),
                                 ("EMFM", "ELECTROMAGNETIC FLOW METER")])

SCOPES = ("wtt", "existing", "client", "longpipe")
SCOPE_COLOR = {"wtt": 7, "existing": 1, "client": 6, "longpipe": 3}       # ACI: black/white, red, magenta, green


def unit_kind(s):
    """how a costing system is drawn: 'tank' (RCC tank) or an equipment unit"""
    if s.get("unit_kind"):
        return s["unit_kind"]
    n = s["name"]
    if "SCREENER" in n or s.get("equip", {}).get("screen"):
        return "screen"
    if "COOLING TOWER" in n:
        return "ct"
    if "DEGASSER" in n:
        return "degas"
    if any(k in n for k in ("SCREW PRESS", "BELT PRESS", "FILTER PRESS")):
        return "press"
    return "tank"


def _split(q):
    q = int(round(q or 0))
    if q <= 1:
        return q, 0
    duty = int(math.ceil(q / 2))
    return duty, q - duty


def _row(id_, group, tag, desc, qty, moc, capacity, scope="wtt", duty=None, standby=None):
    d, s = _split(qty) if duty is None else (duty, standby or 0)
    return dict(id=id_, group=group, tag=tag, desc=desc, qty=int(round(qty or 0)), duty=d, standby=s,
                moc=moc, capacity=capacity or "", scope=scope)


def _tag_range(prefix, start, n):
    return f"{prefix}-{start}" + (f" to {start + n - 1}" if n > 1 else "")


def area_rows(area, flow_d=0):
    """Default editable rows for one area."""
    code = area["code"]
    rows = []
    if area["kind"] == "ro":
        return rows                                    # filled by ro_rows() once the RO design is loaded
    q_h = round((flow_d or 0) / 24.0, 1)
    smp, sbp, ab, dp, e, t = code + 1, code + 1, code + 1, code + 1, code + 1, code + 1
    ins = {k: code + 1 for k in INSTR}
    for si, s in enumerate(area["systems"]):
        if s.get("ref"):                                   # outline of a unit drawn on its own sheet: no items here
            continue
        name = s["name"].replace(" SYSTEM", "").strip()
        unit = unit_kind(s)
        inline_nt = si > 0 and "NEUTRALI" in s["name"] and not any(p["qty"] > 0 for p in s.get("pumps", {}).values())
        if unit == "tank" and inline_nt:
            pass                                           # acid dosing on the line before it (pid_plant): no tank
        elif unit == "tank":
            rows.append(_row(f"{si}|tank", "tank", f"T-{t}", name + ("" if "TANK" in name or "SUMP" in name else " TANK"),
                             1, "RCC", "", duty=1, standby=0))
            t += 1
        else:
            mocs = s.get("mocs") or {}                     # manual projects: MOC typed per row
            rows.append(_row(f"{si}|unit", "equip", f"E-{e}", name, int(s.get("equip", {}).get(unit, 1) or 1),
                             mocs.get(unit) or ("SS304" if unit in ("degas", "press") else "-"), (s.get("models") or {}).get(unit, ""), duty=1, standby=0))
            e += 1
        for k, p in s.get("pumps", {}).items():
            n = int(round(p["qty"]))
            if p["kind"] == "sub":
                rows.append(_row(f"{si}|pump|{k}", "pump", _tag_range("SBP", sbp, n), f"SUBMERSIBLE PUMP - {name}", n, p.get("moc") or "CI/CI",
                                 p.get("model") or (f"{q_h} m3/hr" if q_h else "")))
                sbp += n
            else:
                rows.append(_row(f"{si}|pump|{k}", "pump", _tag_range("SMP", smp, n), p["desc"], n, p.get("moc") or "CI/SS316", p.get("model") or ""))
                smp += n
        for k, b in s.get("blowers", {}).items():
            n = int(round(b["qty"]))
            rows.append(_row(f"{si}|blower|{k}", "blower", _tag_range("AB", ab, n), b["desc"].replace("AIRBLOWER", "AIR BLOWER"), n,
                             b.get("moc") or "CI", b.get("model") or ""))
            ab += n
        for k, ds in s.get("dosing", {}).items():
            n = int(ds["qty"] or 1)
            rows.append(_row(f"{si}|dosing|{k}", "dosing", _tag_range("DP", dp, n), f"{ds['chem']} DOSING PUMP", n, ds.get("moc") or "PP",
                             f"{ds['lph']:g} LPH" if ds.get("lph") else ""))
            dp += n
        for k, n in s.get("equip", {}).items():
            if k == unit:
                continue                                   # already the unit row
            if k in ("screen", "ct", "degas", "press", "poly", "stack", "mixer", "clarmech"):
                label = {"screen": "ROTARY BRUSH SCREENER", "ct": "COOLING TOWER", "degas": "DEGASSER TOWER", "press": "SCREW PRESS",
                         "poly": "POLY UNIT", "stack": "MBR STACK", "mixer": "FLOW MIXER",
                         "clarmech": "CLARIFIER MECHANISM"}[k]
                rows.append(_row(f"{si}|equip|{k}", "equip", _tag_range("E", e, int(n)) if k != "stack" else f"MBR-{code + 1}",
                                 label, int(n), (s.get("mocs") or {}).get(k) or ("SS304" if k in ("stack", "degas") else "-"), s.get("models", {}).get(k, ""),
                                 duty=int(n), standby=0))
                e += 1
        for k, desc in INSTR.items():                      # instruments of the system, editable (qty 0 removes)
            n = int(round((s.get("instr") or {}).get(k, 0) or 0))
            if n > 0:
                cap = " / ".join(s.get("lf_levels") or []) if k == "LF" else ""      # float switching levels
                rows.append(_row(f"{si}|instr|{k}", "instr", _tag_range(k.upper(), ins[k], n), desc, n, "-", cap, duty=n, standby=0))
                ins[k] += n
    return rows


def ro_rows(area, spec):
    """Rows for an RO / RRO / NF sheet from the pid_sheet spec (HPP, feed pumps, CF, vessels, dosing)."""
    from pid_systems import _model
    code = area["code"]
    fp, hpp = spec["feed_pump"], spec["hpp"]
    n_fp = 1 + int(fp.get("standby") or 1)
    rows = [
        _row("ro|feed", "pump", _tag_range("SMP", code + 1, n_fp), "RO FEED PUMP", n_fp, "SS316/SS316",
             f"{fp['flow']:g} m3/hr" + (f" ({_model(fp['model'])})" if fp.get("model") else "")),
        _row("ro|hpp", "pump", f"HPP-{code + 1}", "HIGH PRESSURE PUMP", 1, "SS316/SS316",
             f"{hpp['flow']:g} m3/hr @ {hpp['bar']:g} bar", duty=1, standby=0),
        _row("ro|cf", "equip", f"CF-{code + 1}", "CARTRIDGE FILTER (5 MICRON)", 1, "SS316", f"{spec['feed']:g} m3/hr", duty=1, standby=0),
    ]
    for st in spec["stages"]:
        rows.append(_row(f"ro|pv{st['stage']}", "ro", f"PV-{code}-S{st['stage']}", f"STAGE {st['stage']} PRESSURE VESSEL {spec['size_in']}\" x {st['epv']}M",
                         st["vessels"], "FRP", f"{st['psi']} PSI", duty=st["vessels"], standby=0))
        b = spec["boosters"].get(st["stage"]) or spec["boosters"].get(str(st["stage"]))
        if b:
            rows.append(_row(f"ro|bp{st['stage']}", "pump", f"BP-{code + st['stage']}", f"STAGE {st['stage']} BOOSTER PUMP", 1,
                             "SS316/SS316", b.get("model") or "", duty=1, standby=0))
    for k, d in enumerate(spec["dosing"]):
        rows.append(_row(f"ro|dp{k}", "dosing", f"DP-{code + 1 + k}", f"{d['chem']} DOSING PUMP", 1, "PP", f"{d['lph']:g} LPH", duty=1, standby=0))
    name = {300: "RO", 700: "RRO", 800: "NF"}.get(code, "RO")
    for j, (key, desc) in enumerate((("feed", f"{name} FEED TANK"), ("perm", f"{name} PERMEATE TANK"), ("rej", f"{name} REJECT TANK"))):
        rows.append(_row(f"ro|tank_{key}", "tank", f"T-{code + 1 + j}", desc, 1, "HDPE", "", duty=1, standby=0))
    return rows


def apply_rows(area, rows):
    """Edited wizard rows -> parsed systems (qty, model, MOC, scope) + area['rows'] for the tables."""
    if not rows:
        return area
    by = {r["id"]: r for r in rows}
    for si, s in enumerate(area.get("systems", [])):
        for grp, key in (("pump", "pumps"), ("blower", "blowers"), ("dosing", "dosing")):
            for k, item in list(s.get(key, {}).items()):
                r = by.get(f"{si}|{grp}|{k}")
                if not r:
                    continue
                if int(r.get("qty") or 0) <= 0:
                    del s[key][k]
                    continue
                item["qty"] = int(r["qty"])
                item["model"] = r.get("capacity") or item.get("model")
                item["scope"] = r.get("scope") or "wtt"
                item["moc"] = r.get("moc")
                item["tag"] = r.get("tag")
                item["duty"], item["standby"] = int(r.get("duty") or 0), int(r.get("standby") or 0)
        r = by.get(f"{si}|tank")
        if r:
            s["tank_scope"] = r.get("scope") or "wtt"
            s["tank_tag"] = r.get("tag")
            s["tank_name"] = r.get("desc")
            s["tank_cap"] = r.get("capacity") or ""          # from the system data sheet: "120 m3, 6 x 5 x 4 m"
        em = by.get(f"{si}|instr|EMFM") or next((x for x in rows if x.get("add") == "i_EMFM" and str(x.get("attach", "")).split("|")[0] == str(si)), None)
        if em and em.get("capacity"):
            s["emfm_range"] = em["capacity"]
        r = by.get(f"{si}|unit")
        if r:
            s["unit_scope"] = r.get("scope") or "wtt"
            s["unit_tag"] = r.get("tag")
            s["unit_name"] = r.get("desc")
            if r.get("moc"):
                s["unit_moc"] = r["moc"]
        for k in INSTR:
            r = by.get(f"{si}|instr|{k}")
            if r is not None:
                s.setdefault("instr", collections.Counter())[k] = max(0, int(r.get("qty") or 0))
                if k == "LF":
                    s["lf_levels"] = re.findall(r"\b(LOW|MID|HIGH)\b", str(r.get("capacity") or "").upper())
        for k in list(s.get("equip", {})):
            r = by.get(f"{si}|equip|{k}")
            if r:
                s["equip"][k] = int(r.get("qty") or 0)
                s.setdefault("equip_scope", {})[k] = r.get("scope") or "wtt"
                if r.get("capacity"):
                    s.setdefault("models", {})[k] = r["capacity"]
    _add_rows(area, rows)
    area["rows"] = rows
    return area


def _blank_system(name):
    return dict(name=name, flow=0, pumps=collections.OrderedDict(), blowers=collections.OrderedDict(),
                dosing=collections.OrderedDict(), valves=collections.Counter(), instr=collections.Counter(),
                equip=collections.Counter(), diffusers=0, models={}, dn=collections.Counter(), stacks=0)


def _add_rows(area, rows):
    """step-3 additions -> new units in the process chain / pumps, blowers, dosing on a unit"""
    systems = area.setdefault("systems", [])
    unit_of = {}
    for si, s in enumerate(systems):
        unit_of[f"{si}|tank"] = unit_of[f"{si}|unit"] = s
    added = [r for r in rows if str(r.get("id", "")).startswith("new|") and int(r.get("qty") or 0) > 0]
    for r in added:
        k = r.get("add")
        if k not in UNIT_ADDS:
            continue
        s = _blank_system(r["desc"].upper())
        if k == "tank":
            s.update(tank_tag=r.get("tag"), tank_name=r["desc"], tank_scope=r.get("scope") or "wtt")
        else:
            s.update(unit_kind=k, unit_tag=r.get("tag"), unit_name=r["desc"], unit_scope=r.get("scope") or "wtt")
            s["equip"][k] = int(r["qty"])
            if r.get("capacity"):
                s["models"][k] = r["capacity"]
        anchor = r.get("attach") or ""
        s["_anchor"] = anchor
        unit_of[r["id"]] = s
        tgt = unit_of.get(anchor)
        pos = next((i + 1 for i, x in enumerate(systems) if x is tgt), len(systems))
        while pos < len(systems) and anchor and systems[pos].get("_anchor") == anchor:
            pos += 1                                       # keep several additions after one unit in row order
        systems.insert(pos, s)
    # process order = order of the unit rows (the wizard preview reorders units by drag and drop)
    order = []
    for r in rows:
        s = unit_of.get(r.get("id"))
        if s is not None and (r["id"].endswith(("|tank", "|unit")) or r.get("add") in UNIT_ADDS) and all(s is not x for x in order):
            order.append(s)
    orig = list(systems)
    # units without a row of their own (DAF outline, inline neutralization) stay after the unit they followed
    refs = [s for s in orig if all(s is not x for x in order)]
    new = list(order)
    for s in refs:
        i = next(j for j, x in enumerate(orig) if x is s)
        prev = next((x for x in reversed(orig[:i]) if any(x is y for y in new)), None)
        at = next((j + 1 for j, x in enumerate(new) if x is prev), 0)
        new.insert(at, s)
    systems[:] = new
    for r in added:
        k = r.get("add") or ""
        if k not in ("smp", "sub", "blower", "dosing") and not k.startswith("i_"):
            continue
        s = unit_of.get(r.get("attach")) or (systems[-1] if systems else None)
        if s is None:
            continue
        q = int(r["qty"])
        if k.startswith("i_"):                             # instrument dropped on a unit
            key = k[2:]
            if key in INSTR:
                s.setdefault("instr", collections.Counter())[key] = int(s["instr"].get(key, 0) or 0) + q
            continue
        common = dict(qty=q, model=r.get("capacity") or "", scope=r.get("scope") or "wtt", moc=r.get("moc"), tag=r.get("tag"),
                      duty=int(r.get("duty") or 0), standby=int(r.get("standby") or 0))
        if k in ("smp", "sub"):
            s["pumps"][r["id"]] = dict(desc=r["desc"].upper(), kind=k, set=s["name"], **common)
        elif k == "blower":
            s["blowers"][r["id"]] = dict(desc=r["desc"].upper(), set=s["name"], **common)
            s["aerate"] = True
        else:
            chem = re.sub(r"\s*DOSING\s*(PUMP)?\s*", " ", r["desc"].upper()).strip() or "CHEMICAL"
            m = re.search(r"(\d+(?:\.\d+)?)\s*LPH", (r.get("capacity") or "").upper())
            s["dosing"][r["id"]] = dict(set=r["id"], chem=chem, lph=float(m.group(1)) if m else None, tank=None, agit=False, **common)
    # proposal items moved onto another unit in the table (row up / down past a unit): they are drawn there
    coll = {"pump": "pumps", "blower": "blowers", "dosing": "dosing"}
    for r in rows:
        parts = str(r.get("id", "")).split("|")
        if parts[0] == "new" or len(parts) < 3 or not r.get("attach") or not parts[0].isdigit():
            continue
        src, tgt = unit_of.get(f"{parts[0]}|tank"), unit_of.get(r["attach"])
        if src is None or tgt is None or src is tgt:
            continue
        grp, key = parts[1], "|".join(parts[2:])
        if grp == "instr" and key in INSTR:
            q = int((src.get("instr") or {}).get(key, 0) or 0)
            src.setdefault("instr", collections.Counter())[key] = 0
            tgt.setdefault("instr", collections.Counter())[key] = int(tgt["instr"].get(key, 0) or 0) + q
        elif grp in coll and key in src.get(coll[grp], {}):
            tgt.setdefault(coll[grp], collections.OrderedDict())[f"moved|{key}"] = src[coll[grp]].pop(key)
            if grp == "blower":
                tgt["aerate"] = True
