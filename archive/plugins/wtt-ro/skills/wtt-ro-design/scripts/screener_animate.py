"""Rotary brush screener in operation - an HD clip of one WTT screener (RBS-800 type: a quarter-cylinder screen
in the channel, four brush arms on a shaft above it, gear motor on one side, comb and screenings tray at the top edge).

    python -I screener_animate.py [assembly] [--fps 25] [--size 1920x1080] [--draft]

What it shows: the effluent comes along the channel from the open end of the frame into the bowl of the curved
screen, passes through the screen and flows on under the tray; the screenings stay on the screen.  The brush arms
(shaft, arms, brush holders - the gear motor, bearings and frame stay) turn clockwise seen from the side opposite
the gear motor (02-11-2026, the designer's choice): each brush sweeps the screen from the bottom up to the top edge,
carrying the screenings with it, and the comb at the edge strips them into the perforated tray.  Water is drawn as
translucent bodies and streaks, the screenings as brown bits riding up with the brushes and lying in the tray.
Rendered in the document's "Studio" view style (floor reflection, ambient shadows, gradient backdrop) with smooth
Phong shading and no edge lines - a rendering look at about 0.25 s a frame; cast shadows stay off (10 s a frame).
Props are built in <out>\\ANIMATION and deleted again, the view style and camera put back; nothing is saved into
the screener.  --draft: 854 x 480, 15 fps, every shot cut to a third, to check the motion before the HD run.
"""
import json
import math
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402
import se_animate as sa
import plant_animate as pa
from ct_animate import cyl, box, place, cluster

SCR_X = r"X:\GUHAN\SCREENER - 800\WTT-RBS-800-00-00-00-NEW DESIGN\3D DESIGN\WTT-RBS-800-00-00-00.asm"
SCR_LOCAL = os.path.join(pa.CACHE_ROOT, "3D_DESIGN_346b2d", "WTT-RBS-800-00-00-00.asm")
RGB = dict(water=(0.16, 0.58, 0.96), body=(0.12, 0.48, 0.90), screen=(0.80, 0.86, 0.92), bits=(0.42, 0.28, 0.14))
# the pieces that turn: the arm cross (07), the four brush holders (08), the shaft and its keys
ROTOR_RX = r"^WTT-RBS-\d+-0[78]-|^S60103\.par|SHAFT KEY|MOTOR KEY"
HOLDER_RX = r"^WTT-RBS-\d+-08-"                       # the four brush holders (one per arm)
SCREEN_RX = r"^WTT-RBS-\d+-02-"                       # the curved screen sub-assembly
TRAY_RX = r"^WTT-RBS-\d+-03-"                         # the screenings tray at the screen's top edge
REV_PER_S = 0.12                                      # about 7 rpm
STYLE_PROPS = ("RenderModeType", "Silhouettes", "AntialiasLevel", "HighQuality", "FloorReflection", "AmbientShadows",
               "Bumpmaps", "CastShadows")


class RenderLook:
    """the document's Studio view style + Phong smooth shading, no edge lines, AA high; everything put back"""

    def __init__(self, app, say):
        self.v = se.dyn(app.ActiveWindow.View)
        self.say = say
        self.old_style, self.old = None, {}

    def __enter__(self):
        try:
            self.old_style = str(self.v.Style)
            self.v.Style = "Studio"
            st = se.dyn(self.v.ViewStyle)
            self.old = {a: getattr(st, a) for a in STYLE_PROPS}
            for a, val in (("RenderModeType", 81), ("Silhouettes", 0), ("AntialiasLevel", 8), ("HighQuality", 1),
                           ("FloorReflection", 1), ("AmbientShadows", 1), ("Bumpmaps", 1), ("CastShadows", 0)):
                setattr(st, a, val)
            self.say("view: Studio style, Phong shading, no edge lines (rendering look)")
        except Exception as ex:
            self.say(f"rendering look not available ({str(ex)[:60]}): recording in the current view style")
        return self

    def __exit__(self, *exc):
        try:
            st = se.dyn(self.v.ViewStyle)
            for a, val in self.old.items():
                try:
                    setattr(st, a, val)
                except Exception:
                    pass
            if self.old_style:
                self.v.Style = self.old_style
        except Exception:
            pass
        return False


