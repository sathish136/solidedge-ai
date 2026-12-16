import sys, os, time, json, traceback
sys.path.insert(0, r"C:\Users\Administrator\Documents\api")
import pythoncom, win32com.client as wc, win32con
from pipeapi import pump_route as pr, sketch_route as sr, ui_dimension as u, line_assembly as la
log = lambda *a: print(*a, flush=True)
raw = wc.GetActiveObject("SolidEdge.Application"); app = u.Patient(raw)
m = next(raw.Documents.Item(i) for i in range(1, raw.Documents.Count + 1) if raw.Documents.Item(i).Name == "MAIN-3WAY.asm")
TARGET = [1000.0, 0.0, 252.9875]; OD = 114.3
o201 = next(m.Occurrences.Item(i) for i in range(1, m.Occurrences.Count + 1) if m.Occurrences.Item(i).Name.startswith("L-201"))
o202 = next(m.Occurrences.Item(i) for i in range(1, m.Occurrences.Count + 1) if m.Occurrences.Item(i).Name.startswith("L-202"))

def subs(o):
    return [o.SubOccurrences.Item(i) for i in range(1, o.SubOccurrences.Count + 1)]

def external_connects(sk):
    out = []
    R = sk.Sketch3DRelations
    for i in range(1, R.Count + 1):
        rel = R.Item(i)
        if rel.Type != 0:
            continue
        objs = []
        def walk(v):
            if isinstance(v, (list, tuple)):
                for x in v: walk(x)
            elif v is not None and not isinstance(v, int):
                try: objs.append(wc.Dispatch(v))
                except Exception: pass
        try: walk(rel.ParentGeoms())
        except pythoncom.com_error: continue
        types = []
        for o in objs:
            try: types.append(o.Type)
            except pythoncom.com_error: types.append(None)
        if len(objs) == 2 and types.count(la._T_LINE3D) == 1:
            out.append(rel)
    return out

