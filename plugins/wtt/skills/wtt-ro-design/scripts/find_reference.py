"""Find the closest existing WTT designs on the share for a new RO requirement.

Usage:
    python -I find_reference.py --kld 100                 # closest RO designs by capacity
    python -I find_reference.py --kld 2000 --type industrial
    python -I find_reference.py --query "cartridge filter 20m3"   # free text over paths
    python -I find_reference.py --standard                # print the curated map of standard assets

Reads cache/share_index.json produced by index_share.py.  Results are grouped
into what a designer needs to start: top-level 3D assemblies, P&IDs, MR/BOM
sheets, data sheets and vessel arrangements.  Backup / trash / old-revision
copies are listed last.
"""
import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(os.path.dirname(HERE), "cache", "share_index.json")
SHARE = r"\\10.15.5.57\Design share"

# Curated anchors (verified 2026-10-27).  Paths are relative to the share root.
STANDARD = {
    "mini_ro_family_root": r"PROJECT(2026)\RO90",
    "mini_ro_20kld_top_asm": r"PROJECT(2026)\RO90\RO-20-KLD\ro-090\WTT-RO-090-000.asm",
    "mini_ro_20kld_latest_parts": r"PROJECT(2026)\RO90\RO-20-KLD\REV-04(03-09-2025)",
    "mini_ro_60kld_top_asm": r"PROJECT(2026)\RO90\RO-60-KLD\3D DESIGN\WTT-RO60-090-00-00.asm",
    "mini_ro_100kld_top_asm": r"PROJECT(2026)\RO90\RO-100-KLD\3D DESIGN\WTT-RO100-090-00-00.asm",
    "mini_ro_100kld_pid": r"DHIVAKAR\MINI RO-00\RO-100-KLD\P&ID\MINI_RO_100KLD_P&ID.pdf",
    "mini_ro_capacity_table": r"DHIVAKAR\MINI RO-00\table for capacities, dimension and kwa9fefe.xlsx",
    "mini_ro_outer_dimensions": r"DHIVAKAR\MINI RO-00\MINI RO OUTER DIMENSION.pdf",
    "mini_ro_design_sheets": r"DHIVAKAR\MINI RO-00\DESIGN SHEET",
    "mini_ro_mr_20kld": r"PROJECT(2026)\RO90\3D DESIGN\RO90-20KLD\NEW MR ITEMS.xlsx",
    "mini_ro_electro_valve_sizes": r"PROJECT(2026)\RO90\RO90-ELECTRO VALVE LIST.xlsx",
    "ro_250kld_3d": r"PROJECT(2026)\RO90\RO-250-KLD\3D-DESIGN\REV-03",
    "large_ro_vessel_arrays": r"WTT-STANDARD\VESSEL ARRANGMENT-OVERALL DATA\WTT RO Pressure Vessel overall data'-01.pdf",
    "large_ro_pipe_sizing_workbook": r"PROJECT (2025)\WTT-0850 AK SPINTEX RO\PIPE SIZING RO SYSTEM.xlsx",
    "large_ro_vessel_list_example": r"PROJECT (2025)\WTT-0850 AK SPINTEX RO\DATA SHEETS\RO PRESSURE VESSEL\WTT-0850- VESSEL list.xlsx",
    "large_ro_imsdesign_example": r"PROJECT (2025)\WTT-0850 AK SPINTEX RO\PROCESS DOC\MAIN RO-94_R-25C-3Y-FINAL.pdf",
    "ro_with_cip_assembly_pdf": r"WTT-0447-RO-WITH-CIP_ASM.pdf",
    "vessel_library_protec": r"SE LIBRARIES\RO PRESSURE VESSEL\PROTEC",
    "vessel_library_pentair": r"SE LIBRARIES\RO PRESSURE VESSEL\PENTAIR",
    "frame_library": r"SE LIBRARIES\FRAMES",
    "pipe_library_ss316l": r"SE LIBRARIES\SE PIPES\SS PIPES\SS316L",
    "pipe_library_pvcu": r"SE LIBRARIES\SE PIPES\PVC-U PIPES\ASME",
    "fittings_library_new": r"WTT-SE NEW LIBRARY",
    "valves_library": r"WTT-SE NEW LIBRARY\VALVES",
    "instruments_library": r"WTT-SE NEW LIBRARY\INSTRUMENTS",
    "equipment_library": r"EQUIPMENT",
    "cartridge_filters": r"EQUIPMENT\CATRIDGE FILTERS",
    "ro_membrane_puller": r"WTT-STANDARD\WTT-RO-PULLER",
    "frames_size_list": r"WTT-SE NEW LIBRARY\REFERENCE MATERIAL\FRAMES LIST.xlsx",
    "draft_templates_share": r"DHIVAKAR\WTT",
    "draft_template_local": r"C:\Program Files\Siemens\Solid Edge 2026\Template\WTT\TEMPLATE.dft",
}

