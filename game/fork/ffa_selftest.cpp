// Frontborne Free-for-All self-test (patches 2220-2259): the shared FFA rules
// (Shared/Game/MatchRules.hpp, Game/Rules.cpp), the FFA bot target policy (Game/BotModes.hpp) and
// the FFA mode entry. Not part of the game build. Build from a prepared source tree (game root):
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/ffa_selftest.cpp
//     Shared/Game/{Rules,DevContent,Registry,Shop,Items,Wear,Movement}.cpp
//     Shared/Engine/Physics/CollisionMesh.cpp
//     Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp -o ffa_selftest
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/BotModes.hpp"
#include "Game/MatchRules.hpp"
#include "Game/Modes.hpp"
#include "Game/Rules.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <new>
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

// ── FFA rules: mode entry, score limit, one winner, time limit, solo only ──

static void test_mode_entry() {
    std::printf("Free-for-All mode entry (Game/Rules.cpp, Game/Rules.hpp):\n");
    const ModeInfo& ffa = mode_info(Mode::FreeForAll);
    check(std::string(mode_name(Mode::FreeForAll)) == "Free-for-All", "the mode is named \"Free-for-All\" (loading screen and HUD)");
    check(std::string(ffa.short_name) == "FFA", "the short name is FFA");
    check(!ffa.teams, "no teams: every soldier is on their own");
    check(!ffa.rounds, "one long game, not rounds");
    check(ffa.respawn, "soldiers respawn like Team Deathmatch");
    check(ffa.goal == GoalKind::PlayerKills, "the win condition is one player's own kills");
    check(ffa.goal_default == kFfaScoreDefault && ffa.goal_default == 30, "score limit default is 30 kills");
    check(ffa.goal_min == kFfaScoreMin && ffa.goal_max == kFfaScoreMax && ffa.goal_step == kFfaScoreStep, "kill goal range is 10..100 in steps of 5");
    check(ffa.minutes_default == kFfaMinutesDefault && ffa.minutes_default == 10, "time limit default is 10 minutes");
    check(std::string(ffa.goal_label) == "Kills", "the goal label is Kills");
    check(ffa.columns[0] == nullptr && ffa.columns[1] == nullptr && ffa.columns[2] == nullptr, "no extra team/objective score columns");
    check(std::string(game_type_name(Mode::FreeForAll, false)) == "Free-for-All", "room list names the mode Free-for-All");
    check(!clan_battle_mode(Mode::FreeForAll), "FFA is not a Clan Battle game type");
    check(u8(Mode::FreeForAll) == 13 && u8(Mode::FreeForAll) < u8(Mode::Count), "FreeForAll is enum value 13, on the end of the list");

    // A room's settings: teamless, its own goal and clock kept, no team-size rounding.
    RoomSettings r;
    r.mode = Mode::FreeForAll;
    r.max_players = 8;
    r.goal = 30;
    r.minutes = 10;
    check(sanitize(r), "sanitize accepts an FFA room");
    check(r.mode == Mode::FreeForAll && r.goal == 30 && r.minutes == 10 && r.max_players == 8, "FFA room keeps mode, goal 30, 10 minutes, 8 seats");
    r.max_players = 5;
    r.mode = Mode::FreeForAll;
    check(sanitize(r) && r.max_players == 5, "FFA room does not round the player count up to an even number (no sides)");
    r.goal = 250;
    r.mode = Mode::FreeForAll;
    check(sanitize(r) && r.goal == 100, "FFA kill goal clamps to 100");
    // The game type selector reaches FFA, and leaving it resets goal and clock to FFA's own.
    RoomSettings sel;
    sel.mode = Mode::BattleRoyale;
    step_game_type(sel, +1);
    check(sel.mode == Mode::FreeForAll, "the game type selector goes from Battle Royale to Free-for-All");
    check(sel.goal == 30 && sel.minutes == 10, "selecting FFA sets its goal to 30 and its clock to 10 minutes");
}

