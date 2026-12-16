"""Shared Solid Edge 2026 COM helpers (verified on this workstation, 2026-10-27).

Everything here was exercised against Solid Edge 226.00.06 through pywin32.
Units are metres and radians, as the Solid Edge API expects.

Key facts learned the hard way (keep them):
- Use win32com.client.gencache.EnsureDispatch("SolidEdge.Application") so that
  Models.AddFiniteExtrudedProtrusion accepts a plain Python list of profiles.
- Constants: igProfileClosed=1, igLineStart=0, igLineEnd=1, igRight=2,
  seModelingModeOrdered=2 (synchronous=1), views: igTopView=1 igRightView=2
  igLeftView=3 igFrontView=4 igBottomView=5 igBackView=6 iso=7
  igDimetricTopFrontRightView=17.
- RefPlanes.Item(3) is the front (XZ) plane; an extrusion from it grows along +Y.
- Library pipe parts carry an "LL" variable (length); frame tubes do not, so
  tubes of a given length are generated with make_tube().
- SubOccurrence objects expose .Name ("file.par:3") but not OccurrenceFileName.
- Opening a file from the share takes 0.3-7 s; keep Solid Edge hidden and
  DisplayAlerts off, and always Quit() in a finally block.
"""
import math
import os
import shutil
import time

import pythoncom
import win32com.client
from win32com.client import gencache

SHARE = r"\\10.15.5.57\Design share"
SE_DIR = r"C:\Program Files\Siemens\Solid Edge 2026"
TEMPLATES = {
    "part": os.path.join(SE_DIR, r"Template\ISO Metric\iso metric part.par"),
    "asm": os.path.join(SE_DIR, r"Template\ISO Metric\iso metric assembly.asm"),
    "dft_iso": os.path.join(SE_DIR, r"Template\ISO Metric\iso metric draft.dft"),
    "dft_wtt": os.path.join(SE_DIR, r"Template\WTT\TEMPLATE.dft"),
}

# Solid Edge constants (from constant.tlb / fwksupp.tlb / draft.tlb)
IG_PROFILE_CLOSED = 1
IG_LINE_START, IG_LINE_END = 0, 1
IG_LEFT, IG_RIGHT, IG_SYMMETRIC = 1, 2, 3
SE_MODE_ORDERED, SE_MODE_SYNC = 2, 1
VIEW = {"top": 1, "right": 2, "left": 3, "front": 4, "bottom": 5, "back": 6, "iso": 7, "dimetric": 17}

_app = None
_attached = False       # True when we joined a Solid Edge the user already had open
LIVE = os.environ.get("WTT_SE_HIDDEN", "") == ""   # default: work visibly in Solid Edge ("real time in ST8")


def connect(visible=None):
    """Return the Solid Edge application.

    Attaches to the Solid Edge session the user already has open (so parts appear in
    their window in real time); otherwise starts one.  Visible unless WTT_SE_HIDDEN=1.
    """
    global _app, _attached
    if _app is not None:
        # A cached proxy dies when the thread (COM apartment) that made it has ended, or when
        # Solid Edge was closed: "Object is not connected to server" (0x800401FD). Re-attach then.
        try:
            _app.Version
        except Exception:
            _app = None
    if _app is None:
        pythoncom.CoInitialize()
        try:
            _app = win32com.client.GetActiveObject("SolidEdge.Application")
            _attached = True
            try:
                _app = gencache.EnsureDispatch(_app)
            except Exception:
                pass
        except Exception:
            _app = gencache.EnsureDispatch("SolidEdge.Application")
            _attached = False
        _app.DisplayAlerts = False
        if visible is None:
            visible = LIVE
        if visible or _attached:
            _app.Visible = True
        else:
            _app.Visible = False
    return _app


def active_assembly():
    """The assembly document currently open in the user's Solid Edge window, or None."""
    app = connect()
    try:
        doc = app.ActiveDocument
        return doc if doc.Type == 3 else None
    except Exception:
        return None


