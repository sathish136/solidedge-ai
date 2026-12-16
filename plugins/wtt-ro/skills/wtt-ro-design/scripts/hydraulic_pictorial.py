"""Pictorial HYDRAULIC FLOW DRAWING sheet body, drawn like WTT's ZLD hydraulic flow diagram reference
(WTT_zld_hydraulic_flow_diagram_v3): every piece of equipment is native vector SVG, so nothing goes pixelated at
any zoom. RCC tank sections with concrete walls and graded water, hopper-bottom settlers with their sludge blanket,
tube-settler packs, membrane racks, pressure vessels, cooling tower, DAF, presses, blower cabinets, chemical tanks
and pumps; process stages on light panels with a numbered heading; pipes with a halo, rounded bends and arrow heads;
the flow tag in orange, the name in navy, the pump line in grey.

    body = draw(keys, ctx)    # keys = units on this sheet in process order; ctx from hydraulic_set.sheets
Animated in the browser (white dashes run along every pipe, bubbles rise); static in the PDF (print hides them).
"""
import base64
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets", "hydraulic")
NAVY, ORANGE, TAG, MUTED, PANEL, PANEL_EDGE = "#012867", "#FF6600", "#E05A00", "#5A6270", "#F3F6FA", "#D3DCE8"
LINE = {"feed": "#0B4EA2", "sludge": "#8C5A2B", "perm": "#2E7D32", "recirc": "#0E8A9A", "air": "#5A6270",
        "dosing": "#FF6600", "rej": "#C8102E", "hp": "#012867"}
PROCESS, SLUDGE, PERM, RECIRC, AIR, DOSE = (LINE[k] for k in ("feed", "sludge", "perm", "recirc", "air", "dosing"))
GRID = NAVY
FONT = "Barlow, Segoe UI, Arial, sans-serif"
SLOT = dict(tank=120, bio=170, screener=110, ct=118, daf=150, clarifier=190, lamella=120, thickener=112, press=150,
            mbr=140, tower=72, vessel=72, uf=150, roskid=220)
X0 = 70.0                             # drawing band starts here across the sheet
RO_H, RO_OFF = 415.0, 225.0           # ro_draw: local height of the train panel, local y shift of the train
FK = 1.0                              # text / line scale: 1 on A3 sheets, the drawing scale on the A1 combined sheet
_IMG = {}

# gradients, patterns and the reused symbols of the reference; ids carry an "h" prefix
DEFS = (
    '<linearGradient id="hWater" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#EAF2FB"/><stop offset="1" stop-color="#A9C1E2"/></linearGradient>'
    '<linearGradient id="hReuse" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#E8F5E8"/><stop offset="1" stop-color="#A5D3A8"/></linearGradient>'
    '<linearGradient id="hConc" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#F2F5F9"/><stop offset="1" stop-color="#C6D0DD"/></linearGradient>'
    '<linearGradient id="hSludge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#A47B55"/><stop offset="1" stop-color="#5E3D24"/></linearGradient>'
    '<linearGradient id="hSludgeW" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F3E9DD"/><stop offset="1" stop-color="#C9A984"/></linearGradient>'
    '<linearGradient id="hSteel" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#8F969D"/><stop offset=".35" stop-color="#F5F6F7"/><stop offset="1" stop-color="#9AA1A8"/></linearGradient>'
    '<linearGradient id="hSteelV" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#9AA1A8"/><stop offset=".35" stop-color="#F5F6F7"/><stop offset="1" stop-color="#8F969D"/></linearGradient>'
    '<linearGradient id="hPump" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5C86C4"/><stop offset=".45" stop-color="#123F86"/><stop offset="1" stop-color="#012867"/></linearGradient>'
    '<linearGradient id="hMem" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F2F7FC"/><stop offset=".5" stop-color="#BBD1E7"/><stop offset="1" stop-color="#7C9CBE"/></linearGradient>'
    '<linearGradient id="hMemV" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#9DB6D0"/><stop offset=".4" stop-color="#F6FAFD"/><stop offset="1" stop-color="#8FAACA"/></linearGradient>'
    '<linearGradient id="hCab" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#A9AFB6"/><stop offset=".3" stop-color="#EEF0F2"/><stop offset="1" stop-color="#9AA1A8"/></linearGradient>'
    '<linearGradient id="hChem" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFE1C7"/><stop offset="1" stop-color="#FF9646"/></linearGradient>'
    '<clipPath id="hcDaf"><rect x="14" y="10" width="112" height="20"/></clipPath>'
    '<clipPath id="hcDrum"><rect x="13" y="24" width="114" height="22" rx="10"/></clipPath>'
    '<pattern id="hTube" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(55)"><line x1="0" y1="0" x2="0" y2="8" stroke="#6B8BA8" stroke-width="1.2"/></pattern>'
    '<pattern id="hCtFill" width="9" height="8" patternUnits="userSpaceOnUse"><rect width="9" height="8" fill="#C9CED4"/>'
    '<rect x="1.6" y="1.2" width="5" height="5.8" rx=".6" fill="#1E6FD9"/><rect width="9" height=".8" fill="#6B7280"/><rect width=".7" height="8" fill="#8F969D"/></pattern>'
    '<pattern id="hCtDrift" width="6" height="10" patternUnits="userSpaceOnUse"><rect width="6" height="10" fill="#1F6B2A"/>'
    '<path d="M0 3 Q1.5 0 3 3 T6 3 M0 7 Q1.5 4 3 7 T6 7" fill="none" stroke="#3E9A4C" stroke-width=".9"/></pattern>'
    '<pattern id="hSoil" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="#F3ECE1"/><line x1="0" y1="0" x2="0" y2="7" stroke="#D9C9AE" stroke-width="1"/></pattern>'
    '<symbol id="hSub" overflow="visible"><rect x="0" y="0" width="14" height="19" rx="3" fill="url(#hPump)" stroke="#012867" stroke-width=".8"/>'
    '<rect x="3" y="3" width="2" height="12" rx="1" fill="#FFFFFF" fill-opacity=".35"/><rect x="-2" y="19" width="18" height="4" rx="1" fill="#2C3A50"/></symbol>'
    '<symbol id="hPmp" overflow="visible"><rect x="0" y="24" width="62" height="6" rx="1" fill="#5A6270"/><circle cx="13" cy="14" r="10" fill="url(#hPump)" stroke="#012867" stroke-width=".8"/>'
    '<g data-a="spin" data-c="13 14" data-k="3"><path d="M13 6.5 V21.5 M5.5 14 H20.5 M7.7 8.7 L18.3 19.3 M18.3 8.7 L7.7 19.3" stroke="#9DB6D0" stroke-width="1.1"/></g>'
    '<circle cx="13" cy="14" r="3.5" fill="#012867"/><rect x="9" y="0" width="8" height="6" fill="#123F86" stroke="#012867" stroke-width=".6"/>'
    '<rect x="23" y="11" width="7" height="7" fill="#FF6600"/><rect x="30" y="5" width="30" height="19" rx="3" fill="url(#hPump)" stroke="#012867" stroke-width=".8"/>'
    '<path d="M35 8 V21 M40 8 V21 M45 8 V21 M50 8 V21 M55 8 V21" stroke="#012867" stroke-width=".8"/></symbol>'
    '<symbol id="hBlw" overflow="visible"><rect x="0" y="0" width="62" height="74" rx="2" fill="url(#hCab)" stroke="#3D4A5C" stroke-width="1"/>'
    '<rect x="0" y="0" width="62" height="6" rx="2" fill="#012867"/><rect x="7" y="12" width="22" height="11" rx="1" fill="#DBE4EE" stroke="#6B7280" stroke-width=".6"/>'
    '<circle cx="46" cy="17" r="4.6" fill="#FF6600" stroke="#3D4A5C" stroke-width=".6"/>'
    '<g data-a="spin" data-c="46 17" data-k="4"><path d="M46 13 V21 M42 17 H50" stroke="#FFFFFF" stroke-width="1.3"/></g>'
    '<path d="M7 32 H55 M7 38 H55 M7 44 H55 M7 50 H55 M7 56 H55 M7 62 H55" stroke="#6B7280" stroke-width="1"/><rect x="-3" y="74" width="68" height="5" fill="#2C3A50"/></symbol>'
)
FLAT = {"hWater": "#C9DAF0", "hReuse": "#C6E4C7", "hConc": "#DCE3EC", "hSludge": "#7F5A3B", "hSludgeW": "#DEC9AF",
        "hSteel": "#D3D7DB", "hSteelV": "#D3D7DB", "hPump": "#123F86", "hMem": "#C3D6EA", "hMemV": "#C9D9EA",
        "hCab": "#D5D9DE", "hChem": "#FFB980", "hTube": "#C9D7E4", "hSoil": "#EFE6D8", "hCtFill": "#5B8FD6", "hCtDrift": "#2E7D32"}   # flat fills for a converter without gradients


def flatten(svg):
    """gradient / pattern fills -> flat colours (only for the MuPDF fallback, which paints gradients black)"""
    return re.sub(r'url\(#(h\w+)\)', lambda m: FLAT.get(m.group(1), "#cccccc"), svg)


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def nice(s):
    """'COOLING TOWER - II' -> 'Cooling Tower - II', acronyms kept: DAF, MBR, SRS, CTS, RO, UF, PVA, II"""
    return re.sub(r"\b(Daf|Mbr|Srs|Cts|Ro|Rro|Nf|Uf|Pva|Do|Ii|Iii|Sbp|Smp)\b", lambda m: m.group(1).upper(), str(s).title())


def _t(x, y, s, size=8, color=NAVY, anchor="middle", bold=False, rot=None, weight=None):
    w = weight or ("600" if bold else "400")
    r = ' transform="rotate(%g %.1f %.1f)"' % (rot, x, y) if rot else ""
    return ('<text x="%.1f" y="%.1f" font-size="%.2f" font-family="%s" font-weight="%s" fill="%s" text-anchor="%s"%s>%s</text>'
            % (x, y, size * FK, FONT, w, color, anchor, r, _esc(s)))


def _img(name, max_h=240):
    """bitmap as a data URI, downsized to max_h px (enough for print at the size it is drawn) and palette-packed
    so every sheet stays light"""
    if name not in _IMG:
        import io
        from PIL import Image
        with Image.open(os.path.join(ASSETS, name + ".png")) as im:
            im = im.convert("RGBA")
            if im.height > max_h:
                im = im.resize((round(im.width * max_h / im.height), max_h), Image.LANCZOS)
            buf = io.BytesIO()
            im.quantize(colors=128, method=Image.FASTOCTREE).save(buf, "PNG", optimize=True)
            _IMG[name] = ("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"), im.width, im.height)
    return _IMG[name]


def _place(name, cx, bottom, w=None, h=None):
    """a bitmap from assets/hydraulic (only the WTT logo now), fitted in w x h, centred on cx, standing on bottom"""
    uri, W, H = _img(name)
    k = min(w / W if w else 1e9, h / H if h else 1e9)
    ww, hh = W * k, H * k
    x, y = cx - ww / 2, bottom - hh
    return ('<image x="%.1f" y="%.1f" width="%.1f" height="%.1f" xlink:href="%s" preserveAspectRatio="none"/>'
            % (x, y, ww, hh, uri)), (x, y, x + ww, y + hh)   # one copy of the image (xlink:href works everywhere)


# ------------------------------------------------------------------ pipes
def _head(a, b, col, s=8.0):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    bx, by = b[0] - s * ux, b[1] - s * uy
    return ('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" fill="%s"/>'
            % (b[0], b[1], bx + s * .45 * px, by + s * .45 * py, bx - s * .45 * px, by - s * .45 * py, col))


def _d(pts, r):
    """polyline with rounded bends"""
    d = "M%.1f %.1f" % pts[0]
    for i in range(1, len(pts) - 1):
        (ax, ay), (bx, by), (cx, cy) = pts[i - 1], pts[i], pts[i + 1]
        l1, l2 = math.hypot(bx - ax, by - ay), math.hypot(cx - bx, cy - by)
        rr = min(r, l1 / 2, l2 / 2)
        if rr < 0.5:
            d += " L%.1f %.1f" % (bx, by)
            continue
        p1 = (bx - (bx - ax) / l1 * rr, by - (by - ay) / l1 * rr)
        p2 = (bx + (cx - bx) / l2 * rr, by + (cy - by) / l2 * rr)
        d += " L%.1f %.1f Q%.1f %.1f %.1f %.1f" % (p1[0], p1[1], bx, by, p2[0], p2[1])
    return d + " L%.1f %.1f" % pts[-1]


def _path(pts, kind, width=2.0, head=True):
    """a pipe: panel-coloured halo, the coloured line (dosing dashed), rounded bends, arrow head at the end and one
    mid-arrow on a long run; plus the white flow dashes the app animates (hidden in print)"""
    q = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - q[-1][0], p[1] - q[-1][1]) > 0.4:
            q.append(p)
    if len(q) < 2:
        return ""
    col, w = LINE[kind], width * FK
    d = _d(q, 8 * FK)
    dash = ' stroke-dasharray="%.1f %.1f"' % (5 * FK, 3 * FK) if kind == "dosing" else ""
    o = ['<path d="%s" fill="none" stroke="%s" stroke-width="%.1f" stroke-linejoin="round"/>' % (d, PANEL, w + 4.5 * FK),
         '<path d="%s" fill="none" stroke="%s" stroke-width="%.1f" stroke-linejoin="round" stroke-linecap="round"%s/>' % (d, col, w, dash),
         '<path class="flow fo" d="%s" fill="none" stroke="#fff" stroke-opacity=".85" stroke-width="%.2f" stroke-linecap="round" '
         'style="stroke-dasharray:%.1f %.1f"/>' % (d, max(0.7, w * .42), 2.5 * FK, 11 * FK)]
    if head:
        o.append(_head(q[-2], q[-1], col, (8.5 if width >= 2 else 6.5) * FK))
    segs = [(math.hypot(b[0] - a[0], b[1] - a[1]), a, b) for a, b in zip(q, q[1:])]
    L, a, b = max(segs)
    if L > 150 * FK and (b is not q[-1] or L > 300 * FK):
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        o.append(_head(a, m, col, 7 * FK))
    return "".join(o)


# ------------------------------------------------------------------ unit kinds
def kind_of(k, u):
    n = u["name"].upper()
    if u.get("kind_hint"):                                # set by hydraulic_set (contaminants lamella, TARS tower)
        return u["kind_hint"]
    if k.startswith("ro"):                                # RO / reject RO / NF skid (combined sheet)
        return "roskid"
    if k == "scr" or "SCREEN" in n:
        return "screener"
    if k in ("ct", "ct2") or "COOLING" in n:
        return "ct"
    if k == "daf":
        return "daf"
    if k == "lam":
        return "clarifier" if "CIRCULAR" in n else "lamella"
    if k == "thk":
        return "thickener"
    if k == "scp" or "PRESS" in n or "DECANTER" in n:
        return "press"
    if k == "mbr" or "MBR" in n:
        return "mbr"
    if "DEGASSER" in n or "STRIP" in n:
        return "tower"
    if "ULTRA" in n:
        return "uf"
    if any(w in n for w in ("QUARTZ", "SAND", "MULTI GRADE", "MGF", "ACF", "CARBON", "SOFTENER")):
        return "vessel"
    if k == "bio":
        return "bio"
    return "tank"


def _wrap(s, per):
    words, lines, cur = s.split(), [], ""
    for w_ in words:
        if cur and len(cur) + 1 + len(w_) > per:
            lines.append(cur)
            cur = w_
        else:
            cur = (cur + " " + w_).strip()
    return lines + ([cur] if cur else [])


# ------------------------------------------------------------------ equipment symbols (local units; scaled on placement)
def _legs(*xs, y0=0, y1=0):
    return "".join('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#3D4A5C" stroke-width="3"/>' % (x, y0, x + dx, y1) for x, dx in xs)


def _surface(x0, x1, y):
    return ('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#7E9CC8" stroke-width="1.4"/>'
            '<line class="ripple" x1="%g" y1="%g" x2="%g" y2="%g" stroke="#FFFFFF" stroke-opacity=".75" stroke-width="1.4" stroke-dasharray="26 10"/>'
            % (x0, y, x1, y, x0 + 6, y + 4, x1 - 6, y + 4))


