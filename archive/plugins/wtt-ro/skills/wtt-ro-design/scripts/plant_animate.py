"""Plant / system 3D animation from WTT's own design assemblies (the X: share), recorded live in Solid Edge ("ST8").

    python -I plant_animate.py system "<system.asm>" [--kind ro|uf|mbr|cts_mbr|cooling_tower|screener|degasser|poly_unit]
    python -I plant_animate.py plant  "<overall.asm>"                      # whole plant from an overall assembly
    python -I plant_animate.py plant  --compose "<a.asm>" "<b.asm>" ...    # whole plant from separate system assemblies
    animate_system(asm, kind=None, ...) / animate_plant(asm, ...) / compose_plant(paths, ...) -> dict

Separate from se_animate.py (which animates the skids this skill generates, tagged by bom.json): these are the
designers' hand-made assemblies - native WTT trees (WTT-xxxx-300-00-00-00 = frame / piping / module sub-assemblies)
or STEP conversions whose parts are only numbered (x.asm0.par ...) - so every part is classed from its name when
the name says something, otherwise from its size and shape.

- The assembly's folder is copied to AI-DESIGNS\\ANIMATIONS\\_cache first (Solid Edge files only, robocopy): a
  700-part cooling tower opened from X: took over 10 minutes, the local copy 7 s.  Nothing is written to the share.
- Build-up: the tree is opened down to ~320 visible pieces (sub-assemblies expanded biggest first); they appear
  structure -> shells / tanks -> vessels / modules -> equipment -> rotating parts -> piping -> valves /
  instruments -> bolts while the camera sweeps round.
- Then the system runs, in its own way (KINDS): RO / UF glass vessels with feed and permeate dots inside; MBR /
  CTS MBR air bubbles rising through see-through tanks; cooling tower water raining through the casing with the fan
  turning; degasser water falling and air rising; screener drum turning with water falling through it; poly unit
  agitator turning with the tank contents swirling.  The camera flies in, round, and ends on an orbit.
- Whole plant: the systems (top-level sub-assemblies of the overall model, typed by name) build one after another
  in process order - screener, cooling tower, MBR, UF, RO, degasser, poly unit, then anything else - each with a
  chapter, a fly-to and its own effect, joined by water running from one system to the next; then a plant orbit.
Water dots / bubbles are se_animate's cached dot-cloud sub-assemblies (ANIMATION\\flow\\CLOUD_*.asm) slid along
their path every frame; rotating parts are turned with PutMatrix and put back.  The document is never saved:
visibility, styles, matrices, camera and update flags are restored, the dot occurrences and WTT-GLASS-* styles
removed.  Output: AI-DESIGNS\\ANIMATIONS\\<name>\\<name>_animation.wmv + frames\\f0001.jpg ... + animation.json.
"""
import ctypes
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402
import se_animate as sa  # noqa: E402
import system_catalog as cat  # noqa: E402

OUT_ROOT = os.path.join(os.path.expanduser("~"), "Desktop", "ST8 3d", "AI-DESIGNS", "ANIMATIONS")
CACHE_ROOT = os.path.join(OUT_ROOT, "_cache")
sa.SERVICE_RGB.update(air=(0.86, 0.95, 1.0), water=(0.16, 0.58, 0.96))
FOV = sa.FOV
MAX_UNITS = 320                  # visible build-up pieces (sub-assemblies expanded until about this many)
DOT_BUDGET = 2400                # total water dots / bubbles (drawing time per frame grows with them)
PROCESS_ORDER = ["screener", "cooling_tower", "mbr", "cts_mbr", "filter", "uf", "ro", "degasser", "poly_unit", None]
# plant-only types beyond the eight system types of the catalogue: pressure filters (WTT-0871: SF 1100, QF 1300) run
# as a system; the civil / general layout (a 210 x 120 m site) is the setting shown first
PLANT_KINDS = [("civil", r"GENERAL[\s_-]*LAYOUT|CIVIL|BUILDING|\bSITE\b|\bSHED\b"),
               ("filter", r"\bSF\b|\bQF\b|\bMGF\b|\bACF\b|\bPSF\b|SAND[\s_-]*FILTER|CARBON[\s_-]*FILTER|QUARTZ|MULTI[\s_-]*GRADE")]
KINDS = {   # label, effect, chapter shown while it runs
    "filter": ("Pressure filter", "filter", "Water passing down through the filter media"),
    "ro": ("RO system", "vessel_flow", "Water through the pressure vessels: feed in, permeate out"),
    "uf": ("UF system", "vessel_flow", "Filtration through the UF modules"),
    "mbr": ("MBR system", "bubbles", "Air scour rising through the membrane tank"),
    "cts_mbr": ("CTS MBR", "bubbles", "Air scour through the ceramic membrane stacks"),
    "cooling_tower": ("Cooling tower", "tower", "Water falling through the fill, fan running"),
    "degasser": ("Degasser", "degas", "Water trickles down, air blows up through the packing"),
    "screener": ("Screener", "drum", "Drum turning, water passing through the screen"),
    "poly_unit": ("Poly unit", "agitator", "Agitator mixing the polyelectrolyte"),
    None: ("System", None, "Finished assembly"),
}
ROLE_ORDER = ["structure", "shell", "vessel", "equipment", "rotor", "piping", "instrument", "hardware"]
ROLE_FRAMES = dict(structure=22, shell=14, vessel=16, equipment=14, rotor=6, piping=30, instrument=12, hardware=5)
CHAPTER_ROLE = dict(structure="Base frame and structure", shell="Tanks, shells and casings", vessel="Vessels and modules",
                    equipment="Pumps, blowers and equipment", rotor="Rotating parts", piping="Piping",
                    instrument="Valves and instruments", hardware="Fasteners")
MBR_TANK = r"MBR[\s_-]*TANK|MEMBRANE[\s_-]*TANK|AERATION|AREATION|BIOLOGICAL|BIO[\s_-]*TANK|CTS[\s_-]*TANK"
MBR_MODULE = r"OVIVO|MODULE|CASSETTE|MEMBRANE|\bKIT\d*\b|DIFFUSER|\bCMF\b"
NAME_ROLES = [   # first match wins
    ("hardware", r"\bBOLT|\bNUT\b|WASHER|\bSCREW\b|ANCHOR|GASKET|\bM\d+\s*X\s*\d+|\bSTUD\b|RIVET|U[\s_-]?CLAMP"),
    ("instrument", r"VALVE|\bBFV\b|\bNRV\b|GAUGE|FLOW ?METER|TRANSMITTER|SENSOR|EMFM|ROTAMETER|SWITCH|\bPI\b|\bPT\b|SOLENOID|ACTUATOR"),
    ("piping", r"PIPE|PC-DN|ELBOW|\bTEE\b|FLANGE|SPOOL|HEADER|REDUCER|\bBEND|NIPPLE|COUPLING|VICTAULIC|HOSE|SOCKET|UNION|DISTRIBUT"),
    ("vessel", r"PRESSURE VESSEL|\bPV\b|PROTEC|PENTAIR|CODELINE|MEMBRANE|MODULE|CARTRIDGE|\bELEMENT|CASSETTE|KIT\d|STACK"),
    ("rotor", r"\bFAN\b|FAN[\s_-]|IMPELLER|PROPELLER|AGITATOR(?!.*TANK)|\bSHAFT|BLADE|BRUSH|ROTOR|PADDLE|\bDRUM\b"),
    ("shell", r"TANK|SHELL|CASING|HOUSING|\bBODY\b|TOWER|HOPPER|BASIN|\bCONE\b|COVER|ENCLOSURE|\bFILL\b|MEDIA|PACKING|CHAMBER"),
    ("equipment", r"PUMP|BLOWER|MOTOR|GEAR ?BOX|PANEL|DIFFUSER|DOSING|COMPRESSOR|FILTER|MIXER|SCREEN"),
    ("structure", r"FRAME|STRUCT|\bBASE|SKID|ISMC|ISMB|CHANNEL|ANGLE|BEAM|COLUMN|PLATFORM|LADDER|HANDRAIL|STAIR|GRATING|"
                  r"SQT_|RT_|\bPLATE|SUPPORT|BRACKET|STAND|\bLEG"),
]


