// Headless self-test of the server-authoritative frag grenade (patches 1700-1739): the real
// server rules in Server/Source/Match.cpp with a fake ServerMap (a floor and a wall mesh), no
// sockets, no client data. Built and run on Linux with g++:
//   g++ -std=c++23 -O2 -IShared -IServer/Source -Ivendor/SFSDK/include game/fork/grenade_selftest.cpp \
//       Server/Source/{Accounts,Bots,Content,Maps,Match,Modes,Server,Shop,Social,Staff,TvasLink}.cpp \
//       Shared/... (the server core's sources) -o grenade_selftest
// See the check report for the exact link line used.
#include "Game/Frag.hpp"
#include "Match.hpp"

#include <cmath>
#include <cstdio>
#include <memory>

using namespace lsf;
using namespace lsf::proto;
using namespace lsfs;

static int g_failed = 0;
static int g_checks = 0;
#define CHECK(cond)                                                          \
    do {                                                                     \
        ++g_checks;                                                          \
        if (!(cond)) {                                                       \
            ++g_failed;                                                      \
            std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);      \
        }                                                                    \
    } while (0)
#define NEAR(a, b, eps) CHECK(std::fabs(float(a) - float(b)) <= float(eps))

// A fake world: a 40 m floor at y = 0, bounds around it, and optionally a 4 m tall wall at x = 150.
static std::shared_ptr<ServerMap> fake_map(bool wall, Mission mission = Mission::Elimination) {
    auto m = std::make_shared<ServerMap>();
    std::vector<Vec3> v = {
        {-2000, 0, -2000}, {2000, 0, -2000}, {2000, 0, 2000}, {-2000, 0, 2000},   // floor
    };
    std::vector<u32> idx = {0, 1, 2, 0, 2, 3};
    if (wall) {
        const u32 b = u32(v.size());
        v.insert(v.end(), {{150, 0, -400}, {150, 0, 400}, {150, 400, 400}, {150, 400, -400}});
        idx.insert(idx.end(), {b, b + 1, b + 2, b, b + 2, b + 3});
    }
    m->collision.build(v, idx);
    m->bounds.min = {-2000, -100, -2000};
    m->bounds.max = {2000, 1000, 2000};
    m->rules.mission = mission;
    return m;
}

static void make_room(Room& room, Mode mode, const char* map = "test") {
    room.settings = RoomSettings{};
    room.settings.mode = mode;
    room.settings.map = map;
    room.settings.bots = 0;
    room.settings.goal = 0;
}

template <class T>
static void send(Match& m, u32 id, const T& msg, double now) {
    const std::vector<u8> data = encode(msg);
    m.on_message(id, data, now);
}

