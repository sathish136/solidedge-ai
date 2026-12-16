"""PPH (rolled polypropylene sheet) degasser tower - generated live in the user's Solid Edge 2026 session.

Reference design: WTT-0871 degasser WTT-DGT-1M (FRP, ID 1000 x 5000, Design share
PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\WTT-0871-DEGASSER\WTT-0871-01, MODEL-03 + GA REV01), inspected 10-11-2026:
  vessel 0..5.003 | bolted TOP COVER on the vessel top flange (8 x M14x50 + washers + nuts) | two perforated screener
  plates (packing support at 1.97, hold-down plate at 4.77) each on 4 support lugs | distributor (DN40 header, tees,
  end caps) at 4.57-4.72 bolted to the INTERNAL flange of the inlet nozzle (M14 sets, gasket) | air inlet (N3) at 1.0,
  BELOW the packing support | manhole full set (16 x M20x80) | 8 lifting lugs (4 at 1.0, 4 at 4.06) | name plate.

User requirement (sketch + messages 10-11-2026):
  housing dia 2.0 m (ID 2000); 2281 = OVERALL width across the left/right nozzle flanges, 2250 across front/back;
  shell 5300, overall 5700 (exhaust 250 above the top, outlet / base 150 below); plan: water inlet LEFT, fuel gas RIGHT,
  overflow BACK, manhole FRONT, exhaust top centre, outlet bottom centre; housing MOC PPH rolling sheet; top closed with
  a bolted cover plate (removable for the pall rings); exhaust size = flue gas inlet size (shared GAS_DN); manhole
  handles in PPH (dia 25 rod); pall rings 25x25 PP as the media; thickness optimised per course and lifting lugs
  checked (degasser_check.py -> hybrid SS316-insert lugs, SS316 grid under the packing support plate).
  The drum screener on the sketch is a process symbol only - not modelled.

Coordinates (all generated parts): axis +Y, origin at the floor on the tower axis; -X = left, +Z = front.
Every top-level occurrence is rotated +90 deg about X so the tower stands on assembly Z (Solid Edge shows Z up);
part +Z therefore becomes assembly -Y, the Solid Edge front-view side.  Units metres (Solid Edge API).

    python -I degasser_pph.py [--out <project folder>] [--final]
"""
import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se                      # noqa: E402
from se_tanks import _poly, _rod, _box      # noqa: E402

IG_LEFT, IG_RIGHT, IG_SYM = se.IG_LEFT, se.IG_RIGHT, se.IG_SYMMETRIC

# ---------------------------------------------------------------- design data (m)
GAS_DN = 1000                                # flue gas inlet N3 = air exhaust N7 (user 12-11-2026: exhaust & air inlet DN700 -> DN1000 same day)
D = dict(
    ID=2.000,                                # housing dia (user: "housing dia is 2 m only")
    courses=((0.0, 1.80, 0.015), (1.80, 2.95, 0.012), (2.95, 5.30, 0.010)),   # PPH sheet per course (degasser_check.py), ID constant
    skirt=0.150,                             # base skirt ring (sketch: 150 below the shell)
    shell_h=5.300,                           # shell bottom plate -> top flange face (sketch 5300)
    exhaust_h=0.250,                         # exhaust top 250 above the shell top flange face
    plate_t=0.015,                           # bottom plate (PPH sheet)
    ring_w=0.060, ring_t=0.030,              # external stiffener rings at the course joints + one in the top course
    rings=(1.80, 2.95, 4.25),
    overall_x=2.300, overall_z=2.200,        # user 12-11-2026 (container 2350 x 2250): N1 / N3 faces within 2300, N4 / N5 / N6 within 2200 (faces 1150 / 1100; was 1200 all round)
    top_fl=dict(od=2.210, t=0.020, n=32, hole=0.018, pcd=2.130),   # PPH top flange ring + cover bolt pattern (M16)
    cover_t=0.020,                           # PPH top cover plate
    support_plate=1.900,                     # packing support screener plate (bottom face): support ring 1.75..1.90 clears the DN1000 N3 opening top (1.651) and its pad (top 1.750)
    hold_plate=5.100,                        # hold-down screener plate (bottom face) above the DN350 N1 internal flange top (5.05)
    bed=(1.950, 4.500),                      # pall ring bed 25x25 (starts on top of the 50 mm support mesh)
    grid_z=(-0.5, 0.0, 0.5),                 # SS316 support beams under the packing support plate
    low_lug_level=1.420,                     # bottom lug pair (lug bottom): lug top 1.77 fused under the 1800 stiffener rib (radial pull of the horizontal lift goes into the rib); N5 DN350 flange top 0.95, N4 pad top 0.86
    lug_pad=dict(h=0.450, w=0.350),          # PPH doubler pad (course thickness) under every lifting lug: top edge at the ring / flange, 100 below the lug
    name_plate=1.4075,                       # name plate (85 high) centre 1.6 m above the floor (user 11-11-2026)
    ring_pitch=0.150,                        # pall ring sample layer on top of the bed (reference only)
)
# PN10 (EN 1092-1) flange: OD, thickness, number of holes, hole dia, PCD
FLANGE = {50: (0.165, 0.020, 4, 0.018, 0.125), 80: (0.200, 0.024, 8, 0.018, 0.160), 100: (0.220, 0.024, 8, 0.018, 0.180), 150: (0.285, 0.026, 8, 0.022, 0.240),
          200: (0.340, 0.030, 8, 0.022, 0.295), 350: (0.505, 0.040, 16, 0.022, 0.460), 500: (0.715, 0.040, 20, 0.026, 0.620),
          700: (0.895, 0.050, 24, 0.030, 0.840), 1000: (1.255, 0.060, 28, 0.030, 1.170)}     # DN1000 PN10: 28 x M27 -> hole 30
PIPE = {50: (0.063, 0.0058), 80: (0.090, 0.0082), 100: (0.110, 0.010), 150: (0.160, 0.0146), 200: (0.225, 0.0205), 350: (0.355, 0.0136),
        500: (0.530, 0.015), 700: (0.710, 0.0215), 1000: (1.000, 0.0303)}                 # metric PP OD, SDR 33 wall
GASKET_T = 0.003
NOZZLES = [
    # mark, service,      DN,  dir,  centre height from the shell bottom
    ("N1", "WATER INLET", 350, "-X", 4.800),
    ("N2", "WATER OUTLET", 350, "-Y", None),
    ("N3", "FLUE GAS INLET", GAS_DN, "+X", 1.150),    # DN1000: centre 1350 -> 1150 so the OD 1000 opening (650..1650) + pad (550..1750) sit inside course 1, under the 1800 rib
    ("N4", "MANHOLE", 500, "+Z", 0.400),
    ("N5", "OVERFLOW", 350, "-Z", 0.700),        # overflow on the back (-Z), 90 deg from the N3 inlet (+X): no overlap of the openings
    ("N6", "DRAIN / SAMPLING", 50, "A-45", 0.048),      # user 12-11-2026: drain point at 45 deg (right-back); FULL DRAIN: pipe bottom on the bottom plate (centre = plate 15 + OD/2 31.5); base pattern turned so a gusset is not under it
    ("N7", "AIR EXHAUST", GAS_DN, "+Y", None),
]
STAND_PIPE = 0.250                           # N2 outlet pipe rises 250 above the bottom plate inside: water seal / small store (user 11-11-2026)
# SS316 fasteners copied from WTT-SE NEW LIBRARY\FASTENER\SS316 into PARTS (geometry read 10-11-2026):
#   M12 / M16 / M20 bolts: axis Z, head z 0..k, shank -L..0 | M24x120: axis X, head x -0.015..0, shank 0..0.130
#   nuts: axis X 0..m | washers: axis Z 0..h
HANDLE = "CABINET_U_HANDLE.par"            # library bridge handle (SE LIBRARIES\New folder\SE SS316\reference\FITTINGS FROM CREO PROJECT): 139 x 41 x 25, feet on y 0, rises +Y
HANDLE_FEET = 0.058                        # screw positions +- along the handle (feet centres)
FAST = {
    8: dict(bolt="M8x25_HEX.BOLT_SS316.par", nut_h=0.0065, washer_h=0.0016, bolt_axis="Z"),
    12: dict(bolt="M12x50_HEX.BOLT_SS316.par", nut="M12_HEX_NUT_SS316.par", washer="M12 PLAIN WASHER_SS316.par", nut_h=0.010, washer_h=0.0025, bolt_axis="Z"),
    16: dict(bolt70="M16x70_HEX.BOLT_SS316.par", bolt80="M16x80_HEX.BOLT_SS316.par", nut="M16_HEX_NUT_SS316.par",
             washer="M16 PLAIN WASHER _SS316.par", nut_h=0.013, washer_h=0.003, bolt_axis="Z"),
    20: dict(bolt="M20x110_HEX. BOLTS_SS316.par", nut="M20_HEX_NUT_SS316.par", washer="M20 PLAIN WASHER _SS316.par",
             nut_h=0.016, washer_h=0.003, bolt_axis="Z"),
    24: dict(bolt120="M24x120_HEX. BOLTS_SS316.par", nut="M24_HEX_NUT_SS316.par", washer="M24 PLAIN WASHER_SS316.par",
             nut_h=0.019, washer_h=0.0032, bolt_axis="X"),
}
DWG = "WTT-DGT-2000-PPH"
TITLE = "DEGASSER TOWER DIA 2000 x 5300 PPH"

# material colours = Solid Edge built-in face styles (user: "differentiate all")
STYLE = {"handle": "Black (dull)", "pph": "WTT PPH BEIGE", "pph_cover": "WTT PPH CREAM", "pph_internal": "WTT PPH BEIGE", "epdm": "Black (dull)", "ss": "Steel",
         "bed": "White (clear)", "ring": "White", "plate": "Gray", "nameplate": "WTT NAMEPLATE"}
# custom face styles (user 11-11-2026 "apply colour PPH"): PPH natural beige / cream; the name plate carries the artwork as a texture
CUSTOM_STYLES = {"WTT PPH BEIGE": (0.93, 0.90, 0.80), "WTT PPH CREAM": (0.97, 0.95, 0.88)}
NAMEPLATE_PNG = None                       # set by build(): PROPOSAL\NAME_PLATE.png


def _ensure_style(doc, name):
    """create a custom face style in `doc` on first use (colour or the name plate texture)"""
    import win32com.client
    fs = doc.FaceStyles
    for i in range(1, fs.Count + 1):
        st = win32com.client.dynamic.Dispatch(fs.Item(i)._oleobj_)
        if st.StyleName == name:
            return True
    if name in CUSTOM_STYLES:
        st = win32com.client.dynamic.Dispatch(fs.Add(name, "")._oleobj_)
        rgb = CUSTOM_STYLES[name]
        for pre, f in (("Diffuse", 1.0), ("Ambient", 0.9), ("Specular", 0.3)):
            for c, v in zip(("Red", "Green", "Blue"), rgb):
                setattr(st, pre + c, min(1.0, v * f))
        return True
    if name == "WTT NAMEPLATE" and NAMEPLATE_PNG and os.path.exists(NAMEPLATE_PNG):
        st = win32com.client.dynamic.Dispatch(fs.Add(name, "")._oleobj_)
        st.TextureFileName = NAMEPLATE_PNG
        st.TextureUnits = 1                                           # probed 11-11-2026: units 1 + scale = plate size -> one image per plate
        st.TextureScaleX, st.TextureScaleY = 0.184, 0.085
        return True
    return False


def style(occ, kind, doc=None):
    """face style on an occurrence; `doc` = the assembly document that owns it (custom styles are created there)"""
    if not kind:
        return
    name = STYLE[kind]
    try:
        if doc is not None:
            try:
                _ensure_style(doc, name)
            except Exception:
                pass
        occ.Style = name
    except Exception:
        pass


