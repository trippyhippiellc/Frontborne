"""MapBuilder geometry: terrain mesh, roads, piers, water, buildings, walls and cover."""
from __future__ import annotations

import math

from .catalog import FLOOR_LIFT, ROAD_LIFT, face_normal, rot_xz, sf, sf3, up_normal
from .builder_terrain import MapBuilderTerrain

class MapBuilderStructures(MapBuilderTerrain):
    def build_terrain(self):
        g = self.grid
        nx = max(1, int(round(self.W / g)))
        nz = max(1, int(round(self.D / g)))
        gx, gz = self.W / nx, self.D / nz
        # collision: one shared height for every grid corner
        cidx = {}
        for j in range(nz + 1):
            for i in range(nx + 1):
                x = -self.hx + i * gx
                z = -self.hz + j * gz
                cidx[(i, j)] = (sf(x), sf(self.height(x, z)), sf(z))
        for j in range(nz):
            for i in range(nx):
                cx = -self.hx + (i + 0.5) * gx
                cz = -self.hz + (j + 0.5) * gz
                mat = self.ground_material(cx, cz)
                x0, x1 = -self.hx + i * gx, -self.hx + (i + 1) * gx
                z0, z1 = -self.hz + j * gz, -self.hz + (j + 1) * gz
                p00 = (x0, self.height(x0, z0), z0)
                p10 = (x1, self.height(x1, z0), z0)
                p11 = (x1, self.height(x1, z1), z1)
                p01 = (x0, self.height(x0, z1), z1)
                # face normal, always up (terrain is one-sided from above)
                n = face_normal(p00, p10, p11)
                if n[1] < 0:
                    n = (-n[0], -n[1], -n[2])
                    p00, p10, p11, p01 = p01, p11, p10, p00
                tile = self.tile(mat)
                uvs = tuple((p[0] / tile, p[2] / tile) for p in (p00, p10, p11, p01))
                self.render.add_quad(mat, sf3(p00), sf3(p10), sf3(p11), sf3(p01), n, uvs)
                # collision: two triangles from the shared corner grid (same vertices, compact)
                a, b, c, d = cidx[(i, j)], cidx[(i + 1, j)], cidx[(i + 1, j + 1)], cidx[(i, j + 1)]
                self.collision.add_tri(a, b, c, up_normal(a, b, c))
                self.collision.add_tri(a, c, d, up_normal(a, c, d))

    def build_roads(self):
        for ri, r in enumerate(self.roads):
            mat = r.get("tex", "road")
            tile = self.tile(mat)
            pts = r["points"]
            ys = self.road_ys[ri]
            half = r.get("width", 8.0) * 0.5
            n = len(pts)
            # miter offsets at each point
            left, right = [], []
            for k in range(n):
                if k == 0:
                    dx, dz = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
                    nx, nz = -dz, dx
                    L = math.hypot(nx, nz) or 1.0
                    nx, nz = nx / L, nz / L
                    scale = half
                elif k == n - 1:
                    dx, dz = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
                    nx, nz = -dz, dx
                    L = math.hypot(nx, nz) or 1.0
                    nx, nz = nx / L, nz / L
                    scale = half
                else:
                    d1 = (pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1])
                    d2 = (pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1])
                    l1 = math.hypot(*d1) or 1.0
                    l2 = math.hypot(*d2) or 1.0
                    n1 = (-d1[1] / l1, d1[0] / l1)
                    n2 = (-d2[1] / l2, d2[0] / l2)
                    nx, nz = n1[0] + n2[0], n1[1] + n2[1]
                    L = math.hypot(nx, nz)
                    if L < 1e-6:
                        nx, nz, scale = n1[0], n1[1], half
                    else:
                        nx, nz = nx / L, nz / L
                        cos_half = max(0.35, nx * n1[0] + nz * n1[1])
                        scale = half / cos_half
                y = ys[k] + ROAD_LIFT
                left.append((pts[k][0] + nx * scale, y, pts[k][1] + nz * scale))
                right.append((pts[k][0] - nx * scale, y, pts[k][1] - nz * scale))
            for k in range(n - 1):
                a, b, c, d = left[k], right[k], right[k + 1], left[k + 1]
                uvs = tuple(((p[0]) / tile, (p[2]) / tile) for p in (a, b, c, d))
                self.render.add_quad(mat, sf3(a), sf3(b), sf3(c), sf3(d), (0, 1, 0), uvs)
                # road surface is collision too, so feet stand on the asphalt, not 16 cm in it
                self.collision.add_quad(sf3(a), sf3(b), sf3(c), sf3(d), (0, 1, 0))
                # thin visible curb sides
                for p_top, p_top2, sgn in ((left[k], left[k + 1], 1), (right[k], right[k + 1], -1)):
                    a2 = (p_top[0], p_top[1] - ROAD_LIFT, p_top[2])
                    b2 = (p_top2[0], p_top2[1] - ROAD_LIFT, p_top2[2])
                    uv2 = ((0, 0), (0, 0), (0.05, 0), (0.05, 0))
                    self.render.add_quad(mat, sf3(a2), sf3(b2), sf3(p_top2), sf3(p_top), (0, 1, 0), uv2)

    def build_piers(self):
        for p in self.src.get("piers", []):
            w, d = p["w"], p["d"]
            x, z, yaw = p["x"], p["z"], p.get("yaw", 0.0)
            y = p.get("y")
            if y is None:
                # sit a little above the water it stands in
                y = max(self.height(x, z), 0.0) + 0.6
            tex = p.get("tex", "pier_wood")
            self.add_flat_slab(x, z, w, d, y, tex, yaw, collide_slab=True, thickness=p.get("thick", 0.5))
            # posts at the corners (cover the slab edge, read as a pier)
            for sx in (-1, 1):
                for sz in (-1, 1):
                    ox, oz = rot_xz(sx * (w * 0.5 - 0.3), sz * (d * 0.5 - 0.3), yaw)
                    self.add_oriented_box(x + ox, z + oz, 0.4, 0.4, y - 2.0, 2.0 + p.get("post", 0.9), yaw,
                                          "wall_wood", mat_top="wall_wood", collide=True, top=True)

    def build_water(self):
        for w in self.waters:
            level = w.get("level", 0.0)
            mat = w.get("tex", "water")
            tile = self.tile(mat)
            x0, x1 = w["x"] - w["w"] * 0.5, w["x"] + w["w"] * 0.5
            z0, z1 = w["z"] - w["d"] * 0.5, w["z"] + w["d"] * 0.5
            # split into strips so each strip stays inside one sector of the level
            step = 30.0
            z = z0
            while z < z1 - 1e-6:
                zz = min(z1, z + step)
                pts = [(x0, level, z), (x1, level, z), (x1, level, zz), (x0, level, zz)]
                uvs = tuple(((p[0]) / tile, (p[2]) / tile) for p in pts)
                # two triangles (translucent water batch, no collision)
                self.render.add_quad(mat, sf3(pts[0]), sf3(pts[1]), sf3(pts[2]), sf3(pts[3]), (0, 1, 0), uvs)
                z = zz

    def build_building(self, b):
        x, z = b["x"], b["z"]
        w, d, h = b["w"], b["d"], b["h"]
        yaw = b.get("yaw", 0.0)
        wall = b.get("wall", "wall_concrete")
        roof = b.get("roof", "roof_flat")
        floor = b.get("floor")
        thick = b.get("thick", 0.3)
        y0 = self.height(x, z) + b.get("dy", 0.0)
        if floor:
            self.add_flat_slab(x, z, w, d, y0 + FLOOR_LIFT, floor, yaw, collide_slab=True)
        # walls with optional door openings
        doors_by_side = {}
        for dr in b.get("doors", []):
            side = dr.get("side", "south").lower()
            doors_by_side.setdefault(side, []).append(dr)
        sides = {
            # name: (length, axis, fixed offset, sign along the side)
            "south": (w, "x", -d * 0.5 + thick * 0.5, +1.0),
            "north": (w, "x", +d * 0.5 - thick * 0.5, +1.0),
            "west":  (d, "z", -w * 0.5 + thick * 0.5, +1.0),
            "east":  (d, "z", +w * 0.5 - thick * 0.5, +1.0),
        }
        for sname, (L, axis, fixed, _sgn) in sides.items():
            doors = sorted(doors_by_side.get(sname, []), key=lambda q: q.get("at", 0.0))
            cursor = -L * 0.5
            pieces = []   # (s0, s1, y_start, y_end)
            for dr in doors:
                dw = dr.get("width", 2.4)
                dh = dr.get("height", 2.8)
                s0 = -L * 0.5 + dr.get("at", 0.0) - dw * 0.5
                s1 = s0 + dw
                s0 = max(cursor, s0)
                if s0 > cursor + 0.05:
                    pieces.append((cursor, s0, 0.0, h))
                if dh < h - 0.05:
                    pieces.append((s0, s1, dh, h))
                cursor = s1
            if cursor < L * 0.5 - 0.05:
                pieces.append((cursor, L * 0.5, 0.0, h))
            for (s0, s1, ya, yb) in pieces:
                seg_len = s1 - s0
                if seg_len <= 0.02 or yb - ya <= 0.02:
                    continue
                mid = (s0 + s1) * 0.5
                if axis == "x":
                    lx, lz = mid, fixed
                    pw, pd = seg_len, thick
                else:
                    lx, lz = fixed, mid
                    pw, pd = thick, seg_len
                ox, oz = rot_xz(lx, lz, yaw)
                self.add_oriented_box(x + ox, z + oz, pw, pd, y0 + ya, yb - ya, yaw, wall,
                                      mat_top=wall, collide=True, top=True, bottom=False)
        if not b.get("open", False):
            self.add_oriented_box(x, z, w, d, y0 + h - 0.25, 0.25, yaw, roof, mat_top=roof,
                                  mat_bottom=roof, collide=True, top=True, bottom=True, collide_bottom=True)

    def build_wall(self, wl):
        pts = wl["points"]
        h = wl.get("h", 3.0)
        thick = wl.get("thick", 0.4)
        tex = wl.get("tex", "wall_concrete")
        top = wl.get("top", tex)
        for k in range(len(pts) - 1):
            ax, az = pts[k][0], pts[k][1]
            bx, bz = pts[k + 1][0], pts[k + 1][1]
            L = math.hypot(bx - ax, bz - az)
            if L < 0.05:
                continue
            cx, cz = (ax + bx) * 0.5, (az + bz) * 0.5
            # yaw such that local +X runs along the wall
            yaw = math.degrees(math.atan2(-(bz - az), bx - ax))
            y0 = self.height(cx, cz) + wl.get("dy", 0.0)
            self.add_oriented_box(cx, cz, L + thick, thick, y0, h, yaw, tex, mat_top=top, collide=True, top=True)

    def build_cover(self, c):
        x, z = c["x"], c["z"]
        w, d, h = c["w"], c["d"], c.get("h", 1.2)
        yaw = c.get("yaw", 0.0)
        tex = c.get("tex", "wall_concrete")
        y0 = self.height(x, z) + c.get("dy", 0.0)
        self.add_oriented_box(x, z, w, d, y0, h, yaw, tex, mat_top=c.get("top", tex), collide=True, top=True)
