#!/usr/bin/env python3
"""Generate an RO plant P&ID (self-contained HTML with SVG) from a project JSON.

Usage:
    called by generate.py when the project "system" is "RO"

Input keys (all optional except permeate_m3h) - see references/input_schema.md.
"""
import json, math, sys, html

DEFAULTS = {
    "project": "SAMPLE", "client": "", "drawing_no": "", "rev": "A",
    "permeate_m3h": 10.0, "recovery_pct": 75, "feed_tds": 1500, "source": "Borewell",
    "pretreatment": ["MGF", "ACF"], "dosing": ["Antiscalant", "SMBS"],
    "array": None, "elements_per_vessel": 6, "element_size": "8in", "element_area_ft2": None, "design_flux_lmh": 15,
    "hpp_bar": 14, "standby_feed_pump": True, "cip": True,
    "raw_tank_m3": None, "product_tank_m3": None, "permeate_divert": True,
}
PRETREAT = {
    "MGF": ("Multigrade filter", 10, "media"),
    "ACF": ("Activated carbon filter", 10, "carbon"),
    "SOFTENER": ("Softener", 20, "resin"),
    "IRF": ("Iron removal filter", 8, "media"),
}
STD_DIA = [400, 500, 600, 750, 900, 1000, 1200, 1300, 1400, 1500, 1600, 1800, 2000, 2200, 2500, 2800, 3000]
E = html.escape


def size(cfg):
    p = float(cfg["permeate_m3h"]); r = float(cfg["recovery_pct"]) / 100
    feed = p / r; rej = feed - p
    if not cfg["element_area_ft2"]:
        cfg["element_area_ft2"] = 80 if str(cfg["element_size"]).startswith("4") else 400
    area_m2 = cfg["element_area_ft2"] * 0.0929
    epv = int(cfg["elements_per_vessel"])
    arr = cfg["array"]
    if not arr:
        n_el = math.ceil(p * 1000 / (cfg["design_flux_lmh"] * area_m2))
        n_pv = max(1, math.ceil(n_el / epv))
        if n_pv == 1:
            arr = [1]
        elif n_pv == 2:
            arr = [1, 1]
        else:
            s2 = max(1, round(n_pv / 3)); arr = [n_pv - s2, s2]
    n_el = sum(arr) * epv
    flux = p * 1000 / (n_el * area_m2)
    filt = []
    for t in cfg["pretreatment"]:
        t = t.upper()
        name, vel, media = PRETREAT.get(t, (t, 10, "media"))
        d_req = math.sqrt(4 * (feed * 1.02) / vel / math.pi) * 1000
        dia = next((d for d in STD_DIA if d >= d_req), math.ceil(d_req / 100) * 100)
        filt.append((t, name, dia, vel, media))
    return dict(feed=feed, rej=rej, perm=p, arr=arr, epv=epv, n_el=n_el, flux=flux, filt=filt,
                raw_tank=cfg["raw_tank_m3"] or math.ceil(feed * 1.5),
                prod_tank=cfg["product_tank_m3"] or math.ceil(p * 1.5))


class Sheet:
    def __init__(s):
        s.o = []; s.eq = []; s.ins = []; s.n = {}
    def tag(s, pre):
        s.n[pre] = s.n.get(pre, 100) + 1
        return f"{pre}-{s.n[pre]}"
    def a(s, x):
        s.o.append(x)
    def path(s, d, cls="ln", arrow=False, halo=False):
        if halo:
            s.a(f'<path class="gap" d="{d}"/>')
        s.a(f'<path class="{cls}" d="{d}"{" marker-end=\"url(#ar)\"" if arrow else ""}/>')
    def text(s, x, y, t, cls="sub", anchor="middle"):
        s.a(f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}" text-anchor="{anchor}">{E(str(t))}</text>')
    def balloon(s, x, y, lx, ly, func, service, desc, tag=None):
        t = tag or s.tag(func)
        num = t.split("-", 1)[1]
        s.a(f'<path class="ld" d="M{lx:.0f} {ly:.0f}L{x:.0f} {y + (18 if ly > y else -18):.0f}"/>')
        s.a(f'<g class="bl"><circle cx="{x:.0f}" cy="{y:.0f}" r="18"/><text x="{x:.0f}" y="{y-3:.0f}">{E(func)}</text>'
            f'<text x="{x:.0f}" y="{y+10:.0f}">{E(num)}</text></g>')
        s.ins.append((t, service, desc))
        return t
    def valve(s, x, y, kind="v", rot=0):
        s.a(f'<use href="#{kind}" x="{x:.0f}" y="{y:.0f}" transform="rotate({rot} {x:.0f} {y:.0f})"/>')
    def pump(s, x, y, r=18):
        s.a(f'<circle class="eq" cx="{x}" cy="{y}" r="{r}"/><path d="M{x} {y-r}L{x+r} {y}L{x} {y+r}" fill="none" stroke="var(--ink)" stroke-width="1.5"/>')


