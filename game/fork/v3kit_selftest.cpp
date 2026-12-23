// v3kit_selftest.cpp - offline test for fork/devcontent/V3Kits.hpp and the generated
// GunsmithParts.hpp V3 tables. Builds with g++ only (no engine, no Windows):
//   g++ -std=c++20 -O2 -Wall -Wextra -Werror -I game/fork/devcontent game/fork/v3kit_selftest.cpp -o v3kit_selftest
#include "V3Kits.hpp"

#include <cstdio>
#include <cstring>

using namespace lsf::v3kit;
using namespace lsf::gunsmith_data;

static int g_checks = 0;
static int g_failed = 0;

static void check(bool ok, const char* expr, const char* file, int line) {
    ++g_checks;
    if (!ok) {
        ++g_failed;
        std::printf("FAIL %s:%d: %s\n", file, line, expr);
    }
}

#define CHECK(cond) check((cond), #cond, __FILE__, __LINE__)

static Kit make_kit() {
    Kit k{};
    k[slot_index("receiver")] = part_by_code("GS101")->id;
    k[slot_index("muzzle")] = part_by_code("AT204")->id;
    k[slot_index("stock")] = part_by_code("GS141")->id;
    k[slot_index("magazine")] = part_by_code("AT404")->id;
    k[slot_index("optic")] = part_by_code("AT101")->id;
    k[slot_index("reticle")] = part_by_code("GS174")->id;
    return k;
}

