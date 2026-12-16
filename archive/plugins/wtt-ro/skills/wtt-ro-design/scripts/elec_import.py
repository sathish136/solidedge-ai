"""Excel motor / instrument list as an Electrical input source ("Import Excel", user template 2026-11-14:
common-design\\ELECTRICAL DESIGN\\PROJECTS 2026 (ELECTRICAL)\\WTT-0774 GM GREENTECH\\...\\Motors and Instruments list.xlsx).

    sheet Motors       Sl.no | P&ID | P&ID Description | Tag no | Description | Remarks | Panel Name
                       (optional extra columns, found by header: kW, Voltage / V, Phase, Starter)
    sheet Instruments  Sl.no | P&ID | P&ID Description | Tag no | Description | Junction Box Name

Columns are found by their header text, not by position, so a column may move or be added.  An upload is parsed
once and kept as JSON (AI-DESIGNS/UI/work/elec_import/XLSIMP-<stamp>.json, id XLSIMP-<stamp>); panels() turns it into
the Electrical module's panel list: motors under the sheet's Panel Name (blank = the panel of the P&ID area), VFD
when Remarks says so, kW from a kW column if there is one (else 0 + a warning); instruments under their Junction Box
Name (a JB panel) or the area's panel, kind from the tag prefix (as the ERP P&ID source).
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PREFIX = "XLSIMP-"
STORE = os.path.join(os.environ.get("WTT_OUT_ROOT", r"C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS\UI"), "work", "elec_import")


def is_imp(pid):
    return str(pid or "").upper().startswith(PREFIX)


def _cols(header):
    """header row -> {field: column index} by keyword"""
    want = [("sl", r"^S\.?\s*L?\.?\s*NO|^SL"), ("area", r"^P\s*&\s*ID$|P&ID\s*(NO|NUMBER|CODE)?$"),
            ("system", r"P\s*&\s*ID\s*(DESC|NAME)"), ("tag", r"^TAG"), ("desc", r"^DESC"), ("remarks", r"REMARK"),
            ("panel", r"PANEL"), ("jb", r"JUNCTION|^JB"), ("kw", r"^K\s*W|MOTOR\s*K\s*W|\bKW\b"), ("v", r"^VOLT|^V$"),
            ("phase", r"^PH"), ("starter", r"STARTER|FEEDER")]
    out = {}
    for i, h in enumerate(header):
        t = str(h or "").strip().upper()
        for key, pat in want:
            if key not in out and t and re.search(pat, t):
                out[key] = i
                break
    return out


def _rows(ws):
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    hi = next((i for i, r in enumerate(rows[:15]) if any(re.match(r"^TAG", str(v or "").strip(), re.I) for v in r)), None)
    if hi is None:
        return []
    c = _cols(rows[hi])
    out = []
    for r in rows[hi + 1:]:
        get = lambda k: (r[c[k]] if k in c and c[k] < len(r) else None)   # noqa: E731
        tag = str(get("tag") or "").strip()
        if not tag:
            continue
        out.append({k: (str(v).strip() if isinstance(v, str) else v) for k in c for v in [get(k)] if k != "sl"})
    return out


def parse(path, name=""):
    """xlsx -> stored import {id, file, project, motors, instruments}"""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    sheets = {ws.title.strip().upper(): ws for ws in wb.worksheets}
    mot = next((ws for t, ws in sheets.items() if t.startswith("MOTOR")), None)
    ins = next((ws for t, ws in sheets.items() if t.startswith("INSTR")), None)
    if mot is None and ins is None:
        raise ValueError("no 'Motors' or 'Instruments' sheet in the workbook")
    d = dict(id=PREFIX + time.strftime("%y%m%d-%H%M%S"), file=name or os.path.basename(path),
             project=(re.search(r"WTT-?\s?\d{3,4}", name or "", re.I) or [""])[0].upper().replace(" ", ""),
             saved=time.strftime("%Y-%m-%d %H:%M"),
             motors=_rows(mot) if mot is not None else [], instruments=_rows(ins) if ins is not None else [])
    os.makedirs(STORE, exist_ok=True)
    with open(os.path.join(STORE, d["id"] + ".json"), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, default=str)
    return d


def listing():
    out = []
    if os.path.isdir(STORE):
        for fn in sorted(os.listdir(STORE), reverse=True):
            if fn.endswith(".json"):
                try:
                    with open(os.path.join(STORE, fn), encoding="utf-8") as f:
                        d = json.load(f)
                    out.append(dict(id=d["id"], file=d.get("file"), project=d.get("project") or "", saved=d.get("saved") or "",
                                    motors=len(d.get("motors") or []), instruments=len(d.get("instruments") or [])))
                except Exception:
                    pass
    return out


def load(pid):
    with open(os.path.join(STORE, re.sub(r"[^A-Za-z0-9_-]", "", pid) + ".json"), encoding="utf-8") as f:
        return json.load(f)


def _num(v):
    try:
        return float(str(v).upper().replace("KW", "").strip())
    except (TypeError, ValueError):
        return 0.0


def panels(pid):
    """stored import -> ([panel dict(name, systems, motors, instruments)], warnings, meta)"""
    import elec_plc as ep
    import elec_starter as es
    import erp_pid
    import pid_systems as psys
    d = load(pid)
    titles = dict(psys.AREAS_T)
    pans, warns, no_kw, skipped = {}, [], [], 0

    def area_of(r):
        try:
            return int(_num(r.get("area")))
        except (TypeError, ValueError):
            return erp_pid._area(r.get("tag")) or 100

    def panel(name, sysname, jb=False):
        p = pans.setdefault(name, dict(name=name, systems=[], motors=[], instruments=[], **(dict(jb=True, plc_role="remote", hmi="none",
                                                                                                    mount="WM") if jb else {})))
        if sysname and sysname not in p["systems"]:
            p["systems"].append(sysname)
        return p

    def area_panel(code, sysname):
        if "DEWATER" in sysname or any(w in sysname for w in es.DEWATER_WORDS):
            return "DEWATERING PANEL"
        return es._panel_name(code if code in titles else 100, sysname)

    for i, r in enumerate(d.get("motors") or []):
        tag = str(r.get("tag") or f"M-{i + 1}")
        code = area_of(r)
        sysname = str(r.get("system") or titles.get(code, "")).upper().strip()
        pname = str(r.get("panel") or "").upper().strip() or area_panel(code, sysname)
        rem = str(r.get("remarks") or "").upper()
        st_col = str(r.get("starter") or "").upper()
        starter = "VFD" if ("VFD" in rem or "VFD" in st_col) else ("SD" if re.search(r"S-?D|STAR", st_col) else
                                                                    "DOL" if "DOL" in st_col else "AUTO")
        kw = _num(r.get("kw"))
        v = int(_num(r.get("v")) or 415)
        ph = 1 if (str(r.get("phase") or "").strip().startswith("1") or v <= 240) else 3
        if not kw:
            no_kw.append(tag)
        panel(pname, sysname)["motors"].append(dict(
            id=f"{code}|{tag}|{i}", system=sysname, area=code, tag=tag, desc=str(r.get("desc") or tag).upper(),
            kw=kw, v=v, phase=ph, starter=starter, qty=1, standby=False, model="", note=str(r.get("remarks") or ""), est=not kw))
    for i, r in enumerate(d.get("instruments") or []):
        tag = str(r.get("tag") or "")
        kind, pre = erp_pid._kind(tag, r.get("desc"))
        if kind is None:
            skipped += 1
            continue
        code = area_of(r)
        sysname = str(r.get("system") or titles.get(code, "")).upper().strip()
        jb = str(r.get("jb") or "").upper().split("\n")[0].strip()
        p = panel(jb, sysname, jb=True) if jb else panel(area_panel(code, sysname), sysname)
        desc = str(r.get("desc") or "").upper()
        p["instruments"].append(dict(id=f"{code}|{tag}|{i}", area=code, system=sysname, tag=tag,
                                     desc=desc or ep.INSTR.get(kind, ("", tag))[1], kind=kind, qty=1,
                                     signal=ep.default_signal(kind), range=""))
    if no_kw:
        warns.append(f"{len(no_kw)} motor(s) have no kW in the Excel list ({', '.join(no_kw[:6])}{' ...' if len(no_kw) > 6 else ''}) "
                     "- type the kW in the motor table, or add a 'kW' column to the sheet")
    if skipped:
        warns.append(f"{skipped} instrument row(s) not recognised from the tag (e.g. equipment instrument sets) were left out")
    order = lambda p: (p["name"].startswith("JB"), p["name"])          # noqa: E731  feeder panels first, then the JBs
    meta = dict(customer="", project=d.get("project") or "", file=d.get("file") or "")
    return sorted(pans.values(), key=order), warns, meta


if __name__ == "__main__":
    d = parse(sys.argv[1], os.path.basename(sys.argv[1]))
    ps, w, m = panels(d["id"])
    print(d["id"], m)
    for p in ps:
        print(p["name"], "jb" if p.get("jb") else "", len(p["motors"]), "motors", len(p["instruments"]), "instruments", p["systems"][:4])
    print("\n".join(w))
