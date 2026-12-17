# Frontborne — Research Report (Round 1)

Date: 2026-12-17
Status: research only. No game code, no commits pushed, nothing published.
Author: Buffy (Freebuff), for the Frontborne owner.

This report covers five phases: repository investigation, historical research, technical audit,
practical engineering (builds and tests), and a recommended direction. Every claim about the
community projects is tied to a file path and line number in the cloned source at the commit
hashes below, or to a build/test log kept in `docs/evidence/`.

---

## 0. Bottom line

1. **The three TsyVM repositories are one coherent, unusually complete C++23 codebase** (about
   78,000 lines of original source across client, server and shared code). The server half
   compiles and runs on Linux in this workspace. The client half is Windows/MSVC-only as
   shipped and cannot be built here.
2. **None of the three repositories has a license.** GitHub reports `license: None` for all
   three, and there is no `LICENSE`/`COPYING` file at the root of any of them. Under default
   copyright law that means **all rights are reserved**: Frontborne may not copy, modify or
   reuse their code without written permission from the author. The only permissively licensed
   parts are the third-party components in `vendor/` (VanGUI = MIT, ANGLE = BSD-3, stb,
   minimp3, DXC, SPIRV-Cross, Khronos headers).
3. **The projects are not a usable base for Frontborne as they stand.** They are a
   reconstruction of Soldier Front 1 that *requires the original proprietary client data*
   (`data/area`, `data/weapon`, `data/force`, ...) to do anything, they depend on TeamVanilla's
   closed account service (`https://api.teamvanilla.dev/`) for sign-in, profiles, ranks, SP,
   clans, friends and the server list, and their tables (`SfWeapons.inl`, `SfItems.inl`, rank
   names, force names) are derived from Dragonfly's proprietary data files.
4. **Recommended direction: start fresh** with an original identity, in **C++ (C++20/23) on a
   thin, permissively licensed layer (SDL3 + OpenGL 3.3 or raylib) with a custom authoritative
   server**, using the OpenSF code only as a *reference for ideas and architecture* (after
   permission, or by reading the public descriptions only). Godot 4 is the credible
   alternative if the owner wants faster content production; Unreal is not recommended for the
   stated low-spec target and cost priorities. Details in Phase 5.
5. **What the owner must decide or provide next** is listed in section 8.

---

## 1. Method and provenance rules

- Cloned into `_research/` (git-ignored, not committed):
  - `OpenSF-Client` — `https://github.com/TsyVM/OpenSF-Client` @ `9c3c278dea08123c8a09a86f727b7e836c855f57` (2026-10-05)
  - `OpenSF-Server` — `https://github.com/TsyVM/OpenSF-Server` @ `c25e19dfff2d4d9532c697bff66e7f1c137628d3` (2026-10-05)
  - `SF-MapEditor` — `https://github.com/TsyVM/SF-MapEditor` @ `b6a03ccf49a34a7528a483cff1d29db2b2cf28891` (2026-10-05)
- Read the two TeamVanilla pages (`https://teamvanilla.dev/sf1sdk.html`, `https://sf.teamvanilla.dev/`,
  plus `/opensf.html` and `/download/`).
- No proprietary or leaked source was downloaded. No original game data was downloaded.
- All build/test commands and their raw output are in `docs/BUILD_AND_TEST_LOG.md` and
  `docs/evidence/`.

---

## 2. Phase 1 — Repository investigation

### 2.1 At a glance

| | OpenSF-Client | OpenSF-Server | SF-MapEditor |
|---|---|---|---|
| Purpose | "Soldier Front Legacy" game client (`legacysf.exe`) | "LegacySFServer" dedicated server + `lsfpack` | Map viewer/editor for SF1 maps |
| Created (GitHub) | 2026-10-05 | 2026-10-05 | 2026-10-05 |
| Commits on `main` | 3 | 3 | 1 |
| Commit authors | "Ty." only | "Ty." only | "Ty." only |
| Branches / tags | `main` only, no tags | `main` only, no tags | `main` only, no tags |
| Tracked files | 488 | 188 | 45 |
| Source LOC (own code) | ~77,700 (Client 45,001 + Shared 23,228 + Server 9,474) | ~32,700 (Shared 23,228 + Server 9,474) + Tools | ~12,300 |
| License | **none** (GitHub API: `license: null`) | **none** | **none** |
| Build system | CMake ≥ 3.28, MSVC C++23, Windows x64 only; Android via `build_apk.py`; Linux/macOS need VanGUI source not in repo | CMake ≥ 3.28, MSVC C++23, Windows x64; Linux/ARM64 via `Tools/build_linux.py` + Zig | CMake ≥ 3.25, MSVC C++23, Windows x64 only; **`vendor/` and `tests/` missing from the repo** |
| Prebuilt binary in repo | none | none | `bin/SFMapEditor.exe` (PE32+ x86-64, 1.55 MB) |
| Vendor payload | 132 MB (`VanGUI` 81 MB prebuilt libs, `ANGLE` 14 MB, `ShaderTools` 36 MB DXC/SPIRV-Cross, `SFSDK`, `stb`, `minimp3`, `Khronos`) | `stb`, `SFSDK` | none (expected, absent) |

**Commit history quality.** All three repositories were uploaded in a single sitting on
2026-10-05. The client's first commit is `.gitattributes` only, the second ("Updated.") adds
the entire codebase, the third edits the README. The server is the same. The MapEditor is one
"Add files via upload" commit. There is no development history, no issue tracker content, no
CI configuration, no tests in the client or server repos. The READMEs still link to the old
repository names (`github.com/tsyvm/soldierfrontlegacy`, `...-server`), which were renamed to
`OpenSF-Client` / `OpenSF-Server`. This is a source *drop*, not an open development project.

**Shared code duplication.** `OpenSF-Client/Shared`, `OpenSF-Client/Server/Source` and
`OpenSF-Client/vendor/SFSDK` are byte-identical to the server repo's copies (`diff -rq`
reported no differences). The client repo is a superset of the server repo.

### 2.2 OpenSF-Client

Layout (from `cmake/Sources.cmake` and the tree):

- `Client/Source/Engine/` — platform (Win32 window, input, gamepad, Android/Linux/macOS window
  files), render device abstraction (`Device.hpp`, 43-line `Device.cpp`), three backends:
  `D3D12/Device12.cpp` (1,779 lines), `D3D11/Device11.cpp` (919), `GLES/DeviceGLES.cpp`
  (1,492), plus `GpuTexture`, `GpuProfiler`, `Audio/Mixer.cpp` (739), `UI/UiLayer.cpp`.
