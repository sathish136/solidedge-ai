"""Write a WTT-style MR (material requisition / BOM) workbook from a design JSON
and, optionally, from the built assembly's part counts.

Usage:
    python -I make_mr.py design.json --out "<project>\\MR\\WTT-XXXX-RO-MR.xlsx" [--bom bom.json]

Item codes follow the grammar seen in WTT MR sheets (e.g.
PVFRP8IN300PSI6EMP..., ROMBWHYDCPA5-44IN, PASMESS316S10DN40-1 1/2INERW,
SQTISOSS31650X503MMERW).  They are generated for the ERP user to verify, not
to be trusted blindly: the ERP master is the authority for exact codes.
"""
import argparse
import json
import os
import re
import sys

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
except ImportError:
    sys.exit("pip install openpyxl")

INCH = {"DN8": "1/4IN", "DN10": "3/8IN", "DN15": "1/2IN", "DN20": "3/4IN", "DN25": "1IN", "DN32": "1 1/4IN", "DN40": "1 1/2IN",
        "DN50": "2IN", "DN65": "2 1/2IN", "DN80": "3IN", "DN100": "4IN", "DN125": "5IN", "DN150": "6IN", "DN200": "8IN",
        "DN250": "10IN", "DN300": "12IN"}


def pipe_code(dn, moc, sch):
    s = {"SCH-5": "S05", "SCH-10": "S10", "SCH-40": "S40"}.get(sch, "S10")
    return (f"PASME{moc}{s}{dn}-{INCH.get(dn, dn)}ERW",
            f"ROUND PIPE-P-ASME-{moc}-{s}-{dn}-{INCH.get(dn, dn)}-ERW",
            f"Standard : ASME, MOC : {moc}, Pressure Rating : {sch}, Pipe/Fitting Size : {dn}-{INCH.get(dn, dn)}, Pipe Type : ERW Pipe")


def pvcu_pipe_code(dn):
    return (f"PASMEPVC-U PN10{dn}-{INCH.get(dn, dn)}PE",
            f"ROUND PIPE-P-ASME-PVC-U -PN10-{dn}-{INCH.get(dn, dn)}-PE",
            f"Standard : ASME, MOC : PVC-U, Pressure Rating : PN10, Pipe/Fitting Size : {dn}-{INCH.get(dn, dn)}, Pipe Type : Plain End")


def vessel_code(size_in, psi, elems, port="MP"):
    return (f"PVFRP{size_in}IN{psi}PSI{elems}E{port}",
            f"RO PRESSURE VESSEL-PV-FRP-{size_in}IN-{psi}PSI-{elems}E-{port}",
            f"MOC : FRP, Pressure Vessel Diameter : {size_in}\", Pressure Rating : {psi} PSI, No of Element : {elems} Element, Port Type : {'Multi port' if port=='MP' else 'End port'}")


def membrane_code(model, size_in):
    m = re.sub(r"[^A-Z0-9-]", "", model.upper().split("/")[0].split("(")[0].strip())
    return (f"ROMBWHYD{m}{size_in}IN", f"RO MEMBRANE ITEM-ROM-BW-HYD-{m}-{size_in}IN",
            f"RO Membrane type : Brackish Water, RO Membrane Make : Hydranautics, RO Membrane Model no : {model}, RO Membrane Size : {size_in} INCH")


def tube_code(kind, size, moc="SS316"):
    if kind == "SQT":
        return (f"SQTISO{moc}{size}ERW", f"SQUARE TUBE-SQT-ISO-{moc}-{size}-ERW", f"Standard : ISO, MOC : {moc}, Square Tube Size : {size}, Square tube Type : ERW")
    return (f"RTISO{moc}{size}ERW", f"RECTANGULAR TUBE-RT-ISO-{moc}-{size}-ERW", f"Standard : ISO, MOC : {moc}, Rectangular Tube Size : {size}, Rectangular Tube Type : ERW Pipe")


