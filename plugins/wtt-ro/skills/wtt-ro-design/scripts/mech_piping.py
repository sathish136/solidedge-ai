"""MECH-Design > Piping design: route input validation and dry-run plan (no CAD calls).

Follows the solid-edge-xpresroute skill: three stages 3D sketch -> piping route -> fittings by assembly mates,
with a dry-run plan before any Solid Edge change. This module covers input loading, normalisation, geometric
checks and the stage plan only; the CAD adapter for each stage is not wired yet (see CAPABILITIES).

Units at the input boundary are millimetres and degrees. Conversion to Solid Edge metres / radians happens once,
in the CAD adapter, not here.

Route input (one dict per route):
  route_id   stable id, e.g. "FEED-001" (reruns update this route instead of adding a new one)
  service    free text, e.g. "RO feed"
  dn         nominal size (kept separate from the physical OD)
  od, wall   actual pipe OD and wall, mm
  elbow_r    elbow centreline radius / take-out basis, mm (blocking for elbow stations when missing)
  points     ordered [x, y, z] in assembly coordinates, mm: start port, waypoints..., end port
"""
import json
import math
import os
import re
import time

# what is verified on this installation (from references/solidedge-api.md, Solid Edge 2026) vs still open
CAPABILITIES = [
    dict(stage=1, operation="Assembly 3D sketch with lines", member="asm.Sketches3D.Add(); sketch.Lines3D.Add(x1,y1,z1,x2,y2,z2)",
         status="verified", note="Used by the RO builder (frames / ROUTE sketches)."),
    dict(stage=1, operation="Connect sketch lines end to end", member="sketch.Sketch3DRelations.AddConnect(l1, 2, l2, 1)",
         status="verified", note="Tested 17-11-2026 (2 connects on a 3-line sketch)."),
    dict(stage=2, operation="Native XpresRoute path from a 3D sketch", member="Sketch3D.AddRoutePath",
         status="open", note="Member exists on Sketch3D in 2026; arguments not yet resolved."),
    dict(stage=1, operation="3D sketch dimensions", member="not resolved",
         status="open", note="Driving dimensions on Lines3D need the installed type library checked."),
    dict(stage=2, operation="Native XpresRoute bent tube", member="asm.LineSegments.Add + Occurrences.AddTube([segments], ...)",
         status="verified", note="Works (17-11-2026) with tube segments, not sketch lines. One continuous bent part - for tubing, not pipe + elbows."),
    dict(stage=2, operation="Library pipe part with length set", member="Occurrences.AddByFilename + PutMatrix, LL variable",
         status="verified", note="se_piping.Router; tested 17-11-2026 (DN25 SS316L, 3 pipes)."),
    dict(stage=2, operation="Elbow placement at corners", member="Occurrences.AddByFilename + PutMatrix",
         status="verified", note="Placement transform only - not a mate. Tested 17-11-2026 (2 elbows)."),
    dict(stage=3, operation="Pipe axial to its 3D sketch line, rotation locked", member="Relations3d.AddAxial(ref(cylinder), line, na); .FixedRotate = True",
         status="verified", note="Tested 17-11-2026 (DN50 route, solved, no movement)."),
    dict(stage=3, operation="Face mates pipe end <-> elbow ring", member="Relations3d.AddPlanar(ref(face), ref(face), na, [x,y,z], [x,y,z])",
         status="verified", note="Tested 17-11-2026; constraining points must be coordinate lists."),
    dict(stage=3, operation="Elbow ref planes aligned to assembly planes", member="AsmRefPlanes.AddParallelByDistance(base, d, side) + AddPlanar",
         status="verified", note="Library elbows have no cylinder faces; edge references fail (missing geometry)."),
    dict(stage=3, operation="Anti-flip guard", member="Status + occurrence matrix check after every relation",
         status="verified", note="Wrong flags solve 'upside down'; each relation must leave stage-2 poses unchanged."),
]

