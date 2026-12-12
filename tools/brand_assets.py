"""Regenerates every brand file in docs/brand/assets plus packaging/icon.ico, packaging/icon.png and app/data/icon.png.
Run by hand when the logo changes (not part of the build): needs fonttools, cairosvg and Pillow, and the Poppins
font files (SIL Open Font License) in POPPINS_DIR. See docs/brand/BRAND.md.

  python tools/brand_assets.py
"""
import struct, io, os
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
import cairosvg
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "brand", "assets")
FD = os.environ.get("POPPINS_DIR", "/usr/share/fonts/truetype/google-fonts/")  # folder holding Poppins-Bold/Light/Regular.ttf
NAVY, TEAL, TEAL_LIGHT, TEAL_DEEP, YELLOW, WHITE = "#14305C", "#2E9C94", "#4FC3B8", "#1B7A74", "#FFD95A", "#FFFFFF"
fonts = {}
def font(n):
    if n not in fonts: fonts[n] = TTFont(FD + n)
    return fonts[n]

def text(s, fname, size, x, y, track=-0.02):
    f = font(fname); gs = f.getGlyphSet(); cmap = f.getBestCmap(); upm = f["head"].unitsPerEm
    sc = size / upm; d = []; cx = x
    for ch in s:
        g = cmap[ord(ch)]
        pen = SVGPathPen(gs)
        tp = TransformPen(pen, (sc, 0, 0, -sc, cx, y))
        gs[g].draw(tp)
        d.append(pen.getCommands())
        cx += gs[g].width * sc + track * size
    return " ".join(d), cx - x - track * size

def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" height="{h:.0f}" role="img" aria-label="{title}">'
            f'<title>{title}</title>{body}</svg>\n')

def camjr(main, jr, size=120, x=0, y=None):
    y = y if y is not None else size * 0.78
    d1, w1 = text("Cam", "Poppins-Bold.ttf", size, x, y)
    d2, w2 = text("Jr", "Poppins-Bold.ttf", size, x + w1 - 0.02 * size * 0 , y)
    return f'<path fill="{main}" d="{d1}"/><path fill="{jr}" d="{d2}"/>', w1 + w2

def edtonic(col, size=120, x=0, y=None, weightc=None):
    y = y if y is not None else size * 0.78
    d1, w1 = text("Ed", "Poppins-Bold.ttf", size, x, y)
    d2, w2 = text("tonic", "Poppins-Light.ttf", size, x + w1, y)
    return f'<path fill="{col}" d="{d1}"/><path fill="{col}" d="{d2}"/>', w1 + w2

files = {}
# wordmarks
for name, main, jr in [("camjr-wordmark", NAVY, TEAL), ("camjr-wordmark-reversed", WHITE, TEAL_LIGHT),
                       ("camjr-wordmark-mono-navy", NAVY, NAVY), ("camjr-wordmark-mono-white", WHITE, WHITE)]:
    b, w = camjr(main, jr); files[name + ".svg"] = svg(w, 150, b, "CamJr")
for name, col in [("edtonic-wordmark", NAVY), ("edtonic-wordmark-reversed", WHITE)]:
    b, w = edtonic(col); files[name + ".svg"] = svg(w, 150, b, "Edtonic")
# lockups: CamJr large, "by Edtonic" small below
for name, main, jr, sub, strong in [("camjr-lockup", NAVY, TEAL, "#5B6577", NAVY), ("camjr-lockup-reversed", WHITE, TEAL_LIGHT, "#B8C6DA", WHITE)]:
    b, w = camjr(main, jr, 120, 0, 94)
    d0, w0 = text("by ", "Poppins-Regular.ttf", 30, 0, 150, 0.02)
    d1, w1 = text("Ed", "Poppins-Bold.ttf", 30, w0, 150, 0)
    d2, w2 = text("tonic", "Poppins-Light.ttf", 30, w0 + w1, 150, 0)
    body = b + f'<path fill="{sub}" d="{d0}"/><path fill="{strong}" d="{d1}"/><path fill="{strong}" d="{d2}"/>'
    files[name + ".svg"] = svg(w, 166, body, "CamJr by Edtonic")
# icon: deep teal rounded square, white C, yellow spark
def icon_svg(size=160):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 160" width="{size}" height="{size}" role="img" aria-label="CamJr">'
            f'<title>CamJr</title><rect width="160" height="160" rx="36" fill="{TEAL_DEEP}"/>'
            f'<path d="M117 56 A44 44 0 1 0 117 104" fill="none" stroke="{WHITE}" stroke-width="22" stroke-linecap="round"/>'
            f'<circle cx="122" cy="80" r="12" fill="{YELLOW}"/></svg>\n')
files["camjr-icon.svg"] = icon_svg()
files["favicon.svg"] = icon_svg()
for k, v in files.items():
    open(os.path.join(OUT, k), "w").write(v)

def png(svgtext, w):
    return cairosvg.svg2png(bytestring=svgtext.encode(), output_width=w)
open(OUT + "/camjr-icon-1024.png", "wb").write(png(files["camjr-icon.svg"], 1024))
open(OUT + "/camjr-wordmark.png", "wb").write(png(files["camjr-wordmark.svg"], 1200))
open(OUT + "/camjr-wordmark-reversed.png", "wb").write(png(files["camjr-wordmark-reversed.svg"], 1200))
open(OUT + "/camjr-lockup.png", "wb").write(png(files["camjr-lockup.svg"], 1200))

def ico(path, sizes):
    imgs = [png(files["camjr-icon.svg"], s) for s in sizes]
    head = struct.pack("<HHH", 0, 1, len(sizes)); off = 6 + 16 * len(sizes); ent = b""; data = b""
    for s, p in zip(sizes, imgs):
        ent += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(p), off + len(data)); data += p
    open(path, "wb").write(head + ent + data)
R = ROOT + os.sep
ico(R + "packaging/icon.ico", [16, 24, 32, 48, 64, 128, 256])
ico(OUT + "/favicon.ico", [16, 32, 48])
open(R + "packaging/icon.png", "wb").write(png(files["camjr-icon.svg"], 256))
open(R + "app/data/icon.png", "wb").write(png(files["camjr-icon.svg"], 256))
print(sorted(os.listdir(OUT)))
