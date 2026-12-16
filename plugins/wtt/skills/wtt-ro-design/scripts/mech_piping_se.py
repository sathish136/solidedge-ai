"""MECH-Design > Piping design: Solid Edge adapter for the solid-edge-xpresroute stages.

Stage 1  3D sketch    - one connected 3D sketch per route: asm.Sketches3D.Add(), Lines3D.Add(),
                        sketch.Sketch3DRelations.AddConnect(l1, 2, l2, 1) (verified on Solid Edge 2026, 17-11-2026).
Stage 2  Piping route - library pipes cut to length (LL variable, verified) and library elbows at every corner, placed by
                        se_piping.Router (port-measured transforms). (Native XpresRoute AddTube does work with
                        LineSegments, but makes one bent tube part - not pipe + elbows; see notes-xpresroute-tubing.md.)
Stage 3  Mates        - mech_piping_mates.mate_route: stage-2 grounds replaced by relationships (pipes axial to their
                        sketch line + mated to the elbow rings; elbows mated to the pipe end + aligned to two assembly
                        planes), each relation checked so nothing moves from its stage-2 pose; failures fall back to grounded.

Every run writes a NEW folder AI-DESIGNS\\UI\\MECH\\PIPING\\<project>\\RUN-<stamp>\\ (assembly, PARTS\\, run.json), so a
rerun never edits or duplicates an earlier result. Inputs are mm; converted to metres once, here.
"""
import json
import os
import re
import time

import se_common as se


def _build_with_items(asm, cat, parts, r, pts, log_put, log):
    """Route with inline items (design points 4 + 5): pipe up to each item, place the item (sets get missing stub ends
    added per the WTT rule), continue from its outlet; reducers switch pipe / elbow size downstream. pts in metres."""
    import se_piping as sp
    import inline_place as ip
    from se_piping import v_add, v_sub, v_mul, v_dot, v_len, v_unit
    router = sp.Router(asm, cat, parts, log_put)
    rid, radius = r["route_id"], r["elbow_radius"]
    by_seg = {}
    for it in r.get("items") or []:
        by_seg.setdefault(it["seg"], []).append(it)
    analysed = {}

    def info_for(it):
        if it["file"] not in analysed:
            path = cat.path(it["file"])                     # copies the set / part (and a set's parts) into PARTS
            if it["install"] == "set":
                analysed[it["file"]] = (path, ip.analyse_set(path, it["dn"]))
            else:
                analysed[it["file"]] = (path, ip.analyse_part(path, it["type"], it["dn"]))
        return analysed[it["file"]]

    def elbow_for(c):
        key = f"{c['pipe_key']}|{radius}"
        if not cat.has("elbow", c["dn"], key):
            cat.add("elbow", c["dn"], key, c["file"])
        return cat.get("elbow", c["dn"], key)

    pipe_file = cat.path(r["segments"][0]["pipe_file"])
    cur = pts[0]
    pending = None                 # EMFM waiting for its downstream straight-length check: (item, outlet point, d)
    report = []
    for i in range(1, len(pts)):
        p0, p1 = pts[i - 1], pts[i]
        d = v_unit(v_sub(p1, p0))
        last_out = cur
        for it in sorted(by_seg.get(i, []), key=lambda x: x["at"]):
            p_in = v_add(p0, v_mul(d, it["at"] / 1000.0))
            gap = v_dot(v_sub(p_in, cur), d)
            if gap < -0.0005:
                raise RuntimeError(f"{rid} item {it['n']} ({it['type']}): starts {abs(gap) * 1000:.0f} mm inside the previous "
                                   f"fitting - move it further along segment {i}")
            if pending and pending[0]["seg"] == i:
                free = v_dot(v_sub(p_in, pending[1]), d) * 1000
                if free < pending[0]["needs"]["down"]:
                    log(f"  WARNING {rid} item {pending[0]['n']} EMFM: {free:.0f} mm straight after it, 2D = {pending[0]['needs']['down']} mm")
                pending = None
            if it["type"] == "EMFM":
                free = v_dot(v_sub(p_in, last_out), d) * 1000
                if free < it["needs"]["up"]:
                    log(f"  WARNING {rid} item {it['n']} EMFM: {free:.0f} mm straight before it, 5D = {it['needs']['up']} mm")
            router.pipe(pipe_file, cur, p_in, f"{rid} PIPE", axis=sp.X)
            path, info = info_for(it)
            flip = False
            if it["type"] == "REDUCER":           # big end upstream when reducing, small end upstream when expanding
                big_first = info["ports"][0][2] >= info["ports"][1][2]
                flip = big_first if it.get("flip") else not big_first
            out, occs = ip.place(asm, path, info, p_in, d, log_put, f"{rid} {it['type']}", flip=flip, parts_dir=parts)
            for n_ in info.get("notes", []):
                log(f"  {rid} item {it['n']} {it['type']}: {n_}")
            report.append(dict(n=it["n"], type=it["type"], file=os.path.basename(path), length_mm=round(info["length"] * 1000, 1),
                               added=[os.path.basename(a[0]) for a in info.get("add", [])]))
            cur = last_out = out
            if it["type"] == "EMFM":
                pending = (it, out, d)
            if it["type"] == "REDUCER":
                pipe_file = cat.path(it["new_pipe_file"])
        if i < len(pts) - 1:
            corner = r["corner_elbows"][i - 1]
            d_next = v_unit(v_sub(pts[i + 1], p1))
            pe_in, pe_out = router.place_elbow(elbow_for(corner), p1, d, d_next, f"{rid} ELBOW")
            seg_end, next_start = pe_in, pe_out
        else:
            seg_end, next_start = p1, p1
        over = v_dot(v_sub(seg_end, cur), d)
        if over < -0.0005:
            raise RuntimeError(f"{rid}: items on segment {i} run {abs(over) * 1000:.0f} mm past the "
                               f"{'elbow' if i < len(pts) - 1 else 'end point'} - shorten or move them")
        if pending and pending[0]["seg"] == i:
            free = over * 1000
            if free < pending[0]["needs"]["down"]:
                log(f"  WARNING {rid} item {pending[0]['n']} EMFM: {free:.0f} mm straight after it, 2D = {pending[0]['needs']['down']} mm")
            pending = None
        router.pipe(pipe_file, cur, seg_end, f"{rid} PIPE", axis=sp.X)
        cur = next_start
    return report


