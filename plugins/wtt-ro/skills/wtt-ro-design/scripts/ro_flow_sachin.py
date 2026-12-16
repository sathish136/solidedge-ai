"""RO plant in operation - HD clip of the Sachin CETP RO skid (WTT-0528, REV02 model; Z up).

    python -I ro_flow_sachin.py [--fps 25] [--size 1920x1080] [--quick] [--out folder]

REV-05 of the skid links 451 parts to \\\\10.15.5.7 (not reachable here), so the complete REV02 model is used.
Unlike WTT-0447 its pipes are plain parts without line names: each WTT-0528-300-xx spool is one line (titles from the
spool drawings), and the flow direction inside a spool comes from walking its pipes as a network from the pump /
spool it starts at or ends in.

What runs, stage by stage (4 stages, 41 : 19 : 9 : 5 vessels, stage from the permeate hose st-1 / st-2 / st-331 /
4STAGE next to each vessel):
* feed (green) into the 4 CRN 64-6 HP pumps, HP feed (deep green) to stage 1, reject / concentrate (red) through the
  stage 2 / 3 / 4 pumps to the next stage and out through the final reject line, permeate (blue) per stage to its
  flow meter and the permeate header
* vessels in glass: feed -Y -> +Y; stage 1 green turning red, stages 2-4 red, permeate blue in the centre tube
* every HP / booster pump in glass with its impeller stack turning
* pneumatic butterfly / 3-way / globe valves on a running line go red -> green as the line starts (a yellow position
  indicator on a vertical actuator turns 90 deg)
* EMFM and PT read-outs (illustrative values)
"""
import json
import math
import os
import random
import re
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402
import se_animate as sa  # noqa: E402
import plant_animate as pa  # noqa: E402
from ct_animate import box, cyl, cluster, place, _restyle  # noqa: E402
from ro_flow_animate import SVC, Display, pump_core, impellers, turn, _bdist, pad  # noqa: E402
import ro_operator as rop  # noqa: E402

RO_528 = (r"\\10.15.5.57\Design share\PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO"
          r"\WTT-0528-000-00-00-00-REV02\WTT-0528-300-00-00-00.asm")
# spool -> service, the step it runs in, and the pump / spool / place the water comes from or goes to
SPOOLS = {"26": ("feed", "in", "to", "hpp1"), "02": ("hp", "hp", "from", "hpp1"), "15": ("hp", "hp", "from", "s02"),
          "11": ("rej", "rej1", "to", "s03"), "03": ("rej", "rej1", "to", "hpp2"), "04": ("rej", "st2", "from", "hpp2"),
          "05": ("rej", "rej2", "to", "hpp3"), "06": ("rej", "st3", "from", "hpp3"),
          "07": ("rej", "rej3", "to", "hpp4"), "08": ("rej", "st4", "from", "hpp4"),
          "09": ("rej", "drain", "from", "ves4"),
          "17": ("perm", "perm1", "to", "s21"), "18": ("perm", "perm2", "to", "s21"), "19": ("perm", "perm3", "to", "s21"),
          "20": ("perm", "perm4", "to", "s21"), "21": ("perm", "header", "from", "s17")}
HOSE_STAGE = {"17": 1, "18": 2, "19": 3, "20": 4}
PT_BAR = {"in": 2.1, "hp": 11.8, "rej1": 10.9, "st2": 14.2, "rej2": 13.1, "st3": 16.4, "rej3": 15.5, "st4": 18.2,
          "drain": 17.1, "perm1": 1.4, "perm2": 1.3, "perm3": 1.2, "perm4": 1.1, "header": 1.0}
FM_M3H = {"perm1": 52.4, "perm2": 21.6, "perm3": 9.8, "perm4": 4.6, "header": 88.4}
VALVE = r"PBFV|3WAY|PNEUMATIC[-_]BV|GLOBE[-_]VALVE"
UP = 2


