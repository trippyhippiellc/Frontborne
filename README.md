# Frontborne

An original, modern, stylized tactical multiplayer FPS inspired by the early Soldier Front
(Special Force 1) era.

## Play Soldier Front tonight

To play the real **Soldier Front Legacy** solo against bots on your Windows PC, use the
play kit: [play-soldier-front/README.md](play-soldier-front/README.md). Double-click
`play-soldier-front/Play Soldier Front.cmd`. The first run downloads the game and its
data (about 1.3 GB) to your PC. No game data or `.exe` is stored in this repo.

## Current project: Unreal Engine 5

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
