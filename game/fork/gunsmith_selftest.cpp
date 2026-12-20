// Frontborne modular weapon (Gunsmith) self-test.
//
// Build and run from the source tree (game root):
//   g++ -std=c++23 -O2 -I. -IShared fork/gunsmith_selftest.cpp -o gunsmith_selftest
//   ./gunsmith_selftest
//
// Checks the one stat calculation (base + parts once, fixed slot order, clamps and rounding),
// kit cleaning (wrong slot, wrong platform, unknown part, gameplay part limit, cosmetics not
// counted), the data table shape, part extras (zoom/reticle/sound) and Battle Royale loot rolls.
#include "Game/Attachments.hpp"

#include <cmath>
#include <cstdio>
#include <set>
#include <string>

using namespace lsf;

// The test does not link Rules.cpp: only the mode names used by gunsmith_part_limit are stubbed.
namespace lsf {
const ModeInfo& mode_info(Mode mode) {
    static const ModeInfo tdm{"Team Deathmatch", "TDM", true, false, true, 30, 10, 50, 5};
    static const ModeInfo br{"Battle Royale", "BR", false, false, false, 1, 1, 1, 1};
    static const ModeInfo other{"Other", "OTH", false, false, false, 1, 1, 1, 1};
    if (mode == Mode::BattleRoyale) return br;
    if (mode == Mode::TeamDeathmatch) return tdm;
    return other;
}
}  // namespace lsf

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}
static bool near(float a, float b, float eps = 0.0011f) { return std::fabs(a - b) <= eps; }

static WeaponDef m4a1() {
    WeaponDef w;
    w.id = 1;
    w.code = "A006";
    w.model = "m4a1";
    w.name = "M4A1";
    w.damage = 32;
    w.spread_stand = 0.32f;
    w.recoil_up = 0.38f;
    w.recoil_side = 0.22f;
    w.move_speed = 0.95f;
    w.draw_time = 0.55f;
    w.ads_speed = 1.0f;
    w.ads_zoom = 1.0f;
    w.reload_time = 2.4f;
    w.magazine = 30;
    w.reserve = 90;
    return w;
}

static WeaponDef awp() {
    WeaponDef w;
    w.id = 2;
    w.code = "A020";
    w.model = "awp";
    w.name = "AWP";
    w.damage = 120;
    w.spread_stand = 0.05f;
    w.recoil_up = 1.2f;
    w.recoil_side = 0.3f;
    w.move_speed = 0.88f;
    w.draw_time = 0.7f;
    w.ads_speed = 1.0f;
    w.reload_time = 3.2f;
    w.magazine = 5;
    w.reserve = 20;
    w.scoped = true;
    w.zoom = 4.0f;
    return w;
}

static AttachKit kit_of(std::initializer_list<std::pair<AttachSlot, u16>> parts) {
    AttachKit k;
    for (const auto& [s, id] : parts) k.ids[size_t(s)] = id;
    return k;
}

