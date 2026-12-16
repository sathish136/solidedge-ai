"""Catalogue of WTT system 3D assemblies on X: (\\\\10.15.5.55\\common-design) for the plant / system animation.

    python -I system_catalog.py scan  [--root X:\\]      # walk the share (parallel, ~25 min for ~62k assemblies)
    python -I system_catalog.py build                    # index csv -> cache/system_catalog.json
    python -I system_catalog.py list [kind]              # print the catalogue

System types the designers asked for: cooling tower, screener, MBR, CTS MBR, RO, UF, degasser, poly unit - plus
whole-plant (overall / layout / filtration) assemblies.  A type is read from the folder + file name; within each
folder only the top-looking assemblies are kept (WTT drawing numbers ...-00-00-00, GA / ASSY / MAIN / FINAL /
OVERALL, or the biggest assembly of the folder); STEP-conversion artefacts (x.asm0.asm), trash / old / backup
folders and hardware sub-assemblies (valves, spools, clamps ...) are dropped, and copies of the same file in other
folders (e.g. the electrical team's pack-and-go) are merged, newest first.
"""
import csv
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(os.path.dirname(HERE), "cache")
INDEX_CSV = os.path.join(CACHE, "x_asm_index.csv")
CATALOG = os.path.join(CACHE, "system_catalog.json")
ROOT = "X:\\"

KINDS = {   # key: (label, regex over folder + file name) - first match wins, so CTS MBR before MBR
    "cts_mbr": ("CTS MBR", r"CTS[\s_-]*MBR|CERAMIC.{0,20}MBR"),
    "cooling_tower": ("Cooling tower", r"COOLING[\s_-]*TOWER|WTT-CT-\d|\bC\.?T[\s_-]\d{3}"),
    "screener": ("Screener", r"SCREENER|ROTARY BRUSH|\bRBS\b|WTT-RBS|DRUM SCREEN|BAR SCREEN"),
    "degasser": ("Degasser", r"DEGAS|DE-GAS|\bDGT\b"),
    "poly_unit": ("Poly unit", r"POLY[\s_-]*(UNIT|ELECTROLYTE|DOSING|PREP)|POLYUNIT|AGITATOR"),
    "mbr": ("MBR", r"\bMBR\b|MBR[\s_-]|MEMBRANE BIO|-900-00-00-00"),
    "uf": ("UF", r"\bUF\b|UF[\s_-]SKID|ULTRA[\s_-]*FILT|-1200-00-00-00"),
    "ro": ("RO", r"\bRO\b|\bRRO\b|REVERSE OSMOSIS|RO[\s_-]?SKID|MINI RO|RO90|WTT-DMR|REJECT RO|\bNF\b|-300-00-00-00"),
}
OTHER = re.compile(r"FLOCCULAT|CLARIFIER|LAMELLA|\bDAF\b|BELT ?PRESS|SCREW ?PRESS|SAND FILTER|CARBON FILTER|\bMGF\b|\bACF\b|"
                   r"BAG FILTER|SOFTENER|THICKENER|DOSING SYSTEM|CIP\b|BLOWER", re.I)
PLANT = re.compile(r"OVERALL|GENERAL LAYOUT|PLANT LAYOUT|FINAL BUILDING|FILTRATION|-000-00-00-00|\bLAYOUT\b|WHOLE PLANT", re.I)
PRIME = {"poly_unit": r"POLY[\s_-]*UNIT|POLYUNIT|POLY[\s_-]*(PREP|DOSING)"}   # ranks first within its type
LABELS = {k: v[0] for k, v in KINDS.items()} | {"plant": "Whole plant"}
TOP = re.compile(r"-0{2,3}-00-00(-00)?\b|\.00\.00\.00|-00-00-00|\bGA\b|ASSEMBLY|ASSY|\bMAIN\b|OVERALL|LAYOUT|FINAL|FULL", re.I)
HARDWARE = re.compile(r"VALVE|PC-DN|CLAMP|ANCHOR|GAUGE|FLOW ?METER|TRANSMITTER|BOLT|\bNUT\b|WASHER|ELBOW|\bTEE\b|FLANGE|"
                      r"REDUCER|SPOOL|M\d+X\d|SUPPORT|NOZZLE|HOSE|\bLEG\b|NESTING|MANHOLE|SAMPLING|DOSING POINT|"
                      r"STATIC_MIX|CABLE|TRAY|POWER|LADDER|HANDRAIL|DEFAULT-\d|_ASM_\d|PROPELLER|SHAFT|BLADE", re.I)
PART_WORDS = re.compile(r"PUMP|PLATE|COVER|PANEL|PIPE|LINE|BRACKET|FRAME|BASE|STAND|DOOR|MOTOR|DRIVE|GEAR|_MIR|HEADER|"
                        r"DISTRIBUT|LOUVER|FILL|CASING|SHEET|PUDDLE|FAN|BLADE", re.I)
SKIP_DIR = re.compile(r"\\(TRASH|OLD|BACKUP|BACK UP|DELETE|NESTING|TEMP WORKS)\b|\\Libary Standard Parts|\\LIBRARY STANDARD|"
                      r"\\SE LIBRARIES|\\STEP FILES?\\|\\IMAGE\\|\\solid ?edge update", re.I)
STEP_ARTEFACT = re.compile(r"\.asm\d*\.asm$|\.asm\d+$|_\d\.asm$", re.I)


