"""ERP Detail Datasheets as a Design Studio input source (next to saved proposals and manual projects).

ERPNext (https://erp.wttint.com, doctype 'Detail datasheet', read only with the .env ERP_USER / ERP_PASSWORD) holds
the process team's datasheet per project revision:
    header       project, project_name, capacity, rev, cod, tds, temperature
    system_table           [system_name]                       systems of the plant, in process order
    system_details         [system, type, value]               parameters (MOC, diffuser qty, RO recovery / flows ...)
    pump_list_details      [system, pump, flow, pressure, quantity ('1W + 1S'), type]
    dosing_pump_details    [system, dosing_pump, chemical, flow (LPH), quantity]
    instrument_details     [system, instrument, qty, range, unit, location]

A datasheet gets the id 'ERPDS-<name>' and is answered as a manual project (manual_project.load -> to_manual), so
every module (Civil, P&ID, HF, Electrical, RO 3D) reads it through the same proposal shape.  It is read live from
the ERP each time (cached a minute); saving it in the manual editor makes an editable MAN- copy.
"""
import json
import os
import re
import time

import requests

import manual_project as mp

ERP = os.environ.get("WTT_ERP_URL") or "https://erp.wttint.com"
DOCTYPE = "Detail datasheet"
PREFIX = "ERPDS-"
COOKIE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache", "erp_session.json")
_CACHE = {}                 # name -> (time, doc)
TTL = 60


def is_ds(pid):
    return str(pid or "").upper().startswith(PREFIX)


# ------------------------------------------------------------------ ERP access (read only)
def _env():
    import costing_tool
    return costing_tool.ENV


def _session(fresh=False):
    s = requests.Session()
    if not fresh:
        try:
            with open(COOKIE, encoding="utf-8") as f:
                s.cookies.update(json.load(f))
            return s
        except Exception:
            pass
    env = _env()
    if not env.get("ERP_USER") or not env.get("ERP_PASSWORD"):
        raise RuntimeError("no ERP credentials: put ERP_USER / ERP_PASSWORD in the skill's .env")
    r = s.post(f"{ERP}/api/method/login", data={"usr": env["ERP_USER"], "pwd": env["ERP_PASSWORD"]}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"ERP login refused ({r.status_code})")
    os.makedirs(os.path.dirname(COOKIE), exist_ok=True)
    with open(COOKIE, "w", encoding="utf-8") as f:
        json.dump(requests.utils.dict_from_cookiejar(s.cookies), f)
    return s


def _get(path, params=None):
    r = _session().get(f"{ERP}{path}", params=params, timeout=60)
    if r.status_code in (401, 403):
        r = _session(fresh=True).get(f"{ERP}{path}", params=params, timeout=60)
    r.raise_for_status()
    return r.json()["data"]


def listing():
    rows = _get(f"/api/resource/{DOCTYPE}", dict(
        fields=json.dumps(["name", "project", "project_name", "capacity", "rev", "modified"]),
        order_by="modified desc", limit_page_length=500))
    return [dict(id=PREFIX + r["name"], name=r["name"], project=r.get("project") or "", project_name=(r.get("project_name") or "").strip(),
                 capacity=r.get("capacity") or "", rev=r.get("rev") or "", modified=str(r.get("modified") or "")[:10]) for r in rows]


def fetch(name):
    name = name[len(PREFIX):] if is_ds(name) else name
    hit = _CACHE.get(name)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    doc = _get(f"/api/resource/{DOCTYPE}/{requests.utils.quote(name, safe='')}")
    _CACHE[name] = (time.time(), doc)
    return doc


