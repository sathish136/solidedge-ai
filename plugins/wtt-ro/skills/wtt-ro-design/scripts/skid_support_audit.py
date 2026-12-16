# Pipe support audit: every straight pipe inside the skid needs clamps at max-span spacing and next to heavy items.
import os, sys, math, json
import win32com.client as w
app = w.GetActiveObject("SolidEdge.Application")
TOP = r"C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS\WTT-0774-RO-2000KLD\3D DESIGN\WTT-0774-RO-000-00.asm"
t = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == TOP.lower()][0]


def M4(o):
    m = o.GetMatrix(); return [[m[0], m[4], m[8], m[12]], [m[1], m[5], m[9], m[13]], [m[2], m[6], m[10], m[14]], [0, 0, 0, 1]]
def mul(A, B): return [[sum(A[i][k] * B[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
def xf(M, p): return [M[r][0] * p[0] + M[r][1] * p[1] + M[r][2] * p[2] + M[r][3] for r in range(3)]


LR = {}
def lrange(o):
    f = o.OccurrenceFileName
    if f not in LR:
        try:
            d = o.OccurrenceDocument; lo = [9] * 3; hi = [-9] * 3
            for k in range(1, d.Models.Count + 1):
                a, b = d.Models.Item(k).Body.GetRange()
                for i in range(3): lo[i] = min(lo[i], a[i]); hi[i] = max(hi[i], b[i])
            LR[f] = (lo, hi)
        except Exception:
            LR[f] = (None, None)
    return LR[f]


pipes, clamps, frame, heavy = [], [], [], []
HEAVY = ("3PBV", "3WAY", "PBFV", "KGV", "EMFM", "BV_3P", "PNEUMATIC-BV", "AUTOGLOBE", "GLV-", "AGV-", "GATE_VALVE", "PBV")
def walk(doc, Mp, grp, setn, depth):
    for i in range(1, doc.Occurrences.Count + 1):
        o = doc.Occurrences.Item(i); n = o.Name; u = n.upper()
        try: Mw = mul(Mp, M4(o))
        except Exception: continue
        if o.OccurrenceFileName.lower().endswith(".asm"):
            if depth >= 1 and any(h in u for h in HEAVY):
                lo, hi = o.GetRangeBox() if depth == 1 else (None, None)
                if lo: heavy.append(dict(name=n, grp=grp, ab=(list(lo), list(hi))))
            if u.startswith(("PI-", "PV_SAMPLING")): continue
            if depth < 3:
                try: walk(o.OccurrenceDocument, Mw, grp or n, (setn or n) if depth >= 1 else "", depth + 1)
                except Exception: pass
            continue
        lo, hi = lrange(o)
        if lo is None: continue
        cs = [xf(Mw, (x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        ab = ([min(c[k] for c in cs) for k in range(3)], [max(c[k] for c in cs) for k in range(3)])
        if u.startswith("PIPE_") and not setn and abs(lo[0] + hi[0]) < 1e-3:
            a = xf(Mw, (0, lo[1], 0)); b = xf(Mw, (0, hi[1], 0)); L = math.dist(a, b)
            dn = int(u.split("_DN")[1].split("_")[0])
            pipes.append(dict(name=n, grp=grp, a=a, b=b, L=L, r=hi[0], dn=dn))
        elif u.startswith("CLAMP_"):
            clamps.append(dict(name=n, grp=grp, c=xf(Mw, (0, 0, 0)), ab=ab))
        elif ("TUBE" in u and (grp.upper().startswith("WTT-0774-300-01") or "SUPPORT" in u)):
            frame.append(dict(name=n, grp=grp, ab=ab))
        elif not setn and any(h in u for h in HEAVY):
            heavy.append(dict(name=n, grp=grp, ab=ab))
walk(t, [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "", "", 0)
print("pipes", len(pipes), "clamps", len(clamps), "frame", len(frame), "heavy", len(heavy), file=sys.stderr)


def span(dn): return 1.5 if dn <= 32 else 2.0 if dn <= 65 else 2.5 if dn <= 100 else 3.0
def proj(p, a, b):
    d = [b[i] - a[i] for i in range(3)]; L2 = sum(x * x for x in d)
    s = sum((p[i] - a[i]) * d[i] for i in range(3)) / L2 if L2 > 0 else 0
    q = [a[i] + d[i] * s for i in range(3)]; return s, math.dist(p, q)
def boxdist(p, ab):
    return math.sqrt(sum(max(ab[0][k] - p[k], 0, p[k] - ab[1][k]) ** 2 for k in range(3)))


def ray(P, u, maxd=0.75):
    best = None
    for f in frame:
        lo, hi = f["ab"]; tmin, tmax = 0.0, maxd; ok = True
        for k in range(3):
            if abs(u[k]) < 1e-9:
                if not (lo[k] <= P[k] <= hi[k]): ok = False; break
            else:
                t1 = (lo[k] - P[k]) / u[k]; t2 = (hi[k] - P[k]) / u[k]
                t1, t2 = min(t1, t2), max(t1, t2); tmin = max(tmin, t1); tmax = min(tmax, t2)
        if ok and tmin <= tmax and (best is None or tmin < best[0]): best = (tmin, f["name"])
    return best


def attach(P, d, r):
    axes = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, -1), (0, 0, 1)]
    opts = []
    for u in axes:
        if abs(sum(u[i] * d[i] for i in range(3))) > 0.5: continue
        h = ray(P, u)
        if h and h[0] > r + 0.015: opts.append((h[0], u, h[1]))
    opts.sort(); return opts


needs = []
for p in pipes:
    if p["L"] < 0.25 or p["dn"] <= 20: continue
    d = [(p["b"][i] - p["a"][i]) / p["L"] for i in range(3)]
    on = []
    for c in clamps:
        s, dist = proj(c["c"], p["a"], p["b"])
        if -0.02 <= s <= 1.02 and dist < p["r"] + 0.01: on.append(s * p["L"])
    on.sort()
    req = []
    # heavy item next to either pipe end -> clamp within 0.4 m of that end
    for endpt, s0 in ((p["a"], 0.0), (p["b"], p["L"])):
        for h in heavy:
            if boxdist(endpt, h["ab"]) < 0.03:
                if not any(abs(x - s0) < 0.4 for x in on): req.append((min(max(s0 + (0.15 if s0 == 0 else -0.15), 0.08), p["L"] - 0.08), "next to " + h["name"][:30]))
                break
    S = span(p["dn"])
    pts = [0.0] + on + [p["L"]]
    if p["L"] > S * 0.6 and not on and not req: req.append((p["L"] / 2, "span %.2f m, no clamp" % p["L"]))
    else:
        for a_, b_ in zip(pts, pts[1:]):
            if b_ - a_ > S: req.append(((a_ + b_) / 2, "gap %.2f m > %.1f" % (b_ - a_, S)))
    vertical = abs(d[2]) > 0.9
    if vertical and p["L"] > 1.0 and not on and not req: req.append((p["L"] / 2, "riser %.2f m unguided" % p["L"]))
    for s, why in req:
        P = [p["a"][i] + d[i] * s for i in range(3)]
        opts = attach(P, d, p["r"])
        needs.append(dict(pipe=p["name"], grp=p["grp"], dn=p["dn"], r=p["r"], d=d, P=P, why=why, opts=[(round(o[0], 3), o[1], o[2]) for o in opts[:3]]))
for n in needs:
    o = n["opts"][0] if n["opts"] else None
    print("%-9s %-42s DN%-3d %-34s at %s -> %s" % (n["grp"][9:18], n["pipe"][:42], n["dn"], n["why"][:34], [round(v, 3) for v in n["P"]],
          ("clamp %.0f mm to %s dir %s" % (o[0] * 1000, o[2][:30], o[1])) if o else "NO MEMBER IN REACH -> frame extension"))
print("NEEDS", len(needs), "without member", sum(1 for n in needs if not n["opts"]))
json.dump(dict(needs=needs, frame=frame), open(os.path.join(os.environ["TEMP"], "support_needs.json"), "w"))