def build_route_parts(asm, cat, parts, r, lines, stage, rec, log):
    """Stage 2 (pipes, elbows, inline items) and, when stage >= 3, stage 3 (relationships) for ONE planned route.
    Records rec['occ_names'] = every occurrence this route owns, so an update can remove exactly these."""
    import se_piping as sp
    m = lambda p: [v / 1000.0 for v in p]
    dn = int(str(r["dn"]).upper().replace("DN", "") or 0)
    key = r["pipe_key"]
    if not cat.has("pipe", dn, key):
        cat.add("pipe", dn, key, r["pipe_file"])
    ekey = key + "|" + r["elbow_radius"]
    if not cat.has("elbow", dn, ekey):
        cat.add("elbow", dn, ekey, r["elbow_file"])
    pipe = cat.path(r["pipe_file"])
    elbow = cat.get("elbow", dn, ekey)
    placed = []
    n0 = asm.Occurrences.Count
    put = lambda tag, fn, t, note="": placed.append(dict(tag=tag, file=fn, note=note))
    pts = [tuple(m(p)) for p in r["points"]]
    pipes, elbows = [], []
    if not r.get("items"):
        # the designer's way (user 17-11-2026): Pipe ON the 3D sketch via piping options - native XpresRoute
        import native_pipe as npipe
        nat = r.get("native_pipe_file") or r["pipe_file"]
        if not nat.upper().startswith("WTT-SE NEW LIBRARY"):
            log(f"  {r['route_id']}: no {r['pipe_label']} pipe in WTT-SE NEW LIBRARY - using {nat}")
        adj = npipe.prepare_pipe(asm.Application, se.share_path(nat), parts, log)
        od_m = (r["od"] or 0.0) / 1000.0
        elbow = getattr(elbow, "path", elbow)            # Catalog.get gives a Fitting; Pipes.Add needs the file path
        pp, lens = npipe.pipe_on_sketch(asm, lines, od_m, adj, elbow, log)
        n_elb = len(lines) - 1
        short = [round(L - p, 1) for L, p in zip(lens, [s["length"] for s in r["segments"]]) if L > p + 0.5]
        if n_elb and short:
            log(f"  WARNING {r['route_id']}: cut lengths longer than the sketch legs - elbows were not inserted")
        rec["native"] = True
        rec["pipe_index"] = asm.Pipes.Count
        rec["pipe_file_adj"], rec["elbow_file"], rec["od_m"] = adj, elbow, od_m     # to rebuild if lines change
        rec["cut_lengths_mm"] = lens
        rec["occurrences"] = [dict(tag=f"{r['route_id']} PIPE", file=os.path.basename(adj), note=f"{L} mm") for L in lens]
        rec["occ_names"] = []
        log(f"stage 2 · {r['route_id']}: native Pipe on the sketch, {len(lens)} segment(s) cut {lens} mm, "
            f"elbows {os.path.basename(elbow)} ({r['pipe_label']} + {r['elbow_radius']})")
        if stage >= 3:
            log(f"stage 3 · {r['route_id']}: native Pipe is driven by the sketch - no separate mates needed")
        return
    if r.get("items"):
        log(f"stage 2 · {r['route_id']}: has inline items - placed as parts on the sketch (native Pipe with inline "
            f"items is the next step)")
        rec["items"] = _build_with_items(asm, cat, parts, r, pts, put, log)
        log(f"stage 2 · {r['route_id']}: {sum(1 for p in placed if p['tag'].endswith('PIPE'))} pipe(s), "
            f"{sum(1 for p in placed if p['tag'].endswith('ELBOW'))} elbow(s), {len(rec['items'])} inline item(s), "
            f"{sum(1 for p in placed if 'STUB END (added)' in p['tag'])} stub end(s) auto-added")
    else:
        router = sp.Router(asm, cat, parts, put)
        router.route(dict(pipe=pipe, elbow=elbow, axis=sp.X, od=(r["od"] or 0.0) / 1000.0), pts, r["route_id"])
        log(f"stage 2 · {r['route_id']}: {sum(1 for p in placed if p['tag'].endswith('PIPE'))} pipe(s), "
            f"{sum(1 for p in placed if p['tag'].endswith('ELBOW'))} elbow(s) ({r['pipe_label']} + {r['elbow_radius']} elbow)")
    # Router.put / inline_place add then log, so occurrence n0+i belongs to placed[i]
    occs = [asm.Occurrences.Item(n0 + i + 1) for i in range(asm.Occurrences.Count - n0)]
    rec["occurrences"] = placed
    rec["occ_names"] = [o.Name for o in occs]
    pipes = [o for o, p in zip(occs, placed) if p["tag"].endswith("PIPE")]
    elbows = [o for o, p in zip(occs, placed) if p["tag"].endswith("ELBOW")]
    if stage < 3:
        return
    import mech_piping_mates as mpm
    n_seg = len(r["points"]) - 1
    if r.get("items"):
        log(f"stage 3 · {r['route_id']}: has inline items - relationships for valves / meters / reducers are the "
            f"next step; this route stays as placed in stage 2 (grounded)")
        return
    if len(pipes) != n_seg or len(elbows) != n_seg - 1:
        log(f"stage 3 · {r['route_id']}: skipped ({len(pipes)} pipes / {len(elbows)} elbows for {n_seg} segments)")
        return
    res = mpm.mate_route(asm, r, [m(p) for p in r["points"]], lines, pipes, elbows, log)
    rec["stage3"] = res
    mated = sum(1 for x in res if x["state"] == "mated")
    fallback = [x["name"] for x in res if x["state"].startswith("grounded (rel")]
    log(f"stage 3 · {r['route_id']}: {mated} of {len(res) - 1} parts mated"
        + (f"; kept grounded: {', '.join(fallback)}" if fallback else "") + "; first pipe stays grounded (anchor)")


