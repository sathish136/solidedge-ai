# Build WTT valve / instrument SET assemblies (valve + stub ends + lap-joint flanges + gaskets + bolt sets)
# and store them in the project's 3D CAD FILES library folder (user 16-11-2026, CORRECTIONS_0774 #108 / #110 / #114).
# Pattern = the user's reference sets in ...\WTT-0774 GM GREENTECH\3D DESIGN\3D CAD FILES\PBFV (flow axis = z, valve at the origin,
# stem / actuator +y, flanges SS304 LJ, stub ends SS316L, hex bolt + nut + 2 plain washers). Built visibly in the open Solid Edge.
import math, os, sys
import win32com.client as w
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from se_piping import se_matrix

LIB = r"\\10.15.5.57\Design share\WTT-SE NEW LIBRARY"
CAD = r"\\10.15.5.57\Design share\PROJECT(2026)\WTT-0774 GM GREENTECH\3D DESIGN\3D CAD FILES"
FAST = LIB + r"\FASTENER\SS316"
# ASME B16.5 lap-joint flange bolting (PCD mm, bolts, size) - CORRECTIONS #105 table
B165 = {150: {15: (60.3, 4, 12), 20: (69.9, 4, 12), 25: (79.4, 4, 12), 32: (88.9, 4, 12), 40: (98.4, 4, 12), 50: (120.7, 4, 16),
              65: (139.7, 4, 16), 80: (152.4, 4, 16), 100: (190.5, 8, 16), 125: (215.9, 8, 20), 150: (241.3, 8, 20)},
        300: {15: (66.7, 4, 12), 20: (82.6, 4, 16), 25: (88.9, 4, 16), 32: (98.4, 4, 16), 40: (114.3, 4, 20), 50: (127.0, 8, 16),
              65: (149.2, 8, 20), 80: (168.3, 8, 20), 100: (200.0, 8, 20), 125: (235.0, 8, 20), 150: (269.9, 12, 20)},
        # EN 1092-1 PN16 (also PN10 up to DN150 except DN50-80 same): PCD, bolts, size
        "PN16": {50: (125, 4, 16), 65: (145, 8, 16), 80: (160, 8, 16), 100: (180, 8, 16), 125: (210, 8, 16), 150: (240, 8, 20)},
        "PN10": {25: (85, 4, 12), 32: (100, 4, 16), 40: (110, 4, 16), 50: (125, 4, 16), 65: (145, 8, 16), 80: (160, 8, 16),
                 100: (180, 8, 16), 125: (210, 8, 16), 150: (240, 8, 20)}}
METER_R = [[0, 1, 0], [0, 0, 1], [1, 0, 0]]            # meter flow axis local x -> z, display head local z -> +y


