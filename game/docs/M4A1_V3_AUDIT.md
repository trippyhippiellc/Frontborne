# M4A1 V3 reference audit (step A)

What the Frontborne engine can take from Austin's approved `test1.blend`, and what
the export tool must convert. All numbers below come from opening the real file in
Blender 5.1.1 headless (hash and size checked before and after every run).

## 1. The file

| Item | Value |
| --- | --- |
| Name | `test1.blend` (zstd-compressed Blender 5.1.1) |
| Size | 580,564 bytes |
| SHA-256 | `8150e62c30e8f9501cf10faafd741068ea389605084ccfc0b5a6635f67925cf0` |
| Workspace copy | `ref/test1.blend` (git-ignored; the file is opened read-only) |
| Scene units | metric, metres; `M4A1_ROOT` scale 0.001, children in millimetres |
| Render engine in file | Cycles |
| Embedded texts | `Frontborne_Optics.py`, `Frontborne_Optics.py.001`, `Frontborne_Workshop.py`, `Text` |

The export never executes the embedded texts (Blender runs with `--factory-startup`
and without `--enable-autoexec`) and never saves the file. The tool compares the
SHA-256 before and after and stops with an error if the file changed.

## 2. What is in the file

| Object type | Count |
| --- | --- |
| MESH | 654 |
| EMPTY | 26 |
| FONT | 5 |
| CAMERA | 4 |
| LIGHT | 4 |
| CURVE | 1 |
| Total | 694 |

- Triangles: 49,758 base, 162,894 evaluated (645 Bevel and 645 Weighted Normal
  modifiers are applied by the depsgraph).
- UV layers: 579 of 654 meshes have none.
- Collections: `Frontborne_M4A1` (477 objects), `Frontborne | Parts` (167),
  `Frontborne | V3 Optics` (50).
- 229 objects are hidden in the viewport and 239 in render (the hidden variants).
  Hidden objects keep stale matrices until they are un-hidden and the view layer
  is updated; the exporter does this in memory before it reads any transform.
- Materials: 23 in use, all procedural (Principled BSDF + Noise/Colour Ramp + Bump).
  No image texture is used (`default.jpeg` is referenced with size 0 x 0). Material
  groups: `FB Finish M4_*` (Anodized_Black, Dark_Steel, Gunmetal, Magazine, Polymer,
  New), `FB Workshop *` (Carbon, Satin, Shell, Traction), `FB3 *` (Edge, Graphite,
  Illumination, Rubber), `M4_*` (Anodized_Black, Dark_Steel, Gunmetal, Magazine,
  Markings, Polymer, Recess, Rubber).
- Preview properties on `M4A1_ROOT` (`fb4_preview`): optic AT101, reticle DOT,
  tint AMBER, magazine LONG, stock FIELD, underbarrel ANGLE, rear_grip TAPE,
  muzzle CAN, finish BLACK, skin DUNE, markings true, size 1.0. Weapon code A006.

### Assembly groups (evaluated triangles)

| Group | Triangles | Objects | Hidden in render |
| --- | --- | --- | --- |
| Handguard_Assembly | 60,164 | 174 | 10 |
| Receiver_Assembly | 24,516 | 81 | 0 |
| Controls | 20,504 | 74 | 0 |
| Stock_Assembly | 9,128 | 93 | 51 |
| Socket_Underbarrel | 2,664 | 27 | 13 |
| Socket_Muzzle | 6,320 | 60 | 42 |
| Magazine_Animated | 20,392 | 50 | 34 |
| Socket_Optic | 16,410 | 50 | 34 |
| Sight_Assembly | 2,796 | 45 | 45 |

### Interchangeable parts in the file

- 167 mesh objects carry `frontborne_workshop_4` (slot) and `variant` (name).
- 50 optics/reticles carry `fb_v3_optics`: AT101 (15 objects), AT102 (14), AT103 (12);
  reticles CHEVRON (1), CIRCLE (2), CROSS (5), DOT (1).
- Default visible: AT101 and DOT. The others are hidden.
- 437 meshes have no variant property (fixed body: receiver, barrel, handguard,
  rails, controls, sights, gas block).
- 5 FONT objects (`Brand_Marking` = FRONTBORNE, `Model_Marking` = M4A1,
  `Selector_Auto` = AUTO, `Selector_Safe` = SAFE, `Serial_Marking` = FB-000001) and
  1 CURVE (`Trigger_Guard`) are visible render geometry. The trigger guard is real
  weapon geometry; the texts are markings. The export converts all six to mesh
  triangles in memory and puts them into the base module.

### Sockets (empty world positions, mm from `M4A1_ROOT`)

