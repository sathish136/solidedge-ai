"""Valve as its own SUB-ASSEMBLY with PROPER MATES (user 04-12-2026: "valve assembly as separate sub assembly",
"one sided stub end is enough", "fasteners separate assembly mates, one set + pattern", "check all the mates").

VA-<valve>.asm   valve (grounded, the base of the sub-assembly)
                 stub end  (ONE side, side A)      axial to the valve bore + lap face mated to valve face A
                 flange A                          axial + front face mated to the stub lap back + clocking plane
                 flange B                          axial + front face mated to valve face B + clocking plane
                 BOLTSET-<M>x<L>-G<grip>.asm (1x) axial to flange B hole 1 + washer face mated to flange B back face
                 assembly pattern of the bolt set on a sketch circular pattern (bolt circle), one per flange hole
BOLTSET-...asm   bolt (grounded) + washer (head side) + washer + nut: each axial to the shank + planar mate
In the line: the VA occurrence is mated to the line's reducer: axial (valve bore - reducer cone), planar (VA Top
plane - reducer small-end face, offset = slide position) and planar align (VA Right plane - reducer plane: handle up).
Every relationship is kept only if it solves (Status 1) and leaves the part where it was placed (pose check).
Wafer valves (PBFV) only for now."""
from __future__ import annotations

import math
import os

import pythoncom

from . import flange_set as fs
from . import inline_flanges as ifl
from . import pump_route as pr
from . import sketch_route as sr

PLANE, CYL, CONE = -1909484335, -114972029, -114972031          # Face.Geometry.Type (verified 04-12-2026)
IDENT = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
_R8 = pythoncom.VT_ARRAY | pythoncom.VT_R8 | pythoncom.VT_BYREF
_LOCAL_N = {1: (0.0, 0.0, 1.0), 2: (1.0, 0.0, 0.0), 3: (0.0, 1.0, 0.0)}   # Top / Right / Front


def _geo(app, path):
    """flange_set.geometry, retried while Solid Edge is busy (RPC_E_CALL_REJECTED seen 04-12-2026)."""
    from .ui_dimension import _busy_retry
    return _busy_retry(fs.geometry, app, path, seconds=90)


class MateError(RuntimeError):
    pass


# ---------------------------------------------------------------- faces (part coordinates, mm)
def _rng(f):
    o = f._oleobj_
    lo, hi = o.InvokeTypes(o.GetIDsOfNames("GetRange"), 0, 1, (24, 0), ((_R8, 3), (_R8, 3)), [0.0] * 3, [0.0] * 3)
    return [v * 1000 for v in lo], [v * 1000 for v in hi]


def faces(doc):
    F = doc.Models.Item(1).Body.Faces(1)
    out = []
    for i in range(1, F.Count + 1):
        f = F.Item(i)
        try:
            t = f.Geometry.Type
            lo, hi = _rng(f)
        except pythoncom.com_error:
            continue
        out.append((f, t, lo, hi))
    return out


def plane(doc, k, at, tol=0.4):
    """Largest planar face normal to local axis k at coordinate `at` (mm)."""
    c = [(max(hi[q] - lo[q] for q in range(3) if q != k), f) for f, t, lo, hi in faces(doc)
         if t == PLANE and hi[k] - lo[k] < 0.02 and abs(lo[k] - at) < tol]
    if not c:
        raise MateError(f"{os.path.basename(doc.FullName)}: no plane normal to {'xyz'[k]} at {round(at, 2)} mm")
    return max(c, key=lambda x: x[0])[1]


def round_face(doc, k, centre2=(0.0, 0.0), kinds=(CYL,), dia=None):
    """Revolved face about local axis k through centre2 (the other two coordinates): diameter nearest `dia`, else
    the longest one."""
    o = [q for q in range(3) if q != k]
    c = []
    for f, t, lo, hi in faces(doc):
        if t not in kinds or hi[k] - lo[k] < 0.5:
            continue
        e = [hi[q] - lo[q] for q in o]
        cen = [(hi[q] + lo[q]) / 2 for q in o]
        if abs(e[0] - e[1]) > 0.5 or abs(cen[0] - centre2[0]) > 0.5 or abs(cen[1] - centre2[1]) > 0.5:
            continue
        c.append(((abs(e[0] - dia) if dia else -(hi[k] - lo[k])), f))
    if not c:
        raise MateError(f"{os.path.basename(doc.FullName)}: no {kinds} face about {'xyz'[k]} at {centre2}")
    return min(c, key=lambda x: x[0])[1]


