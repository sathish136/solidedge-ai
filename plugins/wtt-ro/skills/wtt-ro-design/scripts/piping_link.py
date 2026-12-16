"""PIPING LINK - live update of MECH-Design piping from its 3D route sketches.

    python -I piping_link.py <RUN folder>

Every 2 s, while that run's assembly is the active document in Solid Edge (Assembly environment, not inside a
sketch edit), the route sketches are compared with run.json; when one changed, mech_piping_se.update_from_sketch
rebuilds that route's pipes / elbows / inline items (and mates) from the new geometry. The sketch is never changed.
Close this window to stop the link.
"""
import datetime
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pythoncom  # noqa: E402
import win32com.client as w  # noqa: E402
import mech_piping_se as mps  # noqa: E402
import se_common as se  # noqa: E402


def stamp():
    return datetime.datetime.now().strftime("%H:%M:%S")


def changed(asm, data):
    """route ids whose sketch points - or length dimensions - differ from run.json (no Solid Edge changes)."""
    sks = {asm.Sketches3D.Item(k).Name: asm.Sketches3D.Item(k) for k in range(1, asm.Sketches3D.Count + 1)}
    out = []
    for rec in data.get("routes", []):               # a typed / new dimension counts as a change (sync_dims applies it)
        sk = sks.get(mps.skname(rec))
        last = rec.get("dims_mm") if isinstance(rec.get("dims_mm"), dict) else {}
        if sk is None:
            continue
        try:
            now = {sk.Dimensions.Item(k).Name: sk.Dimensions.Item(k).Value * 1000 for k in range(1, sk.Dimensions.Count + 1)}
        except Exception:
            continue
        if set(now) != set(last) or any(abs(now[n] - last[n]) > 0.05 for n in now):
            out.append(rec["route_id"])
    sk_of = {rec["route_id"]: mps.skname(rec) for rec in data.get("routes", [])}
    for r in data["plan"]["routes"]:
        sk = sks.get(sk_of.get(r["route_id"], r["route_id"]))
        if sk is None:
            continue
        try:
            pts, _ = mps.sketch_chain(sk)
        except Exception:
            continue                                     # mid-edit (lines not connected yet): try again later
        new = [[v * 1000.0 for v in p] for p in pts]
        if len(new) != len(r["points"]) or any(max(abs(a[k] - b[k]) for k in range(3)) > 0.05 for a, b in zip(new, r["points"])):
            if r["route_id"] not in out:
                out.append(r["route_id"])
    return out


def main(run_dir):
    pythoncom.CoInitialize()
    data = json.load(open(os.path.join(run_dir, "run.json"), encoding="utf-8"))
    target = os.path.abspath(data["assembly"]).lower()
    print(f"[{stamp()}] PIPING LINK on {data['assembly']}")
    print("           edit a route sketch in Solid Edge; the pipes follow when you finish the sketch edit. Close to stop.")
    while True:
        time.sleep(2)
        try:
            app = w.GetActiveObject("SolidEdge.Application")
            doc = app.ActiveDocument
            if os.path.abspath(str(doc.FullName)).lower() != target or app.ActiveEnvironment != "Assembly":
                continue
            data = json.load(open(os.path.join(run_dir, "run.json"), encoding="utf-8"))
            ids = changed(doc, data)
            if not ids:
                continue
            print(f"[{stamp()}] sketch changed: {', '.join(ids)} - updating ...")
            se._app = None
            for line in mps.update_from_sketch(run_dir, log=lambda x: print("           " + x)):
                pass
            print(f"[{stamp()}] done")
        except Exception as ex:
            print(f"[{stamp()}] waiting ({str(ex)[:80]})")


if __name__ == "__main__":
    if len(sys.argv) < 2 or not os.path.exists(os.path.join(sys.argv[1], "run.json")):
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1])
