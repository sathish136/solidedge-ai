"""TEST-RO-FRAME-D (08-12-2026): WTT-TEST-903 trial - 12 vessels, 3 columns x 4 rows, stages 2/3/4 from the user's
feed / reject end views. Designer method: V(A,4) GROUNDED, every other vessel MATED to the vessel below it (or to the
bottom vessel of the previous column) by 3 planar relations with plain driving offsets (290 / 0 / 310).
Also writes pv_spec_600/1000.json when missing, and creates the empty frame group + the group assembly.
Adapt PRJ, ROOT, pitches and COLS for a new layout. Parts first: pv_part3.py <3D MODEL> 600 1E3E5D7D 600 3E7D ..."""
import sys, os, time, json, traceback
sys.path.insert(0, r"C:\Users\Administrator\Documents\api"); sys.path.insert(0, r"C:\Users\Administrator\Documents\api\skid")
sys.path.insert(0, r"C:\Users\Administrator\.claude\skills\wtt-ro-design\scripts")
import pythoncom
from win32com.client import dynamic
from pipeapi import valve_assembly as va, pump_route as pr
import ro_skid_build06 as B
import se_vessel as sv
log = B.log
ROOT = r"C:\Users\Administrator\Documents\api\test_assemblies\TEST-RO-FRAME-D"; M = os.path.join(ROOT, "3D MODEL"); PARTS = os.path.join(M, "PARTS")
PRJ = "WTT-TEST-903"; COL_PITCH, ROW_PITCH = 290.0, 310.0
P1, P2, P3, P4 = "PV_600PSI_1E3E5D7D_A.par", "PV_600PSI_3E7D_A.par", "PV_1000PSI_2D6D_A.par", "PV_1000PSI_1D5D_A.par"
# column -> parts from the BOTTOM row (r = 0 = row 4) up to the top row (r = 3 = row 1)
COLS = {0: [P4, P3, P3, P3],      # A panel side: ST-4 bottom, ST-3 x3
        1: [P4, P2, P1, P1],      # B: ST-4 bottom, ST-2 (series end) + 2 x ST-2
        2: [P2, P1, P1, P1]}      # C: ST-2 x4


def write_specs():
    for psi in (450, 600, 1000):
        out = os.path.join(M, f"pv_spec_{psi}.json")
        if os.path.exists(out): continue
        d = dict(sv.PROTEC[psi])
        d.update(psi=psi, make="PROTEC ARISAWA", saddle=0.121, elements=6, saddle_x=[-2.575, 0.0, 2.575],
                 coupling_centre=round(d["off"] + 0.0015, 4), source=f"se_vessel.PROTEC[{psi}]")
        json.dump(d, open(out, "w"), indent=1)


app = dynamic.Dispatch(pythoncom.GetActiveObject("SolidEdge.Application").QueryInterface(pythoncom.IID_IDispatch))
app.DisplayAlerts = False
try:
    os.makedirs(PARTS, exist_ok=True); write_specs()
    VG = os.path.join(M, f"{PRJ}-01-01-00.asm")
    vg = app.Documents.Add("SolidEdge.AssemblyDocument"); vg.SaveAs(VG); time.sleep(1)
    occ = {}
    for c, parts in COLS.items():
        for r, p in enumerate(parts):
            m = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, c * COL_PITCH / 1000, 0.0, r * ROW_PITCH / 1000, 1.0]
            occ[(c, r)] = vg.Occurrences.AddWithMatrix(os.path.join(PARTS, p), m)
    R = vg.Relations3d
    for i in range(R.Count, 0, -1): R.Item(i).Delete()
    vg.UpdateAll(); log("placed", len(occ), "vessels")
    v0 = occ[(0, 0)]; vg.Relations3d.AddGround(v0); log("  V(A,4)", v0.Name, "GROUNDED")
    N = {1: (0, 0, 1), 2: (1, 0, 0), 3: (0, 1, 0)}
    def plane_for(o, axis):
        for i in (1, 2, 3):
            n = pr._world_dir(o, N[i])
            if abs(abs(n[axis]) - 1) < 1e-6: return i
        raise RuntimeError("no plane normal to axis")
    def planes(o): return {i: vg.CreateReference(o, o.OccurrenceDocument.RefPlanes.Item(i)) for i in (1, 2, 3)}
    for c in range(3):
        for r in range(4):
            if (c, r) == (0, 0): continue
            o = occ[(c, r)]; t = occ[(c, r - 1)] if r > 0 else occ[(c - 1, 0)]
            po, pt = pr._pose(o)[1], pr._pose(t)[1]
            P_o, P_t = planes(o), planes(t)
            for ax, nm in ((0, "column pitch X"), (1, "length Y"), (2, "row pitch Z")):
                off = po[ax] - pt[ax]
                va.mate(vg, o, "planar", P_o[plane_for(o, ax)], P_t[plane_for(t, ax)], f"V({'ABC'[c]},{4-r})->{t.Name} {nm}", abs(off), log=log)
    vg.UpdateAll(); vg.Save(); log("vessel group saved:", VG)
    stat = {}
    for i in range(1, vg.Relations3d.Count + 1):
        k = vg.Relations3d.Item(i).Type; stat[k] = stat.get(k, 0) + 1
    log("relations by type:", stat, "(positions from pr._pose are in mm)")
    vg.Close(); time.sleep(1)
    GA = os.path.join(M, f"{PRJ}-01-00-00.asm"); FR = os.path.join(M, f"{PRJ}-01-04-00.asm")
    fd = app.Documents.Add("SolidEdge.AssemblyDocument"); fd.SaveAs(FR); fd.Close(); time.sleep(1)
    ga = app.Documents.Add("SolidEdge.AssemblyDocument"); ga.SaveAs(GA); time.sleep(1)
    B.place(app, M, ga, os.path.basename(VG)); B.place(app, M, ga, os.path.basename(FR))
    ga.UpdateAll(); ga.Save()
    w = app.ActiveWindow; w.View.ApplyNamedView("Iso"); w.View.Fit()
    log("NEW TEST READY:", GA)
except Exception:
    traceback.print_exc()