# Piping options: the user picks the PIPE (pipe_catalog key "MATERIAL|STANDARD|DN") and the elbow follows from it
# (same material / schedule / DN, radius SR or LR) - pipe_catalog.py scans the WTT library on the share.
def _pipe_option(key):
    try:
        import pipe_catalog
        return pipe_catalog.get(key) if key else None
    except Exception:
        return None

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,40}$")


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def parse_points(text):
    """'x y z' or 'x,y,z' per line -> list of [x, y, z]; returns (points, errors)."""
    pts, errs = [], []
    for n, line in enumerate((text or "").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p for p in re.split(r"[,\s;]+", line) if p]
        vals = [_num(p) for p in parts]
        if len(vals) != 3 or any(v is None for v in vals):
            errs.append(f"line {n}: need three numbers x y z, got '{line}'")
            continue
        pts.append(vals)
    return pts, errs


def _sub(a, b): return [a[i] - b[i] for i in range(3)]
def _dot(a, b): return sum(a[i] * b[i] for i in range(3))
def _len(a): return math.sqrt(_dot(a, a))


def plan_route(r):
    """Validate one route and return its stage plan. Never raises on bad input; problems are listed."""
    errors, warnings = [], []
    rid = str(r.get("route_id") or "").strip()
    if not _ID.match(rid):
        errors.append("route_id missing or invalid (letters, digits, - _ . ; max 41 chars)")
    od, wall, er = _num(r.get("od")), _num(r.get("wall")), _num(r.get("elbow_r"))
    spec = _pipe_option(r.get("pipe_key"))
    radius = (r.get("elbow_radius") or "SR").upper()
    elbow_file = None
    if spec:                                    # the chosen library pipe fills OD / wall / DN and picks the elbow
        od = od if od is not None else spec["od"]
        wall = wall if wall is not None else spec["wall"]
        r = dict(r, dn=f"DN{spec['dn']}")
        elbow_file = spec["elbows"].get(radius)
        if not elbow_file:
            errors.append(f"no {radius} elbow in the library for {spec['label']} (available: {', '.join(sorted(spec['elbows']))})")
    elif r.get("pipe_key"):
        errors.append(f"pipe '{r.get('pipe_key')}' not found in the library catalog")
    if od is None or od <= 0:
        errors.append("OD must be a positive number (mm)")
    if spec and wall is None:
        warnings.append("wall not listed for this library pipe - taken from the part itself")
    elif wall is None or wall <= 0:
        errors.append("wall must be a positive number (mm)")
    if od and wall and wall >= od / 2:
        errors.append("wall must be less than OD/2")
    if not str(r.get("dn") or "").strip():
        warnings.append("DN not given (nominal size is kept separate from OD)")

    pts = r.get("points")
    if isinstance(pts, str):
        pts, perr = parse_points(pts)
        errors += perr
    elif isinstance(pts, list):                 # [[x, y, z], ...] from the X/Y/Z table
        good = []
        for n, p in enumerate(pts, 1):
            vals = [_num(v) for v in (p if isinstance(p, (list, tuple)) else [])]
            if len(vals) != 3 or any(v is None for v in vals):
                errors.append(f"point {n}: X, Y and Z all need a number")
            else:
                good.append(vals)
        pts = good
    pts = pts or []
    if len(pts) < 2:
        errors.append("need at least a start and an end point")

    segs = []
    for i in range(len(pts) - 1):
        v = _sub(pts[i + 1], pts[i])
        L = _len(v)
        segs.append(dict(segment_id=f"{rid}-S{i + 1:02d}", start=pts[i], end=pts[i + 1], length=round(L, 2)))
        if L < 1e-6:
            errors.append(f"segment {i + 1}: zero length (duplicate point)")

    # elbow stations at interior points: deflection angle and setback R*tan(theta/2)
    fittings = []
    for i in range(1, len(pts) - 1):
        a, b = _sub(pts[i], pts[i - 1]), _sub(pts[i + 1], pts[i])
        la, lb = _len(a), _len(b)
        if la < 1e-6 or lb < 1e-6:
            continue
        c = max(-1.0, min(1.0, _dot(a, b) / (la * lb)))
        theta = math.degrees(math.acos(c))
        if theta < 0.5:
            warnings.append(f"point {i + 1}: straight-through (no elbow needed); remove the point or keep as a station")
            continue
        if theta > 179.0:
            errors.append(f"point {i + 1}: near-180 degree turn - route needs two elbows, add a waypoint")
            continue
        setback = er * math.tan(math.radians(theta) / 2) if er else None
        fittings.append(dict(station_id=f"{rid}-F{len(fittings) + 1:02d}", kind="elbow", at=pts[i],
                             angle=round(theta, 2), setback=round(setback, 2) if setback is not None else None))
        if abs(theta - 90) > 0.5 and abs(theta - 45) > 0.5:
            warnings.append(f"point {i + 1}: {theta:.1f} degree turn - not a standard 90/45 elbow")
    if fittings and er is None:
        if spec:
            warnings.append("elbow take-out not given: setbacks shown as '-'; in Solid Edge the real elbow part sets them")
        else:
            errors.append("elbow radius / take-out (elbow_r) is needed to reserve elbow space")

    # provisional pipe lengths = segment length minus the setbacks at both ends
    sb = {tuple(f["at"]): (f["setback"] or 0) for f in fittings}
    for s in segs:
        cut = s["length"] - sb.get(tuple(s["start"]), 0) - sb.get(tuple(s["end"]), 0)
        s["pipe_provisional"] = round(cut, 2)
        if er and cut < 0:
            errors.append(f"{s['segment_id']}: too short for the elbows at its ends ({s['length']} mm, needs "
                          f"{s['length'] - cut:.1f} mm)")

    items, corner_elbows = _plan_items(r, spec, radius, pts, segs, errors, warnings)

    return dict(route_id=rid, service=r.get("service") or "", dn=r.get("dn") or "",
                end="open" if str(r.get("end") or "").lower() == "open" else "fixed",
                pipe_key=r.get("pipe_key") or "", elbow_radius=radius,
                pipe_file=spec["pipe"] if spec else None, elbow_file=elbow_file,
                native_pipe_file=(spec.get("native_pipe") or spec["pipe"]) if spec else None,
                pipe_label=spec["label"] if spec else "",
                od=od, wall=wall, elbow_r=er,
                points=pts, segments=segs, fittings=fittings, items=items, corner_elbows=corner_elbows,
                total_centreline=round(sum(s["length"] for s in segs), 2),
                errors=errors, warnings=warnings, ok=not errors)


