"""MECH-Design > Piping design, stage 3: replace the stage-2 grounds with assembly relationships (solid-edge-xpresroute).

Per route, walking from the start (stage 2 has already put every part in its correct pose):
  first pipe : stays grounded (anchor)
  elbow k    : mate(inlet ring face, previous pipe end face)
               + planar align(elbow ref plane parallel to the route plane, assembly plane through it)
               + planar align(elbow ref plane normal to the outlet leg, assembly plane through it)
  pipe k>0   : axial(pipe cylinder, its 3D sketch line) with rotation locked + mate(start face, elbow outlet ring face)

Anti-flip guard (verified need, 17-11-2026: a wrong NormalsAligned solved "upside down" - pipe reversed, elbow turned):
every relation is checked right after it is added - it must solve AND leave every part of the route in its stage-2
pose. Otherwise the relation is deleted, the poses are restored and the other flag is tried. When nothing works the
part is grounded again and the reason is logged.

Verified calls (solidedge-api.md): asm.CreateReference(occ, face); Relations3d.AddPlanar(r1, r2, NormalsAligned, [x,y,z],
[x,y,z]); AddAxial(ref, sketch_line, NormalsAligned); AxialRelation3d.FixedRotate; AddGround(occ); .Status/.DetailedStatus;
AsmRefPlanes.AddParallelByDistance(ParentPlane, Distance, NormalSide, Pivot, PivotOrigin, Local); RefPlane.GetNormal/GetRootPoint.
Only orthogonal routes (the planner already requires this).
"""
import math

Q_PLANE, Q_CYL = 6, 10
IG_NORMAL_SIDE, IG_REVERSE_NORMAL_SIDE = 2, 1        # ReferenceElementConstants
BASE = {(0, 0, 1): 1, (1, 0, 0): 2, (0, 1, 0): 3}    # asm base planes: 1 Top (xy), 2 Right (yz), 3 Front (xz)
TOL_T, TOL_R = 2e-5, 1e-4                            # pose tolerance: 0.02 mm, rotation matrix entries


# ------------------------------------------------------------------ small maths
def _sub(a, b): return [a[i] - b[i] for i in range(3)]
def _add(a, b): return [a[i] + b[i] for i in range(3)]
def _mul(a, s): return [a[i] * s for i in range(3)]
def _dot(a, b): return sum(a[i] * b[i] for i in range(3))
def _len(a): return math.sqrt(_dot(a, a))
def _unit(a): n = _len(a); return [v / n for v in a] if n > 1e-12 else [0.0, 0.0, 0.0]
def _cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _axis_of(v):
    """(axis index, sign) of an axis-aligned unit vector."""
    k = max(range(3), key=lambda i: abs(v[i]))
    return k, (1.0 if v[k] > 0 else -1.0)


def _perp(n):
    k, _ = _axis_of(n)
    return [0.0, 0.0, 1.0] if k != 2 else [1.0, 0.0, 0.0]


def _arr(v):
    """COM out-params come back as (ret, array) or array; take the 3 numbers."""
    v = list(v)
    if len(v) == 2 and not isinstance(v[0], (int, float)):
        v = list(v[1])
    return [float(x) for x in v[-3:]] if len(v) >= 3 else v


# ------------------------------------------------------------------ occurrence geometry
def mat(o):
    m = o.GetMatrix()
    return list(m[1] if isinstance(m, tuple) and len(m) == 2 and not isinstance(m[0], float) else m)


def xf(m, p):
    return [p[0] * m[0] + p[1] * m[4] + p[2] * m[8] + m[12], p[0] * m[1] + p[1] * m[5] + p[2] * m[9] + m[13],
            p[0] * m[2] + p[1] * m[6] + p[2] * m[10] + m[14]]


def xv(m, v):
    return [v[0] * m[0] + v[1] * m[4] + v[2] * m[8], v[0] * m[1] + v[1] * m[5] + v[2] * m[9], v[0] * m[2] + v[1] * m[6] + v[2] * m[10]]


def same_pose(a, b):
    return all(abs(a[i] - b[i]) <= TOL_R for i in range(12)) and all(abs(a[i] - b[i]) <= TOL_T for i in (12, 13, 14))


def _faces(o, q):
    fs = o.OccurrenceDocument.Models.Item(1).Body.Faces(q)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def _centre(o, ent):
    import se_common as se
    mn, mx = se.dyn(ent).GetRange()
    return xf(mat(o), [(a + b) / 2 for a, b in zip(mn, mx)])


def _nearest_face(o, q, target):
    fs = _faces(o, q)
    return min(fs, key=lambda f: _len(_sub(_centre(o, f), target))) if fs else None


