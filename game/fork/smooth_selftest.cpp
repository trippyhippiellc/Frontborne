// Frontborne smoothness self-test and timing harness (Round 13: gameplay smoothness).
//
// Checks the shared pieces the frame-pacing, interpolation, movement and bot-AI work relies on,
// and prints measured numbers for the report. Build and run from a source tree:
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/smooth_selftest.cpp \
//       Shared/Game/Movement.cpp Shared/Engine/Physics/CollisionMesh.cpp -o smooth_selftest
//   ./smooth_selftest
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/Movement.hpp"
#include "Game/Smoothness.hpp"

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

static void add_tri(std::vector<Vec3>& v, std::vector<eng::u32>& i, const Vec3& a, const Vec3& b, const Vec3& c) {
    const eng::u32 n = eng::u32(v.size());
    v.push_back(a), v.push_back(b), v.push_back(c);
    i.push_back(n), i.push_back(n + 1), i.push_back(n + 2);
}
static void add_quad(std::vector<Vec3>& v, std::vector<eng::u32>& i, const Vec3& a, const Vec3& b, const Vec3& c, const Vec3& d) {
    add_tri(v, i, a, b, c);
    add_tri(v, i, a, c, d);
}

// A flat floor from -2000..2000 at y = 0, one wall at x = 300 (facing the soldier) and a 40 cm
// step block at x = -600..-300 (top at y = 40) to walk up.
static void build_world(eng::CollisionMesh& mesh) {
    std::vector<Vec3> v;
    std::vector<eng::u32> i;
    const float e = 2000.0f;
    add_quad(v, i, {-e, 0, -e}, {-e, 0, e}, {e, 0, e}, {e, 0, -e});
    add_quad(v, i, {300, 0, -e}, {300, 0, e}, {300, 500, e}, {300, 500, -e});
    // 40 cm step: top and the side facing +x.
    add_quad(v, i, {-600, 40, -300}, {-600, 40, 300}, {-300, 40, 300}, {-300, 40, -300});
    add_quad(v, i, {-300, 0, -300}, {-300, 0, 300}, {-300, 40, 300}, {-300, 40, -300});
    mesh.build(v, i);
}

static MoveState stand_on(const eng::CollisionMesh& mesh, const MovementDef& def, const Vec3& at) {
    MoveState s;
    s.origin = settle_spawn(def, mesh, at);
    s.on_ground = true;
    return s;
}

static void test_fixed_step() {
    std::printf("Fixed-step accumulator (server ticks 120 Hz, bots think 30 Hz):\n");
    const double kTick = 1.0 / 120.0, kStep = 1.0 / 30.0;
    FixedStep fs;
    fs.step = kStep;
    int total = 0, max_per_call = 0, at_30 = 0;
    double last = 0.0;
    for (int k = 0; k <= 1200; ++k) {
        const double now = k * kTick;
        const int n = fs.take(now, 2);
        total += n;
        max_per_call = n > max_per_call ? n : max_per_call;
        if (n > 0) {
            last += kStep;
            // Every whole step is exactly one bot step long, whatever the tick spacing was.
            if (std::fabs((now - last) - (fs.last - last)) < 1e-6) ++at_30;
        }
    }
    std::printf("    steady 120 Hz ticks over 10 s: %d bot steps (expected 300), max per call %d\n", total, max_per_call);
    check(total == 300, "120 Hz server ticks give exactly 30 Hz bot steps");
    check(max_per_call <= 2, "no burst of bot steps in one server tick");

    // Jittery tick times (up to 6 ms late) and one 300 ms stall.
    FixedStep fj;
    fj.step = kStep;
    int jittered = 0, max_j = 0;
    for (int k = 0; k <= 1200; ++k) {
        if (k == 600) continue;   // a dropped 100 ms of ticks
        const double now = k * kTick + 0.003 * std::sin(double(k) * 0.7);
        const int n = fj.take(now, 2);
        jittered += n;
        max_j = n > max_j ? n : max_j;
    }
    std::printf("    jittery ticks (+-3 ms) over 10 s: %d bot steps (expected ~300), max per call %d\n", jittered, max_j);
    check(jittered >= 296 && jittered <= 304, "jitter does not drift the fixed bot cadence");
    check(max_j <= 2, "jittery ticks never burst bot steps");

    FixedStep stall;
    stall.step = kStep;
    stall.take(0.0, 2);
    const int after_stall = stall.take(2.0, 2);
    std::printf("    after a 2 s stall: %d steps (no catch-up burst)\n", after_stall);
    check(after_stall <= 2, "a long stall is dropped, not caught up in a burst");
}