def close_docs_under(folder, save=False):
    """Close documents open in the session whose file lives under folder (stale parts from earlier runs)."""
    app = connect()
    folder = os.path.abspath(folder).lower()
    closed = 0
    for i in range(app.Documents.Count, 0, -1):
        try:
            d = app.Documents.Item(i)
            fn = str(d.FullName)
            if fn and os.path.abspath(fn).lower().startswith(folder):
                d.Close(save)
                closed += 1
        except Exception:
            pass
    return closed


def fit_view():
    try:
        connect().ActiveWindow.View.Fit()
    except Exception:
        pass


def show_assembly(asm_path, folder=None):
    """Leave the user with only the finished assembly on screen: close the helper documents
    (generated parts, the draft) that live under `folder`, open the assembly if it is not open,
    make it the active window and fit the view. Never touches documents outside `folder`."""
    app = connect()
    target = os.path.abspath(asm_path).lower()
    folder = os.path.abspath(folder or os.path.dirname(asm_path)).lower()
    for i in range(app.Documents.Count, 0, -1):
        try:
            d = app.Documents.Item(i)
            fn = os.path.abspath(str(d.FullName)).lower()
            if fn != target and fn.startswith(folder):
                d.Close(False)
        except Exception:
            pass
    doc = find_open(asm_path)
    if doc is None:
        doc = app.Documents.Open(asm_path)
    try:
        doc.Activate()
    except Exception:
        pass
    try:
        app.Visible = True
        app.Activate()
    except Exception:
        pass
    fit_view()
    return doc


def quit_app(force=False):
    """Close Solid Edge only if we started it hidden; a live/attached session stays open for the user."""
    global _app, _attached
    if _app is None:
        return
    if force or (not _attached and not LIVE):
        try:
            _app.Quit()
        except Exception:
            pass
    _app = None
    _attached = False


def share_path(rel):
    return rel if (os.path.isabs(rel) or rel.startswith("\\\\")) else os.path.join(SHARE, rel)


def open_doc(path, readonly=True):
    app = connect()
    t = time.time()
    doc = app.Documents.Open(path)
    return doc, round(time.time() - t, 1)


def save_as_retry(doc, path, tries=3):
    """SaveAs with retries: Solid Edge occasionally refuses a save while it is still busy."""
    last = None
    for i in range(tries):
        try:
            doc.SaveAs(path)
            return path
        except Exception as ex:
            last = ex
            try:
                connect().DoIdle()
            except Exception:
                pass
            time.sleep(0.5 * (i + 1))
    raise RuntimeError(f"SaveAs failed for {path}: {last}")


def set_summary(doc, title=None, subject=None, author=None, comments=None):
    si = doc.Properties.Item("SummaryInformation")
    for k, v in (("Title", title), ("Subject", subject), ("Author", author), ("Comments", comments)):
        if v is not None:
            si.Item(k).Value = v


def set_custom(doc, **props):
    cp = doc.Properties.Item("Custom")
    for k, v in props.items():
        try:
            cp.Item(k).Value = v
        except Exception:
            cp.Add(k, v)


def get_custom(doc):
    out = {}
    try:
        cp = doc.Properties.Item("Custom")
        for i in range(1, cp.Count + 1):
            p = cp.Item(i)
            try:
                out[p.Name] = p.Value
            except Exception:
                pass
    except Exception:
        pass
    return out


def dyn(obj):
    """Late-bound view of an early-bound COM object (needed for byref-array methods like Body.GetRange)."""
    return win32com.client.dynamic.Dispatch(obj._oleobj_) if hasattr(obj, "_oleobj_") else obj


def part_range(doc):
    """(xmin, ymin, zmin, xmax, ymax, zmax) for a part, sheet-metal or assembly document."""
    if doc.Type in (1, 4):   # part / sheet metal
        body = dyn(doc.Models.Item(1).Body)
        mn, mx = body.GetRange()
        return (*mn, *mx)
    return tuple(doc.Range())


def long_axis(rng):
    ext = [rng[3] - rng[0], rng[4] - rng[1], rng[5] - rng[2]]
    return "XYZ"[ext.index(max(ext))], ext


_range_cache = {}


def find_open(path):
    """The already-open document for a file path, or None (never close a document the user has open)."""
    app = connect()
    target = os.path.abspath(path).lower()
    for i in range(1, app.Documents.Count + 1):
        try:
            d = app.Documents.Item(i)
            if str(d.FullName).lower() == target:
                return d
        except Exception:
            pass
    return None


