"""Sketch-edit watcher for XpresRoute groups (this ST8 does not re-solve 3D sketches: RecomputeAssemblySketchEdit is off and not offered).
The user types a new value into a red ROUTE dimension; the value is stored but the line does not move. This watcher:
  1. reads every driving dimension of the ROUTE sketch and compares it with the real line length
  2. rebuilds the route from the FIXED start (connection end) along the same directions with the new lengths - the free end moves
  3. moves every inline / attached part (valves, flanges, couplings, groove pipes, instruments, clamps) by the shift of its line start
  4. deletes the old XpresRoute pipes, redraws the ROUTE sketch (route_sketch2), re-creates the XpresRoute pipes (xpres_pipe)
     and points the pipe lengths at measuring dimensions (xpres_followgeom)
Usage: python xpres_watch.py "<group .asm>" [--once]      (loop: checks every 3 s while the group is open)
"""
import os, sys, json, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import win32com.client as w
import route_tool as rt, route_sketch2 as rs2, xpres_pipe as xp, xpres_followgeom as xf
app = rt.app

def seg_dist(p, a, b):
    ab = [b[k] - a[k] for k in range(3)]; L2 = sum(v * v for v in ab) or 1e-12
    t = max(0.0, min(1.0, sum((p[k] - a[k]) * ab[k] for k in range(3)) / L2))
    return math.dist(p, [a[k] + ab[k] * t for k in range(3)])

def check(g, gp):
    name = os.path.splitext(os.path.basename(gp))[0]
    jf = os.path.join(rt.routes_dir(gp), name + ".json"); data = json.load(open(jf))
    changed = False
    for ri, r in enumerate(data["routes"]):
        if not r.get("xpres_pipes"): continue
        sk = next((g.Sketches3D.Item(k) for k in range(1, g.Sketches3D.Count + 1) if g.Sketches3D.Item(k).Name == r["sketch"]), None)
        if sk is None: continue
        D = {sk.Dimensions.Item(i).VariableTableName: sk.Dimensions.Item(i) for i in range(1, sk.Dimensions.Count + 1)}
        vals = [D[d].Value for d in r["dims"]]
        V = r["verts"]; old = [math.dist(V[i], V[i + 1]) for i in range(len(V) - 1)]
        diff = [i for i in range(len(vals)) if abs(vals[i] - old[i]) > 0.0005]
        if not diff: continue
        if any(v <= 0.0005 for v in vals): print("  zero / negative length typed - ignored"); continue
        # new route from the fixed start
        N = [list(V[0])]
        for i, L in enumerate(vals):
            u = rt.unit(rt.sub(V[i + 1], V[i])); N.append([N[i][k] + u[k] * L for k in range(3)])
        shift = [[N[i][k] - V[i][k] for k in range(3)] for i in range(len(V) - 1)]
        print("%s: lines %s changed -> %s mm" % (r["sketch"], [i + 1 for i in diff], [round(vals[i] * 1000, 1) for i in diff]))
        # parts not belonging to the pipes: move with their line
        pipe_occ = set()
        for pn in r["xpres_pipes"]:
            for i in range(1, g.Pipes.Count + 1):
                p = g.Pipes.Item(i)
                if p.Name == pn:
                    for s in p.GetPipeSegments()[1]: pipe_occ.add(w.dynamic.Dispatch(s).Name)
                    for f in p.GetPipeFittings()[1]: pipe_occ.add(w.dynamic.Dispatch(f).Name)
        moved = 0
        for i in range(1, g.Occurrences.Count + 1):
            o = g.Occurrences.Item(i)
            if o.Name in pipe_occ: continue
            lo, hi = o.GetRangeBox(); c = [(lo[k] + hi[k]) / 2 for k in range(3)]
            j = min(range(len(V) - 1), key=lambda q: seg_dist(c, V[q], V[q + 1]))
            if seg_dist(c, V[j], V[j + 1]) > 0.6: continue
            s = shift[j]
            if max(abs(v) for v in s) > 1e-6:
                try: o.Move(*s); moved += 1
                except Exception: print("  (could not move %s)" % o.Name)
        # delete old pipes + their variables, redraw, re-pipe
        for i in range(g.Pipes.Count, 0, -1):
            p = g.Pipes.Item(i)
            if p.Name in r["xpres_pipes"]: p.Delete()
        q = g.Variables.Query("PIPE_%s_R%d_*" % (name[9:15].replace("-", ""), ri + 1), 0, 7, False)
        for i in range(q.Count, 0, -1):
            try: q.Item(i).Delete()
            except Exception: pass
        r["verts"] = N; r.pop("xpres_pipes", None); r.pop("measure_dims", None)
        rs2.rebuild(g, r)
        json.dump(data, open(jf, "w"), indent=1)
        print("  %d parts moved with their lines" % moved)
        changed = True
    if changed:
        g.Save()
        xp.run(gp)            # pipe formulas on the red driving dims (no blue measuring dims - user: "still driven dimensions")
    return changed

if __name__ == "__main__":
    gp = sys.argv[1]
    def doc():
        d = next((app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == gp.lower()), None)
        if d is not None: return d
        # edited in place inside an open (main) assembly: the group is not in Documents, reach it through the occurrence
        for i in range(1, app.Documents.Count + 1):
            top = app.Documents.Item(i)
            try: occs = top.Occurrences
            except Exception: continue
            for j in range(1, occs.Count + 1):
                o = occs.Item(j)
                try:
                    if o.OccurrenceFileName.lower() == gp.lower(): return o.OccurrenceDocument
                except Exception: pass
        return None
    if "--once" in sys.argv:
        g = doc() or app.Documents.Open(gp); print("changed" if check(g, gp) else "no dimension change")
    else:
        print("watching", os.path.basename(gp), "- type new values into the red ROUTE dimensions; Ctrl+C to stop")
        while True:
            try:
                g = doc()
                if g is not None: check(g, gp)
            except Exception as e:
                print("  (busy / %s)" % str(e)[:60])
            time.sleep(3)