# ---------------------------------------------------------------- Solid Edge helpers
def _new_part():
    part = se.connect().Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
    part.ModelingMode = se.SE_MODE_ORDERED
    return part


def _revolve_hollow(part, plane, pts, axis_pts):
    """closed polygon (not touching the axis) revolved 360 deg about a construction line (verified 10-11-2026);
    `plane` is a RefPlane index or a RefPlane object"""
    rp = part.RefPlanes.Item(plane) if isinstance(plane, int) else plane
    prof = part.ProfileSets.Add().Profiles.Add(rp)
    _poly(prof, pts)
    ax = prof.Lines2d.AddBy2Points(*axis_pts[0], *axis_pts[1])
    prof.ToggleConstruction(ax)
    axis = prof.SetAxisOfRevolution(ax)
    if prof.End(se.IG_PROFILE_CLOSED) != 0:
        raise RuntimeError("revolve profile not closed")
    before = part.Models.Count
    part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, IG_LEFT, 2 * math.pi)
    if part.Models.Count < 1 or (before and part.Models.Count != before):
        raise RuntimeError("revolve did not merge into the body")


def _ring_y(part, r_in, r_out, y0, y1):
    _revolve_hollow(part, 1, [(r_in, y0), (r_out, y0), (r_out, y1), (r_in, y1)], [(0.0, y0), (0.0, y1)])


def _tube_x(part, r_in, r_out, x0, x1):
    _revolve_hollow(part, 1, [(x0, r_in), (x1, r_in), (x1, r_out), (x0, r_out)], [(x0, 0.0), (x1, 0.0)])


def _bar_x(part, x0, x1, y_c, z_c, r):
    """solid round bar along X at (y_c, z_c): revolve on a plane parallel to plane 3 (XZ) offset to y_c
    (AddParallelByDistance side 1 = +Y, sketch x -> X, y -> Z; probed 10-11-2026)"""
    pl = part.RefPlanes.AddParallelByDistance(part.RefPlanes.Item(3), y_c, 1)
    prof = part.ProfileSets.Add().Profiles.Add(pl)
    ls = _poly(prof, [(x0, z_c), (x1, z_c), (x1, z_c + r), (x0, z_c + r)])
    axis = prof.SetAxisOfRevolution(ls[0])
    if prof.End(se.IG_PROFILE_CLOSED) != 0:
        raise RuntimeError("bar profile not closed")
    part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, IG_LEFT, 2 * math.pi)
    try:
        pl.Visible = False
    except Exception:
        pass


def _disc_y(part, r, y0, y1):
    prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
    ls = _poly(prof, [(0.0, y0), (r, y0), (r, y1), (0.0, y1)])
    axis = prof.SetAxisOfRevolution(ls[3])
    if prof.End(se.IG_PROFILE_CLOSED) != 0:
        raise RuntimeError("disc profile not closed")
    part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, IG_LEFT, 2 * math.pi)


def _stub(part, direction, y, r_in, r_out, a0, a1):
    """hollow nozzle stub along +-X or +-Z at height y, from radius a0 to a1 (merges into the shell)"""
    sgn = -1.0 if direction[0] == "-" else 1.0
    if direction[1] == "X":      # plane 1 (XY): sketch x -> X (along), y -> Y
        pts = [(sgn * a0, y + r_in), (sgn * a1, y + r_in), (sgn * a1, y + r_out), (sgn * a0, y + r_out)]
        _revolve_hollow(part, 1, pts, [(sgn * a0, y), (sgn * a1, y)])
    else:                        # plane 2 (YZ): sketch x -> Y, y -> Z (along)
        pts = [(y + r_in, sgn * a0), (y + r_in, sgn * a1), (y + r_out, sgn * a1), (y + r_out, sgn * a0)]
        _revolve_hollow(part, 2, pts, [(y, sgn * a0), (y, sgn * a1)])


def _holes(part, plane_index, centres, dia, side=None):
    """through-all holes (Holes2d profile + HoleData; verified 10-11-2026 - ExtrudedCutouts refuse the profile array).
    side: IG_LEFT / IG_RIGHT = direction from the sketch plane (plane 1: -Z / +Z, plane 2: -X / +X, plane 3: +Y / -Y)"""
    prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(plane_index))
    for cx, cy in centres:
        prof.Holes2d.Add(cx, cy)
    if prof.End(se.IG_PROFILE_CLOSED) != 0:
        raise RuntimeError("hole profile invalid")
    hd = part.HoleDataCollection.Add(1, dia)
    m = part.Models.Item(1)
    if side is not None:
        m.Holes.AddThroughAll(prof, side, hd)
        return
    try:
        m.Holes.AddThroughAll(prof, IG_LEFT, hd)
    except Exception:
        m.Holes.AddThroughAll(prof, IG_RIGHT, hd)


def _holes_both(part, centres, dia):
    """bolt holes in a ring that straddles plane 3: the Holes feature from a plane INSIDE the solid is a no-op (verified by
    volume 12-11-2026), so use through-all profile cutouts in both directions"""
    circles = [(x, z, dia / 2) for x, z in centres]
    _cut(part, 3, circles, CUT_PLUS)
    _cut(part, 3, circles, CUT_MINUS)


CUT_INSIDE = 1
CUT_PLUS, CUT_MINUS = 2, 1          # ProfilePlaneSide: 2 = +X (plane 2) / +Z (plane 1) / -Y (plane 3); 1 = the opposite (probed 11-11-2026)


def _cut(part, plane_index, circles, plane_side):
    """through-all round cutouts: circles = [(cx, cy, r)] in the sketch of the plane; one feature per circle (a profile
    with several loops is refused).  Works on curved faces, unlike the Holes feature."""
    m = part.Models.Item(1)
    for cx, cy, r in circles:
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(plane_index))
        prof.Circles2d.AddByCenterRadius(cx, cy, r)
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            raise RuntimeError("cutout profile invalid")
        m.ExtrudedCutouts.AddThroughAll(prof, CUT_INSIDE, plane_side)


def azimuth(direction):
    """nozzle direction string -> (azimuth in the XZ plane, radians) ; '+X' 0, '+Z' 90, '-X' 180, '-Z' -90, 'A<deg>' as given"""
    if direction[0] == "A":
        return math.radians(float(direction[1:]))
    return {"+X": 0.0, "+Z": math.pi / 2, "-X": math.pi, "-Z": -math.pi / 2}[direction]


def _nozzle_hole(part, direction, y_local, dia):
    """nozzle opening in a shell course: through-all cutout from the axis plane towards the nozzle side only.
    'A<deg>' directions use an angular reference plane about the tower axis (probed 12-11-2026: parent plane 2 rotated by
    -azimuth with pivot plane 1 / origin 1, circle at (y, 0), cut side 2 -> hole at the azimuth)"""
    if direction[0] == "A":
        theta = azimuth(direction)
        pl = part.RefPlanes.AddAngularByAngle(part.RefPlanes.Item(2), -theta, 1, part.RefPlanes.Item(1), 1)
        prof = part.ProfileSets.Add().Profiles.Add(pl)
        prof.Circles2d.AddByCenterRadius(y_local, 0.0, dia / 2)
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            raise RuntimeError("angular nozzle hole profile invalid")
        part.Models.Item(1).ExtrudedCutouts.AddThroughAll(prof, CUT_INSIDE, CUT_PLUS)
        return
    side = CUT_PLUS if direction[0] == "+" else CUT_MINUS
    if direction[1] == "X":
        _cut(part, 2, [(y_local, 0.0, dia / 2)], side)          # plane 2 sketch (Y, Z), cut along X
    else:
        _cut(part, 1, [(0.0, y_local, dia / 2)], side)          # plane 1 sketch (X, Y), cut along Z


def _bolt_circle(n, pcd):
    a0 = math.pi / n
    return [((pcd / 2) * math.cos(a0 + 2 * math.pi * k / n), (pcd / 2) * math.sin(a0 + 2 * math.pi * k / n)) for k in range(n)]


def _finish(part, out_path, description, moc, **props):
    se.set_custom(part, description=description, MOC=moc, SHAPE="GENERATED (degasser_pph.py)", **{k: str(v) for k, v in props.items()})
    se.set_summary(part, title=description)
    try:
        se._hide_doc_refs(part)
    except Exception:
        pass
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    se.save_as_retry(part, out_path)
    part.Close(False)
    return out_path


def _gen(out, fn):
    if os.path.exists(out):
        return out
    part = _new_part()
    try:
        desc, moc, props = fn(part)
        return _finish(part, out, desc, moc, **props)
    except Exception:
        part.Close(False)
        raise


# ---------------------------------------------------------------- geometry shorthands
R = D["ID"] / 2
T = D["courses"][0][2]                       # bottom course sheet (skirt, plates)
RO = R + T                                   # OD at the bottom course
Y0 = D["skirt"]
Y1 = Y0 + D["shell_h"]
TF = D["top_fl"]
FACE = {"X": D["overall_x"] / 2, "Z": D["overall_z"] / 2, "A": D["overall_z"] / 2}     # nozzle flange face distance from the axis per direction ("A" = angular nozzles, the smaller one)
X_JOINT = -(R - 0.150)                       # inlet internal flange joint plane (150 inside the shell wall)


def course_t(h):
    """sheet thickness at height h above the shell bottom"""
    for a, b, t in D["courses"]:
        if h <= b + 1e-9:
            return t
    return D["courses"][-1][2]


# ---------------------------------------------------------------- parts
BASE = dict(od=TF["od"], t=0.020, n=8, hole=0.018, pcd=TF["pcd"])      # base mounting ring (reference: mounting base with 8 holes, M16 rods)
ROD = "M16x200MM_THREADED_ROD_SS316_ISO.par"                          # library foundation rod, axis Z 0..0.2
ROD_ABOVE = 0.030                                                      # rod projection above the nut (WTT practice)
BASE_A0 = 0.0                                                          # anchor pattern starts at 0 deg (gussets between the anchors at 22.5 + k x 45): the 45 deg drain passes over an anchor, not a gusset (user 12-11-2026)


def _base_circle():
    return [((BASE["pcd"] / 2) * math.cos(BASE_A0 + 2 * math.pi * k / BASE["n"]), (BASE["pcd"] / 2) * math.sin(BASE_A0 + 2 * math.pi * k / BASE["n"])) for k in range(BASE["n"])]



def make_base_ring(out):
    """base mounting ring PPH 20 mm (ID 2000 x OD 2210) with 8 x dia 18 anchor holes, under the skirt"""
    def body(part):
        _ring_y(part, R, BASE["od"] / 2, 0.0, BASE["t"])
        _holes(part, 3, _base_circle(), BASE["hole"])
        return (f"BASE MOUNTING RING PPH {int(BASE['t']*1000)} MM ID {int(D['ID']*1000)} x OD {int(BASE['od']*1000)}, {BASE['n']} x DIA {int(BASE['hole']*1000)} PCD {int(BASE['pcd']*1000)}", "PPH",
                dict(SIZE=f"ID {int(D['ID']*1000)} x OD {int(BASE['od']*1000)} x {int(BASE['t']*1000)}"))
    return _gen(out, body)


def make_base_rib(out):
    """base support rib PPH 15 mm, TRIANGULAR gusset (user 11-11-2026): 200 high on the skirt, 90 out along the base ring,
    hypotenuse from the top at the skirt to the outer bottom, 20 mm flat at the outer tip for the weld.
    Local: x 0..0.09 outwards from the skirt OD, y 0..0.2 up from the base ring top, 15 thick along Z."""
    def body(part):
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        _poly(prof, [(0.0, 0.0), (0.090, 0.0), (0.090, 0.020), (0.0, 0.150)])      # 150 high: clear of the N4 flange bottom (0.19 abs)
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            raise RuntimeError("rib profile not closed")
        part.Models.AddFiniteExtrudedProtrusion(1, [prof], IG_SYM, 0.015)
        return ("BASE SUPPORT RIB PPH 15 MM TRIANGULAR 90 x 150 (GUSSET SKIRT - BASE RING)", "PPH", dict(SIZE="90 x 150 x 15 MM, triangular"))
    return _gen(out, body)