hidden = []
try:
    # hide everything of L-201 except the branch (port C) stub end: the run pipe, valve, gaskets, flanges, bolt sets
    for s in subs(o201):
        nm = s.Name.upper()
        if nm.startswith("VA-"):
            for t in subs(s):
                keep = t.Name.upper().startswith("STUBEND") and abs(pr._world(t, [0, 0, 0])[2] - 0) > 50 if False else False
                hidden.append(t)
        else:
            hidden.append(s)
    # keep the stub end whose origin is high (port C, z > 150 mm)
    keep = []
    for t in list(hidden):
        if t.Name.upper().startswith("STUBEND"):
            try:
                z = list(t.GetMatrix())[14] * 1000
            except Exception:
                z = 0
            if z > 150:
                keep.append(t)
    hidden = [t for t in hidden if t not in keep]
    log("keep visible:", [t.Name for t in keep], "hide", len(hidden))
    for t in hidden:
        try: t.Visible = False
        except Exception as e: log("hide failed", t.Name, str(e)[:40])
    # edit L-202 in place, delete the wrong external connect, re-pick the stub-end pipe-end centre
    u._busy_retry(m.Activate); u._front(app)
    m.SelectSet.RemoveAll(); m.SelectSet.Add(o202)
    raw.StartCommand(la.CMD_EDIT_IN_PLACE)
    if not u._wait(app, lambda: raw.ActiveDocument.Name == "L-202.asm", 15): raise RuntimeError("no edit in place")
    line = raw.ActiveDocument; sk = line.Sketches3D.Item(1)
    line.SelectSet.RemoveAll(); line.SelectSet.Add(sk.Sketch3DFeature)
    raw.StartCommand(u.CMD_EDIT_DEFINITION)
    if not u._wait(app, lambda: raw.ActiveEnvironment == "Sketch3d", 15): raise RuntimeError("no sketch")
    bad = external_connects(sk); log("external connects:", len(bad))
    for r in bad: r.Delete()
    u._busy_retry(line.UpdateAll)
    own = subs(o202)
    for p in own: u._busy_retry(setattr, p, "Visible", False)
    centre = [v / 1000 for v in TARGET]; radius = OD / 2000
    on_edge = [centre[0] + radius, centre[1], centre[2]]
    ok = False
    for attempt in range(4):
        pts, _ = sr.sketch_chain(sk)
        u._zoom_to_route(app, [pts[0], tuple(centre), pts[1]])
        end_scr = u._model_to_screen(app, pts[0]); in_scr = u._model_to_screen(app, pts[1])
        dd = ((in_scr[0] - end_scr[0]) ** 2 + (in_scr[1] - end_scr[1]) ** 2) ** 0.5 or 1.0
        raw.StartCommand(la.CMD_CONNECT_3D); time.sleep(0.8)
        got = False
        for px in (5, 8, 10, 12):
            nr = (end_scr[0] + (in_scr[0] - end_scr[0]) * px / dd, end_scr[1] + (in_scr[1] - end_scr[1]) * px / dd)
            u._move(nr); time.sleep(0.4); u._click(nr); time.sleep(0.5)
            st = u._status(app).lower()
            if "element" in st or "keypoint" in st:
                got = True; break
        if got:
            u._move(u._model_to_screen(app, on_edge)); time.sleep(0.8)
            u._move(u._model_to_screen(app, centre)); time.sleep(0.6)
            u._click(u._model_to_screen(app, centre))
        time.sleep(1.0); u._key(win32con.VK_ESCAPE); u._busy_retry(line.UpdateAll)
        p0 = [round(v * 1000, 1) for v in sr.sketch_chain(sk)[0][0]]
        good = "from" in la.linked_ends(sk) and max(abs(p0[k] - TARGET[k]) for k in range(3)) < 0.5
        log(f"attempt {attempt + 1}: start {p0}, linked {sorted(la.linked_ends(sk))}, on target {good}")
        if good:
            ok = True; break
        for r in external_connects(sk): r.Delete()
        u._busy_retry(line.UpdateAll)
        u._debug_shot(raw, f"relink_3way_{attempt + 1}")
    for p in own: u._busy_retry(setattr, p, "Visible", True)
    raw.StartCommand(u.CMD_CLOSE_SKETCH3D); u._wait(app, lambda: raw.ActiveEnvironment != "Sketch3d", 10)
    raw.StartCommand(la.CMD_CLOSE_AND_RETURN); u._wait(app, lambda: raw.ActiveDocument.Name == m.Name, 15)
    log("relinked:", ok)
finally:
    for t in hidden:
        try: t.Visible = True
        except Exception: pass
u._busy_retry(m.UpdateAll)
d202 = o202.OccurrenceDocument
sr.set_cut_lengths(d202.Pipes.Item(1), d202); m.UpdateAll()
d201 = o201.OccurrenceDocument
vocc = next(d201.Occurrences.Item(i) for i in range(1, d201.Occurrences.Count + 1) if d201.Occurrences.Item(i).Name.startswith("VA-"))
sl = next(vocc.Relations3d.Item(r) for r in range(1, vocc.Relations3d.Count + 1)
          if vocc.Relations3d.Item(r).Type == -2058948880 and abs(abs(vocc.Relations3d.Item(r).Offset) - 1.0) < 1e-6)
sk202 = d202.Sketches3D.Item(1)
def state(tag):
    p, _ = sr.sketch_chain(sk202); rows = sr.analyse(d202)
    log(tag, "| valve", [round(v) for v in pr._pose(vocc)[1]], "| L-202 start", [round(v * 1000, 1) for v in p[0]],
        "| bodies", [[s_["body_mm"] for s_ in r["segments"]] for r in rows], all(s_["ok"] for r in rows for s_ in r["segments"]))
o0 = sl.Offset
state("now        ")
for f, tag in ((1.4, "valve 1400 "), (0.6, "valve  600 "), (1.0, "back 1000  ")):
    sl.Offset = o0 * f; d201.UpdateAll(); m.UpdateAll(); m.UpdateAll(); state(tag)
m.Save(); log("saved")
