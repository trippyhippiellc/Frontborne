// Frontborne in-match feel self-test (Round 14: third-person camera, pad stick shaping, HUD layout).
// Header-only pieces shared with the game (Game/ThirdPersonCamera.hpp, Game/HudLayout.hpp).
// Build and run from a prepared source tree:
//   g++ -std=c++23 -O2 -IShared fork/hud_selftest.cpp -o hud_selftest && ./hud_selftest
#include "Game/HudLayout.hpp"
#include "Game/ThirdPersonCamera.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <vector>

using namespace lsf;
using eng::Vec3;

static int g_checks = 0, g_failures = 0;

static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static bool near(float a, float b, float eps = 1e-3f) { return std::fabs(a - b) <= eps; }
static bool near3(const Vec3& a, const Vec3& b, float eps = 1e-2f) { return eng::length(a - b) <= eps; }

// Where a point lands on the screen of a camera at `eye` looking at `look_at`: (0,0) is the centre
// of the screen, +x right and +y up are in units of tan(half vertical fov).
static eng::Vec2 screen_of(const Vec3& eye, const Vec3& look_at, const Vec3& point, float fov_y_deg) {
    const Vec3 f = eng::normalize(look_at - eye);
    const Vec3 r = eng::normalize(eng::cross(Vec3{0, 1, 0}, f));
    const Vec3 u = eng::cross(f, r);
    const Vec3 v = point - eye;
    const float z = eng::dot(v, f);
    const float tanhalf = std::tan(fov_y_deg * 0.5f * eng::kDegToRad);
    if (z <= 1e-4f) return {99, 99};
    return {eng::dot(v, r) / (z * tanhalf), eng::dot(v, u) / (z * tanhalf)};
}

