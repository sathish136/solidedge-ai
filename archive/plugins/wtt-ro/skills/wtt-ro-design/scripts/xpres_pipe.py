"""XpresRoute PIPE on prepared ROUTE sketches (xpres_prep.py + route_sketch2.py), WTT library pipe + SR elbow.

Scripted Pipes.Add leaves straight segments at the library model length (the UI command's piping standard cannot be set
through COM), so each segment becomes an ADJUSTABLE part: its LL is driven by an assembly variable
    PIPE_<group>_R<route>_<run>_<seg> = <sketch length dimension> - <elbow allowance>
-> edit a red ROUTE dimension (in the 3D sketch) -> XpresRoute moves the elbows, the formula re-sizes the pipe.
The adjustable pipe is a project copy (PARTS\\..._ADJ.par) of U:\\WTT-SE NEW LIBRARY\\SS316L\\SCH-xx\\PIPE\\<pipe>.par; the library is not touched.
Usage: python xpres_pipe.py "<group .asm>"
"""
import os, sys, json, math, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import win32com.client as w
import route_tool as rt
app = rt.app
OD = {15: .0213, 20: .0267, 25: .0334, 32: .0422, 40: .0483, 50: .0603, 65: .0730, 80: .0889, 100: .1143, 125: .1413, 150: .1683, 200: .2191}

def adj_pipe(lib_pipe, parts_dir):
    f = os.path.join(parts_dir, os.path.basename(lib_pipe)[:-4] + "_ADJ.par")
    if os.path.exists(f): return f
    shutil.copy2(lib_pipe, f); os.chmod(f, 0o666)
    p = app.Documents.Open(f)
    try:
        llv = p.Variables.Query("LL", 0, 2, False).Item(1)
        p.AdjustableDefinition.SetAdjustables(1, [llv], ["pipe length (XpresRoute segment)"]); p.Save()
    finally:
        p.Close(False)
    return f

def kp(line, k):
    import pythoncom
    r = line._oleobj_.InvokeTypes(140, 0, 1, (24, 0), ((3, 1), (pythoncom.VT_BYREF | pythoncom.VT_ARRAY | pythoncom.VT_R8, 3)), k, [0.0, 0.0, 0.0])
    return list(r) if r else None

def run(gp):
    g = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == gp.lower()]
    g = g[0] if g else app.Documents.Open(gp); g.Activate()
    name = os.path.splitext(os.path.basename(gp))[0]
    jf = os.path.join(rt.routes_dir(gp), name + ".json"); data = json.load(open(jf))
    parts = os.path.join(os.path.dirname(os.path.dirname(gp)), "PARTS")
    for ri, r in enumerate(data["routes"], 1):
        x = r.get("xpres")
        if not x or r.get("xpres_pipes"): continue
        sk = next(g.Sketches3D.Item(k) for k in range(1, g.Sketches3D.Count + 1) if g.Sketches3D.Item(k).Name == r["sketch"])
        L = sk.Lines3D; dims = {d: None for d in r["dims"]}
        D = sk.Dimensions; dimobj = {D.Item(i).VariableTableName: D.Item(i) for i in range(1, D.Count + 1)}
        route_lines = [L.Item(j) for j in r["route_lines"]]
        made = []
        for k, run_ in enumerate(x["runs"], 1):
            lines = [route_lines[j - 1] for j in run_]
            spec = x.get("run_spec", {}).get(str(k), {})          # per-run size (e.g. DN125 inlet + riser before a reducer)
            pipe = adj_pipe(spec.get("pipe", x["pipe"]), parts)
            p = g.Pipes.Add(OD[spec.get("dn", x["dn"])], len(lines), lines, False, 0.0, pipe, spec.get("elbow", x["elbow"]), "", "", "")
            n, occs, segl, lens = p.GetPipeLengths()
            for si, (s, sl, Lg) in enumerate(zip(occs, segl, lens), 1):
                o = w.dynamic.Dispatch(s); sl = w.dynamic.Dispatch(sl)
                a, b = kp(sl, 1), kp(sl, 2)
                j = min(range(len(route_lines)), key=lambda q: math.dist(kp(route_lines[q], 1), a) + math.dist(kp(route_lines[q], 2), b))
                d = dimobj[r["dims"][j]]; allow = round((d.Value - Lg) * 1000, 2)
                o.MakeAdjustablePart(); ap = o.GetAdjustablePart()
                llv = o.OccurrenceDocument.Variables.Query("LL", 0, 2, False).Item(1)
                vn = "PIPE_%s_R%d_%d_%d" % (name[9:15].replace("-", ""), ri, k, si)
                var = g.Variables.Add(vn, "100"); var.Formula = "%s-%g" % (d.VariableTableName, allow)
                ap.SetAdjustables(1, [llv], [var])
                print("  run %d seg %d: line %d  %s = %s - %g mm  (%.0f mm)" % (k, si, j + 1, vn, d.VariableTableName, allow, Lg * 1000))
            made.append(p.Name)
        r["xpres_pipes"] = made
        print(r["sketch"], "-> XpresRoute pipes", made)
    try: g.UpdateAll()
    except Exception: pass
    json.dump(data, open(jf, "w"), indent=1); g.Save(); print("saved", os.path.basename(gp))

if __name__ == "__main__":
    run(sys.argv[1])
