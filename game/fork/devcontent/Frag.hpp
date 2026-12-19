// Frontborne frag grenade (patches 1700-1739): the numbers and the flight step shared by the
// server (which owns the grenade) and the client (which only draws the server's projectile).
// Header-only so the headless self-test builds on any machine:
//   g++ -std=c++23 -O2 -IShared ... fork/grenade_selftest.cpp ...
//
// Numbers (cm, s):
//   fuse           3.0 s from release; cooking subtracts the time held (e.g. 0.5 s cooked ->
//                  2.5 s left); at 3.0 s in hand it explodes at the thrower.
//   throw          fixed medium overhand lob: 1150 cm/s along the camera aim + 150 cm/s upward.
//   gravity        980 cm/s^2.
//   bounce         normal speed x 0.40, tangential speed x 0.70 on a real impact; a rolling
//                  contact keeps 0.985 a step and stops below 25 cm/s.
//   radius         550 cm (5.5 m); damage falls linearly from 120 at the centre to 20 at the rim,
//                  nothing outside. Self damage x 0.75.
//   limits         16 live grenades in a match, 2 live per player, 0.5 s between throws.
//   fixed step     1/120 s, at most 30 steps a server tick.
// Every player starts each life with 1 frag (spawn refills it; BR starts each soldier with 1 too).
#pragma once

#include "Engine/Core/Math.hpp"
#include "Engine/Core/Types.hpp"

#include <algorithm>
#include <cmath>

namespace lsf::frag {

using eng::Vec3;
using eng::u8;
using eng::u32;

inline constexpr float kFuse = 3.0f;              // seconds from release, uncooked
inline constexpr float kRadius = 550.0f;          // cm (5.5 m)
inline constexpr int kDamageMax = 120;            // at the centre
inline constexpr int kDamageMin = 20;             // at the rim
inline constexpr float kSelfScale = 0.75f;        // the thrower takes 75 %
inline constexpr float kThrowSpeed = 1150.0f;     // cm/s along the aim
inline constexpr float kThrowUp = 150.0f;         // cm/s fixed upward kick (overhand lob)
inline constexpr float kGravity = 980.0f;         // cm/s^2
inline constexpr float kRestitution = 0.40f;      // bounce: normal speed kept
inline constexpr float kTangentDamp = 0.70f;      // bounce: tangential speed kept
inline constexpr float kRollDamp = 0.985f;        // rolling contact, per fixed step
inline constexpr float kStopSpeed = 25.0f;        // cm/s: rolling grenade comes to rest
inline constexpr float kSphere = 5.0f;            // cm: collision sphere radius
inline constexpr float kStep = 1.0f / 120.0f;     // fixed simulation step
inline constexpr int kMaxSteps = 30;              // per server tick
inline constexpr int kMaxLive = 16;               // across the match
inline constexpr int kMaxPerPlayer = 2;           // live at once, per thrower
inline constexpr float kThrowCooldown = 0.5f;     // seconds between throws
inline constexpr float kSpawnForward = 32.0f;     // cm ahead of the eye the hand lets go

struct State {
    Vec3 pos{};
    Vec3 vel{};
    float fuse = kFuse;
    bool resting = false;
    bool exploded = false;
};

// The fuse left after `cooked` seconds in hand: 3.0 s uncooked, 2.5 s after 0.5 s of cooking.
inline float fuse_left(float cooked) { return std::max(0.0f, kFuse - std::clamp(cooked, 0.0f, kFuse)); }

// Damage at `dist` cm from the blast: 120 at 0, 20 at 550, 0 outside (and negative: 0).
inline int damage_at(float dist) {
    if (!(dist >= 0.0f) || dist > kRadius) return 0;
    const float t = 1.0f - dist / kRadius;
    return int(std::lround(float(kDamageMin) + float(kDamageMax - kDamageMin) * t));
}

// Throw velocity from the camera aim: fixed speed along the aim plus the lob's upward kick.
inline Vec3 throw_velocity(const Vec3& aim) {
    const float len = eng::length(aim);
    const Vec3 dir = len > 1e-4f ? aim * (1.0f / len) : Vec3{0, 0, 1};
    return dir * kThrowSpeed + Vec3{0.0f, kThrowUp, 0.0f};
}

// Advances one grenade by one fixed step. `trace(from, to, hit, normal)` returns true when the
// segment meets solid geometry (normal points out of the surface). No allocation, no globals.
template <typename TraceFn>
inline bool step(State& f, float dt, TraceFn&& trace, bool* bounced = nullptr) {
    if (bounced) *bounced = false;
    if (f.resting || f.exploded) return false;
    f.vel.y -= kGravity * dt;
    const Vec3 next = f.pos + f.vel * dt;
    Vec3 hit, normal{0, 1, 0};
    if (!trace(f.pos, next, hit, normal)) {
        f.pos = next;
        return false;
    }
    const float nlen = eng::length(normal);
    if (nlen > 1e-4f) normal = normal * (1.0f / nlen);
    const float vn = eng::dot(f.vel, normal);
    f.pos = hit + normal * kSphere;
    if (vn < 0.0f) {
        const Vec3 vt = f.vel - normal * vn;
        const bool ground = normal.y > 0.6f;
        const float impact = -vn;
        if (ground && impact < 60.0f) {
            // Rolling contact: light friction, a tiny normal settle, stop when slow.
            f.vel = vt * kRollDamp + normal * (impact * kRestitution);
            if (eng::length(f.vel) < kStopSpeed) {
                f.vel = {};
                f.resting = true;
            }
        } else {
            f.vel = vt * kTangentDamp + normal * (impact * kRestitution);
            if (bounced) *bounced = true;
            if (ground && eng::length(f.vel) < kStopSpeed) {
                f.vel = {};
                f.resting = true;
            }
        }
    } else {
        // Grazing a surface moving away from it: just slide along.
        f.vel = f.vel - normal * std::min(0.0f, vn);
    }
    return true;
}

}  // namespace lsf::frag
