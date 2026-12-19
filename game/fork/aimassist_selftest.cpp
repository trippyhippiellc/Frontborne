// Frontborne aim assist and response curve self-test (patches 1820-1829).
//
// Checks the pure functions in Shared/Game/AimAssist.hpp with fake targets: mouse never gets
// assist, walls/teammates/dead/downed targets give none, cone and range limits, slowdown and
// magnetism caps, idle stick gives no pull, sniper scope has no magnetism, strength Off disables
// everything, and the new Controller settings save, load, clamp and reset.
//
// Build and run from a prepared source tree:
//   g++ -std=c++23 -O2 -IShared -IClient/Source -Ivendor/SFSDK/include fork/aimassist_selftest.cpp \
//       Client/Source/Game/Settings.cpp Client/Source/Engine/Platform/Input.cpp \
//       Client/Source/Engine/Platform/Gamepad.cpp \
//       Shared/Engine/Core/{Config,Strings,FileSystem,Log}.cpp -o aimassist_selftest && ./aimassist_selftest
#include "Game/AimAssist.hpp"
#include "Game/OptionsModel.hpp"
#include "Game/Settings.hpp"

#include "Engine/Platform/Gamepad.hpp"
#include "Engine/Platform/Keys.hpp"

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <string>

using namespace lsf;
using eng::Vec3;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, int line) {
    ++g_checks;
    if (!ok) {
        ++g_failures;
        std::printf("  [FAIL] line %d\n", line);
    }
}
#define CHECK(c) check((c), __LINE__)
static bool near(float a, float b, float eps = 1e-3f) { return std::fabs(a - b) <= eps; }

// A target `angle` degrees right of the aim ray, `dist` cm away, level with the eye.
static aa::Target target_at(float angle_deg, float dist_cm) {
    aa::Target t;
    const float a = angle_deg * eng::kDegToRad;
    t.center = Vec3{std::sin(a) * dist_cm, 160.0f, std::cos(a) * dist_cm};
    return t;
}

static aa::Input base_input() {
    aa::Input in;
    in.eye = Vec3{0, 160, 0};
    in.yaw = 0.0f;
    in.pitch = 0.0f;
    in.strength = 0.35f;   // default 35 %
    in.ads = 0.0f;
    in.scoped = false;
    in.gamepad = true;
    in.stick_active = true;
    in.stick_mag = 1.0f;
    in.dt = 1.0f / 60.0f;
    return in;
}

static std::filesystem::path g_file;
static void put(const std::string& text) {
    Settings::set_file(g_file);
    std::FILE* f = std::fopen(g_file.string().c_str(), "wb");
    if (!f) return;
    std::fwrite(text.data(), 1, text.size(), f);
    std::fclose(f);
}

