"""LMA reader, writer and validator for the Frontborne Blender pipeline.

Self-contained, standard library only.  The byte layout mirrors the game's own
loader (upstream OpenSF 9c3c278, Shared/SF/Lma.cpp, read_lma) and the writer
bytes match game/devconsole/sfmodel_write.py, so plain-Python tools and the
Blender scripts share one model dictionary:

  model = {
    "kind": "LMA",
    "nodes":     [{"name", "parent", "pos": (x,y,z), "rot": (x,y,z,w), "scale": (x,y,z)}],
    "materials": [{"name", "layers": [texture_stem, ...]}],
    "meshes":    [{"node": i, "original_vertices": n, "uv_sets": 1,
                   "submeshes": [{"material": m,
                                  "vertices": [{"original": k, "pos": (x,y,z),
                                                "normal": (x,y,z), "uv": (u,v)}],
                                  "indices": [i0, i1, i2, ...]}],
                   "skin": [[(bone_index, weight), ...], ...] | None}],
    "motion":    [{"name", "pos", "rot", "scale",
                   "pos_times": [...], "positions": [...],
                   "rot_times": [...], "rotations": [...]}],
  }

The LMA material name and layer name are C strings inside their chunk payloads;
Lma.cpp reads them from the start of the chunk, so any trailing bytes are
ignored by the loader.  The writer keeps the shipped payload sizes (148 bytes
for a material, 68 bytes for a layer) because that is what real files carry.

Files outside this module never touch bytes directly.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path

from fb_common import (LAYER_BYTES, LAYER_MAX, MATERIAL_BYTES, MAX_BONES_LOADER,
                       MAX_BONES_SHADER, MAX_INFLUENCES, MAX_UV_SETS, NAME_BYTES,
                       TEXTURE_EXTS, decode_name, encode_name, resolve_texture,
                       texture_stem_ok, valid_node_name)

CHUNK_NODE = 0
CHUNK_MOTION_PART = 1
CHUNK_TRACK = 2
CHUNK_MESH = 3
CHUNK_SKIN = 4
CHUNK_MATERIAL = 6
CHUNK_MATERIAL_LAYER = 7

NODE_PAYLOAD = 184
MOTION_PART_PAYLOAD = 80
MESH_HEADER = 28
VERTEX_BASE = 28


class FormatError(Exception):
    pass


# ── Reader (mirror of Shared/SF/Lma.cpp read_lma for LMA) ──────────────────────
class _Reader:
    def __init__(self, data: bytes):
        self.p = data
        self.at = 0
        self.n = len(data)
        self.ok = True

    def left(self):
        return max(0, self.n - self.at)

    def take(self, size):
        if self.at + size > self.n:
            self.ok = False
            return b""
        out = self.p[self.at:self.at + size]
        self.at += size
        return out

    def u32(self):
        b = self.take(4)
        return struct.unpack("<I", b)[0] if len(b) == 4 else 0

    def u16(self):
        b = self.take(2)
        return struct.unpack("<H", b)[0] if len(b) == 2 else 0

    def u8(self):
        b = self.take(1)
        return b[0] if b else 0

    def f32(self):
        b = self.take(4)
        if len(b) != 4:
            return 0.0
        v = struct.unpack("<f", b)[0]
        if not math.isfinite(v):
            self.ok = False
            return 0.0
        return v

    def vec(self, k):
        return tuple(self.f32() for _ in range(k))

    def fixed_string(self, size):
        if self.at + size > self.n:
            self.ok = False
            return ""
        raw = self.take(size)
        return decode_name(raw)

    def skip(self, size):
        if self.at + size > self.n:
            self.ok = False
        else:
            self.at += size


def read_lma(data: bytes) -> dict:
    """Parse an LMA file (or LMA motion clip).  Raises FormatError on bad input."""
    if len(data) < 7 or data[:4] != b"LMA ":
        if len(data) >= 4 and data[:4] in (b"FXA ", b"FXM "):
            raise FormatError("FXA/FXM is not an LMA file; this pipeline writes and reads LMA only")
        raise FormatError("not an LMA file (missing 'LMA ' magic)")
    # Header version bytes: 01 01 01 actor, 01 01 00 clip.  The loader does not check them.
    model = {"kind": "LMA", "header_version": tuple(data[4:7]),
             "nodes": [], "materials": [], "meshes": [], "motion": []}
    at = 7
    n = len(data)
    while at + 12 <= n:
        cid, size, version = struct.unpack_from("<III", data, at)
        payload_at = at + 12
        if size > n - payload_at:
            raise FormatError(f"chunk {cid} at {at} runs past the end ({size} bytes, {n - payload_at} left)")
        r = _Reader(data[payload_at:payload_at + size])
        if cid == CHUNK_NODE:
            if version >= 3:
                raise FormatError("node version >= 3 is FXA layout; LMA nodes are v1")
            if size < NODE_PAYLOAD:
                at = payload_at + size
                continue
            node = {"name": r.fixed_string(NAME_BYTES), "parent": r.fixed_string(NAME_BYTES),
                    "pos": r.vec(3), "rot": r.vec(4), "scale": r.vec(3)}
            if not r.ok:
                raise FormatError("truncated node")
            model["nodes"].append(node)
        elif cid == CHUNK_MESH:
            node_i = r.u32()
            original_vertices = r.u32()
            total_vertices = r.u32()
            total_indices = r.u32()
            submeshes = r.u32()
            uv_sets = r.u32()
            unknown = r.u32()
            if not r.ok or submeshes > 4096 or uv_sets > MAX_UV_SETS:
                raise FormatError("bad mesh header")
            stride = VERTEX_BASE + 8 * uv_sets
            seen_v = seen_i = 0
            mesh = {"node": node_i, "original_vertices": original_vertices, "uv_sets": uv_sets,
                    "unknown": unknown, "submeshes": []}
            for _ in range(submeshes):
                tag = r.u32()
                index_count = r.u32()
                vertex_count = r.u32()
                if not r.ok or index_count % 3:
                    raise FormatError("bad submesh header or index count not a multiple of 3")
                if vertex_count * stride + index_count * 4 > r.left():
                    raise FormatError("submesh is bigger than the chunk")
                sub = {"material": tag & 0xFF, "vertices": [], "indices": []}
                for _v in range(vertex_count):
                    original = r.u32()
                    pos = r.vec(3)
                    normal = r.vec(3)
                    uv = r.vec(2) if uv_sets > 0 else (0.0, 0.0)
                    if uv_sets > 1:
                        r.skip(8 * (uv_sets - 1))
                    sub["vertices"].append({"original": original, "pos": pos, "normal": normal, "uv": uv})
                for _i in range(index_count):
                    i = r.u32()
                    if i >= vertex_count:
                        raise FormatError("submesh index out of range")
                    sub["indices"].append(i)
                if not r.ok:
                    raise FormatError("truncated submesh")
                seen_v += vertex_count
                seen_i += index_count
                mesh["submeshes"].append(sub)
            if seen_v != total_vertices or seen_i != total_indices:
                raise FormatError(f"submeshes hold {seen_v}/{total_vertices} vertices and "
                                  f"{seen_i}/{total_indices} indices")
            model["meshes"].append(mesh)
        elif cid == CHUNK_SKIN:
            node_i = r.u32()
            mesh = None
            for m in reversed(model["meshes"]):
                if m["node"] == node_i:
                    mesh = m
                    break
            if mesh is None:
                raise FormatError("skin for a mesh that is not there")
            skin = []
            for _ in range(mesh["original_vertices"]):
                count = r.u8()
                if not r.ok or count == 0 or count > MAX_INFLUENCES:
                    raise FormatError("bad influence count")
                infl = []
                for _k in range(count):
                    bone = r.u16()
                    r.u16()
                    weight = r.f32()
                    if bone >= len(model["nodes"]):
                        raise FormatError("influence on a node that is not there")
                    infl.append((bone, weight))
                skin.append(infl)
            if not r.ok or r.left() != 0:
                raise FormatError("skin does not cover its mesh exactly")
            mesh["skin"] = skin
        elif cid == CHUNK_MATERIAL:
            if version >= 5:
                raise FormatError("material version >= 5 is FXA layout; LMA materials are v3")
            model["materials"].append({"name": r.fixed_string(size), "layers": []})
        elif cid == CHUNK_MATERIAL_LAYER:
            if version >= 4:
                raise FormatError("layer version >= 4 is FXA layout; LMA layers are v2")
            if not model["materials"]:
                pass
            else:
                model["materials"][-1]["layers"].append(r.fixed_string(size))
        elif cid == CHUNK_MOTION_PART:
            if version >= 3:
                raise FormatError("motion part version >= 3 is FXM layout; LMA clips are v1")
            if size < MOTION_PART_PAYLOAD:
                at = payload_at + size
                continue
            part = {"name": r.fixed_string(NAME_BYTES), "pos": r.vec(3), "rot": r.vec(4),
                    "scale": r.vec(3), "pos_times": [], "positions": [],
                    "rot_times": [], "rotations": []}
            if not r.ok:
                raise FormatError("truncated motion part")
            model["motion"].append(part)
        elif cid == CHUNK_TRACK:
            if not model["motion"]:
                raise FormatError("track before any motion part")
            keys = r.u32()
            r.u32()
            if not r.ok or keys == 0:
                raise FormatError("empty track")
            body = size - 8
            if body % keys:
                raise FormatError("track does not divide into its keys")
            stride = body // keys
            part = model["motion"][-1]
            if stride == 20:
                for _ in range(keys):
                    t = r.f32()
                    q = r.vec(4)
                    part["rot_times"].append(t)
                    part["rotations"].append(q)
            elif stride == 16:
                times, vals = [], []
                for _ in range(keys):
                    times.append(r.f32())
                    vals.append(r.vec(3))
                # First 16-byte track is translation; a second is scale, dropped like the loader does.
                if not part["positions"]:
                    part["pos_times"] = times
                    part["positions"] = vals
            else:
                raise FormatError(f"track key is {stride} bytes")
            if not r.ok:
                raise FormatError("truncated track")
        else:
            pass  # unknown chunk id: skipped, as the loader does
        at = payload_at + size
    if at != n:
        raise FormatError(f"{n - at} trailing bytes")
    for m in model["meshes"]:
        m.setdefault("skin", None)
    return model


# ── Writer (mirror of game/devconsole/sfmodel_write.py LMA path) ───────────────
def _fixed(s: str, size: int) -> bytes:
    raw = encode_name(s or "")[:size - 1]
    return raw + b"\0" * (size - len(raw))


def _chunk(cid: int, version: int, payload: bytes) -> bytes:
    return struct.pack("<III", cid, len(payload), version) + payload


def _node_payload(n) -> bytes:
    p = bytearray(NODE_PAYLOAD)
    p[0:NAME_BYTES] = _fixed(n.get("name", ""), NAME_BYTES)
    p[NAME_BYTES:2 * NAME_BYTES] = _fixed(n.get("parent", ""), NAME_BYTES)
    struct.pack_into("<3f", p, 80, *[float(x) for x in n.get("pos", (0, 0, 0))])
    struct.pack_into("<4f", p, 92, *[float(x) for x in list(n.get("rot", (0, 0, 0, 1)))[:4]])
    struct.pack_into("<3f", p, 108, *[float(x) for x in n.get("scale", (1, 1, 1))])
    return bytes(p)


def _material_payload(name: str) -> bytes:
    raw = encode_name(name or "")
    p = bytearray(MATERIAL_BYTES)
    p[0:min(MATERIAL_BYTES - 1, len(raw))] = raw[:MATERIAL_BYTES - 1]
    return bytes(p)


def _layer_payload(stem: str) -> bytes:
    raw = encode_name(stem or "")
    p = bytearray(LAYER_BYTES)
    p[0:min(LAYER_BYTES - 1, len(raw))] = raw[:LAYER_BYTES - 1]
    return bytes(p)


def _mesh_chunk(mesh, node_count: int) -> bytes:
    subs = mesh.get("submeshes", [])
    uv_sets = int(mesh.get("uv_sets", 1 if any(s.get("vertices") for s in subs) else 0))
    total_v = sum(len(s.get("vertices", [])) for s in subs)
    total_i = sum(len(s.get("indices", [])) for s in subs)
    orig_count = int(mesh.get("original_vertices") or total_v or 1)
    body = bytearray(struct.pack("<7I", int(mesh.get("node", 0)), orig_count, total_v, total_i,
                                 len(subs), uv_sets, int(mesh.get("unknown", 0)) & 0xFFFFFFFF))
    auto_orig = 0
    for sub in subs:
        verts = sub.get("vertices", [])
        idxs = sub.get("indices", [])
        if len(idxs) % 3:
            raise FormatError("submesh indices are not triangles")
        mat_i = int(sub.get("material", 0))
        if mat_i < 0 or mat_i > 0xFF:
            raise FormatError("material index above 255 cannot be stored in the submesh tag")
        body += struct.pack("<3I", ((uv_sets & 0xFF) << 8) | mat_i, len(idxs), len(verts))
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
            if orig < 0 or orig >= orig_count:
                raise FormatError("vertex original index past original_vertices")
        for i in idxs:
            if i < 0 or i >= len(verts):
                raise FormatError(f"submesh index {i} out of range")
            body += struct.pack("<I", int(i))
    return _chunk(CHUNK_MESH, 3, bytes(body))


def _skin_chunk(mesh, node_count: int) -> bytes:
    skin = mesh.get("skin")
    orig_count = int(mesh.get("original_vertices") or len(skin or []))
    sp = bytearray(struct.pack("<I", int(mesh.get("node", 0))))
    for infl in skin:
        if not infl or len(infl) > MAX_INFLUENCES:
            raise FormatError("bad influence count")
        sp += struct.pack("<B", len(infl))
        for bone, weight in infl:
            if bone < 0 or bone >= node_count:
                raise FormatError("influence on a node that is not there")
            sp += struct.pack("<HHf", int(bone), 0, float(weight))
    if len(skin) != orig_count:
        raise FormatError("skin does not cover its mesh exactly")
    return _chunk(CHUNK_SKIN, 1, bytes(sp))


def chunk_track(keys: int, stride: int, items) -> bytes:
    """One TRACK chunk.  items: list of (time, (x,y,z)) or (time, (x,y,z,w))."""
    body = bytearray(struct.pack("<2I", keys, 0))
    for item in items:
        t = float(item[0])
        vals = item[1]
        body += struct.pack("<f" + "f" * len(vals), t, *[float(x) for x in vals])
    if len(body) - 8 != keys * stride:
        raise FormatError("track key size mismatch")
    return _chunk(CHUNK_TRACK, 1, bytes(body))


def write_lma(model: dict) -> bytes:
    """Write an LMA actor or LMA motion clip (kind must be LMA or absent)."""
    kind = (model.get("kind") or "LMA").upper()
    if kind != "LMA":
        raise FormatError(f"unknown model kind {kind!r}; this pipeline writes LMA only")
    nodes = model.get("nodes", [])
    meshes = model.get("meshes", [])
    motion = model.get("motion", [])
    is_clip = not nodes and not meshes and bool(motion)
    out = bytearray(b"LMA " + (b"\x01\x01\x00" if is_clip else b"\x01\x01\x01"))
    for n in nodes:
        out += _chunk(CHUNK_NODE, 1, _node_payload(n))
    for mat in model.get("materials", []):
        out += _chunk(CHUNK_MATERIAL, 3, _material_payload(mat.get("name", "material")))
        for layer in mat.get("layers", []):
            out += _chunk(CHUNK_MATERIAL_LAYER, 2, _layer_payload(str(layer)))
    for mesh in meshes:
        out += _mesh_chunk(mesh, len(nodes))
        if mesh.get("skin"):
            out += _skin_chunk(mesh, len(nodes))
    for part in motion:
        p = bytearray(MOTION_PART_PAYLOAD)
        p[0:NAME_BYTES] = _fixed(part.get("name", ""), NAME_BYTES)
        struct.pack_into("<3f", p, 40, *[float(x) for x in part.get("pos", (0, 0, 0))])
        struct.pack_into("<4f", p, 52, *[float(x) for x in list(part.get("rot", (0, 0, 0, 1)))[:4]])
        struct.pack_into("<3f", p, 68, *[float(x) for x in part.get("scale", (1, 1, 1))])
        out += _chunk(CHUNK_MOTION_PART, 1, bytes(p))
        if part.get("positions"):
            times = part.get("pos_times") or [k / 30.0 for k in range(len(part["positions"]))]
            out += chunk_track(len(part["positions"]), 16,
                               [(times[k] if k < len(times) else k / 30.0, v) for k, v in enumerate(part["positions"])])
        if part.get("rotations"):
            times = part.get("rot_times") or [k / 30.0 for k in range(len(part["rotations"]))]
            out += chunk_track(len(part["rotations"]), 20,
                               [(times[k] if k < len(times) else k / 30.0, q) for k, q in enumerate(part["rotations"])])
    return bytes(out)


def write_lma_file(path, model: dict) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(write_lma(model))
    return p


def read_lma_file(path) -> dict:
    return read_lma(Path(path).read_bytes())


# ── Model helpers ───────────────────────────────────────────────────────────────
def find_node(model: dict, name: str) -> int:
    low = name.lower()
    for i, n in enumerate(model.get("nodes", [])):
        if (n.get("name") or "").lower() == low:
            return i
    return -1


def triangle_count(model: dict) -> int:
    return sum(len(s.get("indices", [])) // 3 for m in model.get("meshes", []) for s in m.get("submeshes", []))


def vertex_count(model: dict) -> int:
    return sum(len(s.get("vertices", [])) for m in model.get("meshes", []) for s in m.get("submeshes", []))


def _mat_mul(a, b):
    return tuple(tuple(a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j] + a[i][3] * b[3][j]
                       for j in range(4)) for i in range(4))


def _mat_from_quat(q):
    x, y, z, w = q
    return ((1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0.0),
            (2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0.0),
            (2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0.0),
            (0.0, 0.0, 0.0, 1.0))


def _mat_from_srt(pos, rot, scale):
    sc = ((scale[0], 0, 0, 0), (0, scale[1], 0, 0), (0, 0, scale[2], 0), (0, 0, 0, 1))
    q = list(rot)[:4]
    l = math.sqrt(sum(float(c) * float(c) for c in q))
    q = [float(c) / l for c in q] if l > 1e-12 else [0.0, 0.0, 0.0, 1.0]
    tr = ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (float(pos[0]), float(pos[1]), float(pos[2]), 1.0))
    return _mat_mul(_mat_mul(sc, _mat_from_quat(q)), tr)


def node_world(model: dict):
    """Bind-pose model-space transform (row-vector) per node; returns (worlds, parent_index)."""
    nodes = model.get("nodes", [])
    index = {}
    for i, n in enumerate(nodes):
        key = (n.get("name") or "").lower()
        if key and key not in index:
            index[key] = i
    parents = []
    for i, n in enumerate(nodes):
        p = index.get((n.get("parent") or "").lower(), -1)
        parents.append(-1 if p == i else p)
    order, state = [], [0] * len(nodes)
    for start in range(len(nodes)):
        if state[start] == 2:
            continue
        stack = [(start, 0)]
        while stack:
            i, phase = stack.pop()
            if i < 0 or i >= len(nodes):
                continue
            if phase == 0:
                if state[i] == 2:
                    continue
                if state[i] == 1:
                    parents[i] = -1
                    state[i] = 2
                    order.append(i)
                    continue
                state[i] = 1
                stack.append((i, 1))
                p = parents[i]
                if p >= 0 and state[p] != 2:
                    stack.append((p, 0))
            else:
                if state[i] != 2:
                    state[i] = 2
                    order.append(i)
    worlds = [None] * len(nodes)
    for i in order:
        local = _mat_from_srt(nodes[i].get("pos", (0, 0, 0)), nodes[i].get("rot", (0, 0, 0, 1)),
                              nodes[i].get("scale", (1, 1, 1)))
        p = parents[i]
        worlds[i] = _mat_mul(local, worlds[p]) if p >= 0 and worlds[p] is not None else local
    for i in range(len(nodes)):
        if worlds[i] is None:
            worlds[i] = _mat_from_srt(nodes[i].get("pos", (0, 0, 0)), nodes[i].get("rot", (0, 0, 0, 1)),
                                      nodes[i].get("scale", (1, 1, 1)))
    return worlds, parents


# ── Validation ─────────────────────────────────────────────────────────────────
def validate_model(model: dict, profile: str = "weapon", tex_dirs=(), max_tris: int = 20000,
                   min_tris: int = 0, max_parts: int = 32, expect_material: bool = True,
                   require_sockets=("SF_B_root", "flame", "cartridge")) -> dict:
    """Static checks of a model or clip dict.

    profile: "weapon" (first-person gun: root/socket/pivot rules), "asset" (generic rigid or
    skinned model; sockets optional), "clip" (motion clip only).
    Returns {"ok": bool, "errors": [...], "warnings": [...], "stats": {...}, "info": {...}}.
    """
    errors, warnings, info = [], [], {}
    nodes = model.get("nodes", [])
    meshes = model.get("meshes", [])
    materials = model.get("materials", [])
    motion = model.get("motion", [])

    if profile == "clip" or (not nodes and not meshes and motion):
        return _validate_clip(model, errors, warnings, info)
    if not meshes:
        errors.append("model has no meshes")

    # Nodes.
    seen = {}
    for i, n in enumerate(nodes):
        name = n.get("name") or ""
        name_problems = valid_node_name(name)
        for p in name_problems:
            errors.append(f"node {i} '{name}': {p}")
        low = name.lower()
        if low in seen:
            errors.append(f"node {i} '{name}': duplicate node name (node {seen[low]})")
        else:
            seen[low] = i
        for k in ("pos", "rot", "scale"):
            if not all(math.isfinite(float(c)) for c in n.get(k, ())):
                errors.append(f"node {i} '{name}': non-finite {k}")
        rot = list(n.get("rot", (0, 0, 0, 1)))[:4]
        if abs(math.sqrt(sum(float(c) * float(c) for c in rot)) - 1.0) > 0.01:
            warnings.append(f"node {i} '{name}': rotation quaternion is not unit length")
    count = len(nodes)
    if count > MAX_BONES_LOADER:
        errors.append(f"{count} nodes: the game loader rejects rigs above {MAX_BONES_LOADER} nodes")
    elif count > MAX_BONES_SHADER:
        warnings.append(f"{count} nodes is above the {MAX_BONES_SHADER} bone matrices in the model shader (Bones[128])")
    worlds, parents = node_world(model)
    for i, n in enumerate(nodes):
        par = (n.get("parent") or "")
        if par and par.lower() not in seen:
            errors.append(f"node {i} '{n.get('name')}': parent '{par}' does not exist")
        elif par and seen.get(par.lower()) == i:
            errors.append(f"node {i} '{n.get('name')}': node is its own parent")
    info["node_world"] = {n.get("name", f"node{i}"): tuple(round(worlds[i][3][c], 4) for c in range(3))
                          for i, n in enumerate(nodes)}
    roots = [i for i, n in enumerate(nodes) if not (n.get("parent") or "")]
    info["roots"] = [nodes[i].get("name", "") for i in roots]

    # Materials.
    layer_names = []
    for i, mat in enumerate(materials):
        if not (mat.get("name") or ""):
            warnings.append(f"material {i} has an empty name")
        layers = mat.get("layers", [])
        if not layers:
            warnings.append(f"material {i} '{mat.get('name')}' has no texture layer (engine draws a white texture)")
        for l in layers:
            for p in texture_stem_ok(l):
                errors.append(f"material {i} layer '{l}': {p}")
        layer_names.append(layers[0] if layers else "")
    info["layers"] = layer_names

    used_mats = set()
    used_nodes = set()
    total_tris = total_verts = 0
    part_list = []
    all_pos_x = []
    all_pos = []
    bounds_lo = [float("inf")] * 3
    bounds_hi = [float("-inf")] * 3
    bad_normals = bad_uv = bad_finite = bad_winding = zero_area = 0
    uv_outside = 0
    for mi, mesh in enumerate(meshes):
        node_i = mesh.get("node", 0)
        if node_i < 0 or node_i >= len(nodes):
            errors.append(f"mesh {mi}: node index {node_i} out of range")
        else:
            used_nodes.add(node_i)
        subs = mesh.get("submeshes", [])
        if not subs:
            errors.append(f"mesh {mi}: no submeshes")
        tris_mesh = 0
        for si, sub in enumerate(subs):
            mat_i = sub.get("material", 0)
            if mat_i < 0 or mat_i >= len(materials):
                errors.append(f"mesh {mi} submesh {si}: material index {mat_i} out of range")
            else:
                used_mats.add(mat_i)
            idx = sub.get("indices", [])
            verts = sub.get("vertices", [])
            if len(idx) % 3:
                errors.append(f"mesh {mi} submesh {si}: index count {len(idx)} is not a multiple of 3")
            for i in idx:
                if i < 0 or i >= len(verts):
                    errors.append(f"mesh {mi} submesh {si}: index {i} out of range of {len(verts)} vertices")
                    break
            tris_mesh += len(idx) // 3
            for vi, v in enumerate(verts):
                p = v.get("pos", (0, 0, 0))
                nrm = v.get("normal", (0, 0, 0))
                uv = v.get("uv", (0, 0))
                if not all(math.isfinite(float(c)) for c in tuple(p) + tuple(nrm) + tuple(uv)):
                    bad_finite += 1
                    continue
                l = math.sqrt(nrm[0] ** 2 + nrm[1] ** 2 + nrm[2] ** 2)
                if l < 0.5 or l > 2.0:
                    bad_normals += 1
                if uv[0] < -1e-4 or uv[0] > 1.0001 or uv[1] < -1e-4 or uv[1] > 1.0001:
                    uv_outside += 1
                all_pos_x.append(p[0])
                all_pos.append(p)
                for c in range(3):
                    bounds_lo[c] = min(bounds_lo[c], p[c])
                    bounds_hi[c] = max(bounds_hi[c], p[c])
            for t in range(0, len(idx) - 2, 3):
                a, b, c = idx[t], idx[t + 1], idx[t + 2]
                if max(a, b, c) >= len(verts):
                    continue
                pa, pb, pc = verts[a]["pos"], verts[b]["pos"], verts[c]["pos"]
                e1 = (pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2])
                e2 = (pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2])
                gn = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
                gl = math.sqrt(sum(x * x for x in gn))
                if gl < 1e-9:
                    zero_area += 1
                    continue
                avg = [verts[a]["normal"][k] + verts[b]["normal"][k] + verts[c]["normal"][k] for k in range(3)]
                dot = (avg[0] * gn[0] + avg[1] * gn[1] + avg[2] * gn[2]) / (gl * 3.0)
                if dot < 0.0:
                    bad_winding += 1
        tris_total_this = tris_mesh
        total_tris += tris_mesh
        total_verts += sum(len(s.get("vertices", [])) for s in subs)
        node_name = nodes[node_i].get("name", f"node{node_i}") if 0 <= node_i < len(nodes) else f"node{node_i}"
        part_list.append({"object": f"{node_name} (mesh {mi})", "node": node_name, "node_index": node_i,
                          "triangles": tris_mesh, "submeshes": len(subs)})
        # Skin checks.
        skin = mesh.get("skin")
        if skin:
            if len(skin) != mesh.get("original_vertices", 0):
                errors.append(f"mesh {mi}: skin has {len(skin)} entries, original_vertices is {mesh.get('original_vertices')}")
            for k, infl in enumerate(skin):
                if not infl or len(infl) > MAX_INFLUENCES:
                    errors.append(f"mesh {mi}: skin vertex {k} has {len(infl)} influences (must be 1..{MAX_INFLUENCES})")
                    break
                total = sum(w for _, w in infl)
                if abs(total - 1.0) > 0.02:
                    warnings.append(f"mesh {mi}: skin vertex {k} weights sum to {total:.3f}")
                for bone, _w in infl:
                    if bone < 0 or bone >= len(nodes):
                        errors.append(f"mesh {mi}: skin vertex {k} points at missing node {bone}")
                        break
            for sub in subs:
                for v in sub.get("vertices", []):
                    if v.get("original", -1) < 0 or v.get("original", -1) >= len(skin):
                        errors.append(f"mesh {mi}: vertex original id {v.get('original')} outside the skin table")
                        break
    if len(meshes) > max_parts:
        warnings.append(f"{len(meshes)} parts (meshes); the budget is {max_parts}")
    if total_tris > max_tris:
        errors.append(f"triangle budget exceeded: {total_tris} > {max_tris}")
    elif min_tris and total_tris < min_tris:
        errors.append(f"triangle budget underrun: {total_tris} < {min_tris}")
    if bad_finite:
        errors.append(f"{bad_finite} vertices have non-finite position/normal/UV")
    if bad_normals:
        errors.append(f"{bad_normals} vertices have a zero, non-unit or non-finite normal")
    if bad_winding:
        errors.append(f"{bad_winding} triangles wind against their vertex normals (inverted faces)")
    if zero_area:
        warnings.append(f"{zero_area} zero-area triangles")
    if uv_outside:
        warnings.append(f"{uv_outside} vertices have UVs outside 0..1 (fine for tiling textures, not for atlases)")
    if used_nodes and len(used_nodes) < len(nodes):
        unused = sorted(set(nodes[i].get("name", f"node{i}") for i in range(len(nodes))) -
                        set(nodes[i].get("name", "") for i in used_nodes))
        if profile != "weapon":
            info["nodes_without_mesh"] = unused

    # Texture references and image checks.
    tex_info = []
    seen_stem = set()
    for l in layer_names:
        if not l or l in seen_stem:
            continue
        seen_stem.add(l)
        found = resolve_texture(l, tex_dirs) if tex_dirs else None
        entry = {"stem": l, "file": str(found) if found else None}
        if expect_material and tex_dirs:
            if found is None:
                errors.append(f"texture for layer '{l}' not found in {[str(d) for d in tex_dirs if d]} "
                              f"(tried {', '.join(TEXTURE_EXTS)})")
            else:
                entry.update(_image_facts(found, errors, warnings, l))
        elif expect_material and not l:
            errors.append("a used material has no texture layer")
        tex_info.append(entry)
    used_layers = [layer_names[i] if i < len(layer_names) else "" for i in sorted(used_mats)]
    if expect_material and any(not l for l in used_layers):
        errors.append("a used material has no texture layer; the engine draws it white")
    info["textures"] = tex_info

    # Weapon profile checks.
    if profile == "weapon":
        for name in require_sockets:
            if find_node(model, name) < 0:
                errors.append(f"required node '{name}' is missing")
        root_i = find_node(model, "SF_B_root")
        if root_i < 0:
            errors.append("weapon needs a root node named 'SF_B_root' (engine grip socket)")
        else:
            rw = worlds[root_i][3]
            if abs(rw[0]) + abs(rw[1]) + abs(rw[2]) > 1e-3:
                errors.append(f"SF_B_root must sit at (0,0,0); it is at ({rw[0]:.3f},{rw[1]:.3f},{rw[2]:.3f})")
            if roots and nodes[roots[0]].get("name", "").lower() != "sf_b_root":
                errors.append(f"SF_B_root must be the first root node; the first root is '{nodes[roots[0]].get('name')}'")
            for i, n in enumerate(nodes):
                if i != root_i and (n.get("parent") or "").lower() != "sf_b_root":
                    if n.get("parent"):
                        warnings.append(f"node '{n.get('name')}' hangs from '{n.get('parent')}', not SF_B_root")
        flame_i = find_node(model, "flame")
        cart_i = find_node(model, "cartridge")
        fx = max(all_pos_x) if all_pos_x else 0.0
        xmin = min(all_pos_x) if all_pos_x else 0.0
        if flame_i >= 0 and all_pos:
            fp = worlds[flame_i][3]
            info["flame"] = tuple(round(fp[c], 4) for c in range(3))
            if all_pos and fp[0] < xmax_pos(all_pos_x) - max(1.0, 0.02 * (xmax_pos(all_pos_x) - xmin)):
                errors.append(f"flame node x={fp[0]:.3f} is behind the muzzle (front-most geometry x={fx:.3f})")
            if cart_i >= 0:
                cp = worlds[cart_i][3]
                info["cartridge"] = tuple(round(cp[c], 4) for c in range(3))
                if cp[0] >= fp[0]:
                    errors.append(f"cartridge x={cp[0]:.3f} is not behind flame x={fp[0]:.3f}")
                if cp[2] > 1e-6:
                    warnings.append(f"cartridge z={cp[2]:.3f} is on +Z; -Z is the shooter's right in the file frame "
                                    f"(file +Z is the shooter's left)")
        if all_pos:
            size = [bounds_hi[c] - bounds_lo[c] for c in range(3)]
            info["bounds_file_units"] = {"lo": [round(x, 3) for x in bounds_lo], "hi": [round(x, 3) for x in bounds_hi],
                                         "size": [round(x, 3) for x in size],
                                         "length_cm": round(size[0] * 0.233, 2)}

    stats = {"nodes": len(nodes), "parts": len(meshes), "materials": len(materials),
             "triangles": total_tris, "vertices": total_verts,
             "submeshes": sum(len(m.get("submeshes", [])) for m in meshes)}
    info["parts"] = part_list
    return {"ok": not errors, "errors": errors, "warnings": warnings, "stats": stats, "info": info}


def xmax_pos(xs):
    return max(xs) if xs else 0.0


def _validate_clip(model, errors, warnings, info):
    motion = model.get("motion", [])
    if not motion:
        errors.append("clip has no motion parts")
    names = set()
    keys = 0
    total = 0.0
    for i, part in enumerate(motion):
        name = part.get("name") or ""
        for p in valid_node_name(name):
            errors.append(f"motion part {i} '{name}': {p}")
        if name.lower() in names:
            errors.append(f"motion part {i} '{name}': duplicate part name")
        names.add(name.lower())
        for k in ("pos", "rot", "scale"):
            if not all(math.isfinite(float(c)) for c in part.get(k, ())):
                errors.append(f"motion part {i} '{name}': non-finite {k}")
        if not part.get("positions") and not part.get("rotations"):
            warnings.append(f"motion part '{name}' has no tracks (static pose only)")
        for times in (part.get("pos_times", []), part.get("rot_times", [])):
            if times and any(t < 0 for t in times):
                errors.append(f"motion part {i} '{name}': a negative key time")
            if any(times[i] > times[i + 1] for i in range(len(times) - 1)):
                errors.append(f"motion part {i} '{name}': times are not sorted")
            if times:
                total = max(total, max(times))
        for q in part.get("rotations", []):
            l = math.sqrt(sum(c * c for c in q[:4]))
            if abs(l - 1.0) > 0.01:
                errors.append(f"motion part '{name}': a non-unit rotation key")
                break
        keys += len(part.get("positions", [])) + len(part.get("rotations", []))
    info["duration_s"] = round(total, 4)
    info["frames_at_30fps"] = int(round(total * 30)) + 1
    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "stats": {"motion_parts": len(motion), "keys": keys}, "info": info}


def _image_facts(path: Path, errors, warnings, stem):
    """Header-level texture checks without third-party modules (PNG and JPEG mostly)."""
    out = {"bytes": path.stat().st_size, "ext": path.suffix.lower()}
    try:
        head = path.read_bytes()[:64 * 1024]
    except OSError as exc:
        errors.append(f"texture '{stem}': cannot read {path}: {exc}")
        return out
    if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 33 and head[12:16] == b"IHDR":
        w, h = struct.unpack(">II", head[16:24])
        bit_depth, color_type = head[24], head[25]
        out.update({"format": "png", "width": w, "height": h, "bit_depth": bit_depth, "color_type": color_type})
    elif head[:2] == b"\xff\xd8":
        out["format"] = "jpeg"
        w = h = 0
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            marker = head[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                break
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = struct.unpack(">H", head[i + 2:i + 4])[0]
            i += 2 + seg
        out.update({"width": w, "height": h})
    elif head[:4] == b"DDS ":
        out["format"] = "dds"
        if len(head) >= 20:
            h, w = struct.unpack("<II", head[12:20])
            out.update({"width": w, "height": h})
    elif head[:2] == b"BM":
        out["format"] = "bmp"
        if len(head) >= 26:
            w, h = struct.unpack("<ii", head[18:26])
            out.update({"width": abs(w), "height": abs(h)})
    else:
        out["format"] = "tga-or-unknown"
        if len(head) >= 18:
            w, h = struct.unpack("<HH", head[12:16])
            out.update({"width": w, "height": h})
    w, h = out.get("width", 0), out.get("height", 0)
    if w and h:
        if w & (w - 1) or h & (h - 1):
            warnings.append(f"texture '{stem}' is {w}x{h}: not a power of two (fine for D3D11, unusual for this game's assets)")
        if w > 2048 or h > 2048:
            warnings.append(f"texture '{stem}' is {w}x{h}: above 2048 px, larger than any shipped weapon atlas")
        if w < 16 or h < 16:
            warnings.append(f"texture '{stem}' is only {w}x{h}")
    if out.get("format") == "png" and out.get("color_type") == 2:
        out["opaque"] = True
    return out
