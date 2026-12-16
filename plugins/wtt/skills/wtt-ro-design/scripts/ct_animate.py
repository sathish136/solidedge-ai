"""Cooling tower in operation - an HD clip of one WTT cooling tower (CT-750 type: square casing, fill media inside,
fan on top of the casing in a stack, motor above the fan).

    python -I ct_animate.py [assembly] [--fps 25] [--size 1920x1080] [--quick]

What it shows: the fan blades + hub turning (the motor and its frame stay still), hot water coming in (red pipe) to
a header with 3 x 3 spray nozzles, the sprays, the water falling through the fill media, the cold-water basin and
the cold water leaving (blue pipe), and warm air leaving through the fan stack.  Water is drawn as translucent blue
streaks and a water body - no dot clouds (the designers found the dot videos unreadable and slow).  The casing and
fill go glass for the inside shots.  Pipes / water are animation props built in <out>\\ANIMATION and deleted again;
nothing is saved into the tower.  --quick renders a few frames per shot to check the look.
"""
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402
import se_animate as sa
import plant_animate as pa

HERE = os.path.dirname(os.path.abspath(__file__))
CT_STEP = r"X:\GOPIKRISHNAN\WTT-0871-GUETERMANN INDIA PVT LTD -200 KLD\STEP\WTT-CT-750-00-00-00_0.asm"
CT_LOCAL = os.path.join(pa.CACHE_ROOT, "CT750-test", "WTT-CT-750-00-00-00_0.asm")   # complete model (casing, fill, fan)

RGB = dict(hot=(0.86, 0.20, 0.08), cold=(0.10, 0.45, 0.92), nozzle=(0.80, 0.64, 0.28), water=(0.22, 0.58, 1.0),
           basin=(0.10, 0.42, 0.88), air=(0.93, 0.96, 1.0), skin=(0.84, 0.91, 0.98), fill=(0.42, 0.68, 0.52))


# ------------------------------------------------------------------ geometry helpers
def _norm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class Part:
    """a generated cylinder / box part and where its body sits in its own coordinates"""

    def __init__(self, path):
        self.path = path
        r = se.cached_range(path)
        self.lo, self.hi = r[:3], r[3:]
        d = [self.hi[i] - self.lo[i] for i in range(3)]
        self.k = max(range(3), key=lambda i: d[i])   # long axis

    def along(self, d, start):
        """matrix (row-vector convention) laying the part's long axis from start along direction d"""
        d = _norm(d)
        p = _norm(_cross(d, (0, 0, 1)) if abs(d[2]) < 0.95 else _cross(d, (1, 0, 0)))
        rows = [None] * 3
        rows[self.k], rows[(self.k + 1) % 3], rows[(self.k + 2) % 3] = d, p, _cross(d, p)
        p0 = [(self.lo[i] + self.hi[i]) / 2 for i in range(3)]
        p0[self.k] = self.lo[self.k]
        t = [start[i] - sum(p0[j] * rows[j][i] for j in range(3)) for i in range(3)]
        return [*rows[0], 0, *rows[1], 0, *rows[2], 0, *t, 1]

    def box_at(self, lo):
        """identity orientation, body's low corner at lo"""
        return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *(lo[i] - self.lo[i] for i in range(3)), 1]


_parts = {}


def cyl(folder, dia, length):
    q = lambda x: int(round(x * 1000))                # noqa: E731
    path = os.path.join(folder, f"CYL_{q(dia)}_{q(length)}.par")
    if path not in _parts:
        se.make_cylinder(path, dia, length, description="ANIMATION PROP")
        _parts[path] = Part(path)
    return _parts[path]


def box(folder, dims):
    """solid box dims (x, y, z); made as make_tube(w=x, h=z, length=y) and checked"""
    q = lambda x: int(round(x * 1000))                # noqa: E731
    path = os.path.join(folder, f"BOX_{q(dims[0])}_{q(dims[1])}_{q(dims[2])}.par")
    if path not in _parts:
        se.make_tube(path, dims[0], dims[2], 0, dims[1], description="ANIMATION PROP")
        p = Part(path)
        got = [p.hi[i] - p.lo[i] for i in range(3)]
        if any(abs(got[i] - dims[i]) > 0.002 for i in range(3)):
            os.remove(path)
            se.make_tube(path, dims[0], dims[1], 0, dims[2], description="ANIMATION PROP")
            se._range_cache.pop(path, None)
            p = Part(path)
        _parts[path] = p
    return _parts[path]


