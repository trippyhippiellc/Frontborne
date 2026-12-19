# Keybinds (Options > Controls > Keybinds, patches 2100-2139)

Every gameplay keyboard and mouse binding is a setting. The player changes it in
**Options > Controls > Keybinds**; the change is saved in `settings.cfg` and the match reads it at
once (`GameWorld::binding_down` / `binding_pressed` look the key up in `Settings::binds` every
frame, so a confirmed change is live in a match that is still running).

The keys are in `Client/Source/Game/Settings.hpp` (`Action`, `Settings::binds`) and
`Settings.cpp` (`kActions`, the defaults). `Shared/Game/OptionsModel.hpp` holds the rebinding
rules (`valid_keybind`, `bind_key`, `sanitize_binds`, `restore_default_binds`).

## Default keys

| Action | Options row | `settings.cfg` line | Default |
| --- | --- | --- | --- |
| Go | Forward | `bind_go` | W |
| Back | Back | `bind_back` | S |
| StrafeLeft | Left | `bind_strafe_left` | A |
| StrafeRight | Right | `bind_strafe_right` | D |
| Jump | Jump | `bind_jump` | Space |
| Knee | Crouch | `bind_knee` | Left Ctrl |
| Walk | Sprint | `bind_walk` | Left Shift |
| Shoot | Fire | `bind_shoot` | Mouse 1 |
| Zoom | Scope | `bind_zoom` | Mouse 2 |
| Reload | Reload | `bind_reload` | R |
| Use | Use (plant, defuse, open) | `bind_use` | E |
| Spray | Spray | `bind_spray` | T |
| ThrowFrag | Throw selected throwable (hold to cook frag) | `bind_throw_frag` | G |
| ThrowCycle | Next throwable (frag, smoke, flash) | `bind_throw_cycle` | J |
| LastWeapon | Last weapon | `bind_last_weapon` | F |
| DropWeapon | Drop the weapon (hold) | `bind_drop_weapon` | F (same as Last weapon: tap switches, hold drops) |
| PickUpWeapon | Pick up a weapon | `bind_pick_up` | K |
| Weapon1 | Primary | `bind_weapon_1` | 1 |
| Weapon2 | Sidearm | `bind_weapon_2` | 2 |
| Weapon3 | Melee | `bind_weapon_3` | 3 |
| Weapon4 | Throwing | `bind_weapon_4` | 4 |
| NextWeapon | Next weapon | `bind_next_weapon` | none (the mouse wheel) |
| PrevWeapon | Previous weapon | `bind_prev_weapon` | none (the mouse wheel) |
| CameraMode | View mode (set by room) | `bind_camera` | Q |
| ScoreView | Scores | `bind_scores` | Tab (hold) |
| BigMap | Big map (BR) | `bind_br_map` | M |
| RadioCommand | Radio: command | `bind_radio_command` | Z |
| RadioGeneral | Radio: general | `bind_radio_general` | X |
| RadioReply | Radio: reply | `bind_radio_reply` | C |
| Objective | The mission (hold) | `bind_objective` | O |
| HideHud | Hide the HUD | `bind_hide_hud` | H |
| Blood | Blood on / off | `bind_blood` | B |
| CenterView | Level the view | `bind_center_view` | End |
| ShoulderSwap | Swap shoulder (3P) | `bind_shoulder_swap` | V |
| StreakCycle | Scorestreak: next | `bind_streak_cycle` | V |
| StreakUse | Scorestreak: call in | `bind_streak_use` | N |
| TurnLeft | Turn left | `bind_turn_left` | Left arrow |
| TurnRight | Turn right | `bind_turn_right` | Right arrow |
| LookUp | Look up | `bind_look_up` | Up arrow |
| LookDown | Look down | `bind_look_down` | Down arrow |
| Item1 | Horror item 1 | `bind_item_1` | 5 |
| Item2 | Horror item 2 | `bind_item_2` | 6 |
| Item3 | Horror item 3 | `bind_item_3` | 7 |

The defaults are the current game's keys, unchanged (Left Shift sprints, Left Ctrl crouches,
double-tap Shift tac-sprints, Ctrl slide while sprinting, Space jumps, R reloads, E uses, 1/2/3/4
pick a weapon slot, G throws the selected throwable (frag by default), J cycles frag/smoke/flash, and K picks up a weapon, Tab shows the scoreboard, M opens the
Battle Royale map).