# ---------------------------------------------------------------- references + mates
def sub_of(occ, file_part):
    """(part occurrence INSIDE sub-assembly occurrence `occ`, its part document) whose file name contains file_part
    (first match, in insertion order)."""
    sd = occ.OccurrenceDocument
    for i in range(1, sd.Occurrences.Count + 1):
        o = sd.Occurrences.Item(i)
        if file_part.upper() in os.path.basename(o.OccurrenceFileName).upper():
            return o, o.OccurrenceDocument
    raise MateError(f"{occ.Name}: no part {file_part} inside")


def nested(asm, top_occ, part_occ, entity):
    """Reference from `asm` to `entity` of `part_occ`, a part inside sub-assembly occurrence `top_occ`: first a
    reference inside the sub-assembly, then that reference through the sub-assembly occurrence (verified 04-12-2026:
    CreateReference(sub-occurrence) = type mismatch, CreateReference2 = E_NOTIMPL)."""
    inner = top_occ.OccurrenceDocument.CreateReference(part_occ, entity)
    return asm.CreateReference(top_occ, inner)


def ref(asm, holder, entity):
    """Reference to `entity` of an occurrence or a sub-occurrence (nested part in a sub-assembly)."""
    try:
        return asm.CreateReference(holder, entity)
    except pythoncom.com_error:
        return asm.CreateReference2(holder, entity)


def _pose_same(occ, want):
    rot, pos = pr._pose(occ)
    return rot == want[0] and max(abs(pos[i] - want[1][i]) for i in range(3)) < 0.5     # a mate may seat 0.1-0.2 mm


def mate(asm, occ, kind, r_own, r_other, label, offset_mm=0.0, log=print):
    """Add an axial / planar ("mate" or "align") relationship moving `occ` and keep it only if it solves and leaves
    occ where it is. Planar: both normal senses and offset signs are tried (Solid Edge's convention is checked)."""
    m = list(occ.GetMatrix())
    want = pr._pose(occ)
    last = None
    offs = (offset_mm, -offset_mm) if abs(offset_mm) > 1e-9 else (0.0,)
    for aligned in (False, True):
        for off in offs:
            try:
                if kind == "axial":
                    r = asm.Relations3d.AddAxial(r_own, r_other, aligned)
                else:
                    r = asm.Relations3d.AddPlanar(r_own, r_other, aligned, [0, 0, 0], [0, 0, 0])
                    r.FixedOffset = True
                    r.Offset = off / 1000.0
            except pythoncom.com_error as e:
                last = e
                continue
            asm.UpdateAll()
            try:
                st = r.Status
            except pythoncom.com_error:
                st = None
            if st == 1 and _pose_same(occ, want):
                log(f"  {label}: {kind}{'' if kind == 'axial' else (' align' if aligned else ' mate')}"
                    f"{'' if kind == 'axial' else f' offset {round(off, 2)}'} OK")
                return r
            try:
                r.Delete()
            except pythoncom.com_error:
                pass
            occ.PutMatrix(m, True)
            asm.UpdateAll()
            if kind == "axial":
                break                                     # no offset for axial
    raise MateError(f"{label}: no {kind} relationship keeps {occ.Name} in place ({last})")


def _plane_refs(asm, holder, doc):
    planes = doc.AsmRefPlanes if doc.Type == 3 else doc.RefPlanes    # 3 = igAssemblyDocument
    return {i: ref(asm, holder, planes.Item(i)) for i in (1, 2, 3)}


def clock(asm, occ, occ_doc, other, other_doc, axis_w, label, log=print):
    """Planar ALIGN (offset 0) of a reference plane of occ containing the common axis to a parallel plane of
    `other` containing it too: fixes the free rotation (bolt-hole clocking / handle up)."""
    w = lambda o, n: tuple(round(v, 6) for v in pr._world_dir(o, n))
    for i in (1, 2, 3):
        n_o = w(occ, _LOCAL_N[i])
        if abs(sum(n_o[q] * axis_w[q] for q in range(3))) > 1e-6:
            continue                                      # plane does not contain the axis
        for j in (1, 2, 3):
            n_r = w(other, _LOCAL_N[j])
            if abs(abs(sum(n_o[q] * n_r[q] for q in range(3))) - 1) > 1e-6:
                continue
            try:
                return mate(asm, occ, "planar", _plane_refs(asm, occ, occ_doc)[i],
                            _plane_refs(asm, other, other_doc)[j], label, 0.0, log)
            except MateError:
                continue
    raise MateError(f"{label}: no clocking plane pair")



def _hide_cs(d):
    """Hide the sub-assembly's coordinate systems (their triads clutter the line, one per bolt set)."""
    for i in range(1, d.CoordinateSystems.Count + 1):
        try:
            d.CoordinateSystems.Item(i).Visible = False
        except pythoncom.com_error:
            pass

