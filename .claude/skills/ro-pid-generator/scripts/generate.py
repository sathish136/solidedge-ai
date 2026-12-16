#!/usr/bin/env python3
"""WTT P&ID generator - draws any treatment system from the library.

Usage:
    python3 generate.py project.json output.html [--lib extra_library_dir ...]

The project names a system (a file in library/systems/) or gives its own
"custom_system". Equipment types come from library/units.json. A project
"system": "RO" uses the detailed RO drawing in ro_detail.py instead.
"""
import copy, html, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
E = html.escape
STD_DIA = [300, 400, 500, 600, 750, 900, 1000, 1200, 1300, 1400, 1500, 1600, 1800, 2000, 2200, 2500, 2800, 3000]
MAXW = 1750
ROW_H = 650
GRAVITY = {"tank", "vessel", "tower", "clarifier", "evaporator", "dryer"}


# ---------------------------------------------------------------- library
def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def merge(a, b):
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_library(dirs):
    units, systems, funcs = {}, {}, {}
    for d in dirs:
        up = os.path.join(d, "units.json")
        if os.path.exists(up):
            u = load(up)
            funcs.update(u.pop("_instrument_functions", {}))
            u.pop("_readme", None)
            units.update(u)
        sd = os.path.join(d, "systems")
        if os.path.isdir(sd):
            for f in sorted(os.listdir(sd)):
                if f.endswith(".json"):
                    s = load(os.path.join(sd, f))
                    systems[s.get("code", f[:-5])] = s
    return units, systems, funcs


def resolve(project, units, systems):
    if project.get("custom_system"):
        sysdef = project["custom_system"]
    else:
        code = project.get("system")
        if code not in systems:
            sys.exit(f"Unknown system '{code}'. Available: RO (detailed), {', '.join(sorted(systems))}")
        sysdef = systems[code]
    sysdef = copy.deepcopy(sysdef)
    remove = set(project.get("remove", []))
    ins = project.get("insert_after", {})
    ov = project.get("overrides", {})
    for tr in sysdef["trains"]:
        steps = []
        for st in tr["steps"]:
            if st.get("id") in remove:
                continue
            steps.append(st)
            steps.extend(ins.get(st.get("id"), []))
        out = []
        for st in steps:
            u = st.get("unit")
            if u not in units:
                sys.exit(f"Step {st.get('id')} uses unknown unit '{u}'. Add it to units.json.")
            full = merge(units[u], st)
            full = merge(full, ov.get(st.get("id"), {}))
            out.append(full)
        tr["steps"] = out
    return sysdef


# ---------------------------------------------------------------- sizing
def std_dia(mm):
    return next((d for d in STD_DIA if d >= mm), math.ceil(mm / 100) * 100)


def fmt(v):
    return f"{v:.1f}" if v < 10 else f"{v:,.0f}"


def size_text(st, q):
    if st.get("size"):
        return st["size"]
    z = st.get("sizing", {})
    n = int(st.get("count", 1))
    qn = q / n
    duty = st.get("duty", "")
    tail = (f", {n} nos" if n > 1 else "") + (f", {duty}" if duty else "")
    if "hrt_h" in z:
        return f"{fmt(q * z['hrt_h'] / n)} m³ (HRT {z['hrt_h']} h){tail}"
    if "velocity_mh" in z:
        d = std_dia(math.sqrt(4 * qn / z["velocity_mh"] / math.pi) * 1000)
        return f"Ø{d} mm @ {z['velocity_mh']} m/h{tail}"
    if "slr_m3m2d" in z:
        a = qn * 24 / z["slr_m3m2d"]
        return f"Ø{math.sqrt(4 * a / math.pi):.1f} m (SLR {z['slr_m3m2d']} m³/m²·d){tail}"
    if "flux_lmh" in z:
        return f"{fmt(qn * 1000 / z['flux_lmh'])} m² membrane @ {z['flux_lmh']} LMH{tail}"
    if "head_m" in z:
        return f"{fmt(qn * z.get('flow_factor', 1))} m³/h @ {z['head_m']} m{tail}"
    if "dose_ppm" in z:
        return f"{z['dose_ppm']} ppm"
    return f"{fmt(qn)} m³/h{tail}"


