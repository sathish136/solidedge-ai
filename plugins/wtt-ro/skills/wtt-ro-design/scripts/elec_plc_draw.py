"""EPLAN pages of the control / PLC side of a WTT panel, drawn as WTT's 2026 sets (WTT-0871 Guetermann, common-design
share `ELECTRICAL DESIGN\\PROJECTS 2026 (ELECTRICAL)`):

    CONTROL CIRCUIT - MOTORS   thermistor relays -R2n of the submersible pumps (230 V AC, 11/14 -> PLC HEALTHY)
    TRANSFORMER                R / Y -> -F1 6A -> -1T1 1 kVA 415/230 V -> -F2 6A -> -X5 -> the 230 V AC rails
                               F2:2 / F2:4; loads -F4 LAP socket, -E1 ventilation fan, -K0 CONTROL ON contactor
                               (-> 230V Ph K0 / Ne K0), -F5 panel lamp
    SMPS                       230 V -> -T1 SMPS (Omron S8VK) -> -F3 10 A -> -X4 L+ / M
    CONTROL CIRCUIT 230VAC     first page: CONTROL ON circuit (-S0 E-stop, -S4 push button, -K0 seal-in and lamp);
                               then one column per motor: slim relay contact -SRn (PLC output) -> interlock of the
                               twin -> contactor coil -Kn; agitators from a door selector switch + MPCB aux; star-delta
                               with timer -KTn; drives: -SRn dry contact to the run input; hooter -H11 on the last page;
                               contact cross-reference table under every coil
    PLC ARRANGEMENT            the rack: CPU / coupler, I/O cards, power feed, end cap (-A0 ...) + module table
    PLC INPUTS / OUTPUTS       one page per card: DI contacts (-K 13/14 RUNNING, -Q 43/44 HEALTHY, -R2n 11/14, -K0
                               53/54, push buttons, floats), DO -> slim relay coils -SRn, AI 2-wire transmitters, AO
                               VFD speed reference
    NETWORK SWITCH             SCADA / router / HMI / switch, CPU, PROFINET / EtherCAT to the other panels, RS485
                               Modbus RTU nodes and HART converters, energy meter converter -A10
    OUTER / INNER GA           outer view (door devices as WTT-0871: H1-H3 lamps, S1 selector, S2 / S3 / S4 push
                               buttons, local selectors, S0 E-stop, 0Q1 handle, HMI) + mounting plate layout
"""
import re

import elec_sld as S
from elec_sld import X0, X1, COLW

PAGE_DESC = {"ctrl": "CONTROL CIRCUIT 230VAC", "therm": "CONTROL CIRCUIT - MOTORS", "trafo": "TRANSFORMER", "plc_arr": "PLC ARRANGEMENT",
             "plc_sup": "SMPS", "di": "PLC INPUTS DI", "do": "PLC OUTPUTS DO", "ai": "PLC INPUTS AI", "ao": "PLC OUTPUTS AO",
             "comm": "NETWORK SWITCH", "ga_out": "OUTER GA", "ga_side": "PANEL SIDE VIEW", "ga_in": "INNER GA"}
SHEET_KIND = {"ctrl": "CONTROL", "therm": "THERMISTOR", "trafo": "TRANSFORMER", "plc_arr": "PLC", "plc_sup": "SMPS", "di": "DI",
              "do": "DO", "ai": "AI", "ao": "AO", "comm": "NETWORK", "ga_out": "GA", "ga_side": "GA SIDE", "ga_in": "GA INNER"}
CTRL_COLS = 10
CH_PER_PAGE = {"DI": 16, "DO": 16, "AI": 8, "AO": 8}
L_POS, M_POS = 252.0, 68.0                      # 24 V rails on the DO pages
PH_Y, NE_Y = 236.0, 96.0                        # 230V Ph K0 / 230V Ne K0 rails on the control pages
# control pages: 10 equal slots between the rail ends, one contactor (coil) per slot - max 10 a page, all at one pitch
# (electrical team 2026-11-16).  CONTROL ON takes slots 0-1 of the first page, a star-delta 4 (KnM, KTn, KnS, KnD).
CTRL_XL, CTRL_XR = X0 + 14.0, X1 - 34.0
CTRL_P = (CTRL_XR - CTRL_XL) / CTRL_COLS


def ctrl_x(slot):
    return CTRL_XL + CTRL_P * (slot + 0.5)


def ctrl_slots(f):
    return 4 if f.get("starter") == "SD" else 1


