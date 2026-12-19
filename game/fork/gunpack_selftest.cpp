// Frontborne pack self-test (patches 2020-2059): the six new guns in Shared/Game/Rules.cpp.
//
// Build from a prepared source tree (game root, after Apply-Fork.py, no vendor SDK needed):
//   g++ -std=c++23 -O2 -I. -IShared fork/gunpack_selftest.cpp \
//       Shared/Game/{Rules,DevContent,Registry,Items,Shop,Wear}.cpp \
//       Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp -o gunpack_selftest
//   ./gunpack_selftest
#include "Game/Rules.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>

using namespace lsf;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static bool valid_common(const WeaponDef& w) {
    return w.damage > 0 && w.magazine > 0 && w.reserve > 0 && w.rpm > 0 &&
           w.reload_time > 0 && w.draw_time > 0 && w.range > 0 && w.falloff_start > 0 &&
           w.falloff_start < w.range && w.falloff_min > 0 && w.falloff_min <= 1 &&
           w.spread_stand > 0 && w.spread_max >= w.spread_stand &&
           w.recoil_up > 0 && w.recoil_up_max >= w.recoil_up &&
           w.recoil_side > 0 && w.recoil_side_max >= w.recoil_side &&
           w.move_speed > 0 && w.ads_speed > 0 && w.ads_zoom >= 1 && w.price > 0 && w.shop;
}

int main() {
    std::printf("Frontborne pack guns in Rules.cpp:\n");
    check(weapons().size() == 88, "weapon table has 88 rows (0..87)");
    const struct {
        u16 id; const char* code; const char* model; const char* name; WeaponClass klass; Slot slot;
    } rows[] = {
        {82, "A601", "viper", "VIPER V9", WeaponClass::Smg, Slot::Primary},
        {83, "A602", "breacher", "BREACHER 12", WeaponClass::Shotgun, Slot::Secondary},
        {84, "A603", "longshot", "LONGSHOT X7", WeaponClass::Sniper, Slot::Primary},
        {85, "A604", "bulwark", "BULWARK MG", WeaponClass::MachineGun, Slot::Primary},
        {86, "A605", "pocket", "POCKET-9", WeaponClass::Pistol, Slot::Secondary},
        {87, "A606", "kestrel", "KESTREL BP-5", WeaponClass::Rifle, Slot::Primary},
    };
    for (const auto& r : rows) {
        const WeaponDef* w = weapon(r.id);
        const std::string label = std::string(r.model) + " (#" + std::to_string(r.id) + ")";
        const bool found = w && w->id == r.id && w->code == r.code && w->model == r.model &&
                           w->name == r.name && w->klass == r.klass && w->slot == r.slot;
        check(found, (label + " row: id, code, model, name, class, slot").c_str());
        if (!w) continue;
        check(valid_common(*w), (label + " stats: damage, mag, reserve, rpm, reload, draw, cone, kick, speed, price, shop").c_str());
        const WeaponDef* by_model = weapon_by_model(r.model);
        check(by_model && by_model->id == r.id, (label + " weapon_by_model").c_str());
    }

    const WeaponDef* viper = weapon(82);
    const WeaponDef* breacher = weapon(83);
    const WeaponDef* longshot = weapon(84);
    const WeaponDef* bulwark = weapon(85);
    const WeaponDef* pocket = weapon(86);
    const WeaponDef* kestrel = weapon(87);
    if (viper && breacher && longshot && bulwark && pocket && kestrel) {
        std::printf("Roles:\n");
        check(viper->automatic && viper->rpm >= 900 && viper->falloff_min < 0.7f, "VIPER: full auto, 900+ rpm, SMG falloff");
        check(viper->recoil_up < 0.25f && viper->spread_stand < 0.4f, "VIPER: low kick and tight cone");
        check(breacher->pellets == 8 && !breacher->automatic && breacher->rpm <= 90, "BREACHER: 8 pellets, slow semi/pump cycle");
        check(breacher->damage >= 20 && breacher->range <= 3000, "BREACHER: strong close range");
        check(longshot->scoped && longshot->zoom >= 8 && !longshot->scope_image.empty(), "LONGSHOT: scope with image");
        check(longshot->bolt_time > 0 && !longshot->automatic && longshot->damage >= 200, "LONGSHOT: bolt action, high damage");
        check(longshot->double_zoom == false, "LONGSHOT: single-step scope");
        check(bulwark->automatic && bulwark->magazine >= 100 && bulwark->reserve >= 200, "BULWARK: 100+ round magazine");
        check(bulwark->move_speed <= 0.78f && bulwark->ads_speed < 1.0f && bulwark->spread_max >= 3.5f, "BULWARK: slow move and ADS, wide bloom");
        check(!pocket->automatic && pocket->draw_time <= 0.3f && pocket->move_speed > 1.0f, "POCKET: semi-auto, quick draw, light");
        check(kestrel->automatic && kestrel->spread_stand <= 0.1f && kestrel->ads_speed >= 1.1f, "KESTREL: tight ADS cone, fast ADS");
    }

    std::printf("Existing guns unchanged:\n");
    const WeaponDef* m4 = weapon(0);   // arbitrary early row; check a few known ones by model
    (void)m4;
    bool ak = false, awp = false, lmg = false, glock = false, m870 = false, fired = 0;
    for (const WeaponDef& w : weapons()) {
        if (w.id >= 82) continue;
        if (w.model == "ak74" && w.damage == 30 && w.rpm == 600) ak = true;
        if (w.model == "awp" && w.bolt_time == 1.05f) awp = true;
        if (w.model == "m249" && w.magazine == 100 && w.klass == WeaponClass::MachineGun) lmg = true;
        if (w.model == "glock23" && w.klass == WeaponClass::Pistol) glock = true;
        if (w.model == "m870" && w.klass == WeaponClass::Shotgun) m870 = true;
        (void)fired;
    }
    check(ak && awp && lmg && glock && m870, "AK-74, AWP, M249, Glock23 and M870 keep their old rows and numbers");
    check(weapon(0) != nullptr && weapon(0)->id == 0, "old ids still resolve");

    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
