"""RO process + mechanical sizing for WTT skids.

Turns a one-line requirement ("100 KLD RO, brackish 2000 ppm, 90% recovery")
into a design JSON that se_build.py and make_mr.py consume.

Usage:
    python -I ro_sizing.py --prompt "design 100 KLD RO for brackish water" --out design.json
    python -I ro_sizing.py --kld 100 --recovery 90 --tds 2000 --feed brackish --out design.json
    python -I ro_sizing.py --kld 2000 --hours 24 --feed industrial --out design.json

Design rules are taken from WTT's own projects on the design share (RO90
mini-RO family tables, IMSDesign projections, vessel-arrangement sheets and
pipe sizing workbooks).  See references/ro-design-rules.md for the sources.
The numbers here are a *preliminary* basis; the process engineer's IMSDesign
run and the designer's review remain the authority.
"""
import argparse
import json
import math
import re
import sys

# ----------------------------------------------------------------------------
# Reference data (from the share)
# ----------------------------------------------------------------------------

# RO90 "Mini RO" standard family. Source: DHIVAKAR\MINI RO-00\table for
# capacities..., MINI RO OUTER DIMENSION.pdf, DESIGN SHEET\RO 90 Pump Curve.xlsx,
# RO90-ELECTRO VALVE LIST.xlsx, MINI_RO_100KLD_P&ID.
MINI_RO = {
    20:  dict(feed=1.11, perm=1.0, hours=20, kw=5,  vessels=6, elem_size=4, elems_per_vessel=1,
              psi=300, membrane="CPA5-LD-4040", hpp="CRN 1-27 (CRN 1-30 with cushion)", hpp_flow=1.7,  hpp_bar=12.7, hpp_kw=1.5,
              skid_mm=(1250, 700, 1400), array="2 stages x 3 vessels, 1 element each",
              ev=dict(feed_before_hpp="DN25", cip_feed="DN25", feed_after_hpp="DN20", cip_recirc="DN20",
                      permeate="DN15", cip_permeate="DN15", reject="DN15", cip_reject="DN20"),
              ref=r"PROJECT(2026)\RO90\RO-20-KLD  (top asm WTT-RO-090-000.asm in ro-090; REV-04 latest parts)"),
    60:  dict(feed=3.33, perm=3.0, hours=20, kw=9,  vessels=4, elem_size=8, elems_per_vessel=1,
              psi=300, membrane="CPA5-LD-8040 (or LX40 series)", hpp="CRN 5-22 (CRN 5-26 with cushion)", hpp_flow=5.83, hpp_bar=11.5, hpp_kw=4,
              skid_mm=(1700, 800, 1550), array="2 stages x 2 vessels, 1 element each",
              ev=dict(feed_before_hpp="DN40", cip_feed="DN50", feed_after_hpp="DN40", cip_recirc="DN40",
                      permeate="DN25", cip_permeate="DN15", reject="DN20", cip_reject="DN40"),
              ref=r"PROJECT(2026)\RO90\RO-60-KLD\3D DESIGN\WTT-RO60-090-00-00.asm"),
    80:  dict(feed=4.44, perm=4.0, hours=20, kw=9,  vessels=5, elem_size=8, elems_per_vessel=1,
              psi=300, membrane="CPA5-LD-8040", hpp="CRN 5-26 (CRN 5-32 with cushion)", hpp_flow=6.94, hpp_bar=11.9, hpp_kw=4,
              skid_mm=(1700, 1450, 1560), array="3 + 2 vessels, 1 element each",
              ev=dict(feed_before_hpp="DN50", cip_feed="DN50", feed_after_hpp="DN40", cip_recirc="DN40",
                      permeate="DN25", cip_permeate="DN15", reject="DN20", cip_reject="DN40"),
              ref=r"PROJECT(2026)\RO90\RO-80-KLD (data sheets only; use RO-100 3D as base)"),
    100: dict(feed=5.56, perm=5.0, hours=20, kw=12, vessels=6, elem_size=8, elems_per_vessel=1,
              psi=300, membrane="CPA5-LD-8040", hpp="CRN 10-14 (CRN 10-16 with cushion)", hpp_flow=7.96, hpp_bar=12.1, hpp_kw=5.5,
              skid_mm=(1700, 1450, 1400), array="2 stages x 3 vessels (1x3M + 1x3M), concentrate recirculation 2.4 m3/h",
              ev=dict(feed_before_hpp="DN50", cip_feed="DN50", feed_after_hpp="DN40", cip_recirc="DN40",
                      permeate="DN25", cip_permeate="DN15", reject="DN20", cip_reject="DN40"),
              ref=r"PROJECT(2026)\RO90\RO-100-KLD\3D DESIGN\WTT-RO100-090-00-00.asm  (11 sub-assemblies -01..-11)"),
}

