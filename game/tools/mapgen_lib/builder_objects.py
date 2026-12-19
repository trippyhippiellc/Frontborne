"""MapBuilder props, prop scatter, loot-facing spawn scatter and spawn list normalisation."""
from __future__ import annotations

import math
import random

from .catalog import PROPS
from .builder_extras import MapBuilderExtras

class MapBuilder(MapBuilderExtras):
    def build_props(self):
        for p in self.src.get("props", []):
            self.place_prop(p["name"], p["x"], p["z"], p.get("yaw", 0.0), p.get("scale", 1.0), p.get("dy"))
        for sc in self.src.get("prop_scatter", []):
            rng = random.Random(sc.get("seed", 1))
            name = sc["name"]
            base, nominal = PROPS[name]
            lo, hi = sc.get("scale", [0.9, 1.3])
            count = int(sc.get("count", 10))
            placed = 0
            tries = 0
            gap = sc.get("min_gap", max(3.0, nominal * 1.3))
            avoid_roads = sc.get("avoid_roads", True)
            margin_poi = sc.get("margin", 3.0)
            while placed < count and tries < count * 60:
                tries += 1
                x = sc["x"] + rng.uniform(-sc["w"] * 0.5, sc["w"] * 0.5)
                z = sc["z"] + rng.uniform(-sc["d"] * 0.5, sc["d"] * 0.5)
                if self.blocked(x, z, margin_poi):
                    continue
                if avoid_roads:
                    nr = self.nearest_on_road(x, z)
                    if nr is not None and nr[0] < self.roads[nr[2]].get("width", 8.0) * 0.5 + 2.0 + nominal * 0.3:
                        continue
                ok = True
                for (px, pz, pr) in self.prop_pts:
                    if math.hypot(x - px, z - pz) < max(gap, pr + nominal * 0.4):
                        ok = False
                        break
                if not ok:
                    continue
                s = rng.uniform(lo, hi)
                self.place_prop(name, x, z, rng.uniform(0, 360), s)
                placed += 1
            if placed < count:
                self.warnings.append(f"prop_scatter {name}: placed {placed}/{count}")

    def place_prop(self, name, x, z, yaw=0.0, scale=1.0, dy=None):
        if name not in PROPS:
            raise KeyError(f"map {self.id}: unknown prop '{name}' (see PROPS in mapgen.py)")
        base, nominal = PROPS[name]
        if dy is None:
            y = self.height(x, z) + base * scale
        else:
            y = self.height(x, z) + dy
        self.props.append((name, x, y, z, yaw, scale))
        self.prop_pts.append((x, z, nominal * scale * 0.45))

    # ── spawns, loot ─────────────────────────────────────────────────────────
    def scatter_spawns(self, spec, avoid_water=True):
        rng = random.Random(spec.get("seed", 1))
        count = int(spec["count"])
        min_dist = float(spec.get("min_dist", 40.0))
        margin = float(spec.get("margin", 25.0))
        pts = []
        tries = 0
        while len(pts) < count and tries < count * 400:
            tries += 1
            x = rng.uniform(-self.hx + margin, self.hx - margin)
            z = rng.uniform(-self.hz + margin, self.hz - margin)
            if self.blocked(x, z, 1.2):
                continue
            if any(math.hypot(x - px, z - pz) < min_dist for px, pz, _ in pts):
                continue
            # keep spawns out of building interiors too (blocked already) and off steep hills:
            # a spawn on a rock ledge or cliff face is a spawn no one can walk away from.
            h0 = self.height(x, z)
            steep = False
            for ox, oz in ((2.0, 0.0), (-2.0, 0.0), (0.0, 2.0), (0.0, -2.0)):
                if abs(self.height(x + ox, z + oz) - h0) > 0.7:
                    steep = True
                    break
            if steep:
                continue
            pts.append((round(x, 2), round(z, 2), round(rng.uniform(0, 360) / 15) * 15 % 360))
        if len(pts) < count:
            self.warnings.append(f"spawn scatter: placed {len(pts)}/{count}")
        return pts

    def resolve_spawns(self):
        sp = self.src.get("spawns", {})
        out = {"red": [], "blue": [], "personal": []}

        def norm_pt(p):
            if isinstance(p, dict):
                return [float(p["x"]), float(p["z"]), float(p.get("yaw", 0.0))]
            return [float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0]

        for team in ("red", "blue"):
            for p in sp.get(team, []):
                out[team].append(norm_pt(p))
        pers = sp.get("personal", {})
        if isinstance(pers, dict):
            for p in pers.get("points", []):
                out["personal"].append(norm_pt(p))
            if "scatter" in pers:
                out["personal"] += self.scatter_spawns(pers["scatter"])
        else:
            for p in pers:
                out["personal"].append(norm_pt(p))
        return out