def rows_from_design(d):
    rows = []
    mem = d["membranes"]
    dwg = f"{d['project']}-RO-001"
    for st in d["array"]:
        code, name, tech = vessel_code(mem["size_in"], st["psi"], st["elems_per_vessel"], "MP" if st["elems_per_vessel"] > 1 else "EP")
        rows.append((code, name, "Pressure Vessel", tech + f" (stage {st['stage']}, port {st.get('port_dn', st.get('port',''))})", st["vessels"], "Nos", dwg))
    code, name, tech = membrane_code(mem["model"], mem["size_in"])
    rows.append((code, name, "RO Membrane", tech, mem["elements"], "Nos", dwg))
    hpp = d["pumps"]["hpp"]
    rows.append((f"HPPRORW{int(d['process']['feed_tds_ppm'])}{hpp.get('flow_m3h')}M3/HR{hpp.get('head_bar')}BAR{hpp.get('moc','SS316')}",
                 f"HIGH PRESSURE PUMP-HPP-RO-{hpp.get('family', hpp.get('model',''))}-{hpp.get('flow_m3h')}M3/HR-{hpp.get('head_bar')}BAR",
                 "High Pressure Pump", f"Grundfos {hpp.get('family', hpp.get('model',''))}, {hpp.get('flow_m3h')} m3/h @ {hpp.get('head_bar')} bar, {hpp.get('motor_kw')} kW, VFD", 1, "Nos", dwg))
    for b in d["pumps"].get("boosters", []):
        rows.append((f"HPPROBOOST{b['flow_m3h']}M3HR{b['head_bar']}BARSS316", f"BOOSTER PUMP-STAGE {b['stage']}-{b['family']}", "High Pressure Pump",
                     f"{b['flow_m3h']} m3/h @ {b['head_bar']} bar, {b['motor_kw']} kW", 1, "Nos", dwg))
    pf = d["prefilter"]
    rows.append((f"CF{pf['flow_m3h']}M3/HR3BAR5M", f"PRE FILTER-CF-{pf['flow_m3h']}m3/hr-5 MICRON", "Cartridge Filter", pf["type"], 1, "Nos", dwg))
    rows.append((f"TANKCIP{d['cip']['tank_liters']}LIT", f"CIP TANK-{d['cip']['tank_liters']} LIT-LLDPE", "Tank", d["cip"].get("chemicals", ""), 1, "Nos", dwg))
    # frame
    sq = "80X80X3MM" if d["skid"]["length_mm"] > 7000 else "50X50X3MM"
    code, name, tech = tube_code("SQT", sq)
    est_len = round((2 * d["skid"]["length_mm"] + 4 * d["skid"]["width_mm"] + 6 * d["skid"]["height_mm"]) / 1000 * 1.15, 1)
    rows.append((code, name, "Square Tube", tech, est_len, "Meter", dwg))
    code, name, tech = tube_code("RT", "50X30MM3MM")
    rows.append((code, name, "Rectangular Tube", tech, round(d["skid"]["layout"]["rows"] * d["skid"]["width_mm"] / 1000 * 2, 1), "Meter", dwg))
    # lines
    for key, ln in d["lines"].items():
        mat = ln.get("material", "")
        est = round(max(1.0, d["skid"]["length_mm"] / 1000 * 1.2), 1)
        if "PVC" in mat and ("before_hpp" in key or "permeate" in key):
            code, name, tech = pvcu_pipe_code(ln["dn"])
        else:
            code, name, tech = pipe_code(ln["dn"], "SS316L" if "316L" in mat else "SS316", ln.get("schedule", "SCH-10"))
        rows.append((code, name, "Pipe", tech + f"  [{key}: {ln['flow']} m3/h, {ln.get('velocity')} m/s]", est, "Meter", dwg))
    # electro valves (mini) or stage valves
    for k, v in d["valves"].items():
        if isinstance(v, dict):
            for line, dn in v.items():
                rows.append((f"SBVASMESS316SS316EPDMSOPN20{dn}", f"SOLENOID BALL VALVE-SBV-{dn}-{line}", "Solenoid ball valve", f"{line.replace('_',' ')} electro valve {dn}", 1, "Nos", dwg))
        else:
            rows.append(("", k.upper(), "Valve", v, 1, "Lot", dwg))
    for k, v in d["instruments"].items():
        rows.append(("", k.upper(), "Instrument", v, 1, "Lot", dwg))
    dz = d["pumps"].get("dosing", {})
    for k, v in dz.items():
        if isinstance(v, (int, float)):
            rows.append((f"DP{int(v)}LPH", f"DOSING PUMP-{k.replace('_lph','').upper()}-{v} LPH", "Dosing Pump", f"{v} LPH @ 5 bar, PP head", 1, "Nos", dwg))
    return rows


