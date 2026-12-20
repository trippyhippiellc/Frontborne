// Frontborne first-person handling motion self-test (patches 0820-0859,
// Shared/Game/WeaponMotion.hpp). Build and run from a prepared source tree:
//   g++ -std=c++23 -O2 -IShared fork/weaponmotion_selftest.cpp -o weaponmotion_selftest && ./weaponmotion_selftest
#include "Game/WeaponMotion.hpp"

#include <cmath>
#include <cstdio>

using namespace lsf;
using wmot::Input;
using wmot::Pose;
using wmot::State;

static int g_checks = 0, g_failures = 0;

static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static bool finite_pose(const Pose& p) {
    return std::isfinite(p.offset.x) && std::isfinite(p.offset.y) && std::isfinite(p.offset.z) &&
           std::isfinite(p.pitch) && std::isfinite(p.yaw) && std::isfinite(p.roll);
}

static float len(const Pose& p) {
    return std::sqrt(p.offset.x * p.offset.x + p.offset.y * p.offset.y + p.offset.z * p.offset.z) +
           std::fabs(p.pitch) + std::fabs(p.yaw) + std::fabs(p.roll);
}

// Run the motion for `seconds` at 60 fps with a fixed input, then return the pose.
static Pose run(State& s, Input in, float seconds, int* max_ads = nullptr, float* min_ads = nullptr, float* max_len = nullptr) {
    const float dt = 1.0f / 60.0f;
    in.dt = dt;
    const int steps = int(seconds / dt + 0.5f);
    Pose last{};
    for (int i = 0; i < steps; ++i) {
        s.update(in);
        last = s.pose();
        if (max_ads && s.ads_vis > *max_ads) *max_ads = s.ads_vis;
        if (min_ads && s.ads_vis < *min_ads) *min_ads = s.ads_vis;
        if (max_len && len(last) > *max_len) *max_len = len(last);
    }
    return last;
}

static void test_zero_dt() {
    std::printf("zero dt / finite values\n");
    State s;
    Input in;
    in.dt = 0.0f;
    s.kick(0.38f, 0.22f, 1, 0.0f, false);
    in.reload_left = 1.2f, in.reload_total = 2.4f;
    in.draw_left = 0.2f, in.draw_total = 0.55f;
    in.bolt_left = 1.0f, in.bolt_total = 1.0f, in.bolt_gun = true;
    in.speed = 385.0f, in.forward_speed = 385.0f, in.on_ground = true;
    in.landing_speed = 500.0f;
    in.look_yaw = 12.0f, in.look_pitch = -3.0f;
    for (int i = 0; i < 10; ++i) s.update(in);   // dt 0 repeated: nothing may blow up or divide by zero
    const Pose p = s.pose();
    check(finite_pose(p), "pose is finite with zero dt");
    check(std::fabs(p.offset.x) <= 9.0f && std::fabs(p.offset.y) <= 26.0f && std::fabs(p.offset.z) <= 13.0f &&
              std::fabs(p.pitch) <= 46.0f && std::fabs(p.yaw) <= 32.0f && std::fabs(p.roll) <= 26.0f,
          "zero dt pose stays inside its clamps");
    Input bad;
    bad.dt = -1.0f;
    s.update(bad);
    check(finite_pose(s.pose()), "negative dt is ignored, pose stays finite");
    bad.dt = 1e9f;
    s.update(bad);
    check(finite_pose(s.pose()), "huge dt is clamped, pose stays finite");
    State fresh;
    fresh.update(Input{});
    check(finite_pose(fresh.pose()), "fresh state at rest is finite");
}