# ------------------------------------------------------------------ local copy (X: is slow to open in place)
def _names_under(folder, cap=20000):
    out = []
    for _root, _dirs, files in os.walk(folder):
        out += files
        if len(out) > cap:
            break
    return out


def _is_network(path):
    if path.startswith("\\\\"):
        return True
    drive = os.path.splitdrive(os.path.abspath(path))[0]
    return bool(drive) and ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") == 4      # DRIVE_REMOTE


LINK_RX = re.compile(rb"(?:[A-Za-z]\x00:\x00|\\\x00\\\x00)(?:[^\x00]\x00){3,300}?\.\x00(?:[aA]\x00[sS]\x00[mM]\x00|[pP]\x00[aA]\x00[rR]\x00|[pP]\x00[sS]\x00[mM]\x00)")


def links_of(asm):
    """absolute paths of the documents an assembly links to, read from the file itself (UTF-16 strings)"""
    try:
        with open(asm, "rb") as f:
            data = f.read()
    except OSError:
        return []
    return sorted({m.group(0).decode("utf-16-le", "ignore") for m in LINK_RX.finditer(data)})


def local_copy(asm, say=print):
    """copy the assembly's folder (Solid Edge files, sub-folders too) to the local cache; returns the local path.
    Links resolve from the copy (verified: every occurrence of the copied cooling tower came from the cache).
    An assembly whose links point to other folders / shares (overall plant models link across the Design share,
    e.g. WTT-0871 FILTRATION -> 607 files in 15 folders on \\\\10.15.5.57) is opened in place: Solid Edge follows
    those absolute links to the network anyway."""
    asm = os.path.abspath(asm)
    if not _is_network(asm):
        return asm
    folder = os.path.dirname(asm)
    links = links_of(asm)
    inside = [p for p in links if os.path.basename(p).lower() in {f.lower() for f in _names_under(folder)}]
    if links and len(inside) < 0.6 * len(links):
        say(f"{len(links) - len(inside)} of {len(links)} linked files live outside {os.path.basename(folder)} "
            "(other share folders): opening in place - this can take several minutes")
        return asm
    tag = re.sub(r"[^\w.-]+", "_", os.path.basename(folder))[:40]
    dest = os.path.join(CACHE_ROOT, f"{tag}_{hashlib.md5(folder.lower().encode()).hexdigest()[:6]}")
    depth = len([p for p in folder.split("\\") if p]) - 1
    args = ["robocopy", folder, dest, "*.asm", "*.par", "*.psm", "*.pwd", "/MT:32", "/R:1", "/W:1",
            "/NFL", "/NDL", "/NJH", "/NJS", "/XD", "OLD", "BACKUP", "TRASH"]
    if depth >= 2:                                    # a project / system folder: take its sub-folders too
        args.insert(8, "/S")
    say(f"copying {folder} to the local cache (Solid Edge opens share assemblies very slowly)")
    t0 = time.time()
    r = subprocess.run(args, capture_output=True, text=True, timeout=1800)
    if r.returncode >= 8 or not os.path.exists(os.path.join(dest, os.path.basename(asm))):
        say(f"local copy failed (robocopy {r.returncode}): opening from the share instead")
        return asm
    say(f"local copy ready in {time.time() - t0:.0f} s")
    return os.path.join(dest, os.path.basename(asm))


# ------------------------------------------------------------------ the tree as build-up pieces
def _dims(box):
    return [box[1][i] - box[0][i] for i in range(3)]


def _vol(box):
    d = _dims(box)
    return max(d[0], 1e-3) * max(d[1], 1e-3) * max(d[2], 1e-3)


def _piece(obj, depth, top, parent):
    d = se.dyn(obj)
    u = dict(obj=d, depth=depth, top=top, parent=parent, n=0)
    try:
        u["name"] = str(d.Name)
    except Exception:
        u["name"] = ""
    try:
        u["file"] = str(d.OccurrenceFileName if depth == 0 else d.SubOccurrenceFileName)
    except Exception:
        u["file"] = u["name"]
    try:
        u["visible"] = bool(d.Visible)
    except Exception:
        u["visible"] = True
    u["asm"] = u["file"].lower().endswith(".asm")
    if u["asm"]:
        try:
            u["n"] = int(d.SubOccurrences.Count)
        except Exception:
            u["n"] = 0
    try:
        lo, hi = d.GetRangeBox()
        ok = all(abs(v) < 1e4 for v in (*lo, *hi)) and all(hi[i] >= lo[i] for i in range(3))
        u["box"] = (tuple(lo), tuple(hi)) if ok else None     # an empty sub-assembly answers +-2e30
    except Exception:
        u["box"] = None
    return u


def pieces(doc, say, target=MAX_UNITS, later=None):
    """top-level occurrences, the biggest sub-assemblies opened up while the count stays under target.
    later(top) = True puts that top's sub-assemblies at the back of the queue (plant: the civil site).
    -> (tops, pieces, opened sub-assemblies)"""
    col = doc.Occurrences
    tops = [_piece(col.Item(i), 0, i - 1, None) for i in range(1, col.Count + 1)]
    units = [u for u in tops if u["box"]]
    opened = []
    slow = {t["top"] for t in tops if later and later(t)}
    for u in [u for u in units if u["top"] in slow and u["asm"] and u["n"] and len(units) - 1 + u["n"] <= target // 2]:
        kids = [k for k in (_piece(u["obj"].SubOccurrences.Item(i), 1, u["top"], u) for i in range(1, u["n"] + 1)) if k["box"]]
        if kids:                                      # the site one level open first: walls / roofs / slabs apart
            opened.append(u)
            units.remove(u)
            units += kids
    while True:
        cands = [u for u in units if u["asm"] and u["n"] and u["visible"] and len(units) - 1 + u["n"] <= target]
        if not cands:
            break
        u = max(cands, key=lambda u: (u["top"] not in slow, _vol(u["box"])))
        opened.append(u)
        kids = []
        for k in range(1, u["n"] + 1):
            try:
                kids.append(_piece(u["obj"].SubOccurrences.Item(k), u["depth"] + 1, u["top"], u))
            except Exception:
                pass
        kids = [k for k in kids if k["box"]]
        if not kids:
            u["n"] = 0
            continue
        units.remove(u)
        units += kids
    say(f"{len(tops)} top-level occurrences -> {len(units)} build-up pieces")
    return tops, [u for u in units if u["visible"]], opened


def role_of(u, model_box):
    """structure / shell / vessel / equipment / rotor / piping / instrument / hardware - from the name when it says
    something (native WTT trees), otherwise from size and shape (STEP conversions are only numbered)"""
    stem = os.path.splitext(os.path.basename(u["file"]))[0] + " " + re.sub(r":\d+$", "", u["name"])
    if not re.search(r"\.asm\d+\.par|^\S+_\d+\.par", u["file"], re.I):
        for role, rx in NAME_ROLES:
            if re.search(rx, stem, re.I):
                return role
    d = sorted(_dims(u["box"]))
    md = sorted(_dims(model_box))
    if d[2] < 0.05:
        return "hardware"
    if d[2] > 0.45 * md[2] and d[1] > 0.3 * md[1] or _vol(u["box"]) > 0.08 * _vol(model_box):
        return "shell"
    if d[2] > 4 * d[1]:                               # slender
        if 0.09 < d[0] and d[1] < 1.3 * d[0] and d[2] > 0.8:
            return "vessel"                           # long round thing thicker than a frame tube
        return "structure" if d[1] > 0.035 else "piping"
    if d[2] < 0.25:
        return "instrument"
    return "equipment"


# ------------------------------------------------------------------ matrices (row-vector convention: world = local * M)
def _mm(a, b):
    return [sum(a[4 * r + k] * b[4 * k + c] for k in range(4)) for r in range(4) for c in range(4)]


def _inv(m):
    """inverse of a rigid 4x4 (row convention)"""
    r = [[m[4 * i + j] for j in range(3)] for i in range(3)]
    t = m[12:15]
    rt = [[r[j][i] for j in range(3)] for i in range(3)]
    ti = [-sum(t[k] * rt[k][j] for k in range(3)) for j in range(3)]
    return [rt[0][0], rt[0][1], rt[0][2], 0, rt[1][0], rt[1][1], rt[1][2], 0, rt[2][0], rt[2][1], rt[2][2], 0, *ti, 1]


def _spin(c, ax, ang):
    """world-space rotation by ang about the axis through c along ax (unit vector), row convention"""
    x, y, z = ax
    co, si = math.cos(ang), math.sin(ang)
    R = [[co + x * x * (1 - co), x * y * (1 - co) - z * si, x * z * (1 - co) + y * si],
         [y * x * (1 - co) + z * si, co + y * y * (1 - co), y * z * (1 - co) - x * si],
         [z * x * (1 - co) - y * si, z * y * (1 - co) + x * si, co + z * z * (1 - co)]]
    Rr = [R[j][i] for i in range(3) for j in range(3)]  # transpose for row vectors
    T1 = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -c[0], -c[1], -c[2], 1]
    M = [Rr[0], Rr[1], Rr[2], 0, Rr[3], Rr[4], Rr[5], 0, Rr[6], Rr[7], Rr[8], 0, 0, 0, 0, 1]
    T2 = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, c[0], c[1], c[2], 1]
    return _mm(_mm(T1, M), T2)


