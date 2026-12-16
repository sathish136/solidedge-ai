"""Operator and HMI for the RO skid clips.

* Operator: a jointed figure (WTT coverall, orange hi-vis vest, white helmet) built from revolved capsule / sphere
  parts and boxes; every frame each piece is put by forward kinematics (walk cycle, turn, right-arm IK reach and press)
* HMI: bezel + screen on the control panel door; each HMI page is a PIL picture used as a face-style texture
  (TextureUnits 2 fits the picture to the face; Solid Edge lays it a quarter turn clockwise, so pages are drawn
  upright and turned 90 deg anticlockwise before saving)
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont
import win32com.client

import se_common as se
import se_animate as sa
import se_tanks
from ct_animate import Part, box, place, _parts

COL = dict(suit=(0.10, 0.16, 0.33), vest=(0.95, 0.44, 0.13), strip=(0.86, 0.87, 0.88), skin=(0.80, 0.60, 0.47),
           helmet=(0.97, 0.97, 0.95), boot=(0.07, 0.07, 0.08), visor=(0.05, 0.06, 0.08))
Z = (0.0, 0.0, 1.0)


def _add(*vs):
    return tuple(sum(v[i] for v in vs) for i in range(3))


def _mul(v, k):
    return tuple(c * k for c in v)


def _dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(v):
    n = math.sqrt(_dot(v, v)) or 1.0
    return _mul(v, 1 / n)


def _lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


# ------------------------------------------------------------------ parts
def _profile(part, elems):
    """closed sketch of lines ("L", p0, p1) and anticlockwise arcs ("A", centre, start, end), each starting where
    the one before ends (keypoint relations close it); the last element is the axis line on x = 0"""
    prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(1))
    made = []
    for e in elems:
        if e[0] == "L":
            made.append(("L", prof.Lines2d.AddBy2Points(*e[1], *e[2])))
        else:
            made.append(("A", prof.Arcs2d.AddByCenterStartEnd(*e[1], *e[2], *e[3])))
    rel = prof.Relations2d
    for i, (k, g) in enumerate(made):                 # line start / end = 0 / 1, arc start / end = 1 / 2
        k2, g2 = made[(i + 1) % len(made)]
        rel.AddKeypoint(g, 1 if k == "L" else 2, g2, 0 if k2 == "L" else 1, True)
    axis = prof.SetAxisOfRevolution(made[-1][1])
    if prof.End(se.IG_PROFILE_CLOSED) != 0:
        raise RuntimeError("operator profile is not closed")
    for side in (se_tanks.IG_RIGHT, se_tanks.IG_LEFT):
        try:
            part.Models.AddFiniteRevolvedProtrusion(1, [prof], axis, side, 2 * math.pi)
            return
        except Exception:                             # noqa: PERF203 - one of the two sides is accepted
            continue
    raise RuntimeError("operator revolve failed")


def lathe(folder, name, elems):
    """revolved part from a profile (x = radius, y = height); p.ax = the revolve axis.  Arcs, not polylines:
    a polyline profile shows every facet edge as a stripe in the shaded view"""
    path = os.path.join(folder, f"OP2_{name}.par")
    if path not in _parts:
        if not os.path.exists(path):
            app = se.connect()
            part = app.Documents.Add("SolidEdge.PartDocument", se.TEMPLATES["part"])
            try:
                part.ModelingMode = se.SE_MODE_ORDERED
                _profile(part, elems)
                se.save_as_retry(part, path)
            finally:
                part.Close(False)
        p = Part(path)
        p.ax = max(range(3), key=lambda i: abs(p.lo[i] + p.hi[i]))
        _parts[path] = p
    return _parts[path]


def capsule(folder, r0, r1, L):
    """joint ball r0 at the origin, tapering to a ball r1 at L along the axis"""
    q = lambda x: int(round(x * 1000))                # noqa: E731
    return lathe(folder, f"CAP_{q(r0)}_{q(r1)}_{q(L)}",
                 [("A", (0, 0), (0, -r0), (r0, 0)), ("L", (r0, 0), (r1, L)), ("A", (0, L), (r1, L), (0, L + r1)),
                  ("L", (0, L + r1), (0, -r0))])


def ball(folder, r, name):
    """sphere with its bottom at the origin"""
    return lathe(folder, name, [("A", (0, r), (0, 0), (0, 2 * r)), ("L", (0, 2 * r), (0, 0))])


def helmet_part(folder, r=0.112, brim=0.128):
    return lathe(folder, "HELMET", [("L", (0, 0), (brim, 0)), ("L", (brim, 0), (brim, 0.012)), ("L", (brim, 0.012), (r, 0.016)),
                                    ("A", (0, 0.016), (r, 0.016), (0, 0.016 + r)), ("L", (0, 0.016 + r), (0, 0))])


def orient(p, origin, d):
    """matrix laying a revolved part's axis along d with its profile origin at origin"""
    d = _unit(d)
    q = _unit(_cross(d, Z) if abs(d[2]) < 0.95 else _cross(d, (1.0, 0.0, 0.0)))
    rows = [None] * 3
    rows[p.ax], rows[(p.ax + 1) % 3], rows[(p.ax + 2) % 3] = d, q, _cross(d, q)
    return [*rows[0], 0, *rows[1], 0, *rows[2], 0, *origin, 1]


