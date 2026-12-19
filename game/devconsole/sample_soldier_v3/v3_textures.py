"""Sample soldier v3: procedural texture painters (1024 x 1024 for camo, vest, helmet, face,
pads and boots; 512 for skin) and the atlas layouts shared with the mesh builder.

All textures are original, generated from code, deterministic and tileable where they need to
be.  The format carries one diffuse texture per material, so folds, stitching, seams, wear,
dirt and light/shadow relief are painted straight into the colour.

Python 3.12 standard library only.
"""
from __future__ import annotations

import math

from v3_lib import Field, clamp01, clamp8, crisp, hash2i, mixc, smoothstep, vnoise

# -- Atlas layouts (u0, v0, u1, v1) ----------------------------------------------
# Shared pads atlas: gloves, hard pads, webbing, hard plastic
P_GLOVE = (0.00, 0.00, 0.50, 0.50)
P_RUBBER = (0.50, 0.00, 1.00, 0.50)
P_WEB = (0.00, 0.50, 0.72, 0.75)
P_LENS = (0.72, 0.50, 1.00, 0.75)
P_PLASTIC = (0.00, 0.75, 1.00, 1.00)

# Shared boots atlas: leather, lace panel, toe/heel cap, sole side, tread
B_LEATHER = (0.00, 0.00, 0.50, 0.50)
B_LACE = (0.00, 0.50, 0.25, 0.78)
B_TOE = (0.25, 0.50, 0.50, 0.78)
B_SOLE = (0.50, 0.50, 1.00, 0.76)
B_TREAD = (0.50, 0.76, 1.00, 1.00)

# Per-look vest atlas: body (MOLLE), pouches, admin panel, radio, side pouch, strap, pack
V_BODY = (0.00, 0.00, 1.00, 0.62)
V_POUCH = (0.00, 0.64, 0.14, 0.82)
V_ADMIN = (0.15, 0.64, 0.35, 0.82)
V_RADIO = (0.36, 0.64, 0.48, 0.82)
V_SIDE = (0.50, 0.64, 0.64, 0.82)
V_STRAP = (0.66, 0.64, 1.00, 0.72)
V_PACK = (0.66, 0.73, 1.00, 1.00)
V_MOLLE_ROWS = 10