# ---------------------------------------------------------------- bolt set sub-assembly
def build_boltset(app, metric, need, grip, parts_dir, folder, moc="SS316", log=print):
    """BOLTSET-<M>x<L>-G<grip>.asm: bolt (grounded, head underside at z 0, shank -z) + washer under the head +
    washer + nut at the far side of the grip; each axial to the shank + planar mate. Returns (path, bolt length)."""
    bolt, blen, nut, washer = fs.fasteners(metric, need, moc)
    bolt, nut, washer = (sr.local_fitting(x, parts_dir) for x in (bolt, nut, washer))
    path = os.path.join(folder, f"BOLTSET-{metric}x{blen}-G{round(grip, 1)}-{moc}.asm")
    if os.path.exists(path):
        return path, blen
    gb, gw, gn = (_geo(app, x) for x in (bolt, washer, nut))
    kb, kw, kn = gb["k"], gw["k"], gn["k"]
    tw = gw["hi"][kw] - gw["lo"][kw]
    if kb != 2 or gb["lo"][2] > -10:
        raise MateError(f"{os.path.basename(bolt)}: expected axis z with the shank towards -z")
    d = app.Documents.Add("SolidEdge.AssemblyDocument", sr.ASM_TEMPLATE)
    d.SaveAs(path)
    try:
        b = d.Occurrences.AddWithMatrix(bolt, IDENT)                     # ground = the base of the set
        d.UpdateAll()
        place = lambda p, rows, anchor, at: fs._place(d, p, rows, anchor, at)
        aw = [0.0] * 3; aw[kw] = gw["lo"][kw]
        an = [0.0] * 3; an[kn] = gn["lo"][kn]
        w1 = place(washer, fs._frame(kw, (0.0, 0.0, 1.0)), aw, [0.0, 0.0, -tw])
        w2 = place(washer, fs._frame(kw, (0.0, 0.0, -1.0)), aw, [0.0, 0.0, -tw - grip])
        n = place(nut, fs._frame(kn, (0.0, 0.0, -1.0)), an, [0.0, 0.0, -2 * tw - grip])
        d.UpdateAll()
        ifl.unground([w1, w2, n])
        bd, wd, nd = b.OccurrenceDocument, w1.OccurrenceDocument, n.OccurrenceDocument
        shank = ref(d, b, round_face(bd, 2, dia=float(metric[1:])))
        head = ref(d, b, plane(bd, 2, 0.0))
        lo_w, hi_w = gw["lo"][kw], gw["hi"][kw]
        for occ, lab in ((w1, "washer head side"), (w2, "washer nut side"), (n, "nut")):
            dd, k = (nd, kn) if occ is n else (wd, kw)
            mate(d, occ, "axial", ref(d, occ, round_face(dd, k, dia=float(metric[1:]))), shank, f"{lab} axis", 0.0, log)
        mate(d, w1, "planar", ref(d, w1, plane(wd, kw, hi_w)), head, "washer head side face", 0.0, log)
        mate(d, w2, "planar", ref(d, w2, plane(wd, kw, lo_w)), ref(d, w1, plane(wd, kw, lo_w)),
             "washer nut side face (grip)", grip, log)
        mate(d, n, "planar", ref(d, n, plane(nd, kn, gn["lo"][kn])), ref(d, w2, plane(wd, kw, hi_w)),
             "nut face", 0.0, log)
        _hide_cs(d)
        d.Save()
    finally:
        d.Close(False)
    log(f"{os.path.basename(path)}: bolt + 2 washers + nut, mates axial + planar, grip {round(grip, 1)} mm")
    return path, blen


