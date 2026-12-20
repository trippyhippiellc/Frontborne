// Frontborne Domination self-test (patches 2380-2419): the shared Domination rules
// (Shared/Game/Domination.hpp), the mode entry (Game/Rules.cpp, Game/Rules.hpp, Game/Modes.cpp),
// and the bot flag policy. Not part of the game build. Build from a prepared source tree (game root):
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/domination_selftest.cpp
//     Shared/Game/{Rules,DevContent,Registry,Shop,Items,Wear,Movement,Modes,Navigation}.cpp
//     Shared/Engine/Physics/CollisionMesh.cpp
//     Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp -o domination_selftest
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/BotModes.hpp"
#include "Game/Domination.hpp"
#include "Game/MatchRules.hpp"
#include "Game/Modes.hpp"
#include "Game/Rules.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

using namespace lsf;
using eng::Vec3;
namespace dom = lsf::dom;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

// Advance one flag for `seconds` at a 120 Hz step; returns the last event seen.
static dom::Step run_flag(dom::FlagState& f, int reds, int blues, float seconds, float dt = 1.0f / 120.0f) {
    dom::Step last = dom::Step::None;
    const int steps = int(std::lround(seconds / dt));
    for (int i = 0; i < steps; ++i) {
        const dom::Step s = dom::step_flag(f, reds, blues, dt);
        if (s != dom::Step::None && s != dom::Step::Progress) last = s;
    }
    return last;
}

// ── Mode entry ────────────────────────────────────────────────────────────────

static void test_mode_entry() {
    std::printf("Domination mode entry (Game/Rules.cpp, Game/Rules.hpp):\n");
    const ModeInfo& d = mode_info(Mode::Domination);
    check(std::string(mode_name(Mode::Domination)) == "Domination", "the mode is named \"Domination\" (loading screen, HUD, results)");
    check(std::string(d.short_name) == "DOM", "the short name is DOM (server modes_off list)");
    check(d.teams, "teams only (two sides)");
    check(!d.rounds, "one long game, not rounds");
    check(d.respawn, "soldiers respawn like Team Deathmatch");
    check(d.goal == GoalKind::TeamPoints, "the win condition is team points");
    check(d.goal_default == dom::kScoreCapDefault && d.goal_default == 200, "score cap default is 200");
    check(d.goal_min == 50 && d.goal_max == 250 && d.goal_step == 25, "score cap range is 50..250 in steps of 25");
    check(d.minutes_default == 10 && d.minutes_default == dom::kMinutesDefault, "time limit default is 10 minutes");
    check(std::string(d.goal_label) == "Points", "the goal label is Points");
    check(d.columns[0] && std::string(d.columns[0]) == "Caps" && d.columns[1] && std::string(d.columns[1]) == "Defends", "scoreboard columns are Caps and Defends");
    check(std::string(game_type_name(Mode::Domination, false)) == "Domination", "room list names the mode Domination");
    check(!clan_battle_mode(Mode::Domination), "Domination is not a Clan Battle game type");
    check(u8(Mode::Domination) == 14 && u8(Mode::Domination) < u8(Mode::Count), "Domination is enum value 14, on the end of the list");
    check(dom::kFlagCount == 3 && dom::kFlagRadius == 600.0f, "three flags, radius 600 cm (6 m)");
    check(dom::kScoreTickSeconds == 1.0f && dom::kPointsPerFlag == 1, "one point per held flag per second");
    check(dom::kMaxBotAttackers == 2, "a flag claims at most two bots");

    // A room's settings: teams, cap clamped, odd player count rounded up to two sides.
    RoomSettings r;
    r.mode = Mode::Domination;
    r.max_players = 8;
    r.goal = 200;
    r.minutes = 10;
    check(sanitize(r), "sanitize accepts a Domination room");
    check(r.mode == Mode::Domination && r.goal == 200 && r.minutes == 10 && r.max_players == 8, "room keeps mode, score cap 200, 10 minutes, 8 seats");
    r.goal = 255;
    r.mode = Mode::Domination;
    check(sanitize(r) && r.goal == 250, "score cap clamps to 250");
    r.goal = 200;
    r.max_players = 5;
    r.mode = Mode::Domination;
    check(sanitize(r) && r.max_players == 6, "a team room rounds an odd seat count up to two sides");
    // The game type selector reaches Domination and sets its own cap and clock.
    RoomSettings sel;
    sel.mode = Mode::FreeForAll;
    step_game_type(sel, +1);
    check(sel.mode == Mode::Domination, "the game type selector goes from Free-for-All to Domination");
    check(sel.goal == 200 && sel.minutes == 10, "selecting Domination sets its cap to 200 and its clock to 10 minutes");
    // Maps: offered on every map that offers Team Deathmatch / Search & Destroy, not the
    // one-mode maps (Horror, Horror 2, the Pirate Ship).
    MapRules std_map;
    std_map.mission = Mission::Blast;
    check(mode_offers(Mode::Domination, std_map), "offered on a Search & Destroy map");
    MapRules dm_map;
    check(mode_offers(Mode::Domination, dm_map), "offered on a Team Deathmatch map");
    MapRules horror_map;
    horror_map.horror = true;
    check(!mode_offers(Mode::Domination, horror_map), "not offered on a Horror Mode map");
    MapRules pirate_map;
    pirate_map.pirate = true;
    MapRules br_map;
    br_map.battle_royale = true;
    check(!mode_offers(Mode::Domination, pirate_map) && mode_offers(Mode::Domination, br_map), "not offered on the Pirate Ship; a normal map that also lists Battle Royale still offers Domination");
    check(kProtocolVersion == 39, "protocol version is 39 (Domination adds Mode = 14, Objective::Flag, three ModeEvent kinds; no new message or field)");
}

