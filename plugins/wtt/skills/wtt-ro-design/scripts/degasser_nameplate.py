"""Name plate artwork for the PPH degasser (SS316 184 x 85, engraved / etched): WTT logo + equipment details.
Output: <project>\\PROPOSAL\\NAME_PLATE.png (print scale 1:1 at 300 dpi) and NAME_PLATE.md with the field list."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import degasser_pph as dg          # noqa: E402

LOGO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "wtt_logo_full.png")
W_MM, H_MM = 184, 85


def fields():
    D = dg.D
    return [
        ("EQUIPMENT", "DEGASSER TOWER"),
        ("TAG / DRG NO", f"{dg.DWG}"),
        ("SIZE", f"ID {int(D['ID']*1000)} x H {int(D['shell_h']*1000)} (OA {int((dg.Y1 + D['exhaust_h'])*1000)}) MM"),
        ("MOC", "PPH ROLLED SHEET, SS316 INTERNALS"),
        ("MEDIA", f"PALL RINGS 25x25 PP, {D['bed'][1]-D['bed'][0]:.2f} M BED"),
        ("DESIGN PRESSURE", "ATMOSPHERIC"),
        ("EMPTY WEIGHT", "1100 KG (LIFT EMPTY ONLY)"),
        ("OPERATING WEIGHT", "4760 KG (WITH PACKING AND WATER)"),
        ("YEAR OF MFG", "2026"),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("C:\\Users\\Administrator\\Desktop\\ST8 3d\\AI-DESIGNS", "Degasser-Design", "20FEET-DEG"))
    a = ap.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Circle
    import matplotlib.image as mpimg
    fig = plt.figure(figsize=(W_MM / 25.4, H_MM / 25.4), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W_MM)
    ax.set_ylim(0, H_MM)
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((1.5, 1.5), W_MM - 3, H_MM - 3, boxstyle="round,pad=0,rounding_size=4", fill=False, lw=1.2, color="black"))
    for cx, cy in ((7, 7), (W_MM - 7, 7), (7, H_MM - 7), (W_MM - 7, H_MM - 7)):
        ax.add_patch(Circle((cx, cy), 2.0, fill=False, lw=0.8, color="black"))        # 4 fixing holes dia 4
    x0 = 12
    if os.path.exists(LOGO):
        img = mpimg.imread(LOGO)
        h, w = img.shape[:2]
        lh = H_MM - 22.0                                                       # logo column, full height between the holes
        lw = lh * w / h
        ax.imshow(img, extent=(12, 12 + lw, 11, 11 + lh), aspect="auto", zorder=3)
        x0 = 12 + lw + 6
    ax.plot([x0, x0], [8, H_MM - 8], color="black", lw=0.6)
    ax.text(x0 + 4, H_MM - 9, "WTT INTERNATIONAL PRIVATE LIMITED", ha="left", va="top", fontsize=7, fontweight="bold")
    ax.text(x0 + 4, H_MM - 14.5, "3, College Cross Road, Avarangadu, Tirupur - 641 602  |  info@wttindia.com  |  www.wttindia.com", ha="left", va="top", fontsize=4.2)
    ax.plot([x0 + 3, W_MM - 10], [H_MM - 18.5, H_MM - 18.5], color="black", lw=0.8)
    y = H_MM - 22.5
    for k, v in fields():
        ax.text(x0 + 4, y, k, ha="left", va="top", fontsize=5.2, fontweight="bold")
        ax.text(x0 + 44, y, ":", ha="left", va="top", fontsize=5.2)
        ax.text(x0 + 48, y, v, ha="left", va="top", fontsize=5.2)
        y -= 6.0
    d = os.path.join(a.out, "PROPOSAL")
    os.makedirs(d, exist_ok=True)
    png = os.path.join(d, "NAME_PLATE.png")
    fig.savefig(png, dpi=300)
    plt.close(fig)
    with open(os.path.join(d, "NAME_PLATE.md"), "w", encoding="utf-8") as f:
        f.write(f"# Name plate - {dg.TITLE}\n\nSS316 184 x 85 x 1.5 mm, etched / engraved, 4 fixing holes dia 4, WTT logo top left.\n"
                "Fixed at 1.6 m above the floor, right-front (-45 deg from the flue gas nozzle), on a PPH mounting plate 200x100x10 standing 30 mm off the shell on 2 PPH posts dia 25; 4 SS316 blind rivets dia 4 x 12.\n\n| Field | Value |\n|---|---|\n")
        for k, v in fields():
            f.write(f"| {k} | {v} |\n")
        f.write("\nArtwork: NAME_PLATE.png (1:1 at 300 dpi). Logo: templates\\wtt_logo_full.png from the WTT design skill.\n")
    print(png)


if __name__ == "__main__":
    main()
