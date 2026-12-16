"""Compact Mini RO skid layout (the agent's own arrangement, not the WTT reference).

Pump bay sits BESIDE the vessel rack instead of in front of it, so the skid is roughly
2.3 x 1.5 x 1.6 m for 6 x 8" 1E vessels (3 high x 2 wide):

    y (skid width)
    ^  1.52  back rail
    |  1.32  pump bay: cartridge filter (x 0.60), HPP (x 1.25)
    |  1.00  back manifolds (stage-1 feed at -X end, stage-1 concentrate at +X end)
    |  0.73  vessel column 2 (stage 1)   ports face +Y
    |  0.39  vessel column 1 (stage 2)   ports face -Y
    |  0.09  front manifolds (stage-2 feed at +X end, stage-2 concentrate at -X end)
    |  0.025 front rail
    +--------------------------------------------------> x (skid length 0 .. 2.3)
           0.40           1.00           1.60      2.0 CIP tank

Flow: inlet (x=0 edge) -> BV -> PI/PT -> CF -> SV -> HPP -> reducer -> PI/PT -> SV -> stage-1 feed
manifold (back, -X end) -> vessels col 2 -> concentrate manifold (back, +X end) -> over the top ->
stage-2 feed manifold (front, +X end) -> vessels col 1 -> concentrate manifold (front, -X end) ->
reducer -> SV -> globe -> rotameter -> reject out at x=0.  Recirculation stub on the stage-2
concentrate manifold -> SV -> rotameter -> PVC-U tee on the HPP suction.  Permeate header over
the rack -> SV -> rotameter -> PI/PT -> out at x=0.
"""
import math
import os

import se_common as se
import se_piping as sp
import se_tanks
from se_piping import Z, v_add, v_neg
import ro_mini_piping as base


