# Prepare a pipe group for XpresRoute PIPE (user 18-11-2026: "you click, I prepare").
#  - each ROUTE sketch is split at the inline items (valve sets, flange / stub ends, groove pipes + couplings, reducers): the pipe runs
#    become their own sketch lines, the item lengths become "gap" lines (no pipe) - XpresRoute Pipe is run on the pipe-run lines only
#  - the sketch is redrawn and constrained again (parallel to locked axes + driving lengths + locked start point, black)
#  - the old cut WTT pipes and elbows of the route are deleted (valves, instruments, flanges, couplings, clamps stay)
#  - the json route gets "xpres": pipe-run line numbers + library pipe / SR elbow files; route_link skips it from now on
#   python xpres_prep.py "<group .asm>" [--go]
import os, sys, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import route_tool as rt, route_sketch as rs, xpres_tubes as xt
app = rt.app
LIB = r"\\10.15.5.57\Design share\WTT-SE NEW LIBRARY\SS316L"

def main(group, go):
    g = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == group.lower()]
    opened = not g
    if opened: app.Documents.Open(group); g = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == group.lower()]
    g = g[0]; g.Activate()
    name = os.path.splitext(os.path.basename(group))[0]
    jf = os.path.join(rt.routes_dir(group), name + ".json"); data = json.load(open(jf))
    byname = {g.Occurrences.Item(i).Name: g.Occurrences.Item(i) for i in range(1, g.Occurrences.Count + 1)}
    done = []
    for r in data["routes"]:
        if r.get("xpres"): print(r["sketch"], ": already prepared"); continue
        chains, dns, elbow_at, Ls = xt.plan_route(g, r, byname)
        # size per chain (a route may change size at a reducer: DN100 -> reducer gap -> DN125); most common = route default
        cdn = []
        for c in chains:
            got = {}
            for nm, (si, a0, b0) in r.get("pipe_seg", {}).items():
                lo_, hi_ = min(a0, b0), max(a0, b0)
                if (c["seg_a"], c["a"] - 0.002) <= (si, lo_) and (si, hi_) <= (c["seg_b"], c["b"] + 0.002):
                    k_ = xt.dn_sch(nm); got[k_] = got.get(k_, 0) + 1
            cdn.append(max(got, key=got.get) if got else None)
        known = [x for x in cdn if x]
        if not known: print(r["sketch"], ": no sized pipes - skipped"); continue
        dn, sch = max(set(known), key=known.count)
        V = r["verts"]; n = len(V) - 1
        def at(seg, s):
            u = rt.unit(rt.sub(V[seg + 1], V[seg])); return [V[seg][k] + u[k] * s for k in range(3)]
        # cut points per segment (chain starts / ends inside a segment)
        cuts = {i: set() for i in range(n)}
        for c in chains:
            if c["a"] > 0.0005: cuts[c["seg_a"]].add(round(c["a"], 6))
            if Ls[c["seg_b"]] - c["b"] > 0.0005: cuts[c["seg_b"]].add(round(c["b"], 6))
        NV, segmap = [list(V[0])], []        # segmap: new line index -> (old seg, s0, s1)
        for i in range(n):
            s_prev = 0.0
            for s in sorted(cuts[i]) + [Ls[i]]:
                NV.append(at(i, s) if s < Ls[i] else list(V[i + 1])); segmap.append((i, s_prev, s)); s_prev = s
        # pipe-run lines for each chain (1-based sketch line numbers)
        runs = []
        for c in chains:
            ids = [j + 1 for j, (i, s0, s1) in enumerate(segmap)
                   if (c["seg_a"], c["a"]) <= (i, s0 + 1e-6) and (i, s1 - 1e-6) <= (c["seg_b"], c["b"])]
            runs.append(ids)
        gaps = [j + 1 for j in range(len(segmap)) if not any(j + 1 in rr for rr in runs)]
        pipe = rt.library_pipe("PIPE_ASME_SS316L_SCH%s_DN%d" % (sch, dn))
        elbow = os.path.join(LIB, "SCH-%s" % sch, "ELBOW", "SHORT RADIUS", "ELBOW_ASME_SS316L_SR_SCH-%s_DN%d.par" % (sch, dn))
        print("%s: DN%d SCH%s  %d -> %d lines; pipe runs %s; item gaps %s" % (r["sketch"], dn, sch, n, len(segmap), runs, gaps))
        print("    pipe  %s (%s)\n    elbow %s (%s)" % (pipe, "ok" if pipe and os.path.exists(pipe) else "MISSING", elbow, "ok" if os.path.exists(elbow) else "MISSING"))
        if not go: continue
        old = [byname[x] for x in list(r.get("pipe_seg", {})) + r.get("elbows", []) if x in byname]
        for o in old: o.Delete()
        r["verts"] = NV; r["xpres"] = {"runs": runs, "gaps": gaps, "pipe": pipe, "elbow": elbow, "dn": dn, "sch": sch}
        spec = {}
        for k_, c_ in enumerate(cdn, 1):
            if c_ and c_ != (dn, sch):
                spec[str(k_)] = {"dn": c_[0], "pipe": rt.library_pipe("PIPE_ASME_SS316L_SCH%s_DN%d" % (c_[1], c_[0])),
                                 "elbow": os.path.join(LIB, "SCH-%s" % c_[1], "ELBOW", "SHORT RADIUS", "ELBOW_ASME_SS316L_SR_SCH-%s_DN%d.par" % (c_[1], c_[0]))}
        if spec: r["xpres"]["run_spec"] = spec; print("    per-run sizes:", {k_: v["dn"] for k_, v in spec.items()})
        r["removed"] = [x for x in list(r.get("pipe_seg", {})) + r.get("elbows", [])]; r["pipe_seg"] = {}; r["pipes"] = []; r["elbows"] = []
        done.append(r["sketch"]); print("    removed %d old pipes / elbows" % len(old))
    if go and done:
        json.dump(data, open(jf, "w"), indent=1)
        for s in done: rt.redraw(g, s)
        fp = os.path.join(os.path.dirname(group), os.path.basename(group).split("-300-")[0] + "-300-01-02-00.asm")
        fr = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == fp.lower()]
        fr_new = not fr
        if fr_new: app.Documents.Open(fp); fr = [app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == fp.lower()]
        g.Activate()
        rs.constrain(g, fr[0], only=done)
        if fr_new: fr[0].Close(False)
        g.Save(); print("saved", os.path.basename(group))
    if opened: g.Close(False)

if __name__ == "__main__":
    main(sys.argv[1], "--go" in sys.argv)
