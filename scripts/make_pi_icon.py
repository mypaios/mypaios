#!/usr/bin/env python3
"""Generate the PiAOS "π" brand icon (the 'Pi' mark, as in 3.14…).

Draws a rounded-square tile with a dark PiAOS gradient background and a
geometric π glyph in the MyPaiOS colors — no font dependency, crisp at every size.
Outputs PWA icons, the Electron/Dock PNG, and a macOS .icns.

Brand: crossbar teal→sky, left leg violet, right leg pink, amber spark. No red.
"""
import os
import subprocess
from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEAL, SKY = (20, 212, 190), (56, 186, 245)      # #14D4BE → #38BAF5
VIOLET, PINK = (144, 102, 245), (240, 64, 181)  # #9066F5 · #F040B5
AMBER = (245, 166, 35)                          # #F5A623
BG_TOP = (46, 51, 61)        # Dark Gray Blue #2E333D
BG_BOT = (20, 23, 29)        # darker foot of the gradient
SS = 4                       # supersample factor for smooth edges


def _rrect(draw, x0, y0, x1, y1, r, fill):
    draw.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=fill)


def make_icon(size, bg=True):
    S = size * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    if bg:
        # vertical gradient
        grad = Image.new("RGB", (1, S))
        for y in range(S):
            t = y / (S - 1)
            grad.putpixel((0, y), tuple(int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t) for i in range(3)))
        grad = grad.resize((S, S))
        mask = Image.new("L", (S, S), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.225), fill=255)
        img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    # π geometry as fractions of S (centered, optically balanced)
    # legs first, so the crossbar sits on top of them
    _rrect(d, 0.27 * S, 0.36 * S, 0.395 * S, 0.78 * S, 0.0625 * S, VIOLET)
    _rrect(d, 0.605 * S, 0.36 * S, 0.73 * S, 0.78 * S, 0.0625 * S, PINK)
    # crossbar, teal → sky
    x0, x1, y0, y1 = int(0.16 * S), int(0.84 * S), int(0.32 * S), int(0.445 * S)
    bar = Image.new("RGB", (x1 - x0, 1))
    for x in range(x1 - x0):
        t = x / (x1 - x0 - 1)
        bar.putpixel((x, 0), tuple(int(TEAL[i] + (SKY[i] - TEAL[i]) * t) for i in range(3)))
    bar_mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    _rrect(ImageDraw.Draw(bar_mask), 0, 0, x1 - x0 - 1, y1 - y0 - 1, (y1 - y0) // 2, 255)
    img.paste(bar.resize((x1 - x0, y1 - y0)), (x0, y0), bar_mask)
    # spark
    d.ellipse([0.45 * S, 0.14 * S, 0.55 * S, 0.24 * S], fill=AMBER)

    return img.resize((size, size), Image.LANCZOS)


def save(img, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    print("wrote", path.replace(REPO + "/", ""), img.size)


# 1) PWA icons (square tile, maskable-safe — π sits well inside the safe zone)
save(make_icon(192), os.path.join(REPO, "static", "icon-192.png"))
save(make_icon(512), os.path.join(REPO, "static", "icon-512.png"))

# 2) Electron / Dock master PNG
save(make_icon(1024), os.path.join(REPO, "desktop-electron", "assets", "icon.png"))

# 3) macOS .icns via iconutil
iconset = os.path.join(REPO, "desktop-electron", "assets", "icon.iconset")
os.makedirs(iconset, exist_ok=True)
for sz in (16, 32, 64, 128, 256, 512, 1024):
    make_icon(sz).save(os.path.join(iconset, f"icon_{sz}x{sz}.png"))
    if sz <= 512:
        make_icon(sz * 2).save(os.path.join(iconset, f"icon_{sz}x{sz}@2x.png"))
icns = os.path.join(REPO, "desktop-electron", "assets", "icon.icns")
subprocess.run(["iconutil", "-c", "icns", iconset, "-o", icns], check=True)
print("wrote", icns.replace(REPO + "/", ""))

# small favicon fallback PNG (some browsers prefer a raster)
save(make_icon(32), os.path.join(REPO, "static", "icon-32.png"))
print("DONE")
