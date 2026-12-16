"""Complete RO Standard item tree (like WTT's Proposal Costing Module, without prices) plus the
hydraulic reference tables and the RO frame calculation, generated from a design JSON.

    items = build_items(design)     -> {"items": [...tree...], "reference": {...tables...}}

Rules follow the costing module's visible behaviour:
- pipe sizes from velocity: suction 1 m/s, delivery / lines 2 m/s, SCH 5S ASME SS316L;
- feed pump suction / delivery sets, cartridge filter outlet set, HP & booster pump connection
  sets, stage pressure-vessel piping sets, reject throttling set, permeate line set, CIP piping,
  pressure vessel hose connections, grooved pipe raw material, electrical BOM;
- RO frame: max 30 vessels per frame, 5 rows x 6 columns, 6.5 m length, 2.1 m width, 1.9 m height,
  standard 20-vessel skid BOM scaled by frame count (SHS 80x80x3 52.5 m, RHS 50x30x3 54.02 m,
  base/gusset plates 14.36 kg per frame).
Quantities are what the designer needs for the 3D model and the MR; prices are the ERP's job.
"""
import math

PIPE_ID = [("DN15", 18.04), ("DN20", 23.37), ("DN25", 30.10), ("DN32", 38.86), ("DN40", 44.96), ("DN50", 57.03), ("DN65", 68.81),
           ("DN80", 84.68), ("DN100", 110.08), ("DN125", 135.76), ("DN150", 162.74), ("DN200", 213.54), ("DN250", 266.25), ("DN300", 315.93)]
NPS = {"DN15": "1/2", "DN20": "3/4", "DN25": "1", "DN32": "1-1/4", "DN40": "1-1/2", "DN50": "2", "DN65": "2-1/2", "DN80": "3", "DN100": "4",
       "DN125": "5", "DN150": "6", "DN200": "8", "DN250": "10", "DN300": "12"}


def line(flow, v):
    """(required ID mm, DN) for a flow in m3/h at velocity v m/s."""
    if not flow or flow <= 0:
        return 0.0, "DN25"
    req = math.sqrt(4 * flow / 3600.0 / (math.pi * v)) * 1000.0
    for dn, idm in PIPE_ID:
        if idm >= req:
            return round(req, 2), dn
    return round(req, 2), "DN300"


def dn_down(dn, steps=1):
    names = [d for d, _ in PIPE_ID]
    i = max(0, names.index(dn) - steps) if dn in names else 0
    return names[i]


def pressure_class(bar):
    return "CLASS 150" if bar <= 19 else ("CLASS 300" if bar <= 50 else "CLASS 600")


def schedule_for(bar):
    return "SCH 5S" if bar <= 16 else ("SCH10" if bar <= 40 else "SCH40")


def row(no, desc, renamed="", flow="", rng="", model="", w=0, sb=0, ssb=0, children=None, note="", key=""):
    r = dict(no=str(no), description=desc, renamed=renamed, flow=flow, range=rng, model=model, w_qty=w, sb_qty=sb, ssb_qty=ssb, use=True, key=key)
    if note:
        r["note"] = note
    if children:
        r["children"] = children
    return r