Two pairs share a key out of the box on purpose: **Last weapon / Drop the weapon** on F (a tap
switches, a hold drops) and **Shoulder swap / Scorestreak: next** on V. Every other key belongs to
one action. A rebind never creates a new share (see below).

## How rebinding works

1. Open **Options > Controls > Keybinds** (the last tab on the Controls row).
2. Click the key plate of an action (or point at it with the controller's stick pointer and
   press A / click). The plate says **press a key**.
3. Press the new key or mouse button. It becomes the action's key.
   - **Esc** cancels and keeps the old key.
   - **Backspace** removes the key (the action has none until bound again; shown as `-`).
   - The general Shift, Ctrl and Alt keys are not bindings: the left and right ones are, and the
     side held is what is kept.
4. If the key you press is already another action's key, the two **swap**: your action takes the
   key, and that action takes your action's old key. The line under the heading says so for a few
   seconds, for example: `Swapped: Forward took SPACE; Jump now has W.`
   - If your action had no key, the other action is left with none.
   - If the key is one of the two default pairs' keys (F or V), the first holder takes your old key
     and the second holder is left with none, so the key ends up on your action alone.
5. **RESTORE DEFAULT KEYBINDS** (top right of the page) puts every key back to the default in the
   table above. It resets the keybinds only: sensitivity, the mouse, the controller, the volumes
   and every other option stay as they are. The dialog's **Default** button on the Keybinds page
   does the same.

**Confirm** saves the settings to `settings.cfg` with the rest of the options. **Cancel** leaves
the file and the running game as they were.

### Settings file

Each action is one line, `bind_<action> = <key name>`, with the names
`Engine/Platform/Input.cpp` uses: letters and digits as themselves (`W`, `1`), `SPACE`, `LCTRL`,
`LSHIFT`, `LALT`, `TAB`, `ENTER`, `END`, `UP`, `DOWN`, `LEFT`, `RIGHT`, `F1`..`F12`, the numpad
keys, and `MOUSE1`..`MOUSE5`. A key that is not bound is written `NONE`.

When the file is loaded, a key the game cannot use is dropped (the action has no key): no key
(`NONE`), a general Shift / Ctrl / Alt, or a code out of range. A key written for two actions is
kept by the first action only (in the `Action` order above); the other is dropped. The only
duplicates kept are the two default pairs on their own default key (F and V), so a saved default
file loads back exactly as it was saved. The old `binds_version < 2` migration (Shift crouch /
Ctrl walk to Ctrl crouch / Shift sprint) still runs after that.

## Fixed keys (not rebindable)

These are not gameplay bindings and stay as they are:

- **Esc**: the match menu (also cancels a key waiting on the Keybinds page).
- **Enter, Y, F3, F4, F5, F6**: chat, and the chat channel.
- **Alt + 1..0**: chat macros (Options > Macro). **1..0** while a radio list is open: the radio
  line.
- **F7**: the performance overlay. **F8, F9, F10**: the development console (dev keys). They are
  fixed and not on the Keybinds page.
- Death cam / spectator / free watch: Space or a mouse button skips the kill cam, Left and Right
  arrows or mouse 1/2 move through the targets, V changes the watch view; the watch's own movement
  keys (W, A, S, D, E, Q, Shift, Ctrl). The Replay screen keeps its own keys (Space, `[`, `]`,
  Esc).
- **Controller buttons**: the controller page lists fixed buttons for now (face buttons jump,
  crouch, reload, change weapon, triggers fire and scope, Start opens the menu and throws a frag).
  The Keybinds page does not change them; its heading says "Controller bindings are fixed for now."
  The pad bindings stay in `settings.cfg` as `pad_<action>` lines.

## Tests

`game/fork/keybinds_selftest.cpp` checks the defaults, the rebinding and swap rules, invalid and
duplicate rejection, save and load, and RESTORE DEFAULT KEYBINDS. Run it with the command in
`fork/README.md`. `options_selftest` covers the rest of the settings and the Options sections.
