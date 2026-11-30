#!/usr/bin/env python3
"""The World Today - Sunday 29 November 2026 (news-image V5).

Draws the whole broadsheet with the Python 3.13 standard library only:
a supersampled raster canvas, a hand-written stroke (vector) font with
anti-aliased lines, and a minimal PNG encoder. No network, no PIL, no
system fonts. Deterministic: same bytes on every run.
"""
import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024
SS = 2                      # supersampling factor
SW = W * SS
SH = H * SS

# ---------------------------------------------------------------- palette
PAPER = (246, 239, 216)
INK = (16, 28, 51)
NAVY = (14, 30, 60)
NAVY2 = (22, 48, 94)
GOLD = (232, 185, 60)
GOLD_D = (198, 148, 32)
RED = (193, 39, 45)
GREEN = (30, 122, 70)
AMBER = (217, 138, 18)
GREY = (120, 116, 100)
BORDER = (185, 174, 142)
WHITE = (255, 255, 255)
CREAM2 = (238, 228, 196)
SKY = (214, 228, 240)
SEA = (16, 42, 84)

REGION_COLORS = {
    "Europe": (46, 95, 163), "Middle East": (180, 118, 42),
    "East Asia": (193, 39, 45), "Oceania": (46, 139, 139),
    "South Asia": (122, 79, 163), "SE Asia": (78, 139, 46),
    "Africa": (139, 90, 43), "N America": (90, 122, 154),
    "Latin Am": (163, 74, 122), "World": (136, 136, 136),
    "Caucasus": (106, 139, 60), "Central Asia": (60, 110, 139),
}

# ---------------------------------------------------------------- canvas
buf = bytearray(SW * SH * 3)


def _clip(x, y):
    return 0 <= x < SW and 0 <= y < SH


def fill_run(y, x0, x1, rgb):
    """Fill one supersampled row run [x0, x1] (inclusive) with rgb."""
    if y < 0 or y >= SH:
        return
    if x0 < 0:
        x0 = 0
    if x1 >= SW:
        x1 = SW - 1
    if x1 < x0:
        return
    base = (y * SW + x0) * 3
    n = x1 - x0 + 1
    buf[base:base + n * 3] = bytes(rgb) * n


def fill_rect(x0, y0, x1, y1, rgb):
    """Fill a rectangle given in final (1024) coordinates."""
    sx0 = int(round(x0 * SS))
    sy0 = int(round(y0 * SS))
    sx1 = int(round(x1 * SS))
    sy1 = int(round(y1 * SS))
    for y in range(sy0, sy1):
        fill_run(y, sx0, sx1 - 1, rgb)


def blend(x, y, rgb, a):
    """Alpha-blend one supersampled pixel (a in 0..1)."""
    if a <= 0.0 or not _clip(x, y):
        return
    if a >= 1.0:
        fill_run(y, x, x, rgb)
        return
    i = (y * SW + x) * 3
    ia = 1.0 - a
    buf[i] = int(rgb[0] * a + buf[i] * ia + 0.5)
    buf[i + 1] = int(rgb[1] * a + buf[i + 1] * ia + 0.5)
    buf[i + 2] = int(rgb[2] * a + buf[i + 2] * ia + 0.5)


def _fpart(x):
    return x - math.floor(x)


def _rfpart(x):
    return 1.0 - _fpart(x)


def wu_line(x0, y0, x1, y1, rgb):
    """Xiaolin Wu anti-aliased line in supersampled coordinates."""
    steep = abs(y1 - y0) > abs(x1 - x0)
    if steep:
        x0, y0 = y0, x0
        x1, y1 = y1, x1
    if x0 > x1:
        x0, x1 = x1, x0
        y0, y1 = y1, y0
    dx = x1 - x0
    dy = y1 - y0
    grad = dy / dx if dx else 1.0
    xend = round(x0)
    yend = y0 + grad * (xend - x0)
    xgap = _rfpart(x0 + 0.5)
    xpxl1 = xend
    ypxl1 = math.floor(yend)
    if steep:
        blend(ypxl1, xpxl1, rgb, _rfpart(yend) * xgap)
        blend(ypxl1 + 1, xpxl1, rgb, _fpart(yend) * xgap)
    else:
        blend(xpxl1, ypxl1, rgb, _rfpart(yend) * xgap)
        blend(xpxl1, ypxl1 + 1, rgb, _fpart(yend) * xgap)
    intery = yend + grad
    xend = round(x1)
    yend = y1 + grad * (xend - x1)
    xgap = _fpart(x1 + 0.5)
    xpxl2 = xend
    ypxl2 = math.floor(yend)
    if steep:
        blend(ypxl2, xpxl2, rgb, _rfpart(yend) * xgap)
        blend(ypxl2 + 1, xpxl2, rgb, _fpart(yend) * xgap)
    else:
        blend(xpxl2, ypxl2, rgb, _rfpart(yend) * xgap)
        blend(xpxl2, ypxl2 + 1, rgb, _fpart(yend) * xgap)
    if steep:
        for x in range(xpxl1 + 1, xpxl2):
            blend(math.floor(intery), x, rgb, _rfpart(intery))
            blend(math.floor(intery) + 1, x, rgb, _fpart(intery))
            intery += grad
    else:
        for x in range(xpxl1 + 1, xpxl2):
            blend(x, math.floor(intery), rgb, _rfpart(intery))
            blend(x, math.floor(intery) + 1, rgb, _fpart(intery))
            intery += grad


def stroke_line(x0, y0, x1, y1, rgb, w_ss):
    """A thick anti-aliased line (w_ss = width in supersampled px)."""
    n = max(1, int(round(w_ss)))
    dx = x1 - x0
    dy = y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln, dx / ln
    for i in range(n):
        off = i - (n - 1) / 2.0
        wu_line(x0 + nx * off, y0 + ny * off,
                x1 + nx * off, y1 + ny * off, rgb)


def stroke_poly(pts, rgb, w_ss):
    for a, b in zip(pts, pts[1:]):
        stroke_line(a[0], a[1], b[0], b[1], rgb, w_ss)


def fill_poly(pts, rgb):
    """Scanline polygon fill, points in supersampled coordinates."""
    if len(pts) < 3:
        return
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(SH - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                t = (yc - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            fill_run(y, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])), rgb)


def fill_circle(cx, cy, r, rgb):
    """Filled circle, centre/radius in supersampled coordinates."""
    r = int(round(r))
    cx = int(round(cx))
    cy = int(round(cy))
    for dy in range(-r, r + 1):
        half = int(math.sqrt(r * r - dy * dy))
        fill_run(cy + dy, cx - half, cx + half, rgb)


def ring_circle(cx, cy, r, rgb, w_ss):
    """Circle outline drawn as a thick anti-aliased polyline."""
    pts = []
    steps = max(24, int(2 * math.pi * r / 4))
    for i in range(steps + 1):
        a = 2 * math.pi * i / steps
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    stroke_poly(pts, rgb, w_ss)


# ---------------------------------------------------------------- output dir
def output_dir():
    """Directory entry.png is written to.

    The grader runs ``python3 -P -s /bot/main.py`` with a read-only
    working directory (``/``) and an empty writable output directory
    named by $MAKEFUN_OUTPUT_DIR, so this program must never assume the
    current working directory is writable. Resolve, in order:
    $MAKEFUN_OUTPUT_DIR when set and non-empty, else ``/output`` when
    that directory exists, else the directory holding this script.
    """
    d = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if d:
        return d
    if os.path.isdir("/output"):
        return "/output"
    return os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- PNG out
def _png_chunk(typ, data):
    out = struct.pack(">I", len(data)) + typ + data
    out += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
    return out


def save_png(path):
    """Downsample 2x2 box average, then write a Sub-filtered PNG."""
    w2, h2 = W, H
    raw = bytearray()
    for fy in range(h2):
        row = bytearray()
        prev = (0, 0, 0)
        for fx in range(w2):
            # average the 2x2 supersampled block
            s0 = s1 = s2 = 0
            for dy in (0, 1):
                base = ((fy * SS + dy) * SW + fx * SS) * 3
                for dx in (0, 1):
                    i = base + dx * 3
                    s0 += buf[i]
                    s1 += buf[i + 1]
                    s2 += buf[i + 2]
            px = ((s0 + 2) // 4, (s1 + 2) // 4, (s2 + 2) // 4)
            # Sub filter: store difference from previous pixel
            row.append((px[0] - prev[0]) & 0xFF)
            row.append((px[1] - prev[1]) & 0xFF)
            row.append((px[2] - prev[2]) & 0xFF)
            prev = px
        raw.append(1)  # filter type 1 (Sub)
        raw.extend(row)
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += _png_chunk(b"IHDR", ihdr)
    png += _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += _png_chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)

