# Frontborne minimap (patches 1980-1999)

## Audit before this work (what the radar drew, and from what data)

Read from `Client/Source/Game/World/Radar.cpp` and its patch chain (0051, 0074, 0090, 0191, 0551,
0712, 1502), `GameWorld.cpp` (`bake_radar`, `loader`), `Objectives.cpp`
(`draw_radar_objectives`), `HudFeedback.hpp` (`hudv2::frame`) and `Modes`/`MapRules`.

What it drew before:

- A circular dial at the top left, 176 x 176 stage units (radius 88), inside the HUD v2 safe
  margin box `hudv2::frame(...).radar` at (18, 18); the team list sat 12 units below it.
- A floorplan **already baked from the map's collision geometry at map load** (upstream
  `bake_radar`): every collision triangle is scanned into a raster of at most 512 x 512 texels,
  stored as one `eng::Image` and uploaded once as the `radar` atlas picture. Floors keep the
  lowest floor per texel, walls are their three edges, floors are shaded by height. It was
  drawn as a 64-segment textured fan inside the circle, rotated so the player's forward was up.
- A rotating sweep (10 orange triangles), a dark disc, a gold ring.
- The player as a white triangle pointing **up** at the centre, a translucent FOV wedge above it.
  Because the map turned with the player, "up" on the dial was always the player's facing.
- A north letter **N** that turned with the dial (it was placed with `to_dial(eye + 0,0,range)`).
- Teammates: a filled or hollow dot (hollow when more than 180 cm above/below the player) in
  their team colour, with a short facing line, clamped to the rim if out of range.
- Enemies: only when alive and not hidden (or marked `radar` by the server, e.g. a Recon Drone),
  shown in red for 2 seconds after `pose.fired_at` and fading over that time, or orange while
  spotted; an enemy outside the range was not drawn. No wallhack enemies were added.
- Objectives (`draw_radar_objectives`): S&D site letters A/B, bomb `!` / `B`, item `*`, zone
  H/E, consoles A/B, stronghold S/C, treasure `$`, rescued girl `+`, crates `+` within 35 m,
  spotted role targets (captains, Searchers). Marks were clamped to the rim.
- Battle Royale: current storm circle (orange) and next circle (gold), both clamped by a square
  clip; POI names from `br_maps.cfg` inside the dial; supply drops as gold/white dots.
- Range: fixed 3500 cm (35 m) in every mode. No map name, no mode difference, no overlay.

What data the client already had:

- `sf::Level` collision vertices/indices (loaded once in `GameWorld::loader`, passed to
  `bake_radar`), so the real map shape was already reachable and cached.
- `mode_state_` with the BR storm centre/radius and next centre/radius.
- `players_` with position, yaw, team, alive, hidden, radar, fired_at.
- `app_.map_title(settings_.map)` for the map name, `br_load_config(settings_.map).pois`.

## What the minimap does now

- **North-up** (COD style): north is the top of the dial, the cached floorplan scrolls under the
  player without turning, the player arrow turns with `yaw_`, and a clear **N** sits at the top
  rim. North-up was chosen because it reads a map as a map, keeps the N fixed, and matches the
  cached raster's own north-up orientation (east = +x, north = +z).
- **Frame**: the dial grew to 224 stage units (circle diameter 202, radius 101; up from 176/88)
  with a 22-unit heading strip underneath for the map name (and, in Battle Royale, `ZONE <n>m`
  when the player is outside the storm). The frame box is still inside the HUD v2 safe margin;
  the team list moves down with it and the HUD layout self-test still passes.
- **Zoom**: rim at **36 m** (3600 cm) in TDM, S&D and the other arena modes; **80 m** (8000 cm)
  in Battle Royale. Constants live in `Shared/Game/HudFeedback.hpp` (`namespace lsf::minimap`).
- **Map shape**: the top-view raster is built once per map load by
  `minimap::build_topview` from the same collision triangles. It is a single cached buffer: at
  most **512 x 512** cells, RGBA (1 MiB maximum), uploaded once as the existing `radar` texture.
  Per frame the dial only draws that one texture in a 64-segment fan; no rebuild, no heap.
- **Markers**: the same rule as before (teammates/squad always; enemies only when spotted or for
  2 s after firing; hidden enemies never unless spotted). Dots are pushed apart with a bounded
  fixed-array separation (up to 3 rings of 8 tries, 64 markers) so two icons never sit on each
  other. Objective markers stay as they were (site letters, bomb, items, etc.).
- **Battle Royale**: the dial range is wider, the storm and next circle are clipped to the dial
  (an intersecting check skips circles that do not touch it), supply drops stay. A new
  whole-island overlay is toggled with **M** (checked in `Settings.cpp`: M is not bound to any
  action; the key is fixed, no Options/bind row was added). The overlay is opaque, centred,
  600 stage units square, and draws: the whole cached map north-up, the storm circle and next
  circle clipped to the map rectangle, POI names (loaded once), supply drops, squad/team
  markers, the player arrow, the map name, and `ZONE <n>m` when outside. There is no drop line
  because the protocol and `ModeState` carry no dropship path or drop line; nothing was
  invented for it.
- **North-up/rotating math**: `world_to_map` and `map_to_world` support both north-up and the
  old forward-up mode; the radar uses north-up.

## Files

- `fork/devcontent/HudFeedback.hpp`: the pure minimap logic is appended as namespace
  `lsf::minimap` (range, mapping, clamping, marker rule and separation, storm clipping,
  top-view raster builder). It lives in this already-copied header so `Get-Source.ps1` needs
  no new entry.
- `fork/minimap_selftest.cpp` (new headless self-test, 70 checks).
- Patch 1980: `Shared/Game/HudFeedback.hpp` (kRadar 224, kRadarStrip 22; the materialized copy
  already carries the appended minimap code from `fork/devcontent`).
- Patch 1981: `Client/Source/Game/World/GameWorld.hpp` (overlay method, title, toggle flag).
- Patch 1982: `Client/Source/Game/World/GameWorld.cpp` (M toggles the BR overlay).
- Patch 1983: `Client/Source/Game/World/Radar.cpp` (north-up dial, range, strip, marker
  separation, BR overlay).

## Checks

- `fork/minimap_selftest`: 70 checks, 0 failed.
- `fork/hud_v2_selftest`: 1864 checks, 0 failed (new 224 radar box passes every stage size).
- `fork/ui_layout_selftest`: 4086 checks, 0 failed.
- `fork/hud_selftest`: 54 checks, 0 failed.
- `fork/feedback_selftest`: 127 checks, 0 failed.
- `g++ -std=c++23 -fsyntax-only` on `Radar.cpp`, `GameWorld.cpp`, `Hud.cpp` (Linux check;
  these are Windows-built client files, not MSVC-built here).
- `Apply-Fork.py` on a fresh clean checkout from `main` (see the final report for the file
  count).

## Not checked

No MSVC build, no Windows run, nobody has seen the minimap or the overlay on screen. The BR
overlay covers the centre of the HUD while open (the draw list is opaque), so the crosshair is
hidden behind it; the BR overlay's look and the heading strip's text fit should be checked on
the owner's PC.
