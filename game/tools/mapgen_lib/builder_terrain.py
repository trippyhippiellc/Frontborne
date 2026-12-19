"""MapBuilder base: source fields, terrain height, ground materials, obstacle tests, box/slab primitives."""
from __future__ import annotations

import math

from .catalog import (MATERIALS, PROPS, ROAD_BLEND, ROAD_LIFT, CollisionMesh, RenderMesh, rot_xz,
                      rect_mask, point_in_rect, sf, sf3, smoothstep, dist_point_segment)

def landmark_footprint(lm):
    """(width, depth) in local metres that a landmark occupies, for scatter/spawn avoidance."""
    kind = lm.get("type", "silo")
    if kind == "silo":
        s = float(lm.get("w", 5.0)) + 1.0
        return (s, s)
    if kind == "water_tower":
        s = float(lm.get("w", 7.0)) + 1.0
        return (s, s)
    if kind == "watchtower":
        return (4.6, 4.6)
    if kind == "crane":
        return (7.0, 4.0)
    if kind == "flare_stack":
        return (4.8, 4.8)
    if kind == "pipe_rack":
        return (float(lm.get("len", 24.0)) + 1.0, 3.0)
    if kind == "gate":
        return (float(lm.get("w", 9.0)) + 1.5, 2.4)
    if kind == "container_stack":
        cols, rows = int(lm.get("cols", 3)), int(lm.get("rows", 2))
        return (cols * (float(lm.get("w", 6.0)) + 0.3) + 0.6, rows * (float(lm.get("d", 2.6)) + 0.3) + 0.6)
    return (4.0, 4.0)


