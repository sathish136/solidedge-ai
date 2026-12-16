"""Design check for the PPH degasser tower WTT-DGT-2000-PPH (user 10/11-11-2026: thickness optimisation, lifting lugs,
packing support, nozzle reinforcement).

Method: DVS 2205 style thermoplastic vessel design (PP-H), simple strength-of-materials checks.  All inputs are in
the tables below so the designer can change them; results go to <3D DESIGN>\\<DWG>_DESIGN_CHECK.xlsx / .md.

    python -I degasser_check.py [--out <project folder>]
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import degasser_pph as dg          # noqa: E402  (geometry D, NOZZLES, FLANGE, PIPE)

G = 9.81
PPH = dict(rho=910.0, E_short=1300.0, E_long=400.0,
           sigma_long=2.0,     # MPa allowable long-term (DVS 2205-1 PP-H creep strength 25 a / S 2.0 / weld + medium factors)
           sigma_short=8.0,    # MPa allowable short-term (lifting, hydrotest)
           weld=0.6)           # fillet / extrusion weld factor on sigma_short
SS316 = dict(rho=8000.0, fy=205.0, sigma_allow=0.6 * 205.0, bearing_allow=1.2 * 205.0, shear_allow=0.4 * 205.0)
PALL = dict(bulk=90.0, holdup=0.10, size="25x25 PP")
WATER = 1000.0
WIND_Q = 1.0                                                  # kN/m2 basic wind pressure (site data to confirm)
DYN = 1.5                                                     # dynamic factor for lifting
SLING = 60.0                                                  # sling angle to horizontal, deg
CORR = 0.001                                                  # thickness allowance (m)
MODEL_EMPTY_KG = 1100.0                                       # from the 3D model 12-11-2026 (DN1000 N3 / N7, all faces at 1200)

R, T, RO, Y0, Y1, TF = dg.R, dg.T, dg.RO, dg.Y0, dg.Y1, dg.TF
D = dg.D


def course_plan():
    return list(D["courses"])


def weights():
    w = {}
    w["shell (stepped courses)"] = sum(math.pi * ((R + t) ** 2 - R ** 2) * (b - a) for (a, b, t) in course_plan()) * PPH["rho"]
    w["shell if 15 mm throughout (information)"] = math.pi * ((R + 0.015) ** 2 - R ** 2) * D["shell_h"] * PPH["rho"]
    w["skirt 150"] = math.pi * (RO ** 2 - (RO - T) ** 2) * D["skirt"] * PPH["rho"]
    w["bottom plate 15"] = math.pi * R ** 2 * D["plate_t"] * PPH["rho"]
    w["stiffener ribs 3 x 60x30"] = 3 * math.pi * ((RO + D["ring_t"]) ** 2 - RO ** 2) * D["ring_w"] * PPH["rho"]
    w["top flange ring 20"] = math.pi * ((TF["od"] / 2) ** 2 - RO ** 2) * TF["t"] * PPH["rho"]
    w["top cover 20 + exhaust stub"] = (math.pi * ((TF["od"] / 2) ** 2 - 0.25 ** 2) * D["cover_t"] + math.pi * (0.265 ** 2 - 0.25 ** 2) * 0.23) * PPH["rho"]
    w["screener meshes 2 x (SS316 angle ring + slats)"] = 2 * 55.0
    w["SS316 support grid (3 x RHS 150x50x3)"] = 3 * 1.9 * 9.0
    w["nozzle pipes, flanges, pads (PPH)"] = 70.0
    w["manhole set (cover 40, flange 40, bolts)"] = (2 * math.pi * 0.3575 ** 2 * 0.04 * PPH["rho"]) + 20 * 0.45
    w["distributor + support lugs + lifting lugs"] = 60.0
    w["fasteners top cover"] = TF["n"] * 0.22
    w["name plate, gaskets"] = 5.0
    empty = sum(v for k, v in w.items() if "information" not in k)
    bed_vol = math.pi * (R - 0.005) ** 2 * (D["bed"][1] - D["bed"][0])
    w_pack = bed_vol * PALL["bulk"]
    w_hold = bed_vol * PALL["holdup"] * WATER
    w_sump = math.pi * R ** 2 * (dg.NOZZLES[4][4] - D["plate_t"]) * WATER
    return w, empty, bed_vol, w_pack, w_hold, w_sump


def shell_check():
    rows = []
    cases = [("operating: water to overflow", dg.NOZZLES[4][4]),
             ("upset: water to the packing support plate (outlet blocked)", D["support_plate"]),
             ("flooded to the top flange (not a design case - information)", D["shell_h"])]
    for name, level in cases:
        p = WATER * G * level / 1000.0
        t_req = p * 1e3 * D["ID"] / (2 * PPH["sigma_long"] * 1e6) + CORR
        rows.append((name, round(level, 2), round(p, 1), round(t_req * 1000, 1)))
    Hw = Y1 + D["exhaust_h"]
    F = WIND_Q * (2 * RO) * Hw * 0.7
    M = F * Hw / 2
    wind = []
    for (a, b, t) in course_plan():
        Mc = F * (Hw - a) ** 2 / (2 * Hw) if Hw > a else 0.0
        W = math.pi * R ** 2 * t
        sig = Mc * 1e3 / W / 1e6
        s_cr_long = 0.6 * PPH["E_long"] * t / R * 0.3
        wind.append((f"{int(a*1000)}-{int(b*1000)}", int(t * 1000), round(Mc, 1), round(sig, 2), round(s_cr_long, 2), "OK" if sig < s_cr_long / 1.5 else "CHECK"))
    return rows, (round(F, 1), round(M, 1)), wind


def nozzle_reinforcement():
    """area replacement at each shell opening: required A = d x t_req (water head at the nozzle, upset case);
    available = shell excess over width d + nozzle wall excess over 2.5 t_n each side.  Shortfall -> rolled PPH
    pad of shell thickness fused around the pipe and the perimeter; surplus -> double-sided extrusion-welded branch."""
    rows = []
    for mark, service, dn, direction, h in dg.NOZZLES:
        if direction in ("+Y", "-Y"):
            continue
        d, tn = dg.PIPE[dn]
        t = dg.course_t(h)
        level = max(0.0, D["support_plate"] - h)
        t_req = max(WATER * G * level * D["ID"] / (2 * PPH["sigma_long"] * 1e6) + CORR, 0.004)
        A_req = d * t_req
        A1 = d * max(t - t_req, 0.0)
        A2 = 2 * 2.5 * tn * max(tn - 0.0015, 0.0)
        short = A_req - A1 - A2
        if d <= 0.075:
            short = min(short, 0.0)                                       # DVS 2205-4: branches up to DN50 need no reinforcement calculation
        pad = "none (welded branch, double-sided)" if short <= 0 else f"rolled pad {int(t*1000)} mm, {int((d+0.2)*1000)} sq"
        rows.append((f"{mark} {service} DN{dn}", int(t * 1000), round(t_req * 1000, 1), round(A_req * 1e6), round((A1 + A2) * 1e6), round(short * 1e6), pad))
    return rows


def pads_required():
    """nozzle marks that need a rolled reinforcement pad (used by the model builder)"""
    return [r[0].split()[0] for r in nozzle_reinforcement() if r[5] > 0]


def lifting_check(empty_kg):
    W = empty_kg * G / 1000.0
    F_lug = W * DYN / 2 / math.sin(math.radians(SLING))
    Fv = W * DYN / 2
    Fh = Fv / math.tan(math.radians(SLING))
    res = dict(W=round(W, 1), F_lug=round(F_lug, 1), Fv=round(Fv, 1), Fh=round(Fh, 1))
    hole, edge = 0.030, 0.060
    # option A: PPH lug 200x200x10 fused to the shell (first model) - FAILS
    tl = 0.010
    A = {}
    A["tension net section (200-30)x10"] = F_lug * 1e3 / ((0.200 - hole) * tl) / 1e6
    A["bearing at the hole 30x10"] = F_lug * 1e3 / (hole * tl) / 1e6
    A["tear-out 2 x (60-15) x 10"] = F_lug * 1e3 / (2 * (edge - hole / 2) * tl) / 1e6
    A["fusion weld to the shell, 2 x 200 x 7 (shear)"] = F_lug * 1e3 / (2 * 0.200 * 0.007) / 1e6
    allowA = dict(zip(A, [PPH["sigma_short"], PPH["sigma_short"], PPH["sigma_short"] * 0.5, PPH["sigma_short"] * PPH["weld"]]))
    # option B: hybrid lug with an SS316 insert between PPH cheeks - rejected by the user 11-11-2026 (not PPH practice)
    ti = 0.008
    B = {}
    B["SS316 insert: tension net (250-30)x8"] = F_lug * 1e3 / ((0.250 - hole) * ti) / 1e6
    B["SS316 insert: bearing at the hole 30x8"] = F_lug * 1e3 / (hole * ti) / 1e6
    allowB = dict(zip(B, [SS316["sigma_allow"], SS316["bearing_allow"]]))
    # option C (reference-style, all PPH - CHOSEN 11-11-2026): lug plate 200 x 200 x 30 with hole 30 (edge 60) on a rolled
    # base pad 250 x 250 x 15, two gussets 10 mm, everything extrusion welded; lift empty only
    tl3, pad3 = 0.030, 0.250
    C = {}
    C["PPH lug 30: tension net section (200-30)x30"] = F_lug * 1e3 / ((0.200 - hole) * tl3) / 1e6
    C["PPH lug 30: bearing at the hole 30x30"] = F_lug * 1e3 / (hole * tl3) / 1e6
    C["PPH lug 30: tear-out 2 x (60-15) x 30"] = F_lug * 1e3 / (2 * (edge - hole / 2) * tl3) / 1e6
    C["lug -> base pad: double fillet 2 x 200 x 10 throat (shear)"] = F_lug * 1e3 / (2 * 0.200 * 0.010) / 1e6
    C["gussets 2 x 10 x 150 (shear, horizontal component)"] = Fh * 1e3 / (2 * 0.010 * 0.150) / 1e6
    C["base pad -> shell: perimeter weld 4 x 250 x 10 (shear)"] = F_lug * 1e3 / (4 * pad3 * 0.010) / 1e6
    C["shell axial under the pad: 250 x 15 (+Fv only)"] = Fv * 1e3 / (pad3 * 0.015) / 1e6
    allowC = dict(zip(C, [PPH["sigma_short"], PPH["sigma_short"], PPH["sigma_short"] * 0.5, PPH["sigma_short"] * PPH["weld"],
                          PPH["sigma_short"] * PPH["weld"], PPH["sigma_short"] * PPH["weld"], PPH["sigma_short"]]))
    # option D (user video still 11-11-2026 - CHOSEN): horizontal PPH ear 120 wide x 150 x 35 with hole 30 at 80 from the shell, seated
    # under the top flange ring, vertical gusset 150 x 200 x 15 under it, all extrusion welded to the shell (course 10 mm)
    Dd = {}
    Dd["ear 35: bearing at the hole 30x35"] = F_lug * 1e3 / (hole * 0.035) / 1e6
    Dd["ear 35: tear-out 2 x (70-15) x 35 (towards the free edge)"] = F_lug * 1e3 / (2 * 0.055 * 0.035) / 1e6
    Dd["ear 35: tension net section (120-30)x35"] = Fh * 1e3 / ((0.120 - hole) * 0.035) / 1e6
    Dd["ear bending at the shell WITHOUT the gusset: M = Fv x 80, W = 120x35^2/6"] = (Fv * 0.080) * 1e3 / (0.120 * 0.035 ** 2 / 6) / 1e6
    Dd["gusset 15 x 200 in shear (Fv)"] = Fv * 1e3 / (0.015 * 0.200) / 1e6
    Dd["gusset -> shell 2 welds 200 x 7 + ear -> shell 2 welds 120 x 7 (shear)"] = F_lug * 1e3 / ((2 * 0.200 + 2 * 0.120) * 0.007) / 1e6
    Dd["ear -> top flange underside: fusion 120 x 7 (shear, half of Fv - the gusset carries the rest)"] = 0.5 * Fv * 1e3 / (0.120 * 0.007) / 1e6
    Dd["shell 10 mm local axial under the bracket: 150 x 10 (+Fv)"] = Fv * 1e3 / (0.150 * 0.010) / 1e6
    n = TF["n"]
    pcd_r = TF["pcd"] / 2
    bolt_angles = [math.radians(180.0 / n + k * 360.0 / n) for k in range(n)]
    ear_half = math.atan(0.060 / pcd_r)
    washer_half = math.atan(0.015 / pcd_r)
    gap = min(abs(((b - math.radians(45)) + math.pi) % (2 * math.pi) - math.pi) for b in bolt_angles) - ear_half - washer_half
    Dd[f"fouling: ear edge to the nearest M16 washer on the cover PCD = {gap * pcd_r * 1000:.0f} mm clear (needs > 10)"] = 10.0 / max(gap * pcd_r * 1000, 1e-6) * 1.0
    allowD = dict(zip(Dd, [PPH["sigma_short"], PPH["sigma_short"] * 0.5, PPH["sigma_short"], PPH["sigma_short"],
                           PPH["sigma_short"] * 0.5, PPH["sigma_short"] * PPH["weld"], PPH["sigma_short"] * PPH["weld"], PPH["sigma_short"], 1.0]))
    # option E (user 2D profile 11-11-2026 - CHOSEN for the vertical lift): PPH plate lug 30 thick, 250 radial x 350 at the shell
    # (280 at the tip), sling hole 80 at 110 from the shell / 190 up, rebate 90 x 120 at the outer bottom; plate in the radial
    # plane = sling plane of the 2-leg lift, so the pull is in-plane (no bending across the plate)
    tb, hole_b = 0.030, 0.080
    F2 = W * DYN / 2 / math.sin(math.radians(SLING))
    above = (0.350 - (0.350 - 0.280) * 0.110 / 0.250) - 0.190 - hole_b / 2       # plate above the hole at the hole centre line
    E = {}
    E["bearing at the sling hole 80 x 30 (soft sling / shackle bow)"] = F2 * 1e3 / (hole_b * tb) / 1e6
    E[f"tear-out above the hole 2 x {int(above*1000)} x 30"] = F2 * 1e3 / (2 * above * tb) / 1e6
    E["tension net section (350-80) x 30 at the hole"] = F2 * 1e3 / ((0.350 - hole_b) * tb) / 1e6
    E["in-plane bending at the shell edge: M = F2 x 110 (lever to the hole), W = 30 x 350^2 / 6"] = (F2 * 0.110) * 1e3 / (tb * 0.350 ** 2 / 6) / 1e6
    E["plate -> shell: 2 fusion welds 350 x 10 (shear) + top edge under the flange"] = F2 * 1e3 / (2 * 0.350 * 0.010) / 1e6
    E["shell 10 mm local axial under the lug: 350 x 10 (+Fv)"] = (W * DYN / 2) * 1e3 / (0.350 * 0.010) / 1e6
    allowE = dict(zip(E, [PPH["sigma_short"], PPH["sigma_short"] * 0.5, PPH["sigma_short"], PPH["sigma_short"], PPH["sigma_short"] * PPH["weld"], PPH["sigma_short"]]))
    # option E, HORIZONTAL lift (user 12-11-2026 "check the structural strength of this profile"): tower on its back on saddles,
    # lifted at the two FRONT lugs (top hole 5.27, bottom hole 1.61 above the shell bottom) with a spreader beam; the sling
    # pulls RADIALLY (in the plate plane, away from the shell): plate in tension behind the hole, fusion welds in tension,
    # shell pulled outwards -> every lug sits on a rolled doubler pad with its top edge fused under a ring (top flange ring /
    # 1800 stiffener rib) which carries the radial pull as a ring beam
    y_top_hole, y_low_hole, cog = 5.270, D["low_lug_level"] + 0.190, 2.56
    share_low = (y_top_hole - cog) / (y_top_hole - y_low_hole)
    F3 = W * DYN * max(share_low, 1 - share_low)                                  # the heavier lug (bottom one)
    behind = 0.250 - 0.110 - hole_b / 2                                           # plate between the hole and the outer edge
    H = {}
    H[f"load share: bottom lug {share_low*100:.0f} % / top lug {(1-share_low)*100:.0f} % of W x dyn -> {F3:.1f} kN on the bottom lug (radial pull)"] = F3 / 1e3
    H["bearing at the sling hole 80 x 30"] = F3 * 1e3 / (hole_b * tb) / 1e6
    H[f"shear-out behind the hole 2 x {int(behind*1000)} x 30 (pull towards the plate tip)"] = F3 * 1e3 / (2 * behind * tb) / 1e6
    H["tension across the plate (350-80) x 30 at the hole row, pull radial"] = F3 * 1e3 / ((0.350 - hole_b) * tb) / 1e6
    H["plate -> doubler: 2 fusion welds 350 x 10 in TENSION (pull away from the shell)"] = F3 * 1e3 / (2 * 0.350 * 0.010) / 1e6
    H["doubler -> shell: perimeter fusion weld (2 x 350 + 2 x 450) x 10 in tension"] = F3 * 1e3 / (2 * (0.350 + 0.450) * 0.010) / 1e6
    # local shell stress under the radial pull (WRC-107 / Bijlaard type estimate for a 350 x 30 patch on R/t ~ 67:
    # circumferential bending factor ~0.08 -> sigma ~ 6 x 0.08 x P / t^2 = 0.5 P / t^2); the doubler pad doubles the local thickness
    t_sh = 0.015
    for name, t_eff in (("shell 15 + doubler 15 (bottom lug, 10.7 kN)", 2 * t_sh), ("shell 15 PLAIN - no doubler (the case to avoid)", t_sh)):
        H[f"local shell bending under the lug patch, {name}: sigma ~ 0.5 P / t_eff^2"] = 0.5 * F3 * 1e3 / (t_eff ** 2) / 1e6
    H["top lug (26 %, 3.7 kN) on shell 10 + doubler 10 under the top flange ring"] = 0.5 * (W * DYN * (1 - share_low)) * 1e3 / (0.020 ** 2) / 1e6
    allowH = dict(zip(H, [99.0, PPH["sigma_short"], PPH["sigma_short"] * 0.5, PPH["sigma_short"], PPH["sigma_short"] * PPH["weld"] * 0.5,
                          PPH["sigma_short"] * PPH["weld"] * 0.5, PPH["sigma_short"], PPH["sigma_short"], PPH["sigma_short"]]))
    return res, A, allowA, B, allowB, C, allowC, Dd, allowD, E, allowE, H, allowH


def support_check(bed_vol, w_pack, w_hold):
    rows = []
    q = (w_pack + w_hold + 55.0) * G / (math.pi * (R - 0.005) ** 2) / 1000.0          # kPa on the screener mesh
    # SS316 slats 25 x 3 on edge at 20 pitch spanning between beams (0.5 m): each slat carries q x 0.02 m strip
    Ls = 0.50
    w_line = q * 1e3 * 0.020 / 1e3                                                    # kN/m per slat
    Ms = w_line * Ls ** 2 / 8
    Ws = 0.003 * 0.025 ** 2 / 6
    rows.append((f"SS316 slat 25x3 on edge, pitch 20, span {int(Ls*1000)} between beams", round(q, 2), round(Ms * 1e3 / Ws / 1e6, 1), round(SS316["sigma_allow"]), "OK" if Ms * 1e3 / Ws / 1e6 < SS316["sigma_allow"] else "FAIL"))
    Lb = D["ID"] - 0.010
    w_beam = q * 1e3 * 0.5 / 1e3
    Mb = w_beam * Lb ** 2 / 8
    sections = {"RHS 100x50x3 (W 24.2 cm3)": 24.2e-6, "RHS 150x50x3 (W 46.7 cm3)": 46.7e-6, "RHS 150x100x4 (W 86.9 cm3)": 86.9e-6}
    beams = [(n, round(Mb, 2), round(Mb * 1e3 / W / 1e6, 1), round(SS316["sigma_allow"]), "OK" if Mb * 1e3 / W / 1e6 < SS316["sigma_allow"] else "FAIL") for n, W in sections.items()]
    return rows, beams, round(q, 2)


def write(project_dir):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    w, empty, bed_vol, w_pack, w_hold, w_sump = weights()
    # 11-11-2026: weight confirmed from the Solid Edge model volumes x density (3D DESIGN\weight_from_model.json): 1247 kg with the
    # 3 support beams as solid bars; corrected for hollow RHS 150x50x3 (48 kg instead of 314) -> 980 kg. Used for the lifting checks.
    w["MODEL-BASED EMPTY WEIGHT (volumes x density, RHS beams corrected to hollow)"] = MODEL_EMPTY_KG
    empty = max(empty, MODEL_EMPTY_KG)
    rows, wind_tot, wind = shell_check()
    lift, A, allowA, B, allowB, C, allowC, Dd, allowD, E, allowE, H, allowH = lifting_check(empty)
    slat_rows, beams, q = support_check(bed_vol, w_pack, w_hold)
    courses = course_plan()
    saving = w["shell if 15 mm throughout (information)"] - w["shell (stepped courses)"]
    noz = nozzle_reinforcement()

    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="1F4E78")

    def sheet(title, header, data, first=False):
        ws = wb.active if first else wb.create_sheet()
        ws.title = title
        ws.append(header)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = hdr_fill
        for r in data:
            ws.append(list(r))
        for col in "ABCDEFG":
            ws.column_dimensions[col].width = 18
        ws.column_dimensions["A"].width = 70
        return ws

    sheet("Weights", ["Item", "Mass (kg)"], [(k, round(v)) for k, v in w.items()] + [
        ("EMPTY TOWER (lifting weight)", round(empty)),
        (f"Pall rings {PALL['size']} bed {bed_vol:.1f} m3 x {PALL['bulk']} kg/m3", round(w_pack)),
        (f"Liquid hold-up in the bed ({int(PALL['holdup']*100)} % of the bed volume)", round(w_hold)),
        ("Sump water to the overflow N5", round(w_sump)),
        ("OPERATING WEIGHT", round(empty + w_pack + w_hold + w_sump)),
        ("Shell weight saving from the stepped courses", round(saving))], first=True)
    ws = sheet("Shell thickness", ["Load case", "Water level above the shell bottom (m)", "Pressure at the bottom (kPa)", "Required t (mm) incl. 1 mm allowance"], rows)
    ws.append([])
    ws.append(["Wind on the tower", f"q {WIND_Q} kN/m2", f"F {wind_tot[0]} kN", f"M base {wind_tot[1]} kNm"])
    ws.append(["Course (mm above the shell bottom)", "t (mm)", "M at course bottom (kNm)", "bending stress (MPa)", "long-term buckling stress (MPa)", "result"])
    for r in wind:
        ws.append(list(r))
    ws.append([])
    ws.append(["COURSES (PPH rolled sheet, ID 2000 constant, stiffener rib at each course joint)"])
    for a, b, t in courses:
        ws.append([f"{int(a*1000)} - {int(b*1000)}", int(t * 1000)])
    sheet("Nozzle reinforcement", ["Opening", "shell t (mm)", "t req (mm)", "A req (mm2)", "A available (mm2)", "shortfall (mm2)", "reinforcement"], noz)
    sheet("Packing support", ["Check", "q (kPa)", "stress (MPa)", "allowable (MPa)", "result"], slat_rows + [("", "", "", "", "")] +
          [("SS316 beam grid under the mesh - centre beam, 0.5 m strip, span 1990", "", "", "", "")] +
          [(n, f"M {m} kNm", s, a, r) for n, m, s, a, r in beams])
    sheet("Lifting lugs", ["Check", "stress (MPa)", "allowable (MPa)", "result"],
          [(f"Empty tower {lift['W']} kN x dyn {DYN}, 2 of 4 lugs effective, sling {int(SLING)} deg -> sling force per lug {lift['F_lug']} kN (vertical {lift['Fv']}, horizontal {lift['Fh']})", "", "", "")] +
          [("", "", "", "")] + [("OPTION A - PPH lug 200x200x10 fused to the shell (first model) - FAILS", "", "", "")] +
          [(k, round(v, 1), allowA[k], "OK" if v < allowA[k] else "FAIL") for k, v in A.items()] +
          [("", "", "", "")] + [("OPTION B - hybrid SS316 insert lug - rejected 11-11-2026 (not PPH fabrication practice)", "", "", "")] +
          [(k, round(v, 1), round(allowB[k], 1), "OK" if v < allowB[k] else "FAIL") for k, v in B.items()] +
          [("", "", "", "")] + [("OPTION C - all-PPH lug as the reference: plate 200x200x30 hole 30 on a rolled base pad 250x250x15, 2 gussets 10, extrusion welded - superseded by option D", "", "", "")] +
          [(k, round(v, 1), round(allowC[k], 1), "OK" if v < allowC[k] else "FAIL") for k, v in C.items()] +
          [("", "", "", "")] + [("OPTION D - lifting ear under the top flange (user video 11-11-2026): ear 120x150x35 hole 30 + gusset 150x200x15, extrusion welded - horizontal-lift ears", "", "", "")] +
          [(k, round(v, 1), round(allowD[k], 1), "OK" if v < allowD[k] else "FAIL") for k, v in Dd.items()] +
          [("", "", "", "")] + [("OPTION E - PPH plate lug 250x350x30, sling hole 80, rebate, under the top flange, 2 nos front / back (user 2D profile 11-11-2026) - CHOSEN for the vertical lift", "", "", "")] +
          [(k, round(v, 1), round(allowE[k], 1), "OK" if v < allowE[k] else "FAIL") for k, v in E.items()] +
          [("", "", "", "")] + [("OPTION E - HORIZONTAL LIFT: tower on its back, lifted at the 2 front lugs (top + bottom) with a spreader, radial pull; lugs on doubler pads under the top flange ring / 1800 rib", "", "", "")] +
          [(k, round(v, 2), round(allowH[k], 1), "OK" if v < allowH[k] else "FAIL") for k, v in H.items()] +
          [("", "", "", "")] + [("NOTE: lift the tower EMPTY only (packing loaded through the top cover after erection); 4 lugs at the top course + 4 tailing lugs at the bottom course", "", "", "")])
    out = os.path.join(project_dir, "3D DESIGN", f"{dg.DWG}_DESIGN_CHECK.xlsx")
    wb.save(out)

    md = os.path.join(project_dir, "3D DESIGN", f"{dg.DWG}_DESIGN_CHECK.md")
    with open(md, "w", encoding="utf-8") as f:
        f.write(f"# {dg.TITLE} - design check (12-11-2026)\n\n")
        f.write(f"Empty tower (lifting weight) **{empty:.0f} kg**; pall rings {w_pack:.0f} kg ({bed_vol:.1f} m3), hold-up {w_hold:.0f} kg, sump {w_sump:.0f} kg -> operating {empty + w_pack + w_hold + w_sump:.0f} kg.\n\n")
        f.write("## Shell thickness (PP-H, long-term allowable 2.0 MPa)\n| Case | level (m) | p (kPa) | t req (mm) |\n|---|---|---|---|\n")
        for r in rows:
            f.write(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |\n")
        f.write(f"\nWind {WIND_Q} kN/m2: F {wind_tot[0]} kN, M {wind_tot[1]} kNm at the base.\n\n| course | t | M (kNm) | sigma (MPa) | buckling (MPa) | |\n|---|---|---|---|---|---|\n")
        for r in wind:
            f.write("| " + " | ".join(str(x) for x in r) + " |\n")
        f.write("\nCourses " + ", ".join(f"{int(a*1000)}-{int(b*1000)}: {int(t*1000)} mm" for a, b, t in courses) +
                f" (ID 2000 constant, rib at each joint) - saves {saving:.0f} kg against 15 mm throughout; the bottom course keeps 15 mm for the manhole / flue gas openings and the skirt junction.\n\n")
        f.write("## Nozzle reinforcement (area replacement, PPH long-term allowable)\n| opening | shell t | t req | A req | A avail | shortfall | reinforcement |\n|---|---|---|---|---|---|---|\n")
        for r in noz:
            f.write("| " + " | ".join(str(x) for x in r) + " |\n")
        f.write("\nPPH practice (DVS 2205-4): small branches are extrusion-welded double-sided without a pad; large openings get a "
                "reinforcing pad of shell thickness ROLLED to the shell radius and fused around the pipe and the perimeter. "
                "Flat pads on a curved shell are not acceptable (air gap under the fusion).\n\n")
        f.write(f"## Packing support (q = {q} kPa: rings + 10 % hold-up + mesh)\n| check | stress (MPa) | allowable | |\n|---|---|---|---|\n")
        for r in slat_rows:
            f.write(f"| {r[0]} | {r[2]} | {r[3]} | {r[4]} |\n")
        f.write("\nSS316 beam grid under the mesh (centre beam, span 1990):\n\n| section | M (kNm) | sigma (MPa) | allow | |\n|---|---|---|---|---|\n")
        for r in beams:
            f.write("| " + " | ".join(str(x) for x in r) + " |\n")
        f.write("\nScreener = SS316 angle ring 50x50x3 + slats 25x3 at 20 pitch (opening 17 < 25 mm rings) on 3 RHS 150x50x3 beams and a PPH support ring (reference: SCREENER PLATE 1 SS316 50x50x3 on a support ring).\n\n")
        f.write(f"## Lifting lugs (empty tower {lift['W']} kN, dyn {DYN}, 2 of 4 lugs, sling {int(SLING)} deg -> {lift['F_lug']} kN per lug)\n")
        f.write("### Option A - PPH lug 200x200x10 fused to the shell (first model) - FAILS\n| check | MPa | allow | |\n|---|---|---|---|\n")
        for k, v in A.items():
            f.write(f"| {k} | {v:.1f} | {allowA[k]} | {'OK' if v < allowA[k] else 'FAIL'} |\n")
        f.write("### Option B - hybrid SS316 insert lug - rejected 11-11-2026 (not PPH fabrication practice)\n| check | MPa | allow | |\n|---|---|---|---|\n")
        for k, v in B.items():
            f.write(f"| {k} | {v:.1f} | {allowB[k]:.1f} | {'OK' if v < allowB[k] else 'FAIL'} |\n")
        f.write("### Option C - all-PPH lug as the reference (plate 200x200x30, hole 30, rolled base pad 250x250x15, 2 gussets 10) - superseded by option D\n| check | MPa | allow | |\n|---|---|---|---|\n")
        for k, v in C.items():
            f.write(f"| {k} | {v:.1f} | {allowC[k]:.1f} | {'OK' if v < allowC[k] else 'FAIL'} |\n")
        f.write("### Option D - lifting ear under the top flange (user video still 11-11-2026): ear 120x150x35 hole 30 + gusset 150x200x15 - used for the HORIZONTAL lift (2 ears on the front line)\n| check | MPa | allow | |\n|---|---|---|---|\n")
        for k, v in Dd.items():
            f.write(f"| {k} | {v:.1f} | {allowD[k]:.1f} | {'OK' if v < allowD[k] else 'FAIL'} |\n")
        f.write("\nThe ear-bending line is the case WITHOUT the gusset - it fails, so the gusset is mandatory; with it the ear is supported along its length.\n")
        f.write("### Option E - PPH plate lug 250x350x30 (user 2D profile), sling hole 80, 2 nos front / back under the top flange - CHOSEN for the vertical lift\n| check | MPa | allow | |\n|---|---|---|---|\n")
        for k, v in E.items():
            f.write(f"| {k} | {v:.1f} | {allowE[k]:.1f} | {'OK' if v < allowE[k] else 'FAIL'} |\n")
        f.write("### Option E - HORIZONTAL lift (tower on its back on saddles, 2 front lugs top + bottom, spreader beam): radial pull on the plate lug, lugs on rolled doubler pads fused under the top flange ring / the 1800 rib\n| check | MPa | allow | |\n|---|---|---|---|\n")
        for k, v in H.items():
            f.write(f"| {k} | {v:.2f} | {allowH[k]:.1f} | {'OK' if v < allowH[k] else 'FAIL'} |\n")
        f.write("\nThe last line shows why the doubler + ring tie is mandatory: a plate lug pulled radially off a plain 15 mm PPH shell over-stresses the shell.\n")
        f.write("\n### Lifting logic\n- Empty tower CoG 2.56 m above the shell bottom (2.71 above the floor, 48 % of the 5.70 overall): the two plate lugs (top at 5.43) sit 2.7 m ABOVE the CoG -> the hanging tower is stable and plumb; the lift plane is front / back (+Z / -Z), clear of N1 (left, top) and N3 (right).\n"
                "- Horizontal lift (truck loading, lay-down): 4 identical plate lugs front / back - top pair holes at 5.27, bottom pair holes at 1.61 above the shell bottom (lug top fused under the 1800 rib). The tower lies on its BACK (or front) on saddles that clear the N5 / N4 flanges, and is lifted at the two UPWARD lugs (top + bottom on one line) with a spreader beam, so the pull is in the plate plane (radial). NOT on its side: the plates would then be loaded flat (out of plane). CoG 2.56 -> bottom lug 74 %, top lug 26 % of W x dyn; see the horizontal-lift table.\n"
                "- Upending: crane on the two top block lugs, tailing crane / crawler on the base ring anchor holes; the top lugs take the full weight at the end of the upending.\n")
        f.write("\nLift the tower empty only; 2 lugs under the top flange ring + 2 lugs under the 1800 rib, all on rolled doubler pads. Site data (wind, temperature) to be confirmed.\n")
    return out, md, dict(empty=empty, lift=lift, courses=courses, saving=saving, pads=pads_required())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("C:\\Users\\Administrator\\Desktop\\ST8 3d\\AI-DESIGNS", "Degasser-Design", "20FEET-DEG"))
    a = ap.parse_args()
    out, md, info = write(a.out)
    print(out)
    print(md)
    print(info)
