# WTT-0774 REV01 valve / instrument sets to create in 3D CAD FILES (CORRECTIONS_0774 #108 #110 #113 #114 #122 #133 #134).
#   python -I valve_sets_0774.py <name> [<name> ...]     (names below; "list" prints them)
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import valve_set_builder as B

L, CAD = B.LIB, B.CAD
FL_WTT = L + r"\SS304\FLANGE\ASME FLANGE\ASME CLASS 150(WTT)\Flange-DN%d-SS304-ASME-CLS150(WTT)-LJ.par"
FL_STD = L + r"\SS304\FLANGE\ASME FLANGE\ASME CLASS 150\Flange-DN%d-SS304-ASME-CLS150-LJ.par"
ST05 = L + r"\SS316L\SCH-05\STUB END\STUBEND_ASME_SS316L_SCH05_DN%d.par"
ST10 = L + r"\SS316L\SCH-10\STUBEND\STUBEND_ASME_SS316L_SCH10_DN%d.par"

SETS = {
    # PBFV-305 permeate header CIP branch: normal line -> ASME(WTT) + SCH05 + PN10 (#108)
    "pbfv50wtt": dict(out=os.path.join(CAD, "PBFV", "PBFV-DN50-ASME(WTT)", "PBFV-DN50-ASME(WTT)-SCH05-PN10.asm"),
                      valve=L + r"\VALVES\PBFV\SS316\PN 10\PBFV_DN50_CI_SS316_ASME_PN10.par", face_half=0.0215, dn=50, cls=150,
                      stub=ST05 % 50, flange=FL_WTT % 50, flange_t=0.012, lap_t=0.00165),
}
# Knife gate valves Tecofi VG6400-00 (#122): EN(WTT) PN10 lap flanges + SCH05 stub end, EPDM gasket (#113), FTF 50 (Tecofi A),
# top two hole positions threaded in the body -> screws from each side, no nut. DN80 part only existed in the 0774 PARTS -> kept beside the set.
FL_ENW = L + r"\SS304\FLANGE\EN FLANGE\EN-PN10(WTT)\Flange-DN%d-SS304-EN-PN10(WTT).par"
GK_EN = r"\\10.15.5.57\Design share\SE LIBRARIES\GASKET\EN\EPDM\gasket_dn%d_en_epdm.par"
SETS["kgv100"] = dict(out=os.path.join(CAD, "KGV", "KGV-DN100-EN(WTT)", "KGV-DN100-EN(WTT)-SCH05-PN10.asm"),
                      valve=L + r"\VALVES\KGV\TECOFI\KGV_DN100_SS316_ASME.par", face_half=0.025, dn=100, cls="PN10",
                      stub=ST05 % 100, flange=FL_ENW % 100, flange_t=0.014, lap_t=0.00211, gasket=GK_EN % 100, gasket_t=0.003, threaded_top=2)
SETS["kgv80"] = dict(out=os.path.join(CAD, "KGV", "KGV-DN80-EN(WTT)", "KGV-DN80-EN(WTT)-SCH05-PN10.asm"),
                     valve=os.path.join(CAD, "KGV", "KGV-DN80-EN(WTT)", "KGV_DN80_SS316_TECOFI_VG6400-00.par"), face_half=0.025, dn=80, cls="PN10",
                     stub=ST05 % 80, flange=FL_ENW % 80, flange_t=0.014, lap_t=0.00211, gasket=GK_EN % 80, gasket_t=0.003, threaded_top=2)
# Flow meter sets as the WTT reference SE LIBRARIES\FLOW METERS\FLOWMETER ASSEMBLY\EMFM-DN65-EN-PTFE.asm: EN(WTT) PN10 weld flanges,
# EPDM EN gaskets, no stub ends (#108 meters = EN(WTT) by rating; #113 gasket at meters). Meter flange thickness assumed 18 / 20 mm.
S = r"\\10.15.5.57\Design share\SE LIBRARIES"
for _dn, _fh, _tf, _tm in ((25, 0.100, 0.012, 0.018), (32, 0.100, 0.012, 0.018), (50, 0.100, 0.012, 0.018), (125, 0.125, 0.014, 0.020)):
    SETS["emfm%d" % _dn] = dict(kind="flanged", out=os.path.join(CAD, "EMFM", "EMFM-DN%d-EN(WTT)" % _dn, "EMFM-DN%d-EN(WTT)-PN10-PTFE.asm" % _dn),
                                meter=S + r"\FLOW METERS\FLOW METERS -EN STD\EMFM PTFE-L\EMFM-DN%d-EN-PN10(PTFE-L).par" % _dn,
                                face_half=_fh, dn=_dn, cls="PN10", flange=S + r"\FLANGE\SS\EN\SS304\WTT-THICK\EN(WTT)-PN10\FLANGE_DN%d_EN(WTT)_PN10_SS304.par" % _dn,
                                flange_t=_tf, gasket=S + r"\GASKET\EN\EPDM\gasket_dn%d_en_epdm.par" % _dn, meter_flange_t=_tm)

if __name__ == "__main__":
    names = sys.argv[1:]
    if not names or names == ["list"]:
        print("\n".join(SETS)); sys.exit()
    for n in names:
        s = dict(SETS[n]); out = s.pop("out"); kind = s.pop("kind", "wafer")
        d = B.build_flanged(out, **s) if kind == "flanged" else B.build(out, **s)
        d.Close(False)
