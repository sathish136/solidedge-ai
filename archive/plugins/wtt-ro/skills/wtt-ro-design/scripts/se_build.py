"""Build a preliminary RO skid 3D assembly in Solid Edge 2026 from a design JSON.

Usage:
    python -I se_build.py design.json --out "D:\\WTT\\AI-DESIGNS" [--visible] [--no-draft] [--no-step] [--no-copy-parts]

Produces, under <out>\\<PROJECT>-RO-<KLD>KLD\\3D DESIGN\\:
    <PROJECT>-RO-000-00.asm      top assembly (vessel rack, frame, HPP, cartridge filter, CIP tank, headers)
    <PROJECT>-RO-000-00.stp      STEP export
    <PROJECT>-RO-000-00.dft/.pdf GA drawing (plan, elevation, end view, iso) on the WTT A3 template with parts list
    PARTS\\                      generated tubes / pipes / placeholders, plus copies of the library parts used
    bom.json, build_report.md    what was placed where (metres), for the designer and make_mr.py

The layout is deliberately simple and regular: vessels along X in a rows x
cols grid, square-tube rack, headers as straight runs.  It is a starting point
for the designer, who routes real piping, adds valves/instruments and the
control panel.  Everything placed comes from WTT's own library parts where one
exists; otherwise a labelled placeholder solid is generated.
"""
import argparse
import json
import math
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(os.path.dirname(HERE), "cache", "share_index.json")

# Library pumps by Grundfos family: (relative path, local up axis, base offset handled from bbox)
PUMP_PARTS = {
    "CRN 64": r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\DATA SHEETS\CAD\crn-64-6-2\CRN64-6-2_A_DIN_INNO_1PC3006_200L2_B5_IE3_30KW_TBP_6.par",
    "CRN 32": r"PROJECT (2025)\WTT-0805-VARDHMAN BRINE REMOVAL PLANT\3D DESIGN\WTT-0508-OVERALL ASSEMBLY\30-07-2025\CRN32-10_A_HPP01.par",
    "CRN 15": r"PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\STEP FILES\HPP PUMPS\CRN15-10(RO-HPP01).par",
    "CRN 10": r"DHIVAKAR\MINI RO-00\RO-100-KLD\3D DESIGN\CRN10-16_A_FLEXICLAMP_MG132SB_2P_B5_3PH_7_5KW_TBP_6.par",
    "CRN 5": r"DHIVAKAR\MINI RO-00\RO-100-KLD\3D DESIGN\CRN10-16_A_FLEXICLAMP_MG132SB_2P_B5_3PH_7_5KW_TBP_6.par",
    "CRN 3": r"PROJECT(2026)\RO90\RO-20-KLD\REV-04(03-09-2025)\CRN3-27_A_P_A_V_HQQV.par",
    "NB 65": r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\STEP FILES\NB_65-200_RO_FEEDPUMP_ASM.asm",
    "NK 65": r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\STEP FILES\NB_65-200_RO_FEEDPUMP_ASM.asm",
    "NK 80": r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\STEP FILES\NK_80-200_STAINLESS_STEEL_F_FLE_ASM.asm",
}
ROT_Y_UP = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]     # local Y -> world Z (CRN parts are modelled with Y up)

LIB = {
    "pipe_sch10": r"SE LIBRARIES\SE PIPES\SS PIPES\SS316L\SCH_10\PIPE_{dn}_SS316L_SCH_10.par",
    "pipe_sch05": r"SE LIBRARIES\SE PIPES\SS PIPES\SS316L\SCH_05\PIPE_{dn}_SS316L_SCH_05.par",
    "pipe_pvcu": r"SE LIBRARIES\SE PIPES\PVC-U PIPES\ASME\PIPE_{dn}_PVCU_ASME.par",
    "hpp_crn10": r"DHIVAKAR\MINI RO-00\RO-100-KLD\3D DESIGN\CRN10-16_A_FLEXICLAMP_MG132SB_2P_B5_3PH_7_5KW_TBP_6.par",
    "hpp_crn3": r"PROJECT(2026)\RO90\RO-20-KLD\REV-04(03-09-2025)\CRN3-27_A_P_A_V_HQQV.par",
    "cf_mini": r"DHIVAKAR\MINI RO-00\RO-100-KLD\3D DESIGN\705622-01.asm",
    "cf_20m3": r"PROJECT(2026)\RO90\RO-250-KLD\3D-DESIGN\REV-03\CARTRIDGE FILTER_20M3HR.par",
    "foot": r"PROJECT(2026)\RO90\RO-20-KLD\REV-04(03-09-2025)\adjustable foot_m16-100MM.par",
}