def _plan_items(r, spec, radius, pts, segs, errors, warnings):
    """Inline items (design points 4 + 5): resolve each from the library, carry pipe size changes from reducers into
    the following segments and corners. Item 'at' = distance (mm) from the segment START point to the item's inlet
    (upstream pipe connection). Returns (items, corner_elbows) and fills segs[i] with dn / pipe_key / pipe_file."""
    raw = r.get("items") or []
    if not spec:
        for s in segs:
            s.update(dn=None, pipe_key=None, pipe_file=None)
        if raw:
            errors.append("inline items need a library pipe selection")
        return [], []
    try:
        import inline_catalog as ic
        import pipe_catalog as pc
        data = ic.load()
    except Exception as ex:
        errors.append(f"inline item catalog not available: {str(ex)[:80]}")
        return [], []
    by_seg = {}
    for n, it in enumerate(raw, 1):
        seg = int(_num(it.get("seg")) or 0)
        at = _num(it.get("at"))
        if seg < 1 or seg > len(segs):
            errors.append(f"item {n}: segment {it.get('seg')} does not exist (1..{len(segs)})")
            continue
        if at is None or at < 0 or at > segs[seg - 1]["length"]:
            errors.append(f"item {n}: distance {it.get('at')} mm is outside segment {seg} (0..{segs[seg - 1]['length']})")
            continue
        by_seg.setdefault(seg, []).append((at, n, it))
    cur = spec                                   # pipe option in force
    items, corner_elbows = [], []
    for i, s in enumerate(segs, start=1):
        s.update(dn=cur["dn"], pipe_key=cur["key"], pipe_file=cur["pipe"])
        d = _sub(s["end"], s["start"])
        L = _len(d) or 1.0
        prev_end = 0.0                           # distance of the previous fitting outlet along this segment (estimate)
        for at, n, it in sorted(by_seg.get(i, []), key=lambda x: x[0]):
            t = str(it.get("type") or "").upper()
            item = dict(it, type=t, dn=int(_num(it.get("dn")) or cur["dn"]))
            res = ic.resolve(item, cur, data)
            rec = dict(n=n, seg=i, at=at, type=t, dn=item["dn"], label=res.get("label"), install=res.get("install"),
                       file=res.get("file"), note=res.get("note"), error=res.get("error"), pipe_key=cur["key"])
            if res.get("error"):
                errors.append(f"item {n} ({t} DN{item['dn']}): {res['error']}")
            if t != "REDUCER" and item["dn"] != cur["dn"]:
                errors.append(f"item {n} ({t}) is DN{item['dn']} but the pipe there is DN{cur['dn']} - add a reducer before it")
            if t == "EMFM":
                vertical = abs(d[2]) / L > 0.9
                if vertical and d[2] < 0:
                    errors.append(f"item {n} (EMFM): vertical flow must be bottom-to-top (WTT rule) - segment {i} runs down")
                elif not vertical and abs(d[2]) / L > 0.1:
                    warnings.append(f"item {n} (EMFM): segment {i} is inclined - EMFM runs horizontal or vertical up")
                need = 5 * cur["dn"]
                if at - prev_end < need:
                    warnings.append(f"item {n} (EMFM): only {at - prev_end:.0f} mm straight before it on segment {i}, "
                                    f"5D = {need} mm (checked exactly in Solid Edge, elbow take-out included)")
                rec["needs"] = dict(up=5 * cur["dn"], down=2 * cur["dn"])
            if t == "REDUCER" and not res.get("error"):
                new = pc.get(f"{cur['material']}|{cur['standard']}|{res['to_dn']}")
                if not new:
                    errors.append(f"item {n} (reducer): no {cur['material']} {cur['standard']} DN{res['to_dn']} pipe in the library")
                else:
                    if not new["elbows"].get(radius) and i < len(segs):
                        errors.append(f"item {n} (reducer): no {radius} elbow for {new['label']}")
                    rec.update(to_dn=res["to_dn"], new_pipe_key=new["key"], new_pipe_file=new["pipe"],
                               flip=bool(res.get("expanding")))
                    cur = new
            prev_end = at
            items.append(rec)
        s["dn_end"] = cur["dn"]
        if i < len(segs):
            corner_elbows.append(dict(at=s["end"], dn=cur["dn"], pipe_key=cur["key"], file=cur["elbows"].get(radius)))
    return items, corner_elbows