def rows_from_bom(bom, dwg):
    rows = []
    for r in bom:
        name = r["part"]
        props = r.get("props", {}) or {}
        desc = props.get("description", "") or os.path.splitext(name)[0]
        rows.append(("", desc.upper(), props.get("description", "3D part"), f"{name}  SIZE:{props.get('SIZE','')} MOC:{props.get('MOC','')} LEN:{props.get('LENGTH_MM','')}", r["qty"], "Nos", dwg))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("design")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bom", help="bom json from se_inspect.py/se_build.py to add a 3D parts sheet")
    a = ap.parse_args()
    with open(a.design, encoding="utf-8") as f:
        d = json.load(f)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Items"
    hdr = ["Item Code", "Item Name", "Description", "Technical Description", "Quantity", "Stock UOM", "Drawing No"]
    ws.append(hdr)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    merged = []
    seen = {}
    for r in rows_from_design(d):
        key = (r[0], r[1], r[5]) if r[0] else None
        if key and key in seen and isinstance(r[4], (int, float)):
            i = seen[key]
            old = merged[i]
            merged[i] = (old[0], old[1], old[2], old[3] + " | " + r[3].split("  [")[0] if old[3] != r[3] else old[3], round(old[4] + r[4], 2), old[5], old[6])
            continue
        if key:
            seen[key] = len(merged)
        merged.append(r)
    for r in merged:
        ws.append(list(r))
    for col, w in zip("ABCDEFG", (34, 48, 20, 70, 10, 10, 18)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws2 = wb.create_sheet("Design basis")
    p = d["process"]
    for k, v in [("Project", d["project"]), ("Title", d["title"]), ("Family", d["family"]),
                 ("Permeate m3/h", p["permeate_m3h"]), ("Feed m3/h", p["feed_m3h"]), ("Reject m3/h", p["reject_m3h"]),
                 ("Recovery %", p["recovery_pct"]), ("Flux lmh", p["flux_lmh"]), ("Feed TDS ppm", p["feed_tds_ppm"]),
                 ("HPP m3/h @ bar", f"{p['hpp_flow_m3h']} @ {p['hpp_pressure_bar']}"),
                 ("Skid L x W x H mm", f"{d['skid']['length_mm']} x {d['skid']['width_mm']} x {d['skid']['height_mm']}"),
                 ("Connected load kW", d["electrical"]["connected_load_kw"]), ("Reference", d["reference"]["base_design"]), ("Note", d["reference"]["note"])]:
        ws2.append([k, v])
    ws2.column_dimensions["A"].width = 22
    ws2.column_dimensions["B"].width = 90
    if a.bom and os.path.exists(a.bom):
        with open(a.bom, encoding="utf-8") as f:
            bom = json.load(f)
        ws3 = wb.create_sheet("3D parts")
        ws3.append(hdr)
        for r in rows_from_bom(bom.get("bom", bom), f"{d['project']}-RO-000-00"):
            ws3.append(list(r))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    wb.save(a.out)
    print(f"MR written: {a.out}  ({ws.max_row-1} items)")


if __name__ == "__main__":
    main()