# ---------------------------------------------------------------- valve sub-assembly
def build_valve(app, valve_file, dn, od, parts_dir, folder, std="ASME CLASS 150", pipe_moc="SS316L",
                pipe_cls="SCH-10", flange_moc="SS316", fastener_moc="SS316", log=print):
    """VA-<valve>.asm next to the line (folder). Valve local axis z (PBFV). Returns the path."""
    vfile = sr.local_fitting(valve_file, parts_dir)
    path = os.path.join(folder, "VA-" + os.path.splitext(os.path.basename(vfile))[0] + ".asm")
    if os.path.exists(path):
        raise MateError(f"{path} exists - never overwrite")
    files = ifl.parts(dn, std, pipe_moc, pipe_cls, flange_moc, None)
    stub, flange = (sr.local_fitting(files[k], parts_dir) for k in ("stub", "flange"))
    gv, gs, gf = (_geo(app, x) for x in (vfile, stub, flange))
    seat = sorted({round(c[2], 1) for dd, c in gv["circles"]
                   if abs(c[0]) < 0.5 and abs(c[1]) < 0.5 and dd > 0.9 * od})
    zA, zB = seat[0], seat[-1]
    ks, lap_face, pipe_end, lap_thk, _ = ifl._stub_geo(gs)
    kf, tf, hole_d, holes = ifl._flange_geo(gf)
    metric = ifl._metric(hole_d)
    d = app.Documents.Add("SolidEdge.AssemblyDocument", sr.ASM_TEMPLATE)
    d.SaveAs(path)
    try:
        v = d.Occurrences.AddWithMatrix(vfile, IDENT)                     # ground = the base of the sub-assembly
        d.UpdateAll()
        vd = v.OccurrenceDocument
        bore = ref(d, v, round_face(vd, 2, dia=0.84 * od))
        # wafer faces: the flat planar rings about the axis nearest the seat circles (the liner lip itself is curved,
        # PBFV DN100: lip circles z +-27.5, flat faces +-26.5)
        flats = sorted({round(lo[2], 2) for f_, t_, lo, hi in faces(vd) if t_ == PLANE and hi[2] - lo[2] < 0.02
                        and abs(lo[0] + hi[0]) < 1 and abs(lo[1] + hi[1]) < 1 and hi[0] - lo[0] > 0.9 * od})
        zA = min(flats, key=lambda z: abs(z - zA)); zB = min(flats, key=lambda z: abs(z - zB))
        faceA, faceB = ref(d, v, plane(vd, 2, zA)), ref(d, v, plane(vd, 2, zB))
        log(f"{os.path.basename(vfile)}: grounded, faces z {zA} / {zB}, flange {os.path.basename(flange)} "
            f"t {round(tf, 1)}, {len(holes)} x {metric} holes, stub lap {round(lap_thk, 1)} (side A only)")
        sgn = 1.0 if pipe_end > lap_face else -1.0
        # side A (outward -z): stub end + flange A ; side B (outward +z): flange B straight on the valve face
        st = fs._place(d, stub, fs._frame(ks, (0.0, 0.0, -sgn)), [0.0 if q != ks else lap_face for q in range(3)],
                       [0.0, 0.0, zA])
        fA = fs._place(d, flange, fs._frame(kf, (0.0, 0.0, -1.0)), [0.0] * 3, [0.0, 0.0, zA - lap_thk - tf / 2])
        fB = fs._place(d, flange, fs._frame(kf, (0.0, 0.0, 1.0)), [0.0] * 3, [0.0, 0.0, zB + tf / 2])
        d.UpdateAll()
        ifl.unground([st, fA, fB])
        sd, fd = st.OccurrenceDocument, fA.OccurrenceDocument
        lap_back = lap_face + sgn * lap_thk
        mate(d, st, "axial", ref(d, st, round_face(sd, ks, dia=od)), bore, "stub end axis", 0.0, log)
        mate(d, st, "planar", ref(d, st, plane(sd, ks, lap_face)), faceA, "stub end lap on valve face A", 0.0, log)

        ff = sorted({round(lo[kf], 2) for f_, t_, lo, hi in faces(fd) if t_ == PLANE and hi[kf] - lo[kf] < 0.02
                     and max(hi[q] - lo[q] for q in range(3) if q != kf) > 0.9 * (gf["hi"][(kf + 1) % 3] - gf["lo"][(kf + 1) % 3])})
        ff = [ff[0], ff[-1]]                     # the two flange faces (local coordinate along kf)

        def near_face(occ, z_world):             # local coordinate of the flange face nearest world z
            return min(ff, key=lambda c: abs(pr._world(occ, [0.0 if q != kf else c for q in range(3)])[2] - z_world))
        for fo, lab, target in ((fA, "flange A", ref(d, st, plane(sd, ks, lap_back))), (fB, "flange B", faceB)):
            mate(d, fo, "axial", ref(d, fo, round_face(fd, kf, kinds=(CYL,), dia=od + 2.5)), bore, f"{lab} axis",
                 0.0, log)
            zf = zA - lap_thk if fo is fA else zB
            mate(d, fo, "planar", ref(d, fo, plane(fd, kf, near_face(fo, zf))), target, f"{lab} face", 0.0, log)
            clock(d, fo, fd, v, vd, (0.0, 0.0, 1.0), f"{lab} clocking (bolt holes)", log)
        # one bolt set in hole 1 of flange B (head side B, nut side A)
        back_B = zB + tf
        back_A = zA - lap_thk - tf
        grip = back_B - back_A
        gn = _geo(app, sr.local_fitting(fs.fasteners(metric, 0, fastener_moc)[2], parts_dir))
        tn = gn["hi"][gn["k"]] - gn["lo"][gn["k"]]
        tw = 3.0
        bs_path, blen = build_boltset(app, metric, grip + 2 * tw + tn + 4.0, grip, parts_dir, folder, fastener_moc,
                                      log)
        h_loc = holes[0]
        hw = pr._world(fB, h_loc)
        bs = d.Occurrences.AddWithMatrix(bs_path, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0,
                                                   hw[0] / 1000, hw[1] / 1000, (back_B + tw) / 1000, 1])
        d.UpdateAll()
        ifl.unground([bs])
        sb, bdoc = sub_of(bs, "BOLT")
        sw, wdoc = sub_of(bs, "WASHER")
        kw_ = _geo(app, wdoc.FullName)["k"]
        o2 = [q for q in range(3) if q != kf]
        hole = ref(d, fB, round_face(fd, kf, (h_loc[o2[0]], h_loc[o2[1]]), dia=hole_d))
        mate(d, bs, "axial", nested(d, bs, sb, round_face(bdoc, 2, dia=float(metric[1:]))), hole, "bolt set axis in hole 1",
             0.0, log)
        gw_ = _geo(app, wdoc.FullName)
        back_face_B = ref(d, fB, plane(fd, kf, ff[0] if near_face(fB, zB) == ff[1] else ff[1]))
        mate(d, bs, "planar", nested(d, bs, sw, plane(wdoc, kw_, gw_["lo"][kw_])), back_face_B,
             "bolt set washer on flange B back face", 0.0, log)
        # pattern: sketch circle on hole 1 + circular pattern about the valve axis -> assembly pattern
        # LAYOUT sketch (a ProfileSets profile is not ended -> the pattern is lost on save/reopen, tested 04-12-2026)
        lay = d.Layouts.Add(d.AsmRefPlanes.Item(1), 1)[0]              # Top (xy): normal = valve axis z
        p = lay.Profile
        circ = p.Circles2d.AddByCenterRadius(hw[0] / 1000, hw[1] / 1000, hole_d / 2000)
        pat = p.CircularPatterns2d.AddByCircleEx([circ], 1, 0.0, 0.0, hw[0] / 1000, hw[1] / 1000, 1, 0,
                                                 len(holes), 2 * math.pi)
        n0 = d.Occurrences.Count
        d.AssemblyPatterns.Create("BOLT SET PATTERN", [bs], pat, circ)
        d.UpdateAll()
        try:
            d.Layouts.Visible = False
        except pythoncom.com_error:
            pass
        log(f"bolt set pattern on the layout sketch: {d.Occurrences.Count - n0 + 1} of {len(holes)} holes")
        _hide_cs(d)
        d.Save()
    finally:
        d.Close(False)
    log(f"{os.path.basename(path)}: valve sub-assembly saved")
    return path


