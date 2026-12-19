# In-match HUD (HUD v2, patches 1500-1509)

This note lists what the in-match screen looked like before, what was wrong with it, and what
HUD v2 changes. All sizes and spacing live in one header: `game/fork/devcontent/HudFeedback.hpp`
(copied to `Shared/Game/HudFeedback.hpp` by `Get-Source.ps1`, namespace `lsf::hudv2`).
The old `HudLayout.hpp` and its `hud_selftest.cpp` are kept as they were; the HUD v2 boxes are
checked by `game/fork/hud_v2_selftest.cpp`.

## Audit of the old HUD (before)

Read from `Hud.cpp` and its patch chain (0029, 0073, 0192, 0586, 0711, 1349) plus
`Objectives.cpp`, `Radar.cpp`, `Arms.cpp`, `Watch.cpp`, `Death.cpp`.

Cluttered / overlapping
- **Top centre was a pile-up.** Clock panel (y 8..68), score / kill counter under it, the rank
  pill, the mode line (y ~72), the objective bars (y ~94+), the medal pop-up, the alert line,
  the "OUTSIDE THE ZONE" and "DOWNED" lines all sat in the same column between x 600..1000 and
  y 8..170, each with a different gap and font, so in Battle Royale or with an active bomb the
  clock, objective and pop-up could touch or overlap.
- **Kill feed and BR kit line shared the right side**: the BR armor / bandages / medkits line was
  centred at the top, the squad list sat at x 18..214, y 208+ with 11 px text, the hit-zone
  diagram was a fixed 96x146 at the right edge with no relation to the feed, so a 6-row feed
  (max 6) reached down into the hit-zone diagram.
- **Spectate banner at y 96** (x = cx +/- 250, 52 or 76 high) sat on top of the objective line
  and the alert line. The watch hint line was at y 54, inside the clock panel.
- **Death card** at H * 0.58 and the strip at H - 190 collided with the objective / notes area
  and with the watch panel (x 24, H - 200).
- **Radar and roster**: radar at (18, 18) radius 88, team list at 18, 206, 22 high rows; mixed
  sizes with the new radar box.

Tiny
- Fonts of 11 px in the squad list ("DOWN 3 s", "OUT"), 12 px everywhere for labels, 13 px in
  the watch panel and the spectate hint, 14 px for notes and the clock label, 15 px for the
  mode line and scoreboard names. On 1600x900 stage units a 11 px glyph is hard to read.
- Low ammo text was a small line in the weapon plate, far from the aim (bottom right) - easy
  to miss mid-fight; the reload bar was inside the same plate.
- Crosshair was a fixed gap cross without any tie to the real spread cone in HUD drawing.

Missing
- No hitmarker on hit (only the audio hook existed).
- No damage direction arcs.
- No kill feed rows with headshot icon / wall / comeback marks, no fading row limit of 5.
- No "teams left" in Battle Royale (the server sent alive players only); no next-phase text
  ("shrinks in 40 s -> 120 m"), no storm progress bar.
- No zone damage vignette.
- No scale-in on streak / medal pop-ups, no S&D defuse / plant bar with a caption, no
  low-ammo / reload prompt near the crosshair.
- Scoreboard columns were not aligned to a grid; names could run into the role column.

## HUD v2 layout (after)

Stage coordinates: the client HUD stage is 900 units high. The frame scales the 1600x900 design
by `s = H / 900`; every box below is in design units and then multiplied by `s`. Safe margin is
18 units on all sides. In narrow layout (`Wd < 1400`, e.g. 4:3) the kill feed moves to the
right of the centre column and the right-hand boxes stack down below it; the centre boxes and
streak slots get narrower so that nothing overlaps.

