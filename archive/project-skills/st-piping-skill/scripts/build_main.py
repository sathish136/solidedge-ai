"""MAIN piping assembly with 3 line SUB-ASSEMBLIES whose sketches are LINKED to each other (user 04-12-2026):
L-101 starts at the main origin; L-102 start = inter-part link to L-101's end; L-103 start = link to L-102's end.
Every leg: Parallel to a base axis + driving Smart Dimension (screen) -> fully constrained (black with colours ON).
Link = in-place Connect pick (line start, then the end circle centre of the upstream line's last pipe)."""
import sys, os, time, json, traceback, math
sys.path.insert(0, r"C:\Users\Administrator\Documents\api")
import pythoncom, win32com.client as wc, win32con
from pipeapi import pump_route as pr, sketch_route as sr, ui_dimension as u, line_assembly as la, quick_route as q
from pipeapi import equipment_ports
from pipeapi.ui_dimension import _busy_retry

LIB = q.LIB
D = sys.argv[1]
MAIN = os.path.join(D, "MAIN-PIPING.asm"); R = os.path.join(D, "ROUTES"); parts = os.path.join(D, "PARTS")
os.makedirs(R, exist_ok=True); os.makedirs(parts, exist_ok=True)
IDENT = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
MOC, SCH, NUM = "SS316L", "SCH-10", "SCH10"
LINES = [dict(name="L-101", dn=150, start=None, pts=[(0, 0, 0), (1500, 0, 0), (1500, 1000, 0)]),
         dict(name="L-102", dn=150, start="L-101", pts=[(1500, 1000, 0), (1500, 1800, 0), (1500, 1800, 1200)]),
         dict(name="L-103", dn=150, start="L-102", pts=[(1500, 1800, 1200), (1500, 1800, 2000), (2500, 1800, 2000)])]
log = lambda *a: print(*a, flush=True)
raw = wc.GetActiveObject("SolidEdge.Application"); raw.DisplayAlerts = False
app = u.Patient(raw)
if os.path.exists(MAIN):
    raise SystemExit(f"{MAIN} exists - never overwrite")


def pipe_file(dn): return os.path.join(LIB, MOC, SCH, "PIPE", f"PIPE_ASME_{MOC}_{NUM}_DN{dn}.par")
def elbow_file(dn): return os.path.join(LIB, MOC, SCH, "ELBOW", "SHORT RADIUS", f"ELBOW_ASME_{MOC}_SR_{SCH}_DN{dn}.par")


def write_line(L):
    path = os.path.join(R, L["name"] + ".asm")
    d = raw.Documents.Add("SolidEdge.AssemblyDocument", sr.ASM_TEMPLATE); d.SaveAs(path)
    pts = L["pts"]; ptsm = [tuple(v / 1000 for v in p) for p in pts]
    sk = d.Sketches3D.Add()
    lines = [sk.Lines3D.Add(*ptsm[i], *ptsm[i + 1]) for i in range(len(pts) - 1)]
    rel = sk.Sketch3DRelations
    for i in range(len(lines) - 1):
        rel.AddConnect(lines[i + 1], 1, lines[i], 2)
    cs = d.CoordinateSystems.Item(1)
    for p_, q_, ln in zip(pts, pts[1:], lines):
        rel.AddParallel(ln, cs.Axis(sr._axis(p_, q_) + 1))
    if L["start"] is None:
        rel.AddConnect(lines[0], 1, cs.Axis(1).StartVertex, 6)          # L-101: main origin (line placed at identity)
    sk.Name = L["name"]
    cache = {d.AsmRefPlanes.Item(i).Name: d.AsmRefPlanes.Item(i) for i in range(1, 4)}
    for j in range(len(lines)):
        sk.Dimensions.Plane = sr._plane_through(d, cache, ptsm[j], ptsm[j + 1])
        dm = sk.Dimensions.AddLength(lines[j]); dm.Constraint = False
        try: dm.HidePMI = True
        except pythoncom.com_error: pass
    d.UpdateAll()
    od = equipment_ports.PIPE_OD_MM[L["dn"]]
    adj = _busy_retry(sr.prepare_pipe, raw, pipe_file(L["dn"]), parts, seconds=60)
    elb = sr.local_fitting(elbow_file(L["dn"]), parts)
    pp = _busy_retry(d.Pipes.Add, od / 1000.0, len(lines), lines, False, 0.0, adj, elb, "", "", "", seconds=60)
    d.UpdateAll()
    try: pp.Name = L["name"] + f"-DN{L['dn']}"
    except pythoncom.com_error: pass
    _busy_retry(sr.set_cut_lengths, pp, d, seconds=90); d.UpdateAll()
    u.add_driving_dimensions(d, L["name"], log=log, legs=list(range(len(lines))))
    cuts = _busy_retry(sr.set_cut_lengths, d.Pipes.Item(1), d, seconds=90)
    _busy_retry(d.UpdateAll, seconds=60)
    log(f"{L['name']}: DN{L['dn']} SR, legs {[sr._mm(l.Length) for l in sr.sketch_chain(sk)[1]]}, cut {cuts}, "
        f"driving dims {[(j + 1, round(dm.Value * 1000)) for dm, j in sr.dimension_pairs(sk, sr.sketch_chain(sk)[1]) if dm.Constraint]}")
    d.Save(); d.Close(False)
    return path


