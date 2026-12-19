"""LMA / FXA / FXM writer half of sfmodel.py: write_model and the chunk writers.

sfmodel.py imports this module and re-exports `write_model`, so `import sfmodel` gives the
whole API.  Python 3.12 standard library only.
"""
from __future__ import annotations

import struct

from sfcore import *  # noqa: F401,F403
from sfmodel import encode_name


# ── Writing LMA / FXA / FXM ─────────────────────────────────────────────────────
def _fixed(s: str, size: int) -> bytes:
    raw = encode_name(s or "")[:size - 1]
    return raw + b"\0" * (size - len(raw))


def _chunk(cid: int, version: int, payload: bytes) -> bytes:
    return struct.pack("<III", cid, len(payload), version) + payload


def _write_info_chunk() -> bytes:
    """FXA/FXM authoring-info chunk (id 16): text, the same shape real files carry."""
    text = b"Frontborne lma_tool\0"
    payload = struct.pack("<HHII", 2, 0x108A, 1, len(text)) + text
    return _chunk(16, 1, payload)


def _write_nodes(nodes, fxa: bool) -> bytes:
    out = bytearray()
    for n in nodes:
        if fxa:
            p = bytearray()
            p += struct.pack("<3f", *[float(x) for x in n.get("pos", (0, 0, 0))])
            p += struct.pack("<4f", *[float(x) for x in list(n.get("rot", (0, 0, 0, 1)))[:4]])
            p += b"\0" * 16
            p += struct.pack("<3f", *[float(x) for x in n.get("scale", (1, 1, 1))])
            p += b"\0" * 12
            name = encode_name(n.get("name", ""))
            parent = encode_name(n.get("parent", ""))
            p += struct.pack("<I", len(name)) + name + struct.pack("<I", len(parent)) + parent
            out += _chunk(0, 3, bytes(p))
        else:
            # LMA v1 node: 184 bytes; name[40], parent[40], position@80, rotation@92, scale@108,
            # 64 bytes the game does not read (zero here).
            p = bytearray(184)
            p[0:40] = _fixed(n.get("name", ""), 40)
            p[40:80] = _fixed(n.get("parent", ""), 40)
            struct.pack_into("<3f", p, 80, *[float(x) for x in n.get("pos", (0, 0, 0))])
            struct.pack_into("<4f", p, 92, *[float(x) for x in list(n.get("rot", (0, 0, 0, 1)))[:4]])
            struct.pack_into("<3f", p, 108, *[float(x) for x in n.get("scale", (1, 1, 1))])
            out += _chunk(0, 1, bytes(p))
    return bytes(out)


def _write_materials(materials, fxa: bool) -> bytes:
    out = bytearray()
    for mi, mat in enumerate(materials):
        name = encode_name(mat.get("name", "material"))
        if fxa:
            # v5: 68 bytes of colour/factor defaults (what real files hold), then u32 len + name.
            head = bytearray(68)
            struct.pack_into("<6f", head, 0, 0.0, 0.0, 0.0, 0.75, 0.75, 0.75)
            struct.pack_into("<3f", head, 24, 1.0, 1.0, 1.0)
            struct.pack_into("<3f", head, 44, 0.0, 0.0, 100.0)
            struct.pack_into("<3f", head, 56, 0.0, 1.0, 1.5)
            struct.pack_into("<H", head, 66, 70)
            out += _chunk(6, 5, bytes(head) + struct.pack("<I", len(name)) + name + b"\0\0\0")
        else:
            # LMA v3: the game reads one NUL-terminated name from the payload start; real files
            # carry a 148-byte buffer, so match that length.
            p = bytearray(148)
            p[0:min(147, len(name))] = name[:147]
            out += _chunk(6, 3, bytes(p))
        for layer in mat.get("layers", []):
            # An empty layer name is written as an empty chunk: some shipped FXA materials carry
            # one and the game's Material::texture() treats it as "no texture".
            lname = encode_name(str(layer))
            if fxa:
                # v4: u8 type, u8, u16 owner material, 24 bytes (amount, offsets, tiling, rot),
                # then u32 len + texture stem.
                p = bytearray(struct.pack("<BBH", 1, 0xFF, mi))
                p += struct.pack("<6f", 1.0, 0.0, 0.0, 0.0, 1.0, 1.0)
                p += struct.pack("<I", len(lname)) + lname
                out += _chunk(7, 4, bytes(p))
            else:
                p = bytearray(68)
                p[0:min(67, len(lname))] = lname[:67]
                out += _chunk(7, 2, bytes(p))
    return bytes(out)


