"""pv_part2 (08-12-2026): RO pressure-vessel part generator with EVERY sketch fully constrained when it is made
(user rule: no blue sketches). Body + ports + bores (pv_vessel geometry) constrained before anything else is added;
saddle and strap sections drawn with real arcs, H/V, arc centres on the vessel axis, driving dimensions to the
part's own Right / Top planes; bolts = one revolve per bolt on the saddle plane (follows the saddle plane distance).
Superseded for new parts by pv_part3.py (geometric relations, mirror / pattern); pv_part3 imports the helpers below.
python pv_part2.py <3D MODEL> <psi> <code> [<psi> <code> ...]"""
import sys, os, math, time, json, traceback
sys.path.insert(0, r"C:\Users\Administrator\Documents\api\skid")
sys.path.insert(0, r"C:\Users\Administrator\.claude\skills\wtt-ro-design\scripts")
import pythoncom
from win32com.client import dynamic
import se_vessel as sv
import se_common as se
import pv_vessel, pv_part
S, E = 0, 1                 # line start / end
AC, AS, AE = 0, 1, 2        # arc centre / start / end
TOL = 1e-7
BOLT_ACROSS = 0.1145
HEAD, SHANK, NUT = (-0.1563, -0.1510), (-0.1510, -0.0710), (-0.0860, -0.0795)
R_HEAD, R_SHANK = 0.0075, 0.0038


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def app_():
    return dynamic.Dispatch(pythoncom.GetActiveObject("SolidEdge.Application").QueryInterface(pythoncom.IID_IDispatch))


def proj_vh(prof, part):
    pv = ph = None
    for i in (1, 2, 3):
        try:
            g = dynamic.Dispatch(prof.ProjectRefPlane(part.RefPlanes.Item(i)))
            a = g.GetStartPoint(); b = g.GetEndPoint()
        except Exception:
            continue
        if abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) > 1e-9: pv = pv or g
        elif abs(a[1] - b[1]) < 1e-9 and abs(a[0] - b[0]) > 1e-9: ph = ph or g
    if pv is None or ph is None:
        raise RuntimeError("reference planes not projected")
    return pv, ph


def dim(D, l):
    d = D.AddLength(l); d.Constraint = True
    return d


def anchor(prof, obj, kp, x, y, pv, ph):
    """Fix keypoint kp of obj at (x, y): PointOn the projected plane when it lies on it, else a construction line
    from the plane with a driving length."""
    R, D, L = prof.Relations2d, prof.Dimensions, prof.Lines2d
    px = pv.GetStartPoint()[0]; py = ph.GetStartPoint()[1]
    if abs(x - px) < TOL:
        R.AddPointOn(obj, kp, pv)
    else:
        ch = L.AddBy2Points(px, y, x, y); prof.ToggleConstruction(ch)
        R.AddHorizontal(ch); R.AddPointOn(ch, S, pv); R.AddKeypoint(ch, E, obj, kp, True); dim(D, ch)
    if abs(y - py) < TOL:
        R.AddPointOn(obj, kp, ph)
    else:
        cv = L.AddBy2Points(x, py, x, y); prof.ToggleConstruction(cv)
        R.AddVertical(cv); R.AddPointOn(cv, S, ph); R.AddKeypoint(cv, E, obj, kp, True); dim(D, cv)


def constrain_loop(part, prof, lines, add_keypoints=False):
    """Closed loop of lines (last = revolve axis): H/V where the line is H/V, length on every line (an all-H/V loop
    skips one H and one V length - the loop closure gives them), axis start anchored to the part planes."""
    R, D = prof.Relations2d, prof.Dimensions
    n = len(lines)
    if add_keypoints:
        for i in range(n):
            R.AddKeypoint(lines[i], E, lines[(i + 1) % n], S, True)
    kind = []
    for l in lines:
        a = l.GetStartPoint(); b = l.GetEndPoint()
        if abs(a[1] - b[1]) < TOL: R.AddHorizontal(l); kind.append("H")
        elif abs(a[0] - b[0]) < TOL: R.AddVertical(l); kind.append("V")
        else: kind.append("S")
    skip = set()
    if "S" not in kind:
        skip.add(n - 1 if kind[-1] == "V" else kind.index("V"))
        skip.add(n - 1 if kind[-1] == "H" else kind.index("H"))
    for i, l in enumerate(lines):
        if i not in skip: dim(D, l)
    pv, ph = proj_vh(prof, part)
    ax = lines[-1]; s = ax.GetStartPoint()
    anchor(prof, ax, S, s[0], s[1], pv, ph)
    return len(lines), len(lines) - len(skip)