# ------------------------------------------------------------------ dimension <-> sketch sync
def leg_dim_plane(asm, cache, a, b):
    """Assembly ref plane that CONTAINS leg a-b (metres) for its length dimension: horizontal legs on an xy plane at
    their z, vertical legs on an xz plane at their y. Top / Front through the origin put the dimension far from a leg
    that is not in that plane (user 18-11-2026: 'dimension does not create on relative line'). Offset planes are
    hidden and shared; cache starts as {plane name: base plane}."""
    import pythoncom
    ax = max(range(3), key=lambda k: abs(b[k] - a[k]))
    name, k = ("Top (xy)", 2) if ax in (0, 1) else ("Front (xz)", 1)
    key = (name, round(a[k], 7))
    if key in cache:
        return cache[key]
    base = cache[name]
    if abs(a[k]) < 1e-9:
        cache[key] = base
        return base
    vt = pythoncom.VT_ARRAY | pythoncom.VT_R8 | pythoncom.VT_BYREF
    for side in (2, 1):                    # Front's normal is -Y: check where the plane landed, else the other side
        pl = asm.AsmRefPlanes.AddParallelByDistance(base, abs(a[k]), side)
        o = pl._oleobj_
        root = o.InvokeTypes(o.GetIDsOfNames("GetRootPoint"), 0, 1, (24, 0), ((vt, 3),), [0.0, 0.0, 0.0])
        if abs(root[k] - a[k]) < 1e-9:
            pl.Visible = False
            cache[key] = pl
            return pl
        pl.Delete()
    raise RuntimeError("no dimension plane through the leg")


