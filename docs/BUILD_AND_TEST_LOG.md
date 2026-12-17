# Build and Test Log — Round 1 (2026-12-17)

All commands were run in `/workspace/chats/4011b9aa2d635502b131049a`.
Raw outputs are in `docs/evidence/`. The community repos were cloned into `_research/`
(git-ignored, never committed).

## 1. Environment

| Tool | Version / status |
|---|---|
| OS | Ubuntu 24.04.5 LTS, 2 vCPU, 3 GB RAM, no GPU |
| g++ | 13.3.0 |
| make | 4.3 |
| CMake | not installed → installed 4.5.1 with `pip install --user --break-system-packages cmake` |
| Zig | not installed → downloaded 0.15.2 tarball to `/tmp/zig/zig-x86_64-linux-0.15.2` |
| MSVC / Windows SDK / Wine / Android SDK | not available |
| Python | 3.12.3 |

## 2. Clones

```
git clone https://github.com/TsyVM/OpenSF-Client.git   # 182 MB, 488 files, 3 commits
git clone https://github.com/TsyVM/OpenSF-Server.git   # 5.8 MB, 188 files, 3 commits
git clone https://github.com/TsyVM/SF-MapEditor.git    # 3.3 MB, 45 files, 1 commit
```

HEADs:
- OpenSF-Client `9c3c278dea08123c8a09a86f727b7e836c855f57`
- OpenSF-Server `c25e19dfff2d4d9532c697bff66e7f1c137628d3`
- SF-MapEditor `b6a03ccf49a34a7528a483cff1d29db2b2cf28891`

License check (GitHub API `GET /repos/TsyVM/<repo>`): `license: null` for all three.
No `LICENSE`/`COPYING` file at the root of any repo.

`diff -rq OpenSF-Client/Shared OpenSF-Server/Shared` → no differences.
`diff -rq OpenSF-Client/Server/Source OpenSF-Server/Server/Source` → no differences.
`diff -rq OpenSF-Client/vendor/SFSDK OpenSF-Server/vendor/SFSDK` → no differences.

## 3. OpenSF-Server — CMake + g++ (expected failure)

```
cmake -S _research/OpenSF-Server -B /tmp/build-server-cmake -G "Unix Makefiles"
cmake --build /tmp/build-server-cmake -j2
```

- Configure: exit 0 (`docs/evidence/server-cmake-configure.log`).
- Build: exit 2 (`docs/evidence/server-cmake-build.log`):
  `c++: fatal error: cannot specify '-o' with '-c', '-S' or '-E' with multiple files`
  Cause: `CMakeLists.txt:30` passes MSVC flags (`/W4 /wd4100 ... /MP /utf-8`) to g++.
  Not fixed: the CMake build is MSVC-only by design; the documented Linux path is Zig.

## 4. OpenSF-Server — Linux build with Zig 0.15.2 (success)

```
cd _research/OpenSF-Server
python3 Tools/build_linux.py --zig /tmp/zig/zig-x86_64-linux-0.15.2 --arch x86_64 \
        --out <workspace>/logs/build/linux-out
```

Result (`docs/evidence/server-zig-linux-build.log`):

```
x86_64: 73 of 73 files compile for Linux
  .../logs/build/linux-out/LegacySFServer  (2.9 MB)
  .../logs/build/linux-out/lsfpack  (2.0 MB)
EXIT=0
```

No source changes were made. Build took about 3 minutes on 2 cores.

## 5. OpenSF-Server — runtime checks

Working directory for outputs: `logs/runtime/` (git-ignored).

| Command | Exit | Result |
|---|---|---|
| `LegacySFServer --help` | 0 | Prints usage (`--register`, `--key`, `--check`, `--firewall`, `--defaults`) |
| `LegacySFServer --defaults` | 0 | Writes `server.cfg`, `channels.cfg`, `staff.cfg`, `shop.cfg` and folders `accounts/ packs/ recordings/ logs/ weapons/ maps/ chars/` |
| `LegacySFServer --dir <fresh> --check` | 1 | Generates `server.key` (Ed25519), refuses: "server.cfg has no server_id" (`docs/evidence/server-check-no-server-id.log`) |
| `LegacySFServer --dir <fresh with server_id=1> --check` | 1 | Refuses: "`data` is not a Soldier Front data folder: copy Soldier Front's data folder into this server's folder..." (`docs/evidence/server-check-no-data.log`) |
| `LegacySFServer --dir <fresh with server_id=1>` (normal run, 6 s timeout) | 1 | Same refusal; writes `logs/server-*.log`; no crash |
| `lsfpack --help` | 0 | Prints `build`, `check`, `list` usage |

Generated `channels.cfg` starts with `Training Room (ch 1)` (13 default channels).
Generated `shop.cfg` is 4,305 bytes (catalog + 12 capsules).
A full dedicated-server start was not possible: it needs a real `server_id` from TeamVanilla's
control panel and a Soldier Front `data/` folder.

## 6. OpenSF-Client — CMake + g++ (expected failure)