def mount_in_line(asm, va_path, line, leg, reducer, at_mm, bore_dia, up=(0.0, 0.0, 1.0), log=print, follow_leg=False):
    """Place the valve sub-assembly on leg `leg` of route sketch `line` (valve axis z along the leg, handle y up)
    and MATE it to the reducer: axial + planar slide (offset = position) + planar clocking (handle up)."""
    sk = next(asm.Sketches3D.Item(i) for i in range(1, asm.Sketches3D.Count + 1) if asm.Sketches3D.Item(i).Name == line)
    pts, _ = sr.sketch_chain(sk)
    p, q = [v * 1000 for v in pts[leg - 1]], [v * 1000 for v in pts[leg]]
    L = math.dist(p, q)
    dvec = tuple(round((q[k] - p[k]) / L) for k in range(3))
    origin = [p[k] + dvec[k] * at_mm for k in range(3)]
    x = (up[1] * dvec[2] - up[2] * dvec[1], up[2] * dvec[0] - up[0] * dvec[2], up[0] * dvec[1] - up[1] * dvec[0])
    m = [*x, 0.0, *up, 0.0, *dvec, 0.0, *[v / 1000 for v in origin], 1.0]
    va = asm.Occurrences.AddWithMatrix(va_path, m)
    asm.UpdateAll()
    ifl.unground([va])
    sv, vdoc = sub_of(va, "PBFV")
    # geometry FIRST (it may open + close the part file), then the live occurrence document (else: disconnected)
    gr = _geo(asm.Application, reducer.OccurrenceFileName)
    rd = reducer.OccurrenceDocument
    kr = gr["k"]
    cone = ref(asm, reducer, round_face(rd, kr, kinds=(CONE, CYL)))
    mate(asm, va, "axial", nested(asm, va, sv, round_face(vdoc, 2, dia=bore_dia)), cone, f"{va.Name} axis = reducer axis", 0.0, log)
    # slide: VA Top plane (through the valve centre, normal = flow) to the reducer end face nearest the valve
    ends = [(abs(math.dist(pr._world(reducer, [gr[s_][kr] if j == kr else 0.0 for j in range(3)]), origin)), gr[s_][kr])
            for s_ in ("lo", "hi")]
    dist, at = min(ends)
    slide = mate(asm, va, "planar", _plane_refs(asm, va, va.OccurrenceDocument)[1], ref(asm, reducer, plane(rd, kr, at)),
                 f"{va.Name} slide from the reducer end", dist, log)
    clock(asm, va, va.OccurrenceDocument, reducer, rd, dvec, f"{va.Name} handle up", log)
    # FOLLOW the leg (user 04-12-2026: leg 1400 -> 300 left the valve 400 mm beyond the elbow): slide offset =
    # fraction x the leg's driving dimension, so the valve keeps its relative place on the leg after any edit
    dim = next((dm for dm, j in sr.dimension_pairs(sk, sr.sketch_chain(sk)[1]) if j == leg - 1 and dm.Constraint), None)
    # default (user 04-12-2026 11:57): the slide mate stays a plain value the designer edits in the mate itself
    if follow_leg and dim is not None:
        frac = round(at_mm / L, 4)
        sign = "-" if slide.Offset < 0 else ""
        asm.Variables.Edit(asm.Variables.GetName(slide), f"{sign}{frac} * {dim.DisplayName}")
        asm.UpdateAll()
        log(f"{va.Name}: slide = {sign}{frac} x {dim.DisplayName} (leg {leg}) - follows leg edits")
    else:
        log(f"{va.Name}: slide offset is a plain value - edit it in the mate (check: it must stay < leg {leg} length)")
    log(f"{va.Name}: mated to {reducer.Name} - slide offset {round(slide.Offset * 1000, 1)} mm")
    return va, slide