def constrain_feature_loop(part, f):
    n, profs = f.GetProfiles(); p = dynamic.Dispatch(profs[0])
    lines = [p.Lines2d.Item(k) for k in range(1, p.Lines2d.Count + 1)]
    return constrain_loop(part, p, lines)


def constrain_feature_circle(part, f):
    n, profs = f.GetProfiles(); p = dynamic.Dispatch(profs[0])
    c = p.Circles2d.Item(1); x, y = c.GetCenterPoint()[:2]
    pv, ph = proj_vh(p, part)
    anchor(p, c, 0, x, y, pv, ph)
    d = p.Dimensions.AddCircularDiameter(c); d.Constraint = True
    return round(2 * c.Radius * 1000, 1)


def saddle_profile(part, pl, rb):
    g = sv.saddle_geometry(rb)
    hw, xw = sv.SADDLE_W / 2, sv.SADDLE_HOLES / 2 - 0.0145
    xh = min(sv.SADDLE_HORN_X, 0.8 * rb); zh = -math.sqrt(rb ** 2 - xh ** 2)
    zb, zw = g["z_base"], g["z_wing"]
    prof = part.ProfileSets.Add().Profiles.Add(pl)
    L, A, R, D = prof.Lines2d, prof.Arcs2d, prof.Relations2d, prof.Dimensions
    K = lambda a, i, b, j: R.AddKeypoint(a, i, b, j, True)
    l1 = L.AddBy2Points(-hw, zb, hw, zb); l2 = L.AddBy2Points(hw, zb, hw, zw); l3 = L.AddBy2Points(hw, zw, xw, zw)
    l4 = L.AddBy2Points(xw, zw, xh, zh)
    a = A.AddByCenterStartEnd(0.0, 0.0, -xh, zh, xh, zh)
    l5 = L.AddBy2Points(-xh, zh, -xw, zw); l6 = L.AddBy2Points(-xw, zw, -hw, zw); l7 = L.AddBy2Points(-hw, zw, -hw, zb)
    K(l1, E, l2, S); K(l2, E, l3, S); K(l3, E, l4, S); K(l4, E, a, AE); K(a, AS, l5, S); K(l5, E, l6, S); K(l6, E, l7, S); K(l7, E, l1, S)
    for l in (l1, l3, l6): R.AddHorizontal(l)
    for l in (l2, l7): R.AddVertical(l)
    pv, ph = proj_vh(prof, part)
    R.AddPointOn(a, AC, pv); R.AddPointOn(a, AC, ph)                 # cradle centre = vessel axis
    d = D.AddRadius(a); d.Constraint = True
    for l in (l1, l2, l7, l3, l6, l4, l5): dim(D, l)
    cv = L.AddBy2Points(0.0, 0.0, 0.0, zb); prof.ToggleConstruction(cv)  # axis -> saddle base (121)
    R.AddVertical(cv); K(cv, S, a, AC); R.AddPointOn(cv, E, l1); dim(D, cv)
    ch = L.AddBy2Points(0.0, zb, hw, zb); prof.ToggleConstruction(ch)    # centre of base -> right edge (130)
    K(ch, S, cv, E); K(ch, E, l1, E); dim(D, ch)
    if prof.End(1) != 0: raise RuntimeError("saddle profile invalid")
    return prof


