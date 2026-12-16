# End-arm supports (CORRECTIONS_0774 #148 #169): pipes beyond the end frames (vessel-end collectors / risers) that support_pass.py
# cannot reach get an SQ 50x50x3 arm from the end-frame plane (post, base / top beam or vessel rail between vessel columns) out along x,
# plus a library welded clamp whose leg lands on the arm end. Arm path checked clear of every other part.
#   env WTT_TOP = "<folder>\3D DESIGN";  --dry lists the plan only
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

CL_BASE = r"\\10.15.5.57\Design share\WTT-SE NEW LIBRARY\SS316\CLAMP\WELDED CLAMP"
SPAN = [(32, 1.5), (65, 2.0), (100, 2.5), (999, 3.0)]
XF = 2.636                                   # end frame outer face |x|
def span(dn): return next(s for d, s in SPAN if dn <= d)
def gap(a, b): return math.sqrt(sum(max(a[0][k] - b[1][k], 0, b[0][k] - a[1][k]) ** 2 for k in range(3)))
LENS = {}
def clamp_lengths(dn):
    if dn not in LENS:
        try: LENS[dn] = sorted({int(m.group(1)) for m in (re.search(r"DN%d-(\d+)MM\.par$" % dn, n, re.I) for n in os.listdir(os.path.join(CL_BASE, "DN%d" % dn))) if m})
        except Exception: LENS[dn] = []
    return LENS[dn]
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
END = [f for f in FRAME if min(abs(f["ab"][0][0]), abs(f["ab"][1][0])) > 2.54 and max(abs(f["ab"][0][0]), abs(f["ab"][1][0])) < 2.64]
CL = [e for e in P if e["name"].upper().startswith("CLAMP")]
OBST = [e for e in P if not re.match(r"CLAMP|WASHER|NUT|BOLT|(SQ|REC)_TUBE|L_ANGLE|BASE_PLATE|M16|LIFTING", e["name"].upper())]
plan, left = [], []
for e in P:
    if e.get("kind") != "cyl": continue
    L = math.dist(e["a"], e["b"])
    if L < 0.30: continue
    m = re.search(r"DN(\d+)", e["name"]); dn = int(m.group(1))
    if dn < 25 or not clamp_lengths(dn): continue
    xs = (e["a"][0] + e["b"][0]) / 2
    if abs(xs) < 2.70: continue
    own = [c for c in CL if gap(c["ab"], e["ab"]) < 0.004]
    tied = [c for c in own if any(gap(c["ab"], f["ab"]) <= 0.015 for f in FRAME)]
    need = max(1, math.ceil(L / span(dn)))
    if len(tied) >= need: continue
    sx = 1.0 if xs > 0 else -1.0
    ax = [(e["b"][k] - e["a"][k]) / L for k in range(3)]; ka = max(range(3), key=lambda k: abs(ax[k]))
    if ka == 0: left.append("%s %s along x" % (e["grp"][9:16], e["name"][-26:])); continue
    r = e["r"]; xp = e["a"][0]
    Lc = next((x for x in clamp_lengths(dn) if x / 1000 >= r + 0.035), None)
    if Lc is None: continue
    xend = xp - sx * Lc / 1000                            # arm end face (clamp leg lands here)
    if sx * (xend - sx * XF) <= 0.02: left.append("%s %s too close to the frame face" % (e["grp"][9:16], e["name"][-26:])); continue
    lo_a, hi_a = min(e["a"][ka], e["b"][ka]) + 0.06, max(e["a"][ka], e["b"][ka]) - 0.06
    oth = 1 if ka == 2 else 2                             # the other cross-axis (y for vertical pipes, z for along-y)
    cands = []
    for f in END:                                         # end-plane member must contain the arm root (y, z)
        flo, fhi = f["ab"]
        a0, a1 = max(lo_a, flo[ka]), min(hi_a, fhi[ka])
        if a0 > a1: continue
        if not (flo[oth] <= e["a"][oth] <= fhi[oth]): continue
        if fhi[ka] - flo[ka] < 0.1:                       # thin member (rail / beam): arm centred on it
            mc = (flo[ka] + fhi[ka]) / 2
            if lo_a <= mc <= hi_a: cands.append(mc)
            continue
        steps = max(1, int((a1 - a0) / 0.05))
        for i in range(steps + 1): cands.append(a0 + (a1 - a0) * i / steps)
    done = []
    for i in range(need - len(tied)):
        ideal = lo_a + (hi_a - lo_a) * (i + 0.5) / (need - len(tied))
        best = None
        for c in sorted(set(round(v, 3) for v in cands), key=lambda v: abs(v - ideal)):
            if any(abs(c - d) < 0.25 for d in done): continue
            p = list(e["a"]); p[ka] = c
            if any(math.dist(p, [(q["ab"][0][k] + q["ab"][1][k]) / 2 for k in range(3)]) < 0.15 for q in own): continue
            # arm box: x from the frame face to xend, 50 x 50 around (y, z) of p
            ab = ([min(sx * XF, xend), p[1] - 0.025, p[2] - 0.025], [max(sx * XF, xend), p[1] + 0.025, p[2] + 0.025])
            clamp_box = ([min(xend, xp), p[1] - 0.02, p[2] - 0.02], [max(xend, xp), p[1] + 0.02, p[2] + 0.02])
            if any(ob is not e and (gap(ob["ab"], ab) < 0.005 or gap(ob["ab"], clamp_box) < 0.003) for ob in OBST): continue
            best = p; break
        if best is None and ka == 1 and e["a"][2] < 0.40:
            # low run along y under the vessel ends: arm off the end base beam side (top z 0.20..0.23), clamp leg straight down
            zp = e["a"][2]
            fits = [x for x in clamp_lengths(dn) if 0.20 <= zp - x / 1000 <= 0.23]
            if fits:
                Lc2 = fits[0]; zt = zp - Lc2 / 1000; xe = xp + sx * 0.04
                for c in sorted(set(round(lo_a + (hi_a - lo_a) * j / 20, 3) for j in range(21)), key=lambda v: abs(v - ideal)):
                    if any(abs(c - d) < 0.25 for d in done): continue
                    if not any(f["ab"][0][1] <= c <= f["ab"][1][1] and f["ab"][0][2] <= zt - 0.025 <= f["ab"][1][2] for f in END): continue
                    ab = ([min(sx * XF, xe), c - 0.025, zt - 0.05], [max(sx * XF, xe), c + 0.025, zt])
                    if any(ob is not e and gap(ob["ab"], ab) < 0.005 for ob in OBST): continue
                    done.append(c)
                    plan.append(dict(grp=e["grp"], pipe=e["name"], dn=dn, p=[xp, c, zp], ax=[0.0, 1.0, 0.0], sx=sx, Lc=Lc2, xend=xe, low=zt))
                    best = True; break
            if best: continue
        if best is None and ka == 2:
            # riser near a corner: arm from the nearest end-frame post out along x past the riser, clamp leg along y onto the arm side
            yp = e["a"][1]
            for f in sorted([f for f in END if f["ab"][1][2] - f["ab"][0][2] > 1.5], key=lambda f: abs((f["ab"][0][1] + f["ab"][1][1]) / 2 - yp)):
                yc = (f["ab"][0][1] + f["ab"][1][1]) / 2; sy = 1.0 if yc > yp else -1.0
                need_d = abs(yc - yp) - 0.025
                fits = [x for x in clamp_lengths(dn) if x / 1000 >= r + 0.03 and abs(x / 1000 - need_d) <= 0.035 and x <= 150]
                stub = None
                if fits:
                    Lc3 = min(fits, key=lambda x: abs(x / 1000 - need_d)); ya = yp + sy * (Lc3 / 1000 + 0.025)
                else:                                     # far from the post: arm to the riser line + short stub along y, short clamp
                    Lc3 = next((x for x in clamp_lengths(dn) if x / 1000 >= r + 0.035), None)
                    if Lc3 is None or need_d - Lc3 / 1000 < 0.03: continue
                    ya = yc; stub = (yc - sy * 0.025, yp + sy * Lc3 / 1000)
                xe = xp + sx * (0.025 if stub else 0.04)
                for c in sorted(set(round(lo_a + (hi_a - lo_a) * j / 20, 3) for j in range(21)), key=lambda v: abs(v - ideal)):
                    if any(abs(c - d) < 0.25 for d in done): continue
                    ab = ([min(sx * XF, xe), ya - 0.025, c - 0.025], [max(sx * XF, xe), ya + 0.025, c + 0.025])
                    if stub:
                        legb = ([xp - 0.025, min(stub), c - 0.025], [xp + 0.025, max(stub), c + 0.025])
                    else:
                        legb = ([xp - 0.02, min(yp, ya), c - 0.02], [xp + 0.02, max(yp, ya), c + 0.02])
                    if any(ob is not e and (gap(ob["ab"], ab) < 0.005 or gap(ob["ab"], legb) < 0.003) for ob in OBST): continue
                    done.append(c)
                    plan.append(dict(grp=e["grp"], pipe=e["name"], dn=dn, p=[xp, yp, c], ax=[0.0, 0.0, 1.0], sx=sx, Lc=Lc3, xend=xe, side=(sy, ya), stub=stub))
                    best = True; break
                if best: break
            if best: continue
        if best is None:
            left.append("%s %s DN%d L%.2f at %s" % (e["grp"][9:16], e["name"][-26:], dn, L, [round(v, 2) for v in e["a"]])); break
        done.append(best[ka])
        plan.append(dict(grp=e["grp"], pipe=e["name"], dn=dn, p=best, ax=[1.0 if q == ka else 0.0 for q in range(3)], sx=sx, Lc=Lc, xend=xend))
