# Frontborne Dev Console

A separate local tool (not part of the game exe) to export game assets in bulk, import meshes
and textures back into the game's formats, and label/place things through one JSON registry
the game reads in dev mode.

- Python 3.12 standard library only (`py -3`). No internet, no npm, no third-party modules.
- Local web tool: the server binds `127.0.0.1` only; the page is one inline HTML file
  (dark gunmetal + orange, no CDN).
- Files: `app.py` (server + UI), `launcher.py` (Windows start), `offline.html` ("console not
  running" page), `sfexport.py` + `sfcore/sfgeo/sfdata/sfregistry.py` (formats, export,
  import, registry), `blender/` (bpy scripts), `tests/` (unit + server tests, loader check),
  `sfmodel.py` (+ `sfmodel_write.py`, `sfmodel_io.py`), `sfrender.py`, `lma_tool.py` and
  `sample_soldier/` (see §7).

## Start it (Windows)

Double-click **`game\Dev Console.cmd`**.

1. The cmd window runs `devconsole\launcher.py`, which starts `devconsole\app.py`
   (`py -3`) in the same window.
2. The launcher waits until `http://127.0.0.1:8790/api/status` answers, then opens the
   browser. It never opens the page before the port is ready.
3. If the server stops, the browser is sent to `devconsole\offline.html`, which says the
   console is not running and how to start it again.

Keep the cmd window open while you use the tool. `Ctrl+C` stops it. Manual start:

```powershell
py -3 devconsole\app.py
py -3 devconsole\app.py --data "..\play-soldier-front\data" --no-browser
py -3 devconsole\app.py --port 8790 --out "D:\export"
```

