# Soldier Front character model format

How a Soldier Front character is built: its model container, skeletons, skin weights,
animations, and textures. Everything here comes from the game's own loader
(`Shared/SF/Lma.hpp`, `Shared/SF/Lma.cpp`, `Shared/SF/Model.hpp`, `Shared/SF/Model.cpp`,
upstream OpenSF commit `9c3c278`) checked against the real shipped data (Soldier Front
Legacy `assets/data/force/*.sff`, 75 archives) with the tools in `game/devconsole/`.

The short version:

* A character is a **folder** in the force archive (`sf_c_<id>/`) holding one skeleton file
  (`*_bone.lma` or `*_bone.fxa`), many **skinned piece files** (`.lma` / `.fxa`), accessory
  models (`sf_o_*`) and textures. The default soldier is nine `.lma` pieces sharing the
  51-bone 3ds Max biped skeleton `Bip01`.
* A model file is a chunked binary: 4-byte magic (`"LMA "`, `"FXA "`, `"FXM "`), version
  bytes, then `u32 id, u32 size, u32 version, payload...` chunks. All numbers are
  little-endian; strings are bytes (CP949 for Korean text, plain ASCII names).
* **Bones** are nodes (name, parent name, local position / quaternion / scale). **Skin
  weights** are stored once per original vertex: up to 8 influences of (u16 bone index,
  f32 weight). **Geometry** is split vertices (pos, normal, uv) with their original vertex
  id and u32 triangle indices. **Animations** are separate clip files (`.lma` with version
  bytes `01 01 00`, or `.fxm`) holding one motion part per bone (pose, name) followed by
  time/value tracks; time is in seconds at 30 fps. **Textures** are referenced by name only:
  a material layer stores a texture stem and the archive supplies the file.
* `Shared/SF/Model.cpp` turns that into engine data: `kSfToCm = 0.5` (one file unit =
  0.5 cm; a 375-unit soldier is 1.875 m), with the axis swap `to_engine(x, y, z) =
  (-z, y, x)` for positions and quaternions (`(-z, y, x, w)`). The model file frame is
  **+Y up**, the character **faces -Z**, **+X is the character's left**.

---

## 1. Container

```
offset  size  field
0       4     magic: "LMA " | "FXA " | "FXM "   (note the trailing space)
4       3     LMA: version bytes  01 01 01  (character/weapon model)
                                  01 01 00  (motion clip with no nodes/meshes)
              FXA / FXM: version bytes 01 01  (6-byte header, no third byte)
then    ...   chunks to the end of the file
```

Each chunk:

```
u32 id        chunk type (see table)
u32 size      payload length in bytes
u32 version   chunk version (per chunk type, see table)
size bytes    payload
```

The loader (`load_lma` in `Lma.cpp`) walks chunks by `size` and ignores ids it does not
know, so a file can be extended without breaking older readers. Order in shipped files:
nodes, materials + layers, meshes, skins, motion parts + tracks. An FXA/FXM file starts
with an **info chunk** (id 16, v1, 121 bytes: a 3ds Max 8 authoring string).

| id | name | versions seen | payload |
|----|------|---------------|---------|
| 0 | NODE | 1 (LMA), 3 (FXA) | a bone / node |
| 1 | MOTION PART | 1 (LMA clip), 3 (FXM) | one bone's static pose + name |
| 2 | TRACK | 1 | an animation track for the preceding motion part |
| 3 | MESH | 3 | submeshes of split vertices + indices |
| 4 | SKIN | 1 | weights, one entry per original vertex |
| 6 | MATERIAL | 3 (LMA), 5 (FXA) | material name (+ fixed colour block in FXA) |
| 7 | MATERIAL LAYER | 2 (LMA), 4 (FXA) | a texture layer and its owning material |
| 16 | INFO | 1 | FXA/FXM only: authoring string |

### 1.1 NODE (id 0)

**LMA, v1: 184-byte fixed payload**

```
0    40   name        NUL-padded fixed buffer
40   40   parent      NUL-padded fixed buffer ("" for the root)
80   12   position    f32 x, y, z     local, parent space, file units
92   16   rotation    f32 x, y, z, w  local quaternion
108  12   scale       f32 x, y, z
120  64   pad / unknown (not read)
```