# ---------------------------------------------------------------- drawing
class Sheet:
    def __init__(s, funcs):
        s.o, s.eq, s.ins, s.n, s.funcs = [], [], [], {}, funcs

    def tag(s, pre):
        s.n[pre] = s.n.get(pre, 100) + 1
        return f"{pre}-{s.n[pre]}"

    def a(s, x):
        s.o.append(x)

    def path(s, d, cls="ln", arrow=False, halo=False):
        if halo:
            s.a(f'<path class="gap" d="{d}"/>')
        s.a(f'<path class="{cls}" d="{d}"' + (' marker-end="url(#ar)"' if arrow else "") + "/>")

    def text(s, x, y, t, cls="sub", anchor="middle"):
        s.a(f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}" text-anchor="{anchor}">{E(str(t))}</text>')

    def label(s, x, y, tag, name, size, wrap=18):
        lines = wrap_text(name, wrap)
        s.text(x, y, tag, "tag")
        for i, ln in enumerate(lines):
            s.text(x, y + 15 + i * 13, ln)
        if size:
            s.text(x, y + 15 + len(lines) * 13, size, "sub sz")

    def balloon(s, x, y, lx, ly, func, service):
        t = s.tag(func)
        s.a(f'<path class="ld" d="M{lx:.0f} {ly:.0f}L{x:.0f} {y + 18:.0f}"/>')
        s.a(f'<g class="bl"><circle cx="{x:.0f}" cy="{y:.0f}" r="18"/><text x="{x:.0f}" y="{y - 3:.0f}">{E(func)}</text>'
            f'<text x="{x:.0f}" y="{y + 10:.0f}">{E(t.split("-", 1)[1])}</text></g>')
        s.ins.append((t, service, s.funcs.get(func, func)))

    def valve(s, x, y, kind="v", rot=0):
        s.a(f'<use href="#{kind}" x="{x:.0f}" y="{y:.0f}" transform="rotate({rot} {x:.0f} {y:.0f})"/>')

    def pump(s, x, y, r=18):
        s.a(f'<circle class="eq" cx="{x}" cy="{y}" r="{r}"/><path d="M{x} {y - r}L{x + r} {y}L{x} {y + r}" fill="none" stroke="var(--ink)" stroke-width="1.5"/>')

    def blower(s, x, y):
        s.a(f'<circle class="eq" cx="{x}" cy="{y}" r="14"/><path d="M{x - 9} {y - 10}L{x + 10} {y - 4}M{x - 9} {y + 10}L{x + 10} {y + 4}" stroke="var(--ink)" stroke-width="1.3"/>')


def wrap_text(t, n):
    words, lines, cur = str(t).split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > n:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines[:3]


def sym_width(st):
    sym = st["symbol"]
    w = {"tank": st.get("w", 130), "vessel": 80, "tower": 70, "clarifier": 180, "membrane": 220, "uv": 110,
         "strainer": 60, "screen": 120, "hx": 60, "evaporator": 190, "dryer": 70, "press": 170,
         "cartridge": 60, "pump": 90}.get(sym, 100)
    if st.get("aeration"):
        w += 70
    if sym == "vessel" and st.get("duty"):
        w += 10
    return w


