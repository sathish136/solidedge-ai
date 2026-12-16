"""Piping router for Solid Edge: chains WTT library pipes and fittings end to end.

Concepts
- A *fitting* is a library part with measured ports (se_ports.measure): each port has a
  centre c, outward normal n and ring radius r, in part coordinates.
- A *route* is an axis-aligned polyline.  Corners get elbows, straight runs get pipes
  cut to length, and in-line components (valves, adaptors, reducers, instruments) are
  inserted at a distance along a segment.  Branch tees spawn sub-routes.
- Placement uses full 4x4 matrices (Occurrence.PutMatrix): columns = images of the part
  axes, translation in the last row.  No Euler-angle guessing.

The router is deliberately simple (orthogonal runs only).  It gives the designer every
fitting in the right place and orientation; fine tuning is still theirs.
"""
import math
import os
import re
import shutil

import se_common as se
import se_ports

X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)


# ---------------------------------------------------------------------------- vector maths
def v_add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def v_sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def v_mul(a, s):
    return tuple(x * s for x in a)


def v_dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def v_len(a):
    return math.sqrt(v_dot(a, a))


def v_unit(a):
    l = v_len(a)
    return tuple(x / l for x in a) if l > 1e-12 else (0.0, 0.0, 0.0)


def v_neg(a):
    return tuple(-x for x in a)


def any_perp(d):
    """A unit vector perpendicular to d, preferring +Z (up) then +Y."""
    for cand in (Z, Y, X):
        p = v_sub(cand, v_mul(d, v_dot(cand, d)))
        if v_len(p) > 1e-6:
            return v_unit(p)
    return Y


def rotation_from_pairs(a1, a2, w1, w2):
    """3x3 rotation R (rows) with R a1 = w1 and R a2 = w2 (a1 perp a2, w1 perp w2)."""
    a1, w1 = v_unit(a1), v_unit(w1)
    a2 = v_unit(v_sub(a2, v_mul(a1, v_dot(a2, a1))))
    w2 = v_unit(v_sub(w2, v_mul(w1, v_dot(w2, w1))))
    a3, w3 = v_cross(a1, a2), v_cross(w1, w2)
    # R = W * A^T  where columns of A are a1,a2,a3 and columns of W are w1,w2,w3
    A = [[a1[i], a2[i], a3[i]] for i in range(3)]
    W = [[w1[i], w2[i], w3[i]] for i in range(3)]
    R = [[sum(W[i][k] * A[j][k] for k in range(3)) for j in range(3)] for i in range(3)]
    return R


def apply(R, v):
    return tuple(sum(R[i][j] * v[j] for j in range(3)) for i in range(3))


def se_matrix(R, t):
    """Solid Edge PutMatrix layout (verified with an asymmetric part): row i of the 4x4 is the world
    image of part axis i (row-vector convention, world = local * M), translation in the last row.
    R here is the usual column-convention rotation (world = R * local), so its columns become rows."""
    return [R[0][0], R[1][0], R[2][0], 0.0,
            R[0][1], R[1][1], R[2][1], 0.0,
            R[0][2], R[1][2], R[2][2], 0.0,
            t[0], t[1], t[2], 1.0]


# ---------------------------------------------------------------------------- fittings
class Fitting:
    """A library part with its ports resolved for a nominal size."""

    def __init__(self, path, kind, dn_mm=None, ports=None, up=None, info=None):
        self.path = path
        self.kind = kind
        self.dn = dn_mm
        if info is None:
            info = se_ports.measure_asm(path) if path.lower().endswith(".asm") else se_ports.measure(path)
        self.info = info
        self.up = up            # local vector that should point up (actuator/handle), optional
        self.ports = ports if ports is not None else self._pick_ports()

    def _pick_ports(self):
        """Main flow ports: boundary rings whose radius fits the DN (socket or butt)."""
        cands = [p for p in self.info.get("ports", []) if p["boundary"]]
        if self.dn:
            od = {8: 0.0137, 15: 0.0213, 20: 0.0267, 25: 0.0334, 32: 0.0422, 40: 0.0483, 50: 0.0603, 65: 0.073, 80: 0.0889}.get(self.dn, self.dn / 1000.0)
            lo_r = 0.2 * od if self.kind == "reducer" else 0.35 * od     # reducers keep their small end
            fit = [p for p in cands if lo_r <= p["r"] <= 2.0 * od]        # butt, socket or flanged ends
            if fit:
                cands = fit
        cands.sort(key=lambda p: -p["r"])
        return [dict(c=tuple(p["c"]), n=tuple(p["n"]), r=p["r"]) for p in cands]

    def port(self, i):
        return self.ports[i]

    def pair(self):
        """Two ports on a common axis, farthest apart (in-line components)."""
        best = None
        for i, a in enumerate(self.ports):
            for j, b in enumerate(self.ports):
                if i >= j:
                    continue
                if abs(v_dot(a["n"], b["n"]) + 1) < 0.05:     # opposite normals
                    d = v_len(v_sub(a["c"], b["c"]))
                    if best is None or d > best[0]:
                        best = (d, a, b)
        if best is None and len(self.ports) >= 2:
            return self.ports[0], self.ports[1]
        return (best[1], best[2]) if best else (None, None)

    def elbow_pair(self):
        for i, a in enumerate(self.ports):
            for j, b in enumerate(self.ports):
                if i != j and abs(v_dot(a["n"], b["n"])) < 0.05:
                    return a, b
        return self.ports[0], self.ports[1]

    def tee_ports(self):
        """(runA, runB, branch) for a tee."""
        a, b = self.pair()
        branch = next((p for p in self.ports if p is not a and p is not b), None)
        return a, b, branch


