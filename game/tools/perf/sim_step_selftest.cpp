// Frontborne client fixed-step simulation self-test (patches 2606-2608).
//
// The client now runs its local movement and its weapon timers on eng::time::FixedAccumulator
// (Shared/Engine/Core/Time.hpp) at the server's 120 Hz tick (patches 2604-2605), not on the
// raw render delta. This headless test checks the shared pieces and the accumulator policy:
//   1. accumulator: whole 1/120 s steps only, the rest carries to the next frame, alpha is
//      0..1, and a long stall runs at most 8 steps and drops the rest (no catch-up burst);
//   2. movement: the same input at 8 render rates (30..1000 Hz) takes the same number of
//      120 Hz steps, ends at the same simulation time and at the same position;
//   3. weapon timing: a 600 rpm cooldown (0.1 s = 12 steps) has the same shot times, count
//      and simulation time at every render rate; raw frame delta is shown to differ;
//   4. a long frame (0.1 s, 12 steps' worth clamped to 8) does not push a running soldier
//      through a 5 m wall or a falling one through the floor.
// The raw-delta movement sweep at 30..1000 Hz and the old 64 Hz inline accumulator are
// covered in fork/gameplay_selftest.cpp; this test does not repeat them.
//
// Build from a prepared source tree (game root) with:
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include tools/perf/sim_step_selftest.cpp \
//       Shared/Game/Movement.cpp Shared/Engine/Physics/CollisionMesh.cpp -o sim_step_selftest
//   ./sim_step_selftest
#include "Engine/Core/Time.hpp"
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/Movement.hpp"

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

static constexpr double kServerTick = 1.0 / 120.0;   // same rate as the server (patch 2605)
static const int kRates[] = {30, 60, 90, 120, 144, 165, 240, 1000};

static void add_quad(std::vector<Vec3>& v, std::vector<eng::u32>& i, const Vec3& a, const Vec3& b, const Vec3& c, const Vec3& d) {
    const eng::u32 n = eng::u32(v.size());
    v.push_back(a), v.push_back(b), v.push_back(c), v.push_back(d);
    const eng::u32 q[6] = {n, n + 1, n + 2, n, n + 2, n + 3};
    i.insert(i.end(), q, q + 6);
}

static void add_box(std::vector<Vec3>& v, std::vector<eng::u32>& i, float x0, float x1, float z0, float z1, float h) {
    add_quad(v, i, {x0, h, z0}, {x0, h, z1}, {x1, h, z1}, {x1, h, z0});   // top (+Y)
    add_quad(v, i, {x0, 0, z1}, {x1, 0, z1}, {x1, h, z1}, {x0, h, z1});
    add_quad(v, i, {x0, 0, z0}, {x1, 0, z0}, {x1, h, z0}, {x0, h, z0});
    add_quad(v, i, {x0, 0, z0}, {x0, 0, z1}, {x0, h, z1}, {x0, h, z0});
    add_quad(v, i, {x1, 0, z0}, {x1, 0, z1}, {x1, h, z1}, {x1, h, z0});
}

static eng::CollisionMesh flat_world() {
    std::vector<Vec3> v;
    std::vector<eng::u32> i;
    const float e = 30000.0f;
    add_quad(v, i, {-e, 0, -e}, {-e, 0, e}, {e, 0, e}, {e, 0, -e});
    eng::CollisionMesh m;
    m.build(v, i);
    return m;
}

// Flat floor plus a 500 cm wall whose face is at x = 300.
static eng::CollisionMesh wall_world() {
    std::vector<Vec3> v;
    std::vector<eng::u32> i;
    const float e = 30000.0f;
    add_quad(v, i, {-e, 0, -e}, {-e, 0, e}, {e, 0, e}, {e, 0, -e});
    add_box(v, i, 300.0f, 340.0f, -150.0f, 150.0f, 500.0f);
    eng::CollisionMesh m;
    m.build(v, i);
    return m;
}

static MoveState stand_on(const eng::CollisionMesh& mesh, const MovementDef& def, const Vec3& at) {
    MoveState s;
    s.origin = settle_spawn(def, mesh, at);
    s.on_ground = true;
    return s;
}

static void test_accumulator() {
    std::printf("FixedAccumulator (Engine/Core/Time.hpp, 120 Hz default):\n");
    const eng::time::FixedAccumulator def;
    check(std::fabs(def.step - kServerTick) < 1e-15, "default step is the server tick (1/120 s)");

    eng::time::FixedAccumulator a(kServerTick);
    check(a.add(0.005) == 0 && a.steps == 0 && a.alpha() > 0.59 && a.alpha() < 0.61, "a short frame runs no step; alpha shows 60 % of a step carried");
    check(a.add(0.005) == 1 && a.steps == 1 && std::fabs(a.time() - kServerTick) < 1e-12, "the next frame completes one whole step; sim time is one tick");
    check(a.add(0.0) == 0 && a.add(-1.0) == 0, "zero or negative frame time runs nothing");

    eng::time::FixedAccumulator b(kServerTick);
    const int n = b.add(1.0);
    check(n == 8, "a 1 s stall runs at most 8 steps (no catch-up burst)");
    check(b.steps == 8 && b.acc == 0.0 && b.dropped >= 111 && b.dropped <= 112, "the rest of a 1 s stall is dropped and counted (112 steps)");
    check(b.add(0.0) == 0, "nothing is owed after a dropped stall");

    eng::time::FixedAccumulator c(kServerTick);
    const int n1 = c.add(0.1);
    check(n1 == 8 && c.dropped == 4, "a 0.1 s frame (App's clamp) runs 8 steps and drops 4 (12 steps' worth)");
}