- `Client/Source/Game/` — `App.cpp` (4,640 lines: screens, flow, autotest harness),
  `World/GameWorld.cpp` (2,571: match simulation, prediction, recoil, weapons),
  `Net/Session.cpp` + `SessionTvas.cpp` + `TvasClient.cpp` (1,080 + 1,237 + ...), `Render/`
  (`WorldRenderer.cpp` 926, `FramePipe.cpp` 533, `ModelStage.cpp` 307), `Screens/` (Front,
  Lobby, Shop, Clan, Social, Staff, Options, Replay, Recordings, EventsEditor, ShopEditor,
  Capsule, IdCard, Rewards, Credits, Match, Pages, Common), `Ui/`, `Audio/`.
- `Client/Source/Shaders/world.hlsl` (501 lines) and `post.hlsl` (461 lines): HLSL compiled at
  build time by DXC to DXIL (D3D12) and via SPIR-V to GLSL ES 3.00 (OpenGL/GLES) by
  `Tools/shaders_gen.py`.
- `Shared/` — see 2.4.
- `Server/Source/` — the server core, linked into the client for the "This PC" local host mode
  (`cmake/Client.cmake:37-38`, `LSF_WITH_SERVER=1`).
- `Client/Content/fidelity/` — two PNGs (moon, corona) that are the only "own" art files.
- `Docs/img/` — 10 JPG screenshots of the running game (which show original Soldier Front art
  and maps).

Build facts:

- `CMakeLists.txt:9-13` — C++23, x64 only (`FATAL_ERROR` otherwise).
- `CMakeLists.txt:32` — MSVC-only warning flags (`/W4 /wd... /MP /utf-8 /permissive-`), so the
  CMake build is MSVC-only by construction.
- `CMakeLists.txt:42` — links Windows libraries unconditionally (`winmm windowscodecs ole32
  shlwapi ws2_32 iphlpapi dbghelp winhttp bcrypt crypt32`).
- `cmake/Client.cmake:7` — `find_package(VanGUISDK REQUIRED CONFIG)` against the prebuilt
  `vendor/VanGUI/lib/win-x64/*.lib` (MSVC `/MT`).
- `cmake/Client.cmake:25` — ANGLE import libs `libEGL.lib` / `libGLESv2.lib`, delay-loaded and
  packed into the exe.
- Renderer fallback order is real code: `Client/PC/main.cpp:222-238` tries D3D12 → D3D11 →
  GLES and reports `kRunDeviceFailed` if all fail.
- Linux/macOS: the README states VanGUI must be compiled from source that is **not in the
  repository**; `Client/Desktop/main.cpp` and `Client/Mac/` exist, but there is no Linux build
  script in this repo (the server repo's `Tools/build_linux.py --game` expects a sibling
  `Projects/VanGUI` source tree, which is absent).
- Android: `Client/Android/build_apk.py` (225 lines) builds with the NDK and `aapt2` directly,
  no Gradle. Not tested here (no Android SDK/NDK).

### 2.3 OpenSF-Server

- `Server/Source/` — 9,474 lines: `Server.cpp` (1,848), `Modes.cpp` (1,586), `Match.cpp`
  (1,356), `Staff.cpp` (675), `main.cpp` (617), `Bots.cpp` (499), `Accounts.cpp` (498),
  `Shop.cpp` (430), `Content.cpp` (259), `Social.cpp` (165), `Maps.cpp` (150), `TvasLink.cpp`
  (119), plus headers.
- `Shared/` — identical to the client's (see 2.4).
- `Tools/lsfpack/main.cpp` — pack builder/checker; `Tools/build_linux.py` — Zig cross-compiler
  driver for Linux x86-64 / ARM64.
- `Server/Distro/` — `README.txt` (owner guide), `CHANGELOG.txt`, systemd unit, `Containerfile`
  (Debian 12-slim, libcurl, non-root user, UDP 27240).
- Build: `CMakeLists.txt:12` x64 only, `:30` MSVC flags, `:53` `LegacySFServer` executable.
  The documented Linux path is `Tools/build_linux.py` with Zig (not CMake).

### 2.4 Shared code (both repos)

`Shared/Engine/` — core (log, time, strings, filesystem, config, crash handler, XML, JSON,
 crypto, Ed25519, embedded resources), `Net/` (Socket, Connection, NetHost, Https),
`Physics/CollisionMesh.cpp`, `Asset/` (ImageDecode, ModelFile, TextureFile).

`Shared/SF/` — Soldier Front format loaders on top of the vendored SFSDK: `Data`, `Image`,
`Lma` (animation clips), `Level`, `Model`, `UiData`, `ClanMarks`, `Tables`, `SoundTables`.

`Shared/Game/` — the actual game rules shared by client and server: `Rules` (modes, ranks,
forces, weapons, loadouts, channels, clans, scoring), `Modes` (12 game types), `Movement`
(Quake-style deterministic movement), `Ballistics`, `Navigation` (nav grid for bots), `Items`,
`Wear`, `Shop`, `Registry` (server content packs), `Replay`, `Events`, `Protocol` (all
messages), `Tvas*` (TeamVanilla account service client), `Pack`/`PackMount`.

`vendor/SFSDK/` — the "SF1SDK" data readers (see 2.6). 16 `.cpp` files under
`src/data/` (sff, mrg, archive, asset_library, map, cft, msf, wld, env, worldscript, xml, osf,
map_bundle, tga, dds, cfg) plus headers. `src/patch/client_fix.cpp` and runtime headers are
present but not compiled by either CMakeLists.

### 2.5 SF-MapEditor

- 12,320 lines of C++23 in `src/` (`app/Editor.cpp` 62 KB, `ui/Panels.cpp` 97 KB,
  `render/Renderer.cpp` 39 KB, `scene/Gameplay.cpp`, `scene/MapLoader.cpp`, `app/Export.cpp`,
  `app/Project.cpp`, `ui/Gizmo.cpp`, ...). Direct3D 11 + VanGUI.
- **Cannot be configured or built from the repository**: `CMakeLists.txt:19` does
  `add_subdirectory(vendor/SFSDK)` and `:23` `find_package(VanGUISDK REQUIRED CONFIG)`, but
  the repo has no `vendor/` directory and no `tests/` directory. The README admits this
  (`README.md:276`: "`vendor/` and `tests/` are not in this archive").
- A prebuilt `bin/SFMapEditor.exe` (x86-64 Windows GUI) is committed. It cannot be run here
  (no Windows, no Wine).
- Its value to Frontborne is as a **format reference**: `src/scene/MapLoader.cpp`,
  `src/scene/Gameplay.cpp`, `src/app/Export.cpp` show how `.sff` map archives, world scripts
  and `area_NNN.sff` patch archives are structured. Same license problem: no license.

### 2.6 TeamVanilla pages and SF1SDK

- `https://teamvanilla.dev/sf1sdk.html` describes SF1SDK as a C++23 SDK for Soldier Front 1:
  a data library (map archive, model, data table, packet frame readers) and a header-only
  runtime layer for in-process modding of the retail x86 client. It states "Unverified values
  are declared but return an error instead of a guess" and "No ripped Dragonfly assets are
  shipped with this SDK".