// ── Capture maths ─────────────────────────────────────────────────────────────

static void test_capture_maths() {
    std::printf("Capture maths (Game/Domination.hpp step_flag, capture_speed, inside_flag):\n");
    check(dom::capture_speed(0, 0) == 0.0f, "no soldiers on the point: no capture speed");
    check(dom::capture_speed(1, 0) == 1.0f, "one soldier: base speed 1.0");
    check(std::fabs(dom::capture_speed(2, 0) - 1.25f) < 1e-6f, "two soldiers: 1.25x (+25 %)");
    check(std::fabs(dom::capture_speed(3, 0) - 1.5f) < 1e-6f && std::fabs(dom::capture_speed(4, 0) - 1.75f) < 1e-6f, "three and four soldiers: 1.5x, 1.75x");
    check(dom::capture_speed(8, 0) == dom::capture_speed(4, 0), "more than four soldiers adds no more speed");
    check(dom::capture_speed(1, 1) == 0.0f && dom::capture_speed(3, 2) == 0.0f, "both sides on the point (contested): speed drops to 0");

    // Single soldier, neutral flag: captured at 10 s.
    dom::FlagState f;
    check(run_flag(f, 1, 0, 9.8f) == dom::Step::None && f.owner == Team::None && f.progress < 1.0f, "one soldier: a neutral flag is not captured at 9.8 s");
    const dom::Step cap = dom::step_flag(f, 1, 0, 0.3f);
    check(cap == dom::Step::Captured && f.owner == Team::Red && f.taker == Team::Red && f.progress == 0.0f, "one soldier captures a neutral flag at 10 s: owner Red, progress reset");
    const dom::Step after = dom::step_flag(f, 1, 0, 0.1f);
    check(after == dom::Step::None && f.owner == Team::Red && f.taker == Team::None, "a soldier standing on its own flag does nothing more");

    // Multiple soldiers: capture takes less time.
    dom::FlagState f2;
    dom::Step s2 = run_flag(f2, 2, 0, 7.9f);
    check(s2 == dom::Step::None && f2.owner == Team::None, "two soldiers: not captured at 7.9 s");
    s2 = run_flag(f2, 2, 0, 0.3f);
    check(s2 == dom::Step::Captured && f2.owner == Team::Red, "two soldiers capture in 8 s (1.25x speed)");
    dom::FlagState f4;
    const dom::Step s4 = run_flag(f4, 4, 0, 5.75f);
    check(s4 == dom::Step::Captured && f4.owner == Team::Red, "four soldiers capture in under 5.75 s (1.75x speed)");

    // Contested: progress frozen while both sides stand inside.
    dom::FlagState fc;
    run_flag(fc, 1, 0, 4.0f);
    const float held = fc.progress;
    check(held > 0.39f && held < 0.41f, "one soldier at 4 s: progress is 0.40");
    const dom::Step cs = run_flag(fc, 1, 1, 5.0f);
    check(cs == dom::Step::Contested && fc.contested, "both sides inside: contested");
    check(std::fabs(fc.progress - held) < 1e-6f && fc.owner == Team::None, "contested: progress is frozen for the whole 5 s");
    const dom::Step back = run_flag(fc, 1, 0, 1.0f);
    check(back == dom::Step::None && fc.progress > held + 0.09f && fc.progress < held + 0.11f, "contested ends: the capture carries on from where it stopped");

    // Nobody on the point: progress falls back slowly.
    dom::FlagState fd;
    run_flag(fd, 1, 0, 4.0f);
    const float p0 = fd.progress;
    run_flag(fd, 0, 0, 2.0f);
    check(fd.progress < p0 && fd.progress > 0.0f && std::fabs(p0 - fd.progress - 0.1f) < 0.02f, "empty point: progress decays at half rate (0.05 a second)");
    run_flag(fd, 0, 0, 10.0f);
    check(fd.progress == 0.0f && fd.taker == Team::None, "empty point: progress reaches 0 and the taker is cleared");

    // Neutralise: an enemy flag is made neutral first, then captured.
    dom::FlagState fn;
    fn.owner = Team::Blue;
    const dom::Step n1 = run_flag(fn, 1, 0, 5.8f);
    check(n1 == dom::Step::None && fn.owner == Team::Blue && fn.progress < 1.0f, "neutralising an enemy flag is not done at 5.8 s");
    const dom::Step n2 = dom::step_flag(fn, 1, 0, 0.3f);
    check(n2 == dom::Step::Neutralised && fn.owner == Team::None && fn.taker == Team::Red && fn.progress == 0.0f, "neutralised at 6 s: flag is neutral, taker Red");
    const dom::Step n3 = run_flag(fn, 1, 0, 9.8f);
    check(n3 == dom::Step::None && fn.owner == Team::None, "after neutralising, the same soldier has not captured it yet at 9.8 s");
    const dom::Step n4 = dom::step_flag(fn, 1, 0, 0.3f);
    check(n4 == dom::Step::Captured && fn.owner == Team::Red, "the flag is captured 10 s after it was neutralised");
    // A defender on its own flag pushes an enemy take back.
    dom::FlagState fdef;
    fdef.owner = Team::Blue;
    run_flag(fdef, 1, 0, 3.0f);
    const float pd = fdef.progress;
    run_flag(fdef, 0, 1, 1.0f);
    check(fdef.owner == Team::Blue && fdef.progress < pd && fdef.taker == Team::Red, "defenders on their own flag push the enemy take back");
    // Another side's partial take is lost when a third side arrives (Red takes over from Blue's partial).
    dom::FlagState fmix;
    run_flag(fmix, 1, 0, 5.0f);
    check(fmix.taker == Team::Red && fmix.progress > 0.4f, "Red started a capture");
    dom::step_flag(fmix, 0, 1, 0.1f);
    check(fmix.taker == Team::Blue && fmix.progress < 0.05f, "Blue on the point restarts the take from 0");

    // Inside the radius: flat distance 6 m, no line of sight, one floor of height tolerance.
    const Vec3 at{100, 0, 100};
    check(dom::inside_flag(Vec3{100 + 599, 0, 100}, at), "599 cm from the flag: inside");
    check(dom::inside_flag(Vec3{100 + 400, 0, 100 + 400}, at) && !dom::inside_flag(Vec3{100 + 430, 0, 100 + 430}, at), "camera-space radius: 565 cm inside, 608 cm outside");
    check(!dom::inside_flag(Vec3{100 + 601, 0, 100}, at), "601 cm from the flag: outside");
    check(dom::inside_flag(Vec3{100, 300, 100}, at) && !dom::inside_flag(Vec3{100, 301, 100}, at), "height: 300 cm up counts, 301 cm does not");
}

