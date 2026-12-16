"""RO skid 3D animation, live in the user's Solid Edge ("ST8"): build-up, then water flowing inside.

    python -I se_animate.py <assembly.asm> [--fps 15] [--size 1280x720]
    animate(asm, out_dir=None, log=print, fps=15, size=(1280, 720)) -> dict

The assembly is opened in the running Solid Edge (never quit) and every part hidden.  A perspective camera
sweeps round while the skid builds itself - frame, pressure vessels, pumps / filter / tanks, piping in flow
order, valves and instruments.  Then the water runs: vessels and pipes turn to tinted glass and streams of small
water dots move inside them in the P&ID service colours (feed green, permeate blue, reject red), the front
advancing in flow order, while the camera flies in to the pump bay, along the vessel rack (green dots in the
annulus of every vessel, blue permeate dots down the centre tube), to the permeate outlet, and pulls back for a
full orbit.  Each stream is one sub-assembly of dots repeating every period (CLOUD_*.asm in ANIMATION/flow,
cached), slid along its pipe / vessel modulo the period - one PutTransform per stream per frame.

Solid Edge's own movie recorder writes <asm folder>/ANIMATION/<name>_animation.wmv; every frame is also saved
as JPEG (frames/f0001.jpg ...) with animation.json (fps, frame count, chapters) for the Design Studio player.
The document is never closed or saved: visibility, styles, triads and camera are recorded first and put back
afterwards, the dot streams and the WTT-FLOW-* / WTT-GLASS-* face styles deleted, and Solid Edge is always left
drawing (ScreenUpdating on; DelayCompute is never touched - see _updates).  Parts are named from the builder's bom.json (tag per placement, same file + nearest origin);
fittings without an entry take the line of the nearest tagged pipe.
"""
import json
import math
import os
import random
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402

SERVICE_RGB = {"feed": (0.10, 0.70, 0.22), "permeate": (0.12, 0.40, 0.90), "reject": (0.90, 0.12, 0.12),
               "cip": (0.82, 0.16, 0.82), "dosing": (0.55, 0.57, 0.62)}
PIPING = re.compile(r"^(PIPE|ELBOW|EQUAL TEE|TEE|REDUCER|ENDCAP|VICTAULIC|GP |GP_|HOSE|MTA|NIPPLE|FLANGE|SOCKET|COUPLING|UNION|BEND)", re.I)
LINE_WORDS = re.compile(r"HEADER|LINE|PIPE|DELIVERY|INLET|OUTLET|BRANCH|STUB|->|COLLECTOR|JOIN|RISER|HOSE", re.I)
INSTR = re.compile(r"BFV|NRV|\bBV\b|GLV|VALVE|PI-PT|PI/PT|EMFM|PH SENSOR|\bpH\b|IDU|INLINE|STATIC|GAUGE|FLOW ?METER|ROTAMETER", re.I)
FRAME = re.compile(r"FRAME|CROSS|SADDLE|UPRIGHT|RAIL|^SQT_|^RT_|^\d+x\d+x\d+", re.I)
FEED_SEQ = ["RO FEED INLET", "RO FEED PUMP SUCTION", "RO FEED PUMP DISCHARGE", "RO FEED PUMP DELIVERY", "FEED LINE TO CARTRIDGE",
            "CARTRIDGE FILTER OUTLET", "REDUCER", "HPP SUCTION", "HPP DISCHARGE HEADER", "HPP DISCHARGE NRV", "HPP DISCHARGE RISER",
            "HPP DISCHARGE ->"]
CHAPTERS = {"frame": "Skid frame", "vessel": "Pressure vessels", "equipment": "Pumps, cartridge filter, tanks",
            "piping": "Piping", "instrument": "Valves and instruments", "fill": "Water in: feed pump > filter > HPP",
            "vessels": "Inside the pressure vessels", "permeate": "Permeate out", "orbit": "Finished skid"}
FOV = 0.6                      # perspective view angle (radians)
P_PIPE, P_VESSEL = 0.25, 0.5   # dot-stream pattern period in pipes / vessels (m)
DOT_BUDGET = 2600              # total water dots: drawing time per frame grows with them (1806 dots ~ 2 s/frame)
PREVIEW_STEP, PREVIEW_W = 2, 960   # JPEGs for the Design Studio player: every 2nd frame at 960 px (each one is a 2nd render)
BIG_SKID_PIPING = 350          # above this many piping parts, glass pipes cost seconds a frame (594 on WTT-0825: ~4 s):
                               # pipes then take solid service colours in flow order and the dots stay in the vessels


# ------------------------------------------------------------------ classification (tags from bom.json)
def group_of(tag, fn):
    t = tag.upper()
    if FRAME.search(tag) or FRAME.search(fn):
        return "frame"
    if t.startswith("PV ") or "PROTEC_PV" in fn.upper() or fn.upper().startswith("PV_"):
        return "vessel"
    if PIPING.search(fn) or PIPING.search(tag) or (LINE_WORDS.search(t) and not INSTR.search(t)):
        return "piping"
    if INSTR.search(t) or INSTR.search(fn):
        return "instrument"
    return "equipment"