def make_skirt(out):
    def body(part):
        _ring_y(part, RO - T, RO, 0.0, D["skirt"] - BASE["t"])
        return (f"BASE SKIRT RING PPH {int(T*1000)} MM OD {int(RO*2000)} x {int(D['skirt']*1000)} H", "PPH", dict(SIZE=f"OD {int(RO*2000)} x {int(D['skirt']*1000)} x {int(T*1000)}"))
    return _gen(out, body)


def make_bottom_plate(out):
    od = PIPE[NOZZLES[1][2]][0]

    def body(part):
        _ring_y(part, od / 2, RO, 0.0, D["plate_t"])
        return (f"BOTTOM PLATE PPH {int(D['plate_t']*1000)} MM DIA {int(RO*2000)} WITH N2 HOLE DIA {int(od*1000)}", "PPH", dict(SIZE=f"DIA {int(RO*2000)} x {int(D['plate_t']*1000)}"))
    return _gen(out, body)


def make_course(out, k):
    a, b, t = D["courses"][k]
    a_eff = a + (D["plate_t"] if k == 0 else 0.0)
    b_eff = b - (TF["t"] if k == len(D["courses"]) - 1 else 0.0)

    def body(part):
        _ring_y(part, R, R + t, 0.0, b_eff - a_eff)
        for mark, service, dn, direction, h in NOZZLES:                 # nozzle openings (profile cuts) in this course
            if h is None or not (a_eff <= h < b_eff):
                continue
            _nozzle_hole(part, direction, h - a_eff, PIPE[dn][0] + 0.002)
        return (f"SHELL COURSE {k+1} PPH ROLLED SHEET {int(t*1000)} MM ID {int(D['ID']*1000)} x {int((b_eff-a_eff)*1000)} H", "PPH",
                dict(SIZE=f"ID {int(D['ID']*1000)} x {int((b_eff-a_eff)*1000)} x {int(t*1000)}", DEVELOPED=f"{math.pi*(D['ID']+t)*1000:.0f} x {int((b_eff-a_eff)*1000)} MM"))
    return _gen(out, body), a_eff


def make_top_flange_ring(out):
    def body(part):
        _ring_y(part, R, TF["od"] / 2, 0.0, TF["t"])
        _holes(part, 3, _bolt_circle(TF["n"], TF["pcd"]), TF["hole"])
        return (f"TOP FLANGE RING PPH {int(TF['t']*1000)} MM ID {int(D['ID']*1000)} x OD {int(TF['od']*1000)}, {TF['n']} x DIA {int(TF['hole']*1000)} PCD {int(TF['pcd']*1000)}", "PPH",
                dict(SIZE=f"ID {int(D['ID']*1000)} x OD {int(TF['od']*1000)} x {int(TF['t']*1000)}"))
    return _gen(out, body)


def make_stiffener_ring(out, h):
    t_below = course_t(h - 1e-6)
    ro_max = max(R + t for a, b, t in D["courses"])
    r_in, r_out = R + t_below, ro_max + D["ring_t"]

    def body(part):
        _ring_y(part, r_in, r_out, 0.0, D["ring_w"])
        return (f"STIFFENER RIB PPH ID {int(r_in*2000)} x OD {int(r_out*2000)} x {int(D['ring_w']*1000)} W", "PPH",
                dict(SIZE=f"{int((r_out-r_in)*1000)} x {int(D['ring_w']*1000)} MM section"))
    return _gen(out, body)


def make_stub(out, mark, dn, length, seat_r=None, axis_local="X"):
    """nozzle pipe, local +Y along the pipe from the inner end.  seat_r: set-on stub - the inner end is profile (saddle) cut
    to the cylinder of radius seat_r (shell or pad OD) whose axis runs along local `axis_local` (the tower axis) at y = -seat_r,
    so the stub seats on the curved surface for the fillet weld; length is measured from the seat at the pipe centre line."""
    pod, pwall = PIPE[dn]

    def body(part):
        if seat_r is None:
            _ring_y(part, pod / 2 - pwall, pod / 2, 0.0, length)
            return (f"{mark} NOZZLE PIPE PPH DN{dn} OD {int(pod*1000)} x {pwall*1000:.1f} x {int(length*1000)} L", "PPH", dict(SIZE=f"DN{dn} x {int(length*1000)} MM"))
        sag = (pod / 2) ** 2 / (2 * seat_r) * 1.3 + 0.010                      # extra length at the sides of the saddle
        _ring_y(part, pod / 2 - pwall, pod / 2, -sag, length)
        if axis_local == "X":
            for side in (CUT_PLUS, CUT_MINUS):
                _cut(part, 2, [(-seat_r, 0.0, seat_r)], side)                # plane 2 sketch (Y, Z): cylinder along X
        else:
            for side in (CUT_PLUS, CUT_MINUS):
                _cut(part, 1, [(0.0, -seat_r, seat_r)], side)                # plane 1 sketch (X, Y): cylinder along Z
        return (f"{mark} NOZZLE PIPE PPH DN{dn} OD {int(pod*1000)} x {pwall*1000:.1f} x {int((length+sag)*1000)} L, SET-ON, SADDLE CUT TO R{int(seat_r*1000)}", "PPH",
                dict(SIZE=f"DN{dn} x {int((length+sag)*1000)} MM (saddle cut)"))
    return _gen(out, body)


PADS_REQUIRED = {"N3", "N4"}     # degasser_check.py nozzle reinforcement: only the DN500 openings fall short of area replacement


def make_repad(out, mark, r_shell, width, height, thk, hole_dia):
    """curved PPH reinforcement (welding) pad on the shell OD around a nozzle: partial revolve about Y of a
    (r_shell..r_shell+thk) x height rectangle, centred on +X, arc width = `width` (nozzle hole detailed in 2D)"""
    def body(part):
        ang = width / (r_shell + thk / 2)
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        _poly(prof, [(r_shell, 0.0), (r_shell + thk, 0.0), (r_shell + thk, height), (r_shell, height)])
        ax = prof.Lines2d.AddBy2Points(0.0, 0.0, 0.0, height)
        prof.ToggleConstruction(ax)
        axis = prof.SetAxisOfRevolution(ax)
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            raise RuntimeError("pad profile not closed")
        try:
            part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, IG_SYM, ang)
        except Exception:
            part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, IG_LEFT, ang)
        if hole_dia:
            _cut(part, 2, [(height / 2, 0.0, hole_dia / 2)], CUT_PLUS)    # nozzle opening (profile cut) along +X
        return (f"{mark} WELD PAD PPH {int(thk*1000)} MM {int(width*1000)} x {int(height*1000)} (CURVED" + (", HOLE FOR THE NOZZLE)" if hole_dia else ")"), "PPH",
                dict(SIZE=f"{int(width*1000)} x {int(height*1000)} x {int(thk*1000)} MM"))
    return _gen(out, body)


def make_flat_pad(out, mark, r_in, r_out, thk):
    def body(part):
        _ring_y(part, r_in, r_out, 0.0, thk)
        return (f"{mark} WELD PAD PPH {int(thk*1000)} MM RING ID {int(r_in*2000)} x OD {int(r_out*2000)}", "PPH", dict(SIZE=f"ID {int(r_in*2000)} x OD {int(r_out*2000)} x {int(thk*1000)}"))
    return _gen(out, body)


def make_shell_set(sub_dir, P, log=print):
    """01 SHELL as a fabrication sub-assembly: skirt, bottom plate, rolled courses, top flange ring, stiffener ribs and
    the nozzle pipes as individual parts (user 10-11-2026: separate pipes and ribs for the fabrication BOM).
    Local frame = tower frame (axis +Y, origin at the floor)."""
    out = os.path.join(sub_dir, f"{DWG}-01-SHELL.asm")
    if os.path.exists(out):
        return out, []
    items = []
    asm = _new_asm()

    def put(path, kind, qty_desc, **kw):
        _occ(asm, path, kind, **kw)
        items.append((1, qty_desc, path))

    put(make_base_ring(P(f"{DWG}-01-00-BASE-RING.par")), "pph", f"01-00 BASE MOUNTING RING PPH 20, {BASE['n']} anchor holes", y=0.0)
    put(make_skirt(P(f"{DWG}-01-01-SKIRT.par")), "pph", f"01-01 BASE SKIRT RING PPH 15 x {int((D['skirt']-BASE['t'])*1000)} H", y=BASE["t"])
    # foundation anchors: M16x200 SS316 rod (axis Z -> +Y) with washer + nut above the base ring, 30 mm projection
    f16 = FAST[16]
    _need(P, ROD, f16["nut"], f16["washer"])
    y_nut = BASE["t"] + f16["washer_h"]
    for (x, z) in _base_circle():
        for occ in (se.add_occurrence(asm, P(ROD), x, y_nut + f16["nut_h"] + ROD_ABOVE - 0.200, z, rx=-math.pi / 2),
                    se.add_occurrence(asm, P(f16["washer"]), x, BASE["t"], z, rx=-math.pi / 2),
                    se.add_occurrence(asm, P(f16["nut"]), x, y_nut, z, rz=math.pi / 2)):
            style(occ, "ss")
    items.append((BASE["n"], "01-00 FOUNDATION ANCHOR M16x200 SS316 THREADED ROD + WASHER + NUT (30 mm projection)", P(ROD)))
    rib = make_base_rib(P("BASE-RIB-PPH-GUSSET-90x200x15.par"))
    for k in range(BASE["n"]):                                            # ribs between the anchors
        a = BASE_A0 + math.pi / BASE["n"] + 2 * math.pi * k / BASE["n"]
        _occ(asm, rib, "pph", RO * math.cos(a), BASE["t"], RO * math.sin(a), ry=-a)
    items.append((BASE["n"], "01-00 BASE SUPPORT RIB PPH 15 triangular gusset 90x150 (skirt to base ring)", rib))
    put(make_bottom_plate(P(f"{DWG}-01-02-BOTTOM-PLATE.par")), "pph", "01-02 BOTTOM PLATE PPH 15 (hole for N2)", y=Y0)
    for k in range(len(D["courses"])):
        path, a_eff = make_course(P(f"{DWG}-01-0{3+k}-COURSE-{k+1}.par"), k)
        t = D["courses"][k][2]
        put(path, "pph", f"01-0{3+k} SHELL COURSE {k+1} PPH ROLLED SHEET {int(t*1000)} MM", y=Y0 + a_eff)
    put(make_top_flange_ring(P(f"{DWG}-01-06-TOP-FLANGE-RING.par")), "pph", f"01-06 TOP FLANGE RING PPH 20, {TF['n']} holes", y=Y1 - TF["t"])
    for i, h in enumerate(D["rings"]):
        put(make_stiffener_ring(P(f"{DWG}-01-07-STIFFENER-RIB-{i+1}.par"), h), "pph", f"01-07-{i+1} STIFFENER RIB PPH 60 wide at {int(h*1000)}", y=Y0 + h - D["ring_w"] / 2)
    # nozzle pipes: local +Y along the pipe from the inner end; N1 runs inside to its internal flange
    for mark, service, dn, direction, h in NOZZLES:
        if mark == "N7":
            continue                                                      # exhaust stub is part of the top cover plate
        if mark == "N2":
            L = Y0 + D["plate_t"] + STAND_PIPE
            put(make_stub(P(f"{DWG}-01-08-PIPE-{mark}-DN{dn}.par"), mark, dn, L), "pph",
                f"01-08 {mark} {service} PIPE PPH DN{dn} x {int(L*1000)} (stand pipe {int(STAND_PIPE*1000)} above the bottom plate = weir / water store; plain end at floor level, no flange)", y=0.0)
            continue
        if mark == "N1":
            inner = -X_JOINT                                         # set-through: runs to its internal flange face (joint plane)
            seat = None
        else:                                                        # set-on: seats on the pad OD (padded) or the shell OD
            seat = R + course_t(h) + (course_t(h) if mark in PADS_REQUIRED else 0.0)
            inner = seat
        L = FACE["A" if direction[0] == "A" else direction[1]] - inner
        y = Y0 + h
        path = make_stub(P(f"{DWG}-01-08-PIPE-{mark}-DN{dn}.par"), mark, dn, L, seat, "X" if direction[1] == "X" else "Z")
        s = -1 if direction[0] == "-" else 1
        if direction[0] == "A":                                        # angular: +Y -> +Z (rx), then about the tower axis
            th = azimuth(direction)
            put(path, "pph", f"01-08 {mark} {service} PIPE PPH DN{dn} x {int(L*1000)} at {int(math.degrees(th))} deg", x=inner * math.cos(th), z=inner * math.sin(th), y=y,
                rx=math.pi / 2, ry=math.pi / 2 - th)
        elif direction[1] == "X":
            put(path, "pph", f"01-08 {mark} {service} PIPE PPH DN{dn} x {int(L*1000)}", x=s * inner, y=y, rz=s * -math.pi / 2)   # +Y -> +-X
        else:
            put(path, "pph", f"01-08 {mark} {service} PIPE PPH DN{dn} x {int(L*1000)}", z=s * inner, y=y, rx=s * math.pi / 2)    # +Y -> +-Z
    # welding (reinforcement) pads at every shell penetration (user 10-11-2026): curved pads on the shell, flat ring under N2
    for mark, service, dn, direction, h in NOZZLES:
        pod = PIPE[dn][0]
        if mark not in PADS_REQUIRED:
            continue
        t_c = course_t(h)
        size = pod + 0.200
        # pad height limited so it never fouls the base ribs / bottom plate (>= 50 above the shell bottom) or a stiffener rib (20 clear) - user 12-11-2026 "avoid fouling"
        half = min(size / 2, h - 0.050, min([r - D["ring_w"] / 2 - h - 0.020 for r in D["rings"] if r > h] + [9.0]))
        height = 2 * half
        path = make_repad(P(f"{DWG}-01-09-PAD-{mark}.par"), mark, R + t_c, size, height, t_c, pod + 0.002)
        ry = {"+X": 0.0, "-X": math.pi, "+Z": -math.pi / 2, "-Z": math.pi / 2}[direction]
        put(path, "pph", f"01-09 {mark} WELD PAD PPH {int(t_c*1000)} x {int(size*1000)} x {int(height*1000)} curved", y=Y0 + h - half, ry=ry)
    _save_asm(asm, out, f"01 SHELL FABRICATION SET: skirt, bottom plate, {len(D['courses'])} rolled courses, top flange ring, {len(D['rings'])} ribs, nozzle pipes, weld pads",
              "PPH", f"{DWG}-01")
    return out, items