# ---------------------------------------------------------------- FLANGED valve (3-way etc.) sub-assembly
_LAYOUT_PLANE = {0: 2, 1: 3, 2: 1}       # port axis local k -> AsmRefPlanes item normal to it (Right / Front / Top)


def _port_geo(vd, k, sign, od):
    """Raised-face coordinate, valve-flange back coordinate and port bore face of the port on local axis k, side sign."""
    o = [q for q in range(3) if q != k]
    planes = []
    for f, t, lo, hi in faces(vd):
        if t != PLANE or hi[k] - lo[k] > 0.02:
            continue
        if abs(lo[o[0]] + hi[o[0]]) > 1 or abs(lo[o[1]] + hi[o[1]]) > 1 or sign * lo[k] <= 0:
            continue
        size = min(hi[o[0]] - lo[o[0]], hi[o[1]] - lo[o[1]])
        if size > 0.9 * od:
            planes.append((lo[k], size))
    rf = max(planes, key=lambda x: sign * x[0])[0]                        # outermost = raised face
    big = max(sz for _, sz in planes)
    back = min((c for c, sz in planes if sz > big - 1.0), key=lambda c: sign * c)   # flange back = innermost OD ring
    cands = []
    for f, t, lo, hi in faces(vd):
        if t != CYL or hi[k] - lo[k] < 2:
            continue
        e = [hi[q] - lo[q] for q in o]
        cen = [(hi[q] + lo[q]) / 2 for q in o]
        if abs(e[0] - e[1]) > 0.5 or abs(cen[0]) > 0.5 or abs(cen[1]) > 0.5 or not (0.7 * od < e[0] < 1.1 * od):
            continue
        cands.append((sign * (lo[k] + hi[k]) / 2, f))
    bore = max(cands, key=lambda x: x[0])[1]                              # the bore cylinder nearest the port
    return rf, back, bore


