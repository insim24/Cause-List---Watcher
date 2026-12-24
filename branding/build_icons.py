"""Builds the app icons from the firm's logo.

Source: assets/logo-emblem-src.png, the emblem (SMA monogram over the
column, with the scales) cut at full resolution from the supplied logo. Icons show only the emblem, large:
at desktop-icon sizes (32-48 px) the words under it can't be read and only
blur the picture. The firm's name is written out in the dashboard header.

Clean-up, so small icons stay crisp:
  - the navy background is made one flat colour (no JPEG speckle);
  - the gold is lifted slightly (contrast, brightness) and sharpened;
  - every size is resized from the large original and sharpened again at
    its own size, instead of the browser shrinking one big file.

Writes, in the repo root:
  icon-32/48/96/192/256/512.png   rounded square ("any")
  icon-512-maskable.png           full bleed, emblem inside the safe circle
  apple-touch-icon.png            180 x 180 full bleed
Run:  python branding/build_icons.py
"""
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "logo-emblem-src.png")
NAVY = (11, 26, 46)


def cleaned(src):
    """Gold artwork over a perfectly flat navy, with brighter, crisper gold."""
    bg = src.getpixel((3, 3))
    # how far each pixel is from the background: 0 = navy, 255 = full artwork
    d = ImageChops.difference(src, Image.new("RGB", src.size, bg)).convert("L")
    alpha = d.point(lambda v: 0 if v < 18 else 255 if v > 70 else int((v - 18) * 255 / 52))
    art = ImageEnhance.Contrast(src).enhance(1.10)
    art = ImageEnhance.Color(art).enhance(1.0)
    art = ImageEnhance.Brightness(art).enhance(1.05)
    art = art.filter(ImageFilter.UnsharpMask(radius=1.5, percent=60, threshold=2))
    out = Image.new("RGB", src.size, NAVY)
    out.paste(art, (0, 0), alpha)
    return out


def square(art, fill):
    """The emblem centred on navy, its width `fill` of the side."""
    side = round(art.width / fill)
    sq = Image.new("RGB", (side, side), NAVY)
    sq.paste(art, ((side - art.width) // 2, (side - art.height) // 2))
    return sq


def at_size(img, size):
    small = img.resize((size, size), Image.LANCZOS)
    # small icons lose the most edge: sharpen them more
    pct = 100 if size <= 64 else 55 if size <= 192 else 35
    return small.filter(ImageFilter.UnsharpMask(radius=0.8 if size <= 96 else 1.2, percent=pct, threshold=1))


def rounded(img, radius_frac=0.22):
    big = 4 * img.width
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=round(big * radius_frac), fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask.resize(img.size, Image.LANCZOS))
    return out


def main():
    art = cleaned(Image.open(SRC).convert("RGB"))
    # trim to the artwork itself
    box = ImageChops.difference(art, Image.new("RGB", art.size, NAVY)).convert("L").point(lambda v: 255 if v > 25 else 0).getbbox()
    art = art.crop(box)
    plain = square(art, 0.86)
    # maskable: the emblem's corners inside the circle of radius 40% of the side
    mask_side = math.ceil(math.hypot(art.width, art.height) / 2 / 0.40)
    masked = Image.new("RGB", (mask_side, mask_side), NAVY)
    masked.paste(art, ((mask_side - art.width) // 2, (mask_side - art.height) // 2))

    def save(img, name):
        img.save(os.path.join(ROOT, name), optimize=True)

    for size in (32, 48, 96, 192, 256, 512):
        save(rounded(at_size(plain, size)), "icon-%d.png" % size)
    save(at_size(masked, 512), "icon-512-maskable.png")
    save(at_size(plain, 180), "apple-touch-icon.png")
    print("built icons from", os.path.relpath(SRC, ROOT), "emblem", art.size)


if __name__ == "__main__":
    main()
