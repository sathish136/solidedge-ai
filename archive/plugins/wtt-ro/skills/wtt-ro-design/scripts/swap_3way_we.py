# Replace a flanged 3-way valve SET (3pbv_dn100_class150 + flanges + stub ends + gaskets + bolts) in a group by a welded-end 3-way
# valve part (CORRECTIONS_0774 #118 / #136). Pipes are not broken: the pipe on each port is re-cut longer from its far end up to the
# new weld end; where an elbow sat on the old stub end a short pipe is added. Valve centre stays, actuator stays up.
#   used from a small runner (paths with \\server must not pass through bash)
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import win32com.client as w
import se_common as se
from se_piping import se_matrix

app = w.GetActiveObject("SolidEdge.Application"); app.DisplayAlerts = False


def M4(o):
    m = o.GetMatrix(); return [[m[0], m[4], m[8], m[12]], [m[1], m[5], m[9], m[13]], [m[2], m[6], m[10], m[14]], [0, 0, 0, 1]]
def mul(A, B): return [[sum(A[i][k] * B[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
def xf(M, p): return [M[r][0] * p[0] + M[r][1] * p[1] + M[r][2] * p[2] + M[r][3] for r in range(3)]
def xv(M, v): return [M[r][0] * v[0] + M[r][1] * v[1] + M[r][2] * v[2] for r in range(3)]
def sub(a, b): return [a[i] - b[i] for i in range(3)]
def unit(v): n = math.sqrt(sum(x * x for x in v)); return [x / n for x in v]
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def dist(a, b): return math.dist(a, b)
RNG = {}
def lrange(o):
    f = o.OccurrenceFileName
    if f not in RNG:
        d = o.OccurrenceDocument; lo, hi = [9] * 3, [-9] * 3
        for k in range(1, d.Models.Count + 1):
            a, b = d.Models.Item(k).Body.GetRange()
            for q in range(3): lo[q] = min(lo[q], a[q]); hi[q] = max(hi[q], b[q])
        RNG[f] = (lo, hi)
    return RNG[f]


def place_pipe(o, start, end):
    """re-place a pipe occurrence (axis local y, from lo[1]) to run start -> end"""
    lo, hi = lrange(o)
    yv = unit(sub(end, start))
    ref = [0, 0, 1] if abs(yv[2]) < 0.9 else [1, 0, 0]
    xv_ = unit(cross(ref, yv)); zv = cross(xv_, yv)
    R = [[xv_[0], yv[0], zv[0]], [xv_[1], yv[1], zv[1]], [xv_[2], yv[2], zv[2]]]
    o.PutMatrix(se_matrix(R, [start[i] - yv[i] * lo[1] for i in range(3)]), True)


def swap(group, set_prefix, we_valve, old_ports, new_off, R_fix, tol=0.004):
    """old_ports: local port directions of the old valve; new_off: weld-end distance of the new valve from its centre;
    R_fix: new valve local -> old valve local rotation (columns)."""
    g = app.Documents.Open(group)
    if g.ReadOnly: raise SystemExit("read-only " + group)
    try:
        occs = [g.Occurrences.Item(i) for i in range(1, g.Occurrences.Count + 1)]
        sets = [o for o in occs if o.Name.upper().startswith(set_prefix.upper())]
        if len(sets) != 1: raise SystemExit("set match %d" % len(sets))
        so = sets[0]; Ms = M4(so); sd = so.OccurrenceDocument
        kids = [sd.Occurrences.Item(i) for i in range(1, sd.Occurrences.Count + 1)]
        v = [k for k in kids if "3PBV" in k.Name.upper() or "3WAY" in k.Name.upper()][0]
        Mv = mul(Ms, M4(v)); c = xf(Mv, (0, 0, 0))
        stubs = [mul(Ms, M4(k)) for k in kids if k.Name.upper().startswith("STUBEND")]
        stub_len = {}
        for k in kids:
            if k.Name.upper().startswith("STUBEND"): stub_len[k.Name] = lrange(k)[1][2]
        outers = [xf(M, (0, 0, lrange(k)[1][2])) for M, k in zip(stubs, [k for k in kids if k.Name.upper().startswith("STUBEND")])]
        rest = [o for o in occs if o is not so]
        donor = next(o for o in rest if o.Name.upper().startswith("PIPE_") and "DN100" in o.Name.upper())
        report = []
        for pl in old_ports:
            d = unit(xv(Mv, pl)); new_end = [c[i] + d[i] * new_off for i in range(3)]
            outer = min(outers, key=lambda p: dist(p, [c[i] + d[i] * 0.4 for i in range(3)]))
            hit = None
            for o in rest:
                u = o.Name.upper()
                if u.startswith("PIPE_"):
                    lo, hi = lrange(o); M = M4(o); a, b = xf(M, (0, lo[1], 0)), xf(M, (0, hi[1], 0))
                    if dist(a, outer) < tol: hit = ("pipe", o, b); break
                    if dist(b, outer) < tol: hit = ("pipe", o, a); break
                elif u.startswith("ELBOW_"):
                    lo, hi = lrange(o); M = M4(o); cc = -lo[0]
                    if min(dist(xf(M, (0, 0, 0)), outer), dist(xf(M, (-cc, cc, 0)), outer)) < tol: hit = ("elbow", o, None); break
            if hit and hit[0] == "pipe":
                o, far = hit[1], hit[2]; L = dist(far, new_end)
                src = o.OccurrenceFileName; base = os.path.basename(src).split("_L")[0]
                nf = os.path.join(os.path.dirname(src), "%s_L%04d.par" % (base, int(round(L * 1000))))
                se.make_pipe(src, nf, L); o.Replace(nf, False); place_pipe(o, far, new_end)
                report.append("%s: pipe re-cut to L%d" % ([round(x, 2) for x in d], round(L * 1000)))
            else:
                L = dist(outer, new_end)
                src = donor.OccurrenceFileName; base = os.path.basename(src).split("_L")[0]
                nf = os.path.join(os.path.dirname(src), "%s_L%04d.par" % (base, int(round(L * 1000))))
                se.make_pipe(src, nf, L); o = g.Occurrences.AddByFilename(nf); place_pipe(o, outer, new_end)
                report.append("%s: %s at old stub end -> new pipe L%d" % ([round(x, 2) for x in d], hit[0] if hit else "nothing", round(L * 1000)))
        Rv = [[Mv[i][j] for j in range(3)] for i in range(3)]
        Rn = [[sum(Rv[i][k] * R_fix[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
        so.Delete()
        nv = g.Occurrences.AddByFilename(we_valve); nv.PutMatrix(se_matrix(Rn, c), True)    # we_valve may be the valve ASSEMBLY (#136 / user: replaceable later)
        g.Save()
        print(os.path.basename(group), set_prefix, "-> WE valve at", [round(x, 3) for x in c]); [print("  ", r) for r in report]
    finally:
        g.Close(False)