def service_of(tag, last):
    t = tag.upper()
    if "DOSING" in t:
        return "dosing"
    if "CIP" in t:
        return "cip"
    if "PERMEATE" in t or "HOSE COLLAR" in t or re.search(r"FT-5\d\d", t):
        return "permeate"
    if "REJECT" in t or "BRINE" in t or re.search(rf"\bS{last} CONC", t):
        return "reject"
    return "feed"


def rank_of(tag, last):
    """position along the flow (the order the water reaches it)"""
    t = tag.upper()
    svc = service_of(tag, last)
    m = re.search(r"\bS(\d)\b", t)
    n = int(m.group(1)) if m else 0
    if svc == "dosing":
        k = re.search(r"DOSING\D*(\d+)", t)
        return 900 + (int(k.group(1)) if k else 0)
    if svc == "cip":
        return 950
    if svc == "permeate":
        if "COMMON" in t or "COLLECTOR" in t:
            return 795
        return 700 + 10 * n + (3 if "JOIN" in t else 5 if "FT-5" in t else 0)
    if svc == "reject":
        return 600 + (10 if "REJECT" in t else 0)
    for i, key in enumerate(FEED_SEQ):
        if t.startswith(key) or key in t:
            return 10 + i
    b = re.search(r"BOOSTER S(\d)", t)
    if b:
        return 80 + 20 * int(b.group(1)) + (5 if "->" in t else 2 if "DISCHARGE" in t else 0)
    if n:
        return 100 + 20 * n + (5 if "CONC" in t else 0) + (3 if "TO BOOSTER" in t else 0)
    return 50


def line_key(tag):
    t = re.sub(r"\s+DN\d+(\s*x\s*\d+)?", "", tag.upper())
    return re.sub(r"\s+(PIPE|ELBOW|TEE|REDUCER|FLANGE|END|START|ENDCAP)$", "", t).strip()


def _tags(asm_path, occs, say):
    """occurrence -> tag + placement index from bom.json (same file, nearest origin)"""
    placed = []
    try:
        with open(os.path.join(os.path.dirname(asm_path), "bom.json"), encoding="utf-8") as f:
            placed = [dict(p, pidx=i) for i, p in enumerate(json.load(f).get("placed", []))
                      if re.search(r"\.(par|asm)$", p.get("file", ""), re.I)]
    except Exception:
        say("no bom.json next to the assembly: parts are grouped by file name only")
    by_file = {}
    for p in placed:
        by_file.setdefault(p["file"].upper(), []).append(p)
    used = set()
    for o in occs:
        fn = os.path.basename(o["file"])
        cands = [p for p in by_file.get(fn.upper(), []) if id(p) not in used]
        best = None
        if cands:
            best = min(cands, key=lambda p: (p["x"] - o["xyz"][0]) ** 2 + (p["y"] - o["xyz"][1]) ** 2 + (p["z"] - o["xyz"][2]) ** 2)
            used.add(id(best))
        o["tag"] = best["tag"] if best else os.path.splitext(fn)[0]
        o["pidx"] = best["pidx"] if best else 10 ** 6
        o["tagged"] = best is not None
    return occs


# ------------------------------------------------------------------ geometry helpers
def _box(o):
    try:
        lo, hi = se.dyn(o).GetRangeBox()
        return tuple(lo), tuple(hi)
    except Exception:
        return None


def _union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (tuple(min(b[0][i] for b in boxes) for i in range(3)), tuple(max(b[1][i] for b in boxes) for i in range(3)))


def _centre(box):
    return tuple((box[0][i] + box[1][i]) / 2 for i in range(3))


def _axis_seg(box):
    """straight run inside a range box: end points of the centre line, length, outside diameter"""
    lo, hi = box
    ext = [hi[i] - lo[i] for i in range(3)]
    ax = ext.index(max(ext))
    c = list(_centre(box))
    p0, p1 = list(c), list(c)
    p0[ax], p1[ax] = lo[ax], hi[ax]
    return tuple(p0), tuple(p1), ext[ax], sorted(ext)[1], ax


def _d(a, b):
    return math.dist(a, b)