# -- Look palettes ---------------------------------------------------------------
PALETTES = {
    "standard": {
        # multi-tone ranger green / tan / brown (modern multi-environment camo)
        "camo": ((188, 170, 130), (104, 118, 72), (104, 74, 48), (46, 54, 36), (224, 210, 174)),
        "dust": (150, 132, 98), "mud": (74, 62, 44),
        "vest": (94, 102, 72), "webbing": (74, 82, 58), "stitch": (160, 154, 120),
        "plastic": (40, 42, 46), "velcro": (70, 74, 60), "patch_text": (214, 210, 190),
        "glove": (70, 62, 50), "glove_pad": (146, 140, 118), "rubber": (50, 52, 56),
        "web_dark": (78, 80, 66), "plastic_hi": (96, 98, 102),
        "leather": (126, 98, 66), "leather_dark": (82, 62, 42), "lace": (52, 44, 34),
        "sole": (32, 32, 34), "sole_hi": (62, 62, 64),
        "skin": (190, 143, 109), "skin_sh": (142, 98, 74), "lip": (152, 96, 86),
        "hair": (58, 44, 34), "paint_a": (58, 68, 42), "paint_b": (38, 36, 30),
        "helm_tint": (0.93, 0.95, 0.92),
    },
    "recon": {
        "camo": ((190, 174, 134), (130, 134, 86), (114, 90, 58), (86, 88, 60), (218, 206, 174)),
        "dust": (166, 148, 110), "mud": (92, 78, 56),
        "vest": (154, 136, 98), "webbing": (128, 112, 80), "stitch": (206, 188, 148),
        "plastic": (44, 44, 44), "velcro": (100, 92, 72), "patch_text": (214, 210, 190),
        "glove": (104, 88, 62), "glove_pad": (166, 154, 122), "rubber": (62, 60, 54),
        "web_dark": (104, 94, 70), "plastic_hi": (102, 102, 104),
        "leather": (138, 110, 74), "leather_dark": (92, 70, 46), "lace": (60, 50, 38),
        "sole": (36, 34, 32), "sole_hi": (70, 68, 62),
        "skin": (190, 143, 109), "skin_sh": (142, 98, 74), "lip": (152, 96, 86),
        "hair": (58, 44, 34), "paint_a": (84, 86, 52), "paint_b": (46, 42, 34),
        "helm_tint": (1.0, 1.0, 1.0),
    },
    "heavy": {
        "camo": ((98, 106, 82), (68, 76, 56), (76, 66, 50), (34, 38, 32), (132, 134, 106)),
        "dust": (92, 86, 68), "mud": (52, 46, 36),
        "vest": (54, 58, 48), "webbing": (40, 44, 36), "stitch": (108, 108, 88),
        "plastic": (30, 32, 36), "velcro": (46, 48, 44), "patch_text": (206, 202, 184),
        "glove": (46, 46, 44), "glove_pad": (98, 98, 90), "rubber": (38, 40, 44),
        "web_dark": (44, 46, 40), "plastic_hi": (84, 86, 90),
        "leather": (70, 58, 44), "leather_dark": (44, 38, 32), "lace": (34, 30, 26),
        "sole": (26, 26, 28), "sole_hi": (54, 54, 56),
        "skin": (190, 143, 109), "skin_sh": (142, 98, 74), "lip": (152, 96, 86),
        "hair": (58, 44, 34), "paint_a": (40, 44, 32), "paint_b": (26, 26, 24),
        "helm_tint": (0.90, 0.92, 0.90), "visor": (32, 36, 42), "visor_glint": (120, 136, 150),
    },
    "urban": {
        "camo": ((72, 80, 96), (40, 46, 62), (30, 32, 42), (18, 20, 28), (124, 132, 148)),
        "dust": (78, 80, 88), "mud": (40, 40, 46),
        "vest": (36, 40, 50), "webbing": (26, 30, 38), "stitch": (96, 104, 120),
        "plastic": (24, 26, 30), "velcro": (54, 58, 70), "patch_text": (226, 230, 236),
        "glove": (34, 36, 42), "glove_pad": (84, 88, 98), "rubber": (28, 30, 36),
        "web_dark": (34, 38, 46), "plastic_hi": (78, 82, 92),
        "leather": (38, 38, 44), "leather_dark": (24, 24, 30), "lace": (20, 20, 24),
        "sole": (20, 20, 24), "sole_hi": (48, 48, 54),
        "skin": (190, 143, 109), "skin_sh": (142, 98, 74), "lip": (152, 96, 86),
        "hair": (58, 44, 34), "paint_a": (34, 38, 50), "paint_b": (16, 16, 20),
        "helm_tint": (0.94, 0.96, 1.0), "lens": (22, 34, 52), "lens_hi": (130, 170, 210),
    },
}

# Neutral dark gear palette for the textures every look shares (gloves, pads, webbing,
# plastic, boots), so one set fits the green, tan, dark and navy looks.
GEAR_PAL = {
    "dust": (128, 116, 96), "stitch": (140, 138, 118),
    "glove": (52, 50, 48), "glove_pad": (104, 102, 96), "rubber": (44, 46, 50),
    "web_dark": (64, 66, 58), "plastic": (32, 34, 38), "plastic_hi": (88, 90, 96),
    "leather": (88, 70, 52), "leather_dark": (54, 42, 32), "lace": (118, 102, 80),
    "sole": (28, 28, 30), "sole_hi": (60, 60, 62),
}

# 5x7 bitmap capitals for the SWAT patch on the urban look
_FONT = {
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
}


def _text_hit(text, x, y, px, py, w, h):
    """True when normalised (px, py) in [0,1]^2 falls on a letter pixel of `text`."""
    n = len(text) * 6 - 1
    if not text or x < 0 or y < 0 or x >= n or y >= 7:
        return False
    ci = int(x) // 6
    cx = int(x) % 6
    if cx >= 5:
        return False
    return _FONT.get(text[ci], _FONT["I"])[int(y)][cx] == "1"


def _put(ras, size, x, y, r, g, b):
    if 0 <= x < size and 0 <= y < size:
        o = (y * size + x) * 4
        ras[o] = clamp8(r)
        ras[o + 1] = clamp8(g)
        ras[o + 2] = clamp8(b)
        ras[o + 3] = 255


