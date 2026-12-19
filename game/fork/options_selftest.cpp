// Frontborne Options self-test (full options and settings pass, patches 1620-1659).
//
// Checks the options model the Options screen and the settings file share (Shared/Game/
// OptionsModel.hpp): defaults, clamping of every range, slider snapping, save and reload round
// trip, an old settings file still loading, the values the game reads (fov, sensitivity, ADS,
// volumes, camera mode/shoulder/distance, pad, binds) and the per-page Default button. The rest
// of the checks are in options_selftest_checks.inc, options_selftest_more.inc and
// options_selftest_reset.inc beside this file (small parts, joined by #include).
//
// Build and run from a prepared source tree:
//   g++ -std=c++23 -O2 -IShared -IClient/Source -Ivendor/SFSDK/include fork/options_selftest.cpp \
//       Client/Source/Game/Settings.cpp Client/Source/Engine/Platform/Input.cpp \
//       Client/Source/Engine/Platform/Gamepad.cpp \
//       Shared/Engine/Core/{Config,Strings,FileSystem,Log}.cpp -o options_selftest && ./options_selftest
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

// Put every option field away from its default, inside its range (for Default/reset checks).
static void disturb(Settings& e) {
    e.fov = 95.0f, e.brightness = 1.4f, e.max_fps = 200, e.vsync = !e.vsync;
    e.antialiasing = 4, e.texture_filter = 4, e.shadows = Settings::Shadows::Feet, e.blood = !e.blood, e.bullet_marks = !e.bullet_marks;
    e.always_run = !e.always_run, e.hide_weapon = !e.hide_weapon, e.auto_switch = !e.auto_switch, e.scope_hold = !e.scope_hold;
    e.viewmodel_fov = 70.0f, e.third_person = false, e.third_person_right = false, e.third_person_distance = 220.0f;
    e.show_fps = false, e.show_netgraph = true, e.damage_numbers = true, e.remember = false, e.sharp_ui = false, e.crosshair.dot = true;
    e.master_volume = 0.5f, e.effects_volume = 0.4f, e.music_volume = 0.3f, e.ui_volume = 0.6f, e.ambience_volume = 0.25f, e.announcer_volume = 0.9f;
    e.lobby_music = false, e.radio_voice = 2;
    e.sensitivity = 2.5f, e.ads_sensitivity = 0.6f, e.scope_speed = 1.5f, e.ads_fov = 55.0f, e.invert_mouse = true;
    e.binds[size_t(Action::Knee)] = 'C', e.binds[size_t(Action::HideHud)] = 'J';
    e.pad.look = 1.8f, e.pad.enabled = false, e.touch.enabled = false, e.macros[0] = "test", e.global_chat = false;
}

int main() {
    g_file = std::filesystem::temp_directory_path() / "frontborne_options_selftest.cfg";

    // 1. Defaults, and the keybinds the Controls list shows.
    {
        const Settings d;
        CHECK(near(d.fov, 80.0f) && near(d.fov, opt::defaults::kFov) && near(d.brightness, 1.0f) && d.max_fps == 144);
        CHECK(near(d.sensitivity, 1.0f) && near(d.ads_sensitivity, 1.0f) && near(d.scope_speed, 1.0f) && near(d.ads_fov, 65.0f) && near(d.viewmodel_fov, 56.0f));
        CHECK(near(d.master_volume, 1.0f) && near(d.effects_volume, 1.0f) && near(d.music_volume, 0.7f) && near(d.ui_volume, 1.0f));
        CHECK(near(d.ambience_volume, 0.7f) && near(d.announcer_volume, 0.8f) && d.lobby_music && d.radio_voice == 0);
        CHECK(d.third_person && d.third_person_right && near(d.third_person_distance, 170.0f) && !d.invert_mouse && !d.scope_hold && d.pad.enabled);
        CHECK(d.binds[size_t(Action::Walk)] == VK_LSHIFT && d.binds[size_t(Action::Knee)] == VK_LCONTROL && d.binds[size_t(Action::Reload)] == 'R' &&
              d.binds[size_t(Action::Use)] == 'E' && d.binds[size_t(Action::ScoreView)] == VK_TAB);
    }

#include "options_selftest_checks.inc"

#include "options_selftest_more.inc"

#include "options_selftest_reset.inc"

    Settings::set_file({});
    std::error_code ec;
    std::filesystem::remove(g_file, ec);
    std::printf("options_selftest: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