def _rz(a, R):
    c, s = math.cos(a), math.sin(a)
    Z = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
    return [[sum(Z[i][k] * R[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def build_flanged(out_path, meter, face_half, dn, cls, flange, flange_t, gasket, meter_flange_t, gasket_t=0.003, meter_R=METER_R):
    """Flanged instrument / valve set as the WTT reference EMFM-DN65-EN-PTFE.asm: meter + EPDM gasket + weld flange each side
    (flange face on the gasket, pipe welds into the flange) + a bolt set per side through our flange and the meter flange.
    Weld flanges: local y = thickness (face at y=0), holes on the centre lines -> turned by pi/nb to straddle them."""
    app = w.GetActiveObject("SolidEdge.Application"); app.DisplayAlerts = False
    pcd, nb, m = B165[cls][dn]
    a = app.Documents.Add("SolidEdge.AssemblyDocument")
    occ = a.Occurrences
    def put(path, R, t):
        o = occ.AddByFilename(path); o.PutMatrix(se_matrix(R, t), True); return o
    put(meter, meter_R, (0, 0, 0))
    UP = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]; DOWN = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]
    rot = math.pi / nb
    outer = face_half + gasket_t + flange_t
    need = (flange_t + gasket_t + meter_flange_t + 2 * WASH_T + NUT_H[m]) * 1000 + 6
    bpath, L = bolt_file(m, need)
    wash = washer_file(m)
    nut = os.path.join(FAST, "HEX. NUT", "M%d_HEX_NUT_SS316.par" % m)
    r = pcd / 2000.0
    for s in (1, -1):
        put(gasket, FLIP_Z if s > 0 else I3, (0, 0, s * face_half))
        put(flange, _rz(rot, UP if s > 0 else DOWN), (0, 0, s * (face_half + gasket_t)))
        back = face_half - meter_flange_t
        for k in range(nb):
            th = rot + 2 * math.pi * k / nb
            x, y = r * math.cos(th), r * math.sin(th)
            if s > 0:
                put(wash, I3, (x, y, outer)); put(bpath, I3, (x, y, outer + WASH_T))
                put(wash, FLIP_Z, (x, y, back)); put(nut, NUT_ALONG(-1), (x, y, back - WASH_T))
            else:
                put(wash, FLIP_Z, (x, y, -outer)); put(bpath, FLIP_Z, (x, y, -outer - WASH_T))
                put(wash, I3, (x, y, -back)); put(nut, NUT_ALONG(1), (x, y, -back + WASH_T))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    a.SaveAs(out_path)
    print("saved", out_path, "| 2 x %d x M%dx%d, over flanges %.1f mm" % (nb, m, L, 2 * outer * 1000))
    return a
X_TO_Z = [[0, 0, -1], [0, 1, 0], [1, 0, 0]]           # valve flow axis local x -> world z (swing check valves)
NUT_H = {12: 0.0108, 16: 0.013, 20: 0.016}
WASH_T = 0.003

I3 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
FLIP_Z = [[1, 0, 0], [0, -1, 0], [0, 0, -1]]          # part +z -> world -z (keeps a right-handed frame)
FLANGE_UP = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]        # flange local y (thickness) -> world z
NUT_ALONG = lambda s: [[0, 0, s], [0, 1, 0], [-s, 0, 0]]  # nut local x -> world s*z


def washer_file(m):
    d = os.path.join(FAST, "PLAIN WASHER")
    return os.path.join(d, next(f for f in os.listdir(d) if f.upper().replace(" ", "").startswith("M%dPLAINWASHER" % m) and f.lower().endswith(".par")))


def bolt_file(m, need_mm):
    d = os.path.join(FAST, "HEX. BOLTS", "M%d" % m)
    best = None
    for f in os.listdir(d):
        if not f.lower().endswith(".par"): continue
        try: L = int(f.upper().split("X")[1].split("_")[0])
        except Exception: continue
        if L >= need_mm and (best is None or L < best[0]): best = (L, f)
    return os.path.join(d, best[1]), best[0]


def build(out_path, valve, face_half, dn, cls, stub, flange, flange_t, lap_t, gasket=None, gasket_t=0.0, both_stubs=False, valve_R=None,
          threaded_top=0, screw_engage=0.016):
    """face_half = half the valve face-to-face (m); flange_t = flange thickness (m); lap_t = stub end lap thickness (m).
    cls = 150 / 300 (ASME B16.5) or "PN16" / "PN10" (EN 1092-1). valve_R maps the valve's flow axis onto world z.
    threaded_top = number of hole positions at the top (+y) that are threaded in the valve body (knife gate valves, #122):
    there a screw goes in from each side (washer + hex screw, no nut) instead of a through bolt."""
    app = w.GetActiveObject("SolidEdge.Application"); app.DisplayAlerts = False
    pcd, nb, m = B165[cls][dn]
    a = app.Documents.Add("SolidEdge.AssemblyDocument")
    occ = a.Occurrences
    def put(path, R, t):
        o = occ.AddByFilename(path); o.PutMatrix(se_matrix(R, t), True); return o
    put(valve, valve_R or I3, (0, 0, 0))
    g = gasket_t if gasket else 0.0
    z_lap = face_half + g                                   # stub lap face position
    for s in (1, -1):
        if gasket: put(gasket, FLIP_Z if s > 0 else I3, (0, 0, s * face_half))     # gasket local z -t..0, face at 0
        if both_stubs or s < 0: put(stub, I3 if s > 0 else FLIP_Z, (0, 0, s * z_lap))
        put(flange, FLANGE_UP, (0, 0, s * (z_lap + lap_t + flange_t / 2)))
    outer = z_lap + lap_t + flange_t
    need = (2 * outer + 2 * WASH_T + NUT_H[m]) * 1000 + 6
    bpath, L = bolt_file(m, need)
    r = pcd / 2000.0
    angs = [math.pi / nb + 2 * math.pi * k / nb for k in range(nb)]          # straddle the centre lines
    top = set(sorted(range(nb), key=lambda k: -math.sin(angs[k]))[:threaded_top])
    if top:
        spath, SL = bolt_file(m, (flange_t + lap_t + g + screw_engage) * 1000)
    for k in range(nb):
        th = angs[k]
        x, y = r * math.cos(th), r * math.sin(th)
        if k in top:                                         # threaded hole: screw from each side, no nut
            put(washer_file(m), I3, (x, y, outer)); put(spath, I3, (x, y, outer + WASH_T))
            put(washer_file(m), FLIP_Z, (x, y, -outer)); put(spath, FLIP_Z, (x, y, -outer - WASH_T))
            continue
        put(washer_file(m), I3, (x, y, outer))
        put(bpath, I3, (x, y, outer + WASH_T))
        put(washer_file(m), FLIP_Z, (x, y, -outer))
        put(os.path.join(FAST, "HEX. NUT", "M%d_HEX_NUT_SS316.par" % m), NUT_ALONG(-1), (x, y, -outer - WASH_T))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    a.SaveAs(out_path)
    print("saved", out_path, "| %d x M%dx%d, face to face over flanges %.1f mm" % (nb, m, L, 2 * outer * 1000))
    return a


if __name__ == "__main__" and sys.argv[1:] == ["scv150"]:
    # NRV-303 (CORRECTIONS #107): swing check DN150, EN PN16 SS304 flanges + SCH10 stub ends, as reference NRV\SCV-DN125
    build(os.path.join(CAD, "NRV", "SCV-DN150", "SCV-DN150.asm"),
          valve=LIB + r"\VALVES\NRV\SWING CHECK VALVE\NRV_SC_DN150.par", face_half=0.0095, dn=150, cls="PN16",
          stub=LIB + r"\SS316L\SCH-10\STUBEND\STUBEND_ASME_SS316L_SCH10_DN150.par",
          flange=LIB + r"\SS304\FLANGE\EN FLANGE\EN-PN16\Flange-DN150-SS304-EN-PN16.par",
          flange_t=0.022, lap_t=0.0035, valve_R=X_TO_Z)

if __name__ == "__main__" and sys.argv[1:] == ["pbfv80"]:
    build(os.path.join(CAD, "PBFV", "PBFV-DN80-ASME", "PBFV-DN80-ASME-SCH10-PN16.asm"),
          valve=LIB + r"\VALVES\PBFV\SS316\PN 16\PBFV_DN80_CI_SS316_ASME_PN16.par", face_half=0.023, dn=80, cls=150,
          stub=LIB + r"\SS316L\SCH-10\STUBEND\STUBEND_ASME_SS316L_SCH10_DN80.par",
          flange=LIB + r"\SS304\FLANGE\ASME FLANGE\ASME CLASS 150\Flange-DN80-SS304-ASME-CLS150-LJ.par",
          flange_t=0.0223, lap_t=0.00305)