def cached_range(path):
    if path not in _range_cache:
        already = find_open(path)
        if already is not None:
            _range_cache[path] = part_range(already)
        else:
            doc, _ = open_doc(path)
            try:
                _range_cache[path] = part_range(doc)
            finally:
                doc.Close(False)
    return _range_cache[path]


def add_occurrence(asm, path, x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0):
    """Place a part/sub-assembly at (x,y,z) metres with rotations in radians."""
    return asm.Occurrences.AddWithTransform(path, x, y, z, rx, ry, rz)


def rotate_occ(occ, axis, angle, about=(0, 0, 0)):
    ax = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[axis]
    occ.Rotate(about[0], about[1], about[2], about[0] + ax[0], about[1] + ax[1], about[2] + ax[2], angle)


def make_tube(out_path, w, h, t, length, moc="SS316", description="SQUARE TUBE"):
    """Generate a hollow rectangular tube part (axis +Y, origin at one end).

    w, h, t, length in metres.  Returns the saved path.  Cached by filename.
    """
    if os.path.exists(out_path):
        return out_path
    app = connect()
    part = app.Documents.Add("SolidEdge.PartDocument", TEMPLATES["part"])
    try:
        part.ModelingMode = SE_MODE_ORDERED

        def rect(prof, ww, hh, clockwise=False):
            lines, rels = prof.Lines2d, prof.Relations2d
            x, y = ww / 2, hh / 2
            pts = [(-x, -y), (x, -y), (x, y), (-x, y)]
            if clockwise:
                pts.reverse()
            ls = [lines.AddBy2Points(*pts[i], *pts[(i + 1) % 4]) for i in range(4)]
            for i in range(4):
                rels.AddKeypoint(ls[i], IG_LINE_END, ls[(i + 1) % 4], IG_LINE_START, True)

        hollow = bool(t) and t * 2 < min(w, h)

        def rrect(prof, ww, hh, r):
            """rounded rectangle, one closed loop (lines keypoints 0/1, arc keypoints 1/2 - probed 16-11-2026)"""
            L, A, R = prof.Lines2d, prof.Arcs2d, prof.Relations2d
            a, b = ww / 2, hh / 2
            seq = [L.AddBy2Points(-a + r, -b, a - r, -b), A.AddByCenterStartEnd(a - r, -b + r, a - r, -b, a, -b + r),
                   L.AddBy2Points(a, -b + r, a, b - r), A.AddByCenterStartEnd(a - r, b - r, a, b - r, a - r, b),
                   L.AddBy2Points(a - r, b, -a + r, b), A.AddByCenterStartEnd(-a + r, b - r, -a + r, b, -a, b - r),
                   L.AddBy2Points(-a, b - r, -a, -b + r), A.AddByCenterStartEnd(-a + r, -b + r, -a, -b + r, -a + r, -b)]
            for i in range(8):
                R.AddKeypoint(seq[i], IG_LINE_END if i % 2 == 0 else 2, seq[(i + 1) % 8], 1 if i % 2 == 0 else IG_LINE_START, True)

        # Solid Edge refuses the two-loop profile through COM, so: rounded outer section extruded (R = 2t, as the WTT library tubes),
        # then the bore (R = t) cut through all. NEVER leave a solid bar (CORRECTIONS_0774 #158: solid 50x50x3 tubes).
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(3))
        if hollow:
            rrect(prof, w, h, 2 * t)
        else:
            rect(prof, w, h)
        if prof.End(IG_PROFILE_CLOSED) != 0 or not _extrude(part, prof, length):
            raise RuntimeError("tube profile could not be extruded")
        shape = "SOLID"
        if hollow:
            m = part.Models.Item(1); v0 = m.Body.Volume
            for side in (1, 2):
                bp = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(3))
                rrect(bp, w - 2 * t, h - 2 * t, t)
                if bp.End(IG_PROFILE_CLOSED) != 0:
                    continue
                try:
                    m.ExtrudedCutouts.AddThroughAll(bp, 1, side)
                except Exception:
                    continue
                if m.Body.Volume < v0 * 0.9:
                    shape = "HOLLOW"
                    break
            if shape != "HOLLOW":
                raise RuntimeError("tube bore could not be cut - refusing to leave a solid bar")
        size = f"{int(round(w*1000))}X{int(round(h*1000))}X{int(round(t*1000))}MM"
        set_custom(part, description=description, SIZE=size, MOC=moc, LENGTH_MM=str(int(round(length * 1000))), SHAPE=shape)
        set_summary(part, title=f"{description} {size} L={int(round(length*1000))}")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