static void test_ads() {
    std::printf("ADS ease, side tilt and settle-back overshoot\n");
    State s;
    Input in;
    float peak = 0.0f;
    // Raise the sight for 0.8 s.
    const float dt = 1.0f / 60.0f;
    in.dt = dt;
    in.ads = 1.0f;
    float mid_tilt = 0.0f;
    for (int i = 0; i < 48; ++i) {
        s.update(in);
        if (s.ads_vis > peak) peak = s.ads_vis;
        if (i == 5 || i == 6) mid_tilt = std::max(mid_tilt, std::fabs(s.pose().roll));
    }
    check(std::fabs(s.ads_vis - 1.0f) < 0.01f, "ADS pose reaches the ADS target");
    check(peak > 1.0f && peak < 1.10f, "ADS raise has a small overshoot only");
    check(mid_tilt > 0.3f && mid_tilt < 4.0f, "slight side tilt while the sight comes up");
    check(std::fabs(s.pose().roll) < 0.05f, "no side tilt left at full ADS");
    // Release: the pose settles back with a small overshoot past the hip.
    in.ads = 0.0f;
    float low = 0.0f;
    for (int i = 0; i < 120; ++i) {
        s.update(in);
        if (s.ads_vis < low) low = s.ads_vis;
    }
    check(std::fabs(s.ads_vis) < 0.002f, "ADS release settles back at the hip target");
    check(low < -0.005f && low > -0.12f, "ADS release has a small settle-back overshoot");
    // Aiming keeps sway tiny: full ADS with a fast turn moves the pose far less than at the hip.
    State hip, aim;
    Input turn;
    turn.dt = dt;
    turn.look_yaw = 9.0f;   // 540 deg/s
    float hip_max = 0.0f, aim_max = 0.0f;
    for (int i = 0; i < 30; ++i) {
        hip.update(turn);
        hip_max = std::max(hip_max, std::fabs(hip.pose().offset.x));
    }
    turn.ads = 1.0f;
    run(aim, turn, 0.8f);
    for (int i = 0; i < 30; ++i) {
        aim.update(turn);
        aim_max = std::max(aim_max, std::fabs(aim.pose().offset.x));
    }
    check(hip_max > 0.1f, "view-lag moves the gun at the hip");
    check(aim_max < hip_max * 0.25f, "view-lag is almost gone in the sight");
}

static void test_reload() {
    std::printf("reload pose follows the timer and returns to rest\n");
    State s;
    Input in;
    in.dt = 1.0f / 60.0f;
    in.reload_left = 2.4f, in.reload_total = 2.4f;
    in.pump_gun = false;
    float max_tilt = 0.0f, mag_dip = 0.0f, action = 0.0f;
    Pose hold{};
    for (int i = 0; i < 144; ++i) {
        s.update(in);
        const Pose p = s.pose();
        max_tilt = std::max(max_tilt, -p.offset.y);
        const float u = 1.0f - in.reload_left / 2.4f;
        if (u > 0.17f && u < 0.29f) mag_dip = std::min(mag_dip, p.offset.y);
        if (u > 0.33f && u < 0.40f) hold = p;
        if (u > 0.63f && u < 0.84f) action = std::max(action, -p.offset.z);
        in.reload_left = std::max(0.0f, in.reload_left - 1.0f / 60.0f);
    }
    (void)0;
    check(max_tilt > 2.0f, "reload tilts the weapon down");
    check(hold.pitch > 2.0f && hold.yaw < -1.0f && hold.roll > 2.0f, "reload hold pitches up, yaws left and rolls right");
    check(mag_dip < -2.0f, "reload magazine dip shows");
    check(action > 0.5f, "reload action (slide) cycles near the end");
    const Pose rest = s.pose();
    check(std::fabs(rest.offset.y) < 0.9f && std::fabs(rest.pitch) < 3.0f, "reload pose returns near rest when the timer ends");
    // After the timer is over, only the idle sway remains.
    in.reload_left = 0.0f;
    const Pose after = run(s, in, 0.6f);
    check(std::fabs(after.offset.y) < 0.6f && std::fabs(after.pitch) < 1.0f && std::fabs(after.roll) < 1.0f, "after reload the gun is back at ready");
    // Bolt guns and pump shotguns get their own action.
    State b;
    Input bi;
    bi.dt = 1.0f / 60.0f;
    bi.reload_left = 2.0f, bi.reload_total = 2.0f, bi.bolt_gun = true;
    float bolt_roll = 0.0f;
    for (int i = 0; i < 120; ++i) {
        b.update(bi);
        const float u = 1.0f - bi.reload_left / 2.0f;
        if (u > 0.63f && u < 0.84f) bolt_roll = std::min(bolt_roll, b.pose().roll);
        bi.reload_left = std::max(0.0f, bi.reload_left - 1.0f / 60.0f);
    }
    check(bolt_roll < -2.0f, "bolt gun reload cycles the bolt (rolls left)");
}

