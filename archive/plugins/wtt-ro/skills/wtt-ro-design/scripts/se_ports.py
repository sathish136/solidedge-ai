"""Measure the connection ports of Solid Edge library parts (pipes, fittings, valves,
vessels, pumps) so that se_piping.py can chain them end to end.

A port is a planar annular face that lies on the part's bounding box: its centre is
the connection point, its outward normal the flow axis, its ring radius tells the DN.
Results are cached in cache/fittings.json keyed by file path + modified time.

    python -I se_ports.py "<part.par>" [...]      # print measured ports
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache", "fittings.json")
IG_QUERY_PLANE = 6
_cache = None


def _load():
    global _cache
    if _cache is None:
        try:
            with open(CACHE, encoding="utf-8") as f:
                _cache = json.load(f)
        except Exception:
            _cache = {}
    return _cache


def _save():
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(_cache, f, indent=1)


def measure(path, force=False):
    """Return dict(bbox=(lo, hi), ports=[{c, n, r, boundary}], models=n, type=doc type)."""
    path = os.path.abspath(path)
    key = path.lower()
    c = _load()
    try:
        mtime = int(os.path.getmtime(path))
    except OSError:
        mtime = 0
    if not force and key in c and c[key].get("mtime") == mtime:
        return c[key]
    doc, _ = se.open_doc(path)
    try:
        info = dict(mtime=mtime, type=doc.Type, models=0, ports=[])
        if doc.Type == 3:   # assembly: bbox only (ports are declared in the catalog)
            r = tuple(doc.Range())
            info["bbox"] = [list(r[:3]), list(r[3:])]
        else:
            lo = [1e9] * 3
            hi = [-1e9] * 3
            bodies = []
            for mi in range(1, doc.Models.Count + 1):
                try:
                    body = doc.Models.Item(mi).Body
                    mn, mx = se.dyn(body).GetRange()
                except Exception:
                    continue
                bodies.append(body)
                lo = [min(a, b) for a, b in zip(lo, mn)]
                hi = [max(a, b) for a, b in zip(hi, mx)]
            info["models"] = len(bodies)
            info["bbox"] = [lo, hi]
            faces_seen = []
            for body in bodies:
                try:
                    faces = body.Faces(IG_QUERY_PLANE)
                except Exception:
                    continue
                for i in range(1, faces.Count + 1):
                    try:
                        mn, mx = se.dyn(faces.Item(i)).GetRange()
                    except Exception:
                        continue
                    size = [b - a for a, b in zip(mn, mx)]
                    flat = [k for k in range(3) if size[k] < 8e-4]
                    if len(flat) != 1:
                        continue
                    k = flat[0]
                    cen = [(a + b) / 2 for a, b in zip(mn, mx)]
                    r = max(size[j] for j in range(3) if j != k) / 2
                    if r < 0.003:
                        continue
                    near_min = abs(cen[k] - lo[k]) < 2.5e-3
                    near_max = abs(cen[k] - hi[k]) < 2.5e-3
                    n = [0.0, 0.0, 0.0]
                    n[k] = -1.0 if near_min else (1.0 if near_max else (1.0 if cen[k] >= (lo[k] + hi[k]) / 2 else -1.0))
                    rec = dict(c=[round(v, 5) for v in cen], n=n, r=round(r, 5), boundary=bool(near_min or near_max),
                               w=[round(v, 5) for v in size])
                    if any(abs(rec["c"][j] - f["c"][j]) < 1e-4 for f in faces_seen for j in (0,)) and any(
                            all(abs(rec["c"][j] - f["c"][j]) < 1e-4 for j in range(3)) and abs(rec["r"] - f["r"]) < 1e-4 for f in faces_seen):
                        continue
                    faces_seen.append(rec)
            info["ports"] = sorted(faces_seen, key=lambda f: (not f["boundary"], -f["r"]))
    finally:
        doc.Close(False)
    c[key] = info
    _save()
    return info


def measure_asm(asm_path, force=False):
    """Ports of a sub-assembly (valve + brackets, filter housing...): union of its parts' boundary
    ring faces transformed by each occurrence matrix, keeping only faces on the assembly's bbox."""
    asm_path = os.path.abspath(asm_path)
    key = asm_path.lower() + "|asm"
    c = _load()
    try:
        mtime = int(os.path.getmtime(asm_path))
    except OSError:
        mtime = 0
    if not force and key in c and c[key].get("mtime") == mtime:
        return c[key]
    doc, _ = se.open_doc(asm_path)
    try:
        rng = tuple(doc.Range())
        lo, hi = list(rng[:3]), list(rng[3:])
        ports = []
        occs = doc.Occurrences
        for i in range(1, occs.Count + 1):
            o = occs.Item(i)
            try:
                fn = o.OccurrenceFileName
                M = se.dyn(o).GetMatrix()
            except Exception:
                continue
            if not os.path.exists(fn) or fn.lower().endswith(".asm"):
                continue
            part = measure(fn)
            # GetMatrix is row-vector: world = local * M, i.e. world_r = sum_k local_k * M[4k + r]
            R = [[M[4 * k + r] for k in range(3)] for r in range(3)]
            t = M[12:15]
            for p in part.get("ports", []):
                cw = [sum(R[r][k] * p["c"][k] for k in range(3)) + t[r] for r in range(3)]
                nw = [sum(R[r][k] * p["n"][k] for k in range(3)) for r in range(3)]
                ax = max(range(3), key=lambda k: abs(nw[k]))
                on_box = abs(cw[ax] - lo[ax]) < 4e-3 or abs(cw[ax] - hi[ax]) < 4e-3
                ports.append(dict(c=[round(v, 5) for v in cw], n=[round(v, 5) for v in nw], r=p["r"], boundary=bool(on_box), part=os.path.basename(fn)))
        info = dict(mtime=mtime, type=3, models=occs.Count, bbox=[lo, hi], ports=sorted(ports, key=lambda f: (not f["boundary"], -f["r"])))
    finally:
        doc.Close(False)
    c[key] = info
    _save()
    return info


def ports_for_dn(info, od_m, tol=0.45):
    """Boundary ring faces whose radius matches a pipe OD (socket or butt) within tolerance."""
    out = []
    for p in info.get("ports", []):
        if not p["boundary"]:
            continue
        if abs(p["r"] - od_m / 2) <= tol * od_m / 2 or abs(p["r"] - od_m) <= tol * od_m / 2:
            out.append(p)
    return out


if __name__ == "__main__":
    se.connect()
    try:
        for a in sys.argv[1:]:
            p = se.share_path(a)
            info = measure(p, force=True)
            lo, hi = info["bbox"]
            print(f"\n## {os.path.basename(p)} type={info['type']} models={info['models']} bbox={[round(v,4) for v in lo]}..{[round(v,4) for v in hi]}")
            for f in info["ports"][:14]:
                print(f"   {'PORT ' if f['boundary'] else 'inner'} c={f['c']} n={f['n']} r={f['r']}")
    finally:
        se.quit_app()