def draw(cfg, z):
    S = Sheet()
    arr = z["arr"]; ROW0 = 330; PERM_Y = 250
    MAIN = max(560, ROW0 + max(arr) * 50 + 90)
    cur = 40
    heads = []
    # Raw water tank
    t = "T-101"; S.n["T"] = 101
    heads.append((20, "PRETREATMENT"))
    S.path(f"M95 {MAIN-270}V{MAIN-190}", arrow=True)
    S.text(105, MAIN - 276, f"From {cfg['source']}", "op", "start")
    S.a(f'<rect class="eq" x="40" y="{MAIN-190}" width="110" height="210" rx="4"/>')
    S.text(95, MAIN - 90, t, "tag"); S.text(95, MAIN - 73, "Raw water tank"); S.text(95, MAIN - 58, f"{z['raw_tank']} m³")
    S.eq.append((t, "Raw water tank", f"{z['raw_tank']} m³"))
    S.balloon(185, MAIN - 230, 150, MAIN - 170, "LT", "Raw water tank", "Level, feed pump low-level trip")
    cur = 150
    # Feed pumps
    px = cur + 70
    S.path(f"M{cur} {MAIN}H{px-18}")
    S.pump(px, MAIN)
    pt = "P-101"; S.n["P"] = 101
    if cfg["standby_feed_pump"]:
        S.path(f"M{cur+35} {MAIN}V{MAIN+80}H{px-18}"); S.pump(px, MAIN + 80)
        S.path(f"M{px+18} {MAIN+80}H{px+60}V{MAIN}"); S.valve(px + 38, MAIN + 80, "nrv")
        S.text(px, MAIN + 130, pt + "A/B", "tag"); S.text(px, MAIN + 146, "Feed pumps 1W+1S")
        S.eq.append((pt + "A/B", "Raw water feed pumps, 1W+1S", f"{z['feed']*1.02:.1f} m³/h @ 35 m"))
    else:
        S.text(px, MAIN + 50, pt, "tag"); S.text(px, MAIN + 66, "Feed pump")
        S.eq.append((pt, "Raw water feed pump", f"{z['feed']*1.02:.1f} m³/h @ 35 m"))
    S.path(f"M{px+18} {MAIN}H{px+90}"); S.valve(px + 38, MAIN, "nrv")
    S.balloon(px + 70, MAIN - 62, px + 70, MAIN, "PI", "Feed pump discharge", "Local pressure")
    cur = px + 90
    # Filters
    prev_filter = False
    for (code, name, dia, vel, media) in z["filt"]:
        riser = cur + (60 if prev_filter else 30); cx = riser + 70
        S.path(f"M{cur} {MAIN}H{riser}V260H{cx}V290", arrow=True)
        fill = {"carbon": "var(--carb)", "resin": "var(--resin)"}.get(media, "var(--media)")
        tg = S.tag("F")
        S.a(f'<rect class="eq" x="{cx-40}" y="290" width="80" height="180" rx="38"/>'
            f'<rect x="{cx-32}" y="360" width="64" height="80" style="fill:{fill}"/>')
        S.text(cx, 398, tg, "tag"); S.text(cx, 414, code)
        S.text(cx, MAIN + 30, f"Ø{dia}")
        S.path(f"M{cx} 470V{MAIN}")
        S.eq.append((tg, name, f"Ø{dia} mm, {vel} m/h"))
        cur = cx; prev_filter = True
    heads.append((cur + 20, "DOSING & FINE FILTRATION"))
    S.path(f"M{cur} {MAIN}H{cur+80}")
    S.valve(cur + 25, MAIN)
    S.balloon(cur + 60, MAIN - 62, cur + 60, MAIN, "FIT", "RO feed", "Feed flow")
    cur += 80
    # Dosing
    for chem in cfg["dosing"]:
        dx = cur + 45
        S.path(f"M{cur} {MAIN}H{cur+90}")
        S.path(f"M{dx} {MAIN+140}V{MAIN+114}M{dx} {MAIN+86}V{MAIN}", "ln ch")
        S.a(f'<circle class="eq" cx="{dx}" cy="{MAIN+100}" r="14"/>')
        S.text(dx, MAIN + 104, "M", "sub")
        S.valve(dx, MAIN + 50, "nrv", -90)
        dt = S.tag("DT"); dp = dt.replace("DT", "DP")
        S.a(f'<rect class="eq" x="{dx-30}" y="{MAIN+140}" width="60" height="60" rx="3"/>')
        S.text(dx, MAIN + 175, dt, "tag sm"); S.text(dx, MAIN + 220, chem); S.text(dx + 18, MAIN + 82, dp, "sub", "start")
        S.eq.append((f"{dt} / {dp}", f"{chem} tank & dosing pump", "100 L · 0–6 L/h"))
        cur += 90
    S.path(f"M{cur} {MAIN}H{cur+100}")
    dset = [d.upper() for d in cfg["dosing"]]
    if "SMBS" in dset:
        S.balloon(cur + 25, MAIN - 62, cur + 25, MAIN, "ORP", "RO feed after SMBS", "Free chlorine check, HPP trip on high")
    if any(c in dset for c in ("HCL", "ACID", "H2SO4")):
        S.balloon(cur + 50, MAIN - 122, cur + 50, MAIN, "pH", "RO feed", "pH control of acid dosing")
    S.balloon(cur + 75, MAIN - 62, cur + 75, MAIN, "CIT", "RO feed", "Feed conductivity")
    cur += 100
    # Cartridge filter
    cf = S.tag("CF")
    S.a(f'<rect class="eq" x="{cur}" y="{MAIN-60}" width="60" height="120" rx="12"/>')
    for i in range(4):
        S.a(f'<path d="M{cur+12+i*10} {MAIN-40}V{MAIN+40}" stroke="var(--rule)" stroke-width="2"/>')
    S.text(cur + 30, MAIN + 85, cf, "tag"); S.text(cur + 30, MAIN + 101, "5 µm cartridge")
    S.a(f'<path class="ld" d="M{cur-12} {MAIN}V{MAIN-70}H{cur+72}V{MAIN}M{cur+30} {MAIN-70}V{MAIN-104}"/>')
    S.balloon(cur + 30, MAIN - 122, cur + 30, MAIN - 104, "PDIT", "Across " + cf, "Cartridge ΔP alarm")
    n_cart = max(1, math.ceil(z["feed"] / 2.0))
    S.eq.append((cf, "Cartridge filter", f"5 µm, {n_cart} × 40″, SS316"))
    cur += 60
    # HPP
    S.path(f"M{cur} {MAIN}H{cur+56}")
    S.balloon(cur + 30, MAIN - 62, cur + 30, MAIN, "PSL", "HPP suction", "Low pressure trip")
    hx = cur + 80; S.pump(hx, MAIN, 24)
    hp = S.tag("P")
    S.text(hx, MAIN + 55, hp, "tag"); S.text(hx, MAIN + 71, "HP pump, VFD"); S.text(hx, MAIN + 86, f"{z['feed']:.1f} m³/h @ {cfg['hpp_bar']} bar")
    S.eq.append((hp, "High pressure pump with VFD", f"{z['feed']:.1f} m³/h @ {cfg['hpp_bar']} bar, SS316"))
    FX = hx + 110
    S.path(f"M{hx+24} {MAIN}H{FX}")
    S.valve(hx + 46, MAIN, "nrv")
    pit = S.balloon(hx + 80, MAIN + 70, hx + 80, MAIN, "PIT", "HPP discharge", "Feed pressure")
    S.balloon(hx + 80, MAIN - 62, hx + 80, MAIN, "PSH", "HPP discharge", "High pressure trip", tag="PSH-" + pit.split("-")[1])
    # RO array
    heads.append((FX + 10, "RO SYSTEM (SINGLE STAGE)" if len(arr) == 1 else f"RO SYSTEM ({':'.join(map(str, arr))} ARRAY)"))
    sx0 = FX + 20
    rows = lambda n: [ROW0 + k * 50 for k in range(n)]
    S.path(f"M{FX} {MAIN}V{ROW0+8}")
    for y in rows(arr[0]):
        S.path(f"M{FX} {y+8}H{sx0}")
    perm_paths = []; pv_i = 0
    for i, nv in enumerate(arr):
        sx = sx0 + i * 240
        ys = rows(nv)
        first_tag = None
        for y in ys:
            pv = S.tag("PV"); first_tag = first_tag or pv
            S.a(f'<rect class="eq" x="{sx}" y="{y-15}" width="200" height="30" rx="15"/>')
            S.text(sx + 100, y + 4, f"{pv} · {z['epv']} el.", "sm")
            S.path(f"M{sx+200} {y+8}H{sx+220}", "ln rj")
            perm_paths.append(f"M{sx+200} {y-8}H{sx+210}V{PERM_Y}")
        S.text(sx + 100, ys[-1] + 40, f"Stage {i+1} · {nv} PV")
        last = i == len(arr) - 1
        if not last:
            nys = rows(arr[i + 1])
            S.path(f"M{sx+220} {ys[0]+8}V{max(ys[-1], nys[-1])+8}", "ln rj")
            for y in nys:
                S.path(f"M{sx+220} {y+8}H{sx+240}", "ln rj")
            S.balloon(sx + 220 - 40, max(ys[-1], nys[-1]) + 80, sx + 220, max(ys[-1], nys[-1]) + 8, "PI", f"Stage {i+1} concentrate", "Interstage pressure")
    S.eq.append((f"PV-101…{S.n['PV']}", f"FRP pressure vessels, {':'.join(map(str, arr))} array", f"{str(cfg['element_size']).replace('in', '″')} × {z['epv']} elements, 300 psi"))
    S.eq.append(("—", f"RO membranes, {cfg['element_area_ft2']} ft²", f"{z['n_el']} nos"))
    # permeate
    sxl = sx0 + (len(arr) - 1) * 240; L = sxl + 220
    for d in perm_paths:
        S.path(d, "ln pm", halo=True)
    lastV = sxl + 210
    T2X = lastV + 270
    S.path(f"M{sx0+210} {PERM_Y}H{T2X}", "ln pm", arrow=True)
    S.balloon(lastV + 50, PERM_Y - 52, lastV + 50, PERM_Y, "FIT", "Permeate", "Permeate flow, recovery calc")
    S.balloon(lastV + 100, PERM_Y - 52, lastV + 100, PERM_Y, "CIT", "Permeate", "Permeate quality, drives divert valve")
    if cfg["permeate_divert"]:
        S.path(f"M{lastV+160} {PERM_Y}V{PERM_Y-110}", "ln pm", arrow=True)
        S.valve(lastV + 160, PERM_Y - 60, "cv", -90)
        x1 = S.tag("XV"); x2 = S.tag("XV")
        S.text(lastV + 172, PERM_Y - 116, "Off-spec permeate to drain", "op", "start")
        S.text(lastV + 172, PERM_Y - 56, x1, "sub", "start")
        S.valve(lastV + 215, PERM_Y, "cv"); S.text(lastV + 215, PERM_Y + 28, x2)
        S.ins.append((f"{x1} / {x2}", "Permeate", "Divert to drain / to tank"))
    # reject
    sxl = sx0 + (len(arr) - 1) * 240; L = sxl + 220
    RJ = MAIN + 60
    S.path(f"M{L} {ROW0+8}V{RJ}H{L+200}", "ln rj", arrow=True)
    S.valve(L + 60, RJ, "cv")
    fcv = S.tag("FCV"); S.text(L + 60, RJ + 30, fcv)
    S.balloon(L + 120, RJ - 62, L + 120, RJ, "FIT", "Reject", "Reject flow / recovery control")
    S.balloon(L + 40, RJ - 62 - 40, L, RJ - 40, "PI", "Reject", "Concentrate pressure")
    S.text(L + 200, RJ + 25, "Reject to drain / ETP", "op", "end")
    S.ins.append((fcv, "Reject", "Recovery control valve"))
    t2 = "T-102"
    S.a(f'<rect class="eq" x="{T2X}" y="{PERM_Y-40}" width="90" height="170" rx="4"/>')
    S.text(T2X + 45, PERM_Y + 50, t2, "tag"); S.text(T2X + 45, PERM_Y + 67, "Product"); S.text(T2X + 45, PERM_Y + 82, f"{z['prod_tank']} m³")
    S.path(f"M{T2X+45} {PERM_Y+130}V{PERM_Y+170}", "ln pm", arrow=True)
    S.text(T2X + 45, PERM_Y + 188, "To product pumps", "op")
    S.balloon(T2X + 45, PERM_Y - 92, T2X + 45, PERM_Y - 40, "LT", "Product tank", "RO start/stop on level")
    S.eq.append((t2, "Product water tank", f"{z['prod_tank']} m³"))
    # CIP
    W = max(T2X + 130, L + 230)
    if cfg["cip"]:
        cx0 = sx0; cy0 = MAIN + 130
        S.a(f'<rect x="{cx0}" y="{cy0}" width="380" height="150" fill="none" stroke="var(--cip)" stroke-dasharray="4 4"/>')
        S.text(cx0 + 10, cy0 + 20, "CIP SKID", "tag cipt", "start")
        S.a(f'<rect class="eq" x="{cx0+20}" y="{cy0+40}" width="70" height="90" rx="3"/>')
        t3 = "T-103"; p3 = S.tag("P"); c3 = S.tag("CF")
        S.text(cx0 + 55, cy0 + 85, t3, "tag sm")
        S.path(f"M{cx0+90} {cy0+110}H{cx0+136}", "ln cp"); S.pump(cx0 + 154, cy0 + 110)
        S.text(cx0 + 154, cy0 + 144, p3)
        S.path(f"M{cx0+172} {cy0+110}H{cx0+220}", "ln cp")
        S.a(f'<rect class="eq" x="{cx0+220}" y="{cy0+85}" width="40" height="50" rx="8"/>')
        S.text(cx0 + 240, cy0 + 144, c3)
        S.path(f"M{cx0+260} {cy0+110}H{cx0+370}", "ln cp", arrow=True); S.text(cx0 + 280, cy0 + 102, "To RO feed", "op", "start")
        S.path(f"M{cx0+370} {cy0+50}H{cx0+55}V{cy0+40}", "ln cp", arrow=True); S.text(cx0 + 210, cy0 + 42, "Return from RO", "op", "start")
        cip_m3 = max(0.5, round(sum(arr) * 0.25 + 0.5, 1))
        S.eq.append((f"{t3} / {p3} / {c3}", "CIP tank, pump & filter", f"{cip_m3} m³ · {max(arr)*9} m³/h @ 3 bar · 5 µm"))
    H = MAIN + 300
    for x, h in heads:
        S.text(x, 34, h, "tag hd", "start")
    for x, _ in heads[1:]:
        S.a(f'<path d="M{x-10} 18V{H-30}" stroke="var(--rule)"/>')
    S.text(20, H - 12, "All instruments wired to RO PLC. HPP trips on PSL / PSH / ORP high. Sizes indicative - verify with membrane projection software.", "op", "start")
    return S, W, H


