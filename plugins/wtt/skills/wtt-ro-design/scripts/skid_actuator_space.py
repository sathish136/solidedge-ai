import os,math
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"skid_foul_check.py")).read().split("fouls = []")[0]
import sys; sys.argv=["x","0.003"]; exec(src)
def mbox(e,b):
    lo,hi=b; cs=[xf(e["M"],(x,y,z)) for x in (lo[0],hi[0]) for y in (lo[1],hi[1]) for z in (lo[2],hi[2])]
    return [min(c[k] for c in cs) for k in range(3)],[max(c[k] for c in cs) for k in range(3)]
ACT=("3WAY","3PBV_DN","3PBV_ASME","PBFV_DN","PNEUMATIC-BV","AUTOGLOBE")
print("== parts above the frame top (z > 2.10) inside the frame plan (|x|<2.64)")
for e in P:
    if e["ab"][1][2]>2.10 and abs((e["ab"][0][0]+e["ab"][1][0])/2)<2.64 and "LIFTING" not in e["name"].upper():
        print("   %-8s %-50s top z %.3f"%(e["grp"][9:16],e["name"][:50],e["ab"][1][2]))
print("== actuator free space (gap from the valve's largest body to the nearest other part, connected pipes ignored)")
for e in P:
    u=e["name"].upper()
    if not any(a in u for a in ACT): continue
    bx=sorted(e["boxes"],key=lambda b:-math.prod(b[1][k]-b[0][k] for k in range(3)))
    act=mbox(e,bx[0]) if len(bx)>1 else e["ab"]
    best=(9,None)
    for f in P:
        if f is e or (e["set"] and f["set"]==e["set"]): continue
        fu=f["name"].upper()
        if fu.startswith(("PIPE_","ELBOW","REDUCER","STUBEND","FLANGE","EQUAL TEE","ENDCAP","CLAMP")): continue
        lo,hi=f["ab"]; d=math.sqrt(sum(max(lo[k]-act[1][k],0,act[0][k]-hi[k])**2 for k in range(3)))
        if d<best[0]: best=(d,f["name"])
    print("   %-8s %-28s %-40s nearest %4.0f mm  %s"%(e["grp"][9:16],(e["set"] or "")[:28],e["name"][:40],best[0]*1000,(best[1] or "")[:40]))
