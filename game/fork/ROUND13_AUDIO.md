# Round 13 (audio sector): audit, original cues, playback budgets, event hooks

**What existed.** The client plays Soldier Front's own sound archives (`data/sound/*.sff`, tables in
`SF/SoundTables.cpp`) through `Engine/Audio/Mixer.cpp` (48 kHz stereo mix, per-bus volume, soft
limiter, XAudio2 on Windows) and `Game/Audio/Sounds.cpp`:

| Event | Before | Where |
|---|---|---|
| Weapon fire (per gun) | shipped archive sound (Weapon.kst `ATTACK`) | `MatchAudio::fire` <- local `fire()` and server `ShotFx` / `GrenadeFx` |
| Reload / draw / empty click | shipped (`RELOAD*`, `APEAR`, `Operation/FireEmptyGun`) | `MatchAudio::reload/draw/empty_click` |
| Knife swing | shipped `ATTACK` if the blade's row has one | `MatchAudio::fire` |
| Footsteps concrete/dirt/metal, ladder rungs, landing | shipped `Walk`/`Jump` by surface material | `MatchAudio::track` |
| Bullet/knife impacts, body hit, voice, ricochet | shipped `Impact`/`KnifeImpact`/`BodyCenter`/`BodyVoice`/`sf_h_ric_head.mp3` | `MatchAudio::impact/body_hit` |
| Grenade bounce/blast, flash, smoke | shipped `GrenadeImpact`/`Explosion`/`FlashBang`/`SmokeGrenadeImpact` | `MatchAudio::grenade_bounce/explosion` |
| Kill announcer, radio lines, special point | shipped (`Kill`, `radio_<lang>`) | `MatchAudio::kill_call/radio/special_point` |
| Menu click / spend / capsule / shop | shipped (`Menu`: bu4.mp3, Spent_sp_cash.mp3, ...) | `Sounds::play(Menu)` |
| Lobby music | shipped `glum.mp3` looped | `Sounds::set_music` |
| 3D position, distance falloff, pan, rear damping | existed in `Sounds::play_at` | `GameWorld` sets the listener each frame |

**What was silent or missing (the gaps filled this round):**

- **Hit tick and head-shot ping for the shooter.** A head hit only played the victim-side ricochet.
  No sound confirmed a plain body hit.
- **Hurt and death.** Taking damage or dying had a voice grunt at most; no thud, no fall.
- **Jump take-off.** Only landings sounded.
- **Match start, round start (later rounds) and round end.** Banner only, no sound.
- **Battle Royale storm.** The phase text on the HUD had no klaxon at phase change or while
  standing outside the zone.
- **UI hover and back.** Only clicks existed; no hover tick, no back cue.
- **Missing-archive fallback.** If the player's sound pack lacks a file (a gun row, a step
  material, `glum.mp3`, `bu4.mp3`, the ricochet), the event was silent. No original stand-ins.
- **Budgets.** `MatchAudio` kept three voices per shooter's burst, but nothing capped the total:
  many shooters, impacts and steps could stack unbounded voices; footstep/impact table sounds had
  no minimum gap. `Mixer::play` had no voice cap.

## Original sounds (all made by code, no samples)

`game/tools/gen_audio.py` (Python 3.12 stdlib only: `wave`, `math`, `random`, `array`, `struct`,
`json`) synthesises 26 layered mono 16-bit 22.05 kHz WAVs into `game/audio/` and writes
`game/audio/manifest.json` (cue id, file, bus, base volume, loop, duration, description). Fixed
seed: the same bytes every run. 1.2 MiB total. Every file is read back with the `wave` module and
checked (mono, 16-bit, 22.05 kHz, non-silent peak, 0 < length <= 14 s).

`game/audio/manifest.json` and `game/audio/README.md` are in the repo; the WAVs are not stored as
binaries there (git push had no credentials and the app upload takes text only). `Get-Source.ps1`
runs `tools/gen_audio.py` during setup (about 4 s, standard library only) and its ready check now
requires `audio/manifest.json` and `audio/menu_theme.wav`, so a prepared `game/` tree has all 26
WAVs under `game/audio/` before the build. Run it by hand from `game/` with `py -3 tools/gen_audio.py`.

