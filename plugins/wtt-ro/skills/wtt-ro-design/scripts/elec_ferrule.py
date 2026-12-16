"""Ferrule (wire number) list of a WTT panel, built from the same circuits the EPLAN pages draw (electrical team
2026-11-03: 'ferrule list export').

Every panel wire gets one row: wire number (= the ferrule text printed at both ends), from device:terminal, to
device:terminal, size, core colour, the page.column of the circuit.  Numbering as WTT panels are ferruled:
  power     bus taps R / Y / B (comb GV1G09) -> -Qn:1/3/5;  -Qn:2/4/6 -> -Kn:1/3/5 = nL1 nL2 nL3;  -Kn (or -QRn) ->
            -X1 = nU nV nW (star-delta nU1.. / nU2.., star point nSP; VFD nR nS nT into the drive, nU nV nW out)
  230 V AC  control ladder: Ph K0 / Ne K0 rails, Cn1 (after the -SRn contact), Cn2 (after the interlock) ... -Kn:A1
  24 V DC   PLC: L+ / M rails, the PLC address as wire number on the channel wire (I0.3, Q0.0, IW64 ...)
Wire sizes / colours: power = the feeder cable size, RD YE BU (BK neutral); 230 V control 1.0 mm² RD (phase) / BK
(neutral); 24 V DC 0.75 mm² RD (L+) / BK (M), PLC signal wires 0.5 mm² BU; earth GNYE.
"""
import os
import re

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

THIN = Side(style="thin", color="000000")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HFILL = PatternFill("solid", fgColor="D9E1F2")
GFILL = PatternFill("solid", fgColor="FCE4D6")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
COLS = [("S.NO", 6), ("WIRE NO (FERRULE)", 16), ("FROM", 22), ("TO", 22), ("SIZE mm²", 9), ("COLOUR", 8), ("CIRCUIT", 34),
        ("PAGE.COL", 9), ("GROUP", 12)]
PH_COL = {"R": "RD", "Y": "YE", "B": "BU", "N": "BK"}


def _row(rows, wire, frm, to, size, colour, circuit, page, group):
    rows.append(dict(wire=wire, frm=frm, to=to, size=size, colour=colour, circuit=circuit, page=page, group=group))


def _cable_sq(f):
    m = re.search(r"x\s*([\d.]+)", str(f.get("cable_dwg") or f.get("cable_text") or ""))
    try:
        return float(m.group(1)) if m else float(f.get("cable") or 2.5)
    except (TypeError, ValueError):
        return 2.5


def _pc(goto, key, n, colmap="pw_col"):
    pg = goto.get(key, {}).get(n)
    if not pg:
        return ""
    return f"{pg}.{goto.get(colmap, {}).get(n, 0)}"


