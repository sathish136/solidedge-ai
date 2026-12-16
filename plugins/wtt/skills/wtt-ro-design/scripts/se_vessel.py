"""Generate Protec Arisawa 8" side-port pressure vessels to the datasheet dimensions with ONLY the
side ports a WTT vessel-arrangement drawing asks for (port codes such as 1F3F5E7D, 1E5D, 1D5D).

Datasheets (W.T.T INDIA - PV/24/0922, 20/06/2024, shell length code -6, dimensions in mm):
  PRO-8-450-SP-6  105973  L 6572  P1 6274  body 211.5  max bell 262  side port face 149 from axis  75 kg
  PRO-8-600-SP-6  105974  L 6580  P1 6274  body 214    max bell 265  side port face 152            99 kg
  BPV-8-1000-SP-6 105971  L 6645  P1 6274  body 220    max bell 283  side port face 162           131 kg
  PRO-8-1500-SP-6 105972  L 6720  P2 6223  body 233    max bell 315  side port face 177           190 kg
Side port sizes: D = 1.5" grooved (OD 48.3), E = 2" (60.3), F = 2.5" (73.0); bell length ~400;
permeate port 1" NPT in each head.  Port numbering (Protec): feed end 1 bottom / 2 left / 3 top /
4 right, concentrate end 5 bottom / 6 left / 7 top / 8 right.

Part coordinates follow the WTT library vessels: axis = part Y (centred, y in -L/2..+L/2, feed end
at -Y), vertical ports along part Z (1/5 at -Z, 3/7 at +Z), horizontal ports along part X.
Body = one revolved half-section on the XY plane (bells, cones, body, permeate bosses); each side
port = a cylinder extruded from the XY plane (igLeft grows -Z, igRight +Z) or from the YZ plane
for horizontal ports (igLeft grows -X).  Plane mapping verified 04-11-2026 (probe_planes.py).
"""
import math
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se

PROTEC = {
    450: dict(model="PRO-8-450-SP", drawing="105973", L=6.572, port_cc=6.274, body=0.2115, bell=0.262, off=0.149, kg=75),
    600: dict(model="PRO-8-600-SP", drawing="105974", L=6.580, port_cc=6.274, body=0.214, bell=0.265, off=0.152, kg=99),
    1000: dict(model="BPV-8-1000-SP", drawing="105971", L=6.645, port_cc=6.274, body=0.220, bell=0.283, off=0.162, kg=131),
    1500: dict(model="PRO-8-1500-SP", drawing="105972", L=6.720, port_cc=6.223, body=0.233, bell=0.315, off=0.177, kg=190),
}
PORT_OD = {"D": 0.0483, "E": 0.0603, "F": 0.0730}          # ASME grooved pipe OD per port letter: D = DN40, E = DN50, F = DN65
PORT_DN = {"D": 40, "E": 50, "F": 65}
GROOVE_A, GROOVE_B, GROOVE_D = 0.0159, 0.0238, 0.0022        # AWWA C606 groove: from the end, groove end, depth (as the library GP parts)
BELL_LEN, CONE_LEN = 0.40, 0.10
BOSS_R, BOSS_LEN = 0.024, 0.020                              # permeate port boss (1" NPT) inside the recessed head, 11 mm short of the end
PORT_R, PORT_DEPTH = 0.0167, 0.026                           # 1" NPT female port in the boss (OD 33.4), 26 deep: hose connector / sampling collar thread in
BOSS_FACE_IN = 0.011                                         # boss face to the vessel end (L/2 - BOSS_FACE_IN from the centre)
HEAD_RECESS_R, HEAD_RECESS = 0.103, 0.031                    # datasheet: CBORE dia 206 x 31 deep at each head
# port number -> (end sign along Y, direction axis, direction sign)
PORT_DIR = {1: (-1, "z", -1), 2: (-1, "x", -1), 3: (-1, "z", 1), 4: (-1, "x", 1),
            5: (1, "z", -1), 6: (1, "x", -1), 7: (1, "z", 1), 8: (1, "x", 1)}


def parse_code(code):
    """'1F3F5E7D' -> [(1,'F'), (3,'F'), (5,'E'), (7,'D')]"""
    pairs = re.findall(r"([1-8])\s*([DEF])", str(code).upper())
    if not pairs:
        raise ValueError(f"vessel port code not understood: {code}")
    return [(int(n), l) for n, l in pairs]


def port_geometry(psi, code, elements=6):
    """Analytic ports of a generated vessel (part coords): list of dict(no, letter, dn, c, n, r)."""
    ds = PROTEC[int(psi)]
    ports = []
    for no, letter in parse_code(code):
        end, ax, sgn = PORT_DIR[no]
        y = end * ds["port_cc"] / 2
        c = [0.0, y, 0.0]
        n = [0.0, 0.0, 0.0]
        idx = 0 if ax == "x" else 2
        c[idx] = sgn * ds["off"]
        n[idx] = float(sgn)
        ports.append(dict(no=no, letter=letter, dn=PORT_DN[letter], c=tuple(c), n=tuple(n), r=PORT_OD[letter] / 2))
    return ports


