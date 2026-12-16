# Move ROUTE vertices programmatically (same refit as a user sketch edit, CORRECTIONS_0774 #101), then redraw the sketch.
#   python -I route_move.py <group.asm> "<sketch name>" <vertex indices comma> <axis x|y|z> <new value>
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import route_tool as rt

group, sk_name, idx, axis, val = sys.argv[1], sys.argv[2], [int(i) for i in sys.argv[3].split(",")], "xyz".index(sys.argv[4]), float(sys.argv[5])
app = rt.app
g = next((app.Documents.Item(i) for i in range(1, app.Documents.Count + 1) if app.Documents.Item(i).FullName.lower() == group.lower()), None) or app.Documents.Open(group)
if g.ReadOnly: raise SystemExit("read-only")
f = os.path.join(rt.routes_dir(g.FullName), os.path.splitext(os.path.basename(g.FullName))[0] + ".json")
data = json.load(open(f))
r = next(r for r in data["routes"] if r["sketch"] == sk_name)
Vn = [list(v) for v in r["verts"]]
for i in idx: Vn[i][axis] = val
orig = rt.sketch_points
if os.environ.get('WTT_NOGUARD'): rt.joins_other_line = lambda *a, **k: None   # coordinated multi-route move
rt.sketch_points = lambda sk: Vn if sk.Name == sk_name else orig(sk)
try:
    for line in rt.refit(g): print(line)
finally:
    rt.sketch_points = orig
rt.redraw(g, sk_name)
g.Save()
print("moved", sk_name, idx, "xyz"[axis], "=", val)
g.Close(False)
