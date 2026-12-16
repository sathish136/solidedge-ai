"""Sketch-driven pipe routes for WTT skids (Solid Edge 2026 via COM).

  python -I route_tool.py capture <group.asm>   trace every pipe line of the group, draw one connected 3D sketch
                                                 per line ("ROUTE <group> <n>") on the pipe centreline, ends on the
                                                 connection points, and store the part map in 3D DESIGN\\ROUTES
  python -I route_tool.py refit [<group.asm>]    after the user edits a ROUTE sketch (drag / dimension points),
                                                 move elbows and inline parts with their segment and re-cut the
                                                 stretch pipe of each segment to the new length.  Without an
                                                 argument the active document in Solid Edge is used.

Rules (refit): the number of sketch points must stay the same and every segment keeps its axis direction
(orthogonal routes, 90 deg SR elbows).  On each segment the longest pipe takes the length change; parts before it
follow the segment start point, parts after it follow the end point.  Clamps that moved are listed so their frame
attachment can be checked (skid_support_audit.py).
"""
import os, sys, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_piping as sp, se_common as se
import win32com.client as w
import pythoncom

app = w.GetActiveObject("SolidEdge.Application")


def occs(d): return [d.Occurrences.Item(i) for i in range(1, d.Occurrences.Count + 1)]
def sub(a, b): return [a[i] - b[i] for i in range(3)]
def add(a, b): return [a[i] + b[i] for i in range(3)]
def mulv(a, s): return [a[i] * s for i in range(3)]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def norm(a): return math.sqrt(dot(a, a))
def unit(a): n = norm(a); return [v / n for v in a]


def mat(o):
    m = o.GetMatrix(); return [[m[0], m[4], m[8], m[12]], [m[1], m[5], m[9], m[13]], [m[2], m[6], m[10], m[14]]]
def xf(M, p): return [M[r][0] * p[0] + M[r][1] * p[1] + M[r][2] * p[2] + M[r][3] for r in range(3)]
def xv(M, v): return [M[r][0] * v[0] + M[r][1] * v[1] + M[r][2] * v[2] for r in range(3)]


LR = {}
def lrange(o):
    f = o.OccurrenceFileName
    if f not in LR:
        d = o.OccurrenceDocument; lo = [9] * 3; hi = [-9] * 3
        for k in range(1, d.Models.Count + 1):
            a, b = d.Models.Item(k).Body.GetRange()
            for q in range(3): lo[q] = min(lo[q], a[q]); hi[q] = max(hi[q], b[q])
        LR[f] = (lo, hi)
    return LR[f]


def pipe_axis(o):
    lo, hi = lrange(o); M = mat(o)
    return xf(M, (0, lo[1], 0)), xf(M, (0, hi[1], 0)), hi[0]


def elbow_geo(o):
    lo, hi = lrange(o); M = mat(o); c = -lo[0]
    pin = xf(M, (0, 0, 0)); corner = xf(M, (0, c, 0)); pout = xf(M, (-c, c, 0))
    return pin, pout, corner, c


def routes_dir(group_path):
    d = os.path.join(os.path.dirname(os.path.dirname(group_path)), "ROUTES"); os.makedirs(d, exist_ok=True); return d


