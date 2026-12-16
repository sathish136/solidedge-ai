"""RO90 Mini RO skid builder: equipment, native Solid Edge frames and routed piping.

Called by se_build.py for the RO90 family (20/60/80/100 KLD).  Works live in the
user's Solid Edge session: every part appears as it is placed.

Layout (metres, skid along +X, Z up):
- vessels along X, `cols` columns across Y (pitch 0.34), `rows` rows up Z (pitch 0.35),
  side ports facing outward (col 1 -> -Y, col 2 -> +Y) exactly like WTT-RO100-090;
- feed-end (-X) and concentrate-end (+X) vertical DN40 manifolds per column with
  groove-pipe stubs + Victaulic couplings to every vessel port, end caps on top;
- HPP (Grundfos CRN, upright) and cartridge filter in the pump bay at -X;
- feed line HPP -> SV -> stage-1 feed manifold; crossover stage-1 concentrate -> stage-2
  feed; reject from stage-2 concentrate manifold through reducer, SV, globe valve and
  rotameter to the skid edge; permeate header DN40 SCH-05 above the rack with hose
  collars and hoses from every vessel end port, SV, rotameter and outlet;
- cartridge filter inlet line with ball valve and inlet adaptor, CF outlet -> SV -> HPP.
Not modelled (designer's work): CIP lines and tank hook-up, dosing, drains, sampling,
control panel, pipe clamps, bolts.
"""
import math
import os
import re

import se_common as se
import se_piping as sp
import se_tanks
from se_piping import X, Y, Z, v_add, v_mul, v_neg

RO = r"PROJECT(2026)\RO90\RO-100-KLD\3D DESIGN"
LIB = r"SE LIBRARIES"
NEW = r"WTT-SE NEW LIBRARY"

ROT_RX90 = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]       # local Y -> world Z (stand upright)
ROT_Z90 = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]        # Rz(+90): local X -> +Y, local Y -> -X
ROT_ZM90 = [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]       # Rz(-90): local X -> -Y, local Y -> +X
ROT_ID = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]


