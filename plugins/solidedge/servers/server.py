"""
Solid Edge MCP server (local, stdio).

Drives Siemens Solid Edge on Windows through its COM API (pywin32) and exposes
it as MCP tools for Claude Desktop.

Units: the Solid Edge API works in SI units internally. Every tool here takes
lengths in MILLIMETRES and angles in DEGREES, and converts them for you.

Never print to stdout: stdout carries the MCP protocol. Log to stderr.
"""

from __future__ import annotations

import io
import logging
import math
import os
import sys
import traceback
import contextlib
import functools
from typing import Any

import pythoncom
import win32com.client
from mcp.server.fastmcp import FastMCP

logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                    format="[solidedge-mcp] %(levelname)s %(message)s")
log = logging.getLogger("solidedge-mcp")

mcp = FastMCP("solidedge")

MM = 0.001                 # mm -> m
DEG = math.pi / 180.0      # deg -> rad

# Solid Edge constants (DocumentTypeConstants / FeaturePropertyConstants)
DOC_TYPES = {
    1: "Part", 2: "Draft", 3: "Assembly", 4: "SheetMetal",
    5: "UnknownDocument", 6: "Weldment", 7: "WeldmentAssembly",
    8: "SyncPart", 9: "SyncSheetMetal", 10: "SyncAssembly",
}
PROGIDS = {
    "part": "SolidEdge.PartDocument",
    "sheetmetal": "SolidEdge.SheetMetalDocument",
    "assembly": "SolidEdge.AssemblyDocument",
    "draft": "SolidEdge.DraftDocument",
}
IG_LEFT, IG_RIGHT, IG_SYMMETRIC = 1, 2, 3
IG_PROFILE_CLOSED = 0
PLANES = {"top": 1, "xy": 1, "right": 2, "yz": 2, "front": 3, "xz": 3}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _app(start_if_needed: bool = True):
    """Return the running Solid Edge Application, starting it if allowed."""
    pythoncom.CoInitialize()
    try:
        return win32com.client.GetActiveObject("SolidEdge.Application")
    except pythoncom.com_error:
        if not start_if_needed:
            raise RuntimeError("Solid Edge is not running.")
        log.info("Starting Solid Edge...")
        app = win32com.client.Dispatch("SolidEdge.Application")
        app.Visible = True
        return app


def _doc(app=None):
    app = app or _app()
    if app.Documents.Count == 0:
        raise RuntimeError("No document is open in Solid Edge.")
    return app.ActiveDocument


def _doc_type(doc) -> str:
    try:
        return DOC_TYPES.get(int(doc.Type), f"Type {doc.Type}")
    except Exception:
        return "Unknown"


def _require_part(doc):
    t = _doc_type(doc)
    if t not in ("Part", "SheetMetal", "SyncPart", "SyncSheetMetal"):
        raise RuntimeError(f"The active document is a {t}, not a part.")
    return doc


def _ref_plane(doc, plane: str):
    key = plane.strip().lower()
    if key not in PLANES:
        raise ValueError("plane must be one of: top/xy, right/yz, front/xz")
    return doc.RefPlanes.Item(PLANES[key])


def _new_profile(doc, plane: str):
    ps = doc.ProfileSets.Add()
    return ps.Profiles.Add(_ref_plane(doc, plane))


def _add_rect(profile, x: float, y: float, w: float, h: float):
    """Closed rectangle with corner at (x,y) mm, connected end-to-end."""
    x0, y0, x1, y1 = x * MM, y * MM, (x + w) * MM, (y + h) * MM
    lines = profile.Lines2d
    l1 = lines.AddBy2Points(x0, y0, x1, y0)
    l2 = lines.AddBy2Points(x1, y0, x1, y1)
    l3 = lines.AddBy2Points(x1, y1, x0, y1)
    l4 = lines.AddBy2Points(x0, y1, x0, y0)
    rel = profile.Relations2d
    # keypoint 1 = end of a line, 0 = start
    for a, b in ((l1, l2), (l2, l3), (l3, l4), (l4, l1)):
        rel.AddKeypoint(a, 1, b, 0)


def _close(profile):
    status = profile.End(IG_PROFILE_CLOSED)
    if status != 0:
        raise RuntimeError(f"Profile is not valid/closed (status {status}).")


def _side(direction: str) -> int:
    d = direction.lower()
    return {"normal": IG_RIGHT, "reverse": IG_LEFT,
            "symmetric": IG_SYMMETRIC}.get(d, IG_RIGHT)