- The vendored `vendor/SFSDK/README.md` matches that description: it claims unit tests with
  Catch2, a "zero-parse-failure gate" over 1,833 `.sff` files (`README.md:66`), and marks
  `net/` as "mostly TODO" (`README.md:87`). **The tests, tools, CSVs, examples and CMakeLists
  it describes are not in the vendored copy** — only `include/` and `src/data/` (plus
  `src/patch/client_fix.cpp`) are present. The claims cannot be verified from the repo.
- `https://sf.teamvanilla.dev/` is the distribution site for "Soldier Front Legacy" (build 1,
  protocol 25, 11 Dec 2026): Windows/Linux/Android game downloads, Windows/Linux server
  downloads, a TeamVanilla account service, server list and control panel. The Android APK
  (1.19 GB) is described as carrying "the Soldier Front game data inside the package". The
  site says the game "plays Soldier Front's own maps, weapons, soldiers, sounds and lobby art,
  read from the game's data where it lies" and that "Its names, art and game data are theirs"
  (Dragonfly GF). No license is offered for any of it.
- `https://teamvanilla.dev/opensf.html` lists OpenSF status as "Finished" and links to the
  same two GitHub repos.

### 2.7 Licensing and provenance (Phase 1 conclusion)

| Component | Origin | License | Can Frontborne reuse? |
|---|---|---|---|
| OpenSF-Client / OpenSF-Server / SF-MapEditor own code | TeamVanilla / TsyVM, 2026 | **None (all rights reserved)** | **No**, not without written permission |
| `vendor/VanGUI` (prebuilt libs + headers + backends) | TeamVanilla fork of Dear ImGui | MIT (`vendor/VanGUI/LICENSE`, `NOTICE`) | Yes, under MIT terms (but Windows/Android prebuilt only) |
| `vendor/ANGLE` | Google/Chromium | BSD-3-Clause (`vendor/ANGLE/LICENSE`) | Yes |
| `vendor/stb`, `vendor/minimp3` | Sean Barrett / lieff | Public domain / MIT / CC0 | Yes |
| `vendor/ShaderTools` (DXC, SPIRV-Cross) | Microsoft / Khronos | NCSA / Apache-2.0 (`LICENSE-DXC.txt`, `LICENSE-SPIRV-Cross.txt`) | Yes (build tools) |
| `vendor/Khronos` headers | Khronos | Apache-2.0 (header text) | Yes |
| `vendor/SFSDK` (SF1SDK data readers) | TeamVanilla | **None in repo** | **No**, not without permission |
| `Shared/Game/SfWeapons.inl`, `SfItems.inl`, `WeaponIdsV5.inl`, `RetiredWeapons.inl`, rank/force/mode tables | Generated from the retail client's `weapon.kst`, `recoil.kst`, item tables (`SfWeapons.inl:1` "GENERATED by Tools/sf_weapons.py from the client's weapon.kst and recoil.kst") | Derived from Dragonfly data; no license | **No** — treat as proprietary-derived data |
| `Docs/img/*.jpg` screenshots | Captures of the running game with original SF1 art/maps | Dragonfly/TeamVanilla | **No** |
| `Client/Content/fidelity/*.png`, icons | TeamVanilla (moon/corona may be derived) | None stated | Do not reuse |
| Original Soldier Front client (`soldierfront.exe`, `data/*.sff`, ...) | Dragonfly GF / NHN USA / Aeria | Proprietary, not distributed by them today | **No** — only the owner's own legally obtained copy, for personal study, never redistributed |

**Original client files vs community software.** The repositories contain *no* original
Soldier Front executable or `.sff` archives (`.gitignore` excludes `/data/`). They do contain
community-written source, community screenshots, and data tables generated from the original
game's files. The original client itself is a separate, proprietary product that the owner
must supply from their own copy.

---

## 3. Phase 2 — Historical research (ijji / Aeria era, 2007–2015)

This section is based on web research (Internet Archive metadata, Wayback availability API,
Wikipedia, MobyGames, GameFAQs, old forum posts). Items marked *unverified* could not be
confirmed from a primary source in this round.

### 3.1 Timeline

| Date | Event | Source |
|---|---|---|
| 2004-07 | *Special Force* launches in Korea (Dragonfly GF, published by Neowiz/Pmang) | Wikipedia, MobyGames |
| 2007-02-14 | North American launch as **Soldier Front** on ijji.com (NHN USA) | GameFAQs, MobyGames |
| 2009-07-14 | Korean client gets a major UI/graphics refresh | Wikipedia |
| 2011 | Aeria Games acquires ijji (announced 2012-01-05, completed 2012) | BusinessWire via Wayback, Wikipedia |
| 2012-07 | ijji portal shuts down; Soldier Front moves to Aeria Games | Wikipedia, GamesBeat |
| 2015-08/09 | Aeria closes **Soldier Front 2** (sequel, UE3) | Wikipedia, SteamDB |
| **2016-01-29** | Aeria shuts down **Soldier Front 1** (NA) | mmos.com, mmohuts.com, Wikipedia (secondary sources) |
| 2023-02-28 | Aeria Games portal closes (gamigo) | rip.so |
| 2026 | *Special Force Remastered* (Dragonfly, UE5, F2P) on Steam/Epic | Steam, Epic, press |

No official free re-release of the 2007–2015 North American client exists. The game is not
sold or distributed by its rights holders today.

### 3.2 Legitimate historical archives found

| Item | URL | Date | Size | Contents | Status |
|---|---|---|---|---|---|
| `soldierfront_us_downloader` | https://archive.org/details/soldierfront_us_downloader | uploaded 2024-12-05 | 462 KB | Aeria-era **installer stub/downloader** (`soldierfront_us_downloader.exe`), not the full client | Downloadable; copyrighted, no license |
| `sf_20240416` | https://archive.org/details/sf_20240416 | uploaded 2024-04-16 | 248.5 MB | **Special Force Thai v.1060** CD ISO (`SF.ISO`, 226.9 MB) + readme + ImgBurn installer | Downloadable; copyrighted, different regional publisher/version |
| `spf_20220422` | https://archive.org/details/spf_20220422 | metadata date 2003-05-18 | 276.9 MB | "special force 1 2003" — contents **unverified** | Downloadable; likely SEA/PH disc |
| `u_sf2007_reverse_new`, `u_sf2007_reverse_new_202610` | https://archive.org/details/u_sf2007_reverse_new | uploaded 2026-10-31 | 270–465 MB | "SF 2007 server emulator / client emulator, source included (Python)" — contents **unverified**, may include a 2007 client or only emulator + source | Downloadable; provenance unclear |
| CNET listing "Soldier Front Client" (publisher NHN USA, 2011) | https://download.cnet.com/soldier-front-client/3000-7441_4-10596639.html | listing | — | Old listing page; whether the binary is still served is **unverified** | Do not rely on it |

