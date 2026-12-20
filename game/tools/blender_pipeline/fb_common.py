"""Shared constants and frame conversions for the Frontborne Blender pipeline.

No bpy import here: this module also runs in plain Python 3 for tests and the
LMA-only paths (fb_lma.py, fb_validate.py, fb_pack.py).

Frame facts (checked against upstream OpenSF commit 9c3c278, Shared/SF/Model.cpp,
Shared/SF/Model.hpp and the shipped M4A1 in weapon_001.sff):

  * LMA file frame for WEAPONS: +X along the barrel (muzzle is +X), +Y up,
    +Z the shooter's LEFT.  -Z is the shooter's right: the shipped M4A1
    `cartridge` (ejection) socket sits at -Z, and the engine's own conversion
    puts it on the right side of the AK-74 (Model.hpp).
  * Engine space (Model.hpp, WorldRenderer.cpp): +X right, +Y up, +Z forward.
    Shared/SF/Model.cpp maps file -> engine with to_engine(x,y,z) = (-z, y, x).
    So file +X (muzzle) -> engine +Z (forward) and file -Z -> engine +X
    (right); file +Z lands on engine -X (left).  The map is a proper rotation,
    so the file winding is the engine winding.  We never write engine space.
  * Game scale: weapons are drawn at 0.233 cm per native unit (derive_view_scale
    falls back to 0.233; the AK-74 is about 405 units / 94.3 cm).  Character
    pieces and props use 0.5 cm per unit.  1 weapon unit = 2.33 mm.
  * Blender frame used by this pipeline (same as game/devconsole/blender and the
    M4A1 tools): metres, +X = muzzle / forward, +Z = up, +Y = the weapon's LEFT
    side (-Y = right).  Blender is right-handed and the file frame is the
    opposite handedness, so the conversion is a mirror (a swap of Y and Z):
        blender = ( f.x * s,  f.z * s,  f.y * s)        s = cm_per_unit / 100
        file    = ( b.x / s,  b.z / s,  b.y / s)
    A mirror flips triangle winding: fb_export reverses every triangle's index
    order and fb_import reverses it back, so faces stay outward and agree with
    their vertex normals.  Rotation quaternions use quat_from_blender().
  * UVs: LMA u is right, v is down (v = 0 is the top row of the texture, D3D).
    Blender UV v = 1 - file v.

Texture facts (Shared/SF/Image.cpp, Client/Source/Game/Render/WorldRenderer.cpp):
  * One diffuse texture per material; the first material layer is the one the
    game draws.  Resolution order for layer stem: `.dds`, `.tga`, `.jpg`,
    `.png`, `.bmp` in folder/<stem> then bhw/sf_a_texture/<stem> for weapons.
  * The format is picked from the bytes, not the extension.  Decoder supports
    DDS (BC1/BC2/BC3 kept compressed; uncompressed BGRA/BGRX/BGR), TGA, JPEG,
    PNG and BMP.  There are no normal maps, specular/roughness maps, emissive
    maps or vertex colours in the model path.
"""
from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path

VERSION = "1.0"

# Game scales.
WEAPON_CM_PER_UNIT = 0.233
WORLD_CM_PER_UNIT = 0.5
MM_PER_WEAPON_UNIT = 2.33

# LMA container limits (Shared/SF/Lma.cpp).
NAME_BYTES = 40            # fixed name buffers: node name/parent, motion part name
NAME_MAX = NAME_BYTES - 1  # a C string in the buffer: 39 bytes plus NUL
LAYER_BYTES = 68           # LMA v2 material layer payload
LAYER_MAX = LAYER_BYTES - 1
MATERIAL_BYTES = 148       # LMA v3 material payload (the loader reads the chunk size)
MAX_INFLUENCES = 8         # loader rejects 0 and > 8
MAX_UV_SETS = 8            # loader rejects > 8; the game reads set 0 only
MAX_BONES_LOADER = 255     # rig.size() > 255 is rejected
MAX_BONES_SHADER = 128     # float4x4 Bones[128] in Client/Source/Shaders/world.hlsl