class MiniROCompact(base.MiniRO):
    def build(self):
        d = self.d
        r = self.router
        stages = d["array"]
        n_v = sum(s["vessels"] for s in stages)
        small = d["membranes"]["size_in"] == 4
        vessel = self.cat.get("vessel4", 4, "1E") if small else self.cat.get("vessel", 8, "1E")
        lo, hi = vessel.info["bbox"]
        half_len = (hi[1] - lo[1]) / 2 if not small else (hi[0] - lo[0]) / 2
        vr = (hi[2] - lo[2]) / 2
        if not small:
            side = [p for p in vessel.ports if abs(p["n"][0]) > 0.5 and p["r"] < 0.03]
            port_off = abs(side[0]["c"][0]) if side else 0.148
            port_x = sorted({abs(p["c"][1]) for p in side})[-1] if side else 0.597
        else:
            port_off, port_x = 0.085, 0.45
        cols = 2 if n_v >= 4 else 1
        rows = math.ceil(n_v / cols)
        pitch_y, pitch_z = 0.34, 0.35
        man_off = port_off + 0.12                      # manifold centreline from vessel axis
        yf = 0.025                                     # front rail centreline
        y1 = yf + 0.10 + man_off                       # column 1 axis
        ys = [y1 + i * pitch_y for i in range(cols)]
        ym_front = ys[0] - man_off
        ym_back = ys[-1] + man_off
        y_rack = ym_back + 0.08                        # rack back rail
        y_bay = y_rack + 0.26                          # pump / filter centreline
        yb = y_bay + 0.20                              # back rail
        z0 = 0.45 + vr
        zs = [z0 + k * pitch_z for k in range(rows)]
        z_top = zs[-1] + vr
        xc = 1.0
        x_cf, x_pump = 0.70, 1.45
        x_tank = 2.0
        x0, x1 = 0.0, 2.3
        # ---------------- vessels: stage 1 in column 2 (back, near the pump), stage 2 in column 1 (front)
        vessels = []
        order = []
        for st in stages:
            order += [st] * st["vessels"]
        for i, st in enumerate(order):
            col_logical, row = divmod(i, rows)
            col = (cols - 1 - col_logical) if cols > 1 else 0     # stage 1 -> back column
            R = base.ROT_Z90 if col == 0 else base.ROT_ZM90
            if small:
                R = base.ROT_ID if col == 0 else [[-1, 0, 0], [0, -1, 0], [0, 0, 1]]
            t = (xc, ys[col], zs[row])
            self.put(vessel, R, t, f"PV S{st['stage']}-{row+1}", f"stage {st['stage']} {st['psi']} PSI 1E")
            sgn = -1 if col == 0 else 1
            vessels.append(dict(stage=st["stage"], col=col, row=row, x=xc, y=ys[col], z=zs[row], sgn=sgn,
                                port_y=ys[col] + sgn * port_off, ports_x=(xc - port_x, xc + port_x),
                                ends_x=(xc - half_len, xc + half_len)))
        # ---------------- frames
        zt = z_top + 0.03
        seg = []
        for x in (0.2, xc, 1.8):
            for y in (yf, y_rack):
                seg.append(((x, y, 0.025), (x, y, zt)))
        for y in (yf, y_rack):
            for z in zs:
                seg.append(((0.2, y, z - vr - 0.04), (1.8, y, z - vr - 0.04)))
            seg.append(((0.2, y, zt), (1.8, y, zt)))
        for y in (yf, y_rack, yb):
            seg.append(((x0 + 0.025, y, 0.025), (x1 - 0.025, y, 0.025)))
        for x in (x0 + 0.025, x1 - 0.025):
            seg.append(((x, yf, 0.025), (x, yb, 0.025)))
        self.step("frame 50x50", lambda: self.frames(("section_sq", 50, "SS316"), seg, "FRAME 50x50x3"))
        cross = []
        for z in zs:
            for x in (xc - 0.45, xc + 0.45):
                cross.append(((x, yf, z - vr - 0.04), (y_rack and x, y_rack, z - vr - 0.04)))
        for x in (0.2, 0.45, 0.75, 1.0, 1.5, 1.8, 2.15):
            cross.append(((x, yf, 0.025), (x, yb, 0.025)))
        self.step("cross members", lambda: self.frames(("section_rt", 50, "SS316"), cross, "CROSS 50x30x3"))
        # ---------------- pump bay equipment
        hpp = self.cat.get("hpp", 3 if small else 10, "CRN")
        hlo, hhi = hpp.info["bbox"]
        t_hpp = (x_pump, y_bay, -hlo[1])
        self.put(hpp, base.ROT_RX90, t_hpp, "HPP", d["pumps"]["hpp"].get("model", ""))
        hpp_suction = v_add(t_hpp, sp.apply(base.ROT_RX90, hpp.ports[0]["c"]))
        hpp_disch = v_add(t_hpp, sp.apply(base.ROT_RX90, hpp.ports[1]["c"]))
        # WTT 20" SS316 housing standing on the base rail top (z=0.05); rotated so the inlet faces -X
        # (skid edge) and the outlet faces +X (towards the HPP)
        flow = d["process"].get("hpp_flow_m3h", 8.0)
        cf = self.cat.get("cfss", 9 if flow <= 9 else (13 if flow <= 13 else 20), "SS316")
        t_cf = (x_cf, y_bay, 0.05)
        self.put(cf, base.ROT_Z90, t_cf, "CARTRIDGE FILTER", f"20in SS316 housing, {d['prefilter']['type']}")
        cf_in = v_add(t_cf, sp.apply(base.ROT_Z90, cf.ports[0]["c"]))
        cf_out = v_add(t_cf, sp.apply(base.ROT_Z90, cf.ports[1]["c"]))
        liters = d["cip"]["tank_liters"]
        dia = 0.46
        h_tank = liters / 1000.0 / (math.pi * dia * dia / 4)

        def cip_tank():
            cip = se_tanks.make_tank(os.path.join(self.parts, f"CIP_TANK_{liters}L_LLDPE_SLIM.par"), liters, "cip", dia=dia, height=h_tank)
            se_tanks.colour(self.router.asm, self.router.put(cip, base.ROT_RX90, (x_tank, y_bay - 0.05, 0.05), "CIP TANK", f"{liters} L LLDPE"), "cip")
        self.step("CIP tank", cip_tank)
        # ---------------- piping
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

        def vessel_stubs(col, end_idx):
            for v in vessels:
                if v["col"] != col:
                    continue
                p_port = (v["ports_x"][end_idx], v["port_y"], v["z"])
                d_out = (0, v["sgn"], 0)
                a, b = vic.pair()
                R = sp.rotation_from_pairs(a["n"], sp.any_perp(a["n"]), v_neg(d_out), Z)
                t = sp.v_sub(p_port, sp.apply(R, a["c"]))
                r.put(vic.path, R, t, "VICTAULIC DN40", "vessel port coupling")
                p2 = v_add(sp.apply(R, b["c"]), t)
                a2, b2 = gp.pair()
                R2 = sp.rotation_from_pairs(a2["n"], sp.any_perp(a2["n"]), v_neg(d_out), Z)
                t2 = sp.v_sub(p2, sp.apply(R2, a2["c"]))
                r.put(gp.path, R2, t2, "GP STUB DN40", "welded to manifold")

        back_col, front_col = (cols - 1, 0)
        xm0, xm1 = xc - port_x, xc + port_x          # manifold x at the -X / +X vessel ports
        zb, ztop = zs[0] - 0.08, zs[-1] + 0.08
        y_feedrun = ym_back + 0.12                      # feed run between back manifold plane and the bay
        # feed: HPP discharge -> rise -> along y_feedrun -> stage-1 feed manifold (back, -X end)
        feed_pts = [hpp_disch, (hpp_disch[0] + 0.12, hpp_disch[1], hpp_disch[2]), (hpp_disch[0] + 0.12, hpp_disch[1], 0.55),
                    (hpp_disch[0] + 0.12, y_feedrun, 0.55), (xm0, y_feedrun, 0.55), (xm0, ym_back, 0.55), (xm0, ym_back, ztop)]
        self.step("feed line", lambda: r.route(ss40, feed_pts, "FEED DN40 SS316", end=endcap,
                                               inline={0: [(0.04, red5040, "REDUCER DN50x40")],
                                                       3: [(0.12, ("terminal", pipt25, Z), "PI/PT-302 0-25 bar"), (0.32, mta40, "MTA DN40"),
                                                           (0.37, sv40, "SV-303 FEED AFTER HPP DN40"), (0.49, mta40, "MTA DN40")]}))
        self.step("stage-1 feed stubs", lambda: vessel_stubs(back_col, 0))
        if cols > 1:
            # stage-1 concentrate (back, +X end) -> over the top -> stage-2 feed manifold (front, +X end)
            pts = [(xm1, ym_back, zb), (xm1, ym_back, ztop), (xm1 + 0.25, ym_back, ztop), (xm1 + 0.25, ym_front, ztop), (xm1, ym_front, ztop), (xm1, ym_front, zb)]
            self.step("crossover", lambda: r.route(ss40, pts, "STAGE 1 CONC / STAGE 2 FEED DN40", start=endcap, end=endcap))
            self.step("stage-1 conc stubs", lambda: vessel_stubs(back_col, 1))
            self.step("stage-2 feed stubs", lambda: vessel_stubs(front_col, 1))
            # stage-2 concentrate (front, -X end): end cap on top, recirculation stub, reject from the bottom
            z_rc = zs[0] + 0.17
            x_rej = 0.25
            rc = {}
            p_a, p_b, p_c = (xm0, ym_front, ztop), (xm0, ym_front, zb), (x_rej, ym_front, zb)
            self.step("stage-2 conc", lambda: rc.update(r.route(ss40, [p_a, p_b, p_c], "STAGE 2 CONC DN40", start=endcap, end=red4025,
                                                                 inline={0: [(ztop - z_rc, ("stub", gp, (-1.0, 0.0, 0.0), 0.1), "RECIRC STUB DN40")]})))
            # reject DN25: along the -X end (+Y direction) with valves, up through rotameter, out at x=0
            rej_pts = [p_c, (x_rej, ym_front + 0.85, zb), (x_rej, ym_front + 0.85, 1.0), (x0, ym_front + 0.85, 1.0)]
            self.step("reject line", lambda: r.route(ss25, rej_pts, "REJECT DN25", end=mta25,
                                                     inline={0: [(0.12, mta25, "MTA DN25"), (0.18, sv25, "SV-305 REJECT DN25"), (0.28, mta25, "MTA DN25"),
                                                                 (0.50, globe, "GV-301 REJECT CONTROL DN25"), (0.72, ("terminal", pipt25, Z), "PI/PT-303 REJECT 0-25 bar")],
                                                             1: [(0.10, rota, "RM-302 REJECT 0-0.7 m3/h")]}))
            self.step("stage-2 conc stubs", lambda: vessel_stubs(front_col, 0))
            self.recirc_tee = None

            def recirculation():
                if "RECIRC STUB DN40" not in rc:
                    raise RuntimeError("recirculation stub not placed")
                s_out, s_dir = rc["RECIRC STUB DN40"]
                x_rc = 0.12
                x_tee = (x_cf + x_pump) / 2
                y_mid = ym_back + 0.12
                pts2 = [s_out, (x_rc, s_out[1], s_out[2]), (x_rc, y_mid, s_out[2]), (x_tee, y_mid, s_out[2]),
                        (x_tee, y_bay, s_out[2]), (x_tee, y_bay, hpp_suction[2] + 0.14)]
                r.route(ss25, pts2, "RECIRCULATION DN25", start=red4025,
                        inline={1: [(0.20, mta25, "MTA DN25"), (0.26, sv25, "SV-306 RECIRCULATION DN25"), (0.36, mta25, "MTA DN25")],
                                4: [(0.10, rota, "RM-301 RECIRCULATION 0-4 m3/h")]})
                self.recirc_tee = (x_tee, pts2[-1])
            self.step("recirculation line", recirculation)
        # permeate header above the rack -> down at the -X end -> out at x=0
        yh = (ys[0] + ys[-1]) / 2
        zh = z_top + 0.12
        xh1 = vessels[0]["ends_x"][1] + 0.3
        x_pdrop = 0.12
        collars = []
        for v in vessels:
            for end_idx in (0, 1):
                xe = v["ends_x"][end_idx] + (-0.12 if end_idx == 0 else 0.12)
                collars.append(((xh1 - xe), ("terminal", collar, v_neg(Z)), f"HOSE COLLAR DN25 (PV r{v['row']+1}c{v['col']+1})"))
        q_a, q_b, q_c = (xh1, yh, zh), (x_pdrop, yh, zh), (x_pdrop, yh, zh - 0.25)
        self.step("permeate header", lambda: r.route(ss40, [q_a, q_b, q_c], "PERMEATE HEADER DN40 SCH05", start=endcap, end=red4025, inline={0: collars}))
        self.step("permeate outlet", lambda: r.route(ss25, [q_c, (x_pdrop, yh, 0.45), (x0, yh, 0.45)], "PERMEATE OUTLET DN25", end=mta25,
                                                     inline={0: [(0.05, mta25, "MTA DN25"), (0.11, sv25, "SV-307 PERMEATE DN25"), (0.21, mta25, "MTA DN25"),
                                                                 (0.45, rota, "RM-303 PERMEATE 0-6 m3/h"), (0.82, ("terminal", pipt6, (0.0, -1.0, 0.0)), "PI/PT-304 PERMEATE 0-6 bar")]}))
        hose = self.cat.get("pipe", 25, "PVCU").path

        def hoses():
            for v in vessels:
                for end_idx in (0, 1):
                    xe = v["ends_x"][end_idx]
                    sgn = -1 if end_idx == 0 else 1
                    p0 = (xe, v["y"], v["z"])
                    p1 = (xe + sgn * 0.12, v["y"], v["z"])
                    p2 = (xe + sgn * 0.12, v["y"], zh - 0.16)
                    p3 = (xe + sgn * 0.12, yh, zh - 0.085)
                    r.pipe(hose, p0, p1, "HOSE DN25", "flexible hose (straight placeholder)")
                    r.pipe(hose, p1, p2, "HOSE DN25", "flexible hose (straight placeholder)")
                    r.pipe(hose, p2, p3, "HOSE DN25", "flexible hose (straight placeholder)")
        self.step("permeate hoses", hoses)
        # inlet at the x=0 edge -> BV -> PI/PT -> CF; CF -> SV -> HPP suction (with recirculation tee)
        self.step("feed inlet", lambda: r.route(pvc50, [(x0, cf_in[1], cf_in[2]), cf_in], "RO FEED INLET DN50 PVC-U", start=fta50,
                                              inline={0: [(0.10, bv50, "BV-301 INLET DN50"), (0.37, ("terminal", pipt6, Z), "PI/PT-301 FEED 0-6 bar")]}))
        suc_pts = [cf_out, (cf_out[0] + 0.07, cf_out[1], cf_out[2]), (cf_out[0] + 0.07, cf_out[1], hpp_suction[2]), hpp_suction]
        suc_inline = {2: [(0.03, mta50, "MTA DN50"), (0.09, sv50, "SV-301 FEED BEFORE HPP DN50"), (0.23, mta50, "MTA DN50")]}
        tee_out = {}
        if getattr(self, "recirc_tee", None):
            x_tee = self.recirc_tee[0]
            suc_inline[2].append((x_tee - (cf_out[0] + 0.07), ("tee", tee50, Z, None), "TEE DN50 RECIRC RETURN"))
        self.step("HPP suction", lambda: tee_out.update(r.route(pvc50, suc_pts, "HPP SUCTION DN50 PVC-U", inline=suc_inline, end=fta50)))

        def recirc_return():
            if "TEE DN50 RECIRC RETURN" not in tee_out:
                raise RuntimeError("suction tee not placed")
            b_out, b_dir = tee_out["TEE DN50 RECIRC RETURN"]
            top = self.recirc_tee[1]
            r.route(pvc25, [b_out, (b_out[0], b_out[1], top[2])], "RECIRC RETURN DN25 PVC-U", start=bush5025)
        if getattr(self, "recirc_tee", None):
            self.step("recirculation return", recirc_return)
        self.todo = ["CIP feed / CIP return lines and CIP tank hook-up (SV-302/304/308)",
                     "pH sensors (pH-301/302) and sampling valves", "dosing pumps, tanks and hoses", "drain lines (DN15)",
                     "control panel, rotameter panel, pipe clamps, fasteners",
                     "replace straight hose placeholders with routed hoses", "replace CIP tank placeholder with WTT tank model"]
        if self.errors:
            self.todo = [f"FAILED STEP (needs fixing in the script): {e}" for e in self.errors] + self.todo
        return dict(vessels=len(vessels), rows=rows, cols=cols, skid=dict(x0=x0, x1=x1, y0=yf, y1=yb, z_top=z_top), todo=self.todo)