def _screen_machine(cx, cy, R, k=1.0):
    """rotary brush screener seen in the trench section (user's Image-1): curved perforated screen below the pivot,
    A-frame + gear motor, brush arm turning ANTICLOCKWISE (data-k < 0), screenings tray at the top of the screen"""
    def p(a, r=R):                                        # angle in degrees, y up
        return cx + r * math.cos(math.radians(a)), cy - r * math.sin(math.radians(a))
    a0, a1 = p(-100), p(-5)
    arc = 'M%.1f %.1f A%.1f %.1f 0 0 0 %.1f %.1f' % (a0[0], a0[1], R, R, a1[0], a1[1])
    e1, e2 = p(-60, R * 0.97), p(120, R * 0.55)
    bri = "".join('<path d="M%.1f %.1f L%.1f %.1f" stroke="#2C3A50" stroke-width="%.2f"/>'
                  % (p(-60, R * f)[0], p(-60, R * f)[1], p(-60, R * f)[0] + 2.4 * k * math.cos(math.radians(30)),
                     p(-60, R * f)[1] - 2.4 * k * math.sin(math.radians(30)), .9 * k) for f in (.72, .8, .88, .96))
    tx, ty = p(-5)
    return ('<path d="%s" fill="none" stroke="#3D4A5C" stroke-width="%.2f"/>' % (arc, 2.6 * k)
            + '<path d="%s" fill="none" stroke="#C9D2DD" stroke-width="%.2f" stroke-dasharray="%.1f %.1f"/>' % (arc, 1.2 * k, 1.2 * k, 1.6 * k)
            + '<path d="M%.1f %.1f L%.1f %.1f L%.1f %.1f" fill="none" stroke="#3D4A5C" stroke-width="%.2f"/>'
            % (cx - R * 1.25, cy + R * 0.18, cx, cy - R * 0.28, cx + R * 1.25, cy + R * 0.18, 1.6 * k)
            + '<path d="M%.1f %.1f h%.1f l%.1f %.1f h%.1f Z" fill="url(#hSludge)" stroke="#5E3D24" stroke-width=".6"/>'
            % (tx + 1 * k, ty - 1 * k, R * 0.6, -R * 0.08, -R * 0.22, -R * 0.44)
            + '<g data-a="spin" data-c="%.1f %.1f" data-k="-0.9">' % (cx, cy)              # anticlockwise
            + '<path d="M%.1f %.1f L%.1f %.1f M%.1f %.1f L%.1f %.1f" stroke="#012867" stroke-width="%.2f" stroke-linecap="round"/>'
            % (cx, cy, e1[0], e1[1], cx, cy, e2[0], e2[1], 2.0 * k) + bri + '</g>'
            + '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="url(#hPump)" stroke="#012867" stroke-width=".6"/>'
            % (cx - R * 0.32, cy - R * 0.62, R * 0.64, R * 0.36, 1.5 * k)
            + '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#FF6600"/>' % (cx + R * 0.32, cy - R * 0.55, R * 0.14, R * 0.22)
            + '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="url(#hSteel)" stroke="#3D4A5C" stroke-width=".8"/>' % (cx, cy, R * 0.16)
            + '<path d="M%.1f %.1f a%.1f %.1f 0 0 0 %.1f %.1f" fill="none" stroke="#E05A00" stroke-width="%.2f"/>'   # rotation arrow
            % (cx - R * 0.5, cy - R * 0.95, R * 0.7, R * 0.7, -R * 0.42, R * 0.5, 1.0 * k)
            + _head((cx - R * 0.86, cy - R * 0.62), (cx - R * 0.92, cy - R * 0.42), "#E05A00", 4.5 * k))


def _sym_screener(u):
    """screener trench alone on its sheet (no lifting sump): horizontal channel, inlet left, outlet right"""
    b = ('<rect x="6" y="40" width="138" height="26" fill="url(#hWater)"/>' + _surface(6, 144, 40)
         + '<path d="M0 26 H6 V66 H144 V26 H150 V72 H0 Z" fill="url(#hConc)" stroke="#7D8B9E"/>'
         '<rect x="-1.5" y="23" width="9" height="3.5" rx="1" fill="#5A6270"/><rect x="142.5" y="23" width="9" height="3.5" rx="1" fill="#5A6270"/>'
         '<path class="flow fo" d="M10 56 H140" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" style="stroke-dasharray:2.5 9"/>'
         + _screen_machine(76, 38, 27, 0.9))
    return 150, 72, b, (2, 50), (148, 50)


def _ct_body():
    """WTT cooling tower (user's 3D view, 2026-11-12), local units 100 wide x 150 tall, top of the fan housing at 0:
    fan housing with the motor on top and the fan under it, lifting eyes, blue-cornered steel frame, green drift
    eliminator, spray header with nozzles, blue fill pack, side handles, base frame on legs.
    Returns svg, (w, h), inlet (spray header, left frame side)."""
    o = ['<rect x="12" y="0" width="76" height="33" fill="url(#hCab)" stroke="#5A6270" stroke-width=".8"/>',
         '<path d="M15 4 H42 L52 30 H15 Z" fill="#1E6FD9" fill-opacity=".85"/>',                 # blue access panel
         '<rect x="52" y="4" width="33" height="26" fill="#9AA1A8" fill-opacity=".55"/>',
         '<path d="M50 4 V30" stroke="#5A6270" stroke-width=".6"/>',
         '<rect x="41" y="-7" width="18" height="8" rx="2" fill="#1E6FD9" stroke="#0B4EA2" stroke-width=".6"/>',   # motor
         '<rect x="47" y="-9" width="6" height="3" rx="1" fill="#0B4EA2"/>',
         '<path d="M22 40 L36 33 H64 L78 40 Z" fill="#1B1F24"/>',                                    # fan shroud
         '<g data-a="fan" data-c="50" data-k="2.4"><path d="M30 37 H70" stroke="#2C3A50" stroke-width="2.6" stroke-linecap="round"/></g>',
         '<g data-a="fan" data-c="50" data-k="2.4" data-p="1.57"><path d="M30 38.5 H70" stroke="#5A6270" stroke-width="2.6" stroke-linecap="round"/></g>',
         '<circle cx="50" cy="37.5" r="2.4" fill="#E9EEF4" stroke="#2C3A50" stroke-width=".6"/>']
    for xe in (2.5, 97.5):                                                                      # lifting eyes
        o.append('<circle cx="%.1f" cy="36.5" r="2.6" fill="none" stroke="#2C3A50" stroke-width="1.2"/>' % xe)
    o += ['<rect x="0" y="40" width="100" height="4" fill="#7D858E"/>',                                # top beam
          '<rect x="6" y="44" width="3" height="96" fill="#8F969D"/><rect x="91" y="44" width="3" height="96" fill="#8F969D"/>',
          '<rect x="9" y="50" width="82" height="11" fill="url(#hCtDrift)" stroke="#1B4D22" stroke-width=".5"/>',   # drift eliminator
          '<rect x="9" y="62" width="82" height="2" fill="#8F969D"/>',
          '<rect x="16" y="73" width="68" height="6" rx="1.5" fill="url(#hSteelV)" stroke="#6B7280" stroke-width=".6"/>',   # spray header
          '<path d="M50 64 V73" stroke="#8F969D" stroke-width="2.2"/><circle cx="50" cy="76" r="3" fill="#E9EEF4" stroke="#2C3A50" stroke-width=".7"/>']
    for xn in (24, 37, 63, 76):                                                                  # nozzles + spray
        o.append('<rect x="%.1f" y="70" width="5" height="10" rx="1" fill="#A08A5A" stroke="#5A6270" stroke-width=".4"/>' % (xn - 2.5))
        o.append('<path class="flow fo" d="M%.1f 81 L%.1f 89 M%.1f 81 V89 M%.1f 81 L%.1f 89" stroke="#7FB2EA" stroke-width=".8" '
                 'style="stroke-dasharray:1.5 2.5"/>' % (xn - 1, xn - 4, xn, xn + 1, xn + 4))
    o += ['<rect x="9" y="90" width="82" height="48" fill="url(#hCtFill)" stroke="#5A6270" stroke-width=".6"/>',   # fill pack
          '<rect x="0" y="44" width="4" height="102" fill="#1F5FBF"/><rect x="96" y="44" width="4" height="102" fill="#1F5FBF"/>',   # corner posts
          '<rect x="-3.5" y="104" width="3.5" height="11" rx="1" fill="none" stroke="#1B1F24" stroke-width="1.2"/>',   # side handles
          '<rect x="100" y="104" width="3.5" height="11" rx="1" fill="none" stroke="#1B1F24" stroke-width="1.2"/>',
          '<rect x="0" y="138" width="100" height="4" fill="#7D858E"/>',                              # base frame + legs
          '<rect x="0" y="142" width="7" height="8" fill="#3D4A5C"/><rect x="93" y="142" width="7" height="8" fill="#3D4A5C"/>']
    return "".join(o), (100.0, 150.0), (0.0, 76.0)


def _sym_ct(u):
    body, (bw, bh), pin = _ct_body()
    k = 0.92                                              # tower on its basin: local 120 x 170
    b = ('<rect x="10" y="154" width="100" height="10" fill="url(#hWater)"/>'
         '<path d="M4 148 H10 V164 H110 V148 H116 V170 H4 Z" fill="url(#hConc)" stroke="#7D8B9E"/>'
         '<g transform="translate(%.1f 12) scale(%.3f)">%s</g>' % (60 - bw * k / 2, k, body))
    return 120, 170, b, (60 - bw * k / 2 + pin[0] * k, 12 + pin[1] * k), (110, 158)


def _sym_ct_slab(u):
    """the tower alone, legs on a roof slab (CT-II on the distribution tank): outlet = middle of its base"""
    body, (bw, bh), pin = _ct_body()
    return bw + 8, bh + 10, '<g transform="translate(4 10)">%s</g>' % body, (4 + pin[0], 10 + pin[1]), (4 + bw / 2, bh + 10)


def _sym_daf(u):
    flights = ('<g clip-path="url(#hcDaf)"><g data-a="slide" data-l="16" data-k="1.5">'          # skimmer flights travel
               + "".join('<line x1="%d" y1="14" x2="%d" y2="28" stroke="#2C3A50" stroke-width="1.4"/>' % (8 + 16 * i, 8 + 16 * i) for i in range(8))
               + '</g></g>')
    bub = "".join('<circle cx="%d" cy="%d" r="1.3" fill="#fff" stroke="#7E9CC8" stroke-width=".5"/>' % (18 + (i * 37) % 104, 40 + (i * 13) % 28) for i in range(18))
    b = (_legs((12, 0), (128, 0), y0=74, y1=88)
         + '<rect x="4" y="18" width="132" height="58" rx="3" fill="url(#hSteelV)" stroke="#6B7280"/>'
         '<rect x="9" y="26" width="122" height="46" fill="url(#hWater)"/><rect x="9" y="26" width="122" height="6" fill="url(#hSludge)"/>'
         + bub + '<rect x="14" y="12" width="112" height="4" rx="2" fill="#5A6270"/>' + flights
         + '<path d="M126 26 H136 V40 L131 46 L126 40 Z" fill="url(#hSludge)"/>'
         '<rect x="146" y="8" width="20" height="62" rx="9" fill="url(#hSteel)" stroke="#6B7280"/>'
         + _legs((150, 0), (162, 0), y0=70, y1=88)
         + '<path d="M146 60 H136" stroke="#0B4EA2" stroke-width="2"/>')
    return 170, 88, b, (14, 18), (120, 30)


def _sym_clarifier(u):
    b = ('<polygon points="8,34 182,34 182,78 110,104 80,104 8,78" fill="url(#hWater)"/>' + _surface(8, 182, 34)
         + '<path d="M41 90 Q95 84 149 90 L110 104 H80 Z" fill="url(#hSludge)"/>'
         '<path d="M0 22 H8 V78 L80 104 H110 L182 78 V22 H190 V82 L114 112 H76 L0 82 Z" fill="url(#hConc)" stroke="#7D8B9E"/>'
         '<rect x="-1.5" y="19" width="11" height="3.5" rx="1" fill="#5A6270"/><rect x="180.5" y="19" width="11" height="3.5" rx="1" fill="#5A6270"/>'
         '<rect x="-2" y="14" width="194" height="7" rx="1" fill="#7A8591" stroke="#3D4A5C" stroke-width=".6"/>'
         '<rect x="72" y="21" width="46" height="46" fill="#FFFFFF" fill-opacity=".3" stroke="#4F7396" stroke-width="1.3"/>'
         '<rect x="88" y="2" width="14" height="12" rx="2" fill="url(#hPump)"/><line x1="95" y1="14" x2="95" y2="98" stroke="#2C3A50" stroke-width="2"/>'
         '<g data-a="fan" data-c="95" data-k="1.4"><path d="M85 60 H105 M85 46 H105" stroke="#2C3A50" stroke-width="2"/></g>'   # flocculator paddles
         '<g data-a="fan" data-c="95" data-k="0.5"><path d="M93 100 L44 82 M97 100 L146 82" stroke="#2C3A50" stroke-width="1.6"/></g>')  # scraper arms
    return 190, 112, b, (16, 22), (176, 34)


def _sym_press(u):
    n = u["name"].upper()
    if "BELT" in n:
        rolls = [(20, 30), (48, 24), (76, 36), (104, 24), (132, 36), (154, 30)]
        b = (_legs((14, -3), (156, 3), y0=56, y1=70)
             + '<rect x="6" y="12" width="158" height="4" fill="#5A6270"/><rect x="6" y="52" width="158" height="4" fill="#5A6270"/>'
             + '<path d="M12 22 L48 15 L76 27 L104 15 L132 27 L160 22" fill="none" stroke="#2C3A50" stroke-width="2"/>'
             + '<path d="M12 38 L48 31 L76 43 L104 31 L132 43 L160 38" fill="none" stroke="#2C3A50" stroke-width="2"/>'
             + '<path class="ripple" d="M12 22 L48 15 L76 27 L104 15 L132 27 L160 22 M160 38 L132 43 L104 31 L76 43 L48 31 L12 38" '
               'fill="none" stroke="#9AA1A8" stroke-width="1" stroke-dasharray="3 5"/>'                     # the belts run
             + "".join('<circle cx="%d" cy="%d" r="7" fill="url(#hSteel)" stroke="#6B7280"/>'
                       '<g data-a="spin" data-c="%d %d" data-k="2"><path d="M%d %d H%d M%d %d V%d" stroke="#5A6270" stroke-width="1"/></g>'
                       % (x, y, x, y, x - 5, y, x + 5, x, y - 5, y + 5) for x, y in rolls)
             + '<path d="M14 20 Q30 14 46 15 L46 19 Q30 18 14 24 Z" fill="url(#hSludge)"/>'
             '<rect x="6" y="2" width="24" height="10" rx="1.5" fill="url(#hSteel)" stroke="#6B7280"/>'
             '<rect x="146" y="42" width="16" height="10" rx="2" fill="url(#hPump)"/>'
             '<path d="M160 40 H170 L166 54 H160 Z" fill="url(#hSludge)"/>')
        return 172, 70, b, (16, 2), (166, 54)
    drum = ('<path d="M10 22 H110 L138 30 V40 L110 48 H10 Z" fill="url(#hSteelV)" stroke="#6B7280"/>' if "DECANTER" in n
            else '<rect x="10" y="22" width="120" height="26" rx="13" fill="url(#hSteelV)" stroke="#6B7280"/>')
    b = (_legs((20, -4), (124, 4), y0=46, y1=64) + drum
         + '<g clip-path="url(#hcDrum)"><g data-a="slide" data-l="12" data-k="1.2">'                  # the screw turns
         + "".join('<line x1="%d" y1="26" x2="%d" y2="44" stroke="#2C3A50" stroke-width="1.4"/>' % (2 + 12 * i, 10 + 12 * i) for i in range(11))
         + '</g></g>'
         + '<path d="M18 4 H42 L35 22 H25 Z" fill="url(#hSteel)" stroke="#6B7280"/>'
         '<rect x="138" y="25" width="22" height="20" rx="3" fill="url(#hPump)" stroke="#012867" stroke-width=".8"/>'
         '<rect x="132" y="31" width="7" height="8" fill="#FF6600"/>'
         '<rect x="30" y="48" width="76" height="5" fill="#5A6270"/>'
         '<path d="M110 48 H126 L122 62 H114 Z" fill="url(#hSludge)"/>')
    return 162, 64, b, (30, 4), (118, 62)


def _sym_tower(u):
    hatch = "".join('<path d="M16 %d L48 %d M16 %d L48 %d" stroke="#9AA6B5" stroke-width=".7"/>' % (50 + 8 * i, 58 + 8 * i, 58 + 8 * i, 50 + 8 * i) for i in range(5))
    b = (_legs((14, -4), (50, 4), y0=132, y1=150)
         + '<rect x="10" y="24" width="44" height="112" rx="10" fill="url(#hSteel)" stroke="#6B7280"/>'
         '<rect x="16" y="50" width="32" height="44" fill="#E7EDF4" stroke="#6B7280" stroke-width=".6"/>' + hatch
         + '<line x1="16" y1="44" x2="48" y2="44" stroke="#0B4EA2" stroke-width="1.6"/>'
         '<rect x="15" y="104" width="34" height="26" rx="4" fill="url(#hWater)"/>'
         '<rect x="22" y="4" width="20" height="15" rx="3" fill="url(#hPump)" stroke="#012867" stroke-width=".8"/>'
         '<rect x="28" y="19" width="8" height="6" fill="#5A6270"/>'
         '<g data-a="fan" data-c="32" data-k="3"><path d="M22 2 H42" stroke="#2C3A50" stroke-width="2.4" stroke-linecap="round"/></g>')
    return 64, 150, b, (12, 40), (54, 120)


