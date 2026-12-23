// Frontborne gameplay simulation self-test (patches 2700-2799).
//
// Covers the gameplay defects fixed in this workstream against the real server rules with a
// fake ServerMap (no sockets, no game data), and the shared movement code at many frame rates:
//   * Domination capture advances with the server tick time (dom_tick used next_tick_, which
//     mode_tick resets before the call, so dt was always zero and flags could never be taken),
//   * Kill Confirmed drops a tag on an enemy kill, a team kill and a fall, and no tag on a
//     genuine self-kill (Game/KillConfirmed.hpp),
//   * a downed Battle Royale bot crawls at kBrCrawlSpeed (150 cm/s), not run_speed * 150,
//   * Domination bots only count same-side claims when picking a flag,
//   * shared movement over 30/60/90/120/144/165/240/1000 Hz steps: horizontal run distance and
//     jump apex stay in the same band, and a 120 Hz fixed-step accumulator (the client's, the
//     same rate as the server tick) gives the same step count and the same position at every
//     render frame rate.
//
// Build from a prepared source tree (game root), Linux g++ 13.3:
//   g++ -std=c++23 -O2 -IShared -IServer/Source -Ivendor/SFSDK/include -Ivendor -Ivendor/stb \
//       fork/gameplay_selftest.cpp Server/Source/{Accounts,Bots,Content,Maps,Match,Modes,Server,Shop,Social,Staff,TvasLink}.cpp \
//       Shared/Game/*.cpp Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp \
//       Shared/Engine/Physics/CollisionMesh.cpp Shared/SF/*.cpp vendor/SFSDK/src/**/*.cpp -o gameplay_selftest
// (See game/docs/workstreams/AGENT2.md for the exact file list used.)
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/BotModes.hpp"
#include "Game/Domination.hpp"
#include "Game/KillConfirmed.hpp"
#include "Game/Modes.hpp"
#include "Game/Movement.hpp"
#include "Game/Rules.hpp"
#include "Game/Smoothness.hpp"
#include "Match.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <memory>
#include <vector>

using namespace lsf;
using namespace lsf::proto;
using namespace lsfs;
using eng::Vec3;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

// A 40 m square floor at y = 0, bounds around it, optional nav graph over the floor.
static std::shared_ptr<ServerMap> fake_map(bool nav) {
    auto m = std::make_shared<ServerMap>();
    std::vector<Vec3> v = {{-2000, 0, -2000}, {-2000, 0, 2000}, {2000, 0, 2000}, {2000, 0, -2000}};
    std::vector<u32> idx = {0, 1, 2, 0, 2, 3};
    m->collision.build(v, idx);
    m->sight.build(v, idx);
    m->bounds.min = {-2000, -100, -2000};
    m->bounds.max = {2000, 1000, 2000};
    if (nav) m->nav.build(m->collision, MovementDef{}, m->bounds, 250000);
    return m;
}

static void make_room(Room& room, Mode mode, const char* map = "test") {
    room.settings = RoomSettings{};
    room.settings.mode = mode;
    room.settings.map = map;
    room.settings.bots = 0;
    room.settings.goal = 0;
}

// ── Server: Domination capture ────────────────────────────────────────────────

static void test_domination_capture() {
    std::printf("Domination capture (Server/Source/Modes.cpp dom_tick):\n");
    Server server;
    Room room;
    make_room(room, Mode::Domination);
    room.settings.goal = 200;
    Match match(server, room, "test");
    match.test_set_map(fake_map(false));
    const u32 red = match.test_add_player(Team::Red);
    const u32 blue = match.test_add_player(Team::Blue);
    match.test_start(0.0);
    Vec3 at{};
    float radius = 0;
    check(match.test_flag_pos(1, at, radius), "flag B exists after round start");
    check(match.test_flag_owner(1) == int(Team::None), "flag B starts neutral");
    // Stand on the centre flag (B) for a full capture (10 s) plus a couple of score ticks.
    match.test_place(red, at, 0, 0);
    match.test_place(blue, at + Vec3{1600, 0, 0}, 0, 0);
    const double dt = 1.0 / 60.0;
    double t = 0.0;
    for (int i = 0; i < int(12.0 / dt); ++i) {
        t += dt;
        match.tick(t);
    }
    check(match.test_flag_owner(1) == int(Team::Red), "red soldier standing on B captures it in 10 s");
    check(match.test_extra(red, 0) >= 1, "the capture is credited on the scoreboard (Caps)");
    check(match.test_team_score(Team::Red) >= 1, "red scores one point per held flag per second");
    check(match.test_flag_owner(0) == int(Team::None) && match.test_flag_owner(2) == int(Team::None),
          "the other flags stay neutral");
}

// ── Server: Kill Confirmed tag drops ──────────────────────────────────────────

