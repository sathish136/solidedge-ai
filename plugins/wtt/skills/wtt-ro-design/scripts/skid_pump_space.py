# Pump removal space (CORRECTIONS_0774 #147): no valve / actuator / instrument may sit in a pump's removal envelope =
# the pump's plan box grown by CLEAR on every side, from the pump base up to the frame top. Pipes on the pump's own suction /
# discharge are allowed (they are unbolted). Read only.  env WTT_TOP = "<folder>\3D DESIGN" of the top to check.
import sys, re, os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "skid_foul_check.py")).read().split("fouls = []")[0]
if os.environ.get("WTT_TOP"): src = src.replace(r"WTT-0774-RO-2000KLD\3D DESIGN", os.environ["WTT_TOP"])
sys.argv = ["x", "0.003"]
exec(src)
CLEAR = float(os.environ.get("WTT_PUMP_CLEAR", "0.10"))
TOPZ = max(e["ab"][1][2] for e in P if "80X80" in e["name"].upper())
VALVE = re.compile(r"3WAY|3PBV|PBFV|PNEUMATIC|AUTOGLOBE|GLOBE|KGV|NRV|EMFM|PRESSURE_|BV_|GATE", re.I)
for p in [e for e in P if e["name"].upper().startswith("HPP-")]:
    lo, hi = p["ab"]
    env = ([lo[0] - CLEAR, lo[1] - CLEAR, lo[2]], [hi[0] + CLEAR, hi[1] + CLEAR, TOPZ])
    hits = []
    for e in P:
        if e is p or not VALVE.search(e["name"]): continue
        a, b = e["ab"]
        if all(a[k] < env[1][k] and b[k] > env[0][k] for k in range(3)):
            hits.append("%s %s" % (e["grp"][9:16], (e["set"] + ">" if e["set"] else "") + e["name"].split(":")[0][:40]))
    print("%-34s envelope x %.2f..%.2f y %.2f..%.2f | %s" % (p["name"].split(":")[0], env[0][0], env[1][0], env[0][1], env[1][1],
                                                                ("IN THE WAY: " + "; ".join(sorted(set(hits)))) if hits else "free"))