def _paths(pipes):
    """straight pipes -> one polyline per line (placement order, each run oriented to meet the next)"""
    lines = {}
    for p in pipes:
        lines.setdefault(p["line"], []).append(p)
    out = []
    for key, segs in lines.items():
        segs.sort(key=lambda s: s["pidx"])
        pts, runs = [], []
        for i, s in enumerate(segs):
            a, b = s["p0"], s["p1"]
            if i + 1 < len(segs):
                nx = segs[i + 1]
                if min(_d(a, nx["p0"]), _d(a, nx["p1"])) < min(_d(b, nx["p0"]), _d(b, nx["p1"])):
                    a, b = b, a
            elif pts and _d(b, pts[-1]) < _d(a, pts[-1]):
                a, b = b, a
            pts += [a, b]
            runs.append((a, b, s["od"]))
        if sum(_d(a, b) for a, b, _ in runs) < 0.2:
            continue
        out.append(dict(key=key, runs=runs, svc=segs[0]["svc"], rank=min(s["rank"] for s in segs), occs=[s["occ"] for s in segs]))
    return sorted(out, key=lambda p: p["rank"])


def _axis_rot(a, b):
    """rotation (about X, Y, Z) taking a +X-axis stream onto the a -> b direction, and that unit vector"""
    d = [b[i] - a[i] for i in range(3)]
    ax = max(range(3), key=lambda i: abs(d[i]))
    sg = 1 if d[ax] > 0 else -1
    rot = {(0, 1): (0, 0, 0), (0, -1): (0, 0, math.pi), (1, 1): (0, 0, math.pi / 2), (1, -1): (0, 0, -math.pi / 2),
           (2, 1): (0, -math.pi / 2, 0), (2, -1): (0, math.pi / 2, 0)}[(ax, sg)]
    unit = [0.0, 0.0, 0.0]
    unit[ax] = float(sg)
    return rot, tuple(unit)


def _cloud_file(app, folder, svc, length, r0, r1, dot, period, per_period):
    """dot-stream sub-assembly along +X: the same random handful of dots repeated every `period` (so a shift by
    any amount modulo the period looks like continuous flow), dots between radius r0 and r1, coloured inside it.
    Cached by its parameters in <ANIMATION>/flow."""
    q = lambda x: int(round(x * 1000))                # noqa: E731
    path = os.path.join(folder, f"CLOUD_{svc}_{q(length)}_{q(r0)}_{q(r1)}_{q(dot)}_{q(period)}_{per_period}.asm")
    n = max(1, int(round(length / period)))
    if os.path.exists(path):
        return path, n * per_period, False
    os.makedirs(folder, exist_ok=True)
    dot_part = se.make_cylinder(os.path.join(folder, f"DOT_{q(dot)}.par"), dot, dot, description="ANIMATION WATER DOT")
    sub = app.Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])
    try:
        st = _style(sub, f"WTT-DOT-{svc.upper()}", SERVICE_RGB[svc])
        rnd = random.Random(f"{svc}-{q(r1)}-{q(dot)}")
        pat = [(rnd.uniform(0, period), math.sqrt(rnd.uniform(r0 * r0, r1 * r1)), rnd.uniform(0, 2 * math.pi)) for _ in range(per_period)]
        for k in range(n):
            for dx, r, a in pat:
                o = sub.Occurrences.AddWithTransform(dot_part, k * period + dx, r * math.cos(a) - dot / 2, r * math.sin(a), 0, 0, 0)
                try:
                    o.Style = st
                except Exception:
                    pass
        se.save_as_retry(sub, path)
    finally:
        sub.Close(False)
    return path, n * per_period, True


def _prepare_flow(app, out_dir, paths, vessels, feed_end, fps, say, pipe_dots=True):
    """water streams: one dot cloud per straight pipe run (longer than two periods, unless pipe_dots is off) and
    two per vessel - green feed / concentrate in the annulus, blue permeate in the centre tube.  Only files here;
    placed later."""
    folder = os.path.join(out_dir, "flow")
    plan = []                                         # (spec, cloud args) - densities settled before any file is made
    for p in (paths if pipe_dots else []):
        for a, b, od in p["runs"]:
            n = int((_d(a, b) - P_PIPE) / P_PIPE)
            if n < 1:
                continue
            rot, unit = _axis_rot(a, b)
            dot = min(0.032, max(0.012, 0.30 * od))
            plan.append((dict(kind="pipe", path=p, a=a, unit=unit, rot=rot, period=P_PIPE, speed=0.9 / fps),
                         [p["svc"], n * P_PIPE, 0.0, 0.2 * od, dot, P_PIPE, 4], n, 1))
    for o in vessels:
        if not o["box"]:
            continue
        p0, p1, L, _od, _ax = _axis_seg(o["box"])
        if _d(p1, feed_end) < _d(p0, feed_end):
            p0, p1 = p1, p0                           # water enters at the feed end of the rack
        rot, unit = _axis_rot(p0, p1)
        a = tuple(p0[i] + unit[i] * 0.15 for i in range(3))
        n = int((L - 0.3 - P_VESSEL) / P_VESSEL)
        if n < 1:
            continue
        rin = min(o["box"][1][i] - o["box"][0][i] for i in range(3)) / 2 * 0.78
        m = re.match(r"PV S(\d)", o["tag"])
        stage = int(m.group(1)) if m else 1
        for svc, r0, r1, dot, per, v_, least in (("feed", 0.38, 0.92, 0.024, 14, 0.40, 5), ("permeate", 0.0, 0.12, 0.016, 5, 0.60, 2)):
            plan.append((dict(kind="vessel", stage=stage, a=a, unit=unit, rot=rot, period=P_VESSEL, speed=v_ / fps),
                         [svc, n * P_VESSEL, r0 * rin, r1 * rin, dot, P_VESSEL, per], n, least))
    # big skids: every dot costs drawing time (glass + thousands of dots took ~6 s a frame on an 18-vessel skid),
    # so thin the streams to DOT_BUDGET, vessels first (they are what the clip is about)
    full = {k: sum(args[6] * n for sp, args, n, _ in plan if sp["kind"] == k) for k in ("vessel", "pipe")}
    fv = min(1.0, 0.6 * DOT_BUDGET / full["vessel"]) if full["vessel"] else 1.0
    fp = min(1.0, max(0.0, DOT_BUDGET - full["vessel"] * fv) / full["pipe"]) if full["pipe"] else 1.0
    specs, new = [], 0
    for sp, args, n, least in plan:
        f_ = fv if sp["kind"] == "vessel" else fp
        args[6] = max(least, int(round(args[6] * f_)))
        f, dots, made = _cloud_file(app, folder, *args)
        new += made
        specs.append(dict(sp, file=f, dots=dots))
    say(f"water dots: {len(specs)} streams, {sum(s['dots'] for s in specs)} dots ({new} new stream files)"
        + (" - thinned for this size of skid" if fv < 1 or fp < 1 else ""))
    return specs


