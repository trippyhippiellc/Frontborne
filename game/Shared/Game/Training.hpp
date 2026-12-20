// Frontborne training range (patches 2420-2459): the shared rules of the solo range mode.
// Header-only. The range uses the existing Training game type (Mode::Training, no teams, no
// goal, no wear, no stats). Nothing in this file changes a weapon, a mode's balance or the shop.
//
//   entry       Home > TRAINING (solo This PC match on the training_range map)
//   lanes       25 m and 50 m lanes of steel targets at fixed spacing
//   wall        the weapon wall cycles every weapon the game knows: shipped guns, pack guns and
//               the remakes when installed (weapons(), pack_weapon(), dev::append_weapons)
//   mannequins  one standing soldier for each look id in Cosmetics.hpp, evenly spaced
//   throwables  frag, smoke and flash bins: one of each again on pick-up
//   board       hit count, best hit zone and the weapon name (the always-on strip)
#pragma once

#include "Game/Rules.hpp"
#include "Game/Protocol.hpp"
#include "Game/DevContent.hpp"
#include "Game/Cosmetics.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace lsf::training {

using eng::u8;
using eng::u16;

// ── Entry and mode rules ───────────────────────────────────────────────────────
inline constexpr const char* kMapId = "training_range";
inline constexpr int kLaneCount = 2;
// Lane ranges in metres from the firing line, and the spacing between the plates.
inline constexpr float kLaneRanges[kLaneCount] = {25.0f, 50.0f};
inline constexpr float kPlateSpacing = 2.5f;      // metres between neighbouring plates
inline constexpr int kPlatesPerLane = 4;          // still plates a lane
inline constexpr float kWallReach = 220.0f;       // cm: stand this near the wall to cycle guns
inline constexpr float kBayReach = 220.0f;        // cm: stand this near a bin to refill it
// The moving targets: one slow, one fast, on rails. Speeds in metres a second.
inline constexpr float kMoveSlow = 1.5f;
inline constexpr float kMoveFast = 4.0f;
inline constexpr float kMoveMin = 0.5f, kMoveMax = 8.0f;
// Layout anchors in engine cm (x east, z north). The map generator uses the same numbers * 100.
inline constexpr float kStartX = 0.0f, kStartZ = -2000.0f;
inline constexpr float kWallX = -600.0f, kWallZ = -1800.0f;
inline constexpr float kBayX = 600.0f, kBayZ = -1800.0f;

// Training is solo only: one player, no party, no team room, no service queue.
inline constexpr bool solo_only(int players) { return players == 1; }
// Nothing in the range counts: no rank, no stats, no K/D, no shop, no wear.
inline constexpr bool records_stats() { return false; }
inline constexpr bool changes_shop() { return false; }
// The service never makes a room for it: no queue key, no team size, no report.
inline constexpr bool service_room() { return false; }
inline constexpr bool service_queue_mode(std::string_view mode) { return mode != "training"; }
// The mode number the server's fair-play report must never see (Mode::Training).
inline constexpr bool reportable_mode(u8 mode) { return mode != u8(Mode::Training); }

// ── Weapon wall ────────────────────────────────────────────────────────────────
// Every gun the game knows, in roster order: the base list (shipped guns and the pack guns
// 82-87) and the session's pack / remake weapons when they are installed. Throwables are left
// out: the bins carry them.
inline std::vector<const WeaponDef*> wall_weapons() {
    std::vector<const WeaponDef*> out;
    for (const WeaponDef& w : weapons())
        if (w.grenade == GrenadeKind::None) out.push_back(&w);
    std::vector<const WeaponDef*> extra;
    dev::append_weapons(extra);
    for (const WeaponDef* w : extra)
        if (w && w->grenade == GrenadeKind::None &&
            std::find(out.begin(), out.end(), w) == out.end())
            out.push_back(w);
    return out;
}

