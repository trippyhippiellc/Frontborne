// Frontborne Kill Confirmed self-test (patches 2540-2579): tag drop, timeouts, automatic
// pickups by enemy and by teammate, score cap, clock, winner, and the bot tag policy.
// Build from a prepared source tree (game root):
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/killconfirmed_selftest.cpp
//     Shared/Game/{Rules,DevContent,Registry,Shop,Items,Wear,Movement,Modes,Navigation}.cpp
//     Shared/Engine/Physics/CollisionMesh.cpp
//     Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp -o killconfirmed_selftest
#include "Game/KillConfirmed.hpp"
#include "Game/Modes.hpp"
#include "Game/Rules.hpp"

#include <array>
#include <cmath>
#include <cstdio>
#include <string>

using namespace lsf;
using eng::Vec3;
namespace kc = lsf::kc;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static void test_mode_entry() {
    std::printf("Kill Confirmed mode entry (Game/Rules.cpp, Game/Rules.hpp, Game/Modes.cpp):\n");
    const ModeInfo& m = mode_info(Mode::KillConfirmed);
    check(std::string(mode_name(Mode::KillConfirmed)) == "Kill Confirmed", "the mode is named \"Kill Confirmed\" (loading screen, HUD, results)");
    check(std::string(m.short_name) == "KC", "the short name is KC (server modes_off list)");
    check(m.teams, "teams mode (two sides)");
    check(!m.rounds, "one long game, not rounds");
    check(m.respawn, "soldiers respawn");
    check(m.goal == GoalKind::TeamPoints, "win condition is team points");
    check(m.goal_default == kc::kScoreCapDefault && m.goal_default == 75, "score cap default is 75");
    check(m.goal_min == 25 && m.goal_max == 200 && m.goal_step == 25, "score cap range is 25..200 in steps of 25");
    check(m.minutes_default == 10 && m.minutes_default == kc::kMinutesDefault, "time limit default is 10 minutes");
    check(std::string(m.goal_label) == "Confirms", "goal label is Confirms");
    check(m.columns[0] && std::string(m.columns[0]) == "Confirms" && m.columns[1] && std::string(m.columns[1]) == "Denies",
          "scoreboard columns are Confirms and Denies");
    check(u8(Mode::KillConfirmed) == 15 && u8(Mode::KillConfirmed) < u8(Mode::Count), "Kill Confirmed is enum value 15");
    check(kc::kTagLifetimeSeconds == 10.0f, "tag lifetime is 10 seconds");
    check(kc::kTagPickupRadius == 150.0f, "tag pickup radius is 150 cm");
    check(kc::kMaxLiveTags == 24, "live tags are capped at 24");
    check(kc::kConfirmPoints == 1 && kc::kDenyPoints == 1 && kc::kPlayerPoints == 1, "confirm, deny and collector score are 1 each");

    RoomSettings r;
    r.mode = Mode::KillConfirmed;
    r.max_players = 8;
    r.goal = 75;
    r.minutes = 10;
    check(sanitize(r), "sanitize accepts a Kill Confirmed room");
    check(r.mode == Mode::KillConfirmed && r.goal == 75 && r.minutes == 10 && r.max_players == 8, "room keeps mode, cap 75, 10 minutes, 8 seats");
    r.goal = 255;
    r.mode = Mode::KillConfirmed;
    check(sanitize(r) && r.goal == 200, "score cap clamps to 200");
    r.goal = 10;
    r.mode = Mode::KillConfirmed;
    check(sanitize(r) && r.goal == 25, "score cap clamps up to 25");
    r.max_players = 5;
    r.mode = Mode::KillConfirmed;
    check(sanitize(r) && r.max_players == 6, "a team room rounds an odd seat count up to two sides");

    RoomSettings sel;
    sel.mode = Mode::Domination;
    step_game_type(sel, +1);
    check(sel.mode == Mode::KillConfirmed, "the game type selector goes from Domination to Kill Confirmed");
    check(sel.goal == 75 && sel.minutes == 10, "selecting Kill Confirmed sets its cap to 75 and its clock to 10 minutes");
    step_game_type(sel, +1);
    check(sel.mode == Mode::GunGame, "then on to Gun Game");

    MapRules std_map;
    std_map.mission = Mission::Blast;
    check(mode_offers(Mode::KillConfirmed, std_map), "offered on a Search & Destroy map");
    MapRules dm_map;
    check(mode_offers(Mode::KillConfirmed, dm_map), "offered on a Team Deathmatch map");
    MapRules horror_map;
    horror_map.horror = true;
    MapRules pirate_map;
    pirate_map.pirate = true;
    check(!mode_offers(Mode::KillConfirmed, horror_map) && !mode_offers(Mode::KillConfirmed, pirate_map), "not offered on one-mode maps");
    check(kProtocolVersion == 40, "protocol version is 40 (17 modes widen ChannelInfo/ServerGames mode masks to u32; no new message)");
}