def _sym_vessel(u):
    n = u["name"].upper()
    media = (("#3F3F46", "#9C8A68") if ("CARBON" in n or "ACF" in n) else ("#C98B3C", "#9C8A68") if "SOFTENER" in n
             else ("#E7D39E", "#B39C72"))
    b = (_legs((18, -5), (46, 5), y0=110, y1=136)
         + '<rect x="8" y="0" width="48" height="118" rx="22" ry="14" fill="url(#hSteel)" stroke="#6B7280"/>'
         '<rect x="16" y="34" width="32" height="42" fill="%s" stroke="#6B7280" stroke-width=".6"/>'
         '<rect x="16" y="76" width="32" height="16" fill="%s" stroke="#6B7280" stroke-width=".6"/>' % media)
    return 64, 136, b, (16, 6), (50, 100)


def _sym_uf(u):
    mods = "".join('<rect x="%d" y="10" width="18" height="114" rx="9" fill="url(#hMemV)" stroke="#5C7A99" stroke-width=".8"/>' % (19 + 28 * i) for i in range(5))
    b = ('<rect x="0" y="138" width="168" height="7" fill="#3D4A5C"/><rect x="4" y="0" width="4" height="138" fill="#5A6270"/>'
         '<rect x="160" y="0" width="4" height="138" fill="#5A6270"/><rect x="8" y="1" width="152" height="7" rx="2" fill="#123F86"/>'
         '<rect x="8" y="126" width="152" height="7" rx="2" fill="#123F86"/>' + mods)
    return 168, 145, b, (10, 130), (156, 4)


def _sym_roskid(u):
    mem = "".join('<rect x="30" y="%d" width="158" height="17" rx="8" fill="url(#hMem)" stroke="#2F5A94" stroke-width=".8"/>'
                  '<rect x="26" y="%d" width="6" height="13" rx="1" fill="#2F5A94"/><rect x="186" y="%d" width="6" height="13" rx="1" fill="#2F5A94"/>'
                  % (10 + 26 * i, 12 + 26 * i, 12 + 26 * i) for i in range(3))
    b = ('<rect x="0" y="128" width="200" height="7" fill="#3D4A5C"/><rect x="4" y="0" width="4" height="128" fill="#5A6270"/>'
         '<rect x="192" y="0" width="4" height="128" fill="#5A6270"/><rect x="4" y="0" width="192" height="3" fill="#5A6270"/>' + mem
         + '<use href="#hPmp" x="11" y="94"/><circle cx="159" cy="106" r="7" fill="#FFFFFF" stroke="#3D4A5C" stroke-width="1.2"/>'
         '<line x1="159" y1="106" x2="163" y2="102" stroke="#C8102E" stroke-width="1.2"/>')
    return 200, 135, b, (12, 100), (192, 18)


def _sym_dosing():
    b = ('<rect x="11" y="0" width="12" height="7" fill="#5A6270"/><rect x="0" y="7" width="34" height="50" rx="4" fill="#FFFFFF" stroke="#7D8B9E"/>'
         '<rect x="1" y="29" width="32" height="27" rx="3" fill="url(#hChem)"/>')
    return 34, 57, b


def _sym_truck():
    b = ('<path d="M4 10 H78 V40 H4 Z" fill="#E7EDF4" stroke="#5A6270"/><path d="M8 16 Q40 2 74 16 V20 H8 Z" fill="url(#hSludge)"/>'
         '<path d="M82 18 H102 L114 30 V40 H82 Z" fill="url(#hPump)" stroke="#012867"/><path d="M88 22 H100 L108 30 H88 Z" fill="#DBE4EE"/>'
         '<rect x="2" y="40" width="114" height="4" fill="#2C3A50"/>'
         + "".join('<circle cx="%d" cy="48" r="8" fill="#2C3A50"/><circle cx="%d" cy="48" r="3" fill="#9AA1A8"/>' % (c, c) for c in (20, 40, 100)))
    return 118, 56, b


SYM = {"screener": _sym_screener, "ct": _sym_ct, "daf": _sym_daf, "clarifier": _sym_clarifier, "press": _sym_press,
       "tower": _sym_tower, "vessel": _sym_vessel, "uf": _sym_uf, "roskid": _sym_roskid}
MAXH = {"screener": 72, "ct": 140, "daf": 84, "clarifier": 104, "press": 62, "tower": 132, "vessel": 112, "uf": 112, "roskid": 112}


def _put(body, dw, dh, cx, bottom, w=None, h=None):
    """local symbol scaled to fit w x h, centred on cx, standing on bottom -> svg, bbox, transform(lx, ly)"""
    k = min(w / dw if w else 1e9, h / dh if h else 1e9)
    x, y = cx - dw * k / 2, bottom - dh * k
    return ('<g transform="translate(%.2f %.2f) scale(%.4f)">%s</g>' % (x, y, k, body), (x, y, x + dw * k, y + dh * k),
            lambda p: (x + p[0] * k, y + p[1] * k))


def _shadow(cx, y, rx):
    return '<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="#012867" fill-opacity=".10"/>' % (cx, y, rx, 4.5 * FK)


