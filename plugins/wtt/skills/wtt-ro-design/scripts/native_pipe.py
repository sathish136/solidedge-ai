"""Native Solid Edge piping on a 3D sketch (the designer's way): 3D sketch first -> XpresRoute Pipe on the sketch
(asm.Pipes.Add, elbows auto from the library) -> each pipe segment gets its cut length.

Verified 17-11-2026 (SE 2026): Pipes.Add puts every segment on the same pipe file at the file's own length; making the
segment occurrence an adjustable part and calling AdjustablePart.SetAdjustables(1, [part LL variable], [length m])
(InvokeTypes dispid 102 - late binding cannot pass the arrays) gives each segment its own cut length
(549/898/649 for 600/1000/700 legs, DN50 SR). Library files are never edited: the pipe is copied into the project
parts folder as *_ADJ.par and LL is made adjustable on that copy.
"""
import os, shutil
import pythoncom
import win32com.client as w

VT_ARR_DISP = pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH | pythoncom.VT_BYREF
VT_ARR_VAR = pythoncom.VT_ARRAY | pythoncom.VT_VARIANT | pythoncom.VT_BYREF
LEN_VAR = "LL"


def _var(doc, name):
    vs = doc.Variables
    for i in range(1, vs.Count + 1):
        try:
            it = vs.Item(i)
            if it.Name == name:
                return it
        except Exception:
            pass
    return None


def prepare_pipe(app, lib_pipe, parts_dir, log=print):
    """Copy a library pipe into parts_dir as <name>_ADJ.par with LL adjustable. Returns the copy's path."""
    os.makedirs(parts_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(lib_pipe))[0]
    dst = os.path.join(parts_dir, base + "_ADJ.par")
    if os.path.exists(dst):
        return dst
    shutil.copy2(lib_pipe, dst)
    pd = app.Documents.Open(dst)
    try:
        v = _var(pd, LEN_VAR)
        if v is None:
            raise RuntimeError(f"{os.path.basename(lib_pipe)} has no {LEN_VAR} length variable")
        pd.AdjustableDefinition.SetAdjustables(1, [v], ["pipe length"])
        pd.Save()
        log(f"  pipe made adjustable: {os.path.basename(dst)}")
    finally:
        pd.Close(False)
    return dst


def set_cut_lengths(pipe, log=print):
    """Give every segment of a native Pipe its own cut length (adjustable LL). Returns lengths in mm."""
    n, occs, segs, lens = pipe.GetPipeLengths()
    out = []
    for o, Lm in zip(occs, lens):
        o = w.Dispatch(o)
        ap = w.Dispatch(o.GetAdjustablePart() if o.IsAdjustablePart else o.MakeAdjustablePart())
        ll = _var(o.OccurrenceDocument, LEN_VAR)
        ap._oleobj_.InvokeTypes(102, 0, 1, (24, 0), ((3, 1), (VT_ARR_DISP, 3), (VT_ARR_VAR, 3)),
                                1, [ll._oleobj_], [float(Lm)])
        out.append(round(Lm * 1000, 1))
    log(f"  cut lengths mm: {out}")
    return out


def pipe_on_sketch(asm, lines, od_m, pipe_file, elbow_file, log=print, tee="", cross="", coupling=""):
    """XpresRoute Pipe on 3D sketch lines (connected chain). Returns (Pipe, cut lengths mm)."""
    pp = asm.Pipes.Add(od_m, len(lines), list(lines), False, 0.0, pipe_file, elbow_file, tee, cross, coupling)
    asm.UpdateAll()
    lens = set_cut_lengths(pp, log)
    asm.UpdateAll()
    return pp, lens


def refresh(asm, log=print):
    """After the 3D sketch is edited: re-apply cut lengths on every native pipe in the assembly."""
    res = []
    for i in range(1, asm.Pipes.Count + 1):
        res.append(set_cut_lengths(asm.Pipes.Item(i), log))
    asm.UpdateAll()
    return res
