"""I/O list, PLC cards, instrument communication, panel sizing and panel BOM sheets, added to the starter-calculation
workbook (same header style as elec_starter.write_xlsx).  I/O list layout follows the WTT Mini RO IO TAG LIST (DIGITAL
INPUTS / DIGITAL OUTPUTS / ANALOG INPUTS / ANALOG OUTPUTS with S.NO, TAG NO, ADDRESS) plus the card, channel and
field device of every signal."""
import re

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

THIN = Side(style="thin", color="000000")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HFILL = PatternFill("solid", fgColor="D9E1F2")
GFILL = PatternFill("solid", fgColor="FCE4D6")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
IO_NAMES = {"DI": "DIGITAL INPUTS", "DO": "DIGITAL OUTPUTS", "AI": "ANALOG INPUTS", "AO": "ANALOG OUTPUTS"}


def _title(ws, meta, title, ncol):
    ws.merge_cells(start_row=1, start_column=1, end_row=2, end_column=2)
    ws.cell(1, 1, "WTT INTERNATIONAL PVT LTD").font = Font(bold=True, size=13, color="1F3864")
    ws.cell(1, 1).alignment = CENTER
    ws.merge_cells(start_row=1, start_column=3, end_row=1, end_column=ncol)
    ws.cell(1, 3, f"CUSTOMER : M/s.{meta.get('customer') or '-'}    PROJECT : {meta.get('project') or '-'}").font = Font(bold=True)
    ws.merge_cells(start_row=2, start_column=3, end_row=2, end_column=ncol)
    ws.cell(2, 3, title).font = Font(bold=True, color="C00000")
    for r in (1, 2):
        for c in range(1, ncol + 1):
            ws.cell(r, c).border = BOX


def _head(ws, r, cols):
    for c, (h, w) in enumerate(cols, 1):
        cell = ws.cell(r, c, h)
        cell.font = Font(bold=True, size=9)
        cell.alignment = CENTER
        cell.fill = HFILL
        cell.border = BOX
        ws.column_dimensions[L(c)].width = max(ws.column_dimensions[L(c)].width or 0, w)


def _row(ws, r, vals, fill=None):
    for c, v in enumerate(vals, 1):
        cell = ws.cell(r, c, v)
        cell.border = BOX
        cell.alignment = LEFT if isinstance(v, str) and len(v) > 12 else CENTER
        if fill:
            cell.fill = fill


def _sheet(wb, name):
    name = re.sub(r"[\[\]\*\?/\\:]", " ", name)[:31]
    if name in wb.sheetnames:
        del wb[name]
    return wb.create_sheet(name)