def link_start(top, lo, target_pt_mm, axis_w, od, name, up_name):
    """In place: Connect line `lo` start to the end circle centre of the upstream line's last pipe."""
    u._busy_retry(top.Activate); u._front(app)
    top.SelectSet.RemoveAll(); top.SelectSet.Add(lo)
    raw.StartCommand(la.CMD_EDIT_IN_PLACE)
    if not u._wait(app, lambda: raw.ActiveDocument.Name == name + ".asm", 15):
        raise RuntimeError(f"{name}: could not edit in place")
    line = raw.ActiveDocument; sk = line.Sketches3D.Item(1)
    line.SelectSet.RemoveAll(); line.SelectSet.Add(sk.Sketch3DFeature)
    raw.StartCommand(u.CMD_EDIT_DEFINITION)
    if not u._wait(app, lambda: raw.ActiveEnvironment == "Sketch3d", 15):
        raise RuntimeError(f"{name}: could not open the 3D sketch")
    own = [lo.SubOccurrences.Item(i) for i in range(1, lo.SubOccurrences.Count + 1)]
    for p in own: u._busy_retry(setattr, p, "Visible", False)
    try:
        centre = [v / 1000.0 for v in target_pt_mm]; radius = od / 2000.0
        perp = [1.0, 0.0, 0.0] if abs(axis_w[0]) < 0.5 else [0.0, 1.0, 0.0]
        on_edge = [centre[k] + perp[k] * radius for k in range(3)]
        pts, _ = sr.sketch_chain(sk)
        u._zoom_to_route(app, [pts[0], pts[1]])
        ok = False
        for attempt in range(4):
            end_scr = u._model_to_screen(app, pts[0]); in_scr = u._model_to_screen(app, pts[1])
            dd = ((in_scr[0] - end_scr[0]) ** 2 + (in_scr[1] - end_scr[1]) ** 2) ** 0.5 or 1.0
            raw.StartCommand(la.CMD_CONNECT_3D); time.sleep(0.8)
            got = False
            for px in (5, 8, 10, 12):
                nr = (end_scr[0] + (in_scr[0] - end_scr[0]) * px / dd, end_scr[1] + (in_scr[1] - end_scr[1]) * px / dd)
                u._move(nr); time.sleep(0.4); u._click(nr); time.sleep(0.5)
                if "element" in u._status(app).lower() or "keypoint" in u._status(app).lower():
                    got = True; break
            if got:
                u._move(u._model_to_screen(app, on_edge)); time.sleep(0.8)
                u._move(u._model_to_screen(app, centre)); time.sleep(0.6)
                u._click(u._model_to_screen(app, centre))
            time.sleep(1.0); u._key(win32con.VK_ESCAPE); u._busy_retry(line.UpdateAll)
            if "from" in la.linked_ends(sk):
                ok = True; log(f"{name}: start linked to {up_name} end (attempt {attempt + 1})"); break
            u._debug_shot(raw, f"link_{name}_{attempt + 1}")
            log(f"{name}: link attempt {attempt + 1} not taken (line {'picked' if got else 'not picked'})")
    finally:
        for p in own: u._busy_retry(setattr, p, "Visible", True)
    raw.StartCommand(u.CMD_CLOSE_SKETCH3D); u._wait(app, lambda: raw.ActiveEnvironment != "Sketch3d", 10)
    raw.StartCommand(la.CMD_CLOSE_AND_RETURN)
    if not u._wait(app, lambda: raw.ActiveDocument.Name == top.Name, 15):
        raise RuntimeError(f"{name}: could not return to {top.Name}")
    u._busy_retry(top.UpdateAll)
    lo.OccurrenceDocument.Save()
    return ok


def ends(top):
    out = {}
    for i in range(1, top.Occurrences.Count + 1):
        o = top.Occurrences.Item(i); s = o.OccurrenceDocument.Sketches3D.Item(1)
        p, _ = sr.sketch_chain(s)
        out[o.Name.split(".")[0]] = ([round(v * 1000, 1) for v in p[0]], [round(v * 1000, 1) for v in p[-1]],
                                     sorted(la.linked_ends(s)))
    return out


t0 = time.time()
try:
    paths = [write_line(L) for L in LINES]
    m = raw.Documents.Add("SolidEdge.AssemblyDocument", sr.ASM_TEMPLATE); m.SaveAs(MAIN)
    occ = {}
    for L, p in zip(LINES, paths):
        occ[L["name"]] = m.Occurrences.AddWithMatrix(p, IDENT)
    m.UpdateAll(); m.Save()
    log("main assembly with", m.Occurrences.Count, "line sub-assemblies")
    for L in LINES[1:]:
        up = next(x for x in LINES if x["name"] == L["start"])
        a_ = up["pts"][-1]; b_ = up["pts"][-2]
        axis = [round((a_[k] - b_[k]) / math.dist(a_, b_)) for k in range(3)]
        link_start(m, occ[L["name"]], up["pts"][-1], axis, equipment_ports.PIPE_OD_MM[up["dn"]], L["name"], up["name"])
    m.Save()
    log("ENDS:", json.dumps(ends(m)))
    # follow test: L-101 leg 1 1500 -> 1800 (edit in its line document), update main
    l101 = occ["L-101"].OccurrenceDocument; sk = l101.Sketches3D.Item(1)
    dims = {j: dm for dm, j in sr.dimension_pairs(sk, sr.sketch_chain(sk)[1]) if dm.Constraint}
    dims[0].Value = 1.8; l101.UpdateAll(); m.UpdateAll(); m.UpdateAll()
    log("L-101 leg1=1800:", json.dumps(ends(m)))
    dims[0].Value = 1.5; l101.UpdateAll(); m.UpdateAll(); m.UpdateAll()
    log("reverted:", json.dumps(ends(m)))
    for i in range(1, m.Occurrences.Count + 1):
        m.Occurrences.Item(i).OccurrenceDocument.Save()
    m.Save()
    log(f"OK: {MAIN} in {round(time.time() - t0)} s")
except Exception:
    traceback.print_exc()
