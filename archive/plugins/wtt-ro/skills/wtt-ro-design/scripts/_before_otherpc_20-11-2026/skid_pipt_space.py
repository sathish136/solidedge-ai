# PI-PT maintenance space (CORRECTIONS_0774 #144): every PI / PT set must be free to ROTATE about its tapping axis (to unscrew it).
# Sweep = cylinder around the tapping axis through the root of the set, radius = farthest point of the gauge / transmitter from that axis,
# axial span = the set's own span. Any other part (not the set, not the host pipe) inside the sweep is reported. Read only.
import sys, math, re, os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "skid_foul_check.py")).read().split("fouls = []")[0]
TOPP = os.environ.get("WTT_TOP")
if TOPP: src = src.replace(r"WTT-0774-RO-2000KLD\3D DESIGN", TOPP)
sys.argv = ["x", "0.003"]
exec(src)


def corners(e):
    lo, hi = e["lo"], e["hi"]
    return [xf(e["M"], (x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]


sets = {}
for e in P:
    if e["set"] and re.match(r"PI[-_ (]", e["set"].upper()):
        sets.setdefault((e["grp"], e["set"]), []).append(e)
for (grp, sn), parts in sorted(sets.items()):
    stems = [e for e in parts if e.get("kind") == "cyl"]
    if not stems: continue
    st = max(stems, key=lambda e: math.dist(e["a"], e["b"]))
    inst = [e for e in parts if re.search(r"GUAGE|GAUGE|TRANSMITTER", e["name"].upper())]
    if not inst: continue
    # root = stem end farther from the instruments, axis = towards the instruments
    ic = [sum(c[k] for e in inst for c in corners(e)) / (8 * len(inst)) for k in range(3)]
    root = st["a"] if math.dist(st["a"], ic) > math.dist(st["b"], ic) else st["b"]
    tip = st["b"] if root is st["a"] else st["a"]
    u = [tip[k] - root[k] for k in range(3)]; n = math.sqrt(sum(v * v for v in u)); u = [v / n for v in u]
    def radial(p):
        d = [p[k] - root[k] for k in range(3)]; t = sum(d[k] * u[k] for k in range(3))
        return math.sqrt(max(sum(v * v for v in d) - t * t, 0)), t
    pts = [c for e in parts for c in corners(e)]
    R = max(radial(p)[0] for p in pts); t0 = 0.02; t1 = max(radial(p)[1] for p in pts)
    own = {id(e) for e in parts}
    hits = []
    for f in P:
        if id(f) in own: continue
        fu = f["name"].upper()
        if fu.startswith(("WASHER", "M1", "M8", "M2")): continue
        cs = corners(f) + [[sum(c[k] for c in corners(f)) / 8 for k in range(3)]]
        # host pipe: the stem root sits on it
        if f.get("kind") == "cyl" and min(math.dist(root, f["a"]), math.dist(root, f["b"])) < 2 and radial(cs[-1])[1] < 0.03: continue
        inside = [c for c in cs if radial(c)[0] < R and t0 < radial(c)[1] < t1]
        if inside: hits.append(f["grp"][9:16] + " " + f["name"].split(":")[0][:40])
    print("%-8s %-34s sweep R %3.0f mm, %3.0f mm long | %s" % (grp[9:16], sn[:34], R * 1000, (t1 - t0) * 1000, ("BLOCKED by: " + "; ".join(sorted(set(hits))[:5])) if hits else "free"))