def strap_profile(part, pl, rb):
    g = sv.saddle_geometry(rb)
    ri, ro = rb + 0.0005, rb + 0.0005 + sv.STRAP_T
    xl = sv.SADDLE_HOLES / 2 + 0.010
    zw, zl = g["z_wing"], g["z_lug"]
    prof = part.ProfileSets.Add().Profiles.Add(pl)
    L, A, R, D = prof.Lines2d, prof.Arcs2d, prof.Relations2d, prof.Dimensions
    K = lambda a, i, b, j: R.AddKeypoint(a, i, b, j, True)
    s1 = L.AddBy2Points(xl, zw, xl, zl); s2 = L.AddBy2Points(xl, zl, ro, zl); s3 = L.AddBy2Points(ro, zl, ro, 0.0)
    a1 = A.AddByCenterStartEnd(0.0, 0.0, ro, 0.0, -ro, 0.0)
    s4 = L.AddBy2Points(-ro, 0.0, -ro, zl); s5 = L.AddBy2Points(-ro, zl, -xl, zl); s6 = L.AddBy2Points(-xl, zl, -xl, zw)
    s7 = L.AddBy2Points(-xl, zw, -ri, zw); s8 = L.AddBy2Points(-ri, zw, -ri, 0.0)
    a2 = A.AddByCenterStartEnd(0.0, 0.0, ri, 0.0, -ri, 0.0)
    s9 = L.AddBy2Points(ri, 0.0, ri, zw); s10 = L.AddBy2Points(ri, zw, xl, zw)
    K(s1, E, s2, S); K(s2, E, s3, S); K(s3, E, a1, AS); K(a1, AE, s4, S); K(s4, E, s5, S); K(s5, E, s6, S)
    K(s6, E, s7, S); K(s7, E, s8, S); K(s8, E, a2, AE); K(a2, AS, s9, S); K(s9, E, s10, S); K(s10, E, s1, S)
    for l in (s2, s5, s7, s10): R.AddHorizontal(l)
    for l in (s1, s3, s4, s6, s8, s9): R.AddVertical(l)
    pv, ph = proj_vh(prof, part)
    for a in (a1, a2):
        R.AddPointOn(a, AC, pv); R.AddPointOn(a, AC, ph)
        d = D.AddRadius(a); d.Constraint = True
        R.AddHorizontalAlign(a, AS, a, AC, True); R.AddHorizontalAlign(a, AE, a, AC, True)
    for l in (s1, s2, s3, s4, s5, s6): dim(D, l)
    if prof.End(1) != 0: raise RuntimeError("strap profile invalid")
    return prof


def bolt_revolve(part, pl, c):
    side = 1 if c > 0 else -1
    pts_rh = [(0.0, HEAD[0]), (R_HEAD, HEAD[0]), (R_HEAD, HEAD[1]), (R_SHANK, HEAD[1]), (R_SHANK, NUT[0]), (R_HEAD, NUT[0]),
              (R_HEAD, NUT[1]), (R_SHANK, NUT[1]), (R_SHANK, SHANK[1]), (0.0, SHANK[1])]
    pts = [(c + side * r, h) for r, h in pts_rh]
    prof = part.ProfileSets.Add().Profiles.Add(pl)
    n = len(pts)
    ls = [prof.Lines2d.AddBy2Points(*pts[i], *pts[(i + 1) % n]) for i in range(n)]
    constrain_loop(part, prof, ls, add_keypoints=True)
    axis = prof.SetAxisOfRevolution(ls[n - 1])
    if prof.End(1) != 0: raise RuntimeError("bolt profile invalid")
    part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, se.IG_LEFT, 2 * math.pi)
    m = part.Models.Item(1)
    return m.Features.Item(m.Features.Count)


def rename(f, nm):
    try: f.Name = nm
    except Exception: pass