# ------------------------------------------------------------------ datasheet -> manual project
# datasheet system name -> manual catalog key (first match wins; order matters)
SYS_RULES = [
    (r"PVA", None), (r"BAR SCREEN", "screen"), (r"SCREEN", "screen"), (r"LIFTING", "lift"), (r"\bDAF\b|FLOTATION", "daf"),
    (r"EQUALI", "eq"), (r"NEUTRALI", "nt"), (r"COOLING TOWER", "ct"), (r"DISTRIBUTION", "dist"), (r"DE-?NITRI", "dnt"),
    (r"BIOLOG", "bio"), (r"CLARIFIER FEED|LAMELLA FEED", "cft"), (r"CLARIFIER PERMEATE|CLARIFIED WATER", "cpt"),
    (r"CIRCULAR|^\s*CLARIFIER\s*(WITH MECHANISM)?\s*$", "clar"), (r"LAMELLA|CLARIFIER", "lam"), (r"\bSRS\b|SLUDGE RECIRC", "srs"),
    (r"THICKENER", "thick"), (r"SCREW PRESS|BELT PRESS", "press"), (r"MBR", "mbr"), (r"ULTRA ?FILT|MICRO ?FILT|\bUF\b", "uf"),
    (r"SAND FILTER|MULTI ?GRADE|MESH FILTER|\bMGF\b|\bPSF\b", "mgf"), (r"DEGAS", "degas"), (r"REJECT RO|REJECT REVERSE", "rro"),
    (r"NANO ?FILT|\bNF\b", "nf"), (r"REVERSE OSMOSIS|\bRO\b", "ro"), (r"\bCIP\b", "cip"),
]
SKIP_TXT = re.compile(r"NOT REQUIRED|CUSTOMER SCOPE|BY CUSTOMER|EXISTING .*UTILI[SZ]ED|TO BE UTILI[SZ]ED", re.I)
CHEM_RULES = [(r"H.?2.?SO.?4|SULPHURIC|SULFURIC", "H2SO4"), (r"HCL|HYDROCHLORIC", "HCL"), (r"NAOH|CAUSTIC", "NAOH"),
              (r"HYPO", "HYPO"), (r"CITRIC", "CITRIC"), (r"ANTISCAL", "ANTISCALANT"), (r"SMBS|BISULPHITE", "SMBS"),
              (r"BIOCIDE", "BIOCIDE"), (r"POLY", "POLY"), (r"\bPAC\b|POLY ?ALUMIN", "PAC"), (r"ALUM", "ALUM"), (r"LIME", "LIME"),
              (r"FECL|FERRIC", "FECL3"), (r"UREA", "UREA"), (r"\bDAP\b", "DAP"), (r"DECOLO", "DECOLOUR")]
INSTR_MAP = [(r"LEVEL FLOAT|FLOAT", "LEVEL FLOAT"), (r"LEVEL TRANS", "LEVEL TRANSMITTER"),
             (r"EMFM|FLOW ?METER|ELECTROMAGNETIC", "ELECTROMAGNETIC FLOW METER"), (r"\bPH\b", "PH SENSOR"), (r"\bDO\b", "DO SENSOR"),
             (r"PRESSURE TRANS", "PRESSURE TRANSMITTER"), (r"PRESSURE GAUGE|COMPOUND GAUGE|PRESSURE IND", "PRESSURE GAUGE"),
             (r"CONDUCTIV", "CONDUCTIVITY SENSOR"), (r"TURBID", "TURBIDITY SENSOR"), (r"TEMPERATURE TRANS", "TEMPERATURE TRANSMITTER"),
             (r"ROTAMETER", "ROTAMETER"), (r"\bORP\b", "ORP SENSOR")]


def sys_key(name):
    n = str(name or "").upper()
    for rx, key in SYS_RULES:
        if re.search(rx, n):
            return key
    return None


def _num(v):
    m = re.search(r"\d+(?:\.\d+)?", str(v or "").replace(",", ""))
    return float(m.group(0)) if m else 0.0


def _flow_m3d(cap):
    """header capacity text -> m3/day ('2000 KLD Expandable ...', '3 MLD', '6.5 M3/Hr', '25000 M3/Day')"""
    t = str(cap or "").upper()
    v = _num(t)
    if "MLD" in t:
        return v * 1000
    if re.search(r"M3\s*/\s*H", t):
        return v * 24
    return v


