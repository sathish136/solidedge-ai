"""RO / RRO / NF P&ID sheet in the WTT-0871 standard (reference: WTT-0871-300 RO SYSTEM).

    res = draw_ro(spec, area, out_dir, ctx, log, live)

spec = pid_sheet.build_spec(design, opts)   (stages, line labels, HPP, feed pump, dosing ...)
area = dict(code=300, title='RO SYSTEM', rows=[...wizard rows...])
ctx  = dict(tb=title block, sheet, prev_area, next_area)

Layout (process area x 8..420, y 90..357):
  top band      feed tank -> feed pumps (duty / standby) -> feed line y 318: chemical injection, static mixer,
                EMFM + conductivity, PI / PT, sampling, cartridge filter, PI / PT -> HPP (VFD) -> NRV / PT / BFV
  middle band   membrane array, stage by stage: feed header, vessels, concentrate collector, booster,
                per-stage permeate EMFM -> permeate collector
  bottom band   reject (PT, flow-control globe valve, EMFM) -> reject tank;  permeate -> permeate tank;
                CIP feed / return / flushing connections with pneumatic ball valves
"""
import os

from pid_std import Sheet, fmt, SCOPE_COLOR
from pid_sheet import _nice, NICE_Q, NICE_BAR

YF = 318.0                       # feed line


def _dn(spec, key, default="DN50"):
    L = spec["labels"].get(key)
    return L["code"].split("-")[0] if L else default


def _code(spec, key):
    L = spec["labels"].get(key)
    return (L["code"], L["q"]) if L else ("", None)


