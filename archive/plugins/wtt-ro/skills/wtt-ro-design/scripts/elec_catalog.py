"""WTT starter selection tables - "Schneider & Lapp items for starter.xlsx" (user, 2026-11-14).

Sheets taken over one to one:
    Schneider MPCB        GV2P02 .. GV6P500 by adjustable range, auxiliary contact block GVAN11 / GV4AE11 / GV7AE11
    Schneider CONTACTOR   LC1D09P7 .. LC1D150P7 by rating (P7 = 230 V AC coil)
    LAPP CABLE            cable size -> LAPP part no, outer diameter, metric / PG gland, LAPP PVC gland + part no
    CABLE SELECTION       DOL / star-delta (2 runs) / VFD: motor kW -> cable size per field length band (0-25, 26-50,
                          51-75, 76-100 m), local switch, contactor (DOL) / main-delta-star contactors (S-D)
    Local switch          local switch -> gland size and quantity
elec_starter.size() uses these first and falls back to its current-based rules past the end of a table.
"""

BANDS = (25, 50, 75, 100)                               # field cable length bands, m (upper limits)

# (model, low A, high A, aux block); GV4 and above are fixed frames (rating = high)
MPCB = [("GV2P02", 0.16, 0.25, "GVAN11"), ("GV2P03", 0.25, 0.40, "GVAN11"), ("GV2P04", 0.40, 0.63, "GVAN11"),
        ("GV2P05", 0.63, 1.0, "GVAN11"), ("GV2P06", 1.0, 1.6, "GVAN11"), ("GV2P07", 1.6, 2.5, "GVAN11"),
        ("GV2P08", 2.5, 4.0, "GVAN11"), ("GV2P10", 4.0, 6.3, "GVAN11"), ("GV2P14", 6.0, 10.0, "GVAN11"),
        ("GV2P16", 9.0, 14.0, "GVAN11"), ("GV2P20", 13.0, 18.0, "GVAN11"), ("GV2P21", 17.0, 23.0, "GVAN11"),
        ("GV2P22", 20.0, 25.0, "GVAN11"), ("GV2P32", 24.0, 32.0, "GVAN11"), ("GV3P40", 30.0, 40.0, "GVAN11"),
        ("GV3P50", 37.0, 50.0, "GVAN11"), ("GV3P65", 48.0, 65.0, "GVAN11"), ("GV3P73", 62.0, 73.0, "GVAN11"),
        ("GV3P80", 70.0, 80.0, "GVAN11"), ("GV4P115N", 115.0, 115.0, "GV4AE11"), ("GV5P150", 150.0, 150.0, "GV7AE11"),
        ("GV5P220", 220.0, 220.0, "GV7AE11"), ("GV6P320", 320.0, 320.0, "GV7AE11"), ("GV6P500", 500.0, 500.0, "GV7AE11")]

CONTACTOR = [(9, "LC1D09P7"), (12, "LC1D12P7"), (18, "LC1D18P7"), (25, "LC1D25P7"), (32, "LC1D32P7"), (38, "LC1D38P7"),
             (40, "LC1D40AP7"), (50, "LC1D50AP7"), (65, "LC1D65AP7"), (80, "LC1D80P7"), (95, "LC1D95P7"),
             (115, "LC1D115P7"), (150, "LC1D150P7")]

# (cores, sq mm) -> LAPP part no, OD mm, metric gland, PG gland, LAPP PVC gland, LAPP gland part no
LAPP = {(3, 1.5): ("1119303", 6.7, "M12", "PG9", "M16", "53111010"),
        (4, 1.5): ("1119304", 7.2, "M16, M20", "PG11", "M16", "53111010"),
        (4, 2.5): ("1119404", 8.9, "M16, M20, M25", "PG13.5", "M16", "53111010"),
        (4, 4): ("1119504", 10.8, "M20, M25, M32", "PG16", "M20", "53111020"),
        (4, 6): ("1119604", 13.0, "M25, M32", "PG16", "M20", "53111020"),
        (4, 10): ("1119614", 16.2, "M40", "PG21", "M25", "53111030"),
        (4, 16): ("1119624", 18.8, "M32, M40", "PG29", "M32", "53111040"),
        (4, 25): ("1119634", 23.5, "M40", "PG36", "M40", "53111050"),
        (4, 35): ("1119644", 26.4, "M40", "PG36", "M40", "53111050"),
        (4, 50): ("1120385", 35.6, "M63", "PG42", "M63", "53111070"),
        (4, 70): ("1120387", 40.7, "M63", "PG48", "M63", "53111070")}