# ------------------------------------------------------------------ capture
def capture(g):
    name = os.path.splitext(os.path.basename(g.FullName))[0]
    P = []; E = []; X = []
    for o in occs(g):
        u = o.Name.upper()
        if u.startswith("PIPE_"):
            a, b, r = pipe_axis(o)
            if norm(sub(b, a)) > 0.004 and r > 0.012: P.append(dict(o=o, a=a, b=b, r=r))
            else: lo, hi = o.GetRangeBox(); X.append(dict(o=o, lo=list(lo), hi=list(hi)))      # tapping pipes travel with their segment
        elif u.startswith("ELBOW_") and "_SR_" in u and lrange(o)[1][0] > 0.012:
            pin, pout, corner, c = elbow_geo(o); E.append(dict(o=o, pin=pin, pout=pout, corner=corner, c=c))
        elif not u.startswith(("PERMEATE_HOSE", "WASHER")):
            lo, hi = o.GetRangeBox(); X.append(dict(o=o, lo=list(lo), hi=list(hi)))
    # nodes = pipe ends and elbow ports; joined if coincident, or bridged along one axis through inline parts
    ends = []
    for i, p in enumerate(P): ends += [("P", i, 0, p["a"]), ("P", i, 1, p["b"])]
    for i, e in enumerate(E): ends += [("E", i, 0, e["pin"]), ("E", i, 1, e["pout"])]
    adj = {k: [] for k in range(len(ends))}
    for i in range(len(ends)):
        for j in range(i + 1, len(ends)):
            if ends[i][:2] == ends[j][:2]: continue
            if norm(sub(ends[i][3], ends[j][3])) < 0.004: adj[i].append(j); adj[j].append(i)
    def axis_of(k):
        t, i, s, pt = ends[k]
        if t == "P": d = unit(sub(P[i]["b"], P[i]["a"])); return d if s == 1 else mulv(d, -1)
        e = E[i]; return unit(sub(e["pin"], e["corner"])) if s == 0 else unit(sub(e["pout"], e["corner"]))
    for i in range(len(ends)):
        if adj[i]: continue
        di = axis_of(i)
        best = None
        for j in range(len(ends)):
            if j == i or adj[j] or ends[i][:2] == ends[j][:2]: continue
            v = sub(ends[j][3], ends[i][3]); L = norm(v)
            if L < 0.004 or L > 1.2: continue
            if dot(unit(v), di) < 0.999: continue
            if dot(axis_of(j), di) > -0.999: continue
            if best is None or L < best[0]: best = (L, j)
        if best: adj[i].append(best[1]); adj[best[1]].append(i)
    # walk chains
    other = lambda k: k + 1 if k % 2 == 0 else k - 1
    seen = set(); chains = []
    starts = [k for k in range(len(ends)) if not adj[k]] + list(range(len(ends)))
    for s in starts:
        if s in seen: continue
        chain = []; k = s
        while k is not None and k not in seen:
            seen.add(k); seen.add(other(k)); chain.append((ends[k][0], ends[k][1], k)); n = other(k)
            k = next((m for m in adj[n] if m not in seen), None)
        if chain: chains.append(chain)
    out = []
    for ci, ch in enumerate(chains):
        if len(ch) < 2 and ch[0][0] == "P" and norm(sub(P[ch[0][1]]["b"], P[ch[0][1]]["a"])) < 0.3: continue
        verts = [ends[ch[0][2]][3]]
        for t, i, k in ch:
            if t == "E": verts.append(E[i]["corner"])
        verts.append(ends[other(ch[-1][2])][3])
        vv = [verts[0]]
        for v in verts[1:]:
            if norm(sub(v, vv[-1])) > 0.002: vv.append(v)
        if len(vv) < 2: continue
        out.append(dict(verts=vv, pipes=[P[i]["o"].Name for t, i, k in ch if t == "P"], elbows=[E[i]["o"].Name for t, i, k in ch if t == "E"]))
    # inline parts: centre close to a segment
    for r in out:
        r["items"] = []
        for x in X:
            c = [(x["lo"][k] + x["hi"][k]) / 2 for k in range(3)]
            for si in range(len(r["verts"]) - 1):
                a, b = r["verts"][si], r["verts"][si + 1]; d = sub(b, a); L = norm(d); u = mulv(d, 1 / L)
                s = dot(sub(c, a), u); lat = norm(sub(sub(c, a), mulv(u, s)))
                if -0.005 <= s <= L + 0.005 and lat < 0.35:
                    r["items"].append(dict(name=x["o"].Name, seg=si, s=s)); break
        for nm in r["pipes"]:
            o = next(q for q in occs(g) if q.Name == nm); a, b, _ = pipe_axis(o)
            m = mulv(add(a, b), 0.5)
            for si in range(len(r["verts"]) - 1):
                A, B = r["verts"][si], r["verts"][si + 1]; d = sub(B, A); L = norm(d); u = mulv(d, 1 / L)
                s = dot(sub(m, A), u); lat = norm(sub(sub(m, A), mulv(u, s)))
                if -0.005 <= s <= L + 0.005 and lat < 0.01:
                    r.setdefault("pipe_seg", {})[nm] = [si, dot(sub(a, A), u), dot(sub(b, A), u)]; break
    # sketches: remove stale PATH / ROUTE sketches, draw new ones
    for k in range(g.Sketches3D.Count, 0, -1):
        s_ = g.Sketches3D.Item(k)
        if s_.Name.upper().startswith(("PATH ", "ROUTE ")):
            try: s_.Delete()
            except Exception: pass
    for n_, r in enumerate(out, 1):
        sk = g.Sketches3D.Add(); v = r["verts"]
        lines = [sk.Lines3D.Add(*v[i], *v[i + 1]) for i in range(len(v) - 1)]
        for i in range(len(lines) - 1):
            try: sk.Sketch3DRelations.AddConnect(lines[i], 2, lines[i + 1], 1)
            except Exception: pass
        r["sketch"] = f"ROUTE {name[9:]} {n_}"
        try: sk.Name = r["sketch"]
        except Exception: r["sketch"] = sk.Name
    json.dump(dict(group=g.FullName, routes=out), open(os.path.join(routes_dir(g.FullName), name + ".json"), "w"), indent=1)
    g.UpdateAll(); g.Save()
    return out


