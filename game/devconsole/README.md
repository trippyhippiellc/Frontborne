# Frontborne Dev Console

A separate tool (not part of the game exe) to browse and export game assets in bulk, import
meshes and textures back into the game's formats, and label/place them through one JSON
registry the game reads in dev mode.

- Python 3.12 standard library only (`py -3`). No internet, no npm, no third-party modules.
- Local web tool: the server binds `127.0.0.1` only; the page is one inline HTML file
  (dark gunmetal + orange, no CDN).
- Files: `app.py` (server + UI), `sfexport.py` (shared engine: formats, export, import,
  registry), `blender/` (bpy scripts), `tests/` (unit + server tests).

## Start it

Double-click **`game\Dev Console.cmd`**, or from `game\`:

```powershell
py -3 devconsole\app.py
py -3 devconsole\app.py --data "..\play-soldier-front\data" --no-browser
py -3 devconsole\app.py --port 8790 --out "D:\export"
```

It opens `http://127.0.0.1:8790/` in the browser (the next free port if 8790 is busy).
The default data folder is `game\bin\data` when present (the junction to
`..\play-soldier-front\data`), else `..\play-soldier-front\data`. Use **Browse** or the
top bar to pick any data folder (`area\` and `lobby\` inside it).

Paths the console writes (created when first needed):

| What | Path |
| --- | --- |
| Registry (one JSON the game reads) | `game\bin\dev_registry.json` |
| Dev data layer (`.sff` archives) | `game\bin\devdata\<pack>\x001.sff` |
| Default export folder | `game\devconsole_export\` |

## 1. Browse and export

1. **Browse & Export** tab. Filter by kind (weapon models, soldier models, animations,
   textures, sounds, maps) and by text.
2. Tick rows, or **Select all shown**. Pick an output folder (default
   `game\devconsole_export`).
3. **Export selected**. A job runs in the background; progress and every per-file error stay
   in **Jobs & Log**. One bad archive entry never stops the batch.

Each model (`.lma`, `.fxa`, `.fxm`) becomes, in `<out>\<name>\`:

```
<name>.obj    <name>.mtl    <name>.png (textures)    <name>.gltf    <name>.glb    <name>.json
```

- **Scale**: exported in metres = native model units x the game's cm-per-unit (weapons 0.233,
  characters/props 0.5) / 100. The sidecar records `scale.export_scale`; import divides by it.
  Override in the Scale box (blank = automatic).
- **Textures**: TGA, BMP and DDS (DXT1/DXT3/DXT5, uncompressed RGB/RGBA) are decoded to PNG
  with the stdlib; PNG is copied; JPEG stays `.jpg` and the MTL points at it.
- **Sidecar JSON** (`<name>.json`): source key/archive/bytes, type, scale, bones (name and
  parent for every node), textures, materials, stats (vertices, triangles, submeshes,
  skinned, animations).
- Textures export as `<name>.png` + sidecar. Sounds export as their original file (`.wav`
  etc.). Maps export the `.map` plus a list of neighbouring keys in the sidecar.

## 2. Edit in Blender

In Blender: **Scripting** workspace > **Open** > `game\devconsole\blender\fb_import.py` >
**Run Script** (Alt+P). Then **File > Import > Frontborne Asset (.obj/.gltf/.glb)** and pick an
exported file (it reads the sidecar beside it). Or simply use Blender's own
**File > Import > Wavefront (.obj)** / **glTF 2.0** — the MTL, PNGs and glTF sit beside the OBJ.

Edit the mesh (or build a new one). To export back:

1. Open `game\devconsole\blender\fb_export.py` in the Scripting workspace and **Run Script**.
2. **File > Export > Frontborne Asset (.obj + sidecar)**.
3. Save as `<name>.obj` beside the textures. It writes `<name>.obj`, `<name>.mtl`, copies
   textures beside it and writes `<name>.json`. When the scene came in through
   `fb_import.py`, the sidecar keeps the original source key and **export scale**, so the
   console's Import puts the mesh back at the game's native size. A fresh scene is written at
   metres; the console divides by its template's scale on import.

Textures: edit the PNG/JPG in any image editor; keep it beside the mesh or pick it in the
console's import form.

## 3. Import into the game

**Import** tab. Choose the kind:

- **Weapon**: name (`myak`), display name, **template weapon** (its rig, hands, clips and
  config are borrowed — e.g. `ak74`), mesh file (`.obj` / `.gltf` / `.glb`), optional texture
  (PNG/JPG/TGA/BMP/DDS), and **Replace base weapon code** (`A013` = AK-74) to take over that
  slot, or leave blank for a new weapon registered as `x:dev:<name>`. Fill stats (damage, rpm,
  range, spread, magazine, reload, melee range, slot) and sound name. → LMA in
  `devdata\weapon\x001.sff` under `x/dev/bhw/sf_a_<name>/`, entry in `dev_registry.json`.
- **Character**: name, template character (`delta`, `sas`, ...), the piece the mesh replaces
  (e.g. `body`), mesh and optional texture. → the whole template folder is copied into
  `devdata\force\x001.sff` under `x/dev/sf_c_<name>/` with that piece replaced by the imported
  LMA; registered as `x:dev:<name>` with the base force's HUD art and voice.
- **Prop**: name, label, mesh, optional texture, map, behaviour (`static`, `pickup`,
  `weapon_spawn`), x/y/z (cm), yaw (deg), scale. → LMA in `devdata\force\x001.sff` under
  `x/dev/props/<name>.lma` plus the prop entry in the registry (empty map = imported but not
  placed yet).
- **Texture**: converts to PNG (or keeps JPEG) into `devdata\<pack>\x001.sff` under the
  folder key you give (e.g. `x/dev/bhw/sf_a_texture`), registered in `textures`.
- **Sound**: copies the file into `devdata\sound\x001.sff` as `x/dev/sound/<name>.<ext>`,
  registered in `sounds` (labelling only: the game's sound table does not read dev sounds yet).
- **Item / Label only**: a registry entry with slot/notes (no game object yet).

Every import adds a manifest entry to `assets` (name, type, target slot, stats, sounds) and
saves the registry. Failed imports are shown in Result / Jobs & Log with the error text.

## 4. In the game (dev mode)

The game reads the registry and mounts `bin\devdata` **only** when started with a dev flag:

```powershell
bin\Frontborne.exe --dev              # or: --dev-console, or set FRONTBORNE_DEV=1
bin\FrontborneServer.exe --dev-console   # dedicated server, same dev_registry.json beside the exe
```

Without the flag (or with no registry) nothing is loaded and the game is exactly as before.

- **Weapon** entry with `replace`: overrides the base weapon's model, display name and stats
  on both client and server (same shared registry/rules). Without `replace`: a new slot with
  code `x:dev:<name>` in the session weapon list.
- **Character** entry: adds a soldier skin (code `x:dev:<name>`) whose model folder is the dev
  folder. Optional `replace` (base force model or id, edit in the Registry JSON editor) turns
  it into a replacement for that base force.
- **Props**: placed entries for the current map are loaded and drawn at x/y/z (+ yaw, scale)
  with the prop model from `devdata\force\x001.sff`.
- **Placement mode** (in a map, with `--dev`; a model must be imported as a Prop first):
  - `F8` toggle placement mode
  - `F10` spawn a new prop at your feet (uses the first prop model in the registry)
  - `F9` select the next prop (selected prop is tinted orange)
  - arrow keys move on the floor, `PgUp`/`PgDn` height
  - `Z`/`X` rotate, `-`/`+` scale, `B` cycle behaviour
  - `Enter` save position/label/behaviour to `bin\dev_registry.json`
  - `Backspace` delete the selected prop
- **Registry & Labels** and **Props & Placement** tabs edit the same JSON from outside the
  game: click a row, edit the JSON, Apply, Save registry.
- **Server authority**: dev stats and ids are read from the same shared files on client and
  server; the server still owns movement, hits and damage. Props are visual placements saved
  with their behaviour label; `pickup` and `weapon_spawn` are not executed as gameplay yet,
  and the client can spawn/save props only in single-player/local hosting (no client-to-server
  prop message is sent).

## 5. Tests and command line

```powershell
# from game\
py -3 -m unittest discover -s devconsole\tests -v
py -3 devconsole\sfexport.py info <file.lma>
py -3 devconsole\sfexport.py obj <file.lma> <out_dir> --gltf
py -3 devconsole\sfexport.py browse <data_dir> --kind weapon_model --filter ak74
```

`tests\sample_data.py` builds a synthetic data folder in the real `.sff`/`.mrg` and
`.lma`/`.fxa`/`.fxm` formats, because no shipped game data pack is in this workspace. Set
`FRONTBORNE_DATA` to a real data folder to also run the optional real AK-74 round-trip test:

```powershell
set FRONTBORNE_DATA=C:\path\to\play-soldier-front\data
py -3 -m unittest discover -s devconsole\tests -v
```

## Limits (what is not done yet)

- Dev-added weapons get a new id/code, but the stock profile/shop ownership UI and the
  server's kit validation are not changed to grant them automatically; use `replace` on a
  base weapon you already carry (e.g. `A013` AK-74) to test an imported model in a match.
- Character replacement of a base force and HUD art for dev characters are registered but
  were not tried in a running game.
- Props' `pickup` / `weapon_spawn` behaviours are saved and labelled, not executed; there is
  no client-to-server placement message, so in multiplayer placement mode is local only.
- Sounds and items imported through the console are registered/labelled; the game's sound
  tables and item system do not consume dev entries yet.
- A real-data round trip and the Windows build were not run in the Linux workspace.
