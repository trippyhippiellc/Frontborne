// Frontborne Capture the Flag (Phase 0, patches 2973+): two flags, capture in the enemy base,
// flag return, timed match with a score limit. Pure rules shared by server, client and bots.
#pragma once
#include "Game/Rules.hpp"
#include <cmath>
namespace lsf::ctf {
inline constexpr int kFlagCount = 2;          // 0 Red base flag, 1 Blue base flag
inline constexpr float kPickupRadius = 180.0f; // cm to take or return a flag
inline constexpr float kBaseRadius = 450.0f;   // cm: carrier inside own base captures
inline constexpr u8 kScoreDefault = 5;         // captures to win
inline constexpr u8 kScoreMin = 1, kScoreMax = 15, kScoreStep = 1;
inline constexpr u8 kMinutesDefault = 10;
inline constexpr float kFallbackSpread = 1800.0f;
enum class FlagState : u8 { Home = 0, Carried = 1, Dropped = 2 };
struct Flag {
    Team owner = Team::None;
    FlagState state = FlagState::Home;
    eng::Vec3 at{}, home{};
    u32 carrier = 0;
};
inline bool in_radius(const eng::Vec3& a, const eng::Vec3& b, float r) {
    return std::sqrt((a.x - b.x) * (a.x - b.x) + (a.z - b.z) * (a.z - b.z)) <= r && std::fabs(a.y - b.y) <= 300.0f;
}
// Which flag a bot on `team` should go to (index 0/1), or -1 to keep fighting/hold.
// Half the bots (odd id) defend their own flag; the rest attack the enemy flag. If own flag is
// dropped, all bots on the team go return it first. A carrier goes to its own base.
inline int bot_target(u32 id, Team team, int own_state, int enemy_state, bool self_carries) {
    if (team != Team::Red && team != Team::Blue) return -1;
    if (self_carries) return -2;               // -2: own base
    if (own_state == int(FlagState::Dropped)) return team == Team::Red ? 0 : 1;
    if ((id & 1u) != 0u) return team == Team::Red ? 0 : 1;   // defender
    return team == Team::Red ? 1 : 0;                         // attacker
}
inline Team winner(int red, int blue) { return red > blue ? Team::Red : blue > red ? Team::Blue : Team::None; }
inline bool cap_reached(int red, int blue, int goal) { return goal > 0 && (int(red) >= goal || int(blue) >= goal); }
}  // namespace lsf::ctf