// ── Scoring, cap and timer ────────────────────────────────────────────────────

static void test_scoring_and_end() {
    std::printf("Scoring ticks, cap, timer and tie break (Game/Domination.hpp):\n");
    check(dom::tick_points(0) == 0 && dom::tick_points(1) == 1 && dom::tick_points(2) == 2 && dom::tick_points(3) == 3, "tick points: +1 a second for every flag held (0..3)");
    check(dom::tick_points(-1) == 0, "no negative points");
    // Three flags held for 10 ticks: 30 points.
    int red = 0;
    for (int t = 0; t < 10; ++t) red += dom::tick_points(3);
    check(red == 30, "holding all three flags for 10 s scores 30 points");
    check(dom::tick_points(2) * 60 == 120, "holding two flags for a minute scores 120 points");

    // Score cap.
    check(!dom::cap_reached(199, 40, 200) && !dom::cap_reached(40, 199, 200), "199 points: the cap is not reached");
    check(dom::cap_reached(200, 40, 200) && dom::cap_reached(40, 200, 200), "200 points by either side reaches the cap");
    check(dom::cap_reached(201, 0, 200), "past the cap also counts");
    check(!dom::cap_reached(500, 500, 0), "cap 0: practice game, no score cap");
    check(dom::cap_reached(50, 0, 50) && !dom::cap_reached(49, 49, 50), "a 50 point cap is reached at 50");
    // A whole match: Red holds two flags, Blue one; cap 200 comes after 100 ticks (100 s).
    {
        u16 r = 0, b = 0;
        int ticks = 0;
        while (!dom::cap_reached(r, b, 200) && ticks < 6000) {
            r = u16(r + dom::tick_points(2));
            b = u16(b + dom::tick_points(1));
            ++ticks;
        }
        check(dom::cap_reached(r, b, 200) && r == 200 && b == 100 && ticks == 100, "two flags against one: Red reaches the 200 cap at 100 s (Blue 100)");
        check(dom::winner(r, b, 2, 1) == Team::Red, "at the cap the higher score (Red 200) wins");
    }
    // Timer end: the 10 minute clock (600 s) runs out with nobody at the cap; higher score wins.
    {
        const int limit_seconds = mode_info(Mode::Domination).minutes_default * 60;
        check(limit_seconds == 600, "the match clock is 600 s (10 minutes)");
        u16 r = 0, b = 0;
        for (int t = 0; t < 120; ++t) r = u16(r + dom::tick_points(1));   // Red holds 1 flag for 2 minutes
        for (int t = 0; t < 60; ++t) b = u16(b + dom::tick_points(2));    // Blue holds 2 flags for 1 minute
        check(!dom::cap_reached(r, b, 200) && r == 120 && b == 120, "after 120 s: Red 120, Blue 120, cap not reached");
        for (int t = 0; t < 60; ++t) r = u16(r + dom::tick_points(1));    // Red keeps 1 flag for another minute
        check(r == 180 && b == 120 && dom::winner(r, b, 1, 0) == Team::Red, "time up below the cap: the higher score (Red 180) wins");
    }
    // Tie break: level score at the cap or the clock goes to the side holding more flags.
    check(dom::winner(150, 150, 2, 1) == Team::Red, "tie 150:150, Red holds 2 flags to Blue's 1: Red wins");
    check(dom::winner(150, 150, 1, 2) == Team::Blue, "tie 150:150, Blue holds more flags: Blue wins");
    check(dom::winner(200, 200, 3, 0) == Team::Red, "tie at the cap 200:200: the side with more flags wins");
    check(dom::winner(150, 150, 1, 1) == Team::None, "tie in score and flags: a draw");
    check(dom::winner(150, 150, 0, 0) == Team::None, "tie 150:150 with nobody holding a flag: a draw");
    check(dom::winner(200, 199, 0, 3) == Team::Red, "a one point lead wins even with fewer flags");
    check(dom::winner(100, 200, 3, 0) == Team::Blue, "the higher score wins even with no flags held");
}

