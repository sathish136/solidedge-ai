"""WTT-TEST-903 frame members (frame group edited in place, portal sketches + 3D runner sketch done):
3 SQ80 portal frames, 1 SQ80 runner frame, 1 REC 60x40x5 rail frame. Box points by trial on each section, scored
from the members' range boxes (outline x/z, y range per portal, rail top face on the rail line, 40 high).
08-12-2026 result: every score 0; rails rotation pi/2, trimmed between the posts automatically."""
import sys, time, math, traceback
sys.path.insert(0, r"C:\Users\Administrator\Documents\api\skid")
import pythoncom
from win32com.client import dynamic
import ro_skid_build06 as B
log = B.log
app = dynamic.Dispatch(pythoncom.GetActiveObject("SolidEdge.Application").QueryInterface(pythoncom.IID_IDispatch))
SQ = r"\\10.15.5.57\Design share\WTT-SE NEW LIBRARY\SS316\FRAMES\SQUARE TUBE\SQ_TUBE_80X80X3MM_SS316.par"
REC = r"\\10.15.5.57\Design share\WTT-SE NEW LIBRARY\SS316\FRAMES\RECTANGLE TUBE\REC_TUBE_60X40X5MM_SS316.par"
XL, XR, ZF, ZT = -270.0, 850.0, -501.0, 1212.0
RAILZ = [809.0, 499.0, 189.0, -121.0]
YR = {"CENTRE": (-40.0, 40.0), "FEED": (-2605.0, -2525.0), "REJECT": (2525.0, 2605.0)}
YRAIL = {"CENTRE": (-30.0, 30.0), "FEED": (-2605.0, -2545.0), "REJECT": (2545.0, 2605.0)}
try:
    f = app.ActiveDocument; log("doc", f.Name, app.ActiveEnvironment)
    F = f.StructuralFrames
    while F.Count: F.Delete(F.Item(1))
    lays = {f.Layouts.Item(i).Name: f.Layouts.Item(i) for i in range(1, f.Layouts.Count + 1)}
    def lines(nm):
        p = lays[nm].Profile
        return [p.Lines2d.Item(i) for i in range(1, p.Lines2d.Count + 1)]
    def members(fr):
        out = []
        for i in range(1, f.Occurrences.Count + 1):
            o = f.Occurrences.Item(i)
            try:
                if F.GetStructuralFrameByOccurrence(o).Name == fr.Name: out.append(o)
            except Exception: pass
        return out
    def box(o):
        lo, hi = o.GetRangeBox([0.0] * 3, [0.0] * 3); return [v * 1000 for v in lo] + [v * 1000 for v in hi]
    def ypen(b, yr): return max(0.0, yr[0] - b[1]) + max(0.0, b[4] - yr[1])
    def outline(b): return max(0.0, XL - b[0]) + max(0.0, b[3] - XR) + max(0.0, ZF - b[2]) + max(0.0, b[5] - ZT)
    def place(fr, cands, score, rot=0.0):
        n, secs = fr.GetSections()
        for sid in secs:
            best = None
            for (x, y) in cands:
                fr.SetRedefineSectionPlacement(sid, rot, x / 1000, y / 1000); f.UpdateAll()
                sc = score(fr)
                if best is None or sc < best[0]: best = (sc, x, y)
                if sc < 0.5: break
            fr.SetRedefineSectionPlacement(sid, rot, best[1] / 1000, best[2] / 1000); f.UpdateAll()
        return score(fr)
    C9 = [(0, 0), (40, 0), (-40, 0), (0, 40), (0, -40), (40, 40), (40, -40), (-40, 40), (-40, -40)]
    for nm in ("CENTRE", "FEED", "REJECT"):
        L = lines(f"PORTAL {nm}")[:4]                                  # posts, top, base
        fr = F.AddByOrientation(SQ, "", 4, L); f.UpdateAll()
        try: fr.Name = f"FRAME PORTAL {nm}"
        except Exception: pass
        sc = lambda frm, nm=nm: sum(outline(box(o)) + ypen(box(o), YR[nm]) for o in members(frm))
        s0 = sc(fr); s1 = place(fr, C9, sc)
        log(nm, "portal members", len(members(fr)), "score", round(s0), "->", round(s1), [[round(v) for v in box(o)] for o in members(fr)])
    sk = f.Sketches3D.Item(1); R = [sk.Lines3D.Item(i) for i in range(1, sk.Lines3D.Count + 1)]
    fr = F.AddByOrientation(SQ, "", len(R), R); f.UpdateAll()
    fr.SingleFrameForCollinearPaths = False; f.UpdateAll()
    try: fr.Name = "FRAME RUNNERS"
    except Exception: pass
    scr = lambda frm: sum(outline(box(o)) for o in members(frm))
    s0 = scr(fr); s1 = place(fr, [(0, 0), (40, 40), (40, -40), (-40, 40), (-40, -40)], scr)
    log("runners", len(members(fr)), "score", round(s0), "->", round(s1))
    rails = []
    for nm in ("CENTRE", "FEED", "REJECT"):
        rails += lines(f"PORTAL {nm}")[4:8]
    fr = F.AddByOrientation(REC, "", len(rails), rails); f.UpdateAll()
    try: fr.Name = "FRAME PV RAILS 60X40"
    except Exception: pass
    def railscore(frm):
        s = 0.0
        for o in members(frm):
            b = box(o); yc = (b[1] + b[4]) / 2
            nm = "FEED" if yc < -1000 else ("REJECT" if yc > 1000 else "CENTRE")
            zt = b[5]; s += min(abs(zt - z) for z in RAILZ) + (0 if abs((b[5] - b[2]) - 40) < 1 else 200) + ypen(b, YRAIL[nm])
        return s
    cands = [(x, y) for x in (0, 20, -20, 30, -30) for y in (0, 20, -20, 30, -30)]
    best = None
    for rot in (0.0, math.pi / 2):
        s1 = place(fr, cands, railscore, rot=rot)
        log("rails rot", round(rot, 3), "score", round(s1))
        if best is None or s1 < best[0]: best = (s1, rot)
        if s1 < 1: break
    if best[1] != rot: place(fr, cands, railscore, rot=best[1])
    log("rails members", len(members(fr)), "score", round(railscore(fr)), [[round(v) for v in box(o)] for o in members(fr)])
    log("frames", [F.Item(i).Name for i in range(1, F.Count + 1)])
    f.Save(); log("FRAMES DONE")
except Exception:
    traceback.print_exc()
