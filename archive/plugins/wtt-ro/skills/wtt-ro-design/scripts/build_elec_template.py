"""Build templates/wtt_elec_template.dwg (+ wtt_elec_titleblock.json) from WTT's as-built electrical panel drawing.

Reference: Bhilwara WTT-0447 pretreatment panel (as-built 03.02.2025, ELECTRICAL DESIGN on the design share). Its 48
A4 sheets sit side by side in model space, each framed by the BORDER block (420 x 297 frame, grid 1-6 / A-D, title
block with the WTT logo and address); the title-block VALUES are loose Times New Roman texts over the frame.

The template keeps the drawing's blocks and text styles and an empty model space. The JSON records, in frame units
(BORDER inserted at 0,0 scale 1), where each title value sits on the reference SLD sheet (06 OF 48), so elec_sld.py
writes its own values in the same places.  Run once:  python -I build_elec_template.py
"""
import json
import os
import shutil
import sys

import pythoncom
import win32com.client

HERE = os.path.dirname(os.path.abspath(__file__))
TPL_DIR = os.path.join(os.path.dirname(HERE), "templates")
SRC = (r"\\10.15.5.57\Design share\ELECTRICAL DESIGN\PROJECTS 2024 (ELECTRICAL)\WTT-0447 BHILWARA SPINNERS\DRAWINGS"
       r"\ELECTRICAL WIRING DRAWING\ASBUILT\03.02.2025\03.02.2025 BILWARA PRETREATMENT.dwg")
OUT = os.path.join(TPL_DIR, "wtt_elec_template.dwg")
TB_JSON = os.path.join(TPL_DIR, "wtt_elec_titleblock.json")
REF_SHEET = "06 OF 48"
# reference value -> role in the title block
ROLES = {"BHILWARA SPINNERS LTD": "name", "Effluent Water Treatment Plant": "industry", "SINGLE LINE DIAGRAM": "description",
         "27-03-2024": "date", "A4": "format", "06 OF 48": "sheet", "WTT-0447-ELE-1": "drawing_no", "Not For Scale": "scale",
         "DM": "drawn", "SM": "checked", "VH": "approved", "R0": "rev", "INDIA": "nationality", "WTT-0447": "project"}


def fix_border(doc):
    """the logo MText of BORDER has a 180-unit wrap box, which pushes the block extents (and every PDF export) out
    to x 555; shrink wrap boxes that stick out of the 420 x 297 frame"""
    blk = doc.Blocks.Item("BORDER")
    n = 0
    for i in range(blk.Count):
        e = blk.Item(i)
        if e.ObjectName != "AcDbMText":
            continue
        a, b = e.GetBoundingBox()
        if b[0] > 421:
            e.Width = max(1.0, 419.0 - a[0])
            n += 1
    return n


def fix_only():
    pythoncom.CoInitialize()
    app = win32com.client.Dispatch("BricscadApp.AcadApplication")
    doc = app.Documents.Open(OUT)
    print("mtext boxes fixed:", fix_border(doc))
    doc.Save()
    doc.Close(False)


def main():
    if "--fix" in sys.argv:
        return fix_only()
    pythoncom.CoInitialize()
    os.makedirs(TPL_DIR, exist_ok=True)
    tmp = OUT + ".src.dwg"
    shutil.copyfile(sys.argv[1] if len(sys.argv) > 1 else SRC, tmp)    # a local copy of the share DWG opens faster
    app = win32com.client.Dispatch("BricscadApp.AcadApplication")
    doc = app.Documents.Open(tmp)
    ms = doc.ModelSpace
    ents = [ms.Item(i) for i in range(ms.Count)]
    # the border of the reference sheet = the BORDER whose frame holds the REF_SHEET text
    borders = [e for e in ents if e.ObjectName == "AcDbBlockReference" and e.Name == "BORDER"]
    sheet_txt = next(e for e in ents if e.ObjectName == "AcDbText" and e.TextString.strip() == REF_SHEET)
    sx, sy = sheet_txt.InsertionPoint[0], sheet_txt.InsertionPoint[1]

    def holds(b):
        a, c = b.GetBoundingBox()
        return a[0] <= sx <= c[0] and a[1] <= sy <= c[1]

    ref = next(b for b in borders if holds(b))
    ox, oy = ref.InsertionPoint[0], ref.InsertionPoint[1]
    k = ref.XScaleFactor
    a, c = ref.GetBoundingBox()
    fx0, fy0, fx1, fy1 = ((a[0] - ox) / k, (a[1] - oy) / k, (c[0] - ox) / k, (c[1] - oy) / k)
    tb = dict(source=SRC, ref_sheet=REF_SHEET, frame=[round(v, 2) for v in (fx0, fy0, fx1, fy1)], fields={})
    for e in ents:
        if e.ObjectName != "AcDbText":
            continue
        s = e.TextString.strip()
        p = e.InsertionPoint
        if s in ROLES and fx0 * k + ox <= p[0] <= fx1 * k + ox and fy0 * k + oy <= p[1] <= fy1 * k + oy:
            try:
                ap = e.TextAlignmentPoint if e.Alignment else p
            except Exception:
                ap = p
            tb["fields"][ROLES[s]] = dict(x=round((ap[0] - ox) / k, 2), y=round((ap[1] - oy) / k, 2), h=round(e.Height / k, 2),
                                          align=int(e.Alignment), style=e.StyleName, ref=s)
    missing = [r for r in ROLES.values() if r not in tb["fields"]]
    print("title fields", sorted(tb["fields"]), "missing", missing)
    for e in ents:
        try:
            e.Delete()
        except Exception:
            pass
    # leave one BORDER at the origin so the template opens on a sheet; elec_sld deletes it
    doc.ModelSpace.InsertBlock(win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [0.0, 0.0, 0.0]), "BORDER", 1.0, 1.0, 1.0, 0.0)
    for _ in range(3):
        try:
            doc.PurgeAll()
        except Exception:
            pass
    fix_border(doc)
    doc.SetVariable("INSUNITS", 4)
    app.ZoomExtents()
    doc.SaveAs(OUT)
    doc.Close(False)
    os.remove(tmp)
    with open(TB_JSON, "w", encoding="utf-8") as f:
        json.dump(tb, f, indent=1)
    print("template", OUT, "frame", tb["frame"])


if __name__ == "__main__":
    main()
