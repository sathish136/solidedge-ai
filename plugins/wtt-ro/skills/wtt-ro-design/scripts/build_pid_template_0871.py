"""Build templates/wtt_pid_template_0871.dwg from the WTT-0871 (Guetermann) P&ID set - the current WTT
P&ID standard (one sheet per system area, same frame on every sheet).

Keeps from the RO sheet (WTT-0871-300): the frame block (Clipboard8613: 1..12 / A..H grid, revision band,
title block), the EQUIPMENT SYMBOLS grid, the colour key (existing at site / long pipe route / client scope /
by WTT), the title block texts and logo.  Drops the process drawing, the three tables and the revision notes.
One reference of every block in the source drawing is carried along (then deleted) so the whole WTT symbol
library is defined in the template.  The sheet is moved so the frame's lower-left corner is at 0,0.

    python -I build_pid_template_0871.py [source.dwg]
Writes also templates/wtt_pid_blocks_0871.txt (block name -> size) for the drawing code.
"""
import os
import shutil
import sys

import pythoncom
import win32com.client

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = r"\\10.15.5.57\Design share\PROJECT(2026)\WTT-0871 GUETERMANN\P&ID\27-06-2026(P&ID -REV02)\WTT-0871-ALL P&ID.dwg"
OUT = os.path.join(ROOT, "templates", "wtt_pid_template_0871.dwg")
WORK = os.path.join(os.environ.get("TEMP", HERE), "wtt_pid_0871_src.dwg")
X0, Y0, W, H = 2999.5, -1104.9, 510.5, 363.6          # RO sheet frame in the source model space


def keep(cx, cy, name, otype):
    """sheet-relative centre -> True if this entity is sheet furniture"""
    if not (-2 < cx < W + 2 and -2 < cy < H + 2):
        return False
    if otype == "AcDbBlockReference" and name == "Clipboard8613":
        return True                                            # frame / title block
    if cx > 424 and cy > 203:
        return True                                            # EQUIPMENT SYMBOLS grid
    if cx < 62 and 86 < cy < 127:
        return True                                            # colour key box
    if cx > 370 and cy < 86:
        return True                                            # title block + logo + REVISION DETAILS header
    return False


def variant_objs(objs):
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, list(objs))


def main(src=SRC):
    pythoncom.CoInitialize()
    shutil.copyfile(src, WORK)
    app = win32com.client.Dispatch("BricscadApp.AcadApplication")
    doc = app.Documents.Open(WORK, True)
    ms = doc.ModelSpace
    sheet, extra, seen = [], [], set()
    for i in range(ms.Count):
        e = ms.Item(i)
        try:
            a, b = e.GetBoundingBox()
        except Exception:
            continue
        cx, cy = (a[0] + b[0]) / 2 - X0, (a[1] + b[1]) / 2 - Y0
        nm = e.Name if e.ObjectName == "AcDbBlockReference" else ""
        if keep(cx, cy, nm, e.ObjectName):
            sheet.append(e)
            seen.add(nm)
        elif nm and nm not in seen:
            extra.append(e)                                    # one instance per block name -> library
            seen.add(nm)
    print(f"sheet entities {len(sheet)}, library refs {len(extra)}")
    ss = doc.SelectionSets.Add("WTT0871")
    ss.AddItems(variant_objs(sheet + extra))
    tmp = os.path.join(os.environ.get("TEMP", HERE), "wtt_pid_0871_wb.dwg")
    if os.path.exists(tmp):
        os.remove(tmp)
    doc.Wblock(tmp, ss)
    ss.Delete()
    doc.Close(False)

    d2 = app.Documents.Open(tmp)
    m2 = d2.ModelSpace
    lib = {}
    P = lambda x, y: win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [x, y, 0.0])
    for i in range(m2.Count - 1, -1, -1):
        e = m2.Item(i)
        a, b = e.GetBoundingBox()
        cx, cy = (a[0] + b[0]) / 2 - X0, (a[1] + b[1]) / 2 - Y0
        if e.ObjectName == "AcDbBlockReference":
            lib.setdefault(e.Name, (round(b[0] - a[0], 2), round(b[1] - a[1], 2)))
        if not (-2 < cx < W + 2 and -2 < cy < H + 2):
            e.Delete()                                         # library carrier
        else:
            e.Move(P(X0, Y0), P(0.0, 0.0))
    if os.path.exists(OUT):
        os.remove(OUT)
    d2.SaveAs(OUT)
    d2.Close(False)
    with open(os.path.join(ROOT, "templates", "wtt_pid_blocks_0871.txt"), "w", encoding="utf-8") as f:
        for k in sorted(lib):
            f.write(f"{k}\t{lib[k][0]}\t{lib[k][1]}\n")
    print(OUT, len(lib), "blocks")
    post()