# ------------------------------------------------------------------ refit
def sketch_points(sk, n=None):
    """polyline of the route lines; n = number of route lines (route_sketch.py appends a frame datum + offset legs after them)"""
    L = sk.Lines3D; segs = []
    for j in range(1, (n or L.Count) + 1):
        l = L.Item(j); pts = []
        for k in (1, 2):
            r = l._oleobj_.InvokeTypes(140, 0, 1, (24, 0), ((3, 1), (pythoncom.VT_BYREF | pythoncom.VT_ARRAY | pythoncom.VT_R8, 3)), k, [0.0, 0.0, 0.0])
            pts.append(list(r))
        segs.append(pts)
    # order into a polyline
    chain = [segs.pop(0)]
    while segs:
        for i, s in enumerate(segs):
            if norm(sub(s[0], chain[-1][1])) < 1e-4: chain.append(s); segs.pop(i); break
            if norm(sub(s[1], chain[-1][1])) < 1e-4: chain.append([s[1], s[0]]); segs.pop(i); break
            if norm(sub(s[1], chain[0][0])) < 1e-4: chain.insert(0, s); segs.pop(i); break
            if norm(sub(s[0], chain[0][0])) < 1e-4: chain.insert(0, [s[1], s[0]]); segs.pop(i); break
        else:
            raise RuntimeError("sketch lines are not connected")
    return [chain[0][0]] + [c[1] for c in chain]


PIPE_LIB = r"\\10.15.5.57\Design share\WTT-SE NEW LIBRARY\SS316L"      # U:\WTT-SE NEW LIBRARY\SS316L\SCH-xx\PIPE (user, 17-11-2026)


def library_pipe(base):
    """library pipe part for a generated pipe name, e.g. PIPE_ASME_SS316L_SCH10_DN150 -> ...\\SCH-10\\PIPE\\PIPE_ASME_SS316L_SCH10_DN150.par"""
    import re
    m = re.search(r"_SCH(\d+)_", base.upper())
    if not m: return None
    p = os.path.join(PIPE_LIB, "SCH-%s" % m.group(1).zfill(2), "PIPE", base + ".par")
    return p if os.path.exists(p) else None


def _cut(r, i, V):
    pipes = {nm: v for nm, v in r.get("pipe_seg", {}).items() if v[0] == i}
    if not pipes: return norm(sub(V[i + 1], V[i])) / 2
    st = max(pipes, key=lambda nm: abs(pipes[nm][2] - pipes[nm][1])); return max(pipes[st][1], pipes[st][2])


