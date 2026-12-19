# Audio pass 2: music, per-map ambience and announcer (patches 1540-1547)

Made by code only: `tools/audio_music.py` (stdlib Python, fixed seed) writes 24 WAVs into
`audio/music/` and `audio/music_manifest.json`. `Get-Source.ps1` runs it after `gen_audio.py`.
Nothing recorded or copyrighted is used.

## What is in the pack (24 cues, 7687 KiB, about 18 s to generate)

| Kind | Cues | Rate | Size |
|---|---|---|---|
| Music | menu loop 60.0 s, tension loop 8.0 s, countdown 0.95 s, victory 2.10 s, defeat 2.20 s | 44.1 kHz mono 16-bit | 6309 KiB |
| Ambience | foundry, city, snow, canal, power, highland loops, 3.00 s each | 22.05 kHz mono 16-bit | 775 KiB |
| Announcer | match start, 10 s countdown, double kill, triple kill, revenge, headshot streak, objective captured, objective lost, bomb planted, bomb defused, storm warning, victory, defeat (0.70-1.40 s) | 22.05 kHz mono 16-bit | 602 KiB |

The base pack (`audio/manifest.json`, 63 cues) is not changed. `music/` is a subfolder, so
`audio_check.py` still sees only the base pack's WAVs; it now also accepts kCues rows that come
from `music_manifest.json`.

## C++ wiring

- `Audio/Sounds.hpp/.cpp` (patch 1540-1541):
  - `Cue` and `kCues` gain the 24 new entries; `load_originals()` reads `music_manifest.json`
    beside `manifest.json` (file, bus, volume, loop override).
  - Buses: music on Music (`music_volume`), per-map ambience loops on Ambience with an extra
    `ambience_gain_` (`ambience_volume`) inside `effects_volume`, announcer on Dialogue, which
    now follows `announcer_volume` (nothing else used Dialogue).
  - `ambience_for_map(id)`: `foundry` -> foundry, `brickyard` -> city, `frost_harbor` -> snow,
    `old_canal` -> canal, `power_station` -> power, `highland_ridge` -> highland,
    `iron_valley` -> the existing valley bed.
  - `start_match_music` / `stop_match_music`: one looped Music voice for the tension bed.
  - `set_music(true)` plays `music_menu` when present, else the archive `glum.mp3`, else
    `menu_theme.wav`.
- `World/MatchAudio.hpp/.cpp` (1542-1543):
  - `round_start(true)`: announcer match start + tension loop starts. Later rounds keep the loop.
  - `storm_warning()`: announcer storm warning with the existing klaxon.
  - `countdown_10()`: announcer 10 s call + countdown sting.
  - `bomb(planted)`, `objective(captured)`, `match_over(won)`: bomb and objective calls; match
    end stops the tension loop and plays the victory or defeat announcer call + sting.
  - `kill_call(flags)`: one announcer call per kill, precedence multi (triple) > double > revenge
    > headshot streak (2+ head shot kills in a row without another kill or your death).
- `World/GameWorld.cpp` (1544): MatchBegin starts `ambience_for_map(settings_.map)`; MatchOver
  calls `match_over(won)`; `update` calls `countdown_10()` once when `round_time_` crosses 10 s.
- `World/Objectives.cpp` (1545): Planted/Defused call `bomb()`; ConsoleTaken and StrongholdTaken
  call `objective(captured)` (Attackers/Red for consoles, the event's team vs yours for
  strongholds).
- `Game/Settings.hpp/.cpp` (1546-1547): new saved values `ambience_volume` (0.7) and
  `announcer_volume` (0.8). No Options rows were added (Home.cpp parts and UiLayout.hpp are
  owned elsewhere); the values load from and save to the settings file.

No per-frame mixing work was added: playback is still one voice per cue with the existing gaps,
the existing 64-voice mixer cap and 40-voice 3D budget; loops are the only new long-lived voices
(one ambience + one tension music).

## Checks

- `python3 tools/gen_audio.py` (63 cues) and `python3 tools/audio_music.py` (24 cues, 18 s,
  7.87 MB) run clean on Linux; `audio_check.py` and `audio_check2.py` pass in a tree with all
  317 fork patches applied (309 existing + 8 new).
- `g++ -std=c++23 -fsyntax-only` on Sounds.cpp, MatchAudio.cpp, GameWorld.cpp, Objectives.cpp
  and Settings.cpp: 0 errors (Linux syntax check only, no MSVC, no Win32 audio device).
- Nothing was listened to here; no MSVC build, no XAudio2, no game data.