def draw_unit(S, st, x, M, tag, size):
    """Draw symbol with body starting at x. Returns geometry dict."""
    sym = st["symbol"]
    name = st.get("name", "")
    g = {}
    if sym == "tank":
        w = st.get("w", 130); tall = st.get("tall", False)
        top = M - (190 if tall else 150); bot = M + 20
        if st.get("hopper"):
            S.a(f'<path class="eq" d="M{x} {top}V{bot - 20}L{x + w / 2} {bot + 25}L{x + w} {bot - 20}V{top}Z"/>')
            obot = (x + w / 2, bot + 25)
        else:
            S.a(f'<rect class="eq" x="{x}" y="{top}" width="{w}" height="{bot - top}" rx="3"/>')
            obot = (x + w / 2, bot)
        cx = x + w / 2
        if st.get("media"):
            for i in range(18):
                S.a(f'<circle cx="{x + 14 + (i * 37) % (w - 24):.0f}" cy="{top + 92 + (i * 23) % 50:.0f}" r="3.2" fill="none" stroke="var(--mute)"/>')
        if st.get("cassette"):
            S.a(f'<rect x="{cx - 25}" y="{top + 84}" width="50" height="50" fill="none" stroke="var(--perm)" stroke-width="1.3"/>')
            for i in range(5):
                S.a(f'<path d="M{cx - 18 + i * 9} {top + 88}V{top + 130}" stroke="var(--perm)" stroke-width="1"/>')
        if st.get("baffles"):
            for i in range(1, 4):
                y1, y2 = (top + 78, bot) if i % 2 else (top + 62, bot - 18)
                S.a(f'<path d="M{x + i * w / 4} {y1}V{y2}" stroke="var(--ink)" stroke-width="1.5"/>')
        if st.get("decanter"):
            S.a(f'<path d="M{x + w - 10} {top + 30}L{x + w - 40} {top + 55}H{x + w - 60}" fill="none" stroke="var(--ink)" stroke-width="1.6"/>')
        if st.get("agitator"):
            cx = x + w * 0.72
            S.a(f'<rect class="eq" x="{cx - 9}" y="{top - 22}" width="18" height="14"/><text x="{cx}" y="{top - 11}" text-anchor="middle" style="font-size:9px">M</text>'
                f'<path d="M{cx} {top - 8}V{bot - 40}M{cx - 16} {bot - 40}H{cx + 16}" stroke="var(--ink)" stroke-width="1.6"/>')
        if st.get("skimmer"):
            S.a(f'<path d="M{x + 8} {top + 22}H{x + w - 8}" stroke="var(--rej)" stroke-width="1.4" stroke-dasharray="5 3"/>')
        if st.get("aeration"):
            bx, by = x + w + 38, top + 6
            S.blower(bx, by)
            S.path(f"M{bx - 14} {by}H{x + w - 14}V{bot - 12}H{x + 14}", "ln air")
            for i in range(int((w - 28) / 14) + 1):
                S.a(f'<circle cx="{x + 14 + i * 14}" cy="{bot - 8}" r="2.4" fill="var(--ink)"/>')
            bt = S.tag("B")
            S.text(bx, by + 30, bt, "sub")
            S.eq.append((bt, f"Air blower for {tag}, " + st.get("blower_duty", "1W+1S"), st.get("air", "As per process design")))
        cx = x + w / 2
        if st.get("agitator"):
            cx = x + w * 0.36
        ly = top + 34
        S.label(cx, ly, tag, name, size, max(9, int((w * (0.6 if st.get("agitator") else 1)) / 7)))
        g = dict(top=top, ix=x + 24, iy=top, out=(x + w, M), cx=cx, obot=obot, attach=(cx, top), extra=70 if st.get("aeration") else 0)
    elif sym in ("vessel", "tower"):
        w = 80 if sym == "vessel" else 70
        top, bot = (M - 250, M - 70) if sym == "vessel" else (M - 260, M - 50)
        cx = x + w / 2
        rx = 36 if sym == "vessel" else 4
        if st.get("duty"):
            S.a(f'<rect class="eq" x="{x + 10}" y="{top - 8}" width="{w}" height="{bot - top}" rx="{rx}" style="stroke:var(--rule)"/>')
        S.a(f'<rect class="eq" x="{x}" y="{top}" width="{w}" height="{bot - top}" rx="{rx}"/>')
        fill = {"carbon": "var(--carb)", "resin": "var(--resin)", "packing": "url(#hatch)"}.get(st.get("fill"), "var(--media)")
        S.a(f'<rect x="{x + 8}" y="{top + 60}" width="{w - 16}" height="{bot - top - 110}" style="fill:{fill}"/>')
        S.path(f"M{cx} {bot}V{M}")
        lines = wrap_text(st.get("short", name), 10)
        S.text(cx, top + 82, tag, "tag")
        for i, ln in enumerate(lines[:2]):
            S.text(cx, top + 97 + i * 12, ln)
        for i, part in enumerate(size.split(" @ ")[:2]):
            S.text(cx, top + 97 + len(lines[:2]) * 12 + i * 12, ("@ " if i else "") + part.split(",")[0], "sub sz")
        if st.get("aeration"):
            bx, by = x + w + 32, bot - 20
            S.blower(bx, by)
            S.path(f"M{bx - 14} {by}H{x + w}", "ln air")
            bt = S.tag("B")
            S.text(bx, by + 30, bt, "sub")
            S.eq.append((bt, f"Air blower for {tag}", st.get("air", "As per process design")))
        g = dict(top=top, ix=cx, iy=top, out=(cx, M), cx=cx, obot=(x + 10, bot - 14), attach=(cx, top), extra=0,
                 right=x + w + (10 if st.get("duty") else 0) + (60 if st.get("aeration") else 0))
    elif sym == "clarifier":
        w = 180; top, bot = M - 110, M - 30
        cx = x + w / 2
        S.a(f'<path class="eq" d="M{x} {top}V{bot}L{cx} {M + 20}L{x + w} {bot}V{top}"/>')
        S.a(f'<rect x="{cx - 14}" y="{top}" width="28" height="40" fill="none" stroke="var(--ink)" stroke-width="1.3"/>'
            f'<path d="M{x - 6} {top - 6}H{x + w + 6}" stroke="var(--ink)" stroke-width="2.5"/>'
            f'<rect class="eq" x="{cx + 20}" y="{top - 22}" width="18" height="14"/><path d="M{cx + 29} {top - 8}V{bot + 20}M{x + 30} {bot + 4}L{cx + 29} {bot + 20}L{x + w - 30} {bot + 4}" fill="none" stroke="var(--ink)" stroke-width="1.3"/>')
        S.path(f"M{x + w} {top + 12}H{x + w + 15}V{M}")
        S.label(cx - 45, M + 48, tag, name, size, 22)
        g = dict(top=top - 22, ix=cx - 6, iy=top, out=(x + w + 15, M), cx=cx, obot=(cx, M + 20), odx=55, attach=(cx - 40, top - 6), extra=0)
    elif sym == "membrane":
        w = 220; top, bot = M - 80, M + 50
        cx = x + w / 2
        S.a(f'<rect class="eq" x="{x}" y="{top}" width="{w}" height="{bot - top}" rx="4"/>')
        for yy in (top + 25, top + 65, top + 105):
            S.a(f'<rect x="{x + 22}" y="{yy - 11}" width="{w - 44}" height="22" rx="11" fill="none" stroke="var(--ink)" stroke-width="1.4"/>')
        S.label(cx, top - 44, tag, name, size, 40)
        g = dict(top=top - 60, ix=x, iy=M, out=(x + w, M), cx=cx, obot=(x + 60, bot), attach=(cx, top - 60), extra=0, inline=True)
    elif sym in ("uv", "hx", "cartridge", "strainer", "screen", "press", "pump"):
        w = sym_width(st); cx = x + w / 2
        if sym == "uv":
            S.a(f'<rect class="eq" x="{x}" y="{M - 18}" width="{w}" height="36" rx="16"/><path d="M{x + 14} {M}H{x + w - 14}" stroke="var(--perm)" stroke-width="2" stroke-dasharray="6 4"/>')
            top = M - 18
        elif sym == "hx":
            S.a(f'<circle class="eq" cx="{cx}" cy="{M}" r="22"/><path d="M{cx - 22} {M}l8 -10l8 20l8 -20l8 20l6 -10" fill="none" stroke="var(--ink)" stroke-width="1.4"/>')
            top = M - 22
        elif sym == "cartridge":
            S.a(f'<rect class="eq" x="{x}" y="{M - 60}" width="{w}" height="120" rx="12"/>')
            for i in range(4):
                S.a(f'<path d="M{x + 12 + i * 10} {M - 40}V{M + 40}" stroke="var(--rule)" stroke-width="2"/>')
            top = M - 60
        elif sym == "strainer":
            S.a(f'<path class="eq" d="M{x + 10} {M - 12}L{x + 50} {M - 12}L{x + 30} {M + 22}Z"/><path d="M{x + 18} {M - 4}H{x + 42}" stroke="var(--ink)" stroke-dasharray="3 2"/>')
            top = M - 12
        elif sym == "screen":
            S.a(f'<rect class="eq" x="{x}" y="{M - 28}" width="{w}" height="56"/>')
            for i in range(7):
                S.a(f'<path d="M{x + 25 + i * 11} {M + 24}L{x + 40 + i * 11} {M - 24}" stroke="var(--ink)" stroke-width="1.3"/>')
            top = M - 28
        elif sym == "press":
            S.a(f'<rect class="eq" x="{x}" y="{M - 45}" width="{w}" height="80"/>')
            for i in range(12):
                S.a(f'<path d="M{x + 18 + i * 11} {M - 38}V{M + 28}" stroke="var(--ink)" stroke-width="1.4"/>')
            top = M - 45
        else:  # pump
            px = x + 22
            S.pump(px, M)
            S.path(f"M{px + 18} {M}H{x + w}")
            S.valve(px + 40, M, "nrv")
            if st.get("duty", "1W+1S") == "1W+1S":
                S.path(f"M{x - 10} {M}V{M + 60}H{px - 18}")
                S.pump(px, M + 60)
                S.path(f"M{px + 18} {M + 60}H{x + w - 10}V{M}")
                S.valve(px + 40, M + 60, "nrv")
                S.path(f"M{x} {M}H{px - 18}")
                ylab = M + 110
            else:
                S.path(f"M{x} {M}H{px - 18}")
                ylab = M + 42
            S.label(px + 10, ylab, tag, name, size, 16)
            return dict(top=M - 18, ix=x, iy=M, out=(x + w, M), cx=px, obot=None, attach=(px, M - 18), extra=0, inline=True)
        if sym in ("uv", "hx", "cartridge"):
            S.label(cx, M + (85 if sym == "cartridge" else 44), tag, name, size, 16)
            g = dict(top=top, ix=x, iy=M, out=(x + w, M), cx=cx, obot=None, attach=(cx, top), extra=0, inline=True)
        else:
            S.label(cx, top - 44, tag, name, size, 24)
            g = dict(top=top - 60, ix=x, iy=M, out=(x + w, M), cx=cx, obot=(cx, M + (35 if sym == "press" else 28)), attach=(cx, top), extra=0, inline=True)
    elif sym == "evaporator":
        top, bot = M - 180, M + 20
        for i in range(3):
            cx_ = x + 20 + i * 70
            S.a(f'<rect class="eq" x="{x + i * 70}" y="{top}" width="40" height="{bot - top}" rx="18"/>')
            S.a(f'<path d="M{x + i * 70 + 8} {top + 50}H{x + i * 70 + 32}M{x + i * 70 + 8} {top + 120}H{x + i * 70 + 32}" stroke="var(--rule)" stroke-width="1.5"/>')
            if i < 2:
                S.path(f"M{cx_} {top}V{top - 14}H{cx_ + 70}V{top}", "ln vap")
        S.label(x + 115, top - 70, tag, name, size, 34)
        g = dict(top=top - 86, ix=x + 8, iy=top + 20, out=(x + 180, M), cx=x + 90, obot=(x + 90, bot), attach=(x + 90, top - 14), extra=0, side_in=True)
    elif sym == "dryer":
        top, bot = M - 180, M + 20
        cx = x + 30
        S.a(f'<rect class="eq" x="{x}" y="{top}" width="60" height="{bot - top}" rx="8"/><rect class="eq" x="{cx - 10}" y="{top - 22}" width="20" height="16"/>'
            f'<path d="M{cx} {top - 6}V{bot - 20}" stroke="var(--ink)" stroke-width="1.5"/><path d="M{x + 60} {top + 30}h14v-20" fill="none" stroke="var(--ink)" stroke-width="1.2"/>')
        S.label(cx + 70, top - 70, tag, name, size, 26)
        g = dict(top=top - 86, ix=x, iy=top + 40, out=(x + 60, M), cx=cx, obot=(cx, bot), attach=(cx + 20, top), extra=0, side_in=True)
    return g


