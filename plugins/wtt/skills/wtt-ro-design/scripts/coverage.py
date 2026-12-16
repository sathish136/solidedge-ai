"""Instrument coverage check: RO Standard list (datasheet / costing tool) vs. what the 3D builder placed.

The costing tool's item list (after the user's ticks) is the specification; the builder's
``placed`` log (tag, file, note per occurrence) is the as-modelled state.  Every instrument row
of the list is matched to placed tags by family (flow, pressure transmitter, pressure gauge,
pH, level, conductivity, ORP, temperature, pressure switch) and by location (pre-filter,
stage n, HPP, reject, permeate, feed).  A PI/PT set from the library counts for both the gauge
and the transmitter row of the same location.

    cov = instrument_coverage(design, placed)
    cov["summary"] -> {"rows": 12, "ok": 9, "partial": 0, "missing": 1, "not_modelled": 2, "extras": 3}
    cov["rows"]    -> [{"item", "type", "family", "where", "stage", "required", "placed", "tags", "status", "note"}]
    cov["extras"]  -> instruments in the 3D model that no list row asked for
"""
import re

MODELLED = {"flow", "pt", "pg", "ph"}            # families the builders place today
FAMILY_NAMES = dict(flow="flow meter", pt="pressure transmitter", pg="pressure gauge", ph="pH sensor", level="level instrument",
                    cond="conductivity", orp="ORP", temp="temperature", ps="pressure switch")
ANY_INSTRUMENT = re.compile(r"EMFM|FLOW ?METER|ROTAMETER|\bFT-|PI/PT|\bPG-|\bPT-|\bPH\b|CONDUCTIVITY|\bCT-|\bORP\b|LEVEL|\bLT-|\bLS-|TEMPERATURE|\bTT-|PRESSURE SWITCH", re.I)


def _family(desc, typ):
    t = f"{typ or ''} {desc or ''}".upper()
    if re.search(r"VALVE|\bBV\b|\bBFV\b|\bNRV\b|CONNECTION SET|FITTING", t):
        return None                                         # PG ball valves / connection sets are piping, not instruments
    if re.search(r"FLOW ?METER|EMFM|ROTAMETER|FLOW TRANSMITTER|FLOW INDICATOR", t):
        return "flow"
    if re.search(r"PRESSURE TRANSMITTER|PRESSURE TRANSDUCER|\bPT\b", t):
        return "pt"
    if re.search(r"PRESSURE GAUGE|PRESSURE INDICATOR|\bPG\b|\bPI\b", t):
        return "pg"
    if re.search(r"\bPH\b", t):
        return "ph"
    if re.search(r"LEVEL", t):
        return "level"
    if re.search(r"CONDUCTIVITY|\bTDS\b", t):
        return "cond"
    if re.search(r"\bORP\b", t):
        return "orp"
    if re.search(r"TEMPERATURE|\bTT\b|\bTI\b", t):
        return "temp"
    if re.search(r"PRESSURE SWITCH", t):
        return "ps"
    return None


def _where(desc):
    u = (desc or "").upper()
    m = re.search(r"STAGE\s*-?\s*(\d+)|\bS(\d+)\b|\bST-?(\d+)\b", u)
    stage = int(next(g for g in m.groups() if g)) if m else None
    if re.search(r"PRE-?\s?FILTER|CARTRIDGE|\bMCF\b|\bCF\b", u):
        return "prefilter", stage
    if re.search(r"\bHPP\b|HIGH PRESSURE PUMP", u):
        return "hpp", stage
    if re.search(r"REJECT|CONCENTRATE|BRINE", u):
        return "reject", stage
    if re.search(r"PERMEATE|PRODUCT", u):
        return "permeate", stage
    if stage is not None:
        return "stage", stage
    if "FEED" in u:
        return "feed", None
    return "any", None


def _pattern(family, where, stage):
    s = stage
    if family == "flow":
        return {"feed": r"EMFM.*FEED|\bFT-1\d\d", "reject": r"EMFM.*REJECT|\bFT-4\d\d",
                "permeate": (rf"EMFM.*PERMEATE S{s}\b|\bFT-50{s}\b" if s else r"EMFM.*PERMEATE|\bFT-5\d\d"),
                "stage": rf"EMFM.*\bS{s}\b", "hpp": r"EMFM.*(HPP|FEED)"}.get(where, r"EMFM|FLOW ?METER|ROTAMETER|\bFT-")
    if family in ("pt", "pg"):
        return {"prefilter": r"PI/PT-10[12]\b|PRE-?FILTER (IN|OUT)", "hpp": r"PI/PT-103\b|HPP DISCHARGE",
                "reject": r"PI/PT-401\b|PI/PT.*REJECT", "permeate": r"PI/PT-501\b|PI/PT.*PERMEATE",
                "stage": rf"PI/PT S{s} (IN|OUT)\b", "feed": r"PI/PT-10\d\b"}.get(where, r"PI/PT|\bPG-|\bPT-")
    return {"ph": r"\bPH\b", "level": r"LEVEL|\bLT-|\bLS-", "cond": r"CONDUCTIVITY|\bCT-|\bCIT-", "orp": r"\bORP\b",
            "temp": r"TEMPERATURE|\bTT-|\bTI-", "ps": r"PRESSURE SWITCH|\bPS-"}[family]


