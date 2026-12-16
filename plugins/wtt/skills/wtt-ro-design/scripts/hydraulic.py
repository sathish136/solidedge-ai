"""RO hydraulic diagram: every process line of an RO train with flow, actual velocity, pipe size, and the pump
heads / pressures, drawn as one SVG.

Source of the numbers (nothing is recalculated here):
  - ro_items.build_items(d)["reference"]: feed pump, HP / booster, permeate and reject line tables (flow, design
    velocity, required ID, DN) - the same tables the Design Studio "Hydraulic reference" tab shows;
  - the design dict d: stages (vessels, feed pressure), pumps (heads), feed flow.
Actual velocity = flow / area of the chosen DN's ID (ro_items.PIPE_ID), so an up-sized line shows a lower velocity.

    python -I hydraulic.py PROP-26-10-0044 [--out <file>.svg]
    m   = hydraulic.model(d)              # dict: lines, equipment, stages
    svg = hydraulic.svg(m, title)         # SVG string
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.join(os.path.expanduser("~"), "Desktop", "ST8 3d")
sys.path.insert(0, HERE)
import ro_items as ri  # noqa: E402

PIPE = dict(ri.PIPE_ID)                                   # DN -> ID (mm), SS316L ASME SCH 5S / 10
COL = {"feed": "#1fae3a", "perm": "#1f5fd6", "rej": "#e01b1b", "hp": "#0a1f4d", "boost": "#7a3fbf"}
SHORT = [("High pressure pump suction", "HP suction"), ("High pressure pump delivery", "HP delivery"),
         ("Feed Suction-", "Suction "), ("Feed Delivery-", "Delivery "), ("Permeate COMMON", "Permeate common"),
         ("Permeate-", "Permeate "), ("Reject-", "Reject "), (", Stage-", " stage ")]


def actual_v(flow_m3h, dn):
    """velocity (m/s) of a flow in the given DN's bore"""
    idm = PIPE.get(dn)
    if not idm or not flow_m3h:
        return 0.0
    return flow_m3h / 3600.0 / (math.pi / 4 * (idm / 1000.0) ** 2)


def _short(desc):
    s = desc
    for a, b in SHORT:
        s = s.replace(a, b)
    return s.strip()


def _line(group, row):
    dn = row.get("size") or "-"
    flow = float(row.get("flow") or 0)
    return dict(group=group, desc=row["description"], short=_short(row["description"]), flow=round(flow, 2), dn=dn,
                id_mm=PIPE.get(dn), v=round(actual_v(flow, dn), 2), v_design=row.get("velocity"), req_id=row.get("pipe_id"))


def model(d, ref=None):
    """Hydraulic model of an RO train. ref = ro_items.build_items(d)["reference"] (built here if omitted)."""
    if ref is None:
        ref = ri.build_items(d)["reference"]
    p = d.get("process", {})
    stages = d.get("array", [])
    pumps = d.get("pumps", {}) or {}
    lines = []
    for r in ref.get("feed_pump_lines", []):
        lines.append(_line("feed", r))
    for r in ref.get("hp_lines", []):
        lines.append(_line("boost" if "Booster" in r["description"] else "hp", r))
    for r in ref.get("permeate_lines", []):
        lines.append(_line("perm", r))
    for r in ref.get("reject_lines", []):
        if r["description"].startswith("Reject-"):
            lines.append(_line("rej", r))
    fp = pumps.get("feed_pump", {}) or {}
    hpp = pumps.get("hpp", {}) or {}
    boosters = pumps.get("boosters", []) or []
    st_rows = [dict(stage=s["stage"], vessels=int(s.get("vessels") or 0), elems=int(s.get("elems_per_vessel") or 6),
                    membrane=s.get("membrane") or "", psi=s.get("psi_costing") or s.get("psi") or "",
                    feed_bar=s.get("feed_pressure_bar")) for s in stages]
    equipment = dict(
        feed_flow=round(float(p.get("feed_m3h") or 0), 2), perm_flow=round(float(p.get("permeate_m3h") or 0), 2),
        feed_pump=dict(flow=fp.get("flow_m3h") or p.get("feed_m3h"), head_bar=fp.get("head_bar"), model=fp.get("model") or fp.get("family") or "",
                       duty=fp.get("working", 1), standby=fp.get("standby", 1)),
        hpp=dict(flow=p.get("hpp_flow_m3h") or p.get("feed_m3h"), bar=hpp.get("head_bar") or p.get("hpp_pressure_bar"),
                 model=hpp.get("model") or hpp.get("family") or "", duty=hpp.get("working", 1), standby=hpp.get("standby", 0)),
        boosters=[dict(stage=b.get("stage"), flow=b.get("flow_m3h"), bar=b.get("head_bar"), model=b.get("model") or b.get("family") or "",
                       duty=b.get("working", 1), standby=b.get("standby", 0)) for b in boosters],
    )
    return dict(lines=lines, stages=st_rows, equipment=equipment, reference=ref)


