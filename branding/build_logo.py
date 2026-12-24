"""Builds the SMA Law Associates logo and the app icons.

Writes, next to this file:
  logo.svg          stacked logo (emblem, SMA, LAW ASSOCIATES) - the master
  logo-lockup.svg   wide version for the dashboard header
and renders the PNGs the site uses (in the repo root) with headless Chrome:
  icon-192.png, icon-512.png       rounded square
  icon-512-maskable.png            full bleed, artwork inside the safe zone
  apple-touch-icon.png             180 x 180, full bleed (iOS rounds it)
  logo-lockup.png                  header logo, 3x for sharp screens

The lettering uses Georgia Bold and Segoe UI Semibold, so render on Windows.
Run:  python branding/build_logo.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

NAVY = "#0B1E3B"
GOLD = "#D4AF37"
WHITE = "#F7F5F0"
SERIF = "Georgia, 'Times New Roman', serif"
SANS = "'Segoe UI', Arial, sans-serif"

# Emblem in a 200 x 186 box: balance beam with two hanging pans across the
# top, a fluted Greek column down the middle, and the serif monogram S M A
# laid over it (a navy outline cuts each letter out of the column).
EMBLEM = f"""
<g fill="{GOLD}" stroke="none">
  <polygon points="100,6 107,15 100,24 93,15"/>
  <rect x="98" y="23" width="4" height="12"/>
  <rect x="20" y="34" width="160" height="5" rx="1"/>
  <circle cx="22" cy="36.5" r="4"/><circle cx="178" cy="36.5" r="4"/>
  <circle cx="100" cy="36.5" r="6"/>
</g>
<g stroke="{GOLD}" stroke-width="2.2" fill="none" stroke-linecap="round">
  <path d="M32 39 L12 84 M32 39 L52 84"/>
  <path d="M168 39 L148 84 M168 39 L188 84"/>
</g>
<g fill="{GOLD}">
  <path d="M7 84 H57 L49 93 H15 Z"/>
  <path d="M143 84 H193 L185 93 H151 Z"/>
  <!-- column: abacus, volutes, echinus, fluted shaft, stepped base -->
  <rect x="70" y="44" width="60" height="7"/>
  <rect x="78" y="51" width="44" height="6"/>
  <rect x="81" y="57" width="38" height="106"/>
  <rect x="75" y="163" width="50" height="7"/>
  <rect x="67" y="170" width="66" height="9"/>
</g>
<g stroke="{GOLD}" stroke-width="2.4" fill="none">
  <circle cx="74" cy="56" r="4.5"/><circle cx="126" cy="56" r="4.5"/>
</g>
<g stroke="{NAVY}" stroke-width="2.2">
  <path d="M88 61 V159 M95 61 V159 M100 61 V159 M105 61 V159 M112 61 V159"/>
</g>
<!-- monogram: a large M across the column, S and A set against its sides -->
<g font-family="{SERIF}" font-weight="700" text-anchor="middle"
   fill="{GOLD}" stroke="{NAVY}" stroke-width="6" stroke-linejoin="round" paint-order="stroke">
  <text x="100" y="148" font-size="62">M</text>
  <text x="61" y="148" font-size="44">S</text>
  <text x="140" y="148" font-size="44">A</text>
</g>
"""


def stacked(size=512, rounded=True, inset=1.0):
    """The full logo on a square: emblem, then SMA, then LAW ASSOCIATES."""
    # inset < 1 shrinks it about the centre (the maskable icon's safe zone)
    art = f"""
  <g transform="translate(256 256) scale({inset}) translate(-256 -256)">
    <g transform="translate(116 44) scale(1.4)">{EMBLEM}</g>
    <text x="256" y="390" text-anchor="middle" font-family="{SERIF}" font-weight="700"
          font-size="92" letter-spacing="8" fill="{GOLD}">SMA</text>
    <text x="256" y="443" text-anchor="middle" font-family="{SANS}" font-weight="600"
          font-size="26" letter-spacing="8.5" fill="{WHITE}">LAW ASSOCIATES</text>
  </g>"""
    bg = f'<rect width="512" height="512" rx="{112 if rounded else 0}" fill="{NAVY}"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 512 512">'
            f'{bg}{art}</svg>')


def lockup(height=90):
    """Wide header version: emblem on the left, the name beside it."""
    w = 300
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * height // 90}" height="{height}" viewBox="0 0 {w} 90">'
            f'<rect width="{w}" height="90" rx="14" fill="{NAVY}"/>'
            f'<g transform="translate(12 9) scale(0.39)">{EMBLEM}</g>'
            f'<text x="104" y="52" font-family="{SERIF}" font-weight="700" font-size="42" letter-spacing="4" fill="{GOLD}">SMA</text>'
            f'<text x="105" y="73" font-family="{SANS}" font-weight="600" font-size="12.5" letter-spacing="4.1" fill="{WHITE}">LAW ASSOCIATES</text>'
            f'</svg>')


def chrome():
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(p):
            return p
    sys.exit("Chrome or Edge is needed to render the PNGs.")


def render(svg, out, w, h, scale=1):
    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "p.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write('<!doctype html><html><body style="margin:0;background:transparent;overflow:hidden">'
                    + svg.replace(f'width="{w}" height="{h}"', f'width="{w}" height="{h}" style="display:block"', 1)
                    + "</body></html>")
        subprocess.run([chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--default-background-color=00000000", f"--force-device-scale-factor={scale}",
                        f"--window-size={w},{h}", f"--user-data-dir={os.path.join(tmp, 'prof')}",
                        f"--screenshot={out}", "file:///" + page.replace("\\", "/")],
                       check=True, capture_output=True, timeout=120)


def main():
    with open(os.path.join(HERE, "logo.svg"), "w", encoding="utf-8") as f:
        f.write(stacked(512, rounded=False))
    with open(os.path.join(HERE, "logo-lockup.svg"), "w", encoding="utf-8") as f:
        f.write(lockup(90))
    render(stacked(512, rounded=True), os.path.join(ROOT, "icon-512.png"), 512, 512)
    render(stacked(192, rounded=True), os.path.join(ROOT, "icon-192.png"), 192, 192)
    render(stacked(512, rounded=False, inset=0.78), os.path.join(ROOT, "icon-512-maskable.png"), 512, 512)
    render(stacked(180, rounded=False), os.path.join(ROOT, "apple-touch-icon.png"), 180, 180)
    render(lockup(90), os.path.join(ROOT, "logo-lockup.png"), 300, 90, scale=3)
    print("built logo and icons")


if __name__ == "__main__":
    main()
