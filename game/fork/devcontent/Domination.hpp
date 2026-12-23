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
//  - nobody inside: progress falls back at kDecayFactor of the rate (a neutral flag stays).
inline Step step_flag(FlagState& f, int reds, int blues, float dt) {
    if (dt <= 0.0f) return Step::None;
    const bool r = reds > 0, b = blues > 0;
    if (r && b) {
        f.contested = true;
        return Step::Contested;
    }
    f.contested = false;
    const Team side = r ? Team::Red : b ? Team::Blue : Team::None;
    const int n = r ? reds : blues;
    if (side == Team::None) {
        if (f.progress > 0.0f) {
            f.progress = std::max(0.0f, f.progress - kDecayFactor * capture_speed(1, 0) * dt / kCaptureSeconds);
            if (f.progress <= 0.0f) f.taker = Team::None;
            return Step::Progress;
        }
        f.taker = Team::None;
        return Step::None;
    }
    if (f.owner == side) {
        // Its own flag: any enemy progress left on it falls away.
        if (f.taker != Team::None && f.taker != side) {
            f.progress = std::max(0.0f, f.progress - kDecayFactor * capture_speed(1, 0) * dt / kCaptureSeconds);
            if (f.progress <= 0.0f) f.taker = Team::None;
        }
        return Step::None;
    }
    if (f.taker != side) {
        // A new side on the point (or the progress was the other side's): start its own.
        f.taker = side;
        if (f.owner != Team::None) f.progress = 0.0f;
    }
    const float speed = capture_speed(n, 0);
    if (f.owner != Team::None) {
        // Neutralise first, then capture.
        if (f.progress < 1.0f) {
            f.progress = std::min(1.0f, f.progress + speed * dt / kNeutraliseSeconds);
            if (f.progress >= 1.0f) {
                f.owner = Team::None;
                f.progress = 0.0f;
                f.taker = side;
                return Step::Neutralised;
            }
            return Step::Progress;
        }
    }
    f.progress = std::min(1.0f, f.progress + speed * dt / kCaptureSeconds);
    if (f.progress >= 1.0f) {
        f.owner = side;
        f.progress = 0.0f;
        f.taker = Team::None;
        return Step::Captured;
    }
    return Step::Progress;
}

// Whether a soldier at `at` counts as standing on the flag at `flag`.
inline bool inside_flag(const Vec3& flag, const Vec3& at) {
    const float dx = at.x - flag.x, dz = at.z - flag.z;
    return dx * dx + dz * dz <= kFlagRadius * kFlagRadius && std::fabs(at.y - flag.y) <= kFlagHeight;
}

}   // namespace lsf::dom
