"""Builds the app icons from the firm's logo (assets/logo-full.png).

logo-full.png is the supplied logo trimmed to its artwork (emblem, SMA, LAW
ASSOCIATES), centred, on its flat navy background. Each icon puts it on a
square of that same navy, so no edge shows:
  icon-192.png, icon-512.png   rounded square ("any")
  icon-512-maskable.png        full bleed; the logo fits inside the circle
                               Android may crop to (the middle 80%)
  apple-touch-icon.png         180 x 180 full bleed (iOS rounds it)
Run:  python branding/build_icons.py
"""
import math
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "logo-full.png")


def on_navy(logo, side):
    """The logo centred on a navy square `side` source-pixels wide."""
    navy = logo.getpixel((4, 4))
    sq = Image.new("RGB", (side, side), navy)
    sq.paste(logo, ((side - logo.width) // 2, (side - logo.height) // 2))
    return sq


def rounded(img, radius_frac=112 / 512):
    """Transparent rounded corners, drawn large and scaled down for smooth edges."""
    big = 4 * img.width
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=round(big * radius_frac), fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask.resize(img.size, Image.LANCZOS))
    return out


def main():
    logo = Image.open(SRC).convert("RGB")
    # a little navy margin around the artwork
    plain = on_navy(logo, round(max(logo.size) * 1.08))
    # maskable: everything inside the safe circle (radius 40% of the side);
    # the logo's farthest corner is half its diagonal from the centre
    safe = math.ceil(math.hypot(logo.width, logo.height) / 2 / 0.40)
    mask_sq = on_navy(logo, max(safe, plain.width))

    def save(img, size, name):
        img.resize((size, size), Image.LANCZOS).save(os.path.join(ROOT, name), optimize=True)

    save(rounded(plain.resize((512, 512), Image.LANCZOS)), 512, "icon-512.png")
    save(rounded(plain.resize((192, 192), Image.LANCZOS)), 192, "icon-192.png")
    save(mask_sq, 512, "icon-512-maskable.png")
    save(plain, 180, "apple-touch-icon.png")
    print("built icons from", os.path.relpath(SRC, ROOT))


if __name__ == "__main__":
    main()
