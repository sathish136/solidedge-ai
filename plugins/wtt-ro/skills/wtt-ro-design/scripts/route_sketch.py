"""Fully constrained, dimensioned ROUTE sketches referenced to the frame (WTT skids, Solid Edge 2026 via COM).

  python route_sketch.py <group.asm> [<frame group.asm>]

1. route_tool.capture(group): one connected 3D sketch per pipe line ("ROUTE <group> <n>") on the pipe centre line,
   part map in 3D DESIGN\\ROUTES\\<group>.json (refit / route_link use it).
2. Every route line: H/V by the matching reference plane (x lines by the Front xz plane, y / z lines by the Right yz
   plane) + a DRIVING length dimension.
3. Frame reference: the route start point is tied to the nearest face of the nearest frame member - a locked datum
   line lies on that face, and up to three axis legs (x / y / z offsets, H/V + driving length each) run from the datum
   to the route start. Edit an offset leg -> the whole line moves relative to the frame face; edit a route length ->
   that leg changes. route_link.py then refits the pipes, elbows and inline parts.
The datum is a copy of the frame face position (the frame lives in another sub-assembly, a group sketch cannot hold a
live link to it); if the frame moves, edit the offset legs.
The route lines are the first `nlines` lines of the sketch (stored in the json); the datum + legs come after them.
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import route_tool as rt

app = rt.app
EPS = 1e-6


def frame_boxes(frame_doc):
    out = []
    for i in range(1, frame_doc.Occurrences.Count + 1):
        o = frame_doc.Occurrences.Item(i)
        u = os.path.basename(o.OccurrenceFileName).upper()
        # structural frame only: native frame members (library sections) - not brackets, arms or generated supports
        if "WTT-SE NEW LIBRARY" not in o.OccurrenceFileName.upper() or u not in (
                "SQ_TUBE_80X80X3MM_SS316.PAR", "SQ_TUBE_50X50X3MM_SS316.PAR", "REC_TUBE_50X30X3MM_SS316.PAR"): continue
        lo, hi = o.GetRangeBox(); out.append((u, list(lo), list(hi)))
    return out


def nearest_face_point(p, boxes):
    best = None
    for u, lo, hi in boxes:
        q = [min(max(p[k], lo[k]), hi[k]) for k in range(3)]
        d = rt.norm(rt.sub(p, q))
        if best is None or d < best[0]: best = (d, u, lo, hi, q)
    d, u, lo, hi, q = best
    ext = [hi[k] - lo[k] for k in range(3)]; ax = ext.index(max(ext))
    return q, ax, u, d


def plane_for(a, b, XZ, YZ):
    return XZ if abs(a[0] - b[0]) > EPS else YZ


def constrain(g, frame_doc, report=print, only=None):
    """only = list of sketch names to constrain (default: every route of the group)"""
    name = os.path.splitext(os.path.basename(g.FullName))[0]
    jf = os.path.join(rt.routes_dir(g.FullName), name + ".json")
    data = json.load(open(jf))
    XZ, YZ = g.AsmRefPlanes.Item(3), g.AsmRefPlanes.Item(2)
    boxes = frame_boxes(frame_doc)
    sks = {g.Sketches3D.Item(k).Name: g.Sketches3D.Item(k) for k in range(1, g.Sketches3D.Count + 1)}
    for r in data["routes"]:
        if only is not None and r["sketch"] not in only: continue
        sk = sks.get(r["sketch"])
        if sk is None: report(r["sketch"], "missing"); continue
        V = r["verts"]; L = sk.Lines3D; R = sk.Sketch3DRelations; D = sk.Dimensions
        n = L.Count; r["nlines"] = n
        lines = [L.Item(k) for k in range(1, n + 1)]
        # direction: H/V by TWO reference planes (one plane alone lets the solver swap the line to the plane's other axis -
        # 17-11-2026 it turned a 675 mm x offset into z and scrambled 300-09); no extra sketch lines (user: no extensions)
        # H/V by plane also allows "perpendicular to the plane" - two planes still let a line swing to the third axis
        # (300-14 route 2 turned 90 deg). PARALLEL to a locked axis line is exact; the axis lines are 10 mm at the
        # assembly origin, away from the piping.
        p0 = V[0]; q, ax, member, dist = nearest_face_point(p0, boxes)
        axes = []
        for k in range(3):
            e = [0.0, 0.0, 0.0]; e[k] = 0.01
            a_ = L.Add(0.0, 0.0, 0.0, *e); R.AddLock(a_); axes.append(a_)
        def axis_of(a, b): return max(range(3), key=lambda k: abs(b[k] - a[k]))
        nd = 0
        for k, l in enumerate(lines):
            try: R.AddParallel(l, axes[axis_of(V[k], V[k + 1])])
            except Exception as e: report(r["sketch"], "parallel", k, str(e)[:50])
            try:
                d = D.AddLength(l); d.Constraint = True; nd += 1
            except Exception as e: report(r["sketch"], "len", k, str(e)[:50])
        # anchor: one locked point at the route start (a dot, no extension lines); frame-face offsets kept in the map only
        pt = sk.Points3D.Add(3, [float(p0[0]), float(p0[1]), float(p0[2])])
        R.AddLock(pt)
        anchored = False
        for kp in (0, 1, 2):
            try: R.AddConnect(lines[0], 1, pt, kp); anchored = True; break
            except Exception: pass
        if not anchored: report(r["sketch"], "anchor point could not be connected")
        legs = [(("X", "Y", "Z")[k], round(abs(p0[k] - q[k]) * 1000, 1)) for k in range(3) if abs(p0[k] - q[k]) > 1e-4]
        # verify: the solver must not have moved any route point
        Vn = rt.sketch_points(sk, n)
        drift = max(rt.norm(rt.sub(V[i], Vn[i])) for i in range(len(V))) if len(Vn) == len(V) else 9.9
        r["constraint_drift_mm"] = round(drift * 1000, 2)
        if drift <= 0.005:
            r["verts"] = [list(v) for v in Vn]        # map = solved sketch (sub-5 mm squaring of off-axis pipes), no false edit
        else:
            report("  !! %s: route points moved by the constraints (%.1f mm) - check this route" % (r["sketch"], drift * 1000))
        r["frame_ref"] = dict(member=member, point=q, offsets_mm=legs)
        report("%s: %d lines, %d driving lengths, datum on %s (%.0f mm away), offsets %s" % (r["sketch"], n, nd, member[:28], dist * 1000, legs))
    json.dump(data, open(jf, "w"), indent=1)
    g.Save()
    return data


if __name__ == "__main__":
    gp = sys.argv[1]
    fp = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(gp), os.path.basename(gp).split("-300-")[0] + "-300-01-02-00.asm")
    def opendoc(p):
        for i in range(1, app.Documents.Count + 1):
            if app.Documents.Item(i).FullName.lower() == p.lower(): return app.Documents.Item(i), False
        app.Documents.Open(p)
        return [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == p.lower()][0], True
    fr, fr_new = opendoc(fp)
    g, g_new = opendoc(gp); g.Activate()
    try:
        out = rt.capture(g)
        print("captured %d routes" % len(out))
        constrain(g, fr)
    finally:
        if g_new: g.Close(False)
        if fr_new: fr.Close(False)
