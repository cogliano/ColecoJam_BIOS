#!/usr/bin/env python3
"""Convert assets/colecojam-logo.png into src/logo.inc for the title screen.

    python3 tools/gen_logo.py [logo.png] [--cols 24] [--dither] [--preview out.png]

Default style: the white outline is dropped and each 8x1 pixel run of the
letters takes the single palette colour nearest to the rainbow there - clean
colour bands, no dithering.  --dither keeps the outline and dithers instead.

The logo is cropped to its non-black area, scaled to the given width in
character columns (24 columns = 192 pixels = 75% of the screen), centred
in whole character rows, and converted for TMS9918 graphics mode II: every
8x1 pixel run may use two colours from the 15-colour palette.  For each run
the pair that best fits the pixels is chosen, and the pixels are split
between the two colours with ordered (Bayer) dithering.

Output: LOGO_COLS, LOGO_ROWS, LOGO_TILES, LOGO_MAP (tile number per cell),
LOGO_PAT and LOGO_COL (8 pattern / 8 colour bytes per unique tile).
"""
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PALETTE = {1: (0, 0, 0), 2: (33, 200, 66), 3: (94, 220, 120), 4: (84, 85, 237),
           5: (125, 118, 252), 6: (212, 82, 77), 7: (66, 235, 245), 8: (252, 85, 84),
           9: (255, 121, 120), 10: (212, 193, 84), 11: (230, 206, 128), 12: (33, 176, 59),
           13: (201, 91, 186), 14: (204, 204, 204), 15: (255, 255, 255)}
LO, HI = 0.25, 0.75
BAYER = [[0, 32, 8, 40, 2, 34, 10, 42], [48, 16, 56, 24, 50, 18, 58, 26],
         [12, 44, 4, 36, 14, 46, 6, 38], [60, 28, 52, 20, 62, 30, 54, 22],
         [3, 35, 11, 43, 1, 33, 9, 41], [51, 19, 59, 27, 49, 17, 57, 25],
         [15, 47, 7, 39, 13, 45, 5, 37], [63, 31, 55, 23, 61, 29, 53, 21]]


def d2(a, b):
    # weighted RGB distance (rough perceptual weighting)
    return 2 * (a[0] - b[0]) ** 2 + 4 * (a[1] - b[1]) ** 2 + 3 * (a[2] - b[2]) ** 2


def best_run(pixels, y):
    """pixels: 8 RGB tuples -> (bits, fg, bg) for one 8x1 run."""
    best = None
    cols = list(PALETTE)
    for i, c1 in enumerate(cols):
        p1 = PALETTE[c1]
        for c2 in cols[i:]:
            p2 = PALETTE[c2]
            seg = [p2[k] - p1[k] for k in range(3)]
            ll = sum(v * v for v in seg) or 1
            bits = 0
            err = 0
            for x, px in enumerate(pixels):
                t = sum((px[k] - p1[k]) * seg[k] for k in range(3)) / ll
                t = min(1.0, max(0.0, t))
                # snap clear colours; dither only true in-between tones
                if t < LO:
                    on = False
                elif t > HI:
                    on = True
                else:
                    u = (t - LO) / (HI - LO)
                    on = u > (BAYER[y % 8][x] + 0.5) / 64
                mix = [p1[k] + seg[k] * t for k in range(3)]
                err += d2(px, mix) + d2(mix, p2 if on else p1) // 4
                if on:
                    bits |= 0x80 >> x
            if best is None or err < best[0]:
                best = (err, bits, c2, c1)
    _, bits, fg, bg = best
    if bits == 0:
        fg = bg
    if bits == 0xFF:
        bg = fg
    if bg == 1:
        bg = 0      # transparent shows the black backdrop
    if fg == 1:
        fg = 0
    return bits, fg, bg


def solid_tiles(src_img, width):
    """Drop the white outline, then give each 8x1 run of the letters the one
    palette colour nearest to the rainbow there (no dithering)."""
    im = src_img
    w0, h0 = im.size
    px = im.load()
    mask = Image.new('L', (w0, h0), 0)
    col = Image.new('RGB', (w0, h0), (0, 0, 0))
    mp, cp = mask.load(), col.load()
    for y in range(h0):
        for x in range(w0):
            r, g, b = px[x, y]
            hi, lo = max(r, g, b), min(r, g, b)
            if hi > 60 and hi - lo > 90:          # saturated = rainbow fill
                mp[x, y] = 255
                cp[x, y] = (r, g, b)
    height = max(1, round(h0 * width / w0))
    m = mask.resize((width, height), Image.BOX).load()
    c = col.resize((width, height), Image.BOX).load()
    on, rgb = {}, {}
    for y in range(height):
        for x in range(width):
            cov = m[x, y] / 255
            on[x, y] = cov >= 0.5
            if cov > 0:
                rgb[x, y] = tuple(min(255, v / cov) for v in c[x, y])
    return on, rgb, height


