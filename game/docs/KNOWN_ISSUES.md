# Known Issues (Agent 5)

Updated on `main` after `444d101`. Only real, observed or source-confirmed items are listed.

## Open defects found by audit, not fixed in this workstream

1. **Session/account state is not fully cleared on sign-out, token resume or session expiry**
   (`Client/Source/Game/Net/SessionTvas.cpp`, `tv_sign_out`, `tv_lost`, `tv_resume_token`).
   Account, shop, ranked and quick-match state can leak from the previous account until the next
   request returns. Owner: Agent 3 (session/protocol); fix belongs in a patch below 2950 or by
   agreement.
2. **Hosted server process is not polled after start** (`Client/Source/Game/Net/Hosting.cpp`).
   If `FrontborneServer.exe` exits, the Servers screen still shows hosting and the join code stays
   live until Stop is pressed. Owner: Agent 3.
3. **`min_build` is not enforced inside the client.** The launcher checks `/v1/status` before
   online sign-in (Agent 5 fix); the game client itself still ignores `tv.min_build`. The service
   currently returns `min_build: 0`.
4. **Menus not audited in depth:** `Shop.cpp`, `Staff.cpp`, `Clan.cpp`, `EventsEditor.cpp`,
   `Recordings.cpp`, `Rewards.cpp`, `Capsule.cpp`, `IdCard.cpp`, `Replay.cpp`, World/HUD code.
   Only a TODO/FIXME grep was done. They may contain dead controls.
5. **Home and App code changes are not compiled here.** Patches 2950, 2952, 2954 apply cleanly to
   the reconstructed tree, but no compiler for VanGUI/Win32 code exists on this Linux host.
6. **Launcher PowerShell script is only statically checked.** No PowerShell runtime on this host.
7. **Launcher monitoring is short.** It watches the first 1.5 s of the game process; a crash
   later is not reported by the launcher (the game's crash handler covers that path).
8. **Dev Console page was not clicked in a browser.** API and data paths are tested; `ui_a.py` /
   `ui_b.py` were not browser-driven. No new UI control was added for `/api/validate`; it is an
   API/CLI diagnostics endpoint for now.
9. **`/api/validate` does not check base weapon `replace` codes or base force ids against the
   real data index.** It checks dev-layer presence and internal consistency; cross-checks use the
   prepared `DataIndex` only for templates on import.
10. **Optional content installers need their own generated inputs.** `m4a1` and `m4a1_anim`
    installers are skipped by `install_all.py` until `assets/m4a1/export/sf_a_g_m4a1.lma` and
    `tools/m4a1_anim/out/clips/sf_a_m_m4a1_draw.LMA` exist (creative pipeline output, not
    created by Agent 5). `gunremake` is skipped when the data folder has no shipped `m4a1`.

## Blocked on Windows or hardware

- Windows compile of client and server (`Build Frontborne.cmd`).
- Any D3D11/D3D12/OpenGL render, resolution/window-mode change, audio device change.
- Dedicated server run, two-client room, reconnect/impairment and long-session tests.
- Performance baseline measurements (PERFORMANCE_BASELINE.md).
- Blender scripts (`devconsole/blender/`, `sample_soldier*/`) were not run.

## Known limits inherited from the project docs

See `game/README.md` "What is still old" and "Security and anti-cheat": capsules, reward boxes,
item use/recharge, staff tools, XP level rewards, ranked team queue and non-solo Battle Royale
squads are not enabled; non-solo BR squads are now shown disabled on Home.
