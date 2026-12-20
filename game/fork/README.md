# Frontborne fork self-tests

This folder holds the fork layer and the headless self-tests. The tests are not part of the
normal `Frontborne.exe` / `FrontborneServer.exe` build. Run them from `game\` after
`Get-Source.ps1` (or `Build Frontborne.cmd`) has prepared the source tree and `vendor\`.

The commands below use `g++` (MSYS2/MinGW-w64 or any C++23 g++ on Windows). The same commands
were run on Linux with g++ 13.3 with `-o <name>` and `./<name>`; on Windows add `.exe` and run
`.\<name>.exe`. A Visual Studio `cl` build can use the same sources with `/std:c++latest /EHsc
/I Shared` (plus the extra `/I` flags shown). No test needs a GPU, a window or game data, except
`mapload_test` (needs a `bin\data` folder) and the two Python audio checks (need the generated
WAV files, which `Get-Source.ps1` writes with `tools\gen_audio.py` and `tools\audio_music.py`).

## C++ self-tests

| Test | Source | Extra flags and sources |
|---|---|---|
| Hitbox | `fork\hitbox_selftest.cpp` | `-IShared -Ivendor/SFSDK/include -Ivendor`; `Shared\Game\SoldierHit.cpp`; `Shared\SF\Model.cpp Lma.cpp Data.cpp`; `Shared\Engine\Core\Strings.cpp Log.cpp FileSystem.cpp Time.cpp`; `vendor\SFSDK\src\data\*.cpp` |
| Smoothness | `fork\smooth_selftest.cpp` | `-IShared -Ivendor/SFSDK/include`; `Shared\Game\Movement.cpp Shared\Engine\Physics\CollisionMesh.cpp` |
| HUD (old layout) | `fork\hud_selftest.cpp` | `-IShared`; header only |
| Rules (BR) | `fork\rules_selftest.cpp` | `-IShared`; header only; run with `br_maps.cfg` as the argument |
| Match rules | `fork\matchrules_selftest.cpp` | `-IShared`; header only |
| Free-for-All | `fork\ffa_selftest.cpp` | same sources as Bot modes (`-IShared -Ivendor/SFSDK/include`, the seven `Shared\Game\*.cpp`, `CollisionMesh.cpp`, the eight `Shared\Engine\Core\*.cpp`) |
| Domination | `fork\domination_selftest.cpp` | same sources as Free-for-All plus `Shared\Game\Modes.cpp` and `Shared\Game\Navigation.cpp` (`-IShared -Ivendor/SFSDK/include`, `Shared\Game\{Rules,DevContent,Registry,Shop,Items,Wear,Movement,Modes,Navigation}.cpp`, `CollisionMesh.cpp`, the eight `Shared\Engine\Core\*.cpp`) |
| Kill Confirmed | `fork\killconfirmed_selftest.cpp` | same flags and sources as Domination (`-IShared -Ivendor/SFSDK/include`, the nine `Shared\Game\*.cpp`, `CollisionMesh.cpp`, the eight Core files); 61 checks |
| Gun Game | `fork\gungame_selftest.cpp` | same flags and sources as Domination; 103 checks |
| Weapon motion | `fork\weaponmotion_selftest.cpp` | `-IShared`; header only |
| Death cam | `fork\deathcam_selftest.cpp` | `-IShared`; header only |
| Gun pack (6 new guns) | `fork\gunpack_selftest.cpp` | `-I. -IShared`; `Shared\Game\Rules.cpp DevContent.cpp Registry.cpp Items.cpp Shop.cpp Wear.cpp`; `Shared\Engine\Core\Config.cpp Strings.cpp FileSystem.cpp Log.cpp Json.cpp Xml.cpp Time.cpp Crypto.cpp` |
| Combat | `fork\combat_selftest.cpp` | `-IShared -Ivendor/SFSDK/include`; `Shared\Game\Rules.cpp DevContent.cpp Registry.cpp Shop.cpp Items.cpp Wear.cpp Movement.cpp`; `Shared\Engine\Physics\CollisionMesh.cpp`; `Shared\Engine\Core\Config.cpp Strings.cpp FileSystem.cpp Log.cpp Json.cpp Xml.cpp Time.cpp Crypto.cpp` |
| UI layout | `fork\ui_layout_selftest.cpp` | `-IShared` (C++17 is enough); header only |
| HUD v2 | `fork\hud_v2_selftest.cpp` | `-IShared` (C++17 is enough); header only |
| Minimap | `fork\minimap_selftest.cpp` | `-IShared`; header only |
| Perf budget and overlay | `fork\perf_selftest.cpp` | `-IShared`; header only |
| Perf round 2 | `fork\perf_round2_selftest.cpp` | `-IShared`; header only (includes `fork\perf_round2_scenario.hpp`) |
| Movement | `fork\movement_selftest.cpp` | `-IShared -Ivendor/SFSDK/include`; `Shared\Game\Movement.cpp Shared\Engine\Physics\CollisionMesh.cpp` |
| Options | `fork\options_selftest.cpp` | `-IShared -IClient/Source -Ivendor/SFSDK/include`; `Client\Source\Game\Settings.cpp`; `Client\Source\Engine\Platform\Input.cpp Gamepad.cpp`; `Shared\Engine\Core\Config.cpp Strings.cpp FileSystem.cpp Log.cpp` |
| Keybinds | `fork\keybinds_selftest.cpp` | same sources and flags as Options |
| Bot modes | `fork\bot_modes_selftest.cpp` | same sources as Combat (`-IShared -Ivendor/SFSDK/include`, the seven `Shared\Game\*.cpp`, `CollisionMesh.cpp`, the eight `Shared\Engine\Core\*.cpp`) |
| Frag grenade | `fork\grenade_selftest.cpp` | `-IShared -IServer/Source -Ivendor/SFSDK/include -Ivendor -Ivendor/stb`; the eleven `Server\Source\*.cpp` (not `main.cpp`), `Shared\Game`, `Shared\Engine` and `Shared\SF` `*.cpp` (not `CrashHandler.cpp`, `Embedded.cpp`), `vendor\SFSDK\src\**\*.cpp` |
| Throwables (smoke, flash) | `fork\throwables_selftest.cpp` | same sources as Frag grenade |
| Shot feedback | `fork\feedback_selftest.cpp` | `-IShared`; header only |
| Aim assist / controller | `fork\aimassist_selftest.cpp` | same sources as Options (`-IShared -IClient/Source -Ivendor/SFSDK/include`) |
| Transitions | `fork\transitions_selftest.cpp` | `-IShared` (C++17 is enough); header only |
| Online LAN discovery | `fork\online_selftest.cpp` | `-IShared\Game`; header only (uses Winsock on Windows) |
| Map load | `tools\mapload_test.cpp` | `-IShared -Ivendor/SFSDK/include -Ivendor -Ivendor/stb`; `Shared\SF\Data.cpp Level.cpp Image.cpp Lma.cpp Model.cpp SoundTables.cpp Tables.cpp`; `Shared\Engine\Core\Log.cpp Strings.cpp`; `Shared\Engine\Physics\CollisionMesh.cpp`; `Shared\Engine\Asset\ImageDecode.cpp`; `vendor\SFSDK\src\data\*.cpp`; run with a data folder argument (it needs `area/` and `lobby/` folders) |
| Map nav (bots round 3) | `tools\map_nav_test.cpp` | `-IShared -Ivendor/SFSDK/include -Ivendor -Ivendor/stb`; `Shared\Game\Movement.cpp`; `Shared\Engine\Physics\CollisionMesh.cpp`; `Shared\SF\Data.cpp Level.cpp Image.cpp Lma.cpp Model.cpp SoundTables.cpp Tables.cpp`; `Shared\Engine\Core\Log.cpp Strings.cpp Time.cpp`; `Shared\Engine\Asset\ImageDecode.cpp`; `vendor\SFSDK\src\data\*.cpp`; run with a data folder argument (maps from `tools\mapgen.py --all --install`) |

## Python checks

From `game\`:

```powershell
py -3 tools\gen_audio.py
py -3 tools\audio_music.py
py -3 tools\audio_check.py
py -3 tools\audio_check2.py
py -3 tools\maplayout_check.py
```

`audio_check.py` checks the base cues (`audio\manifest.json`), `audio_check2.py` checks music,
ambience and announcer cues (`audio\music_manifest.json`), and `maplayout_check.py` checks the
generated map layouts (spawns, walkable connectivity, sightlines, cover).

More checks, from `game\` on the prepared tree (after `Get-Source.ps1` / Apply-Fork):

```powershell
py -3 tools\gunmodel\check_guns.py --tree .
py -3 fork\consistency_check.py
py -3 -m unittest discover -s service -p "test_*.py"
```

`check_guns.py` builds a synthetic data folder, runs the six-gun installer twice and checks the
archive, Rules rows, service catalog and audio cues. `consistency_check.py` cross-checks the
protocol number, devcontent copy list, patch prefixes, sounds/manifest/WAVs, weapon rows vs shop
catalog, keybind docs, HUD throwable row constants, throwable server guards and BotNav array
bounds. `service` tests run the account/shop/ranked service unit tests.
