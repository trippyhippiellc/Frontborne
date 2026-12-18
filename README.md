# Frontborne

An original, modern, stylized tactical multiplayer FPS inspired by the early Soldier Front
(Special Force 1) era.

## Frontborne game: first build (OpenSF fork)

**Frontborne's playable game is now the fork of OpenSF's Soldier Front Legacy client**, in
[game/](game/README.md). It builds `Frontborne.exe` and `FrontborneServer.exe` on Windows.
This build has **Frontborne's own online service** in `game/service/` (accounts, sessions,
tickets, server list, friends, whispers, mail and clans), a **Frontborne launcher** that signs in
to that service and keeps local profiles/guest mode working offline, a **Home menu** with deploy
tiles, and the old lobby screens behind it restyled in the same dark military green and gold look
with Frontborne wording. Start the service with `py -3 service\frontborne_service.py` from
`game\`; full steps, dedicated server registration and what is stubbed are in
[game/service/README.md](game/service/README.md).

- Build steps and what is still old: [game/README.md](game/README.md)
- Quick steps: run the play kit once for the game data, double-click
  `game/Build Frontborne.cmd` (first run fetches the pinned OpenSF base and applies the
  Frontborne fork), then `game/Play Frontborne.cmd`.
- Not compiled yet: the code and scripts were written here; the owner builds on their PC.

## Play Soldier Front (Team Vanilla prebuilt kit, stays as-is)

To play Team Vanilla's prebuilt **Soldier Front Legacy** solo against bots, use the play kit:
[play-soldier-front/README.md](play-soldier-front/README.md). Double-click
`play-soldier-front/Play Soldier Front.cmd`. The first run downloads the game and its data
(about 1.3 GB) to your PC. No game data or `.exe` is stored in this repo. Its first screen
asks for a Team Vanilla account; the Frontborne build in `game/` does not.

## Earlier work: Unreal Engine 5 skeleton

**Frontborne is now a UE 5.4 C++ project.** Start here:

- Project: [ue/Frontborne/Frontborne.uproject](ue/Frontborne/Frontborne.uproject)
- Windows build and play steps: [ue/README.md](ue/README.md)

The project is a small offline skeleton: a procedural test room, a first-person character
with a working hitscan rifle (recoil, spread, health), target dummies, a free-for-all
deathmatch score rule (2 points a kill, +1 for a headshot), and a canvas HUD. It has no
Blueprint assets and no imported art. Light render settings target a GTX 1650 Super and
16 GB RAM. **It has not been compiled on the owner's PC yet.**

## Old SDL3 prototype (reference only)

`src/`, `tests/`, `CMakeLists.txt`, and the old SDL3 server/bot/client logs in `docs/` are
the earlier **SDL3 + OpenGL 3.3 C++20 prototype**. They are kept as reference. Do not start
new work on them.

## Reference research

- [docs/RESEARCH.md](docs/RESEARCH.md) and `docs/RESEARCH/` hold the Soldier Front rules
  study and source notes. They are reference material only. No Soldier Front art, maps,
  sounds, UI, data or code is included.
- [docs/FOUNDATION.md](docs/FOUNDATION.md) and [docs/BUILD_AND_TEST_LOG.md](docs/BUILD_AND_TEST_LOG.md)
  describe the old SDL3 prototype.
- No GitHub Actions, no paid services, no API keys.