static void test_equip_and_bolt() {
    std::printf("equip raise and post-shot bolt cycle\n");
    State s;
    Input in;
    in.dt = 1.0f / 60.0f;
    in.draw_left = 0.55f, in.draw_total = 0.55f;
    s.update(in);
    check(s.pose().offset.y < -5.0f && s.pose().pitch < -15.0f, "equip starts with the gun low");
    Pose p{};
    for (int i = 0; i < 40; ++i) {
        in.draw_left = std::max(0.0f, in.draw_left - 1.0f / 60.0f);
        s.update(in);
        p = s.pose();
    }
    check(std::fabs(p.offset.y) < 0.6f && std::fabs(p.pitch) < 1.2f, "equip ends at ready");
    State b;
    Input bi;
    bi.dt = 1.0f / 60.0f;
    bi.bolt_gun = true, bi.bolt_left = 1.0f, bi.bolt_total = 1.0f;
    float roll = 0.0f;
    for (int i = 0; i < 61; ++i) {
        bi.bolt_left = std::max(0.0f, bi.bolt_left - 1.0f / 60.0f);
        b.update(bi);
        roll = std::min(roll, b.pose().roll);
    }
    check(roll < -3.0f, "bolt-action shot cycles the bolt during the cycle time");
    bi.bolt_left = 0.0f;
    const Pose done = run(b, bi, 0.5f);
    check(std::fabs(done.roll) < 1.0f, "bolt cycle returns to rest");
}

static void test_kick() {
    std::printf("per-shot kick scales with recoil and decays\n");
    auto fire_and_peak = [](float recoil_up, bool heavy) {
        State s;
        Input in;
        in.dt = 1.0f / 60.0f;
        in.heavy = heavy;
        s.kick(recoil_up, 0.22f, 1, 0.0f, heavy);
        float peak_pitch = 0.0f, peak_back = 0.0f;
        for (int i = 0; i < 8; ++i) {
            s.update(in);
            peak_pitch = std::max(peak_pitch, s.pose().pitch);
            peak_back = std::max(peak_back, -s.pose().offset.z);
        }
        for (int i = 0; i < 120; ++i) s.update(in);
        const Pose rest = s.pose();
        return std::pair<float, float>{peak_pitch, std::fabs(rest.pitch) + std::fabs(rest.offset.z)};
    };
    const auto a = fire_and_peak(0.38f, false);
    const auto b = fire_and_peak(0.76f, false);
    check(a.first > 0.6f, "shot kicks the gun up");
    check(b.first > a.first * 1.6f, "kick scales with the recoil stat");
    check(a.second < 0.4f, "kick recovers to rest");
    const auto h = fire_and_peak(0.38f, true);
    check(h.first > 0.4f && h.first < a.first, "heavy barrel kicks softer and settles slower");
    Input in;
    in.dt = 1.0f / 60.0f;
    State hip, ads;
    hip.kick(0.38f, 0.22f, 1, 0.0f, false);
    ads.kick(0.38f, 0.22f, 1, 1.0f, false);
    float ph = 0.0f, pa = 0.0f;
    for (int i = 0; i < 8; ++i) {
        hip.update(in);
        Input ina = in;
        ina.ads = 1.0f;
        ads.update(ina);
        ph = std::max(ph, hip.pose().pitch);
        pa = std::max(pa, ads.pose().pitch - 0.0f);
    }
    check(ph > 0.6f, "hip fire kick visible");
    check(pa > 0.1f && pa < ph, "ADS kick is reduced but still readable");
}

