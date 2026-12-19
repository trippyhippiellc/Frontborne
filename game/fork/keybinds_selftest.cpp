// Frontborne keybinds self-test (keybinds pass, patches 2100-2139).
//
// Checks the keybinding model the Options screen and the settings file share
// (Shared/Game/OptionsModel.hpp): the default keys (today's behaviour, unchanged), the rules of a
// rebind (a key in use swaps the two actions; invalid and duplicate binds are rejected), save and
// reload of every key, a hand-edited file with duplicate or invalid keys, RESTORE DEFAULT
// KEYBINDS (the keys alone, not the rest of the options), and that every action has a unique
// key apart from the two default pairs the game has always had (Last weapon / Drop on F,
// Shoulder swap / Scorestreak: next on V).
//
// Build and run from a prepared source tree:
//   g++ -std=c++23 -O2 -IShared -IClient/Source -Ivendor/SFSDK/include fork/keybinds_selftest.cpp \
//       Client/Source/Game/Settings.cpp Client/Source/Engine/Platform/Input.cpp \
//       Client/Source/Engine/Platform/Gamepad.cpp \
//       Shared/Engine/Core/{Config,Strings,FileSystem,Log}.cpp -o keybinds_selftest && ./keybinds_selftest
#include "Game/OptionsModel.hpp"
#include "Game/Settings.hpp"

#include "Engine/Platform/Gamepad.hpp"
#include "Engine/Platform/Keys.hpp"

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <string>

using namespace lsf;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, int line) {
    ++g_checks;
    if (!ok) {
        ++g_failures;
        std::printf("  [FAIL] line %d\n", line);
    }
}
#define CHECK(c) check((c), __LINE__)
static bool near(float a, float b) { return std::fabs(a - b) <= 0.0006f; }

static std::filesystem::path g_file;
static void put(const std::string& text) {
    Settings::set_file(g_file);
    std::FILE* f = std::fopen(g_file.string().c_str(), "wb");
    if (!f) return;
    std::fwrite(text.data(), 1, text.size(), f);
    std::fclose(f);
}

// No bound key twice; a default pair may share its key only when allow_aliases is set.
static bool unique_keys(const Settings& s, bool allow_aliases) {
    for (size_t i = 0; i < s.binds.size(); ++i) {
        const unsigned key = s.binds[i];
        if (key == 0) continue;
        if (!opt::valid_keybind(key)) return false;
        for (size_t k = i + 1; k < s.binds.size(); ++k) {
            if (s.binds[k] != key) continue;
            if (!allow_aliases || !opt::default_alias(Action(i), Action(k))) return false;
        }
    }
    return true;
}