static void test_drop_and_timeout() {
    std::printf("Tag drop, timeout and timer:\n");
    check(!kc::tag_drops(true), "a suicide drops no tag");
    check(kc::tag_drops(false), "an enemy kill, team kill or fall drops a tag");
    check(!kc::tag_expired(9.99, 10.0), "a tag is still live just before 10 s");
    check(kc::tag_expired(10.0, 10.0) && kc::tag_expired(11.0, 10.0), "a tag times out at 10 s");
    check(std::fabs(kc::tag_remaining(3.0, 10.0) - 7.0f) < 1e-6f, "remaining tag time counts down");
    check(kc::tag_remaining(12.0, 10.0) == 0.0f, "remaining tag time never goes negative");
    // The mode's clock is 10 minutes: a non-round match ends when the clock reaches round_ends_.
    check(kc::kMinutesDefault == 10 && mode_info(Mode::KillConfirmed).minutes_default == 10, "the match clock is 10 minutes");
}

static void test_pickup() {
    std::printf("Automatic pickup by enemy and by teammate:\n");
    check(kc::enemy_tag(Team::Red, Team::Blue) && kc::enemy_tag(Team::Blue, Team::Red), "the other side's tag is an enemy tag");
    check(!kc::enemy_tag(Team::Red, Team::Red) && !kc::enemy_tag(Team::Blue, Team::Blue), "your own side's tag is not an enemy tag");
    const kc::Pickup confirm = kc::pickup_result(Team::Red, Team::Blue);
    check(!confirm.deny && confirm.team_points == 1 && confirm.player_points == 1, "enemy tag confirms: +1 team score, +1 collector score");
    const kc::Pickup deny = kc::pickup_result(Team::Red, Team::Red);
    check(deny.deny && deny.team_points == 1 && deny.player_points == 1, "own tag denies: +1 team score, +1 collector score");

    const Vec3 tag{0, 100, 0};
    check(kc::can_pick_up({0, 100, 0}, tag, Team::Red), "inside the pickup radius is taken");
    check(kc::can_pick_up({149, 100, 0}, tag, Team::Blue), "just inside 150 cm is taken");
    check(!kc::can_pick_up({151, 100, 0}, tag, Team::Blue), "outside 150 cm is not taken");
    check(kc::can_pick_up({0, 200, 0}, tag, Team::Red), "vertical tolerance covers one storey");
    check(!kc::can_pick_up({0, 260, 0}, tag, Team::Red), "a tag on another floor is not taken");
    check(!kc::can_pick_up({0, 100, 0}, tag, Team::Observer), "observers cannot take tags");
}

static void test_cap() {
    std::printf("Live tag cap (24), eviction order, score cap and winner:\n");
    std::array<float, kc::kMaxLiveTags> times{};
    for (int i = 0; i < kc::kMaxLiveTags; ++i) times[size_t(i)] = float(kc::kMaxLiveTags - i);
    check(kc::evict_index(kc::kMaxLiveTags - 1, times.data()) == -1, "under the cap, nothing is evicted");
    check(kc::evict_index(kc::kMaxLiveTags, times.data()) == int(kc::kMaxLiveTags) - 1, "at 24 tags, the oldest (least time left) is evicted");
    times[3] = 0.25f;
    check(kc::evict_index(kc::kMaxLiveTags, times.data()) == 3, "the eviction picks the tag with the least time left");
    check(kc::can_pick_up({0, 0, 0}, {0, 0, 0}, Team::Red), "pickup helper is pure");

    check(kc::cap_reached(75, 20, 75), "red reaching the cap 75 ends the match");
    check(kc::cap_reached(20, 75, 75), "blue reaching the cap 75 ends the match");
    check(!kc::cap_reached(74, 74, 75), "below the cap the match goes on");
    check(kc::winner(75, 70) == Team::Red && kc::winner(70, 75) == Team::Blue && kc::winner(75, 75) == Team::None,
          "winner is the higher score; a level score is a draw");
}

static void test_bots() {
    std::printf("Bot tag collection policy:\n");
    check(kc::bot_should_seek(500.0f, 1.0f, 2000.0f, false), "a close tag with no seen enemy is taken");
    check(!kc::bot_should_seek(1500.0f, 1.0f, 2000.0f, false), "a tag beyond 14 m is left for hunting");
    check(!kc::bot_should_seek(500.0f, 0.2f, 2000.0f, false), "a badly hurt bot fights first");
    check(!kc::bot_should_seek(500.0f, 1.0f, 400.0f, true), "a seen enemy within 7 m makes the tag unsafe");
    check(kc::bot_should_seek(500.0f, 1.0f, 900.0f, true), "a seen enemy outside 7 m still allows the tag");
    check(kc::bot_should_seek(1400.0f, kc::kBotMinHealth, 900.0f, true), "boundary values are inclusive");
    check(kc::bot_at_tag({50, 0, 0}, {0, 0, 0}), "a bot inside the stop radius has arrived");
    check(!kc::bot_at_tag({200, 0, 0}, {0, 0, 0}), "a bot outside the stop radius keeps walking");
}

int main() {
    test_mode_entry();
    test_drop_and_timeout();
    test_pickup();
    test_cap();
    test_bots();
    std::printf("killconfirmed_selftest: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