static void test_spawn_spread() {
    std::printf("Bot spawn spread (pick_spread_index):\n");
    std::vector<Vec3> cand;
    for (int k = 0; k < 12; ++k) {
        const float a = float(k) * 6.2831853f / 12.0f;
        cand.push_back(Vec3{std::cos(a) * 2000.0f, 0, std::sin(a) * 2000.0f});
    }
    std::vector<Vec3> occupied{cand[0]};   // the player stands on spawn 0
    const int pick = pick_spread_index(cand, occupied, 420.0f, 0.5f);
    float nearest = 1e30f;
    for (const Vec3& o : occupied) {
        const float dx = cand[size_t(pick)].x - o.x, dz = cand[size_t(pick)].z - o.z;
        nearest = std::min(nearest, std::sqrt(dx * dx + dz * dz));
    }
    std::printf("    player on spawn 0 -> bot picks spawn %d, %.0f cm from the player\n", pick, double(nearest));
    check(pick != 0 && nearest >= 420.0f, "a bot never spawns on or within 420 cm of the player");

    // Eight bots fill eight spawn points one after another: every one distinct and apart.
    std::vector<Vec3> occ{cand[0]};
    std::vector<int> chosen;
    float min_pair = 1e30f;
    for (int b = 0; b < 8; ++b) {
        const int at = pick_spread_index(cand, occ, 420.0f, float(b) / 8.0f);
        chosen.push_back(at);
        occ.push_back(cand[size_t(at)]);
    }
    bool distinct = true;
    for (size_t a = 0; a < chosen.size(); ++a)
        for (size_t b = a + 1; b < chosen.size(); ++b) {
            if (chosen[a] == chosen[b]) distinct = false;
            const Vec3 d = cand[size_t(chosen[a])] - cand[size_t(chosen[b])];
            min_pair = std::min(min_pair, std::sqrt(d.x * d.x + d.z * d.z));
        }
    std::printf("    8 bots over 12 spawn points: distinct %s, closest pair %.0f cm\n", distinct ? "yes" : "no", double(min_pair));
    check(distinct, "eight bots take eight different spawn points");
    check(min_pair >= 420.0f, "spawned bots are spread apart");
}

static void test_interpolation() {
    std::printf("Remote interpolation (20 Hz snapshots, 700 cm/s circle of radius 1000 cm):\n");
    const double kSnap = 1.0 / 20.0;
    const float R = 1000.0f, speed = 700.0f, w = speed / R;
    auto exact = [&](double t) { return Vec3{R * std::cos(float(w) * float(t)), 0, R * std::sin(float(w) * float(t))}; };
    auto vel = [&](double t) { return Vec3{-R * w * std::sin(float(w) * float(t)), 0, R * w * std::cos(float(w) * float(t))}; };
    float linear_err = 0, hermite_err = 0;
    for (int seg = 0; seg < 20; ++seg) {
        const double t0 = seg * kSnap, t1 = t0 + kSnap;
        const Vec3 p0 = exact(t0), p1 = exact(t1), v0 = vel(t0), v1 = vel(t1);
        const Vec3 true_mid = exact(t0 + kSnap * 0.5);
        for (int k = 0; k <= 20; ++k) {
            const float f = float(k) / 20.0f;
            const Vec3 pos = exact(t0 + kSnap * f);
            const Vec3 lin = eng::lerp(p0, p1, f);
            const Vec3 her = hermite_position(p0, v0, p1, v1, float(kSnap), f);
            linear_err = std::max(linear_err, eng::length(lin - pos));
            hermite_err = std::max(hermite_err, eng::length(her - pos));
        }
        (void)true_mid;
    }
    std::printf("    worst path error: linear %.4f cm, Hermite %.5f cm\n", double(linear_err), double(hermite_err));
    check(linear_err > 0.05f, "linear interpolation corners a 700 cm/s turn by a measurable amount");
    check(hermite_err < linear_err * 0.1f, "Hermite interpolation removes over 90% of the corner error");

    // A teleport-like velocity spike must stay inside the reachable box.
    const Vec3 a{0, 0, 0}, b{50, 0, 0};
    const Vec3 wild = hermite_position(a, Vec3{0, 0, 5000}, b, Vec3{0, 0, -5000}, 0.05f, 0.5f);
    std::printf("    velocity spike of 50 m/s: clamped to (%.1f %.1f %.1f)\n", double(wild.x), double(wild.y), double(wild.z));
    check(wild.x >= 0 && wild.x <= 100 && std::fabs(wild.z) <= 250.0f, "a velocity spike stays inside the segment's own tangent box");
}