class Catalog:
    """Resolves (kind, dn, spec) to library files; copies them into the project PARTS folder."""

    def __init__(self, parts_dir, copy=True):
        self.parts_dir = parts_dir
        self.copy = copy
        self.entries = {}
        self.cache = {}

    def add(self, kind, dn, spec, rel, **kw):
        self.entries[(kind, dn, spec)] = (rel, kw)

    def path(self, rel):
        src = se.share_path(rel)
        if not os.path.exists(src):
            return None
        if not self.copy:
            return src
        dst = os.path.join(self.parts_dir, os.path.basename(src))
        if not os.path.exists(dst):
            os.makedirs(self.parts_dir, exist_ok=True)
            shutil.copy2(src, dst)
            for ext in (".cfg",):
                side = os.path.splitext(src)[0] + ext
                if os.path.exists(side):
                    shutil.copy2(side, os.path.splitext(dst)[0] + ext)
            if dst.lower().endswith(".asm"):
                # a library ASSEMBLY needs its part files beside it, or the copy is an empty shell (Solid Edge then draws a
                # placeholder triad per occurrence - the "XYZ on every vessel" of 05-11-2026)
                self.copy_asm_parts(src, self.parts_dir)
        return dst

    @staticmethod
    def copy_asm_parts(src_asm, dst_dir, depth=0):
        """Copy every file an assembly references (recursively) into dst_dir; raise when the source itself is empty."""
        app = se.connect()
        doc = app.Documents.Open(src_asm)
        try:
            n = doc.Occurrences.Count
            refs = []
            for i in range(1, n + 1):
                try:
                    refs.append(doc.Occurrences.Item(i).OccurrenceFileName)
                except Exception:
                    pass
        finally:
            doc.Close(False)
        if n == 0:
            raise RuntimeError(f"library assembly {os.path.basename(src_asm)} has no occurrences (empty shell) - not usable")
        for f in sorted(set(refs)):
            if not os.path.exists(f):
                continue
            d2 = os.path.join(dst_dir, os.path.basename(f))
            if not os.path.exists(d2):
                shutil.copy2(f, d2)
            if f.lower().endswith(".asm") and depth < 2:
                Catalog.copy_asm_parts(f, dst_dir, depth + 1)

    def get(self, kind, dn, spec):
        key = (kind, dn, spec)
        if key in self.cache:
            return self.cache[key]
        if key not in self.entries:
            raise KeyError(f"no library entry for {key}")
        rel, kw = self.entries[key]
        p = self.path(rel)
        if p is None:
            raise FileNotFoundError(rel)
        ports = kw.get("ports")
        info = None
        if ports:
            info = se_ports.measure_asm(p) if p.lower().endswith(".asm") else se_ports.measure(p)
        f = Fitting(p, kind, dn, ports=ports, up=kw.get("up"), info=info)
        self.cache[key] = f
        return f

    def has(self, kind, dn, spec):
        return (kind, dn, spec) in self.entries


