"""Writers and readers for the shipped Soldier Front formats: .map geometry, .msf materials,
.cft collision, .wld props/sky/sun, .xml world script and the .sff area archive."""
from __future__ import annotations

import math
import struct

from .catalog import MATERIALS, SECTOR_NAME, SKY_FACES, face_normal, sf

def pad_name(text, size):
    raw = text.encode("ascii", "replace")[:size - 1]
    return raw + b"\0" * (size - len(raw))


def write_msf(mats_used):
    lines = ["[Version] :  6", f"[Mapping Source Count] :  {len(mats_used)}"]
    for name in mats_used:
        path, sound, _tile = MATERIALS[name]
        lines.append(f"{path}  {sound}")
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def sector_grid_for(builder):
    """Sector split: each sector holds < 65536 vertices (16-bit indices), as in the shipped maps."""
    nsx = max(1, int(math.ceil(builder.W / 420.0 - 1e-9)))
    nsz = max(1, int(math.ceil(builder.D / 420.0 - 1e-9)))
    return nsx, nsz


def write_map_file(builder):
    """sf_m_<id>.map: sectors split on a grid, per-material index groups, 40-byte vertices."""
    # material table order = builder.mats_used
    mat_index = {name: i for i, name in enumerate(builder.mats_used)}
    nsx, nsz = sector_grid_for(builder)
    nsec = nsx * nsz
    sec_tris = [[] for _ in range(nsec)]
    for tri in builder.render.tris:
        cx = (tri[1][0][0] + tri[2][0][0] + tri[3][0][0]) / 3.0
        cz = (tri[1][0][2] + tri[2][0][2] + tri[3][0][2]) / 3.0
        ix = min(nsx - 1, max(0, int((cx + builder.hx) / builder.W * nsx)))
        iz = min(nsz - 1, max(0, int((cz + builder.hz) / builder.D * nsz)))
        sec_tris[iz * nsx + ix].append(tri)
    out = bytearray()
    out += struct.pack("<3I", 6, 1, nsec)        # version 6, type 1, sector count
    for s in range(nsec):
        out += pad_name(f"SECTOR_{s + 1:02d}", 256)
        out += b"\0" * 16                        # sector header (unused)
        out += struct.pack("<I", 0)              # sector records
        out += struct.pack("<I", 0)              # lightmaps (none: sun + ambient light it)
    out += struct.pack("<I", 0)                  # portals
    for s in range(nsec):
        all_verts = []
        groups = []
        by_mat = {}
        for tri in sec_tris[s]:
            by_mat.setdefault(tri[0], []).append(tri)
        for name in builder.mats_used:
            tris = by_mat.get(name)
            if not tris:
                continue
            base = len(all_verts)
            idxs = []
            normals = []
            for tri in tris:
                for (p, n, uv) in tri[1:]:
                    # triangle positions are already in SF units (the builder calls sf3 on every point)
                    all_verts.append((p[0], p[1], p[2], n[0], n[1], n[2], uv[0], uv[1]))
                    idxs.append(base)
                    base += 1
                normals.append(face_normal(tri[1][0], tri[2][0], tri[3][0]))
            groups.append((mat_index[name], idxs, normals))
        if len(all_verts) > 65535:
            raise SystemExit(f"map {builder.id}: sector {s + 1} has {len(all_verts)} vertices (limit 65535)")
        out += struct.pack("<I", len(all_verts))
        for (x, y, z, nx, ny, nz, u, v) in all_verts:
            out += struct.pack("<10f", x, y, z, nx, ny, nz, u, v, 0.0, 0.0)
        out += struct.pack("<I", len(groups))
        for (mi, idxs, normals) in groups:
            out += struct.pack("<2I", mi, len(idxs))
            out += struct.pack(f"<{len(idxs)}H", *idxs)
            out += struct.pack("<I", len(normals))
            for n in normals:
                out += struct.pack("<3f", *n)
    return bytes(out)


