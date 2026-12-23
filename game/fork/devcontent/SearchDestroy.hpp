// Frontborne Search and Destroy (Phase 0, patches 2973+): attackers plant, defenders defuse,
// no respawn inside a round, first side to 4 rounds of 7. Pure rules shared by server, client, bots.
#pragma once
#include "Game/Rules.hpp"
namespace lsf::sd {
inline constexpr u8 kRoundsToWin = 4;        // first side to 4 rounds (4 of 7)
inline constexpr u8 kMaxRounds = 7;          // hard cap: 7 rounds played
inline constexpr u8 kRoundMinutes = 2;       // per-round clock
inline constexpr u8 kMinRounds = 1, kMaxGoal = 7;
inline constexpr float kAttackPlantSeconds = 5.0f;  // plant time
inline constexpr float kFuseSeconds = 35.0f;        // planted fuse
inline constexpr float kDefuseSeconds = 3.5f;       // defender kit defuse
inline constexpr bool is_attacker(Team t) { return t == Team::Red; }
inline constexpr const char* kName = "Search and Destroy";
inline constexpr const char* kShort = "S&D";
}  // namespace lsf::sd
