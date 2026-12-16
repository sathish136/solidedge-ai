"""Fabrication details on a generated base plate part (user 05-11-2026): R10 rounds on the four corner edges (no sharp edges)
and through-holes for the anchors (M16 -> 18 mm). Edits the part model in place, idempotent (custom property PLATE_DETAILS).

Plate convention (se_common.make_tube plates): X centred, Y from 0 to L, Z centred (thickness along Z)."""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402

HOLES = {   # local (x, y) of the anchor holes per plate
    "BASE_PLATE_200X200X6": [(sx * 0.065, y) for sx in (1, -1) for y in (0.035, 0.165)],
    "BASE_PLATE_200X180X6": [(sx * 0.065, y) for sx in (1, -1) for y in (0.035, 0.145)],      # 35 from both edges (#34)
    "BASE_PLATE_200X140X6": [(sx * 0.065, 0.035) for sx in (1, -1)],      # user 10-11-2026 (#34): 35 mm from BOTH edges (was 50 from the short side)
    "BASE_PLATE_200X280X6": [(sx * 0.065, y) for sx in (1, -1) for y in (0.070, 0.210)],
    "STANCHION_BASE_PLATE_150X150X6": [(sx * 0.050, y) for sx in (1, -1) for y in (0.025, 0.125)],
}
HOLE_D = 0.018
RADIUS = 0.010


def _corner_edges(body):
    lo, hi = body.GetRange()
    ext = [hi[k] - lo[k] for k in range(3)]
    k_t = min(range(3), key=lambda k: ext[k])
    edges = body.Edges(1)
    sel = []
    for i in range(1, edges.Count + 1):
        e = edges.Item(i)
        try:
            a, b = e.GetEndPoints()
        except Exception:
            continue
        d = [b[k] - a[k] for k in range(3)]
        L = math.sqrt(sum(c * c for c in d))
        if L > 1e-6 and abs(abs(d[k_t]) - L) < 1e-6 and abs(L - ext[k_t]) < 1e-5:
            sel.append(e)
    return sel, ext, k_t


def detail(path, holes=None, radius=RADIUS, hole_d=HOLE_D, app=None):
    """Rounds + anchor holes on the plate part at `path`. Returns a short status string."""
    name = os.path.splitext(os.path.basename(path))[0].upper().replace("_R10", "")
    name = re.sub(r"X(\d+)$", "X6", name)        # HOLES keyed by plan size; thickness (X5 / X6 / X10) does not change the holes
    holes = HOLES.get(name, []) if holes is None else holes
    app = app or se.connect()
    doc = app.Documents.Open(path)
    try:
        try:
            if str((se.get_custom(doc) or {}).get("PLATE_DETAILS", "")) == "R10+HOLES-THROUGH":
                return "already detailed"
        except Exception:
            pass
        model = doc.Models.Item(1)
        for i in range(model.Chamfers.Count, 0, -1):          # chamfers replaced by rounds (user: radius, not chamfer)
            try:
                model.Chamfers.Item(i).Delete()
            except Exception:
                pass
        status = []
        if model.Rounds.Count == 0:
            sel, ext, k_t = _corner_edges(model.Body)
            done = False
            # one edge set per corner edge: the single-set form rounded only the FIRST edge (06-11-2026, 3 corners stayed sharp)
            for args in ((len(sel), [[e] for e in sel], [radius] * len(sel)), (1, [sel], [radius])):
                try:
                    model.Rounds.Add(*args)
                except Exception:
                    continue
                n_arc = 0
                edges_ = model.Body.Edges(1)
                for i_ in range(1, edges_.Count + 1):
                    try:
                        r_ = edges_.Item(i_).Geometry.Radius
                    except Exception:
                        continue
                    if abs(r_ - radius) < 1e-6:
                        n_arc += 1
                if n_arc >= 2 * len(sel):
                    done = True
                    break
                for k_ in range(model.Rounds.Count, 0, -1):       # incomplete: remove and try the other form
                    try:
                        model.Rounds.Item(k_).Delete()
                    except Exception:
                        pass
            status.append(f"R{int(radius*1000)} on {len(sel)} corners" if done else "ROUNDS FAILED")
        ok_ = True
        if holes and model.ExtrudedCutouts.Count == 0:
            # profile on the mid-thickness plane: one through-all cutout each way (a one-sided cut only reaches half the plate)
            v0 = model.Body.Volume
            for ext_side in ((se.IG_LEFT, se.IG_LEFT), (se.IG_RIGHT, se.IG_RIGHT)):
                prof = doc.ProfileSets.Add().Profiles.Add(doc.RefPlanes.Item(1))
                for x_, y_ in holes:
                    prof.Circles2d.AddByCenterRadius(x_, y_, hole_d / 2)
                if prof.End(se.IG_PROFILE_CLOSED) != 0:
                    ok_ = False
                    break
                model.ExtrudedCutouts.AddThroughAll(prof, *ext_side)
            lo_, hi_ = model.Body.GetRange()
            t_ = min(hi_[k] - lo_[k] for k in range(3))
            want = len(holes) * math.pi * (hole_d / 2) ** 2 * t_
            ok_ = ok_ and abs((v0 - model.Body.Volume) - want) < 0.05 * want
            status.append(f"{len(holes)} x d{int(hole_d*1000)} through-holes" if ok_ else "HOLES FAILED")
        if not ok_ or "ROUNDS FAILED" in status:
            raise RuntimeError("plate details incomplete: " + ", ".join(status))
        se.set_custom(doc, PLATE_DETAILS="R10+HOLES-THROUGH", HOLES=f"{len(holes)} x d{int(hole_d*1000)} (M16 anchors)")
        doc.Save()
        return ", ".join(status)
    finally:
        doc.Close(False)


if __name__ == "__main__":
    import glob
    import sys
    parts = sys.argv[1]
    for f in sorted(glob.glob(os.path.join(parts, "*BASE_PLATE*.par"))):
        n = os.path.splitext(os.path.basename(f))[0].upper()
        if n in HOLES:
            try:
                print(os.path.basename(f), "->", detail(f))
            except Exception as ex:
                print(os.path.basename(f), "FAILED", str(ex)[:120])