def find_in_index(pattern, prefer=None):
    """Return the newest non-backup share file whose name matches regex pattern."""
    if not os.path.exists(INDEX):
        return None
    with open(INDEX, encoding="utf-8") as f:
        files = json.load(f)["files"]
    rx = re.compile(pattern, re.IGNORECASE)
    hits = [e for e in files if rx.search(e["name"]) and not e["backupish"]]
    if prefer:
        hits.sort(key=lambda e: (0 if prefer.lower() in e["rel"].lower() else 1, -e["mtime"]))
    else:
        hits.sort(key=lambda e: -e["mtime"])
    return os.path.join(se.SHARE, hits[0]["rel"]) if hits else None


def pipe_part(dn, schedule, material):
    cands = []
    if "PVC" in material.upper():
        cands.append(LIB["pipe_pvcu"].format(dn=dn))
    if "SCH-5" in schedule or "SCH-05" in schedule:
        cands.append(LIB["pipe_sch05"].format(dn=dn))
    cands.append(LIB["pipe_sch10"].format(dn=dn))
    for c in cands:
        p = se.share_path(c)
        if os.path.exists(p):
            return p
    return find_in_index(rf"^PIPE_{dn}_.*\.par$") or find_in_index(rf"^PIPE_ASME_SS316L_SCH10_{dn}\.par$")