// ── Flag placement ────────────────────────────────────────────────────────────

static void test_flag_placement() {
    std::printf("Flag placement (Game/Domination.hpp fallback_flags, named_flag_index, flag_letter):\n");
    const Vec3 centre{1000, 50, -2000};
    const Vec3 lane{0, 0, 1};   // red south, blue north
    const dom::FlagPoints f = dom::fallback_flags(centre, lane, 1800.0f);
    check(f.at[1].x == centre.x && f.at[1].y == centre.y && f.at[1].z == centre.z, "B stands on the map centre");
    check(std::fabs(dom::flat_distance(f.at[0], centre) - 1800.0f) < 0.01f && std::fabs(dom::flat_distance(f.at[2], centre) - 1800.0f) < 0.01f,
          "A and C are one spread (1800 cm) either side of the centre");
    check(std::fabs(dom::flat_distance(f.at[0], f.at[2]) - 3600.0f) < 0.01f, "A and C are 3600 cm apart");
    // Mirrored across the lane: with the lane along +z, A and C differ only in x.
    check(f.at[0].z == centre.z && f.at[2].z == centre.z && std::fabs(std::fabs(f.at[0].x - centre.x) - 1800.0f) < 0.01f && std::fabs(f.at[0].x + f.at[2].x - 2.0f * centre.x) < 0.01f,
          "the two outer flags are mirrored across the main lane (lane along z: offset along x, one each side)");
    // Along the lane is the centre, across is the offset: a lane along +x puts A and C along z.
    const dom::FlagPoints fx = dom::fallback_flags(centre, Vec3{1, 0, 0}, 1200.0f);
    check(std::fabs(fx.at[0].x - centre.x) < 0.01f && std::fabs(fx.at[2].x - centre.x) < 0.01f && std::fabs(std::fabs(fx.at[0].z - centre.z) - 1200.0f) < 0.01f,
          "lane along x: the outer flags lie across it (along z)");
    // A diagonal lane is normalised; a zero lane still gives three distinct points.
    const dom::FlagPoints fd = dom::fallback_flags({0, 0, 0}, Vec3{300, 0, 400}, 1000.0f);
    check(std::fabs(dom::flat_distance(fd.at[0], fd.at[2]) - 2000.0f) < 0.01f && fd.at[0].x != fd.at[2].x && fd.at[0].z != fd.at[2].z,
          "a diagonal, non-unit lane is normalised and the outer flags lie across it");
    const dom::FlagPoints fz = dom::fallback_flags({5, 1, 7}, Vec3{0, 0, 0}, 500.0f);
    check(std::fabs(dom::flat_distance(fz.at[0], fz.at[2]) - 1000.0f) < 0.01f && fz.at[1].x == 5, "a zero lane falls back to a fixed direction");
    check(f.at[0].y == centre.y && f.at[2].y == centre.y, "the fallback keeps the centre's height (the server snaps to the floor)");

    check(dom::flag_letter(0) == 'A' && dom::flag_letter(1) == 'B' && dom::flag_letter(2) == 'C', "flag indexes 0,1,2 are A,B,C");
    check(dom::named_flag_index("dom_a") == 0 && dom::named_flag_index("dom_b") == 1 && dom::named_flag_index("dom_c") == 2, "a map's dom_a/dom_b/dom_c points map to 0/1/2");
    check(dom::named_flag_index("dom_d") == -1 && dom::named_flag_index("center_location") == -1 && dom::named_flag_index("dom_") == -1, "other place names are not Domination points");
    check(dom::named_flag_index("Dom_c") == 2 && dom::named_flag_index("DOM_C") == -1, "the dom_ prefix is read without case; the letter must be lower case");
}

