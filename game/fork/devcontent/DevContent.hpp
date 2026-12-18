// Dev Console content (Round 10): the dev registry the Frontborne Dev Console writes
// (game/bin/dev_registry.json) and the dev data layer beside it (game/bin/devdata).
//
// Loaded only when the game is started with --dev (or FRONTBORNE_DEV=1) and the
// registry file exists beside the executable. Without the flag, or with no registry,
// every function here is a no-op and the game behaves exactly as it does today.
//
// What the registry holds:
//   weapons[]    code "x:dev:<name>", model "x/dev/bhw/sf_a_<name>", replace "<base code>" (or
//                empty for a new slot), stats and sounds
//   characters[] code "x:dev:<name>", model "x/dev/sf_c_<name>", force/art <base force>,
//                replace "<base force>" (or empty for a new skin)
//   props[]      id, label, map, model ("x/dev/props/<name>.lma"), x/y/z (cm), yaw, scale,
//                behaviour (static/pickup/weapon_spawn) and weapon
//
// Server authority is untouched: the server reads the same shared registry and rules
// (weapon stats, force ids) as the client when both are started with --dev; props are
// placed from the registry on the client and saved back to it from placement mode.
#pragma once

#include "Game/Registry.hpp"

#include <filesystem>
#include <string>
#include <string_view>
#include <vector>

namespace lsf::dev {

// Numbers for dev content: clear of the base tables and of a server's packs (NM-4..6).
inline constexpr u16 kFirstDevWeapon = 0xD000;
inline constexpr u8 kFirstDevForce = 200;

// Whether the dev content is switched on at all (--dev / FRONTBORNE_DEV=1).
bool enabled();
void enable(bool on);

// Read <dir>/dev_registry.json; the data layer is <dir>/devdata. Returns true when a
// registry was loaded. `why` says why not when it returned false and the caller asked.
bool load_near(const std::filesystem::path& dir, std::string* why = nullptr);
void unload();

std::filesystem::path layer_dir();
std::filesystem::path registry_path();

// Overrides for base content (null when none).
const WeaponDef* weapon_override(const WeaponDef* base);
const ForceDef* force_override(const ForceDef* base);

// Added content (and overrides by code / model).
const WeaponDef* weapon(u16 id);
const WeaponDef* weapon_by_code(std::string_view code);
const ForceDef* force(u8 id);
const ForceDef* force_by_model(std::string_view model);
const PackForce* force_by_code(std::string_view code);

// Lists for session_weapons() / session_forces().
void append_weapons(std::vector<const WeaponDef*>& out);
void append_forces(std::vector<const ForceDef*>& out);

// A placed prop, as the registry holds it.
struct Prop {
    std::string id, label, map, model, behaviour, weapon;
    float x = 0, y = 0, z = 0, yaw = 0, scale = 1;
};

// Props whose map is `map` (case-insensitive).
std::vector<Prop> props_for_map(std::string_view map);
// Every distinct prop model key in the registry (for the in-game spawn key).
std::vector<std::string> prop_models();
// Weapon codes a placed weapon_spawn / pickup prop can give (dev weapons, then a few base guns).
std::vector<std::string> weapon_choices();
// Prop behaviours the placement key B cycles: static, pickup, weapon_spawn, loot_spawn, door, cover.
std::vector<std::string> prop_behaviours();
// Insert or update a prop by id in the registry file (and in memory). False when no
// registry is active or the file could not be written.
bool save_prop(const Prop& p);
bool delete_prop(std::string_view id);

}  // namespace lsf::dev
