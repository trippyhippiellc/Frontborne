// Frontborne movement-layer self-test (Round 17, patches 1580-1619).
//
// Checks the shared movement code the client predicts and the server's bots run:
//   * tactical sprint: double-tap Shift speed (1.25x), 6 s timeout, 2.5 s recharge, drops on fire/aim,
//   * slide: distance, 0.65 s duration, low eye (82 cm) on the crouch hull, stand-up, one per sprint,
//     wall stop with no clipping,
//   * mantle: 60 / 100 / 105 cm ledges climb, a step and 106 / 120 / 300 cm walls do not, the path
//     never overlaps the map, jumping into a ledge works,
//   * server authority (check_special_move): honest slide and mantle claims pass; fake claims
//     (standing slide, spent sprint, too long, no ledge, wall too high, teleport off the path) fail,
//   * jump height unchanged (~118.5 cm), snappier airtime, light camera dip spring,
//   * crouch eye easing over 0.15 s and unchanged hull heights (hitboxes: 178 / 141 / 118 cm).
//
// Build from a prepared source tree (game root) with:
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/movement_selftest.cpp \
//       Shared/Game/Movement.cpp Shared/Engine/Physics/CollisionMesh.cpp -o movement_selftest
//   ./movement_selftest
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/Movement.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace lsf;
using eng::Vec3;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static void add_quad(std::vector<Vec3>& v, std::vector<eng::u32>& i, const Vec3& a, const Vec3& b, const Vec3& c, const Vec3& d) {
    const eng::u32 n = eng::u32(v.size());
    v.push_back(a), v.push_back(b), v.push_back(c), v.push_back(d);
    const eng::u32 q[6] = {n, n + 1, n + 2, n, n + 2, n + 3};
    i.insert(i.end(), q, q + 6);
}

static void build_floor(std::vector<Vec3>& v, std::vector<eng::u32>& i) {
    const float e = 30000.0f;
    add_quad(v, i, {-e, 0, -e}, {-e, 0, e}, {e, 0, e}, {e, 0, -e});
}

// A box x0..x1, z0..z1, from the floor to height h. Front face (x0) faces -X.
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
    build_floor(v, i);
    eng::CollisionMesh m;
    m.build(v, i);
    return m;
}