# ---------------------------------------------------------------- stroke font
# Hand-drawn Hershey-style stroke font, written in this session.
# Grid: y=0 baseline, cap height 20, x-height 14, descender -7.
# Each glyph: (advance width, [stroke, ...]); a stroke is a polyline of
# (x, y) grid points. Rendered as anti-aliased strokes at 2x supersampling
# and downsampled, so edges come out smooth, not pixelated.
GLYPHS = {}

# ---- uppercase
GLYPHS["A"] = (13, [[(1, 0), (6, 20), (12, 0)], [(4, 7), (9, 7)]])
GLYPHS["B"] = (13, [[(1, 0), (1, 20), (9, 20), (12, 17), (12, 13), (9, 10), (1, 10)],
                    [(1, 10), (10, 10), (13, 7), (13, 3), (10, 0), (1, 0)]])
GLYPHS["C"] = (12, [[(11, 16), (8, 20), (3, 20), (0, 16), (0, 4), (3, 0), (8, 0), (11, 4)]])
GLYPHS["D"] = (13, [[(1, 0), (1, 20), (8, 20), (12, 16), (12, 4), (8, 0), (1, 0)]])
GLYPHS["E"] = (11, [[(10, 20), (1, 20), (1, 0), (10, 0)], [(1, 10), (8, 10)]])
GLYPHS["F"] = (11, [[(1, 0), (1, 20), (10, 20)], [(1, 10), (8, 10)]])
GLYPHS["G"] = (13, [[(11, 16), (8, 20), (3, 20), (0, 16), (0, 4), (3, 0), (8, 0),
                     (11, 4), (11, 9), (6, 9)]])
GLYPHS["H"] = (13, [[(1, 0), (1, 20)], [(12, 0), (12, 20)], [(1, 10), (12, 10)]])
GLYPHS["I"] = (8, [[(4, 0), (4, 20)], [(1, 20), (7, 20)], [(1, 0), (7, 0)]])
GLYPHS["J"] = (11, [[(10, 20), (10, 5), (7, 0), (2, 0), (0, 3)]])
GLYPHS["K"] = (12, [[(1, 0), (1, 20)], [(11, 20), (1, 9)], [(4, 11), (11, 0)]])
GLYPHS["L"] = (11, [[(1, 20), (1, 0), (10, 0)]])
GLYPHS["M"] = (15, [[(1, 0), (1, 20), (7, 8), (14, 20), (14, 0)]])
GLYPHS["N"] = (13, [[(1, 0), (1, 20), (12, 0), (12, 20)]])
GLYPHS["O"] = (13, [[(3, 20), (9, 20), (12, 16), (12, 4), (9, 0), (3, 0),
                     (0, 4), (0, 16), (3, 20)]])
GLYPHS["P"] = (12, [[(1, 0), (1, 20)],
                    [(1, 20), (8, 20), (11, 17), (11, 12), (8, 9), (1, 9)]])
GLYPHS["Q"] = (13, [[(3, 20), (9, 20), (12, 16), (12, 4), (9, 0), (3, 0),
                     (0, 4), (0, 16), (3, 20)], [(8, 4), (13, -3)]])
GLYPHS["R"] = (12, [[(1, 0), (1, 20)],
                    [(1, 20), (8, 20), (11, 17), (11, 12), (8, 9), (1, 9)],
                    [(7, 9), (12, 0)]])
GLYPHS["S"] = (12, [[(11, 15), (8, 20), (3, 20), (0, 16), (1, 12), (5, 10),
                     (8, 10), (11, 7), (11, 3), (8, 0), (3, 0), (0, 4)]])
GLYPHS["T"] = (12, [[(0, 20), (12, 20)], [(6, 20), (6, 0)]])
GLYPHS["U"] = (13, [[(1, 20), (1, 5), (3, 0), (9, 0), (11, 5), (11, 20)]])
GLYPHS["V"] = (13, [[(1, 20), (6, 0), (12, 20)]])
GLYPHS["W"] = (16, [[(1, 20), (3, 0), (7, 8), (11, 0), (15, 20)]])
GLYPHS["X"] = (12, [[(1, 20), (11, 0)], [(11, 20), (1, 0)]])
GLYPHS["Y"] = (12, [[(1, 20), (6, 10), (11, 20)], [(6, 10), (6, 0)]])
GLYPHS["Z"] = (12, [[(1, 20), (11, 20), (1, 0), (11, 0)]])

# ---- digits
GLYPHS["0"] = (12, [[(3, 20), (8, 20), (11, 16), (11, 4), (8, 0), (3, 0),
                     (0, 4), (0, 16), (3, 20)], [(4, 15), (7, 5)]])
GLYPHS["1"] = (11, [[(6, 20), (6, 0)], [(2, 16), (6, 20)], [(2, 0), (10, 0)]])
GLYPHS["2"] = (12, [[(1, 16), (3, 20), (8, 20), (11, 17), (11, 12), (8, 8),
                     (1, 0), (11, 0)]])
GLYPHS["3"] = (12, [[(2, 16), (4, 20), (8, 20), (11, 16), (11, 12), (8, 9), (3, 9)],
                    [(3, 9), (9, 9), (11, 6), (11, 3), (8, 0), (4, 0), (1, 3)]])
GLYPHS["4"] = (12, [[(9, 20), (1, 7), (11, 7)], [(8, 20), (8, 0)]])
GLYPHS["5"] = (12, [[(11, 20), (1, 20), (1, 11), (8, 11), (11, 8), (11, 4),
                     (8, 0), (3, 0), (1, 2)]])
GLYPHS["6"] = (12, [[(11, 15), (9, 20), (4, 20), (1, 16), (1, 4), (3, 0),
                     (8, 0), (11, 3), (11, 7), (8, 10), (3, 10), (1, 7)]])
GLYPHS["7"] = (12, [[(1, 20), (11, 20), (4, 0)]])
GLYPHS["8"] = (12, [[(3, 20), (8, 20), (11, 17), (11, 13), (8, 10), (3, 10),
                     (0, 13), (0, 17), (3, 20)],
                    [(3, 10), (8, 10), (11, 7), (11, 3), (8, 0), (3, 0),
                     (0, 3), (0, 7), (3, 10)]])
GLYPHS["9"] = (12, [[(2, 4), (4, 0), (8, 0), (11, 3), (11, 16), (8, 20),
                     (3, 20), (0, 17), (0, 13), (3, 10), (8, 10), (11, 13),
                     (11, 0)]])

# ---- lowercase
GLYPHS["a"] = (11, [[(2, 13), (8, 13), (10, 11), (10, 3), (8, 0), (3, 0),
                     (1, 3), (1, 11), (3, 13)], [(10, 14), (10, 0)]])
GLYPHS["b"] = (11, [[(1, 0), (1, 20)],
                    [(3, 13), (9, 13), (11, 11), (11, 3), (9, 0), (3, 0),
                     (1, 3), (1, 11), (3, 13)]])
GLYPHS["c"] = (11, [[(10, 11), (8, 13), (3, 13), (1, 11), (1, 3), (3, 0),
                     (8, 0), (10, 2)]])
GLYPHS["d"] = (11, [[(2, 13), (8, 13), (10, 11), (10, 3), (8, 0), (3, 0),
                     (1, 3), (1, 11), (3, 13)], [(10, 20), (10, 0)]])
GLYPHS["e"] = (11, [[(11, 8), (10, 12), (7, 14), (3, 14), (1, 11), (1, 4),
                     (3, 1), (8, 1), (10, 3), (11, 6)], [(1, 7), (10, 7)]])
GLYPHS["f"] = (9, [[(8, 20), (3, 20), (1, 17), (1, 0)], [(1, 11), (7, 11)]])
GLYPHS["g"] = (11, [[(2, 13), (8, 13), (10, 11), (10, 3), (8, 0), (3, 0),
                     (1, 3), (1, 11), (3, 13)],
                    [(10, 13), (10, -1), (8, -6), (3, -6), (1, -4)]])
GLYPHS["h"] = (11, [[(1, 0), (1, 20)],
                    [(1, 13), (1, 8), (3, 5), (8, 5), (10, 8), (10, 0)]])
GLYPHS["i"] = (6, [[(3, 0), (3, 13)],
                   [(2, 17), (3, 19), (4, 17), (3, 15), (2, 17)]])
GLYPHS["j"] = (8, [[(6, 20), (6, -1), (4, -6), (1, -6), (0, -4)],
                   [(5, 17), (6, 19), (7, 17), (6, 15), (5, 17)]])
GLYPHS["k"] = (11, [[(1, 0), (1, 20)], [(10, 13), (1, 6)], [(4, 8), (10, 0)]])
GLYPHS["l"] = (6, [[(3, 0), (3, 20)]])
GLYPHS["m"] = (13, [[(1, 0), (1, 13)],
                    [(1, 12), (1, 7), (3, 5), (5, 5), (6, 7), (6, 0)],
                    [(6, 12), (6, 7), (8, 5), (10, 5), (11, 7), (11, 0)]])