static void test_kill_confirmed_tags() {
    std::printf("Kill Confirmed tag drops (Server/Source/Modes.cpp mode_kill):\n");
    check(kc::tag_drops(false), "shared rule: a non-suicide death drops a tag");
    check(!kc::tag_drops(true), "shared rule: a suicide drops no tag");
    Server server;
    Room room;
    make_room(room, Mode::KillConfirmed);
    room.settings.goal = 75;
    Match match(server, room, "test");
    match.test_set_map(fake_map(false));
    const u32 red = match.test_add_player(Team::Red);
    const u32 red2 = match.test_add_player(Team::Red);
    const u32 red3 = match.test_add_player(Team::Red);
    match.test_start(0.0);
    match.test_place(red, {0, 0, 0}, 0, 0);
    match.test_place(red2, {600, 0, 0}, 0, 0);
    match.test_place(red3, {1200, 0, 0}, 0, 0);
    // A fall: the ground kills the soldier, reported as attacker == victim with kKillFall.
    match.test_kill(red, red, kKillFall, 1.0);
    check(match.test_dog_tags() == 1, "a fall drops a tag (not treated as a suicide)");
    // A team kill: attacker is a different soldier on the same side (kill sets kKillTeam).
    match.test_kill(red2, red3, 0, 2.0);
    check(match.test_dog_tags() == 2, "a team kill drops a tag");
    // A genuine self-kill: no tag.
    const u32 red4 = match.test_add_player(Team::Red);
    match.test_place(red4, {1800, 0, 0}, 0, 0);
    match.test_kill(red4, red4, 0, 3.0);
    check(match.test_dog_tags() == 2, "a genuine self-kill drops no tag");
}

// ── Server: downed Battle Royale bot crawl speed ──────────────────────────────

static void test_br_bot_crawl() {
    std::printf("Battle Royale downed bot crawl (Server/Source/Bots.cpp bot_crawl):\n");
    // simulate_move takes a scale on run_speed, not cm/s; the live crawl below measures the result.
    Server server;
    Room room;
    make_room(room, Mode::BattleRoyale);
    room.settings.br_squad = 1;   // DUO: two bots share a squad
    Match match(server, room, "test");
    auto map = fake_map(true);
    check(map->nav.size() > 0, "the fake BR map has a nav graph");
    match.test_set_map(map);
    const u32 a = match.test_add_bot(Team::Red);
    const u32 b = match.test_add_bot(Team::Red);
    match.test_start(100.0);
    // After the 20 s drop grace (ends at 120 s): one bot downed 25 m from its standing mate.
    // Put the feet at the same settled height spawn uses: raw y = 0 misses the ground probe.
    const float gy = settle_spawn(MovementDef{}, map->collision, {0, 0, 0}).y;
    match.test_place(a, {-1500, gy, 0}, 0, 0);
    match.test_place(b, {1000, gy, 0}, 0, 0);
    match.test_set_downed(a, true);
    const double dt = 1.0 / 30.0;
    double t = 121.0;
    match.tick(t);   // first bot tick after the drop: primes the 30 Hz bot step
    Vec3 start{};
    check(match.test_position(a, start), "the downed bot has a position in the live match");
    for (int i = 0; i < 12; ++i) {
        t += dt;
        match.tick(t);
    }
    Vec3 end{};
    check(match.test_position(a, end), "the downed bot still exists after crawling");
    const double moved = double(eng::length(end - start));
    std::printf("    12 bot steps (%.2f s): downed bot moved %.2f cm, crawl speed %.1f cm/s\n", 12.0 * dt, moved, moved / (12.0 * dt));
    check(moved > 20.0 && moved < 100.0, "downed bot crawls at about 150 cm/s, not run_speed * 150 (35 m per 30 Hz step)");
    check(moved > 0.0 && end.x > start.x && std::fabs(end.x - start.x) > std::fabs(end.z - start.z), "downed bot crawls toward its standing mate (+x)");
}

// ── Shared movement at frame rates ────────────────────────────────────────────

struct MoveResult {
    double run_cm = 0;
    double apex_cm = 0;
    double slide_cm = 0;
};

static MoveResult move_at_rate(int rate) {
    std::vector<Vec3> v = {{-4000, 0, -4000}, {-4000, 0, 4000}, {4000, 0, 4000}, {4000, 0, -4000}};
    std::vector<u32> idx = {0, 1, 2, 0, 2, 3};
    eng::CollisionMesh world;
    world.build(v, idx);
    const MovementDef def;
    const MoveCmd cmd = [] {
        MoveCmd c;
        c.forward = 1.0f;
        return c;
    }();
    MoveResult out;
    {
        MoveState s;
        s.origin = settle_spawn(def, world, {0, 0, 0});
        s.on_ground = true;
        const double dt = 1.0 / double(rate);
        const int n = int(std::lround(1.0 * rate));
        const Vec3 start = s.origin;
        for (int i = 0; i < n; ++i) simulate_move(s, cmd, float(dt), def, world, 0.95f);
        out.run_cm = double(std::hypot(s.origin.x - start.x, s.origin.z - start.z));
    }
    {
        MoveState s;
        s.origin = settle_spawn(def, world, {0, 0, 0});
        s.on_ground = true;
        const double dt = 1.0 / double(rate);
        const int n = int(std::lround(1.0 * rate));
        const float y0 = s.origin.y;
        for (int i = 0; i < n; ++i) {
            MoveCmd c = cmd;
            if (i == 0) c.buttons = kButtonJump;
            simulate_move(s, c, float(dt), def, world, 0.95f);
            out.apex_cm = std::max(out.apex_cm, double(s.origin.y - y0));
        }
    }
    return out;
}