def add_sheets(xlsx, panels, meta):
    wb = openpyxl.load_workbook(xlsx)
    cols = [("S.NO", 6), ("TAG NO", 14), ("DESCRIPTION", 40), ("ADDRESS", 10), ("CARD", 14), ("CH", 5), ("FIELD / PANEL DEVICE", 22),
            ("SIGNAL", 12), ("SYSTEM", 22)]
    for pan in panels:
        d = pan.get("design") or {}
        if not d or d.get("error"):
            continue
        short = "".join(w[0] for w in pan["name"].replace("PANEL", "").split()) + "P"
        ws = _sheet(wb, f"IO {pan['name']}")
        _title(ws, meta, f"{pan['name']} - PLC I/O LIST  ({d['plc']['family_name']}, role {d['plc']['role'].upper()}, "
                         f"spare {int(d['plc']['spare'] * 100)}%)", len(cols))
        r = 4
        cards = {c["no"]: c for c in d["plc"]["cards"]}
        for io in ("DI", "DO", "AI", "AO"):
            sigs = [s for s in d["io"] if s["io"] == io]
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(cols))
            tot = d["plc"].get("total", {}).get(io, 0)
            ws.cell(r, 1, f"{IO_NAMES[io]}  -  used {len(sigs)}, installed {tot}, spare {max(0, tot - len(sigs))}").font = Font(bold=True)
            ws.cell(r, 1).fill = GFILL
            r += 1
            _head(ws, r, cols)
            r += 1
            for k, s in enumerate(sigs, 1):
                card = cards.get(s.get("card"))
                sig = {"DI": "24VDC", "DO": "24VDC", "AI": "4-20mA", "AO": "4-20mA"}[io]
                _row(ws, r, [k, s["tag"], s["desc"], s.get("addr") or "-", f"-A{s['card']} {card['code']}" if card else "-",
                             s.get("ch", "-"), s.get("dev") or "-", s.get("rng") or sig, s.get("system") or ""])
                r += 1
            r += 1
        if d.get("nodes"):
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(cols))
            ws.cell(r, 1, "COMMUNICATION NODES (MODBUS RTU / HART)").font = Font(bold=True)
            ws.cell(r, 1).fill = GFILL
            r += 1
            _head(ws, r, [("S.NO", 6), ("TAG NO", 14), ("DESCRIPTION", 40), ("PROTOCOL", 10), ("BUS", 14)])
            r += 1
            for k, n in enumerate(d["nodes"], 1):
                _row(ws, r, [k, n["tag"], n["desc"], n["proto"], "RS485 / EL6021" if n["proto"] == "MODBUS RTU" else "HART -> MODBUS TCP"])
                r += 1
        ws.freeze_panes = "A4"
        # PLC cards + panel BOM
        wsb = _sheet(wb, f"BOM {pan['name']}")
        bcols = [("S.NO", 6), ("GROUP", 14), ("DESCRIPTION (ERP ITEM NAME)", 80), ("MAKE", 22), ("QTY", 7), ("REMARKS", 30)]
        s = d["size"]
        _title(wsb, meta, f"{pan['name']} - PANEL BOM   |   {s['mount_text']}  {s['text']}   |   DOC {meta.get('project') or ''}-{short}-BOM",
               len(bcols))
        r = 4
        _head(wsb, r, bcols)
        r += 1
        for b in d["bom"]:
            _row(wsb, r, [b["no"], b["group"], b["desc"], b["make"], b["qty"], b.get("note") or ""])
            r += 1
        r += 1
        wsb.cell(r, 1, "Item names follow the WTT ERP (purchase orders 2026); confirm codes with purchase before raising the MR.").font = Font(italic=True)
    # summary of all panels: sizing, I/O, cards
    ws = _sheet(wb, "PANELS & PLC")
    scols = [("PANEL", 26), ("MOUNT", 12), ("ENCLOSURE SIZE", 34), ("DEPTH NEED mm", 10), ("PLC ROLE", 9), ("DI", 6), ("DO", 6), ("AI", 6),
             ("AO", 6), ("CARDS", 60), ("MODBUS", 8), ("HART", 6), ("24V LOAD A", 9), ("SMPS", 9), ("NOTES", 40)]
    _title(ws, meta, "PANELS - SIZE, PLC I/O AND CARDS", len(scols))
    _head(ws, 4, scols)
    r = 5
    for pan in panels:
        d = pan.get("design") or {}
        if not d or d.get("error"):
            continue
        s, p = d["size"], d["plc"]
        cards = {}
        for c in p["cards"]:
            cards[c["code"]] = cards.get(c["code"], 0) + 1
        _row(ws, r, [pan["name"], s["mount_text"], s["text"], s["depth_need"], p["role"].upper(), p["used"]["DI"], p["used"]["DO"],
                     p["used"]["AI"], p["used"]["AO"], ", ".join(f"{k} x{v}" for k, v in cards.items()), len(d["comm"]["rtu"]),
                     len(d["comm"]["hart"]), s["load_24v"], f"{s['smps']['amps']} A", "; ".join(s["notes"] + p["warnings"])])
        r += 1
    wb.move_sheet("PANELS & PLC", offset=-(len(wb.sheetnames) - 1) + 1)
    wb.save(xlsx)
    return xlsx