OUT_CLS = {"sludge": "ln sl", "reject": "ln rj", "regen": "ln rj", "backwash": "ln rj", "oil": "ln rj",
           "screenings": "ln rj", "condensate": "ln pm", "permeate": "ln pm", "filtrate": "ln", "solids": "ln",
           "vapour": "ln vap", "recycle": "ln sl", "drain": "ln rj"}


def draw(sysdef, project, funcs):
    S = Sheet(funcs)
    flow_d = float(project.get("flow_m3d", 100)); hours = float(project.get("hours", 20))
    q0 = flow_d / hours
    M = 390; letters = iter("ABCDEFGHJKLMNPQRSTUVWXYZ")
    rows = 0; W = 0
    for tr in sysdef["trains"]:
        if rows:
            M += ROW_H
        rows += 1
        lcls = {"sludge": "ln sl", "air": "ln air"}.get(tr.get("line"), "ln")
        S.text(20, M - 345, tr.get("title", "").upper(), "tag hd", "start")
        S.a(f'<path d="M14 {M - 370}H{MAXW + 10}" stroke="var(--rule)"/>')
        q = q0 * tr.get("flow_factor", 1)
        S.text(30, M - 12, tr.get("from", ""), "op", "start")
        xc = 150
        S.path(f"M30 {M}H{xc}", lcls)
        S.a(f'<path d="M140 {M - 5}L150 {M}L140 {M + 5}" fill="none" stroke="var(--ink)"/>')
        for st in tr["steps"]:
            sym = st["symbol"]
            n_i = len(st.get("instruments", []))
            doses = st.get("dosing", [])
            sw = sym_width(st)
            pre = 40 if sym in GRAVITY else 10
            need = len(doses) * 80 + pre + max(sw, n_i * 40) + 70
            if xc + need > MAXW and xc > 200:
                L = next(letters)
                S.path(f"M{xc} {M}H{xc + 30}", lcls)
                S.a(f'<path class="eq" d="M{xc + 30} {M - 14}h22l12 14l-12 14h-22z"/><text x="{xc + 46}" y="{M + 5}" class="tag" text-anchor="middle">{L}</text>')
                W = max(W, xc + 80)
                M += ROW_H; rows += 1
                S.a(f'<path class="eq" d="M20 {M - 14}h22l12 14l-12 14h-22z"/><text x="36" y="{M + 5}" class="tag" text-anchor="middle">{L}</text>')
                xc = 54
            # dosing at inlet
            for chem in doses:
                dx = xc + 40
                S.path(f"M{xc} {M}H{xc + 80}", lcls)
                S.path(f"M{dx} {M + 180}V{M + 164}M{dx} {M + 136}V{M}", "ln ch")
                S.a(f'<circle class="eq" cx="{dx}" cy="{M + 150}" r="14"/>')
                S.text(dx, M + 154, "M", "sub")
                S.valve(dx, M + 60, "nrv", -90)
                dt = S.tag("DT"); dp = "DP-" + dt.split("-")[1]
                S.a(f'<rect class="eq" x="{dx - 28}" y="{M + 180}" width="56" height="50" rx="3"/>')
                S.text(dx, M + 210, dt, "tag sm")
                for i, ln in enumerate(wrap_text(chem, 12)[:2]):
                    S.text(dx, M + 246 + i * 12, ln)
                S.text(dx + 18, M + 154, dp, "sub", "start")
                S.eq.append((f"{dt} / {dp}", f"{chem} dosing tank & pump", "Tank + metering pump, 1W+1S"))
                xc += 80
            # balloon spread may need more room on the left
            spread = n_i * 40
            extra_left = max(0, (spread - sw) / 2)
            bx0 = xc + pre + extra_left
            if sym in GRAVITY:
                rx = xc + 20 + extra_left
                S.path(f"M{xc} {M}H{rx}", lcls)
            tag = S.tag(st.get("prefix", "U"))
            qi = q * st.get("q_factor", 1)
            size = size_text(st, qi)
            g = draw_unit(S, st, bx0, M, tag, size)
            if sym in GRAVITY:
                if g.get("side_in"):
                    S.path(f"M{rx} {M}V{g['iy']}H{g['ix']}", lcls, arrow=True)
                else:
                    S.path(f"M{rx} {M}V{g['top'] - 30 if sym != 'clarifier' else g['top'] - 14}H{g['ix']}V{g['iy']}", lcls, arrow=True)
            elif sym != "pump":
                S.path(f"M{xc} {M}H{g['ix']}", lcls)
            else:
                S.path(f"M{xc} {M}H{g['ix']}", lcls)
            S.eq.append((tag, st.get("name", ""), size))
            # instruments
            ins = st.get("instruments", [])
            if ins:
                ax, ay = g["attach"]
                yb = g["top"] - (62 if sym in GRAVITY and not g.get("side_in") and sym != "clarifier" else 40)
                x0 = ax - (len(ins) - 1) * 20
                for i, f in enumerate(ins):
                    S.balloon(x0 + i * 40, yb, ax + (i - (len(ins) - 1) / 2) * 10, ay, f, f"{tag} {st.get('name', '')}")
            # side outputs
            outs = st.get("outputs", [])
            if outs and g.get("obot"):
                ox0, oy0 = g["obot"]
                for i, o in enumerate(outs):
                    ox = ox0 + i * 26
                    dx = g.get("odx", 0)
                    d = f"M{ox} {oy0}V{M + 95}" if not dx else f"M{ox} {oy0}V{oy0 + 14}H{ox + dx}V{M + 95}"
                    S.path(d, OUT_CLS.get(o.get("kind"), "ln rj"), arrow=True, halo=True)
                    S.text(ox + dx, M + 112 + i * 14, o.get("to", o.get("kind", "")), "op")
            q *= st.get("flow_factor", 1)
            ox, oy = g["out"]
            xc = max(ox + g.get("extra", 0), g.get("right", 0)) + 10
            if g.get("extra", 0) or True:
                S.path(f"M{ox} {M}H{xc}", lcls)
        # train end
        S.path(f"M{xc} {M}H{xc + 130}", lcls, arrow=True)
        S.text(xc + 130, M - 12, tr.get("to", ""), "op", "end")
        W = max(W, xc + 150)
    H = M + 300
    return S, max(W, 900), H