def instrument_coverage(design, placed):
    rows_in = design.get("instruments_list") or []
    placed = [p for p in (placed or []) if p.get("tag") and p.get("tag") != "ERROR"]
    used = set()
    rows = []
    for it in rows_in:
        desc = it.get("description") or it.get("item") or ""
        fam = _family(desc, it.get("type"))
        if fam is None:
            continue                                        # dosing pumps, tanks, valves: not instruments
        where, stage = _where(desc)
        if stage is None and it.get("stage"):
            try:
                stage = int(it["stage"])
                where = "stage" if where == "any" else where
            except (TypeError, ValueError):
                pass
        rx = re.compile(_pattern(fam, where, stage), re.I)
        hits = [i for i, p in enumerate(placed) if rx.search(f"{p.get('tag', '')} {p.get('note', '')}")]
        used.update(hits)
        req = float(it.get("qty") or 0)
        n = len(hits)
        if req <= 0:
            status = "EXTRA" if n else "NOT REQUIRED"
        elif n >= req:
            status = "OK" if n == req else "OK (+extra)"
        elif n > 0:
            status = "PARTIAL"
        else:
            status = "MISSING" if fam in MODELLED else "NOT MODELLED"
        note = ""
        if status == "NOT MODELLED":
            note = f"{FAMILY_NAMES[fam]} is not placed by the builder yet - designer to add"
        elif status in ("MISSING", "PARTIAL"):
            note = "check the step log: the line carrying this instrument may have failed"
        elif fam in ("pt", "pg") and n:
            note = "library PI/PT set = gauge + transmitter on one mount"
        rows.append(dict(item=desc, type=it.get("type") or "", family=FAMILY_NAMES[fam], where=where, stage=stage,
                         required=int(req) if req == int(req) else req, placed=n,
                         tags=sorted({placed[i]["tag"] for i in hits})[:8], status=status, note=note))
    extras = [dict(tag=p["tag"], file=p.get("file", ""), note=p.get("note", "")) for i, p in enumerate(placed)
              if i not in used and ANY_INSTRUMENT.search(p.get("tag", ""))]
    summary = dict(rows=len(rows), ok=sum(r["status"].startswith("OK") for r in rows), partial=sum(r["status"] == "PARTIAL" for r in rows),
                   missing=sum(r["status"] == "MISSING" for r in rows), not_modelled=sum(r["status"] == "NOT MODELLED" for r in rows),
                   extras=len(extras))
    return dict(rows=rows, extras=extras, summary=summary)


def to_markdown(cov):
    s = cov["summary"]
    out = [f"## Instrument check (datasheet list vs 3D): {s['ok']} of {s['rows']} covered, {s['partial']} partial, "
           f"{s['missing']} missing, {s['not_modelled']} not modelled, {s['extras']} extra in 3D", "",
           "| Status | Item (list) | Type | Location | Required | Placed | 3D tags |", "|---|---|---|---|---|---|---|"]
    for r in cov["rows"]:
        loc = r["where"] + (f" {r['stage']}" if r["stage"] else "")
        out.append(f"| {r['status']} | {r['item']} | {r['type']} | {loc} | {r['required']} | {r['placed']} | {', '.join(r['tags'])} |")
    if cov["extras"]:
        out += ["", "Instruments in the 3D model that are not in the list:", ""]
        out += [f"- {e['tag']} ({e['file']})" for e in cov["extras"]]
    return "\n".join(out)


def write_xlsx(cov, path):
    """Instrument check as a small workbook (status colours) next to the assembly."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "INSTRUMENT CHECK"
    ws.append(["STATUS", "ITEM (DATASHEET LIST)", "TYPE", "LOCATION", "STAGE", "REQUIRED", "PLACED IN 3D", "3D TAGS", "NOTE"])
    for c in ws[1]:
        c.font = Font(bold=True)
    fills = {"OK": "C6EFCE", "OK (+extra)": "C6EFCE", "PARTIAL": "FFEB9C", "MISSING": "FFC7CE", "NOT MODELLED": "FFC7CE",
             "EXTRA": "DDEBF7", "NOT REQUIRED": "EDEDED"}
    for r in cov["rows"]:
        ws.append([r["status"], r["item"], r["type"], r["where"], r["stage"] or "", r["required"], r["placed"], ", ".join(r["tags"]), r["note"]])
        ws.cell(row=ws.max_row, column=1).fill = PatternFill("solid", fgColor=fills.get(r["status"], "FFFFFF"))
    if cov["extras"]:
        ws.append([])
        ws.append(["IN 3D BUT NOT IN THE LIST"])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
        for e in cov["extras"]:
            ws.append(["EXTRA", e["tag"], "", "", "", "", 1, e["file"], e["note"]])
    for col, w in zip("ABCDEFGHI", (14, 48, 28, 12, 7, 10, 12, 50, 60)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    wb.save(path)
    return path
