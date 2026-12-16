# XpresRoute piping from the constrained ROUTE sketches (user 18-11-2026: "piping created by Xpress Route from the 3D sketch, edit the
# sketch -> piping adjusts").  Native XpresRoute PIPE needs the Standard Parts pipe library (not set up on WTT-PC-003), so the runs are
# made with XpresRoute TUBE (Occurrences.AddTube): one tube part per straight-pipe + SR-elbow run, linked to the route-sketch lines,
# bend radius = the SR elbow radius, OD / wall = ASME B36.19 SCH 10S / 5S (the U:\WTT-SE NEW LIBRARY\SS316L\SCH-xx\PIPE sizes).
# A run breaks where an inline item sits (valve set, flange / stub end, groove pipe + coupling, reducer); negative ExtendStart / ExtendEnd
# trim the tube back to the item faces.  The replaced WTT pipe + elbow parts are deleted only when the tube matches their envelope.
#   python xpres_tubes.py "<group .asm>" [--go]          (without --go: plan only)
import os, sys, json, math, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import win32com.client as w
import se_common as se, route_tool as rt, swap_3way_we as S
app = w.GetActiveObject("SolidEdge.Application")
OD = {15: .0213, 20: .0267, 25: .0334, 32: .0422, 40: .0483, 50: .0603, 65: .0730, 80: .0889, 100: .1143, 125: .1413, 150: .1683, 200: .2191}
WALL = {"10": {15: .00211, 20: .00211, 25: .00277, 32: .00277, 40: .00277, 50: .00277, 65: .00305, 80: .00305, 100: .00305, 125: .0034, 150: .0034, 200: .00376},
        "05": {15: .00165, 20: .00165, 25: .00165, 32: .00165, 40: .00165, 50: .00165, 65: .00211, 80: .00211, 100: .00211, 125: .00277, 150: .00277, 200: .00277}}
TOL = 0.003
def sub(a, b): return [a[i] - b[i] for i in range(3)]
def bx(o): lo, hi = o.GetRangeBox(); return list(lo), list(hi)
def dn_sch(name):
    m = re.search(r"SCH-?(\d+)_DN(\d+)", name.upper()); return (int(m.group(2)), m.group(1).zfill(2)) if m else (None, None)

def plan_route(g, r, byname):
    V = r["verts"]; n = len(V) - 1; Ls = [math.dist(V[i], V[i + 1]) for i in range(n)]
    iv = [[] for _ in range(n)]; dns = set()
    for nm, (si, a, b) in r.get("pipe_seg", {}).items():
        iv[si].append([min(a, b), max(a, b)]); d, sch = dn_sch(nm); dns.add((d, sch))
    elbow_at = {}
    for nm in r.get("elbows", []):
        o = byname.get(nm)
        if o is None: continue
        c = -S.lrange(o)[0][0]; lo, hi = bx(o); cc = [(lo[k] + hi[k]) / 2 for k in range(3)]
        k = min(range(1, n), key=lambda j: math.dist(cc, V[j])) if n > 1 else None
        if k is not None and math.dist(cc, V[k]) < 1.1 * c: elbow_at[k] = c
    for k, c in elbow_at.items():
        iv[k - 1].append([Ls[k - 1] - c, Ls[k - 1]]); iv[k].append([0.0, c])
    merged = []
    for i in range(n):
        m = []
        for a, b in sorted(iv[i]):
            if m and a <= m[-1][1] + TOL: m[-1][1] = max(m[-1][1], b)
            else: m.append([a, b])
        merged.append(m)
    chains, cur = [], None
    for i in range(n):
        for j, (a, b) in enumerate(merged[i]):
            if cur is not None and j == 0 and a < TOL and i in elbow_at: cur["b"] = b; cur["seg_b"] = i
            else:
                if cur: chains.append(cur)
                cur = {"seg_a": i, "a": a, "seg_b": i, "b": b}
            if not (b > Ls[i] - TOL and (i + 1) in elbow_at):
                chains.append(cur); cur = None
    if cur: chains.append(cur)
    out = []
    for c in chains:
        es = -c["a"] if c["a"] > 0.0005 else 0.0
        ee = -(Ls[c["seg_b"]] - c["b"]) if Ls[c["seg_b"]] - c["b"] > 0.0005 else 0.0
        out.append(dict(c, es=es, ee=ee, L=sum(Ls[c["seg_a"]:c["seg_b"] + 1]) + es + ee))
    return out, dns, elbow_at, Ls