# ---------------------------------------------------------------- page
CSS = open(os.path.join(HERE, "page.css"), encoding="utf-8").read() if os.path.exists(os.path.join(HERE, "page.css")) else ""

DEFS = """<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="context-stroke"/></marker>
<pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path d="M0 0V8" stroke="var(--rule)" stroke-width="2"/></pattern>
<g id="v"><path class="vl" d="M-9-7L9 7V-7L-9 7Z"/></g>
<g id="nrv"><path class="vl" d="M-9-7L9 7V-7L-9 7Z"/><path d="M-9-7L9 7" stroke="var(--ink)" stroke-width="1.5"/><circle r="2.2" cx="-9" cy="-7" fill="var(--ink)"/></g>
<g id="cv"><path class="vl" d="M-9-7L9 7V-7L-9 7Z"/><path d="M0 0V-18" stroke="var(--ink)" stroke-width="1.5"/><path class="vl" d="M-9-18A9 9 0 0 1 9-18Z"/></g></defs>"""

LEGEND = """<div class="legend"><span><i></i>Process</span><span><i style="border-color:var(--perm)"></i>Permeate / condensate</span><span><i style="border-color:var(--rej)"></i>Reject / backwash / regen</span><span><i style="border-color:var(--sl)"></i>Sludge</span><span><i style="border-color:var(--chem);border-top-width:2px"></i>Dosing</span><span><i style="border-color:var(--cip);border-top-style:dashed"></i>Air / vapour</span>
<span><svg viewBox="-13 -11 26 22"><use href="#v"/></svg>Manual valve</span><span><svg viewBox="-13 -11 26 22"><use href="#nrv"/></svg>Check valve</span><span><svg viewBox="-13 -22 26 32"><use href="#cv"/></svg>Actuated valve</span><span><svg viewBox="0 -16 40 32"><path class="eq" d="M2 -14h22l12 14l-12 14h-22z"/></svg>Continuation</span></div>"""


