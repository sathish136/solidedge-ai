# Turn a side-facing battery-limit flange up (CORRECTIONS_0774 #132 #143): the run is cut back to the riser position, an SR elbow
# turns it up, a riser runs to the common top level, and the outlet set (stub end, flange, gasket, bolts) is turned to face +z.
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import swap_3way_we as S
import se_common as se
from se_piping import se_matrix

app = S.app


def turn_up(group, face_pt, out_dir, riser_at, top_face, dn_tag, tol=0.12):
    """face_pt: centre of the current flange face; out_dir: its outward unit axis (e.g. (0,1,0)); riser_at: distance along -out_dir
    back from the face where the riser stands (its centreline); top_face: z of the new upward flange face."""
    g = app.Documents.Open(group)
    try:
        oc = [g.Occurrences.Item(i) for i in range(1, g.Occurrences.Count + 1)]
        d = list(out_dir)
        def along(p): return sum((p[k] - face_pt[k]) * d[k] for k in range(3))
        def radial(p): v = [p[k] - face_pt[k] - along(p) * d[k] for k in range(3)]; return math.sqrt(sum(x * x for x in v))
        outlet, run = [], None
        for o in oc:
            n = o.Name.upper(); lo, hi = o.GetRangeBox(); c = [(lo[k] + hi[k]) / 2 for k in range(3)]
            if n.startswith("PIPE_") and dn_tag in n:
                l2, h2 = S.lrange(o); M = S.M4(o); a, b = S.xf(M, (0, l2[1], 0)), S.xf(M, (0, h2[1], 0))
                if radial(a) < 0.01 and radial(b) < 0.01 and max(along(a), along(b)) > -0.25: run = (o, a, b)
                continue
            if n.startswith(("ELBOW_", "CLAMP_")): continue
            if -0.12 < along(c) < 0.03 and radial(c) < tol: outlet.append(o)
        joint = min(along([(o.GetRangeBox()[0][k] + o.GetRangeBox()[1][k]) / 2 for k in range(3)]) for o in outlet if o.Name.upper().startswith("STUBEND")) * 2
        # stub end inner end = face - stub length: take it from the stub box along the axis
        st = [o for o in outlet if o.Name.upper().startswith("STUBEND")][0]; lo, hi = st.GetRangeBox()
        inner = min(along(lo), along(hi), along([lo[0], hi[1], lo[2]]), along([hi[0], lo[1], hi[2]]))
        el_src = next(o.OccurrenceFileName for o in [g.Occurrences.Item(i) for i in range(1, g.Occurrences.Count + 1)] if o.Name.upper().startswith("ELBOW_") and dn_tag in o.Name.upper())
        o, a, b = run; far = a if along(a) < along(b) else b
        corner = [face_pt[k] - d[k] * riser_at for k in range(3)]
        e = g.Occurrences.AddByFilename(el_src); l2, h2 = S.lrange(e); C = -l2[0]
        # elbow: in along d, out +z  -> local y = d, local x = -z, local z = x cross y
        xl = [0, 0, -1]; yl = d; zl = S.cross(xl, yl)
        e.PutMatrix(se_matrix([[xl[0], yl[0], zl[0]], [xl[1], yl[1], zl[1]], [xl[2], yl[2], zl[2]]], [corner[k] - C * d[k] for k in range(3)]), True)
        # run cut back to the elbow inlet
        p_end = [corner[k] - C * d[k] for k in range(3)]; L = S.dist(far, p_end); src = o.OccurrenceFileName
        nf = os.path.join(os.path.dirname(src), "%s_L%04d.par" % (os.path.basename(src).split("_L")[0], int(round(L * 1000))))
        se.make_pipe(src, nf, L); o.Replace(nf, False); S.place_pipe(o, far, p_end)
        # outlet set turned to face +z with its face at top_face above the corner
        R = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
        # rotation taking d -> +z about the horizontal axis a = d x z
        ax = S.cross(d, [0, 0, 1]); ax = [v / math.sqrt(sum(x * x for x in ax)) for v in ax]
        K = [[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]
        I = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        KK = [[sum(K[i][m] * K[m][j] for m in range(3)) for j in range(3)] for i in range(3)]
        R = [[I[i][j] + K[i][j] + KK[i][j] for j in range(3)] for i in range(3)]          # 90 deg Rodrigues
        new_face = [corner[0], corner[1], top_face]
        for q in outlet:
            M = S.M4(q); Rq = [[M[i][j] for j in range(3)] for i in range(3)]; t = [M[i][3] for i in range(3)]
            Rn = [[sum(R[i][k] * Rq[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
            rel = [t[k] - face_pt[k] for k in range(3)]; rr = [sum(R[i][k] * rel[k] for k in range(3)) for i in range(3)]
            q.PutMatrix(se_matrix(Rn, [new_face[k] + rr[k] for k in range(3)]), True)
        # riser from the elbow outlet to the stub end inner end
        r0 = [corner[0], corner[1], corner[2] + C]; r1 = [corner[0], corner[1], top_face + inner]
        L2 = S.dist(r0, r1)
        nf2 = os.path.join(os.path.dirname(src), "%s_L%04d.par" % (os.path.basename(src).split("_L")[0], int(round(L2 * 1000))))
        se.make_pipe(src, nf2, L2); rp = g.Occurrences.AddByFilename(nf2); S.place_pipe(rp, r0, r1)
        g.Save(); print(os.path.basename(group), "outlet up: run L%d, riser L%d, face z %.3f at %s, %d outlet parts turned" % (L * 1000, L2 * 1000, top_face, [round(v, 3) for v in corner], len(outlet)))
    finally:
        g.Close(False)
