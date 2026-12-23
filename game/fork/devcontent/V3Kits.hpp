// V3Kits.hpp - M4A1 V3 modular kit helpers: module/socket placement, per-player kit save
// format, and the multiplayer kit message.
// Fork content: Get-Source.ps1 copies this file to Shared/Game/V3Kits.hpp.
// Header-only and engine-free, so the fork selftest builds it with g++:
//   g++ -std=c++20 -I game/fork/devcontent game/fork/v3kit_selftest.cpp
// The tables come from the generated GunsmithParts.hpp (data/gunsmith_parts_v3.json).
#pragma once

#include "GunsmithParts.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

namespace lsf::v3kit {

using gunsmith_data::PartRow;
using gunsmith_data::V3ModuleRow;
using gunsmith_data::V3SocketRow;

inline constexpr std::size_t kKitSlots = gunsmith_data::kSlotCount;  // 14, same order as AttachSlot
inline constexpr std::size_t kKitCells = 3;                          // loadout cells: primary, sidearm, melee
inline constexpr std::size_t kSpawnWire = kKitCells * kKitSlots;        // MatchPlayer.attach / Spawn.attach
inline constexpr const char* kSaveHeader = "m4v3";
inline constexpr const char* kV3Platform = "m4a1";

static_assert(kKitSlots == 14, "Gunsmith has 14 slots");
static_assert(gunsmith_data::kV3ModuleCount > 0 && gunsmith_data::kV3SocketCount > 0,
              "V3 module and socket tables are missing from GunsmithParts.hpp");

using Kit = std::array<std::uint16_t, kKitSlots>;
using SpawnWire = std::array<std::uint16_t, kSpawnWire>;

// ---- table lookups over GunsmithParts.hpp ---------------------------------

inline int slot_index(std::string_view id) {
    for (std::size_t i = 0; i < gunsmith_data::kSlotCount; ++i)
        if (id == gunsmith_data::kSlots[i].id) return static_cast<int>(i);
    return -1;
}

inline const PartRow* part_by_id(std::uint16_t id) {
    for (std::size_t i = 0; i < gunsmith_data::kPartCount; ++i)
        if (gunsmith_data::kParts[i].id == id) return &gunsmith_data::kParts[i];
    return nullptr;
}

inline const PartRow* part_by_code(std::string_view code) {
    for (std::size_t i = 0; i < gunsmith_data::kPartCount; ++i)
        if (code == gunsmith_data::kParts[i].code) return &gunsmith_data::kParts[i];
    return nullptr;
}

inline bool platform_has(const PartRow& p, std::string_view platform_id) {
    for (std::size_t i = 0; i < gunsmith_data::kPlatformCount; ++i) {
        if (platform_id != gunsmith_data::kPlatforms[i].id) continue;
        if (i < 64) return (p.platforms_lo >> i) & 1ull;
        return (p.platforms_hi >> (i - 64)) & 1ull;
    }
    return false;
}

// True when part_id is a real part for this slot and fits the M4A1.
inline bool fits_slot(std::uint16_t part_id, std::size_t slot) {
    const PartRow* p = part_by_id(part_id);
    return p && p->slot == static_cast<std::uint8_t>(slot) && platform_has(*p, kV3Platform);
}

// Zero out every entry that is unknown, in the wrong slot, or not for the M4A1.
inline Kit sanitize(const Kit& in) {
    Kit out{};
    for (std::size_t s = 0; s < kKitSlots; ++s)
        if (fits_slot(in[s], s)) out[s] = in[s];
    return out;
}

inline const V3ModuleRow* module_for_part(std::uint16_t part_id) {
    for (std::size_t i = 0; i < gunsmith_data::kV3ModuleCount; ++i)
        if (gunsmith_data::kV3Modules[i].part_id == part_id) return &gunsmith_data::kV3Modules[i];
    return nullptr;
}

inline const V3SocketRow* socket_row(std::string_view name) {
    for (std::size_t i = 0; i < gunsmith_data::kV3SocketCount; ++i)
        if (name == gunsmith_data::kV3Sockets[i].name) return &gunsmith_data::kV3Sockets[i];
    return nullptr;
}

// ---- modular placement -----------------------------------------------------

// Where the selected part's V3 mesh goes on the weapon model.
// module == nullptr: the part has no V3 geometry (slot is part of the base mesh or has
// no geometry in the reference); the base mesh stays as is.
struct Placement {
    const V3ModuleRow* module = nullptr;
    const char* socket = "";            // socket name on the V3 model ("" when no module)
    bool at_root = true;                // true: root module (base receiver) or no module
    float x = 0.0f, y = 0.0f, z = 0.0f; // socket position in model units (M4A1_ROOT child-local)
};

inline Placement placement_for_part(std::uint16_t part_id) {
    Placement out;
    const V3ModuleRow* m = module_for_part(part_id);
    if (!m) return out;
    out.module = m;
    out.socket = m->socket;
    if (std::string_view(m->socket) == "M4A1_ROOT") return out;
    if (const V3SocketRow* r = socket_row(m->socket); r) {
        out.at_root = false;
        out.x = r->x;
        out.y = r->y;
        out.z = r->z;
    }
    return out;
}

// ---- kit save format (per player, one line per V3 weapon) ------------------

//   m4v3|A006|receiver=GS101|barrel=|muzzle=AT204|...|charm=
// Fixed 14 slots in kKitSlots order; "slot=CODE" or "slot=" for empty. Every field is
// written in slot order, including empty slots. load_text is strict: wrong header,
// wrong weapon, unknown slot, malformed field, or a code that is not a part for the
// M4A1 in that slot makes it return false. The service stores the same kit as JSON
// attachments[weapon_code][slot] = "CODE" (gunsmith_parts_v3.json part list).
inline std::string save_text(const Kit& in) {
    const Kit kit = sanitize(in);
    std::string s = kSaveHeader;
    s += '|';
    s += gunsmith_data::kV3WeaponCode;
    for (std::size_t i = 0; i < kKitSlots; ++i) {
        s += '|';
        s += gunsmith_data::kSlots[i].id;
        s += '=';
        if (kit[i] != 0)
            if (const PartRow* p = part_by_id(kit[i]); p) s += p->code;
    }
    return s;
}

inline bool next_field(std::string_view text, std::size_t& pos, std::string_view& field) {
    if (pos > text.size()) return false;
    const std::size_t bar = text.find('|', pos);
    if (bar == std::string_view::npos) {
        field = text.substr(pos);
        pos = text.size() + 1;
    } else {
        field = text.substr(pos, bar - pos);
        pos = bar + 1;
    }
    return true;
}

inline bool load_text(std::string_view text, Kit& out) {
    out = Kit{};
    std::size_t pos = 0;
    std::string_view f;
    if (!next_field(text, pos, f) || f != kSaveHeader) return false;
    if (!next_field(text, pos, f) || f != gunsmith_data::kV3WeaponCode) return false;
    while (pos <= text.size()) {
        next_field(text, pos, f);
        if (f.empty()) continue;  // empty trailing field
        const std::size_t eq = f.find('=');
        if (eq == std::string_view::npos) return false;
        const int si = slot_index(f.substr(0, eq));
        if (si < 0) return false;
        const std::string_view code = f.substr(eq + 1);
        if (code.empty()) {
            out[static_cast<std::size_t>(si)] = 0;
            continue;
        }
        const PartRow* p = part_by_code(code);
        if (!p || p->slot != static_cast<std::uint8_t>(si) || !platform_has(*p, kV3Platform)) return false;
        out[static_cast<std::size_t>(si)] = p->id;
    }
    return true;
}

// ---- multiplayer kit message ------------------------------------------------

// Protocol 40 already carries the kit in its attach fields:
//   MatchPlayer.attach / Spawn.attach : kSpawnWire (42) u16, cell * kKitSlots + slot
//   Rearm.attach                      : kKitSlots (14) u16 for one loadout cell
// KitMsg is the V3 kit record for those fields. Wire bytes are little-endian:
//   [0..3] player  [4] cell (0..2)  [5..6] weapon id  [7..34] 14 x u16 part ids
inline constexpr std::size_t kKitMsgBytes = 4 + 1 + 2 + 2 * kKitSlots;
static_assert(kKitMsgBytes == 35, "kit message is 35 bytes");

struct KitMsg {
    std::uint32_t player = 0;
    std::uint8_t cell = 0;
    std::uint16_t weapon = 0;
    Kit attach{};
};

inline void put_u16(std::uint8_t* o, std::uint16_t v) {
    o[0] = static_cast<std::uint8_t>(v & 0xFFu);
    o[1] = static_cast<std::uint8_t>(v >> 8);
}

inline std::uint16_t get_u16(const std::uint8_t* i) {
    return static_cast<std::uint16_t>(i[0] | (static_cast<std::uint16_t>(i[1]) << 8));
}

// Writes 35 bytes and returns the count. The kit is sanitized before it goes out.
inline std::size_t encode_kit_msg(const KitMsg& msg, std::uint8_t out[kKitMsgBytes]) {
    out[0] = static_cast<std::uint8_t>(msg.player & 0xFFu);
    out[1] = static_cast<std::uint8_t>((msg.player >> 8) & 0xFFu);
    out[2] = static_cast<std::uint8_t>((msg.player >> 16) & 0xFFu);
    out[3] = static_cast<std::uint8_t>((msg.player >> 24) & 0xFFu);
    out[4] = msg.cell;
    put_u16(out + 5, msg.weapon);
    const Kit kit = sanitize(msg.attach);
    for (std::size_t i = 0; i < kKitSlots; ++i) put_u16(out + 7 + 2 * i, kit[i]);
    return kKitMsgBytes;
}

// Reads 35 bytes. Returns false when the buffer is too short or the cell is out of
// range. An invalid part id is not an error: it is zeroed by sanitize.
inline bool decode_kit_msg(const std::uint8_t* data, std::size_t n, KitMsg& out) {
    if (!data || n < kKitMsgBytes) return false;
    out = KitMsg{};
    out.player = static_cast<std::uint32_t>(data[0]) | (static_cast<std::uint32_t>(data[1]) << 8) |
                 (static_cast<std::uint32_t>(data[2]) << 16) | (static_cast<std::uint32_t>(data[3]) << 24);
    out.cell = data[4];
    if (out.cell >= kKitCells) return false;
    out.weapon = get_u16(data + 5);
    for (std::size_t i = 0; i < kKitSlots; ++i) out.attach[i] = get_u16(data + 7 + 2 * i);
    out.attach = sanitize(out.attach);
    return true;
}

// Helpers for the Spawn.attach / MatchPlayer.attach array (3 cells x 14 slots).
inline Kit kit_from_spawn(const SpawnWire& wire, std::size_t cell) {
    Kit k{};
    if (cell >= kKitCells) return k;
    for (std::size_t i = 0; i < kKitSlots; ++i) k[i] = wire[cell * kKitSlots + i];
    return sanitize(k);
}

inline void put_kit_in_spawn(SpawnWire& wire, std::size_t cell, const Kit& kit) {
    if (cell >= kKitCells) return;
    const Kit k = sanitize(kit);
    for (std::size_t i = 0; i < kKitSlots; ++i) wire[cell * kKitSlots + i] = k[i];
}

}  // namespace lsf::v3kit
