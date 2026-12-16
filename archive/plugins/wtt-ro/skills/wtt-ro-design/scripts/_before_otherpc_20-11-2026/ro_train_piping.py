"""Large RO train builder (custom capacities, multi-stage): complete routed skid, live in Solid Edge.

What it models (all WTT library parts unless noted):
- vessel rack: Protec 8" side-port vessels in column PAIRS facing a shared vertical manifold
  (groove-pipe stub + Victaulic coupling at every port), `rows` high; stages fill whole row bands
  so one manifold serves one stage (a pair holds at most two stages: lower band -> bottom header,
  upper band -> top header);
- stage feed / concentrate headers along Y above (or below) the rack at the vessel ends, equal tees
  down to each manifold, end caps; flow direction alternates per stage so the interstage jog is
  short (stage 1 feed at -X, its concentrate and stage-2 feed at +X, ...);
- interstage jogs with PI/PT in & out and a CIP isolation branch (tee + BFV + cap); booster pump
  banks (working + standby, suction BV, discharge NRV, reducers) where the design has boosters;
- feed train alongside the rack: inlet BFV -> feed pump bank (BFV / NRV) -> inline dosing unit and
  static mixer spools with dosing stubs -> pH sensor -> PI/PT -> cartridge filter -> PI/PT -> feed
  EMFM -> HPP bank (3-piece BV suction, axial NRV discharge) -> riser -> stage-1 feed header;
- reject throttling at the last concentrate outlet: PI/PT, pneumatic BV, auto globe valve, BFV,
  out at the skid edge;
- permeate: per-stage headers at both vessel ends above the rack with a hose collar per vessel end
  (hoses as straight placeholders), stage lanes along the corridor with a per-stage EMFM, common
  collector with PI/PT, out at the skid edge;
- dosing: 3 tanks + 3 pumps (placeholders) with DN15 SS lines to the dosing unit; CIP tank + pump
  placeholders; native Solid Edge frames (80x80x3 rack, 50x30x3 cross members, base frame).
Coordinates in metres: X along the vessels, Y across (corridor side at low Y), Z up.
"""
import math
import os
import re

import se_common as se
import se_piping as sp
import se_tanks
from se_piping import X, Y, Z, v_add, v_sub, v_mul, v_neg, v_unit

NEW = r"WTT-SE NEW LIBRARY"
LIB = r"SE LIBRARIES"
FRAME_LIB = NEW + r"\SS316\FRAMES"          # WTT's own SS316 frame sections (user 06-11-2026): native structural frames
FRAME_SECTIONS = {"80x80x3": r"\SQUARE TUBE\SQ_TUBE_80X80X3MM_SS316.par", "50x50x3": r"\SQUARE TUBE\SQ_TUBE_50X50X3MM_SS316.par",
                  "30x30x3": r"\SQUARE TUBE\SQ_TUBE_30X30X3MM_SS316.par", "50x30x3": r"\RECTANGLE TUBE\REC_TUBE_50X30X3MM_SS316.par",
                  "60x40x3": r"\RECTANGLE TUBE\REC_TUBE_60X40X3MM_SS316.par"}


def FSEC(size):
    """Share-relative path of a WTT library frame section ('50x30x3' ...)."""
    return FRAME_LIB + FRAME_SECTIONS[size]


RO90 = r"PROJECT(2026)\RO90\RO-100-KLD\3D DESIGN"
ROT_Z90 = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]        # part X -> +Y, part Y -> -X
ROT_ZM90 = [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]       # part X -> -Y, part Y -> +X
ROT_RX90 = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]       # part Y -> +Z (stand a generated cylinder up)
ROT_ID = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]

OD = {8: 0.0137, 15: 0.0213, 20: 0.0267, 25: 0.0334, 32: 0.0422, 40: 0.0483, 50: 0.0603, 65: 0.0730, 80: 0.0889, 100: 0.1143,
      125: 0.1413, 150: 0.1683, 200: 0.2191, 250: 0.2730, 300: 0.3239}
DNS = sorted(OD)
# WTT-SE NEW LIBRARY pneumatic ball valve, 2-way welded end: body axis along part X below the actuator (actuator +Y);
# DN -> (half length to the weld end, body axis y). Measured from the models: the actuator end caps are flat faces along X
# too, so the automatic port search took them for the pipe ends.
PBV_WE = {25: (0.045, -0.103), 32: (0.070, -0.1345), 40: (0.070, -0.1345), 50: (0.070, -0.1345), 65: (0.110, -0.1615), 80: (0.150, -0.1825)}


def pbv_ports(dn):
    if dn not in PBV_WE:
        return None
    hx, yb = PBV_WE[dn]
    return [dict(c=(-hx, yb, 0.0), n=(-1.0, 0.0, 0.0), r=OD[dn] / 2), dict(c=(hx, yb, 0.0), n=(1.0, 0.0, 0.0), r=OD[dn] / 2)]
GLOBE_FF = {20: 0.117, 25: 0.127, 32: 0.140, 40: 0.165, 50: 0.203, 65: 0.216, 80: 0.241, 100: 0.292, 125: 0.356, 150: 0.406, 200: 0.495}

# Grundfos pumps on the share: part, local up axis, explicit in-line ports (part coords) or None to measure
PUMPS = {
    "CRN 3": (r"PROJECT(2026)\RO90\RO-20-KLD\REV-04(03-09-2025)\CRN3-27_A_P_A_V_HQQV.par", [((-0.08, 0, 0), (-1, 0, 0), 25), ((0.08, 0, 0), (1, 0, 0), 25)]),
    "CRN 5": (r"DHIVAKAR\MINI RO-00\RO-100-KLD\3D DESIGN\CRN10-16_A_FLEXICLAMP_MG132SB_2P_B5_3PH_7_5KW_TBP_6.par", [((-0.101, 0, 0), (-1, 0, 0), 40), ((0.101, 0, 0), (1, 0, 0), 40)]),
    "CRN 10": (r"DHIVAKAR\MINI RO-00\RO-100-KLD\3D DESIGN\CRN10-16_A_FLEXICLAMP_MG132SB_2P_B5_3PH_7_5KW_TBP_6.par", [((-0.101, 0, 0), (-1, 0, 0), 40), ((0.101, 0, 0), (1, 0, 0), 40)]),
    # CRN15-10 part: DN50 flanges (OD 165) at x = +-0.150, 90 mm above the base (measured 04-11-2026; the old z = +-0.13 were the base ends)
    "CRN 15": (r"PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\STEP FILES\HPP PUMPS\CRN15-10(RO-HPP01).par", [((-0.150, 0, 0), (-1, 0, 0), 50), ((0.150, 0, 0), (1, 0, 0), 50)]),
    "CRN 20": (r"PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\STEP FILES\HPP PUMPS\CRN15-10(RO-HPP01).par", [((-0.150, 0, 0), (-1, 0, 0), 50), ((0.150, 0, 0), (1, 0, 0), 50)]),
    "CRN 32": (r"PROJECT (2025)\WTT-0805-VARDHMAN BRINE REMOVAL PLANT\3D DESIGN\WTT-0508-OVERALL ASSEMBLY\30-07-2025\CRN32-10_A_HPP01.par", [((0, 0.185, -0.13), (0, 0, -1), 65), ((0, 0.185, 0.13), (0, 0, 1), 65)]),
    "CRN 45": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\WTT-0528-000-00-00-00-REV02\CRN45-6-HPP02_ASM.asm", [((0, 0.1, -0.13), (0, 0, -1), 80), ((0, 0.1, 0.13), (0, 0, 1), 80)]),
    # CRN64-4-1 (HPP-B301 model, WTT-0528 CAD MODELS): flat base 140 below the DN100 nozzles at x +-0.182, holes 184 x 286
    "CRN 64": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\WTT-0528-000-00-00-00-REV-05\CAD MODELS\HP 303-CRN 64-4-1-22 kw.par", [((-0.182, 0, 0), (-1, 0, 0), 100), ((0.182, 0, 0), (1, 0, 0), 100)]),
    "CRN 90": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\STEP FILES\CRN95-6-HPP01PUMP_ASM.asm", [((0, 0.135, -0.25), (0, 0, -1), 125), ((0, 0.135, 0.25), (0, 0, 1), 125)]),
    "CRN 95": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\STEP FILES\CRN95-6-HPP01PUMP_ASM.asm", [((0, 0.135, -0.25), (0, 0, -1), 125), ((0, 0.135, 0.25), (0, 0, 1), 125)]),
    "CRN 120": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\3D SOLIDEDGE FILES\HPP01-5.75-CRN155-5-2-75kw.par", [((0, 0.09, -0.3), (0, 0, -1), 150), ((0, 0.09, 0.3), (0, 0, 1), 150)]),
    "CRN 155": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\3D SOLIDEDGE FILES\HPP01-5.75-CRN155-5-2-75kw.par", [((0, 0.09, -0.3), (0, 0, -1), 150), ((0, 0.09, 0.3), (0, 0, 1), 150)]),
    # end-suction feed pumps (modelled with the motor axis along part Z): suction axial, discharge radial up
    "NB 65": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\STEP FILES\NB_65-200_RO_FEEDPUMP_ASM.asm", [((0, 0.05, 0.0), (0, 0, -1), 80), ((0, 0.286, 0.25), (0, 1, 0), 65)]),
    "NK 65": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\STEP FILES\NB_65-200_RO_FEEDPUMP_ASM.asm", [((0, 0.05, 0.0), (0, 0, -1), 80), ((0, 0.286, 0.25), (0, 1, 0), 65)]),
    "NK 50": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\STEP FILES\NB_65-200_RO_FEEDPUMP_ASM.asm", [((0, 0.05, 0.0), (0, 0, -1), 80), ((0, 0.286, 0.25), (0, 1, 0), 65)]),
    "NK 80": (r"PROJECT (2025)\WTT-0528-SACHIN CETP 25MLD\WTT-0528-DESIGN\WTT-0528-RO\CAD FILES\STEP FILES\NK_80-200_STAINLESS_STEEL_F_FLE_ASM.asm", [((0, 0.05, 0.0), (0, 0, -1), 100), ((0, 0.286, 0.25), (0, 1, 0), 80)]),
}


def dn_of(text, default=50):
    m = re.search(r"DN\s*(\d+)", str(text or ""), re.I)
    return int(m.group(1)) if m else default


def dn_up(dn):
    """Next library size at or above dn."""
    for d in DNS:
        if d >= dn:
            return d
    return DNS[-1]


def dn_down(dn):
    smaller = [d for d in DNS if d < dn]
    return smaller[-1] if smaller else dn