struct MoveRun {
    int steps = 0;
    double sim_s = 0;
    Vec3 pos{};
};

static void test_movement_render_rates() {
    std::printf("Movement on the 120 Hz accumulator at 8 render rates (same input, same end):\n");
    const eng::CollisionMesh world = flat_world();
    const MovementDef def;
    MoveCmd cmd;
    cmd.forward = 1.0f;
    const double duration = 3.005;   // 360.6 ticks: 360 whole steps at every rate, away from a boundary
    const float step = float(kServerTick);
    const float scale = 0.95f;
    bool first = true;
    MoveRun ref;
    bool same_steps = true, same_time = true, same_pos = true;
    for (const int hz : kRates) {
        MoveState s = stand_on(world, def, {0, 0, 0});
        eng::time::FixedAccumulator clock(kServerTick);
        const int frames = int(std::lround(duration * hz));
        const double dt = duration / double(frames);
        int steps = 0;
        for (int i = 0; i < frames; ++i)
            for (int n = clock.add(dt); n > 0; --n) {
                simulate_move(s, cmd, step, def, world, scale);
                ++steps;
            }
        const MoveRun r{steps, clock.time(), s.origin};
        std::printf("    %4d Hz: %3d steps, sim %.4f s, z %.3f cm\n", hz, r.steps, r.sim_s, double(r.pos.z));
        if (first) {
            first = false;
            ref = r;
        } else {
            if (r.steps != ref.steps) same_steps = false;
            if (std::fabs(r.sim_s - ref.sim_s) > 1e-9) same_time = false;
            if (eng::length(r.pos - ref.pos) > 1e-3f) same_pos = false;
        }
    }
    check(same_steps, "same number of 120 Hz steps at every render rate (360)");
    check(same_time && std::fabs(ref.sim_s - 360.0 * kServerTick) < 1e-9, "same simulation time at every render rate (3.0 s)");
    check(same_pos, "same end position at every render rate");
}

struct WeaponRun {
    int shots = 0;
    double sim_s = 0;
    double first_s = -1, last_s = -1;
};

// The client's weapon timer rule (GameWorld::weapon_timers): the cooldown counts down; the
// amount it ran past zero is carried into the next shot's cooldown (exact rpm).
static WeaponRun run_weapon(int hz, double duration, bool fixed, double fire_interval) {
    const int frames = int(std::lround(duration * hz));
    const double dt = duration / double(frames);
    WeaponRun r;
    eng::time::FixedAccumulator clock(kServerTick);
    double cooldown = 0.0, overshoot = 0.0;
    if (fixed) {
        for (int i = 0; i < frames; ++i)
            for (int n = clock.add(dt); n > 0; --n) {
                r.sim_s += kServerTick;
                if (cooldown > 0.0) {
                    cooldown -= kServerTick;
                    if (cooldown <= 0.0) {
                        overshoot += -cooldown;
                        cooldown = 0.0;
                    }
                }
                if (cooldown <= 0.0) {   // trigger held: a shot the moment the cooldown is done
                    if (r.first_s < 0.0) r.first_s = r.sim_s;
                    r.last_s = r.sim_s;
                    ++r.shots;
                    cooldown = fire_interval - overshoot;
                    overshoot = 0.0;
                }
            }
    } else {
        for (int i = 0; i < frames; ++i) {
            r.sim_s += dt;
            overshoot = 0.0;
            if (cooldown > 0.0) {
                cooldown -= dt;
                if (cooldown <= 0.0) {
                    overshoot = -cooldown;
                    cooldown = 0.0;
                }
            }
            if (cooldown <= 0.0) {
                if (r.first_s < 0.0) r.first_s = r.sim_s;
                r.last_s = r.sim_s;
                ++r.shots;
                cooldown = std::max(0.0, fire_interval - overshoot);
                overshoot = 0.0;
            }
        }
    }
    return r;
}

