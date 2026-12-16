"""WTT electrical starter calculation: motor list -> starter, switchgear and cable per feeder + panel incomer.

Follows the WTT "STARTER CALCULATION" workbook (ELECTRICAL DESIGN on the design share, e.g. WTT-0447 Bhilwara,
WTT-0675 Vishveswara, WTT-0805 Vardhman, MINI RO).  The selections below are the most common choices in 150 of those
workbooks (6069 motor rows, mined 2026-10-29 with scratch mine_starters.py):

  starter         DOL up to 5.5 kW, STAR-DELTA above (sheet note 1); VFD by application (HPP, boosters, MBR/UF
                  permeate & backwash, ...); SOFT starter only when chosen
  FLC             the data-sheet current when known, else WTT's usual value for the kW (FLC_415); 1-phase from P/(V.pf.eff)
  switchgear      per feeder as WTT's 2026 sets (WTT-0871 Guetermann EPLAN set + starter calculation, common-design
                  share `ELECTRICAL DESIGN\PROJECTS 2026 (ELECTRICAL)`): MPCB (motor protection circuit breaker,
                  GV2ME / GV3 range picked by the FLC, thermal + magnetic, 43/44 aux -> PLC "HEALTHY") in front of the
                  contactor, no separate overload relay.  MCB (300 % of FLC DOL, 250 % S-D / soft, 185 % VFD, next
                  standard, + overload relay) or MCCB (above 125 A, or chosen) when the engineer picks them (`sw`).
  contactor       Type-2 chart as WTT selects it (DOL_CONT, SD_CONT "MAIN-DELTA-STAR"), 230 V AC coil via a slim relay
  overload relay  only with an MCB / MCCB feeder: range around FLC (DOL) or 58 % of FLC (star-delta)
  cable           copper multicore by FLC (CABLE) written the WTT way "4G1.5"; star-delta = 2 runs; OD, PG gland at the
                  panel end and metric gland at the motor end from the cable size; thermistor cable 3G0.5 for submersibles
  panel incomer   160 % of the continuous load (duty motors; standby excluded), 200 % on small panels -> MCB up to
                  125 A, MCCB above (the two switchgear types of the WTT 2026 panels), with CTs + SELEC MFM384 energy
                  meter + RS485-Ethernet converter as on every WTT-0871 panel

Motor rows come from a saved costing-tool proposal (proposal_panels) or are typed in the Design Studio
"Electrical" page; every derived value can be overridden per row (keys ending in _sel).

CLI:  python -I elec_starter.py PROP-26-10-0065 [--out x.xlsx] [--json panels.json]
"""
import argparse
import collections
import datetime
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

STD_KW = [0.09, 0.12, 0.18, 0.25, 0.37, 0.55, 0.75, 1.1, 1.5, 2.2, 3, 3.7, 4, 5.5, 7.5, 9.3, 11, 15, 18.5, 22, 30, 37, 45, 55,
          75, 90, 110, 132, 160, 200, 250]
# WTT data-sheet full-load current at 415 V, 3-phase (mode of the mined workbooks, IEC motor table where WTT had few rows)
FLC_415 = {0.09: 0.4, 0.12: 0.5, 0.18: 0.5, 0.25: 0.72, 0.37: 1.1, 0.55: 1.6, 0.75: 1.8, 1.1: 2.6, 1.5: 3.2, 2.2: 4.7, 3: 6.4,
           3.7: 6.7, 4: 7.9, 5.5: 10.8, 7.5: 14.1, 9.3: 18, 11: 20.2, 15: 28, 18.5: 34.5, 22: 40, 30: 54, 37: 65, 45: 77,
           55: 97, 75: 128, 90: 153, 110: 190, 132: 228, 160: 276, 200: 342, 250: 428}
MCB_STD = [6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125]
MCCB_STD = [160, 200, 250, 320, 400, 630, 800, 1000, 1250, 1600]
INCOMER_STD = [16, 25, 32, 40, 63, 100, 125, 160, 200, 250, 320, 400, 630, 800, 1000, 1250, 1600, 2000, 2500]
CT_STD = [50, 100, 150, 200, 250, 300, 400, 500, 600, 800, 1000, 1250, 1600, 2000, 2500]
MCB_FACTOR = {"DOL": 3.0, "SD": 2.5, "SOFT": 2.5, "VFD": 1.85}
# MPCB setting ranges (Schneider GV2ME up to 32 A, GV3 to 80 A, GV4 100 A) as the WTT 2026 starter calculations pick them
MPCB_RANGES = [(0.1, 0.16), (0.16, 0.25), (0.25, 0.4), (0.4, 0.63), (0.63, 1), (1, 1.6), (1.6, 2.5), (2.5, 4), (4, 6.3),
               (6, 10), (9, 14), (13, 18), (17, 23), (20, 25), (24, 32), (30, 40), (37, 50), (48, 65), (56, 80), (70, 100)]
SW_KINDS = ("MPCB", "MCB", "MCCB")
ENERGY_METER = "SELEC MFM384-R-C-CE"
# contactor by motor kW (WTT-0871: 0.37-2.2 kW 9 A, 3.7-4.9 kW 12 A, 5.5 kW 18 A; WTT-1045: 18.5 kW 38 A, 22 kW 50 A)
DOL_CONT = [(2.2, 9), (4.9, 12), (7.5, 18), (11, 25), (15, 32), (18.5, 38), (22, 50), (30, 65), (37, 80), (45, 95),
            (55, 115), (75, 150), (90, 185), (110, 225), (132, 265), (160, 300)]
SD_CONT = [(5.5, "12-12-9"), (7.5, "25-25-7"), (15, "32-32-12"), (18.5, "40-40-32"), (22, "50-50-32"), (30, "65-65-40"),
           (45, "80-80-40"), (55, "110-110-40"), (75, "150-150-65"), (90, "185-185-95"), (110, "225-225-115"),
           (132, "265-265-150"), (160, "300-300-185"), (250, "400-400-225")]
OLR_RANGES = [(0.1, 0.16), (0.16, 0.25), (0.25, 0.4), (0.4, 0.63), (0.63, 1), (1, 1.6), (1.6, 2.5), (2.5, 4), (4, 6),
              (5.5, 8), (7, 10), (9, 13), (11, 16), (14, 20), (18, 25), (22, 32), (28, 40), (40, 50), (45, 63), (57, 70),
              (63, 80), (80, 104), (95, 120), (110, 140), (130, 170), (160, 200), (200, 250)]
# cable (sq mm, copper multicore) by the current one run carries - WTT 2026 sheets: 4G1.5 up to 4.7 A, 4G2.5 to 13 A
# (7.65 A RO feed pump, 10.2 A blower), 4G4 at 19 A, 4G6 at 26 A, 4G10 at 40 A; 1.5 sq mm is the smallest power cable
CABLE = [(4.7, 1.5), (13, 2.5), (20, 4), (28, 6), (40, 10), (54, 16), (66, 25), (80, 35), (104, 50), (132, 70), (160, 95),
         (190, 120), (230, 150), (280, 185), (330, 240)]
