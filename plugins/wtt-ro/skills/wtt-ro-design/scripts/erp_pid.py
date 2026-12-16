"""ERP P&ID records as an Electrical input source (next to saved proposals, manual projects and ERP datasheets).

ERPNext (https://erp.wttint.com/app/pid, doctype 'PID', read only with the .env ERP_USER / ERP_PASSWORD) keeps one
record per P&ID with what was read off the drawing:
    header           project, drawing_no, title, status, current_revision
    electrical_json  motors [tag, description, qty, kw, feeder_type (VFD / DOL FEEDER), voltage, control, remarks],
                     field_power [tag, description, item_type, supply], summary, panel_notes
    plc_json         devices [tag, description, device_type (Motor Drive / Transmitter / Actuated Valve / Manual Valve
                     / Local Indicator / Other ...), plc_needed, signals], io_list [plc_tag, signal DI/DO/AI/AO,
                     source_tag], counts, totals_with_spare

A record gets the id 'ERPPID-<name>'.  panels() turns it into the Electrical module's own panel list (one panel per
P&ID area from the tag numbers, SMP-1101 -> area 1100), motors with VFD / AUTO starters and the PLC instruments, so
the starter calculation, Panels & PLC and drawing steps run unchanged.  The ERP gives no kW yet ("Confirm kW from
datasheet"): such motors come in with kW 0 and a warning, to be typed in the motor table.
"""
import collections
import json
import os
import re
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # python -I leaves the script folder off the path

import erp_datasheet as ed

DOCTYPE = "PID"
PREFIX = "ERPPID-"

# tag prefix -> instrument kind (elec_plc.INSTR); the drawing text is noisy, the tag is what the designer wrote
TAG_KIND = [(r"^(PT|PIT|DPT)$", "PT"), (r"^(LT|HLT|LLT|LIT)$", "LT"), (r"^(LS|LF|LSH|LSL|LSHH|LSLL)$", "LF"),
            (r"^(EMFM|FT|FM|FIT|FE|AFM)$", "EMFM"), (r"^PH$", "pH"), (r"^DO$", "DO"), (r"^(COND|CS|CT|TDS)$", "COND"),
            (r"^ORP$", "ORP"), (r"^(TURB|TBD)$", "TURB"), (r"^(TT|TE)$", "TT"), (r"^PS$", "PS"), (r"^FS$", "FS"),
            (r"^(SBV|PBFV|PBV|3PBV|AGV|SV|MOV|MV|ABV|PV|ACV)$", "SV")]
SKIP_TAG = re.compile(r"^(PN|DN|NB|SCH)$", re.I)                 # pipe ratings read as instruments


def is_pid(pid):
    return str(pid or "").upper().startswith(PREFIX)


def listing():
    rows = ed._get(f"/api/resource/{DOCTYPE}", dict(
        fields=json.dumps(["name", "project", "drawing_no", "title", "status", "current_revision", "modified"]),
        order_by="modified desc", limit_page_length=500))
    return [dict(id=PREFIX + r["name"], name=r["name"], project=r.get("project") or "", title=(r.get("title") or "").strip(),
                 drawing_no=(r.get("drawing_no") or "").strip(), status=r.get("status") or "",
                 revision=r.get("current_revision") or "", modified=str(r.get("modified") or "")[:10]) for r in rows]


def fetch(name):
    name = name[len(PREFIX):] if is_pid(name) else name
    return ed._get(f"/api/resource/{DOCTYPE}/{requests.utils.quote(name, safe='')}")


def _json(doc, field):
    try:
        return json.loads(doc.get(field) or "{}") or {}
    except ValueError:
        return {}