def write_cft(builder):
    """sf_m_<id>_c.cft: version 6, one collision mesh."""
    col = builder.collision
    if len(col.verts) > 65535:
        raise SystemExit(f"map {builder.id}: collision mesh has {len(col.verts)} vertices (limit 65535)")
    out = bytearray()
    out += struct.pack("<2I", 6, 1)
    out += pad_name("collision", 256)
    out += b"\0" * 12
    out += struct.pack("<I", len(col.verts))
    for (x, y, z) in col.verts:
        out += struct.pack("<3f", x, y, z)
    out += struct.pack("<I", len(col.tris) * 3)
    for (i0, i1, i2, _n) in col.tris:
        out += struct.pack("<3H", i0, i1, i2)
    out += struct.pack("<I", len(col.tris))
    for (_i0, _i1, _i2, n) in col.tris:
        out += struct.pack("<3f", *n)
    return bytes(out)


def write_wld(builder):
    """world/sf_m_<id>.wld: version 15, one sector, placed props, sky, one directional sun."""
    names = []
    name_index = {}
    for (name, *_rest) in builder.props:
        if name not in name_index:
            name_index[name] = len(names)
            names.append(name)
    out = bytearray()
    out += struct.pack("<B", 15)
    out += pad_name(f"SF_M_{builder.id}.msf", 256)
    out += struct.pack("<I", len(names))
    for n in names:
        out += pad_name(n, 256)
    out += struct.pack("<I", 1)                  # one sector
    out += pad_name(SECTOR_NAME, 100)
    # objects
    out += struct.pack("<I", len(builder.props))
    sun = builder.src.get("sun", {})
    for (name, x, y, z, yaw, scale) in builder.props:
        a = math.radians(yaw)
        c, s = math.cos(a), math.sin(a)
        # row-vector rotation: local +Z -> (sin a, 0, cos a), local +X -> (cos a, 0, -sin a)
        world = [
            c * scale, 0.0, -s * scale, 0.0,
            0.0, scale, 0.0, 0.0,
            s * scale, 0.0, c * scale, 0.0,
            sf(x), sf(y), sf(z), 1.0,
        ]
        rec = bytearray()
        rec += struct.pack("<3f", sf(x), sf(y), sf(z))
        rec += struct.pack("<3f", scale, scale, scale)
        rec += struct.pack("<3f", 0.0, a, 0.0)
        rec += struct.pack("<16f", *world)
        rec += struct.pack("<3f", sf(x) + 300.0, sf(y) + 300.0, sf(z) + 300.0)   # bounds max
        rec += struct.pack("<3f", sf(x) - 300.0, sf(y) - 300.0, sf(z) - 300.0)   # bounds min
        rec += struct.pack("<I", name_index[name])
        assert len(rec) == 128, len(rec)
        out += rec
    out += struct.pack("<I", 0)                  # secondary records
    out += struct.pack("<I", 0)                  # index group 0
    out += struct.pack("<I", 0xFFFFFFFF)         # index group 1: absent
    out += struct.pack("<I", 0)                  # index group 2
    out += struct.pack("<I", 0)                  # object paths
    nm = f"sf_m_{builder.id}".encode("ascii")
    out += struct.pack("<I", len(nm)) + nm
    # sky
    sky = builder.src.get("sky", "morning")
    out += struct.pack("<I", 1)
    for face in SKY_FACES:
        out += pad_name(f"{sky}\\{face}", 256)
    # one environment block: one directional light = the map's sun
    env = bytearray(0x1458)
    d = sun.get("dir", [-0.35, -0.85, 0.4])
    col = sun.get("colour", [0.80, 0.76, 0.68])
    L = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2) or 1.0
    d = [d[0] / L, d[1] / L, d[2] / L]
    struct.pack_into("<I", env, 0, 1)
    struct.pack_into("<I", env, 4, 3)            # D3DLIGHT_DIRECTIONAL
    struct.pack_into("<4f", env, 8, col[0], col[1], col[2], 1.0)   # diffuse
    struct.pack_into("<4f", env, 24, 0.0, 0.0, 0.0, 0.0)           # specular
    struct.pack_into("<4f", env, 40, 0.0, 0.0, 0.0, 0.0)           # ambient
    struct.pack_into("<3f", env, 56, 0.0, 0.0, 0.0)                # position
    struct.pack_into("<3f", env, 68, d[0], d[1], d[2])             # direction
    struct.pack_into("<f", env, 80, 0.0)                           # range
    struct.pack_into("<f", env, 84, 0.0)                           # falloff
    out += env
    out += b"\0" * 16
    return bytes(out)