def _extrude(part, prof, length):
    """Finite extrusion of a validated profile; False if Solid Edge produced no body."""
    try:
        # igLeft grows the body along +Y from the front plane (igRight goes to -Y); placement code assumes +Y.
        part.Models.AddFiniteExtrudedProtrusion(1, [prof], IG_LEFT, length)
    except Exception:
        return False
    return part.Models.Count > 0


def make_cylinder(out_path, diameter, length, description="EQUIPMENT", moc="SS316", **props):
    """Generate a solid cylinder placeholder (axis +Y) for equipment without a library part."""
    if os.path.exists(out_path):
        return out_path
    moc = props.pop("MOC", moc)
    app = connect()
    part = app.Documents.Add("SolidEdge.PartDocument", TEMPLATES["part"])
    try:
        part.ModelingMode = SE_MODE_ORDERED
        prof = part.ProfileSets.Add().Profiles.Add(part.RefPlanes.Item(3))
        prof.Circles2d.AddByCenterRadius(0, 0, diameter / 2)
        if prof.End(IG_PROFILE_CLOSED) != 0 or not _extrude(part, prof, length):
            raise RuntimeError("cylinder profile could not be extruded")
        set_custom(part, description=description, MOC=moc, **{k: str(v) for k, v in props.items()})
        set_summary(part, title=description)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        save_as_retry(part, out_path)
    finally:
        part.Close(False)
    return out_path


def _spool_manifest(out_path):
    return os.path.join(os.path.dirname(out_path), "spools_verified.json")


def _spool_extents(doc):
    body = doc.Models.Item(1).Body
    mn, mx = dyn(body).GetRange()
    return sorted(mx[k] - mn[k] for k in range(3))


def spool_length_ok(doc, length, tol=0.002):
    """True when the part body really is `length` long (the LL variable sometimes fails to apply and the part keeps the
    library default length - seen 05-11-2026: a 'L0520' spool that was 250 mm, leaving a gap at the pump suction)."""
    e = _spool_extents(doc)
    if length >= 1.1 * e[1]:
        return abs(e[2] - length) <= tol
    if length <= 0.9 * e[1]:
        return abs(e[0] - length) <= tol
    return any(abs(x - length) <= tol for x in e)


def verify_spool(out_path, length):
    """Open an existing spool part, check its real length; delete it when wrong. Returns True when it is good."""
    import json
    man = _spool_manifest(out_path)
    try:
        data = json.load(open(man, encoding="utf-8"))
    except Exception:
        data = {}
    key = os.path.basename(out_path).lower()
    if abs(float(data.get(key, -1)) - length) < 1e-6:
        return True
    doc, _ = open_doc(out_path)
    try:
        ok = spool_length_ok(doc, length)
    finally:
        doc.Close(False)
    if ok:
        data[key] = length
        json.dump(data, open(man, "w", encoding="utf-8"))
        return True
    try:
        os.remove(out_path)
    except Exception:
        pass
    return False