// ── Bots ──────────────────────────────────────────────────────────────────────

static void test_bots() {
    std::printf("Bot flag choice and the claim limit (Game/Domination.hpp):\n");
    check(dom::bot_role(0) == dom::BotRole::Attack && dom::bot_role(3) == dom::BotRole::Attack && dom::bot_role(9) == dom::BotRole::Attack, "every third bot attacks (id % 3 == 0)");
    check(dom::bot_role(1) == dom::BotRole::Defend && dom::bot_role(4) == dom::BotRole::Defend, "every third bot defends (id % 3 == 1)");
    check(dom::bot_role(2) == dom::BotRole::Push && dom::bot_role(5) == dom::BotRole::Push, "every third bot pushes the neutral flag (id % 3 == 2)");

    // Three flags: A enemy-held (Blue) at 2000 cm, B neutral at 500 cm, C Red-owned at 200 cm.
    std::array<dom::BotFlag, 3> flags{};
    flags[0] = {Team::Blue, {2000, 0, 0}};
    flags[1] = {Team::None, {500, 0, 0}};
    flags[2] = {Team::Red, {200, 0, 0}};
    std::array<u8, 3> none{0, 0, 0};
    const Vec3 self{0, 0, 0};
    check(dom::pick_flag(dom::BotRole::Attack, Team::Red, self, flags, none) == 0, "attacker picks the enemy-held flag, even when its own is nearer");
    check(dom::pick_flag(dom::BotRole::Defend, Team::Red, self, flags, none) == 2, "defender picks its own flag");
    check(dom::pick_flag(dom::BotRole::Push, Team::Red, self, flags, none) == 1, "pusher picks the neutral flag");
    // Blue's roles: A is its own, C is enemy-held, B is neutral.
    check(dom::pick_flag(dom::BotRole::Attack, Team::Blue, self, flags, none) == 2, "Blue attacker picks Red's flag (C)");
    check(dom::pick_flag(dom::BotRole::Defend, Team::Blue, self, flags, none) == 0, "Blue defender picks Blue's flag (A)");
    check(dom::pick_flag(dom::BotRole::Push, Team::Blue, self, flags, none) == 1, "Blue pusher picks the neutral flag (B)");

    // Two enemy flags: the nearest one is taken.
    std::array<dom::BotFlag, 3> two{};
    two[0] = {Team::Blue, {4000, 0, 0}};
    two[1] = {Team::None, {3000, 0, 0}};
    two[2] = {Team::Blue, {1500, 0, 0}};
    check(dom::pick_flag(dom::BotRole::Attack, Team::Red, self, two, none) == 2, "two enemy flags: the attacker takes the nearer one (C at 1500)");

    // Claim limit: a flag with two claims is skipped.
    std::array<u8, 3> claimed{2, 0, 0};
    check(dom::pick_flag(dom::BotRole::Attack, Team::Red, self, flags, claimed) == 1, "the enemy flag is full (2 claims): the attacker falls back to the neutral flag");
    check(dom::pick_flag(dom::BotRole::Defend, Team::Red, self, flags, claimed) == 2, "the claim on another flag does not stop the defender's own");
    std::array<u8, 3> all_full{2, 2, 2};
    check(dom::pick_flag(dom::BotRole::Attack, Team::Red, self, flags, all_full) == -1, "every flag at 2 claims: no bot joins (never three on one flag)");
    std::array<u8, 3> one_left{2, 2, 1};
    check(dom::pick_flag(dom::BotRole::Attack, Team::Red, self, flags, one_left) == 2, "one claim left on the last flag: the attacker takes it (second bot, not a third)");
    // Simulate 8 bots claiming flags one by one: no flag ever gets more than two.
    {
        std::array<dom::BotFlag, 3> f3{};
        f3[0] = {Team::Blue, {1000, 0, 0}};
        f3[1] = {Team::None, {0, 0, 0}};
        f3[2] = {Team::Red, {500, 0, 0}};
        std::array<u8, 3> claims{0, 0, 0};
        int placed = 0, max_claim = 0;
        for (u32 id = 100; id < 108; ++id) {
            const int pick = dom::pick_flag(dom::bot_role(id), Team::Red, Vec3{float(id % 5) * 60.0f, 0, 0}, f3, claims);
            if (pick < 0) continue;
            ++placed;
            ++claims[size_t(pick)];
            max_claim = std::max(max_claim, int(claims[size_t(pick)]));
        }
        check(placed == 6 && max_claim == 2 && claims[0] == 2 && claims[1] == 2 && claims[2] == 2, "eight bots on three flags: six get a flag, two per flag at most, two bots left to hunt");
    }
    // Stop inside the radius (75 % of 6 m = 450 cm).
    check(dom::bot_stop_inside(Vec3{450, 0, 0}, Vec3{0, 0, 0}), "a bot 450 cm from the flag has stopped inside the radius");
    check(!dom::bot_stop_inside(Vec3{451, 0, 0}, Vec3{0, 0, 0}), "a bot 451 cm away is still walking in");
    check(dom::bot_stop_inside(Vec3{300, 0, 300}, Vec3{0, 0, 0}) && !dom::bot_stop_inside(Vec3{320, 0, 320}, Vec3{0, 0, 0}), "the stop distance is flat (XZ) distance");
}