class MapBuilderTerrain:
    def __init__(self, src, base_dir):
        self.src = src
        self.base_dir = base_dir
        self.id = src["id"]
        self.title = src.get("title", self.id.replace("_", " ").title())
        self.W, self.D = float(src["size"][0]), float(src["size"][1])
        self.hx, self.hz = self.W * 0.5, self.D * 0.5
        self.grid = float(src.get("grid", 8.0))
        self.background = src.get("background", "grass")
        self.hills = src.get("hills", [])
        self.waters = src.get("water", [])
        self.areas = src.get("areas", [])
        self.patches = src.get("patches", [])
        self.buildings = src.get("buildings", [])
        self.walls = src.get("walls", [])
        self.covers = src.get("cover", [])
        self.landmarks = src.get("landmarks", [])
        self.landmark_rects = []
        for lm in self.landmarks:
            lw, ld = landmark_footprint(lm)
            self.landmark_rects.append((lm["x"], lm["z"], lw, ld, lm.get("yaw", 0.0)))
        self.roads = src.get("roads", [])
        self.render = RenderMesh()
        self.collision = CollisionMesh()
        self.props = []       # placed props: (name, x, y, z, yaw, scale)
        self.prop_pts = []    # (x, z, radius) for spawn avoidance
        self.warnings = []
        self.mats_used = []
        self._prep_roads()

    # ── materials ────────────────────────────────────────────────────────────
    def mat(self, name):
        if name not in MATERIALS:
            raise KeyError(f"map {self.id}: unknown material '{name}' (see MATERIALS in mapgen.py)")
        if name not in self.mats_used:
            self.mats_used.append(name)
        return MATERIALS[name]

    def tile(self, name):
        return self.mat(name)[2]

    # ── terrain height (natural + water + area pads + road corridor) ─────────
    def height_land(self, x, z):
        """Terrain without the road flattening (hills, water basins, area pads)."""
        y = 0.0
        for h in self.hills:
            dx, dz = x - h["x"], z - h["z"]
            rr = h["r"]
            y += h.get("h", 10.0) * math.exp(-(dx * dx + dz * dz) / (rr * rr))
        for w in self.waters:
            m = rect_mask(x, z, w["x"], w["z"], w["w"], w["d"], w.get("blend", 20.0))
            if m > 0:
                y += ((w.get("level", 0.0) - w.get("depth", 1.6)) - y) * m
        for a in self.areas:
            if "y" not in a:
                continue
            m = rect_mask(x, z, a["x"], a["z"], a["w"], a["d"], a.get("blend", 20.0))
            if m > 0:
                y += (a["y"] - y) * m
        return y

    def _prep_roads(self):
        self.road_ys = []
        for r in self.roads:
            ys = []
            for pt in r["points"]:
                if len(pt) > 2:
                    ys.append(float(pt[2]))
                else:
                    ys.append(self.height_land(pt[0], pt[1]))
            self.road_ys.append(ys)

    def nearest_on_road(self, x, z):
        """(distance, road y, road index) of the nearest road centre-line point, or None."""
        best = None
        for ri, r in enumerate(self.roads):
            pts = r["points"]
            ys = self.road_ys[ri]
            for k in range(len(pts) - 1):
                ax, az = pts[k][0], pts[k][1]
                bx, bz = pts[k + 1][0], pts[k + 1][1]
                dx, dz = bx - ax, bz - az
                L2 = dx * dx + dz * dz
                t = 0.0 if L2 <= 1e-9 else max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / L2))
                px, pz = ax + dx * t, az + dz * t
                dist = math.hypot(x - px, z - pz)
                if best is None or dist < best[0]:
                    best = (dist, ys[k] + (ys[k + 1] - ys[k]) * t, ri)
        return best

    def height(self, x, z):
        y = self.height_land(x, z)
        best = self.nearest_on_road(x, z)
        if best is not None:
            dist, ry, ri = best
            half = self.roads[ri].get("width", 8.0) * 0.5
            if dist < half + ROAD_BLEND:
                w = 1.0 - smoothstep((dist - half) / ROAD_BLEND)
                y += (ry - y) * w
        return y

    # ── ground material at a point ───────────────────────────────────────────
    def ground_material(self, x, z):
        m = self.background
        for a in self.areas:
            if "ground" in a and point_in_rect(x, z, a["x"], a["z"], a["w"], a["d"]):
                m = a["ground"]
        for p in self.patches:
            if point_in_rect(x, z, p["x"], p["z"], p["w"], p["d"]):
                m = p["tex"]
        return m

    # ── obstacle tests for scatter / spawn placement ─────────────────────────
    def _building_rects(self):
        out = []
        for b in self.buildings:
            out.append((b["x"], b["z"], b["w"], b["d"], b.get("yaw", 0.0)))
        return out

    @staticmethod
    def point_in_oriented_rect(x, z, cx, cz, w, d, yaw, margin=0.0):
        a = math.radians(-yaw)
        dx, dz = x - cx, z - cz
        lx = dx * math.cos(a) + dz * math.sin(a)
        lz = -dx * math.sin(a) + dz * math.cos(a)
        return abs(lx) <= w * 0.5 + margin and abs(lz) <= d * 0.5 + margin

    def blocked(self, x, z, margin=0.0, check_props=True):
        if abs(x) > self.hx - 2 or abs(z) > self.hz - 2:
            return True
        for w in self.waters:
            if point_in_rect(x, z, w["x"], w["z"], w["w"] + 2 * margin, w["d"] + 2 * margin):
                return True
        for b in self.buildings:
            if self.point_in_oriented_rect(x, z, b["x"], b["z"], b["w"], b["d"], b.get("yaw", 0.0), margin + 0.5):
                return True
        for c in self.covers:
            if self.point_in_oriented_rect(x, z, c["x"], c["z"], c["w"], c["d"], c.get("yaw", 0.0), margin):
                return True
        for (lx, lz, lw, ld, lyaw) in self.landmark_rects:
            if self.point_in_oriented_rect(x, z, lx, lz, lw, ld, lyaw, margin):
                return True
        for wl in self.walls:
            pts = wl["points"]
            for k in range(len(pts) - 1):
                if dist_point_segment(x, z, pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]) < wl.get("thick", 0.4) * 0.5 + margin + 0.3:
                    return True
        if check_props:
            for (px, pz, r) in self.prop_pts:
                if math.hypot(x - px, z - pz) < r + margin:
                    return True
        return False

    # ── primitives ───────────────────────────────────────────────────────────
    def add_oriented_box(self, cx, cz, w, d, y0, h, yaw, mat_wall, mat_top=None, mat_bottom=None,
                         collide=True, top=True, bottom=False, collide_bottom=False, pad=0.0,
                         uv_swap=False):
        """A box: wall material on the four sides, optional top/bottom faces."""
        if h <= 0 or w <= 0 or d <= 0:
            return
        tile_w = self.tile(mat_wall)
        hw, hd = w * 0.5, d * 0.5
        corners_local = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]   # SW, SE, NE, NW
        # side k runs from corner k to corner k+1
        for k in range(4):
            ax, az = corners_local[k]
            bx, bz = corners_local[(k + 1) % 4]
            wax, waz = rot_xz(ax, az, yaw)
            wbx, wbz = rot_xz(bx, bz, yaw)
            axw, azw = cx + wax, cz + waz
            bxw, bzw = cx + wbx, cz + wbz
            # outward normal: right-hand perpendicular of the edge, pointing away from centre
            ex, ez = bxw - axw, bzw - azw
            nx, nz = ez, -ex
            L = math.hypot(nx, nz)
            if L < 1e-9:
                continue
            nx, nz = nx / L, nz / L
            mx, mz = (axw + bxw) * 0.5 - cx, (azw + bzw) * 0.5 - cz
            if nx * mx + nz * mz < 0:
                nx, nz = -nx, -nz
            side_len = math.hypot(ex, ez)
            a = (axw, y0, azw)
            b = (bxw, y0, bzw)
            c = (bxw, y0 + h, bzw)
            d4 = (axw, y0 + h, azw)
            u0, u1, v0, v1 = 0.0, side_len / tile_w, 0.0, h / tile_w
            uvs = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
            self.render.add_quad(mat_wall, sf3(a), sf3(b), sf3(c), sf3(d4), (nx, 0, nz), uvs)
            if collide:
                self.collision.add_quad(sf3(a), sf3(b), sf3(c), sf3(d4), (nx, 0, nz))
        if top and mat_top:
            tile_t = self.tile(mat_top)
            pts = []
            for (lx, lz) in corners_local:
                ox, oz = rot_xz(lx, lz, yaw)
                pts.append((cx + ox, y0 + h, cz + oz))
            # world-planar UVs for horizontal faces (swap for tall/rotated boxes)
            if uv_swap:
                uvs = tuple((p[2] / tile_t, p[0] / tile_t) for p in pts)
            else:
                uvs = tuple((p[0] / tile_t, p[2] / tile_t) for p in pts)
            self.render.add_quad(mat_top, sf3(pts[0]), sf3(pts[1]), sf3(pts[2]), sf3(pts[3]), (0, 1, 0), uvs)
            if collide:
                self.collision.add_quad(sf3(pts[0]), sf3(pts[1]), sf3(pts[2]), sf3(pts[3]), (0, 1, 0))
        if bottom and (mat_bottom or mat_top):
            mb = mat_bottom or mat_top
            tile_b = self.tile(mb)
            pts = []
            for (lx, lz) in corners_local:
                ox, oz = rot_xz(lx, lz, yaw)
                pts.append((cx + ox, y0, cz + oz))
            uvs = tuple(((p[0]) / tile_b, (p[2]) / tile_b) for p in pts)
            self.render.add_quad(mb, sf3(pts[3]), sf3(pts[2]), sf3(pts[1]), sf3(pts[0]), (0, -1, 0), uvs)
            if collide and collide_bottom:
                self.collision.add_quad(sf3(pts[3]), sf3(pts[2]), sf3(pts[1]), sf3(pts[0]), (0, -1, 0))

    def add_flat_slab(self, cx, cz, w, d, y_top, mat, yaw=0.0, collide_slab=True, thickness=0.25):
        """A thin floor/pier slab: visible top + sides, collision top only."""
        tile = self.tile(mat)
        hw, hd = w * 0.5, d * 0.5
        corners = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]
        pts = []
        for lx, lz in corners:
            ox, oz = rot_xz(lx, lz, yaw)
            pts.append((cx + ox, y_top, cz + oz))
        uvs = tuple(((p[0]) / tile, (p[2]) / tile) for p in pts)
        self.render.add_quad(mat, sf3(pts[0]), sf3(pts[1]), sf3(pts[2]), sf3(pts[3]), (0, 1, 0), uvs)
        if collide_slab:
            self.collision.add_quad(sf3(pts[0]), sf3(pts[1]), sf3(pts[2]), sf3(pts[3]), (0, 1, 0))
        # sides (visible edge of the slab)
        for k in range(4):
            ax, az = corners[k]
            bx, bz = corners[(k + 1) % 4]
            wax, waz = rot_xz(ax, az, yaw)
            wbx, wbz = rot_xz(bx, bz, yaw)
            axw, azw = cx + wax, cz + waz
            bxw, bzw = cx + wbx, cz + wbz
            ex, ez = bxw - axw, bzw - azw
            nx, nz = ez, -ex
            L = math.hypot(nx, nz)
            if L < 1e-9:
                continue
            nx, nz = nx / L, nz / L
            if nx * ((axw + bxw) * 0.5 - cx) + nz * ((azw + bzw) * 0.5 - cz) < 0:
                nx, nz = -nx, -nz
            a = (axw, y_top - thickness, azw)
            b = (bxw, y_top - thickness, bzw)
            c = (bxw, y_top, bzw)
            d4 = (axw, y_top, azw)
            uvs = ((0, 0), (L / tile, 0), (L / tile, thickness / tile), (0, thickness / tile))
            self.render.add_quad(mat, sf3(a), sf3(b), sf3(c), sf3(d4), (nx, 0, nz), uvs)
