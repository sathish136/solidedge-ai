"""Remove the blue measuring dimensions from ROUTE sketches and point the PIPE_* formulas back at the red driving dimensions
(the watcher keeps sketch and pipes in step, so only the red editable dimensions should be visible).
Usage: python xpres_unmeasure.py "<group .asm>"
"""
import os, sys, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import route_tool as rt
app = rt.app

def run(gp):
    g = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == gp.lower()]
    g = g[0] if g else app.Documents.Open(gp)
    name = os.path.splitext(os.path.basename(gp))[0]
    jf = os.path.join(rt.routes_dir(gp), name + ".json"); data = json.load(open(jf))
    for r in data["routes"]:
        md = r.get("measure_dims")
        if not md: continue
        back = dict(zip(md, r["dims"]))
        q = g.Variables.Query("PIPE_*", 0, 7, False); n = 0
        for i in range(1, q.Count + 1):
            v = q.Item(i); m = re.match(r"\s*(V\d+)\s*-\s*([\d.]+)", v.Formula or "")
            if m and m.group(1) in back: v.Formula = "%s-%s" % (back[m.group(1)], m.group(2)); n += 1
        sk = next(g.Sketches3D.Item(k) for k in range(1, g.Sketches3D.Count + 1) if g.Sketches3D.Item(k).Name == r["sketch"])
        D = sk.Dimensions; k = 0
        for i in range(D.Count, 0, -1):
            if D.Item(i).VariableTableName in md: D.Item(i).Delete(); k += 1
        r.pop("measure_dims", None)
        print("%s: %d blue measuring dims removed, %d pipe formulas on the red dims" % (r["sketch"], k, n))
    json.dump(data, open(jf, "w"), indent=1); g.Save(); print("saved", os.path.basename(gp))

if __name__ == "__main__":
    run(sys.argv[1])
