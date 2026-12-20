// Frontborne modular weapons (Gunsmith).
//
// One data-driven model: data/gunsmith_parts.json defines the 14 slots and every part (id, slot,
// compatible base platforms, stat changes, asset name, unlock level). tools/gunsmith/gen_gunsmith.py
// turns it into Game/GunsmithParts.hpp (the constexpr table below); the Python service reads the same
// JSON (service/catalog_attachments.py), so client, server and service share one source of truth.
//
// Slots, in fixed wire and calculation order: receiver, barrel, muzzle, handguard, underbarrel,
// rear_grip, stock, magazine, ammo, optic, reticle, laser, skin, charm.
// reticle, skin and charm are cosmetic slots: their parts change no stats and do not count toward
// the gameplay part limit (gunsmith_part_limit(mode), default 5, per-mode overridable in the JSON).
//
// Stats (all part changes are percent deltas; positive always means better for the player):
//   damage, accuracy, recoil_control, mobility, handling, ads_time, reload_time, magazine_capacity.
// compute_gun_stats() is the one place where base stats and parts are combined: it sanitizes the
// kit, sums each stat's percent deltas in slot order, applies the total once, clamps, and rounds
// (floats to 0.001, magazine to a whole round). attach_weapon() then copies the result onto a
// WeaponDef and applies the non-stat extras (zoom, scope image, firing sound) in slot order.
// Both client (GameWorld::my_weapon) and server (Match::effective_weapon) call attach_weapon(), so a
// match sees the same numbers everywhere.
#pragma once

#include "Game/Rules.hpp"
#include "Game/GunsmithParts.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <span>
#include <string>
#include <string_view>