# ------------------------------------------------------------------ styles, camera, document state
def _style(doc, name, rgb, opacity=None):
    import win32com.client
    fs = doc.FaceStyles
    for i in range(1, fs.Count + 1):
        try:
            if win32com.client.dynamic.Dispatch(fs.Item(i)._oleobj_).StyleName == name:
                return name
        except Exception:
            pass
    st = win32com.client.dynamic.Dispatch(fs.Add(name, "")._oleobj_)
    st.DiffuseRed, st.DiffuseGreen, st.DiffuseBlue = rgb
    st.AmbientRed, st.AmbientGreen, st.AmbientBlue = [c * 0.55 for c in rgb]
    if opacity is not None:
        st.Opacity = opacity
    return name


def _look(v, eye, tgt, scale_or_angle, persp=False):
    """camera at eye looking at tgt, Z up (up vector made perpendicular to the view direction)"""
    d = [t - e for t, e in zip(tgt, eye)]
    n = math.sqrt(sum(c * c for c in d)) or 1.0
    d = [c / n for c in d]
    up = [0.0 - d[2] * d[0], 0.0 - d[2] * d[1], 1.0 - d[2] * d[2]]
    m = math.sqrt(sum(c * c for c in up)) or 1.0
    v.SetCamera(*eye, *tgt, *(c / m for c in up), persp, scale_or_angle)


def _ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class Cam:
    """camera as (target x, y, z, distance, yaw, pitch); yaw 0 = looking from -Y, pitch = elevation"""

    def __init__(self, v):
        self.v = v
        self.st = None

    def put(self, st):
        tx, ty, tz, d, yaw, pitch = st
        eye = (tx + d * math.cos(pitch) * math.sin(yaw), ty - d * math.cos(pitch) * math.cos(yaw), tz + d * math.sin(pitch))
        _look(self.v, eye, (tx, ty, tz), FOV, persp=True)
        self.st = st

    @staticmethod
    def mix(a, b, t):
        t = _ease(t)
        return tuple(a[i] + (b[i] - a[i]) * t for i in range(6))


def _snapshot(app, doc):
    """visibility / style / triads of every occurrence, the assembly's own triads and planes, camera"""
    occs = []
    col = doc.Occurrences
    for i in range(1, col.Count + 1):
        o = col.Item(i)
        rec = dict(occ=o)
        for a in ("Visible", "Style", "CoordinateSystemsVisible"):
            try:
                rec[a] = getattr(o, a)
            except Exception:
                pass
        for m in ("GetStyleNone", "GetStyleUsePartStyle"):
            try:
                rec[m] = bool(getattr(o, m)())
            except Exception:
                pass
        occs.append(rec)
    own = []
    for coll in ("CoordinateSystems", "RefPlanes"):
        try:
            c_ = getattr(doc, coll)
            own += [(c_.Item(i), c_.Item(i).Visible) for i in range(1, c_.Count + 1)]
        except Exception:
            pass
    try:
        cam = tuple(app.ActiveWindow.View.GetCamera())
    except Exception:
        cam = None
    return dict(occs=occs, own=own, cam=cam, added=[])


