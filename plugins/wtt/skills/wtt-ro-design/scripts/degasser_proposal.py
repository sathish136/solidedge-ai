"""PROPOSAL folder for the PPH degasser: requirement sketch (redrawn from the user's 10-11-2026 sketch with the as-designed
elevations) + DESIGN_BASIS.md.  python -I degasser_proposal.py [--out <project folder>]"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import degasser_pph as dg          # noqa: E402

D, NOZ, PIPE, FLANGE = dg.D, dg.NOZZLES, dg.PIPE, dg.FLANGE
R, RO, Y0, Y1, TF, FACE = dg.R, dg.RO, dg.Y0, dg.Y1, dg.TF, dg.FACE
NAMES = {"-X": "left", "+X": "right", "+Z": "front", "-Z": "back", "+Y": "top", "-Y": "bottom", "A-45": "45 deg right-back", "A-30": "30 deg right-back", "A-75": "75 deg right-back"}


def sketch(out_png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Rectangle
    fig, axs = plt.subplots(1, 2, figsize=(12, 8.5))
    ax = axs[0]
    ax.set_title("DEGASSER DIMENSIONS (mm) - front view", color="green")
    ax.add_patch(Rectangle((-RO, Y0), 2 * RO, D["shell_h"], fill=False, lw=1.5, color="m"))
    ax.add_patch(Rectangle((-RO, D["skirt"] - 0.13), 2 * RO, 0.13, fill=False, lw=1, color="m", ls="--"))
    ax.add_patch(Rectangle((-TF["od"] / 2, 0), TF["od"], 0.02, fill=False, lw=1, color="m"))
    ax.add_patch(Rectangle((-TF["od"] / 2, Y1 - TF["t"]), TF["od"], TF["t"] + 0.023, fill=False, lw=1.5, color="m"))
    ax.add_patch(Rectangle((-0.265, Y1), 0.53, D["exhaust_h"], fill=False, lw=1.5, color="m"))
    ax.add_patch(Rectangle((-0.1125, 0), 0.225, Y0 + D["plate_t"] + dg.STAND_PIPE, fill=False, lw=1.2, color="m"))
    for mark, service, dn, direction, h in NOZ:
        if h is None:
            continue
        y = Y0 + h
        r = PIPE[dn][0] / 2
        if direction in ("-X", "+X"):
            s = -1 if direction == "-X" else 1
            ax.add_patch(Rectangle((RO if s > 0 else -FACE["X"], y - r), FACE["X"] - RO, 2 * r, fill=False, color="m"))
            ax.text(s * (FACE["X"] + 0.05), y, f"{mark} {service} DN{dn}", ha="left" if s > 0 else "right", va="center", fontsize=8)
        else:
            ax.add_patch(Circle((0, y), r, fill=False, color="m", ls="-" if direction == "+Z" else "--"))
            ax.text(r + 0.08, y, f"{mark} {service} DN{dn} ({NAMES[direction]})", va="center", fontsize=8)
    for level, label in ((D["support_plate"], "packing support mesh + SS316 grid"), (D["hold_plate"], "hold-down mesh")):
        ax.plot([-R, R], [Y0 + level] * 2, color="b", lw=1)
        ax.text(R + 0.05, Y0 + level, label, fontsize=7, va="center", color="b")
    ax.add_patch(Rectangle((-R, Y0 + D["bed"][0]), 2 * R, D["bed"][1] - D["bed"][0], fill=False, color="b", ls=":"))
    ax.text(0, Y0 + sum(D["bed"]) / 2, "pall rings 25x25 PP", ha="center", fontsize=8, color="b")
    ax.plot([-R + 0.15, R - 0.1], [Y0 + NOZ[0][4]] * 2, color="b", lw=2)
    ax.text(0, Y0 + NOZ[0][4] + 0.08, f"distributor DN{dg.HDR_DN} + DN{dg.LAT_DN} laterals", ha="center", fontsize=7, color="b")
    for h in D["rings"]:
        ax.plot([-RO - 0.03, -RO], [Y0 + h] * 2, color="m", lw=3)
        ax.plot([RO, RO + 0.03], [Y0 + h] * 2, color="m", lw=3)
    ax.annotate("", (-RO, -0.3), (RO, -0.3), arrowprops=dict(arrowstyle="<->"))
    ax.text(0, -0.42, f"OD {int(2*RO*1000)} (ID {int(D['ID']*1000)}, PPH courses {'/'.join(str(int(t*1000)) for a, b, t in D['courses'])})", ha="center", fontsize=9)
    ax.annotate("", (-FACE["X"], -0.6), (FACE["X"], -0.6), arrowprops=dict(arrowstyle="<->"))
    ax.text(0, -0.72, f"{int(2*FACE['X']*1000)} over the N1 / N3 flange faces", ha="center", fontsize=9)
    ax.annotate("", (FACE["X"] + 0.9, Y0), (FACE["X"] + 0.9, Y1), arrowprops=dict(arrowstyle="<->"))
    ax.text(FACE["X"] + 0.95, Y0 + D["shell_h"] / 2, f"{int(D['shell_h']*1000)}", rotation=90, va="center")
    ax.annotate("", (FACE["X"] + 1.3, 0), (FACE["X"] + 1.3, Y1 + D["exhaust_h"]), arrowprops=dict(arrowstyle="<->"))
    ax.text(FACE["X"] + 1.35, 2.85, f"{int((Y1 + D['exhaust_h'])*1000)}", rotation=90, va="center")
    ax.text(-FACE["X"] - 0.3, Y1 + 0.12, "250", ha="right")
    ax.text(-FACE["X"] - 0.3, 0.07, "150", ha="right")
    ax.set_xlim(-3.3, 3.8)
    ax.set_ylim(-0.9, 6.2)
    ax.set_aspect("equal")
    ax.axis("off")
    ax = axs[1]
    ax.set_title("NOZZLE ORIENTATION (plan; front = bottom of the page)", color="green")
    ax.add_patch(Circle((0, 0), RO, fill=False, color="m", lw=1.5))
    ax.add_patch(Circle((0, 0), TF["od"] / 2, fill=False, color="m", lw=0.8))
    ax.add_patch(Circle((0, 0), 0.265, fill=False, color="m"))
    ax.text(0, 0.35, f"N7 AIR EXHAUST DN{dg.GAS_DN}", ha="center", fontsize=8)
    for mark, service, dn, direction, h in NOZ:
        if direction in ("+Y", "-Y"):
            continue
        if direction[0] == "A":
            direction = "+X"                                           # angular nozzle drawn on the right in the elevation sketch
        s = -1 if direction[0] == "-" else 1
        if direction[1] == "Z":
            s = -s
        r = PIPE[dn][0] / 2
        face = FACE[direction[1]]
        if direction[1] == "X":
            ax.add_patch(Rectangle((RO if s > 0 else -face, -r), face - RO, 2 * r, fill=False, color="m"))
            ax.text(s * (face + 0.05), 0.0 if mark != "N6" else -0.2, f"{mark} {service}\nDN{dn}", ha="left" if s > 0 else "right", va="center", fontsize=8)
        else:
            ax.add_patch(Rectangle((-r, RO if s > 0 else -face), 2 * r, face - RO, fill=False, color="m"))
            ax.text(0, s * (face + 0.08), f"{mark} {service} DN{dn}", ha="center", va="bottom" if s > 0 else "top", fontsize=8)
    for a_deg in (90, 270):
        a = math.radians(a_deg)
        ax.add_patch(Rectangle((-0.075, 0), 0.15, 0.06, fill=True, color="0.6", transform=matplotlib.transforms.Affine2D().rotate(a - math.pi / 2).translate(RO * math.cos(a), RO * math.sin(a)) + ax.transData))
    ax.text(0, -RO - 0.55, f"N2 WATER OUTLET DN{NOZ[1][2]} (bottom centre, 250 stand pipe inside); lifting lugs front / back under the top flange and the 1800 rib", ha="center", fontsize=8)
    ax.set_xlim(-2.6, 2.6)
    ax.set_ylim(-2.4, 2.4)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.suptitle(f"{dg.TITLE} - requirement (user sketch 10-11-2026) as designed", fontsize=11)
    fig.savefig(out_png, dpi=150, bbox_inches="tight")
    plt.close(fig)


def basis(out_md):
    with open(out_md, "w", encoding="utf-8") as f:
        f.write(f"# {dg.TITLE}\n\nDrawing {dg.DWG} | 11-11-2026 | reference design WTT-0871 WTT-DGT-1M REV01 (MODEL-03)\n\n")
        f.write("## Requirement (user sketch + messages)\n| Item | Value |\n|---|---|\n")
        f.write(f"| Housing | ID {int(D['ID']*1000)} PPH rolled sheet, courses {', '.join(f'{int(a*1000)}-{int(b*1000)}: {int(t*1000)} mm' for a, b, t in D['courses'])} |\n")
        f.write(f"| Overall width | {int(D['overall_x']*1000)} over the left / right flange faces, {int(D['overall_z']*1000)} front / back |\n")
        f.write(f"| Heights | shell {int(D['shell_h']*1000)}, exhaust 250 above the top flange, skirt 150 -> overall {int((Y1 + D['exhaust_h'])*1000)} |\n")
        f.write(f"| Top | bolted PPH cover 20 mm on a PPH flange ring OD {int(TF['od']*1000)}, EPDM gasket, {TF['n']} x M16x70 SS316 (removable for the pall rings) |\n")
        f.write("| Media | pall rings 25x25 PP, bed " + f"{int(D['bed'][0]*1000)}-{int(D['bed'][1]*1000)}" + " on an SS316 slat mesh + SS316 RHS grid; hold-down mesh above the distributor |\n")
        f.write("| Lifting | 2 PPH block lugs 150x60x220 (hole 35, radial) under the top flange front / back; 2 ears on the front line for the horizontal lift; base ring with 8 M16 anchors + 8 ribs |\n\n")
        f.write("## Nozzles\n| Mark | Service | DN | Position | Flange face |\n|---|---|---|---|---|\n")
        for mark, service, dn, direction, h in NOZ:
            pos = {"+Y": "top centre on the cover", "-Y": "bottom centre, downwards, 250 stand pipe inside"}.get(direction) or f"{NAMES[direction]} side, centre {int(h*1000)} above the shell bottom"
            face = {"+Y": "250 above the top flange", "-Y": "floor level"}.get(direction) or f"{int(FACE['X' if direction[0] == 'A' else direction[1]]*1000)} from the axis"
            f.write(f"| {mark} | {service} | DN{dn} | {pos} | {face} |\n")
        f.write("\n## Open points\n- Nozzle sizes per user 12-11-2026: inlet / outlet / overflow DN350, manhole DN500, flue gas inlet and exhaust DN1000 (changed from DN700 the same day; N3 centre lowered to 1150 to keep the Ø1000 opening inside the bottom course; exhaust = plain stub, duct fused on).\n"
                "- Outlet flange at floor level as sketched: the client's civil needs a pit or channel under the tower, or the skirt must be raised for an elbow.\n"
                "- Site wind / temperature data to confirm the shell check.\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("C:\\Users\\Administrator\\Desktop\\ST8 3d\\AI-DESIGNS", "Degasser-Design", "20FEET-DEG"))
    a = ap.parse_args()
    d = os.path.join(a.out, "PROPOSAL")
    os.makedirs(d, exist_ok=True)
    sketch(os.path.join(d, "01-requirement-sketch.png"))
    basis(os.path.join(d, "DESIGN_BASIS.md"))
    print(d)
