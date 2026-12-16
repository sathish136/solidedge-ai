# Geometric foul check over the whole WTT-0774 RO top assembly.
# pipes = exact cylinders, SR elbows = sphere chains, everything else = oriented local boxes.
import os, sys, math, json, re
import win32com.client as w
app = w.GetActiveObject("SolidEdge.Application")
TOP = os.environ.get("WTT_TOP", "")          # top assembly path; empty = the *-RO-000-00.asm open in Solid Edge
t = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1)
     if (TOP and app.Documents.Item(i).FullName.lower() == TOP.lower()) or (not TOP and app.Documents.Item(i).Name.lower().endswith("-ro-000-00.asm"))][0]
TOL = float(sys.argv[1]) if len(sys.argv) > 1 else 0.003
SKIP = ("WASHER", "NUT", "BOLT", "GASKET", "STUD", "ROD", "SCREW", "CABLE")


def M4(o):
    m = o.GetMatrix()
    return [[m[0], m[4], m[8], m[12]], [m[1], m[5], m[9], m[13]], [m[2], m[6], m[10], m[14]], [0, 0, 0, 1]]


def mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def xf(M, p):
    return [M[r][0] * p[0] + M[r][1] * p[1] + M[r][2] * p[2] + M[r][3] for r in range(3)]


LR = {}


def lrange(o):
    f = o.OccurrenceFileName
    if f in LR:
        return LR[f]
    lo = [9.0] * 3
    hi = [-9.0] * 3
    boxes = []
    try:
        d = o.OccurrenceDocument
        for k in range(1, d.Models.Count + 1):
            a, b = d.Models.Item(k).Body.GetRange()
            boxes.append((list(a), list(b)))
            for i in range(3):
                lo[i] = min(lo[i], a[i])
                hi[i] = max(hi[i], b[i])
    except Exception:
        lo = hi = None
    LR[f] = (lo, hi, boxes)
    return LR[f]


P = []
I4 = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]