def table(rows, heads):
    th = "".join(f"<th>{h}</th>" for h in heads)
    body = "".join("<tr>" + "".join(f'<td data-l="{h}">{E(str(c))}</td>' for h, c in zip(heads, r)) + "</tr>" for r in rows)
    return f'<table class="stack"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def page(sysdef, project, S, W, H):
    flow_d = float(project.get("flow_m3d", 100)); hours = float(project.get("hours", 20))
    title = f"{sysdef.get('title', project.get('system', 'Plant'))} P&ID — {flow_d:g} KLD"
    dno = project.get("drawing_no") or f"{project.get('project', 'SAMPLE')}-PID-001"
    meta = " · ".join(x for x in [project.get("project"), project.get("client"), f"Drawing {dno}", f"Rev {project.get('rev', 'A')}"] if x)
    basis = [("System", sysdef.get("code", "")), ("Capacity", f"{flow_d:g} KLD"), ("Operation", f"{hours:g} h/day"),
             ("Design flow", f"{flow_d / hours:.1f} m³/h")]
    bh = "".join(f'<div><small>{a}</small><b{" class=k" if i == 1 else ""}>{E(b)}</b></div>' for i, (a, b) in enumerate(basis))
    qual = project.get("quality") or {}
    qt = ""
    if qual:
        qt = "<h2>Inlet / outlet quality</h2>" + table([(k, v[0], v[1]) for k, v in qual.items()], ["Parameter", "Inlet", "Outlet"])
    notes = "".join(f"<li>{E(n)}</li>" for n in sysdef.get("notes", []) + project.get("notes", []))
    search = (f"Piping and instrumentation diagram for a {flow_d:g} KLD {sysdef.get('title', '')}. "
              "An engineering sheet with equipment symbols, tag balloons, dosing and side streams, followed by design basis, equipment and instrument lists.")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(str(project.get('project', 'Plant')))} P&amp;ID</title>
