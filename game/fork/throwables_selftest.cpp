// Headless self-test of the smoke grenade and the flashbang (throwables round 2, patches
// 2140-2179): the real server rules in Server/Source/Match.cpp with a fake ServerMap (a floor and
// optionally a wall mesh), no sockets, no client data. Built and run on Linux with g++:
//   g++ -std=c++23 -O2 -IShared -IServer/Source -Ivendor/SFSDK/include fork/throwables_selftest.cpp \
//       Server/Source/{Accounts,Bots,Content,Maps,Match,Modes,Server,Shop,Social,Staff,TvasLink}.cpp \
//       Shared/Game/*.cpp Shared/Engine/... -o throwables_selftest
#include "Game/Throwables.hpp"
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
    // ── Shared numbers (Game/Throwables.hpp) ─────────────────────────────────
    CHECK(thrown::kSmokeFuse == 1.6f);
    CHECK(thrown::kSmokeRadius == 475.0f);
    CHECK(thrown::kSmokeGrow == 1.5f);
    CHECK(thrown::kSmokeLife == 15.0f);
    CHECK(thrown::kFlashFuse == 1.6f);
    CHECK(thrown::kFlashFullDist == 300.0f && thrown::kFlashMaxDist == 900.0f);
    CHECK(thrown::kFlashMaxBlind == 2.5f);
    CHECK(thrown::kMaxLive == 16 && thrown::kMaxPerPlayer == 2 && thrown::kCooldown == 0.5f);
    CHECK(thrown::kCarry == 1);
    NEAR(thrown::smoke_radius(0.0f), 0.0f, 1e-4f);
    NEAR(thrown::smoke_radius(0.75f), 237.5f, 1e-3f);
    NEAR(thrown::smoke_radius(1.5f), 475.0f, 1e-3f);
    NEAR(thrown::smoke_radius(9.0f), 475.0f, 1e-3f);
    // A segment through the sphere is blocked; one around it is not.
    CHECK(thrown::smoke_blocks({-600, 120, 0}, {600, 120, 0}, {0, 120, 0}, 2.0f));
    CHECK(!thrown::smoke_blocks({-600, 1000, 0}, {600, 1000, 0}, {0, 120, 0}, 2.0f));
    CHECK(!thrown::smoke_blocks({-600, 120, 520}, {600, 120, 520}, {0, 120, 0}, 2.0f));
    // Still growing: a segment near the rim is clear before full radius, blocked after.
    CHECK(!thrown::smoke_blocks({-400, 120, 300}, {400, 120, 300}, {0, 120, 0}, 0.5f));   // radius ~158
    CHECK(thrown::smoke_blocks({-400, 120, 300}, {400, 120, 300}, {0, 120, 0}, 1.5f));
    // Flash blind by distance: full inside 300 cm, none past 900 cm, linear between.
    NEAR(thrown::blind_seconds(0.0f, 1.0f), 2.5f, 1e-5f);
    NEAR(thrown::blind_seconds(300.0f, 1.0f), 2.5f, 1e-5f);
    NEAR(thrown::blind_seconds(600.0f, 1.0f), 1.25f, 1e-5f);
    NEAR(thrown::blind_seconds(900.0f, 1.0f), 0.0f, 1e-5f);
    NEAR(thrown::blind_seconds(1200.0f, 1.0f), 0.0f, 1e-5f);
    // Flash blind by facing: looking at it is strong, facing away almost none.
    CHECK(thrown::blind_seconds(200.0f, 1.0f) > thrown::blind_seconds(200.0f, 0.0f));
    CHECK(thrown::blind_seconds(200.0f, 0.0f) > thrown::blind_seconds(200.0f, -1.0f));
    NEAR(thrown::blind_seconds(200.0f, 1.0f), 2.5f, 1e-5f);
    NEAR(thrown::blind_seconds(200.0f, -1.0f), 0.2f, 1e-4f);   // 2.5 * 0.08
    CHECK(thrown::blind_seconds(200.0f, -0.9f) < 0.5f);
    NEAR(thrown::kFlashTeamScale, 0.85f, 1e-6f);

    // ── Spawn refill: one of each, in every mode ─────────────────────────────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        match.test_place(red, {-1000, 0, -1000}, 0, 0);
        match.test_start(0.0);
        CHECK(match.test_throw_count(red, thrown::kKindFrag) == 1);
        CHECK(match.test_throw_count(red, thrown::kKindSmoke) == 1);
        CHECK(match.test_throw_count(red, thrown::kKindFlash) == 1);
        send(match, red, FragAction{1, thrown::kKindSmoke}, 1.0);
        CHECK(match.test_throw_count(red, thrown::kKindSmoke) == 0);
        match.test_spawn(red, 5.0);
        CHECK(match.test_throw_count(red, thrown::kKindSmoke) == 1);   // refilled on spawn
    }

    // ── Smoke: throw, pop, growth, cloud blocks a line through it not around it, expiry ──
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        const u32 blue = match.test_add_player(Team::Blue);
        match.test_place(red, {0, 0, 0}, 0, 0);        // looking +z
        match.test_place(blue, {0, 0, -1400}, 0, 0);   // behind the thrower
        match.test_start(0.0);
        CHECK(match.test_can_see(red, blue, 0.5));     // clear before the smoke

        // op 0 does not throw a smoke; op 1 does.
        send(match, red, FragAction{0, thrown::kKindSmoke}, 1.0);
        CHECK(match.test_live_smokes() == 0);
        CHECK(match.test_throw_count(red, thrown::kKindSmoke) == 1);
        send(match, red, FragAction{1, thrown::kKindSmoke}, 1.0);
        CHECK(match.test_live_smokes() == 1);
        CHECK(match.test_throw_count(red, thrown::kKindSmoke) == 0);

        // It flies, lands and pops at the end of its fuse.
        Vec3 center{};
        double popped = 0.0;
        for (double t = 1.05; t <= 4.0; t += 0.05) {
            match.tick(t);
            if (match.test_smoke_center(red, center)) {
                popped = t;
                break;
            }
        }
        CHECK(popped > 2.4 && popped < 3.1);   // 1.0 throw + 1.6 fuse (+ first step)
        CHECK(match.test_smoke_center(red, center));

        // Through the cloud: a line from the thrower's side to the far side is blocked. Around it: clear.
        CHECK(match.test_smoke_blocks(center - Vec3{900, 0, 0}, center + Vec3{900, 0, 0}, popped + 2.0));
        CHECK(match.test_smoke_blocks(center - Vec3{0, 0, 900}, center + Vec3{0, 0, 900}, popped + 2.0));
        CHECK(!match.test_smoke_blocks(center + Vec3{0, 900, 0}, center + Vec3{1200, 900, 0}, popped + 2.0));
        // Same for the server's own visibility check (line_of_sight): target hidden behind the cloud.
        match.test_place(red, {center.x, 0, center.z - 1300}, 0, 0);
        match.test_place(blue, {center.x, 0, center.z + 250}, 0, 0);
        const double after = popped + 2.0;
        match.tick(after);
        CHECK(!match.test_can_see(red, blue, after));      // blocked through the smoke
        match.test_place(blue, {center.x + 800, 0, center.z}, 0, 0);
        CHECK(match.test_can_see(red, blue, after));       // line passes around the cloud

        // Cloud still blocks at 14 s, gone after 15 s and the sight line is back.
        const double end = popped + thrown::kSmokeLife;
        match.tick(end - 1.0);
        CHECK(match.test_live_smokes() == 1);
        match.test_place(blue, {center.x, 0, center.z + 250}, 0, 0);
        CHECK(match.test_smoke_blocks(center - Vec3{0, 0, 1200}, center + Vec3{0, 0, 1200}, end - 1.0));
        match.tick(end + 0.5);
        CHECK(match.test_live_smokes() == 0);
        CHECK(!match.test_smoke_blocks(center - Vec3{0, 0, 1200}, center + Vec3{0, 0, 1200}, end + 0.5));
        CHECK(match.test_can_see(red, blue, end + 0.5));
    }

    // ── Smoke caps, cooldown and post-match / downed rejection ───────────────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        match.test_place(red, {-1000, 0, -1000}, 0, 0);
        match.test_start(0.0);
        match.test_set_throw(red, thrown::kKindSmoke, 3);
        send(match, red, FragAction{1, thrown::kKindSmoke}, 3.0);
        CHECK(match.test_live_smokes() == 1 && match.test_throw_count(red, thrown::kKindSmoke) == 2);
        send(match, red, FragAction{1, thrown::kKindSmoke}, 3.1);   // inside the 0.5 s cooldown
        CHECK(match.test_live_smokes() == 1 && match.test_throw_count(red, thrown::kKindSmoke) == 2);
        send(match, red, FragAction{1, thrown::kKindSmoke}, 4.0);   // second live: allowed (cap 2)
        CHECK(match.test_live_smokes() == 2 && match.test_throw_count(red, thrown::kKindSmoke) == 1);
        send(match, red, FragAction{1, thrown::kKindSmoke}, 5.0);   // third live: per-player cap 2
        CHECK(match.test_live_smokes() == 2 && match.test_throw_count(red, thrown::kKindSmoke) == 1);

        match.test_set_downed(red, true);   // BR-style downed state: cannot throw
        send(match, red, FragAction{1, thrown::kKindSmoke}, 10.0);
        CHECK(match.test_live_smokes() == 2 && match.test_throw_count(red, thrown::kKindSmoke) == 1);
        match.test_set_downed(red, false);

        match.test_finish(12.0);   // post-match ignores every throw and clears the clouds
        CHECK(match.test_live_smokes() == 0);
        send(match, red, FragAction{1, thrown::kKindSmoke}, 13.0);
        CHECK(match.test_live_smokes() == 0 && match.test_throw_count(red, thrown::kKindSmoke) == 1);
    }

    // ── Flashbang: distance, facing, teammates, self, walls and smoke block it ──
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 by = match.test_add_player(Team::Blue);
        const u32 near = match.test_add_player(Team::Red);
        const u32 mid = match.test_add_player(Team::Red);
        const u32 far = match.test_add_player(Team::Red);
        const u32 away = match.test_add_player(Team::Red);
        const u32 mate = match.test_add_player(Team::Blue);
        const u32 selfp = match.test_add_player(Team::Blue);
        const u32 decl = match.test_add_player(Team::Red);
        match.test_place(by, {-1700, 0, -1700}, 180, 0);        // thrower: far away, facing away
        match.test_place(near, {0, 0, 200}, 180, 0);          // 200 cm, looking at the blast (yaw 180 = -z)
        match.test_place(mid, {0, 0, 600}, 180, 0);           // 600 cm, looking at it
        match.test_place(far, {0, 0, 950}, 180, 0);           // past 900 cm: none
        match.test_place(away, {0, 0, -200}, 180, 0);         // blast in front... see below
        match.test_place(mate, {0, 0, 200}, 180, 0);          // teammate at the same spot as `near`
        match.test_place(selfp, {0, 0, 250}, 180, 0);         // the one who set the blast off
        match.test_place(decl, {0, 0, 200}, 180, 0);          // placed behind the wall in the next block
        match.test_start(0.0);
        (void)decl;
        // Blast at (0, 150, 0). `near` at z = +200 looking -z sees it 200 cm away, full blind.
        // `away` at z = -200 looking -z has it behind him.
        match.test_flash(by, {0, 150, 0}, 3.0);
        NEAR(match.test_blind_left(near, 3.0), 2.5, 0.01);
        CHECK(match.test_blind_left(by, 3.0) == 0.0f);        // 2400 cm away: none
        CHECK(match.test_blind_left(far, 3.0) == 0.0f);       // past 900 cm: none
        // Self effect: the thrower hurts his own eyes too, in full when he set it off at his feet.
        match.test_flash(selfp, {0, 150, 0}, 3.0);
        CHECK(match.test_blind_left(selfp, 3.0) > 2.0f);
        const float b_mid = match.test_blind_left(mid, 3.0);
        const float b_near = match.test_blind_left(near, 3.0);
        CHECK(b_mid > 0.0f && b_mid < b_near);                // falls off with distance
        const float b_mate = match.test_blind_left(mate, 3.0);
        CHECK(b_mate < b_near);                               // teammates get a little less
        NEAR(b_mate, b_near * thrown::kFlashTeamScale, 0.02);
        // Blind fades with time, not reset to a constant.
        NEAR(match.test_blind_left(near, 4.0), 1.5, 0.01);
        NEAR(match.test_blind_left(near, 6.0), 0.0, 0.01);
    }
    {
        // Facing: toward the blast vs away from it, same distance.
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 by = match.test_add_player(Team::Blue);
        const u32 look = match.test_add_player(Team::Red);
        const u32 back = match.test_add_player(Team::Blue);
        match.test_place(by, {-1700, 0, -1700}, 180, 0);
        match.test_place(look, {0, 0, 300}, 180, 0);   // looking -z at the blast (0,150,0)
        match.test_place(back, {0, 0, -300}, 180, 0);  // blast behind him
        match.test_start(0.0);
        match.test_flash(by, {0, 150, 0}, 3.0);
        const float toward = match.test_blind_left(look, 3.0);
        const float facing_away = match.test_blind_left(back, 3.0);
        CHECK(toward > 1.5f);
        CHECK(facing_away > 0.0f && facing_away < 0.35f);   // almost none
        CHECK(toward > facing_away * 4.0f);
    }
    {
        // A wall between the blast and the soldier blocks the flash.
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(true));   // wall at x = 150
        const u32 by = match.test_add_player(Team::Blue);
        const u32 behind = match.test_add_player(Team::Red);
        match.test_place(by, {-1500, 0, -1500}, 180, 0);
        match.test_place(behind, {400, 0, 0}, 90, 0);   // looking -x at the blast through the wall
        match.test_start(0.0);
        match.test_flash(by, {0, 150, 0}, 3.0);
        CHECK(match.test_blind_left(behind, 3.0) == 0.0f);
    }
    {
        // Smoke blocks the flash: a soldier with the cloud between him and the blast is not blinded.
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 by = match.test_add_player(Team::Blue);
        const u32 hidden = match.test_add_player(Team::Red);
        match.test_place(by, {0, 0, 0}, 0, 0);
        match.test_place(hidden, {0, 0, 1000}, 180, 0);
        match.test_start(0.0);
        // Throw a smoke forward from the thrower; it pops around z = 1200..1400, too far for our
        // hidden soldier, so place him behind wherever it pops.
        send(match, by, FragAction{1, thrown::kKindSmoke}, 1.0);
        Vec3 center{};
        double popped = 0.0;
        for (double t = 1.05; t <= 4.0; t += 0.05) {
            match.tick(t);
            if (match.test_smoke_center(by, center)) {
                popped = t;
                break;
            }
        }
        CHECK(match.test_smoke_center(by, center));
        match.test_place(by, {center.x, 0, center.z - 600}, 0, 0);            // thrower on the near side
        match.test_place(hidden, {center.x, 0, center.z + 200}, 180, 0);      // looking -z through the cloud
        match.test_flash(by, {center.x, 150, center.z - 600}, popped + 1.0);  // blast on the near side
        CHECK(match.test_blind_left(hidden, popped + 1.0) == 0.0f);           // smoke blocks it
    }

    // ── Flashbang counts, cooldown, fuse, downed, post-match ─────────────────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        match.test_place(red, {-1500, 0, -1500}, 0, 0);
        match.test_start(0.0);
        send(match, red, FragAction{1, thrown::kKindFlash}, 3.0);
        CHECK(match.test_live_flashes() == 1);
        CHECK(match.test_throw_count(red, thrown::kKindFlash) == 0);
        send(match, red, FragAction{1, thrown::kKindFlash}, 3.2);   // no flash left
        CHECK(match.test_live_flashes() == 1);
        // Fuse 1.6 s: still flying before it, gone off after it.
        for (double t = 3.05; t < 4.55; t += 0.05) match.tick(t);
        CHECK(match.test_live_flashes() == 1);
        for (double t = 4.55; t <= 4.75; t += 0.05) match.tick(t);
        CHECK(match.test_live_flashes() == 0);

        match.test_set_throw(red, thrown::kKindFlash, 2);
        send(match, red, FragAction{1, thrown::kKindFlash}, 10.0);
        CHECK(match.test_live_flashes() == 1 && match.test_throw_count(red, thrown::kKindFlash) == 1);
        send(match, red, FragAction{1, thrown::kKindFlash}, 10.2);   // cooldown
        CHECK(match.test_live_flashes() == 1 && match.test_throw_count(red, thrown::kKindFlash) == 1);
        send(match, red, FragAction{1, thrown::kKindFlash}, 11.0);
        CHECK(match.test_live_flashes() == 2 && match.test_throw_count(red, thrown::kKindFlash) == 0);
        match.test_set_throw(red, thrown::kKindFlash, 1);
        send(match, red, FragAction{1, thrown::kKindFlash}, 12.0);   // per-player cap 2 live
        CHECK(match.test_live_flashes() == 2 && match.test_throw_count(red, thrown::kKindFlash) == 1);

        match.test_set_downed(red, true);
        send(match, red, FragAction{1, thrown::kKindFlash}, 20.0);
        CHECK(match.test_live_flashes() == 2 && match.test_throw_count(red, thrown::kKindFlash) == 1);
        match.test_set_downed(red, false);

        match.test_finish(22.0);
        CHECK(match.test_live_flashes() == 0);
        send(match, red, FragAction{1, thrown::kKindFlash}, 23.0);
        CHECK(match.test_live_flashes() == 0 && match.test_throw_count(red, thrown::kKindFlash) == 1);
    }

    // ── S&D freeze rules apply to the new throwables too ─────────────────────
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamBattle);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false, Mission::Blast));
        const u32 red = match.test_add_player(Team::Red);
        const u32 blue = match.test_add_player(Team::Blue);
        match.test_place(red, {0, 0, 0}, 0, 0);
        match.test_place(blue, {0, 0, 200}, 180, 0);
        match.test_start(0.0);
        // Freeze (first 2 s): the flash blinds nobody; a smoke cloud does not block sight yet.
        match.test_flash(red, {0, 150, 0}, 0.5);
        CHECK(match.test_blind_left(blue, 0.5) == 0.0f);
        send(match, red, FragAction{1, thrown::kKindSmoke}, 0.0);
        Vec3 center{};
        double popped = 0.0;
        for (double t = 0.05; t <= 2.0; t += 0.05) {
            match.tick(t);
            if (match.test_smoke_center(red, center)) {
                popped = t;
                break;
            }
        }
        CHECK(popped > 1.6 && popped < 2.0);   // popped inside the freeze
        CHECK(match.test_smoke_center(red, center));
        CHECK(!match.test_smoke_blocks(center - Vec3{0, 0, 900}, center + Vec3{0, 0, 900}, 1.9));   // frozen: no block
        CHECK(match.test_smoke_blocks(center - Vec3{0, 0, 900}, center + Vec3{0, 0, 900}, 2.5));    // freeze over: blocks
        // Freeze over: the flash works.
        match.test_flash(red, {0, 150, 0}, 2.5);
        CHECK(match.test_blind_left(blue, 2.5) > 1.5f);
    }

    // ── A blinded bot: server sets its blind clock, the bot ticks on without a target ──
    {
        Server server;
        Room room;
        make_room(room, Mode::TeamDeathmatch);
        Match match(server, room, "test");
        match.test_set_map(fake_map(false));
        const u32 red = match.test_add_player(Team::Red);
        const u32 bot = match.test_add_bot(Team::Blue);
        match.test_place(red, {0, 0, 0}, 0, 0);
        match.test_place(bot, {0, 0, 200}, 180, 0);
        match.test_start(0.0);
        match.test_flash(red, {0, 150, 0}, 3.0);
        CHECK(match.test_blind_left(bot, 3.0) > 2.0f);   // a bot is blinded like a soldier
        for (double t = 3.05; t <= 4.0; t += 0.05) match.tick(t);   // bots_tick runs bot_think (blinded)
        CHECK(match.test_health(red) == 100);                       // a blinded bot does not shoot its target
        CHECK(match.test_blind_left(bot, 6.5) == 0.0f);             // and the blind clock runs out
    }

    std::printf("%d checks, %d failed\n", g_checks, g_failed);
    return g_failed ? 1 : 0;
}