int main() {
    g_file = std::filesystem::temp_directory_path() / "frontborne_aimassist_selftest.cfg";

    // 1. Response curve shape: Linear = x, Exponential = x^2, Dynamic = 0.25 x + 0.75 x^3.
    {
        CHECK(near(aa::curve_shape(0.0f, aa::Curve::Linear), 0.0f) && near(aa::curve_shape(1.0f, aa::Curve::Linear), 1.0f));
        CHECK(near(aa::curve_shape(0.5f, aa::Curve::Linear), 0.5f));
        CHECK(near(aa::curve_shape(0.5f, aa::Curve::Exponential), 0.25f));
        CHECK(near(aa::curve_shape(0.5f, aa::Curve::Dynamic), 0.25f * 0.5f + 0.75f * 0.125f));
        CHECK(near(aa::curve_shape(1.0f, aa::Curve::Exponential), 1.0f) && near(aa::curve_shape(1.0f, aa::Curve::Dynamic), 1.0f));
        // Small push aims slowly, full push turns fast; every curve is monotonic.
        bool mono = true, slow = true;
        for (int c = 0; c < 3; ++c) {
            const aa::Curve curve = aa::Curve(c);
            float last = -1.0f;
            for (int i = 0; i <= 40; ++i) {
                const float t = float(i) / 40.0f;
                const float y = aa::curve_shape(t, curve);
                if (y < last - 1e-5f) mono = false;
                if (curve != aa::Curve::Linear && t > 0.0f && t < 0.5f && y >= t) slow = false;
                last = y;
            }
        }
        CHECK(mono && slow);
        // Curve keeps the stick direction and only changes its length; a diagonal is not faster.
        float x = 0.3f, y = 0.4f;   // length 0.5 -> Exponential 0.25 -> same direction, half length
        aa::shape_curve(x, y, aa::Curve::Exponential);
        CHECK(near(x, 0.15f, 1e-4f) && near(y, 0.2f, 1e-4f));
        x = 1.0f, y = 1.0f;
        aa::shape_curve(x, y, aa::Curve::Linear);
        CHECK(std::sqrt(x * x + y * y) <= 1.0f + 1e-4f);
        x = 0.01f, y = 0.0f;
        aa::shape_curve(x, y, aa::Curve::Dynamic);
        CHECK(x > 0.0f && x <= 0.01f && y == 0.0f);
    }

    // 2. A clean enemy at the centre of the aim gives slowdown and a small pull.
    const aa::Target centre[1] = {target_at(0.0f, 1000.0f)};
    {
        const aa::Input in = base_input();
        const aa::Result r = aa::evaluate(in, centre, 1);
        CHECK(r.active && r.target == 0 && near(r.angle_deg, 0.0f) && near(r.distance_cm, 1000.0f, 0.5f));
        CHECK(near(r.slowdown, 0.35f, 0.002f) && near(r.look_scale, 0.65f, 0.002f));
        CHECK(r.slowdown <= aa::kMaxSlowdown);
        CHECK(r.yaw_delta_deg == 0.0f && r.pitch_delta_deg == 0.0f);   // dead centre: nothing to pull
    }

    // 3. Mouse/keyboard input never gets assist.
    {
        aa::Input in = base_input();
        in.gamepad = false;
        const aa::Target near_t[1] = {target_at(2.0f, 1000.0f)};
        const aa::Result r = aa::evaluate(in, near_t, 1);
        CHECK(!r.active && r.slowdown == 0.0f && r.look_scale == 1.0f && r.yaw_delta_deg == 0.0f && r.pitch_delta_deg == 0.0f);
    }

    // 4. A target behind a wall (no clear line of sight) gives none; smoke on the line blocks it.
    {
        aa::Target wall[1] = {target_at(0.0f, 1000.0f)};
        wall[0].visible = false;
        const aa::Result r = aa::evaluate(base_input(), wall, 1);
        CHECK(!r.active && r.slowdown == 0.0f && r.yaw_delta_deg == 0.0f);
        const Vec3 eye{0, 160, 0}, enemy{0, 160, 1000};
        CHECK(aa::blocked_by_smoke(eye, enemy, Vec3{0, 200, 500}));
        CHECK(aa::blocked_by_smoke(eye, enemy, Vec3{150, 160, 500}));            // within 220 cm of the line
        CHECK(!aa::blocked_by_smoke(eye, enemy, Vec3{400, 160, 500}));           // clear to the side
        CHECK(!aa::blocked_by_smoke(eye, enemy, Vec3{0, 160, 1300}));            // beyond the target
    }

    // 5. A teammate, a dead player and a downed player give none.
    {
        aa::Target tm[1] = {target_at(0.0f, 1000.0f)};
        tm[0].teammate = true;
        CHECK(!aa::evaluate(base_input(), tm, 1).active);
        aa::Target dead[1] = {target_at(0.0f, 1000.0f)};
        dead[0].alive = false;
        CHECK(!aa::evaluate(base_input(), dead, 1).active);
        aa::Target downed[1] = {target_at(0.0f, 1000.0f)};
        downed[0].downed = true;
        CHECK(!aa::evaluate(base_input(), downed, 1).active);
    }

    // 6. Cone (5 degrees half-angle) and range (35 m) limits.
    {
        const aa::Target inside[1] = {target_at(4.0f, 1000.0f)};
        const aa::Target outside[1] = {target_at(6.0f, 1000.0f)};
        CHECK(aa::evaluate(base_input(), inside, 1).active);
        CHECK(!aa::evaluate(base_input(), outside, 1).active);
        const aa::Target far_ok[1] = {target_at(0.0f, 3400.0f)};
        const aa::Target too_far[1] = {target_at(0.0f, 3600.0f)};
        CHECK(aa::evaluate(base_input(), far_ok, 1).active);
        CHECK(!aa::evaluate(base_input(), too_far, 1).active);
        // The target at the cone edge gets less slowdown than the same target at the centre.
        const aa::Target edge[1] = {target_at(4.5f, 1000.0f)};
        const aa::Result rc = aa::evaluate(base_input(), centre, 1);
        const aa::Result re = aa::evaluate(base_input(), edge, 1);
        CHECK(re.active && re.slowdown > 0.0f && re.slowdown < rc.slowdown);
    }

    // 7. Slowdown cap and magnetism cap; pull needs a held stick and never snaps.
    {
        aa::Input in = base_input();
        in.strength = 1.0f;
        const aa::Result r = aa::evaluate(in, centre, 1);
        CHECK(near(r.slowdown, aa::kMaxSlowdown, 1e-4f) && r.slowdown <= aa::kMaxSlowdown);
        // Target 2 degrees to the right: the pull is toward it (positive yaw) and capped per second.
        const aa::Target side[1] = {target_at(2.0f, 1000.0f)};
        in.dt = 0.05f;
        const aa::Result pull = aa::evaluate(in, side, 1);
        CHECK(pull.active && pull.yaw_delta_deg > 0.0f && pull.pitch_delta_deg == 0.0f);
        CHECK(std::fabs(pull.yaw_delta_deg) <= aa::kMagnetismMaxDegPerSec * in.dt + 1e-4f);
        CHECK(std::fabs(pull.yaw_delta_deg) < 2.0f);   // never snaps to the target in one frame
        // Even a long frame cannot pull more than the per-second cap.
        in.dt = 10.0f;
        const aa::Result slow_frame = aa::evaluate(in, side, 1);
        CHECK(std::fabs(slow_frame.yaw_delta_deg) <= aa::kMagnetismMaxDegPerSec * 10.0f + 1e-3f);
        CHECK(std::fabs(slow_frame.yaw_delta_deg) <= 2.0f + 1e-3f);   // stops at the target, not past it
        // Default 35 % gives a smaller pull than 100 %.
        aa::Input def = base_input();
        def.dt = 0.05f;
        const aa::Result dpull = aa::evaluate(def, side, 1);
        CHECK(std::fabs(dpull.yaw_delta_deg) < std::fabs(pull.yaw_delta_deg));
    }

    // 8. Idle stick: no auto-turn (no magnetism). Strength Off disables everything.
    {
        aa::Input idle = base_input();
        idle.stick_active = false;
        const aa::Target side[1] = {target_at(2.0f, 1000.0f)};
        const aa::Result r = aa::evaluate(idle, side, 1);
        CHECK(r.yaw_delta_deg == 0.0f && r.pitch_delta_deg == 0.0f);
        aa::Input zero_mag = base_input();
        zero_mag.stick_mag = 0.0f;
        const aa::Result r2 = aa::evaluate(zero_mag, side, 1);
        CHECK(r2.yaw_delta_deg == 0.0f && r2.pitch_delta_deg == 0.0f);
        aa::Input off = base_input();
        off.strength = 0.0f;
        const aa::Result r3 = aa::evaluate(off, side, 1);
        CHECK(!r3.active && r3.slowdown == 0.0f && r3.look_scale == 1.0f && r3.yaw_delta_deg == 0.0f);
    }

    // 9. ADS: weaker than hip; strongest at the hip at close range. Sniper scope: light slowdown,
    //    no magnetism.
    {
        aa::Input hip = base_input(), ads = base_input(), scoped = base_input();
        ads.ads = 1.0f;
        scoped.ads = 1.0f;
        scoped.scoped = true;
        const aa::Target side[1] = {target_at(2.0f, 1000.0f)};
        const aa::Result rh = aa::evaluate(hip, side, 1);
        const aa::Result ra = aa::evaluate(ads, side, 1);
        CHECK(ra.active && rh.slowdown > ra.slowdown && ra.slowdown > 0.0f);
        CHECK(std::fabs(ra.yaw_delta_deg) < std::fabs(rh.yaw_delta_deg));
        // Close range: full strength inside 15 m; outside it fades with distance.
        const aa::Target close_t[1] = {target_at(0.0f, 1000.0f)};
        const aa::Target far_t[1] = {target_at(0.0f, 3000.0f)};
        CHECK(aa::evaluate(hip, close_t, 1).slowdown > aa::evaluate(hip, far_t, 1).slowdown);
        // Sniper scope: no pull at all, slowdown is about half the hip slowdown.
        const aa::Result rs = aa::evaluate(scoped, side, 1);
        CHECK(rs.active && rs.slowdown > 0.0f && rs.slowdown <= aa::kMaxSlowdown * aa::kScopedSlowdownScale + 1e-4f);
        CHECK(rs.yaw_delta_deg == 0.0f && rs.pitch_delta_deg == 0.0f);
        aa::Input snip_hip = base_input();
        snip_hip.ads = 0.0f;
        const aa::Result rif = aa::evaluate(snip_hip, centre, 1);
        aa::Input snip = base_input();
        snip.scoped = true;
        const aa::Result rsc = aa::evaluate(snip, centre, 1);
        CHECK(rsc.slowdown > 0.0f && near(rsc.slowdown, rif.slowdown * aa::kScopedSlowdownScale, 1e-3f));
        CHECK(rsc.yaw_delta_deg == 0.0f && rsc.pitch_delta_deg == 0.0f);
    }

    // 10. Candidate cap: only the first 8 candidates are checked; the closest angle wins.
    {
        aa::Target many[12];
        for (int i = 0; i < 8; ++i) many[i] = target_at(30.0f, 1000.0f);   // out of cone
        many[8] = target_at(0.0f, 1000.0f);                                  // valid but beyond the cap
        CHECK(!aa::evaluate(base_input(), many, 12).active);
        aa::Target two[2] = {target_at(3.0f, 1000.0f), target_at(1.0f, 1200.0f)};
        const aa::Result r = aa::evaluate(base_input(), two, 2);
        CHECK(r.active && r.target == 1 && near(r.angle_deg, 1.0f, 0.01f));
    }

    // 11. Settings: defaults, save/load round trip, clamping, old file compatibility, reset.
    {
        const Settings d;
        CHECK(near(d.pad.aim_assist, 35.0f) && near(d.pad.aim_assist, opt::defaults::kPadAimAssist));
        CHECK(d.pad.curve == PadCurve::Exponential && d.pad.smooth);

        Settings e;
        e.pad.aim_assist = 60.0f;
        e.pad.curve = PadCurve::Dynamic;
        e.pad.smooth = true;
        e.pad.look = 1.75f;
        CHECK(e.save());
        Settings b;
        b.load();
        CHECK(near(b.pad.aim_assist, 60.0f) && b.pad.curve == PadCurve::Dynamic && b.pad.smooth && near(b.pad.look, 1.75f));
        CHECK(b.save());
        Settings again;
        again.load();
        CHECK(near(again.pad.aim_assist, 60.0f) && again.pad.curve == PadCurve::Dynamic);

        // Clamp: out-of-range assist strength and an unknown curve string.
        put("pad_aim_assist = 999\npad_aim_curve = dynamic\n");
        Settings high;
        high.load();
        CHECK(near(high.pad.aim_assist, opt::kPadAimAssist.hi) && high.pad.curve == PadCurve::Dynamic);
        put("pad_aim_assist = -50\npad_aim_curve = nonsense\n");
        Settings low;
        low.load();
        CHECK(near(low.pad.aim_assist, opt::kPadAimAssist.lo) && low.pad.curve == PadCurve::Exponential);
        // Old settings file: only pad_curve = linear (Smooth stick off): Linear response kept.
        put("pad = true\npad_look = 1.20\npad_curve = linear\n");
        Settings old;
        old.load();
        CHECK(old.pad.curve == PadCurve::Linear && !old.pad.smooth && near(old.pad.aim_assist, 35.0f));
        // Slider snapping: 0..100 in 5 % steps, NaN goes to 0.
        CHECK(near(opt::snap(37.0f, opt::kPadAimAssist), 35.0f) && near(opt::snap(999.0f, opt::kPadAimAssist), 100.0f) &&
              near(opt::snap(-5.0f, opt::kPadAimAssist), 0.0f) && near(opt::snap(0.0f / 0.0f, opt::kPadAimAssist), 0.0f));
        // Controller page Default resets the new fields and leaves other pages alone.
        Settings r;
        r.pad.aim_assist = 90.0f;
        r.pad.curve = PadCurve::Dynamic;
        r.pad.smooth = true;
        r.pad.look = 2.5f;
        r.fov = 100.0f;
        opt::reset_section(r, opt::Section::Controller);
        CHECK(near(r.pad.aim_assist, d.pad.aim_assist) && r.pad.curve == d.pad.curve && r.pad.smooth == d.pad.smooth &&
              near(r.pad.look, d.pad.look) && near(r.fov, 100.0f));
    }

    Settings::set_file({});
    std::error_code ec;
    std::filesystem::remove(g_file, ec);
    std::printf("aimassist_selftest: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