CSS = """
:root{color-scheme:light dark;--bg:light-dark(#f2f3f1,#121518);--paper:light-dark(#fff,#181c20);--ink:light-dark(#14181c,#e4e7ea);--mute:light-dark(#5b646c,#97a1aa);--rule:light-dark(#c9ced2,#343b42);--perm:light-dark(#1666c5,#5aa2f0);--rej:light-dark(#b5531b,#ef8a4c);--chem:light-dark(#9a2f7a,#d978bd);--cip:light-dark(#6d7780,#8f9aa4);--acc:light-dark(#ffd84a,#6b5a10);--media:light-dark(#e9ecee,#252b31);--carb:light-dark(#cfd3d6,#30363c);--resin:light-dark(#f3e7c6,#3a3320)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "IBM Plex Sans",system-ui,sans-serif;overflow-x:clip}
h1,h2{font-family:"IBM Plex Sans Condensed",sans-serif;font-weight:600;line-height:1.1;text-wrap:balance;margin:0}
.band{padding:clamp(20px,3vw,40px) max(4vw,14px)}.wrap{max-width:1400px;margin:0 auto}.scroll{overflow-x:auto}
.head{display:flex;flex-wrap:wrap;gap:8px 24px;align-items:end;justify-content:space-between;margin-bottom:14px}
.head h1{font-size:clamp(26px,4vw,42px)}.head p{margin:4px 0 0;color:var(--mute);font-size:15px}
.tools{display:flex;gap:8px}
button{font:600 15px "IBM Plex Sans",sans-serif;min-height:44px;padding:0 16px;border-radius:6px;border:1px solid var(--rule);background:var(--paper);color:var(--ink);cursor:pointer}
button[aria-pressed=true]{background:var(--ink);color:var(--paper)}button:focus-visible{outline:3px solid var(--perm);outline-offset:2px}
.sheet{background:var(--paper);border:1px solid var(--rule);border-radius:4px}
.sheet svg{display:block;width:100%;height:auto;min-width:900px}.sheet.full svg{max-width:none}
.hint{font-size:13px;color:var(--mute);margin:8px 0 0}
svg text{font-family:"IBM Plex Sans Condensed",sans-serif;fill:var(--ink)}
.ln{fill:none;stroke:var(--ink);stroke-width:2.2}.pm{stroke:var(--perm)}.rj{stroke:var(--rej)}.ch{stroke:var(--chem);stroke-width:1.6}.cp{stroke:var(--cip);stroke-dasharray:8 5;stroke-width:1.8}
.gap{fill:none;stroke:var(--paper);stroke-width:9}.eq{fill:var(--paper);stroke:var(--ink);stroke-width:2}
.bl circle{fill:var(--paper);stroke:var(--ink);stroke-width:1.5}.bl text{font-size:10.5px;text-anchor:middle}
.ld{stroke:var(--ink);stroke-width:1;stroke-dasharray:3 3;fill:none}
.tag{font-size:13px;font-weight:600}.hd{font-size:15px}.sm{font-size:11px}.cipt{fill:var(--cip)}.sub{font-size:11px;fill:var(--mute)}.op{font-size:11.5px;fill:var(--mute)}
.vl{fill:var(--paper);stroke:var(--ink);stroke-width:1.5}
.legend{display:flex;flex-wrap:wrap;gap:10px 28px;font-size:14px;margin-top:18px}.legend span{display:flex;align-items:center;gap:8px}
.legend i{display:inline-block;width:34px;border-top:3px solid var(--ink)}.legend svg{width:26px;height:22px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,520px),1fr));gap:28px}h2{font-size:22px;margin-bottom:12px}
table{width:100%;border-collapse:collapse;background:var(--paper);font-size:14px}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--rule);vertical-align:top}
th{font-weight:600;font-size:13px;color:var(--mute)}td:first-child{font-weight:600;white-space:nowrap}
.basis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:1px;background:var(--rule);border:1px solid var(--rule);margin-bottom:28px}
.basis div{background:var(--paper);padding:12px 14px}.basis b{display:block;font:600 22px "IBM Plex Sans Condensed",sans-serif;white-space:nowrap}.basis b.k{background:var(--acc);display:inline-block;padding:0 6px}.basis small{color:var(--mute);font-size:13px}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
@media(max-width:600px){table{font-size:13px}.stack thead{display:none}.stack tr{display:grid;padding-block:10px;border-bottom:1px solid var(--rule)}.stack td{display:flow-root;border:0!important;padding:3px 0!important;padding-inline-start:8em!important}.stack td::before{content:attr(data-l);float:inline-start;width:7.5em;margin-inline-start:-8em;color:var(--mute)}}
"""

