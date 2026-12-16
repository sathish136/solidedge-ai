"""GUI Distance Between from each portal sketch line to the vessels (WTT-TEST-903, 08-12-2026: all 21 done).
Frame group edited in place, portal sketches from api_portals_d.py. Per portal: hide the other portal profiles,
PathFinder right-click -> Edit Profile, calibrate the screen INSIDE the sketch from a screenshot (blue sketch lines
-> post columns / horizontal rows matched to the API line positions), then per line: Distance Between, click the
line, click the vessel bell rim (circle point at an angle), place the text (outside the x-range -> vertical,
outside the z-range -> horizontal). A new dimension is identified by Name, kept only if it relates the target line +
a vessel Reference and its value = the current distance; then Constraint = True, Value = target. Two rounds (a line
covered by a dimension in round 1 is often free in round 2). Close Sketch -> Finish. Adapt VES / JOBS per layout."""
from gui_head import *
import numpy as np

VES = {"A4": (0.0, 0.0, 0.1415), "C4": (0.58, 0.0, 0.1325), "A1": (0.0, 0.93, 0.1415),
       "C1": (0.58, 0.93, 0.1325), "C2": (0.58, 0.62, 0.1325), "C3": (0.58, 0.31, 0.1325)}   # x, z, bell radius
VREF = -768828720                                                                           # peer Reference type


def circ(v, deg):
    x, z, r = VES[v]; return (x + r * math.cos(math.radians(deg)), z + r * math.sin(math.radians(deg)))


def geom(p):
    out = []
    for k in range(1, p.Lines2d.Count + 1):
        l = p.Lines2d.Item(k); s0 = p.Convert2DCoordinate(*l.GetStartPoint()); e0 = p.Convert2DCoordinate(*l.GetEndPoint())
        out.append((s0[0], s0[2], e0[0], e0[2]))
    return out


def cluster(v):
    out = []
    for x in v:
        if out and x - out[-1][-1] <= 2: out[-1].append(x)
        else: out.append([x])
    return [sum(c) / len(c) for c in out]


def calibrate(p):
    im = np.array(ImageGrab.grab(bbox=(0, 0, 1920, 1080), all_screens=True).convert("RGB")).astype(int)
    b = (im[..., 2] > 180) & (im[..., 0] < 80) & (im[..., 1] < 80)
    X0, Y0 = 485, 205
    sub = b[Y0:1010, X0:1880]
    cols = cluster([i + X0 for i, c in enumerate(sub.sum(0)) if c > 100])
    rows = cluster([i + Y0 for i, c in enumerate(sub.sum(1)) if c > 100])
    g = geom(p)
    V = sorted({round(t[0], 4) for t in g if abs(t[0] - t[2]) < 1e-6})
    H = sorted({round(t[1], 4) for t in g if abs(t[1] - t[3]) < 1e-6}, reverse=True)
    log("calibrate cols", [round(c) for c in cols], "rows", [round(r) for r in rows], "V", V, "H", H)
    if len(cols) < 2 or len(rows) < 2: return None
    s = (rows[-1] - rows[0]) / (H[0] - H[-1]) if len(rows) == len(H) else (cols[-1] - cols[0]) / (V[-1] - V[0])
    xs = cols[0] - V[0] * s
    ys = rows[0] + H[0] * s if len(rows) == len(H) else rows[-1] + H[-1] * s
    return lambda x, z: (int(round(xs + x * s)), int(round(ys - z * s)))


def same(a, b):
    try: return a.GetStartPoint() == b.GetStartPoint() and a.GetEndPoint() == b.GetEndPoint()
    except Exception: return False


def new_dims(p, before, line):
    good, bad = [], []
    D = p.Dimensions
    for k in range(1, D.Count + 1):
        dm = D.Item(k)
        if dm.Name in before: continue
        objs = []
        for j in (0, 1):
            try: objs.append(dm.GetRelated(j)[0])
            except Exception: objs.append(None)
        hl = any(o is not None and same(o, line) for o in objs)
        hv = False
        for o in objs:
            try: hv = hv or (o is not None and o.Type == VREF)
            except Exception: pass
        (good if hl and hv else bad).append(dm)
    return good, bad


