# Supports pass (CORRECTIONS_0774 #10 #124 #125 #148): every straight pipe >= 0.30 m gets its own welded clamps tied to a frame /
# support member. Leg toward the nearest member found perpendicular to the pipe (down first) within REACH, path clear of other
# parts; library welded clamp of the reaching leg length, else a short clamp + hollow SQ 50x50x3 member to the member face.
#   env WTT_TOP = "<folder>\3D DESIGN" (top to work on);  --dry  lists the plan only
import sys, os, re, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "skid_foul_check.py")).read().split("fouls = []")[0]
if os.environ.get("WTT_TOP"): src = src.replace(r"WTT-0774-RO-2000KLD\3D DESIGN", os.environ["WTT_TOP"])
DRY = "--dry" in sys.argv
sys.argv = ["x", "0.003"]
exec(src)
import se_common as se
import se_piping as sp
from se_piping import se_matrix
import swap_3way_we as SW

REACH = float(os.environ.get("WTT_REACH", "0.80"))
SPAN = [(32, 1.5), (65, 2.0), (100, 2.5), (999, 3.0)]
CL_BASE = se.share_path(r"WTT-SE NEW LIBRARY\SS316\CLAMP\WELDED CLAMP") if hasattr(se, "share_path") else r"\\10.15.5.57\Design share\WTT-SE NEW LIBRARY\SS316\CLAMP\WELDED CLAMP"
def span(dn): return next(s for d, s in SPAN if dn <= d)
def gap(a, b): return math.sqrt(sum(max(a[0][k] - b[1][k], 0, b[0][k] - a[1][k]) ** 2 for k in range(3)))
LENS = {}
def clamp_lengths(dn):
    if dn not in LENS:
        try:
            LENS[dn] = sorted({int(m.group(1)) for m in (re.search(r"DN%d-(\d+)MM\.par$" % dn, n, re.I) for n in os.listdir(os.path.join(CL_BASE, "DN%d" % dn))) if m})
        except Exception:
            LENS[dn] = []
    return LENS[dn]

# frame members share one part file at many lengths (frame paths), so their part range is wrong: take every member's real
# extent from its occurrence range box in the assembly (groups and the frame sub-assembly sit at the origin)
FRAME = []
def _fwalk(d, depth):
    for i in range(1, d.Occurrences.Count + 1):
        o = d.Occurrences.Item(i)
        if o.OccurrenceFileName.lower().endswith(".asm"):
            if depth < 3:
                try: _fwalk(o.OccurrenceDocument, depth + 1)
                except Exception: pass
        elif re.match(r"(SQ|REC)_TUBE|L_ANGLE", o.Name.upper()):
            lo, hi = o.GetRangeBox(); FRAME.append(dict(name=o.Name, ab=(list(lo), list(hi))))