def make_flange(out, dn):
    pod, _ = PIPE[dn]
    fod, ft, nh, hd, pcd = FLANGE[dn]

    def body(part):
        _ring_y(part, pod / 2, fod / 2, -ft / 2, ft / 2)
        _holes_both(part, _bolt_circle(nh, pcd), hd)
        return (f"FLANGE PPH DN{dn} PN10 FULL FACE {nh} x DIA {int(hd*1000)} PCD {int(pcd*1000)}", "PPH", dict(SIZE=f"DN{dn} OD {int(fod*1000)} x {int(ft*1000)} THK"))
    return _gen(out, body)


def make_gasket(out, dn=None, ring=None):
    if dn is not None:
        pod, _ = PIPE[dn]
        fod, ft, nh, hd, pcd = FLANGE[dn]
        r_in, r_out = pod / 2 - 0.003, fod / 2
    else:
        r_in, r_out, nh, hd, pcd = ring

    def body(part):
        _ring_y(part, r_in, r_out, 0.0, GASKET_T)
        _holes(part, 3, _bolt_circle(nh, pcd), hd)
        return (f"GASKET EPDM FULL FACE {'DN' + str(dn) if dn else 'TOP COVER'} {int(GASKET_T*1000)} MM", "EPDM",
                dict(SIZE=f"ID {int(r_in*2000)} x OD {int(r_out*2000)} x {int(GASKET_T*1000)} THK"))
    return _gen(out, body)


def make_blind(out, dn, handles=False):
    """blind flange (y 0..thickness); the manhole cover gets 2 PPH rod handles dia 25 (user 10-11-2026: PPH strength):
    grip 160 long, 60 off the face, 240 apart, horizontal (part Z = vertical once placed)"""
    fod, ft, nh, hd, pcd = FLANGE[dn]

    def body(part):
        _disc_y(part, fod / 2, 0.0, ft)
        _holes(part, 3, _bolt_circle(nh, pcd), hd)
        if handles:
            _holes(part, 3, [(sx * HANDLE_FEET, z) for z in (-0.120, 0.120) for sx in (-1, 1)], 0.007, IG_LEFT)   # M8 tapped (SS insert) for 2 library bridge handles
        return (f"BLIND FLANGE PPH DN{dn} PN10" + (" MANHOLE COVER, 4 x M8 INSERTS FOR 2 BRIDGE HANDLES" if handles else ""), "PPH",
                dict(SIZE=f"DN{dn} OD {int(fod*1000)} x {int(ft*1000)} THK", HOLES=f"{nh} x {int(hd*1000)} PCD {int(pcd*1000)}"))
    return _gen(out, body)


def make_top_cover(out):
    ct = D["cover_t"]
    pod, pwall = PIPE[GAS_DN]
    ex_ro, ex_ri = pod / 2, pod / 2 - pwall

    def body(part):
        _ring_y(part, ex_ri, TF["od"] / 2, 0.0, ct)
        _ring_y(part, ex_ri, ex_ro, ct, D["exhaust_h"] - GASKET_T)                    # plain stub: exhaust duct fused on directly
        _holes(part, 3, _bolt_circle(TF["n"], TF["pcd"]), TF["hole"])
        return (f"TOP COVER PLATE PPH {int(ct*1000)} MM OD {int(TF['od']*1000)} WITH N7 EXHAUST STUB DN{GAS_DN}", "PPH",
                dict(SIZE=f"OD {int(TF['od']*1000)} x {int(ct*1000)} THK", HOLES=f"{TF['n']} x {int(TF['hole']*1000)} PCD {int(TF['pcd']*1000)}"))
    return _gen(out, body)


SLAT_PITCH, SLAT_H, SLAT_T = 0.020, 0.025, 0.003


def make_screener_mesh(out):
    """screener as the reference (SCREENER PLATE 1 SS316 50x50x3 + mesh): SS316 angle ring 50x50x3 + flat slats 25x3 on
    edge at 20 pitch (opening 17 mm < 25 mm pall rings) + 4 tie bars; y 0 = underside"""
    r_o = R - 0.005
    n = int((r_o - 0.055) / SLAT_PITCH)
    xs = [i * SLAT_PITCH for i in range(-n, n + 1)]

    def body(part):
        _ring_y(part, r_o - 0.050, r_o, 0.0, SLAT_T)                          # angle ring, horizontal leg 50 x 3
        _ring_y(part, r_o - 0.003, r_o, 0.0, 0.050)                           # angle ring, vertical leg 50 x 3
        for x in xs:
            half = math.sqrt(max((r_o - 0.040) ** 2 - x ** 2, 0.0))
            if half > 0.05:
                _box(part, 1, x - SLAT_T / 2, 0.0, x + SLAT_T / 2, SLAT_H, 2 * half, IG_SYM)      # slat along Z
        for z in (-0.75, -0.25, 0.25, 0.75):
            half = math.sqrt(max((r_o - 0.040) ** 2 - z ** 2, 0.0))
            _box(part, 2, 0.0, z - SLAT_T / 2, SLAT_H, z + SLAT_T / 2, 2 * half, IG_SYM)         # tie bar along X
        return (f"SCREENER MESH SS316: ANGLE RING 50x50x3 DIA {int(r_o*2000)} + {len(xs)} SLATS 25x3 @ 20 + 4 TIES (FOR 25x25 PALL RINGS)", "SS316",
                dict(SIZE=f"DIA {int(r_o*2000)} x 50 MM", SLATS=f"{len(xs)} x 25x3 @ {int(SLAT_PITCH*1000)} pitch"))
    return _gen(out, body)


def make_support_ring(out):
    """PPH support ring 60 wide x 150 high on the shell wall under the packing support plate (carries the SS316 grid)"""
    def body(part):
        _ring_y(part, R - 0.060, R, 0.0, 0.150)
        return ("PACKING SUPPORT RING PPH 60 x 150", "PPH", dict(SIZE=f"ID {int((R-0.06)*2000)} x OD {int(R*2000)} x 150"))
    return _gen(out, body)


def make_beam(out, length):
    """SS316 RHS 150x50x3 support beam along X (solid representation), y 0..0.15, centred in X and Z"""
    def body(part):
        _box(part, 2, 0.0, -0.025, 0.150, 0.025, length, IG_SYM)       # plane 2 sketch (Y, Z), extruded along X
        return (f"SUPPORT BEAM SS316 RHS 150x50x3 L {int(length*1000)}", "SS316", dict(SIZE=f"150x50x3 x {int(length*1000)} MM"))
    return _gen(out, body)


def make_support_lug(out):
    def body(part):
        _box(part, 3, -0.100, -0.050, 0.0, 0.050, 0.050, IG_LEFT)
        return ("SUPPORT LUG PPH 100x100x50", "PPH", dict(SIZE="100 x 100 x 50 MM"))
    return _gen(out, body)


def make_lug_pad(out, ro):
    """lifting lug base pad PPH 250 x 250 x 15 ROLLED to the shell OD `ro` (local x 0 = shell OD, tower axis at x = -ro)"""
    def body(part):
        ang = 0.250 / (ro + 0.0075)
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        _poly(prof, [(0.0, 0.0), (0.015, 0.0), (0.015, 0.250), (0.0, 0.250)])
        ax = prof.Lines2d.AddBy2Points(-ro, 0.0, -ro, 0.250)
        prof.ToggleConstruction(ax)
        axis = prof.SetAxisOfRevolution(ax)
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            raise RuntimeError("lug pad profile not closed")
        part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, IG_SYM, ang)
        return (f"LIFTING LUG BASE PAD PPH 250x250x15 ROLLED R{int(ro*1000)}", "PPH", dict(SIZE="250 x 250 x 15 MM"))
    return _gen(out, body)


def make_lug_plate(out):
    """lifting lug plate PPH 200 (radial) x 225 x 30 with the dia 30 hole (edge distance 60), as the reference 9.LIFTING LUG;
    local: x 0.015..0.215 from the pad face, y 0..0.225 (stands on the pad bottom edge), z 0..0.03"""
    def body(part):
        _box(part, 3, 0.015, 0.0, 0.215, 0.030, 0.225, IG_LEFT)
        _holes(part, 1, [(0.155, 0.165)], 0.030, IG_RIGHT)
        return ("LIFTING LUG PLATE PPH 200x225x30 HOLE DIA 30", "PPH", dict(SIZE="200 x 225 x 30 MM"))
    return _gen(out, body)


def make_lug_gusset(out):
    """gusset PPH 100 x 150 x 10 beside the lug plate (triangular in the 2D; modelled as a plate)"""
    def body(part):
        _box(part, 3, 0.015, 0.0, 0.115, 0.010, 0.150, IG_LEFT)
        return ("LIFTING LUG GUSSET PPH 100x150x10", "PPH", dict(SIZE="100 x 150 x 10 MM"))
    return _gen(out, body)


