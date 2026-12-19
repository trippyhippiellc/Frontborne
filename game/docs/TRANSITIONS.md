# Match transitions, loading screen and menu backdrop (patches 1740-1779)

This note first audits how the client went from menu to match and back (before this round),
then lists what changed. The pure logic lives in `game/fork/devcontent/Transitions.hpp` (copied to
`Shared/Game/Transitions.hpp`) and is checked by `game/fork/transitions_selftest.cpp`. The drawing
lives in `game/fork/transitions/Transitions.cpp` (copied to
`Client/Source/Game/Screens/Transitions.cpp`).

## Audit (before)

### Menu -> map load

1. `Client/Source/Game/Screens/Home.cpp` (`draw_home`): the player presses Play on a card.
   Quick Play, Battle Royale and Training call `start_quick_play()`, which fills `ScreenState`
   (`home_auto_join`, `home_auto_room`, ...) and calls `App::connect()` on the "This PC" server row.
   Custom rooms call `open_custom_rooms()`.
2. `App::connect()` -> `Session` connects -> the `Servers` screen draws `join_modal()`
   (`Client/Source/Game/Screens/Front.cpp`) while `st.joining` is true. It is a small modal over
   the server list, shown once there is a pack download prompt or after 1.5 s, with a spinner,
   one stage line and Cancel.
3. After the welcome: `Screen::Channels` -> `Screen::Lobby` -> `Screen::Room` (Home's auto flow
   joins a channel, creates/joins the room, readies and starts). The server then sends
   `proto::MatchLoad`; `Session` stores `match_load`.
4. `App::handle_session()` (`Client/Source/Game/App.cpp`) sees `s.match_load` and calls
   `App::begin_match_load()`: a `GameWorld` is made, `world_->start_loading(load, false)` starts
   the loader thread (CPU stage is 70 % of `progress()`, the level/render load the other 30 %),
   and `go(Screen::Loading)` switches the screen.

### What the player saw while the map loaded

`draw_loading()` in `Client/Source/Game/Screens/Match.cpp`:

- The map's old loading picture (`SF_L_<map>.jpg`, else `sf.jpg`) as the backdrop, plus a black
  gradient band across the bottom from stage y 700.
- Map title, mode name and time of day, one mission line.
- A progress bar tied to `world->progress()`, the loader status line and a spinner.
- One of five fixed tips, changed every 5 s by `int(now / 5) % 5`.
- No fade: as soon as `world->ready()` was true, it called `app.go(Screen::Match)` in the same
  frame; the picture was cut, not faded.

`draw_match()` called `draw_loading()` again if the world was not ready yet.

### Match start, match end, back to the menu

- **Match start**: `App::frame()` renders the world when the screen is `Match`, `Result` or
  `Replay` and the world is ready; `draw_match()` calls `world->draw_hud()`. There was no
  transition and no fade.
- **Match end**: the server's `MatchOver` message is handled in
  `Client/Source/Game/World/GameWorld.cpp`: it sets `match_over_`, the win/lose banner, releases
  the mouse and calls `app_.go(Screen::Result)`. `draw_result()` in
  `Client/Source/Game/Screens/Match.cpp` draws the HUD and the result card with a 12 s countdown
  and a "Back to the room" button; with no `match_over` it leaves after 2 s.
- **Back to the menu**: the button (or the countdown) resets `session_.match_over` and calls
  `App::leave_match()`, which sets `leave_pending_`. At the end of the frame the world is reset,
  the mouse is released and `go(Room / Lobby / Home / Servers)` switches screen. No fade.
- **Menu backdrop**: `draw_home()` drew a gunmetal gradient, a light band at the top, an
  80-unit square grid, one faint emblem watermark at (1400, 470), an orange top line and the
  header band. `Common.cpp` `backdrop()` (other page screens) has the same grid and mark idea.

There was no fade anywhere in `App::go()`, and no full-screen loading screen while joining a
server from the server list (only the Join modal described above).

## What changed

### Fade (`Transitions.hpp` `Fade`, `Transitions.cpp`)

- A short dip to dark and back: 0.14 s to full dark, 0.16 s back (0.30 s total).
- Started in `trans::screen_changed()` (called from `App::go()`):
  - entering a match: the loading screen fades out to dark when the map is ready, the screen
    switches at full dark, and the match fades in;
  - match end (`Match` -> `Result`);
  - returning to the menu from a match, its results, a loading screen or a replay.
- Drawn as one full-window black rectangle on the foreground draw list, alpha from `Fade::alpha()`.
- Any key or mouse button press during a fade skips it at once (`Fade::skip()`): the overlay
  never takes input and never locks anyone out.

### Loading screen (`Transitions.hpp` `LoadingState`, `LoadingLayout`, `TipRotator`; `Transitions.cpp`)