GLYPHS["n"] = (11, [[(1, 0), (1, 13)],
                    [(1, 13), (1, 8), (3, 5), (8, 5), (10, 8), (10, 0)]])
GLYPHS["o"] = (11, [[(3, 13), (9, 13), (11, 11), (11, 3), (9, 0), (3, 0),
                     (1, 3), (1, 11), (3, 13)]])
GLYPHS["p"] = (11, [[(1, 13), (1, -6)],
                    [(1, 13), (1, 4), (3, 1), (8, 1), (10, 3), (10, 11),
                     (8, 13), (3, 13), (1, 11)]])
GLYPHS["q"] = (11, [[(2, 13), (8, 13), (10, 11), (10, 3), (8, 0), (3, 0),
                     (1, 3), (1, 11), (3, 13)], [(10, 13), (10, -6)]])
GLYPHS["r"] = (9, [[(1, 0), (1, 13)], [(1, 13), (1, 6), (4, 4), (7, 5), (9, 8)]])
GLYPHS["s"] = (11, [[(10, 11), (8, 13), (3, 13), (1, 11), (1, 9), (3, 7),
                     (8, 6), (10, 4), (10, 2), (8, 0), (3, 0), (1, 2)]])
GLYPHS["t"] = (9, [[(5, 20), (5, 2), (6, 0), (8, 0)], [(1, 11), (8, 11)]])
GLYPHS["u"] = (11, [[(1, 13), (1, 4), (3, 0), (8, 0), (10, 3), (10, 13)]])
GLYPHS["v"] = (11, [[(1, 13), (5, 0), (10, 13)]])
GLYPHS["w"] = (13, [[(1, 13), (3, 0), (6, 7), (9, 0), (12, 13)]])
GLYPHS["x"] = (11, [[(1, 13), (10, 0)], [(10, 13), (1, 0)]])
GLYPHS["y"] = (11, [[(1, 13), (5, 0), (10, 13)], [(5, 1), (5, -5), (2, -7)]])
GLYPHS["z"] = (11, [[(1, 13), (10, 13), (1, 0), (10, 0)]])

# ---- punctuation and symbols
GLYPHS["."] = (5, [[(2, 0), (3, 2), (4, 0), (3, -2), (2, 0)]])
GLYPHS[","] = (5, [[(3, 2), (2, 0), (2, -3), (0, -6)]])
GLYPHS[":"] = (5, [[(2, 9), (3, 11), (4, 9), (3, 7), (2, 9)],
                   [(2, 0), (3, 2), (4, 0), (3, -2), (2, 0)]])
GLYPHS[";"] = (5, [[(2, 9), (3, 11), (4, 9), (3, 7), (2, 9)],
                   [(3, 2), (2, 0), (2, -3), (0, -6)]])
GLYPHS["!"] = (5, [[(3, 20), (3, 6)], [(2, 0), (3, 2), (4, 0), (3, -2), (2, 0)]])
GLYPHS["?"] = (11, [[(2, 15), (4, 20), (8, 20), (11, 16), (11, 12), (8, 9),
                     (4, 8), (4, 5)],
                    [(3, 0), (4, 2), (5, 0), (4, -2), (3, 0)]])
GLYPHS["'"] = (5, [[(3, 20), (2, 14)]])
GLYPHS['"'] = (9, [[(2, 20), (1, 14)], [(6, 20), (5, 14)]])
GLYPHS["("] = (7, [[(6, 20), (3, 14), (3, 6), (6, 0)]])
GLYPHS[")"] = (7, [[(0, 20), (3, 14), (3, 6), (0, 0)]])
GLYPHS["-"] = (11, [[(0, 8), (10, 8)]])
GLYPHS["–"] = (13, [[(0, 8), (12, 8)]])
GLYPHS["—"] = (17, [[(0, 8), (16, 8)]])
GLYPHS["/"] = (9, [[(2, 0), (8, 20)]])
GLYPHS["%"] = (12, [[(1, 0), (10, 20)],
                    [(2, 16), (3, 18), (4, 16), (3, 14), (2, 16)],
                    [(7, 4), (8, 6), (9, 4), (8, 2), (7, 4)]])
GLYPHS["+"] = (12, [[(6, 2), (6, 14)], [(1, 8), (11, 8)]])
GLYPHS["="] = (11, [[(1, 6), (10, 6)], [(1, 11), (10, 11)]])
GLYPHS["×"] = (11, [[(1, 13), (10, 4)], [(10, 13), (1, 4)]])
GLYPHS["•"] = (7, [[(1, 8), (3, 10), (5, 8), (3, 6), (1, 8)]])
GLYPHS["·"] = (5, [[(2, 8), (3, 9), (4, 8), (3, 7), (2, 8)]])
GLYPHS["$"] = (11, [[(10, 15), (8, 20), (3, 20), (0, 16), (1, 12), (5, 10),
                     (8, 10), (11, 7), (11, 3), (8, 0), (3, 0), (0, 4)],
                    [(5, 22), (5, -2)]])
GLYPHS["&"] = (12, [[(9, 17), (7, 20), (3, 20), (1, 17), (1, 13), (4, 10),
                     (9, 8), (11, 4), (10, 0), (5, 0), (2, 3), (9, 13)]])
GLYPHS[" "] = (6, [])

# ---- accented characters (base glyph + accent stroke, written here)
_ACUTE_LO = [(3, 18), (6, 22)]
_ACUTE_HI = [(4, 23), (7, 27)]
_TILDE_LO = [(2, 18), (4, 20), (6, 18), (8, 20)]
_TILDE_HI = [(2, 23), (4, 25), (6, 23), (8, 25)]


def _accent(base, extra):
    w, strokes = GLYPHS[base]
    return (w, strokes + [extra])


GLYPHS["á"] = _accent("a", _ACUTE_LO)
GLYPHS["é"] = _accent("e", _ACUTE_LO)
GLYPHS["í"] = (6, [[(3, 0), (3, 13)], [(3, 19), (6, 23)]])
GLYPHS["ó"] = _accent("o", _ACUTE_LO)
GLYPHS["ú"] = _accent("u", _ACUTE_LO)
GLYPHS["ñ"] = _accent("n", _TILDE_LO)
GLYPHS["Á"] = _accent("A", _ACUTE_HI)
GLYPHS["É"] = _accent("E", _ACUTE_HI)
GLYPHS["Í"] = _accent("I", _ACUTE_HI)
GLYPHS["Ó"] = _accent("O", _ACUTE_HI)
GLYPHS["Ú"] = _accent("U", _ACUTE_HI)
GLYPHS["Ñ"] = _accent("N", _TILDE_HI)


# ---- corrected advances: a glyph's advance must cover its ink plus a
# side bearing on each side, or neighbouring letters collide. The table
# above was drawn with advances barely wider than the ink, so at small
# sizes the anti-aliased stroke (about 1.5 px) bled into the next cell:
# e.g. "e" and "o" span to x=11 with advance 11, i.e. zero bearing, so
# their strokes overlapped the next glyph by ~1 px per join. Recompute
# every advance from the stroke extents: advance = max x extent + a
# bearing on each side (bearing = max(1.5 grid units, 18% of the glyph's
# ink width)); the space gets a full narrow-glyph width. text_width /
# wrap_text / draw_text all read these advances, so every measurement on
# the page is now the real drawn width.
def _fix_advances():
    for ch, (_adv, strokes) in list(GLYPHS.items()):
        if not strokes:
            GLYPHS[ch] = (7.0, strokes)
            continue
        xs = [px for st in strokes for (px, _py) in st]
        w = max(xs) - min(xs)
        bearing = max(1.5, 0.18 * w)
        GLYPHS[ch] = (max(xs) + 2.0 * bearing, strokes)


_fix_advances()

# ---------------------------------------------------------------- text engine
_NORM = {"’": "'", "‘": "'", "“": '"', "”": '"', "…": "..."}


def _norm_char(ch):
    return _NORM.get(ch, ch)


def glyph_width(ch, size, spacing=0.0):
    g = GLYPHS.get(_norm_char(ch))
    if g is None:
        return 0.0
    return g[0] * (size / 20.0) + spacing


def text_width(s, size, spacing=0.0):
    w = 0.0
    for ch in s:
        w += glyph_width(ch, size, spacing)
    return w