def _tops(doc):
    col = doc.Occurrences
    out = []
    for i in range(1, col.Count + 1):
        o = se.dyn(col.Item(i))
        try:
            f = os.path.basename(str(o.OccurrenceFileName))
        except Exception:
            f = ""
        try:
            lo, hi = o.GetRangeBox()
            b = (tuple(lo), tuple(hi))
        except Exception:
            b = None
        out.append(dict(obj=o, depth=0, parent=None, name=f, file=f, box=b))
    return out


def layout(doc):
    tops = _tops(doc)
    pick = lambda rx: [u for u in tops if re.search(rx, u["name"], re.I) and u["box"]]   # noqa: E731
    rotor, holders, screen, tray = pick(ROTOR_RX), pick(HOLDER_RX), pick(SCREEN_RX), pick(TRAY_RX)
    if not rotor or not screen:
        raise RuntimeError(f"screener pieces not found (rotor {len(rotor)}, screen {len(screen)})")
    shaft = [u for u in rotor if re.search(r"^S60103|SHAFT", u["name"], re.I)] or rotor
    sb = sa._union([u["box"] for u in shaft])
    axis = ((sb[0][0] + sb[1][0]) / 2, 0.0, (sb[0][2] + sb[1][2]) / 2)     # shaft along Y
    scr = sa._union([u["box"] for u in screen])
    # screen radius about the shaft: the arc's +x edge sits near shaft height; its box bottom also holds the fixing
    # rods below the arc, so the x extent is the better measure (1.09 m on the RBS-800)
    R = min(axis[2] - scr[0][2], scr[1][0] - axis[0])
    d0 = math.atan2(axis[2] - scr[1][2], scr[1][0] - axis[0])   # down-angle of the top edge (12 deg): the comb is here
    tb = sa._union([u["box"] for u in tray]) if tray else ((scr[1][0], scr[0][1], scr[1][2] - 0.25), (scr[1][0] + 0.3, scr[1][1], scr[1][2] + 0.05))
    # down-angle of each brush holder now (0 = +x edge side, 90 = bottom, 180 = open side, 270 = top)
    angles = []
    for u in holders:
        c = sa._centre(u["box"])
        angles.append(math.atan2(axis[2] - c[2], c[0] - axis[0]) % (2 * math.pi))
    return dict(rotor=rotor, screen=screen, axis=axis, R=R, d0=max(0.0, d0), scr=scr, tray=tb, angles=angles,
                width=(scr[0][1], scr[1][1]), rbox=sa._union([u["box"] for u in rotor]))