# CABLE SELECTION: (phase, kW, FLC, (cable 0-25, 26-50, 51-75, 76-100 m as (cores, sq mm)), local switch, contactor)
_C = lambda *s: tuple((int(x.split("x")[0]), float(x.split("x")[1])) for x in s)   # noqa: E731  "4x2.5" -> (4, 2.5)
DOL = [(1, 0.045, 0.25, _C("3x1.5", "3x1.5", "3x1.5", "3x1.5"), "4P16", "9"),
       (1, 0.19, 1.0, _C("3x1.5", "3x1.5", "3x1.5", "3x1.5"), "4P16", "9"),
       (3, 0.18, 0.6, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", "9"),
       (3, 0.37, 1.0, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", "9"),
       (3, 0.46, 1.1, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", "9"),
       (3, 0.55, 1.26, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", "9"),
       (3, 0.75, 1.54, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", "9"),
       (3, 1.1, 2.3, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", "9"),
       (3, 1.4, 2.8, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", "9"),
       (3, 1.5, 3.3, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", "9"),
       (3, 2.2, 4.6, _C("4x1.5", "4x1.5", "4x1.5", "4x2.5"), "4P16", "9"),
       (3, 3.7, 7.9, _C("4x1.5", "4x1.5", "4x2.5", "4x4"), "4P16", "12"),
       (3, 4.0, 7.9, _C("4x1.5", "4x1.5", "4x2.5", "4x4"), "4P16", "12"),
       (3, 4.9, 8.2, _C("4x1.5", "4x1.5", "4x2.5", "4x4"), "4P16", "12"),
       (3, 5.5, 10.2, _C("4x1.5", "4x2.5", "4x4", "4x4"), "4P16", "18"),
       (3, 6.3, 11.8, _C("4x1.5", "4x2.5", "4x4", "4x6"), "4P16", "18")]
SD = [(3, 7.5, 13, _C("4x2.5", "4x2.5", "4x2.5", "4x4"), "6P32", "12-12-9"),
      (3, 9.3, 18.5, _C("4x2.5", "4x2.5", "4x4", "4x6"), "6P32", "18-18-9"),
      (3, 11, 20.5, _C("4x2.5", "4x2.5", "4x4", "4x6"), "6P32", "18-18-9"),
      (3, 15, 28, _C("4x4", "4x4", "4x6", "4x6"), "6P32", "25-25-12"),
      (3, 18.5, 32, _C("4x6", "4x6", "4x6", "4x10"), "6P32", "25-25-12"),
      (3, 22, 40, _C("4x6", "4x6", "4x10", "4x10"), "6P32", "25-25-18"),
      (3, 30, 54.7, _C("4x10", "4x10", "4x10", "4x16"), "6P63", "32-32-25"),
      (3, 55, 92, _C("4x25", "4x25", "4x25", "4x35"), "6P125", "65-65-38")]
VFD = [(3, 0.18, 0.6, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", None),
       (3, 0.37, 1, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", None),
       (3, 0.46, 1.1, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", None),
       (3, 0.55, 1.26, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", None),
       (3, 0.75, 1.54, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", None),
       (3, 1.1, 2.3, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", None),
       (3, 1.4, 2.8, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", None),
       (3, 1.5, 3.3, _C("4x1.5", "4x1.5", "4x1.5", "4x1.5"), "4P16", None),
       (3, 2.2, 4.6, _C("4x1.5", "4x1.5", "4x1.5", "4x2.5"), "4P16", None),
       (3, 3.7, 7.9, _C("4x1.5", "4x1.5", "4x2.5", "4x4"), "4P16", None),
       (3, 4.0, 7.9, _C("4x1.5", "4x1.5", "4x2.5", "4x4"), "4P16", None),
       (3, 4.9, 8.2, _C("4x1.5", "4x1.5", "4x2.5", "4x4"), "4P16", None),
       (3, 5.5, 10.2, _C("4x1.5", "4x2.5", "4x4", "4x4"), "4P16", None),
       (3, 6.3, 11.8, _C("4x1.5", "4x2.5", "4x4", "4x6"), "4P16", None),
       (3, 7.5, 13, _C("4x1.5", "4x2.5", "4x4", "4x6"), "4P16", None),
       (3, 9.3, 18.5, _C("4x4", "4x4", "4x6", "4x10"), "4P32", None),
       (3, 11, 20.5, _C("4x4", "4x4", "4x6", "4x10"), "4P32", None),
       (3, 15, 28, _C("4x6", "4x6", "4x10", "4x10"), "4P32", None),
       (3, 18.5, 32, _C("4x10", "4x10", "4x10", "4x16"), "4P63", None),
       (3, 22, 40, _C("4x10", "4x10", "4x10", "4x16"), "4P63", None),
       (3, 30, 54.7, _C("4x16", "4x16", "4x16", "4x25"), "4P80", None),
       (3, 55, 92, _C("4x50", "4x50", "4x70", "4x95"), "4P125", None)]
TABLES = {"DOL": DOL, "SOFT": DOL, "SD": SD, "VFD": VFD}

LOCAL_GLAND = {"4P16": ("M20x1.5", 2), "4P32": ("M25x1.5", 2), "4P63": ("M32x1.5", 2), "4P80": ("M32x1.5", 2),
               "4P125": ("M40x1.5", 2), "6P32": ("M25x1.5", 4), "6P63": ("M32x1.5", 4), "6P125": ("M40x1.5", 4)}


def band(length_m):
    """field cable length (m) -> column 0..3 of the selection tables (0-25, 26-50, 51-75, 76-100 m; longer = last)"""
    try:
        L = float(length_m or 25)
    except (TypeError, ValueError):
        L = 25.0
    return next((k for k, hi in enumerate(BANDS) if L <= hi + 1e-9), len(BANDS) - 1)


def band_text(length_m):
    k = band(length_m)
    return f"{0 if k == 0 else BANDS[k - 1] + 1}-{BANDS[k]} m"


def select(starter, kw, phase=3, length_m=25, flc=None):
    """CABLE SELECTION row for a motor: the first row of the starter's table with kW >= the motor kW - or, when the
    full-load current was typed in by hand (flc), the first row whose Full Load Amps >= it (single phase only from the
    1-phase rows); None past the end of the table (the current-based rules take over)"""
    rows = [r for r in TABLES.get(starter, DOL) if (r[0] == 1) == (phase == 1)]
    if flc:
        r = next((r for r in rows if flc <= r[2] + 1e-9), None)
    else:
        r = next((r for r in rows if kw <= r[1] + 1e-9), None)
    if r is None:
        return None
    cores, sq = r[3][band(length_m)]
    return dict(kw_row=r[1], flc_row=r[2], cores=cores, sq=sq, local_sw=r[4], contactor=r[5])


def mpcb(i):
    """(model, 'lo-hi A', aux block) for a full-load current: from 4 A the range top has to exceed the FLC, 50-65 A
    always GV3P65 (48-65 A, WTT standard); past 80 A the fixed GV4 / GV5 / GV6 frames"""
    if not i:
        return None
    if 50 < i <= 65 + 1e-9:
        return "GV3P65", "48-65A", "GVAN11"
    for model, lo, hi, aux in MPCB:
        if lo == hi:                                   # fixed frame
            if hi >= i - 1e-9:
                return model, f"{hi:g}A", aux
        elif hi >= i - 1e-9 and (i < 4 or hi > i + 1e-9):
            return model, f"{lo:g}-{hi:g}A", aux
    return None


def mpcb_model(rng):
    """'48-65A' / '115A' -> its Schneider model"""
    t = str(rng or "").rstrip("A")
    for model, lo, hi, aux in MPCB:
        if t in (f"{lo:g}-{hi:g}", f"{hi:g}") :
            return model, aux
    return None, None


def contactor_model(rating):
    """'18' / '18A' / 18 -> LC1D18P7 (next rating up when it is not in the list)"""
    try:
        a = float(str(rating).rstrip("A"))
    except (TypeError, ValueError):
        return None
    return next((m for r, m in CONTACTOR if r >= a - 1e-9), CONTACTOR[-1][1])


def lapp(cores, sq):
    return LAPP.get((int(cores), float(sq)))

# LAPP PVC gland size -> LAPP part no (from the LAPP CABLE sheet); motor-end gland picked by hand
GLAND_PART = {}
for _v in LAPP.values():
    GLAND_PART.setdefault(_v[4], _v[5])