def _occ_of(u):
    return u["obj"] if u["depth"] == 0 else se.dyn(u["obj"].ThisAsOccurrence)


def _parent_world(u):
    """matrix of the frame u's own matrix is expressed in (identity for top-level occurrences)"""
    if u["parent"] is None:
        return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    p = u["parent"]
    return _mm(list(_occ_of(p).GetMatrix()), _parent_world(p))


class Spinner:
    """turns pieces about a world axis: local' = local * (P * S * P^-1), P = parent frame; put back on restore()"""

    def __init__(self, units, centre, axis, rev_per_s, fps, say):
        self.items = []
        for u in units:
            try:
                occ = _occ_of(u)
                m0 = list(occ.GetMatrix())
                self.items.append((occ, m0, _parent_world(u)))
            except Exception as ex:
                say(f"cannot turn {u['name']}: {str(ex)[:60]}")
        self.c, self.ax = centre, axis
        self.step = 2 * math.pi * rev_per_s / fps
        self.ang = 0.0

    def tick(self):
        self.ang += self.step
        S = _spin(self.c, self.ax, self.ang)
        for occ, m0, P in self.items:
            try:
                occ.PutMatrix(_mm(m0, _mm(_mm(P, S), _inv(P))), True)
            except Exception:
                pass

    def restore(self):
        for occ, m0, _P in self.items:
            try:
                occ.PutMatrix(m0, True)
            except Exception:
                pass


# ------------------------------------------------------------------ effects: where the water / air runs, what turns
def _grid(box, spacing, inset=0.12, cap=60):
    lo, hi = box
    dx, dy = hi[0] - lo[0], hi[1] - lo[1]
    while True:
        nx, ny = max(1, int(dx * (1 - 2 * inset) / spacing) + 1), max(1, int(dy * (1 - 2 * inset) / spacing) + 1)
        if nx * ny <= cap:
            break
        spacing *= 1.2
    xs = [lo[0] + dx * (inset + (1 - 2 * inset) * (i + 0.5) / nx) for i in range(nx)]
    ys = [lo[1] + dy * (inset + (1 - 2 * inset) * (j + 0.5) / ny) for j in range(ny)]
    return [(x, y) for x in xs for y in ys], spacing


def _stream(svc, a, b, r0, r1, dot, period, per, speed, glow=None):
    """a dot stream from a to b (axis-aligned), or None when the run is too short"""
    L = math.dist(a, b)
    n = int((L - period) / period)
    if n < 1:
        return None
    rot, unit = sa._axis_rot(a, b)
    return dict(kind="line", svc=svc, a=a, unit=unit, rot=rot, period=period, speed=speed, n=n, per=per, least=1,
                args=[svc, n * period, r0, r1, dot, period, per])


def _cyl_like(u):
    d = sorted(_dims(u["box"]))
    return d[1] < 1.3 * d[0]


def blade_set(units, region=None):
    """fan / impeller blades: 3-8 pieces of the same size at one height, equally far from a common vertical axis
    (works on numbered STEP parts too: the CT-750 fan is four 0.36 x 0.46 boxes 0.35 m off the axis) + the hub
    pieces on that axis.  -> (pieces, (x, y, z) on the axis) or None"""
    groups = {}
    for u in units:
        if u["role"] in ("structure", "shell"):
            continue
        c = sa._centre(u["box"])
        if region and not all(region[0][i] - 0.02 <= c[i] <= region[1][i] + 0.02 for i in range(3)):
            continue
        sig = (tuple(round(v / 0.02) for v in sorted(_dims(u["box"])[:2])), round(_dims(u["box"])[2] / 0.02), round(c[2] / 0.05))
        groups.setdefault(sig, []).append((u, c))
    best = None
    for grp in groups.values():
        if not 3 <= len(grp) <= 8:
            continue
        cx = sum(c[0] for _, c in grp) / len(grp)
        cy = sum(c[1] for _, c in grp) / len(grp)
        rs = [math.dist(c[:2], (cx, cy)) for _, c in grp]
        r = sum(rs) / len(rs)
        size = max(_dims(grp[0][0]["box"]))
        if r < 0.04 or max(rs) - min(rs) > 0.12 * r or size < 0.3 * r:     # bolts on a ring are not blades
            continue
        score = r * len(grp) * size
        if not best or score > best[0]:
            best = (score, grp, (cx, cy, grp[0][1][2]), r)
    if not best:
        return None
    _score, grp, axis, r = best
    blades = [u for u, _ in grp]
    hub = [u for u in units if u not in blades and u["role"] not in ("structure", "shell")
           and math.dist(sa._centre(u["box"])[:2], axis[:2]) < 0.04 + 0.05 * r
           and abs(sa._centre(u["box"])[2] - axis[2]) < max(0.12, 0.6 * r)
           and max(_dims(u["box"])[:2]) < 1.2 * r]
    return blades + hub, axis