static void test_data_table() {
    std::printf("Data table (data/gunsmith_parts.json -> GunsmithParts.hpp):\n");
    check(kAttachSlots == 14, "14 slots");
    static const char* const kExpected[14] = {"receiver", "barrel", "muzzle", "handguard", "underbarrel",
                                              "rear_grip", "stock", "magazine", "ammo", "optic",
                                              "reticle", "laser", "skin", "charm"};
    bool order_ok = true;
    for (size_t i = 0; i < kAttachSlots; ++i)
        if (std::string(attach_slot_id(AttachSlot(i))) != kExpected[i]) order_ok = false;
    check(order_ok, "slot ids and fixed order match the specification");
    check(kGunsmithPartLimit == 5, "default gameplay part limit is 5");
    check(gunsmith_part_limit(Mode::TeamDeathmatch) == 5 && gunsmith_part_limit(Mode::BattleRoyale) == 5,
          "part limit returns the default for modes with no override");
    check(attach_platform_index("m4a1") >= 0 && attach_platform_index("knife") == -1, "m4a1 is a platform, knife is not");
    std::set<u16> ids;
    std::set<std::string> codes, assets;
    bool fields_ok = true, cosmetic_ok = true, count_ok = true;
    for (const AttachDef& a : attachments()) {
        ids.insert(a.id);
        codes.insert(a.code);
        assets.insert(a.asset);
        if (!a.id || !*a.code || !*a.name || !*a.asset || size_t(a.slot) >= kAttachSlots) fields_ok = false;
        const bool cosmetic_slot = attach_slot_cosmetic(a.slot);
        if (bool(a.cosmetic) != cosmetic_slot) cosmetic_ok = false;
        if (a.cosmetic && a.change_count != 0) cosmetic_ok = false;
        int n = 0;
        const float ch[8] = {a.changes.damage, a.changes.accuracy, a.changes.recoil_control, a.changes.mobility,
                             a.changes.handling, a.changes.ads_time, a.changes.reload_time, a.changes.magazine_capacity};
        for (float v : ch)
            if (std::fabs(v) > 0.0001f) ++n;
        if (n != int(a.change_count)) count_ok = false;
    }
    check(ids.size() == attachments().size() && codes.size() == attachments().size() && assets.size() == attachments().size(),
          "every part has a unique id, code and asset name");
    check(fields_ok, "every part has id, code, name, asset and a valid slot");
    check(cosmetic_ok, "cosmetic slots (reticle, skin, charm) change no stats");
    check(count_ok, "change_count matches the number of non-zero stat changes");
    const AttachDef* gs102 = attachment_by_code("GS102");
    const WeaponDef m = m4a1();
    check(gs102 != nullptr && attach_fits(*gs102, m), "GS102 exists and fits the M4A1");
    check(!attach_fits(*gs102, awp()), "GS102 (M4A1 receiver) does not fit the AWP");
    check(attachment(9999) == nullptr, "unknown part id 9999 is not in the table");
}

static void test_empty_equals_base() {
    std::printf("Empty kit = base stats:\n");
    const WeaponDef m = m4a1();
    const GunStats b = base_gun_stats(m);
    const GunStats s = compute_gun_stats(m, AttachKit{});
    check(near(s.damage, 32.0f) && near(b.damage, 32.0f), "base damage 32");
    check(near(s.spread, 0.32f), "base spread 0.32 deg");
    check(near(s.recoil_up, 0.38f), "base recoil up 0.38 deg");
    check(near(s.move_speed, 0.95f), "base move speed 0.95");
    check(near(s.draw_time, 0.55f), "base draw time 0.55 s");
    check(near(s.ads_time, 0.20f), "base ADS time 0.20 s");
    check(near(s.reload_time, 2.4f), "base reload time 2.4 s");
    check(s.magazine == 30 && b.magazine == 30, "base magazine 30");
    const WeaponDef w = attach_weapon(m, AttachKit{});
    check(w.damage == m.damage && w.spread_stand == m.spread_stand && w.recoil_up == m.recoil_up &&
              w.move_speed == m.move_speed && w.draw_time == m.draw_time && w.ads_speed == m.ads_speed &&
              w.reload_time == m.reload_time && w.magazine == m.magazine && w.reserve == m.reserve,
          "attach_weapon with an empty kit returns the base weapon unchanged");
    check(kit_gameplay_count(AttachKit{}) == 0, "empty kit has 0 gameplay parts");
}

static void test_one_part() {
    std::printf("One part (GS102 receiver: +6%% damage, +4%% recoil control, -5%% mobility, -4%% handling):\n");
    const WeaponDef m = m4a1();
    const AttachKit k = kit_of({{AttachSlot::Receiver, 7102}});
    const GunStats s = compute_gun_stats(m, k);
    check(near(s.damage, 33.92f), "damage 32 * 1.06 = 33.92");
    check(near(s.recoil_up, 0.365f), "recoil up 0.38 / 1.04 = 0.365 deg");
    check(near(s.recoil_side, 0.212f), "recoil side 0.22 / 1.04 = 0.212 deg");
    check(near(s.move_speed, 0.902f), "move speed 0.95 * 0.95 = 0.902 (rounded to 0.001)");
    check(near(s.draw_time, 0.573f), "draw time 0.55 / 0.96 = 0.573 s");
    check(near(s.ads_time, 0.2f) && near(s.reload_time, 2.4f) && s.magazine == 30, "untouched stats stay at base");
    const WeaponDef w = attach_weapon(m, k);
    check(near(w.damage, 33.92f) && near(w.recoil_up_max, 5.5f * 0.365f / 0.38f) && near(w.ads_speed, 1.0f),
          "attach_weapon copies stats and scales recoil_up_max by the same ratio");
    check(w.reserve == m.reserve, "unchanged magazine leaves reserve ammo alone");
    check(kit_gameplay_count(k) == 1, "one gameplay part counted");
}