HUES = [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]   # no black, grey or white


def nearest(rgb):
    return min(HUES, key=lambda k: d2(rgb, PALETTE[k]))


def main():
    args = sys.argv[1:]
    src = args[0] if args and not args[0].startswith('--') else os.path.join(ROOT, 'assets', 'colecojam-logo.png')
    cols = int(args[args.index('--cols') + 1]) if '--cols' in args else 24
    preview = args[args.index('--preview') + 1] if '--preview' in args else None

    im = Image.open(src).convert('RGB')
    w0, h0 = im.size
    px = im.load()
    if '--dither' in args:
        keep = lambda p: max(p) > 40                          # whole logo
    else:
        keep = lambda p: max(p) > 60 and max(p) - min(p) > 90  # letters only
    xs = [x for x in range(w0) for y in range(0, h0, 2) if keep(px[x, y])]
    ys = [y for y in range(h0) for x in range(0, w0, 2) if keep(px[x, y])]
    im = im.crop((min(xs), min(ys), max(xs) + 1, max(ys) + 1))
    width = cols * 8
    style = 'dither' if '--dither' in args else 'solid'
    if style == 'solid':
        on, rgb, height = solid_tiles(im, width)
    else:
        height = max(1, round(im.size[1] * width / im.size[0]))
        im = im.resize((width, height), Image.BOX)
    rows = (height + 7) // 8
    top = (rows * 8 - height) // 2
    if style == 'dither':
        canvas = Image.new('RGB', (width, rows * 8), (0, 0, 0))
        canvas.paste(im, (0, top))
        px = canvas.load()

    tiles, tmap = [], []
    for r in range(rows):
        for c in range(cols):
            pat, col = [], []
            for line in range(8):
                y = r * 8 + line
                if style == 'dither':
                    bits, fg, bg = best_run([px[c * 8 + x, y] for x in range(8)], y)
                else:
                    sy = y - top
                    lit = [x for x in range(8) if 0 <= sy < height and on[c * 8 + x, sy]]
                    bits = sum(0x80 >> x for x in lit)
                    if lit:
                        avg = [sum(rgb[c * 8 + x, sy][k] for x in lit) / len(lit) for k in range(3)]
                        fg = nearest(avg)
                    else:
                        fg = 0
                    bg = 0
                pat.append(bits)
                col.append(fg << 4 | bg)
            key = (tuple(pat), tuple(col))
            if key not in tiles:
                tiles.append(key)
            tmap.append(tiles.index(key))

    out = ['; Generated by tools/gen_logo.py from %s' % os.path.basename(src),
           '; %d x %d characters, graphics mode II, style: %s.' % (cols, rows, style),
           'LOGO_COLS\tequ %d' % cols, 'LOGO_ROWS\tequ %d' % rows, 'LOGO_TILES\tequ %d' % len(tiles),
           'LOGO_MAP:']
    for r in range(rows):
        out.append('\tdb ' + ','.join('%d' % t for t in tmap[r * cols:(r + 1) * cols]))
    out.append('LOGO_PAT:')
    for pat, _ in tiles:
        out.append('\tdb ' + ','.join('%03Xh' % v for v in pat))
    out.append('LOGO_COL:')
    for _, col in tiles:
        out.append('\tdb ' + ','.join('%03Xh' % v for v in col))
    with open(os.path.join(ROOT, 'src', 'logo.inc'), 'w') as f:
        f.write('\n'.join(out) + '\n')
    print('logo: %dx%d pixels -> %dx%d cells, %d unique tiles, %d bytes' % (
        width, height, cols, rows, len(tiles), cols * rows + len(tiles) * 16))

    if preview:
        img = Image.new('RGB', (width, rows * 8))
        q = img.load()
        for i, t in enumerate(tmap):
            pat, col = tiles[t]
            r, c = divmod(i, cols)
            for line in range(8):
                for x in range(8):
                    clr = col[line] >> 4 if pat[line] & (0x80 >> x) else col[line] & 15
                    q[c * 8 + x, r * 8 + line] = PALETTE.get(clr, (0, 0, 0))
        img.resize((width * 4, rows * 32), Image.NEAREST).save(preview)


if __name__ == '__main__':
    main()