NP = dict(w=0.184, h=0.085, t=0.0015, hole=0.0042, edge=0.007, pad_w=0.200, pad_h=0.100, pad_t=0.010,
          gap=0.030, post_d=0.025, post_x=0.070, post_l=0.035)   # plate 30 off the shell on 2 posts (post ends 2-5 mm into the shell wall = fused)
NP_HOLES = [(sx * (NP["w"] / 2 - NP["edge"]), y) for sx in (-1, 1) for y in (NP["edge"], NP["h"] - NP["edge"])]


def make_name_plate(out):
    def body(part):
        _box(part, 3, -NP["w"] / 2, 0.0, NP["w"] / 2, NP["t"], NP["h"], IG_LEFT)        # local: X along, Y up, Z = thickness (outwards)
        _holes(part, 1, NP_HOLES, NP["hole"])
        return ("NAME PLATE SS316 184 x 85 x 1.5, 4 HOLES DIA 4.2", "SS316", dict(SIZE="184 x 85 x 1.5 MM"))
    return _gen(out, body)


def make_name_plate_mount(out):
    """name plate mounting as the user's sketch (12-11-2026): flat PPH plate 200 x 100 x 10 standing off the shell on two PPH
    round posts dia 25, fused to the shell; 4 holes dia 4.2 for the SS316 blind rivets.
    Local frame = the name plate's: X along, Y up 0..0.1, Z = thickness outwards (plate z 0..0.010, posts z -L..0 into the shell)."""
    def body(part):
        _box(part, 1, -NP["pad_w"] / 2, 0.0, NP["pad_w"] / 2, NP["pad_h"], NP["pad_t"], IG_RIGHT)
        for x in (-NP["post_x"], NP["post_x"]):
            _rod(part, 1, x, NP["pad_h"] / 2, NP["post_d"] / 2, NP["post_l"], IG_LEFT)
        y0 = (NP["pad_h"] - NP["h"]) / 2
        _holes(part, 1, [(x, y0 + y) for x, y in NP_HOLES], NP["hole"])
        return (f"NAME PLATE MOUNTING PPH: PLATE {int(NP['pad_w']*1000)} x {int(NP['pad_h']*1000)} x {int(NP['pad_t']*1000)} ON 2 POSTS DIA {int(NP['post_d']*1000)}, 4 HOLES DIA 4.2", "PPH",
                dict(SIZE=f"{int(NP['pad_w']*1000)} x {int(NP['pad_h']*1000)} x {int(NP['pad_t']*1000)} MM + 2 POSTS DIA {int(NP['post_d']*1000)} x {int(NP['post_l']*1000)}"))
    return _gen(out, body)


def make_rivet(out):
    """SS316 blind (pop) rivet dia 4 x 12: dome head dia 8 x 1.5 on z 0..0.0015, shank z -0.012..0 (axis Z like the bolts)"""
    def body(part):
        _rod(part, 1, 0.0, 0.0, 0.004, 0.0015, IG_RIGHT)
        _rod(part, 1, 0.0, 0.0, 0.002, 0.012, IG_LEFT)
        return ("BLIND RIVET SS316 DIA 4 x 12 DOME HEAD", "SS316", dict(SIZE="DIA 4 x 12 MM"))
    return _gen(out, body)


HDR_DN, LAT_DN, SPRAY_D = NOZZLES[0][2], 100, 0.012      # header = inlet size DN350, laterals DN100, spray holes dia 12 (user 12-11-2026)


def make_header(out):
    hr_o, hw = PIPE[HDR_DN]
    hr_i = hr_o / 2 - hw
    x0, x1 = X_JOINT + GASKET_T, R - 0.100
    xs = [x for x in (-0.6, -0.3, 0.0, 0.3, 0.6) if x > x0 + hr_o / 2 + 0.06]

    def body(part):
        _tube_x(part, hr_i, hr_o / 2, x0, x1)
        try:
            _tube_x(part, 0.0, hr_o / 2, x1 - hw, x1)                            # capped end
        except Exception:
            _tube_x(part, 0.0005, hr_o / 2, x1 - hw, x1)
        holes = []
        for x in xs:
            half = math.sqrt(max(R ** 2 - x ** 2, 0.0)) - 0.100
            _rod(part, 1, x, 0.0, PIPE[LAT_DN][0] / 2, 2 * half, IG_SYM)
            nz = int((2 * half - 0.10) / 0.100)
            for k in range(nz + 1):
                z = -half + 0.05 + k * 0.100
                if abs(z) > hr_o / 2 + 0.03:                                 # keep clear of the header
                    holes.append((x, z, SPRAY_D / 2))
        _cut(part, 3, holes, CUT_PLUS)                                       # plane 3 sketch (X, Z), cut -Y: underside only
        return (f"DISTRIBUTOR HEADER PPH DN{HDR_DN} L {int((x1-x0)*1000)} CAPPED + {len(xs)} x DN{LAT_DN} LATERALS, {len(holes)} SPRAY HOLES DIA {int(SPRAY_D*1000)} UNDERSIDE @ 100", "PPH",
                dict(SIZE=f"DN{HDR_DN} x {int((x1-x0)*1000)} MM, LATERALS DN{LAT_DN}", HOLES=f"{len(holes)} x dia {int(SPRAY_D*1000)}"))
    return _gen(out, body)


def make_pall_ring(out):
    """one PP pall ring 25 x 25 (user photo 10-11-2026): 3 hoops, 6 ribs, 2 inward tongues"""
    def body(part):
        ro, ri, h = 0.0125, 0.0113, 0.025
        for y0, y1 in ((0.0, 0.0025), (0.01125, 0.01375), (h - 0.0025, h)):
            _ring_y(part, ri, ro, y0, y1)
        for k in range(6):
            a = 2 * math.pi * k / 6
            _rod(part, 3, (ro - 0.0008) * math.cos(a), (ro - 0.0008) * math.sin(a), 0.0008, h, IG_LEFT)
        for y in (0.0065, 0.0185):
            _rod(part, 2, y, 0.0, 0.0007, 2 * ri, IG_SYM)
        return ("PALL RING 25 x 25 PP", "PP", dict(SIZE="25 x 25 MM"))
    return _gen(out, body)


def make_bed(out):
    h = D["bed"][1] - D["bed"][0]

    def body(part):
        _disc_y(part, R - 0.005, 0.0, h)
        vol = math.pi * (R - 0.005) ** 2 * h
        return (f"PALL RING PACKING 25x25 PP BED H {int(h*1000)} MM (VOLUME BODY)", "PP", dict(SIZE=f"DIA {int(D['ID']*1000)} x {int(h*1000)} MM", VOLUME_M3=f"{vol:.2f}"))
    return _gen(out, body)


# ---------------------------------------------------------------- fastener sets
def _bolt_set_y(asm, P, size, bolt, x, z, y_top, y_bottom):
    f = FAST[size]
    wh = f["washer_h"]
    o = [se.add_occurrence(asm, P(f["washer"]), x, y_top, z, rx=-math.pi / 2)]
    if f["bolt_axis"] == "Z":
        o.append(se.add_occurrence(asm, P(bolt), x, y_top + wh, z, rx=-math.pi / 2))
    else:
        o.append(se.add_occurrence(asm, P(bolt), x, y_top + wh, z, rz=-math.pi / 2))
    o.append(se.add_occurrence(asm, P(f["washer"]), x, y_bottom, z, rx=math.pi / 2))
    o.append(se.add_occurrence(asm, P(f["nut"]), x, y_bottom - wh, z, rz=-math.pi / 2))
    for occ in o:
        style(occ, "ss")


def _bolt_set_x(asm, P, size, bolt, y, z, x_head, x_nut):
    f = FAST[size]
    wh = f["washer_h"]
    o = [se.add_occurrence(asm, P(f["washer"]), x_head, y, z, ry=math.pi / 2),
         se.add_occurrence(asm, P(bolt), x_head + wh, y, z, ry=math.pi / 2),
         se.add_occurrence(asm, P(f["washer"]), x_nut, y, z, ry=-math.pi / 2),
         se.add_occurrence(asm, P(f["nut"]), x_nut - wh, y, z, ry=math.pi)]
    for occ in o:
        style(occ, "ss")


def _bolt_set_z(asm, P, size, bolt, x, y, z_head, z_nut):
    """bolt along local Z: head on the +Z side at z_head (shank towards -Z), nut at z_nut (< z_head); bolt axis Z parts"""
    f = FAST[size]
    wh = f["washer_h"]
    o = [se.add_occurrence(asm, P(f["washer"]), x, y, z_head),
         se.add_occurrence(asm, P(bolt), x, y, z_head + wh),
         se.add_occurrence(asm, P(f["washer"]), x, y, z_nut, rx=math.pi),
         se.add_occurrence(asm, P(f["nut"]), x, y, z_nut - wh, ry=math.pi / 2)]
    for occ in o:
        style(occ, "ss")


def _need(P, *names):
    for n in names:
        if not os.path.exists(P(n)):
            raise RuntimeError(f"library fastener missing in PARTS: {n}")


def _new_asm():
    return se.connect().Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])


def _save_asm(asm, out, description, moc, dwg):
    se.set_custom(asm, description=description, MOC=moc, DWG_NO=dwg)
    se.set_summary(asm, title=description)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    se.save_as_retry(asm, out)
    asm.Close(False)
    return out


def _occ(asm, path, kind, x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0):
    occ = se.add_occurrence(asm, path, x, y, z, rx, ry, rz)
    style(occ, kind, asm)
    return occ


def make_manhole_set(sub_dir, P):
    out = os.path.join(sub_dir, f"{DWG}-05-MANHOLE-SET.asm")
    if os.path.exists(out):
        return out
    dn = 500
    fod, ft, nh, hd, pcd = FLANGE[dn]
    fl = make_flange(P(f"FLANGE-PPH-DN{dn}-PN10.par"), dn)
    gk = make_gasket(P(f"GASKET-EPDM-DN{dn}-PN10.par"), dn)
    cv = make_blind(P(f"MANHOLE-COVER-PPH-DN{dn}.par"), dn, handles=True)
    f = FAST[24]
    _need(P, f["bolt120"], f["nut"], f["washer"])
    asm = _new_asm()
    _occ(asm, fl, "pph", 0, -ft / 2, 0)
    _occ(asm, gk, "epdm", 0, 0.0, 0)
    _occ(asm, cv, "pph_cover", 0, GASKET_T, 0)
    for (x, z) in _bolt_circle(nh, pcd):
        _bolt_set_y(asm, P, 24, f["bolt120"], x, z, GASKET_T + ft, -ft)
    # 2 library bridge handles (user 11-11-2026: screwed-on handles from the 3D library) on the cover face, horizontal,
    # 240 apart, each with 2 x M8x25 SS316 screws through the feet into inserts in the PPH cover
    _need(P, HANDLE, FAST[8]["bolt"])
    y_face = GASKET_T + ft
    for z in (-0.120, 0.120):
        h = se.add_occurrence(asm, P(HANDLE), 0.0, y_face, z)
        style(h, "handle", asm)
        for sx in (-1, 1):
            b = se.add_occurrence(asm, P(FAST[8]["bolt"]), sx * HANDLE_FEET, y_face + 0.010, z, rx=-math.pi / 2)   # +Z -> +Y: head on the foot, shank into the cover
            style(b, "ss")
    return _save_asm(asm, out, f"N4 MANHOLE SET DN{dn} PN10: PPH FLANGE + EPDM GASKET + PPH COVER + 2 BRIDGE HANDLES (4 x M8x25) + {nh} x M24x120 SS316", "PPH / EPDM / SS316", f"{DWG}-05")


