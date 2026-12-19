// Frontborne bot mode policy (patches 1660-1669): one small set of pure decisions the server
// bots (Server/Source/Bots.cpp, Server/Source/Modes.cpp) and the headless self-test
// (fork/bot_modes_selftest.cpp) both call.
//
// Every function here is a rule decision and nothing else: no allocation, no map or server
// access, no hidden state. The caller passes in what the bot can know (the round is live, it is
// within reach, it has a clear line, it sees an enemy near the bomb) and gets back what a player
// in the same place would be allowed to do. The timers themselves are the shared mode constants
// in Game/Modes.hpp and Game/MatchRules.hpp, so a bot plants in kPlantSeconds and defuses in
// kKitDefuseSeconds like a player, and never through a wall.
#pragma once

#include "Game/Combat.hpp"
#include "Game/MatchRules.hpp"
#include "Game/Modes.hpp"
#include "Game/Rules.hpp"

#include <cmath>
#include <cstddef>
#include <span>

namespace lsf::botm {

using eng::u32;
using eng::Vec3;

inline float flat_dist(const Vec3& a, const Vec3& b) {
    const float dx = a.x - b.x, dz = a.z - b.z;
    return std::sqrt(dx * dx + dz * dz);
}

// ── Line of sight for a shot and for an objective ─────────────────────────────
// A bot fires only when the eye-to-target trace is clear (the same 0.999 fraction the bots have
// always used): a wall between them, and there is no shot.
inline bool fire_line_clear(float trace_fraction) { return trace_fraction >= 0.999f; }

// Holding Use on a bomb site, a planted bomb or a downed mate: a trace that stops just short of
// the mark (the floor, its own crate, the body) is fine; a wall between the bot and the mark is
// not. `hit_dist` and `target_dist` are both measured from the eye.
inline bool use_line_clear(bool trace_hit, float hit_dist, float target_dist) {
    return !trace_hit || hit_dist >= target_dist - 90.0f;
}

// ── Search & Destroy (Team Battle, Blast) ─────────────────────────────────────

// Seconds before the fuse runs out that a defender starts (or keeps) defusing even with an enemy
// still in sight: kKitDefuseSeconds plus this margin is the latest safe start.
inline constexpr float kDefuseForceMargin = 1.5f;

// Attackers: the nearest living attacker goes for a dropped bomb when nobody carries it.
inline bool sd_bot_goes_for_bomb(bool live, bool attacker, bool bomb_dropped, bool any_carrier, bool self_nearest) {
    return live && attacker && bomb_dropped && !any_carrier && self_nearest;
}

// Attackers: only the carrier plants, only in the live round, only in reach and only with a clear
// line to the site. The plant then runs for kPlantSeconds exactly as a player's does.
inline bool sd_attacker_holds_use(bool live, bool attacker, bool carrier, bool in_reach, bool has_los) {
    return live && attacker && carrier && in_reach && has_los;
}

// Defenders: may this bot hold Use on the planted bomb now? It defuses after it has cleared the
// site (no attacker seen near the bomb), keeps a defuse it has already started, and starts anyway
// when the fuse forces it. `fuse_left` is seconds until the bomb goes off.
inline bool sd_defender_defuses(bool live, bool ticking, bool in_reach, bool has_los, bool clearing, double fuse_left, bool already_defusing) {
    if (!live || !ticking || !in_reach || !has_los) return false;
    if (clearing || already_defusing) return true;
    return fuse_left <= double(kKitDefuseSeconds) + double(kDefuseForceMargin);
}

// ── Battle Royale ─────────────────────────────────────────────────────────────

// Rotate toward the safe circle now? A bot outside the next circle's comfortable middle rotates,
// and one that would not reach it before the shrink ends at a run starts at once, so it never
// stands in the storm waiting to be hurt.
inline bool br_rotate_now(bool drop, float dist_next, float next_r, float dist_cur, float cur_r, double shrink_left, float speed) {
    if (drop) return false;
    if (cur_r > 1.0f && dist_cur > cur_r - 50.0f) return true;   // already taking storm damage
    if (next_r <= 1.0f) return false;
    if (dist_next > next_r * 0.80f) return true;
    if (shrink_left > 0.0 && shrink_left < 1.0e8) {
        const float need = dist_next - next_r * 0.80f;
        if (need > 0.0f && need > speed * float(shrink_left + 8.0)) return true;
    }
    return false;
}

// A downed bot: crawl to its standing squadmate if it has one, else toward the safe circle when
// the storm is on it, else stay down and bleed out where the rules say.
enum class Crawl : eng::u8 { Stay = 0, ToMate, ToSafe };

inline Crawl br_down_crawl(bool live, bool drop, bool outside_cur, bool has_mate) {
    if (!live || drop) return Crawl::Stay;
    if (has_mate) return Crawl::ToMate;
    if (outside_cur) return Crawl::ToSafe;
    return Crawl::Stay;
}

// Back on its feet? Hold Use beside a downed squadmate for kBrReviveSeconds (the server's
// br_revive_complete) when that is safe: no enemy seen near the mate, or the bleed timer forces
// it. A downed soldier is not revived during the drop grace and never through a wall.
inline bool br_should_revive(bool live, bool drop, bool has_mate, bool in_reach, bool has_los, bool enemy_near, float bleed_left) {
    if (!live || drop || !has_mate || !in_reach || !has_los) return false;
    return !enemy_near || bleed_left <= float(kBrReviveSeconds) + 0.5f;
}

// Walk to the downed squadmate only when it is safe to do so, unless the bleed timer is nearly out.
inline bool br_go_to_revive(bool live, bool drop, bool has_mate, bool in_reach, bool enemy_near, float bleed_left) {
    if (!live || drop || !has_mate || in_reach) return false;
    return !enemy_near || bleed_left <= 4.0f;
}

// Use a bandage/medkit when hurt (half health or less), carrying a heal, not already healing and
// out of a fight (nobody seen).
inline bool br_should_heal(bool drop, int health, int health_max, bool has_heal, bool enemies_seen, bool medkit_using) {
    return !drop && !medkit_using && has_heal && health > 0 && health_max > 0 && health * 2 <= health_max && !enemies_seen;
}

// The large medkit when it would help most, else the small bandage (the server's on_br_action).
inline bool br_want_large_heal(int health, int health_max, bool has_large, bool has_small) {
    return has_large && (!has_small || health + kBrMedkitHeal <= health_max);
}

// Does this crate help the bot? Throwables are left to the humans (as before). Guns are taken
// when unarmed or clearly stronger (tier included), ammo only when a carried gun takes it and is
// not full, armour when not full, either heal under its carry cap.
inline bool br_crate_helps(BrItem item, bool has_gun, float cur_power, float new_power, bool gun_takes_ammo, int clip_plus_reserve, int full_clip_plus_reserve,
                           int armor, int medkits, int medkits_large) {
    switch (item) {
        case BrItem::Weapon: return !has_gun || (new_power > cur_power * 1.15f);
        case BrItem::Ammo: return has_gun && gun_takes_ammo && clip_plus_reserve < full_clip_plus_reserve;
        case BrItem::Armor: return armor < kBrArmorMax;
        case BrItem::Medkit: return medkits < kBrMaxHeals;
        case BrItem::MedkitLarge: return medkits_large < kBrMaxHeals;
        default: return false;
    }
}

// A gun lying on the floor (a dead soldier's): take it when there is no primary at all. Taking
// one while holding another would drop that one in its place and could loop, so it is left.
inline bool br_wants_ground_gun(bool has_primary) { return !has_primary; }

// ── Scorestreaks (Team Deathmatch / Team Battle) ──────────────────────────────

// An enemy air strike warning covers the bot: it walks out of the warning circle before the
// blast (the server's kStrikeRadius and the same strike_damage_at area).
inline bool bot_in_strike(const Vec3& pos, const Vec3& at) { return flat_dist(pos, at) <= kStrikeRadius; }

// Where it walks to get clear: straight away from the strike's mark, just past its rim.
inline Vec3 bot_strike_escape(const Vec3& pos, const Vec3& at) {
    float dx = pos.x - at.x, dz = pos.z - at.z;
    float d = std::sqrt(dx * dx + dz * dz);
    if (d < 1.0f) dx = 1.0f, dz = 0.0f, d = 1.0f;
    const float reach = kStrikeRadius + 180.0f;
    return Vec3{at.x + dx / d * reach, pos.y, at.z + dz / d * reach};
}

// An enemy sentry turret covers the bot (kSentryRange, only when it can see the bot).
inline bool bot_in_sentry(const Vec3& pos, const Vec3& sentry_at) { return flat_dist(pos, sentry_at) <= kSentryRange; }
inline Vec3 bot_sentry_escape(const Vec3& pos, const Vec3& sentry_at) {
    float dx = pos.x - sentry_at.x, dz = pos.z - sentry_at.z;
    float d = std::sqrt(dx * dx + dz * dz);
    if (d < 1.0f) dx = 1.0f, dz = 0.0f, d = 1.0f;
    const float reach = kSentryRange + 200.0f;
    return Vec3{sentry_at.x + dx / d * reach, pos.y, sentry_at.z + dz / d * reach};
}

// ── Free-for-All ──────────────────────────────────────────────────────────────

// Every other living soldier is a target, bot or human; there are no team mates in Free-for-All.
inline bool ffa_target_valid(u32 self, u32 other, bool other_alive, bool other_observer) {
    return other != self && other_alive && !other_observer;
}
struct FfaTarget {
    u32 id = 0;
    Vec3 pos{};
    bool alive = false;
    bool observer = false;
};

// The nearest valid target to `self` at `self_at`: the nearest living soldier that is not itself,
// whoever they are. -1 when there is nobody. The bot target loop (Server/Source/Bots.cpp) picks
// the nearest soldier that ffa_target_valid accepts.
inline int ffa_nearest_target(u32 self, const Vec3& self_at, std::span<const FfaTarget> candidates) {
    int best = -1;
    float best_d2 = 1e30f;
    for (size_t i = 0; i < candidates.size(); ++i) {
        const FfaTarget& t = candidates[i];
        if (!ffa_target_valid(self, t.id, t.alive, t.observer)) continue;
        const float dx = t.pos.x - self_at.x, dy = t.pos.y - self_at.y, dz = t.pos.z - self_at.z;
        const float d2 = dx * dx + dy * dy + dz * dz;
        if (d2 < best_d2) best_d2 = d2, best = int(i);
    }
    return best;
}

}  // namespace lsf::botm
