# Place an orthogonal pipe run (SR elbows at the corners, cut pipes between) along given vertices inside a group document.
# V[0] / V[-1] are the run ends (pipe ends there, no fitting); every interior vertex gets an elbow (local frame: inlet at the
# origin along +y to the corner (0,c,0), outlet along -x - as route_tool.elbow_geo).
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import swap_3way_we as S
import se_common as se
from se_piping import se_matrix


def unit(v): n = math.sqrt(sum(x * x for x in v)); return [x / n for x in v]


def build(g, V, pipe_src, elbow_src, c, elbows=None):
    """elbows: optional list of existing elbow occurrences to re-use first. Returns list of new occurrence names."""
    out = []; elbows = list(elbows or [])
    starts = [list(V[0])]; ends = []
    for i in range(1, len(V) - 1):
        d_in = unit([V[i][k] - V[i - 1][k] for k in range(3)]); d_out = unit([V[i + 1][k] - V[i][k] for k in range(3)])
        xl = [-v for v in d_out]; yl = d_in; zl = S.cross(xl, yl)
        R = [[xl[0], yl[0], zl[0]], [xl[1], yl[1], zl[1]], [xl[2], yl[2], zl[2]]]
        pin = [V[i][k] - c * d_in[k] for k in range(3)]
        e = elbows.pop(0) if elbows else g.Occurrences.AddByFilename(elbow_src)
        e.PutMatrix(se_matrix(R, pin), True); out.append(e.Name)
        ends.append(pin); starts.append([V[i][k] + c * d_out[k] for k in range(3)])
    ends.append(list(V[-1]))
    for a, b in zip(starts, ends):
        L = S.dist(a, b)
        if L < 0.003: continue
        nf = os.path.join(os.path.dirname(pipe_src), "%s_L%04d.par" % (os.path.basename(pipe_src).split("_L")[0], int(round(L * 1000))))
        se.make_pipe(pipe_src, nf, L); p = g.Occurrences.AddByFilename(nf); S.place_pipe(p, a, b); out.append(p.Name)
    return out
