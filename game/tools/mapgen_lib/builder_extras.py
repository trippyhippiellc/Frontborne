"""MapBuilder extras: raised platforms (decks with ramps) used for vertical play on the maps."""
from __future__ import annotations

import math

from .catalog import face_normal, rot_xz, sf3
from .builder_structures import MapBuilderStructures

SIDE_DIRS = {"south": (0.0, -1.0), "north": (0.0, 1.0), "east": (1.0, 0.0), "west": (-1.0, 0.0)}


def platform_footprint(p):
    """(w, d) of a platform including the parts of its ramps that stick out."""
    w, d = float(p["w"]), float(p["d"])
    yaw = p.get("yaw", 0.0)
    pts = [(-w * 0.5, -d * 0.5), (w * 0.5, -d * 0.5), (w * 0.5, d * 0.5), (-w * 0.5, d * 0.5)]
    for r in p.get("ramps", []):
        side = str(r.get("side", "south")).lower()
        rw = float(r.get("width", 3.0))
        rl = float(r.get("len", float(p.get("h", 1.5)) * 3.0))
        at = float(r.get("at", 0.0))
        dx, dz = SIDE_DIRS[side]
        tx, tz = (-dz, dx)
        for s in (-0.5, 0.5):
            for k in (0.0, 1.0):
                if side in ("south", "north"):
                    px = at + s * rw
                    pz = dz * (d * 0.5 + rl * k)
                else:
                    pz = at + s * rw
                    px = dx * (w * 0.5 + rl * k)
                pts.append((px, pz))
    xs = [rot_xz(px, pz, yaw)[0] for px, pz in pts]
    zs = [rot_xz(px, pz, yaw)[1] for px, pz in pts]
    return (max(xs) - min(xs), max(zs) - min(zs))