DEFS = """<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="context-stroke"/></marker>
<g id="v"><path class="vl" d="M-9-7L9 7V-7L-9 7Z"/></g>
<g id="nrv"><path class="vl" d="M-9-7L9 7V-7L-9 7Z"/><path d="M-9-7L9 7" stroke="var(--ink)" stroke-width="1.5"/><circle r="2.2" cx="-9" cy="-7" fill="var(--ink)"/></g>
<g id="cv"><path class="vl" d="M-9-7L9 7V-7L-9 7Z"/><path d="M0 0V-18" stroke="var(--ink)" stroke-width="1.5"/><path class="vl" d="M-9-18A9 9 0 0 1 9-18Z"/></g></defs>"""


def rows_html(rows, heads):
    th = "".join(f"<th>{h}</th>" for h in heads)
    body = "".join("<tr>" + "".join(f'<td data-l="{h}">{E(str(c))}</td>' for h, c in zip(heads, r)) + "</tr>" for r in rows)
    return f'<table class="stack"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def build(cfg):
    c = dict(DEFAULTS); c.update({k: v for k, v in cfg.items() if v is not None})
    z = size(c)
    S, W, H = draw(c, z)
    dno = c["drawing_no"] or f"{c['project']}-PID-001"
    title = f"RO plant P&ID — {z['perm']:g} m³/h"
    meta = " · ".join(x for x in [c["project"], c["client"], f"Drawing {dno}", f"Rev {c['rev']}"] if x)
    basis = [("Permeate", f"{z['perm']:g} m³/h", True), ("Feed", f"{z['feed']:.1f} m³/h", False),
             ("Reject", f"{z['rej']:.1f} m³/h", False), ("Recovery", f"{c['recovery_pct']} %", False),
             ("Feed TDS", f"{c['feed_tds']:,} mg/L", False), ("Array", f"{':'.join(map(str, z['arr']))} · {z['n_el']} el.", False),
             ("Avg flux", f"≈ {z['flux']:.1f} LMH", False)]
    bh = "".join(f'<div><small>{a}</small><b{" class=k" if k else ""}>{E(b)}</b></div>' for a, b, k in basis)
    warn = ""
    if z["flux"] > 20 or z["flux"] < 10:
        warn = f'<p class="hint" style="color:var(--rej)">Average flux {z["flux"]:.1f} LMH is outside the usual 12–20 LMH for brackish feed - check the array.</p>'
    search = (f"Piping and instrumentation diagram for a {z['perm']:g} m³/h reverse osmosis plant with "
              f"{', '.join(c['pretreatment'])} pretreatment, {', '.join(c['dosing'])} dosing and a {':'.join(map(str, z['arr']))} array. "
              "An engineering sheet with tag balloons and valve symbols, followed by design basis, equipment and instrument lists.")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(c['project'])} RO P&amp;ID</title>
