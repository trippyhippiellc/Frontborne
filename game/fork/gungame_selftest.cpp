// Frontborne Gun Game self-test (patches 2540-2579): the fixed real-weapon ladder, kill
// advance, knife demotion, ladder end and win, time-up standings, room seats and mode entry.
// Build from a prepared source tree (game root):
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/gungame_selftest.cpp
//     Shared/Game/{Rules,DevContent,Registry,Shop,Items,Wear,Movement,Modes,Navigation}.cpp
//     Shared/Engine/Physics/CollisionMesh.cpp
//     Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp -o gungame_selftest
#include "Game/GunGame.hpp"
#include "Game/Modes.hpp"
#include "Game/Rules.hpp"

#include <cstdio>
#include <set>
#include <string>

using namespace lsf;
namespace gg = lsf::gg;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static void test_mode_entry() {
    std::printf("Gun Game mode entry (Game/Rules.cpp, Game/Rules.hpp, Game/Modes.cpp):\n");
    const ModeInfo& m = mode_info(Mode::GunGame);
    check(std::string(mode_name(Mode::GunGame)) == "Gun Game", "the mode is named \"Gun Game\" (loading screen, HUD, results)");
    check(std::string(m.short_name) == "GG", "the short name is GG (server modes_off list)");
    check(!m.teams, "no teams: free-for-all");
    check(!m.rounds, "one long game, not rounds");
    check(m.respawn, "soldiers respawn");
    check(m.goal == GoalKind::None, "no score or kill goal: the knife kill wins");
    check(m.goal_default == 0 && m.goal_max == 0, "no score cap");
    check(m.minutes_default == 10 && m.minutes_default == gg::kMinutesDefault, "time limit default is 10 minutes");
    check(m.columns[0] && std::string(m.columns[0]) == "Gun", "scoreboard column is Gun");
    check(u8(Mode::GunGame) == 16 && u8(Mode::GunGame) < u8(Mode::Count), "Gun Game is enum value 16");
    check(gg::kMinPlayers == 8 && gg::kMaxPlayers == 12, "players are 8 to 12");
    check(gg::kLadderSize >= 12 && gg::kLadderSize <= 16, "the ladder has 12 to 16 guns");

    RoomSettings r;
    r.mode = Mode::GunGame;
    r.max_players = 12;
    r.goal = 50;
    r.minutes = 10;
    check(sanitize(r), "sanitize accepts a Gun Game room");
    check(r.max_players == 12 && r.goal == 0 && r.minutes == 10, "room keeps 12 seats, clears the score goal and keeps 10 minutes");
    r.max_players = 4;
    r.mode = Mode::GunGame;
    check(sanitize(r) && r.max_players == 8, "fewer than 8 seats clamp up to 8");
    r.max_players = 16;
    r.mode = Mode::GunGame;
    check(sanitize(r) && r.max_players == 12, "more than 12 seats clamp down to 12");
    r.max_players = 9;
    r.mode = Mode::GunGame;
    r.team_balance = true;
    check(sanitize(r) && r.max_players == 9 && !r.team_balance, "odd teamless room stays 9 seats; team balance is off");

    RoomSettings sel;
    sel.mode = Mode::KillConfirmed;
    step_game_type(sel, +1);
    check(sel.mode == Mode::GunGame, "the game type selector goes from Kill Confirmed to Gun Game");
    check(sel.goal == 0 && sel.minutes == 10, "selecting Gun Game sets no goal and a 10-minute clock");
    step_game_type(sel, +1);
    check(sel.mode == Mode::TeamBattle, "the selector wraps to Team Battle");

    MapRules dm_map;
    check(mode_offers(Mode::GunGame, dm_map), "offered on a Team Deathmatch map");
    MapRules horror_map;
    horror_map.horror = true;
    MapRules pirate_map;
    pirate_map.pirate = true;
    check(!mode_offers(Mode::GunGame, horror_map) && !mode_offers(Mode::GunGame, pirate_map), "not offered on one-mode maps");
    check(kProtocolVersion == 40, "protocol version is 40 (17 modes widen ChannelInfo/ServerGames mode masks to u32; no new message)");
}