def make_pipe(library_pipe, out_path, length):
    """Copy a library pipe part and set its LL (length) variable, then VERIFY the body length (never trust an unverified
    cached file; a wrong one is deleted and remade). Axis +X."""
    import json
    if os.path.exists(out_path) and verify_spool(out_path, length):
        return out_path
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    last = None
    for attempt in range(3):
        shutil.copyfile(library_pipe, out_path)
        doc, _ = open_doc(out_path, readonly=False)
        try:
            doc.Variables.Item("LL").Value = length
            try:
                doc.Models.Item(1).Recompute()
            except Exception:
                pass
            set_custom(doc, LENGTH_MM=str(int(round(length * 1000))))
            _hide_doc_refs(doc)                     # while the spool is open anyway (the post-build pass cost 5 s a file)
            doc.Save()
            ok = spool_length_ok(doc, length)
            ext = _spool_extents(doc)
        finally:
            doc.Close(False)
        if ok:
            man = _spool_manifest(out_path)
            try:
                data = json.load(open(man, encoding="utf-8"))
            except Exception:
                data = {}
            data[os.path.basename(out_path).lower()] = length
            json.dump(data, open(man, "w", encoding="utf-8"))
            _refs_manifest_add(out_path)
            return out_path
        last = f"{os.path.basename(out_path)}: body extents {[round(x, 3) for x in ext]} for L {length:.3f} (attempt {attempt + 1})"
        print("SPOOL LENGTH NOT APPLIED", last)
        try:
            os.remove(out_path)
        except Exception:
            pass
    raise RuntimeError("spool length could not be applied: " + str(last))


def _hide_doc_refs(doc, is_asm=False):
    """Turn off the base coordinate system / reference planes / axes of an OPEN document (and, for an assembly, the
    occurrence display flags that would show its parts' CS). Returns True when something was changed."""
    changed = False
    if is_asm:                                      # library sub-assembly copy: its OWN occurrence display flags show their part CS
        def _off(occs, depth):
            ch = False
            for i in range(1, occs.Count + 1):
                o = occs.Item(i)
                for prop in ("DisplayCoordinateSystems", "DisplayReferencePlanes", "DisplayReferenceAxes", "DisplayConstructions", "DisplaySketches"):
                    try:
                        if getattr(o, prop):
                            setattr(o, prop, False)
                            ch = True
                    except Exception:
                        pass
                try:
                    if o.Subassembly and depth < 3:
                        ch = _off(o.SubOccurrences, depth + 1) or ch
                except Exception:
                    pass
            return ch
        try:
            changed = _off(doc.Occurrences, 0) or changed
        except Exception:
            pass
    for coll in ("CoordinateSystems", "RefPlanes", "AsmRefPlanes", "RefAxes"):
        try:
            c_ = getattr(doc, coll)
            for i in range(1, c_.Count + 1):
                it = c_.Item(i)
                try:
                    if it.Visible:
                        it.Visible = False
                        changed = True
                except Exception:
                    pass
        except Exception:
            pass
    return changed


def _refs_manifest_add(path):
    """Record `path` (already saved with its refs hidden) in its folder's refs_hidden.json so hide_part_refs skips it."""
    import json
    man = os.path.join(os.path.dirname(path), "refs_hidden.json")
    try:
        data = json.load(open(man, encoding="utf-8"))
    except Exception:
        data = {}
    try:
        data[os.path.basename(path).lower()] = int(os.path.getmtime(path))
        json.dump(data, open(man, "w", encoding="utf-8"))
    except Exception:
        pass


def hide_part_refs(paths, manifest=None, log=print):
    """Hide the base coordinate system / reference planes INSIDE part and assembly files (user 05-11-2026: nothing but sketches
    shown). Files already done are recorded in `manifest` (json) and skipped - open + save is ~5 s a file with a big assembly
    in the session (1540 files took 2 h 20 min on 05-11-2026), so spools are done in make_pipe and this pass only picks up
    the rest. Returns the number of files changed."""
    import json
    import time
    done = {}
    if manifest and os.path.exists(manifest):
        try:
            done = json.load(open(manifest, encoding="utf-8"))
        except Exception:
            done = {}
    todo = []
    for f in paths:
        try:
            stamp = int(os.path.getmtime(f))
        except OSError:
            continue
        if done.get(os.path.basename(f).lower()) != stamp:
            todo.append(f)
    if not todo:
        return 0
    app = connect()
    t0 = time.time()
    log(f"hide refs in {len(todo)} part file(s) (~{5 * len(todo) // 60} min)")
    n = 0
    for k, f in enumerate(todo, 1):
        key = os.path.basename(f).lower()
        try:
            doc = app.Documents.Open(f)
        except Exception:
            continue
        try:
            if _hide_doc_refs(doc, f.lower().endswith(".asm")):
                doc.Save()
                n += 1
        finally:
            doc.Close(False)
        try:
            done[key] = int(os.path.getmtime(f))
        except OSError:
            pass
        if manifest:
            try:
                json.dump(done, open(manifest, "w", encoding="utf-8"))      # per file: a killed run keeps its progress
            except Exception:
                pass
        if k % 100 == 0:
            log(f"  hide refs {k}/{len(todo)} ({time.time() - t0:.0f} s)")
    return n