**FXA, v3: length-prefixed.** Read order in `Lma.cpp`:
`f32 pos[3]; f32 rot[4]; 16 bytes pad; f32 scale[3]; 12 bytes pad; u32 name_len, name; u32 parent_len, parent`.

A node's index in file order is what skin influences and mesh headers point at. The local
transform is `scale * from_quat(rot) * translate(pos * 0.5)` in engine row-vector maths.

### 1.2 MESH (id 3), v3

Header, 7 x u32 = 28 bytes:

```
u32 node                 index of the node the mesh hangs on (the piece's mesh object)
u32 original_vertices    number of skin entries (the pre-split vertex count)
u32 total_vertices       sum of submesh vertex counts
u32 total_indices        sum of submesh index counts (triangles * 3)
u32 submeshes            number of submeshes that follow
u32 uv_sets              UV pairs stored per vertex: 0, 1, 2 or 4 (characters use 1)
u32 unknown              not read by the game (0 or 0xFFFFFF00 in character pieces)
```

Per submesh:

```
u32 tag          low byte = material index, high byte = uv set count
u32 index_count  multiple of 3
u32 vertex_count
vertex_count x {
    u32 original        index of the pre-split vertex this one came from (skin key)
    3 x f32 position    model space, file units
    3 x f32 normal
    uv_sets x 2 x f32   u, v with v = 0 at the TOP of the texture (Direct3D); sets > 0 unused
}
index_count x u32   triangle indices, local to this submesh's vertex list
```

### 1.3 SKIN (id 4), v1

```
u32 node          the mesh's node (matches the MESH header; the loader looks the mesh up by it)
original_vertices x {
    u8  count       1..8 influences (the loader rejects 0 and > 8)
    count x {
        u16 node       bone index into the file's NODE list
        u16 unused     0
        f32 weight     sums to 1 per original vertex
    }
}
```

The game keeps the **four heaviest** influences per vertex (`fill_skin` in `Model.cpp`,
re-normalised to byte weights summing to 255), remaps bones to the collected rig and gives
vertices no rig bone an extra empty bone. One shipped file
(`skin/skin0005/lod0/sf_c_ch_blackdevil_body.fxa`) has an entry with 9 influences and the
game's own loader rejects it as well.

### 1.4 MATERIAL (id 6) and MATERIAL LAYER (id 7)

* **LMA v3 material**: 148-byte payload, NUL-terminated material name at offset 0, rest
  padding. Real character pieces carry two: `EMFX Default` (empty placeholder) and the real
  name (e.g. `sf_c_deltaforce_upperbody`).
* **FXA v5 material**: 68-byte colour/factor block (+ 3ds Max 8 defaults), then
  `u32 len, name bytes`.
* **LMA v2 layer**: 68-byte payload, NUL-terminated **texture stem** (e.g.
  `sf_c_deltaforce_legs_both`). Layers belong to the material most recently read.
* **FXA v4 layer**: `u8 type (1); u8 0xFF; u16 owner material index; 24 bytes of
  timing/offset/tiling/rotation floats; u32 name_len, texture stem`.

An empty layer name is legal and means "no texture". The first layer is the texture the
game uses (`Material::texture()`); later layers are unused by `Model.cpp`.

### 1.5 MOTION PART (id 1) and TRACK (id 2)

**LMA clip, v1: 80 bytes**

```
0   40  name       NUL-padded (e.g. "Bip01 Spine2")
40  12  position   f32 x, y, z     static pose, used when a part has no position track
52  16  rotation   f32 x, y, z, w
68  12  scale      f32 x, y, z
```

**FXM, v3**: `f32 pos[3]; f32 rot[4]; f32 scale[3]; 40 bytes bind pose; u32 name_len, name`.

**TRACK, v1** — the key stride (16 or 20 bytes) tells position from rotation:

```
u32 keys
u32 unused (0)
keys x {
    16-byte key: f32 time; f32 x, y, z        -> position track
    20-byte key: f32 time; f32 x, y, z, w     -> rotation track
}
```

