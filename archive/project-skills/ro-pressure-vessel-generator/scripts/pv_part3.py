"""pv_part3 (08-12-2026, user rules): RO pressure-vessel part, SIMPLE and editable.
- geometric relations first (symmetric, equal, tangent, concentric, on-axis), dimensions only for real sizes;
- ONE saddle + strap + bolt drawn at the centre (Front plane); the 2nd bolt = MIRROR about Right; the end stations =
  rectangular PATTERN (spacing = SADDLE_X, one value) + MIRROR about Front;
- port pairs made by MIRROR of the master port (+ its bore) where the letters match.
Needs on the PC: skid\\pv_part2.py (helpers), skid\\pv_vessel.py, skid\\pv_part.py, wtt-ro-design\\scripts\\se_vessel.py,
se_common.py, and <3D MODEL>\\pv_spec_<psi>.json (from se_vessel.PROTEC + saddle 0.121, saddle_x [-2.575, 0, 2.575]).
python pv_part3.py <3D MODEL> <psi> <code> [<psi> <code> ...]"""
import sys, os, math, time, json, traceback
sys.path.insert(0, r"C:\Users\Administrator\Documents\api\skid")
sys.path.insert(0, r"C:\Users\Administrator\.claude\skills\wtt-ro-design\scripts")
import pythoncom
from win32com.client import dynamic
import se_vessel as sv
import se_common as se
import pv_vessel, pv_part
from pv_part2 import proj_vh, dim, anchor, constrain_feature_circle, rename, log, app_, S, E, AC, AS, AE, TOL, BOLT_ACROSS, HEAD, SHANK, NUT, R_HEAD, R_SHANK
TOP, RIGHT, FRONT = 1, 2, 3
MIRROR = {TOP: {1: 3, 3: 1, 5: 7, 7: 5}, FRONT: {1: 5, 5: 1, 2: 6, 6: 2, 3: 7, 7: 3, 4: 8, 8: 4}, RIGHT: {2: 4, 4: 2, 6: 8, 8: 6}}


def split_code(code):
    """master ports + mirror pairs (plane, master no, copy no) where the letters match."""
    ports = dict(sv.parse_code(code)); left = set(ports); masters, pairs = [], []
    for no in sorted(ports):
        if no not in left: continue
        left.discard(no); masters.append(no)
        for pl in (TOP, FRONT, RIGHT):
            mate = MIRROR[pl].get(no)
            if mate in left and ports[mate] == ports[no]:
                left.discard(mate); pairs.append((pl, no, mate)); break
    return ports, masters, pairs


def body_constrain(part, f):
    """Body half-profile (pv_vessel order, 20 lines, last = axis): H/V, EQUAL for the feed / reject twins, lengths
    only on the feed half + the two permeate bosses + the axis; axis on the Right plane, one construction to Front."""
    n, profs = f.GetProfiles(); p = dynamic.Dispatch(profs[0]); R = p.Relations2d; D = p.Dimensions
    L = [p.Lines2d.Item(k) for k in range(1, p.Lines2d.Count + 1)]
    for l in L:
        a = l.GetStartPoint(); b = l.GetEndPoint()
        if abs(a[1] - b[1]) < TOL: R.AddHorizontal(l)
        elif abs(a[0] - b[0]) < TOL: R.AddVertical(l)
    for i, j in ((3, 15), (4, 14), (5, 13), (6, 12), (7, 11), (8, 10)): R.AddEqual(L[i], L[j])
    for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 16, 17, 18, 19): dim(D, L[i])
    pv, ph = proj_vh(p, part)
    s = L[19].GetStartPoint()
    anchor(p, L[19], S, s[0], s[1], pv, ph)
    return D.Count


def port_constrain(part, f):
    """Grooved port half-profile (8 H/V lines, last = port axis): sizes only (OD, groove, face, start) + 2 anchors."""
    n, profs = f.GetProfiles(); p = dynamic.Dispatch(profs[0]); R = p.Relations2d; D = p.Dimensions
    L = [p.Lines2d.Item(k) for k in range(1, p.Lines2d.Count + 1)]
    kind = []
    for l in L:
        a = l.GetStartPoint(); b = l.GetEndPoint()
        if abs(a[1] - b[1]) < TOL: R.AddHorizontal(l); kind.append("H")
        else: R.AddVertical(l); kind.append("V")
    R.AddEqual(L[2], L[4])                                        # groove flanks = groove depth both sides
    skip = {len(L) - 1, kind.index("H"), 4}
    for i, l in enumerate(L):
        if i not in skip: dim(D, l)
    pv, ph = proj_vh(p, part)
    s = L[-1].GetStartPoint()
    anchor(p, L[-1], S, s[0], s[1], pv, ph)
    return D.Count