// The weapon after `current` on the wall, wrapping round. 0 when the wall is empty.
inline const WeaponDef* wall_next(const WeaponDef* current) {
    const std::vector<const WeaponDef*> all = wall_weapons();
    if (all.empty()) return nullptr;
    if (!current) return all.front();
    auto it = std::find_if(all.begin(), all.end(), [&](const WeaponDef* w) {
        return w->id == current->id || w->code == current->code;
    });
    if (it == all.end()) return all.front();
    ++it;
    return it == all.end() ? all.front() : *it;
}

// The weapon after `current_id` by id (the server's form: it keeps only the id).
inline u16 wall_next_id(u16 current_id) {
    const std::vector<const WeaponDef*> all = wall_weapons();
    if (all.empty()) return kNoWeapon;
    auto it = std::find_if(all.begin(), all.end(), [&](const WeaponDef* w) { return w->id == current_id; });
    if (it == all.end()) return all.front()->id;
    ++it;
    return (it == all.end() ? all.front() : *it)->id;
}

// The wall's unlimited supply: full magazine on the wall and a large reserve, normal reload kept.
inline u16 wall_reserve(const WeaponDef& w) { return u16(std::min<int>(int(w.reserve) * 4 + int(w.magazine) * 4, 999)); }

// ── Target lanes ───────────────────────────────────────────────────────────────
struct Plate {
    u8 lane = 0;          // 0: 25 m, 1: 50 m
    float range = 0;      // metres from the firing line
    float x = 0;          // metres, left (-) to right (+) of the lane centre
    bool moving = false;
    bool fast = false;    // the fast rail target (the other is slow)
};

// The still plates of both lanes at fixed spacing, then the two moving rail targets.
inline std::vector<Plate> plates() {
    std::vector<Plate> out;
    for (int lane = 0; lane < kLaneCount; ++lane)
        for (int i = 0; i < kPlatesPerLane; ++i) {
            Plate p;
            p.lane = u8(lane);
            p.range = kLaneRanges[lane];
            p.x = (float(i) - float(kPlatesPerLane - 1) * 0.5f) * kPlateSpacing;
            out.push_back(p);
        }
    Plate slow;
    slow.lane = 0;
    slow.range = kLaneRanges[0];
    slow.x = kPlateSpacing * 1.5f;
    slow.moving = true;
    out.push_back(slow);
    Plate fast;
    fast.lane = 1;
    fast.range = kLaneRanges[1];
    fast.x = -kPlateSpacing * 1.5f;
    fast.moving = true;
    fast.fast = true;
    out.push_back(fast);
    return out;
}

// The speed scale shared by the two moving targets: 1 is the normal slow / fast pair.
// Clamped to kMoveMin / kMoveMax of the base speed. Set from the dev console.
inline float move_scale = 1.0f;
inline float clamp_move_scale(float s) {
    if (!(s == s)) return 1.0f;
    return std::clamp(s, kMoveMin / kMoveSlow, kMoveMax / kMoveFast);
}
// The speed of a moving target in metres a second at the current scale.
inline float target_speed(const Plate& p, float scale) {
    const float base = p.fast ? kMoveFast : kMoveSlow;
    return base * (p.moving ? clamp_move_scale(scale) : 0.0f);
}
// The rail position (metres from the centre) at time `t` seconds: a back-and-forth sweep.
inline float rail_x(const Plate& p, float t, float scale) {
    if (!p.moving) return p.x;
    const float span = kPlateSpacing * 1.5f;
    const float speed = target_speed(p, scale);
    const float period = speed > 1e-4f ? (2.0f * span) / speed : 1e9f;
    const float phase = std::fmod(std::max(0.0f, t) + (p.fast ? 0.25f : 0.0f) * period, period) / period;
    const float tri = phase < 0.5f ? phase * 2.0f : 2.0f - phase * 2.0f;
    return -span + tri * 2.0f * span;
}