def xml_escape(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def write_worldscript(builder, spawns):
    """sf_m_<id>.xml: the gameplay layer the loader reads (spawns, bomb sites, labels)."""
    L = ['<?xml version="1.0" encoding="utf-8"?>', "<SFWorldScript>"]
    L.append(f"\t<ObjectiveType>{xml_escape(builder.src.get('objective', 'Deathmatch'))}</ObjectiveType>")
    L.append(f"\t<WorldFileName>SF_M_{builder.id}.wld</WorldFileName>")
    L.append(f"\t<LoadImage></LoadImage>")

    def spawn_block(tag, pts):
        L.append(f"\t<{tag}>")
        for (x, z, yaw) in pts:
            y = builder.height(x, z)
            if builder.collision_floor_at is not None:
                pass
            # world script Angle is measured from +X counter-clockwise (sf_angle_to_yaw);
            # engine yaw 0 faces +Z: Angle = yaw - 90.
            ang = (yaw - 90.0) % 360.0
            L.append(
                f'\t\t<SpawnData SectorName="{SECTOR_NAME}" X="{sf(x):.2f}" Y="{sf(y):.2f}" Z="{sf(z):.2f}" Angle="{ang:.2f}"/>')
        L.append(f"\t</{tag}>")

    spawn_block("SpawnPersonal", spawns["personal"])
    spawn_block("SpawnTeam_Red", spawns["red"])
    spawn_block("SpawnTeam_Blue", spawns["blue"])
    objs = builder.src.get("objectives", [])
    if objs:
        L.append("\t<MissionObjectInfo>")
        for o in objs:
            x, z = o["x"], o["z"]
            y = o.get("y", builder.height(x, z))
            L.append(
                f'\t\t<MissionObjectData Type="{xml_escape(o.get("type", "Bomb"))}" '
                f'FileName="{xml_escape(o.get("file", "Bomb_01.osf"))}" SectorName="{SECTOR_NAME}" '
                f'PosX="{sf(x):.2f}" PosY="{sf(y):.2f}" PosZ="{sf(z):.2f}" '
                f'AngleX="0.00" AngleY="0.00" AngleZ="0.00"/>')
        L.append("\t</MissionObjectInfo>")
    zones = builder.src.get("zones", [])
    if zones:
        L.append("\t<EvacuationInfo>")
        for zn in zones:
            x, z = zn["x"], zn["z"]
            y = zn.get("y", builder.height(x, z))
            L.append(
                f'\t\t<EvacuationData Team="{xml_escape(zn.get("team", "RED"))}" PosX="{sf(x):.2f}" '
                f'PosY="{sf(y):.2f}" PosZ="{sf(z):.2f}" Radius="{sf(zn.get("radius", 15.0)):.2f}"/>')
        L.append("\t</EvacuationInfo>")
    L.append("\t<SectorInfo>")
    L.append(f'\t\t<SectorInfoData SectorName="{SECTOR_NAME}" EngInfo="{xml_escape(builder.title)}" '
             f'LocalizeInfo="{xml_escape(builder.title)}"/>')
    L.append("\t</SectorInfo>")
    L.append("</SFWorldScript>")
    return ("\r\n".join(L) + "\r\n").encode("utf-8")


# ── Archive (.sff) writer ──────────────────────────────────────────────────────
def build_sff(entries):
    """entries: [(name, bytes)] -> complete .sff archive (same layout as the shipped ones)."""
    count = len(entries)
    table = bytearray()
    payload = bytearray()
    for name, blob in entries:
        raw = name.replace("/", "\\").encode("ascii")
        if len(raw) > 127:
            raise ValueError(f"archive name too long: {name}")
        table += raw + b"\0" + b"\xCC" * (127 - len(raw))
        table += struct.pack("<II", len(payload), len(blob))
        payload += blob
    out = bytearray(struct.pack("<I", count))
    out += table
    out += payload
    return bytes(out)


def read_sff(data):
    count = struct.unpack_from("<I", data, 0)[0]
    base = 4 + 136 * count
    out = []
    for i in range(count):
        at = 4 + i * 136
        name = data[at:at + 128].split(b"\0", 1)[0].decode("cp949", "replace")
        off, size = struct.unpack_from("<II", data, at + 128)
        out.append((name, data[base + off: base + off + size]))
    return out