| Box | Where (design units, 16:9) | Content |
|---|---|---|
| radar | x 18..242, y 18..242 | round radar (224 box; circle radius 101) with a 22-unit map/zone strip under it (minimap pass) |
| team_list | x 18..206, y 254..254+22*rows (max 12) | team roster / BR squad list |
| health | x 18..312, y H-112..H-18 | class, name, big health number, health bar |
| ammo | x W-310..W-18, y H-112..H-18 | weapon name, big ammo numbers, reserve, reload foot bar |
| throwable rows | right edge of ammo, y ammo.y0-68..ammo.y0-11 (4 rows, 15 pitch) | FRAG / SMOKE / FLASH counts and the cycle hint above the ammo plate (`kThrowRowCount`, `kThrowRowLift`, `kThrowRowPitch`) |
| clock | cx +/- 190 (teams) or cx +/- 132 (solo), y 18..74 | timer, score / kills, bomb icon |
| rank | cx +/- 112, y 78..100 | rank pill |
| objectives | cx +/- 290 (narrow cx +/- 210), y 104..180 | mode line, bomb fuse, capture / plant / defuse / revive / heal bar |
| popup | cx +/- 280 (narrow cx +/- 210), y 184..354 | medal / streak words and icon, scale-in |
| alert | cx +/- 300 (narrow cx +/- 260), y 360..396 | outside zone, downed, squad alive |
| feed | x W-498..W-18, y 18..178 (5 rows, 32 each; narrow x cx+218.., y 188..348) | kill feed, max 5 rows, fade |
| br_status | x W-330..W-18, y 184..296 (narrow y 354..466) | alive / teams left, storm timer, next phase, kit, storm bar |
| hitzone | x W-124..W-28, y 306..452 (narrow y 474..620) | hit-zone diagram |
| streak | x W-330..W-18, y 464..504 (narrow y 632..672) | streak / medal slots (92 wide narrow) |
| weapon_bar | x W-centre, y 640..876 | weapon slots |
| prompt | cx +/- 200, y 604..630 | interaction prompt (pickup, crate take) |
| reload | cx +/- 100, y 508..532 | RELOADING bar near the crosshair |
| low_ammo | cx +/- 120, y 538..562 | LOW AMMO / NO AMMO prompt near the crosshair |
| notes | x 18..308, y 660..720 | mode notes, newest at the bottom, 3 lines max |
| spectate | cx +/- 250, y 368..420 | spectating / orbit banner |
| death_panel | cx +/- 280, y 522..654 | death card (killer, weapon, distance, respawn count) |
| death_strip | cx +/- 280, y 710..768 | death strip while spectating |
| killcam_panel | cx +/- 320, y H-kb-(84+18)..H-kb-18, kb = 7% H | kill cam slate |
| watch | x 24..384, y 700..766 | watched soldier card |
| scoreboard | x0 = cx-322, y0 = 78, w = 575*1.12, h = 517*1.12 | scoreboard grid |
| hitmarker | gap 7, stroke 8, width 2, life 0.26 s, head x1.30 | white X, red on kill, bigger on headshot |
| damage arc | radius 150, half angle 26 deg | black rim 13, red-orange 8, light core 2.2 |

Fonts: minimum 12 (`kFontSmall`); body 15, headings 20, titles 24, clock / fuse 32, values 38,
health hero 48. Nothing on the HUD is drawn below 12.

## What changed, file by file

- `HudFeedback.hpp` (new): all size constants, `frame(W,H,teams,team_rows,match_over)`, the
  scoreboard grid (`scoreboard`), and pure feedback helpers: `hit_marker`, `arc_index` /
  `arc_alpha`, `feed_slot`, `popup_scale` / `popup_alpha`, `ammo_prompt`, `capture_fraction` /
  `capture_bar_w`, `cone_edge` / `crosshair_open`, `BrInfo` / `br_text`, `zone_vignette`.
  Every helper is constexpr-style arithmetic on plain values: no allocation, no texture.
- `Hud.cpp` (patch 1500):
  - Crosshair is drawn at the real spread cone (1349 logic via `hudv2::cone_edge` and
    `crosshair_open`), thin white with a dark outline so it reads on bright and dark backdrops.
  - Hitmarker: small white X on a hit, red on a kill (`kill_fx_.at < 0.30`), 1.30x bigger on
    a headshot (`zone_hit_ == Head`); short pop-in scale and fade in the alpha. The existing
    `audio_->hit_confirm` hook is unchanged.
  - Kill feed rewritten: max 5 rows (`feed_slot`), each row clipped to its slot, weapon name,
    headshot icon text/ring, wall and comeback marks, fade over the last 0.8 s of 6.5 s.
  - Streak / medal pop-up uses `popup_scale` (short scale-in) and `popup_alpha`.
  - Weapon plate shows the reload foot bar only; the near-crosshair reload bar and LOW AMMO /
    NO AMMO prompt are drawn on the foreground list at `L.reload` / `L.low_ammo`.
  - Damage direction arcs rewritten with code arcs (no texture): black rim, red-orange body, light
    core, 150 radius, 26 deg half-angle, driven by `damaged_at_` / `damage_from_` / `yaw_`.
  - BR zone damage vignette: four edge gradients (orange-red), drawn while the storm ticks on you.
  - Scoreboard uses the `hudv2::scoreboard()` grid; header, labels, names (clipped to
    `SL.name_right`), role column and result strip line up on one column grid.
  - Health, roster, clock and weapon box labels raised to 12+; banner specials use the popup
    box with scale-in.
