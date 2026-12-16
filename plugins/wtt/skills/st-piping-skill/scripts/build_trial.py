
"""Trial: ONE line, SS316L SCH-10 DN150 -> reducer DN150xDN100 -> DN100 with an inline PBFV DN100 (WTT library).
One 3D sketch split by the reducer gap line, start linked to the assembly origin, end open. Built in the user's
visible Solid Edge 2026 (GetActiveObject, never quit)."""
import sys, os, math, json, time, traceback
sys.path.insert(0, r"C:\Users\Administrator\Documents\api")
import pythoncom, win32com.client as wc
from pipeapi import pump_route as pr, sketch_route as sr, inline_valve as iv, inline_flanges as ifl, quick_route as q
from pipeapi import equipment_ports
from pipeapi.ui_dimension import _busy_retry

LIB = q.LIB
P = sys.argv[1]
D = os.path.dirname(P); parts = os.path.join(D, "PARTS"); os.makedirs(parts, exist_ok=True)
LINE = "L-TRIAL"
MOC, SCH, NUM = "SS316L", "SCH-10", "SCH10"
def pipe(dn): return os.path.join(LIB, MOC, SCH, "PIPE", f"PIPE_ASME_{MOC}_{NUM}_DN{dn}.par")
RADIUS = os.environ.get("TRIAL_ELBOW", "SR")      # user 04-12-2026: short radius elbows only
def elbow(dn): return os.path.join(LIB, MOC, SCH, "ELBOW", "SHORT RADIUS" if RADIUS == "SR" else "LONG RADIUS",
                                   f"ELBOW_ASME_{MOC}_{RADIUS}_{SCH}_DN{dn}.par")
DRIVING = os.environ.get("TRIAL_DRIVING", "1") == "1"   # fully constrained: driving dim on every leg (screen)
RED = os.path.join(LIB, MOC, SCH, "REDUCER", "REDUCER_ASME_SS316L_SCH10_DN150XDN100.par")
log = lambda *a: print(*a, flush=True)
t0 = time.time()
if os.path.exists(P):
    raise SystemExit(f"{P} exists - never overwrite")
app = wc.GetActiveObject("SolidEdge.Application")
app.DisplayAlerts = False
a = app.Documents.Add("SolidEdge.AssemblyDocument", sr.ASM_TEMPLATE)
a.SaveAs(P)
od_a, od_b = equipment_ports.PIPE_OD_MM[150], equipment_ports.PIPE_OD_MM[100]
rfile = sr.local_fitting(RED, parts)
ports, H = pr.reducer_ports(app, rfile)
Ra, Rb = pr.elbow_takeoff_mm(app, elbow(150)), pr.elbow_takeoff_mm(app, elbow(100))
log(f"{RADIUS} elbows; OD {od_a}/{od_b} mm, reducer length {H} mm, take-off DN150 {Ra} / DN100 {Rb} mm, ports {ports}")
# route (mm): DN150 X1500 -> Y900 | reducer (+Y) | DN100 Y1400 (PBFV) -> Z+1000 open end
y1 = 900.0
A = [(0, 0, 0), (1500, 0, 0), (1500, y1, 0)]
B = [(1500, y1 + H, 0), (1500, y1 + H + 1400, 0), (1500, y1 + H + 1400, 1000)]
pts = A + B
gap = len(A) - 1                                   # line index of the gap (0-based)
# ---- 1. one sketch split by the reducer gap line
sk = a.Sketches3D.Add()
lines = [sk.Lines3D.Add(*[v / 1000 for v in pts[i]], *[v / 1000 for v in pts[i + 1]]) for i in range(len(pts) - 1)]
rel = sk.Sketch3DRelations
for i in range(len(lines) - 1):
    rel.AddConnect(lines[i + 1], 1, lines[i], 2)
cs = a.CoordinateSystems.Item(1)
for p_, q_, ln in zip(pts, pts[1:], lines):
    rel.AddParallel(ln, cs.Axis(sr._axis(p_, q_) + 1))
rel.AddConnect(lines[0], 1, cs.Axis(1).StartVertex, 6)          # START = assembly origin (linked), END open
try: sk.Name = LINE
except pythoncom.com_error: pass
cache = {a.AsmRefPlanes.Item(i).Name: a.AsmRefPlanes.Item(i) for i in range(1, 4)}
ptsm = [tuple(v / 1000 for v in p) for p in pts]
for j in range(len(lines)):                        # hidden driven dims feed the pipe lengths (no screen work)
    sk.Dimensions.Plane = sr._plane_through(a, cache, ptsm[j], ptsm[j + 1])
    dm = sk.Dimensions.AddLength(lines[j]); dm.Constraint = False
    try: dm.HidePMI = True
    except pythoncom.com_error: pass
a.UpdateAll()
# ---- 2. two native pipes on the two chains
secs = [dict(name=f"{LINE}-DN150", od=od_a, pipe=pipe(150), elbow=elbow(150), chain=range(0, gap)),
        dict(name=f"{LINE}-DN100", od=od_b, pipe=pipe(100), elbow=elbow(100), chain=range(gap + 1, len(lines)))]