def export_step(doc, step_path):
    doc.SaveCopyAs(step_path)
    return step_path


BOM_COLUMNS = [("ITEM", "%{Item Number|G}", 0.011), ("QTY", "%{Quantity|G}", 0.011),
               ("DESCRIPTION", "%{Title|G}", 0.046), ("FILE NAME", "%{File Name (no extension)|G}", 0.046)]
BOM_ROW_H, BOM_HDR_H, BOM_GAP = 0.0045, 0.006, 0.006     # metres on the sheet (3.175 mm text of the template)


def add_bom_sheet(dft, view, sheet1, name="BOM", max_pages_across=3):
    """Second sheet 'BOM': the complete parts list of the assembly, paged side by side so that the
    whole BOM is on one page (ITEM | QTY | DESCRIPTION | FILE NAME); overflow goes to extra sheets.
    Returns (sheet, pages, extra_sheets)."""
    sw, sh = sheet1.SheetSetup.SheetWidth, sheet1.SheetSetup.SheetHeight
    bom = dft.Sheets.AddSheet(name, 0)                    # 0 = working section (a drawing sheet tab)
    try:
        bom.Background = sheet1.Background                 # same WTT A3 border and title block
    except Exception:
        pass
    bom.Activate()
    pl = dft.PartsLists.Add(view, "ISO", False, True)      # parts list without balloons
    cols = pl.Columns
    while cols.Count > len(BOM_COLUMNS):
        cols.Item(cols.Count).Delete()
    for i, (header, prop, width) in enumerate(BOM_COLUMNS, 1):
        c = cols.Item(i)
        c.Header, c.PropertyText, c.Width, c.Show = header, prop, width, True
        c.DataFitToWidth = c.HeaderRowFitToWidth = True
    pl.DataFixedRowHeight = BOM_ROW_H
    pl.HeaderFixedRowHeight = BOM_HDR_H
    x0, top, bottom = 0.015, sh - 0.015, 0.05              # keep clear of the title block
    # every page (first and additional) limited to the sheet: setting a height switches the
    # table to "fit by height" paging; pages are laid side by side with PageGap
    pl.MaximumHeightFirstPage = top - bottom
    pl.MaximumHeightAdditionalPages = top - bottom
    width = sum(BOM_COLUMNS[i][2] for i in range(len(BOM_COLUMNS)))
    # a page starts on the current sheet while its origin x is inside the sheet: size the gap so
    # that page (max_pages_across + 1) starts beyond the edge and goes to a continuation sheet
    pl.PageGap = max(BOM_GAP, (sw - x0) / max_pages_across - width + 0.001)
    # a page is sent to a continuation sheet only at the moment it is created, and only if the
    # flag is already on: set it before the first update (pages are never relocated later)
    try:
        pl.CreateNewSheetsForTable = True
        pl.AdditionalSheetsBackgroundName = sheet1.Background.Name
    except Exception:
        pass
    pl.SetOrigin(x0, top)
    pl.Update()
    pages = pl.Pages.Count
    try:
        dft.Application.DoIdle()
    except Exception:
        pass
    extra = 0
    for i in range(1, dft.Sheets.Count + 1):
        s = dft.Sheets.Item(i)
        if s.SectionType == 0 and s.Name not in (sheet1.Name, name):
            extra += 1
            try:
                dft.Sheets.Rename(s.Name, f"{name}-{extra + 1}")
            except Exception:
                pass
    return bom, pages, extra