Tracks apply to the most recent motion part, position track first, rotation track second.
A part may have only a rotation track (most bones), only a position track, or none (static
pose in the part itself). The loader drops the second 16-byte track of a part (a scale
track the shipped clips carry). Time is in **seconds**, keys at 1/30 s steps (30 fps) from
0. `convert_clip` gathers every part's key times into one sorted stamp list, samples every
channel at all of them (engine slerp), converts to engine space and multiplies translation
by `kSfToCm`.

---

## 2. How the game assembles a character

`Shared/SF/Model.cpp`:

1. **Force folders** (`discover_forces`): every `sf_c_<id>/` folder in the force archive is
   a character. 23 exist: `artc, delta, forcerecon, gign, gsg9, ksf, mulan, psu, risa,
   rokmc, sas, sasr, sdu, siam, spetsnaz, srg, ssd, zboss, zdriller, zheavy, zhunter, zman,
   zwoman`. Each holds a skeleton (`<folder>_<name>_bone.lma|.fxa`), pieces
   (`<prefix><slot><_outfit>.<lma|fxa>`, skipping `_bone`, `collisionmesh` and `sf_o_*`
   accessories) and textures. Delta has 366 model files (84 `.lma`, 282 `.fxa`), 226 piece
   names and 160 `sf_o_*` accessory names.
2. **Default outfit** (`load_force`): pieces whose outfit part is empty. For Delta:
   `head, leftarm, rightarm, lefthand, righthand, leftfoot, rightfoot, legs, upperbody`
   (9 `.lma` files, 2,292 triangles, 1,467 vertices). Named outfits are listed per piece
   name suffix (`upperbody_*`, `legs_*`, ...); accessories live in `sf_o_*` files.
   `"not use"` pieces are skipped.
3. **Rig collection** (`class Rig`): bones are merged **by name across all files**; the
   first file that defines a name wins. Clip parts that match no bone are added as extra
   root bones (`collect_missing_motion`: `Camera01`, `Bip01 L Forearm twist`,
   `Bip01 L chain01`, ...) so they exist but deform nothing. Bone lookup: exact lower-case
   name, else a loose form that strips `sf_`/`sf_a_` prefixes and trailing digits and
   underscores when exactly one bone matches.
4. **Geometry** (`add_geometry`): each submesh becomes geometry under its material. The
   skinned piece's node is the Max mesh object, not a bone; geometry is already in model
   space, so no bind matrix is applied. Materials are keyed by `(folder, texture stem)`; a
   piece's material with an empty texture is dropped.
5. **Animation** (`load_character_motion`): clips are `motion/<name>.lma` in the force
   archive. A clip drives whichever bones its part names resolve to. `upper_body_mask`
   splits tracks at "spine" for upper/lower body blending.

The motion manifests (`motion/total_motion.sfm` 119 names, `motion/sf_game_motion.sfm`
145, `motion/sf_lobby_motion.sfm` 9) are a flat list, **not** name + speed:

```
u32 count, then count x { u32 len, name bytes }     e.g. "U_01_take.LMA": 4 + 6 + 16 = 26 bytes per entry
```

The engine's manifest reader expects a per-entry float speed after each name. The files
have none, so the "speed" read is garbage and the loader falls back to 1.0. All 293
shipped clips have durations in exact 1/30 s steps, so 1.0 is the right rate.

---

## 3. Skeleton

Every human character uses the same 3ds Max biped, 51 nodes, from
`sf_c_delta/sf_c_deltaforce_bone.lma` (stored in
`game/devconsole/sample_soldier/delta_skeleton.json`). The bind pose is a combat stance
(knees bent, left arm raised across the chest), **not** a T-pose. The root `Bip01` is at
`(0.03, 186.74, 0.08)`, so the rig origin is at hip height and the model reaches from
y = 0 (feet) to y = 375 (helmet).