def qty_split(text):
    """'1W + 1S', '4W + 1SS (VFD ...)', '1 + 1', '5 Nos.', 'Working + Standby' -> (qty, duty) or None (not in scope)"""
    t = str(text or "").upper()
    if SKIP_TXT.search(t):
        return None
    w = re.search(r"(\d+)\s*W", t)
    s = re.search(r"(\d+)\s*S{1,2}\b", t)
    if w:
        dw = int(w.group(1))
        return dw + (int(s.group(1)) if s else 0), dw
    m = re.match(r"\s*(\d+)\s*\+\s*(\d+)", t)
    if m:
        return int(m.group(1)) + int(m.group(2)), int(m.group(1))
    if "STANDBY" in t:
        return 2, 1
    m = re.search(r"(\d+)", t)
    if m:
        n = int(m.group(1))
        return n, n
    if "WORKING" in t:
        return 1, 1
    return None                                      # '--', 'COMBINED WITH BIO BLOWER': not a set of its own


SUBS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def _chem(*texts):
    t = " ".join(str(x or "") for x in texts).translate(SUBS).upper()
    return next((c for rx, c in CHEM_RULES if re.search(rx, t)), "CHEMICAL")


def _levels(*texts):
    t = " ".join(str(x or "") for x in texts).upper()
    lv = [x for x in ("LOW", "MID", "HIGH") if x in t]
    return lv or None