int main() {
    // ── Shared numbers (Game/Frag.hpp) ───────────────────────────────────────
    CHECK(frag::kFuse == 3.0f);
    CHECK(frag::kRadius == 550.0f);
    CHECK(frag::kDamageMax == 120 && frag::kDamageMin == 20);
    CHECK(frag::damage_at(0.0f) == 120);
    CHECK(frag::damage_at(550.0f) == 20);
    CHECK(frag::damage_at(550.1f) == 0);
    CHECK(frag::damage_at(100.0f) > frag::damage_at(300.0f));
    CHECK(frag::damage_at(300.0f) > frag::damage_at(500.0f));
    CHECK(frag::damage_at(-1.0f) == 0);
    NEAR(frag::fuse_left(0.0f), 3.0f, 1e-6f);
    NEAR(frag::fuse_left(0.5f), 2.5f, 1e-6f);
    NEAR(frag::fuse_left(9.0f), 0.0f, 1e-6f);
    CHECK(frag::kMaxLive == 16 && frag::kMaxPerPlayer == 2);
    NEAR(frag::kThrowCooldown, 0.5f, 1e-6f);
    const Vec3 tv = frag::throw_velocity({0, 0, 1});
    NEAR(tv.x, 0.0f, 1e-4f);
    NEAR(tv.y, 150.0f, 1e-4f);
    NEAR(tv.z, 1150.0f, 1e-4f);
    // A bounce changes velocity: down onto the floor, the normal velocity comes back up.
    {
        frag::State s;
        s.pos = {0, 30, 0};
        s.vel = {0, -400, 0};
        bool bounced = false;
        bool any = false;
        for (int i = 0; i < 120 && !bounced; ++i)
            any = frag::step(s, frag::kStep, [](const Vec3& from, const Vec3& to, Vec3& hit, Vec3& normal) {
                if (to.y > 0.0f) return false;
                hit = {to.x, 0, to.z};
                normal = {0, 1, 0};
                return true;
            }, &bounced);
        CHECK(any);
        CHECK(bounced);
        CHECK(s.vel.y > 0.0f);   // bounced up, no longer falling
    }

    // ── Throw, cook, bounce and fuse end (real Match, fake floor) ────────────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        const u32 blue = match.test_add_player(Team::Blue);
        match.test_place(red, {0, 0, 0}, 0, 0);
        match.test_place(blue, {0, 0, 1600}, 0, 0);
        match.test_start(0.0);
        CHECK(match.test_frags(red) == 1);   // every life starts with one
        CHECK(match.test_health(red) == 100);

        // Release without starting a cook does nothing.
        send(match, red, FragAction{1}, 3.0);
        CHECK(match.test_live_frags() == 0);
        CHECK(match.test_frags(red) == 1);

        // Start cooking, hold 0.5 s, release: one frag leaves the hand, fuse is 2.5 s.
        send(match, red, FragAction{0}, 3.0);
        send(match, red, FragAction{1}, 3.5);
        CHECK(match.test_frags(red) == 0);
        CHECK(match.test_live_frags() == 1);
        Vec3 pos{}, vel{};
        float fuse = 0.0f;
        CHECK(match.test_frag_state(red, pos, vel, fuse));
        NEAR(fuse, 2.5f, 0.02f);
        CHECK(fuse < frag::kFuse - 0.4f);   // cooking shortened it

        // A second throw with no grenade left is rejected.
        send(match, red, FragAction{0}, 4.1);
        send(match, red, FragAction{1}, 4.2);
        CHECK(match.test_live_frags() == 1);
        CHECK(match.test_frags(red) == 0);

        // Fly the server's fixed step: it bounces off the fake floor and goes off at fuse end.
        bool bounced = false, falling = false;
        float prev_vy = 0.0f;
        for (double t = 3.55; t <= 6.2 && match.test_live_frags() > 0; t += 0.05) {
            match.tick(t);
            if (match.test_frag_state(red, pos, vel, fuse)) {
                if (vel.y < -80.0f) falling = true;
                if (falling && prev_vy < -80.0f && vel.y > 10.0f) bounced = true;
                prev_vy = vel.y;
            }
        }
        CHECK(falling);
        CHECK(bounced);                       // bounce changed velocity
        CHECK(match.test_live_frags() == 0);  // exploded at the fuse's end
    }

    // ── Falloff, near miss and self damage (fake floor) ──────────────────────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        const u32 near_b = match.test_add_player(Team::Blue);
        const u32 far_b = match.test_add_player(Team::Blue);
        const u32 miss = match.test_add_player(Team::Blue);
        match.test_place(red, {120, 0, 0}, 0, 0);
        match.test_place(near_b, {250, 0, 0}, 0, 0);
        match.test_place(far_b, {450, 0, 0}, 0, 0);
        match.test_place(miss, {700, 0, 0}, 0, 0);
        match.test_start(0.0);
        match.test_explode(red, {0, 100, 0}, 3.0);
        const int loss_near = 100 - match.test_health(near_b);
        const int loss_far = 100 - match.test_health(far_b);
        CHECK(loss_near > loss_far);   // damage falls off with distance
        CHECK(loss_far > 0);
        CHECK(match.test_health(miss) == 100);   // outside 5.5 m: nothing
        CHECK(match.test_health(red) < 100);     // the thrower hurts himself
    }

    // ── A wall blocks the blast (fake floor + wall at x = 150) ───────────────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(true));
        const u32 red = match.test_add_player(Team::Red);
        const u32 blue = match.test_add_player(Team::Blue);
        match.test_place(red, {-1000, 0, 0}, 0, 0);
        match.test_place(blue, {300, 0, 0}, 0, 0);
        match.test_start(0.0);
        match.test_explode(red, {0, 100, 0}, 3.0);
        CHECK(match.test_health(blue) == 100);
    }

    // ── Kill credit, score and the kill flag's grenade path ──────────────────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        const u32 blue = match.test_add_player(Team::Blue);
        match.test_place(red, {-1000, 0, 0}, 0, 0);
        match.test_place(blue, {0, 0, 0}, 0, 0);
        match.test_start(0.0);
        match.test_explode(red, {0, 100, 30}, 3.0);
        CHECK(match.test_health(blue) <= 0);
        CHECK(match.test_kills(red) == 1);
        CHECK(match.test_score(red) >= 3);   // kill + grenade kill points
    }

    // ── S&D freeze time: no damage, planted bomb untouched; live after it ────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamBattle);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false, Mission::Blast));
        const u32 red = match.test_add_player(Team::Red);
        const u32 blue = match.test_add_player(Team::Blue);
        match.test_place(red, {-1000, 0, 0}, 0, 0);
        match.test_place(blue, {0, 0, 0}, 0, 0);
        match.test_start(0.0);
        match.test_plant_bomb({0, 0, 60});
        CHECK(match.test_bombs() == 1);
        match.test_explode(red, {0, 100, 30}, 0.5);   // freeze
        CHECK(match.test_health(blue) == 100);
        CHECK(match.test_health(red) == 100);
        CHECK(match.test_bombs() == 1);               // bomb not destroyed
        match.test_explode(red, {0, 100, 30}, 2.5);   // freeze over
        CHECK(match.test_health(blue) < 100);
        CHECK(match.test_bombs() == 1);
    }

    // ── Post-match: no damage and throws ignored ─────────────────────────────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        const u32 blue = match.test_add_player(Team::Blue);
        match.test_place(red, {-1000, 0, 0}, 0, 0);
        match.test_place(blue, {0, 0, 0}, 0, 0);
        match.test_start(0.0);
        match.test_finish(1.0);
        match.test_explode(red, {0, 100, 30}, 3.0);
        CHECK(match.test_health(blue) == 100);
        send(match, red, FragAction{0}, 3.0);
        send(match, red, FragAction{1}, 3.1);
        CHECK(match.test_live_frags() == 0);
        CHECK(match.test_frags(red) == 1);
    }

    // ── Downed cannot throw; cooldown; fuse in hand explodes on the thrower ──
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        const u32 blue = match.test_add_player(Team::Blue);
        match.test_place(red, {0, 0, 0}, 0, 0);
        match.test_place(blue, {0, 0, 1600}, 0, 0);
        match.test_start(0.0);

        match.test_set_downed(red, true);   // BR-style downed state
        send(match, red, FragAction{0}, 3.0);
        send(match, red, FragAction{1}, 3.1);
        CHECK(match.test_live_frags() == 0);
        CHECK(match.test_frags(red) == 1);
        match.test_set_downed(red, false);

        // Faster than the 0.5 s cooldown: rejected, the second frag stays in hand.
        match.test_set_frags(red, 2);
        send(match, red, FragAction{0}, 4.0);
        send(match, red, FragAction{1}, 4.1);
        CHECK(match.test_live_frags() == 1);
        CHECK(match.test_frags(red) == 1);
        send(match, red, FragAction{0}, 4.2);
        send(match, red, FragAction{1}, 4.3);
        CHECK(match.test_live_frags() == 1);
        CHECK(match.test_frags(red) == 1);

        // Held past 3.0 s: it goes off in hand, the thrower is hurt and the frag is spent.
        send(match, red, FragAction{0}, 20.0);
        send(match, red, FragAction{1}, 23.1);
        CHECK(match.test_frags(red) == 0);
        CHECK(match.test_health(red) < 100);
    }

    std::printf("%d checks, %d failed\n", g_checks, g_failed);
    return g_failed ? 1 : 0;
}