class _Quiet:
    """screen updates off and recompute delayed for a block of per-part COM calls: on a 778-part skid the set-up
    (snapshot, triads, hiding every part) took ~18 min with Solid Edge redrawing after each one"""

    def __init__(self, app):
        self.app = app

    def __enter__(self):
        _updates(self.app, False)
        return self

    def __exit__(self, *exc):
        _updates(self.app, True)
        return False


def _updates(app, on):
    """Solid Edge drawing on or off (ScreenUpdating only).  Never touch DelayCompute: through the generated wrapper
    it silently did nothing, and the first time it really took effect (late-bound) Solid Edge crashed during the
    next PutTransform / redraw (29-10-2026) - the speed-up comes from ScreenUpdating alone."""
    try:
        app.ScreenUpdating = bool(on)
    except Exception:
        pass


def _drop_styles(doc):
    """delete the face styles added for the animation (one by one: Solid Edge refuses some while still referenced)"""
    import win32com.client
    try:
        fs = doc.FaceStyles
        for i in range(fs.Count, 0, -1):
            try:
                st = win32com.client.dynamic.Dispatch(fs.Item(i)._oleobj_)
                if str(st.StyleName).startswith(("WTT-FLOW-", "WTT-GLASS-")):
                    st.Delete()
            except Exception:
                pass
    except Exception:
        pass


def _cleanup_leftovers(app, doc, say):
    """an earlier run that was killed half way (e.g. the server restarted) leaves its dot / bead occurrences,
    glass styles and an open movie recorder in the document: remove them before snapshotting"""
    try:
        v = app.ActiveWindow.View
        for m in ("EndMovieRecording", "DestroyMovieRecorder"):
            try:
                getattr(v, m)()
            except Exception:
                pass
    except Exception:
        pass
    col = doc.Occurrences
    gone = fixed = 0
    for i in range(col.Count, 0, -1):
        o = col.Item(i)
        try:
            if "\\ANIMATION\\" in str(o.OccurrenceFileName).upper():
                o.Delete()
                gone += 1
            elif str(o.Style).startswith(("WTT-FLOW-", "WTT-GLASS-")):
                o.PutStyleNone()
                fixed += 1
        except Exception:
            pass
    if gone or fixed:
        say(f"removed what an interrupted earlier animation left in the assembly ({gone} dot parts, {fixed} styles)")
    _drop_styles(doc)


def _restore(app, doc, saved):
    try:
        doc.Activate()
    except Exception:
        pass
    with _Quiet(app):
        for o in saved.get("added", []):              # water dot streams
            try:
                o.Delete()
            except Exception:
                pass
        for rec in saved["occs"]:
            o = rec["occ"]
            try:
                if rec.get("Style"):
                    o.Style = rec["Style"]
                elif rec.get("GetStyleUsePartStyle"):
                    o.PutStyleUsePartStyle()
                else:
                    o.PutStyleNone()
            except Exception:
                pass
            for a in ("Visible", "CoordinateSystemsVisible"):
                if a in rec:
                    try:
                        setattr(o, a, rec[a])
                    except Exception:
                        pass
        for item, vis in saved["own"]:
            try:
                item.Visible = vis
            except Exception:
                pass
        _drop_styles(doc)
    # always hand Solid Edge back drawing: a run killed half way once left ScreenUpdating off, and copying the
    # "before" value would keep it off for the user
    _updates(app, True)
    try:
        if saved["cam"]:
            app.ActiveWindow.View.SetCamera(*saved["cam"])
        app.ActiveWindow.View.Update()
    except Exception:
        pass


def _batches(items, n_frames):
    """split items into about n_frames groups (at least one item each)"""
    if not items:
        return []
    k = max(1, math.ceil(len(items) / max(1, n_frames)))
    return [items[i:i + k] for i in range(0, len(items), k)]


# ------------------------------------------------------------------ main
def animate(asm, out_dir=None, log=print, fps=15, size=(1280, 720)):
    say = log or (lambda m: None)
    app = se.connect()
    asm = os.path.abspath(asm)
    doc = se.find_open(asm)
    if doc is None:
        say(f"opening {os.path.basename(asm)} in Solid Edge")
        doc = app.Documents.Open(asm)
    doc.Activate()
    with _Quiet(app):
        _cleanup_leftovers(app, doc, say)
        saved = _snapshot(app, doc)
    try:
        return _animate_doc(app, doc, asm, out_dir, say, fps, size, saved)
    finally:
        _restore(app, doc, saved)                     # the document is never closed or saved: put everything back