# ---------------------------------------------------------------------------- placement
class Router:
    def __init__(self, asm, catalog, parts_dir, log):
        self.asm = asm
        self.cat = catalog
        self.parts_dir = parts_dir
        self.log = log            # callback(tag, file, matrix, note)
        self._pipe_cache = {}

    # -- low level ----------------------------------------------------------
    def put(self, path, R, t, tag, note=""):
        occ = self.asm.Occurrences.AddByFilename(path)
        occ.PutMatrix(se_matrix(R, t), True)
        self.log(tag, os.path.basename(path), t, note)
        return occ

    def place_inline(self, fit, p_in, d, tag, up=None, note="", flip=False):
        """Place an in-line fitting with its inlet port at p_in, flow direction d. Returns outlet point.

        flip=True swaps the two ports (an expander instead of a reducer, a check valve built backwards)."""
        a, b = fit.pair()
        if flip:
            a, b = b, a
        d = v_unit(d)
        up_local = fit.up or any_perp(a["n"])
        up_world = up or any_perp(d)
        if abs(v_dot(up_local, a["n"])) > 0.9:
            up_local = any_perp(a["n"])
        if abs(v_dot(up_world, d)) > 0.9:
            up_world = any_perp(d)
        R = rotation_from_pairs(a["n"], up_local, v_neg(d), up_world)
        t = v_sub(p_in, apply(R, a["c"]))
        self.put(fit.path, R, t, tag, note)
        return v_add(apply(R, b["c"]), t)

    def place_terminal(self, fit, p_in, d, tag, note=""):
        """Place a fitting with a single connection (end cap, hose collar on a header, instrument)."""
        a = fit.ports[0]
        d = v_unit(d)
        R = rotation_from_pairs(a["n"], any_perp(a["n"]), v_neg(d), any_perp(d))
        t = v_sub(p_in, apply(R, a["c"]))
        self.put(fit.path, R, t, tag, note)
        return R, t

    def place_elbow(self, fit, corner, d_in, d_out, tag, note=""):
        """Place a 90 deg elbow at a corner. Returns (pipe end before corner, pipe start after corner)."""
        a, b = fit.elbow_pair()
        d_in, d_out = v_unit(d_in), v_unit(d_out)
        R = rotation_from_pairs(a["n"], b["n"], v_neg(d_in), d_out)
        # corner in local coords: intersection of the two port axes
        A = v_dot(v_sub(b["c"], a["c"]), v_neg(a["n"]))
        corner_local = v_add(a["c"], v_mul(v_neg(a["n"]), A))
        t = v_sub(corner, apply(R, corner_local))
        self.put(fit.path, R, t, tag, note)
        return v_add(apply(R, a["c"]), t), v_add(apply(R, b["c"]), t)

    def place_tee(self, fit, p_in, d, branch_dir, tag, note=""):
        """In-line tee with branch pointing branch_dir. Returns (run outlet point, branch outlet point)."""
        a, b, c = fit.tee_ports()
        d, branch_dir = v_unit(d), v_unit(branch_dir)
        R = rotation_from_pairs(a["n"], c["n"], v_neg(d), branch_dir)
        t = v_sub(p_in, apply(R, a["c"]))
        self.put(fit.path, R, t, tag, note)
        return v_add(apply(R, b["c"]), t), v_add(apply(R, c["c"]), t)

    def pipe(self, lib_pipe, p_from, p_to, tag, note="", axis=X):
        """Straight pipe between two points (library pipe copied and LL set). `axis` is the part's own
        pipe axis (SE PIPES parts run along +X, the WTT-SE NEW LIBRARY pipes along +Y)."""
        d = v_sub(p_to, p_from)
        L = v_len(d)
        if L < 0.004:
            return
        key = (lib_pipe, int(round(L * 1000)))
        if key not in self._pipe_cache:
            fn = os.path.join(self.parts_dir, f"{os.path.splitext(os.path.basename(lib_pipe))[0]}_L{int(round(L*1000)):04d}.par")
            self._pipe_cache[key] = se.make_pipe(lib_pipe, fn, L)
        path = self._pipe_cache[key]
        d = v_unit(d)
        R = rotation_from_pairs(axis, any_perp(axis), d, any_perp(d))
        self.put(path, R, p_from, tag, note or f"L={int(round(L*1000))} mm")

    # -- routes -------------------------------------------------------------
    def route(self, spec, points, tag, inline=None, start=None, end=None, notes=""):
        """Run a line through axis-aligned points.

        spec: dict(pipe=<lib pipe path>, elbow=<Fitting>)
        inline: {segment_index: [(dist_from_segment_start, Fitting|('tee', Fitting, branch_dir, callback)|('terminal', Fitting, side_dir), tag), ...]}
        start/end: Fitting placed at the first/last point (inlet adaptor, end cap, ...).
        Returns dict(outlets=[...]) with branch outlet points for sub-routes.
        """
        inline = inline or {}
        outlets = {}
        cur = points[0]
        n = len(points)
        return self._route(spec, points, tag, inline, start, end, notes, outlets, cur, n)

    def _route(self, spec, points, tag, inline, start, end, notes, outlets, cur, n):
        axis = spec.get("axis", X)
        for i in range(n - 1):
            p0, p1 = points[i], points[i + 1]
            d = v_unit(v_sub(p1, p0))
            seg_end = p1
            seg_len = v_len(v_sub(p1, p0))
            # corner at p1 consumes an elbow if there is a following segment - but not where the run carries
            # straight on through the point (an elbow there turns sideways and leaves both pipes open)
            d_next = v_unit(v_sub(points[i + 2], p1)) if i + 1 < n - 1 else None
            if d_next is not None and spec.get("elbow") and v_dot(d, d_next) < 0.999:
                pe_in, pe_out = self.place_elbow(spec["elbow"], p1, d, d_next, f"{tag} ELBOW")
                seg_end = pe_in
                next_start = pe_out
            else:
                next_start = p1
            if i == 0 and start is not None:
                sa, sb = start.pair() if len(start.ports) > 1 else (start.ports[0], None)
                if sb is None:
                    # single-port fitting (end cap) closing the start of the run: open port faces along the flow
                    self.place_terminal(start, cur, v_neg(d), f"{tag} START", note=notes)
                else:
                    cur = self.place_inline(start, cur, d, f"{tag} START", note=notes)
            # in-line components on this segment, ordered by distance
            comps = sorted(inline.get(i, []), key=lambda c: c[0])
            for dist, comp, ctag in comps:
                # a component asked for beyond a short segment would drag a pipe past its corner into
                # the air (seen: a PI/PT 0.5 m along a 0.08 m drop hung below the floor) - keep it on the segment
                dist = min(dist, max(seg_len * 0.5, seg_len - 0.08))
                p_comp = v_add(p0, v_mul(d, dist))
                if v_dot(v_sub(p_comp, cur), d) > 0.004:
                    self.pipe(spec["pipe"], cur, p_comp, f"{tag} PIPE", axis=axis)
                if isinstance(comp, tuple) and comp[0] == "tee":
                    _, fit, bdir, cb = comp
                    cur, b_out = self.place_tee(fit, p_comp, d, bdir, ctag)
                    outlets[ctag] = (b_out, bdir)
                    if cb:
                        cb(b_out, bdir)
                elif isinstance(comp, tuple) and comp[0] == "terminal":
                    # instrument / collar welded on the pipe surface: stub port sits on the pipe wall
                    # (centreline + side * OD/2) with its normal pointing into the pipe
                    _, fit, side = comp
                    side = v_unit(side)
                    p_wall = v_add(p_comp, v_mul(side, spec.get("od", 0.0) / 2))
                    self.place_terminal(fit, p_wall, side, ctag)
                    outlets[ctag] = (p_wall, side)
                elif isinstance(comp, tuple) and comp[0] == "stub":
                    _, fit, side, length = comp
                    # welded branch stub: a short pipe/GP starting on the run centreline
                    a, b = fit.pair()
                    R = rotation_from_pairs(a["n"], any_perp(a["n"]), v_neg(side), any_perp(side))
                    t = v_sub(p_comp, apply(R, a["c"]))
                    self.put(fit.path, R, t, ctag)
                    outlets[ctag] = (v_add(apply(R, b["c"]), t), side)
                elif isinstance(comp, tuple) and comp[0] == "rev":
                    # in-line fitting built against the flow (expander, check valve on a branch routed backwards)
                    cur = self.place_inline(comp[1], p_comp, d, ctag, up=Z if abs(d[2]) < 0.5 else X, flip=True)
                elif isinstance(comp, tuple) and comp[0] == "chain":
                    # several in-line fittings back to back (chained reducers)
                    for j, c in enumerate(comp[1]):
                        flip = isinstance(c, tuple) and c[0] == "rev"
                        cur = self.place_inline(c[1] if flip else c, cur, d, f"{ctag} ({j+1})", up=Z if abs(d[2]) < 0.5 else X, flip=flip)
                else:
                    cur = self.place_inline(comp, p_comp, d, ctag, up=Z if abs(d[2]) < 0.5 else X)
            if i == n - 2 and end is not None:
                p_end = seg_end
                # end fitting occupies its own length back from the end point
                a, b = end.pair() if len(end.ports) > 1 else (end.ports[0], None)
                if b is not None:
                    L = v_len(v_sub(b["c"], a["c"]))
                    p_end = v_sub(seg_end, v_mul(d, L))
                    if v_dot(v_sub(p_end, cur), d) > 0.004:
                        self.pipe(spec["pipe"], cur, p_end, f"{tag} PIPE", axis=axis)
                    self.place_inline(end, p_end, d, f"{tag} END")
                else:
                    if v_dot(v_sub(seg_end, cur), d) > 0.004:
                        self.pipe(spec["pipe"], cur, seg_end, f"{tag} PIPE", axis=axis)
                    self.place_terminal(end, seg_end, d, f"{tag} END")      # cap dome outward (+d): open face onto the pipe end
                cur = seg_end
            else:
                if v_dot(v_sub(seg_end, cur), d) > 0.004:
                    self.pipe(spec["pipe"], cur, seg_end, f"{tag} PIPE", axis=axis)
                cur = next_start
        return outlets