def plan(routes):
    """Dry-run plan for a list of routes; duplicate route ids are an error (reruns must update, not duplicate)."""
    out = [plan_route(r) for r in routes or []]
    seen = {}
    for p in out:
        if p["route_id"] in seen:
            p["errors"].append(f"duplicate route_id (also route {seen[p['route_id']] + 1})")
            p["ok"] = False
        else:
            seen[p["route_id"]] = out.index(p)
    stages = [
        dict(stage=1, title="3D sketch", cad="wired", detail="Connected editable 3D sketch through every route point."),
        dict(stage=2, title="Piping route", cad="wired", detail="Library pipes cut to length + elbows at corners (placed by transform)."),
        dict(stage=3, title="Fittings by mates", cad="wired", detail="Stage 2 + relationships instead of grounds (first pipe stays the anchor)."),
    ]
    res = dict(routes=out, ok=bool(out) and all(p["ok"] for p in out), stages=stages, capabilities=CAPABILITIES,
               note="Dry run only - nothing was changed in Solid Edge.")
    res["build_errors"] = check_buildable(res)
    return res


def _axis_aligned(pts, tol=0.5):
    for a, b in zip(pts, pts[1:]):
        if sum(1 for k in range(3) if abs(b[k] - a[k]) > tol) != 1:
            return False
    return True