def _safe(fn):
    """Turn COM/Python errors into readable tool errors."""
    def wrapper(*a, **kw):
        pythoncom.CoInitialize()
        try:
            return fn(*a, **kw)
        except pythoncom.com_error as e:
            msg = e.excepinfo[2] if e.excepinfo and e.excepinfo[2] else str(e)
            raise RuntimeError(f"Solid Edge COM error: {msg}") from None
    return functools.wraps(fn)(wrapper)


# --------------------------------------------------------------------------- #
# application & documents
# --------------------------------------------------------------------------- #
@mcp.tool()
@_safe
def get_status() -> dict:
    """Check whether Solid Edge is running and list open documents."""
    try:
        app = _app(start_if_needed=False)
    except Exception:
        return {"running": False}
    docs = []
    for i in range(1, app.Documents.Count + 1):
        d = app.Documents.Item(i)
        docs.append({"name": d.Name, "path": d.FullName, "type": _doc_type(d)})
    active = app.ActiveDocument.Name if app.Documents.Count else None
    return {"running": True, "version": str(app.Version),
            "active_document": active, "documents": docs}


@mcp.tool()
@_safe
def start_solid_edge(visible: bool = True) -> str:
    """Start Solid Edge (or attach to the running instance)."""
    app = _app()
    app.Visible = visible
    return f"Solid Edge {app.Version} is ready."


@mcp.tool()
@_safe
def new_document(kind: str = "part") -> dict:
    """Create a new document. kind: part | sheetmetal | assembly | draft."""
    k = kind.lower().replace(" ", "")
    if k not in PROGIDS:
        raise ValueError(f"kind must be one of {list(PROGIDS)}")
    doc = _app().Documents.Add(PROGIDS[k])
    return {"name": doc.Name, "type": _doc_type(doc)}


@mcp.tool()
@_safe
def open_document(path: str) -> dict:
    """Open a Solid Edge file (.par, .psm, .asm, .dft) or importable file (.stp, .igs...)."""
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    doc = _app().Documents.Open(path)
    return {"name": doc.Name, "path": doc.FullName, "type": _doc_type(doc)}


@mcp.tool()
@_safe
def activate_document(name: str) -> str:
    """Make an already-open document active, by its name (e.g. 'Part1.par')."""
    app = _app()
    for i in range(1, app.Documents.Count + 1):
        d = app.Documents.Item(i)
        if d.Name.lower() == name.lower():
            d.Activate()
            return f"Activated {d.Name}"
    raise RuntimeError(f"No open document named {name}")


@mcp.tool()
@_safe
def save_document(path: str | None = None) -> str:
    """Save the active document. Give a path to Save As (needed for new, unsaved files)."""
    doc = _doc()
    if path:
        doc.SaveAs(path)
        return f"Saved as {path}"
    doc.Save()
    return f"Saved {doc.FullName}"


@mcp.tool()
@_safe
def export_document(path: str) -> str:
    """Export the active document; format comes from the extension:
    .stp/.step, .igs/.iges, .x_t, .stl, .jt, .pdf, .dxf/.dwg (draft) etc."""
    _doc().SaveAs(path)
    return f"Exported to {path}"


@mcp.tool()
@_safe
def close_document(save: bool = False) -> str:
    """Close the active document, optionally saving it first."""
    doc = _doc()
    name = doc.Name
    doc.Close(save)
    return f"Closed {name}"


# --------------------------------------------------------------------------- #
# part modelling
# --------------------------------------------------------------------------- #
@mcp.tool()
@_safe
def create_box(length: float, width: float, height: float,
               plane: str = "top", x: float = 0.0, y: float = 0.0,
               direction: str = "normal") -> str:
    """Extrude a rectangular block (mm) in the active part. The first feature
    is a base protrusion; later ones are added on top of the existing body."""
    doc = _require_part(_doc())
    prof = _new_profile(doc, plane)
    _add_rect(prof, x, y, length, width)
    _close(prof)
    _protrude(doc, prof, height, direction)
    return f"Box {length}x{width}x{height} mm created."


@mcp.tool()
@_safe
def create_cylinder(radius: float, height: float, plane: str = "top",
                    cx: float = 0.0, cy: float = 0.0,
                    direction: str = "normal") -> str:
    """Extrude a cylinder (mm) centred at (cx, cy) on the given plane."""
    doc = _require_part(_doc())
    prof = _new_profile(doc, plane)
    prof.Circles2d.AddByCenterRadius(cx * MM, cy * MM, radius * MM)
    _close(prof)
    _protrude(doc, prof, height, direction)
    return f"Cylinder r={radius} h={height} mm created."


