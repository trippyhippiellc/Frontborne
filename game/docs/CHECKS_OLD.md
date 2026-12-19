# Earlier checks and first-compile risks

## Checks done here and known risks for the first compile

- `fork/Apply-Fork.py` was tested on a clean copy of the pinned upstream tree: all 453 patches on
  `main` apply (Round 10 had 83, ending at 0083; the 2026-12 QA review applied the full set, see
  `docs/QA_REVIEW.md`), and the result matched the edited tree byte-for-byte.
- Current test list and results: `fork/README.md` (commands) and `docs/QA_REVIEW.md` (2026-12 QA
  review of rounds 1700-2156: fresh apply, syntax check, all self-tests, Python checks, service
  tests and consistency check).
- Every changed C++ file that can be checked on Linux passed `g++ -std=c++23 -fsyntax-only`
  (Round 10 changed files: `DevContent.cpp`, `Shared/Game/*` and `Server/Source/*` patch
  targets, `Client/Source/Game/App.cpp`, `World.cpp`, `Screens.hpp`, `Ui.cpp`; the
  Windows-only `Client/PC/main.cpp` was not checked here). This checks C++ syntax and types,
  not MSVC linking or runtime.
- Round 10 Python tests in `game\devconsole\tests` (31 tests: OBJ/MTL/glTF export, OBJ and
  glTF import, LMA/FXA/FXM writers, texture decode, registry, server endpoints; 1 optional
  real-data round trip is skipped unless `FRONTBORNE_DATA` points at shipped data). A C++
  harness linked with the game's own `Shared/SF/Lma.cpp` loaded the console's imported LMA.
- Round 9 hitbox self-test (`fork/hitbox_selftest.cpp`, built with `Ballistics.cpp`,
  `Movement.cpp` and `CollisionMesh.cpp`): 21 checks pass on Linux - center-mass hits at 20 m
  and 50 m, head, legs, shoulder edges at +/-24 cm and leg stance at 20 cm, the top of the head
  at 177 cm, neck and waist seams, miss outside the body and beyond range, crouch (141 cm) and
  air-tuck (118 cm) zones, and a side shot. It tests `ray_soldier` only, not the live server.
- Service tests pass on Linux (`python3 -m unittest test_service`, 14 tests: Ranked
  queue/match, rating, leaderboard, duplicate/invalid report rejection, nonce replay rejection,
  rate limits, match stats/coins/report dedupe, daily reward claim, shop balance/ownership and
  racing buys, loadout save/load/ownership validation, signed password reset and account
  deletion). Round 10 did not change the service.
- The launcher script is ASCII-only and its XAML parses as XML; it was not run in WPF.
  PowerShell scripts were brace/paren checked but not run on Windows.
- Nothing here was compiled with MSVC or run on Windows. Watch for MSVC-only warnings/errors,
  especially in `Home.cpp`, `App.cpp`, `Pages.cpp`, `DevContent.cpp` and the scripts.
- The Dev Console page was fetched headless and its script passed `node --check`, but the page
  was not viewed in a real browser here. The Blender scripts were not run inside Blender.
- Round 10 in-game checks for Windows: start the game with `--dev`, import a weapon in the
  console, confirm it replaces the slot (or appears as a new slot); open a map, press F8, F10,
  move/rotate/scale with the keys above, press Enter, restart and confirm the prop reloads from
  `bin\dev_registry.json`. Then start the game without `--dev` and confirm it behaves exactly as
  before (registry ignored).
- The launcher's WPF window and the Home menu layout have not been viewed on Windows yet.
- Round 9 Home: check no red VanGUI error box appears on Home, and open/close every Home panel
  (Profile, Loadout, Shop, Ranked, Social, Settings, Servers, Exit, all mode screens) and the
  other screens. Check the new landing cards and footer labels.
- Round 9 hitboxes: in a bot match shoot bots at center mass, head, legs and shoulders at normal
  range and in third person, and stab with the knife in first and third person. Hits must
  register every time at center mass. If a bot hit is still refused, note the weapon, range and
  stance; the server still validates range, spread allowance and line of sight.
- Round 9 ADS: check each gun in first person (rifle, SMG, pistol, sniper) - the gun must stay
  solid, point at the screen center and shots must land on the reticle; check the sniper scope
  still opens; check third-person ADS still centers and fires.
- Round 9 3D viewers: check Profile (soldier preview), Loadout (weapon preview changes with the
  slot), Shop (selected item preview) and the old model/weapon viewer. A slow box showing
  `LOADING 3D...` must turn into the model; `NO 3D PREVIEW` / `NO WEAPON IN SLOT` means the data
  pack or model is missing (`bin\data\weapon` and `bin\data` must exist).
- Round 8 weapon fix: check on Windows that the player's first-person viewmodel and every bot's
  third-person gun show in Quick Play and Training, and that a fresh local profile still starts
  with the starter kit. If a gun is still invisible, check `bin\data\weapon` exists and that the
  client log does not report a missing weapon model.
- Round 8 Home flow: check the three tiles, Quick Play mode screen and PLAY starting a bot match
  with no room screen, BR mode screen (Ranked and non-Solo disabled), Training PLAY, the footer
  buttons, and Custom / Private room opening the old room list.
- Round 8 controls and pad: check Left Shift runs and Left Ctrl crouches in a match and in the
  Options list; check an old settings file with Shift = crouch moves over; check an Xbox pad moves
  the menu pointer with sticks and D-pad, A confirms, B backs out, Start opens pause, and the
  match buttons fire, aim, reload, use and crouch.
- `This PC` online flow, dedicated server registration/listing and friends/whisper/clan in the
  game UI should be tested on Windows.
- Ranked and Battle Royale have not been compiled, linked, viewed or played on Windows yet. Use
  the earlier checklists for Ranked, Battle Royale, server authority and Round 7 progression.
