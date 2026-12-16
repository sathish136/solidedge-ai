"""Bridge to the ST-26 drafting tools (C:\\Users\\Administrator\\Desktop\\ST-26).

ST-26 holds two Solid Edge tools written by the team:
- ST Draft (`se_ui.py` / `se_cmd.py batch`, package `se_api`): drafts selected parts / related .asm
  groups / the full assembly on the WTT A3 template with dims, TEAM TEMP BOM and balloons, exports PDF.
- General Arrangement (`below-ground-gui/app.py`, `plan.apply_plan_levels`): base / mid / top level
  plan drawings of a plant assembly (gold walls, grey fill, blue squares, tank names, dims, A3).

This module calls their own code in a child process (cwd = ST-26, their sys.path), so nothing is
copied or rewritten and COM stays isolated from the web server. Progress lines are passed through.
Set WTT_ST26 to use another folder.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

ST26 = os.environ.get("WTT_ST26", r"C:\Users\Administrator\Desktop\ST-26")
GA_DIR = os.path.join(ST26, "below-ground-gui")
PY = sys.executable
NO_WINDOW = 0x08000000                                   # CREATE_NO_WINDOW for helper processes


FALLBACK_PATH = r"\\10.15.5.57\Design share\PROJECT (2025)\RO90\3D DESIGN\RO90-20KLD\OLD DESIGN\REV-11"
# GA plan levels opens on this drawing (user's choice 02-11-2026); WTT_GA_DEFAULT overrides
GA_DEFAULT = os.environ.get("WTT_GA_DEFAULT", r"C:\Users\Administrator\Desktop\20-09-2026\WTT-0774-General Layout.asm")


def default_path():
    """ST Draft's fixed server folder (DEFAULT_SERVER_PATH in their se_ui.py, read from the source so a change
    there carries over; se_ui itself is not imported - it builds a Tk window)"""
    import ast
    try:
        with open(os.path.join(ST26, "se_ui.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "DEFAULT_SERVER_PATH" for t in node.targets):
                return ast.literal_eval(node.value)
    except Exception:
        pass
    return FALLBACK_PATH


def status():
    ok = os.path.isfile(os.path.join(ST26, "se_cmd.py")) and os.path.isdir(os.path.join(ST26, "se_api"))
    ga = os.path.isfile(os.path.join(GA_DIR, "plan.py"))
    return dict(folder=ST26, st_draft=ok, ga_plan=ga, default_path=default_path(),
                ga_default=GA_DEFAULT if os.path.isfile(GA_DEFAULT) else "")


def _run_py(code, args, cwd, timeout=600):
    p = subprocess.run([PY, "-X", "utf8", "-c", code, *args], cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout, creationflags=NO_WINDOW)
    return p.returncode, p.stdout, p.stderr


# same as ST Draft's "Connect / Refresh": the given assembly (opened when needed), else the assembly open in Solid Edge,
# else every .asm in the folder ("Folder list (no open assembly)"); the folder is ST Draft's fixed server path
TARGETS_CODE = r"""
import json, os, sys, time
from se_api import SolidEdgeClient
asm_path, kind, folder = sys.argv[1], sys.argv[2], sys.argv[3]
c = SolidEdgeClient()
app = c.connect(visible=True, start_if_needed=True)
asm = None
if asm_path:
    try:
        asm = c._find_open_assembly(asm_path)
    except Exception:
        asm = app.Documents.Open(asm_path)
        time.sleep(0.8)
else:
    try:
        asm = c._find_open_assembly()
    except Exception:
        asm = None
if asm is not None:
    try:
        asm.Activate()
    except Exception:
        pass
    items = c.list_draft_targets(asm, kind=kind, folder=folder)
    n_sub = len(c.list_related_assembly_paths(asm, folder=folder))
    n_par = len(c.list_unique_part_paths(asm))
    path, mode = c._doc_full_path(asm), "assembly"
else:
    items = c.list_folder_assembly_paths(folder)
    n_sub, n_par, path, mode = len(items), 0, "", "folder"
out = [dict(path=p, name=os.path.basename(p), kb=round(os.path.getsize(p) / 1024)) for p in items if os.path.isfile(p)]
print("JSON " + json.dumps(dict(items=out, groups=n_sub, parts=n_par, asm=path, mode=mode, folder=folder)))
"""


def list_targets(asm_path="", kind="subassemblies", folder=None):
    """Draft targets like ST Draft's list: groups / parts of the given or open assembly, else the folder's .asm files."""
    if asm_path and not os.path.isfile(asm_path):
        raise RuntimeError(f"assembly not found: {asm_path}")
    code, out, err = _run_py(TARGETS_CODE, [asm_path or "", kind, folder or default_path()], ST26, timeout=300)
    for line in out.splitlines():
        if line.startswith("JSON "):
            return json.loads(line[5:])
    raise RuntimeError((err or out or f"exit {code}").strip().splitlines()[-1][:300])


# their batch switches Solid Edge's ScreenUpdating off for the whole run (client.py "big speed win"), so the draft
# window stayed white until the PDF was out; the user wants to watch it.  Their files are not touched: this runner
# turns drawing back on as each draft is created and fits the sheet after every view, then calls their se_cmd.main.
LIVE_DRAFT_CODE = r"""
import sys
from se_api.client import SolidEdgeClient as C
import se_cmd