def build_flanged_valve(app, valve_file, dn, od, parts_dir, folder, ports, stub_ports=("A",), std="ASME CLASS 150",
                        pipe_moc="SS316L", pipe_cls="SCH-10", flange_moc="SS316", fastener_moc="SS316", log=print):
    """VA-<valve>.asm for a FLANGED valve: valve grounded; per port (ports = {"A": (k, sign), ...} local axis + side)
    EPDM gasket (axial + planar on the raised face), stub end on stub_ports (axial + lap on the gasket), LJ flange
    (axial + front face + clocking), ONE bolt set in hole 1 (axial + washer on the flange back) + assembly pattern on a
    layout sketch. Returns (path, {port: {"stub_end_mm": pipe-end point of its stub end or None, "face_mm": outer face}})."""
    vfile = sr.local_fitting(valve_file, parts_dir)
    path = os.path.join(folder, "VA-" + os.path.splitext(os.path.basename(vfile))[0] + ".asm")
    if os.path.exists(path):
        raise MateError(f"{path} exists - never overwrite")
    files = ifl.parts(dn, std, pipe_moc, pipe_cls, flange_moc, "EPDM")
    stub, flange, gasket = (sr.local_fitting(files[k], parts_dir) for k in ("stub", "flange", "gasket"))
    gs, gf, gg = (_geo(app, x) for x in (stub, flange, gasket))     # geometry FIRST (opens + closes parts)
    ks, lap_face, pipe_end, lap_thk, Ls = ifl._stub_geo(gs)
    kf, tf, hole_d, holes = ifl._flange_geo(gf)
    kg = gg["k"]; tg = gg["hi"][kg] - gg["lo"][kg]
    metric = ifl._metric(hole_d)
    gn = _geo(app, sr.local_fitting(fs.fasteners(metric, 0, fastener_moc)[2], parts_dir))
    tn = gn["hi"][gn["k"]] - gn["lo"][gn["k"]]
    tw = 3.0
    sgn_s = 1.0 if pipe_end > lap_face else -1.0
    d = app.Documents.Add("SolidEdge.AssemblyDocument", sr.ASM_TEMPLATE)
    d.SaveAs(path)
    info = {}
    try:
        v = d.Occurrences.AddWithMatrix(vfile, IDENT)
        d.UpdateAll()
        vd = v.OccurrenceDocument
        for name, (k, sign) in ports.items():
            w = [0.0, 0.0, 0.0]; w[k] = sign
            rf, vback, bore_f = _port_geo(vd, k, sign, od)
            at = lambda dist, k=k, rf=rf, sign=sign: [0.0 if q != k else rf + sign * dist for q in range(3)]
            bore = ref(d, v, bore_f)
            log(f"port {name}: axis {'xyz'[k]}{'+' if sign > 0 else '-'}, raised face {rf}, valve flange back {vback}")
            # gasket
            ag = [0.0] * 3; ag[kg] = gg["lo"][kg]
            ga = fs._place(d, gasket, fs._frame(kg, w), ag, at(0.0))
            d.UpdateAll(); ifl.unground([ga]); gd = ga.OccurrenceDocument
            mate(d, ga, "axial", ref(d, ga, round_face(gd, kg, dia=od)), bore, f"{name} gasket axis", 0.0, log)
            mate(d, ga, "planar", ref(d, ga, plane(gd, kg, gg["lo"][kg])), ref(d, v, plane(vd, k, rf)),
                 f"{name} gasket on raised face", 0.0, log)
            outer_g = ref(d, ga, plane(gd, kg, gg["hi"][kg]))
            front_target, x_front = outer_g, tg
            stub_end = None
            if name in stub_ports:
                st = fs._place(d, stub, fs._frame(ks, [sgn_s * c for c in w]),
                               [0.0 if q != ks else lap_face for q in range(3)], at(tg))
                d.UpdateAll(); ifl.unground([st]); sd = st.OccurrenceDocument
                mate(d, st, "axial", ref(d, st, round_face(sd, ks, dia=od)), bore, f"{name} stub end axis", 0.0, log)
                mate(d, st, "planar", ref(d, st, plane(sd, ks, lap_face)), outer_g, f"{name} stub lap on gasket", 0.0, log)
                front_target = ref(d, st, plane(sd, ks, lap_face + sgn_s * lap_thk))
                x_front = tg + lap_thk
                stub_end = at(tg + Ls)
            fo = fs._place(d, flange, fs._frame(kf, w), [0.0] * 3, at(x_front + tf / 2))
            d.UpdateAll(); ifl.unground([fo]); fd = fo.OccurrenceDocument
            ff = sorted({round(lo[kf], 2) for f_, t_, lo, hi in faces(fd) if t_ == PLANE and hi[kf] - lo[kf] < 0.02
                         and max(hi[q] - lo[q] for q in range(3) if q != kf) > 0.9 * (gf["hi"][(kf + 1) % 3] - gf["lo"][(kf + 1) % 3])})
            ff = [ff[0], ff[-1]]
            near = min(ff, key=lambda c: abs(pr._world(fo, [0.0 if q != kf else c for q in range(3)])[k] - at(x_front)[k]))
            far = ff[1] if near == ff[0] else ff[0]
            mate(d, fo, "axial", ref(d, fo, round_face(fd, kf, dia=od + 2.5)), bore, f"{name} flange axis", 0.0, log)
            mate(d, fo, "planar", ref(d, fo, plane(fd, kf, near)), front_target, f"{name} flange face", 0.0, log)
            clock(d, fo, fd, v, vd, w, f"{name} flange clocking", log)
            # one bolt set: head on our flange back, nut on the valve flange back
            back_ours = x_front + tf                                    # distance from the raised face
            grip = back_ours + sign * (rf - vback) * 1.0
            grip = abs(grip)
            bs_path, blen = build_boltset(app, metric, grip + 2 * tw + tn + 4.0, grip, parts_dir, folder, fastener_moc, log)
            h_loc = holes[0]
            hw = pr._world(fo, h_loc)
            org = [hw[q] if q != k else at(back_ours + tw)[k] for q in range(3)]
            rows = fs._frame(2, w)
            bs = d.Occurrences.AddWithMatrix(bs_path, [*rows[0], 0.0, *rows[1], 0.0, *rows[2], 0.0,
                                                       *[c / 1000 for c in org], 1.0])
            d.UpdateAll(); ifl.unground([bs])
            sb, bdoc = sub_of(bs, "BOLT")
            sw, wdoc = sub_of(bs, "WASHER")
            gw_ = _geo(app, wdoc.FullName) if False else None
            kw_ = 2
            wlo = min(lo[kw_] for f_, t_, lo, hi in faces(wdoc) if t_ == PLANE and hi[kw_] - lo[kw_] < 0.02)
            o2 = [q for q in range(3) if q != kf]
            hole = ref(d, fo, round_face(fd, kf, (h_loc[o2[0]], h_loc[o2[1]]), dia=hole_d))
            mate(d, bs, "axial", nested(d, bs, sb, round_face(bdoc, 2, dia=float(metric[1:]))), hole,
                 f"{name} bolt set in hole 1", 0.0, log)
            mate(d, bs, "planar", nested(d, bs, sw, plane(wdoc, kw_, wlo)), ref(d, fo, plane(fd, kf, far)),
                 f"{name} bolt set washer on flange back", 0.0, log)
            lay = d.Layouts.Add(d.AsmRefPlanes.Item(_LAYOUT_PLANE[k]), 1)[0]
            pf = lay.Profile
            try:
                uv = pf.Convert3DCoordinate(hw[0] / 1000, hw[1] / 1000, hw[2] / 1000)
                u2, v2 = float(uv[0]), float(uv[1])
            except Exception:                                           # noqa: BLE001
                oo = [q for q in range(3) if q != k]
                u2, v2 = hw[oo[0]] / 1000, hw[oo[1]] / 1000
            circ = pf.Circles2d.AddByCenterRadius(u2, v2, hole_d / 2000)
            pat = pf.CircularPatterns2d.AddByCircleEx([circ], 1, 0.0, 0.0, u2, v2, 1, 0, len(holes), 2 * math.pi)
            n0 = d.Occurrences.Count
            d.AssemblyPatterns.Create(f"BOLT SET PATTERN {name}", [bs], pat, circ)
            d.UpdateAll()
            log(f"port {name}: bolt set pattern {d.Occurrences.Count - n0 + 1} of {len(holes)} holes")
            info[name] = {"stub_end_mm": stub_end, "axis": w, "outer_mm": at(x_front + tf)}
        try:
            d.Layouts.Visible = False
        except pythoncom.com_error:
            pass
        _hide_cs(d)
        d.Save()
    finally:
        d.Close(False)
    log(f"{os.path.basename(path)}: flanged valve sub-assembly saved")
    return path, info


