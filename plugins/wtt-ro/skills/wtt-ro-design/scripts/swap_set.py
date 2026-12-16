# Replace an in-model valve / instrument SET in a group by a library set from 3D CAD FILES (CORRECTIONS_0774 #108 #122 #134 #138 #140).
# Keeps the old valve centre and flow axis; new set +y follows the old valve's stem / display head. Pipes on both sides are re-cut
# from their far ends to the new set ends (not broken); where a fitting sits at the old end a short pipe fills the gap.
#   kind "wafer1": set has one stub end on -z; the spool stub end on +z is added here (lap face at +lap)
#   kind "meter" : WTT weld-flange meter set; pipes run into the flanges up to the gasket face (+-lap)
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import win32com.client as w
import se_common as se
from se_piping import se_matrix
import swap_3way_we as S

app = S.app
FLOW = {"PBFV": (0, 0, 1), "KGV": (0, 0, 1), "NRV": (1, 0, 0), "EMFM": (1, 0, 0)}
UP = {"PBFV": (0, 1, 0), "KGV": (0, 1, 0), "NRV": (0, 0, 1), "EMFM": (0, 0, 1)}


def _stub_len(path):
    d = app.Documents.Open(path) if False else None
    return None


def swap(group, set_prefix, new_set, kind, lap, stub=None, stub_len=0.0, tol=0.006):
    g = app.Documents.Open(group)
    if g.ReadOnly: raise SystemExit("read-only " + group)
    out = []
    try:
        occs = [g.Occurrences.Item(i) for i in range(1, g.Occurrences.Count + 1)]
        so = [o for o in occs if o.Name.upper().startswith(set_prefix.upper())]
        if len(so) != 1: raise SystemExit("set match %d for %s" % (len(so), set_prefix))
        so = so[0]; Ms = S.M4(so); kids = [so.OccurrenceDocument.Occurrences.Item(i) for i in range(1, so.OccurrenceDocument.Occurrences.Count + 1)]
        key = next(k for k in FLOW if any(c.Name.upper().startswith(k) for c in kids))
        v = next(c for c in kids if c.Name.upper().startswith(key))
        Mv = S.mul(Ms, S.M4(v)); c0 = S.xf(Mv, (0, 0, 0))
        zf = S.unit(S.xv(Mv, FLOW[key])); yh = S.unit(S.xv(Mv, UP[key]))
        # old ends = outer ends of the old stub ends (or flange faces when there were none)
        olds = []
        for k in kids:
            if k.Name.upper().startswith("STUBEND"):
                M = S.mul(Ms, S.M4(k)); olds.append(S.xf(M, (0, 0, S.lrange(k)[1][2])))
        rest = [o for o in occs if o is not so]
        new_end = {+1: None, -1: None}
        end_off = lap + (stub_len if kind == "wafer1" else 0.0)
        for s in (1, -1):
            new_end[s] = [c0[i] + s * zf[i] * end_off for i in range(3)]
        for s in (1, -1):
            cand = [p for p in olds if sum((p[i] - c0[i]) * zf[i] for i in range(3)) * s > 0]
            if not cand: out.append("side %+d: no old stub end found" % s); continue
            old = cand[0]
            hit = None
            for o in rest:
                u = o.Name.upper()
                if u.startswith("PIPE_"):
                    lo, hi = S.lrange(o); M = S.M4(o); a, b = S.xf(M, (0, lo[1], 0)), S.xf(M, (0, hi[1], 0))
                    if S.dist(a, old) < tol: hit = ("pipe", o, b); break
                    if S.dist(b, old) < tol: hit = ("pipe", o, a); break
            ne = new_end[s]
            if hit:
                o, far = hit[1], hit[2]; L = S.dist(far, ne)
                src = o.OccurrenceFileName
                nf = os.path.join(os.path.dirname(src), "%s_L%04d.par" % (os.path.basename(src).split("_L")[0], int(round(L * 1000))))
                se.make_pipe(src, nf, L); o.Replace(nf, False); S.place_pipe(o, far, ne)
                out.append("side %+d: pipe -> L%d" % (s, round(L * 1000)))
            else:
                gap = sum((old[i] - ne[i]) * zf[i] for i in range(3)) * s       # >0: the old end lies further out -> fill
                if gap > 0.002:
                    donor = next((o for o in rest if o.Name.upper().startswith("PIPE_") and "_DN%d_" % int(set_prefix and 0) not in o.Name), None)
                    out.append("side %+d: fitting at old end, gap %.0f mm -> fill pipe needed (DN of line)" % (s, gap * 1000))
                    hit = ("gap", gap)
                elif gap < -0.002:
                    out.append("side %+d: set is %.0f mm longer than the old one at a fitting -> CHECK" % (s, -gap * 1000))
                else:
                    out.append("side %+d: fitting at old end, no change" % s)
        # place the new set
        xs = S.cross(yh, zf)
        Rn = [[xs[0], yh[0], zf[0]], [xs[1], yh[1], zf[1]], [xs[2], yh[2], zf[2]]]
        so.Delete()
        n = g.Occurrences.AddByFilename(new_set); n.PutMatrix(se_matrix(Rn, c0), True)
        if kind == "wafer1" and stub:
            st = g.Occurrences.AddByFilename(stub)
            st.PutMatrix(se_matrix(Rn, [c0[i] + zf[i] * lap for i in range(3)]), True)
        g.Save()
        print(os.path.basename(group), set_prefix, "->", os.path.basename(new_set), "at", [round(x, 3) for x in c0]); [print("   ", l) for l in out]
    finally:
        g.Close(False)
    return out