| Cue | Cue file | Sounds like | Used for |
|---|---|---|---|
| `shot_rifle` | shot_rifle.wav | punchy mid report, body 190->62 Hz, bolt clack | rifle / machine gun with no archive row |
| `shot_smg` | shot_smg.wav | short high slap, body 250->95 Hz | SMG with no archive row |
| `shot_sniper` | shot_sniper.wav | hard crack, long low tail, two slap-back echoes | sniper with no archive row, explosion stand-in |
| `shot_shotgun` | shot_shotgun.wav | broad low boom plus scatter hiss | shotgun with no archive row |
| `shot_pistol` | shot_pistol.wav | light snap, slide cycle | pistol with no archive row |
| `reload` | reload.wav | mag release, slide, seat thunk, bolt back/home, cloth | reload stages when archive row missing |
| `bolt` | bolt.wav | two metallic clicks and slide (draw, throw pin) | weapon draw stand-in, grenade throw stand-in |
| `empty_click` | empty_click.wav | dry double click | dry trigger with no `Operation` file |
| `hitmarker` | hitmarker.wav | crisp tick 1.9 kHz + 1.05 kHz | every server-confirmed hit by you |
| `headshot` | headshot.wav | bright ping (C7/G7 partials) | head-shot hit confirm, ricochet stand-in |
| `knife_swing` | knife_swing.wav | swept air whoosh + thin blade ring | blade with no archive row |
| `step_concrete` | step_concrete.wav | heel tick, short thud, grit | concrete/rock/wood steps with no archive row |
| `step_dirt` | step_dirt.wav | soft scuff, low thud, grain | soil/grass/sand/snow/mud steps with no archive row |
| `step_metal` | step_metal.wav | clang partials 740-2920 Hz + hit | metal steps and ladder rungs with no archive row |
| `jump` | jump.wav | cloth push-off | jump take-off (all soldiers) |
| `land` | land.wav | low thud, scuff, gear clicks | landing with no archive `Jump` row |
| `hurt` | hurt.wav | body thud + strained breath, no voice sample | you take a hit (server `Damage`) |
| `death` | death.wav | thud, falling tone, breath, body hits floor | you die, or a death nearby |
| `ui_click` | ui_click.wav | small 1.24 kHz click | menu click stand-in (bu4.mp3 missing) |
| `ui_hover` | ui_hover.wav | soft 1.76 kHz tick | pointer enters a control |
| `ui_back` | ui_back.wav | two descending soft tones | BACK/CANCEL/CLOSE, Esc in menus, going up a screen |
| `match_start` | match_start.wav | boom, rising braam, two hits, A-minor stab | server `MatchBegin` |
| `round_start` | round_start.wav | two toms + A/E rise | server `RoundStart` for rounds after the first |
| `round_end` | round_end.wav | G4-Eb4-C4 descending brass call + thump | server `RoundEnd` |
| `storm_warning` | storm_warning.wav | 3 two-tone klaxon pulses (A5/B4) over wind rumble | BR storm phase change and outside-zone reminder |
| `menu_theme` | menu_theme.wav | 12 s seamless loop, 80 BPM, Am-F-C-G pads/bass/arp/drums | lobby music stand-in (glum.mp3 missing) |

**Kept vs added:** all shipped archive sounds are kept and still take priority whenever the pack
holds them (weapon fire per gun, reload stages, draw, empty click, footsteps by material,
landings, impacts, body hit/voice, grenades, announcer, radio, menu clicks, BGM). Added: the new
events above (hitmarker, hurt, death, jump take-off, match/round stings, storm, UI hover/back) and
fallbacks only for missing/broken archive files.

## Playback code