def frame_box(p, c, ex, ey, ez):
    """matrix putting a box part's centre at c with its local X / Y / Z along ex / ey / ez"""
    lc = [(p.lo[i] + p.hi[i]) / 2 for i in range(3)]
    t = tuple(c[i] - (lc[0] * ex[i] + lc[1] * ey[i] + lc[2] * ez[i]) for i in range(3))
    return [*ex, 0, *ey, 0, *ez, 0, *t, 1]


# ------------------------------------------------------------------ the operator
class Operator:
    """jointed figure on a floor at height floor; heading = facing direction (unit, horizontal).  Actions are queued
    (walk / turn / reach / press / hold / lower) and run one frame per tick()"""
    HIP, ANK, THIGH, SHIN, UARM, FARM, HAND = 0.92, 0.085, 0.42, 0.415, 0.29, 0.26, 0.10

    def __init__(self, doc, folder, pos, heading, floor, saved, fps):
        self.doc, self.fps = doc, fps
        self.P, self.f, self.floor = (pos[0], pos[1], floor), _unit((heading[0], heading[1], 0.0)), floor
        self.legs = dict(L=(0.0, 0.08), R=(0.0, 0.08))     # hip pitch (forward +), knee flex
        self.arms = dict(L=(0.05, 0.22), R=(0.05, 0.22))   # shoulder pitch (forward +), elbow flex
        self.ik, self.ik_w = None, 0.0                     # right hand target (world) and its weight
        self.queue, self.cur = [], None
        st = {k: sa._style(doc, f"WTT-OPERATOR-{k.upper()}", rgb) for k, rgb in COL.items()}
        P = dict(thigh=capsule(folder, 0.075, 0.058, self.THIGH), shin=capsule(folder, 0.056, 0.043, self.SHIN),
                 uarm=capsule(folder, 0.052, 0.043, self.UARM), farm=capsule(folder, 0.043, 0.035, self.FARM),
                 hand=capsule(folder, 0.040, 0.034, 0.06), neck=capsule(folder, 0.050, 0.048, 0.07),
                 shoulders=capsule(folder, 0.078, 0.078, 0.40), head=ball(folder, 0.10, "HEAD"), helmet=helmet_part(folder),
                 visor=box(folder, (0.13, 0.035, 0.04)), badge=box(folder, (0.10, 0.006, 0.06)),
                 foot=box(folder, (0.105, 0.27, 0.075)), pelvis=box(folder, (0.33, 0.21, 0.17)),
                 torso=box(folder, (0.36, 0.21, 0.46)), vest=box(folder, (0.372, 0.222, 0.30)),
                 strip=box(folder, (0.376, 0.226, 0.028)), peak=box(folder, (0.13, 0.07, 0.012)))
        self.parts = P
        spec = [("thighL", "thigh", "suit"), ("thighR", "thigh", "suit"), ("shinL", "shin", "suit"), ("shinR", "shin", "suit"),
                ("footL", "foot", "boot"), ("footR", "foot", "boot"), ("pelvis", "pelvis", "suit"), ("torso", "torso", "suit"),
                ("vest", "vest", "vest"), ("strip1", "strip", "strip"), ("strip2", "strip", "strip"),
                ("shoulders", "shoulders", "suit"), ("neck", "neck", "skin"), ("head", "head", "skin"),
                ("helmet", "helmet", "helmet"), ("peak", "peak", "helmet"), ("visor", "visor", "visor"),
                ("badge", "badge", "helmet"),
                ("uarmL", "uarm", "suit"), ("uarmR", "uarm", "suit"), ("farmL", "farm", "suit"), ("farmR", "farm", "suit"),
                ("handL", "hand", "skin"), ("handR", "hand", "skin")]
        doc.Activate()
        self.occ = {}
        mats = self._pose()
        for name, pk, sk in spec:
            self.occ[name] = place(doc, P[pk], mats[name], st[sk], saved)

    # -- kinematics
    def _arm_fk(self, side, S, r, f, u):
        s, e = self.arms[side]
        out = 0.10 if side == "R" else -0.10
        d1 = _unit(_add(_mul(u, -math.cos(s)), _mul(f, math.sin(s)), _mul(r, out)))
        d2 = _unit(_add(_mul(u, -math.cos(s + e)), _mul(f, math.sin(s + e)), _mul(r, out * 0.6)))
        return d1, d2

    def _arm_ik(self, S, T, r, u):
        a, b = self.UARM, self.FARM
        v = _add(T, _mul(S, -1))
        d = min(max(math.sqrt(_dot(v, v)), 0.08), a + b - 0.005)
        n = _unit(v)
        hint = _add(_mul(r, 0.7), _mul(u, -0.7))           # elbow out and down
        m = _unit(_add(hint, _mul(n, -_dot(hint, n))))
        ca = max(-1.0, min(1.0, (a * a + d * d - b * b) / (2 * a * d)))
        E = _add(S, _mul(n, a * ca), _mul(m, a * math.sqrt(1 - ca * ca)))
        return _unit(_add(E, _mul(S, -1))), _unit(_add(_add(S, _mul(n, d)), _mul(E, -1)))

    def _pose(self):
        f, u = self.f, Z
        r = _unit(_cross(f, u))
        rel = {k: -self.THIGH * math.cos(a) - self.SHIN * math.cos(a - kn) for k, (a, kn) in self.legs.items()}
        hip_z = self.ANK - min(rel.values())
        dz = hip_z - self.HIP
        P = self.P

        def W(rr, ff, uu):
            return _add(P, _mul(r, rr), _mul(f, ff), _mul(u, uu))
        M, Pt = {}, self.parts
        for side, sx in (("L", -0.095), ("R", 0.095)):
            a, kn = self.legs[side]
            hip = W(sx, 0.0, hip_z)
            d1 = _unit(_add(_mul(u, -math.cos(a)), _mul(f, math.sin(a))))
            knee = _add(hip, _mul(d1, self.THIGH))
            d2 = _unit(_add(_mul(u, -math.cos(a - kn)), _mul(f, math.sin(a - kn))))
            ank = _add(knee, _mul(d2, self.SHIN))
            M["thigh" + side] = orient(Pt["thigh"], hip, d1)
            M["shin" + side] = orient(Pt["shin"], knee, d2)
            M["foot" + side] = frame_box(Pt["foot"], _add(ank, _mul(f, 0.055), _mul(u, -0.047)), r, f, u)
        M["pelvis"] = frame_box(Pt["pelvis"], W(0, 0, 0.95 + dz), r, f, u)
        M["torso"] = frame_box(Pt["torso"], W(0, 0, 1.25 + dz), r, f, u)
        M["vest"] = frame_box(Pt["vest"], W(0, 0, 1.31 + dz), r, f, u)
        M["strip1"] = frame_box(Pt["strip"], W(0, 0, 1.21 + dz), r, f, u)
        M["strip2"] = frame_box(Pt["strip"], W(0, 0, 1.37 + dz), r, f, u)
        M["shoulders"] = orient(Pt["shoulders"], W(-0.20, 0, 1.44 + dz), r)
        M["neck"] = orient(Pt["neck"], W(0, 0, 1.47 + dz), u)
        M["head"] = orient(Pt["head"], W(0, 0.01, 1.53 + dz), u)
        M["helmet"] = orient(Pt["helmet"], W(0, 0.0, 1.645 + dz), u)
        M["peak"] = frame_box(Pt["peak"], W(0, 0.15, 1.651 + dz), r, f, u)
        M["visor"] = frame_box(Pt["visor"], W(0, 0.095, 1.615 + dz), r, f, u)       # safety glasses: shows the front
        M["badge"] = frame_box(Pt["badge"], W(-0.09, 0.113, 1.37 + dz), r, f, u)
        for side, sx in (("L", -0.20), ("R", 0.20)):
            S = W(sx, 0.0, 1.44 + dz)
            d1, d2 = self._arm_fk(side, S, r, f, u)
            if side == "R" and self.ik is not None and self.ik_w > 0:
                wrist_fk = _add(S, _mul(d1, self.UARM), _mul(d2, self.FARM))
                T = _lerp(wrist_fk, self.ik, self.ik_w)
                d1, d2 = self._arm_ik(S, T, r, u)
            E = _add(S, _mul(d1, self.UARM))
            Wr = _add(E, _mul(d2, self.FARM))
            M["uarm" + side] = orient(Pt["uarm"], S, d1)
            M["farm" + side] = orient(Pt["farm"], E, d2)
            M["hand" + side] = orient(Pt["hand"], Wr, d2)
        self.shoulder_r = W(0.20, 0.0, 1.44 + dz)
        return M

    def apply(self):
        for name, m in self._pose().items():
            try:
                self.occ[name].PutMatrix(m, True)
            except Exception:
                pass

    # -- actions (generators, one frame per step)
    def _n(self, seconds):
        return max(1, int(round(self.fps * seconds)))

    def walk(self, to, seconds, stride=1.3, swing=0.38):
        def go():
            p0 = self.P
            to3 = (to[0], to[1], self.floor)
            dist = math.dist(p0, to3)
            self.f = _unit(_add(to3, _mul(p0, -1)))
            n = self._n(seconds)
            for i in range(1, n + 1):
                t = sa._ease(i / n) * 0.35 + (i / n) * 0.65            # gentle start and stop
                s = dist * t
                self.P = _lerp(p0, to3, t)
                ph = 2 * math.pi * s / stride
                amp = min(1.0, s / 0.35, (dist - s) / 0.35) ** 0.6 if dist > 0 else 0.0
                for side, sh in (("R", 0.0), ("L", math.pi)):
                    q = ph + sh
                    self.legs[side] = (swing * amp * math.sin(q), 0.08 + 0.95 * amp * max(0.0, math.cos(q)) ** 2)
                self.arms["R"] = (0.05 - 0.32 * amp * math.sin(ph), 0.25 + 0.15 * amp)
                self.arms["L"] = (0.05 + 0.32 * amp * math.sin(ph), 0.25 + 0.15 * amp)
                yield
        self.queue.append(go)

    def turn(self, heading, seconds):
        def go():
            a0 = math.atan2(self.f[1], self.f[0])
            a1 = math.atan2(heading[1], heading[0])
            da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
            n = self._n(seconds)
            for i in range(1, n + 1):
                a = a0 + da * sa._ease(i / n)
                self.f = (math.cos(a), math.sin(a), 0.0)
                q = 2 * math.pi * i / n                                 # two small steps on the spot
                for side, sh in (("R", 0.0), ("L", math.pi)):
                    self.legs[side] = (0.10 * math.sin(q + sh) * math.sin(math.pi * i / n), 0.08 + 0.35 * max(0.0, math.sin(q + sh)) * math.sin(math.pi * i / n))
                yield
            self.legs = dict(L=(0.0, 0.08), R=(0.0, 0.08))
        self.queue.append(go)

    def reach(self, target, seconds, wrist_back=None):
        def go():
            back = self.HAND if wrist_back is None else wrist_back
            n = self._n(seconds)
            for i in range(1, n + 1):
                tip = target
                self.ik = _add(tip, _mul(_unit(_add(tip, _mul(self.shoulder_r, -1))), -back))
                self.ik_w = sa._ease(i / n)
                yield
        self.queue.append(go)

    def press(self, normal, depth, seconds, on_press=None):
        """push the reached point depth into the screen (against normal) and back; on_press() at the bottom"""
        def go():
            base = self.ik
            n = self._n(seconds)
            for i in range(1, n + 1):
                k = math.sin(math.pi * i / n)
                self.ik = _add(base, _mul(normal, -depth * k))
                if on_press and i == n // 2:
                    on_press()
                yield
            self.ik = base
        self.queue.append(go)

    def hold(self, seconds, then=None):
        def go():
            for _ in range(self._n(seconds)):
                yield
            if then:
                then()
        self.queue.append(go)

    def lower(self, seconds):
        def go():
            n = self._n(seconds)
            for i in range(1, n + 1):
                self.ik_w = 1 - sa._ease(i / n)
                yield
            self.ik, self.ik_w = None, 0.0
        self.queue.append(go)

    def tick(self):
        while True:
            if self.cur is None:
                if not self.queue:
                    return
                self.cur = self.queue.pop(0)()
            try:
                next(self.cur)
                break
            except StopIteration:
                self.cur = None
        self.apply()


