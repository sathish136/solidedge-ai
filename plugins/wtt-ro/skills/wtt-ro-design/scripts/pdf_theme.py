"""WTT theme copies of a drawing PDF, made at download (vector, links and text kept).

BricsCAD's EXPORTPDF writes every colour as an 'r g b RG' / 'r g b rg' operator; these are rewritten in the page
content streams and a page background is laid under the drawing.

    bright   white page; black / dark-grey linework and text -> WTT navy; service colours kept
    dark     deep WTT navy page; greys invert (black -> white, white fills -> navy); colours keep their hue and are
             lightened so feed / permeate / reject / CIP lines stay readable on navy

Used by the P&ID set (`/api/pid/pdf/<job>?theme=bright|dark`); the electrical set draws its theme PDF in BricsCAD
(elec_sld) because its conductor colours change too.
"""
import json
import subprocess
import sys

NAVY, ORANGE = (14, 42, 104), (255, 106, 0)
BG_DARK = (9, 24, 58)
THEMES = {
    "bright": dict(bg=None, grey="navy", colour="keep"),
    "dark": dict(bg=BG_DARK, grey="invert", colour="lighten"),
}

CODE = r"""
import colorsys, json, re, sys, pymupdf
src, dst, spec = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
NAVY = [v / 255 for v in spec["navy"]]
BG = [v / 255 for v in spec["bg"]] if spec.get("bg") else None
def flip(m):
    c = [float(m.group(i)) for i in (1, 2, 3)]
    h, l, s = colorsys.rgb_to_hls(*c)
    if s < 0.25:                                           # black, greys, white
        if spec["grey"] == "navy":
            if l < 0.35:
                c = NAVY
        else:
            c = BG if (l > 0.92 and BG) else colorsys.hls_to_rgb(h, 1.0 - l * 0.92, s)
    elif spec["colour"] == "lighten" and l < 0.62:
        c = colorsys.hls_to_rgb(h, min(0.74, l + 0.24), min(1.0, s))
    return b"%.4f %.4f %.4f " % tuple(c) + m.group(4)
pat = re.compile(rb"([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+(RG|rg)\b")
doc = pymupdf.open(src)
for pg in doc:
    for x in pg.get_contents():
        doc.update_stream(x, pat.sub(flip, doc.xref_stream(x)))
    if BG:
        pg.draw_rect(pg.rect, color=None, fill=BG, overlay=False)
doc.save(dst, garbage=1, deflate=True)
"""


def themed(src, dst, theme="bright"):
    spec = dict(THEMES[theme], navy=NAVY)
    subprocess.run([sys.executable, "-I", "-c", CODE, src, dst, json.dumps(spec)], check=True, timeout=300, capture_output=True)
    return dst