def jobs(g):
    """tag, line index, pick on the line, vessel circle point, text placement, current distance, target value."""
    pL, top, pR = g[0], g[1], g[2]
    rails = g[4:8]
    J = [("left post", 0, (pL[0], 0.35), circ("A4", 140), (-0.19, -0.40), abs(pL[0] - 0.0), 0.270),
         ("right post", 2, (pR[0], 0.35), circ("C4", 40), (0.77, -0.40), abs(pR[0] - 0.58), 0.270)]
    for k, (v, zc) in enumerate((("C1", 0.93), ("C2", 0.62), ("C3", 0.31), ("C4", 0.0))):
        zr = rails[k][1]
        J.append((f"rail row {k + 1}", 4 + k, (0.78, zr), circ(v, 40), (0.95, (zr + zc + 0.085) / 2), abs(zr - zc), 0.121))
    J.append(("top beam", 1, (0.43, top[1]), circ("A1", 40), (-0.20, (top[1] + 1.021) / 2), abs(top[1] - 0.93), 0.282))
    return J


try:
    d.bring_front(); time.sleep(0.4); d.esc(2)
    v = app.ActiveWindow.View; v.ApplyNamedView("Front"); v.Fit(); time.sleep(1.0)
    for nm in ("CENTRE", "FEED", "REJECT"):
        L = lays()
        for k, lay in L.items():
            if k.startswith("PORTAL"): lay.Profile.Visible = (k == f"PORTAL {nm}")
        el = d.pathfinder("Sketches", f"PORTAL {nm}"); rr = el.rectangle()
        ok = ctx_at((rr.left + 40, (rr.top + rr.bottom) // 2), "Edit Profile"); time.sleep(3)
        log(nm, "edit profile", ok, app.ActiveEnvironment)
        if app.ActiveEnvironment != "LayoutInPart": raise RuntimeError("sketch did not open")
        M = calibrate(lays()[f"PORTAL {nm}"].Profile)
        if M is None: raise RuntimeError("calibration failed")
        done_tags = set()
        for rnd in range(2):
            for tag, *_ in jobs(geom(lays()[f"PORTAL {nm}"].Profile)):
                if tag in done_tags: continue
                for attempt in range(3):
                    p = lays()[f"PORTAL {nm}"].Profile
                    J = {j[0]: j for j in jobs(geom(p))}; _, li, lp, vp, pp, cur, val = J[tag]
                    before = {p.Dimensions.Item(k).Name for k in range(1, p.Dimensions.Count + 1)}
                    line = p.Lines2d.Item(li + 1)
                    a = M(*lp); a = (a[0] + attempt, a[1] + attempt); b = M(*vp); c = M(*pp)
                    press("Distance Between")
                    d.move(a); time.sleep(0.6); d.click(a); time.sleep(0.8)
                    if "measurement" not in d.status().lower():
                        d.esc(3); time.sleep(0.6); continue
                    d.move(b); time.sleep(0.9); d.click(b); time.sleep(0.8)
                    d.move(c); time.sleep(0.6); d.click(c); time.sleep(1.0)
                    d.esc(3); time.sleep(0.8)
                    p = lays()[f"PORTAL {nm}"].Profile
                    good, bad = new_dims(p, before, line)
                    ok_dim = None
                    for dm in good:
                        if ok_dim is None and abs(dm.Value - cur) < 0.006: ok_dim = dm
                        else: bad.append(dm)
                    for dm in bad:
                        try: dm.Delete()
                        except Exception: pass
                    if bad: log(nm, tag, "removed", len(bad), "wrong dimension(s)")
                    if ok_dim is not None:
                        try: ok_dim.Constraint = True
                        except Exception: pass
                        ok_dim.Value = val
                        log(nm, tag, "->", round(ok_dim.Value * 1000, 1), "driving" if ok_dim.Constraint else "DRIVEN")
                        done_tags.add(tag); break
                else:
                    log(nm, tag, "not done in round", rnd + 1)
        app.StartCommand(10231); time.sleep(3)
        press("Finish", anywin=True); time.sleep(4)
        p = lays()[f"PORTAL {nm}"].Profile
        log(nm, "dims", [(round(p.Dimensions.Item(i).Value * 1000, 1), bool(p.Dimensions.Item(i).Constraint)) for i in range(1, p.Dimensions.Count + 1)],
            "status", st(), "missing", [j[0] for j in jobs(geom(p)) if j[0] not in done_tags])
        app.ActiveDocument.Save()
    for k, lay in lays().items(): lay.Profile.Visible = True
    app.ActiveDocument.Save(); log("DIMS DONE (delete any DRIVEN duplicate afterwards)")
except Exception:
    traceback.print_exc()