class Builder:
    def __init__(self, design, out_root, copy_parts=True):
        self.d = design
        kld = int(round(design["inputs"]["kld"]))
        self.project = design.get("project") or "WTT-XXXX"
        self.name = f"{self.project}-RO-000-00"
        self.dir = os.path.join(out_root, f"{self.project}-RO-{kld}KLD", "3D DESIGN")
        self.parts = os.path.join(self.dir, "PARTS")
        os.makedirs(self.parts, exist_ok=True)
        self.copy_parts = copy_parts
        self.placed = []
        self.asm = None

    # -- helpers -----------------------------------------------------------
    def lib(self, rel):
        """Resolve a library part; copy it next to the assembly so the project is self-contained."""
        src = se.share_path(rel)
        if not os.path.exists(src):
            return None
        if not self.copy_parts:
            return src
        dst = os.path.join(self.parts, os.path.basename(src))
        if not os.path.exists(dst):
            shutil.copy2(src, dst)
            cfg = os.path.splitext(src)[0] + ".cfg"
            if os.path.exists(cfg):
                shutil.copy2(cfg, os.path.splitext(dst)[0] + ".cfg")
            if src.lower().endswith(".asm"):
                # sub-assembly: bring only its linked documents along so links resolve
                for linked in self.linked_files(src):
                    d2 = os.path.join(self.parts, os.path.basename(linked))
                    if not os.path.exists(d2) and os.path.exists(linked):
                        try:
                            shutil.copy2(linked, d2)
                        except OSError:
                            pass
        return dst

    @staticmethod
    def linked_files(asm_path):
        """Files referenced by a sub-assembly (recursive), read through Solid Edge."""
        out = set()
        try:
            doc, _ = se.open_doc(asm_path)
        except Exception:
            return out
        try:
            for depth, name, sub, fn in se.walk_occurrences(doc):
                if fn:
                    out.add(fn)
                elif name:
                    cand = os.path.join(os.path.dirname(asm_path), re.sub(r":\d+$", "", name))
                    if os.path.exists(cand):
                        out.add(cand)
        finally:
            doc.Close(False)
        for f in list(out):
            if f.lower().endswith(".asm"):
                out |= Builder.linked_files(f)
        return out

    def place(self, path, tag, x, y, z, rx=0.0, ry=0.0, rz=0.0, note=""):
        occ = se.add_occurrence(self.asm, path, x, y, z, rx, ry, rz)
        self.placed.append(dict(tag=tag, file=os.path.basename(path), x=round(x, 3), y=round(y, 3), z=round(z, 3),
                                rx=round(math.degrees(rx)), ry=round(math.degrees(ry)), rz=round(math.degrees(rz)), note=note))
        return occ

    def tube(self, w, h, t, length, kind="SQUARE TUBE"):
        size = f"{int(w*1000)}X{int(h*1000)}X{int(t*1000)}"
        fn = os.path.join(self.parts, f"{'SQT' if w == h else 'RT'}_{size}_SS316_L{int(round(length*1000))}.par")
        return se.make_tube(fn, w, h, t, length, moc="SS316", description=kind)

    def along_x(self, path, x, y, z, tag, note=""):
        """Place a +Y-axis generated part (tube/cylinder) so its axis runs along +X starting at x."""
        return self.place(path, tag, x, y, z, 0, 0, -math.pi / 2, note)

    def along_z(self, path, x, y, z, tag, note=""):
        return self.place(path, tag, x, y, z, math.pi / 2, 0, 0, note)

    def along_y(self, path, x, y, z, tag, note=""):
        return self.place(path, tag, x, y, z, 0, 0, 0, note)

    def vessel_orientation(self, path):
        rng = se.cached_range(path)
        axis, ext = se.long_axis(rng)
        length = max(ext)
        radius = max(e for e in ext if e != length) / 2.0
        if axis == "X":
            rot = (0, 0, 0)
        elif axis == "Y":
            rot = (0, 0, -math.pi / 2)
        else:
            rot = (0, math.pi / 2, 0)
        center = ((rng[0] + rng[3]) / 2, (rng[1] + rng[4]) / 2, (rng[2] + rng[5]) / 2)
        return rot, length, radius, center

    # -- build -------------------------------------------------------------
    def build(self, draft=True, step=True, live=True):
        d = self.d
        app = se.connect()
        if live:
            n = se.close_docs_under(os.path.dirname(self.dir))
            if n:
                print(f"closed {n} stale document(s) from earlier runs")
        self.asm = app.Documents.Add("SolidEdge.AssemblyDocument", se.TEMPLATES["asm"])
        lay = d["skid"]["layout"]
        rows, cols, pitch = lay["rows"], lay["cols"], lay["pitch_m"]
        stages = d["array"]
        mini = d["family"].startswith("RO90")
        layout = (d.get("layout") or os.environ.get("WTT_LAYOUT") or "compact").lower()
        if mini or layout != "legacy":
            # routed builders (Mini RO or the large-train router); "legacy" keeps the old straight-header rack
            return self.build_mini(draft, step, live)

        # ---- vessel grid ---------------------------------------------------
        vessel_paths = {}
        for st in stages:
            p = None
            if not str(st["vessel_part"]).startswith("PLACEHOLDER"):
                p = self.lib(st["vessel_part"])
                if p is None:
                    p = find_in_index(r"PROTEC_PV_%dPSI_STDPORT_6E\.par" % st["psi"]) or find_in_index(r"PROTEC_PV_.*6E\.par")
                    p = self.lib(p) if p else None
            if p is None:
                p = se.make_cylinder(os.path.join(self.parts, f"PV_{st['psi']}PSI_{st['elems_per_vessel']}E_PLACEHOLDER.par"),
                                     0.2 if d["membranes"]["size_in"] == 8 else 0.1,
                                     1.1 * st["elems_per_vessel"] + 0.3, description="PRESSURE VESSEL PLACEHOLDER", MOC="FRP")
            vessel_paths[st["stage"]] = p
        rot, vlen, vrad, vcenter = self.vessel_orientation(vessel_paths[stages[0]["stage"]])
        pump_bay = 0.9 if mini else 2.6
        x_rack0 = pump_bay
        x_rack1 = x_rack0 + vlen + 0.5
        y0 = 0.35
        z0 = 0.45 + vrad
        xc = x_rack0 + 0.25 + vlen / 2
        i = 0
        for st in stages:
            p = vessel_paths[st["stage"]]
            prot, plen, prad, pc = self.vessel_orientation(p)
            for k in range(st["vessels"]):
                col, row = divmod(i, rows)
                y = y0 + col * pitch
                z = z0 + row * pitch
                # part origin may not be at its centre: shift so the centre lands on (xc, y, z)
                self.place(p, f"PV S{st['stage']}-{k+1}", xc, y, z, *prot,
                           note=f"stage {st['stage']} {st['psi']} PSI {st['elems_per_vessel']}E")
                i += 1
        n_v = i
        y_min, y_max = y0, y0 + (cols - 1) * pitch
        z_top = z0 + (rows - 1) * pitch + vrad + 0.05

        # ---- frame ---------------------------------------------------------
        big = n_v > 12
        sq = (0.08, 0.08, 0.003) if big else (0.05, 0.05, 0.003)
        rt = (0.05, 0.03, 0.003)
        yf, yb = y_min - pitch / 2 - sq[0] / 2, y_max + pitch / 2 + sq[0] / 2
        rack_len = x_rack1 - x_rack0
        n_bays = max(1, math.ceil(rack_len / 2.0))
        upright = self.tube(*sq, z_top)
        for b in range(n_bays + 1):
            x = x_rack0 + b * rack_len / n_bays
            for y in (yf, yb):
                self.along_z(upright, x, y, 0.0, "FRAME UPRIGHT", f"{int(sq[0]*1000)}x{int(sq[1]*1000)}x3 SS316")
        rail = self.tube(*sq, rack_len)
        for r in range(rows):
            zr = z0 + r * pitch - vrad - sq[1] / 2 - 0.01
            for y in (yf, yb):
                self.along_x(rail, x_rack0, y, zr, "FRAME RAIL", "longitudinal under vessel row")
        base = self.tube(*sq, rack_len)
        for y in (yf, yb):
            self.along_x(base, x_rack0, y, sq[1] / 2, "FRAME BASE RAIL")
        cross_len = yb - yf + sq[0]
        cross = self.tube(*rt, cross_len)
        for r in range(rows):
            zr = z0 + r * pitch - vrad - rt[1] / 2 - 0.01
            for xs in (x_rack0 + 0.6, x_rack1 - 0.6) if vlen > 2 else (x_rack0 + rack_len / 2,):
                self.along_y(cross, xs, yf - sq[0] / 2, zr, "VESSEL SADDLE", "50x30x3 cross member")
        for x in (x_rack0, x_rack1):
            self.along_y(cross, x, yf - sq[0] / 2, sq[1] / 2 + sq[1], "FRAME BASE CROSS")

        # ---- pump bay: HPP (working + standby), boosters, cartridge filter, CIP tank, feed pump ----
        yc = (y_min + y_max) / 2
        hpp = d["pumps"]["hpp"]
        fam = (hpp.get("family") or hpp.get("model") or "").upper()

        def pump_part(family_text, flow, head, tag):
            """Library pump by Grundfos family, else a labelled cylinder placeholder."""
            ft = family_text.upper().replace("-", " ")
            import re as _re
            m = _re.search(r"(CRN|CR|NB|NK)\s*(\d+)", ft)
            key = f"{m.group(1).replace('CR', 'CRN') if m and m.group(1) == 'CR' else (m.group(1) if m else '')} {m.group(2) if m else ''}".strip()
            rel = PUMP_PARTS.get(key)
            if rel and os.path.exists(se.share_path(rel)):
                return self.lib(rel), key
            dia = 0.25 + min(0.5, (flow or 10) / 200.0)
            return se.make_cylinder(os.path.join(self.parts, f"{tag.replace(' ', '_')}_PLACEHOLDER.par"), dia, 1.0 + dia,
                                    description=f"{tag} {family_text} PLACEHOLDER", MOC="SS316", FLOW=flow, HEAD=head), None

        def place_pump(part, key, x, y, tag, note):
            rngp = se.cached_range(part)
            if key and key.startswith("CRN"):
                # CRN parts stand on local Y: rotate Y up and sit the base on the floor
                import se_piping as _sp
                occ = self.asm.Occurrences.AddByFilename(part)
                occ.PutMatrix(_sp.se_matrix(ROT_Y_UP, (x - (rngp[0] + rngp[3]) / 2, y + (rngp[2] + rngp[5]) / 2, -rngp[1])), True)
                self.placed.append(dict(tag=tag, file=os.path.basename(part), x=round(x, 3), y=round(y, 3), z=0.0, rx=90, ry=0, rz=0, note=note))
            elif key is None:
                # generated cylinder placeholder (axis +Y): stand it up
                self.along_z(part, x, y, 0.0, tag, note)
            else:
                self.place(part, tag, x - (rngp[0] + rngp[3]) / 2, y - (rngp[1] + rngp[4]) / 2, 0.0 - rngp[2], note=note)

        n_hpp = int(hpp.get("working", 1) or 1) + int(hpp.get("standby", 0) or 0)
        hpp_part, hkey = pump_part(fam, hpp.get("flow_m3h"), hpp.get("head_bar"), "HPP")
        hr = se.cached_range(hpp_part)
        hpp_w = max(0.5, (hr[3] - hr[0]) + 0.25)
        for k in range(n_hpp):
            label = "HPP-%02d" % (k + 1) + (" STANDBY" if k >= int(hpp.get("working", 1) or 1) else "")
            place_pump(hpp_part, hkey, x_rack0 - pump_bay * 0.35, yc - (n_hpp - 1) * hpp_w / 2 + k * hpp_w, label,
                       f"{fam} {hpp.get('flow_m3h')} m3/h @ {hpp.get('head_bar')} bar")
        if d["pumps"].get("feed_pump") and (d["pumps"]["feed_pump"].get("model") or d["pumps"]["feed_pump"].get("family")):
            fp = d["pumps"]["feed_pump"]
            fp_part, fkey = pump_part(fp.get("model") or fp.get("family") or "NB 65", fp.get("flow_m3h"), fp.get("head_bar"), "RO FEED PUMP")
            n_fp = int(fp.get("working", 1) or 1) + int(fp.get("standby", 0) or 0)
            for k in range(n_fp):
                place_pump(fp_part, fkey, x_rack0 - pump_bay * 0.95, yf - 0.5 - k * 0.7, "RO FEED PUMP-%02d" % (k + 1) + (" STANDBY" if k >= int(fp.get("working", 1) or 1) else ""),
                           f"{fp.get('model') or fp.get('family')} {fp.get('flow_m3h')} m3/h @ {fp.get('head_bar')} bar")
        cf = self.lib(LIB["cf_mini"] if mini else LIB["cf_20m3"])
        if cf is None:
            cf = se.make_cylinder(os.path.join(self.parts, "CARTRIDGE_FILTER_PLACEHOLDER.par"), 0.3 if mini else 0.45, 1.0 if mini else 1.4,
                                  description="CARTRIDGE FILTER PLACEHOLDER", MOC="PVC-U/SS316")
            self.along_z(cf, x_rack0 - pump_bay * 0.75, yc, 0.0, "CARTRIDGE FILTER", d["prefilter"]["type"])
        else:
            rngc = se.cached_range(cf)
            self.place(cf, "CARTRIDGE FILTER", x_rack0 - pump_bay * 0.75 - (rngc[0] + rngc[3]) / 2, yc - (rngc[1] + rngc[4]) / 2, 0.0 - rngc[2],
                       note=d["prefilter"]["type"])
        liters = d["cip"]["tank_liters"]
        dia = (4 * liters / 1000.0 / (math.pi * 1.2)) ** (1 / 3)
        cip = se.make_cylinder(os.path.join(self.parts, f"CIP_TANK_{liters}L.par"), dia, 1.2 * dia, description=f"CIP TANK {liters} L", MOC="LLDPE")
        self.along_z(cip, x_rack0 - pump_bay * 0.5, yb + dia / 2 + 0.3, 0.0, "CIP TANK", f"{liters} L")
        for b in d["pumps"].get("boosters", []):
            bp, bkey = pump_part(b.get("model") or b.get("family") or "CRN 32", b.get("flow_m3h"), b.get("head_bar"), f"BOOSTER S{b['stage']}")
            n_b = int(b.get("working", 1) or 1) + int(b.get("standby", 0) or 0)
            for k in range(n_b):
                place_pump(bp, bkey, x_rack1 + 0.5 + 0.9 * (b["stage"] - 2), yb + 0.45 + k * 0.8,
                           f"BOOSTER S{b['stage']}-%02d" % (k + 1) + (" STANDBY" if k >= int(b.get("working", 1) or 1) else ""),
                           f"{b.get('model') or b.get('family')} {b.get('flow_m3h')} m3/h @ {b.get('head_bar')} bar")

        # ---- headers (straight runs that carry the sized DN) ---------------
        lines = d["lines"]
        def header(key, tag, z, y, length, x):
            ln = lines.get(key)
            if not ln:
                return
            lib_pipe = pipe_part(ln["dn"], ln.get("schedule", "SCH-10"), ln.get("material", "SS316L"))
            if lib_pipe is None:
                return
            fn = os.path.join(self.parts, f"{os.path.splitext(os.path.basename(lib_pipe))[0]}_L{int(round(length*1000))}.par")
            p = se.make_pipe(lib_pipe, fn, length)
            self.place(p, tag, x, y, z, note=f"{ln['dn']} {ln.get('material','')} {ln.get('schedule','')} {ln['flow']} m3/h")
        feed_key = "feed_after_hpp" if mini else "hpp_delivery_stage1_feed"
        header(feed_key, "FEED HEADER", z_top + 0.15, yf, rack_len, x_rack0)
        header("permeate" if mini else "common_permeate", "PERMEATE HEADER", z_top + 0.30, yc, rack_len, x_rack0)
        header("reject" if mini else "final_reject", "REJECT HEADER", z_top + 0.15, yb, rack_len, x_rack0)
        header("feed_before_hpp" if mini else "hpp_suction", "HPP SUCTION", 0.6, yc - 0.25, pump_bay * 0.4, x_rack0 - pump_bay * 0.75)

        # ---- properties, save, exports ------------------------------------
        se.set_summary(self.asm, title=d["title"], subject=self.project, comments=d["reference"]["note"])
        se.set_custom(self.asm, PROJECT=self.project, CAPACITY_KLD=str(int(round(d["inputs"]["kld"]))),
                      FAMILY=d["family"], GENERATED_BY="wtt-ro-design skill", GENERATED_ON=time.strftime("%Y-%m-%d %H:%M"))
        asm_path = os.path.join(self.dir, self.name + ".asm")
        self.asm.SaveAs(asm_path)
        rng = tuple(self.asm.Range())
        out = dict(assembly=asm_path, size_m=dict(x=round(rng[3] - rng[0], 3), y=round(rng[4] - rng[1], 3), z=round(rng[5] - rng[2], 3)),
                   vessels=n_v, placed=self.placed)
        if step:
            sp = os.path.join(self.dir, self.name + ".stp")
            se.export_step(self.asm, sp)
            out["step"] = sp
        self.bom_lists(out)
        self.coverage(out)
        self.asm.Close(True)
        self.asm = None
        if draft:
            self.draft(asm_path, out)
        with open(os.path.join(self.dir, "bom.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2)
        self.report(out)
        if live:
            # the user wants only the finished assembly on screen, not the start page or helper parts
            try:
                self.asm = se.show_assembly(asm_path, self.dir)
            except Exception as e:
                out["show_error"] = str(e)
        return out

    def build_mini(self, draft, step, live):
        """RO90 Mini RO: native frames + routed piping with library fittings, live in Solid Edge."""
        import ro_mini_piping
        d = self.d

        def log(tag, file, t, note=""):
            self.placed.append(dict(tag=tag, file=file, x=round(t[0], 3), y=round(t[1], 3), z=round(t[2], 3), rx=0, ry=0, rz=0, note=note))
        se.fit_view()
        asm_path = os.path.join(self.dir, self.name + ".asm")
        os.makedirs(self.dir, exist_ok=True)
        if os.path.exists(asm_path):
            # Solid Edge refuses to SaveAs over a top assembly it has had open in this session (share violation, 05-11-2026):
            # move the previous model aside first (kept as *_prev.asm, overwritten each build)
            prev = os.path.join(self.dir, self.name + "_prev.asm")
            try:
                if os.path.exists(prev):
                    os.remove(prev)
                os.replace(asm_path, prev)
                for ext in (".cfg",):
                    if os.path.exists(os.path.splitext(asm_path)[0] + ext):
                        os.replace(os.path.splitext(asm_path)[0] + ext, os.path.splitext(prev)[0] + ext)
            except Exception as ex:
                print("previous top assembly could not be moved aside:", ex)
        se.save_as_retry(self.asm, asm_path)      # give the assembly its folder first (frames save beside it)
        layout = (d.get("layout") or os.environ.get("WTT_LAYOUT") or "compact").lower()
        if d.get("rack"):
            # vessel skid exactly as a WTT vessel-arrangement drawing (chained columns, datasheet vessels)
            import ro_rack_chained
            m = ro_rack_chained.RackRO(self.asm, self.parts, d, log, copy_parts=self.copy_parts)
        elif not d["family"].startswith("RO90"):
            # custom train: full routed skid (manifolds, headers, pump banks, instruments)
            import ro_train_piping
            m = ro_train_piping.TrainRO(self.asm, self.parts, d, log, copy_parts=self.copy_parts)
        elif layout == "compact":
            import ro_mini_compact
            m = ro_mini_compact.MiniROCompact(self.asm, self.parts, d, log, copy_parts=self.copy_parts)
        else:
            m = ro_mini_piping.MiniRO(self.asm, self.parts, d, log, copy_parts=self.copy_parts)
        try:
            info = m.build()
        finally:
            if hasattr(m, "close_open"):
                m.close_open()          # never leave sub-assembly documents (write locks) behind
        se.set_summary(self.asm, title=d["title"], subject=self.project, comments=d["reference"]["note"])
        se.set_custom(self.asm, PROJECT=self.project, CAPACITY_KLD=str(int(round(d["inputs"]["kld"]))),
                      FAMILY=d["family"], GENERATED_BY="wtt-ro-design skill", GENERATED_ON=time.strftime("%Y-%m-%d %H:%M"))
        se.save_as_retry(self.asm, asm_path)
        se.fit_view()
        rng = tuple(self.asm.Range())
        out = dict(assembly=asm_path, size_m=dict(x=round(rng[3] - rng[0], 3), y=round(rng[4] - rng[1], 3), z=round(rng[5] - rng[2], 3)),
                   vessels=info["vessels"], placed=self.placed, todo=info["todo"])
        if step:
            sp_ = os.path.join(self.dir, self.name + ".stp")
            se.export_step(self.asm, sp_)
            out["step"] = sp_
        self.bom_lists(out)
        self.coverage(out)
        if draft:
            self.draft(asm_path, out)
        if not live:
            self.asm.Close(True)
            self.asm = None
        else:
            # the Frame command leaves the assembly in the Frame Design environment with a blank view:
            # close the saved file and reopen it so the user gets a clean assembly window
            try:
                self.asm.Close(True)
            except Exception:
                pass
            self.asm = se.connect().Documents.Open(asm_path)
            try:
                self.asm.Activate()
            except Exception:
                pass
            se.fit_view()
        with open(os.path.join(self.dir, "bom.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2)
        self.report(out)
        return out

    def bom_lists(self, out):
        """out['bom']: every leaf part at any depth (counts); out['bom_top']: the assembly-level BOM
        (one row per distinct top-level part or sub-assembly) with a description from the placement tag."""
        counts, top = {}, {}
        for depth, name, sub, fn in se.walk_occurrences(self.asm):
            base = re.sub(r":\d+$", "", name)
            if not sub:
                counts[base] = counts.get(base, 0) + 1
            if depth == 0:
                key = re.sub(r"\.(par|asm|psm)$", "", base, flags=re.I)     # some occurrence names keep the extension
                top[key] = top.get(key, 0) + 1
        out["bom"] = [dict(part=k, qty=v) for k, v in sorted(counts.items(), key=lambda kv: -kv[1])]
        desc = {}
        for p in self.placed:
            key = os.path.splitext(os.path.basename(p.get("file") or ""))[0]
            if key and key not in desc and p.get("tag") not in (None, "", "ERROR"):
                d_ = re.sub(r"\s+PIPE$", " PIPE", p["tag"])
                desc[key] = (d_ if p.get("tag") else "") + (f" - {p['note']}" if p.get("note") and len(p["note"]) < 40 else "")

        def order(k):
            is_pipe = k.upper().startswith("PIPE")
            return (1 if is_pipe else 0, k.upper())
        out["bom_top"] = [dict(part=k, qty=top[k], desc=desc.get(k, "")) for k in sorted(top, key=order)]

    def coverage(self, out):
        """Instrument check: every instrument row of the RO Standard list vs the placed tags."""
        try:
            import coverage as cov_mod
            cov = cov_mod.instrument_coverage(self.d, out["placed"])
            out["coverage"] = cov
            try:
                out["coverage_xlsx"] = cov_mod.write_xlsx(cov, os.path.join(self.dir, "instrument_check.xlsx"))
            except Exception as ex:
                out["coverage_xlsx_error"] = str(ex)[:120]
            s = cov["summary"]
            if s["missing"] or s["partial"] or s["not_modelled"]:
                out.setdefault("todo", []).append(
                    f"instrument check: {s['ok']} of {s['rows']} list instruments in 3D, {s['missing']} missing, {s['partial']} partial, "
                    f"{s['not_modelled']} not modelled (see instrument_check.xlsx)")
        except Exception as ex:
            out["coverage_error"] = str(ex)[:200]

    def draft(self, asm_path, out):
        """GA drawing (4 views on sheet 1) + BOM sheet with the complete parts list; PDF with both."""
        dft = os.path.join(self.dir, self.name + ".dft")
        pdf = os.path.join(self.dir, self.name + ".pdf")
        try:
            rows = [(r["qty"], r.get("desc", ""), r["part"]) for r in out.get("bom_top") or []]
            info = se.make_draft(asm_path, dft, pdf, views=("top", "front", "right", "dimetric"),
                                 dwg_no=self.name, description=self.d["title"], bom_sheet=True, bom_rows=rows or None)
            out["draft"], out["pdf"] = dft, info.get("pdf") or pdf
            out["bom_pages"], out["bom_extra_sheets"] = info.get("bom_pages", 0), info.get("bom_extra_sheets", 0)
            if info.get("bom_error"):
                out["bom_error"] = info["bom_error"]
                out.setdefault("todo", []).append(f"BOM sheet failed in the drawing: {info['bom_error']}")
            elif info.get("bom_extra_sheets"):
                out.setdefault("todo", []).append(f"BOM does not fit one A3 sheet: {info['bom_extra_sheets']} continuation sheet(s) added")
        except Exception as e:
            out["draft_error"] = str(e)

    def report(self, out):
        d = self.d
        lines = [f"# {d['title']} - 3D build report", "",
                 f"Assembly: {out['assembly']}", f"Overall size (m): {out['size_m']}", f"Vessels placed: {out['vessels']}", ""]
        if out.get("step"):
            lines.append(f"STEP: {out['step']}")
        if out.get("pdf"):
            lines.append(f"GA drawing: {out['pdf']} (sheet 1 views, sheet 2 BOM)")
        if out.get("draft_error"):
            lines.append(f"Draft failed: {out['draft_error']}")
        if out.get("coverage"):
            import coverage as cov_mod
            lines += ["", cov_mod.to_markdown(out["coverage"])]
            if out.get("coverage_xlsx"):
                lines.append(f"\nInstrument check workbook: {out['coverage_xlsx']}")
        lines += ["", "## Placements (metres, rotations in degrees)", "", "| tag | file | x | y | z | rx | ry | rz | note |", "|---|---|---|---|---|---|---|---|---|"]
        for p in out["placed"]:
            lines.append(f"| {p['tag']} | {p['file']} | {p['x']} | {p['y']} | {p['z']} | {p['rx']} | {p['ry']} | {p['rz']} | {p['note']} |")
        lines += ["", "## Parts count", ""]
        for r in out["bom"]:
            lines.append(f"- {r['qty']} x {r['part']}")
        if out.get("todo"):
            lines += ["", "## Still for the designer", ""] + [f"- {t}" for t in out["todo"]]
        lines += ["", f"Note: {d['reference']['note']}"]
        with open(os.path.join(self.dir, "build_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("design")
    ap.add_argument("--out", required=True, help="root folder for generated projects")
    ap.add_argument("--visible", action="store_true")
    ap.add_argument("--no-draft", action="store_true")
    ap.add_argument("--no-step", action="store_true")
    ap.add_argument("--no-copy-parts", action="store_true", help="link library parts on the share instead of copying them")
    ap.add_argument("--hidden", action="store_true", help="run in a hidden Solid Edge and close it afterwards (default: live in the user's session)")
    a = ap.parse_args()
    with open(a.design, encoding="utf-8") as f:
        design = json.load(f)
    t0 = time.time()
    if a.hidden:
        os.environ["WTT_SE_HIDDEN"] = "1"
        se.LIVE = False
    se.connect(visible=not a.hidden)
    try:
        b = Builder(design, a.out, copy_parts=not a.no_copy_parts)
        out = b.build(draft=not a.no_draft, step=not a.no_step, live=not a.hidden)
    finally:
        se.quit_app()
    print(f"built {out['assembly']} in {time.time()-t0:.0f}s; size {out['size_m']} m; {out['vessels']} vessels; {len(out['placed'])} placements")
    for k in ("step", "pdf", "draft_error"):
        if out.get(k):
            print(f"  {k}: {out[k]}")
    print(f"  report: {os.path.join(b.dir, 'build_report.md')}")


if __name__ == "__main__":
    main()