def make_drain_set(sub_dir, P):
    """N6 drain closed with a dummy (reference: 'Drain Nozzle should be closed with Dummy'): EPDM gasket + PPH blind flange +
    4 x M16x70 SS316 sets on the N6 flange.  Local: y 0 = N6 flange face, +Y outwards."""
    out = os.path.join(sub_dir, f"{DWG}-11-DRAIN-SET.asm")
    if os.path.exists(out):
        return out
    dn = 50
    fod, ft, nh, hd, pcd = FLANGE[dn]
    gk = make_gasket(P(f"GASKET-EPDM-DN{dn}-PN10.par"), dn)
    bl = make_blind(P(f"BLIND-FLANGE-PPH-DN{dn}.par"), dn)
    f = FAST[16]
    _need(P, f["bolt70"], f["nut"], f["washer"])
    asm = _new_asm()
    _occ(asm, gk, "epdm", 0, 0.0, 0)
    _occ(asm, bl, "pph_cover", 0, GASKET_T, 0)
    for (x, z) in _bolt_circle(nh, pcd):
        _bolt_set_y(asm, P, 16, f["bolt70"], x, z, GASKET_T + ft, -ft)
    return _save_asm(asm, out, f"N6 DRAIN BLIND SET DN{dn} PN10: EPDM GASKET + PPH BLIND + {nh} x M16x70 SS316", "PPH / EPDM / SS316", f"{DWG}-11")


def make_top_cover_set(sub_dir, P):
    out = os.path.join(sub_dir, f"{DWG}-06-TOP-COVER-SET.asm")
    if os.path.exists(out):
        return out
    ring = (R, TF["od"] / 2, TF["n"], TF["hole"], TF["pcd"])
    gk = make_gasket(P("GASKET-EPDM-TOP-COVER.par"), ring=ring)
    cv = make_top_cover(P(f"{DWG}-02-TOP-COVER.par"))
    f = FAST[16]
    _need(P, f["bolt70"], f["nut"], f["washer"])
    asm = _new_asm()
    _occ(asm, gk, "epdm", 0, 0.0, 0)
    _occ(asm, cv, "pph_cover", 0, GASKET_T, 0)
    for (x, z) in _bolt_circle(TF["n"], TF["pcd"]):
        _bolt_set_y(asm, P, 16, f["bolt70"], x, z, GASKET_T + D["cover_t"], -TF["t"])
    return _save_asm(asm, out, f"TOP COVER SET: PPH COVER {int(D['cover_t']*1000)} MM + EPDM GASKET + N7 PLAIN STUB DN{GAS_DN} (duct fused on) + {TF['n']} x M16x70 SS316", "PPH / EPDM / SS316", f"{DWG}-06")


def make_distributor_set(sub_dir, P):
    out = os.path.join(sub_dir, f"{DWG}-07-DISTRIBUTOR-SET.asm")
    if os.path.exists(out):
        return out
    fod, ft, nh, hd, pcd = FLANGE[HDR_DN]
    fl = make_flange(P(f"FLANGE-PPH-DN{HDR_DN}-PN10.par"), HDR_DN)
    gk = make_gasket(P(f"GASKET-EPDM-DN{HDR_DN}-PN10.par"), HDR_DN)
    hdr = make_header(P(f"{DWG}-04-DISTRIBUTOR-HEADER.par"))
    lug = make_support_lug(P("SUPPORT-LUG-PPH-100.par"))
    f = FAST[20]
    _need(P, f["bolt"], f["nut"], f["washer"])
    asm = _new_asm()
    xj = X_JOINT
    _occ(asm, fl, "pph", xj - ft / 2, 0, 0, rz=math.pi / 2)
    _occ(asm, gk, "epdm", xj + GASKET_T, 0, 0, rz=math.pi / 2)
    _occ(asm, fl, "pph", xj + GASKET_T + ft / 2, 0, 0, rz=math.pi / 2)
    _occ(asm, hdr, "pph_internal", 0, 0, 0)
    for (hx, hz) in _bolt_circle(nh, pcd):
        _bolt_set_x(asm, P, 20, f["bolt"], hx, hz, xj + GASKET_T + ft, xj - ft)
    _occ(asm, lug, "pph", R, -PIPE[HDR_DN][0] / 2 - 0.050, 0)
    return _save_asm(asm, out, f"DISTRIBUTOR SET: DN{HDR_DN} HEADER + DN{LAT_DN} LATERALS, INLET FLANGE JOINT DN{HDR_DN} (EPDM GASKET, {nh} x M20x110 SS316)", "PPH / EPDM / SS316", f"{DWG}-07")


# lifting lug plate per the user's 2D profile (11-11-2026): straight edge on the shell, top sloping down outwards, round sling
# hole, rebate at the outer bottom corner.  Local frame: x radial outwards from the shell OD, y up from the plate bottom,
# plate in the XY (radial-vertical) plane, thickness along Z.
LUG = dict(t=0.030, h=0.350, h_out=0.280, w=0.250, rebate_w=0.090, rebate_h=0.120, hole=0.080, hole_x=0.110, hole_y=0.190)


def make_block_lug(out, ro=None):
    """lifting lug PPH plate 30 thick, profile as the user's 2D: 250 radial x 350 at the shell / 280 at the tip, rebate 90 x 120
    at the outer bottom corner, sling hole dia 80 (corner radii = 2D detail).  Top edge at the shell seats under the top flange."""
    def body(part):
        L = LUG
        pts = [(0.0, 0.0), (L["w"] - L["rebate_w"], 0.0), (L["w"] - L["rebate_w"], L["rebate_h"]), (L["w"], L["rebate_h"]),
               (L["w"], L["h_out"]), (0.0, L["h"])]
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        _poly(prof, pts)
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            raise RuntimeError("lug profile not closed")
        part.Models.AddFiniteExtrudedProtrusion(1, [prof], IG_SYM, L["t"])
        for side in (CUT_PLUS, CUT_MINUS):
            _cut(part, 1, [(L["hole_x"], L["hole_y"], L["hole"] / 2)], side)
        return (f"LIFTING LUG PPH PLATE {int(L['w']*1000)}x{int(L['h']*1000)}x{int(L['t']*1000)} SLING HOLE DIA {int(L['hole']*1000)}, UNDER THE TOP FLANGE (2D PROFILE)", "PPH",
                dict(SIZE=f"{int(L['w']*1000)} x {int(L['h']*1000)} x {int(L['t']*1000)} MM"))
    return _gen(out, body)


def make_lug_ear(out):
    """lifting ear PPH 150 x 120 x 20 with dia 30 hole (user video still 11-11-2026: horizontal ear under the bolted top
    flange); local: x 0..0.12 outwards from the shell OD, y 0..0.02, hole 70 from the shell"""
    def body(part):
        _box(part, 3, 0.0, -0.060, 0.150, 0.060, 0.035, IG_LEFT)
        _holes(part, 3, [(0.080, 0.0)], 0.030, IG_LEFT)
        return ("LIFTING EAR PPH 120x150x35 HOLE DIA 30 (UNDER THE TOP FLANGE, BETWEEN THE COVER BOLTS)", "PPH", dict(SIZE="120 x 150 x 35 MM"))
    return _gen(out, body)


def make_lug_gusset(out):
    """vertical gusset PPH 120 x 200 x 15 under the ear, welded to the shell (triangular in the 2D); local y -0.20..0"""
    def body(part):
        _box(part, 3, 0.0, -0.0075, 0.150, 0.0075, 0.200, IG_RIGHT)
        return ("LIFTING EAR GUSSET PPH 150x200x15", "PPH", dict(SIZE="150 x 200 x 15 MM"))
    return _gen(out, body)


def make_lifting_lug_set(sub_dir, P, ro=None):
    """lifting bracket as the user's video still: horizontal PPH ear (hole 30) seated under the top flange ring + vertical
    gusset welded to the shell, extrusion welded all round.  Local: x radial outwards from the shell OD, y 0 = ear bottom."""
    out = os.path.join(sub_dir, f"{DWG}-09-LIFTING-EAR.asm")
    if os.path.exists(out):
        return out
    ear = make_lug_ear(P("LIFTING-EAR-PPH-120x150x35.par"))
    gus = make_lug_gusset(P("LIFTING-EAR-GUSSET-PPH-15.par"))
    asm = _new_asm()
    _occ(asm, ear, "pph", 0, 0, 0)
    _occ(asm, gus, "pph", 0, 0, 0)
    return _save_asm(asm, out, "LIFTING EAR PPH 120x150x35 HOLE 30 UNDER THE TOP FLANGE + GUSSET 150x200x15, EXTRUSION WELDED", "PPH", f"{DWG}-09")


def make_support_grid_set(sub_dir, P):
    """packing support: PPH ring 60x150 on the wall + 3 SS316 RHS 150x50x3 beams along X resting on the ring
    (degasser_check.py: the 20 mm plate alone fails by ~10x).  Local: y 0 = ring bottom, plate sits at y 0.15."""
    out = os.path.join(sub_dir, f"{DWG}-10-SUPPORT-GRID-SET.asm")
    if os.path.exists(out):
        return out
    ring = make_support_ring(P("PACKING-SUPPORT-RING-PPH.par"))
    asm = _new_asm()
    _occ(asm, ring, "pph", 0, 0, 0)
    for z in D["grid_z"]:
        L = 2 * math.sqrt(max((R - 0.035) ** 2 - z ** 2, 0.0))
        beam = make_beam(P(f"SUPPORT-BEAM-SS316-RHS150x50x3-L{int(L*1000)}.par"), L)
        _occ(asm, beam, "ss", 0, 0, z)
    return _save_asm(asm, out, f"PACKING SUPPORT GRID: PPH RING 60x150 + {len(D['grid_z'])} x SS316 RHS 150x50x3 BEAMS", "PPH / SS316", f"{DWG}-10")


