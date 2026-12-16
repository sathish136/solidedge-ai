"""RO vessel skid built exactly as a WTT VESSEL ARRANGEMENT drawing (chained columns), live in Solid Edge,
routed the way WTT-0675 Vishveswara is routed (the user's reference for membrane maintenance).

Arrangement (design["rack"]): columns of 8" Protec side-port vessels stacked port-on-port (Victaulic on
every joint), the vessel port code per position (1F3F5E7D ...), two bays, a FLOW METERS zone at low Y and
an ELECTRICAL PANEL / CIP PIPING / pump zone at high Y.  Vessels are generated to the Protec datasheets
with exactly the drawing's ports (`se_vessel`).

Routing rules (WTT-0675 + user 04-11-2026):
- nothing in front of a vessel head: headers run at the port planes ABOVE the top row (or below the
  bottom row when the chain's free ports face down), across the columns; side-port manifolds stand
  outboard; permeate collectors stand in the GAPS between columns at the head plane (hose collar per
  vessel, hose to the head boss) - one end per stage;
- no tees: every branch is a pipe penetrating the header (profile cut by the fabricator): a groove-pipe
  stub from the vessel port into the header, a branch pipe into the CIP header, a collector into the
  permeate header;
- flanged items (flow meters, 3-way CIP valves, pump nozzles, control valve) carry stub end + loose
  flange + gasket + bolt / nut / washer set on every flange;
- pump zone: boosters on the floor in line along X; suction lanes in the outer plane, discharge lanes in
  the inner plane, each at its own level so a lane never crosses another line's drop or riser; a flanged
  3-way CIP valve in every stage line with its branch pipe to the CIP header - the same for all stages;
- piping stays in the open spaces (over the rack, outboard planes, the zone) with clearance from the frame
  so spools can be lifted out for welding;
- frame as 0675: 80x80 posts + rails and, at every support station, a ladder across the rack (60x40 rails
  at each row level, verticals in the column gaps) carrying the Protec saddles; strap rings on every vessel;
- a 3D sketch per line ("PATH <line>") keeps the route for XpresRoute / editing; the report lists any
  pipe-to-pipe, pipe-to-vessel or pipe-to-frame fouling found by a segment-distance check.
Coordinates in metres: X along the vessels (feed end at -X, vessel centre x = 0), Y across the skid, Z up.
"""
import math
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se
import se_piping as sp
import se_vessel
from se_piping import X, Y, Z, v_add, v_sub, v_mul, v_neg, v_unit, v_dot, v_len
from ro_train_piping import FSEC, TrainRO, LIB, NEW, OD, ROT_RX90, ROT_ID, pbv_ports

R_UP = [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]          # vessel part Y -> world X, ports 1/5 down
R_FLIP = [[0, 1, 0], [1, 0, 0], [0, 0, -1]]        # ports 1/5 up
R_SIDE_P = [[0, 1, 0], [0, 0, -1], [-1, 0, 0]]     # ports 1/5 -> +Y
R_SIDE_M = [[0, 1, 0], [0, 0, 1], [1, 0, 0]]       # ports 1/5 -> -Y
PCD = {25: 0.0794, 32: 0.0889, 40: 0.0984, 50: 0.1207, 65: 0.1397, 80: 0.1524, 100: 0.1905, 125: 0.2159, 150: 0.2413}
NBOLT = {25: 4, 32: 4, 40: 4, 50: 4, 65: 4, 80: 4, 100: 8, 125: 8, 150: 8}
BOLT_M = {25: 12, 32: 12, 40: 12, 50: 16, 65: 16, 80: 16, 100: 16, 125: 20, 150: 20}
# bolt holes (mm): ASME B16.5 CL150 and EN 1092 PN40 (Grundfos CRN pump flanges); bolt = largest standard M with M + 2 <= hole
HOLE_CL150 = {15: 15.9, 20: 15.9, 25: 15.9, 32: 15.9, 40: 15.9, 50: 19.1, 65: 19.1, 80: 19.1, 100: 19.1, 125: 22.2, 150: 22.2, 200: 22.2, 250: 25.4, 300: 25.4}
PN40 = {25: (4, 0.085, 14), 32: (4, 0.100, 18), 40: (4, 0.110, 18), 50: (4, 0.125, 18), 65: (8, 0.145, 18), 80: (8, 0.160, 18),
        100: (8, 0.190, 22), 125: (8, 0.220, 26), 150: (8, 0.250, 26)}          # (bolts, PCD, hole mm)
M_STD = (4, 5, 6, 8, 10, 12, 16, 20, 24)
BOLT_LEN = {4: (20, 25, 30), 5: (20,), 6: (8, 10, 12, 15, 16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80, 90, 100, 110, 125, 135),
            8: (10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120, 125, 130, 140, 150),
            10: (25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120, 130, 140, 150),
            12: (25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120, 130, 140, 150, 160, 170, 180, 190, 200),
            16: (25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120, 125, 130, 140, 150, 160, 170, 180, 190, 200),
            20: (25, 30, 35, 45, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120, 130, 140, 150, 160, 170, 180, 190, 200),
            24: (70, 75, 100, 110, 120, 130, 140, 150, 160, 170, 180, 190, 200)}


# Grundfos base-plate bolt half-pitch ALONG the port axis (m), by model prefix (user 10-11-2026, correction #33)
PUMP_BOLT_PITCH = {"CRN3": 0.05, "CRN5": 0.05, "CRN10": 0.065, "CRN15": 0.065, "CRN20": 0.065, "CRN32": 0.095, "CRN45": 0.095,
                   "CRN64": 0.095, "CRN90": 0.095, "CRN95": 0.125, "CRN120": 0.125, "CRN155": 0.125}
# through-hole for a bolt = M + 2 mm (user 10-11-2026, correction #32: M8 -> 10)
def hole_for_bolt(m_mm):
    return m_mm + 2


def bolt_for_hole(hole_mm):
    return max(m for m in M_STD if m + 2 <= hole_mm + 1e-6)
GP_STUB = 0.075                                    # groove-pipe stub from the vessel port face to the header wall (0675: GPDN65L75)


def _dn(text, default):
    m = re.search(r"(\d+)", str(text or ""))
    return int(m.group(1)) if m else default


def seg_dist(p0, p1, q0, q1):
    """Closest distance between two 3D segments."""
    u, v, w = v_sub(p1, p0), v_sub(q1, q0), v_sub(p0, q0)
    a, b, c, d, e = v_dot(u, u), v_dot(u, v), v_dot(v, v), v_dot(u, w), v_dot(v, w)
    D = a * c - b * b
    sN, sD, tN, tD = 0.0, D, 0.0, D
    if D < 1e-12:
        sN, sD, tN, tD = 0.0, 1.0, e, c
    else:
        sN, tN = b * e - c * d, a * e - b * d
        if sN < 0:
            sN, tN, tD = 0.0, e, c
        elif sN > sD:
            sN, tN, tD = sD, e + b, c
    if tN < 0:
        tN = 0.0
        if -d < 0:
            sN = 0.0
        elif -d > a:
            sN = sD
        else:
            sN, sD = -d, a
    elif tN > tD:
        tN = tD
        if -d + b < 0:
            sN = 0.0
        elif -d + b > a:
            sN = sD
        else:
            sN, sD = -d + b, a
    s = 0.0 if abs(sN) < 1e-12 else sN / sD
    t = 0.0 if abs(tN) < 1e-12 or tD == 0 else tN / tD
    if c < 1e-12:
        t = 0.0
    return v_len(v_add(w, v_sub(v_mul(u, s), v_mul(v, t))))


def hz(d):
    return abs(d[2]) < 0.5


COLOURS = {                       # vessel colours as the WTT-0675 arrangement sheet; lines per stage for identification (0..1 RGB)
    "PV450": ("WTT PV 450PSI", (0.00, 0.69, 0.94)), "PV600": ("WTT PV 600PSI", (0.27, 0.27, 0.27)), "PV1000": ("WTT PV 1000PSI", (0.00, 0.69, 0.31)),
    "PV1500": ("WTT PV 1500PSI", (0.78, 0.00, 0.78)), "PVNEW": ("WTT PV NEW PURCHASE", (0.88, 0.00, 0.00)),
    "S1": ("WTT STAGE 1 LINE", (0.00, 0.44, 0.75)), "S2": ("WTT STAGE 2 LINE", (0.00, 0.69, 0.31)), "S3": ("WTT STAGE 3 LINE", (1.00, 0.00, 1.00)),
    "S4": ("WTT STAGE 4 LINE", (0.16, 0.16, 0.16)), "S5": ("WTT STAGE 5 LINE", (1.00, 0.75, 0.00)),
    "PROTEC": ("PROTEC FRP SHELL", (0.94, 0.94, 0.91)), "SADDLE": ("PROTEC SADDLE PU", (0.10, 0.10, 0.10)),
    "SS": ("SS316 BRIGHT", (0.78, 0.79, 0.80)),
    "CIP": ("WTT CIP LINE", (1.00, 0.55, 0.00)), "REJECT": ("WTT REJECT LINE", (0.78, 0.00, 0.00)), "SAMPLE": ("WTT SAMPLING", (0.47, 0.47, 0.47)),
}


# sub-assemblies numbered as the WTT-0675 RO drawing set (X:\PROJECTS2024\WTT-0675-VISHVESWARA DENIM\...\RO 2D PDF)
GROUP_TITLES = {
    "01-01": "RO VESSEL ASSEMBLY", "01-02": "RO FRAME",
    "02-00": "RO 1st STAGE FEED LINE", "03-00": "RO 1st STAGE REJECT LINE",
    "04-00": "RO 2nd STAGE FEED LINE", "05-00": "RO 2nd STAGE REJECT LINE",
    "06-00": "RO 3rd STAGE FEED LINE", "07-00": "RO 3rd STAGE REJECT LINE",
    "08-00": "RO 4th STAGE FEED LINE", "09-00": "RO 4th STAGE REJECT LINE",
    "10-00": "RO 1st STAGE PERMEATE LINE", "11-00": "RO 2nd STAGE PERMEATE LINE",
    "12-00": "RO 3rd STAGE PERMEATE LINE", "13-00": "RO 4th STAGE PERMEATE LINE",
    "16-00": "RO PERMEATE HEADER PIPE", "17-00": "RO 1st,2nd STAGE CIP FEED LINE (CIP TANK-01)",
    "18-00": "RO 1st,2nd STAGE CIP RETURN LINE (CIP TANK-01)", "19-00": "RO 3rd,4th STAGE CIP FEED LINE (CIP TANK-02)",
    "20-00": "RO 3rd,4th STAGE CIP RETURN LINE (CIP TANK-02)",
}


def group_of(tag, note=""):
    """Drawing group (WTT-0675 numbering) of a placement from its tag / note."""
    t = f"{tag or ''} {note or ''}".upper()
    if "PORT JOINT" in t:                   # Victaulic on a vessel port belongs to the vessel assembly (user 06-11-2026)
        return "01-01"
    if "HOSE CONNECTOR" in t or re.search(r"SAMPLING VALVE SBV C\d+R\d+", t):   # items threaded into the vessel ports (user 06-11-2026)
        return "01-01"
    m = re.search(r"3PBV CIP (FEED|RETURN) S(\d)", t)
    if m:
        n = int(m.group(2))
        return ("17-00" if n <= 2 else "19-00") if m.group(1) == "FEED" else ("18-00" if n <= 2 else "20-00")
    if re.search(r"CIP (FEED HEADER|FEED INLET) T2", t):
        return "19-00"
    if re.search(r"CIP (RETURN HEADER|RETURN OUTLET) T2", t):
        return "20-00"
    if re.search(r"CIP (FEED HEADER|FEED INLET)", t):
        return "17-00"
    if re.search(r"CIP (RETURN HEADER|RETURN OUTLET)", t):
        return "18-00"
    if "PERMEATE COLLECTOR" in t or "PI/PT-501" in t:
        return "16-00"
    m = re.search(r"(?:PERMEATE S|STAGE )(\d) ?(?:PERMEATE|EMFM|FM\b)?", t) if "PERMEATE" in t or "EMFM" in t or "HOSE" in t or "COLLAR" in t else None
    if m:
        return f"{9 + int(m.group(1)):02d}-00"
    m = re.search(r"STAGE (\d) (FEED|CONC)", t)
    if m:
        n = int(m.group(1))
        return f"{2 * n + (0 if m.group(2) == 'FEED' else 1):02d}-00"
    m = re.search(r"(?:HPP S|PUMP S|HPP-S|BOOSTER S|STAGE-)(\d)", t)
    if m:
        return f"{2 * int(m.group(1)):02d}-00"
    if "REJECT" in t:
        return "09-00"
    if re.match(r"\s*(POST|TOP CROSS|TOP RAIL|BASE|LADDER|FRAME|PUMP SUB-FRAME|ANCHOR|LEG|JOINT|LIFTING)", t):
        return "01-02"
    if re.match(r"\s*(PV |VICTAULIC|SADDLE|STRAP|PACKER|SAMPL)", t):
        return "01-01"
    return None

# DIN 580 lifting eye bolts: size -> (vertical WLL t, tap drill m)
DIN580 = [(16, 0.70, 0.0140), (20, 1.20, 0.0175), (24, 1.80, 0.0210), (30, 3.20, 0.0265), (36, 4.60, 0.0320), (42, 6.30, 0.0375)]


def make_lifting_pad(out_path, a, t, hole_d, thread):
    """Square pad a x a x t (part Z = thickness, centred at the origin) with a tapped through hole for the eye bolt."""
    if os.path.exists(out_path):
        return out_path
    app = se.connect()
    part = app.Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
    try:
        part.ModelingMode = se.SE_MODE_ORDERED

        def square(prof):
            h, c = a / 2, 0.006                              # 6 mm corner chamfers: no sharp edges (user 05-11-2026)
            pts = [(-h + c, -h), (h - c, -h), (h, -h + c), (h, h - c), (h - c, h), (-h + c, h), (-h, h - c), (-h, -h + c)]
            n_ = len(pts)
            ls = [prof.Lines2d.AddBy2Points(*pts[i], *pts[(i + 1) % n_]) for i in range(n_)]
            for i in range(n_):
                prof.Relations2d.AddKeypoint(ls[i], se.IG_LINE_END, ls[(i + 1) % n_], se.IG_LINE_START, True)
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        square(prof)
        prof.Circles2d.AddByCenterRadius(0.0, 0.0, hole_d / 2)
        shape = f"TAPPED {thread} THROUGH"
        try:
            if prof.End(se.IG_PROFILE_CLOSED) != 0:
                raise RuntimeError("pad profile")
            part.Models.AddFiniteExtrudedProtrusion(1, [prof], se.IG_SYMMETRIC, t)
        except Exception:
            try:
                prof.Delete()
            except Exception:
                pass
            prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
            square(prof)
            prof.End(se.IG_PROFILE_CLOSED)
            part.Models.AddFiniteExtrudedProtrusion(1, [prof], se.IG_SYMMETRIC, t)
            shape = f"PLAIN PAD (tap {thread} at fabrication)"
        desc = f"LIFTING PAD {int(a*1000)}x{int(a*1000)}x{int(t*1000)} SS316, {thread} TAPPED (welded on frame post top)"
        se.set_custom(part, description=desc, MOC="SS316", SHAPE=shape, THREAD=thread, SIZE=f"{int(a*1000)}X{int(a*1000)}X{int(t*1000)}")
        se.set_summary(part, title=desc)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        se.save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


def make_eye_bolt(out_path, d):
    """DIN 580 lifting eye bolt (MS), axis part +Y: shank below the origin (into the pad), collar on the pad face, eye ring in the
    part XY plane above it. Dimensions from the DIN 580 table (Ganter / Boellhoff / SFS, 06-11-2026). One model: ring disc + hole,
    collar and shank as cylinders (Solid Edge refused a revolve joined to the ring)."""
    if os.path.exists(out_path):
        return out_path
    app = se.connect()
    part = app.Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
    DIN580_DIM = {16: (35, 63, 35, 14, 63, 27), 20: (40, 72, 40, 16, 72, 30), 24: (50, 90, 50, 20, 90, 36),
                  30: (60, 108, 65, 24, 108, 45), 36: (70, 126, 75, 28, 126, 54), 42: (80, 144, 85, 32, 144, 63)}
    d2, d3, d4, k, h, l = DIN580_DIM.get(d, (2.0 * d, 3.7 * d, 2.1 * d, 0.8 * d, 3.7 * d, 1.5 * d))
    rs, rc, tc, L = d / 2000.0, d4 / 2000.0, k / 1000.0, l / 1000.0
    ro, ri, w = d3 / 2000.0, d2 / 2000.0, (d3 - d2) / 2000.0
    zc = h / 1000.0 - ro                                   # ring centre: eye top at h above the collar seat
    try:
        part.ModelingMode = se.SE_MODE_ORDERED
        p_out = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        p_out.Circles2d.AddByCenterRadius(0.0, zc, ro)
        p_out.End(se.IG_PROFILE_CLOSED)
        part.Models.AddFiniteExtrudedProtrusion(1, [p_out], se.IG_SYMMETRIC, w)
        m = part.Models.Item(1)
        p_in = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        p_in.Circles2d.AddByCenterRadius(0.0, zc, ri)
        p_in.End(se.IG_PROFILE_CLOSED)
        m.ExtrudedCutouts.AddFinite(p_in, 1, se.IG_SYMMETRIC, w + 0.002)
        for r_, side, depth in ((rc, se.IG_LEFT, tc), (rs, se.IG_RIGHT, L)):      # collar +Y on the seat, shank -Y into the pad
            pc = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(3))
            pc.Circles2d.AddByCenterRadius(0.0, 0.0, r_)
            pc.End(se.IG_PROFILE_CLOSED)
            m.ExtrudedProtrusions.AddFinite(pc, 1, side, depth)
        lo, hi = m.Body.GetRange()
        if hi[1] - lo[1] < (h + l) / 1000.0 - 0.002:
            raise RuntimeError(f"eye bolt body incomplete ({(hi[1]-lo[1])*1000:.0f} mm high)")
        desc = f"LIFTING EYE BOLT M{d} DIN 580, MS (C15E) ZINC PLATED"
        se.set_custom(part, description=desc, MOC="MS", SHAPE="GENERATED (DIN 580 table)", SIZE=f"M{d}", STANDARD="DIN 580",
                      DIMS=f"eye {d2}/{d3}, collar d{d4} x {k}, h {h}, thread l {l}")
        se.set_summary(part, title=desc)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        se.save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


def make_plate(out_path, ax, ay, t, chamfer=0.010, description="BASE PLATE", moc="SS316"):
    """Plate ax (X) x ay (Y) x t with chamfered corners; origin at the X centre, Y = 0 edge, Z centre (as make_tube plates)."""
    if os.path.exists(out_path):
        return out_path
    app = se.connect()
    part = app.Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
    try:
        part.ModelingMode = se.SE_MODE_ORDERED
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        h, c = ax / 2, chamfer
        pts = ([(-h, 0.0), (h, 0.0), (h, ay), (-h, ay)] if c <= 0.0 else            # plain rectangle (R10 rounds added by plate_details)
               [(-h + c, 0.0), (h - c, 0.0), (h, c), (h, ay - c), (h - c, ay), (-h + c, ay), (-h, ay - c), (-h, c)])
        n_ = len(pts)
        ls = [prof.Lines2d.AddBy2Points(*pts[i], *pts[(i + 1) % n_]) for i in range(n_)]
        for i in range(n_):
            prof.Relations2d.AddKeypoint(ls[i], se.IG_LINE_END, ls[(i + 1) % n_], se.IG_LINE_START, True)
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            raise RuntimeError("plate profile")
        part.Models.AddFiniteExtrudedProtrusion(1, [prof], se.IG_SYMMETRIC, t)
        size = f"{int(round(ax*1000))}X{int(round(ay*1000))}X{int(round(t*1000))}"
        se.set_custom(part, description=f"{description} {size} SS316, corners chamfered {int(c*1000)}", MOC=moc, SIZE=size, SHAPE="GENERATED")
        se.set_summary(part, title=f"{description} {size}")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        se.save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