static void test_stacking_and_order() {
    std::printf("Stacking parts in fixed slot order (once, not compounded):\n");
    const WeaponDef m = m4a1();
    // receiver GS102 (+6 dmg, +4 rcl, -5 mob, -4 hdl), optic AT101 (+6.4 acc, +12 ads),
    // underbarrel AT303 (+11.1 acc, +8 ads), magazine AT401 (-9.1 reload, +25 mag).
    const AttachKit k = kit_of({{AttachSlot::Receiver, 7102}, {AttachSlot::Magazine, 7031},
                                {AttachSlot::Optic, 7001}, {AttachSlot::Underbarrel, 7023}});
    const GunStats s = compute_gun_stats(m, k);
    check(near(s.damage, 33.92f), "damage +6% once = 33.92");
    check(near(s.spread, 0.272f), "accuracy +6.4% +11.1% = +17.5%: spread 0.32 / 1.175 = 0.272 deg");
    check(near(s.ads_time, 0.167f), "ADS +12% +8% = +20%: 0.20 / 1.2 = 0.167 s");
    check(near(s.reload_time, 2.64f), "reload -9.1%: 2.4 / 0.909 = 2.64 s");
    check(s.magazine == 38, "magazine +25%: round(30 * 1.25) = round(37.5) = 38");
    check(near(s.move_speed, 0.902f), "mobility -5%: 0.902");
    check(near(s.recoil_up, 0.365f), "recoil control +4%: 0.365 deg");
    const GunStats r = compute_gun_stats(m, k);
    check(near(r.damage, s.damage) && near(r.spread, s.spread) && near(r.ads_time, s.ads_time) &&
              r.magazine == s.magazine && near(r.reload_time, s.reload_time),
          "same kit gives the same numbers on every call (fixed slot order)");
    const WeaponDef w = attach_weapon(m, k);
    check(w.magazine == 38 && w.reserve == 90 + 8 * 3, "attach_weapon: magazine 38, reserve 114 (extra rounds * 3)");
    check(near(w.ads_speed, 0.2f / 0.167f), "ads_speed = 1.0 * (0.20 / 0.167) = 1.198");
    check(kit_gameplay_count(k) == 4, "four gameplay parts counted");
}

static void test_reject_incompatible() {
    std::printf("Incompatible, wrong-slot and unknown parts are rejected:\n");
    const WeaponDef m = m4a1(), a = awp();
    const AttachKit on_awp = kit_of({{AttachSlot::Receiver, 7102}});   // M4A1-only receiver
    AttachKit cleaned = on_awp;
    sanitize_kit(a, cleaned);
    check(cleaned.ids[0] == 0 && kit_empty(cleaned), "sanitize_kit drops a part that does not fit the base platform");
    const GunStats s = compute_gun_stats(a, on_awp);
    check(near(s.damage, 120.0f) && near(s.spread, 0.05f) && near(s.recoil_up, 1.2f),
          "compute_gun_stats on AWP ignores the M4A1 receiver (stats = AWP base)");
    const AttachKit wrong_slot = kit_of({{AttachSlot::Barrel, 7102}});   // receiver id in the barrel slot
    AttachKit c2 = wrong_slot;
    sanitize_kit(m, c2);
    check(c2.ids[size_t(AttachSlot::Barrel)] == 0 && kit_empty(c2), "sanitize_kit drops a part in the wrong slot");
    const GunStats s2 = compute_gun_stats(m, wrong_slot);
    check(near(s2.damage, 32.0f) && s2.magazine == 30, "wrong-slot part changes no stats");
    const AttachKit unknown = kit_of({{AttachSlot::Optic, 9999}});
    AttachKit c3 = unknown;
    sanitize_kit(m, c3);
    check(c3.ids[size_t(AttachSlot::Optic)] == 0 && near(compute_gun_stats(m, unknown).spread, 0.32f),
          "unknown part id 9999 is dropped and changes no stats");
    const AttachKit brand = kit_of({{AttachSlot::Receiver, 7233}});   // GS number that does not exist
    check(attachment(7233) == nullptr && near(compute_gun_stats(m, brand).damage, 32.0f),
          "invented part id 7233 changes no stats");
}