# Membrane element data (Hydranautics, as used by WTT)
MEMBRANES = {
    4: dict(model="CPA5-LD-4040", area_m2=7.9,  od_mm=100, len_mm=1016),
    8: dict(model="CPA5-LD-8040 / PRO-XR1 (stage 1) / PRO-LF1 (later stages)", area_m2=37.2, od_mm=201, len_mm=1016),
}

# Design flux by feed type (lmh, 3-year aged membrane, from WTT IMSDesign runs)
FLUX = {"brackish": 22.0, "raw": 23.0, "industrial": 16.5, "reject": 12.0, "nf": 18.0}

# Per-vessel feed flow targets (m3/h) for 8" x 6-element vessels (vessel arrangement sheets)
PER_VESSEL_FEED = {"brackish": 7.0, "raw": 10.0, "industrial": 7.0, "reject": 5.7, "nf": 6.0}

# Vessel pressure rating by stage index for multi-stage trains (WTT vessel overall data)
STAGE_PSI = {
    "brackish":   [300, 300, 450, 600, 600],
    "raw":        [300, 300, 300, 450, 600],
    "industrial": [300, 450, 600, 1000, 1500],
    "reject":     [1000, 1200, 1800, 1800, 1800],
    "nf":         [450, 450, 450, 600, 600],
}
# Per-stage recovery used to split vessels across stages (matches WTT arrays 18:8:4:2 etc.)
STAGE_RECOVERY = [0.60, 0.52, 0.50, 0.42, 0.35]

# ASME pipe table: DN -> (OD mm, wall SCH5, SCH10, SCH40)
PIPE = [
    ("DN8", 13.72, None, 1.65, 2.24), ("DN10", 17.15, None, 1.62, 2.31), ("DN15", 21.34, 1.65, 2.11, 2.77),
    ("DN20", 26.67, 1.65, 2.11, 2.87), ("DN25", 33.4, 1.65, 2.77, 3.38), ("DN32", 42.16, 1.65, 2.77, 3.56),
    ("DN40", 48.26, 1.65, 2.77, 3.68), ("DN50", 60.33, 1.65, 2.77, 3.91), ("DN65", 73.03, 2.11, 3.05, 5.16),
    ("DN80", 88.9, 2.11, 3.05, 5.49), ("DN100", 114.3, 2.11, 3.05, 6.02), ("DN125", 141.3, 2.77, 3.4, 6.55),
    ("DN150", 168.28, 2.77, 3.4, 7.11), ("DN200", 219.08, 2.77, 3.76, 8.18), ("DN250", 273.05, 3.4, 4.19, 9.27),
    ("DN300", 323.85, 3.96, 4.57, 9.53), ("DN350", 355.6, 3.96, 4.78, 9.53), ("DN400", 406.4, 4.19, 4.78, 9.53),
]
SCH_COL = {"SCH-5": 2, "SCH-10": 3, "SCH-40": 4}

# Grundfos CR/CRN families: (family, max flow m3/h at BEP region)
CRN_FAMILIES = [("CRN 1", 2.4), ("CRN 3", 4.5), ("CRN 5", 8.5), ("CRN 10", 13), ("CRN 15", 20), ("CRN 20", 28),
                ("CRN 32", 40), ("CRN 45", 58), ("CRN 64", 85), ("CRN 90", 120), ("CRN 120", 160), ("CRN 150", 200),
                ("CR 185", 240), ("CR 255", 330)]

VESSEL_PORT_LETTER = [("D", "DN40", 42.7), ("E", "DN50", 54.8), ("F", "DN65", 66.9), ("G", "DN80", 82.8)]


