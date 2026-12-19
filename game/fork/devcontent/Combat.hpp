// Frontborne combat model (patches 1340-1379): one shared set of numbers for how a gun shoots.
//
// The client (GameWorld.cpp, Hud.cpp), the server bots (Server/Bots.cpp) and the combat self-test
// all call these functions, so what the crosshair shows, what a bot aims with and what the tests
// measure are the same thing:
//   * ADS goes in and out in a fixed 0.20 s (scaled by the weapon's ads_speed), linearly in the
//     blend so it lands exactly on the sight at 0.20 s.
//   * Recoil is a learnable per-class pattern: the first shot is exact, then a vertical climb that
//     grows for the first shots with a small fixed horizontal drift that alternates. The same
//     class and burst shot always give the same kick. It returns when the trigger rests.
//   * The cone is built from the weapon's class stats, crouch, movement, air, the short bloom
//     from recent shots and the ADS blend. A still, grounded first shot has no cone at all.
//   * Damage, falloff and time-to-kill (TTK) are computed here so tests can assert the table.
//   * Bot skill tiers and a small headless bot-duel step live here too.
#pragma once

#include "Engine/Core/Hash.hpp"
#include "Engine/Core/Math.hpp"
#include "Game/Protocol.hpp"
#include "Game/Rules.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>