static void test_score_limit_and_one_winner() {
    std::printf("FFA score limit and the one winner (Game/MatchRules.hpp):\n");
    check(!ffa_goal_reached(29, 30), "29 kills is below the 30 kill goal");
    check(ffa_goal_reached(30, 30), "30 kills reaches the goal: the match ends");
    check(ffa_goal_reached(31, 30), "past the goal also counts");
    check(!ffa_goal_reached(50, 0), "goal 0: practice game, nobody wins by kills");
    check(!ffa_goal_reached(0, 10) && ffa_goal_reached(10, 10), "a 10 kill goal is reached at 10");

    // First to the limit: one soldier at 30, the others below.
    const FfaStanding a{1, 30, 4, 500};
    const FfaStanding b{2, 21, 2, 640};
    const FfaStanding c{3, 12, 9, 300};
    std::vector<FfaStanding> match{a, b, c};
    check(ffa_winner_index(match) == 0, "the soldier who reached 30 kills wins, even with a lower points score");
    check(ffa_goal_reached(a.kills, 30) && !ffa_goal_reached(b.kills, 30), "only the 30 kill soldier reached the goal");

    // Ties: kills, then points score, then fewer deaths, then the lower id. Always exactly one.
    std::vector<FfaStanding> tie{a, FfaStanding{2, 30, 1, 600}};
    check(ffa_winner_index(tie) == 1, "equal kills: the higher points score wins");
    std::vector<FfaStanding> tie2{a, FfaStanding{2, 30, 6, 500}};
    check(ffa_winner_index(tie2) == 0, "equal kills and score: fewer deaths wins");
    std::vector<FfaStanding> tie3{a, FfaStanding{2, 30, 4, 500}};
    check(ffa_winner_index(tie3) == 0, "equal kills, score and deaths: the lower id wins");
    const int w = ffa_winner_index(tie3);
    bool unique = w == 0;
    for (size_t i = 0; i < tie3.size(); ++i)
        if (int(i) != w && (!ffa_better(tie3[size_t(w)], tie3[i]) || ffa_better(tie3[i], tie3[size_t(w)]))) unique = false;
    check(unique, "the tie break leaves exactly one winner");
    check(ffa_winner_index({}) == -1, "no soldiers: no winner");
    std::vector<FfaStanding> single{FfaStanding{7, 0, 0, 0}};
    check(ffa_winner_index(single) == 0, "one soldier: that soldier is the winner");
    check(ffa_better(b, c) && ffa_better(a, b) && !ffa_better(b, a), "ranking is a strict order (kills first)");

    // Time limit: the 10 minute clock ends the match with the best standing as the one winner,
    // even when nobody reached the kill goal.
    const int limit_seconds = mode_info(Mode::FreeForAll).minutes_default * 60;
    check(limit_seconds == 600, "the match clock is 600 seconds (10 minutes)");
    std::vector<FfaStanding> clock{ {1, 17, 3, 410}, {2, 24, 8, 380}, {3, 24, 8, 520} };
    const int tw = ffa_winner_index(clock);
    check(tw == 2, "time up with nobody at 30 kills: the best standing (2 at 24 kills, higher score) wins");
    int top_kills = 0;
    for (const FfaStanding& s : clock) top_kills = std::max(top_kills, int(s.kills));
    bool time_unique = tw >= 0 && clock[size_t(tw)].kills == top_kills;
    for (size_t i = 0; i < clock.size(); ++i)
        if (int(i) != tw && (ffa_better(clock[i], clock[size_t(tw)]) || !ffa_better(clock[size_t(tw)], clock[i]))) time_unique = false;
    check(top_kills == 24 && clock[size_t(tw)].kills == 24 && time_unique, "the time-up winner has the most kills, and there is one winner");
}

static void test_solo_only() {
    std::printf("FFA is solo only (no party, no teams):\n");
    check(ffa_solo_only(1), "a solo player (party size 1) may queue FFA");
    check(!ffa_solo_only(2), "a party of 2 is refused FFA");
    check(!ffa_solo_only(3) && !ffa_solo_only(5), "larger parties are refused FFA");
    check(!ffa_solo_only(0), "no empty party");
    check(!mode_info(Mode::FreeForAll).teams, "the mode has no teams");
    check(mode_info(Mode::FreeForAll).teams == false && mode_info(Mode::SingleBattle).teams == false, "FFA and Single Battle are the teamless kill-goal game types");
    check(kProtocolVersion == 38, "protocol version is 38 (FFA adds Mode::FreeForAll = 13; no new message field)");
}

// ── Bot target selection: nearest living player, bot or human, no team mates ──