def place(doc, part, matrix, style, saved):
    occ = doc.Occurrences.AddWithTransform(part.path, 0, 0, 0, 0, 0, 0)
    occ.PutMatrix(matrix, True)
    for a, v in (("Style", style), ("CoordinateSystemsVisible", False)):
        try:
            setattr(occ, a, v)
        except Exception:
            pass
    saved["added"].append(occ)
    return occ


def cluster(app, folder, name, rgb, opacity, items):
    """sub-assembly of streaks: items = [(part, direction, start)]; cached by name"""
    path = os.path.join(folder, name + ".asm")
    if os.path.exists(path):
        return path
    sub = app.Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])
    try:
        st = sa._style(sub, f"WTT-FLOW-CT-{name.split('_')[0]}", rgb, opacity)
        for part, d, start in items:
            o = sub.Occurrences.AddWithTransform(part.path, 0, 0, 0, 0, 0, 0)
            o.PutMatrix(part.along(d, start), True)
            try:
                o.Style = st
            except Exception:
                pass
        se.save_as_retry(sub, path)
    finally:
        sub.Close(False)
    return path


# ------------------------------------------------------------------ the tower
def layout(units, mb):
    dims = pa._dims
    H = mb[1][2] - mb[0][2]
    walls = [u for u in units if u["box"] and dims(u["box"])[2] > 0.5 * H and min(dims(u["box"])) < 0.05
             and sorted(dims(u["box"]))[1] > 0.5]
    body = sa._union([u["box"] for u in walls]) or mb
    top_region = (mb[0][:2] + (mb[0][2] + 0.6 * H,), mb[1])
    fan = pa.blade_set(units, top_region)
    if not fan:
        raise RuntimeError("no fan blades found (3-8 equal parts round one vertical axis near the top)")
    fan_units, axis = fan
    fanbox = sa._union([u["box"] for u in fan_units])
    ins = 0.045
    inner = ((body[0][0] + ins, body[0][1] + ins, body[0][2]), (body[1][0] - ins, body[1][1] - ins, body[1][2]))

    def inside_xy(b):
        c = sa._centre(b)
        return inner[0][0] < c[0] < inner[1][0] and inner[0][1] < c[1] < inner[1][1]
    fan_ids = {id(u) for u in fan_units}
    fill = [u for u in units if u["box"] and id(u) not in fan_ids and inside_xy(u["box"])
            and sa._centre(u["box"])[2] < fanbox[0][2] - 0.25 and max(dims(u["box"])) < 0.8 and u not in walls]
    fill_top = max((u["box"][1][2] for u in fill), default=body[0][2] + 0.5 * (body[1][2] - body[0][2]))

    def skin(u):                                      # wall plates + logo plates on the walls: glass, posts stay
        b, d = u["box"], sorted(dims(u["box"]))
        if d[0] > 0.035 or d[1] < 0.05:
            return False
        near = min(abs(b[0][0] - body[0][0]), abs(b[1][0] - body[1][0]), abs(b[0][1] - body[0][1]), abs(b[1][1] - body[1][1]))
        return near < 0.045 and b[1][2] <= body[1][2] + 0.01
    skins = [u for u in units if u["box"] and skin(u)]
    stack = [u for u in units if u["box"] and u["role"] == "shell" and u["box"][0][2] >= body[1][2] - 0.05]
    return dict(body=body, inner=inner, fan=fan_units, axis=axis, fanbox=fanbox, fill=fill, fill_top=fill_top,
                skins=skins, stack=stack, top=mb[1][2])