def _protrude(doc, prof, height, direction):
    models = doc.Models
    if models.Count == 0:
        models.AddFiniteExtrudedProtrusion(1, (prof,), _side(direction),
                                           height * MM)
    else:
        models.Item(1).ExtrudedProtrusions.AddFinite(
            prof, IG_RIGHT, _side(direction), height * MM)


@mcp.tool()
@_safe
def cut_hole(radius: float, cx: float, cy: float, plane: str = "top",
             depth: float | None = None, direction: str = "normal") -> str:
    """Cut a round hole (mm) from the body. depth=None cuts through all."""
    doc = _require_part(_doc())
    prof = _new_profile(doc, plane)
    prof.Circles2d.AddByCenterRadius(cx * MM, cy * MM, radius * MM)
    _close(prof)
    _cut(doc, prof, depth, direction)
    return "Hole cut."


@mcp.tool()
@_safe
def cut_rectangle(length: float, width: float, x: float, y: float,
                  plane: str = "top", depth: float | None = None,
                  direction: str = "normal") -> str:
    """Cut a rectangular pocket/slot (mm). depth=None cuts through all."""
    doc = _require_part(_doc())
    prof = _new_profile(doc, plane)
    _add_rect(prof, x, y, length, width)
    _close(prof)
    _cut(doc, prof, depth, direction)
    return "Rectangular cut made."


def _cut(doc, prof, depth, direction):
    if doc.Models.Count == 0:
        raise RuntimeError("Nothing to cut: create a base feature first.")
    cuts = doc.Models.Item(1).ExtrudedCutouts
    if depth is None:
        cuts.AddThroughAll(prof, IG_LEFT, _side(direction))
    else:
        cuts.AddFinite(prof, IG_LEFT, _side(direction), depth * MM)


@mcp.tool()
@_safe
def list_features() -> list[dict]:
    """List the features in the active part's feature tree."""
    doc = _require_part(_doc())
    out = []
    if doc.Models.Count == 0:
        return out
    feats = doc.Models.Item(1).Features
    for i in range(1, feats.Count + 1):
        f = feats.Item(i)
        info = {"index": i, "name": getattr(f, "Name", "?")}
        try:
            info["suppressed"] = bool(f.Suppress)
        except Exception:
            pass
        out.append(info)
    return out


@mcp.tool()
@_safe
def set_feature_suppressed(name: str, suppressed: bool = True) -> str:
    """Suppress or unsuppress a feature by name."""
    doc = _require_part(_doc())
    feats = doc.Models.Item(1).Features
    for i in range(1, feats.Count + 1):
        f = feats.Item(i)
        if f.Name.lower() == name.lower():
            f.Suppress = suppressed
            return f"{f.Name} {'suppressed' if suppressed else 'unsuppressed'}."
    raise RuntimeError(f"No feature named {name}")


@mcp.tool()
@_safe
def get_physical_properties(density_kg_m3: float = 7850.0) -> dict:
    """Mass, volume, surface area and centre of gravity of the active part.
    density in kg/m^3 (default steel 7850)."""
    doc = _require_part(_doc())
    if doc.Models.Count == 0:
        raise RuntimeError("Part has no body.")
    r = doc.Models.Item(1).ComputePhysicalPropertiesWithSpecifiedDensity(
        density_kg_m3, 0.99)
    volume, area, mass, cog = r[0], r[1], r[2], r[3]
    return {
        "volume_mm3": volume * 1e9,
        "surface_area_mm2": area * 1e6,
        "mass_kg": mass,
        "center_of_gravity_mm": [c * 1000 for c in cog],
        "density_kg_m3": density_kg_m3,
    }


@mcp.tool()
@_safe
def get_range_box() -> dict:
    """Bounding box (mm) of the active part body."""
    doc = _require_part(_doc())
    body = doc.Models.Item(1).Body
    lo, hi = body.GetRange()
    lo = [v * 1000 for v in lo]
    hi = [v * 1000 for v in hi]
    return {"min_mm": lo, "max_mm": hi,
            "size_mm": [h - l for h, l in zip(hi, lo)]}


