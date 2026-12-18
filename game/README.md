# Frontborne game (first build)

This folder is Frontborne's fork of the OpenSF **Soldier Front Legacy** client and its server core.
It is the real playable game (maps, weapons, bots, rooms, shops and matches), not the small Unreal
test room in `ue/`. The old `play-soldier-front/` kit stays as it is: it downloads Team Vanilla's
prebuilt game and the original game data to your PC.

**Status: code changed and statically checked here, but not compiled yet.** This machine has no
Windows or Visual Studio, so the owner must run the build on their PC. Read "Build on your PC"
below. Round 2 adds Frontborne's own online service in `game\service\` (Python 3, tested here)
and wires the launcher, game and dedicated server to it. Round 3 adds aiming down sights (right
mouse on guns with sights), separate hip-fire, ADS and scope sensitivity settings, and First
Person / Third Person as server-enforced room view modes. The game and launcher still wait for
the first Windows build.

## Where it came from

| Part | Upstream | Commit |
|---|---|---|
| Client + This PC server core + dedicated server | https://github.com/TsyVM/OpenSF-Client | `9c3c278dea08123c8a09a86f727b7e836c855f57` |
| Dedicated server (same `Server/Source` and `Shared` files) | https://github.com/TsyVM/OpenSF-Server | `c25e19dfff2d4d9532c697bff66e7f1c137628d3` |

The two upstream trees have identical `Shared/` and `Server/Source/` files, so this fork keeps one
copy. `FrontborneServer.exe` is built from `Server/Source/main.cpp` and the same core. The
upstream protocol is 25; Frontborne's protocol version is 26 (room view mode and the aiming flag).
The exact pins are also in `game\fork\UPSTREAM.txt`.

**How the fork is stored on `main`:** `game\` holds the Frontborne fork layer - `fork\patches`
(44 small unified diffs against the pinned upstream base), the new
`Client/Source/Game/Screens/Home.cpp`, `CMakeLists.txt`, the launcher, build/setup scripts
and this README. The remaining 4 MB upstream base tree is not copied file-by-file into this
repo; `Get-Source.ps1` downloads the pinned archive above, extracts the complete source tree
into `game\`, then applies `fork\patches`. This keeps the fork reviewable and avoids storing
upstream's SDKs and art. After the first setup, `game\` contains the full working source.

What is not stored in the repo: `vendor/` (prebuilt third-party SDKs: VanGUI, ANGLE, DXC,
SPIRV-Cross, stb, minimp3), `Client/Content/fidelity` (two small art files), the upstream base
files and all game data. `Get-Source.ps1` fetches the base source, `vendor/` and
`Client/Content` from the pinned upstream commit. No game data or game `.exe` is stored in
this repo.

## What Frontborne changes

1. **Frontborne online service.** `service/` holds Frontborne's own account, ticket, server-list
   and social service: Python 3 standard library only, JSON data in its own `data/` folder,
   PBKDF2-SHA256 password hashes, Ed25519 signed tickets and server lists. Start it with
   `py -3 service\frontborne_service.py`; see [service/README.md](service/README.md) for PC and
   server setup, what is real and what is stubbed. The game's default service address is now
   `http://127.0.0.1:8787/` (was Team Vanilla's hosted service). The launcher, game and
   dedicated server talk to it.
2. **Offline dev profile still works.** `FRONTBORNE_DEV_BYPASS` is `ON` by default. With
   `--offline` (or the dev-bypass build with no service URL/token), the game skips every online
   call, `TvasClient` stays offline, and the local profile comes from `--profile NAME` (2 to 16
   letters, digits or underscore). This PC works offline exactly as before.
3. **This PC without registration offline.** In the offline dev profile the local server core
   starts in `dev_mode`: no service registration, no server key, no signed ticket. It accepts the
   local ticket string `frontborne-dev:<name>` and makes a local Owner account. The dedicated
   server has the same path with `--offline`. Online This PC registers with the Frontborne
   service and uses a signed ticket and profile from it.
