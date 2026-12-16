"""Result preview of a WTT-0871 P&ID sheet without BricsCAD.

The plant / RO drawers (pid_plant.draw_area, pid_ro.draw_ro) only talk to BricsCAD through pid_std.Sheet.
`PreviewSheet` is a Sheet whose model space records the entities instead (with BricsCAD's own block sizes and
text widths, taken once from the template), and `svg()` renders the record together with the template's
frame, title block and symbol library - so the wizard shows the sheet that "Generate" will draw.

    python -I pid_preview.py extract          # once (and after the template changes): BricsCAD -> cache json
    svg = preview_area(area, ctx)            # plant area after pid_wizard.apply_rows
    svg = preview_ro(spec, area, ctx)        # RO / RRO / NF area

Cache: cache/pid_template_0871.json = layers, model-space entities, block definitions, block bounding boxes at
0/90/180/270 deg (scale 1) and text-width calibration per style.
"""
import json
import math
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import pid_std  # noqa: E402

CACHE = os.path.join(ROOT, "cache", "pid_template_0871.json")
STYLES = {"WTT-PID": ("arial.ttf", 0.82), "WTT-PID-B": ("arialbd.ttf", 0.9)}


# --------------------------------------------------------------------------------------- extraction (BricsCAD)
def _pt(v):
    return [round(float(v[0]), 4), round(float(v[1]), 4)]


def _ent(e):
    """one BricsCAD entity -> plain dict (WCS of its owner); None for what the preview does not draw"""
    t = e.ObjectName
    d = dict(t=t, layer=e.Layer, color=int(e.Color))
    try:
        d["lw"] = int(e.Lineweight)
    except Exception:
        pass
    try:
        lt = e.Linetype
        if lt and lt.upper() not in ("BYLAYER", "CONTINUOUS"):
            d["lt"] = lt
    except Exception:
        pass
    if t == "AcDbLine":
        d.update(a=_pt(e.StartPoint), b=_pt(e.EndPoint))
    elif t == "AcDbPolyline":
        c = list(e.Coordinates)
        n = len(c) // 2
        d.update(pts=[[round(c[2 * i], 4), round(c[2 * i + 1], 4)] for i in range(n)], closed=bool(e.Closed))
        bul = []
        for i in range(n):
            try:
                bul.append(round(float(e.GetBulge(i)), 5))
            except Exception:
                bul.append(0.0)
        if any(bul):
            d["bulge"] = bul
        try:
            if e.ConstantWidth:
                d["width"] = round(float(e.ConstantWidth), 4)
        except Exception:
            pass
    elif t in ("AcDb2dPolyline", "AcDb3dPolyline"):
        c = list(e.Coordinates)
        k = 3 if t == "AcDb3dPolyline" or len(c) % 3 == 0 else 2
        d.update(t="AcDbPolyline", pts=[[round(c[i], 4), round(c[i + 1], 4)] for i in range(0, len(c), k)], closed=bool(e.Closed))
    elif t == "AcDbCircle":
        d.update(c=_pt(e.Center), r=round(float(e.Radius), 4))
    elif t == "AcDbArc":
        d.update(c=_pt(e.Center), r=round(float(e.Radius), 4), a0=float(e.StartAngle), a1=float(e.EndAngle))
    elif t == "AcDbEllipse":
        d.update(c=_pt(e.Center), major=_pt(e.MajorAxis), ratio=float(e.RadiusRatio), a0=float(e.StartAngle), a1=float(e.EndAngle))
    elif t in ("AcDbText", "AcDbAttributeDefinition", "AcDbAttribute"):
        d.update(s=e.TextString, ins=_pt(e.InsertionPoint), h=float(e.Height), rot=float(e.Rotation), al=int(e.Alignment),
                 wf=float(e.ScaleFactor), style=e.StyleName)
        try:
            d["ap"] = _pt(e.TextAlignmentPoint)
        except Exception:
            pass
        if t != "AcDbText":
            d.update(tag=e.TagString, inv=bool(e.Invisible))
    elif t == "AcDbMText":
        d.update(s=e.TextString, ins=_pt(e.InsertionPoint), h=float(e.Height), w=float(e.Width), att=int(e.AttachmentPoint),
                 rot=float(e.Rotation), style=e.StyleName)
    elif t == "AcDbBlockReference":
        d.update(name=e.Name, ins=_pt(e.InsertionPoint), sx=float(e.XScaleFactor), sy=float(e.YScaleFactor), rot=float(e.Rotation))
        if e.HasAttributes:
            d["attrs"] = [x for x in (_ent(a) for a in e.GetAttributes()) if x]
    elif t in ("AcDbSolid", "AcDbTrace"):
        c = list(e.Coordinates)
        d.update(t="AcDbSolid", pts=[[round(c[i], 4), round(c[i + 1], 4)] for i in range(0, 12, 3)])
    elif t == "AcDbHatch":
        d.update(pattern=e.PatternName, loops=[])
        try:
            for i in range(e.NumberOfLoops):
                loop = e.GetLoopAt(i)
                d["loops"].append([x for x in (_ent(o) for o in loop) if x])
        except Exception:
            pass
        if not d["loops"]:
            a, b = e.GetBoundingBox()
            d["bbox"] = _pt(a) + _pt(b)
    elif t == "AcDbSpline":
        try:
            c = list(e.FitPoints) if e.NumberOfFitPoints else list(e.ControlPoints)
            d.update(t="AcDbPolyline", pts=[[round(c[i], 4), round(c[i + 1], 4)] for i in range(0, len(c), 3)], closed=bool(e.Closed))
        except Exception:
            return None
    else:
        return None
    return d