# ------------------------------------------------------------------------------------------ SVG
def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _txt(x, y, s, size=12, color="#333", anchor="middle", bold=False):
    w = ' font-weight="bold"' if bold else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" font-family="Arial" fill="{color}" text-anchor="{anchor}"{w}>{_esc(s)}</text>'


def _box(x, y, w, h, text, sub="", color="#0a1f4d"):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#fff" stroke="{color}" stroke-width="2"/>',
           _txt(x + w / 2, y + h / 2 + (-4 if sub else 4), text, 13, color, bold=True)]
    if sub:
        out.append(_txt(x + w / 2, y + h / 2 + 13, sub, 11))
    return "".join(out)


def _pump(cx, cy, label, sub, color, dy=40):
    return (f'<circle cx="{cx}" cy="{cy}" r="22" fill="#fff" stroke="{color}" stroke-width="2"/>'
            f'<path d="M{cx - 8} {cy - 9} L{cx + 12} {cy} L{cx - 8} {cy + 9} Z" fill="{color}"/>'
            + _txt(cx, cy - 31, label, 12, color, bold=True)
            + (_txt(cx, cy + dy, sub, 11) if sub else ""))


def _seg(x0, y0, x1, y1, color, arrow=True):
    s = f'<line class="flow" x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="{color}" stroke-width="3"/>'   # flow dashes when animated
    if arrow and y0 == y1:
        d = 1 if x1 > x0 else -1
        s += f'<polygon points="{x1},{y1} {x1 - 9 * d},{y1 - 4.5} {x1 - 9 * d},{y1 + 4.5}" fill="{color}"/>'
    elif arrow and x0 == x1:
        d = 1 if y1 > y0 else -1
        s += f'<polygon points="{x1},{y1} {x1 - 4.5},{y1 - 9 * d} {x1 + 4.5},{y1 - 9 * d}" fill="{color}"/>'
    return s


def _lab(x, y, line, color, anchor="middle"):
    """two lines: 'DN50 · Suction 1' and 'flow · actual velocity'"""
    return (_txt(x, y, f"{line['dn']} · {line['short']}", 11, color, anchor, bold=True)
            + _txt(x, y + 13, f"{line['flow']:.1f} m³/h · {line['v']:.2f} m/s", 11, "#333", anchor))


def _find(lines, desc):
    return next((x for x in lines if x["desc"] == desc), None)