def skname(rec):
    """the 3D sketch a route lives on: its own name for tab-built routes (R-001 ...), the user's sketch name for a
    sketch drawn by hand and piped with pipe_sketch (e.g. '3D Sketch_1')"""
    return rec.get("sketch") or rec["route_id"]


def sync_dims(asm, rec, log=print):
    """Make the route's length dimensions drive the sketch (tested 18-11-2026: 3D-sketch dimensions created through
    the API keep whatever value is typed but never move the lines; Line3D.Length DOES move the line and the
    Connect / Parallel relations carry the rest of the route, elbows and pipe route along).
    Each dimension is matched to ITS line through GetRelated (a user may add dimensions by hand, on any leg, in any
    order - 18-11-2026 a hand-made dim on leg 6 was Dimensions.Item(1)). Only length dims on one line are handled.
    Dimensions made by hand in Solid Edge drive the sketch themselves (dim == line) and are left alone.
    rec['dims_mm'] = {dimension name: last synced mm}.
      dimension changed by the user  -> line Length = dimension          (route moves)
      line changed (dragged)         -> dimension = line length           (label stays true)
    Returns True when the sketch geometry was changed."""
    sks = {asm.Sketches3D.Item(k).Name: asm.Sketches3D.Item(k) for k in range(1, asm.Sketches3D.Count + 1)}
    sk = sks.get(skname(rec))
    if sk is None or sk.Dimensions.Count == 0:
        return False
    lines = [sk.Lines3D.Item(j) for j in range(1, sk.Lines3D.Count + 1)]
    kps = [(list(l.GetKeypointPosition(1))[-3:], list(l.GetKeypointPosition(2))[-3:]) for l in lines]
    close = lambda p, q: sum((p[i] - q[i]) ** 2 for i in range(3)) < 1e-10

    def line_of(dm):
        try:
            hits = set()
            for r in range(dm.GetRelatedCount()):
                g = dm.GetRelated(r)[0]
                p1 = list(g.GetKeypointPosition(1))[-3:]
                p2 = list(g.GetKeypointPosition(2))[-3:]
                for j, (a, b) in enumerate(kps):
                    if close(a, p1) and close(b, p2):
                        hits.add(j)
            return hits.pop() if len(hits) == 1 else None
        except Exception:
            return None

    last = rec.get("dims_mm") if isinstance(rec.get("dims_mm"), dict) else {}
    moved = False
    new = {}
    # 1) decide every leg's target BEFORE touching anything: a typed dimension -> its value, any other leg -> the
    #    length it has now. (Tested 18-11-2026: setting one Line3D.Length can shorten another leg on the same axis -
    #    leg 1 +400 made leg 3 -400 - because API dimensions do not hold their lines; the old one-leg-at-a-time loop
    #    then took that shrunken leg for 'dragged' and rewrote its dimension.)
    pairs, target, typed = [], {}, []
    for k in range(1, sk.Dimensions.Count + 1):
        dm = sk.Dimensions.Item(k)
        j = line_of(dm)
        if j is None:
            continue
        d_mm, l_mm = dm.Value * 1000, lines[j].Length * 1000
        prev = last.get(dm.Name, d_mm if abs(d_mm - l_mm) <= 0.05 else l_mm)
        pairs.append((dm, j))
        if abs(d_mm - l_mm) > 0.05 and abs(d_mm - prev) > 0.05 and d_mm > 0.05:
            target[j] = d_mm                               # the user typed a new dimension value
            typed.append((j, prev, d_mm))
        else:
            target[j] = l_mm                               # hold this leg (a dragged line keeps its new length)
    # 2) apply all targets, repeated until every leg agrees
    if typed:
        for _ in range(8):
            again = False
            for dm, j in pairs:
                if abs(lines[j].Length * 1000 - target[j]) > 0.005:
                    lines[j].Length = target[j] / 1000.0
                    asm.UpdateAll()
                    again = True
            if not again:
                break
        moved = True
        for j, prev, d_mm in typed:
            got = lines[j].Length * 1000
            log(f"{rec['route_id']}: leg {j + 1} dimension {prev:.1f} -> {d_mm:.1f} mm - "
                + ("sketch moved" if abs(got - d_mm) <= 0.05 else f"sketch could NOT follow (leg stays {got:.1f} mm)"))
    # 3) every label shows its line
    for dm, j in pairs:
        l_mm = lines[j].Length * 1000
        if abs(dm.Value * 1000 - l_mm) > 0.05:
            try:
                dm.Value = l_mm / 1000.0
            except Exception:
                pass
            if not any(t[0] == j for t in typed):
                log(f"{rec['route_id']}: leg {j + 1} dimension updated to the line, {l_mm:.1f} mm")
        new[dm.Name] = round(dm.Value * 1000, 2)
    rec["dims_mm"] = new
    return moved