- **`Sounds`** (`Client/Source/Game/Audio/Sounds.hpp/.cpp`):
  - `Cue` enum, `set_audio_dir`, `load_originals()` (reads `game/audio/manifest.json` with
    `eng::json::parse`, decodes every WAV with `decode_wav`, logs missing files without failing),
    `cue_pcm`, `has_cue`, `play_cue` (2D, own bus and manifest volume), `play_cue_at` (3D with the
    same distance falloff `distance_gain`, left/right pan and rear damping as `play_at`).
  - `get()` falls back to originals for `bu4.mp3` -> `ui_click`, `glum.mp3` -> `menu_theme`,
    `general/sf_h_ric_head.mp3` -> `headshot`; `kMusic`, `kMenu` and `set_music` therefore keep
    working with no archive.
  - **No spam:** per-cue minimum gap (`kCues[].gap`, 20-150 ms; storm 1.5 s; stings 0.5 s) and
    per-table-sound gap (`named_gap`: Walk 30 ms, Impact 20 ms, BodyVoice 90 ms, Kill 120 ms, ...).
    Same-frame clicks still collapse to one (`last_click_frame_`).
  - **3D budget:** `play_at` and `play_cue_at` refuse new Sfx voices past `kWorldVoices = 40`
    (2D sounds in your head are not dropped; the mixer cap still bounds them).
  - Buses from manifest: sfx/ambience -> Effects slider, ui -> Interface, music -> Music; master
    slider unchanged (`Sounds::apply`). `stop_world()` now also stops Ambience (storm).
  - `App::init` sets the audio folder (`<Content>/../audio`, else `bin/audio`, `game/audio` beside
    it) and logs it; `preload()` calls `load_originals()` on the boot thread.
- **`Mixer::play`** (`Client/Source/Engine/Audio/Mixer.cpp`): hard voice cap — at 64 voices the
  oldest one-shot (never a loop or stream) is faded out in 10 ms; at 96 it is erased. Lost voices
  never stall the mix; one voice is a few microseconds.
- **`MatchAudio`** (`Client/Source/Game/World/MatchAudio.hpp/.cpp`): every archive sound is tried
  first; when the table or file is missing the cue for that weapon class / surface is used
  (3D for others, 2D for you). New server-driven methods: `hit_confirm(headshot, kill)`,
  `hurt(dead)`, `death_at(at, you)`, `round_start(match_begin)`, `round_end()`, `storm_warning()`.
  Burst cap (3 voices per shooter, oldest faded 60 ms) now covers cue shots too.
- **`GameWorld`** (`World/GameWorld.cpp/.hpp`, `World/Objectives.cpp`):
  - `Msg::MatchBegin` -> `round_start(true)` (match_start); `Msg::RoundStart` with round > 1 ->
    `round_start(false)`; `Msg::RoundEnd` -> `round_end()`.
  - `Msg::Damage`: attacker is you -> `hit_confirm(headshot, false)`; victim is you with damage ->
    `hurt(health <= 0)`.
  - `Msg::Kill`: victim is you -> `death_at(you)`; killer is you -> `hit_confirm(headshot, true)`;
    anyone else -> `death_at(pos, false)`.
  - `on_mode_state` (Battle Royale): storm klaxon when the drop phase ends and on every phase
    change; `update()` repeats it every 10 s while you stand outside the circle.
  - All of these hang off server messages (authoritative), not local prediction.
- **UI** (`Game/Ui/Ui.hpp/.cpp`, `Screens/Home.cpp`, `Screens/Servers.cpp`, `App.cpp`):
  `set_hover_sound` / `set_back_sound` wired in `App::init`; hover tick on `ui::button`,
  `sprite_button`, `tabs`, Home `chip`/`play_button`/`nav_item`/`mode_card`, Servers
  `chip`/`nav_item`/rows; back cue on BACK/CANCEL/CLOSE labels, on Esc in menu screens, and when
  `App::go` moves to a shallower screen (Shop/Recordings/Channels -> Home/Servers).

## Cue -> event map (all cues)

