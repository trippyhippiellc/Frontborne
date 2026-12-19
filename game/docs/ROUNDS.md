# Frontborne round notes (Rounds 8-10)

## Round 8: weapons visible, new controls, clean launcher and Home

**Weapons fix.** A local profile with no saved `record` in its profile used to replace the
starter kit with empty slots, so the player and their view model had no gun. The server now
keeps the starter kit when a profile has no saved loadout, and the match fills an empty primary,
sidearm or knife with the issued starter weapon. Bots use the same starter kit. This makes the
player, the first-person view model and bots carry visible guns; the client still loads weapon
models from `bin\data\weapon` (the data folder must exist).

**Controls.** Left Ctrl crouches and Left Shift sprints/runs now (the action formerly called
"Walk" is labelled "Sprint"). Existing settings files that still had Shift = crouch and
Ctrl = walk are moved to the new keys once. The Options controls list shows the new names.
Controller support already existed for matches; the menu pointer now also moves with the
D-pad (A confirms, B goes back, X is right-click, Start is Esc), and a connected Xbox-style
pad switches on by itself.

**Launcher.** `launcher/FrontborneLauncher.ps1` is rebuilt: a quiet brand panel and one sign-in
card (username, password, Play, Create account, Continue as guest, Forgot password?, Delete
account, optional service address). Build-status text and the account-service box are gone.
Service sign-in, offline local profiles and guest mode are kept.

**Home menu.** The landing screen is now three large tiles: Quick Play, Battle Royale and
Training, with a tidy footer row for Profile, Loadout, Shop, Ranked, Social, Settings, Servers
and Exit. Quick Play opens a mode screen (Team Deathmatch, Team Battle, Single Battle, Sniper
Mode; 2v2 to 5v5; first or third person) with one big PLAY button that creates a bot-filled
local match and starts it without any room screen. Battle Royale opens a mode screen
(Unranked/Ranked, Solo/Duo/Trio/Squad, lobby size) with one PLAY button; Ranked Battle Royale
and Duo/Trio/Squad are shown as not available yet. The old room list and Make Room stay
reachable as "Custom / Private room" inside Quick Play.

**Still weak.** The in-game HUD, old lobby screens, shop/profile panels and fonts still use the
old layout; only the landing screen, mode screens and launcher got the clean pass. There is no
new art. Controller menu navigation is a virtual pointer, not focus-based highlight navigation.
Battle Royale squads and Ranked Battle Royale are not implemented. Weapon visuals depend on the
Soldier Front `bin\data` pack.

## Round 9: Home error, hitboxes, ADS, 3D viewers and the Frontborne look

**A. VanGUI `Missing End()` on Home.** `Home.cpp` called `begin_area("##frontborne_home", ...)` but
never called `end_area()` (`VanGui::End`), and its `if (!begin_area(...)) return;` path skipped
any close too. The new `draw_home` always calls `end_area()` after the body, including when
`begin_area` returns false, and every panel uses the same pattern.

**B. Hitboxes and hit registration.** Three separate causes:
- The shared shapes in `Shared/Game/Ballistics.cpp` were narrower and shorter than the drawn
  soldier: head +/-10 cm, chest +/-20 cm, legs +/-18 cm with the top at `h - 2`, and the chest
  ended at `h - 26` while the head started at `h - 28`. Shots at the head top, shoulders, arms,
  leg edges and the tiny seams could miss. Now: head +/-13 cm from `h - 30` to `h`, chest
  +/-26 cm from `0.45h` to `h - 28`, legs +/-21 cm from `0` to `0.47h`; the shapes overlap so
  there is no gap. Heights follow the hull (standing 178, crouch 141, air tuck 118).
- The server's own hit check in `Server/Source/Match.cpp` used different zone thresholds
  (`hh - 45` / `h * 0.48`) than the client (`h - 26` / `h * 0.48`), so a hit the client drew as
  a head shot could be re-zoned or rejected. Both now use `hh - 30` and `hh * 0.45`; the
  server's line-of-sight check now tests each body point it validates instead of only the five
  old points, so limb and shoulder hits are not rejected by a wall corner.
- Knife/stab: the server's cone was `dot < 0.2` and the reach was too short when the attacker
  was in third person, where the client traced from the chase camera 180 cm behind the player
  instead of the player. The server knife check is now `dot < 0.0` with reach
  `melee_range * 1.35 + 150`, and the client's melee trace adds 240 cm when in third person.
  The client's fire trace gets the same third-person allowance.
`fork/hitbox_selftest.cpp` checks the shared shapes (21 checks, passes on Linux).

**C. ADS.** The viewmodel ADS shift was applied as a world-axis translation
(`Mat4::translation(shift) * vm_world_`), so it depended on yaw, pulled the gun toward and
below the near plane, and the gun's butt came forward and its parts clipped (see-through). The
viewmodel was also drawn with the fixed `viewmodel_fov` while the world FOV narrowed, so it
looked twisted and did not line up with the reticle. Now the sight is placed in camera-local
axes so the bore line lands at the screen center, the gun is pushed 8 cm away from the eye so
it stays solid, and the viewmodel FOV blends to the world vertical FOV while aiming
(`vm_fov_deg_`, passed to `begin_view_model`). The sniper scope path is unchanged.