# ------------------------------------------------------------------ update from the edited 3D sketch
def sketch_chain(sk):
    """Ordered points (metres) and the matching Line3D objects of a route sketch, whatever order the lines are in."""
    segs = []
    for j in range(1, sk.Lines3D.Count + 1):
        ln = sk.Lines3D.Item(j)
        a = list(ln.GetKeypointPosition(1))[-3:]
        b = list(ln.GetKeypointPosition(2))[-3:]
        segs.append([a, b, ln])
    if not segs:
        raise RuntimeError("sketch has no lines")
    close = lambda p, q: sum((p[k] - q[k]) ** 2 for k in range(3)) < 1e-8
    chain = [segs.pop(0)]
    while segs:
        for i, (a, b, ln) in enumerate(segs):
            if close(a, chain[-1][1]):
                chain.append([a, b, ln]); segs.pop(i); break
            if close(b, chain[-1][1]):
                chain.append([b, a, ln]); segs.pop(i); break
            if close(b, chain[0][0]):
                chain.insert(0, [a, b, ln]); segs.pop(i); break
            if close(a, chain[0][0]):
                chain.insert(0, [b, a, ln]); segs.pop(i); break
        else:
            raise RuntimeError("sketch lines are not connected end to end")
    return [chain[0][0]] + [c[1] for c in chain], [c[2] for c in chain]