def joins_other_line(g, r, V, Vn, byname):
    """(part, other pipe) when a part of this route that the edit moves touches a pipe outside the route"""
    own = set(r["pipes"]) | set(r["elbows"])
    others = []
    for o in byname.values():
        if o.Name in own or not o.Name.upper().startswith(("PIPE_", "ELBOW_")): continue
        lo, hi = o.GetRangeBox(); others.append((o.Name, list(lo), list(hi)))
    for it in r["items"]:
        i = it["seg"]; dA = sub(Vn[i], V[i]); dB = sub(Vn[i + 1], V[i + 1])
        d = dB if it["s"] > _cut(r, i, V) - 1e-3 else dA
        if norm(d) < 1e-4 or it["name"].upper().startswith("CLAMP"): continue
        o = byname.get(it["name"])
        if o is None: continue
        lo, hi = [list(v) for v in o.GetRangeBox()]
        for nm, plo, phi in others:
            if all(lo[k] <= phi[k] + 0.002 and plo[k] <= hi[k] + 0.002 for k in range(3)): return (it["name"], nm)
    return None


def refit(g, override=None):
    """override = {sketch name: new point list} applies an edit given as points (scripted route change) instead of the sketch"""
    name = os.path.splitext(os.path.basename(g.FullName))[0]
    f = os.path.join(routes_dir(g.FullName), name + ".json")
    data = json.load(open(f)); report = []; changed = False
    for r in data["routes"]:
        if override is not None and r["sketch"] not in override: continue
        if r.get("tubes") or r.get("xpres"): continue      # XpresRoute pipes follow the sketch natively - nothing to re-cut
        sk = next((g.Sketches3D.Item(k) for k in range(1, g.Sketches3D.Count + 1) if g.Sketches3D.Item(k).Name == r["sketch"]), None)
        if sk is None and override is None: report.append(f"{r['sketch']}: sketch not found"); continue
        V = r["verts"]; Vn = override[r["sketch"]] if override is not None else sketch_points(sk, r.get("nlines"))
        if len(Vn) != len(V): report.append(f"{r['sketch']}: point count changed ({len(V)} -> {len(Vn)}), not refitted"); continue
        if max(norm(sub(V[i], Vn[i])) for i in range(len(V))) < 1e-4: continue
        ok = True
        for i in range(len(V) - 1):
            if dot(unit(sub(V[i + 1], V[i])), unit(sub(Vn[i + 1], Vn[i]))) < 0.9999: ok = False; report.append(f"{r['sketch']}: segment {i+1} changed direction - keep segments on their axis"); break
        if not ok: continue
        byname = {o.Name: o for o in occs(g)}
        blocked = joins_other_line(g, r, V, Vn, byname)
        if blocked:
            report.append(f"{r['sketch']}: NOT applied - {blocked[0]} would move but it joins {blocked[1]} of another line; "
                          "keep that end where it is (fix / lock the end point) or edit the other line too")
            continue
        moved_clamps = []; renamed = {}; new_seg = {k: list(v) for k, v in r.get("pipe_seg", {}).items()}
        for i in range(len(V) - 1):
            L0 = norm(sub(V[i + 1], V[i])); L1 = norm(sub(Vn[i + 1], Vn[i])); u = unit(sub(Vn[i + 1], Vn[i]))
            dA = sub(Vn[i], V[i]); dB = sub(Vn[i + 1], V[i + 1])
            pipes = {nm: v for nm, v in r.get("pipe_seg", {}).items() if v[0] == i}
            stretch = max(pipes, key=lambda nm: abs(pipes[nm][2] - pipes[nm][1])) if pipes else None
            s_cut = max(pipes[stretch][1], pipes[stretch][2]) if stretch else L0 / 2
            for nm, (si, s0, s1) in pipes.items():
                o = byname.get(nm)
                if o is None: continue
                if nm == stretch:
                    Lp = abs(s1 - s0) + (L1 - L0)
                    if Lp < 0.01: report.append(f"{r['sketch']}: segment {i+1} too short for its parts"); continue
                    src = o.OccurrenceFileName
                    base = os.path.basename(src).split("_L")[0]
                    newf = os.path.join(os.path.dirname(src), base + f"_L{int(round(Lp*1000)):04d}.par")
                    se.make_pipe(library_pipe(base) or src, newf, Lp)
                    a, b, _ = pipe_axis(o); start = a if dot(sub(b, a), u) > 0 else b
                    o.Replace(newf, False); a2, b2, _ = pipe_axis(o); s2 = a2 if dot(sub(b2, a2), u) > 0 else b2
                    o.Move(*sub(add(start, dA), s2))
                    lo_, hi_ = min(s0, s1), max(s0, s1)
                    renamed[nm] = o.Name; new_seg.pop(nm, None); new_seg[o.Name] = [si, lo_, hi_ + (L1 - L0)]
                else:
                    after = max(s0, s1) > s_cut + 1e-4
                    o.Move(*(dB if after else dA))
                    if after: new_seg[nm] = [si, s0 + (L1 - L0), s1 + (L1 - L0)]
            for it in r["items"]:
                if it["seg"] != i: continue
                o = byname.get(it["name"])
                if o is None: continue
                after = it["s"] > s_cut - 1e-3          # parts at the stretch pipe's far end go with that end
                o.Move(*(dB if after else dA))
                if after: it["s"] += (L1 - L0)
                if it["name"].upper().startswith("CLAMP"): moved_clamps.append(it["name"])
        for k, nm in enumerate(r["elbows"]):
            o = byname.get(nm)
            if o is None: continue
            pin, pout, corner, c = elbow_geo(o)
            j = min(range(1, len(V) - 1), key=lambda q: norm(sub(V[q], corner)))
            o.Move(*sub(Vn[j], V[j]))
        # the sketch (with the user's dimensions / relations) stays as it is; the map follows the new geometry
        r["verts"] = [list(v) for v in Vn]
        r["pipe_seg"] = new_seg; r["pipes"] = [renamed.get(nm, nm) for nm in r["pipes"]]
        changed = True
        report.append(f"{r['sketch']}: refitted" + (f"; clamps moved, check their frame attachment: {', '.join(moved_clamps)}" if moved_clamps else ""))
    if changed:
        json.dump(data, open(f, "w"), indent=1)
        g.UpdateAll(); g.Save()
    return report