CABLE_OD = {0.5: 6.5, 0.75: 7.3, 1.0: 7.4, 1.5: 9.8, 2.5: 11.3, 4: 12.4, 6: 14.0, 10: 17.0, 16: 21.5, 25: 24.5, 35: 26.7,
            50: 30.0, 70: 35.0, 95: 40.0, 120: 44.0, 150: 49.0, 185: 54.0, 240: 61.0}
GLAND = [(7.0, "PG9"), (10.0, "PG11"), (12.5, "PG13.5"), (14.5, "PG16"), (18.0, "PG21"), (25.0, "PG29"), (32.0, "PG36"),
         (38.0, "PG42"), (44.0, "PG48"), (99.0, "M63")]
VFD_WORDS = ("HIGH PRESSURE", "HPP", "BOOSTER", "PERMEATE", "BACKWASH", "BACK WASH", "B/W", "VFD", "VARIABLE")
STARTERS = ("DOL", "SD", "VFD", "SOFT")
STARTER_TEXT = {"DOL": "DOL", "SD": "S-D", "VFD": "VFD", "SOFT": "SOFT STARTER"}
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]


def _f(v, d=None):
    try:
        v = float(v)
        return v if math.isfinite(v) else d
    except (TypeError, ValueError):
        return d


def fmt(v, nd=2):
    if v is None:
        return "-"
    v = round(float(v), nd)
    return f"{v:g}"


def kw_text(kw):
    """'0.37KW', small dosing motors in watts like the WTT sheets ('45W', '190W')"""
    kw = _f(kw)
    if not kw:
        return "KW TBC"
    return f"{round(kw * 1000, 1):g}W" if kw < 0.25 else f"{round(kw, 3):g}KW"


def next_std(x, series):
    return next((s for s in series if s >= x - 1e-9), series[-1])


def std_motor(kw):
    """the standard motor rating at or above a computed shaft power"""
    return next((m for m in STD_KW if m >= kw - 1e-9), STD_KW[-1])


def flc(kw, v=415, phase=3):
    """full-load current: WTT data-sheet value for the kW (interpolated between ratings), scaled to the voltage;
    single phase from P / (V x 0.85 pf x 0.8 eff) (230 V dosing pumps: 190 W -> 1.2 A, 45 W -> 0.29 A)"""
    kw = _f(kw)
    if not kw or kw <= 0:
        return None
    if phase == 1:
        return round(kw * 1000 / (v * 0.85 * 0.8), 2)
    ks = sorted(FLC_415)
    if kw <= ks[0]:
        i = FLC_415[ks[0]] * kw / ks[0]
    elif kw >= ks[-1]:
        i = FLC_415[ks[-1]] * kw / ks[-1]
    else:
        hi = next(k for k in ks if k >= kw)
        lo = ks[ks.index(hi) - 1] if hi != kw else hi
        i = FLC_415[hi] if hi == lo else FLC_415[lo] + (FLC_415[hi] - FLC_415[lo]) * (kw - lo) / (hi - lo)
    return round(i * 415.0 / (v or 415), 2)


def auto_starter(desc, kw):
    d = (desc or "").upper()
    if any(w in d for w in VFD_WORDS):
        return "VFD"
    return "DOL" if (kw or 0) <= 5.5 else "SD"


def olr_range(i):
    if not i:
        return None
    cands = [r for r in OLR_RANGES if r[0] <= i <= r[1]]
    if not cands:
        r = next((r for r in OLR_RANGES if r[1] >= i), OLR_RANGES[-1])
    else:
        r = min(cands, key=lambda r: abs((i - r[0]) / (r[1] - r[0]) - 0.6))
    return f"{fmt(r[0])}-{fmt(r[1])}A"


def mpcb_range(i):
    """MPCB setting range for a full-load current, as the WTT 2026 sheets pick it (WTT-0871: 1.0 A -> 0.63-1A,
    2.8 -> 2.5-4A, 8.2 -> 6-10A, 10.2 -> 9-14A, 19 -> 17-23A, 26 -> 24-32A; WTT-1045: 32 -> 30-40A, 40 -> 37-50A):
    the first range whose top reaches the FLC; from 4 A the top has to exceed it; 50-65 A always 48-65A"""
    if not i:
        return None
    import elec_catalog as cat                       # Schneider GV2P / GV3P / GV4-6 list (user workbook 2026-11-14)
    r = cat.mpcb(i)
    return r[1] if r else None


def mpcb_top(rng):
    """'0.63-1A' -> 1.0 (the frame current, for the panel packing and the BOM)"""
    try:
        return float(str(rng or "").rstrip("A").split("-")[-1])
    except ValueError:
        return None


def cable_for(i):
    return next((s for lim, s in CABLE if i <= lim + 1e-9), CABLE[-1][1])


def gland_for(od):
    return next((g for lim, g in GLAND if od <= lim + 1e-9), GLAND[-1][1])


def gland_motor(od, cores=4):
    """metric gland at the motor end (WTT-0871: 3G1.5 M16, 4G1.5 M20, 4G2.5 M25)"""
    if od <= 10.0 and cores <= 3:
        return "M16"
    for lim, g in ((10.0, "M20"), (13.0, "M25"), (18.0, "M32"), (25.0, "M40"), (32.0, "M50"), (44.0, "M63")):
        if od <= lim + 1e-9:
            return g
    return "M75"


def local_switch(i, phase=3):
    """local isolator at the motor (WTT LOCAL SWITCH boxes 16 A / 32 A, 4 pole)"""
    if not i:
        return "-"
    return "4P 16A" if i <= 16 else ("4P 32A" if i <= 32 else f"4P {next_std(i * 1.25, [40, 63, 80, 100, 125, 160, 200, 250])}A")


def by_kw(table, kw):
    return next((v for k, v in table if kw <= k + 1e-9), table[-1][1])