def build_props(app, doc, folder, L, fps, saved, say):
    """pipes, nozzles, basin water, spray / rain / air clusters -> dict of placed occurrences + movers"""
    os.makedirs(folder, exist_ok=True)
    (x0, y0, zb), (x1, y1, zt) = L["inner"]
    bx0, by0, bz0 = L["body"][0]
    bx1, by1, _ = L["body"][1]
    yc = (y0 + y1) / 2
    ftop, flo = L["fill_top"], L["fanbox"][0][2]
    zh = ftop + 0.62 * (flo - ftop)                   # hot-water header between the fill and the fan
    zn = zh - 0.09                                    # nozzle tips
    zw = bz0 + 0.22                                   # basin water level
    xs = [x0 + (x1 - x0) * (i + 0.5) / 3 for i in range(3)]
    ys = [y0 + (y1 - y0) * (j + 0.5) / 3 for j in range(3)]
    st = {k: sa._style(doc, f"WTT-FLOW-CT-{k.upper()}", RGB[k], op) for k, op in
          (("hot", None), ("cold", None), ("nozzle", None), ("basin", 0.68))}
    out = dict(pipes=[], basin=None, sprays=[], rain=None, air=None, zh=zh, zn=zn, zw=zw)

    def pipe(a, b, d, s):
        part = cyl(folder, d, math.dist(a, b))
        out["pipes"].append(place(doc, part, part.along([b[i] - a[i] for i in range(3)], a), st[s], saved))
    xr = bx0 - 0.24                                   # hot water riser outside the casing
    pipe((xr, yc, bz0), (xr, yc, zh + 0.038), 0.076, "hot")
    pipe((xr - 0.038, yc, zh), (x1 - 0.06, yc, zh), 0.076, "hot")
    for x in xs:
        pipe((x, y0 + 0.08, zh), (x, y1 - 0.08, zh), 0.05, "hot")
        for y in ys:
            pipe((x, y, zh), (x, y, zn), 0.032, "nozzle")
    pipe((x1 - 0.2, yc, bz0 + 0.07), (bx1 + 0.38, yc, bz0 + 0.07), 0.076, "cold")   # cold water out of the basin
    pipe((bx1 + 0.38, yc, bz0 + 0.07 + 0.038), (bx1 + 0.38, yc, bz0 - 0.15), 0.076, "cold")
    bpart = box(folder, (x1 - x0, y1 - y0, zw - (bz0 + 0.01)))
    blo = (x0, y0, bz0 + 0.01)
    out["basin"] = place(doc, bpart, bpart.box_at(blo), st["basin"], saved)
    out["basin_at"] = tuple(blo[i] - bpart.lo[i] for i in range(3))

    rnd = random.Random("wtt-ct")
    streak = cyl(folder, 0.011, 0.09)
    # spray cone under every nozzle: rays 6-40 deg off vertical, streaks along them down to the fill
    hs = zn - ftop
    items = []
    for _ in range(46):
        th, ph = math.radians(rnd.uniform(6, 40)), rnd.uniform(0, 2 * math.pi)
        d = (math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), -math.cos(th))
        r = rnd.uniform(0.02, 0.12)
        while (r + 0.09) * math.cos(th) < hs - 0.02:
            items.append((streak, d, tuple(r * c for c in d)))
            r += rnd.uniform(0.10, 0.16)
    spray = cluster(app, folder, f"SPRAY_{int(hs * 1000)}", RGB["water"], 0.85, items)
    # rain through the fill: one streak per column per period, columns jittered in a 9 x 9 grid
    P = 0.20
    deep = ftop - (bz0 + 0.03) - P                    # even shifted a full period, a streak ends in the basin water
    items = []
    for i in range(9):
        for j in range(9):
            x = x0 + (x1 - x0) * (i + rnd.uniform(0.2, 0.8)) / 9
            y = y0 + (y1 - y0) * (j + rnd.uniform(0.2, 0.8)) / 9
            ph, k = rnd.uniform(0, P), 0
            while ph + k * P + 0.09 <= deep:
                items.append((streak, (0, 0, -1), (x, y, -(ph + k * P))))
                k += 1
    rain = cluster(app, folder, f"RAIN_{int(deep * 1000)}_{int((x1 - x0) * 1000)}", RGB["water"], 0.85, items)
    # warm air up through the fan and out of the stack
    ax, ay, _ = L["axis"]
    R = 0.42 * min(L["fanbox"][1][0] - L["fanbox"][0][0], L["fanbox"][1][1] - L["fanbox"][0][1])
    zf, za = L["fanbox"][1][2], L["top"] + 0.55
    Pa = 0.34
    wisp = cyl(folder, 0.010, 0.12)
    items = []
    for _ in range(16):
        r, a = R * math.sqrt(rnd.uniform(0.05, 1)), rnd.uniform(0, 2 * math.pi)
        ph, k = rnd.uniform(0, Pa), 0
        while ph + k * Pa + 0.12 <= za - zf - Pa:
            items.append((wisp, (0, 0, 1), (ax + r * math.cos(a), ay + r * math.sin(a), ph + k * Pa)))
            k += 1
    air = cluster(app, folder, f"AIR_{int((za - zf) * 1000)}_{int(R * 1000)}_16", RGB["air"], 0.22, items)
    doc.Activate()

    def mover(path, kind, **kw):
        occ = doc.Occurrences.AddWithTransform(path, 0, 0, 0, 0, 0, 0)
        saved["added"].append(occ)
        for a, v in (("Visible", False), ("CoordinateSystemsVisible", False)):
            try:
                setattr(occ, a, v)
            except Exception:
                pass
        return dict(occ=occ, kind=kind, on=False, **kw)
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            out["sprays"].append(mover(spray, "spinz", at=(x, y, zn), phase=rnd.uniform(0, 6.3),
                                       omega=math.radians(13 + 2 * ((i + j) % 3)), svc="water"))
    out["rain"] = mover(rain, "line", a=(0.0, 0.0, ftop), unit=(0, 0, -1), rot=(0, 0, 0), period=P, s=0.0,
                        speed=1.25 / fps, svc="water")
    out["air"] = mover(air, "line", a=(0.0, 0.0, zf - Pa), unit=(0, 0, 1), rot=(0, 0, 0), period=Pa, s=0.0,
                       speed=1.1 / fps, svc="air")
    out["bob"] = dict(occ=out["basin"], kind="bob", at=out["basin_at"], amp=0.004, phase=0.0,
                      omega=2 * math.pi * 0.5 / fps, on=False, svc="water")
    for o in out["pipes"] + [out["basin"]]:
        o.Visible = False
    out["extent"] = ((xr - 0.1, by0, bz0 - 0.2), (bx1 + 0.45, by1, za))
    say(f"props: {len(out['pipes'])} pipes / nozzles, basin, 9 sprays, rain through the fill, air out of the stack")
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