4. **Aiming down sights and room view modes.** Guns with iron sights (everything but sniper
   rifles' scopes, blades and throwables) aim down the right mouse button: the view eases in,
   movement slows slightly, the reticle tightens, and spread/recoil settle faster and kick less.
   Sniper rifles keep their existing scope. Options > Controls has a SENSITIVITY section: Hip-fire,
   ADS, Scope and ADS field of view, saved in `settings.cfg` (`sensitivity`, `ads_sensitivity`,
   `scope_speed`, `ads_fov`) and applied live. A room now has a View choice on Make Room and in
   the waiting room: First Person forces first-person for everyone, Third Person forces the
   shoulder camera for everyone. The server sends the room's view in MatchLoad and clients cannot
   switch it locally; the room list and preview show `[1P]`/`[3P]` and the waiting room shows
   `View: First Person` / `View: Third Person`.
5. **Frontborne launcher.** `Play Frontborne.cmd` opens `launcher\FrontborneLauncher.ps1`, a WPF
   sign-in window. Set SERVICE URL to the Frontborne service (default
   `http://127.0.0.1:8787/`, or env `FRONTBORNE_SERVICE`). Register or sign in: the launcher calls
   the service, saves the token in `%LOCALAPPDATA%\Frontborne\session.json`, and starts
   `bin\Frontborne.exe --service URL --profile NAME --token TOKEN`. If the service cannot be
   reached, it falls back to local profiles (`%LOCALAPPDATA%\Frontborne\accounts.json`, PBKDF2
   hash) and starts `--offline --profile NAME`. **Continue as guest** starts offline `Recruit`.
6. **New Home menu.** After boot you land on a clean dark/gold deployment menu (`Screens/Home.cpp`):
   large tiles for Team Deathmatch, Single Battle, Team Battle, Sniper Mode and Training, plus
   Settings and a Social / Friends / Clan area. A play tile starts This PC, enters a channel that
   plays that mode, opens New Room with the mode already set, then you confirm and play. The old
   channels, lobby, room, bots, shops and matches still run behind it. A HOME button on the old
   top bar returns to the new menu.

Battle Royale and Ranked are not game modes in this upstream protocol, so they are not offered as
buttons. The Home screen says so.

## Look and wording

- Frontborne's dark military green and gold look from Home now covers the server list, channels,
  lobby, waiting room / Make Room, in-match HUD and scoreboard, shop, inventory, character shop,
  options, credits and the dialogs built on the same window kit. Menus keep the old page layout
  underneath so every function works as before (This PC, channels, rooms, mode preset, bots,
  matches, shop data, HOME button and sounds).
- Player-facing Team Vanilla wording is replaced with Frontborne wording on every screen, dialog,
  launcher text and server chat notice. The Dragonfly / Soldier Front credits stay. The old
  importer and the OpenSF license notes still name the upstream project.
- The offline dev profile never opens a network request: the account client is switched off and
  the local server uses local tickets. Online mode talks only to the configured Frontborne
  service.

## What is still old

- The old page scripts still supply the pixel positions of the server list, channel page, lobby,
  room, shop, inventory and options. They are rethemed in code, not rebuilt as new layouts, so
  some old art (map thumbnails, weapon pictures, icons, scroll arrows, in-match digits and scope
  art) and the old menu sounds remain.
- The old social/clan/staff/editor dialogs use the same rethemed widgets, and their layouts are
  unchanged. Friends, requests, blocked, inbox and whisper now use real data from the Frontborne
  service. The Home Friends/Clan summary reads live data; the old lobby clan panels call the real
  clan endpoints but keep their old layout.
- In the offline dev profile the Sign in / Sign out button is replaced by "Offline profile".
  `This PC` works; other servers do not.
- Shop purchases, rewards, capsules, loadout changes and staff tools are stubbed on the service
  (see `service/README.md`). Match reports are accepted but do not update stats yet.
- No anti-cheat work was done.

## Build on your PC

Tools to install once:

- **Visual Studio 2026** with the **Desktop development with C++** workload (MSVC C++23 tools and
  the Windows SDK). The CMake generator is `Visual Studio 18 2026`.
- **CMake 3.28 or newer** (add it to PATH).
- **Python 3** with the `py` launcher on PATH (it embeds the shaders at build time).

Steps:

1. Get the latest `main` of this repo onto the PC (GitHub **Code > Download ZIP**, then extract to
   a normal folder such as Desktop or Documents).
2. If you have not run the play kit before, run `play-soldier-front\Play Soldier Front.cmd` once.
   It puts the original game data in `play-soldier-front\data` (you can close the game and ignore
   Team Vanilla's sign-in window; the data is already on disk).
3. Double-click **`game\Build Frontborne.cmd`**. It:
   - runs `Get-Source.ps1`: downloads the pinned OpenSF source archive, extracts the full source
     tree into `game\`, applies the Frontborne fork patches and new files, and installs
     `vendor/` and `Client/Content` (first run only, about 130 MB);
   - configures with `-G "Visual Studio 18 2026" -A x64 -DFRONTBORNE_DEV_BYPASS=ON`;
   - builds `bin\Frontborne.exe` and `bin\FrontborneServer.exe` in Release;
   - links `bin\data` to `play-soldier-front\data` with a folder junction (no second 1.3 GB copy).
4. Start the Frontborne service in a terminal (keep it open):

   ```powershell
   py -3 service\frontborne_service.py --host 127.0.0.1 --port 8787 --data service\data
   ```

5. Double-click **`game\Play Frontborne.cmd`**. Leave SERVICE URL at
   `http://127.0.0.1:8787/` (or enter the URL of your service PC), create an account or sign in,
   then the game opens on the new Home menu signed in with that account. To play offline, close
   the service and use a local profile or **Continue as guest**; the launcher falls back to
   `--offline` automatically.

Exact commands if you prefer a terminal (from `game\`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Get-Source.ps1
cmake -S . -B build -G "Visual Studio 18 2026" -A x64 -DFRONTBORNE_DEV_BYPASS=ON
cmake --build build --config Release --target Frontborne FrontborneServer
```

If `bin\data` is missing after a manual build, create a junction or copy the data folder:

```powershell
New-Item -ItemType Junction -Path .\bin\data -Target ..\play-soldier-front\data
```

Then start the service (step 4 above) and `game\Play Frontborne.cmd`. Offline profiles and guest
mode still work without the service. See [service/README.md](service/README.md) for the service
commands, dedicated server registration and what is stubbed.

### Run the dedicated server offline (optional)

From `game\`:

```powershell
.\bin\FrontborneServer.exe --offline
```

It runs on UDP 27301 with no registration and no account service, loopback only. It needs
`bin\data` (included by the junction above) and writes its files (`accounts`, `channels.cfg`, ...)
under `bin\`. The normal game's This PC mode already starts this same core for you.

## Layout

```
game/
  service/                      Frontborne online service (Python 3, tests, README)
  fork/patches/                 44 unified diffs against the pinned upstream base
  fork/Apply-Fork.py            applies the patches with py -3
  fork/UPSTREAM.txt             upstream URLs and commit SHAs
  launcher/                     FrontborneLauncher.ps1 (service sign-in + offline fallback)
  Get-Source.ps1                fetches pinned base + vendor, applies the fork
  Build-Frontborne.ps1, *.cmd    build and play entry points
  README.md, .gitignore          fork docs
  --- filled in by Get-Source.ps1 (ignored by git) ---
  CMakeLists.txt, cmake/        build files (Frontborne.exe + FrontborneServer.exe targets)
  Client/PC/                    Windows entry point (main.cpp)
  Client/Source/Game/           app, screens (Home.cpp is new), net session, UI, world
  Client/Source/Engine/         window, D3D11/D3D12/OpenGL, audio, input
  Shared/                       shared engine, Soldier Front loaders, protocol, rules, modes
  Server/Source/                server core, bots, matches, dedicated main.cpp
  vendor/                       fetched build dependencies
  build/, bin/                  build output
```

## Checks done here and known risks for the first compile

- `fork/Apply-Fork.py` was tested on a clean copy of the pinned upstream tree: all 44 patches
  applied, and the result matched the edited tree byte-for-byte (including `Home.cpp` and
  `service/`).
- Every changed C++ file that can be checked on Linux (`Home.cpp`, `App.cpp`, `App.hpp`,
  `SessionTvas.cpp`, `Session.hpp`, `Tvas.hpp`, `Tvas.cpp`, `Https.cpp`, `Server.cpp`,
  `Pages.cpp`, `Common.cpp`, `Front.cpp`, `Screens.hpp`, `TvasClient.cpp/.hpp`, `Ui.hpp`,
  `Ui.cpp`, `Page.cpp`, `Kit.cpp`, `Options.cpp`, `Credits.cpp`, `Social.cpp`, `Staff.cpp`,
  `ShopEditor.cpp`, `Match.cpp`, `Hud.cpp`, `Session.cpp`, `Server.hpp`, `Server/Shop.cpp`,
  `Server/Staff.cpp`, `Server/TvasLink.cpp`, server `main.cpp`, `Rules.hpp/.cpp`,
  `Protocol.hpp`, `Settings.hpp/.cpp`, `Lobby.cpp`, `GameWorld.hpp/.cpp`) passed
  `g++ -std=c++23 -fsyntax-only` with the dev-bypass define. `Client/PC/main.cpp` includes
  `windows.h` and was not re-checked here (only `--service` and `--token` parsing lines changed).
  This checks C++ syntax and types, not MSVC linking or runtime.
- The service's own tests pass on Linux (`python3 -m unittest test_service`), and the service's
  Ed25519 signatures were checked against the game's C++ Ed25519 code both ways.
- The launcher script is ASCII-only and its XAML parses as XML; it was not run in WPF.
  PowerShell scripts were brace/paren checked but not run on Windows.
- Nothing here was compiled with MSVC or run on Windows. Watch for MSVC-only warnings/errors,
  especially in `Home.cpp`, `App.cpp`, `Pages.cpp` and the scripts.
- The launcher's WPF window and the Home menu layout have not been viewed yet.
- `This PC` online flow, dedicated server registration/listing and friends/whisper/clan in the
  game UI should be tested first on Windows.