**D. 3D viewers.** `ModelStage` could render a posed soldier but not a weapon, and its MSAA
fallback returned before drawing (`samples_ > 1 && !shot.msaa`), which left previews blank on
render targets that did not get MSAA. It now has `weapon_live(id, yaw)` / `weapon_loading(id)`
and loads weapon view models from the Soldier Front data pack (`bin\data\weapon`), falls back
to non-MSAA, and skips a missing picture instead of failing. The Shop preview shows a clear
`LOADING 3D...` / `3D PREVIEW UNAVAILABLE` fallback instead of an empty box. Home Profile shows
the player's soldier, Loadout the weapon of the selected slot, Shop the selected item's weapon.
Previews still need the Soldier Front data pack (`bin\data\weapon`) for weapon models; without
it they show `NO WEAPON IN SLOT` / `NO 3D PREVIEW`.

**E. Look overhaul.** One palette in `Ui.hpp` (gunmetal blue-black background, slate panels,
signal orange accent, ice-white text, signal colours for teams and states) applied to the
buttons, panels, page kit and old pages (`Ui.cpp`, `Kit.cpp`, `Page.cpp`). `Home.cpp` is rebuilt
with drawn icons and an emblem made in code, shaped cards with corner brackets, a grid and
emblem backdrop, a profile card in the header, three mode cards (Quick Play / Battle Royale /
Training), Account panels (Profile stats + soldier preview, Loadout rows + weapon preview,
Shop categories/list + preview + BUY), and a footer of icon nav items with short labels. The in
match HUD was restyled to match: match header (slate bar, orange cap, team colour strips and
scores), vitals plate (health number, silhouette, HP bar), ammo plate (round counts, weapon
name/art), kill-feed rows, and a dark slate radar with an orange sweep. Long description text
was removed from Home.


## Round 10: Frontborne Dev Console (export, import, registry, placement)

A separate tool outside the game exe, in `game\devconsole\`, started by double-clicking
`game\Dev Console.cmd` (`py -3 devconsole\app.py`). Python 3.12 standard library only, local
web page at `http://127.0.0.1:8790/` (single inline HTML, gunmetal and orange).

- **Browse and export**: lists weapon models, soldier models, animations, textures, sounds and
  maps from the data folder (`bin\data` or `..\play-soldier-front\data`). Multi-select or
  select all; exports OBJ + MTL + PNG textures + glTF + GLB + a sidecar JSON (source key,
  scale, bones, textures) per model. TGA/BMP/DDS (DXT1/3/5) decode to PNG with the stdlib;
  JPEG stays JPEG. One bad file never stops a batch: the job lists each failure.
- **Import**: OBJ or glTF/GLB (+ texture) back to LMA geometry, using a template weapon's rig,
  hands and clips (or a template character's rig and other pieces, or a free prop model).
  Writes into `game\bin\devdata\<pack>\x001.sff` in the game's own archive format and into
  `game\bin\dev_registry.json` (name, type, slot, stats, sounds, label, placement).
  Round trip: export `bhw/sf_a_ak74/sf_a_g_ak74.lma`, import it as a new weapon on template
  `ak74`, replace code `A013` (AK-74), and the game loads the imported LMA via the dev layer.
- **Game side** (patches 0075-0083 and new `Shared/Game/DevContent.hpp/.cpp`): reads the
  registry and mounts the dev layer only with `--dev` (client), `--dev-console` (dedicated
  server) or `FRONTBORNE_DEV=1`. A weapon entry with `replace` overrides that base weapon's
  model, name and stats (empty = a new slot with code `x:dev:<name>`); a character entry adds
  a soldier skin (`x:dev:<name>`); props are drawn on their map at x/y/z/yaw/scale. With the
  flag off, or no registry, nothing is read and the game is unchanged.
- **Placement mode** (with `--dev`): in a map press F8, F10 spawns a prop, F9 selects the next,
  arrows move, PgUp/PgDn height, Z/X rotate, -/+ scale, B cycles behaviour
  (static/pickup/weapon_spawn), Enter saves to `dev_registry.json`, Backspace deletes. Labels
  and coordinates can also be edited in the console's Registry and Props tabs. Props are
  visual placements saved with their behaviour; pickup/weapon_spawn gameplay is not executed
  by the server yet.
- **Blender scripts**: `devconsole/blender/fb_import.py` and `fb_export.py` (with
  `fb_common.py`) add File > Import / Export entries and keep the sidecar's export scale so a
  round trip through Blender returns at native game size. Exact steps: `devconsole/README.md`.
- **Build fix**: `Build-Frontborne.ps1` no longer hardcodes Visual Studio 18 2026; it uses
  `vswhere`, accepts VS 2022 or 2026 and removes a mismatched `build\` folder.

Checks run in the Linux workspace: 31 Python tests (`py -3 -m unittest discover -s
devconsole/tests`; 1 optional real-data test skipped because no shipped data pack is in the
workspace), headless server API tests, `g++ -std=c++23 -fsyntax-only` on the changed C++
files, a C++ harness linked with the game's own `Shared/SF/Lma.cpp` reading the console's
imported LMA, the clean-upstream Apply-Fork simulation (83 files written, all changed files
byte-match), and the service tests. Not run here: the MSVC build, a real-data round trip and
in-game placement (no Windows, no shipped data pack, no GPU).
