"""Shipped texture and prop catalogues, unit/height constants and shared mesh helpers."""
from __future__ import annotations

import math

VERSION = "1.0"
SF_PER_M = 200.0          # Soldier Front file units per metre (1 unit = 0.5 cm)
CM_PER_M = 100.0
ROAD_LIFT = 0.16          # metres a road slab sits above the terrain (matches collision slab)
FLOOR_LIFT = 0.18         # metres a building floor slab sits above the terrain
ROAD_BLEND = 12.0         # metres over which the terrain flattens to a road
SECTOR_NAME = "SECTOR_01"

# ── The shipped texture catalogue ───────────────────────────────────────────────
# name -> (path as the .msf writes it, footstep sound id, metres per texture repeat)
# Sound ids (Shared/SF/Level.hpp SoundMaterial): 0 soil, 1 metal, 2 grass, 3 water, 4 rock,
# 5 wood, 6 snow, 7 mud, 8 concrete, 9 glass, 12 sand.
MATERIALS = {
    # ground
    "grass":      (r"Texture\SF_M_Ground\ac_w_grass_01.jpg", 2, 8.0),
    "grass2":     (r"Texture\SF_M_Ground\mountgrass.jpg", 2, 10.0),
    "dirt":       (r"Texture\SF_M_Ground\desert01.jpg", 0, 8.0),
    "dirt2":      (r"Texture\SF_M_Ground\desert02.jpg", 0, 8.0),
    "sand":       (r"Texture\SF_M_Ground\desert03.jpg", 12, 8.0),
    "soil":       (r"Texture\SF_M_Floor\desertfloor01.jpg", 0, 6.0),
    "concrete":   (r"Texture\SF_M_Ground\concrete01.jpg", 8, 7.0),
    "concrete2":  (r"Texture\SF_M_Ground\concrete02.jpg", 8, 7.0),
    "pavement":   (r"Texture\SF_M_Road\concreat01.jpg", 8, 7.0),
    "road":       (r"Texture\SF_M_Road\asphalt01.jpg", 8, 10.0),
    "road2":      (r"Texture\SF_M_Road\road01.jpg", 8, 10.0),
    "water":      (r"Texture\SF_M_ETC\water.tga", 3, 14.0),
    # walls
    "wall_concrete":  (r"Texture\SF_M_Wall\cncrwall.jpg", 8, 5.0),
    "wall_concrete2": (r"Texture\SF_M_Wall\conwall.jpg", 8, 5.0),
    "wall_brick":     (r"Texture\SF_M_Wall\brick01.jpg", 8, 4.0),
    "wall_brick2":    (r"Texture\SF_M_Wall\brick02.jpg", 8, 4.0),
    "wall_metal":     (r"Texture\SF_M_Wall\metalwall.jpg", 1, 5.0),
    "wall_metal2":    (r"Texture\SF_M_Wall\desertmetal01.jpg", 1, 5.0),
    "wall_wood":      (r"Texture\SF_M_Wall\sf_m_sni_wood_01.jpg", 5, 4.0),
    "wall_tower":     (r"Texture\SF_M_Wall\tower_wall_02.jpg", 8, 6.0),
    "wall_tower2":    (r"Texture\SF_M_Wall\tower_wall_03.jpg", 8, 6.0),
    "wall_harbor":    (r"Texture\SF_M_Wall\habor_metal_02.jpg", 1, 5.0),
    # roofs / ceilings
    "roof_flat":   (r"Texture\SF_M_Roof\roof03.jpg", 8, 6.0),
    "roof_flat2":  (r"Texture\SF_M_Roof\roof.jpg", 8, 6.0),
    "roof_metal":  (r"Texture\SF_M_Roof\harbor_roof_03.jpg", 1, 6.0),
    "roof_wood":   (r"Texture\SF_M_Roof\village_roof_02.jpg", 5, 5.0),
    "roof_tower":  (r"Texture\SF_M_Roof\tower_roof_01.jpg", 8, 5.0),
    # floors
    "floor_concrete": (r"Texture\SF_M_Floor\cncr01.jpg", 8, 5.0),
    "floor_desert":   (r"Texture\SF_M_Floor\desertfloor01.jpg", 8, 5.0),
    "floor_wood":     (r"Texture\SF_M_Floor\woodfloor.jpg", 5, 4.0),
    "floor_metal":    (r"Texture\SF_M_Floor\metalfloor.jpg", 1, 5.0),
    "pier_wood":      (r"Texture\SF_M_Floor\pirate_wood_n_03.dds", 5, 5.0),
    # cover / crates / containers
    "cover_container": (r"Texture\SF_M_Object\SF_O_Container\sf_o_container01.jpg", 1, 3.0),
    "cover_container2": (r"Texture\SF_M_Object\SF_O_Container\sf_o_container03.jpg", 1, 3.0),
    "cover_metal":     (r"Texture\SF_M_Wall\sf_m_snimetal_01.jpg", 1, 4.0),
    "cover_wood":      (r"Texture\SF_M_ETC\wood04.jpg", 5, 3.0),
}

