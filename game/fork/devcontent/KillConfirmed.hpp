// Frontborne Kill Confirmed (patches 2540-2579): a killed soldier drops a dog tag where he fell.
// The other side takes it to confirm the kill; his own side takes it to deny the enemy. Tags
// time out after ten seconds. Every tunable of the mode is in this one header.
//
// The server (Server/Source/Modes.cpp kc_tick, mode_kill, Match.cpp), the client
// (World/Objectives.cpp, World/Hud.cpp) and the headless self-test (fork/killconfirmed_selftest.cpp)
// share these pure helpers. Nothing here allocates and nothing keeps hidden state; the server is
// authoritative for every rule.
#pragma once

#include "Engine/Core/Math.hpp"
#include "Game/Rules.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>

namespace lsf::kc {

using eng::u16;
using eng::u32;
using eng::u8;
using eng::Vec3;

// ── The mode's values (all tunables in one place) ─────────────────────────────

inline constexpr float kTagLifetimeSeconds = 10.0f;   // a tag lies on the ground this long
inline constexpr float kTagPickupRadius = 150.0f;     // cm: a living soldier this near takes it (1.5 m)
inline constexpr float kTagHeight = 120.0f;           // cm up/down: one floor, not the storey above
inline constexpr int kConfirmPoints = 1;              // enemy tag: +1 team score
inline constexpr int kDenyPoints = 1;                 // own tag: +1 team score
inline constexpr int kPlayerPoints = 1;               // the collector's own score for either pickup
inline constexpr int kConfirmExtra = 0;               // ScoreRow extra[0]: Confirms
inline constexpr int kDenyExtra = 1;                  // ScoreRow extra[1]: Denies
inline constexpr int kMaxLiveTags = 24;               // hard cap on tags on the floor at once
inline constexpr int kScoreCapDefault = 75;           // the score cap a room starts with
inline constexpr int kScoreCapMin = 25, kScoreCapMax = 200, kScoreCapStep = 25;   // u8 in RoomSettings::goal
inline constexpr int kMinutesDefault = 10;            // the clock a room starts with
inline constexpr int kScorePerPickup = 1;             // the team's score from one tag
inline constexpr float kBotSeekRadius = 1400.0f;      // cm: a bot goes for a tag this close
inline constexpr float kBotSafeEnemyDistance = 700.0f; // cm: no seen enemy this close while collecting
inline constexpr float kBotMinHealth = 0.35f;         // share of full health: below it, fight first
inline constexpr float kBotTagStopRadius = 110.0f;    // cm: a bot stops inside this share

// ── Pure rules ────────────────────────────────────────────────────────────────

// A suicide drops no tag; every other death (by an enemy, a team kill or a fall) drops one.
inline bool tag_drops(bool suicide) { return !suicide; }

// Whether a tag at `until` has timed out at `now`.
inline bool tag_expired(double now, double until) { return now >= until; }

// Seconds a tag has left (never negative).
inline float tag_remaining(double now, double until) { return float(std::max(0.0, until - now)); }

// Enemies confirm; the victim's own side denies. Teams are Team::Red (0) and Team::Blue (1).
inline bool enemy_tag(Team victim_team, Team collector) { return victim_team != collector; }

// What one pickup gives: team points and the collector's own score, and whether it was a deny.
struct Pickup {
    int team_points = 0;
    int player_points = 0;
    bool deny = false;
};

inline Pickup pickup_result(Team victim_team, Team collector) {
    const bool own = !enemy_tag(victim_team, collector);
    return Pickup{own ? kDenyPoints : kConfirmPoints, kPlayerPoints, own};
}

// The index of the oldest tag to evict before adding one more at `count` live tags: 0 (oldest)
// when at the cap, -1 when there is room. `times_left` is each tag's remaining lifetime; the
// first one written is treated as the oldest on a tie.
inline int evict_index(int count, const float* times_left) {
    if (count < kMaxLiveTags) return -1;
    int oldest = 0;
    for (int i = 1; i < count; ++i)
        if (times_left[i] < times_left[oldest]) oldest = i;
    return oldest;
}

// Whether a living soldier at `soldier` takes a tag at `tag` this tick: inside the pickup radius
// on the floor plane and within one storey vertically, on a real side (not an observer).
inline bool can_pick_up(const Vec3& soldier, const Vec3& tag, Team who) {
    if (who != Team::Red && who != Team::Blue) return false;
    const float dx = soldier.x - tag.x, dz = soldier.z - tag.z;
    if (dx * dx + dz * dz > kTagPickupRadius * kTagPickupRadius) return false;
    return std::fabs(soldier.y - tag.y) <= kTagHeight;
}

// A bot goes for a tag when it is close enough, healthy enough and no seen enemy is too near.
inline bool bot_should_seek(float distance, float health_fraction, float nearest_seen_enemy, bool seen_enemy) {
    if (distance > kBotSeekRadius) return false;
    if (health_fraction < kBotMinHealth) return false;
    if (seen_enemy && nearest_seen_enemy < kBotSafeEnemyDistance) return false;
    return true;
}

inline bool bot_at_tag(const Vec3& soldier, const Vec3& tag) {
    const float dx = soldier.x - tag.x, dz = soldier.z - tag.z;
    return dx * dx + dz * dz <= kBotTagStopRadius * kBotTagStopRadius;
}

inline bool cap_reached(int red, int blue, int goal) { return red >= goal || blue >= goal; }

inline Team winner(int red, int blue) { return red > blue ? Team::Red : blue > red ? Team::Blue : Team::None; }

}  // namespace lsf::kc