def ferrule_rows(panel, goto):
    """[{wire, frm, to, size, colour, circuit, page, group}] of one panel (power, 230 V control, 24 V DC PLC wiring)"""
    import elec_vfd as ev
    rows = []
    goto = goto or {}
    feeders = panel.get("feeders") or []
    d = panel.get("design") or {}
    mk = panel.get("vfd_make")
    vl = ev.lib(mk)
    # ---- power circuits
    for f in feeders:
        n, st = f["no"], f.get("starter")
        one = f.get("phase") == 1
        keys = ["R", "N"] if one else ["R", "Y", "B"]
        sq = _cable_sq(f)
        mpcb = (f.get("sw") or "MPCB") == "MPCB"
        q = f"-Q{n}" if mpcb else f"-F{n}"
        pg = _pc(goto, "motor_of", n)
        name = f.get("desc") or f.get("tag") or f"M{n}"
        for i, k in enumerate(keys):
            _row(rows, f"{k}", f"BUS {k} (GV1G09)", f"{q}:{2 * i + 1}", sq, PH_COL[k], f"{name} - supply", pg, "POWER")
        ph = ["L1", "L2", "L3"] if not one else ["L", "N"]
        if st == "SD":
            parts = str(f.get("contactor") or "").split("-")
            for i, k in enumerate(keys):
                _row(rows, f"{n}{ph[i]}", f"{q}:{2 * i + 2}", f"-K{n}M:{2 * i + 1}", sq, PH_COL[k], f"{name} - MPCB to main contactor", pg, "POWER")
                _row(rows, f"{n}{ph[i]}", f"{q}:{2 * i + 2}", f"-K{n}D:{2 * i + 1}", sq, PH_COL[k], f"{name} - bridge to delta contactor", pg, "POWER")
            lead1 = ["U1", "V1", "W1"]
            lead2 = ["U2", "V2", "W2"]
            has_olr = f.get("olr") not in (None, "-", "")
            for i, k in enumerate(keys):
                if has_olr:
                    _row(rows, f"{n}T{i + 1}", f"-K{n}M:{2 * i + 2}", f"-QR{n}:{2 * i + 1}", sq, PH_COL[k], f"{name} - main contactor to OLR", pg, "POWER")
                    _row(rows, f"{n}{lead1[i]}", f"-QR{n}:{2 * i + 2}", f"-X1:{n}{lead1[i]}", sq, PH_COL[k], f"{name} - to motor terminals", pg, "POWER")
                else:
                    _row(rows, f"{n}{lead1[i]}", f"-K{n}M:{2 * i + 2}", f"-X1:{n}{lead1[i]}", sq, PH_COL[k], f"{name} - to motor terminals", pg, "POWER")
                _row(rows, f"{n}{lead2[i]}", f"-K{n}D:{2 * i + 2}", f"-X1:{n}{lead2[i]}", sq, PH_COL[k], f"{name} - delta to motor terminals", pg, "POWER")
                _row(rows, f"{n}{lead2[i]}", f"-K{n}D:{2 * i + 2}", f"-K{n}S:{2 * i + 1}", sq, PH_COL[k], f"{name} - delta output to star contactor", pg, "POWER")
            _row(rows, f"{n}SP", f"-K{n}S:2", f"-K{n}S:4, -K{n}S:6", sq, "BK", f"{name} - star point", pg, "POWER")
            _row(rows, f"PE{n}", "EARTH BUSBAR", f"-X1:PE{n}", sq, "GNYE", f"{name} - earth", pg, "POWER")
            continue
        if st in ("VFD", "SOFT"):
            mains = [ev.tname(t) for t in vl["mains"]] if st == "VFD" else ["R/L1", "S/L2", "T/L3"]
            mot_t = [ev.tname(t) for t in vl["motor"]] if st == "VFD" else ["U/T1", "V/T2", "W/T3"]
            pe_t = ev.tname(vl["pe"]) if st == "VFD" else "PE"
            nxt = f"-LR{n}" if (st == "VFD" and f.get("reactor")) else f"-U{n}"
            for i, k in enumerate(keys):
                _row(rows, f"{n}{ph[i]}", f"{q}:{2 * i + 2}", f"{nxt}:{('X' + str(2 * i + 1)) if nxt.startswith('-LR') else mains[i]}",
                     sq, PH_COL[k], f"{name} - MPCB to {'line reactor' if nxt.startswith('-LR') else 'drive'}", pg, "POWER")
            if nxt.startswith("-LR"):
                for i, k in enumerate(keys):
                    _row(rows, f"{n}{('R', 'S', 'T')[i]}", f"-LR{n}:X{2 * i + 2}", f"-U{n}:{mains[i]}", sq, PH_COL[k],
                         f"{name} - line reactor to drive", pg, "POWER")
            for i, k in enumerate(keys):
                _row(rows, f"{n}{('U', 'V', 'W')[i]}", f"-U{n}:{mot_t[i]}", f"-X1:{n}{('U', 'V', 'W')[i]}", sq, PH_COL[k],
                     f"{name} - drive to motor terminals", pg, "POWER")
            _row(rows, f"PE{n}", "EARTH BUSBAR", f"-U{n}:{pe_t}, -X1:PE{n}", sq, "GNYE", f"{name} - earth", pg, "POWER")
            continue
        has_olr = f.get("olr") not in (None, "-", "")
        leads = ["P", "N"] if one else ["U", "V", "W"]
        for i, k in enumerate(keys):
            _row(rows, f"{n}{ph[i]}", f"{q}:{2 * i + 2}", f"-K{n}:{2 * i + 1}", sq, PH_COL[k], f"{name} - MPCB to contactor", pg, "POWER")
            if has_olr:
                _row(rows, f"{n}T{i + 1}", f"-K{n}:{2 * i + 2}", f"-QR{n}:{2 * i + 1}", sq, PH_COL[k], f"{name} - contactor to OLR", pg, "POWER")
                _row(rows, f"{n}{leads[i]}", f"-QR{n}:{2 * i + 2}", f"-X1:{n}{leads[i]}", sq, PH_COL[k], f"{name} - to motor terminals", pg, "POWER")
            else:
                _row(rows, f"{n}{leads[i]}", f"-K{n}:{2 * i + 2}", f"-X1:{n}{leads[i]}", sq, PH_COL[k], f"{name} - to motor terminals", pg, "POWER")
        _row(rows, f"PE{n}", "EARTH BUSBAR", f"-X1:PE{n}", sq, "GNYE", f"{name} - earth", pg, "POWER")
    # ---- 230 V AC control circuit (slim relay -> interlock -> contactor coil), as elec_plc_draw.draw_ctrl
    import elec_plc_draw as epd
    twins = epd._twins(feeders)
    trafo = goto.get("trafo")
    ctrl1 = (goto.get("ctrl_pages") or [None])[0]
    if feeders and ctrl1:
        tp = f"{trafo}.8" if trafo else ""
        _row(rows, "F2:2", "-F2:2", "-X5:6", 1.0, "RD", "CONTROL ON - 230 V phase", tp, "230VAC")
        _row(rows, "C01", "-X5:6", "-S0:1", 1.0, "RD", "CONTROL ON - E-stop", f"{ctrl1}.0", "230VAC")
        _row(rows, "C02", "-S0:2", "-S4:3, -K0:13", 1.0, "RD", "CONTROL ON - push button / seal-in", f"{ctrl1}.0", "230VAC")
        _row(rows, "C03", "-S4:4, -K0:14", "-K0:A1, -S4:x1", 1.0, "RD", "CONTROL ON - K0 coil", f"{ctrl1}.0", "230VAC")
        _row(rows, "F2:4", "-K0:A2, -S4:x2", "-X5:106 -> -F2:4", 1.0, "BK", "CONTROL ON - neutral", f"{ctrl1}.1", "230VAC")
        _row(rows, "Ph K0", "-K0:2", "230V Ph K0 rail", 1.0, "RD", "control rail after CONTROL ON", tp, "230VAC")
        _row(rows, "Ne K0", "-K0:4", "230V Ne K0 rail", 1.0, "BK", "control rail neutral", tp, "230VAC")
    for f in feeders:
        n, st = f["no"], f.get("starter")
        name = f.get("desc") or f.get("tag") or f"M{n}"
        pg = _pc(goto, "ctrl_of", n, "ctrl_col")
        tw = twins.get(n)
        if st in ("VFD", "SOFT"):
            tc, ti = (ev.term(mk, "run", 0), ev.term(mk, "run", 1)) if st == "VFD" else ("COM", "RUN")
            _row(rows, f"C{n}1", f"-U{n}:{tc}", f"-SR{n}:11", 0.75, "BU", f"{name} - drive run command", pg, "230VAC")
            _row(rows, f"C{n}2", f"-SR{n}:14", f"-U{n}:{ti}", 0.75, "BU", f"{name} - drive run command", pg, "230VAC")
            if ev.thermistor_on_drive(f) and ev.lib(mk)["role"].get("ptc"):
                for i, t in enumerate(ev.lib(mk)["role"]["ptc"][:2]):
                    _row(rows, f"{n}T{i + 1}", f"-X2:{n}T{i + 1}", f"-U{n}:{ev.tname(t)}", 0.5, "BK", f"{name} - motor PTC to drive",
                         _pc(goto, "motor_of", n), "THERMISTOR")
            continue
        if f.get("local_sel"):
            _row(rows, "Ph K0", "230V Ph K0 rail", f"-S{n + 4}:3", 1.0, "RD", f"{name} - local selector", pg, "230VAC")
            _row(rows, f"C{n}1", f"-S{n + 4}:4", f"-Q{n}:43", 1.0, "RD", f"{name} - selector to MPCB aux", pg, "230VAC")
            _row(rows, f"C{n}2", f"-Q{n}:44", f"-K{n}:A1, -S{n + 4}:x1", 1.0, "RD", f"{name} - contactor coil", pg, "230VAC")
            _row(rows, "Ne K0", f"-K{n}:A2, -S{n + 4}:x2", "230V Ne K0 rail", 1.0, "BK", f"{name} - coil neutral", pg, "230VAC")
            continue
        if st == "SD":
            _row(rows, "Ph K0", "230V Ph K0 rail", f"-SR{n}:11, -K{n}M:13, -K{n}M:23, -K{n}M:33", 1.0, "RD", f"{name} - star-delta branches", pg, "230VAC")
            w = f"C{n}1"
            if tw:
                _row(rows, w, f"-SR{n}:14", f"-K{tw}M:21", 1.0, "RD", f"{name} - interlock with the twin", pg, "230VAC")
                w = f"C{n}2"
                _row(rows, w, f"-K{tw}M:22", f"-K{n}M:A1", 1.0, "RD", f"{name} - main contactor coil", pg, "230VAC")
            else:
                _row(rows, w, f"-SR{n}:14", f"-K{n}M:A1", 1.0, "RD", f"{name} - main contactor coil", pg, "230VAC")
            _row(rows, f"C{n}3", f"-K{n}M:14", f"-KT{n}:A1", 1.0, "RD", f"{name} - timer", pg, "230VAC")
            _row(rows, f"C{n}4", f"-K{n}M:24", f"-KT{n}:15", 1.0, "RD", f"{name} - star branch", pg, "230VAC")
            _row(rows, f"C{n}5", f"-KT{n}:16", f"-K{n}D:21", 1.0, "RD", f"{name} - star branch interlock", pg, "230VAC")
            _row(rows, f"C{n}6", f"-K{n}D:22", f"-K{n}S:A1", 1.0, "RD", f"{name} - star contactor coil", pg, "230VAC")
            _row(rows, f"C{n}7", f"-K{n}M:34", f"-KT{n}:18", 1.0, "RD", f"{name} - delta branch", pg, "230VAC")
            _row(rows, f"C{n}8", f"-KT{n}:18", f"-K{n}S:21", 1.0, "RD", f"{name} - delta branch interlock", pg, "230VAC")
            _row(rows, f"C{n}9", f"-K{n}S:22", f"-K{n}D:A1", 1.0, "RD", f"{name} - delta contactor coil", pg, "230VAC")
            _row(rows, "Ne K0", f"-K{n}M:A2, -KT{n}:A2, -K{n}S:A2, -K{n}D:A2", "230V Ne K0 rail", 1.0, "BK", f"{name} - coil neutral", pg, "230VAC")
            continue
        _row(rows, "Ph K0", "230V Ph K0 rail", f"-SR{n}:11", 1.0, "RD", f"{name} - slim relay contact", pg, "230VAC")
        if tw:
            _row(rows, f"C{n}1", f"-SR{n}:14", f"-K{tw}:21", 1.0, "RD", f"{name} - interlock with the twin", pg, "230VAC")
            _row(rows, f"C{n}2", f"-K{tw}:22", f"-K{n}:A1", 1.0, "RD", f"{name} - contactor coil", pg, "230VAC")
        else:
            _row(rows, f"C{n}1", f"-SR{n}:14", f"-K{n}:A1", 1.0, "RD", f"{name} - contactor coil", pg, "230VAC")
        _row(rows, "Ne K0", f"-K{n}:A2", "230V Ne K0 rail", 1.0, "BK", f"{name} - coil neutral", pg, "230VAC")
    # ---- thermistor relays
    for f in feeders:
        if f.get("thermistor") and not ev.thermistor_on_drive(f):
            n = f["no"]
            t = goto.get("therm_of", {}).get(n)
            pg = f"{t[0]}.{t[1]}" if t else ""
            _row(rows, "F2:2", "F2:2 rail", f"-R2{n}:A1", 1.0, "RD", f"{f.get('desc') or ''} - thermistor relay supply", pg, "230VAC")
            _row(rows, "F2:4", f"-R2{n}:A2", "F2:4 rail", 1.0, "BK", f"{f.get('desc') or ''} - thermistor relay neutral", pg, "230VAC")
            for i, tt in enumerate(("T1", "T2", "T3")):
                _row(rows, f"{n}{tt}", f"-X2:{3 * (n - 1) + i + 1}", f"-R2{n}:{tt}", 0.5, "BK", f"{f.get('desc') or ''} - PTC thermistor", pg, "THERMISTOR")
    # ---- 24 V DC PLC wiring: one row per used channel (address = wire number) + the card supplies
    cards = {c["no"]: c for c in (d.get("plc") or {}).get("cards") or []}
    for s in d.get("io") or []:
        if s.get("card") is None or s.get("ch") is None:
            continue
        card = cards.get(s["card"])
        addr = s.get("addr_v") or s.get("addr") or ""
        pgs = ""
        for key, lst in (("di_pages", None), ):
            pass
        dev = str(s.get("dev") or s.get("tag") or "")
        if s["io"] == "DI":
            tdev = dev.split(" ")[0] if " " in dev else dev
            nums = dev.split(" ")[1] if " " in dev else "13/14"
            a, b = (nums.split("/") + ["", ""])[:2]
            _row(rows, "L+", "L+ rail (-X4)", f"{tdev}:{a}" if a else tdev, 0.5, "BU", f"{s['desc']} - 24 V to the contact", pgs, "PLC DI")
            _row(rows, addr, f"{tdev}:{b}" if b else tdev, f"-A{s['card']}:{s['ch'] + 1}", 0.5, "BU", f"{s['desc']} - PLC input", pgs, "PLC DI")
        elif s["io"] == "DO":
            coil = dev.split("/")[0] if s.get("src") == "sr" else (f"-SRV{s['ch'] + 1}" if s.get("src") == "valve" else dev or f"-KA{s['ch'] + 1}")
            _row(rows, addr, f"-A{s['card']}:{s['ch'] + 1}", f"{coil}:A1", 0.5, "BU", f"{s['desc']} - PLC output", pgs, "PLC DO")
            _row(rows, "M", f"{coil}:A2", "M rail", 0.5, "BK", f"{s['desc']} - relay coil return", pgs, "PLC DO")
        elif s["io"] == "AI" and s.get("src") == "drive" and " " in dev:      # drive analogue output (elec_vfd role 'fb')
            tdev, a, b = dev.split(" ")[0], *(dev.split(" ")[1].split("/") + ["", ""])[:2]
            _row(rows, addr, f"{tdev}:{a}", f"-A{s['card']}:+{s['ch'] + 1}", 0.5, "BU", f"{s['desc']} - 4-20 mA feedback", pgs, "PLC AI")
            _row(rows, "M", f"{tdev}:{b}", "M rail", 0.5, "BK", f"{s['desc']} - feedback return", pgs, "PLC AI")
        elif s["io"] == "AI":
            tag = s.get("tag") or "AI"
            _row(rows, "L+", "L+ rail", f"-X3:{3}{s['ch']:02d}+ ({tag} +)", 0.5, "RD", f"{s['desc']} - 2-wire transmitter supply", pgs, "PLC AI")
            _row(rows, addr, f"-X3:{3}{s['ch']:02d} ({tag} -)", f"-A{s['card']}:+{s['ch'] + 1}", 0.5, "BU", f"{s['desc']} - 4-20 mA signal", pgs, "PLC AI")
        elif s["io"] == "AO":
            tdev, a, b = (dev.split(" ")[0], *(dev.split(" ")[1].split("/") + ["", ""])[:2]) if " " in dev else (dev or "-U", "AI1", "COM")
            _row(rows, addr, f"-A{s['card']}:+{s['ch'] + 1}", f"{tdev}:{a}", 0.5, "BU", f"{s['desc']} - 4-20 mA reference", pgs, "PLC AO")
            _row(rows, "M", f"{tdev}:{b}", "M rail", 0.5, "BK", f"{s['desc']} - reference return", pgs, "PLC AO")
    for no, card in cards.items():
        if card["kind"] in ("DI", "DO", "AI", "AO", "CPU", "COUPLER"):
            _row(rows, "L+", "L+ rail (-X4)", f"-A{no}:L+", 0.75, "RD", f"-A{no} {card['code']} card supply", "", "PLC 24VDC")
            _row(rows, "M", f"-A{no}:M", "M rail (-X4)", 0.75, "BK", f"-A{no} {card['code']} card supply", "", "PLC 24VDC")
    for i, r in enumerate(rows):
        r["no"] = i + 1
    return rows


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