def build_props(app, doc, folder, L, fps, saved, say):
    os.makedirs(folder, exist_ok=True)
    ax, _ay, az = L["axis"]
    R, scr, tb, d0 = L["R"], L["scr"], L["tray"], L["d0"]
    y0, y1 = L["width"][0] + 0.02, L["width"][1] - 0.02
    zf = az - R - 0.08                                # channel floor, a little under the arc
    zw = zf + 0.42                                    # water level coming in
    zd = zf + 0.22                                    # water level after the screen
    xin, xout = scr[0][0] - 1.4, tb[1][0] + 0.45      # channel ends: open side of the frame / past the tray
    st = sa._style(doc, "WTT-FLOW-SCR-BODY", RGB["body"], 0.55)
    out = dict(bodies=dict(), streams=dict(), bits=[])
    rnd = random.Random("wtt-scr")
    inside = lambda x, z, m=0.05: (x - ax) ** 2 + (z - az) ** 2 < (R - m) ** 2 or x < ax     # noqa: E731
    outside = lambda x, z, m=0.05: (x - ax) ** 2 + (z - az) ** 2 > (R + m) ** 2 and x > ax   # noqa: E731

    def water(key, lo, hi):
        p = box(folder, tuple(hi[i] - lo[i] for i in range(3)))
        o = place(doc, p, p.box_at(lo), st, saved)
        o.Visible = False
        out["bodies"].setdefault(key, []).append(o)

    def mover(key, path, kind, **kw):
        occ = doc.Occurrences.AddWithTransform(path, 0, 0, 0, 0, 0, 0)
        saved["added"].append(occ)
        for a, v in (("Visible", False), ("CoordinateSystemsVisible", False)):
            try:
                setattr(occ, a, v)
            except Exception:
                pass
        m = dict(occ=occ, kind=kind, on=False, svc="water", **kw)
        out["streams"][key] = m
        return m

    # water coming in: the channel up to the shaft line, then the bowl of the arc in three steps that stay inside it
    water("in", (xin, y0, zf), (ax + 0.02, y1, zw))
    for dz, top in ((0.22, zw), (0.10, zw)):
        lo_z = top - dz
        xa = ax + math.sqrt(max(0.0, R * R - (az - lo_z) ** 2)) - 0.03
        water("in", (ax, y0, lo_z), (xa, y1, top))
    # after the screen: under the arc and on past the tray
    water("out", (ax, y0, zf), (ax + 0.55, y1, zf + 0.06))
    water("out", (ax + 0.55, y0, zf), (xout, y1, zd))
    streak = cyl(folder, 0.012, 0.14)
    # streaks along the channel into the bowl (+x)
    P = 0.36
    items = []
    for _ in range(30):
        y, z = rnd.uniform(y0 + 0.04, y1 - 0.04), rnd.uniform(zf + 0.05, zw - 0.05)
        ph, k = rnd.uniform(0, P), 0
        while xin - P + ph + k * P <= ax + 0.7:
            x = xin - P + ph + k * P
            if inside(x, z) and inside(x + 0.14 + P, z):
                items.append((streak, (1, 0, 0), (x, y, z)))
            k += 1
    mover("in", cluster(app, folder, f"IN_{int((ax - xin) * 1000)}", RGB["water"], 0.8, items),
          "line", a=(0.0, 0.0, 0.0), unit=(1, 0, 0), rot=(0, 0, 0), period=P, s=0.0, speed=0.8 / fps)
    # through the screen: rain from the underside of the arc to the channel floor
    Pr = 0.22
    items = []
    for i in range(9):
        for j in range(5):
            x = ax + 0.06 + (R * math.cos(d0) - 0.12) * (i + rnd.uniform(0.2, 0.8)) / 9
            y = y0 + (y1 - y0) * (j + rnd.uniform(0.2, 0.8)) / 5
            ztop = az - math.sqrt(max(0.0, R * R - (x - ax) ** 2)) - 0.03
            ph, k = rnd.uniform(0, Pr), 0
            while ztop - ph - k * Pr - Pr - 0.14 >= zf:
                items.append((streak, (0, 0, -1), (x, y, ztop - ph - k * Pr)))
                k += 1
    mover("rain", cluster(app, folder, f"RAIN_{int(R * 1000)}_{int(zf * -1000)}", RGB["water"], 0.85, items),
          "line", a=(0.0, 0.0, 0.0), unit=(0, 0, -1), rot=(0, 0, 0), period=Pr, s=0.0, speed=1.3 / fps)
    # streaks on along the channel past the tray (+x)
    items = []
    for _ in range(22):
        y, z = rnd.uniform(y0 + 0.04, y1 - 0.04), rnd.uniform(zf + 0.04, zd - 0.04)
        ph, k = rnd.uniform(0, P), 0
        while ax + 0.2 + ph + k * P + 0.14 <= xout:
            x = ax + 0.2 + ph + k * P
            if outside(x, z) and outside(x - P, z):
                items.append((streak, (1, 0, 0), (x, y, z)))
            k += 1
    mover("out", cluster(app, folder, f"OUT_{int((xout - ax) * 1000)}", RGB["water"], 0.8, items),
          "line", a=(0.0, 0.0, 0.0), unit=(1, 0, 0), rot=(0, 0, 0), period=P, s=0.0, speed=0.8 / fps)
    # screenings: a row of bits just ahead of each brush, turned with the arms and shown only while that brush is
    # on the screen between the bottom and the comb; a heap lying in the tray
    bit = box(folder, (0.045, 0.035, 0.03))
    sbits = sa._style(doc, "WTT-FLOW-SCR-BITS", RGB["bits"])
    for k, dk in enumerate(L["angles"]):
        items = []
        d = dk - math.radians(3.5)
        for j in range(7):
            y = y0 + (y1 - y0) * (j + rnd.uniform(0.25, 0.75)) / 7
            r = R - 0.03 - rnd.uniform(0, 0.02)
            items.append((bit, (1, 0, 0), (ax + r * math.cos(d) - 0.02, y, az - r * math.sin(d) - 0.015)))
        path = os.path.join(folder, f"BITS_{k}.asm")
        if not os.path.exists(path):
            sub = app.Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])
            try:
                s_ = sa._style(sub, "WTT-FLOW-SCR-BITS", RGB["bits"])
                for part, _d, at in items:
                    o = sub.Occurrences.AddWithTransform(part.path, 0, 0, 0, 0, 0, 0)
                    o.PutMatrix(part.box_at(at), True)
                    o.Style = s_
                se.save_as_retry(sub, path)
            finally:
                sub.Close(False)
        lo_d, hi_d = d0 + math.radians(2), math.radians(92)
        m = mover(f"bits{k}", path, "spin", c=(ax, 0.0, az), ax=(0.0, -1.0, 0.0), phase=0.0, period=2 * math.pi, omega=0.0,
                  show=(lambda ph, dk=dk: lo_d <= (dk - ph) % (2 * math.pi) <= hi_d))
        out["bits"].append(m)
    items = []
    for _ in range(26):
        items.append((bit, (1, 0, 0), (rnd.uniform(tb[0][0] + 0.05, tb[1][0] - 0.08), rnd.uniform(y0 + 0.03, y1 - 0.06),
                                       tb[0][2] + 0.03 + rnd.choice((0, 0, 0.03)))))
    heap = cluster(app, folder, f"HEAP_{int((tb[1][0] - tb[0][0]) * 1000)}", RGB["bits"], None, items)
    occ = doc.Occurrences.AddWithTransform(heap, 0, 0, 0, 0, 0, 0)
    saved["added"].append(occ)
    occ.Visible = False
    out["bodies"]["heap"] = [occ]
    _ = sbits
    out.update(extent=((xin, y0, zf - 0.1), (xout, y1, az)), zw=zw, zd=zd, zf=zf)
    say("props: water in / out bodies; streaks into the bowl, raining through the screen, on past the tray; "
        f"screenings on {len(L['angles'])} brushes and in the tray")
    return out