def _add_finite(part, prof, side, depth):
    """Add a port cylinder to the vessel body.  `Model.ExtrudedProtrusions.AddFinite` cannot take the
    profile array through pywin32 (every SafeArray flavour fails), but a second
    `Models.AddFiniteExtrudedProtrusion` merges into the existing body (probe 04-11-2026: Models.Count
    stays 1 and the range grows by the port)."""
    part.Models.AddFiniteExtrudedProtrusion(1, [prof], side, depth)
    if part.Models.Count != 1:
        raise RuntimeError("port did not merge into the vessel body")


def _grooved_port(part, ax, sgn, y, r, depth, r_body):
    """Side port as a revolved stub with the AWWA C606 groove (as the library groove pipes): the half profile
    lies on the YZ plane (vertical ports, axis along Z at Y = y) or the XY plane (horizontal ports, axis along
    X), revolved 360 deg about the port axis; merges into the body like the extrusions. False when the revolve
    is refused (caller falls back to a plain cylinder)."""
    try:
        if ax == "z":
            prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(2))      # YZ: sketch x -> Y, y -> Z
            def P(rad, along):                                                        # (radius, distance along the axis)
                return (y + rad, sgn * along)
        else:
            prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))      # XY: sketch x -> X, y -> Y
            def P(rad, along):
                return (sgn * along, y + rad)
        a0 = r_body - 0.03                                                            # start inside the shell wall
        f = depth                                                                     # port face
        g1, g2 = f - GROOVE_B, f - GROOVE_A                                           # groove from g1 to g2 (nearer the face)
        pts = [P(0.0, a0), P(r, a0), P(r, g1), P(r - GROOVE_D, g1), P(r - GROOVE_D, g2), P(r, g2), P(r, f), P(0.0, f)]
        n = len(pts)
        ls = [prof.Lines2d.AddBy2Points(*pts[i], *pts[(i + 1) % n]) for i in range(n)]
        for i in range(n):
            prof.Relations2d.AddKeypoint(ls[i], se.IG_LINE_END, ls[(i + 1) % n], se.IG_LINE_START, True)
        axis = prof.SetAxisOfRevolution(ls[n - 1])                                   # the closing line on the port axis
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            return False
        before = part.Models.Count
        part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, se.IG_LEFT, 2 * math.pi)
        return part.Models.Count == before
    except Exception:
        return False


def vessel_name(psi, code, elements=6):
    return f"PROTEC_PV_{int(psi)}PSI_{str(code).upper()}_{elements}E"