```
Bip01
`-- Bip01 Pelvis
    |-- Bip01 Spine
    |   `-- Bip01 Spine1
    |       `-- Bip01 Spine2
    |           `-- Bip01 Neck
    |               |-- Bip01 L Clavicle
    |               |   `-- Bip01 L UpperArm
    |               |       `-- Bip01 L Forearm
    |               |           `-- Bip01 L Hand
    |               |               |-- Bip01 L Finger0
    |               |               |   `-- Bip01 L Finger01
    |               |               |       `-- Bip01 L Finger02
    |               |               |           `-- Bip01 L Finger0Nub
    |               |               |-- Bip01 L Finger2
    |               |               |   `-- Bip01 L Finger21
    |               |               |       `-- Bip01 L Finger22
    |               |               |           `-- Bip01 L Finger2Nub
    |               |               `-- Bip01 L Finger1
    |               |                   `-- Bip01 L Finger11
    |               |                       `-- Bip01 L Finger12
    |               |                           `-- Bip01 L Finger1Nub
    |               |-- Bip01 R Clavicle
    |               |   `-- Bip01 R UpperArm
    |               |       `-- Bip01 R Forearm
    |               |           `-- Bip01 R Hand
    |               |               |-- Bip01 R Finger2
    |               |               |   `-- Bip01 R Finger21
    |               |               |       `-- Bip01 R Finger22
    |               |               |           `-- Bip01 R Finger2Nub
    |               |               |-- Bip01 R Finger0
    |               |               |   `-- Bip01 R Finger01
    |               |               |       `-- Bip01 R Finger02
    |               |               |           `-- Bip01 R Finger0Nub
    |               |               `-- Bip01 R Finger1
    |               |                   `-- Bip01 R Finger11
    |               |                       `-- Bip01 R Finger12
    |               |                           `-- Bip01 R Finger1Nub
    |               `-- Bip01 Neck1
    |                   `-- Bip01 Head
    |                       `-- Bip01 HeadNub
    |-- Bip01 L Thigh
    |   `-- Bip01 L Calf
    |       `-- Bip01 L Foot
    |           `-- Bip01 L Toe0
    |               `-- Bip01 L Toe0Nub
    `-- Bip01 R Thigh
        `-- Bip01 R Calf
            `-- Bip01 R Foot
                `-- Bip01 R Toe0
                    `-- Bip01 R Toe0Nub
```