class RackRO(TrainRO):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.segs = []          # (p0, p1, r, tag, kind) for the fouling check
        self.paths = []         # (tag, [pts]) -> 3D sketches
        self.hdr_supports = []  # (x, y_from, y_to, z, r, tag): headers along Y at the vessel ends -> support arms
        self.cip_ends = {}      # branch end points of the CIP valves (on the CIP header centrelines)
        self._styles = set()
        self.top = self.asm
        self.groups = {}        # code -> dict(doc, path, title)
        import shutil
        shutil.rmtree(os.path.join(os.path.dirname(self.parts), "SUB ASSEMBLIES"), ignore_errors=True)
        self._force = []        # group forced for structural frames / sketches
        orig_put = self.router.put
        self._orig_put = orig_put

        self._ctx = None
        self._last_group = None
        self.bodies = []        # (lo, hi, tag, group) of valves / instruments: body clash + envelope checks
        self._y_split = None    # frame joint for shipping (set in build): pipes crossing it get a Victaulic split
        orig_term = self.router.place_terminal

        def place_terminal(fit, p_in, d, tag, note=""):
            """Instruments: the dial faces the person reading it - flow-meter walkway (-Y) on the flow-meter side, the open
            pump side (+Y) in the pump zone, otherwise -Y; always perpendicular to the mounting stub."""
            dial = getattr(fit, "dial", None)
            if not dial:
                return orig_term(fit, p_in, d, tag, note)
            d = v_unit(d)
            if not getattr(self, "_in_tap", False):
                res_ = self._pipt_tapping(fit, p_in, d, tag, note)
                if res_ is not None:
                    return res_
            pref = (0.0, 1.0, 0.0) if p_in[1] > 2.9 else (0.0, -1.0, 0.0)
            f_ = v_sub(pref, v_mul(d, v_dot(pref, d)))
            if v_len(f_) < 0.3:
                f_ = v_sub((0.0, 0.0, 1.0), v_mul(d, v_dot((0.0, 0.0, 1.0), d)))
            f_ = v_unit(f_)
            a = fit.ports[0]
            R = sp.rotation_from_pairs(a["n"], dial, v_neg(d), f_)
            t = v_sub(p_in, sp.apply(R, a["c"]))
            self.router.put(fit.path, R, t, tag, note or "dial facing the reader")
            return R, t
        self.router.place_terminal = place_terminal
        orig_pipe = self.router.pipe

        def pipe_split(lib_pipe, p_from, p_to, tag, note="", axis=X):
            ys_ = self._y_split
            d_ = v_sub(p_to, p_from)
            if ys_ is not None and v_len(d_) > 0.2 and abs(v_unit(d_)[1]) > 0.99 and "HOSE" not in str(tag).upper():
                y0_, y1_ = p_from[1], p_to[1]
                if min(y0_, y1_) + 0.18 < ys_ < max(y0_, y1_) - 0.18:
                    t_ = (ys_ - y0_) / (y1_ - y0_)
                    pm = v_add(p_from, v_mul(d_, t_))
                    u_ = v_unit(d_)
                    m_ = re.search(r"DN(\d+)", os.path.basename(lib_pipe).upper())
                    dn_ = int(m_.group(1)) if m_ else None
                    pa, pb = v_sub(pm, v_mul(u_, 0.0015)), v_add(pm, v_mul(u_, 0.0015))
                    gp_, Lg = self.groove_pipe(dn_, 0.10) if dn_ else (None, 0.0)
                    if gp_ is not None:
                        # groove pipe each side of the coupling (same DN as the coupling), plain pipe welded beyond
                        orig_pipe(lib_pipe, p_from, v_sub(pa, v_mul(u_, Lg)), tag, note, axis)
                        self.router.place_inline(gp_, v_sub(pa, v_mul(u_, Lg)), u_, f"{tag} GROOVE PIPE DN{dn_}", up=Z if hz(u_) else X)
                        self.router.place_inline(gp_, pb, u_, f"{tag} GROOVE PIPE DN{dn_}", up=Z if hz(u_) else X)
                        orig_pipe(lib_pipe, v_add(pb, v_mul(u_, Lg)), p_to, tag, note, axis)
                    else:
                        orig_pipe(lib_pipe, p_from, pa, tag, note, axis)
                        orig_pipe(lib_pipe, pb, p_to, tag, note, axis)
                    if dn_:
                        try:
                            self.coupling(dn_, pa, pb, f"{tag} SHIPPING SPLIT")
                            self.n_splits = getattr(self, "n_splits", 0) + 1
                        except Exception as ex:
                            self.errors.append(f"shipping split {tag} DN{dn_}: {ex}")
                    return
            return orig_pipe(lib_pipe, p_from, p_to, tag, note, axis)
        self.router.pipe = pipe_split
        self._set_stack = []    # open flange-set sub-assemblies

        def put(path, R, t, tag, note=""):
            # explicit tag first, else the build step's line, else the line of the previous placement (flange-set pieces)
            code = self._force[-1] if self._force else (group_of(tag, note) or self._ctx or self._last_group)
            self._last_group = code
            self.router.asm = self._set_stack[-1] if self._set_stack else (self.group_doc(code) if code else self.top)
            occ = orig_put(path, R, t, tag, note)
            if re.search(r"EMFM|AGV|KGV|PBFV|3PBV|PBV|GLV|GV-|BV-|PI/PT|\bPI\b|SBV|SAMPL", str(tag).upper()) and not re.search(r"BOLT|NUT|WASHER|GASKET|FLANGE|STUB END|REDUCER|PIPE|CLAMP", str(tag).upper()):
                try:
                    lo_, hi_ = occ.GetRangeBox()
                    self.bodies.append((tuple(lo_), tuple(hi_), tag, code))
                except Exception:
                    pass
            if str(tag).upper().startswith("PI/PT"):
                self._placed_pipt = getattr(self, "_placed_pipt", []) + [(tag, t)]
            key = self.colour_key(tag, note, path)
            if key:
                self.paint(occ, key)
            return occ
        self.router.put = put

    # ------------------------------------------------------------------ drawing-number sub-assemblies
    def seq(self, code):
        """Drawing number in order without gaps (user 05-11-2026): frame / vessels 01-xx, then stage feed / reject lines,
        stage permeate lines, permeate header, CIP lines - numbered one after the other for this array."""
        if not code or code.startswith("01-"):
            return code
        n_st = len((self.d or {}).get("array") or []) or 4
        order = []
        for n in range(1, n_st + 1):
            order += [f"{2 * n:02d}-00", f"{2 * n + 1:02d}-00"]
        order += [f"{9 + n:02d}-00" for n in range(1, n_st + 1) if f"{9 + n:02d}-00" not in order]
        order += [c for c in ("16-00", "17-00", "18-00", "19-00", "20-00") if c not in order]
        return f"{order.index(code) + 2:02d}-00" if code in order else code

    def group_doc(self, code):
        g = self.groups.get(code)
        if g is None:
            app = se.connect()
            doc = app.Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])
            proj = self.d.get("project") or "WTT"
            name = f"{proj}-300-{self.seq(code)}-00"
            title = GROUP_TITLES.get(code, code)
            path = os.path.join(os.path.dirname(self.parts), "SUB ASSEMBLIES", f"{name}.asm")
            g = self.groups[code] = dict(doc=doc, path=path, name=name, title=title)
            g["saved"] = False
            if code in ("10-00", "11-00", "12-00", "13-00"):      # only the stage permeate groups are saved early (hose tubes need a saved document)
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    se.save_as_retry(doc, path)
                    g["saved"] = True
                except Exception:
                    g["saved"] = False
            try:
                se.set_summary(doc, title=f"{proj} {title}")
                se.set_custom(doc, DRAWING_NO=name, DESCRIPTION=title, PROJECT=proj)
            except Exception:
                pass
        return g["doc"]

    from contextlib import contextmanager

    @contextmanager
    def part_set(self, name):
        """Everything placed inside goes into its own sub-assembly (valve + stub ends + flanges + gaskets + bolts, or a pump
        connection flange set), saved under SUB ASSEMBLIES and placed in the line's assembly (user 05-11-2026)."""
        code = group_of(str(name).upper()) or self._ctx or self._last_group
        app = se.connect()
        doc = app.Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])
        self._set_stack.append(doc)
        try:
            yield doc
        finally:
            self._set_stack.pop()
            try:
                n_occ = doc.Occurrences.Count
            except Exception:
                n_occ = 0
            if n_occ == 0:
                doc.Close(False)
            else:
                self._set_no = getattr(self, "_set_no", 0) + 1
                proj = self.d.get("project") or "WTT"
                safe = re.sub(r"[^A-Z0-9-]+", "_", str(name).upper()).strip("_")[:60]
                folder = os.path.join(os.path.dirname(self.parts), "SUB ASSEMBLIES", f"{proj}-300-{self.seq(code)}-00" if code else proj)
                os.makedirs(folder, exist_ok=True)
                path = os.path.join(folder, f"{safe}_{self._set_no:03d}.asm")
                try:
                    if os.path.exists(path):
                        try:
                            os.remove(path)
                        except PermissionError:     # a stale file held by another process (05-11-2026: leftover Edge.exe): new name
                            self._set_no += 1
                            path = os.path.join(folder, f"{safe}_{self._set_no:03d}.asm")
                            self.notes.append(f"{name}: previous set file locked by another process, saved as {os.path.basename(path)}")
                    se.set_summary(doc, title=str(name))
                    self._hide_refs(doc)
                    se.save_as_retry(doc, path)
                finally:
                    doc.Close(False)
                parent = self._set_stack[-1] if self._set_stack else (self.group_doc(code) if code else self.top)
                keep = self.router.asm
                self.router.asm = parent
                self._orig_put(path, ROT_ID, (0.0, 0.0, 0.0), str(name), "flange set sub-assembly")
                self.router.asm = keep

    def step(self, name, fn):
        import time as _t
        self._ctx = group_of(str(name).upper())
        t0 = _t.time()
        try:
            return super().step(name, fn)
        finally:
            self._ctx = None
            self.timings = getattr(self, "timings", [])
            self.timings.append((str(name), _t.time() - t0))

    def forced(self, code, fn, *a, **kw):
        """Run fn with every placement / structural frame going into the group's sub-assembly."""
        self._force.append(code)
        keep = self.asm
        self.asm = self.group_doc(code)
        self.router.asm = self.asm
        try:
            return fn(*a, **kw)
        finally:
            self._force.pop()
            self.asm = keep
            self.router.asm = self.top

    def frames(self, section_rel, size, segments, tag):
        return self.forced("01-02", super().frames, section_rel, size, segments, tag)

    @staticmethod
    def _hide_refs(doc):
        """User 05-11-2026: after generation everything but sketches off - reference planes, coordinate systems, axes."""
        for coll in ("CoordinateSystems", "AsmRefPlanes", "RefPlanes", "RefAxes"):
            try:
                c_ = getattr(doc, coll)
                for i in range(1, c_.Count + 1):
                    try:
                        c_.Item(i).Visible = False
                    except Exception:
                        pass
            except Exception:
                pass

    def close_open(self):
        """Close sub-assembly / set documents this build still holds (a failed step must not leave write locks)."""
        for g in self.groups.values():
            try:
                g["doc"].Close(False)
            except Exception:
                pass
        for d_ in list(getattr(self, "_set_stack", [])):
            try:
                d_.Close(False)
            except Exception:
                pass

    def finish_groups(self):
        """Save every sub-assembly under 3D DESIGN\SUB ASSEMBLIES and place it in the top assembly (identity).
        A group that fails to save / place is reported (and tried again with a plain SaveAs) - never silently dropped."""
        os.makedirs(os.path.join(os.path.dirname(self.parts), "SUB ASSEMBLIES"), exist_ok=True)
        self.router.asm = self.top
        for code in sorted(self.groups):
            g = self.groups[code]
            n_in = -1
            try:
                n_in = g["doc"].Occurrences.Count
            except Exception:
                pass
            self._hide_refs(g["doc"])
            try:                                # occurrence display flags saved INSIDE the group file (the top shows groups as last saved)
                def _off(occs, depth):
                    for i in range(1, occs.Count + 1):
                        o = occs.Item(i)
                        for prop, val in (("DisplayCoordinateSystems", False), ("DisplayReferencePlanes", False), ("DisplayReferenceAxes", False),
                                          ("DisplayConstructions", False), ("DisplaySketches", False)):   # part sketches off; the route sketches are the group's own
                            try:
                                setattr(o, prop, val)
                            except Exception:
                                pass
                        try:
                            if o.Subassembly and depth < 2:
                                _off(o.SubOccurrences, depth + 1)
                        except Exception:
                            pass
                _off(g["doc"].Occurrences, 0)
            except Exception:
                pass
            ok = False
            for attempt in range(3):
                try:
                    if g.get("saved") and attempt == 0:
                        g["doc"].Save()
                    else:
                        if os.path.exists(g["path"]):
                            try:
                                os.remove(g["path"])
                            except Exception:
                                pass
                        se.save_as_retry(g["doc"], g["path"])
                    ok = True
                    break
                except Exception as ex:
                    last = str(ex)[:100]
                    print(f"GROUP SAVE RETRY {g['name']} attempt {attempt + 1}: {last}")
            if not ok:
                self.errors.append(f"sub-assembly {g['name']} NOT SAVED: {last} ({n_in} parts lost)")
                continue
            try:
                g["doc"].Close(False)
                occ = self._orig_put(g["path"], ROT_ID, (0.0, 0.0, 0.0), g["name"], g["title"])
                try:
                    n_out = occ.SubOccurrences.Count
                except Exception:
                    n_out = -1
                print(f"GROUP {g['name']}: {n_in} parts saved, {n_out} in the top assembly")
                if n_in > 0 and n_out == 0:
                    self.errors.append(f"sub-assembly {g['name']} placed EMPTY ({n_in} parts expected)")
            except Exception as ex:
                self.errors.append(f"sub-assembly {g['name']} NOT PLACED: {str(ex)[:100]}")
                print(f"GROUP NOT PLACED {g['name']}: {ex}")
        self.notes.append("sub-assemblies (WTT-0675 numbering): " + ", ".join(f"{g['name']} {g['title']}" for _, g in sorted(self.groups.items())))
        try:
            se.close_docs_under(self.parts)
        except Exception:
            pass

    # ------------------------------------------------------------------ colours (stage identification)
    @staticmethod
    def colour_key(tag, note, path):
        """User 05-11-2026: vessels and saddles in Protec's own colours (FRP shell off-white, PU saddles black, SS straps),
        pipes and pipe fittings stainless; valves, flow meters, instruments, pumps, couplings keep their library colours."""
        t = (tag or "").upper()
        fn = os.path.basename(path or "").upper()
        if t.startswith("PV ") or "PROTEC_PV_" in fn:
            return "PROTEC"
        if "SADDLE" in t or "SADDLE" in fn:
            return "SADDLE"
        if "STRAP" in t or "STRAP" in fn:
            return "SS"
        if "VICTAULIC" in fn or "COUPLING" in fn or "CLAMP" in fn:
            return None
        if "CIP" in t and re.search(r"\bPIPE|ELBOW|\bTEE|REDUCER|\bCAP\b|END ?CAP|STUB|FLANGE|GROOVE", fn):
            return "CIP"                                     # user 05-11-2026: CIP headers / branches orange
        if re.search(r"PIPE|ELBOW|TEE|REDUCER|CAP|END ?CAP|STUB|FLANGE|GROOVE|BRANCH", fn):
            return "SS"
        return None

    def paint(self, occ, key):
        import win32com.client
        name, rgb = COLOURS[key]
        try:
            doc = self.router.asm
            skey = (id(doc), name)
            if skey not in self._styles:
                fs = doc.FaceStyles
                have = any(win32com.client.dynamic.Dispatch(fs.Item(i)._oleobj_).StyleName == name for i in range(1, fs.Count + 1))
                if not have:
                    st = win32com.client.dynamic.Dispatch(fs.Add(name, "")._oleobj_)
                    st.DiffuseRed, st.DiffuseGreen, st.DiffuseBlue = rgb
                    st.AmbientRed, st.AmbientGreen, st.AmbientBlue = [c * 0.8 for c in rgb]
                self._styles.add(skey)
            for _ in range(2):                 # a style created in this call is not always accepted at the first assignment
                try:
                    occ.Style = name
                    if str(occ.Style) == name:
                        break
                except Exception:
                    pass
        except Exception:
            pass

    def place_pump(self, fit, x, y, dx, tag, note=""):
        """As TrainRO.place_pump but standing on the skid base frame (top of the 80x80 base rails), not on a civil bed."""
        a, b = fit.ports[0], fit.ports[1]
        if fit.kind == "endsuction":
            R = sp.rotation_from_pairs((0, 1, 0), (0, 0, 1), Z, (dx, 0, 0))
        else:
            axis_local = v_unit(v_sub(b["c"], a["c"]))
            R = sp.rotation_from_pairs(fit.up or (0, 1, 0), axis_local, Z, (dx, 0, 0))
        lo, hi = fit.info["bbox"]
        corners = [(cx, cy, cz) for cx in (lo[0], hi[0]) for cy in (lo[1], hi[1]) for cz in (lo[2], hi[2])]
        zmin = min(sp.apply(R, c)[2] for c in corners)
        mid = v_mul(v_add(sp.apply(R, a["c"]), sp.apply(R, b["c"])), 0.5)
        zs = getattr(self, "_z_base", 0.10)                 # pump rails: top flush with the base rails (centre + 0.04)
        t = (x - mid[0], y - mid[1], zs + 0.04 - zmin)
        import copy
        import shutil
        st_m = re.search(r"STAGE (\d)", note.upper())
        label = f"{tag}_STAGE-{st_m.group(1)}" if st_m else tag
        named = os.path.join(self.parts, f"{re.sub(r'[^A-Z0-9-]+', '_', label.upper())}_{re.sub(r'[^A-Z0-9]+', '', getattr(fit, 'label', 'PUMP').upper())}.par")
        try:
            src_stamp = (os.path.getsize(fit.path), int(os.path.getmtime(fit.path)))
            if not os.path.exists(named) or (os.path.getsize(named), int(os.path.getmtime(named))) != src_stamp:
                shutil.copy2(fit.path, named)          # refresh when the library model changed (stale copy kept the old CRN64 pedestal)
            fit = copy.copy(fit)
            fit.path = named
        except Exception:
            pass
        self.put(fit, R, t, f"{label} HP PUMP", note + " (on the skid base frame)")
        # user 05-11-2026: own support under each pump (no continuous rails): two 50x50x3 members across the pump bay under
        # the pump base edges (hole lines x +-0.143), welded flush between the pump-bay base rails (top = base-rail top).
        # Load: pump + motor + water ~350 kg, x2 dynamic, two bolt points per member on a 0.74 m span -> ~68 MPa (50x30x3:
        # ~136 MPa > 123 allowable) -> 50x50x3 is the smallest that passes.
        y0b, y1b = getattr(self, "_pump_bay", (y - 0.56, y + 0.26))
        sq50 = (FSEC("50x50x3"), (0.05, 0.05, 0.003))
        # user 10-11-2026 (#33): the supports must sit under the pump's own base-plate bolt lines, not on one fixed pitch.
        # Grundfos base plates, holes ALONG the port axis (pump x): CRN 32/45/64/90 190 mm (4 x dia 14, 286 across),
        # CRN 10/15/20 130 mm (4 x dia 13.5, 215 across); CRN 3/5 100 mm; CRN 95-155 ~250 mm. Bolts M12 (hole - 2).
        half = PUMP_BOLT_PITCH.get(re.sub(r"[^A-Z0-9]", "", getattr(fit, "label", "").upper())[:6], None)
        if half is None:
            m_ = re.search(r"CRN\s*-?(\d+)", getattr(fit, "label", "").upper() + " " + note.upper())
            n_ = int(m_.group(1)) if m_ else 64
            half = 0.05 if n_ <= 5 else 0.065 if n_ <= 20 else 0.095 if n_ <= 90 else 0.125
        for sx in (1.0, -1.0):
            a_s, b_s = (x + sx * half, y0b + 0.04, zs + 0.015), (x + sx * half, y1b - 0.04, zs + 0.015)
            self.forced("01-02", self.frames, sq50[0], sq50[1], [(a_s, b_s)], f"PUMP SUPPORT {label} 50x50x3")
            self.rec(a_s, b_s, 0.031, f"PUMP SUPPORT {label}", kind="frame")
        self.notes.append(f"{label}: base bolted (M12, Grundfos holes {int(round(2*half*1000))} mm apart along the pump) on its own pair of 50x50x3 supports across the pump bay (~68 MPa at x2 dynamic)")
        pa, pb = v_add(sp.apply(R, a["c"]), t), v_add(sp.apply(R, b["c"]), t)
        na, nb = sp.apply(R, a["n"]), sp.apply(R, b["n"])
        if fit.kind != "endsuction" and (pb[0] - pa[0]) * dx < 0:
            pa, pb, na, nb = pb, pa, nb, na
        return pa, pb, na, nb

    # ------------------------------------------------------------------ catalogue
    def dn_line(self, key, default):
        return _dn((self.d.get("lines") or {}).get(key, {}).get("dn"), default)

    def stage(self, s):
        return next(a for a in self.d["array"] if int(a["stage"]) == int(s))

    def flange(self, dn):
        return self.fit("flange", dn, "CLS150", [LIB + rf"\FLANGE\SS\ASME\SS316L\WTT-THICK\CLS150\FLANGE_DN{dn}_ASME(WTT)_CLS150_SS316L.par"], required=False)

    def stubend(self, dn, order=None):
        """Library stub end; order 'lap' = lap face first (flange_set), 'pipe' = pipe end first (flange_in)."""
        f = self._stubend_lib(dn)
        if f is None or order is None or len(f.ports) < 2:
            return f
        key = ("stub_order", dn, order)
        if key not in self._fits:
            a, b = f.pair()
            lap, pipe_ = (a, b) if a["r"] >= b["r"] else (b, a)
            first, second = (lap, pipe_) if order == "lap" else (pipe_, lap)
            self._fits[key] = sp.Fitting(f.path, "stubend", dn, ports=[dict(c=first["c"], n=first["n"], r=first["r"]), dict(c=second["c"], n=second["n"], r=second["r"])],
                                         info=f.info)
        return self._fits[key]

    def _stubend_lib(self, dn):
        return self.fit("stubend", dn, "SCH10", [NEW + rf"\SS316L\SCH-10\STUBEND\STUBEND_ASME_SS316L_SCH10_DN{dn}.par",   # NEW library first
                                                 LIB + rf"\STUB ENDS\SS\ASME\SS316L\SCH-10\DN{dn}_STUBEND_SN_SCH10_SS316L.par",
                                                 LIB + rf"\STUB ENDS\SS\ASME\SS316L\SCH-05\DN{dn}_STUBEND_SN_SCH05_SS316L.par",
                                                 LIB + rf"\STUB ENDS\SS\ASME\SS316L\SCH-40\DN{dn}_STUBEND_SN_SCH40_SS316L.par",
                                                 rf"PROJECT (2025)\WTT-0805-VARDHMAN BRINE REMOVAL PLANT\3D DESIGN\COMBINATION OF BRINE,NF&SF\3D REV04\DN{dn}_STUBEND.par"], required=False)

    @staticmethod
    def high_pressure(tag):
        """Lines after the HP pump up to the reject control valve: stage feed / concentrate, boosters, their valves."""
        t = str(tag or "").upper()
        if any(w in t for w in ("PERMEATE", "OUTLET", "CIP FEED HEADER", "CIP RETURN HEADER", "CIP FEED INLET", "CIP RETURN OUTLET")):
            return False
        return bool(re.search(r"STAGE \d (FEED|CONC)|HPP|3PBV CIP (FEED|RETURN) S\d|PBFV CIP FEED S1", t))

    def gasket(self, dn, tag=""):
        if self.high_pressure(tag):
            g = self.fit("gasket_m", dn, "CLS150", [NEW + rf"\GASKET\METALIC GASKET\ASME\CLS-150\METALIC GASKET_ASME_SS316_CLS-150_DN{dn}.par"], required=False)
            if g is not None and len(g.ports) > 1:
                return g
        return self.fit("gasket", dn, "ASME", [LIB + rf"\GASKET\ASME\EPDM\gasket_dn{dn}_asme_epdm.par"], required=False)

    def bolt_set(self, dn, span=None, hole=None):
        """Bolt sized from the flange hole (M + 2 <= hole), length = stack + washer + nut + 2 threads -> next library length."""
        m = bolt_for_hole(hole) if hole else bolt_for_hole(HOLE_CL150.get(dn, 19.1))
        need = (span or 0.06) * 1000 + 3 + 0.8 * m + 2 * max(1.0, 0.15 * m)
        L = next((x for x in BOLT_LEN.get(m, (70,)) if x >= need), BOLT_LEN.get(m, (70,))[-1])
        bolt = self.fit("bolt", m, f"L{L}", [LIB + rf"\FASTENER\HEX. BOLTS\SS316\M{m}\M{m}x{L}_HEX.BOLT_SS316.par",
                                             NEW + rf"\FASTENER\SS316\HEX. BOLTS\M{m}\M{m}x{L}_HEX.BOLT_SS316.par"], ports=[], required=False)
        nut = self.fit("nut", m, "SS", [LIB + rf"\FASTENER\HEX. NUT\SS316\M{m}_HEX_NUT_SS316.par", NEW + rf"\FASTENER\SS316\HEX. NUT\M{m}_HEX_NUT_SS316.par"], ports=[], required=False)
        washer = self.fit("washer", m, "SS", [LIB + rf"\FASTENER\PLAIN WASHER\SS316\M{m} PLAIN WASHER _SS316.par",
                                              LIB + rf"\FASTENER\PLAIN WASHER\SS316\M{m} PLAIN WASHER_SS316.par"], ports=[], required=False)
        return bolt, nut, washer, m

    def pbv3(self, dn):
        """3-way pneumatic ball valve (flanged) from WTT project models; None when nothing fits."""
        cands = {150: [r"PRASATH\WTT-0765\3pbv_dn150_class150.par"],
                 100: [r"PRASATH\WTT-0765\3pbv_dn100_class150.par", r"PRASATH\RO1\RO\3PBV_DN100_SS316_ASM.asm"],
                 80: [r"DHIVAKAR\WTT-0675 FILTRATION STEP FILE\3PBV_DN80-CLASS300_ASM.asm"],
                 65: [r"PRASATH\RO1\RO\3PBV_DN65_SS316.par", r"PRASATH\LB TEX-0486\STEP FILES\3PBV_DN65_SS316_4.par", r"PRASATH\RO1\RO\3PBV_DN65_SS316_ASM.asm"],
                 50: [r"PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\WTT-0871-RO& RRO\3PBV_ASME_CLASS300_DN50.asm", r"PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\WTT-0871-RO& RRO\3PBV_EN_PN40_DN50.asm",
                      r"DHIVAKAR\WTT-0675 FILTRATION STEP FILE\3PBV_DN50_CLASS300_ASME_SS316_ASM.asm"],
                 40: [r"DHIVAKAR\WTT-0675 FILTRATION STEP FILE\3PBV_DN40_CLASS300_ASME_SS316_ASM.asm"],
                 32: [r"PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\WTT-0871-RO& RRO\3PBV_ASME_CLASS300_DN32.asm"]}
        f = None
        for rel in cands.get(dn, []):
            try:
                f = self.fit("pbv3", dn, f"3W-{os.path.basename(rel)[:12]}", [rel], up=(0.0, 0.0, 1.0), required=False)
            except Exception:
                f = None
            if f is not None and len(f.ports) >= 3:
                break
            f = None
        if f is None:
            self.todo.append(f"no 3-way pneumatic valve DN{dn} with measurable ports on the share: CIP tap of that line modelled as a plain branch (valve to be added)")
        return f

    @staticmethod
    def three_ports(fit):
        """(run in, run out, branch) of a 3-way valve: the in-line pair plus the remaining port whose radius
        matches the run (an actuator flange is bigger, bolt holes smaller)."""
        a, b = fit.pair()
        rest = [p for p in fit.ports if p is not a and p is not b]
        if not rest:
            return a, b, None
        c = min(rest, key=lambda p: abs(p["r"] - a["r"]))
        return a, b, c

    def pbv_or_none(self, dn):
        for pn in (16, 40, 10, 63):
            try:
                f = self.fit("pbv", dn, f"PN{pn}", NEW + rf"\VALVES\PBV\2-WAY\ASME\WELDED END\SS316\PN{pn}\PNEUMATIC-BV-DN{dn}-ASME-SS316-PN{pn}-WE.par",
                             ports=pbv_ports(dn), up=(0.0, 1.0, 0.0), required=False)
                if f is not None:
                    return f
            except Exception:
                continue
        return None

    def tube60(self):
        return (FSEC("60x40x3"), (0.06, 0.04, 0.003))

    def frame_paths(self, section_rel, size, paths, tag):
        return self.forced("01-02", self._frame_paths, section_rel, size, paths, tag)

    def _frame_paths(self, section_rel, size, paths, tag):
        """Native structural frames along connected 3D sketch paths (Solid Edge mitres the corners of a path); when the
        path call is refused the verticals stay full length and the cross member is cut to butt between them."""
        sec_path = se.share_path(section_rel)
        if not os.path.exists(sec_path):
            sec_path = None
        native, fallback = 0, 0
        hw = size[0] / 2
        for pts in paths:
            if sec_path:
                try:
                    sk = self.asm.Sketches3D.Add()
                    lines = [sk.Lines3D.Add(*pts[i], *pts[i + 1]) for i in range(len(pts) - 1)]
                    for i in range(len(lines) - 1):
                        try:
                            sk.Relations3D.AddConnect(lines[i], 2, lines[i + 1], 1)
                        except Exception:
                            pass
                    self.asm.StructuralFrames.AddByOrientation(sec_path, "", len(lines), lines)
                    native += 1
                    continue
                except Exception as ex:
                    self.errors.append(f"{tag}: path frame refused ({ex}); butt-jointed members used")
            if len(pts) == 3:                        # extension corner: cross butts on the leg side, leg full height
                p0, p1, p2 = pts
                self.frames(section_rel, size, [(p2, v_add(p1, (0, 0, hw))), (p0, v_sub(p1, v_mul(v_unit(v_sub(p1, p0)), hw)))], tag)
                fallback += 1
                continue
            p0, p1, p2, p3 = pts
            top = (tuple(v_add(p1, v_mul(v_unit(v_sub(p2, p1)), hw))), tuple(v_sub(p2, v_mul(v_unit(v_sub(p2, p1)), hw))))
            self.frames(section_rel, size, [(p0, v_add(p1, (0, 0, hw))), (p3, v_add(p2, (0, 0, hw))), top], tag)
            fallback += 1
        self.log(tag, os.path.basename(sec_path or "generated"), (0, 0, 0), f"{native} mitred path frames, {fallback} butt-jointed")

    def vbolt(self, bolt, p_under_head, tag, note="", up=False):
        """Vertical bolt with the underside of the head at p_under_head: shank down (default) or up (head below)."""
        if bolt is None:
            return
        lo, hi = bolt.info["bbox"]
        ext = [hi[i] - lo[i] for i in range(3)]
        ax_i = ext.index(max(ext))
        ax_local = [0.0, 0.0, 0.0]
        ax_local[ax_i] = 1.0
        head_at_lo = abs(lo[ax_i]) < abs(hi[ax_i])
        d = (0.0, 0.0, 1.0) if up else (0.0, 0.0, -1.0)
        dir_local = ax_local if head_at_lo else v_neg(ax_local)
        R = sp.rotation_from_pairs(dir_local, sp.any_perp(dir_local), d, sp.any_perp(d))
        lo_pt = [0.0, 0.0, 0.0]
        lo_pt[ax_i] = lo[ax_i] if head_at_lo else hi[ax_i]
        self.router.put(bolt.path, R, v_sub(p_under_head, sp.apply(R, lo_pt)), tag, note)

    def adapt_items(self, dn_from, dn_to):
        if dn_from == dn_to:
            return []
        ad = self.adapt(dn_from, dn_to)
        if ad is None:
            return []
        if isinstance(ad, tuple) and ad[0] == "chain":
            return [(c[1], True) if isinstance(c, tuple) else (c, False) for c in ad[1]]
        if isinstance(ad, tuple) and ad[0] == "rev":
            return [(ad[1], True)]
        return [(ad, False)]

    def adapt_len(self, dn_from, dn_to):
        return sum(v_len(v_sub(f.pair()[1]["c"], f.pair()[0]["c"])) for f, _ in self.adapt_items(dn_from, dn_to))

    def place_adapt(self, dn_from, dn_to, p, d, tag):
        cur = p
        self._flanged_pts = getattr(self, "_flanged_pts", []) + [tuple(p)]
        for f, flip in self.adapt_items(dn_from, dn_to):
            cur = self.router.place_inline(f, cur, d, f"{tag} REDUCER", up=Z if hz(d) else X, flip=flip)
        self._flanged_pts = getattr(self, "_flanged_pts", []) + [tuple(cur)]
        return cur

    # ------------------------------------------------------------------ geometry helpers
    def rec(self, p0, p1, r, tag, kind="pipe"):
        self.segs.append((tuple(p0), tuple(p1), r, tag, kind))

    def run(self, dn, pts, tag, inline=None, start=None, end=None, sch="SCH-10", path=True):
        """A routed line (pipes + elbows through axis-aligned points), recorded for the fouling check and
        as an editable 3D path sketch."""
        self._ends = getattr(self, "_ends", []) + [(tag, tuple(pts[0]), start is not None, OD[dn] / 2), (tag, tuple(pts[-1]), end is not None, OD[dn] / 2)]
        spec = self.pipe_spec(dn, sch)
        for i in range(len(pts) - 1):
            self.rec(pts[i], pts[i + 1], OD[dn] / 2, tag)
        if path:
            self.paths.append((tag, list(pts)))
        return self.router.route(spec, pts, tag, inline=inline or {}, start=start, end=end)

    def pipe(self, dn, p0, p1, tag, note="", sch="SCH-10"):
        spec = self.pipe_spec(dn, sch)
        self.rec(p0, p1, OD[dn] / 2, tag)
        self.router.pipe(spec["pipe"], p0, p1, tag, note, axis=spec["axis"])

    def coupling(self, dn, p_a, p_b, tag):
        """Victaulic coupling centred between two grooved ends (chain joint, or port to stub)."""
        vic = self.victaulic(dn)
        a, b = vic.pair()
        mid = v_mul(v_add(p_a, p_b), 0.5)
        ax = v_unit(v_sub(p_a, p_b))
        R = sp.rotation_from_pairs(a["n"], sp.any_perp(a["n"]), v_neg(ax), sp.any_perp(ax))
        t = v_sub(mid, sp.apply(R, v_mul(v_add(a["c"], b["c"]), 0.5)))
        self.router.put(vic.path, R, t, f"VICTAULIC DN{dn}", tag)

    GP_LENGTHS = list(range(50, 121, 5)) + list(range(130, 401, 10))

    def groove_pipe(self, dn, length):
        """WTT library groove pipe (SS316L SCH-40, grooved for Victaulic) of the stocked length nearest `length` (m)."""
        Lmm = min(self.GP_LENGTHS, key=lambda v: (abs(v / 1000.0 - length), v))
        rels = [NEW + rf"\SS316L\SCH-40\GROOVE PIPE\SS316L\DN-{dn}\GP_SS316L_DN{dn}-{Lmm}MM.par",
                NEW + rf"\SS316L\SCH-40\GROOVE PIPE\SS316L\DN-{dn}\GP_SS316L_DN{dn}_{Lmm}MM.par"]
        f = self.fit("gpl", dn, f"L{Lmm}", rels, required=False)
        if f is not None and len(f.ports) >= 2:
            return f, Lmm / 1000.0
        return None, 0.0

    @staticmethod
    def pen_cut(r_hdr, r_br):
        """Penetration depth short of the header axis: branch cut to the header saddle line + 5 mm cutting allowance."""
        return max(0.0, math.sqrt(max(r_hdr * r_hdr - r_br * r_br, 0.0)) - 0.005)

    def pen_stub(self, dn, p_face, d_in, L, tag, r_hdr=None):
        """Groove pipe (library, port DN, nearest stocked length) from a vessel port face along d_in into the header
        centreline (penetration); Victaulic of the same DN centred on the port face."""
        if r_hdr:
            L = L - self.pen_cut(r_hdr, OD[dn] / 2)
        gp_, Lg = self.groove_pipe(dn, L)
        sp_ = gp_ if gp_ is not None else self.spool(dn, L, f"{tag} GP STUB DN{dn}")
        self.rec(p_face, v_add(p_face, v_mul(d_in, Lg or L)), OD[dn] / 2, f"{tag} GP STUB")
        self.router.place_inline(sp_, p_face, d_in, f"{tag} GROOVE PIPE DN{dn}", up=Z if hz(d_in) else X)
        self.coupling(dn, v_add(p_face, v_mul(d_in, -0.0015)), v_add(p_face, v_mul(d_in, 0.0015)), f"{tag} port joint")

    def _flat(self, fit, p, d, tag):
        lo, hi = fit.info["bbox"]
        ext = [hi[i] - lo[i] for i in range(3)]
        ax_i = ext.index(min(ext))
        ax_local = [0.0, 0.0, 0.0]
        ax_local[ax_i] = 1.0
        R = sp.rotation_from_pairs(ax_local, sp.any_perp(ax_local), d, sp.any_perp(d))
        c_local = [(lo[i] + hi[i]) / 2 for i in range(3)]
        self.router.put(fit.path, R, v_sub(p, sp.apply(R, c_local)), tag)

    def bolts(self, dn, p_face, d, t_fl, tag):
        """Bolt set around a flange pair at p_face (joint plane), bolts along d, nut + washer beyond. Pump nozzles (tag HPP)
        are EN PN40 flanges (Grundfos CRN): their bolt count, PCD and hole; others ASME CL150."""
        span = 2 * t_fl + 0.006 + 0.012
        if "HPP" in str(tag).upper() and dn in PN40:
            n, pcd, hole = PN40[dn]
        else:
            n, pcd, hole = NBOLT.get(dn, 4), PCD.get(dn, OD[dn] + 0.06), HOLE_CL150.get(dn, 19.1)
        bolt, nut, washer, m = self.bolt_set(dn, span, hole)
        if bolt is None:
            return
        rad = pcd / 2
        u = sp.any_perp(d)
        w = sp.v_cross(d, u)
        lo, hi = bolt.info["bbox"]
        ext = [hi[i] - lo[i] for i in range(3)]
        ax_i = ext.index(max(ext))
        ax_local = [0.0, 0.0, 0.0]
        ax_local[ax_i] = 1.0
        head_at_lo = abs(lo[ax_i]) < abs(hi[ax_i])
        p_head = v_sub(p_face, v_mul(d, t_fl + 0.01))
        for k in range(n):
            ang = (k + 0.5) * 2 * math.pi / n
            c = v_add(p_head, v_add(v_mul(u, rad * math.cos(ang)), v_mul(w, rad * math.sin(ang))))
            dir_local = ax_local if head_at_lo else v_neg(ax_local)
            R = sp.rotation_from_pairs(dir_local, sp.any_perp(dir_local), d, sp.any_perp(d))
            lo_pt = [0.0, 0.0, 0.0]
            lo_pt[ax_i] = lo[ax_i] if head_at_lo else hi[ax_i]
            self.router.put(bolt.path, R, v_sub(c, sp.apply(R, lo_pt)), f"BOLT M{m} {tag}")
            if washer is not None:
                self._flat(washer, v_add(c, v_mul(d, span)), d, f"WASHER M{m} {tag}")
            if nut is not None:
                self._flat(nut, v_add(c, v_mul(d, span + 0.004)), d, f"NUT M{m} {tag}")

    def flange_set(self, dn, p_face, d_out, tag):
        self._flanged_pts = getattr(self, "_flanged_pts", []) + [tuple(p_face)]
        """From an equipment flange face at p_face outward along d_out: gasket, loose flange, stub end,
        bolt set. Returns the pipe start point (stub end pipe side)."""
        g, fl, st = self.gasket(dn, tag), self.flange(dn), self.stubend(dn, "lap")
        cur = p_face
        if g is not None and len(g.ports) > 1:
            cur = self.router.place_inline(g, cur, d_out, f"GASKET DN{dn}", up=Z if hz(d_out) else X)
        else:
            cur = v_add(cur, v_mul(d_out, 0.003))
        p_fl0 = cur
        t_fl = 0.02
        if fl is not None and len(fl.ports) > 1:
            cur = self.router.place_inline(fl, cur, d_out, f"FLANGE DN{dn} CLS150", up=Z if hz(d_out) else X)
            t_fl = v_len(v_sub(cur, p_fl0))
        else:
            cur = v_add(cur, v_mul(d_out, t_fl))
        if st is not None and len(st.ports) > 1:
            # stub end: lap face on the flange front (p_fl0), body back through the flange
            a, b = st.pair()
            Ls = v_len(v_sub(b["c"], a["c"]))
            self.router.place_inline(st, p_fl0, d_out, f"STUB END DN{dn}", up=Z if hz(d_out) else X)
            cur = v_add(p_fl0, v_mul(d_out, Ls))
        self.bolts(dn, p_face, d_out, t_fl, tag)
        self._flanged_pts = getattr(self, "_flanged_pts", []) + [tuple(cur)]
        return cur

    def flange_in(self, dn, p_pipe_end, d, tag):
        self._flanged_pts = getattr(self, "_flanged_pts", []) + [tuple(p_pipe_end)]
        """Pipe side -> stub end (lap face forward), loose flange, gasket -> equipment face. Returns
        (equipment face point, flange thickness)."""
        st, fl, g = self.stubend(dn, "pipe"), self.flange(dn), self.gasket(dn, tag)
        cur = p_pipe_end
        if st is not None and len(st.ports) > 1:
            a, b = st.pair()
            Ls = v_len(v_sub(b["c"], a["c"]))
            self.router.place_inline(st, cur, d, f"STUB END DN{dn}", up=Z if hz(d) else X)
            cur = v_add(cur, v_mul(d, Ls))
        p_lap = cur
        t_fl = 0.02
        if fl is not None and len(fl.ports) > 1:
            a, b = fl.pair()
            t_fl = v_len(v_sub(b["c"], a["c"]))
            self.router.place_inline(fl, v_sub(p_lap, v_mul(d, t_fl)), d, f"FLANGE DN{dn} CLS150", up=Z if hz(d) else X)
        if g is not None and len(g.ports) > 1:
            cur = self.router.place_inline(g, p_lap, d, f"GASKET DN{dn}", up=Z if hz(d) else X)
        else:
            cur = v_add(p_lap, v_mul(d, 0.003))
        return cur, t_fl

    def flanged_inline(self, fit, dn, p_in, d, tag, up=None):
        """pipe -> stub end / flange / gasket -> flanged fitting -> gasket / flange / stub end -> pipe, as one sub-assembly."""
        with self.part_set(f"{tag} SET"):
            return self._flanged_inline(fit, dn, p_in, d, tag, up)

    def _clear_up(self, fit, p_in, d, up_pref, tag):
        """User 05-11-2026: pneumatic valves with actuator + limit switch must not fall into the frame - the actuator side is
        the preferred one if the whole valve envelope is clear of frame members, vessels, other lines and other valve bodies,
        else the first clear one of the horizontal sides / the opposite side (down last)."""
        info = getattr(fit, "info", None) or {}
        bb = info.get("bbox")
        if not bb or len(fit.ports) < 2:
            return up_pref
        lo, hi = bb
        a, b = fit.pair()
        up_local = fit.up or sp.any_perp(a["n"])
        if abs(v_dot(up_local, a["n"])) > 0.9:
            up_local = sp.any_perp(a["n"])
        corners = [(x_, y_, z_) for x_ in (lo[0], hi[0]) for y_ in (lo[1], hi[1]) for z_ in (lo[2], hi[2])]
        d = v_unit(d)

        def pt_box(q, l_, h_):
            return math.sqrt(sum(max(l_[k] - q[k], 0.0, q[k] - h_[k]) ** 2 for k in range(3)))

        def hits(blo, bhi):
            l2 = tuple(c + 0.004 for c in blo)
            h2 = tuple(c - 0.004 for c in bhi)
            for a_, b_, r_, stg, kind in self.segs:
                if kind not in ("frame", "vessel", "pipe", "fitting", "equipment"):
                    continue
                if any(min(a_[k], b_[k]) - r_ > h2[k] or max(a_[k], b_[k]) + r_ < l2[k] for k in range(3)):
                    continue
                if kind in ("pipe", "fitting"):
                    u_ = v_sub(b_, a_)
                    if v_len(u_) > 1e-6 and abs(v_dot(v_unit(u_), d)) > 0.99:
                        w_ = v_sub(a_, p_in)
                        if v_len(v_sub(w_, v_mul(d, v_dot(w_, d)))) < 0.006:
                            continue                                  # the valve's own line
                    if min(pt_box(a_, l2, h2), pt_box(b_, l2, h2)) < 0.01 and stg.split()[0] in tag:
                        continue
                L_ = v_len(v_sub(b_, a_))
                n_s = max(2, int(L_ / 0.02) + 1)
                if min(pt_box(v_add(a_, v_mul(v_sub(b_, a_), i / (n_s - 1))), l2, h2) for i in range(n_s)) < r_:
                    return stg
            own = group_of(tag)
            for l_b, h_b, btg, bcode in self.bodies:
                if own is not None and bcode == own:
                    continue
                if all(min(h2[k], h_b[k]) - max(l2[k], l_b[k]) > 0.0 for k in range(3)):
                    return btg
            return None
        cands = [up_pref] + [c for c in (X, Y, v_neg(X), v_neg(Y), Z) if abs(v_dot(c, d)) < 0.1 and v_dot(c, up_pref) < 0.9 and v_dot(c, up_pref) > -0.9]
        cands += [v_neg(up_pref)] + ([v_neg(Z)] if abs(v_dot(Z, d)) < 0.1 else [])
        first_hit = None
        act_hits = []
        for up in cands:
            if abs(v_dot(up, d)) > 0.1:
                continue
            R = sp.rotation_from_pairs(a["n"], up_local, v_neg(d), up)
            t = v_sub(p_in, sp.apply(R, a["c"]))
            w = [v_add(sp.apply(R, c), t) for c in corners]
            blo = tuple(min(q[k] for q in w) for k in range(3))
            bhi = tuple(max(q[k] for q in w) for k in range(3))
            h_ = hits(blo, bhi)
            if h_ is None:
                if up is not up_pref:
                    self.notes.append(f"{tag}: actuator turned to ({up[0]:.0f}, {up[1]:.0f}, {up[2]:.0f}) - preferred side blocked by {first_hit}")
                return up
            first_hit = first_hit or h_
            act_hits.append(f"({up[0]:.0f},{up[1]:.0f},{up[2]:.0f}) {h_}")
        self.todo.append(f"{tag}: actuator / limit switch has no clear side - " + "; ".join(act_hits) + " - check by hand")
        return up_pref

    def _flanged_inline(self, fit, dn, p_in, d, tag, up=None):
        p_face, t_fl = self.flange_in(dn, p_in, d, tag)
        up_ = up or (Z if hz(d) else X)
        if re.search(r"PBFV|PBV|AGV|GLV|ACTUAT|PNEU", str(tag).upper()):
            up_ = self._clear_up(fit, p_face, d, up_, tag)
        cur = self.router.place_inline(fit, p_face, d, tag, up=up_)
        self.bolts(dn, p_face, d, t_fl, tag + " IN")
        self.rec(p_in, cur, OD[dn] / 2 + 0.03, tag, kind="fitting")
        return self.flange_set(dn, cur, d, tag + " OUT")

    def cip_valve(self, fit, dn, p_in, d, tag, branch, to, via_x=None):
        """Flanged 3-way valve in line at p_in along d; its branch port faces `branch`; the branch pipe runs
        (optionally first along the branch to via_x) then across Y and to the CIP header centreline at
        (y_to, z_to) = penetration; `to` may also be a function p_branch -> [points] (explicit route, [] = flanged
        battery-limit branch).  A line without a 3-way valve of its own size gets the next size up between an
        expansion and a reduction (user 04-11-2026).  Returns the run outlet (pipe start) and records the branch end."""
        _set = self.part_set(f"{tag} SET")
        _set.__enter__()
        dn_line = dn
        if fit is None or len(fit.ports) < 3:
            fit = None
            for cand in (65, 80, 100, 150):
                if cand > dn:
                    f2 = self.pbv3(cand)
                    if f2 is not None and len(f2.ports) >= 3:
                        fit, dn = f2, cand
                        break
        if dn != dn_line:
            p_in = self.place_adapt(dn_line, dn, p_in, d, f"{tag} EXPANSION")
            self.notes.append(f"{tag}: DN{dn} 3-way valve on the DN{dn_line} line (expansion / reduction both sides and on the branch)")
        p_face, t_fl = self.flange_in(dn, p_in, d, tag)
        if fit is not None:
            a, b, c = self.three_ports(fit)
            if tag in getattr(self, "_flip_act", ()):
                a, b = b, a                                         # 180 deg about the branch axis: actuator to the other side
            R = sp.rotation_from_pairs(a["n"], c["n"], v_neg(d), branch)
            t = v_sub(p_face, sp.apply(R, a["c"]))
            self.router.put(fit.path, R, t, tag, "3-way pneumatic ball valve (CIP)")
            p_out = v_add(sp.apply(R, b["c"]), t)
            p_br = v_add(sp.apply(R, c["c"]), t)
        else:
            p_out = v_add(p_face, v_mul(d, 0.12))
            p_br = v_add(v_mul(v_add(p_face, p_out), 0.5), v_mul(branch, OD[dn] / 2))
            self.pipe(dn, v_add(v_mul(v_add(p_face, p_out), 0.5), v_mul(branch, -OD[dn] / 2)), p_br, f"{tag} BRANCH STUB")
        self.bolts(dn, p_face, d, t_fl, tag + " IN")
        self.rec(p_in, p_out, OD[dn] / 2 + 0.05, tag, kind="fitting")
        cur = self.flange_set(dn, p_out, d, tag + " OUT")
        p_bp = self.flange_set(dn, p_br, branch, tag + " BRANCH") if fit is not None else p_br
        if dn != dn_line:
            cur = self.place_adapt(dn, dn_line, cur, d, f"{tag} REDUCTION")
            p_bp = self.place_adapt(dn, dn_line, p_bp, branch, f"{tag} BRANCH REDUCTION")
        dn = dn_line
        _set.__exit__(None, None, None)
        dn_b = (getattr(self, "_branch_dn", {}) or {}).get(str(tag))
        if dn_b and dn_b != dn_line and callable(to):
            p_bp = self.place_adapt(dn_line, dn_b, p_bp, branch, f"{tag} BRANCH REDUCER")
        if callable(to):
            pts = [p_bp] + list(to(p_bp))
            for yh, zh, rh in getattr(self, "_pen_headers", []):        # CIP branch into a header: profile cut + 5 mm
                if len(pts) >= 2 and abs(pts[-1][1] - yh) < 0.005 and abs(pts[-1][2] - zh) < 0.005:
                    self._branches = getattr(self, "_branches", []) + [(str(tag), pts[-1], OD[dn_line] / 2, rh)]
                    u_ = v_unit(v_sub(pts[-1], pts[-2]))
                    pts[-1] = v_sub(pts[-1], v_mul(u_, self.pen_cut(rh, OD[dn_line] / 2)))
                    break
            if len(pts) >= 2:
                self.run(dn_b or dn, pts, f"{tag} BRANCH")
            else:
                if tag not in getattr(self, "_quiet_bl", set()):
                    self.todo.append(f"{tag}: branch flanged at ({p_bp[0]:.2f}, {p_bp[1]:.2f}, {p_bp[2]:.2f}) - battery limit (CIP line off skid)")
            self.cip_ends[tag] = pts[-1]
            return cur
        y_to, z_to = to
        pts = [p_bp]
        if hz(branch):
            if via_x is not None and abs(via_x - p_bp[0]) > 0.004:
                pts.append((via_x, p_bp[1], p_bp[2]))
            x0 = pts[-1][0]
            if abs(p_bp[1] - y_to) > 0.004:
                pts.append((x0, y_to, p_bp[2]))
            if abs(pts[-1][2] - z_to) > 0.004:
                pts.append((x0, y_to, z_to))
        else:
            pts.append((p_bp[0], p_bp[1], z_to))
            if abs(p_bp[1] - y_to) > 0.004:
                pts.append((p_bp[0], y_to, z_to))
        if len(pts) >= 2:
            self.run(dn, pts, f"{tag} BRANCH")
        self.cip_ends[tag] = pts[-1]
        return cur

    def pipt(self, bar):
        f = super().pipt(bar)
        if f is not None and bar > 6:
            f.dial = (0.0, -1.0, 0.0)                     # WTT PI-PT SCH10 set: gauge dial along local -Y
        return f

    NPS = {15: 0.5, 20: 0.75, 25: 1.0, 32: 1.25, 40: 1.5, 50: 2.0, 65: 2.5, 80: 3.0, 100: 4.0, 125: 5.0, 150: 6.0, 200: 8.0}

    @staticmethod
    def elbow_ce(dn):
        """Centre-to-end of the library elbow: WTT-SE NEW LIBRARY uses SHORT RADIUS elbows (ASME B16.28: 1 x NPS)."""
        return max(0.025, 0.0254 * RackRO.NPS.get(dn, dn / 25.0))

    def _pipt_tapping(self, fit, p_wall, d, tag, note=""):
        """User 05-11-2026 (WTT-0871 detail): instrument always upright - on top of a horizontal pipe, or on a DN15 tapping +
        LR elbow off a vertical one. The spot is searched on the instrument's own pipe (side, then sliding along it, down on a
        vertical line, clear of the elbows) until the whole set (~0.26 x 0.26 x 0.45 m) is clear of frame, vessels, lines
        and valve bodies and stays under the height limit (frame + 50 mm)."""
        el = self.fit("elbow", 15, "LR10", [NEW + r"\SS316L\SCH-10\ELBOW\LONG RADIUS\ELBOW_ASME_SS316L_LR_SCH-10_DN15.par"], required=False)
        if el is None or len(el.ports) < 2:
            return None
        a, b = el.ports[0], el.ports[1]
        if abs(v_dot(a["n"], b["n"])) > 0.2:
            return None
        host0 = None
        for a_, b_, r_, stg, kind in self.segs:
            if kind == "pipe" and v_len(v_sub(b_, a_)) > 0.05 and abs(seg_dist(p_wall, p_wall, a_, b_) - r_) < 0.004:
                host0 = (a_, b_, r_, stg)
                break
        if host0 is None:
            return None
        od_dn = {round(v, 4): k for k, v in OD.items()}
        g0 = group_of(host0[3])
        hosts = [host0] + sorted([(a_, b_, r_, stg) for a_, b_, r_, stg, kind in self.segs
                                  if kind == "pipe" and (stg == host0[3] or (g0 is not None and group_of(stg) == g0 and "STUB" not in stg.upper()
                                                                               and "GROOVE" not in stg.upper()))
                                  and (a_, b_, r_) != host0[:3] and r_ > 0.02
                                  and v_len(v_sub(b_, a_)) > 2 * self.elbow_ce(od_dn.get(round(2 * r_, 4), 50)) + 0.30
                                  and seg_dist(p_wall, p_wall, a_, b_) < 0.8],
                                 key=lambda h: (h[3] != host0[3], seg_dist(p_wall, p_wall, h[0], h[1])))
        hits = []
        self._pipt_ref = p_wall
        for hi_, host_ in enumerate(hosts):
            res = self._pipt_on(fit, p_wall if hi_ == 0 else None, d, tag, note, host_, el, a, b, hits)
            if res is not None:
                return res
        self.todo.append(f"{tag}: no clear upright spot on its line ({'; '.join(hits[:40])}) - placed as routed, check by hand")
        return None

    def _pipt_on(self, fit, p_wall, d, tag, note, host_, el, a, b, hits):
        """One host segment of the instrument's line: try top / sides, sliding along it; place and return, or None."""
        a_h, b_h, r_h, _ = host_
        host = (a_h, b_h, r_h)
        ax = v_unit(v_sub(b_h, a_h))
        L_h = v_len(v_sub(b_h, a_h))
        vert = abs(ax[2]) > 0.9
        od_dn = {round(v, 4): k for k, v in OD.items()}
        ce = self.elbow_ce(od_dn.get(round(2 * r_h, 4), 50))
        p_ref = p_wall if p_wall is not None else getattr(self, "_pipt_ref", None)
        if p_ref is not None:
            t0 = v_dot(v_sub(p_ref, a_h), ax)                  # start at the point nearest the intended spot (vessel in / out)
        else:
            t0 = (L_h - ce - 0.06) if (vert and ax[2] > 0) else ((ce + 0.06) if vert else L_h / 2)
        t0 = min(max(t0, ce + 0.06), L_h - ce - 0.06)
        z_max = getattr(self, "_H", 2.10) + 0.05 - 0.005
        Lh, HS = 0.12, 0.47                                 # tapping, set height over its base
        FWX, FWY = 0.18, 0.07                               # set half footprint: gauge + PT side by side along X, dial to +-Y

        def blocked(lo, hi):
            l2, h2 = tuple(c + 0.003 for c in lo), tuple(c - 0.003 for c in hi)
            for a_, b_, r_, stg, kind in list(self.segs) + list(getattr(self, "_reserved", [])) + list(getattr(self, "_run_rsv", [])):
                if kind not in ("frame", "vessel", "pipe", "fitting", "equipment"):
                    continue
                if (a_, b_, r_) == host:
                    continue
                if any(min(a_[k], b_[k]) - r_ > h2[k] or max(a_[k], b_[k]) + r_ < l2[k] for k in range(3)):
                    continue
                n_s = max(2, int(v_len(v_sub(b_, a_)) / 0.02) + 1)
                for i in range(n_s):
                    q = v_add(a_, v_mul(v_sub(b_, a_), i / (n_s - 1)))
                    if math.sqrt(sum(max(l2[k] - q[k], 0.0, q[k] - h2[k]) ** 2 for k in range(3))) < r_:
                        return stg
            for l_b, h_b, btg, bcode in self.bodies:
                if all(min(h2[k], h_b[k]) - max(l2[k], l_b[k]) > 0.0 for k in range(3)):
                    return btg
            return None
        offs = [0.0, 0.10, 0.20, 0.30, 0.40] if vert else [0.0, 0.10, -0.10, 0.20, -0.20, 0.30, -0.30, 0.45, -0.45, 0.60, -0.60, 0.80, -0.80, 1.00, -1.00]
        sgn = (-1.0 if ax[2] > 0 else 1.0) if vert else 1.0          # vertical line: slide downwards
        dirs = [] if vert else [Z]
        y_mid = getattr(self, "_y_mid", 1.9)
        face = v_neg(Y) if a_h[1] < y_mid else Y                       # vertical line: tapping toward the nearest skid face first
        for c in ([face] if vert else []) + [d, X, Y, v_neg(X), v_neg(Y)]:
            if abs(c[2]) < 0.1 and abs(v_dot(c, ax)) < 0.1 and all(v_dot(c, q) < 0.99 for q in dirs):
                dirs.append(c)
        if not vert:
            dirs.append((0.0, 0.0, -1.0))                  # impulse drop: keeps the set at the vessel outlet on a high line
        for o in offs:
            t = t0 + sgn * o
            if o and not (ce + 0.06 <= t <= L_h - ce - 0.06):
                continue
            c0 = v_add(a_h, v_mul(ax, t))
            for c in dirs:
                drop = None
                if c[2] < -0.9:
                    f_ = face if abs(v_dot(face, ax)) < 0.1 else (X if abs(ax[0]) < 0.1 else Y)
                    f_ = getattr(self, "_pipt_face", {}).get(tag, f_)
                    Ld = max(0.08, (c0[2] - r_h + HS) - z_max + 0.01)
                    p_w = v_add(c0, (0.0, 0.0, -r_h))
                    p1 = v_add(p_w, (0.0, 0.0, -Ld))
                    p2 = v_add(p1, v_mul(f_, 0.176))
                    base = v_add(p2, (0.0, 0.0, 0.0))
                    drop = (p_w, p1, p2, f_)
                    tap = (p_w, p1)
                elif c[2] > 0.9:
                    base = v_add(c0, (0.0, 0.0, r_h))
                    tap = None
                else:
                    base = v_add(v_add(c0, v_mul(c, r_h + Lh + 0.038)), (0.0, 0.0, 0.038))
                    tap = (v_add(c0, v_mul(c, r_h + 0.005)), v_add(c0, v_mul(c, r_h + Lh + 0.02)))
                lo = (base[0] - FWX, base[1] - FWY, base[2] - 0.02)
                hi = (base[0] + FWX, base[1] + FWY, base[2] + HS)
                if hi[2] > z_max:
                    hits.append(f"+{o:.1f} {'top' if tap is None else 'side'}: over the height limit")
                    continue
                if lo[1] < -0.085 or hi[1] > 3.935:
                    hits.append(f"+{o:.1f}: outside the +50 mm envelope")
                    continue
                h_ = blocked(lo, hi)
                if h_ is None and tap is not None:
                    h_ = blocked(tuple(min(tap[0][k], tap[1][k]) - 0.012 for k in range(3)),
                                 tuple(max(tap[0][k], tap[1][k]) + 0.012 for k in range(3)))
                if h_ is None and drop is not None:
                    h_ = blocked(tuple(min(drop[1][k], drop[2][k]) - 0.015 for k in range(3)),
                                 tuple(max(drop[1][k], drop[2][k]) + 0.015 for k in range(3)))
                if h_:
                    hits.append(f"+{o:.1f}: {h_}")
                    continue
                self._in_tap = True
                try:
                    with self.part_set(f"{tag} SET"):
                        if drop is not None:
                            # DN15 impulse line: down from the pipe underside, LR elbow out to the walkway side, LR elbow up
                            p_w, p1, p2, f_ = drop
                            self.pipe(15, p_w, v_add(p1, (0.0, 0.0, 0.038)), f"{tag} IMPULSE DN15")
                            R1 = sp.rotation_from_pairs(a["n"], b["n"], Z, f_)
                            t1 = v_sub(v_add(p1, (0.0, 0.0, 0.038)), sp.apply(R1, a["c"]))
                            self.router.put(el.path, R1, t1, f"{tag} IMPULSE ELBOW DN15", "LR elbow")
                            q1 = v_add(sp.apply(R1, b["c"]), t1)
                            q2 = v_sub(p2, v_mul(f_, 0.038))
                            if v_len(v_sub(q2, q1)) > 0.004:
                                self.pipe(15, q1, q2, f"{tag} IMPULSE DN15")
                            R2 = sp.rotation_from_pairs(a["n"], b["n"], v_neg(f_), Z)
                            t2 = v_sub(q2, sp.apply(R2, a["c"]))
                            self.router.put(el.path, R2, t2, f"{tag} IMPULSE ELBOW DN15", "LR elbow, instrument upright")
                            p_up = v_add(sp.apply(R2, b["c"]), t2)
                        elif tap is not None:
                            p_w = v_add(c0, v_mul(c, r_h))
                            p_e = v_add(p_w, v_mul(c, Lh))
                            self.pipe(15, p_w, p_e, f"{tag} TAPPING DN15")
                            R = sp.rotation_from_pairs(a["n"], b["n"], v_neg(c), Z)
                            tt = v_sub(p_e, sp.apply(R, a["c"]))
                            self.router.put(el.path, R, tt, f"{tag} TAPPING ELBOW DN15", "LR elbow, instrument upright")
                            p_up = v_add(sp.apply(R, b["c"]), tt)
                        else:
                            p_up = base
                        res = self.router.place_terminal(fit, p_up, Z, tag, note or "upright, dial facing the reader")
                finally:
                    self._in_tap = False
                self.rec(v_add(base, (0.0, 0.0, 0.075)), v_add(base, (0.0, 0.0, HS - 0.075)), 0.075, tag, kind="fitting")
                how = ("DN15 impulse drop below the line" if drop is not None else
                       "on top of the line" if tap is None else f"DN15 tapping {int(Lh*1000)} mm + LR elbow")
                self.notes.append(f"{tag}: {how}, set upright at ({p_up[0]:.2f}, {p_up[1]:.2f}, {p_up[2]:.2f})"
                                  + (f", moved {o*1000:.0f} mm along the line for clearance" if o else ""))
                return res
        return None

    def gauge(self, bar=6):
        """Pressure gauge only (permeate lines): WTT PI set MTA + DN15 ball valve + 100 mm gauge, dial along local +X."""
        f = self.fit("pi", bar, "SCH05", NEW + rf"\SS316L\SCH-05\PI\PI-(0-{bar}BAR)-SS316L-SCH05.asm",
                     ports=[dict(c=(0.0, 0.04, 0.0), n=(0.0, 1.0, 0.0), r=0.011)], required=False)
        if f is not None:
            f.dial = (1.0, 0.0, 0.0)
        return f

    def cip_branch_offset(self, dn):
        """Distance from the 3-way valve's line-side point (where cip_valve starts) to its branch axis."""
        fit, dn2 = self.pbv3(dn), dn
        if fit is None or len(fit.ports) < 3:
            fit = None
            for cand in (65, 80, 100, 150):
                if cand > dn:
                    f2 = self.pbv3(cand)
                    if f2 is not None and len(f2.ports) >= 3:
                        fit, dn2 = f2, cand
                        break
        if fit is None:
            return 0.06
        a, b, c = self.three_ports(fit)
        ax = v_unit(v_sub(b["c"], a["c"]))
        off = abs(v_dot(v_sub(c["c"], a["c"]), ax)) + 0.003
        st = self.stubend(dn2)
        if st is not None and len(st.ports) > 1:
            a2, b2 = st.pair()
            off += v_len(v_sub(b2["c"], a2["c"]))
        if dn2 != dn:
            off += self.adapt_len(dn, dn2)
        return off

    def run_x(self, dn, pts, tag, inline=None, start=None, end=None, cip=None, flanged=None):
        self._ends = getattr(self, "_ends", []) + [(tag, tuple(pts[0]), start is not None, OD[dn] / 2), (tag, tuple(pts[-1]), end is not None, OD[dn] / 2)]
        """Route with special items placed by splitting the run: `cip` = list of (segment, dist, fit, branch,
        to, via_x, tag); `flanged` = list of (segment, dist, fit, tag). Plain inline items (PI/PT terminals)
        are passed to the router per piece."""
        spec = self.pipe_spec(dn)
        self.paths.append((tag, list(pts)))
        for i in range(len(pts) - 1):
            self.rec(pts[i], pts[i + 1], OD[dn] / 2, tag)
        specials = {}
        for seg, dist, fit, br, to, via, ctag in (cip or []):
            specials.setdefault(seg, []).append((dist, ("cip", fit, br, to, via), ctag))
        for item in (flanged or []):
            seg, dist, fit, ftag = item[:4]
            specials.setdefault(seg, []).append((dist, ("flanged", fit, item[4] if len(item) > 4 else None), ftag))
        plain = {k: list(v) for k, v in (inline or {}).items()}
        rsv_ = []
        for seg_, lst_ in specials.items():
            if seg_ >= len(pts) - 1:
                continue
            dd_ = v_unit(v_sub(pts[seg_ + 1], pts[seg_]))
            for dist_, comp_, ctag_ in lst_:
                p_i = v_add(pts[seg_], v_mul(dd_, dist_))
                rsv_.append((p_i, v_add(p_i, v_mul(dd_, 0.40)), 0.16, f"{ctag_} (reserved)", "fitting"))
        self._run_rsv = rsv_
        if not specials:
            return self.router.route(spec, pts, tag, inline=plain, start=start, end=end)
        cur_pts, cur_inline, cur_start, outs = [], {}, start, {}
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            dd = v_unit(v_sub(p1, p0))
            if not cur_pts:
                cur_pts = [p0]
            pl = sorted(plain.get(i, []), key=lambda c: c[0])
            for dist, comp, ctag in sorted(specials.get(i, []), key=lambda c: c[0]):
                before = [c for c in pl if c[0] < dist - 0.10]
                if before:
                    base = cur_pts[-1]
                    cur_inline.setdefault(len(cur_pts) - 1, []).extend(
                        (max(0.02, d0 - v_dot(v_sub(base, p0), dd)), c0, t0) for d0, c0, t0 in before)
                    pl = [c for c in pl if c not in before]
                p_item = v_add(p0, v_mul(dd, dist))
                local = cur_pts + ([p_item] if v_len(v_sub(p_item, cur_pts[-1])) > 0.004 else [])
                if len(local) >= 2:
                    outs.update(self.router.route(spec, local, tag, inline=cur_inline, start=cur_start))
                cur_start, cur_inline = None, {}
                if comp[0] == "flanged":
                    up_ = comp[2] if len(comp) > 2 and comp[2] is not None else (Z if hz(dd) else X)
                    p_after = self.flanged_inline(comp[1], dn, p_item, dd, ctag, up=up_)
                else:
                    _, fit, br, to, via = comp
                    p_after = self.cip_valve(fit, dn, p_item, dd, ctag, br, to, via_x=via)
                cur_pts = [p_after]
            if pl:
                base = cur_pts[-1]
                cur_inline[len(cur_pts) - 1] = [(max(0.02, dist - v_dot(v_sub(base, p0), dd)), comp, ctag) for dist, comp, ctag in pl]
            cur_pts.append(p1)
        if len(cur_pts) >= 2:
            outs.update(self.router.route(spec, cur_pts, tag, inline=cur_inline, start=cur_start, end=end))
        return outs

    # ------------------------------------------------------------------ build
    def build(self):
        d = self.d
        rack = d["rack"]
        W = float(rack.get("width", 3.8))
        H = float(rack.get("height", 2.1))
        self._H = H
        _fr = rack.get("frames") or []
        self._y_mid = (_fr[0][0] + _fr[-1][-1]) / 2 if _fr else 1.9
        leg = float(rack.get("leg", 0.0))                      # posts extend below the base rails (frame stands on its posts)
        clear_b = float(rack.get("bottom_clearance", 0.26))    # base rail top -> bottom row rail (user: 150 mm)
        z_base = leg + 0.04                                    # base rail centreline
        # base rail top + clearance (user: 150) + 40 rail + Protec saddle (vessel axis -> saddle base 121)
        z_bot = float(rack.get("z_bottom_row", z_base + 0.04 + clear_b + 0.03 + se_vessel.SADDLE_AXIS_TO_BASE))
        cols = rack["columns"]
        fr_ = rack.get("frames") or []
        if len(fr_) >= 2:
            self._y_split = (fr_[0][-1] + fr_[1][0]) / 2                  # 1.79: the two shipping frames meet here
        hp = float(rack.get("column_pitch", 0.35)) / 2          # half the column pitch = the gap centre offset
        n_rows_max = max(len(c["cells"]) for c in cols)
        pitch_main = max(float(c.get("pitch", 0.301)) for c in cols if len(c["cells"]) == n_rows_max)
        z_top = z_bot + (n_rows_max - 1) * pitch_main
        x_posts = rack.get("x_posts") or [-2.337, 0.0, 2.337]
        x_ends = rack.get("x_ends") or []                       # end frames at the vessel ends (headers / collectors inside the frame)
        y_posts = rack.get("y_posts") or [0.0, 0.55, 1.75, 3.0, W]
        zone_fm = rack.get("zone_flow_meters") or [0.0, 0.55]
        zone_pn = rack.get("zone_panel") or [3.0, W]
        self.notes.append(f"arrangement: {len(cols)} columns, {sum(len(c['cells']) for c in cols)} vessels, skid {W} x {H} m, bottom row z {z_bot:.2f}, top row z {z_top:.3f}")

        # ---------------- vessels
        vparts = {}

        def vessel(psi, code):
            key = (int(psi), code.upper())
            if key not in vparts:
                path = se_vessel.make_vessel(os.path.join(self.parts, se_vessel.vessel_name(*key) + ".par"), *key)
                vparts[key] = dict(path=path, ports=se_vessel.port_geometry(*key), ds=se_vessel.PROTEC[key[0]])
            return vparts[key]

        vessels = []
        for ci, col in enumerate(cols):
            y = float(col["y"])
            pitch = float(col.get("pitch", 0.301))
            chain_prev = None
            align = str(col.get("align", rack.get("align", "bottom"))).lower()
            n_cells = len(col["cells"])
            for ri, cell in enumerate(col["cells"]):
                # cells are listed top -> bottom; "bottom" alignment (the arrangement drawing: every frame fills from the
                # bottom row, blanks stay at the top) or "top" alignment
                z = (z_bot + (n_cells - 1 - ri) * pitch) if align == "bottom" else (z_top - ri * pitch)
                mode = str(cell.get("mode", "chain")).lower()
                code = str(cell["code"]).upper()
                vp = vessel(cell["psi"], code)
                nums = {p["no"] for p in vp["ports"]}
                four = 3 in nums or 7 in nums
                first = mode == "chain" and (chain_prev is None or chain_prev["stage"] != int(cell["stage"]))
                if mode == "chain":
                    R = R_UP if (four and not first) else R_FLIP
                elif mode in ("side+y", "side"):
                    R = R_SIDE_P
                elif mode == "side-y":
                    R = R_SIDE_M
                else:
                    R = R_UP
                t = (0.0, y, z)
                self.router.put(vp["path"], R, t, f"PV S{cell['stage']} {code}",
                                f"stage {cell['stage']} {cell['psi']} PSI {vp['ds']['model']}-6 {code}" + (" NEW" if cell.get("new") else ""))
                ds = vp["ds"]
                xb_ = ds["L"] / 2 - 0.40                                   # bells 400 long at both ends (datasheet)
                self.rec((-xb_, y, z), (xb_, y, z), ds["body"] / 2, f"PV C{ci+1}R{ri+1}", kind="vessel")
                for sgn_ in (-1, 1):
                    self.rec((sgn_ * xb_, y, z), (sgn_ * ds["L"] / 2, y, z), ds["bell"] / 2, f"PV C{ci+1}R{ri+1}", kind="vessel")
                wp = {p["no"]: (v_add(sp.apply(R, p["c"]), t), sp.apply(R, p["n"]), p["dn"], p["letter"]) for p in vp["ports"]}
                v = dict(stage=int(cell["stage"]), psi=int(cell["psi"]), code=code, ports=wp, mode=mode, col=ci, row=ri, y=y, z=z,
                         L=ds["L"], xend=ds["port_cc"] / 2, body=ds["body"] / 2, bell=ds["bell"] / 2, off=ds["off"], new=bool(cell.get("new")))
                vessels.append(v)
                if mode == "chain" and chain_prev is not None and chain_prev["stage"] == v["stage"]:
                    for end_ports in ((1, 3), (5, 7)):
                        up_n = next((n for n in end_ports if chain_prev["ports"].get(n) and chain_prev["ports"][n][1][2] < -0.5), None)
                        lo_n = next((n for n in end_ports if v["ports"].get(n) and v["ports"][n][1][2] > 0.5), None)
                        up_face = chain_prev["ports"][up_n] if up_n else None
                        lo_face = v["ports"][lo_n] if lo_n else None
                        if up_face and lo_face:
                            chain_prev.setdefault("used", set()).add(up_n)
                            v.setdefault("used", set()).add(lo_n)
                            if up_face[2] != lo_face[2]:
                                self.notes.append(f"column {ci+1} row {ri+1}: port size mismatch {up_face[3]}/{lo_face[3]} at the joint")
                            self.coupling(lo_face[2], up_face[0], lo_face[0], f"joint col {ci+1} row {ri}-{ri+1}")
                        else:
                            self.todo.append(f"column {ci+1} row {ri+1}: no facing ports for the chain joint ({chain_prev['code']} over {code})")
                chain_prev = v if mode == "chain" else None
        n_v = len(vessels)
        by_stage = {}
        for v in vessels:
            by_stage.setdefault(v["stage"], []).append(v)
        stages = sorted(by_stage)
        s1, s_last = stages[0], stages[-1]
        x_feed, x_conc = -vessels[0]["xend"], vessels[0]["xend"]
        x_head = max(v["L"] / 2 for v in vessels) + 0.06
        y_fm = (float(zone_fm[0]) + float(zone_fm[1])) / 2
        y_z0, y_z1 = float(zone_pn[0]), float(zone_pn[1])
        # pump zone (open base extension): discharge / suction lane planes along the vessel-frame face (supports off its posts),
        # pumps beyond them on two rails; lanes stay clear of the motors and nothing runs over a pump (lifting / maintenance)
        y_dis_g, y_suc_g = y_z0 + 0.12, y_z0 + 0.26
        y_pump_g = y_z1 - 0.26
        self._pump_bay = (y_z0, y_z1)

        # ---------------- frame: posts, rails, ladders, saddles, straps (0675 style)
        def frames():
            sq80 = (FSEC("80x80x3"), (0.08, 0.08, 0.003))
            t60 = self.tube60()
            hw = 0.04                                # half post width
            # base plate thickness - WTT standard (user 10-11-2026): 10 mm under 80x80 posts (big skids), 5 mm for the small
            # (50x50 Mini RO) skids; plate top stays at z_base, so the plate centre sits 0.5 t below it (0675: SS316-BP001 under every leg)
            t_bp = 0.010 if sq80[1][0] >= 0.08 else 0.005
            tb_ = int(round(t_bp * 1000))
            paths, seg, lad, vrail = [], [], [], []
            zb, zt = z_base, H - 0.04
            stations = sorted(set(list(x_posts) + list(x_ends)))
            # separate skid frames (user 04-11-2026: split as the vessel arrangement for container shipping), each with its
            # own posts and rails; rack["frames"] = [[y posts of frame 1], [y posts of frame 2], ...]
            # fabrication (user 04-11-2026): posts continuous from the base plate to the top; each station frame
            # (post - top cross - post) one path with mitred top corners; every other member cut square and butt welded
            # between the post faces - no member passes through another
            frame_sets = rack.get("frames") or [y_posts]
            # user 04-11-2026: the tall frame is sized for the vessels (+ the closed flow-meter zone); the pump side is an OPEN
            # base extension (WTT-0711): legs, base rails and cross members only, nothing overhead
            closed = rack.get("frames_closed") or [[f[0], f[-1]] for f in frame_sets]
            x_open = float(rack.get("x_open_end", max(abs(x) for x in x_posts)))   # pump bay legs on the SAME post line as the main frame
            st_open = sorted({-x_open, x_open} | {x for x in stations if abs(x) < x_open - 1e-6})
            self._st_open = st_open
            for fi, yps in enumerate(frame_sets):
                y0, y1 = float(closed[fi][0]), float(closed[fi][1])
                for xp in sorted(set(stations) | set(st_open)):
                    in_closed = any(abs(xp - q) < 1e-6 for q in stations)
                    in_open = any(abs(xp - q) < 1e-6 for q in st_open)
                    if not in_closed:
                        # pump-bay end station only: leg + base cross from the closed frame's base rail to the leg
                        for yp in yps:
                            if yp > y1 + 1e-6 or yp < y0 - 1e-6:
                                y_in = y1 if yp > y1 else y0
                                sgn = 1.0 if yp > y1 else -1.0
                                paths.append([(xp, y_in + sgn * hw, zb), (xp, yp, zb), (xp, yp, t_bp)])
                                self.rec((xp, yp, 0.0), (xp, yp, zb + hw), 0.057, f"LEG F{fi+1}", kind="frame")
                                self.rec((xp, y_in, zb), (xp, yp, zb), 0.045, f"BASE CROSS F{fi+1}", kind="frame")
                        continue
                    paths.append([(xp, y0, t_bp), (xp, y0, zt), (xp, y1, zt), (xp, y1, t_bp)])
                    for yp in (y0, y1):
                        self.rec((xp, yp, 0.0), (xp, yp, H), 0.045, f"POST F{fi+1}", kind="frame")
                    self.rec((xp, y0, zt), (xp, y1, zt), 0.045, f"TOP CROSS F{fi+1}", kind="frame")
                    for yp in yps:
                        if y0 + 1e-6 < yp < y1 - 1e-6:   # intermediate posts: base plate up to the underside of the top cross
                            seg.append(((xp, yp, t_bp), (xp, yp, zt - hw)))
                            self.rec((xp, yp, 0.0), (xp, yp, zt - hw), 0.045, f"POST F{fi+1}", kind="frame")
                        elif (yp < y0 - 1e-6 or yp > y1 + 1e-6) and in_open:   # open extension: leg + base cross as one mitred corner (user)
                            y_in = max(q for q in yps if q < yp) if yp > y1 else min(q for q in yps if q > yp)
                            sgn = 1.0 if yp > y1 else -1.0
                            paths.append([(xp, y_in + sgn * hw, zb), (xp, yp, zb), (xp, yp, t_bp)])
                            self.rec((xp, yp, 0.0), (xp, yp, zb + hw), 0.057, f"LEG F{fi+1}", kind="frame")
                    for i in range(len(yps) - 1):    # base cross pieces between the posts (the extension's come with its leg path)
                        if (yps[i + 1] > y1 + 1e-6) or (yps[i] < y0 - 1e-6):
                            if in_open:
                                self.rec((xp, yps[i], zb), (xp, yps[i + 1], zb), 0.045, f"BASE CROSS F{fi+1}", kind="frame")
                            continue
                        seg.append(((xp, yps[i] + hw, zb), (xp, yps[i + 1] - hw, zb)))
                        self.rec((xp, yps[i], zb), (xp, yps[i + 1], zb), 0.045, f"BASE CROSS F{fi+1}", kind="frame")
                for yp in yps:                       # long rails, one piece per bay between the post faces
                    st_r = st_open if (yp > y1 + 1e-6 or yp < y0 - 1e-6) else stations
                    for i in range(len(st_r) - 1):
                        for zz, nm in ((zb, "BASE RAIL"), (zt, "TOP RAIL")):
                            if nm == "TOP RAIL" and not (y0 - 1e-6 <= yp <= y1 + 1e-6):
                                continue
                            seg.append(((st_r[i] + hw, yp, zz), (st_r[i + 1] - hw, yp, zz)))
                            self.rec((st_r[i], yp, zz), (st_r[i + 1], yp, zz), 0.057, f"{nm} F{fi+1}", kind="frame")
                self.notes.append(f"frame {fi+1}: posts y {y0:.3f}..{y1:.3f}, {y1-y0+0.08:.3f} x {stations[-1]-stations[0]+0.08:.3f} x {H:.2f} m over all"
                                  f" - ships separately; legs {leg*1000:.0f} mm below the base rails on base plates")
            for fa, fb in zip(frame_sets, frame_sets[1:]):
                gap = (fb[0] - hw) - (fa[-1] + hw)
                self.notes.append(f"frames {frame_sets.index(fa)+1}/{frame_sets.index(fa)+2}: {gap*1000:.0f} mm between the post faces (bolted on site)")
                if gap < -0.001:
                    self.errors.append(f"frames overlap: post faces {gap*1000:.0f} mm apart")
            # one ladder rail per row level and bay (columns of different row pitch share it; an SS packer under the saddle
            # takes up the difference) - the rails used to be per column and lay 6-26 mm apart, i.e. inside each other
            bays = []
            for yps in frame_sets:
                for i in range(len(yps) - 1):
                    y0, y1 = yps[i], yps[i + 1]
                    cs = [c for c in cols if y0 < float(c["y"]) < y1]
                    if cs:
                        bays.append((y0, y1, cs))
            rail_top = {}                            # id(vessel) -> rail top z under it
            for y0, y1, cs in bays:
                vb = sorted((v for v in vessels if any(abs(v["y"] - float(c["y"])) < 1e-6 for c in cs)), key=lambda v: v["z"])
                groups = []
                for v in vb:
                    if groups and v["z"] - groups[-1][-1]["z"] < 0.10:
                        groups[-1].append(v)
                    else:
                        groups.append([v])
                for g in groups:
                    zt_r = min(v["z"] - se_vessel.SADDLE_AXIS_TO_BASE for v in g)
                    for v in g:
                        rail_top[id(v)] = zt_r
                    for xp in x_posts:
                        vrail.append((xp, y0 + hw, y1 - hw, zt_r - 0.020))      # 60x40x3 rail, 40 high (user 06-11-2026), top face at the saddle base
                        self.rec((xp, y0, zt_r - 0.020), (xp, y1, zt_r - 0.020), 0.030, "LADDER RAIL", kind="frame")
                # no verticals in the column gaps: a 60x40x3 rail on a 1.2 m bay carrying three vessels (1.2-1.4 kN per
                # saddle point, operating weight ~360-420 kg per 8" x 6M vessel over three stations) works at ~70-80 MPa
                # with ~1.5 mm deflection - checked 04-11-2026; the row rails span post to post
            # pump rails: two 60x40 along X under the pump base plates, butt between the station base crosses
            for fi, yps in enumerate(frame_sets):
                if yps[0] - 1e-6 <= y_pump_g <= yps[-1] + 1e-6:
                    for yy in ():                                      # replaced by a pair of supports under each pump (place_pump)
                        for i in range(len(st_open) - 1):
                            lad.append(((st_open[i] + hw, yy, zb + 0.02), (st_open[i + 1] - hw, yy, zb + 0.02)))
                            self.rec((st_open[i], yy, zb + 0.02), (st_open[i + 1], yy, zb + 0.02), 0.036, "PUMP RAIL", kind="frame")
            # user 05-11-2026: lanes clamped to the frame on both sides of every flow meter / valve -> intermediate posts on the
            # flow-meter zone line between the base and top rails (50x50x3)
            fm_y = float(zone_fm[1])
            for xq in []:                                          # no loose posts in the piping (user 05-11-2026)
                a_q, b_q = (xq, fm_y, zb + 0.04), (xq, fm_y, zt - 0.04)
                self.frames(FSEC("50x50x3"), (0.05, 0.05, 0.003), [(a_q, b_q)],
                            "FM POST 50x50x3 (flow-meter zone, lane clamps)")
                self.rec(a_q, b_q, 0.031, "FM POST", kind="frame")
            self.frame_paths(sq80[0], sq80[1], paths, "FRAME 80x80x3 (station frame, mitred corners)")
            self.frames(sq80[0], sq80[1], seg, "FRAME 80x80x3 (butt joints)")
            self.frames(t60[0], t60[1], lad, "PUMP RAIL 60x40x3")
            # vessel support rails (user 04-11-2026: 50x30x3, not 60x40x3), 50 standing vertical: 1.12 m span, three vessels
            # (~1.3 kN per saddle) -> ~100 MPa simply supported / ~60 MPa with welded ends, ~2.6 mm deflection (SS316 ok)
            # user 06-11-2026: rails are native structural frames from WTT's own SS316 library (REC_TUBE_50X30X3MM), not generated bars
            # 60x40x3 flat (frame check 06-11-2026, actual membrane + water loads: 50x30x3 131 MPa / 5.5 mm fails, 60x40x3 = 74 MPa / 2.3 mm, 131 kg for 27 rails)
            self.frames(FSEC("60x40x3"), (0.06, 0.04, 0.003), [((xp, ya, zc), (xp, yb, zc)) for xp, ya, yb, zc in vrail], "LADDER RAIL 60x40x3 (vessel support rail)")
            # legs: base plate + anchor bolts under every post (WTT-0675: SS316-BP001 plate, 4 x M16 x 150 on 130 x 130); the
            # two frames stand post face to post face (user 04-11-2026: no clearance) on ONE common plate per joint
            bp = make_plate(os.path.join(self.parts, f"BASE_PLATE_200X200X{tb_}_R10.par"), 0.20, 0.20, t_bp, 0.0, moc="SS316",     # plain rectangle; R10 corners + holes by plate_details (user 06-11-2026)
                              description=f"FRAME LEG BASE PLATE 200x200x{tb_} SS316 (4 x M16 anchors on 130 x 130)")
            bpo = make_plate(os.path.join(self.parts, f"BASE_PLATE_200X180X{tb_}_R10.par"), 0.20, 0.18, t_bp, 0.0, moc="SS316",
                               description=f"FRAME LEG BASE PLATE 200x180x{tb_} SS316 (outer edge, 4 x M16 anchors)")
            bpj = make_plate(os.path.join(self.parts, f"BASE_PLATE_200X280X{tb_}_R10.par"), 0.20, 0.28, t_bp, 0.0, moc="SS316",
                               description=f"FRAME JOINT BASE PLATE 200x280x{tb_} SS316 (common to both frames' posts, 4 x M16 anchors)")
            bph = make_plate(os.path.join(self.parts, f"BASE_PLATE_200X140X{tb_}_R10.par"), 0.20, 0.14, t_bp, 0.0, moc="SS316",
                               description=f"FRAME LEG BASE PLATE 200x140x{tb_} SS316 (frame joint side, 2 x M16 anchors)")
            try:                                     # R10 corners + anchor through-holes (user 05-11-2026), idempotent
                import plate_details
                for f_ in (bp, bpo, bpj, bph):
                    if os.path.exists(f_):
                        self.notes.append(f"plate {os.path.basename(f_)}: {plate_details.detail(f_)}")
            except Exception as ex:
                self.notes.append(f"plate details: {str(ex)[:80]}")
            joints = [((fa[-1] + fb[0]) / 2, fa[-1], fb[0]) for fa, fb in zip(frame_sets, frame_sets[1:])]
            joint_y = {round(y, 3) for _, ya, yb in joints for y in (ya, yb)}
            anchor = self.fit("rod", 16, "L200", [NEW + r"\FASTENER\SS316\THREADED ROD\M16\M16x200MM_THREADED_ROD_SS316_ISO.par"], ports=[], required=False)
            nut16 = self.fit("nut", 16, "SS", [LIB + r"\FASTENER\HEX. NUT\SS316\M16_HEX_NUT_SS316.par"], ports=[], required=False)
            wsh16 = self.fit("washer", 16, "SS", [LIB + r"\FASTENER\PLAIN WASHER\SS316\M16 PLAIN WASHER _SS316.par",
                                                 LIB + r"\FASTENER\PLAIN WASHER\SS316\M16 PLAIN WASHER_SS316.par"], ports=[], required=False)
            corners = ((1, 1), (1, -1), (-1, 1), (-1, -1))

            def foundation_bolt(p, tag):
                """Threaded rod M16 x 200 set in the floor (chemical / cast-in anchor), 30 mm above the base plate, washer + nut on
                the plate only (user 05-11-2026: no nut under the floor)."""
                x_, y_, z_ = p
                self.vbolt(anchor, (x_, y_, z_ + 0.030), tag, "foundation threaded rod M16x200, 30 mm above the plate")
                if wsh16 is not None:
                    self._flat(wsh16, (x_, y_, z_ + 0.0015), (0.0, 0.0, 1.0), f"{tag} WASHER")
                if nut16 is not None:
                    self._flat(nut16, (x_, y_, z_ + 0.003 + 0.0065), (0.0, 0.0, 1.0), f"{tag} NUT")
            y_out = (min(f[0] for f in frame_sets), max(f[-1] for f in frame_sets))
            for fi, yps in enumerate(frame_sets):
                for xp in stations:
                    for yp in yps:
                        if round(yp, 3) in joint_y:
                            continue
                        if abs(yp - y_out[0]) < 1e-6 or abs(yp - y_out[1]) < 1e-6:
                            # outer edge: plate CENTRED under the leg (user), 200 x 180 so it stays inside the frame + 50;
                            # anchors beside the post along X
                            self.router.put(bpo, ROT_ID, (xp, yp - 0.09, t_bp / 2), f"BASE PLATE F{fi+1}", "leg base plate (outer edge), centred, post welded on")
                            for sx in (1, -1):
                                for sy in (1, -1):
                                    foundation_bolt((xp + sx * 0.065, yp + sy * 0.05, t_bp), f"ANCHOR M16 F{fi+1}")
                            continue
                        self.router.put(bp, ROT_ID, (xp, yp - 0.10, t_bp / 2), f"BASE PLATE F{fi+1}", "leg base plate, post welded on")
                        for sx, sy in corners:
                            foundation_bolt((xp + sx * 0.065, yp + sy * 0.065, t_bp), f"ANCHOR M16 F{fi+1}")
            # shipping split (user 05-11-2026): each frame keeps its own plates (no weld across the joint); the touching posts
            # are bolted together (2 x M16 through both posts per station) and each plate has 2 anchors on its own side
            jb = self.fit("bolt", 16, "L200", [LIB + r"\FASTENER\HEX. BOLTS\SS316\M16\M16x200_HEX.BOLT_SS316.par"], ports=[], required=False)
            nut_j = self.fit("nut", 16, "SS", [LIB + r"\FASTENER\HEX. NUT\SS316\M16_HEX_NUT_SS316.par"], ports=[], required=False)
            for yj, ya, yb in joints:
                for xp in stations:
                    self.router.put(bph, ROT_ID, (xp, ya - 0.10 + 0.00, t_bp / 2), "BASE PLATE F1 JOINT SIDE", "frame 1 leg plate, ends at the joint")
                    # frame-2 joint plate turned 180 deg: the same part (holes at local y 0.05) lines up with its anchors
                    self.router.put(bph, sp.rotation_from_pairs(X, Y, v_neg(X), v_neg(Y)), (xp, yb + 0.10, t_bp / 2), "BASE PLATE F2 JOINT SIDE", "frame 2 leg plate, starts at the joint")
                    for sx in (1, -1):
                        foundation_bolt((xp + sx * 0.065, ya - 0.05, t_bp), "ANCHOR M16 F1")
                        foundation_bolt((xp + sx * 0.065, yb + 0.05, t_bp), "ANCHOR M16 F2")
                    if jb is not None:
                        lo_b, hi_b = jb.info["bbox"]
                        ext_b = [hi_b[i] - lo_b[i] for i in range(3)]
                        ax_i = ext_b.index(max(ext_b))
                        ax_l = [0.0, 0.0, 0.0]
                        ax_l[ax_i] = 1.0
                        head_lo = abs(lo_b[ax_i]) < abs(hi_b[ax_i])
                        dir_l = ax_l if head_lo else v_neg(ax_l)
                        Rb = sp.rotation_from_pairs(dir_l, sp.any_perp(dir_l), Y, sp.any_perp(Y))
                        lo_pt = [0.0, 0.0, 0.0]
                        lo_pt[ax_i] = lo_b[ax_i] if head_lo else hi_b[ax_i]
                        for zz in (0.60, 1.60):
                            ph = (xp, ya - 0.04, zz)                          # under the head on frame 1's outer post face
                            self.router.put(jb.path, Rb, v_sub(ph, sp.apply(Rb, lo_pt)), "FRAME JOINT BOLT M16x200", "frames bolted post to post")
                            if nut_j is not None:
                                self._flat(nut_j, (xp, yb + 0.04 + 0.007, zz), Y, "FRAME JOINT NUT M16")
            self.notes.append("shipping split: frames 1 / 2 each on their own base plates, bolted post to post (2 x M16x200 per station), no weld across the joint")
            # Protec saddles + straps (GA PV/24/0922: CENTER VESSEL ON SUPPORTS AT SPAN S = 2 @ 2337; axis -> saddle base 121;
            # strap screws M8 at 229 pitch, grip 5-15) centred under the vessel axis at each support; the screw comes up from
            # under the 60x40 rail (holes through both walls) through the packer, saddle wing and strap lug, nut on the lug
            nut8 = self.fit("nut", 8, "SS", [LIB + r"\FASTENER\HEX. NUT\SS316\M8_HEX_NUT_SS316.par"], ports=[], required=False)
            for v in vessels:
                r_b = v["body"]
                tag = f"C{v['col']+1}R{v['row']+1}"
                g = se_vessel.saddle_geometry(r_b)
                z_rt = rail_top.get(id(v), v["z"] + g["z_base"])
                pk = round(v["z"] + g["z_base"] - z_rt, 3)
                sad = se_vessel.make_saddle(os.path.join(self.parts, f"VESSEL_SADDLE_D{int(round(r_b*2000))}.par"), r_b)
                strap = se_vessel.make_strap(os.path.join(self.parts, f"VESSEL_STRAP_D{int(round(r_b*2000))}.par"), r_b)
                packer = None
                if pk >= 0.002:
                    packer = se.make_tube(os.path.join(self.parts, f"SADDLE_PACKER_260X60X{int(round(pk*1000))}.par"), 0.06, pk, 0.0, 0.26,
                                          moc="SS316", description=f"SADDLE PACKER 260x60x{int(round(pk*1000))} SS316 (welded on the rail)")
                need = 0.040 + pk + se_vessel.SADDLE_WING + se_vessel.STRAP_LUG + 0.010
                L8 = min(L for L in (40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120, 125, 130, 140, 150) if L / 1000 >= need)
                screw = self.fit("bolt", 8, f"L{L8}", [LIB + rf"\FASTENER\HEX. BOLTS\SS316\M8\M8x{L8}_HEX.BOLT_SS316.par"], ports=[], required=False)
                for xp in x_posts:
                    if packer:
                        self.router.put(packer, ROT_ID, (xp, v["y"] - 0.13, z_rt + pk / 2), f"SADDLE PACKER {tag}", f"{pk*1000:.0f} mm packer under the saddle")
                    self.router.put(sad, R_UP, (xp, v["y"], v["z"]), f"SADDLE {tag}", "Protec support saddle, base 121 below the axis")
                    self.router.put(strap, R_UP, (xp, v["y"], v["z"]), f"STRAP {tag}", "Protec strap over the vessel, lugs on the saddle wings")
                    for sy in (1, -1):
                        y_s = v["y"] + sy * g["x_screw"]
                        self.vbolt(screw, (xp, y_s, z_rt - 0.040), f"STRAP SCREW M8x{L8} {tag}", "strap screw up through rail, packer, saddle wing and lug", up=True)
                        if nut8 is not None:
                            self._flat(nut8, (xp, y_s, v["z"] + g["z_lug"] + 0.0035), (0.0, 0.0, 1.0), f"STRAP NUT M8 {tag}")
        self.step("frame, ladders, saddles, straps", frames)

        # build scope (user 04-11-2026: first vessels + frame, then the stage routings one by one):
        #   "frame" = vessels, chains, frame, saddles; "s1".."s4" = headers / routes of the stages up to that one; "all"
        scope = str(rack.get("scope", "all")).lower()
        max_stage = {"frame": 0, "all": 99, "feed": 99, "cip": 99, "permeate": 99}.get(scope, _dn(scope, 99))
        feed_only = scope in ("feed", "cip", "permeate")   # user 04-11-2026: the old CIP / permeate / panel code stays off
        cip_on = scope in ("cip", "permeate", "all")
        perm_on = scope in ("permeate", "all")
        if max_stage == 0:
            # every vessel port carries its Victaulic coupling already (arrangement drawing); the routing stages add the stubs
            def free_couplings():
                for v in vessels:
                    for n, (c, nrm, dn, letter) in v["ports"].items():
                        if n not in v.get("used", ()):
                            self.coupling(dn, v_add(c, v_mul(nrm, -0.0015)), v_add(c, v_mul(nrm, 0.0015)),
                                          f"port {n}{letter} C{v['col']+1}R{v['row']+1} (free)")
            self.step("Victaulic couplings on the free ports", free_couplings)
            self.notes.append("scope = frame: vessels, chain couplings, frame, ladders, saddles, straps only (routing follows stage by stage)")
            self.finish_groups()
            return dict(vessels=n_v, rows=n_rows_max, cols=len(cols), todo=self.todo + [f"NOTE: {n}" for n in self.notes], errors=self.errors)

        # ---------------- free port faces per stage: (point, normal, dn, label, vessel)
        def faces(s, end, kind):
            out = []
            for v in by_stage[s]:
                base = v["mode"].split("+")[0].split("-")[0]
                if base != kind:
                    continue
                if kind == "chain":
                    for n in ((1, 3) if end == "feed" else (5, 7)):
                        p = v["ports"].get(n)
                        if p is None:
                            continue
                        above = [u for u in vessels if u["col"] == v["col"] and u["row"] == v["row"] - 1 and u["stage"] == s and u["mode"] == "chain"]
                        below = [u for u in vessels if u["col"] == v["col"] and u["row"] == v["row"] + 1 and u["stage"] == s and u["mode"] == "chain"]
                        if (p[1][2] > 0.5 and not above) or (p[1][2] < -0.5 and not below):
                            out.append((p[0], p[1], p[2], f"C{v['col']+1}", v))
                else:
                    p = v["ports"].get(1 if end == "feed" else 5)
                    if p:
                        out.append((p[0], p[1], p[2], f"C{v['col']+1}R{v['row']+1}", v))
            return out

        def hdr_level(fs, dn_hdr):
            """Header centreline along the port normal: port face + GP stub + header radius."""
            n = fs[0][1]
            k = 2 if abs(n[2]) > 0.5 else 1
            sign = 1.0 if n[k] > 0 else -1.0
            ext = max(f[0][k] for f in fs) if sign > 0 else min(f[0][k] for f in fs)
            return ext + sign * (GP_STUB + OD[dn_hdr] / 2)

        def stubs(fs, dn_hdr, tag):
            for p, n, dn_p, lab, v in fs:
                self.pen_stub(dn_p, p, n, GP_STUB + OD[dn_hdr] / 2, f"{tag} {lab}", r_hdr=OD[dn_hdr] / 2)

        # ---------------- zone geometry (pumps, lane planes, CIP headers)
        boosters = {int(b["stage"]): b for b in (d.get("pumps") or {}).get("boosters") or []}
        # lane planes along the vessel-frame face (pipe supports off its posts), pumps beyond them on the open base extension
        y_dis, y_suc = y_dis_g, y_suc_g
        y_pump = y_pump_g
        self._zone_y = (y_z0, y_z1)
        self._z_base = z_base
        cip = rack.get("cip") or {}
        dn_cf, dn_cr = int(cip.get("feed_dn", 150)), int(cip.get("return_dn", 150))
        y_cipf, z_cipf = y_z0 - 0.18, 0.30             # CIP feed header: just inside the inner post line, low, under the first column's end
        y_cipr, z_cipr = y_z1 - 0.15, H - 0.18         # CIP return header: high over the walkway, under the top rails / crosses
        z_leg_cf = 0.30                                # CIP feed leg under the rack (same level as the CIP feed header)
        x_leg_cf = x_feed + 0.39                       # ... at this x (inside the frame, clear of the end ladder)
        order = stages[1:]                             # stages fed by boosters
        n_b = len(order)
        pump_x = {order[k]: [1.95, -1.2, 0.0, -1.9, 1.0][k] for k in range(n_b)}     # clear of the station crosses at 0 / +-2.337
        # lane levels inside the 2.3 frame, over the pump motors; conc-end risers at x 2.887 (stage 1) and 3.137 (stage 3),
        # stage 2 comes straight off its top header; ordered so a lane never crosses another line's drop / riser
        z_suc = {stages[k]: [1.60, 1.35, 1.85, 1.10, 0.90][k] for k in range(n_b)}        # stage k concentrate -> booster of k+1 (all under the 2.02 top crosses)
        z_dis = {order[k]: [1.35, 1.60, 1.85, 1.10, 0.90][k] for k in range(n_b)}         # booster -> stage feed
        x_riser = {stages[k]: [x_conc - 0.25, None, x_conc, x_conc + 0.25, x_conc + 0.5][k] for k in range(n_b)}
        x_tap_f = {order[k]: [1.0, -2.4, -1.5, -2.0, 0.5][k] for k in range(n_b)}         # 3PBV CIP feed on the discharge lanes
        x_tap_r = {stages[k]: [None, -0.9, 1.2, 0.3, -0.3][k] for k in range(n_b)}        # 3PBV CIP return on the suction lanes (stage 1: on its over-rack run)
        y_fm_lane = 0.42                               # flow-meter side: stage permeate lanes at y 0.42, common collector at y 0.30
        self.notes.append(f"zone: pumps y={y_pump:.2f} at x={pump_x}; suction lanes y={y_suc:.2f} z={z_suc}; discharge lanes y={y_dis:.2f} z={z_dis}")

        # ---------------- stage 1 feed header (over the rack at the feed end) + inlet run with the CIP 3PBV
        f1 = faces(s1, "feed", "chain")
        dn1 = _dn(self.stage(s1).get("in_dn"), 150)
        z1 = hdr_level(f1, dn1)
        ys1 = sorted(f[0][1] for f in f1)
        x_in = x_feed - (0.92 if str(rack.get('lane_plan', '')).lower() == 'planes' else 0.45)   # room for the CIP 3PBV on the inlet, riser clear of the permeate headers
        z_in = 0.95
        lane_cip = str(rack.get("lane_plan", "")).lower() == "planes"
        y_in = float(zone_fm[0]) + 0.02
        if lane_cip:
            # RO feed inlet: riser at the port plane, inlet flange facing the flow-meter walkway (-Y), inside the vessel length
            x_in = x_feed
            if cip_on:
                yF_, zCF_ = y_z0 + 0.14, 1.52
                x_t1 = min(x_posts) - 0.009                    # between the end-station post and the stage-2 feed riser
                self._x_t1 = x_t1
                z_in_lo = 0.70                                   # user 06-11-2026: inlet comes from below - header end turns down to a low flange (reject outlet below it at z 0.50)
                pts1 = [(x_t1 + 0.20, yF_, zCF_), (x_t1, yF_, zCF_), (x_t1, yF_, z1), (x_feed, yF_, z1),
                        (x_feed, y_fm - 0.035, z1), (x_feed, y_fm - 0.035, z_in_lo), (-3.70, y_fm - 0.035, z_in_lo)]   # down the feed-end face, flange facing -X at z 0.70, face at x_bl + 0.30 like every battery limit
            else:
                pts1 = [(x_feed, ys1[-1] + 0.25, z1), (x_feed, y_fm, z1), (x_feed, y_fm, z_in), (x_feed, y_in, z_in)]
        else:
            pts1 = [(x_feed, ys1[-1] + 0.25, z1), (x_feed, y_fm, z1), (x_feed, y_fm, z_in), (x_in, y_fm, z_in)]
        self.hdr_supports.append((x_feed, y_fm, max(ys1[-1] + 0.25, y_z0 + 0.14), z1, OD[dn1] / 2, "STAGE 1 FEED"))
        pipt1 = self.pipt(self.stage(s1).get("feed_pressure_bar", 10))
        if lane_cip and cip_on:
            inl1 = {}                                                   # PI/PT set stands upright on a DN15 nipple + elbow off the drop (user 06-11-2026: no horizontal set)
            self._pipt_face = dict(getattr(self, "_pipt_face", {}), **{"PI/PT STAGE 1 FEED": v_neg(X)})
        elif lane_cip:
            inl1 = {0: [(0.65, ("terminal", pipt1, X), "PI/PT STAGE 1 FEED")]} if pipt1 else {}
        else:
            inl1 = {2: [(0.12, ("terminal", pipt1, v_neg(Z)), "PI/PT STAGE 1 FEED")]} if pipt1 else {}
        cip1 = [] if feed_only else [(1, 0.30, self.pbv3(dn1), X, (y_fm, z_leg_cf), x_leg_cf, "3PBV CIP FEED S1")]
        if cip_on and str(rack.get("lane_plan", "")).lower() == "planes":
            cip1 = []                                                  # S1 CIP feed comes from the CIP feed header (below)

        def inlet_flange():
            if lane_cip:
                face, t_fl = self.flange_in(dn1, pts1[-1], v_neg(X), "STAGE 1 FEED INLET")
                self.bolts(dn1, face, v_neg(X), t_fl, "STAGE 1 FEED INLET")
                return face
            face, t_fl = self.flange_in(dn1, (x_in, y_fm, z_in), v_neg(X), "STAGE 1 FEED INLET")
            self.bolts(dn1, face, v_neg(X), t_fl, "STAGE 1 FEED INLET")
            return face
        fl1 = None
        if lane_cip and cip_on:
            pbfv150 = self.fit("pbfv", dn1, "PN16", NEW + rf"\VALVES\PBFV\SS316\PN 16\PBFV_DN{dn1}_CI_SS316_ASME_PN16.par",
                               ports=[dict(c=(0.0, 0.0, -0.03), n=(0.0, 0.0, -1.0), r=OD[dn1] / 2), dict(c=(0.0, 0.0, 0.03), n=(0.0, 0.0, 1.0), r=OD[dn1] / 2)],
                               up=(0.0, 1.0, 0.0), required=False)
            if pbfv150 is not None:
                fl1 = None
                self._pbfv_s1 = pbfv150
            self.notes.append("stage-1 CIP feed taken from the CIP feed header (x -2.60) over frame 2 into the stage-1 header; isolation PBFV "
                              f"DN{dn1} on the vertical leg (P&ID 3PBV on the stage-1 feed - confirm)")
        self.step("stage 1 feed header + inlet", lambda: (
            self.run_x(dn1, pts1, "STAGE 1 FEED", inline=inl1, start=None if (lane_cip and cip_on) else self.endcap(dn1), cip=cip1, flanged=fl1),
            stubs(f1, dn1, "STAGE 1 FEED"), inlet_flange()))

        def pipt_s1_upright():
            """User 06-11-2026 (300-02): the WTT PI/PT set must not lie horizontal. Nipple DN15 out of the drop at z 1.20 toward the
            feed end, library DN15 elbow turning up, the set upright on it (dial to the walkway)."""
            if not (lane_cip and cip_on and pipt1):
                return
            el15 = self.fit("elbow", 15, "SS", [NEW + r"\SS316L\SCH-10\ELBOW\SHORT RADIUS\ELBOW_ASME_SS316L_SR_SCH-10_DN15.par"], required=False)
            if el15 is None or len(el15.ports) < 2:
                self.todo.append("PI/PT STAGE 1 FEED: DN15 elbow not in the library - set left out, add by hand")
                return
            y_d, z_tap = y_fm - 0.035, 1.20
            p0 = (x_feed - 0.053, y_d, z_tap)                              # 31 mm inside the DN150 wall
            p1_ = (x_feed - 0.213, y_d, z_tap)                             # 160 mm nipple: the set clears the drop
            self.pipe(15, p0, p1_, "PI/PT STAGE 1 FEED TAPPING DN15")
            corner = (p1_[0] - self.elbow_ce(15), y_d, z_tap)
            pe_in, pe_out = self.router.place_elbow(el15, corner, v_neg(X), Z, "PI/PT STAGE 1 FEED ELBOW DN15")
            self.router.place_terminal(pipt1, pe_out, Z, "PI/PT STAGE 1 FEED")
            self._pipt_face = dict(getattr(self, "_pipt_face", {}), **{"PI/PT STAGE 1 FEED": v_neg(Y)})
            self.notes.append(f"PI/PT STAGE 1 FEED: upright on a DN15 nipple + elbow off the drop at z {z_tap:.2f} (dial to the walkway)")
        self.step("stage 1 PI/PT upright", pipt_s1_upright)
        self.s1_join = None
        self.todo.append(f"stage 1 feed DN{dn1}: flanged inlet (stub end + CL150 flange + gasket + bolts) at ({x_in:.2f}, {y_fm:.2f}, {z_in:.2f}) "
                         f"for the line from the cartridge filter outlet / HPP-A301 discharge (off skid)")

        plan_lanes = str(rack.get("lane_plan", "")).lower() == "planes"
        if plan_lanes:
            # user 04-11-2026: one front / back arrangement in the 820 open pump extension - no stage line crosses another,
            # fewest elbows, risers / drops only in the pump line P (>= 0.45 from a pump axis, never over a motor), nothing
            # above the frame but pipes (<= 50 mm over the tubes), PI/PT horizontal, valves accessible
            yF, yB, yP = y_z0 + 0.14, y_z0 + 0.28, y_pump
            # CIP headers (user 04-11-2026: involve all CIP valves): feed DN150 in F at z 1.95 (over every lane, under the
            # 2.15 limit, clear of the posts), return DN150 in B at z 1.42 (free band between the B lanes)
            zCF, zCR = 1.52, 1.30                           # CIP tank-01 feed / return header levels (stages 1+2)
            x_bl, y_bl = 3.40, 3.78                         # battery-limit plane (vessel end face) / pump-bay lane beside the vessels
            zCF2, x_r2 = 0.72, 3.70                         # CIP tank-02 (stages 3+4): feed header in F at 0.95, return header along Y at the reject end
            dn_c2 = int(cip.get("feed2_dn", 65))
            self._pen_headers = [(yF, zCF, OD[dn_cf] / 2), (yB, zCR, OD[dn_cr] / 2), (yF, zCF2, OD[dn_c2] / 2)]
            x_cf0, x_cr0 = min(x_posts) - 0.144 - 0.12, -0.50   # closed ends at the feed side (beyond the S1 tie / last branch)
            # corridors of the CIP headers (routed after the stage lines): instruments placed earlier keep out of them
            y_out_ = y_z1 - 0.05
            rsv = [([(x_cf0, yF, zCF), (2.40, yF, zCF), (2.40, 3.78, zCF), (2.40, 3.78, 2.00), (3.40, 3.78, 2.00)], OD[dn_cf] / 2 + 0.03),
                   ([(x_cr0, yB, zCR), (3.40, yB, zCR)], OD[dn_cr] / 2 + 0.03),
                   ([(-2.62, yF, zCF2), (2.85, yF, zCF2), (2.85, 3.78, zCF2), (3.40, 3.78, zCF2)], OD[int(cip.get("feed2_dn", 65))] / 2 + 0.03),
                   ([(2.12, 3.733, 0.99), (2.12, 3.733, 0.33), (3.62, 3.733, 0.33)], OD[65] / 2 + 0.03),
                   ([(0.6, 0.30, 0.30), (3.64, 0.30, 0.30)], OD[50] / 2 + 0.03), ([(0.6, 0.235, 0.62), (3.64, 0.235, 0.62)], OD[20] / 2 + 0.03), ([(0.05, 0.15, 0.80), (3.64, 0.15, 0.80)], OD[125] / 2 + 0.04)]
            rsv += [([(xq_, 0.43, 0.22), (xq_, 0.43, 1.80)], 0.07) for xq_ in (max(x_posts) + 0.40, max(x_posts) + 0.23, max(x_posts) + 0.14, max(x_posts) + 0.08)]   # permeate risers
            rsv += [([(2.95, y_z0, 0.0), (2.95, y_z0, H)], 0.031), ([(2.95, y_z1 + 0.05, 0.0), (2.95, y_z1 + 0.05, H)], 0.031),
                    ([(2.95, y_z0, zCR - 0.12), (2.95, 3.40, zCR - 0.12)], 0.025)]
            self._reserved = [(pts_[i], pts_[i + 1], rr_, "CIP HEADER CORRIDOR", "pipe") for pts_, rr_ in rsv for i in range(len(pts_) - 1)]
            cip_f, cip_r = {}, {}
            pv = lambda dn_: self.pbv3(dn_)
            X_F, X_C = x_feed, x_conc
            order_x = [1.55, 0.0, -1.55]                    # evenly spaced (user): S2 at the concentrate end, S4, S3 next to the feed end
            px = {}
            if len(stages) == 4:
                px = {stages[1]: order_x[0], stages[3]: order_x[1], stages[2]: order_x[2]}
            else:
                px = {s_: pump_x[s_] for s_ in stages[1:]}

            def faces_any(s_, end_):
                for k in ("chain", "side", "down"):
                    f = faces(s_, end_, k)
                    if f:
                        return f, k
                return [], None

            def pipt_at(seg, dist, s_, label, direction):
                p = self.pipt(self.stage(s_).get("feed_pressure_bar", 16))
                return {seg: [(dist, ("terminal", p, direction), label)]} if p else {}

            pumps = {}
            for s_ in stages[1:]:
                b = boosters.get(s_) or {}
                fam = b.get("family") or b.get("model") or "CRN 32"
                pf = self.pump(fam, b.get("flow_m3h"), f"HPP BOOSTER S{s_}")
                tg = b.get("tag", f"HPP-S{s_}")
                pin, pout, nin, nout = self.place_pump(pf, px[s_], yP, -1, tg, f"{b.get('model', fam)} stage {s_} booster {b.get('flow_m3h', '')} m3/h")
                lo, hi = pf.info["bbox"]
                h_p = max(hi[1] - lo[1], hi[2] - lo[2])
                self.rec((px[s_], yP, z_base + 0.30), (px[s_], yP, z_base + 0.04 + h_p), 0.14, f"PUMP S{s_} BODY", kind="equipment")
                self.rec((px[s_], yP, z_base + 0.04 + h_p), (px[s_], yP, z_base + 0.04 + h_p + 0.60), 0.20, f"PUMP S{s_} + LIFTING SPACE", kind="equipment")
                self.notes.append(f"{tg} stage {s_} at x {px[s_]:.2f}, y {yP:.2f}: 0.6 m clear over the motor (lifting by the motor eye bolts), access from y > {y_z1:.2f}")
                pumps[s_] = dict(fit=pf, pin=pin, pout=pout, dn=pf.pump_dn, tag=tg)

            def grp(s_):
                return f"{2 * s_:02d}-00"

            def suction_end(s_n, dn_line):
                pm = pumps[s_n]
                with self.part_set(f"HPP S{s_n} SUCTION FLANGE SET"):
                    p_noz = self.flange_set(pm["dn"], pm["pin"], X, f"HPP S{s_n} SUCTION")
                if len(stages) > 1 and s_n == stages[1]:
                    # P&ID REV01 PBFV-302: isolates HPP-B301 from the stage-1 outlet during CIP
                    pb2 = self.fit("pbfv", pm["dn"], "PN16", NEW + rf"\VALVES\PBFV\SS316\PN 16\PBFV_DN{pm['dn']}_CI_SS316_ASME_PN16.par",
                                   ports=[dict(c=(0.0, 0.0, -0.025), n=(0.0, 0.0, -1.0), r=OD[pm["dn"]] / 2), dict(c=(0.0, 0.0, 0.025), n=(0.0, 0.0, 1.0), r=OD[pm["dn"]] / 2)],
                                   up=(0.0, 1.0, 0.0), required=False)
                    if pb2 is not None:
                        p_noz = self.forced(grp(s_n), self.flanged_inline, pb2, pm["dn"], p_noz, X, f"PBFV-302 HPP S{s_n} SUCTION", up=Z)
                return v_add(p_noz, v_mul(X, self.adapt_len(dn_line, pm["dn"])))

            def suction_adapt(s_n, dn_line, p_red):
                self.forced(grp(s_n), self.place_adapt, dn_line, pumps[s_n]["dn"], p_red, v_neg(X), f"HPP S{s_n} SUCTION")

            def discharge_start(s_, dn_line):
                pm = pumps[s_]
                with self.part_set(f"HPP S{s_} DISCHARGE FLANGE SET"):
                    p_d = self.flange_set(pm["dn"], pm["pout"], v_neg(X), f"HPP S{s_} DISCHARGE")
                return self.forced(grp(s_), self.place_adapt, pm["dn"], dn_line, p_d, v_neg(X), f"HPP S{s_} DISCHARGE")

            def side_manifold(fs_, dn_, tag_, out_dir):
                """Vertical manifold of side ports at their port plane, end caps both ends; returns (y, z_pen) where the
                line penetrates it between two ports from the pump side."""
                y_m = hdr_level(fs_, dn_)
                zs = sorted(f[0][2] for f in fs_)
                x_m = fs_[0][0][0]
                z_pen = (zs[0] + zs[1]) / 2 if len(zs) > 1 else zs[0] + 0.15
                pts_m = [(x_m, y_m, zs[0] - 0.10), (x_m, y_m, zs[-1] + 0.10)]
                self.run(dn_, pts_m, tag_, start=self.endcap(dn_), end=self.endcap(dn_))
                stubs(fs_, dn_, tag_)
                return x_m, y_m, z_pen

            last_s = stages[-1]
            for i, s_ in enumerate(stages):
                st = self.stage(s_)
                dn_c = _dn(st.get("out_dn"), 80)
                fs, kind = faces_any(s_, "conc")
                tag = f"STAGE {s_} CONC"
                if s_ == last_s:
                    # final reject as the P&ID: 3PBV-306 (CIP return) -> DN32 control station in the flow-meter zone (outer plane,
                    # reached from the flow-meter walkway): main line with PBV-302 (flush bypass), a loop over it with BV-316 /
                    # AGV-301 / BV-317 (actuator up, free above), a DN25 bypass with GLV-301 between the loop risers -> DN50 out
                    ys = sorted(f[0][1] for f in fs)
                    zc = hdr_level(fs, dn_c)
                    y_r = float(zone_fm[0]) + 0.15                    # 0.28 m clear to the stage valve handwheels (user: use the space between)
                    dn_cv = 32
                    ps_ = -1.0 if str(rack.get("permeate_side", "feed")).lower().startswith("feed") else 1.0   # permeate side (set again in permeate_pid)
                    x_u, x_b, x_a = (-0.75, -1.20, -2.40) if ps_ > 0 else (2.30, 1.70, 0.80)   # feed-side layout: station flows -X in the front lane west of the panel bay (x >= 1.67), DN50 straight out of the feed-end face (3 elbows)
                    z_m, z_mid, z_top = (0.50, 0.78, 1.06) if ps_ > 0 else (0.50, 0.685, 0.86)   # compact tiers 185 / 175 mm (user ref 06-11-2026)
                    z_lo = 0.50
                    y_up = float(zone_fm[0]) + (0.50 if ps_ > 0 else 0.555)   # drop at the vessel end between the top-band main (y <= 0.50) and the bells (y >= 0.61)
                    ptsA = [(X_C, ys[-1] + 0.10, zc), (X_C, y_up, zc), (X_C, y_up, z_lo), (X_C, y_r, z_lo), (x_u - 0.25, y_r, z_lo)]
                    self.hdr_supports.append((X_C, y_r, ys[-1] + 0.10, zc, OD[dn_c] / 2, tag))
                    pipt_r = self.pipt(st.get("feed_pressure_bar", 16))
                    inl = {2: [(0.10, ("terminal", pipt_r, Z), f"PI/PT {tag}")]} if pipt_r else {}   # right after the stage-4 vessels
                    # branch down, under the rack at the reject end (below the permeate headers), up in the pump zone beside the
                    # B lane and into the CIP return header (user 05-11-2026: tie-in, no separate CIP flange)
                    if ps_ < 0:
                        # feed-side layout (user 06-11-2026: inside the frame, supported from the frame, fewest elbows): 3PBV down just inside the
                        # reject-end post (x 1.97), then straight north under the bottom vessel row on the bottom band z 0.33 (base rails top
                        # 0.23, vessel rails bottom 0.40), then east into the CIP return riser (x 2.12) - two elbows
                        along4, x_r4 = X_C - 2.22, 2.12                 # tee at 2.22: the 3PBV branch port lands at x 1.97, west of the stage-1 conc low run (x >= 2.06)
                        # north to the CIP return line, then east into the side of its riser at x 2.12 (the line only spans x 2.12..3.62): 2 elbows
                        cipi = [(3, along4, pv(dn_c), v_neg(Z), lambda p: [(p[0], p[1], 0.33), (p[0], 3.733, 0.33), (2.12 - self.pen_cut(OD[65] / 2, OD[dn_c] / 2), 3.733, 0.33)], None, f"3PBV CIP RETURN S{s_}")] if cip_on else []
                    else:
                        along4, x_r4 = X_C - (max(x_posts) - 0.09), 3.30
                        cipi = [(3, along4, pv(dn_c), v_neg(Z), lambda p: [(p[0], p[1], 0.10), (3.30, p[1], 0.10), (3.30, 3.733, 0.10), (3.30, 3.733, 0.33 - self.pen_cut(OD[65] / 2, OD[dn_c] / 2))], None, f"3PBV CIP RETURN S{s_}")] if cip_on else []

                    def reject_station(dn_c=dn_c, tag=tag, fs=fs, ptsA=ptsA, inl=inl, cipi=cipi, y_r=y_r):
                        self.run_x(dn_c, ptsA, tag, inline=inl, start=self.endcap(dn_c), cip=cipi)
                        stubs(fs, dn_c, tag)
                        e6 = None                                                 # tied into the CIP tank-02 return line from below
                        e6b = self.cip_ends.get(f"3PBV CIP RETURN S{s_}")
                        if e6b:
                            self._branches = getattr(self, "_branches", []) + [(f"3PBV CIP RETURN S{s_} BRANCH", (x_r4, 3.733, 0.33), OD[dn_c] / 2, OD[65] / 2)]
                        if e6:
                            face6, t6 = self.flange_in(dn_c, e6, X, f"{tag} CIP RETURN OUTLET")
                            self.bolts(dn_c, face6, X, t6, f"{tag} CIP RETURN OUTLET")
                            self.todo.append(f"final reject CIP return DN{dn_c}: flanged at the reject end ({face6[0]:.2f}, {face6[1]:.2f}, {face6[2]:.2f})")
                        sg = -1.0                                                 # the station flows -X along the front lane (both layouts)
                        D = (sg, 0.0, 0.0)
                        x_1, x_2 = (x_b, x_a) if sg < 0 else (x_a, x_b)          # take-off riser / return riser of the control loop
                        cur = self.place_adapt(dn_c, dn_cv, ptsA[-1], D, f"{tag} REDUCER")
                        pbv = self.pbv_or_none(dn_cv)
                        if pbv is not None:
                            p_v = (x_1 + sg * 0.30, y_r, z_m)                    # PBV-302 just downstream of the loop take-off
                            self.pipe(dn_cv, cur, p_v, f"{tag} PIPE")
                            cur = self.router.place_inline(pbv, p_v, D, f"{tag} PBV-302", up=Z if ps_ > 0 else Y)   # compact tiers: actuator toward the vessels, under the bypass
                        p2 = (x_2 + sg * 0.25, y_r, z_m)
                        self.pipe(dn_cv, cur, p2, f"{tag} PIPE")
                        p3 = self.place_adapt(dn_cv, dn_c, p2, D, f"{tag} REDUCER")
                        if ps_ > 0:
                            z_band = 0.40                            # down the end post, along the low front band under the station main (z 0.50) and the permeate main (0.80)
                            pts_o = [p3, (p3[0] - 0.08, y_r, z_m), (p3[0] - 0.08, y_r, z_band), (x_bl + 0.36, y_r, z_band)]
                            d_out = X
                        else:
                            pts_o = [p3, (-x_bl - 0.30, y_r, z_m)]   # straight on along the lane to the feed-end face (no return band, no extra elbow); face at x_bl + 0.30 like every battery limit
                            d_out = v_neg(X)
                        self.run(dn_c, pts_o, f"{tag} OUTLET LINE")
                        face, t_fl = self.flange_in(dn_c, pts_o[-1], d_out, f"{tag} OUTLET")
                        self.bolts(dn_c, face, d_out, t_fl, f"{tag} OUTLET")
                        bv3p = self.fit("bv3p", 32, "BW", NEW + r"\VALVES\BV\SS316\3 PIECE BALL VALVE\3P BV BUTT WELD\BV_3P_DN32_SS316_BW.par",
                                        ports=[dict(c=(-0.055, 0.0, 0.0), n=(-1.0, 0.0, 0.0), r=OD[32] / 2), dict(c=(0.055, 0.0, 0.0), n=(1.0, 0.0, 0.0), r=OD[32] / 2)],
                                        up=(0.0, 1.0, 0.0), required=False)
                        agv = None
                        try:
                            agv = self.agv(dn_cv)
                        except Exception:
                            pass
                        g_l = 0.20 if ps_ > 0 else 0.10                           # loop stub past the riser / spacer between the loop valves (compact station)
                        g_s = 0.10 if ps_ > 0 else 0.05
                        self.run(dn_cv, [(x_1, y_r, z_m), (x_1, y_r, z_top), (x_1 + sg * g_l, y_r, z_top)], f"{tag} CONTROL LOOP")
                        cur = (x_1 + sg * g_l, y_r, z_top)
                        if bv3p is not None:
                            cur = self.router.place_inline(bv3p, cur, D, f"{tag} BV-316", up=Z)
                        if agv is not None:
                            p_g = (cur[0] + sg * g_s, y_r, z_top)
                            self.pipe(dn_cv, cur, p_g, f"{tag} CONTROL LOOP PIPE")
                            cur = self.flanged_inline(agv, dn_cv, p_g, D, f"{tag} AGV-301", up=Z)
                        if bv3p is not None:
                            p_g = (cur[0] + sg * g_s, y_r, z_top)
                            self.pipe(dn_cv, cur, p_g, f"{tag} CONTROL LOOP PIPE")
                            cur = self.router.place_inline(bv3p, p_g, D, f"{tag} BV-317", up=Z)
                        p_l = (x_2 - sg * g_l, y_r, z_top)
                        if sg * (p_l[0] - cur[0]) > 0.004:
                            self.pipe(dn_cv, cur, p_l, f"{tag} CONTROL LOOP PIPE")
                        else:
                            self.errors.append(f"reject control loop too short ({cur[0]:.2f} vs {p_l[0]:.2f})")
                        self.run(dn_cv, [p_l, (x_2, y_r, z_top), (x_2, y_r, z_m)], f"{tag} CONTROL LOOP")
                        glv = self.fit("glv", 25, "CLS150", NEW + r"\VALVES\GLOBE VALVE\DN25-GLOBE_VALVE-SS316-ASME-CLASS150.par", up=(0.0, 1.0, 0.0), required=False)
                        pg = [(x_1, y_r, z_mid), (x_2, y_r, z_mid)]
                        if glv is not None:
                            self.run_x(25, pg, f"{tag} GLV BYPASS", flanged=[(0, 0.80, glv, f"{tag} GLV-301")])
                        else:
                            self.run(25, pg, f"{tag} GLV BYPASS")
                        self.todo.append(f"final reject DN{dn_c}: flange facing {'+X (reject end)' if ps_ > 0 else '-X (feed end)'} at ({face[0]:.2f}, {face[1]:.2f}, {face[2]:.2f}), to T-303")
                        self.notes.append("final reject as P&ID: 3PBV-306 at the reject end -> west at y 0.555 / z 0.50 -> DN32 compact station in the front lane "
                                          f"(x {min(x_a, x_b):.2f}..{max(x_a, x_b):.2f}: PBV-302 main, BV-316/AGV-301/BV-317 loop, GLV-301 DN25 bypass, tiers 185 / 175) "
                                          "-> DN50 straight on along the lane -> flange on the feed-end face (3 elbows in all)")
                    self.step(f"stage {s_} concentrate + final reject", reject_station)
                    continue
                nxt = stages[i + 1]

                def conc_route(s_=s_, nxt=nxt, dn_c=dn_c, fs=fs, kind=kind, tag=tag, i=i):
                    p_red = suction_end(nxt, dn_c)
                    # PI/PT on the drop in the pump line at ~1.2 m, facing the open side (+Y): visible from the pump walkway
                    if kind == "side":
                        x_m, y_m, z_pen = side_manifold(fs, dn_c, tag, X)
                        xd = px[nxt] + 0.75
                        pts = [(x_m, y_m, z_pen), (x_m, yB, z_pen), (xd, yB, z_pen), (xd, yP, z_pen), (xd, yP, p_red[2]), p_red]
                        # PI/PT upright on the suction run at the pump (user's example); CIP return 3-way on the B lane, up
                        cipi = [(1, X_C - 2.35, pv(dn_c), Y, lambda p: [(p[0], 3.733, p[2]), (p[0], 3.733, 0.33), (x_bl + 0.22, 3.733, 0.33)], None, f"3PBV CIP RETURN S{s_}")] if cip_on else []   # CIP tank-02 return line: 2 elbows
                        self.run_x(dn_c, pts, tag, inline=pipt_at(0, 0.10, s_, f"PI/PT {tag}", v_neg(X)), cip=cipi)   # manifold outlet
                    else:
                        ys = sorted(f[0][1] for f in fs)
                        zc = hdr_level(fs, dn_c)
                        if i == 0:
                            # straight over frame 2 into the pump line, down, into the S2 suction (2 elbows)
                            pts = [(X_C, ys[0] - 0.10, zc), (X_C, yP, zc), (X_C, yP, p_red[2]), p_red]
                            inl = pipt_at(1, 0.30, s_, f"PI/PT {tag}", v_neg(X))      # drop just below the stage-1 conc header
                            cipi = [(1, zc - zCR - self.cip_branch_offset(dn_c), pv(dn_c), v_neg(Y), lambda p: [(p[0], yB, p[2])], None, f"3PBV CIP RETURN S{s_}")] if cip_on else []
                            self.hdr_supports.append((X_C, ys[0] - 0.10, yP, zc, OD[dn_c] / 2, tag))
                        else:
                            xd = px[nxt] + 0.75
                            pts = [(X_C, ys[0] - 0.10, zc), (X_C, yB, zc), (xd, yB, zc), (xd, yP, zc), (xd, yP, p_red[2]), p_red]
                            inl = pipt_at(1, 0.30, s_, f"PI/PT {tag}", Y)             # right after the vessels (impulse drop under the high run)
                            cipi = [(3, zc - zCR - self.cip_branch_offset(dn_c), pv(dn_c), X, lambda p: [(p[0], yB, p[2])], None, f"3PBV CIP RETURN S{s_}")] if cip_on else []   # on the drop, branch along the pump line, into the header from the side
                            self.hdr_supports.append((X_C, ys[0] - 0.10, yB, zc, OD[dn_c] / 2, tag))
                        self.run_x(dn_c, pts, tag, inline=inl, start=self.endcap(dn_c), cip=cipi)
                        stubs(fs, dn_c, tag)
                    suction_adapt(nxt, dn_c, p_red)
                self.step(f"stage {s_} concentrate -> booster S{nxt}", conc_route)

                stn = self.stage(nxt)
                dn_f = _dn(stn.get("in_dn"), dn_c)
                fsf, kf = faces_any(nxt, "feed")
                ftag = f"STAGE {nxt} FEED"

                def feed_route(nxt=nxt, dn_f=dn_f, fsf=fsf, kf=kf, ftag=ftag):
                    p0 = discharge_start(nxt, dn_f)
                    xr = px[nxt] - 0.55
                    if kf == "side":
                        # next to the feed end: along the pump line, up at the port plane, into the manifold (2 elbows)
                        x_m, y_m, z_pen = side_manifold(fsf, dn_f, ftag, v_neg(X))
                        pts = [p0, (x_m, yP, p0[2]), (x_m, yP, z_pen), (x_m, y_m, z_pen)]
                        self._flip_act = set(getattr(self, "_flip_act", set())) | {f"3PBV CIP FEED S{nxt}"}
                        cipi = [(0, p0[0] - (-2.02), pv(dn_f), Z, lambda p: [(p[0], p[1], zCF2), (p[0], yF, zCF2)], None, f"3PBV CIP FEED S{nxt}")] if cip_on else []   # inside the pump bay, clear of the end-station base cross
                        self.run_x(dn_f, pts, ftag, inline=pipt_at(1, max(0.15, z_pen - p0[2] - 0.25), nxt, f"PI/PT {ftag}", X), cip=cipi)   # riser into the manifold
                    elif kf == "down":
                        # bottom header: lane in F at 0.60, down at the port plane, along -Y into the header
                        ys = sorted(f[0][1] for f in fsf)
                        lv = hdr_level(fsf, dn_f)
                        zl = max(0.60, lv + 0.30)
                        pts = [p0, (xr, yP, p0[2]), (xr, yP, zl), (xr, yF, zl), (X_F, yF, zl), (X_F, yF, lv), (X_F, ys[0] - 0.10, lv)]
                        self.hdr_supports.append((X_F, ys[0] - 0.10, yF, lv, OD[dn_f] / 2, ftag))
                        inl = pipt_at(4, 0.10, nxt, f"PI/PT {ftag}", X)        # riser into the bottom header (vessel inlet)
                        cipi = [(3, xr - (-1.20), pv(dn_f), Y, lambda p: [(p[0], p[1], zCF2), (p[0], yF, zCF2)], None, f"3PBV CIP FEED S{nxt}")] if cip_on else []
                        self.run_x(dn_f, pts, ftag, inline=inl, end=self.endcap(dn_f), cip=cipi)
                        stubs(fsf, dn_f, ftag)
                    else:
                        # top header: jog to F at nozzle level, up in F to 1.40, along F (under the CIP return level band, clear of the
                        # B lane), up to the header level just before the feed end (beside the S3 manifold), along -Y = the header
                        ys = sorted(f[0][1] for f in fsf)
                        lv = hdr_level(fsf, dn_f)
                        zl2 = min(1.15, lv - 0.30)                 # over the stage-3 concentrate run in B (0.99)
                        xe = X_F + 0.25
                        pts = [p0, (xr, yP, p0[2]), (xr, yP, zl2), (xr, yF, zl2), (xe, yF, zl2), (xe, yF, lv), (X_F, yF, lv), (X_F, ys[0] - 0.10, lv)]
                        self.hdr_supports.append((X_F, ys[0] - 0.10, yF, lv, OD[dn_f] / 2, ftag))
                        inl = pipt_at(4, 0.20, nxt, f"PI/PT {ftag}", Y)        # riser into the stage header (vessel inlet), pump side
                        # CIP feed 3-way mid-bay on the F lane, branch straight up into the CIP feed header
                        cipi = [(3, xr - (-1.25), pv(dn_f), Z, lambda p: [(p[0], p[1], zCF)], None, f"3PBV CIP FEED S{nxt}")] if cip_on else []
                        self.run_x(dn_f, pts, ftag, inline=inl, end=self.endcap(dn_f), cip=cipi)
                        stubs(fsf, dn_f, ftag)
                self.step(f"booster S{nxt} discharge -> stage {nxt} feed", feed_route)

            def x_end_for(yh, zh, x_default):
                xs_b = [(pt[0], rb) for btg, pt, rb, rh in getattr(self, "_branches", []) if abs(pt[1] - yh) < 0.006 and abs(pt[2] - zh) < 0.006]
                if not xs_b:
                    return x_default
                return min(x_default, min(x - rb - 0.05 - 0.065 - 0.01 for x, rb in xs_b))

            def cip_headers_lane():
                """CIP feed header (F, z 1.95): closed at x 1.50, flanged inlet at the feed end; CIP return header (B, z 1.42):
                closed at x -0.95, flanged outlet at the concentrate end. The stage branches penetrate them."""
                dn_cf_, dn_cr_ = dn_cf, dn_cr
                y_out = y_z1 - 0.05
                pf_ = [(x_end_for(yF, zCF, x_cf0), yF, zCF), (2.40, yF, zCF), (2.40, y_bl, zCF), (2.40, y_bl, 2.00), (x_bl, y_bl, 2.00)]   # end face, pump bay
                if getattr(self, "_x_t1", None) is not None:
                    pf_[0] = (self._x_t1 + 0.20, yF, zCF)        # continues the stage-1 CIP tie (no end cap, no tee)
                    fl_s1 = [(0, 0.10, self._pbfv_s1, "PBFV-301 CIP FEED HEADER", Y), (0, 3.20, self._pbfv_s1, "PBFV-303 CIP FEED HEADER", Z)] if getattr(self, "_pbfv_s1", None) else None
                    self.run_x(dn_cf_, pf_, "CIP FEED HEADER", flanged=fl_s1)
                else:
                    self.run(dn_cf_, pf_, "CIP FEED HEADER", start=self.endcap(dn_cf_))
                face, t_fl = self.flange_in(dn_cf_, pf_[-1], X, "CIP FEED INLET")
                self.bolts(dn_cf_, face, X, t_fl, "CIP FEED INLET")
                self.todo.append(f"CIP feed DN{dn_cf_}: flanged inlet at ({face[0]:.2f}, {face[1]:.2f}, {face[2]:.2f}) from the CIP pump")
                pr_ = [(x_end_for(yB, zCR, x_cr0), yB, zCR), (x_bl, yB, zCR)]   # straight to the end face: the B lane is clear (no elbow)
                self.run(dn_cr_, pr_, "CIP RETURN HEADER", start=self.endcap(dn_cr_))
                face, t_fl = self.flange_in(dn_cr_, pr_[-1], X, "CIP RETURN OUTLET")
                self.bolts(dn_cr_, face, X, t_fl, "CIP RETURN OUTLET")
                self.todo.append(f"CIP return DN{dn_cr_}: flanged outlet at ({face[0]:.2f}, {face[1]:.2f}, {face[2]:.2f}) to the CIP tank")
            def cip_headers_t2():
                """CIP tank-02 (stages 3+4, P&ID DN65): feed header in F at 0.95 from the feed-end taps (jog round the S2 riser),
                up at x 2.80 and over to the reject-end connection; return header along Y beyond the vessel heads (x 3.70,
                z 0.45) collecting the stage-3 and final-reject returns, out at the reject end."""
                e_s3 = None
                head2 = [e_s3, (e_s3[0], e_s3[1], zCF2), (e_s3[0], yF, zCF2)] if e_s3 else [(x_end_for(yF, zCF2, -2.62), yF, zCF2)]
                pf2 = head2 + [(2.85, yF, zCF2), (2.85, y_bl, zCF2), (x_bl, y_bl, zCF2)]                    # straight: 2 elbows
                self.run(dn_c2, pf2, "CIP FEED HEADER T2", start=None if e_s3 else self.endcap(dn_c2))
                face, t_fl = self.flange_in(dn_c2, pf2[-1], X, "CIP FEED INLET T2")
                self.bolts(dn_c2, face, X, t_fl, "CIP FEED INLET T2")
                self.todo.append(f"CIP tank-02 feed DN{dn_c2} (stages 3+4): flanged inlet ({face[0]:.2f}, {face[1]:.2f}, {face[2]:.2f})")
                e3 = self.cip_ends.get("3PBV CIP RETURN S3")
                if e3:                                       # the stage-3 return branch is the tank-02 return line (S4 joins it)
                    face, t_fl = self.flange_in(dn_c2, e3, X, "CIP RETURN OUTLET T2")
                    self.bolts(dn_c2, face, X, t_fl, "CIP RETURN OUTLET T2")
                    self.todo.append(f"CIP tank-02 return DN{dn_c2} (stages 3+4): flanged outlet ({face[0]:.2f}, {face[1]:.2f}, {face[2]:.2f})")
                self.notes.append("CIP as P&ID: tank-01 headers serve stages 1+2 (feed DN150 / return DN125), tank-02 headers serve "
                                  f"stages 3+4 (DN{dn_c2} feed / return); permeate -> CIP-01 / CIP-02 separate")
            def bl_support_frame():
                """User 05-11-2026: the flanged ends are carried by the skid frame - the pump-bay corner leg (x 2.34, y 3.85) is
                extended up to the frame top and tied to the closed frame; an end support post beside the flange stack (x 3.05,
                y 3.915, 50x50x3) is tied to it at the base and at the top; the pipes are clamped to it."""
                sq80 = (FSEC("80x80x3"), (0.08, 0.08, 0.003))
                sq50 = (FSEC("50x50x3"), (0.05, 0.05, 0.003))
                xc, yc = max(getattr(self, "_st_open", x_posts)), y_z1
                zb_tie = z_base
                # user 05-11-2026: an end station like the main frames (posts on the main post lines), not a loose post;
                # L supports (smallest tube that carries the pipe) under each battery-limit line
                xs_ = 2.95
                # user 06-11-2026: NO floor stanchions / extra base plates - the station hangs from the frame: the pump-bay corner
                # leg (xc, yc) is extended to the frame top, the posts start at the base-tie level and are tied at the base and the top
                z_leg_top = 1.83                                   # below the CIP feed DN150 lane (z 2.00, bottom 1.916) and its riser elbow (clash 06-11-2026)
                self.frames(sq80[0], sq80[1], [((xc, yc, z_base + 0.04), (xc, yc, z_leg_top))], "POST BL CORNER LEG EXTENSION 80x80x3 (on the pump-bay leg)")
                self.rec((xc, yc, z_base), (xc, yc, z_leg_top), 0.046, "POST BL LEG EXT", kind="frame")
                for yq in (y_z0, yc + 0.05):                       # outer post 50 mm off the leg line: clear of the DN150 lane at y 3.78
                    a3, b3 = (xs_, yq, zb_tie - 0.025), (xs_, yq, H - 0.04)
                    self.frames(sq50[0], sq50[1], [(a3, b3)], "POST BL 50x50x3 (battery-limit end station, hung from the frame)")
                    self.rec(a3, b3, 0.031, "POST BL", kind="frame")
                    for zt_ in (zb_tie, (H - 0.065) if yq < yc else z_leg_top - 0.05):   # base tie + top tie (y_z0 post: to the full-height main post; outer post: to the leg extension)
                        a4, b4 = (xc + 0.04, yq, zt_), (xs_ - 0.025, yq, zt_)
                        self.frames(sq50[0], sq50[1], [(a4, b4)], "BL END STATION TIE 50x50x3")
                        self.rec(a4, b4, 0.031, "BL END STATION TIE", kind="frame")
                legs_l = [(yc + 0.05, 3.70, 2.00, OD[dn_cf] / 2), (yc + 0.05, 3.70, zCF2, OD[int(cip.get("feed2_dn", 65))] / 2),
                          (yc + 0.05, 3.70, 0.33, OD[65] / 2), (y_z0, 3.40, zCR, OD[dn_cr] / 2)]
                for y_from, y_to, zp, rp in legs_l:
                    za_ = zp - rp - 0.030 - 0.015                      # 30 mm under the pipe: room for the library welded clamp
                    sgn_ = -1.0 if y_to < y_from else 1.0
                    a5, b5 = (xs_, y_from + sgn_ * 0.025, za_), (xs_, y_to, za_)
                    self.frames(FSEC("30x30x3"), (0.03, 0.03, 0.003), [(a5, b5)],
                                "BL L SUPPORT 30x30x3")
                    self.rec(a5, b5, 0.021, "HEADER SUPPORT ARM H15", kind="frame")
                self.notes.append("battery limits: CIP tank-01 feed / return and tank-02 feed / return flanges face +X at x 3.25 in the "
                                  "pump bay (y 3.78, z 2.00 / 0.90 / 0.52 / 0.30), beside the vessel block; final reject DN50 straight "
                                  "out on the feed-end face; carried by a battery-limit end station hung from the frame (no base plates), L supports")
            def panels():
                """User 05-11-2026: 2 control panels 600 x 600 x 210 mm, easy access + wiring from the pumps / instruments: side by side on
                the open (walkway) side of the pump bay, door facing +Y, hung on 50x50x3 uprights welded to the pump-bay base rail."""
                sq50p = (FSEC("50x50x3"), (0.05, 0.05, 0.003))
                part = se.make_tube(os.path.join(self.parts, "CONTROL_PANEL_600X600X210.par"), 0.60, 0.60, 0.0, 0.21, moc="SS304",
                                    description="CONTROL PANEL 600x600x210 (IP65, door facing the walkway)")
                y_front = float(zone_fm[0]) - 0.04                 # front post line (walkway side)
                y_back = y_front + 0.10                             # INSIDE the frame (correction 15, 06-11-2026): y 0.06..0.27, door to the walkway (-Y) through the post line
                xc_p = 2.23                                         # stacked beside the reject-end front post, inside it: x 1.93..2.53 (post face at 2.556)
                for k, (zc_p, lab) in enumerate(((1.70, "ELECTRICAL"), (1.00, "PNEUMATIC"))):   # top 1.40..2.00 electrical, bottom 0.70..1.30 pneumatic; the reject line passes below at z 0.50
                    self.forced("01-02", self.router.put, part, ROT_ID, (xc_p, y_back, zc_p), f"CONTROL PANEL {k + 1} {lab}", f"600x600x210 {lab.lower()} panel beside the reject-end front post, door facing -Y")
                # fixing: the middle post + 50x50x3 cross members between the front posts (flush with the post faces), no separate stand
                y_m = y_front + 0.055                            # cross members flush with the INSIDE faces of the front posts
                x_p0, x_p1 = 0.04, max(x_posts) - 0.04
                mem = [((x_p0, y_m, 1.975), (x_p1, y_m, 1.975)), ((1.85, y_m, 1.325), (x_p1, y_m, 1.325)), ((1.85, y_m, 0.675), (x_p1, y_m, 0.675)),
                       ((1.85, y_m, 0.70), (1.85, y_m, 1.95))]   # top member post to post; middle / bottom short on an upright at x 1.85 (clear of the reject station loop, x <= 1.35)
                self.frames(sq50p[0], sq50p[1], mem, "PANEL MEMBER 50x50x3 (front posts)")
                for a_, b_ in mem:
                    self.rec(a_, b_, 0.031, "PANEL CROSS MEMBER", kind="frame")
                self.notes.append(f"2 control panels 600x600x210 INSIDE the frame beside the reject-end front post, x 1.93..2.53, y {y_back:.2f}..{y_back + 0.21:.2f} (door to the walkway): "
                                  "electrical z 1.40-2.00 over pneumatic z 0.70-1.30, on 50x50x3 cross members between the front posts (refs WTT-0871 / WTT-0528); reject line below at z 0.50")
            if rack.get("panels", True):                       # user 06-11-2026: front face of the reject-end bay (image)
                self.step("control panels", panels)
            else:
                self.todo.append("CONTROL PANELS (2 x 600x600x210): not placed - position to be confirmed by the designer")
            if cip_on:
                self.step("battery-limit support frame (pump bay)", bl_support_frame)
                self.step("CIP feed / return headers", cip_headers_lane)
                self.step("CIP tank-02 feed / return headers", cip_headers_t2)

            def cip_s1():
                j = getattr(self, "s1_join", None)
                if not j:
                    return
                xj, yj, zj, dnj = j
                x_c1 = -2.60
                tag = "STAGE 1 CIP FEED LINE PBV CIP FEED S1"
                pts_a = [(x_c1, yF, zCF), (x_c1, yF, zj), (x_c1, yF - 0.40, zj)]
                self.run(dnj, pts_a, "CIP FEED S1 LINE")
                pbv = self.pbv_or_none(dnj)
                cur = pts_a[-1]
                if pbv is not None:
                    cur = self.flanged_inline(pbv, dnj, cur, v_neg(Y), "PBV CIP FEED S1", up=v_neg(X))
                pts_b = [cur, (x_c1, yj, zj), (xj, yj, zj)]
                self.run(dnj, pts_b, "CIP FEED S1 LINE")          # meets the stage-1 header end (its start point)
                self.hdr_supports.append((x_c1, yj, yF, zj, OD[dnj] / 2, "CIP FEED S1 LINE"))
                self.notes.append("stage-1 CIP feed from the CIP feed header over frame 2 into the stage-1 header end, isolation PBV DN150 "
                                  "(P&ID 3PBV-301 on the stage-1 feed: modelled as a 2-way PBV on the CIP line - confirm)")
            if cip_on:
                self.step("CIP feed to stage 1 (from the CIP header)", cip_s1)

            def permeate_lane():
                """User 04-11-2026: permeate collected at the concentrate end only, each stage separately; collectors inside the
                vessel space (column gaps, as WTT-0765); stage headers under the rack to the flow-meter zone; there every stage
                runs horizontally along the frame at its own level, the levels and the common permeate header evenly spaced over
                the frame height; flanged EMFMs stacked at one x mid-bay; sampling valve on every feed-end permeate port."""
                post_lines = {round(y, 3) for f in (rack.get("frames") or [y_posts]) for y in f}
                y_l = float(zone_fm[0]) + 0.40                        # flow-meter lane plane (inside the closed FM zone)
                Zh = 0.33                                             # stage headers under the rack (over the base arms)
                st_sorted = sorted(stages)
                xs = {s_: x for s_, x in zip(st_sorted, [2.50, 2.68, 2.86, 2.98, 3.06])}
                n_l = len(st_sorted) + 1
                z_lo_l, z_hi_l = 0.75, 1.87
                levels = [z_lo_l + (z_hi_l - z_lo_l) * k / (n_l - 1) for k in range(n_l)]      # 4 stages + common, even
                z_c = levels[-1]
                x_em = (x_posts[1] + x_posts[2]) / 2 if len(x_posts) >= 3 else 1.17       # EMFMs stacked mid-bay
                x_end = {s_: -2.85 + 0.15 * k for k, s_ in enumerate(st_sorted)}          # lower lanes reach further (clear of the S1 inlet)
                collar = self.collar()
                hc = self.fit("hc", 25, "0765", [r"PRASATH\WTT-0765\hc_male_dn25_permeate_hose_npt.par"],
                              ports=[dict(c=(0.0, 0.0, 0.0), n=(0.0, -1.0, 0.0), r=0.0167), dict(c=(0.018, 0.029, 0.0), n=(1.0, 0.0, 0.0), r=0.0108)], required=False)
                dn_common = self.dn_line("common_permeate", 125)
                for k, s_ in enumerate(st_sorted):
                    vs = by_stage[s_]
                    dn_s = _dn(self.stage(s_).get("perm_dn"), 50)
                    dn_col = min(dn_s, 65)
                    x_s = xs[s_]
                    z_k = levels[k]
                    # gap per column: inner gaps only (post lines carry the support arms), shared with another column of the
                    # stage when possible, else the gap towards the flow-meter side
                    cols_s = sorted({v["y"] for v in vs})
                    gaps = {}
                    for yc in cols_s:
                        cand = [round(yc - hp, 3), round(yc + hp, 3)]
                        cand = [g for g in cand if g not in post_lines] or cand
                        shared = [g for g in cand if any(abs(g - round(yo + hp, 3)) < 1e-6 or abs(g - round(yo - hp, 3)) < 1e-6 for yo in cols_s if yo != yc)]
                        gaps[yc] = shared[0] if shared else cand[0]
                    tag_h = f"PERMEATE S{s_}"
                    g_max = max(gaps.values())
                    # header along Y under the rack -> riser in the FM zone -> lane with the EMFM -> up into the common header
                    pts_h = [(x_s, g_max + 0.10, Zh), (x_s, y_l, Zh), (x_s, y_l, z_k), (x_end[s_], y_l, z_k), (x_end[s_], y_l, z_c)]
                    em = self.emfm(dn_s)
                    flanged = [(2, x_s - x_em, em, f"EMFM FT-50{s_} PERMEATE S{s_} DN{dn_s}")] if em is not None else []   # on the lane
                    self.step(f"stage {s_} permeate header + flow meter", lambda pts_h=pts_h, dn_s=dn_s, tag_h=tag_h, flanged=flanged: (
                        self.run_x(dn_s, pts_h, tag_h, start=self.endcap(dn_s), flanged=flanged)))
                    self.paths.append((tag_h, list(pts_h)))
                    for g in sorted(set(gaps.values())):
                        rows = sorted([v for v in vs if gaps[v["y"]] == g], key=lambda v: v["z"])
                        z_top_c = rows[-1]["z"] + 0.10
                        gy = g + off[g]
                        pts_c = [(x_col, gy, z_top_c), (x_col, gy, zh_stage[s_])]
                        inl = {0: []}
                        hoses = []
                        for v in rows:
                            side_y = 1.0 if v["y"] > g else -1.0
                            off = 0.04 * side_y                                  # two columns into one gap: one hose above, one below
                            zh_v = v["z"] + off
                            if collar is not None:
                                inl[0].append((z_top_c - zh_v, ("terminal", collar, X), f"HOSE COLLAR S{s_} C{v['col']+1}R{v['row']+1}"))
                            p_boss = (v["L"] / 2 - se_vessel.BOSS_FACE_IN - 0.023, v["y"], v["z"])   # thread tip; hex shoulder (23 mm) seated on the boss face, thread in the 1" NPT port (user 06-11-2026)
                            if hc is not None:
                                a = hc.ports[0]
                                Rh = sp.rotation_from_pairs(a["n"], (1.0, 0.0, 0.0), v_neg(X), v_neg(Z))
                                self.router.put(hc.path, Rh, v_sub(p_boss, sp.apply(Rh, a["c"])), f"PERMEATE S{s_} HOSE CONNECTOR C{v['col']+1}R{v['row']+1}", "HC male DN25 NPT (WTT-0765)")
                                p_barb = v_add(p_boss, (0.037, 0.0, 0.0))     # hose start on the straight barb axis, 2 mm past the hex (barb tip at +0.075)
                            else:
                                p_barb = v_add(p_boss, (0.04, 0.0, 0.0))
                            p_turn = (p_barb[0], g, zh_v)
                            p_col = (x_s + OD[dn_col] / 2 + (0.08 if collar is not None else 0.0), g, zh_v)
                            hoses.append((p_barb, p_turn, p_col, s_))
                        tag_c = f"PERMEATE S{s_} COLLECTOR G{g:.2f}"
                        if dn_s == dn_col and abs(gy - g_max) < 1e-9:
                            # same DN as its header: collector + header are ONE run with an elbow at the bottom (no overhang past the neighbour)
                            self._first_coll = getattr(self, "_first_coll", {}); self._first_coll[s_] = (pts_c, inl)
                        else:
                            pts_n = list(pts_c)
                            r_hd = OD[dn_s] / 2
                            pts_n[-1] = (x_col, gy, zh_stage[s_] + self.pen_cut(r_hd, OD[dn_col] / 2))
                            self._branches = getattr(self, "_branches", []) + [(tag_c, (x_col, gy, zh_stage[s_]), OD[dn_col] / 2, r_hd)]
                            self.step(f"stage {s_} permeate collector gap {g:.2f}", lambda pts_n=pts_n, dn_col=dn_col, tag_c=tag_c, inl=inl: (
                                self.run(dn_col, pts_n, tag_c, inline=inl, start=self.endcap(dn_col))))
                        for p_barb, p_turn, p_col, s2 in hoses:
                            self.pipe(25, p_barb, p_turn, f"PERMEATE S{s2} HOSE", "flexible hose DN25 (head to gap)")
                            self.pipe(25, p_turn, p_col, f"PERMEATE S{s2} HOSE", "flexible hose DN25 (along the gap to the collar)")
                    self.notes.append(f"stage {s_} permeate: collectors DN{dn_col} at x {x_s:.2f} in gap(s) {sorted(set(gaps.values()))}, "
                                      f"header DN{dn_s} under the rack at z {Zh:.2f}, flow-meter lane z {z_k:.2f}, EMFM at x {x_em:.2f}")
                # common permeate header (top level of the even stack), flanged outlet at the concentrate end
                pc = [(min(x_end.values()) - 0.10, y_l, z_c), (X_C + 0.35, y_l, z_c)]
                self.step("common permeate header", lambda: self.run(dn_common, pc, "PERMEATE COLLECTOR", start=self.endcap(dn_common)))
                self.paths.append(("PERMEATE COLLECTOR", list(pc)))
                try:
                    face, t_fl = self.flange_in(dn_common, pc[-1], X, "PERMEATE OUTLET")
                    self.bolts(dn_common, face, X, t_fl, "PERMEATE OUTLET")
                    self.todo.append(f"common permeate DN{dn_common}: flanged outlet at ({face[0]:.2f}, {face[1]:.2f}, {face[2]:.2f}) to the permeate tank")
                except Exception as ex:
                    self.errors.append(f"permeate outlet flange: {ex}")
                self.notes.append("flow-meter zone levels (even): " + ", ".join(f"{z:.2f}" for z in levels) + " (stages 1..n, then the common permeate)")
                # sampling valve on every feed-end permeate port
                # WTT-0871 vessel sampling set PV_SAMPLING_DN8.asm (collar RO-SC01 threaded into the permeate port, DN8 ball valve,
                # NPT x BW elbow): mount = collar thread face, local (0, 0, 0.045) facing +Z. The WTT-0675 PERMEATE_SAMPLE_ASM.asm is
                # an empty shell (0 occurrences) - it drew a placeholder triad on every vessel (05-11-2026).
                sample = self.fit("sample", 8, "0871", [r"PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\WTT-0871-RO& RRO\PV_SAMPLING_DN8.asm"],
                                  ports=[dict(c=(0.0, 0.0, 0.045), n=(0.0, 0.0, 1.0), r=0.015)], required=False)
                if sample is None:
                    self.todo.append("SBV sampling valves: WTT-0871 PV_SAMPLING_DN8.asm not reachable - sampling valves left out")
            def permeate_pid():
                """P&ID REV01 permeate: stage lanes at the front with PI, control valve, EMFM; H1 DN125 = stages 1+2, H2 DN50 =
                stages 3+4 -> 3PBV-307 (permeate / CIP tank-02). Collection at the concentrate end only."""
                post_lines = {round(y, 3) for f in (rack.get("frames") or [y_posts]) for y in f}
                y_p = float(zone_fm[0]) + 0.43                       # 23 mm off the zone posts, KGV hand wheels inside the envelope
                Zh = 0.30                                             # bottom headers under the bells (bell bottom z 0.40)
                ps = -1.0 if str(rack.get("permeate_side", "feed")).lower().startswith("feed") else 1.0   # user 06-11-2026: permeate off the FEED-end ports
                D_f = X if ps < 0 else v_neg(X)                       # flow direction of the stage lanes (towards the reject-end flange)
                self.notes.append(f"permeate taken from the {'FEED' if ps < 0 else 'REJECT'}-end permeate ports; sampling sets on the other port")

                def dn_col_r(dn_):
                    return OD[min(dn_, 65)] / 2
                order = sorted(stages)
                n_s = len(order)
                dn_h1_ = self.dn_line("common_permeate", 125)
                r_brm = max(OD[_dn(self.stage(s2).get("perm_dn"), 50)] for s2 in stages) / 2
                z_top_max = H - 0.03 - OD[dn_h1_] / 2                 # gooseneck top inside the frame height
                z_lo_l = 0.62 if ps > 0 else 0.70                     # feed-side: the lowest lane valve clears the reject line (y 0.15, z 0.50)
                z_hi_l = min(1.76 if ps > 0 else 1.70, z_top_max - self.elbow_ce(dn_h1_) - r_brm - 0.05)   # top lane on straight header pipe (feed-side: under the S3/S4 top headers)
                levels = [z_lo_l + (z_hi_l - z_lo_l) * k / max(1, n_s - 1) for k in range(n_s)]
                lane_order = order[::-1] if ps < 0 else order                              # feed-side (user 06-11-2026): bottom-to-top, stage 1 lowest
                lane_z = {s_: levels[n_s - 1 - k] for k, s_ in enumerate(lane_order)}
                by_level = sorted(order, key=lambda s_: lane_z[s_])
                r_by = {s2: OD[_dn(self.stage(s2).get("perm_dn"), 50)] / 2 for s2 in order}
                x_col = ps * (max(abs(x_) for x_ in x_posts) + 0.45)        # ONE straight line for every collector / bottom header (user, Image B); 0.45: clear of the feed-header clamps
                h1, h2 = order[:2], order[2:]
                xs, zh_stage, top_hdr, x_line = {}, {}, set(), {}
                if ps < 0 and n_s == 4:
                    # user 06-11-2026 (lanes bottom-to-top, nothing under the frame): two collector columns on the base-rail band.
                    # Column B on the collector line (x_col): S1 + S2; column A 310 outboard: S3 + S4. In each column the NEAR stage
                    # stands on the column line with the upper header (z 0.33), the FAR stage's header is lower and jogs outboard to
                    # its riser (its lane is higher, so no riser crosses a lane); the outboard column carries the two top lanes.
                    x_col_a = x_col + ps * 0.31
                    for line_x, near, far in ((x_col, h1[0], h1[1]), (x_col_a, h2[0], h2[1])):
                        x_line[near] = x_line[far] = line_x
                        xs[near] = line_x
                        o_ = max(r_by[near] + r_by[far] + 0.02, 2 * self.elbow_ce(_dn(self.stage(far).get("perm_dn"), 50)) + 0.02)
                        xs[far] = line_x + ps * o_                                          # far stage: riser outboard of the column line
                        zh_stage[near] = 0.33
                        zh_stage[far] = 0.33 - (r_by[near] + r_by[far] + 0.02)
                else:
                    o_acc, r_prev = 0.0, None
                    for s2 in reversed(by_level):                                 # S1 (top lane) first ... S4: risers staggered at the front lane
                        if r_prev is None:
                            xs[s2] = x_col
                        else:
                            o_acc = max(o_acc + (r_prev + r_by[s2] + 0.02), 2 * self.elbow_ce(_dn(self.stage(s2).get("perm_dn"), 50)) + 0.02)
                            xs[s2] = x_col - ps * o_acc                           # risers staggered inboard of the collector line
                        r_prev = r_by[s2]
                    z_acc, r_prev = 0.31, None
                    for s2 in sorted(order):                                      # bottom headers stacked under the bells: S1 highest ... S4 lowest
                        if r_prev is not None:
                            z_acc = z_acc - (r_prev + r_by[s2] + 0.02)
                        zh_stage[s2], r_prev = z_acc, r_by[s2]
                x_h1, x_h2 = (0.45, 0.87) if ps > 0 else (0.75, 0.15)   # feed-side U: H1 (S1+S2, lower lanes) east = main start, H2 (upper lanes) west; PBFV-304 between them
                collar = self.collar()
                hc = self.fit("hc", 25, "0765", [r"PRASATH\WTT-0765\hc_male_dn25_permeate_hose_npt.par"],
                              ports=[dict(c=(0.0, 0.0, 0.0), n=(0.0, -1.0, 0.0), r=0.0167), dict(c=(0.018, 0.029, 0.0), n=(1.0, 0.0, 0.0), r=0.0108)], required=False)
                kgv = self.fit("kgv", 100, "SS316", NEW + r"\VALVES\KGV\KGV_DN100_SS316_ASME.par",
                               ports=[dict(c=(0.0, 0.0, -0.026), n=(0.0, 0.0, -1.0), r=OD[100] / 2), dict(c=(0.0, 0.0, 0.026), n=(0.0, 0.0, 1.0), r=OD[100] / 2)],
                               up=(0.0, 1.0, 0.0), required=False)
                kgv80 = self.fit("kgv", 80, "TECOFI", r"C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS\work\TECOFI\KGV_DN80_SS316_TECOFI_VG6400-00.par",
                                 ports=[dict(c=(0.0, 0.0, -0.025), n=(0.0, 0.0, -1.0), r=OD[80] / 2), dict(c=(0.0, 0.0, 0.025), n=(0.0, 0.0, 1.0), r=OD[80] / 2)],
                                 up=(0.0, 1.0, 0.0), required=False)
                gv32 = self.fit("gv", 32, "FBSP", NEW + r"\VALVES\GATE VALVE\SS316\GATE_VALVE_DN32_SS316_FBSP.par",
                                ports=[dict(c=(-0.037, 0.0, 0.0), n=(-1.0, 0.0, 0.0), r=OD[32] / 2), dict(c=(0.037, 0.0, 0.0), n=(1.0, 0.0, 0.0), r=OD[32] / 2)],
                                up=(0.0, 1.0, 0.0), required=False)

                def emfm_r(dn_):
                    # ports reversed so that the display faces the flow-meter walkway (-Y) on a line flowing -X
                    return self.fit("emfm_r", dn_, "EN", NEW + rf"\INSTRUMENTS\FLOW METERS\FLOW METERS -EN STD\EMFM PTFE-L\EMFM-DN{dn_}-EN-PN10(PTFE-L).par",
                                    ports=[dict(c=(0.098, 0.0, 0.0), n=(1.0, 0.0, 0.0), r=OD[dn_] / 2), dict(c=(-0.098, 0.0, 0.0), n=(-1.0, 0.0, 0.0), r=OD[dn_] / 2)],
                                    up=(0.0, 0.0, 1.0), required=False)

                def pbfv(dn_, half):
                    return self.fit("pbfv", dn_, "PN16", NEW + rf"\VALVES\PBFV\SS316\PN 16\PBFV_DN{dn_}_CI_SS316_ASME_PN16.par",
                                    ports=[dict(c=(0.0, 0.0, -half), n=(0.0, 0.0, -1.0), r=OD[dn_] / 2), dict(c=(0.0, 0.0, half), n=(0.0, 0.0, 1.0), r=OD[dn_] / 2)],
                                    up=(0.0, 1.0, 0.0), required=False)
                pi6 = self.gauge(6)                                   # permeate: pressure gauge only (user)
                # WTT-0871 vessel sampling set PV_SAMPLING_DN8.asm (collar RO-SC01 threaded into the permeate port, DN8 ball valve,
                # NPT x BW elbow): mount = collar thread face, local (0, 0, 0.045) facing +Z. The WTT-0675 PERMEATE_SAMPLE_ASM.asm is
                # an empty shell (0 occurrences) - it drew a placeholder triad on every vessel (05-11-2026).
                sample = self.fit("sample", 8, "0871", [r"PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\WTT-0871-RO& RRO\PV_SAMPLING_DN8.asm"],
                                  ports=[dict(c=(0.0, 0.0, 0.045), n=(0.0, 0.0, 1.0), r=0.015)], required=False)
                if sample is None:
                    self.todo.append("SBV sampling valves: WTT-0871 PV_SAMPLING_DN8.asm not reachable - sampling valves left out")
                tags_pid = {order[0]: ("KGV-301", None), order[1]: ("KGV-302", "FT-303")}
                if n_s > 2:
                    tags_pid[order[2]] = ("GV-301", "FT-304")
                if n_s > 3:
                    tags_pid[order[3]] = (None, "FT-305")
                x_valve_col = 1.95 if ps > 0 else -1.05               # one valve column (user 06-11-2026: meters left of the middle post, right bay free for the panels)
                x_valve = {s_: x_valve_col for s_ in order[:3]}
                x_em_col = 1.25 if ps > 0 else -0.45                  # one EMFM column west of the front post at x 0 (sets -0.62..-0.28)
                x_meter = {s_: x_em_col for s_ in order[1:]}
                def gaps_of(s2):
                    cs = sorted({v["y"] for v in by_stage[s2]})
                    out = {}
                    for yc in cs:
                        cand = [round(yc - hp, 3), round(yc + hp, 3)]
                        cand = [g for g in cand if g not in post_lines] or cand
                        shared = [g for g in cand if any(abs(g - round(yo + hp, 3)) < 1e-6 or abs(g - round(yo - hp, 3)) < 1e-6 for yo in cs if yo != yc)]
                        out[yc] = shared[0] if shared else cand[0]
                    return out
                gaps_all = {s2: gaps_of(s2) for s2 in order}
                x_col0 = x_col
                for s_ in order:
                    x_col = x_line.get(s_, x_col0)                       # this stage's collector column (feed-side: two columns)
                    vs = by_stage[s_]
                    dn_s = _dn(self.stage(s_).get("perm_dn"), 50)
                    dn_col = min(dn_s, 65)                            # provisional; set from the gap clearance below
                    x_s, z_k = xs[s_], lane_z[s_]
                    tag_h = f"PERMEATE S{s_}"
                    x_hdr = x_h1 if s_ in h1 else x_h2
                    cols_s = sorted({v["y"] for v in vs})
                    gaps = {}
                    for yc in cols_s:
                        cand = [round(yc - hp, 3), round(yc + hp, 3)]
                        cand = [g for g in cand if g not in post_lines] or cand
                        shared = [g for g in cand if any(abs(g - round(yo + hp, 3)) < 1e-6 or abs(g - round(yo - hp, 3)) < 1e-6 for yo in cols_s if yo != yc)]
                        gaps[yc] = shared[0] if shared else cand[0]
                    # two stages in one column gap: collectors side by side in the gap (+-45 mm), hoses in their own plane
                    off = {}
                    for g in set(gaps.values()):
                        sharing = [s2 for s2 in order if s2 != s_ and g in set(gaps_all[s2].values())]
                        off[g] = (-0.030 if s_ < min(sharing) else 0.030) if sharing else 0.0    # two small collectors side by side in a 117 mm gap (06-11-2026: 45 fouled the bells)
                    g_max = max(g + off[g] for g in gaps.values())
                    # user 06-11-2026: collector = P&ID line size (no DN65 cap) when it clears the bells by >= 8 mm each side; then
                    # the first collector turns into the header with ONE elbow (no stub, no end cap, no reducer). Shared gaps keep DN65.
                    if any(abs(o_) > 1e-9 for o_ in off.values()):
                        dn_col = min(dn_s, 65)
                    else:
                        clear_ = 2 * hp - 2 * max(v["bell"] for v in vs)
                        dn_col = max([d_ for d_ in OD if d_ <= dn_s and OD[d_] + 0.016 <= clear_] or [min(dn_s, 65)])
                    self.notes.append(f"{tag_h}: collector DN{dn_col} (line DN{dn_s}, gap clear {1000 * (2 * hp - 2 * max(v['bell'] for v in vs)):.0f} mm)")

                    def lane(s_=s_, dn_s=dn_s, x_s=x_s, z_k=z_k, tag_h=tag_h, x_hdr=x_hdr, g_max=g_max, zh_k=zh_stage[s_]):
                        y_ = y_p
                        tail = [(x_col, y_, zh_k)] + ([(x_s, y_, zh_k)] if abs(x_s - x_col) > 1e-6 else []) + [(x_s, y_, z_k), (x_s - ps * 0.25, y_, z_k)]
                        fc = getattr(self, "_first_coll", {}).get(s_)
                        if fc:
                            pts_c0, inl0 = fc
                            self.run(dn_s, [pts_c0[0], (x_col, g_max, zh_k)] + tail, tag_h, inline=inl0, start=self.endcap(dn_s))
                        else:
                            self.run(dn_s, [(x_col, g_max + dn_col_r(dn_s) + 0.05 + 0.065 + 0.01, zh_k)] + tail, tag_h, start=self.endcap(dn_s))
                        cur = (x_s - ps * 0.25, y_, z_k)
                        dn_cur = dn_s
                        v_tag, m_tag = tags_pid.get(s_, (None, None))

                        def to_x(x_t):
                            nonlocal cur
                            if ps * (cur[0] - x_t) > 0.004:
                                self.pipe(dn_cur, cur, (x_t, y_, z_k), f"{tag_h} PIPE")
                                cur = (x_t, y_, z_k)

                        def red(dn_to, label):
                            nonlocal cur, dn_cur
                            if dn_to != dn_cur:
                                cur = self.place_adapt(dn_cur, dn_to, cur, D_f, f"{tag_h} {label}")
                                dn_cur = dn_to
                        # PI (P&ID PI 0-6 bar on BV DN15), facing the flow-meter walkway
                        if pi6 is not None:
                            x_pi = (min(xs.values()) - 0.33) if ps > 0 else (max(xs.values()) + 0.33)   # one gauge column (user 05-11-2026)
                            p_pi = (x_pi, y_, z_k)
                            if ps < 0:
                                self.router.place_terminal(pi6, v_add(p_pi, (0.0, -OD[dn_s] / 2, 0.0)), v_neg(Y), f"PI {tag_h}")   # gauge toward the walkway (lanes 333 apart)
                            else:
                                self.router.place_terminal(pi6, v_add(p_pi, (0.0, 0.0, OD[dn_s] / 2)), Z, f"PI {tag_h}")
                        # control valve before the flow meter (P&ID), flanged
                        C_OFF = {("kgv", 100): 0.105, ("kgv", 80): 0.092, ("gv", 32): 0.037}   # inlet -> centre (measured)
                        if v_tag and v_tag.startswith("KGV") and (kgv is not None or kgv80 is not None):
                            to_x(x_valve[s_] + ps * C_OFF[("kgv", 80 if (dn_s == 80 and kgv80 is not None) else 100)])
                            if dn_s == 80 and kgv80 is not None:
                                cur = self.flanged_inline(kgv80, 80, cur, D_f, f"{v_tag} {tag_h} DN80", up=v_neg(Y))   # TECOFI DN80, as P&ID
                            else:
                                red(100, "EXPANSION")
                                cur = self.flanged_inline(kgv, 100, cur, D_f, f"{v_tag} {tag_h}", up=v_neg(Y))    # stem to the walkway
                                red(dn_s, "REDUCTION")
                        elif v_tag and gv32 is not None:
                            to_x(x_valve[s_] + ps * (C_OFF[("gv", 32)] + (self.adapt_len(dn_s, 32) if dn_s != 32 else 0.0)))
                            red(32, "REDUCER")
                            cur = self.router.place_inline(gv32, cur, D_f, f"{v_tag} {tag_h}", up=v_neg(Y))   # stem to the front, as the KGVs
                            red(dn_s, "REDUCER")
                        if m_tag:
                            dn_m = 50 if dn_s == 80 else dn_s                                 # P&ID: EMFM-303 DN50 on the DN80 line
                            em = emfm_r(dn_m) if ps > 0 else self.emfm(dn_m)   # display to the walkway (-Y): reversed ports on a -X line, normal on a +X line (user 06-11-2026)
                            if em is not None:
                                e_off = 0.165 if dn_m == 50 else 0.152                  # inlet -> centre (measured): one EMFM column
                                if dn_m != dn_s:
                                    to_x(x_meter[s_] + ps * (e_off + 5 * dn_m / 1000.0 + self.adapt_len(dn_s, dn_m)))
                                    red(dn_m, "REDUCER")
                                    to_x(x_meter[s_] + ps * e_off)                 # 5D straight before the meter
                                else:
                                    to_x(x_meter[s_] + ps * e_off)
                                cur = self.flanged_inline(em, dn_m, cur, D_f, f"EMFM {m_tag} {tag_h} DN{dn_m}", up=(v_neg(Y) if (ps < 0 and s_ == lane_order[0]) else Z))   # top lane: housing to the walkway, under the U main
                                if dn_m != dn_s:
                                    to_x(cur[0] - ps * 3 * dn_m / 1000.0)          # 3D straight after the meter
                                red(dn_s, "REDUCER")
                        # SBV sampling (DN8) near the header, on top
                        p_sb = (x_hdr + ps * 0.30, y_, z_k)               # 300 upstream of the header: clear of the 3PBV-307 set on the H2 downcomer
                        to_x(p_sb[0] + ps * 0.05)
                        if sample is not None:
                            self.router.place_terminal(sample, v_add(p_sb, (0.0, 0.0, OD[dn_s] / 2)), Z, f"SBV SAMPLING {tag_h}")
                        r_h = OD[self.dn_line("common_permeate", 125) if s_ in h1 else 50] / 2
                        self.pipe(dn_cur, cur, (x_hdr + ps * self.pen_cut(r_h, OD[dn_cur] / 2), y_, z_k), f"{tag_h} PIPE")   # profile cut + 5 mm
                        self._branches = getattr(self, "_branches", []) + [(tag_h, (x_hdr, y_, z_k), OD[dn_cur] / 2, r_h)]
                        self.paths.append((tag_h + " LANE", [(x_s, y_, z_k), (x_hdr, y_, z_k)]))
                    for g in sorted(set(gaps.values())):                      # collectors first: the lane run starts with the merged first collector
                        rows = sorted([v for v in vs if gaps[v["y"]] == g], key=lambda v: v["z"])
                        z_top_c = (rows[0]["z"] - 0.10) if s_ in top_hdr else (rows[-1]["z"] + 0.10)   # top-header stage: cap below the lowest collar, rise into the header
                        gy = g + off[g]
                        pts_c = [(x_col, gy, z_top_c), (x_col, gy, zh_stage[s_])]
                        inl = {0: []}
                        hoses = []
                        for v in rows:
                            side_y = 1.0 if v["y"] > g else -1.0
                            zh_v = v["z"] + 0.04 * side_y
                            if collar is not None:
                                inl[0].append((abs(zh_v - z_top_c), ("terminal", collar, (ps, 0.0, 0.0)), f"PERMEATE S{s_} HOSE COLLAR C{v['col']+1}R{v['row']+1}"))
                            p_boss = (ps * (v["L"] / 2 - se_vessel.BOSS_FACE_IN - 0.023), v["y"], v["z"])   # thread tip; hex shoulder (23 mm) seated on the boss face, thread in the 1" NPT port (user 06-11-2026)
                            if hc is not None:
                                a_ = hc.ports[0]
                                Rh = sp.rotation_from_pairs(a_["n"], (1.0, 0.0, 0.0), (-ps, 0.0, 0.0), v_neg(Z))   # thread into the vessel
                                self.router.put(hc.path, Rh, v_sub(p_boss, sp.apply(Rh, a_["c"])), f"PERMEATE S{s_} HOSE CONNECTOR C{v['col']+1}R{v['row']+1}", "HC male DN25 NPT (WTT-0765)")
                                p_barb = v_add(p_boss, (ps * 0.037, 0.0, 0.0))   # hose start on the straight barb axis, 2 mm past the hex (barb tip at +0.075)
                            else:
                                p_barb = v_add(p_boss, (ps * 0.04, 0.0, 0.0))
                            hoses.append((p_barb, (p_barb[0], gy, zh_v), (x_col + ps * (OD[dn_col] / 2 + (0.08 if collar is not None else 0.0)), gy, zh_v)))
                        tag_c = f"PERMEATE S{s_} COLLECTOR G{g:.2f}"
                        if dn_s == dn_col and abs(gy - g_max) < 1e-9:
                            self._first_coll = getattr(self, "_first_coll", {}); self._first_coll[s_] = (pts_c, inl)
                        else:
                            pts_n = list(pts_c)
                            r_hd = OD[dn_s] / 2
                            pts_n[-1] = (x_col, gy, zh_stage[s_] + (-1.0 if s_ in top_hdr else 1.0) * self.pen_cut(r_hd, OD[dn_col] / 2))
                            self._branches = getattr(self, "_branches", []) + [(tag_c, (x_col, gy, zh_stage[s_]), OD[dn_col] / 2, r_hd)]
                            self.step(f"stage {s_} permeate collector gap {g:.2f}", lambda pts_n=pts_n, dn_col=dn_col, tag_c=tag_c, inl=inl: (
                                self.run(dn_col, pts_n, tag_c, inline=inl, start=self.endcap(dn_col))))
                        hdoc = self.group_doc(group_of(f"PERMEATE S{s_} HOSE"))
                        for hi_, (p_barb, p_turn, p_col) in enumerate(hoses):
                            self._hose_specs = getattr(self, "_hose_specs", []) + [(s_, g, hi_, p_barb, p_turn, p_col, hdoc)]
                        for hi_, (p_barb, p_turn, p_col) in enumerate([]):
                            # head barb -> out and down -> into the gap -> collar: smooth spline, SS braided hose part
                            # user sketch: off the barb straight (barb axis -Z), loop out past the vessel head, back into the
                            # collar along its axis
                            pts_h = [p_barb, (p_barb[0], p_barb[1], p_barb[2] - 0.05), (p_barb[0] + 0.10, (p_barb[1] + p_turn[1]) / 2, p_barb[2] - 0.10),
                                     (p_col[0] + 0.18, p_turn[1], p_turn[2]), (p_col[0] + 0.05, p_turn[1], p_turn[2]), p_col]
                            hose_fn = os.path.join(self.parts, f"PERMEATE_HOSE_S{s_}_G{int(round(g*1000))}_{hi_+1}.par")
                            try:
                                if os.path.exists(hose_fn):
                                    os.remove(hose_fn)
                                ok_ = False
                                for tdoc in (hdoc, self.top):
                                    skh = tdoc.Sketches3D.Add()
                                    bs = skh.BSplineCurves3D.AddByPoints(len(pts_h), [c for q in pts_h for c in q], False)
                                    for mat in ("Rubber", "Stainless Steel"):
                                        try:
                                            tdoc.Occurrences.AddTube([bs], hose_fn, se.TEMPLATES["part"], True, mat, 0.040, 0.034, 0.0, 0.004,
                                                                     0.0, 0.0, False, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
                                            ok_ = True
                                            break
                                        except Exception:
                                            continue
                                    if ok_:
                                        break
                                    try:
                                        skh.Delete()
                                    except Exception:
                                        pass
                                try:
                                    skh.Name = f"HOSE PATH S{s_} {hi_+1}"
                                except Exception:
                                    pass
                                if not ok_:
                                    raise RuntimeError("AddTube refused")
                                self.n_hoses = getattr(self, "n_hoses", 0) + 1
                            except Exception as ex:
                                self.errors.append(f"permeate hose S{s_}: {str(ex)[:60]} (straight hose placeholder used)")
                                self.todo.append(f"HOSE FAILED: permeate hose S{s_} gap {g:.2f} #{hi_+1} - AddTube refused, straight placeholder")
                                self.pipe(25, p_barb, p_turn, f"PERMEATE S{s_} HOSE", "flexible hose DN25 (head to gap)")
                                self.pipe(25, p_turn, p_col, f"PERMEATE S{s_} HOSE", "flexible hose DN25 (along the gap to the collar)")
                    self.step(f"stage {s_} permeate line (P&ID)", lane)   # after the collector loop (06-11-2026: the first collector + collars were lost when the lane ran first)
                    self.notes.append(f"stage {s_} permeate (P&ID): DN{dn_s}, collectors DN{dn_col} on x {x_col:.2f}, riser x {x_s:.2f}, bottom header z {zh_stage[s_]:.2f}, lane z {z_k:.2f} -> header {'H1' if s_ in h1 else 'H2'}")
                x_col = x_col0

                def build_hoses():
                    """User 05-11-2026: the hoses must look the same - one total length for every hose (the longest at the minimum
                    bend, 175 mm straight out of the port in X, 200 mm across Y), the nearer collars get a bigger loop."""
                    specs = getattr(self, "_hose_specs", [])
                    if not specs:
                        return

                    def pts_for(sp_, out):
                        s_, g, hi_, pb, pt, pc, hd = sp_
                        yb, zb = pb[1], pb[2]
                        dy, dz = pt[1] - yb, pc[2] - zb
                        sg = 1.0 if pb[0] > 0 else -1.0                      # outward = away from the vessel head
                        x_out = pb[0] + sg * max(out, abs(pb[0] - pc[0]) + 0.20)   # loop goes at least 200 past the collar line
                        return [pb, (pb[0] + sg * 0.06, yb, zb), (x_out, yb + 0.30 * dy, zb + 0.3 * dz), (x_out, yb + 0.80 * dy, zb + 0.8 * dz),
                                (pc[0] + sg * 0.25, pt[1], pc[2]), (pc[0] + sg * 0.07, pt[1], pc[2]), pc]

                    def plen(pts_):
                        return sum(v_len(v_sub(pts_[i + 1], pts_[i])) for i in range(len(pts_) - 1))
                    target = max(plen(pts_for(sp_, 0.175)) for sp_ in specs)
                    L_all = []
                    for sp_ in specs:
                        lo, hi = 0.175, 0.90
                        for _ in range(30):
                            mid = (lo + hi) / 2
                            if plen(pts_for(sp_, mid)) < target:
                                lo = mid
                            else:
                                hi = mid
                        s_, g, hi_, pb, pt, pc, hdoc = sp_
                        pts_h = pts_for(sp_, hi)
                        L_all.append(plen(pts_h))
                        self._hose_pts = getattr(self, "_hose_pts", []) + [(s_, [tuple(q) for q in pts_h])]
                        hose_fn = os.path.join(self.parts, f"PERMEATE_HOSE_S{s_}_G{int(round(g*1000))}_{hi_+1}.par")
                        try:
                            if os.path.exists(hose_fn):
                                os.remove(hose_fn)
                            ok_ = False
                            for tdoc in (hdoc, self.top):
                                skh = tdoc.Sketches3D.Add()
                                bs = skh.BSplineCurves3D.AddByPoints(len(pts_h), [c for q in pts_h for c in q], False)
                                for mat in ("Rubber", "Stainless Steel"):
                                    try:
                                        tdoc.Occurrences.AddTube([bs], hose_fn, se.TEMPLATES["part"], True, mat, 0.040, 0.034, 0.0, 0.004,
                                                                 0.0, 0.0, False, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
                                        ok_ = True
                                        break
                                    except Exception:
                                        continue
                                if ok_:
                                    break
                                try:
                                    skh.Delete()
                                except Exception:
                                    pass
                            try:
                                skh.Name = f"HOSE PATH S{s_} {hi_+1}"
                            except Exception:
                                pass
                            if not ok_:
                                raise RuntimeError("AddTube refused")
                            self.n_hoses = getattr(self, "n_hoses", 0) + 1
                        except Exception as ex:
                            self.errors.append(f"permeate hose S{s_}: {str(ex)[:60]} (straight hose placeholder used)")
                            self.todo.append(f"HOSE FAILED: permeate hose S{s_} gap {g:.2f} #{hi_+1} - AddTube refused, straight placeholder")
                            self.pipe(25, pb, pt, f"PERMEATE S{s_} HOSE", "flexible hose DN25 (head to gap)")
                            self.pipe(25, pt, pc, f"PERMEATE S{s_} HOSE", "flexible hose DN25 (along the gap to the collar)")
                    self.notes.append(f"permeate hoses: {len(specs)} equal-length hoses ({min(L_all):.3f}..{max(L_all):.3f} m between control points), "
                                      "175 mm straight out of the port in X, 200 mm across Y")
                self.forced("16-00", lambda: self.step("permeate hoses (equal length)", build_hoses))

                def headers():
                    """P&ID REV01 + user 05-11-2026: H1 DN125 (S1+S2) gooseneck -> downcomer -> main in the low front corridor
                    (y 0.15, z 0.55) -> PBFV-304 -> H2 (S3+S4, via 3PBV-307, DN20 branch to CIP-02) joins -> CIP-01 DN50 branch
                    (PBFV-305) -> EMFM-302 (5D / 3D) + SBV-330 -> flange on the REJECT-end face. CIP-01 / CIP-02 run beside the
                    main (y 0.30). PBV-301 air relief on the gooseneck top."""
                    dn1 = self.dn_line("common_permeate", 125)
                    ce1, ce5 = self.elbow_ce(dn1), self.elbow_ce(50)
                    y_c, y_a, z_m = (0.15, 0.30, 0.80) if ps > 0 else (y_p, y_p, 1.87)   # feed-side layout (user 06-11-2026): main on the TOP band (top 1.97, under the station cross members at 2.02) straight off the H1 riser
                    y_a2 = 0.235
                    z_a1, z_a2 = (0.30, 0.62) if ps > 0 else (1.50, 0.62)   # feed-side layout: CIP-01 drops 0.4 off the top-band main and runs high (z 1.50) to the reject-end face
                    r_h1 = max(OD[_dn(self.stage(s_).get("perm_dn"), 50)] for s_ in h1) / 2
                    z1b = min(lane_z[s_] for s_ in h1) - 0.10
                    z1t = max(lane_z[s_] for s_ in h1) + ce1 + r_h1 + 0.05
                    xd1 = x_h1                                       # downcomer directly over the main (3 elbows)
                    xf_m, xf_1, xf_2 = (x_bl, x_bl + 0.24, x_bl + 0.12) if ps > 0 else (x_bl + 0.30, x_bl + 0.30, x_bl + 0.30)   # feed-side (user 06-11-2026): every battery-limit face at the same distance from the frame
                    x_u, y_u, z_e, y_e = -1.80, 0.20, 1.00, -0.15     # feed-side U: drop in the free bay in front of the lanes, out of the front face (flange facing the walkway)
                    bf = pbfv(dn1, 0.028)
                    em = self.emfm(dn1) if ps > 0 else emfm_r(dn1)     # display to the walkway: normal ports on a +X main, reversed on the -X (U) main
                    fl = []
                    seg_m = 3 if ps > 0 else 0                           # index of the main segment in p1
                    if bf:
                        fl.append((seg_m, 0.55, bf, "PBFV-304 PERMEATE HEADER H1") if ps > 0 else (seg_m, 0.50, bf, "PBFV-304 PERMEATE HEADER H1", v_neg(Y)))   # U main: x 0.50 between the H1 riser (0.70) and the H2 join (0.30), as the P&ID; actuator to the walkway
                    if em:
                        fl.append((seg_m, 1.75 if ps > 0 else 2.00, em, f"EMFM-302 COMMON PERMEATE DN{dn1}", Z if ps > 0 else v_neg(Y)))   # U main: x -1.00 (5D after PBFV-304), display housing to the walkway (envelope 2.10)
                    if ps > 0:
                        p1 = [(x_h1, y_p, z1b), (x_h1, y_p, z1t), (x_h1, y_c, z1t), (x_h1, y_c, z_m), (xf_m, y_c, z_m)]
                    else:
                        # U (user 06-11-2026): main from an end cap east of the H1 riser, west along the top band, -Y into the free bay,
                        # down to z 1.0, out of the front face: 3 elbows; the H1 riser penetrates the main from below
                        p1 = [(x_h1 + 0.30, y_p, z_m), (x_u, y_p, z_m), (x_u, y_u, z_m), (x_u, y_u, z_e), (x_u, y_e, z_e)]
                        self.run(dn1, [(x_h1, y_p, z1b), (x_h1, y_p, z_m - self.pen_cut(OD[dn1] / 2, OD[dn1] / 2))], "PERMEATE HEADER H1 RISER", start=self.endcap(dn1))
                        self._branches = getattr(self, "_branches", []) + [("PERMEATE HEADER H1 RISER", (x_h1, y_p, z_m), OD[dn1] / 2, OD[dn1] / 2)]
                    d_out1 = X if ps > 0 else v_neg(Y)
                    self.run_x(dn1, p1, "PERMEATE HEADER H1", start=self.endcap(dn1), flanged=fl or None)
                    face, t_fl = self.flange_in(dn1, p1[-1], d_out1, "PERMEATE OUTLET TO RO PERMEATE TANK")
                    self.bolts(dn1, face, d_out1, t_fl, "PERMEATE OUTLET TO RO PERMEATE TANK")
                    self.todo.append(f"permeate DN{dn1} to the RO permeate tank: flange facing {'+X (reject end)' if ps > 0 else '-Y (front face, walkway side)'} at ({face[0]:.2f}, {face[1]:.2f}, {face[2]:.2f})")
                    self.paths.append(("PERMEATE HEADER H1", p1))
                    # PBV-301 air relief: gooseneck top, front (walkway) side, clear of the elbows
                    bv15 = self.fit("bv3p", 15, "BW", NEW + r"\VALVES\BV\SS316\3 PIECE BALL VALVE\3P BV BUTT WELD\BV_3P_DN15_SS316_BW.par", required=False)
                    if bv15 is not None and len(bv15.ports) >= 2:
                        p_a = (x_h1, y_p - OD[dn1] / 2, z1t - 0.14) if ps > 0 else (x_u + 0.35, y_p - OD[dn1] / 2, z_m)   # high point (U: just before the -Y turn), toward the walkway
                        self.pipe(15, p_a, v_add(p_a, (0.0, -0.04, 0.0)), "PBV-301 AIR RELIEF TAPPING DN15")
                        self.router.place_inline(bv15, v_add(p_a, (0.0, -0.04, 0.0)), v_neg(Y), "PBV-301 AIR RELIEF DN15", up=Z)
                    else:
                        self.todo.append("PBV-301 air relief DN15 (to trench): library BV DN15 missing, add by hand")
                    if sample is not None:                                 # SBV-330 after EMFM-302, before the panel bay (x < 1.2)
                        if ps > 0:
                            self.router.place_terminal(sample, (x_h1 + 2.75, y_c, z_m + OD[dn1] / 2), Z, "SBV-330 COMMON PERMEATE SAMPLING")
                        else:
                            self.router.place_terminal(sample, (x_u - OD[dn1] / 2, y_u, z_e + 0.45), v_neg(X), "SBV-330 COMMON PERMEATE SAMPLING")   # on the drop in the free bay
                    # CIP tank-01 permeate DN50 (PBFV-305): off the main between the H2 join and EMFM-302, plane y 0.30
                    bf5 = pbfv(50, 0.0215)
                    x_b1 = (xd1 + 0.90) if ps > 0 else (x_h1 + 0.20)   # CIP-01 branch: U main -> on the east stub beyond the H1 riser
                    if abs(y_a - y_c) < 1e-6:                            # CIP-01 line straight under the main: drop from the main bottom, valve on the low run
                        pb = [(x_b1, y_c, z_m - self.pen_cut(OD[dn1] / 2, OD[50] / 2)), (x_b1, y_a, z_a1), (xf_1, y_a, z_a1)]
                    else:
                        pb = [(x_b1, y_c + self.pen_cut(OD[dn1] / 2, OD[50] / 2) + 0.0, z_m), (x_b1, y_a, z_m), (x_b1, y_a, z_a1), (xf_1, y_a, z_a1)]
                        pb[0] = (x_b1, y_c + OD[dn1] / 2 - 0.0, z_m)
                    self._branches = getattr(self, "_branches", []) + [("PERMEATE HEADER H1 CIP BRANCH", (x_b1, y_c, z_m), OD[50] / 2, OD[dn1] / 2)]
                    fl5 = (2, 0.14, bf5, "PBFV-305 PERMEATE HEADER H1 CIP BRANCH", Y) if len(pb) == 4 else \
                          ((1, 0.30, bf5, "PBFV-305 PERMEATE HEADER H1 CIP BRANCH", v_neg(Y)) if ps < 0 else (0, 0.60, bf5, "PBFV-305 PERMEATE HEADER H1 CIP BRANCH", v_neg(Y)))   # feed-side: on the high run, actuator to the walkway
                    self.run_x(50, pb, "PERMEATE HEADER H1 CIP BRANCH", flanged=[fl5] if bf5 else None)   # upright on the drop, actuator to the walkway
                    face, t_fl = self.flange_in(50, pb[-1], X, "PERMEATE HEADER H1 CIP OUTLET")
                    self.bolts(50, face, X, t_fl, "PERMEATE HEADER H1 CIP OUTLET")
                    self.todo.append(f"permeate to CIP tank-01 DN50: flange facing +X (reject end) at ({face[0]:.2f}, {face[1]:.2f}, {face[2]:.2f})")
                    if not h2:
                        return
                    dn2 = 50
                    z2b = min(lane_z[s_] for s_ in h2) - 0.12
                    z2t = min(1.28, max(lane_z[s_] for s_ in h2) + ce5 + max(OD[_dn(self.stage(s_).get("perm_dn"), 50)] for s_ in h2) / 2 + 0.05)
                    xd2 = x_h2 - ps * (2 * ce5 + 0.01)               # H2 downcomer on the downstream side of its header
                    z_j = z_m + (0.11 if ps > 0 else 0.25)           # Y-leg of the H2 downcomer: room for the elbow above the main
                    if ps > 0:
                        p2 = [(x_h2, y_p, z2b), (x_h2, y_p, z2t), (xd2, y_p, z2t), (xd2, y_p, z_j), (xd2, y_c, z_j),
                              (xd2, y_c, z_m + self.pen_cut(OD[dn1] / 2, OD[dn2] / 2))]
                    else:
                        xd2 = x_h2
                        p2 = [(x_h2, y_p, z2b), (x_h2, y_p, z_m - self.pen_cut(OD[dn1] / 2, OD[dn2] / 2))]   # straight up into the U main (no elbow)
                    self._branch_dn = getattr(self, "_branch_dn", {}); self._branch_dn["3PBV-307 PERMEATE HEADER H2"] = 20
                    cip7 = [(2 if ps > 0 else 0, 0.06, pv(dn2), v_neg(Y), lambda p: [(p[0], y_a2, p[2]), (p[0], y_a2, z_a2), (xf_2, y_a2, z_a2)], None, "3PBV-307 PERMEATE HEADER H2")]
                    self.run_x(dn2, p2, "PERMEATE HEADER H2", start=self.endcap(dn2), cip=cip7)
                    self._branches = getattr(self, "_branches", []) + [("PERMEATE HEADER H2", (xd2, y_c, z_m), OD[dn2] / 2, OD[dn1] / 2)]
                    e7 = self.cip_ends.get("3PBV-307 PERMEATE HEADER H2")
                    if e7:
                        face, t_fl = self.flange_in(20, e7, X, "PERMEATE HEADER H2 CIP OUTLET")
                        self.bolts(20, face, X, t_fl, "PERMEATE HEADER H2 CIP OUTLET")
                        self.todo.append(f"permeate to CIP tank-02 DN20 (P&ID): flange facing +X (reject end) at ({face[0]:.2f}, {face[1]:.2f}, {face[2]:.2f})")
                    self.paths.append(("PERMEATE HEADER H2", p2))
                    self.notes.append("permeate as P&ID REV01 on the REJECT-end face: H1 gooseneck -> main (y 0.15, z 0.55) with PBFV-304, H2 joins via 3PBV-307, "
                                      f"CIP-01 DN50 (PBFV-305) and CIP-02 DN20 beside it (y 0.30), EMFM-302 DN{dn1}, flanges at x {xf_m:.2f} / {xf_2:.2f} / {xf_1:.2f}")
                self.forced("16-00", lambda: self.step("permeate headers H1 / H2 (P&ID)", headers))

                def stack_supports():
                    """The stacked bottom headers (x 3.0, z 0.05-0.37) are carried by a bracket per frame post line: 30x30x3 arm out of the
                    end-station post at z 0.19 and a vertical 30x30x3 bracket in front of the stack; the library clamps go on the bracket."""
                    sq30 = (FSEC("30x30x3"), (0.03, 0.03, 0.003))
                    x_end_ = ps * (max(abs(x_) for x_ in x_posts) + 0.04)
                    x_br = x_col - ps * 0.125           # upright clear of the shipping-split Victaulic housing on the headers (DN80 coupling R 0.101; clash 06-11-2026)
                    if ps < 0:
                        # two columns (B on the line, A 310 outboard): arm at leg level (z 0.12, under the lower headers at 0.21 / 0.27),
                        # uprights at -2.925 (column B) and between the columns at -3.21, both up to the band top 0.40
                        x_br2 = x_col + ps * 0.155
                        for yb_ in (0.55, 1.75, 1.83):
                            a_arm, b_arm = (x_end_, yb_, 0.12), (x_br2 - ps * 0.015, yb_, 0.12)
                            lines_ = [(a_arm, b_arm), ((x_br, yb_, 0.135), (x_br, yb_, 0.40)), ((x_br2, yb_, 0.135), (x_br2, yb_, 0.40))]
                            self.frames(sq30[0], sq30[1], lines_, "PERMEATE STACK BRACKET 30x30x3")
                            self.rec(a_arm, b_arm, 0.021, "PERM STACK ARM", kind="frame")
                            self.rec((x_br, yb_, 0.135), (x_br, yb_, 0.40), 0.021, "PERM STACK BRACKET H15", kind="frame")
                            self.rec((x_br2, yb_, 0.135), (x_br2, yb_, 0.40), 0.021, "PERM STACK BRACKET H15", kind="frame")
                        self.notes.append("permeate bottom headers in two columns on the base-rail band (z 0.21..0.39): brackets = 30x30x3 arm at leg level + two uprights per post line")
                        return
                    for yb_ in (0.55, 1.75, 1.83):
                        a_arm, b_arm = (x_end_, yb_, 0.19), (x_br - ps * 0.015, yb_, 0.19)
                        a_br, b_br = (x_br, yb_, 0.02), (x_br, yb_, 0.38)
                        self.frames(sq30[0], sq30[1], [(a_arm, b_arm), (a_br, b_br)], "PERMEATE STACK BRACKET 30x30x3")
                        self.rec(a_arm, b_arm, 0.021, "PERM STACK ARM", kind="frame")
                        self.rec(a_br, b_br, 0.021, "PERM STACK BRACKET H15", kind="frame")
                    self.notes.append("stacked permeate bottom headers carried by 3 brackets (30x30x3 arm + upright) on the end-station post lines y 0.55 / 1.75 / 1.83")
                self.forced("01-02", lambda: self.step("permeate header stack supports", stack_supports))
                # header supports: two 50x50 cross members between the flow-meter zone posts at the feed-end station
                sq50 = (FSEC("50x50x3"), (0.05, 0.05, 0.003))
                xs_st = min(x_posts)
                fz = rack.get("frames") or [y_posts]
                y0f, y1f = fz[0][0], fz[0][1]
                mem = [((xs_st, y0f + 0.04, zz), (xs_st, y1f - 0.04, zz)) for zz in (1.10, 1.55)]
                mem = []                                                  # headers inside the frame now: supported by the lanes / frame
                # sampling valve on every feed-end permeate port
                n_smp = 0
                for v in vessels:
                    if sample is None:
                        break
                    p = (-ps * (v["L"] / 2 - se_vessel.BOSS_FACE_IN - 0.025), v["y"], v["z"])   # collar thread face on the port NOT used by the hose; shoulder (20 mm) on the boss face
                    a_ = sample.ports[0]
                    Rs = sp.rotation_from_pairs(a_["n"], (0.0, 1.0, 0.0), (ps, 0.0, 0.0), Z)   # thread into the vessel
                    self.router.put(sample.path, Rs, v_sub(p, sp.apply(Rs, a_["c"])), f"SAMPLING VALVE SBV C{v['col']+1}R{v['row']+1} PERMEATE S{v['stage']}",
                                    "PERMEATE_SAMPLE (WTT-0675): MTA + DN15 ball valve")
                    n_smp += 1
                self.notes.append(f"{n_smp} permeate sampling valves on the feed-end permeate ports; lane levels " + ", ".join(f"S{s_} {lane_z[s_]:.2f}" for s_ in order))
            if perm_on:
                permeate_pid()
        else:
            # ---------------- per stage: concentrate line -> booster -> next feed
            for i, s in enumerate(stages):
                st = self.stage(s)
                dn_c = _dn(st.get("out_dn"), 80)
                last = i == len(stages) - 1
                nxt = stages[i + 1] if not last else None
                tag = f"STAGE {s} CONC"
                pipt = self.pipt(st.get("feed_pressure_bar", 16))
                fc = faces(s, "conc", "chain")
                fside = faces(s, "conc", "side")
                fdown = faces(s, "conc", "down")
                fs = fc or fside or fdown
                kind = "chain" if fc else ("side" if fside else "down")
                lvl = hdr_level(fs, dn_c)
                cip_items, inl = [], {}
                if kind == "chain":
                    ys = sorted(f[0][1] for f in fs)
                    zc = lvl
                    if last:
                        pts = [(x_conc, ys[-1] + 0.25, zc), (x_conc, ys[0] - 0.25, zc)]
                    elif i == 0:
                        # stage 1: top header over frame 1, on along Y over frame 2's lower top row at the same level, down in the pump
                        # zone (never in a column gap: bells of 262-283 on a 400 pitch leave ~117 mm), along X in its lane plane
                        zl = z_suc[s]
                        pts = [(x_conc, ys[0] - 0.25, zc), (x_conc, y_suc, zc), (x_conc, y_suc, zl), (pump_x[nxt] + 0.6, y_suc, zl)]
                        if not feed_only:
                            cip_items.append((1, 0.40, self.pbv3(dn_c), X, (y_cipr, z_cipr), x_conc + 0.65, f"3PBV CIP RETURN S{s}"))
                    else:
                        # later chain stages: header over the rack continues to the zone at its own level = its lane
                        zl = zc
                        z_suc[s] = zc
                        pts = [(x_conc, ys[0] - 0.25, zc), (x_conc, y_suc, zc), (pump_x[nxt] + 0.6, y_suc, zc)]
                        if x_tap_r.get(s) is not None and not feed_only:
                            cip_items.append((2, x_conc - x_tap_r[s], self.pbv3(dn_c), v_neg(Y), (y_cipr, z_cipr), None, f"3PBV CIP RETURN S{s}"))
                    inl = {0: [(0.12, ("terminal", pipt, Z), f"PI/PT {tag}")]} if pipt else {}
                elif kind == "side":
                    y_m = lvl
                    zs = sorted(f[0][2] for f in fs)
                    z_hi, z_lo = zs[-1] + 0.10, zs[0] - 0.39
                    zl = z_suc[s]
                    xr = x_riser[s] if x_riser.get(s) is not None else x_conc
                    pts = [(x_conc, y_m, z_hi), (x_conc, y_m, z_lo), (x_conc, y_suc, z_lo), (xr, y_suc, z_lo), (xr, y_suc, zl), (pump_x[nxt] + 0.6, y_suc, zl)]
                    if abs(xr - x_conc) < 0.01:
                        pts = [(x_conc, y_m, z_hi), (x_conc, y_m, z_lo), (x_conc, y_suc, z_lo), (x_conc, y_suc, zl), (pump_x[nxt] + 0.6, y_suc, zl)]
                    if x_tap_r.get(s) is not None and not feed_only:
                        cip_items.append((len(pts) - 2, xr - x_tap_r[s], self.pbv3(dn_c), v_neg(Y), (y_cipr, z_cipr), None, f"3PBV CIP RETURN S{s}"))
                    inl = {1: [(0.10, ("terminal", pipt, X), f"PI/PT {tag}")]} if pipt else {}
                else:
                    ys = sorted(f[0][1] for f in fs)
                    zc = lvl
                    if last:
                        # final reject: header under the bottom vessels (starting at the pump zone so the CIP 3-way valve sits clear of
                        # the vessel stubs), jog inboard of the port plane, down, under the rack to the flow-meter side, then along X
                        # at knee height with the control valves accessible from the flow-meter walkway, out at the feed end
                        y_r, z_r = ys[0] - hp, z_base + 0.04 + 0.08       # over the base rails, under the bottom ladder rails
                        y_fmr = float(zone_fm[1]) + 0.05
                        xr = x_conc - 0.25
                        pts = [(x_conc, y_suc - 0.02, zc), (x_conc, y_r, zc), (xr, y_r, zc), (xr, y_r, z_r), (xr, y_fmr, z_r), (x_feed - 0.75, y_fmr, z_r)]
                    else:
                        zl = z_suc[s]
                        pts = [(x_conc, ys[0] - 0.25, zc), (x_conc, y_suc, zc), (x_conc, y_suc, zl), (pump_x[nxt] + 0.6, y_suc, zl)]
                    inl = {len(pts) - 2: [(0.20, ("terminal", pipt, Z), f"PI/PT {tag}")]} if pipt else {}
                if last:
                    agv = None
                    try:
                        agv = self.agv(dn_c)
                    except Exception:
                        pass
                    if not feed_only:
                        cip_items.append((0, 0.12, self.pbv3(dn_c), X, (y_cipr, z_cipr), x_conc + 0.45, f"3PBV CIP RETURN S{s}"))
                    flanged = [(len(pts) - 2, x_conc + 1.2, agv, "AGV REJECT CONTROL")] if agv is not None else []
                    pbv_r = self.pbv_or_none(dn_c)
                    if pbv_r is not None:
                        inl.setdefault(len(pts) - 2, []).append((x_conc + 0.7, pbv_r, "PBV REJECT ISOLATION"))
                    self.step(f"stage {s} concentrate + final reject", lambda pts=pts, fs=fs, dn_c=dn_c, inl=inl, cip_items=cip_items, flanged=flanged, tag=tag: (
                        self.run_x(dn_c, pts, tag, inline=inl, start=self.endcap(dn_c), cip=cip_items, flanged=flanged), stubs(fs, dn_c, tag)))
                    self.todo.append(f"final reject DN{dn_c}: open end at ({pts[-1][0]:.2f}, {pts[-1][1]:.2f}, {pts[-1][2]:.2f}) to the reject tank")
                    continue
                # --- booster of stage nxt, flanged nozzles, suction drop from the lane
                b = boosters.get(nxt) or {}
                fam = b.get("family") or b.get("model") or "CRN 32"
                pf = self.pump(fam, b.get("flow_m3h"), f"HPP BOOSTER S{nxt}")
                xp = pump_x[nxt]
                pin, pout, nin, nout = self.place_pump(pf, xp, y_pump, -1, b.get("tag", f"HPP-S{nxt}"), f"{b.get('model', fam)} stage {nxt} booster {b.get('flow_m3h', '')} m3/h")
                dn_pump = pf.pump_dn
                lo, hi = pf.info["bbox"]
                h_p = max(hi[1] - lo[1], hi[2] - lo[2])
                self.rec((xp, y_pump, 0.0), (xp, y_pump, z_base + 0.04 + h_p + 0.60), 0.22, f"PUMP S{nxt} + LIFTING SPACE", kind="equipment")
                self.notes.append(f"pump S{nxt} at x {xp:.2f}: {h_p:.2f} m high, 0.6 m clear over the motor for lifting (motor eye bolts), "
                                  f"access from the open side (y > {y_z1:.2f})")
                p_noz = self.flange_set(dn_pump, pin, X, f"HPP S{nxt} SUCTION")
                p_red = v_add(p_noz, v_mul(X, self.adapt_len(dn_c, dn_pump)))
                zl = z_suc[s]
                pts_s = pts + [(xp + 0.6, y_suc, pin[2]), (xp + 0.6, y_pump, pin[2]), p_red]
                self.step(f"stage {s} concentrate -> booster S{nxt}", lambda pts_s=pts_s, fs=fs, dn_c=dn_c, dn_pump=dn_pump, inl=inl, cip_items=cip_items, tag=tag, p_red=p_red, nxt=nxt: (
                    self.run_x(dn_c, pts_s, tag, inline=inl, start=self.endcap(dn_c), cip=cip_items), stubs(fs, dn_c, tag),
                    self.place_adapt(dn_c, dn_pump, p_red, v_neg(X), f"HPP S{nxt} SUCTION")))
                # --- discharge: flanged nozzle -> inner plane riser -> lane -> feed end -> stage nxt feed
                stn = self.stage(nxt)
                dn_f = _dn(stn.get("in_dn"), dn_c)
                p_d = self.flange_set(dn_pump, pout, v_neg(X), f"HPP S{nxt} DISCHARGE")
                p_d2 = self.place_adapt(dn_pump, dn_f, p_d, v_neg(X), f"HPP S{nxt} DISCHARGE")
                zl_d = z_dis[nxt]
                ff = faces(nxt, "feed", "chain")
                ffs = faces(nxt, "feed", "side")
                ffd = faces(nxt, "feed", "down")
                fsf = ff or ffs or ffd
                kf = "chain" if ff else ("side" if ffs else "down")
                lvlf = hdr_level(fsf, dn_f)
                lane = [p_d2, (xp - 0.6, y_pump, pout[2]), (xp - 0.6, y_dis, pout[2]), (xp - 0.6, y_dis, zl_d)]
                if kf == "chain":
                    ys = sorted(f[0][1] for f in fsf)
                    pts_f = lane + [(x_feed, y_dis, zl_d), (x_feed, y_dis, lvlf), (x_feed, ys[-1] + 0.25, lvlf), (x_feed, ys[0] - 0.25, lvlf)]
                elif kf == "side":
                    zs = sorted(f[0][2] for f in fsf)
                    z_lo, z_hi = zs[0] - 0.39, zs[-1] + 0.10
                    # across to the pump plane at the feed end, down there, then along -Y into the manifold bottom
                    pts_f = lane + [(x_feed, y_dis, zl_d), (x_feed, y_pump, zl_d), (x_feed, y_pump, z_lo), (x_feed, lvlf, z_lo), (x_feed, lvlf, z_hi)]
                else:
                    ys = sorted(f[0][1] for f in fsf)
                    # beyond the port plane, down to the bottom header level, back to the port plane, then along -Y
                    pts_f = lane + [(x_feed - 0.25, y_dis, zl_d), (x_feed - 0.25, y_dis, lvlf), (x_feed, y_dis, lvlf),
                                    (x_feed, ys[-1] + 0.25, lvlf), (x_feed, ys[0] - 0.25, lvlf)]
                pipt_f = self.pipt(stn.get("feed_pressure_bar", 16))
                inl_f = {len(pts_f) - 2: [(0.12, ("terminal", pipt_f, Z if kf != "side" else X), f"PI/PT STAGE {nxt} FEED")]} if pipt_f else {}
                cip_f = [] if feed_only else [(3, (xp - 0.6) - x_tap_f[nxt], self.pbv3(dn_f), v_neg(Z), (y_cipf, z_cipf), None, f"3PBV CIP FEED S{nxt}")]
                self.step(f"booster S{nxt} discharge -> stage {nxt} feed", lambda pts_f=pts_f, fsf=fsf, dn_f=dn_f, inl_f=inl_f, cip_f=cip_f, nxt=nxt: (
                    self.run_x(dn_f, pts_f, f"STAGE {nxt} FEED", inline=inl_f, end=self.endcap(dn_f), cip=cip_f), stubs(fsf, dn_f, f"STAGE {nxt} FEED")))

        # ---------------- CIP headers through the recorded branch ends
        def cip_headers():
            e1 = self.cip_ends.get("3PBV CIP FEED S1")
            x_c0 = x_conc + 0.45
            if e1 is not None:
                # under the rack along X, across under the bottom row at x_leg (inside the frame) to the stage-1 tap branch end
                pts = [(x_c0, y_cipf, z_cipf), (e1[0], y_cipf, z_cipf), e1]
            else:
                pts = [(x_c0, y_cipf, z_cipf), (x_feed - 1.0, y_cipf, z_cipf)]
            self.run(dn_cf, pts, "CIP FEED HEADER", end=None if e1 is not None else self.endcap(dn_cf))
            self.todo.append(f"CIP feed DN{dn_cf}: open end at ({x_c0:.2f}, {y_cipf:.2f}, {z_cipf:.2f}) from the CIP pump")
            xs = [p[0] for k, p in self.cip_ends.items() if "RETURN" in k]
            x_r1 = min(xs + [x_feed - 0.45]) - 0.3
            x_r2 = max(xs + [x_conc + 0.45]) + 0.3
            self.run(dn_cr, [(x_r1, y_cipr, z_cipr), (x_r2, y_cipr, z_cipr)], "CIP RETURN HEADER", start=self.endcap(dn_cr))
            self.todo.append(f"CIP return DN{dn_cr}: open end at ({x_r2:.2f}, {y_cipr:.2f}, {z_cipr:.2f}) to the CIP tank (header high along the pump zone, inside the frame width)")
        if not feed_only:
            self.step("CIP headers", cip_headers)

        # ---------------- permeate (0675: collectors in the column gaps at the head plane, flanged EMFM per stage)
        def permeate():
            """WTT-0765 style: hose connector in every concentrate-end permeate port (turned down), hose to a collar on a
            vertical collector standing in the column gap at the head plane; the stage header runs along the collector
            plane UNDER the bottom row or OVER the top row (alternating by stage, never across a head) to the flow-meter
            side, rises / drops there to its own level (evenly spaced over the frame height), runs along X with the
            flanged flow meter (meters 1 m apart), and drops into the common permeate collector (penetration)."""
            dn_common = self.dn_line("common_permeate", 125)
            y_c, z_c = y_fm_lane - 0.12, 0.16
            lane_y = y_fm_lane
            x_out = x_feed - 0.75
            x_A = max(v["L"] / 2 for v in vessels) + 0.18                     # collector planes beyond the head bosses
            x_B = x_A + 0.12
            pts_c = [(x_B + 0.05, y_c, z_c), (x_out, y_c, z_c)]
            pipt_p = self.pipt(6)
            inl = {0: [(x_B + 0.05 - (x_out + 0.35), ("terminal", pipt_p, Z), "PI/PT-501 PERMEATE")]} if pipt_p else {}
            self.run(dn_common, pts_c, "PERMEATE COLLECTOR", inline=inl, start=self.endcap(dn_common))
            self.todo.append(f"permeate DN{dn_common}: open end at ({x_out:.2f}, {y_c:.2f}, {z_c:.2f}) to the permeate tank")
            collar = self.collar()
            hc = self.fit("hc", 25, "0765", [r"PRASATH\WTT-0765\hc_male_dn25_permeate_hose_npt.par"],
                          ports=[dict(c=(0.0, 0.0, 0.0), n=(0.0, -1.0, 0.0), r=0.0167), dict(c=(0.018, 0.029, 0.0), n=(1.0, 0.0, 0.0), r=0.0108)], required=False)
            # lane order by the stage's lowest vessel; alternate header side: below, above, below, above ...
            lane_order = sorted(stages, key=lambda s_: (min(v["z"] for v in by_stage[s_]), s_))
            n_c = len(stages)
            z_pitch = H / (n_c + 1)
            n_below = n_above = 0
            for s in stages:
                vs = by_stage[s]
                dn_s = _dn(self.stage(s).get("perm_dn"), 50)
                k = lane_order.index(s)
                below = (k % 2 == 0)
                if below:
                    x_col = x_A if n_below == 0 else x_B
                    zh = 0.30 + 0.12 * n_below
                    n_below += 1
                else:
                    x_col = x_B if n_above == 0 else x_A
                    zh = z_top + 0.149 + 0.17 + 0.12 * n_above
                    n_above += 1
                z_fm = z_pitch * (k + 1)                                      # 0.46 / 0.92 / 1.38 / 1.84 for a 2.3 frame
                cols_s = sorted({v["y"] for v in vs})
                gaps = {}
                for yc in cols_s:
                    cand = [round(yc - hp, 4), round(yc + hp, 4)]
                    shared = [g for g in cand if any(abs(g - round(yo + hp, 4)) < 1e-6 or abs(g - round(yo - hp, 4)) < 1e-6 for yo in cols_s if yo != yc)]
                    gaps[yc] = shared[0] if shared else cand[1]
                for g in sorted(set(gaps.values())):
                    rows = sorted([v for v in vs if gaps[v["y"]] == g], key=lambda v: v["z"])
                    if below:
                        z_lo, z_hi = zh, rows[-1]["z"] + 0.12
                        pts = [(x_col, g, z_lo), (x_col, g, z_hi)]
                        cap = dict(end=self.endcap(dn_s))
                    else:
                        z_lo, z_hi = rows[0]["z"] - 0.12, zh
                        pts = [(x_col, g, z_hi), (x_col, g, z_lo)]
                        cap = dict(end=self.endcap(dn_s))
                    inl2 = {0: []}
                    for v in rows:
                        side = Y if v["y"] > g else v_neg(Y)                     # collar faces the vessel column
                        dist = (v["z"] - z_lo) if below else (z_hi - v["z"])
                        p_collar = None
                        if collar is not None:
                            inl2[0].append((dist, ("terminal", collar, side), f"HOSE COLLAR S{s} C{v['col']+1}R{v['row']+1}"))
                            p_collar = v_add((x_col, g, v["z"]), v_mul(side, OD[dn_s] / 2 + 0.08))
                        p_boss = (v["L"] / 2 - se_vessel.BOSS_FACE_IN - 0.023, v["y"], v["z"])   # thread tip; hex shoulder (23 mm) seated on the boss face, thread in the 1" NPT port (user 06-11-2026)
                        if hc is not None:
                            a = hc.ports[0]
                            R = sp.rotation_from_pairs(a["n"], (1.0, 0.0, 0.0), v_neg(X), v_neg(Z))    # thread into the head, barb down
                            self.router.put(hc.path, R, v_sub(p_boss, sp.apply(R, a["c"])), f"HOSE CONNECTOR S{s} C{v['col']+1}R{v['row']+1}", "HC male DN25 NPT (WTT-0765)")
                            p_barb = v_add(p_boss, (0.037, 0.0, 0.0))     # hose start on the straight barb axis, 2 mm past the hex (barb tip at +0.075)
                        else:
                            p_barb = v_add(p_boss, (0.04, 0.0, 0.0))
                        p_end = p_collar or (x_col - OD[dn_s] / 2 - 0.03, g, v["z"])
                        self.pipe(25, p_barb, p_end, f"PERMEATE HOSE S{s}", "flexible hose DN25 (straight placeholder)")
                    self.run(dn_s, pts, f"PERMEATE COLLECTOR S{s} G{g:.2f}", inline=inl2, **cap)
                g_far = max(gaps.values())
                x_drop = x_out + 0.35 + 0.22 * (n_c - k)
                x_em = 1.5 - 1.0 * k
                pts_h = [(x_col, g_far + 0.12, zh), (x_col, lane_y, zh), (x_col, lane_y, z_fm), (x_drop, lane_y, z_fm), (x_drop, lane_y, z_c), (x_drop, y_c, z_c)]
                em = self.emfm(dn_s)
                flanged = [(3, x_col - x_em, em, f"EMFM FT-50{s} PERMEATE S{s} DN{dn_s}")] if em is not None else []
                self.run_x(dn_s, pts_h, f"PERMEATE S{s}", start=self.endcap(dn_s), flanged=flanged)
                self.notes.append(f"stage {s} permeate: collectors at x {x_col:.2f} in gap(s) {sorted(set(gaps.values()))}, header {'under' if below else 'over'} the rack at z {zh:.2f}, meter level {z_fm:.2f}")
            self.todo.append("permeate hoses are straight DN25 placeholders from the hose connector barb to the collar on the gap collector")
            # sampling valve on every feed-end permeate port (MTA + DN15 ball valve, as 0675 PERMEATE_SAMPLE)
            mta = self.fit("mta", 15, "NPT", [NEW + r"\SS316L\SCH-40\MTA\NPT\MTA_ASME_SS316L_DN15_NPT.par", NEW + r"\SS316L\SCH-40\MTA\BSPT\MTA_ASME_SS316L_DN15.par"], required=False)
            bv15 = self.fit("bv", 15, "2P", [LIB + r"\BALL VALVE\SS316\2 PIECE BALL VALVE\2P BV FEMALE_FEMALE_BSP\BV_2P_DN15_SS316_FXF.par",
                                             LIB + r"\BALL VALVE\SS304\2 PIECE BALL VALVE\2P BV FEMALE_FEMALE_BSP\BV_2P_DN15_SS304_FXF.par"], up=(0.0, 0.0, 1.0), required=False)
            sample = self.fit("sample", 15, "0675", [r"DHIVAKAR\WTT-0675 FILTRATION STEP FILE\PERMEATE_SAMPLE_ASM.asm"],
                              ports=[dict(c=(0.0, 0.0, -0.045), n=(0.0, 0.0, -1.0), r=0.0161)], required=False)
            if sample is None:
                local = os.path.join(r"C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS\ANIMATIONS\_cache\WTT-0675-RO-REV02", "PERMEATE_SAMPLE_ASM.asm")
                if os.path.exists(local):
                    try:
                        sample = sp.Fitting(local, "sample", 15, ports=[dict(c=(0.0, 0.0, -0.045), n=(0.0, 0.0, -1.0), r=0.0161)])
                    except Exception:
                        sample = None
            n_s = 0
            for v in vessels:
                p = (-x_head, v["y"], v["z"])
                lab = f"C{v['col']+1}R{v['row']+1}"
                if sample is not None:
                    # the 0675 sampling set (MTA + DN15 ball valve) screwed into the feed-end permeate port, valve handle up
                    a = sample.ports[0]
                    R = sp.rotation_from_pairs(a["n"], (0.0, 1.0, 0.0), X, Z)
                    self.router.put(sample.path, R, v_sub(p, sp.apply(R, a["c"])), f"SAMPLING VALVE SBV {lab}", "PERMEATE_SAMPLE (WTT-0675): MTA + DN15 ball valve")
                    n_s += 1
                    continue
                cur = p
                if mta is not None and len(mta.ports) > 1:
                    cur = self.router.place_inline(mta, cur, v_neg(X), f"SAMPLING MTA DN15 {lab}", up=Z)
                if bv15 is not None and len(bv15.ports) > 1:
                    cur = self.router.place_inline(bv15, cur, v_neg(X), f"SAMPLING VALVE SBV {lab}", up=Z)
                    n_s += 1
            self.notes.append(f"{n_s} permeate sampling valves on the feed-end permeate ports; permeate collected at the concentrate end only")
        if not feed_only:
            self.step("permeate", permeate)

        # ---------------- electrical panel
        def panel():
            # panel space in the pump zone (the deeper side) at its feed-end corner, walkway side, on a 300 plinth under the
            # CIP return header; door facing outwards
            fn = os.path.join(self.parts, "ELECTRICAL_PANEL_800X400X1600.par")
            p = se.make_tube(fn, 0.8, 1.6, 0.0, 0.40, moc="MS POWDER COATED", description="ELECTRICAL PANEL SPACE 800x400x1600")
            x_p = (x_ends[0] if x_ends else x_posts[0]) + 0.55
            y_p = y_z1 - 0.45
            self.router.put(p, ROT_ID, (x_p, y_p, 0.30 + 0.8), "ELECTRICAL PANEL", "panel mounting space, pump side feed-end corner (plinth 300)")
            self.rec((x_p, y_p + 0.2, 0.30), (x_p, y_p + 0.2, 1.90), 0.45, "PANEL", kind="equipment")
        if not feed_only:
            self.step("electrical panel", panel)

        # ---------------- editable paths and fouling check
        def paths():
            """User 05-11-2026: the route sketches follow the pipes as built. Every pipe placed is recorded (centreline end
            points); per line (drawing group) the segments are chained end to end (elbow corners closed to their
            intersection) and each chain becomes one 3D sketch PATH <line>, starting at its pump nozzle / first fitting end."""
            from collections import defaultdict
            by_group = defaultdict(list)
            for p0, p1, r, tag, kind in self.segs:
                if kind != "pipe" or v_len(v_sub(p1, p0)) < 0.004 or "HOSE" in tag.upper():
                    continue
                code = group_of(tag)
                if code:
                    by_group[code].append((tuple(round(c, 4) for c in p0), tuple(round(c, 4) for c in p1), tag))
            n = 0
            for code, segs in sorted(by_group.items()):
                # merge collinear touching segments, then chain: two segments connect when their end points are within 0.30 m
                # (an elbow / valve / flange set between them) and the gap lies on both lines' extensions (corner)
                chains = []
                left = list(segs)
                while left:
                    a0, a1, tg = left.pop(0)
                    chain = [a0, a1]
                    grown = True
                    while grown:
                        grown = False
                        for k, (b0, b1, _) in enumerate(left):
                            for e_end in (True, False):
                                pe = chain[-1] if e_end else chain[0]
                                for q0, q1 in ((b0, b1), (b1, b0)):
                                    if v_len(v_sub(q0, pe)) < 0.30:
                                        if e_end:
                                            chain += [q0, q1]
                                        else:
                                            chain = [q1, q0] + chain
                                        left.pop(k)
                                        grown = True
                                        break
                                if grown:
                                    break
                            if grown:
                                break
                    # corner points: replace each gap (pipe end -> next pipe start) by the intersection of the two axes
                    pts = [chain[0]]
                    for i_ in range(1, len(chain) - 1, 2):
                        e, nx = chain[i_], chain[i_ + 1]
                        d1 = v_unit(v_sub(e, chain[i_ - 1])) if v_len(v_sub(e, chain[i_ - 1])) > 1e-6 else None
                        d2 = v_unit(v_sub(chain[i_ + 2], nx)) if i_ + 2 < len(chain) and v_len(v_sub(chain[i_ + 2], nx)) > 1e-6 else None
                        if d1 and d2 and abs(v_dot(d1, d2)) < 0.5:
                            # perpendicular: corner = e + d1 * t where the point lies on nx's axis
                            t_ = v_dot(v_sub(nx, e), d1)
                            pts.append(v_add(e, v_mul(d1, t_)))
                        else:
                            pts.append(e)
                            if v_len(v_sub(nx, e)) > 0.004:
                                pts.append(nx)
                    pts.append(chain[-1])
                    clean = [pts[0]] + [q for i_, q in enumerate(pts[1:]) if v_len(v_sub(q, pts[i_])) > 0.004]
                    if len(clean) >= 2:
                        chains.append((tg, clean))
                doc = self.group_doc(code)

                def anchor_edge(pt):
                    """Circular edge of a pipe / fitting in this line assembly whose centre is the route end point."""
                    best = None
                    for oi in range(1, doc.Occurrences.Count + 1):
                        occ = doc.Occurrences.Item(oi)
                        try:
                            lo_, hi_ = occ.GetRangeBox()
                        except Exception:
                            continue
                        if any(pt[k_] < lo_[k_] - 0.01 or pt[k_] > hi_[k_] + 0.01 for k_ in range(3)):
                            continue
                        try:
                            body = occ.OccurrenceDocument.Models.Item(1).Body
                            edges = body.Edges(1)
                        except Exception:
                            continue
                        M = occ.GetMatrix() if hasattr(occ, "GetMatrix") else None
                        for ei in range(1, edges.Count + 1):
                            e = edges.Item(ei)
                            try:
                                elo, ehi = e.GetRange()
                            except Exception:
                                continue
                            c_ = [(elo[k_] + ehi[k_]) / 2 for k_ in range(3)]
                            if M is not None:
                                m = list(M[1]) if isinstance(M, tuple) and len(M) == 2 else list(M)
                                c_ = [m[0] * c_[0] + m[4] * c_[1] + m[8] * c_[2] + m[12], m[1] * c_[0] + m[5] * c_[1] + m[9] * c_[2] + m[13],
                                      m[2] * c_[0] + m[6] * c_[1] + m[10] * c_[2] + m[14]]
                            d_ = v_len(v_sub(c_, pt))
                            size = max(ehi[k_] - elo[k_] for k_ in range(3))
                            if d_ < 0.004 and size > 0.015 and (best is None or size > best[0]):
                                best = (size, occ, e)
                    return best

                for k, (tg, pts) in enumerate(chains):
                    try:
                        sk = doc.Sketches3D.Add()
                        lines = []
                        for i_ in range(len(pts) - 1):
                            lines.append(sk.Lines3D.Add(*pts[i_], *pts[i_ + 1]))
                        rel = sk.Sketch3DRelations
                        n_rel = 0
                        for i_ in range(len(lines) - 1):
                            try:
                                rel.AddConnect(lines[i_], 2, lines[i_ + 1], 1)
                                n_rel += 1
                            except Exception:
                                pass
                        for l_ in lines:
                            try:
                                rel.AddHV(l_)
                                n_rel += 1
                            except Exception:
                                pass
                        anchored = 0
                        for end_pt, line_, kp in ():                   # 06-11-2026: edge anchoring + length dimensions let the solver drag the route lines off
                            hit = anchor_edge(end_pt)
                            if not hit:
                                continue
                            try:
                                ref = doc.CreateReference(hit[1], hit[2])
                                inc = sk.IncludeEdge(ref)
                                inc = inc[0] if isinstance(inc, tuple) else inc
                                rel.AddConnect(line_, kp, inc, 5)
                                anchored += 1
                            except Exception:
                                pass
                        n_dim = 0
                        try:
                            dims = sk.Dimensions
                            for l_ in []:
                                try:
                                    dims.AddLength(l_)
                                    n_dim += 1
                                except Exception:
                                    pass
                        except Exception:
                            pass
                        try:
                            sk.Name = f"PATH {GROUP_TITLES.get(code, code)} {k + 1}"[:60]
                        except Exception:
                            pass
                        n += 1
                        self.sketch_stats = getattr(self, "sketch_stats", [0, 0, 0, 0])
                        self.sketch_stats[0] += len(lines)
                        self.sketch_stats[1] += n_rel
                        self.sketch_stats[2] += anchored
                        self.sketch_stats[3] += n_dim
                    except Exception as ex:
                        self.notes.append(f"path sketch {code}: {str(ex)[:60]}")
            st_ = getattr(self, "sketch_stats", [0, 0, 0, 0])
            self.notes.append(f"{getattr(self, 'n_splits', 0)} Victaulic shipping splits on pipes crossing the frame joint at y {self._y_split}")
            self.notes.append(f"{n} route sketches from the as-built pipe centrelines (PATH <line> n) in the line sub-assemblies: "
                              f"{st_[0]} lines, {st_[1]} connect/HV relations, {st_[2]} ends tied to real pipe edges, {st_[3]} length dimensions")

        def pipe_clamps():
            """User 05-11-2026: welded clamps from the WTT library fix the pipes to the frame wherever a pipe crosses a frame member
            at right angles (posts, top / base crosses and rails, header support arms / members). Clamp part: pipe axis along part
            Y, leg along part -Z; the 'DNxx-LLLMM' size is the stand-off from the pipe axis to the welded foot (frame face)."""
            base = se.share_path(NEW + r"\SS316\CLAMP\WELDED CLAMP")
            avail = {}
            od_dn = {round(v, 4): k for k, v in OD.items()}
            half = {"PERM STACK BRACKET": 0.015, "FM POST": 0.025, "BL SUPPORT POST": 0.025, "POST": 0.04, "TOP CROSS": 0.04, "BASE CROSS": 0.04, "TOP RAIL": 0.04, "BASE RAIL": 0.04, "LEG": 0.04,
                    "HEADER SUPPORT ARM": 0.025, "PERMEATE HEADER SUPPORT": 0.025}

            def lengths(dn):
                if dn not in avail:
                    try:
                        names = os.listdir(os.path.join(base, f"DN{dn}"))
                        avail[dn] = sorted({int(m.group(1)) for m in (re.search(rf"DN{dn}-(\d+)MM\.par$", n, re.I) for n in names) if m})
                    except Exception:
                        avail[dn] = []
                return avail[dn]
            members = []
            for a_, b_, r_, tg, kind in self.segs:
                if kind != "frame":
                    continue
                key = next((k for k in half if tg.upper().startswith(k)), None)
                if key is None:
                    continue
                m_h = re.search(r"H(\d+)$", tg)
                d_ = v_sub(b_, a_)
                j = max(range(3), key=lambda k: abs(d_[k]))
                if abs(d_[j]) < 0.05:
                    continue
                members.append((a_, b_, j, int(m_h.group(1)) / 1000.0 if m_h else half[key], tg))
            placed, skipped = 0, 0
            done = set()
            pipes_all = [sg for sg in self.segs if sg[4] in ("pipe", "fitting")]
            cands = {}
            for a_, b_, r_, tg, kind in self.segs:
                if kind != "pipe" or any(w in tg.upper() for w in ("HOSE", "GP STUB", "STUB", "COLLECTOR")):
                    continue
                d_ = v_sub(b_, a_)
                L_ = v_len(d_)
                if L_ < 0.40:
                    continue
                i = max(range(3), key=lambda k: abs(d_[k]))
                if abs(d_[i]) < 0.999 * L_:
                    continue
                dn = od_dn.get(round(2 * r_, 4))
                if not dn:
                    continue
                for q0, q1, j, hm, mtg in members:
                    if j == i:
                        continue
                    k = 3 - i - j
                    xi = q0[i]
                    lo_i, hi_i = sorted((a_[i], b_[i]))
                    m_end = 0.20 if i == 2 else 0.08                 # vertical pipes: clear of the elbows at both ends (06-11-2026)
                    if not (lo_i + m_end < xi < hi_i - m_end):
                        continue
                    ys_c = getattr(self, "_y_split", None)
                    if i == 1 and ys_c is not None and abs(xi - ys_c) < 0.12:
                        continue                                      # the shipping coupling sits at the frame joint (user 06-11-2026)
                    lo_j, hi_j = sorted((q0[j], q1[j]))
                    if not (lo_j + 0.03 < a_[j] < hi_j - 0.03):
                        continue
                    off = a_[k] - q0[k]
                    stand = abs(off) - hm
                    if stand < r_ + 0.015 or stand > 0.30:
                        continue
                    ls = lengths(dn)
                    if not ls:
                        skipped += 1
                        continue
                    best = min(ls, key=lambda v: abs(v / 1000.0 - stand))
                    if abs(best / 1000.0 - stand) > 0.008:
                        skipped += 1
                        continue
                    key2 = (tg, round(xi, 3))
                    c_ = list(a_)
                    c_[i] = xi
                    foot = list(c_)
                    foot[k] = q0[k] + (hm if off > 0 else -hm)
                    blocked = False
                    for o0, o1, ro, otg, ok_ in pipes_all:
                        if otg == tg:
                            continue
                        if seg_dist(tuple(c_), tuple(foot), o0, o1) < ro + 0.012:
                            blocked = True
                            break
                    if blocked:
                        skipped += 1
                        continue
                    prev = cands.get(key2)
                    if prev is None or stand < prev[0]:
                        cands[key2] = (stand, dn, best, i, k, off, mtg, tuple(c_))
            for key2, (stand, dn, best, i, k, off, mtg, c_t) in cands.items():
                    tg = key2[0]
                    c_ = list(c_t)
                    leg = [0.0, 0.0, 0.0]
                    leg[k] = -1.0 if off > 0 else 1.0
                    pipe_ax = [0.0, 0.0, 0.0]
                    pipe_ax[i] = 1.0
                    path = os.path.join(base, f"DN{dn}", f"CLAMP_SS316_WT_DN{dn}-{best}MM.par")
                    if not os.path.exists(path):
                        skipped += 1
                        continue
                    R = sp.rotation_from_pairs((0.0, 1.0, 0.0), (0.0, 0.0, -1.0), tuple(pipe_ax), tuple(leg))
                    if any(v_len(v_sub(tuple(c_), q)) < 0.15 for _t, q in getattr(self, "_clamp_pts", [])):
                        skipped += 1                                   # another clamp is within 150 mm: clamps would overlap
                        continue
                    self.router.put(path, R, tuple(c_), f"{tg} CLAMP DN{dn}-{best}", f"welded clamp to {mtg}")
                    self._clamp_pts = getattr(self, "_clamp_pts", []) + [(tg, tuple(c_))]
                    placed += 1
            self.notes.append(f"{placed} WTT welded pipe clamps placed (pipe crossing a frame member, stand-off matched to the library); "
                              f"{skipped} crossings without a matching library clamp")

        def pipe_stanchions():
            """User 05-11-2026: every pipe held in place on its own - a clamp next to each removable item (flow meter, valve) and
            on every long run. Where a frame post is within reach an L bracket (30x30x3 angle) carries the clamp, otherwise a
            stanchion (floor or beside the pipe). Each support is sized from its load: pipe + water over its tributary span plus
            the removable item next to it, x2 for hydrotest / water hammer; the smallest section that passes is used
            (50x30x3 -> 50x50x3 -> 80x80x3; 30x30x3 only for L brackets). SS316: fy 205 MPa, allowable 0.6 fy, column
            free at the top (K = 2) with buckling factor 3."""
            import csv as _csv
            base = se.share_path(NEW + r"\SS316\CLAMP\WELDED CLAMP")
            SECTIONS = [("50x30x3 RT", FSEC("50x30x3"), (0.05, 0.03, 0.003)),
                        ("50x50x3 SQ", FSEC("50x50x3"), (0.05, 0.05, 0.003)),
                        ("80x80x3 SQ", FSEC("80x80x3"), (0.08, 0.08, 0.003))]
            ANGLE = ("30x30x3 SQ", FSEC("30x30x3"), (0.03, 0.03, 0.003))
            E_, F_ALL = 193e9, 0.6 * 205e6
            ANG_I, ANG_W = 3.985e-8, 2.66e-6                       # 30x30x3 square tube
            WALL = {25: .00277, 32: .00277, 40: .00277, 50: .00277, 65: .00305, 80: .00305, 100: .00305, 125: .0034, 150: .0034}
            bp = make_plate(os.path.join(self.parts, "STANCHION_BASE_PLATE_150X150X6.par"), 0.15, 0.15, 0.006, 0.010, moc="SS316",
                              description="PIPE SUPPORT BASE PLATE 150x150x6 SS316")
            od_dn = {round(v, 4): k for k, v in OD.items()}
            lens_c = {}
            rows = []

            def w_line(dn):
                """N per metre: SS pipe (SCH10) full of water."""
                od = OD[dn]
                t = WALL.get(dn, 0.003)
                di = od - 2 * t
                return 9.81 * (math.pi * (od - t) * t * 7950.0 + math.pi * di * di / 4 * 1000.0)

            def item_kg(tg, dn):
                t = tg.upper()
                return (0.30 if "EMFM" in t else 0.20) * dn                 # flanged valve / meter set, kg (with flanges)

            def props(size):
                b, h, t = size
                A = b * h - (b - 2 * t) * (h - 2 * t)
                I = min((b * h ** 3 - (b - 2 * t) * (h - 2 * t) ** 3) / 12, (h * b ** 3 - (h - 2 * t) * (b - 2 * t) ** 3) / 12)
                return A, I, I / (min(b, h) / 2)

            def pick(P, Lc, e):
                """Smallest tube for a column of free length Lc (m) carrying P (N) at eccentricity e (m)."""
                util = 9.9
                for sec in SECTIONS:
                    A, I, W = props(sec[2])
                    Pcr = math.pi ** 2 * E_ * I / (2.0 * max(Lc, 0.05)) ** 2
                    util = max((P / A + P * e / W) / F_ALL, 3.0 * P / Pcr)
                    if util <= 1.0:
                        return sec, util
                return SECTIONS[-1], util

            def lengths(dn):
                if dn not in lens_c:
                    try:
                        names = os.listdir(os.path.join(base, f"DN{dn}"))
                        lens_c[dn] = sorted({int(m.group(1)) for m in (re.search(rf"DN{dn}-(\d+)MM\.par$", n, re.I) for n in names) if m})
                    except Exception:
                        lens_c[dn] = []
                return lens_c[dn]
            removable = re.compile(r"EMFM|KGV|GV-|AGV|PBV|PBFV|3PBV|GLV|BV-31")
            items = []                                          # (end point, tag) of removable flanged items
            for a_, b_, r_, tg, kind in self.segs:
                if kind == "fitting" and removable.search(tg.upper()):
                    items += [(a_, tg), (b_, tg)]
            obst = [sg for sg in self.segs if sg[4] in ("pipe", "fitting", "vessel", "frame", "equipment")]
            fposts = [(a_, b_, tg) for a_, b_, r_, tg, kind in self.segs
                      if kind == "frame" and re.match(r"POST|LEG|BL SUPPORT POST|FM POST", tg.upper()) and abs(b_[2] - a_[2]) > 0.3]
            clamps = list(getattr(self, "_clamp_pts", []))
            posts = []                                          # (x, y, z0, z1, half width) stanchions placed here

            def clear(a, b, rr, own, skip=()):
                for o0, o1, ro, otg, ok_ in obst:
                    if otg == own or otg in skip:
                        continue
                    if seg_dist(a, b, o0, o1) < ro + rr + 0.004:
                        return False
                for lo_, hi_, btag, bcode in self.bodies:
                    for t_ in (0.0, 0.25, 0.5, 0.75, 1.0):
                        q = v_add(a, v_mul(v_sub(b, a), t_))
                        if math.sqrt(sum(max(lo_[k] - q[k], 0.0, q[k] - hi_[k]) ** 2 for k in range(3))) < rr + 0.004:
                            return False
                return True

            def put_clamp(tg, dn, Lmm, c_, ax_i, leg, why):
                pipe_ax = [0.0, 0.0, 0.0]
                pipe_ax[ax_i] = 1.0
                path = os.path.join(base, f"DN{dn}", f"CLAMP_SS316_WT_DN{dn}-{Lmm}MM.par")
                if not os.path.exists(path):
                    return False
                R = sp.rotation_from_pairs((0.0, 1.0, 0.0), (0.0, 0.0, -1.0), tuple(pipe_ax), tuple(leg))
                self.router.put(path, R, tuple(c_), f"{tg} SUPPORT CLAMP DN{dn}-{Lmm}", why)
                clamps.append((tg, tuple(c_)))
                return True

            def put_member(sec, a, b, tg, what, kind_r=0.036):
                self.frames(sec[1], sec[2], [(a, b)], f"PIPE SUPPORT {what} {sec[0]}")
                self.rec(a, b, kind_r, f"PIPE SUPPORT {what}", kind="frame")
                obst.append((a, b, kind_r, f"PIPE SUPPORT {what}", "frame"))

            def put_post(sec, a, b, tg):
                put_member(sec, a, b, tg, "STANCHION", max(sec[2][0], sec[2][1]) / 2 + 0.006)
                if a[2] < 0.02:
                    self.forced("01-02", self.router.put, bp, ROT_ID, (a[0], a[1] - 0.075, 0.003), "PIPE SUPPORT BASE PLATE", f"stanchion for {tg}")
                posts.append((a[0], a[1], a[2], b[2], max(sec[2][0], sec[2][1]) / 2))
            n_new, n_reuse, n_l, n_fail = 0, 0, 0, 0
            for a_, b_, r_, tg, kind in list(self.segs):
                if kind != "pipe" or any(w in tg.upper() for w in ("HOSE", "STUB", "GROOVE", "COLLECTOR S", "BRANCH STUB", "CONTROL LOOP")):
                    continue
                d_ = v_sub(b_, a_)
                L_ = v_len(d_)
                if L_ < 0.25:
                    continue
                i = max(range(3), key=lambda k: abs(d_[k]))
                if i == 2 or abs(d_[i]) < 0.999 * L_:
                    continue                                    # vertical runs are carried by their bends / horizontal legs
                dn = od_dn.get(round(2 * r_, 4))
                if not dn or not lengths(dn):
                    continue
                if any(seg_dist(cp, cp, a_, b_) < r_ + 0.02 for ctg, cp in clamps):
                    continue
                adj, itg = None, None
                for fe, ftg in items:
                    if v_len(v_sub(fe, a_)) < 0.08:
                        adj, itg = a_, ftg
                    elif v_len(v_sub(fe, b_)) < 0.08:
                        adj, itg = b_, ftg
                if adj is None and L_ < 1.0:
                    continue
                if any(abs(hx - a_[0]) < 0.01 and abs(hz_ - a_[2]) < 0.01 for hx, hy0, hy1, hz_, hr, htg in self.hdr_supports):
                    continue                                    # vessel-end header: carried by its support arms
                if w_line(dn) * min(L_, 3.0) / 9.81 < 8.0:
                    continue                                    # light run inside a valve station: carried by its fittings                                    # short light run inside a valve station: carried by its fittings
                u = v_unit(d_)
                base_t = (0.18 if adj is a_ else L_ - 0.18) if adj is not None else L_ / 2
                # load on this support (N): half the item next to it + pipe and water over the tributary span, x2
                P = 2.0 * (w_line(dn) * min(L_, 3.0) / 2 + (9.81 * item_kg(itg, dn) / 2 if itg else 0.0))
                lmin = min((l for l in lengths(dn) if l / 1000.0 >= r_ + 0.03), default=None)
                if lmin is None:
                    continue
                perp = [k for k in range(3) if k not in (i, 2)][0]
                done_ = None

                def row(kind_s, sec, size_mm, util, pnt):
                    rows.append(dict(line=tg, dn=dn, support=kind_s, section=sec, size_mm=size_mm, load_N=round(P),
                                     load_kg=round(P / 9.81, 1), utilisation=f"{util*100:.0f}%",
                                     x=round(pnt[0], 3), y=round(pnt[1], 3), z=round(pnt[2], 3)))

                # 1) L bracket (30x30x3 angle) off a frame post in line with the run
                for q0, q1, ptg in fposts:
                    along = q0[i] - a_[i] if u[i] > 0 else a_[i] - q0[i]
                    if not (0.10 < along < L_ - 0.10):
                        continue
                    side = q0[perp] - a_[perp]
                    pnt = list(a_)
                    pnt[i] = q0[i]
                    z_top = pnt[2] - lmin / 1000.0
                    arm = abs(side) - 0.04                       # post face (80x80) to the pipe axis
                    if not (lmin / 1000.0 - 0.02 < arm <= 0.60) or not (min(q0[2], q1[2]) + 0.05 < z_top - 0.015 < max(q0[2], q1[2]) - 0.05):
                        continue
                    sgn = 1.0 if side > 0 else -1.0
                    p_a = list(pnt)
                    p_a[perp] = q0[perp] - sgn * 0.04
                    p_a[2] = z_top - 0.015
                    p_b = list(pnt)
                    p_b[perp] = pnt[perp] - sgn * 0.03
                    p_b[2] = z_top - 0.015
                    m_ = P * arm
                    util = max(m_ / ANG_W / F_ALL, (P * arm ** 3 / (3 * E_ * ANG_I)) / max(arm / 250.0, 0.001))
                    sec_l = ANGLE
                    if util > 1.0:
                        for sec_t in SECTIONS:
                            A_t, I_t, W_t = props(sec_t[2])
                            u_t = max(m_ / W_t / F_ALL, (P * arm ** 3 / (3 * E_ * I_t)) / max(arm / 250.0, 0.001))
                            if u_t <= 1.0:
                                sec_l, util = sec_t, u_t
                                break
                    if util > 1.0 or arm > 0.60 or not clear(tuple(p_a), tuple(p_b), 0.022, tg, skip=(ptg,)):
                        continue
                    put_member(sec_l, tuple(p_a), tuple(p_b), tg, "L BRACKET", 0.022)
                    put_clamp(tg, dn, lmin, pnt, i, (0.0, 0.0, -1.0), f"clamp on an L bracket off {ptg}")
                    row("L bracket off frame post", sec_l[0], int(round(arm * 1000)), util, pnt)
                    n_l += 1
                    done_ = True
                    break
                for off in ((0.0, 0.15, -0.15, 0.30, -0.30, 0.45, -0.45) if not done_ else ()):
                    t_ = base_t + off
                    if t_ < 0.08 or t_ > L_ - 0.08:
                        continue
                    pnt = v_add(a_, v_mul(u, t_))
                    # 2) clamp on a stanchion already placed in line with this point
                    for px, py, z0, z1, hw in posts:
                        dvec = (px - pnt[0], py - pnt[1])
                        along = dvec[0] if i == 0 else dvec[1]
                        side = dvec[1] if i == 0 else dvec[0]
                        if abs(along) < 0.03 and z0 - 0.01 <= pnt[2] <= z1 + 0.01:
                            need = abs(side) - hw
                            best = min(lengths(dn), key=lambda v: abs(v / 1000.0 - need))
                            if abs(best / 1000.0 - need) < 0.006 and need >= r_ + 0.02:
                                leg = [0.0, 0.0, 0.0]
                                leg[perp] = 1.0 if side > 0 else -1.0
                                c_ = list(pnt)
                                c_[i] = px if i == 0 else py
                                if put_clamp(tg, dn, best, c_, i, leg, "clamp to the pipe support stanchion"):
                                    row("clamp on shared stanchion", "-", best, 0.0, c_)
                                    n_reuse += 1
                                    done_ = True
                            break
                    if done_:
                        break
                    pass
                if not done_:
                    n_fail += 1
                    self.todo.append(f"pipe support: no clear spot for a support on {tg} near ({a_[0]:.2f}, {a_[1]:.2f}, {a_[2]:.2f}) "
                                     f"- load {P/9.81:.0f} kg, support by hand")
            try:
                fn_csv = os.path.join(os.path.dirname(self.parts), "pipe_support_schedule.csv")
                with open(fn_csv, "w", newline="", encoding="utf-8") as fh:
                    wr = _csv.DictWriter(fh, fieldnames=["line", "dn", "support", "section", "size_mm", "load_N", "load_kg", "utilisation", "x", "y", "z"])
                    wr.writeheader()
                    wr.writerows(rows)
            except Exception as ex:
                self.errors.append(f"pipe support schedule: {ex}")
            by_sec = {}
            for r__ in rows:
                by_sec[r__["section"]] = by_sec.get(r__["section"], 0) + 1
            heavy = max(rows, key=lambda r__: r__["load_N"], default=None)
            self.notes.append(f"pipe supports sized from load (pipe + water + item, x2): {n_l} L brackets 30x30x3 off posts, {n_new} new stanchions, "
                              f"{n_reuse} clamps on shared stanchions, {n_fail} runs left for the designer; sections used "
                              + ", ".join(f"{k} x{v}" for k, v in sorted(by_sec.items()))
                              + (f"; heaviest {heavy['load_kg']} kg on {heavy['line']} ({heavy['section']}, {heavy['utilisation']})" if heavy else "")
                              + "; schedule pipe_support_schedule.csv")


        def branch_check():
            """User 05-11-2026: no critical branches - a profile-cut branch needs straight header pipe: its edge at least 50 mm
            from the elbow weld (LR elbow centre-to-end), from an end cap / flange weld and from the next branch."""
            od_dn = {round(v, 4): k for k, v in OD.items()}
            brs = getattr(self, "_branches", [])
            bad = []
            for k, (btag, pt, rb, rh) in enumerate(brs):
                dn_h = od_dn.get(round(2 * rh, 4), 100)
                for ptag, pts in self.paths:
                    if len(pts) < 2 or min(v_len(v_sub(pts[0], pt)), v_len(v_sub(pts[-1], pt))) < rh + 0.012 and ptag in btag:
                        continue
                    if not any(seg_dist(pt, pt, pts[j], pts[j + 1]) < 0.006 for j in range(len(pts) - 1)):
                        continue
                    for j, v in enumerate(pts):
                        end = j in (0, len(pts) - 1)
                        need = rb + 0.05 + (0.065 if end else self.elbow_ce(dn_h))
                        dist = v_len(v_sub(v, pt))
                        if 0.012 < dist < need:
                            bad.append(f"{btag} on {ptag}: branch edge {1000*(dist - rb - (0.065 if end else self.elbow_ce(dn_h))):.0f} mm from the "
                                       f"{'end' if end else 'elbow'} weld (need 50)")
                    break
                for btag2, pt2, rb2, rh2 in brs[k + 1:]:
                    dd = v_len(v_sub(pt, pt2))
                    if abs(rh - rh2) < 1e-4 and 0.001 < dd < rb + rb2 + 0.05:
                        bad.append(f"{btag} / {btag2}: branches {1000*(dd - rb - rb2):.0f} mm apart (need 50)")
            if bad:
                self.todo.append(f"BRANCH CHECK: {len(bad)} branch(es) too close for profile cutting: " + "; ".join(bad[:20]))
            self.notes.append(f"BRANCH CHECK: {len(brs)} profile-cut branches checked (>= 50 mm clear of elbow / end welds and of each other), "
                              f"{len(bad)} too close")

        def lifting_points():
            """User 05-11-2026: total skid lifting - a pad plate welded directly on the top of each corner post of every shipping
            frame, tapped (female thread), MS lifting eye bolt screwed in. Size from the frame weight: vessels with elements
            (~175 kg each) and pumps, +35 % for frame / piping / valves; lifted with a spreader beam (vertical slings), two of
            the four bolts taken as carrying the load (uneven sling lengths)."""
            posts_top = {}
            for a_, b_, r_, tg, kind in self.segs:
                m_ = re.match(r"POST F(\d+)", tg.upper())
                if kind == "frame" and m_ and max(a_[2], b_[2]) > H - 0.01:
                    posts_top.setdefault(int(m_.group(1)), []).append((a_[0], a_[1]))
            fr_list = rack.get("frames") or []
            x_c = sum(x for pl in posts_top.values() for x, _ in pl) / max(1, sum(len(pl) for pl in posts_top.values()))
            def frame_w(fi, pl):
                y_lo = fr_list[fi - 1][0] if fi - 1 < len(fr_list) else min(y for _, y in pl)
                y_hi = fr_list[fi - 1][-1] if fi - 1 < len(fr_list) else max(y for _, y in pl)
                n_v_ = len({(round(a_[1], 3), round(a_[2], 3)) for a_, b_, r_, tg, kind in self.segs if kind == "vessel" and y_lo - 0.05 <= a_[1] <= y_hi + 0.05})
                n_p_ = len({tg for a_, b_, r_, tg, kind in self.segs if kind == "equipment" and tg.startswith("PUMP") and y_lo - 0.05 <= a_[1] <= y_hi + 0.05})
                return (n_v_ * 330.0 + n_p_ * 300.0) * 1.35 / 1000.0
            per_max = max((frame_w(fi, pl) / 4.0 for fi, pl in posts_top.items()), default=0.0)
            d_all, wll_all, drill_all = next(((d0, w0, dr0) for d0, w0, dr0 in DIN580 if w0 >= per_max and d0 >= 24), DIN580[-1])
            for fi, pl in sorted(posts_top.items()):
                xs_, ys_ = [x for x, _ in pl], [y for _, y in pl]
                corners = {(min(xs_), min(ys_)), (min(xs_), max(ys_)), (max(xs_), min(ys_)), (max(xs_), max(ys_))}
                corners = [c for c in corners if c in {(round(x, 6), round(y, 6)) for x, y in pl} or any(abs(c[0] - x) < 1e-6 and abs(c[1] - y) < 1e-6 for x, y in pl)]
                y_lo = fr_list[fi - 1][0] if fi - 1 < len(fr_list) else min(ys_)
                y_hi = fr_list[fi - 1][-1] if fi - 1 < len(fr_list) else max(ys_)
                n_v = len({(round(a_[1], 3), round(a_[2], 3)) for a_, b_, r_, tg, kind in self.segs
                           if kind == "vessel" and y_lo - 0.05 <= a_[1] <= y_hi + 0.05})
                n_p = len({tg for a_, b_, r_, tg, kind in self.segs if kind == "equipment" and tg.startswith("PUMP") and y_lo - 0.05 <= a_[1] <= y_hi + 0.05})
                # user 06-11-2026: size for the OPERATING weight (vessels with membranes and water, ~330 kg each) + pumps, +35 % frame / piping
                W_t = (n_v * 330.0 + n_p * 300.0) * 1.35 / 1000.0
                per_bolt = W_t / 4.0                              # spreader beam: all four bolts carry, vertical slings
                d_, wll, drill = d_all, wll_all, drill_all        # ONE eye bolt size for both frames, from the heavier one
                a_pad, t_pad = 0.08, (0.025 if d_ <= 24 else 0.030)   # pad 80x80 = post section (user), thread depth >= 0.83 d, tapped through (opens into the hollow post)
                pad = make_lifting_pad(os.path.join(self.parts, f"LIFTING_PAD_{int(a_pad*1000)}X{int(a_pad*1000)}X{int(t_pad*1000)}_M{d_}_SS316.par"), a_pad, t_pad, drill, f"M{d_}")
                eye = make_eye_bolt(os.path.join(self.parts, f"LIFTING_EYE_BOLT_M{d_}_DIN580_MS.par"), d_)
                if per_bolt > wll:
                    self.todo.append(f"LIFTING: frame F{fi} ~{W_t:.1f} t -> {per_bolt:.2f} t per M{d_} eye bolt > WLL {wll} t - use lifting lugs")
                for cx, cy in sorted(corners):
                    zt_ = H
                    self.forced("01-02", self.router.put, pad, ROT_ID, (cx, cy, zt_ + t_pad / 2), f"LIFTING PAD F{fi} M{d_}",
                                "welded on the post top, tapped for the eye bolt")
                    dir_ = v_unit((cx - x_c, 0.0, 0.0)) if abs(cx - x_c) > 1e-3 else X
                    R = sp.rotation_from_pairs((0.0, 1.0, 0.0), (1.0, 0.0, 0.0), Z, dir_)
                    self.forced("01-02", self.router.put, eye, R, (cx, cy, zt_ + t_pad), f"LIFTING EYE BOLT F{fi} M{d_}", "MS DIN 580")
                    self.rec((cx, cy, zt_), (cx, cy, zt_ + t_pad + 0.035 * d_ / 10), 0.6 * a_pad, f"LIFTING POINT F{fi}", kind="frame")
                self.notes.append(f"shipping frame F{fi}: ~{W_t:.1f} t ({n_v} vessels, {n_p} pumps, +35 %); lifting pads "
                                  f"{int(a_pad*1000)}x{int(a_pad*1000)}x{int(t_pad*1000)} SS316 welded on {len(corners)} corner post tops, tapped M{d_}; "
                                  f"MS eye bolts M{d_} DIN 580 (WLL {wll} t vertical, {per_bolt:.2f} t per bolt, 4 carrying with a spreader beam)")
            self.todo.append("skid lifting: use a spreader beam (vertical slings) - DIN 580 eye bolts lose WLL at sling angles; "
                             "confirm the frame weights from the BOM before despatch")

        def open_end_check():
            """User 05-11-2026 (end caps / dangling branch): every route end must meet another line, a fitting / valve / pump
            body, an end cap or a flange."""
            ends = getattr(self, "_ends", [])
            fl = getattr(self, "_flanged_pts", [])
            bad = []
            for tag, p, capped, r in ends:
                if capped or any(v_len(v_sub(p, q)) < 0.03 for q in fl):
                    continue
                ok_ = False
                for a_, b_, r_, tg, kind in self.segs:
                    if tg == tag and kind == "pipe" and (v_len(v_sub(a_, p)) < 1e-6 or v_len(v_sub(b_, p)) < 1e-6):
                        continue                                  # its own segment
                    if kind in ("pipe", "fitting", "equipment", "vessel") and seg_dist(p, p, a_, b_) < r_ + r + 0.03:
                        ok_ = True
                        break
                if not ok_:
                    for lo_, hi_, btag, bcode in self.bodies:
                        if math.sqrt(sum(max(lo_[k] - p[k], 0.0, p[k] - hi_[k]) ** 2 for k in range(3))) < r + 0.03:
                            ok_ = True
                            break
                if not ok_:
                    bad.append(f"{tag} at ({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f})")
            if bad:
                self.todo.append(f"OPEN END: {len(bad)} pipe end(s) connect to nothing: " + "; ".join(bad[:25]))
            self.notes.append(f"open-end check: {len(ends)} route ends, {len(bad)} open")
        def pipt_table():
            rows = [(t, p) for t, p in getattr(self, "_placed_pipt", [])]
            for t, p in rows:
                self.notes.append(f"{t}: on the pipe at x {p[0]:.3f}, y {p[1]:.3f}, z {p[2]:.3f} (z = height above floor)")
        def header_supports():
            """User 04-11-2026: frame extensions allowed to carry the heavy headers at the vessel ends. At every closed-frame post
            line a header crosses: a 50x50x3 arm from the end-station post out under the header, knee-braced to the post (top
            headers), or a 50x50x3 base-rail extension under it (bottom headers / reject); pipe rests on the arm (U-clamp)."""
            sq50 = (FSEC("50x50x3"), (0.05, 0.05, 0.003))
            closed = rack.get("frames_closed") or [[f[0], f[-1]] for f in (rack.get("frames") or [y_posts])]
            post_y = sorted({y for f, c in zip(rack.get("frames") or [y_posts], closed) for y in f if c[0] - 1e-6 <= y <= c[1] + 1e-6})
            x_end = max(abs(x) for x in x_posts) + 0.04                      # end-station post face
            arms, done = [], set()
            SECS = [("30x30x3", FSEC("30x30x3"), (0.03, 0.03, 0.003)),
                    ("50x30x3", FSEC("50x30x3"), (0.05, 0.03, 0.003)),
                    ("50x50x3", FSEC("50x50x3"), (0.05, 0.05, 0.003)),
                    ("80x80x3", FSEC("80x80x3"), (0.08, 0.08, 0.003))]
            WALL = {25: .00277, 32: .00277, 40: .00277, 50: .00277, 65: .00305, 80: .00305, 100: .00305, 125: .0034, 150: .0034}
            od_dn = {round(v, 4): k for k, v in OD.items()}
            by_sec = {}

            def arm_section(r_pipe, span, reach):
                dn_ = od_dn.get(round(2 * r_pipe, 4), 100)
                od, t = OD[dn_], WALL.get(dn_, 0.003)
                w = 9.81 * (math.pi * (od - t) * t * 7950.0 + math.pi * (od - 2 * t) ** 2 / 4 * 1000.0)
                P = 2.0 * w * span                                 # x2: hydrotest / dynamic
                for nm, path, (b, h, tt) in SECS:
                    I = min((b * h ** 3 - (b - 2 * tt) * (h - 2 * tt) ** 3) / 12, (h * b ** 3 - (h - 2 * tt) * (b - 2 * tt) ** 3) / 12)
                    W = I / (min(b, h) / 2)
                    sig = P * reach / W
                    dfl = P * reach ** 3 / (3 * 193e9 * I)
                    if sig <= 123e6 and dfl <= max(reach / 250.0, 0.001):
                        return (nm, path, (b, h, tt)), sig, P
                return (SECS[-1][0], SECS[-1][1], SECS[-1][2]), sig, P
            for x, ya, yb, z, r, tag in self.hdr_supports:
                lo, hi = min(ya, yb), max(ya, yb)
                sgn = 1.0 if x > 0 else -1.0
                for yp in post_y:
                    if not (lo + 0.06 < yp < hi - 0.06):
                        continue
                    key = (sgn, round(yp, 3), round(z, 3))
                    if key in done:
                        continue
                    done.add(key)
                    arm_a, arm_b = (sgn * x_end, yp, z - r - 0.035 if z > 1.0 else z_base), (sgn * (abs(x) + 0.10), yp, z - r - 0.035 if z > 1.0 else z_base)
                    hit_ = None
                    for o0, o1, ro, otg, ok_ in self.segs:
                        if ok_ in ("pipe", "fitting") and otg != tag and not otg.startswith(tag) and seg_dist(arm_a, arm_b, o0, o1) < ro + 0.04:
                            hit_ = otg
                            break
                    for lo_, hi_, btag, bcode in self.bodies:
                        pm_ = [max(lo_[q], min(hi_[q], (arm_a[q] + arm_b[q]) / 2)) for q in range(3)]
                        if seg_dist(arm_a, arm_b, tuple(pm_), tuple(pm_)) < 0.035:
                            hit_ = btag
                            break
                    if hit_:
                        self.notes.append(f"{tag}: support arm at y {yp:.2f} left out ({hit_} occupies it) - the line is held by its other arms / vessel stubs")
                        continue
                    n_arms = max(1, sum(1 for q in post_y if lo + 0.06 < q < hi - 0.06))
                    sec, sig, P = arm_section(r, (hi - lo) / n_arms, abs(x) + 0.10 - x_end)
                    hh = sec[2][1] / 2
                    ys_ = getattr(self, '_y_split', None)
                    gap_ = 0.041                                      # arm top = pipe axis - r - 41 mm: the welded clamp (DN150-125 etc.) seats on it (06-11-2026)
                    za = (z - r - gap_ - hh) if z > 1.0 else z_base   # 10 mm pipe shoe / U-clamp gap under the header
                    a_m, b_m = (sgn * x_end, yp, za), (sgn * (abs(x) + 0.10), yp, za)
                    self.frames(sec[1], sec[2], [(a_m, b_m)], f"HEADER SUPPORT {sec[0]}")
                    by_sec[sec[0]] = by_sec.get(sec[0], 0) + 1
                    self.rec(a_m, b_m, max(sec[2][:2]) / 2 + 0.006, f"HEADER SUPPORT ARM H{int(round(hh * 1000))}", kind="frame")
                    self.notes.append(f"{tag}: support arm {sec[0]} at y {yp:.2f}, z {za:.3f}: {P/9.81:.0f} kg (x2) at {abs(x) + 0.10 - x_end:.2f} m -> {sig/1e6:.0f} MPa")
                    self.notes.append(f"{tag}: support arm at y {yp:.2f}, z {za:.3f} ({'arm' if z > 1.0 else 'base extension'})")
            if lane_cip and cip_on:                                   # 06-11-2026: the stage-1 drop is held at mid height (290 clamp) on a second arm at the zone post line
                yq_ = float(zone_fm[1])
                a_m, b_m = (-x_end, yq_, 1.50), (-(abs(x_feed) + 0.10), yq_, 1.50)
                self.frames(FSEC("50x50x3"), (0.05, 0.05, 0.003), [(a_m, b_m)], "HEADER SUPPORT 50x50x3")
                self.rec(a_m, b_m, 0.031, "HEADER SUPPORT ARM H25", kind="frame")
                by_sec["50x50x3"] = by_sec.get("50x50x3", 0) + 1
            if by_sec:
                self.notes.append("header support arms (smallest tube that carries the header): " + ", ".join(f"{k} x{v}" for k, v in sorted(by_sec.items())))
        if plan_lanes:
            self.step("header support arms", header_supports)
        self.step("PI/PT positions", pipt_table)
        self.step("pipe clamps", pipe_clamps)
        self.step("pipe supports (removable items, long runs, stanchions)", pipe_stanchions)

        def span_check():
            """Default support span (SS pipe full of water) and a support within 0.6 m of every shipping-split coupling."""
            SPAN = {15: 1.5, 20: 1.8, 25: 2.1, 32: 2.4, 40: 2.7, 50: 3.0, 65: 3.4, 80: 3.7, 100: 4.0, 125: 4.6, 150: 5.0}
            od_dn = {round(v, 4): k for k, v in OD.items()}
            sup = [cp for tg_, cp in getattr(self, "_clamp_pts", [])] + [v_add(a_, v_mul(v_sub(b_, a_), 0.5)) for a_, b_, r_, tg_, k_ in self.segs
                                                                        if k_ == "frame" and ("SUPPORT" in tg_ or "ARM" in tg_)]
            bad = []
            for a_, b_, r_, tg, kind in self.segs:
                if kind != "pipe" or any(w in tg.upper() for w in ("HOSE", "STUB", "GROOVE", "TAPPING")):
                    continue
                dn = od_dn.get(round(2 * r_, 4))
                L_ = v_len(v_sub(b_, a_))
                if not dn or L_ <= SPAN.get(dn, 3.0) or abs(b_[2] - a_[2]) > 0.5 * L_:
                    continue
                if not any(seg_dist(q, q, a_, b_) < r_ + 0.30 for q in sup):
                    bad.append(f"{tg} DN{dn} {L_:.1f} m (span {SPAN.get(dn, 3.0)} m)")
            for a_, b_, r_, tg, kind in self.segs:
                if "SHIPPING SPLIT" in tg.upper():
                    m_ = v_mul(v_add(a_, b_), 0.5)
                    if not any(v_len(v_sub(q, m_)) < 0.6 for q in sup):
                        bad.append(f"{tg}: no support within 0.6 m of the coupling")
            if bad:
                self.todo.append(f"SUPPORT CHECK: {len(bad)} run(s) need a frame support: " + "; ".join(bad[:20]))
            self.notes.append(f"support check: default spans + shipping splits, {len(bad)} open")
        self.step("support span check", span_check)
        self.step("skid lifting points (pads + MS eye bolts)", lifting_points)
        self.step("branch / elbow fabrication check", branch_check)
        self.step("route path sketches", paths)
        self.finish_groups()
        try:                                    # user 05-11-2026: base coordinate systems / planes hidden INSIDE every part + library copy used
            import glob as _g
            files_ = sorted(_g.glob(os.path.join(self.parts, "*.par"))) + [f_ for f_ in _g.glob(os.path.join(self.parts, "*.asm"))
                                                                              if not os.path.basename(f_).upper().startswith("WTT-")]
            n_h = se.hide_part_refs(files_, os.path.join(self.parts, "refs_hidden.json"))
            self.notes.append(f"base coordinate systems / planes hidden inside {n_h} part files (manifest: refs_hidden.json)")
        except Exception as ex:
            self.errors.append(f"hide part refs: {str(ex)[:80]}")
        try:                                    # (old) copied library assemblies pass
            seen = set()
            for pl in getattr(self, "_placed_files", []):
                pass
            import glob
            app = se.connect()
            for f in glob.glob(os.path.join(self.parts, "*.asm")):
                if os.path.basename(f).upper().startswith(("WTT-0774", "PERMEATE_HOSE")):
                    continue
                try:
                    d_ = app.Documents.Open(f)
                    try:
                        self._hide_refs(d_)
                        d_.Save()
                    finally:
                        d_.Close(False)
                    seen.add(os.path.basename(f))
                except Exception:
                    pass
            self.notes.append(f"reference geometry hidden inside {len(seen)} copied library assemblies")
        except Exception as ex:
            self.errors.append(f"hide refs in library copies: {str(ex)[:80]}")
        try:                                    # occurrence display flags: coordinate systems / planes off, sketches stay on (user 05-11-2026)
            def _occ_off(occs, depth):
                for i in range(1, occs.Count + 1):
                    o = occs.Item(i)
                    for prop in ("DisplayCoordinateSystems", "DisplayReferencePlanes", "DisplayReferenceAxes", "DisplayConstructions"):
                        try:
                            setattr(o, prop, False)
                        except Exception:
                            pass
            _occ_off(self.top.Occurrences, 0)      # top level only: the group files carry their own flags (finish_groups)
        except Exception as ex:
            self.errors.append(f"occurrence display flags: {str(ex)[:80]}")
        try:                                    # 05-11-2026: XYZ triads at every library sub-assembly (PV_SAMPLING) came from
            import se_piping as _sp             # per-occurrence state the top accumulated during the build; deleting and re-adding
            n_re = 0                            # each group occurrence (identity) cleared them - verified with pixel counts
            pref = f"{(self.d.get('project') or 'WTT').upper()}-300-"
            groups_ = []                        # (file name, part count) in DRAWING order 01-01, 01-02, 02 ... so PathFinder lists the
            for i in range(1, self.top.Occurrences.Count + 1):      # base (vessels + frame) first (user 06-11-2026: the reverse loop
                o = self.top.Occurrences.Item(i)                    # had put the frame at the bottom of the tree)
                try:
                    if o.Subassembly and o.Name.upper().startswith(pref):
                        groups_.append((o.OccurrenceFileName, o.SubOccurrences.Count))
                except Exception:
                    continue
            groups_.sort(key=lambda t: os.path.basename(t[0]).upper())
            for fn, n_b in groups_:
                for i in range(self.top.Occurrences.Count, 0, -1):
                    o = self.top.Occurrences.Item(i)
                    try:
                        same = o.OccurrenceFileName.lower() == fn.lower()
                    except Exception:
                        same = False
                    if same:
                        o.Delete()
                        break
                g_ = self.top.Occurrences.AddByFilename(fn)
                g_.PutMatrix(_sp.se_matrix(ROT_ID, (0.0, 0.0, 0.0)), True)
                for prop in ("DisplayCoordinateSystems", "DisplayReferencePlanes", "DisplayReferenceAxes", "DisplayConstructions"):
                    try:
                        setattr(g_, prop, False)
                    except Exception:
                        pass
                n_re += 1
                if g_.SubOccurrences.Count != n_b:
                    self.errors.append(f"group {os.path.basename(fn)} re-added with {g_.SubOccurrences.Count} parts (was {n_b})")
            self.notes.append(f"group occurrences refreshed in the top assembly: {n_re} (clears stray XYZ triads)")
        except Exception as ex:
            self.errors.append(f"occurrence display flags: {str(ex)[:80]}")
        try:                                    # 06-11-2026: any generated bar left by a frame-engine failure -> native library member
            import frame_repair
            n_rep, n_left = frame_repair.repair_group(os.path.join(os.path.dirname(self.parts), "SUB ASSEMBLIES", f"{self.d.get('project', 'WTT')}-300-01-02-00.asm"))
            self.notes.append(f"native frame repair pass: {n_rep} generated bars replaced by library frame members, {n_left} left")
            if n_left:
                self.errors.append(f"{n_left} generated frame bars could not be replaced by native members")
        except Exception as ex:
            self.errors.append(f"native frame repair: {str(ex)[:80]}")
        try:                                    # live audit of the REAL assembly: every straight pipe end must touch another part
            import live_gaps
            n_p, gaps_ = live_gaps.audit(self.top)
            if gaps_:
                self.todo.append(f"LIVE GAP AUDIT: {len(gaps_)} pipe end(s) touch nothing in the built model: "
                                 + "; ".join(f"{g[1]} in {g[0]} at ({g[2][0]:.2f}, {g[2][1]:.2f}, {g[2][2]:.2f})" for g in gaps_[:20]))
            self.notes.append(f"live gap audit of the built assembly: {n_p} straight pipes, {len(gaps_)} open ends")
        except Exception as ex:
            self.errors.append(f"live gap audit: {str(ex)[:100]}")
        if self.errors:
            self.todo = [f"FAILED STEP (needs fixing in the script): {e}" for e in self.errors if "sub-assembly" in e and e not in "".join(self.todo)] + self.todo
        self._hide_refs(self.top)
        tm = sorted(getattr(self, "timings", []), key=lambda t: -t[1])
        tot = sum(t for _, t in tm)
        self.notes.append(f"GENERATION TIME: {tot/60:.1f} min in {len(tm)} steps; longest: " + ", ".join(f"{n} {t:.0f}s" for n, t in tm[:8]))

        def fouling():
            pipes = [s_ for s_ in self.segs if s_[4] in ("pipe", "fitting")]
            others = [s_ for s_ in self.segs if s_[4] in ("vessel", "frame", "equipment")]
            fouls = set()

            def near(a, b):
                return any(v_len(v_sub(pa, pb)) < 0.03 for pa in (a[0], a[1]) for pb in (b[0], b[1]))

            def joined(a, b):
                """An end of one line lying on the other's axis = an intended penetration / connection."""
                for pa in (a[0], a[1]):
                    if seg_dist(pa, pa, b[0], b[1]) < max(0.012, b[2] + 0.003):
                        return True
                for pb in (b[0], b[1]):
                    if seg_dist(pb, pb, a[0], a[1]) < max(0.012, a[2] + 0.003):
                        return True
                return False

            def same_line(a, b):
                ta, tb = a[3], b[3]
                return ta == tb or ta in tb or tb in ta or ta.split(" BRANCH")[0] == tb.split(" BRANCH")[0]
            def where(a, b):
                f = lambda p: f"({p[0]:.2f},{p[1]:.2f},{p[2]:.2f})"
                return f"[{f(a[0])}-{f(a[1])} vs {f(b[0])}-{f(b[1])}]"
            for i, a in enumerate(pipes):
                for b in pipes[i + 1:]:
                    if same_line(a, b) or near(a, b) or joined(a, b):
                        continue
                    if group_of(a[3]) is not None and group_of(a[3]) == group_of(b[3]):
                        continue
                    sa_ = re.search(r"(?:STAGE |\bS)(\d)\b", a[3].upper())
                    sb_ = re.search(r"(?:STAGE |\bS)(\d)\b", b[3].upper())
                    if "fitting" in (a[4], b[4]) and sa_ and sb_ and sa_.group(1) == sb_.group(1) and "PERMEATE" not in (a[3] + b[3]).upper():
                        continue                                  # a valve on its own stage line
                    dmin = seg_dist(a[0], a[1], b[0], b[1])
                    if dmin < a[2] + b[2] - 0.002:
                        fa, pb_ = (a, b) if a[4] == "fitting" else ((b, a) if b[4] == "fitting" else (None, None))
                        if fa is not None and pb_[4] == "pipe":
                            du = v_unit(v_sub(fa[1], fa[0])) if v_len(v_sub(fa[1], fa[0])) > 1e-6 else None
                            dv = v_unit(v_sub(pb_[1], pb_[0])) if v_len(v_sub(pb_[1], pb_[0])) > 1e-6 else None
                            if du and dv and abs(v_dot(du, dv)) < 0.1:
                                end_gap = min(seg_dist(fa[0], fa[0], pb_[0], pb_[1]), seg_dist(fa[1], fa[1], pb_[0], pb_[1])) - pb_[2]
                                if end_gap > 0.005 and abs(dmin - min(seg_dist(fa[0], fa[0], pb_[0], pb_[1]), seg_dist(fa[1], fa[1], pb_[0], pb_[1]))) < 0.002:
                                    continue                      # end-on: the fitting's face stands clear of the pipe
                        fouls.add(f"{a[3]} x {b[3]} ({int((a[2]+b[2]-dmin)*1000)} mm) {where(a, b)}")
                for b in others:
                    if b[4] == "vessel" and any(w in a[3] for w in ("GP STUB", "HOSE", "COLLECTOR S", "VICTAULIC")):
                        continue
                    m = re.match(r"PUMP S(\d+)", b[3]) if b[4] == "equipment" else None
                    if m and int(m.group(1)) in stages and max(a[0][2], a[1][2]) < 1.0:
                        # a booster's own suction / discharge at its nozzles lies inside its lifting envelope by design
                        n = int(m.group(1))
                        if a[3].startswith(f"STAGE {n} FEED") or a[3].startswith(f"STAGE {stages[stages.index(n) - 1]} CONC"):
                            continue
                    dmin = seg_dist(a[0], a[1], b[0], b[1])
                    if dmin < a[2] + b[2] - 0.002:
                        fouls.add(f"{a[3]} x {b[3]} ({int((a[2]+b[2]-dmin)*1000)} mm) {where(a, b)}")
            # valve / instrument bodies (their range boxes) against the pipes, frame and bodies of OTHER lines
            def pt_box(p, lo, hi):
                return math.sqrt(sum(max(lo[k] - p[k], 0.0, p[k] - hi[k]) ** 2 for k in range(3)))

            def seg_box(a, b, r, lo, hi):
                L = v_len(v_sub(b, a))
                n_s = max(2, int(L / 0.02) + 1)
                if any(min(a[k], b[k]) - r > hi[k] or max(a[k], b[k]) + r < lo[k] for k in range(3)):
                    return 9.0
                return min(pt_box(v_add(a, v_mul(v_sub(b, a), i / (n_s - 1))), lo, hi) for i in range(n_s))
            shrink = 0.004
            for lo, hi, btag, bcode in self.bodies:
                lo2 = tuple(c + shrink for c in lo)
                hi2 = tuple(c - shrink for c in hi)
                for sg in self.segs:
                    a, b, r, stag, kind = sg
                    if kind == "vessel":
                        continue
                    scode = group_of(stag)
                    if scode is not None and scode == bcode and not (("HEADER" in stag.upper() or "COLLECTOR" in stag.upper()) and "HEADER" not in btag.upper()):
                        continue                                  # own sub-assembly, except a header / collector passing a valve
                    if kind in ("pipe", "fitting") and (same_line((a, b, r, btag), sg) or scode is None):
                        continue
                    if kind == "frame" and r < 0.03:
                        continue
                    if kind in ("pipe", "fitting") and min(pt_box(a, lo, hi), pt_box(b, lo, hi)) < 0.06:
                        continue                                  # the body's own connection
                    mb = re.search(r"(?:STAGE |\bS)(\d)\b", btag.upper())
                    ms = re.search(r"(?:STAGE |\bS)(\d)\b", stag.upper())
                    if kind in ("pipe", "fitting") and mb and ms and mb.group(1) == ms.group(1) and "PERMEATE" not in (btag + stag).upper():
                        continue                                  # valve on its own stage line
                    d_ = seg_box(a, b, r, lo2, hi2)
                    if d_ < r:
                        fouls.add(f"{btag} (body) x {stag} ({int((r - d_) * 1000)} mm) [{lo[0]:.2f},{lo[1]:.2f},{lo[2]:.2f}..{hi[0]:.2f},{hi[1]:.2f},{hi[2]:.2f}]")
            for i, (lo, hi, t1, c1) in enumerate(self.bodies):
                for lo_b, hi_b, t2, c2 in self.bodies[i + 1:]:
                    if c1 == c2:
                        continue
                    if all(min(hi[k], hi_b[k]) - max(lo[k], lo_b[k]) > 0.008 for k in range(3)):
                        fouls.add(f"{t1} (body) x {t2} (body) [{lo[0]:.2f},{lo[1]:.2f},{lo[2]:.2f}..{hi[0]:.2f},{hi[1]:.2f},{hi[2]:.2f} vs {lo_b[0]:.2f},{lo_b[1]:.2f},{lo_b[2]:.2f}..{hi_b[0]:.2f},{hi_b[1]:.2f},{hi_b[2]:.2f}]")
            fouls = sorted(fouls)
            if fouls:
                self.todo.append(f"FOULING CHECK: {len(fouls)} clash(es): " + "; ".join(fouls[:30]) + (" ..." if len(fouls) > 30 else ""))
            else:
                self.notes.append("fouling check: no pipe-to-pipe, pipe-to-vessel or pipe-to-frame clash (segment distance check)")
        self.step("open-end check", open_end_check)
        self.step("fouling check", fouling)

        def envelope():
            """User 04-11-2026: nothing beyond the frame outline (2100 x 2100) + 50 mm, in width (Y) and height (Z)."""
            y_lo, y_hi = min(f[0] for f in (rack.get("frames") or [y_posts])) - 0.04 - 0.05, max(f[-1] for f in (rack.get("frames") or [y_posts])) + 0.04 + 0.05
            z_hi = H + 0.05
            out = []
            for p0, p1, r, tg, kind in self.segs:
                if kind in ("equipment", "frame", "vessel"):      # the frame is the outline; vessels lie inside it by layout
                    continue
                for p in (p0, p1):
                    if p[1] - r < y_lo - 1e-3 or p[1] + r > y_hi + 1e-3 or p[2] + r > z_hi + 1e-3:
                        out.append(f"{tg} at ({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f}) r {r*1000:.0f}")
                        break
            for lo, hi, btag, bcode in self.bodies:
                if lo[1] < y_lo - 1e-3 or hi[1] > y_hi + 1e-3 or hi[2] > z_hi + 1e-3:
                    out.append(f"{btag} body y {lo[1]:.2f}..{hi[1]:.2f}, top {hi[2]:.2f}")
            if out:
                self.todo.append(f"ENVELOPE (frame 2100 x 2100 + 50): {len(out)} item(s) outside: " + "; ".join(out[:20]))
            else:
                self.notes.append(f"envelope: every line inside y {y_lo:.3f}..{y_hi:.3f}, z <= {z_hi:.2f}")
        self.step("envelope check", envelope)

        new = [v for v in vessels if v["new"]]
        if new:
            self.notes.append("new-purchase vessels (red on the arrangement): " + ", ".join(f"C{v['col']+1}R{v['row']+1} {v['psi']}PSI {v['code']}" for v in new))
        self.notes.append("routing as WTT-0675: headers over the rack at the port planes, GP stubs penetrate the headers (no tees), permeate collectors in the "
                          "column gaps, boosters + CIP valves in the pump zone, flanged items with stub end / flange / gasket / bolt sets")
        return dict(vessels=n_v, rows=n_rows_max, cols=len(cols), todo=self.todo + [f"NOTE: {n}" for n in self.notes], errors=self.errors)