def update_from_sketch(run_dir, log=print, stage=None):
    """After the user edits route sketches in Solid Edge: rebuild the parts of every route whose sketch changed, in the
    SAME assembly (open in Solid Edge or opened here). The sketch itself is never changed. Returns a report list."""
    import mech_piping as mp
    import se_piping as sp
    with open(os.path.join(run_dir, "run.json"), encoding="utf-8") as f:
        data = json.load(f)
    asm_path = data["assembly"]
    stage = stage or data.get("stage", 2)
    app = se.connect(visible=True)
    asm = se.find_open(asm_path) or app.Documents.Open(asm_path)
    sks = {asm.Sketches3D.Item(k).Name: asm.Sketches3D.Item(k) for k in range(1, asm.Sketches3D.Count + 1)}
    parts = os.path.join(run_dir, "PARTS")
    cat = sp.Catalog(parts, copy=True)
    report, changed = [], False
    dims_before = [json.dumps(rec.get("dims_mm") or {}, sort_keys=True) for rec in data["routes"]]
    for rec in data["routes"]:                       # typed dimension values -> sketch geometry (see sync_dims)
        try:
            sync_dims(asm, rec, log)
        except Exception as ex:
            log(f"{rec['route_id']}: dimension sync skipped ({str(ex)[:60]})")
    if [json.dumps(rec.get("dims_mm") or {}, sort_keys=True) for rec in data["routes"]] != dims_before:
        changed = True                               # at least run.json gets the new dimension values
    plan_routes = {r["route_id"]: r for r in data["plan"]["routes"]}
    for rec in data["routes"]:
        rid = rec["route_id"]
        sk = sks.get(skname(rec))
        if sk is None:
            report.append(f"{rid}: sketch '{skname(rec)}' not found - not updated")
            continue
        try:
            pts_m, lines = sketch_chain(sk)
        except Exception as ex:
            report.append(f"{rid}: {ex} - not updated")
            continue
        old = plan_routes[rid]
        new_pts = [[round(v * 1000.0, 3) for v in p] for p in pts_m]
        if len(new_pts) == len(old["points"]) and all(
                max(abs(a[k] - b[k]) for k in range(3)) < 0.05 for a, b in zip(new_pts, old["points"])):
            continue                                   # unchanged (0.05 mm)
        # re-plan with the new points; inline items keep their segment + distance from the segment start
        src = dict(route_id=rid, service=old.get("service"), pipe_key=old["pipe_key"], elbow_radius=old["elbow_radius"],
                   end=old.get("end"),
                   points=new_pts, items=[dict(seg=it["seg"], at=it["at"], type=it["type"], dn=it["dn"],
                                               to_dn=it.get("to_dn")) for it in old.get("items") or []])
        p = mp.plan([src])
        r = p["routes"][0]
        if not r["ok"] or p["build_errors"]:
            report.append(f"{rid}: edited sketch does not pass the checks - parts NOT changed: "
                          + "; ".join((r["errors"] + p["build_errors"])[:4]))
            continue
        if rec.get("native"):
            # native Pipe follows its sketch by itself; only the per-segment cut lengths need re-applying
            import native_pipe as npipe
            asm.UpdateAll()
            pp = asm.Pipes.Item(rec["pipe_index"])
            n_seg = pp.GetPipeLengths()[0]
            if n_seg != len(lines) and rec.get("pipe_file_adj"):
                # the user added / removed sketch lines: the Pipe was made on the old line set - rebuild it on the
                # new chain (same pipe + elbow files). Later pipes' indexes shift down by one.
                old_idx = rec["pipe_index"]
                pp.Delete()
                for other in data["routes"]:
                    if other is not rec and other.get("native") and other.get("pipe_index", 0) > old_idx:
                        other["pipe_index"] -= 1
                pp, _ = npipe.pipe_on_sketch(asm, lines, rec["od_m"], rec["pipe_file_adj"], rec["elbow_file"], log)
                rec["pipe_index"] = asm.Pipes.Count
                log(f"{rid}: sketch now has {len(lines)} line(s) (was {n_seg}) - pipe rebuilt on the new lines")
            rec["cut_lengths_mm"] = npipe.set_cut_lengths(pp, log)
            asm.UpdateAll()
            plan_routes[rid] = r
            changed = True
            report.append(f"{rid}: native pipe follows the edited sketch, cut lengths {rec['cut_lengths_mm']} mm")
            continue
        # remove exactly the parts this route owns (relations go with them), then rebuild from the new geometry
        names = set(rec.get("occ_names") or [])
        removed = 0
        for i in range(asm.Occurrences.Count, 0, -1):
            o = asm.Occurrences.Item(i)
            if o.Name in names:
                o.Delete(); removed += 1
        build_route_parts(asm, cat, parts, r, lines, stage, rec, log)
        plan_routes[rid] = r
        changed = True
        report.append(f"{rid}: updated from the edited sketch ({removed} parts replaced, "
                      f"{len(new_pts) - 1} segment(s), lengths {[s['length'] for s in r['segments']]} mm)")
    if changed:
        data["plan"]["routes"] = [plan_routes[r["route_id"]] for r in data["plan"]["routes"]]
        if not data.get("external"):                 # the user's own assembly (pipe_sketch): they save it themselves
            asm.Save()
        with open(os.path.join(run_dir, "run.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    if not report:
        report.append("no route sketch changed")
    for line in report:
        log(line)
    return report


def run(project, plan, stage, out_root, log=print):
    """Build stage 1 (sketch) or stages 1+2 (sketch + pipes/elbows) in Solid Edge. Returns result dict."""
    import se_piping as sp

    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", (project or "PIPING").strip())[:60] or "PIPING"
    run_dir = os.path.join(out_root, name, "RUN-" + time.strftime("%Y%m%d-%H%M%S"))
    parts = os.path.join(run_dir, "PARTS")
    os.makedirs(parts, exist_ok=True)
    asm_path = os.path.join(run_dir, f"{name}-PIPING.asm")

    log("connecting to Solid Edge ...")
    app = se.connect(visible=True)
    asm = app.Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])
    se.save_as_retry(asm, asm_path)
    log(f"new assembly {asm_path}")

    record = dict(project=project, stage=stage, assembly=asm_path, units="mm", routes=[])
    m = lambda p: [v / 1000.0 for v in p]

    # ---- stage 1: one connected 3D sketch per route
    sketch_lines = []
    for r in plan["routes"]:
        pts = [m(p) for p in r["points"]]
        sk = asm.Sketches3D.Add()
        lines = [sk.Lines3D.Add(*pts[i], *pts[i + 1]) for i in range(len(pts) - 1)]
        connected = 0
        rel = sk.Sketch3DRelations                 # NOT "Relations3D" (that name does not exist on Sketch3D; checked 17-11-2026)
        for i in range(len(lines) - 1):
            try:
                # order as the user's sample (next line's start -> this line's end). The reverse order left the first
                # length dimension non-driving (Constraint refused) - tested 18-11-2026
                rel.AddConnect(lines[i + 1], 1, lines[i], 2)   # Sketch3DKeypointType: start 1, end 2
                connected += 1
            except Exception as ex:
                log(f"{r['route_id']}: connect {i + 1}/{i + 2} refused ({ex})")
        # design rule 1 as the user's own sample route does it (studied 18-11-2026, "test routing\sample .asm"):
        # every leg PARALLEL to the matching Base coordinate-system axis (cs.Axis(1/2/3) = X/Y/Z) - not AddHV, which
        # flattens 3D routes; start point CONNECTED to the Base origin vertex (keypoint type 6) when the route starts
        # there, else a locked point; every leg a driving length dimension measured on a plane that contains it.
        cs = asm.CoordinateSystems.Item(1)
        axis_of = lambda a, b: max(range(3), key=lambda k: abs(b[k] - a[k]))
        par = 0
        for a, b, ln in zip(pts, pts[1:], lines):
            try:
                rel.AddParallel(ln, cs.Axis(axis_of(a, b) + 1)); par += 1
            except Exception as ex:
                log(f"{r['route_id']}: parallel-to-axis refused ({str(ex)[:50]})")
        hv = par
        anchored = False
        if max(abs(v) for v in pts[0]) < 1e-9:
            try:
                rel.AddConnect(lines[0], 1, cs.Axis(1).StartVertex, 6)
                anchored = True
            except Exception as ex:
                log(f"{r['route_id']}: start to origin refused ({str(ex)[:50]})")
        if not anchored:
            try:
                # a coordinate system AT the start point, connected like the origin case. A locked Points3D point is
                # accepted but does not hold: the start drifted when a -Y leg was lengthened (tested 18-11-2026).
                acs = asm.CoordinateSystems.Add(pts[0][0], pts[0][1], pts[0][2], 0.0, 0.0, 0.0)
                try:
                    acs.Name = f"{r['route_id']} START"
                except Exception:
                    pass
                rel.AddConnect(lines[0], 1, acs.Axis(1).StartVertex, 6)
                anchored = True
            except Exception as ex:
                log(f"{r['route_id']}: start point anchor refused ({str(ex)[:50]})")
        # end condition (user procedure 18-11-2026): fixed end point = locked like the start; open = free end
        end_cond = (r.get("end") or "fixed").lower()
        end_locked = False
        if end_cond == "fixed":
            try:
                pe = sk.Points3D.Add(3, list(pts[-1]))
                pe = pe[-1] if isinstance(pe, tuple) else pe
                rel.AddLock(pe)
                rel.AddConnect(pe, 0, lines[-1], 2)
                end_locked = True
            except Exception as ex:
                log(f"{r['route_id']}: end point lock refused ({str(ex)[:50]})")
        n_dim = 0
        bp = {asm.AsmRefPlanes.Item(i).Name: asm.AsmRefPlanes.Item(i) for i in range(1, 4)}
        # measuring plane per leg: a plane THROUGH the leg (leg_dim_plane), so the dimension sits on its own line
        for a, b, ln in zip(pts, pts[1:], lines):
            if r.get("dims") is False:                   # route built without dimensions (user test 18-11-2026)
                break
            try:
                sk.Dimensions.Plane = leg_dim_plane(asm, bp, a, b)
                # AddLength with the leg's plane: right value on every leg. (Keypoint AddDistanceBetweenObjects, as the
                # GUI makes them, reads 0 on Z legs - tested 18-11-2026.) API-set values do not move the sketch either way.
                dm = sk.Dimensions.AddLength(ln)
                try:
                    dm.Constraint = True
                except Exception:
                    pass
                n_dim += 1
            except Exception as ex:
                log(f"{r['route_id']}: length dimension refused ({str(ex)[:50]})")
        try:
            sk.Name = r["route_id"]
        except Exception:
            pass
        sketch_lines.append(lines)
        log(f"stage 1 · {r['route_id']}: 3D sketch with {len(lines)} line(s), {connected} connect, {hv} parallel-to-axis"
            f"{', start fixed' if anchored else ''}, end {'fixed' if end_locked else 'open'}, {n_dim} length dim(s)")
        record["routes"].append(dict(route_id=r["route_id"], sketch_lines=len(lines), connects=connected, occurrences=[],
                                     dims_mm={sk.Dimensions.Item(k).Name: round(sk.Dimensions.Item(k).Value * 1000, 2)
                                              for k in range(1, sk.Dimensions.Count + 1)}))
    asm.Save()

    # ---- stages 2 + 3 per route (the same builder serves "update from sketch")
    if stage >= 2:
        cat = sp.Catalog(parts, copy=True)
        for r, rec, lines in zip(plan["routes"], record["routes"], sketch_lines):
            build_route_parts(asm, cat, parts, r, lines, stage, rec, log)
        asm.Save()

    se.fit_view()
    with open(os.path.join(run_dir, "run.json"), "w", encoding="utf-8") as f:
        json.dump(dict(record, plan=plan), f, indent=2)
    log("saved")
    return dict(assembly=asm_path, folder=run_dir, routes=record["routes"])


