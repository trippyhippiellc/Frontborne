// Frontborne Battle Royale depth self-test (round 15, patches 0540-0555):
// squads/revive rules, loot tiers and ammo types, supply drop timing, named POIs.
//
// Build and run from a source tree (game root) with the cfg path in FRONTBORNE_BR_CONFIG:
//   g++ -std=c++23 -O2 -I. -IShared -Ivendor/SFSDK/include fork/rules_selftest.cpp \
//       Shared/Engine/Core/FileSystem.cpp -o rules_selftest
//   FRONTBORNE_BR_CONFIG=../br_maps.cfg ./rules_selftest
// Only the cmd-line path variant below needs no engine .cpp at all:
//   g++ -std=c++23 -O2 -I. -IShared -Ivendor/SFSDK/include fork/rules_selftest.cpp -o rules_selftest
//   ./rules_selftest ../br_maps.cfg
#include "Game/Modes.hpp"
#include "Game/Rules.hpp"

#include <cmath>
#include <cstdio>
#include <string>

using namespace lsf;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static void test_squads() {
    std::printf("Squads and downed/revive rules:\n");
    check(br_squad_size(0) == 1 && br_squad_size(1) == 2 && br_squad_size(2) == 3 && br_squad_size(3) == 4, "squad sizes solo 1, duo 2, trio 3, squad 4");
    check(std::string(br_squad_mode_name(0)) == "SOLO" && std::string(br_squad_mode_name(1)) == "DUO" &&
              std::string(br_squad_mode_name(2)) == "TRIO" && std::string(br_squad_mode_name(3)) == "SQUAD",
          "squad mode names");
    check(br_squad_colour(0) == 0 && br_squad_colour(1) == 1 && br_squad_colour(8) == 1 && br_squad_colour(3) == 3, "squad colours cycle 1..7, solo 0");
    // A solo soldier never goes down; a squad soldier with a standing mate does; with none he is out.
    check(!br_should_down(0, 1), "solo soldier is eliminated, not downed");
    check(br_should_down(2, 1), "squad soldier with a standing mate goes down");
    check(!br_should_down(2, 0), "squad soldier with no mate standing is eliminated");
    // Bleed-out and revive timing.
    const double t0 = 100.0;
    const double bleed = t0 + double(kBrBleedSeconds);
    check(!br_bleed_due(bleed, bleed - 0.01), "downed soldier still bleeding just before the timer");
    check(br_bleed_due(bleed, bleed), "downed soldier bleeds out at kBrBleedSeconds");
    check(br_bleed_due(bleed, bleed + 5.0), "downed soldier bleeds out after the timer");
    check(!br_revive_complete(t0, t0 + double(kBrReviveSeconds) - 0.01), "revive not complete before the hold time");
    check(br_revive_complete(t0, t0 + double(kBrReviveSeconds)), "revive completes after kBrReviveSeconds held");
    check(std::fabs(br_revive_progress(t0, t0 + double(kBrReviveSeconds) * 0.5) - 0.5f) < 1e-4f, "revive progress is half way at half the hold");
    check(br_revive_progress(0.0, t0 + 99.0) == 0.0f && !br_revive_complete(0.0, 999.0), "no revive when nobody holds Use");
    check(br_revive_progress(t0, t0 + 99.0) == 1.0f, "revive progress clamps to 1");
}

static void test_loot() {
    std::printf("Loot tiers, ammo types and heals:\n");
    check(std::string(br_tier_name(0)) == "Common" && std::string(br_tier_name(1)) == "Rare" && std::string(br_tier_name(2)) == "Epic", "tier names");
    check(br_tier_name(9) == std::string("Epic"), "tier clamps above Epic");
    check(br_tier_mult(0) == 1.0f && br_tier_mult(1) == 1.25f && br_tier_mult(2) == 1.5f, "weapon damage scales 1.0 / 1.25 / 1.5");
    check(br_tier_armour(0) == 25 && br_tier_armour(1) == 50 && br_tier_armour(2) == 75, "armour points 25 / 50 / 75");
    check(std::fabs(br_tier_armour_absorb(0) - 0.4f) < 1e-5f && std::fabs(br_tier_armour_absorb(1) - 0.5f) < 1e-5f &&
              std::fabs(br_tier_armour_absorb(2) - 0.6f) < 1e-5f,
          "armour absorbs 40 / 50 / 60 %");
    check(br_ammo_for(WeaponClass::Rifle) == BrAmmo::Medium && br_ammo_for(WeaponClass::Smg) == BrAmmo::Light &&
              br_ammo_for(WeaponClass::Pistol) == BrAmmo::Light && br_ammo_for(WeaponClass::Sniper) == BrAmmo::Heavy &&
              br_ammo_for(WeaponClass::MachineGun) == BrAmmo::Heavy && br_ammo_for(WeaponClass::Shotgun) == BrAmmo::Shell,
          "ammo types match rifle/smg/pistol/sniper/machine gun/shotgun classes");
    check(std::string(br_ammo_name(0)) == "Light" && std::string(br_ammo_name(1)) == "Medium" && std::string(br_ammo_name(2)) == "Heavy" &&
              std::string(br_ammo_name(3)) == "Shell",
          "ammo type names");
    check(kBrBandageHeal == 35 && kBrMedkitHeal == 75 && kBrBandageSeconds < kBrMedkitSeconds, "two heal sizes: bandage 35 fast, medkit 75 slow");
    check(br_heal_amount(false) == 35 && br_heal_amount(true) == 75 && br_heal_seconds(true) == kBrMedkitSeconds, "heal helpers");
    check(int(BrItem::MedkitLarge) < int(BrItem::Count) && int(BrItem::MedkitLarge) != int(BrItem::Medkit) && int(BrItem::MedkitLarge) != int(BrItem::Throwable),
          "large medkit item exists as its own crate kind");
}