static eng::CollisionMesh ledge_world(float height, float depth = 80.0f) {
    std::vector<Vec3> v;
    std::vector<eng::u32> i;
    build_floor(v, i);
    add_box(v, i, 300.0f, 300.0f + depth, -150.0f, 150.0f, height);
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

static float flat_speed(const Vec3& v) { return std::sqrt(v.x * v.x + v.z * v.z); }

// Runs forward until the soldier is at rest against the wall/ledge at x = 300 (facing +X).
static MoveState run_to_wall(const eng::CollisionMesh& mesh, const MovementDef& def, float scale, Vec3& out_vel) {
    MoveState s = stand_on(mesh, def, {0, 0, 0});
    MoveCmd c;
    c.yaw = 90.0f;
    c.forward = 1.0f;
    c.buttons = proto::kButtonSprint;
    const float dt = 1.0f / 64.0f;
    for (int k = 0; k < 320; ++k) simulate_move(s, c, dt, def, mesh, scale);
    out_vel = s.velocity;
    return s;
}

static void test_hulls_and_crouch(const eng::CollisionMesh& flat) {
    std::printf("Hull heights and smooth crouch (hitboxes unchanged):\n");
    const MovementDef def;
    check(std::fabs(hull_height(def, false) - 178.0f) < 0.01f, "standing hull is still 178 cm");
    check(std::fabs(hull_height(def, true, false) - 141.0f) < 0.01f, "crouch hull is still 141 cm");
    check(std::fabs(hull_height(def, true, true) - 118.0f) < 0.01f, "air-tuck hull is still 118 cm");
    const u16 slide_flags = u16(proto::kFlagAlive | proto::kFlagOnGround | proto::kFlagCrouched | proto::kFlagSliding);
    check(std::fabs(hull_height_by_flags(def, slide_flags) - 141.0f) < 0.01f, "a slide uses the crouch hull (141 cm), never a smaller hitbox");
    check(std::fabs(eye_height_by_flags(def, slide_flags) - def.crouch_eye) < 0.01f, "slide flag alone does not change the hit/camera height rule");
    check(std::fabs(eye_height(def, 1.0f, 0.0f, 1.0f) - kSlideEye) < 0.01f, "slide eye is 82 cm (the camera pose only)");

    MoveState s = stand_on(flat, def, {0, 0, -2500});
    MoveCmd c;
    c.forward = 1.0f;
    const float dt = 1.0f / 64.0f;
    for (int k = 0; k < 32; ++k) simulate_move(s, c, dt, def, flat, 0.95f);
    const float eye0 = eye_height(def, s.duck_amount, s.tuck_amount, s.slide_amount);
    c.buttons = proto::kButtonCrouch;
    float eye1 = eye0;
    float t_crouch = -1.0f;
    for (int k = 0; k < 64; ++k) {
        simulate_move(s, c, dt, def, flat, 0.95f);
        if (k == 0) eye1 = eye_height(def, s.duck_amount, s.tuck_amount, s.slide_amount);
        if (t_crouch < 0.0f && s.duck_amount >= 1.0f) t_crouch = float(k + 1) * dt;
    }
    const float eye_crouch = eye_height(def, s.duck_amount, s.tuck_amount, s.slide_amount);
    std::printf("    crouch: first tick eye %.1f -> %.1f cm (of %.1f cm total), full crouch in %.3f s\n", double(eye0), double(eye1),
                double(eye0 - eye_crouch), double(t_crouch));
    check(eye1 < eye0 - 0.5f && eye1 > eye_crouch + 0.5f, "crouch eye moves smoothly on the first tick (not an instant snap)");
    check(t_crouch >= def.duck_time - 0.02f && t_crouch <= def.duck_time + 0.04f, "crouch reaches full depth in duck_time (0.15 s)");
    check(std::fabs(eye_crouch - def.crouch_eye) < 0.01f, "full crouch eye is the crouch eye (127 cm)");
    c.buttons = 0;
    for (int k = 0; k < 64; ++k) simulate_move(s, c, dt, def, flat, 0.95f);
    check(!s.ducked && std::fabs(eye_height(def, s.duck_amount, s.tuck_amount, s.slide_amount) - def.stand_eye) < 0.01f,
          "releasing Ctrl stands smoothly back to the standing eye (164 cm)");
}

static void test_tac_sprint(const eng::CollisionMesh& flat) {
    std::printf("Tactical sprint (Shift double-tap, 1.25x run, 6 s, 2.5 s recharge, drops on fire/aim):\n");
    const MovementDef def;
    const float dt = 1.0f / 64.0f, scale = 0.95f;
    MoveCmd c;
    c.forward = 1.0f;
    c.buttons = proto::kButtonSprint;
    MoveState s = stand_on(flat, def, {0, 0, -2500});
    for (int k = 0; k < 96; ++k) simulate_move(s, c, dt, def, flat, scale);
    const float run_speed = flat_speed(s.velocity);
    const float expect_run = def.run_speed * scale;
    check(std::fabs(run_speed - expect_run) < 2.0f, "normal Shift run is unchanged (M4A1 672.6 cm/s)");

    // A double-tap: release Shift, press (first tap), release, press again within 0.30 s and hold.
    c.buttons = proto::kButtonWalk;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonSprint;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonWalk;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonSprint;
    MoveEvents ev = simulate_move(s, c, dt, def, flat, scale);
    check(s.tac_left > kTacSprintSeconds - 0.05f, "a second Shift press within 0.30 s starts tactical sprint");
    for (int k = 0; k < 48; ++k) simulate_move(s, c, dt, def, flat, scale);
    const float tac_speed = flat_speed(s.velocity);
    std::printf("    run %.1f cm/s, tac sprint %.1f cm/s (x%.3f), timer %.2f s\n", double(run_speed), double(tac_speed), double(tac_speed / run_speed),
                double(s.tac_left));
    check(std::fabs(tac_speed - expect_run * kTacSprintSpeedScale) < 3.0f, "tactical sprint speed is 1.25x the normal run (840.8 cm/s with M4A1)");
    (void)ev;

    // Timeout: hold Shift and forward until the timer runs out. 1 tick (the double-tap press) +
    // 48 ticks of speed measurement above have already run.
    float elapsed = 49.0f * dt;
    for (int k = 0; k < 64 * 8 && s.tac_left > 0.0f; ++k) {
        if (s.tac_left > 0.0f) elapsed += dt;
        simulate_move(s, c, dt, def, flat, scale);
    }
    for (int k = 0; k < 64; ++k) simulate_move(s, c, dt, def, flat, scale);
    const float after_timeout = flat_speed(s.velocity);
    std::printf("    tac sprint lasted %.3f s, timer %.2f, recharge %.2f, speed after %.1f cm/s\n", double(elapsed), double(s.tac_left),
                double(s.tac_recharge), double(after_timeout));
    check(std::fabs(elapsed - kTacSprintSeconds) < 0.06f, "tactical sprint times out after 6.0 s");
    check(s.tac_left <= 0.0f && s.tac_recharge > 0.0f, "timeout starts the 2.5 s recharge");
    check(std::fabs(after_timeout - expect_run) < 3.0f, "speed returns to the normal run after the timeout");

    // Recharge blocks an immediate double-tap; after 2.5 s a double-tap works again.
    c.buttons = proto::kButtonWalk;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonSprint;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonWalk;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonSprint;
    simulate_move(s, c, dt, def, flat, scale);
    for (int k = 0; k < 48; ++k) simulate_move(s, c, dt, def, flat, scale);
    check(s.tac_left <= 0.0f, "double-tap during the recharge does not start tactical sprint");
    const float wait = std::max(0.0f, s.tac_recharge) + 0.05f;
    for (int k = 0; k < int(wait / dt) + 1; ++k) simulate_move(s, c, dt, def, flat, scale);
    check(s.tac_recharge <= 0.0f, "recharge finishes after 2.5 s");
    c.buttons = proto::kButtonWalk;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonSprint;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonWalk;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonSprint;
    simulate_move(s, c, dt, def, flat, scale);
    simulate_move(s, c, dt, def, flat, scale);
    check(s.tac_left > 0.0f, "after the recharge a new double-tap starts tactical sprint");
    // Fire drops it.
    c.buttons = u16(proto::kButtonSprint | proto::kButtonFire);
    simulate_move(s, c, dt, def, flat, scale);
    check(s.tac_left <= 0.0f && s.tac_recharge > 0.0f, "firing drops tactical sprint at once (recharge starts)");
    c.buttons = proto::kButtonSprint;
    for (int k = 0; k < int((kTacSprintRechargeSeconds + 0.1f) / dt); ++k) simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonWalk;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonSprint;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonWalk;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonSprint;
    simulate_move(s, c, dt, def, flat, scale);
    check(s.tac_left > 0.0f, "tactical sprint can start again after the post-fire recharge");
    // Aiming drops it.
    c.buttons = u16(proto::kButtonSprint | proto::kButtonAim);
    simulate_move(s, c, dt, def, flat, scale);
    check(s.tac_left <= 0.0f && s.tac_recharge > 0.0f, "aiming drops tactical sprint at once (recharge starts)");
}

static void test_slide(const eng::CollisionMesh& flat, const eng::CollisionMesh& wall) {
    std::printf("Slide (Ctrl while sprinting: 0.65 s, low eye, one per sprint, stands up, walls stop it):\n");
    const MovementDef def;
    const float dt = 1.0f / 64.0f, scale = 0.95f;
    MoveCmd c;
    c.forward = 1.0f;
    c.buttons = proto::kButtonSprint;
    MoveState s = stand_on(flat, def, {0, 0, -2500});
    for (int k = 0; k < 64; ++k) simulate_move(s, c, dt, def, flat, scale);
    const Vec3 from = s.origin;
    const float start_speed = flat_speed(s.velocity);
    c.buttons = u16(proto::kButtonSprint | proto::kButtonCrouch);   // Ctrl edge
    bool started = false, ended = false;
    int ticks = 0;
    float lowest_eye = 999.0f, max_slide_amount = 0.0f, max_hull = 0.0f, start_v = 0.0f;
    bool hull_ok = true;
    for (int k = 0; k < 128; ++k) {
        if (k == 1) c.buttons = proto::kButtonSprint;   // Ctrl tapped, already released
        const bool was = s.sliding;
        simulate_move(s, c, dt, def, flat, scale);
        if (s.sliding) {
            if (!started) start_v = flat_speed(s.velocity);
            started = true;
            ++ticks;
            lowest_eye = std::min(lowest_eye, eye_height(def, s.duck_amount, s.tuck_amount, s.slide_amount));
            max_slide_amount = std::max(max_slide_amount, s.slide_amount);
            max_hull = std::max(max_hull, hull_height(def, s.ducked, s.tucked));
            if (std::fabs(hull_height(def, s.ducked, s.tucked) - def.crouch_height) > 0.01f) hull_ok = false;
        } else if (was && started) {
            ++ticks;   // the tick the slide finishes still moves at slide speed
            ended = true;
            break;
        }
    }
    const float slide_time = float(ticks) * dt;
    const float distance = s.origin.z - from.z;
    std::printf("    run in %.1f cm/s -> slide start %.1f cm/s, %.1f cm in %.3f s, lowest eye %.1f cm, hull %.0f cm\n", double(start_speed),
                double(start_v), double(distance), double(slide_time), double(lowest_eye), double(max_hull));
    check(started && ended && !s.sliding, "Ctrl while sprinting starts a slide that ends by itself");
    check(std::fabs(slide_time - kSlideSeconds) < 0.04f, "slide lasts 0.65 s");
    check(distance > 330.0f && distance < 390.0f, "slide covers about 3.6 m (3.3-3.9 m) over 0.70 s at M4A1 speed");
    check(start_v > 680.0f && start_v <= kSlideMaxSpeed, "slide starts at about 7 m/s (1.13x run, about 700 cm/s), under the 1500 cap");
    check(lowest_eye < kSlideEye + 2.0f && lowest_eye > kSlideEye - 1.0f, "slide brings the eye down to 82 cm");
    check(max_slide_amount > 0.95f, "slide view blend reaches full depth");
    check(hull_ok && std::fabs(max_hull - def.crouch_height) < 0.01f, "slide hull stays the crouch hull (141 cm) throughout: hitbox unchanged");
    check(s.ducked, "a tapped Ctrl that ends the slide leaves the soldier crouched for the next tick");
    for (int k = 0; k < 32; ++k) simulate_move(s, c, dt, def, flat, scale);
    check(!s.ducked && !s.sliding && std::fabs(eye_height(def, s.duck_amount, s.tuck_amount, s.slide_amount) - def.stand_eye) < 0.5f,
          "the soldier stands up after the slide (crouch released) and the eye returns to standing");

    // One slide per sprint: press Ctrl again while still holding Shift.
    c.buttons = proto::kButtonSprint;
    simulate_move(s, c, dt, def, flat, scale);
    c.buttons = u16(proto::kButtonSprint | proto::kButtonCrouch);
    bool second = false;
    for (int k = 0; k < 8; ++k) {
        if (k == 1) c.buttons = proto::kButtonSprint;
        simulate_move(s, c, dt, def, flat, scale);
        second = second || s.sliding;
    }
    check(!second, "one slide per sprint: Ctrl again without releasing Shift does not slide");
    // Release Shift (walk), run again, then Ctrl slides.
    c.buttons = proto::kButtonWalk;
    for (int k = 0; k < 4; ++k) simulate_move(s, c, dt, def, flat, scale);
    c.buttons = proto::kButtonSprint;
    for (int k = 0; k < 64; ++k) simulate_move(s, c, dt, def, flat, scale);
    c.buttons = u16(proto::kButtonSprint | proto::kButtonCrouch);
    simulate_move(s, c, dt, def, flat, scale);
    check(s.sliding, "after Shift is released and pressed again, the next sprint can slide");
    MoveState unused;
    (void)unused;

    // Sliding into a wall stops at the hull, never inside/through it.
    MoveState w = stand_on(wall, def, {0, 0, 0});
    MoveCmd wc;
    wc.yaw = 90.0f;
    wc.forward = 1.0f;
    wc.buttons = proto::kButtonSprint;
    for (int k = 0; k < 32; ++k) simulate_move(w, wc, dt, def, wall, scale);
    wc.buttons = u16(proto::kButtonSprint | proto::kButtonCrouch);
    float max_x = w.origin.x;
    for (int k = 0; k < 80; ++k) {
        if (k == 1) wc.buttons = proto::kButtonSprint;
        simulate_move(w, wc, dt, def, wall, scale);
        max_x = std::max(max_x, w.origin.x);
    }
    std::printf("    slide into wall x=300: furthest origin x %.2f cm (hull 18 + skin 0.25)\n", double(max_x));
    check(max_x < 282.6f, "a slide into a wall stops at the hull and does not clip through it");
}

static bool run_mantle_test(const eng::CollisionMesh& mesh, float height, MoveState& s, float& mantled_at, float& done_at, bool& overlap) {
    const MovementDef def;
    const float dt = 1.0f / 64.0f, scale = 0.95f;
    s = stand_on(mesh, def, {0, 0, 0});
    MoveCmd c;
    c.yaw = 90.0f;
    c.forward = 1.0f;
    c.buttons = proto::kButtonSprint;
    mantled_at = done_at = -1.0f;
    overlap = false;
    bool was_mantling = false;
    for (int k = 0; k < 260; ++k) {
        MoveEvents ev = simulate_move(s, c, dt, def, mesh, scale);
        if (ev.mantled && mantled_at < 0.0f) mantled_at = float(k) * dt;
        if (s.mantling || ev.mantled) {
            // The standing hull must never overlap the map while climbing.
            if (mesh.box_overlaps(hull_center(def, s.origin, false), hull_half_extents(def, false))) overlap = true;
        }
        if (was_mantling && !s.mantling && done_at < 0.0f) {
            done_at = float(k) * dt;
            break;
        }
        was_mantling = s.mantling;
        if (!s.mantling && s.origin.x > 305.0f) break;   // walked up a step and is on top
    }
    return mantled_at >= 0.0f;
}

static void test_mantle() {
    std::printf("Mantle (waist-high 105 cm limit, no walls, no clipping, jump-mantle):\n");
    const MovementDef def;
    struct Case {
        float height;
        bool allowed;
    };
    const Case cases[] = {{60.0f, true}, {100.0f, true}, {105.0f, true}, {46.0f, true}, {40.0f, false}, {120.0f, true}, {160.0f, true}, {161.0f, false}, {200.0f, false}, {300.0f, false}};
    for (const Case& tc : cases) {
        const eng::CollisionMesh mesh = ledge_world(tc.height);
        MoveState s;
        float ma = -1.0f, da = -1.0f;
        bool overlap = false;
        const bool mantled = run_mantle_test(mesh, tc.height, s, ma, da, overlap);
        const float dur = da - ma;
        std::printf("    ledge %5.1f cm: mantled %s, %.1f cm rise, %.3f s, ends (%.1f, %.1f), hull overlap %s\n", double(tc.height), mantled ? "yes" : "no",
                    double(s.origin.y), double(dur), double(s.origin.x), double(s.origin.y), overlap ? "YES" : "no");
        if (tc.allowed) {
            const std::string what = "mantle climbs a " + std::to_string(int(tc.height)) + " cm ledge (below the 105 cm limit)";
            check(mantled && !overlap && std::fabs(s.origin.y - tc.height) < 0.6f && std::fabs(s.origin.x - 305.75f) < 2.0f && s.on_ground && !s.mantling,
                  what.c_str());
            check(dur > kMantleSeconds - 0.03f && dur < kMantleSeconds + 0.05f, "mantle takes about 0.45 s");
        } else if (tc.height <= 45.0f) {
            check(!mantled && std::fabs(s.origin.y - tc.height) < 1.0f && s.origin.x > 290.0f, "a 40 cm step is walked up, not mantled");
        } else {
            const std::string what = "a " + std::to_string(int(tc.height)) + " cm wall is not mantled (above the 105 cm waist limit)";
            check(!mantled && !overlap && s.origin.x < 283.0f && s.origin.y < 2.0f, what.c_str());
        }
    }

    // Jumping into a low ledge: the ledge is 90 cm, the feet are already 80+ cm up; mantle still climbs it.
    {
        const eng::CollisionMesh mesh = ledge_world(90.0f);
        MoveState s = stand_on(mesh, def, {240, 0, 0});
        MoveCmd c;
        c.yaw = 90.0f;
        c.forward = 1.0f;
        c.buttons = proto::kButtonSprint;
        const float dt = 1.0f / 64.0f, scale = 0.95f;
        bool mantled = false, overlap = false, was = false;
        for (int k = 0; k < 200; ++k) {
            c.buttons = k == 0 ? u16(proto::kButtonSprint | proto::kButtonJump) : u16(proto::kButtonSprint);
            MoveEvents ev = simulate_move(s, c, dt, def, mesh, scale);
            if (ev.mantled) mantled = true;
            if (s.mantling || ev.mantled)
                if (mesh.box_overlaps(hull_center(def, s.origin, false), hull_half_extents(def, false))) overlap = true;
            if (was && !s.mantling) break;
            was = s.mantling;
        }
        std::printf("    jump into 90 cm ledge: mantled %s, ends (%.1f, %.1f) %s\n", mantled ? "yes" : "no", double(s.origin.x), double(s.origin.y),
                    s.on_ground ? "on ground" : "in air");
        check(mantled && !overlap && std::fabs(s.origin.y - 90.0f) < 0.8f && s.origin.x > 300.0f && s.on_ground, "jumping into a 90 cm ledge climbs over it");
    }
}

static void test_authority() {
    std::printf("Server authority (check_special_move: honest claims pass, fake slide/mantle rejected):\n");
    const MovementDef def;
    // ---- Mantle: honest claim at a 80 cm ledge ----
    const eng::CollisionMesh mesh = ledge_world(80.0f);
    // At rest against the 80 cm ledge, facing +X (x = 300 - hull 18 - skin 0.25).
    const Vec3 wall_origin{281.75f, 0.25f, 0.0f};
    const Vec3 wall_vel{0.0f, 0.0f, 0.0f};
    Vec3 fwd = eng::angles_to_forward(90.0f, 0.0f);
    fwd.y = 0.0f;
    MantlePlan plan;
    const bool found = find_mantle(def, mesh, wall_origin, fwd, plan, false);
    check(found && std::fabs(plan.to.y - 80.0f) < 0.6f && std::fabs(plan.to.x - 305.75f) < 2.0f, "find_mantle finds the 80 cm ledge at the wall (target 305.75, 80)");
    SpecialMoveInput mi;
    mi.prev_position = wall_origin;
    mi.prev_velocity = wall_vel;
    mi.prev_yaw = 90.0f;
    mi.prev_flags = u16(proto::kFlagAlive | proto::kFlagOnGround);
    mi.prev_buttons = u16(proto::kButtonSprint);
    mi.position = wall_origin + Vec3{2.0f, 30.0f, 0.0f};
    mi.velocity = Vec3{0.0f, 500.0f, 0.0f};
    mi.flags = u16(proto::kFlagAlive | proto::kFlagMantling);
    mi.buttons = u16(proto::kButtonSprint);
    mi.now = 10.0;
    SpecialMoveState ms;
    check(check_special_move(ms, mi, def, mesh) == SpecialVerdict::Ok && ms.mantling, "honest mantle claim is accepted");
    SpecialMoveInput mc = mi;
    mc.prev_position = mi.position;
    mc.prev_velocity = mi.velocity;
    mc.prev_flags = mi.flags;
    mc.position = plan.to;
    mc.velocity = Vec3{200.0f, 0.0f, 0.0f};
    mc.now = 10.15;
    check(check_special_move(ms, mc, def, mesh) == SpecialVerdict::Ok, "honest mantle continuation on the path is accepted");
    mc.position = plan.to + Vec3{40.0f, 0.0f, 0.0f};   // 40 cm past the target
    mc.now = 10.20;
    check(check_special_move(ms, mc, def, mesh) == SpecialVerdict::FakeMantle, "a mantle packet 40 cm outside the path corridor is rejected");
    mc.position = plan.to;
    mc.now = 10.0 + kMantleSeconds + kMantleServerGrace + 0.05;
    check(check_special_move(ms, mc, def, mesh) == SpecialVerdict::FakeMantle, "a mantle held past its time limit is rejected");

    // Fake mantle with no ledge in front (open floor).
    {
        const eng::CollisionMesh flat = flat_world();
        SpecialMoveState st;
        SpecialMoveInput f = mi;
        f.prev_position = stand_on(flat, def, {0, 0, 0}).origin;
        f.prev_velocity = Vec3{600.0f, 0.0f, 0.0f};
        f.position = f.prev_position + Vec3{200.0f, 80.0f, 0.0f};   // trying to climb open air
        f.velocity = Vec3{0.0f, 500.0f, 0.0f};
        check(check_special_move(st, f, def, flat) == SpecialVerdict::FakeMantle, "a fake mantle on open floor (no ledge) is rejected");
    }
    // Fake mantle on a tall wall (120 cm) and with a crouched previous state.
    {
        const eng::CollisionMesh tall = ledge_world(120.0f);
        Vec3 v;
        MoveState at = run_to_wall(tall, def, 0.95f, v);
        SpecialMoveState st;
        SpecialMoveInput f = mi;
        f.prev_position = at.origin;
        f.prev_velocity = v;
        f.position = at.origin + Vec3{24.0f, 120.0f, 0.0f};
        check(check_special_move(st, f, def, tall) == SpecialVerdict::FakeMantle, "a fake mantle up a 120 cm wall is rejected");
        SpecialMoveState st2;
        SpecialMoveInput g = mi;
        g.prev_flags = u16(proto::kFlagAlive | proto::kFlagOnGround | proto::kFlagCrouched);
        check(check_special_move(st2, g, def, mesh) == SpecialVerdict::FakeMantle, "a mantle claimed from a crouched state is rejected");
        SpecialMoveState st3;
        SpecialMoveInput h = mi;
        h.buttons = u16(proto::kButtonSprint | proto::kButtonWalk);
        check(check_special_move(st3, h, def, mesh) == SpecialVerdict::FakeMantle, "a mantle claimed while walking is rejected");
    }

    // ---- Slide: honest claim, timeout, and false claims ----
    SpecialMoveInput si;
    si.prev_position = {0, 0, 0};
    si.prev_velocity = {0, 0, 672.0f};
    si.prev_yaw = 0.0f;
    si.prev_flags = u16(proto::kFlagAlive | proto::kFlagOnGround);
    si.prev_buttons = u16(proto::kButtonSprint);
    si.position = {0, 0, 20.0f};
    si.velocity = {0, 0, 888.0f};
    si.flags = u16(proto::kFlagAlive | proto::kFlagOnGround | proto::kFlagCrouched | proto::kFlagSliding);
    si.buttons = u16(proto::kButtonSprint);
    si.now = 20.0;
    SpecialMoveState ss;
    check(check_special_move(ss, si, def, mesh) == SpecialVerdict::Ok && ss.sliding && !ss.slide_ready, "honest slide claim from a grounded sprint is accepted");
    {
        SpecialMoveState sf;
        SpecialMoveInput ff = si;
        ff.prev_buttons = u16(proto::kButtonSprint | proto::kButtonFire);
        ff.buttons = u16(proto::kButtonSprint | proto::kButtonFire);
        check(check_special_move(sf, ff, def, mesh) == SpecialVerdict::Ok, "a slide can start while firing (firing is allowed while sliding)");
        SpecialMoveState sa;
        SpecialMoveInput fa = si;
        fa.prev_buttons = u16(proto::kButtonSprint | proto::kButtonAim);
        check(check_special_move(sa, fa, def, mesh) == SpecialVerdict::FakeSlide, "a slide claim while aiming is rejected (no ADS slide)");
    }
    SpecialMoveInput sc = si;
    sc.prev_position = si.position;
    sc.prev_velocity = si.velocity;
    sc.prev_flags = si.flags;
    sc.position = {0, 0, 280.0f};
    sc.now = 20.3;
    check(check_special_move(ss, sc, def, mesh) == SpecialVerdict::Ok, "honest slide continuation inside 0.65 s is accepted");
    sc.now = 20.0 + kSlideSeconds + kSlideServerGrace + 0.03;
    check(check_special_move(ss, sc, def, mesh) == SpecialVerdict::FakeSlide, "a slide held past its time limit is rejected");

    {   // Standing still, no prior Shift press, crouched, both flags, and over-speed.
        SpecialMoveState st;
        SpecialMoveInput f = si;
        f.prev_velocity = {0, 0, 0};
        check(check_special_move(st, f, def, mesh) == SpecialVerdict::FakeSlide, "a fake slide from a standstill is rejected");
        SpecialMoveState st2;
        SpecialMoveInput g = si;
        g.prev_buttons = 0;
        check(check_special_move(st2, g, def, mesh) == SpecialVerdict::FakeSlide, "a slide claim with no Shift held in the last packet is rejected");
        SpecialMoveState st3;
        SpecialMoveInput h = si;
        h.prev_flags = u16(proto::kFlagAlive | proto::kFlagOnGround | proto::kFlagCrouched);
        check(check_special_move(st3, h, def, mesh) == SpecialVerdict::FakeSlide, "a slide claim from a crouched state is rejected");
        SpecialMoveState st4;
        SpecialMoveInput j = si;
        j.flags = u16(si.flags | proto::kFlagMantling);
        check(check_special_move(st4, j, def, mesh) == SpecialVerdict::FakeSlide, "a packet claiming both slide and mantle is rejected");
        SpecialMoveState st5;
        SpecialMoveInput k = si;
        k.velocity = {0, 0, kSlideMaxSpeed + 100.0f};
        check(check_special_move(st5, k, def, mesh) == SpecialVerdict::FakeSlide, "a slide claim faster than the 1500 cm/s slide cap is rejected");
    }
    {   // One slide per sprint, enforced by the server too.
        SpecialMoveState st;
        check(check_special_move(st, si, def, mesh) == SpecialVerdict::Ok, "first slide of a sprint accepted");
        SpecialMoveInput end = si;
        end.prev_position = {0, 0, 280.0f};
        end.prev_velocity = si.velocity;
        end.prev_flags = si.flags;
        end.position = {0, 0, 500.0f};
        end.flags = u16(proto::kFlagAlive | proto::kFlagOnGround);
        end.buttons = u16(proto::kButtonSprint);
        end.now = 20.45;
        check(check_special_move(st, end, def, mesh) == SpecialVerdict::Ok && !st.sliding, "end of the slide accepted");
        SpecialMoveInput again = si;
        again.prev_position = end.position;
        again.prev_velocity = end.velocity;
        again.prev_flags = end.flags;
        again.prev_buttons = end.buttons;
        again.position = {0, 0, 520.0f};
        again.now = 20.55;
        check(check_special_move(st, again, def, mesh) == SpecialVerdict::FakeSlide, "a second slide in the same sprint (Shift never released) is rejected");
        SpecialMoveInput release = end;
        release.prev_position = again.position;
        release.prev_flags = end.flags;
        release.position = {0, 0, 530.0f};
        release.buttons = u16(proto::kButtonSprint | proto::kButtonWalk);
        release.now = 20.60;
        check(check_special_move(st, release, def, mesh) == SpecialVerdict::Ok && st.slide_ready, "releasing Shift/starting to walk restores the slide credit");
        SpecialMoveInput second = again;
        second.prev_position = release.position;
        second.prev_velocity = si.velocity;
        second.prev_flags = u16(proto::kFlagAlive | proto::kFlagOnGround);
        second.prev_buttons = u16(proto::kButtonSprint);
        second.position = {0, 0, 550.0f};
        second.now = 20.75;
        check(check_special_move(st, second, def, mesh) == SpecialVerdict::Ok && st.sliding, "a new slide after the credit reset is accepted");
    }
}

static void test_jump_and_landing(const eng::CollisionMesh& flat) {
    std::printf("Jump and landing (same height, snappier airtime, light camera dip spring):\n");
    const MovementDef def;
    const float dt = 1.0f / 64.0f, scale = 0.95f;
    MoveState s = stand_on(flat, def, {0, 0, -2500});
    MoveCmd c;
    c.forward = 1.0f;
    for (int k = 0; k < 64; ++k) simulate_move(s, c, dt, def, flat, scale);
    const float ground = s.origin.y;
    c.buttons = proto::kButtonJump;
    float apex = 0.0f, airtime = 0.0f;
    bool landed = false;
    float land_recover = 0.0f;
    for (int k = 0; k < 200; ++k) {
        const bool was_ground = s.on_ground;
        MoveEvents ev = simulate_move(s, c, dt, def, flat, scale);
        c.buttons = 0;
        if (!was_ground || k == 0) {
            if (!s.on_ground || ev.jumped) airtime += dt;
        }
        apex = std::max(apex, s.origin.y - ground);
        if (!was_ground && s.on_ground) {
            landed = true;
            land_recover = s.land_recover;
            break;
        }
    }
    const float old_apex = 688.0f * 688.0f / (2.0f * 2000.0f);
    std::printf("    jump apex %.2f cm (old %.2f cm, change %+.2f cm), 64 Hz airtime %.3f s (old %.3f s), landing slow %.2f s\n", double(apex), double(old_apex),
                double(apex - old_apex), double(airtime), double(43.0f * dt), double(land_recover));
    check(std::fabs(apex - 118.5f) < 0.8f && std::fabs(apex - old_apex) < 0.6f, "jump apex is unchanged within 0.6 cm (118.5 cm, was 118.3 cm)");
    check(landed && airtime > 0.625f && airtime < 0.655f, "jump airtime is 0.641 s at 64 Hz (was 0.672 s): slightly crisper without changing height");
    check(std::fabs(land_recover - kLandRecoverSeconds) < 0.02f, "landing still starts the 0.18 s recovery slow");

    // Camera landing dip spring (same numbers as GameWorld.cpp and Movement.hpp).
    auto peak_dip = [&](float hit_speed) {
        float x = 0.0f, v = -std::min(kLandDipImpulseCap, std::max(0.0f, hit_speed) * kLandDipImpulse);
        float lo = 0.0f;
        for (int k = 0; k < 160; ++k) {
            v += (-kLandDipStiffness * x - kLandDipDamping * v) * dt;
            x += v * dt;
            lo = std::min(lo, x);
        }
        return lo;
    };
    const float dip_jump = peak_dip(def.jump_speed);
    const float dip_wide = peak_dip(1600.0f);
    std::printf("    camera dip: jump landing %.2f cm, fastest fall %.2f cm\n", double(dip_jump), double(dip_wide));
    check(dip_jump < -1.2f && dip_jump > -1.8f, "a normal jump landing has a light camera dip (about 1.5 cm)");
    check(dip_wide > -2.6f && dip_wide < dip_jump, "the camera dip is capped (about 2.3 cm at the fastest landing)");
}

static void test_phase0_moves() {
    std::printf("Phase 0 moves (prone 1.0 m/s and get up, wall jump once per wall, sprint hurdle):\n");
    const MovementDef def;
    const float dt = 1.0f / 64.0f, scale = 0.95f;
    const eng::CollisionMesh flat = flat_world();
    const eng::CollisionMesh wall = ledge_world(500.0f, 40.0f);
    const eng::CollisionMesh low = ledge_world(60.0f);
    {
        MoveState s = stand_on(flat, def, {0, 0, -2500});
        MoveCmd c;
        c.forward = 1.0f;
        simulate_move(s, c, dt, def, flat, scale);
        c.buttons = proto::kButtonProne;
        simulate_move(s, c, dt, def, flat, scale);
        c.buttons = 0;
        for (int k = 0; k < 80; ++k) simulate_move(s, c, dt, def, flat, scale);
        const float eye_prone = eye_height(def, s.duck_amount, s.tuck_amount, s.slide_amount, s.prone_amount);
        std::printf("    prone: speed %.1f cm/s, eye %.1f cm, hull %.1f cm\n", double(flat_speed(s.velocity)), double(eye_prone),
                    double(hull_height(def, s.ducked, s.tucked)));
        check(s.prone && std::fabs(flat_speed(s.velocity) - kProneSpeed) < 2.0f, "prone moves at 1.0 m/s (100 cm/s)");
        check(std::fabs(eye_prone - kProneEye) < 0.6f, "prone eye settles at 45 cm");
        check(std::fabs(hull_height(def, s.ducked, s.tucked) - def.crouch_height) < 0.01f, "prone keeps the crouch hull (no smaller hitbox)");
        c.buttons = proto::kButtonProne;
        simulate_move(s, c, dt, def, flat, scale);
        c.buttons = 0;
        for (int k = 0; k < 80; ++k) simulate_move(s, c, dt, def, flat, scale);
        const float eye_up = eye_height(def, s.duck_amount, s.tuck_amount, s.slide_amount, s.prone_amount);
        check(!s.prone && !s.ducked && std::fabs(eye_up - def.stand_eye) < 0.6f, "prone again gets up and the eye returns to standing");
    }
    {
        MoveState s = stand_on(wall, def, {270, 0, 0});
        s.origin = {280, 90, 0};
        s.velocity = {0, 0, 0};
        s.on_ground = false;
        s.ducked = s.tucked = false;
        MoveCmd c;
        c.yaw = 90.0f;
        c.forward = 1.0f;
        c.buttons = proto::kButtonJump;
        const MoveEvents ev = simulate_move(s, c, dt, def, wall, scale);
        std::printf("    wall jump: jumped %s, velocity (%.0f, %.0f, %.0f), wall_jumped %s\n", ev.wall_jumped ? "yes" : "no",
                    double(s.velocity.x), double(s.velocity.y), double(s.velocity.z), s.wall_jumped ? "yes" : "no");
        check(ev.wall_jumped && s.wall_jumped && s.velocity.x < -150.0f && s.velocity.y > 300.0f, "wall jump pushes off the wall and up");
        c.buttons = 0;
        simulate_move(s, c, dt, def, wall, scale);
        c.buttons = proto::kButtonJump;
        const MoveEvents ev2 = simulate_move(s, c, dt, def, wall, scale);
        check(!ev2.wall_jumped, "a second wall jump in the same airtime is refused (one per wall)");
        c.buttons = 0;
        bool landed = false;
        for (int k = 0; k < 300 && !landed; ++k) { simulate_move(s, c, dt, def, wall, scale); landed = s.on_ground; }
        check(landed && !s.wall_jumped, "landing clears the wall jump so the next wall can be used");
    }
    {
        MoveState s = stand_on(low, def, {230, 0, 0});
        MoveCmd c;
        c.yaw = 90.0f;
        c.forward = 1.0f;
        c.buttons = u16(proto::kButtonSprint | proto::kButtonJump);
        const MoveEvents ev = simulate_move(s, c, dt, def, low, scale);
        const bool started = ev.hurdled && s.mantling && s.hurdling;
        float dur = dt;
        c.buttons = proto::kButtonSprint;
        bool overlap = false;
        while (s.mantling && dur < 2.0f) {
            simulate_move(s, c, dt, def, low, scale);
            if (low.box_overlaps(hull_center(def, s.origin, false), hull_half_extents(def, false))) overlap = true;
            dur += dt;
        }
        std::printf("    hurdle: started %s, %.3f s, ends (%.1f, %.1f), overlap %s\n", started ? "yes" : "no", double(dur),
                    double(s.origin.x), double(s.origin.y), overlap ? "YES" : "no");
        check(started, "jump while sprinting at low cover starts a hurdle");
        check(dur > kHurdleSeconds - 0.06f && dur < kHurdleSeconds + 0.08f, "hurdle clears low cover in about 0.28 s");
        check(!overlap && s.on_ground && std::fabs(s.origin.y - 60.0f) < 0.6f && !s.mantling, "hurdle ends standing on top of the low cover without clipping");
    }
}

int main() {
    std::printf("Frontborne movement self-test (Round 17: slide, mantle, tactical sprint, jump feel)\n\n");
    const eng::CollisionMesh flat = flat_world();
    const eng::CollisionMesh wall = ledge_world(500.0f, 40.0f);
    std::printf("Flat test world: %zu collision triangles\n\n", flat.triangle_count());
    test_hulls_and_crouch(flat);
    std::printf("\n");
    test_tac_sprint(flat);
    std::printf("\n");
    test_slide(flat, wall);
    std::printf("\n");
    test_mantle();
    std::printf("\n");
    test_authority();
    std::printf("\n");
    test_jump_and_landing(flat);
    std::printf("\n");
    test_phase0_moves();
    std::printf("\nResult: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
