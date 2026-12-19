"""Surface material catalogue: name -> (builder, keyword arguments), sheet order, build()."""
from __future__ import annotations

from .mat_hard import concrete, brick, plaster, corrugated, rusted_steel, asphalt
from .mat_soft import ground, grass, snow, ice, wood, container, metal_floor, sandbag, camo


# ── Texture catalogue ────────────────────────────────────────────────────────────────────────
# name -> (builder, keyword arguments)
SPECS = {
    # ground
    "grass":            (grass, dict(seed=81)),
    "grass2":           (grass, dict(seed=82, dry=0.25, stops=[(0.0, (34, 58, 36)), (0.3, (46, 78, 44)),
                                                               (0.55, (62, 96, 52)), (0.8, (84, 110, 62)),
                                                               (1.0, (112, 122, 70))])),
    "dirt":             (ground, dict(seed=71, base=(108, 80, 56), damp=0.55, pebble_amount=0.32)),
    "dirt2":            (ground, dict(seed=72, base=(98, 84, 68), pebble=(130, 122, 108), damp=0.3,
                                      pebble_amount=0.38)),
    "sand":             (ground, dict(seed=73, base=(188, 166, 126), pebble=(198, 180, 146), damp=0.12,
                                      ripples=1.0, pebble_amount=0.08)),
    "soil":             (ground, dict(seed=74, base=(88, 68, 48), damp=0.7, pebble_amount=0.18)),
    "floor_desert":     (ground, dict(seed=75, base=(132, 110, 82), pebble=(150, 136, 112), damp=0.3)),
    "concrete":         (concrete, dict(seed=11, base=(150, 148, 142), wear=1.0)),
    "concrete2":        (concrete, dict(seed=12, base=(138, 138, 134), wear=0.8, streak=0.7)),
    "pavement":         (concrete, dict(seed=13, base=(146, 143, 136), wear=1.0, joints=2)),
    "road":             (asphalt, dict(seed=61)),
    "road2":            (asphalt, dict(seed=62, base=(62, 62, 66), cracks=0.6, agg=0.13)),
    # walls
    "wall_concrete":    (concrete, dict(seed=14, base=(156, 152, 142), wear=1.1, cracks=1.0)),
    "wall_concrete2":   (concrete, dict(seed=15, base=(144, 140, 132), wear=0.9, streak=1.2)),
    "wall_brick":       (brick, dict(seed=21)),
    "wall_brick2":      (brick, dict(seed=22, tone=0.82, soot=1.2)),
    "wall_metal":       (corrugated, dict(seed=41, base=(124, 138, 148), rust=0.45)),
    "wall_metal2":      (corrugated, dict(seed=42, base=(160, 146, 116), rust=0.35, seams=False)),
    "wall_wood":        (wood, dict(seed=102, horizontal=False, warm=(126, 88, 54), weather=0.15)),
    "wall_tower":       (concrete, dict(seed=16, base=(134, 132, 126), wear=1.3, cracks=1.3,
                                        streak=1.3)),
    "wall_tower2":      (plaster, dict(seed=32, base=(186, 176, 158), flake=1.2, cracks=1.1)),
    "wall_harbor":      (rusted_steel, dict(seed=51, paint=(92, 104, 108), rust=0.6)),
    # roofs
    "roof_flat":        (concrete, dict(seed=17, base=(122, 120, 114), wear=1.4, streak=1.2,
                                        rough=1.2)),
    "roof_flat2":       (concrete, dict(seed=18, base=(130, 126, 116), wear=1.2, pores=1.4)),
    "roof_metal":       (corrugated, dict(seed=43, base=(116, 114, 110), horizontal=True, rust=0.7)),
    "roof_wood":        (wood, dict(seed=103, warm=(104, 76, 50), weather=0.35)),
    "roof_tower":       (brick, dict(seed=23, rows=16, cols=8, tone=0.74, soot=1.4,
                                     mortar_col=(140, 136, 128))),
    # floors
    "floor_concrete":   (concrete, dict(seed=19, base=(140, 138, 132), wear=1.1, joints=2,
                                        pores=0.6)),
    "floor_wood":       (wood, dict(seed=104, warm=(156, 114, 70), weather=0.0)),
    "floor_metal":      (metal_floor, dict(seed=121)),
    "pier_wood":        (wood, dict(seed=105, warm=(136, 116, 92), weather=0.62)),
    # covers
    "cover_container":  (container, dict(seed=111, paint=(44, 92, 62), rust=0.5)),
    "cover_container2": (container, dict(seed=112, paint=(46, 74, 118), rust=0.45)),
    "cover_metal":      (rusted_steel, dict(seed=52, paint=(104, 100, 92), rust=0.7, rivets=True)),
    "cover_wood":       (wood, dict(seed=106, planks=6, warm=(140, 98, 60), weather=0.2)),
    # extra surfaces (generated and packed, ready for future maps)
    "snow":             (snow, dict(seed=91)),
    "ice":              (ice, dict(seed=95)),
    "sandbag":          (sandbag, dict(seed=131)),
    "camo_fabric":      (camo, dict(seed=141)),
}

# Order for the contact sheet (groups: ground, walls, roofs/floors, covers, extras).
SHEET_ORDER = [
    "grass", "grass2", "dirt", "dirt2", "sand", "soil", "floor_desert", "concrete", "concrete2",
    "pavement", "road", "road2",
    "wall_concrete", "wall_concrete2", "wall_brick", "wall_brick2", "wall_metal", "wall_metal2",
    "wall_wood", "wall_tower", "wall_tower2", "wall_harbor",
    "roof_flat", "roof_flat2", "roof_metal", "roof_wood", "roof_tower",
    "floor_concrete", "floor_wood", "floor_metal", "pier_wood",
    "cover_container", "cover_container2", "cover_metal", "cover_wood",
    "snow", "ice", "sandbag", "camo_fabric",
]


def build(name, N=512):
    fn, kw = SPECS[name]
    return fn(N, **kw)