def post(path=OUT):
    """Clean the built template: empty process area (library carriers that sat on the RO sheet), drop the
    'SS316' MTexts with runaway boxes, and fill the legend cells whose symbol is missing in the source
    (pressure indicator, pressure transmitter, injection valve)."""
    pythoncom.CoInitialize()
    app = win32com.client.Dispatch("BricscadApp.AcadApplication")
    d = app.Documents.Open(path)
    ms = d.ModelSpace
    P = lambda x, y: win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [x, y, 0.0])
    gone = 0
    for i in range(ms.Count - 1, -1, -1):
        e = ms.Item(i)
        try:
            if e.ObjectName == "AcDbMText" and "SS316" in e.TextString:
                e.Delete(); gone += 1
                continue
            if e.ObjectName == "AcDbBlockReference" and e.Name == "Clipboard8613":
                continue
            a, b = e.GetBoundingBox()
        except Exception:
            continue
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if cx < 422 and cy > 87 and not (cx < 62 and cy < 127):
            e.Delete(); gone += 1
    # legend cells without a symbol in the source drawing
    for nm, x, y in (("PI", 449.6, 285.5), ("PT", 489.6, 308.9)):
        r = ms.InsertBlock(P(0, 0), nm, 1, 1, 1, 0)
        a, b = r.GetBoundingBox()
        k = 4.4 / max(b[0] - a[0], b[1] - a[1])
        r.XScaleFactor = k; r.YScaleFactor = k; r.ZScaleFactor = k
        a, b = r.GetBoundingBox()
        r.Move(P((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), P(x, y))
        if r.HasAttributes:
            for at in r.GetAttributes():
                at.TextString = ""
    c = ms.AddCircle(P(449.2, 301.1), 2.2)
    t = ms.AddText("INV", P(449.2, 301.1), 1.1)
    t.Alignment = 10
    t.TextAlignmentPoint = P(449.2, 301.1)
    add_company(ms, P)
    d.Save()
    d.Close(False)
    print("post: removed", gone)


def add_company(ms, P):
    """company name + address beside the logo (the source MText has a runaway box and is not carried over)"""
    m = ms.AddMText(P(395.5, 24.6), 70.0, "{\\fTw Cen MT|b0|i0|c0|p34;WTT INTERNATIONAL PRIVATE LIMITED\\P"
                                          "3,College cross road,Avarangadu\\PTirupur-641 602. Tamilnadu.}")
    m.Height = 1.9
    m.AttachmentPoint = 1
    m.InsertionPoint = P(395.5, 24.6)
    m.LineSpacingFactor = 0.95


if __name__ == "__main__":
    if sys.argv[1:2] == ["--company"]:
        pythoncom.CoInitialize()
        _app = win32com.client.Dispatch("BricscadApp.AcadApplication")
        _d = _app.Documents.Open(OUT)
        add_company(_d.ModelSpace, lambda x, y: win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [x, y, 0.0]))
        _d.Save()
        _d.Close(False)
    elif sys.argv[1:2] == ["--post"]:
        post()
    else:
        main(*sys.argv[1:])
