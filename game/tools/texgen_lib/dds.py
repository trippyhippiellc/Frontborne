"""DDS (DXT1/BC1) writer with a full mip chain: the format the client's loader hands straight to
the graphics card, so a generated texture costs no CPU decode and no mip build at load time.
"""
from __future__ import annotations

import struct

# 565 expand tables: the decoder in Shared/SF/Image.cpp expands the same way.
_R5 = [((v << 3) | (v >> 2)) for v in range(32)]
_G6 = [((v << 2) | (v >> 4)) for v in range(64)]
_B5 = _R5


def _box565(r, g, b):
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def half_image(rgb, w, h):
    """2x2 box downsample of an RGB bytearray; odd edges clamp."""
    nw = max(1, w // 2)
    nh = max(1, h // 2)
    out = bytearray(nw * nh * 3)
    if w == 1 and h == 1:
        out[:] = rgb[:3]
        return out, 1, 1
    for y in range(nh):
        y0 = min(2 * y, h - 1)
        y1 = min(2 * y + 1, h - 1)
        r0 = y0 * w
        r1 = y1 * w
        o = y * nw * 3
        for x in range(nw):
            x0 = min(2 * x, w - 1)
            x1 = min(2 * x + 1, w - 1)
            a = (r0 + x0) * 3
            b = (r0 + x1) * 3
            c = (r1 + x0) * 3
            d = (r1 + x1) * 3
            out[o] = (rgb[a] + rgb[b] + rgb[c] + rgb[d] + 2) >> 2
            out[o + 1] = (rgb[a + 1] + rgb[b + 1] + rgb[c + 1] + rgb[d + 1] + 2) >> 2
            out[o + 2] = (rgb[a + 2] + rgb[b + 2] + rgb[c + 2] + rgb[d + 2] + 2) >> 2
            o += 3
    return out, nw, nh


def encode_bc1(rgb, w, h):
    """Opaque BC1 (DXT1): per 4x4 block an RGB565 endpoint pair (always c0 > c1, so the
    4-colour mode is used and no texel is transparent) and 2-bit palette indices."""
    bw = (w + 3) // 4
    bh = (h + 3) // 4
    out = bytearray(bw * bh * 8)
    r5 = _R5
    g6 = _G6
    b5 = _B5
    o = 0
    for by in range(bh):
        ys = [min(by * 4 + k, h - 1) for k in range(4)]
        for bx in range(bw):
            xs = [min(bx * 4 + k, w - 1) for k in range(4)]
            px = [0] * 16
            rmin = gmin = bmin = 255
            rmax = gmax = bmax = 0
            k = 0
            for yy in ys:
                row = yy * w
                for xx in xs:
                    i = (row + xx) * 3
                    r = rgb[i]
                    g = rgb[i + 1]
                    b = rgb[i + 2]
                    px[k] = (r, g, b)
                    k += 1
                    if r < rmin: rmin = r
                    if r > rmax: rmax = r
                    if g < gmin: gmin = g
                    if g > gmax: gmax = g
                    if b < bmin: bmin = b
                    if b > bmax: bmax = b
            # inset the endpoints a little: the nearest-colour search then fits the block closer
            rmin2 = rmin + ((rmax - rmin) >> 4)
            rmax2 = rmax - ((rmax - rmin) >> 4)
            gmin2 = gmin + ((gmax - gmin) >> 4)
            gmax2 = gmax - ((gmax - gmin) >> 4)
            bmin2 = bmin + ((bmax - bmin) >> 4)
            bmax2 = bmax - ((bmax - bmin) >> 4)
            c0 = _box565(rmax2, gmax2, bmax2)
            c1 = _box565(rmin2, gmin2, bmin2)
            if c0 < c1:
                c0, c1 = c1, c0
            if c0 == c1:
                # flat block: all index 0
                struct.pack_into("<HHI", out, o, c0, c1, 0)
                o += 8
                continue
            r0 = r5[c0 >> 11]
            g0 = g6[(c0 >> 5) & 63]
            b0 = b5[c0 & 31]
            r1 = r5[c1 >> 11]
            g1 = g6[(c1 >> 5) & 63]
            b1 = b5[c1 & 31]
            r2 = (2 * r0 + r1) // 3
            g2 = (2 * g0 + g1) // 3
            b2 = (2 * b0 + b1) // 3
            r3 = (r0 + 2 * r1) // 3
            g3 = (g0 + 2 * g1) // 3
            b3 = (b0 + 2 * b1) // 3
            pal = ((r0, g0, b0), (r1, g1, b1), (r2, g2, b2), (r3, g3, b3))
            bits = 0
            shift = 0
            for (r, g, b) in px:
                best = 0
                bd = 1 << 30
                for pi, (pr, pg, pb) in enumerate(pal):
                    dr = r - pr
                    dg = g - pg
                    db = b - pb
                    d = dr * dr + dg * dg + db * db
                    if d < bd:
                        bd = d
                        best = pi
                bits |= best << shift
                shift += 2
            struct.pack_into("<HHI", out, o, c0, c1, bits)
            o += 8
    return out


def make_dds(rgb, w, h, mips=True):
    """RGB bytes (w*h*3) -> complete DDS file with DXT1 blocks and a full mip chain."""
    levels = [(encode_bc1(rgb, w, h), w, h)]
    if mips:
        cw, ch, cur = w, h, rgb
        while cw > 1 or ch > 1:
            cur, cw, ch = half_image(cur, cw, ch)
            levels.append((encode_bc1(cur, cw, ch), cw, ch))
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000 | (0x20000 if mips and len(levels) > 1 else 0)
    caps = 0x1000 | (0x400008 if mips and len(levels) > 1 else 0)
    hdr = bytearray(128)
    hdr[0:4] = b"DDS "
    struct.pack_into("<IIIIIII", hdr, 4, 124, flags, h, w, w * 4, 0, len(levels))
    # DDS_PIXELFORMAT at offset 76: size 32, flags FOURCC, fourCC 'DXT1'
    struct.pack_into("<II", hdr, 76, 32, 0x4)
    hdr[84:88] = b"DXT1"
    struct.pack_into("<IIIII", hdr, 108, caps, 0, 0, 0, 0)
    out = bytearray(hdr)
    for blob, _lw, _lh in levels:
        out += blob
    return bytes(out)
