"""Geometry-only run of the rack builder (no Solid Edge): every placement, route, clash / envelope / branch / PI-PT /
actuator check runs as in a real build, against stand-in COM objects. Finds the failures in about a minute so the real
build (10+ min, live in the user's Solid Edge) runs once (user 05-11-2026: "overcome all failures before run").

    python -I dry_run.py <design.json> [--out <root>] [--json <result.json>]

Part boxes / ports come from the se_ports cache (parts measured in earlier builds). Prints the checks and the
"Still for the designer" list; exit code 0 = clean, 1 = something to fix.
"""
import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se          # noqa: E402
import se_ports                 # noqa: E402
import se_piping as sp          # noqa: E402


class M:
    """Universal stand-in for a COM object: any attribute / call returns another stand-in."""

    def __init__(self, name="m"):
        self._n = name

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return M(k)

    def __call__(self, *a, **kw):
        return M(self._n + "()")

    def __iter__(self):
        return iter(())

    def __int__(self):
        return 1

    __index__ = __int__

    def __float__(self):
        return 0.0

    def __bool__(self):
        return True

    def __len__(self):
        return 0

    def __eq__(self, o):
        return False

    def __hash__(self):
        return id(self)

    def __lt__(self, o):
        return False

    __gt__ = __le__ = __ge__ = __lt__

    def Range(self):
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)


_by_name = None


def _cached(path):
    global _by_name
    c = se_ports._load()
    key = os.path.abspath(path).lower()
    if key in c:
        return c[key]
    if _by_name is None:
        _by_name = {}
        for k, v in c.items():
            _by_name.setdefault(os.path.basename(k.split("|")[0]), v)
    return _by_name.get(os.path.basename(key))


UNMEASURED = set()
PLACED_OCC = []


def fake_measure(path, force=False):
    info = _cached(path)
    if info:
        return info
    UNMEASURED.add(os.path.abspath(path))
    return dict(mtime=0, type=1, models=1, ports=[], bbox=None)