def survey(tops, units):
    base = lambda u: os.path.basename(u["file"])  # noqa: E731
    top_file = {t["top"]: os.path.basename(t["file"]) for t in tops}
    # the spools are small: open every one of them fully (pieces() stops at its budget)
    shut = [u for u in units if u["asm"] and u["n"]]
    for u in shut:
        units = [x for x in units if x is not u] + _open_all(u)
    for u in units:
        m = re.search(r"-300-(\d\d)-00-00", top_file.get(u["top"], ""), re.I)
        u["spool"] = m.group(1) if m else None
    S = dict(units=units)
    S["panels"] = [t for t in tops if t["box"] and re.search(r"panel-\d+x\d+", top_file[t["top"]], re.I)]
    S["mankin"] = [t for t in tops if t["box"] and re.search(r"MANKIN|MANNEQUIN|HUMAN", top_file[t["top"]], re.I)]
    S["vessels"] = [u for u in units if re.search(r"PROTEC_PV|PSI_|PRESSURE_VESSEL", base(u), re.I) and max(pa._dims(u["box"])) > 3]
    hoses = [u for u in units if u["spool"] in HOSE_STAGE and re.match(r"(st[-_.\d]|4STAGE)", base(u), re.I)]
    S["stage_of"] = {}
    for v in S["vessels"]:
        c = sa._centre(v["box"])
        h = min(hoses, key=lambda h: math.dist((c[0], c[2]), (sa._centre(h["box"])[0], sa._centre(h["box"])[2]))) if hoses else None
        S["stage_of"][id(v)] = HOSE_STAGE[h["spool"]] if h else 1
    pumps = {}
    for u in units:
        f = base(u)
        if not re.search(r"CRN", f, re.I):
            continue
        k = "hpp2" if re.search(r"HPP02", f, re.I) else "hpp3" if re.search(r"HPP03", f, re.I) else \
            "hpp4" if re.search(r"HPP04", f, re.I) else "hpp1"
        pumps.setdefault(k, []).append(u)
    S["pumps"] = pumps
    S["emfm"] = [u for u in units if re.search(r"EMFM", base(u), re.I) and max(pa._dims(u["box"])) > 0.1]
    S["pt"] = [u for u in units if re.search(r"pressure_transmitter", base(u), re.I)]
    S["valves"] = [u for u in units if re.search(VALVE, base(u), re.I) and u["spool"] in SPOOLS]
    S["spools"] = {}
    for u in units:
        if u["spool"]:
            S["spools"].setdefault(u["spool"], []).append(u)
    return S


def _open_all(u, limit=600):
    out, todo = [], [u]
    while todo:
        x = todo.pop()
        if x["asm"] and x["n"] and len(out) + len(todo) + x["n"] <= limit:
            kids = []
            for i in range(1, x["n"] + 1):
                try:
                    kids.append(pa._piece(x["obj"].SubOccurrences.Item(i), x["depth"] + 1, x["top"], x))
                except Exception:
                    pass
            kids = [k for k in kids if k["box"] and k["visible"]]
            if kids:
                todo += kids
                continue
        out.append(x)
    return out


def _ends(u):
    b = u["box"]
    d = pa._dims(b)
    k = max(range(3), key=lambda i: d[i])
    c = sa._centre(b)
    p0, p1 = list(c), list(c)
    p0[k], p1[k] = b[0][k], b[1][k]
    return tuple(p0), tuple(p1), sorted(d)[1]


def flow_network(parts, ref, how):
    """pipes of one spool -> [(start, end, od, unit)] in the flow direction.  The pipes are joined end to end
    wherever two ends are closer than an elbow / reducer can bridge, then walked from the end nearest ref
    ('from') or towards it ('to'); a pipe the walk cannot reach goes by its own ends' distance to ref"""
    segs = []
    for u in parts:
        f = os.path.basename(u["file"])
        if not re.search(r"PIPE_DN|^st[-_.\d]|^4STAGE", f, re.I):
            continue
        a, b, od = _ends(u)
        if math.dist(a, b) < 0.12 or od < 0.025:
            continue
        segs.append([a, b, od, u])
    if not segs:
        return []
    nodes = [(i, e) for i in range(len(segs)) for e in (0, 1)]
    pos = lambda n: segs[n[0]][n[1]]  # noqa: E731
    adj = {n: [] for n in nodes}
    for i, s in enumerate(segs):
        adj[(i, 0)].append(((i, 1), math.dist(s[0], s[1])))
        adj[(i, 1)].append(((i, 0), math.dist(s[0], s[1])))
    for x in range(len(nodes)):
        for y in range(x + 1, len(nodes)):
            n1, n2 = nodes[x], nodes[y]
            if n1[0] == n2[0]:
                continue
            d = math.dist(pos(n1), pos(n2))
            if d < 1.7 * max(segs[n1[0]][2], segs[n2[0]][2]) + 0.05:
                adj[n1].append((n2, d))
                adj[n2].append((n1, d))
    root = min(nodes, key=lambda n: math.dist(pos(n), ref))
    dist = {root: 0.0}
    todo = [(0.0, root)]
    import heapq
    while todo:
        d, n = heapq.heappop(todo)
        if d > dist.get(n, 1e9):
            continue
        for m, w in adj[n]:
            if d + w < dist.get(m, 1e9):
                dist[m] = d + w
                heapq.heappush(todo, (d + w, m))
    out = []
    for i, (a, b, od, u) in enumerate(segs):
        da, db = dist.get((i, 0)), dist.get((i, 1))
        if da is None or db is None:
            da, db = math.dist(a, ref), math.dist(b, ref)
        a_first = da < db if how == "from" else da > db
        out.append((a, b, od, u) if a_first else (b, a, od, u))
    return out


