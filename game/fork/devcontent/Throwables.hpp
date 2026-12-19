// Frontborne throwables round 2 (patches 2140-2179): the smoke grenade and the flashbang numbers
// and geometry shared by the server (which owns every throwable) and the client (which draws
// them). The frag keeps its own header (Game/Frag.hpp) and its flight step; the smoke and the
// flash use the same fixed flight step and the same throw velocity.
// Header-only so the headless self-test builds on any machine:
//   g++ -std=c++23 -O2 -IShared ... fork/throwables_selftest.cpp ...
//
// Numbers (cm, s):
//   smoke          fuse 1.6 s from release; the cloud starts where it pops, grows to 475 cm
//                  radius in 1.5 s, lives 15.0 s and fades over its last 1.5 s (drawing only).
//                  A line of sight through the sphere is blocked while the cloud is up.
//   flash          fuse 1.6 s from release; blind seconds = 2.5 * distance falloff (full inside
//                  300 cm, none past 900 cm) * facing falloff (looking at it 1.0, facing away
//                  0.08), times 0.85 for teammates. Self is affected in full.
//   carry          1 frag, 1 smoke and 1 flash each life, refilled on every spawn.
//   limits         16 live per type in a match, 2 live per player per type, 0.5 s between throws.
#pragma once

#include "Engine/Core/Math.hpp"
#include "Engine/Core/Types.hpp"
#include "Game/Frag.hpp"

#include <algorithm>
#include <cmath>

namespace lsf::thrown {

using eng::u8;
using eng::u32;
using eng::Vec3;

inline constexpr u8 kKindFrag = 0;
inline constexpr u8 kKindSmoke = 1;
inline constexpr u8 kKindFlash = 2;
inline constexpr int kKinds = 3;

inline constexpr u8 kCarry = 1;                          // each life
inline constexpr int kMaxLive = ::lsf::frag::kMaxLive;   // live per type in a match (16)
inline constexpr int kMaxPerPlayer = ::lsf::frag::kMaxPerPlayer;   // live per player per type (2)
inline constexpr float kCooldown = ::lsf::frag::kThrowCooldown;    // seconds between throws (0.5)

// Smoke grenade: the canister pops after its fuse and the cloud starts at the pop point.
inline constexpr float kSmokeFuse = 1.6f;
inline constexpr float kSmokeRadius = 475.0f;   // cm
inline constexpr float kSmokeGrow = 1.5f;       // seconds to full radius
inline constexpr float kSmokeLife = 15.0f;      // seconds the cloud blocks and shows
inline constexpr float kSmokeFade = 1.5f;       // last seconds the drawing fades over
inline constexpr float kSmokeCenterUp = 120.0f; // cm above the pop point: the sphere's centre

// Flashbang: distance and facing falloff of the white-out.
inline constexpr float kFlashFuse = 1.6f;
inline constexpr float kFlashFullDist = 300.0f;  // full blind inside this (cm)
inline constexpr float kFlashMaxDist = 900.0f;   // no blind past this (cm)
inline constexpr float kFlashMaxBlind = 2.5f;    // seconds, dead centre and looking right at it
inline constexpr float kFlashTeamScale = 0.85f;  // teammates (and not the thrower) get a little less
inline constexpr float kFlashMinBlind = 0.05f;   // below this the flash does nothing

// The cloud's radius `age` seconds after it popped: linear growth to kSmokeRadius in kSmokeGrow,
// then full until the cloud ends.
inline float smoke_radius(float age) {
    if (!(age > 0.0f)) return 0.0f;
    return kSmokeRadius * std::clamp(age / kSmokeGrow, 0.0f, 1.0f);
}

// The cloud's sphere centre from the point it popped at.
inline Vec3 smoke_center(const Vec3& base) { return base + Vec3{0.0f, kSmokeCenterUp, 0.0f}; }

// Whether the segment a -> b comes within `r` of the point `c` (the smoke sphere test).
inline bool segment_hits_sphere(const Vec3& a, const Vec3& b, const Vec3& c, float r) {
    const Vec3 ab = b - a;
    const float len2 = eng::dot(ab, ab);
    const float t = len2 > 1e-6f ? std::clamp(eng::dot(c - a, ab) / len2, 0.0f, 1.0f) : 0.0f;
    const Vec3 p = a + ab * t;
    const Vec3 d = p - c;
    return eng::dot(d, d) <= r * r;
}

// Whether a smoke cloud centred at `center`, `age` seconds old, blocks the segment a -> b.
inline bool smoke_blocks(const Vec3& a, const Vec3& b, const Vec3& center, float age) {
    const float r = smoke_radius(age);
    return r > 1.0f && segment_hits_sphere(a, b, center, r);
}

// Facing falloff: 1.0 looking straight at the blast (dot >= 0.8), 0.08 facing straight away.
inline float facing_factor(float dot) {
    if (dot >= 0.8f) return 1.0f;
    return std::clamp((dot + 0.1f) / 0.9f, 0.08f, 1.0f);
}

// Blind seconds at `dist` cm from the blast, `facing_dot` = dot(look direction, direction to the
// blast): full at or under 300 cm and looking at it, 0 past 900 cm or facing fully away.
inline float blind_seconds(float dist, float facing_dot) {
    if (!(dist >= 0.0f) || dist >= kFlashMaxDist) return 0.0f;
    const float fd = std::clamp((kFlashMaxDist - dist) / (kFlashMaxDist - kFlashFullDist), 0.0f, 1.0f);
    const float s = kFlashMaxBlind * fd * facing_factor(facing_dot);
    return s < kFlashMinBlind ? 0.0f : s;
}

}  // namespace lsf::thrown