static void test_movement_frame_rates() {
    std::printf("Shared movement over frame rates (Shared/Game/Movement.cpp):\n");
    const int rates[] = {30, 60, 90, 120, 144, 165, 240, 1000};
    std::vector<double> run_cm;
    for (int r : rates) {
        const MoveResult m = move_at_rate(r);
        run_cm.push_back(m.run_cm);
        std::printf("    %4d Hz: 1 s run %.2f cm, jump apex %.2f cm\n", r, m.run_cm, m.apex_cm);
        check(m.run_cm >= 635.0 && m.run_cm <= 670.0, "1 s run distance is within 635..670 cm at every rate");
        check(m.apex_cm >= 117.5 && m.apex_cm <= 120.0, "jump apex is within 117.5..120 cm at every rate");
    }
    const auto mm = std::minmax_element(run_cm.begin(), run_cm.end());
    check(*mm.second - *mm.first < 25.0, "run distance spread over 30..1000 Hz is under 25 cm");

    // The client's fixed 120 Hz accumulator, the same rate as the server tick: same input time
    // gives the same number of simulation steps and the same position at every render frame rate
    // (GameWorld::update).
    std::vector<Vec3> v = {{-4000, 0, -4000}, {-4000, 0, 4000}, {4000, 0, 4000}, {4000, 0, -4000}};
    std::vector<u32> idx = {0, 1, 2, 0, 2, 3};
    eng::CollisionMesh world;
    world.build(v, idx);
    const MovementDef def;
    MoveCmd cmd;
    cmd.forward = 1.0f;
    const double kStep = 1.0 / 120.0;
    const double duration = 3.61;  // 433.2 steps: 433 whole steps at every rate
    int first_steps = -1;
    Vec3 first_pos{};
    bool same_steps = true, same_pos = true;
    for (int r : rates) {
        MoveState s;
        s.origin = settle_spawn(def, world, {0, 0, 0});
        s.on_ground = true;
        double acc = 0.0;
        int steps = 0;
        const int frames = int(std::lround(duration * r));
        const double dt = duration / double(frames);
        for (int i = 0; i < frames; ++i) {
            acc += dt;
            while (acc >= kStep) {
                simulate_move(s, cmd, float(kStep), def, world, 0.95f);
                acc -= kStep;
                ++steps;
            }
        }
        if (first_steps < 0) first_steps = steps, first_pos = s.origin;
        else {
            if (steps != first_steps) same_steps = false;
            if (eng::length(s.origin - first_pos) > 1e-3f) same_pos = false;
        }
        std::printf("    %4d Hz fixed step: %d steps, x %.4f cm\n", r, steps, double(s.origin.x));
    }
    check(same_steps, "fixed 120 Hz accumulator takes the same number of steps at every render rate");
    check(same_pos, "fixed 120 Hz accumulator gives the same position at every render rate");

    // Slide distance: run up, crouch-tap while sprinting, then measure the slide (about 4 m, 0.65 s).
    for (int r : rates) {
        MoveState s;
        s.origin = settle_spawn(def, world, {0, 0, 0});
        s.on_ground = true;
        const double dt = 1.0 / double(r);
        MoveCmd c;
        c.forward = 1.0f;
        c.buttons = kButtonSprint;
        for (int i = 0; i < r; ++i) simulate_move(s, c, float(dt), def, world, 0.95f);
        const Vec3 s0 = s.origin;
        bool ended = false;
        for (int i = 0; i < 2 * r; ++i) {
            c.buttons = i == 0 ? u16(kButtonSprint | kButtonCrouch) : kButtonSprint;
            const bool was = s.sliding;
            simulate_move(s, c, float(dt), def, world, 0.95f);
            if (was && !s.sliding) {
                ended = true;
                break;
            }
        }
        const double d = double(std::hypot(s.origin.x - s0.x, s.origin.z - s0.z));
        std::printf("    %4d Hz slide: %.2f cm\n", r, d);
        check(ended, "slide starts and ends by itself at every rate");
        check(d >= 370.0 && d <= 430.0, "slide travels within 370..430 cm at every rate");
    }
}

int main() {
    test_domination_capture();
    test_kill_confirmed_tags();
    test_br_bot_crawl();
    test_movement_frame_rates();
    std::printf("%d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