def ctrl_grid_col(slot):
    """page grid column (0..9, the EPLAN cross-reference column) of a control slot"""
    return max(0, min(9, int((ctrl_x(slot) - X0) // COLW)))


def page_plan(panel):
    """pages after the power circuits (WTT-0871 order): thermistor relays, transformer, SMPS, control circuit 230 V AC,
    PLC arrangement, PLC I/O cards, network"""
    d = panel.get("design") or {}
    out = []
    feeders = panel.get("feeders") or []
    import elec_vfd as ev
    therm = [f for f in feeders if f.get("thermistor") and not ev.thermistor_on_drive(f)]   # VFD motors: PTC into the drive
    for i in range(0, len(therm), 6):
        part = therm[i:i + 6]
        out.append(dict(kind="therm", part=part, note="THERMISTOR RELAYS " + ", ".join(f.get("tag") or f"M{f['no']}" for f in part)))
    out.append(dict(kind="trafo", note="-1T1 1KVA 415/230V, -F1 -F2 -F4 -F5, LAP, FAN, -K0 CONTROL ON"))
    plc = d.get("plc") or {}
    has_plc = bool(plc) and plc.get("role") != "none" and not d.get("error")
    if has_plc:
        out.append(dict(kind="plc_sup", note=f"-T1 SMPS {d['size']['smps']['amps']} A, 24 V DC load {d['size']['load_24v']} A"))
    cols, cur, used, cap = [], [], 0, CTRL_COLS - 2            # the first page carries the CONTROL ON circuit
    for f in feeders:
        if f.get("starter") in ("VFD", "SOFT"):              # run command goes to the drive - not on the 230 V control pages
            continue
        w = ctrl_slots(f)
        if used + w > cap and cur:
            cols.append(cur)
            cur, used, cap = [], 0, CTRL_COLS
        cur.append(f)
        used += w
    if cur or not cols:
        cols.append(cur)
    out += [dict(kind="ctrl", part=c, first=(i == 0), note=("CONTROL ON, " if i == 0 else "") + ", ".join(f.get("tag") or f"M{f['no']}" for f in c))
            for i, c in enumerate(cols)]
    if has_plc:
        out.append(dict(kind="plc_arr", note=f"{plc.get('family_name', '')} - {len(plc.get('cards') or [])} modules"))
        for c in plc.get("cards") or []:
            for io, sigs in (c.get("osigs") or {}).items():               # CPU on-board channels
                n = (c.get("onboard") or {}).get(io, 0)
                if n <= 0:                                                 # e.g. CPU 1214C has no on-board AO
                    continue
                for k in range(0, n, CH_PER_PAGE[io]):
                    out.append(dict(kind=io.lower(), card=c, io=io, chans=list(range(k, min(n, k + CH_PER_PAGE[io]))),
                                    sigs=sigs, note=f"-A{c['no']} {c['code']} ON-BOARD {io}"))
            if c["kind"] in CH_PER_PAGE:
                for k in range(0, c["ch"], CH_PER_PAGE[c["kind"]]):
                    out.append(dict(kind=c["kind"].lower(), card=c, io=c["kind"], chans=list(range(k, min(c["ch"], k + CH_PER_PAGE[c["kind"]]))),
                                    sigs=c["sigs"], note=f"-A{c['no']} {c['code']}"))
        out.append(dict(kind="comm", note=f"{plc.get('bus', '')}, Modbus RTU {len((d.get('comm') or {}).get('rtu') or [])}, "
                                          f"HART {len((d.get('comm') or {}).get('hart') or [])}"))
    return out                                          # the panel GA pages come first (ga_plan, after the cover)


# ------------------------------------------------------------------------------------------------ small symbols
def _no(c, x, yt, yb, tag=None, nums=("13", "14"), label_side="l", color="sym", xref=None):
    """normally open contact between yt (top) and yb, tag with its EPLAN cross-reference (/page.column) below it"""
    mid = (yt + yb) / 2
    c.ln(x, yt, x, mid + 2.6, color)
    c.ln(x, mid - 2.6, x, yb, color)
    c.ln(x, mid - 2.6, x - 2.0, mid + 2.4, "sym")
    if nums:
        c.tx(x + 0.8, mid + 2.2, nums[0], 1.05, "ml", "rating")
        c.tx(x + 0.8, mid - 2.2, nums[1], 1.05, "ml", "rating")
    if tag:
        lx, al = (x - 2.6, "mr") if label_side == "l" else (x + 3.0, "ml")
        c.tx(lx, mid + (0.9 if xref else 0.0), tag, 1.5, al, "tag", True)
        if xref:
            c.tx(lx, mid - 1.5, xref, 1.05, al, "xref")


def _nc_sym(c, x, mid):
    """IEC break contact as drawn in the WTT-0871 EPLAN set: the fixed contact ends in a short stub to the right, the
    blade rises from the lower terminal to the right and rests on that stub (user 2026-11-03: 'NC symbol to be fine tuned')"""
    c.ln(x, mid + 2.6, x + 1.9, mid + 2.6, "sym")
    c.ln(x, mid - 2.6, x + 1.9, mid + 3.3, "sym")


def _nc(c, x, yt, yb, tag=None, nums=("95", "96")):
    mid = (yt + yb) / 2
    c.ln(x, yt, x, mid + 2.6)
    c.ln(x, mid - 2.6, x, yb)
    _nc_sym(c, x, mid)
    c.tx(x - 0.8, mid + 2.2, nums[0], 1.05, "mr", "rating")
    c.tx(x - 0.8, mid - 2.2, nums[1], 1.05, "mr", "rating")
    if tag:
        c.tx(x - 3.0, mid, tag, 1.5, "mr", "tag", True)


def _coil(c, x, y, tag, sub=None, w=6.0, h=4.0):
    c.rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, "sym")
    c.tx(x + 0.8, y + h / 2 + 1.0, "A1", 1.0, "ml", "rating")
    c.tx(x + 0.8, y - h / 2 - 1.0, "A2", 1.0, "ml", "rating")
    c.tx(x - w / 2 - 1.0, y + 0.8, tag, 1.5, "mr", "tag", True)
    if sub:
        c.tx(x - w / 2 - 1.0, y - 1.5, sub, 1.1, "mr", "rating")


def _lamp(c, x, y, tag, colour, r=2.2):
    c.circle(x, y, r, "sym")
    k = r * 0.7
    c.ln(x - k, y - k, x + k, y + k, "sym")
    c.ln(x - k, y + k, x + k, y - k, "sym")
    c.tx(x + r + 0.8, y + 0.9, tag, 1.3, "ml", "tag", True)
    c.tx(x + r + 0.8, y - 1.3, colour, 1.0, "ml", "rating")


def _term(c, x, y, tag=None, no=None, color="sym"):
    c.circle(x, y, 0.75, color)
    if no is not None:
        c.tx(x + 1.1, y, str(no), 1.0, "ml", "rating")
    if tag:
        c.tx(x - 1.4, y, tag, 1.3, "mr", "tag", True)


def _rail(c, y, x0, x1, name, color):
    c.ln(x0, y, x1, y, color, 40)
    c.solid([(x1, y + 1.2), (x1, y - 1.2), (x1 + 3.2, y)], color)
    c.tx(x1 + 4.0, y, name, 1.7, "ml", color, True)
    c.tx(x0 - 1.5, y, name, 1.7, "mr", color, True)


def _vtext(c, x, ytop, lines, h=1.45, color="func", up=False):
    """function text rotated 90 deg, reading upwards, ending at ytop (EPLAN DI / AI pages: below the card) or, with
    up=True, starting at ytop and running upwards (DO / AO pages: above the card)"""
    for i, s in enumerate(lines):
        c.tx(x - 2.0 + i * 2.2, ytop, s, h, "ml" if up else "mr", color, rot=90)


def _split(s, n=26):
    words, lines, cur = str(s or "").split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines[:3]


# ------------------------------------------------------------------------------------------------ control circuit (230 V AC)
def _twins(feeders):
    """duty / standby pairs (LIFTING PUMP-I / -II, RO FEED PUMP-1 / -2) -> {no: twin no} for the mutual interlock"""
    base = {}
    for f in feeders:
        d = re.sub(r"[-\s]+(I|II|III|IV|V|VI|[0-9])$", "", str(f.get("desc") or "").strip().upper())
        base.setdefault(d, []).append(f["no"])
    out = {}
    for nos in base.values():
        if len(nos) == 2:
            out[nos[0]], out[nos[1]] = nos[1], nos[0]
    return out


def _rail_ctrl(c, y, xl, xr, label, lref, rref, lp, rp):
    S._arrow_l(c, xl, y, "sym", label, lref, lp)
    c.ln(xl, y, xr, y, "sym", 35)
    if rref:
        S._arrow_r(c, xr, y, "sym", label, rref, rp)
    else:
        c.ln(xr, y, xr + 2.0, y, "sym")


def _no_ctrl(c, x, yt, yb, tag, xref=None, nums=("11", "14")):
    """NO contact in the control ladder with its tag, cross-reference and terminal numbers"""
    mid = (yt + yb) / 2
    c.ln(x, yt, x, mid + 2.6, "sym")
    c.ln(x, mid - 2.6, x, yb, "sym")
    c.ln(x, mid - 2.6, x - 2.0, mid + 2.4, "sym")
    c.tx(x + 0.8, mid + 2.2, nums[0], 1.05, "ml", "rating")
    c.tx(x + 0.8, mid - 2.2, nums[1], 1.05, "ml", "rating")
    c.tx(x - 2.4, mid + 0.9, tag, 1.6, "mr", "tag", True)
    if xref:
        c.tx(x - 2.4, mid - 1.5, f"/{xref}", 1.05, "mr", "xref")


def _nc_ctrl(c, x, yt, yb, tag, xref=None, nums=("21", "22")):
    mid = (yt + yb) / 2
    c.ln(x, yt, x, mid + 2.6, "sym")
    c.ln(x, mid - 2.6, x, yb, "sym")
    _nc_sym(c, x, mid)
    c.tx(x + 2.6, mid + 2.4, nums[0], 1.05, "ml", "rating")
    c.tx(x + 0.8, mid - 2.2, nums[1], 1.05, "ml", "rating")
    c.tx(x - 2.4, mid + 0.9, tag, 1.6, "mr", "tag", True)
    if xref:
        c.tx(x - 2.4, mid - 1.5, f"/{xref}", 1.05, "mr", "xref")


def _coil_ctrl(c, x, y, tag, xref=None, w=7.0, h=4.6):
    c.rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, "sym")
    c.tx(x + w / 2 + 0.5, y + h / 2 + 0.9, "A1", 1.0, "ml", "rating")
    c.tx(x + w / 2 + 0.5, y - h / 2 - 1.0, "A2", 1.0, "ml", "rating")
    c.tx(x - w / 2 - 1.0, y + 0.9, tag, 1.7, "mr", "tag", True)
    if xref:
        c.tx(x - w / 2 - 1.0, y - 1.5, f"/{xref}", 1.05, "mr", "xref")


def _lamp_ctrl(c, x, y, tag, text, r=2.2):
    c.circle(x, y, r, "sym")
    k = r * 0.7
    c.ln(x - k, y - k, x + k, y + k, "sym")
    c.ln(x - k, y + k, x + k, y - k, "sym")
    c.tx(x + r + 0.6, y + r + 0.6, "x1", 0.95, "ml", "rating")
    c.tx(x + r + 0.6, y - r - 0.8, "x2", 0.95, "ml", "rating")
    c.tx(x - r - 0.8, y + 0.9, tag, 1.5, "mr", "tag", True)
    c.tx(x - r - 0.8, y - 1.4, text, 0.95, "mr", "rating")


def _pb(c, x, yt, yb, tag, text, nc=False, mushroom=False, sel=False):
    """push button (NO 3/4, NC 1/2, mushroom E-stop) or 2-position selector switch in the control ladder"""
    mid = (yt + yb) / 2
    if nc:
        _nc_ctrl(c, x, yt, yb, tag, None, ("1", "2"))
    else:
        _no_ctrl(c, x, yt, yb, tag, None, ("3", "4"))
    c.ln(x - 1.0, mid, x - 4.6, mid, "sym", dashed=True)
    if mushroom:
        c.arc(x - 5.4, mid, 1.4, 90, 270, "sym")
        c.ln(x - 5.4, mid - 1.4, x - 5.4, mid + 1.4, "sym")
    elif sel:
        c.ln(x - 4.6, mid - 1.2, x - 4.6, mid + 1.2, "sym")
        c.ln(x - 4.6, mid, x - 6.2, mid + 1.2, "sym")
    else:
        c.ln(x - 4.6, mid - 1.4, x - 4.6, mid + 1.4, "sym")
        c.ln(x - 5.6, mid - 1.4, x - 5.6, mid + 1.4, "sym")
    for i, s in enumerate(_split(text, 16)):
        c.tx(x - 7.0, mid - 3.0 - i * 2.0, s, 0.95, "mr", "rating")


def _xref_table(c, x, y, rows):
    """contact cross-reference table under a coil (EPLAN): '1 -/- 2 /5.1' per contact"""
    for i, (a, b, ref) in enumerate(rows):
        yy = y - i * 2.3
        c.tx(x - 3.0, yy, a, 0.9, "mr", "rating")
        c.ln(x - 2.2, yy - 0.4, x + 0.2, yy + 0.8, "sym")
        c.ln(x + 0.2, yy - 0.4, x + 2.2, yy - 0.4, "sym")
        c.tx(x + 3.0, yy, b, 0.9, "ml", "rating")
        if ref:
            c.tx(x + 6.2, yy, ref, 0.9, "ml", "xref")


def _control_on(c, goto):
    """CONTROL ON circuit (WTT-0871 page 11 left) on slots 0-1, aligned with the motor ladder rows: F2:2 -> -X5:6 ->
    -S0 E-stop -> -S4 push button / -K0 13-14 seal-in -> -K0 coil / -S4 lamp -> -X5:106 -> F2:4"""
    tr = goto.get("trafo")
    x, xs = ctrl_x(0), ctrl_x(1)
    S._arrow_l(c, CTRL_XL - 6.0, PH_Y, "sym", "F2:2", f"{tr}.8" if tr else None, tr)
    c.pl([(CTRL_XL - 6.0, PH_Y), (x, PH_Y), (x, 228.8)], color="sym")
    c.circle(x, 228.0, 0.8, "sym")
    c.tx(x - 1.6, 228.0, "-X5", 1.4, "mr", "tag", True)
    c.tx(x + 1.2, 228.0, "6", 1.0, "ml", "rating")
    c.ln(x, 227.2, x, 218.0, "sym")
    _pb(c, x, 218.0, 206.0, "-S0", "EMG PB", nc=True, mushroom=True)       # row of the SR run contacts
    c.ln(x, 206.0, x, 196.0, "sym")
    c.dot(x, 201.0, 0.45)
    c.pl([(x, 201.0), (xs, 201.0), (xs, 196.0)], color="sym")
    _pb(c, x, 196.0, 184.0, "-S4", "CONTROL ON PB GREEN")                # row of the interlocks
    _no_ctrl(c, xs, 196.0, 184.0, "K0", None, ("13", "14"))
    c.pl([(xs, 184.0), (xs, 178.0), (x, 178.0)], color="sym")
    c.dot(x, 178.0, 0.45)
    c.ln(x, 184.0, x, 157.3, "sym")
    c.dot(x, 170.0, 0.45)
    c.pl([(x, 170.0), (xs, 170.0), (xs, 157.2)], color="sym")
    _coil_ctrl(c, x, 155.0, "K0", f"{tr}.6" if tr else None)              # row of the motor coils
    _lamp_ctrl(c, xs, 155.0, "-S4", "INDICATION")
    c.pl([(xs, 152.8), (xs, 142.0), (x, 142.0)], color="sym")
    c.dot(x, 142.0, 0.45)
    c.ln(x, 152.7, x, 110.8, "sym")
    c.circle(x, 110.0, 0.8, "sym")
    c.tx(x - 1.6, 110.0, "-X5", 1.4, "mr", "tag", True)
    c.tx(x + 1.2, 110.0, "106", 1.0, "ml", "rating")
    c.pl([(x, 109.2), (x, NE_Y), (CTRL_XL - 6.0, NE_Y)], color="sym")
    S._arrow_l(c, CTRL_XL - 6.0, NE_Y, "sym", "F2:4", f"{tr}.8" if tr else None, tr)
    c.tx((x + xs) / 2, 84.0, "CONTROL ON", 1.45, "mc", "func", True)
    _xref_table(c, x, 66.0, [("1", "2", f"/{tr}.6" if tr else ""), ("3", "4", ""), ("5", "6", ""), ("13", "14", "/11.2"),
                             ("53", "54", "/PLC DI")])


def draw_ctrl(c, p, panel, goto):
    """CONTROL CIRCUIT 230VAC page: 230V Ph K0 / Ne K0 rails, one column per motor (WTT-0871 pages 11-12.1)"""
    feeders, first, no = p["part"], p.get("first"), p["no"]
    d = panel.get("design") or {}
    pages = goto.get("ctrl_pages") or []
    i_pg = pages.index(no) if no in pages else 0
    prev_pg = pages[i_pg - 1] if i_pg > 0 else goto.get("trafo")
    next_pg = pages[i_pg + 1] if i_pg + 1 < len(pages) else None
    xl = ctrl_x(2) - CTRL_P / 2 if first else CTRL_XL
    xr = CTRL_XR
    _rail_ctrl(c, PH_Y, xl, xr, "230V Ph K0", f"{prev_pg}.{6 if first else 9}" if prev_pg else None, f"{next_pg}.0" if next_pg else None, prev_pg, next_pg)
    _rail_ctrl(c, NE_Y, xl, xr, "230V Ne K0", f"{prev_pg}.{6 if first else 9}" if prev_pg else None, f"{next_pg}.0" if next_pg else None, prev_pg, next_pg)
    c.tx(xl - 2.0, (PH_Y + NE_Y) / 2, "230VAC CONTROL ON", 1.6, "mc", "func", rot=90)
    twins = _twins(panel.get("feeders") or [])
    ctrl_of, ctrl_col = goto.get("ctrl_of", {}), goto.get("ctrl_col", {})
    pw_of, pw_col = goto.get("motor_of", {}), goto.get("pw_col", {})
    if first:
        _control_on(c, goto)
    col = 2 if first else 0
    for f in feeders:
        span = ctrl_slots(f)
        x0 = ctrl_x(col) - CTRL_P / 2
        xc = ctrl_x(col)
        n, st = f["no"], f.get("starter")
        pw = pw_of.get(n)
        pref = f"{pw}.{pw_col.get(n, 0)}" if pw else None
        do_pg = goto.get("do_of_feeder", {}).get(n)
        do_ref = f"{do_pg}.{goto.get('do_col', {}).get(n, 0)}" if do_pg else None
        di = goto.get("di_of", {}).get(n)
        tw = twins.get(n)
        tref = f"{ctrl_of.get(tw)}.{ctrl_col.get(tw, 0)}" if tw and ctrl_of.get(tw) else None
        if st in ("VFD", "SOFT"):
            import elec_vfd as ev                                   # run terminals of the drive make (Yaskawa SC/S1, Danfoss 12/18 ..)
            t_com, t_in = (ev.term(panel.get("vfd_make"), "run", 0), ev.term(panel.get("vfd_make"), "run", 1)) if st == "VFD" else ("COM", "RUN")
            c.circle(xc, 206.0, 0.8, "sym")
            c.tx(xc, 209.0, f"-U{n} {t_com}", 1.05, "mc", "rating")
            c.ln(xc, 205.2, xc, 196.0, "sym")
            _no_ctrl(c, xc, 196.0, 184.0, f"SR{n}", do_ref)
            c.ln(xc, 184.0, xc, 162.8, "sym")
            c.circle(xc, 162.0, 0.8, "sym")
            c.tx(xc, 159.0, f"-U{n} {t_in}", 1.05, "mc", "rating")
            c.tx(xc, 154.0, "RUN COMMAND", 0.95, "mc", "rating")
            c.tx(xc, 151.6, "(DRY CONTACT)", 0.95, "mc", "rating")
            c.link(xc - 8.0, 150.0, xc + 8.0, 210.0, pw)
            rows = [("11", "14", f"/{pref}" if pref else "")]
        elif f.get("local_sel"):
            c.dot(xc, PH_Y, 0.5)
            c.ln(xc, PH_Y, xc, 218.0, "sym")
            _pb(c, xc, 218.0, 206.0, f"-S{n + 4}", "SELECTOR SWITCH 2P 230VAC", sel=True)
            c.ln(xc, 206.0, xc, 196.0, "sym")
            _no_ctrl(c, xc, 196.0, 184.0, f"Q{n}", pref, ("43", "44"))
            c.ln(xc, 184.0, xc, 158.0, "sym")
            c.dot(xc, 168.0, 0.45)
            c.pl([(xc, 168.0), (xc + 12.0, 168.0), (xc + 12.0, 157.2)], color="sym")
            _coil_ctrl(c, xc, 155.0, f"K{n}", pref)
            _lamp_ctrl(c, xc + 12.0, 155.0, f"-S{n + 4}", "INDICATION")
            c.pl([(xc + 12.0, 152.8), (xc + 12.0, 142.0), (xc, 142.0)], color="sym")
            c.ln(xc, 152.7, xc, NE_Y, "sym")
            c.dot(xc, 142.0, 0.45)
            c.dot(xc, NE_Y, 0.5)
            rows = [("1", "2", f"/{pref}" if pref else ""), ("3", "4", ""), ("5", "6", ""), ("13", "14", f"/{di[0]}.{di[1]}" if di else "")]
        elif st == "SD":
            xa, xb, xs_, xd = (ctrl_x(col + k) for k in range(4))       # KnM, KTn, KnS, KnD one slot each
            for x in (xa, xb, xs_, xd):
                c.dot(x, PH_Y, 0.5)
                c.ln(x, PH_Y, x, 218.0, "sym")
                c.ln(x, 152.7, x, NE_Y, "sym")
                c.dot(x, NE_Y, 0.5)
            _no_ctrl(c, xa, 218.0, 206.0, f"SR{n}", do_ref)
            y = 206.0
            if tw:
                c.ln(xa, 206.0, xa, 196.0, "sym")
                _nc_ctrl(c, xa, 196.0, 184.0, f"K{tw}M", tref)
                y = 184.0
            c.ln(xa, y, xa, 157.3, "sym")
            _coil_ctrl(c, xa, 155.0, f"K{n}M", pref)
            _no_ctrl(c, xb, 218.0, 206.0, f"K{n}M", None, ("13", "14"))
            c.ln(xb, 206.0, xb, 157.3, "sym")
            _coil_ctrl(c, xb, 155.0, f"KT{n}", None)
            c.tx(xb, 150.4, "TIMER", 0.85, "mc", "rating")
            _no_ctrl(c, xs_, 218.0, 206.0, f"K{n}M", None, ("23", "24"))
            c.ln(xs_, 206.0, xs_, 196.0, "sym")
            _nc_ctrl(c, xs_, 196.0, 184.0, f"KT{n}", None, ("15", "16"))
            c.ln(xs_, 184.0, xs_, 176.0, "sym")
            _nc_ctrl(c, xs_, 176.0, 164.0, f"K{n}D", None)
            c.ln(xs_, 164.0, xs_, 157.3, "sym")
            _coil_ctrl(c, xs_, 155.0, f"K{n}S", pref)
            _no_ctrl(c, xd, 218.0, 206.0, f"K{n}M", None, ("33", "34"))
            c.ln(xd, 206.0, xd, 196.0, "sym")
            _no_ctrl(c, xd, 196.0, 184.0, f"KT{n}", None, ("18", "16"))
            c.ln(xd, 184.0, xd, 176.0, "sym")
            _nc_ctrl(c, xd, 176.0, 164.0, f"K{n}S", None)
            c.ln(xd, 164.0, xd, 157.3, "sym")
            _coil_ctrl(c, xd, 155.0, f"K{n}D", pref)
            xc = (xa + xd) / 2
            rows = [("1", "2", f"/{pref}" if pref else ""), ("3", "4", ""), ("5", "6", ""), ("13", "14", "/11.2"),
                    ("23", "24", "/11.4"), ("33", "34", "/11.5")]
        else:
            c.dot(xc, PH_Y, 0.5)
            c.ln(xc, PH_Y, xc, 218.0, "sym")
            _no_ctrl(c, xc, 218.0, 206.0, f"SR{n}", do_ref)
            y = 206.0
            if tw:
                c.ln(xc, 206.0, xc, 196.0, "sym")
                _nc_ctrl(c, xc, 196.0, 184.0, f"K{tw}", tref)
                y = 184.0
            c.ln(xc, y, xc, 157.3, "sym")
            _coil_ctrl(c, xc, 155.0, f"K{n}", pref)
            c.ln(xc, 152.7, xc, NE_Y, "sym")
            c.dot(xc, NE_Y, 0.5)
            rows = [("1", "2", f"/{pref}" if pref else ""), ("3", "4", ""), ("5", "6", ""),
                    ("13", "14", f"/{di[0]}.{di[1]}" if di else ""), ("21", "22", f"/{tref}" if tref else "")]
        for i, s in enumerate(_split(f"{f.get('desc') or ''} ON", 22 * min(span, 2))):
            c.tx(xc, 84.0 - i * 2.6, s, 1.45, "mc", "func", i == 0)
        _xref_table(c, xc, 66.0, rows)
        c.link(x0 + 2, 48.0, x0 + CTRL_P * span - 2, 90.0, pw)
        col += span
    if not next_pg and col < CTRL_COLS:                          # hooter on the last page (WTT-0871 -SR12 / -H11)
        xc = ctrl_x(col)
        c.dot(xc, PH_Y, 0.5)
        c.ln(xc, PH_Y, xc, 218.0, "sym")
        _no_ctrl(c, xc, 218.0, 206.0, "SRH", None)
        c.ln(xc, 206.0, xc, 157.4, "sym")
        _lamp_ctrl(c, xc, 155.0, "-H11", "HOOTER")
        c.ln(xc, 152.8, xc, NE_Y, "sym")
        c.dot(xc, NE_Y, 0.5)
        c.tx(xc, 84.0, "HOOTER", 1.45, "mc", "func", True)


# ------------------------------------------------------------------------------------------------ thermistor relays
def draw_therm(c, p, panel, goto):
    """CONTROL CIRCUIT - MOTORS (WTT-0871 page 8): PTC thermistor of every submersible pump on -X2 into a thermistor
    relay -R2n (230 V AC), its 11/14 contact -> PLC HEALTHY"""
    feeders = p["part"]
    tr = goto.get("trafo")
    xl, xr = X0 + 16.0, X1 - 34.0
    _rail_ctrl(c, 236.0, xl, xr, "F2:2", f"{tr}.8" if tr else None, None, tr, None)
    _rail_ctrl(c, 100.0, xl, xr, "F2:4", f"{tr}.8" if tr else None, None, tr, None)
    c.tx(xl - 2.0, 168.0, "230VAC", 1.6, "mc", "func", rot=90)
    pitch = (xr - xl - 10.0) / 6.0
    for i, f in enumerate(feeders):
        n = f["no"]
        xc = xl + 12.0 + pitch * i + pitch / 2.0
        # motor thermistor (field) -> -X2
        c.circle(xc, 212.0, 5.0, "sym")
        c.tx(xc, 213.2, "M", 2.2, "mc", "sym")
        c.tx(xc, 209.6, "3~", 1.4, "mc", "sym")
        c.tx(xc + 6.0, 215.0, "170°C", 1.0, "ml", "rating")
        c.tx(xc + 6.0, 212.6, "150°C", 1.0, "ml", "rating")
        for j, (dx, t) in enumerate(((-4.0, "T1"), (0.0, "T2"), (4.0, "T3"))):
            c.ln(xc + dx, 207.0 if dx else 207.0, xc + dx, 196.0, "sym")
            c.tx(xc + dx + 0.6, 203.0, t, 0.9, "ml", "rating")
            c.circle(xc + dx, 195.0, 0.8, "sym")
            c.tx(xc + dx, 192.0, str(3 * i + j + 1), 0.95, "mc", "rating")
        c.tx(xc - 7.0, 195.0, "-X2", 1.4, "mr", "tag", True)
        c.tx(xc, 188.0, f"-W{n:02d}T {f.get('therm_cable') or '3G0.5'} mm²", 0.95, "mc", "rating")
        for dx in (-4.0, 0.0, 4.0):                                     # core colours as on every WTT-0871 cable marker
            c.tx(xc + dx + 0.5, 185.6, "BK", 0.75, "ml", "rating")
        # relay
        c.rect(xc - 9.0, 150.0, xc + 9.0, 180.0, "sym", 30)
        c.tx(xc - 10.0, 178.0, f"-R2{n}", 1.7, "mr", "tag", True)
        c.tx(xc - 10.0, 175.0, "THERMISTOR", 0.95, "mr", "rating")
        c.tx(xc - 10.0, 173.0, "RELAY", 0.95, "mr", "rating")
        for dx, t in ((-4.0, "T1"), (0.0, "T2"), (4.0, "T3")):
            c.ln(xc + dx, 194.2, xc + dx, 180.0, "sym")
            c.tx(xc + dx, 177.6, t, 0.9, "mc", "rating")
        c.ln(xc - 7.0, 236.0, xc - 7.0, 180.0, "sym")
        c.dot(xc - 7.0, 236.0, 0.5)
        c.tx(xc - 7.0, 177.6, "A1", 0.9, "mc", "rating")
        c.ln(xc - 7.0, 150.0, xc - 7.0, 100.0, "sym")
        c.dot(xc - 7.0, 100.0, 0.5)
        c.tx(xc - 7.0, 152.4, "A2", 0.9, "mc", "rating")
        c.tx(xc + 2.0, 152.4, "11", 0.9, "mc", "rating")
        c.tx(xc + 7.0, 152.4, "14", 0.9, "mc", "rating")
        c.ln(xc + 2.0, 150.0, xc + 2.0, 140.0, "sym")
        c.ln(xc + 7.0, 150.0, xc + 7.0, 140.0, "sym")
        di = goto.get("di_of", {}).get(n)
        c.tx(xc + 4.5, 136.0, f"/{di[0]}.{di[1]}" if di else "PLC DI", 1.0, "mc", "xref")
        c.tx(xc + 4.5, 132.6, "HEALTHY", 0.95, "mc", "rating")
        if di:
            c.link(xc - 2.0, 128.0, xc + 11.0, 150.0, di[0])
        for k, s in enumerate(_split(f.get("desc") or "", 20)):
            c.tx(xc, 84.0 - k * 2.6, s, 1.45, "mc", "func", k == 0)
        c.tx(xc, 74.0, f"TAG- {f.get('tag') or '-'}", 1.3, "mc", "func")
        c.link(xc - pitch / 2, 70.0, xc + pitch / 2, 90.0, goto.get("motor_of", {}).get(n))


# ------------------------------------------------------------------------------------------------ transformer
def draw_trafo(c, panel, goto):
    """TRANSFORMER page (WTT-0871 page 9): R / Y -> -F1 6A -> -1T1 1 kVA -> -F2 6A -> -X5:1/101 -> 230 V rails F2:2 /
    F2:4 (-> SMPS / control pages); loads: -F4 -> LAP socket, -E1 ventilation fan, -K0 CONTROL ON contactor ->
    230V Ph K0 / Ne K0, -F5 2A -> panel lamp"""
    inc_p, earth = goto.get("inc"), goto.get("earth")
    nxt = goto.get("plc_sup") or (goto.get("ctrl_pages") or [None])[0]
    ctrl1 = (goto.get("ctrl_pages") or [None])[0]
    xr_, xy_ = 150.0, 164.0
    S._arrow_l(c, 60.0, 258.0, "R", "R", f"{inc_p}.8" if inc_p else None, inc_p)
    S._arrow_l(c, 60.0, 252.0, "Y", "Y", f"{inc_p}.8" if inc_p else None, inc_p)
    c.pl([(60.0, 258.0), (xr_, 258.0), (xr_, 244.0)], color="R")
    c.pl([(60.0, 252.0), (xy_, 252.0), (xy_, 244.0)], color="Y")
    S._switch(c, [xr_, xy_], ["R", "Y"], 244.0, 234.0, "F", "-F1", "6A")
    c.ln(xr_, 234.0, xr_, 226.0, "R")
    c.ln(xy_, 234.0, xy_, 226.0, "Y")
    # transformer: primary / secondary coils
    for x, k in ((xr_, "R"), (xy_, "Y")):
        for j in range(3):
            c.arc(x, 222.0 - j * 2.6, 1.3, 90, 270, k)
        c.ln(x, 226.0, x, 223.3, k)
        for j in range(3):
            c.arc(x, 210.0 - j * 2.6, 1.3, 90, 270, "sym")
        c.ln(x, 204.7, x, 198.0, "sym")
    c.ln(xr_ - 4.0, 216.0, xy_ + 4.0, 216.0, "sym")
    c.ln(xr_ - 4.0, 215.0, xy_ + 4.0, 215.0, "sym")
    c.tx(xr_ - 6.0, 218.0, "-1T1", 2.0, "mr", "tag", True)
    c.tx(xr_ - 6.0, 215.0, "1KVA", 1.4, "mr", "rating")
    c.tx(xr_ - 6.0, 212.4, "415/230V", 1.2, "mr", "rating")
    c.tx(xr_ + 1.0, 224.8, "1", 0.9, "ml", "rating")
    c.tx(xy_ + 1.0, 224.8, "2", 0.9, "ml", "rating")
    c.tx(xr_ + 1.0, 200.0, "3", 0.9, "ml", "rating")
    c.tx(xy_ + 1.0, 200.0, "4", 0.9, "ml", "rating")
    c.pl([(xy_ + 4.0, 216.0), (xy_ + 10.0, 216.0), (xy_ + 10.0, 206.0), (190.0, 206.0)], color="PE")
    S._arrow_r(c, 190.0, 206.0, "PE", "PE2", f"{earth}.6" if earth else None, earth)
    S._switch(c, [xr_, xy_], ["sym", "sym"], 198.0, 188.0, "F", "-F2", "6A")
    for x, no in ((xr_, "1"), (xy_, "101")):
        c.ln(x, 188.0, x, 176.8, "sym")
        c.circle(x, 176.0, 0.8, "sym")
        c.tx(x + 1.2, 176.0, no, 1.0, "ml", "rating")
    c.tx(xr_ - 2.0, 176.0, "-X5", 1.6, "mr", "tag", True)
    # 230 V rails
    yph, yne, ype = 164.0, 159.0, 154.0
    xl, xr = 90.0, 372.0
    c.pl([(xr_, 175.2), (xr_, yph)], color="sym")
    c.pl([(xy_, 175.2), (xy_, yne)], color="sym")
    for y, lab, key in ((yph, "F2:2", "sym"), (yne, "F2:4", "sym")):
        S._arrow_l(c, xl, y, key, lab, None, None)
        c.ln(xl, y, xr, y, key, 35)
        S._arrow_r(c, xr, y, key, lab, f"{nxt}.0" if nxt else None, nxt)
    c.tx(xl - 24.0, (yph + yne) / 2, "230VAC", 1.7, "mc", "func")
    S._arrow_l(c, xl, ype, "PE", "PE3", f"{earth}.6" if earth else None, earth)
    # PE3 bus: drawn after the loads, closed at the LAST PE connection point (user 16-11-2026: "PE3 to be closed at last
    # connection point" - it ran on to x 300 past the fan)
    pe_taps = []
    c.tx(xr + 12.0, (yph + yne) / 2 - 6.0, "230VAC", 1.7, "ml", "func")
    # loads
    def drop(xa, xb, no_a, no_b, pe=None, pe_no=None):
        if pe:
            pe_taps.append(pe)
        c.dot(xa, yph, 0.5)
        c.dot(xb, yne, 0.5)
        c.ln(xa, yph, xa, 138.8, "sym")
        c.ln(xb, yne, xb, 138.8, "sym")
        c.circle(xa, 138.0, 0.8, "sym")
        c.circle(xb, 138.0, 0.8, "sym")
        c.tx(xa + 1.2, 138.0, no_a, 1.0, "ml", "rating")
        c.tx(xb + 1.2, 138.0, no_b, 1.0, "ml", "rating")
        c.tx(xa - 2.0, 138.0, "-X5", 1.4, "mr", "tag", True)
        if pe:
            c.ln(pe, ype, pe, 138.8, "PE")
            c.circle(pe, 138.0, 0.8, "PE")
            c.tx(pe + 1.2, 138.0, pe_no, 1.0, "ml", "rating")
    # LAP socket
    drop(120.0, 130.0, "2", "102", 140.0, "PE2")
    c.ln(120.0, 137.2, 120.0, 128.0, "sym")                        # -X5:2 / 102 -> -F4 (was left open)
    c.ln(130.0, 137.2, 130.0, 128.0, "sym")
    S._switch(c, [120.0, 130.0], ["sym", "sym"], 128.0, 118.0, "F", "-F4", "6A")
    for x, k in ((120.0, "sym"), (130.0, "sym"), (140.0, "PE")):
        c.ln(x, 118.0 if x != 140.0 else 137.2, x, 104.0, k)
    c.rect(112.0, 96.0, 148.0, 104.0, "sym")
    for x, t in ((120.0, "L"), (130.0, "N"), (140.0, "PE")):
        c.dot(x, 100.0, 0.9)
        c.tx(x + 1.2, 100.0, t, 1.0, "ml", "rating")
    c.tx(110.0, 100.0, "LAP", 1.6, "mr", "tag", True)
    c.tx(130.0, 90.0, "LAMP / SOCKET", 1.3, "mc", "func")
    # ventilation fan
    drop(180.0, 190.0, "3", "103", 200.0, "PE3")
    c.ln(180.0, 137.2, 180.0, 114.0, "sym")
    c.ln(190.0, 137.2, 190.0, 114.0, "sym")
    c.pl([(180.0, 114.0), (181.5, 110.0)], color="sym")
    c.pl([(190.0, 114.0), (188.5, 110.0)], color="sym")
    c.circle(185.0, 106.0, 5.0, "sym")
    c.tx(185.0, 107.0, "M", 2.0, "mc", "sym")
    c.tx(185.0, 103.6, "1~", 1.3, "mc", "sym")
    c.pl([(200.0, 137.2), (200.0, 106.0), (190.0, 106.0)], color="PE")
    c.tx(178.0, 106.0, "-E1", 1.6, "mr", "tag", True)
    c.circle(185.0, 93.0, 3.6, "sym")
    for a in (0, 120, 240):
        c.arc(185.0, 93.0, 3.2, a, a + 90, "sym")
    c.ln(185.0, 101.0, 185.0, 96.6, "sym")
    c.tx(185.0, 86.0, "AIR VENTILATION FAN", 1.3, "mc", "func")
    # K0 CONTROL ON contactor -> rails of the control pages
    drop(240.0, 250.0, "4", "104")
    S._switch(c, [240.0, 250.0, 260.0], ["sym", "sym", "sym"], 128.0, 118.0, "K", "K0", "9A")
    c.ln(240.0, 137.2, 240.0, 128.0, "sym")
    c.ln(250.0, 137.2, 250.0, 128.0, "sym")
    c.tx(226.0, 131.0, f"/{ctrl1}.0" if ctrl1 else "", 1.05, "mr", "xref")
    c.pl([(240.0, 118.0), (240.0, 108.0), (300.0, 108.0)], color="sym")
    c.pl([(250.0, 118.0), (250.0, 102.0), (300.0, 102.0)], color="sym")
    S._arrow_r(c, 300.0, 108.0, "sym", "230V Ph K0", f"{ctrl1}.0" if ctrl1 else None, ctrl1)
    S._arrow_r(c, 300.0, 102.0, "sym", "230V Ne K0", f"{ctrl1}.0" if ctrl1 else None, ctrl1)
    c.tx(245.0, 90.0, "CONTROL ON", 1.3, "mc", "func")
    # panel lamp
    drop(340.0, 350.0, "7", "107")
    c.ln(340.0, 137.2, 340.0, 128.0, "sym")                        # -X5:7 / 107 -> -F5 (was left open)
    c.ln(350.0, 137.2, 350.0, 128.0, "sym")
    S._switch(c, [340.0, 350.0], ["sym", "sym"], 128.0, 118.0, "F", "-F5", "2A")
    c.ln(340.0, 118.0, 340.0, 108.0, "sym")
    c.rect(338.0, 96.0, 342.0, 108.0, "sym")
    c.ln(338.0, 108.0, 342.0, 96.0, "sym")
    c.ln(338.0, 96.0, 342.0, 108.0, "sym")
    c.tx(336.0, 102.0, "-LAMP", 1.5, "mr", "tag", True)
    c.pl([(350.0, 118.0), (350.0, 92.0), (340.0, 92.0), (340.0, 96.0)], color="sym")
    c.tx(345.0, 86.0, "PANEL LAMP / METER 230V", 1.2, "mc", "func")
    c.link(330.0, 84.0, 372.0, 140.0, inc_p)
    # PE3 bus from its arrow to the last tap (corner there, junction dots only on the taps before it)
    if pe_taps:
        last = max(pe_taps)
        c.ln(xl, ype, last, ype, "PE")
        for x in pe_taps:
            if x != last:
                c.dot(x, ype, 0.5, "PE")


# ------------------------------------------------------------------------------------------------ PLC arrangement
# module front views as on the WTT-0871 EPLAN 'PLC ARRANGEMENT' page (user 2026-11-04 'io card ga and design should be
# same like eplan'): head unit with the make, the family name, the rotated module name, the bus ports and the 24 V plug;
# every I/O module with its type header, DIAG / channel / PWR LEDs, label window, order code, PLC address range and the
# push-in terminal block (1..16, L+ / M)
HEAD_W, MOD_W, ARR_H = 33.0, 14.0, 112.0
HEAD_TXT = {"siemens": ("SIMATIC", "S7-1200"), "s7-1215": ("SIMATIC", "S7-1200"), "s7-1500": ("SIMATIC", "ET 200SP"),
            "beckhoff": ("EtherCAT", "BECKHOFF"), "inovance": ("Easy", "INOVANCE")}
MOD_CLASS = {"siemens": "SM", "s7-1215": "SM", "s7-1500": "ST", "beckhoff": "EL", "inovance": "GL20"}
MOD_HDR = {"DI": "DI", "DO": "DQ", "AI": "AI", "AO": "AQ", "COMM": "CM", "PM": "AI", "FEED": "PS", "END": "SRV"}


def _led(c, x, y, s=0.9):
    c.rect(x, y, x + s, y + s, "rating")


def _mod_head(c, cd, x, w, y0, y1, fam, brand, bus, ip):
    """CPU / coupler front view (WTT-0871: SIEMENS logo, SIMATIC ET 200SP, IM 155-6 PN BA rotated, P1R / P2R, X80 24VDC)"""
    c.rect(x, y0, x + w, y1, "sym", 30)
    c.ln(x, y1 - 2.5, x + w, y1 - 2.5, "rating")
    for i in range(4):
        _led(c, x + w * 0.4 + i * 1.6, y1 - 2.0, 0.7)
    c.rect(x + 2.0, y1 - 10.5, x + 15.0, y1 - 5.0, "sym", 30)
    c.fit(x + 8.5, y1 - 7.8, brand or cd["code"], 2.0, 12.0, "mc", "text", True)
    for i, nm in enumerate(("RN", "ER", "MT")):
        _led(c, x + 16.0 + i * 2.6, y1 - 7.6, 0.8)
        c.tx(x + 16.4 + i * 2.6, y1 - 9.0, nm, 0.6, "mc", "rating")
    c.rect(x + w - 15.0, y1 - 52.0, x + w - 7.0, y1 - 13.0, "sym")                  # tall label window
    c.tx(x + w - 4.5, y1 - 32.0, cd["code"], 2.0, "mc", "text", rot=90)
    l1, l2 = HEAD_TXT.get(fam, (brand, ""))
    c.fit(x + 1.5, y1 - 57.0, l1, 2.2, 14.0, "ml", "text")
    c.fit(x + 1.5, y1 - 60.5, l2, 2.2, 14.0, "ml", "text")
    for i, nm in enumerate(("LK1", "LK2")):
        _led(c, x + 16.6, y1 - 55.5 - i * 2.0, 0.8)
        c.tx(x + 17.8, y1 - 55.1 - i * 2.0, nm, 0.6, "ml", "rating")
    for i, nm in enumerate(("P1R", "P2R")):
        c.rect(x + w - 11.0, y1 - 58.5 - i * 5.0, x + w - 5.5, y1 - 54.0 - i * 5.0, "sym")
        c.tx(x + w - 5.0, y1 - 56.3 - i * 5.0, nm, 0.7, "ml", "rating")
    c.rect(x + 1.5, y1 - 71.0, x + 11.0, y1 - 63.0, "sym")                          # display / blank window
    _led(c, x + 12.5, y1 - 69.0, 0.8)
    c.tx(x + 13.6, y1 - 68.6, "PWR", 0.6, "ml", "rating")
    c.tx(x + w - 8.0, y1 - 65.5, "X1", 0.6, "mc", "rating")
    c.tx(x + w - 8.0, y1 - 66.7, bus, 0.6, "mc", "rating")
    c.fit(x + w - 1.0, y1 - 70.5, cd["erp"] if len(cd["erp"]) <= 28 else cd["code"], 0.8, w - 14.0, "mr", "rating")
    c.ln(x, y1 - 72.0, x + w, y1 - 72.0, "sym")
    c.rect(x + 13.0, y1 - 80.0, x + 28.0, y1 - 74.0, "sym")
    c.tx(x + 20.5, y1 - 76.0, "X1", 0.7, "mc", "rating")
    c.tx(x + 20.5, y1 - 78.0, f"{bus} P1R", 0.7, "mc", "rating")
    c.rect(x + 15.0, y1 - 86.0, x + 28.0, y1 - 81.0, "sym")                         # RJ45 sockets
    c.rect(x + 15.0, y1 - 98.0, x + 28.0, y1 - 93.0, "sym")
    c.rect(x + 13.0, y1 - 105.0, x + 28.0, y1 - 99.0, "sym")
    c.tx(x + 20.5, y1 - 101.0, "P2R", 0.7, "mc", "rating")
    c.tx(x + 20.5, y1 - 103.0, f"{bus} X1", 0.7, "mc", "rating")
    c.ln(x, y1 - 88.0, x + 12.0, y1 - 88.0, "sym")
    c.tx(x + 6.0, y1 - 90.5, "X80", 0.7, "mc", "rating")
    c.tx(x + 6.0, y1 - 92.0, "24VDC", 0.7, "mc", "rating")
    c.rect(x + 2.5, y0 + 1.5, x + 10.5, y0 + 17.0, "sym")                           # 24 V plug
    for i, (nm, side) in enumerate((("1L+", "l"), ("1M", "r"), ("2L+", "l"), ("2M", "r"))):
        cx, cy = x + (4.8 if side == "l" else 8.2), y0 + 13.5 - (i // 2) * 8.0
        c.circle(cx, cy, 1.4, "sym")
        c.circle(cx, cy, 0.5, "sym")
        c.tx(x + (1.8 if side == "l" else 11.2), cy - 2.2, nm, 0.6, "mr" if side == "l" else "ml", "rating")
    c.tx(x + 22.0, y0 + 5.5, "MAC ADDRESS", 0.9, "mc", "rating")
    c.rect(x + 13.0, y0 + 1.5, x + w - 1.5, y0 + 3.5, "sym")
    if ip:
        c.tx(x + 1.0, y0 - 7.0, ip, 2.6, "ml", "text")
    rng = cd.get("addr_range")
    if rng:                                                                          # compact CPU with on-board I/O
        c.fit(x + 1.0, y0 - 11.0, rng, 1.1, w + 20.0, "ml", "xref")


def _mod_io(c, cd, x, w, y0, y1, cls, addr_rng):
    """I/O module front view (WTT-0871: 'DI 8x24VDC ST', DIAG, label window, .0-.7 LEDs, PWR, order code, terminals)"""
    c.rect(x, y0, x + w, y1, "sym", 30)
    c.ln(x, y1 - 2.5, x + w, y1 - 2.5, "rating")
    for i in range(3):
        _led(c, x + 1.0 + i * (w - 3.0) / 2, y1 - 2.0, 0.7)
    kind, ch = cd["kind"], cd["ch"]
    hdr = MOD_HDR.get(kind, kind)
    sub = {"DI": f"{ch}x24VDC", "DO": f"{ch}x24VDC/0,5A", "AI": f"{ch}xI 2-/4-wire", "AO": f"{ch}xI 4-20mA",
           "COMM": "RS485 PtP", "PM": "ENERGY METER", "FEED": "24VDC FEED", "END": "SERVER"}.get(kind, "")
    c.tx(x + 0.8, y1 - 5.0, hdr, 1.2, "ml", "text")
    c.tx(x + w - 0.8, y1 - 5.0, cls, 1.2, "mr", "text")
    c.fit(x + 0.8, y1 - 7.0, sub, 0.9, w - 1.6, "ml", "text")
    _led(c, x + 0.8, y1 - 9.2, 0.8)
    c.tx(x + 0.8, y1 - 11.5, "DIAG", 0.8, "ml", "rating")
    c.rect(x + 1.2, y1 - 48.0, x + w - 1.2, y1 - 13.0, "sym")                       # label window
    c.ln(x + 1.2, y1 - 15.5, x + w - 1.2, y1 - 15.5, "rating")
    if kind in ("DI", "DO", "AI", "AO"):
        step = 3.6 if kind in ("DI", "DO") else 5.0
        for i in range(min(ch, 16)):
            r, col = i // 2, i % 2
            _led(c, x + 0.8 + col * step, y1 - 51.5 - r * 1.7, 0.8)
            c.tx(x + 1.9 + col * step, y1 - 51.1 - r * 1.7, f".{i}" if kind in ("DI", "DO") else f"{hdr}{i}", 0.6, "ml", "rating")
        if ch <= 8:
            c.rect(x + w - 4.5, y1 - 56.0, x + w - 1.0, y1 - 51.5, "sym")
    _led(c, x + 0.8, y1 - 68.0, 0.8)
    c.tx(x + 1.9, y1 - 67.6, "PWR", 0.7, "ml", "rating")
    c.fit(x + w / 2, y1 - 71.0, cd["erp"] if len(cd["erp"]) <= 28 else cd["code"], 0.75, w - 1.2, "mc", "rating")
    if addr_rng:
        c.fit(x + w / 2, y1 - 73.5, addr_rng, 0.9, w - 1.0, "mc", "xref")
    c.ln(x, y1 - 75.5, x + w, y1 - 75.5, "sym")
    yb0, yb1 = y0 + 1.5, y1 - 77.0                                                   # push-in terminal block
    nrow = 9
    pr = (yb1 - yb0) / nrow
    for r in range(nrow):
        cy = yb1 - pr * (r + 0.62)
        for col in (0, 1):
            cx = x + w * (0.36 if col == 0 else 0.64)
            c.circle(cx, cy, min(1.25, pr * 0.36), "sym")
            c.rect(cx - 0.6, cy + pr * 0.38, cx + 0.6, cy + pr * 0.38 + 0.9, "rating")
            lab = ("L+" if col == 0 else "M") if r == nrow - 1 else str(2 * r + 1 + col)
            c.tx(x + (0.4 if col == 0 else w - 0.4), cy, lab, 0.55, "ml" if col == 0 else "mr", "rating")


def draw_plc_arr(c, panel):
    import elec_plc as ep
    d = panel["design"]
    plc = d["plc"]
    cards = plc["cards"]
    fam = plc.get("family") or ""
    brand = ep.MAKE_OF.get(fam, "")
    cls = MOD_CLASS.get(fam, "")
    bus = (plc.get("bus") or "PROFINET").upper()
    c.tx(X0 + 10, 266.0, f"PLC ARRANGEMENT  -  {plc['family_name']}  -  ROLE: {plc['role'].upper()}", 2.2, "ml", "func", True)
    heads = [cd for cd in cards if cd["kind"] in ("CPU", "COUPLER")]
    mods = [cd for cd in cards if cd["kind"] not in ("CPU", "COUPLER")]
    avail = X1 - X0 - 30.0
    mw = max(9.0, min(MOD_W, (avail - HEAD_W * len(heads)) / max(1, len(mods))))
    total = HEAD_W * len(heads) + mw * len(mods)
    x = max(X0 + 15.0, (X0 + X1) / 2 - total / 2)
    y1 = 236.0
    y0 = y1 - ARR_H
    ip = plc.get("ip") or (panel.get("design") or {}).get("ip")
    for cd in cards:
        if cd["kind"] in ("CPU", "COUPLER"):
            w = HEAD_W
            _mod_head(c, cd, x, w, y0, y1, fam, brand, bus, ip if heads and cd is heads[0] else None)
        else:
            w = mw
            _mod_io(c, cd, x, w, y0, y1, cls, cd.get("addr_range"))
        c.tx(x + w / 2, y1 + 5.0, f"-A{cd['no']}", 3.2, "mc", "tag", True)
        x += w
    c.tx((X0 + X1) / 2, y0 - 16.0, "MOUNTED ON 35 MM DIN RAIL, LEFT TO RIGHT IN THIS ORDER  -  PLC I/O ADDRESS RANGE IN EVERY MODULE",
         1.3, "mc", "rating")
    u, t = plc["used"], plc.get("total") or {}
    c.tx(X1 - 12, 266.0, "   ".join(f"{k} {u.get(k, 0)}/{t.get(k, 0)}" for k in ("DI", "DO", "AI", "AO")), 1.8, "mr", "func", True)
    for w in plc.get("warnings") or []:
        c.fit(X0 + 10, y0 - 22.0, w, 1.3, X1 - X0 - 20, "ml", "rating")


# ------------------------------------------------------------------------------------------------ PLC supply
def draw_plc_sup(c, panel, goto=None):
    """SMPS page (WTT-0871 page 10): 230 V rails F2:2 / F2:4 + PE4 -> -X5:5/105/PE5 -> -T1 SMPS (INPUT L N PE, OUTPUT
    V1+ V2+ V1- V2- V3-) -> -F3 10 A -> -X4:1/101 -> L+ / M to the PLC pages"""
    goto = goto or {}
    d = panel["design"]
    size = d["size"]
    ps = size["smps"]
    tr, earth = goto.get("trafo"), goto.get("earth")
    ctrl1 = (goto.get("ctrl_pages") or [None])[0]
    xl, xr = X0 + 16.0, X1 - 34.0
    for y, lab in ((258.0, "F2:2"), (253.0, "F2:4")):
        S._arrow_l(c, xl, y, "sym", lab, f"{tr}.9" if tr else None, tr)
        c.ln(xl, y, xr, y, "sym", 35)
        S._arrow_r(c, xr, y, "sym", lab, f"{ctrl1}.0" if ctrl1 else None, ctrl1)
    S._arrow_l(c, xl, 248.0, "PE", "PE4", f"{earth}.6" if earth else None, earth)
    c.tx(xl - 4.0, 255.5, "230VAC", 1.6, "mr", "func")
    xa, xb, xp = 150.0, 160.0, 180.0
    # PE4 closed at the SMPS PE tap (user 16-11-2026 "PE4 to be closed in SMPS, no need to extend"): corner there, no dot
    c.ln(xl, 248.0, xp, 248.0, "PE")
    c.dot(xa, 258.0, 0.5)
    c.dot(xb, 253.0, 0.5)
    for x, y, no, k in ((xa, 258.0, "5", "sym"), (xb, 253.0, "105", "sym"), (xp, 248.0, "PE5", "PE")):
        c.ln(x, y, x, 230.8, k)
        c.circle(x, 230.0, 0.8, k)
        c.tx(x + 1.2, 230.0, no, 1.0, "ml", "rating")
        c.ln(x, 229.2, x, 212.8, k)
    c.tx(xa - 2.0, 230.0, "-X5", 1.6, "mr", "tag", True)
    # SMPS box
    bx0, by0, bx1, by1 = 140.0, 166.0, 250.0, 212.0
    c.rect(bx0, by0, bx1, by1, "sym", 35)
    c.tx(bx0 - 2.0, by1 - 2.0, "-T1", 2.2, "mr", "tag", True)
    for x, nm in ((xa, "L"), (xb, "N"), (xp, "PE")):
        c.circle(x, by1, 0.8, "sym")
        c.tx(x, by1 - 2.6, nm, 1.0, "mc", "rating")
    c.tx(xa + 5.0, by1 - 6.0, "INPUT", 1.1, "mc", "rating")
    c.tx((bx0 + bx1) / 2, (by0 + by1) / 2 + 4.0, "OMRON" if "OMRON" in ps["erp"].upper() or True else "SMPS", 3.6, "mc", "text", True)
    c.tx((bx0 + bx1) / 2, (by0 + by1) / 2 - 2.0, f"SMPS 230VAC / 24VDC {ps['amps']}A" + (" S8VK-C24024" if ps["amps"] == 10 else ""), 1.5, "mc", "rating")
    c.fit((bx0 + bx1) / 2, (by0 + by1) / 2 - 5.0, ps["erp"], 1.0, bx1 - bx0 - 6.0, "mc", "rating")
    outs = [("V1+", 150.0, "R"), ("V2+", 160.0, "R"), ("V1-", 176.0, "B"), ("V2-", 186.0, "B"), ("V3-", 196.0, "B")]
    for nm, x, k in outs:
        c.circle(x, by0, 0.8, "sym")
        c.tx(x, by0 + 1.8, nm, 0.95, "mc", "rating")
    c.tx(173.0, by0 + 5.0, "OUTPUT", 1.1, "mc", "rating")
    c.tx(bx1 - 8.0, by1 - 6.0, "V.ADJ", 1.0, "mc", "rating")
    c.circle(bx1 - 8.0, by1 - 10.0, 1.6, "sym")
    # -F3 on V1+ / V1- -> -X4 -> L+ / M
    c.ln(150.0, by0 - 0.8, 150.0, 148.0, "R")
    c.pl([(176.0, by0 - 0.8), (176.0, 152.0), (158.0, 152.0), (158.0, 148.0)], color="B")
    S._switch(c, [150.0, 158.0], ["R", "B"], 148.0, 138.0, "F", "-F3", "10A")
    for x, no, k in ((150.0, "1", "R"), (158.0, "101", "B")):
        c.ln(x, 138.0, x, 124.8, k)
        c.circle(x, 124.0, 0.8, k)
        c.tx(x + 1.2, 124.0, no, 1.0, "ml", "rating")
        c.ln(x, 123.2, x, 112.0 if k == "R" else 107.0, k)
    c.tx(148.0, 124.0, "-X4", 1.6, "mr", "tag", True)
    di1 = next((p for p in (goto.get("di_pages") or [])), None)
    c.ln(70.0, 112.0, 320.0, 112.0, "R", 40)
    c.ln(70.0, 107.0, 320.0, 107.0, "B", 40)
    S._arrow_l(c, 70.0, 112.0, "R", "L+", f"{goto.get('inc')}.8" if goto.get("inc") else None, goto.get("inc"))
    S._arrow_l(c, 70.0, 107.0, "B", "M", f"{goto.get('inc')}.8" if goto.get("inc") else None, goto.get("inc"))
    S._arrow_r(c, 320.0, 112.0, "R", "L+", f"{di1}.0" if di1 else None, di1)
    S._arrow_r(c, 320.0, 107.0, "B", "M", f"{di1}.0" if di1 else None, di1)
    c.tx(60.0, 109.5, "24VDC", 1.6, "mr", "func")
    c.tx(342.0, 109.5, "24VDC", 1.6, "ml", "func")
    c.pl([(xp, by1 + 0.8), (xp, 248.0)], color="PE")
    # (the PE extension x 260 -> bottom PE1A run was removed with the PE4 close-off above)
    # no 24 V DC load table on the SMPS page (electrical team 2026-11-16: 'not required'); the SMPS sizing stays in the workbook


# ------------------------------------------------------------------------------------------------ DI / DO / AI / AO
# I/O card as in the WTT-0871 EPLAN set (user 2026-11-04 'io card ga and design should be same like eplan'): one dashed
# module across the page with every terminal of the card (push-in opening + screw circle, numbered 1..16), the vendor
# address under the used terminals, the big '8DI' type, a divider, the order code / ERP item and the make; the card's
# own L+: / M: terminals at the right end wired through -X4 to the rails.  DI / AI: card in the lower half with the
# terminals on its top edge; DO / AO: card on top with the terminals on its bottom edge.  Spare channels stay empty.
CX0, CX1 = X0 + 16.0, X1 - 24.0                       # card outline
X_LP, X_M = X1 - 36.0, X1 - 28.0                      # card L+ / M terminals (right end of every card)
TX0, TX1 = CX0 + 6.0, X_LP - 7.0                      # channel terminal row
RAIL_X0, RAIL_X1 = X0 + 20.0, X1 - 22.0   # right arrow + "M / 16.0" stay inside the frame (2026-11-16)
Y_UP = (92.0, 146.0)                                  # DI / AI card
Y_DN = (166.0, 220.0)                                 # DO / AO card


def _card_n(card, io):
    return (card.get("onboard") or {}).get(io, 0) if card["kind"] in ("CPU", "COUPLER") else card["ch"]


def _term_xs(n, fam=None):
    """terminal positions across the card: an ET200SP module always has 16 push-in terminals (WTT-0871 8DI card shows
    1..16), other cards show their own channel count (CPU 1214C 14 DI / 10 DQ / 2 AI), at least 8 so the pitch stays EPLAN-like"""
    n = int(n or 0)
    npos = 16 if fam == "s7-1500" and n <= 16 else max(8, n)
    pitch = (TX1 - TX0) / npos
    return [TX0 + pitch * (i + 0.5) for i in range(npos)], pitch


def _pin(c, x, y, up, no=None, addr=None, color="sym"):
    """card terminal: push-in opening (filled square) on the card edge, the screw circle inside the card, the terminal
    number beside the opening and the PLC address inside the card"""
    s = 1.0 if up else -1.0
    c.circle(x, y, 0.8, color)
    ya, yb = sorted((y + s * 1.4, y + s * 2.8))
    c.fill(x - 0.7, ya, x + 0.7, yb, color)
    if no is not None:
        c.tx(x + 1.5, y + s * 2.1, str(no), 1.0, "ml", "rating")
    if addr:
        c.tx(x, y - s * 2.6, f"{addr}:", 1.0, "mc", "xref")


def _card_box(c, card, io, up, brand):
    """dashed module outline with its texts; returns the y of the terminal row"""
    y0, y1 = Y_UP if up else Y_DN
    for ax, ay, bx, by in ((CX0, y0, CX1, y0), (CX0, y1, CX1, y1), (CX0, y0, CX0, y1), (CX1, y0, CX1, y1)):
        c.ln(ax, ay, bx, by, "sym", 25, dashed=8.0)
    n = _card_n(card, io)
    y_div = y0 + 20.0 if up else y1 - 20.0
    y_big = y1 - 24.0 if up else y0 + 24.0
    yc = (y_div + (y0 if up else y1)) / 2
    c.ln(CX0, y_div, CX1, y_div, "sym", 35)
    c.tx((CX0 + CX1) / 2, y_big, f"{n}{io}", 5.0, "mc", "text", True)
    c.tx((CX0 + CX1) / 2, yc + 2.2, card["code"], 2.4, "mc", "text")
    c.fit((CX0 + CX1) / 2, yc - 2.0, card.get("erp") or "", 1.6, 220.0, "mc", "text")
    if brand:
        c.tx(CX1 - 8.0, yc, brand, 4.2, "mr", "text")
    c.tx(CX0 - 1.5, y1 - 4.0, f"-A{card['no']}", 2.2, "mr", "tag", True)
    return y1 - 4.0 if up else y0 + 4.0


def _card_sup(c, y_term, y_x4, y_lp, y_m, no, up=True):
    """the card's own 24 V supply (WTT-0871 'PLC +/- wiring'): L+: and M: terminals on the card -> -X4 terminals -> L+ / M rails"""
    s = 1.0 if up else -1.0
    for x, nm, k, yr, tno in ((X_LP, "L+", "R", y_lp, f"{no}"), (X_M, "M", "B", y_m, f"{100 + no}")):
        _pin(c, x, y_term, up, None, nm)
        c.ln(x, y_term + s * 2.8, x, y_x4 - s * 0.8, k)
        c.circle(x, y_x4, 0.8, k)
        c.tx(x + 1.2, y_x4, tno, 1.0, "ml", "rating")
        c.ln(x, y_x4 + s * 0.8, x, yr, k)
        c.dot(x, yr, 0.45, k)
    c.tx(X_LP - 2.0, y_x4, "-X4", 1.4, "mr", "tag", True)


def _rails(c, rows, goto_prev, goto_next, pg_prev, pg_next):
    """potential rails across the page with EPLAN interruption-point arrows: rows = [(y, name, colour key)]"""
    for y, nm, k in rows:
        S._arrow_l(c, RAIL_X0, y, k, nm, f"{pg_prev}.9" if pg_prev else None, pg_prev)
        c.ln(RAIL_X0, y, RAIL_X1, y, k, 40)
        S._arrow_r(c, RAIL_X1, y, k, nm, f"{pg_next}.0" if pg_next else None, pg_next)


def _addr_of(card, io, ch):
    lst = (card.get("addrs") or {}).get(io) or []
    return lst[ch] if ch < len(lst) else f"{io} {card['no']}.{ch}"


def _sig_at(sigs, ch, card_no, io, onboard):
    for s in sigs:
        if s.get("ch") == ch and s.get("card") == card_no and s["io"] == io:
            return s
    return None


def _dev_xref(panel, goto, s):
    """page.column of the device whose contact sits on the DI page (coil on the control page, MPCB / drive on the power
    page, thermistor relay, -K0) - the EPLAN cross-reference under the contact tag"""
    src, dev = s.get("src"), str(s.get("dev") or "")
    fno = _feeder_no(panel, s["tag"])
    if dev.startswith("-R2"):
        t = goto.get("therm_of", {}).get(fno)
        return f"/{t[0]}.{t[1]}" if t else None
    if src == "aux":
        ct = goto.get("ctrl_of", {}).get(fno)
        return f"/{ct}.{goto.get('ctrl_col', {}).get(fno, 0)}" if ct else None
    if src in ("mpcb", "olr", "drive"):
        pw = goto.get("motor_of", {}).get(fno)
        return f"/{pw}.{goto.get('pw_col', {}).get(fno, 0)}" if pw else None
    if src == "panel" and dev.startswith("-K0"):
        ct = (goto.get("ctrl_pages") or [None])[0]
        return f"/{ct}.0" if ct else None
    return None


def _io_neighbours(goto, no):
    pages = goto.get("io_pages") or []
    i = pages.index(no) if no in pages else -1
    prev_pg = pages[i - 1] if i > 0 else goto.get("plc_sup") or goto.get("jb_plc")
    next_pg = pages[i + 1] if 0 <= i < len(pages) - 1 else None
    return prev_pg, next_pg


def draw_io(c, p, panel, goto):
    import elec_plc as ep
    card, io, chans = p["card"], p["io"], p["chans"]
    sigs = p["sigs"] if isinstance(p["sigs"], list) else []
    n = len(chans)
    no = p["no"]
    if not n:
        c.tx(X0 + 10, 270.0, f"{PAGE_DESC[io.lower()]}  -A{card['no']} {card['code']}  (no channels)", 2.0, "ml", "func", True)
        return
    fam = ((panel.get("design") or {}).get("plc") or {}).get("family")
    xs_all, pitch = _term_xs(_card_n(card, io), fam)
    xs = [xs_all[ch] if ch < len(xs_all) else xs_all[-1] for ch in chans]
    part = f"CH {chans[0]}-{chans[-1]}"
    fl = {"DI": "1", "DO": "2", "AI": "3", "AO": "4"}[io]
    prev_pg, next_pg = _io_neighbours(goto, no)
    brand = ep.MAKE_OF.get(fam, "")
    valves = [s for s in (panel.get("design") or {}).get("io") or [] if s["io"] == "DO" and s.get("src") == "valve"]
    up = io in ("DI", "AI")
    yt = _card_box(c, card, io, up, brand)
    y_lo, y_hi = Y_UP if up else Y_DN
    y_desc = y_lo - 6.0 if up else y_hi + 4.0
    for i, x in enumerate(xs_all):                                   # every terminal of the module (EPLAN shows the full card)
        s = _sig_at(sigs, i, card["no"], io, False) if i in chans else None
        _pin(c, x, yt, up, i + 1, _addr_of(card, io, i) if s else None)
    used = [(x, ch, _sig_at(sigs, ch, card["no"], io, False)) for x, ch in zip(xs, chans)]
    used = [(x, ch, s) for x, ch, s in used if s]
    if io == "DI":
        _rails(c, [(252.0, "M", "B"), (246.0, "L+", "R")], None, None, prev_pg, next_pg)
        if used:                                                     # L+ -> -X4 -> distribution to the contacts
            xl = used[0][0]
            c.dot(xl, 246.0, 0.45, "R")
            c.ln(xl, 246.0, xl, 238.8, "R")
            c.circle(xl, 238.0, 0.8, "R")
            c.tx(xl - 1.6, 238.0, "-X4", 1.4, "mr", "tag", True)
            c.tx(xl + 1.2, 238.0, f"{no}", 1.0, "ml", "rating")
            c.ln(xl, 237.2, xl, 230.0, "R")
            if used[-1][0] > xl:
                c.ln(xl, 230.0, used[-1][0], 230.0, "R")
        for x, ch, s in used:
            c.dot(x, 230.0, 0.45, "R")
            c.ln(x, 230.0, x, 226.0, "sym")
            field = s["src"] == "field"
            dev = s.get("dev") or ""
            tagdev, nums = (dev.split(" ")[0], tuple((dev.split(" ")[1] if " " in dev else "13/14").split("/"))) if not field else (s["tag"], ("1", "2"))
            if len(nums) < 2:
                nums = ("13", "14")
            _no(c, x, 226.0, 210.0, tagdev, nums=nums[:2], label_side="l", xref=_dev_xref(panel, goto, s))
            if field:
                c.rect(x - 7.0, 206.0, x + 5.5, 230.0, "rating")
                _term(c, x, 200.0, None, f"{fl}{ch:02d}")
                c.tx(x - 6.5, 231.6, "FIELD", 0.9, "ml", "rating")
            c.ln(x, 210.0, x, yt + 2.8, "sym")
            _vtext(c, x, y_desc, _split(s["desc"], 30))
            if s.get("src") in ("aux", "olr", "mpcb", "selector", "drive"):
                c.link(x - 4, y_desc - 36, x + 4, y_desc, goto.get("motor_of", {}).get(_feeder_no(panel, s["tag"])))
        _card_sup(c, yt, 238.0, 246.0, 252.0, no, up=True)
    elif io == "DO":
        _rails(c, [(90.0, "M", "B"), (84.0, "L+", "R")], None, None, prev_pg, next_pg)
        _card_sup(c, yt, 104.0, 84.0, 90.0, no, up=False)
        refs = []
        for x, ch, s in used:
            c.ln(x, yt - 2.8, x, 132.0, "sym")                           # A1 of the relay (connected, user 2026-11-03)
            feeder = _feeder_no(panel, s["tag"])
            if s["src"] == "valve":                                      # valve -> slim relay -> PNEUMATIC VALVES page (JB-1)
                k = valves.index(s) + 1 if s in valves else ch + 1
                _coil(c, x, 130.0, f"-SRV{k}", None, 5.0, 4.0)        # no "SLIM RELAY" text (user 16-11-2026)
                vp = goto.get("valve_of", {}).get(k)
                refs.append((x, f"/{vp[0]}.{vp[1]}" if vp else ""))
                c.link(x - 4, y_desc, x + 4, y_desc + 36, vp[0] if vp else None)
            elif s["src"] == "sr":                                       # slim relay -> 230 V control circuit
                dev = (s.get("dev") or "").split("/")[0]
                _coil(c, x, 130.0, dev or f"-SR{feeder or ch + 1}", None, 5.0, 4.0)
                ct = goto.get("ctrl_of", {}).get(feeder) or (goto.get("ctrl_pages") or [None])[-1]
                refs.append((x, f"/{ct}.{goto.get('ctrl_col', {}).get(feeder, 0)}" if ct else ""))
                c.link(x - 4, y_desc, x + 4, y_desc + 36, ct)
            elif s["src"] == "relay":
                _coil(c, x, 130.0, f"-KA{feeder or ch + 1}", "RELAY", 5.0, 4.0)
                refs.append((x, ""))
            else:
                dev = (s.get("dev") or "").split("/")[0]
                _coil(c, x, 130.0, dev or f"-K{feeder}", "COIL", 5.0, 4.0)
                refs.append((x, ""))
            c.ln(x, 128.0, x, 90.0, "sym")
            c.dot(x, 90.0, 0.45, "B")
            _vtext(c, x, y_desc, _split(s["desc"], 30), up=True)
        for x, ref in refs:                                             # relay contact references at the page bottom (WTT-0871)
            _xref_table(c, x, 74.0, [("11", "14", ref)])
    elif io == "AI":
        _rails(c, [(258.0, "M", "B"), (253.0, "L+", "R"), (248.0, "PE", "PE")], None, None, prev_pg, next_pg)
        for x, ch, s in used:
            drive = s["src"] == "drive"
            if not drive:
                c.rect(x - 7.0, 226.0, x + 7.0, 242.0, "sym")
                c.ln(x - 7.0, 226.0, x + 7.0, 242.0, "sym")
                c.tx(x + 6.4, 240.4, s.get("rng") or "", 1.0, "mr", "rating")
                c.tx(x - 6.4, 227.6, "4-20mA", 1.0, "ml", "rating")
                c.tx(x - 7.4, 244.0, s["tag"], 1.3, "ml", "tag", True)
                c.dot(x - 3.0, 253.0, 0.45, "R")
                c.ln(x - 3.0, 253.0, x - 3.0, 242.0, "R")
                c.tx(x - 2.4, 244.0, "+", 0.9, "ml", "rating")
                c.pl([(x + 7.0, 234.0), (x + 9.0, 234.0), (x + 9.0, 248.0)], color="PE")   # cable shield -> PE
                c.dot(x + 9.0, 248.0, 0.45, "PE")
                c.tx(x + 9.4, 240.0, "SH", 0.8, "ml", "PE")
                c.ln(x + 3.0, 226.0, x + 3.0, 212.0, "sym")
                c.tx(x + 3.6, 224.0, "-", 0.9, "ml", "rating")
                _term(c, x + 3.0, 210.0, None, f"{fl}{ch:02d}")
                c.tx(x + 4.0, 205.0, "-X3", 1.1, "ml", "tag", True)
                c.ln(x + 3.0, 209.2, x + 3.0, 204.0, "sym")
                S._fuse(c, x + 3.0, 204.0, 198.0, f"-{fl}F{ch + 1}", "100mA")
                c.ln(x + 3.0, 198.0, x + 3.0, 194.0, "sym")
                c.tx(x + 3.6, 196.0, "2C x 1 SQMM SH", 0.8, "ml", "rating")
                c.ln(x + 3.0, 194.0, x, 192.0, "sym")
            else:
                c.rect(x - 7.0, 226.0, x + 7.0, 242.0, "sym")
                c.tx(x, 236.0, f"-U{_feeder_no(panel, s['tag'])}", 1.4, "mc", "tag", True)
                c.tx(x, 231.0, "AO1 FREQ", 1.0, "mc", "rating")
                c.ln(x, 226.0, x, 192.0, "sym")
            c.ln(x, 192.0, x, yt + 2.8, "sym")
            _vtext(c, x, y_desc, _split(s["desc"], 30) + ([s["rng"]] if s.get("rng") else []))
        _card_sup(c, yt, 236.0, 253.0, 258.0, no, up=True)
    else:                                                                       # AO
        _rails(c, [(90.0, "M", "B"), (84.0, "L+", "R")], None, None, prev_pg, next_pg)
        _card_sup(c, yt, 104.0, 84.0, 90.0, no, up=False)
        for x, ch, s in used:
            fno = _feeder_no(panel, s["tag"])
            c.ln(x, yt - 2.8, x, 150.0, "sym")
            c.rect(x - 7.0, 134.0, x + 7.0, 150.0, "sym")
            c.tx(x, 144.0, f"-U{fno}", 1.4, "mc", "tag", True)
            c.tx(x, 139.0, "AI1 / COM", 1.0, "mc", "rating")
            c.tx(x + 7.6, 152.0, "2C x 1 SQMM SH", 0.9, "ml", "rating")
            c.pl([(x + 3.0, 134.0), (x + 3.0, 90.0)], color="sym")             # COM -> M
            c.dot(x + 3.0, 90.0, 0.45, "B")
            c.link(x - 7, 134, x + 7, 150, goto.get("motor_of", {}).get(fno))
            _vtext(c, x, y_desc, _split(s["desc"], 30), up=True)
    c.tx(X0 + 10, 270.0, f"{PAGE_DESC[io.lower()]}  -A{card['no']} {card['code']}  {part}", 2.0, "ml", "func", True)


def _feeder_no(panel, tag):
    for f in panel.get("feeders") or []:
        if (f.get("tag") or f"M{f['no']}") == tag:
            return f["no"]
    return None


# ------------------------------------------------------------------------------------------------ communication
def _box(c, x, y, w, h, title, sub=None, colour="sym", tag=None):
    c.rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, colour, 30)
    c.tx(x, y + (1.6 if sub else 0), title, 1.7, "mc", "text", True)
    if sub:
        c.fit(x, y - 2.4, sub, 1.2, w - 2, "mc", "rating")
    if tag:
        c.tx(x - w / 2, y + h / 2 + 1.8, tag, 1.4, "ml", "tag", True)


def draw_comm(c, panel, meta):
    d = panel["design"]
    plc, comm = d["plc"], d["comm"]
    allp = meta.get("all_panels") or [dict(name=panel["name"], role=plc["role"], cards=len(plc["cards"]))]
    eth_col = (30, 110, 220)
    bus_col = (0, 150, 70)
    rtu_col = (230, 120, 0)
    y_top, y_sw, y_cpu, y_bus = 248.0, 222.0, 196.0, 160.0
    cpu_panel = next((p for p in allp if p["role"] == "cpu"), allp[0])
    xs_top = []
    tops = []
    if meta.get("plc", {}).get("scada"):
        tops.append(("SCADA PC", "CONTROL ROOM"))
    for p in allp:                                               # every panel with an operator panel on its door
        if p.get("hmi"):
            tops.append((p["hmi"], f"DOOR OF {p['name']}"))
    if meta.get("plc", {}).get("router"):
        tops.append(("5G ROUTER", "REMOTE MONITORING"))
    for i, (t, s) in enumerate(tops):
        x = 120.0 + i * 80.0
        xs_top.append(x)
        _box(c, x, y_top, 46, 12, t, s)
    _box(c, 200.0, y_sw, 56, 10, "ETHERNET SWITCH", "TSW030 / MODBUS TCP", eth_col)
    for x in xs_top:
        c.ln(x, y_top - 6, x, y_sw + 8, eth_col)
    if xs_top:
        c.ln(min(xs_top + [200.0]), y_sw + 8, max(xs_top + [200.0]), y_sw + 8, eth_col)
        c.ln(200.0, y_sw + 8, 200.0, y_sw + 5, eth_col)
        for x in xs_top:
            c.dot(x, y_sw + 8, 0.45, eth_col)
    fam_name = plc["family_name"]
    _box(c, 200.0, y_cpu, 70, 12, cpu_panel.get("cpu") or "PLC CPU", f"{cpu_panel.get('family_name') or fam_name} - {cpu_panel['name']}",
         "tag" if cpu_panel["name"] == panel["name"] else "sym")
    c.ln(200.0, y_sw - 5, 200.0, y_cpu + 6, eth_col)
    c.tx(202.0, (y_sw + y_cpu) / 2, "ETHERNET", 1.2, "ml", eth_col)
    # field bus to the panels
    others = allp
    n = len(others)
    span = min(80.0, (X1 - X0 - 60) / max(1, n))
    x0 = (X0 + X1) / 2 - span * (n - 1) / 2
    c.ln(200.0, y_cpu - 6, 200.0, y_bus + 12, bus_col, 35)
    if n > 1:
        c.ln(x0, y_bus + 12, x0 + span * (n - 1), y_bus + 12, bus_col, 35)
    c.tx(204.0, y_bus + 14.0, f"{plc.get('bus', 'EtherCAT')} (CAT6 SHIELDED)", 1.3, "ml", bus_col, True)
    for i, p in enumerate(others):
        x = x0 + span * i
        c.ln(x, y_bus + 12, x, y_bus + 6, bus_col, 35)
        me = p["name"] == panel["name"]
        _box(c, x, y_bus, min(span - 6, 60), 12, p["name"].replace(" PANEL", ""),
             (f"{p.get('head') or ''} + " if p.get("head") else "") + f"{p.get('cards', 0)} MODULES" if p["role"] != "none" else "NO PLC",
             "tag" if me else "sym")
    # this panel's RS485 / HART devices
    rtu, hart = comm.get("rtu") or [], comm.get("hart") or []
    y = 120.0
    c.tx(X0 + 10, y + 10.0, f"{panel['name']}  -  INSTRUMENT / DRIVE COMMUNICATION", 1.9, "ml", "func", True)
    if rtu:
        c.ln(X0 + 30, y, X1 - 20, y, rtu_col, 35)
        c.tx(X0 + 28, y, "RS485", 1.4, "mr", rtu_col, True)
        c.tx(X0 + 30, y + 3.0, "MODBUS RTU 9600 8E1, 2C x 0.75 SQMM TWISTED PAIR SHIELDED, 120 OHM TERMINATION BOTH ENDS", 1.1, "ml", rtu_col)
        k = min(len(rtu), 12)
        sp = (X1 - X0 - 70) / max(1, k)
        for i, nd in enumerate(rtu[:12]):
            x = X0 + 45 + sp * i
            c.ln(x, y, x, y - 8, rtu_col)
            _box(c, x, y - 14, min(sp - 3, 30), 11, nd["tag"], nd["desc"][:18])
            c.tx(x, y - 22.0, f"ID {i + 1}", 1.1, "mc", "rating")
        if len(rtu) > 12:
            c.tx(X1 - 20, y - 26, f"+ {len(rtu) - 12} more nodes (I/O list)", 1.2, "mr", "rating")
    else:
        c.tx(X0 + 30, y, "NO MODBUS RTU DEVICES IN THIS PANEL (INSTRUMENTS HARD-WIRED 4-20 mA)", 1.4, "ml", "rating")
    if hart:
        y2 = 78.0
        _box(c, X0 + 50, y2, 40, 11, "HART / MODBUS TCP", "CONVERTER", eth_col)
        c.ln(X0 + 50, y2 + 5.5, X0 + 50, y2 + 14, eth_col)
        c.tx(X0 + 52, y2 + 12, "TO SWITCH", 1.1, "ml", eth_col)
        for i, nd in enumerate(hart[:10]):
            x = X0 + 95 + i * 28
            c.ln(X0 + 70, y2, x, y2, (150, 60, 200))
            _box(c, x, y2 - 9, 24, 9, nd["tag"], "HART 4-20mA")
    note = [f"PLC: {fam_name}", f"PANEL ROLE: {plc['role'].upper()}"] + [f"{dv['code']} x{dv['qty']}: {dv.get('note', '')}" for dv in comm.get("devices") or []]
    for i, s in enumerate(note[:6]):
        c.fit(X1 - 120, 270.0 - i * 3.0, s, 1.3, 110, "ml", "text", i == 0)


# ------------------------------------------------------------------------------------------------ panel GA
# WTT-0871 GA pages (user 2026-11-03 'GA to be improved, refer 0871 GA'): OUTER GA = front view with the doors (fan &
# filter unit / filter unit, H1-H3 lamps, HMI, S1-S6 buttons / selectors, S0 E-stop), the side view beside it with the
# 0Q1 handle, plain-text legend at the right ('H1 - R PHASE INDICATION'); INNER GA = mounting plate with the cable ducts
# written short ('60X60'), row heights dimensioned at the left, device rows, terminal legend 'X0 - INCOMING SUPPLY ...'
DIN = (225, 90, 150)                             # DIN rail line (pink as on the WTT inner GA)
DUCT = 8
ANALYSERS = ("pH", "ORP", "DO", "COND", "TDS", "TURB", "MLSS")


def ga_plan(panel):
    d = panel.get("design") or {}
    sz = d.get("size")
    if not sz or d.get("error"):
        return []
    import elec_plc as ep
    out = [] if ep.is_jb(panel) else [dict(kind="ga_out", note=f"{sz['mount_text']} {sz['text']}")]
    out.append(dict(kind="ga_in", note=f"{len(sz.get('plates') or [])} mounting plate(s), ducts, terminals"))
    return out


def _dim(c, x0, y0, x1, y1, txt, o, off=0.0):
    """dimension line with ticks, text centred (o 'h' horizontal / 'v' vertical)"""
    c.ln(x0, y0, x1, y1, "rating")
    for x, y in ((x0, y0), (x1, y1)):
        if o == "h":
            c.ln(x, y - 2.2, x, y + 2.2, "rating")
            c.ln(x - 0.8, y - 0.8, x + 0.8, y + 0.8, "rating")
        else:
            c.ln(x - 2.2, y, x + 2.2, y, "rating")
            c.ln(x - 0.8, y - 0.8, x + 0.8, y + 0.8, "rating")
    if o == "h":
        c.tx((x0 + x1) / 2, y0 + 1.5 + off, txt, 1.8, "mc", "text")
    else:
        c.tx(x0 - 1.8 - off, (y0 + y1) / 2, txt, 1.8, "mc", "text", rot=90)


def _hatch(c, x0, y0, x1, y1, step=1.6):
    c.rect(x0, y0, x1, y1, "sym")
    h = y1 - y0
    x = x0 - h
    while x < x1:
        a, b = max(x, x0), min(x + h, x1)
        c.ln(a, y0 + (a - x), b, y0 + (b - x), "rating")
        x += step


def _boxtxt(c, x0, y0, x1, y1, lines, color="func", h=1.6):
    c.rect(x0, y0, x1, y1, "sym")
    n = len(lines)
    for i, s in enumerate(lines):
        c.fit((x0 + x1) / 2, (y0 + y1) / 2 + (n - 1) * h * 0.65 - i * h * 1.3, s, h, x1 - x0 - 1.0, "mc", color)


def door_devices(panel):
    """door devices as on the WTT-0871 panels: [(no, kind, colour, text, feeder)] - H1-H3 phase lamps, S1 selector,
    S2 / S3 / S4 push buttons, one 230 V selector switch per agitator, S0 E-stop, the 0Q1 handle"""
    out = [(1, "lamp", (215, 40, 40), "H1 - R PHASE INDICATION", None), (2, "lamp", (230, 165, 0), "H2 - Y PHASE INDICATION", None),
           (3, "lamp", (40, 110, 235), "H3 - B PHASE INDICATION", None), (4, "sel", "sym", "S1 - SELECTOR SWITCH 2P 24VDC", None),
           (5, "pb", "sym", "S2 - PUSH BUTTON WHITE (ACKNOWLEDGEMENT)", None),
           (6, "pb", (230, 165, 0), "S3 - PUSH BUTTON YELLOW (RESET)", None),
           (7, "pb", (0, 160, 70), "S4 - PUSH BUTTON GREEN (CONTROL ON)", None)]
    k = 8
    for f in panel.get("feeders") or []:
        if f.get("local_sel"):
            out.append((k, "sel", "sym", f"S{f['no'] + 4} - SELECTOR SWITCH 2P 230VAC ({f.get('desc') or ''})", f))
            k += 1
    out.append((k, "estop", (215, 40, 40), "S0 - EMERGENCY STOP", None))
    out.append((k + 1, "handle", "sym", "0Q1 - MAIN INCOMING SWITCH", None))
    return out


def _device(c, kind, x, y, r, col):
    if kind == "lamp":
        c.circle(x, y, r, col)
        c.dot(x, y, r * 0.55, col)
    elif kind == "pb":
        c.circle(x, y, r, "sym")
        c.circle(x, y, r * 0.6, col)
    elif kind == "estop":
        c.circle(x, y, r * 1.5, (215, 40, 40))
        c.dot(x, y, r * 1.0, (215, 40, 40))
    else:                                                       # selector
        c.circle(x, y, r, "sym")
        c.ln(x - r * 0.7, y - r * 0.2, x + r * 0.7, y + r * 0.2, "sym")


def draw_ga_out(c, panel, meta):
    d = panel["design"]
    sz = d["size"]
    W, H, D = sz["width"], sz["h"], sz["d"]
    fm = sz["mount"] == "FM"
    pl_h = 100 if fm else 0
    ax0, ax1, ay0, ay1 = 40.0, 226.0, 68.0, 262.0
    k = min((ax1 - ax0) / W, (ay1 - ay0) / (H + pl_h))
    ox, oy = ax0, ay0
    base = oy + pl_h * k
    top = base + H * k
    if pl_h:
        _hatch(c, ox, oy, ox + W * k, oy + pl_h * k)
    # sections and doors (a section of 1000 mm and above has two doors, as the WTT-0871 1000 x 1200 panel)
    doors, x = [], ox
    for s in sz["sections"]:
        c.rect(x, base, x + s * k, top, "sym", 35)
        nd = 2 if s >= 1000 else 1
        for j in range(nd):
            a, b = x + j * s / nd * k, x + (j + 1) * s / nd * k
            c.rect(a + 1.0, base + 1.0, b - 1.0, top - 1.0, "sym")
            hx = b - 3.2 if j % 2 == 0 and nd > 1 else (a + 2.0 if nd > 1 else b - 3.2)
            c.rect(hx, base + H * k * 0.47, hx + 1.2, base + H * k * 0.53, "sym")       # door handle
            doors.append((a, b))
        x += s * k
    # fan (top) + filter (bottom) on every door except the incomer (first) and HMI (last) doors, and on both side
    # walls (electrical team 2026-11-16)
    def fan_filter(a, b):
        vw = min(150 * k, (b - a) * 0.5)
        _boxtxt(c, (a + b) / 2 - vw / 2, top - 90 * k - vw * 0.9, (a + b) / 2 + vw / 2, top - 90 * k, ["FAN"], "func", 1.2)
        _boxtxt(c, (a + b) / 2 - vw / 2, base + 90 * k, (a + b) / 2 + vw / 2, base + 90 * k + vw * 0.9, ["FILTER"], "func", 1.2)
        for xx in ((a + b) / 2 - vw / 6, (a + b) / 2 + vw / 6):
            c.ln(xx, top - 90 * k - vw * 0.9, xx, top - 90 * k, "rating")
            c.ln(xx, base + 90 * k, xx, base + 90 * k + vw * 0.9, "rating")
    for a, b in doors[1:-1]:
        fan_filter(a, b)
    # door devices on the last door: H1 H2 H3, HMI, S1 S2 S3 / S4 S5 S6 ..., S0
    devs = door_devices(panel)
    dx0, dx1 = doors[-1]
    cx = (dx0 + dx1) / 2                                        # every door device centred on the door
    r = max(1.0, 11 * k)
    # electrical team 2026-11-16: R Y B lamps 200 mm from the top, HMI centre 1700 mm from the bottom (floor), the
    # switches below the HMI two a row at 70 mm centres, 100 mm between the HMI and the rows (and row to row)
    # R Y B lamps on the LEFT (incomer) door when there are two or more doors (2026-11-16), else above the HMI
    y = top - 200 * k
    lamps = [dv for dv in devs if dv[1] == "lamp"]
    lp = 60 * k
    lcx = (doors[0][0] + doors[0][1]) / 2 if len(doors) > 1 else cx
    for i, (no, kind, col, text, _f) in enumerate(lamps):
        xx = lcx + (i - (len(lamps) - 1) / 2) * lp
        _device(c, kind, xx, y, r, col)
        c.tx(xx, y + r + 1.4, text.split(" - ")[0], 1.1, "mc", "func")
    y_low = (y - r - 2.4) if len(doors) == 1 else top - 100 * k   # lowest the next device may reach on the HMI door
    hmi = (d.get("comm") or {}).get("hmi")
    if hmi:
        hw, hh = min(214 * k, (dx1 - dx0) * 0.8), 158 * k
        yc = min(oy + 1700 * k, y_low - 20 * k - hh / 2)      # 1700 mm unless the door is too short for it
        _boxtxt(c, cx - hw / 2, yc - hh / 2, cx + hw / 2, yc + hh / 2, ["HMI"], "func", 1.4)
        y = yc - hh / 2 - 100 * k
    else:
        y = y_low - 100 * k
    rest = [dv for dv in devs if dv[1] in ("pb", "sel")]
    for j in range(0, len(rest), 2):
        row = rest[j:j + 2]
        for i, (no, kind, col, text, _f) in enumerate(row):
            xx = cx + (i - (len(row) - 1) / 2) * 70 * k
            _device(c, kind, xx, y, r, col)
            c.tx(xx, y + r + 1.4, text.split(" - ")[0], 1.1, "mc", "func")
        y -= 100 * k
    for no, kind, col, text, _f in devs:
        if kind == "estop":
            _device(c, kind, cx, y, r, col)
            c.tx(cx, y + r * 1.5 + 1.4, "S0", 1.1, "mc", "func")
    if fm:                                                      # 0Q1 handle on the first door (floor-mount line-ups)
        hx = (doors[0][0] + doors[0][1]) / 2
        c.circle(hx, base + H * k * 0.55, max(1.8, 45 * k), "sym")
        c.rect(hx - max(0.5, 10 * k), base + H * k * 0.55 - max(2.2, 55 * k), hx + max(0.5, 10 * k), base + H * k * 0.55 + max(2.2, 55 * k), "sym")
        c.tx(hx, base + H * k * 0.55 - max(4.6, 75 * k), "0Q1", 1.3, "mc", "func", True)
    # dimensions
    for i, s in enumerate(sz["sections"]):
        a = ox + sum(sz["sections"][:i]) * k
        _dim(c, a, oy - 8.0, a + s * k, oy - 8.0, f"{s} mm", "h")
    if len(sz["sections"]) > 1:
        _dim(c, ox, oy - 16.0, ox + W * k, oy - 16.0, f"{W} mm", "h")
    _dim(c, ox - 7.0, base, ox - 7.0, top, f"{H} mm", "v")
    if pl_h:
        _dim(c, ox - 7.0, oy, ox - 7.0, base, "100", "v")
    c.tx(ox + W * k / 2, oy - 24.0, "FRONT VIEW", 2.0, "mc", "text", True)
    # LEFT and RIGHT side views beside the front view, each with fan (top) + filter (bottom) on floor-mount panels
    # (2026-11-16); 0Q1 on the right side wall of a wall-mount box (WTT-0871)
    sk = min(k, 46.0 / D)
    sx = ox + W * k + 18.0
    for name in ("LEFT SIDE VIEW", "RIGHT SIDE VIEW"):
        if pl_h:
            _hatch(c, sx, oy, sx + D * sk, oy + pl_h * k)
        c.rect(sx, base, sx + D * sk, top, "sym", 35)
        edge = sx + D * sk - 1.5 if name.startswith("LEFT") else sx + 1.5   # door side towards the front view
        c.ln(edge, base, edge, top, "sym")
        if fm:
            fan_filter(sx + 1.5, sx + D * sk - 1.5)
        elif name.startswith("RIGHT"):
            qw, qh = min(80 * sk, D * sk * 0.6), 60 * k
            _boxtxt(c, sx + D * sk / 2 - qw / 2, top - 120 * k - qh, sx + D * sk / 2 + qw / 2, top - 120 * k, ["0Q1"], "func", 1.3)
        _dim(c, sx, oy - 8.0, sx + D * sk, oy - 8.0, f"{D} mm", "h")
        c.tx(sx + D * sk / 2, oy - 24.0, name, 1.8, "mc", "text", True)
        sx += D * sk + 12.0
    # legend (plain text as on the 0871 outer GA)
    lx = max(306.0, sx + 4.0)
    rows = [t for _no, kind, _c, t, _f in devs if kind != "handle" or True]
    y = 258.0
    pitch_l = min(7.0, 200.0 / max(1, len(rows)))
    for s in rows:
        c.fit(lx, y, s, min(2.0, pitch_l * 0.3 + 0.9), X1 - 4.0 - lx, "ml", "text")
        y -= pitch_l
    c.fit(lx, 60.0, f"{sz['mount_text']}, RAL7035, {panel.get('ip') or ('IP55' if fm else 'IP65')}, DEPTH {D} MM", 1.4, X1 - 4.0 - lx, "ml", "text")
    c.fit(lx, 56.0, f"ENCLOSURE: {panel.get('encl_make') or 'RSV AUTOMATION PRODUCTS'}", 1.4, X1 - 4.0 - lx, "ml", "text")
    c.tx(14 + 8.0, 276.0, f"PANEL SIZE: {sz['text']}", 2.0, "ml", "func", True)


def _item_ga(c, it, px, py, kk):
    x0, y0 = px + it["x"] * kk, py + it["y"] * kk
    x1, y1 = x0 + it["w"] * kk, y0 + it["h"] * kk
    kind = it["kind"]
    if it.get("tags"):                                           # starter / drive: MCB on top, devices below
        mh = it["tags"][0][3] * kk
        mw = it["tags"][0][2] * kk
        cx = (x0 + x1) / 2
        c.rect(cx - mw / 2, y1 - mh, cx + mw / 2, y1, "sym")
        c.fit(cx, y1 - mh / 2 + 0.7, it["tags"][0][0], 1.1, mw - 0.4, "mc", "func", True)
        c.fit(cx, y1 - mh / 2 - 0.9, it["tags"][0][1], 1.0, mw - 0.4, "mc", "func")
        c.ln(x0 - 0.8, y1 - mh / 2, x1 + 0.8, y1 - mh / 2, DIN)
        rest = it["tags"][1:]
        ytop = y1 - mh - 40 * kk
        if kind == "drive":
            t, s, w, h = rest[0]
            c.rect(cx - w * kk / 2, ytop - h * kk, cx + w * kk / 2, ytop, "sym")
            c.fit(cx, ytop - h * kk / 2 + 1.0, t, 1.4, w * kk - 0.6, "mc", "func", True)
            c.fit(cx, ytop - h * kk / 2 - 1.2, s, 1.1, w * kk - 0.6, "mc", "func")
            return
        ks = [t for t in rest if t[0].startswith("-K")]
        q = [t for t in rest if t[0].startswith("-Q")]
        tw = sum(t[2] for t in ks) * kk + (len(ks) - 1) * 6 * kk
        xx = cx - tw / 2
        for t, s, w, h in ks:
            c.rect(xx, ytop - h * kk, xx + w * kk, ytop, "sym")
            c.fit(xx + w * kk / 2, ytop - h * kk / 2 + 0.7, t, 1.05, w * kk - 0.3, "mc", "func", True)
            c.fit(xx + w * kk / 2, ytop - h * kk / 2 - 0.9, s, 0.95, w * kk - 0.3, "mc", "func")
            xx += w * kk + 6 * kk
        c.ln(x0 - 0.8, ytop - ks[0][3] * kk / 2, x1 + 0.8, ytop - ks[0][3] * kk / 2, DIN)
        if q:
            t, s, w, h = q[0]
            yq = ytop - ks[0][3] * kk
            c.rect(cx - tw / 2, yq - h * kk, cx - tw / 2 + w * kk, yq, "sym")
            c.fit(cx - tw / 2 + w * kk / 2, yq - h * kk / 2 + 0.6, t, 1.0, w * kk - 0.3, "mc", "func", True)
            c.fit(cx - tw / 2 + w * kk / 2, yq - h * kk / 2 - 0.9, s, 0.9, w * kk - 0.3, "mc", "func")
        return
    if kind in ("terms", "relays", "plc"):
        unit = (it.get("unit") or 6.2) * kk
        if kind == "terms":
            unit = 6.2 * kk if "MOTOR" not in it["label"] else unit / 4
        n = max(1, int(it["w"] * kk / max(0.35, unit)))
        step = (x1 - x0) / n
        for j in range(min(n, 160)):
            c.rect(x0 + j * step, y0, x0 + (j + 1) * step, y1, "sym")
        c.ln(x0 - 0.8, (y0 + y1) / 2, x1 + 0.8, (y0 + y1) / 2, DIN)
        c.fit((x0 + x1) / 2, y0 - 1.8, it["label"], 1.2, max(8.0, x1 - x0), "mc", "func", True)
        return
    c.rect(x0, y0, x1, y1, "sym")
    c.ln(x0 - 0.8, (y0 + y1) / 2, x1 + 0.8, (y0 + y1) / 2, DIN) if kind in ("mcb", "relay", "smps", "comm", "meter") else None
    lab = it["label"]
    if (x1 - x0) < 6 and (y1 - y0) > 8:
        c.tx((x0 + x1) / 2, (y0 + y1) / 2, lab, min(1.2, (x1 - x0) * 0.55), "mc", "func", True, rot=90)
    else:
        c.fit((x0 + x1) / 2, (y0 + y1) / 2 + (0.9 if it.get("sub") else 0), lab, 1.3, x1 - x0 - 0.5, "mc", "func", True)
        if it.get("sub") and (y1 - y0) > 5:
            c.fit((x0 + x1) / 2, (y0 + y1) / 2 - 1.2, it["sub"], 1.0, x1 - x0 - 0.5, "mc", "func")


def terminal_legend(panel):
    """'X0 - INCOMING SUPPLY' ... for the terminals this panel really has (WTT-0871 inner GA legend)"""
    d = panel.get("design") or {}
    import elec_plc as ep
    jb = ep.is_jb(panel)
    sigs = d.get("io") or []
    rtu = (d.get("comm") or {}).get("rtu") or []
    out = []
    if jb:
        out += [("X1", "DIGITAL INPUTS"), ("X2", "DIGITAL OUTPUTS"), ("X3", "ANALOG INPUTS")]
        if any(s["io"] == "AO" for s in sigs):
            out.append(("X4", "ANALOG OUTPUTS"))
        if rtu:
            out.append(("X5", "RS485 CONNECTIONS"))
        if any((i.get("kind") in ANALYSERS) for i in panel.get("instruments") or []):
            out.append(("X6", "TRANSMITTER BOX"))
        if any(s.get("src") == "valve" for s in sigs):
            out.append(("X7", "ELECTRO VALVE"))
        out += [("X8", "24VDC"), ("X9", "230VAC")]
        return out
    out.append(("X0", "INCOMING SUPPLY"))
    if panel.get("feeders"):
        out.append(("X1", "MOTORS"))
    if any(f.get("thermistor") for f in panel.get("feeders") or []):
        out.append(("X2", "THERMISTOR"))
    if any(s["io"] in ("AI", "AO") and s.get("src") == "field" for s in sigs):
        out.append(("X3", "INSTRUMENTS"))
    out += [("X4", "24VDC"), ("X5", "230VAC")]
    if rtu:
        out.append(("X6", "FLOW METER / RS485"))
    return out


def draw_ga_in(c, panel, meta):
    d = panel["design"]
    sz = d["size"]
    plates = sz.get("plates") or []
    if not plates:
        c.tx(40, 200, "Components do not fit - see notes on the PANEL OUTER GA / workbook", 2.0, "ml", "xref")
        return
    secs = sz["sections"]
    W = sum(secs)
    H = sz["h"]
    k = min(262.0 / W, 204.0 / H)                              # leaves room for PANEL-n under the page header
    ox = 34.0 + (262.0 - W * k) / 2
    oy = 58.0
    x = ox
    inc = panel.get("incomer") or {}
    bus_note = None
    for i, (s, pl) in enumerate(zip(secs, plates)):
        c.rect(x, oy, x + s * k, oy + H * k, "sym", 35)                    # section outline
        px = x + (s - pl["w"]) / 2 * k
        py = oy + (H - pl["h"]) / 2 * k
        c.rect(px, py, px + pl["w"] * k, py + pl["h"] * k, (225, 90, 150))   # mounting plate
        sd, du = pl.get("side", 80), pl.get("duct", 60)
        # side ducts, written short as on the 0871 inner GA ('60X60')
        for xa in (8.0, pl["w"] - 8.0 - sd):
            c.rect(px + xa * k, py + (pl["ymin"] - 20) * k, px + (xa + sd) * k, py + (pl["h"] - 30) * k, "rating")
            if sd * k > 2.2:
                c.tx(px + (xa + sd / 2) * k, py + (pl["h"] / 2) * k, f"{int(sd)}X100", min(1.6, sd * k * 0.5), "mc", "func", rot=90)
        # horizontal ducts
        xl_d = pl["bus"]["x1"] + 10 if pl.get("bus") else 8.0 + sd     # busbar chamber on the left of the incomer section
        xr = pl["w"] - 8.0 - sd
        ducts = sorted(pl.get("ducts") or [], reverse=True)
        for yd in ducts:
            c.rect(px + xl_d * k, py + (yd - du / 2) * k, px + xr * k, py + (yd + du / 2) * k, "rating")
            c.fit(px + ((xl_d + xr) / 2) * k, py + yd * k, f"{int(du)}X100", min(1.6, du * k * 0.6), (xr - xl_d) * k - 1.0, "mc", "func")
        # row heights between the ducts (left of the plate)
        edges = [py + (yd - du / 2) * k for yd in ducts] + [py + (pl["ymin"] - 20) * k]
        tops = [py + (yd + du / 2) * k for yd in ducts]
        for ya, yb in zip(edges, tops[1:] + [None]):
            if yb is None:
                yb = py + (pl["ymin"] - 20) * k
            if ya - yb > 3.0:
                _dim(c, px - 5.0, yb, px - 5.0, ya, f"{int(round((ya - yb) / k / 5.0) * 5)} mm", "v")
        for it in pl["items"]:
            _item_ga(c, it, px, py, k)
        # busbar chamber
        if pl.get("bus"):
            b = pl["bus"]
            bx0, bx1 = px + b["x0"] * k, px + b["x1"] * k
            yb0, yb1 = py + (pl["ymin"] + 60) * k, py + (pl["h"] - 120) * k
            c.rect(bx0, yb0 - 4, bx1, yb1 + 4, "rating")
            n = 3                                                       # R Y B only - no neutral bar (2026-11-16)
            for j, (col, nm) in enumerate((((215, 40, 40), "R"), ((230, 165, 0), "Y"), ((40, 110, 235), "B"))):
                xx = bx0 + (bx1 - bx0) * (j + 0.7) / (n + 0.4)
                w = max(0.8, b["size"][0] * k)
                c.fill(xx - w / 2, yb0, xx + w / 2, yb1, col)
                c.tx(xx, yb1 + 2.2, nm, 1.3, "mc", "func", True)
            c.tx((bx0 + bx1) / 2, yb0 - 6.0, "R Y B BUSBAR", 1.2, "mc", "func", True)
            L = int(round((pl["h"] - 180 - pl["ymin"]) / 10.0) * 10)
            bus_note = (L, b["size"])
        # earth busbar along the bottom of every section
        ye = py + (pl["ymin"] + 25) * k
        c.fill(px + 20 * k, ye, px + (pl["w"] - 20) * k, ye + max(0.8, 25 * k), (0, 160, 70))
        c.tx(px + pl["w"] * k / 2, ye + max(0.8, 25 * k) + 1.6, "EARTH BUSBAR", 1.2, "mc", "func", True)
        c.tx(px + pl["w"] * k / 2, py + 6 * k + 1.2, "CABLE ENTRY / GLAND PLATE", 1.0, "mc", "rating")
        _dim(c, x, oy - 6.0, x + s * k, oy - 6.0, f"{s} mm", "h")
        c.tx(x + s * k / 2, oy + H * k + 3.0, f"PANEL-{i + 1}", 1.6, "mc", "func", True)
        x += s * k
    if len(secs) > 1:
        _dim(c, ox, oy - 13.0, ox + W * k, oy - 13.0, f"{W} mm", "h")
    _dim(c, ox - 12.0, oy, ox - 12.0, oy + H * k, f"{H} mm", "v")
    # terminal legend (0871) and the busbar notes of the big panels
    nx0, nx1 = 304.0, 404.0
    y = 262.0
    for tg, txt in terminal_legend(panel):
        c.tx(nx0, y, f"{tg} - {txt}", 2.0, "ml", "text")
        y -= 7.0
    notes = []
    if bus_note:
        L, (bw, bt) = bus_note
        notes += [f"R Y B BUSBAR LENGTH- {L}L X {bw}W X {bt}H"]
    du = plates[0].get("duct", 60)
    sd = plates[0].get("side", 80)
    notes += [f"EARTH BUSBAR LENGTH- {W - 100}L X 25W X 3H", "DIN RAIL- 35W X 7.5H",
              f"CABLE DUCT- {int(du)}W X 100H, {int(sd)}W X 100H (SIDE)", f"INCOMER {inc.get('text') or ''}" if inc.get("text") and panel.get("feeders") else "",
              "MOUNTING PLATE- 2.0 MM GI", "PANEL- RAL7035, PLINTH RAL7022" if sz["mount"] == "FM" else "PANEL- RAL7035"]
    notes = [n for n in notes if n]
    ny1 = min(y - 6.0, 150.0)
    ny0 = ny1 - 4.6 * len(notes) - 3.0
    c.rect(nx0, ny0, nx1, ny1, (40, 110, 235), 35)
    for i, s in enumerate(notes):
        c.fit(nx0 + 2.5, ny1 - 3.8 - i * 4.6, s, 1.6, nx1 - nx0 - 4.0, "ml", "func")
    c.tx(14 + 8.0, 276.0, f"PANEL SIZE: {sz['text']}  -  INNER GA", 2.0, "ml", "func", True)


# ------------------------------------------------------------------------------------------------ junction box (WTT-0871 JB-1..5)
JB_DESC = {"jb_inc": "INCOMING SUPPLY", "jb_plc": "PLC CONNECTION", "valves": "PNEUMATIC VALVES", "flowm": "FLOW METERS",
           "xmit": "TRANSMITTER BOX"}
PAGE_DESC.update(JB_DESC)
SHEET_KIND.update({"jb_inc": "INCOMING", "jb_plc": "PLC", "valves": "VALVES", "flowm": "FLOW METERS", "xmit": "TRANSMITTER"})


def _io_pages(plc):
    out = []
    for c in plc.get("cards") or []:
        for io, sigs in (c.get("osigs") or {}).items():
            n = (c.get("onboard") or {}).get(io, 0)
            if n <= 0:
                continue
            for k in range(0, n, CH_PER_PAGE[io]):
                out.append(dict(kind=io.lower(), card=c, io=io, chans=list(range(k, min(n, k + CH_PER_PAGE[io]))), sigs=sigs,
                                note=f"-A{c['no']} {c['code']} ON-BOARD {io}"))
        if c["kind"] in CH_PER_PAGE:
            for k in range(0, c["ch"], CH_PER_PAGE[c["kind"]]):
                out.append(dict(kind=c["kind"].lower(), card=c, io=c["kind"], chans=list(range(k, min(c["ch"], k + CH_PER_PAGE[c["kind"]]))),
                                sigs=c["sigs"], note=f"-A{c['no']} {c['code']}"))
    return out


def jb_analysers(panel):
    """pH / ORP / DO / conductivity ... sensors of the box: they sit on a multi-channel transmitter (0871 TRANSMITTER BOX)"""
    import elec_plc as ep
    out = []
    for ins in panel.get("instruments") or []:
        kind = ins.get("kind") or ep.kind_of(ins.get("desc"), ins.get("tag"))
        if kind in ANALYSERS:
            for t in ep.expand_tags(ins.get("tag"), ins.get("qty") or 1):
                out.append(dict(tag=t, desc=ins.get("desc") or ep.INSTR[kind][1], kind=kind))
    return out


def jb_page_plan(panel):
    """pages of a junction box after the inner GA (WTT-0871 JB-1): PLC ARRANGEMENT, INCOMING SUPPLY, PLC CONNECTION,
    the I/O cards, PNEUMATIC VALVES, FLOW METERS, TRANSMITTER BOX"""
    d = panel.get("design") or {}
    plc = d.get("plc") or {}
    has_plc = bool(plc) and plc.get("role") != "none" and not d.get("error") and plc.get("cards")
    out = []
    if has_plc:
        out.append(dict(kind="plc_arr", note=f"{plc.get('family_name', '')} - {len(plc.get('cards') or [])} modules"))
    out.append(dict(kind="jb_inc", note="24VDC / 230VAC FROM THE MAIN PANEL, -X8 -1F1 -1F2"))
    if has_plc:
        head = plc["cards"][0]
        out.append(dict(kind="jb_plc", note=f"-A{head['no']} {head['code']} L+ / M, ETHERNET SWITCH"))
        out += _io_pages(plc)
    valves = [s for s in d.get("io") or [] if s["io"] == "DO" and s.get("src") == "valve"]
    for i in range(0, len(valves), 10):
        part = valves[i:i + 10]
        out.append(dict(kind="valves", part=part, first=i, note=", ".join(s["tag"] for s in part)))
    rtu = [n for n in (d.get("comm") or {}).get("rtu") or [] if n.get("kind") not in ANALYSERS]   # analysers -> transmitter box
    for i in range(0, len(rtu), 4):
        part = rtu[i:i + 4]
        out.append(dict(kind="flowm", part=part, first=i, note=", ".join(n["tag"] for n in part)))
    an = jb_analysers(panel)
    if an:
        out.append(dict(kind="xmit", part=an, note=", ".join(a["tag"] for a in an)))
    return out


def draw_jb_inc(c, panel, goto):
    """INCOMING SUPPLY of a JB (0871 JB-1 page 4): 24 V DC (3x1.5 RD BK GNYE) -> -X8:1/101 -> -1F1 10 A -> L+ / M / PE
    arrows to the PLC CONNECTION page; 230 V AC (3x0.5) -> -1F2 6 A -> Ph / Ne / 1PE arrows to the TRANSMITTER BOX page"""
    main = goto.get("main_panel") or "MAIN PANEL"
    nxt, xm = goto.get("jb_plc") or (goto.get("io_pages") or [None])[0], goto.get("xmit")
    for grp, xs, keys, cores, cab, fuse, amps, names, ys, tgt, txt in (
            (0, (60.0, 76.0, 92.0), ("R", "B", "PE"), ("RD", "BK", "GNYE"), "3x1.5 mm²", "-1F1", "10A", ("L+", "M", "PE"), (256.0, 250.0, 244.0), nxt, "24VDC"),
            (1, (170.0, 186.0, 202.0), ("R", "N", "PE"), ("RD", "BK", "GNYE"), "3x0.5 mm²", "-1F2", "6A", ("Ph", "Ne", "1PE"), (226.0, 220.0, 214.0), xm, "230VAC")):
        for x, k, core, nm in zip(xs, keys, cores, names):
            c.circle(x, 70.0, 0.9, k)
            c.tx(x + 1.4, 70.0, {"L+": "+", "M": "-", "PE": "PE", "Ph": "+", "Ne": "-", "1PE": "1PE"}[nm], 1.1, "ml", "rating")
            c.ln(x, 70.9, x, 100.0, k)
            c.tx(x + 0.4, 102.6, core, 0.8, "ml", k)
            c.ln(x - 1.0, 99.0, x + 1.0, 101.0, "sym")
        c.ln(xs[0] - 6.0, 100.0, xs[-1] + 6.0, 100.0, "sym")
        c.tx(xs[0] - 7.0, 101.5, cab, 1.6, "mr", "rating")
        for x, k in zip(xs[:2], keys[:2]):
            c.ln(x, 100.0, x, 150.0, k)
        S._switch(c, list(xs[:2]), list(keys[:2]), 160.0, 150.0, "F", fuse, amps)
        for x, k, no in zip(xs[:2], keys[:2], ("1", "101")):
            c.ln(x, 160.0, x, 189.2, k)
            c.circle(x, 190.0, 0.8, k)
            c.tx(x + 1.2, 190.0, no if grp == 0 else ("11" if no == "1" else "111"), 1.0, "ml", "rating")
            c.ln(x, 190.8, x, 200.0, k)
        c.tx(xs[0] - 2.0, 190.0, "-X8" if grp == 0 else "-X9", 1.6, "mr", "tag", True)
        c.ln(xs[2], 100.0, xs[2], 200.0, "PE")
        for x, k, nm, y in zip(xs, keys, names, ys):
            c.pl([(x, 200.0), (x, y), (372.0, y)], color=k)
            S._arrow_r(c, 372.0, y, k, nm, f"{tgt}.0" if tgt else None, tgt)
        c.tx((xs[0] + xs[-1]) / 2, 58.0, f"{txt} FROM", 1.7, "mc", "func", True)
        c.fit((xs[0] + xs[-1]) / 2, 54.0, main.upper(), 1.7, 70.0, "mc", "func", True)


def draw_jb_plc(c, panel, goto):
    """PLC CONNECTION (0871 JB-1 page 5): L+ / M / PE rails, -X8:2/102 -> -F1 / -F2 2 A -> coupler 1L+ 1M 2L+ 2M, P1R / P2R
    Ethernet to the TSW030 switch (ports to the main panel, flow meters, transmitter box), switch + / - / PE"""
    d = panel["design"]
    plc = d["plc"]
    head = plc["cards"][0]
    prev, nxt = goto.get("jb_inc"), (goto.get("io_pages") or [None])[0]
    for y, nm, k in ((258.0, "L+", "R"), (253.0, "M", "B"), (248.0, "PE", "PE")):
        S._arrow_l(c, RAIL_X0, y, k, nm, f"{prev}.8" if prev else None, prev)
        c.ln(RAIL_X0, y, RAIL_X1, y, k, 40)
        S._arrow_r(c, RAIL_X1, y, k, nm, f"{nxt}.0" if nxt else None, nxt)
    bx0, by0, bx1, by1 = 70.0, 128.0, 236.0, 176.0
    for x, k, no, fz in ((100.0, "R", "2", "-F1"), (118.0, "B", "102", "-F2")):
        c.dot(x, 258.0 if k == "R" else 253.0, 0.45, k)
        c.ln(x, 258.0 if k == "R" else 253.0, x, 228.8, k)
        c.circle(x, 228.0, 0.8, k)
        c.tx(x + 1.2, 228.0, no, 1.0, "ml", "rating")
        c.ln(x, 227.2, x, 212.0, k)
        S._fuse(c, x, 212.0, 204.0, fz, "2A")
        c.ln(x, 204.0, x, by1 + 0.8, k)
    c.tx(98.0, 228.0, "-X8", 1.6, "mr", "tag", True)
    c.rect(bx0, by0, bx1, by1, "sym", 25)
    for dx, dy in ((-4, -4), (4, 4)):
        pass
    c.ln(bx0 - 4, by0 - 4, bx1 + 4, by0 - 4, "sym", dashed=True)
    c.ln(bx0 - 4, by1 + 4, bx1 + 4, by1 + 4, "sym", dashed=True)
    c.ln(bx0 - 4, by0 - 4, bx0 - 4, by1 + 4, "sym", dashed=True)
    c.ln(bx1 + 4, by0 - 4, bx1 + 4, by1 + 4, "sym", dashed=True)
    c.tx(bx0 - 6.0, by1 - 2.0, f"-A{head['no']}", 2.2, "mr", "tag", True)
    for x, nm in ((100.0, "1L+:"), (118.0, "1M:"), (136.0, "2L+:"), (154.0, "2M:"), (196.0, "P1R"), (216.0, "P2R")):
        c.circle(x, by1, 0.8, "sym")
        c.tx(x, by1 - 3.0, nm, 1.0, "mc", "rating")
    c.tx(127.0, by1 - 6.0, "-X80 24VDC", 1.0, "mc", "rating")
    c.tx(206.0, by1 - 6.0, "-X1 PROFINET / ETHERCAT", 1.0, "mc", "rating")
    c.tx((bx0 + bx1) / 2, (by0 + by1) / 2 - 2.0, head["code"], 3.2, "mc", "text", True)
    c.fit((bx0 + bx1) / 2, by0 + 4.0, head.get("erp") or "", 1.2, bx1 - bx0 - 6.0, "mc", "rating")
    c.tx(bx1 - 3.0, by0 + 9.0, (plc.get("family_name") or "").split(" ")[0].upper(), 2.0, "mr", "text", True)
    # Ethernet switch
    sx0, sx1 = 262.0, 400.0
    c.rect(sx0, by0, sx1, by1, "sym", 25)
    c.ln(sx0 - 4, by0 - 4, sx1 + 4, by0 - 4, "sym", dashed=True)
    c.ln(sx0 - 4, by1 + 4, sx1 + 4, by1 + 4, "sym", dashed=True)
    c.ln(sx0 - 4, by0 - 4, sx0 - 4, by1 + 4, "sym", dashed=True)
    c.ln(sx1 + 4, by0 - 4, sx1 + 4, by1 + 4, "sym", dashed=True)
    c.tx((sx0 + sx1) / 2, (by0 + by1) / 2 - 2.0, "TSW030", 3.2, "mc", "text", True)
    c.tx((sx0 + sx1) / 2, by0 + 4.0, "ETHERNET SWITCH 8 PORT 24VDC", 1.2, "mc", "rating")
    ports = [sx0 + 8.0 + i * 11.0 for i in range(8)]
    for i, x in enumerate(ports):
        c.circle(x, by1, 0.8, "sym")
        c.tx(x, by1 - 3.0, f"{i + 1}:", 1.0, "mc", "rating")
    for x, nm, k, yr, no in ((366.0, "+", "R", 258.0, "3"), (378.0, "-", "B", 253.0, "103"), (390.0, "PE", "PE", 248.0, "PE")):
        c.circle(x, by1, 0.8, "sym")
        c.tx(x, by1 - 3.0, nm, 1.0, "mc", "rating")
        c.ln(x, by1 + 0.8, x, 227.2 if nm != "PE" else yr, k)
        if nm != "PE":
            c.circle(x, 228.0, 0.8, k)
            c.tx(x + 1.2, 228.0, no, 1.0, "ml", "rating")
            c.ln(x, 228.8, x, yr, k)
        c.dot(x, yr, 0.45, k)
    c.tx(364.0, 228.0, "-X8", 1.6, "mr", "tag", True)
    # Ethernet lines: P1R -> port 1; port 2 -> main panel; port 3 -> flow meters; port 4 -> transmitter box
    c.pl([(196.0, by1 + 0.8), (196.0, 196.0), (ports[0], 196.0), (ports[0], by1 + 0.8)], color=(30, 110, 220))
    c.tx(240.0, 198.0, "ETHERNET CABLE", 1.1, "mc", (30, 110, 220))
    main = goto.get("main_panel") or "MAIN PANEL"
    c.pl([(ports[1], by1 + 0.8), (ports[1], 206.0), (250.0, 206.0)], color=(30, 110, 220))
    S._arrow_l(c, 250.0, 206.0, "sym", f"TO {main.upper()}", None, None)
    if goto.get("flowm"):
        c.pl([(ports[2], by1 + 0.8), (ports[2], 212.0), (250.0, 212.0)], color=(30, 110, 220))
        S._arrow_l(c, 250.0, 212.0, "sym", "FLOW METERS RS485-ETH", f"{goto['flowm']}.1", goto["flowm"])
    if goto.get("xmit"):
        c.pl([(ports[3], by1 + 0.8), (ports[3], 218.0), (250.0, 218.0)], color=(30, 110, 220))
        S._arrow_l(c, 250.0, 218.0, "sym", "TRANSMITTER BOX", f"{goto['xmit']}.1", goto["xmit"])
    ip = plc.get("ip") or d.get("ip")
    if ip:
        c.tx(bx0, by0 - 8.0, f"IP ADDRESS {ip}", 1.6, "ml", "func", True)
    c.tx(X0 + 10, 270.0, f"PLC CONNECTION  -A{head['no']} {head['code']}  -  {plc.get('bus', '')}", 2.0, "ml", "func", True)


def draw_valves(c, p, panel, goto):
    """PNEUMATIC VALVES (0871 JB-1 page 15): L+ -> -SRVn 11/14 (coil on the DO page) -> -X2 -> solenoid -> -X2 -> M"""
    part, first, no = p["part"], p.get("first", 0), p["no"]
    pages = goto.get("valve_pages") or []
    i_pg = pages.index(no) if no in pages else 0
    prev = pages[i_pg - 1] if i_pg > 0 else (goto.get("io_pages") or [None])[-1]
    nxt = pages[i_pg + 1] if i_pg + 1 < len(pages) else goto.get("flowm")
    xl, xr = X0 + 14.0, X1 - 34.0
    for y, nm, k in ((236.0, "L+", "R"), (96.0, "M", "B")):
        S._arrow_l(c, xl, y, k, nm, f"{prev}.9" if prev else None, prev)
        c.circle(xl + 6.0, y, 0.8, k)
        c.tx(xl + 6.0, y + 2.4, "-X8", 1.1, "mc", "tag", True)
        c.tx(xl + 7.2, y - 1.6, "14" if nm == "L+" else "114", 0.9, "ml", "rating")
        c.ln(xl, y, xr, y, k, 35)
        S._arrow_r(c, xr, y, k, nm, f"{nxt}.0" if nxt else None, nxt)
    for i, s in enumerate(part):
        k = first + i + 1
        xc = X0 + i * COLW + COLW / 2.0
        c.dot(xc, 236.0, 0.5, "R")
        c.ln(xc, 236.0, xc, 218.0, "sym")
        dp = goto.get("do_of_valve", {}).get(k)
        _no_ctrl(c, xc, 218.0, 206.0, f"SRV{k}", f"{dp[0]}.{dp[1]}" if dp else None)
        c.ln(xc, 206.0, xc, 188.8, "sym")
        c.circle(xc, 188.0, 0.8, "sym")
        c.tx(xc - 1.6, 188.0, "-X2", 1.3, "mr", "tag", True)
        c.tx(xc + 1.2, 188.0, f"{90 + k}", 1.0, "ml", "rating")
        c.ln(xc, 187.2, xc, 164.0, "sym")
        c.rect(xc - 4.5, 156.0, xc + 4.5, 164.0, "sym")
        c.tx(xc + 5.0, 165.2, "x1", 0.95, "ml", "rating")
        c.tx(xc + 5.0, 154.6, "x2", 0.95, "ml", "rating")
        c.tx(xc - 5.5, 161.0, s["tag"], 1.5, "mr", "tag", True)
        c.tx(xc - 5.5, 158.0, "SOLENOID", 0.9, "mr", "rating")
        c.ln(xc + 4.5, 160.0, xc + 8.0, 160.0, "sym")                      # valve body
        c.pl([(xc + 8.0, 157.0), (xc + 8.0, 163.0), (xc + 12.0, 157.0), (xc + 12.0, 163.0)], True, "sym")
        c.ln(xc, 156.0, xc, 128.8, "sym")
        c.circle(xc, 128.0, 0.8, "sym")
        c.tx(xc + 1.2, 128.0, f"{120 + k}", 1.0, "ml", "rating")
        c.ln(xc, 127.2, xc, 96.0, "sym")
        c.dot(xc, 96.0, 0.5, "B")
        c.tx(xc, 84.0, s["tag"], 1.5, "mc", "func", True)
        c.tx(xc, 81.0, "VALVE OPEN", 1.3, "mc", "func")
        if dp:
            c.link(xc - 8.0, 200.0, xc + 8.0, 224.0, dp[0])


def draw_flowm(c, p, panel, goto):
    """FLOW METERS (0871 JB-1 page 17): M / L+ / PE rails, per meter 2 A fuses -> -X5 -> EMFM (+ - 22 23 RTU) -> RS485 A / B
    on -X5 -> RS485 TO ETH converter (120 ohm termination) -> Ethernet to the switch"""
    part, first, no = p["part"], p.get("first", 0), p["no"]
    pages = goto.get("flowm_pages") or []
    i_pg = pages.index(no) if no in pages else 0
    prev = pages[i_pg - 1] if i_pg > 0 else (goto.get("valve_pages") or goto.get("io_pages") or [None])[-1]
    nxt = pages[i_pg + 1] if i_pg + 1 < len(pages) else goto.get("xmit")
    for y, nm, k in ((258.0, "M", "B"), (253.0, "L+", "R"), (248.0, "PE", "PE")):
        S._arrow_l(c, RAIL_X0 + 60.0, y, k, nm, f"{prev}.9" if prev else None, prev)
        c.ln(RAIL_X0 + 60.0, y, RAIL_X1, y, k, 40)
        S._arrow_r(c, RAIL_X1, y, k, nm, f"{nxt}.0" if nxt else None, nxt)
    # converter
    cx0, cy0, cx1, cy1 = 64.0, 128.0, 110.0, 166.0
    c.rect(cx0, cy0, cx1, cy1, "sym", 35)
    c.tx((cx0 + cx1) / 2, (cy0 + cy1) / 2, "RS485 TO ETH", 1.8, "mc", "text", True)
    for x, nm, k, yr, tno in ((74.0, "+", "R", 253.0, "14"), (100.0, "-", "B", 258.0, "114")):
        c.circle(x, cy1, 0.8, "sym")
        c.tx(x, cy1 - 3.0, nm, 1.2, "mc", "rating")
        c.ln(x, cy1 + 0.8, x, 229.2, k)
        c.circle(x, 230.0, 0.8, k)
        c.tx(x + 1.2, 230.0, tno, 1.0, "ml", "rating")
        c.ln(x, 230.8, x, yr, k)
        c.dot(x, yr, 0.45, k)
    c.tx(72.0, 230.0, "-X8", 1.4, "mr", "tag", True)
    for x, nm in ((74.0, "A"), (100.0, "B")):
        c.circle(x, cy0, 0.8, "sym")
        c.tx(x, cy0 + 2.4, nm, 1.2, "mc", "rating")
    ya, yb = 100.0, 94.0
    c.pl([(74.0, cy0 - 0.8), (74.0, ya)], color="sym")
    c.pl([(100.0, cy0 - 0.8), (100.0, yb)], color="sym")
    xs_last = 150.0 + 70.0 * (len(part) - 1) + 16.0
    c.ln(74.0, ya, xs_last, ya, "sym", 30)
    c.ln(100.0, yb, xs_last, yb, "sym", 30)
    c.tx(60.0, ya, "RS485 A", 1.2, "mr", "rating")
    c.tx(60.0, yb, "RS485 B", 1.2, "mr", "rating")
    jp = goto.get("jb_plc")
    S._arrow_l(c, cx0 - 8.0, (cy0 + cy1) / 2, "sym", "TO TSW030", f"{jp}.6" if jp else None, jp)
    c.tx(cx0 - 10.0, (cy0 + cy1) / 2 + 3.0, "ETHERNET CABLE", 1.0, "mr", (30, 110, 220))
    ip = (panel.get("design") or {}).get("rtu_ip")
    c.tx(cx0, cy1 + 4.0, f"IP {ip}" if ip else "MODBUS RTU 9600 8E1 -> MODBUS TCP", 1.1, "ml", "rating")
    for i, nd in enumerate(part):
        k = first + i + 1
        x = 150.0 + 70.0 * i
        xp, xm_, xpe = x, x + 16.0, x + 32.0
        for xx, kk, yr, fz, tno in ((xp, "R", 253.0, f"-F{2 * k + 7}", f"{14 + k}"), (xm_, "B", 258.0, f"-F{2 * k + 8}", f"{114 + k}")):
            c.dot(xx, yr, 0.45, kk)
            c.ln(xx, yr, xx, 236.0, kk)
            S._fuse(c, xx, 236.0, 228.0, fz, "2A")
            c.ln(xx, 228.0, xx, 218.8, kk)
            c.circle(xx, 218.0, 0.8, kk)
            c.tx(xx + 1.2, 218.0, f"{210 + k}" if kk == "R" else f"{220 + k}", 1.0, "ml", "rating")
            c.ln(xx, 217.2, xx, 180.0, kk)
        c.tx(xp - 2.0, 218.0, "-X5", 1.3, "mr", "tag", True)
        c.dot(xpe, 248.0, 0.45, "PE")
        c.ln(xpe, 248.0, xpe, 218.8, "PE")
        c.circle(xpe, 218.0, 0.8, "PE")
        c.tx(xpe + 1.2, 218.0, f"PE{k}", 1.0, "ml", "rating")
        c.pl([(xpe, 217.2), (xpe, 206.0), (xm_ + 6.0, 206.0)], color="PE")
        for xx in (xp - 4.0, xm_ + 6.0):                                     # shield loop
            pass
        c.ln(xp - 5.0, 204.0, xm_ + 6.0, 204.0, "sym", dashed=True)
        c.ln(xp - 5.0, 208.0, xm_ + 6.0, 208.0, "sym", dashed=True)
        # meter box
        c.rect(xp - 8.0, 150.0, xm_ + 8.0, 180.0, "sym", 30)
        c.tx(xp - 8.0, 182.0, nd["tag"], 1.6, "ml", "tag", True)
        for xx, nm in ((xp, "+"), (xm_, "-")):
            c.circle(xx, 180.0, 0.8, "sym")
            c.tx(xx, 176.6, nm, 1.1, "mc", "rating")
        c.rect(x + 3.0, 160.0, x + 13.0, 170.0, "sym")
        c.ln(x + 3.0, 160.0, x + 13.0, 170.0, "sym")
        c.tx(x + 4.0, 162.0, "F", 1.3, "ml", "sym")
        c.tx(x + 8.0, 156.0, "RTU", 1.0, "mc", "rating")
        for xx, nm, yt in ((xp, "22", 150.0), (xm_, "23", 150.0)):
            c.circle(xx, yt, 0.8, "sym")
            c.tx(xx, yt + 2.4, nm, 1.0, "mc", "rating")
            c.ln(xx, yt - 0.8, xx, 120.8, "sym")
            c.circle(xx, 120.0, 0.8, "sym")
            c.tx(xx + 1.2, 120.0, f"{230 + k}" if nm == "22" else f"{240 + k}", 1.0, "ml", "rating")
        c.tx(xp - 2.0, 120.0, "-X5", 1.3, "mr", "tag", True)
        c.ln(xp, 119.2, xp, ya, "sym")
        c.ln(xm_, 119.2, xm_, yb, "sym")
        c.dot(xp, ya, 0.45)
        c.dot(xm_, yb, 0.45)
        if i == 0 and first == 0:                                            # 120 ohm termination at the first node
            c.rect(xp + 4.0, 109.0, xp + 12.0, 112.0, "sym")
            c.pl([(xp, 110.5), (xp + 4.0, 110.5)], color="sym")
            c.pl([(xp + 12.0, 110.5), (xm_, 110.5)], color="sym")
            c.tx(xp + 8.0, 114.0, "120Ω", 1.0, "mc", "rating")
        _vtext(c, x + 8.0, 84.0, [nd["tag"], (nd.get("desc") or "FLOW METER")[:24]], color="func")
    c.tx(X0 + 10, 270.0, "FLOW METERS - MODBUS RTU ON RS485, 2C x 0.75 SQMM TWISTED PAIR SHIELDED, 120 OHM BOTH ENDS", 1.6, "ml", "func", True)


def draw_xmit(c, p, panel, goto):
    """TRANSMITTER BOX (0871 JB-1 page 18): Ph / Ne / 1PE -> -F17 / -F18 5 A -> -X6 -> multi-channel transmitter
    (Ethernet to the switch) with the analyser sensors on its channels"""
    part = p["part"]
    inc = goto.get("jb_inc")
    xs = (120.0, 132.0, 144.0)
    for x, nm, k, y in zip(xs, ("Ph", "Ne", "1PE"), ("R", "N", "PE"), (258.0, 252.0, 246.0)):
        S._arrow_l(c, 60.0, y, k, nm, f"{inc}.8" if inc else None, inc)
        c.pl([(60.0, y), (x, y), (x, 236.0)], color=k)
    for x, k, fz in zip(xs[:2], ("R", "N"), ("-F17", "-F18")):
        S._fuse(c, x, 236.0, 228.0, fz, "5A")
        c.ln(x, 228.0, x, 200.8, k)
    c.ln(xs[2], 236.0, xs[2], 200.8, "PE")
    for x, k, no in zip(xs, ("R", "N", "PE"), ("251", "261", "PE1")):
        c.circle(x, 200.0, 0.8, k)
        c.tx(x + 1.2, 200.0, no, 1.0, "ml", "rating")
        c.ln(x, 199.2, x, 180.8, k)
    c.tx(xs[0] - 2.0, 200.0, "-X6", 1.6, "mr", "tag", True)
    bx0, by0, bx1, by1 = 90.0, 140.0, 180.0, 180.0
    c.rect(bx0, by0, bx1, by1, "sym", 35)
    for x, nm in ((104.0, ""), (120.0, "+"), (132.0, "-"), (144.0, "PE")):
        c.circle(x, by1, 0.8, "sym")
        c.tx(x + 1.2, by1 - 2.4, nm, 1.0, "ml", "rating")
    c.tx((bx0 + bx1) / 2, (by0 + by1) / 2 + 3.0, "TRANSMITTER", 2.2, "mc", "text", True)
    c.tx((bx0 + bx1) / 2, (by0 + by1) / 2 - 1.5, f"{max(4, len(part))} CHANNEL", 2.0, "mc", "text")
    jp = goto.get("jb_plc")
    c.pl([(104.0, by1 + 0.8), (104.0, 196.0), (70.0, 196.0)], color=(30, 110, 220))
    S._arrow_l(c, 70.0, 196.0, "sym", "TO TSW030", f"{jp}.6" if jp else None, jp)
    c.tx(72.0, 199.0, "ETHERNET CABLE", 1.0, "ml", (30, 110, 220))
    for i in range(max(4, len(part))):
        x = bx0 + 12.0 + i * 16.0
        c.circle(x, by0, 0.8, "sym")
        c.tx(x + 1.2, by0 + 2.0, str(i + 1), 1.0, "ml", "rating")
        if i < len(part):
            a = part[i]
            c.ln(x, by0 - 0.8, x, 120.0, "sym")
            c.rect(x - 2.5, 96.0, x + 2.5, 120.0, "sym")
            c.tx(x, 108.0, a["tag"], 1.3, "mc", "func", True, rot=90)
            _vtext(c, x + 8.0, 92.0, _split(a.get("desc") or "", 22), color="rating")
    c.tx(X0 + 10, 270.0, "TRANSMITTER BOX - ANALYSER SENSORS ON A MULTI-CHANNEL TRANSMITTER (MODBUS TCP TO THE PLC)", 1.6, "ml", "func", True)


def draw(c, p, panel, meta, goto):
    k = p["kind"]
    if k == "ctrl":
        draw_ctrl(c, p, panel, goto)
    elif k == "therm":
        draw_therm(c, p, panel, goto)
    elif k == "trafo":
        draw_trafo(c, panel, goto)
    elif k == "plc_arr":
        draw_plc_arr(c, panel)
    elif k == "plc_sup":
        draw_plc_sup(c, panel, goto)
    elif k in ("di", "do", "ai", "ao"):
        draw_io(c, p, panel, goto)
    elif k == "comm":
        draw_comm(c, panel, meta)
    elif k == "ga_out":
        draw_ga_out(c, panel, meta)
    elif k == "ga_in":
        draw_ga_in(c, panel, meta)
    elif k == "jb_inc":
        draw_jb_inc(c, panel, goto)
    elif k == "jb_plc":
        draw_jb_plc(c, panel, goto)
    elif k == "valves":
        draw_valves(c, p, panel, goto)
    elif k == "flowm":
        draw_flowm(c, p, panel, goto)
    elif k == "xmit":
        draw_xmit(c, p, panel, goto)
