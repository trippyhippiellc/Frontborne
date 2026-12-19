#!/usr/bin/env python3
"""Original M4A1 material painter and DDS packer (Frontborne benchmark).

The Frontborne model shader (Client/Source/Shaders/world.hlsl, `ps_model`) samples one
diffuse texture at t0 and uses the vertex normal. It has no normal-map, roughness or
metallic sampler. The runtime deliverable is therefore one painted diffuse atlas stored
as an opaque BC1/DXT1 DDS with a full mip chain (the format `Shared/SF/Image.cpp` hands
straight to D3D11). The PBR ideas (anodized aluminium, parkerized steel, polymer, rubber)
are painted into that albedo.

This file holds:
  * deterministic periodic 2D / free 3D value noise,
  * the material painter (band layout for UV projection, or 3D-space swatches),
  * original stencil markings drawn with the pinned OFL fonts (auto-fetched),
  * the band atlas entry point; BC1/DDS packing lives in m4dds.py.

Dev-time dependencies: numpy and Pillow (game/tools/m4a1_materials/requirements.txt).
Runtime dependency: none.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path

import numpy as np

from m4dds import dds_memory_bytes, encode_dds_bc1, save_png

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / "fonts"

# One 2048 x 2048 opaque BC1 atlas. Bands run top to bottom; each band is horizontally
# and vertically tileable. `tile_mm` is the real length mapped across the full 2048 px
# width by a UV projection, so a 2048 px band is the reference texel density.
TEX = 2048
BANDS = {
    # name          y0    y1    tile_mm  purpose
    "anodized":   (0,    384,  240.0),  # upper/lower receiver, buffer tube, castle nut, rail, sights base
    "parkerized": (384,  768,  220.0),  # barrel, gas block, flash hider, bolt, trigger, pins
    "polymer":    (768,  1152, 200.0),  # stock, grip, handguard panels, rail covers
    "magazine":   (1152, 1408, 150.0),  # aluminium magazine body
    "rubber":     (1408, 1536, 90.0),   # butt pad and rubber grip inserts
    "bare_steel": (1536, 1792, 130.0),  # charging handle, bolt carrier, sling hardware, small bright parts
    "markings":   (1792, 2048, 0.0),    # rollmarks, selector text, magazine and barrel stamps
}

# Marking boxes inside the "markings" band, in atlas pixels (x0, y0, x1, y1).
MARKINGS = {
    "rollmark":     (36, 1812, 640, 1896),    # main receiver side rollmark
    "property":     (664, 1812, 1330, 1880),  # property / model line
    "selector":     (1360, 1808, 1988, 1900), # SAFE / SEMI / AUTO
    "magazine":     (36, 1920, 290, 2012),    # 5.56 / 30 RD stamp for magazine
    "caliber":      (330, 1920, 610, 1982),   # barrel stamp
    "maker":        (650, 1920, 1040, 1982),  # maker badge line
    "serial":       (1080, 1920, 1420, 1964), # serial plate
    "selector_red": (1440, 1920, 1750, 1998), # red FIRE / AUTO reminder
}

# Name -> palette used by both previews and the band painter.
MATERIALS = {
    "anodized":   {"base": (44, 47, 52),  "wear": (156, 161, 168), "rough": 0.42, "metal": 1.0, "kind": "aluminium"},
    "parkerized": {"base": (56, 57, 57),  "wear": (132, 135, 136), "rough": 0.72, "metal": 0.85, "kind": "steel"},
    "polymer":    {"base": (37, 38, 40),  "wear": (86, 86, 82),   "rough": 0.86, "metal": 0.0, "kind": "polymer"},
    "magazine":   {"base": (72, 75, 79),  "wear": (150, 153, 157), "rough": 0.50, "metal": 1.0, "kind": "aluminium"},
    "rubber":     {"base": (23, 23, 24),  "wear": (54, 54, 52),   "rough": 0.95, "metal": 0.0, "kind": "rubber"},
    "bare_steel": {"base": (120, 124, 129), "wear": (196, 199, 203), "rough": 0.34, "metal": 1.0, "kind": "steel"},
}

# Map common part/material names another chat's model may carry to a painted material.
NAME_HINTS = (
    ("bare_steel", ("bare", "bolt_carrier", "boltcarrier", "charging", "sling", "spring", "pin", "screw", "shiny")),
    ("rubber", ("rubber", "buttpad", "butt_pad", "recoil", "cheekpad")),
    ("magazine", ("mag", "clip")),
    ("polymer", ("polymer", "furniture", "grip", "stock", "handguard", "railcover", "rail_cover", "butt", "plastic", "nylon", "cheek")),
    ("parkerized", ("parker", "phosphate", "barrel", "gas_block", "gasblock", "front_sight", "frontsight", "flash", "muzzle", "suppressor",
                    "trigger", "hammer", "selector", "safety", "dust_cover", "dustcover", "ejection", "forward_assist", "steel")),
    ("anodized", ("anodized", "anodised", "aluminium", "aluminum", "receiver", "upper", "lower", "body", "rail", "picatinny", "tube", "buffer",
                  "castle", "delta", "handguard_core", "sight")),
)


def classify_material(name: str, index: int = 0) -> str:
    """Pick a painted material from a part or material name."""
    low = (name or "").lower().replace("-", "_").replace(" ", "_")
    for mat, keys in NAME_HINTS:
        if any(k == low or k in low for k in keys):
            return mat
    # Unknown names: cycle receiver-like and steel-like materials rather than failing.
    return ("anodized", "polymer", "parkerized", "magazine")[index % 4]


# ── noise (all deterministic, no external state) ────────────────────────────────
def _hash2(ix, iy, seed):
    a = (ix.astype(np.int64) & 0xFFFFFFFF).astype(np.uint64)
    b = (iy.astype(np.int64) & 0xFFFFFFFF).astype(np.uint64)
    n = (a * np.uint64(374761393) + b * np.uint64(668265263) + np.uint64(seed & 0xFFFFFFFF) * np.uint64(1442695041)) & np.uint64(0xFFFFFFFF)
    n = ((n ^ (n >> np.uint64(13))) * np.uint64(1274126177)) & np.uint64(0xFFFFFFFF)
    return ((n ^ (n >> np.uint64(16))) & np.uint64(0xFFFF)).astype(np.float32) * (1.0 / 65535.0)


def value_noise2(x, y, per_x, per_y, seed):
    """Periodic value noise on [0, per_x) x [0, per_y); returns [0, 1]."""
    x = np.asarray(x, dtype=np.float32)
    y = np.asarray(y, dtype=np.float32)
    ix = np.floor(x).astype(np.int64)
    iy = np.floor(y).astype(np.int64)
    fx = x - ix.astype(np.float32)
    fy = y - iy.astype(np.float32)
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    x0 = np.mod(ix, per_x)
    y0 = np.mod(iy, per_y)
    x1 = np.mod(x0 + 1, per_x)
    y1 = np.mod(y0 + 1, per_y)
    v00 = _hash2(x0, y0, seed)
    v10 = _hash2(x1, y0, seed)
    v01 = _hash2(x0, y1, seed)
    v11 = _hash2(x1, y1, seed)
    top = v00 + (v10 - v00) * fx
    bot = v01 + (v11 - v01) * fx
    return top + (bot - top) * fy


def fbm2(u, v, fx, fy, seed, octaves=4, gain=0.5):
    """Tileable fbm with base lattice fx x fy."""
    total = np.zeros(np.broadcast(u, v).shape, dtype=np.float32)
    amp = 1.0
    norm = 0.0
    cfx, cfy = fx, fy
    for k in range(octaves):
        total += amp * value_noise2(u * cfx, v * cfy, cfx, cfy, seed + k * 97)
        norm += amp
        amp *= gain
        cfx *= 2
        cfy *= 2
    return total / norm


def _hash3(ix, iy, iz, seed):
    a = (ix.astype(np.int64) & 0xFFFFFFFF).astype(np.uint64)
    b = (iy.astype(np.int64) & 0xFFFFFFFF).astype(np.uint64)
    c = (iz.astype(np.int64) & 0xFFFFFFFF).astype(np.uint64)
    n = (a * np.uint64(374761393) + b * np.uint64(668265263) + c * np.uint64(2147483647)
         + np.uint64(seed & 0xFFFFFFFF) * np.uint64(1442695041)) & np.uint64(0xFFFFFFFF)
    n = ((n ^ (n >> np.uint64(13))) * np.uint64(1274126177)) & np.uint64(0xFFFFFFFF)
    return ((n ^ (n >> np.uint64(16))) & np.uint64(0xFFFF)).astype(np.float32) * (1.0 / 65535.0)


def value_noise3(x, y, z, seed):
    """Non-periodic 3D value noise; x, y, z are lattice coordinates."""
    x = np.asarray(x, dtype=np.float32)
    y = np.asarray(y, dtype=np.float32)
    z = np.asarray(z, dtype=np.float32)
    ix = np.floor(x).astype(np.int64)
    iy = np.floor(y).astype(np.int64)
    iz = np.floor(z).astype(np.int64)
    fx = x - ix.astype(np.float32)
    fy = y - iy.astype(np.float32)
    fz = z - iz.astype(np.float32)
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    fz = fz * fz * (3.0 - 2.0 * fz)
    out = np.zeros(np.broadcast(x, y, z).shape, dtype=np.float32)
    for dz in (0, 1):
        wz = fz if dz else 1.0 - fz
        for dy in (0, 1):
            wy = fy if dy else 1.0 - fy
            for dx in (0, 1):
                wx = fx if dx else 1.0 - fx
                out += wx * wy * wz * _hash3(ix + dx, iy + dy, iz + dz, seed)
    return out


def fbm3(x, y, z, seed, octaves=4, gain=0.5, lacunarity=2.0):
    total = np.zeros(np.broadcast(x, y, z).shape, dtype=np.float32)
    amp = 1.0
    norm = 0.0
    f = 1.0
    for k in range(octaves):
        total += amp * value_noise3(x * f, y * f, z * f, seed + k * 131)
        norm += amp
        amp *= gain
        f *= lacunarity
    return total / norm


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def mix(a, b, t):
    t = np.asarray(t, dtype=np.float32)
    if t.ndim == a.ndim - 1:
        t = t[..., None]
    return a + (b - a) * t


def _rgb(c):
    return np.asarray(c, dtype=np.float32)


# ── periodic band painter ───────────────────────────────────────────────────────
def _band_anodized(h, w, seed, base_override=None):
    u, v = np.meshgrid(np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32),
                       np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32))
    base = _rgb(base_override if base_override is not None else MATERIALS["anodized"]["base"])
    n1 = fbm2(u, v, 4, 4, seed, 4)
    n2 = fbm2(u, v, 14, 14, seed + 11, 3)
    fine = value_noise2(u * 148, v * 148, 148, 148, seed + 23)
    streak = value_noise2(u * 9, v * 310, 9, 310, seed + 37)
    streak2 = value_noise2(u * 5, v * 140, 5, 140, seed + 53)
    patina = smoothstep(0.52, 0.80, fbm2(u, v, 3, 3, seed + 61, 3))
    lv = 1.0 + 0.16 * (n1 - 0.5) + 0.09 * (n2 - 0.5) + 0.07 * (fine - 0.5) + 0.07 * (streak - 0.5)
    col = base[None, None, :] * lv[..., None]
    col = mix(col, _rgb((67, 71, 78)), 0.16 * patina)
    # fine directional scuffs and a few deeper scratches
    sc = np.clip(streak - 0.80, 0.0, 1.0) * 2.2
    sc += np.clip(streak2 - 0.86, 0.0, 1.0) * 2.8
    col = mix(col, _rgb(MATERIALS["anodized"]["wear"]), np.clip(sc * 0.55, 0.0, 0.62))
    # tiny edge chips (sparse, hard edged)
    chip = smoothstep(0.935, 0.985, value_noise2(u * 96, v * 96, 96, 96, seed + 71))
    chip *= 0.45 + 0.55 * value_noise2(u * 19, v * 19, 19, 19, seed + 79)
    col = mix(col, _rgb((164, 168, 173)), 0.58 * chip)
    # light cool oil/grime unevenness
    dirt = smoothstep(0.60, 0.92, fbm2(u, v, 7, 7, seed + 83, 3))
    col = mix(col, _rgb((28, 30, 33)), 0.20 * dirt)
    return np.clip(col, 0, 255)


def _band_parkerized(h, w, seed):
    u, v = np.meshgrid(np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32),
                       np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32))
    base = _rgb(MATERIALS["parkerized"]["base"])
    n1 = fbm2(u, v, 5, 5, seed, 4)
    n2 = fbm2(u, v, 18, 18, seed + 17, 3)
    # phosphate coating: fine crystalline stipple plus slightly coarser grain
    stipple = value_noise2(u * 240, v * 240, 240, 240, seed + 29)
    grain = value_noise2(u * 470, v * 470, 470, 470, seed + 41)
    streak = value_noise2(u * 260, v * 12, 260, 12, seed + 59)
    lv = 1.0 + 0.20 * (n1 - 0.5) + 0.13 * (n2 - 0.5) + 0.18 * (stipple - 0.5) + 0.11 * (grain - 0.5)
    col = base[None, None, :] * lv[..., None]
    # oil-soaked darker patches with a faint olive/brown phosphate cast
    oil = smoothstep(0.50, 0.84, fbm2(u, v, 6, 6, seed + 67, 4))
    col = mix(col, _rgb((43, 43, 41)), 0.34 * oil)
    col = mix(col, _rgb((66, 64, 58)), 0.20 * (1.0 - oil))
    # rubbed/burnished patches and scratches show lighter steel
    rubbed = smoothstep(0.58, 0.86, fbm2(u, v, 9, 9, seed + 73, 3))
    polish = value_noise2(u * 16, v * 190, 16, 190, seed + 79)
    wear_mask = np.clip(0.42 * rubbed + 0.55 * np.clip(polish - 0.74, 0.0, 1.0) * 2.2, 0.0, 0.72)
    col = mix(col, _rgb((126, 128, 126)), wear_mask * 0.62)
    chipped = smoothstep(0.95, 0.99, value_noise2(u * 120, v * 120, 120, 120, seed + 83))
    col = mix(col, _rgb((150, 151, 149)), 0.55 * chipped)
    return np.clip(col, 0, 255)


def _band_polymer(h, w, seed):
    u, v = np.meshgrid(np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32),
                       np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32))
    base = _rgb(MATERIALS["polymer"]["base"])
    n1 = fbm2(u, v, 5, 5, seed, 4)
    n2 = fbm2(u, v, 16, 16, seed + 13, 3)
    pebble = value_noise2(u * 260, v * 260, 260, 260, seed + 31)
    pebble2 = value_noise2(u * 130, v * 130, 130, 130, seed + 37)
    lv = 1.0 + 0.16 * (n1 - 0.5) + 0.09 * (n2 - 0.5) + 0.32 * (pebble - 0.5) + 0.18 * (pebble2 - 0.5)
    col = base[None, None, :] * lv[..., None]
    # moulded polymer has a faint warm cast in the thinner areas
    col = mix(col, _rgb((43, 42, 39)), 0.18 * smoothstep(0.48, 0.86, fbm2(u, v, 4, 4, seed + 43, 3)))
    # dry scuffs / chalky rub marks, kept sparse so the gun does not look dusty
    rub = smoothstep(0.62, 0.88, fbm2(u, v, 10, 3, seed + 53, 3))
    scuff = value_noise2(u * 7, v * 190, 7, 190, seed + 59)
    wear = np.clip(0.34 * rub + 0.62 * np.clip(scuff - 0.78, 0.0, 1.0) * 2.5, 0.0, 0.62)
    col = mix(col, _rgb(MATERIALS["polymer"]["wear"]), wear)
    dust = smoothstep(0.68, 0.96, fbm2(u, v, 8, 8, seed + 67, 3))
    col = mix(col, _rgb((62, 60, 55)), 0.13 * dust)
    return np.clip(col, 0, 255)


def _band_magazine(h, w, seed):
    u, v = np.meshgrid(np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32),
                       np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32))
    base = _rgb(MATERIALS["magazine"]["base"])
    n1 = fbm2(u, v, 4, 4, seed, 4)
    n2 = fbm2(u, v, 16, 16, seed + 13, 3)
    brush = value_noise2(u * 28, v * 360, 28, 360, seed + 29)
    brush2 = value_noise2(u * 10, v * 170, 10, 170, seed + 31)
    lv = 1.0 + 0.18 * (n1 - 0.5) + 0.10 * (n2 - 0.5) + 0.14 * (brush - 0.5) + 0.10 * (brush2 - 0.5)
    col = base[None, None, :] * lv[..., None]
    # rubbed bright aluminium and scuffed corners
    scuff = smoothstep(0.60, 0.88, fbm2(u, v, 9, 6, seed + 41, 3))
    scratch = np.clip(value_noise2(u * 14, v * 290, 14, 290, seed + 47) - 0.77, 0.0, 1.0) * 2.8
    wear = np.clip(0.24 * scuff + 0.68 * scratch, 0.0, 0.76)
    col = mix(col, _rgb(MATERIALS["magazine"]["wear"]), wear)
    grime = smoothstep(0.62, 0.94, fbm2(u, v, 7, 7, seed + 53, 3))
    col = mix(col, _rgb((38, 40, 42)), 0.26 * grime)
    return np.clip(col, 0, 255)


def _band_rubber(h, w, seed):
    u, v = np.meshgrid(np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32),
                       np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32))
    base = _rgb(MATERIALS["rubber"]["base"])
    n1 = fbm2(u, v, 6, 6, seed, 3)
    grit = 0.5 * value_noise2(u * 230, v * 230, 230, 230, seed + 17) + 0.5 * value_noise2(u * 460, v * 460, 460, 460, seed + 19)
    lv = 1.0 + 0.18 * (n1 - 0.5) + 0.36 * (grit - 0.5)
    col = base[None, None, :] * lv[..., None]
    dust = smoothstep(0.60, 0.93, fbm2(u, v, 8, 8, seed + 31, 3))
    col = mix(col, _rgb((58, 57, 54)), 0.22 * dust)
    return np.clip(col, 0, 255)


def _band_bare_steel(h, w, seed):
    u, v = np.meshgrid(np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32),
                       np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32))
    base = _rgb(MATERIALS["bare_steel"]["base"])
    n1 = fbm2(u, v, 5, 5, seed, 4)
    brush = value_noise2(u * 30, v * 380, 30, 380, seed + 11)
    brush2 = value_noise2(u * 12, v * 190, 12, 190, seed + 17)
    lv = 1.0 + 0.12 * (n1 - 0.5) + 0.22 * (brush - 0.5) + 0.15 * (brush2 - 0.5)
    col = base[None, None, :] * lv[..., None]
    # oil and grime caught in scratches
    grime = smoothstep(0.58, 0.90, fbm2(u, v, 8, 8, seed + 29, 3))
    col = mix(col, _rgb((54, 55, 56)), 0.34 * grime)
    bright = np.clip(value_noise2(u * 18, v * 300, 18, 300, seed + 37) - 0.68, 0.0, 1.0) * 2.4
    col = mix(col, _rgb((206, 209, 213)), np.clip(bright * 0.70, 0.0, 0.85))
    return np.clip(col, 0, 255)


# The two OFL fonts are fetched on first use instead of stored as binaries in the repo.
# Both URLs are the upstream Google Fonts files; the SHA-256 check pins the exact version
# the atlas was painted with. Licences: fonts/OFL-Oswald.txt, fonts/OFL-ShareTechMono.txt.
FONT_SOURCES = {
    "Oswald.ttf": (
        "https://raw.githubusercontent.com/google/fonts/main/ofl/oswald/Oswald%5Bwght%5D.ttf",
        "5b38c246e255a12f5712d640d56bcced0472466fc68983d2d0410ec0457c2817",
    ),
    "ShareTechMono-Regular.ttf": (
        "https://raw.githubusercontent.com/google/fonts/main/ofl/sharetechmono/ShareTechMono-Regular.ttf",
        "9ceab1f87414829af259c0f537573ae03ef7dd3147c0b27a36a1a0beb6732677",
    ),
}


def ensure_font(name: str) -> Path:
    """Return the path to an OFL font, downloading the pinned file if it is absent."""
    import hashlib
    import urllib.request

    if name not in FONT_SOURCES:
        raise KeyError(f"no pinned source for font {name!r}")
    url, want = FONT_SOURCES[name]
    path = FONT_DIR / name
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == want:
        return path
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            blob = r.read()
    except Exception as exc:
        raise RuntimeError(
            f"missing font {path}; download {url} (sha256 {want}) or rerun with network access"
        ) from exc
    got = hashlib.sha256(blob).hexdigest()
    if got != want:
        raise RuntimeError(f"font {name} sha256 mismatch: got {got}, want {want}")
    path.write_bytes(blob)
    return path


def _font(name, size):
    from PIL import ImageFont  # only needed for stencil markings, not for the model bake
    return ImageFont.truetype(str(ensure_font(name)), size)


def _draw_tracked(draw, xy, text, font, fill, tracking=0):
    """Draw text with extra letter spacing; returns the end x."""
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        try:
            adv = font.getlength(ch)
        except Exception:
            adv = font.getsize(ch)[0]
        x += adv + tracking
    return x


def paint_marking_band(h, w, seed):
    """Dark anodized plate with original M4A1 stencils. Returns uint8 (h, w, 3)."""
    from PIL import Image, ImageDraw  # marking-band stencils are a dev-tool feature only
    anod = _band_anodized(h, w, seed + 5, base_override=(39, 42, 46))
    # Slightly calmer background under the markings so the stencils stay readable in 1P.
    calm = _band_anodized(h, w, seed + 5, base_override=(39, 42, 46))
    img = Image.fromarray(np.clip(anod * 0.88 + calm * 0.12, 0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    white = (214, 212, 198)
    dim = (176, 176, 168)
    warm = (196, 186, 160)
    red = (186, 44, 34)

    band_y0 = BANDS["markings"][0]
    def rel(box):
        x0, y0, x1, y1 = box
        return x0, y0 - band_y0, x1, y1 - band_y0

    # main receiver rollmark
    x0, y0, x1, y1 = rel(MARKINGS["rollmark"])
    f_big = _font("Oswald.ttf", 50)
    f_mid = _font("Oswald.ttf", 24)
    f_small = _font("ShareTechMono-Regular.ttf", 20)
    d.text((x0 + 6, y0 + 2), "M4A1", font=f_big, fill=white)
    d.text((x0 + 142, y0 + 4), "CAL. 5.56 MM", font=f_mid, fill=white)
    d.text((x0 + 144, y0 + 31), "CARBINE", font=f_small, fill=dim)
    _draw_tracked(d, (x0 + 8, y0 + 58), "FRONTBORNE ARMORY  FB-M4A1-0042", f_small, warm, tracking=1)
    d.line((x0 + 6, y0 + 53, x1 - 8, y0 + 53), fill=(92, 96, 101), width=1)

    # property line
    x0, y0, x1, y1 = rel(MARKINGS["property"])
    f_prop = _font("Oswald.ttf", 22)
    f_mono = _font("ShareTechMono-Regular.ttf", 19)
    _draw_tracked(d, (x0 + 6, y0 + 4), "PROPERTY OF FRONTBORNE ARMORY", f_prop, white, tracking=1)
    _draw_tracked(d, (x0 + 6, y0 + 28), "MOD. M4A1  /  5.56 NATO  /  SER. FB-0042", f_mono, dim, tracking=0)
    d.line((x0 + 6, y0 + 54, x1 - 8, y0 + 54), fill=(92, 96, 101), width=1)

    # selector positions
    x0, y0, x1, y1 = rel(MARKINGS["selector"])
    f_sel = _font("Oswald.ttf", 25)
    f_sel_s = _font("ShareTechMono-Regular.ttf", 16)
    d.text((x0 + 2, y0 + 8), "SAFE", font=f_sel, fill=white)
    d.text((x0 + 204, y0 + 8), "SEMI", font=f_sel, fill=white)
    d.text((x0 + 420, y0 + 8), "AUTO", font=f_sel, fill=white)
    d.ellipse((x0 + 92, y0 + 18, x0 + 104, y0 + 30), fill=white)
    d.ellipse((x0 + 318, y0 + 18, x0 + 330, y0 + 30), fill=white)
    d.ellipse((x0 + 528, y0 + 18, x0 + 540, y0 + 30), fill=red)
    d.text((x0 + 2, y0 + 44), "S  /  1  /  F", font=f_sel_s, fill=dim)
    d.line((x0 + 2, y0 + 40, x1 - 10, y0 + 40), fill=(92, 96, 101), width=1)

    # magazine stamp
    x0, y0, x1, y1 = rel(MARKINGS["magazine"])
    d.text((x0 + 8, y0), "5.56", font=_font("Oswald.ttf", 44), fill=white)
    d.text((x0 + 10, y0 + 60), "30 RD  FB-42", font=_font("ShareTechMono-Regular.ttf", 19), fill=dim)
    # small ribbed magazine indicator bars
    for i in range(4):
        d.rectangle((x1 - 24, y0 + 12 + i * 16, x1 - 10, y0 + 20 + i * 16), fill=(142, 145, 150))

    # barrel stamp
    x0, y0, x1, y1 = rel(MARKINGS["caliber"])
    d.text((x0 + 6, y0 + 4), "5.56 NATO", font=_font("Oswald.ttf", 36), fill=white)
    d.text((x0 + 8, y0 + 40), "1:7 TWIST  MP", font=_font("ShareTechMono-Regular.ttf", 17), fill=dim)

    # maker badge
    x0, y0, x1, y1 = rel(MARKINGS["maker"])
    f_badge = _font("Oswald.ttf", 30)
    _draw_tracked(d, (x0 + 8, y0 + 2), "FRONTBORNE", f_badge, warm, tracking=2)
    d.rectangle((x0 + 6, y0 + 38, x0 + 250, y0 + 40), fill=warm)
    d.text((x0 + 8, y0 + 45), "ARMORY  /  FIELD SERIES", font=_font("ShareTechMono-Regular.ttf", 17), fill=dim)

    # serial plate
    x0, y0, x1, y1 = rel(MARKINGS["serial"])
    d.rectangle((x0 + 4, y0 + 4, x1 - 6, y1 - 6), outline=(94, 98, 103), width=2)
    d.text((x0 + 14, y0 + 10), "SER. FB-M4A1-0042", font=_font("ShareTechMono-Regular.ttf", 22), fill=white)

    # red fire reminder
    x0, y0, x1, y1 = rel(MARKINGS["selector_red"])
    d.text((x0 + 6, y0 + 2), "FIRE", font=_font("Oswald.ttf", 29), fill=red)
    d.line((x0 + 6, y0 + 38, x1 - 12, y0 + 38), fill=red, width=2)
    d.text((x0 + 6, y0 + 44), "AUTO  /  SEMI", font=_font("ShareTechMono-Regular.ttf", 19), fill=dim)

    rgb = np.asarray(img, dtype=np.float32)
    # Distress the stencils a little with the same scratches the metal shows.
    u, v = np.meshgrid(np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32),
                       np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32))
    scuff = np.clip(value_noise2(u * 70, v * 260, 70, 260, seed + 91) - 0.76, 0.0, 1.0) * 2.0
    scuff += np.clip(value_noise2(u * 240, v * 90, 240, 90, seed + 97) - 0.84, 0.0, 1.0) * 2.0
    scuff = np.clip(scuff * 0.55, 0.0, 0.7)[..., None]
    rgb = rgb * (1.0 - 0.35 * scuff) + np.array((40, 43, 47), dtype=np.float32) * 0.20 * scuff
    return np.clip(rgb, 0, 255)


BAND_PAINTERS = {
    "anodized": lambda h, w, seed: _band_anodized(h, w, seed),
    "parkerized": lambda h, w, seed: _band_parkerized(h, w, seed),
    "polymer": lambda h, w, seed: _band_polymer(h, w, seed),
    "magazine": lambda h, w, seed: _band_magazine(h, w, seed),
    "rubber": lambda h, w, seed: _band_rubber(h, w, seed),
    "bare_steel": lambda h, w, seed: _band_bare_steel(h, w, seed),
    "markings": lambda h, w, seed: paint_marking_band(h, w, seed),
}


def paint_band_atlas(seed=4401):
    """Paint the complete 2048 x 2048 band atlas. Returns uint8 (H, W, 3)."""
    atlas = np.zeros((TEX, TEX, 3), dtype=np.float32)
    for name, (y0, y1, _tile) in BANDS.items():
        h = y1 - y0
        band = BAND_PAINTERS[name](h, TEX, seed + y0 * 3 + len(name) * 17)
        atlas[y0:y1, :, :] = band
    return np.clip(atlas + 0.5, 0, 255).astype(np.uint8)


def tile_seam_score(rgb, y0, y1):
    """Small numeric check that a band wraps cleanly left-right."""
    band = rgb[y0:y1].astype(np.float32)
    return float(np.mean(np.abs(band[:, 0] - band[:, -1])))


def write_material_manifest(path, extra=None):
    import json
    data = {
        "atlas_px": [TEX, TEX],
        "runtime_format": "DDS DXT1/BC1, opaque, full mip chain",
        "engine_texture_support": {
            "diffuse_albedo": True,
            "normal_map": False,
            "roughness_map": False,
            "metallic_map": False,
            "note": "ps_model samples one Texture2D at t0 (base colour) with vertex normals; no extra map slots.",
        },
        "bands": {k: {"y0": v[0], "y1": v[1], "tile_mm": v[2]} for k, v in BANDS.items()},
        "markings": {k: {"x0": v[0], "y0": v[1], "x1": v[2], "y1": v[3]} for k, v in MARKINGS.items()},
        "materials": {k: {"base_srgb": list(v["base"]), "kind": v["kind"], "roughness_painted_only": v["rough"]} for k, v in MATERIALS.items()},
    }
    if extra:
        data.update(extra)
    Path(path).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return data


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Paint the M4A1 band atlas and write PNG + DXT1 DDS.")
    ap.add_argument("--out", default=str(HERE.parents[1] / "assets" / "m4a1" / "textures"))
    ap.add_argument("--layer", default="sf_a_g_m4a1_hq")
    ap.add_argument("--seed", type=int, default=4401)
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rgb = paint_band_atlas(args.seed)
    png = out / f"{args.layer}.png"
    dds = out / f"{args.layer}.dds"
    save_png(png, rgb)
    blob, nlev, lens = encode_dds_bc1(rgb)
    dds.write_bytes(blob)
    seams = {k: round(tile_seam_score(rgb, v[0], v[1]), 2) for k, v in BANDS.items() if k != "markings"}
    import hashlib
    write_material_manifest(out / "m4a1_materials.json", {
        "atlas_file": dds.name, "source_png": png.name, "mip_levels": nlev,
        "gpu_bytes": dds_memory_bytes(lens), "file_bytes": len(blob),
        "atlas_sha256": hashlib.sha256(blob).hexdigest(),
        "source_png_sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
        "band_seam_error": seams,
    })
    print(f"wrote {png} ({png.stat().st_size} bytes)")
    print(f"wrote {dds} ({dds.stat().st_size} bytes, {nlev} mips, GPU {dds_memory_bytes(lens)} bytes)")
    print("seams", seams)


if __name__ == "__main__":
    main()