# Texture extensions in the order Materials::index_for() tries them.
TEXTURE_EXTS = (".dds", ".tga", ".jpg", ".png", ".bmp")
DECODED_TEXTURE_EXTS = (".png", ".jpg", ".jpeg", ".tga", ".bmp")  # Blender writes these
# Engine surface facts a validation report repeats.
ENGINE_FACTS = {
    "renderer": "D3D11 (upstream OpenSF 9c3c278); models: world.hlsl vs_model/ps_model",
    "vertex_format": {
        "file": "u32 original + f32 pos[3] + f32 normal[3] + f32 uv[2] per UV set (36 B with 1 set)",
        "engine": "ModelVertex 40 B: f32 pos[3], f32 normal[3], f32 uv[2], u8 bones[4], u8 weights[4]",
        "attribs": "POSITION, NORMAL, TEXCOORD0, BLENDINDICES(u8x4), BLENDWEIGHT(u8x4); no colour, no tangent, no second UV channel read",
        "skinning": "up to 4 heaviest influences kept, byte weights sum to 255; rigid meshes bind to their mesh node",
    },
    "materials": {
        "layers": "material name + texture layers; the engine uses layer 0 only",
        "shading": "diffuse texture x (half-Lambert wrap sun + ambient), optional rim and flash; Fidelity lights add glint from fixed per-part shine/roughness constants (0.14/0.55 for models), not from maps",
        "alpha": "alpha < 0.5 is clipped when the texture is classified as a cut-out (and in the shadow pass); textures with many partial alpha texels are drawn blended; no material flags exist in LMA",
        "no_pbr": "no normal, metalness, roughness, AO, emissive or specular maps",
    },
    "textures": {
        "format": "detected from bytes: DDS BC1/BC2/BC3 (compressed kept), uncompressed DDS, TGA, JPEG, PNG, BMP",
        "extensions": list(TEXTURE_EXTS),
        "mips": "compressed DDS keeps its own mip chain; decoded formats get CPU box-filter mips",
        "size": "no engine cap; shipped weapon atlases 512-1024 px, character textures 256-512 px",
        "lookup": "folder/<layer><ext>, then bhw/sf_a_texture/<layer><ext> for weapons (no shared folder for characters/props), then <layer><ext>; extension order .dds,.tga,.jpg,.png,.bmp; first hit wins",
    },
    "scale_axes": {
        "weapon_cm_per_unit": WEAPON_CM_PER_UNIT,
        "character_prop_cm_per_unit": WORLD_CM_PER_UNIT,
        "weapon_file_frame": "+X muzzle, +Y up, +Z shooter's left (-Z shooter's right; the shipped M4A1 cartridge socket is at -Z)",
        "blender_frame": "+X muzzle, +Z up, +Y shooter's left (-Y right), metres",
        "blender_to_file": "file = (b.x/s, b.z/s, b.y/s), s = cm_per_unit/100; a mirror, so triangle winding is reversed on export and on import",
        "engine_map": "to_engine(x,y,z) = (-z, y, x) * cm_per_unit; engine is +X right, +Y up, +Z forward, so file -Z is engine right",
        "weapon_sockets": "flame (muzzle), cartridge (eject), Camera01, grip = gun root node (SF_B_root)",
        "view_place": "weapon .sfc bytes 267+14 hold f32 eye offset in file units; camera = -to_engine(place)*scale",
    },
}