def extract(template=None, out=CACHE, log=print):
    """Read the WTT-0871 template once through BricsCAD (a copy, closed again unsaved)."""
    import pythoncom
    import win32com.client
    from PIL import ImageFont
    pythoncom.CoInitialize()
    template = template or pid_std.TEMPLATE
    work = os.path.join(os.environ.get("TEMP", HERE), "wtt_pid_preview_extract.dwg")
    shutil.copyfile(template, work)
    app = win32com.client.Dispatch("BricscadApp.AcadApplication")
    doc = app.Documents.Open(work)
    t0 = time.time()
    try:
        ms = doc.ModelSpace
        layers = {}
        for i in range(doc.Layers.Count):
            L = doc.Layers.Item(i)
            layers[L.Name] = dict(color=int(L.Color), lw=int(L.Lineweight), on=bool(L.LayerOn) and not bool(L.Freeze))
        for nm, (c, lw) in pid_std.LAYERS.items():
            layers.setdefault(nm, dict(color=c, lw=lw, on=True))
        model = [x for x in (_ent(ms.Item(i)) for i in range(ms.Count)) if x]
        log(f"model space: {len(model)} entities ({time.time() - t0:.0f} s)")
        blocks = {}
        for i in range(doc.Blocks.Count):
            b = doc.Blocks.Item(i)
            if b.IsLayout or b.IsXRef:
                continue
            blocks[b.Name] = dict(origin=_pt(b.Origin), ents=[x for x in (_ent(b.Item(j)) for j in range(b.Count)) if x])
        log(f"blocks: {len(blocks)} ({time.time() - t0:.0f} s)")
        bbox = {}                                       # BricsCAD's own extents of each block at scale 1
        for nm in blocks:
            if nm.startswith("*"):
                continue
            bb = {}
            for rot in (0, 90, 180, 270):
                try:
                    r = ms.InsertBlock(pid_std._variant([0.0, 0.0, 0.0]), nm, 1.0, 1.0, 1.0, math.radians(rot))
                    a, b_ = r.GetBoundingBox()
                    bb[str(rot)] = _pt(a) + _pt(b_)
                    r.Delete()
                except Exception:
                    pass
            if bb:
                bbox[nm] = bb
        log(f"block extents measured ({time.time() - t0:.0f} s)")
        cal = {}                                        # text width: BricsCAD / PIL per style
        probe = "ABCDEFGHIJKLM nopqrstuvwxyz 0123456789 (Q) : M3 / hr-"
        for sty, (ttf, wf) in STYLES.items():
            try:
                st = doc.TextStyles.Add(sty)
                st.fontFile = ttf
                st.Width = wf
            except Exception:
                pass
            t = ms.AddText(probe, pid_std._variant([0.0, 0.0, 0.0]), 10.0)
            t.StyleName = sty
            a, b_ = t.GetBoundingBox()
            t.Delete()
            f = ImageFont.truetype(ttf, 1000)
            cal[sty] = (b_[0] - a[0]) / (f.getlength(probe) / 1000.0 * 10.0)
        log(f"text calibration {cal}")
    finally:
        doc.Close(False)
        try:
            os.remove(work)
        except Exception:
            pass
    data = dict(template=os.path.basename(template), mtime=os.path.getmtime(template), layers=layers, model=model,
                blocks=blocks, bbox=bbox, cal=cal)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f)
    log(f"wrote {out} ({os.path.getsize(out) // 1024} KB)")
    return data


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "extract":
        extract()