<meta name="claude:search" content="{E(search)}">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Condensed:wght@400;600&family=IBM+Plex+Sans:wght@400;600&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<section class="band"><div class="wrap">
<div class="head"><div><h1>{E(title)}</h1><p>{E(meta)} · Generated drawing, verify before construction</p></div>
<div class="tools"><button id="fit" aria-pressed="true">Fit to width</button><button id="full" aria-pressed="false">Full size</button></div></div>
<div class="sheet scroll" id="sheet"><svg viewBox="0 0 {W:.0f} {H:.0f}" role="img" aria-label="{E(title)}">{DEFS}
{''.join(S.o)}<text x="20" y="{H - 14:.0f}" class="op">Sizes indicative, from design flow and library rules. Verify with process design before construction.</text></svg></div>
<p class="hint">On a phone, use Full size and scroll sideways.</p>
{LEGEND}
</div></section>
<section class="band" style="padding-top:0"><div class="wrap">
<h2>Design basis</h2><div class="basis">{bh}</div>
{qt}
<div class="grid" style="margin-top:24px"><div><h2>Equipment list</h2>{table(S.eq, ['Tag', 'Description', 'Size / rating'])}</div>
<div><h2>Instrument list</h2>{table(S.ins, ['Tag', 'Service', 'Function'])}</div></div>
{f'<h2 style="margin-top:24px">Notes</h2><ul>{notes}</ul>' if notes else ''}
</div></section>
<script>{{const s=document.getElementById('sheet'),f=document.getElementById('fit'),u=document.getElementById('full'),svg=s.querySelector('svg');
const set=x=>{{s.classList.toggle('full',x);svg.style.width=x?'{W:.0f}px':'';f.setAttribute('aria-pressed',!x);u.setAttribute('aria-pressed',x)}};
f.addEventListener('click',()=>set(false));u.addEventListener('click',()=>set(true));}}</script>
</body></html>"""


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    libs = [os.path.join(SKILL, "library")]
    for i, a in enumerate(argv):
        if a == "--lib" and i + 1 < len(argv):
            libs.append(argv[i + 1]); args.remove(argv[i + 1])
    if len(args) != 2:
        sys.exit(__doc__)
    project = load(args[0])
    pdir = os.path.dirname(os.path.abspath(args[0]))
    for d in project.get("library_dirs", []):
        libs.append(os.path.join(pdir, d))
    if str(project.get("system", "")).upper() in ("RO", "RO-DETAILED"):
        import ro_detail
        out = ro_detail.build(project)
    else:
        units, systems, funcs = load_library(libs)
        sysdef = resolve(project, units, systems)
        S, W, H = draw(sysdef, project, funcs)
        out = page(sysdef, project, S, W, H)
    with open(args[1], "w", encoding="utf-8") as fh:
        fh.write(out)
    print("wrote", args[1])


if __name__ == "__main__":
    main(sys.argv)