# ---------------------------------------------------------------- assembly
def build(project_dir, log=print, final=False):
    t0 = time.time()
    d3 = os.path.join(project_dir, "3D DESIGN")
    parts_dir = os.path.join(d3, "PARTS")
    sub_dir = os.path.join(d3, "SUB ASSEMBLIES")
    for d in (parts_dir, sub_dir, os.path.join(project_dir, "MR"), os.path.join(project_dir, "PROPOSAL")):
        os.makedirs(d, exist_ok=True)
    P = lambda n: os.path.join(parts_dir, n)                             # noqa: E731
    bom = []

    def step(name, fn):
        t = time.time()
        p = fn()
        log(f"  {name:38s} {time.time()-t:5.1f} s")
        return p

    log("generating parts / sub-assemblies")
    shell, shell_items = step("shell fabrication set", lambda: make_shell_set(sub_dir, P, log))
    flanges = {dn: step(f"flange DN{dn}", lambda dn=dn: make_flange(P(f"FLANGE-PPH-DN{dn}-PN10.par"), dn)) for dn in sorted({50, 350, GAS_DN, 500})}
    top_set = step("top cover set", lambda: make_top_cover_set(sub_dir, P))
    mh_set = step("manhole set", lambda: make_manhole_set(sub_dir, P))
    dist_set = step("distributor set", lambda: make_distributor_set(sub_dir, P))
    grid_set = step("support grid set", lambda: make_support_grid_set(sub_dir, P))
    plate = step("screener mesh (SS316 slats)", lambda: make_screener_mesh(P(f"{DWG}-03-SCREENER-MESH.par")))
    bed = step("pall ring bed", lambda: make_bed(P(f"{DWG}-08-PALL-RING-BED.par")))
    ring = step("pall ring", lambda: make_pall_ring(P("PALL-RING-25x25-PP.par")))
    slug = step("support lug", lambda: make_support_lug(P("SUPPORT-LUG-PPH-100.par")))
    nplate = step("name plate", lambda: make_name_plate(P("NAME-PLATE-SS316-184x85.par")))
    r_np = R + course_t(D["name_plate"])
    npmount = step("name plate mounting", lambda: make_name_plate_mount(P("NAME-PLATE-MOUNT-PPH-200x100x10.par")))
    rivet = step("blind rivet", lambda: make_rivet(P("BLIND-RIVET-SS316-4x12.par")))

    log("assembling")
    app = se.connect()
    asm_path = os.path.join(d3, f"{DWG}.asm")
    if se.find_open(asm_path) is not None:
        raise RuntimeError(f"{asm_path} is open in Solid Edge - please close it first")
    asm = app.Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])
    add = lambda path, kind, **kw: _place(asm, path, kind, **kw)       # noqa: E731

    add(shell, None)
    bom.append((1, f"01 SHELL FABRICATION SET PPH {'/'.join(str(int(t*1000)) for a, b, t in D['courses'])} MM (skirt, bottom plate, {len(D['courses'])} rolled courses, top flange ring, {len(D['rings'])} ribs, nozzle pipes - see sub-items)", shell))
    bom += [(q, "    " + d, f) for q, d, f in shell_items]
    for mark, service, dn, direction, h in NOZZLES:
        if mark in ("N2", "N4", "N7"):                                   # N2 outlet: plain pipe straight down, no flange (user 12-11-2026)
            continue
        fod, ft = FLANGE[dn][:2]
        if direction == "-Y":
            add(flanges[dn], "pph", y=ft / 2)
        else:
            y = Y0 + h
            s = -1 if direction[0] == "-" else 1
            if direction[0] == "A":
                th = azimuth(direction)
                c = FACE["A"] - ft / 2
                add(flanges[dn], "pph", x=c * math.cos(th), z=c * math.sin(th), y=y, rx=math.pi / 2, ry=math.pi / 2 - th)
                bom.append((1, f"{mark} {service}: FLANGE PPH DN{dn} PN10 (counter flange, gasket and bolts by piping)", flanges[dn]))
                continue
            c = FACE[direction[1]] - ft / 2
            if direction[1] == "X":
                add(flanges[dn], "pph", x=s * c, y=y, rz=math.pi / 2)
            else:
                add(flanges[dn], "pph", z=s * c, y=y, rx=math.pi / 2)
        bom.append((1, f"{mark} {service}: FLANGE PPH DN{dn} PN10 (counter flange, gasket and bolts by piping)", flanges[dn]))
    drain_set = step("drain blind set", lambda: make_drain_set(sub_dir, P))
    th6 = azimuth(NOZZLES[5][3])
    add(drain_set, None, x=FACE["A"] * math.cos(th6), z=FACE["A"] * math.sin(th6), y=Y0 + NOZZLES[5][4], rx=math.pi / 2, ry=math.pi / 2 - th6)   # local +Y -> azimuth
    bom.append((1, "11 N6 DRAIN BLIND SET DN50 PN10: EPDM gasket + PPH blind flange + 4 x M16x70 SS316 bolt / 2 washers / nut (dummy as the reference N6)", drain_set))
    add(top_set, None, y=Y1)
    bom.append((1, f"06 TOP COVER SET: PPH cover 20 mm with N7 plain exhaust stub DN{GAS_DN} (duct fused on, no flange), EPDM gasket, {TF['n']} x M16x70 SS316 bolt / 2 washers / nut", top_set))
    add(mh_set, None, z=FACE["Z"], y=Y0 + NOZZLES[3][4], rx=math.pi / 2)
    bom.append((1, "05 N4 MANHOLE SET DN500 PN10: PPH flange, EPDM gasket 3 mm, PPH cover with 2 library bridge handles (4 x M8x25 SS316), 20 x M24x120 SS316 bolt / 2 washers / nut", mh_set))
    add(dist_set, None, y=Y0 + NOZZLES[0][4])
    bom.append((1, f"07 DISTRIBUTOR SET: DN{HDR_DN} capped header + DN{LAT_DN} laterals, bolted to the N1 internal flange (EPDM gasket, {FLANGE[HDR_DN][2]} x M20x110 SS316), support lug", dist_set))
    # packing support: grid set (ring + beams) under the bottom screener plate; hold-down plate on 4 lugs
    y_sp = Y0 + D["support_plate"]
    add(grid_set, None, y=y_sp - 0.150)
    bom.append((1, "10 PACKING SUPPORT GRID: PPH ring 60x150 + 3 SS316 RHS 150x50x3 beams", grid_set))
    add(plate, "ss", y=y_sp)
    y_hp = Y0 + D["hold_plate"]
    add(plate, "ss", y=y_hp)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        add(slug, "pph", x=R * math.cos(a), z=R * math.sin(a), y=y_hp - 0.050, ry=-a)
    bom.append((2, f"03 SCREENER MESH SS316 angle ring 50x50x3 + slats 25x3 @ 20 (packing support at {int(D['support_plate']*1000)} / hold-down at {int(D['hold_plate']*1000)})", plate))
    bom.append((4, "SUPPORT LUG PPH 100x100x50 (under the hold-down plate)", slug))
    # pall ring bed (volume body, translucent) + a sample layer of rings on top (reference only)
    add(bed, "bed", y=Y0 + D["bed"][0])
    bom.append((1, f"08 PALL RINGS 25x25 PP, BED {int((D['bed'][1]-D['bed'][0])*1000)} MM ({math.pi*(R-0.005)**2*(D['bed'][1]-D['bed'][0]):.1f} m3) - volume body", bed))
    n_rings = 0
    p = D["ring_pitch"]
    y_top = Y0 + D["bed"][1]
    rows = int((R - 0.06) / (p * 0.866)) + 1
    for j in range(-rows, rows + 1):
        z = j * p * 0.866
        off = (p / 2) if j % 2 else 0.0
        for i in range(-rows - 1, rows + 2):
            x = i * p + off
            if math.hypot(x, z) <= R - 0.06:
                add(ring, "ring", x=x, z=z, y=y_top, ry=math.radians(15 * ((i + j) % 12)))
                n_rings += 1
    bom.append((n_rings, "PALL RING 25x25 PP - sample layer on the bed (reference only, bed volume above)", ring))
    # 8 hybrid lifting lugs (pads 400 high, 45 deg off the nozzle axes)
    ro = R + course_t(D["shell_h"] - 0.1)
    block = step("lifting lug plate", lambda: make_block_lug(P("LIFTING-LUG-PPH-PLATE-250x350x30.par")))
    y_lug = Y1 - TF["t"] - LUG["h"]                                      # lug top against the top flange underside
    t_top = course_t(D["shell_h"] - 0.1)
    pad_top = step("lug doubler pad (top)", lambda: make_repad(P(f"{DWG}-01-10-LUG-PAD-TOP.par"), "LUG TOP", ro, D["lug_pad"]["w"], D["lug_pad"]["h"], t_top, None))
    for a_deg in (45, 135, 225, 315):                                    # 4 diagonals (user 12-11-2026: container fit, lugs inside the box corners)
        a = math.radians(a_deg)
        add(pad_top, "pph", y=y_lug + LUG["h"] - D["lug_pad"]["h"], ry=-a)                        # doubler: top edge at the flange ring
        add(block, "pph", x=(ro + t_top) * math.cos(a), z=(ro + t_top) * math.sin(a), y=y_lug, ry=-a)
    bom.append((4, f"09 LIFTING LUG DOUBLER PAD PPH {int(t_top*1000)} x {int(D['lug_pad']['w']*1000)} x {int(D['lug_pad']['h']*1000)} rolled, fused on the top course under the top flange ring", pad_top))
    bom.append((4, f"09 LIFTING LUG PPH PLATE {int(LUG['w']*1000)}x{int(LUG['h']*1000)}x{int(LUG['t']*1000)} sling hole {int(LUG['hole']*1000)} under the top flange on the 4 diagonals (vertical lift, 4-leg sling)", block))
    # bottom pair of the SAME plate lug, front / back on the bottom course (user 11-11-2026: 4 identical lugs for an even
    # 4-point lift when the tower is loaded horizontally - tower lying on its left side, lugs horizontal both sides)
    y_low = Y0 + D["low_lug_level"]
    t_low = course_t(D["low_lug_level"] + 0.1)
    ro_low = R + t_low
    pad_low = step("lug doubler pad (bottom)", lambda: make_repad(P(f"{DWG}-01-10-LUG-PAD-BOTTOM.par"), "LUG BOTTOM", ro_low, D["lug_pad"]["w"], D["lug_pad"]["h"], t_low, None))
    for a_deg in (45, 135, 225, 315):
        a = math.radians(a_deg)
        add(pad_low, "pph", y=y_low + LUG["h"] - D["lug_pad"]["h"], ry=-a)                        # doubler: top edge at the 1800 rib
        add(block, "pph", x=(ro_low + t_low) * math.cos(a), z=(ro_low + t_low) * math.sin(a), y=y_low, ry=-a)
    bom.append((4, f"09 LIFTING LUG PPH PLATE (same) at {int(D['low_lug_level']*1000)} on the 4 diagonals, top edge under the 1800 rib - bottom set for the horizontal lift", block))
    bom.append((4, f"09 LIFTING LUG DOUBLER PAD PPH {int(t_low*1000)} x {int(D['lug_pad']['w']*1000)} x {int(D['lug_pad']['h']*1000)} rolled, fused on the bottom course under the 1800 rib", pad_low))
    a_np = math.radians(-75)                                                                            # name plate above the N6 drain, between the 315 deg lug and N5
    global NAMEPLATE_PNG
    NAMEPLATE_PNG = os.path.join(project_dir, "PROPOSAL", "NAME_PLATE.png")
    y_np = Y0 + D["name_plate"]
    r_back = r_np + NP["gap"]                                                                           # mounting plate back face
    add(npmount, "pph", x=r_back * math.cos(a_np), z=r_back * math.sin(a_np), y=y_np - (NP["pad_h"] - NP["h"]) / 2, ry=-a_np + math.pi / 2)
    r_face = r_back + NP["pad_t"]
    add(nplate, "nameplate" if os.path.exists(NAMEPLATE_PNG) else "ss", x=r_face * math.cos(a_np), z=r_face * math.sin(a_np), y=y_np, ry=-a_np + math.pi / 2)
    r_riv = r_face + NP["t"]
    for (u, v) in NP_HOLES:                                                                             # u along the plate (tangential), v up
        add(rivet, "ss", x=r_riv * math.cos(a_np) - u * math.sin(a_np), z=r_riv * math.sin(a_np) + u * math.cos(a_np), y=y_np + v, ry=-a_np + math.pi / 2)
    bom.append((1, "NAME PLATE MOUNTING PPH plate 200x100x10 on 2 posts dia 25 fused to the shell (30 stand-off), 4 holes dia 4.2", npmount))
    bom.append((1, "NAME PLATE SS316 184x85x1.5 with the WTT logo and equipment details (artwork PROPOSAL/NAME_PLATE.png), centre 1.6 m above the floor, 4 holes", nplate))
    bom.append((4, "BLIND RIVET SS316 DIA 4 x 12 (name plate fixing)", rivet))

    se.set_custom(asm, description=TITLE, MOC="PPH", DWG_NO=DWG, PROJECT="20FEET-DEG (REFERENCE WTT-0871 WTT-DGT-1M)",
                  SIZE=f"ID {int(D['ID']*1000)} x H 5300 (OA 5700, {int(D['overall_x']*1000)} over flanges)", GAS_DN=str(GAS_DN), GENERATED="degasser_pph.py 12-11-2026")
    se.set_summary(asm, title=TITLE, subject=DWG)
    se.save_as_retry(asm, asm_path)
    se.fit_view()
    log(f"  assembly saved {asm_path}  ({time.time()-t0:.0f} s so far, {asm.Occurrences.Count} occurrences, {n_rings} sample rings)")
    rng = se.part_range(asm)
    log(f"  range (tower axis = Z) X {rng[0]:.3f}..{rng[3]:.3f}  Y {rng[1]:.3f}..{rng[4]:.3f}  Z {rng[2]:.3f}..{rng[5]:.3f}")
    with open(os.path.join(d3, "bom.json"), "w", encoding="utf-8") as f:
        json.dump([dict(qty=q, description=dsc, file=os.path.basename(fp)) for q, dsc, fp in bom], f, indent=1)
    if not final:
        log("  design not final (user 10-11-2026): 2D draft / STEP / MR skipped")
        return asm_path, bom, rng
    try:
        se.export_step(asm, os.path.join(d3, f"{DWG}.stp"))
        log("  STEP exported")
    except Exception as ex:
        log(f"  STEP export failed: {ex}")
    try:
        t = time.time()
        info = se.make_draft(asm_path, os.path.join(d3, f"{DWG}.dft"), os.path.join(d3, f"{DWG}.pdf"),
                             views=("front", "top", "iso"), scale=0.025, dwg_no=DWG, description=TITLE,
                             bom_rows=[(q, dsc, os.path.basename(fp)) for q, dsc, fp in bom])
        log(f"  draft + PDF {time.time()-t:.0f} s -> {info.get('pdf')}")
    except Exception as ex:
        log(f"  draft failed: {ex}")
    try:
        for i in range(1, app.Documents.Count + 1):
            dd = app.Documents.Item(i)
            if str(dd.FullName).lower() == asm_path.lower():
                dd.Activate()
                break
        se.fit_view()
    except Exception:
        pass
    log(f"done in {time.time()-t0:.0f} s")
    return asm_path, bom, rng


