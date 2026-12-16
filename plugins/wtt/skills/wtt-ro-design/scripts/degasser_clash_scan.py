"""bounding-box clash scan of the open degasser assembly: every leaf occurrence (sub-assemblies expanded) against every other
from a DIFFERENT group; overlap > tol in all three axes is reported.  Expected contacts (same set, fasteners vs their flanges,
parts touching the shell set) are filtered by group."""
import sys, itertools
sys.path.insert(0, r"C:\Users\Administrator\.claude\skills\wtt-ro-design\scripts")
import se_common as se
P=r"C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS\Degasser-Design\20FEET-DEG\3D DESIGN"
asm=se.find_open(P+r"\WTT-DGT-2000-PPH.asm") or se.open_doc(P+r"\WTT-DGT-2000-PPH.asm")[0]
items=[]
def walk(occs, group):
    for i in range(1, occs.Count+1):
        o=occs.Item(i)
        try: sub=o.Subassembly
        except Exception: sub=False
        if sub:
            walk(o.SubOccurrences, o.Name)
        else:
            try: items.append((group, o.Name, tuple(o.Range())))
            except Exception: pass
walk(asm.Occurrences, "TOP")
print("leaf items:", len(items))
tol=0.004
skip=lambda n: any(k in n for k in ("PALL-RING-25", "WASHER", "NUT", "BOLT", "THREADED", "GASKET"))
hits=[]
for (g1,n1,r1),(g2,n2,r2) in itertools.combinations(items, 2):
    if g1==g2 and g1!="TOP": continue
    if skip(n1) or skip(n2): continue
    ox=min(r1[3],r2[3])-max(r1[0],r2[0]); oy=min(r1[4],r2[4])-max(r1[1],r2[1]); oz=min(r1[5],r2[5])-max(r1[2],r2[2])
    if ox>tol and oy>tol and oz>tol:
        hits.append((round(min(ox,oy,oz)*1000), g1.split(":")[0][-28:], n1.split(":")[0][-34:], g2.split(":")[0][-28:], n2.split(":")[0][-34:]))
hits.sort(reverse=True)
print("bbox overlaps > 4 mm between different groups:", len(hits))
for h in hits[:60]: print("  %4d mm | %-28s %-34s | %-28s %-34s" % h)