**Not found:** a verified full **ijji/Aeria North American** client installer (2007–2015) on
archive.org with a file manifest. The 2013 Aeria client (`USF_20130717.zip`) is referenced in
forum posts but was not located on a legitimate archive in this round.

**Legal status:** every item above is copyrighted Dragonfly/NHN/Aeria material uploaded by
third parties. None is licensed for redistribution or reuse. The 2015 RaGEZONE "Soldier Front
1 Server files" release is explicitly described by its posters as a copy of the original
server binaries (leaked), and is out of scope for Frontborne.

### 3.3 Archived publisher sites

Confirmed to exist via the Wayback availability API (page contents could not be fetched in
this round; *unverified* beyond existence):

- ijji: `http://sfront.ijji.com/` — snapshot `http://web.archive.org/web/20091222151824/http://sfront.ijji.com/`;
  another cited by MobyGames: `https://web.archive.org/web/20111015130356/http://sfront.ijji.com/`.
  URL scheme used `.nhn` pages (`index.nhn`); client downloads were under
  `http://www2.ijji.com/downloads.nhn#u_sf` (anchor `u_sf`).
- Aeria: `http://soldierfront.aeriagames.com/` — snapshot
  `http://web.archive.org/web/20140115052016/http://soldierfront.aeriagames.com/`.
- ijji installation used **"ijji Reactor"**, a browser-embedded downloader/launcher
  (secondary sources: forum guides). No official patch-notes archive or manual page was
  verified.

### 3.4 Documented file formats

| Format | What is known | Source quality |
|---|---|---|
| `.sff` | Main container archive, per content folder (`area_001.sff`, `force_001.sff`, `menu_001.sff`, `effect_*.sff`, `sound_*.sff`, `weapon_*.sff`). Contains named files (maps `.map`, world `.wld`, textures `.tga`, models, scripts). Internal layout is not officially published; community unpackers exist (2011 MPGH, elitepvpers). | Community-documented; the OpenSF SFSDK implements a reader (`vendor/SFSDK/src/data/sff.cpp`) |
| `area_NNN.sff` patches | The retail client is patched by numbered `area_002` … `area_047` archives; a higher number wins. `option/datafilelist.txt` lists shipped archives; `Version.ini` and `update.u` exist in the client root. | SF-MapEditor README; forum posts (RaGEZONE). Exact manifest format **not publicly documented** |
| `.mrg` | Archive format; QuickBMS script `special_force_mrg.bms` by Luigi Auriemma exists. | Community tool |
| `.lma` / `.fxm` / `.fxa` | Model/animation formats. A 2021 ZenHAX thread states there was no public tool or spec. OpenSF implements `.lma` reading (`Shared/SF/Lma.cpp`). | Community, incomplete |
| `.wld`, `.osf`, `.cft`, `.msf`, `.kst`, `.cfg` | World, prop setup, model/scene, config and weapon/recoil tables. OpenSF has readers for all of these (`vendor/SFSDK/src/data/`), but no public byte-level spec was found. | Only the OpenSF source itself |
| `datafilelist.txt`, `Version.ini`, `update.u` | Patch manifest files in `option/`; no public format spec found. | Forum posts only |

### 3.5 Install directory structure (North American client)

- **ijji era (2009–2011):** `...\ijji\ENGLISH\u_sf\data` with subfolders `area`, `effect`,
  `force`, `menu`, `sound`, `weapon` (and `lobby`), holding `*_NNN.sff` archives
  (elitepvpers "Soldier Front Data Files Explained", 2010). `area_001.sff` ≈ 221.5 MB,
  `force_001.sff` ≈ 42.0 MB, `menu_001.sff` ≈ 22.7 MB.
- **Aeria era (2013 client `USF_20130717.zip`):** root files `soldierfront.exe`,
  `DFLauncher.exe`, `launcher.exe`, `quietusvs.ini`, `update.u`, `avital\config.ini`
  (`URL1=http://<server>/SoldierFrontUS/release/`), `option\Version.ini`,
  `option\datafilelist.txt` (RaGEZONE threads). `soldierfront.exe` was launched with a
  `"UID|HASH|USN|USERNAME"` argument.
- **Not verified:** a literal `config.cfg` in the install root, the exact `lobby` folder name,
  or the ijji Reactor on-disk layout.

### 3.6 Provenance summary for Phase 2

- **Original publisher material:** `soldierfront.exe`, `DFLauncher.exe`, all `data/*.sff`,
  maps, models, textures, sounds, lobby art, the ijji/Aeria websites and installers. Copyright
  Dragonfly GF / NHN USA / Aeria Games. Not licensed for redistribution.
- **Community software:** SFF unpackers/packers, QuickBMS scripts, OpenSF, SF-MapEditor,
  SF1SDK, SFEncyclopedia. Each has its own (or no) license.
- **Frontborne rule:** do not download, ship or derive assets from any of the original
  material. If the owner wants to study their own legally obtained copy, that stays on their
  machine and is never committed.

---

## 4. Phase 3 — Technical audit

Status legend: **Verified** = read in source and/or exercised by our harness; **Read only** =
source read, not executed; **External** = depends on a service or data we do not have.

### 4.1 Graphics engine and rendering pipeline

- Custom renderer behind an abstract `eng::Device` (`Client/Source/Engine/Render/Device.hpp:207-290`):
  `Api { Default, D3D11, D3D12, GLES }`, resources (Texture, Buffer, Program, BlendState,
  RasterState, DepthState, Sampler), frame begin/present, capture, GPU timer queries.
- Three backends: D3D12 (1,779 lines), D3D11 (919), GLES (1,492, used for Windows via ANGLE,
  Android, Linux, macOS). Fallback chain in `Client/PC/main.cpp:222-238`.
- World shader `world.hlsl` (501 lines): lightmapped geometry, sky box, skinned models
  (128-bone palette), sun shadow map, fog, time-of-day grading, "fidelity" sky/water.
  `post.hlsl` (461 lines): post-processing (`FramePipe.cpp`, 533 lines).
- `WorldRenderer.cpp` (926 lines) draws SF1 maps from the player's data; `ModelStage.cpp`
  (307) draws skinned characters and first-person arms.
- UI is VanGUI (Dear ImGui fork) with DX11/DX12/OpenGL backends compiled from source.
- **Assessment:** real, substantial, modern code. **Not reusable** without permission, and it
  is built around reading SF1's proprietary map/model formats. **Not verified by running**:
  we could not build or launch the client here.

### 4.2 Map loading and collision

- Format readers in `vendor/SFSDK/src/data/` (map, wld, env, worldscript, osf, cft, msf,
  map_bundle, xml) and `Shared/SF/Level.cpp`.
- Collision: `Shared/Engine/Physics/CollisionMesh.cpp` — static triangle mesh with a BVH
  (binned SAH), box sweep via SAT in time, ray trace, surface tags (ladder, etc.).
  **Verified** by our harness on a synthetic floor: ray hit at fraction 0.5, box sweep hit,
  `settle_spawn` rests the feet at 0.25 cm (skin).