def draw_ro(spec, area, out_dir, ctx, log=None, live=True):
    say = log or (lambda m: None)
    code = area["code"]
    tb = ctx.get("tb") or {}
    proj = tb.get("project") or spec.get("project") or "WTT-XXXX"
    title = area.get("title") or "RO SYSTEM"
    name = {300: "RO", 700: "RRO", 800: "NF"}.get(code, "RO")
    dwgno = f"{proj}-{code}"
    S = Sheet(os.path.join(out_dir, f"{proj}-{code}-{title.replace(' ', '_')}.dwg"), base=code + 1, log=say, live=live)
    S.colour = (tb.get("colour") or "service") != "mono"
    rows = {r["id"]: r for r in (area.get("rows") or [])}
    scope = lambda key: (rows.get(key) or {}).get("scope") or "wtt"      # noqa: E731
    st = spec["stages"]
    feed, perm, rej = spec["feed"], spec["perm"], spec["reject"]
    say(f"{title}: {feed} m3/h feed, {len(st)} stage(s), HPP {spec['hpp']['model']}")

    # ------------------------------------------------------------------ feed tank + feed pumps
    t_feed = (rows.get("ro|tank_feed") or {}).get("tag") or f"T-{code + 1}"
    S.tank(14.0, 262.0, 62.0, 296.0, f"{name} FEED\\PTANK", t_feed, scope=scope("ro|tank_feed"), open_top=False)
    S.tag_at("LT", 52.0, 280.0, 52.0, 304.0)
    prv = ctx.get("prev_area")
    S.connector(28.0, 296.2, f"FROM {prv}" if prv else (spec.get("feed_from") or "FEED WATER"), "d", 1.15)
    fp = spec["feed_pump"]
    n_fp = int((rows.get("ro|feed") or {}).get("qty") or (1 + int(fp.get("standby") or 1)))
    duty = int((rows.get("ro|feed") or {}).get("duty") or 1)
    S.flange(63.6, 265.5)
    ds = _dn(spec, "suction", "DN65")
    r = S.pump_set(62.0, 265.5, min(n_fp, 3), duty, "SMP", code + 1, ds, _dn(spec, "feed"), YF, pitch=24.0, scope=scope("ro|feed"))
    S.tx(66.0, 262.0, f"{name} FEED PUMP  {fmt(fp['flow'])} m3/hr @ {fmt(fp['bar'])} bar", 0.95, "ml")
    x = r["x1"]
    S.refresh()

    # ------------------------------------------------------------------ feed line: dosing, mixer, EMFM, gauges, CF
    say("feed line: injection, static mixer, flow + conductivity, cartridge filter")
    x += 6.0
    S.service = "dosing"
    for d in [d for d in spec["dosing"] if d["point"] == "RO INLINE"]:
        S.ln(x, YF + 1.2, x, YF + 18.0, "P-PROCESS")
        S.arrow(x, YF + 0.4, "d", 1.4)
        S.boxed(x, YF + 20.2, d["chem"], 1.05, bold=False)
        S.tx(x - 1.3, YF + 9.5, f"Q={fmt(d['lph'])}LPH", 0.85, "mc", rot=90)
        S.tx(x + 1.3, YF + 9.5, "6MM HOSE -LDPE", 0.85, "mc", rot=90)
        S.tag_at("INV", x, YF + 5.0, x - 5.2, YF + 5.0, 3.8)
        x += 12.0
    S.service = "feed"
    if spec["dosing"]:
        S.blk("Clipboard18720", x + 1.5, YF, 6.0, rot=90, fit="w")
        S.tag_at("SM", x + 1.5, YF - 1.6, x + 1.5, YF - 6.2, 4.0)
        x += 12.0
    S.tx(x + 4.0, YF + 13.0, "(FLOW+ CONDUCTIVITY", 1.05, "bc", bold=True)
    S.tx(x + 4.0, YF + 11.2, "MEASUREMENT)", 1.05, "bc", bold=True)
    S.emfm(x + 4.0, YF, f"0-{fmt(_nice(feed * 1.2, NICE_Q))}", _dn(spec, "feed"))
    S.tag_at("CS", x + 9.0, YF, x + 9.0, YF - 6.0, 4.0)
    x += 18.0
    S.gauge(x, YF, "PI", "0-6 bar", side="u", stem=6.0)
    S.gauge(x + 5.0, YF, "PT", "0-6 bar", side="u", stem=6.0, valve=False)
    x += 11.0
    S.ln(x, YF, x, YF - 5.0, "P-PROCESS")
    S.valve("sbv", x, YF - 2.6, vertical=True, tag="auto", side="l")
    S.tx(x, YF - 6.2, "SAMPLING", 0.8, "tc")
    x += 8.0
    # cartridge filter (block nozzles near the top: line passes through the head)
    cf = (rows.get("ro|cf") or {}).get("tag") or f"CF-{code + 1}"
    S.equipment_blk("Clipboard13565", x + 4.0, YF - 5.6, 15.0, tag=cf, fit="h")
    S.tx(x + 4.0, YF - 14.5, "5 MICRONS", 1.0, "tc")
    x += 10.0
    S.gauge(x, YF, "PI", "0-6 bar", side="u", stem=6.0)
    S.gauge(x + 5.0, YF, "PT", "0-6 bar", side="u", stem=6.0, valve=False)
    x += 9.0
    S.valve("pbv", x, YF, tag="auto", side="d")
    S.tx(x, YF - 6.8, "LOW PRESSURE TRIP", 0.75, "tc")
    x += 7.0
    S.pl([(r["x1"], YF), (x, YF)])
    S.refresh()

    # ------------------------------------------------------------------ HPP
    hp = spec["hpp"]
    say(f"high pressure pump {hp['model']} {hp['flow']} m3/h @ {hp['bar']} bar")
    hx = x + 9.0
    nz = S.pump(hx, YF - 12.0, (rows.get("ro|hpp") or {}).get("tag") or f"HPP-{code + 1}", "hpp", scope("ro|hpp"), size=17.0)
    su, di = nz["suction"], nz["discharge"]
    S.pl([(x, YF), (x + 3.0, YF), (x + 3.0, su[1]), su], scope=scope("ro|hpp"))
    S.boxed(hx, nz["bbox"][3] + 2.2, "VFD", 0.95, bold=False, color=1)
    S.tx(hx, nz["bbox"][1] - 3.6, f"{fmt(hp['flow'])} m3/hr @ {fmt(hp['bar'])} bar", 0.95, "tc")
    xd = di[0] + 3.0
    S.pl([di, (xd + 20.0, di[1])])
    S.valve("nrv", xd + 3.0, di[1], tag="auto", side="u", dn=_dn(spec, "hp"))
    S.gauge(xd + 9.0, di[1], "PT", f"0-{_nice(spec['hp_bar'] * 1.6, NICE_BAR)} bar", side="u", stem=6.0)
    S.valve("bfv", xd + 15.0, di[1], tag="auto", side="u", dn=_dn(spec, "hp"))
    XT = xd + 20.0
    S.refresh()

    # ------------------------------------------------------------------ membrane array
    say(f"pressure vessel array: {', '.join(str(s['vessels']) for s in st)} vessels per stage")
    XH, XV0, XV1 = 150.0, 168.0, 232.0          # feed header, vessel ends
    XC, XEM, XPC = 242.0, 262.0, 290.0           # concentrate collector, permeate EMFM, permeate collector
    Y0, Y1 = 268.0, 152.0
    band = (Y0 - Y1) / len(st)
    S.pl([(xd + 20.0, di[1]), (XT, 276.0), (XH, 276.0), (XH, Y0 - 3.0)])
    c_, q_ = _code(spec, "hp")
    S.label((XH + XT) / 2, 276.0, c_, q_)
    S.arrow((XH + XT) / 2 - 18, 276.0, "l", 1.4)
    # CIP feed tees into the HP drop
    S.service = "cip"
    S.pl([(XT + 30.0, 290.0), (XT, 290.0)])
    S.dot(XT, 290.0)
    S.valve("pbv", XT + 8.0, 290.0, tag="auto", side="u")
    S.connector(XT + 30.0, 290.0, "FROM CIP TANK (CIP FEED)", "r", 1.05)
    perm_pts = []
    ylast = Y0 - 7.0
    for i, s in enumerate(st):
        top = Y0 - i * band
        nv = min(s["vessels"], 2 if len(st) <= 2 else 1)
        ys = [top - 7.0 - k * 12.5 for k in range(nv)]
        S.tx(XH - 2.5, ys[0] - 3.0, f"STAGE {s['stage']}: {s['vessels']} VESSEL", 1.05, "mr", bold=True)
        S.tx(XH - 2.5, ys[0] - 4.9, f"{spec['size_in']}\" x {s['epv']}M  {s['psi']} PSI", 0.95, "mr")
        for k, yv in enumerate(ys):
            S.blk("Clipboard22725", (XV0 + XV1) / 2, yv, XV1 - XV0 - 6.0, fit="w", layer="P-EQUIP",
                  color=SCOPE_COLOR.get(scope(f"ro|pv{s['stage']}"), 7))
            S.service = "feed"
            S.pl([(XH, yv), (XV0 + 2.0, yv)])
            S.arrow(XV0 + 2.0, yv, "r", 1.2)
            S.service = "reject"
            S.pl([(XV1 - 2.0, yv - 1.2), (XC, yv - 1.2)])              # concentrate
            S.service = "permeate"
            S.pl([(XV1 - 2.0, yv + 1.2), (XV1 + 3.0, yv + 1.2), (XV1 + 3.0, yv + 3.2)])     # permeate stub
            S.tx((XV0 + XV1) / 2, yv + 6.0, f"PV {s['stage']}S" + (f" ({s['vessels']} NOS)" if s["vessels"] > nv else ""), 0.95, "mc")
        S.service = "feed"
        S.pl([(XH, top - 3.0), (XH, ys[-1])])
        S.gauge(XH, ys[0] + 4.5, "PI", f"0-{_nice(s['bar'] * 1.6, NICE_BAR)} bar", side="l", stem=5.0, dn=None)
        S.service = "reject"
        S.pl([(XC, ys[0] - 1.2), (XC, ys[-1] - 1.2)])
        # stage permeate: collector stub -> EMFM -> permeate collector
        S.service = "permeate"
        yp = ys[0] + 3.2
        S.pl([(XV1 + 3.0, ys[-1] + 3.2), (XV1 + 3.0, yp)])
        S.pl([(XV1 + 3.0, yp), (XPC, yp)])
        S.emfm(XEM, yp, f"0-{fmt(_nice(s['perm'] * 1.25, NICE_Q))}", _dn(spec, f"s{s['stage']}_perm", "DN25"))
        S.gauge(XEM + 9.0, yp, "PT", "0-6 bar", side="u", stem=5.0, valve=False)
        S.tag_at("CS", XEM + 14.0, yp, XEM + 14.0, yp + 6.0, 3.8)
        S.dot(XPC, yp)
        perm_pts.append(yp)
        ylast = ys[-1]
        if i < len(st) - 1:
            S.service = "feed"                            # concentrate of stage i = feed of stage i + 1
            nxt_top = Y0 - (i + 1) * band
            yi = nxt_top + 1.5
            boost = st[i + 1]["booster"]
            c_, q_ = _code(spec, f"s{st[i + 1]['stage']}_feed")
            if boost:                                     # booster inline on the inter-stage line (flow right -> left)
                bk = f"ro|bp{st[i + 1]['stage']}"
                bz = S.pump(XV0 + 14.0, yi + 3.4, (rows.get(bk) or {}).get("tag") or f"BP-{code + i + 1}", "hpp", scope(bk),
                            size=10.0, mirror=True, tag_side="r")
                su, di = bz["suction"], bz["discharge"]
                S.pl([(XC, ys[-1] - 1.2), (XC, yi), (su[0] + 4.0, yi), (su[0] + 4.0, su[1]), su])
                S.pl([di, (di[0] - 3.0, di[1]), (di[0] - 3.0, yi), (XH, yi), (XH, nxt_top - 3.0)])
                S.valve("nrv", di[0] - 7.0, yi, tag=None, d=2.6)
                S.arrow(XH + 4, yi, "l", 1.2)
                if c_:
                    S.label((XC + su[0]) / 2 + 2, yi, c_, q_)
            else:
                S.pl([(XC, ys[-1] - 1.2), (XC, yi), (XH, yi), (XH, nxt_top - 3.0)])
                S.arrow(XH + 10, yi, "l", 1.3)
                if c_:
                    S.label((XH + XC) / 2 + 14, yi, c_, q_)
        S.refresh()
    # permeate collector -> permeate tank (bottom right)
    say("permeate header, reject line, CIP connections")
    S.service = "permeate"
    yb_ = min(perm_pts)
    S.pl([(XPC, max(perm_pts)), (XPC, 128.0)])
    S.gauge(XPC, 140.0, "PT", "0-6 bar", side="r", stem=5.0)
    S.valve("nrv", XPC, 148.0, vertical=True, tag="auto", side="l", dn=_dn(spec, "permeate"))
    c_, q_ = _code(spec, "permeate")
    S.label(XPC + 3.5, (yb_ + 150.0) / 2, c_, q_, vertical=True)
    # permeate flushing branch to CIP
    S.service = "cip"
    S.pl([(XPC, 158.0), (330.0, 158.0)])
    S.service = "permeate"
    S.dot(XPC, 158.0)
    S.valve("pbv", 312.0, 158.0, tag="auto", side="u")
    S.connector(330.0, 158.0, "TO CIP TANK (FLUSHING)", "r", 1.0)
    t_perm = (rows.get("ro|tank_perm") or {}).get("tag") or f"T-{code + 2}"
    S.tank(272.0, 96.0, 330.0, 124.0, f"{name} PERMEATE\\PTANK", t_perm, scope=scope("ro|tank_perm"))
    S.pl([(XPC, 128.0), (XPC, 124.4)])
    S.arrow(XPC, 124.2, "d", 1.4)
    S.tag_at("LT", 322.0, 116.0, 322.0, 130.0)
    nxt = ctx.get("next_area")
    S.pl([(330.0, 104.0), (352.0, 104.0)])
    S.flange(332.0, 104.0)
    S.connector(352.0, 104.0, f"TO {nxt}" if nxt else (spec.get("perm_to") or "TO STORAGE"), "r", 1.05)
    # reject: concentrate of the last stage -> PT, flow control, EMFM -> reject tank (bottom left)
    YR = 138.0
    S.service = "reject"
    S.pl([(XC, ylast - 1.2), (XC, YR), (96.0, YR), (96.0, 124.4)])
    S.arrow(96.0, 124.2, "d", 1.4)
    S.gauge(XC - 6.0, YR, "PT", f"0-{_nice(spec['hp_bar'] * 1.6, NICE_BAR)} bar", side="u", stem=5.0)
    S.valve("glv", XC - 14.0, YR, tag="auto", side="u", dn=_dn(spec, "reject"))
    S.emfm(XC - 30.0, YR, f"0-{fmt(_nice(rej * 1.25, NICE_Q))}", _dn(spec, "reject"), side="u")
    S.valve("sbv", XC - 42.0, YR, tag="auto", side="u")
    c_, q_ = _code(spec, "reject")
    S.label(XC - 64.0, YR, c_, q_)
    # CIP return from the reject line
    S.service = "cip"
    S.pl([(XC - 50.0, YR), (XC - 50.0, 146.0), (XC - 80.0, 146.0)])
    S.service = "reject"
    S.dot(XC - 50.0, YR)
    S.valve("pbv", XC - 64.0, 146.0, tag="auto", side="u")
    S.connector(XC - 80.0, 146.0, "TO CIP TANK (CIP RETURN)", "l", 1.0)
    t_rej = (rows.get("ro|tank_rej") or {}).get("tag") or f"T-{code + 3}"
    S.tank(70.0, 96.0, 126.0, 124.0, f"{name} REJECT\\PTANK", t_rej, scope=scope("ro|tank_rej"))
    S.tag_at("LT", 118.0, 116.0, 118.0, 130.0)
    S.pl([(126.0, 104.0), (150.0, 104.0)])
    S.flange(128.0, 104.0)
    S.connector(150.0, 104.0, spec.get("reject_to") or "TO RRO / ETP", "r", 1.05)
    S.refresh()

    # ------------------------------------------------------------------ tables, title, revisions
    rws = area.get("rows") or []
    equipment = [(r["tag"], r["desc"], r["moc"], f"{int(r['qty']):02d}", r["capacity"]) for r in rws
                 if r["group"] in ("pump", "equip", "dosing") and int(r.get("qty") or 0) > 0]
    tanks = [(r["tag"].replace("-", " "), r["desc"] + (f" - {r['capacity']}" if r["group"] == "ro" else ""), f"{int(r['qty']):02d}")
             for r in rws if r["group"] in ("tank", "ro") and int(r.get("qty") or 0) > 0]
    S.tables(equipment, tanks)
    kld = spec.get("kld")
    S.title(tb, f"{'REVERSE OSMOSIS SYSTEM' if code == 300 else title}({fmt(kld)} KLD)" if kld else title, dwgno, ctx.get("sheet", "01 of 01"))
    S.revisions(tb.get("notes"), tb.get("rev") or "00")
    say(f"saved {os.path.basename(S.dwg)}  ({len(S.T.items)} tags drawn)")
    res = S.finish(close=not live)
    res.update(code=code, title=title, drawing_no=dwgno)
    return res
