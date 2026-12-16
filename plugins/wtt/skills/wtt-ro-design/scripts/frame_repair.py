"""Native-frame repair pass (06-11-2026): when the Solid Edge frame engine refused a member during a build, the builder placed a
generated bar (SQT_/RT_ part, solid). This pass opens the frame group (in the running session) and replaces every generated bar
by a native structural frame member of WTT's library section along the same line, verifying the member by file + box.

    repair_group(path) -> (replaced, left)
"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402

LIBF = r"\\10.15.5.57\Design share\WTT-SE NEW LIBRARY\SS316\FRAMES"
SEC = {"50X50X3": os.path.join(LIBF, "SQUARE TUBE", "SQ_TUBE_50X50X3MM_SS316.par"),
       "30X30X3": os.path.join(LIBF, "SQUARE TUBE", "SQ_TUBE_30X30X3MM_SS316.par"),
       "80X80X3": os.path.join(LIBF, "SQUARE TUBE", "SQ_TUBE_80X80X3MM_SS316.par"),
       "50X30X3": os.path.join(LIBF, "RECTANGLE TUBE", "REC_TUBE_50X30X3MM_SS316.par"),
       "60X40X3": os.path.join(LIBF, "RECTANGLE TUBE", "REC_TUBE_60X40X3MM_SS316.par")}


def _doc(app, path):
    for i in range(1, app.Documents.Count + 1):
        if app.Documents.Item(i).FullName.lower() == path.lower():
            return app.Documents.Item(i)
    return app.Documents.Open(path)


def repair_group(path, log=print):
    app = se.connect()
    d = _doc(app, path)
    if d.ReadOnly:
        raise RuntimeError("frame group opened read-only")
    targets = []
    for i in range(1, d.Occurrences.Count + 1):
        o = d.Occurrences.Item(i)
        fn = os.path.basename(o.OccurrenceFileName).upper()
        m = re.match(r"(?:SQT|RT)_(\d+)X(\d+)X(\d+)_(?:FLAT_)?SS316_L(\d{4})", fn)
        if m:
            targets.append((o, f"{m.group(1)}X{m.group(2)}X{m.group(3)}", int(m.group(4)) / 1000.0))
    if not targets:
        return 0, 0
    sk = d.Sketches3D.Add()
    done, left = 0, 0
    for attempt in (1, 2):
        rest = []
        for occ, sec, L in targets:
            if sec not in SEC or not os.path.exists(SEC[sec]):
                rest.append((occ, sec, L))
                continue
            M = occ.GetMatrix()
            org = occ.GetOrigin()
            cand = [(M[4], M[5], M[6]), (M[1], M[5], M[9])]
            dvec = next((c for c in cand if abs(math.sqrt(sum(v * v for v in c)) - 1) < 1e-3), None)
            if dvec is None:
                rest.append((occ, sec, L))
                continue
            a = tuple(org)
            b = tuple(org[k] + dvec[k] * L for k in range(3))
            lo0, hi0 = occ.GetRangeBox()
            n0 = d.Occurrences.Count
            line = sk.Lines3D.Add(*a, *b)
            try:
                d.StructuralFrames.AddByOrientation(SEC[sec], "", 1, [line])
            except Exception as ex:
                try:
                    line.Delete()
                except Exception:
                    pass
                log(f"  frame repair: {sec} L{L*1000:.0f} refused ({str(ex)[:50]})")
                rest.append((occ, sec, L))
                continue
            new = None
            for i in range(d.Occurrences.Count, 0, -1):
                q = d.Occurrences.Item(i)
                if sec in q.OccurrenceFileName.upper().replace("MM", ""):
                    lo1, hi1 = q.GetRangeBox()
                    if all(lo1[k] - 0.04 <= lo0[k] + 0.001 and hi1[k] + 0.04 >= hi0[k] - 0.001 for k in range(3)) and \
                       all(abs(((lo1[k] + hi1[k]) - (lo0[k] + hi0[k])) / 2) < 0.03 for k in range(3)):
                        new = q
                        break
            if new is None or d.Occurrences.Count != n0 + 1:
                log(f"  frame repair: {sec} L{L*1000:.0f} member not verified - generated bar kept")
                rest.append((occ, sec, L))
                continue
            occ.Delete()
            done += 1
        if not rest:
            break
        if attempt == 1 and rest:
            try:
                d.Save()                      # a save clears the engine state after a refusal
            except Exception:
                pass
            sk = d.Sketches3D.Add()
            targets = rest
    left = len(rest)
    try:
        for i in range(d.Sketches3D.Count, 0, -1):
            s_ = d.Sketches3D.Item(i)
            if s_.Lines3D.Count == 0:
                s_.Delete()
    except Exception:
        pass
    d.Save()
    log(f"  frame repair: {done} generated bars -> native members, {left} left, {d.Name} saved")
    return done, left


if __name__ == "__main__":
    print(repair_group(sys.argv[1]))
