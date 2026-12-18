"""Builds a small synthetic Soldier Front data folder in the real archive/model formats.

The workspace has no shipped game data pack, so the tests make their own sample in
the formats read by Shared/SF/Lma.cpp and vendor/SFSDK (data/sff.hpp, data/mrg.hpp):
a weapon archive with an AK-74-like folder (gun, rig, hands, clip, config, texture),
a force archive with one character folder (bone, body piece, texture), a sound, a
map and a .mrg lobby archive.
"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import sfexport as sx  # noqa: E402


def make_gun_lma(name="ak74", with_uv=True):
    """A rigid gun: node SF_B_root, one node 'flame', one material with a texture, two submeshes."""
    m = sx.new_model()
    m["nodes"] = [
        {"name": "SF_B_root", "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
        {"name": "flame", "parent": "SF_B_root", "pos": (50, 5, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
        {"name": "cartridge", "parent": "SF_B_root", "pos": (10, 6, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
    ]
    m["materials"] = [{"name": "EMFX Default", "layers": [f"sf_a_g_{name}"]}]
    # A simple box-ish gun shape, ~405 units long (the AK-74's length in the game's scale).
    verts = [
        (0, 0, 0), (405, 0, 0), (405, 30, 0), (0, 30, 0),
        (0, 0, 20), (405, 0, 20), (405, 30, 20), (0, 30, 20),
    ]
    uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
    normals = [(0, 0, -1), (0, -1, 0), (0, 0, 1), (0, 1, 0), (-1, 0, 0), (1, 0, 0)]
    quads = [
        (0, 1, 2, 3, 0), (4, 7, 6, 5, 2), (0, 4, 5, 1, 1),
        (3, 2, 6, 7, 3), (0, 3, 7, 4, 4), (1, 5, 6, 2, 5),
    ]
    sub_a = {"material": 0, "vertices": [], "indices": []}
    for i, (p, uv, n) in enumerate(zip(verts, (uvs[0], uvs[1], uvs[2], uvs[3], uvs[0], uvs[1], uvs[2], uvs[3]), normals * 2)):
        sub_a["vertices"].append({"original": i, "pos": p, "normal": n, "uv": uv if with_uv else (0.0, 0.0)})
    for a, b, c, d, _n in quads:
        sub_a["indices"] += [a, b, c, a, c, d]
    mesh_a = {"node": 0, "original_vertices": 8, "submeshes": [sub_a]}
    # second submesh on the same mesh would need one mesh block; keep it one mesh, one submesh.
    m["meshes"] = [mesh_a]
    return m


def make_clip_lma(name="sf_a_m_idle"):
    m = sx.new_model()
    m["motion"] = [{
        "name": "SF_B_root", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1),
        "pos_times": [0.0, 0.5, 1.0], "positions": [(0, 0, 0), (0, 1, 0), (0, 0, 0)],
        "rot_times": [0.0, 1.0], "rotations": [(0, 0, 0, 1), (0, 0.1, 0, 0.995)],
    }]
    return m


def make_force_bone(name="sf_c_delta_bone"):
    m = sx.new_model()
    m["nodes"] = [
        {"name": f"{name}_root", "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
        {"name": "Bip01 Spine2", "parent": f"{name}_root", "pos": (0, 5, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
        {"name": "Bip01 R Hand", "parent": "Bip01 Spine2", "pos": (0, 10, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
    ]
    return m


def make_body_piece(prefix="sf_c_delta"):
    """A skinned rectangle (2 triangles, 4 unique original vertices)."""
    m = sx.new_model()
    m["nodes"] = [
        {"name": f"{prefix}_root", "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
        {"name": "Bip01 Spine2", "parent": f"{prefix}_root", "pos": (0, 5, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
    ]
    m["materials"] = [{"name": "EMFX Default", "layers": [f"{prefix}_texture"]}]
    pos = [(-20, 0, 0), (20, 0, 0), (20, 180, 0), (-20, 180, 0)]
    sub = {"material": 0, "vertices": [], "indices": [0, 1, 2, 0, 2, 3]}
    for i, p in enumerate(pos):
        sub["vertices"].append({"original": i, "pos": p, "normal": (0, 0, -1), "uv": [(0, 0), (1, 0), (1, 1), (0, 1)][i]})
    skin = [[[1, 1.0]], [[1, 1.0]], [[1, 0.6], [0, 0.4]], [[1, 0.6], [0, 0.4]]]
    m["meshes"] = [{"node": 1, "original_vertices": 4, "submeshes": [sub], "skin": skin}]
    return m


def make_tga(width=8, height=8, bpp=24):
    """Uncompressed true-colour TGA, bottom-up (the common layout)."""
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, width, height, bpp, 0x20 if False else 0)
    body = bytearray()
    for y in range(height):
        for x in range(width):
            r, g, b = (x * 31) % 256, (y * 31) % 256, ((x + y) * 17) % 256
            body += bytes((b, g, r) if bpp == 24 else (b, g, r, 255))
    return header + bytes(body)


def make_bmp(width=8, height=8):
    stride = ((width * 3 + 3) // 4) * 4
    pixels = bytearray()
    for y in range(height):
        row = bytearray()
        for x in range(width):
            row += bytes((x * 20 % 256, y * 20 % 256, 128))
        row += b"\0" * (stride - len(row))
        pixels += row
    header = b"BM" + struct.pack("<IHHI", 14 + 40 + len(pixels), 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    return header + dib + bytes(pixels)


def make_dds_dxt1(width=8, height=8):
    """DDS with DXT1 blocks: two colours, all pixels index 0."""
    header = bytearray(128)
    header[0:4] = b"DDS "
    struct.pack_into("<II", header, 8, 128, 0)
    struct.pack_into("<II", header, 12, height, width)
    struct.pack_into("<I", header, 76, 32)       # pixel format size
    struct.pack_into("<I", header, 80, 4)        # DDPF_FOURCC
    header[84:88] = b"DXT1"
    blocks = bytearray()
    c0, c1 = 0xF800, 0x07E0  # red, green
    for _ in range(max(1, (width + 3) // 4) * max(1, (height + 3) // 4)):
        blocks += struct.pack("<HHI", c0, c1, 0)
    return bytes(header + blocks)


def tx_name(name):
    return name


def build_sample_data(root) -> Path:
    """Write a complete data folder under `root` and return it."""
    root = Path(root)
    data = root / "data"
    for pack in ("area", "weapon", "force", "sound", "lobby"):
        (data / pack).mkdir(parents=True, exist_ok=True)

    # weapon_001.sff: bhw/sf_a_ak74 with gun, rig, hands, clip, sfc, texture; bhw/sf_a_texture shared art.
    w_entries = []
    folder = "bhw\\sf_a_ak74"
    gun = make_gun_lma("ak74")
    w_entries.append((folder + "\\sf_a_g_ak74.lma", sx.write_lma(gun)))
    w_entries.append((folder + "\\sf_a_b_ak74.lma", sx.write_lma(sx.new_model() | {"nodes": gun["nodes"]})))
    hands = sx.new_model()
    hands["nodes"] = [{"name": "SF_B_root", "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)}]
    w_entries.append((folder + "\\sf_a_hand_ak74.lma", sx.write_lma(hands)))
    w_entries.append((folder + "\\sf_a_m_idle.lma", sx.write_lma(make_clip_lma())))
    w_entries.append((folder + "\\sf_a_ak74.sfc", b"# config: eye placement sample\nVIEW_EYE 10 5 20\n"))
    w_entries.append((folder + "\\sf_a_ak74.sfm", b"# manifest sample\n"))
    w_entries.append((folder + "\\sf_a_g_ak74.tga", make_tga()))
    w_entries.append(("bhw\\sf_a_texture\\sf_a_shared.tga", make_tga(4, 4)))
    # a second gun with a two-submesh mesh and a 2-uv-set reskin-like file is skipped; keep it simple.
    w_entries.append(("bhw\\sf_a_gold_ak47s\\sf_a_g_gold_ak47s.tga", make_dds_dxt1()))
    sx.write_archive(data / "weapon" / "weapon_001.sff", w_entries)

    # force_001.sff: sf_c_delta (bone, body piece, texture), plus a .fxa skin model and an .fxm clip.
    f_entries = []
    ffolder = "sf_c_delta"
    f_entries.append((ffolder + "\\sf_c_delta_bone.fxa", _make_fxa_bones(make_force_bone())))
    f_entries.append((ffolder + "\\sf_c_delta_body.lma", sx.write_lma(make_body_piece())))
    f_entries.append((ffolder + "\\sf_c_delta_texture.tga", make_tga()))
    f_entries.append((ffolder + "\\sf_c_delta_vest.lma", sx.write_lma(make_body_piece())))
    f_entries.append((ffolder + "\\sf_c_delta_motion_run.fxm", _make_fxm_clip()))
    sx.write_archive(data / "force" / "force_001.sff", f_entries)

    # area_001.sff: a map folder.
    a_entries = [
        ("ground\\sf_m_crossroad\\sf_m_crossroad.map", b"SFMAP\x00\x01" + b"\x00" * 64),
        ("ground\\sf_m_crossroad\\cr_floor_001.tga", make_tga(4, 4)),
    ]
    sx.write_archive(data / "area" / "area_001.sff", a_entries)

    # sound_001.sff: a small WAV.
    s_entries = [("sf_a_ak74_fire.wav", b"RIFF" + struct.pack("<I", 36) + b"WAVEfmt " + b"\x00" * 28)]
    sx.write_archive(data / "sound" / "sound_001.sff", s_entries)

    # lobby_001.mrg: XOR-encoded payload.
    sx.write_archive(data / "lobby" / "lobby_001.mrg", [("lobby\\banner.tga", make_tga(4, 4))])
    return data


def _make_fxa_bones(model) -> bytes:
    """Write the model as an FXA (v3 length-prefixed nodes, v5 materials) to exercise the FXA reader."""
    out = bytearray(b"FXA " + bytes((1, 0)))
    # info chunk (16 bytes), id 9 in the original files; the reader skips unknown ids.
    out += struct.pack("<III", 9, 16, 1) + b"\x00" * 16
    for n in model["nodes"]:
        name = n["name"].encode("latin1") + b"\0"
        parent = n["parent"].encode("latin1") + b"\0"
        payload = bytearray()
        payload += struct.pack("<3f", *n["pos"])
        payload += struct.pack("<4f", *n["rot"])
        payload += b"\x00" * 16
        payload += struct.pack("<3f", *n["scale"])
        payload += b"\x00" * 12
        payload += struct.pack("<I", len(name)) + name
        payload += struct.pack("<I", len(parent)) + parent
        out += struct.pack("<III", 0, len(payload), 3) + payload
    return bytes(out)


def _make_fxm_clip() -> bytes:
    """FXM v3 motion part: pose, bind pose (40 bytes), then the length-prefixed name, plus a rotation track."""
    out = bytearray(b"FXM " + bytes((1, 0)))
    out += struct.pack("<III", 9, 16, 1) + b"\x00" * 16
    name = b"SF_B_root\0"
    payload = bytearray()
    payload += struct.pack("<3f", 0, 0, 0)
    payload += struct.pack("<4f", 0, 0, 0, 1)
    payload += struct.pack("<3f", 1, 1, 1)
    payload += b"\x00" * 40
    payload += struct.pack("<I", len(name)) + name
    out += struct.pack("<III", 1, len(payload), 3) + payload
    keys = [(0.0, 0, 0, 0, 1), (0.5, 0, 0.2, 0, 0.98)]
    track = struct.pack("<II", len(keys), 0) + b"".join(struct.pack("<f4f", *k) for k in keys)
    out += struct.pack("<III", 2, len(track), 1) + track
    return bytes(out)


if __name__ == "__main__":
    import tempfile
    d = build_sample_data(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp()))
    idx = sx.DataIndex(d)
    print(f"sample data at {d}: {len(idx.entries)} entries")
    for r in idx.browse()[:20]:
        print(" ", r["kind"], r["pack"], r["key"])