# ── PNG compose (stdlib only, so the sheet keeps exact rendered bytes) ─────────
def png_read_rgb(path):
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path}: not a PNG")
    at = 8
    w = h = 0
    bit_depth = color = interlace = 0
    idat = bytearray()
    while at + 8 <= len(data):
        ln, typ = struct.unpack_from(">I4s", data, at)
        chunk = data[at + 8:at + 8 + ln]
        at += 12 + ln
        if typ == b"IHDR":
            w, h, bit_depth, color, _comp, _filt, interlace = struct.unpack(">IIBBBBB", chunk[:13])
        elif typ == b"IDAT":
            idat += chunk
        elif typ == b"IEND":
            break
    if bit_depth != 8 or interlace != 0 or color not in (2, 6, 0):
        raise ValueError(f"{path}: unsupported PNG layout (depth {bit_depth}, color {color}, interlace {interlace})")
    bpp = {0: 1, 2: 3, 6: 4}[color]
    raw = zlib.decompress(bytes(idat))
    stride = w * bpp
    out = bytearray(w * h * 3)
    prev = bytearray(stride)
    pos = 0
    for y in range(h):
        ft = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        if ft == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif ft == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif ft == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        elif ft != 0:
            raise ValueError(f"{path}: bad PNG filter {ft}")
        prev = line
        o0 = y * w * 3
        if bpp == 3:
            out[o0:o0 + w * 3] = line
        elif bpp == 4:
            for x in range(w):
                out[o0 + x * 3:o0 + x * 3 + 3] = line[x * 4:x * 4 + 3]
        else:
            for x in range(w):
                out[o0 + x * 3:o0 + x * 3 + 3] = bytes((line[x], line[x], line[x]))
    return w, h, bytes(out)


def png_write_rgb(path, w, h, rgb: bytes):
    def chunk(typ, body):
        return struct.pack(">I", len(body)) + typ + body + struct.pack(">I", zlib.crc32(typ + body) & 0xFFFFFFFF)
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    Path(path).write_bytes(png)


