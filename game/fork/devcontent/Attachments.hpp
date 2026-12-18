// Frontborne weapon attachments (patches 0620-0659): 4 slots (optic, muzzle, underbarrel,
// magazine), 6 original items each. The table mirrors game/service/catalog_attachments.py: same
// ids, codes, names, slots, compatible weapon classes, stat modifiers and paint colours. The
// service sells and stores them; the server applies them to the weapon a soldier carries; the
// client shows the same numbers through my_weapon().
#pragma once

#include "Game/Rules.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <span>
#include <string_view>

namespace lsf {

enum class AttachSlot : u8 { Optic = 0, Muzzle, Underbarrel, Magazine, Count };
inline constexpr size_t kAttachSlots = size_t(AttachSlot::Count);
inline constexpr size_t kAttachWire = kLoadoutSlots * kAttachSlots;

// One bit per gun class (WeaponClass 0..5: Rifle, Smg, Sniper, MachineGun, Shotgun, Pistol).
inline constexpr u8 attach_class(WeaponClass c) { return c < WeaponClass::Knife ? u8(1u << unsigned(c)) : u8(0); }
inline constexpr u8 kAttachAll = 0x3F;

struct AttachDef {
    u16 id = 0;
    const char* code = "";
    const char* name = "";
    AttachSlot slot = AttachSlot::Optic;
    u8 classes = 0;          // the weapon classes it fits
    float recoil = 1, spread = 1, spread_move = 1, ads_speed = 1, zoom = 1, mag_pct = 0, reload = 1;
    const char* sound = "";    // firing cue variant: "", "sharp", "suppressed", "heavy", "muted"
    const char* reticle = "";  // scope image override, "" none
    u32 price = 0;             // coins, as the service sells it
    u32 colour = 0xFFFFFFFFu;  // ARGB paint icon colour
};

inline constexpr AttachDef kAttachTable[] = {
    // Optic
    {7001, "AT101", "Reflex Sight", AttachSlot::Optic, kAttachAll, 1, 0.94f, 1, 1.12f, 1, 0, 1, "", "", 120, 0xFFE8B84Au},
    {7002, "AT102", "Holo Sight", AttachSlot::Optic, 0x3B, 1, 0.90f, 1, 0.94f, 1.10f, 0, 1, "", "", 180, 0xFF62C7E8u},
    {7003, "AT103", "Quick Dot", AttachSlot::Optic, 0x23, 1, 0.96f, 1, 1.25f, 1, 0, 1, "", "", 140, 0xFF8FE36Au},
    {7004, "AT104", "Scout Scope", AttachSlot::Optic, 0x04, 1, 0.96f, 1, 0.90f, 1.25f, 0, 1, "", "scope_msg90dmr.tga", 220, 0xFFE86A5Au},
    {7005, "AT105", "Long-Range Scope", AttachSlot::Optic, 0x04, 1, 0.94f, 1, 0.80f, 1.5f, 0, 1, "", "scope_m200.tga", 280, 0xFFC88AFFu},
    {7006, "AT106", "Canted Rail", AttachSlot::Optic, kAttachAll, 1, 0.92f, 1, 1.08f, 1.05f, 0, 1, "", "", 110, 0xFFF0D070u},
    // Muzzle
    {7011, "AT201", "Compensator", AttachSlot::Muzzle, kAttachAll, 0.85f, 0.96f, 1, 1, 1, 0, 1, "sharp", "", 160, 0xFFE8B84Au},
    {7012, "AT202", "Muzzle Brake", AttachSlot::Muzzle, 0x0F, 0.80f, 1.06f, 1, 1, 1, 0, 1, "sharp", "", 140, 0xFFE07A4Au},
    {7013, "AT203", "Flash Hider", AttachSlot::Muzzle, kAttachAll, 0.93f, 0.97f, 1, 1, 1, 0, 1, "muted", "", 100, 0xFF7A8FA8u},
    {7014, "AT204", "Suppressor", AttachSlot::Muzzle, 0x27, 0.90f, 0.95f, 1, 1, 1, 0, 1, "suppressed", "", 240, 0xFF4A6A58u},
    {7015, "AT205", "Heavy Barrel", AttachSlot::Muzzle, 0x0D, 1.12f, 0.85f, 1, 1, 1, 0, 1, "heavy", "", 170, 0xFFB86A3Au},
    {7016, "AT206", "Breacher Choke", AttachSlot::Muzzle, 0x10, 1.10f, 0.84f, 1, 1, 1, 0, 1, "heavy", "", 130, 0xFFA85A4Au},
    // Underbarrel
    {7021, "AT301", "Vertical Grip", AttachSlot::Underbarrel, kAttachAll, 0.88f, 1, 0.90f, 1, 1, 0, 1, "", "", 120, 0xFF8FA36Au},
    {7022, "AT302", "Angled Grip", AttachSlot::Underbarrel, kAttachAll, 1, 0.93f, 1, 1.15f, 1, 0, 1, "", "", 130, 0xFF62C7E8u},
    {7023, "AT303", "Stubby Grip", AttachSlot::Underbarrel, kAttachAll, 1, 0.90f, 1, 1.08f, 1, 0, 1, "", "", 110, 0xFFE8B84Au},
    {7024, "AT304", "Bipod", AttachSlot::Underbarrel, 0x0C, 0.84f, 0.90f, 1.12f, 1, 1, 0, 1, "", "", 140, 0xFF7A8FA8u},
    {7025, "AT305", "Laser Sight", AttachSlot::Underbarrel, 0x23, 1, 0.87f, 1, 1.10f, 1, 0, 1, "", "", 120, 0xFFE85A5Au},
    {7026, "AT306", "Foregrip Rail", AttachSlot::Underbarrel, kAttachAll, 0.93f, 0.96f, 1, 1, 1, 0, 1, "", "", 80, 0xFFB0B0A0u},
    // Magazine
    {7031, "AT401", "Extended Mag", AttachSlot::Magazine, kAttachAll, 1, 1, 1, 1, 1, 0.25f, 1.10f, "", "", 120, 0xFFE8B84Au},
    {7032, "AT402", "Fast Mag", AttachSlot::Magazine, kAttachAll, 1, 1, 1, 1, 1, 0, 0.80f, "", "", 130, 0xFF62C7E8u},
    {7033, "AT403", "Drum Mag", AttachSlot::Magazine, 0x0B, 1, 1, 1.05f, 1, 1, 0.60f, 1.25f, "", "", 220, 0xFFA85A4Au},
    {7034, "AT404", "Light Mag", AttachSlot::Magazine, kAttachAll, 1, 1, 1, 1.05f, 1, 0, 0.88f, "", "", 110, 0xFF8FE36Au},
    {7035, "AT405", "Quickdraw Mag", AttachSlot::Magazine, 0x23, 1, 1, 1, 1.08f, 1, 0, 0.82f, "", "", 140, 0xFFC88AFFu},
    {7036, "AT406", "Match Mag", AttachSlot::Magazine, 0x04, 1, 0.95f, 1, 1, 1, 0.20f, 1.05f, "", "", 150, 0xFFF0D070u},
};

inline std::span<const AttachDef> attachments() { return kAttachTable; }

inline const AttachDef* attachment(u16 id) {
    for (const AttachDef& a : kAttachTable)
        if (a.id == id) return &a;
    return nullptr;
}

inline const AttachDef* attachment_by_code(std::string_view code) {
    for (const AttachDef& a : kAttachTable)
        if (code == a.code) return &a;
    return nullptr;
}

inline bool attach_fits(const AttachDef& a, const WeaponDef& w) {
    return (a.classes & attach_class(w.klass)) != 0;
}

inline const char* attach_slot_name(AttachSlot s) {
    switch (s) {
        case AttachSlot::Optic: return "optic";
        case AttachSlot::Muzzle: return "muzzle";
        case AttachSlot::Underbarrel: return "underbarrel";
        case AttachSlot::Magazine: return "magazine";
        default: return "";
    }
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

// The four attachments chosen for one weapon, by slot.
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

// Drop whatever does not fit the gun or sits in the wrong slot.
inline void sanitize_kit(const WeaponDef& w, AttachKit& k) {
    for (size_t i = 0; i < kAttachSlots; ++i) {
        const AttachDef* a = attachment(k.ids[i]);
        if (!a || size_t(a->slot) != i || !attach_fits(*a, w)) k.ids[i] = 0;
    }
}

// The gun as this kit makes it: a copy of its WeaponDef with the attachments' modifiers on top.
// Both sides call this (server for damage, ammo and rate; client for cone, kick, sights, zoom,
// magazine, reload and sound), so a match sees the same numbers everywhere.
inline WeaponDef attach_weapon(const WeaponDef& base, const AttachKit& kit) {
    WeaponDef w = base;
    for (size_t i = 0; i < kAttachSlots; ++i) {
        const AttachDef* a = attachment(kit.ids[i]);
        if (!a || size_t(a->slot) != i || !attach_fits(*a, w)) continue;
        w.recoil_up *= a->recoil;
        w.recoil_side *= a->recoil;
        w.spread_stand *= a->spread;
        w.spread_crouch *= a->spread;
        w.spread_move *= a->spread * a->spread_move;
        w.spread_per_shot *= a->spread;
        w.spread_max *= a->spread;
        w.ads_speed *= a->ads_speed;
        if (a->zoom != 1.0f) {
            if (w.scoped && w.zoom > 0) w.zoom *= a->zoom;
            else w.ads_zoom *= a->zoom;
        }
        if (a->mag_pct > 0 && w.magazine > 0) {
            const int extra = std::max(1, int(std::ceil(float(w.magazine) * a->mag_pct - 1e-4f)));
            w.magazine = u16(std::min<int>(65535, int(w.magazine) + extra));
            w.reserve = u16(std::min<int>(65535, int(w.reserve) + extra * 3));
        }
        w.reload_time = std::max(0.3f, w.reload_time * a->reload);
        if (a->reticle && *a->reticle) w.scope_image = a->reticle;
        if (a->sound && *a->sound) w.firing_sound = a->sound;
    }
    return w;
}

}  // namespace lsf