int main() {
    // ---- table shape -------------------------------------------------------
    CHECK(kKitSlots == 14);
    CHECK(kKitCells == 3);
    CHECK(kSpawnWire == 42);
    CHECK(kKitMsgBytes == 35);
    CHECK(kSlotCount == 14);
    CHECK(kPartCount == 50);
    CHECK(kV3ModuleCount == 17);
    CHECK(kV3SocketCount == 14);
    CHECK(kV3BudgetFp == 20000 && kV3BudgetTp == 14000 && kV3BudgetIcon == 3000);
    const char* slot_names[14] = {"receiver", "barrel", "muzzle", "handguard", "underbarrel", "rear_grip", "stock",
                                  "magazine", "ammo", "optic", "reticle", "laser", "skin", "charm"};
    for (std::size_t i = 0; i < 14; ++i) CHECK(std::strcmp(lsf::gunsmith_data::kSlots[i].id, slot_names[i]) == 0 && slot_index(lsf::gunsmith_data::kSlots[i].id) == int(i));

    // ---- part ids and codes are unique -------------------------------------
    for (std::size_t i = 0; i < kPartCount; ++i)
        for (std::size_t j = i + 1; j < kPartCount; ++j) {
            CHECK(kParts[i].id != kParts[j].id);
            CHECK(std::strcmp(kParts[i].code, kParts[j].code) != 0);
        }

    // ---- reticle_CROSS: GS174, cosmetic, values copied from GS173 ----------
    const PartRow* cross = part_by_code("GS174");
    const PartRow* mildot = part_by_code("GS173");
    CHECK(cross && mildot);
    CHECK(cross->id == 7174);
    CHECK(std::strcmp(cross->name, "Cross Reticle") == 0);
    CHECK(cross->slot == slot_index("reticle"));
    CHECK(std::strcmp(cross->asset, "gs_reticle_m4_cross") == 0);
    CHECK(cross->cosmetic && cross->change_count == 0);
    CHECK(cross->price == mildot->price && cross->unlock_level == mildot->unlock_level);
    CHECK(cross->colour == mildot->colour && cross->starter == mildot->starter);
    CHECK(cross->zoom == mildot->zoom && cross->reticle[0] == 0 && cross->sound[0] == 0);
    CHECK(cross->damage == 0 && cross->accuracy == 0 && cross->recoil_control == 0 && cross->mobility == 0);
    CHECK(cross->handling == 0 && cross->ads_time == 0 && cross->reload_time == 0 && cross->magazine_capacity == 0);
    CHECK(fits_slot(cross->id, slot_index("reticle")));
    CHECK(part_by_id(7174) == cross);

    // ---- all four reticles are selectable and mapped -----------------------
    const char* reticles[4] = {"GS171", "GS172", "GS173", "GS174"};
    const char* reticle_mods[4] = {"reticle_CIRCLE", "reticle_CHEVRON", "reticle_DOT", "reticle_CROSS"};
    for (int i = 0; i < 4; ++i) {
        const PartRow* p = part_by_code(reticles[i]);
        CHECK(p && p->cosmetic && p->change_count == 0 && p->slot == slot_index("reticle"));
        const V3ModuleRow* m = p ? module_for_part(p->id) : nullptr;
        CHECK(m && std::strcmp(m->module, reticle_mods[i]) == 0);
        CHECK(m && std::strcmp(m->socket, "Socket_Reticle") == 0);
    }

    // ---- skin: GS182, baked atlas, no separate mesh ------------------------
    CHECK(std::strcmp(kV3SkinPartCode, "GS182") == 0);
    const PartRow* skin = part_by_code(kV3SkinPartCode);
    CHECK(skin && skin->id == kV3SkinPartId && skin->id == 7182);
    CHECK(skin && skin->slot == slot_index("skin") && fits_slot(skin->id, slot_index("skin")));
    CHECK(skin && module_for_part(skin->id) == nullptr);

    // ---- module table rows match the parts table ---------------------------
    for (std::size_t i = 0; i < kV3ModuleCount; ++i) {
        const V3ModuleRow& m = kV3Modules[i];
        const PartRow* p = part_by_id(m.part_id);
        CHECK(p != nullptr);
        if (!p) continue;
        CHECK(p->slot == m.slot);
        CHECK(std::strcmp(p->code, m.part_code) == 0);
        CHECK(std::strcmp(p->asset, m.asset) == 0);
        CHECK(platform_has(*p, "m4a1"));
        CHECK(module_for_part(m.part_id) == &m);
        CHECK(m.tris > 0 && m.atlas_size >= 256 && m.atlas_size <= 1024);
        CHECK(std::strcmp(m.socket, "M4A1_ROOT") == 0 || socket_row(m.socket) != nullptr);
        const std::size_t ll = std::strlen(m.lma), dl = std::strlen(m.dds);
        CHECK(ll > 4 && std::strcmp(m.lma + ll - 4, ".lma") == 0);
        CHECK(dl > 4 && std::strcmp(m.dds + dl - 4, ".dds") == 0);
        for (std::size_t j = i + 1; j < kV3ModuleCount; ++j) CHECK(m.part_id != kV3Modules[j].part_id);
    }
    CHECK(module_for_part(0xFFFF) == nullptr);

    // ---- socket placement ---------------------------------------------------
    Placement base = placement_for_part(part_by_code("GS101")->id);
    CHECK(base.module && std::strcmp(base.module->module, "base") == 0 && base.at_root);
    CHECK(std::strcmp(base.socket, "M4A1_ROOT") == 0 && base.x == 0.0f && base.y == 0.0f && base.z == 0.0f);
    Placement ret = placement_for_part(7174);
    const V3SocketRow* ret_sock = socket_row("Socket_Reticle");
    CHECK(ret.module && std::strcmp(ret.module->module, "reticle_CROSS") == 0);
    CHECK(ret_sock && !ret.at_root && ret.x == ret_sock->x && ret.y == ret_sock->y && ret.z == ret_sock->z);
    CHECK(ret.x == -18.0258f && ret.y == 24.8927f && ret.z == 0.0f);
    Placement optic = placement_for_part(part_by_code("AT101")->id);
    CHECK(optic.module && std::strcmp(optic.module->module, "optic_AT101") == 0 && !optic.at_root);
    CHECK(std::strcmp(optic.socket, "Socket_Optic") == 0);
    Placement nomod = placement_for_part(part_by_code("GS111")->id);  // barrel: base mesh part
    CHECK(nomod.module == nullptr && nomod.at_root && nomod.x == 0.0f);
    CHECK(placement_for_part(0xFFFF).module == nullptr);
    CHECK(socket_row("Socket_Nope") == nullptr);

    // ---- kit save format -----------------------------------------------------
    const Kit kit = make_kit();
    const std::string text = save_text(kit);
    const std::string expect =
        "m4v3|A006|receiver=GS101|barrel=|muzzle=AT204|handguard=|underbarrel=|rear_grip=|stock=GS141|"
        "magazine=AT404|ammo=|optic=AT101|reticle=GS174|laser=|skin=|charm=";
    CHECK(text == expect);
    Kit back{};
    CHECK(load_text(text, back));
    CHECK(back == kit);
    const std::string empty_text = save_text(Kit{});
    CHECK(empty_text == "m4v3|A006|receiver=|barrel=|muzzle=|handguard=|underbarrel=|rear_grip=|stock=|"
                        "magazine=|ammo=|optic=|reticle=|laser=|skin=|charm=");
    Kit empty_back{};
    empty_back[3] = 7011;
    CHECK(load_text(empty_text, empty_back) && empty_back == Kit{});
    // Out of order, short form (missing slots stay 0), and a trailing bar are accepted.
    Kit short_kit{};
    short_kit[slot_index("reticle")] = 7174;
    short_kit[slot_index("receiver")] = 7101;
    Kit loaded{};
    CHECK(load_text("m4v3|A006|reticle=GS174|receiver=GS101|", loaded));
    CHECK(loaded == short_kit);
    CHECK(load_text("m4v3|A006|reticle=GS174||receiver=GS101", loaded) && loaded == short_kit);
    // Strict rejections.
    CHECK(!load_text("", back));
    CHECK(!load_text("m4v3", back));
    CHECK(!load_text("v1|A006|receiver=GS101", back));
    CHECK(!load_text("m4v3|A007|receiver=GS101", back));
    CHECK(!load_text("m4v3|A006|foo=GS101", back));
    CHECK(!load_text("m4v3|A006|receiver", back));
    CHECK(!load_text("m4v3|A006|muzzle=GS174", back));  // reticle in the muzzle slot
    CHECK(!load_text("m4v3|A006|reticle=AT101", back)); // optic in the reticle slot
    CHECK(!load_text("m4v3|A006|muzzle=ZZ999", back));  // unknown code
    CHECK(!load_text("m4v3|A006|receiver=GS101|bad", back));
    // Sanitize drops ids that do not fit their slot.
    Kit bad = kit;
    bad[slot_index("muzzle")] = 7174;
    bad[slot_index("optic")] = 0xFFFF;
    bad[slot_index("reticle")] = 0;
    const Kit clean = sanitize(bad);
    CHECK(clean[slot_index("muzzle")] == 0 && clean[slot_index("optic")] == 0 && clean[slot_index("reticle")] == 0);
    CHECK(clean[slot_index("receiver")] == 7101 && clean[slot_index("muzzle")] == 0);
    CHECK(clean[slot_index("muzzle")] == 0 && clean[slot_index("stock")] == part_by_code("GS141")->id);
    // Every part row goes through save -> load in its own slot (or is rejected as non-m4a1).
    int m4_parts = 0, other_parts = 0;
    for (std::size_t i = 0; i < kPartCount; ++i) {
        const PartRow& p = kParts[i];
        Kit one{};
        one[p.slot] = p.id;
        if (platform_has(p, "m4a1")) {
            ++m4_parts;
            Kit got{};
            CHECK(load_text(save_text(one), got) && got == one);
            CHECK(fits_slot(p.id, p.slot));
        } else {
            ++other_parts;
            // save_text sanitizes: a part that does not fit the M4A1 is written as an empty slot.
            Kit got{};
            CHECK(save_text(one) == save_text(Kit{}));
            CHECK(load_text(save_text(one), got) && got == Kit{});
            CHECK(!fits_slot(p.id, p.slot));
        }
        CHECK(!fits_slot(p.id, (p.slot + 1) % kSlotCount));
    }
    CHECK(m4_parts + other_parts == int(kPartCount) && m4_parts >= 20);
    Kit wrong_slot{};
    CHECK(!load_text("m4v3|A006|receiver=AT101", wrong_slot));

    // ---- kit message for multiplayer ----------------------------------------
    KitMsg msg{1337, 1, 6, kit};
    std::uint8_t buf[kKitMsgBytes] = {};
    CHECK(encode_kit_msg(msg, buf) == kKitMsgBytes);
    CHECK(buf[0] == std::uint8_t(1337 & 0xFF) && buf[1] == std::uint8_t(1337 >> 8) && buf[2] == 0 && buf[3] == 0);
    CHECK(buf[4] == 1 && buf[5] == 6 && buf[6] == 0);
    CHECK(get_u16(buf + 7 + 2 * 10) == 7174);  // reticle slot index 10 on the wire
    CHECK(get_u16(buf + 7 + 2 * 2) == 7014);   // muzzle slot index 2
    KitMsg got{};
    CHECK(decode_kit_msg(buf, sizeof(buf), got));
    CHECK(got.player == 1337 && got.cell == 1 && got.weapon == 6 && got.attach == kit);
    CHECK(decode_kit_msg(buf, kKitMsgBytes + 9, got) && got.attach == kit);  // extra bytes allowed
    CHECK(!decode_kit_msg(buf, kKitMsgBytes - 1, got));
    CHECK(!decode_kit_msg(nullptr, kKitMsgBytes, got));
    buf[4] = 3;  // cell out of range
    CHECK(!decode_kit_msg(buf, sizeof(buf), got));
    // Encode sanitizes; a zero slot travels as zero.
    KitMsg dirty{5, 2, 6, bad};
    std::uint8_t buf2[kKitMsgBytes] = {};
    encode_kit_msg(dirty, buf2);
    CHECK(decode_kit_msg(buf2, sizeof(buf2), dirty));
    CHECK(dirty.cell == 2 && dirty.attach == clean);
    // Spawn wire: 3 cells x 14 slots, cells are independent.
    SpawnWire wire{};
    put_kit_in_spawn(wire, 2, kit);
    CHECK(kit_from_spawn(wire, 2) == kit);
    CHECK(kit_from_spawn(wire, 0) == Kit{});
    CHECK(kit_from_spawn(wire, 1) == Kit{});
    CHECK(kit_from_spawn(wire, 3) == Kit{});
    CHECK(wire[2 * kKitSlots + slot_index("reticle")] == 7174);
    CHECK(wire[1 * kKitSlots + slot_index("reticle")] == 0);
    put_kit_in_spawn(wire, 3, kit);  // out of range cell is ignored
    put_kit_in_spawn(wire, 1, bad);
    CHECK(kit_from_spawn(wire, 2) == kit && kit_from_spawn(wire, 1) == clean);

    std::printf("v3kit_selftest: %d checks, %d failed\n", g_checks, g_failed);
    return g_failed == 0 ? 0 : 1;
}