def _draw_glyph(x, ybase, ch, size, color, w_ss, serif):
    """Draw one glyph; x = left edge (final px), ybase = baseline (final px).
    Returns the advance in final px."""
    g = GLYPHS.get(_norm_char(ch))
    if g is None:
        return 0.0
    adv, strokes = g
    sc = size / 20.0
    for stroke in strokes:
        if len(stroke) == 1:
            continue
        pts = [((x + px * sc) * SS, (ybase - py * sc) * SS) for px, py in stroke]
        stroke_poly(pts, color, w_ss)
        if serif:
            # serif ticks at the feet/tops of near-vertical stems
            for i, (px, py) in enumerate(stroke):
                vert = False
                if i > 0:
                    dx = px - stroke[i - 1][0]
                    dy = py - stroke[i - 1][1]
                    if abs(dx) <= 1.5 and abs(dy) >= 3:
                        vert = True
                if i < len(stroke) - 1:
                    dx = stroke[i + 1][0] - px
                    dy = stroke[i + 1][1] - py
                    if abs(dx) <= 1.5 and abs(dy) >= 3:
                        vert = True
                if vert and min(abs(py - lv) for lv in (0, 14, 20)) <= 1.5:
                    tx = (x + px * sc) * SS
                    ty = (ybase - py * sc) * SS
                    tl = 1.2 * sc * SS
                    stroke_line(tx - tl, ty, tx + tl, ty, color, w_ss)
    return adv * sc


def draw_text(x, y, s, size, color, weight=1.3, serif=False, align="left",
              spacing=0.0):
    """Draw text; y is the baseline in final px. Returns the width drawn."""
    w = text_width(s, size, spacing)
    if align == "center":
        x -= w / 2.0
    elif align == "right":
        x -= w
    w_ss = max(1.0, weight * SS)
    cx = x
    for ch in s:
        cx += _draw_glyph(cx, y, ch, size, color, w_ss, serif)
        cx += spacing
    return w


def wrap_text(s, size, max_w, spacing=0.0):
    """Greedy word wrap; returns a list of lines (explicit \n respected)."""
    lines = []
    for chunk in s.split("\n"):
        words = chunk.split(" ")
        cur = ""
        for wd in words:
            trial = wd if not cur else cur + " " + wd
            if text_width(trial, size, spacing) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        lines.append(cur)
    return lines


def draw_para(x, y, s, size, max_w, color, leading=None, weight=1.3,
              spacing=0.0):
    """Draw a wrapped paragraph; y is the first baseline. Returns the
    y of the next free baseline (one leading below the last line)."""
    if leading is None:
        leading = size * 1.32
    lines = wrap_text(s, size, max_w, spacing)
    cy = y
    for ln in lines:
        draw_text(x, cy, ln, size, color, weight=weight, spacing=spacing)
        cy += leading
    return cy


def draw_specimen():
    """Test page: every glyph at several sizes, to check legibility."""
    fill_rect(0, 0, W, H, PAPER)
    draw_text(512, 60, "THE WORLD TODAY", 54, INK, weight=3.1, serif=True,
              align="center")
    draw_text(512, 92, "SUNDAY 29 NOVEMBER 2026", 15, NAVY, weight=1.6,
              serif=True, align="center")
    draw_text(512, 122, "Sánchez concedes · Feijóo wins · Ebola 6,025", 15,
              NAVY, weight=1.4, align="center")
    y = 170
    draw_text(40, y, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", 22, INK, weight=1.8,
              serif=True)
    y += 34
    draw_text(40, y, "abcdefghijklmnopqrstuvwxyz", 22, INK, weight=1.8)
    y += 34
    draw_text(40, y, "0123456789 .,;:!? '\"() - – — / % + = × • $ & áéíóúñ ÁÉÍÓÚÑ",
              22, INK, weight=1.8)
    y += 44
    draw_text(40, y, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", 13, INK, weight=1.3,
              serif=True)
    y += 22
    draw_text(40, y, "abcdefghijklmnopqrstuvwxyz", 13, INK, weight=1.3)
    y += 22
    draw_text(40, y, "0123456789 .,;:!? '\"() - – — / % + = × • $ & áéíóúñ",
              13, INK, weight=1.3)
    y += 40
    body = ("The People's Party wins about 134 seats with Vox on 52; "
            "Sánchez concedes after eight years. Turnout tops 79%, the "
            "highest in 40 years. Ebola deaths pass 6,000 in DR Congo.")
    draw_para(40, y, body, 11.5, 944, INK, weight=1.5)
    y += 60
    draw_text(40, y, "6,025", 44, GOLD_D, weight=2.6, serif=True)
    draw_text(200, y, "186", 44, NAVY, weight=2.6, serif=True)
    draw_text(360, y, "54.3%", 44, INK, weight=2.6, serif=True)
    draw_text(560, y, "162", 44, RED, weight=2.6, serif=True)
    draw_text(720, y, "2–1", 44, GREEN, weight=2.6, serif=True)
    return save_png(os.path.join(output_dir(), "specimen.png"))

# ---------------------------------------------------------------- scene helpers
def R(x, y, w, h, c):
    fill_rect(x, y, x + w, y + h, c)


def P(pts, c):
    fill_poly([(px * SS, py * SS) for px, py in pts], c)


def C(cx, cy, r, c):
    fill_circle(cx * SS, cy * SS, r * SS, c)


def L(x0, y0, x1, y1, c, w=1.0):
    stroke_line(x0 * SS, y0 * SS, x1 * SS, y1 * SS, c, w * SS)


def border(x0, y0, x1, y1, c, w=1.0):
    fill_rect(x0, y0, x1, y0 + w, c)
    fill_rect(x0, y1 - w, x1, y1, c)
    fill_rect(x0, y0, x0 + w, y1, c)
    fill_rect(x1 - w, y0, x1, y1, c)


# ---------------------------------------------------------------- drawn scenes
def scene_ebola(x, y, w, h):
    R(x, y, w, h * 0.62, (242, 216, 160))
    R(x, y + h * 0.62, w, h * 0.38, (232, 200, 138))
    C(x + w * 0.80, y + h * 0.24, w * 0.075, (232, 164, 60))
    # white clinic tents
    P([(x + w * 0.08, y + h * 0.92), (x + w * 0.24, y + h * 0.52),
       (x + w * 0.40, y + h * 0.92)], WHITE)
    P([(x + w * 0.46, y + h * 0.92), (x + w * 0.60, y + h * 0.60),
       (x + w * 0.74, y + h * 0.92)], (245, 244, 238))
    # red crosses on the tents
    R(x + w * 0.215, y + h * 0.68, w * 0.02, h * 0.10, RED)
    R(x + w * 0.185, y + h * 0.71, w * 0.08, h * 0.03, RED)
    # acacia trees
    for tx in (0.05, 0.88):
        R(x + w * tx, y + h * 0.70, w * 0.015, h * 0.22, (90, 60, 30))
        C(x + w * (tx + 0.01), y + h * 0.66, w * 0.05, (74, 120, 52))


def scene_hemicycle(x, y, w, h):
    R(x, y, w, h, (239, 230, 204))
    cx, cy = x + w * 0.5, y + h * 1.02
    cols = [(46, 95, 163)] * 9 + [(78, 139, 46)] * 4 + [(193, 39, 45)] * 8 \
        + [(120, 116, 100)] * 3
    import math as _m
    for i, col in enumerate(cols):
        ang = _m.pi * (1 - i / (len(cols) - 1))
        px = cx + w * 0.40 * _m.cos(ang)
        py = cy - h * 0.78 * _m.sin(ang)
        C(px, py, w * 0.028, col)
    R(x + w * 0.42, y + h * 0.88, w * 0.16, h * 0.10, NAVY)
    draw_text(cx, y + h * 0.86, "186", 15, GOLD, weight=1.8, align="center")


def scene_kyiv(x, y, w, h):
    R(x, y, w, h, (10, 20, 44))
    # stars
    for sx, sy in ((0.08, 0.12), (0.22, 0.06), (0.38, 0.16), (0.55, 0.08),
                   (0.70, 0.14), (0.86, 0.06), (0.94, 0.22), (0.30, 0.24)):
        C(x + w * sx, y + h * sy, 1.1, (255, 244, 200))
    C(x + w * 0.82, y + h * 0.20, w * 0.05, (240, 232, 200))
    # building silhouettes with lit windows
    for bx, bw, bh in ((0.02, 0.16, 0.42), (0.20, 0.12, 0.55), (0.34, 0.18, 0.38),
                       (0.54, 0.14, 0.50), (0.70, 0.12, 0.34), (0.84, 0.14, 0.46)):
        R(x + w * bx, y + h * (1 - bh), w * bw, h * bh, (6, 12, 28))
        for wy in (0.12, 0.22, 0.32):
            R(x + w * (bx + 0.03), y + h * (1 - bh + wy), w * 0.02, h * 0.05,
              (232, 185, 60))
    # drones with dotted trails
    for dx, dy in ((0.30, 0.30), (0.55, 0.22), (0.75, 0.34)):
        for k in range(4):
            C(x + w * (dx - k * 0.03), y + h * (dy + k * 0.02), 1.0,
              (255, 200, 80))
        C(x + w * dx, y + h * dy, 2.2, (255, 220, 120))