# ----------------------------------------------------------------------------
# Prompt parsing
# ----------------------------------------------------------------------------
def parse_prompt(text):
    t = text.lower()
    out = {}
    m = re.search(r"(\d+(?:\.\d+)?)\s*(kld|m3/?d(?:ay)?|cum/?day)", t)
    if m:
        out["kld"] = float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*mld", t)
    if m:
        out["kld"] = float(m.group(1)) * 1000
    m = re.search(r"(\d+(?:\.\d+)?)\s*(m3/?h(?:r)?|cum/?hr|m³/h)", t)
    if m and "kld" not in out:
        out["perm_m3h"] = float(m.group(1))
    m = re.search(r"(\d{2,3})\s*%\s*(?:recovery|rec)|recovery\s*(?:of\s*)?(\d{2,3})\s*%", t)
    if m:
        out["recovery"] = float(m.group(1) or m.group(2))
    m = re.search(r"(\d{3,6})\s*(ppm|mg/l|tds)", t)
    if m:
        out["tds"] = float(m.group(1))
    m = re.search(r"(\d{1,2})\s*(?:hrs|hours|h)\b", t)
    if m:
        out["hours"] = float(m.group(1))
    # client / project first, so that words inside a client name ("Textiles") do not steer the feed type
    m = re.search(r"wtt-?\s?(\d{4})", t)
    if m:
        out["project"] = "WTT-" + m.group(1)
    m = re.search(r"(?:client|customer|for m/s|m/s)\s*[:=]?\s*([A-Za-z][A-Za-z0-9 &.-]{2,40}?)(?:\s*[,.;]|\s+wtt-|\s+ro\b|\s+plant|\s*$)", text, re.IGNORECASE)
    if m:
        out["client"] = m.group(1).strip()
        t = t.replace(out["client"].lower(), " ")
    if re.search(r"reject\s*ro|brine|concentrate ro|high tds", t):
        out["feed"] = "reject"
    elif re.search(r"\bnf\b|nanofilt", t):
        out["feed"] = "nf"
    elif re.search(r"brackish|domestic|drinking|mini ro|bore ?well|well water|ground ?water", t):
        out["feed"] = "brackish"
    elif re.search(r"raw water|river|surface water|canal", t):
        out["feed"] = "raw"
    elif re.search(r"etp|cetp|effluent|industrial|textile|dye|waste|mbr|uf permeate", t):
        out["feed"] = "industrial"
    return out


# ----------------------------------------------------------------------------
# Sizing helpers
# ----------------------------------------------------------------------------
def pick_pipe(flow_m3h, vmax, schedule):
    """Smallest ASME DN whose ID gives velocity <= vmax at flow."""
    q = flow_m3h / 3600.0
    req_id = math.sqrt(4 * q / (math.pi * vmax)) * 1000.0 if q > 0 else 0
    col = SCH_COL[schedule]
    for row in PIPE:
        wall = row[col]
        if wall is None:
            continue
        idm = row[1] - 2 * wall
        if idm >= req_id:
            v = q / (math.pi * (idm / 2000.0) ** 2) if idm > 0 else 0
            return dict(dn=row[0], od_mm=row[1], wall_mm=wall, id_mm=round(idm, 2), velocity=round(v, 2), required_id_mm=round(req_id, 1))
    row = PIPE[-1]
    return dict(dn=row[0], od_mm=row[1], wall_mm=row[col], id_mm=row[1] - 2 * row[col], velocity=None, required_id_mm=round(req_id, 1))


def pipe_by_dn(dn, flow_m3h, schedule):
    """Pipe dict for a DN chosen by WTT practice (velocity reported for information)."""
    col = SCH_COL[schedule]
    for row in PIPE:
        if row[0] == dn:
            wall = row[col] or row[3]
            idm = row[1] - 2 * wall
            v = (flow_m3h / 3600.0) / (math.pi * (idm / 2000.0) ** 2)
            return dict(dn=dn, od_mm=row[1], wall_mm=wall, id_mm=round(idm, 2), velocity=round(v, 2), required_id_mm=None)
    return pick_pipe(flow_m3h, 2.4, schedule)


def schedule_for(bar):
    if bar <= 16:
        return "SCH-5"
    if bar <= 25:
        return "SCH-10"
    return "SCH-40"


def port_letter(flow_m3h):
    q = flow_m3h / 3600.0
    for letter, dn, idmm in VESSEL_PORT_LETTER:
        v = q / (math.pi * (idmm / 2000.0) ** 2)
        if v <= 2.4:
            return letter, dn
    return "G", "DN80"


def pick_hpp(flow_m3h, head_bar):
    fam = next((f for f, qmax in CRN_FAMILIES if flow_m3h <= qmax), CRN_FAMILIES[-1][0])
    head_m = head_bar * 10.2
    kw = flow_m3h * head_m * 1000 * 9.81 / 3600.0 / 1000.0 / 0.62  # hydraulic / efficiency
    motor = next((m for m in (0.75, 1.1, 1.5, 2.2, 3, 4, 5.5, 7.5, 11, 15, 18.5, 22, 30, 37, 45, 55, 75, 90, 110, 132, 160) if m >= kw * 1.15), 160)
    return dict(family=fam, flow_m3h=round(flow_m3h, 2), head_bar=round(head_bar, 1), shaft_kw=round(kw, 2), motor_kw=motor,
                moc="SS316", note="confirm stage count on Grundfos product selection (CRN x-yy)")