The default data folder is `game\bin\data` when present (the junction to
`..\play-soldier-front\data`), else `..\play-soldier-front\data`. Use **Browse** or the
top bar to pick any data folder (`area\` and `lobby\` inside it).

Paths the console writes (created when first needed):

| What | Path |
| --- | --- |
| Registry (one JSON the game reads) | `game\bin\dev_registry.json` |
| Dev data layer (`.sff` archives) | `game\bin\devdata\<pack>\x001.sff` |
| Default export folder | `game\devconsole_export\` |
| Dropped folder / zip inbox | `game\devconsole_import\drop-<time>-<n>\` |

## 1. Browse and export

1. **Browse & Export** tab. Filter by kind (weapon models, soldier models, animations,
   textures, sounds, maps) and by text.
2. Tick rows, or **Select all shown**. Pick an output folder (default
   `game\devconsole_export`).
3. **Export selected**. A job runs in the background with a progress bar and counts; every
   per-file error stays in **Jobs & Log**. One bad archive entry never stops the batch.

Each model (`.lma`, `.fxa`, `.fxm`) becomes, in `<out>\`:

```
<name>.obj    <name>.mtl    <name>.png (or .jpg)    <name>.gltf    <name>.glb    <name>.json
```

- **Scale**: exported in metres = native model units x the game's cm-per-unit (weapons 0.233,
  characters/props 0.5) / 100. The sidecar records `scale.export_scale`; import divides by it.
  Override in the Scale box (blank = automatic).
- **Blender preset** in every sidecar (`"blender"`): unit system METRIC, unit scale 1.0
  (metres), Y up, -Z forward, triangulate on. The OBJ is written in metres with normals, UVs
  and triangles; the MTL points at the PNG/JPG beside it.
- **Textures**: TGA, BMP and DDS (DXT1/DXT3/DXT5, uncompressed RGB/RGBA) are decoded to PNG
  with the stdlib; PNG is copied; JPEG stays `.jpg` and the MTL points at it.
- **Sidecar JSON** (`<name>.json`): source key/archive/bytes, type, scale, Blender preset,
  bones (name and parent for every node), `rig` (bind-pose head of every bone, native units,
  for tools that rebuild the armature), `skin` (per-original-vertex weights with bone names,
  for the OBJ import to restore), textures, materials, stats.
- Textures export as `<name>.png` + sidecar. Sounds export as their original file (`.wav`
  etc.). Maps export the `.map` plus a list of neighbouring keys in the sidecar.

On import, a character piece's OBJ sidecar is read back: its `scale.export_scale` converts
the metres to native units, and its `skin` table restores the weights by bind position, so
an export -> edit -> import round trip keeps the skeleton and the skin. Material tables stay
index for index (an edited piece keeps `EMFX Default` at index 0 and its texture layers).

## 2. Edit in Blender 4.x (no add-ons)

1. Start Blender 4.x. **Scripting** workspace > **Open** > `game\devconsole\blender\fb_import.py` >
   **Run Script** (Alt+P). The import picker opens. If it is already open, use
   **File > Import > Frontborne Asset (.obj/.gltf/.glb)** instead (running the script again is safe).
2. Pick the exported `sf_a_g_ak74.obj` (or `.gltf`/`.glb`). It arrives in metres, Y up, with
   its MTL, PNG texture and sidecar scale. Edit the mesh, or build a new one around the same rig.
   To keep the game's size, do not rescale the imported object; use **S** only for a real
   size change. For a character piece the sidecar also carries the skeleton (`rig`, `bones`)
   and weights (`skin`): the importer builds a `FB_Rig_<name>` armature at the bones'
   bind-pose positions, adds vertex groups from the weights and parents the mesh with an
   Armature modifier (bone local axes are not the game's, the positions are).
3. Open `game\devconsole\blender\fb_export.py` > **Run Script**. The export picker opens
   (or **File > Export > Frontborne Asset (.obj + sidecar)**).
4. Save as `<name>.obj` beside the textures. It writes `<name>.obj`, `<name>.mtl`, copies
   textures beside it and writes `<name>.json`. A scene that came in through `fb_import.py`
   keeps the source key, export scale, skeleton, skin weights and material table (they are
   read back from the scene, so the export can go to a different folder); a fresh scene is
   written at metres and the console divides by its template's scale on import.

Blender's own **File > Import > Wavefront (.obj)** (default Y up, -Z forward) and **glTF 2.0**
also open the console's exports.

## 3. Import into the game

### Drag-and-drop folder or zip (batch)

On the **Import** tab, drop a **folder**, a **.zip**, or a set of `.obj`/`.gltf`/`.glb` +
texture files on the dashed box (or use **Pick a folder...** / **Pick files / zip...**).
The console copies the files into `game\devconsole_import\drop-...`, unzips `.zip`
(safe paths only), lists the found meshes/textures, and fills the single-import form from
the first mesh. For bulk work use **Batch import**: pick Kind, Template (and piece for
characters), optional name prefix and replace code, then **Batch import all meshes**. Each
mesh becomes one asset in a job with a progress bar; failures are listed per file.

### Single import

**Import** tab. Choose the kind:

- **Weapon**: name (`myak`), display name, **template weapon** (its rig, hands, clips and
  config are borrowed — e.g. `ak74`), mesh file (`.obj` / `.gltf` / `.glb`), optional texture
  (PNG/JPG/TGA/BMP/DDS), and **Replace base weapon code** (`A013` = AK-74) to take over that
  slot, or leave blank for a new weapon registered as `x:dev:<name>`. Fill stats (damage, rpm,
  range, spread, magazine, reload, melee range, slot) and sound name. The new gun becomes an
  LMA in `devdata\weapon\x001.sff` under `x/dev/bhw/sf_a_<name>/` (gun, rig, hands, clips,
  `sf_a_<name>.sfc`, `sf_a_<name>.sfm`, template textures), with an entry in
  `dev_registry.json`.
- **Character**: name, template character (`delta`, `sas`, ...), the piece the mesh replaces
  (e.g. `body`), mesh and optional texture. The whole template folder is copied into
  `devdata\force\x001.sff` under `x/dev/sf_c_<name>/` with that piece replaced by the imported
  LMA; registered as `x:dev:<name>` with the base force's HUD art and voice.
- **Prop**: name, label, mesh, optional texture, map, behaviour (`static`, `pickup`,
  `weapon_spawn`, `loot_spawn`, `door`, `cover`), optional weapon code, x/y/z (cm), yaw (deg),
  scale. The LMA goes to `devdata\force\x001.sff` under `x/dev/props/<name>.lma`; the registry
  stores the model key **without** extension (`x/dev/props/<name>`) because the game's
  `load_force_prop()` appends `.lma` itself.
- **Texture**: converts to PNG (or keeps JPEG) into `devdata\<pack>\x001.sff` under the
  folder key you give (e.g. `x/dev/bhw/sf_a_texture`), registered in `textures`.
- **Sound**: copies the file into `devdata\sound\x001.sff` as `x/dev/sound/<name>.<ext>`,
  registered in `sounds` (label only; the game's sound table does not read dev sounds yet).
- **Item / Label only**: a registry entry with slot/notes (no game object yet).

Every import adds a manifest entry to `assets` (name, type, target slot, stats, sounds) and
saves the registry. Failed imports are shown in Result / Jobs & Log with the error text.

## 4. Label and place in the game (dev mode)

The game reads the registry and mounts `bin\devdata` **only** when started with a dev flag:

```powershell
bin\Frontborne.exe --dev              # or: --dev-console, or set FRONTBORNE_DEV=1
bin\FrontborneServer.exe --dev-console   # dedicated server, same dev_registry.json beside the exe
```

Without the flag (or with no registry) nothing is loaded and the game is exactly as before.

- **Weapon** entry with `replace`: overrides the base weapon's model, display name and stats
  on both client and server. Sounds and HUD art keep using the base gun. Without `replace`:
  a new slot `x:dev:<name>` that borrows the template gun's handling, carried model, HUD art
  and sounds.
- **Character** entry: adds a soldier skin (`x:dev:<name>`) whose model folder is the dev
  folder. Optional `replace` (base force model or id, edit in Registry JSON) replaces that force.
- **Props**: placed entries for the current map are loaded and drawn at x/y/z (+ yaw, scale)
  with the prop model from `devdata\force\x001.sff`.
- **Placement mode** (in a map, with `--dev`; import a model as a Prop first):
  - `F8` toggle placement mode
  - `F10` spawn a prop at your feet (uses the currently selected prop model)
  - `F9` select the next prop (selected prop is tinted orange)
  - arrow keys move on the floor, `PgUp`/`PgDn` height
  - `Z`/`X` rotate, `-`/`+` scale
  - `B` cycle behaviour: `static` -> `pickup` -> `weapon_spawn` -> `loot_spawn` -> `door` -> `cover`
  - `G` cycle the prop model (from imported prop models)
  - `V` cycle the prop's weapon code (dev weapons, then `ak74`, `m4a1`, `mp5`, `awp`, `m9`)
  - `L` type a label (letters, digits, space; `Backspace` erase; `Enter` keep and save; `Esc` cancel)
  - `Enter` save position/label/behaviour/weapon/model to `bin\dev_registry.json`
  - `Backspace` delete the selected prop

  The HUD line at the bottom shows the selected prop, its behaviour, weapon and label.
- **Server use of placed props**: with `--dev-console` (or `FRONTBORNE_DEV=1`) and the shared
  registry, the server checks every 5 seconds during a live round: each prop on the current
  map with behaviour `weapon_spawn` or `pickup` and a weapon code puts that weapon on the
  floor at the prop (the game's own floor-gun objective). Walk to it and press the Pick up
  key: the server's normal `PickUpWeapon`/`Rearm` path puts it in your slot, and you can fire it
  with its registry stats, model, texture and sounds. At most one gun per prop is down at a
  time; it vanishes after the normal floor-gun time and respawns on the next 5 s check.
  `static`, `loot_spawn`, `door` and `cover` are saved labels only (no gameplay yet).
  The client loads the view model and sounds for prop weapons on the map at match start.
- **Registry & Labels** tab: search box (matches any field: label, name, slot, stats,
  sounds), section tabs, quick fields for label/display, slot, class, behaviour, stats JSON
  and sounds JSON, and a whole-entry JSON box. **Apply & save** writes the registry.
- **Props & Placement** tab: edit the same props from outside the game (map, behaviour,
  weapon, x/y/z, yaw, scale).

## 5. Speed: jobs, shortcuts, batch progress

- Every export, single import, batch import and zip drop runs in a background job. **Jobs &
  Log** shows one card per job with a progress bar, ok/failed counts, summary and the
  per-file error list.
- Shortcuts: `Ctrl+E` export selected, `Ctrl+F` focus the filter, `Ctrl+S` save registry
  (or export on the Export tab), `Ctrl+J` Jobs & Log, `?` How it works.
- Drag-and-drop folders/zips go through `PUT /api/upload?name=...`; batch import uses
  `POST /api/import_batch`.

## 6. Tests and command line

```powershell
# from game\
py -3 -m unittest discover -s devconsole\tests -v
py -3 devconsole\sfexport.py info <file.lma>
py -3 devconsole\sfexport.py obj <file.lma> <out_dir> --gltf
py -3 devconsole\sfexport.py browse <data_dir> --kind weapon_model --filter ak74
# round trip through the game's own loader Shared\SF\Lma.cpp (needs g++/clang++; prepared tree)
py -3 devconsole\tests\check_with_game_loader.py
```

`tests\sample_data.py` builds a synthetic data folder in the real `.sff`/`.mrg` and
`.lma`/`.fxa`/`.fxm` formats, because no shipped game data pack is in this workspace. Set
`FRONTBORNE_DATA` to a real data folder to also run the optional real AK-74 round-trip test:

```powershell
set FRONTBORNE_DATA=C:\path\to\play-soldier-front\data
py -3 -m unittest discover -s devconsole\tests -v
```

## 7. Model format, helper CLI and sample soldier

`MODEL_FORMAT.md` at the repo root documents the whole LMA/FXA/FXM format from
`Shared/SF/Lma.cpp` and `Model.cpp`: chunks, fields, skeleton diagram and bone table,
textures/UVs, frame and scale; `MODEL_ANIMATIONS.md` lists all 293 shipped clips with
duration and frame count.

- `sfmodel.py` reads/writes LMA, FXA and FXM (`write_model` in `sfmodel_write.py`), compares
  two models field by field, poses and skins on the CPU; the editable-JSON and skin-sidecar
  helpers live in `sfmodel_io.py` and are re-exported by `sfmodel.py`. `sfrender.py` is a
  pure-Python software renderer (z-buffer, textures, PNG output, poses with a clip).
- `lma_tool.py` (also plain Python, no server):
  `summary <file>` (human-readable bones / vertices / triangles / materials / animations),
  `export-json <file> <json>`, `rebuild <json> <file>`, `compare <a> <b>`, `roundtrip <file>`.
- `tests/check_real_roundtrip.py --data <data> [--lma-check <exe>]` round-trips every model
  and motion clip of a real data folder (JSON between read and write) and compares bones,
  weights, triangles, materials and every track; with `--lma-check` the game's own loader
  (`tests/lma_check.cpp` compiled against `Shared/SF/Lma.cpp`) must accept each rebuilt file.
- `sample_soldier/` holds the refined v2 soldier sample: `build_soldier.py` (with
  `soldier_parts.py`: mesh builder and procedural textures) writes the 13,436-tri `.lma`,
  seven 256x256 textures and `export/` OBJ/glTF; `render_previews.py` renders previews
  (optionally old-vs-new with `--real-data`); `delta_skeleton.json` is the 51-bone Delta
  skeleton; `manifest.json` and `README.md` describe the sample. Generated binaries are
  rebuilt by those scripts and are not stored in git. It is a sample only and is not the
  game's default model.

## Limits (not done yet)

- Dev-added weapons with `replace` use a base slot you already carry (e.g. `A013` AK-74);
  the stock profile/shop UI and server kit validation do not grant new `x:dev:` slots.
- Character replacement of a base force and HUD art for dev characters are registered but
  were not tried in a running game.
- `door`, `cover`, `loot_spawn` and `static` props are saved labels only; `pickup` and
  `weapon_spawn` spawn a floor gun on the server (see §4).
- Sounds imported through the console are registered/labelled; the game's sound tables do
  not consume dev sounds yet. A weapon's registry `sounds` map is stored, not played.
- The console's UI (drag-and-drop, registry editor, shortcuts) was checked by API tests and a
  headless page fetch, not by clicking in a browser. The Windows `.cmd`/launcher path and the
  Blender scripts were reviewed, not run on Windows or in Blender in this workspace. The armature and vertex-
group code in `fb_import.py` / `fb_export.py` was syntax-checked only: Blender is not
installed in this workspace, so the scripts still need one real run in Blender on the
owner's PC. `sample_soldier/preview/` was rendered with `sfrender.py`; the model itself has
not been loaded in Frontborne.exe.