- Navigation: `Shared/Game/Navigation.cpp` builds a walkable grid graph from the collision
  mesh (`NavGraph::build`, line 69), A* path finding (`find_path`, line 362), path follower
  (`NavFollower::steer`, line 434) for bots.
- **Assessment:** well-engineered generic collision/navigation code. Cannot load a real map
  here because no SF1 data is available.

### 4.3 Character models and animation

- `Shared/SF/Model.cpp`, `Shared/SF/Lma.cpp` (animation clips), `vendor/SFSDK` msf/cft
  readers, `Client/Source/Game/Render/ModelStage.cpp` (skinning), `World/Arms.cpp` (first-person
  arms), `World/Death.cpp`, `World/TouchControls.cpp`.
- **Read only.** Cannot be verified without original model files.

### 4.4 Weapon mechanics and recoil

- Weapon definitions: `Shared/Game/Rules.hpp` `WeaponDef` (damage, head/leg multipliers, range,
  falloff, rpm, magazine, reload/draw time, spread cone, recoil up/side/recover, move speed,
  grip, scope, pellets, grenade data). Base roster generated into `Shared/Game/SfWeapons.inl`
  from the retail `weapon.kst` / `recoil.kst`.
- **Verified by harness:** 82 base weapons (29 rifle, 11 SMG, 10 sniper, 4 MG, 5 shotgun,
  7 pistol, 11 melee, 5 throwing), 4 issued, 15 scoped, 44 automatic; no duplicate ids or
  models; all firearms have rpm and magazine > 0; M4A1 id 10, damage 32, rpm 780, magazine 30,
  speed 0.95; AWP scoped with double zoom.
- Ballistics: `Shared/Game/Ballistics.cpp` — three hit boxes (head/chest/legs), wall
  penetration by class (sniper 60 cm, MG 48, rifle 40, SMG 24, pistol 20, shotgun/blade/grenade
  0), damage falloff through walls. **Verified by harness** (values above; `wall_damage_scale`
  1.0 at 0 cm, 0.4 at the limit; `ray_soldier` hits chest at 280 cm and head at y=172, misses
  above the head).
- Client-side recoil/spread logic in `Client/Source/Game/World/GameWorld.cpp:1553-1584,
  1868-1870` (cone growth per shot, recovery, view kick). **Read only.**
- **Assessment:** the rules model is clear and testable. The numbers are derived from
  proprietary tables, so Frontborne must define its own weapon stats.

### 4.5 Movement and physics

- `Shared/Game/Movement.cpp` / `.hpp`: deterministic Quake-style movement — AABB hull
  (half-width 18 cm, stand 178, crouch 141, tuck 118), friction, ground accel, air control,
  step-up 45 cm, slope limit 47°, ladders, crouch-jump ("K-jump"), fall damage.
- **Verified by harness** on a flat floor at 128 Hz:
  - `settle_spawn` → feet 0.25 cm above floor.
  - Run reaches exactly 708.0 cm/s; 2 s distance 1,389.7 cm; stays on the floor.
  - Standing jump apex 118.6 cm (theory 118.3 = v²/2g); leaves and lands.
  - Crouch-jump apex 178.6 cm (+60.0 cm).
  - Walk speed 389.4 cm/s (= 708 × 0.55); speed scale 0.95 → 672.6 cm/s.
  - Fall damage 600 cm → 40 (20 with −50% fall-damage parts).
  - 34/34 harness checks pass.
- **Assessment:** the strongest reusable *idea* in the codebase. Deterministic shared
  movement is exactly what a competitive FPS needs. The code itself is unlicensed.

### 4.6 Client-server architecture and network sync

- Transport: custom reliable UDP over Winsock/POSIX sockets (`Shared/Engine/Net/Socket.cpp`,
  `Connection.cpp`, `NetHost.cpp`). Packet header `'LSF1'` magic, types Connect/Accept/Deny/
  Data/Disconnect, session key, 16-bit sequence + ack + 32-bit ack bits, reliable message ids
  with resend, RTT/loss stats (`Connection.hpp:7-15, 37-127`).
- Protocol: `Shared/Game/Protocol.hpp` — one `Msg` enum (client→server 1.., server→client
  64..), every message a struct with a single `serialize(S&)` used for both directions
  (`Protocol.hpp:1-10`), `proto::encode` / `proto::decode` with a one-byte id
  (`Protocol.hpp:301-313`). Protocol version 25, build 1 (`Rules.hpp`).
- **Verified by harness:** Hello, ServerInfo, ChangeRoom (with RoomSettings), Snapshot
  round-trip byte-for-byte; truncated ServerInfo is rejected cleanly.
- Sync model: client sends `Input` every tick (unreliable) and `Shoot` (server checks);
  server sends `Snapshot` (unreliable) with per-player position, velocity, yaw/pitch, flags,
  health, weapon (`Protocol.hpp:1029-1048`). Client predicts its own movement with the same
  `simulate_move`; server validates with the same function.
- Server loop: single thread, `tick()` at 120 Hz (`Server.cpp:138-147`), one `Server` object
  with `peers_` and `rooms_` maps (`Server.hpp:410-411`).
- **Assessment:** a clean, modern design, well above typical hobby projects. **Not verified
  end-to-end**: no client binary and no TeamVanilla account, so no live match was run.

### 4.7 Rooms, channels, matchmaking

- Channels: `ChannelDef` (`Rules.hpp`), 8 kinds (Training, Officers, Sharpshooter, ClanWar,
  Scrim, Free, Event, Staff), rank/K-D gates, capacity, per-channel modes/maps; stored in
  `channels.cfg`, editable in-game by staff (`Server.cpp:300-303`). Default 13 channels
  generated by `--defaults` (verified: `channels.cfg` created with `Training Room (ch 1)` etc.).
- Rooms: `RoomSettings` (mode, map, max players, goal, minutes, third person, observers,
  join-in-progress, team balance, time of day, bots, bot skill, no-snipers, clan battle),
  `sanitize()` clamps bad values (**verified**: 99 players → 16, goal 0 → 1, minutes 0 → 1,
  200-char title → 32). Rooms live in `Server::rooms_`; `QuickJoin` scans rooms
  (`Server.cpp:586-589`).
- Matchmaking: **no global matchmaking service.** Players browse a server list and rooms
  inside a server. The public server list, registration and heartbeat are TeamVanilla's
  (`TvasLink.cpp`, `Tvas.hpp:26` `https://api.teamvanilla.dev/`). **External dependency.**

### 4.8 Game modes

- 12 modes (`Mode` enum, `Rules.hpp`; `mode_info` table): Team Battle (with Destroy/Take
  Back/Escape/Dual missions), Team Deathmatch, Single Battle, Sniper, Capture the Captain,
  Captain, Horror, Training, Team Slayer, Occupy, Horror Mode 2, Pirate. **Verified by
  harness**: all 12 present with names, short names, team/round/respawn flags and goal types.