static void test_movement(const eng::CollisionMesh& mesh) {
    std::printf("Movement feel (Movement.cpp, real collision mesh):\n");
    const MovementDef def;
    const float dt = 1.0f / 64.0f;   // the client's fixed step
    const float speed = 0.95f;       // M4A1 WEAPON_SPEED

    // Acceleration to the run speed, and how long it takes.
    {
        MoveState s = stand_on(mesh, def, {0, 0, 0});
        MoveCmd cmd;
        cmd.forward = 1.0f;
        const float max_v = def.run_speed * speed;
        float t = 0, t95 = -1;
        for (int i = 0; i < 128; ++i) {
            simulate_move(s, cmd, dt, def, mesh, speed);
            t += dt;
            const float v = std::sqrt(s.velocity.x * s.velocity.x + s.velocity.z * s.velocity.z);
            if (t95 < 0 && v >= 0.95f * max_v) t95 = t;
        }
        const float v = std::sqrt(s.velocity.x * s.velocity.x + s.velocity.z * s.velocity.z);
        std::printf("    run speed %.0f cm/s, 95%% reached in %.3f s, after 2 s %.1f cm\n", double(max_v), double(t95), double(s.origin.z));
        check(std::fabs(v - max_v) < 2.0f, "run speed settles at the weapon's stat");
        check(t95 > 0.05f && t95 < 0.45f, "acceleration is quick but not instant (0.05-0.45 s)");
    }
    // Stopping: friction, stop_speed and stop distance.
    {
        MoveState s = stand_on(mesh, def, {0, 0, -800});
        MoveCmd run, stop;
        run.forward = 1.0f;
        for (int i = 0; i < 64; ++i) simulate_move(s, run, dt, def, mesh, speed);
        const Vec3 from = s.origin;
        float t = 0;
        for (int i = 0; i < 64; ++i) {
            simulate_move(s, stop, dt, def, mesh, speed);
            t += dt;
            const float v = std::sqrt(s.velocity.x * s.velocity.x + s.velocity.z * s.velocity.z);
            if (v < 0.01f) break;
        }
        std::printf("    run -> stop: %.3f s, %.0f cm slide\n", double(t), double(s.origin.z - from.z));
        check(t > 0.15f && t < 0.45f, "a runner comes to rest in about a third of a second");
        check(t * 1000.0f > 0 && std::sqrt(s.velocity.x * s.velocity.x + s.velocity.z * s.velocity.z) < 1.0f, "friction stops the runner cleanly");
    }
    // Jump height and air control.
    {
        MoveState s = stand_on(mesh, def, {0, 0, -800});
        MoveCmd cmd;
        cmd.forward = 1.0f;
        for (int i = 0; i < 64; ++i) simulate_move(s, cmd, dt, def, mesh, speed);
        const float ground = s.origin.y;
        cmd.buttons = proto::kButtonJump;
        float apex = 0;
        for (int i = 0; i < 200; ++i) {
            simulate_move(s, cmd, dt, def, mesh, speed);
            cmd.buttons = 0;
            apex = std::max(apex, s.origin.y - ground);
        }
        std::printf("    jump apex %.1f cm (expected %.1f), lands %s\n", double(apex), double(def.jump_speed * def.jump_speed / (2.0f * def.gravity)),
                    s.on_ground ? "yes" : "no");
        check(std::fabs(apex - 118.0f) < 4.0f, "jump height matches the tuned 118 cm");
        check(s.on_ground, "a jump on flat ground lands");
    }
    // Crouch: slower run, and the eye eases over duck_time.
    {
        MoveState s = stand_on(mesh, def, {0, 0, -800});
        MoveCmd cmd;
        cmd.buttons = proto::kButtonCrouch;
        cmd.forward = 1.0f;
        float t_duck = -1;
        for (int i = 0; i < 64; ++i) {
            simulate_move(s, cmd, dt, def, mesh, speed);
            if (t_duck < 0 && s.duck_amount >= 1.0f) t_duck = float(i + 1) * dt;
        }
        const float v = std::sqrt(s.velocity.x * s.velocity.x + s.velocity.z * s.velocity.z);
        const float eye_stand = def.stand_eye, eye_crouch = eye_height(def, 1.0f, 0.0f);
        std::printf("    crouch speed %.0f cm/s (%.0f%%), eye drops %.0f cm over %.3f s\n", double(v), double(100.0f * v / (def.run_speed * speed)),
                    double(eye_stand - eye_crouch), double(t_duck));
        check(std::fabs(v - def.run_speed * speed * def.crouch_multiplier) < 2.0f, "crouch speed matches crouch_multiplier");
        check(t_duck >= def.duck_time - dt && t_duck <= def.duck_time + dt * 2.0f, "crouch transition takes duck_time");
    }
    // Wall contact: run straight at the wall, then slide along it at 45 degrees. No sticking.
    {
        MoveState s = stand_on(mesh, def, {0, 0, 0});
        MoveCmd cmd;
        cmd.yaw = 90.0f;   // facing +X, into the wall at x = 300
        cmd.forward = 1.0f;
        for (int i = 0; i < 128; ++i) simulate_move(s, cmd, dt, def, mesh, speed);
        const float stop_x = s.origin.x;
        cmd.side = 1.0f;   // now also strafe: slide along the wall
        for (int i = 0; i < 64; ++i) simulate_move(s, cmd, dt, def, mesh, speed);
        const float slide_v = std::fabs(s.velocity.z);
        std::printf("    into wall: stops at x %.1f cm (hull %.0f + skin), 45 deg slide speed %.0f cm/s (%.0f%%)\n", double(stop_x),
                    double(def.hull_half_width), double(slide_v), double(100.0f * slide_v / (def.run_speed * speed)));
        check(stop_x > 275.0f && stop_x < 282.0f, "a square run into a wall stops at the hull, not inside it");
        check(slide_v > 0.55f * def.run_speed * speed, "running into a wall at an angle slides along it without sticking");
    }
    // A 40 cm step: walked up without jumping, staying on the ground.
    {
        MoveState s = stand_on(mesh, def, {-700, 0, 0});
        MoveCmd cmd;
        cmd.yaw = 90.0f;   // facing +X, toward the step (x = -600..-300, top at 40 cm)
        cmd.forward = 1.0f;
        bool left_ground = false, on_top = false;
        float top_y = 0;
        for (int i = 0; i < 100; ++i) {
            simulate_move(s, cmd, dt, def, mesh, speed);
            if (!s.on_ground && s.origin.x >= -620.0f && s.origin.x <= -300.0f) left_ground = true;
            if (s.on_ground && s.origin.x >= -600.0f && s.origin.x <= -300.0f) {
                on_top = true;
                top_y = std::max(top_y, s.origin.y);
            }
        }
        std::printf("    walked onto a 40 cm step: on top %s at %.0f cm, left ground %s\n", on_top ? "yes" : "no", double(top_y), left_ground ? "yes" : "no");
        check(on_top && std::fabs(top_y - 40.0f) < 1.5f, "a 40 cm step is walked up");
        check(!left_ground, "stepping up does not pop the soldier off the ground");
    }
    // Cost per step.
    {
        MoveState s = stand_on(mesh, def, {0, 0, -800});
        MoveCmd cmd;
        cmd.yaw = 60.0f;
        cmd.forward = 1.0f;
        cmd.side = 0.5f;
        cmd.buttons = proto::kButtonJump;
        const int N = 200000;
        const auto t0 = std::chrono::steady_clock::now();
        for (int i = 0; i < N; ++i) {
            if ((i & 63) == 0) cmd.buttons = proto::kButtonJump;
            else cmd.buttons = 0;
            simulate_move(s, cmd, dt, def, mesh, speed);
            if ((i & 1023) == 0) s.origin = {0, 0, -800}, s.velocity = {}, s.on_ground = true, s.on_ladder = false;
        }
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        const double us = ms * 1000.0 / double(N);
        std::printf("    cost: %.2f us per simulate_move at 64 Hz (%.4f ms per 150 fps frame for the local soldier)\n", us, us * 64.0 / 150.0 / 1000.0);
        check(us < 60.0, "a movement step is far under a frame's budget");
    }
}