def make_catalog(parts_dir, copy=True):
    c = sp.Catalog(parts_dir, copy)
    c.add("pipe", 50, "PVCU", LIB + r"\SE PIPES\PVC-U PIPES\ASME\PIPE_DN50_PVCU_ASME.par")
    c.add("pipe", 25, "PVCU", LIB + r"\SE PIPES\PVC-U PIPES\ASME\PIPE_DN25_PVCU_ASME.par")
    c.add("pipe", 40, "SS10", LIB + r"\SE PIPES\SS PIPES\SS316L\SCH_10\PIPE_DN40_SS316L_SCH_10.par")
    c.add("pipe", 25, "SS10", LIB + r"\SE PIPES\SS PIPES\SS316L\SCH_10\PIPE_DN25_SS316L_SCH_10.par")
    c.add("pipe", 20, "SS10", LIB + r"\SE PIPES\SS PIPES\SS316L\SCH_10\PIPE_DN20_SS316L_SCH_10.par")
    c.add("elbow", 50, "PVCU", NEW + r"\PVCU\ELBOW\elbow_pvcu_dn50_asme.par")
    c.add("elbow", 40, "SS10", RO + r"\ELBOW_DN40_SR_SCH10_ASME_SS316L.par")
    c.add("elbow", 25, "SS10", RO + r"\ELBOW_DN25_SR_SCH10_ASME_SS316L.par")
    c.add("elbow", 20, "SS10", NEW + r"\SS316L\SCH-10\ELBOW\SHORT RADIUS\ELBOW_ASME_SS316L_SR_SCH-10_DN20.par")
    c.add("tee", 50, "PVCU", NEW + r"\PVCU\TEE\tee_pvc_u_dn50_asme.par")
    c.add("rtee", 50, "PVCU15", RO + r"\reducing_tee_pvc_u_dn50xdn15_asme.par")
    for dn in (8, 20, 25, 40, 50):
        c.add("mta", dn, "SS", LIB + rf"\MTA\SS316L\MTA_DN{dn:02d}_SS316L.par")
    c.add("fta", 50, "PVCU", LIB + r"\FTA\PVCU\ASME\FTA_DN50_PVCU_ASME.par")
    c.add("bv", 50, "PVCU", LIB + r"\BALL VALVE\PVC-U\BALL_VALVE_DN50_PVC_U.par", up=(0.0, 1.0, 0.0))
    c.add("nrv", 40, "PVCU", RO + r"\NRV_PVC_U_DN40_PN10.par")
    # solenoid valve sub-assemblies: ports measured from the valve body through the occurrence matrices
    c.add("sv", 50, "SS", RO + r"\SOLINOID_VALVE_DN50_SS316L.asm", up=(0.0, 1.0, 0.0))
    c.add("sv", 40, "SS", RO + r"\SOLINOID_VALVE_DN40_SS316L.asm", up=(0.0, 1.0, 0.0))
    c.add("sv", 25, "SS", RO + r"\SOLINOID_VALVE_DN25_SS316L.asm", up=(0.0, -1.0, 0.0),
          ports=[dict(c=(-0.05, -0.076, 0), n=(-1.0, 0, 0), r=0.0167), dict(c=(0.05, -0.076, 0), n=(1.0, 0, 0), r=0.0167)])
    c.add("reducer", 40, "25", RO + r"\REDUCER_DN40XDN25_ASME_SCH10_SS316L.par")
    c.add("reducer", 50, "40", NEW + r"\SS316L\SCH-10\REDUCER\REDUCER_ASME_SS316L_SCH10_DN50XDN40.par")
    c.add("endcap", 40, "SS", NEW + r"\SS316L\SCH-10\END CAP\ENDCAP_ASME_SS316L_SCH10_DN40.par")
    c.add("gp", 40, "SS", LIB + r"\GROOVE PIPE\SS316L\DN-40\GP_SS316L_DN40-100MM.par")
    c.add("victaulic", 40, "SS", LIB + r"\VICTAULIC COUPLING\SS316\VICTAULIC_COUPLING_DN40_SS316.par")
    c.add("collar", 25, "SS", RO + r"\permeate_hose_coller_dn25.par")
    c.add("rotameter", 25, "", RO + r"\ROTA METER.par")
    c.add("globe", 25, "SS", NEW + r"\VALVES\GLOBE VALVE\DN25-GLOBE_VALVE-SS316-ASME-CLASS150.par", up=(0.0, 1.0, 0.0))
    # WTT PI-PT assemblies (gauge + transmitter on a DN15 stub); the stub bottom is the mount port
    c.add("pipt", 25, "SCH10", NEW + r"\SS316L\SCH-10\PI-PT\PI-PT(0-25BAR)-SCH10-SS316L.asm",
          ports=[dict(c=(0.0, 0.0, -0.1165), n=(0.0, 0.0, -1.0), r=0.0097)])
    c.add("pipt", 6, "SCH05", NEW + r"\SS316L\SCH-05\PI-PT\PI-PT_SS316L_SCH05_0-6BAR.asm",
          ports=[dict(c=(0.0, -0.0755, 0.0), n=(0.0, -1.0, 0.0), r=0.0097)])
    c.add("bush", 50, "25", r"PROJECT(2026)\RO90\RO-250-KLD\3D-DESIGN\REV-03\BUSH_TYPE_DN50xDN25_ASME.par")
    c.add("vessel", 8, "1E", RO + r"\PV_300PSI_2D6D_RO90_100KLD.par")
    c.add("vessel4", 4, "1E", r"DHIVAKAR\MINI RO-00\RO-20-KLD\RO_END_Port _01.par")
    c.add("hpp", 10, "CRN", RO + r"\CRN10-16_A_FLEXICLAMP_MG132SB_2P_B5_3PH_7_5KW_TBP_6.par",
          ports=[dict(c=(-0.101, 0, 0), n=(-1.0, 0, 0), r=0.0435), dict(c=(0.101, 0, 0), n=(1.0, 0, 0), r=0.0435)])
    c.add("hpp", 3, "CRN", r"PROJECT(2026)\RO90\RO-20-KLD\REV-04(03-09-2025)\CRN3-27_A_P_A_V_HQQV.par",
          ports=[dict(c=(-0.08, 0, 0), n=(-1.0, 0, 0), r=0.03), dict(c=(0.08, 0, 0), n=(1.0, 0, 0), r=0.03)])
    c.add("cf", 50, "PVCU", RO + r"\705622-01.asm",
          ports=[dict(c=(-0.1151, 0.0979, 0), n=(-1.0, 0, 0), r=0.049), dict(c=(0.1162, 0.0978, 0), n=(1.0, 0, 0), r=0.047)])
    # WTT 20" SS316 cartridge filter housings (vertical, base at z=0, flanged in/out at z=0.075 facing +/-Y)
    for flow, rel in ((9, r"PROJECT(2026)\RO90\RO-60-KLD\3D DESIGN\CARTRIDGE FILTER_9M3HR.par"),
                      (13, r"PROJECT(2026)\RO90\RO-100-KLD\3D DESIGN\REV-01\CARTRIDGE FILTER_13M3HR.par"),
                      (20, r"PROJECT(2026)\RO90\RO-250-KLD\3D-DESIGN\REV-03\CARTRIDGE FILTER_20M3HR.par")):
        c.add("cfss", flow, "SS316", rel, ports=[dict(c=(0.0, 0.2585, 0.075), n=(0.0, 1.0, 0.0), r=0.0352),
                                               dict(c=(0.0, -0.2585, 0.075), n=(0.0, -1.0, 0.0), r=0.0352)])
    c.add("section_sq", 50, "SS316", LIB + r"\FRAMES\SQUARE TUBE\SQUARE TUBES _SS316\50x50x3_SQ_TUBE_SS316.par")
    c.add("section_rt", 50, "SS316", LIB + r"\FRAMES\REC TUBES\RECT TUBE_SS316\50x30x3mm_REC_TUBE_SS316.par")
    return c