# --------------------------------------------------------------------------- #
# variables & properties
# --------------------------------------------------------------------------- #
@mcp.tool()
@_safe
def list_variables() -> list[dict]:
    """List dimensions and user variables of the active document (values in SI)."""
    doc = _doc()
    out = []
    lst = doc.Variables.Query("*", 0, 0, False)  # all names, all types
    for i in range(1, lst.Count + 1):
        v = lst.Item(i)
        try:
            out.append({"name": v.DisplayName, "value": v.Value,
                        "formula": getattr(v, "Formula", "")})
        except Exception:
            continue
    return out


@mcp.tool()
@_safe
def set_variable(name: str, value_or_formula: str) -> str:
    """Set a variable/dimension by name. Use a formula string with units,
    e.g. '50 mm' or 'Width*2', or a plain number (SI units)."""
    doc = _doc()
    doc.Variables.Edit(name, value_or_formula)
    try:
        doc.Models.Item(1).Recompute()
    except Exception:
        pass
    return f"{name} = {value_or_formula}"


@mcp.tool()
@_safe
def add_variable(name: str, formula: str) -> str:
    """Create a user variable, e.g. add_variable('Width', '40 mm')."""
    _doc().Variables.Add(name, formula)
    return f"Variable {name} added."


@mcp.tool()
@_safe
def get_properties() -> dict:
    """Read the file properties (summary, project, custom) of the active document."""
    doc = _doc()
    out: dict[str, Any] = {}
    psets = doc.Properties
    for i in range(1, psets.Count + 1):
        ps = psets.Item(i)
        vals = {}
        for j in range(1, ps.Count + 1):
            p = ps.Item(j)
            try:
                vals[p.Name] = str(p.Value)
            except Exception:
                pass
        out[ps.Name] = vals
    return out


@mcp.tool()
@_safe
def set_custom_property(name: str, value: str) -> str:
    """Create or update a custom file property (saved with the document on next save)."""
    custom = _doc().Properties.Item("Custom")
    for j in range(1, custom.Count + 1):
        if custom.Item(j).Name == name:
            custom.Item(j).Value = value
            break
    else:
        custom.Add(name, value)
    _doc().Properties.Save()
    return f"{name} = {value}"


# --------------------------------------------------------------------------- #
# assemblies
# --------------------------------------------------------------------------- #
@mcp.tool()
@_safe
def list_occurrences() -> list[dict]:
    """List the components in the active assembly."""
    doc = _doc()
    occs = doc.Occurrences
    return [{"name": occs.Item(i).Name,
             "file": occs.Item(i).OccurrenceFileName}
            for i in range(1, occs.Count + 1)]


@mcp.tool()
@_safe
def add_component(path: str) -> str:
    """Place a part/sub-assembly file into the active assembly."""
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    occ = _doc().Occurrences.AddByFilename(path)
    return f"Added {occ.Name}"


# --------------------------------------------------------------------------- #
# drafts (2D drawings)
# --------------------------------------------------------------------------- #
_CONST_CACHE: Any = None

# Best-guess fallbacks; real values are read from the installed type library.
_FALLBACK = {"igFrontView": 5, "igTopFrontRightView": 11,
             "igFoldUp": 1, "igFoldDown": 2, "igFoldRight": 3, "igFoldLeft": 4,
             "sePartDesignedView": 0}


def _se_constants():
    """Load the 'Solid Edge Constants' type library so enum values are exact."""
    global _CONST_CACHE
    if _CONST_CACHE is not None:
        return _CONST_CACHE
    import winreg
    found = {}
    try:
        root = winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "TypeLib")
        i = 0
        while True:
            try:
                guid = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                gk = winreg.OpenKey(root, guid)
                ver = winreg.EnumKey(gk, 0)
                desc = winreg.QueryValue(gk, ver) or ""
            except OSError:
                continue
            d = desc.lower()
            if "solid edge" in d and ("constant" in d or "draft" in d):
                major, _, minor = ver.partition(".")
                try:
                    win32com.client.gencache.EnsureModule(
                        guid, 0, int(major, 16), int(minor or "0", 16))
                except Exception as e:
                    log.info(f"typelib {desc}: {e}")
    except Exception as e:
        log.info(f"constants scan failed: {e}")
    c = win32com.client.constants
    for k, v in _FALLBACK.items():
        try:
            found[k] = getattr(c, k)
        except AttributeError:
            found[k] = v
    _CONST_CACHE = found
    return found