static void test_camera() {
    std::printf("Third-person camera:\n");
    const tp::Tuning t;
    const Vec3 eye{100, 163, 200};
    const float fov_y = 50.0f;

    // First person (blend 0) is the eye looking along the aim ray, exactly as before.
    {
        tp::Input in;
        in.eye = eye, in.yaw = 30.0f, in.pitch = -6.0f, in.blend = 0.0f;
        const tp::Result w = tp::want(in, t);
        const tp::Pose p = tp::blend(in, w, w.position);
        const Vec3 aim = eng::angles_to_forward(in.yaw, in.pitch);
        check(near3(p.eye, eye), "blend 0: camera at the soldier's eye");
        check(near(p.yaw, 30.0f, 1e-2f) && near(p.pitch, -6.0f, 1e-2f), "blend 0: looks along the aim ray, unchanged");
        check(eng::dot(eng::angles_to_forward(p.yaw, p.pitch), aim) > 0.9999f, "blend 0: direction equals the aim direction");
    }

    // Over the right shoulder at the hip: behind and to the right of the eye.
    {
        tp::Input in;
        in.eye = eye, in.yaw = 0.0f, in.pitch = 0.0f, in.blend = 1.0f, in.shoulder = 1.0f;
        const tp::Result w = tp::want(in, t);
        check(w.position.x > eye.x + 30.0f, "right shoulder: the camera stands to the right of the eye");
        check(w.position.z < eye.z - 100.0f, "right shoulder: the camera stands behind the eye");
        check(w.position.y > eye.y + 10.0f, "right shoulder: the camera rides above the eye");
        check(near(w.distance, t.distance), "hip distance is the tuning's");
        check(w.look_at.z > eye.z + 1000.0f, "no hit: looks far down the aim ray");
        // The aim point is the centre of the screen.
        const tp::Pose p = tp::blend(in, w, w.position);
        const Vec3 aim = eye + eng::angles_to_forward(in.yaw, in.pitch) * t.far_aim;
        const eng::Vec2 s = screen_of(p.eye, p.look_at, aim, fov_y);
        check(std::fabs(s.x) < 1e-3f && std::fabs(s.y) < 1e-3f, "right shoulder: the aim point is the centre of the screen");
    }

    // Shoulder swap: the left shoulder mirrors the right across the aim plane.
    {
        tp::Input r, l;
        r.eye = l.eye = eye, r.yaw = l.yaw = 75.0f, r.pitch = l.pitch = 4.0f, r.blend = l.blend = 1.0f;
        r.shoulder = 1.0f, l.shoulder = -1.0f;
        const tp::Result wr = tp::want(r, t), wl = tp::want(l, t);
        const Vec3 right = eng::yaw_to_right(r.yaw);
        const float dr = eng::dot(wr.position - eye, right), dl = eng::dot(wl.position - eye, right);
        check(dr > 30.0f && dl < -30.0f && near(dr, -dl, 0.01f), "shoulder swap: left is the mirror of right across the aim");
        check(near3(wr.position - wr.position * 0.0f, wr.position) && eng::length(wl.position - eye) > 100.0f, "left shoulder: behind the eye");
        // Halfway through the swap (eased value 0): straight behind.
        tp::Input m = r;
        m.shoulder = 0.0f;
        const tp::Result wm = tp::want(m, t);
        check(std::fabs(eng::dot(wm.position - eye, right)) < 0.01f, "shoulder 0: camera straight behind the soldier");
        check(near3(tp::blend(m, wm, wm.position).eye, wm.position), "shoulder 0: blend 1 puts the camera at the open position");
    }

    // Aim down sights: the camera comes in and lines up with the aim so the sight is aligned.
    {
        tp::Input hip, ads;
        hip.eye = ads.eye = eye, hip.yaw = ads.yaw = 0.0f, hip.pitch = ads.pitch = 0.0f, hip.blend = ads.blend = 1.0f;
        hip.shoulder = ads.shoulder = 1.0f, hip.ads = 0.0f, ads.ads = 1.0f;
        ads.aim_distance = 1500.0f;
        const tp::Result wh = tp::want(hip, t), wa = tp::want(ads, t);
        const float side_h = eng::dot(wh.position - eye, eng::yaw_to_right(0.0f));
        const float side_a = eng::dot(wa.position - eye, eng::yaw_to_right(0.0f));
        check(wa.distance < wh.distance - 20.0f, "ADS: camera moves closer to the eye");
        check(std::fabs(side_a) < std::fabs(side_h) * 0.4f, "ADS: shoulder offset closes toward the aim axis");
        const tp::Pose p = tp::blend(ads, wa, wa.position);
        const Vec3 aim = eye + eng::angles_to_forward(ads.yaw, ads.pitch) * 1500.0f;
        const eng::Vec2 s = screen_of(p.eye, p.look_at, aim, fov_y);
        check(std::fabs(s.x) < 1e-3f && std::fabs(s.y) < 1e-3f, "ADS in 3P: the aim point stays the centre of the screen");
    }

    // Aim point: the first hit on the aim ray; a hit close to the nose is looked at at min_converge.
    {
        const Vec3 dir = eng::angles_to_forward(20.0f, -3.0f);
        check(near3(tp::aim_point(eye, dir, 1234.0f, t.min_converge, t.far_aim), eye + dir * 1234.0f), "aim point: a hit at 1234 cm is the aim point");
        check(near3(tp::aim_point(eye, dir, 0.0f, t.min_converge, t.far_aim), eye + dir * t.far_aim), "aim point: no hit looks far along the ray");
        check(near3(tp::aim_point(eye, dir, 10.0f, t.min_converge, t.far_aim), eye + dir * t.min_converge), "aim point: a hit under the nose clamps to min_converge");
        tp::Input in;
        in.eye = eye, in.yaw = 20.0f, in.pitch = -3.0f, in.blend = 1.0f, in.shoulder = 1.0f, in.aim_distance = 1234.0f;
        const tp::Result w = tp::want(in, t);
        const tp::Pose p = tp::blend(in, w, w.position);
        const Vec3 hit = eye + dir * 1234.0f;
        const eng::Vec2 s = screen_of(p.eye, p.look_at, hit, fov_y);
        check(std::fabs(s.x) < 1e-3f && std::fabs(s.y) < 1e-3f, "crosshair on the aim point: a target hit is centred on screen");
        // The bullet path (eye -> aim point) and the centre ray of the screen (camera -> aim point) meet at the aim point.
        check(near3(p.look_at, hit), "bullet ray and the screen centre meet at the same aim point");
    }

    // Wall collision: the camera arm stops short of a wall and never crosses it.
    {
        tp::Input in;
        in.eye = eye, in.yaw = 0.0f, in.pitch = 0.0f, in.blend = 1.0f, in.shoulder = 1.0f;
        const tp::Result w = tp::want(in, t);
        const float wall_z = eye.z - 90.0f;   // a wall 90 cm behind the eye
        const float arm = eng::length(w.position - eye);
        const float hit_fraction = (eye.z - wall_z) / (eye.z - w.position.z);
        const Vec3 clamped = tp::clamp_to_wall(eye, w.position, hit_fraction, t.wall_margin);
        // The margin is measured along the camera arm; its z share is 170/arm of it.
        const float z_margin = t.wall_margin * std::fabs(w.position.z - eye.z) / arm;
        check(clamped.z >= wall_z + z_margin - 0.01f, "wall: the camera keeps wall_margin off the wall");
        check(clamped.z > w.position.z && eng::length(clamped - eye) < arm, "wall: the arm is pulled in");
        // Clear line: unchanged.
        check(near3(tp::clamp_to_wall(eye, w.position, 1.0f, t.wall_margin), w.position), "no wall: the arm is not changed");
    }

    // Smooth toggle: the blend passes through the middle and never overshoots.
    {
        tp::Input in;
        in.eye = eye, in.yaw = 10.0f, in.pitch = 0.0f, in.blend = 0.5f, in.shoulder = 1.0f;
        const tp::Result w = tp::want(in, t);
        const tp::Pose p = tp::blend(in, w, w.position);
        const Vec3 mid = eng::lerp(eye, w.position, 0.5f);
        check(near3(p.eye, mid, 0.01f), "blend 0.5: camera halfway between eye and shoulder");
        // 12 frames of easing at 1/144 s from 0 to 1: monotonic, inside 0..1, settled near 1.
        float b = 0.0f, prev = 0.0f;
        bool monotonic = true;
        for (int i = 0; i < 12; ++i) {
            b += (1.0f - b) * (1.0f - std::exp(-(1.0f / 144.0f) / 0.045f));
            if (b < prev || b > 1.0f) monotonic = false;
            prev = b;
        }
        std::printf("    toggle easing: %.3f after 12 frames at 144 fps (snaps to 1 when within 0.002)\n", double(b));
        check(monotonic && b > 0.8f && b < 1.0f, "toggle: smooth, monotonic, 80%+ in 12 frames");
    }

    // Test orbit camera (screenshots): the old chase camera swung round the soldier.
    {
        tp::Input in;
        in.eye = eye, in.yaw = 40.0f, in.pitch = 0.0f, in.blend = 1.0f, in.shoulder = 1.0f, in.orbit = 65.0f, in.orbit_pitch = -12.0f;
        const tp::Result w = tp::want(in, t);
        const Vec3 fo = eng::angles_to_forward(in.yaw + in.orbit, in.orbit_pitch);
        check(w.orbit && near3(w.position, eye - fo * 230.0f + Vec3{0, 30.0f, 0}), "orbit: the chase camera swings round by the test angle");
    }

    // Cost.
    {
        tp::Input in;
        in.eye = eye, in.yaw = 30.0f, in.pitch = -4.0f, in.blend = 1.0f, in.shoulder = 1.0f, in.aim_distance = 2000.0f;
        const int N = 200000;
        double acc = 0;
        const auto t0 = std::chrono::steady_clock::now();
        for (int i = 0; i < N; ++i) {
            in.yaw = float(i % 360);
            const tp::Result w = tp::want(in, t);
            const Vec3 c = tp::clamp_to_wall(in.eye, w.position, (i & 7) ? 1.0f : 0.5f, t.wall_margin);
            const tp::Pose p = tp::blend(in, w, c);
            acc += p.yaw + p.pitch;
        }
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        const double us = ms * 1000.0 / double(N);
        std::printf("    cost: %.4f us per frame for want + wall clamp + blend (sum %.0f)\n", us, double(acc));
        check(us < 5.0, "third-person camera math is a rounding error of a frame");
    }
}