def mini_ro_design(kld, inputs):
    std = MINI_RO[int(kld)]
    perm = std["perm"]
    feed = std["feed"]
    hours = std["hours"]
    mem = MEMBRANES[std["elem_size"]]
    elements = std["vessels"] * std["elems_per_vessel"]
    flux = perm * 1000 / (elements * mem["area_m2"])
    hpp_bar = std["hpp_bar"]
    ev = std["ev"]
    recirc = round(max(std["hpp_flow"] - feed, 0.3), 2)
    # Line sizes follow the RO90 electro-valve / P&ID practice (e.g. DN50 PVC-U feed, DN40 SS316 after HPP at 100 KLD)
    lines = {
        "feed_before_hpp": dict(flow=std["hpp_flow"], material="PVC-U PN10", schedule="PN10", **pipe_by_dn(ev["feed_before_hpp"], std["hpp_flow"], "SCH-5")),
        "feed_after_hpp":  dict(flow=round(std["hpp_flow"] + 1.0, 2), material="SS316 SCH-10", schedule="SCH-10", **pipe_by_dn(ev["feed_after_hpp"], std["hpp_flow"] + 1.0, "SCH-10")),
        "permeate":        dict(flow=perm, material="SS316 SCH-05", schedule="SCH-5", **pipe_by_dn(ev["permeate"], perm, "SCH-5")),
        "reject":          dict(flow=round(feed - perm, 2), material="SS316 SCH-05", schedule="SCH-5", **pipe_by_dn(ev["reject"], feed - perm, "SCH-5")),
        "concentrate_recirculation": dict(flow=recirc, material="SS316 SCH-05", schedule="SCH-5", **pipe_by_dn(ev["reject"], recirc, "SCH-5")),
        "cip_feed":        dict(flow=std["hpp_flow"], material="PVC-U PN10", schedule="PN10", **pipe_by_dn(ev["cip_feed"], std["hpp_flow"], "SCH-5")),
        "cip_recirculation": dict(flow=std["hpp_flow"], material="SS316 SCH-10", schedule="SCH-10", **pipe_by_dn(ev["cip_recirc"], std["hpp_flow"], "SCH-10")),
        "drain_sampling":  dict(flow=0.9, material="SS316 SCH-05", schedule="SCH-5", **pipe_by_dn("DN15", 0.9, "SCH-5")),
    }
    rows = 2 if std["vessels"] > 4 else 1
    cols = math.ceil(std["vessels"] / rows)
    vessel_len = 1.12 if std["elem_size"] == 4 else 1.50
    pitch = 0.175 if std["elem_size"] == 4 else 0.30
    return dict(
        family="RO90 mini RO (standard)", standard_kld=int(kld),
        process=dict(permeate_m3h=perm, feed_m3h=feed, reject_m3h=round(feed - perm, 2), hours_per_day=hours,
                     recovery_pct=round(perm / feed * 100, 1), flux_lmh=round(flux, 1), hpp_flow_m3h=std["hpp_flow"],
                     hpp_pressure_bar=hpp_bar, feed_tds_ppm=inputs.get("tds", 2000), feed_type=inputs.get("feed", "brackish"),
                     chemistry="HCl/H2SO4 dosing to pH 6.0 before RO, antiscalant 1 LPH, NaOH post-dosing"),
        membranes=dict(model=std["membrane"], size_in=std["elem_size"], elements=elements, area_m2=mem["area_m2"]),
        array=[dict(stage=1, vessels=math.ceil(std["vessels"] / 2), elems_per_vessel=1, psi=std["psi"], feed_m3h=std["hpp_flow"],
                    port="end port + side port", vessel_part=("DHIVAKAR\\MINI RO-00\\RO-20-KLD\\RO_END_Port _01.par" if std["elem_size"] == 4 else "DHIVAKAR\\MINI RO-00\\RO-100-KLD\\3D DESIGN\\PV_300PSI_2D6D_1E.par")),
               dict(stage=2, vessels=std["vessels"] - math.ceil(std["vessels"] / 2), elems_per_vessel=1, psi=std["psi"], feed_m3h=round(std["hpp_flow"] * 0.65, 2),
                    port="end port + side port", vessel_part=("DHIVAKAR\\MINI RO-00\\RO-20-KLD\\RO_END_Port _01.par" if std["elem_size"] == 4 else "DHIVAKAR\\MINI RO-00\\RO-100-KLD\\3D DESIGN\\PV_300PSI_2D6D_1E.par"))],
        pumps=dict(hpp=dict(model=std["hpp"], flow_m3h=std["hpp_flow"], head_bar=hpp_bar, motor_kw=std["hpp_kw"], moc="SS316", make="Grundfos CRN, VFD operated"),
                   dosing=dict(antiscalant_lph=1, acid_lph=10 if kld >= 60 else 2, caustic_lph=2, cip_pump="CIP via HPP + solenoid valves")),
        prefilter=dict(type=("Cartridge filter, 5 micron, PVC-U 2in union housing" if kld <= 20 else "Cartridge filter, 5 micron, 20in SS316 housing"),
                       flow_m3h=std["hpp_flow"],
                       part=("DHIVAKAR\\MINI RO-00\\RO-100-KLD\\3D DESIGN\\705622-01.asm" if kld <= 20 else "PROJECT(2026)\\RO90\\RO-60-KLD\\3D DESIGN\\CARTRIDGE FILTER_9M3HR.par")),
        cip=dict(tank_liters=250 if kld >= 60 else 150, chemicals="citric 20 LPH, caustic 15 LPH dosing to CIP tank"),
        valves=dict(electro_valves=std["ev"], manual="BV 301-312 PVC-U/SS316, GV 301-302 PN25 reject throttling, NRV 301/201/202, sampling BV DN8"),
        instruments=dict(pt="PT 301-304 (0-7, 0-10, 0-25, 0-25 bar)", rotameters="RM 301 feed 0-4, RM 302 reject 0-0.7, RM 303 permeate 0-6 m3/h", ph="pH 301/302"),
        lines=lines,
        skid=dict(length_mm=std["skid_mm"][0], width_mm=std["skid_mm"][1], height_mm=std["skid_mm"][2],
                  frame="SS316 50x50x3 square tube + 50x30x3 rectangular tube, adjustable feet M16 x 100",
                  layout=dict(rows=rows, cols=cols, vessel_len_m=vessel_len, pitch_m=pitch, vessel_axis="X")),
        electrical=dict(connected_load_kw=std["kw"], specific_energy_kwh_m3=round(std["kw"] * 0.85 / perm, 2)),
        reference=dict(base_design=std["ref"], note="Copy this standard as the starting point; only piping tags/project number change."),
    )