def scene_tanker(x, y, w, h):
    R(x, y, w, h * 0.55, (58, 90, 122))
    R(x, y + h * 0.55, w, h * 0.45, (30, 58, 92))
    C(x + w * 0.80, y + h * 0.30, w * 0.07, (240, 200, 120))
    # hull
    P([(x + w * 0.06, y + h * 0.62), (x + w * 0.94, y + h * 0.62),
       (x + w * 0.86, y + h * 0.82), (x + w * 0.14, y + h * 0.82)], (140, 40, 36))
    R(x + w * 0.10, y + h * 0.58, w * 0.80, h * 0.05, (20, 20, 24))
    # bridge tower
    R(x + w * 0.78, y + h * 0.40, w * 0.10, h * 0.20, (230, 230, 225))
    # flames on deck
    for fx in (0.30, 0.42, 0.55):
        P([(x + w * fx, y + h * 0.58), (x + w * (fx + 0.04), y + h * 0.34),
           (x + w * (fx + 0.08), y + h * 0.58)], (232, 120, 30))
        P([(x + w * (fx + 0.015), y + h * 0.58), (x + w * (fx + 0.04),
           y + h * 0.44), (x + w * (fx + 0.065), y + h * 0.58)], (250, 200, 60))
    # smoke
    for sx, sy, sr in ((0.46, 0.28, 0.05), (0.50, 0.20, 0.06), (0.55, 0.12, 0.07)):
        C(x + w * sx, y + h * sy, w * sr, (120, 120, 118))


def scene_ballot(x, y, w, h):
    R(x, y, w, h, (239, 230, 204))
    # ballot box
    R(x + w * 0.28, y + h * 0.42, w * 0.44, h * 0.48, (46, 95, 163))
    R(x + w * 0.38, y + h * 0.36, w * 0.24, h * 0.06, (20, 40, 80))
    # paper slip
    P([(x + w * 0.40, y + h * 0.36), (x + w * 0.44, y + h * 0.10),
       (x + w * 0.58, y + h * 0.10), (x + w * 0.62, y + h * 0.36)], WHITE)
    # green check on the box
    L(x + w * 0.34, y + h * 0.66, x + w * 0.44, y + h * 0.78, WHITE, 2.2)
    L(x + w * 0.44, y + h * 0.78, x + w * 0.64, y + h * 0.52, WHITE, 2.2)


def scene_f1(x, y, w, h):
    R(x, y, w, h * 0.62, (216, 228, 240))
    R(x, y + h * 0.62, w, h * 0.38, (90, 90, 92))
    # track dashes
    for i in range(6):
        R(x + w * (0.04 + i * 0.16), y + h * 0.78, w * 0.09, h * 0.04, WHITE)
    # race car
    P([(x + w * 0.18, y + h * 0.78), (x + w * 0.24, y + h * 0.62),
       (x + w * 0.52, y + h * 0.62), (x + w * 0.66, y + h * 0.72),
       (x + w * 0.70, y + h * 0.78)], (193, 39, 45))
    C(x + w * 0.30, y + h * 0.80, w * 0.05, (20, 20, 22))
    C(x + w * 0.60, y + h * 0.80, w * 0.05, (20, 20, 22))
    # checkered flag
    for r in range(2):
        for c in range(4):
            col = (20, 20, 22) if (r + c) % 2 == 0 else WHITE
            R(x + w * (0.80 + c * 0.045), y + h * (0.10 + r * 0.09),
              w * 0.045, h * 0.09, col)
    L(x + w * 0.80, y + h * 0.08, x + w * 0.80, y + h * 0.52, (20, 20, 22), 1.2)


def scene_davis(x, y, w, h):
    R(x, y, w, h, (62, 139, 79))
    R(x + w * 0.06, y + h * 0.14, w * 0.88, h * 0.72, (46, 110, 62))
    # court lines
    border(x + w * 0.10, y + h * 0.20, x + w * 0.90, y + h * 0.80, WHITE, 1.0)
    L(x + w * 0.10, y + h * 0.50, x + w * 0.90, y + h * 0.50, WHITE, 1.0)
    # net
    L(x + w * 0.10, y + h * 0.44, x + w * 0.90, y + h * 0.44, WHITE, 1.4)
    # ball
    C(x + w * 0.68, y + h * 0.30, w * 0.06, (210, 230, 80))
    # trophy
    R(x + w * 0.16, y + h * 0.58, w * 0.10, h * 0.12, GOLD)
    R(x + w * 0.185, y + h * 0.70, w * 0.05, h * 0.06, GOLD)
    R(x + w * 0.15, y + h * 0.76, w * 0.12, h * 0.04, GOLD)


def scene_swiss(x, y, w, h):
    R(x, y, w, h, (239, 230, 204))
    # red square with white cross
    R(x + w * 0.10, y + h * 0.12, w * 0.42, h * 0.76, RED)
    R(x + w * 0.25, y + h * 0.24, w * 0.12, h * 0.52, WHITE)
    R(x + w * 0.16, y + h * 0.38, w * 0.30, h * 0.20, WHITE)
    # ballot paper with check
    P([(x + w * 0.60, y + h * 0.16), (x + w * 0.64, y + h * 0.10),
       (x + w * 0.88, y + h * 0.10), (x + w * 0.92, y + h * 0.16),
       (x + w * 0.92, y + h * 0.86), (x + w * 0.60, y + h * 0.86)], WHITE)
    L(x + w * 0.64, y + h * 0.50, x + w * 0.71, y + h * 0.68, GREEN, 2.0)
    L(x + w * 0.71, y + h * 0.68, x + w * 0.88, y + h * 0.30, GREEN, 2.0)
    R(x + w * 0.64, y + h * 0.76, w * 0.24, h * 0.02, (150, 150, 145))


def scene_mine(x, y, w, h):
    R(x, y, w, h * 0.55, (216, 200, 160))
    P([(x, y + h), (x + w * 0.30, y + h * 0.30), (x + w, y + h)], (150, 110, 70))
    C(x + w * 0.82, y + h * 0.18, w * 0.07, (240, 200, 110))
    # headframe derrick
    L(x + w * 0.42, y + h * 0.92, x + w * 0.50, y + h * 0.34, (60, 40, 20), 2.0)
    L(x + w * 0.58, y + h * 0.92, x + w * 0.50, y + h * 0.34, (60, 40, 20), 2.0)
    L(x + w * 0.45, y + h * 0.72, x + w * 0.55, y + h * 0.72, (60, 40, 20), 1.4)
    L(x + w * 0.47, y + h * 0.52, x + w * 0.53, y + h * 0.52, (60, 40, 20), 1.4)
    R(x + w * 0.46, y + h * 0.28, w * 0.08, h * 0.08, (60, 40, 20))


def scene_sudan(x, y, w, h):
    R(x, y, w, h * 0.60, (232, 200, 140))
    R(x, y + h * 0.60, w, h * 0.40, (200, 164, 110))
    C(x + w * 0.82, y + h * 0.20, w * 0.08, (240, 190, 100))
    # huts
    for hx, hw in ((0.08, 0.22), (0.38, 0.26), (0.68, 0.20)):
        R(x + w * hx, y + h * 0.72, w * hw, h * 0.20, (150, 110, 70))
        P([(x + w * (hx - 0.02), y + h * 0.72), (x + w * (hx + hw / 2), y + h * 0.48),
           (x + w * (hx + hw + 0.02), y + h * 0.72)], (120, 84, 50))
    # smoke column
    for sx, sy, sr in ((0.52, 0.44, 0.05), (0.55, 0.32, 0.06), (0.58, 0.20, 0.07)):
        C(x + w * sx, y + h * sy, w * sr, (140, 138, 132))
    # acacia
    R(x + w * 0.90, y + h * 0.60, w * 0.015, h * 0.30, (90, 60, 30))
    C(x + w * 0.91, y + h * 0.56, w * 0.06, (74, 120, 52))


def scene_rocket(x, y, w, h):
    R(x, y, w, h * 0.34, (24, 44, 88))
    R(x, y + h * 0.34, w, h * 0.33, (48, 78, 130))
    R(x, y + h * 0.67, w, h * 0.33, (120, 140, 170))
    for sx, sy in ((0.10, 0.10), (0.30, 0.06), (0.70, 0.12), (0.88, 0.08)):
        C(x + w * sx, y + h * sy, 1.1, WHITE)
    # launch tower
    R(x + w * 0.62, y + h * 0.30, w * 0.03, h * 0.62, (60, 60, 64))
    # rocket body
    P([(x + w * 0.44, y + h * 0.72), (x + w * 0.44, y + h * 0.34),
       (x + w * 0.50, y + h * 0.22), (x + w * 0.56, y + h * 0.34),
       (x + w * 0.56, y + h * 0.72)], WHITE)
    R(x + w * 0.44, y + h * 0.52, w * 0.12, h * 0.04, RED)
    # flame + smoke
    P([(x + w * 0.45, y + h * 0.72), (x + w * 0.50, y + h * 0.94),
       (x + w * 0.55, y + h * 0.72)], (240, 140, 40))
    for sx, sy, sr in ((0.38, 0.88, 0.06), (0.50, 0.94, 0.07), (0.62, 0.88, 0.06)):
        C(x + w * sx, y + h * sy, w * sr, (200, 200, 196))


