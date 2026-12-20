// Frontborne Gun Game (patches 2540-2579): free-for-all, 8 to 12 players, every soldier on the
// same ladder of real weapons, light to heavy, ending with the knife. One kill moves a soldier
// one gun up; a kill with the last gun (the knife) wins the match at once. A death with the knife
// drops the soldier one gun back. No loadouts, no attachments, random spawns.
//
// Every tunable and the whole ladder are in this one header. The server (Server/Source/Modes.cpp,
// Bots.cpp, Match.cpp), the client (World/Objectives.cpp, World/Hud.cpp) and the headless
// self-test (fork/gungame_selftest.cpp) use the same functions and the same ladder.
#pragma once

#include "Engine/Core/Math.hpp"
#include "Game/Rules.hpp"

#include <algorithm>
#include <array>
#include <cstddef>

namespace lsf::gg {

using eng::u16;
using eng::u32;
using eng::u8;
using eng::Vec3;

// ── The ladder (model ids from Shared/Game/Rules.cpp; light to heavy, knife last) ──
// 1 Glock23, 2 Beretta M92F, 3 MP5, 4 UZI, 5 SPAS-12, 6 M4A1, 7 AK-74, 8 Steyr AUG,
// 9 HK416, 10 M249, 11 Gatling Gun, 12 AWP, 13 CheyTac M200, 14 M9 Knife.
inline constexpr const char* kLadderModels[] = {
    "glock23",   // 0  Glock23 (pistol)
    "beretta",   // 1  Beretta M92F (pistol)
    "mp5",       // 2  MP5 (SMG)
    "uzi",       // 3  UZI (SMG)
    "spas12",    // 4  SPAS-12 (shotgun)
    "m4a1",      // 5  M4A1 (rifle)
    "ak74",      // 6  AK-74 (rifle)
    "aug",       // 7  Steyr AUG (rifle)
    "hk416",     // 8  HK416 (rifle)
    "m249",      // 9  M249 (light machine gun)
    "m134",      // 10 Gatling Gun (heavy machine gun)
    "awp",       // 11 AWP (sniper rifle)
    "m200",      // 12 CheyTac M200 (sniper rifle)
    "m9",        // 13 M9 Knife (melee: a kill with this wins)
};
inline constexpr int kLadderSize = int(std::size(kLadderModels));

// ── The mode's values (all tunables in one place) ─────────────────────────────

inline constexpr int kStartIndex = 0;
inline constexpr int kLastIndex = kLadderSize - 1;      // the knife
inline constexpr int kDemoteGuns = 1;                   // a death with the knife drops one gun
inline constexpr int kMinPlayers = 8, kMaxPlayers = 12; // room seats
inline constexpr int kMinutesDefault = 10;
inline constexpr int kKillsPerAdvance = 1;              // one kill, one gun up

// ── Pure rules ────────────────────────────────────────────────────────────────

inline int clamp_index(int index) { return std::clamp(index, 0, kLastIndex); }
inline bool is_knife_index(int index) { return clamp_index(index) == kLastIndex; }

// The weapon id on the ladder at `index` (kNoWeapon only if the weapon table is missing a row).
inline u16 weapon_id_at(int index) {
    const WeaponDef* w = weapon_by_model(kLadderModels[size_t(clamp_index(index))]);
    return w ? w->id : kNoWeapon;
}

inline const char* weapon_model_at(int index) { return kLadderModels[size_t(clamp_index(index))]; }

inline const char* weapon_name_at(int index) {
    const WeaponDef* w = weapon_by_model(weapon_model_at(index));
    return w ? w->name.c_str() : "?";
}

// What one kill with the gun at `index` does: the next index and whether it won the match.
// A kill with the knife (last gun) wins; it does not move past the end of the ladder.
struct KillResult {
    int index = 0;
    bool won = false;
};

inline KillResult kill_result(int index) {
    const int i = clamp_index(index);
    if (i >= kLastIndex) return KillResult{i, true};
    return KillResult{i + kKillsPerAdvance, false};
}

// What a death does to the gun index: holding the knife, one gun back; any other gun, unchanged.
inline int death_index(int index) {
    const int i = clamp_index(index);
    if (!is_knife_index(i)) return i;
    return clamp_index(i - kDemoteGuns);
}

// The next gun shown on the HUD; empty at the last gun (a kill wins instead).
inline int next_index(int index) {
    const int i = clamp_index(index);
    return i < kLastIndex ? i + 1 : -1;
}

inline bool ladder_valid() {
    for (int i = 0; i < kLadderSize; ++i)
        if (weapon_by_model(kLadderModels[i]) == nullptr) return false;
    return true;
}

// The winner when the clock runs out: the soldier furthest up the ladder, then kills, then
// fewer deaths, then the lower id.
struct Standing {
    u32 id = 0;
    int index = 0;
    u16 kills = 0, deaths = 0;
};

inline bool better(const Standing& a, const Standing& b) {
    if (a.index != b.index) return a.index > b.index;
    if (a.kills != b.kills) return a.kills > b.kills;
    if (a.deaths != b.deaths) return a.deaths < b.deaths;
    return a.id < b.id;
}

inline int clamp_players(int n) { return std::clamp(n, kMinPlayers, kMaxPlayers); }

}  // namespace lsf::gg