def add(o, M, grp, setn):
    n = o.Name
    u = n.upper()
    if any(s in u for s in SKIP):
        return
    fp = o.OccurrenceFileName.upper()
    if "WTT-SE NEW LIBRARY" in fp and "\\FRAMES\\" in fp:
        # native frame member: the library section part has its own nominal length - use the occurrence box
        # (frame members are axis-aligned; the frame group sits at the top-assembly origin)
        a, b = o.GetRangeBox(); lo, hi = list(a), list(b)
        P.append(dict(name=n, grp=grp, set=setn, ab=(lo, hi), M=I4, lo=lo, hi=hi, boxes=[(lo, hi)], kind="box"))
        return
    lo, hi, boxes = lrange(o)
    if lo is None or lo[0] > hi[0]:
        return
    cs = [xf(M, (x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    ab = ([min(c[k] for c in cs) for k in range(3)], [max(c[k] for c in cs) for k in range(3)])
    e = dict(name=n, grp=grp, set=setn, ab=ab, M=M, lo=lo, hi=hi, boxes=boxes or [(lo, hi)])
    if u.startswith("PIPE_") and "_ADJ" in u:
        # XpresRoute adjustable segment: the shared part file keeps the library length, the occurrence has its own -
        # take the real length from the occurrence box along the pipe axis (part y); zero-length segments are skipped
        try:
            a_, b_ = o.GetRangeBox()
        except Exception:
            return
        ax = [M[r_][1] for r_ in range(3)]; k_ = max(range(3), key=lambda q: abs(ax[q]))
        L_ = b_[k_] - a_[k_]
        if L_ < 0.002:
            return
        c_ = [(a_[q] + b_[q]) / 2 for q in range(3)]
        ua = [ax[q] * (L_ / 2) for q in range(3)]
        e.update(kind="cyl", a=[c_[q] - ua[q] for q in range(3)], b=[c_[q] + ua[q] for q in range(3)], r=hi[0],
                 ab=(list(a_), list(b_)))
    elif u.startswith("PIPE_") and abs(lo[0] + hi[0]) < 1e-3 and abs(lo[2] + hi[2]) < 1e-3:
        e.update(kind="cyl", a=xf(M, (0, lo[1], 0)), b=xf(M, (0, hi[1], 0)), r=hi[0])
    elif u.startswith("ELBOW_") and "_SR_" in u:
        c = -lo[0]
        r = hi[0]
        pts = [xf(M, (-c + c * math.cos(th), c * math.sin(th), 0)) for th in [i * math.pi / 16 for i in range(9)]]
        e.update(kind="elb", pts=pts, r=r)
    else:
        e.update(kind="box")
    P.append(e)


def walk(doc, Mp, grp, setn, depth):
    for i in range(1, doc.Occurrences.Count + 1):
        o = doc.Occurrences.Item(i)
        try:
            Mw = mul(Mp, M4(o))
        except Exception:
            continue
        if o.OccurrenceFileName.lower().endswith(".asm"):
            if depth < 4:
                try:
                    walk(o.OccurrenceDocument, Mw, grp or o.Name, (setn or o.Name) if depth >= 1 else "", depth + 1)
                except Exception:
                    pass
            continue
        add(o, Mw, grp, setn)


walk(t, I4, "", "", 0)
print("parts", len(P), file=sys.stderr)


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def seg_seg(p1, q1, p2, q2):
    d1 = sub(q1, p1)
    d2 = sub(q2, p2)
    r = sub(p1, p2)
    a = dot(d1, d1)
    e = dot(d2, d2)
    f = dot(d2, r)
    if a < 1e-12 and e < 1e-12:
        return math.dist(p1, p2), 0, 0
    if a < 1e-12:
        s = 0
        tt = min(max(f / e, 0), 1)
    else:
        c = dot(d1, r)
        if e < 1e-12:
            tt = 0
            s = min(max(-c / a, 0), 1)
        else:
            b = dot(d1, d2)
            den = a * e - b * b
            s = min(max((b * f - c * e) / den, 0), 1) if den > 1e-12 else 0
            tt = (b * s + f) / e
            if tt < 0:
                tt = 0
                s = min(max(-c / a, 0), 1)
            elif tt > 1:
                tt = 1
                s = min(max((b - c) / a, 0), 1)
    c1 = [p1[i] + d1[i] * s for i in range(3)]
    c2 = [p2[i] + d2[i] * tt for i in range(3)]
    return math.dist(c1, c2), s, tt


def pt_seg(p, a, b):
    d = sub(b, a)
    L2 = dot(d, d)
    s = 0 if L2 < 1e-12 else min(max(dot(sub(p, a), d) / L2, 0), 1)
    return math.dist(p, [a[i] + d[i] * s for i in range(3)]), s


def pt_box(p, e):
    """signed distance from a world point to the part's local box (negative inside)"""
    M = e["M"]
    q = sub(p, [M[0][3], M[1][3], M[2][3]])
    lp = [sum(M[r][c] * q[r] for r in range(3)) for c in range(3)]
    lo, hi = e["lo"], e["hi"]
    d = [max(lo[k] - lp[k], 0, lp[k] - hi[k]) for k in range(3)]
    out = math.sqrt(sum(x * x for x in d))
    if out > 0:
        return out
    return -min(min(lp[k] - lo[k], hi[k] - lp[k]) for k in range(3))


def samples(e, step=0.01):
    """points along the centreline with their distance to the nearest open end"""
    if e["kind"] == "cyl":
        L = math.dist(e["a"], e["b"])
        n = max(2, int(L / step) + 1)
        return [([e["a"][i] + (e["b"][i] - e["a"][i]) * k / (n - 1) for i in range(3)], min(k / (n - 1) * L, (1 - k / (n - 1)) * L)) for k in range(n)]
    m = len(e["pts"])
    arc = math.pi / 2 * (-e["lo"][0]) / (m - 1)
    return [(p, min(k, m - 1 - k) * arc) for k, p in enumerate(e["pts"])]


def box_box(e, f):
    def axes(x):
        M = x["M"]
        return [[M[0][c], M[1][c], M[2][c]] for c in range(3)]

    def ctr(x):
        return xf(x["M"], [(x["lo"][k] + x["hi"][k]) / 2 for k in range(3)])

    def half(x):
        return [(x["hi"][k] - x["lo"][k]) / 2 for k in range(3)]

    A, B = axes(e), axes(f)
    ha, hb = half(e), half(f)
    T = sub(ctr(f), ctr(e))
    best = 9
    cand = A + B + [[a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]] for a in A for b in B]
    for L in cand:
        n = math.sqrt(dot(L, L))
        if n < 1e-6:
            continue
        L = [x / n for x in L]
        ra = sum(ha[k] * abs(dot(A[k], L)) for k in range(3))
        rb = sum(hb[k] * abs(dot(B[k], L)) for k in range(3))
        best = min(best, ra + rb - abs(dot(T, L)))
        if best <= 0:
            return best
    return best


def has(x, *k):
    return any(s in x for s in k)


def legit(a, b):
    na, nb = a["name"].upper(), b["name"].upper()
    for x, y in ((na, nb), (nb, na)):
        if has(x, "CLAMP") and has(y, "PROTEC"):
            return True
        if has(x, "STRAP", "SADDLE") and has(y, "PROTEC", "TUBE", "STRAP", "SADDLE"):
            return True
        if has(x, "HOSE", "COLLER", "GP_SS", "VICTAULIC") and has(y, "PROTEC", "HOSE", "COLLER", "GP_SS", "VICTAULIC", "PIPE_", "ELBOW", "TEE", "ENDCAP"):
            return True
        if has(x, "TUBE", "BASE_PLATE", "LIFTING_PAD") and has(y, "TUBE", "BASE_PLATE", "LIFTING_PAD", "PANEL", "HPP-", "CRN", "SUPPORT"):
            return True
        if has(x, "FLANGE", "STUBEND") and has(y, "FLANGE", "STUBEND", "PIPE_", "ELBOW", "TEE", "REDUCER", "EMFM", "VALVE", "BV", "KGV", "PBFV", "3PBV", "3WAY", "HPP", "CRN", "GATE", "GLOBE", "ENDCAP"):
            return True
        if has(x, "PROTEC") and has(y, "RO-SC", "SAMPLING"):
            return True
        if has(x, "PROTEC") and has(y, "REC_TUBE", "SQ_TUBE", "PERMEATE_HOSE", "VICTAULIC", "GP_SS"):
            return True
        if has(x, "HPP-", "CRN") and has(y, "REDUCER", "FLANGE", "STUBEND", "SQ_TUBE"):
            return True
        if has(x, "FTA_", "SAMPLING") and has(y, "PIPE_", "FTA", "SAMPLING", "ELBOW", "STUBEND", "TEE"):
            return True
    return False


END = 0.035   # pipe ends within this distance may sit inside fittings / be welded


def pen_pair(e, f):
    ka, kb = e["kind"], f["kind"]
    if ka == "cyl" and kb == "cyl":
        d, s, tt = seg_seg(e["a"], e["b"], f["a"], f["b"])
        pen = e["r"] + f["r"] - d
        if pen > TOL:
            La = math.dist(e["a"], e["b"])
            Lb = math.dist(f["a"], f["b"])
            m = max(e["r"], f["r"]) + 0.005
            if min(s, 1 - s) * La < m or min(tt, 1 - tt) * Lb < m:
                return 0
        return pen
    if ka in ("cyl", "elb") and kb in ("cyl", "elb"):
        pen = 0
        endc = END if not (ka == "elb" and kb == "elb") else e["r"] + f["r"] + 0.01
        for p, de in samples(e):
            if de < endc:
                continue
            if kb == "cyl":
                d, s = pt_seg(p, f["a"], f["b"])
                if min(s, 1 - s) * math.dist(f["a"], f["b"]) < END:
                    continue
                pn = e["r"] + f["r"] - d
            else:
                best = None
                for q, dq in samples(f):
                    if dq < endc:
                        continue
                    dd = math.dist(p, q)
                    best = dd if best is None else min(best, dd)
                pn = e["r"] + f["r"] - best if best is not None else 0
            pen = max(pen, pn)
        return pen
    def parts(x):
        return [dict(x, lo=b[0], hi=b[1]) for b in x["boxes"]]
    if ka == "box" and kb == "box":
        return max(box_box(a, b) for a in parts(e) for b in parts(f))
    bx, ot = (e, f) if ka == "box" else (f, e)
    pen = 0
    pb = parts(bx)
    for p, de in samples(ot):
        if de < END:
            continue
        pen = max(pen, ot["r"] - min(pt_box(p, b) for b in pb))
    return pen


fouls = []
P.sort(key=lambda e: e["ab"][0][0])
act = []
for e in P:
    act = [f for f in act if f["ab"][1][0] > e["ab"][0][0] + TOL]
    for f in act:
        if not all(f["ab"][0][k] < e["ab"][1][k] - TOL and e["ab"][0][k] < f["ab"][1][k] - TOL for k in range(3)):
            continue
        if e["set"] and e["set"] == f["set"] and e["grp"] == f["grp"]:
            continue
        ne, nf = e["name"].upper(), f["name"].upper()
        cl = (e, f) if "CLAMP" in ne else (f, e) if "CLAMP" in nf else None
        if cl:
            c_, o_ = cl; no = o_["name"].upper()
            dn_c = re.search(r"DN\d+", c_["name"].upper()); dn_o = re.search(r"DN\d+", no)
            if has(no, "PIPE_", "ELBOW") and (c_["grp"] == o_["grp"] or (dn_c and dn_o and dn_c.group() == dn_o.group())):
                continue                                      # clamp ring on its own pipe (also when filed in another group)
            if has(no, "TUBE", "BASE_PLATE", "S1610BP"):
                pen = pen_pair(e, f)                          # clamp foot on the frame: only a real sink counts
                if pen > 0.005:
                    at = [round((max(e["ab"][0][k], f["ab"][0][k]) + min(e["ab"][1][k], f["ab"][1][k])) / 2, 3) for k in range(3)]
                    fouls.append((round(pen * 1000), e["grp"][9:16], e["name"][:46], f["grp"][9:16], f["name"][:46], at))
                continue
        if legit(e, f):
            continue
        VALVES = ("3WAY", "PNEUMATIC", "BV_3P", "KGV", "PBFV", "GATE_VALVE", "GLOBE", "SCV", "AGV", "EMFM", "BFV", "NRV")
        if e["grp"] == f["grp"] and ((has(ne, *VALVES) and has(nf, "PIPE_", "ELBOW")) or (has(nf, *VALVES) and has(ne, "PIPE_", "ELBOW"))):
            continue                                          # welded-end valve set on its own (unbroken) line
        if (has(ne, "L_ANGLE") and "JB" in e["set"].upper() + f["set"].upper()) or (has(nf, "L_ANGLE") and "JB" in e["set"].upper() + f["set"].upper()):
            continue                                          # panel mounting angle (L shape, box test is too coarse)
        if e["grp"] == f["grp"] and (e["set"].upper().startswith("PI") or f["set"].upper().startswith("PI")) and not (e["set"] and f["set"]):
            continue
        pen = pen_pair(e, f)
        if pen > TOL:
            at = [round((max(e["ab"][0][k], f["ab"][0][k]) + min(e["ab"][1][k], f["ab"][1][k])) / 2, 3) for k in range(3)]
            fouls.append((round(pen * 1000), e["grp"][9:16], (e["set"][:24] + ">" if e["set"] else "") + e["name"][:46],
                          f["grp"][9:16], (f["set"][:24] + ">" if f["set"] else "") + f["name"][:46], at))
    act.append(e)
fouls.sort(reverse=True)
for x in fouls:
    print("%4d mm | %s %-72s | %s %-72s | at %s" % x)
print("FOULS", len(fouls))
json.dump(fouls, open(os.path.join(os.environ["TEMP"], "fouls.json"), "w"))