| Cue | Event / hook |
|---|---|
| shot_rifle/smg/sniper/shotgun/pistol | `MatchAudio::fire` when the weapon's archive fire sound is missing (`fire()` local, `ShotFx` / `GrenadeFx` remote) |
| reload, bolt | `MatchAudio::reload` (18% and 72% of reload time) / `draw` fallback, `fire` for grenade throw fallback |
| empty_click | `MatchAudio::empty_click` when `Operation/FireEmptyGun` is missing |
| knife_swing | `MatchAudio::fire` for Knife class without archive fire sound |
| hitmarker | `MatchAudio::hit_confirm` <- `GameWorld` `Msg::Damage` (attacker me) and `Msg::Kill` (killer me) |
| headshot | `MatchAudio::hit_confirm(headshot=true)`, `body_hit` ricochet fallback, `get("general/sf_h_ric_head.mp3")` fallback |
| step_concrete/dirt/metal | `MatchAudio::track` step, ladder rung, `impact` and `grenade_bounce` fallbacks |
| jump | `MatchAudio::track` take-off (velocity.y > 80) for you and other soldiers (3D) |
| land | `MatchAudio::track` landing when archive `Jump` row is missing |
| hurt, death | `MatchAudio::hurt` / `death_at` <- `Msg::Damage` (victim me), `Msg::Kill` (victim me or other), `body_hit` fallback |
| ui_click, ui_hover, ui_back | `Sounds::play(Menu::Click/Hover/Back)` <- `App::init` callbacks; `ui::hover_sound_for`, back labels, Esc, `App::go` |
| match_start, round_start, round_end | `GameWorld::on_message` `MatchBegin` / `RoundStart` (round > 1) / `RoundEnd` -> `MatchAudio::round_start/round_end` |
| storm_warning | `GameWorld::on_mode_state` (BR) and `GameWorld::update` outside-zone loop -> `MatchAudio::storm_warning` |
| menu_theme | `Sounds::set_music` when `glum.mp3` is missing (`get("glum.mp3")` fallback) |

## Checks (Linux)

- `python3 game/tools/gen_audio.py` -> 26 WAVs, 1165 KiB, all verified by the `wave` module;
  `Get-Source.ps1` runs the same command in setup and writes them to `game/audio/`.
- Fork apply simulation on a clean pinned upstream tree (`Apply-Fork.py` logic): all 13 patches
  (0380-0392) apply cleanly (`patch` 0 hunks failed); on current `main` the full `Apply-Fork.py`
  stops earlier at `0144a-...Shop.cpp` (pre-existing on main, not touched here; `Shop.cpp` is
  owned by the shop work). Also skipped in the Linux simulation only: `0349` launcher patch
  (its target lives in the repo's `launcher/`, not in the upstream archive).
- `g++ -std=c++23 -fsyntax-only` on all 13 changed files: 0 errors (only the pre-existing
  `nodiscard` warning on `VanGui::Begin` in `Ui.cpp`).
- Cost: `load_originals()` once at boot decodes 1.2 MiB of small WAVs (about 1.1 M samples,
  linear PCM memcpy in `decode_wav`) — a few milliseconds on the boot thread. Per play: one
  `std::map` lookup in `get()`/cue array index, one `time::now()`, one limiter map lookup, one
  `Mixer::play` (vector push, ~64-96 voices max). Mixer voice cap keeps mixing bounded at 64
  active voices; 3D plays stop at 40 Sfx voices before touching the mixer. No per-frame work was
  added except `sounds_.tick()` (already there) and the BR outside-zone check once per frame.

## Not tested on Linux / what to listen for on Windows

No Windows audio device, XAudio2, or Soldier Front data pack here: nothing was listened to.
On Windows (`Build Frontborne.cmd`, log line `Audio cues: ...` and `Sounds: N of 26 original cues`):

1. **Menu:** hover a button (soft tick, not every frame), click, BACK/Esc (descending two-tone),
   music plays (shipped `glum.mp3`; if the pack lacks it, the 12 s loop from `menu_theme.wav`) and
   obeys the Music and lobby-music switches in Settings.
2. **Shots:** fire each class: shipped gun sounds if present; pull `data/sound` or use a gun with
   no row to hear shot_rifle/smg/sniper/shotgun/pistol; a burst should keep about 3 tails.
3. **Hits:** hit a bot's body (tick), head (tick + ping), kill shot (higher tick); take a hit
   (thud), die (slump); watch the log for `Sound cue: ...`.
4. **Movement:** run on concrete, dirt/grass and metal (shipped steps; without a pack the original
   three), jump (push-off), land (thud), climb a ladder (metal rungs).
5. **Rounds:** round start banner stings, round end call; Battle Royale: klaxon when the drop
   phase ends and on each storm phase change, then every 10 s while outside the circle.
6. **Positions/volumes:** a bot firing to your left/right and far away (pan and quieter with
   distance, slightly duller behind), and with 8+ bots firing at once confirm no clipping or
   frame-time spike; move the four sliders under Settings -> Sound and confirm Effects covers
   shots/steps/storm/hurt, Interface covers clicks/hover/back/stings, Music covers the lobby.