TOP_ASM = re.compile(r"-(000|00-00|00)\.asm$", re.IGNORECASE)
PID = re.compile(r"P&ID|PID|P_ID", re.IGNORECASE)
MR = re.compile(r"\bMR\b|ITEM LIST|BOM|MR LIST|MR ITEMS", re.IGNORECASE)
DATASHEET = re.compile(r"DATA ?SHEET|GA\b|GAD", re.IGNORECASE)
VESSEL_ARR = re.compile(r"VESSEL ARR", re.IGNORECASE)
TYPE_HINT = {
    "industrial": re.compile(r"ETP|CETP|EFFLUENT|MAIN RO|SPINTEX|VARDH|MILLS|GREENTECH", re.IGNORECASE),
    "reject": re.compile(r"REJECT RO|BRINE", re.IGNORECASE),
    "raw": re.compile(r"RAW WATER", re.IGNORECASE),
    "brackish": re.compile(r"RO90|MINI RO|DOMESTIC|DRO", re.IGNORECASE),
    "nf": re.compile(r"\bNF\b|NANO", re.IGNORECASE),
}


def load_index():
    if not os.path.exists(INDEX):
        sys.exit(f"index missing: {INDEX}\nrun: python -I {os.path.join(HERE, 'index_share.py')}")
    with open(INDEX, encoding="utf-8") as f:
        return json.load(f)


def cap_kld(entry):
    c = entry.get("capacity")
    if not c:
        return None
    v, u = c
    if u == "MLD":
        return v * 1000
    if u.startswith("M3"):
        return v * 20   # m3/h at 20 h/day
    return v


def score(entry, kld, rtype, query):
    rel = entry["rel"]
    s = 0.0
    if entry["ro"]:
        s += 2
    c = cap_kld(entry)
    if kld and c:
        ratio = max(c, kld) / max(min(c, kld), 1)
        s += max(0, 6 - 3 * math_log(ratio))
    elif kld:
        s -= 1
    if rtype and TYPE_HINT.get(rtype) and TYPE_HINT[rtype].search(rel):
        s += 3
    if query:
        for tok in query.lower().split():
            if tok in rel.lower():
                s += 2
    if entry["backupish"]:
        s -= 4
    if entry["ext"] == ".asm" and TOP_ASM.search(entry["name"]):
        s += 3
    s += min(2, (time.time() - entry["mtime"]) / (365 * 86400) * -0.5 + 1)   # mild recency bonus
    return s


def math_log(x):
    import math
    return math.log(x)


def group(entry):
    rel = entry["rel"]
    if entry["ext"] == ".asm":
        return "3D assemblies" if TOP_ASM.search(entry["name"]) else "sub-assemblies"
    if entry["ext"] in (".pdf", ".dwg") and PID.search(rel):
        return "P&ID"
    if entry["ext"] in (".xlsx", ".xls", ".csv") and MR.search(rel):
        return "MR / BOM"
    if VESSEL_ARR.search(rel):
        return "vessel arrangement"
    if DATASHEET.search(rel):
        return "data sheets"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kld", type=float)
    ap.add_argument("--type", choices=list(TYPE_HINT.keys()))
    ap.add_argument("--query")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--standard", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.standard:
        for k, v in STANDARD.items():
            full = v if v.startswith("C:") else os.path.join(SHARE, v)
            print(f"{k:32s} {full}")
        return
    idx = load_index()
    files = idx["files"]
    scored = []
    for e in files:
        if not (e["ro"] or a.query):
            continue
        if e["ext"] not in (".asm", ".pdf", ".dwg", ".xlsx", ".xls", ".csv", ".docx"):
            continue
        scored.append((score(e, a.kld, a.type, a.query), e))
    scored.sort(key=lambda t: -t[0])
    groups = {}
    for sc, e in scored:
        g = group(e)
        if g == "sub-assemblies" or g == "other":
            continue
        if len(groups.setdefault(g, [])) < a.top:
            groups[g].append((round(sc, 1), e))
    if a.json:
        print(json.dumps({g: [dict(score=s, path=os.path.join(SHARE, e["rel"]), modified=time.strftime("%Y-%m-%d", time.localtime(e["mtime"])), backup=e["backupish"]) for s, e in rows] for g, rows in groups.items()}, indent=2))
        return
    print(f"index: {idx['count']} files, built {time.strftime('%Y-%m-%d', time.localtime(idx['built']))}")
    for g in ("3D assemblies", "P&ID", "MR / BOM", "vessel arrangement", "data sheets"):
        rows = groups.get(g, [])
        if not rows:
            continue
        print(f"\n== {g} ==")
        for s, e in rows:
            flag = "  [backup/old]" if e["backupish"] else ""
            print(f"  {s:5.1f}  {time.strftime('%Y-%m-%d', time.localtime(e['mtime']))}  {os.path.join(SHARE, e['rel'])}{flag}")


if __name__ == "__main__":
    main()
