// Frontborne weapon camos and operator looks (patches 1060-1099). The table mirrors
// game/service/catalog_cosmetics.py: same ids, codes, names, colours, coin prices and unlock
// text. A camo is a procedural recolour of the gun's own textures done in the model shader at
// draw time (pattern id plus two colours, no new art); an operator look recolours the soldier's
// uniform parts by class (helmet, jacket, vest, trousers, gloves, boots; one accent on the vest).
// The service owns and sells them, the game server carries the chosen camo and look to every
// client (MatchPlayer/Spawn), the client draws them and shows the picker in Home > Loadout.
#pragma once

#include "Engine/Core/Types.hpp"

#include <cstdint>
#include <map>
#include <span>
#include <string_view>

namespace lsf {

// ── Weapon camos ────────────────────────────────────────────────────────────────

struct CamoDef {
    u8 id = 0;                  // pattern id in world.hlsl (CamoColour)
    const char* code = "";      // the service's code ("CAM01")
    const char* name = "";
    u32 light = 0xFFFFFF;       // the light patches' colour
    u32 dark = 0x000000;        // the dark ground's colour
    u32 price = 0;              // coins, when the play condition is not met yet
    const char* unlock = "";    // short unlock text ("REACH SGT", "50 KILLS")
};

inline constexpr CamoDef kCamoTable[] = {
    {1, "CAM01", "Urban Slate", 0x6B7380, 0x2E343E, 150, "REACH SGT"},
    {2, "CAM02", "Desert Dust", 0xC2A878, 0x8A6E48, 150, "50 KILLS"},
    {3, "CAM03", "Arctic White", 0xDCE3EA, 0xA9B4C0, 200, "REACH SFC1"},
    {4, "CAM04", "Jungle Green", 0x5E7A4A, 0x2C3D28, 200, "150 KILLS"},
    {5, "CAM05", "Signal Orange", 0xE8721C, 0x23272E, 250, "5 WINS"},
    {6, "CAM06", "Blackout", 0x32363D, 0x0E1013, 250, "25 HEADSHOTS"},
};

inline std::span<const CamoDef> camos() { return kCamoTable; }

inline const CamoDef* camo_def(u8 id) {
    for (const CamoDef& c : kCamoTable)
        if (c.id == id) return &c;
    return nullptr;
}

inline const CamoDef* camo_from_code(std::string_view code) {
    for (const CamoDef& c : kCamoTable)
        if (code == c.code) return &c;
    return nullptr;
}

// ── Operator looks ──────────────────────────────────────────────────────────────

struct LookDef {
    u8 id = 0;                  // 1..10; 0 is "no recolour" (a bot, an old profile)
    const char* code = "";      // "LOOK01"
    const char* name = "";
    u32 helmet = 0xFFFFFF, jacket = 0xFFFFFF, vest = 0xFFFFFF, trousers = 0xFFFFFF, gloves = 0xFFFFFF, accent = 0xFFFFFF;
    u32 price = 0;
    const char* unlock = "";
    bool starter = false;
    // A full soldier model look (patches 2180-2219): the force archive folder id of its own body
    // ("v3standard" -> sf_c_v3standard in force_900.sff); null = recolour the force's own model.
    const char* model = nullptr;
    const char* desc = "";      // one short line on the Customize card
};

inline constexpr LookDef kLookTable[] = {
    {1, "LOOK01", "Frontborne Night", 0x2B3038, 0x39424E, 0x232830, 0x2E3640, 0x1D2127, 0xF47920, 0, "STARTER", true},
    {2, "LOOK02", "Ranger Olive", 0x4A5236, 0x65704A, 0x3F4630, 0x525C3E, 0x2F3426, 0xD9A441, 200, "REACH SGT", false},
    {3, "LOOK03", "Desert Recon", 0xB49E76, 0xC9B48C, 0x8C7A58, 0xB29C74, 0x6E5E44, 0xE07A2A, 200, "100 KILLS", false},
    {4, "LOOK04", "Naval Slate", 0x34495E, 0x4A6076, 0x263646, 0x3C5064, 0x1F2B38, 0x6FB7E8, 250, "3 WINS", false},
    {5, "LOOK05", "Arctic Ops", 0xC9D2DA, 0xDDE4EA, 0x8E9AA6, 0xB8C2CC, 0x5E6A76, 0x3C8FD6, 300, "REACH SFC1", false},
    {6, "LOOK06", "Crimson Guard", 0x3A2B2B, 0x5A2E2E, 0x2B1F1F, 0x3F2A2A, 0x1E1616, 0xE0483A, 300, "10 WINS", false},
    // Soldier look v3 (patches 2180-2219): full body models on the same 51-bone rig, in force_900.sff.
    // Bought with coins in the shop (no play condition); owned and equipped like the looks above.
    {7, "LOOK07", "Standard V3", 0x7A8260, 0xBCAA82, 0x5E6648, 0x6A7648, 0x463E32, 0x9E9A78, 900, "BUY IN SHOP", false, "v3standard", "Plate carrier, helmet, long sleeves"},
    {8, "LOOK08", "Recon V3", 0xBEAE86, 0x828656, 0x9A8862, 0x726A4A, 0x68583E, 0xCEBC94, 1000, "BUY IN SHOP", false, "v3recon", "Boonie hat, light chest rig, pack"},
    {9, "LOOK09", "Heavy V3", 0x5E6650, 0x444C38, 0x363A30, 0x626A52, 0x2E2E2C, 0x4A585E, 1500, "BUY IN SHOP", false, "v3heavy", "Face shield, heavy plate, pauldrons"},
    {10, "LOOK10", "Urban V3", 0x485060, 0x28303E, 0x242832, 0x1E2028, 0x22242A, 0x8294AC, 1200, "BUY IN SHOP", false, "v3urban", "Dark navy SWAT kit, goggles, patches"},
};

inline std::span<const LookDef> looks() { return kLookTable; }

inline const LookDef* look_def(u8 id) {
    for (const LookDef& l : kLookTable)
        if (l.id == id) return &l;
    return nullptr;
}

inline const LookDef* look_from_code(std::string_view code) {
    for (const LookDef& l : kLookTable)
        if (code == l.code) return &l;
    return nullptr;
}

inline constexpr u8 kDefaultLook = 1;

// The force archive folder id a look's own body model lives in ("v3recon"), or null when the
// look only recolours the force's model.
inline const char* look_model(u8 id) {
    const LookDef* l = look_def(id);
    return l && l->model && *l->model ? l->model : nullptr;
}

// ── Soldier part classes (what an operator look recolours) ──────────────────────

enum class PartClass : u8 {
    None = 0,   // not recoloured
    Jacket = 1,
    Helmet = 2,
    Vest = 3,
    Trousers = 4,
    Gloves = 5,
    Boots = 6,
    Skin = 7,   // face and hands' skin: never recoloured
    Gun = 8,    // guns and gun parts: camo goes here, never the look
};

// Read off the mesh's node name and its material's texture key (both lowercase).
inline PartClass soldier_part_class(std::string_view mesh, std::string_view texture) {
    auto has = [](std::string_view s, const char* key) { return s.find(key) != std::string_view::npos; };
    if (mesh.starts_with("gun:")) return PartClass::Gun;
    if (mesh.starts_with("hands:")) return PartClass::None;    // first-person arms
    if (texture.starts_with("weapon/") || has(texture, "/weapon/") || has(texture, "sf_a_") || has(texture, "/bhw/") || has(mesh, "gun")) return PartClass::Gun;
    if (has(mesh, "tatoo") || has(texture, "tatoo")) return PartClass::Skin;
    if (has(mesh, "helm") || has(mesh, "hat") || has(mesh, "hood") || has(texture, "helm")) return PartClass::Helmet;
    if (has(mesh, "vest") || has(mesh, "armor") || has(mesh, "armour") || has(texture, "vest") || has(texture, "armor")) return PartClass::Vest;
    if (has(mesh, "leg") || has(mesh, "pant") || has(texture, "leg") || has(texture, "pant")) return PartClass::Trousers;
    if (has(mesh, "foot") || has(mesh, "boot") || has(texture, "foot") || has(texture, "boot")) return PartClass::Boots;
    if (has(mesh, "hand") || has(mesh, "glove") || has(texture, "hand") || has(texture, "glove")) return PartClass::Gloves;
    if (has(mesh, "jacket") || has(mesh, "arm") || has(mesh, "body") || has(mesh, "torso") || has(mesh, "shirt") || has(mesh, "coat") || has(mesh, "suit")) return PartClass::Jacket;
    if (has(mesh, "head") || has(mesh, "face") || has(mesh, "mask") || has(texture, "head") || has(texture, "face")) return PartClass::Skin;
    return PartClass::None;
}

// The base colour and accent a look gives a part class; false when the class is not recoloured.
inline bool look_part_colours(const LookDef& l, PartClass cls, u32& base, u32& accent) {
    switch (cls) {
        case PartClass::Helmet: base = l.helmet; accent = l.accent; return true;
        case PartClass::Jacket: base = l.jacket; accent = l.accent; return true;
        case PartClass::Vest: base = l.vest; accent = l.accent; return true;
        case PartClass::Trousers: base = l.trousers; accent = l.accent; return true;
        case PartClass::Gloves: base = l.gloves; accent = l.accent; return true;
        case PartClass::Boots: base = l.trousers; accent = l.accent; return true;
        default: return false;
    }
}

// ── Account cosmetics for the menu previews (client process) ────────────────────
// Session refreshes these from /v1/me. ModelStage's previews (Home, the Armory) draw with the
// default style, which picks these up, so the equipped look and camo show there on their own.

inline std::map<u16, u8>& preview_camos() {
    static std::map<u16, u8> chosen;
    return chosen;
}

inline u8& preview_look() {
    static u8 chosen = 0;
    return chosen;
}

inline u8 preview_camo_for(u16 weapon_id) {
    auto it = preview_camos().find(weapon_id);
    return it == preview_camos().end() ? 0 : it->second;
}

}  // namespace lsf