def make_vessel(out_path, psi, code, elements=6, description=None):
    """Generate the vessel part at out_path (cached by file name). Returns the path."""
    if os.path.exists(out_path):
        return out_path
    psi = int(psi)
    ds = PROTEC[psi]
    code = str(code).upper()
    L, rb, rbell = ds["L"], ds["body"] / 2, ds["bell"] / 2
    app = se.connect()
    part = app.Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
    try:
        part.ModelingMode = se.SE_MODE_ORDERED
        # ---- body: half section on plane 1 (sketch x -> X = radius, sketch y -> Y = axis), revolved about Y
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        h = L / 2
        hr, rr = HEAD_RECESS, HEAD_RECESS_R
        # half section: permeate boss out of the recessed head (CBORE 206 x 31), bell, cone, body, and the same at the other end
        # 1" NPT permeate port bored into each boss (PORT_R x PORT_DEPTH, user 06-11-2026: fittings thread INTO the port)
        bf = -h - BOSS_LEN + hr                                  # boss face, feed end (L/2 - 11 mm from the centre)
        pts = [(0.0, bf + PORT_DEPTH), (PORT_R, bf + PORT_DEPTH), (PORT_R, bf), (BOSS_R, bf), (BOSS_R, -h + hr), (rr, -h + hr), (rr, -h), (rbell, -h),
               (rbell, -h + BELL_LEN), (rb, -h + BELL_LEN + CONE_LEN), (rb, h - BELL_LEN - CONE_LEN), (rbell, h - BELL_LEN),
               (rbell, h), (rr, h), (rr, h - hr), (BOSS_R, h - hr), (BOSS_R, -bf), (PORT_R, -bf), (PORT_R, -bf - PORT_DEPTH), (0.0, -bf - PORT_DEPTH)]
        lines = prof.Lines2d
        n = len(pts)
        ls = [lines.AddBy2Points(*pts[i], *pts[(i + 1) % n]) for i in range(n)]
        for i in range(n):
            prof.Relations2d.AddKeypoint(ls[i], se.IG_LINE_END, ls[(i + 1) % n], se.IG_LINE_START, True)
        axis = prof.SetAxisOfRevolution(ls[n - 1])            # the closing line on x = 0
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            raise RuntimeError("vessel profile invalid")
        part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, se.IG_LEFT, 2 * math.pi)
        if part.Models.Count < 1:
            raise RuntimeError("vessel body not created")
        model = part.Models.Item(1)
        # ---- side ports: ASME grooved stubs from the shell to the port face (revolved with the groove; plain cylinder fallback)
        made = []
        for p in port_geometry(psi, code, elements):
            end, ax, sgn = PORT_DIR[p["no"]]
            y = p["c"][1]
            depth = ds["off"]
            r = p["r"]
            if not _grooved_port(part, ax, sgn, y, r, depth, rb):
                if ax == "z":
                    pp = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))     # XY plane: x->X, y->Y
                    pp.Circles2d.AddByCenterRadius(0.0, y, r)
                else:
                    pp = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(2))     # YZ plane: x->Y, y->Z
                    pp.Circles2d.AddByCenterRadius(y, 0.0, r)
                side = se.IG_LEFT if sgn < 0 else se.IG_RIGHT                            # igLeft grows -Z (plane 1) / -X (plane 2)
                if pp.End(se.IG_PROFILE_CLOSED) != 0:
                    raise RuntimeError("port profile invalid")
                _add_finite(part, pp, side, depth)
            made.append(f"{p['no']}{p['letter']}")
        # ---- a shallow groove ring near each port face is omitted (cosmetic); properties
        desc = description or f"PRESSURE VESSEL PROTEC {ds['model']}-{elements} {psi} PSI 8IN {code}"
        se.set_custom(part, description=desc, MOC="FRP", MODEL=f"{ds['model']}-{elements}", PSI=str(psi),
                      PORTS=code, PORT_LIST="".join(made), LENGTH_MM=str(int(round(L * 1000))),
                      PORT_CC_MM=str(int(round(ds["port_cc"] * 1000))), BODY_DIA_MM=str(ds["body"] * 1000),
                      BELL_DIA_MM=str(int(round(ds["bell"] * 1000))), PORT_FACE_MM=str(int(round(ds["off"] * 1000))),
                      WEIGHT_KG=str(ds["kg"]), DATASHEET=f"Protec {ds['drawing']} A1 (W.T.T INDIA PV/24/0922)",
                      SHAPE="GENERATED FROM DATASHEET")
        se.set_summary(part, title=desc)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        se.save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


def make_ring(out_path, r_in, r_out, width, description="VESSEL STRAP", moc="SS316"):
    """Thin ring (vessel strap / 'belt') revolved about part Y, centred at the origin."""
    if os.path.exists(out_path):
        return out_path
    app = se.connect()
    part = app.Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
    try:
        part.ModelingMode = se.SE_MODE_ORDERED
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
        h = width / 2
        pts = [(0.0, -h), (r_in, -h), (r_out, -h), (r_out, h), (r_in, h), (0.0, h)]
        n = len(pts)
        ls = [prof.Lines2d.AddBy2Points(*pts[i], *pts[(i + 1) % n]) for i in range(n)]
        for i in range(n):
            prof.Relations2d.AddKeypoint(ls[i], se.IG_LINE_END, ls[(i + 1) % n], se.IG_LINE_START, True)
        axis = prof.SetAxisOfRevolution(ls[n - 1])
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            raise RuntimeError("ring profile invalid")
        part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, se.IG_LEFT, 2 * math.pi)
        se.set_custom(part, description=description, MOC=moc, SHAPE="GENERATED",
                      SIZE=f"ID{int(round(2*r_in*1000))} W{int(round(width*1000))} T{int(round((r_out-r_in)*1000))}")
        se.set_summary(part, title=description)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        se.save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


# Protec GA PV/24/0922 end view: vessel axis -> saddle base (support top) 121 +-1, strap screws (14, M8 x 70) at 229 pitch
# through the saddle wings (12) and the support (grip 5-15), strap assembly (13) over the vessel with a lug + nut on each wing
SADDLE_AXIS_TO_BASE = 0.121
SADDLE_HOLES = 0.229
SADDLE_W, SADDLE_L = 0.260, 0.051          # over the wings (holes + 15 mm edge each side) x along the axis (side view "51")
SADDLE_WING = 0.025                        # wing thickness on the support
SADDLE_HORN_X = 0.085                      # cradle horn tip (half width) on the body
STRAP_W, STRAP_T = 0.030, 0.003            # strap assembly (4080800) SS316L band
STRAP_LUG = 0.016                          # strap end lug on the wing, M8 through