def _ref_planes_world(o):
    """[(plane, world normal, world root point)] of the part's reference planes."""
    out = []
    rps = o.OccurrenceDocument.RefPlanes
    m = mat(o)
    for i in range(1, rps.Count + 1):
        p = rps.Item(i)
        try:
            n = _unit(xv(m, _arr(p.GetNormal())))
            r = xf(m, _arr(p.GetRootPoint()))
        except Exception:
            continue
        out.append((p, n, r))
    return out


# ------------------------------------------------------------------ relations
def _is_ground_of(rel, o):
    try:
        return rel.Occurrence.Name == o.Name          # only GroundRelation3d has .Occurrence
    except Exception:
        return False


def unground(asm, o):
    n = 0
    R = asm.Relations3d
    for i in range(R.Count, 0, -1):
        r = R.Item(i)
        if _is_ground_of(r, o):
            r.Delete(); n += 1
    return n


def reground(asm, o):
    try:
        asm.Relations3d.AddGround(o)
    except Exception:
        pass


class Guard:
    """Adds one relation at a time and keeps it only if it solves without moving any watched occurrence."""

    def __init__(self, asm, watched, log):
        self.asm, self.watched, self.log = asm, watched, log
        self.pose = {o.Name: mat(o) for o in watched}

    def restore(self):
        for o in self.watched:
            if not same_pose(mat(o), self.pose[o.Name]):
                try:
                    o.PutMatrix(self.pose[o.Name], True)
                except Exception:
                    pass

    def add(self, tag, attempts):
        """attempts: [(label, fn)] tried in order. Returns (relation, label) or (None, reason)."""
        last = "no attempt"
        for label, fn in attempts:
            try:
                rel = fn()
            except Exception as ex:
                last = f"{label}: refused ({str(ex)[:60]})"
                continue
            try:
                ok = rel.Status == 1
                det = rel.DetailedStatus
            except Exception:
                ok, det = False, "?"
            moved = [o.Name for o in self.watched if not same_pose(mat(o), self.pose[o.Name])]
            if ok and not moved:
                return rel, label
            last = f"{label}: " + ("moved " + ", ".join(moved) if moved else f"not solved (detailed {det})")
            try:
                rel.Delete()
            except Exception:
                pass
            self.restore()
        self.log(f"  {tag}: {last}")
        return None, last


def _involves(rel, o):
    for attr in ("Occurrence1", "Occurrence2"):
        try:
            if getattr(rel, attr).Name == o.Name:
                return True
        except Exception:
            pass
    return False


def drop_relations(asm, o):
    """Delete every non-ground relation that involves o (used when a part falls back to grounded)."""
    R = asm.Relations3d
    for i in range(R.Count, 0, -1):
        rr = R.Item(i)
        if _involves(rr, o):
            try:
                rr.Delete()
            except Exception:
                pass


# ------------------------------------------------------------------ assembly planes
class Planes:
    """Assembly reference planes parallel to the base planes, one per (axis, coordinate), hidden."""

    def __init__(self, asm):
        self.asm, self.cache = asm, {}

    def at(self, axis, coord):
        key = (axis, round(coord, 6))
        if key in self.cache:
            return self.cache[key]
        n = tuple(1 if i == axis else 0 for i in range(3))
        base = self.asm.AsmRefPlanes.Item(BASE[n])
        if abs(coord) < 1e-9:
            self.cache[key] = base
            return base
        plane = None
        for side in (IG_NORMAL_SIDE, IG_REVERSE_NORMAL_SIDE):
            # only the 3 required args: passing None for Pivot/PivotOrigin is a type mismatch (tested 17-11-2026).
            # Base plane normals are not all +axis (Front (xz) is -Y), hence the root-point check and the second side.
            p = self.asm.AsmRefPlanes.AddParallelByDistance(base, abs(coord), side)
            try:
                got = _arr(p.GetRootPoint())[axis]
            except Exception:
                got = None
            if got is not None and abs(got - coord) < 1e-6:
                plane = p
                break
            p.Delete()
        if plane is None:
            raise RuntimeError(f"could not place an assembly plane at {'xyz'[axis]}={coord:.4f}")
        try:
            plane.Visible = False
        except Exception:
            pass
        self.cache[key] = plane
        return plane