# ------------------------------------------------------------------ scan
def scan(root=ROOT, out=INDEX_CSV, log=print, threads=24):
    """walk the share for *.asm (parallel over the second folder level); writes path,size,mtime"""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    lock = threading.Lock()
    tmp = out + ".part"
    f = open(tmp, "w", newline="", encoding="utf-8")
    w = csv.writer(f)
    w.writerow(["path", "size", "mtime"])
    n = [0]

    def put(rows):
        with lock:
            w.writerows(rows)
            n[0] += len(rows)

    def row(e):
        st = e.stat()
        return e.path, st.st_size, time.strftime("%Y-%m-%d", time.localtime(st.st_mtime))

    def walk(d):
        stack = [d]
        while stack:
            cur = stack.pop()
            try:
                entries = list(os.scandir(cur))
            except OSError:
                continue
            rows = []
            for e in entries:
                try:
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    elif e.name.lower().endswith(".asm"):
                        rows.append(row(e))
                except OSError:
                    pass
            if rows:
                put(rows)

    t0 = time.time()
    tops = []
    for e in os.scandir(root):
        try:
            if e.is_dir():
                for s in os.scandir(e.path):
                    if s.is_dir():
                        tops.append(s.path)
                    elif s.name.lower().endswith(".asm"):
                        put([row(s)])
            elif e.name.lower().endswith(".asm"):
                put([row(e)])
        except OSError:
            pass
    with ThreadPoolExecutor(threads) as ex:
        list(ex.map(walk, tops))
    f.close()
    os.replace(tmp, out)
    log(f"{n[0]} assemblies on {root} in {time.time() - t0:.0f} s -> {out}")
    return out


# ------------------------------------------------------------------ classify
def kind_of(text):
    """system type of a name, or None; for a path the file name decides first, then the folders nearest first"""
    for part in reversed(re.split(r"[\\/]", text)):
        t = re.sub(r"\.asm$", "", part, flags=re.I).upper()
        for k, (_label, rx) in KINDS.items():
            if re.search(rx, t, re.I):
                return k
        if OTHER.search(t):                           # named as some other unit: not one of ours
            return None
    return None


def project_of(path):
    m = re.search(r"WTT[-_ ]?(\d{4})", path, re.I)
    if m:
        return f"WTT-{m.group(1)}"
    m = re.search(r"WTT-(RBS|CT|DMR|RO|AGT)-?\w*", path, re.I)
    return m.group(0).upper() if m else "standard"


def build(index=INDEX_CSV, out=CATALOG, log=print, per_kind=60):
    rows = list(csv.DictReader(open(index, encoding="utf-8")))
    by_dir = {}
    for r in rows:
        p = r["path"].replace("\\\\", "\\")
        if SKIP_DIR.search(p) or STEP_ARTEFACT.search(p):
            continue
        by_dir.setdefault(os.path.dirname(p), []).append(dict(path=p, size=int(r["size"] or 0), mtime=r["mtime"]))
    picked = []
    for d, files in by_dir.items():
        files = [f for f in files if not HARDWARE.search(os.path.basename(f["path"]))]
        if not files:
            continue
        biggest = max(files, key=lambda f: f["size"])
        for f in files:
            stem = os.path.splitext(os.path.basename(f["path"]))[0]
            named = (kind_of(stem) and not re.search(r"\d{2,4}-\d{2}-\d{2}", stem)    # WTT-STD-POLYUNIT_ASM, not -01-00-00
                     and not PART_WORDS.search(stem))
            if not (TOP.search(stem) or f is biggest or named):
                continue
            if f["size"] < 150_000:                   # a few parts only: not a system
                continue
            kind = "plant" if PLANT.search(stem) and f["size"] > 3_000_000 else kind_of(f["path"])
            if not kind:
                continue
            picked.append(dict(f, kind=kind, name=stem, project=project_of(f["path"]),
                               owner=f["path"][3:].split("\\", 1)[0], size_mb=round(f["size"] / 1e6, 1)))
    # merge copies (same file name + size), newest first
    seen, out_rows = {}, []
    for f in sorted(picked, key=lambda f: f["mtime"], reverse=True):
        key = (os.path.basename(f["path"]).upper(), f["size"] // 4096)
        if key in seen:
            seen[key]["copies"] += 1
            continue
        f["copies"] = 1
        seen[key] = f
        out_rows.append(f)
    cat = {}
    for f in out_rows:
        cat.setdefault(f["kind"], []).append({k: f[k] for k in ("name", "path", "project", "owner", "mtime", "size_mb", "copies")})
    for k in cat:                                     # the type in its own name first (POLYUNIT before an agitator drive)
        cat[k] = sorted(cat[k], key=lambda f: not re.search(PRIME.get(k, "$^"), f["name"], re.I))[:per_kind]
    data = dict(generated=time.strftime("%Y-%m-%d %H:%M"), root=ROOT, assemblies=len(rows), labels=LABELS,
                systems={k: cat.get(k, []) for k in [*KINDS, "plant"]})
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    log(f"catalogue: " + ", ".join(f"{LABELS[k]} {len(v)}" for k, v in data["systems"].items()) + f" -> {out}")
    return data


def load():
    if not os.path.exists(CATALOG):
        if os.path.exists(INDEX_CSV):
            return build()
        return dict(generated=None, systems={}, labels=LABELS)
    with open(CATALOG, encoding="utf-8") as f:
        return json.load(f)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["scan", "build", "list"])
    ap.add_argument("kind", nargs="?")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--index", default=INDEX_CSV)
    a = ap.parse_args()
    if a.cmd == "scan":
        scan(a.root, a.index)
        build(a.index)
    elif a.cmd == "build":
        build(a.index)
    else:
        data = load()
        for k, lst in data["systems"].items():
            if a.kind and k != a.kind:
                continue
            print(f"\n== {LABELS.get(k, k)} ({len(lst)})")
            for f in lst[: 100 if a.kind else 8]:
                print(f"  {f['mtime']}  {f['project']:10s} {f['size_mb']:7.1f} MB  {f['path']}")


if __name__ == "__main__":
    main()