def _write_meshes(mesh_list, nodes, fxa: bool) -> bytes:
    out = bytearray()
    for mesh in mesh_list:
        subs = mesh.get("submeshes", [])
        uv_sets = int(mesh.get("uv_sets", 1 if any(s.get("vertices") for s in subs) else 0))
        total_v = sum(len(s.get("vertices", [])) for s in subs)
        total_i = sum(len(s.get("indices", [])) for s in subs)
        orig_count = mesh.get("original_vertices") or total_v or 1
        head = struct.pack("<7I", int(mesh.get("node", 0)), int(orig_count), total_v, total_i, len(subs), uv_sets,
                          int(mesh.get("unknown", 0)) & 0xFFFFFFFF)
        body = bytearray(head)
        auto_orig = 0
        for sub in subs:
            verts = sub.get("vertices", [])
            idxs = sub.get("indices", [])
            if len(idxs) % 3 != 0:
                raise FormatError("submesh indices are not triangles")
            mat_i = int(sub.get("material", 0))
            tag = ((uv_sets & 0xFF) << 8) | (mat_i & 0xFF)
            body += struct.pack("<3I", tag, len(idxs), len(verts))
            for v in verts:
                orig = int(v.get("original", auto_orig))
                auto_orig += 1
                pos = v.get("pos", (0, 0, 0))
                nrm = v.get("normal", (0, 1, 0))
                uv = v.get("uv", (0.0, 0.0))
                body += struct.pack("<I3f3f", orig, float(pos[0]), float(pos[1]), float(pos[2]),
                                    float(nrm[0]), float(nrm[1]), float(nrm[2]))
                for k in range(uv_sets):
                    if k == 0:
                        body += struct.pack("<2f", float(uv[0]), float(uv[1]))
                    else:
                        body += b"\0" * 8
                if orig >= orig_count:
                    raise FormatError("vertex original index past original_vertices")
            for i in idxs:
                if i < 0 or i >= len(verts):
                    raise FormatError(f"submesh index {i} out of range")
                body += struct.pack("<I", int(i))
        out += _chunk(3, 3, bytes(body))
        skin = mesh.get("skin")
        if skin is not None and len(skin):
            if len(skin) != orig_count:
                raise FormatError("skin does not cover its mesh exactly")
            sp = bytearray(struct.pack("<I", int(mesh.get("node", 0))))
            for infl in skin:
                if not infl or len(infl) > 8:
                    raise FormatError("bad influence count")
                sp += struct.pack("<B", len(infl))
                for bone, weight in infl:
                    if bone < 0 or bone >= len(nodes):
                        raise FormatError("influence on a node that is not there")
                    sp += struct.pack("<HHf", int(bone), 0, float(weight))
            out += _chunk(4, 1, bytes(sp))
    return bytes(out)


def _write_motion(parts, fxa: bool) -> bytes:
    out = bytearray()
    for part in parts:
        if fxa:
            # FXM v3: pose, bind pose (40 bytes), then u32 len + node name.
            p = bytearray()
            p += struct.pack("<3f", *[float(x) for x in part.get("pos", (0, 0, 0))])
            p += struct.pack("<4f", *[float(x) for x in list(part.get("rot", (0, 0, 0, 1)))[:4]])
            p += struct.pack("<3f", *[float(x) for x in part.get("scale", (1, 1, 1))])
            p += b"\0" * 40
            name = encode_name(part.get("name", ""))
            p += struct.pack("<I", len(name)) + name
            out += _chunk(1, 3, bytes(p))
        else:
            p = bytearray(80)
            p[0:40] = _fixed(part.get("name", ""), 40)
            struct.pack_into("<3f", p, 40, *[float(x) for x in part.get("pos", (0, 0, 0))])
            struct.pack_into("<4f", p, 52, *[float(x) for x in list(part.get("rot", (0, 0, 0, 1)))[:4]])
            struct.pack_into("<3f", p, 68, *[float(x) for x in part.get("scale", (1, 1, 1))])
            out += _chunk(1, 1, bytes(p))
        pos_t, positions = part.get("pos_times", []), part.get("positions", [])
        if positions:
            tr = bytearray(struct.pack("<2I", len(positions), 0))
            for k, val in enumerate(positions):
                t = pos_t[k] if k < len(pos_t) else k / 30.0
                tr += struct.pack("<f3f", float(t), float(val[0]), float(val[1]), float(val[2]))
            out += _chunk(2, 1, bytes(tr))
        rot_t, rotations = part.get("rot_times", []), part.get("rotations", [])
        if rotations:
            tr = bytearray(struct.pack("<2I", len(rotations), 0))
            for k, val in enumerate(rotations):
                t = rot_t[k] if k < len(rot_t) else k / 30.0
                tr += struct.pack("<f4f", float(t), *[float(x) for x in list(val)[:4]])
            out += _chunk(2, 1, bytes(tr))
    return bytes(out)


def write_model(m: dict) -> bytes:
    """Write a model dict as LMA, FXA or FXM, chosen by m["kind"] ("LMA" when absent)."""
    kind = (m.get("kind") or "LMA").upper()
    if kind == "LMA":
        # version bytes: 1,1,1 for actors; 1,1,0 for motion clips (as the shipped files have).
        ver = b"\x01\x01\x00" if not (m.get("nodes") or m.get("meshes")) and m.get("motion") else b"\x01\x01\x01"
        out = bytearray(b"LMA " + ver)
    elif kind in ("FXA", "FXM"):
        out = bytearray(kind.encode("ascii") + b" \x01\x01")
        out += _write_info_chunk()
    else:
        raise FormatError(f"unknown model kind {kind!r}")
    out += _write_nodes(m.get("nodes", []), kind == "FXA")
    out += _write_materials(m.get("materials", []), kind == "FXA")
    out += _write_meshes(m.get("meshes", []), m.get("nodes", []), kind == "FXA")
    out += _write_motion(m.get("motion", []), kind == "FXM")
    return bytes(out)