int main() {
    g_file = std::filesystem::temp_directory_path() / "frontborne_keybinds_selftest.cfg";
    Settings::set_file(g_file);

    // 1. Defaults: every action's key is today's key, the defaults of Settings are default_binds().
    {
        const Settings d;
        CHECK(d.binds == default_binds());
        auto is = [&](Action a, unsigned code) { return d.bind(a) == code; };
        CHECK(is(Action::Go, 'W') && is(Action::Back, 'S') && is(Action::StrafeLeft, 'A') && is(Action::StrafeRight, 'D'));
        CHECK(is(Action::Jump, VK_SPACE) && is(Action::Knee, VK_LCONTROL) && is(Action::Walk, VK_LSHIFT));
        CHECK(is(Action::Shoot, 0x100) && is(Action::Zoom, 0x101) && is(Action::Reload, 'R'));
        CHECK(is(Action::LastWeapon, 'F') && is(Action::Weapon1, '1') && is(Action::Weapon2, '2') && is(Action::Weapon3, '3') && is(Action::Weapon4, '4'));
        CHECK(is(Action::CameraMode, 'Q') && is(Action::ScoreView, VK_TAB) && is(Action::BigMap, 'M'));
        CHECK(is(Action::RadioCommand, 'Z') && is(Action::RadioGeneral, 'X') && is(Action::RadioReply, 'C'));
        CHECK(is(Action::NextWeapon, 0) && is(Action::PrevWeapon, 0));
        CHECK(is(Action::Use, 'E') && is(Action::Spray, 'T') && is(Action::DropWeapon, 'F'));
        CHECK(is(Action::PickUpWeapon, 'K') && is(Action::ThrowFrag, 'G'));
        CHECK(is(Action::Objective, 'O') && is(Action::HideHud, 'H') && is(Action::Blood, 'B') && is(Action::CenterView, VK_END));
        CHECK(is(Action::ShoulderSwap, 'V') && is(Action::StreakCycle, 'V') && is(Action::StreakUse, 'N'));
        CHECK(is(Action::TurnLeft, VK_LEFT) && is(Action::TurnRight, VK_RIGHT) && is(Action::LookUp, VK_UP) && is(Action::LookDown, VK_DOWN));
        CHECK(is(Action::Item1, '5') && is(Action::Item2, '6') && is(Action::Item3, '7'));
        // Every action has a name, a config.cfg name, an options label and a valid key (or 0).
        for (int i = 0; i < int(Action::Count); ++i) {
            const ActionInfo& info = action_info(Action(i));
            CHECK(info.key && *info.key && info.sf_name && *info.sf_name && info.label && *info.label);
            CHECK(info.default_code == 0 || opt::valid_keybind(info.default_code));
        }
        // Every action has a unique key, apart from the two default pairs the game always had.
        CHECK(unique_keys(d, true));
        int shared = 0;
        for (size_t i = 0; i < d.binds.size(); ++i)
            for (size_t k = i + 1; k < d.binds.size(); ++k)
                if (d.binds[i] && d.binds[i] == d.binds[k]) {
                    ++shared;
                    CHECK(opt::default_alias(Action(i), Action(k)));
                }
        CHECK(shared == 2);
        CHECK(opt::default_alias(Action::LastWeapon, Action::DropWeapon) && opt::default_alias(Action::ShoulderSwap, Action::StreakCycle));
        CHECK(!opt::default_alias(Action::Go, Action::Back));
        CHECK(opt::sanitize_binds(d.binds) == d.binds);
    }

    // 2. Which codes are keys: letters, digits, virtual keys and mouse buttons; not 0, the general
    // Shift / Ctrl / Alt, or anything out of range.
    {
        CHECK(opt::valid_keybind('A') && opt::valid_keybind('0') && opt::valid_keybind(VK_SPACE) && opt::valid_keybind(VK_LSHIFT) && opt::valid_keybind(VK_END));
        CHECK(opt::valid_keybind(0x100) && opt::valid_keybind(0x101) && opt::valid_keybind(0x104));
        CHECK(!opt::valid_keybind(0) && !opt::valid_keybind(VK_SHIFT) && !opt::valid_keybind(VK_CONTROL) && !opt::valid_keybind(VK_MENU));
        CHECK(!opt::valid_keybind(0x105) && !opt::valid_keybind(0x200) && !opt::valid_keybind(0xFFFF));
    }

    // 3. Binding a free key: the action takes it, nothing else moves.
    {
        Settings e;
        Action displaced = Action::Go;
        CHECK(opt::bind_key(e, Action::Reload, 'U', &displaced) == opt::BindResult::Bound);
        CHECK(e.bind(Action::Reload) == 'U' && displaced == Action::Count);
        CHECK(unique_keys(e, true));
        // Binding the key an action already has changes nothing.
        displaced = Action::Go;
        CHECK(opt::bind_key(e, Action::Reload, 'U', &displaced) == opt::BindResult::Bound && displaced == Action::Count);
        // An action with no key takes a free one: Bound.
        CHECK(opt::bind_key(e, Action::NextWeapon, 'L', &displaced) == opt::BindResult::Bound);
        CHECK(e.bind(Action::NextWeapon) == 'L' && displaced == Action::Count);
        // A mouse button is a key too.
        CHECK(opt::bind_key(e, Action::Use, 0x103, &displaced) == opt::BindResult::Bound && e.bind(Action::Use) == 0x103);
    }

    // 4. Conflict: the key goes to the picked action, the other action takes its old key (swap).
    {
        Settings e;
        Action displaced = Action::Count;
        CHECK(opt::bind_key(e, Action::Go, VK_SPACE, &displaced) == opt::BindResult::Swapped);
        CHECK(e.bind(Action::Go) == VK_SPACE && displaced == Action::Jump && e.bind(Action::Jump) == 'W');
        CHECK(e.bind(Action::Back) == 'S' && e.bind(Action::Reload) == 'R');
        CHECK(unique_keys(e, true));
        // The old 'W' now belongs to Jump alone; no other action has SPACE.
        for (int i = 0; i < int(Action::Count); ++i) {
            if (Action(i) == Action::Go || Action(i) == Action::Jump) continue;
            CHECK(e.bind(Action(i)) != VK_SPACE && e.bind(Action(i)) != 'W');
        }
        // Taking a key from an action that has no key: that action is left with none.
        displaced = Action::Count;
        CHECK(opt::bind_key(e, Action::NextWeapon, 'S', &displaced) == opt::BindResult::Swapped);
        CHECK(e.bind(Action::NextWeapon) == 'S' && displaced == Action::Back && e.bind(Action::Back) == 0);
        // Taking a key from a default pair: the first holder takes the old key, the second has none.
        Settings f;
        displaced = Action::Count;
        CHECK(opt::bind_key(f, Action::Go, 'V', &displaced) == opt::BindResult::Swapped);
        CHECK(f.bind(Action::Go) == 'V' && displaced == Action::ShoulderSwap);
        CHECK(f.bind(Action::ShoulderSwap) == 'W' && f.bind(Action::StreakCycle) == 0);
        int v = 0;
        for (size_t i = 0; i < f.binds.size(); ++i) v += f.bind(Action(i)) == 'V' ? 1 : 0;
        CHECK(v == 1 && unique_keys(f, true));
    }

    // 5. Invalid binds are rejected: no key at all, a general modifier, out of range. Nothing moves.
    {
        Settings e;
        const Binds before = e.binds;
        for (const unsigned bad : {0u, 0x10u, 0x11u, 0x12u, 0x105u, 0x200u, 0xFFFFu}) {
            Action displaced = Action::Go;
            CHECK(opt::bind_key(e, Action::Go, bad, &displaced) == opt::BindResult::Rejected);
            CHECK(displaced == Action::Count && e.binds == before);
        }
    }

    // 6. Save and load: a bound key, a swapped key and the untouched defaults all come back.
    {
        Settings e;
        CHECK(opt::bind_key(e, Action::Reload, 'U') == opt::BindResult::Bound);
        CHECK(opt::bind_key(e, Action::Go, VK_SPACE) == opt::BindResult::Swapped);   // Go SPACE, Jump W
        CHECK(opt::bind_key(e, Action::BigMap, 'L') == opt::BindResult::Bound);
        CHECK(e.save());
        Settings b;
        b.load();
        CHECK(b.binds == e.binds);
        CHECK(b.bind(Action::Reload) == 'U' && b.bind(Action::Go) == VK_SPACE && b.bind(Action::Jump) == 'W' && b.bind(Action::BigMap) == 'L');
        CHECK(b.bind(Action::Knee) == VK_LCONTROL && b.bind(Action::Walk) == VK_LSHIFT && b.bind(Action::ThrowFrag) == 'G' && b.bind(Action::PickUpWeapon) == 'K');
        CHECK(unique_keys(b, true));
        // The defaults alone survive a save and load, the two default pairs included.
        Settings d;
        CHECK(d.save());
        Settings loaded;
        loaded.load();
        CHECK(loaded.binds == default_binds());
        CHECK(loaded.bind(Action::LastWeapon) == 'F' && loaded.bind(Action::DropWeapon) == 'F');
        CHECK(loaded.bind(Action::ShoulderSwap) == 'V' && loaded.bind(Action::StreakCycle) == 'V');
        // The file holds one bind_<action> line per action.
        std::FILE* f = std::fopen(g_file.string().c_str(), "rb");
        std::string text;
        if (f) {
            char buf[4096];
            const size_t n = std::fread(buf, 1, sizeof(buf), f);
            text.assign(buf, n);
            std::fclose(f);
        }
        for (int i = 0; i < int(Action::Count); ++i) CHECK(text.find(std::string("bind_") + action_info(Action(i)).key) != std::string::npos);
        CHECK(text.find("bind_br_map = M") != std::string::npos && text.find("bind_throw_frag = G") != std::string::npos);
    }

    // 7. A hand-edited file: duplicate, invalid and unknown keys are rejected (no key), the first
    // owner keeps a duplicate, and the default pairs on their own default keys still load.
    {
        put("# Soldier Front Legacy settings (written by the game)\n"
            "fov = 90\n"
            "bind_go = S\nbind_back = S\nbind_jump = KEY300\nbind_knee = SHIFT\nbind_blood = NONE\nbind_spray = NOT_A_KEY\n"
            "bind_reload = R\nbind_last_weapon = F\nbind_drop_weapon = F\n");
        Settings o;
        o.load();
        CHECK(o.bind(Action::Go) == 'S' && o.bind(Action::Back) == 0);
        CHECK(o.bind(Action::Jump) == 0 && o.bind(Action::Knee) == 0 && o.bind(Action::Blood) == 0 && o.bind(Action::Spray) == 'T');
        CHECK(o.bind(Action::Reload) == 'R' && o.bind(Action::LastWeapon) == 'F' && o.bind(Action::DropWeapon) == 'F');
        CHECK(o.bind(Action::Walk) == VK_LSHIFT && near(o.fov, 90.0f));
        // A third action on the default pair's key is not allowed; with the pair broken none stays.
        put("bind_go = V\nbind_shoulder_swap = V\nbind_streak_cycle = V\n");
        Settings p;
        p.load();
        CHECK(p.bind(Action::Go) == 'V' && p.bind(Action::ShoulderSwap) == 0 && p.bind(Action::StreakCycle) == 0);
        // The same rules in memory.
        Binds raw = default_binds();
        raw[size_t(Action::Go)] = 'S', raw[size_t(Action::Back)] = 'S', raw[size_t(Action::Jump)] = 0x999, raw[size_t(Action::Knee)] = VK_CONTROL;
        const Binds clean = opt::sanitize_binds(raw);
        CHECK(clean[size_t(Action::Go)] == 'S' && clean[size_t(Action::Back)] == 0 && clean[size_t(Action::Jump)] == 0 && clean[size_t(Action::Knee)] == 0);
        Settings cleaned;
        cleaned.binds = clean;
        CHECK(unique_keys(cleaned, true));
    }

    // 8. RESTORE DEFAULT KEYBINDS resets the keys alone, not the other options.
    {
        Settings e;
        e.fov = 95.0f, e.sensitivity = 2.5f, e.ads_fov = 55.0f, e.invert_mouse = true, e.master_volume = 0.5f, e.always_run = true;
        e.pad.look = 1.8f, e.pad.enabled = false, e.pad.binds[size_t(Action::Reload)] = eng::kPadY;
        e.macros[0] = "test", e.crosshair.dot = true;
        CHECK(opt::bind_key(e, Action::Knee, 'C') == opt::BindResult::Swapped);   // C was Radio: reply
        CHECK(opt::bind_key(e, Action::BigMap, 'L') == opt::BindResult::Bound);
        CHECK(e.binds != default_binds());
        opt::restore_default_binds(e);
        CHECK(e.binds == default_binds());
        CHECK(near(e.fov, 95.0f) && near(e.sensitivity, 2.5f) && near(e.ads_fov, 55.0f) && e.invert_mouse && near(e.master_volume, 0.5f) && e.always_run);
        CHECK(near(e.pad.look, 1.8f) && !e.pad.enabled && e.pad.binds[size_t(Action::Reload)] == eng::kPadY);
        CHECK(e.macros[0] == "test" && e.crosshair.dot);
        // The Options Default button on the Keybinds page (Section::Keybinds) does the same.
        CHECK(opt::section_of(1, 0, 5) == opt::Section::Keybinds && opt::section_of(1, 0, 4) == opt::Section::Touch);
        CHECK(opt::bind_key(e, Action::HideHud, 'M') == opt::BindResult::Swapped && e.bind(Action::HideHud) == 'M');
        opt::reset_section(e, opt::Section::Keybinds);
        CHECK(e.binds == default_binds() && near(e.sensitivity, 2.5f) && !e.pad.enabled && near(e.fov, 95.0f));
    }

    Settings::set_file({});
    std::error_code ec;
    std::filesystem::remove(g_file, ec);
    std::printf("keybinds_selftest: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
