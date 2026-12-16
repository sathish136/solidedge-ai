"""Rebuild a ROUTE sketch so EVERY route length is a driving (red) dimension (WTT-0774, 18-11-2026).

Findings that made the old sketches fail (route_sketch.constrain):
  - the first element created in a 3D sketch is held fixed by the solver -> its length dimension stays driven (blue);
    fix: create the three locked 10 mm axis lines FIRST, then the route lines
  - Dimensions.AddLength measures in Dimensions.Plane; a vertical line dimensioned in the Top plane reads 0 and fails,
    and a failed dimension stops the whole sketch from solving (edits were stored but never applied);
    fix: x / y lines -> Top (xy), z lines -> Front (xz)
Usage:  python route_sketch2.py "<group .asm>" [sketch name]      (route points from 3D DESIGN\\ROUTES\\<group>.json)
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import route_tool as rt
app = rt.app

def rebuild(g, r, report=print):
    V = r["verts"]; n = len(V) - 1
    for k in range(g.Sketches3D.Count, 0, -1):
        if g.Sketches3D.Item(k).Name == r["sketch"]: g.Sketches3D.Item(k).Delete()
    sk = g.Sketches3D.Add(); L = sk.Lines3D; R = sk.Sketch3DRelations; D = sk.Dimensions
    top, front = g.AsmRefPlanes.Item(1), g.AsmRefPlanes.Item(3)
    axes = []
    for k in range(3):
        e = [0.0, 0.0, 0.0]; e[k] = 0.01; a = L.Add(0.0, 0.0, 0.0, *e); R.AddLock(a); axes.append(a)
    def ax(i): return max(range(3), key=lambda k: abs(V[i + 1][k] - V[i][k]))
    lines = [L.Add(*V[i], *V[i + 1]) for i in range(n)]
    for i in range(n - 1): R.AddConnect(lines[i], 2, lines[i + 1], 1)
    for i, l in enumerate(lines): R.AddParallel(l, axes[ax(i)])
    # driving lengths BEFORE the start lock: with the lock first, line 1 sometimes came out driven (not editable)
    dims = []
    for i, l in enumerate(lines):
        D.Plane = front if ax(i) == 2 else top
        d = D.AddLength(l)
        try: d.Constraint = True
        except Exception: pass
        dims.append(d)
    pt = sk.Points3D.Add(3, [float(v) for v in V[0]]); R.AddLock(pt)
    for kp in (1, 0, 2):
        try: R.AddConnect(lines[0], 1, pt, kp); break
        except Exception: pass
    for d in dims:
        if not d.Constraint:
            try: d.Constraint = True
            except Exception: pass
    sk.Name = r["sketch"]
    bad = [(i + 1, round(d.Value, 4)) for i, d in enumerate(dims) if not d.Constraint or abs(d.Value - rt.norm(rt.sub(V[i + 1], V[i]))) > 1e-4]
    r["route_lines"] = list(range(4, 4 + n))        # sketch line numbers of the route (lines 1-3 are the axis lines)
    r["nlines"] = None
    r["dims"] = [d.VariableTableName for d in dims]
    report("%s: %d route lines, %d driving dims%s" % (r["sketch"], n, sum(1 for d in dims if d.Constraint), ("  NOT OK: %s" % bad) if bad else "  all driving, values = line lengths"))
    return sk, lines, dims, bad

if __name__ == "__main__":
    gp = sys.argv[1]; only = sys.argv[2] if len(sys.argv) > 2 else None
    g = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == gp.lower()]
    g = g[0] if g else app.Documents.Open(gp); g.Activate()
    name = os.path.splitext(os.path.basename(gp))[0]
    jf = os.path.join(rt.routes_dir(gp), name + ".json"); data = json.load(open(jf))
    for r in data["routes"]:
        if only and r["sketch"] != only: continue
        rebuild(g, r)
    json.dump(data, open(jf, "w"), indent=1); g.Save(); print("saved", os.path.basename(gp))