def scene_shenzhou(x, y, w, h):
    R(x, y, w, h * 0.40, (90, 60, 110))
    R(x, y + h * 0.40, w, h * 0.30, (200, 110, 80))
    R(x, y + h * 0.70, w, h * 0.30, (70, 60, 70))
    # parachute
    P([(x + w * 0.28, y + h * 0.42), (x + w * 0.50, y + h * 0.10),
       (x + w * 0.72, y + h * 0.42)], (200, 60, 50))
    P([(x + w * 0.28, y + h * 0.42), (x + w * 0.50, y + h * 0.10),
       (x + w * 0.50, y + h * 0.42)], (240, 240, 235))
    L(x + w * 0.36, y + h * 0.42, x + w * 0.47, y + h * 0.66, (30, 30, 34), 1.0)
    L(x + w * 0.64, y + h * 0.42, x + w * 0.53, y + h * 0.66, (30, 30, 34), 1.0)
    # capsule
    P([(x + w * 0.42, y + h * 0.66), (x + w * 0.58, y + h * 0.66),
       (x + w * 0.60, y + h * 0.78), (x + w * 0.40, y + h * 0.78)], (40, 40, 44))
    C(x + w * 0.50, y + h * 0.72, w * 0.02, (240, 200, 120))
    # mountains
    P([(x, y + h), (x + w * 0.25, y + h * 0.78), (x + w * 0.55, y + h),
       (x + w * 0.80, y + h * 0.82), (x + w, y + h)], (40, 36, 44))


def scene_rugby(x, y, w, h):
    R(x, y, w, h, (62, 139, 79))
    R(x + w * 0.06, y + h * 0.10, w * 0.88, h * 0.80, (46, 110, 62))
    border(x + w * 0.10, y + h * 0.16, x + w * 0.90, y + h * 0.84, WHITE, 1.0)
    L(x + w * 0.10, y + h * 0.50, x + w * 0.90, y + h * 0.50, WHITE, 1.0)
    # goal posts
    L(x + w * 0.46, y + h * 0.20, x + w * 0.46, y + h * 0.62, WHITE, 1.6)
    L(x + w * 0.54, y + h * 0.20, x + w * 0.54, y + h * 0.62, WHITE, 1.6)
    L(x + w * 0.46, y + h * 0.44, x + w * 0.54, y + h * 0.44, WHITE, 1.6)
    # ball
    C(x + w * 0.70, y + h * 0.66, w * 0.055, (150, 100, 60))
    L(x + w * 0.66, y + h * 0.66, x + w * 0.74, y + h * 0.66, WHITE, 1.0)
    # confetti
    for cx, cy, col in ((0.16, 0.24, GOLD), (0.24, 0.32, RED),
                        (0.82, 0.26, GOLD), (0.88, 0.36, WHITE),
                        (0.30, 0.70, GOLD), (0.84, 0.72, RED)):
        C(x + w * cx, y + h * cy, 1.2, col)


SCENES = {"ebola": scene_ebola, "hemicycle": scene_hemicycle,
          "kyiv": scene_kyiv, "tanker": scene_tanker, "ballot": scene_ballot,
          "f1": scene_f1, "davis": scene_davis, "swiss": scene_swiss,
          "mine": scene_mine, "sudan": scene_sudan, "rocket": scene_rocket,
          "shenzhou": scene_shenzhou, "rugby": scene_rugby}

# ---------------------------------------------------------------- world map
# Rough continent outlines in (u, v): u = (lon+180)/360, v = (90-lat)/180.
CONTINENTS = [
    [(-168, 66), (-140, 70), (-125, 71), (-110, 68), (-95, 69), (-85, 66),
     (-75, 62), (-65, 60), (-55, 52), (-60, 45), (-70, 42), (-75, 35),
     (-80, 32), (-81, 25), (-84, 30), (-90, 21), (-95, 19), (-100, 23),
     (-105, 20), (-110, 25), (-115, 30), (-120, 34), (-125, 40),
     (-125, 49), (-130, 54), (-140, 60), (-155, 58), (-165, 60)],
    [(-78, 8), (-72, 11), (-62, 9), (-52, 5), (-50, 0), (-40, -5),
     (-35, -8), (-40, -20), (-48, -28), (-58, -35), (-65, -45), (-70, -55),
     (-73, -50), (-72, -40), (-70, -30), (-80, -20), (-81, -5), (-80, 0)],
    [(-17, 15), (-16, 20), (-10, 31), (-5, 35), (10, 37), (20, 32),
     (30, 31), (35, 28), (43, 12), (51, 11), (48, 0), (40, -10), (40, -20),
     (35, -28), (28, -33), (18, -35), (12, -18), (9, -1), (9, 4), (-8, 5)],
    [(-10, 36), (-9, 43), (-2, 49), (0, 51), (5, 53), (8, 57), (18, 56),
     (21, 59), (24, 58), (30, 60), (30, 70), (45, 68), (60, 70), (70, 72),
     (80, 73), (100, 76), (120, 74), (140, 72), (160, 70), (178, 65),
     (170, 60), (160, 55), (155, 50), (142, 45), (140, 40), (135, 35),
     (130, 33), (127, 35), (122, 30), (120, 25), (110, 20), (105, 10),
     (100, 8), (98, 12), (95, 16), (92, 21), (88, 22), (80, 13), (77, 8),
     (73, 16), (67, 25), (61, 25), (57, 27), (52, 29), (48, 30), (43, 17),
     (39, 21), (35, 29), (36, 36), (30, 36), (27, 40), (23, 36), (19, 42),
     (12, 44), (8, 44), (3, 43), (-1, 38), (-9, 37)],
    [(113, -22), (114, -30), (115, -35), (120, -34), (129, -32), (132, -32),
     (137, -35), (140, -38), (145, -38), (150, -37), (153, -32), (153, -27),
     (150, -23), (146, -19), (142, -15), (142, -11), (136, -12), (132, -12),
     (126, -14), (122, -17), (118, -20)],
    [(-58, 64), (-45, 60), (-30, 68), (-20, 70), (-30, 76), (-50, 78),
     (-58, 72)],
    [(-5, 50), (-3, 53), (-5, 56), (-2, 58), (0, 53), (1, 51)],
    [(130, 31), (132, 33), (135, 34), (137, 35), (140, 38), (141, 41),
     (143, 43), (140, 45), (138, 44), (136, 40), (133, 36), (130, 33)],
    [(44, -16), (47, -15), (50, -17), (49, -22), (45, -25), (43, -20)],
    [(167, -45), (174, -41), (176, -38), (173, -35), (168, -43)],
]


PINS = [("Kinshasa", 15.3, -4.3), ("Madrid", -3.7, 40.4),
        ("Kyiv", 30.5, 50.4), ("Hormuz", 56.5, 26.5),
        ("Taipei", 121.6, 25.0), ("Lusail", 51.5, 25.4),
        ("Bologna", 11.3, 44.5), ("Bern", 7.4, 46.9),
        ("Kohlu", 69.4, 29.9), ("W. Kordofan", 28.5, 12.0),
        ("Cape Canaveral", -80.6, 28.4), ("Inner Mongolia", 111.7, 40.8),
        ("Twickenham", -0.34, 51.45)]


def _map_xy(x, y, w, h, lon, lat):
    u = (lon + 180.0) / 360.0
    v = (90.0 - lat) / 180.0
    return x + u * w, y + (v - 0.02) * 1.12 * h


def draw_map(x, y, w, h):
    R(x, y, w, h, SEA)
    for cont in CONTINENTS:
        pts = []
        for lon, lat in cont:
            px, py = _map_xy(x, y, w, h, lon, lat)
            pts.append((px * SS, py * SS))
        fill_poly(pts, (232, 216, 170))
    for i, (name, lon, lat) in enumerate(PINS, 1):
        px, py = _map_xy(x, y, w, h, lon, lat)
        C(px, py, 6, RED)
        draw_text(px, py + 2.5, str(i), 7.5, WHITE, weight=1.3,
                  align="center")