def animate_ct(asm=None, out_dir=None, log=print, fps=25, size=(1920, 1080), quick=False):
    asm = asm or (CT_LOCAL if os.path.exists(CT_LOCAL) else CT_STEP)
    local = not asm.lower().startswith(pa.CACHE_ROOT.lower())
    out_dir = out_dir or os.path.join(pa.OUT_ROOT, "COOLING TOWER WTT-CT-750 HD")
    T = (lambda s: max(0.12, s * 0.08)) if quick else (lambda s: s)

    def body(app, doc, path, folder, name, tops, units, mb, saved):
        say = log
        L = layout(units, mb)
        say(f"tower: casing {[round(v, 2) for v in pa._dims(L['body'])]} m, fill top {L['fill_top']:.2f}, "
            f"fan {len(L['fan'])} pieces (blades + hub, motor excluded), {len(L['fill'])} fill pieces, "
            f"{len(L['skins'])} casing / logo plates")
        props = build_props(app, doc, os.path.join(folder, "ANIMATION"), L, fps, saved, say)
        doc.Activate()
        movie = pa.Movie(app, doc, folder, name, fps, size, say)
        movie.preview = (960, 540)
        movie.mode, movie.legend = "system", ["water", "air"]
        whole = sa._union([mb, props["extent"]])
        b, inner, fb = L["body"], L["inner"], L["fanbox"]
        zone = ((inner[0][0], inner[0][1], L["fill_top"] - 0.1), (inner[1][0], inner[1][1], fb[1][2]))
        fillb = ((inner[0][0], inner[0][1], props["zw"]), (inner[1][0], inner[1][1], L["fill_top"] + 0.1))
        basin = ((b[0][0], b[0][1], b[0][2] - 0.2), (b[1][0] + 0.45, b[1][1], b[0][2] + 0.6))
        stackb = ((fb[0][0], fb[0][1], fb[0][2]), (fb[1][0], fb[1][1], L["top"] + 0.9))
        V = pa._view
        S = dict(out0=V(whole, -38, 18, 1.0), out1=V(whole, -18, 22, 0.92), glass=V(whole, 10, 24, 0.88),
                 fan0=V(fb, 30, 58, 1.9, floor=1.3), fan1=V(fb, 75, 52, 1.8, floor=1.3),
                 zone=V(zone, 120, 10, 1.05, floor=1.4), zone1=V(zone, 150, 14, 1.0, floor=1.4),
                 fill=V(fillb, 200, 6, 0.95, floor=1.4), fill1=V(fillb, 225, 10, 0.95, floor=1.4),
                 basin=V(basin, 300, 16, 1.0, floor=1.4), stack=V(stackb, 340, 18, 1.0, floor=1.4),
                 wide=V(mb, 380, 16, 0.95))   # the whole tower (stack to basin) fills the closing orbit
        spin = pa.Spinner(L["fan"], L["axis"], (0.0, 0.0, 1.0), 1.6, fps, say)
        full_step = spin.step
        spin.step = 0.0
        saved["spinners"].append(spin)
        movie.spinners.append(spin)

        def on(*movers):
            for m in movers:
                if m not in movie.streams:
                    movie.streams.append(m)
                m["on"] = True
                try:
                    m["occ"].Visible = True
                except Exception:
                    pass

        def ramp(i, n):
            spin.step = full_step * min(1.0, (i + 1) / n)

        movie.chapter("WTT cooling tower CT-750")
        movie.fly(S["out0"], S["out1"], T(3.0))
        movie.chapter("Casing in glass - the inside of the tower")
        _restyle(doc, L["skins"] + L["stack"], "WTT-GLASS-CT-SKIN", RGB["skin"], 0.16, saved)
        _restyle(doc, L["fill"], "WTT-GLASS-CT-FILL", RGB["fill"], 0.42, saved)
        for o in props["pipes"]:
            o.Visible = True
        movie.fly(S["out1"], S["glass"], T(2.0))
        movie.chapter("Fan: blades and hub turn - the motor stays")
        movie.fly(S["glass"], S["fan0"], T(2.5), ramp)
        spin.step = full_step
        movie.fly(S["fan0"], S["fan1"], T(2.5))
        movie.chapter("Hot water in - sprayed over the fill by 9 nozzles")
        on(*props["sprays"])
        movie.fly(S["fan1"], S["zone"], T(2.5))
        movie.fly(S["zone"], S["zone1"], T(2.0))
        movie.chapter("Water falls through the fill media - the air going up cools it")
        on(props["rain"], props["bob"])
        movie.fly(S["zone1"], S["fill"], T(2.5))
        movie.fly(S["fill"], S["fill1"], T(2.0))
        movie.chapter("Cooled water collects in the basin and leaves")
        movie.fly(S["fill1"], S["basin"], T(3.0))
        movie.chapter("Warm moist air leaves through the fan stack")
        on(props["air"])
        movie.fly(S["basin"], S["stack"], T(3.0))
        movie.chapter("Cooling tower in operation")
        movie.fly(S["stack"], S["wide"], T(2.0))
        w = S["wide"]
        movie.fly(w, w[:4] + (w[4] + 2 * math.pi, w[5]), T(10.0))
        return movie

    log(f"cooling tower animation of {os.path.basename(asm)} ({size[0]} x {size[1]}, {fps} fps)")
    return pa._run(asm, out_dir, log, fps, size, body, local)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("asm", nargs="?")
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    size = tuple(int(v) for v in a.size.lower().split("x"))
    r = animate_ct(a.asm, fps=a.fps, size=size, quick=a.quick)
    print(json.dumps({k: r[k] for k in ("frames", "wmv", "chapters", "out_dir")}, indent=1))


if __name__ == "__main__":
    main()