static void test_movement() {
    std::printf("walk bob, sprint pose, strafe tilt, landing dip\n");
    State s;
    Input in;
    in.dt = 1.0f / 60.0f;
    in.speed = 200.0f, in.forward_speed = 200.0f, in.on_ground = true;
    float max_bob_y = 0.0f, max_bob_x = 0.0f;
    for (int i = 0; i < 60; ++i) {
        s.update(in);
        max_bob_y = std::max(max_bob_y, -s.pose().offset.y);
        max_bob_x = std::max(max_bob_x, std::fabs(s.pose().offset.x));
    }
    check(max_bob_x > 0.1f && max_bob_y > 0.1f, "walking bobs the gun");
    check(max_bob_x < 1.5f && max_bob_y < 2.0f, "walk bob is subtle");
    in.speed = 0.0f, in.forward_speed = 0.0f;
    const Pose stopped = run(s, in, 0.08f);
    check(std::fabs(stopped.offset.x) < 0.6f, "bob stops when you stand still");
    // Sprint: fast forward run, gun angled down and in.
    State sp;
    Input si;
    si.dt = 1.0f / 60.0f;
    si.speed = 385.0f, si.forward_speed = 385.0f, si.on_ground = true;
    const Pose spose = run(sp, si, 1.0f);
    check(spose.pitch < -8.0f && spose.offset.y < -3.0f && spose.yaw > 5.0f, "sprint angles the gun down and in");
    si.speed = 0.0f, si.forward_speed = 0.0f, si.walking = false;
    const Pose srest = run(sp, si, 1.0f);
    check(std::fabs(srest.pitch) < 1.0f && srest.offset.y > -1.0f, "sprint pose returns to ready on stop");
    // Strafe right tilts the gun.
    State st;
    Input ti;
    ti.dt = 1.0f / 60.0f;
    ti.speed = 250.0f, ti.strafe_speed = -250.0f, ti.on_ground = true;
    const Pose left_pose = run(st, ti, 0.6f);
    State st2;
    ti.strafe_speed = 250.0f;
    const Pose right_pose = run(st2, ti, 0.6f);
    check(right_pose.roll < -0.5f && left_pose.roll > 0.5f, "strafe tilts the gun the right way");
    // Landing dip.
    State ld;
    Input li;
    li.dt = 1.0f / 60.0f;
    li.landing_speed = 700.0f;
    float dip = 0.0f;
    for (int i = 0; i < 6; ++i) {
        ld.update(li);
        li.landing_speed = 0.0f;
        dip = std::min(dip, ld.pose().offset.y);
    }
    check(dip < -0.4f && dip > -8.0f, "landing dips the gun");
    const Pose settled = run(ld, li, 1.0f);
    check(std::fabs(settled.offset.y) < 0.5f, "landing dip settles back");
}

static void test_scope() {
    std::printf("scope drop in and out\n");
    State s;
    Input in;
    in.dt = 1.0f / 60.0f;
    in.scoped = true;
    const Pose down = run(s, in, 0.6f);
    check(s.scope > 0.95f, "scope blend reaches the scoped pose");
    check(down.offset.y < -10.0f && down.pitch < -15.0f, "scope drops the gun down");
    in.scoped = false;
    s.update(in);
    check(s.scope > 0.5f, "scope ease starts coming back up, not snapping");
    const Pose back = run(s, in, 0.8f);
    check(s.scope < 0.01f && std::fabs(back.offset.y) < 0.6f && std::fabs(back.pitch) < 1.0f, "scope exit raises the gun back to ready");
}

static void test_sway_idle() {
    std::printf("idle breathing and view-lag settle\n");
    State s;
    Input in;
    in.dt = 1.0f / 60.0f;
    float max_y = 0.0f, max_x = 0.0f;
    for (int i = 0; i < 600; ++i) {
        s.update(in);
        max_y = std::max(max_y, std::fabs(s.pose().offset.y));
        max_x = std::max(max_x, std::fabs(s.pose().offset.x));
    }
    check(max_y > 0.05f && max_y < 0.6f, "idle breathing drifts the gun a few millimetres");
    check(max_x < 0.5f, "idle side drift stays small");
    // View-lag: a sharp turn moves the gun, then it settles back.
    State lag;
    Input turn;
    turn.dt = 1.0f / 60.0f;
    turn.look_yaw = 12.0f;
    Pose p{};
    for (int i = 0; i < 6; ++i) {
        lag.update(turn);
        p = lag.pose();
    }
    check(p.offset.x < -0.2f, "view-lag trails the mouse turn");
    Input still;
    still.dt = 1.0f / 60.0f;
    const Pose settled = run(lag, still, 0.8f);
    check(std::fabs(settled.offset.x) < 0.3f && std::fabs(settled.yaw) < 0.6f, "view-lag settles back");
}

int main() {
    std::printf("Frontborne weapon motion self-test (Game/WeaponMotion.hpp)\n");
    test_zero_dt();
    test_ads();
    test_reload();
    test_equip_and_bolt();
    test_kick();
    test_movement();
    test_scope();
    test_sway_idle();
    std::printf("Result: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