def build_items(d):
    p = d.get("process", {})
    stages = d.get("array", [])
    n_st = len(stages)
    feed = float(p.get("feed_m3h") or 0)
    perm_total = float(p.get("permeate_m3h") or 0)
    hpp = d.get("pumps", {}).get("hpp", {}) or {}
    fp = d.get("pumps", {}).get("feed_pump", {}) or {}
    boosters = d.get("pumps", {}).get("boosters", []) or []
    mem = d.get("membranes", {}) or {}
    n_v = sum(int(s.get("vessels") or 0) for s in stages)
    hpp_bar = float(p.get("hpp_pressure_bar") or 12)
    items = []
    no = 0

    def nxt():
        nonlocal no
        no += 1
        return no

    # --- membranes (one row per stage like the tool) -------------------------------------
    for s in stages:
        items.append(row(nxt(), f"MEMBRANE-{s['stage']}", "RO MEMBRANE", 0, 0, s.get("membrane") or mem.get("model", ""),
                         int(s.get("vessels", 0)) * int(s.get("elems_per_vessel", 6)), key="membrane"))
    # --- pressure vessels per stage ------------------------------------------------------
    for s in stages:
        rng = s.get("costing_range_bar") or s.get("feed_pressure_bar") or ""
        items.append(row(nxt(), "PRESSURE VESSEL", "PRESSURE VESSEL", 0, rng, str(s.get("psi_costing") or s.get("psi")), int(s.get("vessels") or 0),
                         key="vessel", note=f"stage {s['stage']}, {s.get('elems_per_vessel', 6)} elements, Protec side-port"))
    # --- pumps ---------------------------------------------------------------------------
    if fp.get("model") or fp.get("family") or feed:
        items.append(row(nxt(), "FEED PUMP", "SURFACE MOUNTED PUMP", feed, fp.get("head_bar") or 4, fp.get("model") or fp.get("family") or "NK/NB 65-200",
                         fp.get("working", 1), fp.get("standby", 1), key="feed_pump"))
    items.append(row(nxt(), "HIGH PRESSURE PUMP", "HIGH PRESSURE PUMP", p.get("hpp_flow_m3h") or feed, hpp.get("head_bar") or hpp_bar,
                     hpp.get("model") or hpp.get("family") or "CRN", hpp.get("working", 1), hpp.get("standby", 0), key="hpp"))
    for i, b in enumerate(boosters, 1):
        items.append(row(nxt(), f"BOOSTER PUMP-{i}", "HIGH PRESSURE PUMP", b.get("flow_m3h"), b.get("head_bar"), b.get("model") or b.get("family") or "CRN",
                         b.get("working", 1), b.get("standby", 0), key="booster", note=f"stage {b.get('stage')}"))
    # --- dosing --------------------------------------------------------------------------
    dz = d.get("pumps", {}).get("dosing", {}) or {}
    dosing = [("RO DOSING PUMP -1", "H2SO4 / HCl", dz.get("acid_lph", 10), 2, "PSMa 10010"), ("RO DOSING PUMP -2", "BIOCIDE / NaOH", dz.get("caustic_lph", 5), 4, "CONC 0806"),
              ("RO DOSING PUMP -3", "ANTISCALANT", dz.get("antiscalant_lph", 10), 4, "PSMa 10010")]
    for desc, chem, lph, bar, model in dosing:
        items.append(row(nxt(), desc, "DOSING PUMP", lph, bar, model, 1, 0, 1 if desc.endswith("-1") else 0, key="dosing", note=chem))
    # --- instruments ---------------------------------------------------------------------
    items.append(row(nxt(), "LEVEL TRANSMITTER", "LEVEL TRANSMITTER", 0, 0, "RADAR 8 m, 24 VDC, 4-20 mA", 2, key="instrument"))
    items.append(row(nxt(), "LEVEL FLOAT", "LEVEL FLOAT", 0, 0, "FLOAT SWITCH 7 m cable", 2, key="instrument"))
    _, dn_feed = line(feed, 2)
    items.append(row(nxt(), "ELECTROMAGNETIC FLOWMETER - FEED", "ELECTROMAGNETIC FLOWMETER", round(feed), 0, f"EMFM {dn_feed} PN10 SS304, {round(feed)} m3/h", 1, key="instrument"))
    for s in stages:
        pf = float(s.get("permeate_m3h") or 0)
        _, dn = line(pf, 2)
        items.append(row(nxt(), f"ELECTROMAGNETIC FLOWMETER - PERMEATE - STAGE {s['stage']}", "ELECTROMAGNETIC FLOWMETER", round(pf), 0, f"EMFM {dn} PN10 SS316, {round(pf)} m3/h", 1, key="instrument"))
    items.append(row(nxt(), "PRESSURE TRANSMITTER - PRE-FILTER IN & OUT", "PRESSURE TRANSMITTER", 0, "0-10", "PT 0-10 bar DN8, 4-20 mA", 2, key="instrument"))
    pg_rows = 2
    for s in stages:
        fpb = float(s.get("feed_pressure_bar") or hpp_bar)
        rng = "0-25" if fpb <= 20 else ("0-40" if fpb <= 32 else "0-60")
        items.append(row(nxt(), f"PRESSURE TRANSMITTER - STAGE {s['stage']} - IN & OUT", "PRESSURE TRANSMITTER", 0, rng, f"PT {rng} bar DN8, 4-20 mA", 2, key="instrument"))
    items.append(row(nxt(), "PRESSURE GAUGE - PRE-FILTER - IN & OUT", "PRESSURE GAUGE", 0, "0-10", "PG 4in dial, 0-10 bar, DN15 BSP", 2, key="instrument"))
    for s in stages:
        fpb = float(s.get("feed_pressure_bar") or hpp_bar)
        rng = "0-25" if fpb <= 20 else ("0-40" if fpb <= 32 else "0-60")
        items.append(row(nxt(), f"PRESSURE GAUGE - STAGE {s['stage']} - IN & OUT", "PRESSURE GAUGE", 0, rng, f"PG 4in dial, {rng} bar, DN15 BSP", 2, key="instrument"))
        pg_rows += 2
    for s in stages[:3]:
        items.append(row(nxt(), f"PRESSURE GAUGE - PERMEATE {s['stage']}", "PRESSURE GAUGE", 0, "0-10", "PG 4in dial, 0-10 bar, DN15 BSP", 0, key="instrument"))
    items.append(row(nxt(), "PRESSURE GAUGE BALL VALVE", "BALL VALVE", 0, "DN15 / PG QTY + 3", "BV SS316 EPDM PN110 DN15 2-piece threaded", pg_rows + 3, key="valve"))
    items.append(row(nxt(), "Pressure Gauge Connections", "PRESSURE GAUGE CONNECTION SET", f"{pg_rows} PG / {pg_rows + 3} BV", "DN15 CONNECTION SET", "2 MTA + 1 FTA + 1 ELBOW + 0.4 m PIPE + 1 DN15xDN8 COUPLING / BV", 1, key="fitting"))
    items.append(row(nxt(), "pH SENSOR", "pH SENSOR", 0, 0, "pH sensor + transmitter", 1, key="instrument"))
    items.append(row(nxt(), "RO PRE-FILTER", "CARTRIDGE FILTER", round(feed, 2), 0, f"SS316 / 1 HOUSING / {max(5, math.ceil(feed / 3.5))} CARTRIDGES (5 micron)", 1, key="prefilter"))
    for i in (1, 2, 3):
        items.append(row(nxt(), f"RO DOSING TANK-{i}", "TANK", 0, 0, "LDPE 450 L conical top with lid", 1, key="tank"))
    # --- frames --------------------------------------------------------------------------
    frames = max(1, math.ceil(n_v / 30))
    rows_f = min(5, n_v) if n_v else 0
    cols_f = min(6, math.ceil(n_v / max(1, rows_f))) if n_v else 0
    items.append(row(nxt(), "RO SKID FRAME", "FRAME", 0, 0, f"SS316 / {rows_f} x {cols_f} / {frames} FRAME(S) / {n_v} VESSELS", frames * 2, key="frame"))
    for i in (1, 2, 3):
        items.append(row(nxt(), f"RO DOSING PUMP-{i} FRAME", "FRAME", 0, 0, "450LTR-TANK-AGITATOR FRAME", 1, key="frame"))
    for i in (1, 2, 3):
        items.append(row(nxt(), f"RO DOSING TANK-{i} FRAME", "TANK FRAME", 0, 0, "450LTR-TANK-AGITATOR FRAME", 1, key="frame"))
    # --- feed pump suction / delivery sets ----------------------------------------------
    half = feed / max(1, int(fp.get("working", 1) or 1) + int(fp.get("standby", 1) or 1)) if feed else 0
    _, dn_suc = line(feed, 1)
    _, dn_del = line(feed, 2)
    _, dn_suc_b = line(half, 1)
    _, dn_del_b = line(half, 2)
    n_fp = int(fp.get("working", 1) or 1) + int(fp.get("standby", 1) or 1)
    k = nxt()
    items.append(row(k, "RO Feed Pump Suction", "FEED PUMP SUCTION SET", feed, dn_suc, f"{dn_suc} / NPS {NPS.get(dn_suc,'')} / SCH 5S", 1, key="pipeset", children=[
        row(f"{k}.1", "RO Feed Pump Suction Line", "ROUND PIPE", feed, f"{dn_suc} / SCH 5S", f"PASMESS316LS05{dn_suc}-{NPS.get(dn_suc,'')}INERW", 3, note="metre"),
        row(f"{k}.2", "RO Feed Pump Suction Header End Caps", "END CAP", feed, f"{dn_suc} / SCH 5S / 2 HEADER ENDS", f"EDCPASMESS316LS05{dn_suc}", 2),
        row(f"{k}.3", "RO Feed Pump Suction Valve", "BUTTERFLY VALVE", round(half, 2), f"{dn_suc_b} / ASME / PN10 / DISC SS316", f"BFVASMECISS316PTFEPN10{dn_suc_b}", n_fp),
        row(f"{k}.4", "RO Feed Pump Suction Fittings", "ELBOW 90 DEGREE", round(half, 2), f"{dn_suc_b} / SCH 5S", f"ELASMESS316LS05{dn_suc_b}-90DEGSRSLWE", n_fp),
        row(f"{k}.5", "RO Feed Pump Suction Flanges", "FLANGE SET", 0, f"{dn_down(dn_suc_b)} / EN / PN10", "", n_fp),
        row(f"{k}.6", "RO Feed Pump Suction Valve Flanges", "FLANGE SET", 0, f"{dn_suc_b} / ASME / CLASS 150", "", 2 * n_fp),
        row(f"{k}.7", "RO Feed Pump Suction Reducer", "REDUCER", round(half, 2), f"{dn_suc_b}-{dn_down(dn_suc_b)}", f"RDASMESS316LS05{dn_suc_b}-{dn_down(dn_suc_b)}CRSLWE", n_fp),
        row(f"{k}.8", "RO Feed Pump Suction Stubend", "STUB END", round(half, 2), dn_down(dn_suc_b), f"SEASMESS316S05{dn_down(dn_suc_b)}SNTCSL", n_fp),
        row(f"{k}.9", "RO Feed Pump Suction Valve Stubend", "STUB END", round(half, 2), dn_suc_b, f"SEASMESS316LS05{dn_suc_b}SNTCSL", n_fp),
        row(f"{k}.10", "RO Feed Pump Suction Pipe Supports", "PIPE SUPPORT", round(half, 2), dn_suc_b, f"PCC-SASMESS316{dn_suc_b}", n_fp)]))
    k = nxt()
    items.append(row(k, "RO Feed Pump Delivery", "FEED PUMP DELIVERY SET", feed, dn_del, f"{dn_del} / NPS {NPS.get(dn_del,'')} / SCH 5S", 1, key="pipeset", children=[
        row(f"{k}.1", "RO Feed Pump Delivery Pipe", "ROUND PIPE", feed, f"{dn_del} / SCH 5S", f"PASMESS316LS05{dn_del}ERW", 15, note="metre"),
        row(f"{k}.2", "RO Feed Pump Delivery Header End Caps", "END CAP", feed, f"{dn_del} / SCH 5S / 2 HEADER ENDS", f"EDCPASMESS316LS05{dn_del}", 2),
        row(f"{k}.3", "RO Feed Pump Delivery NRV", "NON RETURN VALVE", round(half, 2), f"{dn_del_b} / EN / PN10", f"NRVENSS316{dn_del_b}WCVIBF", n_fp),
        row(f"{k}.4", "RO Feed Pump Delivery Pump End Flanges", "FLANGE SET", 0, f"{dn_down(dn_del_b)} / EN / PN10", "", n_fp),
        row(f"{k}.5", "RO Feed Pump Delivery Reducer", "REDUCER", round(half, 2), f"{dn_del_b}-{dn_down(dn_del_b)}", f"RDASMESS316LS05{dn_del_b}-{dn_down(dn_del_b)}CRSLWE", n_fp),
        row(f"{k}.6", "RO Feed Pump Delivery NRV Flanges", "FLANGE SET", 0, f"{dn_del_b} / EN / PN10", "", 2 * n_fp),
        row(f"{k}.7", "RO Feed Pump Delivery Stubend", "STUB END", round(half, 2), dn_down(dn_del_b), f"SEASMESS316LS05{dn_down(dn_del_b)}SNTCSL", n_fp),
        row(f"{k}.8", "RO Feed Pump Delivery Fittings", "ELBOW 90 DEGREE", round(half, 2), f"{dn_del_b} / SCH 5S / 1 PER 3 M", f"ELASMESS316LS05{dn_del_b}90DEGSRSLWE", 5),
        row(f"{k}.9", "RO Feed Pump Delivery NRV Valve Stubend", "STUB END", round(half, 2), dn_del_b, f"SEASMESS316S05{dn_del_b}SNTCSL", n_fp),
        row(f"{k}.10", "RO Feed Pump Delivery Pipe Supports", "PIPE SUPPORT", feed, f"{dn_del} / 1 PER 1.5 M", f"PCC-SASMESS316{dn_del}", 10),
        row(f"{k}.11", "RO Feed Pump Delivery Inline Dosing Unit Kit", "INLINE DOSING UNIT - IDU", feed, dn_del, f"IDU {dn_del}xDN15 SS316 PTFE lined spool 1500 mm", 1),
        row(f"{k}.12", "RO Feed Pump Delivery Static Mixer Kit", "STATIC MIXER", feed, f"{dn_del} / SS316L PIPE / SS304 FLANGE", "FABRICATED STATIC MIXER", 1),
        row(f"{k}.13", "RO Feed Pump Delivery IDU & SM Connecting Flanges", "FLANGE SET", 0, f"{dn_del} / ASME / CLASS 150", "", 2),
        row(f"{k}.14", "RO Feed Pump Delivery Flow Meter Stub Ends", "STUB END", feed, f"{dn_del} / ASME / SCH 5S", f"SEASMESS316LS05{dn_del}SNTCSL", 2),
        row(f"{k}.15", "RO Feed Pump Delivery Flow Meter EPDM Gaskets", "EPDM GASKET", feed, f"{dn_del} / EN / PN10 / EPDM", "EPDM GASKET", 2),
        row(f"{k}.16", "RO Feed Pump Delivery Groove Pipe", "GROOVED PIPE", feed, f"{dn_del} / 100 MM LENGTH", f"GPASMESS316L{dn_del}S4050MM", 1),
        row(f"{k}.17", "RO Feed Pump Delivery Victaulic Coupling", "VICTAULIC COUPLING", feed, dn_del, f"VCASMESS304EPDMPN64{dn_del}S-PFF", 1)]))
    k = nxt()
    items.append(row(k, "Cartridge Filter Outlet", "CARTRIDGE FILTER OUTLET SET", feed, f"{dn_del} / CLASS 150", f"{dn_del} / NPS {NPS.get(dn_del,'')} / SCH 5S", 1, key="pipeset", children=[
        row(f"{k}.1", "Cartridge Filter Outlet Pipe", "ROUND PIPE", feed, f"{dn_del} / SCH05", f"PASMESS316LS05{dn_del}ERW", 5, note="metre"),
        row(f"{k}.2", "Cartridge Filter Outlet Groove Pipe", "GROOVED PIPE", feed, f"{dn_del} / 100 MM LENGTH", f"GPASMESS316L{dn_del}S4050MM", 1),
        row(f"{k}.3", "Cartridge Filter Outlet Victaulic Coupling", "VICTAULIC COUPLING", feed, dn_del, f"VCASMESS304EPDMPN64{dn_del}S-PFF", 1),
        row(f"{k}.4", "Cartridge Filter Outlet Pipe Supports", "PIPE SUPPORT", feed, f"{dn_del} / 1 PER 1.5 M", f"PCC-SASMESS316{dn_del}", 4),
        row(f"{k}.5", "Cartridge Filter Outlet Flange", "FLANGE SET", feed, f"{dn_del} / ASME / CLASS 150", "", 2),
        row(f"{k}.6", "Cartridge Filter Outlet Stub End", "STUB END", feed, f"{dn_del} / ASME / CLASS 150", f"SEASMESS316LS05{dn_del}SNTCSL", 2),
        row(f"{k}.7", "Cartridge Filter Outlet EPDM Gasket", "EPDM GASKET", feed, f"{dn_del} / ASME / CLASS 150 / EPDM", "EPDM GASKET", 2)]))
    # --- HP & booster pump connection sets ----------------------------------------------
    k = nxt()
    conn_children = []
    pumps_conn = [("HIGH PRESSURE PUMP", 1, p.get("hpp_flow_m3h") or feed, int(hpp.get("working", 1) or 1), hpp_bar)] + \
                 [(f"BOOSTER PUMP-{i}", b.get("stage"), b.get("flow_m3h") or 0, int(b.get("working", 1) or 1), b.get("head_bar") or 10) for i, b in enumerate(boosters, 1)]
    for j, (name, st, fl, nw, bar) in enumerate(pumps_conn, 1):
        per = float(fl or 0) / max(1, nw)
        _, dn_br = line(float(fl or 0), 2)
        dn_pump = dn_down(dn_br)
        sch = "SCH10" if bar > 16 else "SCH 5S"
        pn = "EN PN16" if bar <= 16 else ("EN PN25" if bar <= 25 else "EN PN40")
        sub = []
        for side in ("IN", "OUT"):
            sub.append(row(f"{k}.{j}.{1 if side == 'IN' else 2}", f"Stage {st} {name} {side} Connection", "HIGH PRESSURE PUMP CONNECTION SET", fl,
                           f"BRANCH {dn_br} -> PUMP {dn_pump} / {sch} / {pn} / {round(per, 1)} M3/H PER WORKING PUMP", "", 1, children=[
                row(f"{k}.{j}.{1 if side == 'IN' else 2}.1", f"Stage {st} {name} {side} Branch Pipes", "ROUND PIPE", fl, f"{dn_br} / {sch} / 1 M PER CONNECTED PUMP", f"PASMESS316L{dn_br}ERW", nw, note="metre"),
                row(f"{k}.{j}.{1 if side == 'IN' else 2}.2", f"Stage {st} {name} {side} " + ("Ball Valve" if side == "IN" else "Non Return Valve (NRV)"), "BALL VALVE" if side == "IN" else "NON RETURN VALVE", fl, f"{dn_br} / {pressure_class(bar)} / WELDED END / SS316", "", nw),
                row(f"{k}.{j}.{1 if side == 'IN' else 2}.3", f"Stage {st} {name} {side} Reducers", "REDUCER", fl, f"{dn_br} x {dn_pump} / {sch} / {pressure_class(bar)}", f"RDASMESS316L{dn_br}-{dn_pump}CRSLWE", nw),
                row(f"{k}.{j}.{1 if side == 'IN' else 2}.4", f"Stage {st} {name} {side} Pump End Flange Sets", "FLANGE SET", fl, f"{dn_pump} / {pn}", "", nw),
                row(f"{k}.{j}.{1 if side == 'IN' else 2}.5", f"Stage {st} {name} {side} Pump End Stub Ends", "STUB END", fl, f"{dn_pump} / {sch} / SS316L", f"SEENSS316S10{dn_pump}SNTCSL", nw),
                row(f"{k}.{j}.{1 if side == 'IN' else 2}.6", f"Stage {st} {name} {side} Metallic Gaskets", "METALLIC GASKET", fl, f"{dn_pump} / {pn} / METALLIC", "", nw)]))
        conn_children.append(row(f"{k}.{j}", f"Stage {st} {name} Pump Connections", "HIGH PRESSURE PUMP CONNECTION SET", fl, f"{nw} CONNECTED PUMP(S) / IN & OUT", "", nw, children=sub))
    items.append(row(k, "High Pressure & Booster Pump Connection", "HIGH PRESSURE PUMP CONNECTION SET", f"{n_st} ACTIVE STAGE(S)", "EN PUMP FLANGE / LINE PN / METALLIC GASKET",
                     "1 DN LOWER PUMP CONNECTION; SPLIT: IN SS316 BALL VALVE / OUT SS316 WELDED NRV", 1, key="pipeset", children=conn_children))
    # --- stage pressure vessel piping sets ----------------------------------------------
    stage_lines = []
    for s in stages:
        fin = float(s.get("feed_m3h") or 0)
        fout = float(s.get("concentrate_m3h") or 0)
        bar_in = float(s.get("feed_pressure_bar") or hpp_bar)
        _, dn_in = line(fin, 2)
        _, dn_out = line(fout, 2)
        dn_in = s.get("in_dn") or dn_in
        dn_out = s.get("out_dn") or dn_out
        sch = schedule_for(bar_in)
        k = nxt()
        kids = []
        for side, dn, fl in (("IN", dn_in, fin), ("OUT", dn_out, fout)):
            n_pipe = 8 if side == "IN" else 6
            kids.append(row(f"{k}.{1 if side == 'IN' else 2}", f"Stage {s['stage']} Pressure Vessel {side}", "PRESSURE VESSEL LINE", fl, f"{dn} / {sch} / {pressure_class(bar_in)}", "", 1, children=[
                row(f"{k}.{1 if side == 'IN' else 2}.1", f"Stage {s['stage']} Pressure Vessel {side} Pipe", "ROUND PIPE", fl, f"{dn} / {sch}", f"PASMESS316{dn}ERW", n_pipe, note="metre"),
                row(f"{k}.{1 if side == 'IN' else 2}.2", f"Stage {s['stage']} Pressure Vessel {side} Elbows", "ELBOW 90 DEGREE", fl, f"{dn} / {sch} / 1 PER 2 M", f"ELASMESS316L{dn}90DEGSRSLWE", n_pipe // 2),
                row(f"{k}.{1 if side == 'IN' else 2}.3", f"Stage {s['stage']} Pressure Vessel {side} End Caps", "END CAP", fl, f"{dn} / {sch}", f"EDCPASMESS316L{dn}", 2),
                row(f"{k}.{1 if side == 'IN' else 2}.4", f"Stage {s['stage']} Pressure Vessel {side} Grooved Stubs", "GROOVED PIPE", fl, "DN50 / SCH40 / 100 MM / 1 PER VESSEL", "GPASMESS316LDN50-2INS40100MM", int(s.get("vessels") or 0)),
                row(f"{k}.{1 if side == 'IN' else 2}.5", f"Stage {s['stage']} Pressure Vessel {side} Victaulic Couplings", "VICTAULIC COUPLING", fl, "DN50 / 1 PER VESSEL", "VCASMESS316EPDMPN64DN50-2INS-PFF", int(s.get("vessels") or 0)),
                row(f"{k}.{1 if side == 'IN' else 2}.6", f"Stage {s['stage']} Pressure Vessel {side} Rectangle Tube Support", "RECTANGLE TUBE", fl, "50X30X3MM / 0.2 M PER 1 M PIPE", "RTISOSS31650X30MM3MMERW", round(n_pipe * 0.2, 1), note="metre"),
                row(f"{k}.{1 if side == 'IN' else 2}.7", f"Stage {s['stage']} Pressure Vessel {side} Pipe Clamps", "PIPE CLAMP", fl, f"{dn} / 1 PER 1.5 M", f"PCC-SASMESS316{dn}", math.ceil(n_pipe / 1.5))]))
        items.append(row(k, f"Stage {s['stage']} Pressure Vessel In & Out", "PRESSURE VESSEL PIPING SET", f"IN {fin:g} / OUT {fout:g}",
                         f"IN {bar_in:g} bar / OUT {max(0, bar_in - 0.3):g} bar", f"IN {dn_in} / OUT {dn_out}", 1, key="pipeset", children=kids))
        stage_lines.append(dict(stage=s["stage"], feed=fin, conc=fout, dn_in=dn_in, dn_out=dn_out, bar=bar_in))
    # --- reject throttling --------------------------------------------------------------
    rej = float(stages[-1].get("concentrate_m3h") or p.get("reject_m3h") or 0) if stages else float(p.get("reject_m3h") or 0)
    bar_rej = float(stages[-1].get("feed_pressure_bar") or hpp_bar) if stages else hpp_bar
    _, dn_rej = line(rej, 2)
    k = nxt()
    items.append(row(k, "Reject Throttling", "REJECT THROTTLING SET", rej, f"{bar_rej:g} bar / {pressure_class(bar_rej)}", f"{dn_rej} / NPS {NPS.get(dn_rej,'')} / SCH 10S", 1, key="pipeset", children=[
        row(f"{k}.1", "Reject Throttling Pipe", "ROUND PIPE", rej, f"{dn_rej} / SCH10", f"PASMESS316LS10{dn_rej}ERW", 10, note="metre"),
        row(f"{k}.2", "Reject Throttling Elbows", "ELBOW 90 DEGREE", rej, f"{dn_rej} / SCH10 / 1 PER 2 M", f"ELASMESS316LS10{dn_rej}90DEGSRSLWE", 5),
        row(f"{k}.3", "Reject Throttling Rectangle Tube Support", "RECTANGLE TUBE", rej, "50X30X3MM / 0.2 M PER 1 M PIPE", "RTISOSS31650X30MM3MMERW", 2, note="metre"),
        row(f"{k}.4", "Reject Throttling Pipe Clamps", "PIPE CLAMP", rej, f"{dn_rej} / 1 PER 1.5 M", f"PCC-SASMESS316{dn_rej}", 7),
        row(f"{k}.5", "Reject Throttling Auto Globe Valve Set", "AUTO GLOBE VALVE SET", rej, f"{dn_rej} / ASME / {pressure_class(bar_rej)} / FLANGED END", "", 1),
        row(f"{k}.6", "Reject Throttling Manual Globe Valve Set", "MANUAL GLOBE VALVE SET", rej, f"{dn_rej} / ASME / {pressure_class(bar_rej)} / FLANGED END", "", 1),
        row(f"{k}.7", "Reject Throttling Ball Valve Sets", "BALL VALVE SET", rej, f"{dn_rej} / ASME / {pressure_class(bar_rej)} / THREADED END", "", 2),
        row(f"{k}.8", "Reject Throttling Pneumatic Ball Valve Set", "PNEUMATIC BALL VALVE SET", rej, f"{dn_rej} / ASME / {pressure_class(bar_rej)} / WELDED END", "", 1)]))
    # --- permeate line ------------------------------------------------------------------
    perm_dns = []
    perm_children = []
    k = nxt()
    for s in stages:
        pf = float(s.get("permeate_m3h") or 0)
        _, dn = line(pf, 2)
        perm_dns.append(f"S{s['stage']} {dn}")
        perm_children.append(row(f"{k}.{s['stage']}", f"Stage {s['stage']} Permeate Line", "PERMEATE LINE", pf, f"{dn} / SCH05", f"PASMESS316LS05{dn}ERW", 1, children=[
            row(f"{k}.{s['stage']}.1", f"Stage {s['stage']} Permeate Pipe", "ROUND PIPE", pf, f"{dn} / SCH05", f"PASMESS316LS05{dn}ERW", 6, note="metre"),
            row(f"{k}.{s['stage']}.2", f"Stage {s['stage']} Permeate Elbows", "ELBOW 90 DEGREE", pf, f"{dn} / SCH05", f"ELASMESS316LS05{dn}90DEGSRSLWE", 3),
            row(f"{k}.{s['stage']}.3", f"Stage {s['stage']} Permeate Hose Collars", "HOSE COLLAR", pf, "DN25 / 2 PER VESSEL", "permeate_hose_coller_dn25", 2 * int(s.get("vessels") or 0)),
            row(f"{k}.{s['stage']}.4", f"Stage {s['stage']} Permeate Pipe Clamps", "PIPE CLAMP", pf, f"{dn} / 1 PER 1.5 M", f"PCC-SASMESS316{dn}", 4)]))
    _, dn_common = line(perm_total, 2)
    perm_children.append(row(f"{k}.{n_st + 1}", "Common Permeate Line", "PERMEATE LINE", perm_total, f"{dn_common} / SCH05", f"PASMESS316LS05{dn_common}ERW", 1, children=[
        row(f"{k}.{n_st + 1}.1", "Common Permeate Pipe", "ROUND PIPE", perm_total, f"{dn_common} / SCH05", f"PASMESS316LS05{dn_common}ERW", 10, note="metre"),
        row(f"{k}.{n_st + 1}.2", "Common Permeate Elbows", "ELBOW 90 DEGREE", perm_total, f"{dn_common} / SCH05", f"ELASMESS316LS05{dn_common}90DEGSRSLWE", 4),
        row(f"{k}.{n_st + 1}.3", "Common Permeate Flow Meter Stub Ends & Flanges", "FLANGE SET", perm_total, f"{dn_common} / ASME / CLASS 150", "", 2)]))
    items.append(row(k, "Permeate Line", "PERMEATE LINE SET", f"COMMON {perm_total:g}", f"STAGE 1-{n_st} / SCH05", " / ".join(perm_dns) + f" / COMMON {dn_common}", 1, key="pipeset", children=perm_children))
    # --- CIP piping ---------------------------------------------------------------------
    k = nxt()
    cip_children = []
    for s in stage_lines:
        cip_children.append(row(f"{k}.{s['stage']}", f"Stage {s['stage']} CIP IN & OUT", "CIP STAGE LINES", s["feed"], f"{s['dn_in']} / SCH10 / CLASS 150", "", 1, children=[
            row(f"{k}.{s['stage']}.1", f"Stage {s['stage']} CIP IN Pipe", "ROUND PIPE", s["feed"], f"{s['dn_in']} / SCH10", f"PASMESS316S10{s['dn_in']}ERW", 8, note="metre"),
            row(f"{k}.{s['stage']}.2", f"Stage {s['stage']} CIP IN Elbows", "ELBOW 90 DEGREE", s["feed"], f"{s['dn_in']} / SCH10 / 1 PER 2 M", f"ELASMESS316LS10{s['dn_in']}90DEGSRSLWE", 4),
            row(f"{k}.{s['stage']}.3", f"Stage {s['stage']} CIP OUT Pipe", "ROUND PIPE", s["conc"], f"{s['dn_out']} / SCH10", f"PASMESS316S10{s['dn_out']}ERW", 8, note="metre"),
            row(f"{k}.{s['stage']}.4", f"Stage {s['stage']} CIP OUT Elbows", "ELBOW 90 DEGREE", s["conc"], f"{s['dn_out']} / SCH10 / 1 PER 2 M", f"ELASMESS316LS10{s['dn_out']}90DEGSRSLWE", 4),
            row(f"{k}.{s['stage']}.5", f"Stage {s['stage']} CIP Rectangle Tube Support", "RECTANGLE TUBE", 0, "50X30X3MM / 0.2 M PER 1 M PIPE", "RTISOSS31650X30MM3MMERW", 3.2, note="metre"),
            row(f"{k}.{s['stage']}.6", f"Stage {s['stage']} CIP Pipe Clamps", "PIPE CLAMP", 0, "1 PER 1.5 M", "PCC-SASMESS316", 12)]))
    items.append(row(k, "CIP Piping", "CIP PIPING SET", f"{n_st} STAGES", "IN & OUT per stage", "SCH10 / CLASS 150", 1, key="pipeset", children=cip_children))
    # --- pressure vessel hose connections, grooved pipe raw material, electrical --------
    k = nxt()
    items.append(row(k, "Pressure Vessel Connection", "PRESSURE VESSEL CONNECTION SET", f"{n_v} VESSELS", "PERMEATE HOSE SETUP", "HOSE / VESSEL; GROOVED + COUPLINGS IN STAGE IN/OUT", 1, key="pipeset",
                     children=[row(f"{k}.{s['stage']}", f"Stage {s['stage']} Pressure Vessel Hose Connection", "PRESSURE VESSEL CONNECTION SET", 0, f"{s.get('vessels')} VESSEL HOSE SET(S)", "DN25 hose + collar + clamp per vessel", int(s.get("vessels") or 0)) for s in stages]))
    k = nxt()
    n_groove = 2 * n_v + 2
    items.append(row(k, "Grooved Pipe Raw Material", "GROOVED PIPE RAW MATERIAL", f"{round(n_groove * 0.1, 1)} m RAW", "x 1.3 buffer", f"SS316L SCH40 / {n_groove} GROOVED PIECE(S)", 1, key="pipeset", children=[
        row(f"{k}.1", "Grooved Pipe Raw Material - DN50 SCH40", "ROUND PIPE", 0, f"DN50 / SS316L / SCH40 / {2 * n_v} PIECES x 0.1 M", "PASMESS316LS40DN50-2INERW", round(2 * n_v * 0.1, 1), note="metre"),
        row(f"{k}.2", f"Grooved Pipe Raw Material - {dn_del} SCH40", "ROUND PIPE", 0, f"{dn_del} / SS316L / SCH40 / 2 PIECES x 0.1 M", f"PASMESS316LS40{dn_del}ERW", 0.2, note="metre"),
        row(f"{k}.3", "Grooved Pipe Raw Material Buffer 30%", "RAW MATERIAL BUFFER", 0, "BASE x 30%", "BUFFER", 1)]))
    items.append(row(nxt(), "Total Electrical", "ELECTRICAL BOM", feed, "12 Electrical Categories", "Control panel, VFDs, cables, instruments wiring", 1, key="electrical"))

    # --- reference tables -----------------------------------------------------------------
    def tbl(desc, fl, v):
        req, dn = line(fl, v)
        return dict(description=desc, flow=round(fl, 2), velocity=v, pipe_id=req, size=dn)
    ref = dict(
        permeate_reject=[dict(permeate=f"Permeate-{s['stage']}, Stage-{s['stage']}", permeate_flow=s.get("permeate_m3h"), reject=f"Reject-{s['stage']}, Stage-{s['stage']}", reject_flow=s.get("concentrate_m3h")) for s in stages],
        feed_pump_lines=[tbl(f"Feed Suction-{i}", feed, 1) for i in range(1, n_fp + 1)] + [tbl(f"Feed Delivery-{i}", feed, 2) for i in range(1, n_fp + 1)],
        permeate_lines=[tbl(f"Permeate-{s['stage']}, Stage-{s['stage']}", float(s.get("permeate_m3h") or 0), 2) for s in stages] + [tbl("Permeate COMMON", perm_total, 2)],
        hp_lines=[tbl("High pressure pump suction", float(p.get("hpp_flow_m3h") or feed), 1), tbl("High pressure pump delivery", float(p.get("hpp_flow_m3h") or feed), 2)] +
                 sum([[tbl(f"Booster pump-{i} suction", float(b.get("flow_m3h") or 0), 1), tbl(f"Booster pump-{i} delivery", float(b.get("flow_m3h") or 0), 2)] for i, b in enumerate(boosters, 1)], []),
        reject_lines=[tbl(f"Reject-{s['stage']}, Stage-{s['stage']}", float(s.get("concentrate_m3h") or 0), 2) for s in stages] + [tbl("Reject recirculation", 0, 2), tbl("Reject bypass", 0, 2)],
        frame=dict(vessels=n_v, frames=frames, max_per_frame=30, skid_length_m=6.5, rows=rows_f, cols=cols_f, width_m=2.1, height_m=1.9,
                   shs_80x80x3_m=round(52.5 * frames, 2), rhs_50x30x3_m=round(54.02 * frames, 2), plates_kg=round(14.36 * frames, 2),
                   note="Standard 20-vessel skid BOM: 12 SHS + 21 RHS per frame; quantities multiplied by frame count"),
        membranes=[s.get("membrane") or mem.get("model") for s in stages],
    )
    if d.get("costing_rows"):
        items = merge_saved(items, d["costing_rows"])
    return dict(items=items, reference=ref, count=len(items), source="costing tool (saved proposal)" if d.get("costing_rows") else "generated from the projection")


def _norm(s):
    s = " ".join(str(s or "").upper().replace("&", "AND").split())
    for suffix in (" COST", " COSTS", " SET"):
        if s.endswith(suffix):
            s = s[: -len(suffix)]
    return s


_PRICE = __import__("re").compile(r"(₹|Rs\.?|INR|EUR|€|\$)\s*[\d,]+(\.\d+)?\s*/?\s*", __import__("re").IGNORECASE)


def _no_price(s):
    """The web app shows no prices: drop currency amounts the tool embeds in model strings."""
    return _PRICE.sub("", str(s or "")).strip(" /-")


def merge_saved(generated, saved_rows):
    """When the proposal was saved in the costing tool, its own rows are the list (same order, same
    text, zero quantities included). Generated sub-rows are attached to the matching set rows."""
    if not saved_rows:
        return generated
    by_desc = {_norm(g["description"]): g for g in generated}
    by_renamed = {}
    for g in generated:
        by_renamed.setdefault(_norm(g["renamed"]), []).append(g)
    used = set()
    out = []
    for i, r in enumerate(saved_rows, 1):
        desc = r.get("description") or ""
        g = by_desc.get(_norm(desc))
        if g is None:
            # same renamed type, first unused (e.g. PRESSURE VESSEL rows in stage order)
            for cand in by_renamed.get(_norm(r.get("renamed") or r.get("type")), []):
                if id(cand) not in used:
                    g = cand
                    break
        if g is not None:
            used.add(id(g))
        w = r.get("w_qty") or 0
        sb = r.get("sb_qty") or 0
        ssb = r.get("ssb_qty") or 0
        model = _no_price(r.get("model")) or (g or {}).get("model", "")
        flow = r.get("flow") if r.get("flow") not in (None, "") else (g or {}).get("flow", "")
        rng = r.get("range") if r.get("range") not in (None, "") else (g or {}).get("range", "")
        it = row(r.get("no") or i, desc, r.get("renamed") or r.get("type") or (g or {}).get("renamed", ""), flow, rng,
                 model, w, sb, ssb, children=(g or {}).get("children"),
                 key=(g or {}).get("key", ""), note=(g or {}).get("note", ""))
        it["use"] = bool(w or sb or ssb)
        it["saved"] = True
        if it.get("children"):
            _renumber(it["children"], it["no"])
        out.append(it)
    return out


def _renumber(children, prefix):
    for j, c in enumerate(children, 1):
        c["no"] = f"{prefix}.{j}"
        if c.get("children"):
            _renumber(c["children"], c["no"])


def flatten(items, out=None):
    out = out if out is not None else []
    for it in items:
        out.append({k: v for k, v in it.items() if k != "children"})
        if it.get("children"):
            flatten(it["children"], out)
    return out
