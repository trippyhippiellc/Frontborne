# Frontborne — Unreal Engine 5 C++ project

This folder holds the current Frontborne project. The old SDL3 + OpenGL C++ prototype stays in
`../src/` and `../CMakeLists.txt` as reference only. Do not work on it.

The project is a **UE 5.4 skeleton**. It has no Blueprint assets, no imported art and no map
asset. The arena, lights and target dummies are spawned in C++ at `BeginPlay`.

> **Not compiled yet.** This project was written on a Linux cloud machine without Unreal
> Engine. The owner must compile it on the Windows PC and report the first error lines.

## Folder layout

```
ue/Frontborne/
├── Frontborne.uproject
├── Config/
│   ├── DefaultEngine.ini      game mode, empty engine map, light render settings
│   ├── DefaultGame.ini        project name and packaging
│   └── DefaultInput.ini       keyboard and mouse bindings
└── Source/
    ├── Frontborne.Target.cs
    ├── FrontborneEditor.Target.cs
    └── Frontborne/
        ├── Frontborne.Build.cs
        ├── Frontborne.cpp             module start (11 source files in total)
        ├── FrontborneWeapon.h         weapon data struct + default rifle
        ├── FrontborneCharacter.h/.cpp first-person character, fire, recoil, spread, health
        ├── FrontborneGameMode.h/.cpp  target dummy actor + deathmatch game mode + arena
        └── FrontborneHUD.h/.cpp       health, ammo, score, crosshair, match state
```

## What you need on the Windows PC

- Unreal Engine 5.4 or newer (Epic Games Launcher).
- Visual Studio 2022 with the **Game development with C++** workload. This includes the
  MSVC compiler and the Windows SDK. The CMake tools are not needed for this UE project.
- About 15 GB free disk space for the editor and project caches.
- Tips: close other apps while Unreal compiles, and add a Defender exclusion for the project
  folder and the Unreal Engine folder if shader or module compiles are slow.

The project settings target a GTX 1650 Super 4 GB and 16 GB RAM:

- Forward shading is on. Lumen, Nanite, ray tracing, virtual shadow maps and mesh distance
  fields are off.
- Motion blur, bloom, ambient occlusion, lens flare and auto exposure are off.
- Anti-aliasing uses the cheap FXAA mode.
- No heavy post-process volumes are spawned.

## Step by step (first open)

1. Open `ue/Frontborne/Frontborne.uproject` by double-clicking it.
   - If Windows asks which program to use, pick **Unreal Engine 5.4**.
   - If the UE 5.4 editor is already installed, the launcher can also open it from
     **Library → Browse** after you right-click the `.uproject` and choose
     **Switch Unreal Engine version** (select 5.4 or your installed 5.x version).
2. If the editor asks **Rebuild** or **Missing modules**, click **Yes**.
   - UE can compile the module itself. If it cannot, do step 3.
3. To generate project files for Visual Studio:
   - Right-click `Frontborne.uproject` → **Generate Visual Studio project files**.
   - Open `Frontborne.sln` in Visual Studio 2022.
   - Choose `Development Editor` and `Win64`.
   - Build the `Frontborne` target (not `UE5`).
4. In Unreal Editor, wait for the shader compile to finish. The first start can take a few
   minutes.
5. The default map is the empty engine map `/Engine/Maps/Entry`. Press **Play**.
   - The game mode is set in `DefaultEngine.ini` to `FrontborneGameMode`.
   - If the viewport looks empty before Play, that is expected. The arena is built at Play.
6. You should see:
   - a gray floor, walls and cover boxes;
   - five target dummies with cube bodies and sphere heads;
   - a crosshair dot, `HP 100`, the rifle name, ammo `30 / 120`, and `SCORE 0`;
   - a first-person view with no imported weapon mesh (the weapon is data only for now).

If the game mode does not start automatically, open **Window → World Settings**, set
**GameMode Override** to `FrontborneGameMode`, then press Play again.

## Controls

| Input | Action |
|---|---|
| `W` `A` `S` `D` | Move |
| Mouse | Look |
| Left mouse button (hold) | Fire the K-12 rifle (600 RPM, automatic) |
| `R` | Reload (30-round magazine, 2.2 s) |
| `Left Shift` | Sprint (650 cm/s; walk is 450) |
| `Left Ctrl` (hold) | Crouch (smaller target, tighter spread) |
| `Space` | Jump |
| `Esc` | Leave the Play session |

## Gameplay in this skeleton

- **Weapon:** `K-12 Ranger` rifle. 30 damage to the body, 2.5× on a head hit (75).
  600 rounds per minute, 30-round magazine, 120 reserve, 2.2 s reload. Base spread 0.35°.
  Each shot kicks the camera up 0.45° and sideways up to ±0.18°.
- **Spread:** crouching multiplies spread by 0.6, walking by 1.35, running by 1.9, and
  falling by 2.2. The shot cone is random inside that angle.
- **Targets:** each dummy has 100 health, a cube body and a sphere head. A head hit is
  detected by the hit component. A dead dummy comes back after 2.5 seconds.
- **Scoring (from the Soldier Front study):** a kill gives 2 points. A headshot kill gives
  1 extra point (3 total). First to 30 points wins. The match resets 6 seconds later.
- **Respawn:** if the player reaches 0 health, the player respawns after 2.5 seconds at the
  start point. Nothing damages the player in this skeleton yet; this path is ready for bots.
- **Lobby, teams and online play are not in this round.** This skeleton is offline
  free-for-all only.

## What to do if the build fails

Send back:

1. The **first 20–30 lines** of the error, starting from the first line that contains
   `error` or `fatal error`. Do not send only the last line.
2. The file name and line number in that error.
3. Which step failed: UE editor Rebuild, Visual Studio Build, or Generate Project Files.
4. The Unreal Engine version and the Visual Studio version (for example, 17.10).
5. If the error mentions a missing header, the full path of that header.

Common fixes:

- **"The following modules are missing or built with a different engine version":**
  click **Yes** to rebuild, or build `Frontborne` in Visual Studio with
  `Development Editor | Win64`.
- **UnrealBuildTool says a .NET or SDK version is missing:** open the Visual Studio
  Installer, modify VS 2022, and install **Game development with C++** and the latest
  Windows 10/11 SDK.
- **A different engine version is installed (for example 5.5):** right-click the
  `.uproject`, choose **Switch Unreal Engine version**, and pick the installed version.
  Then generate project files again.
- **Editor starts but no arena appears:** check that Play is running in the selected
  viewport and that `Config/DefaultEngine.ini` has the `GlobalDefaultGameMode` line.
- **Performance is low in the editor:** press Play in **Selected Viewport** or **New
  Editor Window** with a small window, and close the Content Browser preview panels.
  The packaged game is much lighter than the editor.