def custom_design(kld, inputs):
    feed_type = inputs.get("feed", "brackish")
    hours = inputs.get("hours", 20 if kld <= 500 else 24)
    perm = inputs.get("perm_m3h") or kld / hours
    recovery = inputs.get("recovery") or {"brackish": 75, "raw": 75, "industrial": 90, "reject": 60, "nf": 85}[feed_type]
    recovery = recovery / 100.0
    feed = perm / recovery
    reject = feed - perm
    elem_size = 8 if perm > 1.5 else 4
    mem = MEMBRANES[elem_size]
    flux = FLUX[feed_type]
    elements = math.ceil(perm * 1000 / (flux * mem["area_m2"]))
    # Elements per vessel: small brackish/raw trains (feed <= 9 m3/h) follow the RO90 practice of
    # single-element vessels in parallel; industrial/reject trains and larger plants use multi-element
    # 8" vessels (6E when feed >= 20 m3/h, shorter vessels below that, as in WTT-0871's 5E/3E arrays).
    if elem_size == 4:
        epv = 1
    elif feed <= 9.0 and feed_type in ("brackish", "raw"):
        epv = 1
    elif feed >= 20:
        epv = 6
    elif feed >= 12:
        epv = 5
    elif feed >= 6:
        epv = 4
    else:
        epv = 3
    per_vessel = PER_VESSEL_FEED[feed_type] * epv / 6.0 if epv > 1 else (2.7 if elem_size == 8 else 1.3)
    tds = inputs.get("tds", 2000)
    pressure = 10.0 + tds / 1000.0 * 0.8   # crude feed-pressure estimate (bar)

    def vessel_part(psi):
        if epv == 6:
            return f"SE LIBRARIES\\RO PRESSURE VESSEL\\PROTEC\\{psi} PSI\\PROTEC_PV_{psi}PSI_STDPORT_6E.par"
        if epv == 1:
            return ("DHIVAKAR\\MINI RO-00\\RO-100-KLD\\3D DESIGN\\PV_300PSI_2D6D_1E.par" if elem_size == 8
                    else "DHIVAKAR\\MINI RO-00\\RO-20-KLD\\RO_END_Port _01.par")
        return f"PLACEHOLDER:{elem_size}IN:{epv}E:{psi}PSI"

    stages = []
    if epv == 1:
        # RO90 style: two stages in parallel groups (3+3 at 100 KLD), vessel count from flux and hydraulics
        total = max(2, math.ceil(elements), math.ceil(feed / per_vessel))
        n1 = math.ceil(total * 0.55)
        n2 = total - n1
        p1 = perm * n1 / total
        stages.append(dict(stage=1, vessels=n1, elems_per_vessel=1, psi=STAGE_PSI[feed_type][0], feed_m3h=round(feed, 2),
                           permeate_m3h=round(p1, 2), concentrate_m3h=round(feed - p1, 2), feed_per_vessel_m3h=round(feed / n1, 2),
                           flux_lmh=round(p1 * 1000 / (n1 * mem["area_m2"]), 1), feed_pressure_bar=round(pressure, 1),
                           port_letter="D", port_dn="DN40", booster_pump=False, vessel_part=vessel_part(STAGE_PSI[feed_type][0])))
        if n2 > 0:
            q2 = feed - p1
            stages.append(dict(stage=2, vessels=n2, elems_per_vessel=1, psi=STAGE_PSI[feed_type][1], feed_m3h=round(q2, 2),
                               permeate_m3h=round(perm - p1, 2), concentrate_m3h=round(q2 - (perm - p1), 2), feed_per_vessel_m3h=round(q2 / n2, 2),
                               flux_lmh=round((perm - p1) * 1000 / (n2 * mem["area_m2"]), 1), feed_pressure_bar=round(pressure, 1),
                               port_letter="D", port_dn="DN40", booster_pump=False, vessel_part=vessel_part(STAGE_PSI[feed_type][1])))
    else:
        # Multi-stage taper: each stage's feed per vessel ~ target, cumulative recovery reaches the target.
        q = feed
        cum_perm = 0.0
        for i, r in enumerate(STAGE_RECOVERY):
            n = max(1, round(q / per_vessel))
            p = min(q * r, perm - cum_perm)
            last = (i == len(STAGE_RECOVERY) - 1) or (perm - cum_perm - p < 0.12 * perm) or (q - p < per_vessel * 0.5)
            if last:
                p = perm - cum_perm          # final stage takes the remaining recovery
            conc = q - p
            stages.append(dict(stage=i + 1, vessels=n, elems_per_vessel=epv, psi=STAGE_PSI[feed_type][min(i, 4)],
                               feed_m3h=round(q, 2), permeate_m3h=round(p, 2), concentrate_m3h=round(conc, 2),
                               feed_pressure_bar=round(pressure, 1),
                               booster_pump=(i > 0 and feed_type in ("industrial", "reject")),
                               vessel_part=vessel_part(STAGE_PSI[feed_type][min(i, 4)])))
            cum_perm += p
            q = conc
            pressure += 11.0 if feed_type in ("industrial", "reject") else 1.5
            if last or cum_perm >= perm - 1e-6:
                break
        # Flux check: add vessels (stage 1 first) until the element count satisfies the design flux.
        needed = math.ceil(elements / epv)
        k = 0
        while sum(s["vessels"] for s in stages) < needed:
            stages[k % len(stages)]["vessels"] += 1
            k += 1
        for s in stages:
            s["feed_per_vessel_m3h"] = round(s["feed_m3h"] / s["vessels"], 2)
            s["flux_lmh"] = round(s["permeate_m3h"] * 1000 / (s["vessels"] * epv * mem["area_m2"]), 1)
            s["port_letter"], s["port_dn"] = port_letter(s["feed_m3h"] / max(1, math.ceil(s["vessels"] / 4)))
    vessels_total = sum(s["vessels"] for s in stages)
    elements = vessels_total * epv
    avg_flux = perm * 1000 / (elements * mem["area_m2"])

    hpp_bar = stages[0]["feed_pressure_bar"] + 2.0
    hpp = pick_hpp(feed, hpp_bar)
    boosters = [dict(stage=s["stage"], **pick_hpp(s["feed_m3h"], 11.5)) for s in stages if s["booster_pump"]]

    lines = {
        "ro_feed_pump_suction": dict(flow=feed, material="SS316L", schedule="SCH-5", **pick_pipe(feed, 1.2, "SCH-5")),
        "ro_feed_pump_delivery": dict(flow=feed, material="SS316L", schedule="SCH-5", **pick_pipe(feed, 2.4, "SCH-5")),
        "cartridge_filter_in_out": dict(flow=feed, material="SS316L", schedule="SCH-5", **pick_pipe(feed, 2.4, "SCH-5")),
        "hpp_suction": dict(flow=feed, material="SS316L", schedule="SCH-5", **pick_pipe(feed, 1.2, "SCH-5")),
        "hpp_delivery_stage1_feed": dict(flow=feed, material="SS316L", schedule=schedule_for(hpp_bar), **pick_pipe(feed, 2.4, schedule_for(hpp_bar))),
    }
    for s in stages[1:]:
        sch = schedule_for(s["feed_pressure_bar"])
        lines[f"stage{s['stage']}_feed"] = dict(flow=s["feed_m3h"], material="SS316L", schedule=sch, **pick_pipe(s["feed_m3h"], 2.4, sch))
    for s in stages:
        lines[f"stage{s['stage']}_permeate"] = dict(flow=s["permeate_m3h"], material="PVC-U PN10 / SS316L SCH-5", schedule="SCH-5", **pick_pipe(s["permeate_m3h"], 1.5, "SCH-5"))
    lines["common_permeate"] = dict(flow=perm, material="PVC-U PN10 / SS316L SCH-5", schedule="SCH-5", **pick_pipe(perm, 1.5, "SCH-5"))
    lines["final_reject"] = dict(flow=reject, material="SS316L", schedule=schedule_for(stages[-1]["feed_pressure_bar"]), **pick_pipe(reject, 2.4, schedule_for(stages[-1]["feed_pressure_bar"])))
    cip_flow = max(s["vessels"] for s in stages) * 8.0   # ~8 m3/h per 8" vessel for CIP
    lines["cip_feed"] = dict(flow=cip_flow, material="SS316L / PVC-U PN10", schedule="SCH-5", **pick_pipe(cip_flow, 2.4, "SCH-5"))

    # Skid geometry: vessels along X, racks with up to 6 rows, pitch 300 mm (8") / 175 mm (4")
    vessel_len = 6.56 if (elem_size == 8 and epv == 6) else (1.5 if elem_size == 8 else 1.12)
    pitch = 0.30 if elem_size == 8 else 0.175
    rows = min(6 if epv == 6 else 3, vessels_total)
    cols = math.ceil(vessels_total / rows)
    rack_len = vessel_len + 0.6
    rack_w = cols * pitch + 0.4
    rack_h = rows * pitch + 0.45
    skid_len = rack_len + (2.5 if epv == 6 else 1.2)   # pump + cartridge filter bay at feed end
    for ln in lines.values():
        ln["flow"] = round(ln["flow"], 2)
    return dict(
        family="Custom RO train (generated)", standard_kld=None,
        process=dict(permeate_m3h=round(perm, 2), feed_m3h=round(feed, 2), reject_m3h=round(reject, 2), hours_per_day=hours,
                     recovery_pct=round(recovery * 100, 1), flux_lmh=round(avg_flux, 1), hpp_flow_m3h=round(feed, 2),
                     hpp_pressure_bar=round(hpp_bar, 1), feed_tds_ppm=tds, feed_type=feed_type,
                     chemistry="acid to pH 6.0, antiscalant; SiO2/CaSO4 saturation to be checked in IMSDesign"),
        membranes=dict(model=mem["model"], size_in=elem_size, elements=elements, area_m2=mem["area_m2"], vessels=vessels_total),
        array=stages,
        pumps=dict(hpp=hpp, boosters=boosters, feed_pump=dict(flow_m3h=round(feed, 1), head_bar=4, moc="CI/SS316", note="RO feed pump before cartridge filter"),
                   dosing=dict(antiscalant_lph=round(max(1, feed * 0.1), 1), acid_lph=round(max(2, feed * 0.2), 1), caustic_lph=round(max(2, feed * 0.1), 1))),
        prefilter=dict(type="Cartridge filter 5 micron, multi-cartridge housing", flow_m3h=round(feed, 1),
                       part="EQUIPMENT\\CATRIDGE FILTERS (pick housing by flow) or PROJECT(2026)\\RO90\\RO-250-KLD\\3D-DESIGN\\REV-03\\CARTRIDGE FILTER_20M3HR.par"),
        cip=dict(tank_liters=int(round(max(500, vessels_total * 150), -2)), flow_m3h=cip_flow, chemicals="citric acid / NaOH, CIP pump + cartridge filter"),
        valves=dict(stage_isolation="PBFV/BFV at each stage feed & reject, NRV on permeate", reject_control="electric modulating valve + globe valve"),
        instruments=dict(pt="PT at HPP suction/delivery, each stage feed/reject, permeate", flow="EMFM on feed, permeate, reject; rotameter per stage permeate", quality="conductivity + pH on feed and permeate"),
        lines=lines,
        skid=dict(length_mm=int(skid_len * 1000), width_mm=int(rack_w * 1000), height_mm=int(rack_h * 1000),
                  frame="SS316 50x50x3 (<=12 vessels) or 75x75x3 / 80x80x3 (larger) square tube racks, 50x30x3 cross members, base plates",
                  layout=dict(rows=rows, cols=cols, vessel_len_m=vessel_len, pitch_m=pitch, vessel_axis="X")),
        electrical=dict(connected_load_kw=round(hpp["motor_kw"] + sum(b["motor_kw"] for b in boosters) + 2.0, 1)),
        reference=dict(base_design="closest WTT project by capacity (see find_reference.py)",
                       note="Preliminary layout generated from library parts; designer must route piping, add valves/instruments and verify against IMSDesign."),
    )


