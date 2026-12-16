# Read-only clarity check on the WTT-0774 top (16-11-2026 review list): flow meter straight runs (5D up / 3D down),
# panel boxes, PG / PT sets, electrically supplied items vs the nearest frame member (cable path), pumps.
# Reuses the part walk of skid_foul_check.py; never saves or closes anything.
import os, math, re, sys
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "skid_foul_check.py")).read().split("fouls = []")[0]
sys.argv = ["x", "0.003"]
exec(src)

def cen(e): return [(e["ab"][0][k] + e["ab"][1][k]) / 2 for k in range(3)]
def gap(a, b):
    return math.sqrt(sum(max(a[0][k] - b[1][k], 0, b[0][k] - a[1][k]) ** 2 for k in range(3)))
def g(e): return e["grp"][9:16]
FRAME = [e for e in P if re.match(r"(SQ|REC)_TUBE", e["name"].upper())]
def near_frame(e):
    best = min(FRAME, key=lambda f: gap(e["ab"], f["ab"]))
    return gap(e["ab"], best["ab"]), best["name"].split(":")[0]
def fmt(p): return "(%.2f, %.2f, %.2f)" % tuple(p)
DNMM = {15: 21, 20: 27, 25: 34, 32: 42, 40: 48, 50: 60, 65: 76, 80: 89, 100: 114, 125: 141, 150: 168}

print("== flow meters: straight run each side (collinear pipe / stub end / flange chain until an elbow, tee or valve)")
cyl = [e for e in P if e.get("kind") == "cyl"]
for e in P:
    u = e["name"].upper()
    if not u.startswith("EMFM"): continue
    dn = int(re.search(r"DN(\d+)", u).group(1)); D = DNMM.get(dn, dn) / 1000
    c = cen(e)
    best = None
    for ax in range(3):
        d = [0, 0, 0]; d[ax] = 1
        col = [p for p in cyl if abs(abs((p["b"][ax] - p["a"][ax])) - math.dist(p["a"], p["b"])) < 1e-4
               and all(abs(p["a"][k] - c[k]) < 0.02 for k in range(3) if k != ax)]
        if col: best = (ax, col); break
    if not best:
        print("   %-8s %-34s at %s: no collinear pipe found" % (g(e), e["name"][:34], fmt(c))); continue
    ax, col = best
    lo, hi = e["ab"][0][ax], e["ab"][1][ax]
    res = []
    for sgn in (-1, 1):
        edge = lo if sgn < 0 else hi; run = 0; pos = edge
        segs = sorted(((min(p["a"][ax], p["b"][ax]), max(p["a"][ax], p["b"][ax])) for p in col), key=lambda s: sgn * s[0])
        while True:
            nxt = [s for s in segs if (s[0] - pos if sgn > 0 else pos - s[1]) > -0.005 and (s[0] - pos if sgn > 0 else pos - s[1]) < 0.12]
            if not nxt: break
            s = min(nxt, key=lambda s: abs((s[0] if sgn > 0 else s[1]) - pos))
            npos = s[1] if sgn > 0 else s[0]
            if (npos - pos) * sgn <= 1e-4: break
            pos = npos
        run = abs(pos - edge)
        res.append(run)
    print("   %-8s %-34s DN%-3d axis %s at %s: straight %.0f mm (%.1fD) / %.0f mm (%.1fD)  [need 5D up = %.0f, 3D down = %.0f]"
          % (g(e), e["name"][:34], dn, "xyz"[ax], fmt(c), res[0] * 1000, res[0] / D, res[1] * 1000, res[1] / D, 5 * D * 1000, 3 * D * 1000))

print("== panels")
for e in P:
    if "PANEL" in e["name"].upper():
        d, f = near_frame(e)
        print("   %-8s %-30s box %s..%s  nearest frame %3.0f mm (%s)" % (g(e), e["name"][:30], fmt(e["ab"][0]), fmt(e["ab"][1]), d * 1000, f))

ELEC = ("PRESSURE_TRANSMITTER", "EMFM", "PBFV", "3WAY", "3PBV", "PNEUMATIC-BV", "AUTOGLOBE", "HPP-", "CONTROL_PANEL")
print("== electrically supplied items: gap to the nearest frame member (cable route into the frame)")
for e in P:
    u = e["name"].upper()
    if not any(k in u for k in ELEC): continue
    d, f = near_frame(e)
    print("   %-8s %-28s %-42s z %.2f  frame gap %4.0f mm  %s" % (g(e), (e["set"] or "")[:28], e["name"][:42], cen(e)[2], d * 1000, "" if d < 0.3 else "<- far from frame"))

print("== pressure gauges / transmitters (centre, height, side)")
for e in P:
    u = e["name"].upper()
    if "PRESSURE_GUAGE" in u or "PRESSURE_TRANSMITTER" in u:
        print("   %-8s %-28s %-34s at %s" % (g(e), (e["set"] or "")[:28], e["name"][:34], fmt(cen(e))))

print("== pumps: what is directly below the pump base")
for e in P:
    if e["name"].upper().startswith("HPP-"):
        lo = e["ab"][0]
        below = [f for f in P if f is not e and f["ab"][1][2] <= lo[2] + 0.01 and f["ab"][1][2] > lo[2] - 0.25
                 and f["ab"][0][0] < e["ab"][1][0] and f["ab"][1][0] > lo[0] and f["ab"][0][1] < e["ab"][1][1] and f["ab"][1][1] > lo[1]]
        print("   %-8s %-30s base z %.3f  below: %s" % (g(e), e["name"][:30], lo[2], ", ".join(sorted(set(f["name"].split(":")[0][:30] for f in below))) or "NOTHING (floating)"))