class TrainRO:
    def __init__(self, asm, parts_dir, design, log, copy_parts=True):
        self.asm = asm
        self.parts = parts_dir
        self.d = design
        self.log = log
        self.cat = sp.Catalog(parts_dir, copy_parts)
        self.router = sp.Router(asm, self.cat, parts_dir, log)
        self.todo = []
        self.errors = []
        self.notes = []
        self._specs = {}
        self._fits = {}

    # ------------------------------------------------------------------ infrastructure
    def step(self, name, fn):
        try:
            return fn()
        except Exception as ex:
            import traceback
            tb = traceback.format_exc().strip().splitlines()
            where = next((l.strip() for l in reversed(tb) if l.strip().startswith("File")), "")
            self.errors.append(f"{name}: {str(ex)[:120]} [{where[-90:]}]")
            self.log("ERROR", name, (0, 0, 0), f"{str(ex)[:80]} {where[-70:]}")
            print(f"STEP FAILED {name}:\n" + "\n".join(tb[-8:]))
            return None

    def fit(self, kind, dn, spec, rels, ports=None, up=None, required=True):
        """A library fitting resolved from the first existing path in `rels` (cached)."""
        key = (kind, dn, spec)
        if key in self._fits:
            return self._fits[key]
        rels = [rels] if isinstance(rels, str) else rels
        f = None
        for rel in rels:
            if not rel:
                continue
            try:
                self.cat.add(kind, dn, spec, rel, ports=ports, up=up)
                f = self.cat.get(kind, dn, spec)
                if ports is None and len(f.ports) < (2 if kind not in ("endcap", "collar", "sensor", "pipt", "tank") else 1):
                    self.notes.append(f"{os.path.basename(rel)}: ports not detected")
                break
            except (FileNotFoundError, KeyError):
                continue
            except Exception as ex:
                self.notes.append(f"{os.path.basename(rel)}: {str(ex)[:60]}")
                continue
        if f is None and required:
            raise FileNotFoundError(f"no library part for {kind} DN{dn} {spec}: {rels[0] if rels else ''}")
        self._fits[key] = f
        return f

    def spool(self, dn, length, label, sch="SCH-10"):
        """A generated straight spool (library pipe cut to length) usable as an in-line fitting."""
        spec = self.pipe_spec(dn, sch)
        fn = os.path.join(self.parts, f"{re.sub(r'[^A-Z0-9]+', '_', label.upper()).strip('_')}_DN{dn}_L{int(round(length*1000)):04d}.par")
        path = se.make_pipe(spec["pipe"], fn, length)
        try:
            doc = se.open_doc(path, readonly=False)[0]
            try:
                se.set_custom(doc, DESCRIPTION=label)
                doc.Save()
            finally:
                doc.Close(False)
        except Exception:
            pass
        ax = spec["axis"]
        ports = [dict(c=(0.0, 0.0, 0.0), n=v_neg(ax), r=OD[dn] / 2), dict(c=v_mul(ax, length), n=ax, r=OD[dn] / 2)]
        return sp.Fitting(path, "spool", dn, ports=ports, info=dict(bbox=((0, 0, 0), (length, 0, 0)), ports=[]))

    def pipe_spec(self, dn, sch="SCH-10"):
        key = (dn, sch)
        if key in self._specs:
            return self._specs[key]
        sch_tag = "SCH_05" if "5" in sch and "10" not in sch and "40" not in sch else "SCH_10"
        sch_new = "SCH-05" if sch_tag == "SCH_05" else "SCH-10"
        cands = [NEW + rf"\SS316L\{sch_new}\PIPE\PIPE_ASME_SS316L_{sch_new.replace('-', '')}_DN{dn}.par",   # WTT-SE NEW LIBRARY (default)
                 LIB + rf"\SE PIPES\SS PIPES\SS316L\{sch_tag}\PIPE_DN{dn}_SS316L_{sch_tag}.par",
                 LIB + rf"\SE PIPES\SS PIPES\SS316L\SCH_10\PIPE_DN{dn}_SS316L_SCH_10.par",
                 NEW + rf"\SS316L\SCH-10\PIPE\PIPE_ASME_SS316L_SCH10_DN{dn}.par"]
        path = None
        for rel in cands:
            path = self.cat.path(rel)
            if path:
                break
        if path is None:
            raise FileNotFoundError(f"no library pipe DN{dn}")
        axis = X
        try:
            import se_ports
            info = se_ports.measure(path)
            # the two largest end rings with opposite normals define the pipe axis (whatever the OD standard)
            rings = sorted([p for p in info["ports"] if p.get("boundary")], key=lambda p: -p["r"])
            found = None
            for i, a in enumerate(rings):
                for b in rings[i + 1:]:
                    if abs(sp.v_dot(a["n"], b["n"]) + 1) < 0.05 and sp.v_len(v_sub(a["c"], b["c"])) > 0.05:
                        found = (a, b)
                        break
                if found:
                    break
            if found:
                a = v_unit(v_sub(found[0]["c"], found[1]["c"]))
                axis = tuple(abs(x) if abs(x) > 0.9 else 0.0 for x in a)
                if sum(axis) == 0:
                    axis = X
                self.notes.append(f"pipe DN{dn}: axis {axis}") if axis != X else None
        except Exception:
            pass
        elbow = self.fit("elbow", dn, "SS", [NEW + rf"\SS316L\SCH-10\ELBOW\SHORT RADIUS\ELBOW_ASME_SS316L_SR_SCH-10_DN{dn}.par",
                                             NEW + rf"\SS316L\SCH-05\ELBOW\SHORT RADIUS\ELBOW_ASME_SS316L_SR_SCH-05_DN{dn}.par"], required=False)
        self._specs[key] = dict(pipe=path, elbow=elbow, od=OD[dn], axis=axis, dn=dn)
        return self._specs[key]

    # library accessors ----------------------------------------------------------------
    def tee(self, dn):
        return self.fit("tee", dn, "SS", [LIB + rf"\New folder\SE SS316\reference\SS 316\Pipe fitting\EQUAL TEE\Sch.10\EQUAL TEE  DN{dn} SCH.10.par",
                                           LIB + rf"\New folder\SE SS316\reference\SS 316\Pipe fitting\EQUAL TEE\Sch.5\EQUAL TEE  DN{dn} SCH.5.par"])

    def endcap(self, dn):
        return self.fit("endcap", dn, "SS", [NEW + rf"\SS316L\SCH-10\END CAP\ENDCAP_ASME_SS316L_SCH10_DN{dn}.par",
                                              NEW + rf"\SS316L\SCH-05\END CAP\ENDCAP_ASME_SS316L_SCH05_DN{dn}.par"])

    def reducer(self, big, small):
        if big == small:
            return None
        big, small = max(big, small), min(big, small)
        return self.fit("reducer", big, f"{small}", [NEW + rf"\SS316L\SCH-10\REDUCER\REDUCER_ASME_SS316L_SCH10_DN{big}XDN{small}.par",
                                                     NEW + rf"\SS316L\SCH-05\REDUCER\REDUCER_ASME_SS316L_SCH05_DN{big}XDN{small}.par"])

    def adapt(self, dn_from, dn_to):
        """In-line component changing size along the flow: a reducer, or the same part reversed (expander).
        When the library has no direct size pair (e.g. DN150 x DN50) two reducers are chained."""
        if dn_from == dn_to:
            return None
        big, small = max(dn_from, dn_to), min(dn_from, dn_to)
        try:
            red = self.reducer(big, small)
            return red if dn_from > dn_to else ("rev", red)
        except FileNotFoundError:
            mids = [m for m in DNS if small < m < big]
            for m in sorted(mids, reverse=True):
                try:
                    first, second = self.reducer(big, m), self.adapt(m, small)
                except FileNotFoundError:
                    continue
                parts = [first] + (list(second[1]) if isinstance(second, tuple) and second[0] == "chain" else [second])
                if dn_from < dn_to:          # expanding: reverse the order and every part
                    parts = [("rev", p[1]) if isinstance(p, tuple) else ("rev", p) for p in reversed(parts)]
                return ("chain", parts)
            raise

    def victaulic(self, dn):
        return self.fit("victaulic", dn, "SS", LIB + rf"\VICTAULIC COUPLING\SS316\VICTAULIC_COUPLING_DN{dn}_SS316.par")

    def gp(self, dn):
        return self.fit("gp", dn, "SS", [NEW + rf"\SS316L\SCH-40\GROOVE PIPE\SS316L\DN-{dn}\GP_SS316L_DN{dn}-100MM.par",
                                          NEW + rf"\SS316L\SCH-40\GROOVE PIPE\SS316L\DN-{dn}\GP_SS316L_DN{dn}_100MM.par",
                                          LIB + rf"\GROOVE PIPE\SS316L\DN-{dn}\GP_SS316L_DN{dn}-100MM.par"])

    def bfv(self, dn):
        """Wafer butterfly valve between flanges (set-up assembly); ports from the bounding box if needed."""
        f = self.fit("bfv", dn, "SS", LIB + rf"\BFV SETUP ASSEMBLY\ASME\BFV-CI-SS316\BFV-DN{dn}-ASME-CLS150-CI-SS316.asm", up=(0.0, 0.0, 1.0), required=False)
        if f is not None and (len(f.ports) < 2 or f.pair()[0] is None):
            lo, hi = f.info["bbox"]
            ext = [hi[i] - lo[i] for i in range(3)]
            ax = ext.index(min(ext))            # thinnest direction = flow axis of a wafer valve
            c = [(lo[i] + hi[i]) / 2 for i in range(3)]
            a, b = list(c), list(c)
            a[ax], b[ax] = lo[ax], hi[ax]
            na, nb = [0, 0, 0], [0, 0, 0]
            na[ax], nb[ax] = -1, 1
            f.ports = [dict(c=tuple(a), n=tuple(na), r=OD[dn] / 2), dict(c=tuple(b), n=tuple(nb), r=OD[dn] / 2)]
        return f

    def nrv(self, dn, axial=False):
        if axial and dn <= 100:
            return self.fit("nrv", dn, "AX", NEW + rf"\VALVES\NRV\AXIAL CHECK VALVE\SS316\AXIAL NRV -BUTT WELD\NRV_AXC_DN{dn}_PN63_BW.par")
        return self.fit("nrv", dn, "SC", NEW + rf"\VALVES\NRV\SWING CHECK VALVE\NRV_SC_DN{dn}.par")

    def bv3p(self, dn):
        return self.fit("bv", dn, "3P", LIB + rf"\BALL VALVE\SS316\3 PIECE BALL VALVE\3P BV BUTT WELD\BV_3P_DN{dn}_SS316_BW.par", up=(0.0, 0.0, 1.0))

    def pbv(self, dn, pn=16):
        return self.fit("pbv", dn, f"PN{pn}", NEW + rf"\VALVES\PBV\2-WAY\ASME\WELDED END\SS316\PN{pn}\PNEUMATIC-BV-DN{dn}-ASME-SS316-PN{pn}-WE.par",
                        ports=pbv_ports(dn), up=(0.0, 1.0, 0.0))

    def agv(self, dn):
        ff = GLOBE_FF.get(dn, 0.3)
        ports = [dict(c=(-ff / 2, 0.0, 0.0), n=(-1.0, 0.0, 0.0), r=OD[dn] / 2), dict(c=(ff / 2, 0.0, 0.0), n=(1.0, 0.0, 0.0), r=OD[dn] / 2)]
        return self.fit("agv", dn, "CLS150", NEW + rf"\VALVES\AGV\AGV-CLS150\AUTOGLOBE_VALVE_DN{dn}_ASME_CLS150.par", ports=ports, up=(0.0, 1.0, 0.0))

    def emfm(self, dn):
        return self.fit("emfm", dn, "EN", NEW + rf"\INSTRUMENTS\FLOW METERS\FLOW METERS -EN STD\EMFM PTFE-L\EMFM-DN{dn}-EN-PN10(PTFE-L).par", up=(0.0, 0.0, 1.0))

    def pipt(self, bar):
        """WTT PI/PT set on a DN15 stub; the stub bottom is the mount port."""
        if bar <= 6:
            return self.fit("pipt", 6, "SCH05", NEW + r"\SS316L\SCH-05\PI-PT\PI-PT_SS316L_SCH05_0-6BAR.asm",
                            ports=[dict(c=(0.0, -0.0755, 0.0), n=(0.0, -1.0, 0.0), r=0.0097)])
        rng = 16 if bar <= 16 else (25 if bar <= 25 else 40)
        return self.fit("pipt", rng, "SCH10", NEW + rf"\SS316L\SCH-10\PI-PT\PI-PT(0-{rng}BAR)-SCH10-SS316L.asm",
                        ports=[dict(c=(0.0, 0.0, -0.1165), n=(0.0, 0.0, -1.0), r=0.0097)])

    def collar(self):
        return self.fit("collar", 25, "SS", [RO90 + r"\permeate_hose_coller_dn25.par", r"PRASATH\WTT-0765\permeate_hose_coller_dn25.par"])

    def mta(self, dn):
        return self.fit("mta", dn, "SS", [LIB + rf"\MTA\SS316L\MTA_DN{dn:02d}_SS316L.par", NEW + rf"\SS316L\SCH-40\MTA\BSPT\MTA_ASME_SS316L_DN{dn:02d}.par"])

    def ph_sensor(self):
        f = self.fit("sensor", 25, "PH", r"PROJECT(2026)\WTT-0871 GUETERMANN\DESIGN\WTT-0871-PRETREATMENT\3D MODELS\PH SENSOR\PH SENSOR.par", required=False)
        if f is not None and not f.ports:
            lo, hi = f.info["bbox"]
            f.ports = [dict(c=((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]), n=(0.0, 0.0, -1.0), r=0.012)]
        return f

    def pump(self, family_text, flow, tag):
        """Library pump by Grundfos family (explicit in-line ports), else a cylinder placeholder with ports."""
        ft = str(family_text or "").upper().replace("-", " ")
        m = re.search(r"(CRN|CR|NB|NK)\s*(\d+)", ft)
        key = None
        if m:
            fam = "CRN" if m.group(1) in ("CR", "CRN") else m.group(1)
            n = int(m.group(2))
            sizes = sorted(int(k.split()[1]) for k in PUMPS if k.startswith(fam + " "))
            if sizes:
                best = min(sizes, key=lambda s: abs(s - n))
                key = f"{fam} {best}"
                if best != n:
                    self.notes.append(f"{tag}: {family_text} modelled with the {key} library part")
        if key:
            rel, ports = PUMPS[key]
            plist = [dict(c=c, n=n_, r=OD[dn] / 2) for c, n_, dn in ports]
            f = self.fit("pump", int(key.split()[1]), key.split()[0], rel, ports=plist, up=(0.0, 1.0, 0.0), required=False)
            if f is not None:
                f.kind = "endsuction" if key.startswith(("NB", "NK")) else "inline"
                f.pump_dn = ports[0][2]
                f.label = key
                return f
        dia = 0.3 + min(0.5, (flow or 10) / 200.0)
        h = 1.0 + dia
        path = se.make_cylinder(os.path.join(self.parts, f"{re.sub(r'[^A-Z0-9]+', '_', tag.upper())}_PLACEHOLDER.par"), dia, h,
                                description=f"{tag} {family_text} PLACEHOLDER", MOC="SS316", FLOW=flow)
        dn = 50 if (flow or 0) < 15 else (80 if flow < 40 else (100 if flow < 90 else 125))
        zp = 0.3
        f = sp.Fitting(path, "pump", dn, ports=[dict(c=(-dia / 2, zp, 0.0), n=(-1.0, 0.0, 0.0), r=OD[dn] / 2), dict(c=(dia / 2, zp, 0.0), n=(1.0, 0.0, 0.0), r=OD[dn] / 2)],
                       up=(0.0, 1.0, 0.0), info=dict(bbox=((-dia / 2, 0.0, -dia / 2), (dia / 2, h, dia / 2)), ports=[]))
        f.kind, f.pump_dn, f.label = "inline", dn, family_text or tag
        self.todo.append(f"{tag}: no library part for {family_text}; placeholder used")
        return f

    # ------------------------------------------------------------------ geometry helpers
    def put(self, fit, R, t, tag, note=""):
        return self.router.put(fit.path, R, t, tag, note)

    def place_pump(self, fit, x, y, dx, tag, note=""):
        """Stand a pump on the floor at (x, y) with its in-line ports along world X (flow direction dx).
        Returns (p_in, p_out, n_in, n_out) in world coordinates."""
        a, b = fit.ports[0], fit.ports[1]
        if fit.kind == "endsuction":
            # suction axial (part -Z), discharge radial (part +Y): motor axis along X, discharge up
            R = sp.rotation_from_pairs((0, 1, 0), (0, 0, 1), Z, (dx, 0, 0))
        else:
            axis_local = v_unit(v_sub(b["c"], a["c"]))
            R = sp.rotation_from_pairs(fit.up or (0, 1, 0), axis_local, Z, (dx, 0, 0))
        lo, hi = fit.info["bbox"]
        corners = [(cx, cy, cz) for cx in (lo[0], hi[0]) for cy in (lo[1], hi[1]) for cz in (lo[2], hi[2])]
        zmin = min(sp.apply(R, c)[2] for c in corners)
        mid = v_mul(v_add(sp.apply(R, a["c"]), sp.apply(R, b["c"])), 0.5)
        t = (x - mid[0], y - mid[1], -zmin)
        self.put(fit, R, t, tag, note)
        pa, pb = v_add(sp.apply(R, a["c"]), t), v_add(sp.apply(R, b["c"]), t)
        na, nb = sp.apply(R, a["n"]), sp.apply(R, b["n"])
        if fit.kind == "endsuction":
            return pa, pb, na, nb
        if (pb[0] - pa[0]) * dx < 0:
            pa, pb, na, nb = pb, pa, nb, na
        return pa, pb, na, nb

    def pump_bank(self, fit, n_pumps, n_working, dx, x_sh, y0, dy, inlet_pts, outlet, dn_suc, dn_dis, label,
                  suction="bfv", discharge="nrv", outlet_inline=None):
        """Pumps in parallel along Y (first at y0, then y0 - dy, ...) between a suction header (DN dn_suc) at
        x_sh and a discharge header (DN dn_dis) beyond the pumps. Flow through the pumps is along dx*X.
        inlet_pts end at (x_sh, y_in, *) coming in. `outlet` is a list of axis-aligned points continuing from
        (x_dh, y_in, z_d), or a callable (x_dh, z_d) -> list; `outlet_inline` keys are segment indexes
        counted from that continuation (0 = first appended segment)."""
        r = self.router
        dn_p = fit.pump_dn

        def branch_dn(dn_hdr):
            return dn_hdr if dn_hdr <= 100 else dn_up(max(dn_p, dn_down(dn_hdr)))
        dn_brs, dn_brd = branch_dn(dn_suc), branch_dn(dn_dis)
        lo, hi = fit.info["bbox"]
        half = 0.5 * max(hi[0] - lo[0], hi[2] - lo[2]) if fit.kind == "endsuction" else 0.5 * (fit.ports[1]["c"][2] - fit.ports[0]["c"][2] if abs(fit.ports[1]["c"][2] - fit.ports[0]["c"][2]) > 0.05 else fit.ports[1]["c"][0] - fit.ports[0]["c"][0])
        half = abs(half)
        L_br = 0.55 + (0.15 if max(dn_suc, dn_dis) >= 100 else 0.0)
        x_p = x_sh + dx * (L_br + half)
        x_dh = x_p + dx * (L_br + half)
        ys = [y0 - k * dy for k in range(n_pumps)]
        hdr = self.pipe_spec(dn_suc)
        hdr_d = self.pipe_spec(dn_dis)
        br = self.pipe_spec(dn_brs)
        br_d = self.pipe_spec(dn_brd)
        red_in = self.adapt(dn_brs, dn_p)             # branch -> pump suction
        red_out = self.adapt(dn_p, dn_brd)            # pump discharge -> branch
        red_hdr = self.adapt(dn_suc, dn_brs)          # header -> branch (suction side)
        red_hdr_out = self.adapt(dn_brd, dn_dis)      # branch -> header (discharge side)
        sv = self.bfv(dn_brs) if suction == "bfv" else (self.bv3p(dn_brs) if dn_brs <= 100 else self.bfv(dn_brs))
        dv = self.nrv(dn_brd, axial=(discharge == "nrv_axial"))
        tee = self.tee(dn_suc)
        tee_d = self.tee(dn_dis)
        dn_hdr = dn_suc
        pumps = []
        for k, y in enumerate(ys):
            tag = f"{label}-{k+1:02d}" + (" STANDBY" if k >= n_working else "")
            pumps.append(self.place_pump(fit, x_p, y, dx, tag, f"{fit.label} {'working' if k < n_working else 'standby'}"))
        z_p = pumps[0][0][2]
        y_in = inlet_pts[-1][1]
        # suction header: inlet -> down to z_p -> along -Y past every pump; branch to each pump
        pts = list(inlet_pts)
        if abs(pts[-1][2] - z_p) > 0.004:
            pts.append((x_sh, y_in, z_p))
        pts += [(x_sh, ys[-1], z_p), (pumps[-1][0][0], ys[-1], z_p)]
        seg_y = len(pts) - 3                           # segment i runs from pts[i] to pts[i+1]: the Y-run
        inline = {seg_y: [], seg_y + 1: []}
        for k in range(n_pumps - 1):
            inline[seg_y].append((abs(y_in - ys[k]), ("tee", tee, (dx, 0.0, 0.0), None), f"{label} SUCTION TEE {k+1}"))
        last_in = [(0.05, red_hdr, f"{label} SUCTION REDUCER")] if red_hdr else []
        last_in += [(0.25, sv, f"{label} SUCTION VALVE {n_pumps}")]
        if red_in:
            last_in.append((L_br - 0.12, red_in, f"{label} SUCTION REDUCER {n_pumps}"))
        inline[seg_y + 1] = last_in
        outs = r.route(hdr, pts, f"{label} SUCTION HEADER DN{dn_hdr}", inline=inline)
        for k in range(n_pumps - 1):
            b_out, bdir = outs[f"{label} SUCTION TEE {k+1}"]
            p_in = pumps[k][0]
            comps = [(0.05, red_hdr, f"{label} SUCTION REDUCER {k+1}")] if red_hdr else []
            comps.append((0.2, sv, f"{label} SUCTION VALVE {k+1}"))
            if red_in:
                comps.append((abs(p_in[0] - b_out[0]) - 0.12, red_in, f"{label} SUCTION REDUCER {k+1}"))
            r.route(br, [b_out, (p_in[0], p_in[1], p_in[2])], f"{label} SUCTION BRANCH {k+1}", inline={0: comps})
        # discharge header: last pump -> +dx to x_dh -> along +Y collecting the other pumps -> outlet
        p_out_last, n_out_last = pumps[-1][1], pumps[-1][3]
        z_d = p_out_last[2] if fit.kind != "endsuction" else p_out_last[2] + 0.3
        pts = []
        if fit.kind == "endsuction":
            pts = [p_out_last, (p_out_last[0], p_out_last[1], z_d)]
        else:
            pts = [p_out_last]
        pts += [(x_dh, ys[-1], z_d), (x_dh, y_in, z_d)]
        first_seg = len(pts) - 3
        inline = {first_seg: [], first_seg + 1: []}
        comps = []
        if red_out:
            comps.append((0.05, red_out, f"{label} DISCHARGE EXPANDER {n_pumps}"))
        comps.append((0.22, dv, f"{label} DISCHARGE NRV {n_pumps}"))
        if red_hdr_out:
            comps.append((L_br - 0.12 + (half if fit.kind == "endsuction" else 0), red_hdr_out, f"{label} DISCHARGE EXPANDER {n_pumps}"))
        inline[first_seg] = comps
        for k in range(n_pumps - 1):
            inline[first_seg + 1].append((abs(ys[k] - ys[-1]), ("tee", tee_d, (-dx, 0.0, 0.0), None), f"{label} DISCHARGE TEE {k+1}"))
        extra = outlet(x_dh, z_d) if callable(outlet) else list(outlet or [])
        cleaned = []
        last = pts[-1]
        for q in extra:
            if sp.v_len(v_sub(q, last)) > 0.004:
                cleaned.append(q)
                last = q
        for k, comps_k in (outlet_inline or {}).items():
            kk = k if k >= 0 else len(cleaned) + k          # negative: counted from the last appended segment
            inline.setdefault(first_seg + 2 + kk, []).extend(comps_k)
        outs = r.route(hdr_d, pts + cleaned, f"{label} DISCHARGE HEADER DN{dn_dis}", inline=inline)
        for k in range(n_pumps - 1):
            b_out, bdir = outs[f"{label} DISCHARGE TEE {k+1}"]
            p_out = pumps[k][1]
            if fit.kind == "endsuction":
                route_pts = [b_out, (p_out[0], p_out[1], z_d), (p_out[0], p_out[1], p_out[2])]
            else:
                route_pts = [b_out, (p_out[0], p_out[1], p_out[2])]
            # this branch is routed backwards (header -> pump): every size change and the NRV are reversed
            comps = []
            if red_hdr_out:
                comps.append((0.05, self.adapt(dn_dis, dn_brd), f"{label} DISCHARGE EXPANDER {k+1}"))
            comps.append((0.2, ("rev", dv), f"{label} DISCHARGE NRV {k+1}"))
            if red_out:
                comps.append((abs(b_out[0] - p_out[0]) - 0.12, self.adapt(dn_brd, dn_p), f"{label} DISCHARGE EXPANDER {k+1}"))
            r.route(br_d, route_pts, f"{label} DISCHARGE BRANCH {k+1}", inline={0: comps})
        end = (pts + cleaned)[-1]
        return dict(x_p=x_p, x_dh=x_dh, z_p=z_p, z_d=z_d, ys=ys, end=end)

    def vessel_stub(self, p_port, d_out, dn, tag):
        """Victaulic coupling on the vessel port + groove-pipe stub towards the manifold; returns the stub end."""
        vic, gp = self.victaulic(dn), self.gp(dn)
        a, b = vic.pair()
        R = sp.rotation_from_pairs(a["n"], sp.any_perp(a["n"]), v_neg(d_out), Z)
        t = v_sub(p_port, sp.apply(R, a["c"]))
        self.router.put(vic.path, R, t, f"VICTAULIC DN{dn}", tag)
        p2 = v_add(sp.apply(R, b["c"]), t)
        a2, b2 = gp.pair()
        R2 = sp.rotation_from_pairs(a2["n"], sp.any_perp(a2["n"]), v_neg(d_out), Z)
        t2 = v_sub(p2, sp.apply(R2, a2["c"]))
        self.router.put(gp.path, R2, t2, f"GP STUB DN{dn}", "welded to manifold")
        return v_add(sp.apply(R2, b2["c"]), t2)

    def stub_reach(self, dn):
        vic, gp = self.victaulic(dn), self.gp(dn)
        a, b = vic.pair()
        a2, b2 = gp.pair()
        return sp.v_len(v_sub(b["c"], a["c"])) + sp.v_len(v_sub(b2["c"], a2["c"]))

    def frames(self, section_rel, size, segments, tag):
        """Native Solid Edge structural frames along 3D sketch lines; generated tubes as fallback."""
        sec_path = se.share_path(section_rel)
        if not os.path.exists(sec_path):
            sec_path = None
        w, h, t = size
        native, generated = 0, 0
        sk = None
        for a, b in segments:
            L = sp.v_len(v_sub(b, a))
            if L < 0.01:
                continue
            if sec_path:
                ok_n = False
                for attempt in (1, 2):
                    try:
                        if sk is None:
                            sk = self.asm.Sketches3D.Add()
                        line = sk.Lines3D.Add(*a, *b)
                        self.asm.StructuralFrames.AddByOrientation(sec_path, "", 1, [line])
                        ok_n = True
                        break
                    except Exception as ex:
                        # 06-11-2026: one failure leaves the frame engine of the document broken for every later section; a save
                        # clears it. Delete the stray line, save, retry once in a fresh sketch.
                        try:
                            line.Delete()
                        except Exception:
                            pass
                        if attempt == 1:
                            try:
                                if str(getattr(self.asm, 'Path', '') or ''):    # never Save() an unnamed document: Solid Edge opens a Save As dialog
                                    self.asm.Save()
                            except Exception:
                                pass
                            sk = None
                            continue
                        self.log(tag, os.path.basename(sec_path), a, f"NATIVE FRAME FAILED ({str(ex)[:60]}) - generated bar used")
                if ok_n:
                    native += 1
                    continue
            fn = os.path.join(self.parts, f"{'SQT' if w == h else 'RT'}_{int(w*1000)}X{int(h*1000)}X{int(t*1000)}_SS316_L{int(round(L*1000)):04d}.par")
            part = se.make_tube(fn, w, h, t, L, moc="SS316", description="SQUARE TUBE" if w == h else "RECTANGLE TUBE")
            dvec = v_unit(v_sub(b, a))
            R = sp.rotation_from_pairs(Y, sp.any_perp(Y), dvec, sp.any_perp(dvec))
            self.router.put(part, R, a, tag, f"L={int(round(L*1000))} mm (generated member)")
            generated += 1
        self.log(tag, os.path.basename(sec_path or "generated"), (0, 0, 0), f"{native} native frame members, {generated} generated")

    # ------------------------------------------------------------------ build
    def build(self):
        d = self.d
        r = self.router
        stages = d["array"]
        lines = d.get("lines") or {}
        proc = d.get("process") or {}
        n_st = len(stages)
        n_v = sum(s["vessels"] for s in stages)
        feed_bar = float(proc.get("hpp_pressure_bar") or 10)

        # ---------------- layout options (from the UI "3D options" panel; design["options"])
        opt = d.get("options") or {}
        cpp = 1 if str(opt.get("manifold", "pair")).lower() == "single" else 2       # columns per manifold
        perm_level = str(opt.get("permeate_level", "front")).lower()                  # front (WTT standard) | top | mid
        pump_bay = str(opt.get("pump_bay", "alongside")).lower()                      # alongside | end
        with_dosing = bool(opt.get("dosing", True))
        with_cip = bool(opt.get("cip", True))
        cip_conn = bool(opt.get("cip_connections", True))
        frame_opt = str(opt.get("frame", "auto")).lower()                             # auto | 50x50 | 80x80
        pt_up = Z if str(opt.get("pt_side", "top")).lower() == "top" else (0.0, -1.0, 0.0)   # PI/PT on top or facing the corridor
        # style "classic" (WTT standard, as the old Bhilwara WTT-0447 / Vishveswara WTT-0675 skids): HPP bay with the
        # cartridge filter inside the frame at the feed end, feed pumps + dosing off-skid, boosters in the end bays,
        # permeate collector low along the front, reject out low at the far end. "corridor": feed train alongside.
        style = str(opt.get("style", "classic")).lower()
        classic = style != "corridor"
        boosters = {int(b.get("stage") or 0): b for b in (d.get("pumps") or {}).get("boosters") or [] if b.get("use", True)}
        boost_end = {0: False, 1: False}                   # which rack end gets a booster bank (jog s->s+1 is at end 1-feed_end(s))
        for b in boosters:
            boost_end[1 if b % 2 == 0 else 0] = True
        fp_ = (d.get("pumps") or {}).get("feed_pump") or {}
        n_fp_total = (int(fp_.get("working", 1) or 1) + int(fp_.get("standby", 1) or 1)) if fp_ else 0
        self.notes.append("options: " + ", ".join(f"{k}={v}" for k, v in opt.items()) if opt else "options: defaults")
        self.notes.append(f"layout style: {'classic (WTT standard)' if classic else 'corridor'}")
        # WTT-0774 standard options (3D options panel) the generator does not apply yet - listed for the designer
        PENDING = dict(branch="branches set on the run pipe (no tees)", valve_end="3-way valve end type", three_way="3-way valves per P&ID",
                       grooved="groove side in the Victaulic coupling", hose="short-radius U hoses", meters="flow meters heads-up in one column",
                       meter_pitch="meter lane pitch", outlets="outlets on one line", above_frame="nothing above the frame",
                       supports="clamps on every pipe / both sides of valves", support_tube="hollow support members",
                       support_side="supports behind valves", actuator_gap="actuator wiring space", vessel_rail="vessel rail section",
                       base_plate="base plate thickness", frame_split="split frame clamp", routes="ROUTE sketches", checks="post-build checks")
        pend = [f"{PENDING[k]} ({opt[k]})" for k in PENDING if k in opt]
        if pend:
            self.todo.append("WTT-0774 standard chosen but not yet generated by the builder - check / correct in the model: " + "; ".join(pend))

        # ---------------- line sizes (costing tool DNs when saved, else the sizing rules)
        def lib_dn(dn):
            """Library sizes start at DN25 for tees and valves."""
            return max(25, dn_up(int(dn)))

        def stage_feed_dn(s):
            st = stages[s - 1]
            if st.get("in_dn"):
                return lib_dn(dn_of(st["in_dn"]))
            if s == 1:
                return lib_dn(dn_of((lines.get("hpp_delivery_stage1_feed") or {}).get("dn"), 100))
            return lib_dn(dn_of((lines.get(f"stage{s}_feed") or {}).get("dn"), 80))

        def stage_conc_dn(s):
            st = stages[s - 1]
            if st.get("out_dn"):
                return lib_dn(dn_of(st["out_dn"]))
            if s < n_st:
                return stage_feed_dn(s + 1)
            return lib_dn(dn_of((lines.get("final_reject") or {}).get("dn"), 50))

        def stage_perm_dn(s):
            return lib_dn(dn_of((lines.get(f"stage{s}_permeate") or {}).get("dn"), 80))

        dn_fp_suc = lib_dn(dn_of((lines.get("ro_feed_pump_suction") or {}).get("dn"), 150))
        dn_fp_del = lib_dn(dn_of((lines.get("ro_feed_pump_delivery") or {}).get("dn"), 100))
        dn_feed = lib_dn(dn_of((lines.get("cartridge_filter_in_out") or {}).get("dn"), dn_fp_del))
        dn_hpp_suc = lib_dn(dn_of((lines.get("hpp_suction") or {}).get("dn"), 150))
        dn_hpp_del = stage_feed_dn(1)
        dn_rej = lib_dn(dn_of((lines.get("final_reject") or {}).get("dn"), stage_conc_dn(n_st)))
        dn_perm_common = lib_dn(dn_of((lines.get("common_permeate") or {}).get("dn"), 125))
        dn_stub = 50

        # ---------------- vessel part and geometry
        st0 = stages[0]
        vessel_fits = {}
        for st in stages:
            rel = st.get("vessel_part") or rf"SE LIBRARIES\RO PRESSURE VESSEL\PROTEC\{st['psi']} PSI\PROTEC_PV_{st['psi']}PSI_STDPORT_6E.par"
            rel = rel if not str(rel).upper().startswith("PLACEHOLDER") else rf"SE LIBRARIES\RO PRESSURE VESSEL\PROTEC\300 PSI\PROTEC_PV_300PSI_STDPORT_6E.par"
            f = self.fit("vessel", int(st["psi"]), "6E", [rel, r"SE LIBRARIES\RO PRESSURE VESSEL\PROTEC\300 PSI\PROTEC_PV_300PSI_STDPORT_6E.par"], ports=[])
            vessel_fits[st["stage"]] = f
        v0 = vessel_fits[st0["stage"]]
        lo, hi = v0.info["bbox"]
        hl = (hi[1] - lo[1]) / 2                       # half length (vessel axis = part Y)
        vr = (hi[2] - lo[2]) / 2                       # shell radius
        port_off = hi[0]                               # side port face from the axis (+X in part coords)
        port_x = hl - 0.145                            # side port position from the vessel centre
        reach = self.stub_reach(dn_stub)
        man_off = port_off + reach                     # manifold centreline from the vessel axis
        rows = int(opt.get("rows") or d["skid"]["layout"].get("rows") or 6)
        rows = max(1, min(rows, 8))
        pitch_z = 2 * vr + 0.05
        pair_gap = 2 * man_off                         # facing columns
        back_gap = 2 * vr + 0.14                       # back-to-back columns (frame post between)

        # ---------------- slot allocation: pair by pair, row by row; a stage always starts a fresh row,
        # a pair holds at most two stages (lower band -> bottom header, upper band -> top header)
        slots = []                                     # (stage, pair, row, col_in_pair)
        pair, row, col = 0, 0, 0
        stages_in_pair = {0: 0}
        for st in stages:
            if col != 0:
                row, col = row + 1, 0
            if row >= rows or stages_in_pair.get(pair, 0) >= 2:
                pair, row, col = pair + 1, 0, 0
            stages_in_pair[pair] = stages_in_pair.get(pair, 0) + 1
            for k in range(st["vessels"]):
                if row >= rows:
                    pair, row, col = pair + 1, 0, 0
                    stages_in_pair[pair] = 1
                slots.append((st, pair, row, col))
                col += 1
                if col == cpp:
                    row, col = row + 1, 0
        n_pairs = max(s[1] for s in slots) + 1
        y_edge = 1.5
        y_first = y_edge + (0.30 if classic else 0.55) + vr      # classic: front posts just 0.18 m behind the header ends
        y_col = {}
        y = y_first
        for p in range(n_pairs):
            y_col[cpp * p] = y
            if cpp == 2:
                y_col[cpp * p + 1] = y + pair_gap
                y = y + pair_gap + back_gap
            else:
                y = y + man_off + 0.12 + vr + 0.10         # own manifold on +Y, then the next column
        y_pairman = {p: y_col[cpp * p] + man_off for p in range(n_pairs)}
        yb_rack = (max(y_col.values()) + vr + 0.12) if cpp == 2 else (max(y_pairman.values()) + 0.14)
        yf_rack = y_first - vr - 0.12
        z0 = 0.45 + vr
        zs = [z0 + k * pitch_z for k in range(rows)]
        z_top = zs[-1] + vr
        # classic: an HPP bay (cartridge filter, feed EMFM, HPP bank; plus a booster bank when one belongs to
        # this end) inside the frame before the rack, and a reject / booster bay after it
        L_bay0 = (5.0 + (2.3 if boost_end[0] else 0.0)) if classic else 0.0
        L_bay1 = (3.4 if boost_end[1] else 2.2) if classic else 2.4
        x_m0 = (L_bay0 + 0.145) if classic else (2.6 if pump_bay == "alongside" else 9.2)   # corridor "end": feed train before the rack
        xc = x_m0 + port_x
        x_m1 = xc + port_x
        x_e0, x_e1 = xc - hl, xc + hl
        x_m = {0: x_m0, 1: x_m1}
        dxe = {0: -1.0, 1: 1.0}
        x_end = {0: x_e0, 1: x_e1}
        xb0, xb1 = 0.0, ((x_e1 + L_bay1) if classic else (x_m1 + 2.4))   # skid ends (base frame)
        y_lane = y_edge - 0.3                                  # end-bay lane for pump connections, in front of the header ends
        y_lane_h = y_edge - 0.6 if boost_end[0] else y_lane    # HPP discharge run keeps clear of a -X booster bank
        y_in = yf_rack + 0.45                                  # inlet / cartridge filter / pump suction line inside the bay

        # ---------------- vessels
        vessels = []
        for st, p, row, cip in slots:
            colg = cpp * p + cip
            sgn = 1.0 if cip == 0 else -1.0            # port side: towards the shared manifold
            R = ROT_Z90 if sgn > 0 else ROT_ZM90
            t = (xc, y_col[colg], zs[row])
            f = vessel_fits[st["stage"]]
            self.put(f, R, t, f"PV S{st['stage']}-{len([v for v in vessels if v['stage'] == st['stage']]) + 1}",
                     f"stage {st['stage']} {st['psi']} PSI {st.get('elems_per_vessel', 6)}E")
            vessels.append(dict(stage=st["stage"], pair=p, row=row, col=colg, sgn=sgn, x=xc, y=y_col[colg], z=zs[row],
                                y_port=y_col[colg] + sgn * port_off))
        # manifold segments: (pair, stage) -> rows
        segs = {}
        for v in vessels:
            segs.setdefault((v["pair"], v["stage"]), []).append(v)
        seg_conn = {}
        for p in range(n_pairs):
            here = sorted({s for (pp, s) in segs if pp == p}, key=lambda s: min(v["row"] for v in segs[(p, s)]))
            for i, s in enumerate(here):
                seg_conn[(p, s)] = "bottom" if (len(here) == 2 and i == 0) else "top"

        # header levels per end: nearer pairs get lower levels (their risers stop before farther runs)
        def feed_end(s):
            return 0 if s % 2 == 1 else 1
        headers = {0: [], 1: []}
        for s in range(1, n_st + 1):
            headers[feed_end(s)].append((s, "feed"))
            headers[1 - feed_end(s)].append((s, "conc"))
        z_hdr = {}
        z_bot = {}
        for e in (0, 1):
            def near(item):
                s = item[0]
                return min(y_pairman[p] for (p, ss) in segs if ss == s)
            top_items = [it for it in headers[e] if any(seg_conn[(p, it[0])] == "top" for (p, ss) in segs if ss == it[0])]
            bot_items = [it for it in headers[e] if any(seg_conn[(p, it[0])] == "bottom" for (p, ss) in segs if ss == it[0])]
            for k, it in enumerate(sorted(top_items, key=near)):
                z_hdr[(e,) + it] = z_top + 0.32 + 0.26 * k
            lanes = [0.32, 0.20, 0.08]
            for k, it in enumerate(sorted(bot_items, key=near)):
                z_bot[(e,) + it] = lanes[min(k, 2)]
        z_hdr_max = max(list(z_hdr.values()) + [z_top + 0.32])

        # ---------------- frames (native)
        def frames_step():
            sq80 = (FSEC("80x80x3"), (0.08, 0.08, 0.003))
            sq50 = (FSEC("50x50x3"), (0.05, 0.05, 0.003))
            rt = (FSEC("50x30x3"), (0.05, 0.03, 0.003))
            sec = sq80 if (frame_opt == "80x80" or (frame_opt == "auto" and n_v > 12)) else sq50
            xs_post = [x_e0 - 0.08, xc - 2.2, xc, xc + 2.2, x_e1 + 0.08]
            if cpp == 2:
                ys_post = [yf_rack] + [y_col[2 * p + 1] + vr + 0.07 for p in range(n_pairs - 1)] + [yb_rack]
            else:
                ys_post = [yf_rack] + [y_pairman[p] + 0.12 for p in range(n_pairs - 1)] + [yb_rack]
            seg = []
            for x in xs_post:
                for yy in ys_post:
                    seg.append(((x, yy, 0.04), (x, yy, z_top + 0.04)))
            for yy in ys_post:
                for z in zs:
                    seg.append(((xs_post[0], yy, z - vr - 0.04), (xs_post[-1], yy, z - vr - 0.04)))
                seg.append(((xs_post[0], yy, z_top + 0.04), (xs_post[-1], yy, z_top + 0.04)))
            if classic:
                # end bays inside the frame: posts at both skid ends, top rails over the full length, cross rails
                for yy in ys_post:
                    for x in (xb0 + 0.04, xb1 - 0.04):
                        seg.append(((x, yy, 0.04), (x, yy, z_top + 0.04)))
                    seg.append(((xb0 + 0.04, yy, z_top + 0.04), (xs_post[0], yy, z_top + 0.04)))
                    seg.append(((xs_post[-1], yy, z_top + 0.04), (xb1 - 0.04, yy, z_top + 0.04)))
                for x in (xb0 + 0.04, xb1 - 0.04):
                    seg.append(((x, yf_rack, z_top + 0.04), (x, yb_rack, z_top + 0.04)))
                yb0 = yf_rack
                # base frame of the whole skid
                for yy in (yf_rack, yb_rack):
                    seg.append(((xb0, yy, 0.04), (xb1, yy, 0.04)))
                for x in (xb0, xb1):
                    seg.append(((x, yf_rack, 0.04), (x, yb_rack, 0.04)))
                # separate base frame of the off-skid feed group (feed pumps, dosing unit, dosing tanks)
                if n_fp_total or with_dosing:
                    yg0, yg1 = (y_in - 1.9) if with_dosing else (y_in - 0.6), y_in + 0.8 + 0.9 * max(0, n_fp_total - 1) + 0.6
                    xg0, xg1 = -5.4, -0.6
                    for yy in (yg0, yg1):
                        seg.append(((xg0, yy, 0.04), (xg1, yy, 0.04)))
                    for x in (xg0, xg1):
                        seg.append(((x, yg0, 0.04), (x, yg1, 0.04)))
            else:
                # base frame around the whole footprint; dosing tanks sit on it too
                yb0 = -1.45
                for yy in (yb0, yf_rack, yb_rack):
                    seg.append(((xb0, yy, 0.04), (xb1, yy, 0.04)))
                for x in (xb0, xb1):
                    seg.append(((x, yb0, 0.04), (x, yb_rack, 0.04)))
            self.frames(sec[0], sec[1], seg, "FRAME " + ("80x80x3" if sec is sq80 else "50x50x3"))
            cross = []
            for x in xs_post:
                for z in zs:
                    cross.append(((x, yf_rack, z - vr - 0.04), (x, yb_rack, z - vr - 0.04)))
            xx = xb0 + 1.5
            while xx < xb1 - 0.5:
                if classic:
                    if not (xs_post[0] - 0.3 < xx < xs_post[-1] + 0.3):
                        cross.append(((xx, yf_rack, 0.04), (xx, yb_rack, 0.04)))
                else:
                    cross.append(((xx, yb0, 0.04), (xx, yf_rack, 0.04)))
                xx += 1.5
            self.frames(rt[0], rt[1], cross, "CROSS 50x30x3")
        self.step("frames", frames_step)

        # ---------------- manifolds + stage headers
        endcap = self.endcap
        seg_z = {}
        for (p, s), vs in segs.items():
            rmin, rmax = min(v["row"] for v in vs), max(v["row"] for v in vs)
            seg_z[(p, s)] = (zs[rmin], zs[rmax])

        def stubs_for(s, e):
            ex = x_m[e]
            for v in vessels:
                if v["stage"] != s:
                    continue
                p_port = (ex, v["y_port"], v["z"])
                self.vessel_stub(p_port, (0.0, v["sgn"], 0.0), dn_stub, f"PV S{s} {'feed' if e == feed_end(s) else 'conc'} port")

        def header(s, kind):
            """Stage header at its end: Y-run with tees/elbow down (or up) to each manifold segment.
            Returns the edge point where the interstage / feed / reject line connects."""
            e = feed_end(s) if kind == "feed" else 1 - feed_end(s)
            ex, dn = x_m[e], (stage_feed_dn(s) if kind == "feed" else stage_conc_dn(s))
            spec, tee, cap = self.pipe_spec(dn, "SCH-10" if feed_bar > 16 else "SCH-5"), self.tee(dn), endcap(dn)
            top = sorted([p for (p, ss) in segs if ss == s and seg_conn[(p, ss)] == "top"], key=lambda p: y_pairman[p])
            bot = sorted([p for (p, ss) in segs if ss == s and seg_conn[(p, ss)] == "bottom"], key=lambda p: y_pairman[p])
            edge_pts = []
            for group, level_map, down in ((top, z_hdr, True), (bot, z_bot, False)):
                if not group:
                    continue
                zl = level_map[(e, s, kind)]
                S = (ex, y_edge, zl)
                edge_pts.append(S)

                def seg_end_z(p):
                    zlo, zhi = seg_z[(p, s)]
                    return (zlo - 0.10) if down else (zhi + 0.12)
                last = group[-1]
                pts = [S, (ex, y_pairman[last], zl), (ex, y_pairman[last], seg_end_z(last))]
                inline = {0: []}
                for p in group[:-1]:
                    zend = seg_end_z(p)
                    bdir = (0.0, 0.0, -1.0) if down else (0.0, 0.0, 1.0)

                    def cb(b_out, bd, zend=zend, p=p):
                        r.route(spec, [b_out, (b_out[0], b_out[1], zend)], f"S{s} {kind.upper()} MANIFOLD P{p+1} DN{dn}", end=cap)
                    inline[0].append((y_pairman[p] - y_edge, ("tee", tee, bdir, cb), f"S{s} {kind.upper()} TEE P{p+1}"))
                r.route(spec, pts, f"S{s} {kind.upper()} HEADER DN{dn}", end=cap, inline=inline)
            return edge_pts

        edge = {}
        for s in range(1, n_st + 1):
            for kind in ("feed", "conc"):
                e = feed_end(s) if kind == "feed" else 1 - feed_end(s)
                self.step(f"stage {s} {kind} stubs", lambda s=s, e=e: stubs_for(s, e))
                pts = self.step(f"stage {s} {kind} header", lambda s=s, kind=kind: header(s, kind)) or []
                edge[(s, kind)] = pts

        def merge_edge(s, kind):
            """One connection point per stage/kind: when a stage has both a top and a bottom header at an
            end, a tee just outside the edge joins them - the top header runs into the tee, the riser from the
            bottom header comes up into its branch - and the tee's outer run port is the connection point.
            (The old riser stopped 0.3 m short of the top header: both hung open.)"""
            pts = edge.get((s, kind)) or []
            if not pts:
                return None
            if len(pts) == 1:
                return pts[0]
            e = feed_end(s) if kind == "feed" else 1 - feed_end(s)
            dn = stage_feed_dn(s) if kind == "feed" else stage_conc_dn(s)
            spec = self.pipe_spec(dn)
            hi_pt = max(pts, key=lambda q: q[2])
            lo_pt = min(pts, key=lambda q: q[2])
            dx = dxe[e]
            tee = self.tee(dn)
            a, b, _c = tee.tee_ports()
            half = sp.v_len(v_sub(b["c"], a["c"])) / 2
            x_j = x_m[e] + dx * max(0.3, half + 0.08)
            p_in = (x_j - dx * half, hi_pt[1], hi_pt[2])
            r.pipe(spec["pipe"], hi_pt, p_in, f"S{s} {kind.upper()} HEADER JOIN DN{dn} PIPE", axis=spec.get("axis", X))
            run_out, br_out = r.place_tee(tee, p_in, (dx, 0.0, 0.0), (0.0, 0.0, -1.0), f"S{s} {kind.upper()} RISER TEE")
            r.route(spec, [lo_pt, (br_out[0], lo_pt[1], lo_pt[2]), br_out], f"S{s} {kind.upper()} TOP/BOTTOM RISER DN{dn}")
            return run_out

        # ---------------- interstage jogs (PI/PT in & out, CIP branch) and booster banks
        boosters = {int(b.get("stage") or 0): b for b in (d.get("pumps") or {}).get("boosters") or [] if b.get("use", True)}

        def jog(s):
            O = merge_edge(s, "conc")
            S = merge_edge(s + 1, "feed")
            if O is None or S is None:
                raise RuntimeError("stage header connection points missing")
            e = 1 - feed_end(s)
            dx = dxe[e]
            dn_c, dn_f = stage_conc_dn(s), stage_feed_dn(s + 1)
            spec_c, spec_f = self.pipe_spec(dn_c), self.pipe_spec(dn_f)
            bar_c = float(stages[s - 1].get("feed_pressure_bar") or feed_bar)
            pt = self.pipt(bar_c)
            x_j = x_m[e] + dx * 0.45
            if abs(O[0] - x_m[e]) > 0.01:
                x_j = O[0] + dx * 0.3
            b = boosters.get(s + 1)
            if b is None:
                pts = [O, (x_j, O[1], O[2]), (x_j, O[1], S[2]), S]
                mid = abs(S[2] - O[2])
                side = (dx, 0.0, 0.0)
                inline = {0: [(0.12, ("terminal", pt, Z), f"PI/PT S{s} OUT")], 1: [],
                          2: [(0.15, ("terminal", pt, Z), f"PI/PT S{s+1} IN")]}
                if cip_conn:
                    inline[1].append((mid / 2, ("tee", self.tee(dn_c), side, lambda b_out, bd, dn=dn_c, s=s: r.route(self.pipe_spec(dn), [b_out, v_add(b_out, v_mul(bd, 0.45))], f"S{s} CIP CONNECTION DN{dn}", inline={0: [(0.08, self.bfv(dn), f"CIP BFV S{s}")]}, end=self.endcap(dn))), f"S{s} CIP TEE"))
                if dn_c != dn_f:
                    inline[1].insert(0, (max(0.12, mid - 0.3), self.adapt(dn_c, dn_f), f"S{s}/{s+1} REDUCER DN{dn_c}x{dn_f}"))
                r.route(spec_c, pts, f"S{s} CONC -> S{s+1} FEED DN{dn_c}", inline=inline)
            elif classic:
                # booster bank on the floor inside the end bay, pumps spread into the rack width from the
                # front lane; suction from the concentrate header end, discharge riser back to the next header
                fit = self.pump(b.get("model") or b.get("family") or "CRN 32", b.get("flow_m3h"), f"BOOSTER S{s+1}")
                n_w, n_sb = int(b.get("working", 1) or 1), int(b.get("standby", 0) or 0)
                x_sh = x_m[e] + dx * 1.0
                x_a = x_m[e] + dx * 0.25
                inlet = [O, (x_a, O[1], O[2]), (x_a, y_lane, O[2]), (x_sh, y_lane, O[2])]
                inline_in = {0: [(0.12, ("terminal", pt, Z), f"PI/PT S{s} OUT")]}
                r.route(spec_c, inlet, f"S{s} CONC TO BOOSTER DN{dn_c}", inline=inline_in)
                if abs(S[0] - x_m[e]) > 0.01:
                    # S is the outer run port of the next stage's top/bottom riser tee: come in along its axis
                    xa = S[0] + dx * 0.45
                    back = [(xa, y_lane, S[2]), (xa, S[1], S[2]), S]
                else:
                    back = [(x_m[e], y_lane, S[2]), S]
                self.pump_bank(fit, n_w + n_sb, n_w, dx, x_sh, y_lane + 0.75, -0.9, [inlet[-1]],
                               lambda x_dh, z_d, back=back: [(x_dh, y_lane, S[2])] + back, dn_c, dn_f, f"BOOSTER S{s+1}",
                               suction="bv", discharge="nrv_axial",
                               outlet_inline={0: [(0.3, ("terminal", pt, (dx, 0.0, 0.0)), f"PI/PT S{s+1} IN")]})
            else:
                fit = self.pump(b.get("model") or b.get("family") or "CRN 32", b.get("flow_m3h"), f"BOOSTER S{s+1}")
                n_w, n_sb = int(b.get("working", 1) or 1), int(b.get("standby", 0) or 0)
                x_sh = x_m[e] + dx * 1.0
                inlet = [O, (x_sh, O[1], O[2])]
                inline_in = {0: [(0.15, ("terminal", pt, Z), f"PI/PT S{s} OUT")]}
                r.route(spec_c, inlet, f"S{s} CONC TO BOOSTER DN{dn_c}", inline=inline_in)
                # discharge header (DN of the next stage feed) continues: up the edge riser and into S
                self.pump_bank(fit, n_w + n_sb, n_w, dx, x_sh, y_edge - 0.5, 0.85, [inlet[-1]],
                               lambda x_dh, z_d: [(x_dh, y_edge, S[2]), S], dn_c, dn_f, f"BOOSTER S{s+1}",
                               suction="bv", discharge="nrv_axial",
                               outlet_inline={0: [(0.3, ("terminal", pt, (dx, 0.0, 0.0)), f"PI/PT S{s+1} IN")]})
        for s in range(1, n_st):
            self.step(f"interstage {s}->{s+1}", lambda s=s: jog(s))

        # ---------------- feed train alongside the rack (flow +X), HPP bank -> stage 1 feed header
        y_line = 1.25
        z_line = 0.5
        S1 = None

        def feed_train():
            nonlocal S1
            S1 = merge_edge(1, "feed")
            fp = (d.get("pumps") or {}).get("feed_pump") or {}
            hpp = (d.get("pumps") or {}).get("hpp") or {}
            spec_in, spec_del, spec_feed = self.pipe_spec(dn_fp_suc, "SCH-5"), self.pipe_spec(dn_fp_del, "SCH-5"), self.pipe_spec(dn_feed, "SCH-5")
            x = 0.25
            # inlet with BFV at the skid edge -> feed pump bank
            n_fp = int(fp.get("working", 1) or 1) + int(fp.get("standby", 1) or 1) if fp else 0
            if fp:
                fit = self.pump(fp.get("model") or fp.get("family") or "NB 65", fp.get("flow_m3h") or proc.get("feed_m3h"), "RO FEED PUMP")
                x_sh = 2.3
                inlet = [(0.0, y_line, z_line), (x_sh, y_line, z_line)]
                r.route(spec_in, inlet, f"RO FEED INLET DN{dn_fp_suc}", inline={0: [(0.35, self.bfv(dn_fp_suc), "BFV-101 RO FEED INLET")]})
                # the delivery header (DN dn_fp_del) rises/drops to the feed line level and turns +X
                info = self.pump_bank(fit, n_fp, int(fp.get("working", 1) or 1), 1.0, x_sh, 0.9, 0.85, [inlet[-1]],
                                      lambda x_dh, z_d: [(x_dh, y_line, z_line), (x_dh + 0.3, y_line, z_line)],
                                      dn_fp_suc, dn_fp_del, "RO FEED PUMP", suction="bfv", discharge="nrv")
                x = info["end"][0]
            else:
                r.route(spec_del, [(0.0, y_line, z_line), (2.4, y_line, z_line)], f"RO FEED INLET DN{dn_fp_del}", inline={0: [(0.35, self.bfv(dn_fp_del), "BFV-101 RO FEED INLET")]})
                x = 2.4
            # dosing unit + static mixer spools, pH, PI/PT, cartridge filter, PI/PT, EMFM, HPP suction header
            idu = self.spool(dn_fp_del, 0.45, f"INLINE DOSING UNIT DN{dn_fp_del}x3xDN15")
            mixer = self.spool(dn_fp_del, 0.55, f"STATIC MIXER DN{dn_fp_del} SS316L")
            mta15 = self.mta(15)
            ph = self.ph_sensor()
            pt_pre = self.pipt(6 if feed_bar < 8 else 16)
            x_cf = x + 2.7
            cf_dia = 0.55 if (proc.get("feed_m3h") or 0) > 60 else 0.42
            cf_h = 1.7
            cf_path = se.make_cylinder(os.path.join(self.parts, "CARTRIDGE_FILTER_HOUSING_SS316.par"), cf_dia, cf_h, description=f"CARTRIDGE FILTER {d['prefilter'].get('type', '')}", MOC="SS316")
            cf = sp.Fitting(cf_path, "cf", dn_feed, ports=[dict(c=(-cf_dia / 2, z_line, 0.0), n=(-1.0, 0.0, 0.0), r=OD[dn_feed] / 2), dict(c=(cf_dia / 2, z_line, 0.0), n=(1.0, 0.0, 0.0), r=OD[dn_feed] / 2)],
                            info=dict(bbox=((-cf_dia / 2, 0, -cf_dia / 2), (cf_dia / 2, cf_h, cf_dia / 2)), ports=[]))
            self.put(cf, ROT_RX90, (x_cf, y_line, 0.0), "CARTRIDGE FILTER", d["prefilter"].get("type", ""))
            self.todo.append("cartridge filter housing is a labelled placeholder (no multi-cartridge SS housing on the share)")
            comps = [(0.15, idu, "IDU INLINE DOSING UNIT"), (0.30, ("stub", mta15, Z, 0.05), "DOSING STUB 1 DN15"), (0.42, ("stub", mta15, Z, 0.05), "DOSING STUB 2 DN15"),
                     (0.54, ("stub", mta15, Z, 0.05), "DOSING STUB 3 DN15"), (0.75, mixer, "STATIC MIXER"), (1.55, ("terminal", pt_pre, pt_up), "PI/PT-101 PRE-FILTER IN")]
            if ph is not None:
                comps.append((1.42, ("terminal", ph, Z), "pH SENSOR pH-101"))
            if dn_fp_del != dn_feed:
                comps.append((1.9, self.adapt(dn_fp_del, dn_feed), f"REDUCER DN{dn_fp_del}x{dn_feed}"))
            outs = r.route(spec_del, [(x, y_line, z_line), (x_cf - cf_dia / 2, y_line, z_line)], f"FEED LINE TO CARTRIDGE FILTER DN{dn_fp_del}", inline={0: comps})
            self.dosing_stubs = [outs.get(f"DOSING STUB {k} DN15") for k in (1, 2, 3)]
            # cartridge filter outlet -> PI/PT -> EMFM -> HPP bank
            emfm = self.emfm(dn_feed)
            x_out = x_cf + cf_dia / 2
            hp_fit = self.pump(hpp.get("model") or hpp.get("family") or "CRN 64", hpp.get("flow_m3h") or proc.get("hpp_flow_m3h"), "HPP")
            n_w, n_sb = int(hpp.get("working", 1) or 1), int(hpp.get("standby", 0) or 0)
            x_sh_h = x_out + 1.6
            comps = [(0.2, ("terminal", pt_pre, pt_up), "PI/PT-102 PRE-FILTER OUT"), (0.55, emfm, f"EMFM FT-101 FEED DN{dn_feed}")]
            if dn_feed != dn_hpp_suc:
                comps.append((1.15, self.adapt(dn_feed, dn_hpp_suc), f"REDUCER DN{dn_feed}x{dn_hpp_suc}"))
            inlet = [(x_out, y_line, z_line), (x_sh_h, y_line, z_line)]
            r.route(spec_feed, inlet, f"CARTRIDGE FILTER OUTLET DN{dn_feed}", inline={0: comps})
            z_h1 = S1[2]
            pt_s1 = self.pipt(feed_bar)
            # HPP discharge header (DN of the stage-1 feed) rises at the bank, runs to the corridor edge and
            # along -X into the stage-1 feed header source S1
            self.pump_bank(hp_fit, n_w + n_sb, n_w, 1.0, x_sh_h, 0.9, 0.9, [inlet[-1]],
                           lambda x_dh, z_d: [(x_dh, y_line, z_h1), (x_dh, y_edge, z_h1), S1],
                           dn_hpp_suc, dn_hpp_del, "HPP", suction="bv", discharge="nrv_axial",
                           outlet_inline={0: [(0.4, ("terminal", pt_s1, X), "PI/PT-103 HPP DISCHARGE")], 2: [(0.5, ("terminal", pt_s1, Z), "PI/PT S1 IN")]})
        def feed_train_classic():
            """WTT standard: feed pumps, inline dosing unit, static mixer, pH and PI/PT off-skid before the
            skid end; on the skid an inlet BFV at the edge, the cartridge filter, PI/PT, the feed EMFM and the
            HPP bank inside the HPP bay (pumps spread into the rack width); the HPP discharge runs along the
            front lane to the manifold line, rises there and enters the stage-1 feed header."""
            nonlocal S1
            S1 = merge_edge(1, "feed")
            fp = (d.get("pumps") or {}).get("feed_pump") or {}
            hpp = (d.get("pumps") or {}).get("hpp") or {}
            spec_in, spec_del, spec_feed = self.pipe_spec(dn_fp_suc, "SCH-5"), self.pipe_spec(dn_fp_del, "SCH-5"), self.pipe_spec(dn_feed, "SCH-5")
            z_h1 = S1[2]
            # --- off-skid feed group: inlet BFV -> feed pump bank -> dosing unit / mixer / pH / PI-PT -> skid edge
            if fp:
                fit = self.pump(fp.get("model") or fp.get("family") or "NB 65", fp.get("flow_m3h") or proc.get("feed_m3h"), "RO FEED PUMP")
                n_fp = int(fp.get("working", 1) or 1) + int(fp.get("standby", 1) or 1)
                x_sh = -4.9
                inlet = [(-6.0, y_in, z_line), (x_sh, y_in, z_line)]
                r.route(spec_in, inlet, f"RO FEED INLET DN{dn_fp_suc}", inline={0: [(0.35, self.bfv(dn_fp_suc), "BFV-101 RO FEED INLET")]})
                info = self.pump_bank(fit, n_fp, int(fp.get("working", 1) or 1), 1.0, x_sh, y_in + 0.8, -0.9, [inlet[-1]],
                                      lambda x_dh, z_d: [(x_dh, y_in, z_line), (x_dh + 0.3, y_in, z_line)],
                                      dn_fp_suc, dn_fp_del, "RO FEED PUMP", suction="bfv", discharge="nrv")
                x = info["end"][0]
            else:
                x = -2.6
                r.route(spec_del, [(-3.6, y_in, z_line), (x, y_in, z_line)], f"RO FEED INLET DN{dn_fp_del}", inline={0: [(0.35, self.bfv(dn_fp_del), "BFV-101 RO FEED INLET")]})
            idu = self.spool(dn_fp_del, 0.45, f"INLINE DOSING UNIT DN{dn_fp_del}x3xDN15")
            mixer = self.spool(dn_fp_del, 0.55, f"STATIC MIXER DN{dn_fp_del} SS316L")
            mta15 = self.mta(15)
            ph = self.ph_sensor()
            pt_pre = self.pipt(6 if feed_bar < 8 else 16)
            comps = [(0.15, idu, "IDU INLINE DOSING UNIT"), (0.30, ("stub", mta15, Z, 0.05), "DOSING STUB 1 DN15"), (0.42, ("stub", mta15, Z, 0.05), "DOSING STUB 2 DN15"),
                     (0.54, ("stub", mta15, Z, 0.05), "DOSING STUB 3 DN15"), (0.75, mixer, "STATIC MIXER"), (1.55, ("terminal", pt_pre, pt_up), "PI/PT-101 PRE-FILTER IN")]
            if ph is not None:
                comps.append((1.42, ("terminal", ph, Z), "pH SENSOR pH-101"))
            if dn_fp_del != dn_feed:
                comps.append((1.9, self.adapt(dn_fp_del, dn_feed), f"REDUCER DN{dn_fp_del}x{dn_feed}"))
            outs = r.route(spec_del, [(x, y_in, z_line), (xb0, y_in, z_line)], f"FEED LINE TO SKID DN{dn_fp_del}", inline={0: comps})
            self.dosing_stubs = [outs.get(f"DOSING STUB {k} DN15") for k in (1, 2, 3)]
            # --- on the skid: inlet BFV at the edge, cartridge filter, PI/PT, EMFM, HPP bank
            cf_dia = 0.55 if (proc.get("feed_m3h") or 0) > 60 else 0.42
            cf_h = 1.7
            cf_path = se.make_cylinder(os.path.join(self.parts, "CARTRIDGE_FILTER_HOUSING_SS316.par"), cf_dia, cf_h, description=f"CARTRIDGE FILTER {d['prefilter'].get('type', '')}", MOC="SS316")
            cf = sp.Fitting(cf_path, "cf", dn_feed, ports=[dict(c=(-cf_dia / 2, z_line, 0.0), n=(-1.0, 0.0, 0.0), r=OD[dn_feed] / 2), dict(c=(cf_dia / 2, z_line, 0.0), n=(1.0, 0.0, 0.0), r=OD[dn_feed] / 2)],
                            info=dict(bbox=((-cf_dia / 2, 0, -cf_dia / 2), (cf_dia / 2, cf_h, cf_dia / 2)), ports=[]))
            x_cf = xb0 + 0.75 + cf_dia / 2
            r.route(spec_feed, [(xb0, y_in, z_line), (x_cf - cf_dia / 2, y_in, z_line)], f"SKID INLET DN{dn_feed}", inline={0: [(0.3, self.bfv(dn_feed), f"BFV-102 SKID INLET DN{dn_feed}")]})
            self.put(cf, ROT_RX90, (x_cf, y_in, 0.0), "CARTRIDGE FILTER", d["prefilter"].get("type", ""))
            self.todo.append("cartridge filter housing is a labelled placeholder (no multi-cartridge SS housing on the share)")
            emfm = self.emfm(dn_feed)
            x_out = x_cf + cf_dia / 2
            hp_fit = self.pump(hpp.get("model") or hpp.get("family") or "CRN 64", hpp.get("flow_m3h") or proc.get("hpp_flow_m3h"), "HPP")
            n_w, n_sb = int(hpp.get("working", 1) or 1), int(hpp.get("standby", 0) or 0)
            x_sh_h = x_out + 1.3
            comps = [(0.2, ("terminal", pt_pre, pt_up), "PI/PT-102 PRE-FILTER OUT"), (0.55, emfm, f"EMFM FT-101 FEED DN{dn_feed}")]
            if dn_feed != dn_hpp_suc:
                comps.append((1.0, self.adapt(dn_feed, dn_hpp_suc), f"REDUCER DN{dn_feed}x{dn_hpp_suc}"))
            inlet = [(x_out, y_in, z_line), (x_sh_h, y_in, z_line)]
            r.route(spec_feed, inlet, f"CARTRIDGE FILTER OUTLET DN{dn_feed}", inline={0: comps})
            pt_s1 = self.pipt(feed_bar)

            def hpp_out(x_dh, z_d):
                # along the front lane to the manifold line, then into S1.  Two 90 deg elbows need room: a
                # level change smaller than that (0.4 -> 0.32 m on WTT-0825) rises first and drops at the end
                jog = 2.2 * OD[dn_hpp_del] + 0.05
                if abs(S1[0] - x_m0) > 0.01:
                    # S1 is the outer run port of the top/bottom riser tee: come in along its axis from outside
                    xs = S1[0] + dxe[feed_end(1)] * 0.45
                    tail = [(xs, S1[1], z_h1), S1]
                else:
                    xs = S1[0]
                    tail = [S1]
                if abs(z_d - z_h1) < 0.004:
                    head = [(x_dh, y_lane_h, z_d), (xs, y_lane_h, z_d)]
                elif abs(z_d - z_h1) >= jog:
                    head = [(x_dh, y_lane_h, z_d), (xs, y_lane_h, z_d), (xs, y_lane_h, z_h1)]
                else:
                    z_up = max(z_d, z_h1) + jog
                    head = [(x_dh, y_lane_h, z_d), (x_dh, y_lane_h, z_up), (xs, y_lane_h, z_up), (xs, y_lane_h, z_h1)]
                return head + tail
            self.pump_bank(hp_fit, n_w + n_sb, n_w, 1.0, x_sh_h, y_in + 0.8, -0.9, [inlet[-1]], hpp_out,
                           dn_hpp_suc, dn_hpp_del, "HPP", suction="bv", discharge="nrv_axial",
                           outlet_inline={0: [(0.4, ("terminal", pt_s1, X), "PI/PT-103 HPP DISCHARGE")], -1: [(0.3, ("terminal", pt_s1, Z), "PI/PT S1 IN")]})
        self.step("feed train", feed_train_classic if classic else feed_train)

        # ---------------- reject throttling at the last concentrate outlet
        def reject():
            O = merge_edge(n_st, "conc")
            if O is None:
                raise RuntimeError("last stage concentrate point missing")
            e = 1 - feed_end(n_st)
            dx = dxe[e]
            dn_c = stage_conc_dn(n_st)
            dn = dn_rej
            bar = float(stages[-1].get("feed_pressure_bar") or feed_bar)
            spec = self.pipe_spec(dn, "SCH-10")
            x_j = O[0] + dx * (0.75 if classic else 0.35)   # classic: clear of the interstage jog column
            y_r = y_edge + 0.25
            x_out = xb0 if e == 0 else xb1
            pts = [O, (x_j, O[1], O[2]), (x_j, y_r, O[2]), (x_j, y_r, 0.6), (x_out, y_r, 0.6)]
            inline = {0: [(0.12, ("terminal", self.pipt(bar), Z), f"PI/PT S{n_st} OUT")], 4: []}
            run = abs(x_out - x_j)
            inline[4] = [(0.25, self.pbv(dn, 16 if bar <= 16 else 40), f"PBV-401 REJECT DN{dn}"), (min(run - 0.4, 0.95), self.agv(dn), f"AGV-401 REJECT CONTROL DN{dn}"),
                         (min(run - 0.25, 1.55), self.bfv(dn) if dn >= 40 else self.bv3p(dn), f"BFV-402 REJECT ISOLATION DN{dn}"), (min(run - 0.15, 1.9), ("terminal", self.pipt(bar), pt_up), "PI/PT-401 REJECT")]
            if dn_c != dn:
                inline[0].append((0.25, self.adapt(dn_c, dn), f"REDUCER DN{dn_c}x{dn}"))
            r.route(spec, pts, f"REJECT THROTTLING DN{dn}", inline=inline)
        self.step("reject throttling", reject)

        # ---------------- permeate: per-stage headers at both ends (above the rack), lanes, collector
        collar = self.collar()
        hose = self.pipe_spec(25, "SCH-5")

        def permeate_front():
            """WTT standard (stage flow meters visible on the skid front, as on the old Bhilwara WTT-0447 and
            Vishveswara WTT-0675 skids): per-stage permeate headers above the rack at
            both vessel ends (collar per vessel end, hoses rise to them); every stage line comes down the
            corridor face of the skid and runs along X at its own operator-height level with the stage
            EMFM at one common x, so the flow meters form a vertical stack on the skid front (stage 1
            lowest); a vertical collector at the skid front corner takes the lanes through tees and leaves
            low along the front to the skid edge with PI/PT and isolation valve."""
            z_hdr = z_hdr_max + 0.35
            dz = max(0.3, min(0.35, (z_top - 0.35 - 0.9) / max(1, n_st - 1)))  # stage lanes 0.3-0.35 m apart, stage 1 at 0.9 m
            z_lane = {s: 0.9 + dz * (s - 1) for s in range(1, n_st + 1)}
            y_c = yf_rack - 0.2                                           # vertical collector, just off the front frame
            y_s = {s: y_c - 0.22 - 0.14 * (s - 1) for s in range(1, n_st + 1)}   # lanes hug the rack front (pumps are further out)
            x_col = x_end[0] + (0.6 if classic else 0.15)                 # classic: clear of the header-end column at x_m0
            x_fm = x_col + 0.5                                            # every stage EMFM at this x
            x_drop = {s: x_col + 1.0 + 0.25 * (s - 1) for s in range(1, n_st + 1)}
            z_c = 0.6
            spec_c = self.pipe_spec(dn_perm_common, "SCH-5")
            tee_c = self.tee(dn_perm_common)
            z_top_c = max(z_lane.values()) + 0.25
            pts = [(x_col, y_c, z_top_c), (x_col, y_c, z_c), (xb0, y_c, z_c)]
            inline = {0: [(z_top_c - z_lane[s], ("tee", tee_c, (0.0, -1.0, 0.0), None), f"PERMEATE COLLECTOR TEE S{s}") for s in range(1, n_st + 1)],
                      1: [(0.6, ("terminal", self.pipt(6), pt_up), "PI/PT-501 PERMEATE"),
                          (0.95, self.bfv(dn_perm_common) if dn_perm_common >= 40 else self.bv3p(dn_perm_common), f"BFV-501 PERMEATE OUT DN{dn_perm_common}")]}
            outs = r.route(spec_c, pts, f"COMMON PERMEATE COLLECTOR DN{dn_perm_common}", start=self.endcap(dn_perm_common), inline=inline)
            for s in range(1, n_st + 1):
                dn = stage_perm_dn(s)
                spec = self.pipe_spec(dn, "SCH-5")
                vs = [v for v in vessels if v["stage"] == s]
                y_cap = max(v["y"] for v in vs) + 0.2
                xp = {e: x_end[e] + dxe[e] * (0.15 + 0.16 * (s - 1)) for e in (0, 1)}
                em = self.emfm(dn)
                b_col = outs[f"PERMEATE COLLECTOR TEE S{s}"][0]

                def collars_for(e):
                    return [(abs((v["y"] + (v["row"] - (rows - 1) / 2) * 0.05) - y_cap), ("terminal", collar, v_neg(Z)),
                             f"HOSE COLLAR DN25 S{s} r{v['row']+1}c{v['col']+1} {'-X' if e == 0 else '+X'}") for v in vs]
                # -X end header: capped far end, along -Y over the rack, +X to the drop, down the front to the
                # lane, -X through the EMFM (and reducer), +Y into the collector tee
                xd, zs_, ys_ = x_drop[s], z_lane[s], y_s[s]
                tee_j = self.tee(dn)
                pts_m = [(xp[0], y_cap, z_hdr), (xp[0], ys_, z_hdr), (xd, ys_, z_hdr), (xd, ys_, zs_), (x_col, ys_, zs_), b_col]
                lane = [(xd - x_fm, em, f"EMFM FT-50{s} PERMEATE S{s} DN{dn}")]
                if dn != dn_perm_common:
                    lane.append((xd - x_fm + 0.35, self.adapt(dn, dn_perm_common), f"REDUCER DN{dn}x{dn_perm_common}"))
                outs2 = r.route(spec, pts_m, f"S{s} PERMEATE HEADER -X DN{dn}", start=self.endcap(dn),
                                inline={0: collars_for(0), 2: [(0.3, ("tee", tee_j, (1.0, 0.0, 0.0), None), f"S{s} PERMEATE JOIN TEE")], 3: lane})
                b_j = outs2[f"S{s} PERMEATE JOIN TEE"][0]
                # +X end header: capped far end, along -Y, a short drop, -X along the skid top into the join tee
                pts_p = [(xp[1], y_cap, z_hdr), (xp[1], ys_, z_hdr), (xp[1], ys_, b_j[2]), b_j]
                r.route(spec, pts_p, f"S{s} PERMEATE HEADER +X DN{dn}", start=self.endcap(dn), inline={0: collars_for(1)})
                for v in vs:
                    for e in (0, 1):
                        dy = (v["row"] - (rows - 1) / 2) * 0.05
                        p0 = (x_end[e], v["y"], v["z"])
                        p1 = (xp[e], v["y"], v["z"])
                        p2 = (xp[e], v["y"] + dy, v["z"])
                        p3 = (xp[e], v["y"] + dy, z_hdr - OD[dn] / 2 - 0.02)
                        for a_, b_ in ((p0, p1), (p1, p2), (p2, p3)):
                            r.pipe(hose["pipe"], a_, b_, "HOSE DN25", "flexible permeate hose (straight placeholder)", axis=hose["axis"])

        def permeate():
            """Per-stage permeate headers at both vessel ends with a hose collar per vessel end, stage lanes
            with one EMFM per stage, common collector.  permeate_level "front" (default, WTT standard): see
            permeate_front.  "top": everything above the stage headers, lanes over the corridor.  "mid":
            headers and lanes at operator height (~1.6 m) with the lanes on the far (+Y) side of the rack."""
            if perm_level == "front":
                return permeate_front()
            mid = perm_level == "mid"
            z_perm = max(1.25, min(z_top - 0.25, 1.65)) if mid else z_hdr_max + 0.35
            near = sorted(range(1, n_st + 1), key=lambda s: min(v["y"] for v in vessels if v["stage"] == s))
            rank = {s: i for i, s in enumerate(near)}
            if mid:
                y_lane = {s: yb_rack + 0.3 + 0.16 * rank[s] for s in near}        # far side, nearest stage innermost
            else:
                y_lane = {s: y_edge - 0.3 - 0.16 * rank[s] for s in near}
            x_col = x_end[0] - 0.15 - 0.16 * (n_st - 1) - 0.4
            lane_order = sorted(near, key=lambda s: y_lane[s])                     # collector runs from max y to y_out
            s_far = lane_order[-1]
            # common collector first (tees give the stage lane end points)
            spec_c = self.pipe_spec(dn_perm_common, "SCH-5")
            tee_c = self.tee(dn_perm_common)
            y_out = -0.4
            pts = [(x_col, y_lane[s_far], z_perm), (x_col, y_out, z_perm), (x_col, y_out, 0.5), (0.0, y_out, 0.5)]
            inline = {0: [], 3: [(0.6, ("terminal", self.pipt(6), pt_up), "PI/PT-501 PERMEATE"), (0.9, self.bfv(dn_perm_common) if dn_perm_common >= 40 else self.bv3p(dn_perm_common), f"BFV-501 PERMEATE OUT DN{dn_perm_common}")]}
            for s in lane_order[:-1]:
                inline[0].append((y_lane[s_far] - y_lane[s], ("tee", tee_c, (1.0, 0.0, 0.0), None), f"PERMEATE COLLECTOR TEE S{s}"))
            outs = r.route(spec_c, pts, f"COMMON PERMEATE DN{dn_perm_common}", start=self.endcap(dn_perm_common), inline=inline)
            lane_end = {s: outs[f"PERMEATE COLLECTOR TEE S{s}"][0] for s in lane_order[:-1]}
            lane_end[s_far] = pts[0]
            for s in near:
                dn = stage_perm_dn(s)
                spec = self.pipe_spec(dn, "SCH-5")
                vs = [v for v in vessels if v["stage"] == s]
                ymin, ymax = min(v["y"] for v in vs) - 0.2, max(v["y"] for v in vs) + 0.2
                xp = {e: x_end[e] + dxe[e] * (0.15 + 0.16 * rank[s]) for e in (0, 1)}
                # the header runs from its capped end (far side for "top", corridor side for "mid") towards the lane
                y_cap = ymin if mid else ymax
                em = self.emfm(dn)

                def collars_for(e):
                    out = []
                    for v in vs:
                        dy = (v["row"] - (rows - 1) / 2) * 0.05
                        side = Z if (mid and v["z"] < z_perm) else v_neg(Z)       # collar on top when the hose rises to it
                        out.append((abs((v["y"] + dy) - y_cap), ("terminal", collar, side), f"HOSE COLLAR DN25 S{s} r{v['row']+1}c{v['col']+1} {'-X' if e == 0 else '+X'}"))
                    return out
                # +X end header first: capped end, along Y to the lane, then along -X to the -X end join tee
                pts_e = [(xp[1], y_cap, z_perm), (xp[1], y_lane[s], z_perm), (xp[0], y_lane[s], z_perm)]
                r.route(spec, pts_e, f"S{s} PERMEATE HEADER +X DN{dn}", start=self.endcap(dn), inline={0: collars_for(1)})
                plus_end = pts_e[-1]
                # -X end header: capped end, along Y to the lane, join tee, EMFM, reducer, into the collector tee
                tee_j = self.tee(dn)
                pts_e = [(xp[0], y_cap, z_perm), (xp[0], y_lane[s], z_perm), lane_end[s]]
                run = abs(lane_end[s][0] - xp[0])
                comps = [(0.12, ("tee", tee_j, (1.0, 0.0, 0.0), None), f"S{s} PERMEATE JOIN TEE"), (min(run - 0.35, 0.9), em, f"EMFM FT-50{s} PERMEATE S{s} DN{dn}")]
                if dn != dn_perm_common:
                    comps.append((min(run - 0.15, 1.35), self.adapt(dn, dn_perm_common), f"REDUCER DN{dn}x{dn_perm_common}"))
                outs2 = r.route(spec, pts_e, f"S{s} PERMEATE HEADER -X DN{dn}", start=self.endcap(dn), inline={0: collars_for(0), 1: comps})
                b_out = outs2[f"S{s} PERMEATE JOIN TEE"][0]
                r.route(spec, [(plus_end[0], b_out[1], b_out[2]), b_out], f"S{s} PERMEATE LANE +X->-X DN{dn}")
                # hoses: vessel end port -> out to the header x -> sideways to the collar y -> up/down to the collar
                for v in vs:
                    for e in (0, 1):
                        dy = (v["row"] - (rows - 1) / 2) * 0.05
                        up = mid and v["z"] < z_perm
                        p0 = (x_end[e], v["y"], v["z"])
                        p1 = (xp[e], v["y"], v["z"])
                        p2 = (xp[e], v["y"] + dy, v["z"])
                        p3 = (xp[e], v["y"] + dy, z_perm + (OD[dn] / 2 + 0.02) * (1 if up else -1))
                        for a_, b_ in ((p0, p1), (p1, p2), (p2, p3)):
                            r.pipe(hose["pipe"], a_, b_, "HOSE DN25", "flexible permeate hose (straight placeholder)", axis=hose["axis"])
        self.step("permeate", permeate)

        # ---------------- dosing (3 tanks + 3 pumps) with DN15 lines to the dosing unit, CIP tank + pump
        def dosing():
            stubs = getattr(self, "dosing_stubs", None) or []
            spec15 = self.pipe_spec(15, "SCH-10")
            names = ["ACID (H2SO4)", "ANTISCALANT", "SMBS / BIOCIDE"]
            # classic: tanks and pumps in the off-skid feed group, in front of the feed pumps; corridor: on the base frame
            x0 = -4.7 if classic else 3.3
            y_t, y_p = (y_in - 1.35, y_in - 0.7) if classic else (-0.95, -0.35)
            for k in (range(3) if with_dosing else []):
                xk = x0 + 0.9 * k
                tank = se_tanks.make_tank(os.path.join(self.parts, "DOSING_TANK_450L_HDPE.par"), 450, "dosing", moc="HDPE")
                se_tanks.colour(r.asm, r.put(tank, ROT_RX90, (xk, y_t, 0.0), f"DOSING TANK-{k+1}", f"{names[k]} 450 L HDPE"), "dosing")
                pump = se_tanks.make_dosing_pump(os.path.join(self.parts, "DOSING_PUMP_DIAPHRAGM.par"))
                se_tanks.colour(r.asm, r.put(pump, ROT_RX90, (xk, y_p, 0.0), f"DOSING PUMP-{k+1}", f"{names[k]}"), "pump")
                if k < len(stubs) and stubs[k]:
                    s_out, s_dir = stubs[k]
                    p_top = v_add(s_out, (0.0, 0.0, 0.0))
                    pts = [(xk, y_p, 0.26), (xk, y_p, 0.95), (xk, p_top[1], 0.95), (p_top[0], p_top[1], 0.95), p_top]
                    r.route(spec15, pts, f"DOSING LINE {k+1} DN15", inline={0: [(0.2, self.bv3p(15), f"BV DOSING {k+1} DN15")]})
            if not with_cip:
                return
            liters = int((d.get("cip") or {}).get("tank_liters") or 3000)
            dia = se_tanks.tank_size(liters, "cip")[0] + 0.22          # with its nozzles
            cip = se_tanks.make_tank(os.path.join(self.parts, f"CIP_TANK_{liters}L_LLDPE.par"), liters, "cip", moc="LLDPE")
            x_cip = (xb1 + 0.6 + dia / 2) if classic else (x_m1 + 1.4)   # classic: beyond the far end, off-skid
            se_tanks.colour(r.asm, r.put(cip, ROT_RX90, (x_cip, yb_rack - dia / 2 - 0.2, 0.0), "CIP TANK", f"{liters} L LLDPE"), "cip")
            cp = self.pump("NB 65", (d.get("cip") or {}).get("flow_m3h"), "CIP PUMP")
            self.place_pump(cp, x_cip, yb_rack - dia - 1.0, 1.0, "CIP PUMP", "CIP pump (library NB/NK)")
            self.todo.append("CIP lines from the CIP pump to the stage CIP connections, CIP cartridge filter")
        self.step("dosing and CIP", dosing)

        self.todo += ["level transmitters / floats on the dosing and CIP tanks", "control panel, cable trays, drains and sampling points",
                      "replace straight hose placeholders with routed hoses", "pipe clamps and supports", "vessel saddles / U-bolts"]
        if self.notes:
            self.todo += [f"NOTE: {n}" for n in self.notes[:12]]
        if self.errors:
            self.todo = [f"FAILED STEP (needs fixing in the script): {e}" for e in self.errors] + self.todo
        return dict(vessels=len(vessels), rows=rows, cols=2 * n_pairs, pairs=n_pairs,
                    skid=dict(x0=0.0, x1=x_m1 + 2.4, y0=-1.4, y1=yb_rack, z_top=z_hdr_max), todo=self.todo)