# Placed prop catalogue: name -> (metres to lift the prop origin so its mesh sits on the ground,
# nominal footprint metres for layout checks).  Values measured from the shipped .val meshes.
PROPS = {
    "tree_01":         (2.62, 4.0),
    "tree_02":         (2.14, 3.2),
    "tree_03":         (2.43, 3.4),
    "harbortree_01":   (0.15, 3.0),
    "sentree_01":      (0.00, 1.0),
    "streetlight_01":  (0.00, 1.0),
    "drum_01":         (0.00, 1.2),
    "container_02":    (1.50, 6.0),
    "villbox_01":      (0.71, 1.5),
    "rock_05":         (1.35, 1.8),
    "truck_01":        (1.89, 8.4),
    "armoredcar_01":   (2.00, 8.5),
    "bench_01":        (0.57, 2.3),
    "fluidtank_01":    (1.29, 2.6),
    "weaponbox_03":    (0.00, 2.4),
    "horrorbox_01":    (0.19, 1.6),
}

SKY_FACES = ("right.bmp", "left.bmp", "top.bmp", "bottom.bmp", "back.bmp", "front.bmp")


def smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def rect_mask(x, z, cx, cz, w, d, blend):
    """1 inside the rectangle, fading to 0 over `blend` metres outside it."""
    dx = max(0.0, abs(x - cx) - w * 0.5)
    dz = max(0.0, abs(z - cz) - d * 0.5)
    dist = math.hypot(dx, dz)
    if blend <= 0:
        return 1.0 if dist <= 0 else 0.0
    return 1.0 - smoothstep(dist / blend)


def point_in_rect(x, z, cx, cz, w, d):
    return abs(x - cx) <= w * 0.5 and abs(z - cz) <= d * 0.5


# ── Little geometry helpers (metres; mesh vertices carry SF units) ─────────────
class RenderMesh:
    """render triangles in metres, grouped later into sectors and per-material batches."""

    def __init__(self):
        self.tris = []        # (mat, (p,n,uv), (p,n,uv), (p,n,uv))

    def add_tri(self, mat, a, b, c, n, uvs=None):
        uv = uvs or ((0.0, 0.0), (0.0, 0.0), (0.0, 0.0))
        self.tris.append((mat, (a, n, uv[0]), (b, n, uv[1]), (c, n, uv[2])))

    def add_quad(self, mat, a, b, c, d, n, uvs=None):
        uv = uvs or ((0, 0), (0, 0), (0, 0), (0, 0))
        self.add_tri(mat, a, b, c, n, (uv[0], uv[1], uv[2]))
        self.add_tri(mat, a, c, d, n, (uv[0], uv[2], uv[3]))

    def triangle_count(self):
        return len(self.tris)


class CollisionMesh:
    """Collision triangles with shared vertices (16-bit indices: keep under 65536 vertices)."""

    def __init__(self):
        self.verts = []       # (x, y, z) SF units
        self.tris = []        # (i0, i1, i2, (nx, ny, nz))
        self._lookup = {}

    def _v(self, p):
        key = (round(p[0] * 4.0), round(p[1] * 4.0), round(p[2] * 4.0))
        i = self._lookup.get(key)
        if i is None:
            i = len(self.verts)
            self._lookup[key] = i
            self.verts.append(p)
        return i

    def add_tri(self, a, b, c, n):
        self.tris.append((self._v(a), self._v(b), self._v(c), n))

    def add_quad(self, a, b, c, d, n):
        self.add_tri(a, b, c, n)
        self.add_tri(a, c, d, n)

    def triangle_count(self):
        return len(self.tris)


def sf(v):
    return v * SF_PER_M


def sf3(p):
    return (p[0] * SF_PER_M, p[1] * SF_PER_M, p[2] * SF_PER_M)


def rot_xz(lx, lz, yaw_deg):
    """Rotate a local (x, z) offset about +Y by yaw (engine yaw: 0 faces +Z, grows right)."""
    a = math.radians(yaw_deg)
    c, s = math.cos(a), math.sin(a)
    # engine forward (+Z local) -> (sin a, 0, cos a);   right (+X local) -> (cos a, 0, -sin a)
    return (lx * c + lz * s, -lx * s + lz * c)


def dist_point_segment(px, pz, ax, az, bx, bz):
    dx, dz = bx - ax, bz - az
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 <= 1e-9 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / L2))
    return math.hypot(px - (ax + dx * t), pz - (az + dz * t))


def face_normal(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    L = math.sqrt(nx * nx + ny * ny + nz * nz)
    if L < 1e-9:
        return (0.0, 1.0, 0.0)
    return (nx / L, ny / L, nz / L)


def up_normal(a, b, c):
    n = face_normal(a, b, c)
    if n[1] < 0:
        n = (-n[0], -n[1], -n[2])
    return n