def saddle_profile(part, pl, rb):
    """Symmetric about the vessel's vertical centre line: right side drawn, left side by SYMMETRIC relations.
    Dimensions: cradle R, base width, wing height, wing length, horn line, centre line axis -> base (121)."""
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
    pv, ph = proj_vh(prof, part)
    ax = L.AddBy2Points(0.0, 0.0, 0.0, zb); prof.ToggleConstruction(ax)   # centre line: cradle centre -> base (121)
    K(ax, S, a, AC); R.AddVertical(ax); R.AddPointOn(ax, E, l1); R.AddPointOn(ax, S, pv)
    R.AddVertical(l2); R.AddHorizontal(l3)
    for x, y in ((l2, l7), (l3, l6), (l4, l5)): R.AddSymmetric(ax, x, y)
    R.AddPointOn(a, AC, ph)                                       # cradle centre on the vessel axis level
    d = D.AddRadius(a); d.Constraint = True
    for l in (l1, l2, l3, l4, ax): dim(D, l)
    if prof.End(1) != 0: raise RuntimeError("saddle profile invalid")
    return prof


def strap_profile(part, pl, rb):
    """Symmetric strap: right side drawn, left side SYMMETRIC; arcs CONCENTRIC on the vessel axis, lug lines TANGENT.
    Dimensions: inner R, outer R, lug width, lug height, lug level."""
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
    pv, ph = proj_vh(prof, part)
    ax = L.AddBy2Points(0.0, 0.0, 0.0, ro); prof.ToggleConstruction(ax)   # centre line: arc centre -> strap top
    K(ax, S, a1, AC); R.AddVertical(ax); R.AddPointOn(ax, E, a1); R.AddPointOn(ax, S, pv)
    R.AddVertical(s1); R.AddHorizontal(s2); R.AddVertical(s3); R.AddVertical(s9); R.AddHorizontal(s10)
    for x, y in ((s1, s6), (s2, s5), (s3, s4), (s10, s7), (s9, s8)): R.AddSymmetric(ax, x, y)
    R.AddConcentric(a1, a2); R.AddPointOn(a1, AC, ph)
    R.AddTangent(s3, a1); R.AddTangent(s9, a2)
    for a in (a1, a2):
        d = D.AddRadius(a); d.Constraint = True
    for l in (s1, s2, s3): dim(D, l)
    if prof.End(1) != 0: raise RuntimeError("strap profile invalid")
    return prof


def bolt_revolve(part, pl, c):
    """One M8 bolt (head + shank + nut) revolved on the saddle plane: H/V, EQUAL head / nut overhang,
    sizes only + 114.5 from Right and the level from Top."""
    pts_rh = [(0.0, HEAD[0]), (R_HEAD, HEAD[0]), (R_HEAD, HEAD[1]), (R_SHANK, HEAD[1]), (R_SHANK, NUT[0]), (R_HEAD, NUT[0]),
              (R_HEAD, NUT[1]), (R_SHANK, NUT[1]), (R_SHANK, SHANK[1]), (0.0, SHANK[1])]
    pts = [(c + r, h) for r, h in pts_rh]
    prof = part.ProfileSets.Add().Profiles.Add(pl)
    R, D = prof.Relations2d, prof.Dimensions
    n = len(pts)
    ls = [prof.Lines2d.AddBy2Points(*pts[i], *pts[(i + 1) % n]) for i in range(n)]
    for i in range(n): R.AddKeypoint(ls[i], E, ls[(i + 1) % n], S, True)
    for i, l in enumerate(ls): (R.AddHorizontal if i % 2 == 0 else R.AddVertical)(l)
    R.AddEqual(ls[2], ls[4]); R.AddEqual(ls[4], ls[6])
    for i in (0, 8, 1, 3, 5, 7): dim(D, ls[i])
    pv, ph = proj_vh(prof, part)
    s = ls[9].GetStartPoint()
    anchor(prof, ls[9], S, s[0], s[1], pv, ph)
    axis = prof.SetAxisOfRevolution(ls[n - 1])
    if prof.End(1) != 0: raise RuntimeError("bolt profile invalid")
    part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, se.IG_LEFT, 2 * math.pi)
    m = part.Models.Item(1)
    return m.Features.Item(m.Features.Count)


def last_feature(part):
    m = part.Models.Item(1); return m.Features.Item(m.Features.Count)