def add_bom_tables(dft, sheet1, rows, name="BOM", cols_per_sheet=3):
    """BOM sheet(s) built from generic draft tables (deterministic layout, unlike the parts list whose
    overflow pages Solid Edge puts one per sheet).  ``rows`` = [(qty, description, file_name), ...];
    item numbers are assigned here.  Three table columns per A3 sheet, ~50 rows each, so a skid of
    up to ~150 distinct parts is one page; more rows continue on 'BOM-2', 'BOM-3', ...
    Returns (first_sheet, n_tables, n_extra_sheets)."""
    sw, sh = sheet1.SheetSetup.SheetWidth, sheet1.SheetSetup.SheetHeight
    x0, top, bottom = 0.015, sh - 0.015, 0.05
    per_table = max(10, int((top - bottom - BOM_HDR_H) / BOM_ROW_H))
    width = sum(c[2] for c in BOM_COLUMNS)
    stride = (sw - 2 * x0) / cols_per_sheet
    chunks = [rows[i:i + per_table] for i in range(0, len(rows), per_table)] or [[]]
    sheets = []
    first = None
    for k, chunk in enumerate(chunks):
        si, ci = divmod(k, cols_per_sheet)
        if si >= len(sheets):
            s = dft.Sheets.AddSheet(name if si == 0 else f"{name}-{si + 1}", 0)
            try:
                s.Background = sheet1.Background
            except Exception:
                pass
            sheets.append(s)
            first = first or s
        s = sheets[si]
        s.Activate()
        t = dft.Tables.Add()
        cols = t.Columns
        while cols.Count < len(BOM_COLUMNS):
            cols.Add(cols.Count, True)
        for i, (header, _prop, w) in enumerate(BOM_COLUMNS, 1):
            c = cols.Item(i)
            c.Header, c.Width = header, w
            c.DataFitToWidth = c.HeaderRowFitToWidth = True
        while t.Rows.Count < len(chunk):
            t.Rows.Add(t.Rows.Count, True)
        base = k * per_table
        for r, (qty, desc, fname) in enumerate(chunk, 1):
            for c, v in enumerate((base + r, qty, desc or "", fname), 1):
                t.Cell(r, c).value = str(v)
        t.DataFixedRowHeight = BOM_ROW_H
        t.HeaderFixedRowHeight = BOM_HDR_H
        t.SetOrigin(x0 + ci * stride, top)
        t.Update()
    return first, len(chunks), max(0, len(sheets) - 1)


def merge_pdfs(parts, out_path):
    """Join single-sheet PDF exports into one file (PyMuPDF); returns the output path or None."""
    try:
        import fitz
    except ImportError:
        return None
    doc = fitz.open()
    for p in parts:
        if p and os.path.exists(p):
            with fitz.open(p) as src:
                doc.insert_pdf(src)
    doc.save(out_path)
    doc.close()
    for p in parts:
        try:
            os.remove(p)
        except OSError:
            pass
    return out_path