class MiniRO:
    def __init__(self, asm, parts_dir, design, log, copy_parts=True):
        self.asm = asm
        self.parts = parts_dir
        self.d = design
        self.log = log
        self.cat = make_catalog(parts_dir, copy_parts)
        self.router = sp.Router(asm, self.cat, parts_dir, log)
        self.todo = []
        self.errors = []

    def step(self, name, fn):
        """Run one build step; a failure is logged and reported, not fatal."""
        try:
            return fn()
        except Exception as ex:
            import traceback
            tb = traceback.format_exc().strip().splitlines()
            where = next((l.strip() for l in reversed(tb) if l.strip().startswith("File")), "")
            self.errors.append(f"{name}: {str(ex)[:120]} [{where[-90:]}]")
            self.log("ERROR", name, (0, 0, 0), f"{str(ex)[:80]} {where[-70:]}")
            print(f"STEP FAILED {name}:\n" + "\n".join(tb[-6:]))
            return None

    # ------------------------------------------------------------------ helpers
    def put(self, fit, R, t, tag, note=""):
        return self.router.put(fit.path, R, t, tag, note)

    def frames(self, section_key, segments, tag):
        """Native Solid Edge structural frames along 3D sketch lines (section from the library folder).

        Falls back to generated tube members if the Frame command refuses the path set.
        """
        rel, kw = self.cat.entries[section_key]
        sec_path = se.share_path(rel)
        m = re.search(r"(\d+)x(\d+)x(\d+)", os.path.basename(sec_path), re.IGNORECASE)
        w, h, t = (int(m.group(1)) / 1000, int(m.group(2)) / 1000, int(m.group(3)) / 1000) if m else (0.05, 0.05, 0.003)
        native, generated = 0, 0
        sk = None
        for a, b in segments:
            d = sp.v_sub(b, a)
            L = sp.v_len(d)
            if L < 0.01:
                continue
            try:
                if sk is None:
                    sk = self.asm.Sketches3D.Add()
                line = sk.Lines3D.Add(*a, *b)
                self.asm.StructuralFrames.AddByOrientation(sec_path, "", 1, [line])
                native += 1
                continue
            except Exception:
                pass
            fn = os.path.join(self.parts, f"{'SQT' if w == h else 'RT'}_{int(w*1000)}X{int(h*1000)}X{int(t*1000)}_SS316_L{int(round(L*1000)):04d}.par")
            part = se.make_tube(fn, w, h, t, L, moc="SS316", description="SQUARE TUBE" if w == h else "RECTANGLE TUBE")
            R = sp.rotation_from_pairs(Y, sp.any_perp(Y), sp.v_unit(d), sp.any_perp(sp.v_unit(d)))
            self.router.put(part, R, a, tag, f"L={int(round(L*1000))} mm (generated member)")
            generated += 1
        self.log(tag, os.path.basename(sec_path), (0, 0, 0), f"{native} native Solid Edge frame members, {generated} generated members")

    # ------------------------------------------------------------------ build
    def build(self):
        d = self.d
        stages = d["array"]
        n_v = sum(s["vessels"] for s in stages)
        small = d["membranes"]["size_in"] == 4
        vessel = self.cat.get("vessel4", 4, "1E") if small else self.cat.get("vessel", 8, "1E")
        lo, hi = vessel.info["bbox"]
        half_len = (hi[1] - lo[1]) / 2 if not small else (hi[0] - lo[0]) / 2
        vr = (hi[2] - lo[2]) / 2
        # side ports / end ports in vessel coordinates (8" RO90 vessel: along Y, ports on -X side)
        if not small:
            side = [p for p in vessel.ports if abs(p["n"][0]) > 0.5 and p["r"] < 0.03]
            port_off = abs(side[0]["c"][0]) if side else 0.148
            port_x = sorted({abs(p["c"][1]) for p in side})[-1] if side else 0.597
        else:
            port_off, port_x = 0.085, 0.45
        cols = 2 if n_v >= 4 else 1
        rows = math.ceil(n_v / cols)
        pitch_y, pitch_z = 0.34, 0.35
        y1 = 0.60
        ys = [y1 + i * pitch_y for i in range(cols)]
        z0 = 0.45 + vr
        zs = [z0 + r * pitch_z for r in range(rows)]
        xc = 2.4 if not small else 1.6
        # ---------------- vessels (column 1 ports -Y, column 2 ports +Y)
        vessels = []
        i = 0
        for st in stages:
            for k in range(st["vessels"]):
                col, row = (i % cols, i // cols) if cols > 1 else (0, i)
                # stage 1 fills column 1 first
                col, row = divmod(i, rows)
                R = ROT_Z90 if col == 0 else ROT_ZM90
                if small:
                    R = ROT_ID if col == 0 else [[-1, 0, 0], [0, -1, 0], [0, 0, 1]]
                t = (xc, ys[col], zs[row])
                self.put(vessel, R, t, f"PV S{st['stage']}-{k+1}", f"stage {st['stage']} {st['psi']} PSI 1E")
                sgn = -1 if col == 0 else 1          # port side direction (world Y)
                vessels.append(dict(stage=st["stage"], col=col, row=row, x=xc, y=ys[col], z=zs[row], sgn=sgn,
                                    port_y=ys[col] + sgn * port_off, ports_x=(xc - port_x, xc + port_x),
                                    ends_x=(xc - half_len, xc + half_len)))
                i += 1
        z_top = zs[-1] + vr
        # ---------------- native frames (rack + base + pump bay)
        yf, yb = ys[0] - port_off - 0.12 - 0.16, ys[-1] + port_off + 0.12 + 0.16
        xr0, xr1 = xc - half_len - 0.12, xc + half_len + 0.12
        x_pump = xr0 - 0.75
        x_cf = x_pump - 0.75
        x_in = x_cf - 0.55
        x0 = x_cf - 0.35
        zt = z_top + 0.03
        seg = []
        for x in (xr0, xc, xr1):
            for y in (yf, yb):
                seg.append(((x, y, 0.025), (x, y, zt)))
        for y in (yf, yb):
            seg.append(((x0, y, 0.025), (xr1, y, 0.025)))
            for z in zs:
                seg.append(((xr0, y, z - vr - 0.04), (xr1, y, z - vr - 0.04)))
            seg.append(((xr0, y, zt), (xr1, y, zt)))
        for x in (x0, xr0, xr1):
            seg.append(((x, yf, 0.025), (x, yb, 0.025)))
        self.frames(("section_sq", 50, "SS316"), seg, "FRAME 50x50x3")
        cross = []
        for z in zs:
            for x in (xc - 0.45, xc + 0.45):
                cross.append(((x, yf, z - vr - 0.04), (x, yb, z - vr - 0.04)))
        for x in (x_pump - 0.25, x_pump + 0.25, x_cf - 0.25, x_cf + 0.25):
            cross.append(((x, yf, 0.025), (x, yb, 0.025)))
        self.frames(("section_rt", 50, "SS316"), cross, "CROSS 50x30x3")

        # ---------------- pump bay equipment
        yp = ys[0] - port_off - 0.12          # pump/filter on the stage-1 manifold plane
        hpp = self.cat.get("hpp", 3 if small else 10, "CRN")
        hlo, hhi = hpp.info["bbox"]
        t_hpp = (x_pump, yp, -hlo[1])          # base on the skid floor (local Y -> world Z)
        self.put(hpp, ROT_RX90, t_hpp, "HPP", d["pumps"]["hpp"].get("model", ""))
        hpp_suction = v_add(t_hpp, sp.apply(ROT_RX90, hpp.ports[0]["c"]))
        hpp_disch = v_add(t_hpp, sp.apply(ROT_RX90, hpp.ports[1]["c"]))
        cf = self.cat.get("cf", 50, "PVCU")
        clo, chi = cf.info["bbox"]
        t_cf = (x_cf, yp, 0.35 - clo[1])
        self.put(cf, ROT_RX90, t_cf, "CARTRIDGE FILTER", d["prefilter"]["type"])
        cf_in = v_add(t_cf, sp.apply(ROT_RX90, cf.ports[0]["c"]))
        cf_out = v_add(t_cf, sp.apply(ROT_RX90, cf.ports[1]["c"]))
        liters = d["cip"]["tank_liters"]
        dia = (4 * liters / 1000.0 / (math.pi * 1.2)) ** (1 / 3)

        def cip_tank():
            cip = se_tanks.make_tank(os.path.join(self.parts, f"CIP_TANK_{liters}L_LLDPE.par"), liters, "cip", dia=dia, height=1.2 * dia)
            se_tanks.colour(self.router.asm, self.router.put(cip, ROT_RX90, (x_cf, yb + dia / 2 + 0.15, 0.0), "CIP TANK", f"{liters} L LLDPE"), "cip")
        self.step("CIP tank", cip_tank)

        # ---------------- piping
        r = self.router
        pvc50 = dict(pipe=self.cat.get("pipe", 50, "PVCU").path, elbow=self.cat.get("elbow", 50, "PVCU"), od=0.0603)
        pvc25 = dict(pipe=self.cat.get("pipe", 25, "PVCU").path, elbow=None, od=0.0334)
        ss40 = dict(pipe=self.cat.get("pipe", 40, "SS10").path, elbow=self.cat.get("elbow", 40, "SS10"), od=0.0483)
        ss25 = dict(pipe=self.cat.get("pipe", 25, "SS10").path, elbow=self.cat.get("elbow", 25, "SS10"), od=0.0334)
        pipt25, pipt6 = self.cat.get("pipt", 25, "SCH10"), self.cat.get("pipt", 6, "SCH05")
        tee50, bush5025 = self.cat.get("tee", 50, "PVCU"), self.cat.get("bush", 50, "25")
        mta40, mta50, mta25 = self.cat.get("mta", 40, "SS"), self.cat.get("mta", 50, "SS"), self.cat.get("mta", 25, "SS")
        sv50, sv40, sv25 = self.cat.get("sv", 50, "SS"), self.cat.get("sv", 40, "SS"), self.cat.get("sv", 25, "SS")
        endcap, gp, vic = self.cat.get("endcap", 40, "SS"), self.cat.get("gp", 40, "SS"), self.cat.get("victaulic", 40, "SS")
        collar, rota, globe = self.cat.get("collar", 25, "SS"), self.cat.get("rotameter", 25, ""), self.cat.get("globe", 25, "SS")
        red4025, red5040 = self.cat.get("reducer", 40, "25"), self.cat.get("reducer", 50, "40")
        fta50, bv50 = self.cat.get("fta", 50, "PVCU"), self.cat.get("bv", 50, "PVCU")
        man_off = port_off + 0.12                 # manifold centreline distance from vessel axis

        def vessel_stubs(col, end_idx):
            """Groove-pipe stub + Victaulic coupling from each vessel port of a column to the manifold."""
            for v in vessels:
                if v["col"] != col:
                    continue
                px = v["ports_x"][end_idx]
                p_port = (px, v["port_y"], v["z"])
                d_out = (0, v["sgn"], 0)                       # from port outward to manifold
                a, b = vic.pair()
                R = sp.rotation_from_pairs(a["n"], sp.any_perp(a["n"]), v_neg(d_out), Z)
                t = sp.v_sub(p_port, sp.apply(R, a["c"]))
                r.put(vic.path, R, t, "VICTAULIC DN40", "vessel port coupling")
                p2 = v_add(sp.apply(R, b["c"]), t)
                a2, b2 = gp.pair()
                R2 = sp.rotation_from_pairs(a2["n"], sp.any_perp(a2["n"]), v_neg(d_out), Z)
                t2 = sp.v_sub(p2, sp.apply(R2, a2["c"]))
                r.put(gp.path, R2, t2, "GP STUB DN40", "welded to manifold")

        def manifold_points(col, end_idx, from_bottom=True):
            v0 = [v for v in vessels if v["col"] == col][0]
            x = v0["ports_x"][end_idx]
            y = ys[col] + v0["sgn"] * man_off
            zb, ztop = zs[0] - 0.08, zs[-1] + 0.08
            return x, y, zb, ztop

        # stage-1 feed manifold (-X end of column 1) fed from the HPP: rise to 350 mm, run along the
        # manifold plane, then up the manifold
        x1, ym1, zb, ztop = manifold_points(0, 0)
        z_run = 0.35
        feed_pts = [hpp_disch, (hpp_disch[0] + 0.15, hpp_disch[1], hpp_disch[2]), (hpp_disch[0] + 0.15, hpp_disch[1], z_run),
                    (x1, hpp_disch[1], z_run), (x1, ym1, z_run), (x1, ym1, ztop)]
        inline = {0: [(0.05, red5040, "REDUCER DN50x40")],
                  2: [(0.12, ("terminal", pipt25, Z), "PI/PT-302 0-25 bar"), (0.30, mta40, "MTA DN40"), (0.35, sv40, "SV-303 FEED AFTER HPP DN40"), (0.47, mta40, "MTA DN40")]}
        self.step("feed line", lambda: r.route(ss40, feed_pts, "FEED DN40 SS316", inline=inline, end=endcap))
        self.step("stage-1 feed stubs", lambda: vessel_stubs(0, 0))
        # column-1 concentrate (+X end) -> crossover -> column-2 feed manifold
        if cols > 1:
            x2, ym1b, zb1, zt1 = manifold_points(0, 1)
            x3, ym2, zb2, zt2 = manifold_points(1, 1)
            pts = [(x2, ym1b, zb1), (x2, ym1b, zt1), (x2 + 0.30, ym1b, zt1), (x2 + 0.30, ym2, zt1), (x3, ym2, zt1), (x3, ym2, zb2)]
            self.step("crossover", lambda: r.route(ss40, pts, "STAGE 1 CONC / STAGE 2 FEED DN40", start=endcap, end=endcap))
            self.step("stage-1 conc stubs", lambda: vessel_stubs(0, 1))
            self.step("stage-2 feed stubs", lambda: vessel_stubs(1, 1))
            # stage-2 concentrate (-X end of column 2) -> reject line: along the rack at 1.0 m, reducer to
            # DN25, solenoid + globe valve, then down past a vertical rotameter to the skid edge at 350 mm
            # the manifold spans all rows (end cap on top, reject leaves from the bottom); a welded stub
            # between rows 1 and 2 feeds the concentrate recirculation line back to the HPP suction
            x4, ym2b, zb3, zt3 = manifold_points(1, 0)
            x_drop = x_cf - 0.15                     # reject drops beside the cartridge filter; recirculation drops near the pump
            z_rc = zs[0] + 0.17
            p_a = (x4, ym2b, zt3)
            p_b = (x4, ym2b, zb3)
            p_c = (x4 - 0.30, ym2b, zb3)            # DN40 -> DN25 reducer sits here
            p_d = (x_drop, ym2b, zb3)
            p_e = (x_drop, ym2b, 1.0)                # vertical run: rotameter reads upward flow
            p_f = (x0, ym2b, 1.0)
            rc = {}
            self.step("stage-2 conc", lambda: rc.update(r.route(ss40, [p_a, p_b, p_c], "STAGE 2 CONC DN40", start=endcap, end=red4025,
                                                                 inline={0: [(zt3 - z_rc, ("stub", gp, (-1.0, 0.0, 0.0), 0.1), "RECIRC STUB DN40")]})))
            self.step("reject line", lambda: r.route(ss25, [p_c, p_d, p_e, p_f], "REJECT DN25", end=mta25,
                                                     inline={0: [(0.15, mta25, "MTA DN25"), (0.21, sv25, "SV-305 REJECT DN25"), (0.31, mta25, "MTA DN25"),
                                                                 (0.55, globe, "GV-301 REJECT CONTROL DN25")],
                                                             1: [(0.12, rota, "RM-302 REJECT 0-0.7 m3/h")],
                                                             2: [(0.25, ("terminal", pipt25, Z), "PI/PT-303 REJECT 0-25 bar")]}))
            self.step("stage-2 conc stubs", lambda: vessel_stubs(1, 0))
            # concentrate recirculation DN25: stub -> reducer -> MTA/SV-306/MTA -> along the rack -> down past
            # RM-301 -> into a PVC-U tee on the HPP suction line (bush reducer DN50x25)
            def recirculation():
                if "RECIRC STUB DN40" not in rc:
                    raise RuntimeError("recirculation stub not placed")
                s_out, s_dir = rc["RECIRC STUB DN40"]
                x_rc = x_pump - 0.30
                p0 = s_out
                p1 = (x_rc, s_out[1], s_out[2])
                p2 = (x_rc, s_out[1], hpp_suction[2] + 0.12)
                r.route(ss25, [p0, p1, p2], "RECIRCULATION DN25", start=red4025,
                        inline={0: [(0.20, mta25, "MTA DN25"), (0.26, sv25, "SV-306 RECIRCULATION DN25"), (0.36, mta25, "MTA DN25")],
                                1: [(0.12, rota, "RM-301 RECIRCULATION 0-4 m3/h")]})
                self.recirc_tee = (x_rc, p2)
            self.recirc_tee = None
            self.step("recirculation line", recirculation)
        # permeate header DN40 above the rack, hose collars + hoses from every vessel end
        yh = (ys[0] + ys[-1]) / 2
        zh = z_top + 0.12
        xh0, xh1 = vessels[0]["ends_x"][0] - 0.35, vessels[0]["ends_x"][1] + 0.35
        collars = []
        for v in vessels:
            for end_idx in (0, 1):
                xe = v["ends_x"][end_idx] + (-0.12 if end_idx == 0 else 0.12)
                collars.append(((xh1 - xe), ("terminal", collar, v_neg(Z)), f"HOSE COLLAR DN25 (PV r{v['row']+1}c{v['col']+1})"))
        # header runs from the +X end cap to the -X end, then drops in the pump bay through a vertical
        # rotameter and leaves at the skid edge at 450 mm
        x_pdrop = x_cf - 0.15
        q_a, q_b, q_c = (xh1, yh, zh), (x_pdrop, yh, zh), (x_pdrop, yh, 0.45)
        q_d = (x0, yh, 0.45)
        self.step("permeate header", lambda: r.route(ss40, [q_a, q_b, (x_pdrop, yh, zh - 0.25)], "PERMEATE HEADER DN40 SCH05", start=endcap, end=red4025,
                                                     inline={0: collars}))
        self.step("permeate outlet", lambda: r.route(ss25, [(x_pdrop, yh, zh - 0.25), q_c, q_d], "PERMEATE OUTLET DN25", end=mta25,
                                                     inline={0: [(0.05, mta25, "MTA DN25"), (0.11, sv25, "SV-307 PERMEATE DN25"), (0.21, mta25, "MTA DN25"),
                                                                 (0.45, rota, "RM-303 PERMEATE 0-6 m3/h")],
                                                             1: [(0.30, ("terminal", pipt6, Z), "PI/PT-304 PERMEATE 0-6 bar")]}))
        hose = self.cat.get("pipe", 25, "PVCU").path

        def hoses():
            for v in vessels:
                for end_idx in (0, 1):
                    xe = v["ends_x"][end_idx]
                    sgn = -1 if end_idx == 0 else 1
                    p0 = (xe, v["y"], v["z"])
                    p1 = (xe + sgn * 0.12, v["y"], v["z"])
                    p2 = (xe + sgn * 0.12, v["y"], zh - 0.16)
                    p3 = (xe + sgn * 0.12, yh, zh - 0.085)   # hose barb of the collar hanging below the header
                    r.pipe(hose, p0, p1, "HOSE DN25", "flexible hose (straight placeholder)")
                    r.pipe(hose, p1, p2, "HOSE DN25", "flexible hose (straight placeholder)")
                    r.pipe(hose, p2, p3, "HOSE DN25", "flexible hose (straight placeholder)")
        self.step("permeate hoses", hoses)
        # feed inlet -> ball valve -> PT-301 -> cartridge filter; CF outlet -> SV-301 -> HPP suction
        in_pts = [(x_in, cf_in[1], cf_in[2]), cf_in]
        self.step("feed inlet", lambda: r.route(pvc50, in_pts, "RO FEED INLET DN50 PVC-U", start=fta50,
                                              inline={0: [(0.12, bv50, "BV-301 INLET DN50"), (0.36, ("terminal", pipt6, Z), "PI/PT-301 FEED 0-6 bar")]}))
        suc_pts = [cf_out, (cf_out[0] + 0.25, cf_out[1], cf_out[2]), (cf_out[0] + 0.25, cf_out[1], hpp_suction[2]), hpp_suction]
        suc_inline = {2: [(0.05, mta50, "MTA DN50"), (0.11, sv50, "SV-301 FEED BEFORE HPP DN50"), (0.25, mta50, "MTA DN50")]}
        tee_out = {}
        if self.recirc_tee:
            x_rc = self.recirc_tee[0]
            suc_inline[2].append((x_rc - (cf_out[0] + 0.25), ("tee", tee50, Z, None), "TEE DN50 RECIRC RETURN"))
        self.step("HPP suction", lambda: tee_out.update(r.route(pvc50, suc_pts, "HPP SUCTION DN50 PVC-U", inline=suc_inline, end=fta50)))

        def recirc_return():
            if "TEE DN50 RECIRC RETURN" not in tee_out:
                raise RuntimeError("suction tee not placed")
            b_out, b_dir = tee_out["TEE DN50 RECIRC RETURN"]
            top = self.recirc_tee[1]
            r.route(pvc25, [b_out, (b_out[0], b_out[1], top[2])], "RECIRC RETURN DN25 PVC-U", start=bush5025)
        if self.recirc_tee:
            self.step("recirculation return", recirc_return)
        self.todo = ["CIP feed / CIP return lines and CIP tank hook-up (SV-302/304/308)",
                     "pH sensors (pH-301/302) and sampling valves", "dosing pumps, tanks and hoses", "drain lines (DN15)",
                     "control panel, rotameter panel, pipe clamps, fasteners",
                     "replace straight hose placeholders with routed hoses", "replace CIP tank placeholder with WTT tank model"]
        if self.errors:
            self.todo = [f"FAILED STEP (needs fixing in the script): {e}" for e in self.errors] + self.todo
        return dict(vessels=len(vessels), rows=rows, cols=cols, skid=dict(x0=x0, x1=xr1, y0=yf, y1=yb, z_top=z_top), todo=self.todo)