def run(group, go=False):
    g = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == group.lower()]
    opened = not g
    if opened: app.Documents.Open(group); g = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == group.lower()]
    g = g[0]; g.Activate()
    name = os.path.splitext(os.path.basename(group))[0]
    jf = os.path.join(rt.routes_dir(group), name + ".json"); data = json.load(open(jf))
    byname = {g.Occurrences.Item(i).Name: g.Occurrences.Item(i) for i in range(1, g.Occurrences.Count + 1)}
    P = os.path.join(os.path.dirname(os.path.dirname(group)), "PARTS")
    for ri, r in enumerate(data["routes"], 1):
        if r.get("tubes"): print(r["sketch"], ": already XpresRoute tubes", r["tubes"]); continue
        chains, dns, elbow_at, Ls = plan_route(g, r, byname)
        if len(dns) != 1: print(r["sketch"], ": mixed sizes", dns, "- skipped"); continue
        dn, sch = dns.pop(); c = list(elbow_at.values())[0] if elbow_at else 1.0 * OD[dn]
        print("%s: DN%d SCH%s, %d lines, %d elbows -> %d tube runs" % (r["sketch"], dn, sch, len(Ls), len(elbow_at), len(chains)))
        for k, ch in enumerate(chains, 1):
            print("   run %d: line %d (+%.3f) .. line %d (to %.3f of %.3f)  extend %.3f / %.3f  length %.3f" % (k, ch["seg_a"] + 1, ch["a"], ch["seg_b"] + 1, ch["b"], Ls[ch["seg_b"]], ch["es"], ch["ee"], ch["L"]))
        if not go: continue
        sk = next(g.Sketches3D.Item(k) for k in range(1, g.Sketches3D.Count + 1) if g.Sketches3D.Item(k).Name == r["sketch"])
        lines = [sk.Lines3D.Item(j) for j in range(1, r.get("nlines", len(Ls)) + 1)]
        old = [byname[n_] for n_ in list(r.get("pipe_seg", {})) + r.get("elbows", []) if n_ in byname]
        olo = [min(bx(o)[0][k] for o in old) for k in range(3)]; ohi = [max(bx(o)[1][k] for o in old) for k in range(3)]
        made = []
        for k, ch in enumerate(chains, 1):
            pf = os.path.join(P, "TUBE_SS316L_SCH%s_DN%d_%s_R%d_%d.par" % (sch, dn, name[9:], ri, k))
            if os.path.exists(pf): os.remove(pf)
            o = g.Occurrences.AddTube(lines[ch["seg_a"]:ch["seg_b"] + 1], pf, se.TEMPLATES["part"], False, "Stainless Steel",
                                      c, OD[dn], 0.0, WALL[sch][dn], ch["es"], ch["ee"], True)
            made.append(o)
        tlo = [min(bx(o)[0][k] for o in made) for k in range(3)]; thi = [max(bx(o)[1][k] for o in made) for k in range(3)]
        dev = max(max(abs(tlo[k] - olo[k]), abs(thi[k] - ohi[k])) for k in range(3))
        print("   tubes envelope vs old pipes+elbows: %.1f mm" % (dev * 1000))
        if dev > 0.006:
            print("   MISMATCH - old parts kept, tubes left for checking"); continue
        for o in old: o.Delete()
        r["tubes"] = [o.Name for o in made]; r["tube_spec"] = {"dn": dn, "sch": sch, "od": OD[dn], "wall": WALL[sch][dn], "bend_r": c}
        print("   replaced %d pipes/elbows by %s" % (len(old), ", ".join(r["tubes"])))
    if go:
        json.dump(data, open(jf, "w"), indent=1); g.Save(); print("saved", os.path.basename(group))
    if opened: g.Close(False)

if __name__ == "__main__":
    run(sys.argv[1], "--go" in sys.argv)
