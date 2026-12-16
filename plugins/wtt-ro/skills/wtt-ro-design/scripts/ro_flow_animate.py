"""RO plant in operation - an HD clip of one of WTT's own RO skids (default: Bhilwara Spinners WTT-0447, the user's
reference "old design"; Y is up in that file).

    python -I ro_flow_animate.py [assembly] [--fps 25] [--size 1920x1080] [--quick]

What runs:
* water in every service line as moving streaks inside glass-tinted pipes, in the WTT P&ID colours (feed green -
  HP feed a deeper green, reject / concentrate red, permeate blue) - direction from where each line has to go
  (feed -> cartridge filter -> HP pump -> stage 1 -> stage 2 pump -> stage 2 -> booster modules -> stages 3 / 4 ->
  needle valve -> drain; permeate -> flow meters -> header), not from the drawing order
* stage by stage: WTT-0447 is 10:4:2:2 - each stage's vessels start when its feed line runs.  Vessels in glass:
  stage 1 feed green turning red (concentrate) along the length, stages 2-4 red, permeate blue in the centre tube
* butterfly valves (Bene Inox, pneumatic actuator) open before their line runs: the yellow position indicator on
  the actuator turns 90 deg from across the pipe to along it, the actuator goes from red (shut) to green (open)
* HP pumps and BM boosters: the pump sleeve / shell in glass and the impeller stack turning inside it (gold vanes,
  one cyan vane a stage so the turning reads), shaft and coupling turning in the motor-stool window
* every EMFM: a digital read-out mounted on the meter head; every PI/PT: one on top of it - 00.0 until its line
  starts, then the reading climbs and flickers (values are illustrative: m3/h on green displays, bar on amber)
* the camera goes step by step, close: feed meter, cartridge filter, HP pump, vessel feed ends, vessels, boosters,
  each permeate meter, then an orbit
CIP lines stay idle.  Props live in <out>\\ANIMATION and are deleted again; the model is never saved.
"""
import json
import math
import os
import random
import re
import shutil
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402
import se_animate as sa  # noqa: E402
import plant_animate as pa  # noqa: E402
from ct_animate import box, cyl, cluster, place, _restyle  # noqa: E402

RO_447 = r"\\10.15.5.57\Design share\PRASATH\WTT_0447-BILWARA SPINNERS\WTT-0447-RO-WITH-CIP-REV10\wtt-0447-300-00-00-00_asm.asm"

SVC = {   # WTT P&ID colours (feed green, permeate blue, reject red)
    "feed": ((0.12, 0.74, 0.24), (0.74, 0.95, 0.76), 0.9),    # streak colour, pipe tint, m/s
    "hp": ((0.00, 0.46, 0.16), (0.62, 0.86, 0.66), 1.3),
    "rej": ((0.92, 0.10, 0.08), (1.00, 0.70, 0.68), 1.1),
    "perm": ((0.08, 0.38, 0.96), (0.70, 0.80, 1.00), 0.8),
}
# pipe path (XpresRoute name + 4-digit number) -> service, the step it starts in, and where the water has to end
# up / come from.  WTT-0447: stage 1 reject -> 2nd-stage pump -> stage 2; stage 2 reject -> BM 17-22R -> stage 3;
# stage 3 reject -> BM 17-38R -> stage 4; stage 4 reject -> needle valve -> drain
PATHS = [(r"^FED_TO_FIL", "feed", "in", "to", "cf"), (r"^FITER_TO_HPPUMP", "feed", "cf", "to", "hpp1"),
         (r"^RO1S_FEED|^BI2AS1", "hp", "hp", "from", "hpp1"), (r"^R0?1_PER", "perm", "perm1", "to", "emfm"),
         (r"^RO1_REJECT", "rej", "rej1", "to", "hpp2"), (r"^RO2_STAGE_2_FEED", "rej", "st2", "from", "hpp2"),
         (r"^RO2_PER", "perm", "perm2", "to", "emfm"),
         (r"^RO3_FEED_L|^RO2_R1", "rej", "rej2", "to", "bm1"), (r"^RO3_FEED_\d", "rej", "st3", "from", "bm1"),
         (r"^RO3_PER", "perm", "perm3", "to", "emfm"),
         (r"^RO3_R_", "rej", "rej3", "to", "bm0"), (r"^RO4_F", "rej", "st4", "from", "bm0"),
         (r"^PER_RO4|^RO4_PER", "perm", "perm4", "to", "emfm"),
         (r"^RO4_RE|^BNV", "rej", "drain", "to", "needle"), (r"^REDG", "rej", "drain", "from", "needle"),
         (r"^PERMEAT_H|^PER_B", "perm", "header", "from", "emfm")]
# illustrative read-outs: bar on the PT of each line, m3/h on the flow meters
PT_BAR = {"in": 2.4, "cf": 1.8, "hp": 12.6, "rej1": 11.6, "st2": 14.2, "rej2": 13.1, "st3": 15.0, "rej3": 14.1,
          "st4": 15.8, "drain": 14.6, "header": 1.2, "perm1": 1.2, "perm2": 1.1, "perm3": 1.0, "perm4": 0.9}