def size(m):
    """one feeder: motor row (kw, v, phase, starter AUTO|DOL|SD|VFD|SOFT, flc_ds?, overrides *_sel) -> the WTT
    calculation columns"""
    kw = _f(m.get("kw"))
    v = int(_f(m.get("v"), 415) or 415)
    phase = 1 if int(_f(m.get("phase"), 3) or 3) == 1 else 3
    st = (m.get("starter") or "AUTO").upper().replace("S-D", "SD").replace("STAR-DELTA", "SD").replace("SOFT STARTER", "SOFT")
    if st not in STARTERS:
        st = auto_starter(m.get("desc"), kw)
    if phase == 1 and st == "SD":
        st = "DOL"
    i = _f(m.get("flc_ds")) or flc(kw, v, phase)          # flc_ds = data-sheet current typed in by the engineer
    sw = str(m.get("sw") or "AUTO").upper().strip()
    kind = str(m.get("kind") or _kind(m.get("desc") or ""))
    therm = (kind == "sub" or str(m.get("tag") or "").upper().startswith("SBP")) and phase == 3   # submersibles carry a thermistor
    out = dict(starter=st, starter_text=STARTER_TEXT[st], v=v, phase=phase, flc=i, kw=kw, warnings=[], thermistor=therm,
               therm_cable="3G0.5" if therm else "-", local_sel=(kind == "agit" and st == "DOL"))   # agitators: door selector, no PLC output
    if not kw or not i:
        out["warnings"].append("motor kW missing - enter it from the data sheet")
        out.update(mcb_calc=None, mcb=None, mcb_type="MPCB", sw="MPCB" if sw not in SW_KINDS else sw, sw_rating="-", sw_text="-",
                   aux="43/44", contactor="-", olr="-", olr_set=None, cable=None, runs=1, od=None, gland=None, gland_motor=None,
                   cable_text="-", cable_dwg="-", vfd=None, reactor=False, wire_len=None, local_sw="-")
        return _overrides(out, m)
    if sw not in SW_KINDS:                                 # auto: MPCB as WTT-0871 (every feeder); MCB + OLR past the MPCB ranges
        sw = "MPCB" if i <= 100 else "MCB"                 # (an MCB past 125 A becomes an MCCB frame below - never offered as a choice)
    k = MCB_FACTOR[st]
    mcb_calc = round(i * k, 2)
    if sw == "MPCB":
        rng = mpcb_range(i)
        rating = mpcb_top(rng)
        sw_rating = rng or "-"
    else:
        rating = next_std(mcb_calc, MCB_STD + MCCB_STD)
        if sw == "MCB" and rating > 125:
            if i <= 100:                                   # largest MCB 125 A (D curve) still holds the start of a motor up to 100 A FLC
                rating = 125
            else:
                sw = "MCCB"
                out["warnings"].append(f"FLC {fmt(i)} A is past the MCB range (125 A) - MCCB used")
        if sw == "MCCB" and rating < 100:
            rating = 100                                   # smallest MCCB frame (thermal set at the motor current)
        sw_rating = f"{fmt(rating)}A"
    poles = "SP" if phase == 1 else "3P"
    if st == "DOL" or st == "SOFT":
        cont = f"{by_kw(DOL_CONT, kw)}A"
    elif st == "SD":
        cont = by_kw(SD_CONT, kw)
    else:
        cont = "-"
    if sw == "MPCB" or st in ("VFD", "SOFT"):               # the MPCB carries the thermal release
        olr_i, olr = None, "-"
    elif st == "DOL":
        olr_i, olr = i, olr_range(i)
    else:
        olr_i, olr = round(i * 0.58, 2), olr_range(i * 0.58)
    runs = 2 if st == "SD" else 1
    import elec_catalog as cat
    length = _f(m.get("cable_m"), 25) or 25                  # field cable length to the motor (band of the selection table)
    manual_i = bool(_f(m.get("flc_ds")))                    # FLA typed in: table row, contactor and cable follow the current
    row = cat.select(st, kw, phase, length, flc=i if manual_i else None)   # "Schneider & Lapp items" CABLE SELECTION
    if length > 100:
        out["warnings"].append(f"cable distance {fmt(length)} m is past the 76-100 m column - cable sized for 100 m, check voltage drop")
    if row and (row["flc_row"] > i * 1.4 if manual_i else row["kw_row"] > kw * 1.4):   # table gap (no 37 / 45 kW rows):
        cab = cable_for(i)
        out["warnings"].append(f"{fmt(kw)} kW is between the selection-table rows - cable sized by current ({fmt(i)} A)")
    elif row:
        cab = row["sq"]
        if st in ("DOL", "SOFT"):
            cont = f"{row['contactor']}A"
        elif st == "SD":
            cont = row["contactor"]
    else:
        cab = cable_for(i)                # past the tables: by current (both star-delta runs on the full FLC)
    if manual_i and (not row or row["flc_row"] > i * 1.4) and st in ("DOL", "SOFT"):
        cont = f"{next((r for r, _ in cat.CONTACTOR if r >= i - 1e-9), cat.CONTACTOR[-1][0])}A"   # AC-3 rating >= FLA
    cores = 3 if phase == 1 else 4                           # 'G' = one core green/yellow (WTT-0871: 4G1.5, 3G1.5 single phase)
    lp = cat.lapp(cores, cab)
    od = lp[1] if lp else CABLE_OD.get(cab, 9.8)
    ctext = f"{cores}G{fmt(cab)}" + (" (2 RUN)" if runs == 2 else "")
    cdwg = f"{cores}x{fmt(cab)} mm²" + (" x2" if runs == 2 else "")
    vfd = None
    if st == "VFD":
        vfd = next((s for s in STD_KW if s > kw + 1e-9 and s >= 0.75), STD_KW[-1])
    lsw = row["local_sw"] if row else local_switch(i, phase).replace(" ", "").replace("A", "")
    mp_model, mp_aux = cat.mpcb_model(sw_rating) if sw == "MPCB" else (None, None)
    if st == "VFD":
        mp_aux = None                     # VFD feeder: healthy / running come from the drive, no MPCB aux block (user 2026-11-14)
    cmodel = "-" if cont in (None, "-") else "-".join(cat.contactor_model(x) or "-" for x in str(cont).rstrip("A").split("-"))
    out.update(mcb_calc=mcb_calc, mcb=rating, mcb_type=sw, sw=sw, sw_rating=sw_rating, sw_text=f"{sw} {sw_rating}",
               aux=("-" if st == "VFD" else "43/44" if sw == "MPCB" else "97/98"), poles=poles, factor=k, contactor=cont, olr_set=olr_i, olr=olr,
               cable=cab, runs=runs, cores=cores, od=od, cable_text=ctext, cable_dwg=cdwg,
               gland=(lp[3] if lp else gland_for(od)),                       # panel end: PG gland of the LAPP sheet
               gland_motor=(lp[4] if lp else gland_motor(od, cores)),        # motor end: LAPP PVC gland size
               lapp_part=(lp[0] if lp else None), gland_part=(lp[5] if lp else None),
               mpcb_model=mp_model, mpcb_aux=mp_aux, contactor_model=cmodel,
               cable_m=length, cable_band=cat.band_text(length), table_row=bool(row),
               vfd=vfd, reactor=bool(st == "VFD" and kw >= 7.5), wire_len={"SD": 12, "VFD": 7}.get(st, 8),
               local_sw=lsw, local_gland=("{} x{}".format(*cat.LOCAL_GLAND[lsw]) if lsw in cat.LOCAL_GLAND else "-"))
    if kw > 5.5 and st == "DOL" and phase == 3:
        out["warnings"].append("DOL above 5.5 kW - WTT practice is star-delta")
    return _overrides(out, m)


def _overrides(out, m):
    for key in ("mcb", "contactor", "olr", "cable", "gland", "vfd", "wire_len"):
        v = m.get(key + "_sel")
        if v not in (None, ""):
            out[key] = _f(v, v) if key in ("mcb", "cable", "vfd", "wire_len") else v
            out.setdefault("overridden", []).append(key)
    if "mcb" in (out.get("overridden") or []) and out.get("mcb"):
        if out.get("sw") == "MPCB":
            out["sw_rating"] = mpcb_range(float(out["mcb"])) or out.get("sw_rating")
        else:
            out["sw"] = out["mcb_type"] = "MCB" if float(out["mcb"]) <= 125 else "MCCB"
            out["sw_rating"] = f"{fmt(out['mcb'])}A"
        out["sw_text"] = f"{out['sw']} {out['sw_rating']}"
    if m.get("gland_motor_sel"):                           # motor end gland picked in the motor table
        import elec_catalog as cat
        out["gland_motor"] = m["gland_motor_sel"]
        out["gland_part"] = cat.GLAND_PART.get(m["gland_motor_sel"])
        out.setdefault("overridden", []).append("gland_motor")
    if m.get("reactor") is not None and out.get("starter") == "VFD":
        out["reactor"] = bool(m["reactor"])
    return out