# ---------------------------------------------------------------- layout
BADGE_COLORS = {"OFFICIAL": NAVY, "CONFIRMED": GREEN, "REPORTED": AMBER,
                "CLAIM": RED}


def draw_badge(x_right, y_top, label, color, size=8.0):
    bw = text_width(label, size) + 10
    R(x_right - bw, y_top, bw, 12, color)
    draw_text(x_right - bw / 2, y_top + 9.5, label, size, WHITE, weight=1.3,
              align="center")
    return bw


def hero_card(x, y, w, h, num, place, topic, badge, scene, headline, body,
              why, sources):
    border(x, y, x + w, y + h, BORDER, 1.0)
    SCENES[scene](x + 1, y + 1, w - 2, 88)
    ky = y + 88
    R(x, ky, w, 18, PAPER)
    draw_text(x + 6, ky + 13, "%d · %s – %s" % (num, place, topic), 9.5, NAVY,
              weight=1.5)
    draw_badge(x + w - 6, ky + 3, badge, BADGE_COLORS[badge], 8.0)
    hy = ky + 40
    for i, ln in enumerate(wrap_text(headline, 18, w - 14)):
        draw_text(x + 7, hy + i * 22, ln, 18, INK, weight=2.0, serif=True)
    by = ky + 84
    draw_para(x + 7, by, body, 10.5, w - 14, INK, leading=13.5, weight=1.25)
    wy = ky + 122
    pre = "WHY IT MATTERS: "
    lines = wrap_text(pre + why, 9, w - 14)
    draw_text(x + 7, wy, pre, 9, RED, weight=1.8)
    draw_text(x + 7 + text_width(pre, 9), wy, lines[0][len(pre):], 9, INK,
              weight=1.2)
    if len(lines) > 1:
        draw_text(x + 7, wy + 11, lines[1], 9, INK, weight=1.2)
    # sources sit inside the card (ky + 145); the old ky + 158 put them
    # 10 px below the card, where the next row's scenes painted over them
    draw_text(x + 7, ky + 145, sources, 7.5, GREY, weight=1.2)


def small_card(x, y, w, num, place, badge, scene, headline, body, sources):
    border(x, y, x + w, y + 104, BORDER, 1.0)
    SCENES[scene](x + 1, y + 1, w - 2, 34)
    draw_text(x + 5, y + 46, "%d %s" % (num, place), 8.5, NAVY, weight=1.4)
    draw_badge(x + w - 4, y + 37, badge, BADGE_COLORS[badge], 7.0)
    hy = y + 60
    for i, ln in enumerate(wrap_text(headline, 10, w - 10)):
        draw_text(x + 5, hy + i * 12, ln, 10, INK, weight=1.7, serif=True)
    by = y + 84
    draw_para(x + 5, by, body, 8.0, w - 10, INK, leading=10, weight=1.15)
    draw_text(x + 5, y + 103, sources, 7, GREY, weight=1.2)


def timeline_label(cx, y, t, name, align="center"):
    total = text_width(t + " " + name, 7.5)
    if align == "center":
        x0 = cx - total / 2.0
    else:
        x0 = 1012 - total
    draw_text(x0, y, t, 7.5, RED, weight=1.7)
    draw_text(x0 + text_width(t + " ", 7.5), y, name, 7.5, INK, weight=1.5)


HEROES = [
    (1, "KINSHASA", "HEALTH", "OFFICIAL", "ebola",
     "EBOLA DEATHS PASS 6,000",
     "DR Congo's health ministry confirms 6,025 deaths and 12,254 cases "
     "in the world's deadliest Ebola outbreak, across eight provinces.",
     "The toll keeps climbing while vaccines reach only a fraction of "
     "contacts.",
     "Sources: DR Congo health ministry; Reuters"),
    (2, "MADRID", "ELECTION", "OFFICIAL", "hemicycle",
     "SPAIN'S RIGHT WINS A MAJORITY",
     "The People's Party takes 132 seats with Vox on 52 — 186 with two "
     "allies, ten over a majority. Sánchez concedes defeat.",
     "Feijóo can govern with Vox, ending eight years of Socialist rule.",
     "Sources: RTVE; Reuters"),
    (3, "KYIV", "WAR", "REPORTED", "kyiv",
     "ZELENSKY OFFERS A FRONT-LINE TRUCE",
     "Kyiv is ready to stop fighting where the front line stands, the "
     "president says, as 162 Russian drones strike overnight and 141 are "
     "shot down.",
     "The clearest opening for a ceasefire in months — but Moscow has not "
     "answered.",
     "Sources: Reuters; Kyiv Independent"),
]

CARDS = [
    (4, "HORMUZ", "CLAIM", "tanker", "MINES HIT THREE TANKERS IN HORMUZ",
     "Iran says mines hit three tankers, one a supertanker with over 2m "
     "barrels.",
     "Reuters; US Central Command"),
    (5, "TAIPEI", "CONFIRMED", "ballot", "TAIWAN: KMT HOLDS 11 OF 22 COUNTIES",
     "KMT 11, DPP 10, one independent; Chiang keeps Taipei with 53.7%.",
     "Taiwan CEC; Focus Taiwan"),
    (6, "LUSAIL", "CONFIRMED", "f1", "ANTONELLI WINS IN QATAR",
     "Antonelli wins in Qatar, his 10th of 2026; Russell 2nd, Piastri 3rd, "
     "Verstappen 4th.",
     "Formula 1; Reuters"),
    (7, "BOLOGNA", "CONFIRMED", "davis", "ITALY LIFT DAVIS CUP AGAIN",
     "Italy beat Spain 2–1 in Bologna, doubles 6–2, 7–5, for a fourth "
     "straight title.",
     "ITF; Reuters"),
    (8, "BERN", "OFFICIAL", "swiss", "SWISS BACK ARMS EXPORTS IN VOTE",
     "Swiss vote to ease arms export rules by 54.3%; VAT rise rejected.",
     "Swiss Federal Chancellery"),
    (9, "KOHLU", "REPORTED", "mine", "BLAST KILLS 11 COAL MINERS",
     "Eleven miners die in a gas explosion at a coal mine in Kohlu, "
     "Balochistan.",
     "Reuters; AP"),
    (10, "W. KORDOFAN", "REPORTED", "sudan", "DRONE STRIKES KILL 14 IN SUDAN",
     "Fourteen killed in drone strikes in West Kordofan, the latest blow "
     "in Sudan's war.",
     "Reuters; Sudan Tribune"),
    (11, "CAPE CANAVERAL", "CONFIRMED", "rocket", "CYGNUS XL LIFTS OFF FOR THE ISS",
     "Falcon 9 launches Cygnus XL at 15:47 UTC with about five tonnes of "
     "supplies.",
     "NASA; SpaceX"),
    (12, "INNER MONGOLIA", "CONFIRMED", "shenzhou", "SHENZHOU-23 BRINGS HOME A FIRST",
     "Shenzhou-23 lands, bringing Pakistan's first astronaut home from "
     "Tiangong.",
     "Xinhua; CMSA"),
    (13, "TWICKENHAM", "CONFIRMED", "rugby", "FRANCE EDGE SOUTH AFRICA 40–34",
     "France beat the world champions 40–34 in a seven-try thriller at "
     "Twickenham.",
     "Reuters; FFR"),
]

ALSO = [
    (14, "Sanchez concedes as PP, Vox pass 176", "RTVE"),
    (15, "Gaza stabilisation force takes shape", "Reuters"),
    (16, "UN condemns killing of two MSF staff in Gaza", "UN"),
    (17, "Riyadh intercepts three Houthi missiles", "SPA"),
    (18, "Houthis claim a strike on Jeddah", "Reuters"),
    (19, "Pakistan sends troops for Saudi defence", "ISPR"),
    (20, "Netanyahu and Eisenkot reach no deal", "Haaretz"),
    (21, "Rial hits 3 million per dollar", "Reuters"),
    (22, "Khamenei orders intelligence overhaul", "Reuters"),
    (23, "OPEC+ freezes 2027 quotas to June 2027", "Reuters"),
    (24, "Piura floods kill 34, record 143 mm", "SENAMHI"),
    (25, "Java landslide kills 5, two still missing", "BNPB"),
    (26, "Kamchatka M6.7 shakes 260,000", "USGS"),
    (27, "Okinawa M5.0 quake, no tsunami warning", "JMA"),
    (28, "Talaud M5.4 quake strikes off North Maluku", "USGS"),
    (29, "Long March-6C launches four satellites", "Xinhua"),
    (30, "Arsenal 2–2 Man City, late pen row", "Premier League"),
    (31, "Everton 1–1 Liverpool in the derby", "Premier League"),
    (32, "Maddison double sinks ten-man Sunderland", "Premier League"),
    (33, "Newcastle edge Brighton 1–0 from the spot", "Premier League"),
    (34, "Bournemouth make it 11 wins in a row", "Premier League"),
    (35, "Fernandez wins the Valencia MotoGP finale", "MotoGP"),
    (36, "Sindarov leads Gukesh 3–2 in chess", "FIDE"),
    (37, "NZ lead India by 243 in Christchurch", "NZC"),
    (38, "England clinch the T20 series 3–1 in Sydney", "ECB"),
    (39, "Tirana protests, day two: 12 more hurt", "Reuters"),
    (40, "Thousands rally for the EU in Tbilisi", "RFE/RL"),
    (41, "Kristersson wins 36–23 backing to govern", "SVT"),
    (42, "Pope Leo opens Advent at the Vatican", "Vatican"),
    (43, "Ecuador votes for 5,749 local posts", "CNE"),
    (44, "Jharkhand pilgrim crash kills 13", "ANI"),
    (45, "UK benefit sites go down after a hack", "BBC"),
    (46, "Hunger Games tops box office, $83.5m", "Comscore"),
    (47, "Shanghai +3.73%, Brent $90.84", "Reuters"),
    (48, "Southland wetland fire draws 10 helicopters", "FENZ"),
    (49, "Kharkiv strikes injure 14", "Kyiv Independent"),
    (50, "Eight states back Palestine vote", "Reuters"),
    (51, "Kazakhstan holds a snap local vote", "Qazinform"),
]

