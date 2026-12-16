"""WTT-TEST-903 frame group: saddle planes + 3 portal sketches (geometric relations, 2 internal dims).
Run with the group assembly active; it opens the frame group in place (StartCommand 57872).
Vessel references (posts 270, top 282, rails 121) follow by GUI Distance Between (gui_portal_dims.py).
Lines are on the OUTER tube faces. Floor = post length (no AddDistanceBetweenObjects to a line keypoint: it took
the post top instead of the bottom on 08-12-2026 and pulled the base beam and bottom rail up)."""
import sys, time, math, traceback
sys.path.insert(0, r"C:\Users\Administrator\Documents\api\skid")
import pythoncom
from win32com.client import dynamic
import ro_skid_build06 as B
log = B.log
app = dynamic.Dispatch(pythoncom.GetActiveObject("SolidEdge.Application").QueryInterface(pythoncom.IID_IDispatch))
PRJ = "WTT-TEST-903"
PLANE_Y = 2.605                                        # SADDLE_X 2575 + half the 60 rail
XL, XR, ZT = -0.270, 0.850, 1.212                      # post outer faces, top beam outer face
ROWS = [0.930, 0.620, 0.310, 0.0]                      # row 1 (top) .. row 4 (bottom) vessel centres
RAILS = [z - 0.121 for z in ROWS]                      # rail top = saddle seat
ZB = RAILS[-1] - 0.180                                 # base beam line: rail 40 + gap 100 + half SQ80 40
ZF = ZB - 0.200                                        # floor: under the base beam 200 - 40 = 160 (>= 150)
try:
    ga = app.ActiveDocument
    if not ga.Name.startswith(f"{PRJ}-01-00-00"): raise RuntimeError("GA not active: " + ga.Name)
    fo = [ga.Occurrences.Item(i) for i in range(1, ga.Occurrences.Count + 1) if "01-04-00" in ga.Occurrences.Item(i).Name][0]
    ga.SelectSet.RemoveAll(); ga.SelectSet.Add(fo); app.StartCommand(57872); time.sleep(4)
    f = app.ActiveDocument; log("in place:", f.Name, "read-only", f.ReadOnly)
    P = f.AsmRefPlanes
    planes = {"CENTRE": (P.Item(3), 0.0)}
    for nm, sgn in (("FEED", -1), ("REJECT", 1)):
        pl = None
        for side in (1, 2):
            q = P.AddParallelByDistance(P.Item(3), PLANE_Y, side)
            if abs(list(q.GetRootPoint([0.0] * 3))[1] - sgn * PLANE_Y) < 1e-6:
                q.Name = f"{nm}_SADDLE_PLANE"; pl = q; break
            q.Delete()
        planes[nm] = (pl, sgn * PLANE_Y)
    for nm in ("CENTRE", "FEED", "REJECT"):
        pl, y = planes[nm]
        lay = f.Layouts.Add(pl, 1)[0]; lay.Name = f"PORTAL {nm}"; p = lay.Profile
        R, D = p.Relations2d, p.Dimensions
        o = [float(t) for t in p.Convert2DCoordinate(0.0, 0.0)]; a_ = [float(t) for t in p.Convert2DCoordinate(1.0, 0.0)]; b_ = [float(t) for t in p.Convert2DCoordinate(0.0, 1.0)]
        eu = [a_[k] - o[k] for k in range(3)]; ev = [b_[k] - o[k] for k in range(3)]
        uv = lambda x, z: (sum(([x, y, z][k] - o[k]) * eu[k] for k in range(3)), sum(([x, y, z][k] - o[k]) * ev[k] for k in range(3)))
        seg = lambda a, b: p.Lines2d.AddBy2Points(*uv(*a), *uv(*b))
        pL = seg((XL, ZF), (XL, ZT)); top = seg((XL, ZT), (XR, ZT)); pR = seg((XR, ZT), (XR, ZF)); base = seg((XR, ZB), (XL, ZB))
        rails = [seg((XL, z), (XR, z)) for z in RAILS]
        R.AddKeypoint(pL, 1, top, 0, True); R.AddKeypoint(top, 1, pR, 0, True)
        R.AddVertical(pL); R.AddVertical(pR); R.AddHorizontal(top)
        R.AddHorizontalAlign(pR, 1, pL, 0, True)                       # floor: both legs end level
        R.AddHorizontal(base); R.AddPointOn(base, 0, pR); R.AddPointOn(base, 1, pL)
        for r in rails:
            R.AddHorizontal(r); R.AddPointOn(r, 0, pL); R.AddPointOn(r, 1, pR)
        m = lambda x, z: p.Convert2DCoordinate(*uv(x, z))
        a = m(0.1, RAILS[-1]); b = m(0.1, ZB)
        d1 = D.AddDistanceBetweenObjects(rails[-1], a[0], a[1], a[2], False, base, b[0], b[1], b[2], False); d1.Constraint = True; d1.Value = 0.180
        d2 = D.AddLength(pL); d2.Constraint = True; d2.Value = ZT - ZF
        log(nm, "lines", p.Lines2d.Count, "relations", R.Count, "dims", [round(D.Item(i).Value * 1000, 1) for i in range(1, D.Count + 1)])
    f.Save(); log("PORTAL SKETCHES DONE")
except Exception:
    traceback.print_exc()
