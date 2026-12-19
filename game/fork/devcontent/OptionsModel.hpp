// Frontborne options model: the ranges, defaults, snapping and per-section reset used by the
// Options screen (Client/Source/Game/Screens/Options.cpp) and the settings file
// (Client/Source/Game/Settings.cpp). Header-only and free of game/engine includes beyond
// Settings.hpp, so fork/options_selftest.cpp can check every range, default and reset on any
// machine.
#pragma once

#include "Game/Settings.hpp"

#include <algorithm>
#include <cmath>
#include <initializer_list>

namespace lsf::opt {

// One slider's limits and its step. Settings::load() clamps to the same lo/hi numbers; the
// Options rows snap to step, and Save writes the snapped value.
struct Range {
    float lo, hi, step;
};

inline constexpr Range kFov{60.0f, 110.0f, 1.0f};                  // horizontal degrees at 16:9
inline constexpr Range kBrightness{0.5f, 2.0f, 0.05f};             // gamma / exposure
inline constexpr Range kMaxFps{30.0f, 360.0f, 1.0f};
inline constexpr Range kSensitivity{0.05f, 10.0f, 0.05f};          // hip-fire mouse speed
inline constexpr Range kAdsSensitivity{0.05f, 5.0f, 0.05f};        // ADS multiplier
inline constexpr Range kScopeSpeed{0.2f, 3.0f, 0.05f};             // scope aim speed
inline constexpr Range kAdsFov{35.0f, 90.0f, 1.0f};                // horizontal degrees at full aim
inline constexpr Range kViewmodelFov{40.0f, 80.0f, 1.0f};          // weapon-in-hand lens, vertical
inline constexpr Range kVolume{0.0f, 1.0f, 0.05f};                 // every volume row
inline constexpr Range kPadLook{0.2f, 3.0f, 0.05f};
inline constexpr Range kPadLookVertical{0.3f, 1.5f, 0.05f};
inline constexpr Range kPadDeadZone{0.0f, 0.4f, 0.02f};
inline constexpr Range kPadAimAssist{0.0f, 100.0f, 5.0f};          // percent: 0 = Off, 35 = default
inline constexpr Range kThirdPersonDistance{120.0f, 260.0f, 5.0f}; // cm behind the eye at the hip

// What the game first has. Settings' own member defaults are the same numbers; the self-test
// checks them against these.
namespace defaults {
inline constexpr float kFov = 80.0f;
inline constexpr float kBrightness = 1.0f;
inline constexpr int kMaxFps = 144;
inline constexpr float kSensitivity = 1.0f;
inline constexpr float kAdsSensitivity = 1.0f;
inline constexpr float kScopeSpeed = 1.0f;
inline constexpr float kAdsFov = 65.0f;
inline constexpr float kViewmodelFov = 56.0f;
inline constexpr float kMasterVolume = 1.0f;
inline constexpr float kEffectsVolume = 1.0f;
inline constexpr float kMusicVolume = 0.7f;
inline constexpr float kUiVolume = 1.0f;
inline constexpr float kAmbienceVolume = 0.7f;
inline constexpr float kAnnouncerVolume = 0.8f;
inline constexpr bool kThirdPerson = true;
inline constexpr bool kThirdPersonRight = true;
inline constexpr float kThirdPersonDistance = 170.0f;
inline constexpr float kPadAimAssist = 35.0f;   // percent of the assist scale; 0 turns it off
inline constexpr int kPadAimCurve = 1;          // 0 Linear, 1 Exponential (old Smooth stick), 2 Dynamic
}  // namespace defaults

inline float clamp(float v, Range r) { return std::clamp(v, r.lo, r.hi); }
inline int clamp_int(int v, Range r) { return std::clamp(v, int(r.lo), int(r.hi)); }

// Clamp to the range, then to the nearest step above lo. NaN goes to lo.
inline float snap(float v, Range r) {
    if (!(v == v)) return r.lo;
    if (v <= r.lo) return r.lo;
    if (v >= r.hi) return r.hi;
    const float n = std::round((v - r.lo) / r.step);
    return std::clamp(r.lo + n * r.step, r.lo, r.hi);
}

// One resettable part of the Options screen (the Default button resets the page in front).
enum class Section { Display, Graphics, Sound, Game, Crosshair, Fidelity, Keys, Controller, Radio, MatchKeys, Touch, Keybinds, Macro };

// Which section a page is: tab 0 = System (Display, Graphics, Sound, Game, Crosshair, Fidelity),
// tab 1 = Controls (Keys, Controller, Radio, Match, Touch, Keybinds), tab 2 = Macro.
inline Section section_of(int tab, int system_sub, int settings_sub) {
    if (tab == 0) {
        switch (system_sub) {
            case 0: return Section::Display;
            case 1: return Section::Graphics;
            case 2: return Section::Sound;
            case 3: return Section::Game;
            case 4: return Section::Crosshair;
            default: return Section::Fidelity;
        }
    }
    if (tab == 1) {
        switch (settings_sub) {
            case 0: return Section::Keys;
            case 1: return Section::Controller;
            case 2: return Section::Radio;
            case 3: return Section::MatchKeys;
            case 4: return Section::Touch;
            default: return Section::Keybinds;
        }
    }
    return Section::Macro;
}

// Put one section back as the game first has it. Other sections are left alone.
inline void reset_section(Settings& e, Section s) {
    const Settings d;
    switch (s) {
        case Section::Display:
            e.renderer = d.renderer, e.borderless = d.borderless, e.width = d.width, e.height = d.height;
            e.full_width = d.full_width, e.full_height = d.full_height, e.aspect = d.aspect, e.scaling = d.scaling;
            e.vsync = d.vsync, e.max_fps = d.max_fps, e.brightness = d.brightness, e.fov = d.fov;
            break;
        case Section::Graphics:
            e.antialiasing = d.antialiasing, e.texture_filter = d.texture_filter, e.shadows = d.shadows;
            e.bullet_marks = d.bullet_marks, e.spent_cases = d.spent_cases, e.blood = d.blood, e.impact_dust = d.impact_dust, e.step_effects = d.step_effects;
            e.fidelity = d.fidelity, e.finish = d.finish;
            break;
        case Section::Sound:
            e.master_volume = d.master_volume, e.effects_volume = d.effects_volume, e.music_volume = d.music_volume, e.ui_volume = d.ui_volume;
            e.ambience_volume = d.ambience_volume, e.announcer_volume = d.announcer_volume, e.lobby_music = d.lobby_music, e.radio_voice = d.radio_voice;
            break;
        case Section::Game:
            e.always_run = d.always_run, e.hide_weapon = d.hide_weapon, e.auto_switch = d.auto_switch, e.scope_hold = d.scope_hold;
            e.viewmodel_fov = d.viewmodel_fov, e.third_person = d.third_person, e.third_person_right = d.third_person_right,
            e.third_person_distance = d.third_person_distance;
            e.show_fps = d.show_fps, e.show_netgraph = d.show_netgraph, e.damage_numbers = d.damage_numbers, e.remember = d.remember, e.sharp_ui = d.sharp_ui;
            break;
        case Section::Crosshair: e.crosshair = d.crosshair; break;
        case Section::Fidelity: e.fidelity = d.fidelity, e.finish = d.finish; break;
        case Section::Keys:
            e.binds = d.binds, e.sensitivity = d.sensitivity, e.ads_sensitivity = d.ads_sensitivity, e.scope_speed = d.scope_speed;
            e.ads_fov = d.ads_fov, e.invert_mouse = d.invert_mouse;
            break;
        case Section::Controller: e.pad = d.pad; break;
        case Section::Radio: break;   // the radio page lists lines; it has no setting of its own
        case Section::MatchKeys:
            for (const Action a : {Action::DropWeapon, Action::PickUpWeapon, Action::Objective, Action::HideHud, Action::Blood, Action::TurnLeft,
                                   Action::TurnRight, Action::LookUp, Action::LookDown, Action::CenterView, Action::Item1, Action::Item2, Action::Item3})
                e.binds[size_t(a)] = d.binds[size_t(a)];
            break;
        case Section::Touch: e.touch = d.touch; break;
        case Section::Keybinds: e.binds = d.binds; break;   // the keys only, not the mouse or the pad
        case Section::Macro: e.macros = d.macros, e.global_chat = d.global_chat; break;
    }
}

// ── Keybinds (Options > Controls > Keybinds) ────────────────────────────────────
// Every action has one key (Action in Settings.hpp). A binding code is a virtual key
// (1..0xFE, not the general Shift / Ctrl / Alt) or a mouse button (0x100 + button). 0 is no key.
inline constexpr unsigned kBindNone = 0;
inline constexpr unsigned kBindMouseLast = 0x104;   // 0x104 = the fifth mouse button
inline constexpr unsigned kBindGenericShift = 0x10, kBindGenericControl = 0x11, kBindGenericAlt = 0x12;

inline bool valid_keybind(unsigned code) {
    if (code == kBindNone || code > kBindMouseLast) return false;
    // Shift, Ctrl and Alt arrive as both the general key and its side: only the side is a binding.
    if (code == kBindGenericShift || code == kBindGenericControl || code == kBindGenericAlt) return false;
    return true;
}

// The pairs that share a key out of the box, on purpose: Last weapon and Drop (a tap and a hold on
// F, the original's) and Shoulder swap / Scorestreak: next (V). Every other key belongs to one
// action. A rebind never creates a new share: the key goes to the action picked and every action
// that had it gives it up.
inline bool default_alias(Action a, Action b) {
    auto pair = [&](Action x, Action y) { return (a == x && b == y) || (a == y && b == x); };
    return pair(Action::LastWeapon, Action::DropWeapon) || pair(Action::ShoulderSwap, Action::StreakCycle);
}

enum class BindResult { Bound, Swapped, Rejected };

// Give action a the key code. The action that had the key gets a's old key when a had one (the two
// swap); with a second holder (a default pair) or with a unbound, that holder has no key. An
// invalid code (none, a general modifier, out of range) changes nothing and returns Rejected.
// `displaced` (when given) is the first action that lost the key, or Action::Count when none did.
inline BindResult bind_key(Settings& e, Action a, unsigned code, Action* displaced = nullptr) {
    if (displaced) *displaced = Action::Count;
    if (!valid_keybind(code) || int(a) < 0 || int(a) >= int(Action::Count)) return BindResult::Rejected;
    const size_t at = size_t(a);
    const unsigned old = e.binds[at];
    if (old == code) return BindResult::Bound;
    bool swapped = false, gave = false;
    for (size_t k = 0; k < e.binds.size(); ++k) {
        if (k == at || e.binds[k] != code) continue;
        if (!swapped && displaced) *displaced = Action(k);
        if (!gave && old != kBindNone) e.binds[k] = old, gave = true;
        else e.binds[k] = kBindNone;
        swapped = true;
    }
    e.binds[at] = code;
    return swapped ? BindResult::Swapped : BindResult::Bound;
}

// RESTORE DEFAULT KEYBINDS: the keys alone, as the game first has them. The rest of the options
// (sensitivity, the mouse, the controller, the volumes ...) stay as they are.
inline void restore_default_binds(Settings& e) { e.binds = default_binds(); }

// What a settings file is allowed to hold: an invalid code is dropped (no key), and a key held
// twice is kept by the first action only -- except the two default pairs on their own default
// keys. A hand-edited file cannot give two actions one key.
inline Binds sanitize_binds(const Binds& in) {
    const Binds def = default_binds();
    Binds out = in;
    std::array<int, kBindMouseLast + 1> owner;
    owner.fill(-1);
    for (size_t i = 0; i < out.size(); ++i) {
        const unsigned code = out[i];
        if (code == kBindNone) continue;
        if (!valid_keybind(code)) {
            out[i] = kBindNone;
            continue;
        }
        int& at = owner[code];
        if (at >= 0) {
            const bool alias = default_alias(Action(i), Action(size_t(at))) && code == def[i] && code == def[size_t(at)];
            if (!alias) {
                out[i] = kBindNone;
                continue;
            }
        }
        at = int(i);
    }
    return out;
}

// The Options dialog's stage boxes (1600x900 units, fitted like the rest of the menu). The dialog
// is the old User Setting window, kept in the middle of the screen; every page stays between the
// tab line and the button bar so no row can touch another page or the buttons.
namespace layout {
inline constexpr float kDialogX0 = 182.0f, kDialogY0 = 126.0f, kDialogX1 = 842.0f, kDialogY1 = 646.0f;
inline constexpr float kLeftX0 = kDialogX0 + 16.0f, kLeftX1 = kDialogX0 + 318.0f;
inline constexpr float kRightX0 = kDialogX0 + 342.0f, kRightX1 = kDialogX1 - 16.0f;
inline constexpr float kRow = 22.0f;
inline constexpr float kContentTop = kDialogY0 + 114.0f;   // first page heading line (below the tab rows)
inline constexpr float kButtonsY = kDialogY1 - 50.0f;
inline constexpr float kContentBottom = kButtonsY - 1.0f;   // nothing on a page goes below this line
}  // namespace layout

}  // namespace lsf::opt