static void test_weapon_timing() {
    std::printf("Weapon timing: 600 rpm (0.1 s = 12 steps) cooldown, trigger held:\n");
    const double duration = 2.005;   // 240.6 ticks: 240 whole steps at every rate
    const double interval = 0.1;
    bool first = true, same_count = true, same_time = true, same_first = true, same_last = true;
    WeaponRun ref;
    for (const int hz : kRates) {
        const WeaponRun w = run_weapon(hz, duration, true, interval);
        const WeaponRun raw = run_weapon(hz, duration, false, interval);
        std::printf("    %4d Hz: fixed %2d shots (first %.4f s, last %.4f s, sim %.3f s) | raw delta %2d shots (first %.4f s)\n",
                    hz, w.shots, w.first_s, w.last_s, w.sim_s, raw.shots, raw.first_s);
        check(w.shots >= 18 && w.shots <= 20, "fixed 120 Hz weapon clock fires 18..20 shots in 2 s at this rate");
        if (first) {
            first = false;
            ref = w;
        } else {
            if (w.shots != ref.shots) same_count = false;
            if (std::fabs(w.sim_s - ref.sim_s) > 1e-9) same_time = false;
            if (std::fabs(w.first_s - ref.first_s) > 1e-9) same_first = false;
            if (std::fabs(w.last_s - ref.last_s) > 1e-9) same_last = false;
        }
    }
    check(same_count, "same number of shots at every render rate");
    check(same_time, "same weapon simulation time at every render rate");
    check(same_first && same_last, "same first and last shot time at every render rate");
    const WeaponRun raw30 = run_weapon(30, duration, false, interval), raw240 = run_weapon(240, duration, false, interval);
    check(std::fabs(raw30.first_s - raw240.first_s) > 1e-4 || raw30.shots != raw240.shots || std::fabs(raw30.last_s - raw240.last_s) > 1e-4,
          "raw frame delta gives different shot timing at 30 Hz and 240 Hz (the bug this fixes)");
}

static void test_long_frames() {
    std::printf("Long frames (0.1 s: 12 ticks' worth, clamped to 8, rest dropped):\n");
    const MovementDef def;
    const float step = float(kServerTick);
    const float scale = 0.95f;

    {   // Run at a 500 cm wall facing +X: the hull stops at x = 281.75; no step may enter the wall.
        const eng::CollisionMesh world = wall_world();
        MoveState s = stand_on(world, def, {0, 0, 0});
        MoveCmd c;
        c.yaw = 90.0f;
        c.forward = 1.0f;
        c.buttons = proto::kButtonSprint;
        eng::time::FixedAccumulator clock(kServerTick);
        float max_x = s.origin.x;
        bool overlap = false, naughty = false;
        for (int f = 0; f < 40; ++f)
            for (int n = clock.add(0.1); n > 0; --n) {
                simulate_move(s, c, step, def, world, scale);
                max_x = std::max(max_x, s.origin.x);
                if (world.box_overlaps(hull_center(def, s.origin, false), hull_half_extents(def, false))) overlap = true;
                if (s.origin.x > 281.8f) naughty = true;
            }
        std::printf("    40 x 0.1 s frames: %lld steps run, %lld dropped, furthest origin x %.2f cm\n", clock.steps, clock.dropped, double(max_x));
        check(clock.steps == 40 * 8 && clock.dropped == 40 * 4, "each 0.1 s frame runs 8 steps and drops 4");
        check(!naughty && max_x < 282.0f, "a long frame does not push the soldier through the wall (stops at the hull, 281.75 cm)");
        check(!overlap, "the hull never overlaps the wall");
    }
    {   // Jump in place on the floor with long frames: never below the floor, lands again.
        const eng::CollisionMesh world = flat_world();
        MoveState s = stand_on(world, def, {0, 0, -2500});
        MoveCmd c;
        c.forward = 1.0f;
        c.buttons = proto::kButtonJump;
        eng::time::FixedAccumulator clock(kServerTick);
        float min_y = s.origin.y;
        bool landed = false;
        for (int f = 0; f < 12; ++f)
            for (int n = clock.add(0.1); n > 0; --n) {
                simulate_move(s, c, step, def, world, scale);
                c.buttons = 0;
                min_y = std::min(min_y, s.origin.y);
                if (f > 0 && s.on_ground) landed = true;
            }
        std::printf("    12 x 0.1 s frames: %lld steps run, %lld dropped, lowest origin y %.4f cm, %s\n", clock.steps, clock.dropped, double(min_y),
                    landed ? "on the floor again" : "still in the air");
        check(clock.steps == 12 * 8 && clock.dropped == 12 * 4, "each 0.1 s frame runs 8 steps and drops 4");
        check(min_y >= -0.01f, "a long frame does not push the soldier through the floor (y never below 0)");
        check(landed && s.origin.y >= -0.01f && s.origin.y < 1.0f, "the soldier lands back on the floor");
    }
}

int main() {
    std::printf("Frontborne client fixed-step simulation self-test (patches 2606-2608, 120 Hz server tick)\n\n");
    test_accumulator();
    std::printf("\n");
    test_movement_render_rates();
    std::printf("\n");
    test_weapon_timing();
    std::printf("\n");
    test_long_frames();
    std::printf("\nResult: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
