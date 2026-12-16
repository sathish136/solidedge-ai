"""Generated tank parts for the skid builders: a vertical LLDPE / HDPE storage tank in the style of the ICS tanks
WTT uses (ro_wtp__ics__cip_1200_lit_tanks on WTT-1045, the 450 / 180 L ICS tanks on WTT-0711) instead of a plain
placeholder cylinder.

    make_tank(out_path, liters, kind="cip" | "dosing", moc="LLDPE") -> path

Same convention as se_common.make_cylinder, so the builders place it unchanged: axis +Y, origin at the centre of
the base, body growing along +Y (placed with ROT_RX90 to stand up).  One revolved body - flat base with a rounded
edge, two stiffening ribs, conical shoulder, manhole neck and lid - plus radial nozzles (inlet and overflow near
the top, outlet and drain near the base); a dosing tank also gets an agitator motor on the lid.
Cached by file name like the other generated parts.
"""
import math
import os

import se_common as se

IG_LEFT, IG_RIGHT = se.IG_LEFT, se.IG_RIGHT


def tank_size(liters, kind="cip"):
    """diameter, cylindrical height (m) for a nominal volume: H/D 1.25 (CIP) / 1.35 (dosing), ICS-like"""
    v = liters / 1000.0
    hd = 1.35 if kind == "dosing" else 1.25
    dia = (4 * v / (math.pi * hd)) ** (1 / 3)
    return dia, hd * dia


def _poly(prof, pts):
    """closed polygon of lines in a profile (keypoint relations chain the ends)"""
    lines, rels = prof.Lines2d, prof.Relations2d
    ls = [lines.AddBy2Points(*pts[i], *pts[(i + 1) % len(pts)]) for i in range(len(pts))]
    for i in range(len(ls)):
        rels.AddKeypoint(ls[i], se.IG_LINE_END, ls[(i + 1) % len(ls)], se.IG_LINE_START, True)
    return ls


def _revolve(part, pts, axis_index):
    """revolve a closed polygon (sketch x = radius, y = height) 360 deg about its line on x = 0"""
    prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
    ls = _poly(prof, pts)
    axis = prof.SetAxisOfRevolution(ls[axis_index])
    if prof.End(se.IG_PROFILE_CLOSED) != 0:
        raise RuntimeError("tank profile is not closed")
    last = None
    for side in (IG_RIGHT, IG_LEFT):
        try:
            part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, side, 2 * math.pi)
            return
        except Exception as ex:                       # noqa: PERF203 - one of the two sides is accepted
            last = ex
    raise RuntimeError(f"tank revolve failed: {last}")


def _rod(part, plane_index, cx, cy, r, length, side):
    """cylinder of radius r from a base plane through (cx, cy) in that plane's sketch coordinates"""
    prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(plane_index))
    prof.Circles2d.AddByCenterRadius(cx, cy, r)
    if prof.End(se.IG_PROFILE_CLOSED) != 0:
        return False
    try:
        part.Models.AddFiniteExtrudedProtrusion(1, [prof], side, length)
        return True
    except Exception:
        return False


def _flange(part, plane_index, cx, cy, r, offset, thick, side):
    """flange disc at `offset` from a base plane (parallel plane on the nozzle side); skipped if refused"""
    try:
        base = part.RefPlanes.Item(plane_index)
        pl = part.RefPlanes.AddParallelByDistance(base, offset, 1 if side == IG_LEFT else 2)
        prof = part.ProfileSets.Add().Profiles.Add(pl)
        prof.Circles2d.AddByCenterRadius(cx, cy, r)
        if prof.End(se.IG_PROFILE_CLOSED) != 0:
            return False
        part.Models.AddFiniteExtrudedProtrusion(1, [prof], side, thick)
        try:
            pl.Visible = False
        except Exception:
            pass
        return True
    except Exception:
        return False