| # | node | parent | local pos (x, y, z) | bind world origin (x, y, z) |
|---|------|--------|---------------------|-----------------------------|
| 0 | `Bip01 Head` | `Bip01 Neck1` | 2.27, -0.00, -0.00 | -11.5, 311.1, -49.7 |
| 1 | `Bip01 Spine2` | `Bip01 Spine1` | 48.90, 0.00, -0.04 | -5.4, 262.7, -24.1 |
| 2 | `Bip01 Spine1` | `Bip01 Spine` | 4.41, 0.00, -0.04 | -0.2, 219.5, -1.8 |
| 3 | `Bip01 Neck` | `Bip01 Spine2` | 50.88, 0.00, -0.00 | -10.1, 307.9, -47.2 |
| 4 | `Bip01 Spine` | `Bip01 Pelvis` | 28.87, 0.69, -0.00 | 0.3, 215.7, 0.2 |
| 5 | `Bip01 Pelvis` | `Bip01` | -1.63, 0.00, -0.00 | 0.6, 186.8, 1.6 |
| 6 | `Bip01 L UpperArm` | `Bip01 L Clavicle` | 26.33, -0.00, -0.00 | 22.9, 282.4, -62.1 |
| 7 | `Bip01 L Clavicle` | `Bip01 Neck` | -14.54, 14.52, -7.51 | 9.1, 297.5, -45.6 |
| 8 | `Bip01 L Thigh` | `Bip01 Pelvis` | -0.00, 21.96, 0.00 | 21.3, 187.2, -5.7 |
| 9 | `Bip01 R UpperArm` | `Bip01 R Clavicle` | 26.33, 0.00, -0.00 | -32.7, 304.5, -12.0 |
| 10 | `Bip01 R Clavicle` | `Bip01 Neck` | -14.54, -14.52, -7.51 | -10.0, 305.9, -25.4 |
| 11 | `Bip01 R Thigh` | `Bip01 Pelvis` | 0.00, -21.96, -0.00 | -20.1, 186.5, 9.0 |
| 12 | `Bip01 L Forearm` | `Bip01 L UpperArm` | 46.07, 0.00, -0.00 | 16.2, 256.8, -99.8 |
| 13 | `Bip01 L Hand` | `Bip01 L Forearm` | 65.45, 0.00, 0.00 | -23.1, 295.7, -134.8 |
| 14 | `Bip01 L Finger0` | `Bip01 L Hand` | 6.69, -6.64, 0.39 | -26.0, 297.5, -143.6 |
| 15 | `Bip01 L Calf` | `Bip01 L Thigh` | 80.28, 0.00, 0.00 | 25.1, 128.8, -60.8 |
| 16 | `Bip01 R Calf` | `Bip01 R Thigh` | 80.28, 0.00, 0.00 | -49.6, 116.3, -16.6 |
| 17 | `Bip01 L Finger2` | `Bip01 L Hand` | 21.62, 0.66, 0.40 | -42.6, 296.0, -144.4 |
| 18 | `Bip01 L Finger01` | `Bip01 L Finger0` | 5.68, -0.00, 0.00 | -25.7, 300.9, -148.2 |
| 19 | `Bip01 L Finger02` | `Bip01 L Finger01` | 8.77, 0.00, -0.00 | -27.3, 307.2, -154.1 |
| 20 | `Bip01 L Finger22` | `Bip01 L Finger21` | 4.95, -0.00, -0.00 | -41.4, 307.7, -143.9 |
| 21 | `Bip01 L Finger21` | `Bip01 L Finger2` | 6.81, 0.00, 0.00 | -41.9, 302.8, -144.1 |
| 22 | `Bip01 L Finger1` | `Bip01 L Hand` | 21.83, -8.02, -1.26 | -38.6, 296.3, -152.3 |
| 23 | `Bip01 L Finger12` | `Bip01 L Finger11` | 4.82, -0.00, 0.00 | -39.9, 307.8, -157.8 |
| 24 | `Bip01 L Finger11` | `Bip01 L Finger1` | 8.47, -0.00, 0.00 | -40.8, 303.3, -156.5 |
| 25 | `Bip01 R Forearm` | `Bip01 R UpperArm` | 46.07, 0.00, -0.00 | -61.5, 268.6, -10.9 |
| 26 | `Bip01 R Hand` | `Bip01 R Forearm` | 65.45, -0.00, 0.00 | -42.0, 280.2, -72.3 |
| 27 | `Bip01 R Finger2` | `Bip01 R Hand` | 21.62, -0.66, 0.40 | -39.9, 280.1, -93.8 |
| 28 | `Bip01 R Finger0` | `Bip01 R Hand` | 6.69, 6.64, 0.39 | -39.7, 286.9, -78.6 |
| 29 | `Bip01 R Finger01` | `Bip01 R Finger0` | 5.68, 0.00, -0.00 | -38.3, 290.6, -82.6 |
| 30 | `Bip01 R Finger02` | `Bip01 R Finger01` | 8.77, -0.00, 0.00 | -34.4, 294.2, -89.6 |
| 31 | `Bip01 R Finger22` | `Bip01 R Finger21` | 4.95, 0.00, 0.00 | -31.9, 277.8, -94.5 |
| 32 | `Bip01 R Finger21` | `Bip01 R Finger2` | 6.81, 0.00, -0.00 | -35.3, 277.6, -98.1 |
| 33 | `Bip01 R Finger1` | `Bip01 R Hand` | 21.83, 8.02, -1.26 | -39.8, 289.0, -93.7 |
| 34 | `Bip01 R Finger12` | `Bip01 R Finger11` | 4.82, 0.00, 0.00 | -33.3, 289.8, -101.5 |
| 35 | `Bip01 R Finger11` | `Bip01 R Finger1` | 8.47, 0.00, -0.00 | -38.1, 289.5, -102.0 |
| 36 | `Bip01 L Toe0` | `Bip01 L Foot` | 26.16, 0.00, 28.72 | 33.4, 1.2, -54.1 |
| 37 | `Bip01 L Foot` | `Bip01 L Calf` | 107.81, 0.00, -0.00 | 30.5, 27.2, -25.3 |
| 38 | `Bip01 R Toe0` | `Bip01 R Foot` | 26.16, 0.00, 28.72 | -56.3, 0.3, 22.8 |
| 39 | `Bip01 R Foot` | `Bip01 R Calf` | 107.81, 0.00, -0.00 | -35.1, 26.8, 41.6 |
| 40 | `Bip01` | `-` | 0.03, 186.74, 0.08 | 0.0, 186.7, 0.1 |
| 41 | `Bip01 Neck1` | `Bip01 Neck` | 2.07, 0.00, -0.00 | -10.8, 309.4, -48.4 |
| 42 | `Bip01 HeadNub` | `Bip01 Head` | 47.97, 0.00, 0.00 | -11.7, 357.3, -62.4 |
| 43 | `Bip01 L Finger0Nub` | `Bip01 L Finger02` | 7.38, -0.00, 0.00 | -31.8, 312.9, -155.6 |
| 44 | `Bip01 L Finger1Nub` | `Bip01 L Finger12` | 5.25, -0.00, 0.00 | -37.1, 312.3, -158.0 |
| 45 | `Bip01 L Finger2Nub` | `Bip01 L Finger22` | 6.87, 0.00, 0.00 | -37.8, 313.5, -143.9 |
| 46 | `Bip01 R Finger0Nub` | `Bip01 R Finger02` | 7.38, -0.00, -0.00 | -30.1, 295.0, -95.5 |
| 47 | `Bip01 R Finger1Nub` | `Bip01 R Finger12` | 5.25, 0.00, -0.00 | -33.0, 289.6, -96.3 |
| 48 | `Bip01 R Finger2Nub` | `Bip01 R Finger22` | 6.87, -0.00, -0.00 | -31.8, 279.8, -88.0 |
| 49 | `Bip01 L Toe0Nub` | `Bip01 L Toe0` | 22.32, 0.00, -0.00 | 35.9, 1.4, -76.2 |
| 50 | `Bip01 R Toe0Nub` | `Bip01 R Toe0` | 22.32, -0.00, -0.00 | -73.0, -0.0, 7.9 |

