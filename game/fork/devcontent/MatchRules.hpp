// Non-BR match rules (Team Deathmatch and Search & Destroy): scorestreak thresholds and math,
// the air strike's area, the bomb carrier's reach and the S&D round flow. Shared by client and
// server so both draw and play the same numbers. The server is authoritative for every rule;
// the client only displays and requests (World/Objectives.cpp, World/Hud.cpp).
#pragma once

#include "Engine/Core/Math.hpp"
#include "Engine/Core/Types.hpp"

#include <array>
#include <cmath>
#include <cstddef>
#include <iterator>
#include <span>

namespace lsf {

using eng::u16;
using eng::u32;
using eng::u8;

// ── Scorestreaks (Team Deathmatch and Team Battle / Search & Destroy only) ────

// Earned by score: the first free slot takes the streak whose threshold the soldier's score
// crossed. Three slots; one is selected (cycled with a key) and used with a key.
inline constexpr int kStreakSlots = 3;

enum class Streak : u8 { None = 0, Recon, Supply, AirStrike, Sentry, Count };

struct StreakDef {
    const char* name;        // "Recon Drone"
    const char* short_name;  // "RECON" (the HUD's slot)
    u16 score;               // score that earns it (total in the match)
    float seconds;           // how long it acts (a strike: the warning before it lands)
    const char* about;       // one line for the HUD and notes
};

inline constexpr StreakDef kStreakDefs[] = {
    {"Recon Drone", "RECON", 10, 15.0f, "Reveals enemies on your radar for 15 s."},
    {"Supply Drop", "SUPPLY", 18, 0.0f, "Refills ammunition and adds 50 armour."},
    {"Air Strike", "STRIKE", 28, 4.0f, "Marks a strike: 4 s warning, then a blast."},
    {"Sentry Turret", "SENTRY", 40, 20.0f, "Places a turret that guards for 20 s."},
};
inline constexpr int kStreakCount = int(Streak::Count) - 1;
static_assert(std::size(kStreakDefs) == size_t(kStreakCount), "one streak def for each streak");

inline constexpr const StreakDef& streak_def(Streak s) {
    const int i = int(s) - 1;
    return kStreakDefs[i < 0 ? 0 : (i >= kStreakCount ? kStreakCount - 1 : i)];
}
inline constexpr const char* streak_name(Streak s) { return s == Streak::None ? "" : streak_def(s).name; }
inline constexpr u16 streak_score(Streak s) { return s == Streak::None ? 0 : streak_def(s).score; }

// The streak whose score threshold the soldier's score crossed from `before` to `after`
// (exclusive of before, inclusive of after): one kill can only cross one.
inline constexpr Streak streak_on_score(u16 before, u16 after) {
    for (int i = 0; i < kStreakCount; ++i)
        if (kStreakDefs[i].score > before && kStreakDefs[i].score <= after) return Streak(i + 1);
    return Streak::None;
}

// The first empty slot of a soldier's three, or -1 when all are taken.
inline constexpr int free_streak_slot(const std::array<u8, kStreakSlots>& slots) {
    for (int i = 0; i < kStreakSlots; ++i)
        if (slots[size_t(i)] == u8(Streak::None)) return i;
    return -1;
}

// The selected slot after cycling: the next one that holds a streak (unchanged when none do).
inline constexpr u8 cycle_streak_slot(const std::array<u8, kStreakSlots>& slots, u8 sel) {
    if (sel >= u8(kStreakSlots)) sel = 0;
    for (int k = 1; k <= kStreakSlots; ++k) {
        const u8 at = u8((int(sel) + k) % kStreakSlots);
        if (slots[size_t(at)] != u8(Streak::None)) return at;
    }
    return sel;
}

// The next streak's score after `score` (0: none left to earn yet in the table).
inline constexpr u16 next_streak_score(u16 score) {
    for (int i = 0; i < kStreakCount; ++i)
        if (kStreakDefs[i].score > score) return kStreakDefs[i].score;
    return 0;
}

// ── Streak effects and their numbers ──────────────────────────────────────────

inline constexpr float kReconSeconds = 15.0f;     // enemies on the owner's radar
inline constexpr int kSupplyPlate = 50, kPlateMax = 100;

inline constexpr float kStrikeWarn = 4.0f;        // seconds between the call and the blast
inline constexpr float kStrikeRadius = 900.0f;    // cm
inline constexpr int kStrikeDamageMax = 140, kStrikeDamageMin = 20;
inline constexpr float kStrikeMinRange = 300.0f, kStrikeMaxRange = 3500.0f;

// Where a strike called from `origin` aimed at `aim` lands: on the caller's level, no nearer
// than kStrikeMinRange and no further than kStrikeMaxRange across the floor.
inline eng::Vec3 strike_target(const eng::Vec3& origin, const eng::Vec3& aim) {
    float dx = aim.x - origin.x, dz = aim.z - origin.z;
    float d = std::sqrt(dx * dx + dz * dz);
    if (d < 1e-3f) dx = 0.0f, dz = 1.0f, d = 1.0f;
    const float reach = d < kStrikeMinRange ? kStrikeMinRange : (d > kStrikeMaxRange ? kStrikeMaxRange : d);
    const float k = reach / d;
    return eng::Vec3{origin.x + dx * k, origin.y, origin.z + dz * k};
}

// Damage at `dist` cm from the strike's centre: full at the middle, kStrikeDamageMin at the rim,
// 0 outside it.
inline int strike_damage_at(float dist) {
    if (dist < 0.0f || dist > kStrikeRadius) return 0;
    const float t = 1.0f - dist / kStrikeRadius;
    return int(std::lround(float(kStrikeDamageMin) + float(kStrikeDamageMax - kStrikeDamageMin) * t));
}

inline constexpr float kSentrySeconds = 20.0f;
inline constexpr float kSentryRange = 1100.0f;
inline constexpr float kSentryInterval = 0.5f;
inline constexpr int kSentryDamage = 12;

// ── Medals and assists ────────────────────────────────────────────────────────

inline constexpr u16 kAssistMinDamage = 40;     // damage that earns an assist
inline constexpr u16 kComebackKills = 2;        // times the victim had killed you before: bring them down
inline constexpr u16 kMultiKills = 3;           // the kill streak (seconds window) that earns Multi
inline constexpr float kMultiWindow = 3.0f;     // seconds between kills of one multi

// The multi-kill step a kill streak of `streak` reaches: 0 none, 2 Double kill, 3 Multi (triple),
// 4 Special Force (fourth and on).
inline constexpr u8 multi_kill_step(u16 streak) { return streak >= 4 ? 4 : streak >= 3 ? 3 : streak >= 2 ? 2 : 0; }

// Bringing down a soldier who had killed you kComebackKills or more times before.
inline constexpr bool comeback_kill(u16 prior_kills_by_victim) { return prior_kills_by_victim >= kComebackKills; }

// ── Search & Destroy (Team Battle, Blast mission) ─────────────────────────────

inline constexpr float kKitDefuseSeconds = 3.5f;   // a defender's defuse tool (every defender carries one)
inline constexpr float kBombPickupReach = 150.0f;  // cm from a dropped bomb an attacker takes it up

// The round ends on the round's own goal (the first side to `goal` rounds), or when the draw cap
// is reached: after twice the goal and one more round, the side with more rounds has the match.
inline constexpr bool sd_match_decided(u16 red_wins, u16 blue_wins, u8 goal, u8 rounds_played) {
    if (goal == 0) return true;
    return red_wins >= goal || blue_wins >= goal || rounds_played >= u16(2 * goal + 1);
}

// The side that has won the match on rounds: 1 Red, -1 Blue, 0 not decided yet (a tie at the cap
// is a draw).
inline constexpr int sd_match_winner(u16 red_wins, u16 blue_wins, u8 goal, u8 rounds_played) {
    if (!sd_match_decided(red_wins, blue_wins, goal, rounds_played)) return 0;
    return red_wins > blue_wins ? 1 : blue_wins > red_wins ? -1 : 0;
}

// When the sides swap (the attackers and defenders change over): after this many rounds have
// been played. 0: this game does not swap.
inline constexpr int sd_half_round(u8 goal) { return goal < 2 ? 0 : int(goal) - 1; }

// A match where scorestreaks are earned and used: Team Deathmatch, Team Battle (Search &
// Destroy) and Free-for-All. Never in Battle Royale, Training or the other game types.
inline constexpr bool streaks_mode(u8 mode_team_deathmatch, u8 mode_team_battle, u8 mode_free_for_all, u8 mode) {
    return mode == mode_team_deathmatch || mode == mode_team_battle || mode == mode_free_for_all;
}
// The original three arguments: no Free-for-All value (0xFF is no game type).
inline constexpr bool streaks_mode(u8 mode_team_deathmatch, u8 mode_team_battle, u8 mode) {
    return streaks_mode(mode_team_deathmatch, mode_team_battle, u8(0xFF), mode);
}

// ── Free-for-All ──────────────────────────────────────────────────────────────
// No teams: every soldier fights every other soldier, bots included. Every player has their own
// kills and score. The match ends when one soldier reaches the kill goal (30 by default) or the
// clock (10 minutes) runs out; the one winner is the best standing at that moment.

inline constexpr int kFfaScoreDefault = 30, kFfaScoreMin = 10, kFfaScoreMax = 100, kFfaScoreStep = 5;
inline constexpr int kFfaMinutesDefault = 10;

// The kill goal reached? (0: no goal, a practice game.)
inline constexpr bool ffa_goal_reached(u16 kills, int goal) { return goal > 0 && int(kills) >= goal; }

// Solo only: a Free-for-All queue or party takes single players, never a party of two or more.
inline constexpr bool ffa_solo_only(int party_size) { return party_size == 1; }

// Two soldiers in Free-for-All: every other soldier is an enemy, whatever side they came from.
inline constexpr bool ffa_are_enemies(u32 a, u32 b) { return a != b; }

// One soldier's Free-for-All standing: kills first, then score, then fewer deaths, then the lower
// id, so a full match always has exactly one winner.
struct FfaStanding {
    u32 id = 0;
    u16 kills = 0, deaths = 0, score = 0;
};
inline constexpr bool ffa_better(const FfaStanding& a, const FfaStanding& b) {
    if (a.kills != b.kills) return a.kills > b.kills;
    if (a.score != b.score) return a.score > b.score;
    if (a.deaths != b.deaths) return a.deaths < b.deaths;
    return a.id < b.id;
}
// The winning soldier's index in `standings`, or -1 when there are none.
inline int ffa_winner_index(std::span<const FfaStanding> standings) {
    int best = -1;
    for (size_t i = 0; i < standings.size(); ++i)
        if (best < 0 || ffa_better(standings[i], standings[size_t(best)])) best = int(i);
    return best;
}

}  // namespace lsf