print("end arms to add: %d | left: %d" % (len(plan), len(left)))
for x in plan: print("  ARM %s %s DN%d at %s clamp L%d arm x %.3f..%.3f" % (x["grp"][9:16], x["pipe"][-24:], x["dn"], [round(v, 3) for v in x["p"]], x["Lc"], x["sx"] * XF, x["xend"]))
for x in left: print("  LEFT", x)
if DRY: sys.exit()
REV = TOP.rsplit("\\", 1)[0]
by = {}
for x in plan: by.setdefault(x["grp"], []).append(x)
for grp, xs in by.items():
    g = SW.app.Documents.Open(os.path.join(REV, "SUB ASSEMBLIES", grp.split(":")[0]))
    try:
        for x in xs:
            low = x.get("low")
            side = x.get("side")
            leg = (0.0, 0.0, -1.0) if low else ((0.0, side[0], 0.0) if side else (-x["sx"], 0.0, 0.0))
            path = os.path.join(CL_BASE, "DN%d" % x["dn"], "CLAMP_SS316_WT_DN%d-%dMM.par" % (x["dn"], x["Lc"]))
            R = sp.rotation_from_pairs((0.0, 1.0, 0.0), (0.0, 0.0, -1.0), tuple(x["ax"]), leg)
            o = g.Occurrences.AddByFilename(path); o.PutMatrix(se_matrix(R, tuple(x["p"])), True)
            La = abs(x["xend"] - x["sx"] * XF)
            mp = os.path.join(REV, "PARTS", "SQ_TUBE_50X50X3MM_SS316_L%04d_SUPPORT_H.par" % round(La * 1000))
            if not os.path.exists(mp): se.make_tube(mp, 0.05, 0.05, 0.003, La, description="SQUARE TUBE")
            mo = g.Occurrences.AddByFilename(mp)
            za = (low - 0.025) if low else x["p"][2]
            ya = side[1] if side else x["p"][1]
            SW.place_pipe(mo, [x["sx"] * XF, ya, za], [x["xend"], ya, za])
            st = x.get("stub")
            if st:
                Ls = abs(st[1] - st[0])
                sp_ = os.path.join(REV, "PARTS", "SQ_TUBE_50X50X3MM_SS316_L%04d_SUPPORT_H.par" % round(Ls * 1000))
                if not os.path.exists(sp_): se.make_tube(sp_, 0.05, 0.05, 0.003, Ls, description="SQUARE TUBE")
                so = g.Occurrences.AddByFilename(sp_); SW.place_pipe(so, [x["p"][0], st[0], za], [x["p"][0], st[1], za])
        g.Save(); print(grp.split(":")[0], "end arms added", len(xs))
    finally:
        g.Close(False)
