# Insert a valve SET (assembly from 3D CAD FILES, flow axis = set +z, set ends = stub ends at +-half_len) into a straight pipe of a group:
#   python -I insert_set.py <group.asm> <pipe occurrence name prefix> <set.asm> <half_len_m> <keep: low|high|start|end> [up_hint x,y,z]
# The pipe is shortened by the set length and keeps the end named by `keep`; the set sits against the other end
# (that end's fitting, e.g. an elbow, then takes the stub end directly - no spool, CORRECTIONS_0774 #116).
# Set +z points from the kept end towards the moved end (= flow direction when the kept end is upstream).
# Opens the group by path (writable), saves it, closes it. Never touches other documents.
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import win32com.client as w
import se_common as se
from se_piping import se_matrix

app = w.GetActiveObject("SolidEdge.Application"); app.DisplayAlerts = False


def mat(o):
    m = o.GetMatrix(); return [[m[0], m[4], m[8], m[12]], [m[1], m[5], m[9], m[13]], [m[2], m[6], m[10], m[14]]]
def xf(M, p): return [M[r][0] * p[0] + M[r][1] * p[1] + M[r][2] * p[2] + M[r][3] for r in range(3)]
def unit(v): n = math.sqrt(sum(x * x for x in v)); return [x / n for x in v]
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def run(group, prefix, set_asm, half, keep, up_hint=(0.0, -1.0, 0.0)):
    g = app.Documents.Open(group)
    if g.ReadOnly: raise SystemExit("group opened read-only: " + group)
    try:
        cands = [g.Occurrences.Item(i) for i in range(1, g.Occurrences.Count + 1) if g.Occurrences.Item(i).Name.upper().startswith(prefix.upper())]
        if len(cands) != 1: raise SystemExit("pipe match count %d for %s" % (len(cands), prefix))
        o = cands[0]
        d = o.OccurrenceDocument; lo, hi = [9] * 3, [-9] * 3
        for k in range(1, d.Models.Count + 1):
            a, b = d.Models.Item(k).Body.GetRange()
            for q in range(3): lo[q] = min(lo[q], a[q]); hi[q] = max(hi[q], b[q])
        M = mat(o)
        p0, p1 = xf(M, (0, lo[1], 0)), xf(M, (0, hi[1], 0))           # pipe axis = local y
        L = math.dist(p0, p1)
        if keep == "low": a_keep, a_move = (p0, p1) if p0[2] <= p1[2] else (p1, p0)
        elif keep == "high": a_keep, a_move = (p0, p1) if p0[2] >= p1[2] else (p1, p0)
        else: raise SystemExit("keep must be low / high")
        u = unit([a_move[i] - a_keep[i] for i in range(3)])
        newL = L - 2 * half
        if newL < 0.05: raise SystemExit("pipe too short for the set: %.3f" % L)
        src = o.OccurrenceFileName
        base = os.path.basename(src).split("_L")[0]
        newf = os.path.join(os.path.dirname(src), "%s_L%04d.par" % (base, int(round(newL * 1000))))
        se.make_pipe(src, newf, newL)
        o.Replace(newf, False)
        # re-place explicitly: local y along u, starting at the kept end
        yv = u; xv = unit(cross(up_hint, yv)) if abs(sum(up_hint[i] * yv[i] for i in range(3))) < 0.99 else unit(cross([1, 0, 0], yv))
        zv = cross(xv, yv)
        R = [[xv[0], yv[0], zv[0]], [xv[1], yv[1], zv[1]], [xv[2], yv[2], zv[2]]]
        o.PutMatrix(se_matrix(R, [a_keep[i] - yv[i] * lo[1] for i in range(3)]), True)
        # the set: +z along u, centre half before the moved end, set +y towards up_hint
        c = [a_move[i] - u[i] * half for i in range(3)]
        zs = u; ys = unit([up_hint[i] - sum(up_hint[j] * zs[j] for j in range(3)) * zs[i] for i in range(3)])
        xs = cross(ys, zs)
        Rs = [[xs[0], ys[0], zs[0]], [xs[1], ys[1], zs[1]], [xs[2], ys[2], zs[2]]]
        so = g.Occurrences.AddByFilename(set_asm); so.PutMatrix(se_matrix(Rs, c), True)
        g.Save()
        print("pipe %s L%.0f -> L%.0f (kept %s end %s), set %s centre %s"
              % (os.path.basename(src), L * 1000, newL * 1000, keep, [round(v, 3) for v in a_keep], os.path.basename(set_asm), [round(v, 3) for v in c]))
    finally:
        g.Close(False)


if __name__ == "__main__":
    a = sys.argv[1:]
    hint = tuple(float(x) for x in a[5].split(",")) if len(a) > 5 else (0.0, -1.0, 0.0)
    run(a[0], a[1], a[2], float(a[3]), a[4], hint)