def _area(tag):
    """SMP-1101 -> 1100, AB-901 -> 900, LT-101 -> 100 (the WTT area series); None when the tag has no number"""
    m = re.search(r"(\d{3,4})", tag or "")
    return (int(m.group(1)) // 100) * 100 if m else None


def _kw(v):
    try:
        return float(str(v).replace("kW", "").replace("KW", "").strip())
    except ValueError:
        return 0.0


def _kind(tag, desc):
    import elec_plc as ep
    pre = re.match(r"([A-Za-z0-9]+?)[-_ ]?\d", tag or "")
    pre = (pre.group(1) if pre else str(tag or "").split("-")[0]).upper()
    if SKIP_TAG.match(pre):
        return None, pre
    for pat, k in TAG_KIND:
        if re.match(pat, pre):
            return k, pre
    return ep.kind_of(desc, tag), pre


def panels(pid):
    """ERP P&ID -> ([dict(name, systems, motors, instruments)], warnings, meta)"""
    import elec_plc as ep
    import elec_starter as es
    import pid_systems as psys
    doc = fetch(pid)
    el, plc = _json(doc, "electrical_json"), _json(doc, "plc_json")
    titles = dict(psys.AREAS_T)
    pans = collections.OrderedDict()
    warns = []

    def panel_for(code):
        code = code if code in titles else 100
        sysname = titles.get(code, "PRETREATMENT SYSTEM")
        pname = es._panel_name(code, sysname)
        pan = pans.setdefault(pname, dict(name=pname, systems=[], motors=[], instruments=[]))
        if sysname not in pan["systems"]:
            pan["systems"].append(sysname)
        return pan, sysname, code

    no_kw = []
    for i, m in enumerate(el.get("motors") or []):
        tag = str(m.get("tag") or f"M-{i + 1}").strip()
        pan, sysname, code = panel_for(_area(tag) or 100)
        v = str(m.get("voltage") or "")
        low = "230" in v and "415" not in v
        kw = _kw(m.get("kw"))
        if not kw:
            no_kw.append(tag)
        for j in range(max(1, int(_kw(m.get("qty")) or 1))):
            pan["motors"].append(dict(
                id=f"{code}|{sysname}|{tag}|{j}", system=sysname, area=code, tag=tag if j == 0 else f"{tag}-{j + 1}",
                desc=str(m.get("description") or tag).upper().strip(), kw=kw, v=230 if low else 415, phase=1 if low else 3,
                starter="VFD" if "VFD" in str(m.get("feeder_type") or "").upper() else "AUTO", qty=1, standby=False,
                model="", note=str(m.get("remarks") or ""), est=not kw))
    # PLC instruments: devices the P&ID marks as PLC-connected (manual valves, local gauges and pipe-rating text skipped)
    sig_of = collections.defaultdict(set)
    for r in plc.get("io_list") or []:
        sig_of[str(r.get("source_tag") or "")].add(str(r.get("signal") or ""))
    seen, skipped = set(), 0
    for d in plc.get("devices") or []:
        tag = str(d.get("tag") or "").strip()
        dtype = str(d.get("device_type") or "")
        if not tag or dtype == "Motor Drive" or not int(_kw(d.get("plc_needed")) or 0) or tag in seen:
            continue
        kind, pre = _kind(tag, d.get("description"))
        if kind is None:
            skipped += 1
            continue
        seen.add(tag)
        pan, sysname, code = panel_for(_area(tag) or 100)
        sig = ep.default_signal(kind)
        if "AI" in sig_of.get(tag, ()) and sig not in ("4-20mA", "MODBUS", "HART", "VALVE"):
            sig = "4-20mA"
        pan["instruments"].append(dict(id=f"{code}|{tag}", area=code, system=sysname.upper(), tag=tag,
                                       desc=ep.INSTR.get(kind, ("", str(d.get("description") or tag).upper()))[1], kind=kind,
                                       qty=1, signal=sig, range=""))
    if no_kw:
        warns.append(f"{len(no_kw)} motor(s) have no kW in the ERP P&ID ({', '.join(no_kw[:6])}{' ...' if len(no_kw) > 6 else ''}) "
                     "- type the kW in the motor table")
    if skipped:
        warns.append(f"{skipped} P&ID device(s) not recognised as an instrument (pipe ratings / text) were left out")
    if not el.get("motors") and not plc.get("devices"):
        warns.append("this ERP P&ID has no motors or devices extracted yet (run the extraction in the ERP first)")
    meta = dict(customer="", project=doc.get("project") or "", title=doc.get("title") or "", drawing_no=doc.get("drawing_no") or "",
                revision=doc.get("current_revision") or "", status=doc.get("status") or "")
    return list(pans.values()), warns, meta


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        for r in listing():
            print(r["id"], "|", r["project"], "|", r["title"], "|", r["status"])
    else:
        ps, w, meta = panels(sys.argv[1])
        print(json.dumps(meta))
        for p in ps:
            print(p["name"], p["systems"], len(p["motors"]), "motors", len(p["instruments"]), "instruments")
            for m in p["motors"][:6]:
                print("   ", m["tag"], m["desc"][:40], m["kw"], m["starter"], m["v"])
            for i in p["instruments"][:8]:
                print("   ", i["tag"], i["kind"], i["signal"], i["desc"])
        print("\n".join(w))