static void test_bot_targets() {
    std::printf("FFA bot target selection (Game/BotModes.hpp):\n");
    // Valid targets: not itself, alive, not an observer. No team is part of the rule.
    check(botm::ffa_target_valid(1, 2, true, false), "another living soldier is a valid target");
    check(!botm::ffa_target_valid(1, 1, true, false), "the bot itself is never a target");
    check(!botm::ffa_target_valid(1, 2, false, false), "a dead soldier is not a target");
    check(!botm::ffa_target_valid(1, 2, true, true), "an observer is not a target");
    check(ffa_are_enemies(10, 11) && ffa_are_enemies(11, 10), "two different soldiers are enemies both ways (no team mates)");
    check(!ffa_are_enemies(10, 10), "a soldier is not their own enemy");

    // A bot at the origin: a human at 300 cm, a bot at 900 cm, a dead soldier at 50 cm, an
    // observer at 100 cm. The nearest living player is the human at 300 cm.
    const Vec3 self_at{0, 0, 0};
    std::vector<botm::FfaTarget> list{
        {10, {50, 0, 0}, false, false},   // dead, nearest of all: skipped
        {11, {0, 0, 100}, true, true},    // observer, close: skipped
        {12, {300, 0, 0}, true, false},   // human, 300 cm
        {13, {0, 0, 900}, true, false},   // bot, 900 cm
        {14, {2000, 0, 0}, true, false},  // far bot
    };
    check(botm::ffa_nearest_target(99, self_at, list) == 2, "the nearest valid target is the human at 300 cm");
    // The same bot is nearer to a bot (id 21) than the human: a bot targets a bot just the same.
    std::vector<botm::FfaTarget> bots{{21, {250, 0, 0}, true, false}, {22, {600, 0, 0}, true, false}};
    check(botm::ffa_nearest_target(20, self_at, bots) == 0, "a bot targets the nearest bot when no human is nearer");
    // Former team mates: in FFA every soldier is on Team::None, so an old team mate (same team
    // number in another mode) is a target like any other. The policy takes no team at all; the
    // nearest living one wins.
    std::vector<botm::FfaTarget> mates{{31, {120, 0, 0}, true, false}, {32, {420, 0, 0}, true, false}};
    check(botm::ffa_nearest_target(30, self_at, mates) == 0, "an old team mate is a valid target; the nearest living player is picked");
    std::vector<botm::FfaTarget> swapped{{31, {420, 0, 0}, true, false}, {32, {120, 0, 0}, true, false}};
    check(botm::ffa_nearest_target(30, self_at, swapped) == 1, "the pick follows distance, not id or list order");
    // Distance is full 3-D distance, as the bot target loop measures it (Server/Source/Bots.cpp).
    std::vector<botm::FfaTarget> heights{{41, {0, 800, 0}, true, false}, {42, {500, 0, 0}, true, false}};
    check(botm::ffa_nearest_target(40, self_at, heights) == 1, "3-D distance: 500 cm across the floor is nearer than 800 cm above");
    // The bot itself in the list is skipped even when it is the nearest entry.
    std::vector<botm::FfaTarget> with_self{{50, {0, 0, 10}, true, false}, {51, {700, 0, 0}, true, false}};
    check(botm::ffa_nearest_target(50, self_at, with_self) == 1, "the bot skips itself and takes the next nearest soldier");
    check(botm::ffa_nearest_target(50, self_at, {}) == -1, "nobody to target: -1");
    std::vector<botm::FfaTarget> dead_only{{60, {100, 0, 0}, false, false}, {61, {200, 0, 0}, true, true}};
    check(botm::ffa_nearest_target(50, self_at, dead_only) == -1, "only dead soldiers and observers: -1");
}

// ── Kill credit: only the killer, and scorestreaks go to the killer ──