# ------------------------------------------------------------------ HMI
PX = (1360, 960)
SV = dict(feed=(31, 189, 61), hp=(0, 117, 41), rej=(235, 26, 20), perm=(20, 97, 245))
GREY, DARK, NAVY, ORANGE = (88, 96, 110), (16, 22, 34), (15, 45, 105), (242, 111, 33)


def _font(size, bold=False):
    for f in (("segoeuib.ttf" if bold else "segoeui.ttf"), ("arialbd.ttf" if bold else "arial.ttf")):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def hmi_page(path, on, status, clock, pt, fm, pressed=False, title="RO SKID", site="SACHIN CETP 25 MLD"):
    """one HMI page: header, 4-stage mimic (lines coloured by service when running), values, status bar,
    START / STOP buttons.  on = set of running keys"""
    W, H = PX
    im = Image.new("RGB", PX, DARK)
    dr = ImageDraw.Draw(im)
    F = dict(h=_font(46, True), m=_font(30, True), s=_font(24), sb=_font(24, True), v=_font(28, True), b=_font(44, True))
    dr.rectangle((0, 0, W, 96), fill=NAVY)
    dr.rectangle((0, 96, W, 102), fill=ORANGE)
    dr.rounded_rectangle((18, 14, 138, 82), 10, fill=ORANGE)
    dr.text((78, 48), "WTT", font=F["h"], fill="white", anchor="mm")
    dr.text((160, 48), f"{title}  |  {site}", font=F["m"], fill="white", anchor="lm")
    dr.rounded_rectangle((1040, 26, 1150, 70), 22, fill=(31, 160, 61))
    dr.text((1095, 48), "AUTO", font=F["sb"], fill="white", anchor="mm")
    dr.text((1340, 48), clock, font=F["m"], fill="white", anchor="rm")
    dr.text((24, 128), "RO OVERVIEW", font=F["m"], fill=(200, 208, 222), anchor="lm")

    def col(key, svc):
        return SV[svc] if key in on else GREY

    def line(pts, key, svc, w=9):
        dr.line(pts, fill=col(key, svc), width=w, joint="curve")

    def tag(x, y, label, val, unit, key):
        txt = f"{val:.1f} {unit}" if key in on else f"--.- {unit}"
        dr.rounded_rectangle((x, y, x + 150, y + 62), 8, fill=(8, 12, 20), outline=(70, 80, 96), width=2)
        dr.text((x + 8, y + 16), label, font=_font(18, True), fill=(160, 170, 186), anchor="lm")
        dr.text((x + 142, y + 44), txt, font=F["sb"], fill=(255, 186, 40) if key in on else (110, 118, 130), anchor="rm")

    def pump(cx, cy, key, r=28):
        run = key in on
        dr.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(31, 160, 61) if run else (60, 66, 78), outline="white", width=3)
        dr.polygon([(cx - r * 0.45, cy - r * 0.55), (cx - r * 0.45, cy + r * 0.55), (cx + r * 0.6, cy)], fill="white")

    def stage(x0, y0, x1, y1, n, label, key, inlet):
        run = key in on
        dr.rounded_rectangle((x0, y0, x1, y1), 10, fill=(24, 32, 48), outline=(200, 208, 222) if run else GREY, width=3)
        rows = max(2, min(6, n // 6 + 1))
        for j in range(rows):
            y = y0 + (j + 0.5) * (y1 - y0) / rows
            xm = (x0 + x1) / 2
            if run:
                dr.line((x0 + 14, y, xm, y), fill=SV[inlet], width=10)
                dr.line((xm, y, x1 - 14, y), fill=SV["rej"], width=10)
                dr.line((x0 + 14, y, x1 - 14, y), fill=SV["perm"], width=3)
            else:
                dr.line((x0 + 14, y, x1 - 14, y), fill=(70, 78, 92), width=10)
        dr.text(((x0 + x1) / 2, y0 - 22), label, font=F["sb"], fill="white" if run else (150, 158, 170), anchor="mm")
        dr.text(((x0 + x1) / 2, y1 + 20), f"{n} PV", font=F["s"], fill=(170, 178, 190), anchor="mm")
    # feed and HP pumps
    line([(20, 330), (118, 330)], "in", "feed")
    dr.text((24, 296), "FEED", font=F["sb"], fill="white", anchor="lm")
    for k, (cx, cy) in enumerate([(150, 290), (220, 290), (150, 370), (220, 370)]):
        pump(cx, cy, "hp", 26)
    dr.text((185, 418), "HP PUMPS", font=_font(18, True), fill=(170, 178, 190), anchor="mm")
    line([(252, 330), (300, 330)], "hp", "hp")
    st = [(300, 210, 470, 450, 41, "STAGE 1", "ves1", "feed"), (590, 270, 730, 450, 19, "STAGE 2", "ves2", "rej"),
          (850, 320, 970, 450, 9, "STAGE 3", "ves3", "rej"), (1090, 350, 1190, 450, 5, "STAGE 4", "ves4", "rej")]
    boost = [(530, 430, "st2"), (790, 430, "st3"), (1030, 430, "st4")]
    rej = ["rej1", "rej2", "rej3"]
    for i, (x0, y0, x1, y1, n, lab, key, inl) in enumerate(st):
        stage(x0, y0, x1, y1, n, lab, key, inl)
        if i < 3:
            line([(x1, 430), (boost[i][0] - 28, 430)], rej[i], "rej")
            pump(boost[i][0], boost[i][1], boost[i][2], 24)
            line([(boost[i][0] + 26, 430), (st[i + 1][0], 430)], boost[i][2], "rej")
    line([(1190, 430), (1340, 430)], "drain", "rej")
    dr.text((1336, 400), "REJECT", font=F["sb"], fill="white", anchor="rm")
    # permeate drops and header
    for i, (x0, y0, x1, y1, *_r) in enumerate(st):
        xm = (x0 + x1) / 2
        line([(xm, y1 + 36), (xm, 610)], f"perm{i + 1}", "perm", 7)
    line([(385, 610), (1340, 610)], "header", "perm", 9)
    dr.text((1336, 640), "PERMEATE", font=F["sb"], fill="white", anchor="rm")
    tag(40, 470, "PT HP PUMP", pt.get("hp", 0.0), "bar", "hp")
    tag(470, 470, "PT STAGE 2", pt.get("st2", 0.0), "bar", "st2")
    tag(730, 480, "PT STAGE 3", pt.get("st3", 0.0), "bar", "st3")
    tag(1190, 470, "PT REJECT", pt.get("drain", 0.0), "bar", "drain")
    tag(1060, 640, "FT PERMEATE", fm.get("header", 0.0), "m3/h", "header")
    for i in range(4):
        tag(250 + i * 200, 640, f"FT STAGE {i + 1}", fm.get(f"perm{i + 1}", 0.0), "m3/h", f"perm{i + 1}")
    # status bar and buttons
    dr.rectangle((0, 730, W, H), fill=(10, 14, 24))
    dr.rectangle((0, 730, W, 734), fill=(50, 60, 78))
    dr.text((30, 790), "STATUS", font=F["sb"], fill=(150, 158, 170), anchor="lm")
    dr.text((30, 840), status, font=_font(34, True), fill="white", anchor="lm")
    for i in range(4):
        k = f"ves{i + 1}"
        dr.rounded_rectangle((30 + i * 150, 885, 166 + i * 150, 935), 12, fill=(31, 160, 61) if k in on else (48, 54, 66))
        dr.text((98 + i * 150, 910), f"STAGE {i + 1}", font=_font(20, True), fill="white", anchor="mm")
    sx0, sy0, sx1, sy1 = START_PX
    dr.rounded_rectangle((sx0, sy0, sx1, sy1), 18, fill=(20, 120, 45) if pressed else (31, 189, 61),
                         outline="white" if pressed else (180, 240, 190), width=6 if pressed else 3)
    dr.text(((sx0 + sx1) / 2, (sy0 + sy1) / 2), "START", font=F["b"], fill="white", anchor="mm")
    dr.rounded_rectangle((1180, 790, 1340, 930), 18, fill=(200, 30, 26), outline=(250, 170, 160), width=3)
    dr.text((1260, 860), "STOP", font=F["b"], fill="white", anchor="mm")
    im.rotate(90, expand=True).save(path)
    return path


START_PX = (990, 790, 1160, 930)


class HMI:
    """HMI on a panel door: door = panel box, n = door normal (unit, world, towards the operator).  The screen is
    W x H m in a dark bezel; page(name) shows that page (a textured face style per page)"""
    SW, SH = 0.34, 0.24

    def __init__(self, doc, folder, door_box, n, saved, pages, up=2, top_gap=0.02):
        self.doc = doc
        self.n = n
        u = [0.0, 0.0, 0.0]
        u[up] = 1.0
        self.u = tuple(u)
        self.r = _cross(self.u, n)                      # the viewer's right (viewer looks along -n)
        lo, hi = door_box
        c = [(lo[i] + hi[i]) / 2 for i in range(3)]
        nax = max(range(3), key=lambda i: abs(n[i]))
        face = hi[nax] if n[nax] > 0 else lo[nax]
        bw, bh, bd = self.SW + 0.06, self.SH + 0.06, 0.03
        c[up] = hi[up] - top_gap - bh / 2
        c[nax] = face
        self.c_door = tuple(c)
        st_bez = sa._style(doc, "WTT-HMI-BEZEL", (0.16, 0.17, 0.19))
        st_lamp_off = sa._style(doc, "WTT-HMI-LAMP-OFF", (0.30, 0.32, 0.34))
        self.st_run = sa._style(doc, "WTT-HMI-LAMP-RUN", (0.10, 0.95, 0.25))
        st_pow = sa._style(doc, "WTT-HMI-LAMP-POWER", (1.0, 0.75, 0.10))
        ez = self.u
        ey = _mul(n, -1)
        ex = self.r
        bez = box(folder, (bw, bd, bh))
        place(doc, bez, frame_box(bez, _add(self.c_door, _mul(n, bd / 2)), ex, ey, ez), st_bez, saved)
        scr = box(folder, (self.SW, 0.004, self.SH))
        self.c = _add(self.c_door, _mul(n, bd + 0.002))
        self.styles = {}
        for name, path in pages.items():
            s = sa._style(doc, f"WTT-HMI-PAGE-{name.upper()}", (1.0, 1.0, 1.0))
            st = self._style_obj(s)
            st.TextureFileName = path
            st.TextureUnits = 2
            st.TextureScaleX, st.TextureScaleY = 1.0, 1.0
            try:
                st.EmissionRed, st.EmissionGreen, st.EmissionBlue = 0.45, 0.45, 0.45
            except Exception:
                pass
            self.styles[name] = s
        first = next(iter(pages))
        self.screen = place(doc, scr, frame_box(scr, self.c, ex, ey, ez), self.styles[first], saved)
        lamp = ball(folder, 0.016, "LAMP")
        y_l = self.c_door[up] - bh / 2 - 0.045
        lp = list(self.c_door)
        lp[up] = y_l
        self.lamp_run = place(doc, lamp, orient(lamp, _add(tuple(lp), _mul(ex, -0.06)), n), st_lamp_off, saved)
        place(doc, lamp, orient(lamp, _add(tuple(lp), _mul(ex, -0.13)), n), st_pow, saved)
        self.cur = first

    def _style_obj(self, name):
        fs = self.doc.FaceStyles
        for i in range(1, fs.Count + 1):
            s = win32com.client.dynamic.Dispatch(fs.Item(i)._oleobj_)
            if s.StyleName == name:
                return s
        raise KeyError(name)

    def at(self, px, py, out=0.004):
        """world point of a pixel on the (upright) page"""
        return _add(self.c, _mul(self.r, (px / PX[0] - 0.5) * self.SW), _mul(self.u, (0.5 - py / PX[1]) * self.SH),
                    _mul(self.n, out))

    def start_button(self):
        x0, y0, x1, y1 = START_PX
        return self.at((x0 + x1) / 2, (y0 + y1) / 2)

    def page(self, name):
        if name == self.cur or name not in self.styles:
            return
        try:
            self.screen.Style = self.styles[name]
            self.cur = name
        except Exception:
            pass

    def run_lamp(self):
        try:
            self.lamp_run.Style = self.st_run
        except Exception:
            pass


def ro_pages(folder, pt, fm):
    """the start-up pages of the 4-stage RO, in order"""
    steps = [("ready", set(), "READY - AUTO MODE - PRESS START", "10:24:02", False),
             ("pressed", set(), "START COMMAND - HP PUMPS STARTING", "10:24:09", True),
             ("s1", {"in", "hp", "ves1", "perm1"}, "STAGE 1 ON LINE", "10:24:16", False),
             ("s2", {"rej1", "st2", "ves2", "perm2"}, "STAGE 2 ON LINE - BOOSTER HPP02 RUNNING", "10:24:31", False),
             ("s3", {"rej2", "st3", "ves3", "perm3"}, "STAGE 3 ON LINE - BOOSTER HPP03 RUNNING", "10:24:44", False),
             ("s4", {"rej3", "st4", "ves4", "perm4"}, "STAGE 4 ON LINE - BOOSTER HPP04 RUNNING", "10:24:58", False),
             ("all", {"drain", "header"}, "ALL 4 STAGES ON LINE - PERMEATE TO STORAGE", "10:25:20", False)]
    on, out = set(), {}
    for name, add, status, clock, pressed in steps:
        on |= add
        out[name] = hmi_page(os.path.join(folder, f"HMI_{name}.png"), set(on), status, clock, pt, fm, pressed)
    return out