def check_buildable(plan):
    """Extra checks the Solid Edge stages need on top of the dry-run plan. Returns a list of errors."""
    errs = []
    if not plan.get("routes"):
        errs.append("no routes")
    for r in plan.get("routes", []):
        if not r["ok"]:
            errs.append(f"{r['route_id']}: fix the dry-run errors first")
        if not r.get("pipe_file") or not r.get("elbow_file"):
            errs.append(f"{r['route_id']}: choose a library pipe with a matching elbow for the Solid Edge build")
        for it in r.get("items") or []:
            if it.get("error") or not it.get("file"):
                errs.append(f"{r['route_id']}: item {it['n']} ({it['type']}) is not resolved in the library")
        for c in r.get("corner_elbows") or []:
            if not c.get("file"):
                errs.append(f"{r['route_id']}: no elbow for DN{c['dn']} at a corner")
        if len(r["points"]) >= 2 and not _axis_aligned(r["points"]):
            errs.append(f"{r['route_id']}: every segment must run along X, Y or Z (90 degree elbows only, for now)")
    return errs


def save(project, routes, out_root):
    """Save the route input under <out_root>/<project>/routes.json (overwrites the same project's file)."""
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", (project or "").strip())[:60]
    if not name:
        raise ValueError("project name missing")
    d = os.path.join(out_root, name)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "routes.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict(project=project, saved=time.strftime("%Y-%m-%d %H:%M:%S"), units="mm", routes=routes), f, indent=2)
    return path


def line_list(p, pid=""):
    """Process lines of a project for the Piping tab's 'From proposal / Manual / ERP datasheet' input (user 18-11-2026).
    p = proposal-shaped dict (ui_app._proposal_full answers MAN- / ERPDS- ids the same way).
    One row per system inlet (system flow) and per pump (pump model flow); DN = pid_plant.dn_for (<= 2.5 m/s, the
    P&ID sizing), pipe spec WTT default SS316L SCH-05. Returns dict(project, customer, flow_m3d, lines)."""
    import hydraulic_plant as hp
    import pid_plant
    d = p.get("draft") or {}
    if isinstance(d, str):
        d = json.loads(d)
    fld = d.get("fields") or {}
    rows = []
    for u in hp.units(p):
        q_in = round(u["flow_m3d"] / 24.0, 2) if u["flow_m3d"] else None
        if q_in:
            rows.append(dict(area=u["area"], code=u["code"], unit=u["name"], service=f"{u['name']} inlet",
                             flow_m3h=q_in, dn=pid_plant.dn_for(q_in), qty=1, kind="line"))
        for pm in u["pumps"]:
            if pm["qty"] <= 0 or not pm["flow"]:
                continue
            rows.append(dict(area=u["area"], code=u["code"], unit=u["name"], service=f"{u['name']} {pm['desc']}".strip(),
                             flow_m3h=round(pm["flow"], 2), dn=pid_plant.dn_for(pm["flow"]), qty=pm["qty"], kind="pump"))
    customer = fld.get("customer") or fld.get("customer_name") or p.get("customer") or ""
    project = fld.get("project") or fld.get("project_name") or p.get("project") or pid
    return dict(project=project, customer=customer, flow_m3d=fld.get("flow"), lines=rows,
                material="SS316L", standard="SCH-05")


if __name__ == "__main__":
    demo = [dict(route_id="DEMO-001", service="sample", dn="DN50", od=60.3, wall=2.77, elbow_r=76.2,
                 points="0 0 0\n1000 0 0\n1000 800 0\n1000 800 600")]
    print(json.dumps(plan(demo), indent=1)[:2500])