# -- Camo fabric (tileable 1024) -------------------------------------------------
def tex_camo(size, pal, seed=0, dirty=False, scuff=0.0, tint=(1.0, 1.0, 1.0)):
    """Sharp multi-tone camo with ripstop weave, wrinkles, relief shading, dust and mud."""
    f_warp = Field(lambda u, v: vnoise(u, v, 3, seed + 1, 2), 64)
    f1 = Field(lambda u, v: vnoise(u, v, 3, seed + 2, 3), 160)
    f2 = Field(lambda u, v: vnoise(u, v, 6, seed + 3, 3), 176)
    f3 = Field(lambda u, v: vnoise(u, v, 10, seed + 4, 2), 208)
    f4 = Field(lambda u, v: vnoise(u, v, 26, seed + 5, 1), 256)
    f_wr = Field(lambda u, v: vnoise(u, v, 5, seed + 6, 2), 96)
    f_d = Field(lambda u, v: vnoise(u, v, 6, seed + 8, 3), 128)
    bg, green, brown, dark, bright = [tuple(c[k] * tint[k] for k in range(3)) for c in pal["camo"]]
    dust, mud = pal["dust"], pal["mud"]
    rgba = bytearray(size * size * 4)
    inv = 1.0 / size
    rip_c = [0.0] * size
    sin_c = [0.0] * size
    for x in range(size):
        m = x % 32
        rip_c[x] = -0.10 if m < 2 else (0.05 if m < 4 else 0.0)
        sin_c[x] = math.sin(x * 1.9)
    p1, p2, p3, p4, p5, pwr, pd = f_warp.at, f1.at, f2.at, f3.at, f4.at, f_wr.at, f_d.at
    at = 0
    for py in range(size):
        v = (py + 0.5) * inv
        m = py % 32
        rip_r = -0.10 if m < 2 else (0.05 if m < 4 else 0.0)
        sin_r = math.sin(py * 1.9)
        for px in range(size):
            u = (px + 0.5) * inv
            w = p1(u, v)
            uu = u + (w - 0.5) * 0.09
            vv = v - (w - 0.5) * 0.07
            a = p2(uu, vv)
            b = p3(uu, vv)
            c = p4(uu, vv)
            e = p5(uu, vv)
            r, g, bl = bg
            k = crisp(a, 0.50, 0.03)
            if k > 0.0:
                r += (green[0] - r) * k
                g += (green[1] - g) * k
                bl += (green[2] - bl) * k
            k = crisp(b, 0.555, 0.03)
            if k > 0.0:
                r += (brown[0] - r) * k
                g += (brown[1] - g) * k
                bl += (brown[2] - bl) * k
            k = crisp(c, 0.58, 0.04)
            if k > 0.0:
                r += (dark[0] - r) * k
                g += (dark[1] - g) * k
                bl += (dark[2] - bl) * k
            k = crisp(e, 0.795, 0.012) * 0.62
            if k > 0.0:
                r += (bright[0] - r) * k
                g += (bright[1] - g) * k
                bl += (bright[2] - bl) * k
            # blob relief: darker inner rim just inside each green/dark edge
            if 0.5 < a < 0.57:
                r *= 0.90
                g *= 0.90
                bl *= 0.90
            wr = pwr(uu, vv)
            shade = 0.82 + 0.34 * wr + rip_r + rip_c[px] + 0.03 * sin_r * sin_c[px] + (0.04 if ((px + py) & 1) else -0.04)
            if dirty:
                kd = crisp(pd(u, v), 0.46, 0.30) * 0.42
                r += (dust[0] - r) * kd
                g += (dust[1] - g) * kd
                bl += (dust[2] - bl) * kd
                km = crisp(e, 0.80, 0.02) * 0.72
                if km > 0.0:
                    r += (mud[0] - r) * km
                    g += (mud[1] - g) * km
                    bl += (mud[2] - bl) * km
            if scuff > 0.0:
                ks = crisp(pd(uu + 0.37, vv + 0.19), 0.60, 0.06) * scuff
                if ks > 0.0:
                    r += (210 - r) * ks * 0.5
                    g += (206 - g) * ks * 0.5
                    bl += (194 - bl) * ks * 0.5
            rgba[at] = clamp8(r * shade)
            rgba[at + 1] = clamp8(g * shade)
            rgba[at + 2] = clamp8(bl * shade)
            rgba[at + 3] = 255
            at += 4
    return bytes(rgba)