- Rules implemented server-side in `Server/Source/Modes.cpp` (1,586 lines) and
  `Server/Source/Match.cpp` (1,356 lines); shared constants in `Shared/Game/Modes.hpp`
  (plant 5 s, defuse 7 s, fuse 35 s, captain HP 1000, host zombie 1500 HP, etc.).
- **Read only** beyond the table checks. The mode code is the largest single piece of game
  logic in the repos.

### 4.9 Inventory, equipment, weapon customization, shop

- Loadout: 6 cells (primary, sidearm, melee, 3 throwables) (`Rules.hpp` `kLoadoutSlots`).
  **Verified**: starter kit = M4A1, Glock23, M9, Knife, M67 Grenade, two empty throwable cells.
- Items, wear (durability), mending, selling back: `Shared/Game/Items.cpp`, `Wear.cpp`,
  `Shop.cpp`; server shop `Server/Source/Shop.cpp` (430 lines) with `shop.cfg` (verified:
  `--defaults` writes a 4.3 KB catalog with 12 capsules).
- Weapon customization: protocol version 21 comment says "no weapon upgrades (attachments,
  enchanting, elements and what they carried)" were removed (`Rules.hpp` protocol history).
  So **weapon customization is not present** in the current build; only skins (`WeaponDef::skin`)
  and server content packs (`Registry.cpp`, `Pack.cpp`, `lsfpack`).
- **Assessment:** shop/inventory logic exists but is tied to TeamVanilla's SP/Coins economy
  and account service.

### 4.10 Account progression, ranking, clans, persistence

- Ranks: 75 ranks (Private … General of the Army), XP thresholds (`Rules.cpp`), **verified**
  `rank_count() == 75`, `rank_for_xp(rank_xp(10)) == 10`. Match XP/SP formulas in `Rules.cpp`.
- **Universal account data is not in these repos.** Sign-in, rank, record, SP, Coins, base
  items, clans, friends and mail are kept by TeamVanilla at `api.teamvanilla.dev`
  (`Tvas.hpp:26`, `Shared/Game/Tvas*.cpp`, `Client/Source/Game/Net/TvasClient.cpp`). The
  server only holds a short-lived signed ticket and per-server data.
- Per-server persistence: plain-text `.cfg` files — `accounts/<id>.cfg` (`Accounts.cpp:385-432`),
  `reports.cfg`, `channels.cfg`, `games.cfg`, `staff.cfg`, `shop.cfg`, `server.cfg`,
  `server.key` (Ed25519 key, generated on first run — **verified**: 64-hex public key printed
  by `--check`). No SQL database.
- Clans: `Shared/Game/Rules.hpp` (ranks, powers, emblem layers), `Shared/SF/ClanMarks.cpp`,
  `Server/Source/Social.cpp`, `Client/Source/Game/Screens/Clan.cpp` (899 lines). Clan data
  lives in TeamVanilla's service.
- **Assessment:** progression/ranking/clans are **not self-contained**; a new project must
  build its own account and persistence service.

### 4.11 Dedicated servers, bots and AI

- Dedicated server: `LegacySFServer` built and **run** here (Linux x86-64 via Zig 0.15.2):
  `--help`, `--defaults`, `--check` all work. `--check` refuses to start without `server_id`
  (exit 1) and without a Soldier Front `data` folder (exit 1), with clear messages. A dedicated
  server **cannot start without registration** with TeamVanilla's control panel
  (`Server/Distro/README.txt` §3; `main.cpp:343-369`). **External dependency.**
- Bots: `Server/Source/Bots.cpp` (499 lines) — `add_bots`, `bots_tick`, `bot_goal`,
  `bot_fire`, `bot_think`, using `NavGraph`/`NavFollower`; four skill levels (Easy, Normal,
  Hard, Target). **Read only** (needs map data to run).
- **Assessment:** bots are objective-aware on paper; cannot be tested without SF1 maps.

### 4.12 Performance

- Client: frame limit 30–360 (default 144), vsync, GPU profiler (`GpuProfiler.cpp`), D3D12
  primary with D3D11/GLES fallback. The site claims 141 fps at 1080p on DX12 — **not verified**.
- Server: single-threaded 120 Hz tick, 128 max players default, 16 per room. No benchmark run
  (needs data and clients).
- Target hardware (Ryzen 5 1500, GTX 1650 Super 4 GB, 16 GB RAM, Windows 10 Pro) is far above
  what either the original SF1 (DirectX 9, 32 fps cap) or OpenSF needs. **No measurement was
  possible here** (no GPU, no Windows, no game data).

### 4.13 Compile/test completeness and legal reuse

| Component | Compiles here? | Runs here? | Legally reusable? |
|---|---|---|---|
| OpenSF-Server (Linux, Zig) | **Yes** — 73/73 files, `LegacySFServer` 2.9 MB, `lsfpack` 2.0 MB | Partly: `--help`, `--defaults`, `--check`; full start blocked by missing SF data + TeamVanilla registration | **No** (no license) |
| OpenSF-Server (CMake/MSVC) | No (Linux g++ rejects MSVC flags; needs MSVC + Windows SDK) | — | No |
| OpenSF-Client (Windows) | No (MSVC + Windows SDK + VanGUI `.lib`; not available here) | No | No |
| OpenSF-Client (Linux) | No (VanGUI source not in repo) | No | No |
| SF-MapEditor | No (`vendor/` and `tests/` missing; MSVC/D3D11/Win32 only) | No (prebuilt Windows exe only) | No |
| Shared rules/movement/collision/protocol (via server objects) | **Yes** | **Yes** — 34/34 harness checks | **No** (no license) |
| VanGUI, ANGLE, stb, minimp3, DXC, SPIRV-Cross, Khronos | (not built here) | — | **Yes** (MIT/BSD/zlib/Apache/NCSA) |

---

## 5. Phase 4 — Practical engineering

Full command log: `docs/BUILD_AND_TEST_LOG.md`. Raw logs: `docs/evidence/`.

### 5.1 Environment

Ubuntu 24.04.5, 2 vCPU, 3 GB RAM, no GPU, no Windows, no Wine, no MSVC, no Android SDK.
Installed for this round: CMake 4.5.1 (pip, user), Zig 0.15.2 (official tarball, `/tmp/zig`).

### 5.2 What was attempted and what happened

1. **OpenSF-Server, CMake + g++ (Unix Makefiles):** configure succeeds; build fails at once
   because the CMakeLists passes MSVC flags (`/W4`, `/wd4100`, ...) to g++ (`c++: fatal error:
   cannot specify '-o' with '-c' ... with multiple files`). Expected: the project is MSVC-only.
2. **OpenSF-Server, `Tools/build_linux.py` + Zig 0.15.2, x86_64:** **success** — 73 of 73
   files compile, links `LegacySFServer` (2.9 MB) and `lsfpack` (2.0 MB). No source changes
   were needed.