FM_M3H = {"in": 24.6, "perm1": 6.8, "perm2": 4.2, "perm3": 2.1, "perm4": 1.3}
DIGITS = {0: "abcdef", 1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc", 5: "afgcd", 6: "afgedc", 7: "abc", 8: "abcdefg", 9: "abfgcd"}
MOTOR = r"SIEMENS|MOTOR|\bABB\b|\bWEG\b|CROMPTON|KIRLOSKAR|HAVELLS"


# ------------------------------------------------------------------ camera with Y up (the WTT-0447 file)
class CamY:
    """(target x, y, z, distance, yaw, pitch); Y up, yaw 0 = looking from -Z (the skid front, where the EMFMs are)"""

    def __init__(self, v):
        self.v, self.st = v, None

    def put(self, st):
        tx, ty, tz, d, yaw, pitch = st
        eye = (tx + d * math.cos(pitch) * math.sin(yaw), ty + d * math.sin(pitch), tz - d * math.cos(pitch) * math.cos(yaw))
        f = [t - e for t, e in zip((tx, ty, tz), eye)]
        n = math.sqrt(sum(c * c for c in f)) or 1.0
        f = [c / n for c in f]
        up = [0.0 - f[1] * f[0], 1.0 - f[1] * f[1], 0.0 - f[1] * f[2]]
        m = math.sqrt(sum(c * c for c in up)) or 1.0
        self.v.SetCamera(*eye, tx, ty, tz, *(c / m for c in up), True, sa.FOV)
        self.st = st


def viewY(b, yaw, pitch, k=1.0, floor=1.5):
    d = pa._dims(b)
    fit = max(math.hypot(d[0], d[2]) / 1.78, d[1]) / (2 * math.tan(sa.FOV / 2)) * 1.25
    return (*sa._centre(b), max(floor, fit * k), math.radians(yaw), math.radians(pitch))


def pad(b, m):
    return (tuple(v - m for v in b[0]), tuple(v + m for v in b[1]))


def _bdist(p, b):
    """point to box distance (0 inside)"""
    return math.sqrt(sum(max(b[0][i] - p[i], 0.0, p[i] - b[1][i]) ** 2 for i in range(3)))


def turn(v, ang):
    """set a valve handle copy to ang about its stem (0 = as drawn, open)"""
    sp = v["turn"]
    sp.ang, sp.step = ang, 0.0
    sp.tick()


# ------------------------------------------------------------------ what is where
def survey(tops, units):
    base = lambda u: os.path.basename(u["file"])  # noqa: E731
    # piping spools the piece budget left shut (WTT-0447-300-05 .. -24: stage 3 / 4 feed and reject, the drain)
    shut = [u for u in units if u["depth"] == 0 and u["asm"] and u["n"] and re.search(r"-\d{3}-\d{2}-\d{2}-\d{2}_ASM", base(u), re.I)]
    for u in shut:
        units = [x for x in units if x is not u] + _open([u], 400)
    top_name = {t["top"]: os.path.basename(t["file"]).upper() for t in tops}
    by_top = lambda rx: [u for u in units if re.search(rx, top_name.get(u["top"], ""), re.I) and u["box"]]  # noqa: E731
    union = lambda us: sa._union([u["box"] for u in us])  # noqa: E731
    S = {}
    S["vessels"] = [u for u in units if re.search(r"PSI_01|CODELINE_PRESSURE_VESSEL", base(u), re.I) and max(pa._dims(u["box"])) > 3]
    S["emfm"] = [(int(re.search(r"EMFMDN(\d+)", base(u), re.I).group(1)), u) for u in units if re.search(r"^EMFMDN\d+", base(u), re.I)]
    pts = {}
    for u in units:                                   # PI/PT assemblies (opened or not)
        for v in (u, u["parent"]):
            if v and re.search(r"PI_PT_(ASSEMBLY|PVC)", os.path.basename(v["file"]), re.I):
                pts.setdefault(id(v), []).append(u)
                break
    S["pt"] = [union(us) for us in pts.values()]
    S["pumps"] = {k: us for k, us in (("hpp1", by_top(r"HP_PUMP_1ST")), ("hpp2", by_top(r"HP_PUMP_2ND")),
                                      ("bm0", by_top(r"^BM_17-38R")), ("bm1", by_top(r"^BM_17-22R"))) if us}
    S["hpp1"], S["hpp2"] = (union(S["pumps"][k]) if k in S["pumps"] else None for k in ("hpp1", "hpp2"))
    S["bm"] = [union(S["pumps"][k]) for k in ("bm0", "bm1") if k in S["pumps"]]
    S["cf"] = union(by_top(r"^CF-"))
    cfs = by_top(r"^CF-")                             # the filter housing itself (the top also holds its piping)
    S["cf_body"] = max(cfs, key=lambda u: pa._vol(u["box"]))["box"] if cfs else None
    paths = {}
    for u in units:
        m = re.match(r"(.+?)(\d{4})\.par$", base(u), re.I)
        if not m or not u["box"] or max(pa._dims(u["box"])) < 0.05 or "CIP" in m.group(1).upper():
            continue                                  # CIP lines stay idle while the plant runs
        for rx, svc, key, how, ref in PATHS:
            if re.search(rx, m.group(1), re.I):
                paths.setdefault(m.group(1), dict(svc=svc, key=key, how=how, ref=ref, segs=[]))["segs"].append((int(m.group(2)), u))
                break
    S["paths"] = paths
    needle = [u for u in units if re.search(r"NEEDLE[\s_-]*VALVE", base(u), re.I)]
    S["needle"] = needle[0]["box"] if needle else None
    # butterfly valves: body (biggest piece), handle (next), bonnet bolts round the stem (the small rest)
    groups = {}
    for u in units:
        if re.search(r"BENE[\s_-]*INOX|BUTTERFLY|\bBFV", base(u) + " " + (base(u["parent"]) if u["parent"] else ""), re.I):
            for p in _open([u], 40):
                groups.setdefault(id(p["parent"]), []).append(p)
    S["valves"] = []
    for ps in groups.values():
        ps = sorted(ps, key=lambda p: -pa._vol(p["box"]))
        if len(ps) < 2:
            continue
        body, handle, rest = ps[0], ps[1], ps[2:]
        bc, hc = sa._centre(body["box"]), sa._centre(handle["box"])
        k = max(range(3), key=lambda i: abs(hc[i] - bc[i]))
        ax = tuple(float(i == k) for i in range(3))
        piv = [sum(sa._centre(p["box"])[i] for p in rest) / len(rest) for i in range(3)] if len(rest) >= 3 else list(bc)
        piv[k] = bc[k]
        S["valves"].append(dict(body=body, handle=handle, pivot=tuple(piv), ax=ax,
                                name=re.sub(r"(_\d+)*\.par$", "", base(body), flags=re.I)))
    return S


def vessel_stages(vessels, lines):
    """stage of each vessel: the bigger block (split at the widest gap across the vessel columns) is stage 1, the
    other block by height to where each later stage's feed line ends (WTT-0447: 10 front / 4 + 2 + 2 behind)"""
    st = {id(u): 1 for u in vessels}
    ends = {}
    for ln in lines.values():
        m = re.match(r"st(\d)$", ln["key"])
        if m:
            p = max((q for a, b, _od, _u in ln["segs"] for q in (a, b)), key=lambda q: q[0])
            ends.setdefault(int(m.group(1)), p)
    zs = sorted({round(sa._centre(u["box"])[2], 2) for u in vessels})
    if not ends or len(zs) < 2:
        return st
    gap = max(range(len(zs) - 1), key=lambda i: zs[i + 1] - zs[i])
    cut = (zs[gap] + zs[gap + 1]) / 2
    lo = [u for u in vessels if sa._centre(u["box"])[2] < cut]
    hi = [u for u in vessels if sa._centre(u["box"])[2] >= cut]
    later = hi if len(lo) >= len(hi) else lo
    for u in later:
        y = sa._centre(u["box"])[1]
        st[id(u)] = min(ends, key=lambda s: abs(ends[s][1] - y))
    return st


def _ends(u):
    b = u["box"]
    d = pa._dims(b)
    k = max(range(3), key=lambda i: d[i])
    c = sa._centre(b)
    p0, p1 = list(c), list(c)
    p0[k], p1[k] = b[0][k], b[1][k]
    return [tuple(p0), tuple(p1)], sorted(d)[1]


def orient(path, refs):
    """segments in drawing order -> [(start, end, od, unit)] in the flow direction"""
    segs = [(_ends(u), u) for _, u in sorted(path["segs"], key=lambda t: t[0])]
    pts = [list(e) for (e, _od), _ in segs]
    for i in range(len(pts)):
        if i + 1 < len(pts):
            if min(math.dist(pts[i][0], q) for q in pts[i + 1]) < min(math.dist(pts[i][1], q) for q in pts[i + 1]):
                pts[i].reverse()
        elif i > 0 and min(math.dist(pts[i][1], q) for q in pts[i - 1]) < min(math.dist(pts[i][0], q) for q in pts[i - 1]):
            pts[i].reverse()
    A, B = pts[0][0], pts[-1][1]
    ref = refs(path["ref"], A, B)
    fwd = (math.dist(B, ref) < math.dist(A, ref)) if path["how"] == "to" else (math.dist(A, ref) < math.dist(B, ref))
    out = []
    for (p, ((_e, od), u)) in zip(pts, segs):
        a, b = (p[0], p[1]) if fwd else (p[1], p[0])
        out.append((a, b, od, u))
    return out


# ------------------------------------------------------------------ props
class Display:
    """3-digit seven-segment read-out (XX.X) on a dark panel.  c = centre of its face; the face looks along world axis
    nax, face -1 / +1 = towards - / +; up = the model's up axis (Y in WTT-0447, Z in most files); k scales it to the
    instrument it sits on; deep = panel depth behind the face"""
    W, H, w, h, t, pitch = 0.30, 0.15, 0.05, 0.09, 0.010, 0.072

    def __init__(self, doc, folder, c, style_on, style_panel, saved, name, face=-1, k=1.0, deep=0.012, up=1, nax=2):
        self.name, self.cur, self.val, self.target, self.on = name, set(), 0.0, 0.0, False
        W, H, w, h, t, pitch = (v * k for v in (self.W, self.H, self.w, self.h, self.t, self.pitch))
        n = [0.0, 0.0, 0.0]
        n[nax] = float(face)                          # towards the viewer
        u = [0.0, 0.0, 0.0]
        u[up] = 1.0
        r = [u[1] * n[2] - u[2] * n[1], u[2] * n[0] - u[0] * n[2], u[0] * n[1] - u[1] * n[0]]   # the viewer's right
        rax = max(range(3), key=lambda i: abs(r[i]))

        def at(x, y, z):                              # (right, up, out of the face) -> world
            return tuple(c[i] + r[i] * x + u[i] * y + n[i] * z for i in range(3))

        def dims(wd, ht, dp):
            d = [0.0, 0.0, 0.0]
            d[rax], d[up], d[nax] = wd, ht, dp
            return tuple(d)

        def put(dm, centre, style):
            p = box(folder, dm)
            occ = doc.Occurrences.AddWithTransform(p.path, 0, 0, 0, 0, 0, 0)
            occ.PutMatrix(p.box_at(tuple(centre[i] - dm[i] / 2 for i in range(3))), True)
            for a, v in (("Style", style), ("CoordinateSystemsVisible", False)):
                try:
                    setattr(occ, a, v)
                except Exception:
                    pass
            saved["added"].append(occ)
            return occ
        put(dims(W, H, deep), at(0, 0, -deep / 2), style_panel)
        put(dims(W, 0.014 * k, deep), at(0, H / 2 + 0.007 * k, -deep / 2), style_on)          # colour tag on top
        wd = 3 * w + 2 * (pitch - w) + 0.02 * k
        xl, v0 = -wd / 2, -h / 2 - 0.006 * k          # the viewer's left edge, digit baseline
        self.segs = {}
        for i in range(3):
            u0 = i * pitch + (0.02 * k if i == 2 else 0.0)
            hz, vt = (w * 0.86, t, 0.004), (t, h / 2 * 0.86, 0.004)
            for s, (du, dv, dm) in dict(a=(w / 2, h, hz), g=(w / 2, h / 2, hz), d=(w / 2, 0, hz),
                                        f=(0, 0.75 * h, vt), e=(0, 0.25 * h, vt),
                                        b=(w, 0.75 * h, vt), c=(w, 0.25 * h, vt)).items():
                occ = put(dims(*dm), at(xl + u0 + du, v0 + dv, 0.003), style_on)
                occ.Visible = False
                self.segs[(i, s)] = occ
        put(dims(t, t, 0.004), at(xl + 2 * pitch + 0.01 * k, v0, 0.003), style_on)   # decimal point
        self.show(0.0)

    def show(self, value):
        txt = f"{min(99.9, max(0.0, value)):04.1f}".replace(".", "")
        want = {(i, s) for i, ch in enumerate(txt) for s in DIGITS[int(ch)]}
        for key in want ^ self.cur:
            try:
                self.segs[key].Visible = key in want
            except Exception:
                pass
        self.cur = want


def _open(us, limit=80):
    """a pump's pieces with the sub-assemblies the survey left shut opened up (a bought-out pump is often one piece)"""
    out, todo = [], list(us)
    while todo:
        u = todo.pop()
        if u["asm"] and u["n"] and len(out) + len(todo) + u["n"] <= limit:
            kids = []
            for i in range(1, u["n"] + 1):
                try:
                    kids.append(pa._piece(u["obj"].SubOccurrences.Item(i), u["depth"] + 1, u["top"], u))
                except Exception:
                    pass
            kids = [k for k in kids if k["box"] and k["visible"]]
            if kids:
                todo += kids
                continue
        out.append(u)
    return out


def pump_core(us, ax):
    """where a pump's impellers turn.  ax = shaft axis (1: vertical multistage, Y up; 0: horizontal BM module).
    -> dict(glass pieces, a0 / a1 = stack span along ax, c = axis point, D = bore, top = motor end or None, n stages)"""
    parts = _open(us)
    o = [i for i in range(3) if i != ax]
    nm = lambda p: os.path.basename(p["file"]) + " " + (os.path.basename(p["parent"]["file"]) if p["parent"] else "")  # noqa: E731
    names = " ".join(nm(p) for p in parts)
    m = re.search(r"CRN?\s*\d+[\s_-]+(\d+)", names, re.I)
    n = max(3, min(14, int(m.group(1)))) if m else (6 if ax == 1 else 8)

    def tube(p):
        d = pa._dims(p["box"])
        r = max(d[o[0]], d[o[1]])
        return d[ax] > 2.5 * r and abs(d[o[0]] - d[o[1]]) < 0.25 * r and min(d[o[0]], d[o[1]]) > 0.08
    # own file name only: every CRN piece sits in "CRN95-10-DIN__CONNECTION__SIEMENS..."
    motor = [p for p in parts if re.search(MOTOR, os.path.basename(p["file"]), re.I)] if ax == 1 else []
    top = min(p["box"][0][ax] for p in motor) if motor else None
    mc = sa._centre(sa._union([p["box"] for p in motor])) if motor else None
    tubes = [p for p in parts if tube(p) and p not in motor and (top is None or sa._centre(p["box"])[ax] < top)
             and (mc is None or all(abs(sa._centre(p["box"])[i] - mc[i]) < 0.15 for i in o))]   # under the motor
    if tubes:                                         # the sleeve / shell: impellers along most of it
        t = max(tubes, key=lambda p: pa._dims(p["box"])[ax])
        lo, hi = t["box"][0][ax], t["box"][1][ax]
        d = pa._dims(t["box"])
        D = min(d[o[0]], d[o[1]])
        c = sa._centre(t["box"])
        a0, a1 = (lo + 0.06 * (hi - lo), hi - 0.08 * (hi - lo)) if ax == 1 else (lo + 0.18 * (hi - lo), lo + 0.58 * (hi - lo))
        glass = [t] + [p for p in parts if p is not t and p not in motor and top is not None and max(pa._dims(p["box"])) < 0.7
                       and hi - 0.05 < sa._centre(p["box"])[ax] < top + 0.2]          # motor stool, coupling guards
    else:                                             # one closed piece: all of it glass, stack in the lower half
        b = sa._union([p["box"] for p in parts])
        d = pa._dims(b)
        D = 0.55 * min(d[o[0]], d[o[1]])
        c = sa._centre(b)
        a0, a1 = b[0][ax] + 0.1 * d[ax], b[0][ax] + 0.5 * d[ax]
        glass, top = parts, None
    return dict(glass=glass, a0=a0, a1=a1, c=c, D=D, top=top, n=n, ax=ax)


def impellers(app, folder, P, key):
    """impeller stack on a shaft along local +Z from 0 (6 vanes a stage, vane 0 marked), coupling under the motor
    -> (gold cluster, cyan marker cluster)"""
    D, H, n = P["D"], P["a1"] - P["a0"], P["n"]
    hub, R = 0.11 * D, 0.40 * D
    L, pitch = R - hub, H / n
    h = min(0.5 * pitch, 0.8 * L)
    vane = box(folder, (L, max(0.006, 0.03 * D), h))
    main, mark = [], []
    for i in range(n):
        z = (i + 0.5) * pitch
        for j in range(6):
            a = 2 * math.pi * j / 6 + 0.35 * i
            d = (math.cos(a), math.sin(a), 0.0)
            (mark if j == 0 else main).append((vane, d, (hub * d[0], hub * d[1], z)))
    shaft_to = (P["top"] - P["a0"]) if P["top"] else H
    main.append((cyl(folder, 2.2 * hub * 0.6, shaft_to + 0.04), (0.0, 0.0, 1.0), (0.0, 0.0, -0.04)))
    if P["top"]:                                      # coupling in the motor-stool window, a stripe on it
        Lc, Dc = 0.5 * D, 0.4 * D
        zc = shaft_to - 0.06 - Lc
        main.append((cyl(folder, Dc, Lc), (0.0, 0.0, 1.0), (0.0, 0.0, zc)))
        mark.append((box(folder, (1.02 * Lc, 0.025, 0.025)), (0.0, 0.0, 1.0), (Dc / 2, 0.0, zc - 0.01 * Lc)))
    tag = f"{key}_{int(D * 1000)}_{int(H * 1000)}_{n}"
    return (cluster(app, folder, f"IMPG_{tag}", (0.96, 0.74, 0.22), None, main),
            cluster(app, folder, f"IMPM_{tag}", (0.10, 0.92, 1.00), None, mark))


def animate_ro(asm=None, out_dir=None, log=print, fps=25, size=(1920, 1080), quick=False):
    asm = asm or RO_447
    out_dir = out_dir or os.path.join(pa.OUT_ROOT, "RO WTT-0447 BHILWARA HD")
    T = (lambda s: max(0.12, s * 0.08)) if quick else (lambda s: s)
    rnd = random.Random("wtt-ro")

    def body(app, doc, path, folder, name, tops, units, mb, saved):
        say = log
        S = survey(tops, units)
        say(f"RO: {len(S['vessels'])} vessels, {len(S['emfm'])} EMFM, {len(S['pt'])} PI/PT, HPP1 {bool(S['hpp1'])}, "
            f"HPP2 {bool(S['hpp2'])}, {len(S['bm'])} BM boosters, CF {bool(S['cf'])}, "
            f"{len(S['paths'])} flowing pipe paths ({', '.join(sorted(S['paths']))})")
        emfm_pts = [sa._centre(u["box"]) for _, u in S["emfm"]]

        def refs(r, A, B):
            if r == "emfm":
                return min(emfm_pts, key=lambda p: min(math.dist(p, A), math.dist(p, B)))
            b = sa._union([u["box"] for u in S["pumps"][r]]) if r in S["pumps"] else S.get(r)
            return sa._centre(b) if b else B          # nothing to go by: as drawn
        lines = {k: dict(svc=p["svc"], key=p["key"], segs=orient(p, refs)) for k, p in S["paths"].items()}
        stage_of = vessel_stages(S["vessels"], lines)
        say("vessels per stage: " + ", ".join(f"{s}: {sum(1 for v in stage_of.values() if v == s)}"
                                              for s in sorted(set(stage_of.values()))))
        fold = os.path.join(folder, "ANIMATION")
        os.makedirs(fold, exist_ok=True)
        # ---- streaks, merged: one sub-assembly per (start step, service, flow direction) laid out in world
        # coordinates and moved as one - 74 separate streams cost ~3.6 s a frame, a handful of groups does not
        groups = {}

        def add(key, part, unit, start, period, speed, colour):
            g = groups.setdefault(key, dict(items=[], unit=unit, period=period, speed=speed, colour=colour))
            g["items"].append((part, unit, start))
        for k, ln in lines.items():
            col, _tint, ms = SVC[ln["svc"]]
            for a, b, od, _u in ln["segs"]:
                L = math.dist(a, b)
                if L < 0.22:
                    continue
                idia = 0.88 * od
                P, Ls = 0.16, 0.07
                st = cyl(fold, min(0.016, 0.24 * idia), Ls)
                _rot, unit = sa._axis_rot(a, b)
                ax = max(range(3), key=lambda i: abs(unit[i]))
                side = [0.0, 0.0, 0.0]
                side[(ax + 1) % 3] = 1.0
                for j in range(2 if idia > 0.05 else 1):
                    r = 0.18 * idia * (1 if j else -1) if idia > 0.05 else 0.0
                    x = rnd.uniform(0, P)
                    while x + Ls <= L - P:
                        add((ln["key"], ln["svc"], unit), st, unit,
                            tuple(a[i] + unit[i] * x + side[i] * r for i in range(3)), P, ms / fps, col)
                        x += P
        # ---- vessels: feed / concentrate annulus + permeate core, +X end -> -X end; stage 1 feed green turning red
        # half way (concentrate), stages 2-4 run on concentrate (red)
        st = cyl(fold, 0.02, 0.18)                   # 4 long streaks round the annulus: 6 short ones read as brick
        Pv, Pp = 0.55, 0.40
        X = (-1.0, 0.0, 0.0)
        for u in S["vessels"]:
            b = u["box"]
            d = pa._dims(b)
            Lv = 0.9 * d[0]
            rin = 0.36 * min(d[1], d[2])
            c = sa._centre(b)
            a = (b[1][0] - 0.05 * d[0], c[1], c[2])
            sk = f"ves{stage_of[id(u)]}"
            for j in range(4):
                ang = 2 * math.pi * j / 4 + 0.4
                x = rnd.uniform(0, Pv)
                while x + 0.18 <= Lv - Pv:
                    svc = "feed" if stage_of[id(u)] == 1 and x + 0.09 < Lv / 2 else "rej"
                    add((sk, svc, X), st, X, (a[0] - x, a[1] + 0.62 * rin * math.cos(ang), a[2] + 0.62 * rin * math.sin(ang)),
                        Pv, 0.6 / fps, SVC[svc][0])
                    x += Pv
            x = rnd.uniform(0, Pp)
            while x + 0.18 <= Lv - Pp:
                add((sk, "perm", X), st, X, (a[0] - x, a[1], a[2]), Pp, 0.5 / fps, SVC["perm"][0])
                x += Pp
        movers = {}
        sig = zlib.crc32(repr(sorted((k, len(g["items"])) for k, g in groups.items())).encode()) % 100000
        for (stg, svc, unit), g in groups.items():
            dname = "XYZ"[max(range(3), key=lambda i: abs(unit[i]))] + ("P" if max(unit) > 0 else "N")
            f = cluster(app, fold, f"S{svc.upper()}_{stg}_{dname}_{len(g['items'])}_{sig}", g["colour"], None, g["items"])
            movers.setdefault(stg, []).append(dict(file=f, kind="line", a=(0.0, 0.0, 0.0), unit=unit, rot=(0, 0, 0),
                                                   period=g["period"], s=0.0, speed=g["speed"], on=False, svc=svc))
        doc.Activate()

        def place_mover(m):
            occ = doc.Occurrences.AddWithTransform(m["file"], *m["a"], *m["rot"])
            saved["added"].append(occ)
            for a_, v_ in (("Visible", False), ("CoordinateSystemsVisible", False)):
                try:
                    setattr(occ, a_, v_)
                except Exception:
                    pass
            m["occ"] = occ
        for m in [m for ms in movers.values() for m in ms]:
            place_mover(m)
        # ---- glass: vessels, flowing pipe segments tinted by service
        _restyle(doc, S["vessels"], "WTT-GLASS-RO-VESSEL", (0.86, 0.91, 0.97), 0.22, saved)
        for svc in SVC:
            segs = [u for ln in lines.values() if ln["svc"] == svc for *_x, u in ln["segs"]]
            _restyle(doc, segs, f"WTT-GLASS-RO-{svc.upper()}", SVC[svc][1], 0.38, saved)
        # ---- pumps: casing in glass, impellers inside (still until the pump starts)
        pumps = {}
        for key, us in S["pumps"].items():
            P = pump_core(us, 0 if key.startswith("bm") else 1)
            if P["ax"] == 1:                          # local Z -> world +Y
                c = (P["c"][0], P["a0"], P["c"][2])
                M = [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, *c, 1]
                ax = (0.0, 1.0, 0.0)
            else:                                     # local Z -> world +X
                c = (P["a0"], P["c"][1], P["c"][2])
                M = [0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, *c, 1]
                ax = (1.0, 0.0, 0.0)
            occs = []
            for f in impellers(app, fold, P, key):
                doc.Activate()
                occ = doc.Occurrences.AddWithTransform(f, 0, 0, 0, 0, 0, 0)
                occ.PutMatrix(M, True)
                occ.CoordinateSystemsVisible = False
                saved["added"].append(occ)
                occs.append(occ)
            _restyle(doc, P["glass"], "WTT-GLASS-RO-PUMP", (0.84, 0.90, 0.97), 0.24, saved)
            pumps[key] = dict(occs=occs, c=c, ax=ax, P=P)
            say(f"{key}: {P['n']} impeller stages in {len(P['glass'])} glass piece(s), bore {P['D']:.3f} m, "
                f"stack {P['a1'] - P['a0']:.2f} m{', coupling under the motor' if P['top'] else ''}")
        # ---- which flowing line an instrument / valve sits on -> the step it comes alive in
        segs_all = [(ln["key"], ln["svc"], u_) for ln in lines.values() for *_x, u_ in ln["segs"]]

        def line_near(p, svc=None):
            cand = [s for s in segs_all if svc is None or s[1] == svc]
            return min(cand, key=lambda s: _bdist(p, s[2]["box"]))[0] if cand else None
        # ---- displays
        st_f = sa._style(doc, "WTT-FLOW-RO-DIGF", (0.25, 1.0, 0.40))
        st_p = sa._style(doc, "WTT-FLOW-RO-DIGP", (1.0, 0.72, 0.10))
        st_bg = sa._style(doc, "WTT-FLOW-RO-PANEL", (0.04, 0.05, 0.07))
        disp = {}
        for dn, u in sorted(S["emfm"], key=lambda t: -t[0]):
            b = u["box"]
            c = sa._centre(b)
            # on the meter itself: the converter head (top of the meter), its front face, panel set into the head
            k = min(1.0, 0.85 * pa._dims(b)[0] / Display.W)
            at = (c[0], b[1][1] - 0.5 * Display.H * k - 0.03, b[0][2] - 0.004)
            grp = "in" if dn >= 100 else line_near(c, "perm")
            disp[f"FT{dn}_{len(disp)}"] = dict(d=Display(doc, fold, at, st_f, st_bg, saved, f"FT DN{dn}", -1, k, 0.06),
                                               tgt=FM_M3H.get(grp, 1.0), grp=grp)
        zmid = sa._centre(sa._union([u["box"] for u in S["vessels"]]))[2]
        for b in S["pt"]:
            c = sa._centre(b)
            grp = line_near(c)
            face = 1 if c[2] > zmid else -1           # PTs behind the skid read from the back, where the camera is
            k = 0.7
            at = (c[0], b[1][1] + 0.5 * Display.H * k + 0.01, b[0][2] - 0.004 if face < 0 else b[1][2] + 0.004)
            disp[f"PT{len(disp)}"] = dict(d=Display(doc, fold, at, st_p, st_bg, saved, "PT", face, k, 0.03),
                                          tgt=PT_BAR.get(grp, 10.0), grp=grp)
        # ---- valves: the Bene Inox "handle" is a pneumatic actuator - it stays put, red while shut, green open, and
        # a yellow position indicator on top turns from across the pipe to along it.  The actuator is a part of a
        # shared valve sub-assembly (the DN50 one sits on two lines), so a top-level copy takes the colour and the
        # original is hidden
        st_shut = sa._style(doc, "WTT-FLOW-RO-VSHUT", (0.90, 0.10, 0.08))
        st_open = sa._style(doc, "WTT-FLOW-RO-VOPEN", (0.10, 0.85, 0.25))
        st_ind = sa._style(doc, "WTT-FLOW-RO-VIND", (1.00, 0.86, 0.10))
        valves = []
        for v in S["valves"]:
            v["key"] = line_near(sa._centre(v["body"]["box"]))
            h = v["handle"]
            k = v["ax"].index(1.0)
            bd = pa._dims(v["body"]["box"])
            run_ax = max((i for i in range(3) if i != k), key=lambda i: bd[i])      # the pipe through the valve
            hd = pa._dims(h["box"])
            L = 0.75 * min(hd[i] for i in range(3) if i != k)
            top = list(v["pivot"])
            top[k] = h["box"][1][k] + 0.008
            d = tuple(float(i == run_ax) for i in range(3))
            try:
                W = pa._mm(list(pa._occ_of(h).GetMatrix()), pa._parent_world(h))
                copy = os.path.join(fold, "VALVE_" + os.path.basename(h["file"]))
                if not os.path.exists(copy):
                    shutil.copyfile(h["file"], copy)
                doc.Activate()
                occ = doc.Occurrences.AddWithTransform(copy, 0, 0, 0, 0, 0, 0)
                occ.PutMatrix(W, True)
                occ.Style = st_shut                   # (a part occurrence has no triad switch)
                saved["added"].append(occ)
                saved["pieces"].append(dict(obj=h["obj"], Visible=True))
                h["obj"].Visible = False
                bar = box(fold, (L, 0.012, 0.03))
                ind = place(doc, bar, bar.along(d, tuple(top[i] - d[i] * L / 2 for i in range(3))), st_ind, saved)
            except Exception as ex:
                say(f"valve {v['name']}: not animated ({str(ex)[:60]})")
                continue
            v["occ"] = occ
            v["turn"] = pa.Spinner([dict(obj=se.dyn(ind), depth=0, parent=None, name=v["name"])], tuple(top), v["ax"], 0.0,
                                   fps, say)
            saved["spinners"].append(v["turn"])
            v["open"] = False
            turn(v, math.pi / 2)                      # shut: indicator across the pipe
            valves.append(v)
        say("valves: " + ", ".join(f"{v['name']} on {v['key']}" for v in valves))
        say(f"props: {sum(len(g['items']) for g in groups.values())} streaks in {sum(len(v) for v in movers.values())} "
            f"moving groups, {len(pumps)} pumps with impellers, {len(disp)} read-outs, {len(valves)} valves")
        # ---- movie
        movie = pa.Movie(app, doc, folder, name, fps, size, say)
        movie.cam = CamY(movie.v)
        movie.preview = (1280, 720)                   # player thumbnails / report stills: a jpg costs ~0.55 s a frame
        movie.jpg_every = 5
        movie.mode, movie.legend = "system", ["feed", "permeate", "reject"]
        spinners = {}
        tickers = []

        def start_lines(*keys):
            for k in keys:
                for m in movers.get(k, []):
                    if m not in movie.streams:
                        movie.streams.append(m)
                    m["on"] = True
                    m["occ"].Visible = True

        def start_pump(key):
            r = pumps.get(key)
            if not r or key in spinners:
                return
            sp = pa.Spinner([dict(obj=se.dyn(o), depth=0, parent=None, name=key) for o in r["occs"]], r["c"], r["ax"], 1.2,
                            fps, say)
            saved["spinners"].append(sp)
            movie.spinners.append(sp)
            spinners[key] = sp

        def read(*grps):
            for v in disp.values():
                if v["grp"] in grps:
                    v["d"].on = True

        def open_valves(key, seconds=1.1):
            """position indicator turns from across the pipe to along it, then the actuator shows green"""
            n = max(1, int(fps * T(seconds)))
            for v in valves:
                if v["key"] != key or v["open"]:
                    continue
                v["open"] = True
                k = [0]

                def step(v=v, k=k):
                    k[0] += 1
                    turn(v, math.pi / 2 * (1 - sa._ease(min(1.0, k[0] / n))))
                    if k[0] >= n:
                        try:
                            v["occ"].Style = st_open
                        except Exception:
                            pass
                        return False
                tickers.append(step)
        tick = [0]

        def meters(i=0, n=1):
            tick[0] += 1
            if tick[0] % 5:
                return
            for v in disp.values():
                if not v["d"].on:
                    continue
                dd = v["d"]
                dd.val += (v["tgt"] - dd.val) * 0.35
                dd.show(dd.val + (rnd.uniform(-0.15, 0.15) * max(0.3, v["tgt"] / 12) if abs(dd.val - v["tgt"]) < 0.3 else 0))

        def with_meters(f=None):
            def go(i, n):
                meters()
                for t in list(tickers):
                    if t() is False:
                        tickers.remove(t)
                if f:
                    f(i, n)
            return go

        def run(*keys):
            """a step comes alive: its lines flow, its read-outs climb"""
            start_lines(*keys)
            read(*keys)
        boxes = [u["box"] for u in S["vessels"]]
        vbox = sa._union(boxes)
        skid = sa._union(boxes + [b for b in (S["hpp1"], S["hpp2"], *S["bm"]) if b] + [u["box"] for _, u in S["emfm"] if _ < 100])
        feedarea = pad(sa._union([b for b in [S["cf"]] + [u["box"] for dn, u in S["emfm"] if dn >= 100] if b]), 0.4)
        whole = sa._union([skid, feedarea])
        feedfm = [u["box"] for dn, u in S["emfm"] if dn >= 100]
        permfm = sorted([u["box"] for dn, u in S["emfm"] if dn < 100], key=lambda b: b[0][1])

        def pump_box(key, coupling=False):
            r = pumps.get(key)
            if not r:
                return None
            P, c = r["P"], r["c"]
            if coupling and P["top"]:
                return ((c[0] - 0.25, P["top"] - 0.4, c[2] - 0.25), (c[0] + 0.25, P["top"] + 0.1, c[2] + 0.25))
            if P["ax"] == 1:
                return ((c[0] - 0.4, P["a0"] - 0.3, c[2] - 0.4), (c[0] + 0.4, (P["top"] or P["a1"]) + 0.25, c[2] + 0.4))
            return ((P["a0"] - 0.2, c[1] - 0.35, c[2] - 0.35), (P["a1"] + 0.2, c[1] + 0.35, c[2] + 0.35))
        vin = ((vbox[1][0] - 0.9, vbox[0][1], vbox[0][2]), (vbox[1][0] + 0.3, vbox[1][1], vbox[1][2]))
        vout = ((vbox[0][0] - 0.3, vbox[0][1], vbox[0][2]), (vbox[0][0] + 0.9, vbox[1][1], vbox[1][2]))
        # close shots step by step; a missing item falls back to the area round it
        near = lambda b, yaw, pitch, k=1.0, floor=1.0, alt=None: viewY(b, yaw, pitch, k, floor) if b else alt  # noqa: E731

        def valve_shot(keys, alt):
            vs = [v for v in valves if v["key"] in keys]
            if not vs:
                return alt
            b = pad(sa._union([v["body"]["box"] for v in vs] + [v["handle"]["box"] for v in vs]), 0.3)
            return viewY(b, 195 if sa._centre(b)[2] > zmid else -15, 22, 1.0, 1.0)
        V = dict(over0=viewY(whole, -35, 30, 0.95), over1=viewY(whole, -15, 26, 0.9),
                 fm=near(feedfm and pad(feedfm[0], 0.12), -22, 10, alt=viewY(feedarea, -25, 20, 1.25, floor=2.5)),
                 fm1=near(feedfm and pad(feedfm[0], 0.12), 8, 8, alt=viewY(feedarea, 15, 18, 1.2, floor=2.5)),
                 cf=near(S["cf_body"] and pad(S["cf_body"], 0.25), 20, 12, 0.95, 1.6, alt=viewY(feedarea, 15, 18, 1.2, floor=2.5)))
        V.update(hpp=near(pump_box("hpp1"), 160, 10, 0.9, 1.6, alt=V["cf"]),
                 hpp1=near(pump_box("hpp1"), 200, 12, 0.9, 1.6, alt=V["cf"]))
        V.update(cpl=near(pump_box("hpp1", True), 195, 12, 1.0, 1.1, alt=V["hpp1"]),
                 vin=viewY(vin, 68, 16, 0.95, floor=2.0), ves1=viewY(vbox, -10, 14, 0.6), vout=viewY(vout, -68, 16, 0.95, floor=2.0))
        V.update(p2=near(pump_box("hpp2"), 200, 12, 0.9, 1.6, alt=V["vout"]))
        V.update(bm=near(pump_box("bm0") and sa._union([b for b in (pump_box("bm0"), pump_box("bm1")) if b]), 200, 32, 1.0, 1.8,
                         alt=V["p2"]),
                 pm0=near(permfm and pad(permfm[0], 0.12), -20, 6, alt=V["vout"]),
                 pm1=near(permfm and pad(permfm[-1], 0.12), -8, 10, alt=V["vout"]),
                 wide=viewY(skid, -20, 22, 0.95))
        V.update(vp1=valve_shot(["perm1"], V["pm0"]), vr1=valve_shot(["rej1"], V["p2"]),
                 vr23=valve_shot(["rej2", "rej3"], V["bm"]), vp4=valve_shot(["perm4"], V["pm1"]),
                 drain=near(S["needle"] and pad(S["needle"], 0.35), 200, 24, 1.0, 1.2, alt=V["vout"]))
        drift = lambda v, dy: v[:4] + (v[4] + math.radians(dy), v[5])  # noqa: E731

        def hold(v, seconds, dy=6):
            movie.fly(v, drift(v, dy), T(seconds), with_meters())
            return drift(v, dy)
        movie.chapter("WTT RO plant - Bhilwara Spinners WTT-0447")
        movie.fly(V["over0"], V["over1"], T(2.5), with_meters())
        movie.chapter("Feed water in - feed flow meter")
        run("in")
        movie.fly(V["over1"], V["fm"], T(3.0), with_meters())
        movie.fly(V["fm"], V["fm1"], T(2.0), with_meters())
        movie.chapter("Cartridge filter")
        run("cf")
        movie.fly(V["fm1"], V["cf"], T(2.5), with_meters())
        movie.chapter("High pressure pump running - impellers inside, HP feed to stage 1")
        movie.fly(V["cf"], V["hpp"], T(3.0), with_meters())
        start_pump("hpp1")
        run("hp")
        movie.fly(V["hpp"], V["hpp1"], T(2.5), with_meters())
        movie.fly(V["hpp1"], V["cpl"], T(2.0), with_meters())
        movie.chapter("Stage 1 - feed along the membranes, concentrate out, permeate in the centre tube")
        start_lines("ves1")
        movie.fly(V["cpl"], V["vin"], T(3.0), with_meters())
        movie.fly(V["vin"], V["ves1"], T(2.5), with_meters())
        movie.chapter("Stage 1 permeate valve opens - permeate to the flow meter")
        movie.fly(V["ves1"], V["vp1"], T(2.5), with_meters())
        open_valves("perm1")
        cur = hold(V["vp1"], 1.5)
        run("perm1")
        movie.fly(cur, V["pm0"], T(2.0), with_meters())
        movie.chapter("Stage 1 reject valve opens - concentrate to the stage 2 pump")
        movie.fly(V["pm0"], V["vr1"], T(3.0), with_meters())
        open_valves("rej1")
        cur = hold(V["vr1"], 1.5)
        run("rej1")
        movie.chapter("Stage 2 pump running - stage 2")
        movie.fly(cur, V["p2"], T(2.5), with_meters())
        start_pump("hpp2")
        run("st2", "perm2")
        start_lines("ves2")
        cur = hold(V["p2"], 1.5)
        movie.chapter("Stage 2 reject valve - booster module to stage 3")
        movie.fly(cur, V["vr23"], T(2.5), with_meters())
        open_valves("rej2")
        cur = hold(V["vr23"], 1.3)
        run("rej2")
        start_pump("bm1")
        run("st3", "perm3")
        start_lines("ves3")
        movie.chapter("Stage 3 reject valve - booster module to stage 4")
        open_valves("rej3")
        cur = hold(cur, 1.3)
        run("rej3")
        start_pump("bm0")
        run("st4")
        start_lines("ves4")
        movie.fly(cur, V["bm"], T(2.5), with_meters())
        movie.chapter("Stage 4 permeate valve opens")
        movie.fly(V["bm"], V["vp4"], T(3.0), with_meters())
        open_valves("perm4")
        cur = hold(V["vp4"], 1.3)
        run("perm4")
        movie.chapter("Final reject - needle valve to drain")
        movie.fly(cur, V["drain"], T(2.5), with_meters())
        run("drain")
        cur = hold(V["drain"], 1.5)
        movie.chapter("Permeate to the flow meters and the permeate header")
        run("header")
        movie.fly(cur, V["pm0"], T(2.5), with_meters())
        movie.fly(V["pm0"], V["pm1"], T(3.5), with_meters())
        movie.chapter("RO plant in operation")
        movie.fly(V["pm1"], V["wide"], T(2.5), with_meters())
        w = V["wide"]
        movie.fly(w, w[:4] + (w[4] + 2 * math.pi, w[5]), T(8.0), with_meters())
        return movie

    log(f"RO animation of {os.path.basename(asm)} ({size[0]} x {size[1]}, {fps} fps)")
    return pa._run(asm, out_dir, log, fps, size, body, True, target=1500)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("asm", nargs="?")
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", help="output folder (default AI-DESIGNS\\ANIMATIONS\\RO WTT-0447 BHILWARA HD)")
    a = ap.parse_args()
    size = tuple(int(v) for v in a.size.lower().split("x"))
    r = animate_ro(a.asm, a.out, fps=a.fps, size=size, quick=a.quick)
    print(json.dumps({k: r[k] for k in ("frames", "wmv", "chapters", "out_dir")}, indent=1))


if __name__ == "__main__":
    main()