def _sheet_rows(ws, meta, pname, rows):
    _title(ws, meta, f"{pname} - FERRULE / WIRE NUMBER LIST  ({len(rows)} wires)", len(COLS))
    for c, (h, w) in enumerate(COLS, 1):
        cell = ws.cell(4, c, h)
        cell.font = Font(bold=True, size=9)
        cell.alignment = CENTER
        cell.fill = HFILL
        cell.border = BOX
        ws.column_dimensions[openpyxl.utils.get_column_letter(c)].width = w
    r = 5
    last = None
    for row in rows:
        if row["group"] != last:
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(COLS))
            ws.cell(r, 1, row["group"]).font = Font(bold=True)
            ws.cell(r, 1).fill = GFILL
            r += 1
            last = row["group"]
        for c, v in enumerate((row["no"], row["wire"], row["frm"], row["to"], row["size"], row["colour"], row["circuit"], row["page"], row["group"]), 1):
            cell = ws.cell(r, c, v)
            cell.border = BOX
            cell.alignment = LEFT if isinstance(v, str) and len(v) > 12 else CENTER
        r += 1
    r += 1
    ws.cell(r, 1, "Ferrule text = wire number at both ends; sizes: power = feeder cable size, 230 V control 1.0 mm², 24 V DC 0.75 mm², "
                  "PLC signals 0.5 mm²; colours RD YE BU (phases), BK (neutral / M), RD (L+), GNYE (earth).").font = Font(italic=True)
    ws.freeze_panes = "A5"


def write_xlsx(panels, path, meta):
    """panels = [(panel name, rows)] -> one sheet per panel in a ferrule-list workbook"""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for pname, rows in panels:
        ws = wb.create_sheet(re.sub(r"[\[\]\*\?/\\:]", " ", f"FERRULE {pname}")[:31])
        _sheet_rows(ws, meta, pname, rows)
    if not wb.sheetnames:
        wb.create_sheet("FERRULE")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    return path


def add_sheets(xlsx, panels, meta):
    """the same sheets appended to the starter-calculation workbook"""
    wb = openpyxl.load_workbook(xlsx)
    for pname, rows in panels:
        name = re.sub(r"[\[\]\*\?/\\:]", " ", f"FERRULE {pname}")[:31]
        if name in wb.sheetnames:
            del wb[name]
        _sheet_rows(wb.create_sheet(name), meta, pname, rows)
    wb.save(xlsx)