@mcp.tool()
@_safe
def create_drawing(model_path: str, scale: float | None = None,
                   views: str = "front,top,right,iso",
                   save_path: str | None = None) -> dict:
    """Make a 2D drawing (.dft) of a saved part/assembly with standard views.
    views: any of front, top, right, iso (comma-separated).
    scale: e.g. 0.5 for 1:2; None picks one that fits the sheet.
    save_path: where to save the .dft (default: next to the model)."""
    if not os.path.exists(model_path):
        raise FileNotFoundError(model_path + " (save the model first)")
    c = _se_constants()
    app = _app()

    # model size, for auto scale
    size_m = None
    for i in range(1, app.Documents.Count + 1):
        d = app.Documents.Item(i)
        if d.FullName.lower() == os.path.abspath(model_path).lower():
            try:
                lo, hi = d.Models.Item(1).Body.GetRange()
                size_m = max(h - l for h, l in zip(hi, lo))
            except Exception:
                pass

    draft = app.Documents.Add(PROGIDS["draft"])
    sheet = draft.ActiveSheet
    try:
        sw, sh = sheet.SheetSetup.SheetWidth, sheet.SheetSetup.SheetHeight
    except Exception:
        sw, sh = 0.42, 0.297  # A3 landscape

    if scale is None:
        scale = 1.0
        if size_m:
            target = min(sw, sh) * 0.30
            for s in (5, 4, 2, 1, 0.5, 0.4, 0.25, 0.2, 0.1, 0.05, 0.02, 0.01):
                if size_m * s <= target:
                    scale = s
                    break

    link = draft.ModelLinks.Add(os.path.abspath(model_path))
    dv = sheet.DrawingViews
    want = [v.strip().lower() for v in views.split(",")]
    made = []
    front = dv.AddPartView(link, c["igFrontView"], scale,
                           sw * 0.28, sh * 0.35, c["sePartDesignedView"])
    made.append("front")
    if "top" in want:
        dv.AddByFold(front, c["igFoldUp"], sw * 0.28, sh * 0.75)
        made.append("top")
    if "right" in want:
        dv.AddByFold(front, c["igFoldRight"], sw * 0.62, sh * 0.35)
        made.append("right")
    if "iso" in want:
        dv.AddPartView(link, c["igTopFrontRightView"], scale,
                       sw * 0.72, sh * 0.72, c["sePartDesignedView"])
        made.append("iso")

    # pull model dimensions into the views where the API allows it
    for i in range(1, dv.Count + 1):
        try:
            dv.Item(i).RetrieveDimensions()
        except Exception:
            pass

    if save_path is None:
        save_path = os.path.splitext(os.path.abspath(model_path))[0] + ".dft"
    draft.SaveAs(save_path)
    try:
        app.ActiveWindow.View.Fit()
    except Exception:
        pass
    return {"drawing": save_path, "views": made, "scale": scale}


# --------------------------------------------------------------------------- #
# view
# --------------------------------------------------------------------------- #
@mcp.tool()
@_safe
def fit_view() -> str:
    """Zoom the active window to fit the model."""
    _app().ActiveWindow.View.Fit()
    return "View fitted."


@mcp.tool()
@_safe
def save_screenshot(path: str, width: int = 1600, height: int = 1000) -> str:
    """Save an image (.png/.jpg/.bmp) of the active 3D window."""
    view = _app().ActiveWindow.View
    view.Fit()
    view.SaveAsImage(path, width, height)
    return f"Image saved to {path}"


# --------------------------------------------------------------------------- #
# escape hatch
# --------------------------------------------------------------------------- #
@mcp.tool()
@_safe
def run_python(code: str) -> str:
    """Run Python against the Solid Edge API for anything the other tools don't
    cover. Available names: app (Application), doc (active document or None),
    win32com, pythoncom, math, MM (=0.001), DEG. Assign to `result` or print()
    to return output. Remember the API uses metres and radians."""
    app = _app()
    doc = app.ActiveDocument if app.Documents.Count else None
    ns = {"app": app, "doc": doc, "win32com": win32com, "pythoncom": pythoncom,
          "math": math, "MM": MM, "DEG": DEG, "result": None}
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            exec(code, ns)
    except Exception:
        return buf.getvalue() + "\n" + traceback.format_exc()
    out = buf.getvalue()
    if ns.get("result") is not None:
        out += repr(ns["result"])
    return out or "OK"


if __name__ == "__main__":
    mcp.run()