class Occ:
    def __init__(self, path, R, t):
        self.path, self.R, self.t = path, R, t

    def GetRangeBox(self):
        info = _cached(self.path) or {}
        bb = info.get("bbox")
        if not bb:
            raise RuntimeError("no cached box")
        lo, hi = bb
        cs = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        w = [sp.v_add(sp.apply(self.R, c), self.t) for c in cs]
        return (tuple(min(q[k] for q in w) for k in range(3)), tuple(max(q[k] for q in w) for k in range(3)))

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return M(k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("design")
    ap.add_argument("--out", default=r"C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS\work\dry")   # never the real output
    ap.add_argument("--paths", help="write every route (tag, points), segment and body here for inspection")
    ap.add_argument("--json")
    a = ap.parse_args()
    d = json.load(open(a.design, encoding="utf-8"))

    # stand-ins for everything that would talk to Solid Edge
    se.connect = lambda *a_, **k_: M("app")
    se.open_doc = lambda *a_, **k_: (M("doc"), False)
    se.save_as_retry = lambda *a_, **k_: None
    se.close_docs_under = lambda *a_, **k_: None
    se.fit_view = lambda *a_, **k_: None
    se.set_custom = lambda *a_, **k_: None
    se.set_summary = lambda *a_, **k_: None
    se.make_pipe = lambda lib, out, L: out          # the real build verifies spool lengths in Solid Edge; nothing to open here
    se.verify_spool = lambda *a, **k: True
    se_ports.measure = fake_measure
    if hasattr(se_ports, "measure_asm"):
        se_ports.measure_asm = lambda p, force=False: fake_measure(p)

    def put(self, path, R, t, tag, note=""):
        self.log(tag, os.path.basename(path), t, note)
        PLACED_OCC.append((path, R, tuple(t), tag))
        return Occ(path, R, t)
    sp.Router.put = put

    import ro_rack_chained
    from contextlib import contextmanager

    @contextmanager
    def part_set(self, name):
        yield M("set")
    # never save / delete / place documents: flange sets, sub-assembly saves, route sketches
    ro_rack_chained.RackRO.part_set = part_set
    ro_rack_chained.RackRO.finish_groups = lambda self: None
    ro_rack_chained.RackRO.close_open = lambda self: None
    proj = d.get("project") or "WTT"
    kld = int(round((d.get("inputs") or {}).get("kld") or 0))
    parts = os.path.join(a.out, f"{proj}-RO-{kld}KLD", "3D DESIGN", "PARTS")
    placed = []

    def log(tag, file, t, note=""):
        placed.append(dict(tag=tag, file=file, x=round(t[0], 3), y=round(t[1], 3), z=round(t[2], 3), note=note))
    # generated parts (vessels, tubes, pipe cuts, pads...) count as existing in the dry PARTS folder: no generator runs
    real_exists = os.path.exists
    root_ = os.path.abspath(os.path.dirname(parts)).lower()
    os.path.exists = lambda p_: True if os.path.abspath(str(p_)).lower().startswith(root_) else real_exists(p_)
    real_remove = os.remove
    os.remove = lambda p_: None if os.path.abspath(str(p_)).lower().startswith(root_) else real_remove(p_)
    t0 = time.time()
    m = ro_rack_chained.RackRO(M("asm"), parts, d, log, copy_parts=False)
    m.paths_sketches = False
    info = m.build()
    dt = time.time() - t0
    todo = list(m.todo)
    keys = ("FOULING", "ENVELOPE", "BRANCH CHECK:", "no clear", "actuator / limit switch", "no clear spot", "STEP FAILED",
            "OUT OF SKID", "BATTERY LIMIT", "OPEN END", "SUPPORT CHECK", "HOSE FAILED")
    problems = [t for t in todo if any(k in t for k in keys)]
    print(f"DRY RUN {proj}: {len(placed)} placements, {dt:.0f} s, {len(m.errors)} step errors, {len(problems)} problems")
    for e in m.errors:
        print("  ERROR", e)
    for p in problems:
        print("  -", p[:1500])
    for n in m.notes:
        if any(k in n for k in ("fouling check", "envelope", "BRANCH CHECK", "battery", "pipe supports sized")):
            print("  ok:", n[:400])
    # ---- connectivity: every spool pipe end must touch an elbow / tee / reducer / cap / valve / flange set body or another pipe
    import re as _re
    gaps = []
    spools = []
    others = []
    for path, R, t, tag in PLACED_OCC:
        b = os.path.basename(path)
        mm = _re.match(r"PIPE_ASME_SS316L_SCH(?:05|10)_DN(\d+)_L(\d+)\.par", b, _re.I)
        if mm:
            dn, L = int(mm.group(1)), int(mm.group(2)) / 1000.0
            ax = (m._specs.get((dn, "SCH-10")) or m._specs.get((dn, "SCH-05")) or {}).get("axis", (1.0, 0.0, 0.0))
            p0 = tuple(t)
            p1 = sp.v_add(sp.apply(R, sp.v_mul(ax, L)), t)
            spools.append((tag, p0, p1, ro_rack_chained.OD[dn] / 2))
        else:
            up = b.upper()
            if any(w in up for w in ("PROTEC", "SQT_", "RT_", "BASE_PLATE", "LADDER", "SADDLE", "STRAP", "STANCHION", "LIFTING", "PERMEATE_HOSE", "CLAMP", "ANCHOR", "THREADED_ROD", "HEX", "PLAIN WASHER", "NUT")):
                continue
            info = _cached(path) or {}
            bb = info.get("bbox")
            if not bb:
                continue
            lo, hi = bb
            cs = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
            w = [sp.v_add(sp.apply(R, c), t) for c in cs]
            others.append((tuple(min(q[k] for q in w) for k in range(3)), tuple(max(q[k] for q in w) for k in range(3)), tag))
    tol = float(os.environ.get("GAP_TOL", "0.014"))
    for i, (tag, p0, p1, r) in enumerate(spools):
        for pe in (p0, p1):
            ok = False
            for lo, hi, ot in others:
                if all(lo[k] - tol <= pe[k] <= hi[k] + tol for k in range(3)):
                    ok = True
                    break
            if not ok:
                for j, (tag2, q0, q1, r2) in enumerate(spools):
                    if j == i:
                        continue
                    if min(sp.v_len(sp.v_sub(pe, q0)), sp.v_len(sp.v_sub(pe, q1))) < tol or ro_rack_chained.seg_dist(pe, pe, q0, q1) < r2 + tol:
                        ok = True
                        break
            if not ok:
                gaps.append(f"{tag} end ({pe[0]:.3f}, {pe[1]:.3f}, {pe[2]:.3f})")
    # ---- STRICT: a spool end must meet a real connection FACE (port centre) of another part, or another spool end, within 6 mm
    faces_ = []
    for path, R, t, tag in PLACED_OCC:
        b = os.path.basename(path)
        if _re.match(r"PIPE_ASME_SS316L_SCH(?:05|10)_DN(\d+)_L(\d+)\.par", b, _re.I):
            continue
        info = _cached(path) or {}
        for pt_ in info.get("ports", []):
            if pt_.get("boundary") and pt_["r"] > 0.008:
                faces_.append((sp.v_add(sp.apply(R, pt_["c"]), t), tag))
    strict = []
    for i, (tag, p0, p1, r) in enumerate(spools):
        for pe in (p0, p1):
            ok = any(sp.v_len(sp.v_sub(pe, f)) < 0.006 for f, _ft in faces_)
            if not ok:
                ok = any(j != i and min(sp.v_len(sp.v_sub(pe, q0)), sp.v_len(sp.v_sub(pe, q1))) < 0.006 for j, (t2, q0, q1, r2) in enumerate(spools))
            if not ok:
                strict.append((tag, pe))
    print(f"  STRICT: {len(strict)} spool ends meet no connection face / pipe end within 6 mm")
    seen_ = set()
    for tg_, pe in strict:
        k_ = (tg_, round(pe[0], 2), round(pe[1], 2), round(pe[2], 2))
        if k_ not in seen_:
            seen_.add(k_)
            print("    STRICT-GAP", tg_, [round(c, 3) for c in pe])
    print(f"  CONNECTIVITY: {len(spools)} spool pipes, {len(gaps)} dangling ends")
    for g_ in gaps:
        print("    GAP", g_)
    if a.json:
        pass
    lib_um = sorted(u for u in UNMEASURED if "\\work\\dry" not in u.lower() and os.path.exists(u))
    if lib_um:
        print(f"  UNMEASURED library parts ({len(lib_um)}): measure before the real build")
        for u in lib_um:
            print("    ", u)
    if a.paths:
        json.dump(dict(paths=m.paths, segs=m.segs, bodies=m.bodies, hoses=getattr(m, '_hose_pts', []), placed=placed), open(a.paths, "w", encoding="utf-8"))
    if a.json:
        json.dump(dict(placements_list=placed, placements=len(placed), seconds=dt, errors=m.errors, problems=problems, todo=todo, notes=m.notes),
                  open(a.json, "w", encoding="utf-8"), indent=1)
    sys.exit(1 if (problems or m.errors) else 0)


if __name__ == "__main__":
    main()