# -- Vest atlas (1024) -----------------------------------------------------------
def tex_vest(size, pal, look="standard", seed=10):
    """Plate carrier / chest rig atlas: MOLLE body, mag pouch, admin panel, radio, side pouch,
    shoulder-strap webbing and back pack panel."""
    f_nyl = Field(lambda u, v: vnoise(u, v, 24, seed + 1, 2), 128)
    f_gr = Field(lambda u, v: vnoise(u, v, 10, seed + 2, 3), 128)
    base, web, stitch, plastic, velcro = pal["vest"], pal["webbing"], pal["stitch"], pal["plastic"], pal["velcro"]
    dust, ptxt = pal["dust"], pal["patch_text"]
    rgba = bytearray(size * size * 4)
    inv = 1.0 / size
    pn = f_nyl.at
    pg = f_gr.at
    rows = V_MOLLE_ROWS
    text_front = "POLICE" if look == "urban" else ""
    text_back = "SWAT" if look == "urban" else ""
    heavy = look == "heavy"
    for py in range(size):
        v = (py + 0.5) * inv
        for px in range(size):
            u = (px + 0.5) * inv
            grain = (hash2i(px, py, 7) - 0.5) * 10.0
            if v < V_BODY[3]:
                # -- vest body: MOLLE rows --
                lv = v / V_BODY[3]
                n = pn(u, lv)
                r, g, b = base[0] * (0.86 + 0.28 * n), base[1] * (0.86 + 0.28 * n), base[2] * (0.86 + 0.28 * n)
                # fine horizontal cordura ribs
                rib = math.sin(v * size * 0.5)
                r += rib * 5
                g += rib * 5
                b += rib * 5
                rowf = lv * rows
                ri = int(rowf)
                rf = rowf - ri
                if rf < 0.32:
                    # webbing strap with stitched edges and bartacks
                    k = 0.78
                    r += (web[0] - r) * k
                    g += (web[1] - g) * k
                    b += (web[2] - b) * k
                    if rf < 0.075 or rf > 0.245:
                        k = 0.55
                        r += (stitch[0] - r) * k
                        g += (stitch[1] - g) * k
                        b += (stitch[2] - b) * k
                    else:
                        # webbing rib pattern across the strap width
                        rr = math.sin(rf * 90.0) * 0.5 + 0.5
                        r *= 0.92 + 0.14 * rr
                        g *= 0.92 + 0.14 * rr
                        b *= 0.92 + 0.14 * rr
                    bu = (u * 24.0) % 1.0
                    if bu < 0.11:
                        k = 0.6
                        r += (stitch[0] - r) * k
                        g += (stitch[1] - g) * k
                        b += (stitch[2] - b) * k
                else:
                    # channel between rows: shadow under the strap, lighter seam at the bottom
                    if rf < 0.40:
                        r *= 0.72
                        g *= 0.72
                        b *= 0.72
                    elif rf > 0.92:
                        r *= 1.10
                        g *= 1.10
                        b *= 1.10
                # side seams at u = 0, 0.5, 1.0
                dside = min(abs(u - 0.5), u, 1.0 - u)
                if dside < 0.008:
                    r *= 0.70
                    g *= 0.70
                    b *= 0.70
                elif dside < 0.016:
                    k = 0.45
                    r += (stitch[0] - r) * k
                    g += (stitch[1] - g) * k
                    b += (stitch[2] - b) * k
                # front placket / zipper at u = 0.75
                df = abs(u - 0.75)
                if df < 0.010:
                    r *= 0.55
                    g *= 0.55
                    b *= 0.55
                    if (int(lv * 90) & 1) == 0:
                        r += 40
                        g += 40
                        b += 40
                elif df < 0.020:
                    k = 0.40
                    r += (stitch[0] - r) * k
                    g += (stitch[1] - g) * k
                    b += (stitch[2] - b) * k
                # velcro patch panel on the upper chest (front, around u = 0.75)
                pu, pv = (u - 0.75) / 0.055, (lv - 0.80) / 0.10
                if -1.0 < pu < 1.0 and -1.0 < pv < 1.0:
                    fn = pn(u * 6.0, lv * 6.0)
                    k = 0.72
                    r += (velcro[0] * (0.7 + 0.5 * fn) - r) * k
                    g += (velcro[1] * (0.7 + 0.5 * fn) - g) * k
                    b += (velcro[2] * (0.7 + 0.5 * fn) - b) * k
                    if abs(pu) > 0.88 or abs(pv) > 0.88:
                        r += (stitch[0] - r) * 0.5
                        g += (stitch[1] - g) * 0.5
                        b += (stitch[2] - b) * 0.5
                    if text_front and _text_hit(text_front, (pu + 1.0) / 2.0 * 4.9, (pv + 1.0) / 2.0 * 7.0,
                                                px, py, 0, 0):
                        r, g, b = ptxt
                # back panel: large patch + vertical PALS straps at u = 0.25
                bu2, bv2 = (u - 0.25) / 0.060, (lv - 0.72) / 0.15
                if -1.0 < bu2 < 1.0 and -1.0 < bv2 < 1.0:
                    fn = pn(u * 5.0, lv * 5.0)
                    k = 0.55
                    r += (velcro[0] * (0.7 + 0.5 * fn) - r) * k
                    g += (velcro[1] * (0.7 + 0.5 * fn) - g) * k
                    b += (velcro[2] * (0.7 + 0.5 * fn) - b) * k
                    if abs(bu2) > 0.90 or abs(bv2) > 0.90:
                        r += (stitch[0] - r) * 0.5
                        g += (stitch[1] - g) * 0.5
                        b += (stitch[2] - b) * 0.5
                    if text_back and _text_hit(text_back, (bu2 + 1.0) / 2.0 * 4.9, (bv2 + 1.0) / 2.0 * 7.0, px, py, 0, 0):
                        r, g, b = ptxt
                # soft fold shadow bands
                wr = pg(u, lv)
                sh = 0.86 + 0.26 * wr
                r *= sh
                g *= sh
                b *= sh
                r += grain
                g += grain
                b += grain
            elif V_POUCH[1] <= v <= V_POUCH[3] and V_POUCH[0] <= u <= V_POUCH[2]:
                # -- mag pouch face --
                a = (u - V_POUCH[0]) / (V_POUCH[2] - V_POUCH[0])
                bb = (v - V_POUCH[1]) / (V_POUCH[3] - V_POUCH[1])
                n = pn(u * 3.0, v * 3.0)
                r, g, b = base[0] * (0.80 + 0.3 * n), base[1] * (0.80 + 0.3 * n), base[2] * (0.80 + 0.3 * n)
                # vertical stitched channels
                for sx in (0.14, 0.5, 0.86):
                    if abs(a - sx) < 0.022 and bb > 0.42:
                        r += (stitch[0] - r) * 0.55
                        g += (stitch[1] - g) * 0.55
                        b += (stitch[2] - b) * 0.55
                if bb < 0.58:
                    # flap
                    k = 0.35
                    r += (web[0] - r) * k
                    g += (web[1] - g) * k
                    b += (web[2] - b) * k
                    if 0.50 < bb < 0.58:
                        r *= 0.62
                        g *= 0.62
                        b *= 0.62
                    if 0.44 < bb < 0.46 or 0.08 < bb < 0.10:
                        r += (stitch[0] - r) * 0.6
                        g += (stitch[1] - g) * 0.6
                        b += (stitch[2] - b) * 0.6
                    if 0.46 < bb < 0.52 and 0.40 < a < 0.60:
                        r, g, b = plastic
                else:
                    # body below flap: shadow just under the flap
                    if bb < 0.64:
                        r *= 0.70
                        g *= 0.70
                        b *= 0.70
                # centre buckle
                if abs(a - 0.5) < 0.09 and 0.50 < bb < 0.63:
                    r, g, b = plastic
                    if abs(a - 0.5) < 0.03 and 0.54 < bb < 0.60:
                        r, g, b = (18, 18, 20)
                # dust at the bottom
                kd = smoothstep(0.70, 1.0, bb) * 0.45
                r += (dust[0] - r) * kd
                g += (dust[1] - g) * kd
                b += (dust[2] - b) * kd
                r += grain
                g += grain
                b += grain
            elif V_ADMIN[1] <= v <= V_ADMIN[3] and V_ADMIN[0] <= u <= V_ADMIN[2]:
                # -- admin pouch: zip line, velcro panel, optional text patch --
                a = (u - V_ADMIN[0]) / (V_ADMIN[2] - V_ADMIN[0])
                bb = (v - V_ADMIN[1]) / (V_ADMIN[3] - V_ADMIN[1])
                n = pn(u * 3.0, v * 3.0)
                r, g, b = base[0] * (0.82 + 0.28 * n), base[1] * (0.82 + 0.28 * n), base[2] * (0.82 + 0.28 * n)
                if abs(bb - 0.20) < 0.025:
                    r, g, b = mixc(plastic, (110, 110, 112), 0.25 if (int(a * 60) & 1) else 0.6)
                if 0.10 < bb < 0.14 or 0.26 < bb < 0.30:
                    r += (stitch[0] - r) * 0.5
                    g += (stitch[1] - g) * 0.5
                    b += (stitch[2] - b) * 0.5
                if 0.36 < bb < 0.90 and 0.10 < a < 0.90:
                    fn = pn(u * 6.0, v * 6.0)
                    k = 0.78
                    r += (velcro[0] * (0.75 + 0.5 * fn) - r) * k
                    g += (velcro[1] * (0.75 + 0.5 * fn) - g) * k
                    b += (velcro[2] * (0.75 + 0.5 * fn) - b) * k
                    ab, bbb = (a - 0.10) / 0.80, (bb - 0.36) / 0.54
                    if ab < 0.05 or ab > 0.95 or bbb < 0.06 or bbb > 0.94:
                        r += (stitch[0] - r) * 0.65
                        g += (stitch[1] - g) * 0.65
                        b += (stitch[2] - b) * 0.65
                    if text_front and _text_hit(text_front, (ab - 0.08) / 0.84 * 4.9, (bbb - 0.14) / 0.72 * 7.0, px, py, 0, 0):
                        r, g, b = ptxt
                r += grain
                g += grain
                b += grain
            elif V_RADIO[1] <= v <= V_RADIO[3] and V_RADIO[0] <= u <= V_RADIO[2]:
                # -- radio body: screen, keypad, grille --
                a = (u - V_RADIO[0]) / (V_RADIO[2] - V_RADIO[0])
                bb = (v - V_RADIO[1]) / (V_RADIO[3] - V_RADIO[1])
                r, g, b = plastic[0] * 0.9, plastic[1] * 0.9, plastic[2] * 0.9
                if 0.10 < a < 0.90 and 0.08 < bb < 0.30:
                    r, g, b = (96, 132, 110)
                    if 0.12 < a < 0.88 and 0.12 < bb < 0.16:
                        r, g, b = (40, 62, 52)
                if 0.10 < bb < 0.72 and 0.10 < a < 0.90:
                    ga = (a - 0.10) / 0.80
                    gb = (bb - 0.36) / 0.36
                    if 0 <= ga < 1 and 0 <= gb < 1:
                        cx = int(ga * 3)
                        cy = int(gb * 4)
                        fx = ga * 3 - cx
                        fy = gb * 4 - cy
                        if 0.18 < fx < 0.82 and 0.16 < fy < 0.84:
                            hi = 0.5 + 0.5 * math.sin(fx * 6.0) * math.sin(fy * 6.0)
                            r, g, b = mixc(plastic, pal["plastic_hi"], 0.35 + 0.35 * hi)
                if 0.80 < bb < 0.94 and 0.14 < a < 0.86 and (int(a * 40) & 1):
                    r, g, b = (16, 16, 18)
                r += grain * 0.6
                g += grain * 0.6
                b += grain * 0.6
            elif V_SIDE[1] <= v <= V_SIDE[3] and V_SIDE[0] <= u <= V_SIDE[2]:
                # -- side utility pouch --
                a = (u - V_SIDE[0]) / (V_SIDE[2] - V_SIDE[0])
                bb = (v - V_SIDE[1]) / (V_SIDE[3] - V_SIDE[1])
                n = pn(u * 3.0, v * 3.0)
                r, g, b = base[0] * (0.78 + 0.28 * n), base[1] * (0.78 + 0.28 * n), base[2] * (0.78 + 0.28 * n)
                if bb < 0.42:
                    k = 0.35
                    r += (web[0] - r) * k
                    g += (web[1] - g) * k
                    b += (web[2] - b) * k
                    if bb > 0.35:
                        r *= 0.64
                        g *= 0.64
                        b *= 0.64
                    if 0.29 < bb < 0.32:
                        r += (stitch[0] - r) * 0.6
                        g += (stitch[1] - g) * 0.6
                        b += (stitch[2] - b) * 0.6
                elif bb < 0.48:
                    r *= 0.72
                    g *= 0.72
                    b *= 0.72
                if abs(a - 0.5) < 0.10 and 0.36 < bb < 0.50:
                    r, g, b = plastic
                for sx in (0.16, 0.84):
                    if abs(a - sx) < 0.03 and bb > 0.5:
                        r += (stitch[0] - r) * 0.5
                        g += (stitch[1] - g) * 0.5
                        b += (stitch[2] - b) * 0.5
                r += grain
                g += grain
                b += grain
            elif V_STRAP[1] <= v <= V_STRAP[3] and V_STRAP[0] <= u <= V_STRAP[2]:
                # -- shoulder-strap webbing (a along the strap, b across) --
                a = (u - V_STRAP[0]) / (V_STRAP[2] - V_STRAP[0])
                bb = (v - V_STRAP[1]) / (V_STRAP[3] - V_STRAP[1])
                n = pn(u * 6.0, v * 6.0)
                r, g, b = web[0] * (0.86 + 0.26 * n), web[1] * (0.86 + 0.26 * n), web[2] * (0.86 + 0.26 * n)
                if bb < 0.14 or bb > 0.86:
                    r += (stitch[0] - r) * 0.6
                    g += (stitch[1] - g) * 0.6
                    b += (stitch[2] - b) * 0.6
                rr = math.sin(a * 190.0) * 0.5 + 0.5
                r *= 0.88 + 0.2 * rr
                g *= 0.88 + 0.2 * rr
                b *= 0.88 + 0.2 * rr
                if 0.46 < bb < 0.54 and abs((a * 4.0) % 1.0 - 0.5) < 0.12:
                    r, g, b = plastic
                r += grain * 0.6
                g += grain * 0.6
                b += grain * 0.6
            elif V_PACK[1] <= v <= V_PACK[3] and V_PACK[0] <= u <= V_PACK[2]:
                # -- back pack / plate bag fabric with webbing rows and straps --
                a = (u - V_PACK[0]) / (V_PACK[2] - V_PACK[0])
                bb = (v - V_PACK[1]) / (V_PACK[3] - V_PACK[1])
                n = pn(u * 3.0, v * 3.0)
                r, g, b = base[0] * (0.82 + 0.3 * n), base[1] * (0.82 + 0.3 * n), base[2] * (0.82 + 0.3 * n)
                rowf = bb * 5.0
                rf = rowf - int(rowf)
                if rf < 0.24:
                    k = 0.75
                    r += (web[0] - r) * k
                    g += (web[1] - g) * k
                    b += (web[2] - b) * k
                    if rf < 0.05 or rf > 0.19:
                        r += (stitch[0] - r) * 0.55
                        g += (stitch[1] - g) * 0.55
                        b += (stitch[2] - b) * 0.55
                elif rf < 0.30:
                    r *= 0.74
                    g *= 0.74
                    b *= 0.74
                for sx in (0.16, 0.84):
                    if abs(a - sx) < 0.05:
                        k = 0.6
                        r += (web[0] * 0.7 - r) * k
                        g += (web[1] * 0.7 - g) * k
                        b += (web[2] * 0.7 - b) * k
                        if abs(a - sx) < 0.018:
                            r += (plastic[0] - r) * 0.8
                            g += (plastic[1] - g) * 0.8
                            b += (plastic[2] - b) * 0.8
                if a < 0.04 or a > 0.96:
                    r *= 0.72
                    g *= 0.72
                    b *= 0.72
                wr = pg(u * 2.0, v * 2.0)
                sh = 0.86 + 0.26 * wr
                r *= sh
                g *= sh
                b *= sh
                r += grain
                g += grain
                b += grain
            else:
                # filler: plain nylon
                r, g, b = base[0] * 0.7 + grain, base[1] * 0.7 + grain, base[2] * 0.7 + grain
            o = (py * size + px) * 4
            rgba[o] = clamp8(r)
            rgba[o + 1] = clamp8(g)
            rgba[o + 2] = clamp8(b)
            rgba[o + 3] = 255
    return bytes(rgba)