def make_draft(asm_path, dft_path, pdf_path=None, views=("top", "front", "right", "iso"), scale=None,
               dwg_no="", description="", parts_list=True, template=None, bom_sheet=True, bom_rows=None):
    """Create a drawing of an assembly on the WTT A3 template: sheet 1 with up to 4 views, and
    (bom_sheet) a second sheet 'BOM' carrying the complete BOM on one page - from ``bom_rows``
    [(qty, description, file), ...] as generic tables (preferred), else a Solid Edge parts list.
    The PDF gets all sheets.  Returns dict(dft=..., pdf=..., bom_pages=n, bom_extra_sheets=n)."""
    app = connect()
    template = template or (TEMPLATES["dft_wtt"] if os.path.exists(TEMPLATES["dft_wtt"]) else TEMPLATES["dft_iso"])
    dft = app.Documents.Add("SolidEdge.DraftDocument", template)
    info = dict(dft=dft_path, pdf=None, bom_pages=0, bom_extra_sheets=0)
    try:
        ml = dft.ModelLinks.Add(asm_path)
        sheet = dft.ActiveSheet
        sw = sheet.SheetSetup.SheetWidth if hasattr(sheet, "SheetSetup") else 0.42
        sh = sheet.SheetSetup.SheetHeight if hasattr(sheet, "SheetSetup") else 0.297
        if scale is None:
            rng = cached_range(asm_path)
            ext = max(rng[3] - rng[0], rng[4] - rng[1], rng[5] - rng[2], 0.5)
            scale = max(0.005, min(0.5, (sw * 0.33) / ext))
            scale = [s for s in (0.5, 0.2, 0.1, 0.05, 0.04, 0.025, 0.02, 0.01, 0.005, 0.004, 0.002) if s <= scale][0]
        slots = [(sw * 0.26, sh * 0.70), (sw * 0.26, sh * 0.32), (sw * 0.66, sh * 0.32), (sw * 0.66, sh * 0.72)]
        # late-bound: with the Part type library cached, gen_py maps Sheet.DrawingViews to the Part
        # library's SketchDrawingViews (no AddPartView); the dynamic wrapper resolves by name
        import win32com.client.dynamic
        dvs = win32com.client.dynamic.Dispatch(getattr(sheet.DrawingViews, "_oleobj_", sheet.DrawingViews))
        first = None
        made = []
        for (name, (x, y)) in zip(views, slots):
            dv = dvs.AddPartView(ml, VIEW[name], scale, x, y, 3)
            made.append(dv)
            first = first or dv
        # in a live session the views are drawn lazily: force them before exporting
        for dv in made:
            try:
                dv.Update()
            except Exception:
                pass
        try:
            app.DoIdle()
        except Exception:
            pass
        if parts_list and first is not None and not bom_sheet:
            try:
                # parts list without auto-balloons: with 100+ fittings the leader lines hide the views
                dft.PartsLists.Add(first, "", False, True)
            except Exception:
                pass
        try:
            bg = sheet.Background
            for i in range(1, bg.TextBoxes.Count + 1):
                tb = bg.TextBoxes.Item(i)
                if tb.Text.startswith("DWG NO") and dwg_no:
                    tb.Text = f"DWG NO: {dwg_no}"
                elif tb.Text.startswith("DESCRIPTION") and description:
                    tb.Text = f"DESCRIPTION: {description}"
        except Exception:
            pass
        bom = None
        if bom_sheet and bom_rows:
            try:
                bom, info["bom_pages"], info["bom_extra_sheets"] = add_bom_tables(dft, sheet, bom_rows)
            except Exception as ex:
                info["bom_error"] = str(ex)[:200]
        elif bom_sheet and first is not None:
            try:
                bom, info["bom_pages"], info["bom_extra_sheets"] = add_bom_sheet(dft, first, sheet)
            except Exception as ex:
                info["bom_error"] = str(ex)[:200]
        set_summary(dft, title=description, subject=dwg_no)
        try:
            sheet.Activate()                                 # open on the GA sheet, not the BOM
        except Exception:
            pass
        dft.SaveAs(dft_path)
        if pdf_path:
            # SaveAs PDF writes the active sheet only: export each sheet and join them
            parts = []
            for i in range(1, dft.Sheets.Count + 1):
                s = dft.Sheets.Item(i)
                if s.SectionType != 0:
                    continue                                 # template's spare formats, backgrounds, 2D model
                if s.Name != sheet.Name and bom is None:
                    continue
                s.Activate()
                p = os.path.splitext(pdf_path)[0] + f"_{i}.pdf"
                dft.SaveAs(p)
                parts.append(p)
            sheet.Activate()
            if len(parts) > 1 and merge_pdfs(parts, pdf_path):
                info["pdf"] = pdf_path
            elif parts:
                try:
                    if os.path.exists(pdf_path):
                        os.remove(pdf_path)
                    os.replace(parts[0], pdf_path)
                except OSError:
                    pass
                info["pdf"] = pdf_path
    finally:
        dft.Close(False)
    return info


def walk_occurrences(asm, max_items=5000):
    """Yield (depth, name, is_subassembly, filename_or_None) for every occurrence."""
    count = [0]

    def rec(occs, depth):
        for i in range(1, occs.Count + 1):
            o = occs.Item(i)
            try:
                name = o.Name
            except Exception:
                name = "?"
            sub = False
            try:
                sub = bool(o.Subassembly)
            except Exception:
                pass
            fn = None
            try:
                fn = o.OccurrenceFileName
            except Exception:
                pass
            yield depth, name, sub, fn
            count[0] += 1
            if count[0] >= max_items:
                return
            if sub:
                try:
                    so = o.SubOccurrences
                except Exception:
                    so = None
                if so is not None:
                    yield from rec(so, depth + 1)
    yield from rec(asm.Occurrences, 0)
