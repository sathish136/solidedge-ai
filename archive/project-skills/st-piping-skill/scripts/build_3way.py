"""MAIN-3WAY: main run line L-201 (DN100) carrying a 3-way valve SUB-ASSEMBLY (flanged, mated), and the valve's
CENTRE (branch) port line L-202 as a SEPARATE line sub-assembly whose sketch start is an inter-part link to the
branch stub end. Test: move the valve (slide mate) -> L-202 must follow."""
import sys, os, time, json, traceback, math
sys.path.insert(0, r"C:\Users\Administrator\Documents\api")
import pythoncom, win32com.client as wc, win32con
from pipeapi import pump_route as pr, sketch_route as sr, ui_dimension as u, line_assembly as la, quick_route as q
from pipeapi import equipment_ports, valve_assembly as va
from pipeapi.ui_dimension import _busy_retry
LIB = q.LIB
D = sys.argv[1]
MAIN = os.path.join(D, "MAIN-3WAY.asm"); R = os.path.join(D, "ROUTES"); parts = os.path.join(D, "PARTS")
os.makedirs(R, exist_ok=True); os.makedirs(parts, exist_ok=True)
IDENT = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
MOC, SCH, NUM = "SS316L", "SCH-10", "SCH10"
log = lambda *a: print(*a, flush=True)
raw = wc.GetActiveObject("SolidEdge.Application"); raw.DisplayAlerts = False
app = u.Patient(raw)
if os.path.exists(MAIN):
    raise SystemExit(f"{MAIN} exists - never overwrite")
VALVE = LIB + r"\VALVES\PBV\3-WAY\ASME\FLANGED END\SS316\3WAY-PNEUMATIC_BV-DN100-ASME-SS316-FE.par"
AT = (1000.0, 0.0, 0.0)                          # valve centre on L-201 leg 1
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
    if L["start"] is None:   # start at the origin; "link" = open until linked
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



t0 = time.time()
try:
    od = equipment_ports.PIPE_OD_MM[100]
    va_path, info = va.build_flanged_valve(raw, VALVE, 100, od, parts, R,
                                           {"A": (0, -1.0), "B": (0, 1.0), "C": (2, 1.0)}, stub_ports=("A", "C"), log=log)
    log("ports:", json.dumps(info))
    L201 = dict(name="L-201", dn=100, start=None, pts=[(0, 0, 0), (2500, 0, 0), (2500, 1500, 0)])
    p201 = write_line(L201)
    d = raw.Documents.Open(p201)
    vo, slide = va.mount_on_planes(d, va_path, AT, 0, log=log)
    d.Save(); d.Close(False)
    c = info["C"]["stub_end_mm"]
    start = (c[0] + AT[0], c[1] + AT[1], c[2] + AT[2])
    L202 = dict(name="L-202", dn=100, start="link", pts=[start, (start[0], start[1], start[2] + 600),
                                                        (start[0], start[1] + 800, start[2] + 600)])
    p202 = write_line(L202)
    m = raw.Documents.Add("SolidEdge.AssemblyDocument", sr.ASM_TEMPLATE); m.SaveAs(MAIN)
    o201 = m.Occurrences.AddWithMatrix(p201, IDENT); o202 = m.Occurrences.AddWithMatrix(p202, IDENT)
    m.UpdateAll(); m.Save()
    ok = link_start(m, o202, start, (0, 0, 1), od, "L-202", "3-way valve branch stub end")
    log("linked:", ok)
    d202 = o202.OccurrenceDocument; sk202 = d202.Sketches3D.Item(1)
    sr.set_cut_lengths(d202.Pipes.Item(1), d202); m.UpdateAll()
    def state(tag):
        p, _ = sr.sketch_chain(sk202)
        vocc = next(o201.OccurrenceDocument.Occurrences.Item(i) for i in range(1, o201.OccurrenceDocument.Occurrences.Count + 1)
                    if o201.OccurrenceDocument.Occurrences.Item(i).Name.startswith("VA-"))
        rows = sr.analyse(d202)
        log(tag, "| valve", [round(v) for v in pr._pose(vocc)[1]], "| L-202 start", [round(v * 1000, 1) for v in p[0]],
            "| linked", sorted(la.linked_ends(sk202)), "| L-202 bodies", [[s_["body_mm"] for s_ in r["segments"]] for r in rows],
            all(s_["ok"] for r in rows for s_ in r["segments"]))
    state("built      ")
    d201 = o201.OccurrenceDocument
    vocc = next(d201.Occurrences.Item(i) for i in range(1, d201.Occurrences.Count + 1) if d201.Occurrences.Item(i).Name.startswith("VA-"))
    sl = next(vocc.Relations3d.Item(r) for r in range(1, vocc.Relations3d.Count + 1)
              if vocc.Relations3d.Item(r).Type == -2058948880 and abs(abs(vocc.Relations3d.Item(r).Offset) - 1.0) < 1e-6)
    o0 = sl.Offset
    sl.Offset = o0 * 1.4; d201.UpdateAll(); m.UpdateAll(); m.UpdateAll()
    state("valve 1400 ")
    sl.Offset = o0 * 0.6; d201.UpdateAll(); m.UpdateAll(); m.UpdateAll()
    state("valve  600 ")
    sl.Offset = o0; d201.UpdateAll(); m.UpdateAll(); m.UpdateAll()
    state("back 1000  ")
    m.Save()
    log(f"OK: {MAIN} in {round(time.time() - t0)} s")
except Exception:
    traceback.print_exc()