def _section_part(out_path, polys, width, description, moc, size):
    """Part from closed cross-section polygons (part X / Z = across / up) extruded symmetric along part Y (the vessel axis,
    as the vessel parts, so R_UP places it on a vessel)."""
    app = se.connect()
    part = app.Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
    try:
        part.ModelingMode = se.SE_MODE_ORDERED
        for k, pts in enumerate(polys):
            prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(3))      # XZ: sketch x -> X, y -> Z
            n = len(pts)
            ls = [prof.Lines2d.AddBy2Points(*pts[i], *pts[(i + 1) % n]) for i in range(n)]
            for i in range(n):
                prof.Relations2d.AddKeypoint(ls[i], se.IG_LINE_END, ls[(i + 1) % n], se.IG_LINE_START, True)
            if prof.End(se.IG_PROFILE_CLOSED) != 0:
                raise RuntimeError(f"{description}: section {k} invalid")
            part.Models.AddFiniteExtrudedProtrusion(1, [prof], se.IG_SYMMETRIC, width)
        se.set_custom(part, description=description, MOC=moc, SHAPE="GENERATED", SIZE=size)
        se.set_summary(part, title=description)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        se.save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


def _arc(r, a0, a1, n):
    return [(r * math.cos(a0 + (a1 - a0) * i / n), r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def saddle_geometry(r_body):
    """Saddle / strap levels in vessel coordinates (axis at the origin, z up)."""
    zb = -SADDLE_AXIS_TO_BASE
    return dict(z_base=zb, z_wing=zb + SADDLE_WING, z_lug=zb + SADDLE_WING + STRAP_LUG, x_screw=SADDLE_HOLES / 2)


def make_saddle(out_path, r_body):
    """Protec support saddle (4080174, TPR): base 121 below the axis, cradle to the body up to the horns, flat wings each
    side with the 229-pitch strap screw holes."""
    if os.path.exists(out_path):
        return out_path
    g = saddle_geometry(r_body)
    hw, xw = SADDLE_W / 2, SADDLE_HOLES / 2 - 0.0145          # wing from the horn foot out to the edge
    xh = min(SADDLE_HORN_X, 0.8 * r_body)
    zh = -math.sqrt(r_body ** 2 - xh ** 2)
    ah = math.atan2(zh, xh)
    cradle = _arc(r_body, ah, -math.pi - ah, 24)                # right horn tip -> under the body -> left horn tip
    pts = [(-hw, g["z_base"]), (hw, g["z_base"]), (hw, g["z_wing"]), (xw, g["z_wing"])] + cradle + [(-xw, g["z_wing"]), (-hw, g["z_wing"])]
    return _section_part(out_path, [pts], SADDLE_L, "PRESSURE VESSEL SUPPORT SADDLE (PROTEC 4080174)", "THERMOPLASTIC RUBBER",
                         f"{int(SADDLE_W*1000)}x{int(SADDLE_L*1000)} AXIS-BASE 121 HOLES 229 BODY D{int(round(r_body*2000))}")


def make_strap(out_path, r_body):
    """Protec strap assembly (4080800): SS band over the vessel and down both sides to a lug on each saddle wing, where the
    M8 strap screw comes up through the support and the saddle (nut on the lug)."""
    if os.path.exists(out_path):
        return out_path
    g = saddle_geometry(r_body)
    ri, ro = r_body + 0.0005, r_body + 0.0005 + STRAP_T
    xl = SADDLE_HOLES / 2 + 0.010                               # lug outer edge (hole at 114.5)
    zw, zl = g["z_wing"], g["z_lug"]
    outer = _arc(ro, 0.0, math.pi, 48)
    inner = _arc(ri, math.pi, 0.0, 48)
    pts = ([(xl, zw), (xl, zl), (ro, zl)] + outer + [(-ro, zl), (-xl, zl), (-xl, zw), (-ri, zw)] + inner + [(ri, zw)])
    return _section_part(out_path, [pts], STRAP_W, f"PRESSURE VESSEL STRAP ASSEMBLY M8 (PROTEC 4080800) ID{int(round(r_body*2000))}",
                         "SS316L", f"ID{int(round(r_body*2000))} W30 T3 HOLES 229")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="generate a Protec vessel part to the datasheet with the given ports")
    ap.add_argument("psi", type=int)
    ap.add_argument("code")
    ap.add_argument("--out", required=True, help="output folder")
    a = ap.parse_args()
    p = make_vessel(os.path.join(a.out, vessel_name(a.psi, a.code) + ".par"), a.psi, a.code)
    print("written", p)
    for q in port_geometry(a.psi, a.code):
        print(f"  port {q['no']}{q['letter']} DN{q['dn']} c={q['c']} n={q['n']}")
