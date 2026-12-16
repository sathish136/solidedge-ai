"""Piping options for MECH-Design > Piping design: pipes from the WTT library and the elbow that goes with each one.

The user picks the PIPE (material, schedule / standard, DN) and the elbow is selected from it automatically:
same material, same schedule, same DN, in the chosen radius (SR / LR) - user rule 17-11-2026.

Library roots on the design share (scanned, cached in cache/pipe_catalog.json; rescan with --rescan or the API):
  SE LIBRARIES\\SE PIPES\\...            PIPE_DN100_SS316L_SCH_10.par, PIPE_DN100_PVCU_ASME.par ...
  WTT-SE NEW LIBRARY\\...\\ELBOW\\...      ELBOW_ASME_SS316L_SR_SCH-10_DN100.par, elbow_pvcu_dn100_asme.par ...
Paths are stored relative to the share. SE PIPES parts run along +X (se_piping.Router axis=X).

    python -I pipe_catalog.py [--rescan]     # print the option list
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402  (SHARE only; no Solid Edge call here)

PIPES_REL = r"SE LIBRARIES\SE PIPES"
NEW_REL = r"WTT-SE NEW LIBRARY"
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache", "pipe_catalog.json")

# ASME B36.10 / B36.19 outside diameters (mm) by DN; walls (mm) for stainless schedules 5S / 10S / 40S
OD = {8: 13.7, 10: 17.1, 15: 21.3, 20: 26.7, 25: 33.4, 32: 42.2, 40: 48.3, 50: 60.3, 65: 73.0, 80: 88.9, 100: 114.3,
      125: 141.3, 150: 168.3, 200: 219.1, 250: 273.0, 300: 323.8, 350: 355.6, 400: 406.4}
WALL = {
    "SCH-05": {15: 1.65, 20: 1.65, 25: 1.65, 32: 1.65, 40: 1.65, 50: 1.65, 65: 2.11, 80: 2.11, 100: 2.11, 125: 2.77,
               150: 2.77, 200: 2.77, 250: 3.40, 300: 3.96, 350: 3.96},
    "SCH-10": {8: 1.24, 10: 1.65, 15: 2.11, 20: 2.11, 25: 2.77, 32: 2.77, 40: 2.77, 50: 2.77, 65: 3.05, 80: 3.05,
               100: 3.05, 125: 3.40, 150: 3.40, 200: 3.76, 250: 4.19, 300: 4.57, 350: 4.78},
    "SCH-40": {8: 1.73, 10: 2.31, 15: 2.77, 20: 2.87, 25: 3.38, 32: 3.56, 40: 3.68, 50: 3.91, 65: 5.16, 80: 5.49,
               100: 6.02, 125: 6.55, 150: 7.11, 200: 8.18, 250: 9.27, 300: 9.53, 350: 9.53},
    "SCH-80": {15: 3.73, 20: 3.91, 25: 4.55, 32: 4.85, 40: 5.08, 50: 5.54, 65: 7.01, 80: 7.62, 100: 8.56},
}
# plastic pipe material in the SE PIPES file name -> (display, elbow folder material key)
PLASTIC = {"PVCU": ("PVC-U", "PVCU"), "CPVC": ("C-PVC", "C-PVC"), "PVDF": ("PVDF", "PVDF"), "PPH": ("PP-H", "PPH")}

_DN = re.compile(r"(?i)DN[ _-]?(\d{1,3})(?!\d)")


def _dn(name):
    m = _DN.search(name)
    return int(m.group(1)) if m else None


def _sch(name):
    m = re.search(r"(?i)SCH[ _-]?(\d{1,2})", name)
    return f"SCH-{int(m.group(1)):02d}" if m else None


def _walk(root_rel, keep):
    root = se.share_path(root_rel)
    out = []
    for dp, _dirs, files in os.walk(root):
        for f in files:
            if f.lower().endswith(".par") and keep(dp, f):
                out.append(os.path.relpath(os.path.join(dp, f), se.SHARE))
    return out


def parse_pipe(rel):
    """SE PIPES file -> dict(material, standard, dn) or None."""
    name = os.path.splitext(os.path.basename(rel))[0].upper()
    dn = _dn(name)
    if not dn or not name.startswith("PIPE_"):
        return None
    for mat in ("SS316L", "SS316", "SS304", "DUPLEX"):
        if f"_{mat}_" in name + "_":
            sch = _sch(name)
            return dict(family="SS", material=mat, standard=sch, dn=dn) if sch else None
    for key, (disp, _ek) in PLASTIC.items():
        if f"_{key}_" in name + "_":
            std = "EN" if name.endswith("_EN") else "ASME"
            return dict(family="PLASTIC", material=disp, standard=std, dn=dn, plastic=key)
    return None


def parse_elbow(rel):
    """Elbow file -> dict(material, standard, radius SR/LR, angle, dn) or None."""
    parts = rel.upper().replace("/", "\\").split("\\")
    name = os.path.splitext(parts[-1])[0]
    dn = _dn(name)
    if not dn:
        return None
    angle = 45 if "45" in re.sub(r"DN\d+", "", name) and "45DEG" in name.replace(" ", "") else 90
    folder = "\\".join(parts[:-1])
    if folder.startswith("WTT-SE NEW LIBRARY\\SS"):
        mat = parts[1]                                   # SS304 / SS316 / SS316L
        sch = _sch(parts[2]) if len(parts) > 2 else None
        radius = "LR" if "LONG RADIUS" in folder or "_LR_" in name else "SR"
        return dict(family="SS", material=mat, standard=sch, radius=radius, angle=angle, dn=dn)
    for key, (disp, ek) in PLASTIC.items():
        if f"\\{ek}\\" in "\\" + folder + "\\" or (ek == "PPH" and "\\PPH" in folder):
            sch80 = "SCH-80" in folder
            return dict(family="PLASTIC", material=disp, standard="ASME-SCH80" if sch80 else "ASME", radius="SR",
                        angle=angle, dn=dn, plastic=key)
    return None


def parse_new_pipe(rel):
    """WTT-SE NEW LIBRARY pipe (user procedure 18-11-2026: Piping Options browse pipes AND fittings in
    Z:\\WTT-SE NEW LIBRARY) -> (material, standard, dn) matching parse_pipe's keys, or None.
    SS:      <MAT>\\SCH-10\\PIPE\\PIPE_ASME_SS316L_SCH10_DN50.par   (runs along +Y, LL = length)
    plastic: PVCU\\PIPE\\PIPE_ASME_PVC-U_DN50.par"""
    parts = rel.upper().replace("/", "\\").split("\\")
    name = os.path.splitext(parts[-1])[0]
    dn = _dn(name)
    if not dn or not name.startswith("PIPE_") or "EMFM" in parts or "GROOVE PIPE" in parts:
        return None
    if parts[1].startswith("SS") and len(parts) > 2:
        sch = _sch(parts[2])
        return (parts[1], sch, dn) if sch else None
    for key, (disp, ek) in PLASTIC.items():
        if parts[1] == ek:
            return (disp, "ASME", dn)
    return None


def scan():
    pipes = _walk(PIPES_REL, lambda dp, f: True)
    elbows = _walk(NEW_REL, lambda dp, f: "\\ELBOW" in dp.upper())
    new_pipes = _walk(NEW_REL, lambda dp, f: dp.upper().endswith("\\PIPE") and f.upper().startswith("PIPE_"))
    return dict(scanned=time.strftime("%Y-%m-%d %H:%M"), pipes=pipes, elbows=elbows, new_pipes=new_pipes)


def load(rescan=False):
    if not rescan and os.path.exists(CACHE):
        with open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    data = scan()
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return data


def options(rescan=False):
    """Pipe choices that have at least one matching 90 deg elbow. Each: key, labels, pipe rel, elbows {SR, LR}."""
    data = load(rescan)
    if "new_pipes" not in data and not rescan:          # cache from before 18-11-2026
        data = load(True)
    newp = {}
    for rel in data.get("new_pipes", []):
        k = parse_new_pipe(rel)
        if k and k not in newp:
            newp[k] = rel
    elb = {}
    for rel in data["elbows"]:
        e = parse_elbow(rel)
        if e and e["angle"] == 90:
            k = (e["material"], e["standard"], e["dn"], e["radius"])
            # prefer the standard WTT name (ELBOW_ASME_..., elbow_<mat>_dn.._asme) over odd copies / "New folder"
            score = (0 if "NEW FOLDER" not in rel.upper() else 1, len(os.path.basename(rel)))
            if k not in elb or score < elb[k][0]:
                elb[k] = (score, rel)
    out, missing = [], []
    for rel in sorted(data["pipes"]):
        p = parse_pipe(rel)
        if not p:
            continue
        estd = p["standard"]          # SS: same schedule; plastic: ASME pipe -> ASME elbow, EN pipe -> none (OD differs)
        found = {r: elb[(p["material"], estd, p["dn"], r)][1] for r in ("SR", "LR") if (p["material"], estd, p["dn"], r) in elb}
        label = f"{p['material']} {p['standard']} DN{p['dn']}"
        if not found:
            missing.append(label)
            continue
        od = OD.get(p["dn"]) if p["standard"] != "EN" else None
        wall = WALL.get(p["standard"], {}).get(p["dn"]) if p["family"] == "SS" else None
        key = f"{p['material']}|{p['standard']}|{p['dn']}"
        out.append(dict(key=key, material=p["material"], standard=p["standard"], dn=p["dn"], label=label,
                        od=od, wall=wall, pipe=rel, elbows=found,
                        native_pipe=newp.get((p["material"], p["standard"], p["dn"]))))
    uniq = {}
    for o in out:                                         # one entry per key (first, i.e. sorted path, wins)
        uniq.setdefault(o["key"], o)
    return dict(scanned=data["scanned"], options=sorted(uniq.values(), key=lambda o: (o["material"], o["standard"], o["dn"])),
                no_elbow=sorted(set(missing)))


def get(key):
    for o in options()["options"]:
        if o["key"] == key:
            return o
    return None


if __name__ == "__main__":
    res = options(rescan="--rescan" in sys.argv)
    print("scanned", res["scanned"], "options", len(res["options"]), "pipes without elbow", len(res["no_elbow"]))
    for o in res["options"]:
        print(f"{o['label']:28s} OD {o['od']} wall {o['wall']}  elbows {sorted(o['elbows'])}  {os.path.basename(o['elbows'].get('SR') or o['elbows'].get('LR'))}")
    print("no elbow:", ", ".join(res["no_elbow"]))