A piece file repeats the 51 bones and adds one more node for its own mesh object (index
51, e.g. `sf_c_deltaforce_upperbody`), which the MESH header names. Skin weights point at
bone indices 0..50.

---

## 4. Animations

Clips live in the force archive under `motion/` as `.lma` (undead characters also use
`.fxm` under `motion/<set>/`). The Delta motion folder holds 293 clips, 1 to 301 frames
each, 21,950 frames in total, 32 to 51 parts per clip (about 5,500 rotation tracks and 230
position tracks in the set) over 101 distinct part names. Point names include `Camera01`;
helper names (`Bip01 L Forearm twist`, `Bip01 L chain01`, ...) are not in the 51-bone
skeleton and become extra unskinned rig bones, the same for every character.

The full list of all 293 clips (name, duration, frames) is in
[`MODEL_ANIMATIONS.md`](MODEL_ANIMATIONS.md).

---

## 5. Textures, UVs and materials

* A material names at most a few layers; the game uses the **first layer**, which holds a
  texture **stem** (no extension). It is resolved in the archive in the character's folder
  first (`folder/<stem>.<ext>`) and then in shared folders (`sf_c_texture/`, ...). Real
  Delta files are mostly `.jpg` (188 of 212 image files), plus `.tga`, `.dds` and `.png`.
* UVs: `u` to the right, `v` down (D3D, v = 0 is the top row). The OBJ exporter flips to
  `1 - v` so Blender and OBJ viewers show textures upright.
* Character textures are simple diffuse maps (camo, faces, gear), 256 to 512 px.
* A model's material names are cosmetic for rendering: the game resolves layers by stem.

---

## 6. Frame, axes and scale

* File units are Soldier Front units. `kSfToCm = 0.5` cm per unit, so 1 unit = 0.5 cm and
  the 375-unit soldier is 1.875 m.