def to_manual(doc):
    """one ERP Detail datasheet -> a manual project dict (manual_project's storage shape) + 'skipped' notes"""
    params = {}
    for p in doc.get("system_details") or []:
        params.setdefault(sys_key(p.get("system")) or "", []).append((str(p.get("type") or "").strip().upper(), str(p.get("value") or "").strip()))
    flow = _flow_m3d(doc.get("capacity")) or 1000
    hours = 24
    order, skipped, seq = [], [], []
    for r in sorted(doc.get("system_table") or [], key=lambda x: x.get("idx") or 0):
        k = sys_key(r.get("system_name"))
        if k and k not in order:
            order.append(k)
        elif not k:
            skipped.append(r.get("system_name"))
        if k == "ct" or (k and k not in seq):             # a cooling tower may stand at two places in the process
            seq.append(k)
    items = {k: [] for k in order}

    def put(k, it):
        if k not in items:
            items[k] = []
            order.append(k)
        items[k].append(it)

    def par(k, rx):
        return next((v for t, v in params.get(k, []) if re.search(rx, t)), "")

    # equipment units from the parameters
    for k in list(order):
        defaults = [d for d in mp.default_items(k, flow, hours) if d["kind"] in ("equip",)]
        moc = par(k, r"^MOC$|FRAME MOC|VESSEL MOC|SKID MOC|TOWER MOC")
        if k == "screen":
            bar = "BAR" in par(k, r"^TYPE$").upper() or any("BAR" in str(r.get("system_name")).upper() for r in doc.get("system_table") or [] if sys_key(r.get("system_name")) == "screen")
            desc = "BAR SCREENER" if bar else "ROTARY BRUSH SCREENER"
            put(k, dict(desc=desc, kind="equip", qty=1, duty=1, flow=0, head=0, kw=0 if bar else 0.75, lph=0, model="",
                        cap_text=par(k, r"^CAPACITY"), mesh=par(k, r"MESH|BAR SPACING|SPACING"), width=par(k, r"WIDTH"),
                        moc=moc if not SKIP_TXT.search(moc) else ""))
        elif k == "clar" and not SKIP_TXT.search(par(k, r"MECHANISM") or ""):
            put(k, dict(desc="CLARIFIER MECHANISM", kind="equip", qty=1, duty=1, flow=0, head=0, kw=0, lph=0,
                        model=par(k, r"DIA|DIAMETER|SIZE"), moc=par(k, r"MOC")))
        elif k in ("ct", "degas", "press", "mbr") and not SKIP_TXT.search(par(k, r"QUANTITY|MODEL|NO OF TOWER") or ""):
            for d in defaults:
                if k == "press" and "POLY" in d["desc"]:
                    continue
                q = int(_num(par(k, r"NO OF TOWER|QUANTITY|NUMBER OF SKID")) or d["qty"])
                if k == "ct":                               # towers shared over the places the CT stands
                    q = max(1, q // max(1, seq.count("ct")))
                put(k, dict(d, qty=q, duty=q, cap_text=par(k, r"^CAPACITY"),moc=moc if moc and not SKIP_TXT.search(moc) and len(moc) <= 20 else d.get("moc", "")))
        nm = par(k, r"NO\.? OF MIXER|MIXER QTY|NO\.? OF AGITATOR")   # anoxic tank flow mixers
        if nm and _num(nm):
            n = int(_num(nm))
            put(k, dict(desc="FLOW MIXER", kind="equip", qty=n, duty=n, flow=0, head=0, kw=0, lph=0, model=par(k, r"MIXING EQUIPMENT"), moc=""))
        dq = par(k, r"DIFFUSER QTY")
        if dq and not SKIP_TXT.search(dq) and _num(dq):
            n = int(_num(dq))
            gm = par(k, r"DIFFUSER GRID MOC")
            put(k, dict(desc="FINE BUBBLE DIFFUSERS", kind="diffuser", qty=n, duty=n, flow=0, head=0, kw=0, lph=0, model="", moc=gm or "EPDM"))

    # pumps and blowers
    for r in sorted(doc.get("pump_list_details") or [], key=lambda x: x.get("idx") or 0):
        name = str(r.get("pump") or "").strip()
        typ = str(r.get("type") or "").upper()
        k = sys_key(r.get("system")) or sys_key(name)
        q = qty_split(r.get("quantity"))
        if not name or not k or q is None or SKIP_TXT.search(typ):
            if name and (not k):
                skipped.append(name)
            continue
        if mp.BY_KEY[k][4] == "ro":          # RO / RRO / NF pumps come from the RO design
            continue
        fl, hd = _num(r.get("flow")), _num(r.get("pressure"))
        up = name.upper()
        if re.search(r"MIXER|AGITATOR", up) and any(it["desc"] == "FLOW MIXER" for it in items.get(k, [])):
            continue                                       # already from the 'No of Mixer' parameter
        if k == "dnt" and not re.search(r"MIXER|AGITATOR", up):
            # the anoxic tank is fed by gravity / overflow: its 'Denitrification Pump' sits in the tank before it (EQ)
            before = seq[:seq.index("dnt")] if "dnt" in seq else []
            up_k = "eq" if "eq" in before else next((x for x in reversed(before) if x in ("nt", "lift", "cft")), None)
            k = up_k or k
        kind = "equip" if re.search(r"MIXER|AGITATOR", up) else "blower" if "BLOWER" in up or re.search(r"BLOWER|\bLOBE\b|TRI-?LOBE", typ) and "PUMP" not in up else \
            "sub" if "SUBMERSIBLE" in typ or "SUBMERSIBLE" in up else "pump"
        desc = re.sub(r"\s+", " ", up.replace(" CAPACITY", "")).strip()
        put(k, dict(desc=desc, kind=kind, qty=q[0], duty=q[1], flow=fl if kind != "blower" else 0, head=hd,
                    kw=mp.pump_kw(fl, hd) if kind != "blower" else 0, lph=0, model=f"{fl:g} m3/hr" if kind == "blower" and fl else "",
                    note=str(r.get("type") or "").strip()))

    # dosing pumps
    for r in sorted(doc.get("dosing_pump_details") or [], key=lambda x: x.get("idx") or 0):
        k = sys_key(r.get("system")) or sys_key(r.get("dosing_pump"))
        q = qty_split(r.get("quantity"))
        if not k or q is None or mp.BY_KEY[k][4] == "ro":
            continue
        chem = _chem(r.get("chemical"), r.get("dosing_pump"))
        put(k, dict(desc=f"{chem} DOSING PUMP", kind="dosing", qty=q[0], duty=q[1], flow=0, head=0, kw=0.37, lph=_num(r.get("flow")), model=""))

    # instruments; a PT on a pump delivery line goes onto that system's pump valve sets
    pt_on = set()
    for r in sorted(doc.get("instrument_details") or [], key=lambda x: x.get("idx") or 0):
        k = sys_key(r.get("system"))
        if not k or mp.BY_KEY[k][4] == "ro":
            continue
        raw = str(r.get("instrument") or "").upper()
        desc = next((d for rx, d in INSTR_MAP if re.search(rx, raw)), re.sub(r"\(.*?\)", "", raw).strip())
        if not desc:
            continue
        loc = str(r.get("location") or "")
        if desc in ("PRESSURE GAUGE", "PRESSURE TRANSMITTER") and re.search(r"DELIVERY|PUMP", loc, re.I):
            if desc == "PRESSURE TRANSMITTER":
                pt_on.add(k)
            continue                                    # the gauge is in WTT's standard pump valve set already
        n = int(_num(r.get("qty")) or 1)
        if desc == "LEVEL FLOAT":
            lv = _levels(loc, r.get("range"), raw) or (["LOW", "HIGH"] if n == 2 else ["LOW", "MID", "HIGH"] if n >= 3 else ["LOW", "HIGH"])
            put(k, dict(desc="LEVEL FLOAT", kind="instr", qty=1, duty=1, flow=0, head=0, kw=0, lph=0, model="", levels=lv))
        else:
            put(k, dict(desc=desc, kind="instr", qty=n, duty=n, flow=0, head=0, kw=0, lph=0, model="", note=loc.strip()))
    for k in pt_on:
        for it in items.get(k, []):
            if it["kind"] in ("pump", "blower"):          # submersibles: NRV only (WTT-0774 reference)
                v = {pos: list(c) for pos, c in mp.STD_VALVES.get(it["kind"], {}).items()}
                if "PT" not in v.get("delivery", []):
                    v.setdefault("delivery", []).append("PT")
                it["valves"] = v

    systems = []
    seen_ct = False
    for k in seq + [k for k in order if k not in seq]:
        if k == "ct" and seen_ct:                         # second place of the cooling tower: its unit only, own position
            systems.append(dict(key="ct", on=True, repeat=True,
                                items=[dict(it) for it in items.get("ct", []) if it["kind"] == "equip"]))
            continue
        seen_ct = seen_ct or k == "ct"
        s = dict(key=k, on=True)
        if k == "screen":
            s["variant"] = "bar" if any(it["desc"] == "BAR SCREENER" for it in items[k]) else "rotary"
        if mp.BY_KEY[k][4] == "ro":
            perm = par(k, r"PERMEATE FLOW")
            perm_m3h = _num(perm) if re.search(r"M3\s*/\s*H", perm, re.I) else _num(perm) / 20.0 if perm else 0
            ro = mp.default_ro(k, flow)
            if perm_m3h:
                ro["kld"] = round(perm_m3h * 20)
                ro["hours"] = 20
            rec = _num(par(k, r"RECOVERY"))
            if rec:
                ro["recovery"] = rec
            tds = _num(par(k, r"^TDS$")) or (_num(doc.get("tds")) if k == "ro" else 0)
            if tds:
                ro["tds"] = tds
            s["ro"] = ro
        else:
            s["items"] = items[k]
        systems.append(s)

    name = doc.get("name")
    pn = (doc.get("project_name") or "").strip()
    return dict(id=PREFIX + name, customer=pn.split(" - ")[0].strip() or pn, project=doc.get("project") or "", plant_type="ETP",
                flow=flow, hours=hours, saved=str(doc.get("modified") or "")[:16], source="erp", erp=dict(name=name, rev=doc.get("rev"),
                project_name=pn, capacity=doc.get("capacity"), cod=doc.get("cod"), tds=doc.get("tds"), temperature=doc.get("temperature")),
                skipped=sorted({str(x) for x in skipped if x}), systems=systems)


def load(pid):
    return to_manual(fetch(pid))
