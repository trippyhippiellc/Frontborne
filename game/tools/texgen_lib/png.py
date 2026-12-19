"""Small PNG writer for the previews: RGB, or palette (<=256 colours, median cut) to keep the
committed preview files small.  Pure standard library (zlib)."""
from __future__ import annotations

import struct
import zlib


def _chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png(path, w, h, rgb, colours=0):
    """Write w*h*3 RGB bytes as a PNG.  colours > 0 quantises to a <=256 colour palette."""
    if colours and colours <= 256:
        pal, idx = _quantise(rgb, w * h, colours)
        ct = 3
        palb = b"".join(bytes(c) for c in pal)
        rows = b"".join(b"\x00" + bytes(idx[y * w:(y + 1) * w]) for y in range(h))
        extra = _chunk(b"PLTE", palb)
        body = rows
    else:
        ct = 2
        extra = b""
        body = b"".join(b"\x00" + bytes(rgb[(y * w) * 3:(y + 1) * w * 3]) for y in range(h))
    out = bytearray(b"\x89PNG\r\n\x1a\n")
    out += _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ct, 0, 0, 0))
    out += extra
    out += _chunk(b"IDAT", zlib.compress(body, 9))
    out += _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(bytes(out))
    return len(out)


def _quantise(rgb, n, colours):
    """Median-cut colour quantisation with a 5-bit histogram; returns (palette, index list)."""
    hist = {}
    for i in range(0, n * 3, 3):
        r = rgb[i] >> 3
        g = rgb[i + 1] >> 3
        b = rgb[i + 2] >> 3
        k = (r << 10) | (g << 5) | b
        hist[k] = hist.get(k, 0) + 1
    boxes = [list(hist.items())]
    while len(boxes) < colours:
        best = -1
        best_range = -1
        for bi, box in enumerate(boxes):
            if len(box) < 2:
                continue
            rng = 0
            for ch in range(3):
                lo = hi = None
                for k, _c in box:
                    v = (k >> (10 - 5 * ch)) & 31
                    if lo is None or v < lo: lo = v
                    if hi is None or v > hi: hi = v
                rng = max(rng, hi - lo)
            if rng > best_range:
                best_range = rng
                best = bi
        if best < 0:
            break
        box = boxes.pop(best)
        ch = 0
        brange = -1
        for c in range(3):
            lo = hi = None
            for k, _cnt in box:
                v = (k >> (10 - 5 * c)) & 31
                if lo is None or v < lo: lo = v
                if hi is None or v > hi: hi = v
            if hi - lo > brange:
                brange = hi - lo
                ch = c
        shift = 10 - 5 * ch
        box.sort(key=lambda kc: (kc[0] >> shift) & 31)
        total = sum(cnt for _k, cnt in box)
        acc = 0
        cut = 1
        for i, (_k, cnt) in enumerate(box):
            acc += cnt
            if acc * 2 >= total and i + 1 < len(box):
                cut = i + 1
                break
        boxes.append(box[:cut])
        boxes.append(box[cut:])
    pal = []
    lut = {}
    for box in boxes:
        sr = sg = sb = total = 0
        for k, cnt in box:
            r = ((k >> 10) & 31) << 3 | 4
            g = ((k >> 5) & 31) << 3 | 4
            b = (k & 31) << 3 | 4
            sr += r * cnt
            sg += g * cnt
            sb += b * cnt
            total += cnt
        if total == 0:
            continue
        ci = len(pal)
        pal.append((min(255, sr // total), min(255, sg // total), min(255, sb // total)))
        for k, _cnt in box:
            lut[k] = ci
    idx = bytearray(n)
    for i in range(n):
        k = ((rgb[i * 3] >> 3) << 10) | ((rgb[i * 3 + 1] >> 3) << 5) | (rgb[i * 3 + 2] >> 3)
        idx[i] = lut[k]
    return pal, idx


# ── Tiny 5x7 bitmap font (upper case, digits, a few signs) for contact-sheet labels ────────────
_FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "11111 00100 00100 00100 00100 00100 11111", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 11011 10001", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    "_": "00000 00000 00000 00000 00000 00000 11111", " ": "00000 00000 00000 00000 00000 00000 00000",
    "-": "00000 00000 00000 11111 00000 00000 00000", ".": "00000 00000 00000 00000 00000 00110 00110",
}


def draw_text(rgb, w, h, x, y, text, colour=(235, 235, 235)):
    for ch in text.upper():
        g = _FONT.get(ch, _FONT[" "]).split()
        for gy in range(7):
            bits = g[gy]
            for gx in range(5):
                if bits[gx] == "1":
                    px = x + gx
                    py = y + gy
                    if 0 <= px < w and 0 <= py < h:
                        i = (py * w + px) * 3
                        rgb[i], rgb[i + 1], rgb[i + 2] = colour
        x += 6


def fill_rect(rgb, w, h, x0, y0, x1, y1, colour):
    for y in range(max(0, y0), min(h, y1)):
        for x in range(max(0, x0), min(w, x1)):
            i = (y * w + x) * 3
            rgb[i], rgb[i + 1], rgb[i + 2] = colour


def downsample_to(rgb, size, out_size):
    """Box-average a size*size texture down to out_size*out_size (nearest for the remainder)."""
    out = bytearray(out_size * out_size * 3)
    scale = size / out_size
    for y in range(out_size):
        sy0 = int(y * scale)
        sy1 = max(sy0 + 1, int((y + 1) * scale))
        for x in range(out_size):
            sx0 = int(x * scale)
            sx1 = max(sx0 + 1, int((x + 1) * scale))
            r = g = b = n = 0
            for yy in range(sy0, min(sy1, size)):
                row = yy * size
                for xx in range(sx0, min(sx1, size)):
                    i = (row + xx) * 3
                    r += rgb[i]
                    g += rgb[i + 1]
                    b += rgb[i + 2]
                    n += 1
            o = (y * out_size + x) * 3
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
    return out