static void test_ladder() {
    std::printf("The fixed ladder (Game/GunGame.hpp over Game/Rules.cpp weapons):\n");
    check(gg::ladder_valid(), "every ladder model exists in the real weapon table");
    std::set<std::string> models;
    std::set<WeaponClass> classes;
    for (int i = 0; i < gg::kLadderSize; ++i) {
        const WeaponDef* w = weapon_by_model(gg::kLadderModels[i]);
        check(w != nullptr, gg::kLadderModels[i]);
        if (!w) continue;
        models.insert(gg::kLadderModels[i]);
        classes.insert(w->klass);
        check(gg::weapon_id_at(i) == w->id, "weapon_id_at returns the table id");
        check(std::string(gg::weapon_name_at(i)) == w->name, "weapon_name_at returns the table name");
    }
    check(int(models.size()) == gg::kLadderSize, "no gun repeats on the ladder");
    check(weapon_by_model(gg::kLadderModels[0])->klass == WeaponClass::Pistol, "the ladder starts with a pistol (Glock23)");
    check(std::string(gg::kLadderModels[0]) == "glock23" && weapon_by_model(gg::kLadderModels[0])->id == 41, "first gun is the real Glock23 (id 41)");
    check(weapon_by_model(gg::kLadderModels[gg::kLastIndex])->klass == WeaponClass::Knife, "the ladder ends with the knife");
    check(std::string(gg::kLadderModels[gg::kLastIndex]) == "m9" && weapon_by_model(gg::kLadderModels[gg::kLastIndex])->id == 54, "last gun is the real M9 Knife (id 54)");
    check(classes.contains(WeaponClass::Pistol) && classes.contains(WeaponClass::Smg) && classes.contains(WeaponClass::Shotgun) &&
              classes.contains(WeaponClass::Rifle) && classes.contains(WeaponClass::MachineGun) && classes.contains(WeaponClass::Sniper) &&
              classes.contains(WeaponClass::Knife),
          "the ladder spans pistols, SMGs, shotgun, rifles, machine guns, snipers and the knife");
    check(gg::weapon_id_at(-5) == weapon_by_model("glock23")->id && gg::weapon_id_at(999) == weapon_by_model("m9")->id, "clamped indices stay on the ladder");
}

static void test_progression() {
    std::printf("Kill advance, knife demotion, ladder end and win:\n");
    // Kill advance: one kill moves one gun up; the last gun's kill wins at once.
    int idx = gg::kStartIndex;
    bool won_early = false;
    for (int k = 0; k < gg::kLastIndex; ++k) {
        const gg::KillResult r = gg::kill_result(idx);
        if (r.won) won_early = true;
        idx = r.index;
    }
    check(!won_early && idx == gg::kLastIndex, "13 kills move a player from the first gun to the knife without winning early");
    const gg::KillResult win = gg::kill_result(idx);
    check(win.won && win.index == gg::kLastIndex, "a kill with the knife (last gun) wins at once and does not advance");
    check(gg::kill_result(999).won && gg::kill_result(999).index == gg::kLastIndex, "a clamped last gun still wins");
    check(gg::next_index(0) == 1 && gg::next_index(gg::kLastIndex - 1) == gg::kLastIndex, "the HUD's next gun advances");
    check(gg::next_index(gg::kLastIndex) == -1, "there is no next gun past the knife");
    check(!gg::is_knife_index(gg::kLastIndex - 1) && gg::is_knife_index(gg::kLastIndex), "the knife is the last gun");

    // Knife demotion: death with the knife drops one gun; every other death keeps the gun.
    check(gg::death_index(gg::kLastIndex) == gg::kLastIndex - 1, "death with the knife drops one gun");
    check(gg::death_index(gg::kLastIndex - 1) == gg::kLastIndex - 1, "death with the second-last gun keeps it");
    for (int i = 0; i < gg::kLastIndex; ++i) check(gg::death_index(i) == i, "death with a gun other than the knife keeps it");
    check(gg::death_index(-3) == 0 && gg::death_index(999) == gg::kLastIndex - 1, "demotion clamps at both ends");

    // A knife death then another kill returns to the knife and the next kill wins.
    int after_drop = gg::death_index(gg::kLastIndex);
    const gg::KillResult back = gg::kill_result(after_drop);
    check(!back.won && back.index == gg::kLastIndex, "one kill after the knife demotion returns to the knife");
    check(gg::kill_result(back.index).won, "the following kill wins");
}

static void test_standings() {
    std::printf("Time-up winner and respawns:\n");
    const gg::Standing a{1, 5, 7, 3}, b{2, 5, 4, 1}, c{3, 6, 0, 9}, d{4, 5, 7, 2};
    check(gg::better(c, a) && gg::better(c, b) && gg::better(c, d), "the highest ladder gun wins when the clock runs out");
    check(gg::better(a, b), "level gun: more kills wins");
    check(gg::better(d, a), "level gun and kills: fewer deaths wins");
    check(gg::better(d, {4, 5, 7, 2}) == false, "an identical standing does not beat itself");
    check(mode_info(Mode::GunGame).respawn, "players respawn");
    check(gg::clamp_players(1) == 8 && gg::clamp_players(8) == 8 && gg::clamp_players(11) == 11 && gg::clamp_players(12) == 12 && gg::clamp_players(30) == 12,
          "room seats clamp to 8..12");
}

int main() {
    test_mode_entry();
    test_ladder();
    test_progression();
    test_standings();
    std::printf("gungame_selftest: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