```
cmake -S _research/OpenSF-Client -B /tmp/build-client-cmake -G "Unix Makefiles"
```

Exit 1 (`docs/evidence/client-cmake-configure.log`):
`CMake Error at cmake/Client.cmake:3 (enable_language): No CMAKE_RC_COMPILER could be found.`
Even with a resource compiler, the target is MSVC + Win32 + D3D12/D3D11 + prebuilt MSVC
VanGUI libs. The client repo has no Linux build script; the server repo's
`Tools/build_linux.py --game` requires a sibling `Projects/VanGUI` source tree that is not in
either repo. Not built.

## 7. SF-MapEditor — CMake + g++ (expected failure)

```
cmake -S _research/SF-MapEditor -B /tmp/build-map-cmake -G "Unix Makefiles"
```

Exit 1 (`docs/evidence/mapeditor-cmake-configure.log`): no `CMAKE_RC_COMPILER`.
Additionally the repo has no `vendor/` directory (`CMakeLists.txt:19` needs `vendor/SFSDK`,
`:23` needs `vendor/VanGUI`) and no `tests/` (`sfme_selftest`). The prebuilt
`bin/SFMapEditor.exe` is a PE32+ x86-64 Windows GUI binary; not run (no Windows/Wine).

## 8. Independent diagnostic harness

Files: `tools/diag/main.cpp`, `tools/diag/run_diag.sh`.
It links the compiled `Shared/` + `vendor/SFSDK` objects from
`_research/OpenSF-Server/build-linux/x86_64` (excluding `Server/Source/*` and `main.cpp`)
with Zig 0.15.2 and runs 34 checks.

```
tools/diag/run_diag.sh
```

Final result: **34 passed, 0 failed** (`docs/evidence/diag-output.txt`).

Coverage and key numbers:

- Constants: protocol 25, build 1, port 27240, 16 players/room, 8 per team.
- Weapons: 82 total (29 rifle, 11 SMG, 10 sniper, 4 MG, 5 shotgun, 7 pistol, 11 melee,
  5 throwing), 4 issued, 15 scoped, 44 automatic; no duplicate ids/models; M4A1 id 10,
  damage 32, rpm 780, mag 30, speed 0.95; AWP scoped with double zoom.
- Forces: 12 (ARTC, Delta Force, ROKMC, KSF, SAS, GSG-9, GIGN, Spetsnaz, SRG, Force Recon,
  PSU, Mulan). Ranks: 75 (Private … General of the Army).
- Modes: 12, all with names/short names/flags.
- `sanitize(RoomSettings)`: 99 players → 16, goal 0 → 1, minutes 0 → 1, 200-char title → 32.
- Starter kit: M4A1, Glock23, M9, Knife, M67 Grenade, empty, empty.
- Protocol: Hello (14 bytes), ServerInfo (116 bytes), ChangeRoom with RoomSettings (43 bytes),
  Snapshot with 1 player (48 bytes) round-trip; truncated ServerInfo rejected.
- Ballistics: penetration M4A1 40 cm, MP5 24, AWP 60, M249 48, Colt45 20, M67 0;
  `wall_damage_scale(0,40)=1.0`, `(40,40)=0.4`; `ray_soldier` chest hit at t=280 cm, head hit
  at y=172, miss at y=300; `fall_damage(600,0)=40`, `(600,-50)=20`.
- CollisionMesh on a 2-triangle floor: ray hit fraction 0.500, box sweep hit, `settle_spawn`
  → y = 0.25 cm.
- Movement at 128 Hz: run 708.0 cm/s (2 s distance 1,389.7 cm, stays on floor); jump apex
  118.6 cm (theory 118.3), lands; crouch-jump apex 178.6 cm (+60.0); walk 389.4 cm/s;
  speed scale 0.95 → 672.6 cm/s.

Harness fixes made during the round (harness only, no community code changed):

1. `RoomSettings` has no `kId`; wrapped it in `proto::ChangeRoom` for the round-trip test.
2. `PlayerSnap` uses `position`, not `origin`.
3. `ray_soldier` returns the chest entry face (280 cm), not the soldier's centre (300 cm);
   expectation corrected and head/miss checks added.
4. Grenades (smoke, flashbang) legitimately have damage 0; the damage check now excludes
   grenades.
5. The first movement test started the hull exactly touching the floor (`y = 0`), which is not
   a valid spawn; the harness now uses `settle_spawn()` like the server does. With a valid
   spawn all movement checks pass.

## 9. Repository changes in this round

| File | Change |
|---|---|
| `docs/RESEARCH.md` | New: full research report |
| `docs/BUILD_AND_TEST_LOG.md` | New: this log |
| `docs/evidence/*` | New: raw build/test logs |
| `tools/diag/main.cpp`, `tools/diag/run_diag.sh` | New: diagnostic harness |
| `README.md` | New: short project pointer |
| `.gitignore` | New: ignores `_research/`, `logs/`, build output |

No commits were pushed. No GitHub Actions were added. No paid services were used.