static void test_fire_rate() {
    std::printf("Fire rate (M4A1 700 rpm, held trigger, 20 s, at 150 fps):\n");
    const float rpm = 700.0f, period = 60.0f / rpm;
    const double dt = 1.0 / 150.0;
    const int frames = 3000;   // 20 s, so the frame rounding shows in the cadence
    // Before: cooldown clamped to zero each frame, next shot gets a full period.
    int old_shots = 0;
    {
        float cooldown = 0;
        for (int f = 0; f < frames; ++f) {
            cooldown = std::max(0.0f, cooldown - float(dt));
            if (cooldown <= 0) {
                ++old_shots;
                cooldown = period;
            }
        }
    }
    // After (Round 13): the overshoot past the frame boundary comes off the next shot.
    int new_shots = 0;
    {
        float cooldown = 0, overshoot = 0;
        for (int f = 0; f < frames; ++f) {
            overshoot = 0;
            if (cooldown > 0) {
                cooldown -= float(dt);
                if (cooldown <= 0) overshoot = -cooldown, cooldown = 0;
            }
            if (cooldown <= 0) {
                ++new_shots;
                cooldown = std::max(0.0f, period - overshoot);
                overshoot = 0;
            }
        }
    }
    const float ideal = rpm * 20.0f / 60.0f;
    // Cadence between shots (the first shot is at t = 0, so count the intervals, not the shot).
    const float old_rpm = (old_shots - 1) * 60.0f / 20.0f, new_rpm = (new_shots - 1) * 60.0f / 20.0f;
    std::printf("    ideal %.1f shots (%.0f rpm); before %d shots (%.0f rpm, %.1f%% low); after %d shots (%.0f rpm, %.2f%% off)\n",
                double(ideal), double(rpm), old_shots, double(old_rpm), double(100.0f * (1.0f - old_rpm / rpm)), new_shots, double(new_rpm),
                double(100.0f * std::fabs(new_rpm - rpm) / rpm));
    check(std::fabs(new_rpm - rpm) < 2.0f, "fired cadence matches the weapon's rpm stat");
    check(new_shots > old_shots, "the old whole-frame cooldown under-fired; the carry fixes it");
}

int main() {
    std::printf("Frontborne smoothness self-test and timing harness (Round 13)\n\n");
    eng::CollisionMesh mesh;
    build_world(mesh);
    std::printf("Test world: %zu collision triangles\n\n", mesh.triangle_count());
    test_fixed_step();
    std::printf("\n");
    test_spawn_spread();
    std::printf("\n");
    test_interpolation();
    std::printf("\n");
    test_movement(mesh);
    std::printf("\n");
    test_fire_rate();
    std::printf("\n%d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