def changed_routes(g):
    """names of ROUTE sketches whose points differ from the stored map (cheap check for the link watcher)"""
    name = os.path.splitext(os.path.basename(g.FullName))[0]
    f = os.path.join(routes_dir(g.FullName), name + ".json")
    if not os.path.exists(f): return []
    data = json.load(open(f)); out = []
    sks = {g.Sketches3D.Item(k).Name: g.Sketches3D.Item(k) for k in range(1, g.Sketches3D.Count + 1)}
    for r in data["routes"]:
        sk = sks.get(r["sketch"])
        if sk is None: continue
        try: Vn = sketch_points(sk, r.get("nlines"))
        except Exception: continue
        V = r["verts"]
        if len(Vn) != len(V) or max(norm(sub(V[i], Vn[i])) for i in range(len(V))) > 1e-4: out.append(r["sketch"])
    return out


def redraw(g, sketch_name):
    """draw one ROUTE sketch again from the stored map (repair)"""
    name = os.path.splitext(os.path.basename(g.FullName))[0]
    data = json.load(open(os.path.join(routes_dir(g.FullName), name + ".json")))
    r = next(r for r in data["routes"] if r["sketch"] == sketch_name)
    for k in range(g.Sketches3D.Count, 0, -1):
        if g.Sketches3D.Item(k).Name == sketch_name: g.Sketches3D.Item(k).Delete()
    sk = g.Sketches3D.Add(); v = r["verts"]
    lines = [sk.Lines3D.Add(*v[i], *v[i + 1]) for i in range(len(v) - 1)]
    for i in range(len(lines) - 1): sk.Sketch3DRelations.AddConnect(lines[i], 2, lines[i + 1], 1)
    sk.Name = sketch_name


if __name__ == "__main__":
    cmd = sys.argv[1]
    if len(sys.argv) > 2:
        f = sys.argv[2]
        g = next((app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == f.lower()), None) or app.Documents.Open(f)
    else:
        g = app.ActiveDocument
    g.Activate()
    if cmd == "capture":
        rs = capture(g); print(g.Name, len(rs), "routes:"); [print("  ", r["sketch"], len(r["verts"]) - 1, "segments,", len(r["pipes"]), "pipes,", len(r["elbows"]), "elbows,", len(r["items"]), "inline parts") for r in rs]
    else:
        for line in refit(g): print(line)