def _restyle(doc, units, name, rgb, opacity, saved):
    s = sa._style(doc, name, rgb, opacity)
    for u in units:
        try:
            try:
                old = u["obj"].Style
            except Exception:
                old = None
            u["obj"].Style = s
            saved["styled"].append((u["obj"], old))
        except Exception:
            pass


def animate_screener(asm=None, out_dir=None, log=print, fps=25, size=(1920, 1080), draft=False):
    asm = asm or (SCR_LOCAL if os.path.exists(SCR_LOCAL) else SCR_X)
    local = not asm.lower().startswith(pa.CACHE_ROOT.lower())
    out_dir = out_dir or os.path.join(pa.OUT_ROOT, "SCREENER WTT-RBS-800 " + ("DRAFT" if draft else "HD"))
    if draft:
        fps, size = 15, (854, 480)
    T = (lambda s: max(0.3, s * 0.35)) if draft else (lambda s: s)

    def body(app, doc, path, folder, name, tops, units, mb, saved):
        say = log
        L = layout(doc)
        say(f"screener: {len(L['rotor'])} turning pieces (arms, brush holders, shaft), screen radius {L['R']:.2f} m, "
            f"axis at x {L['axis'][0]:.2f} z {L['axis'][2]:.2f}, comb {math.degrees(L['d0']):.0f} deg below the shaft")
        props = build_props(app, doc, os.path.join(folder, "ANIMATION"), L, fps, saved, say)
        doc.Activate()
        with RenderLook(app, say):
            movie = pa.Movie(app, doc, folder, name, fps, size, say)
            movie.preview = (960, 540) if not draft else (640, 360)
            if draft:
                movie.jpg_every = 3
            movie.mode, movie.legend = "system", ["water"]
            whole = sa._union([mb, props["extent"]])
            ax, _, az = L["axis"]
            rb, scr, tb = L["rbox"], L["scr"], L["tray"]
            trayb = ((scr[1][0] - 0.3, mb[0][1], tb[0][2] - 0.2), (tb[1][0] + 0.05, mb[1][1], az + 0.3))
            inb = ((props["extent"][0][0], mb[0][1], props["zf"]), (ax, mb[1][1], props["zw"] + 0.5))
            V = pa._view
            S = dict(out0=V(whole, 232, 22, 1.0), out1=V(whole, 205, 18, 0.95),
                     arms=V(rb, 188, 10, 0.78, floor=2.2), arms1=V(rb, 215, 16, 0.8, floor=2.2),
                     inlet=V(inb, 245, 20, 0.9, floor=2.0), screen=V(scr, 200, 14, 1.0, floor=2.2),
                     screen1=V(scr, 172, 10, 1.0, floor=2.2), tray=V(trayb, 150, 24, 1.0, floor=1.8),
                     wide=V(whole, 200, 20, 1.0))
            # up on the tray side, over the top, down on the open side (the designer's choice, 02-11-2026:
            # clockwise seen from the side opposite the gear motor): about -Y
            spin = pa.Spinner(L["rotor"], (ax, 0.0, az), (0.0, -1.0, 0.0), REV_PER_S, fps, say)
            full_step = spin.step
            spin.step = 0.0
            saved["spinners"].append(spin)
            movie.spinners.append(spin)
            B, M = props["bodies"], props["streams"]

            def on(*keys):
                for k in keys:
                    for o in B.get(k, []):
                        o.Visible = True
                    if k in M:
                        m = M[k]
                        if m not in movie.streams:
                            movie.streams.append(m)
                        m["on"] = True
                        m["occ"].Visible = True

            def ramp(i, n):
                spin.step = full_step * min(1.0, (i + 1) / n)
                for m in props["bits"]:
                    m["omega"] = spin.step

            movie.chapter("WTT rotary brush screener RBS-800")
            movie.fly(S["out0"], S["out1"], T(3.0))
            movie.chapter("Brush arms turn clockwise on the shaft - gear motor drive; frame, bearings and motor stay")
            movie.fly(S["out1"], S["arms"], T(2.5), ramp)
            spin.step = full_step
            for m in props["bits"]:
                m["omega"] = full_step
            movie.fly(S["arms"], S["arms1"], T(3.0))
            movie.chapter("Effluent flows along the channel into the bowl of the curved screen")
            on("in")
            movie.fly(S["arms1"], S["inlet"], T(3.0))
            movie.chapter("Water passes through the screen and flows on - the screenings stay on the screen")
            _restyle(doc, L["screen"], "WTT-GLASS-SCR-SCREEN", RGB["screen"], 0.45, saved)
            on("rain", "out")
            movie.fly(S["inlet"], S["screen"], T(3.0))
            movie.fly(S["screen"], S["screen1"], T(2.5))
            movie.chapter("Each brush sweeps the screenings up the screen - the comb strips them into the tray")
            on("heap", *[f"bits{k}" for k in range(len(props["bits"]))])
            movie.fly(S["screen1"], S["tray"], T(3.5))
            movie.chapter("Screener in operation")
            movie.fly(S["tray"], S["wide"], T(2.5))
            w = S["wide"]
            movie.fly(w, w[:4] + (w[4] + 2 * math.pi, w[5]), T(10.0))
            return movie

    log(f"screener animation of {os.path.basename(asm)} ({size[0]} x {size[1]}, {fps} fps{', draft' if draft else ''})")
    return pa._run(asm, out_dir, log, fps, size, body, local, target=40)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("asm", nargs="?")
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--draft", action="store_true")
    a = ap.parse_args()
    size = tuple(int(v) for v in a.size.lower().split("x"))
    r = animate_screener(a.asm, fps=a.fps, size=size, draft=a.draft)
    print(json.dumps({k: r[k] for k in ("frames", "wmv", "chapters", "out_dir")}, indent=1))


if __name__ == "__main__":
    main()