# ------------------------------------------------------------------ stage 3
def mate_route(asm, route, pts, lines, pipes, elbows, log):
    """pts in metres; lines = sketch lines per segment; pipes per segment; elbows per interior point.
    Returns per-occurrence results [{name, kind, state, relations}]."""
    ref = asm.CreateReference
    R = asm.Relations3d
    planes = Planes(asm)
    od = (route.get("od") or 0) / 1000.0
    wall = (route.get("wall") or 0) / 1000.0
    r_mid = max(od / 2 - (wall / 2 if wall else od * 0.05), 0.002)
    results = [dict(name=pipes[0].Name, kind="pipe", state="grounded (anchor)", relations=[])]
    watched = [pipes[0]]

    def ring_point(c, n):
        return _add(c, _mul(_perp(n), r_mid))

    for k, elbow in enumerate(elbows, start=1):
        corner = pts[k]
        d_in, d_out = _unit(_sub(pts[k], pts[k - 1])), _unit(_sub(pts[k + 1], pts[k]))
        n_route = _unit(_cross(d_in, d_out))
        prev_pipe, next_pipe = pipes[k - 1], pipes[k]

        # ---- elbow
        unground(asm, elbow)
        watched.append(elbow)
        g = Guard(asm, watched, log)
        res = dict(name=elbow.Name, kind="elbow", state="mated", relations=[])
        ring = [f for f in _faces(elbow, Q_PLANE)]
        port_in = min(ring, key=lambda f: _dot(_sub(_centre(elbow, f), corner), d_in)) if ring else None
        port_out = max(ring, key=lambda f: _dot(_sub(_centre(elbow, f), corner), d_out)) if ring else None
        ok = port_in is not None and port_out is not None
        if ok:
            c_in = _centre(elbow, port_in)
            pipe_end = _nearest_face(prev_pipe, Q_PLANE, c_in)
            pt = ring_point(c_in, d_in)
            rel, lab = g.add(f"{elbow.Name} mate inlet", [
                (f"mate na={na}", (lambda na=na: R.AddPlanar(ref(elbow, port_in), ref(prev_pipe, pipe_end), na, pt, pt)))
                for na in (False, True)])
            ok = rel is not None
            if ok:
                res["relations"].append("mate inlet ring to pipe end")
        rps = _ref_planes_world(elbow) if ok else []
        for want, tag in ((n_route, "route plane"), (d_out, "outlet-leg plane")):
            if not ok:
                break
            cand = [(p, n, r) for p, n, r in rps if abs(abs(_dot(n, want)) - 1) < 1e-4]
            if not cand:
                ok = False
                log(f"  {elbow.Name}: no elbow reference plane parallel to the {tag}")
                break
            p, n, r = cand[0]
            axis, _ = _axis_of(want)
            target = planes.at(axis, r[axis])
            rel, lab = g.add(f"{elbow.Name} align {tag}", [
                (f"align na={na}", (lambda na=na, p=p, target=target, r=r: R.AddPlanar(ref(elbow, p), target, na, r, r)))
                for na in (True, False)])
            ok = rel is not None
            if ok:
                res["relations"].append(f"align {tag}")
        if not ok:
            drop_relations(asm, elbow)                    # drop this elbow's partial relations, ground it again
            g.restore()
            reground(asm, elbow)
            res["state"] = "grounded (relations did not solve cleanly)"
        results.append(res)

        # ---- next pipe
        unground(asm, next_pipe)
        watched.append(next_pipe)
        g = Guard(asm, watched, log)
        res = dict(name=next_pipe.Name, kind="pipe", state="mated", relations=[])
        cyls = _faces(next_pipe, Q_CYL)
        ok = bool(cyls)
        if ok:
            cyl = cyls[0]
            rel, lab = g.add(f"{next_pipe.Name} axial to sketch line", [
                (f"axial na={na}", (lambda na=na: R.AddAxial(ref(next_pipe, cyl), lines[k], na))) for na in (False, True)])
            ok = rel is not None
            if ok:
                try:
                    rel.FixedRotate = True
                except Exception:
                    pass
                if not same_pose(mat(next_pipe), g.pose[next_pipe.Name]):
                    g.restore()
                res["relations"].append("axial to sketch line (rotation locked)")
        if ok:
            out_face = port_out if port_out is not None else _nearest_face(elbow, Q_PLANE, corner)
            c_out = _centre(elbow, out_face)
            start = _nearest_face(next_pipe, Q_PLANE, c_out)
            pt = ring_point(c_out, d_out)
            rel, lab = g.add(f"{next_pipe.Name} mate start", [
                (f"mate na={na}", (lambda na=na: R.AddPlanar(ref(next_pipe, start), ref(elbow, out_face), na, pt, pt)))
                for na in (False, True)])
            ok = rel is not None
            if ok:
                res["relations"].append("mate start face to elbow outlet ring")
        if not ok:
            drop_relations(asm, next_pipe)
            g.restore()
            reground(asm, next_pipe)
            res["state"] = "grounded (relations did not solve cleanly)"
        results.append(res)
    return results