def mount_on_planes(asm, va_path, origin_mm, slide_axis, log=print):
    """Place a valve sub-assembly (identity rotation) at origin_mm in a LINE assembly with no reducer / equipment and
    mate it to the line's base planes: 2 planar ALIGN through the run axis + 1 planar SLIDE (plain value = position
    along slide_axis 0/1/2, edit it to move the valve)."""
    m = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *[c / 1000 for c in origin_mm], 1]
    va = asm.Occurrences.AddWithMatrix(va_path, m)
    asm.UpdateAll()
    ifl.unground([va])
    own = _plane_refs(asm, va, va.OccurrenceDocument)
    base = {i: asm.AsmRefPlanes.Item(i) for i in (1, 2, 3)}
    normal_axis = {1: 2, 2: 0, 3: 1}                                   # Top z, Right x, Front y
    slide = None
    for i in (1, 2, 3):
        ax = normal_axis[i]
        off = origin_mm[ax]
        r = mate(asm, va, "planar", own[i], base[i], f"{va.Name} {'slide' if ax == slide_axis else 'axis'} plane "
                 f"{'xyz'[ax]}", off, log)
        if ax == slide_axis:
            slide = r
    log(f"{va.Name}: on the line planes, slide = {round(slide.Offset * 1000, 1)} mm (plain value, edit it)")
    return va, slide
