"""Design Studio app icon in the WTT label colors: navy tile, orange ring, white face with the WTT emblem.

    python -I make_icon.py      # writes ui/design_studio.ico (16..256) and ui/design_studio.png (512 preview)
"""
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LOGO = os.path.join(ROOT, "ui", "src", "assets", "wtt-logo.png")
NAVY, NAVY_2, ORANGE, WHITE = (6, 44, 105), (1, 40, 103), (255, 102, 0), (252, 252, 252)


def emblem():
    """The drop emblem only (top band of the logo, above the WTT lettering)."""
    im = Image.open(LOGO).convert("RGBA")
    im = im.crop((0, 0, im.width, 337))
    return im.crop(im.getchannel("A").point(lambda v: 255 if v > 30 else 0).getbbox())


def tile(size):
    s = 4 * size                                          # draw big, downsample for clean edges
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = int(s * 0.22)
    d.rounded_rectangle((0, 0, s - 1, s - 1), r, fill=NAVY)
    cx = cy = s / 2
    ro = s * 0.43                                         # orange rim
    d.ellipse((cx - ro, cy - ro, cx + ro, cy + ro), fill=ORANGE)
    rf = ro - max(s * 0.045, 2)                           # white face
    d.ellipse((cx - rf, cy - rf, cx + rf, cy + rf), fill=WHITE)
    em = emblem()
    eh = rf * 1.50 if size > 24 else rf * 1.62
    ew = eh * em.width / em.height
    em = em.resize((int(ew), int(eh)), Image.LANCZOS)
    im.alpha_composite(em, (int(cx - ew / 2), int(cy - eh / 2 + rf * 0.03)))
    return im.resize((size, size), Image.LANCZOS)


def main():
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [tile(n) for n in sizes]
    ico = os.path.join(ROOT, "ui", "design_studio.ico")
    imgs[-1].save(ico, sizes=[(n, n) for n in sizes], append_images=imgs[:-1])
    tile(512).save(os.path.join(ROOT, "ui", "design_studio.png"))
    print(ico)


if __name__ == "__main__":
    main()