// ── Old modes unchanged ───────────────────────────────────────────────────────

static void test_old_modes() {
    std::printf("Existing modes unchanged:\n");
    const ModeInfo& tdm = mode_info(Mode::TeamDeathmatch);
    const ModeInfo& tb = mode_info(Mode::TeamBattle);
    const ModeInfo& ffa = mode_info(Mode::FreeForAll);
    const ModeInfo& br = mode_info(Mode::BattleRoyale);
    const ModeInfo& dom = mode_info(Mode::Domination);
    check(tdm.teams && !tdm.rounds && tdm.respawn && tdm.goal == GoalKind::TeamPoints && tdm.goal_default == 100 && tdm.minutes_default == 10, "Team Deathmatch unchanged: teams, points, 100, 10 minutes");
    check(tb.teams && tb.rounds && !tb.respawn && tb.goal == GoalKind::RoundsToWin && tb.goal_default == 5 && tb.minutes_default == 3, "Search & Destroy / Team Battle unchanged: teams, rounds, 5, 3 minutes");
    check(!ffa.teams && !ffa.rounds && ffa.respawn && ffa.goal == GoalKind::PlayerKills && ffa.goal_default == 30 && ffa.minutes_default == 10, "Free-for-All unchanged: no teams, own kills, 30, 10 minutes");
    check(!br.teams && !br.respawn && br.goal == GoalKind::None && br.minutes_default == 15, "Battle Royale unchanged: teamless, no respawn, 15 minutes");
    check(u8(Mode::TeamBattle) == 0 && u8(Mode::TeamDeathmatch) == 1 && u8(Mode::SingleBattle) == 2 && u8(Mode::BattleRoyale) == 12 && u8(Mode::FreeForAll) == 13,
          "existing mode enum values are unchanged (0, 1, 2 .. 13)");
    check(std::string(mode_name(Mode::TeamBattle)) == "Team Battle" && std::string(mode_name(Mode::TeamDeathmatch)) == "Team Deathmatch" &&
              std::string(mode_name(Mode::FreeForAll)) == "Free-for-All" && std::string(mode_name(Mode::BattleRoyale)) == "Battle Royale",
          "existing mode names are unchanged");
    check(!dom.rounds && dom.teams && dom.goal == GoalKind::TeamPoints && tdm.goal == dom.goal, "Domination is a team-points game like Team Deathmatch, without rounds");
    // FFA's rules are untouched (not a team mode, solo queue rule, streaks on).
    check(!mode_info(Mode::FreeForAll).teams && ffa_solo_only(1) && !ffa_solo_only(2), "Free-for-All rules untouched: teamless, solo only");
    check(streaks_mode(u8(Mode::TeamDeathmatch), u8(Mode::TeamBattle), u8(Mode::FreeForAll), u8(Mode::FreeForAll)) &&
              !streaks_mode(u8(Mode::TeamDeathmatch), u8(Mode::TeamBattle), u8(Mode::FreeForAll), u8(Mode::Domination)),
          "scorestreak table unchanged: TDM, Team Battle and FFA only (Domination has none)");
}

int main() {
    std::printf("Frontborne Domination self-test (patches 2380-2419)\n");
    test_mode_entry();
    test_capture_maths();
    test_scoring_and_end();
    test_flag_placement();
    test_bots();
    test_old_modes();
    std::printf("Result: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