def make_sheet(out_dir: Path, files, cols=4, tile_w=480, label_h=0):
    """Downsample each view by integer box filtering and tile them on a neutral background."""
    tiles = []
    for f in files:
        p = out_dir / f
        if not p.is_file():
            continue
        w, h, rgb = png_read_rgb(p)
        factor = max(1, w // tile_w)
        tw, th = w // factor, h // factor
        small = bytearray(tw * th * 3)
        f2 = factor * factor
        for y in range(th):
            for x in range(tw):
                r = g = b = 0
                for dy in range(factor):
                    base = ((y * factor + dy) * w + x * factor) * 3
                    for dx in range(factor):
                        r += rgb[base + dx * 3]
                        g += rgb[base + dx * 3 + 1]
                        b += rgb[base + dx * 3 + 2]
                o = (y * tw + x) * 3
                small[o] = r // f2
                small[o + 1] = g // f2
                small[o + 2] = b // f2
        tiles.append((tw, th, bytes(small)))
    if not tiles:
        return None
    tw, th = tiles[0][0], tiles[0][1]
    rows = (len(tiles) + cols - 1) // cols
    gap = max(4, tw // 80)
    sw = cols * tw + (cols + 1) * gap
    sh = rows * th + (rows + 1) * gap
    canvas = bytearray(bytes((24, 26, 28)) * (sw * sh))
    for i, (w, h, rgb) in enumerate(tiles):
        cx = gap + (i % cols) * (tw + gap)
        cy = gap + (i // cols) * (th + gap)
        for y in range(min(h, th)):
            src = y * w * 3
            dst = ((cy + y) * sw + cx) * 3
            canvas[dst:dst + w * 3] = rgb[src:src + w * 3]
    out = out_dir / "sheet.png"
    png_write_rgb(out, sw, sh, bytes(canvas))
    return out.name




def cm_to_metres(cm_per_unit: float) -> float:
    return cm_per_unit / 100.0


def to_file_point(p, metres_per_unit: float):
    """Blender metres (X fwd, Z up, Y left, -Y right) -> LMA units (+X muzzle, +Y up, +Z left, -Z right)."""
    s = metres_per_unit
    return (p[0] / s, p[2] / s, p[1] / s)


def to_blender_point(p, metres_per_unit: float):
    """LMA units (+X muzzle, +Y up, +Z left, -Z right) -> Blender metres (X fwd, Z up, Y left, -Y right)."""
    s = metres_per_unit
    return (p[0] * s, p[2] * s, p[1] * s)


def to_file_dir(v):
    """Direction in Blender axes -> direction in file axes (no scale; the same mirror as points)."""
    return (v[0], v[2], v[1])


def to_blender_dir(v):
    """Direction in file axes -> direction in Blender axes (the same mirror as points)."""
    return (v[0], v[2], v[1])


def quat_from_blender(q):
    """Blender quaternion (x,y,z,w) -> file-frame quaternion for a mirrored frame.

    The axis is mirrored (Y/Z swap) and the sense of rotation is negated because the
    frame conversion is a reflection: (-x, -z, -y, w).
    """
    x, y, z, w = q
    return (-x, -z, -y, w)


def quat_normalize(q):
    l = math.sqrt(sum(float(c) * float(c) for c in q[:4]))
    if l <= 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return (q[0] / l, q[1] / l, q[2] / l, q[3] / l)


def quat_from_axis_angle(axis, degrees):
    x, y, z = axis
    l = math.sqrt(x * x + y * y + z * z) or 1.0
    h = math.radians(degrees) * 0.5
    s = math.sin(h) / l
    return (x * s, y * s, z * s, math.cos(h))


def encode_name(name: str) -> bytes:
    """Same encoding rule as game/devconsole/sfmodel.py: cp949, then latin1, then ASCII."""
    try:
        return name.encode("cp949")
    except UnicodeEncodeError:
        pass
    try:
        return name.encode("latin1")
    except UnicodeEncodeError:
        return name.encode("ascii", "replace")


def decode_name(raw: bytes) -> str:
    raw = raw.split(b"\0", 1)[0]
    had_nul = len(raw) < len(raw)
    for enc in ("cp949", "latin1"):
        try:
            text = raw.decode(enc)
            return text
        except UnicodeDecodeError:
            continue
    return raw.decode("ascii", "replace")


def valid_node_name(name: str) -> list[str]:
    """Problems with a part/socket name for the 40-byte LMA buffers."""
    out = []
    if not name:
        out.append("name is empty")
        return out
    raw = encode_name(name)
    if len(raw) > NAME_MAX:
        out.append(f"name is {len(raw)} bytes; the 40-byte buffer holds at most {NAME_MAX} plus NUL")
    low = name.lower()
    if "collision" in low:
        out.append("name contains 'collision': the engine does not draw it")
    if low.endswith("_point"):
        out.append("name ends with '_point': the engine skips it as a marker")
    if any(ord(c) < 32 or ord(c) > 126 for c in name):
        out.append("name has non-printable or non-ASCII characters (avoid for portability)")
    if any(c in name for c in '\\/"|*?<>:'):
        out.append("name has a path or reserved character")
    return out


def texture_stem_ok(stem: str) -> list[str]:
    out = []
    if not stem:
        out.append("texture stem is empty")
        return out
    raw = encode_name(stem)
    if len(raw) > LAYER_MAX:
        out.append(f"texture stem is {len(raw)} bytes; the 68-byte layer buffer holds at most {LAYER_MAX}")
    if "." in stem:
        out.append("texture stem must not include a file extension")
    if "/" in stem or "\\" in stem:
        out.append("texture stem must be a stem, not a path")
    return out


def resolve_texture(stem: str, folders) -> Path | None:
    """First existing file for a layer stem in the engine's order (.dds,.tga,.jpg,.png,.bmp)."""
    if not stem:
        return None
    for folder in folders:
        if folder is None:
            continue
        base = Path(folder)
        for ext in TEXTURE_EXTS:
            p = base / (stem + ext)
            if p.is_file():
                return p
    return None


def blender_frame_from_file_point(p, cm_per_unit):
    """Published for callers that think in cm/unit; returns metres."""
    return to_blender_point(p, cm_to_metres(cm_per_unit))


def write_json(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    return p


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