def incomer(feeders, factor=None, kind=None):
    """panel full-load current (all motors), continuous load (duty motors) and the incomer at 160 % / 200 %:
    MCB up to 125 A, MCCB above (or the kind the engineer chose), CT ratio and energy meter as the WTT 2026 panels"""
    full = sum((f.get("flc") or 0) for f in feeders)
    cont = sum((f.get("flc") or 0) for f in feeders if not f.get("standby"))
    kw_all = sum((f.get("kw") or 0) for f in feeders)
    kw_run = sum((f.get("kw") or 0) for f in feeders if not f.get("standby"))
    if factor is None:
        factor = 2.0 if cont <= 20 else 1.6
    calc = cont * factor
    rating = next_std(calc, INCOMER_STD)
    kind = str(kind or "").upper().strip()
    note = ""
    if kind not in ("MCB", "MCCB"):
        kind = "MCB" if rating <= 125 else "MCCB"
    elif kind == "MCB" and rating > 125:
        kind = "MCCB"
        note = f"MCB only up to 125 A - this panel needs {fmt(rating)} A, so an MCCB is used"
    elif kind == "MCCB" and rating < 100:
        rating = 100
        note = "smallest MCCB frame 100 A (thermal set lower)"
    poles = "TP"
    cab = cable_for(rating / 1.0) if rating <= 330 else None
    ct = next_std(max(cont * 1.5, 25.0), CT_STD)              # WTT-0871: 29 A continuous -> 50/5A on a 63 A MCB
    ct = min(ct, next_std(rating, CT_STD))
    return dict(full_load=round(full, 1), continuous=round(cont, 1), factor=factor, calc=round(calc, 1), rating=rating,
                kind=kind, poles=poles, text=f"{kind} {rating}A {poles}", note=note, connected_kw=round(kw_all, 2), running_kw=round(kw_run, 2),
                incoming_cable=(f"3.5C x {fmt(cab)} SQMM CU" if cab else "BY CLIENT"), ct=f"{ct}/5A", meter=ENERGY_METER)


def calc_panel(panel):
    """panel dict(name, motors=[...]) -> feeders (one per installed motor, in order) + incomer"""
    feeders = []
    for m in panel.get("motors") or []:
        n = int(_f(m.get("qty"), 1) or 0)
        if n <= 0:
            continue
        if m.get("cable_m") in (None, "") and panel.get("cable_m") not in (None, ""):
            m = dict(m, cable_m=panel.get("cable_m"))          # panel default field cable length
        s = size(m)
        f = dict(m, **s)
        f["standby"] = bool(m.get("standby"))
        feeders.append(f)
    for k, f in enumerate(feeders):
        f["no"] = k + 1
    return dict(panel, feeders=feeders, incomer=incomer(feeders, _f(panel.get("factor")), panel.get("inc_kind")))


# ---------------------------------------------------------------------------------------------- proposal -> motors
PANEL_OF_AREA = {100: "PRETREATMENT PANEL", 1400: "PRETREATMENT PANEL", 900: "FILTRATION PANEL", 1600: "FILTRATION PANEL",
                 1200: "FILTRATION PANEL", 1300: "FILTRATION PANEL", 1100: "FILTRATION PANEL", 1500: "FILTRATION PANEL",
                 300: "FILTRATION PANEL", 700: "FILTRATION PANEL", 800: "FILTRATION PANEL", 500: "FILTRATION PANEL"}
DEWATER_WORDS = ("PRESS", "THICKENER", "POLY", "SLUDGE DEWATER", "DECANTER", "CENTRIFUGE")
MOTOR_WORDS = ("PUMP", "BLOWER", "AGITATOR", "MIXER", "STIRRER", "SCREENER", "MOTOR", "DRIVE", "SCRAPER", "AERATOR",
               "COMPRESSOR", "FAN", "CONVEYOR", "SCREW PRESS", "BELT PRESS", "DECANTER")
ACCESSORY = ("TERMINAL", "CABLE", "RELAY", "ENCLOSURE", "PLINTH", "GLAND", "TRAY", "BOLT", "NUT", "WASHER", "ROD", "PASTE",
             "ANGLE", "FLAT BAR", "PLATE", "FUSE", "VALVE", "GAUGE", "TRANSMITTER", "SENSOR", "FLOW METER", "BEND", "ELBOW",
             "PIPE", "REDUCER", "FLANGE", "GASKET", "CLAMP", "SUPPORT", "HOSE", "COUPLING", "STRAINER", "TANK", "FRAME",
             "FOUNDATION", "SKID", "PANEL", "MCB", "CONTACTOR", "BUSH", "SPARE", "LUG", "FERRULE", "CHANNEL", "DIN RAIL",
             "GUARD", "COVER", "SUCTION", "DELIVERY", "CONNECTION", "PIPING", "ADDING")


def _strip(s):
    return re.sub(r"<[^>]+>", "", str(s or "")).upper().strip()


def _motor_kw(x):
    for k in ("motor_kw", "kw", "pump_kw"):
        v = _f(x.get(k))
        if v and v > 0:
            return v
    return None


def _kind(desc):
    d = desc.upper()
    if "DOSING" in d:
        return "dosing"
    if "SUBMERSIBLE" in d:
        return "sub"
    if "BLOWER" in d or "COMPRESSOR" in d:
        return "blower"
    if "AGITATOR" in d or "MIXER" in d or "STIRRER" in d:
        return "agit"
    if "PUMP" in d:
        return "smp"
    return "drive"


TAG_PRE = {"dosing": "DP", "sub": "SBP", "blower": "AB", "agit": "AG", "smp": "SMP", "drive": "M"}


def _pump_kw(x):
    """pump kW from the row's duty point (flow per duty pump, head in bar) when the proposal gives no motor rating"""
    from ro_sizing import pick_hpp
    q = next((v for v in (_f(x.get(k)) for k in ("pump_per_duty_flow_m3h", "design_flow_per_duty_pump_m3hr", "pump_flow"))
              if v and v > 0), None)
    h = next((v for v in (_f(x.get(k)) for k in ("head_bar", "pump_range", "denitrification_pump_range_bar", "design_range"))
              if v and 0 < v < 60), None)
    if not q or not h:
        return None, None
    return pick_hpp(q, h)["motor_kw"], f"estimated from {q:g} m3/h @ {h:g} bar"


GENERIC = re.compile(r"^(SUBMERSIBLE |SURFACE ?MOUNT(ED)? |CENTRIFUGAL )?(PUMP|DOSING PUMP|BLOWER|AIR BLOWER|AGITATOR|MIXER)$")