| Socket | x (muzzle +) | y (up +) | z (left +) |
| --- | --- | --- | --- |
| Socket_Receiver | 0.0 | 0.0 | 0.0 |
| Socket_Handguard | 76.0 | 0.0 | 0.0 |
| Socket_Muzzle | 446.0 | 0.0 | 0.0 |
| Socket_Underbarrel | 175.0 | -31.0 | 0.0 |
| Socket_Magazine | 5.0 | -53.0 | 0.0 |
| Socket_Optic | -42.0 | 35.0 | 0.0 |
| Socket_Reticle | -42.0 | 58.0 | 0.0 |
| Socket_RearGrip | -104.0 | -35.0 | 0.0 |
| Socket_Stock | -160.0 | 1.0 | 0.0 |
| Socket_Ejection | -12.0 | 3.0 | 23.0 |
| Socket_Laser | 220.0 | 0.0 | -31.0 |
| Socket_ADS | -220.0 | 58.0 | 0.0 |
| Socket_LeftHand | 173.0 | -27.0 | 0.0 |
| Socket_RightHand | -116.0 | -75.0 | 0.0 |

Engine file units = mm / 2.33 (429.1845 file units per metre).

## 3. Engine contract versus the file

| Engine needs (see `game/docs/MODEL_FORMAT.md`, `game/tools/blender_pipeline/README.md`) | Reference state | Action in the exporter |
| --- | --- | --- |
| LMA model, <= 255 nodes, <= 128 shader bone matrices | 694 objects incl. 5 fonts + 1 curve | Join per module. Base + sockets = 20 nodes; each variant module = 2 nodes. Text/curve become triangles in base. |
| One mesh node per drawn mesh (`gun:<node>`) | one object per part (hundreds) | One mesh node `M4V3_<module>` per module; 1 or 3-4 submeshes per material. |
| One UV set (UV0) | 579 meshes have no UVs | Smart UV Project per module mesh. |
| One diffuse texture per material (t0), DDS BC1/BC2/BC3 preferred, 1 material layer | 23 procedural materials, no texture files | Bake diffuse colour per module to one atlas; BC1/DXT1 DDS with mips; every material of the module uses the same texture stem. |
| No vertex colours, no tangents, no PBR maps | procedural bump/roughness only | Colour only. Bump/roughness/metallic are dropped; FP look relies on the atlas plus engine lighting. |
| File frame +X muzzle, +Y up, +Z shooter's left, 2.33 mm/unit | Blender frame +X muzzle, +Y left, +Z up, metres | `(x, z, y) * 1000 / 2.33`, triangle index order reversed (mirror flips winding). |
| Rigs: `SF_B_root`, `flame`, `cartridge`; one node per bone | Empties only, no armature | `SF_B_root` root, mesh node(s), `flame`, `cartridge`, `sight` and all `Socket_*` empties as child nodes. No skinning weights exist in the file, so nothing is skinned. |
| Triangle budget for 60 FPS | 139k+ triangles for the default kit, 654 draw objects | Budgeted copies: FP 20,000, TP 14,000, icon 3,000 triangles. |
| Gunsmith 14 slots | Variants for 7 slots + fixed receiver/barrel/handguard | Module per variant, mapped to the 14 slots in `game/data/gunsmith_parts_v3.json`; unmatched parts listed there. |

## 4. Gunsmith 14 slots against the file

| # | Slot | V3 geometry | Part codes on `main` |
| --- | --- | --- | --- |
| 1 | receiver | base (fixed) | GS101 |
| 2 | barrel | base (fixed) | GS111-GS113 (stats only) |
| 3 | muzzle | CAN, VENT | AT204 (CAN), AT201 (VENT) |
| 4 | handguard | base (fixed) | GS121-GS122 (stats only) |
| 5 | underbarrel | VERT, ANGLE | AT301, AT302 |
| 6 | rear_grip | TAPE | GS131 |
| 7 | stock | FIELD, LIGHT | GS141, GS142 |
| 8 | magazine | LONG, SHORT | AT401, AT404 |
| 9 | ammo | none | GS151-GS153 (stats only) |
| 10 | optic | AT101, AT102, AT103 | AT101, AT102, AT103 |
| 11 | reticle | DOT, CIRCLE, CHEVRON, CROSS | GS173, GS171, GS172; CROSS has no part |
| 12 | laser | none (socket exists) | GS161-GS162 (stats only) |
| 13 | skin | colour is in the atlas | GS181-GS183 (skin switch needs a new bake) |
| 14 | charm | none | GS191-GS192 (stats only) |

## 5. Limits and risks found in the audit

- The variant objects use stale matrices when hidden. The tool un-hides them in
  memory and calls `view_layer.update()` before reading transforms; without this
  several variants export 1000x too large or at the origin.
- The root empty carries scale 0.001. Treating raw mesh values as millimetres
  instead of metres makes the whole weapon 1000x too small.
- 645 bevel modifiers more than triple the triangle count of the fixed body
  (base-only 49,758 -> evaluated 162,894 total). Decimation is needed for FP/TP.
- No armature, no animation actions, no UV maps, no image textures, no LODs.
- The 3D texts and the trigger guard curve have no LMA equivalent as curves; they
  are converted to mesh triangles.