- `draw_loading()` in `Match.cpp` now calls `trans::draw_loading()`. Full-screen, code-drawn:
  - dark tactical gradient background, soft vignette on the four edges;
  - slow drifting diagonal grid and one slow scanline (a few dozen 1-px lines, no texture);
  - faint Frontborne emblem watermark on the right, orange corner brackets inside the margins;
  - mode name (`mode_name(room.mode)`, so Battle Royale keeps "BATTLE ROYALE"), map name
    (`app.map_title()`), a server / offline tag ("OFFLINE / THIS PC" or "SERVER / <name>"),
    and a detail line (time of day / view / player count);
  - a progress bar tied to the real `world->progress()` with a percent number, the loader
    status line, and a rotating tip (8 tips, every 6 s, never the same twice in a row);
  - the top-left Frontborne mark and "FRONTBORNE" word, and "MATCH LOADING" on the right.
- State machine `LoadingState`: `begin()` -> `Shown`; when the map loader reports ready ->
  `Ready`; after at least 0.20 s shown and 0.10 s ready hold -> `Hidden`. `trans::frame()`
  starts the fade to dark once hidden, and `draw_loading()` calls `app.go(Screen::Match)` at
  full dark.
- `trans::draw_join()` (called from `App::draw_screen()` for the `Servers` screen while
  `st.joining` is true and there is no pack download prompt) shows the same loading screen while
  joining a server: kicker "JOINING SERVER", the server's mode and map when the row knows them,
  a server tag, animated dots and an indeterminate bar segment tied to the join stage, the tip
  and "PRESS ESC TO CANCEL". A pack download prompt keeps the normal Join window so the player
  can answer it.
- Nothing on the loading screens allocates per frame for the cached text (mode, map, tag,
  detail, join row); the status line is read from the world each frame.

### Menu backdrop (`Transitions.cpp` `home_backdrop()`)

`draw_home()` in `Home.cpp` now draws its two existing gradients and calls `trans::home_backdrop()`:
soft vignette on the four edges, faint diagonal grid in both directions (every 112 units),
four topographic-style contour rings behind the right-hand panels, and the Frontborne emblem
watermark. Static shapes only, on the 1600x900 stage, in the existing palette; no allocation,
no blur pass. Panels and labels are unchanged, so contrast and `UiLayout` margins stay as tested.

## Files touched

- `game/fork/devcontent/Transitions.hpp` (new): pure logic and layout.
- `game/fork/transitions/Transitions.cpp` (new): loading screen, join loading, fade overlay,
  Home backdrop.
- `game/fork/transitions_selftest.cpp` (new): self-test.
- `game/fork/patches/1740-cmake_Sources.cmake.patch`: adds `Screens/Transitions.cpp`.
- `game/fork/patches/1741-Client_Source_Game_Screens_Screens.hpp.patch`: `trans::` declarations.
- `game/fork/patches/1742-Client_Source_Game_App.cpp.patch`: `screen_changed()` in `go()`,
  `draw_join()` for the `Servers` screen, `draw_fade()` at the end of `draw_screen()`,
  `frame()` before `draw_screen()`.
- `game/fork/patches/1743-Client_Source_Game_Screens_Match.cpp.patch`: `draw_loading()` calls
  the new loading screen.
- `game/fork/patches/1744-Client_Source_Game_Screens_Home.cpp.patch`: `draw_home()` backdrop
  calls `trans::home_backdrop()`.
- `game/Get-Source.ps1`: copies `Transitions.hpp` and `Transitions.cpp` from `fork/`.
- `game/docs/TRANSITIONS.md` (this file).

No change to `Options.cpp`, the settings logic, the protocol or the renderer.

## Checks

- `g++ -std=c++17 -O2 -IShared fork/transitions_selftest.cpp` -> 1000 checks, 0 failed:
  fade timing in and out, one long tick, negative dt, skip on input, start from dark; loading
  state hidden -> shown -> ready -> hidden, minimum show time, ready hold, no-ready stays shown,
  restart; tip rotation, wrap, every tip seen, manual next never repeats, out-of-range fallback;
  loading layout at 1600x900, 1280x720 (0.8 scale of 1600x900) and 4:3 (1200x900): every band
  inside the screen and the 64-unit margins, no two bands overlap, bar spans the margins,
  reading order, emblem watermark clear of the text block, fonts at least 13.
- `g++ -std=c++17 -O2 -IShared fork/ui_layout_selftest.cpp` -> 4086 checks, 0 failures.
- `g++ -std=c++17 -O2 -IShared fork/hud_v2_selftest.cpp` -> 1864 checks, 0 failed.
- `g++ -std=c++23 -fsyntax-only` with `-IClient/Source -IShared -IServer/Source
  -Ivendor/VanGUI/include -Ivendor/SFSDK/include -DFRONTBORNE_DEV_BYPASS=1 -DLSF_WITH_SERVER=1`
  on `Transitions.cpp`, `Match.cpp`, `Home.cpp` and `App.cpp`: clean. `Screens.hpp` is included
  by those files and is clean. No file of this round is Windows-only; the engine and UI code is
  shared and was checked on Linux.
- `Apply-Fork.py` on a fresh clean checkout from `main` (pinned upstream archive, fork files
  copied as `Get-Source.ps1` does): applied with no error; see the round report for the file
  count.

## Not checked

No MSVC build, no Windows run and no play test. Nobody has seen these screens on a real display
at 150 fps: check the loading screen on 16:9, 21:9 and 4:3, the fade length and skip, the join
loading screen with Esc cancel and a pack download prompt, and the Home backdrop contrast
behind the panels.