def animate_sachin(asm=None, out_dir=None, log=print, fps=25, size=(1920, 1080), quick=False, intro=False):
    """intro = stop after the operator / HMI chapter (to check the walk and the press at full timing)"""
    asm = asm or RO_528
    out_dir = out_dir or os.path.join(pa.OUT_ROOT, "RO WTT-0528 SACHIN HD")
    T = (lambda s: max(0.12, s * 0.08)) if quick else (lambda s: s)
    rnd = random.Random("wtt-ro-528")

    def body(app, doc, path, folder, name, tops, units, mb, saved):
        say = log
        S = survey(tops, units)
        units = S["units"]
        st = S["stage_of"]
        say(f"Sachin RO: {len(S['vessels'])} vessels ({', '.join(f'stage {k}: {sum(1 for v in st.values() if v == k)}' for k in (1, 2, 3, 4))}), "
            f"pumps {[(k, len(v)) for k, v in S['pumps'].items()]}, {len(S['emfm'])} EMFM, {len(S['pt'])} PT, "
            f"{len(S['valves'])} valves on running lines, spools {sorted(S['spools'])}")
        ves_end = {k: sa._centre(sa._union([v["box"] for v in S["vessels"] if st[id(v)] == k])) for k in (1, 2, 3, 4)
                   if any(st[id(v)] == k for v in S["vessels"])}

        def ref_point(r, parts):
            if r in S["pumps"]:
                return sa._centre(sa._union([u["box"] for u in S["pumps"][r]]))
            if r.startswith("s") and r[1:] in S["spools"]:          # where this spool meets the other one
                other = S["spools"][r[1:]]
                best = min(((_bdist(sa._centre(p["box"]), q["box"]), sa._centre(p["box"])) for p in parts for q in other),
                           key=lambda t: t[0])
                return best[1]
            if r.startswith("ves") and int(r[3:]) in ves_end:
                c = list(ves_end[int(r[3:])])
                c[1] = max(v["box"][1][1] for v in S["vessels"])        # concentrate end (+Y)
                return tuple(c)
            return sa._centre(sa._union([p["box"] for p in parts]))
        lines = {}
        for sp, (svc, key, how, ref) in SPOOLS.items():
            parts = S["spools"].get(sp)
            if not parts:
                continue
            lines[sp] = dict(svc=svc, key=key, segs=flow_network(parts, ref_point(ref, parts), how))
        say("lines: " + ", ".join(f"{sp}={ln['key']}({len(ln['segs'])})" for sp, ln in sorted(lines.items())))
        fold = os.path.join(folder, "ANIMATION")
        os.makedirs(fold, exist_ok=True)
        groups = {}

        def add(key, part, unit, start, period, speed, colour):
            g = groups.setdefault(key, dict(items=[], unit=unit, period=period, speed=speed, colour=colour))
            g["items"].append((part, unit, start))
        for sp, ln in lines.items():
            col, _tint, ms = SVC[ln["svc"]]
            for a, b, od, _u in ln["segs"]:
                L = math.dist(a, b)
                if L < 0.22:
                    continue
                idia = 0.88 * od
                P, Ls = 0.16 if od > 0.05 else 0.12, 0.07
                part = cyl(fold, min(0.022, 0.22 * idia), Ls)
                _rot, unit = sa._axis_rot(a, b)
                ax = max(range(3), key=lambda i: abs(unit[i]))
                side = [0.0, 0.0, 0.0]
                side[(ax + 1) % 3] = 1.0
                for j in range(2 if idia > 0.08 else 1):
                    r = 0.2 * idia * (1 if j else -1) if idia > 0.08 else 0.0
                    x = rnd.uniform(0, P)
                    while x + Ls <= L - P:
                        add((ln["key"], ln["svc"], unit), part, unit, tuple(a[i] + unit[i] * x + side[i] * r for i in range(3)),
                            P, ms / fps, col)
                        x += P
        # vessels: feed -Y -> +Y, stage 1 green turning red half way, stages 2-4 concentrate, permeate core
        stk = cyl(fold, 0.02, 0.18)
        Pv, Pp = 0.55, 0.40
        Yp = (0.0, 1.0, 0.0)
        for v in S["vessels"]:
            b = v["box"]
            d = pa._dims(b)
            Lv = 0.9 * d[1]
            rin = 0.36 * min(d[0], d[2])
            c = sa._centre(b)
            a = (c[0], b[0][1] + 0.05 * d[1], c[2])
            s_ = st[id(v)]
            for j in range(4):
                ang = 2 * math.pi * j / 4 + 0.4
                x = rnd.uniform(0, Pv)
                while x + 0.18 <= Lv - Pv:
                    svc = "feed" if s_ == 1 and x + 0.09 < Lv / 2 else "rej"
                    add((f"ves{s_}", svc, Yp), stk, Yp, (a[0] + 0.62 * rin * math.cos(ang), a[1] + x, a[2] + 0.62 * rin * math.sin(ang)),
                        Pv, 0.6 / fps, SVC[svc][0])
                    x += Pv
            x = rnd.uniform(0, Pp)
            while x + 0.18 <= Lv - Pp:
                add((f"ves{s_}", "perm", Yp), stk, Yp, (a[0], a[1] + x, a[2]), Pp, 0.5 / fps, SVC["perm"][0])
                x += Pp
        movers = {}
        sig = zlib.crc32(repr(sorted((k, len(g["items"])) for k, g in groups.items())).encode()) % 100000
        for (stg, svc, unit), g in groups.items():
            dname = "XYZ"[max(range(3), key=lambda i: abs(unit[i]))] + ("P" if max(unit) > 0 else "N")
            f = cluster(app, fold, f"S{svc.upper()}_{stg}_{dname}_{len(g['items'])}_{sig}", g["colour"], None, g["items"])
            movers.setdefault(stg, []).append(dict(file=f, kind="line", a=(0.0, 0.0, 0.0), unit=unit, rot=(0, 0, 0),
                                                   period=g["period"], s=0.0, speed=g["speed"], on=False, svc=svc))
        doc.Activate()
        for m in [m for ms in movers.values() for m in ms]:
            occ = doc.Occurrences.AddWithTransform(m["file"], *m["a"], *m["rot"])
            saved["added"].append(occ)
            for a_, v_ in (("Visible", False), ("CoordinateSystemsVisible", False)):
                try:
                    setattr(occ, a_, v_)
                except Exception:
                    pass
            m["occ"] = occ
        for u in units:                               # the scale mannequins stand in front of every close-up
            if re.search(r"MANKIN|MANNEQUIN|HUMAN", os.path.basename(u["file"]), re.I):
                saved["pieces"].append(dict(obj=u["obj"], Visible=True))
                u["obj"].Visible = False
        _restyle(doc, S["vessels"], "WTT-GLASS-RO-VESSEL", (0.86, 0.91, 0.97), 0.22, saved)
        for svc in SVC:
            segs = [u for ln in lines.values() if ln["svc"] == svc for *_x, u in ln["segs"]]
            _restyle(doc, segs, f"WTT-GLASS-RO-{svc.upper()}", SVC[svc][1], 0.38, saved)
        # pumps: each CRN in glass with its impeller stack
        pumps = {}
        for key, us in S["pumps"].items():
            for i, u in enumerate(us):
                P = pump_core([u], UP)
                b = u["box"]                          # one closed part (motor + pump): stack in the pump end
                h = b[1][2] - b[0][2]
                P.update(D=0.55 * min(b[1][0] - b[0][0], b[1][1] - b[0][1]), a0=b[0][2] + 0.14 * h, a1=b[0][2] + 0.52 * h,
                         glass=[u], top=None)
                c = (P["c"][0], P["c"][1], P["a0"])
                occs = []
                for f in impellers(app, fold, P, f"{key}{i}"):
                    doc.Activate()
                    occ = doc.Occurrences.AddWithTransform(f, 0, 0, 0, 0, 0, 0)
                    occ.PutMatrix([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *c, 1], True)
                    occ.CoordinateSystemsVisible = False
                    saved["added"].append(occ)
                    occs.append(occ)
                _restyle(doc, P["glass"], "WTT-GLASS-RO-PUMP", (0.84, 0.90, 0.97), 0.26, saved)
                pumps.setdefault(key, []).append(dict(occs=occs, c=c, P=P))
        say("pumps: " + ", ".join(f"{k} x{len(v)} ({v[0]['P']['n']} stages)" for k, v in pumps.items()))
        # read-outs: on top of each instrument, facing out of the skid along X or Y
        sk = sa._union([v["box"] for v in S["vessels"]])
        skc = sa._centre(sk)
        st_f = sa._style(doc, "WTT-FLOW-RO-DIGF", (0.25, 1.0, 0.40))
        st_p = sa._style(doc, "WTT-FLOW-RO-DIGP", (1.0, 0.72, 0.10))
        st_bg = sa._style(doc, "WTT-FLOW-RO-PANEL", (0.04, 0.05, 0.07))
        segs_all = [(ln["key"], ln["svc"], u_) for ln in lines.values() for *_x, u_ in ln["segs"]]

        def line_near(p, svc=None):
            cand = [s for s in segs_all if svc is None or s[1] == svc]
            return min(cand, key=lambda s: _bdist(p, s[2]["box"]))[0] if cand else None

        def mount(b, k, gap):
            c = sa._centre(b)
            off = [c[0] - skc[0], c[1] - skc[1]]
            nax = 0 if abs(off[0]) / max(sk[1][0] - sk[0][0], 1e-3) > abs(off[1]) / max(sk[1][1] - sk[0][1], 1e-3) else 1
            face = 1 if off[nax] > 0 else -1
            at = [c[0], c[1], b[1][2] + 0.5 * Display.H * k + gap]
            return tuple(at), face, nax
        disp = {}
        for u in S["emfm"]:
            c = sa._centre(u["box"])
            grp = line_near(c, "perm") or "header"
            k = min(1.0, 0.9 * max(pa._dims(u["box"])[:2]) / Display.W)
            at, face, nax = mount(u["box"], k, 0.02)
            disp[f"FT{len(disp)}"] = dict(d=Display(doc, fold, at, st_f, st_bg, saved, "FT", face, k, 0.04, UP, nax),
                                          tgt=FM_M3H.get(grp, 5.0), grp=grp)
        for u in S["pt"]:
            c = sa._centre(u["box"])
            grp = line_near(c)
            if grp is None or _bdist(c, min((s[2] for s in segs_all if s[0] == grp), key=lambda q: _bdist(c, q["box"]))["box"]) > 0.6:
                continue                                    # a PT on a CIP / flush line: idle
            at, face, nax = mount(u["box"], 0.6, 0.03)
            disp[f"PT{len(disp)}"] = dict(d=Display(doc, fold, at, st_p, st_bg, saved, "PT", face, 0.6, 0.03, UP, nax),
                                          tgt=PT_BAR.get(grp, 10.0), grp=grp)
        # valves on running lines: red, then green when their line starts; indicator on a vertical actuator
        st_shut = sa._style(doc, "WTT-FLOW-RO-VSHUT", (0.90, 0.10, 0.08))
        st_open = sa._style(doc, "WTT-FLOW-RO-VOPEN", (0.10, 0.85, 0.25))
        st_ind = sa._style(doc, "WTT-FLOW-RO-VIND", (1.00, 0.86, 0.10))
        valves = []
        for u in S["valves"]:
            key = SPOOLS[u["spool"]][1]
            d = pa._dims(u["box"])
            act = max(range(3), key=lambda i: d[i])
            v = dict(u=u, key=key, open=False, turn=None)
            _restyle(doc, [u], "WTT-FLOW-RO-VSHUT", (0.90, 0.10, 0.08), None, saved)
            if act == UP:
                run_ax = min((0, 1), key=lambda i: d[i])
                L = 0.8 * max(d[0], d[1])
                top = list(sa._centre(u["box"]))
                top[2] = u["box"][1][2] + 0.008
                dvec = tuple(float(i == run_ax) for i in range(3))
                bar = box(fold, (L, 0.012, 0.03))
                try:
                    ind = place(doc, bar, bar.along(dvec, tuple(top[i] - dvec[i] * L / 2 for i in range(3))), st_ind, saved)
                    v["turn"] = pa.Spinner([dict(obj=se.dyn(ind), depth=0, parent=None, name="valve")], tuple(top), (0.0, 0.0, 1.0),
                                           0.0, fps, say)
                    saved["spinners"].append(v["turn"])
                    turn(v, math.pi / 2)
                except Exception as ex:
                    say(f"valve indicator skipped: {str(ex)[:60]}")
                    v["turn"] = None
            valves.append(v)
        # operator and HMI: the control panel the model's own mannequin stands at; the HMI on its door, the
        # operator walks in along the walkway, turns to the panel and presses START
        hmi = op = None
        if S["panels"] and S["mankin"]:
            cen = lambda b: sa._centre(b)  # noqa: E731
            pan, man = min(((p, m) for p in S["panels"] for m in S["mankin"]),
                           key=lambda pm: math.dist(cen(pm[0]["box"])[:2], cen(pm[1]["box"])[:2]))
            pb, mc = pan["box"], cen(man["box"])
            d = pa._dims(pb)
            nax = min((0, 1), key=lambda i: d[i])
            n = tuple(float(i == nax) * (1 if mc[nax] > cen(pb)[nax] else -1) for i in range(3))
            hmi = rop.HMI(doc, fold, pb, n, saved, rop.ro_pages(fold, PT_BAR, FM_M3H), UP)
            B = hmi.start_button()
            fwd = tuple(-c for c in n)
            rgt = rop._unit(rop._cross(fwd, rop.Z))
            stand = rop._add(B, rop._mul(n, 0.42), rop._mul(rgt, 0.05))   # right of the screen: it stays in view
            walk0 = rop._add(stand, rop._mul(rgt, 2.4))
            op = rop.Operator(doc, fold, walk0, rop._mul(rgt, -1), man["box"][0][2], saved, fps)
            say(f"operator: HMI on {os.path.basename(pan['file'])} facing {n}, floor {man['box'][0][2]:.3f}")
        say(f"props: {sum(len(g['items']) for g in groups.values())} streaks in {sum(len(x) for x in movers.values())} groups, "
            f"{sum(len(x) for x in pumps.values())} pumps, {len(disp)} read-outs, {len(valves)} valves")
        # ---- movie
        movie = pa.Movie(app, doc, folder, name, fps, size, say)
        movie.preview = (1280, 720)
        movie.jpg_every = 2 if intro else 5
        movie.mode, movie.legend = "system", ["feed", "permeate", "reject"]
        tickers = []
        started = set()

        def start_lines(*keys):
            for k in keys:
                for m in movers.get(k, []):
                    if m not in movie.streams:
                        movie.streams.append(m)
                    m["on"] = True
                    m["occ"].Visible = True

        def read(*grps):
            for x in disp.values():
                if x["grp"] in grps:
                    x["d"].on = True

        def run(*keys):
            start_lines(*keys)
            read(*keys)

        def start_pump(key):
            if key in started:
                return
            started.add(key)
            for r in pumps.get(key, []):
                sp = pa.Spinner([dict(obj=se.dyn(o), depth=0, parent=None, name=key) for o in r["occs"]], r["c"], (0.0, 0.0, 1.0),
                                1.2, fps, say)
                saved["spinners"].append(sp)
                movie.spinners.append(sp)

        def open_valves(key, seconds=1.1):
            n = max(1, int(fps * T(seconds)))
            for v in valves:
                if v["key"] != key or v["open"]:
                    continue
                v["open"] = True
                k = [0]

                def step(v=v, k=k):
                    k[0] += 1
                    if v["turn"]:
                        turn(v, math.pi / 2 * (1 - sa._ease(min(1.0, k[0] / n))))
                    if k[0] >= n:
                        try:
                            v["u"]["obj"].Style = st_open
                        except Exception:
                            pass
                        return False
                tickers.append(step)
        tick = [0]

        def meters():
            tick[0] += 1
            if tick[0] % 5:
                return
            for x in disp.values():
                if not x["d"].on:
                    continue
                dd = x["d"]
                dd.val += (x["tgt"] - dd.val) * 0.35
                dd.show(dd.val + (rnd.uniform(-0.15, 0.15) * max(0.3, x["tgt"] / 12) if abs(dd.val - x["tgt"]) < 0.3 else 0))

        def W(f=None):
            def go(i, n):
                meters()
                if op:
                    op.tick()
                for t in list(tickers):
                    if t() is False:
                        tickers.remove(t)
            return go
        V_ = lambda b, yaw, pitch, k=1.0, floor=1.5: pa._view(b, yaw, pitch, k, floor)  # noqa: E731
        ub = lambda us: sa._union([u["box"] for u in us])  # noqa: E731
        vbox = ub(S["vessels"])
        whole = sa._union([vbox] + [ub(v) for v in S["pumps"].values()])
        pbox = {k: pad(ub(v), 0.35) for k, v in S["pumps"].items()}
        sbox = {sp: ub(us) for sp, us in S["spools"].items()}
        y0, y1 = vbox[0][1], vbox[1][1]
        feed_end = ((vbox[0][0], y0 - 0.6, vbox[0][2]), (vbox[1][0], y0 + 0.9, vbox[1][2]))
        conc_end = ((vbox[0][0], y1 - 0.9, vbox[0][2]), (vbox[1][0], y1 + 0.6, vbox[1][2]))

        def oyaw(b, extra=0.0):
            """look at b from outside the skid: the camera stands on the side b sits on (yaw 0 = from -Y)"""
            c = sa._centre(b)
            return math.degrees(math.atan2(c[0] - skc[0], -(c[1] - skc[1]))) + extra

        def close(b, extra=0.0, pitch=18, k=1.0, floor=1.6):
            return V_(b, oyaw(b, extra), pitch, k, floor)

        def vshot(key, alt, extra=0.0):
            vs = [v["u"]["box"] for v in valves if v["key"] == key]
            return close(pad(sa._union(vs), 0.5), extra, 22, 1.0, 1.4) if vs else alt
        V = dict(over0=V_(whole, -40, 30, 0.95), over1=V_(whole, -20, 24, 0.85))
        hb = pbox.get("hpp1", whole)
        V["hpp1"] = close(hb, -20, 14, 0.9, 2.0)
        V["hpp1b"] = close(hb, 20, 18, 0.9, 2.0)
        V["feed_end"] = V_(feed_end, -25, 20, 0.9, 2.5)
        V["along"] = V_(vbox, -65, 34, 0.7)
        V["perm1"] = close(pad(sbox.get("17", feed_end), 0.2), 0, 16, 0.75, 2.0)
        V["hpp2"] = close(pbox.get("hpp2", whole), 0, 16, 1.0, 1.8)
        V["v_rej1"] = vshot("rej1", V["hpp2"], -15)
        V["hpp3"] = close(pbox.get("hpp3", whole), 0, 16, 1.0, 1.8)
        V["v_rej2"] = vshot("rej2", V["hpp3"], 15)
        V["hpp4"] = close(pbox.get("hpp4", whole), 0, 16, 1.0, 1.8)
        V["v_rej3"] = vshot("rej3", V["hpp4"], -15)
        V["drain"] = close(pad(sbox.get("09", conc_end), 0.2), 0, 28, 0.8, 2.5)
        fms = [u["box"] for u in S["emfm"]]
        V["fm"] = close(pad(sa._union(fms), 0.4), 0, 16, 0.9, 1.8) if fms else V["perm1"]
        V["wide"] = V_(whole, -30, 24, 0.95)
        drift = lambda v, dy: v[:4] + (v[4] + math.radians(dy), v[5])  # noqa: E731

        def hold(v, seconds, dy=6):
            movie.fly(v, drift(v, dy), T(seconds), W())
            return drift(v, dy)
        yaw_from = lambda v: math.degrees(math.atan2(v[0], -v[1]))  # noqa: E731 - camera on the side v points to
        page = (lambda name: hmi.page(name)) if hmi else (lambda name: None)  # noqa: E731
        if op:
            V["walk"] = V_(sa._union([(tuple(walk0[:2]) + (op.floor,), tuple(walk0[:2]) + (op.floor + 1.9,)),
                                      (tuple(stand[:2]) + (op.floor,), tuple(stand[:2]) + (op.floor + 1.9,))]),
                           yaw_from(rop._add(rop._mul(n, 0.5), rop._mul(rgt, -0.85))), 12, 0.85, 2.4)
            scr = sa._union([(hmi.at(0, 0), hmi.at(0, 0)), (hmi.at(*rop.PX), hmi.at(*rop.PX))])
            hb_ = sa._union([scr, (tuple(stand[:2]) + (op.floor + 0.8,), tuple(stand[:2]) + (op.floor + 1.85,))])
            # from the operator's left front: the screen is left of him, his right arm reaches across to START
            V["hmi"] = V_(pad(hb_, 0.15), yaw_from(rop._add(rop._mul(n, 0.7), rop._mul(rgt, -0.7))), 12, 0.9, 1.2)
            V["hmi_scr"] = V_(pad(scr, 0.10), yaw_from(rop._add(rop._mul(n, 0.9), rop._mul(rgt, -0.4))), 8, 1.0, 0.7)
        movie.chapter("WTT RO skid - Sachin CETP WTT-0528 (4 stages, 74 vessels)")
        movie.fly(V["over0"], V["over1"], T(2.5), W())
        cur = V["over1"]
        if op:
            movie.chapter("Operator at the RO control panel - HMI: START")
            op.walk(stand, T(2.6))
            op.turn(fwd, T(0.8))
            op.reach(B, T(1.0))
            op.press(n, 0.012, T(0.5), on_press=lambda: (page("pressed"), hmi.run_lamp()))
            op.hold(T(0.6))
            op.lower(T(0.8))
            op.walk(rop._add(stand, rop._mul(rgt, 0.55), rop._mul(n, 0.10)), T(1.0))   # steps aside: screen in view
            op.turn(fwd, T(0.6))
            movie.fly(cur, V["walk"], T(1.8), W())
            cur = hold(V["walk"], 1.0, 3)
            movie.fly(cur, V["hmi"], T(1.4), W())
            cur = hold(V["hmi"], 2.2, 2)
            movie.fly(cur, V["hmi_scr"], T(1.4), W())
            cur = hold(V["hmi_scr"], 1.2, 1)
            if intro:
                return movie
        movie.chapter("Feed water in - 4 high pressure pumps running, impellers inside")
        run("in")
        movie.fly(cur, V["hpp1"], T(3.0), W())
        start_pump("hpp1")
        run("hp")
        page("s1")
        cur = hold(V["hpp1"], 1.5)
        movie.fly(cur, V["hpp1b"], T(2.5), W())
        movie.chapter("Stage 1 - 41 vessels: feed in at the vessel ends, permeate in the centre tube")
        start_lines("ves1")
        movie.fly(V["hpp1b"], V["feed_end"], T(3.0), W())
        movie.fly(V["feed_end"], V["along"], T(3.0), W())
        movie.chapter("Stage 1 permeate")
        open_valves("perm1")
        movie.fly(V["along"], V["perm1"], T(2.5), W())
        run("perm1")
        cur = hold(V["perm1"], 1.5)
        movie.chapter("Stage 1 reject valves open - concentrate to the stage 2 pump")
        movie.fly(cur, V["v_rej1"], T(3.0), W())
        open_valves("rej1")
        cur = hold(V["v_rej1"], 1.5)
        run("rej1")
        movie.chapter("Stage 2 pump running - stage 2 (19 vessels)")
        movie.fly(cur, V["hpp2"], T(2.0), W())
        start_pump("hpp2")
        page("s2")
        open_valves("st2")
        run("st2", "perm2")
        start_lines("ves2")
        open_valves("perm2")
        cur = hold(V["hpp2"], 1.5)
        movie.chapter("Stage 2 reject - stage 3 pump running, stage 3 (9 vessels)")
        movie.fly(cur, V["v_rej2"], T(3.0), W())
        open_valves("rej2")
        cur = hold(V["v_rej2"], 1.3)
        run("rej2")
        start_pump("hpp3")
        page("s3")
        open_valves("st3")
        run("st3", "perm3")
        start_lines("ves3")
        movie.fly(cur, V["hpp3"], T(2.0), W())
        movie.chapter("Stage 3 reject - stage 4 pump running, stage 4 (5 vessels)")
        movie.fly(V["hpp3"], V["v_rej3"], T(2.5), W())
        open_valves("rej3")
        cur = hold(V["v_rej3"], 1.3)
        run("rej3")
        start_pump("hpp4")
        page("s4")
        open_valves("st4")
        run("st4", "perm4")
        start_lines("ves4")
        movie.fly(cur, V["hpp4"], T(2.0), W())
        movie.chapter("Final reject out")
        movie.fly(V["hpp4"], V["drain"], T(2.5), W())
        open_valves("drain")
        run("drain")
        cur = hold(V["drain"], 1.5)
        movie.chapter("Permeate flow meters and the permeate header")
        open_valves("header")
        run("header")
        page("all")
        movie.fly(cur, V["fm"], T(3.0), W())
        cur = hold(V["fm"], 2.0, 10)
        if op:
            movie.chapter("HMI - all four stages on line")
            movie.fly(cur, V["hmi"], T(3.0), W())
            movie.fly(V["hmi"], V["hmi_scr"], T(1.5), W())
            cur = hold(V["hmi_scr"], 2.0, 1)
        movie.chapter("RO skid in operation")
        movie.fly(cur, V["wide"], T(2.5), W())
        w = V["wide"]
        movie.fly(w, w[:4] + (w[4] + 2 * math.pi, w[5]), T(8.0), W())
        return movie

    log(f"Sachin RO animation of {os.path.basename(asm)} ({size[0]} x {size[1]}, {fps} fps)")
    return pa._run(asm, out_dir, log, fps, size, body, True, target=1500)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("asm", nargs="?")
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--intro", action="store_true", help="stop after the operator / HMI chapter")
    a = ap.parse_args()
    size = tuple(int(v) for v in a.size.lower().split("x"))
    r = animate_sachin(a.asm, a.out, fps=a.fps, size=size, quick=a.quick, intro=a.intro)
    print(json.dumps({k: r[k] for k in ("frames", "wmv", "chapters", "out_dir")}, indent=1))


if __name__ == "__main__":
    main()