static void test_no_stat_and_cosmetic() {
    std::printf("No-stat gameplay part and cosmetic parts:\n");
    const WeaponDef m = m4a1();
    const AttachKit plain = kit_of({{AttachSlot::Receiver, 7101}});   // GS101: all stat changes 0
    const GunStats s = compute_gun_stats(m, plain);
    check(near(s.damage, 32.0f) && near(s.spread, 0.32f) && near(s.ads_time, 0.2f) && near(s.reload_time, 2.4f) && s.magazine == 30,
          "GS101 (no stat changes) leaves every stat at base");
    check(kit_gameplay_count(plain) == 1, "GS101 is a gameplay part and counts toward the limit");
    const AttachKit cos = kit_of({{AttachSlot::Reticle, 7172}, {AttachSlot::Skin, 7181}, {AttachSlot::Charm, 7191}});
    check(attach_slot_cosmetic(AttachSlot::Reticle) && attach_slot_cosmetic(AttachSlot::Skin) && attach_slot_cosmetic(AttachSlot::Charm),
          "reticle, skin and charm are cosmetic slots");
    check(kit_gameplay_count(cos) == 0, "cosmetic parts do not count toward the gameplay limit");
    const GunStats c = compute_gun_stats(m, cos);
    check(near(c.damage, s.damage) && near(c.spread, s.spread) && near(c.reload_time, s.reload_time) && c.magazine == 30,
          "cosmetic kit changes no stats");
}

static void test_limit() {
    std::printf("Gameplay part limit (5; cosmetics do not count):\n");
    const WeaponDef m = m4a1();
    // Six gameplay parts across slots: receiver, barrel, muzzle, handguard, rear grip, stock.
    AttachKit six = kit_of({{AttachSlot::Receiver, 7102}, {AttachSlot::Barrel, 7111}, {AttachSlot::Muzzle, 7011},
                            {AttachSlot::Handguard, 7121}, {AttachSlot::RearGrip, 7131}, {AttachSlot::Stock, 7141}});
    AttachKit five = six;
    five.ids[size_t(AttachSlot::Stock)] = 0;
    check(kit_gameplay_count(six) == 6, "kit starts with 6 gameplay parts");
    AttachKit c = six;
    sanitize_kit(m, c, kGunsmithPartLimit);
    check(kit_gameplay_count(c) == 5 && c.ids[size_t(AttachSlot::Stock)] == 0,
          "6 gameplay parts: the part in the last slot (stock) is dropped, 5 remain");
    const GunStats s6 = compute_gun_stats(m, six);
    const GunStats s5 = compute_gun_stats(m, five);
    check(near(s6.spread, s5.spread) && near(s6.damage, s5.damage) && near(s6.recoil_up, s5.recoil_up) &&
              near(s6.move_speed, s5.move_speed),
          "stats of a 6-part kit equal the 5 kept parts (stock changes not applied)");
    AttachKit with_cos = six;
    with_cos.ids[size_t(AttachSlot::Reticle)] = 7172;
    with_cos.ids[size_t(AttachSlot::Skin)] = 7181;
    AttachKit c2 = with_cos;
    sanitize_kit(m, c2, kGunsmithPartLimit);
    check(kit_gameplay_count(c2) == 5 && c2.ids[size_t(AttachSlot::Reticle)] == 7172 && c2.ids[size_t(AttachSlot::Skin)] == 7181,
          "cosmetic parts stay equipped when the gameplay limit is full");
    const GunStats s_lim = compute_gun_stats(m, six, 3);
    AttachKit three = six;
    sanitize_kit(m, three, 3);
    check(kit_gameplay_count(three) == 3 && three.ids[size_t(AttachSlot::Handguard)] == 0 && three.ids[size_t(AttachSlot::RearGrip)] == 0 &&
              three.ids[size_t(AttachSlot::Stock)] == 0,
          "mode limit 3 keeps the first three gameplay slots and drops handguard, rear grip and stock");
    const GunStats s3 = compute_gun_stats(m, six, 3);
    check(near(s3.spread, 0.32f / 1.092f) && near(s3.damage, 33.92f) && near(s_lim.damage, s3.damage),
          "limit 3: barrel +5% and muzzle +4.2% accuracy apply (spread 0.293), handguard and later parts do not");
}