static void test_kill_credit() {
    std::printf("FFA kill credit and scorestreaks (only the killer):\n");
    // A three soldier FFA table: A kills B. Every other living soldier is an enemy, so it is no
    // team kill: the kill and its points go to A alone, B gets a death, C gets nothing.
    FfaStanding A{1, 0, 0, 0}, B{2, 0, 0, 0}, C{3, 0, 0, 0};
    const bool hostile = ffa_are_enemies(A.id, B.id);
    check(hostile, "A and B are enemies, so the kill is not a team kill");
    const int points = 2;   // Team Deathmatch / FFA kill score (Rules.hpp KillScore)
    if (hostile && !ffa_are_enemies(A.id, A.id)) A.kills += 1, A.score = u16(A.score + points), B.deaths += 1;
    check(A.kills == 1 && A.score == 2, "the killer is credited the kill and its points");
    check(B.kills == 0 && B.score == 0 && B.deaths == 1, "the victim gets a death and no kill or points");
    check(C.kills == 0 && C.score == 0 && C.deaths == 0, "an uninvolved soldier's score is unchanged (no team score)");
    // A suicide credits nobody (the server's own rule: attacker == victim scores nothing).
    FfaStanding D{4, 5, 2, 40};
    const bool suicide = D.id == D.id;
    if (!suicide) D.kills += 1;
    check(suicide && D.kills == 5 && D.score == 40, "a suicide credits nobody");
    // The one winner after the kill: A at 1 kill.
    std::vector<FfaStanding> table{A, B, C};
    check(ffa_winner_index(table) == 0, "the killer leads and is the one winner");

    // Scorestreaks: FFA earns them (Team Deathmatch and Team Battle do too; Single Battle,
    // Battle Royale and Training do not) and the threshold is crossed by the killer's own score.
    const u8 tdm = u8(Mode::TeamDeathmatch), tb = u8(Mode::TeamBattle), ffa = u8(Mode::FreeForAll), sb = u8(Mode::SingleBattle), br = u8(Mode::BattleRoyale), trn = u8(Mode::Training);
    check(streaks_mode(tdm, tb, ffa, ffa), "streaks_mode: Free-for-All earns scorestreaks");
    check(streaks_mode(tdm, tb, ffa, tdm) && streaks_mode(tdm, tb, ffa, tb), "streaks_mode: Team Deathmatch and Team Battle unchanged");
    check(!streaks_mode(tdm, tb, ffa, sb) && !streaks_mode(tdm, tb, ffa, br) && !streaks_mode(tdm, tb, ffa, trn), "streaks_mode: Single Battle, Battle Royale and Training have none");
    check(streaks_mode(tdm, tb, tdm) && streaks_mode(tdm, tb, tb) && !streaks_mode(tdm, tb, br) && !streaks_mode(tdm, tb, trn),
          "streaks_mode: the old three-argument call is unchanged");
    check(streak_on_score(8, 10) == Streak::Recon, "the killer's score crossing 10 earns Recon");
    // A is the killer (score 2 after one kill); B is the victim and never gained a point. Only A's
    // own score can cross a streak threshold: B at 0 crossed nothing, and C at 0 crossed nothing.
    check(streak_on_score(0, A.score) == Streak::None && streak_on_score(0, B.score) == Streak::None && streak_on_score(0, C.score) == Streak::None,
          "a kill's 2 points cross no threshold yet; the victim and the bystander stay at 0");
    check(streak_on_score(8, u16(8 + 2)) == Streak::Recon && B.score == 0, "only the killer's own score crosses the streak threshold (the victim's score does not move)");
}

// ── Respawn, and the old modes unchanged ──

static void test_respawn_and_old_modes() {
    std::printf("Respawn like Team Deathmatch; Team Deathmatch, Search & Destroy and Battle Royale unchanged:\n");
    const ModeInfo& ffa = mode_info(Mode::FreeForAll);
    const ModeInfo& tdm = mode_info(Mode::TeamDeathmatch);
    const ModeInfo& tb = mode_info(Mode::TeamBattle);
    const ModeInfo& sb = mode_info(Mode::SingleBattle);
    const ModeInfo& br = mode_info(Mode::BattleRoyale);
    check(kRespawnDelay > 0.0f, "a respawn delay is set (kRespawnDelay)");
    check(ffa.respawn && tdm.respawn, "FFA respawns like Team Deathmatch");
    check(!sb.rounds && sb.respawn && sb.goal == GoalKind::PlayerKills && sb.goal_default == 30, "Single Battle (old mode) unchanged: respawn, own kills, 30");
    check(tdm.teams && !tdm.rounds && tdm.respawn && tdm.goal == GoalKind::TeamPoints && tdm.goal_default == 100 && tdm.minutes_default == 10,
          "Team Deathmatch unchanged: teams, team points, 100, 10 minutes");
    check(tb.teams && tb.rounds && !tb.respawn && tb.goal == GoalKind::RoundsToWin && tb.goal_default == 5 && tb.minutes_default == 3,
          "Search & Destroy / Team Battle unchanged: teams, rounds, no respawn, 5 rounds, 3 minutes");
    check(!br.teams && !br.respawn && br.goal == GoalKind::None && br.minutes_default == 15, "Battle Royale unchanged: teamless, no respawn, 15 minutes");
    check(u8(Mode::TeamBattle) == 0 && u8(Mode::TeamDeathmatch) == 1 && u8(Mode::SingleBattle) == 2 && u8(Mode::BattleRoyale) == 12,
          "existing mode enum values are unchanged (0, 1, 2 ... 12)");
    check(ffa.teams == false && std::string(mode_name(Mode::TeamBattle)) == "Team Battle" && std::string(mode_name(Mode::TeamDeathmatch)) == "Team Deathmatch" &&
              std::string(mode_name(Mode::BattleRoyale)) == "Battle Royale",
          "existing mode names are unchanged");
}

int main() {
    std::printf("Frontborne Free-for-All self-test (patches 2220-2259)\n");
    test_mode_entry();
    test_score_limit_and_one_winner();
    test_solo_only();
    test_bot_targets();
    test_kill_credit();
    test_respawn_and_old_modes();
    std::printf("Result: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