3. **Server runtime checks:** `--help` OK; `--defaults` creates `server.cfg`, `channels.cfg`,
   `staff.cfg`, `shop.cfg`, `accounts/`, `packs/`, `recordings/`, `logs/`, `weapons/`, `maps/`,
   `chars/`; `--check` generates `server.key` and refuses without `server_id` (exit 1); with a
   fake `server_id` it refuses because `data/` is not a Soldier Front data folder (exit 1),
   and logs "no bots, everyone sent to everyone". No crash, no network call in `--check`.
4. **OpenSF-Client, CMake + g++:** configure fails at `enable_language(RC)` — no resource
   compiler on Linux. Even with one, the build is MSVC/Win32-only. The client repo has no
   Linux build script; the server repo's `build_linux.py --game` needs a VanGUI source tree
   that is not in either repo.
5. **SF-MapEditor, CMake + g++:** configure fails at `project(... RC)` (no RC compiler);
   additionally `vendor/SFSDK`, `vendor/VanGUI` and `tests/` are absent from the repo.
6. **Independent diagnostic harness** (`tools/diag/main.cpp`, `tools/diag/run_diag.sh`):
   links the compiled `Shared/` objects from step 2 and tests rules, protocol, ballistics,
   collision and movement. **Result: 34 passed, 0 failed** (`docs/evidence/diag-output.txt`).
   - Two initial "failures" were mistakes in the harness, not the code: grenades legitimately
     have 0 damage (they use blast radius), and the first movement test started the hull
     exactly touching the floor instead of using `settle_spawn`. Both were fixed in the
     harness; the code was not changed.
   - `ray_soldier` returns the chest entry face at 280 cm for a soldier 300 cm away (chest
     half-depth 20 cm), which is correct.

### 5.3 What could not be built or verified, and why

| Item | Missing |
|---|---|
| OpenSF-Client Windows build | MSVC (Visual Studio 2022/2026) + Windows SDK + DirectX headers; Windows x64 machine |
| OpenSF-Client Linux/macOS build | VanGUI source (not in repo) |
| OpenSF-Client Android build | Android SDK/NDK/JDK (not installed) |
| SF-MapEditor build | `vendor/SFSDK`, `vendor/VanGUI`, `tests/scene_selftest.cpp` (not in repo) + MSVC/D3D11 |
| Running any real match | Soldier Front client `data/` folder (proprietary, owner must supply) + TeamVanilla account/registration |
| Running the prebuilt `SFMapEditor.exe` | Windows or Wine |
| Performance measurements | GPU/Windows machine and game data |

### 5.4 Files added to this repository in this round

- `docs/RESEARCH.md` (this report)
- `docs/BUILD_AND_TEST_LOG.md` (commands, results, fixes)
- `docs/evidence/*` (raw logs and harness output)
- `tools/diag/main.cpp`, `tools/diag/run_diag.sh` (research harness; not game code)
- `README.md`, `.gitignore`

No source from the community projects was copied into this repository.

---

## 6. Phase 5 — Recommended direction

### 6.1 Is the community architecture a useful base?

**As a codebase: no.** Reasons, with evidence:

1. **No license** on any of the three repos (GitHub API `license: null`). Reuse is legally
   blocked until the author grants a license in writing.
2. **It is a reconstruction of a proprietary game, not an original one.** It reads SF1's
   proprietary data formats and ships tables generated from SF1's `weapon.kst`/`recoil.kst`
   (`SfWeapons.inl:1`), plus SF1 names, ranks, forces, modes and UI flow. Building Frontborne
   on it would inherit both the copyright exposure and the "clone" identity.
3. **It depends on a closed third-party service.** Sign-in, profiles, ranks, SP, items,
   clans, friends, mail and the server list all live at `api.teamvanilla.dev`
   (`Tvas.hpp:26`); a dedicated server will not start without registration. Frontborne would
   be renting its core loop from a competitor's service.
4. **It cannot be built or tested from the repos alone.** Client needs MSVC + VanGUI prebuilt
   libs; MapEditor is missing `vendor/`; server needs SF1 data to start.

**As a reference: yes, very useful.** The *design ideas* are sound and worth learning from
(not copying):

- deterministic shared movement (`simulate_move`) used by both client prediction and server
  validation;
- one `serialize()` per message struct used for both encode and decode, with a stable message
  id table;
- reliable-UDP layer with sequence/ack bits and reliable message ids;
- single-threaded 120 Hz server tick with rooms as the unit of simulation;
- BVH triangle collision mesh + grid navigation graph for bots;
- data-driven weapon definitions and mode tables;
- staff roles, channels, server-side validation of shots and match reports.

### 6.2 Engine comparison for Frontborne's priorities

Priorities: low hardware requirements (target: Ryzen 5 1500, GTX 1650 Super 4 GB, 16 GB RAM,
Windows 10; ideally integrated GPUs later), responsive competitive multiplayer, room-based
matchmaking, authoritative dedicated servers, customizable gameplay, maintainable source,
minimal running cost, future cross-platform, original identity with independently created
assets.

| | **C++ + SDL3 + OpenGL 3.3 (or raylib)** | **Godot 4.x** | **Unreal Engine 5.x** |
|---|---|---|---|
| License / cost | SDL3 zlib, raylib zlib, OpenGL royalty-free; no revenue share | MIT; no revenue share | Free under $1M lifetime gross per product; 5% royalty above $1M (3.5% with Launch Everywhere with Epic); seat fees only for non-game use over $1M/yr |
| Minimum hardware | Very low: OpenGL 3.3 / GLES 3.0 runs on almost anything from ~2010; tiny binary (a few MB) | Low with Compatibility renderer (OpenGL 3.3 / GLES 3.0, 4 GB RAM editor); Forward+ needs Vulkan 1.0 | High: DX11/DX12 GPU, 8+ GB RAM, large installs, heavy editor; the 1650 Super runs it but with much less headroom |
| Competitive netcode fit | Full control: custom UDP, prediction, lag compensation, tick rate — exactly what a tactical FPS needs | Good: ENet high-level multiplayer built in; low-level UDP possible via GDExtension; rollback/prediction must be written or added | Excellent built-in replication, but built around UE's movement/character stack; custom competitive netcode means fighting the framework |
| Authoritative dedicated server | You write it (C++), runs headless on a tiny VPS or ARM board; cheapest option | Headless export runs on Linux; server binary larger; GDScript/C# or C++ via GDExtension | Dedicated server builds exist; heavier CPU/RAM footprint and larger downloads |
| Room-based matchmaking | Simple: your own lobby server + room list; no external service | Same; can use Steam/EOS or your own | Same; Epic Online Services available but optional |
| Customizable gameplay | Maximum: every line is yours | High: GDScript/C#/C++ (GDExtension), MIT engine can be forked | High but complex C++ and Blueprint split; engine upgrades are heavy |
| Maintainable source | Small codebase you fully own; needs discipline (you build the engine layer) | Very maintainable; large community, docs, editor tooling | Large, complex codebase; upgrades between major versions are costly |
| Running cost | Minimal: one small VPS per region; no per-seat or revenue fees | Minimal: same, slightly larger server binaries | Minimal in fees under $1M, higher in server resources and team time |
| Cross-platform future | SDL3: Windows, Linux, macOS, Steam Deck; mobile possible with GLES | Windows, Linux, macOS, Android, iOS, Web — best out-of-the-box reach | Windows, consoles, mobile; Linux/macOS export possible but less common |
| Original identity / assets | Fully original by construction; no engine "look" | Fully original; 3D asset pipeline needs Blender (free) | Strong asset pipeline, but UE's default look and marketplace assets are recognizable |
| Team fit (small team, C++ already in use) | Best if the owner is comfortable in C++; more engine work up front | Best if the owner wants an editor and faster iteration with less C++ | Overkill for a small team targeting low-end PCs |

