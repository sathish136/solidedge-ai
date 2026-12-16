# Strict pipe support audit (user 16-11-2026: "all pipes need proper supporting in frame connection for the fabrication and shipping").
# Every straight pipe >= 0.30 m needs its OWN welded clamp(s), each clamp tied to a frame / support member (gap <= 15 mm),
# count >= ceil(L / span(DN)); clamps on neighbouring pipes do not count. Read only; writes a CSV next to the top assembly.
import sys, math, re, os, csv
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "skid_foul_check.py")).read().split("fouls = []")[0]
sys.argv = ["x", "0.003"]
exec(src)
SPAN = [(32, 1.5), (65, 2.0), (100, 2.5), (999, 3.0)]
def span(dn): return next(s for d, s in SPAN if dn <= d)
def gap(a, b): return math.sqrt(sum(max(a[0][k] - b[1][k], 0, b[0][k] - a[1][k]) ** 2 for k in range(3)))
FRAME = [e for e in P if re.match(r"(SQ|REC)_TUBE", e["name"].upper())]
CL = [e for e in P if e["name"].upper().startswith("CLAMP")]
rows = []
for e in P:
    if e.get("kind") != "cyl": continue
    L = math.dist(e["a"], e["b"])
    if L < 0.30: continue
    dn = int(re.search(r"DN(\d+)", e["name"]).group(1))
    own = [c for c in CL if gap(c["ab"], e["ab"]) < 0.004]
    tied = [c for c in own if any(gap(c["ab"], f["ab"]) <= 0.015 for f in FRAME)]
    need = max(1, math.ceil(L / span(dn)))
    vert = abs(e["a"][2] - e["b"][2]) > 0.8 * L
    near = min(gap(f["ab"], e["ab"]) for f in FRAME)
    status = "OK" if len(tied) >= need else ("CLAMP NOT TIED" if len(own) >= need else "MISSING")
    rows.append(dict(group=e["grp"][9:16], pipe=e["name"].split(":")[0], dn=dn, length_m=round(L, 2), vertical=vert,
                     own_clamps=len(own), tied_to_frame=len(tied), needed=need, nearest_frame_mm=round(near * 1000), status=status))
out = os.path.join(os.path.dirname(TOP), "pipe_support_strict.csv")
with open(out, "w", newline="", encoding="utf-8") as fh:
    w_ = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w_.writeheader(); w_.writerows(rows)
from collections import Counter
print("pipes >= 0.30 m:", len(rows), dict(Counter(r["status"] for r in rows)))
print("needing an extension (nearest frame > 150 mm):", sum(1 for r in rows if r["status"] != "OK" and r["nearest_frame_mm"] > 150))
for g, n in sorted(Counter(r["group"] for r in rows if r["status"] != "OK").items()): print("  ", g, n)
print("csv", out)