def _place(asm, path, kind, x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0):
    occ = se.add_occurrence(asm, path, x, y, z, rx, ry, rz)
    se.rotate_occ(occ, "X", math.pi / 2)        # parts are modelled axis +Y; Solid Edge assemblies show Z up -> stand the tower up
    style(occ, kind, asm)
    return occ


# ---------------------------------------------------------------- documents (MR, proposal) - only when the design is final
def write_mr(project_dir, bom):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "MR"
    ws.append([f"MATERIAL REQUISITION - {TITLE}"])
    ws.append([f"DWG {DWG} | REF WTT-0871 WTT-DGT-1M | HOUSING MOC PPH ROLLING SHEET | {time.strftime('%d-%m-%Y')}"])
    ws.append([])
    ws.append(["S.No", "Description", "MOC", "Size", "Qty", "Unit", "Remarks"])
    for c in ws[4]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    bed_h = D["bed"][1] - D["bed"][0]
    rows = []
    for a, b, t in D["courses"]:
        rows.append((f"PPH ROLLING SHEET {int(t*1000)} MM - shell course {int(a*1000)}-{int(b*1000)}", "PPH", f"{int(t*1000)} MM", round(math.pi * D["ID"] * (b - a) * 1.15, 1), "m2", "15 % cutting allowance"))
    rows += [
        ("PPH SHEET 15 MM (skirt, bottom plate, nozzle stubs, lug doublers)", "PPH", "15 MM", round((math.pi * R ** 2 + math.pi * D["ID"] * D["skirt"] + 8 * 0.16) * 1.15, 1), "m2", ""),
        ("PPH SHEET 20 MM (top flange ring, top cover, 2 screener plates)", "PPH", "20 MM", round((2 * math.pi * (TF["od"] / 2) ** 2 + 2 * math.pi * R ** 2) * 1.15, 1), "m2", "screener plates perforated dia 8"),
        ("PPH PLATE 30 MM (2 lifting lugs 250x350 profile per 2D, sling hole 80)", "PPH", "30 MM", 2, "No", "vertical lift, under the top flange"),
        ("PPH PLATE 30 MM (2 more lifting lugs 250x350, same profile, bottom pair at 1000)", "PPH", "30 MM", 2, "No", "horizontal 4-point lift"),
        ("PPH SHEET 20 MM (base mounting ring ID 2000 x OD 2210, 8 holes dia 18)", "PPH", "20 MM", 1, "No", "foundation"),
        ("PPH SHEET 15 MM (8 base support ribs, triangular gusset 90x150)", "PPH", "15 MM", 8, "No", "skirt to base ring"),
        ("SS316 THREADED ROD M16 x 200 + WASHER + NUT (foundation anchors)", "SS316", "M16x200", 8, "Set", "30 mm projection"),
        ("PPH STIFFENER RING 60 x 30", "PPH", "60x30 MM", round(3 * math.pi * (D["ID"] + 0.06), 1), "m", "3 rings"),
        ("PPH SUPPORT RING 60 x 150", "PPH", "60x150 MM", round(math.pi * (D["ID"] - 0.06), 1), "m", "under the packing support plate"),
        ("BRIDGE HANDLE 139 x 41 (library CABINET_U_HANDLE), black, + 4 x M8x25 SS316 screws, 4 x M8 SS inserts in the cover", "PA / SS316", "139 MM", 2, "No", "manhole cover"),
        ("PPH PIPE DN350 (N1 stub incl. internal length, distributor header, N5 overflow stub, N2 outlet incl. 250 internal stand pipe)", "PPH", "DN350 PN10", 3.4, "m", "N2 stand pipe = water seal / store in the sump"),
        ("PPH PIPE DN100 (distributor laterals, capped ends)", "PPH", "DN100 PN10", 7.0, "m", "spray holes dia 12 underside @ 100"),
        (f"PPH PIPE DN{GAS_DN} (N3 flue gas stub, N7 exhaust stub - plain end for the duct)", "PPH", f"DN{GAS_DN}", 0.6, "m", ""),
        ("PPH PIPE DN50 (N6 drain stub)", "PPH", "DN50 PN10", 0.2, "m", ""),
        ("PPH FLANGE DN50 PN10 FULL FACE + PPH BLIND FLANGE DN50 + EPDM GASKET", "PPH / EPDM", "DN50", 1, "Set", "N6 drain closed with a dummy"),
        ("PPH FLANGE DN350 PN10 FULL FACE", "PPH", "DN350", 4, "No", "N1 outside, N1 internal joint (2), N5; N2 outlet is a plain pipe"),
        (f"PPH FLANGE DN{GAS_DN} PN10 FULL FACE", "PPH", f"DN{GAS_DN}", 1, "No", "N3 (N7 exhaust is a plain stub)"),
        ("PPH FLANGE DN500 PN10 FULL FACE", "PPH", "DN500", 1, "No", "N4 manhole"),
        ("PPH BLIND FLANGE DN500 PN10 (MANHOLE COVER), 20 x DIA 26 PCD 620, 4 x M8 inserts", "PPH", "DN500 x 40 THK", 1, "No", "N4"),
        ("PALL RINGS 25 x 25 PP", "PP", "25x25 MM", round(math.pi * (R - 0.005) ** 2 * bed_h, 1), "m3", f"bed {int(bed_h*1000)} high"),
        ("SS316 RHS 150x50x3 (packing support beams)", "SS316", "150x50x3", round(sum(2 * math.sqrt((R - 0.035) ** 2 - z ** 2) for z in D["grid_z"]), 1), "m", "3 beams"),
        ("SS316 FLAT 25x3 (screener slats, 2 x 95) + SS316 ANGLE 50x50x3 (2 rings)", "SS316", "25x3 / 50x50x3", 2, "Set", "screener meshes"),
        ("SUPPORT LUG PPH 100x100x50", "PPH", "100x100x50", 5, "No", "4 under the hold-down plate, 1 under the header"),
        (f"EPDM FULL FACE GASKET TOP COVER ID {int(D['ID']*1000)} x OD {int(TF['od']*1000)} x 3 MM, {TF['n']} HOLES", "EPDM", "3 MM", 1, "No", "top cover"),
        ("EPDM FULL FACE GASKET DN500 PN10 3 MM", "EPDM", "DN500", 1, "No", "N4 manhole"),
        ("EPDM FULL FACE GASKET DN350 PN10 3 MM", "EPDM", "DN350", 1, "No", "N1 internal flange / distributor"),
        ("HEX BOLT M16 x 70 SS316", "SS316", "M16x70", TF["n"] + 4, "No", "top cover 32 + drain dummy 4"),
        ("HEX NUT M16 SS316", "SS316", "M16", TF["n"] + 4, "No", "cover, drain"),
        ("PLAIN WASHER M16 SS316", "SS316", "M16", 2 * (TF["n"] + 4), "No", ""),
        ("HEX BOLT M20 x 110 SS316", "SS316", "M20x110", 16, "No", "distributor flange joint DN350 (grip 83 + washers + nut = 105, 5 mm projection)"),
        ("HEX NUT M20 SS316", "SS316", "M20", 16, "No", "distributor joint"),
        ("PLAIN WASHER M20 SS316", "SS316", "M20", 32, "No", ""),
        ("NAME PLATE SS316 184 x 85 x 1.5 etched + PPH MOUNTING PLATE 200x100x10 ON 2 POSTS DIA 25 + 4 SS316 BLIND RIVETS DIA 4 x 12", "SS316 / PPH", "184x85", 1, "Set", "1.6 m above the floor"),
        ("PPH SHEET 10 / 15 MM (4 lifting lug doubler pads 350 x 450, rolled)", "PPH", "10 / 15 MM", 4, "No", "under the 4 lifting lugs"),
        ("HEX BOLT M24 x 130 SS316", "SS316", "M24x120", 20, "No", "N4 manhole set"),
        ("HEX NUT M24 SS316", "SS316", "M24", 20, "No", "N4 manhole set"),
        ("PLAIN WASHER M24 SS316", "SS316", "M24", 40, "No", "N4 manhole set"),
        ("EPDM GASKET 3 MM + SS316 FASTENERS for N1, N3, N5 counter flanges", "EPDM / SS316", "PN10", 1, "Set", "by piping; N2 outlet pipe and N7 exhaust duct fused on the plain stubs"),
        ("PPH WELD PAD 15 MM 730 x 730 ROLLED, hole 532 (N3, N4)", "PPH", "15 MM", 2, "No", ""),
        ("NAME PLATE SS316 184 x 85", "SS316", "184x85x1.5", 1, "No", ""),
    ]
    for i, r in enumerate(rows, 1):
        ws.append([i, *r])
    ws.column_dimensions["B"].width = 78
    for col, w in zip("ACDEFG", (6, 12, 16, 10, 7, 40)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=5):
        row[1].alignment = Alignment(wrap_text=True)
    ws2 = wb.create_sheet("Nozzle schedule")
    ws2.append(["Mark", "Service", "DN", "Flange", "Direction", "Centre height from shell bottom (mm)", "Flange face"])
    for mark, service, dn, direction, h in NOZZLES:
        face = {"+Y": "top of the exhaust stub, 250 above the shell top flange", "-Y": "150 below the shell bottom (floor level)"}.get(
            direction) or f"{int(FACE['A' if direction[0] == 'A' else direction[1]]*1000)} from the tower axis" + (f" at {direction[1:]} deg" if direction[0] == "A" else f" ({int(FACE[direction[1]]*2000)} overall)")
        ws2.append([mark, service, f"DN{dn}", "PN10 full face PPH", {"-X": "left", "+X": "right", "+Z": "front", "-Z": "back", "+Y": "top", "-Y": "bottom"}[direction],
                    "" if h is None else int(h * 1000), face])
    ws2.column_dimensions["B"].width = 30
    ws2.column_dimensions["G"].width = 50
    ws3 = wb.create_sheet("3D BOM")
    ws3.append(["Qty", "Description", "3D file"])
    for q, dsc, fp in bom:
        ws3.append([q, dsc, os.path.basename(fp)])
    ws3.column_dimensions["B"].width = 110
    ws3.column_dimensions["C"].width = 40
    out = os.path.join(project_dir, "MR", f"{DWG}-MR.xlsx")
    wb.save(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("C:\\Users\\Administrator\\Desktop\\ST8 3d\\AI-DESIGNS", "Degasser-Design", "20FEET-DEG"))
    ap.add_argument("--final", action="store_true", help="design finalized: also generate 2D draft + PDF, STEP and MR")
    a = ap.parse_args()
    asm_path, bom, rng = build(a.out, final=a.final)
    if a.final:
        print("MR:", write_mr(a.out, bom))
    print("ASM:", asm_path)


if __name__ == "__main__":
    main()