static void test_extras() {
    std::printf("Non-stat extras (zoom, scope image, firing sound):\n");
    const WeaponDef a = awp();
    const AttachKit scope = kit_of({{AttachSlot::Optic, 7004}});   // AT104: zoom 1.25, scope_msg90dmr.tga
    const WeaponDef wa = attach_weapon(a, scope);
    check(near(wa.zoom, 5.0f), "AWP zoom 4.0 * AT104 1.25 = 5.0");
    check(wa.scope_image == "scope_msg90dmr.tga", "AT104 sets scope image scope_msg90dmr.tga");
    const AttachDef* at101 = attachment_by_code("AT101");
    check(at101 && at101->zoom == 1.0f, "AT101 keeps zoom 1.0 (no zoom change)");
    const WeaponDef m = m4a1();
    const WeaponDef wm = attach_weapon(m, kit_of({{AttachSlot::Muzzle, 7014}}));   // AT204 suppressed
    check(wm.firing_sound == "suppressed", "AT204 sets firing_sound suppressed");
    const WeaponDef wm2 = attach_weapon(m, kit_of({{AttachSlot::Muzzle, 7011}}));   // AT201 sharp
    check(wm2.firing_sound == "sharp", "AT201 sets firing_sound sharp");
}

static void test_effect_text() {
    std::printf("Kit card effect text:\n");
    const AttachDef* gs102 = attachment_by_code("GS102");
    const std::string t = attach_effect_text(*gs102);
    check(t.find("+6% DMG") != std::string::npos && t.find("+4% RCL") != std::string::npos &&
              t.find("-5% MOB") != std::string::npos && t.find("-4% HDL") != std::string::npos,
          "GS102 text lists +6% DMG +4% RCL -5% MOB -4% HDL");
    const AttachDef* skin = attachment_by_code("GS181");
    check(attach_effect_text(*skin) == "COSMETIC", "cosmetic GS181 text is COSMETIC");
    const AttachDef* gs101 = attachment_by_code("GS101");
    check(attach_effect_text(*gs101) == "NO STAT CHANGE", "GS101 text is NO STAT CHANGE");
}

static void test_br_roll() {
    std::printf("Battle Royale loot rolls (up to 2 compatible gameplay parts):\n");
    const WeaponDef m = m4a1();
    for (u32 seed = 1; seed <= 50; ++seed) {
        u32 state = seed * 2654435761u;
        const AttachKit k = roll_br_kit(m, state, gunsmith_part_limit(Mode::BattleRoyale));
        const int n = kit_gameplay_count(k);
        bool fits = n <= 2;
        for (size_t i = 0; i < kAttachSlots; ++i) {
            if (k.ids[i] == 0) continue;
            const AttachDef* a = attachment(k.ids[i]);
            if (!a || size_t(a->slot) != i || a->cosmetic || a->change_count == 0 || !attach_fits(*a, m)) fits = false;
        }
        if (!fits) {
            check(false, "roll_br_kit returned an invalid part");
            return;
        }
    }
    check(true, "50 seeds: every rolled kit has 0..2 parts, all fitting the M4A1, in the right slot, with stats");
    u32 st = 12345, st2 = 12345;
    AttachKit k1 = roll_br_kit(m, st), k2 = roll_br_kit(m, st2);
    check(k1.ids == k2.ids && st == st2, "roll_br_kit is deterministic for the same seed");
    bool seen_one = false, seen_two = false, cap_ok = true;
    for (u32 seed = 1; seed <= 40; ++seed) {
        u32 s = seed * 2246822519u;
        const int n = kit_gameplay_count(roll_br_kit(m, s));
        if (n == 2) seen_two = true;
        u32 s1 = seed * 2246822519u;
        const int n1 = kit_gameplay_count(roll_br_kit(m, s1, 5, 1));
        if (n1 == 1) seen_one = true;
        if (n1 > 1) cap_ok = false;
    }
    check(seen_two && seen_one && cap_ok, "rolls give 2 parts by default and at most 1 with max_parts 1");
    const AttachKit empty = roll_br_kit(awp(), st, 5, 0);
    check(kit_empty(empty), "max_parts 0 rolls an empty kit");
}

int main() {
    std::printf("Gunsmith self-test\n");
    test_data_table();
    test_empty_equals_base();
    test_one_part();
    test_stacking_and_order();
    test_reject_incompatible();
    test_no_stat_and_cosmetic();
    test_limit();
    test_extras();
    test_effect_text();
    test_br_roll();
    std::printf("gunsmith_selftest: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