class MapBuilderExtras(MapBuilderStructures):
    def __init__(self, src, base_dir):
        super().__init__(src, base_dir)
        self.platform_rects = []
        for p in src.get("platforms", []):
            pw, pd = platform_footprint(p)
            self.platform_rects.append((p["x"], p["z"], pw, pd, p.get("yaw", 0.0)))

    def blocked(self, x, z, margin=0.0, check_props=True):
        if super().blocked(x, z, margin, check_props):
            return True
        for (px, pz, pw, pd, pyaw) in self.platform_rects:
            if self.point_in_oriented_rect(x, z, px, pz, pw, pd, pyaw, margin):
                return True
        return False

    # ── raised platforms: a deck on posts with one or more ramps ─────────────
    def build_platforms(self):
        for p in self.src.get("platforms", []):
            self.build_platform(p)

    def build_platform(self, p):
        x, z = p["x"], p["z"]
        w, d, h = float(p["w"]), float(p["d"]), float(p["h"])
        yaw = p.get("yaw", 0.0)
        y0 = self.height(x, z) + p.get("dy", 0.0)
        tex = p.get("tex", "floor_metal")
        side = p.get("side", "wall_metal2")
        thick = 0.3
        # deck (visible top + edge sides, collision on the top)
        self.add_flat_slab(x, z, w, d, y0 + h, tex, yaw, collide_slab=True, thickness=thick)
        # underside so the deck reads as a solid slab from below
        tile = self.tile(side)
        hw, hd = w * 0.5, d * 0.5
        corners = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]
        pts = []
        for lx, lz in corners:
            ox, oz = rot_xz(lx, lz, yaw)
            pts.append((x + ox, y0 + h - thick, z + oz))
        uvs = tuple((q[0] / tile, q[2] / tile) for q in pts)
        self.render.add_quad(side, sf3(pts[3]), sf3(pts[2]), sf3(pts[1]), sf3(pts[0]), (0, -1, 0), uvs)
        # posts at the corners and along the long edges
        nx = max(1, int(round(w / 5.0)))
        nz = max(1, int(round(d / 5.0)))
        posts = set()
        for i in range(nx + 1):
            for j in range(nz + 1):
                if i in (0, nx) or j in (0, nz):
                    lx = -hw + 0.35 + (w - 0.7) * i / nx
                    lz = -hd + 0.35 + (d - 0.7) * j / nz
                    posts.add((round(lx, 2), round(lz, 2)))
        for (lx, lz) in sorted(posts):
            ox, oz = rot_xz(lx, lz, yaw)
            self.add_oriented_box(x + ox, z + oz, 0.34, 0.34, y0, h - thick, yaw, side,
                                  mat_top=side, collide=True, top=False)
        # ramps: sloped plate from the ground up to the deck edge, also the collision
        ramps = p.get("ramps", [])
        ramp_tex = p.get("ramp_tex", "floor_metal")
        rtile = self.tile(ramp_tex)
        ramp_open = {"south": [], "north": [], "east": [], "west": []}
        for r in ramps:
            sname = str(r.get("side", "south")).lower()
            rw = float(r.get("width", 3.0))
            rl = float(r.get("len", max(2.0, h * 3.0)))
            at = float(r.get("at", 0.0))
            dx, dz = SIDE_DIRS[sname]
            ramp_open[sname].append((at, rw))
            if sname in ("south", "north"):
                edge = dz * hd
                tdir = (1.0, 0.0)
                bottom_at = at
            else:
                edge = dx * hw
                tdir = (0.0, 1.0)
                bottom_at = at

            def local(along, out, y):
                if sname in ("south", "north"):
                    lx, lz = along, edge + dz * out
                else:
                    lx, lz = edge + dx * out, along
                ox, oz = rot_xz(lx, lz, yaw)
                return (x + ox, y, z + oz)

            a_t = local(at - rw * 0.5, 0.0, y0 + h)
            b_t = local(at + rw * 0.5, 0.0, y0 + h)
            a_b = local(at - rw * 0.5, rl, y0)
            b_b = local(at + rw * 0.5, rl, y0)
            n = face_normal(a_b, b_b, b_t)
            if n[1] < 0:
                n = (-n[0], -n[1], -n[2])
            slope_len = math.hypot(rl, h)
            # texture runs up the slope
            uvs = ((0.0, 0.0), (rw / rtile, 0.0), (rw / rtile, slope_len / rtile), (0.0, slope_len / rtile))
            self.render.add_quad(ramp_tex, sf3(a_b), sf3(b_b), sf3(b_t), sf3(a_t), n, uvs)
            self.collision.add_quad(sf3(a_b), sf3(b_b), sf3(b_t), sf3(a_t), n)
            # side skirts (triangles) so the ramp reads as a solid wedge from the side
            for (p_top, p_bot, sgn) in ((a_t, a_b, -1.0), (b_t, b_b, 1.0)):
                if sname in ("south", "north"):
                    ns = rot_xz(sgn, 0.0, yaw)
                else:
                    ns = rot_xz(0.0, sgn, yaw)
                p_g = (p_bot[0], y0, p_bot[2])
                self.render.add_tri(side, sf3(p_g), sf3(p_bot), sf3(p_top), (ns[0], 0.0, ns[1]),
                                    ((0.0, 0.0), (rl / tile, 0.0), (0.0, h / tile)))
        # optional low rails on every edge that has no ramp opening
        if p.get("rails", False):
            rail_h = float(p.get("rail_h", 0.95))
            rail_t = 0.16
            rail_tex = p.get("rail", "cover_metal")
            edges = {
                "south": (w, (0.0, -(hd - rail_t * 0.5)), (1.0, 0.0)),
                "north": (w, (0.0, hd - rail_t * 0.5), (1.0, 0.0)),
                "east": (d, (hw - rail_t * 0.5, 0.0), (0.0, 1.0)),
                "west": (d, (-(hw - rail_t * 0.5), 0.0), (0.0, 1.0)),
            }
            for sname, (L, (ex, ez), (tx, tz)) in edges.items():
                opens = sorted(ramp_open[sname])
                cursor = -L * 0.5 + 0.12
                cuts = []
                for (at, rw) in opens:
                    cuts.append((at - rw * 0.5 - 0.15, at + rw * 0.5 + 0.15))
                for (c0, c1) in cuts + [(L * 0.5 - 0.12, L * 0.5 - 0.12)]:
                    s0 = cursor
                    s1 = min(c0, L * 0.5 - 0.12)
                    if s1 - s0 > 0.3:
                        mid = (s0 + s1) * 0.5
                        lx, lz = ex + tx * mid, ez + tz * mid
                        ox, oz = rot_xz(lx, lz, yaw)
                        if sname in ("south", "north"):
                            bw, bd = s1 - s0, rail_t
                        else:
                            bw, bd = rail_t, s1 - s0
                        self.add_oriented_box(x + ox, z + oz, bw, bd, y0 + h, rail_h, yaw, rail_tex,
                                              mat_top=rail_tex, collide=True, top=True)
                    cursor = max(cursor, c1)