### 6.3 Recommendation

**Start fresh. Build Frontborne as an original game in C++20 on SDL3 + OpenGL 3.3 (with a
GLES 3.0 path for later mobile), with a custom authoritative UDP server in the same codebase
(or a shared rules library), and a small lobby/account service you own.**

Why this fits the stated priorities best:

- **Low requirements:** OpenGL 3.3 is the same class of renderer the original SF1 used
  (DirectX 9), and the GTX 1650 Super will run it at high frame rates with headroom. The
  binary and memory footprint stay small.
- **Competitive multiplayer:** a tactical FPS lives or dies on tick rate, prediction, lag
  compensation and server authority. Owning the network layer (reliable UDP + snapshots +
  client prediction + server reconciliation) is simpler in a small C++ codebase than inside
  a general-purpose engine.
- **Room-based matchmaking and dedicated servers:** a lobby server that lists rooms and
  hands players to a room server is a few thousand lines; it runs on a $5 VPS or a home PC.
- **Minimal running cost:** no engine royalty, no mandatory third-party account service, no
  per-seat fees.
- **Maintainable source and original identity:** the codebase is small and fully owned;
  assets are made in Blender (free) with an original art direction.
- **Cross-platform future:** SDL3 covers Windows/Linux/macOS/Steam Deck; GLES 3.0 covers
  mobile later.

**When to choose Godot 4 instead:** if the owner wants a visual editor, faster level/UI
iteration, and is willing to write the competitive netcode as a C++ GDExtension or in C#
(Godot's high-level multiplayer is not a competitive-FPS netcode solution by itself). Godot's
Compatibility renderer (OpenGL 3.3) also meets the low-spec target. This is the strongest
alternative and a reasonable choice if content production speed matters more than owning
every layer.

**Why not Unreal:** it meets none of the "low requirement / minimal cost / small team"
priorities better than the other two. It is free under $1M, but the editor and runtime are
heavy for a Ryzen 5 1500 / 4 GB GPU target, and custom competitive netcode in UE means
working against its replication model.

**What to take from OpenSF (ideas only, no code without permission):**

1. Deterministic shared movement function used by client prediction and server validation.
2. One `serialize()` per message struct; stable numeric message ids.
3. Reliable-UDP layer with ack bits and reliable message ids; snapshots at a fixed tick rate.
4. Single-threaded fixed-tick room simulation; rooms as the unit of state.
5. BVH triangle collision + grid navigation graph for bots.
6. Data-driven weapon/mode definitions with server-side validation of shots and results.
7. Channels with rank/K-D gates, staff roles, server-side shop with server-owned currency.

**Suggested first milestones (not started in this round):**

1. Vertical slice: one original map blockout, one rifle, one movement model, two players,
   one room, dedicated server, client prediction + reconciliation. Measure tick rate, CPU and
   frame time on the owner's PC.
2. Original art direction and a small asset pipeline (Blender → glTF → own loader).
3. Account + persistence service you own (simple SQLite/PostgreSQL + token auth).
4. Lobby/room list, then game modes one at a time.

---

## 7. What was verified and what was not

**Verified (with evidence):**

- Repo metadata, commit history, file counts, LOC, absence of licenses (GitHub API + clones).
- Byte-identical Shared/Server/SFSDK code between client and server repos.
- Server builds for Linux with Zig 0.15.2 (73/73 files) and runs `--help`, `--defaults`,
  `--check`; refuses without `server_id` and without SF data.
- CMake/MSVC-only nature of client and server; missing `vendor/` and `tests/` in MapEditor.
- 82 weapons, 12 forces, 75 ranks, 12 modes, starter kit, room sanitization, protocol
  round-trips, ballistics values, collision mesh, and movement numbers (708 cm/s run, 118.6 cm
  jump, 178.6 cm crouch-jump, 389.4 cm/s walk, 672.6 cm/s at 0.95 scale) — 34/34 harness checks.
- Historical timeline, archive.org items, Wayback snapshots (existence), file-format
  documentation status, install directory structure — from web sources cited in Phase 2.

**Not verified:**

- Any rendering, UI, audio, model/animation or map-loading behaviour of the client (not built).
- Any live match, bot behaviour, game-mode logic beyond the tables, or server performance.
- The SF1SDK README's claims (tests, 1,833-file round-trip gate) — tests/tools are not in the
  repo.
- The contents of the archive.org items marked unverified; the 2013 Aeria client archive;
  Wayback page contents.
- The exact shutdown date of NA Soldier Front 1 (secondary sources only: 2016-01-29).
- Whether the prebuilt `SFMapEditor.exe` works (not run).

---

## 8. What is needed from the owner next

1. **Permission to push.** Nothing has been pushed. Local commits only. Confirm when the
   research docs may be pushed to `https://github.com/trippyhippiellc/Frontborne` (`main`).
2. **Decision: start fresh vs. reuse.** My recommendation is start fresh (section 6.3). If
   you want to reuse any OpenSF code, you must first ask TsyVM/TeamVanilla for a written
   license (e.g. MIT/Apache-2.0) — do not copy code before that.
3. **Decision: engine.** C++ + SDL3 + OpenGL 3.3 (recommended), Godot 4, or another choice.
   Also confirm the target platforms for the first release (Windows only first?).
4. **Original identity inputs:** working title (keep "Frontborne"?), setting, art direction,
   and whether you will create or commission original assets (Blender pipeline).
5. **Files only you can legally provide (optional, for later study):** your own legally
   obtained Soldier Front installation, if you want to compare formats or feel. Do not send
   it to me and do not commit it; keep it on your PC. Frontborne will not use its assets.
6. **Your PC for build/test:** the client and MapEditor need Windows + Visual Studio (MSVC
   C++23) to build; I can prepare the project so it builds with one command there. Tell me
   which Visual Studio version you have.
7. **Hosting preference for later:** own VPS, home PC, or a provider — this affects the
   lobby/account service design. No paid service is needed for the first milestone.
