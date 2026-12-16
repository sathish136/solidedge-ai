"""Runner 3D sketch (WTT-TEST-903, 08-12-2026: 8 lines, exact corners): frame group edited in place, vessel group
hidden while clicking, Dimetric view, 3D Line from each centre-portal corner (base and top, both posts) to the feed
and reject corners. Corner coordinates = the portal sketch corners (adapt XL, XR, ZB, ZT, PLANE_Y)."""
from gui_head import *

PRJ = "WTT-TEST-903"
XL, XR, ZB, ZT, PLANE_Y = -0.270, 0.850, -0.301, 1.212, 2.605
try:
    d.bring_front(); time.sleep(0.5); d.esc(2)
    f3 = app.ActiveDocument; log("doc", f3.Name, app.ActiveEnvironment)
    ga = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).Name.startswith(f"{PRJ}-01-00-00")][0]
    vgo = [ga.Occurrences.Item(i) for i in range(1, ga.Occurrences.Count + 1) if "01-01-00" in ga.Occurrences.Item(i).Name][0]
    vgo.Visible = False; time.sleep(1)
    app.ActiveWindow.View.ApplyNamedView("Dimetric"); app.ActiveWindow.View.Fit(); time.sleep(1.5)
    C = {}
    for x, xn in ((XL, "L"), (XR, "R")):
        for z, zn in ((ZB, "B"), (ZT, "T")):
            for y, yn in ((-PLANE_Y, "F"), (0.0, "C"), (PLANE_Y, "J")):
                C[(xn, zn, yn)] = d.model_to_screen([x, y, z])          # assembly environment: camera maths is valid
    press("3D Sketch"); time.sleep(2); log("env", app.ActiveEnvironment)
    for other in ("F", "J"):
        for xn in ("L", "R"):
            for zn in ("B", "T"):
                press("3D Line"); bar_away("3D Line"); time.sleep(0.4)
                for p_ in (C[(xn, zn, "C")], C[(xn, zn, other)]):
                    d.move(p_); time.sleep(0.8); d.click(p_); time.sleep(0.7)
                d.esc(2); time.sleep(0.6)
    press("Close 3D Sketch"); time.sleep(2.5)
    f3 = app.ActiveDocument
    sk = f3.Sketches3D.Item(f3.Sketches3D.Count)
    ends = [([round(v * 1000) for v in sk.Lines3D.Item(i).GetKeypointPosition(1)], [round(v * 1000) for v in sk.Lines3D.Item(i).GetKeypointPosition(2)]) for i in range(1, sk.Lines3D.Count + 1)]
    log("3D sketch", sk.Name, "lines", sk.Lines3D.Count, ends)
    vgo.Visible = True
    f3.Save(); log("RUNNERS DONE")
except Exception:
    traceback.print_exc()
    try: vgo.Visible = True
    except Exception: pass