for s in secs:
    sub = [lines[j] for j in s["chain"]]
    adj = _busy_retry(sr.prepare_pipe, app, s["pipe"], parts, seconds=60)
    elb = sr.local_fitting(s["elbow"], parts)
    pp = _busy_retry(a.Pipes.Add, s["od"] / 1000.0, len(sub), sub, False, 0.0, adj, elb, "", "", "", seconds=60)
    a.UpdateAll()
    try: pp.Name = s["name"]
    except pythoncom.com_error: pass
    cuts = _busy_retry(sr.set_cut_lengths, pp, a, seconds=90)
    a.UpdateAll()
    log(f"{s['name']}: legs {[sr._mm(l.Length) for l in sub]} mm, cut {cuts} mm")
# ---- 2b. FULLY CONSTRAINED: start on origin + every leg parallel to an axis + a DRIVING dim on every leg
#          (open end -> no free leg). Screen method, then pipe LL re-linked to the new driving dims.
if DRIVING:
    from pipeapi import ui_dimension
    rep = ui_dimension.add_driving_dimensions(a, LINE, log=log, legs=list(range(len(lines))))
    log(f"driving dims: {rep}")
    _, lines = sr.sketch_chain(a.Sketches3D.Item(1))
    for i in range(1, a.Pipes.Count + 1):
        cuts = _busy_retry(sr.set_cut_lengths, a.Pipes.Item(i), a, seconds=90)
        log(f"{a.Pipes.Item(i).Name}: LL re-linked to the driving dims, cut {cuts} mm")
    _busy_retry(a.UpdateAll, seconds=60)
    sk = a.Sketches3D.Item(1)
    for dm, j in sr.dimension_pairs(sk, lines):
        log(f"leg {j + 1}: {dm.DisplayName} = {round(dm.Value * 1000, 1)} mm, driving={bool(dm.Constraint)}")
# ---- 3. reducer on the gap, 3 planar relationships to the base planes, offsets follow the DN150 dims
a_end = next(k for k, p_ in ports.items() if abs(p_["od"] - od_a) <= 0.6)
b_end = next(k for k, p_ in ports.items() if abs(p_["od"] - od_b) <= 0.6)
pa = ports[a_end]
k_ax = next(i for i in range(3) if pa["axis"][i] != 0)
assert k_ax == 0, "reducer axis not local X"
d = (0.0, 1.0, 0.0)
ex = tuple(-pa["axis"][0] * v for v in d)
m0 = pr._frame_matrix(ex, (0, 0, 0))
rot = [sum(pa["point"][i] * m0[4 * i + k] for i in range(3)) for k in range(3)]
p1 = pts[gap]
origin = tuple(p1[k] - rot[k] for k in range(3))
ro = a.Occurrences.AddWithMatrix(rfile, pr._frame_matrix(ex, origin))
a.UpdateAll()
for end_name, want in ((a_end, pts[gap]), (b_end, pts[gap + 1])):
    got = pr._world(ro, ports[end_name]["point"])
    log(f"reducer {end_name} end at {[round(v, 1) for v in got]} (want {list(want)})")
rrels = iv.relate(a, ro, None, log)
pr.link_fitting_to_dimensions(a, LINE, gap, ro, log)
# ---- 4. PBFV DN100 on the first DN100 leg, held to the reducer, with stub ends + LJ flanges + bolts
t = q.ITEMS["pbfv"]
f = sr.local_fitting(t["file"].format(dn=100), parts)
leg = gap + 2
vo, vrels = iv.mount(a, LINE, leg, f, at_mm=700, ref_name=ro.Name, axis=t["axis"], up_axis=t["up"], log=log)
k = "xyz".index(t["axis"])
from pipeapi import flange_set as fs
g = fs.geometry(app, f)
seat = sorted({round(c[k], 1) for dd, c in g["circles"]
               if all(abs(c[i]) < 0.5 for i in range(3) if i != k) and dd > 0.9 * od_b})
fa = [0.0] * 3; fb = [0.0] * 3; na = [0.0] * 3; nb = [0.0] * 3
fa[k], fb[k], na[k], nb[k] = seat[0], seat[-1], -1.0, 1.0
ifl.connect(a, vo, [(fa, na), (fb, nb)], 100, t["std"], parts, wafer=True, item_flange_thk=0.0, log=log)
# ---- 5. check + save, stays open in the user's Solid Edge
rows = sr.analyse(a)
ok = all(s["ok"] for row in rows for s in row["segments"]) and all(e.get("ok") for row in rows for e in row["elbows"])
log(json.dumps(rows, default=str)[:3000])
grounded = []
for i in range(1, a.Occurrences.Count + 1):
    o = a.Occurrences.Item(i)
    for r_ in range(1, o.Relations3d.Count + 1):
        try:
            if o.Relations3d.Item(r_).Type == 1959028688: grounded.append(o.Name)
        except Exception: pass
log(f"occurrences {a.Occurrences.Count}, pipes {a.Pipes.Count}, grounded {grounded}")
a.Save()
try:
    app.ActiveWindow.View.Fit()
except Exception: pass
log(f"{'OK' if ok else 'PROBLEM'}: {P} built in {round(time.time() - t0)} s")