def effect(kind, units, sbox, fps):
    """-> dict(streams=[...], glass=[units], spin=[(units, centre, axis, rev/s)], focus=box)"""
    eff = KINDS.get(kind, KINDS[None])[1]
    by = {r: [u for u in units if u["role"] == r] for r in ROLE_ORDER}
    shells = sorted(by["shell"], key=lambda u: -_vol(u["box"]))
    out = dict(streams=[], glass=[], spin=[], focus=sbox)
    h = sbox[1][2] - sbox[0][2]
    if eff == "vessel_flow":
        vs = by["vessel"] or [u for u in units if u["role"] in ("structure", "equipment") and _cyl_like(u)
                              and sorted(_dims(u["box"]))[0] > 0.09 and max(_dims(u["box"])) > 0.8]
        vs = sorted(vs, key=lambda u: -_vol(u["box"]))[:40]
        for u in vs:
            p0, p1, L, _od, _ax = sa._axis_seg(u["box"])
            rin = sorted(_dims(u["box"]))[0] / 2 * 0.78
            a = tuple(p0[i] + (p1[i] - p0[i]) * 0.04 for i in range(3))
            b = tuple(p1[i] - (p1[i] - p0[i]) * 0.04 for i in range(3))
            out["streams"] += [_stream("feed", a, b, 0.38 * rin, 0.92 * rin, min(0.024, 0.22 * rin), 0.5, 12, 0.40 / fps),
                               _stream("permeate", a, b, 0.0, 0.14 * rin, min(0.016, 0.15 * rin), 0.5, 4, 0.60 / fps)]
        pipes = [u for u in by["piping"] if max(_dims(u["box"])) > 4 * sorted(_dims(u["box"]))[1]]
        for u in sorted(pipes, key=lambda u: -max(_dims(u["box"])))[:40]:
            p0, p1, L, od, _ = sa._axis_seg(u["box"])
            out["streams"].append(_stream("feed", p0, p1, 0.0, 0.2 * od, min(0.03, max(0.012, 0.3 * od)), 0.25, 3, 0.9 / fps))
        out["glass"] = vs + pipes[:40]
        if vs:
            out["focus"] = sa._union([u["box"] for u in vs])
    elif eff == "bubbles":
        # air from the diffusers up through the membrane modules (WTT-0558 CTS MBR: OVIVO.par in MBR_TANK_.par),
        # else through the MBR / aeration tanks by name, else the vessels / biggest shells
        nm = lambda u: os.path.basename(u["file"]) + " " + u["name"]
        not_mbr = r"BUFFER|BACK ?WASH|DRAIN|SLUDGE|CIP|PERMEATE|PUMP|FEED|REJECT|PANEL|BLOWER"
        tanks = [u for u in units if re.search(MBR_TANK, nm(u), re.I) and not re.search(not_mbr, nm(u), re.I)
                 and min(_dims(u["box"])) > 0.5]
        mods = [u for u in units if re.search(MBR_MODULE, nm(u), re.I) and not re.search(not_mbr, nm(u), re.I)
                and 0.15 < min(_dims(u["box"])) and max(_dims(u["box"])) < 6]

        def inside(c, b):
            return all(b[0][i] - 0.05 <= c[i] <= b[1][i] + 0.05 for i in range(3))
        cols = []                                     # (box the air rises through, top of the water)
        for u in mods[:16]:
            host = [t["box"] for t in tanks + shells if inside(sa._centre(u["box"]), t["box"]) and t is not u]
            top = min(host, key=_vol)[1][2] - 0.25 if host else u["box"][1][2] + 0.4
            cols.append((u["box"], max(top, u["box"][1][2])))
        for t in tanks[:8]:                           # MBR tanks with no module drawn in them aerate too
            if not any(inside(sa._centre(b), t["box"]) for b, _ in cols):
                cols.append((t["box"], t["box"][0][2] + 0.9 * _dims(t["box"])[2]))
        if not cols:
            areas = tanks or by["vessel"] or shells[:6]
            cols = [(u["box"], u["box"][0][2] + 0.92 * _dims(u["box"])[2]) for u in areas[:12]] or [(sbox, sbox[1][2])]
        cap = max(6, 90 // len(cols))
        for bx, z1 in cols:
            pts, sp = _grid(bx, 0.18 if max(_dims(bx)[:2]) < 1.5 else 0.3, cap=cap)
            z0 = bx[0][2] + 0.05
            for x, y in pts:
                out["streams"].append(_stream("air", (x, y, z0), (x, y, z1), 0.0, min(0.09, 0.3 * sp), 0.022, 0.35, 3, 0.45 / fps))
        hosts = [t for t in tanks + shells if any(inside(sa._centre(b), t["box"]) for b, _ in cols)]
        out["glass"] = list({id(u): u for u in hosts + tanks[:8]}.values()) or shells[:6] + by["vessel"]
        out["focus"] = sa._union([b for b, _ in cols] + [t["box"] for t in tanks[:8]])
    elif eff in ("tower", "degas"):
        # casing = all shell pieces together (a STEP cooling tower is four wall plates + fill blocks); a degasser is its
        # tallest shell, unless that is too short to rain through
        bx = sa._union([u["box"] for u in shells]) or sbox
        if eff == "degas" and shells:
            tall = max(shells, key=lambda u: _dims(u["box"])[2])["box"]
            if _dims(tall)[2] > 0.5 * _dims(bx)[2]:
                bx = tall
        hz = bx[1][2] - bx[0][2]
        pts, sp = _grid(bx, 0.3, inset=0.18, cap=36)
        for x, y in pts:
            out["streams"].append(_stream("water", (x, y, bx[0][2] + 0.85 * hz), (x, y, bx[0][2] + 0.08 * hz), 0.0, min(0.08, 0.3 * sp), 0.02, 0.3, 3, 1.1 / fps))
            if eff == "degas":
                out["streams"].append(_stream("air", (x + sp / 3, y, bx[0][2] + 0.1 * hz), (x + sp / 3, y, bx[0][2] + 0.9 * hz), 0.0, min(0.06, 0.2 * sp), 0.016, 0.3, 2, 0.6 / fps))
        out["glass"] = shells[:4]
        out["focus"] = bx
        if eff == "tower":
            top = (sbox[0][:2] + (sbox[0][2] + 0.6 * h,), sbox[1])
            fan = blade_set(units, top)
            if fan:
                out["spin"].append((fan[0], fan[1], (0.0, 0.0, 1.0), 0.6))
            elif by["rotor"]:
                out["spin"].append((by["rotor"], sa._centre(sa._union([u["box"] for u in by["rotor"]])), (0.0, 0.0, 1.0), 0.6))
    elif eff == "filter":
        # pressure filters: tall vertical vessels, water raining down through the media inside each
        vs = [u for u in units if u["role"] in ("shell", "vessel", "equipment")
              and _dims(u["box"])[2] > 1.0 and _dims(u["box"])[2] > 1.4 * max(_dims(u["box"])[:2])]
        vs = sorted(vs, key=lambda u: -_vol(u["box"]))[:4] or shells[:2]
        for u in vs:
            bx = u["box"]
            hz = _dims(bx)[2]
            pts, sp = _grid(bx, 0.25, inset=0.22, cap=9)
            for x, y in pts:
                out["streams"].append(_stream("water", (x, y, bx[0][2] + 0.85 * hz), (x, y, bx[0][2] + 0.1 * hz), 0.0, min(0.07, 0.3 * sp), 0.02, 0.3, 3, 0.7 / fps))
        out["glass"] = vs
        if vs:
            out["focus"] = sa._union([u["box"] for u in vs])
    elif eff == "drum":
        rot = by["rotor"] or sorted([u for u in units if u["role"] in ("equipment", "shell", "vessel") and _cyl_like(u)],
                                    key=lambda u: -_vol(u["box"]))[:1]
        if rot:
            rb = sa._union([u["box"] for u in rot])
            d = _dims(rb)
            ax = max(range(3), key=lambda i: abs(d[i] - sorted(d)[1]))   # the odd dimension is the drum axis
            axis = tuple(1.0 if i == ax else 0.0 for i in range(3))
            out["spin"].append((rot, sa._centre(rb), axis, 0.25))
            pts, sp = _grid(rb, 0.18, inset=0.2, cap=14)
            for x, y in pts:
                out["streams"].append(_stream("water", (x, y, rb[1][2] + 0.15), (x, y, sbox[0][2] + 0.05), 0.0, 0.05, 0.018, 0.25, 3, 0.9 / fps))
            out["focus"] = rb
        out["glass"] = shells[:2]
    elif eff == "agitator":
        rot = [u for u in by["rotor"] if not re.search(r"TANK|FRAME|SUPPORT|MOTOR|GEAR", u["name"] + u["file"], re.I)]
        tank = shells[0] if shells else None
        tb = tank["box"] if tank else sbox
        imp = blade_set(units, tb)
        if imp and not rot:
            rot = imp[0]
        if not rot:
            cx, cy = sa._centre(tb)[:2]
            rot = [u for u in units if u["role"] in ("structure", "piping", "equipment", "rotor")
                   and _dims(u["box"])[2] > 3 * max(_dims(u["box"])[:2])
                   and math.dist(sa._centre(u["box"])[:2], (cx, cy)) < 0.12 * min(_dims(tb)[:2])]
        axis_xy = sa._centre(sa._union([u["box"] for u in rot]))[:2] if rot else sa._centre(tb)[:2]
        if rot:
            out["spin"].append((rot, (*axis_xy, 0.0), (0.0, 0.0, 1.0), 0.6))
        R = 0.45 * min(_dims(tb)[:2])
        z0, z1 = tb[0][2] + 0.08 * _dims(tb)[2], tb[0][2] + 0.75 * _dims(tb)[2]
        for k in range(3):
            s = _stream("water", (*axis_xy, z0), (*axis_xy, z1), 0.3 * R, 0.9 * R, 0.022, max(0.2, (z1 - z0) / 3), 8, 0.0)
            if s:
                s.update(kind="swirl", centre=axis_xy, z0=z0, omega=2 * math.pi * 0.3 / fps, phase=k * 2.1)
                out["streams"].append(s)
        out["glass"] = [tank] if tank else []
        out["focus"] = tb
    out["streams"] = [s for s in out["streams"] if s]
    return out


def make_stream_files(app, folder, streams, say):
    """thin every stream to the dot budget, then write (or reuse) the cloud files"""
    total = sum(s["n"] * s["per"] for s in streams)
    f = min(1.0, DOT_BUDGET / total) if total else 1.0
    new = 0
    for s in streams:
        s["args"][6] = max(s["least"], int(round(s["per"] * f)))
        s["file"], s["dots"], made = sa._cloud_file(app, folder, *s["args"])
        new += made
    if streams:
        say(f"{len(streams)} water / air streams, {sum(s['dots'] for s in streams)} dots ({new} new stream files)"
            + (" - thinned to the dot budget" if f < 1 else ""))


# ------------------------------------------------------------------ recorder + camera
class SolidEdgeLost(Exception):
    pass


_LAST = {}


class Movie:
    def __init__(self, app, doc, out_dir, name, fps, size, say):
        _LAST["movie"] = self
        self.stopped = None
        self.app, self.doc, self.fps, self.size, self.say = app, doc, fps, size, say
        self.v = app.ActiveWindow.View
        self.frames_dir = os.path.join(out_dir, "frames")
        os.makedirs(self.frames_dir, exist_ok=True)
        for f in os.listdir(self.frames_dir):
            if f.lower().endswith(".jpg"):
                os.remove(os.path.join(self.frames_dir, f))
        self.wmv = os.path.join(out_dir, f"{name}_animation.wmv")
        if os.path.exists(self.wmv):
            try:
                os.remove(self.wmv)
            except OSError:
                self.wmv = os.path.join(out_dir, f"{name}_animation_{time.strftime('%H%M%S')}.wmv")
        self.n, self.chapters, self.streams, self.spinners = 0, [], [], []
        self.preview = None                           # frame jpgs at this size when set (the wmv stays at size)
        self.cam = sa.Cam(self.v)
        self.rec = False
        try:
            self.v.CreateMovieRecorder(1)
            self.v.MovieCodec = "Windows Media Video 9"
            self.v.SetCustomMovieResolution(*size)
            self.v.MovieFrameRate = fps
            try:
                self.v.MovieBitRate = 8_000_000 if size[0] <= 1280 else 16_000_000
            except Exception:
                pass
            self.v.BeginMovieRecording(self.wmv)
            self.rec = True
        except Exception as ex:
            say(f"movie recorder not available ({str(ex)[:60]}): frames only")

    def _move(self):
        live = [s for s in self.streams if s.get("on")]
        if not live and not self.spinners:
            return
        try:                                          # never DelayCompute: it crashed the user's session once
            self.app.ScreenUpdating = False
        except Exception:
            pass
        for s in live:
            try:
                if s["kind"] == "swirl":
                    s["phase"] += s["omega"]
                    c, si = math.cos(s["phase"]), math.sin(s["phase"])
                    rows = [(0, 0, 1), (-si, c, 0), (-c, -si, 0)]           # cloud X -> world Z, turned about Z
                    s["occ"].PutMatrix([*rows[0], 0, *rows[1], 0, *rows[2], 0, s["centre"][0], s["centre"][1], s["z0"], 1], True)
                elif s["kind"] == "spinz":                # a sub-assembly built about its own origin, turned about Z
                    s["phase"] += s["omega"]
                    c, si = math.cos(s["phase"]), math.sin(s["phase"])
                    s["occ"].PutMatrix([c, si, 0, 0, -si, c, 0, 0, 0, 0, 1, 0, *s["at"], 1], True)
                elif s["kind"] == "spin":                 # world-placed streaks turned about any axis, wrapping each period
                    s["phase"] = (s["phase"] + s["omega"]) % s["period"]
                    s["occ"].PutMatrix(_spin(s["c"], s["ax"], s["phase"]), True)
                    if "show" in s:                       # e.g. screenings only while the brush is on the screen
                        vis = bool(s["show"](s["phase"]))
                        if vis != s.get("shown"):
                            s["occ"].Visible = vis
                            s["shown"] = vis
                elif s["kind"] == "bob":                  # a water surface breathing up and down
                    s["phase"] += s["omega"]
                    x, y, z = s["at"]
                    s["occ"].PutMatrix([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z + s["amp"] * math.sin(s["phase"]), 1], True)
                else:
                    s["s"] = (s["s"] + s["speed"]) % s["period"]
                    s["occ"].PutTransform(*(s["a"][i] + s["unit"][i] * s["s"] for i in range(3)), *s["rot"])
            except Exception:
                pass
        for sp in self.spinners:
            sp.tick()
        try:
            self.app.ScreenUpdating = True
        except Exception:
            pass

    def frame(self, cam_state=None):
        t = [time.perf_counter()]
        self._move()
        t.append(time.perf_counter())
        if cam_state is not None:
            self.cam.put(cam_state)
        try:
            self.v.Update()
            t.append(time.perf_counter())
            if self.rec:
                self.v.AddFrameToMovie(True)
            t.append(time.perf_counter())
            if self.n % getattr(self, "jpg_every", 1) == 0:      # f0001, f0006 ... when thinned
                self.v.SaveAsImage(os.path.join(self.frames_dir, f"f{self.n + 1:04d}.jpg"), *(self.preview or self.size))
            t.append(time.perf_counter())
        except Exception as ex:                       # Solid Edge died under us (OpenGL fault): keep what is recorded
            raise SolidEdgeLost(f"frame {self.n + 1}: {str(ex)[:80]}") from ex
        self.n += 1
        if os.environ.get("WTT_ANIM_PROFILE"):        # seconds per frame: move, camera+update, movie frame, jpg
            self.prof = [a + b for a, b in zip(getattr(self, "prof", [0.0] * 4), [t[i + 1] - t[i] for i in range(4)])]
            if self.n % 20 == 0:
                self.say("profile s/frame: " + " ".join(f"{k}={v / self.n:.2f}" for k, v in zip(("move", "update", "movie", "jpg"), self.prof)))

    def fly(self, a, b, seconds, during=None):
        k = max(1, int(self.fps * seconds))
        for i in range(k):
            if during:
                during(i, k)
            self.frame(sa.Cam.mix(a, b, (i + 1) / k))

    def chapter(self, label):
        self.chapters.append(dict(frame=self.n + 1, label=label))
        self.say(label)

    def close(self):
        if self.rec:
            for m in ("EndMovieRecording", "DestroyMovieRecorder"):
                try:
                    getattr(self.v, m)()
                except Exception:
                    pass


def _view(box, yaw, pitch, k=1.0, floor=1.6):
    """camera state looking at box: distance that fits the plan diagonal across the 16:9 width and the height into
    the view angle (a sphere fit left the UF skid small; the plain skid factor cut the CT-750 cowl off the top)"""
    d = _dims(box)
    fit = max(math.hypot(d[0], d[1]) / 1.78, d[2]) / (2 * math.tan(FOV / 2)) * 1.25
    return (*sa._centre(box), max(floor, fit * k), math.radians(yaw), math.radians(pitch))


# ------------------------------------------------------------------ shared run harness
def _open(asm, say, local=True):
    app = se.connect()
    path = local_copy(asm, say) if local else os.path.abspath(asm)
    doc = se.find_open(path)
    if doc is None:
        say(f"opening {os.path.basename(path)} in Solid Edge")
        t0 = time.time()
        doc = app.Documents.Open(path)
        say(f"opened in {time.time() - t0:.0f} s")
    doc.Activate()
    return app, doc, path


def _out_dir(asm, out_dir, prefix=""):
    name = os.path.splitext(os.path.basename(asm))[0]
    proj = cat.project_of(asm)
    folder = out_dir or os.path.join(OUT_ROOT, re.sub(r"[^\w.() -]+", "_", f"{prefix}{proj} {name}" if proj not in name else f"{prefix}{name}"))
    os.makedirs(folder, exist_ok=True)
    return folder, name


def _prepare(app, doc, units, opened, saved):
    """triads / planes off on every level (nested sub-assembly triads showed all over the WTT-0871 plant);
    remember each piece's visibility and triad flag for the restore"""
    saved["pieces"] += [dict(obj=u["obj"], Visible=u["visible"]) for u in units]
    for o in [rec["occ"] for rec in saved["occs"]] + [u["obj"] for u in units + opened]:
        try:
            if o.CoordinateSystemsVisible:
                saved["triads"].append(o)
                o.CoordinateSystemsVisible = False
        except Exception:
            pass
    for u in units:                                   # triads saved on inside a sub-assembly piece (WTT-0871-1300-05-01)
        if u["asm"]:
            _triads_below(u["obj"], saved, 4)
    for item, _vis in saved["own"]:
        try:
            item.Visible = False
        except Exception:
            pass


def _triads_below(o, saved, depth):
    try:
        subs = o.SubOccurrences
        n = subs.Count
    except Exception:
        return
    for i in range(1, n + 1):
        try:
            s = se.dyn(subs.Item(i))
            if not str(s.SubOccurrenceFileName).lower().endswith(".asm"):
                continue
            if s.CoordinateSystemsVisible:
                saved["triads"].append(s)
                s.CoordinateSystemsVisible = False
        except Exception:
            continue
        if depth > 1:
            _triads_below(s, saved, depth - 1)


def _restore_pieces(saved):
    for o, old in reversed(saved.get("styled", [])):   # only what _glass changed
        try:
            if old:
                o.Style = old
            else:
                o.PutStyleNone()
        except Exception:
            pass
    for rec in saved.get("pieces", []):
        try:
            rec["obj"].Visible = rec["Visible"]
        except Exception:
            pass
    for o in saved.get("triads", []):
        try:
            o.CoordinateSystemsVisible = True
        except Exception:
            pass


def _add_extra(app, doc, extra, saved, say):
    """systems kept in separate models (Sachin WTT-0528: the MBR 900 is not in the RO overall) placed into the open
    overall for this run only - removed again with the dot streams, the overall is never saved.  extra = [(path,
    (dx, dy, dz))]: the offset moves the model from its own origin (0, 0, 0 when it shares the site coordinates).
    When the overall already has its civil layout, the extra model's own copy of it (the MBR 900 carries
    WTT-0528-CIVIL_ASS, the same site) is hidden - two copies of one site flicker through each other."""
    if not extra:
        return
    col = doc.Occurrences
    has_civil = any(_name_kind(str(se.dyn(col.Item(i)).OccurrenceFileName)) == "civil" for i in range(1, col.Count + 1))
    for path, off in extra:
        lp = local_copy(path, say)
        t0 = time.time()
        occ = se.dyn(doc.Occurrences.AddWithTransform(lp, *off, 0, 0, 0))
        saved["added"].append(occ)
        hid = []
        if has_civil:
            subs = occ.SubOccurrences
            for i in range(1, subs.Count + 1):
                s = se.dyn(subs.Item(i))
                if _name_kind(str(s.SubOccurrenceFileName)) == "civil":
                    s.Visible = False
                    hid.append(os.path.basename(str(s.SubOccurrenceFileName)))
        say(f"added {os.path.basename(path)} at {tuple(round(v, 2) for v in off)} for this run ({time.time() - t0:.0f} s)"
            + (f"; its own civil copy hidden ({', '.join(hid)})" if hid else ""))


def _run(asm, out_dir, say, fps, size, body, local=True, prefix="", later=None, target=None, extra=None):
    say = say or (lambda m: None)
    app, doc, path = _open(asm, say, local)
    sa._cleanup_leftovers(app, doc, say)
    saved = sa._snapshot(app, doc)
    saved.update(pieces=[], spinners=[], styled=[], triads=[])
    _add_extra(app, doc, extra, saved, say)
    folder, name = _out_dir(asm, out_dir, prefix)
    movie = None
    _LAST.clear()
    try:
        # 520 pieces in WTT-0871 crashed Solid Edge in OpenGL on a frame grab; 320 ran clean twice
        tops, units, opened = pieces(doc, say, target or MAX_UNITS, later=later)
        mb = (tuple(doc.Range()[0:3]), tuple(doc.Range()[3:6]))
        for u in units:
            u["role"] = role_of(u, mb)
        _prepare(app, doc, units, opened, saved)
        try:
            movie = body(app, doc, path, folder, name, tops, units, mb, saved)
        except SolidEdgeLost as ex:
            movie = _LAST.get("movie")
            if movie is None:
                raise
            movie.stopped = str(ex)
            say(f"WARNING: Solid Edge stopped answering at {ex} - the recording ends here; "
                f"check Solid Edge (it may have crashed and restarted)")
    finally:
        if movie:
            movie.close()
        for sp in saved["spinners"]:
            sp.restore()
        _restore_pieces(saved)
        sa._restore(app, doc, saved)                  # never closed or saved: everything put back
    meta = dict(name=name, assembly=asm, opened=path, fps=fps, frames=movie.n, size=list(size), chapters=movie.chapters,
                wmv=movie.wmv if movie.rec and os.path.exists(movie.wmv) else None, frames_dir=movie.frames_dir,
                legend=[dict(service=k, rgb=[round(c * 255) for c in sa.SERVICE_RGB[k]]) for k in movie.legend],
                streams=len(movie.streams), dots=sum(s.get("dots", 0) for s in movie.streams), mode=movie.mode,
                systems=getattr(movie, "systems", None), stopped=movie.stopped, out_dir=folder)
    with open(os.path.join(folder, "animation.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    say(f"{movie.n} frames ({movie.n / fps:.0f} s)" + (f", video {os.path.basename(meta['wmv'])}" if meta["wmv"] else ""))
    return meta


def _place_streams(doc, movie, streams, saved):
    for s in streams:
        occ = doc.Occurrences.AddWithTransform(s["file"], *s["a"], *s["rot"])
        saved["added"].append(occ)
        for a, val in (("Visible", False), ("CoordinateSystemsVisible", False)):
            try:
                setattr(occ, a, val)
            except Exception:
                pass
        s.update(occ=occ, s=random.uniform(0, s["period"]), on=False)
        movie.streams.append(s)


def _start(streams):
    for s in streams:
        if not s.get("on"):
            s["on"] = True
            try:
                s["occ"].Visible = True
            except Exception:
                pass


def _glass(doc, units, saved):
    st = sa._style(doc, "WTT-GLASS-SHELL", (0.80, 0.89, 0.97), 0.25)
    for u in units:
        try:
            try:
                old = u["obj"].Style
            except Exception:
                old = None
            u["obj"].Style = st
            saved["styled"].append((u["obj"], old))
        except Exception:
            pass


def _show(units, on):
    for u in units:
        try:
            u["obj"].Visible = on
        except Exception:
            pass


def _lid(units, eff, mb):
    """when the working area is a small part of a big (civil) model, the pieces standing round / over it that would
    sit between the close-up camera and the tanks - not the glassed shells, not what is inside the area"""
    f = eff["focus"]
    if not f or max(_dims(mb)) < 3 * max(_dims(f)):
        return []
    keep = {id(u) for u in eff["glass"]}
    m = max(3.0, 1.5 * max(_dims(f)))
    lo, hi = (f[0][0] - m, f[0][1] - m), (f[1][0] + m, f[1][1] + m)
    zcut = f[0][2] + 0.5 * _dims(f)[2]
    inside = lambda c: all(f[0][i] - 0.05 <= c[i] <= f[1][i] + 0.05 for i in range(3))
    out = [u for u in units if id(u) not in keep and u["box"] and max(_dims(u["box"])) > 1.0
           and u["role"] in ("shell", "structure", "equipment") and not inside(sa._centre(u["box"]))
           and u["box"][1][2] > zcut and u["box"][0][0] < hi[0] and u["box"][1][0] > lo[0]
           and u["box"][0][1] < hi[1] and u["box"][1][1] > lo[1]]
    return sorted(out, key=lambda u: -u["box"][1][2])


def _build_order(units):
    order = []
    for r in ROLE_ORDER:
        grp = [u for u in units if u["role"] == r]
        grp.sort(key=lambda u: (round(u["box"][0][2], 1), u["box"][0][0], u["box"][0][1]))
        order.append((r, grp))
    return order


def _legend(streams):
    return [k for k in ("feed", "permeate", "reject", "water", "air") if any(s["svc"] == k for s in streams)]


# ------------------------------------------------------------------ one system
def animate_system(asm, kind=None, out_dir=None, log=print, fps=15, size=(1280, 720), local=True):
    kind = kind or cat.kind_of(asm)
    label, _eff, run_label = KINDS.get(kind, KINDS[None])

    def body(app, doc, path, folder, name, tops, units, mb, saved):
        say = log
        say(f"{label}: " + ", ".join(f"{sum(u['role'] == r for u in units)} {r}" for r in ROLE_ORDER))
        eff = effect(kind, units, mb, fps)
        make_stream_files(app, os.path.join(folder, "flow"), eff["streams"], say)
        doc.Activate()
        movie = Movie(app, doc, folder, name, fps, size, say)
        movie.mode, movie.legend = "system", _legend(eff["streams"])
        K = dict(b0=_view(mb, -20, 30, 1.15), b1=_view(mb, 60, 24, 1.0), wide=_view(mb, 35, 26),
                 near=_view(eff["focus"], 20, 18, 0.75, floor=1.2), near2=_view(eff["focus"], 95, 22, 0.8, floor=1.2))
        for u in units:
            u["obj"].Visible = False
        movie.cam.put(K["b0"])
        plan = [(r, b) for r, grp in _build_order(units) for b in sa._batches(grp, ROLE_FRAMES[r]) + [None] * (2 if grp else 0)]
        total, k, seen = len(plan) + 8, 0, set()
        for _ in range(8):
            k += 1
            movie.frame(sa.Cam.mix(K["b0"], K["b1"], k / total))
        for r, b in plan:
            if r not in seen:
                seen.add(r)
                movie.chapter(CHAPTER_ROLE[r])
            for u in b or []:
                try:
                    u["obj"].Visible = True
                except Exception:
                    pass
            k += 1
            movie.frame(sa.Cam.mix(K["b0"], K["b1"], k / total))
        movie.fly(K["b1"], K["wide"], 1.0)
        # ---- running
        _place_streams(doc, movie, eff["streams"], saved)
        _glass(doc, eff["glass"], saved)
        for units_, c, ax, rps in eff["spin"]:
            sp = Spinner(units_, c, ax, rps, fps, say)
            saved["spinners"].append(sp)
            movie.spinners.append(sp)
        movie.chapter(run_label)
        lid = _lid(units, eff, mb)                    # CTS MBR tanks under the filtration building: lift it off
        if lid:
            say(f"cutaway: {len(lid)} pieces round the {label} lifted off for the close-up")

        def go(i, n):
            _start(movie.streams[:int(math.ceil((i + 1) / n * len(movie.streams)))])
            _show(lid[int(i / n * len(lid)):int((i + 1) / n * len(lid))], False)
        movie.fly(K["wide"], K["near"], 4.0, go)
        movie.fly(K["near"], K["near"][:4] + (K["near"][4] + 0.25, K["near"][5]), 3.0)
        movie.fly(K["near"][:4] + (K["near"][4] + 0.25, K["near"][5]), K["near2"], 4.0)
        movie.chapter(f"{label} - complete")
        w = K["wide"][:3] + (K["wide"][3] * 1.1,) + K["wide"][4:]
        movie.fly(K["near2"], w, 2.5)

        def back(i, n):                               # back on once the camera is out wide, not while it is close
            k = max(1, n // 5)
            if i < k:
                _show(lid[int(i / k * len(lid)):int((i + 1) / k * len(lid))], True)
        movie.fly(w, w[:4] + (w[4] + 2 * math.pi, w[5]), 8.0, back)
        return movie

    log(f"{label} animation of {os.path.basename(asm)}")
    return _run(asm, out_dir, log, fps, size, body, local)


# ------------------------------------------------------------------ whole plant
def _name_kind(text):
    stem = re.sub(r":\d+$", "", os.path.splitext(os.path.basename(text))[0])
    k = cat.kind_of(stem)
    if k:
        return k
    for k, rx in PLANT_KINDS:
        if re.search(rx, stem, re.I):
            return k
    return None


def _plant_kind(u):
    """system type of a top-level occurrence: its own name, else what its children are called (WTT-0871-1100 is
    numbers only; its child WTT-0871-SF-1100-00-00 says sand filter)"""
    k = _name_kind(u["file"]) or _name_kind(u["name"])
    if k or not u["asm"]:
        return k
    votes = {}
    try:
        subs = u["obj"].SubOccurrences
        for i in range(1, min(subs.Count, 40) + 1):
            kk = _name_kind(str(se.dyn(subs.Item(i)).SubOccurrenceFileName))
            if kk and kk != "civil":
                votes[kk] = votes.get(kk, 0) + 1
    except Exception:
        pass
    return max(votes, key=votes.get) if votes else None


def _robust_box(units):
    """box of the pieces' centres between the 5th and 95th percentile, padded by a typical piece size - one part
    placed 40 m away (WTT-0871-1300-08: 32 x 44 m) must not pull the camera out of the plant"""
    boxes = [u["box"] for u in units if u["box"]]
    if len(boxes) < 6:
        return sa._union(boxes)
    cs = [sa._centre(b) for b in boxes]
    pad = sorted(max(_dims(b)) for b in boxes)[len(boxes) // 2] / 2
    lo, hi = [], []
    for i in range(3):
        v = sorted(c[i] for c in cs)
        lo.append(v[int(0.05 * (len(v) - 1))] - pad)
        hi.append(v[int(0.95 * (len(v) - 1))] + pad)
    full = sa._union(boxes)
    return (tuple(max(lo[i], full[0][i]) for i in range(3)), tuple(min(hi[i], full[1][i]) for i in range(3)))


def _cutaway(setting, proc):
    """setting pieces standing more than 1.5 m above the process floor in or round the process area (walls, roofs,
    columns) - floors, roads and grass stay; highest first so the roof lifts before the walls"""
    dx, dy = proc[1][0] - proc[0][0], proc[1][1] - proc[0][1]
    m = max(6.0, 0.3 * max(dx, dy))
    lo, hi = (proc[0][0] - m, proc[0][1] - m), (proc[1][0] + m, proc[1][1] + m)
    c = sa._centre(proc)

    def ground(b):                                    # the site base / slab the whole process area stands on
        return (b[0][0] <= c[0] <= b[1][0] and b[0][1] <= c[1] <= b[1][1]
                and _dims(b)[0] * _dims(b)[1] > 2 * max(1.0, dx * dy))
    cut = [u for u in setting if u["box"] and u["box"][1][2] > proc[0][2] + 1.5 and not ground(u["box"])
           and u["box"][0][0] < hi[0] and u["box"][1][0] > lo[0] and u["box"][0][1] < hi[1] and u["box"][1][1] > lo[1]]
    return sorted(cut, key=lambda u: -u["box"][1][2])


def animate_plant(asm, out_dir=None, log=print, fps=15, size=(1280, 720), local=True, extra=None):
    """overall assembly: each top-level sub-assembly is a system (typed by its name or its children's), built and run
    in process order; the civil / general layout is the site shown first and last.  extra: separate system models
    added for the run (see _add_extra)"""
    kinds = {}

    def kind(t):
        if t["top"] not in kinds:
            kinds[t["top"]] = _plant_kind(t)
        return kinds[t["top"]]

    def body(app, doc, path, folder, name, tops, units, mb, saved):
        say = log
        systems = []
        for t in tops:
            mine = [u for u in units if u["top"] == t["top"]]
            if mine:
                systems.append(dict(top=t, kind=kind(t), units=mine, box=_robust_box(mine), name=re.sub(r"\.asm:\d+$|:\d+$", "", t["name"])))
        civil = [s for s in systems if s["kind"] == "civil"]
        seq = [s for s in systems if s["kind"] in KINDS and s["kind"]]
        loose = [s for s in systems if not s["kind"]]
        for s in loose:                               # e.g. WTT-0871-300-FEED: goes with the nearest system
            near = min(seq, key=lambda q: math.dist(sa._centre(q["box"]), sa._centre(s["box"])), default=None)
            if near and math.dist(sa._centre(near["box"]), sa._centre(s["box"])) < 8 + max(_dims(near["box"])):
                near["units"] += s["units"]
            else:
                civil.append(s)
        if not seq:                                   # nothing typed: every top-level unit is a system
            seq, civil = [s for s in loose], []
        same = {}                                     # copies of one model (Sachin: 4 x WTT-0528-300 RO skids) = one chapter
        for s in list(seq):
            key = (s["kind"], os.path.basename(s["top"]["file"]).lower())
            if key in same:
                first = same[key]
                first["units"] += s["units"]
                first["box"] = sa._union([first["box"], s["box"]])
                first["copies"] = first.get("copies", 1) + 1
                seq.remove(s)
            else:
                same[key] = s
        for s in seq:
            if s.get("copies"):
                s["name"] = re.sub(r"\.asm$", "", re.sub(r":\d+$", "", s["top"]["name"]), flags=re.I) + f" x {s['copies']}"
        seq.sort(key=lambda s: (PROCESS_ORDER.index(s["kind"]), sa._centre(s["box"])[0]))
        setting = [u for s in civil for u in s["units"]]
        proc = sa._union([s["box"] for s in seq]) or mb
        site = sa._union([_robust_box(s["units"]) for s in civil] + [proc]) if civil else proc
        say("plant: " + " > ".join(f"{KINDS.get(s['kind'], KINDS[None])[0]} ({s['name']})" for s in seq)
            + f"; setting {len(setting)} pieces" + (" (civil / site)" if civil else ""))
        effects = {id(s): effect(s["kind"], s["units"], s["box"], fps) for s in seq}
        links = []                                    # water from one system to the next, along the floor
        floor = proc[0][2] + 0.25
        for a_, b_ in zip(seq, seq[1:]):
            pa, pb = sa._centre(a_["box"]), sa._centre(b_["box"])
            mid = (pb[0], pa[1], floor)
            for p, q in (((pa[0], pa[1], floor), mid), (mid, (pb[0], pb[1], floor))):
                s = _stream("water", p, q, 0.0, 0.06, 0.03, 0.4, 3, 1.2 / fps)
                if s:
                    s["to"] = id(b_)
                    links.append(s)
        all_streams = [s for e in effects.values() for s in e["streams"]] + links
        make_stream_files(app, os.path.join(folder, "flow"), all_streams, say)
        doc.Activate()
        movie = Movie(app, doc, folder, name, fps, size, say)
        movie.mode, movie.legend = "plant", _legend(all_streams)
        movie.systems = [dict(kind=s["kind"], label=KINDS.get(s["kind"], KINDS[None])[0], name=s["name"]) for s in seq]
        for u in units:
            u["obj"].Visible = False
        wide = _view(proc, 35, 30, 1.0)
        top = _view(site, -25, 48, 1.0)
        movie.cam.put(top)
        if setting:
            movie.chapter("Plant site")
            batches = sa._batches(setting, int(fps * 2.5))
            for b in batches:
                for u in b:
                    u["obj"].Visible = True
                movie.frame(sa.Cam.mix(top, top[:4] + (top[4] + 0.25, top[5]), movie.n / max(1, len(batches))))
            top = movie.cam.st
        cut = _cutaway(setting, proc)                 # walls / roofs round the systems hid every system in WTT-0871
        if cut:
            say(f"cutaway: {len(cut)} building pieces round the process area hidden while the systems run")

        def lift(j, n):
            for u in cut[int(j / n * len(cut)):int((j + 1) / n * len(cut))]:
                try:
                    u["obj"].Visible = False
                except Exception:
                    pass
        movie.fly(top, wide, 3.0, lift)
        _place_streams(doc, movie, all_streams, saved)
        cur = wide
        for i, s in enumerate(seq, 1):
            e = effects[id(s)]
            label = KINDS.get(s["kind"], KINDS[None])[0]
            movie.chapter(f"{i}. {label} - {s['name']}")
            # the vessels / tower / tank, not the whole box: SF 1100's long pipe runs made it a dot
            near = _view(e["focus"] or s["box"], 25 + 20 * (i % 3), 24, 1.3, floor=2.0)
            batches = [b for r, grp in _build_order(s["units"]) for b in sa._batches(grp, max(1, ROLE_FRAMES[r] // 3))]

            def build(j, n, batches=batches):
                for b in batches[int(j / n * len(batches)):int((j + 1) / n * len(batches))]:
                    for u in b:
                        u["obj"].Visible = True
            movie.fly(cur, near, 2.5, build)
            for u in s["units"]:
                u["obj"].Visible = True
            _glass(doc, e["glass"], saved)
            for units_, c, ax, rps in e["spin"]:
                sp = Spinner(units_, c, ax, rps, fps, say)
                saved["spinners"].append(sp)
                movie.spinners.append(sp)
            _start(e["streams"] + [l_ for l_ in links if l_["to"] == id(s)])
            if s["kind"]:
                movie.chapter(f"{i}. {KINDS[s['kind']][2]}")
            movie.fly(near, near[:4] + (near[4] + 0.35, near[5]), 2.5)
            cur = movie.cam.st
        movie.chapter("Whole plant in operation")
        w = wide[:3] + (wide[3] * 1.08,) + wide[4:]
        movie.fly(cur, w, 2.5)
        movie.fly(w, w[:4] + (w[4] + 2 * math.pi, w[5]), 10.0)
        if setting:
            movie.chapter("Plant site")

            def back(j, n):
                for u in cut[int(j / n * len(cut)):int((j + 1) / n * len(cut))]:
                    try:
                        u["obj"].Visible = True
                    except Exception:
                        pass
            movie.fly(movie.cam.st, top, 3.0, back)
            movie.fly(top, top[:4] + (top[4] + 0.3, top[5]), 2.0)
        return movie

    log(f"whole-plant animation of {os.path.basename(asm)}")
    return _run(asm, out_dir, log, fps, size, body, local, prefix="PLANT ", later=lambda t: kind(t) == "civil", extra=extra)


def compose_plant(paths, out=None, log=print, gap=2.5):
    """a plant assembly made from separate system assemblies, side by side in process order along X (local copies);
    saved under AI-DESIGNS\\ANIMATIONS\\_plants - returns its path for animate_plant"""
    app = se.connect()
    items = sorted(((cat.kind_of(p), p) for p in paths), key=lambda kp: PROCESS_ORDER.index(kp[0] if kp[0] in PROCESS_ORDER else None))
    out = out or os.path.join(OUT_ROOT, "_plants", f"PLANT-{time.strftime('%Y%m%d-%H%M%S')}.asm")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    doc = app.Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])
    x = 0.0
    for kind, p in items:
        lp = local_copy(p, log)
        log(f"placing {KINDS.get(kind, KINDS[None])[0]}: {os.path.basename(p)}")
        occ = doc.Occurrences.AddWithTransform(lp, 0, 0, 0, 0, 0, 0)
        lo, hi = se.dyn(occ).GetRangeBox()
        occ.Move(x - lo[0], -(lo[1] + hi[1]) / 2, -lo[2])
        x += (hi[0] - lo[0]) + gap
    se.save_as_retry(doc, out)
    log(f"plant assembly {out}")
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["system", "plant"])
    ap.add_argument("asm", nargs="+")
    ap.add_argument("--kind", choices=[k for k in KINDS if k])
    ap.add_argument("--compose", action="store_true", help="plant: the paths are separate system assemblies")
    ap.add_argument("--fps", type=int, default=15)
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--no-local", action="store_true", help="open in place on the share (slow)")
    ap.add_argument("--extra", action="append", default=[], metavar="ASM[@DX,DY,DZ]",
                    help="plant: a separate system model added to the overall for the run (offset in metres)")
    ap.add_argument("--out")
    a = ap.parse_args()
    size = tuple(int(v) for v in a.size.lower().split("x"))
    if a.mode == "system":
        r = animate_system(a.asm[0], a.kind, out_dir=a.out, fps=a.fps, size=size, local=not a.no_local)
    else:
        asm = compose_plant(a.asm) if a.compose or len(a.asm) > 1 else a.asm[0]
        extra = []
        for e in a.extra:
            p, _, off = e.rpartition("@") if re.search(r"@-?[\d.]+,-?[\d.]+,-?[\d.]+$", e) else (e, "", "0,0,0")
            extra.append((p, tuple(float(v) for v in off.split(","))))
        r = animate_plant(asm, out_dir=a.out, fps=a.fps, size=size, local=not a.no_local, extra=extra)
    print(json.dumps({k: r[k] for k in ("frames", "wmv", "chapters", "streams", "dots", "out_dir")}, indent=1))


if __name__ == "__main__":
    main()