def _clean(s):
    s = re.sub(r"\([^)]*\)", "", s.replace("SURFACEMOUNT", "SURFACE MOUNT").replace("AIRBLOWER", "AIR BLOWER"))
    s = re.sub(r"\s*-\s*SET$|\s+SET$", "", s.strip())
    s = re.sub(r"\s+", " ", s.replace(" - ", " ")).strip()
    return re.sub(r"\b(\w+)( \1\b)+", r"\1", s)             # 'HYPO DOSING DOSING PUMP' -> 'HYPO DOSING PUMP'


def _name(desc, sysname):
    """WTT feeder names carry the system: 'SUBMERSIBLE PUMP' in LIFTING SUMP -> 'LIFTING SUMP PUMP'"""
    d = _clean(desc)
    if not GENERIC.match(d):
        return d
    short = _clean(re.sub(r"\b(SYSTEM|UNIT)\b", "", sysname))
    noun = re.sub(r"^(SUBMERSIBLE |SURFACE ?MOUNT(ED)? |CENTRIFUGAL )", "", d)
    return _clean(f"{short} {noun}")


def _blower_kw(g, x):
    """bio blower kW when the proposal has none, from the costing tool's per-blower air ('2029 m3/hr x 9 duty'):
    Q x 0.55 bar / 0.6 efficiency + 5 % -> standard motor.  Only for the bio blowers this air belongs to."""
    logic = str(x.get("_bio_blower_capacity_logic") or "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*m3/hr\s*x\s*(\d+)\s*duty", logic)
    q = float(m.group(1)) if m else None
    if not q:
        bf = g.get("blowerFormValues") or {}
        tot = _f(bf.get("each_blower")) or _f(bf.get("blower_cpa"))
        duty = _f(x.get("duty_qty")) or _f(bf.get("total_blower")) or 1
        q = tot / max(1.0, duty) if tot else None
    if not q:
        return None, None
    kw = q / 3600.0 * 55000 / 0.6 / 1000.0
    return std_motor(kw * 1.05), f"estimated from {q:.0f} m3/h air per blower at 0.55 bar"


def system_motors(sysres, g=None):
    """motor rows of one costing system (systemResults entry): [{desc, kw, duty, standby, model, note, kind}]"""
    rows = [x for x in (sysres.get("data") or []) if isinstance(x, dict)]
    found = collections.OrderedDict()
    for x in rows:
        q = _f(x.get("qty"), 0) or 0
        if q <= 0:
            continue
        full = _strip(x.get("description"))
        segs = [s.strip() for s in full.split(" - ") if s.strip()]
        if not segs:
            continue
        last = segs[-1]
        kw = _motor_kw(x)
        parent = _strip(x.get("parent"))
        if "ELECTRICAL MOTOR" in full:                               # 'ELECTRICAL MOTOR (DOL) - SET' = drive of the unit
            if not kw or last not in ("SET",) and any(a in last for a in ACCESSORY):
                continue
            name = (parent or _strip(sysres.get("system"))).replace(" - SET", "").replace(" SET", "") + " DRIVE MOTOR"
        else:
            if any(a in last for a in ACCESSORY) and not kw:
                continue
            if last == "SET" and len(segs) > 1:
                last = segs[-2]
            if not kw and not any(w in last for w in MOTOR_WORDS):
                continue
            if not kw and "BAR SCREEN" in last:                     # hand-raked bar screen: no drive
                continue
            if any(a in last for a in ACCESSORY):
                continue
            name = last
        duty = _f(x.get("duty_qty"))
        stand = _f(x.get("standby_qty"))          # installed standby; store standby is not wired
        if duty is None and stand is None:
            duty, stand = q, 0
        duty, stand = int(round(duty or 0)), int(round(stand or 0))
        if duty + stand <= 0:
            continue
        note = []
        kind = _kind(name)
        if kind == "dosing" and kw and kw >= 2:                     # costing rows sometimes carry watts in the kW field
            note.append(f"proposal kW {kw:g} read as {kw:g} W")
            kw = kw / 1000.0
        if kind == "blower" and not kw and g is not None and "BIO" in name:
            kw, why = _blower_kw(g, x)
            if why:
                note.append(why)
        if kind in ("smp", "sub") and not kw:
            kw, why = _pump_kw(x)
            if why:
                note.append(why)
        name = _name(name, _strip(sysres.get("system")))
        model = str(x.get("model") or x.get("pump_model") or x.get("item_code") or "")[:40]
        est = bool(note) or not kw
        key = (name, model)
        f = found.get(key)
        if f and not est and not f["est"] and abs((f["kw"] or 0) - kw) > 1e-6:
            key = (name, model, kw)                                 # really two motor sizes of one item
            f = found.get(key)
        if f:                                                       # same item listed twice in the BOM: one set, the
            if duty + stand > f["duty"] + f["standby"]:             # larger count, the best-sourced kW
                f.update(duty=duty, standby=stand)
            if kw and (f["est"] or not f["kw"]) and (not est or not f["kw"]):
                f.update(kw=kw, note="; ".join(note), est=est)
            continue
        found[key] = dict(desc=name, kw=kw, duty=duty, standby=stand, model=model, kind=kind, note="; ".join(note), est=est)
    # rows without kW that duplicate a kW row of the same item are dropped, and so is the unit row of a screener /
    # press when the BOM carries its 'ELECTRICAL MOTOR' drive
    with_kw = {k[0] for k, v in found.items() if v["kw"]}           # k = (name, model[, kw])
    drives = [k[0] for k, v in found.items() if v["kw"] and k[0].endswith("DRIVE MOTOR")]
    return [v for k, v in found.items()
            if v["kw"] or (k[0] not in with_kw and not (v["kind"] == "drive" and any(k[0] in dn for dn in drives)))]


RO_PREFIX = {"RO": "RO", "RRO": "REJECT RO", "NF": "NF", "RAW_RO": "RAW WATER RO"}
RO_ITEMS = {}                                                   # (proposal, slot) -> RO Standard items


