// Frontborne controller aim response curve and aim assist (gamepad only).
//
// Header-only and free of game/engine includes beyond Engine/Core/Math.hpp, so
// fork/aimassist_selftest.cpp can check every rule with fake targets on any machine, and the
// client (Client/Source/Game/World/GameWorld.cpp) calls the very same functions.
//
// The assist only changes where the local player is looking, and only while the looking stick
// is held: it never fires, never moves damage or hitboxes, and never turns the view on its own.
// It is never called for mouse or keyboard look, and bots (server-side) do not use it at all.
#pragma once

#include "Engine/Core/Math.hpp"

#include <algorithm>
#include <cmath>

namespace lsf::aa {

using eng::Vec3;

inline constexpr float kConeDeg = 5.0f;                  // half-angle from the aim ray to body centre
inline constexpr float kMaxRangeCm = 3500.0f;            // 35 m
inline constexpr float kCloseRangeCm = 1500.0f;          // full pull inside 15 m, fades to 0 at 35 m
inline constexpr float kMaxSlowdown = 0.60f;             // look speed never drops more than 60 %
inline constexpr float kMagnetismMaxDegPerSec = 18.0f;   // pull cap at 100 % strength
inline constexpr float kAdsScale = 0.5f;                 // assist scale at full ADS (hip = 1)
inline constexpr float kScopedSlowdownScale = 0.5f;      // light slowdown through a sniper scope
inline constexpr float kIdleStick = 0.02f;               // below this the stick counts as idle
inline constexpr int kMaxTargets = 8;                    // candidate targets checked per frame
inline constexpr float kSmokeRadiusCm = 220.0f;          // smoke cloud blocker radius

// The controller look response curve: small stick pushes aim slowly, full pushes turn fast.
// Linear: y = t. Exponential: y = t^2 (same as the old "Smooth stick" default). Dynamic: fine
// near the centre and fast toward the edge (0.25 t + 0.75 t^3).
enum class Curve : int { Linear = 0, Exponential = 1, Dynamic = 2 };

inline float curve_shape(float t, Curve c) {
    t = std::clamp(t, 0.0f, 1.0f);
    switch (c) {
        case Curve::Linear: return t;
        case Curve::Dynamic: return 0.25f * t + 0.75f * t * t * t;
        case Curve::Exponential:
        default: return t * t;
    }
}

// Apply the response curve to an already dead-zone-shaped stick (x, y). Keeps the direction and
// only changes the length, so a diagonal is never faster than a straight push.
inline void shape_curve(float& x, float& y, Curve c) {
    const float len = std::sqrt(x * x + y * y);
    if (len < 1e-4f) {
        x = y = 0.0f;
        return;
    }
    const float t = curve_shape(len, c);
    x = x / len * t;
    y = y / len * t;
}

// One candidate target. `visible` is the caller's line-of-sight result (no wall, no smoke).
struct Target {
    Vec3 center{};              // body centre (world)
    bool alive = true;
    bool downed = false;
    bool teammate = false;
    bool visible = true;
};

// Inputs for one frame of the local player's looking stick.
struct Input {
    Vec3 eye{};                 // the soldier's eye (world)
    float yaw = 0.0f, pitch = 0.0f;   // current aim, degrees
    float strength = 0.35f;     // 0..1 (Options aim assist percent / 100)
    float ads = 0.0f;           // 0 hip .. 1 aiming down a sight
    bool scoped = false;        // looking through a sniper scope
    bool gamepad = true;        // false for mouse/keyboard: never any assist
    bool stick_active = false;  // false when the looking stick is idle: no auto-turn
    float stick_mag = 0.0f;     // shaped stick length 0..1
    float dt = 0.0f;            // frame time, seconds
};

struct Result {
    bool active = false;
    int target = -1;            // index into the Target array, -1 when none
    float angle_deg = 180.0f;   // angle from the aim ray to the chosen body centre
    float distance_cm = 0.0f;
    float closeness = 0.0f;     // 1 at the crosshair, 0 at the cone edge
    float slowdown = 0.0f;      // look speed drop, 0..kMaxSlowdown
    float look_scale = 1.0f;    // 1 - slowdown, multiply the pad look rate by this
    float yaw_delta_deg = 0.0f; // rotational magnetism this frame
    float pitch_delta_deg = 0.0f;
};

// Angle between the aim ray and a point, and the distance to it.
inline float aim_angle_deg(const Vec3& eye, const Vec3& dir, const Vec3& to, float& distance_cm) {
    const Vec3 d = to - eye;
    distance_cm = std::sqrt(eng::length_sq(d));
    if (distance_cm < 1.0f) return 0.0f;
    const float c = std::clamp(eng::dot(d, dir) / distance_cm, -1.0f, 1.0f);
    return std::acos(c) * eng::kRadToDeg;
}

// Distance from a point to a line segment (used to see if a smoke cloud blocks the aim line).
inline float point_segment_distance(const Vec3& a, const Vec3& b, const Vec3& p) {
    const Vec3 ab = b - a;
    const float len2 = eng::length_sq(ab);
    if (len2 < 1e-6f) return eng::length(p - a);
    const float t = std::clamp(eng::dot(p - a, ab) / len2, 0.0f, 1.0f);
    return eng::length(p - (a + ab * t));
}

inline bool blocked_by_smoke(const Vec3& from, const Vec3& to, const Vec3& smoke_center, float radius = kSmokeRadiusCm) {
    return point_segment_distance(from, to, smoke_center) < radius;
}

// Evaluate one frame of aim assist against up to kMaxTargets candidates. Checks only the first
// kMaxTargets entries, so the caller can cap the cost by passing the nearest few. No heap use.
inline Result evaluate(const Input& in, const Target* targets, int count) {
    Result r;
    if (!in.gamepad || in.strength <= 0.0f || in.dt <= 0.0f || !targets || count <= 0) return r;

    const float strength = std::clamp(in.strength, 0.0f, 1.0f);
    const float ads = std::clamp(in.ads, 0.0f, 1.0f);
    const Vec3 dir = eng::angles_to_forward(in.yaw, in.pitch);

    // Pick the valid target closest to the crosshair inside the cone and range.
    int best = -1;
    float best_angle = kConeDeg;
    float best_dist = 0.0f;
    const int n = std::min(count, kMaxTargets);
    for (int i = 0; i < n; ++i) {
        const Target& t = targets[i];
        if (!t.alive || t.downed || t.teammate || !t.visible) continue;
        float d = 0.0f;
        const float a = aim_angle_deg(in.eye, dir, t.center, d);
        if (d < 1.0f || d > kMaxRangeCm) continue;
        if (a > kConeDeg) continue;
        if (a < best_angle) {
            best = i;
            best_angle = a;
            best_dist = d;
        }
    }
    if (best < 0) return r;

    const float x = std::clamp(best_angle / kConeDeg, 0.0f, 1.0f);
    const float closeness = 1.0f - x * x;   // strongest on the target, 0 at the cone edge
    const float range_scale = best_dist <= kCloseRangeCm
                                  ? 1.0f
                                  : std::clamp((kMaxRangeCm - best_dist) / (kMaxRangeCm - kCloseRangeCm), 0.0f, 1.0f);
    const float mode_scale = 1.0f - (1.0f - kAdsScale) * ads;   // 1 hip, 0.5 at full ADS

    r.active = true;
    r.target = best;
    r.angle_deg = best_angle;
    r.distance_cm = best_dist;
    r.closeness = closeness;

    if (in.scoped) {
        // Sniper scope: a light slowdown only, never any magnetism.
        r.slowdown = std::min(kMaxSlowdown, strength * closeness * range_scale * kScopedSlowdownScale);
    } else {
        r.slowdown = std::min(kMaxSlowdown, strength * closeness * range_scale * mode_scale);
        if (in.stick_active && in.stick_mag > kIdleStick) {
            const Vec3 to = targets[best].center - in.eye;
            const float len = eng::length(to);
            if (len > 1e-4f) {
                const Vec3 d = to / len;
                const float want_yaw = eng::forward_to_yaw(d);
                const float want_pitch = eng::forward_to_pitch(d);
                float dyaw = std::fmod(want_yaw - in.yaw + 540.0f, 360.0f) - 180.0f;
                const float dpitch = want_pitch - in.pitch;
                const float angular = std::sqrt(dyaw * dyaw + dpitch * dpitch);
                if (angular > 1e-4f) {
                    const float rate = kMagnetismMaxDegPerSec * strength * closeness * range_scale * mode_scale *
                                       std::clamp(in.stick_mag, 0.0f, 1.0f);
                    const float step = std::min(angular, rate * in.dt);   // never snaps past the target
                    r.yaw_delta_deg = dyaw / angular * step;
                    r.pitch_delta_deg = dpitch / angular * step;
                }
            }
        }
    }
    r.look_scale = 1.0f - r.slowdown;
    return r;
}

}  // namespace lsf::aa
