"""Make XpresRoute pipe lengths follow the ROUTE sketch GEOMETRY, not the typed dimension value.
For every route line a second, DRIVEN (measuring) length dimension is added; each PIPE_* variable formula is re-pointed from the
driving dimension to that driven one -> if the sketch does not solve, the pipe does not change either (no pipe sticking out).
Usage: python xpres_followgeom.py "<group .asm>"
"""
import os, sys, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import route_tool as rt
app = rt.app

def run(gp):
    g = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == gp.lower()]
    g = g[0] if g else app.Documents.Open(gp); g.Activate()
    name = os.path.splitext(os.path.basename(gp))[0]
    jf = os.path.join(rt.routes_dir(gp), name + ".json"); data = json.load(open(jf))
    top, front = g.AsmRefPlanes.Item(1), g.AsmRefPlanes.Item(3)
    V = g.Variables
    for r in data["routes"]:
        if not r.get("xpres_pipes") or r.get("measure_dims"): continue
        sk = next(g.Sketches3D.Item(k) for k in range(1, g.Sketches3D.Count + 1) if g.Sketches3D.Item(k).Name == r["sketch"])
        L = sk.Lines3D; D = sk.Dimensions; verts = r["verts"]
        mdims = []
        for i, j in enumerate(r["route_lines"]):
            a, b = verts[i], verts[i + 1]; ax = max(range(3), key=lambda k: abs(b[k] - a[k]))
            D.Plane = front if ax == 2 else top
            m = D.AddLength(L.Item(j))
            try: m.Constraint = False
            except Exception: pass
            mdims.append(m.VariableTableName)
        mp = dict(zip(r["dims"], mdims))
        q = V.Query("PIPE_*", 0, 7, False); n = 0
        for i in range(1, q.Count + 1):
            v = q.Item(i); f = v.Formula
            m = re.match(r"\s*(V\d+)\s*-\s*([\d.]+)", f or "")
            if m and m.group(1) in mp:
                v.Formula = "%s-%s" % (mp[m.group(1)], m.group(2)); n += 1
        r["measure_dims"] = mdims
        print("%s: %d measuring dims added, %d pipe formulas now follow the line geometry" % (r["sketch"], len(mdims), n))
    try: g.UpdateAll()
    except Exception: pass
    json.dump(data, open(jf, "w"), indent=1); g.Save(); print("saved", os.path.basename(gp))

if __name__ == "__main__":
    run(sys.argv[1])