def make_part(model, psi, code, spec, orient="A"):
    out = os.path.join(model, "PARTS", f"PV_{psi}PSI_{code}_{orient}.par")
    if os.path.exists(out): os.remove(out)
    pv_vessel.make_vessel(out, spec, code)
    app = app_()
    part = app.Documents.Open(out)
    try:
        part.ModelingMode = 2
        rb = spec["body"] / 2
        m = part.Models.Item(1); F = m.Features
        feats = [F.Item(i) for i in range(1, F.Count + 1)]
        rev = [f for f in feats if f.Name.startswith("RevolvedProtrusion")]
        cut = [f for f in feats if f.Name.startswith("ExtrudedCutout")]
        ports = sv.parse_code(code)
        log("  body", constrain_feature_loop(part, rev[0])); rename(rev[0], "BODY")
        for f, (no, let) in zip(rev[1:], ports):
            log("  port", no, let, constrain_feature_loop(part, f)); rename(f, f"PORT_{no}{let}")
        for f, (no, let) in zip(cut, ports):
            log("  bore", no, let, constrain_feature_circle(part, f)); rename(f, f"BORE_{no}{let}")
        made = {"saddle": [], "strap": [], "bolt": []}
        for y in spec["saddle_x"]:
            pl = pv_part.plane(part, 3, y)
            yy = round(y * 1000)
            f = pv_part.extrude(part, saddle_profile(part, pl, rb), sv.SADDLE_L); rename(f, f"SADDLE_Y{yy}"); made["saddle"].append(f)
            f = pv_part.extrude(part, strap_profile(part, pl, rb), sv.STRAP_W); rename(f, f"STRAP_Y{yy}"); made["strap"].append(f)
            for c in (-BOLT_ACROSS, BOLT_ACROSS):
                f = bolt_revolve(part, pl, c); rename(f, f"BOLT_Y{yy}_{'R' if c > 0 else 'L'}"); made["bolt"].append(f)
        fs = part.FaceStyles
        have = {fs.Item(k).StyleName: fs.Item(k) for k in range(1, fs.Count + 1)}
        for name, (r, gg, b) in pv_part.STYLES.items():
            s = have.get(name) or fs.Add(name, "")
            s.DiffuseRed, s.DiffuseGreen, s.DiffuseBlue = r, gg, b
            s.AmbientRed, s.AmbientGreen, s.AmbientBlue = 0.8 * r, 0.8 * gg, 0.8 * b
            s.SpecularRed = s.SpecularGreen = s.SpecularBlue = 1.0
            s.Shininess = 0.9
            have[name] = s
        part.SetBaseStyle(0, have["PROTEC FRP SHELL"])
        nface = 0
        for kind, name in (("saddle", "PROTEC SADDLE PU"), ("strap", "SS316 BRIGHT"), ("bolt", "SS316 BRIGHT")):
            for f in made[kind]:
                fc = f.Faces(1)
                for j in range(1, fc.Count + 1):
                    fc.Item(j).Style = have[name]; nface += 1
        desc = f"PRESSURE VESSEL {spec['model']} {psi} PSI 8IN {code} WITH SADDLES, STRAPS, M8 BOLTS"
        se.set_custom(part, description=desc, MOC="FRP / PU / SS316", MODEL=spec["model"], PSI=str(psi), PORTS=code,
                      ORIENT=orient, SADDLES="3 x PROTEC 4080174", STRAPS="3 x PROTEC 4080800",
                      FASTENERS="6 x M8x80 HEX BOLT + NUT SS316", GENERATOR="pv_part2 (constrained sketches)")
        part.Save()
        m = part.Models.Item(1)
        bad = [m.Features.Item(i).Name for i in range(1, m.Features.Count + 1) if m.Features.Item(i).Status % 2 == 1]
        log(os.path.basename(out), "features", m.Features.Count, "faces styled", nface, "FAILED" if bad else "all OK", bad)
        if bad: raise RuntimeError(f"failed features {bad}")
    finally:
        part.Close(False)
    return out


if __name__ == "__main__":
    model = sys.argv[1]
    args = sys.argv[2:]
    try:
        for k in range(0, len(args), 2):
            psi, code = int(args[k]), args[k + 1]
            spec = json.load(open(os.path.join(model, f"pv_spec_{psi}.json")))
            t = time.time()
            make_part(model, psi, code, spec)
            log("made", psi, code, round(time.time() - t), "s")
        log("DONE")
    except Exception:
        traceback.print_exc()