* Model file frame: **+Y up**, character **faces -Z**, **+X is the character's left**.
* Engine model space: position `(x, y, z) -> (-z, y, x) * 0.5` cm, rotation quaternion
  `(x, y, z, w) -> (-z, y, x, w)`.
* The OBJ/glTF exports in `game/devconsole` keep the file frame (Y up, facing -Z) and only
  scale by `export_scale` (metres); the Blender importer converts Y-up to Blender's Z-up.

---

## 7. Tooling in this repo

| tool | what it does |
|------|--------------|
| `game/devconsole/sfmodel.py` | LMA/FXA/FXM writer, `compare_models`, `bone_rest`, `skin_sidecar`, posing and CPU skinning |
| `game/devconsole/lma_tool.py` | CLI: `summary` (bones, vertices, triangles, materials, animations), `export-json`, `rebuild`, `compare`, `roundtrip`, `clips` |
| `game/devconsole/sfexport.py` + `sfcore.py` / `sfgeo.py` / `sfregistry.py` | archives, textures, OBJ/glTF export/import; sidecar carries `rig`, `bones`, `skin` so an OBJ round trip keeps skeleton and weights |
| `game/devconsole/blender/fb_import.py` | imports OBJ/glTF + sidecar, rebuilds an armature from `rig` and vertex groups from `skin` |
| `game/devconsole/blender/fb_export.py` | exports the edited mesh and carries `rig`/`bones`/`skin`/`materials` through to the new sidecar |
| `game/devconsole/sfrender.py` | pure-Python z-buffer software renderer (poses, skins, textures, PNG output) |
| `game/devconsole/sample_soldier/` | refined soldier sample: builder, preview renderer, skeleton JSON, manifest, README (generated model/textures/previews are rebuilt by its scripts, not stored in git) |
| `game/devconsole/tests/test_model_tool.py` | unit tests for the model helper and the sample soldier |
| `game/devconsole/tests/check_real_roundtrip.py` | round-trips every model and clip from a real data folder; optional `--lma-check` runs the game's own loader on each rebuilt file |

**Round-trip proof on the real data (run in this workspace):**
`python3 devconsole/tests/check_real_roundtrip.py --data <data> --lma-check <lma_check>`:

* 5,041 static models (weapon, character and accessory `.lma`/`.fxa` files, 1,072,266
  triangles, 3,342 of them `.fxa`) and 2,214 motion clips (3,545,794 keys): read, dump to
  JSON, rebuild, compare with the original. **No differences** in bones, vertices, normals,
  UVs, triangles, skin weights, materials, layers or any animation track.
* Every rebuilt file is accepted by `lma_check`, the game's own `Shared/SF/Lma.cpp`
  compiled as a console program (`tests/lma_check.cpp`). The one file the loader rejects,
  `blackdevil_body.fxa` (9 influences on a vertex), is rejected in its original form too.
* Delta pieces, the skeleton, a `.fxa`, a `.fxm` and clips (`u_04_shoot00.lma`,
  `u_04_wait.lma`) also round-trip through OBJ export and import: weights restored by bind
  position, worst position error 0.00016 units, materials and layers kept index for index.

---

## 8. Quirks and limits

* Fixed 40-byte name buffers in LMA v1 nodes and motion parts; longer names truncate.
* Texture stems are raw CP949 bytes. Some weapon stems are not valid CP949 text and are
  carried as 1:1 bytes (`latin1` fallback in the tooling) so they round-trip exactly.
* Influence count 1..8; the u16 between bone index and weight is always 0.
* `uv_sets > 1` (reskinned weapons) stores extra UV pairs after the first; the game only
  reads the first set.
* The FXA/FXM info chunk is 3ds Max 8 text; not interpreted.
* Some `.fxa` files carry empty layer names (no texture).
* The `.sfm` manifests have no speed field (section 2); the engine falls back to 1.0.
* The shipped `Bip01` bind pose bakes the combat stance into the bone rotations. Tools
  that rebuild an armature from bind positions (the Blender importer) show the skeleton at
  the right places, but the bone local axes are not the game's.
* The sample soldier has 52 nodes (51 bones + the mesh node), like every shipped piece.