# ------------------------------------------------------------------ tank sections
def _tank(g, S, hopper=False, sludge=False):
    """section of an RCC tank (reference look): concrete walls, graded water (or sludge), labels, pumps, diffusers"""
    x, top, w, h = g["x"], g["top"], g["w"], g["h"]
    G = top + h
    t = 6 * S
    wl = g.get("wl") or (top + 0.16 * h)                 # water level (TWL when the tank is drawn to its levels)
    ix0, ix1, ib = x + t, x + w - t, G - t
    cx = x + w / 2
    water = "url(#hSludgeW)" if sludge else "url(#hReuse)" if g.get("treated") else "url(#hWater)"
    o = [] if g.get("buried") else [_shadow(cx, G + 1, w * 0.5)]
    if hopper:
        hb, n = ib - 0.30 * h, 10 * S
        o.append('<polygon points="%s" fill="%s"/>' % (" ".join("%.1f,%.1f" % p for p in
                 [(ix0, wl), (ix1, wl), (ix1, hb), (cx + n, ib), (cx - n, ib), (ix0, hb)]), water))
        if not sludge:                                    # settled sludge in the cone
            f = 0.5
            ys = hb + f * (ib - hb)
            xl, xr = ix0 + f * (cx - n - ix0), ix1 - f * (ix1 - cx - n)
            o.append('<path d="M%.1f %.1f Q%.1f %.1f %.1f %.1f L%.1f %.1f H%.1f Z" fill="url(#hSludge)"/>'
                     % (xl, ys, cx, ys - 6 * S, xr, ys, cx + n, ib, cx - n))
        o.append('<path d="M%.1f %.1f H%.1f V%.1f L%.1f %.1f H%.1f L%.1f %.1f V%.1f H%.1f V%.1f L%.1f %.1f H%.1f L%.1f %.1f Z" '
                 'fill="url(#hConc)" stroke="#7D8B9E" stroke-width="1"/>'
                 % (x, top, ix0, hb, cx - n, ib, cx + n, ix1, hb, top, x + w, hb + t * .6, cx + n + t * .5, G, cx - n - t * .5, x, hb + t * .6))
        if g["kind"] == "thickener":                      # picket fence thickener: drive shaft and rakes
            o.append('<path d="M%.1f %.1f V%.1f" stroke="#2C3A50" stroke-width="%.1f"/>' % (cx, wl - 8 * S, ib - 4 * S, 1.6 * S))
            o.append('<g data-a="fan" data-c="%.1f" data-k="0.5"><path d="M%.1f %.1f L%.1f %.1f M%.1f %.1f L%.1f %.1f" stroke="#2C3A50" stroke-width="%.1f"/></g>'
                     % (cx, cx - 2, ib - 4 * S, ix0 + 8 * S, hb + 4 * S, cx + 2, ib - 4 * S, ix1 - 8 * S, hb + 4 * S, 1.6 * S))   # rakes turn
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="url(#hPump)"/>' % (cx - 6 * S, wl - 18 * S, 12 * S, 10 * S, 2 * S))
    else:
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>' % (ix0, wl, ix1 - ix0, ib - wl, water))
        o.append('<path d="M%.1f %.1f H%.1f V%.1f H%.1f V%.1f H%.1f V%.1f H%.1f Z" fill="url(#hConc)" stroke="#7D8B9E" stroke-width="1"/>'
                 % (x, top, ix0, ib, ix1, top, x + w, G, x))
    o.append(_surface(ix0, ix1, wl).replace('stroke-width="1.4"', 'stroke-width="%.1f"' % (1.2 * S)))
    if (g.get("u") or {}).get("part"):                    # two compartments (colour removal tank - I / II): partition
        xm, gap = cx, 0.10 * h                            # wall, water flows through the bottom opening (user 2026-11-16)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="url(#hConc)" stroke="#7D8B9E" stroke-width=".8"/>'
                 % (xm - t / 2, top, t, ib - gap - top))
        o.append(_path([(xm - 14 * S, ib - gap / 2), (xm + 14 * S, ib - gap / 2)], "feed", 1.4))
        o.append(_t(xm, ib - gap - 4 * S, "flow through bottom", 5.6 * S / FK, MUTED))
        for xx, s_ in ((x + w * 0.25, "Tank - I"), (x + w * 0.75, "Tank - II")):
            o.append(_t(xx, ib - gap - 16 * S, s_, 7 * S / FK, NAVY, weight="600"))
    for xc in (x + t / 2, x + w - t / 2):                 # wall copings
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="1" fill="#5A6270"/>' % (xc - t * .7, top - 3 * S, t * 1.4, 3.5 * S))
    ly = wl + 15 * S
    if g.get("roof"):                                     # closed by a roof slab over the whole tank (overhang both
        st = 6 * S                                        # sides), cutouts under the cooling tower (user's sketch)
        edges = [x - 5 * S] + [v for ox, ow in g["roof"] for v in (ox, ox + ow)] + [x + w + 5 * S]
        for a_, b_ in zip(edges[::2], edges[1::2]):
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#F6E3C6" stroke="#C9A57A" stroke-width=".8"/>'
                     % (a_, top - st, b_ - a_, st))
        px_, pw_, ph_ = g["plinth"]                       # tower base on the slab
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#F6E3C6" stroke="#C9A57A" stroke-width=".8"/>'
                 % (px_, top - st - ph_, pw_, ph_))
        ly += 30 * S                                      # names below the water-outlet arrows
    if g["kind"] == "lamella":                            # tube settler pack under the water level
        py, ph = wl + 6 * S, 22 * S
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#EAF3FA" stroke="#6B8BA8"/>'
                 '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="url(#hTube)"/>'
                 % (ix0 + 8 * S, py, ix1 - ix0 - 16 * S, ph, ix0 + 8 * S, py, ix1 - ix0 - 16 * S, ph))
        ly = py + ph + 12 * S
    # labels: flow tag (orange), name (navy), pump line (grey)
    if g.get("flow"):
        o.append(_t(cx, ly, g["flow"], 7.2 * S / FK, TAG, weight="600"))
        ly += 12 * S
    for ln in _wrap(nice(g["label"]), max(8, int((w - 2 * t) / (6.0 * S))))[:3]:
        o.append(_t(cx, ly, ln, 10 * S / FK, NAVY, weight="600"))
        ly += 11.5 * S
    for s_ in g.get("ptxt", [])[:2]:
        o.append(_t(cx, ly, s_, 6.6 * S / FK, MUTED))
        ly += 9 * S
    if g["kind"] == "mbr":                                # membrane modules on a frame, permeate header on top
        mb, mt = ib - 10 * S, ib - 0.40 * h
        n = max(3, int((ix1 - ix0 - 24 * S) // (17 * S)))
        x_a = ix0 + 12 * S
        step = (ix1 - ix0 - 24 * S) / n
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="1" fill="#123F86"/>' % (x_a, mt - 5 * S, step * n, 4 * S))
        for i in range(n):
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="url(#hMemV)" stroke="#5C7A99" stroke-width=".7"/>'
                     % (x_a + i * step + step * .15, mt, step * .7, mb - mt, step * .35))
    if g.get("air"):                                      # diffuser grid + rising bubbles
        fy = ib - 3 * S
        n = max(2, int((ix1 - ix0 - 20) // (18 * S)))
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#5A6270" stroke-width="%.1f"/>' % (ix0 + 6 * S, fy + 2 * S, ix1 - 30 * S, fy + 2 * S, 1.2 * S))
        for i in range(n):
            dx = ix0 + 12 * S + i * (ix1 - ix0 - 50 * S) / max(n - 1, 1)
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="#2C3A50"/>' % (dx - 6 * S, fy - 2 * S, 12 * S, 3.5 * S, 1.5 * S))
            for j in range(3):
                o.append('<circle class="bub" style="animation-delay:%.2fs" cx="%.1f" cy="%.1f" r="%.1f" fill="#fff" stroke="#7E9CC8" stroke-width="0.7"/>'
                         % ((i * 0.37 + j * 0.8) % 2.4, dx + ((i + j) % 3 - 1) * 2.5 * S, fy - (8 + j * 9) * S, (1.4 + .3 * ((i + j) % 3)) * S))
    for i in range(min(3, g.get("nsub", 0))):            # submersible pumps on the floor, outlet side
        o.append('<use href="#hSub" transform="translate(%.1f %.1f) scale(%.3f)"/>' % (ix1 - (20 + 18 * i) * S, ib - 23 * S, S))
    return "".join(o)


def _unit(k, g, S):
    """draw one unit; sets g['in'] (where incoming lines land), g['out'] (where its outlet line starts), g['bb']"""
    kd, x, top, w, h, G = g["kind"], g["x"], g["top"], g["w"], g["h"], g["G"]
    cx = x + w / 2
    o = []
    if kd in ("tank", "bio", "lamella", "thickener", "mbr"):
        o.append(_tank(g, S, hopper=kd in ("lamella", "thickener"), sludge=kd == "thickener"))
        g["in"] = (x + 16 * S, top)
        g["out"] = (x + w - 14 * S, top + h - 30 * S) if g.get("nsub") else (x + w - 14 * S, g.get("wl") or (top + 0.16 * h))
    else:
        dw, dh, body, pin, pout = (_sym_ct_slab if g.get("on_slab") and kd == "ct" else SYM[kd])(g["u"])
        s_, bb, tr = _put(body, dw, dh, cx, G, w=w - 6, h=min(MAXH[kd] * S, h * 0.95))   # never taller than the row's tanks
        o += [_shadow(cx, G + 1, (bb[2] - bb[0]) * 0.5), s_]
        g["bb"], g["in"], g["out"] = bb, tr(pin), tr(pout)
        ly, lx, anc = G + 12 * S, cx, "middle"
        if g.get("on_slab") and kd == "ct":              # cooling tower on a roof slab: name left of its lower part (the lines
            lx, anc = bb[0] - 6 * S, "end"                # to the tank's slab and the tower's top stay clear)
            ly = bb[3] - (14 + (12 if g.get("flow") else 0)) * S
        elif g.get("on_slab"):                            # other towers on a slab: name above
            ly = bb[1] - (8 + (12 if g.get("flow") else 0) + (10 if g.get("ptxt") else 0)) * S
        if g.get("flow"):
            o.append(_t(lx, ly, g["flow"], 7.2 * S / FK, TAG, anc, weight="600"))
            ly += 12 * S
        o.append(_t(lx, ly, nice(g["label"]), 10 * S / FK, NAVY, anc, weight="600"))
        if g.get("ptxt"):
            o.append(_t(lx, ly + 10 * S, " · ".join(g["ptxt"][:2]), 6.6 * S / FK, MUTED, anc))
    if g.get("recirc") and g.get("bb") and g.get("alone"):   # equipment alone on its sheet: recirculation pump beside it
        bb = g["bb"]
        pw = 62 * S * 0.9
        px, py = bb[0] - 30 * S - pw, G - 30 * S * 0.9
        o.append('<use href="#hPmp" transform="translate(%.1f %.1f) scale(%.3f)"/>' % (px, py, S * 0.9))
        yb, yt = bb[3] - 14 * S, bb[1] - 18 * S
        o.append(_path([(bb[0] + 4, yb), (px + pw + 10 * S, yb), (px + pw * .62, py + 5 * S)], "recirc", 1.6))
        o.append(_path([(px + 11 * S, py), (px + 11 * S, yt), (bb[0] + 26 * S, yt), (bb[0] + 26 * S, bb[1] + 6)], "recirc", 1.6))
        o.append(_t(px + pw / 2, G + 12 * S, "Recirculation pump", 7 * S / FK, RECIRC, weight="600"))
        o.append(_t((px + bb[0]) / 2 + 20 * S, yt - 5, "Recirculation " + g["recirc"], 6.6 * S / FK, RECIRC, weight="600"))
    elif g.get("recirc"):                                 # tank / shared row: recirculation loop over it
        top = g["bb"][1] if g.get("bb") else top
        x1, x2, yy = x + w * 0.30, x + w * 0.62, top - 14 * S
        o.append(_path([(x1, top), (x1, yy), (x2, yy), (x2, top + 2)], "recirc", 1.6))
        o.append(_t((x1 + x2) / 2, yy - 4, "Recirculation " + g["recirc"], 6.6 * S / FK, RECIRC, weight="600"))
    return "".join(o)


# ------------------------------------------------------------------ front end: one levelled civil section
# (user's "Prompt -1" sheet, Image-2): screener trench on top of the lifting sump (inlet from the left, horizontal flow,
# overflow into the sump), sump 0.5 m above ground and the rest below, DAF on the sump's roof slab, cooling tower - I
# raised over the EQ tank so its basin feeds the DAF by gravity, DAF permeate overflows into the EQ. Drawn to scale in
# metres with level marks; every member keeps x / w / top / h / G / in / out so the sheet's other lines reach it.
FRONT = ("scr", "lift", "ct", "daf", "eq")
FE_ROWS = 2.6                                          # combined sheet: the section is as tall as 2.6 rows
FE = dict(LT=3.6, WS=7.0, GAP=0.6, WEQ=8.0, CTW=4.0, Z0=-4.3, XL=2.4, XR=1.9, PZ=0.0)   # PZ: DAF pump deck (m)
DAF_PW, DAF_PP = 1.1, 1.25                            # DAF pump symbol width / pitch on the sump roof slab (m)


def daf_pumps(u):
    """(recirculation pumps, sludge pumps) of the DAF from the costing tool: bubble generation pumps recirculate,
    the DAF system's surface-mount pumps take the hopper sludge and scum (user's DAF sketch 2026-11-16)"""
    rec = sum(pm["qty"] for pm in u["pumps"] if pm["qty"] > 0 and ("BUBBLE" in pm["desc"].upper() or pm.get("recirc")))
    sl = sum(pm["qty"] for pm in u["pumps"] if pm["qty"] > 0 and ("SURFACE" in pm["desc"].upper() or "SLUDGE" in pm["desc"].upper()))
    return rec, sl
LVL = dict(trench=-0.30, crest=0.10, tw=0.15, sump_top=0.50, sump_twl=-0.50, sump_bot=-4.00, daf_top=5.50,
           daf_twl=5.15, eq_top=4.00, eq_twl=3.40, eq_bot=-4.00, ct_basin=6.00)
FB = 0.5                                               # free board (m)
H1_ = [8.0]                                            # water depth (SWD) of the RCC tanks, set by set_levels()


def tank_levels(k=None, H1=None):
    """(top, TWL, bottom) in metres vs ground level of a tank (user 2026-11-12):
    screener +0.5 / -0.3; lifting sump +0.5 / -4.0; RCC tanks (EQ, biological, lamella, SRS, thickener, RO feed /
    permeate / reject ...) SWD + 0.5 m FB, buried 3 m for SWD 4-7.5 m, 2 m for 8-8.5 m, 5 m for 9-10 m, the rest
    above ground; distribution tank top 0.5 m over the biological tank's top, bottom = biological bottom, FB 0.5 m."""
    d = float(H1 or H1_[0])
    if k == "scr":
        return 0.5, LVL["tw"], -0.3
    if k == "lift":
        return 0.5, LVL["sump_twl"], -4.0
    if k == "mbrdr":                                      # MBR drain tank: below the MBR tank, drained into it
        return 0.3, -0.5, -3.5
    below = 3.0 if d < 8.0 else 2.0 if d < 9.0 else 5.0
    tot = d + FB
    below = min(below, tot)
    top = tot - below
    if k == "dt":
        top += 0.5
        return top, top - FB, -below
    return top, top - FB, -below


def set_levels(H1=None):
    """water depth for this drawing: EQ levels of the front-end section, its lowest level and the CT-I basin"""
    H1_[0] = float(H1 or 8.0)
    top, twl, bot = tank_levels("eq")
    LVL.update(eq_top=top, eq_twl=twl, eq_bot=bot, ct_basin=max(6.0, top + 0.8))
    FE["Z0"] = min(-4.3, bot - 0.3)


def front_keys(keys):
    """the front-end members of this sheet / row (needs the lifting sump), in process order, or []"""
    fe = [k for k in FRONT if k in keys] if "lift" in keys else []
    return fe if list(keys[:len(fe)]) == fe else []


def fe_geo(fe):
    """x of every part (metres from the trench's left end), overall width w (with label margins) and height h"""
    L, x = {}, 0.0
    if "scr" in fe:
        L["t0"], L["t1"] = 0.0, FE["LT"]
        x = FE["LT"]
    pz = FE["PZ"] if "daf" in fe else 0.0                 # DAF pump deck on the sump slab, left of the DAF
    L["s0"], L["s1"] = x, x + FE["WS"] + pz
    x = L["s1"]
    if "daf" in fe:
        L["d0"], L["d1"] = L["s0"] + 1.6 + pz, L["s1"] - 0.3
    if "eq" in fe:
        L["e0"], L["e1"] = x + FE["GAP"], x + FE["GAP"] + FE["WEQ"]
        x = L["e1"]
        if "ct" in fe:
            L["c0"], L["c1"] = L["e0"] + 1.2, L["e0"] + 1.2 + FE["CTW"]
    elif "ct" in fe:
        L["c0"], L["c1"] = x + 1.4, x + 1.4 + FE["CTW"]
        x = L["c1"]
    L["x1"] = x
    L["w"] = FE["XL"] + x + FE["XR"]
    L["ztop"] = (LVL["ct_basin"] + 7.4 if "ct" in fe else
                 max(7.4 if "daf" in fe else 5.6, (LVL["eq_top"] + 1.6) if "eq" in fe else 0.0))
    L["h"] = L["ztop"] - FE["Z0"]
    return L


def _halo_t(x, y, s, size, color=NAVY, anchor="middle", weight="600"):
    """text with a white halo, for labels over soil, concrete or pipes"""
    return ('<text x="%.1f" y="%.1f" font-size="%.2f" font-family="%s" font-weight="%s" fill="%s" text-anchor="%s" '
            'stroke="#fff" stroke-width="%.2f" stroke-linejoin="round" paint-order="stroke">%s</text>'
            % (x, y, size * FK, FONT, weight, color, anchor, 2.6 * FK, _esc(s)))


def _lvl(x, y, z, fs, anchor="start", label=None, below=False):
    """level mark: small open triangle standing on the level + 'Lvl : +0.50m' (WTT drawing style)"""
    s = 3.4 * fs
    t = label or ("G.Lvl : ±0.00m" if abs(z) < 1e-6 else "Lvl : %+.2fm" % z)
    tx = x + (5 * fs if anchor == "start" else -5 * fs)
    return ('<path d="M%.1f %.1f L%.1f %.1f H%.1f Z" fill="#fff" stroke="#3D4A5C" stroke-width="%.2f"/>'
            % (x, y, x - s, y - 1.5 * s, x + s, .8 * fs)
            + '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#3D4A5C" stroke-width="%.2f"/>' % (x - 2.4 * s, y, x + 2.4 * s, y, .8 * fs)
            + _halo_t(tx, y + (14 if below else -2.2) * fs, t, 6.6 * fs / FK, "#3D4A5C", anchor, "600"))


def _wline(pts, kind, fs, head=True):
    """a line inside water (no panel halo): coloured line + the animated white dashes"""
    d = _d(pts, 4 * fs)
    col = LINE[kind]
    o = ('<path d="%s" fill="none" stroke="%s" stroke-width="%.2f" stroke-opacity=".75" stroke-linecap="round"/>'
         '<path class="flow fo" d="%s" fill="none" stroke="#fff" stroke-opacity=".95" stroke-width="%.2f" stroke-linecap="round" '
         'style="stroke-dasharray:%.1f %.1f"/>' % (d, col, 1.6 * fs, d, .9 * fs, 2.5 * fs, 9 * fs))
    return o + (_head(pts[-2], pts[-1], col, 6 * fs) if head else "")


def _front(G_, fe, labels, bx0, yb, m):
    """draw the front-end section with its left edge (incl. label margin) at bx0 and its lowest level on yb, m px
    per metre; fills the members' geometry in G_. Returns svg (structures + the lines between members)."""
    L = fe_geo(fe)
    Z0 = FE["Z0"]

    def X(xm):
        return bx0 + (FE["XL"] + xm) * m

    def Y(z):
        return yb - (z - Z0) * m

    fs = max(0.75 * FK, min(1.35 * FK, m / 26.0))      # A1 combined: text grows with the sheet (FK)
    k_ = fs / FK                                          # _t multiplies by FK
    t = 0.3                                               # wall thickness (m)
    o, lv = [], []

    def poly(pts, fill, stroke="#7D8B9E", sw=1.0, extra=""):
        return '<path d="M%s Z" fill="%s" stroke="%s" stroke-width="%.2f"%s/>' % (
            " L".join("%.1f %.1f" % (X(a), Y(b)) for a, b in pts), fill, stroke, sw, extra)

    def rect(x0, z0, x1, z1, fill, stroke="none", sw=0.8, rx=0):
        return ('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" stroke="%s" stroke-width="%.2f"/>'
                % (X(x0), Y(z1), (x1 - x0) * m, (z1 - z0) * m, rx, fill, stroke, sw))

    def surface(x0, x1, z):
        return _surface(X(x0), X(x1), Y(z)).replace('stroke-width="1.4"', 'stroke-width="%.1f"' % (1.2 * fs))

    def labels_in(cx, z, k, lines=3):
        g = G_[k]
        y, s_ = Y(z), []
        if g.get("flow"):
            s_.append(_t(cx, y, g["flow"], 7.2 * k_, TAG, weight="600"))
            y += 12 * fs
        s_.append(_t(cx, y, nice(labels[k]), 10 * k_, NAVY, weight="600"))
        y += 10.5 * fs
        for p_ in g.get("ptxt", [])[:lines - 1]:
            s_.append(_t(cx, y, p_, 6.6 * k_, MUTED))
            y += 9 * fs
        return "".join(s_)

    def pumps(xr, n, zf):
        """submersible pumps on the floor zf, the first under the riser xr; returns the riser's start (pump top)"""
        ks = max(0.7, min(1.4, m / 24.0))
        for i in range(min(3, max(1, n))):
            px = X(xr - 0.8 * i) - 7 * ks
            o.append('<use href="#hSub" transform="translate(%.1f %.1f) scale(%.3f)"/>' % (px, Y(zf) - 23 * ks, ks))
        return X(xr), Y(zf) - 23 * ks
    # ---- ground: soil round the buried part, the ground line, G.Lvl
    xa, xz = -FE["XL"] + 0.2, L["x1"] + FE["XR"] - 0.2
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="url(#hSoil)"/>' % (X(xa), Y(0), (xz - xa) * m, (0 - Z0 + 0.35) * m))
    o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#8C6B43" stroke-width="%.2f"/>' % (X(xa), Y(0), X(xz), Y(0), 1.5 * fs))
    lv.append(_lvl(X(-1.9), Y(0), 0, fs, below=True))
    rx = L["s0"] + 0.95                                   # sump discharge riser (clear of the overflow)
    gx = L["s0"] + 1.3                                    # gravity line down to the DAF inlet
    # ---- lifting sump (0.5 m above ground, the rest below); roof slab when the DAF stands on it
    s0, s1 = L["s0"], L["s1"]
    left_top = LVL["crest"] if "scr" in fe else LVL["sump_top"]
    o.append(rect(s0 + t, LVL["sump_bot"], s1 - t, LVL["sump_twl"], "url(#hWater)"))
    o.append(surface(s0 + t, s1 - t, LVL["sump_twl"]))
    o.append(poly([(s0, left_top), (s0, LVL["sump_bot"] - 0.3), (s1, LVL["sump_bot"] - 0.3), (s1, LVL["sump_top"]), (s1 - t, LVL["sump_top"]),
                   (s1 - t, LVL["sump_bot"]), (s0 + t, LVL["sump_bot"]), (s0 + t, left_top)], "url(#hConc)"))
    if "daf" in fe:
        o.append(rect(s0 + (0 if "scr" not in fe else t), LVL["sump_top"] - 0.25, s1, LVL["sump_top"], "url(#hConc)", "#7D8B9E"))
    g = G_["lift"]
    g.update(x=X(s0), w=(s1 - s0) * m, top=Y(LVL["sump_top"]), h=(LVL["sump_top"] - LVL["sump_bot"]) * m, G=yb,
             in_y=Y(-0.2), stub_f=0.80, block=True)
    o.append(labels_in(X((rx + 0.6 + s1) / 2), -1.45, "lift"))
    lv.append(_lvl(X(s1 - 0.15), Y(LVL["sump_top"]), LVL["sump_top"], fs))
    lv.append(_lvl(X(s1 - 0.55), Y(LVL["sump_twl"]), LVL["sump_twl"], fs, "end"))
    lv.append(_lvl(X(s1 - 0.55), Y(LVL["sump_bot"]), LVL["sump_bot"], fs, "end"))
    lift_top = pumps(rx, G_["lift"].get("nsub") or 1, LVL["sump_bot"])
    # ---- screener trench at the sump's top level: inlet from the left, horizontal through the screen, overflow
    if "scr" in fe:
        t0, t1 = L["t0"], L["t1"]
        o.append(rect(t0 + t, LVL["trench"], t1, LVL["sump_top"], "#E9EEF4"))                 # far wall of the channel
        o.append(rect(t0 + t, LVL["trench"], t1, LVL["tw"], "url(#hWater)"))
        o.append(poly([(t0, LVL["sump_top"]), (t0, LVL["trench"] - 0.3), (t1, LVL["trench"] - 0.3), (t1, LVL["trench"]),
                       (t0 + t, LVL["trench"]), (t0 + t, LVL["sump_top"])], "url(#hConc)"))
        o.append(surface(t0 + t, t1, LVL["tw"]))
        # overflow over the sump wall, falling to the sump water
        o.append('<path d="M%.1f %.1f Q%.1f %.1f %.1f %.1f L%.1f %.1f Q%.1f %.1f %.1f %.1f Z" fill="#BFD3EC" fill-opacity=".85"/>'
                 % (X(t1), Y(LVL["tw"]), X(t1 + 0.55), Y(LVL["tw"]), X(t1 + 0.7), Y(LVL["sump_twl"]),
                    X(t1 + 0.42), Y(LVL["sump_twl"]), X(t1 + 0.32), Y(LVL["crest"]), X(t1), Y(LVL["crest"])))
        o.append(_wline([(X(t0 + t + 0.1), Y(-0.08)), (X(t1 - 0.05), Y(-0.08)), (X(t1 + 0.35), Y(0.0)), (X(t1 + 0.58), Y(LVL["sump_twl"] + 0.1))], "feed", fs))
        pv = (t0 + t1) / 2 - 0.1
        o.append(_screen_machine(X(pv), Y(0.62), 0.92 * m, fs))
        lv.append(_lvl(X(t0 + 0.9), Y(LVL["trench"] - 0.3) + 11 * fs, LVL["trench"], fs, label="Lvl : -0.30m (trench)"))
        g = G_["scr"]
        g.update(x=X(t0), w=(t1 - t0) * m, top=Y(LVL["sump_top"]), h=(LVL["sump_top"] - LVL["trench"]) * m, G=yb,
                 bb=(X(t0), Y(1.7), X(t1), Y(LVL["trench"] - 0.3)), stub_f=0.25, block=True)
        g["in"], g["out"] = (X(t0), Y(-0.08)), (X(t1), Y(LVL["tw"]))
        y_ = Y(0.62) - 0.92 * m - 9 * fs
        o.append(_t(X(pv), y_, nice(labels["scr"]), 10 * k_, NAVY, weight="600"))
        if g.get("flow"):
            o.append(_t(X(pv), y_ - 12 * fs, g["flow"], 7.2 * k_, TAG, weight="600"))
    # ---- EQ tank (levels from tank_levels: SWD + FB, buried part by depth), CT-I on its roof
    if "eq" in fe:
        e0, e1 = L["e0"], L["e1"]
        o.append(rect(e0 + t, LVL["eq_bot"], e1 - t, LVL["eq_twl"], "url(#hWater)"))
        o.append(surface(e0 + t, e1 - t, LVL["eq_twl"]))
        o.append(poly([(e0, LVL["eq_top"]), (e0, LVL["eq_bot"] - 0.3), (e1, LVL["eq_bot"] - 0.3), (e1, LVL["eq_top"]), (e1 - t, LVL["eq_top"]),
                       (e1 - t, LVL["eq_bot"]), (e0 + t, LVL["eq_bot"]), (e0 + t, LVL["eq_top"])], "url(#hConc)"))
        for xc in (e0 + t / 2, e1 - t / 2):
            o.append(rect(xc - t * .7, LVL["eq_top"], xc + t * .7, LVL["eq_top"] + 0.12, "#5A6270"))
        g = G_["eq"]
        g.update(x=X(e0), w=(e1 - e0) * m, top=Y(LVL["eq_top"]), h=(LVL["eq_top"] - LVL["eq_bot"]) * m, G=yb,
                 stub_f=0.88, airx=X(e1 - 1.25), block=True)
        if g.get("air"):                                  # diffuser grid + bubbles
            fy = LVL["eq_bot"] + 0.15
            o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#5A6270" stroke-width="%.1f"/>' % (X(e0 + 0.6), Y(fy) + 2, X(e1 - 1.25), Y(fy) + 2, 1.2 * fs))
            n = max(3, int((e1 - e0 - 2.2) / 0.9))
            for i in range(n):
                dx = X(e0 + 0.8 + i * (e1 - e0 - 2.6) / (n - 1))
                o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="1.5" fill="#2C3A50"/>' % (dx - 5 * fs, Y(fy) - 2, 10 * fs, 3.2 * fs))
                for j in range(3):
                    o.append('<circle class="bub" cx="%.1f" cy="%.1f" r="%.1f" fill="#fff" stroke="#7E9CC8" stroke-width=".7"/>'
                             % (dx + ((i + j) % 3 - 1) * 2.5 * fs, Y(fy) - (8 + j * 9) * fs, (1.3 + .3 * ((i + j) % 3)) * fs))
        if g.get("nsub"):
            g["out"] = pumps(e1 - 0.6, g["nsub"], LVL["eq_bot"])
        else:
            g["out"] = (X(e1 - 0.6), Y(LVL["eq_twl"]))
        g["in"] = (X(e0 + 0.55), Y(LVL["eq_top"]))
        o.append(labels_in(X(e0 + (e1 - e0) * 0.42), 1.2, "eq"))
        lv.append(_lvl(X(e1) + 6 * fs, Y(LVL["eq_top"]), LVL["eq_top"], fs))
        lv.append(_lvl(X(e1 - 0.55), Y(LVL["eq_twl"]), LVL["eq_twl"], fs, "end", label="TWL : %+.2fm" % LVL["eq_twl"]))
        lv.append(_lvl(X(e1) + 6 * fs, Y(LVL["eq_bot"]), LVL["eq_bot"], fs))
    # ---- cooling tower - I, basin above the DAF's water level (gravity feed to the DAF)
    if "ct" in fe:
        c0, c1 = L["c0"], L["c1"]
        zb, zB = (LVL["eq_top"] if "eq" in fe else 0.0), LVL["ct_basin"]
        if "eq" in fe:                                    # RCC pedestals on the EQ roof
            for xc in (c0 + 0.35, (c0 + c1) / 2, c1 - 0.35):
                o.append(rect(xc - 0.18, zb, xc + 0.18, zB - 0.25, "url(#hConc)", "#7D8B9E"))
        else:                                             # steel structure from the ground
            for xc in (c0 + 0.3, c1 - 0.3):
                o.append(rect(xc - 0.1, zb, xc + 0.1, zB - 0.25, "#5A6270"))
            o.append('<path d="M%.1f %.1f L%.1f %.1f M%.1f %.1f L%.1f %.1f" stroke="#5A6270" stroke-width="%.1f"/>'
                     % (X(c0 + 0.3), Y(zb + 0.5), X(c1 - 0.3), Y(zB - 0.6), X(c1 - 0.3), Y(zb + 0.5), X(c0 + 0.3), Y(zB - 0.6), 1.2 * fs))
        o.append(rect(c0 + 0.15, zB, c1 - 0.15, zB + 0.62, "url(#hWater)"))
        o.append(poly([(c0, zB + 0.75), (c0, zB - 0.25), (c1, zB - 0.25), (c1, zB + 0.75), (c1 - 0.15, zB + 0.75),
                       (c1 - 0.15, zB), (c0 + 0.15, zB), (c0 + 0.15, zB + 0.75)], "url(#hConc)"))
        cc = (c0 + c1) / 2
        body, (bw, bh), pin = _ct_body()                  # WTT tower (user's 3D view) standing on the basin rim
        wm = c1 - c0 - 0.4                                # tower width (m)
        kc = wm * m / bw                                  # px per local unit
        zf = zB + 0.75                                    # leg feet
        z2 = zf + (bh + 9) * wm / bw                      # top of the motor (m)
        o.append('<g transform="translate(%.2f %.2f) scale(%.4f)">%s</g>' % (X(cc - wm / 2), Y(zf) - bh * kc, kc, body))
        g = G_["ct"]
        g.update(x=X(c0), w=(c1 - c0) * m, top=Y(z2), h=(z2 - zb) * m, G=yb,
                 bb=(X(c0), Y(z2), X(c1), Y(zb)), stub_f=0.3, block=True)
        g["in"], g["out"] = (X(cc - wm / 2), Y(zf) - (bh - pin[1]) * kc), (X(c1), Y(zB + 0.3))
        y_ = Y(z2) - 6 * fs
        o.append(_t(X(cc), y_, nice(labels["ct"]), 10 * k_, NAVY, weight="600"))
        if g.get("flow"):
            o.append(_t(X(cc), y_ - 12 * fs, g["flow"], 7.2 * k_, TAG, weight="600"))
        lv.append(_lvl(X(c0) - 5 * fs, Y(zB), zB, fs, "end"))
    # ---- DAF tank on the sump's roof slab
    if "daf" in fe:
        d0, d1 = L["d0"], L["d1"]
        zb, zh, zt, zw = LVL["sump_top"], 2.6, LVL["daf_top"], LVL["daf_twl"]
        mid = (d0 + d1) / 2
        h1, h2 = (d0 + mid) / 2, (mid + d1) / 2
        hb = 1.05
        for xl in (d0 + 0.12, h1, mid, h2, d1 - 0.12):     # legs to the slab
            o.append(rect(xl - 0.07, zb, xl + 0.07, zh - 0.3 if xl in (mid,) else hb, "#5A6270"))
        shell = [(d0, zt), (d0, zh), (h1 - 0.22, hb), (h1 + 0.22, hb), (mid, zh - 0.25), (h2 - 0.22, hb), (h2 + 0.22, hb), (d1, zh), (d1, zt)]
        o.append(poly(shell, "url(#hSteelV)", "#6B7280"))
        inner = [(d0 + 0.12, zw), (d0 + 0.12, zh + 0.03), (h1 - 0.16, hb + 0.12), (h1 + 0.16, hb + 0.12), (mid, zh - 0.08),
                 (h2 - 0.16, hb + 0.12), (h2 + 0.16, hb + 0.12), (d1 - 0.12, zh + 0.03), (d1 - 0.12, zw)]
        o.append(poly(inner, "url(#hWater)", "none"))
        for hc in (h1, h2):                               # settled sludge in the hoppers
            o.append(poly([(hc - 0.55, hb + 0.62), (hc - 0.16, hb + 0.12), (hc + 0.16, hb + 0.12), (hc + 0.55, hb + 0.62)], "url(#hSludge)", "none"))
        o.append(rect(d0 + 0.12, zw - 0.18, d1 - 0.95, zw, "url(#hSludge)"))                    # float (scum) layer
        o.append(rect(d1 - 0.9, 4.25, d1 - 0.12, zt - 0.2, "url(#hSludgeW)", "#8C5A2B", .6))     # scum trough
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#2C3A50" stroke-width="%.2f"/>' % (X(d0 + 1.2), Y(2.6), X(d0 + 1.2), Y(zw - 0.25), 1.6 * fs))   # baffle
        for i in range(14):                               # micro bubbles in the contact zone
            o.append('<circle class="bub" cx="%.1f" cy="%.1f" r="%.1f" fill="#fff" stroke="#7E9CC8" stroke-width=".5"/>'
                     % (X(d0 + 0.3 + (i * 0.37) % 0.8), Y(2.9 + (i * 0.53) % 1.8), 1.1 * fs))
        cid = "hcFe%d" % int(bx0)
        sl = 0.9 * m
        o.append('<clipPath id="%s"><rect x="%.1f" y="%.1f" width="%.1f" height="%.1f"/></clipPath>' % (cid, X(d0 + 0.2), Y(zt + 0.35), (d1 - d0 - 1.2) * m, 0.45 * m))
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#5A6270" stroke-width="%.1f"/>' % (X(d0 + 0.2), Y(zt + 0.33), X(d1 - 1.0), Y(zt + 0.33), 2 * fs))
        o.append('<g clip-path="url(#%s)"><g data-a="slide" data-l="%.1f" data-k="1.2">%s</g></g>' % (cid, sl, "".join(
            '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#2C3A50" stroke-width="%.1f"/>'
            % (X(d0 - 0.7) + i * sl, Y(zt + 0.33), X(d0 - 0.7) + i * sl, Y(zw - 0.1), 1.3 * fs) for i in range(int((d1 - d0) / 0.9) + 3))))
        g = G_["daf"]
        g.update(x=X(d0), w=(d1 - d0) * m, top=Y(zt), h=(zt - zb) * m, G=yb, bb=(X(d0), Y(zt + 0.35), X(d1), Y(zb)),
                 stub_f=0.12, block=True)
        g["in"], g["out"] = (X(d0), Y(2.9)), (X(d1), Y(4.6))
        o.append(labels_in(X(mid + 0.45), 4.15, "daf", 2))
        n_r, n_s = daf_pumps(g["u"])
        n_r, n_s = min(3, n_r), min(3, n_s)
        if n_r or n_s:
            # DAF pumps on the sump roof slab in two stacks (user's DAF sketch 2026-11-16): recirculation pumps (clear
            # water from the outlet end -> contact zone) on the left, sludge pumps (hopper sludge + scum -> sludge
            # thickener) next to the DAF, drawn mirrored so their suction faces the hoppers
            kp = DAF_PW * m / 62.0                        # hPmp: 62 x 30 local, volute (13, 14), discharge (13, 0)
            ph = 30 * kp / m                              # pump height (m)
            pitch = ph + 0.42
            zs = LVL["sump_top"]
            x_rc = s0 + 1.6 + 0.45                        # recirculation stack (left)
            x_sl = x_rc + (DAF_PW + 0.85 if n_r else 0.0)  # sludge stack (next to the DAF)

            def pump(xm, j, mirror=False):
                z0 = zs + j * pitch
                if j:                                     # bracket under a stacked pump
                    o.append(rect(xm, z0 - 0.05, xm + DAF_PW, z0, "#5A6270"))
                    o.append(rect(xm + 0.04, zs, xm + 0.1, z0, "#5A6270"))
                if mirror:
                    o.append('<use href="#hPmp" transform="translate(%.1f %.1f) scale(%.4f %.4f)"/>' % (X(xm + DAF_PW), Y(z0) - 30 * kp, -kp, kp))
                    return (X(xm + DAF_PW) - 3 * kp, Y(z0) - 14 * kp), (X(xm + DAF_PW) - 13 * kp, Y(z0) - 30 * kp)
                o.append('<use href="#hPmp" transform="translate(%.1f %.1f) scale(%.4f)"/>' % (X(xm), Y(z0) - 30 * kp, kp))
                return (X(xm) + 3 * kp, Y(z0) - 14 * kp), (X(xm) + 13 * kp, Y(z0) - 30 * kp)   # suction, discharge
            if n_s:
                sp = [pump(x_sl, j, True) for j in range(n_s)]
                xsu = X(x_sl + DAF_PW + 0.22)             # suction header between the stack and the hoppers
                zh = 0.85
                for hc in (h1, h2):                       # hopper outlets down, across under the DAF to the header
                    o.append(_path([(X(hc), Y(hb)), (X(hc), Y(zh))], "sludge", 1.3, head=False))
                o.append(_path([(X(h2), Y(zh)), (xsu, Y(zh)), (xsu, sp[-1][0][1])], "sludge", 1.3, head=False))
                for su, _di in sp:
                    o.append(_path([(xsu, su[1]), (su[0] - 1, su[1])], "sludge", 1.2))
                xs_ = X(x_sl - 0.18)                      # discharge riser on the stack's far side
                for _su, di in sp:
                    o.append(_path([di, (di[0], di[1] - 0.12 * m), (xs_, di[1] - 0.12 * m)], "sludge", 1.1, head=False))
                o.append(_path([(xs_, sp[0][1][1] - 0.12 * m), (xs_, Y(zt + 0.35))], "sludge", 1.3, head=False))
                g["stub_x"] = xs_
                if g["u"].get("sludge_txt"):              # no thickener on the chain: the line still says where it goes
                    ye = Y(zt + 0.35) - 70 * fs
                    o.append(_path([(xs_, Y(zt + 0.35)), (xs_, ye)], "sludge", 1.3))
                    o.append(_t(xs_ - 4 * fs, Y(zt + 0.35) - 4 * fs, g["u"]["sludge_txt"], 6.4 * k_, SLUDGE, "start", weight="600", rot=-90))
                o.append(_halo_t(X(x_sl + DAF_PW / 2), Y(zs - 0.3), "DAF sludge pump x%d" % n_s, 5.8 * k_, SLUDGE))
            if n_r:
                rp = [pump(x_rc, j) for j in range(n_r)]
                xd = X(x_rc + DAF_PW + 0.2)               # discharge header right of the stack, into the contact zone
                zr = 3.45
                for _su, di in rp:
                    o.append(_path([di, (di[0], di[1] - 0.12 * m), (xd, di[1] - 0.12 * m)], "recirc", 1.1, head=False))
                o.append(_path([(xd, rp[0][1][1] - 0.12 * m), (xd, Y(zr)), (X(d0 + 0.14), Y(zr))], "recirc", 1.3))
                zq = zt + 0.65                            # clear water from the outlet end, over the DAF, down the left
                xq, xl_ = X(d1 + 0.18), X(x_rc - 0.22)
                o.append(_path([(X(d1 - 0.12), Y(2.8)), (xq, Y(2.8)), (xq, Y(zq)), (xl_, Y(zq)), (xl_, rp[0][0][1])], "recirc", 1.3, head=False))
                for su, _di in rp:
                    o.append(_path([(xl_, su[1]), (su[0] + 1, su[1])], "recirc", 1.2))
                o.append(_halo_t(X(x_rc + DAF_PW / 2), Y(zs - 0.3) + (9 * fs if n_s else 0), "DAF recirculation pump x%d" % n_r, 5.8 * k_, RECIRC))
                o.append(_halo_t((xl_ + xq) / 2, Y(zq) - 4 * fs, "DAF - recirculation line" + (" · " + g["recirc"].strip() if g.get("recirc", "").strip() else ""),
                                 5.8 * k_, RECIRC))
        elif g.get("recirc"):                             # pressurised recycle under the hoppers back to the contact zone
            o.append(_path([(X(d1 - 0.12), Y(2.8)), (X(d1 + 0.18), Y(2.8)), (X(d1 + 0.18), Y(0.78)), (X(d0 + 0.45), Y(0.78)),
                            (X(d0 + 0.45), Y(1.9))], "recirc", 1.3))
            o.append(_halo_t(X(mid), Y(1.12), "Recirculation " + g["recirc"].strip(), 6.2 * k_, RECIRC))
        lv.append(_lvl(X(d0 + 0.45), Y(zt), zt, fs))
    # ---- lines between the members (drawn here; the sheet skips these pairs)
    nxt = {a: b for a, b in zip(fe, fe[1:])}
    q = G_["lift"]["u"]["flow_m3d"] / 24.0
    ft = (" · %.1f m³/h" % q) if q else ""

    def tag(x, y, s, anchor="middle"):
        return _halo_t(x, y, s, 6.8 * k_, PROCESS, anchor, "600")
    d = nxt.get("lift")
    if d == "ct":
        y8 = G_["ct"]["in"][1]                            # level of the spray header
        o.append(_path([lift_top, (X(rx), y8), G_["ct"]["in"]], "feed", 2.0))
        o.append(tag(G_["ct"]["in"][0] - 8 * fs, y8 - 5 * fs, "To %s%s" % (nice(labels["ct"]), ft), "end"))
    elif d == "daf":
        o.append(_path([lift_top, (X(rx), G_["daf"]["in"][1]), G_["daf"]["in"]], "feed", 2.0))
        o.append(tag(X(rx) - 5 * fs, Y(3.2), "DAF feed" + ft, "end"))
    elif d == "eq":
        y_ = Y(LVL["eq_top"] + 0.7)
        o.append(_path([lift_top, (X(rx), y_), (G_["eq"]["in"][0], y_), (G_["eq"]["in"][0], Y(LVL["eq_twl"]))], "feed", 2.0))
        o.append(tag((X(rx) + G_["eq"]["in"][0]) / 2, y_ - 5 * fs, "%s to %s%s" % (nice(labels["lift"]), nice(labels["eq"]), ft)))
    d = nxt.get("ct")
    if d == "daf":                                        # basin -> DAF inlet by gravity
        yg = Y(LVL["ct_basin"] + 0.5)
        o.append(_path([(X(L["c0"]), yg), (X(gx), yg), (X(gx), G_["daf"]["in"][1]), G_["daf"]["in"]], "feed", 2.0))
        o.append(tag(X(L["c0"]) - 8 * fs, yg - 5 * fs, "DAF feed by gravity", "end"))
    elif d == "eq":
        xg = X(L["c0"] + 0.75)
        o.append(_path([(xg, Y(LVL["ct_basin"] - 0.25)), (xg, Y(LVL["eq_twl"]))], "feed", 2.0))
        o.append(tag(xg + 5 * fs, Y(LVL["eq_top"] + 0.9), "by gravity", "start"))
    if nxt.get("daf") == "eq":                            # DAF permeate overflow into the EQ
        xe = G_["eq"]["in"][0]
        (ox, oy) = G_["daf"]["out"]
        if oy > Y(LVL["eq_top"] + 0.3):                  # DAF outlet below the EQ top: up and over the EQ wall
            yo = Y(LVL["eq_top"] + 0.45)
            xu = ox + 0.25 * m
            o.append(_path([(ox, oy), (xu, oy), (xu, yo), (xe, yo), (xe, Y(LVL["eq_twl"]))], "feed", 2.0))
            o.append(tag(xe + 6 * fs, Y(LVL["eq_twl"]) + 14 * fs, "DAF permeate overflow to EQ", "start"))
        else:
            o.append(_path([G_["daf"]["out"], (xe, G_["daf"]["out"][1]), (xe, Y(LVL["eq_twl"]))], "feed", 2.0))
            o.append(tag(G_["daf"]["out"][0] + 3 * fs, G_["daf"]["out"][1] - 13 * fs, "DAF permeate", "start"))
            o.append(tag(G_["daf"]["out"][0] + 3 * fs, G_["daf"]["out"][1] - 5 * fs, "overflow", "start"))
    return "".join(o + lv)


def _cartridge(x, G, w=30, h=92):
    """cartridge filter housing: steel shell, cartridges seen through, legs"""
    return (_legs((x + 6, -2), (x + w - 6, 2), y0=G - 10, y1=G)
            + '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="url(#hSteel)" stroke="#6B7280"/>' % (x, G - h, w, h - 8, w / 2.4)
            + "".join('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#B9C2CC" stroke-width="2.4" stroke-linecap="round"/>'
                      % (x + 8 + i * (w - 16) / 3, G - h + 18, x + 8 + i * (w - 16) / 3, G - 22) for i in range(4)))


def _diamond(x, y, n):
    s = 6.5
    return ('<path d="M%.1f %.1f L%.1f %.1f L%.1f %.1f L%.1f %.1f Z" fill="#FFFFFF" stroke="#FF6600" stroke-width="1.3"/>'
            % (x, y - s, x + s, y, x, y + s, x - s, y) + _t(x, y + 2.4, str(n), 6.6 if n < 10 else 5.8, NAVY, weight="700"))


def ro_draw(m, title="RO system", num=1, box=(30, 100, 1131, 640), name="RO"):
    """compact RO train in the reference look, drawn into box (x, y, w, h) of the sheet: RO feed tank -> feed pump
    -> cartridge filter -> HP pump -> one membrane rack per stage with the booster between stages -> reject header
    to the reject tank, permeate header to the permeate tank; every line carries its DN, flow and velocity.
    m = hydraulic.model(d) (the proposal's saved RO design)."""
    global FK
    FK = 1.0
    E, ST, L = m["equipment"], m["stages"] or [dict(stage=1, vessels=1, elems=6, membrane="", psi="", feed_bar=None)], m["lines"]
    bx_, by_, bw_, bh_ = box
    k = min(bw_ / 1131.0, bh_ / RO_H)                   # the train spans local y 240..640
    pw, ph = bw_ / k, bh_ / k                            # panel fills the box; the train is centred in it
    dx, dy = (pw - 1131) / 2, max(0.0, (ph - RO_H) / 2) - RO_OFF
    o = []
    find = {ln["desc"]: ln for ln in L}

    def lab(desc, x, y, anchor="middle", col=None):
        """line size beside the line: DN (bold, line colour) over flow · velocity"""
        ln = find.get(desc)
        if not ln:
            return
        c = col or LINE.get(ln["group"], NAVY)
        o.append(_t(x, y, ln["dn"], 7, c, anchor, weight="700"))
        o.append(_t(x, y + 7.5, "%.1f m³/h · %.2f m/s" % (ln["flow"], ln["v"]), 6.2, MUTED, anchor))
    # ---- feed tank, feed pump, cartridge, HP pump
    G, top = 470, 320
    rej_y, perm_y, yl = 300, 262, 400                     # reject header, permeate header, HP line into the racks
    # RO feed / permeate / reject tanks to their levels (user 2026-11-12): the part above ground spans 320..470
    za, zw, zb = tank_levels("rofeed")
    mr = (G - top) / za

    def lvl_tank(d_):
        d_.update(top=G - za * mr, h=(za - zb) * mr, wl=G - zw * mr, buried=zb < 0)
        o.append(_tank(d_, 0.9 if d_["x"] < 100 else 0.85))
        xm = d_["x"] + d_["w"] - 8
        o.append(_lvl(xm, d_["top"], za, 0.8, "end") + _lvl(xm - 3, d_["wl"], zw, 0.8, "end", label="TWL : %+.2fm" % zw)
                 + _lvl(d_["x"] + 14, G - zb * mr - 6, zb, 0.8))
    yd = G - zb * mr + 5
    o.append('<rect x="8" y="%.1f" width="1118" height="%.1f" fill="url(#hSoil)"/>' % (G, yd - G))
    o.append('<line x1="8" y1="%.1f" x2="1126" y2="%.1f" stroke="#8C6B43" stroke-width="1.5"/>' % (G, G))
    tank = dict(x=20, w=110, kind="tank", label="%s feed tank" % name,
                flow="%.1f m³/h" % E["feed_flow"], ptxt=[], nsub=0, air=0)
    lvl_tank(tank)
    fp, hp = E["feed_pump"], E["hpp"]
    k1, px1 = 0.9, 150
    cx1, cy1 = px1 + 13 * k1, G - 16 * k1
    o.append(_shadow(px1 + 28, G + 1, 34))
    o.append('<use href="#hPmp" transform="translate(%.1f %.1f) scale(%.3f)"/>' % (px1, G - 30 * k1, k1))
    o.append(_path([(130, cy1), (cx1 - 9, cy1)], "feed", 2.4))
    lab("Feed Suction-1", 126, cy1 - 18, "end")
    cart_x = 232
    o.append(_shadow(cart_x + 15, G + 1, 20) + _cartridge(cart_x, G))
    o.append(_path([(cx1, G - 30 * k1), (cx1, yl - 5), (cart_x, yl - 5)], "feed", 2.4))
    lab("Feed Delivery-1", (cx1 + cart_x) / 2, yl - 21)
    k2, px2 = 1.05, 310
    cx2, cy2 = px2 + 13 * k2, G - 16 * k2
    o.append(_shadow(px2 + 32, G + 1, 38))
    o.append('<use href="#hPmp" transform="translate(%.1f %.1f) scale(%.3f)"/>' % (px2, G - 30 * k2, k2))
    o.append(_path([(cart_x + 30, cy2 - 8), (cart_x + 40, cy2 - 8), (cx2 - 10.5, cy2)], "feed", 2.4))
    lab("High pressure pump suction", (cart_x + 30 + cx2) / 2 + 4, cy2 - 30)
    for x_, lines in ((48 + 27, []), (cx1 + 15, ["Feed pump %s+%s" % (fp["duty"], fp["standby"]), "%.1f m³/h @ %s bar" % (fp["flow"] or 0, fp["head_bar"] or "-")]),
                      (cart_x + 15, ["Cartridge filter", "5 micron"]),
                      (cx2 + 18, ["HP pump %s+%s" % (hp["duty"], hp["standby"]), "%.1f m³/h @ %s bar" % (hp["flow"] or 0, hp["bar"] or "-")])):
        for j, s_ in enumerate(lines):
            o.append(_t(x_, G + 14 + 11 * j, s_, 8.5 if j == 0 else 7, NAVY if j == 0 else MUTED, weight="600" if j == 0 else "400"))
    # ---- stage racks
    n = len(ST)
    x_a, x_b, gap = 440, 880, 82
    rw = min(230, (x_b - x_a - gap * (n - 1)) / n)
    rtop = 340
    first_xl = x_a
    o.append(_path([(cx2, G - 30 * k2), (cx2, yl), (first_xl, yl)], "hp", 2.8))
    lab("High pressure pump delivery", (cx2 + first_xl) / 2, yl - 16)
    rej_xs, perm_xs = [], []
    for i, s in enumerate(ST):
        xl = x_a + i * (rw + gap)
        xr = xl + rw
        o.append(_shadow((xl + xr) / 2, G + 1, rw / 2 + 4))
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="6" fill="#3D4A5C"/>' % (xl, G - 6, rw))
        for xp in (xl + 2, xr - 5):
            o.append('<rect x="%.1f" y="%.1f" width="3.5" height="%.1f" fill="#5A6270"/>' % (xp, rtop, G - 6 - rtop))
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="3" fill="#5A6270"/>' % (xl + 2, rtop, rw - 4))
        rows = max(1, min(int(s["vessels"] or 1), 4))
        pitch = min(27.0, (G - 18 - rtop - 10) / rows)
        th = min(17.0, pitch - 6)
        for r in range(rows):
            y = rtop + 12 + r * pitch
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="url(#hMem)" stroke="#2F5A94" stroke-width=".8"/>'
                     % (xl + 12, y, rw - 24, th, th / 2))
            o.append('<rect x="%.1f" y="%.1f" width="5" height="%.1f" rx="1" fill="#2F5A94"/><rect x="%.1f" y="%.1f" width="5" height="%.1f" rx="1" fill="#2F5A94"/>'
                     % (xl + 9, y + 2, th - 4, xr - 14, y + 2, th - 4))
        if s["vessels"] > rows:
            o.append(_t((xl + xr) / 2, G - 9, "+%d more" % (s["vessels"] - rows), 6.5, MUTED))
        tag = "%d × %d-el" % (s["vessels"], s["elems"])
        o.append(_t((xl + xr) / 2, G + 14, tag, 7.5, TAG, weight="600"))
        o.append(_t((xl + xr) / 2, G + 27, "Stage %s" % s["stage"], 10, NAVY, weight="600"))
        sub = " ".join(str(v) for v in (s["membrane"], s["psi"]) if v)
        o.append(_t((xl + xr) / 2, G + 38, (sub + (" · %s bar" % s["feed_bar"] if s.get("feed_bar") is not None else "")).strip(" ·"), 6.8, MUTED))
        # reject rises to the header, permeate leaves at the side and drops to its header
        o.append(_path([(xr - 14, rtop), (xr - 14, rej_y)], "rej", 2.0, head=False))
        lab("Reject-%s, Stage-%s" % (s["stage"], s["stage"]), xr - 18, rtop - 26, "end")
        rej_xs.append(xr - 14)
        o.append(_path([(xr, G - 16), (xr + 7, G - 16), (xr + 7, perm_y)], "perm", 2.0, head=False))
        if i + 1 < n:                                     # beside its riser, or (last stage, next to the tanks)
            lab("Permeate-%s, Stage-%s" % (s["stage"], s["stage"]), xr + 11, G - 15, "start")
        else:                                             # between the permeate and reject headers
            lab("Permeate-%s, Stage-%s" % (s["stage"], s["stage"]), xr + 3, perm_y + 14, "end")
        perm_xs.append(xr + 7)
        if i + 1 < n:                                     # booster pump on the concentrate line to the next stage
            bst = next((b for b in E["boosters"] if str(b["stage"]) == str(ST[i + 1]["stage"])), None)
            nxl = xr + gap
            if bst:
                kb = 0.55
                bcx, bcy = xr + 20, yl
                o.append('<use href="#hPmp" transform="translate(%.1f %.1f) scale(%.3f)"/>' % (bcx - 13 * kb, bcy - 14 * kb, kb))
                o.append(_path([(xr, yl), (bcx - 5.5, yl)], "hp", 2.2))
                o.append(_path([(bcx, bcy - 14 * kb), (bcx, yl - 28), (nxl - 10, yl - 28), (nxl - 10, yl), (nxl, yl)], "hp", 2.2))
                o.append(_t(xr + gap / 2, yl - 52, "Booster %s+%s" % (bst["duty"], bst["standby"]), 7, "#5B2A86", weight="600"))
                o.append(_t(xr + gap / 2, yl - 43, "%.1f m³/h @ %s bar" % (bst["flow"] or 0, bst["bar"] or "-"), 6.3, MUTED))
                bi = E["boosters"].index(bst) + 1
                for j, (tag_, desc) in enumerate((("in", "Booster pump-%d suction" % bi), ("out", "Booster pump-%d delivery" % bi))):
                    ln = find.get(desc)
                    if ln:
                        o.append(_t(xr + gap / 2, yl + 18 + 8 * j, "%s %s · %.2f m/s" % (tag_, ln["dn"], ln["v"]), 6.2, NAVY))
            else:
                o.append(_path([(xr, yl), (nxl, yl)], "hp", 2.2))
    # ---- permeate header -> permeate tank, reject header -> reject tank (both on the ground, side by side)
    pt = dict(x=903, w=100, kind="tank", label="%s permeate tank" % name, flow="%.1f m³/h" % E["perm_flow"],
              ptxt=[], nsub=0, air=0, treated=True)
    lvl_tank(pt)
    rt = dict(x=1013, w=100, kind="tank", label="%s reject tank" % name, flow="%.1f m³/h" % max(0.0, E["feed_flow"] - E["perm_flow"]),
              ptxt=[], nsub=0, air=0)
    lvl_tank(rt)
    o.append(_path([(rej_xs[0], rej_y), (1035, rej_y), (1035, top + 16)], "rej", 2.2))
    o.append(_t(rej_xs[0] + 4, rej_y - 5, "Reject header to reject tank", 7.5, LINE["rej"], "start", weight="600"))
    o.append(_path([(perm_xs[0], perm_y), (925, perm_y), (925, top + 16)], "perm", 2.4))
    lab("Permeate COMMON", 919, perm_y - 16, "end")
    o.append(_t(perm_xs[0] + 4, perm_y + 13, "Permeate header to permeate tank", 7.5, LINE["perm"], "start", weight="600"))
    o.append(_t(18, 628, "Line sizes: DN · flow · actual velocity, SS316L ASME SCH 5S/10 (ro_items reference tables); "
                         "the designer confirms routing and the IMSDesign projection.", 7.2, MUTED, "start"))
    return ('<g transform="translate(%.2f %.2f) scale(%.4f)">%s<g transform="translate(%.1f %.1f)">%s</g></g>'
            % (bx_, by_, k, _panel(0, 0, pw, ph, num, title), dx, dy, "".join(o)))


def ro_xy(box, lx, ly):
    """sheet point of a local point of the RO train drawn by ro_draw(box=box)"""
    bx_, by_, bw_, bh_ = box
    k = min(bw_ / 1131.0, bh_ / RO_H)
    pw, ph = bw_ / k, bh_ / k
    dx, dy = (pw - 1131) / 2, max(0.0, (ph - RO_H) / 2) - RO_OFF
    return bx_ + (dx + lx) * k, by_ + (dy + ly) * k


def ro_anchor(box):
    """sheet points just above the RO feed tank of ro_draw(box=box): where a line from the plant enters it, and
    the lane above it"""
    return ro_xy(box, 40, 318), ro_xy(box, 40, 270)


def ro_reject_link(box_a, box_b, x_corr, label="Reject to reject RO"):
    """pipe from the reject tank of RO train a to the feed tank of RO train b (both drawn by ro_draw), down the
    right-edge corridor x_corr"""
    a = ro_xy(box_a, 1112, 400)                          # reject tank, right wall
    (tx, ty), (_, ly) = ro_anchor(box_b)
    o = _path([a, (x_corr, a[1]), (x_corr, ly), (tx, ly), (tx, ty)], "rej", 2.8 / FK)
    return o + _t(x_corr - 8, ly - 8, label, 9.5 / FK, LINE["rej"], "end", weight="600")


def _panel(x, y, w, h, num, title):
    r = 10 * FK
    return ('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" stroke="%s" stroke-width="1"/>'
            '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"/>' % (x, y, w, h, r, PANEL, PANEL_EDGE, x + 22 * FK, y + 19 * FK, 10 * FK, NAVY)
            + _t(x + 22 * FK, y + 23 * FK, str(num), 10, "#FFFFFF", weight="700")
            + _t(x + 38 * FK, y + 23.5 * FK, title, 11.5, NAVY, "start", weight="600"))


def _group_title(grp):
    if any(k in ("srs", "thk", "scp") for k in grp):
        return "Sludge handling"
    if any(k.startswith("p_") for k in grp):
        return "Printing stream"
    if grp and grp[0] in ("mbrdr", "tarsft") or (grp and grp[0].startswith("t")):
        return "Side streams (MBR drain / contaminants removal / CTS)"
    return "Process stream"


def count_rows(groups, present, W):
    """rows the combined sheet will use for these groups (same wrapping as draw; the front-end section counts as
    FE_ROWS rows)"""
    avail = (W - 40.0) - X0 - 120
    n = 0
    for grp in groups:
        ws, cur = 0.0, 0
        fe = front_keys(grp)
        if fe:
            n += FE_ROWS - (1 if len(fe) == len(grp) else 0)
        for k in grp[len(fe):]:
            w = SLOT[kind_of(k, present[k])]
            if cur and ws + w > avail / 1.6:
                n, ws, cur = n + 1, 0.0, 0
            ws, cur = ws + w, cur + 1
        n += 1
    return n


def draw(keys, ctx, canvas=(1191, 842), groups=None, bottom=746):
    """keys: units of this sheet in process order; ctx: present, labels, E, code_of, no, c, Q, flow_of, pump_flow,
    pump_lines, sludge_units (+ title: the sheet's stage name). canvas: page size; groups: unit groups that each
    start a new row (combined sheet); bottom: lowest y the drawing may use (top of the info bar)."""
    present, labels, E = ctx["present"], ctx["labels"], ctx["E"]
    if not keys:
        return ""
    W, H = canvas
    x0_, x1_ = X0, W - 40.0
    G_ = {}
    for k in keys:
        u = present[k]
        kd = kind_of(k, u)
        G_[k] = dict(kind=kd, u=u, label=labels[k], w=SLOT[kd])
    # towers standing on a tank's roof slab (no slot of their own): CT-II on the distribution (else denitrification)
    # tank; the alkalinity removal (TARS) tower on colour removal tank - I (user 2026-11-12 / 11-16)
    hostk = "dt" if "dt" in G_ else "dnt" if "dnt" in G_ else None
    ONS = [("ct2", hostk)] if ("ct2" in G_ and hostk) else []
    for k in keys:
        if G_[k]["kind"] == "tower" and present[k].get("kind_hint") == "tower":
            hk_ = next((h_ for h_ in keys if present[h_].get("part")), None)
            if hk_:
                ONS.append((k, hk_))
    tops = {a_ for a_, _ in ONS}
    top_of = {b_: a_ for a_, b_ in ONS}
    on_dt = bool(ONS) and ONS[0][0] == "ct2"
    keys_all = keys
    if tops:
        keys = [k for k in keys if k not in tops]
        groups = [[k for k in g_ if k not in tops] for g_ in groups] if groups else groups
    total = sum(G_[k]["w"] for k in keys)
    avail = x1_ - x0_ - 120
    global FK
    fe = front_keys(keys)                                # screener / sump / CT-I / DAF / EQ as one levelled section
    FE["PZ"] = 0.0
    if "daf" in fe:
        n_r, n_s = daf_pumps(present["daf"])
        n_p = min(3, n_r) + min(3, n_s)
        FE["PZ"] = ((DAF_PW + 0.85) * (bool(n_r) + bool(n_s)) + 0.3) if n_p else 0.0   # two pump stacks
    fg = fe_geo(fe) if fe else None
    CT_M = 4.6                                           # tower on the DT slab: height budget (m) on a to-scale row
    if fg and on_dt and not groups:                      # room over the DT (beside the section) for its tower
        fg["ztop"] = max(fg["ztop"], tank_levels(hostk)[0] + CT_M + 1.8)
        fg["h"] = fg["ztop"] - FE["Z0"]
    m = 0.0                                              # px per metre of that section

    def rest_w(r):
        return sum(G_[k]["w"] for k in r if k != "FE")
    if groups:                                           # combined sheet: every group starts a row, long ones wrap
        rows, row_group = [], []
        for gi, grp in enumerate(groups):
            cur, ws = [], 0.0
            for k in grp:
                if k in fe:                              # the front end is a row of its own
                    if k == fe[0]:
                        rows.append(["FE"])
                        row_group.append(gi)
                    continue
                if cur and ws + G_[k]["w"] > avail / 1.6:  # rows sized for a drawing scale of about 1.6
                    rows.append(cur)
                    row_group.append(gi)
                    cur, ws = [], 0.0
                cur.append(k)
                ws += G_[k]["w"]
            if cur:
                rows.append(cur)
                row_group.append(gi)
        widths = [rest_w(r) for r in rows if r != ["FE"]]
        S = max(0.9, min(1.8, avail / max(widths))) if widths else 1.6
        top0 = 300.0
        wts = [FE_ROWS if r == ["FE"] else 1.45 if any(b_ in r for _, b_ in ONS) else 1.0 for r in rows]   # room for the DT tower
        unit_h = (bottom - 70 - top0) / sum(wts)
        starts = [top0 + unit_h * sum(wts[:i]) for i in range(len(rows))]
        pitches = [unit_h * w_ for w_ in wts]
        grounds = [a + b - 30 for a, b in zip(starts, pitches)]
        hcap = [max(p_ - 230, p_ * 0.42) for p_ in pitches]   # lanes between the rows, tanks never flattened
        row_S = [S] * len(rows)
        if fe:
            m = min(avail / fg["w"], (pitches[rows.index(["FE"])] - 120 * S) / fg["h"])
    else:
        row_group = [0]
        if fe:                                           # the section first, the other units beside it or below
            rest = [k for k in keys if k not in fe]
            ytop, ybot = 150.0, bottom - 24
            m_two = min(avail / fg["w"], 285.0 / fg["h"])
            m_one = min((avail - 30 - rest_w(rest) * 0.85) / fg["w"] if rest else avail / fg["w"], (ybot - ytop) / fg["h"])
            if not rest or m_one >= 1.15 * m_two:
                m = m_one
                rows = [["FE"] + rest]
                row_S = [min(1.0, (avail - 30 - fg["w"] * m) / rest_w(rest)) if rest else 1.0]
                grounds = [ytop + fg["h"] * m + 0.55 * max(0.0, ybot - 60 - ytop - fg["h"] * m)]   # centred, room for dosing
                hcap = [150.0]
            else:
                m = m_two
                room = avail - 30 - fg["w"] * m
                j = 0
                while j < len(rest) and rest_w(rest[:j + 1]) * 0.85 <= room:
                    j += 1
                rows = [["FE"] + rest[:j]] + ([rest[j:]] if j < len(rest) else [])
                row_S = [min(1.0, room / rest_w(rest[:j])) if j else 1.0]
                if len(rows) > 1:
                    row_S.append(max(0.6, min(1.0, avail / rest_w(rows[1]))))
                grounds = [ytop + fg["h"] * m, 712.0]
                hcap = [130.0, 160.0]
            S = row_S[-1]
        else:
            rows = [keys] if total <= avail else [keys[: (len(keys) + 1) // 2], keys[(len(keys) + 1) // 2:]]
            cap = 2.2 if len(keys) == 1 else 1.7          # a sheet with one unit draws it larger
            S = min(cap, avail / max(sum(G_[k]["w"] for k in r) for r in rows)) if len(rows) == 1 else min(1.0, avail / max(sum(G_[k]["w"] for k in r) for r in rows))
            S = max(0.7, S)
            grounds = [600.0] if len(rows) == 1 else [372.0, 640.0]
            hcap = [370.0] if len(rows) == 1 else [222.0, 210.0]
            row_S = [S] * len(rows)
        row_group = [0] * len(rows)
    FK = S if groups else 1.0                            # every call sets it (A1 combined: text grows with the drawing)
    o = []
    # ---------------- stage panels (reference: light panel, numbered heading)
    if groups:                                           # one panel per group, over its rows, never overlapping
        prev_b = top0 - 118
        for gi, grp in enumerate(groups):
            ris = [i for i, g_ in enumerate(row_group) if g_ == gi]
            y_a = max(starts[ris[0]] + 4, prev_b + 8) if gi else top0 - 112
            y_b = grounds[ris[-1]] + 40 * FK
            o.append(_panel(40, y_a, W - 80, y_b - y_a, gi + 1, _group_title(grp)))
            prev_b = y_b
    else:
        o.append(_panel(30, 100, W - 60, bottom - 106, ctx["no"].get(ctx["c"], 1), ctx.get("title") or "Process"))

    bio_bl = sum(b["qty"] for b in present["bio"]["blowers"] if b["qty"] > 0) if "bio" in present else 0

    def info(k, g):                                      # flow tag, pump text, pumps, air, recirculation of a unit
        u = g["u"]
        if k in ctx["sludge_units"]:
            pf = ctx["pump_flow"](u)
            g["flow"] = ("%g m³/h pump" % pf) if pf else "sludge line"
        else:
            g["flow"] = ("%.1f m³/h · %d m³/d" % (u["flow_m3d"] / 24.0, u["flow_m3d"])) if u["flow_m3d"] else ""
        g["ptxt"] = ctx["pump_lines"](u)
        g["nsub"] = sum(pm["qty"] for pm in u["pumps"] if pm.get("kind") == "sub" and pm["qty"] > 0)
        g["air"] = sum(b["qty"] for b in u["blowers"] if b["qty"] > 0)
        if k in ("eq", "dt", "cft") and bio_bl and not g["air"]:   # diffusers fed by a branch of the biological
            g["air"], g["diff"] = 1, True                # blower line (user 2026-11-12)
        rec = [pm for pm in u["pumps"] if (pm["recirc"] or "BUBBLE" in pm["desc"]) and pm["qty"] > 0]
        g["recirc"] = (("%g m³/h" % rec[0]["flow"]) if rec[0].get("flow") else " ") if rec else ""
    fe_svg = ""
    tanky_ = ("tank", "bio", "lamella", "thickener", "mbr")
    soil, marks = [], []
    for ri, row in enumerate(rows):
        G, Sr = grounds[ri], row_S[ri]
        h = min((150 if len(rows) == 1 else 130) * Sr, hcap[ri])
        width = sum(fg["w"] * m + (30 if len(row) > 1 else 0) if k == "FE" else G_[k]["w"] * Sr for k in row)
        x = x0_ + 60 + (avail - width) / 2
        Gu = G + FE["Z0"] * m if "FE" in row else G      # units beside the section stand on its ground line
        # tanks to their levels around one ground line (user 2026-11-12): top / TWL / bottom from tank_levels(),
        # metres to px by the row's scale (the front-end section's scale on its own row)
        zl = {k: tank_levels(k) for k in row if k != "FE" and G_[k]["kind"] in tanky_}
        mr = None
        if zl:
            zt, zb = max(v[0] for v in zl.values()), min(v[2] for v in zl.values())
            if "FE" in row:
                mr, Gl = m, Gu
            else:
                mr = h / (zt - zb)
                Gl = G + zb * mr                         # the deepest floor stays on the row's old base line
        xs_ = None
        for k in row:
            if k == "FE":
                for k2 in fe:
                    G_[k2].update(row=ri, alone=False, S=Sr)
                    info(k2, G_[k2])
                fe_svg = _front(G_, fe, labels, x, G, m)
                x += fg["w"] * m + 30
                continue
            g = G_[k]
            info(k, g)
            xs_ = x if xs_ is None else xs_
            if mr and k in zl:
                a_, w_, b_ = zl[k]
                g.update(x=x, w=g["w"] * Sr, top=Gl - a_ * mr, h=(a_ - b_) * mr, G=Gl - b_ * mr, wl=Gl - w_ * mr,
                         buried=b_ < 0, row=ri, alone=len(keys) == 1, S=Sr)
                fs_ = 0.8 * FK
                xm = x + g["w"] - 9 * fs_
                marks.append(_lvl(xm, g["top"], a_, fs_, "end"))
                marks.append(_lvl(xm - 4 * fs_, g["wl"], w_, fs_, "end", label="TWL : %+.2fm" % w_))
                marks.append(_lvl(x + 9 * fs_ + 6 * Sr, g["G"] - 6 * Sr, b_, fs_))
            elif mr:                                     # equipment beside the tanks stands on the ground line
                g.update(x=x, w=g["w"] * Sr, top=Gl - zt * mr, h=zt * mr, G=Gl, row=ri, alone=len(keys) == 1, S=Sr)
            else:
                g.update(x=x, w=g["w"] * Sr, top=Gu - h, h=h, G=Gu, row=ri, alone=len(keys) == 1, S=Sr)
            x += g["w"]
        if mr and xs_ is not None:                       # soil round the buried part, the ground line, G.Lvl
            xa, xz = xs_ - 12 * FK, x + 12 * FK
            yd = Gl - zb * mr + 5 * FK
            soil.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="url(#hSoil)"/>' % (xa, Gl, xz - xa, yd - Gl))
            soil.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#8C6B43" stroke-width="%.2f"/>' % (xa, Gl, xz, Gl, 1.5 * FK))
            if "FE" not in row:
                marks.append(_lvl(xa + 8 * FK, Gl, 0, 0.8 * FK, below=True))
    keys = keys_all
    for tk_, hk_ in ONS:                                 # tower on the tank's roof slab, cutout under it
        gd, gc = G_[hk_], G_[tk_]
        info(tk_, gc)
        Sd = gd["S"]
        ztd = tank_levels(hk_)
        is_ct = gc["kind"] == "ct"
        ratio = 1.48 if is_ct else 150.0 / 64.0          # tower height / width
        above = gd["h"] * ztd[0] / (ztd[0] - ztd[2])     # tank height above ground (px)
        ht = CT_M * m if "FE" in rows[gd["row"]] else 1.05 * above   # tower height cap (px)
        if gd["row"]:                                    # stay under the row above and its line to this row
            ht = min(ht, gd["top"] - 15 * Sd - (grounds[gd["row"] - 1] + 44 * FK + 40 * FK))
        tw = max(30 * Sd if is_ct else 22 * Sd, min(gd["w"] * (0.70 if is_ct else 0.30), (104 if is_ct else 56) * Sd, ht / ratio))
        cxd = gd["x"] + gd["w"] * (0.25 if present[hk_].get("part") else 0.5)   # TARS: over colour removal tank - I
        ph_ = 9 * Sd                                     # tower base (plinth) on the 6 S slab
        gc.update(x=cxd - tw / 2 - 3, w=tw + 6, h=tw * ratio / 0.95 + 1, G=gd["top"] - 6 * Sd - ph_, top=gd["top"] - tw * ratio,
                  row=gd["row"], alone=False, S=Sd, on_slab=True)
        gd["plinth"] = (cxd - tw / 2 - 4 * Sd, tw + 8 * Sd, ph_)
        n_o = 4                                          # water outlets through the slab under the tower
        gd["roof"] = [(cxd - tw * 0.36 + i * tw * 0.72 / (n_o - 1) - 2.5 * Sd, 5 * Sd) for i in range(n_o)]
    o.append("".join(soil))
    u_at = len(o)                                        # air header goes here: behind the towers, over the soil
    o.append(fe_svg)
    for k in keys:
        if not G_[k].get("block"):
            o.append(_unit(k, G_[k], G_[k]["S"]))
    idx = {k: i for i, k in enumerate(keys)}
    pos_row = {k: G_[k]["row"] for k in keys}
    tanky = ("tank", "bio", "lamella", "thickener", "mbr")
    # ---------------- combined sheet: every line between two units is drawn, routed over lanes above the rows and
    # a corridor at the right edge of the sheet
    lane_n, corr, riser_n = {}, [0], {}

    def row_top(ri):
        return min(min(G_[k]["top"], G_[k].get("bb", (0, 1e9))[1]) for k in keys if G_[k]["row"] == ri)

    def lane(ri):
        i = lane_n.get(ri, 0)
        lane_n[ri] = i + 1
        return row_top(ri) - (68 + 10 * i) * FK

    def corridor():                                      # x1_ - 4FK is the air main (combined sheet)
        corr[0] += 1
        return x1_ - (6 + 6 * corr[0]) * FK

    def riser(k):
        g = G_[k]
        i = riser_n.get(k, 0)
        riser_n[k] = i + 1
        if g.get("stub_f") is not None:                  # front-end member: clear of the tower / pipes
            return g["x"] + g["w"] * (g["stub_f"] + 0.07 * i), (g["top"] if g["kind"] in tanky else g["bb"][1])
        if g["kind"] in tanky:
            return g["x"] + g["w"] * (0.50 + 0.15 * i), g["top"]
        bb = g["bb"]
        return bb[0] + (bb[2] - bb[0]) * (0.45 + 0.15 * i), bb[1]

    def link(s, d, kind, ft, label=None):
        (xs, ts), (xd, td) = riser(s), riser(d)
        rs, rd = G_[s]["row"], G_[d]["row"]
        ys = lane(rs)
        if rs == rd:
            pts = [(xs, ts), (xs, ys), (xd, ys), (xd, td + 4)]
        else:
            xc, yd = corridor(), lane(rd)
            pts = [(xs, ts), (xs, ys), (xc, ys), (xc, yd), (xd, yd), (xd, td + 4)]
        o.append(_path(pts, kind, 1.8))
        o.append(inj(s, pts))
        o.append(_t(xs + 5 * FK, ys - 4 * FK, "%s%s" % (label or "%s to %s" % (nice(labels[s]), nice(labels[d])), (" · " + ft) if ft else ""),
                    7, LINE[kind], "start", weight="600"))
    def inj(s, pts):
        """inline chemical dosing (neutralization without a tank, user 2026-11-16) on the line leaving s"""
        chems = (ctx.get("inline") or {}).get(s)
        if not chems:
            return ""
        segs = [(math.hypot(b_[0] - a_[0], b_[1] - a_[1]), a_, b_) for a_, b_ in zip(pts, pts[1:])]
        _, a_, b_ = max(segs)
        xm, ym = a_[0] + 0.35 * (b_[0] - a_[0]), a_[1] + 0.35 * (b_[1] - a_[1])
        if abs(a_[0] - b_[0]) < 1e-6:                    # vertical: dosing comes in from the left
            q = [(xm - 34 * FK, ym), (xm - 2, ym)]
            tx, ty, anc = xm - 36 * FK, ym - 4 * FK, "end"
        else:                                            # horizontal: from above
            q = [(xm, ym - 30 * FK), (xm, ym - 2)]
            tx, ty, anc = xm + 4 * FK, ym - 22 * FK, "start"
        return (_path(q, "dosing", 1.4) + _t(tx, ty, "Chemical dosing (inline · %s)" % ", ".join(chems)[:24], 6.6, TAG, anc, weight="600"))
    # ---------------- process lines between neighbours on the same row (over the tanks, named)
    stubs = {k: [] for k in keys}
    j = 0
    for s, d, kind, label in E:
        s_on, d_on = s in G_, d in G_
        if s.startswith("IN"):
            if d_on:
                g = G_[d]
                yy = g.get("in_y") or (g["top"] + 0.3 * g["h"] if g["kind"] in tanky else g["in"][1])
                a, b = (g["x"] - (56 if g.get("block") else 46) * FK, yy), (g["x"] - 1, yy)
                if not g.get("block"):
                    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s"/>' % (a[0] - 6 * FK, yy - 26 * FK, 5 * FK, 52 * FK, 2 * FK, NAVY))
                o.append(_path([a, b], kind, 3.2))
                ln = label.split("|")
                o.append(_t(a[0] - 6 * FK, yy - 46 * FK, nice(ln[0]), 10.5, NAVY, "start", weight="600"))
                if len(ln) > 1:
                    o.append(_t(a[0] - 6 * FK, yy - 33 * FK, ln[1], 8.5, MUTED, "start"))
            continue
        if d == "CAKE" or d.startswith("OUT"):
            if s_on:
                g = G_[s]
                if d == "CAKE":
                    dw, dh, body = _sym_truck()
                    s_, bb, _tr = _put(body, dw, dh, g["x"] + g["w"] + 70 * FK, g["G"], h=50 * S)
                    o += [_shadow((bb[0] + bb[2]) / 2, g["G"] + 1, (bb[2] - bb[0]) * .5), s_]
                    o.append(_path([g["out"], (g["out"][0] + 18 * FK, g["out"][1]), (g["out"][0] + 18 * FK, bb[1] + 4), (bb[0] + 22 * FK, bb[1] + 4)], kind, 1.8))
                    o.append(_t((bb[0] + bb[2]) / 2, g["G"] + 13 * FK, nice(label.replace("|", " ")), 7.5, SLUDGE, weight="600"))
                elif groups and ctx.get("ro_in") and d == "OUT":   # combined sheet: piped into the RO panel's feed tank
                    (tx_, ty_), (_, ly_) = ctx["ro_in"]
                    a = g["out"] if g["kind"] not in tanky else (g["x"] + g["w"] - 10, g["top"] + 0.3 * g["h"])
                    xc = corridor()
                    o.append(_path([a, (xc, a[1]), (xc, ly_), (tx_, ly_), (tx_, ty_)], kind, 3.2))
                    o.append(_t(xc - 6 * FK, ly_ - 6 * FK, nice(label.split("|")[0]), 9.5, LINE[kind], "end", weight="600"))
                else:
                    a = g["out"] if g["kind"] not in tanky else (g["x"] + g["w"] - 10, g["top"] + 0.3 * g["h"])
                    pts = [a, (g["x"] + g["w"] + 8, a[1])] if g["kind"] in tanky else [a, (a[0] + 26 * FK, a[1])]
                    pts.append((pts[-1][0] + 40 * FK, pts[-1][1]))
                    o.append(_path(pts, kind, 3.2))
                    ln = label.split("|")
                    o.append(_t(pts[-1][0] - 38 * FK, pts[-1][1] - 22 * FK, nice(ln[0]), 9.5, LINE[kind], "start", weight="600"))
                    if len(ln) > 1:
                        o.append(_t(pts[-1][0] - 38 * FK, pts[-1][1] - 11 * FK, ln[1], 8, MUTED, "start"))
            continue
        ft = ctx["flow_of"](s, kind)
        if s in fe and d in fe and idx[d] == idx[s] + 1:  # drawn by the front-end section
            continue
        if (s, d) in ONS:                                # tower water falls through the slab cutouts into the tank
            gs, gd = G_[s], G_[d]
            Sd = gd["S"]
            y0, y1 = gs["G"] + 2 * Sd, gd["top"] + 20 * Sd
            for ox, ow in gd["roof"]:                    # one arrow per cutout, through the base and the slab
                xw = ox + ow / 2
                o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#2F6FD6"/>' % (xw - 1.6 * Sd, y0, 3.2 * Sd, y1 - y0 - 5 * Sd))
                o.append('<path d="M%.1f %.1f L%.1f %.1f L%.1f %.1f Z" fill="#2F6FD6"/>' % (xw - 4 * Sd, y1 - 6 * Sd, xw + 4 * Sd, y1 - 6 * Sd, xw, y1))
            o.append(_t(sum(ox + ow / 2 for ox, ow in gd["roof"]) / len(gd["roof"]), y1 + 10 * Sd,
                        "Water outlet", 8 * Sd / FK, NAVY, weight="600"))
            continue
        if s_on and d_on and idx[d] == idx[s] + 1:
            gs, gd = G_[s], G_[d]
            a, b = gs["out"], gd["in"]
            txt = label or "%s to %s" % (nice(labels[s]), nice(labels[d]))
            if d in tops and pos_row[s] == pos_row[d]:   # into the tower's side at its spray header
                pts = [a, (a[0], b[1]), (b[0], b[1])]
                o.append(_path(pts, kind, 2.0))
                o.append(inj(s, pts))
                o.append(_t(b[0] - 6 * FK, b[1] - 5 * FK, txt[:46] + ((" · " + ft) if ft else ""), 7, LINE[kind], "end", weight="500"))
                continue
            if pos_row[s] == pos_row[d]:                 # over the tanks, at its own level
                band = min(gs["top"], gd["top"], gs.get("bb", (0, 1e9))[1], gd.get("bb", (0, 1e9))[1]) - (20 + 11 * (j % 3)) * FK
                j += 1
                o.append(_path([a, (a[0], band), (b[0], band), (b[0], b[1] + 4)], kind, 2.0))
                o.append(inj(s, [a, (a[0], band), (b[0], band), (b[0], b[1] + 4)]))
                if s in top_of:                          # clear of the tower on the tank slab
                    o.append(_t(a[0] + 4 * FK, band - 4 * FK, txt[:46] + ((" · " + ft) if ft else ""), 7, LINE[kind], "start", weight="500"))
                else:
                    o.append(_t((a[0] + b[0]) / 2, band - 4 * FK, txt[:46] + ((" · " + ft) if ft else ""), 7, LINE[kind], weight="500"))
            else:                                        # row 1 -> row 2: out over the end, down between the rows, in
                up = gs["top"] - 14 * FK if gs["kind"] in tanky else a[1]
                xr = gs["x"] + gs["w"] + 16 * FK
                ym = gs["G"] + 44 * FK
                o.append(_path([a, (a[0], up), (xr, up), (xr, ym), (b[0], ym), (b[0], b[1] + 4)], kind, 2.0))
                o.append(inj(s, [a, (a[0], up), (xr, up), (xr, ym), (b[0], ym), (b[0], b[1] + 4)]))
                o.append(_t((xr + b[0]) / 2, ym - 4 * FK, txt[:46], 7, LINE[kind], weight="500"))
            continue
        if groups and s_on and d_on:                     # combined sheet: linked, not a riser
            link(s, d, kind, ft, label)
            continue
        if s_on:
            where = ("sheet %02d" % ctx["no"][ctx["code_of"][d]] if ctx["code_of"][d] != ctx["c"]
                     else "row %d" % (G_[d]["row"] + 1) if d in G_ else "this sheet")
            stubs[s].append(("out", kind, "%s (%s)" % (label or "To " + nice(labels[d]), where), ft))
        if d_on:
            where = ("sheet %02d" % ctx["no"][ctx["code_of"][s]] if ctx["code_of"][s] != ctx["c"]
                     else "row %d" % (G_[s]["row"] + 1) if s in G_ else "this sheet")
            stubs[d].append(("in", kind, "%s (%s)" % (label or "From " + nice(labels[s]), where), ft))
    # ---------------- lines that leave the sheet: a short riser with the text along it
    for k, lst in stubs.items():
        g = G_[k]
        tk = g["kind"] in tanky
        for i, (direction, kind, txt, ft) in enumerate(lst):
            xx = g["x"] + g["w"] * (g.get("stub_f", 0.50 if tk else 0.42) + (0.07 if g.get("block") else 0.16) * i)
            if g.get("stub_x") and kind == "sludge" and direction == "out":   # DAF: from its sludge riser
                xx = g["stub_x"]
            if k in top_of:                              # a tower stands on this tank: lines beside it, not through it
                gt = G_[top_of[k]]
                xx = min(max(gt["x"] + gt["w"] + 8 * FK, g["x"] + g["w"] * 0.80) + 14 * i * FK, g["x"] + g["w"] - 6 * FK)
            top = g["top"] if tk else g["bb"][1]
            y_end = top - (96 if g["row"] == 0 else 66) * FK
            pts = [(xx, top), (xx, y_end)] if direction == "out" else [(xx, y_end), (xx, top + 4)]
            o.append(_path(pts, kind, 1.8))
            o.append(_t(xx - 4 * FK, top - 6 * FK, txt[:40], 6.8, LINE[kind], "start", weight="600", rot=-90))
            if ft:
                o.append(_t(xx + 9 * FK, top - 6 * FK, ft, 6.8, LINE[kind], "start", weight="600", rot=-90))
    # ---------------- air: blower cabinets at the top, header over each row, drops to the diffusers
    aer = [k for k in keys if G_[k]["air"]]
    if aer:
        own = [k for k in aer if not G_[k].get("diff")]
        nb = max(G_[k]["air"] for k in own) if own else bio_bl
        branch = [k for k in aer if G_[k].get("diff")]
        kb = (62 if not groups else 52 * FK) / 79.0
        ncab = min(nb, 2)
        bw = (62 * ncab + 14 * (ncab - 1)) * kb
        if groups:            # combined: top-right corner above row 1's lanes; the air main runs down the outer corridor
            bx0 = x1_ - 2 * FK - bw
            bby = row_top(0) - (68 + 10 * lane_n.get(0, 0)) * FK - 6 * FK
        else:
            bx0, bby = x1_ - 30 * FK - bw, 166
        for i in range(ncab):
            o.append('<use href="#hBlw" transform="translate(%.1f %.1f) scale(%.3f)"/>' % (bx0 + i * 76 * kb, bby - 79 * kb, kb))
        bb = (bx0, bby - 79 * kb, bx0 + bw, bby)
        o.append(_t((bb[0] + bb[2]) / 2, bb[1] - 6 * FK, "Air blowers x%d%s" % (nb, " (biological)" if branch else ""), 9, NAVY, weight="600"))
        if groups:
            bx, by = x1_ - 4 * FK, bb[3]
            o.append(_t(bb[0] - 6 * FK, bb[3] - 4 * FK, "Air main", 7.5, AIR, "end", weight="600"))
        else:
            bx, by = bb[0] - 8 * FK, bb[3] + 8 * FK
            o.append(_path([((bb[0] + bb[2]) / 2, bb[3]), ((bb[0] + bb[2]) / 2, by), (bx, by)], "air", 1.8, head=False))
            o.append(_t(bx - 6 * FK, by - 5 * FK, "Air header" + (" · branches to %s" % " / ".join(nice(labels[k]) for k in branch) if branch else ""),
                        7.5, AIR, "end", weight="600"))
        for ri in sorted({G_[k]["row"] for k in aer}):
            top_min = min(min(G_[k]["top"], G_[k].get("bb", (0, 1e9))[1]) for k in keys
                          if G_[k]["row"] == ri and G_[k]["kind"] != "ct" and (not G_[k].get("block") or G_[k]["air"]))   # not over the CTs
            hy = top_min - 58 * FK
            if ri:                                       # stay below the row above (its units and labels)
                hy = min(max(hy, grounds[ri - 1] + 40 * FK), top_min - 8 * FK)
            row_aer = [k for k in aer if G_[k]["row"] == ri]
            xs = [G_[k].get("airx", G_[k]["x"] + 9 * S) for k in row_aer]
            o.insert(u_at, _path([(bx, by), (bx, hy), (min(xs), hy)], "air", 1.6, head=False))   # behind the towers
            for k in row_aer:
                g = G_[k]
                ax = g.get("airx", g["x"] + 9 * S)
                o.append(_path([(ax, hy), (ax, g["top"] + g["h"] - 11 * S)], "air", 1.4))
    # ---------------- dosing: chemical tank under its unit (free space only), dashed orange injection line
    for k in keys:
        g = G_[k]
        chems = [d_["chem"] for d_ in g["u"]["dosing"] if d_["qty"] > 0 and d_.get("chem")]
        if not chems:
            continue
        ix = g["x"] + g["w"] - 22 * S
        wl = g["top"] + 0.16 * g["h"] if g["kind"] in tanky else g["bb"][1]
        if g["row"] == len(rows) - 1 and not g.get("block") and not g.get("on_slab") and g["G"] + 92 * S < bottom:
            dw, dh, body = _sym_dosing()
            s_, bb, _tr = _put(body, dw, dh, g["x"] + 20 * S, g["G"] + 90 * S, h=44 * S)
            o.append(s_)
            o.append(_path([(bb[2], bb[1] + 14 * S), (ix, bb[1] + 14 * S), (ix, wl + 6)], "dosing", 1.4))
            o.append(_t(bb[2] + 4 * FK, bb[1] + 10 * S, ", ".join(chems)[:28] + " dosing", 7, TAG, "start", weight="600"))
        else:
            o.append(_path([(ix, g["top"] - 26 * FK), (ix, wl + 6)], "dosing", 1.4))
            o.append(_t(ix - 4 * FK, wl + 7, ", ".join(chems)[:24] + " dosing", 6.4, TAG, "end", weight="600"))
    o.append("".join(marks))                             # level marks on top of every line
    return "".join(o)                                    # DEFS: placed once per sheet by hydraulic_set._sheet