// ── Target board: hit count, best hit zone, reset ──────────────────────────────
enum class ZoneRank : u8 { None = 0, Limb, Body, Head };
inline constexpr ZoneRank zone_rank(u8 hit_zone) {
    const proto::HitZone z = proto::HitZone(hit_zone);
    switch (z) {
        case proto::HitZone::Head: return ZoneRank::Head;
        case proto::HitZone::Chest:
        case proto::HitZone::Stomach:
        case proto::HitZone::Arms: return ZoneRank::Body;
        case proto::HitZone::Legs: return ZoneRank::Limb;
        default: return ZoneRank::None;
    }
}
inline constexpr const char* zone_rank_name(ZoneRank r) {
    switch (r) {
        case ZoneRank::Head: return "HEAD";
        case ZoneRank::Body: return "BODY";
        case ZoneRank::Limb: return "LIMB";
        default: return "NONE";
    }
}
// The part name the existing hit-zone diagram uses (World/Hud.cpp draw_hit_zone).
inline constexpr const char* zone_part(u8 hit_zone) {
    switch (proto::HitZone(hit_zone)) {
        case proto::HitZone::Head: return "head";
        case proto::HitZone::Chest:
        case proto::HitZone::Stomach: return "body";
        case proto::HitZone::Arms: return "arm";
        case proto::HitZone::Legs: return "leg";
        default: return nullptr;
    }
}

struct Board {
    u16 hits = 0;
    ZoneRank best = ZoneRank::None;
    u16 head_hits = 0, body_hits = 0, limb_hits = 0;
    // Records one hit on a target: returns true when the zone is the new best.
    bool record(u8 hit_zone) {
        const ZoneRank r = zone_rank(hit_zone);
        if (r == ZoneRank::None) return false;
        ++hits;
        if (r == ZoneRank::Head) ++head_hits;
        else if (r == ZoneRank::Body) ++body_hits;
        else ++limb_hits;
        if (r > best) {
            best = r;
            return true;
        }
        return false;
    }
    void reset() { *this = Board{}; }
};

// The client's own board (one per process, updated by the hit messages and the reset key).
inline Board& board() {
    static Board b;
    return b;
}

// ── Mannequins: one standing soldier per look id in Cosmetics.hpp ──────────────
struct Mannequin {
    u8 look = 0;
    std::string_view name;
    std::string_view code;
    std::string_view model;   // the look's own body model ("v3recon"), empty: the force's own
    float x = 0;              // metres left (-) to right (+) on the spawn row
};

// The mannequin row: evenly spaced across kMannequinSpan metres, every look in the order the
// table lists it. Derived from looks(), never a fixed list.
inline constexpr float kMannequinSpan = 14.0f;
inline std::vector<Mannequin> mannequins() {
    const auto all = looks();
    std::vector<Mannequin> out;
    out.reserve(all.size());
    const float step = all.size() > 1 ? kMannequinSpan / float(all.size() - 1) : 0.0f;
    for (size_t i = 0; i < all.size(); ++i) {
        const LookDef& l = all[i];
        Mannequin m;
        m.look = l.id;
        m.name = l.name ? l.name : "";
        m.code = l.code ? l.code : "";
        m.model = look_model(l.id) ? look_model(l.id) : "";
        m.x = -kMannequinSpan * 0.5f + step * float(i);
        out.push_back(m);
    }
    return out;
}

// ── Throwable bay ──────────────────────────────────────────────────────────────
// Frag, smoke and flash: one of each again on pick-up (the normal carry of each life).
inline constexpr u8 kBayKinds = 3;
inline constexpr u8 kFragBin = 0, kSmokeBin = 1, kFlashBin = 2;
inline constexpr u8 bay_give(u8 kind) {
    switch (kind) {
        case kFragBin: return 1;
        case kSmokeBin: return 1;
        case kFlashBin: return 1;
        default: return 0;
    }
}
inline constexpr const char* bay_name(u8 kind) {
    switch (kind) {
        case kFragBin: return "FRAG";
        case kSmokeBin: return "SMOKE";
        case kFlashBin: return "FLASH";
        default: return "";
    }
}

// ── Actor count on the map ─────────────────────────────────────────────────────
// Mannequins + still plates + moving targets: the server's Training actors.
inline int actor_count() {
    return int(mannequins().size()) + kLaneCount * kPlatesPerLane + 2;
}

}  // namespace lsf::training
