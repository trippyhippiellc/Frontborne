// Frontborne Domination (patches 2380-2419): three flags, capture over time, points a second for
// every flag held, first side to the score cap or the best score when the clock runs out.
//
// Every tunable of the mode is in this one header (kFlagCount .. kBotStopFraction below), so the
// numbers can be changed in one place. The server (Server/Source/Modes.cpp dom_tick, Bots.cpp),
// the client (World/Objectives.cpp, World/Hud.cpp) and the headless self-test
// (fork/domination_selftest.cpp) all call the same small pure functions here.
//
// Nothing here allocates and nothing keeps hidden state: the caller passes in what it knows
// (how many soldiers of each side stand on the point, the flags' owners, the bots' claims) and
// gets back what the rule says. The server is authoritative for every rule.
#pragma once

#include "Engine/Core/Math.hpp"
#include "Game/Rules.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <span>
#include <string_view>

namespace lsf::dom {

using eng::u16;
using eng::u32;
using eng::u8;
using eng::Vec3;

// ── The mode's values (all tunables in one place) ─────────────────────────────

inline constexpr int kFlagCount = 3;              // flags A, B, C
inline constexpr float kFlagRadius = 600.0f;      // cm: a soldier this near a flag counts (about 6 m)
inline constexpr float kFlagHeight = 300.0f;      // cm up or down a flag still counts (one floor)
inline constexpr float kCaptureSeconds = 10.0f;   // one soldier takes a neutral flag in this long
inline constexpr float kNeutraliseSeconds = 6.0f; // one soldier makes an enemy flag neutral in this long
inline constexpr float kCrowdBonus = 0.25f;       // extra capture speed for each soldier past the first
inline constexpr int kCrowdMax = 4;               // the most soldiers counted on one point
inline constexpr float kDecayFactor = 0.5f;       // progress lost each second when nobody is on the point (share of the rate)
inline constexpr float kScoreTickSeconds = 1.0f;  // the score comes once a second
inline constexpr int kPointsPerFlag = 1;          // points per held flag per second
inline constexpr int kScoreCapDefault = 200;      // the score cap a room starts with
inline constexpr int kScoreCapMin = 50, kScoreCapMax = 250, kScoreCapStep = 25;   // u8 in RoomSettings::goal
inline constexpr int kMinutesDefault = 10;        // the clock a room starts with
inline constexpr int kMaxBotAttackers = 2;        // bots that may claim one flag (never more)
inline constexpr float kFallbackSpread = 1800.0f; // cm from the map centre to each outer flag
inline constexpr float kBotStopFraction = 0.75f;  // bots stop inside this share of the radius
// The first protocol version that carries the mode: Mode::Domination = 14, Objective::Flag and
// the three ModeEvent kinds travel in bytes protocol 39 already has. The self-test reads the
// shared kProtocolVersion (Game/Rules.hpp) and this one value, never a second number.
inline constexpr u32 kMinProtocolVersion = 39;

// Seconds before the match clock runs out when the score is shown as close: the HUD's own warn
// colour covers the clock; no extra constant is needed.

// ── Capture maths ─────────────────────────────────────────────────────────────

// Capture speed multiplier for a side with `friends` on the point while `enemies` of the other
// side are there too: 0 when contested (both sides inside: the progress is frozen), 1 for one
// soldier and a little more for each extra soldier (up to kCrowdMax).
inline float capture_speed(int friends, int enemies) {
    if (friends <= 0 || enemies > 0) return 0.0f;
    const int n = std::min(friends, kCrowdMax);
    return 1.0f + kCrowdBonus * float(n - 1);
}

// What one step of the capture maths did to a flag.
enum class Step : u8 { None = 0, Progress, Contested, Captured, Neutralised };

// One flag's capture state: who owns it, who is taking it, how far the take has got (0..1) and
// whether both sides are on it now.
struct FlagState {
    Team owner = Team::None;
    Team taker = Team::None;   // the side on the point, capturing or neutralising
    float progress = 0.0f;     // 0..1
    bool contested = false;    // both sides inside
};

// Advance one flag by `dt` seconds with `reds` and `blues` living soldiers inside its radius.
//  - both sides inside: contested, the progress is frozen;
//  - one side inside and it owns the flag: any enemy progress falls back to 0;
//  - one side inside and the flag is neutral: it captures (kCaptureSeconds, faster with more);
//  - one side inside and the other side owns it: it neutralises it first (kNeutraliseSeconds);
//    the flag is neutral then, and the next step starts to capture it;
//  - nobody inside: the progress falls back slowly (kDecayFactor of the rate).
inline Step step_flag(FlagState& f, int reds, int blues, float dt) {
    reds = std::max(0, reds);
    blues = std::max(0, blues);
    f.contested = reds > 0 && blues > 0;
    if (f.contested) return Step::Contested;
    if (reds == 0 && blues == 0) {
        if (f.progress <= 0.0f) {
            f.progress = 0.0f;
            f.taker = Team::None;
            return Step::None;
        }
        const float rate = f.owner == Team::None ? kCaptureSeconds : kNeutraliseSeconds;
        f.progress = std::max(0.0f, f.progress - kDecayFactor * std::max(0.0f, dt) / rate);
        if (f.progress <= 0.0f) f.taker = Team::None;
        return f.progress > 0.0f ? Step::Progress : Step::None;
    }
    const Team team = reds > 0 ? Team::Red : Team::Blue;
    const int friends = team == Team::Red ? reds : blues;
    const float speed = capture_speed(friends, 0);
    if (f.owner == team) {
        // Defenders on their own flag push an enemy take back to nothing.
        if (f.progress > 0.0f) {
            f.progress = std::max(0.0f, f.progress - speed * std::max(0.0f, dt) / kNeutraliseSeconds);
            if (f.progress <= 0.0f) f.taker = Team::None;
            return f.progress > 0.0f ? Step::Progress : Step::None;
        }
        f.taker = Team::None;
        return Step::None;
    }
    if (f.taker != team) {
        // Another side's partial take (or nobody's) is lost when this side arrives.
        f.taker = team;
        f.progress = 0.0f;
    }
    const float d = std::max(0.0f, dt);
    if (f.owner == Team::None) {
        f.progress += speed * d / kCaptureSeconds;
        if (f.progress >= 1.0f) {
            f.owner = team;       // f.taker stays `team`: who took it
            f.progress = 0.0f;
            return Step::Captured;
        }
    } else {
        f.progress += speed * d / kNeutraliseSeconds;
        if (f.progress >= 1.0f) {
            f.owner = Team::None; // f.taker stays `team`: who neutralised it
            f.progress = 0.0f;
            return Step::Neutralised;
        }
    }
    return Step::Progress;
}

// Is a soldier at `feet` inside the flag's radius? Flat distance only (line of sight is not
// needed), with `height` cm of floor tolerance.
inline bool inside_flag(const Vec3& feet, const Vec3& at, float radius = kFlagRadius, float height = kFlagHeight) {
    const float dx = feet.x - at.x, dz = feet.z - at.z;
    return dx * dx + dz * dz <= radius * radius && std::fabs(feet.y - at.y) <= height;
}

// ── Scoring ───────────────────────────────────────────────────────────────────

// Points one team gets at one scoring tick for the `held` flags it owns.
inline int tick_points(int held) { return std::max(0, held) * kPointsPerFlag; }

// The score cap reached by either side? (goal 0: no cap, a practice game.)
inline bool cap_reached(u16 red, u16 blue, int goal) {
    return goal > 0 && (int(red) >= goal || int(blue) >= goal);
}

// The winning side at the end: the higher score; on a tie the side holding more flags; a tie in
// both is a draw (Team::None).
inline Team winner(u16 red, u16 blue, int red_flags, int blue_flags) {
    if (red != blue) return red > blue ? Team::Red : Team::Blue;
    if (red_flags != blue_flags) return red_flags > blue_flags ? Team::Red : Team::Blue;
    return Team::None;
}

// ── Flag placement ────────────────────────────────────────────────────────────

// The flags when a map gives no dom_points: the map centre (B) and two flags mirrored across
// the main lane (A and C), `spread` cm either side of the lane through the centre. `lane` is
// the flat direction from one side's spawns to the other's (only its XZ direction is used).
struct FlagPoints {
    Vec3 at[kFlagCount]{};
};

inline FlagPoints fallback_flags(const Vec3& centre, const Vec3& lane, float spread = kFallbackSpread) {
    float lx = lane.x, lz = lane.z;
    float d = std::sqrt(lx * lx + lz * lz);
    if (d < 1e-4f) {
        lx = 1.0f, lz = 0.0f, d = 1.0f;
    }
    lx /= d, lz /= d;
    const float px = -lz, pz = lx;   // across the lane
    FlagPoints out{};
    out.at[1] = centre;
    out.at[0] = Vec3{centre.x - px * spread, centre.y, centre.z - pz * spread};
    out.at[2] = Vec3{centre.x + px * spread, centre.y, centre.z + pz * spread};
    return out;
}

// A flag's letter: 0 -> 'A', 1 -> 'B', 2 -> 'C'.
inline char flag_letter(int index) { return char('A' + ((index % kFlagCount) + kFlagCount) % kFlagCount); }

// The numeric index of a named point: "dom_a" / "dom_b" / "dom_c" -> 0 / 1 / 2, else -1.
inline int named_flag_index(std::string_view name) {
    if (name.size() != 5) return -1;
    if (name[0] != 'd' && name[0] != 'D') return -1;
    if (name[1] != 'o' && name[1] != 'O') return -1;
    if (name[2] != 'm' && name[2] != 'M') return -1;
    if (name[3] != '_') return -1;
    const char c = name[4];
    if (c < 'a' || c >= 'a' + kFlagCount) return -1;
    return int(c - 'a');
}

// ── Bots ──────────────────────────────────────────────────────────────────────

// A bot's job in Domination: a third attack the enemy-held flag nearest it, a third hold one of
// its own flags, a third push the neutral flag.
enum class BotRole : u8 { Attack = 0, Defend = 1, Push = 2 };

// The role of a bot by its id: every third bot takes the next role, so each third of a team's
// bots has one job.
inline BotRole bot_role(u32 id) { return BotRole(id % 3); }

struct BotFlag {
    Team owner = Team::None;
    Vec3 at{};
};

inline float flat_distance(const Vec3& a, const Vec3& b) {
    const float dx = a.x - b.x, dz = a.z - b.z;
    return std::sqrt(dx * dx + dz * dz);
}

// How much a role wants a flag of this owner: 0 its own job, 1 the next best, 2 the last
// resort (so a bot whose job's flags are all claimed still defends or attacks somewhere).
inline int role_preference(BotRole role, Team team, Team owner) {
    const bool own = owner == team;
    const bool neutral = owner == Team::None;
    switch (role) {
        case BotRole::Attack: return !own && !neutral ? 0 : neutral ? 1 : 2;
        case BotRole::Defend: return own ? 0 : neutral ? 1 : 2;
        default: return neutral ? 0 : !own ? 1 : 2;   // Push
    }
}

// The flag a bot of `role` on `team` at `self` should go to: the wanted flag nearest it among
// those whose `claims` (bots already on their way, one per flag) are below kMaxBotAttackers.
// -1 when every flag is full. A `claims` entry at or above kMaxBotAttackers is skipped, so no
// flag ever gets more than two bots.
inline int pick_flag(BotRole role, Team team, const Vec3& self, std::span<const BotFlag> flags, std::span<const u8> claims) {
    int best = -1, best_pref = 99;
    float best_d = 1e30f;
    const size_t n = std::min(flags.size(), claims.size());
    for (size_t i = 0; i < n; ++i) {
        if (claims[i] >= u8(kMaxBotAttackers)) continue;
        const int pref = role_preference(role, team, flags[i].owner);
        const float d = flat_distance(self, flags[i].at);
        if (pref < best_pref || (pref == best_pref && d < best_d)) best = int(i), best_pref = pref, best_d = d;
    }
    return best;
}

// A bot stops when it is inside this share of the flag's radius (it holds the point from there).
inline bool bot_stop_inside(const Vec3& pos, const Vec3& flag_at, float radius = kFlagRadius) {
    return flat_distance(pos, flag_at) <= radius * kBotStopFraction;
}

}  // namespace lsf::dom