def make_part(model, psi, code, spec, orient="A"):
    out = os.path.join(model, "PARTS", f"PV_{psi}PSI_{code}_{orient}.par")
    if os.path.exists(out): os.remove(out)
    ports, masters, pairs = split_code(code)
    mcode = "".join(f"{no}{ports[no]}" for no in masters)
    pv_vessel.make_vessel(out, spec, mcode)
    app = app_()
    part = app.Documents.Open(out)
    try:
        part.ModelingMode = 2
        rb = spec["body"] / 2
        m = part.Models.Item(1); F = m.Features
        feats = [F.Item(i) for i in range(1, F.Count + 1)]
        rev = [f for f in feats if f.Name.startswith("RevolvedProtrusion")]
        cut = [f for f in feats if f.Name.startswith("ExtrudedCutout")]
        log("  body dims", body_constrain(part, rev[0])); rename(rev[0], "BODY")
        pf = {}
        for f, b, no in zip(rev[1:], cut, masters):
            log("  port", no, ports[no], "dims", port_constrain(part, f), "bore", constrain_feature_circle(part, b))
            rename(f, f"PORT_{no}{ports[no]}"); rename(b, f"BORE_{no}{ports[no]}"); pf[no] = (f, b)
        RP = part.RefPlanes
        for pl, no, mate in pairs:
            m.MirrorCopies.Add(RP.Item(pl), 2, list(pf[no]))
            f = last_feature(part); rename(f, f"PORT_{mate}{ports[mate]}_MIRROR")
            log("  port", mate, ports[mate], "= mirror of", no, "about", {1: "Top", 2: "Right", 3: "Front"}[pl], "status", f.Status)
        front = RP.Item(FRONT)
        sad = pv_part.extrude(part, saddle_profile(part, front, rb), sv.SADDLE_L); rename(sad, "SADDLE")
        stp = pv_part.extrude(part, strap_profile(part, front, rb), sv.STRAP_W); rename(stp, "STRAP")
        bR = bolt_revolve(part, front, BOLT_ACROSS); rename(bR, "BOLT_R")
        m.MirrorCopies.Add(RP.Item(RIGHT), 1, [bR]); bL = last_feature(part); rename(bL, "BOLT_L_MIRROR")
        sx = spec["saddle_x"][-1]
        m.Patterns.AddByRectangular(4, [sad, stp, bR, bL], RP.Item(TOP), 1, 2, 0.1, sx, 0.0, 1, 1)
        pat = last_feature(part); rename(pat, "SADDLE_PATTERN (SADDLE_X)")
        m.MirrorCopies.Add(front, 1, [pat]); pm = last_feature(part); rename(pm, "SADDLE_MIRROR")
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
        for f, name in ((sad, "PROTEC SADDLE PU"), (stp, "SS316 BRIGHT"), (bR, "SS316 BRIGHT"), (bL, "SS316 BRIGHT")):
            fc = f.Faces(1)
            for j in range(1, fc.Count + 1): fc.Item(j).Style = have[name]; nface += 1
        for f in (pat, pm):                                       # copies: saddle faces are SADDLE_L (51) wide along y
            fc = f.Faces(1)
            for j in range(1, fc.Count + 1):
                mn, mx = fc.Item(j).GetRange()
                fc.Item(j).Style = have["PROTEC SADDLE PU" if mx[1] - mn[1] > 0.04 else "SS316 BRIGHT"]; nface += 1
        desc = f"PRESSURE VESSEL {spec['model']} {psi} PSI 8IN {code} WITH SADDLES, STRAPS, M8 BOLTS"
        se.set_custom(part, description=desc, MOC="FRP / PU / SS316", MODEL=spec["model"], PSI=str(psi), PORTS=code,
                      ORIENT=orient, SADDLES="3 x PROTEC 4080174", STRAPS="3 x PROTEC 4080800",
                      FASTENERS="6 x M8x80 HEX BOLT + NUT SS316", SADDLE_X_MM=str(round(sx * 1000)),
                      GENERATOR="pv_part3 (geometric relations, mirror / pattern)")
        part.Save()
        m = part.Models.Item(1)
        allf = [(m.Features.Item(i).Name, m.Features.Item(i).Status) for i in range(1, m.Features.Count + 1)]
        bad = [n for n, s in allf if s % 2 == 1]
        log(os.path.basename(out), "features", [n for n, s in allf], "faces styled", nface, "FAILED" if bad else "all OK", bad)
        if bad: raise RuntimeError(f"failed features {bad}")
    finally:
        part.Close(False)
    return out


if __name__ == "__main__":
    model = sys.argv[1]; args = sys.argv[2:]
    try:
        for k in range(0, len(args), 2):
            psi, code = int(args[k]), args[k + 1]
            spec = json.load(open(os.path.join(model, f"pv_spec_{psi}.json")))
            t = time.time(); make_part(model, psi, code, spec)
            log("made", psi, code, round(time.time() - t), "s")
        log("DONE")
    except Exception:
        traceback.print_exc()