def design(inputs):
    kld = inputs.get("kld") or (inputs.get("perm_m3h", 0) * inputs.get("hours", 20))
    if not kld:
        raise SystemExit("capacity not understood: give --kld or a prompt like '100 KLD RO'")
    std = None
    if inputs.get("feed", "brackish") in ("brackish", "raw") and not inputs.get("force_custom"):
        for k in MINI_RO:
            if abs(kld - k) <= 0.1 * k:
                std = k
                break
    d = mini_ro_design(std, inputs) if std else custom_design(kld, inputs)
    d["inputs"] = dict(inputs, kld=kld)
    d["project"] = inputs.get("project") or "WTT-XXXX"
    d["client"] = inputs.get("client") or ""
    d["title"] = f"{d['project']} RO {int(round(kld))} KLD" + (f" - {d['client']}" if d["client"] else "")
    return d


def summary(d):
    p = d["process"]
    s = d["skid"]
    out = [f"# {d['title']}", "", f"Family: {d['family']}", "",
           "## Process basis",
           f"- Permeate {p['permeate_m3h']} m3/h ({d['inputs']['kld']:.0f} KLD at {p['hours_per_day']} h/day), feed {p['feed_m3h']} m3/h, reject {p['reject_m3h']} m3/h",
           f"- Recovery {p['recovery_pct']} %, average flux {p['flux_lmh']} lmh, feed TDS {p['feed_tds_ppm']} ppm ({p['feed_type']})",
           f"- HPP {p['hpp_flow_m3h']} m3/h at {p['hpp_pressure_bar']} bar", "",
           "## Membrane array"]
    for st in d["array"]:
        out.append(f"- Stage {st['stage']}: {st['vessels']} vessels x {st['elems_per_vessel']} element(s), {st['psi']} PSI"
                   + (f" (costing tool: {st['psi_costing']} PSI)" if st.get("psi_costing") and st["psi_costing"] != st["psi"] else "")
                   + (f", feed {st['feed_m3h']} m3/h" if st.get("feed_m3h") else "") + (f", {st['membrane']}" if st.get("membrane") else ""))
    if d.get("instruments_list"):
        out.append("")
        out.append("## Instruments / dosing (from costing tool)")
        for it in d["instruments_list"]:
            out.append(f"- {it['qty']:g} x {it['description']}" + (f" ({it['model'][:40]})" if it.get("model") else ""))
    out += ["", f"Membranes: {d['membranes']['elements']} x {d['membranes']['model']}", "",
            "## Pumps", f"- HPP: {json.dumps(d['pumps']['hpp'])}"]
    for b in d["pumps"].get("boosters", []):
        out.append(f"- Booster stage {b.get('stage')}: {b.get('model') or b.get('family')} {b.get('flow_m3h')} m3/h @ {b.get('head_bar')} bar"
                   + (f", {b['motor_kw']} kW" if b.get("motor_kw") else "") + (f", {b.get('working')}W+{b.get('standby')}S" if b.get("working") is not None else ""))
    fp = d["pumps"].get("feed_pump")
    if fp and (fp.get("model") or fp.get("family")):
        out.append(f"- Feed pump: {fp.get('model') or fp.get('family')} {fp.get('flow_m3h')} m3/h @ {fp.get('head_bar')} bar" + (f", {fp.get('working')}W+{fp.get('standby')}S" if fp.get("working") is not None else ""))
    out += ["", "## Line sizes"]
    for k, v in d["lines"].items():
        sch = v.get("schedule", "")
        spec = v.get("material", "") + ("" if not sch or sch in v.get("material", "") else " " + sch)
        out.append(f"- {k}: {v['dn']} {spec} ({v['flow']} m3/h, {v.get('velocity')} m/s)")
    out += ["", f"## Skid: {s['length_mm']} x {s['width_mm']} x {s['height_mm']} mm, {s['layout']['rows']} rows x {s['layout']['cols']} cols, {s['frame']}",
            "", f"Reference: {d['reference']['base_design']}", f"Note: {d['reference']['note']}"]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", help="free text requirement")
    ap.add_argument("--kld", type=float)
    ap.add_argument("--perm-m3h", type=float)
    ap.add_argument("--hours", type=float)
    ap.add_argument("--recovery", type=float, help="percent")
    ap.add_argument("--tds", type=float)
    ap.add_argument("--feed", choices=list(FLUX.keys()))
    ap.add_argument("--project")
    ap.add_argument("--client")
    ap.add_argument("--force-custom", action="store_true", help="skip the RO90 standard family even if capacity matches")
    ap.add_argument("--out", help="design JSON path")
    a = ap.parse_args()
    inputs = parse_prompt(a.prompt) if a.prompt else {}
    for k in ("kld", "hours", "recovery", "tds", "feed", "project", "client"):
        v = getattr(a, k)
        if v is not None:
            inputs[k] = v
    if a.perm_m3h:
        inputs["perm_m3h"] = a.perm_m3h
    if a.force_custom:
        inputs["force_custom"] = True
    d = design(inputs)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        print(f"design written: {a.out}")
    print(summary(d))


if __name__ == "__main__":
    main()