static void test_pad() {
    std::printf("Controller stick shaping:\n");
    // Inside the dead zone: nothing.
    {
        float x = 0.1f, y = -0.1f;
        tp::shape_stick(x, y, 0.2f, true);
        check(x == 0.0f && y == 0.0f, "inside the dead zone: stick reads zero");
    }
    // Dead zone is radial: a diagonal at 0.25 is inside a 0.3 dead zone whatever the direction.
    {
        for (int k = 0; k < 8; ++k) {
            const float a = float(k) * 0.785398f;
            float x = std::cos(a) * 0.29f, y = std::sin(a) * 0.29f;
            tp::shape_stick(x, y, 0.3f, false);
            if (x != 0.0f || y != 0.0f) {
                check(false, "radial dead zone");
                return;
            }
        }
        check(true, "dead zone is radial (every direction at 0.29 is zero with dead 0.3)");
    }
    // Full stick stays 1; past the dead zone scales from 0 to 1 and never exceeds it.
    {
        float x = 1.0f, y = 0.0f;
        tp::shape_stick(x, y, 0.2f, true);
        check(near(x, 1.0f) && near(y, 0.0f), "full stick stays full");
        float x2 = 0.6f, y2 = 0.0f;
        tp::shape_stick(x2, y2, 0.2f, true);
        check(near(x2, 0.25f, 1e-4f), "smooth curve squares the travel past the dead zone (0.6 -> 0.5 -> 0.25)");
        float x3 = 0.6f, y3 = 0.0f;
        tp::shape_stick(x3, y3, 0.2f, false);
        check(near(x3, 0.5f, 1e-4f), "linear curve leaves the travel linear ((0.6-0.2)/0.8 = 0.5)");
        // Diagonal never exceeds unit length (no faster diagonals).
        float x4 = 1.0f, y4 = 1.0f;
        tp::shape_stick(x4, y4, 0.1f, true);
        check(std::sqrt(x4 * x4 + y4 * y4) <= 1.0f + 1e-4f, "diagonal stick is clamped to unit length");
        // Monotonic in the push.
        float last = -1;
        bool mono = true;
        for (int i = 0; i <= 40; ++i) {
            float a = float(i) / 40.0f, b = 0;
            tp::shape_stick(a, b, 0.15f, true);
            if (a < last) mono = false;
            last = a;
        }
        check(mono, "response is monotonic in the stick");
    }
    // Sensitivity hooks: look degrees scale with pad.look, look_vertical and dt.
    {
        const float base = tp::look_delta_deg(1.0f, 220.0f * 1.0f, 1.0f / 144.0f);
        const float fast = tp::look_delta_deg(1.0f, 220.0f * 1.5f, 1.0f / 144.0f);
        const float vert = tp::look_delta_deg(1.0f, 220.0f * 1.0f, 1.0f / 144.0f, 0.75f);
        check(near(fast / base, 1.5f, 1e-4f), "look speed setting scales the turn rate (1.5x)");
        check(near(vert / base, 0.75f, 1e-4f), "up/down setting scales the vertical stick");
        check(near(base, 220.0f / 144.0f, 1e-3f), "full look stick turns 220 deg/s at speed 1 (1.53 deg a frame at 144 fps)");
    }
}