static void test_supply_and_pois(const char* cfg_path) {
    std::printf("Config: supply drops, POIs, zone plan:\n");
    check(kProtocolVersion >= 30, "protocol version is 30 or later (BR squads fields present)");
    BrConfig cfg;
    const bool loaded = br_read_config_file(cfg_path, "iron_valley", cfg);
    check(loaded, "br_maps.cfg reads");
    if (!loaded) return;
    check(cfg.match_seconds == 1800.0f && cfg.drop_seconds == 25.0f && cfg.participants == 60, "Iron Valley: 1800 s, 25 s drop, 60 players");
    check(cfg.zone_radius_m == 640.0f && cfg.final_radius_m == 35.0f, "Iron Valley: start 640 m, final 35 m");
    check(cfg.spawn_points.size() == 120 && cfg.loot_points.size() == 87, "Iron Valley: 120 spawn points, 87 loot points");
    check(cfg.supply_first_s == 240.0f && cfg.supply_every_s == 300.0f && cfg.supply_max == 4 && cfg.poi_crates == 4,
          "Iron Valley: first drop 240 s, every 300 s, at most 4, 4 extra crates per POI");
    // Supply timing: due only at/after the next time, never past the cap.
    const double next = 240.0, now = 240.0;
    check(!br_supply_due(0, 4, next, now - 0.1), "no supply drop before its time");
    check(br_supply_due(0, 4, next, now), "first supply drop falls at 240 s");
    check(br_supply_due(3, 4, next, now), "fourth supply drop allowed under the cap");
    check(!br_supply_due(4, 4, next, now), "no supply drop past supply_max");
    check(!br_supply_due(0, 4, 0.0, now), "no supply drop while unscheduled (next = 0)");
    // Named points of interest: 5..8, unique names, real coordinates, positive radius.
    check(cfg.pois.size() >= 5 && cfg.pois.size() <= 8, "Iron Valley has 5 to 8 named points of interest");
    bool names_ok = true, coords_ok = true;
    for (size_t i = 0; i < cfg.pois.size(); ++i) {
        if (cfg.pois[i].name.empty() || cfg.pois[i].name.size() > 23) names_ok = false;
        for (size_t j = i + 1; j < cfg.pois.size(); ++j)
            if (cfg.pois[i].name == cfg.pois[j].name) names_ok = false;
        if (std::fabs(cfg.pois[i].at.x) > 60000.0f || std::fabs(cfg.pois[i].at.z) > 60000.0f || cfg.pois[i].radius <= 0.0f) coords_ok = false;
    }
    check(names_ok, "POI names are present and unique");
    check(coords_ok, "POI coordinates are inside the 1200 m map with a radius");
    bool has_town = false, has_base = false, has_farms = false, has_hill = false, has_docks = false;
    for (const BrPoi& p : cfg.pois) {
        has_town |= p.name == "Town";
        has_base |= p.name == "Military Base";
        has_farms |= p.name == "Farms";
        has_hill |= p.name == "Radar Hill";
        has_docks |= p.name == "Docks";
    }
    check(has_town && has_base && has_farms && has_hill && has_docks, "POIs: Town, Military Base, Farms, Radar Hill, Docks");
    // Zone plan still fits the 30 minute match with the full phase count.
    const std::vector<BrZonePlan> plan = br_zone_plan(cfg, cfg.zone_radius_m * 100.0f, cfg.final_radius_m * 100.0f);
    double sum = cfg.drop_seconds;
    bool falling = true;
    for (size_t i = 0; i < plan.size(); ++i) {
        sum += plan[i].wait + plan[i].shrink;
        if (!(plan[i].r1 < plan[i].r0)) falling = false;
        if (i + 1 < plan.size() && std::fabs(plan[i].r1 - plan[i + 1].r0) > 0.5f) falling = false;
    }
    check(plan.size() == size_t(kBrMaxPhases), "eight storm phases");
    check(std::fabs(sum - 1800.0) < 0.01, "drop + phases fill the 1800 s match");
    check(falling && std::fabs(plan.back().r1 - 3500.0f) < 0.5f, "radii fall strictly to the 35 m final circle");
    // Defaults and other maps keep no POIs and stock supply values.
    BrConfig def;
    br_default_config(def, true);
    check(def.pois.empty() && def.supply_first_s == 240.0f && def.supply_max == 4, "default config: no POIs, stock supply values");
    BrConfig foundry;
    br_read_config_file(cfg_path, "foundry", foundry);
    check(foundry.pois.empty() && foundry.match_seconds == 1500.0f, "Foundry keeps the [default] values");
}

int main(int argc, char** argv) {
    const char* path = argc > 1 ? argv[1] : "br_maps.cfg";
    test_squads();
    test_loot();
    test_supply_and_pois(path);
    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