REGIONS = [("Europe", 18), ("Middle East", 11), ("East Asia", 5),
           ("Oceania", 3), ("South Asia", 3), ("SE Asia", 2), ("Africa", 2),
           ("N America", 2), ("Latin Am", 2), ("World", 1), ("Caucasus", 1),
           ("Central Asia", 1)]

TIMELINE = [("00:30", "TAIWAN COUNT", 30), ("01:15", "KAMCHATKA M6.7", 75),
            ("03:53", "LONG MARCH-6C", 233), ("08:00", "SPAIN POLLS OPEN", 480),
            ("11:00", "SWISS POLLS CLOSE", 660),
            ("15:47", "CYGNUS LIFTS OFF", 947),
            ("19:00", "SPAIN POLLS CLOSE", 1140),
            ("21:21", "SHENZHOU-23 LANDS", 1281),
            ("23:26", "SÁNCHEZ CONCEDES", 1406)]


def draw_page():
    fill_rect(0, 0, W, H, PAPER)
    # counts strip + masthead
    draw_text(512, 13, "51 DATED STORIES · 12 REGIONS · 13 DRAWN SCENES", 9,
              NAVY, weight=1.3, align="center", spacing=0.5)
    draw_text(512, 74, "THE WORLD TODAY", 56, INK, weight=3.1, serif=True,
              align="center")
    draw_text(512, 89, "SUNDAY 29 NOVEMBER 2026 · ALL TIMES UTC", 10.5, NAVY,
              weight=1.3, align="center", spacing=0.8)
    # ticker
    R(8, 94, 1008, 14, NAVY)
    draw_text(512, 105,
              "EBOLA DEATHS PASS 6,000  ·  SPAIN'S RIGHT WINS A MAJORITY  ·  "
              "ZELENSKY OFFERS FRONT-LINE TRUCE", 10.5, GOLD, weight=1.3,
              align="center")
    # KPI strip
    kpis = [("6,025", "EBOLA DEATHS"), ("186", "OF 350 SPAIN SEATS"),
            ("162", "DRONES IN NIGHT BARRAGE"), ("54.3%", "SWISS YES VOTE"),
            ("11", "COAL MINERS KILLED"), ("2–1", "ITALY DAVIS CUP")]
    for i, (num, lab) in enumerate(kpis):
        bx = 8 + i * 168
        R(bx, 110, 166, 46, NAVY)
        draw_text(bx + 83, 140, num, 30, GOLD, weight=2.6, serif=True,
                  align="center")
        draw_text(bx + 83, 152, lab, 8.5, WHITE, weight=1.3, align="center")
    # region bar + legend
    rx = 8.0
    for name, n in REGIONS:
        segw = 1008.0 * n / 51.0
        R(rx, 158, segw, 8, REGION_COLORS[name])
        rx += segw
    leg = " · ".join("%s %d" % (nm.upper(), n) for nm, n in REGIONS)
    draw_text(512, 177, leg, 7.5, INK, weight=1.3, align="center")
    # timeline
    draw_text(8, 192, "SUNDAY IN UTC", 9, RED, weight=1.8)
    fill_rect(40, 199, 1010, 201, INK)
    for h in range(25):
        tx = 40 + h * (970.0 / 24.0)
        fill_rect(tx, 196, tx + 1, 204, INK)
    # timeline labels alternate two rows 16 px apart; each label is placed
    # by its measured width and shifted right if it would collide with
    # the previous label on its row (the old code centred every label on
    # its dot, so neighbours 45 min apart overlapped)
    placed = {212: [], 228: []}
    for i, (t, name, mins) in enumerate(TIMELINE):
        cx = 40 + mins / 1440.0 * 970.0
        C(cx, 200, 3.5, RED)
        row = 212 if i % 2 == 0 else 228
        total = text_width(t + " " + name, 7.5)
        x0 = 1012 - total if i == 8 else cx - total / 2.0
        for (sx0, sx1) in placed[row]:
            if x0 < sx1 + 6:
                x0 = sx1 + 6
        if x0 + total > 1012:
            x0 = 1012 - total
        placed[row].append((x0, x0 + total))
        draw_text(x0, row, t, 7.5, RED, weight=1.3)
        draw_text(x0 + text_width(t + " ", 7.5), row, name, 7.5, INK,
                  weight=1.3)
    # hero cards
    for i, hero in enumerate(HEROES):
        hero_card(8 + i * 336, 234, 330, 236, *hero)
    # small cards, two rows of five
    for i, card in enumerate(CARDS):
        row, col = divmod(i, 5)
        small_card(8 + col * 202, 474 + row * 106, 200, *card)
    # map + legend
    draw_text(8, 700, "WHERE IT HAPPENED", 10, RED, weight=1.8)
    draw_map(8, 704, 552, 102)
    draw_text(576, 700, "PINS 1–13 · PLACES ON THE PAGE", 8, GREY, weight=1.3)
    for i, (name, lon, lat) in enumerate(PINS, 1):
        col = 0 if i <= 7 else 1
        row = (i - 1) % 7
        lx = 576 + col * 224
        ly = 716 + row * 14
        C(lx + 5, ly - 3, 5, RED)
        draw_text(lx + 5, ly, str(i), 7, WHITE, weight=1.2, align="center")
        draw_text(lx + 16, ly, name, 9, INK, weight=1.3)
    # ALSO list, three columns
    draw_text(8, 824, "ALSO ON SUNDAY 29 NOVEMBER", 10, RED, weight=1.8)
    draw_text(1016, 824, "38 MORE DATED STORIES · EACH WITH ITS OUTLET", 8,
              GREY, weight=1.3, align="right")
    for i, (num, text, src) in enumerate(ALSO):
        col = i // 13
        row = i % 13
        ax = 8 + col * 340
        ay = 838 + row * 9.2
        draw_text(ax, ay, "%d." % num, 8.5, RED, weight=1.3)
        draw_text(ax + text_width("%d. " % num, 8.5), ay,
                  "%s (%s)" % (text, src), 8.5, INK, weight=1.15)
    # date check
    border(8, 954, 1016, 998, RED, 1.5)
    draw_text(16, 967, "DATE CHECK — WHAT WE LEFT OUT — AND WHY", 9, RED,
              weight=1.8)
    draw_text(16, 980,
              "Left out — happened on another day: LA M5.0 quake (Sat 28 Nov) "
              "· WHO measles report (Fri 27 Nov) · Real Madrid 1–2 Alavés "
              "(Sat 28 Nov) · Macy's 100th parade (Sat 28 Nov)", 8, INK,
              weight=1.25)
    draw_text(16, 992,
              "Also out: Palmeiras Libertadores final (Sat 28 Nov) · Man Utd "
              "0–4 Brentford (Sat 28 Nov) · Duterte ICC trial opens "
              "(Mon 30 Nov) · Cygnus docks (Tue 1 Dec)", 8, INK, weight=1.25)
    # footer legend
    draw_text(512, 1012,
              "OFFICIAL = official body · CONFIRMED = multiple outlets · "
              "REPORTED = single source · CLAIM = party claim", 7.5, INK,
              weight=1.25, align="center")
    n = save_png(os.path.join(output_dir(), "entry.png"))
    print("wrote %s (%d bytes), content ends at y=1017 of 1024, "
          "stories=51 (heroes 3 + cards 10 + also 38), regions=12"
          % (os.path.join(output_dir(), "entry.png"), n))
    return n


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "specimen":
        print("specimen bytes:", draw_specimen())
    else:
        draw_page()