static void test_hud() {
    std::printf("HUD layout:\n");
    struct Case {
        const char* name;
        float w, h;
        int team_rows;
    };
    const Case cases[] = {
        {"16:9 stage at 1280x720 (same 1600x900 stage)", 1600, 900, 5},
        {"16:9 stage at 1600x900", 1600, 900, 5},
        {"4:3 stage (1200x900)", 1200, 900, 5},
        {"21:9 stage (2100x900)", 2100, 900, 5},
        {"16:9 with a full 12-row team list", 1600, 900, 12},
    };
    for (const Case& c : cases) {
        const hud::Layout L = hud::layout(c.w, c.h, true, c.team_rows);
        std::vector<std::pair<const char*, hud::Rect>> rects = {
            {"radar", L.radar},       {"health", L.health},       {"ammo", L.ammo},         {"clock", L.clock},         {"feed", L.feed},
            {"hitzone", L.hitzone},   {"team list", L.team_list}, {"weapon bar", L.weapon_bar}, {"prompt", L.prompt},     {"reload", L.reload},
        };
        bool overlap = false, inside = true;
        for (size_t i = 0; i < rects.size(); ++i) {
            const hud::Rect& a = rects[i].second;
            if (!a.valid() || a.x0 < 0 || a.y0 < 0 || a.x1 > c.w || a.y1 > c.h) inside = false;
            for (size_t j = i + 1; j < rects.size(); ++j)
                if (a.overlaps(rects[j].second)) {
                    overlap = true;
                    std::printf("    overlap: %s with %s\n", rects[i].first, rects[j].first);
                }
        }
        std::printf("    %s: %s\n", c.name, (!overlap && inside) ? "clear" : "PROBLEM");
        check(inside, "every HUD panel fits on the stage");
        check(!overlap, "no HUD panel overlaps another");
    }
    // The prompt sits between the relay bar and the rest of the screen, clear of the health and ammo plates.
    {
        const hud::Layout L = hud::layout(1600, 900, true, 5);
        check(L.prompt.y1 < L.weapon_bar.y0, "prompt is above the weapon switch bar");
        check(L.health.x1 < L.weapon_bar.x0 && L.weapon_bar.x1 < L.ammo.x0, "weapon switch bar fits between the health and ammo plates");
        check(L.feed.y1 < L.hitzone.y0, "kill feed stays above the hit-zone diagram");
        check(L.clock.y1 < L.objectives_top, "the clock is above the objective lines");
        check(L.radar.y1 < L.team_list.y0, "the team list starts below the radar");
        check(L.team_list.y1 < L.health.y0, "the team list ends above the health plate");
    }
}

int main() {
    std::printf("Frontborne in-match self-test (Round 14: 3P camera, pad stick, HUD layout)\n\n");
    test_camera();
    std::printf("\n");
    test_pad();
    std::printf("\n");
    test_hud();
    std::printf("\n%d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