- `Objectives.cpp` (patch 1501):
  - Objective line, bomb fuse and bars in `L.objectives`; new rounded bar with a caption above a
    coloured fill (width `capture_bar_w` clamped to the box) for plant, defuse, capture, revive,
    heal and treasure.
  - BR status panel at `L.br_status`: alive / teams left, storm timer, "shrinks in .. s -> ..
    m", storm progress bar, kit line (armor tier, bandages, medkits).
  - "OUTSIDE THE ZONE" and "DOWNED" alerts moved to `L.alert`; squad list moved to the left
    roster box with 12 px text and aligned bars; crate Take prompt in `L.prompt`.
  - Mode notes in `L.notes` (bottom left, newest at the bottom, 3 lines max); Team Slayer rage
    gauge sits over the health box.
- `Radar.cpp` (patch 1502): radar circle uses `L.radar` (centre `L.radar.cx()/cy()`).
- `Death.cpp` (patch 1503): kill cam bars `kKillcamBarFrac` and slate in `L.killcam_panel`;
  spectate and orbit banners in `L.spectate` (no longer on the objective line); death card and
  strip in `L.death_panel` / `L.death_strip`; respawn countdown ("Back in 3") at 18 px heading.
- `Watch.cpp` (patch 1504): watched-soldier card in `L.watch` with a team colour bar; the
  controls hint moved from y 54 (inside the clock panel) to the objective slot.
- `Arms.cpp` (patch 1505): pickup prompt uses `L.prompt`.
- `Protocol.hpp` / `Rules.hpp` / `Server/Source/Modes.cpp` (patches 1507-1509): `ModeState`
  gets `u16 br_teams`; the server counts squads with at least one soldier alive (solo: same as
  alive) and sends it. Protocol version 34 -> 35, so server and client must be rebuilt together.
- `Get-Source.ps1`: `HudFeedback.hpp` added to the devcontent copy list.
- `hud_v2_selftest.cpp` (new): checks at 1280x720, 1600x900 and narrow aspect: no two boxes
  overlap, every box stays inside the 18-unit safe margin, minimum sizes and font sizes, feed
  max 5, crosshair at the cone edge, hitmarker white / red / headshot bigger, arc mapping, popup
  scale-in, ammo prompts, capture bar, BR text, scoreboard column alignment.

## Tests

- `hud_v2_selftest.cpp`: 1864 checks, 0 failed (Layout, Scoreboard, Feedback) at the HUD v2 round;
  1912 checks, 0 failed after QA review 2260 added the throwable-row checks.
- Old `hud_selftest.cpp`: 54 checks, 0 failed (unchanged old layout).
- `ui_layout_selftest.cpp`: 4086 checks, 0 failures.
- `rules_selftest.cpp`: 44 checks, 0 failures.
- C++ syntax check with g++ `-std=c++23 -fsyntax-only` on Hud, Objectives, Radar, Death, Watch,
  Arms and Server/Source/Modes.cpp: clean.

## Not checked here

No MSVC build, no real render, no feel on screen and no fps measurement were possible in this
Linux workspace. Check on the PC: crosshair size against the cone at 1080p and 1440p wide, hit
marker readability on bright sky / snow, kill feed with 5 rows plus the BR panel, narrow 4:3
overlap, and fps (all new draw paths are plain quads, lines and text: no allocation, no new
texture).

## Build and try on the PC

```powershell
cd game
powershell -ExecutionPolicy Bypass -File .\Get-Source.ps1
.\Build Frontborne.cmd
.\Play Frontborne.cmd
```