def ro_motors(prop, slot, project=None, client=None):
    """RO / RRO / NF motors from the proposal's RO Standard items (kW from flow x head when the list has none);
    the item flow is the system flow, shared by the working pumps"""
    import costing_tool as ct
    from ro_sizing import pick_hpp
    d, items = ct.from_proposal(prop, slot=slot, project=project, client=client, hours=20)
    RO_ITEMS[(prop, slot)] = items.get("items") or []           # instruments of the same list (proposal_panels)
    pre = RO_PREFIX.get(slot, slot)
    out = []
    for it in items.get("items") or []:
        desc = _strip(it.get("description"))
        typ = _strip(it.get("type"))
        if not any(w in desc + " " + typ for w in ("PUMP", "BLOWER", "AGITATOR")) or "VESSEL" in typ:
            continue
        if any(a in desc + " " + typ for a in ("FRAME", "SUCTION", "DELIVERY", "CONNECTION", "PIPING", "ADDING")) or typ.endswith(" SET"):
            continue                                                 # piping sets / dosing frames of the RO list
        w, sb = int(round(_f(it.get("w_qty"), 0) or 0)), int(round(_f(it.get("sb_qty"), 0) or 0))
        if w + sb <= 0:
            continue
        flow, head = _f(it.get("flow")), _f(it.get("range"))
        kw, note = None, ""
        if "DOSING" in desc + typ:
            kw, note = 0.045, "dosing pump 45 W (230 V) - confirm"
        elif flow and head:
            per = flow / max(1, w)
            kw = pick_hpp(per, head)["motor_kw"]
            note = f"estimated from {per:.1f} m3/h @ {head:g} bar"
        name = _clean(desc.split(" - ")[-1])
        if desc.startswith("HIGH PRESSURE"):
            name = f"{pre} HIGH PRESSURE PUMP"
        elif desc.startswith("BOOSTER") and it.get("stage"):
            name = f"{pre} STAGE-{int(it['stage'])} BOOSTER PUMP"
        elif desc.startswith("FEED PUMP"):
            name = f"{pre} FEED PUMP"
        elif "DOSING" in desc:
            name = re.sub(r"^(RO )?DOSING PUMP\s*-?\s*", f"{pre} DOSING PUMP-", name).rstrip("-")
        elif not name.startswith(pre):
            name = f"{pre} {name}"
        if not kw and any(o["desc"] == name and o["kw"] for o in out):
            continue                                                 # second listing of a pump that already has its duty point
        out.append(dict(desc=name, kw=kw, duty=w, standby=sb, model=str(it.get("model") or "")[:40],
                        kind="hpp" if desc.startswith("HIGH PRESSURE") else _kind(name), stage=it.get("stage"), note=note, est=True))
    return out, d


def _panel_name(code, sysname):
    if code == 100 and any(w in sysname for w in DEWATER_WORDS):
        return "DEWATERING PANEL"
    return PANEL_OF_AREA.get(code, "FILTRATION PANEL")          # UV / ozone / tertiary units without a P&ID area


def proposal_panels(p, prop_id=None, project=None):
    """saved proposal -> [dict(name, systems:[...], motors:[...])] in process order, P&ID tag series per area"""
    import pid_systems as psys
    d = p.get("draft") or {}
    g = d.get("generatedOutput") or {}
    results = g.get("systemResults") or []
    by_name = {str(r.get("system") or "").upper(): r for r in results}
    order = [str(s).upper() for s in (d.get("selectedSystems") or [])]
    names = sorted(by_name, key=lambda n: next((i for i, s in enumerate(order) if s.replace(" - ", " ").split()[0] in n), 99))
    panels = collections.OrderedDict()
    counters = collections.defaultdict(int)
    warnings = []

    def tag(code, pre):
        counters[(code, pre)] += 1
        return f"{pre}-{code + counters[(code, pre)]}"

    def add(code, sysname, items):
        pname = _panel_name(code, sysname)
        pan = panels.setdefault(pname, dict(name=pname, systems=[], motors=[]))
        if sysname not in pan["systems"]:
            pan["systems"].append(sysname)
        for it in items:
            n = it["duty"] + it["standby"]
            for j in range(n):
                pre = "HPP" if it["kind"] == "hpp" else ("BP" if "BOOSTER" in it["desc"] else TAG_PRE[it["kind"]])
                if pre == "BP" and it.get("stage"):
                    t = f"BP-{code + int(it['stage'])}" + (f"{chr(65 + j)}" if n > 1 else "")
                else:
                    t = tag(code, pre)
                desc = it["desc"] + (f"-{ROMAN[j]}" if n > 1 and j < len(ROMAN) else "")
                pan["motors"].append(dict(id=f"{code}|{sysname}|{it['desc']}|{j}", system=sysname, area=code, tag=t, desc=desc,
                                          kw=it["kw"], v=230 if it["kind"] == "dosing" and (it["kw"] or 0) <= 0.25 else 415,
                                          phase=1 if it["kind"] == "dosing" and (it["kw"] or 0) <= 0.25 else 3,
                                          starter="AUTO", qty=1, standby=j >= it["duty"], model=it.get("model", ""),
                                          note=it.get("note", ""), est=bool(it.get("est"))))

    ro_done = {}
    for n in names:
        code = psys.area_of(n)[0]
        if code is None:
            code = 1700
        if code in psys.RO_KIND:
            slot = psys.RO_KIND[code] if code != 300 else "RO"
            if slot in ro_done:
                continue
            try:
                items = ro_motors(prop_id, slot, project=project)[0]
                add(code, n, items)
                ro_done[slot] = (code, n)
            except (Exception, SystemExit) as ex:
                warnings.append(f"{n}: RO items not read ({str(ex)[:80]})")
            continue
        items = system_motors(by_name[n], g)
        if items:
            add(code, n, items)
    for slot, code in (("RO", 300), ("RRO", 700), ("NF", 800), ("RAW_RO", 300)):
        s = ((d.get("fixedROSlots") or {}).get(slot) or {})
        if s.get("savedState") and slot not in ro_done and prop_id:
            try:
                items = ro_motors(prop_id, slot, project=project)[0]
                add(code, dict(psys.AREAS_T).get(code, "RO SYSTEM"), items)
                ro_done[slot] = (code, dict(psys.AREAS_T).get(code, "RO SYSTEM"))
            except (Exception, SystemExit) as ex:
                warnings.append(f"RO slot {slot}: {str(ex)[:80]}")
    # instruments (PLC I/O, step 'Panels & PLC'): plant areas from the P&ID rows, RO from the RO Standard items
    try:
        import elec_plc as ep
        flow = float(((d.get("fields") or {}).get("flow")) or 0)
        for pan in panels.values():
            pan.setdefault("instruments", [])
        for a in psys.proposal_areas(p):
            if a["kind"] != "plant":
                continue
            for ins in ep.plant_instruments(a, flow):
                pname = _panel_name(a["code"], ins["system"])
                pan = panels.get(pname) or next(iter(panels.values()), None)
                if pan is not None:
                    pan["instruments"].append(ins)
        for slot, (code, sysname) in ro_done.items():
            pname = _panel_name(code, sysname)
            pan = panels.get(pname) or next(iter(panels.values()), None)
            if pan is not None:
                pan["instruments"] += ep.ro_instruments(RO_ITEMS.get((prop_id, slot)), code, RO_PREFIX.get(slot, slot))
    except (Exception, SystemExit) as ex:
        warnings.append(f"instruments not read ({str(ex)[:80]})")
    return list(panels.values()), warnings


# ---------------------------------------------------------------------------------------------- workbook
# the WTT 2026 starter calculation columns (WTT-0871 Guetermann, WTT-1045 Maharaja workbooks on the common-design share)
COLS = [("S.NO", 6), ("TAG NO", 12), ("DESCRIPTION", 34), ("VOLTAGE", 8), ("KW", 8), ("FULL LOAD AMPS", 9), ("TYPE OF STARTER", 11),
        ("INCOMER TYPE", 9), ("INCOMER RATING", 11), ("CONTACTOR RATING", 11), ("OLR", 10), ("VFD", 9), ("CABLE  SIZE IN SQMM", 12),
        ("OD IN MM", 7), ("CABLE GLAND PANEL END", 10), ("CABLE GLAND MOTOR END", 10), ("TYPE OF CONNECTION", 11),
        ("THERMISTER CABLE SIZE IN SQMM", 11), ("LOCAL SWITCH", 9), ("LOCAL SWITCH GLAND", 10), ("FIELD CABLE LENGTH IN M", 9), ("REMARKS", 34)]