def svg(m, title=""):
    """Left to right: feed tank -> feed pumps -> cartridge filter -> HPP -> stage 1..n with a booster between
    stages; each stage permeate drops to one permeate header back to the permeate tank; each stage reject rises
    to one reject header to the reject tank."""
    E = m["equipment"]
    stages = m["stages"]
    L = m["lines"]
    x_fp, x_cf, x_hp = 300, 470, 690          # feed pump, cartridge filter, HPP centre / box x
    x0 = 840                                  # stage 1 box left edge
    gap = 250                                 # stage pitch
    ym = 300                                  # main process line
    perm_y, rej_y = 480, 70
    n = max(1, len(stages))
    W = x0 + (n - 1) * gap + 420
    H = 640
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" style="background:#fff">',
           _txt(20, 34, title or "RO hydraulic diagram", 20, "#0a1f4d", "start", True),
           _txt(20, 56, f"Feed {E['feed_flow']:.2f} m³/h · Permeate {E['perm_flow']:.2f} m³/h · "
                        "lines: DN · flow · actual velocity (SS316L ASME SCH 5S/10)", 12, "#555", "start")]
    # feed side
    out.append(_box(20, ym - 60, 110, 120, "FEED TANK", f"{E['feed_flow']:.1f} m³/h", COL["feed"]))
    fs = _find(L, "Feed Suction-1")
    fd = _find(L, "Feed Delivery-1")
    out.append(_seg(130, ym, x_fp - 22, ym, COL["feed"]))
    if fs:
        out.append(_lab((130 + x_fp - 22) / 2, ym + 18, fs, COL["feed"]))
    fpm = E["feed_pump"]
    out.append(_pump(x_fp, ym, f"FEED PUMP {fpm['duty']}+{fpm['standby']}",
                     f"{fpm['flow'] or 0:.1f} m³/h @ {fpm['head_bar'] or '-'} bar", COL["feed"], dy=58))
    out.append(_seg(x_fp + 22, ym, x_cf - 45, ym, COL["feed"]))
    if fd:
        out.append(_lab((x_fp + 22 + x_cf - 45) / 2, ym + 18, fd, COL["feed"]))
    out.append(_box(x_cf - 45, ym - 45, 90, 90, "CARTRIDGE", "5 micron", COL["feed"]))
    out.append(_seg(x_cf + 45, ym, x_hp - 22, ym, COL["feed"]))
    hs = _find(L, "High pressure pump suction")
    if hs:
        out.append(_lab((x_cf + 45 + x_hp - 22) / 2, ym - 30, hs, COL["hp"]))
    hp = E["hpp"]
    out.append(_pump(x_hp, ym, f"HPP {hp['duty']}+{hp['standby']}", f"{hp['flow'] or 0:.1f} m³/h @ {hp['bar'] or '-'} bar", COL["hp"]))
    out.append(_seg(x_hp + 22, ym, x0 - 6, ym, COL["hp"]))
    hd = _find(L, "High pressure pump delivery")
    if hd:
        out.append(_lab((x_hp + 22 + x0 - 6) / 2, ym - 30, hd, COL["hp"]))
    # stages
    xs = []
    for i, s in enumerate(stages):
        x = x0 + i * gap
        xs.append(x)
        out.append(_box(x, ym - 60, 120, 120, f"STAGE {s['stage']}", f"{s['vessels']} × {s['elems']}-el", COL["hp"]))
        out.append(_txt(x + 60, ym + 78, f"{s['membrane']} {s['psi']}".strip(), 11))
        if s.get("feed_bar") is not None:
            out.append(_txt(x + 60, ym + 92, f"feed {s['feed_bar']} bar", 11))
        # permeate drop to the header
        out.append(_seg(x + 104, ym + 60, x + 104, perm_y, COL["perm"], arrow=False))
        pl = _find(L, f"Permeate-{s['stage']}, Stage-{s['stage']}")
        if pl:
            out.append(_lab(x + 110, perm_y - 60, pl, COL["perm"], "start"))
        # reject rise to the reject header (left of the booster)
        out.append(_seg(x + 96, ym - 60, x + 96, rej_y, COL["rej"], arrow=False))
        rl = _find(L, f"Reject-{s['stage']}, Stage-{s['stage']}")
        if rl:
            out.append(_lab(x + 102, rej_y + 22, rl, COL["rej"], "start"))
        if i + 1 < len(stages):
            out.append(_seg(x + 120, ym, x + gap, ym, COL["hp"]))
            bst = next((b for b in E["boosters"] if str(b["stage"]) == str(s["stage"] + 1)), None)
            if bst:
                bx = x + gap / 2 + 30
                out.append(_pump(bx, ym - 120, f"BOOSTER {bst['duty']}+{bst['standby']}",
                                 f"{bst['flow'] or 0:.1f} m³/h @ {bst['bar'] or '-'} bar", COL["boost"]))
                out.append(_seg(bx, ym - 98, bx, ym, COL["boost"], arrow=True))
    # permeate header -> permeate tank
    perm_tank_x = 20
    out.append(_box(perm_tank_x, perm_y - 60, 110, 120, "PERMEATE", f"{E['perm_flow']:.1f} m³/h", COL["perm"]))
    out.append(_seg(xs[-1] + 104, perm_y, perm_tank_x + 110, perm_y, COL["perm"]))
    pc = _find(L, "Permeate COMMON")
    if pc:
        out.append(_lab((perm_tank_x + 110 + xs[0] + 60) / 2, perm_y - 30, pc, COL["perm"]))
    # reject header -> reject tank (top right)
    x_rt = W - 130
    out.append(_seg(xs[0] + 96, rej_y, x_rt, rej_y, COL["rej"], arrow=False))
    out.append(_seg(x_rt + 55, rej_y, x_rt + 55, ym - 60 - 30, COL["rej"]))
    out.append(_box(x_rt, rej_y + 30, 110, 80, "REJECT", "to reject tank", COL["rej"]))
    out.append(_txt(20, H - 16, "Preliminary: sizes from ro_items reference tables; the designer confirms routing and the IMSDesign projection.", 11, "#777", "start"))
    out.append("</svg>")
    return "".join(out)


def write(d, out_svg, title=""):
    m = model(d)
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write(svg(m, title))
    return dict(svg=out_svg, lines=m["lines"], equipment=m["equipment"], stages=m["stages"])


if __name__ == "__main__":
    import argparse
    import json
    ap = argparse.ArgumentParser(description="RO hydraulic diagram from a saved costing-tool proposal")
    ap.add_argument("proposal")
    ap.add_argument("--out", default=None)
    ap.add_argument("--slot", default="RO")
    a = ap.parse_args()
    import costing_tool as ct
    d, _items = ct.from_proposal(a.proposal, slot=a.slot, hours=20)
    out = a.out or os.path.join(PROJECT, "AI-DESIGNS", "UI", "HYDRAULIC", a.proposal, f"{a.proposal}-HYDRAULIC.svg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    res = write(d, out, title=f"{a.proposal} RO hydraulic diagram")
    print(json.dumps(dict(svg=res["svg"], equipment=res["equipment"], lines=[(x["desc"], x["dn"], x["flow"], x["v"]) for x in res["lines"]]), indent=1, default=str))