# ------------------------------------------------------------------ the user's own 3D sketch (manual edit / input)
def list_sketches():
    """3D sketches in every assembly open in Solid Edge (user 18-11-2026: 'why you not access the manual edit and
    input in 3D sketch'). Read only. Each: assembly, sketch, lines, connected, points mm, orthogonal, pipes in asm."""
    import win32com.client as w
    try:
        app = w.GetActiveObject("SolidEdge.Application")
    except Exception:
        return dict(error="Solid Edge is not running", sketches=[])
    out = []
    for i in range(1, app.Documents.Count + 1):
        d = app.Documents.Item(i)
        try:
            n = d.Sketches3D.Count
        except Exception:
            continue                                     # not an assembly
        for k in range(1, n + 1):
            sk = d.Sketches3D.Item(k)
            row = dict(assembly=d.FullName, document=d.Name, sketch=sk.Name, lines=sk.Lines3D.Count,
                       arcs=sk.Arcs3D.Count, dims=sk.Dimensions.Count, pipes_in_assembly=d.Pipes.Count)
            try:
                pts, _ = sketch_chain(sk)
                mmp = [[round(v * 1000, 1) for v in p] for p in pts]
                row.update(connected=True, points=mmp, orthogonal=all(
                    sum(1 for q in range(3) if abs(b[q] - a[q]) > 0.05) == 1 for a, b in zip(mmp, mmp[1:])))
            except Exception as ex:
                row.update(connected=False, note=str(ex)[:80])
            out.append(row)
    return dict(sketches=out)