namespace lsf {

enum class AttachSlot : u8 {
    Receiver = 0, Barrel, Muzzle, Handguard, Underbarrel, RearGrip, Stock, Magazine,
    Ammo, Optic, Reticle, Laser, Skin, Charm, Count
};
inline constexpr size_t kAttachSlots = size_t(AttachSlot::Count);
static_assert(kAttachSlots == gunsmith_data::kSlotCount, "Attachments.hpp and gunsmith_parts.json slots must match");
inline constexpr size_t kAttachWire = kLoadoutSlots * kAttachSlots;
inline constexpr int kGunsmithPartLimit = gunsmith_data::kPartLimit;

// One part's stat changes, in percent (positive = better; ADS and reload time: positive = faster).
struct GunStatDelta {
    float damage = 0, accuracy = 0, recoil_control = 0, mobility = 0, handling = 0;
    float ads_time = 0, reload_time = 0, magazine_capacity = 0;
};

struct AttachDef {
    u16 id = 0;
    const char* code = "";
    const char* name = "";
    AttachSlot slot = AttachSlot::Receiver;
    bool cosmetic = false;           // cosmetic slot part: no stat changes, not counted by the limit
    std::uint64_t platforms_lo = 0, platforms_hi = 0;   // one bit per compatible platform (data/gunsmith_parts.json)
    const char* asset = "";          // asset name the Blender pipeline exports (docs/GUNSMITH.md)
    u32 price = 0;                   // coins, as the service sells it
    u16 unlock_level = 0;            // mastery unlock level (0 = no unlock level; table comes later)
    u32 colour = 0xFFFFFFFFu;        // ARGB paint/icon colour
    bool starter = false;            // owned by every account
    GunStatDelta changes;
    u8 change_count = 0;             // how many of the 8 stats this part changes
    float zoom = 1;                  // scope/ADS magnification multiplier (existing optics)
    const char* reticle = "";        // scope image override, "" none
    const char* sound = "";          // firing cue variant: "", sharp, suppressed, heavy, muted
};

inline const std::array<AttachDef, gunsmith_data::kPartCount>& attach_table() {
    static const std::array<AttachDef, gunsmith_data::kPartCount> table = [] {
        std::array<AttachDef, gunsmith_data::kPartCount> out{};
        for (size_t i = 0; i < out.size(); ++i) {
            const gunsmith_data::PartRow& r = gunsmith_data::kParts[i];
            AttachDef& a = out[i];
            a.id = r.id;
            a.code = r.code;
            a.name = r.name;
            a.slot = AttachSlot(r.slot);
            a.cosmetic = r.cosmetic;
            a.platforms_lo = r.platforms_lo;
            a.platforms_hi = r.platforms_hi;
            a.asset = r.asset;
            a.price = r.price;
            a.unlock_level = r.unlock_level;
            a.colour = r.colour;
            a.starter = r.starter;
            a.changes.damage = r.damage;
            a.changes.accuracy = r.accuracy;
            a.changes.recoil_control = r.recoil_control;
            a.changes.mobility = r.mobility;
            a.changes.handling = r.handling;
            a.changes.ads_time = r.ads_time;
            a.changes.reload_time = r.reload_time;
            a.changes.magazine_capacity = r.magazine_capacity;
            a.change_count = r.change_count;
            a.zoom = r.zoom;
            a.reticle = r.reticle;
            a.sound = r.sound;
        }
        return out;
    }();
    return table;
}

inline std::span<const AttachDef> attachments() { return attach_table(); }

inline const AttachDef* attachment(u16 id) {
    if (id == 0) return nullptr;
    for (const AttachDef& a : attach_table())
        if (a.id == id) return &a;
    return nullptr;
}

inline const AttachDef* attachment_by_code(std::string_view code) {
    for (const AttachDef& a : attach_table())
        if (code == a.code) return &a;
    return nullptr;
}

inline const char* attach_slot_id(AttachSlot s) {
    const size_t i = size_t(s);
    return i < kAttachSlots ? gunsmith_data::kSlots[i].id : "";
}
inline const char* attach_slot_name(AttachSlot s) {
    const size_t i = size_t(s);
    return i < kAttachSlots ? gunsmith_data::kSlots[i].name : "";
}
inline const char* attach_slot_short(AttachSlot s) {
    const size_t i = size_t(s);
    return i < kAttachSlots ? gunsmith_data::kSlots[i].short_name : "";
}
inline const char* attach_slot_socket(AttachSlot s) {
    const size_t i = size_t(s);
    return i < kAttachSlots ? gunsmith_data::kSlots[i].socket : "";
}
inline bool attach_slot_cosmetic(AttachSlot s) {
    const size_t i = size_t(s);
    return i < kAttachSlots && gunsmith_data::kSlots[i].cosmetic;
}

// The index of a base platform (weapon model id, e.g. "m4a1") in the data table, -1 when the model
// is not a gun platform (knives and grenades have none).
inline int attach_platform_index(std::string_view model) {
    for (size_t i = 0; i < gunsmith_data::kPlatformCount; ++i)
        if (model == gunsmith_data::kPlatforms[i].id) return int(i);
    return -1;
}

// Whether the part fits the base platform of this gun.
inline bool attach_fits(const AttachDef& a, const WeaponDef& w) {
    const int idx = attach_platform_index(w.model);
    if (idx < 0) return false;
    if (idx < 64) return (a.platforms_lo & (std::uint64_t(1) << idx)) != 0;
    return (a.platforms_hi & (std::uint64_t(1) << (idx - 64))) != 0;
}

// The gameplay part limit for a mode: the JSON's part_limit, overridden by mode_part_limits when
// that mode is listed there (by mode name, e.g. "Battle Royale").
inline int gunsmith_part_limit(Mode mode) {
    const char* name = mode_name(mode);
    for (size_t i = 0; i < gunsmith_data::kModeLimitCount; ++i)
        if (std::string_view(gunsmith_data::kModeLimits[i].mode) == name) return gunsmith_data::kModeLimits[i].limit;
    return gunsmith_data::kPartLimit;
}

// The firing sound variant of a weapon (firing_sound) as a wire number: 0 none, 1 sharp,
// 2 suppressed, 3 heavy, 4 muted.
inline u8 sound_variant_id(std::string_view s) {
    if (s == "sharp") return 1;
    if (s == "suppressed") return 2;
    if (s == "heavy") return 3;
    if (s == "muted") return 4;
    return 0;
}

// The parts chosen for one weapon, by slot.
struct AttachKit {
    std::array<u16, kAttachSlots> ids{};
};

inline AttachKit kit_from_wire(const std::array<u16, kAttachWire>& wire, size_t slot) {
    AttachKit k;
    if (slot >= kLoadoutSlots) return k;
    for (size_t i = 0; i < kAttachSlots; ++i) k.ids[i] = wire[slot * kAttachSlots + i];
    return k;
}

inline void kit_to_wire(const AttachKit& k, std::array<u16, kAttachWire>& wire, size_t slot) {
    if (slot >= kLoadoutSlots) return;
    for (size_t i = 0; i < kAttachSlots; ++i) wire[slot * kAttachSlots + i] = k.ids[i];
}

inline bool kit_empty(const AttachKit& k) {
    for (u16 id : k.ids)
        if (id != 0) return false;
    return true;
}

inline int kit_gameplay_count(const AttachKit& k) {
    int n = 0;
    for (u16 id : k.ids)
        if (const AttachDef* a = attachment(id); a && !a->cosmetic) ++n;
    return n;
}

// Drop whatever does not fit the gun, sits in the wrong slot, or goes past the gameplay part
// limit. Cosmetic parts do not count toward the limit. Fixed slot order: when a kit carries more
// than the limit, the parts in the later slots are dropped.
inline void sanitize_kit(const WeaponDef& w, AttachKit& k, int limit = kGunsmithPartLimit) {
    if (limit < 0) limit = kGunsmithPartLimit;
    int gameplay = 0;
    for (size_t i = 0; i < kAttachSlots; ++i) {
        const AttachDef* a = attachment(k.ids[i]);
        if (!a || size_t(a->slot) != i || !attach_fits(*a, w)) {
            k.ids[i] = 0;
            continue;
        }
        if (!a->cosmetic) {
            if (gameplay >= limit) {
                k.ids[i] = 0;
                continue;
            }
            ++gameplay;
        }
    }
}

// ── One stat calculation ────────────────────────────────────────────────────────

// Base ADS time at ads_speed 1.0 (matches combat::kAdsSeconds in Game/Combat.hpp); the view's
// real ADS time is kGunsmithAdsSeconds / ads_speed, and Combat.hpp clamps ads_speed to 0.25..3.0.
inline constexpr float kGunsmithAdsSeconds = 0.20f;
inline constexpr float kGunsmithMinAdsSpeed = 0.25f, kGunsmithMaxAdsSpeed = 3.0f;

// The gun's handling numbers a part can change, in gameplay units.
struct GunStats {
    float damage = 0;        // per pellet
    float spread = 0;        // hip-fire standing cone, degrees (smaller = more accurate)
    float recoil_up = 0;     // degrees of climb per shot
    float recoil_side = 0;   // degrees of sideways kick per shot
    float move_speed = 0;    // carry speed multiplier (mobility)
    float draw_time = 0;     // seconds to raise the gun (handling)
    float ads_time = 0;      // seconds into the sights
    float reload_time = 0;   // seconds
    int magazine = 0;        // rounds per magazine
};

inline float gunsmith_round3(float v) { return std::round(v * 1000.0f) / 1000.0f; }

inline GunStats base_gun_stats(const WeaponDef& w) {
    GunStats s;
    s.damage = w.damage;
    s.spread = w.spread_stand;
    s.recoil_up = w.recoil_up;
    s.recoil_side = w.recoil_side;
    s.move_speed = w.move_speed;
    s.draw_time = w.draw_time;
    s.ads_time = w.ads_speed > 0.001f ? kGunsmithAdsSeconds / w.ads_speed : kGunsmithAdsSeconds;
    s.reload_time = w.reload_time;
    s.magazine = int(w.magazine);
    return s;
}

// The single stat calculation: base stats + every equipped part, applied once, in fixed slot order.
// Percent deltas are summed per stat, applied to the base once, then clamped and rounded.
inline GunStats compute_gun_stats(const WeaponDef& base, const AttachKit& raw_kit, int limit = kGunsmithPartLimit) {
    AttachKit kit = raw_kit;
    sanitize_kit(base, kit, limit);
    GunStatDelta total{};
    for (size_t i = 0; i < kAttachSlots; ++i) {
        const AttachDef* a = attachment(kit.ids[i]);
        if (!a || size_t(a->slot) != i || a->cosmetic) continue;
        total.damage += a->changes.damage;
        total.accuracy += a->changes.accuracy;
        total.recoil_control += a->changes.recoil_control;
        total.mobility += a->changes.mobility;
        total.handling += a->changes.handling;
        total.ads_time += a->changes.ads_time;
        total.reload_time += a->changes.reload_time;
        total.magazine_capacity += a->changes.magazine_capacity;
    }
    // Keep every "percent" in a sane range: -90 % never turns a stat negative or a divisor to zero.
    auto pc = [](float pct) { return std::clamp(pct, -90.0f, 400.0f); };
    // A stat where positive percent is better and the value grows: damage, mobility.
    auto grow = [&](float v, float pct) { return v * (1.0f + pc(pct) / 100.0f); };
    // A stat where positive percent is better and the value shrinks: accuracy (spread), recoil
    // control (kick), handling (draw time), ADS time, reload time.
    auto shrink = [&](float v, float pct) { return v / (1.0f + pc(pct) / 100.0f); };

    const GunStats b = base_gun_stats(base);
    GunStats out;
    out.damage = gunsmith_round3(std::clamp(grow(b.damage, total.damage), 1.0f, 500.0f));
    out.spread = gunsmith_round3(std::clamp(shrink(b.spread, total.accuracy), 0.005f, 30.0f));
    out.recoil_up = gunsmith_round3(std::clamp(shrink(b.recoil_up, total.recoil_control), 0.005f, 20.0f));
    out.recoil_side = gunsmith_round3(std::clamp(shrink(b.recoil_side, total.recoil_control), 0.0f, 20.0f));
    out.move_speed = gunsmith_round3(std::clamp(grow(b.move_speed, total.mobility), 0.5f, 1.3f));
    out.draw_time = gunsmith_round3(std::clamp(shrink(b.draw_time, total.handling), 0.05f, 3.0f));
    out.ads_time = gunsmith_round3(std::clamp(shrink(b.ads_time, total.ads_time),
                                              kGunsmithAdsSeconds / kGunsmithMaxAdsSpeed,
                                              kGunsmithAdsSeconds / kGunsmithMinAdsSpeed));
    out.reload_time = gunsmith_round3(std::clamp(shrink(b.reload_time, total.reload_time), 0.1f, 10.0f));
    if (b.magazine > 0)
        out.magazine = int(std::clamp<long>(std::lround(double(b.magazine) * (1.0 + double(pc(total.magazine_capacity)) / 100.0)), 1, 999));
    else
        out.magazine = 0;
    return out;
}

// Copy computed stats onto a copy of the weapon. Other cone/kick fields follow the standing
// spread and upward kick ratios, so accuracy and recoil control scale the whole pattern.
inline WeaponDef apply_gun_stats(const WeaponDef& base, const GunStats& s) {
    WeaponDef w = base;
    const GunStats b = base_gun_stats(base);
    const float acc_ratio = b.spread > 1e-6f ? s.spread / b.spread : 1.0f;
    const float rec_ratio = b.recoil_up > 1e-6f ? s.recoil_up / b.recoil_up : 1.0f;
    w.damage = s.damage;
    w.spread_stand = s.spread;
    w.spread_crouch = gunsmith_round3(std::clamp(base.spread_crouch * acc_ratio, 0.005f, 30.0f));
    w.spread_per_shot = gunsmith_round3(std::clamp(base.spread_per_shot * acc_ratio, 0.0f, 30.0f));
    w.spread_max = gunsmith_round3(std::clamp(base.spread_max * acc_ratio, 0.005f, 30.0f));
    w.spread_move = gunsmith_round3(std::clamp(base.spread_move * acc_ratio, 0.005f, 60.0f));
    w.recoil_up = s.recoil_up;
    w.recoil_side = s.recoil_side;
    w.recoil_up_max = gunsmith_round3(std::clamp(base.recoil_up_max * rec_ratio, 0.01f, 30.0f));
    w.recoil_side_max = gunsmith_round3(std::clamp(base.recoil_side_max * rec_ratio, 0.0f, 30.0f));
    w.move_speed = s.move_speed;
    w.draw_time = s.draw_time;
    if (b.ads_time > 1e-6f && s.ads_time > 1e-6f)
        w.ads_speed = std::clamp(base.ads_speed * (b.ads_time / s.ads_time), kGunsmithMinAdsSpeed, kGunsmithMaxAdsSpeed);
    w.reload_time = s.reload_time;
    if (base.magazine > 0) {
        w.magazine = u16(std::clamp(s.magazine, 0, 65535));
        const long delta = long(s.magazine) - long(base.magazine);
        const long reserve = long(base.reserve) + delta * 3;
        w.reserve = u16(std::clamp<long>(reserve, 0, 65535));
    }
    return w;
}

// The gun as this kit makes it: compute_gun_stats once, copy onto the WeaponDef, then apply the
// non-stat extras (zoom, scope image, firing sound) in the same fixed slot order.
inline WeaponDef attach_weapon(const WeaponDef& base, const AttachKit& raw_kit, int limit = kGunsmithPartLimit) {
    AttachKit kit = raw_kit;
    sanitize_kit(base, kit, limit);
    WeaponDef w = apply_gun_stats(base, compute_gun_stats(base, kit, limit));
    for (size_t i = 0; i < kAttachSlots; ++i) {
        const AttachDef* a = attachment(kit.ids[i]);
        if (!a || size_t(a->slot) != i) continue;
        if (a->zoom != 1.0f) {
            if (w.scoped && w.zoom > 0) w.zoom *= a->zoom;
            else w.ads_zoom *= a->zoom;
        }
        if (a->reticle && *a->reticle) w.scope_image = a->reticle;
        if (a->sound && *a->sound) w.firing_sound = a->sound;
    }
    return w;
}

// A one-line summary of a part's stat changes for the kit cards (e.g. "+6% DMG  +4% RCL  -4% HDL").
inline std::string attach_effect_text(const AttachDef& a) {
    std::string out;
    auto add = [&](float pct, const char* label) {
        if (std::fabs(pct) < 0.05f) return;
        if (!out.empty()) out += "  ";
        char buf[32];
        std::snprintf(buf, sizeof(buf), "%+.0f%% %s", double(pct), label);
        out += buf;
    };
    add(a.changes.damage, "DMG");
    add(a.changes.accuracy, "ACC");
    add(a.changes.recoil_control, "RCL");
    add(a.changes.mobility, "MOB");
    add(a.changes.handling, "HDL");
    add(a.changes.ads_time, "ADS");
    add(a.changes.reload_time, "RLD");
    add(a.changes.magazine_capacity, "MAG");
    if (!out.empty()) return out;
    return a.cosmetic ? std::string("COSMETIC") : std::string("NO STAT CHANGE");
}

// Battle Royale loot: roll up to two random compatible gameplay parts for a picked-up gun. The
// rng state is updated, so callers can keep it across crates.
inline AttachKit roll_br_kit(const WeaponDef& w, u32& rng, int limit = kGunsmithPartLimit, int max_parts = 2) {
    AttachKit kit;
    u32 state = rng ? rng : 0x9E3779B9u;
    int picked = 0;
    for (size_t i = 0; i < kAttachSlots && picked < max_parts; ++i) {
        if (attach_slot_cosmetic(AttachSlot(i))) continue;
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        if (state % 3u == 0) continue;   // not every slot rolls a part
        const AttachDef* pick = nullptr;
        int count = 0;
        for (const AttachDef& a : attach_table()) {
            if (size_t(a.slot) != i || a.cosmetic || a.change_count == 0 || !attach_fits(a, w)) continue;
            ++count;
            if (state % u32(count) == 0) pick = &a;
        }
        if (pick) {
            kit.ids[i] = pick->id;
            ++picked;
        }
    }
    sanitize_kit(w, kit, limit);
    rng = state;
    return kit;
}

}  // namespace lsf
