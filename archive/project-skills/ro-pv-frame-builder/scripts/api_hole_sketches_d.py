"""Rail bolt-hole sketches, one per vessel row (WTT-TEST-903): frame group edited in place. Plane = Top-parallel at
the row's rail top; 18 circles (3 vessels x 3 saddles x 2 bolts) at the bolt positions; Equal to the first, d10 on the
first; each left hole HorizontalAlign + 229 (bolt pitch) to its right hole. The right holes still need ONE GUI
Connect each to their own vessel's bolt centre (Relate -> Connect; designer step until automated), then one cut per
row with a finite depth through that row's rails only."""
import sys, time, traceback
sys.path.insert(0, r"C:\Users\Administrator\Documents\api\skid")
import pythoncom
from win32com.client import dynamic
import ro_skid_build06 as B
log = B.log
app = dynamic.Dispatch(pythoncom.GetActiveObject("SolidEdge.Application").QueryInterface(pythoncom.IID_IDispatch))
ROWS = [0.930, 0.620, 0.310, 0.0]          # vessel centres row 1 (top) .. row 4
XC = [0.0, 0.29, 0.58]                     # column vessel centres
YS = [-2.575, 0.0, 2.575]                  # SADDLE_X stations
BOLT = 0.1145                              # bolt offset from the vessel axis
try:
    f = app.ActiveDocument; P = f.AsmRefPlanes
    for k, zc in enumerate(ROWS, start=1):
        zr = zc - 0.121
        pl = None
        for side in (1, 2):
            q = P.AddParallelByDistance(P.Item(1), abs(zr), side)
            if abs(list(q.GetRootPoint([0.0] * 3))[2] - zr) < 1e-6: pl = q; break
            q.Delete()
        try: pl.Name = f"ROW {k} RAIL TOP"
        except Exception: pass
        pl.Visible = False
        lay = f.Layouts.Add(pl, 1)[0]; lay.Name = f"PV BOLT HOLES ROW {k}"; p = lay.Profile
        R, D = p.Relations2d, p.Dimensions
        o = [float(t) for t in p.Convert2DCoordinate(0.0, 0.0)]; a_ = [float(t) for t in p.Convert2DCoordinate(1.0, 0.0)]; b_ = [float(t) for t in p.Convert2DCoordinate(0.0, 1.0)]
        eu = [a_[i] - o[i] for i in range(3)]; ev = [b_[i] - o[i] for i in range(3)]
        uv = lambda x, y: (sum(([x, y, zr][i] - o[i]) * eu[i] for i in range(3)), sum(([x, y, zr][i] - o[i]) * ev[i] for i in range(3)))
        C = p.Circles2d; first = None; pairs = []
        for ys in YS:
            for xc in XC:
                cR = C.AddByCenterRadius(*uv(xc + BOLT, ys), 0.005)        # right hole (gets the GUI Connect)
                cL = C.AddByCenterRadius(*uv(xc - BOLT, ys), 0.005)        # left hole (follows the right one)
                pairs.append((cL, cR, xc, ys))
                for c in (cR, cL):
                    if first is None:
                        first = c; dd = D.AddCircularDiameter(c); dd.Constraint = True; dd.Value = 0.010
                    else: R.AddEqual(first, c)
        for cL, cR, xc, ys in pairs:
            R.AddHorizontalAlign(cL, 0, cR, 0, True)
            m1 = p.Convert2DCoordinate(*uv(xc - BOLT, ys)); m2 = p.Convert2DCoordinate(*uv(xc + BOLT, ys))
            dm = D.AddDistanceBetweenObjects(cL, m1[0], m1[1], m1[2], True, cR, m2[0], m2[1], m2[2], True); dm.Constraint = True; dm.Value = 2 * BOLT
        log(lay.Name, "rail top", round(zr * 1000), "circles", C.Count, "relations", R.Count, "dims", D.Count)
    f.Save(); log("HOLE SKETCHES DONE - right holes need a GUI Connect to their bolts")
except Exception:
    traceback.print_exc()