def _animate_doc(app, doc, asm, out_dir, say, fps, size, saved):
    out_dir = out_dir or os.path.join(os.path.dirname(asm), "ANIMATION")
    frames_dir = os.path.join(out_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    for f in os.listdir(frames_dir):
        if f.lower().endswith((".jpg", ".png")):
            os.remove(os.path.join(frames_dir, f))
    name = os.path.splitext(os.path.basename(asm))[0]
    wmv = os.path.join(out_dir, f"{name}_animation.wmv")
    if os.path.exists(wmv):
        try:
            os.remove(wmv)
        except OSError:                               # open in a player: keep it, write a new one
            wmv = os.path.join(out_dir, f"{name}_animation_{time.strftime('%H%M%S')}.wmv")

    # ---- parts, tags, groups, geometry -----------------------------------------------------------
    occs = []
    col = doc.Occurrences
    for i in range(1, col.Count + 1):
        o = col.Item(i)
        try:
            t = o.GetTransform()
            xyz = (t[0], t[1], t[2])
        except Exception:
            xyz = (0.0, 0.0, 0.0)
        occs.append(dict(occ=o, file=str(o.OccurrenceFileName), xyz=xyz))
    occs = _tags(asm, occs, say)
    stages = sorted({int(m.group(1)) for o in occs for m in [re.match(r"PV S(\d)", o["tag"])] if m}) or [1]
    last = stages[-1]
    for o in occs:
        fn = os.path.basename(o["file"])
        o["group"] = group_of(o["tag"], fn)
        o["svc"] = service_of(o["tag"], last)
        o["rank"] = rank_of(o["tag"], last)
        o["line"] = line_key(o["tag"])
        o["box"] = _box(o["occ"])
    tagged = [o for o in occs if o["group"] == "piping" and o["tagged"]]
    for o in occs:                                # fittings without a placement entry: line of the nearest tagged pipe
        if o["group"] == "piping" and not o["tagged"] and tagged:
            near = min(tagged, key=lambda p: sum((a - b) ** 2 for a, b in zip(p["xyz"], o["xyz"])))
            o["svc"], o["rank"], o["line"], o["pidx"] = near["svc"], near["rank"], near["line"], near["pidx"] + 0.5
    groups = {g: [o for o in occs if o["group"] == g] for g in ("frame", "vessel", "equipment", "piping", "instrument")}
    groups["frame"].sort(key=lambda o: (round(o["xyz"][2], 2), o["xyz"][0]))
    groups["vessel"].sort(key=lambda o: o["tag"])
    groups["equipment"].sort(key=lambda o: o["xyz"][0])
    groups["piping"].sort(key=lambda o: (o["rank"], o["pidx"]))
    groups["instrument"].sort(key=lambda o: rank_of(o["tag"], last))
    say(f"{len(occs)} parts: " + ", ".join(f"{len(v)} {k}" for k, v in groups.items()) + f"; {len(stages)} stage(s)")

    pipes = []
    for o in groups["piping"]:
        if o["box"] and os.path.basename(o["file"]).upper().startswith("PIPE") and o["svc"] in ("feed", "permeate", "reject"):
            p0, p1, L, od, _ = _axis_seg(o["box"])
            if L > 0.05:
                pipes.append(dict(occ=o["occ"], line=o["line"], pidx=o["pidx"], p0=p0, p1=p1, L=L, od=od, svc=o["svc"], rank=o["rank"]))
    paths = _paths(pipes)

    # ---- camera keyframes from the model ---------------------------------------------------------
    model = (tuple(doc.Range()[0:3]), tuple(doc.Range()[3:6]))
    diag = _d(*model)
    mc = _centre(model)
    dims = [model[1][i] - model[0][i] for i in range(3)]

    def fit_d(yaw, pitch, margin=1.05):
        """distance that frames the model box from this direction in a 16:9 view (a 25 m skid filled a third of
        the frame when one distance had to fit every angle); a quarter of the depth keeps the near end in view"""
        sy, cy_ = abs(math.sin(yaw)), abs(math.cos(yaw))
        w = dims[0] * cy_ + dims[1] * sy                        # extent across the view
        depth = dims[0] * sy + dims[1] * cy_                    # extent along the view (ground plane)
        h = dims[2] * math.cos(pitch) + depth * math.sin(pitch)
        tv = math.tan(FOV / 2)
        return max(w / 2 / (tv * 16 / 9), h / 2 / tv) * margin + 0.25 * depth * math.cos(pitch)

    wide_d = fit_d(math.radians(36), math.radians(26))
    close_d = min(6.0, max(2.2, 0.24 * diag))
    hpp = _union([o["box"] for o in groups["equipment"] if o["tag"].upper().startswith("HPP")]) or \
        _union([o["box"] for o in groups["equipment"]]) or model
    vbox = _union([o["box"] for o in groups["vessel"]]) or model
    vax = [vbox[1][i] - vbox[0][i] for i in range(3)].index(max(vbox[1][i] - vbox[0][i] for i in range(3)))
    fh = _union([o["box"] for o in groups["piping"] if o["line"] == "S1 FEED HEADER"])
    vends = [list(_centre(vbox)), list(_centre(vbox))]
    vends[0][vax], vends[1][vax] = vbox[0][vax], vbox[1][vax]
    if fh and _d(_centre(fh), vends[1]) < _d(_centre(fh), vends[0]):
        vends.reverse()                               # feed end of the rack first
    pbox = _union([o["box"] for o in groups["piping"] if o["svc"] == "permeate"]) or vbox
    K = dict(
        b0=(*mc, fit_d(math.radians(-15), math.radians(32), 1.2), math.radians(-15), math.radians(32)),
        b1=(*mc, fit_d(math.radians(55), math.radians(25)), math.radians(55), math.radians(25)),
        wide=(*mc, wide_d, math.radians(36), math.radians(26)),
        pump=(*_centre(hpp), close_d, math.radians(48), math.radians(22)),
        vfeed=(*vends[0], close_d * 0.8, math.radians(18), math.radians(17)),     # close along the rack: dots inside
        vconc=(*vends[1], close_d * 0.8, math.radians(30), math.radians(19)),
        perm=(*_centre(pbox), close_d * 1.05, math.radians(62), math.radians(28)),
    )

    # ---- water dot streams: files only (making them opens helper documents, so before the view set-up) ----------
    pipe_dots = len(groups["piping"]) <= BIG_SKID_PIPING
    if not pipe_dots:
        say(f"big skid ({len(groups['piping'])} piping parts): pipes in solid service colours, water dots in the vessels")
    specs = _prepare_flow(app, out_dir, paths, groups["vessel"], vends[0], fps, say, pipe_dots)
    doc.Activate()

    # ---- view set-up -----------------------------------------------------------------------------
    v = app.ActiveWindow.View
    with _Quiet(app):
        for o in occs:
            try:
                o["occ"].CoordinateSystemsVisible = False
            except Exception:
                pass
        for item, _vis in saved["own"]:               # the assembly's own triad / planes
            try:
                item.Visible = False
            except Exception:
                pass
    cam = Cam(v)
    cam.put(K["b0"])
    if pipe_dots:
        glass = {s: _style(doc, f"WTT-GLASS-{s.upper()}", tuple(0.45 + 0.55 * c for c in rgb), 0.38) for s, rgb in SERVICE_RGB.items()}
    else:                                             # big skid: opaque service colours on the pipes (cheap to draw)
        glass = {s: _style(doc, f"WTT-FLOW-{s.upper()}", rgb) for s, rgb in SERVICE_RGB.items()}
    glass_vessel = _style(doc, "WTT-GLASS-VESSEL", (0.82, 0.90, 0.97), 0.22)

    # ---- recorder ---------------------------------------------------------------------------------
    W, H = size
    rec = False
    try:
        v.CreateMovieRecorder(1)                      # 1 = Windows Media
        v.MovieCodec = "Windows Media Video 9"
        v.SetCustomMovieResolution(W, H)
        v.MovieFrameRate = fps
        try:
            v.MovieBitRate = 8_000_000
        except Exception:
            pass
        v.BeginMovieRecording(wmv)
        rec = True
    except Exception as ex:
        say(f"movie recorder not available ({str(ex)[:60]}): frames only")
    state = dict(n=0)
    chapters = []
    streams = []                                      # placed dot streams (specs + occ, s, on)

    def move_streams():
        """shift every running stream along its pipe / vessel by its speed, modulo the pattern period"""
        live = [s for s in streams if s["on"]]
        if not live:
            return
        _updates(app, False)
        for s in live:
            s["s"] = (s["s"] + s["speed"]) % s["period"]
            try:
                s["occ"].PutTransform(*(s["a"][i] + s["unit"][i] * s["s"] for i in range(3)), *s["rot"])
            except Exception:
                pass
        _updates(app, True)

    def start(items):
        for s in items:
            if not s["on"]:
                s["on"] = True
                try:
                    s["occ"].Visible = True
                except Exception:
                    pass

    def frame(cam_state=None):
        move_streams()
        if cam_state is not None:
            cam.put(cam_state)
        v.Update()
        state["n"] += 1
        if rec:
            v.AddFrameToMovie(True)
        if state["n"] % PREVIEW_STEP == 1 or PREVIEW_STEP == 1:   # browser-player frames: every 2nd, smaller
            state["p"] = state.get("p", 0) + 1
            v.SaveAsImage(os.path.join(frames_dir, f"f{state['p']:04d}.jpg"), PREVIEW_W, PREVIEW_W * H // W)

    def chapter(key):
        chapters.append(dict(frame=state.get("p", 0) + 1, label=CHAPTERS[key]))   # in player frames
        say(CHAPTERS[key])

    def fly(a, b, seconds, during=None):
        n = max(1, int(fps * seconds))
        for i in range(n):
            if during:
                during(i, n)
            frame(Cam.mix(a, b, (i + 1) / n))

    try:
        # ---- 1. build-up ------------------------------------------------------------------------
        with _Quiet(app):
            for o in occs:
                o["occ"].Visible = False
        plan = [(g, b) for g, nfr in (("frame", 14), ("vessel", 16), ("equipment", 14), ("piping", 48), ("instrument", 14))
                for b in _batches(groups[g], nfr) + [None] * (3 if groups[g] else 0)]
        total = len(plan) + int(fps * 0.6)
        k = 0
        for _ in range(int(fps * 0.6)):
            k += 1
            frame(Cam.mix(K["b0"], K["b1"], k / total))
        seen = set()
        for g, b in plan:
            if g not in seen:
                seen.add(g)
                chapter(g)
            for o in b or []:
                o["occ"].Visible = True
            k += 1
            frame(Cam.mix(K["b0"], K["b1"], k / total))
        with _Quiet(app):
            for o in occs:
                o["occ"].Visible = True
        fly(K["b1"], K["wide"], 1.0)

        # ---- 2. water: glass vessels + pipes, dot streams -------------------------------------------
        say("placing the water dot streams")
        with _Quiet(app):
            for sp in specs:
                occ = doc.Occurrences.AddWithTransform(sp["file"], *sp["a"], *sp["rot"])
                saved["added"].append(occ)
                for a, val in (("Visible", False), ("CoordinateSystemsVisible", False)):
                    try:
                        setattr(occ, a, val)
                    except Exception:
                        pass
                sp.update(occ=occ, s=random.uniform(0, sp["period"]), on=False)
                streams.append(sp)
            for o in groups["vessel"]:
                try:
                    o["occ"].Style = glass_vessel
                except Exception:
                    pass
        for p in paths:
            p["streams"] = [s for s in streams if s.get("path") is p]
        vessel_streams = [s for s in streams if s["kind"] == "vessel"]

        def run_line(p):
            if p.get("on"):
                return
            p["on"] = True
            for o in p["occs"]:
                try:
                    o.Style = glass[p["svc"]]
                except Exception:
                    pass
            start(p["streams"])

        # front: lines switch to glass and start flowing in flow order while the camera flies to the pump bay
        chapter("fill")
        feed_side = [p for p in paths if p["svc"] == "feed"]

        def front(i, n):
            for p in feed_side[:int(math.ceil((i + 1) / n * len(feed_side)))]:
                run_line(p)
        fly(K["wide"], K["pump"], 4.5, front)
        fly(K["pump"], K["pump"][:5] + (K["pump"][5] + 0.05,), 1.0)

        # vessels fill stage by stage, then the reject + permeate lines run
        chapter("vessels")

        def into_vessels(i, n):
            share = (i + 1) / n
            start([s for s in vessel_streams if share >= (s["stage"] - 1) / max(1, last)])
            if share > 0.5:
                for p in paths:
                    run_line(p)
        fly(K["pump"], K["vfeed"], 2.5, into_vessels)
        fly(K["vfeed"], K["vconc"], 5.0)
        chapter("permeate")
        fly(K["vconc"], K["perm"], 3.0)
        fly(K["perm"], K["perm"][:4] + (K["perm"][4] + 0.15, K["perm"][5]), 1.2)

        # pull back and turn once round the running skid
        chapter("orbit")
        w = K["wide"]
        fly(K["perm"], w, 2.5)
        n = max(1, int(fps * 5.0))                   # one turn, the distance refitted at every angle
        for i in range(n):
            yaw = w[4] + 2 * math.pi * (i + 1) / n
            frame(w[:3] + (fit_d(yaw, w[5]), yaw, w[5]))
    finally:
        if rec:
            try:
                v.EndMovieRecording()
            except Exception:
                pass
            try:
                v.DestroyMovieRecorder()
            except Exception:
                pass

    # fps / frames describe the browser player's JPEG sequence; the WMV has every frame at full size
    meta = dict(name=name, assembly=asm, fps=fps / PREVIEW_STEP, frames=state.get("p", 0), video_frames=state["n"],
                video_fps=fps, size=[W, H], chapters=chapters,
                wmv=wmv if rec and os.path.exists(wmv) else None, frames_dir=frames_dir,
                legend=[dict(service=k, rgb=[round(c * 255) for c in v_]) for k, v_ in SERVICE_RGB.items() if k in ("feed", "permeate", "reject")],
                parts={k: len(v_) for k, v_ in groups.items()}, streams=len(streams), dots=sum(s["dots"] for s in streams))
    with open(os.path.join(out_dir, "animation.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    say(f"{state['n']} frames ({state['n'] / fps:.0f} s), {state.get('p', 0)} player frames"
        + (f", video {os.path.basename(wmv)}" if meta["wmv"] else ""))
    return meta


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("asm")
    ap.add_argument("--fps", type=int, default=15)
    ap.add_argument("--size", default="1280x720")
    a = ap.parse_args()
    w, h = (int(x) for x in a.size.lower().split("x"))
    r = animate(a.asm, fps=a.fps, size=(w, h))
    print(json.dumps({k: r[k] for k in ("frames", "wmv", "chapters", "parts", "streams", "dots")}, indent=1))


if __name__ == "__main__":
    main()