_fwalk(t, 0)
print("frame members", len(FRAME), file=sys.stderr)
CL = [e for e in P if e["name"].upper().startswith("CLAMP")]
OBST = [e for e in P if not re.match(r"CLAMP|WASHER|NUT|BOLT|PERMEATE_HOSE", e["name"].upper())]
plan, noreach = [], []
for e in P:
    if e.get("kind") != "cyl": continue
    L = math.dist(e["a"], e["b"])
    if L < 0.30: continue
    m = re.search(r"DN(\d+)", e["name"]); dn = int(m.group(1))
    if dn < 25 or not clamp_lengths(dn): continue
    ax = [(e["b"][k] - e["a"][k]) / L for k in range(3)]; ka = max(range(3), key=lambda k: abs(ax[k]))
    own = [c for c in CL if gap(c["ab"], e["ab"]) < 0.004]
    tied = [c for c in own if any(gap(c["ab"], f["ab"]) <= 0.015 for f in FRAME)]
    need = max(1, math.ceil(L / span(dn)))
    if len(tied) >= need: continue
    r = e["r"]
    for i in range(need - len(tied)):
        t0 = (i + 0.5) / (need - len(tied))
        p0 = [e["a"][k] + t0 * (e["b"][k] - e["a"][k]) for k in range(3)]
        if any(math.dist(p0, [(c["ab"][0][k] + c["ab"][1][k]) / 2 for k in range(3)]) < 0.15 for c in own): continue
        dirs = [(2, -1)] + [(k, s) for k in (0, 1) for s in (-1, 1)] + [(2, 1)]
        dirs = [(k, s) for k, s in dirs if k != ka]
        best = None
        amin, amax = min(e["a"][ka], e["b"][ka]), max(e["a"][ka], e["b"][ka])
        for k, s in dirs:
            o1, o2 = [q for q in range(3) if q != k]
            for f in FRAME:
                lo, hi = f["ab"]
                # slide the clamp along the pipe to where the member crosses (pipe axis = ka is one of o1 / o2)
                oc_ = o2 if o1 == ka else o1
                if not (lo[oc_] - 0.002 <= p0[oc_] <= hi[oc_] + 0.002): continue
                ta0, ta1 = max(lo[ka] + 0.03, amin + 0.06), min(hi[ka] - 0.03, amax - 0.06)
                if ta0 > ta1: continue
                p = list(p0); p[ka] = min(max(p0[ka], ta0), ta1)
                if any(math.dist(p, [(c["ab"][0][q] + c["ab"][1][q]) / 2 for q in range(3)]) < 0.12 for c in own): continue
                d = (lo[k] - p[k]) if s > 0 else (p[k] - hi[k])
                if d <= r or d > REACH: continue
                # path clear: nothing else crosses the leg line between the pipe surface and the member face
                blocked = False
                for ob in OBST:
                    if ob is e or ob is f: continue
                    l2, h2 = ob["ab"]
                    if l2[o1] - 0.02 < p[o1] < h2[o1] + 0.02 and l2[o2] - 0.02 < p[o2] < h2[o2] + 0.02:
                        seg = (p[k] + s * r, p[k] + s * d)
                        if min(seg) < h2[k] and max(seg) > l2[k]: blocked = True; break
                if blocked: continue
                score = d + 0.5 * abs(p[ka] - p0[ka])            # short leg, close to the ideal span position
                if best is None or score < best[0]: best = (score, d, k, s, f, p)
        if not best:
            noreach.append("%s %s DN%d L%.2f at %s" % (e["grp"][9:16], e["name"].split(":")[0][-12:], dn, L, [round(v, 2) for v in p0])); continue
        _, d, k, s, f, p = best
        lens = clamp_lengths(dn)
        fit = [x for x in lens if 0 <= x / 1000 - d <= 0.03]
        if fit: Lc, mem = fit[0], 0.0
        else:
            cands = [x for x in lens if x / 1000 < d - 0.02]
            Lc = max(cands) if cands else lens[0]; mem = d - Lc / 1000
        plan.append(dict(grp=e["grp"], pipe=e["name"], dn=dn, p=p, ax=[1.0 if q == ka else 0.0 for q in range(3)], k=k, s=s, d=d, Lc=Lc, mem=mem, member=f["name"]))
print("clamps to add: %d (with member %d) | pipes without reach: %d" % (len(plan), sum(1 for x in plan if x["mem"] > 0.003), len(noreach)))
for x in noreach: print("  NO REACH", x)
if DRY: sys.exit()
# place, group by group
REV = TOP.rsplit("\\", 1)[0]
by = {}
for x in plan: by.setdefault(x["grp"], []).append(x)
for grp, xs in by.items():
    gpath = os.path.join(REV, "SUB ASSEMBLIES", grp.split(":")[0])
    g = SW.app.Documents.Open(gpath)
    try:
        for x in xs:
            leg = [0.0, 0.0, 0.0]; leg[x["k"]] = float(x["s"])
            path = os.path.join(CL_BASE, "DN%d" % x["dn"], "CLAMP_SS316_WT_DN%d-%dMM.par" % (x["dn"], x["Lc"]))
            R = sp.rotation_from_pairs((0.0, 1.0, 0.0), (0.0, 0.0, -1.0), tuple(x["ax"]), tuple(leg))
            o = g.Occurrences.AddByFilename(path); o.PutMatrix(se_matrix(R, tuple(x["p"])), True)
            if x["mem"] > 0.003:
                Lm = round(x["mem"], 3)
                mp = os.path.join(REV, "PARTS", "SQ_TUBE_50X50X3MM_SS316_L%04d_SUPPORT_H.par" % round(Lm * 1000))
                se.make_tube(mp, 0.05, 0.05, 0.003, Lm, description="SQUARE TUBE")
                a = [x["p"][q] + leg[q] * x["Lc"] / 1000 for q in range(3)]; b = [x["p"][q] + leg[q] * x["d"] for q in range(3)]
                mo = g.Occurrences.AddByFilename(mp); SW.place_pipe(mo, a, b)
        g.Save(); print(grp.split(":")[0], "clamps added", len(xs))
    finally:
        g.Close(False)
SW.app.ActiveDocument.UpdateAll()