def pipe_sketch(asm_path, sketch_name, pipe_key, elbow_radius, out_root, service="", log=print):
    """Native Pipe on a 3D sketch the USER drew / edited in their own assembly (open in Solid Edge). The sketch is
    not changed and the assembly is NOT saved (theirs to save). A LINK folder (run.json, PARTS) is written under
    out_root\\<assembly>\\ so PIPING LINK can follow later edits - moved lines, typed dimensions, added lines."""
    import mech_piping as mp
    import se_piping as sp
    app = se.connect(visible=True)
    asm = se.find_open(asm_path)
    if asm is None:
        raise RuntimeError(f"{os.path.basename(asm_path)} is not open in Solid Edge - open it first")
    sks = {asm.Sketches3D.Item(k).Name: asm.Sketches3D.Item(k) for k in range(1, asm.Sketches3D.Count + 1)}
    sk = sks.get(sketch_name)
    if sk is None:
        raise RuntimeError(f"no 3D sketch '{sketch_name}' in {asm.Name}")
    pts_m, lines = sketch_chain(sk)
    rid = re.sub(r"[^A-Za-z0-9_.-]+", "-", sketch_name).strip("-")[:41] or "SKETCH"
    pts = [[round(v * 1000.0, 3) for v in p] for p in pts_m]
    p = mp.plan([dict(route_id=rid, service=service or sketch_name, pipe_key=pipe_key, elbow_radius=elbow_radius,
                      end="open", points=pts)])
    r = p["routes"][0]
    if not r["ok"] or p["build_errors"]:
        raise RuntimeError("; ".join((r["errors"] + p["build_errors"])[:5]))
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.splitext(asm.Name)[0])[:50] or "ASSEMBLY"
    run_dir = os.path.join(out_root, base, "LINK-" + time.strftime("%Y%m%d-%H%M%S"))
    parts = os.path.join(run_dir, "PARTS")
    os.makedirs(parts, exist_ok=True)
    log(f"{asm.Name} · sketch '{sketch_name}': {len(lines)} line(s), points {pts}")
    if asm.Pipes.Count:
        log(f"  note: the assembly already has {asm.Pipes.Count} pipe route(s) - check this sketch is not piped twice")
    rec = dict(route_id=rid, sketch=sketch_name, sketch_lines=len(lines), occurrences=[],
               dims_mm={sk.Dimensions.Item(k).Name: round(sk.Dimensions.Item(k).Value * 1000, 2)
                        for k in range(1, sk.Dimensions.Count + 1)})
    build_route_parts(asm, sp.Catalog(parts, copy=True), parts, r, lines, 2, rec, log)
    data = dict(project=base, stage=2, assembly=asm.FullName, units="mm", external=True, routes=[rec], plan=p)
    with open(os.path.join(run_dir, "run.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    log("pipe placed on your sketch - the assembly is NOT saved (save it in Solid Edge)")
    return dict(assembly=asm.FullName, folder=run_dir, routes=[rec])