def _show(self):
    try:
        app = self.ensure_connected()
        app.ScreenUpdating = True
        app.ActiveWindow.Fit()
    except Exception:
        pass

_create, _view = C.create_document, C._add_model_view
def create_document(self, *a, **k):
    doc = _create(self, *a, **k)
    _show(self)
    return doc
def _add_model_view(self, *a, **k):
    v = _view(self, *a, **k)
    _show(self)
    return v
C.create_document, C._add_model_view = create_document, _add_model_view
sys.exit(se_cmd.main(sys.argv[1:]))
"""


def run_draft(asm_path, models, out_dir, scale=0.5, dims=True, bom=True, full_asm=False, color=False, on_line=None, live=True,
              on_proc=None, on_progress=None):
    """ST Draft batch (their se_cmd.py). Returns [{name, pdf}]. on_line(str) gets every progress line, on_progress(cur,
    total) the counts, on_proc(Popen) the child so the job can be stopped.  asm_path may be empty: the selected
    models are drafted and "Full top ASM" uses the assembly open in Solid Edge, as in ST Draft.
    live: drawn on screen as it goes (slower than their screen-off batch)."""
    os.makedirs(out_dir, exist_ok=True)
    parts_file = os.path.join(tempfile.gettempdir(), "wtt_st26_parts.txt")
    with open(parts_file, "w", encoding="utf-8") as f:
        for m in models:
            f.write(m + "\n")
    entry = ["-c", LIVE_DRAFT_CODE] if live else [os.path.join(ST26, "se_cmd.py")]
    cmd = [PY, "-X", "utf8", *entry, "batch", *([asm_path] if asm_path else []), "--out", out_dir, "--scale", str(scale),
           "--parts-file", parts_file, "--mode", "all", "--limit", str(max(len(models), 1))]
    if full_asm:
        cmd.append("--include-assembly")
    if not dims:
        cmd.append("--no-dims")
    if not bom:
        cmd.append("--no-bom")
    if color:
        cmd.append("--color")
    results = []
    started = time.time()
    proc = subprocess.Popen(cmd, cwd=ST26, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", bufsize=1, creationflags=NO_WINDOW)
    on_proc and on_proc(proc)
    for line in proc.stdout:
        line = line.rstrip()
        if not line:
            continue
        if line.startswith("DONE "):
            name, _, pdf = line[5:].partition("|")
            results.append(dict(name=name, pdf=pdf))
            on_line and on_line(f"saved {name}")
        elif line.startswith("PROGRESS "):
            frac = line.split(" ", 2)[1]
            cur, _, total = frac.partition("/")
            if on_progress and cur.isdigit() and total.isdigit():
                on_progress(int(cur), int(total))
            on_line and on_line(line.split(" ", 2)[-1])
        else:
            on_line and on_line(line)
    code = proc.wait()
    if not results:                                   # no DONE lines (stopped / crashed late): PDFs it did write still count
        for m in models:
            pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(m))[0] + ".pdf")
            if os.path.isfile(pdf) and os.path.getmtime(pdf) >= started - 5:
                results.append(dict(name=os.path.basename(pdf)[:-4], pdf=pdf))
    if code != 0 and not results:
        raise RuntimeError(f"ST Draft batch failed (exit {code})")
    return results


# plan.py walks only the top level of the layout (asm.Occurrences): in WTT-0774 the 36 Filtration System tanks sit
# inside "Filtration System Assembly.asm", so they got no grey walls, squares, names or dims - the right half of the
# base plan stayed bare gold outlines (02-11-2026).  Their file is not edited: the assembly they open is handed over
# with a flat occurrence list - every nested part looks like a top-level one (Name, GetRangeBox in layout
# coordinates, GetOrigin / GetMatrix in layout coordinates, OccurrenceDocument, Visible).
GA_CODE = r"""
import json, os, sys
import plan
from plan import apply_plan_levels, export_folder
asm, levels, flags = sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3])
TANKS_ONLY = bool(flags.get("tanks_only", True))

def _mm(a, b):                      # row-vector 4x4: world = local * parent
    return [sum(a[4 * r + k] * b[4 * k + c] for k in range(4)) for r in range(4) for c in range(4)]