INSTR_CORE = {"AI": "2G0.5(S)", "DI": "2G0.5(N)", "VALVE": "3G0.5(N)", "EMFM": "3G0.5N & 2G0.5S", "MODBUS": "2G0.5(S) TWISTED",
              "HART": "2G0.5(S)"}


def _instr_rows(pan):
    """instrument list under the motors as in the WTT-0871 sheet: tag, description, core, field cable"""
    try:
        import elec_plc as ep
    except Exception:
        return []
    out = []
    for ins in pan.get("instruments") or []:
        kind = ins.get("kind") or ep.kind_of(ins.get("desc"), ins.get("tag"))
        sig = ins.get("signal") or ep.default_signal(kind)
        if sig == "LOCAL":
            continue
        desc = ins.get("desc") or ep.INSTR.get(kind, ("", "INSTRUMENT"))[1]
        core = INSTR_CORE.get("EMFM" if kind in ("EMFM", "FT") else {"4-20mA": "AI"}.get(sig, sig), "2G0.5(S)")
        for t in ep.expand_tags(ins.get("tag"), ins.get("qty") or 1):
            out.append((t, desc, core))
    return out


def write_xlsx(panels, path, meta):
    """WTT STARTER CALCULATION workbook in the 2026 layout (WTT-0871): one sheet per panel with the panel load / incomer
    box on top, the feeder table (INCOMER TYPE = MPCB / MCB / MCCB, INCOMER RATING, CONTACTOR RATING, cable 4G1.5, glands
    both ends, thermistor cable, local switch, field cable length for the site), the instrument list, + a SUMMARY sheet."""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as L
    wb = openpyxl.Workbook()
    thin = Side(style="thin", color="000000")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    hfill = PatternFill("solid", fgColor="D9E1F2")
    gfill = PatternFill("solid", fgColor="FCE4D6")
    estf = PatternFill("solid", fgColor="FFF2CC")
    missf = PatternFill("solid", fgColor="F8CBAD")
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left = Alignment(horizontal="left", vertical="center", wrap_text=True)
    proj = meta.get("project") or "WTT-XXXX"
    cust = meta.get("customer") or "-"
    first = True
    summary = []
    for pan in panels:
        ws = wb.active if first else wb.create_sheet()
        first = False
        ws.title = re.sub(r"[\[\]\*\?/\\:]", " ", pan["name"])[:31]
        n = len(COLS)
        for c, (_, w) in enumerate(COLS, 1):
            ws.column_dimensions[L(c)].width = w
        abbr = "".join(w[0] for w in pan["name"].replace("PANEL", "").split()) + "P"
        ws.merge_cells(start_row=1, start_column=1, end_row=2, end_column=4)
        ws.cell(1, 1, "WTT INTERNATIONAL PVT LTD").font = Font(bold=True, size=14, color="1F3864")
        ws.cell(1, 1).alignment = center
        ws.merge_cells(start_row=1, start_column=5, end_row=1, end_column=12)
        ws.cell(1, 5, f"CUSTOMER : M/s.{cust}").font = Font(bold=True)
        ws.merge_cells(start_row=2, start_column=5, end_row=2, end_column=12)
        ws.cell(2, 5, f"PROJECT : {proj}" + (f" - {meta['plant']}" if meta.get("plant") else "")).font = Font(bold=True)
        ws.merge_cells(start_row=1, start_column=13, end_row=1, end_column=n)
        ws.cell(1, 13, f"DOCUMENT NO : {proj}-{abbr}-STA.CAL-REV{meta.get('rev', '0')}").font = Font(bold=True)
        ws.merge_cells(start_row=2, start_column=13, end_row=2, end_column=n)
        ws.cell(2, 13, f"TITLE : {pan['name']} STARTER CALCULATION").font = Font(bold=True)
        for r in (1, 2):
            for c in range(1, n + 1):
                ws.cell(r, c).border = box
        inc = pan["incomer"]
        ws.merge_cells(start_row=3, start_column=1, end_row=4, end_column=7)
        ws.cell(3, 1, f"PANEL FULL LOAD CURRENT =  {fmt(inc['full_load'], 1)} AMPS\nPANEL CONTINUOUS LOAD CURRENT = {fmt(inc['continuous'], 1)} AMPS "
                      "(STANDBY EXCLUDED)").alignment = left
        ws.merge_cells(start_row=3, start_column=8, end_row=4, end_column=12)
        ws.cell(3, 8, f"PANEL CONNECTED LOAD KW =  {fmt(inc['connected_kw'], 1)} KW\nPANEL CONTINUOUS LOAD KW =  {fmt(inc['running_kw'], 1)} KW").alignment = left
        ws.merge_cells(start_row=3, start_column=13, end_row=4, end_column=n)
        ws.cell(3, 13, f"PANEL INCOMER IS SELECTED FOR {int(inc['factor'] * 100)}% OF PANEL CONTINUOUS LOAD CURRENT --->  AMPS = "
                       f"{fmt(inc['calc'], 1)} AMPS\nPANEL INCOMER SIZE =  {inc['rating']} AMPS {inc['kind']}     CT {inc.get('ct', '-')}, "
                       f"ENERGY METER {inc.get('meter', '')}").alignment = left
        ws.cell(3, 13).font = Font(bold=True, color="C00000")
        for c in (1, 8, 13):
            ws.cell(3, c).font = Font(bold=True, color="C00000" if c == 13 else "1F3864")
        ws.row_dimensions[3].height = 24
        ws.row_dimensions[4].height = 24
        ws.merge_cells(start_row=5, start_column=1, end_row=5, end_column=n)
        ws.cell(5, 1, 'MOTOR RATING UP TO 5.5 KW "DOL", ABOVE 5.5 KW "STAR-DELTA", "VFD" BY APPLICATION.  FEEDER SWITCHGEAR MPCB '
                      '(GV2ME / GV3 RANGE BY FLC, 43/44 AUX TO PLC) + CONTACTOR; MCB / MCCB + OLR WHERE CHOSEN.  '
                      'I = (P x 1000) / (√3 x V x COS ɸ)').alignment = left
        ws.cell(5, 1).font = Font(size=8, italic=True)
        hr = 6
        for c, (h, _) in enumerate(COLS, 1):
            cell = ws.cell(hr, c, h)
            cell.font = Font(bold=True, size=9)
            cell.alignment = center
            cell.fill = hfill
            cell.border = box
        ws.row_dimensions[hr].height = 44
        r = hr + 1
        cur_sys = None
        first_row = r
        sr = 0
        for f in pan["feeders"]:
            if f.get("system") != cur_sys:
                cur_sys = f.get("system")
                ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=n)
                ws.cell(r, 1, (cur_sys or "").upper()).font = Font(bold=True)
                ws.cell(r, 1).fill = gfill
                r += 1
            sr += 1
            st = f["starter"]
            conn = "STAR-DELTA" if st == "SD" else ("1 PHASE" if f["phase"] == 1 else ("STAR" if (f.get("kw") or 0) <= 3 else "DELTA"))
            vals = [sr, f.get("tag"), f.get("desc") + (" (STANDBY)" if f.get("standby") else ""), f["v"], f.get("kw"), f.get("flc"),
                    (f"VFD {fmt(f['vfd'])}KW" if st == "VFD" and f.get("vfd") else f["starter_text"]),
                    f.get("sw") or "-",
                    (f.get("sw_rating") or "-") + (f"\n{f['mpcb_model']}" + (f" + {f['mpcb_aux']}" if f.get("mpcb_aux") else "") if f.get("mpcb_model") else ""),
                    (f.get("contactor") or "-") + (f"\n{f['contactor_model']}" if f.get("contactor_model") not in (None, "-") else ""),
                    f.get("olr") or "-", (f"{fmt(f['vfd'])}KW" if f.get("vfd") else "-"),
                    (f.get("cable_text") or "-") + (f"\nLAPP {f['lapp_part']}" if f.get("lapp_part") else ""), f.get("od"),
                    (f.get("gland") or "-") + (f" x{f['runs']}" if (f.get("runs") or 1) > 1 and f.get("gland") else ""),
                    (f.get("gland_motor") or "-") + (f" x{f['runs']}" if (f.get("runs") or 1) > 1 and f.get("gland_motor") else "") + (f"\n{f['gland_part']}" if f.get("gland_part") else ""), conn,
                    f.get("therm_cable") or "-",
                    f.get("local_sw") or "-", f.get("local_gland") or "-",
                    f.get("cable_m"),
                    "; ".join([x for x in [f.get("model"), f.get("note")] + (f.get("warnings") or []) if x])]
            for c, v in enumerate(vals, 1):
                cell = ws.cell(r, c, v)
                cell.border = box
                cell.alignment = left if c in (3, n) else center
                cell.font = Font(size=9)
            if not f.get("kw"):
                for c in range(1, n + 1):
                    ws.cell(r, c).fill = missf
            elif f.get("est"):
                for c in (5, 6):
                    ws.cell(r, c).fill = estf
            r += 1
        last_row = r - 1
        r += 1
        ws.cell(r, 3, "PANEL FULL LOAD CURRENT (A)").font = Font(bold=True)
        ws.cell(r, 6, f"=SUM(F{first_row}:F{last_row})")
        ws.cell(r + 1, 3, "CONNECTED LOAD (KW)").font = Font(bold=True)
        ws.cell(r + 1, 5, f"=SUM(E{first_row}:E{last_row})")
        ws.cell(r + 2, 3, "CONTINUOUS LOAD CURRENT (A) - STANDBY EXCLUDED").font = Font(bold=True)
        ws.cell(r + 2, 6, inc["continuous"])
        ws.cell(r + 3, 3, f"INCOMER = {int(inc['factor'] * 100)}% OF CONTINUOUS LOAD").font = Font(bold=True)
        ws.cell(r + 3, 6, f"=F{r + 2}*{inc['factor']:g}")
        ws.cell(r + 3, 8, inc["text"]).font = Font(bold=True, color="C00000")
        r += 5
        irows = _instr_rows(pan)
        if irows:
            for c, h in enumerate(("S.NO", "TAG NO", "INSTRUMENT LIST", "CORE", "FIELD CABLE LENGTH IN M"), 1):
                cell = ws.cell(r, c, h)
                cell.font = Font(bold=True, size=9)
                cell.fill = hfill
                cell.border = box
                cell.alignment = center
            r += 1
            for i, (t, desc, core) in enumerate(irows):
                for c, v in enumerate((i + 1, t, desc, core, None), 1):
                    cell = ws.cell(r, c, v)
                    cell.border = box
                    cell.font = Font(size=9)
                    cell.alignment = left if c == 3 else center
                r += 1
            r += 1
        for txt, fill in (("----->> MOTOR KW ESTIMATED / NOT IN PROPOSAL - CONFIRM WITH DATA SHEET", estf),
                          ("----->> MOTOR KW MISSING", missf)):
            ws.cell(r, 2).fill = fill
            ws.cell(r, 3, txt).font = Font(size=9, bold=True)
            r += 1
        ws.cell(r, 3, f"Generated {datetime.date.today():%d-%m-%Y} by Design Studio from {meta.get('proposal') or 'the motor list'}; "
                      "selections follow WTT starter calculations on the design share - the electrical engineer checks data-sheet "
                      "FLC, Type-2 chart and cable lengths before issue.").font = Font(size=8, italic=True)
        ws.freeze_panes = f"D{hr + 1}"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        summary.append((pan["name"], len(pan["feeders"]), inc["connected_kw"], inc["running_kw"], inc["full_load"], inc["continuous"],
                        inc["text"], inc.get("ct", "-")))
    ws = wb.create_sheet("SUMMARY", 0)
    hdr = ["PANEL", "FEEDERS", "CONNECTED KW", "RUNNING KW", "FULL LOAD A", "CONTINUOUS A", "INCOMER", "CT"]
    ws.cell(1, 1, f"{proj} - {cust} - STARTER CALCULATION SUMMARY").font = Font(bold=True, size=13)
    for c, h in enumerate(hdr, 1):
        cell = ws.cell(3, c, h)
        cell.font = Font(bold=True)
        cell.fill = hfill
        cell.border = box
        ws.column_dimensions[L(c)].width = 22 if c in (1, 7) else 14
    for i, row in enumerate(summary):
        for c, v in enumerate(row, 1):
            ws.cell(4 + i, c, v).border = box
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    wb.save(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("proposal")
    ap.add_argument("--out")
    ap.add_argument("--json")
    a = ap.parse_args()
    import costing_tool as ct
    ct.ensure_login()
    p = ct.proposal(a.proposal)
    proj = p.get("project") if str(p.get("project") or "").upper().startswith("WTT") else a.proposal
    panels, warns = proposal_panels(p, a.proposal, proj)
    panels = [calc_panel(x) for x in panels]
    for w in warns:
        print("warning:", w)
    for pan in panels:
        inc = pan["incomer"]
        print(f"== {pan['name']}: {len(pan['feeders'])} feeders, {inc['connected_kw']} kW connected, FLC {inc['full_load']} A, "
              f"continuous {inc['continuous']} A -> {inc['text']}")
        for f in pan["feeders"]:
            print(f"  {f['tag']:10} {f['desc'][:38]:38} {fmt(f.get('kw')):>6} kW {f['starter_text']:5} FLC {fmt(f.get('flc')):>6} "
                  f"{f.get('sw_text'):14} C {f.get('contactor'):12} OLR {f.get('olr'):10} {f.get('cable_text')}"
                  + (f"  [{f['note']}]" if f.get("note") else "") + ("  STANDBY" if f.get("standby") else ""))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(panels, fh, indent=1, default=str)
    if a.out:
        print("xlsx", write_xlsx(panels, a.out, dict(project=proj, customer=p.get("customer"), proposal=a.proposal)))


if __name__ == "__main__":
    main()
