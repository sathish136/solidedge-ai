"""Gap audit of the OPEN assembly in Solid Edge (independent of the builder's own geometry): every straight pipe part's two ends
(from its range box) must be touched by another part's box (expanded by TOL). Prints the ends that meet nothing.

    python -I live_gaps.py [top-name-prefix]
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402

TOL = 0.006
PREFIX = (sys.argv[1] if len(sys.argv) > 1 else "WTT-0774-RO-000-00").upper()
SKIP = ("PROTEC", "SQT_", "RT_", "LADDER", "BASE_PLATE", "SADDLE", "STRAP", "LIFTING", "CLAMP", "ANCHOR", "THREADED_ROD",
        "HEX", "WASHER", "NUT", "PERMEATE_HOSE", "STANCHION", "SQ_TUBE", "SQ TUBE", "REC_TUBE", "L-ANGLE", "CONTROL_PANEL")


def audit(top):
    """Return [(group, part, end_xyz)] for every straight pipe end in `top` that no other part touches."""
    boxes = []        # (lo, hi, name, path)
    pipes = []        # (lo, hi, name, path)

    def walk(occs, path, depth):
        for i in range(1, occs.Count + 1):
            o = occs.Item(i)
            nm = o.Name
            up = nm.upper()
            try:
                is_sub = bool(o.Subassembly)
            except Exception:
                is_sub = False
            if is_sub and depth < 3 and not up.startswith("PI-PT") and not up.startswith("PI-(") and "SAMPLE" not in up:
                try:
                    walk(o.SubOccurrences, path + "/" + nm, depth + 1)
                    continue
                except Exception:
                    pass
            try:
                lo, hi = o.GetRangeBox()
            except Exception:
                continue
            if any(k in up for k in SKIP):
                continue
            rec = (tuple(lo), tuple(hi), nm, path)
            boxes.append(rec)
            if re.match(r"PIPE_ASME_SS316L_SCH(05|10)_DN\d+_L\d+\.PAR", up):
                pipes.append(rec)
    walk(top.Occurrences, "", 0)
    gaps = []
    for lo, hi, nm, path in pipes:
        ext = [hi[k] - lo[k] for k in range(3)]
        k = max(range(3), key=lambda q: ext[q])
        if ext[k] < 1.6 * max(ext[q] for q in range(3) if q != k):
            continue                                        # not axis-aligned (or very short): skip
        c = [(lo[q] + hi[q]) / 2 for q in range(3)]
        for sgn in (-1, 1):
            e = list(c)
            e[k] = hi[k] if sgn > 0 else lo[k]
            hit = None
            for lo2, hi2, nm2, path2 in boxes:
                if nm2 == nm and path2 == path:
                    continue
                if all(lo2[q] - TOL <= e[q] <= hi2[q] + TOL for q in range(3)):
                    hit = nm2
                    break
            if hit is None:
                gaps.append((path.split("/")[-1][:28], nm, [round(v, 3) for v in e]))
    dump = os.environ.get("LIVE_DUMP")
    if dump:
        import json
        json.dump([dict(lo=list(lo), hi=list(hi), name=nm, path=path) for lo, hi, nm, path in boxes], open(dump, "w"))
    return len(pipes), gaps


def main():
    app = se.connect()
    top = None
    for i in range(1, app.Documents.Count + 1):
        if app.Documents.Item(i).Name.upper().startswith(PREFIX):
            top = app.Documents.Item(i)
    if top is None:
        sys.exit(f"{PREFIX} is not open")
    n, gaps = audit(top)
    print(f"LIVE GAP AUDIT: {n} straight pipes checked, {len(gaps)} open ends")
    for g in gaps:
        print("  OPEN", g)
    return 1 if gaps else 0


if __name__ == "__main__":
    sys.exit(main())