def make_tank(out_path, liters, kind="cip", moc="LLDPE", dia=None, height=None):
    """dia / height (m) keep a builder's own footprint (the compact Mini RO bay takes a slim 0.46 m tank)"""
    if os.path.exists(out_path):
        return out_path
    dia, h = (dia, height or 1.25 * dia) if dia else tank_size(liters, kind)
    R = dia / 2
    shoulder = 0.14 * R                               # conical top rise
    rn = min(0.23, 0.32 * R)                          # manhole neck radius (~450 mm manhole on big tanks)
    hn = 0.06 + 0.02 * R                              # neck height
    rl, tl = rn + 0.03, 0.035                         # lid
    rib, rib_w = 0.015 + 0.006 * R, 0.05
    ribs = [h * 0.36, h * 0.68]
    ch = min(0.04, 0.05 * R)                          # rounded (chamfered) base edge
    top = h + shoulder
    # outline from the axis at the base, out, up the wall (with ribs), over the shoulder, neck, lid, back to the axis
    pts = [(0.0, 0.0), (R - ch, 0.0), (R, ch)]
    for y in ribs:
        pts += [(R, y), (R + rib, y), (R + rib, y + rib_w), (R, y + rib_w)]
    pts += [(R, h), (rn, top), (rn, top + hn), (rl, top + hn), (rl, top + hn + tl), (0.0, top + hn + tl)]
    app = se.connect()
    part = app.Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
    try:
        part.ModelingMode = se.SE_MODE_ORDERED
        _revolve(part, pts, len(pts) - 1)             # the closing line (lid centre -> base centre) is the axis
        # radial nozzles: rods from the axis plane out past the wall (they merge with the solid body).  Dosing
        # tanks stand 0.9 m apart in a row along X, so theirs all point along part Z (front / back once placed)
        dn_main = 0.045 if kind == "dosing" else 0.07
        if kind == "dosing":
            noz = [(1, h * 0.86, dn_main, IG_LEFT), (1, 0.16, dn_main, IG_LEFT), (1, 0.10, dn_main, IG_RIGHT)]   # inlet, outlet, drain
        else:
            noz = [(2, h * 0.88, dn_main, IG_LEFT), (2, 0.12, dn_main, IG_RIGHT),    # inlet, drain (Right plane)
                   (1, h * 0.92, dn_main * 0.8, IG_LEFT), (1, 0.2, dn_main, IG_RIGHT)]  # overflow, outlet (Top plane)
        for plane, y, r, side in noz:
            # Right plane sketch: (y, z) - the nozzle height goes in the first coordinate; Top plane: (x, y)
            cx, cy = (y, 0.0) if plane == 2 else (0.0, y)
            _rod(part, plane, cx, cy, r / 2, R + 0.11, side)
            _flange(part, plane, cx, cy, r / 2 + 0.035, R + 0.085, 0.025, side)
        if kind == "dosing":
            _rod(part, 3, 0.0, 0.0, 0.07, top + hn + tl + 0.32, IG_LEFT)            # agitator motor above the lid
            _rod(part, 3, 0.0, 0.0, 0.10, top + hn + tl + 0.06, IG_LEFT)            # motor stool
        se.set_custom(part, description=f"{'DOSING' if kind == 'dosing' else 'CIP'} TANK {liters} L {moc}", MOC=moc,
                      CAPACITY_L=str(liters), SIZE=f"DIA {int(round(dia * 1000))} x H {int(round(top * 1000))} MM",
                      SHAPE="GENERATED (ICS-style vertical tank)")
        se.set_summary(part, title=f"{'DOSING' if kind == 'dosing' else 'CIP'} TANK {liters} L")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        se.save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


def _box(part, plane_index, u0, v0, u1, v1, height, side):
    prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(plane_index))
    _poly(prof, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
    if prof.End(se.IG_PROFILE_CLOSED) != 0:
        return False
    try:
        part.Models.AddFiniteExtrudedProtrusion(1, [prof], side, height)
        return True
    except Exception:
        return False


def make_dosing_pump(out_path):
    """motor-driven diaphragm dosing pump on a base plate: pump head at the origin with the discharge nipple on
    top at 0.26 m (where the builders start the DN15 dosing line), motor behind it along +X; axis +Y like the
    placeholder it replaces"""
    if os.path.exists(out_path):
        return out_path
    app = se.connect()
    part = app.Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
    try:
        part.ModelingMode = se.SE_MODE_ORDERED
        if not _box(part, 3, -0.10, -0.09, 0.24, 0.09, 0.02, IG_LEFT):              # base plate
            raise RuntimeError("dosing pump base plate failed")
        _rod(part, 2, 0.11, 0.0, 0.085, 0.05, IG_LEFT)                             # pump head (disc)
        _rod(part, 2, 0.11, 0.0, 0.07, 0.04, IG_RIGHT)                             # gearbox
        _rod(part, 2, 0.10, 0.0, 0.065, 0.23, IG_RIGHT)                            # motor
        _rod(part, 3, 0.0, 0.0, 0.012, 0.26, IG_LEFT)                              # discharge nipple to 0.26 m
        se.set_custom(part, description="DOSING PUMP (DIAPHRAGM, MOTOR DRIVEN)", MOC="PP / PVDF HEAD",
                      SHAPE="GENERATED (dosing pump outline)")
        se.set_summary(part, title="DOSING PUMP")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        se.save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


COLOURS = {"cip": ("WTT LLDPE BLUE", (0.08, 0.27, 0.62)), "dosing": ("WTT HDPE NATURAL", (0.93, 0.93, 0.88)),
           "pump": ("WTT PUMP BLUE", (0.15, 0.35, 0.75))}


def colour(asm, occ, kind):
    """give a placed tank / pump its usual colour (face style on the occurrence, added to the assembly once)"""
    import win32com.client
    name, rgb = COLOURS[kind]
    try:
        fs = asm.FaceStyles
        have = False
        for i in range(1, fs.Count + 1):
            if win32com.client.dynamic.Dispatch(fs.Item(i)._oleobj_).StyleName == name:
                have = True
                break
        if not have:
            st = win32com.client.dynamic.Dispatch(fs.Add(name, "")._oleobj_)
            st.DiffuseRed, st.DiffuseGreen, st.DiffuseBlue = rgb
            st.AmbientRed, st.AmbientGreen, st.AmbientBlue = [c * 0.8 for c in rgb]   # 0.55 left natural HDPE grey
        occ.Style = name
    except Exception:
        pass