namespace lsf::combat {

using eng::Vec3;
using eng::u8;

// ── ADS and movement feel ─────────────────────────────────────────────────────

inline constexpr float kAdsSeconds = 0.20f;        // hip to full sight at ads_speed 1.0
inline constexpr float kAdsSpreadScale = 0.45f;    // cone removed at full ADS (55 % left)
inline constexpr float kAdsMoveScale = 0.28f;      // speed removed at full ADS (72 % left)
inline constexpr float kScopedConeScale = 0.025f;  // a scoped sniper rifle is tight, as its point of aim
inline constexpr float kAdsMoveCapScale = 0.65f;   // moving bloom cap while aiming
inline constexpr float kFirstShotCone = 0.0f;      // degrees: a still, grounded first shot is exact
inline constexpr float kStillSpeed = 30.0f;        // cm/s under which a soldier counts as still
inline constexpr float kLandRecoverSeconds = 0.18f;   // landing slows movement briefly (Movement.cpp)
inline constexpr float kLandRecoverScale = 0.78f;     // ... to this share of the run speed

inline float ads_time(float ads_speed) { return kAdsSeconds / std::clamp(ads_speed, 0.25f, 3.0f); }

// Advance the ADS blend toward 0 or 1 at a fixed rate: exactly 1.0 after 0.20 s (ads_speed 1).
inline float ads_step(float blend, bool want, float dt, float ads_speed = 1.0f) {
    const float dur = ads_time(ads_speed);
    const float d = std::clamp(dt, 0.0f, 0.1f) / std::max(1e-4f, dur);
    const float next = std::clamp(blend + (want ? d : -d), 0.0f, 1.0f);
    // Snap the last fraction of a frame so a 60 Hz loop lands exactly on 0.20 s (12 frames).
    if (want ? next >= 1.0f - 1e-4f : next <= 1e-4f) return want ? 1.0f : 0.0f;
    return next;
}

inline float move_speed_scale(float ads) { return 1.0f - kAdsMoveScale * std::clamp(ads, 0.0f, 1.0f); }

// ── Recoil: a deterministic, learnable pattern per weapon class ───────────────

// Horizontal drift for shot `shot` (0-based in the burst), -1..1. First shot is exact; then the
// muzzle walks in a small, fixed pattern (up-right, up-left, ...), the same every burst.
inline float recoil_pattern_x(WeaponClass c, int shot) {
    static constexpr float kRifle[] = {0.0f, 0.30f, -0.22f, 0.58f, -0.46f, 0.78f, -0.64f, 0.92f, -0.74f, 0.55f};
    static constexpr float kSmg[] = {0.0f, 0.42f, -0.34f, 0.74f, -0.58f, 0.92f, -0.78f, 1.0f, -0.82f, 0.60f};
    static constexpr float kSniper[] = {0.0f, 0.25f, -0.20f, 0.40f, -0.35f, 0.50f};
    static constexpr float kMg[] = {0.0f, 0.18f, -0.14f, 0.36f, -0.30f, 0.52f, -0.44f, 0.66f, -0.55f, 0.70f};
    static constexpr float kShotgun[] = {0.0f, 0.35f, -0.25f, 0.45f};
    static constexpr float kPistol[] = {0.0f, 0.50f, -0.36f, 0.72f, -0.50f, 0.85f, -0.60f};
    const float* p = kRifle;
    size_t n = std::size(kRifle);
    switch (c) {
        case WeaponClass::Smg: p = kSmg, n = std::size(kSmg); break;
        case WeaponClass::Sniper: p = kSniper, n = std::size(kSniper); break;
        case WeaponClass::MachineGun: p = kMg, n = std::size(kMg); break;
        case WeaponClass::Shotgun: p = kShotgun, n = std::size(kShotgun); break;
        case WeaponClass::Pistol: p = kPistol, n = std::size(kPistol); break;
        default: break;
    }
    if (shot < 0) shot = 0;
    return p[size_t(shot) % n];
}

struct RecoilKick {
    float up = 0.0f;     // degrees up this shot
    float side = 0.0f;   // degrees right (+) or left (-) this shot
};

// One shot's kick for burst shot `shot` (0 = first shot since the trigger rested). `ads` is the
// 0..1 sight blend. Both sides climb more slowly while aiming, as the old formula did.
inline RecoilKick recoil_kick(const WeaponDef& w, int shot, float ads) {
    const float a = std::clamp(ads, 0.0f, 1.0f);
    const float steady = 1.0f - kAdsSpreadScale * a;
    const int s = std::max(0, shot);
    const float climb = 1.0f + 0.07f * float(std::min(s, 8));
    RecoilKick k;
    k.up = w.recoil_up * climb * steady;
    k.side = w.recoil_side * recoil_pattern_x(w.klass, s) * steady;
    return k;
}

// Recovery when the trigger rests: the view's climb returns at recoil_recover a second, the
// sideways drift settles with it. Faster while aiming. Shared by client and bots.
inline void recoil_recover_step(float& pitch, float& yaw, const WeaponDef& w, float dt, float ads) {
    const float steady = 1.0f + 1.25f * std::clamp(ads, 0.0f, 1.0f);
    pitch = std::max(0.0f, pitch - w.recoil_recover * steady * dt);
    yaw -= yaw * std::min(1.0f, w.recoil_recover * 0.3f * steady * dt);
}

// ── Spread: the cone the crosshair shows and the bullet leaves in ─────────────

struct ConeInput {
    bool crouched = false;
    bool on_ground = true;
    bool walking = false;
    bool scoped = false;      // looking through a sniper scope
    float ads = 0.0f;         // 0 hip .. 1 iron sight
    float speed = 0.0f;       // flat speed, cm/s
    float bloom = 0.0f;       // degrees from recent shots
    float move_bloom = 0.0f;  // degrees from moving
    int burst_shot = 0;       // shots fired since the trigger rested
};

inline bool first_shot_accurate(const ConeInput& in) {
    return in.on_ground && in.speed <= kStillSpeed && in.burst_shot == 0;
}

inline float cone_degrees(const WeaponDef& w, const ConeInput& in) {
    const float a = std::clamp(in.ads, 0.0f, 1.0f);
    float cone = (in.crouched ? w.spread_crouch : w.spread_stand) + in.bloom + in.move_bloom;
    if (!in.on_ground) cone *= w.air_spread;
    else if (in.speed > kStillSpeed) cone *= in.walking ? w.walk_spread : w.run_spread;
    if (w.scoped && !in.scoped && a <= 0.0f) cone += 4.0f;
    if (w.scoped && in.scoped) cone *= kScopedConeScale;
    cone *= 1.0f - kAdsSpreadScale * a;
    if (first_shot_accurate(in)) cone = std::min(cone, kFirstShotCone);
    return std::max(0.0f, cone);
}

// Bloom after one shot: each shot opens the cone toward spread_max, less while aiming.
inline float bloom_after_shot(const WeaponDef& w, float bloom, float ads) {
    const float steady = 1.0f - kAdsSpreadScale * std::clamp(ads, 0.0f, 1.0f);
    return std::min(w.spread_max, bloom + w.spread_per_shot * steady);
}

// Cone recovery and moving bloom for one tick: short and quick, so the crosshair closes as soon
// as the trigger rests or the feet stop.
inline void bloom_step(const WeaponDef& w, float& bloom, float& move_bloom, bool moving, float ads, float dt) {
    const float a = std::clamp(ads, 0.0f, 1.0f);
    bloom = std::max(0.0f, bloom - w.spread_recover * (1.0f + 1.25f * a) * dt);
    const float cap = w.spread_move * (1.0f - (1.0f - kAdsMoveCapScale) * a);
    if (moving)
        move_bloom = std::min(cap, move_bloom + w.spread_move_rate * (1.0f - (1.0f - kAdsMoveCapScale) * a) * dt);
    else
        move_bloom = std::max(0.0f, move_bloom - w.spread_move_rate * 2.0f * (1.0f + 0.5f * a) * dt);
}

// ── Damage, falloff and time to kill ──────────────────────────────────────────

inline float hit_damage(const WeaponDef& w, float dist, proto::HitZone zone) {
    float amount = w.damage;
    if (zone == proto::HitZone::Head) amount *= w.head_multiplier;
    else if (zone == proto::HitZone::Legs) amount *= w.leg_multiplier;
    else if (zone == proto::HitZone::Arms) amount *= 0.9f;
    if (dist > w.falloff_start && w.range > w.falloff_start)
        amount *= eng::lerpf(1.0f, w.falloff_min, std::clamp((dist - w.falloff_start) / (w.range - w.falloff_start), 0.0f, 1.0f));
    return amount;
}

inline float fire_interval(const WeaponDef& w) {
    return std::max(60.0f / std::max(1.0f, w.rpm), w.bolt_time);
}

inline int shots_to_kill(const WeaponDef& w, float dist, proto::HitZone zone, float health = 100.0f) {
    const float dmg = hit_damage(w, dist, zone);
    if (!(dmg > 0.0f)) return 32;
    return std::clamp(int(std::ceil(health / dmg - 1e-4f)), 1, 32);
}

// Seconds from the first shot to the killing shot with no pause: (shots - 1) fire intervals.
inline float ttk_seconds(const WeaponDef& w, float dist, proto::HitZone zone, float health = 100.0f) {
    return float(shots_to_kill(w, dist, zone, health) - 1) * fire_interval(w);
}

// ── Bot skill tiers and roles ─────────────────────────────────────────────────

struct BotSkillParams {
    float reaction;     // seconds from first sight to first shot
    float turn;         // degrees a second the view can swing
    float error;        // degrees the first aim is off by
    float settle;       // seconds for that error to close to a quarter
    float recoil;       // share of the recoil it takes back out
    float head;         // chance an engagement aims for the head
    float burst;        // seconds of held trigger
    float rest;         // seconds between bursts
    float hearing;      // how readily it turns toward a shot
};

inline BotSkillParams bot_skill_params(BotSkill s) {
    switch (s) {
        case BotSkill::Easy: return {0.60f, 200.0f, 3.0f, 0.95f, 0.00f, 0.04f, 0.18f, 0.55f, 0.4f};
        case BotSkill::Hard: return {0.22f, 720.0f, 2.0f, 0.60f, 0.80f, 0.38f, 0.45f, 0.24f, 1.0f};
        case BotSkill::Target: return {1e9f, 120.0f, 0.0f, 1.0f, 0.00f, 0.00f, 0.00f, 1.00f, 0.0f};
        default: return {0.34f, 420.0f, 3.4f, 0.85f, 0.50f, 0.18f, 0.32f, 0.34f, 0.8f};
    }
}

// Roles a bot takes in a match (patches 1340-1379): rusher pushes and closes, anchor holds angles
// and covers the objective, flanker takes a side lane and comes in from the side.
enum class BotRole : u8 { Rusher = 0, Anchor, Flanker, Count };
inline constexpr size_t kBotRoleCount = size_t(BotRole::Count);
inline const char* bot_role_name(BotRole r) {
    switch (r) {
        case BotRole::Rusher: return "Rusher";
        case BotRole::Anchor: return "Anchor";
        case BotRole::Flanker: return "Flanker";
        default: return "Rusher";
    }
}
// Small per-role changes to a skill tier: a rusher reacts faster and bursts shorter, an anchor
// holds longer bursts and more cover, a flanker is steadier on the turn and holds fire a little.
struct BotRoleParams {
    float reaction_mul = 1.0f;
    float error_mul = 1.0f;
    float burst_mul = 1.0f;
    float rest_mul = 1.0f;
    float cover_bias = 0.0f;   // added to the score of a covered cell
    float advance = 1.0f;      // share of the objective route it walks before holding
};
inline BotRoleParams bot_role_params(BotRole r) {
    switch (r) {
        case BotRole::Anchor: return {1.12f, 0.90f, 1.35f, 0.85f, 700.0f, 0.35f};
        case BotRole::Flanker: return {1.05f, 0.95f, 1.10f, 1.05f, 400.0f, 0.80f};
        default: return {0.92f, 1.10f, 0.80f, 0.90f, 0.0f, 1.0f};
    }
}

// A small headless bot duel for the self-test: one bot (skill `s`, role `r`, weapon `w`) fires at
// a stationary target of `health` at `dist` cm. It uses the same reaction, error shrink, ADS,
// burst pauses, recoil pattern and cone as Server/Bots.cpp. Returns the seconds to kill (or -1
// when the magazine runs out or `limit` seconds pass) and the rounds fired.
struct BotDuelResult {
    float kill_time = -1.0f;
    int shots = 0;
    int hits = 0;
    float damage = 0.0f;
};

inline BotDuelResult simulate_bot_duel(const WeaponDef& w, BotSkill skill, BotRole role, float dist_cm, proto::HitZone zone,
                                       u64 seed = 1, float limit = 8.0f, float target_half_width = 24.0f) {
    BotDuelResult out;
    BotSkillParams k = bot_skill_params(skill);
    const BotRoleParams rp = bot_role_params(role);
    k.reaction *= rp.reaction_mul;
    k.error *= rp.error_mul;
    k.burst *= rp.burst_mul;
    k.rest *= rp.rest_mul;
    eng::Rng rng(seed);
    const float dt = 1.0f / 60.0f;
    const float interval = fire_interval(w);
    const float true_tol = std::atan2(target_half_width, std::max(1.0f, dist_cm)) / eng::kDegToRad;
    const float aim_tol = std::max(1.0f, std::atan2(30.0f, std::max(1.0f, dist_cm)) / eng::kDegToRad * 1.5f);
    const float reaction = k.reaction * (0.75f + 0.5f * float(rng.next() % 1000) / 1000.0f);
    const float phase = float(rng.next() % 6283) / 1000.0f;
    float err_yaw = std::cos(phase) * k.error, err_pitch = std::sin(phase) * k.error * 0.6f;
    float health = 100.0f;
    float ads = 0.0f, recoil = 0.0f, recoil_yaw = 0.0f, bloom = 0.0f, move_bloom = 0.0f;
    float burst_left = 0.0f, rest_left = 0.0f, next_shot = 0.0f;
    int burst_shot = 0;
    for (float t = 0.0f; t < limit && health > 0.0f; t += dt) {
        ads = ads_step(ads, t >= reaction, dt, w.ads_speed);
        recoil_recover_step(recoil, recoil_yaw, w, dt, ads);
        bloom_step(w, bloom, move_bloom, false, ads, dt);
        const float closing = std::max(0.25f, 1.0f - 0.75f * std::max(0.0f, t - reaction) / std::max(0.05f, k.settle));
        // Where the bot's aim still misses by: the shrinking error plus the recoil it has not
        // taken back out (the same as Server/Bots.cpp: target + error*closing - recoil*k + recoil).
        const float miss_yaw0 = err_yaw * closing + recoil_yaw * (1.0f - k.recoil);
        const float miss_pitch0 = err_pitch * closing + recoil * (1.0f - k.recoil);
        const float off = std::sqrt(miss_yaw0 * miss_yaw0 + miss_pitch0 * miss_pitch0);
        if (t < reaction) continue;
        if (burst_left > 0.0f) {
            burst_left -= dt;
            if (burst_left <= 0.0f) rest_left = k.rest * (0.6f + 0.8f * float(rng.next() % 1000) / 1000.0f);
        } else if (rest_left > 0.0f) {
            rest_left -= dt;
        } else if (off < aim_tol && ads >= 0.6f) {
            burst_shot = 0;
            burst_left = k.burst * (0.6f + 0.8f * float(rng.next() % 1000) / 1000.0f);
        }
        const bool want_fire = burst_left > 0.0f && ads >= 0.6f && off < aim_tol && t >= next_shot;
        if (!want_fire) continue;
        if (out.shots >= int(w.magazine)) break;
        ++out.shots;
        next_shot = t + interval;
        ConeInput ci;
        ci.ads = ads;
        ci.bloom = bloom;
        ci.move_bloom = move_bloom;
        ci.burst_shot = burst_shot;
        const float cone = cone_degrees(w, ci);
        bloom = bloom_after_shot(w, bloom, ads);
        const RecoilKick kick = recoil_kick(w, burst_shot, ads);
        recoil = std::min(w.recoil_up_max, recoil + kick.up * (1.0f - k.recoil));
        recoil_yaw = std::clamp(recoil_yaw + kick.side * (1.0f - k.recoil), -w.recoil_side_max, w.recoil_side_max);
        ++burst_shot;
        // The bullet leaves where the aim plus recoil and a point in the cone go.
        const float roll = float(rng.next() % 1000) / 1000.0f;
        const float a = float(rng.next() % 6283) / 1000.0f;
        const float rdeg = std::sqrt(roll) * cone;
        const float miss_yaw = miss_yaw0 + std::cos(a) * rdeg;
        const float miss_pitch = miss_pitch0 + std::sin(a) * rdeg;
        const float d_ang = std::sqrt(miss_yaw * miss_yaw + miss_pitch * miss_pitch);
        if (d_ang <= true_tol) {
            ++out.hits;
            const float dmg = hit_damage(w, dist_cm, zone);
            out.damage += dmg;
            health -= dmg;
            if (health <= 0.0f) {
                out.kill_time = t;
                break;
            }
        }
    }
    return out;
}

}  // namespace lsf::combat