<meta name="claude:search" content="{E(search)}">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Condensed:wght@400;600&family=IBM+Plex+Sans:wght@400;600&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<section class="band"><div class="wrap">
<div class="head"><div><h1>{E(title)}</h1><p>{E(meta)} · Generated drawing, verify before construction</p></div>
<div class="tools"><button id="fit" aria-pressed="true">Fit to width</button><button id="full" aria-pressed="false">Full size</button></div></div>
<div class="sheet scroll" id="sheet"><svg viewBox="0 0 {W:.0f} {H:.0f}" style="--w:{W:.0f}px" role="img" aria-label="{E(title)}">{DEFS}
{''.join(S.o)}</svg></div>
<p class="hint">On a phone, use Full size and scroll sideways.</p>{warn}
<div class="legend"><span><i></i>Raw / feed</span><span><i style="border-color:var(--perm)"></i>Permeate</span><span><i style="border-color:var(--rej)"></i>Concentrate / reject</span><span><i style="border-color:var(--chem);border-top-width:2px"></i>Dosing</span><span><i style="border-color:var(--cip);border-top-style:dashed"></i>CIP</span>
<span><svg viewBox="-13 -11 26 22"><use href="#v"/></svg>Manual valve</span><span><svg viewBox="-13 -11 26 22"><use href="#nrv"/></svg>Check valve</span><span><svg viewBox="-13 -22 26 32"><use href="#cv"/></svg>Actuated valve</span></div>
</div></section>
<section class="band" style="padding-top:0"><div class="wrap">
<h2>Design basis</h2><div class="basis">{bh}</div>
<div class="grid"><div><h2>Equipment list</h2>{rows_html(S.eq, ['Tag', 'Description', 'Size / rating'])}</div>
<div><h2>Instrument list</h2>{rows_html(S.ins, ['Tag', 'Service', 'Function'])}</div></div>
</div></section>
<script>{{const s=document.getElementById('sheet'),f=document.getElementById('fit'),u=document.getElementById('full'),svg=s.querySelector('svg');
const set=x=>{{s.classList.toggle('full',x);svg.style.width=x?'{W:.0f}px':'';f.setAttribute('aria-pressed',!x);u.setAttribute('aria-pressed',x)}};
f.addEventListener('click',()=>set(false));u.addEventListener('click',()=>set(true));}}</script>
</body></html>"""


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: generate_pid.py input.json output.html")
    with open(sys.argv[1]) as fh:
        cfg = json.load(fh)
    out = build(cfg)
    with open(sys.argv[2], "w") as fh:
        fh.write(out)
    print("wrote", sys.argv[2])