class _Nested:
    def __init__(self, sub, parent_m):
        self._s = sub
        self._t = sub.ThisAsOccurrence
        self._m = _mm([float(v) for v in self._t.GetMatrix()], parent_m)
    def __getattr__(self, name):
        if name == "RangeBox":
            raise AttributeError(name)          # plan.py then asks GetRangeBox, which a sub-occurrence answers in layout space
        if name in ("OccurrenceDocument", "PartFileName", "OccurrenceFileName"):
            return getattr(self._t, name)
        return getattr(self._s, name)
    def __setattr__(self, name, value):
        if name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._s, name, value)
    def GetOrigin(self):
        return tuple(self._m[12:15])
    def GetMatrix(self):
        return tuple(self._m)

class _Flat:
    def __init__(self, occs):
        self._items = []
        for i in range(1, occs.Count + 1):
            self._add(occs.Item(i), None)
    def _add(self, occ, parent_m):
        try:
            subs = occ.SubOccurrences
            n = int(subs.Count)
        except Exception:
            n = 0
        if parent_m is None:
            m = [float(v) for v in occ.GetMatrix()] if n else None
        else:
            m = _mm([float(v) for v in occ.ThisAsOccurrence.GetMatrix()], parent_m) if n else None
        if n:
            for k in range(1, n + 1):
                self._add(subs.Item(k), m)
        elif parent_m is None:
            self._items.append(occ)
        elif not (TANKS_ONLY and plan._is_structure(str(occ.Name))):
            # nested slabs / steps / rooms ("MBR Buffer Tank Slab" says tank) stay off, as in their Below Ground Tanks Plan.asm
            self._items.append(_Nested(occ, parent_m))
    @property
    def Count(self):
        return len(self._items)
    def Item(self, i):
        return self._items[int(i) - 1]

class _FlatAsm:
    def __init__(self, doc):
        object.__setattr__(self, "_d", doc)
        object.__setattr__(self, "Occurrences", _Flat(doc.Occurrences))
    def __getattr__(self, name):
        return getattr(self._d, name)
    def __setattr__(self, name, value):
        setattr(self._d, name, value)

_open = plan._open_assembly
def _open_flat(se, path):
    doc = _open(se, path)
    return _FlatAsm(doc) if str(path).lower().endswith(".asm") else doc
plan._open_assembly = _open_flat

def progress(cur, total, msg):
    print(f"PROGRESS {cur}/{total} {msg}", flush=True)
res = apply_plan_levels(asm, levels, progress=progress, **flags)
print("RESULT " + json.dumps(dict(notes=res, folder=export_folder(asm))), flush=True)
"""
GA_FLAGS = ("gold_walls", "grey_fill", "blue_squares", "navy_text", "blue_dimensions", "fit_a3", "clarifier_inner",
            "export_pdf", "export_3d", "tanks_only")


def run_ga(asm_path, levels, flags, on_line=None):
    """Below-ground GA plan levels (their plan.apply_plan_levels). Returns {notes, folder, pdfs}."""
    if not os.path.isfile(asm_path):
        raise RuntimeError(f"assembly not found: {asm_path}")
    fl = {k: bool(flags.get(k, True)) for k in GA_FLAGS}
    proc = subprocess.Popen([PY, "-X", "utf8", "-c", GA_CODE, asm_path, json.dumps(levels), json.dumps(fl)], cwd=GA_DIR,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                            bufsize=1, creationflags=NO_WINDOW)
    result, tail = None, []
    for line in proc.stdout:
        line = line.rstrip()
        if not line:
            continue
        if line.startswith("RESULT "):
            result = json.loads(line[7:])
        elif line.startswith("PROGRESS "):
            on_line and on_line(line.split(" ", 2)[-1])
        else:
            tail.append(line)
            on_line and on_line(line)
    proc.wait()
    if result is None:
        raise RuntimeError((tail[-1] if tail else "GA plan failed")[:300])
    folder = result.get("folder") or ""
    pdfs = []
    for p in [x for x in (result.get("notes") or "").splitlines()] + ([folder] if folder else []):
        p = p.strip()
        if p.lower().endswith(".pdf") and os.path.isfile(p):
            pdfs.append(p)
        elif os.path.isdir(p):
            pdfs += [os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(".pdf")]
    result["pdfs"] = sorted(set(pdfs), key=lambda q: -os.path.getmtime(q))
    result["files"] = [x.strip() for x in (result.get("notes") or "").splitlines() if x.strip()]
    return result


def launch(tool):
    """Open the team's own desktop window."""
    if tool == "st_draft":
        target, cwd = os.path.join(ST26, "se_ui.py"), ST26
    elif tool == "ga_plan":
        target, cwd = os.path.join(GA_DIR, "app.py"), GA_DIR
    else:
        raise RuntimeError("unknown tool")
    pyw = os.path.join(os.path.dirname(PY), "pythonw.exe")
    subprocess.Popen([pyw if os.path.isfile(pyw) else PY, target], cwd=cwd)
    return target
